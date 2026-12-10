"""Pydantic models for notes, topics, points, tags, and Research Track Studies."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

NoteKind = Literal["typed", "voice", "ink", "clip"]
NOTE_KINDS: tuple[NoteKind, ...] = ("typed", "voice", "ink", "clip")
ExtractStatus = Literal["idle", "pending", "running", "done", "error"]
EXTRACT_STATUSES: tuple[ExtractStatus, ...] = ("idle", "pending", "running", "done", "error")
ContextStatus = Literal["none", "suggested", "accepted", "dismissed"]
CONTEXT_STATUSES: tuple[ContextStatus, ...] = ("none", "suggested", "accepted", "dismissed")


class NoteCreate(BaseModel):
    title: str = Field(min_length=1)
    source: str = ""
    raw_text: str = Field(min_length=1)
    x: float | None = None
    y: float | None = None
    # None lands the note in the last-opened Board.
    board_id: int | None = None


class NoteSummary(BaseModel):
    id: int
    title: str
    source: str
    created_at: str
    x: float = 240.0
    y: float = 180.0
    z: int = 0
    color: str | None = None
    kind: NoteKind = "typed"
    pinned: bool = False
    extract_status: ExtractStatus = "idle"
    # Set on notes sent from a Research Track Claim: the Paper chip's back-link.
    study_id: int | None = None
    claim_id: int | None = None
    study_title: str | None = None
    board_id: int | None = None


class Point(BaseModel):
    id: int
    topic_id: int
    text: str
    order_idx: int
    context: str | None = None
    context_status: ContextStatus = "none"


class PointPatch(BaseModel):
    """Partial update for a point's additive AI context. Never touches `text`."""

    context: str | None = Field(default=None, min_length=1)
    context_status: Literal["accepted", "dismissed"] | None = None

    @field_validator("context", mode="before")
    @classmethod
    def _strip_context(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class Tag(BaseModel):
    id: int
    topic_id: int
    tag: str


class Topic(BaseModel):
    id: int
    note_id: int
    title: str
    order_idx: int
    points: list[Point] = Field(default_factory=list)
    tags: list[Tag] = Field(default_factory=list)


class NoteDetail(NoteSummary):
    raw_text: str
    topics: list[Topic] = Field(default_factory=list)
    ink_json: str | None = None


class NotePatch(BaseModel):
    """Partial update. Unset fields are left unchanged."""

    x: float | None = None
    y: float | None = None
    z: int | None = None
    color: str | None = None
    kind: NoteKind | None = None
    pinned: bool | None = None
    ink_json: str | None = None
    title: str | None = Field(default=None, min_length=1)
    source: str | None = None
    raw_text: str | None = Field(default=None, min_length=1)


class LinkSuggestion(BaseModel):
    note_id: int
    title: str
    score: float
    reason: Literal["embedding", "shared-tag"]


class ConnectionCreate(BaseModel):
    from_note_id: int
    to_note_id: int
    kind: str = "link"


class Connection(BaseModel):
    id: int
    from_note_id: int
    to_note_id: int
    kind: str
    created_at: str


class ExtractedTopic(BaseModel):
    """LLM output for one topic, before it is persisted."""

    title: str = Field(min_length=1)
    points: list[str] = Field(min_length=1)
    tags: list[str] = Field(min_length=1)

    @field_validator("title", mode="before")
    @classmethod
    def _strip_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("points")
    @classmethod
    def _clean_points(cls, values: list[str]) -> list[str]:
        return [item.strip() for item in values if item.strip()]

    @field_validator("tags")
    @classmethod
    def _kebab_tags(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in values:
            tag = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
            if tag and tag not in cleaned:
                cleaned.append(tag)
        return cleaned


class ExtractionPayload(BaseModel):
    topics: list[ExtractedTopic] = Field(min_length=1)


class PointAddition(BaseModel):
    """LLM context attached to an existing point. Never includes replacement text."""

    point_id: int
    context: str = Field(min_length=1)

    @field_validator("context", mode="before")
    @classmethod
    def _strip_context(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class EnrichmentPayload(BaseModel):
    additions: list[PointAddition] = Field(default_factory=list)


class RephrasedNote(BaseModel):
    """LLM rewrite of a terse jot into a clearer note."""

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)

    @field_validator("title", "body", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class SearchHit(BaseModel):
    chunk_id: int
    note_id: int
    topic_id: int | None
    text: str
    score: float


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    k: int = Field(default=5, ge=1, le=20)
    note_ids: list[int] | None = None
    board_id: int | None = None

    @field_validator("note_ids")
    @classmethod
    def _positive_unique_ids(cls, value: list[int] | None) -> list[int] | None:
        if not value:
            return None
        cleaned: list[int] = []
        for item in value:
            if item >= 1 and item not in cleaned:
                cleaned.append(item)
        return cleaned or None


class Citation(BaseModel):
    note_id: int
    note_title: str
    topic_id: int | None
    topic_title: str | None
    score: float


class BundleTopic(BaseModel):
    title: str = Field(min_length=1)
    points: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class BundleNote(BaseModel):
    title: str = Field(min_length=1)
    source: str = ""
    raw_text: str = Field(min_length=1)
    created_at: str | None = None
    topics: list[BundleTopic] = Field(default_factory=list)


class NoteBundle(BaseModel):
    format: str = "note-atlas.note"
    version: int = 1
    note: BundleNote


class MarkdownImport(BaseModel):
    format: str = "markdown"
    text: str = Field(min_length=1)


# Research Track: a Study is a Lead (no PDF) or a Paper.
StudyState = Literal["lead", "paper"]
JobStatus = Literal["queued", "running", "done", "failed"]
ReferencesStatus = Literal["ok", "unavailable"]
ResolveStatus = Literal["pending", "running", "done", "waiting_budget", "off", "failed"]


class ResearchJob(BaseModel):
    status: JobStatus
    step: str
    error: str | None = None
    queue_position: int | None = None


class ResearchFolder(BaseModel):
    """A named group of Studies. Ask reads only the Papers in this Folder."""

    id: int
    name: str
    created_at: str
    study_count: int


class ResearchFolderName(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class StudySummary(BaseModel):
    id: int
    state: StudyState
    title: str
    folder_id: int | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    openalex_id: str | None = None
    oa_url: str | None = None
    reference_count: int = 0
    references_status: ReferencesStatus | None = None
    resolve_status: ResolveStatus | None = None
    resolve_after: str | None = None
    job: ResearchJob | None = None
    created_at: str


class ReferenceItem(BaseModel):
    study_id: int
    state: StudyState
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    oa_url: str | None = None
    raw_reference: str = ""
    mention_count: int = 0


ParentMark = Literal["pinned", "unpinned"]


class ParentItem(BaseModel):
    study_id: int
    state: StudyState
    title: str
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    oa_url: str | None = None
    mention_count: int = 0
    score: float | None = None
    reason: str | None = None
    mark: ParentMark | None = None
    is_parent: bool = False


class ParentMarkUpdate(BaseModel):
    mark: ParentMark | None = None


class LeadDismissal(BaseModel):
    dismissed: bool = True


LeadKind = Literal["sibling", "ancestor"]
LeadsStatus = Literal["pending", "running", "done", "failed", "waiting_budget"]


class LeadItem(BaseModel):
    """A Sibling or Ancestor of one Paper, in rank order."""

    study_id: int
    state: StudyState
    title: str
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    oa_url: str | None = None
    kind: LeadKind
    hop: int = 1
    shared: int = 0
    similarity: float | None = None
    fwci: float | None = None
    via: list[int] = Field(default_factory=list)


class PossibleMatch(BaseModel):
    study_id: int
    state: StudyState
    title: str
    year: int | None = None
    authors: list[str] = Field(default_factory=list)


class IdentityDecision(BaseModel):
    same: bool


ScholarlySource = Literal["openalex", "s2"]


class ApiStatus(BaseModel):
    enabled: bool
    # The source Papers resolve against, and the ones selectable (S2 needs the user's key).
    source: ScholarlySource = "openalex"
    sources: list[ScholarlySource] = Field(default_factory=lambda: ["openalex"])
    openalex_key: bool
    s2_key: bool
    remaining_usd: float | None = None
    limit_usd: float | None = None
    reset_at: str | None = None
    waiting: int = 0


class ApiToggle(BaseModel):
    enabled: bool | None = None
    source: ScholarlySource | None = None


ClaimKind = Literal["contribution", "limitation"]
ClaimAuthor = Literal["paper", "reader"]


class Claim(BaseModel):
    id: int
    kind: ClaimKind
    author: ClaimAuthor
    text: str
    quote: str | None = None
    edited: bool = False
    original_text: str | None = None
    stale: bool = False
    sent_note_id: int | None = None
    # The Board the sent note is on now (it can be moved).
    sent_board_id: int | None = None


class ClaimCreate(BaseModel):
    kind: Literal["limitation"] = "limitation"
    text: str = Field(min_length=1, max_length=2000)


class BoardNoteCount(BaseModel):
    board_id: int | None
    board_name: str
    notes: int


class PaperDeletionImpact(BaseModel):
    """What deleting a Paper takes with it, shown before the user confirms."""

    study_id: int
    title: str
    contributions: int
    limitations: int
    reader_limitations: int
    board_notes: list[BoardNoteCount]
    strings: int
    references: int
    orphan_leads: int
    cited_by: int
    kept_as_lead: bool
    has_pdf: bool
    figures: int
    processing: bool


class PaperTitle(BaseModel):
    """The name the user wants this Paper to show."""

    title: str = Field(min_length=1, max_length=1000)

    @field_validator("title")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("title must not be blank")
        return stripped


class StudyFolderUpdate(BaseModel):
    """Move an uploaded Paper into this Folder."""

    folder_id: int


class ReextractAll(BaseModel):
    queued: int
    busy: int


class ResearchAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    # The Papers ticked in the open Folder. None or empty means every Paper in that Folder
    # when folder_id is set, and the whole Library when it is not.
    study_ids: list[int] | None = None
    # When set, retrieval never leaves this Folder.
    folder_id: int | None = None


class ResearchCitation(BaseModel):
    """Context entry `number` of a Research Ask answer: one field or one Claim of one Paper."""

    number: int
    study_id: int
    study_title: str
    field: str | None = None
    claim_id: int | None = None
    label: str
    text: str
    score: float


class SendToBoard(BaseModel):
    """Where the board's view was centred last, in board coordinates (if known)."""

    x: float | None = None
    y: float | None = None
    # None sends to the last-opened Board.
    board_id: int | None = None


class ClaimPatch(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class PaperFigureInfo(BaseModel):
    """One captioned figure taken from a Paper's PDF."""

    number: int
    caption: str


class StudyDetail(StudySummary):
    abstract: str | None = None
    original_filename: str | None = None
    research_question: str | None = None
    method: str | None = None
    key_results: str | None = None
    scope: str | None = None
    framework: str | None = None
    framework_figure: str | None = None
    results_figure: str | None = None
    figures: list[PaperFigureInfo] = Field(default_factory=list)
    tables: list[PaperFigureInfo] = Field(default_factory=list)
    extraction_model: str | None = None
    extraction_parser: str | None = None
    extracted_at: str | None = None
    resolve_error: str | None = None
    possible_match: PossibleMatch | None = None
    claims: list[Claim] = Field(default_factory=list)
    parents: list[ParentItem] = Field(default_factory=list)
    siblings: list[LeadItem] = Field(default_factory=list)
    ancestors: list[LeadItem] = Field(default_factory=list)
    leads_status: LeadsStatus | None = None
    leads_error: str | None = None
    leads_after: str | None = None
    leads_api_off: bool = False
    references: list[ReferenceItem] = Field(default_factory=list)


class Board(BaseModel):
    """A container for one domain of knowledge: its Notes, canvas, and Files folders."""

    id: int
    name: str
    slug: str
    description: str | None = None
    created_at: str
    last_opened_at: str | None = None
    note_count: int = 0
    folder_count: int = 0


class BoardCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name is required")
        return cleaned


class BoardPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name is required")
        return cleaned


class NoteMove(BaseModel):
    board_id: int
