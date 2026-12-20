"""Content-addressed paper versions. Module rows own access, never a client-supplied hash."""

from contextlib import closing
from hashlib import sha256
import sqlite3
from threading import RLock

from app.db import get_connection
from app.paper_search import chunks, search as search

transfer_lock = RLock()


def migrate(conn: sqlite3.Connection) -> None:
    # Execute individually so migration stays in the caller's transaction.
    for statement in (
        "CREATE TABLE documents (digest TEXT PRIMARY KEY, indexed INTEGER DEFAULT 0)",
        """CREATE TABLE document_links (
            digest TEXT NOT NULL REFERENCES documents,
            study_id INTEGER UNIQUE REFERENCES studies ON DELETE CASCADE,
            manuscript_id INTEGER UNIQUE REFERENCES manuscripts ON DELETE CASCADE,
            compare_allowed INTEGER NOT NULL DEFAULT 0,
            CHECK ((study_id IS NULL) != (manuscript_id IS NULL)))""",
        "CREATE INDEX document_versions ON document_links(digest)",
        "CREATE VIRTUAL TABLE passages USING fts5(digest UNINDEXED, ordinal UNINDEXED, body, tokenize='porter unicode61')",
        """CREATE TRIGGER unlink_lead AFTER UPDATE OF state ON studies WHEN NEW.state='lead'
           BEGIN DELETE FROM document_links WHERE study_id=NEW.id; END""",
        """CREATE TRIGGER forget_document AFTER DELETE ON document_links
           WHEN NOT EXISTS (SELECT 1 FROM document_links WHERE digest=OLD.digest)
           BEGIN DELETE FROM passages WHERE digest=OLD.digest;
                 DELETE FROM documents WHERE digest=OLD.digest; END""",
    ):
        conn.execute(statement)


def register(conn, data: bytes, *, study_id=None, manuscript_id=None) -> str:
    digest = sha256(data).hexdigest()
    conn.execute("INSERT OR IGNORE INTO documents(digest) VALUES (?)", (digest,))
    conn.execute(
        """INSERT INTO document_links(digest,study_id,manuscript_id)
                    VALUES (?,?,?) ON CONFLICT DO NOTHING""",
        (digest, study_id, manuscript_id),
    )
    return digest


def resolve(module: str, key: int) -> str:
    """Lazily register legacy uploads without scanning private files at startup."""
    from app import research_store
    from app.review import store

    research = module == "research"
    column = "study_id" if research else "manuscript_id"
    with closing(get_connection()) as conn, conn:
        row = conn.execute(
            f"SELECT digest FROM document_links WHERE {column}=?", (key,)
        ).fetchone()
        if row:
            return row[0]
        if research:
            row = research_store.study_row(key)
            if not row or row["state"] != "paper":
                raise FileNotFoundError
            path = research_store.pdf_path(key)
        else:
            kind = store.manuscript_kind(key)
            if not kind:
                raise FileNotFoundError
            path = store.source_path(key, kind)
        return register(conn, path.read_bytes(), **{column: key})


def ingest(module: str, key: int, text: str, *, sections=None) -> None:
    digest = resolve(module, key)
    if sections is None:
        from app.review.parse import _is_heading

        sections = []
        heading, lines = "", []
        for line in text.splitlines():
            if _is_heading(line):
                sections.append((heading, " ".join(lines)))
                heading, lines = line.strip(), []
            else:
                lines.append(line)
        sections.append((heading, " ".join(lines)))
    blocks = list(chunks(sections))
    if not blocks:
        return
    priority = 2 if module == "research" else 1
    with closing(get_connection()) as conn, conn:
        if not conn.execute(
            "UPDATE documents SET indexed=? WHERE digest=? AND indexed<=?",
            (priority, digest, priority),
        ).rowcount:
            return
        conn.execute("DELETE FROM passages WHERE digest=?", (digest,))
        conn.execute("DELETE FROM passage_details WHERE digest=?", (digest,))
        conn.executemany(
            "INSERT INTO passages VALUES (?,?,?)",
            ((digest, i, body) for i, (_, body) in enumerate(blocks, 1)),
        )
        conn.executemany(
            "INSERT INTO passage_details(digest,ordinal,section) VALUES (?,?,?)",
            ((digest, i, head) for i, (head, _) in enumerate(blocks, 1)),
        )


def ensure_index(module: str, key: int, digest: str) -> bool:
    from app import research_store, tei
    from app.review import parse, store

    with closing(get_connection()) as conn:
        row = conn.execute(
            "SELECT section FROM passage_details WHERE digest=? LIMIT 1", (digest,)
        ).fetchone()
        if row and row["section"]:
            return True
        if row:
            # Prefer the original Research parse for shared pre-v21 PDFs.
            study = conn.execute(
                "SELECT study_id FROM document_links WHERE digest=? AND study_id IS NOT NULL",
                (digest,),
            ).fetchone()
            if study:
                module, key = "research", study[0]
    try:
        if module == "research":
            path = research_store.pdf_path(key)
            xml = path.with_suffix(".tei.xml")
            if xml.exists():
                ingest(module, key, "", sections=tei.evidence_sections(xml.read_text()))
            else:
                ingest(module, key, path.with_suffix(".txt").read_text())
        else:
            ingest(
                module,
                key,
                "",
                sections=parse.evidence_sections(store.read_parsed(key) or {}),
            )
    except FileNotFoundError:
        return bool(row)
    with closing(get_connection()) as conn:
        return bool(
            conn.execute(
                "SELECT 1 FROM passage_details WHERE digest=?", (digest,)
            ).fetchone()
        )


def comparisons(subject: str) -> list[dict]:
    """Only explicitly granted papers, excluding any byte-identical subject."""
    with closing(get_connection()) as conn:
        return [
            dict(row)
            for row in conn.execute(
                """
            SELECT s.id, s.title, s.year, s.venue, s.doi, d.digest FROM studies s JOIN document_links d ON s.id=d.study_id
            WHERE s.state='paper' AND d.compare_allowed AND d.digest<>? ORDER BY s.title, s.id
        """,
                (subject,),
            )
        ]


def register_existing_destination(research: bool, folder_id: int | None) -> None:
    """Backfill only unregistered PDFs in the target workspace before the first transfer."""
    with closing(get_connection()) as conn:
        if research:
            rows = conn.execute("""SELECT m.id FROM manuscripts m LEFT JOIN document_links d
                ON d.manuscript_id=m.id WHERE m.kind='pdf' AND d.digest IS NULL""").fetchall()
        else:
            rows = conn.execute(
                """SELECT s.id FROM studies s LEFT JOIN document_links d
                ON d.study_id=s.id WHERE s.state='paper' AND s.folder_id=? AND d.digest IS NULL""",
                (folder_id,),
            ).fetchall()
    for row in rows:
        try:
            resolve("review" if research else "research", row[0])
        except FileNotFoundError:
            continue
