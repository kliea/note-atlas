"""Document-scoped FTS5 and normalized MiniLM retrieval with reciprocal rank fusion."""

from contextlib import closing
import logging
import re
import sqlite3
from typing import Literal

import numpy as np

from app import embed
from app.config import embed_model
from app.db import get_connection

Mode = Literal["keyword", "semantic", "hybrid"]
MIN_COSINE = 0.30
STOP = set(
    "a an and are as at be by did do does for from how in is it of on or paper study that the this to was were what when where which why with".split()
)


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE passage_details (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        digest TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
        ordinal INTEGER NOT NULL, section TEXT NOT NULL, model TEXT, vector BLOB,
        UNIQUE(digest, ordinal))""")
    # Keep v20 FTS text searchable if a legacy parse sidecar is missing.
    conn.execute("""INSERT INTO passage_details(digest, ordinal, section)
                    SELECT digest, ordinal, '' FROM passages""")


def chunks(sections):
    for heading, text in sections:
        words = text.split()
        for start in range(0, len(words), 180):
            if start and len(words) - start <= 40:
                break
            yield heading.strip() or "Full text", " ".join(words[start : start + 220])


def _semantic(rows, question):
    model = embed_model()
    missing = [r for r in rows if r["model"] != model or not r["vector"]]
    texts = [f"{r['section']}\n{r['body']}" for r in missing]
    query, *encoded = embed.embed_texts([question, *texts])
    updates = {
        r["id"]: embed.serialize_embedding(v)
        for r, v in zip(missing, encoded, strict=True)
    }
    if updates:
        with closing(get_connection()) as conn, conn:
            # An index replacement allocates fresh IDs. Late vectors cannot overwrite it.
            conn.executemany(
                "UPDATE passage_details SET model=?,vector=? WHERE id=?",
                [(model, v, i) for i, v in updates.items()],
            )
    matrix = np.stack(
        [np.frombuffer(updates.get(r["id"], r["vector"]), dtype="<f4") for r in rows]
    )
    scores = matrix @ np.asarray(query, dtype=np.float32)
    return [
        rows[i]["ordinal"]
        for i in np.argsort(-scores, kind="stable")
        if scores[i] >= MIN_COSINE
    ]


def retrieve(
    digest: str, question: str, *, mode: Mode = "hybrid", limit: int = 5
) -> tuple[list[dict], bool]:
    terms = [
        w for w in dict.fromkeys(re.findall(r"\w+", question.lower())) if w not in STOP
    ][:32]
    if not terms or limit < 1:
        return [], False
    lexical, semantic = [], []
    with closing(get_connection()) as conn:
        conn.execute("BEGIN")
        rows = conn.execute(
            """SELECT d.*,p.body FROM passage_details d JOIN passages p
            ON p.digest=d.digest AND p.ordinal=d.ordinal WHERE d.digest=? ORDER BY d.ordinal""",
            (digest,),
        ).fetchall()
        if not rows:
            return [], False
        if mode != "semantic":
            query = " OR ".join(f'"{term}"' for term in terms)
            lexical = [
                r[0]
                for r in conn.execute(
                    """SELECT ordinal FROM passages
                WHERE digest=? AND passages MATCH ? ORDER BY rank, ordinal LIMIT ?""",
                    (digest, query, limit * 4),
                )
            ]
    fallback = False
    if mode != "keyword":
        try:
            semantic = _semantic(rows, question)[: limit * 4]
        except Exception:
            if mode == "semantic":
                raise
            logging.getLogger(__name__).warning(
                "Semantic search unavailable, using keyword matches"
            )
            fallback = True
    # A lone incidental stem in a long question is weak evidence. Retain
    # identifiers, short keyword queries, and matches supported by both ranks.
    by_id = {r["ordinal"]: r for r in rows}
    if mode == "hybrid" and not fallback and len(terms) >= 3:

        def supported(i):
            words = set(re.findall(r"\w+", by_id[i]["body"].lower()))
            hits = words.intersection(terms)
            return (
                i in semantic
                or len(hits) >= 2
                or any(any(ch.isdigit() for ch in t) for t in hits)
            )

        lexical = [i for i in lexical if supported(i)]
    scores = {}
    for ranking in (lexical, semantic):
        for rank, ordinal in enumerate(ranking, 1):
            scores[ordinal] = scores.get(ordinal, 0) + 1 / (60 + rank)
    return [
        dict(
            ordinal=i,
            body=by_id[i]["body"],
            section=by_id[i]["section"] or "Full text",
            matched_by="both"
            if i in lexical and i in semantic
            else "keyword"
            if i in lexical
            else "semantic",
            fallback=fallback,
        )
        for i in sorted(scores, key=lambda i: (-scores[i], i))[:limit]
    ], fallback


def search(
    digest: str, question: str, *, mode: Mode = "hybrid", limit: int = 5
) -> list[dict]:
    return retrieve(digest, question, mode=mode, limit=limit)[0]
