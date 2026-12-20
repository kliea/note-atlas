"""One local-owner Pomodoro clock. Deadlines and transitions survive closed tabs."""

from contextlib import closing
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.db import get_connection
from app.routers.knowledge import Source, authorized

router = APIRouter(prefix="/focus", tags=["focus"])


def migrate(conn):
    conn.execute("""CREATE TABLE focus_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        study_id INTEGER REFERENCES document_links(study_id) ON DELETE SET NULL,
        manuscript_id INTEGER REFERENCES document_links(manuscript_id) ON DELETE SET NULL,
        linked INTEGER NOT NULL, workspace TEXT NOT NULL,
        started_ms INTEGER NOT NULL, planned_ms INTEGER NOT NULL,
        ended_ms INTEGER, focused_ms INTEGER, outcome TEXT
    )""")
    conn.execute("""CREATE TABLE focus_clock (
        id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL DEFAULT 0,
        focus INTEGER NOT NULL DEFAULT 25, short INTEGER NOT NULL DEFAULT 5,
        long INTEGER NOT NULL DEFAULT 15, frequency INTEGER NOT NULL DEFAULT 4,
        cycle INTEGER NOT NULL DEFAULT 0, phase TEXT NOT NULL DEFAULT 'idle',
        session_id INTEGER REFERENCES focus_sessions(id), deadline INTEGER, paused_ms INTEGER
    )""")
    conn.execute("INSERT INTO focus_clock(id) VALUES(1)")


class Settings(BaseModel):
    focus: int = Field(ge=1, le=180)
    short: int = Field(ge=1, le=60)
    long: int = Field(ge=1, le=120)
    frequency: int = Field(ge=1, le=12)


class Command(BaseModel):
    action: Literal["start", "pause", "resume", "finish", "skip", "settings"]
    revision: int
    source: Source | None = None
    workspace: Literal[
        "board", "files", "research", "review", "grammar", "learn", "progress"
    ] = "board"
    settings: Settings | None = None


def now_ms():
    return time.time_ns() // 1_000_000


SESSION_SQL = """SELECT f.*,coalesce(s.title,m.title) AS title,coalesce(sd.digest,md.digest) AS document
    FROM focus_sessions f LEFT JOIN studies s ON f.study_id=s.id
    LEFT JOIN manuscripts m ON f.manuscript_id=m.id
    LEFT JOIN document_links sd ON sd.study_id=f.study_id
    LEFT JOIN document_links md ON md.manuscript_id=f.manuscript_id"""


def idle(state):
    state.update(phase="idle", session_id=None, deadline=None, paused_ms=None)


def close_focus(conn, state, end, remaining):
    complete = remaining == 0
    conn.execute(
        """UPDATE focus_sessions SET ended_ms=?,focused_ms=max(0,planned_ms-?),outcome=?
                    WHERE id=? AND ended_ms IS NULL""",
        (end, remaining, "completed" if complete else "stopped", state["session_id"]),
    )
    if not complete:
        idle(state)
        return
    state["cycle"] = (state["cycle"] + 1) % state["frequency"]
    phase = "short" if state["cycle"] else "long"
    state.update(phase=phase, deadline=end + state[phase] * 60000, paused_ms=None)


def advance(conn, state, now):
    # A late client can cross both deadlines. Never count a new focus without Start.
    while state["deadline"] is not None and state["deadline"] <= now:
        if state["phase"] == "focus":
            close_focus(conn, state, state["deadline"], 0)
        else:
            idle(state)


def apply(conn, state, command, now):
    action = command.action
    if action == "start" and state["phase"] == "idle":
        source = command.source
        study = source.id if source and source.module == "research" else None
        manuscript = source.id if source and source.module == "review" else None
        if (
            source
            and not conn.execute(
                """SELECT 1 FROM document_links d LEFT JOIN studies s ON d.study_id=s.id
            WHERE (d.study_id=? AND s.state='paper' AND s.folder_id=?) OR d.manuscript_id=?""",
                (study, source.folder_id, manuscript),
            ).fetchone()
        ):
            raise HTTPException(404, "Paper no longer available")
        duration = state["focus"] * 60000
        key = conn.execute(
            """INSERT INTO focus_sessions(study_id,manuscript_id,linked,workspace,started_ms,planned_ms)
            VALUES(?,?,?,?,?,?)""",
            (
                study,
                manuscript,
                int(source is not None),
                command.workspace,
                now,
                duration,
            ),
        ).lastrowid
        state.update(phase="focus", session_id=key, deadline=now + duration)
    elif action == "settings" and state["phase"] == "idle" and command.settings:
        if state["frequency"] != command.settings.frequency:
            state["cycle"] = 0
        state.update(command.settings.model_dump())
    elif action == "pause" and state["deadline"] is not None:
        state.update(paused_ms=state["deadline"] - now, deadline=None)
    elif action == "resume" and state["paused_ms"] is not None:
        state.update(deadline=now + state["paused_ms"], paused_ms=None)
    elif action == "finish" and state["phase"] == "focus":
        remaining = (
            state["paused_ms"] if state["deadline"] is None else state["deadline"] - now
        )
        close_focus(conn, state, now, remaining)
    elif action == "skip" and state["phase"] in ("short", "long"):
        idle(state)
    else:
        raise HTTPException(409, "Timer changed. Refresh and retry.")


def snapshot(command=None):
    if command and command.action == "start" and command.source:
        authorized(command.source)
    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        now = now_ms()
        state = dict(conn.execute("SELECT * FROM focus_clock").fetchone())
        previous = state.copy()
        advance(conn, state, now)
        if command:
            if previous != state or command.revision != state["revision"]:
                raise HTTPException(409, "Timer changed. Refresh and retry.")
            apply(conn, state, command, now)
        if state != previous:
            state["revision"] += 1
            conn.execute(
                """UPDATE focus_clock SET revision=:revision,focus=:focus,short=:short,
                long=:long,frequency=:frequency,cycle=:cycle,phase=:phase,session_id=:session_id,
                deadline=:deadline,paused_ms=:paused_ms WHERE id=1""",
                state,
            )
        session = conn.execute(
            SESSION_SQL + " WHERE f.id=?", (state["session_id"],)
        ).fetchone()
        return {**state, "now": now, "session": dict(session) if session else None}


@router.get("")
def status():
    return snapshot()


@router.post("")
def change(command: Command):
    return snapshot(command)


@router.get("/history")
def history(
    before: int | None = Query(None, gt=0),
    document: str | None = Query(None, pattern="^[a-f0-9]{64}$"),
):
    snapshot()
    with closing(get_connection()) as conn:
        where = " WHERE f.ended_ms IS NOT NULL"
        params = []
        if document:
            where += " AND coalesce(sd.digest,md.digest)=?"
            params.append(document)
        total = conn.execute(
            "SELECT count(*),coalesce(sum(focused_ms),0) FROM ("
            + SESSION_SQL
            + where
            + ")",
            params,
        ).fetchone()
        if before:
            where += " AND f.id<?"
            params.append(before)
        rows = conn.execute(
            SESSION_SQL + where + " ORDER BY f.id DESC LIMIT 21", params
        ).fetchall()
        return {
            "count": total[0],
            "total_ms": total[1],
            "items": [dict(row) for row in rows[:20]],
            "more": len(rows) > 20,
        }
