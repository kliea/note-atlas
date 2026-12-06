"""API shapes for the Review workspace. Report sections stay plain dicts: each step owns its own shape."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

JobStatus = Literal["queued", "running", "failed", "done"]


class ReviewJob(BaseModel):
    id: int
    step: str
    status: JobStatus
    error: str | None = None
    updated_at: str


class ManuscriptSummary(BaseModel):
    id: int
    title: str
    filename: str
    kind: Literal["pdf", "docx"]
    created_at: str
    job: ReviewJob | None = None


class ReviewReport(BaseModel):
    id: int
    created_at: str
    models: dict[str, str]
    ai: dict[str, Any] | None = None
    similarity: dict[str, Any] | None = None
    venues: dict[str, Any] | None = None
    assessment: dict[str, Any] | None = None


class ManuscriptSection(BaseModel):
    head: str
    text: str


class ManuscriptDetail(ManuscriptSummary):
    abstract: str = ""
    sections: list[ManuscriptSection] = []
    word_count: int = 0
    report: ReviewReport | None = None


class SjrStatus(BaseModel):
    loaded: bool
    venues: int
    year: int | None = None
