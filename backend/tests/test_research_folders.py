"""Research Folders: a Study belongs to one Folder, and Ask stays inside it."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import research_ask, research_store
from app.db import get_connection, init_db, migrate, migrate_down
from app.embed import EMBEDDING_DIM
from app.main import app
from app.tei import ParsedPaper, ParsedReference, ParsedSection


def _unit(index: int):
    def embed(texts: list[str]) -> list[list[float]]:
        vector = [0.0] * EMBEDDING_DIM
        vector[index] = 1.0
        return [vector for _ in texts]

    return embed


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DB_PATH", str(tmp_path / "notes.db"))
    init_db()
    return TestClient(app)


def _folder(client: TestClient, name: str) -> dict:
    response = client.post("/research/folders", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _paper(folder_id: int, title: str, text: str) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO studies (
                state, title, research_question, extracted_at, created_at, folder_id
            )
            VALUES ('paper', ?, ?, 't', 't', ?)
            """,
            (title, text, folder_id),
        )
        conn.commit()
        study_id = int(cursor.lastrowid)
    finally:
        conn.close()
    research_ask.index_paper(study_id, embed=_unit(0))
    return study_id


def test_create_lists_and_rejects_a_duplicate_name(client: TestClient) -> None:
    created = _folder(client, "  Methods ")
    assert created["name"] == "Methods"
    assert created["study_count"] == 0
    names = [folder["name"] for folder in client.get("/research/folders").json()]
    assert names[0] == "Library"
    assert "Methods" in names
    again = client.post("/research/folders", json={"name": "methods"})
    assert again.status_code == 409


def test_upload_and_library_stay_in_the_chosen_folder(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    uploaded = client.post(
        "/research/papers",
        data={"folder_id": str(methods["id"])},
        files=[("files", ("notes.pdf", b"%PDF-1.4\n", "application/pdf"))],
    )
    assert uploaded.status_code == 201, uploaded.text
    paper_id = uploaded.json()[0]["id"]
    assert uploaded.json()[0]["folder_id"] == methods["id"]

    in_methods = client.get("/research/studies", params={"folder_id": methods["id"]}).json()
    library = client.get("/research/folders").json()
    library_id = next(folder["id"] for folder in library if folder["name"] == "Library")
    in_library = client.get("/research/studies", params={"folder_id": library_id}).json()
    assert [study["id"] for study in in_methods] == [paper_id]
    assert in_library == []


def test_reference_leads_join_the_papers_folder(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    study_id = research_store.create_paper_upload("a.pdf", b"%PDF-1.4\n", "parse", methods["id"])
    research_store.apply_parse(
        study_id,
        ParsedPaper(
            title="Uploaded",
            authors=["Ada"],
            year=2020,
            doi=None,
            abstract="",
            sections=[ParsedSection(head="Body", text="text")],
            references=[
                ParsedReference(
                    key="r1",
                    title="Earlier work",
                    authors=["Grace"],
                    year=2010,
                    venue=None,
                    doi="10.1000/earlier",
                    arxiv_id=None,
                    raw="Grace. Earlier work. 2010.",
                )
            ],
        ),
    )
    conn = get_connection()
    try:
        lead = conn.execute("SELECT folder_id FROM studies WHERE state = 'lead'").fetchone()
    finally:
        conn.close()
    assert int(lead["folder_id"]) == methods["id"]


def test_identity_does_not_cross_folders(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    theory = _folder(client, "Theory")
    first = _paper(methods["id"], "Shared title", "one")
    second = _paper(theory["id"], "Shared title", "two")
    conn = get_connection()
    try:
        conn.execute("UPDATE studies SET doi = '10.1000/same' WHERE id IN (?, ?)", (first, second))
        conn.commit()
    finally:
        conn.close()
    assert research_store.find_same_study(first, doi="10.1000/same", arxiv_id=None, openalex_id=None) is None
    home = _paper(methods["id"], "Another copy", "three")
    conn = get_connection()
    try:
        conn.execute("UPDATE studies SET doi = '10.1000/same' WHERE id = ?", (home,))
        conn.commit()
    finally:
        conn.close()
    assert research_store.find_same_study(home, doi="10.1000/same", arxiv_id=None, openalex_id=None)[0] == first


def test_ask_reads_only_the_open_folder(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(research_ask, "embed_texts", _unit(1))
    methods = _folder(client, "Methods")
    theory = _folder(client, "Theory")
    _paper(methods["id"], "Methods paper", "zephyr quartz shared boundary")
    _paper(theory["id"], "Theory paper", "cobalt marble shared boundary")

    inside = research_ask.plan_ask("zephyr quartz shared boundary", folder_id=methods["id"], embed=_unit(1))
    assert inside.grounded
    assert {citation.study_title for citation in inside.citations} == {"Methods paper"}

    outside = research_ask.plan_ask(
        "zephyr quartz shared boundary",
        study_ids=[inside.citations[0].study_id],
        folder_id=theory["id"],
        embed=_unit(1),
    )
    assert outside.grounded is False

    response = client.post(
        "/research/ask",
        json={"question": "zephyr quartz shared boundary", "folder_id": theory["id"]},
    )
    assert response.status_code == 200, response.text
    assert "I don't have that in these papers." in response.text


def test_empty_folder_can_be_deleted_and_the_last_one_cannot(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    assert client.delete(f"/research/folders/{methods['id']}").status_code == 204
    library_id = client.get("/research/folders").json()[0]["id"]
    refused = client.delete(f"/research/folders/{library_id}")
    assert refused.status_code == 409
    _paper(library_id, "Kept", "text")
    extra = _folder(client, "Extra")
    busy = client.delete(f"/research/folders/{library_id}")
    assert busy.status_code == 409
    assert client.delete(f"/research/folders/{extra['id']}").status_code == 204


def test_migration_puts_existing_studies_in_library(client: TestClient) -> None:
    migrate_down(15)
    conn = get_connection()
    try:
        conn.execute("INSERT INTO studies (state, title, created_at) VALUES ('paper', 'Already here', 't')")
        conn.commit()
    finally:
        conn.close()
    migrate()
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT f.name FROM studies s
            JOIN research_folders f ON f.id = s.folder_id
            WHERE s.title = 'Already here'
            """
        ).fetchone()
    finally:
        conn.close()
    assert row["name"] == "Library"


def _folder_of(study_id: int) -> int:
    conn = get_connection()
    try:
        return int(conn.execute("SELECT folder_id FROM studies WHERE id = ?", (study_id,)).fetchone()[0])
    finally:
        conn.close()


def _lead(folder_id: int, title: str) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO studies (state, title, created_at, folder_id) VALUES ('lead', ?, 't', ?)",
            (title, folder_id),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def _cite(paper_id: int, lead_id: int) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO cites (from_study_id, to_study_id, raw_reference)
            VALUES (?, ?, '')
            """,
            (paper_id, lead_id),
        )
        conn.commit()
    finally:
        conn.close()


def test_move_paper_changes_folder_and_takes_only_its_own_leads(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    library_id = next(folder["id"] for folder in client.get("/research/folders").json() if folder["name"] == "Library")
    paper = _paper(library_id, "Moved", "zephyr quartz shared boundary")
    other = _paper(library_id, "Stays", "cobalt marble shared boundary")
    own_lead = _lead(library_id, "Only the moved paper")
    shared = _lead(library_id, "Used by both")
    _cite(paper, own_lead)
    _cite(paper, shared)
    _cite(other, shared)

    moved = client.patch(f"/research/studies/{paper}/folder", json={"folder_id": methods["id"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["folder_id"] == methods["id"]
    assert _folder_of(paper) == methods["id"]
    assert _folder_of(own_lead) == methods["id"]
    assert _folder_of(shared) == library_id
    assert _folder_of(other) == library_id

    in_methods = client.get("/research/studies", params={"state": "paper", "folder_id": methods["id"]}).json()
    in_library = client.get("/research/studies", params={"state": "paper", "folder_id": library_id}).json()
    assert [study["id"] for study in in_methods] == [paper]
    assert other in [study["id"] for study in in_library]
    assert paper not in [study["id"] for study in in_library]

    here = research_ask.plan_ask("zephyr quartz shared boundary", folder_id=methods["id"], embed=_unit(1))
    assert {citation.study_title for citation in here.citations} == {"Moved"}
    left = research_ask.plan_ask("zephyr quartz shared boundary", folder_id=library_id, embed=_unit(1))
    assert left.grounded is False


def test_move_refuses_a_lead_a_missing_folder_and_a_busy_paper(client: TestClient) -> None:
    methods = _folder(client, "Methods")
    library_id = next(folder["id"] for folder in client.get("/research/folders").json() if folder["name"] == "Library")
    lead = _lead(library_id, "Not a PDF")
    assert client.patch(f"/research/studies/{lead}/folder", json={"folder_id": methods["id"]}).status_code == 404
    paper = _paper(library_id, "Busy", "text")
    assert client.patch(f"/research/studies/{paper}/folder", json={"folder_id": 9999}).status_code == 404
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO research_jobs (study_id, status, step, created_at, updated_at)
            VALUES (?, 'running', 'extract', 't', 't')
            """,
            (paper,),
        )
        conn.commit()
    finally:
        conn.close()
    refused = client.patch(f"/research/studies/{paper}/folder", json={"folder_id": methods["id"]})
    assert refused.status_code == 409
    assert _folder_of(paper) == library_id


def test_a_renamed_paper_keeps_its_title(client: TestClient) -> None:
    library_id = next(folder["id"] for folder in client.get("/research/folders").json() if folder["name"] == "Library")
    paper = _paper(library_id, "filename-stem", "text")
    renamed = client.patch(f"/research/studies/{paper}/title", json={"title": "  The name I want  "})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "The name I want"
    listed = client.get("/research/studies", params={"state": "paper", "folder_id": library_id}).json()
    assert listed[0]["title"] == "The name I want"

    research_store.apply_parse(
        paper,
        ParsedPaper(
            title="Parsed title from the PDF",
            authors=["Ada"],
            year=2024,
            doi="10.1/keep",
            abstract="From the PDF.",
            sections=[],
            references=[],
        ),
    )
    research_store.apply_work(
        paper,
        title="Canonical title",
        authors=["Ada"],
        year=2024,
        venue="Venue",
        doi="10.1/keep",
        openalex_id=None,
        oa_url=None,
    )
    assert client.get(f"/research/studies/{paper}").json()["title"] == "The name I want"

    untouched = _paper(library_id, "still-the-file", "text")
    research_store.apply_parse(
        untouched,
        ParsedPaper(
            title="Parsed title",
            authors=[],
            year=None,
            doi=None,
            abstract="",
            sections=[],
            references=[],
        ),
    )
    assert client.get(f"/research/studies/{untouched}").json()["title"] == "Parsed title"

    lead = _lead(library_id, "Not a PDF")
    assert client.patch(f"/research/studies/{lead}/title", json={"title": "Nope"}).status_code == 404
    assert client.patch(f"/research/studies/{paper}/title", json={"title": "   "}).status_code == 422
