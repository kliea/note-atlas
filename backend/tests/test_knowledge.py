from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import knowledge, llm, research_jobs, research_store
from app.db import get_connection, init_db, migrate_down
from app.main import app
from app.review import jobs, similarity, store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    monkeypatch.setattr(
        "app.embed.embed_texts", lambda texts: [[0.0] * 384 for _ in texts]
    )
    monkeypatch.setattr(jobs.worker, "notify", lambda: None)
    monkeypatch.setattr(research_jobs.worker, "notify", lambda: None)
    monkeypatch.setattr(
        llm, "chat", lambda *args, **kwargs: '{"answer":"Quartz","citations":[1]}'
    )
    return TestClient(app)


def paper(data=b"%PDF source"):
    key = research_store.create_paper_upload("source.pdf", data, "parse")
    return dict(
        module="research", id=key, folder_id=research_store.study_row(key)["folder_id"]
    )


def test_round_trip_and_last_link_cleanup(client):
    source = paper()
    knowledge.ingest("research", source["id"], "Quartz particles were measured.")
    result = client.post("/knowledge/reuse", json=source).json()
    assert result["created"]
    assert not client.post("/knowledge/reuse", json=source).json()["created"]
    review = dict(module="review", id=result["id"])
    assert store.source_path(review["id"], "pdf").read_bytes() == b"%PDF source"
    assert client.post(
        "/knowledge/reuse", json={**review, "folder_id": source["folder_id"]}
    ).json() == {"id": source["id"], "created": False}
    assert research_store.delete_paper(source["id"])
    answer = client.post(
        "/knowledge/ask", json={**review, "question": "Quartz?"}
    ).json()
    assert answer["answer"] == "Quartz" and answer["passages"][0]["ordinal"] == 1
    new = client.post(
        "/knowledge/reuse", json={**review, "folder_id": source["folder_id"]}
    ).json()
    assert new["created"] and new["id"] != source["id"]
    assert store.delete_manuscript(review["id"])
    assert research_store.delete_paper(new["id"])
    with closing(get_connection()) as conn:
        for table in ("passages", "documents", "document_links"):
            assert not conn.execute(f"SELECT * FROM {table}").fetchall()


def test_scope_and_invalid_citation(client, monkeypatch):
    source, private = paper(), paper(b"%PDF private")
    knowledge.ingest("research", source["id"], "Quartz extraction")
    knowledge.ingest("research", private["id"], "Quartz secret")
    question = {**source, "question": "Quartz"}
    for folder in (None, 999):
        assert (
            client.post(
                "/knowledge/ask", json={**question, "folder_id": folder}
            ).status_code
            == 404
        )

    def fake(messages, **kwargs):
        assert "secret" not in str(messages)
        return '{"answer":"bad citation","citations":[99]}'

    monkeypatch.setattr(llm, "chat", fake)
    assert client.post("/knowledge/ask", json=question).json()["answer"] is None
    assert not client.post(
        "/knowledge/ask", json={**question, "question": "unrelated"}
    ).json()["passages"]


def test_comparison_grants_and_self_exclusion(client):
    source = paper()
    research_store.pdf_path(source["id"]).with_suffix(".txt").write_text("Library text")
    other = store.create_manuscript("Other", "other.pdf", "pdf", b"%PDF other")
    same = store.create_manuscript("Same", "same.pdf", "pdf", b"%PDF source")
    assert not similarity.library_sources(other)
    assert client.post(
        "/knowledge/comparison", json={**source, "allowed": True}
    ).is_success
    assert len(similarity.library_sources(other)) == 1
    assert not similarity.library_sources(same)
    client.post("/knowledge/comparison", json={**source, "allowed": False})
    assert not similarity.library_sources(other)


def test_legacy_backfill_and_docx_boundary(client):
    source = paper()
    research_store.pdf_path(source["id"]).with_suffix(".txt").write_text(
        "Quartz legacy"
    )
    migrate_down(19)
    init_db()
    assert client.post("/knowledge/ask", json={**source, "question": "Quartz"}).json()[
        "passages"
    ]
    key = store.create_manuscript("Draft", "draft.docx", "docx", b"draft")
    assert (
        client.post(
            "/knowledge/reuse", json={**source, "module": "review", "id": key}
        ).status_code
        == 422
    )


def test_comparison_ask_rechecks_access(client, monkeypatch):
    source = paper()
    key = store.create_manuscript("Draft", "draft.pdf", "pdf", b"%PDF manuscript")
    knowledge.ingest("review", key, "Quartz in draft")
    knowledge.ingest("research", source["id"], "Quartz in reference")
    request = dict(
        module="review", id=key, comparison_id=source["id"], question="Quartz"
    )
    assert client.post("/knowledge/ask", json=request).status_code == 403
    client.post("/knowledge/comparison", json={**source, "allowed": True})
    monkeypatch.setattr(
        llm, "chat", lambda *a, **kw: '{"answer":"Both","citations":[1,2]}'
    )
    answer = client.post("/knowledge/ask", json=request).json()
    assert answer["answer"] == "Both"
    assert [p["module"] for p in answer["passages"]] == ["review", "research"]

    def revoke(*args, **kwargs):
        client.post("/knowledge/comparison", json={**source, "allowed": False})
        return '{"answer":"Both","citations":[1,2]}'

    monkeypatch.setattr(llm, "chat", revoke)
    assert client.post("/knowledge/ask", json=request).status_code == 403


def test_review_parse_and_richer_research_index(client, monkeypatch):
    key = store.create_manuscript("Draft", "draft.pdf", "pdf", b"%PDF source")
    monkeypatch.setattr(
        jobs.parse,
        "parse_manuscript",
        lambda *a: {
            "sections": [
                {
                    "head": "Methods",
                    "text": "Quartz " + "sample " * 500 + "terminalword",
                }
            ]
        },
    )
    jobs._step_parse(1, key)
    digest = knowledge.resolve("review", key)
    assert knowledge.search(digest, "terminalword")[0]["ordinal"] == 3
    source = paper()
    knowledge.ingest("research", source["id"], "Quartz with captions")
    knowledge.ingest("review", key, "Another parse")
    assert knowledge.search(digest, "captions")[0]["body"] == "Quartz with captions"
    assert not knowledge.search(digest, "terminalword")


def test_semantic_scope_cache_and_reindex(client, monkeypatch):
    source, private = paper(), paper(b"%PDF private")
    knowledge.ingest("research", private["id"], "private children")
    knowledge.ingest(
        "research",
        source["id"],
        "Methods\nPupils enrolled.\nResults\nAccuracy improved.",
    )
    calls = []

    def embed(texts):
        calls.append(texts)
        assert "private" not in str(texts)
        return [
            ([1.0, 0.0] if "Pupils" in t or "children" in t else [0.0, 1.0])
            + [0.0] * 382
            for t in texts
        ]

    monkeypatch.setattr("app.embed.embed_texts", embed)
    request = {**source, "question": "children"}
    result = client.post("/knowledge/ask", json=request).json()
    (hit,) = result["passages"]
    assert hit["section"] == "Methods" and hit["matched_by"] == "semantic"
    assert "Accuracy" not in hit["body"]
    assert len(calls[0]) == 3
    client.post("/knowledge/ask", json=request)
    assert calls[-1] == ["children"]
    monkeypatch.setattr("app.paper_search.embed_model", lambda: "new-model")
    client.post("/knowledge/ask", json=request)
    assert len(calls[-1]) == 3
    knowledge.ingest("research", source["id"], "Results\nAccuracy improved.")
    assert not client.post("/knowledge/ask", json=request).json()["passages"]
    assert len(calls[-1]) == 2


def test_tei_and_keyword_fallback(client, monkeypatch):
    from app.tei import evidence_sections

    xml = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><abstract>Overview</abstract></teiHeader>
    <text><body><div><head>Methods</head><div><head>Inputs</head><p>Quartz samples</p>
    <figure><figDesc>Caption</figDesc></figure></div></div></body>
    <back><div><listBibl><bibl>Hidden</bibl></listBibl></div></back></text></TEI>"""
    source = paper()
    knowledge.ingest("research", source["id"], "", sections=evidence_sections(xml))

    def offline(*_):
        raise OSError("offline")

    monkeypatch.setattr("app.embed.embed_texts", offline)
    result = client.post("/knowledge/ask", json={**source, "question": "Quartz"}).json()
    assert result["fallback"]
    (hit,) = result["passages"]
    assert hit["section"] == "Methods › Inputs" and "Caption" in hit["body"]
    assert "Hidden" not in str(evidence_sections(xml))


def test_legacy_v20_sidecar_and_missing_sidecar(client):
    one, two = paper(), paper(b"%PDF v20")
    for source in (one, two):
        knowledge.ingest("research", source["id"], "Quartz")
    research_store.pdf_path(one["id"]).with_suffix(".txt").write_text("Results\nQuartz")
    migrate_down(20)
    init_db()
    for source, expected in ((one, "Results"), (two, "Full text")):
        result = client.post(
            "/knowledge/ask", json={**source, "question": "Quartz"}
        ).json()
        assert result["passages"][0]["section"] == expected


def test_fusion_promotes_agreement(client, monkeypatch):
    source = paper()
    knowledge.ingest(
        "research",
        source["id"],
        "",
        sections=[("First", "Quartz quartz quartz"), ("Second", "Quartz trial")],
    )
    monkeypatch.setattr("app.paper_search._semantic", lambda rows, q: [2])
    digest = knowledge.resolve("research", source["id"])
    assert knowledge.search(digest, "Quartz", mode="keyword")[0]["ordinal"] == 1
    best = knowledge.search(digest, "Quartz")[0]
    assert best["ordinal"] == 2 and best["matched_by"] == "both"
