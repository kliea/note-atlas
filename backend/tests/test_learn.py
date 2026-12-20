import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app import knowledge, learn, llm, research_store
from app.db import get_connection, init_db, migrate_down
from app.main import app
from app.review import store

SECTIONS = [
    ("Methods", "We used a cohort design with random sampling."),
    ("Datasets", "The dataset contains 120 samples with labels."),
    ("Notation", "F = 2PR/(P+R)"),
    ("Experiments", "We evaluated a baseline before training the model."),
    ("Data availability", "The repository restricts data access to collaborators."),
]
CASES = [
    ("methods", "Study design", 1, "cohort design", "reported"),
    ("datasets", "Size and population", 2, "120 samples", "reported"),
    ("formulas", "Equation", 3, "F = 2PR/(P+R)", "reported"),
    ("experiments", "Procedure", 4, "evaluated a baseline", "partial"),
    (
        "reproduction",
        "Data access",
        5,
        "restricts data access to collaborators",
        "blocked",
    ),
]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    monkeypatch.setattr(
        "app.embed.embed_texts", lambda texts: [[0.0] * 384 for _ in texts]
    )
    key = research_store.create_paper_upload("demo.pdf", b"%PDF demo", "parse")
    knowledge.ingest("research", key, "", sections=SECTIONS)
    other = store.create_manuscript("Private", "private.docx", "docx", b"private")
    knowledge.ingest("review", other, "Methods\nPrivate sampling design.")
    return TestClient(app), dict(
        module="research", id=key, folder_id=research_store.study_row(key)["folder_id"]
    )


def finding(field="Study design", ordinal=1, quote="cohort design", status="reported"):
    return dict(
        field=field,
        ordinal=ordinal,
        quote=quote,
        status=status,
        explanation="Source detail.",
        next_step="Check the protocol.",
    )


@pytest.mark.parametrize("topic,field,ordinal,quote,status", CASES)
def test_topics_and_reuse(setup, monkeypatch, topic, field, ordinal, quote, status):
    client, source = setup
    calls = []
    entry = finding(field, ordinal, quote, status)

    def chat(messages, **kwargs):
        calls.append(messages)
        assert "Private sampling" not in str(messages)
        assert quote in messages[1]["content"]
        return json.dumps({"entries": [entry]})

    monkeypatch.setattr(llm, "chat", chat)
    req = dict(**source, topic=topic)
    preview = client.post("/learn/guide", json=req).json()
    assert not preview["generated"] and not calls
    result = client.post("/learn/guide", json=dict(**req, generate=True)).json()
    assert result["entries"] == [entry] and field in result["fields"]
    assert client.post("/learn/guide", json=req).json() == result and len(calls) == 1
    assert (
        client.post("/learn/guide", json={**req, "folder_id": 999}).status_code == 404
    )
    knowledge.ingest("research", source["id"], "Methods\nUpdated sampling design.")
    assert not client.post("/learn/guide", json=req).json()["generated"]
    with closing(get_connection()) as conn:
        assert not conn.execute("SELECT * FROM learn_guides").fetchall()


def test_reject_unverified_evidence_and_numerical_changes(setup, monkeypatch):
    client, source = setup
    item = finding("Size and population", 2, "120 samples")
    invalid = [
        {**item, "ordinal": 99},
        {**item, "quote": "invented sample size"},
        {**item, "field": "Procedure"},
        {**item, "explanation": "There are 12 samples."},
    ]
    monkeypatch.setattr(
        llm, "chat", lambda *a, **k: json.dumps({"entries": invalid + [item]})
    )
    response = client.post(
        "/learn/guide", json=dict(**source, topic="datasets", generate=True)
    ).json()
    assert response["entries"] == [item] and response["rejected"] == 4


def test_review_fallback_and_model_failure(setup, monkeypatch):
    client, _ = setup

    def offline(*args, **kwargs):
        raise llm.LlmError("offline")

    monkeypatch.setattr("app.embed.embed_texts", offline)
    monkeypatch.setattr(llm, "chat", offline)
    req = dict(module="review", id=store.list_manuscripts()[0].id, topic="methods")
    preview = client.post("/learn/guide", json=req).json()
    assert preview["fallback"] and len(preview["passages"]) == 1
    assert (
        client.post("/learn/guide", json=dict(**req, generate=True)).status_code == 503
    )


def test_reindex_during_generation_and_rollback(setup, monkeypatch):
    client, source = setup

    def chat(*args, **kwargs):
        knowledge.ingest("research", source["id"], "Methods\nNew design and methods.")
        return json.dumps({"entries": [finding()]})

    monkeypatch.setattr(llm, "chat", chat)
    req = dict(**source, topic="methods", generate=True)
    assert client.post("/learn/guide", json=req).status_code == 409
    migrate_down(22)
    init_db()
    assert not learn.cached(1, "methods")
