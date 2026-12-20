"""SQLite persistence and schema migrations."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from app.config import db_path
from app.embed import EMBEDDING_DIM
from app.layout import grid_position
from app.models import (
    Board,
    BoardCreate,
    BoardPatch,
    Connection,
    ConnectionCreate,
    ExtractStatus,
    ExtractedTopic,
    NoteCreate,
    NoteDetail,
    NotePatch,
    NoteSummary,
    Point,
    PointAddition,
    PointPatch,
    Tag,
    Topic,
)

SCHEMA_VERSION = 14

_V1_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        source TEXT NOT NULL,
        raw_text TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS topics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        order_idx INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS points (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        order_idx INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
        tag TEXT NOT NULL
    )
    """,
)

_CHUNKS_TABLE = """
    CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        topic_id INTEGER REFERENCES topics(id) ON DELETE CASCADE,
        text TEXT NOT NULL
    )
"""

_CONNECTIONS_TABLE = """
    CREATE TABLE IF NOT EXISTS connections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        to_note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        kind TEXT NOT NULL DEFAULT 'link',
        created_at TEXT NOT NULL,
        CHECK (from_note_id != to_note_id)
    )
"""

_CONNECTIONS_PAIR_INDEX = """
    CREATE UNIQUE INDEX IF NOT EXISTS connections_unordered_pair
    ON connections (MIN(from_note_id, to_note_id), MAX(from_note_id, to_note_id))
"""

_NOTE_SPATIAL_COLUMNS: tuple[tuple[str, str], ...] = (
    ("x", "REAL"),
    ("y", "REAL"),
    ("z", "INTEGER DEFAULT 0"),
    ("color", "TEXT"),
    ("kind", "TEXT DEFAULT 'typed'"),
    ("pinned", "INTEGER DEFAULT 0"),
    ("ink_json", "TEXT"),
)


def resolve_db_path() -> Path:
    """Relative DB_PATH values are resolved from the repo root."""
    raw = Path(db_path())
    if not raw.is_absolute():
        repo_root = Path(__file__).resolve().parents[2]
        raw = repo_root / raw
    return raw


def get_connection() -> sqlite3.Connection:
    path = resolve_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    _load_sqlite_vec(conn)
    return conn


def _load_sqlite_vec(conn: sqlite3.Connection) -> None:
    import sqlite_vec

    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)


def migrate(conn: sqlite3.Connection | None = None) -> None:
    """Apply pending schema versions (1 notes, 2 chunks, 3 space, 4 extract_status, 5 point context, 6 research track, 7 scholarly resolution, 8 Siblings and Ancestors, 9 notes sent from a Paper, 10 Research Track Ask index, 11 Semantic Scholar ids, 12 Files pipeline, 13 Boards, 14 framework summary and figures, 15 Review workspace, 16 Research folders, 17 a renamed Paper title, 18 every figure in a Paper, 19 every table in a Paper, 20 shared paper versions and passages, 21 section and embedding cache, 22 Grammar, 23 Learn guides, 24 focus sessions, 25 reproduction checks)."""
    owns_connection = conn is None
    if conn is None:
        conn = get_connection()
    # SQLite otherwise autocommits initial DDL before the version marker.
    conn.execute("SAVEPOINT atlas_schema")
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)"
        )
        applied = _applied_versions(conn)
        if 1 not in applied:
            for statement in _V1_STATEMENTS:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (1)")
        if 2 not in applied:
            conn.execute(_CHUNKS_TABLE)
            conn.execute(
                f"""
                CREATE VIRTUAL TABLE IF NOT EXISTS chunk_vec USING vec0(
                    embedding float[{EMBEDDING_DIM}] distance_metric=cosine
                )
                """
            )
            conn.execute("INSERT INTO schema_migrations (version) VALUES (2)")
        if 3 not in applied:
            _migrate_v3(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (3)")
        if 4 not in applied:
            _migrate_v4(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (4)")
        if 5 not in applied:
            _migrate_v5(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (5)")
        if 6 not in applied:
            _migrate_v6(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (6)")
        if 7 not in applied:
            _migrate_v7(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (7)")
        if 8 not in applied:
            _migrate_v8(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (8)")
        if 9 not in applied:
            _migrate_v9(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (9)")
        if 10 not in applied:
            _migrate_v10(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (10)")
        if 11 not in applied:
            _migrate_v11(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (11)")
        if 12 not in applied:
            _migrate_v12(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (12)")
        if 13 not in applied:
            _migrate_v13(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (13)")
        if 14 not in applied:
            _migrate_v14(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (14)")
        if 15 not in applied:
            _migrate_v15(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (15)")
        if 16 not in applied:
            _migrate_v16(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (16)")
        if 17 not in applied:
            _migrate_v17(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (17)")
        if 18 not in applied:
            _migrate_v18(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (18)")
        if 19 not in applied:
            _migrate_v19(conn)
            conn.execute("INSERT INTO schema_migrations (version) VALUES (19)")
        if 20 not in applied:
            from app import knowledge
            knowledge.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (20)")
        if 21 not in applied:
            from app import paper_search
            paper_search.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (21)")
        if 22 not in applied:
            from app import grammar
            grammar.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (22)")
        if 23 not in applied:
            from app import learn
            learn.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (23)")
        if 24 not in applied:
            from app.routers import focus
            focus.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (24)")
        if 25 not in applied:
            from app.routers import progress
            progress.migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (25)")
        conn.execute("RELEASE atlas_schema")
    except Exception:
        conn.execute("ROLLBACK TO atlas_schema")
        conn.execute("RELEASE atlas_schema")
        raise
    finally:
        if owns_connection:
            conn.close()


def migrate_down(target_version: int, conn: sqlite3.Connection | None = None) -> None:
    """Roll schema back to target_version. v25 drops reproduction checks; v24 drops focus settings and history; v23 drops Learn guides; v22 drops Grammar lessons and attempts; v21 drops section and vector metadata; v20 drops shared paper links, grants and passages; v19 drops a Paper's table list; v18 drops a Paper's figure list; v17 drops a renamed Paper title; v16 drops Research folders; v15 drops the Review workspace; v14 drops the framework summary and figure captions; v13 drops Boards; v12 drops the Files pipeline tables; v11 drops Semantic Scholar ids; v10 drops the Research Ask index; v9 drops note → Paper links; v8 drops Siblings and Ancestors; v7 drops scholarly resolution; v6 drops the research track; v5 drops point context; v4 drops extract_status; v3 drops space."""
    if target_version < 2:
        raise ValueError("cannot roll back below schema version 2 (chunks + sqlite-vec)")
    owns_connection = conn is None
    if conn is None:
        conn = get_connection()
    # SQLite otherwise autocommits initial DDL before the version marker.
    conn.execute("SAVEPOINT atlas_schema")
    try:
        applied = _applied_versions(conn)
        current = max(applied) if applied else 0
        if target_version > current:
            raise ValueError(
                f"target version {target_version} is ahead of applied {current}"
            )
        if 25 in applied and target_version < 25:
            conn.execute("DROP TABLE reproduction_checks")
            conn.execute("DELETE FROM schema_migrations WHERE version=25")
        if 24 in applied and target_version < 24:
            conn.execute("DROP TABLE focus_clock")
            conn.execute("DROP TABLE focus_sessions")
            conn.execute("DELETE FROM schema_migrations WHERE version=24")
        if 23 in applied and target_version < 23:
            conn.execute("DROP TABLE learn_guides")
            conn.execute("DELETE FROM schema_migrations WHERE version=23")
        if 22 in applied and target_version < 22:
            conn.execute("DROP TABLE grammar_attempts")
            conn.execute("DROP TABLE grammar_lessons")
            conn.execute("DELETE FROM schema_migrations WHERE version=22")
        if 21 in applied and target_version < 21:
            conn.execute("DROP TABLE passage_details")
            conn.execute("DELETE FROM schema_migrations WHERE version=21")
        if 20 in applied and target_version < 20:
            conn.execute("DROP TRIGGER unlink_lead")
            conn.execute("DROP TABLE document_links")
            conn.execute("DROP TABLE passages")
            conn.execute("DROP TABLE documents")
            conn.execute("DELETE FROM schema_migrations WHERE version=20")
        if 19 in applied and target_version < 19:
            _downgrade_v19(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 19")
        if 18 in applied and target_version < 18:
            _downgrade_v18(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 18")
        if 17 in applied and target_version < 17:
            _downgrade_v17(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 17")
        if 16 in applied and target_version < 16:
            _downgrade_v16(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 16")
        if 15 in applied and target_version < 15:
            _downgrade_v15(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 15")
        if 14 in applied and target_version < 14:
            _downgrade_v14(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 14")
        if 13 in applied and target_version < 13:
            _downgrade_v13(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 13")
        if 12 in applied and target_version < 12:
            _downgrade_v12(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 12")
        if 11 in applied and target_version < 11:
            _downgrade_v11(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 11")
        if 10 in applied and target_version < 10:
            _downgrade_v10(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 10")
        if 9 in applied and target_version < 9:
            _downgrade_v9(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 9")
        if 8 in applied and target_version < 8:
            _downgrade_v8(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 8")
        if 7 in applied and target_version < 7:
            _downgrade_v7(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 7")
        if 6 in applied and target_version < 6:
            _downgrade_v6(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 6")
        if 5 in applied and target_version < 5:
            _downgrade_v5(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 5")
        if 4 in applied and target_version < 4:
            _downgrade_v4(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 4")
        if 3 in applied and target_version < 3:
            _downgrade_v3(conn)
            conn.execute("DELETE FROM schema_migrations WHERE version = 3")
        conn.execute("RELEASE atlas_schema")
    except Exception:
        conn.execute("ROLLBACK TO atlas_schema")
        conn.execute("RELEASE atlas_schema")
        raise
    finally:
        if owns_connection:
            conn.close()


def _applied_versions(conn: sqlite3.Connection) -> set[int]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)"
    )
    return {
        int(row["version"])
        for row in conn.execute("SELECT version FROM schema_migrations")
    }


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(row["name"]) for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate_v3(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "notes")
    for name, declaration in _NOTE_SPATIAL_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE notes ADD COLUMN {name} {declaration}")
    conn.execute(_CONNECTIONS_TABLE)
    conn.execute(_CONNECTIONS_PAIR_INDEX)
    rows = conn.execute("SELECT id FROM notes ORDER BY id ASC").fetchall()
    for index, row in enumerate(rows):
        x, y = grid_position(index)
        conn.execute(
            "UPDATE notes SET x = ?, y = ?, z = COALESCE(z, 0), "
            "kind = COALESCE(kind, 'typed'), pinned = COALESCE(pinned, 0) "
            "WHERE id = ?",
            (x, y, int(row["id"])),
        )


def _downgrade_v3(conn: sqlite3.Connection) -> None:
    conn.execute("DROP INDEX IF EXISTS connections_unordered_pair")
    conn.execute("DROP TABLE IF EXISTS connections")
    existing = _column_names(conn, "notes")
    for name, _declaration in reversed(_NOTE_SPATIAL_COLUMNS):
        if name in existing:
            conn.execute(f"ALTER TABLE notes DROP COLUMN {name}")


def _migrate_v4(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "notes")
    if "extract_status" not in existing:
        conn.execute(
            "ALTER TABLE notes ADD COLUMN extract_status TEXT NOT NULL DEFAULT 'idle'"
        )


def _downgrade_v4(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "notes")
    if "extract_status" in existing:
        conn.execute("ALTER TABLE notes DROP COLUMN extract_status")


def _migrate_v5(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "points")
    if "context" not in existing:
        conn.execute("ALTER TABLE points ADD COLUMN context TEXT")
    if "context_status" not in existing:
        conn.execute(
            "ALTER TABLE points ADD COLUMN context_status TEXT DEFAULT 'none'"
        )


def _downgrade_v5(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "points")
    if "context_status" in existing:
        conn.execute("ALTER TABLE points DROP COLUMN context_status")
    if "context" in existing:
        conn.execute("ALTER TABLE points DROP COLUMN context")


# Research Track (see docs/specs/research-track.md and docs/adr/0001).
# A Study is a Lead (no PDF) or a Paper; References are cites edges between Studies.
_V6_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS studies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        state TEXT NOT NULL DEFAULT 'lead' CHECK (state IN ('lead', 'paper')),
        title TEXT NOT NULL,
        authors_json TEXT NOT NULL DEFAULT '[]',
        year INTEGER,
        venue TEXT,
        doi TEXT,
        arxiv_id TEXT,
        openalex_id TEXT,
        oa_url TEXT,
        abstract TEXT,
        pdf_path TEXT,
        original_filename TEXT,
        references_status TEXT,
        research_question TEXT,
        method TEXT,
        key_results TEXT,
        scope TEXT,
        extraction_model TEXT,
        extraction_parser TEXT,
        extracted_at TEXT,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS studies_state ON studies (state)",
    """
    CREATE TABLE IF NOT EXISTS cites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        to_study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        order_idx INTEGER NOT NULL DEFAULT 0,
        raw_reference TEXT NOT NULL DEFAULT '',
        mention_count INTEGER NOT NULL DEFAULT 0,
        contexts_json TEXT NOT NULL DEFAULT '[]',
        parent_score REAL,
        parent_reason TEXT,
        parent_mark TEXT CHECK (parent_mark IN ('pinned', 'unpinned')),
        CHECK (from_study_id != to_study_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS cites_from ON cites (from_study_id)",
    "CREATE INDEX IF NOT EXISTS cites_to ON cites (to_study_id)",
    """
    CREATE TABLE IF NOT EXISTS claims (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('contribution', 'limitation')),
        author TEXT NOT NULL CHECK (author IN ('paper', 'reader')),
        text TEXT NOT NULL,
        quote TEXT,
        order_idx INTEGER NOT NULL DEFAULT 0,
        edited INTEGER NOT NULL DEFAULT 0,
        original_text TEXT,
        stale INTEGER NOT NULL DEFAULT 0,
        deleted INTEGER NOT NULL DEFAULT 0,
        sent_note_id INTEGER REFERENCES notes(id) ON DELETE SET NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS claims_study ON claims (study_id)",
    """
    CREATE TABLE IF NOT EXISTS lead_dismissals (
        paper_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        PRIMARY KEY (paper_id, study_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'running', 'done', 'failed')),
        step TEXT NOT NULL,
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS research_jobs_status ON research_jobs (status)",
    """
    CREATE TABLE IF NOT EXISTS research_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
)

_V6_TABLES = (
    "research_settings",
    "research_jobs",
    "lead_dismissals",
    "claims",
    "cites",
    "studies",
)


def _migrate_v6(conn: sqlite3.Connection) -> None:
    for statement in _V6_STATEMENTS:
        conn.execute(statement)


def _downgrade_v6(conn: sqlite3.Connection) -> None:
    for table in _V6_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


# Scholarly resolution: per-Study network status, fuzzy identity suggestions, API response cache.
_V7_STUDY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("resolve_status", "TEXT"),
    ("resolve_error", "TEXT"),
    ("resolve_after", "TEXT"),
    ("possible_match_id", "INTEGER REFERENCES studies(id) ON DELETE SET NULL"),
)

_API_CACHE_TABLE = """
    CREATE TABLE IF NOT EXISTS api_cache (
        key TEXT PRIMARY KEY,
        body TEXT NOT NULL,
        fetched_at TEXT NOT NULL
    )
"""


# "Is this the Lead you already have?" answered No: never suggest that pair again.
_IDENTITY_REJECTIONS_TABLE = """
    CREATE TABLE IF NOT EXISTS identity_rejections (
        paper_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        PRIMARY KEY (paper_id, study_id)
    )
"""


def _migrate_v7(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "studies")
    for name, declaration in _V7_STUDY_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE studies ADD COLUMN {name} {declaration}")
    conn.execute("CREATE INDEX IF NOT EXISTS studies_doi ON studies (doi)")
    conn.execute("CREATE INDEX IF NOT EXISTS studies_openalex ON studies (openalex_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS studies_arxiv ON studies (arxiv_id)")
    conn.execute(_API_CACHE_TABLE)
    conn.execute(_IDENTITY_REJECTIONS_TABLE)


def _downgrade_v7(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS identity_rejections")
    conn.execute("DROP TABLE IF EXISTS api_cache")
    for index in ("studies_doi", "studies_openalex", "studies_arxiv"):
        conn.execute(f"DROP INDEX IF EXISTS {index}")
    existing = _column_names(conn, "studies")
    for name, _declaration in reversed(_V7_STUDY_COLUMNS):
        if name in existing:
            conn.execute(f"ALTER TABLE studies DROP COLUMN {name}")


# Siblings and Ancestors: a Paper's ranked Leads, recomputed as a whole on the network worker.
# `via_json` holds the Studies that connect a Lead to the Paper (the Parents a Sibling cites,
# or the Parents / hop-1 Ancestors that cite an Ancestor) so the Lineage graph can draw edges.
_V8_STUDY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("leads_status", "TEXT"),
    ("leads_error", "TEXT"),
    ("leads_after", "TEXT"),
)

_PAPER_LEADS_TABLE = """
    CREATE TABLE IF NOT EXISTS paper_leads (
        paper_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('sibling', 'ancestor')),
        hop INTEGER NOT NULL DEFAULT 1,
        rank INTEGER NOT NULL,
        shared INTEGER NOT NULL DEFAULT 0,
        similarity REAL,
        fwci REAL,
        via_json TEXT NOT NULL DEFAULT '[]',
        PRIMARY KEY (paper_id, study_id)
    )
"""


def _migrate_v8(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "studies")
    for name, declaration in _V8_STUDY_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE studies ADD COLUMN {name} {declaration}")
    conn.execute(_PAPER_LEADS_TABLE)
    conn.execute("CREATE INDEX IF NOT EXISTS paper_leads_study ON paper_leads (study_id)")


def _downgrade_v8(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS paper_leads")
    existing = _column_names(conn, "studies")
    for name, _declaration in reversed(_V8_STUDY_COLUMNS):
        if name in existing:
            conn.execute(f"ALTER TABLE studies DROP COLUMN {name}")


# Send to board: a note made from a Claim remembers its Paper and Claim (a snapshot, not a sync).
_V9_NOTE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("study_id", "INTEGER REFERENCES studies(id) ON DELETE SET NULL"),
    ("claim_id", "INTEGER REFERENCES claims(id) ON DELETE SET NULL"),
)


def _migrate_v9(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "notes")
    for name, declaration in _V9_NOTE_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE notes ADD COLUMN {name} {declaration}")
    conn.execute("CREATE INDEX IF NOT EXISTS notes_study ON notes (study_id)")


def _downgrade_v9(conn: sqlite3.Connection) -> None:
    conn.execute("DROP INDEX IF EXISTS notes_study")
    existing = _column_names(conn, "notes")
    for name, _declaration in reversed(_V9_NOTE_COLUMNS):
        if name in existing:
            conn.execute(f"ALTER TABLE notes DROP COLUMN {name}")


# Research Track Ask: its own index over Extraction fields and Claims, never mixed with the
# board's chunks (board Ask sees notes only; Research Ask sees Papers only).
_RESEARCH_CHUNKS_TABLE = """
    CREATE TABLE IF NOT EXISTS research_chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
        field TEXT,
        claim_id INTEGER REFERENCES claims(id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        CHECK ((field IS NULL) != (claim_id IS NULL))
    )
"""


def _migrate_v10(conn: sqlite3.Connection) -> None:
    conn.execute(_RESEARCH_CHUNKS_TABLE)
    conn.execute("CREATE INDEX IF NOT EXISTS research_chunks_study ON research_chunks (study_id)")
    conn.execute(
        f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS research_vec USING vec0(
            embedding float[{EMBEDDING_DIM}] distance_metric=cosine
        )
        """
    )


def _downgrade_v10(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS research_vec")
    conn.execute("DROP TABLE IF EXISTS research_chunks")


# Semantic Scholar as a full alternative source: its paperId sits beside the OpenAlex id, so
# a Study resolved by either source keeps both and identity merges on either.
def _migrate_v11(conn: sqlite3.Connection) -> None:
    if "s2_id" not in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies ADD COLUMN s2_id TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS studies_s2 ON studies (s2_id)")


def _downgrade_v11(conn: sqlite3.Connection) -> None:
    conn.execute("DROP INDEX IF EXISTS studies_s2")
    if "s2_id" in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies DROP COLUMN s2_id")


# The Files pipeline (lab RAG): folders of uploaded files, index build jobs, and Ask history.
# Its vectors live only in ChromaDB, never here. Rolling back leaves data/files/ and
# data/chroma_files/ on disk; delete those by hand.
_V12_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS file_folders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS file_documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        folder_id INTEGER NOT NULL REFERENCES file_folders(id) ON DELETE CASCADE,
        filename TEXT NOT NULL,
        mime TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        page_count INTEGER,
        chunk_count INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'uploaded'
            CHECK (status IN ('uploaded', 'indexing', 'indexed', 'failed')),
        error TEXT,
        indexed_at TEXT,
        created_at TEXT NOT NULL,
        UNIQUE (folder_id, sha256)
    )
    """,
    "CREATE INDEX IF NOT EXISTS file_documents_folder ON file_documents (folder_id)",
    """
    CREATE TABLE IF NOT EXISTS file_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        folder_id INTEGER NOT NULL REFERENCES file_folders(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'running', 'done', 'failed')),
        done INTEGER NOT NULL DEFAULT 0,
        total INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS file_asks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        folder_ids_json TEXT NOT NULL,
        chunk_refs_json TEXT NOT NULL,
        model TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
)

_V12_TABLES = ("file_asks", "file_jobs", "file_documents", "file_folders")


def _migrate_v12(conn: sqlite3.Connection) -> None:
    for statement in _V12_STATEMENTS:
        conn.execute(statement)


def _downgrade_v12(conn: sqlite3.Connection) -> None:
    for table in _V12_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


# Boards: each Note and Files folder belongs to exactly one Board (ADR 0002).
# Existing rows move into one ordinary Board so the app behaves as before.
_BOARDS_TABLE = """
    CREATE TABLE IF NOT EXISTS boards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        slug TEXT NOT NULL UNIQUE,
        description TEXT,
        created_at TEXT NOT NULL,
        last_opened_at TEXT
    )
"""

DEFAULT_BOARD_NAME = "General"


def _migrate_v13(conn: sqlite3.Connection) -> None:
    conn.execute(_BOARDS_TABLE)
    now = datetime.now(timezone.utc).isoformat()
    cursor = conn.execute(
        "INSERT INTO boards (name, slug, description, created_at, last_opened_at) VALUES (?, ?, NULL, ?, ?)",
        (DEFAULT_BOARD_NAME, board_slug(DEFAULT_BOARD_NAME), now, now),
    )
    board_id = int(cursor.lastrowid)
    for table in ("notes", "file_folders"):
        if "board_id" not in _column_names(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN board_id INTEGER")
        conn.execute(f"UPDATE {table} SET board_id = ? WHERE board_id IS NULL", (board_id,))
    conn.execute("CREATE INDEX IF NOT EXISTS notes_board ON notes (board_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS file_folders_board ON file_folders (board_id)")


_FRAMEWORK_COLUMNS = ("framework", "framework_figure", "results_figure")


def _migrate_v14(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "studies")
    for column in _FRAMEWORK_COLUMNS:
        if column not in existing:
            conn.execute(f"ALTER TABLE studies ADD COLUMN {column} TEXT")


def _downgrade_v14(conn: sqlite3.Connection) -> None:
    existing = _column_names(conn, "studies")
    for column in _FRAMEWORK_COLUMNS:
        if column in existing:
            conn.execute(f"ALTER TABLE studies DROP COLUMN {column}")


# Review workspace: the user's own Manuscripts, one job per run, and the Review Reports it writes.
# sjr_venues holds an imported SCImago (Scopus-based) journal list, one row per ISSN.
_REVIEW_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS manuscripts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        filename TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('pdf', 'docx')),
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS review_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        manuscript_id INTEGER NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
        step TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'failed', 'done')),
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS review_jobs_manuscript ON review_jobs (manuscript_id)",
    """
    CREATE TABLE IF NOT EXISTS review_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        manuscript_id INTEGER NOT NULL REFERENCES manuscripts(id) ON DELETE CASCADE,
        job_id INTEGER NOT NULL REFERENCES review_jobs(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        models_json TEXT NOT NULL DEFAULT '{}',
        ai_json TEXT,
        similarity_json TEXT,
        venues_json TEXT,
        assessment_json TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS review_reports_manuscript ON review_reports (manuscript_id)",
    """
    CREATE TABLE IF NOT EXISTS sjr_venues (
        issn TEXT PRIMARY KEY,
        sourceid TEXT NOT NULL,
        title TEXT NOT NULL,
        type TEXT,
        sjr REAL,
        best_quartile TEXT,
        categories_json TEXT NOT NULL DEFAULT '[]',
        year INTEGER
    )
    """,
)


def _migrate_v15(conn: sqlite3.Connection) -> None:
    for statement in _REVIEW_STATEMENTS:
        conn.execute(statement)


def _downgrade_v15(conn: sqlite3.Connection) -> None:
    for table in ("review_reports", "review_jobs", "manuscripts", "sjr_venues"):
        conn.execute(f"DROP TABLE IF EXISTS {table}")


# Research Folders. A Study belongs to one Folder; Ask and identity stay inside it.
# The name matches research_store.DEFAULT_FOLDER_NAME so existing Studies land in "Library".
def _migrate_v16(conn: sqlite3.Connection) -> None:
    from datetime import datetime, timezone

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS research_folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            created_at TEXT NOT NULL
        )
        """
    )
    now = datetime.now(timezone.utc).isoformat()
    row = conn.execute(
        "SELECT id FROM research_folders WHERE name = 'Library' COLLATE NOCASE"
    ).fetchone()
    if row is None:
        cursor = conn.execute(
            "INSERT INTO research_folders (name, created_at) VALUES ('Library', ?)",
            (now,),
        )
        folder_id = int(cursor.lastrowid)
    else:
        folder_id = int(row["id"])
    if "folder_id" not in _column_names(conn, "studies"):
        conn.execute(
            "ALTER TABLE studies ADD COLUMN folder_id INTEGER REFERENCES research_folders(id)"
        )
    conn.execute("UPDATE studies SET folder_id = ? WHERE folder_id IS NULL", (folder_id,))
    conn.execute("CREATE INDEX IF NOT EXISTS studies_folder ON studies (folder_id)")


def _migrate_v17(conn: sqlite3.Connection) -> None:
    """A title the user typed stays; parse and resolution leave it alone."""
    if "title_edited" not in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies ADD COLUMN title_edited INTEGER NOT NULL DEFAULT 0")


def _downgrade_v17(conn: sqlite3.Connection) -> None:
    if "title_edited" in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies DROP COLUMN title_edited")


def _migrate_v18(conn: sqlite3.Connection) -> None:
    """Every captioned figure in a Paper, not only the one results figure."""
    if "figures_json" not in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies ADD COLUMN figures_json TEXT")


def _downgrade_v18(conn: sqlite3.Connection) -> None:
    if "figures_json" in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies DROP COLUMN figures_json")


def _migrate_v19(conn: sqlite3.Connection) -> None:
    """Every table in a Paper, kept beside its figures."""
    if "tables_json" not in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies ADD COLUMN tables_json TEXT")


def _downgrade_v19(conn: sqlite3.Connection) -> None:
    if "tables_json" in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies DROP COLUMN tables_json")


def _downgrade_v16(conn: sqlite3.Connection) -> None:
    conn.execute("DROP INDEX IF EXISTS studies_folder")
    if "folder_id" in _column_names(conn, "studies"):
        conn.execute("ALTER TABLE studies DROP COLUMN folder_id")
    conn.execute("DROP TABLE IF EXISTS research_folders")


def _downgrade_v13(conn: sqlite3.Connection) -> None:
    conn.execute("DROP INDEX IF EXISTS notes_board")
    conn.execute("DROP INDEX IF EXISTS file_folders_board")
    for table in ("notes", "file_folders"):
        if "board_id" in _column_names(conn, table):
            conn.execute(f"ALTER TABLE {table} DROP COLUMN board_id")
    conn.execute("DROP TABLE IF EXISTS boards")


def board_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "board"


def init_db() -> None:
    migrate()


def create_note(payload: NoteCreate) -> NoteDetail:
    created_at = datetime.now(timezone.utc).isoformat()
    board_id = payload.board_id if payload.board_id is not None else default_board_id()
    if get_board(board_id) is None:
        raise KeyError(board_id)
    conn = get_connection()
    try:
        index = int(
            conn.execute("SELECT COUNT(*) FROM notes WHERE board_id = ?", (board_id,)).fetchone()[0]
        )
        x, y = grid_position(index)
        if payload.x is not None:
            x = payload.x
        if payload.y is not None:
            y = payload.y
        cursor = conn.execute(
            """
            INSERT INTO notes (
                title, source, raw_text, created_at,
                x, y, z, color, kind, pinned, ink_json, board_id
            )
            VALUES (?, ?, ?, ?, ?, ?, 0, NULL, 'typed', 0, NULL, ?)
            """,
            (payload.title, payload.source, payload.raw_text, created_at, x, y, board_id),
        )
        conn.commit()
        note_id = int(cursor.lastrowid)
    finally:
        conn.close()
    detail = get_note(note_id)
    if detail is None:
        raise RuntimeError("note insert succeeded but row was not readable")
    return detail


def list_notes(board_id: int | None = None) -> list[NoteSummary]:
    """Notes on one Board, or every note when board_id is None."""
    conn = get_connection()
    try:
        where = "WHERE board_id = ?" if board_id is not None else ""
        params = (board_id,) if board_id is not None else ()
        rows = conn.execute(
            """
            SELECT id, title, source, created_at, x, y, z, color, kind, pinned,
                   extract_status, study_id, claim_id, board_id,
                   (SELECT title FROM studies WHERE studies.id = notes.study_id) AS study_title
            FROM notes
            {where}
            ORDER BY datetime(created_at) DESC, id DESC
            """.format(where=where),
            params,
        ).fetchall()
        return [NoteSummary.model_validate(_summary_fields(row)) for row in rows]
    finally:
        conn.close()


def replace_note_extraction(note_id: int, topics: list[ExtractedTopic]) -> None:
    """Drop any prior topics for this note and write the new extraction."""
    conn = get_connection()
    try:
        conn.execute("DELETE FROM topics WHERE note_id = ?", (note_id,))
        for order_idx, topic in enumerate(topics):
            cursor = conn.execute(
                """
                INSERT INTO topics (note_id, title, order_idx)
                VALUES (?, ?, ?)
                """,
                (note_id, topic.title, order_idx),
            )
            topic_id = int(cursor.lastrowid)
            for point_idx, text in enumerate(topic.points):
                conn.execute(
                    """
                    INSERT INTO points (topic_id, text, order_idx)
                    VALUES (?, ?, ?)
                    """,
                    (topic_id, text, point_idx),
                )
            for tag in topic.tags:
                conn.execute(
                    "INSERT INTO tags (topic_id, tag) VALUES (?, ?)",
                    (topic_id, tag),
                )
        conn.commit()
    finally:
        conn.close()


def get_note(note_id: int) -> NoteDetail | None:
    conn = get_connection()
    try:
        note_row = conn.execute(
            """
            SELECT id, title, source, raw_text, created_at,
                   x, y, z, color, kind, pinned, ink_json, extract_status, study_id, claim_id, board_id,
                   (SELECT title FROM studies WHERE studies.id = notes.study_id) AS study_title
            FROM notes
            WHERE id = ?
            """,
            (note_id,),
        ).fetchone()
        if note_row is None:
            return None
        topics = _load_topics(conn, note_id)
        fields = _detail_fields(note_row)
        fields["topics"] = topics
        return NoteDetail.model_validate(fields)
    finally:
        conn.close()


def _summary_fields(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "title": row["title"],
        "source": row["source"],
        "created_at": row["created_at"],
        "x": float(row["x"]),
        "y": float(row["y"]),
        "z": int(row["z"] or 0),
        "color": row["color"],
        "kind": row["kind"] or "typed",
        "pinned": bool(row["pinned"]),
        "extract_status": row["extract_status"] or "idle",
        "study_id": row["study_id"],
        "claim_id": row["claim_id"],
        "study_title": row["study_title"],
        "board_id": row["board_id"],
    }


def _detail_fields(row: sqlite3.Row) -> dict[str, object]:
    fields = _summary_fields(row)
    fields["raw_text"] = row["raw_text"]
    fields["ink_json"] = row["ink_json"]
    return fields


def patch_note(note_id: int, patch: NotePatch) -> NoteDetail | None:
    """Apply a partial update. Returns None if the note is missing."""
    if get_note(note_id) is None:
        return None
    updates = patch.model_dump(exclude_unset=True)
    if updates:
        if "pinned" in updates and updates["pinned"] is not None:
            updates["pinned"] = int(bool(updates["pinned"]))
        assignments = ", ".join(f"{column} = ?" for column in updates)
        values = list(updates.values())
        values.append(note_id)
        conn = get_connection()
        try:
            conn.execute(
                f"UPDATE notes SET {assignments} WHERE id = ?",
                values,
            )
            conn.commit()
        finally:
            conn.close()
    return get_note(note_id)


def set_extract_status(note_id: int, status: ExtractStatus) -> None:
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE notes SET extract_status = ? WHERE id = ?",
            (status, note_id),
        )
        conn.commit()
    finally:
        conn.close()


def connected_note_ids(note_id: int) -> set[int]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT from_note_id, to_note_id
            FROM connections
            WHERE from_note_id = ? OR to_note_id = ?
            """,
            (note_id, note_id),
        ).fetchall()
        ids: set[int] = set()
        for row in rows:
            ids.add(int(row["from_note_id"]))
            ids.add(int(row["to_note_id"]))
        ids.discard(note_id)
        return ids
    finally:
        conn.close()


def chunk_count() -> int:
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()
        return int(row["n"] if row["n"] is not None else 0)
    finally:
        conn.close()


def delete_note(note_id: int) -> bool:
    """Remove a note, its chunks, and cascaded children. False if missing."""
    if get_note(note_id) is None:
        return False
    delete_chunks_for_note(note_id)
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def create_connection(payload: ConnectionCreate) -> Connection:
    if payload.from_note_id == payload.to_note_id:
        raise ValueError("cannot connect a note to itself")
    source = get_note(payload.from_note_id)
    if source is None:
        raise KeyError(payload.from_note_id)
    target = get_note(payload.to_note_id)
    if target is None:
        raise KeyError(payload.to_note_id)
    if source.board_id != target.board_id:
        raise ValueError("Strings can't cross Boards")
    created_at = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO connections (from_note_id, to_note_id, kind, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (payload.from_note_id, payload.to_note_id, payload.kind, created_at),
        )
        conn.commit()
        conn_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise ValueError("connection already exists") from exc
    finally:
        conn.close()
    item = get_connection_by_id(conn_id)
    if item is None:
        raise RuntimeError("connection insert succeeded but row was not readable")
    return item


def get_connection_by_id(connection_id: int) -> Connection | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, from_note_id, to_note_id, kind, created_at
            FROM connections
            WHERE id = ?
            """,
            (connection_id,),
        ).fetchone()
        if row is None:
            return None
        return Connection.model_validate(dict(row))
    finally:
        conn.close()


def list_connections(board_id: int | None = None) -> list[Connection]:
    """Strings on one Board, or every String when board_id is None."""
    conn = get_connection()
    try:
        if board_id is None:
            rows = conn.execute(
                """
                SELECT id, from_note_id, to_note_id, kind, created_at
                FROM connections
                ORDER BY id ASC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.id, c.from_note_id, c.to_note_id, c.kind, c.created_at
                FROM connections c
                JOIN notes n ON n.id = c.from_note_id
                WHERE n.board_id = ?
                ORDER BY c.id ASC
                """,
                (board_id,),
            ).fetchall()
        return [Connection.model_validate(dict(row)) for row in rows]
    finally:
        conn.close()


def delete_connection(connection_id: int) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM connections WHERE id = ?", (connection_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def _load_topics(conn: sqlite3.Connection, note_id: int) -> list[Topic]:
    topic_rows = conn.execute(
        """
        SELECT id, note_id, title, order_idx
        FROM topics
        WHERE note_id = ?
        ORDER BY order_idx ASC, id ASC
        """,
        (note_id,),
    ).fetchall()
    topics: list[Topic] = []
    for row in topic_rows:
        topic_id = int(row["id"])
        point_rows = conn.execute(
            """
            SELECT id, topic_id, text, order_idx, context, context_status
            FROM points
            WHERE topic_id = ?
            ORDER BY order_idx ASC, id ASC
            """,
            (topic_id,),
        ).fetchall()
        tag_rows = conn.execute(
            """
            SELECT id, topic_id, tag
            FROM tags
            WHERE topic_id = ?
            ORDER BY id ASC
            """,
            (topic_id,),
        ).fetchall()
        topics.append(
            Topic(
                id=topic_id,
                note_id=row["note_id"],
                title=row["title"],
                order_idx=row["order_idx"],
                points=[Point.model_validate(_point_fields(p)) for p in point_rows],
                tags=[Tag.model_validate(dict(t)) for t in tag_rows],
            )
        )
    return topics


def _point_fields(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "topic_id": row["topic_id"],
        "text": row["text"],
        "order_idx": row["order_idx"],
        "context": row["context"],
        "context_status": row["context_status"] or "none",
    }


def note_id_for_point(point_id: int) -> int | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT topics.note_id
            FROM points
            JOIN topics ON topics.id = points.topic_id
            WHERE points.id = ?
            """,
            (point_id,),
        ).fetchone()
        if row is None:
            return None
        return int(row["note_id"])
    finally:
        conn.close()


def get_point(point_id: int) -> Point | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id, topic_id, text, order_idx, context, context_status
            FROM points
            WHERE id = ?
            """,
            (point_id,),
        ).fetchone()
        if row is None:
            return None
        return Point.model_validate(_point_fields(row))
    finally:
        conn.close()


def apply_point_additions(additions: list[PointAddition]) -> None:
    """Write suggested context onto existing points. Never updates `text`."""
    if not additions:
        return
    conn = get_connection()
    try:
        for item in additions:
            conn.execute(
                """
                UPDATE points
                SET context = ?, context_status = 'suggested'
                WHERE id = ?
                """,
                (item.context, item.point_id),
            )
        conn.commit()
    finally:
        conn.close()


def patch_point(point_id: int, patch: PointPatch) -> Point | None:
    """Update context text and/or status. Returns None if the point is missing."""
    if get_point(point_id) is None:
        return None
    updates = patch.model_dump(exclude_unset=True)
    if updates:
        assignments = ", ".join(f"{column} = ?" for column in updates)
        values = list(updates.values())
        values.append(point_id)
        conn = get_connection()
        try:
            conn.execute(
                f"UPDATE points SET {assignments} WHERE id = ?",
                values,
            )
            conn.commit()
        finally:
            conn.close()
    return get_point(point_id)


def list_note_ids() -> list[int]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id FROM notes ORDER BY id ASC").fetchall()
        return [int(row["id"]) for row in rows]
    finally:
        conn.close()


def _delete_chunks_on(conn: sqlite3.Connection, note_id: int | None) -> None:
    if note_id is None:
        ids = [int(row["id"]) for row in conn.execute("SELECT id FROM chunks")]
    else:
        ids = [
            int(row["id"])
            for row in conn.execute(
                "SELECT id FROM chunks WHERE note_id = ?", (note_id,)
            )
        ]
    for chunk_id in ids:
        conn.execute("DELETE FROM chunk_vec WHERE rowid = ?", (chunk_id,))
    if note_id is None:
        conn.execute("DELETE FROM chunks")
    else:
        conn.execute("DELETE FROM chunks WHERE note_id = ?", (note_id,))


def clear_chunk_index() -> None:
    conn = get_connection()
    try:
        _delete_chunks_on(conn, None)
        conn.commit()
    finally:
        conn.close()


def delete_chunks_for_note(note_id: int) -> None:
    conn = get_connection()
    try:
        _delete_chunks_on(conn, note_id)
        conn.commit()
    finally:
        conn.close()


def replace_note_chunks(
    note_id: int, items: list[tuple[int | None, str, bytes]]
) -> int:
    """Drop a note's chunks and write new text + vector rows in one transaction."""
    conn = get_connection()
    try:
        _delete_chunks_on(conn, note_id)
        for topic_id, text, embedding in items:
            cursor = conn.execute(
                """
                INSERT INTO chunks (note_id, topic_id, text)
                VALUES (?, ?, ?)
                """,
                (note_id, topic_id, text),
            )
            chunk_id = int(cursor.lastrowid)
            conn.execute(
                "INSERT INTO chunk_vec(rowid, embedding) VALUES (?, ?)",
                (chunk_id, embedding),
            )
        conn.commit()
        return len(items)
    finally:
        conn.close()


def search_chunk_rows(
    query_blob: bytes,
    k: int,
    note_ids: Sequence[int] | None = None,
    board_id: int | None = None,
) -> list[dict[str, object]]:
    """KNN over chunk_vec. note_ids / board_id filter chunks inside sqlite-vec, before top-k."""
    conn = get_connection()
    try:
        if note_ids or board_id is not None:
            clauses: list[str] = []
            params: list[object] = []
            if note_ids:
                clauses.append(f"note_id IN ({', '.join('?' for _ in note_ids)})")
                params.extend(note_ids)
            if board_id is not None:
                clauses.append("note_id IN (SELECT id FROM notes WHERE board_id = ?)")
                params.append(board_id)
            matches = conn.execute(
                f"""
                SELECT rowid, distance
                FROM chunk_vec
                WHERE embedding MATCH ?
                  AND k = ?
                  AND rowid IN (SELECT id FROM chunks WHERE {' AND '.join(clauses)})
                ORDER BY distance
                """,
                (query_blob, k, *params),
            ).fetchall()
        else:
            matches = conn.execute(
                """
                SELECT rowid, distance
                FROM chunk_vec
                WHERE embedding MATCH ?
                  AND k = ?
                ORDER BY distance
                """,
                (query_blob, k),
            ).fetchall()
        hits: list[dict[str, object]] = []
        for match in matches:
            chunk = conn.execute(
                """
                SELECT id, note_id, topic_id, text
                FROM chunks
                WHERE id = ?
                """,
                (int(match["rowid"]),),
            ).fetchone()
            if chunk is None:
                continue
            hits.append(
                {
                    "id": chunk["id"],
                    "note_id": chunk["note_id"],
                    "topic_id": chunk["topic_id"],
                    "text": chunk["text"],
                    "distance": match["distance"],
                }
            )
        return hits
    finally:
        conn.close()


# --- Boards -----------------------------------------------------------------


def _board(row: sqlite3.Row) -> Board:
    return Board.model_validate(dict(row))


_BOARD_SELECT = """
    SELECT b.id, b.name, b.slug, b.description, b.created_at, b.last_opened_at,
           (SELECT COUNT(*) FROM notes n WHERE n.board_id = b.id) AS note_count,
           (SELECT COUNT(*) FROM file_folders f WHERE f.board_id = b.id) AS folder_count
    FROM boards b
"""


def list_boards() -> list[Board]:
    conn = get_connection()
    try:
        rows = conn.execute(_BOARD_SELECT + " ORDER BY b.id ASC").fetchall()
        return [_board(row) for row in rows]
    finally:
        conn.close()


def get_board(board_id: int) -> Board | None:
    conn = get_connection()
    try:
        row = conn.execute(_BOARD_SELECT + " WHERE b.id = ?", (board_id,)).fetchone()
        return _board(row) if row is not None else None
    finally:
        conn.close()


def default_board_id() -> int:
    """The last-opened Board: where notes land when no Board is named (e.g. Send to board)."""
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT id FROM boards
            ORDER BY last_opened_at IS NULL, last_opened_at DESC, id ASC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            raise RuntimeError("no Board exists")
        return int(row["id"])
    finally:
        conn.close()


def _unique_slug(conn: sqlite3.Connection, name: str, board_id: int | None = None) -> str:
    base = board_slug(name)
    slug = base
    suffix = 2
    while True:
        row = conn.execute("SELECT id FROM boards WHERE slug = ?", (slug,)).fetchone()
        if row is None or int(row["id"]) == board_id:
            return slug
        slug = f"{base}-{suffix}"
        suffix += 1


def _clean_description(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def create_board(payload: BoardCreate) -> Board:
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO boards (name, slug, description, created_at, last_opened_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.name, _unique_slug(conn, payload.name), _clean_description(payload.description), now, now),
        )
        conn.commit()
        board_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise ValueError("That name's already taken. Try another.") from exc
    finally:
        conn.close()
    board = get_board(board_id)
    if board is None:
        raise RuntimeError("board insert succeeded but row was not readable")
    return board


def patch_board(board_id: int, patch: BoardPatch) -> Board | None:
    if get_board(board_id) is None:
        return None
    updates = patch.model_dump(exclude_unset=True)
    conn = get_connection()
    try:
        if updates.get("name") is not None:
            conn.execute(
                "UPDATE boards SET name = ?, slug = ? WHERE id = ?",
                (updates["name"], _unique_slug(conn, updates["name"], board_id), board_id),
            )
        if "description" in updates:
            conn.execute(
                "UPDATE boards SET description = ? WHERE id = ?",
                (_clean_description(updates["description"]), board_id),
            )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ValueError("That name's already taken. Try another.") from exc
    finally:
        conn.close()
    return get_board(board_id)


def open_board(board_id: int) -> Board | None:
    """Mark a Board as last opened, so it is the default next time."""
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE boards SET last_opened_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), board_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_board(board_id)


def board_folder_ids(board_id: int) -> list[int]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT id FROM file_folders WHERE board_id = ?", (board_id,)).fetchall()
        return [int(row["id"]) for row in rows]
    finally:
        conn.close()


def delete_board_row(board_id: int) -> None:
    """Delete the Board's notes and the Board itself. Callers remove its Files folders first."""
    conn = get_connection()
    try:
        count = int(conn.execute("SELECT COUNT(*) FROM boards").fetchone()[0])
        if count <= 1:
            raise ValueError("You can't delete your last Board.")
    finally:
        conn.close()
    for summary in list_notes(board_id):
        delete_note(summary.id)
    conn = get_connection()
    try:
        conn.execute("DELETE FROM boards WHERE id = ?", (board_id,))
        conn.commit()
    finally:
        conn.close()


def move_note(note_id: int, board_id: int) -> NoteDetail | None:
    """Move a note to another Board. Strings to notes left behind are cut (ADR 0002)."""
    if get_note(note_id) is None:
        return None
    if get_board(board_id) is None:
        raise KeyError(board_id)
    conn = get_connection()
    try:
        conn.execute("UPDATE notes SET board_id = ? WHERE id = ?", (board_id, note_id))
        conn.execute(
            """
            DELETE FROM connections
            WHERE (from_note_id = :id AND to_note_id IN (SELECT id FROM notes WHERE board_id != :board))
               OR (to_note_id = :id AND from_note_id IN (SELECT id FROM notes WHERE board_id != :board))
            """,
            {"id": note_id, "board": board_id},
        )
        conn.commit()
    finally:
        conn.close()
    return get_note(note_id)
