"""Review workspace slice 1: upload a Manuscript → parse → reviewer assessment, with models faked."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any

import docx
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.db import get_connection, init_db, migrate_down
from app.main import app
from app.review import ai_score, assess, jobs, parse, related, similarity, store

PLAIN = """A Policy-Guided Hybrid for Identity Document Verification
Abstract
Licensing offices verify documents by hand. We study a self-hosted assistant.
1 Introduction
Identity documents cannot leave local infrastructure.
2 Method
We compare an OCR floor, a VLM, and hybrids.
3. Results
The VLM alone wrongly flags 14 of 104 legitimate submissions.
References
[1] Someone. A paper. 2020.
"""

ASSESSMENT = {
    "readiness": {"tier": "mid_tier_journal", "reasons": ["Synthetic data only."]},
    "criticisms": [],
    "contributions": [],
    "research_gap": {"status": "implied", "assessment": "x", "stronger_gap_needs": "y"},
    "cannot_judge": [],
}


def _docx_bytes(text: str) -> bytes:
    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    """No OpenAlex, no keyphrase model, no MiniLM: related work is empty, embeddings are flat."""
    monkeypatch.setattr(related, "find_related", lambda _t, _a: {"query": ["q"], "works": [], "note": None})
    monkeypatch.setattr(jobs, "embed_texts", lambda texts: [[1.0, 0.0] for _ in texts])
    monkeypatch.setattr(jobs, "next_token_choices", lambda _p, **_k: [])
    monkeypatch.setattr(ai_score, "load_calibration", lambda: None)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Never call Ollama: record what the reviewer was asked."""
    seen: list[dict[str, Any]] = []

    def fake_chat(messages: list[dict[str, str]], **kwargs: Any) -> str:
        seen.append({"messages": messages, **kwargs})
        return json.dumps(ASSESSMENT)

    monkeypatch.setattr(assess, "chat", fake_chat)
    return seen


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    monkeypatch.setenv("GROBID_AUTOSTART", "0")
    init_db()
    monkeypatch.setattr(jobs.worker, "notify", lambda: None)
    return TestClient(app)


def _drain() -> None:
    while jobs.process_next_job():
        pass


def _upload_docx(client: TestClient) -> dict[str, Any]:
    files = {"file": ("draft.docx", _docx_bytes(PLAIN), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    response = client.post("/review/manuscripts", files=files)
    assert response.status_code == 201, response.text
    return response.json()


def test_plain_text_splits_sections_and_drops_references() -> None:
    parsed = parse.split_plain_text(PLAIN)
    assert parsed["title"].startswith("A Policy-Guided Hybrid")
    assert parsed["abstract"].startswith("Licensing offices")
    assert [s["head"] for s in parsed["sections"]] == ["1 Introduction", "2 Method", "3. Results"]
    assert all("Someone" not in s["text"] for s in parsed["sections"])


def test_upload_parse_assess_report(client: TestClient, calls: list[dict[str, Any]]) -> None:
    created = _upload_docx(client)
    assert created["job"]["status"] == "queued"
    _drain()

    detail = client.get(f"/review/manuscripts/{created['id']}").json()
    assert detail["title"].startswith("A Policy-Guided Hybrid")
    assert detail["job"]["status"] == "done"
    assert detail["word_count"] > 20
    assert detail["report"]["assessment"]["readiness"]["tier"] == "mid_tier_journal"
    assert detail["report"]["models"]["reviewer"]

    (call,) = calls
    assert call["think"] is True
    assert "venue_fit" not in call["schema"]["properties"]
    assert "skip venue fit" in call["messages"][1]["content"]
    assert "Someone. A paper" not in call["messages"][1]["content"]


def test_rerun_keeps_old_report_and_reuses_parse(client: TestClient, calls: list[dict[str, Any]]) -> None:
    created = _upload_docx(client)
    _drain()
    first = client.get(f"/review/manuscripts/{created['id']}").json()["report"]["id"]
    rerun = client.post(f"/review/manuscripts/{created['id']}/run")
    assert rerun.status_code == 200
    assert client.post(f"/review/manuscripts/{created['id']}/run").status_code == 409
    _drain()
    second = client.get(f"/review/manuscripts/{created['id']}").json()["report"]
    assert second["id"] != first and second["assessment"]
    conn = get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM review_reports").fetchone()[0] == 2
    finally:
        conn.close()


def test_failed_step_retries_at_that_step(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> str:
        raise llm.LlmError("timeout")

    monkeypatch.setattr(assess, "chat", boom)
    created = _upload_docx(client)
    _drain()
    job = client.get(f"/review/manuscripts/{created['id']}").json()["job"]
    assert job == {**job, "status": "failed", "step": "assess", "error": "timeout"}

    monkeypatch.setattr(assess, "chat", lambda *_a, **_k: json.dumps(ASSESSMENT))
    assert client.post(f"/review/manuscripts/{created['id']}/retry").status_code == 200
    _drain()
    assert client.get(f"/review/manuscripts/{created['id']}").json()["job"]["status"] == "done"


def test_venue_names_are_an_enum_and_unknown_picks_dropped(calls: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch) -> None:
    venues = [{"title": "IEEE Access", "quartile": "Q1", "category": "Computer Science (miscellaneous)"}]
    reply = {**ASSESSMENT, "venue_fit": [{"venue": "IEEE Access", "why": "fits"}, {"venue": "Made Up", "why": "no"}]}
    monkeypatch.setattr(assess, "chat", lambda *_a, **kwargs: (calls.append(kwargs), json.dumps(reply))[1])
    result = assess.assess("T", "text", venues=venues)
    assert calls[-1]["schema"]["properties"]["venue_fit"]["items"]["properties"]["venue"]["enum"] == ["IEEE Access"]
    assert [v["venue"] for v in result["venue_fit"]] == ["IEEE Access"]


def test_bad_upload_and_delete(client: TestClient, calls: list[dict[str, Any]]) -> None:
    bad = client.post("/review/manuscripts", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert bad.status_code == 400
    created = _upload_docx(client)
    _drain()
    assert any(store.manuscripts_dir().glob(f"{created['id']}.*"))
    assert client.delete(f"/review/manuscripts/{created['id']}").status_code == 204
    assert not any(store.manuscripts_dir().glob(f"{created['id']}.*"))
    assert client.get(f"/review/manuscripts/{created['id']}").status_code == 404


def test_migration_down_drops_review_tables(client: TestClient) -> None:
    migrate_down(14)
    conn = get_connection()
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    assert not {"manuscripts", "review_jobs", "review_reports", "sjr_venues"} & tables


def test_chat_think_flag_and_64k_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = llm._base_payload([{"role": "user", "content": "x"}], stream=False, temperature=None, think=True)
    assert payload["think"] is True
    assert llm._base_payload([{"role": "user", "content": "x"}], stream=False, temperature=None)["think"] is False
    assert llm.context_size([{"role": "user", "content": "x" * 120_000}]) == 65536


# --- similarity -------------------------------------------------------------------

SOURCE_TEXT = (
    "Prior systems verify identity documents with optical character recognition and fixed templates "
    "that break whenever a new card layout appears in the field."
)


def _source(key: str, text: str) -> similarity.Source:
    return similarity.Source(key=key, title=key, kind="library", text=text)


def test_planted_overlap_is_one_exact_span() -> None:
    planted = "optical character recognition and fixed templates that break whenever a new card"
    mine = f"We take a different route. Earlier tools used {planted}. Ours learns layouts from one sample."
    result = similarity.compute([(0, mine)], [_source("a", SOURCE_TEXT)], embed=None)
    words = mine.split()
    (match,) = result["matches"]
    assert match["kind"] == "exact" and match["source"] == "a"
    assert " ".join(words[match["start"] : match["end"]]).rstrip(".") == planted
    assert result["percent"] == round(100 * len(planted.split()) / len(words))
    assert result["sources"][0]["words"] == len(planted.split())


def test_quotations_are_not_counted() -> None:
    quoted = 'As they put it, "optical character recognition and fixed templates that break whenever a new card layout appears" today.'
    result = similarity.compute([(0, quoted)], [_source("a", SOURCE_TEXT)], embed=None)
    assert result["matches"] == [] and result["percent"] == 0
    assert result["total_words"] < len(quoted.split())


def test_unclosed_quote_does_not_hide_the_rest() -> None:
    words = ['a', '12"', 'screen'] + ["word"] * 100
    assert not any(similarity.quoted_mask(words)[-10:])


def test_shared_passage_goes_to_the_primary_source() -> None:
    shared = "optical character recognition and fixed templates that break whenever a new card layout appears"
    only_big = "the detector routes uncertain documents to a human evaluator for a second manual look"
    mine = f"{shared}. Then {only_big}."
    result = similarity.compute(
        [(0, mine)],
        [_source("small", shared), _source("big", f"{shared}. And {only_big}.")],
        embed=None,
    )
    assert {m["source"] for m in result["matches"]} == {"big"}
    assert [s["key"] for s in result["sources"]] == ["big"]


def test_paraphrase_counts_when_embeddings_are_close() -> None:
    mine = "Older verifiers read cards with text recognition and rigid layout templates that fail on new designs."
    def embed(texts):  # every sentence identical → cosine 1
        return [[1.0, 0.0] for _ in texts]
    result = similarity.compute([(0, mine)], [_source("a", SOURCE_TEXT)], embed=embed)
    assert result["matches"] and result["matches"][0]["kind"] == "paraphrase"
    assert result["percent"] == 100


def test_similarity_step_reports_library_matches(client: TestClient, calls, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        similarity,
        "library_sources",
        lambda _id: [similarity.Source(key="study:7", title="Lost in the Middle", kind="library", text=PLAIN, study_id=7)],
    )
    created = _upload_docx(client)
    _drain()
    report = client.get(f"/review/manuscripts/{created['id']}").json()["report"]
    sim = report["similarity"]
    assert sim["library_papers"] == 1 and sim["openalex_abstracts"] == 0
    assert sim["sources"][0]["study_id"] == 7 and sim["percent"] > 50
    assert "Similarity check:" in calls[0]["messages"][1]["content"]


# --- venues -----------------------------------------------------------------------

from app.review import venues  # noqa: E402

SJR_CSV = (
    "Rank;Sourceid;Title;Type;Issn;SJR;SJR Best Quartile;H index;Total Docs. (2024);Categories;Areas\n"
    '1;21100374601;IEEE Access;journal;"21693536";0,960;Q1;290;20000;"Computer Science (miscellaneous) (Q1); Engineering (miscellaneous) (Q1)";"Computer Science"\n'
    '2;12345;Pattern Recognition Letters;journal;"01678655, 18727344";1,100;Q1;180;500;"Artificial Intelligence (Q2); Computer Vision and Pattern Recognition (Q1)";"Computer Science"\n'
    '3;777;Some Book Series;book series;"11112222";0,200;Q4;10;30;"Computer Science (miscellaneous) (Q4)";"Computer Science"\n'
).encode("utf-8")


def _work(title: str, issns: list[str], venue: str, rank: int = 0) -> dict[str, Any]:
    return {"id": title, "title": title, "issns": issns, "venue": venue, "rank": rank, "hits": 1, "abstract": ""}


def test_sjr_parse_reads_issns_quartiles_and_year() -> None:
    rows, year = venues.parse_sjr_csv(SJR_CSV)
    assert year == 2024
    prl = [r for r in rows if r["sourceid"] == "12345"]
    assert {r["issn"] for r in prl} == {"01678655", "18727344"}
    assert prl[0]["categories"][1] == {"name": "Computer Vision and Pattern Recognition", "quartile": "Q1"}
    assert prl[0]["sjr"] == 1.1


def test_sjr_import_rejects_other_csv(client: TestClient) -> None:
    bad = client.post("/review/sjr", files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert bad.status_code == 400
    ok = client.post("/review/sjr", files={"file": ("scimago.csv", SJR_CSV, "text/csv")})
    assert ok.json() == {"loaded": True, "venues": 3, "year": 2024}


def test_targets_are_scopus_only_with_field_quartile(client: TestClient) -> None:
    venues.import_sjr(SJR_CSV)
    works = [
        _work("a", ["2169-3536"], "IEEE Access", 0),
        _work("b", ["0167-8655"], "Pattern Recognition Letters", 1),
        _work("c", ["1872-7344"], "Pattern Recognition Letters", 2),
        _work("d", ["9999-0000"], "Unindexed Journal", 0),
        _work("e", [], "arXiv (Cornell University)", 0),
        _work("f", ["1111-2222"], "Some Book Series", 0),
    ]
    result = venues.target_venues(works)
    titles = [t["title"] for t in result["targets"]]
    assert titles == ["IEEE Access", "Pattern Recognition Letters"]
    assert result["skipped_non_scopus"] == 2
    prl = result["targets"][1]
    assert prl["related_works"] == 2 and prl["issn"] in {"01678655", "18727344"}
    assert prl["category"] in {"Artificial Intelligence", "Computer Vision and Pattern Recognition"}


def test_targets_without_sjr_explain_what_to_do(client: TestClient) -> None:
    result = venues.target_venues([_work("a", ["2169-3536"], "IEEE Access")])
    assert result["sjr_loaded"] is False and result["targets"] == [] and "SCImago" in result["note"]


def test_venues_reach_the_reviewer(client: TestClient, calls, monkeypatch: pytest.MonkeyPatch) -> None:
    venues.import_sjr(SJR_CSV)
    monkeypatch.setattr(
        related, "find_related", lambda _t, _a: {"query": ["q"], "works": [_work("a", ["2169-3536"], "IEEE Access")], "note": None}
    )
    created = _upload_docx(client)
    _drain()
    report = client.get(f"/review/manuscripts/{created['id']}").json()["report"]
    assert report["venues"]["targets"][0]["title"] == "IEEE Access"
    schema = calls[0]["schema"]
    assert schema["properties"]["venue_fit"]["items"]["properties"]["venue"]["enum"] == ["IEEE Access"]
    assert "IEEE Access (journal; Q1 in" in calls[0]["messages"][1]["content"]



# --- AI-writing estimate ----------------------------------------------------------

from app.llm import TokenChoice  # noqa: E402


def _choices(*tokens: str) -> list[TokenChoice]:
    return [TokenChoice(token=t, logprob=-float(i)) for i, t in enumerate(tokens)]


def test_word_rank_needs_the_whole_word_or_a_real_piece() -> None:
    assert ai_score.word_rank(" offices", _choices(" of", " offices")) == 1
    assert ai_score.word_rank(" offices", _choices(" of", " the")) is None  # " of" is not " offices"
    assert ai_score.word_rank(" infrastructure", _choices(" the", " infra")) == 1  # a real word-piece
    assert ai_score.word_rank(",", _choices(" and", ",")) == 1


def test_scan_predicts_each_word_from_the_text_before_it() -> None:
    seen: list[str] = []

    def oracle(prompt: str) -> list[TokenChoice]:
        seen.append(prompt[len(ai_score.CONTEXT) :])
        following = {"": "We", "We": " study", "We study": " documents", "We study documents": "."}
        return _choices(following.get(seen[-1], " zzz"))

    ranks = ai_score.scan("We study  documents.", oracle)
    assert ranks == [0, 0, 0, 0]
    assert seen == ["", "We", "We study", "We study documents"]


def test_predictable_uniform_text_scores_higher_than_varied_text() -> None:
    uniform = ai_score.features([0] * 40, "One two three four. Five six seven eight. Nine ten eleven twelve.")
    varied = ai_score.features([None] * 20 + [0] * 20, "Short. This sentence is a good deal longer than the first one was. Ok.")
    assert ai_score.probability(uniform) > ai_score.probability(varied)
    assert 0 <= ai_score.probability(varied) <= 1


def test_estimate_samples_windows_and_reports_passages() -> None:
    text = " ".join(["word"] * 300)
    result = ai_score.estimate([(0, text), (-1, "too short")], lambda _p: _choices(" word"))
    assert result["sampled_windows"] == 3
    assert [(p["start"], p["end"]) for p in result["passages"]] == [(0, 120), (120, 240), (240, 300)]
    assert result["buckets"]["top1"] > 0.98 and 0 <= result["percent"] <= 100


def test_fit_separates_labelled_rows() -> None:
    rows = [({"top1": 0.6, "rest": 0.1, "cv": 0.2}, 1.0)] * 5 + [({"top1": 0.2, "rest": 0.5, "cv": 0.6}, 0.0)] * 5
    weights = ai_score.fit(rows, steps=800)
    assert ai_score.probability(rows[0][0], weights) > 0.5 > ai_score.probability(rows[-1][0], weights)
    assert ai_score.leave_one_out_accuracy(rows) == 1.0


def test_ai_step_lands_in_the_report(client: TestClient, calls) -> None:
    created = _upload_docx(client)
    _drain()
    ai = client.get(f"/review/manuscripts/{created['id']}").json()["report"]["ai"]
    assert ai["observer"] and ai["calibrated"] is False and "percent" in ai
