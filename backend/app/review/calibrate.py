"""Calibrate the AI-writing estimate on this machine: `python -m app.review.calibrate`.

Human passages come from the user's own library Papers from 2022 or earlier (written before
ChatGPT's release). Machine passages are written by the local models on the same topics, from the title
only, so they share no wording with the human ones. The fitted weights and a leave-one-out
accuracy go to data/review_calibration.json; the Review report shows that accuracy.
"""

from __future__ import annotations

import sys

from app.config import review_model, review_observer_model
from app.db import get_connection
from app.llm import chat, next_token_choices
from app.research_store import pdf_path
from app.review.ai_score import WINDOW_WORDS, calibrate
from app.tei import body_text, parse_tei

WRITERS = ("qwen3.5:9b-q4_K_M",)
SAMPLES = 12


def human_passages(limit: int = SAMPLES) -> list[tuple[str, str]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, title FROM studies WHERE state = 'paper' AND year IS NOT NULL AND year <= 2022 ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    found = []
    for row in rows:
        tei = pdf_path(int(row["id"])).with_suffix(".tei.xml")
        if not tei.is_file():
            continue
        words = body_text(parse_tei(tei.read_text(encoding="utf-8"))).split()
        # Skip headings at the very start; take two passages per Paper where there is room.
        for start in (60, 60 + 4 * WINDOW_WORDS, 60 + 8 * WINDOW_WORDS):
            if len(words) >= start + WINDOW_WORDS:
                found.append((str(row["title"]), " ".join(w for w in words[start : start + WINDOW_WORDS] if w != "##")))
        if len(found) >= limit:
            break
    return found[:limit]


def machine_passage(title: str, writer: str) -> str:
    prompt = (
        f"Write one paragraph of about {WINDOW_WORDS} words from the body of an academic research paper "
        f"titled \"{title}\". Output only the paragraph."
    )
    return chat([{"role": "user", "content": prompt}], model=writer, temperature=0.7, timeout=600.0).strip()


def main() -> int:
    human = human_passages()
    if len(human) < 6:
        print("Need at least 6 passages from library Papers of 2022 or earlier with parsed text.", file=sys.stderr)
        return 1
    writers = (review_model(), *WRITERS)
    machine = [machine_passage(title, writers[i % len(writers)]) for i, (title, _) in enumerate(human)]
    observer = review_observer_model()
    result = calibrate([t for _, t in human], machine, lambda p: next_token_choices(p, model=observer))
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
