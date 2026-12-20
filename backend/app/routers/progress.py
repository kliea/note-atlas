"""Local owner's study activity. Return counts and labels, never drafts or quiz text."""

from contextlib import closing
from datetime import datetime, timedelta
import json
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException
from pydantic import Field

from app.db import get_connection
from app.learn import GUIDES, filter_cached
from app.routers import focus
from app.routers.knowledge import Source, authorized

router = APIRouter(prefix="/progress", tags=["progress"])
FIELDS = GUIDES["reproduction"].fields


def migrate(conn):
    conn.execute("""CREATE TABLE reproduction_checks (
        digest TEXT NOT NULL REFERENCES documents(digest) ON DELETE CASCADE,
        field TEXT NOT NULL, verified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(digest,field))""")


class Check(Source):
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    field: str
    checked: bool


@router.put("/checks")
def set_check(request: Check):
    if request.field not in FIELDS:
        raise HTTPException(422, "Unknown reproducibility category")
    digest = authorized(request)
    if request.digest != digest:
        raise HTTPException(409, "Paper changed. Refresh progress.")
    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute(
            """SELECT 1 FROM document_links d LEFT JOIN studies s ON d.study_id=s.id
          WHERE d.digest=? AND ((s.id=? AND s.folder_id=? AND s.state='paper') OR d.manuscript_id=?)""",
            (
                digest,
                request.id if request.module == "research" else None,
                request.folder_id,
                request.id if request.module == "review" else None,
            ),
        ).fetchone():
            raise HTTPException(404, "Paper no longer available")
        if request.checked:
            conn.execute(
                "INSERT OR IGNORE INTO reproduction_checks(digest,field) VALUES(?,?)",
                (digest, request.field),
            )
        else:
            conn.execute(
                "DELETE FROM reproduction_checks WHERE digest=? AND field=?",
                (digest, request.field),
            )
    return {"checked": request.checked}


def metrics():
    return dict(
        focus_ms=0,
        sessions=0,
        completed=0,
        quizzes=0,
        correct=0,
        writing=0,
        met=0,
        unassessed=0,
    )


def papers(conn):
    result = {}
    for (
        row
    ) in conn.execute("""SELECT d.digest, d.study_id, d.manuscript_id, s.folder_id,
            coalesce(s.title,m.title) AS title
            FROM document_links d LEFT JOIN studies s ON s.id=d.study_id
            LEFT JOIN manuscripts m ON m.id=d.manuscript_id
            WHERE s.state='paper' OR m.id IS NOT NULL
            ORDER BY d.study_id IS NULL,title,d.study_id,d.manuscript_id"""):
        module = "research" if row["study_id"] else "review"
        key = row["digest"]
        if key not in result:
            result[key] = dict(
                digest=key,
                title=row["title"],
                aliases=[],
                modules=[],
                source=dict(
                    module=module,
                    id=row["study_id"] or row["manuscript_id"],
                    folder_id=row["folder_id"],
                ),
                guides=[],
                checked=[],
                evidence={},
                **metrics(),
            )
        item = result[key]
        if module not in item["modules"]:
            item["modules"].append(module)
        if row["title"] != item["title"] and row["title"] not in item["aliases"]:
            item["aliases"].append(row["title"])
    for row in conn.execute("""SELECT p.digest,g.topic,CASE WHEN g.topic='reproduction'
            THEN g.content END AS content FROM learn_guides g JOIN passage_details p ON p.id=g.generation"""):
        if row["digest"] not in result:
            continue
        item = result[row["digest"]]
        item["guides"].append(row["topic"])
        if row["content"]:
            entries = filter_cached("reproduction", json.loads(row["content"]))[
                "entries"
            ]
            for field in FIELDS:
                statuses = {e.get("status") for e in entries if e.get("field") == field}
                item["evidence"][field] = next(
                    (s for s in ("blocked", "partial", "reported") if s in statuses),
                    "unknown",
                )
    for digest, field in conn.execute("SELECT digest,field FROM reproduction_checks"):
        if digest in result:
            result[digest]["checked"].append(field)
    return result


@router.get("")
def overview(days: Literal["7", "30", "all"] = "7", zone: str = "UTC"):
    try:
        tz = ZoneInfo(zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Unknown time zone") from None
    clock = focus.snapshot()
    today = datetime.fromtimestamp(clock["now"] / 1000, tz).date()
    first = today - timedelta(days=int(days) - 1) if days != "all" else None
    total = metrics()
    activity = {}
    unlinked = 0
    with closing(get_connection()) as conn:
        conn.execute("BEGIN")
        library = papers(conn)
        legacy = conn.execute("""SELECT
            (SELECT count(*) FROM studies s WHERE s.state='paper' AND NOT EXISTS
                (SELECT 1 FROM document_links d WHERE d.study_id=s.id)) +
            (SELECT count(*) FROM manuscripts m WHERE NOT EXISTS
                (SELECT 1 FROM document_links d WHERE d.manuscript_id=m.id))""").fetchone()[
            0
        ]

        def record(ms, digest, **values):
            day = datetime.fromtimestamp(ms / 1000, tz).date()
            if (first and day < first) or day > today:
                return False
            targets = [total, activity.setdefault(day.isoformat(), metrics())]
            if digest in library:
                targets.append(library[digest])
            for target in targets:
                for name, value in values.items():
                    target[name] += value
            return True

        for (
            end,
            elapsed,
            outcome,
            digest,
        ) in conn.execute("""SELECT f.ended_ms,f.focused_ms,f.outcome,
                coalesce(sd.digest,md.digest) FROM focus_sessions f
                LEFT JOIN document_links sd ON sd.study_id=f.study_id
                LEFT JOIN document_links md ON md.manuscript_id=f.manuscript_id
                WHERE f.ended_ms IS NOT NULL"""):
            if (
                record(
                    end,
                    digest,
                    focus_ms=elapsed,
                    sessions=1,
                    completed=int(outcome == "completed"),
                )
                and digest is None
            ):
                unlinked += elapsed
        for (
            stamp,
            digest,
            kind,
            correct,
            verdict,
        ) in conn.execute("""SELECT unixepoch(a.created_at)*1000,
                l.digest,a.kind,json_extract(a.feedback,'$.correct'),json_extract(a.feedback,'$.verdict')
                FROM grammar_attempts a JOIN grammar_lessons l ON l.id=a.lesson_id"""):
            if digest not in library:
                continue
            if kind == "comprehension":
                record(stamp, digest, quizzes=1, correct=int(correct == 1))
            elif kind == "writing":
                record(
                    stamp,
                    digest,
                    writing=1,
                    met=int(verdict == "Meets goal"),
                    unassessed=int(verdict == "Unassessed"),
                )
    studied = sum(
        bool(p["focus_ms"] or p["quizzes"] or p["writing"]) for p in library.values()
    )
    return dict(
        today=today.isoformat(),
        totals=total,
        activity=activity,
        unlinked_ms=unlinked,
        papers=list(library.values()),
        studied=studied,
        unregistered=legacy,
        fields=FIELDS,
    )
