"""The Review job queue: one worker, one Manuscript run at a time, resumable by step.

A run walks STEPS in order and fills one Review Report. Each step reads what earlier steps
saved, so a retry re-runs only the step that failed.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from app import grobid
from app.config import review_model, review_observer_model
from app.research_jobs import GROBID_IDLE_STOP_SECONDS, _Worker
from app.embed import embed_texts
from app.llm import next_token_choices
from app.review import ai_score, assess, parse, related, similarity, store, venues

log = logging.getLogger(__name__)


def _parsed(manuscript_id: int) -> dict:
    parsed = store.read_parsed(manuscript_id)
    if parsed is None:
        raise RuntimeError("the Manuscript has not been parsed")
    return parsed


def _step_parse(job_id: int, manuscript_id: int) -> None:
    """Parse once per Manuscript; later runs reuse the parse."""
    if store.read_parsed(manuscript_id) is not None:
        return
    kind = store.manuscript_kind(manuscript_id) or "pdf"
    parsed = parse.parse_manuscript(store.source_path(manuscript_id, kind), kind)
    if not parsed.get("sections") and not parsed.get("abstract"):
        raise RuntimeError("no text could be read from the file")
    from app import knowledge
    knowledge.ingest("review", manuscript_id, "", sections=parse.evidence_sections(parsed))
    store.write_parsed(manuscript_id, parsed)
    if parsed.get("title"):
        store.set_title(manuscript_id, parsed["title"][:300])


def _related_path(job_id: int, manuscript_id: int):
    return store.manuscripts_dir() / f"{manuscript_id}.job{job_id}.related.json"


def _related(job_id: int, manuscript_id: int) -> dict[str, Any]:
    path = _related_path(job_id, manuscript_id)
    if not path.is_file():
        return {"query": [], "works": [], "note": None}
    return json.loads(path.read_text(encoding="utf-8"))


def _step_related(job_id: int, manuscript_id: int) -> None:
    """Keyphrases (local model) → OpenAlex searches; only the keyphrases and title leave the machine."""
    parsed = _parsed(manuscript_id)
    found = related.find_related(parsed.get("title") or "", parsed.get("abstract") or "")
    _related_path(job_id, manuscript_id).write_text(json.dumps(found), encoding="utf-8")


def _step_similarity(job_id: int, manuscript_id: int) -> None:
    parsed = _parsed(manuscript_id)
    found = _related(job_id, manuscript_id)
    library = similarity.library_sources(manuscript_id)
    online = similarity.openalex_sources(found["works"])
    result = similarity.compute(similarity.manuscript_units(parsed), library + online, embed_texts)
    result.update(
        library_papers=len(library),
        openalex_abstracts=len(online),
        query=found["query"],
        note=found.get("note"),
    )
    store.save_section(job_id, "similarity", result)


def _step_venues(job_id: int, manuscript_id: int) -> None:
    found = _related(job_id, manuscript_id)
    result = venues.target_venues(found["works"])
    result["query"] = found["query"]
    store.save_section(job_id, "venues", result)


def _step_ai(job_id: int, manuscript_id: int) -> None:
    """AI-writing estimate from the observer model's next-word ranks (see ai_score)."""
    parsed = _parsed(manuscript_id)
    observer = review_observer_model()
    calibration = ai_score.load_calibration()
    result = ai_score.estimate(
        similarity.manuscript_units(parsed),
        lambda prompt: next_token_choices(prompt, model=observer, top_k=ai_score.TOP_K),
        weights=calibration["weights"] if calibration else None,
    )
    result.update(
        observer=observer,
        calibrated=calibration is not None,
        calibration_accuracy=calibration["accuracy"] if calibration else None,
        calibration_passages=(calibration["human"] + calibration["machine"]) if calibration else 0,
    )
    store.save_section(job_id, "ai", result)


def _step_assess(job_id: int, manuscript_id: int) -> None:
    parsed = _parsed(manuscript_id)
    report = store.report_for_job(job_id)
    targets = (report.venues or {}).get("targets", []) if report else []
    result = assess.assess(
        parsed.get("title") or "Untitled",
        parse.manuscript_text(parsed),
        similarity=report.similarity if report else None,
        venues=targets,
    )
    store.save_section(job_id, "assessment", result)


StepFn = Callable[[int, int], None]

STEPS: list[tuple[str, StepFn]] = [
    ("parse", _step_parse),
    ("related", _step_related),
    ("similarity", _step_similarity),
    ("venues", _step_venues),
    ("ai", _step_ai),
    ("assess", _step_assess),
]


def models_used() -> dict[str, str]:
    return {"reviewer": review_model(), "observer": review_observer_model()}


def first_step() -> str:
    return STEPS[0][0]


def process_next_job() -> bool:
    """Run one step of the oldest queued job. True when there was work."""
    queued = store.next_queued_job()
    if queued is None:
        return False
    job_id, manuscript_id, step = queued
    names = [name for name, _ in STEPS]
    if step not in names:
        store.set_job(job_id, status="failed", error=f"unknown step {step}")
        return True
    index = names.index(step)
    store.set_job(job_id, step=step, status="running")
    try:
        STEPS[index][1](job_id, manuscript_id)
    except Exception as exc:  # noqa: BLE001 — recorded for a retry
        log.exception("review step %s failed for manuscript %s", step, manuscript_id)
        store.set_job(job_id, step=step, status="failed", error=str(exc)[:500])
        return True
    if index + 1 < len(STEPS):
        store.set_job(job_id, step=STEPS[index + 1][0], status="queued")
    else:
        store.set_job(job_id, step="done", status="done")
    return True


worker = _Worker(
    "review-worker",
    process_next_job,
    on_start=store.reset_interrupted_jobs,
    on_idle=grobid.stop_if_started,
    idle_after=GROBID_IDLE_STOP_SECONDS,
)
