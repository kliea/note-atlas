"""Deleting a Paper: the impact summary, then the cascade to Claims, board notes, and Leads."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import research_store
from app.db import create_connection, create_note, get_connection, get_note
from app.models import ConnectionCreate, NoteCreate
from tests.test_send_to_board import _claim, _paper, client  # noqa: F401  (fixture)


def _send(client: TestClient, paper: dict[str, Any]) -> int:
    claim = _claim(paper, "contribution")
    sent = client.post(f"/research/claims/{claim['id']}/send", json={}).json()
    return int(_claim(sent, "contribution")["sent_note_id"])


def test_impact_then_delete_cascades_to_board_and_orphan_leads(
    client: TestClient, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    monkeypatch.setattr("app.ambient.run_extraction_job", lambda _id: None)
    paper = _paper(client)
    note_id = _send(client, paper)
    other = create_note(NoteCreate(title="my own note", source="typed", raw_text="mine"))
    create_connection(ConnectionCreate(from_note_id=note_id, to_note_id=other.id))

    impact = client.get(f"/research/studies/{paper['id']}/deletion-impact").json()
    assert impact["contributions"] >= 1
    assert impact["limitations"] >= 1
    assert sum(b["notes"] for b in impact["board_notes"]) == 1
    assert impact["strings"] == 1
    assert impact["references"] == 2
    assert impact["orphan_leads"] == 2
    assert impact["kept_as_lead"] is False
    assert impact["has_pdf"] is True

    assert client.delete(f"/research/studies/{paper['id']}").status_code == 204

    assert client.get(f"/research/studies/{paper['id']}").status_code == 404
    assert client.get("/research/studies").json() == []
    assert get_note(note_id) is None
    assert get_note(other.id) is not None  # the user's own note stays; only the String goes
    assert not research_store.pdf_path(paper["id"]).exists()
    conn = get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM research_chunks").fetchone()[0] == 0
    finally:
        conn.close()


def test_paper_cited_by_another_study_goes_back_to_being_a_lead(client: TestClient) -> None:  # noqa: F811
    paper = _paper(client)
    conn = get_connection()
    try:
        citing = conn.execute(
            "INSERT INTO studies (state, title, created_at) VALUES ('paper', 'Citing paper', ?)",
            (datetime.now(timezone.utc).isoformat(),),
        ).lastrowid
        conn.execute("INSERT INTO cites (from_study_id, to_study_id) VALUES (?, ?)", (citing, paper["id"]))
        conn.commit()
    finally:
        conn.close()

    impact = client.get(f"/research/studies/{paper['id']}/deletion-impact").json()
    assert (impact["cited_by"], impact["kept_as_lead"]) == (1, True)

    assert client.delete(f"/research/studies/{paper['id']}").status_code == 204
    lead = client.get(f"/research/studies/{paper['id']}").json()
    assert lead["state"] == "lead"
    assert lead["title"] == "Lost in the Middle"
    assert lead["claims"] == []
    assert lead["research_question"] is None


def test_delete_refuses_leads_and_missing_studies(client: TestClient, tmp_path: Path) -> None:  # noqa: F811
    paper = _paper(client)
    lead_id = paper["references"][0]["study_id"]
    assert client.get(f"/research/studies/{lead_id}/deletion-impact").status_code == 404
    assert client.delete(f"/research/studies/{lead_id}").status_code == 404
    assert client.delete("/research/studies/9999").status_code == 404
