"""Target venues: journals and proceedings where related work was published, Scopus-indexed only.

The Scopus check and every quartile come from an imported SCImago Journal Rank CSV (built on
Scopus, with a quartile per subject category). Atlas never downloads that file; the user does.
A venue's quartile is taken in the subject category that best fits this Manuscript: the
category shared most widely across all the candidate venues.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from typing import Any

from app.db import get_connection
from app.review.models import SjrStatus

MAX_TARGETS = 10
KEEP_TYPES = {"journal", "conference and proceedings"}

_CATEGORY = re.compile(r"^(?P<name>.+?)\s*\((?P<q>Q[1-4])\)\s*$")
_YEAR = re.compile(r"\((\d{4})\)")


def normalize_issn(value: str) -> str:
    return re.sub(r"[^0-9Xx]", "", value).upper()


def _number(value: str) -> float | None:
    value = value.strip().replace(".", "").replace(",", ".") if "," in value else value.strip()
    try:
        return float(value)
    except ValueError:
        return None


def parse_sjr_csv(data: bytes) -> tuple[list[dict[str, Any]], int | None]:
    """Rows from SCImago's export (semicolon-separated, decimal commas). One row per ISSN."""
    text = data.decode("utf-8-sig", errors="replace")
    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    fields = {name.strip().lower(): name for name in reader.fieldnames or []}
    for needed in ("sourceid", "title", "issn", "categories"):
        if needed not in fields:
            raise ValueError(f"not a SCImago export: no {needed!r} column")
    year = None
    for name in reader.fieldnames or []:
        match = _YEAR.search(name)
        if match:
            year = int(match.group(1))
            break

    rows = []
    for raw in reader:
        def get(key: str) -> str:
            column = fields.get(key)
            return (raw.get(column) or "").strip() if column else ""

        categories = []
        for part in get("categories").split(";"):
            match = _CATEGORY.match(part.strip())
            if match:
                categories.append({"name": match.group("name"), "quartile": match.group("q")})
            elif part.strip():
                categories.append({"name": part.strip(), "quartile": None})
        for issn in {normalize_issn(i) for i in get("issn").split(",")}:
            if len(issn) == 8:
                rows.append(
                    {
                        "issn": issn,
                        "sourceid": get("sourceid"),
                        "title": get("title"),
                        "type": get("type").lower() or None,
                        "sjr": _number(get("sjr")),
                        "best_quartile": get("sjr best quartile") or None,
                        "categories": categories,
                    }
                )
    return rows, year


def import_sjr(data: bytes) -> SjrStatus:
    rows, year = parse_sjr_csv(data)
    if not rows:
        raise ValueError("the file has no journals with an ISSN")
    conn = get_connection()
    try:
        conn.execute("DELETE FROM sjr_venues")
        conn.executemany(
            "INSERT OR REPLACE INTO sjr_venues (issn, sourceid, title, type, sjr, best_quartile, categories_json, year) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["issn"], r["sourceid"], r["title"], r["type"], r["sjr"], r["best_quartile"], json.dumps(r["categories"]), year)
                for r in rows
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return sjr_status()


def sjr_status() -> SjrStatus:
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(DISTINCT sourceid) AS n, MAX(year) AS year FROM sjr_venues").fetchone()
    finally:
        conn.close()
    count = int(row["n"] or 0)
    return SjrStatus(loaded=count > 0, venues=count, year=row["year"])


def _lookup(issns: set[str]) -> dict[str, dict[str, Any]]:
    if not issns:
        return {}
    conn = get_connection()
    try:
        found: dict[str, dict[str, Any]] = {}
        listed = sorted(issns)
        for i in range(0, len(listed), 500):
            batch = listed[i : i + 500]
            marks = ",".join("?" * len(batch))
            for row in conn.execute(f"SELECT * FROM sjr_venues WHERE issn IN ({marks})", batch):
                found[str(row["issn"])] = {
                    "sourceid": str(row["sourceid"]),
                    "title": str(row["title"]),
                    "type": row["type"],
                    "sjr": row["sjr"],
                    "best_quartile": row["best_quartile"],
                    "categories": json.loads(row["categories_json"] or "[]"),
                }
    finally:
        conn.close()
    return found


def target_venues(works: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank Scopus-indexed venues of related works by how much closely related work they hold."""
    status = sjr_status()
    if not status.loaded:
        return {
            "sjr_loaded": False,
            "sjr_year": None,
            "targets": [],
            "skipped_non_scopus": 0,
            "note": "Import the SCImago journal list to see Scopus-indexed venues with quartiles.",
        }
    found = _lookup({normalize_issn(i) for w in works for i in w.get("issns", [])})

    score: dict[str, float] = defaultdict(float)
    count: Counter[str] = Counter()
    info: dict[str, dict[str, Any]] = {}
    issn_of: dict[str, str] = {}
    skipped: set[str] = set()
    for work in works:
        venue = next((found[normalize_issn(i)] for i in work.get("issns", []) if normalize_issn(i) in found), None)
        if venue is None:
            if work.get("venue"):
                skipped.add(str(work["venue"]).lower())
            continue
        if (venue["type"] or "journal") not in KEEP_TYPES:
            continue
        key = venue["sourceid"]
        # Earlier search ranks and works found by several searches weigh more.
        score[key] += work.get("hits", 1) / (1 + work.get("rank", 0))
        count[key] += 1
        info[key] = venue
        issn_of.setdefault(key, next(normalize_issn(i) for i in work["issns"] if normalize_issn(i) in found))

    # The field of this Manuscript: subject categories weighted by the related work in them.
    field: Counter[str] = Counter()
    for key, venue in info.items():
        for category in venue["categories"]:
            field[category["name"]] += count[key]

    targets = []
    for key in sorted(score, key=lambda k: -score[k])[:MAX_TARGETS]:
        venue = info[key]
        best = max(venue["categories"], key=lambda c: (field[c["name"]], c["quartile"] == "Q1"), default=None)
        targets.append(
            {
                "title": venue["title"],
                "issn": issn_of[key],
                "type": venue["type"],
                "quartile": best["quartile"] if best else venue["best_quartile"],
                "category": best["name"] if best else None,
                "best_quartile": venue["best_quartile"],
                "sjr": venue["sjr"],
                "related_works": count[key],
            }
        )
    return {
        "sjr_loaded": True,
        "sjr_year": status.year,
        "targets": targets,
        "skipped_non_scopus": len(skipped),
        "note": None if targets else "None of the related works' venues is in the Scopus list.",
    }
