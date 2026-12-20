from contextlib import closing
from datetime import datetime
import json

import pytest
from fastapi.testclient import TestClient

from app import knowledge, learn, research_store
from app.db import get_connection, init_db, migrate_down
from app.main import app
from app.review import store
from app.routers import focus


@pytest.fixture
def clock(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    now = [int(datetime.fromisoformat("2026-12-19T16:15:00+00:00").timestamp() * 1000)]
    monkeypatch.setattr(focus, "now_ms", lambda: now[0])
    return TestClient(app), now


def shared():
    key = research_store.create_paper_upload("Study.pdf", b"%PDF demo", "parse")
    manuscript = store.create_manuscript("Draft", "draft.pdf", "pdf", b"%PDF demo")
    return key, manuscript, knowledge.resolve("research", key)


def test_empty_and_invalid_filters(clock):
    client, _ = clock
    report = client.get("/progress").json()
    assert report["studied"] == 0 and report["papers"] == []
    assert not any(report["totals"].values())
    assert client.get("/progress?zone=Unknown/City").status_code == 422
    assert client.get("/progress?days=8").status_code == 422


def test_activity_boundaries_and_retries(clock):
    client, _ = clock
    key, _, digest = shared()
    store.create_manuscript("Other", "other.pdf", "pdf", b"%PDF other")
    with closing(get_connection()) as conn, conn:
        lesson = conn.execute(
            """INSERT INTO grammar_lessons(digest,study_id,anchor,lesson)
            VALUES (?,?,'one','private draft')""",
            (digest, key),
        ).lastrowid
        for stamp, kind, feedback in [
            ("2026-12-13 15:59:59", "comprehension", {"correct": True}),
            ("2026-12-13 16:00:00", "comprehension", {"correct": False}),
            ("2026-12-19 16:00:00", "comprehension", {"correct": True}),
            ("2026-12-19 16:01:00", "writing", {"verdict": "Revise"}),
            ("2026-12-19 16:02:00", "writing", {"verdict": "Meets goal"}),
        ]:
            conn.execute(
                """INSERT INTO grammar_attempts(lesson_id,kind,response,feedback,created_at)
            VALUES(?,?,'private answer',?,?)""",
                (lesson, kind, json.dumps(feedback), stamp),
            )
    response = client.get("/progress?zone=Asia/Manila&days=7")
    assert "private" not in response.text
    report = response.json()
    assert report["today"] == "2026-12-20" and report["studied"] == 1
    assert len(report["papers"]) == 2
    assert report["activity"]["2026-12-14"]["quizzes"] == 1
    assert report["activity"]["2026-12-20"]["writing"] == 2
    assert report["totals"]["met"] == 1 and report["totals"]["correct"] == 1
    assert report["totals"]["quizzes"] == 2
    for period in ("30", "all"):
        assert client.get("/progress?days=" + period).json()["totals"]["quizzes"] == 3


def test_combined_focus_with_removed_and_general_sessions(clock):
    client, now = clock
    key, manuscript, _ = shared()
    for source in [
        dict(
            module="research",
            id=key,
            folder_id=research_store.study_row(key)["folder_id"],
        ),
        dict(module="review", id=manuscript),
        None,
    ]:
        start = client.post(
            "/focus",
            json=dict(
                action="start",
                workspace="progress",
                source=source,
                revision=client.get("/focus").json()["revision"],
            ),
        )
        assert start.is_success
        now[0] += 12000
        client.post(
            "/focus", json=dict(action="finish", revision=start.json()["revision"])
        )
    report = client.get("/progress").json()
    (paper,) = report["papers"]
    assert paper["modules"] == ["research", "review"] and paper["aliases"] == ["Draft"]
    assert paper["focus_ms"] == 24000 and report["unlinked_ms"] == 12000
    assert report["totals"]["focus_ms"] == 36000
    research_store.delete_paper(key)
    report = client.get("/progress").json()
    assert report["unlinked_ms"] == 24000 and report["papers"][0]["title"] == "Draft"


def test_expired_session_counted_once(clock):
    client, now = clock
    client.post("/focus", json={"action": "start", "revision": 0})
    assert client.get("/progress").json()["totals"]["sessions"] == 0
    now[0] += 26 * 60000
    for _ in range(2):
        totals = client.get("/progress").json()["totals"]
        assert totals["completed"] == 1 and totals["focus_ms"] == 25 * 60000


def test_evidence_separate_from_verification_and_lifecycle(clock):
    client, _ = clock
    key, manuscript, digest = shared()
    knowledge.ingest("research", key, "The dataset was restricted.")
    learn.save(
        learn.generation(digest),
        "reproduction",
        {
            "entries": [
                {
                    "field": "Data access",
                    "status": "reported",
                    "quote": "private excerpt on data access",
                },
                {
                    "field": "Data access",
                    "status": "blocked",
                    "quote": "The dataset was restricted.",
                },
            ]
        },
    )
    response = client.get("/progress")
    assert "private excerpt" not in response.text
    (paper,) = response.json()["papers"]
    assert paper["evidence"]["Data access"] == "blocked" and paper["checked"] == []
    assert response.json()["studied"] == 0
    payload = dict(**paper["source"], digest=digest, field="Evaluation", checked=True)
    for params, code in [
        ({"folder_id": 999}, 404),
        ({"digest": "0" * 64}, 409),
        ({"field": "other"}, 422),
    ]:
        assert (
            client.put("/progress/checks", json={**payload, **params}).status_code
            == code
        )
    for _ in range(2):
        assert client.put("/progress/checks", json=payload).is_success
    knowledge.ingest("research", key, "Reparsed paper text.")
    (paper,) = client.get("/progress").json()["papers"]
    assert paper["checked"] == ["Evaluation"] and paper["evidence"] == {}
    assert client.put("/progress/checks", json={**payload, "checked": False}).is_success
    assert client.get("/progress").json()["papers"][0]["checked"] == []
    client.put("/progress/checks", json=payload)
    research_store.delete_paper(key)
    assert client.get("/progress").json()["papers"][0]["checked"] == ["Evaluation"]
    store.delete_manuscript(manuscript)
    with closing(get_connection()) as conn:
        assert not conn.execute("SELECT * FROM reproduction_checks").fetchall()


def test_migration_keeps_focus_history(clock):
    client, _ = clock
    shared()
    migrate_down(24)
    init_db()
    assert len(client.get("/progress").json()["papers"]) == 1
