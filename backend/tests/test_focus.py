from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import research_store
from app.db import init_db, migrate_down
from app.main import app
from app.review import store
from app.routers import focus

CONFIG = dict(focus=1, short=2, long=3, frequency=2)


@pytest.fixture
def clock(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    now = [1700000000000]
    monkeypatch.setattr(focus, "now_ms", lambda: now[0])
    client = TestClient(app)

    def send(action, **args):
        rev = client.get("/focus").json()["revision"]
        result = client.post("/focus", json=dict(action=action, revision=rev, **args))
        assert result.is_success, result.text
        return result.json()

    send("settings", settings=CONFIG)
    return now, client, send


def test_pause_resume_reload_and_early_finish(clock):
    now, client, send = clock
    state = send("start", workspace="learn")
    assert state["deadline"] == now[0] + 60000
    now[0] += 10000
    assert send("pause")["paused_ms"] == 50000
    now[0] += 500000
    init_db()
    assert TestClient(app).get("/focus").json()["paused_ms"] == 50000
    assert send("resume")["deadline"] == now[0] + 50000
    now[0] += 12000
    send("pause")
    now[0] += 5000
    assert send("finish")["cycle"] == 0
    history = client.get("/focus/history").json()
    assert history["total_ms"] == 22000
    assert history["items"][0]["outcome"] == "stopped"


def test_break_cycle_and_sleep(clock):
    now, client, send = clock
    send("start")
    now[0] += 65000
    state = client.get("/focus").json()
    assert state["phase"] == "short" and state["deadline"] == now[0] + 115000
    send("pause")
    now[0] += 250000
    assert send("resume")["deadline"] == now[0] + 115000
    send("skip")
    send("start")
    now[0] += 60000
    state = client.get("/focus").json()
    assert state["phase"] == "long" and state["deadline"] == now[0] + 180000
    assert state["cycle"] == 0
    now[0] += 180000
    assert client.get("/focus").json()["phase"] == "idle"
    send("start")
    now[0] += 86400000
    history = client.get("/focus/history").json()
    assert history["total_ms"] == 180000 and history["count"] == 3
    assert all(
        item["ended_ms"] - item["started_ms"] == 60000 for item in history["items"]
    )
    assert client.get("/focus").json()["phase"] == "idle"


def test_paper_access_shared_history_and_deletion(clock):
    now, client, send = clock
    study = research_store.create_paper_upload("Study.pdf", b"%PDF test", "parse")
    folder = research_store.study_row(study)["folder_id"]
    manuscript = store.create_manuscript("Draft", "draft.pdf", "pdf", b"%PDF test")
    source = dict(module="research", id=study, folder_id=folder)
    assert (
        client.post(
            "/focus",
            json=dict(action="start", revision=1, source={**source, "folder_id": 999}),
        ).status_code
        == 404
    )
    state = send("start", workspace="grammar", source=source)
    assert state["session"]["title"] == "Study"
    digest = state["session"]["document"]
    now[0] += 15000
    send("finish", workspace="board")
    send("start", workspace="review", source=dict(module="review", id=manuscript))
    now[0] += 20000
    send("finish")
    send("start")
    now[0] += 7000
    send("finish")
    history = client.get("/focus/history", params={"document": digest}).json()
    assert history["total_ms"] == 35000 and history["count"] == 2
    assert history["items"][1]["workspace"] == "grammar"
    assert research_store.delete_paper(study)
    removed = client.get("/focus/history").json()["items"][-1]
    assert removed["linked"] and not removed["document"] and not removed["title"]


def test_two_tabs_cannot_start_twice(clock):
    now, client, send = clock

    def start(_):
        return client.post(
            "/focus", json={"action": "start", "revision": 1}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(start, range(2))) == [200, 409]
    now[0] += 60000
    assert client.get("/focus/history").json()["count"] == 1
    assert (
        client.post("/focus", json={"action": "finish", "revision": 2}).status_code
        == 409
    )


def test_settings_validation_and_migration(clock):
    _, client, send = clock
    assert (
        client.post(
            "/focus",
            json=dict(action="settings", revision=1, settings={**CONFIG, "short": 0}),
        ).status_code
        == 422
    )
    send("start")
    assert (
        client.post(
            "/focus", json=dict(action="settings", revision=2, settings=CONFIG)
        ).status_code
        == 409
    )
    migrate_down(23)
    init_db()
    assert client.get("/focus").json()["focus"] == 25


def test_history_cursor(clock):
    now, client, send = clock
    for _ in range(21):
        send("start")
        now[0] += 250000
    first = client.get("/focus/history").json()
    assert first["count"] == 21 and len(first["items"]) == 20 and first["more"]
    second = client.get(
        "/focus/history", params={"before": first["items"][-1]["id"]}
    ).json()
    assert len(second["items"]) == 1 and not second["more"]
    assert second["total_ms"] == first["total_ms"]
