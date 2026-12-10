"""Research Track HTTP API: upload Papers and browse the Library."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Query, Response, UploadFile

import json
from collections.abc import Iterator

from fastapi.responses import FileResponse, StreamingResponse

from app import openalex, research_ask, research_store, scholarly, sources
from app.ambient import ingest_note
from app.db import create_note, delete_note
from app.llm import LlmError
from app.config import openalex_api_key, s2_api_key
from app.models import (
    ApiStatus,
    ApiToggle,
    Claim,
    ClaimCreate,
    ClaimPatch,
    IdentityDecision,
    LeadDismissal,
    NoteCreate,
    PaperDeletionImpact,
    ParentMarkUpdate,
    ReextractAll,
    ResearchAskRequest,
    ResearchFolder,
    ResearchFolderName,
    PaperTitle,
    SendToBoard,
    StudyFolderUpdate,
    StudyDetail,
    StudySummary,
)
from app.research_jobs import FIRST_STEP, resolver, worker

router = APIRouter(prefix="/research", tags=["research"])

_MAX_PDF_BYTES = 100 * 1024 * 1024


@router.get("/folders", response_model=list[ResearchFolder])
def list_folders() -> list[ResearchFolder]:
    return research_store.list_folders()


@router.post("/folders", response_model=ResearchFolder, status_code=201)
def create_folder(body: ResearchFolderName) -> ResearchFolder:
    try:
        return research_store.create_folder(body.name)
    except research_store.FolderNameTaken as exc:
        raise HTTPException(status_code=409, detail=f"A folder named {body.name} already exists") from exc


@router.patch("/folders/{folder_id}", response_model=ResearchFolder)
def rename_folder(folder_id: int, body: ResearchFolderName) -> ResearchFolder:
    try:
        folder = research_store.rename_folder(folder_id, body.name)
    except research_store.FolderNameTaken as exc:
        raise HTTPException(status_code=409, detail=f"A folder named {body.name} already exists") from exc
    if folder is None:
        raise HTTPException(status_code=404, detail="folder not found")
    return folder


@router.delete("/folders/{folder_id}", status_code=204)
def delete_folder(folder_id: int) -> Response:
    """Remove an empty Folder. The last Folder, and any Folder that still has Studies, stay."""
    try:
        deleted = research_store.delete_folder(folder_id)
    except research_store.LastFolder as exc:
        raise HTTPException(status_code=409, detail="Keep at least one folder") from exc
    except research_store.FolderNotEmpty as exc:
        raise HTTPException(status_code=409, detail="This folder still has studies") from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="folder not found")
    return Response(status_code=204)


@router.post("/papers", response_model=list[StudySummary], status_code=201)
async def upload_papers(
    files: list[UploadFile],
    folder_id: int | None = Form(None),
) -> list[StudySummary]:
    """Store each PDF as a Paper in this Folder and queue it; parsing happens in the background."""
    payloads: list[tuple[str, bytes]] = []
    for upload in files:
        data = await upload.read()
        name = upload.filename or "paper.pdf"
        if not data.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail=f"{name} is not a PDF")
        if len(data) > _MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail=f"{name} is larger than 100 MB")
        payloads.append((name, data))
    if not payloads:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if folder_id is not None and research_store.get_folder(folder_id) is None:
        raise HTTPException(status_code=404, detail="folder not found")

    created: list[StudySummary] = []
    for name, data in payloads:
        study_id = research_store.create_paper_upload(name, data, FIRST_STEP, folder_id)
        study = research_store.get_study(study_id)
        if study is not None:
            created.append(study)
    worker.notify()
    return created


@router.get("/studies", response_model=list[StudySummary])
def list_studies(
    state: Literal["all", "paper", "lead"] = "all",
    q: str = Query(default="", max_length=200),
    folder_id: int | None = None,
) -> list[StudySummary]:
    if folder_id is not None and research_store.get_folder(folder_id) is None:
        raise HTTPException(status_code=404, detail="folder not found")
    return research_store.list_studies(state, q, folder_id)


@router.get("/studies/{study_id}/file")
def study_file(study_id: int) -> FileResponse:
    """The PDF the user uploaded for this Paper, shown in the reader rather than downloaded."""
    study = research_store.get_study(study_id)
    path = research_store.pdf_path(study_id)
    if study is None or study.state != "paper" or not path.is_file():
        raise HTTPException(status_code=404, detail="uploaded file not found")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=study.original_filename or f"{study_id}.pdf",
        content_disposition_type="inline",
    )


@router.get("/studies/{study_id}/figure/{role}")
def study_figure(study_id: int, role: Literal["framework", "results"]) -> FileResponse:
    """The framework figure, or a legacy single results figure."""
    path = research_store.figure_path(study_id, role)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="figure not found")
    return FileResponse(path, media_type="image/png")


@router.get("/studies/{study_id}/tables/{number}")
def study_paper_table(study_id: int, number: int) -> FileResponse:
    """One table from this Paper's PDF."""
    if number < 1:
        raise HTTPException(status_code=404, detail="table not found")
    path = research_store.table_file(study_id, number)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="table not found")
    return FileResponse(path, media_type="image/png")


@router.get("/studies/{study_id}/figures/{number}")
def study_paper_figure(study_id: int, number: int) -> FileResponse:
    """One captioned figure from this Paper's PDF."""
    if number < 1:
        raise HTTPException(status_code=404, detail="figure not found")
    path = research_store.figure_file(study_id, number)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="figure not found")
    return FileResponse(path, media_type="image/png")


@router.patch("/studies/{study_id}/title", response_model=StudyDetail)
def rename_study(study_id: int, body: PaperTitle) -> StudyDetail:
    """Rename an uploaded Paper. Later parse and resolution keep this title."""
    if not research_store.rename_paper(study_id, body.title):
        raise HTTPException(status_code=404, detail="paper not found")
    study = research_store.get_study(study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="paper not found")
    return study


@router.patch("/studies/{study_id}/folder", response_model=StudyDetail)
def move_study_folder(study_id: int, body: StudyFolderUpdate) -> StudyDetail:
    """Move an uploaded PDF into another Folder. Leads only this Paper uses move with it."""
    if research_store.get_folder(body.folder_id) is None:
        raise HTTPException(status_code=404, detail="folder not found")
    try:
        moved = research_store.move_paper(study_id, body.folder_id)
    except research_store.PaperBusy as exc:
        raise HTTPException(status_code=409, detail="This paper is still being processed") from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="folder not found") from exc
    if not moved:
        raise HTTPException(status_code=404, detail="paper not found")
    study = research_store.get_study(study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="paper not found")
    return study


@router.get("/studies/{study_id}", response_model=StudyDetail)
def get_study(study_id: int) -> StudyDetail:
    study = research_store.get_study(study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="study not found")
    return study


@router.get("/studies/{study_id}/deletion-impact", response_model=PaperDeletionImpact)
def deletion_impact(study_id: int) -> PaperDeletionImpact:
    """What deleting this Paper would remove, for the confirmation dialog."""
    impact = research_store.deletion_impact(study_id)
    if impact is None:
        raise HTTPException(status_code=404, detail="paper not found")
    return impact


@router.delete("/studies/{study_id}", status_code=204)
def delete_paper(study_id: int) -> Response:
    """Delete a Paper and cascade to its Claims, board notes, index, and files."""
    impact = research_store.deletion_impact(study_id)
    if impact is None:
        raise HTTPException(status_code=404, detail="paper not found")
    if impact.processing:
        raise HTTPException(status_code=409, detail="this paper is being processed; try again when it finishes")
    research_store.delete_paper(study_id)
    return Response(status_code=204)


@router.post("/studies/{study_id}/retry", response_model=StudyDetail)
def retry_study(study_id: int) -> StudyDetail:
    """Re-queue a failed job; it resumes from the step that failed."""
    if not research_store.retry_job(study_id):
        raise HTTPException(status_code=409, detail="no failed job for this study")
    worker.notify()
    study = research_store.get_study(study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="study not found")
    return study


@router.post("/studies/{study_id}/claims", response_model=Claim, status_code=201)
def add_claim(study_id: int, payload: ClaimCreate) -> Claim:
    """Add the reader's own Limitation to a Paper."""
    claim = research_store.add_reader_claim(study_id, payload.kind, payload.text)
    if claim is None:
        raise HTTPException(status_code=404, detail="paper not found")
    research_ask.reindex_quietly(study_id)
    return claim


@router.patch("/claims/{claim_id}", response_model=Claim)
def edit_claim(claim_id: int, payload: ClaimPatch) -> Claim:
    claim = research_store.edit_claim(claim_id, payload.text)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")
    research_ask.reindex_quietly(research_store.claim_study_id(claim_id))
    return claim


@router.post("/claims/{claim_id}/keep", response_model=Claim)
def keep_claim(claim_id: int) -> Claim:
    """Keep a Claim that re-extraction flagged as "not in the latest extraction"."""
    claim = research_store.keep_claim(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")
    return claim


@router.delete("/claims/{claim_id}", status_code=204)
def delete_claim(claim_id: int) -> Response:
    study_id = research_store.claim_study_id(claim_id)
    if not research_store.delete_claim(claim_id):
        raise HTTPException(status_code=404, detail="claim not found")
    research_ask.reindex_quietly(study_id)
    return Response(status_code=204)


def _as_float(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


@router.get("/api-status", response_model=ApiStatus)
def api_status() -> ApiStatus:
    """What the header pill shows: whether the scholarly API is on, and today's OpenAlex budget."""
    budget = openalex.budget()
    return ApiStatus(
        enabled=scholarly.api_enabled(),
        source=sources.active().name,
        sources=sources.available(),
        openalex_key=bool(openalex_api_key()),
        s2_key=bool(s2_api_key()),
        remaining_usd=_as_float(budget["remaining_usd"]),
        limit_usd=_as_float(budget["limit_usd"]),
        reset_at=budget["reset_at"],
        waiting=research_store.count_waiting_for_budget(),
    )


@router.put("/api-status", response_model=ApiStatus)
def set_api_status(payload: ApiToggle) -> ApiStatus:
    if payload.source is not None and payload.source != sources.active().name:
        try:
            sources.choose(payload.source)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Re-resolve every Paper and its Leads against the new source (responses are cached).
        research_store.requeue_resolution(("done", "failed", "waiting_budget"))
        research_store.requeue_leads(("done", "failed", "waiting_budget"))
        resolver.notify()
    if payload.enabled is None:
        return api_status()
    research_store.set_settings({"scholarly_api": "on" if payload.enabled else "off"})
    if payload.enabled:
        research_store.requeue_resolution(("off",))
        # Leads found with the API off came only from the Library; widen them now.
        research_store.requeue_leads(("done", "failed"))
        resolver.notify()
    return api_status()


@router.post("/studies/{study_id}/identity", response_model=StudyDetail)
def decide_identity(study_id: int, payload: IdentityDecision) -> StudyDetail:
    """Answer whether this upload is a Study already in the Library.

    A matching Lead is folded into this Paper. A matching uploaded Paper is kept,
    and this copy is discarded. Either way, 'no' is remembered.
    """
    study = research_store.get_study(study_id)
    if study is None or study.possible_match is None:
        raise HTTPException(status_code=409, detail="no pending match for this study")
    match = study.possible_match
    if payload.same and match.state == "paper":
        kept_id = match.study_id
        research_store.discard_upload(study_id)
        kept = research_store.get_study(kept_id)
        if kept is None:
            raise HTTPException(status_code=404, detail="study not found")
        return kept
    if payload.same:
        research_store.merge_studies(study_id, match.study_id)
        research_store.set_possible_match(study_id, None)
    else:
        research_store.reject_match(study_id, match.study_id)
    updated = research_store.get_study(study_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="study not found")
    return updated


@router.post("/studies/{study_id}/resolve", response_model=StudyDetail)
def retry_resolution(study_id: int) -> StudyDetail:
    study = research_store.get_study(study_id)
    if study is None or study.state != "paper":
        raise HTTPException(status_code=404, detail="paper not found")
    research_store.set_resolve_status(study_id, "pending")
    resolver.notify()
    updated = research_store.get_study(study_id)
    assert updated is not None
    return updated


@router.put("/studies/{paper_id}/parents/{study_id}", response_model=StudyDetail)
def mark_parent(paper_id: int, study_id: int, payload: ParentMarkUpdate) -> StudyDetail:
    """Pin a Reference as a Parent, unpin it, or clear the mark (back to the model's call)."""
    if not research_store.set_parent_mark(paper_id, study_id, payload.mark):
        raise HTTPException(status_code=404, detail="that study is not a reference of this paper")
    study = research_store.get_study(paper_id)
    assert study is not None
    return study


@router.post("/studies/{paper_id}/parents/refresh", response_model=StudyDetail)
def refresh_parents(paper_id: int) -> StudyDetail:
    """Re-run Parent selection in the background. Marks are kept."""
    study = research_store.get_study(paper_id)
    if study is None or study.state != "paper":
        raise HTTPException(status_code=404, detail="paper not found")
    if not research_store.queue_step(paper_id, "parents"):
        raise HTTPException(status_code=409, detail="this paper is already being processed")
    worker.notify()
    updated = research_store.get_study(paper_id)
    assert updated is not None
    return updated


@router.post("/studies/{paper_id}/leads/refresh", response_model=StudyDetail)
def refresh_leads(paper_id: int) -> StudyDetail:
    """Recompute Siblings and Ancestors on the network worker. Dismissals are kept."""
    study = research_store.get_study(paper_id)
    if study is None or study.state != "paper":
        raise HTTPException(status_code=404, detail="paper not found")
    research_store.request_leads(paper_id)
    resolver.notify()
    updated = research_store.get_study(paper_id)
    assert updated is not None
    return updated


@router.put("/studies/{paper_id}/leads/{study_id}", response_model=StudyDetail)
def dismiss_lead(paper_id: int, study_id: int, payload: LeadDismissal) -> StudyDetail:
    """Mark a Sibling or Ancestor "not relevant" for this Paper (or undo that)."""
    if not research_store.set_dismissed(paper_id, study_id, payload.dismissed):
        raise HTTPException(status_code=404, detail="study not found")
    study = research_store.get_study(paper_id)
    assert study is not None
    return study


@router.post("/claims/{claim_id}/send", response_model=StudyDetail, status_code=201)
def send_claim_to_board(claim_id: int, payload: SendToBoard, background: BackgroundTasks) -> StudyDetail:
    """Put a Claim on the board as a verbatim note linked back to its Paper (a snapshot)."""
    found = research_store.claim_for_board(claim_id)
    if found is None:
        raise HTTPException(status_code=404, detail="claim not found")
    claim, study = found
    if claim["sent_note_id"] is not None:
        raise HTTPException(status_code=409, detail="this claim is already on the board")
    title, body = research_store.board_note_text(claim, study)
    centre = (payload.x, payload.y) if payload.x is not None and payload.y is not None else None
    position = research_store.board_position(int(study["id"]), centre)
    try:
        note = create_note(
            NoteCreate(
                title=title,
                source="paper",
                raw_text=body,
                x=position[0] if position else None,
                y=position[1] if position else None,
                board_id=payload.board_id,
            )
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="board not found") from None
    try:
        research_store.link_board_note(note.id, int(study["id"]), claim_id)
    except Exception:
        delete_note(note.id)
        raise
    # Verbatim (no rephrase), but indexed and topic-extracted so it gets related-link suggestions.
    ingest_note(background, note.id, extract=True)
    updated = research_store.get_study(int(study["id"]))
    assert updated is not None
    return updated


def _sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.post("/ask")
def ask_papers(body: ResearchAskRequest) -> StreamingResponse:
    """Answer from the ticked Papers, or every Paper in the Folder when folder_id is set."""
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is required")
    if body.folder_id is not None and research_store.get_folder(body.folder_id) is None:
        raise HTTPException(status_code=404, detail="folder not found")

    def events() -> Iterator[str]:
        try:
            plan = research_ask.plan_ask(question, study_ids=body.study_ids, folder_id=body.folder_id)
            yield _sse(
                "meta",
                {"grounded": plan.grounded, "citations": [c.model_dump() for c in plan.citations]},
            )
            for token in research_ask.stream_answer(plan):
                yield _sse("token", {"text": token})
            yield _sse("done", {})
        except LlmError as exc:
            yield _sse("error", {"detail": str(exc)})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Re-extraction re-runs from the Extraction step (Parents follow, marks kept); the parse and
# its References stay. It is user-triggered only.
_REEXTRACT_FROM = "extract"


@router.post("/studies/{paper_id}/reextract", response_model=StudyDetail)
def reextract_paper(paper_id: int) -> StudyDetail:
    """Re-run extraction; edited, sent, reader, and deleted Claims are respected."""
    study = research_store.get_study(paper_id)
    if study is None or study.state != "paper":
        raise HTTPException(status_code=404, detail="paper not found")
    if study.extracted_at is None:
        raise HTTPException(status_code=409, detail="this paper hasn't been extracted yet")
    if not research_store.queue_step(paper_id, _REEXTRACT_FROM):
        raise HTTPException(status_code=409, detail="this paper is already being processed")
    worker.notify()
    updated = research_store.get_study(paper_id)
    assert updated is not None
    return updated


@router.post("/reextract-all", response_model=ReextractAll)
def reextract_all(folder_id: int | None = None) -> ReextractAll:
    """After a model or parser upgrade: queue every extracted Paper in this Folder that isn't busy.

    With no folder_id, every Folder is queued.
    """
    if folder_id is not None and research_store.get_folder(folder_id) is None:
        raise HTTPException(status_code=404, detail="folder not found")
    queued = busy = 0
    for paper_id in research_store.extracted_paper_ids(folder_id):
        if research_store.queue_step(paper_id, _REEXTRACT_FROM):
            queued += 1
        else:
            busy += 1
    worker.notify()
    return ReextractAll(queued=queued, busy=busy)
