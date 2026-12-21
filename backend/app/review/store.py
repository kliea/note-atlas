"""Manuscripts, their review jobs and Review Reports in notes.db; files in data/manuscripts/."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db import get_connection, resolve_db_path
from app.review.models import (
    ManuscriptDetail,
    ManuscriptSection,
    ManuscriptSummary,
    ReviewJob,
    ReviewReport,
)

# Report columns a step may write; the names are fixed so they can go into SQL.
REPORT_SECTIONS = ("ai", "similarity", "venues", "assessment")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def manuscripts_dir() -> Path:
    """Uploaded Manuscripts live next to the database, apart from Research Papers."""
    path = resolve_db_path().parent / "manuscripts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def source_path(manuscript_id: int, kind: str) -> Path:
    return manuscripts_dir() / f"{manuscript_id}.{kind}"


def parsed_path(manuscript_id: int) -> Path:
    return manuscripts_dir() / f"{manuscript_id}.parsed.json"


def create_manuscript(title: str, filename: str, kind: str, data: bytes) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO manuscripts (title, filename, kind, created_at) VALUES (?, ?, ?, ?)",
            (title, filename, kind, _now()),
        )
        manuscript_id = int(cursor.lastrowid)
        from app.knowledge import register
        register(conn, data, manuscript_id=manuscript_id)
        source_path(manuscript_id, kind).write_bytes(data)
        conn.commit()
    finally:
        conn.close()
    return manuscript_id


def set_title(manuscript_id: int, title: str) -> None:
    conn = get_connection()
    try:
        conn.execute("UPDATE manuscripts SET title = ? WHERE id = ?", (title, manuscript_id))
        conn.commit()
    finally:
        conn.close()


def manuscript_kind(manuscript_id: int) -> str | None:
    conn = get_connection()
    try:
        row = conn.execute("SELECT kind FROM manuscripts WHERE id = ?", (manuscript_id,)).fetchone()
    finally:
        conn.close()
    return str(row["kind"]) if row else None


def _job(row: Any) -> ReviewJob | None:
    if row is None or row["job_id"] is None:
        return None
    return ReviewJob(
        id=int(row["job_id"]),
        step=str(row["step"]),
        status=row["status"],
        error=row["error"],
        updated_at=str(row["updated_at"]),
    )


_SUMMARY_SQL = """
    SELECT m.id, m.title, m.filename, m.kind, m.created_at,
           j.id AS job_id, j.step, j.status, j.error, j.updated_at
    FROM manuscripts m
    LEFT JOIN review_jobs j ON j.id = (
        SELECT id FROM review_jobs WHERE manuscript_id = m.id ORDER BY id DESC LIMIT 1
    )
"""


def _summary(row: Any) -> ManuscriptSummary:
    return ManuscriptSummary(
        id=int(row["id"]),
        title=str(row["title"]),
        filename=str(row["filename"]),
        kind=row["kind"],
        created_at=str(row["created_at"]),
        job=_job(row),
    )


def list_manuscripts() -> list[ManuscriptSummary]:
    conn = get_connection()
    try:
        rows = conn.execute(_SUMMARY_SQL + " ORDER BY m.id DESC").fetchall()
    finally:
        conn.close()
    return [_summary(row) for row in rows]


def read_parsed(manuscript_id: int) -> dict[str, Any] | None:
    path = parsed_path(manuscript_id)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_parsed(manuscript_id: int, parsed: dict[str, Any]) -> None:
    parsed_path(manuscript_id).write_text(json.dumps(parsed), encoding="utf-8")


def _loads(value: Any) -> Any:
    return json.loads(value) if value else None


def latest_report(manuscript_id: int) -> ReviewReport | None:
    return _report("manuscript_id = ? ORDER BY id DESC LIMIT 1", manuscript_id)


def report_for_job(job_id: int) -> ReviewReport | None:
    return _report("job_id = ?", job_id)


def _report(where: str, value: int) -> ReviewReport | None:
    conn = get_connection()
    try:
        row = conn.execute(f"SELECT * FROM review_reports WHERE {where}", (value,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return ReviewReport(
        id=int(row["id"]),
        created_at=str(row["created_at"]),
        models=json.loads(row["models_json"] or "{}"),
        ai=_loads(row["ai_json"]),
        similarity=_loads(row["similarity_json"]),
        venues=_loads(row["venues_json"]),
        assessment=_loads(row["assessment_json"]),
    )


def get_manuscript(manuscript_id: int) -> ManuscriptDetail | None:
    conn = get_connection()
    try:
        row = conn.execute(_SUMMARY_SQL + " WHERE m.id = ?", (manuscript_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    summary = _summary(row)
    parsed = read_parsed(manuscript_id) or {}
    sections = [ManuscriptSection(**s) for s in parsed.get("sections", [])]
    words = sum(len(s.text.split()) for s in sections) + len(str(parsed.get("abstract", "")).split())
    return ManuscriptDetail(
        **summary.model_dump(),
        abstract=str(parsed.get("abstract", "")),
        sections=sections,
        word_count=words,
        report=latest_report(manuscript_id),
    )


def delete_manuscript(manuscript_id: int) -> bool:
    kind = manuscript_kind(manuscript_id)
    if kind is None:
        return False
    conn = get_connection()
    try:
        conn.execute("DELETE FROM manuscripts WHERE id = ?", (manuscript_id,))
        conn.commit()
    finally:
        conn.close()
    for path in manuscripts_dir().glob(f"{manuscript_id}.*"):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    return True


def queue_run(manuscript_id: int, first_step: str, models: dict[str, str]) -> int:
    """A new job and an empty Review Report for it; earlier reports are kept."""
    now = _now()
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO review_jobs (manuscript_id, step, status, created_at, updated_at) VALUES (?, ?, 'queued', ?, ?)",
            (manuscript_id, first_step, now, now),
        )
        job_id = int(cursor.lastrowid)
        conn.execute(
            "INSERT INTO review_reports (manuscript_id, job_id, created_at, models_json) VALUES (?, ?, ?, ?)",
            (manuscript_id, job_id, now, json.dumps(models)),
        )
        conn.commit()
    finally:
        conn.close()
    return job_id


def has_active_job(manuscript_id: int) -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM review_jobs WHERE manuscript_id = ? AND status IN ('queued', 'running')",
            (manuscript_id,),
        ).fetchone()
    finally:
        conn.close()
    return row is not None


def next_queued_job() -> tuple[int, int, str] | None:
    """(job id, manuscript id, step) of the oldest queued job."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, manuscript_id, step FROM review_jobs WHERE status = 'queued' ORDER BY id LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return int(row["id"]), int(row["manuscript_id"]), str(row["step"])


def set_job(job_id: int, *, step: str | None = None, status: str, error: str | None = None) -> None:
    conn = get_connection()
    try:
        if step is None:
            conn.execute(
                "UPDATE review_jobs SET status = ?, error = ?, updated_at = ? WHERE id = ?",
                (status, error, _now(), job_id),
            )
        else:
            conn.execute(
                "UPDATE review_jobs SET step = ?, status = ?, error = ?, updated_at = ? WHERE id = ?",
                (step, status, error, _now(), job_id),
            )
        conn.commit()
    finally:
        conn.close()


def retry_job(manuscript_id: int) -> bool:
    """Re-queue the latest failed job at the step that failed."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, status FROM review_jobs WHERE manuscript_id = ? ORDER BY id DESC LIMIT 1",
            (manuscript_id,),
        ).fetchone()
        if row is None or row["status"] != "failed":
            return False
        conn.execute(
            "UPDATE review_jobs SET status = 'queued', error = NULL, updated_at = ? WHERE id = ?",
            (_now(), int(row["id"])),
        )
        conn.commit()
    finally:
        conn.close()
    return True


def reset_interrupted_jobs() -> None:
    """A job left running by a stopped backend resumes at the same step."""
    conn = get_connection()
    try:
        conn.execute("UPDATE review_jobs SET status = 'queued' WHERE status = 'running'")
        conn.commit()
    finally:
        conn.close()


def save_section(job_id: int, section: str, data: dict[str, Any]) -> None:
    if section not in REPORT_SECTIONS:
        raise ValueError(f"unknown report section {section}")
    conn = get_connection()
    try:
        conn.execute(
            f"UPDATE review_reports SET {section}_json = ? WHERE job_id = ?",
            (json.dumps(data), job_id),
        )
        conn.commit()
    finally:
        conn.close()

