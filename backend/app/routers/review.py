"""Review workspace HTTP API: the user's Manuscripts and their Review Reports."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Response, UploadFile

from app.review import jobs, store, venues
from app.review.models import ManuscriptDetail, ManuscriptSummary, SjrStatus

router = APIRouter(prefix="/review", tags=["review"])

_KINDS = {".pdf": "pdf", ".docx": "docx"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _start(manuscript_id: int) -> None:
    store.queue_run(manuscript_id, jobs.first_step(), jobs.models_used())
    jobs.worker.notify()


@router.post("/manuscripts", response_model=ManuscriptSummary, status_code=201)
async def upload_manuscript(file: UploadFile) -> ManuscriptSummary:
    filename = Path(file.filename or "manuscript").name
    kind = _KINDS.get(Path(filename).suffix.lower())
    if kind is None:
        raise HTTPException(status_code=400, detail="upload a PDF or a Word .docx file")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="the file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="the file is larger than 50 MB")
    manuscript_id = store.create_manuscript(Path(filename).stem, filename, kind, data)
    _start(manuscript_id)
    detail = store.get_manuscript(manuscript_id)
    assert detail is not None
    return ManuscriptSummary(**detail.model_dump(include=set(ManuscriptSummary.model_fields)))


@router.get("/manuscripts", response_model=list[ManuscriptSummary])
def list_manuscripts() -> list[ManuscriptSummary]:
    return store.list_manuscripts()


@router.get("/manuscripts/{manuscript_id}", response_model=ManuscriptDetail)
def get_manuscript(manuscript_id: int) -> ManuscriptDetail:
    detail = store.get_manuscript(manuscript_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="manuscript not found")
    return detail


@router.post("/manuscripts/{manuscript_id}/run", response_model=ManuscriptDetail)
def run_review(manuscript_id: int) -> ManuscriptDetail:
    """A fresh Review Report; earlier ones are kept."""
    if store.manuscript_kind(manuscript_id) is None:
        raise HTTPException(status_code=404, detail="manuscript not found")
    if store.has_active_job(manuscript_id):
        raise HTTPException(status_code=409, detail="a review is already running for this manuscript")
    _start(manuscript_id)
    return get_manuscript(manuscript_id)


@router.post("/manuscripts/{manuscript_id}/retry", response_model=ManuscriptDetail)
def retry_review(manuscript_id: int) -> ManuscriptDetail:
    if not store.retry_job(manuscript_id):
        raise HTTPException(status_code=409, detail="nothing to retry")
    jobs.worker.notify()
    return get_manuscript(manuscript_id)


@router.delete("/manuscripts/{manuscript_id}", status_code=204)
def delete_manuscript(manuscript_id: int) -> Response:
    if not store.delete_manuscript(manuscript_id):
        raise HTTPException(status_code=404, detail="manuscript not found")
    return Response(status_code=204)


@router.get("/sjr", response_model=SjrStatus)
def sjr_status() -> SjrStatus:
    return venues.sjr_status()


@router.post("/sjr", response_model=SjrStatus)
async def import_sjr(file: UploadFile) -> SjrStatus:
    """Replace the journal list with a SCImago export the user downloaded."""
    data = await file.read()
    try:
        return venues.import_sjr(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
