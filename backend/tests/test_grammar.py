from contextlib import closing
import json

import pytest
from fastapi.testclient import TestClient

from app import knowledge, llm, research_store
from app.db import get_connection, init_db
from app.main import app
from app.review import store

TEXT = "Although performance increased, the cause remains unclear."
LESSON = dict(
    structure="Concessive clause followed by a main clause.",
    tense_voice="Past and present active.",
    rhetorical_move="Research gap",
    rationale="Although signals contrast.",
    revision="The cause remains unclear despite improved performance.",
    improvement="A shorter contrast.",
    question="What remains uncertain?",
    options=["The cause", "The outcome", "The sample size"],
    correct=0,
    evidence="the cause remains unclear",
    explanation="No explanation was established.",
    writing_task="Express the contrast using despite.",
)
GRADE = dict(
    meaning="Preserved",
    grammar="Correct",
    clarity="Direct",
    next_step="Try another transition.",
    verdict="Meets goal",
)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    key = research_store.create_paper_upload("a.pdf", b"%PDF sample", "parse")
    source = dict(
        module="research", id=key, folder_id=research_store.study_row(key)["folder_id"]
    )
    knowledge.ingest(
        "research",
        key,
        "",
        sections=[
            ("Discussion", TEXT),
            ("Results", "Performance increased after training."),
        ],
    )
    monkeypatch.setattr(
        "app.embed.embed_texts", lambda texts: [[0.0] * 384 for _ in texts]
    )

    def chat(messages, **kwargs):
        data = json.loads(messages[1]["content"])
        if "rewrite" in data:
            return json.dumps(GRADE)
        assert data["sentence"] == TEXT and data["context"][0]["section"] == "Results"
        return json.dumps(LESSON)

    monkeypatch.setattr(llm, "chat", chat)
    client = TestClient(app)
    items = client.post("/grammar/map", json=source).json()
    assert (
        items[0]["role"] == "Research gap"
        and items[0]["signals"][0]["cue"] == "Although"
    )
    return client, dict(**source, anchor=items[0]["anchor"])


def test_lesson_practice_history_and_cleanup(setup):
    client, source = setup
    lesson = client.post("/grammar/lesson", json=source).json()
    assert lesson["context"][0]["ordinal"] == 2
    assert "correct" not in lesson and "explanation" not in lesson
    req = dict(**source, lesson_id=lesson["id"], kind="comprehension")
    for option, correct in [("1", False), ("0", True)]:
        answer = client.post(
            "/grammar/attempt", json={**req, "response": option}
        ).json()
        assert answer["correct"] == correct and answer["evidence"] in TEXT
    req["kind"] = "writing"
    assert (
        client.post("/grammar/attempt", json={**req, "response": TEXT}).status_code
        == 422
    )
    assert (
        client.post(
            "/grammar/attempt", json={**req, "response": LESSON["revision"]}
        ).json()["verdict"]
        == "Meets goal"
    )
    assert len(client.post("/grammar/lesson", json=source).json()["history"]) == 3
    store.create_manuscript("Other", "a.pdf", "pdf", b"%PDF sample")
    assert research_store.delete_paper(source["id"])
    with closing(get_connection()) as conn:
        assert not conn.execute("SELECT * FROM grammar_attempts").fetchall()


def test_stale_scope_and_cross_module_attempt(setup):
    client, source = setup
    assert (
        client.post("/grammar/lesson", json={**source, "folder_id": 999}).status_code
        == 404
    )
    lesson = client.post("/grammar/lesson", json=source).json()
    key = store.create_manuscript("Review", "a.pdf", "pdf", b"%PDF sample")
    review = {**source, "module": "review", "id": key}
    assert (
        client.post(
            "/grammar/attempt",
            json={
                **review,
                "lesson_id": lesson["id"],
                "kind": "comprehension",
                "response": "0",
            },
        ).status_code
        == 404
    )
    assert client.post("/grammar/lesson", json=review).json()["id"] != lesson["id"]
    knowledge.ingest("research", source["id"], "The source has changed.")
    assert client.post("/grammar/lesson", json=source).status_code == 409


def test_unverified_quote_rejected(setup, monkeypatch):
    client, source = setup
    monkeypatch.setattr(
        llm,
        "chat",
        lambda *a, **k: json.dumps({**LESSON, "evidence": "invented statement"}),
    )
    assert client.post("/grammar/lesson", json=source).status_code == 503


def test_overlap_and_abbreviations(setup):
    client, source = setup
    text = (
        "Lee et al. measured 0.25 units. "
        + "word " * 225
        + "end. Another sentence follows."
    )
    knowledge.ingest("research", source["id"], text)
    items = client.post("/grammar/map", json=source).json()
    assert len(items) == 3 and items[1]["first"] == 1 and items[1]["last"] == 2
    assert " ".join(i["text"] for i in items) == text


def test_added_numbers_cannot_receive_passing_feedback(setup):
    client, source = setup
    lesson = client.post("/grammar/lesson", json=source).json()
    result = client.post(
        "/grammar/attempt",
        json=dict(
            **source,
            lesson_id=lesson["id"],
            kind="writing",
            response="Performance increased 37%, but the cause was unclear.",
        ),
    ).json()
    assert result["verdict"] == "Revise"
    assert "numerical" in result["meaning"]
