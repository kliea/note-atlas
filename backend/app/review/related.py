"""Related work for a Manuscript, found on OpenAlex by keyphrases only.

The Manuscript's text never leaves the machine: a local model picks a few keyphrases from the
title and abstract, and only those (plus the title) are sent as OpenAlex searches. The results
feed both the similarity check (their abstracts) and the venue search (their journals).
Searches are cached like every other OpenAlex response, so a re-run costs nothing.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app import openalex, research_store, scholarly
from app.config import review_observer_model
from app.llm import LlmError, chat
from app.works import ApiError, BudgetExhausted

log = logging.getLogger(__name__)

MAX_PHRASES = 8
PER_SEARCH = 25
_SELECT = "id,doi,title,publication_year,primary_location,abstract_inverted_index,relevance_score"

_PHRASE_SCHEMA = {
    "type": "object",
    "properties": {"keyphrases": {"type": "array", "items": {"type": "string"}}},
    "required": ["keyphrases"],
}


def keyphrases(title: str, abstract: str) -> list[str]:
    """3-5 word search phrases for the Manuscript's topic and method; the title alone if the model fails."""
    prompt = (
        "Give up to 8 short search phrases (2-5 words each) that a researcher would type into a "
        "scholarly search engine to find work closely related to this manuscript: its topic, method, "
        "and application domain. No author names, no numbers from the results.\n\n"
        f"Title: {title}\nAbstract: {abstract[:3000]}"
    )
    try:
        raw = chat(
            [{"role": "user", "content": prompt}],
            schema=_PHRASE_SCHEMA,
            temperature=0,
            priority="research",
            model=review_observer_model(),
            timeout=300.0,
        )
        phrases = [str(p).strip() for p in json.loads(raw).get("keyphrases", [])]
    except (LlmError, json.JSONDecodeError, AttributeError):
        phrases = []
    seen: set[str] = set()
    unique = []
    for phrase in phrases:
        key = phrase.lower()
        if 3 <= len(phrase) <= 80 and key not in seen:
            seen.add(key)
            unique.append(phrase)
    return unique[:MAX_PHRASES]


def _work(data: dict[str, Any], rank: int) -> dict[str, Any]:
    location = data.get("primary_location") or {}
    source = location.get("source") or {}
    issns = [i for i in (source.get("issn") or []) if i]
    if source.get("issn_l") and source["issn_l"] not in issns:
        issns.insert(0, source["issn_l"])
    return {
        "id": openalex.short_id(str(data.get("id", ""))),
        "doi": openalex.normalize_doi(data.get("doi")),
        "title": str(data.get("title") or ""),
        "year": data.get("publication_year"),
        "abstract": openalex._abstract(data.get("abstract_inverted_index")) or "",
        "venue": source.get("display_name"),
        "venue_type": source.get("type"),
        "issns": issns,
        "rank": rank,
    }


def _search(phrase: str) -> list[dict[str, Any]]:
    key = f"review-search:{phrase.lower()}"
    cached = research_store.cache_get(key)
    if cached:
        results = json.loads(cached)
    else:
        payload = openalex._get("/works", {"search": phrase, "select": _SELECT, "per_page": str(PER_SEARCH)})
        results = (payload or {}).get("results", [])
        research_store.cache_put({key: json.dumps(results)})
    return [_work(item, rank) for rank, item in enumerate(results)]


def find_related(title: str, abstract: str) -> dict[str, Any]:
    """{"query": [...], "works": [...], "note": str|None}. Works are de-duplicated, best rank kept."""
    if not scholarly.api_enabled():
        return {"query": [], "works": [], "note": "The scholarly API is switched off, so only your library was checked."}
    phrases = keyphrases(title, abstract)
    query = ([title] if title else []) + phrases
    works: dict[str, dict[str, Any]] = {}
    note = None
    for phrase in query:
        try:
            found = _search(phrase)
        except BudgetExhausted:
            note = "The OpenAlex daily budget ran out partway; some related work may be missing."
            break
        except ApiError as exc:
            log.warning("OpenAlex search failed for %r: %s", phrase, exc)
            note = "OpenAlex could not be reached for some searches."
            continue
        for work in found:
            if not work["id"]:
                continue
            existing = works.get(work["id"])
            if existing is None:
                work["hits"] = 1
                works[work["id"]] = work
            else:
                existing["hits"] += 1
                existing["rank"] = min(existing["rank"], work["rank"])
    return {"query": query, "works": list(works.values()), "note": note}
