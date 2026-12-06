"""Turnitin-style similarity, against what Atlas can reach: the user's Papers and OpenAlex abstracts.

Two kinds of match, both reported per word of the Manuscript:
- exact: a run of at least SHINGLE consecutive words (case and punctuation ignored) that also
  appears in a source;
- paraphrase: a sentence whose MiniLM embedding is at least PARAPHRASE_COSINE close to a source
  sentence, and that is not already mostly an exact match.

The score is the share of countable words that match. Words inside quotation marks are not
counted, and the reference list never reaches here (the parser drops it). When one passage
matches several sources it is credited to the source with the most matched words overall,
as Turnitin's primary-source view does.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from app import research_store
from app.db import get_connection
from app.tei import full_text

SHINGLE = 8
PARAPHRASE_COSINE = 0.85
MIN_SENTENCE_WORDS = 8
MAX_QUOTE_WORDS = 80

EmbedFn = Callable[[Sequence[str]], list[list[float]]]

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_OPEN_QUOTES = ('"', "“")
_CLOSE_QUOTES = ('"', "”")


@dataclass
class Source:
    key: str
    title: str
    kind: str  # "library" | "openalex"
    text: str
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    study_id: int | None = None


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def quoted_mask(words: list[str]) -> list[bool]:
    """True for words inside quotation marks (opening and closing word included)."""
    mask = [False] * len(words)
    inside, start = False, 0
    for i, word in enumerate(words):
        opened_here = False
        if not inside and word.startswith(_OPEN_QUOTES):
            inside, start, opened_here = True, i, True
        if not inside:
            continue
        mask[i] = True
        stripped = word.rstrip(".,;:!?)")
        if stripped.endswith(_CLOSE_QUOTES) and not (opened_here and len(stripped) == 1):
            inside = False
        elif i - start >= MAX_QUOTE_WORDS:
            # An unclosed mark (or inch sign) is not a quotation: undo it.
            for j in range(start, i + 1):
                mask[j] = False
            inside = False
    return mask


def _shingles(tokens: list[str]) -> dict[str, list[int]]:
    found: dict[str, list[int]] = defaultdict(list)
    for i in range(len(tokens) - SHINGLE + 1):
        window = tokens[i : i + SHINGLE]
        if all(window):
            found[" ".join(window)].append(i)
    return found


def _sentences(words: list[str]) -> list[tuple[int, int]]:
    """(start, end) word offsets of each sentence."""
    spans = []
    start = 0
    for i, word in enumerate(words):
        if word.endswith((".", "!", "?")) or i == len(words) - 1:
            spans.append((start, i + 1))
            start = i + 1
    return spans


def compute(
    units: list[tuple[int, str]],
    sources: list[Source],
    embed: EmbedFn | None,
) -> dict[str, Any]:
    """units: (section index, text). Returns the report section (without the query/notes)."""
    unit_words = [(idx, text.split()) for idx, text in units]
    masks = [quoted_mask(words) for _, words in unit_words]
    total = sum(sum(1 for q in mask if not q) for mask in masks)

    # Exact matches: every source shingle → the sources that contain it.
    shingle_sources: dict[str, set[str]] = defaultdict(set)
    for source in sources:
        for shingle in _shingles([_norm(w) for w in source.text.split()]):
            shingle_sources[shingle].add(source.key)

    hits: list[tuple[int, int, set[str]]] = []  # (unit, start word, sources)
    for u, (_, words) in enumerate(unit_words):
        for shingle, starts in _shingles([_norm(w) for w in words]).items():
            if shingle in shingle_sources:
                hits.extend((u, start, shingle_sources[shingle]) for start in starts)

    # Primary source: the one with the most matched shingles overall wins shared passages.
    weight: dict[str, int] = defaultdict(int)
    for _, _, keys in hits:
        for key in keys:
            weight[key] += 1
    owner: list[list[tuple[str, str] | None]] = [[None] * len(words) for _, words in unit_words]
    for u, start, keys in hits:
        best = max(keys, key=lambda k: (weight[k], k))
        for i in range(start, start + SHINGLE):
            if not masks[u][i]:
                owner[u][i] = (best, "exact")

    # Paraphrases: sentence embeddings, only for sentences not already mostly exact.
    if embed is not None and sources:
        candidates: list[tuple[int, int, int, str]] = []
        for u, (_, words) in enumerate(unit_words):
            for start, end in _sentences(words):
                if end - start < MIN_SENTENCE_WORDS:
                    continue
                exact = sum(1 for i in range(start, end) if owner[u][i] is not None)
                if exact * 2 >= end - start:
                    continue
                candidates.append((u, start, end, " ".join(words[start:end])))
        source_sentences: list[tuple[str, str]] = []
        for source in sources:
            for sentence in _SENTENCE_END.split(source.text):
                if len(sentence.split()) >= MIN_SENTENCE_WORDS:
                    source_sentences.append((source.key, sentence))
        if candidates and source_sentences:
            mine = np.asarray(embed([c[3] for c in candidates]), dtype=np.float32)
            theirs = np.asarray(embed([s for _, s in source_sentences]), dtype=np.float32)
            mine /= np.linalg.norm(mine, axis=1, keepdims=True) + 1e-9
            theirs /= np.linalg.norm(theirs, axis=1, keepdims=True) + 1e-9
            scores = mine @ theirs.T
            for row, (u, start, end, _) in enumerate(candidates):
                col = int(np.argmax(scores[row]))
                if scores[row, col] >= PARAPHRASE_COSINE:
                    key = source_sentences[col][0]
                    for i in range(start, end):
                        if owner[u][i] is None and not masks[u][i]:
                            owner[u][i] = (key, "paraphrase")

    # Tally and merge consecutive words into ranges.
    per_source: dict[str, int] = defaultdict(int)
    matches: list[dict[str, Any]] = []
    for u, (section, words) in enumerate(unit_words):
        run: dict[str, Any] | None = None
        for i, cell in enumerate(owner[u]):
            if cell is not None:
                per_source[cell[0]] += 1
            if run is not None and (cell is None or (cell[0], cell[1]) != (run["source"], run["kind"])):
                matches.append(run)
                run = None
            if cell is not None and run is None:
                run = {"section": section, "start": i, "end": i + 1, "source": cell[0], "kind": cell[1]}
            elif cell is not None and run is not None:
                run["end"] = i + 1
        if run is not None:
            matches.append(run)

    by_key = {s.key: s for s in sources}
    matched = sum(per_source.values())
    ranked = sorted(per_source.items(), key=lambda kv: -kv[1])
    return {
        "percent": round(100 * matched / total) if total else 0,
        "total_words": total,
        "sources": [
            {
                "key": key,
                "title": by_key[key].title,
                "kind": by_key[key].kind,
                "percent": round(100 * count / total, 1) if total else 0,
                "words": count,
                "year": by_key[key].year,
                "venue": by_key[key].venue,
                "doi": by_key[key].doi,
                "study_id": by_key[key].study_id,
            }
            for key, count in ranked
        ],
        "matches": matches,
    }


def library_sources() -> list[Source]:
    """Every uploaded Paper's full text (bibliography excluded), from its parse output."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, title, year, venue, doi FROM studies WHERE state = 'paper' ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    sources = []
    for row in rows:
        pdf = research_store.pdf_path(int(row["id"]))
        tei, txt = pdf.with_suffix(".tei.xml"), pdf.with_suffix(".txt")
        if tei.is_file():
            text = full_text(tei.read_text(encoding="utf-8"))
        elif txt.is_file():
            text = txt.read_text(encoding="utf-8")
        else:
            continue
        if text.strip():
            sources.append(
                Source(
                    key=f"study:{row['id']}",
                    title=str(row["title"]),
                    kind="library",
                    text=text,
                    year=row["year"],
                    venue=row["venue"],
                    doi=row["doi"],
                    study_id=int(row["id"]),
                )
            )
    return sources


def openalex_sources(works: list[dict[str, Any]]) -> list[Source]:
    return [
        Source(
            key=f"openalex:{w['id']}",
            title=w["title"],
            kind="openalex",
            text=w["abstract"],
            year=w.get("year"),
            venue=w.get("venue"),
            doi=w.get("doi"),
        )
        for w in works
        if w.get("abstract")
    ]


def manuscript_units(parsed: dict[str, Any]) -> list[tuple[int, str]]:
    """Section -1 is the abstract; the rest keep their index in parsed['sections']."""
    units = [(-1, parsed["abstract"])] if parsed.get("abstract") else []
    units += [(i, s["text"]) for i, s in enumerate(parsed.get("sections", []))]
    return units
