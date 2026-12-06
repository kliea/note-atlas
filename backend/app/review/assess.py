"""The reviewer: one schema-constrained call to the Review model, thinking on.

The model judges readiness, raises reviewer criticisms, and checks each contribution and the
research gap. It may name a venue only from the list it is given (the schema makes that an enum),
so it can never invent a journal or a quartile.
"""

from __future__ import annotations

import json
from typing import Any

from app.config import review_model
from app.llm import LlmError, chat

# ~150K characters stays inside the 64K-token bucket with room for the reply.
MAX_MANUSCRIPT_CHARS = 150_000
TIERS = ["q1_ready", "q1_with_major_revision", "mid_tier_journal", "conference_or_workshop", "not_ready"]

SYSTEM = """You are a senior researcher who has published widely and reviewed for both top-quartile (Q1) journals and lower-tier venues in this manuscript's field. You are reviewing a manuscript for its author, who wants an honest pre-submission assessment, not encouragement.

Assess:
1. Publication readiness: one tier from q1_ready, q1_with_major_revision, mid_tier_journal, conference_or_workshop, not_ready. Base it on novelty against the field, rigour of method and evaluation, strength of evidence for each claimed contribution, and clarity of the research gap. Give the two or three reasons that decide the tier.
2. Reviewer criticisms: the specific points a demanding peer reviewer would raise, most serious first. Check especially whether the headline claims are backed by statistically significant, end-to-end results, and what the method costs (for example extra manual work, compute, or data). Each item names the problem, why a reviewer would care, and a concrete fix. Mark each major or minor.
3. Contributions: for each contribution the manuscript claims, whether the manuscript shows it is new and supported (supported, weakly_supported, unsupported) and what is missing.
4. Research gap: whether it is explicit, implied or missing, and what a stronger gap statement would need.
5. Venue fit: if candidate venues are listed, pick up to three that fit the manuscript's topic and current readiness, and say why. Choose only from that list.

Rules:
- Ground every point in the manuscript. Quote or paraphrase the part you rely on.
- Do not invent citations, journal names, impact factors, acceptance rates, quartiles or prior work. If you say the authors should cover a kind of baseline or literature, describe it, do not cite it.
- Journal quartile depends on the field and the specific venue; the tier is a readiness judgement, not a prediction of acceptance.
- Be direct. No praise that carries no information."""


def schema(venue_names: list[str]) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "readiness": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": TIERS},
                "reasons": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["tier", "reasons"],
        },
        "criticisms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["major", "minor"]},
                    "issue": {"type": "string"},
                    "why_it_matters": {"type": "string"},
                    "fix": {"type": "string"},
                },
                "required": ["severity", "issue", "why_it_matters", "fix"],
            },
        },
        "contributions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "contribution": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["supported", "weakly_supported", "unsupported"]},
                    "missing": {"type": "string"},
                },
                "required": ["contribution", "verdict", "missing"],
            },
        },
        "research_gap": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["explicit", "implied", "missing"]},
                "assessment": {"type": "string"},
                "stronger_gap_needs": {"type": "string"},
            },
            "required": ["status", "assessment", "stronger_gap_needs"],
        },
        "cannot_judge": {"type": "array", "items": {"type": "string"}},
    }
    required = ["readiness", "criticisms", "contributions", "research_gap", "cannot_judge"]
    if venue_names:
        properties["venue_fit"] = {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "venue": {"type": "string", "enum": venue_names},
                    "why": {"type": "string"},
                },
                "required": ["venue", "why"],
            },
        }
        required.append("venue_fit")
    return {"type": "object", "properties": properties, "required": required}


def _venue_lines(venues: list[dict[str, Any]]) -> str:
    lines = []
    for venue in venues:
        quartile = venue.get("quartile") or "unranked"
        category = venue.get("category") or "no category"
        lines.append(f"- {venue['title']} ({venue.get('type') or 'journal'}; {quartile} in {category})")
    return "\n".join(lines)


def build_messages(
    title: str,
    text: str,
    *,
    similarity: dict[str, Any] | None = None,
    venues: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    parts = [f"Title: {title}", "", "Manuscript:", text[:MAX_MANUSCRIPT_CHARS]]
    if similarity:
        top = ", ".join(
            f"{s['title']} ({s['percent']}%)" for s in similarity.get("sources", [])[:5]
        )
        parts += ["", f"Similarity check: {similarity.get('percent', 0)}% of the text matches known sources. Top sources: {top or 'none'}."]
    if venues:
        parts += ["", "Candidate venues (Scopus-indexed; quartile from SCImago):", _venue_lines(venues)]
    else:
        # Otherwise the model lists "venue_fit" under cannot_judge, which reads as a bug.
        parts += ["", "No candidate venues were given: skip venue fit entirely and do not mention it."]
    parts +=["", "Give your assessment as JSON."]
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def assess(
    title: str,
    text: str,
    *,
    similarity: dict[str, Any] | None = None,
    venues: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    names = [v["title"] for v in venues or []]
    raw = chat(
        build_messages(title, text, similarity=similarity, venues=venues),
        schema=schema(names),
        temperature=0.2,
        priority="research",
        timeout=1800.0,
        model=review_model(),
        think=True,
    )
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LlmError("reviewer returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise LlmError("reviewer returned a non-object")
    # A model can repeat a venue or overrun; keep the first three distinct picks.
    seen: set[str] = set()
    picks = []
    for item in data.get("venue_fit", []):
        if item.get("venue") in names and item["venue"] not in seen:
            seen.add(item["venue"])
            picks.append(item)
    data["venue_fit"] = picks[:3]
    return data
