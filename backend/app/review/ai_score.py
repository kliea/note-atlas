"""AI-writing estimate: how predictable the Manuscript's wording is to a small local model.

A zero-shot statistical method in the spirit of GLTR (Gehrmann, Strobelt & Rush, 2019): for each
word, ask the observer model for its top candidates for the next token and note where the
actual word ranks. Machine-written text keeps choosing the model's top-ranked words and varies
its sentence length less ("burstiness"). The two signals are mapped to a percentage by a
logistic curve calibrated on local samples (see `calibrate`).

This is NOT a trained detector like Turnitin's, and it is weakest on non-native English and on
heavily edited text, where human writing can also be very predictable.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path
from collections.abc import Callable
from typing import Any

from app.db import resolve_db_path
from app.llm import TokenChoice

TOP_K = 20
WINDOW_WORDS = 120
MAX_WINDOWS = 24
CONTEXT = "The following is an excerpt from a research paper.\n\n"

# Words and single punctuation marks, each with its leading space, the way tokenizers split them.
_UNIT = re.compile(r" ?[A-Za-z0-9]+| ?[^\sA-Za-z0-9]")
# Parsed PDFs often drop the space after a full stop ("classifier.Different"), so none is required.
_SENTENCE = re.compile(r"(?<=[.!?])\s*(?=[A-Z])")

NextFn = Callable[[str], list[TokenChoice]]

# Logistic weights over (share of top-1 words, share outside the top 20, sentence-length CV).
# Defaults are rough; `calibrate` fits them on human vs machine passages from this machine.
DEFAULT_WEIGHTS = {"bias": -1.0, "top1": 6.0, "rest": -6.0, "cv": -2.0}


def word_rank(unit: str, choices: list[TokenChoice]) -> int | None:
    """Rank of the candidate that spells this unit: the whole unit, or for a long word a real
    word-piece of at least four characters. None when no candidate in the top K fits."""
    for rank, choice in enumerate(choices):
        token = choice.token
        if not token:
            continue
        if token == unit:
            return rank
        core = unit.strip()
        if len(core) >= 6 and len(token.strip()) >= 4 and unit.startswith(token):
            return rank
    return None


def scan(text: str, next_choices: NextFn) -> list[int | None]:
    """Rank of every word in `text`, each predicted from the text before it."""
    text = " ".join(text.split())
    ranks: list[int | None] = []
    pos = 0
    for match in _UNIT.finditer(text):
        unit = match.group(0)
        ranks.append(word_rank(unit, next_choices(CONTEXT + text[:pos])))
        pos = match.end()
    return ranks


def features(ranks: list[int | None], text: str) -> dict[str, float]:
    n = max(len(ranks), 1)
    lengths = [len(s.split()) for s in _SENTENCE.split(" ".join(text.split())) if s.strip()]
    cv = statistics.pstdev(lengths) / statistics.mean(lengths) if len(lengths) > 1 else 0.5
    return {
        "top1": sum(r == 0 for r in ranks) / n,
        "top5": sum(r is not None and 0 < r < 5 for r in ranks) / n,
        "top20": sum(r is not None and 5 <= r < TOP_K for r in ranks) / n,
        "rest": sum(r is None for r in ranks) / n,
        "cv": cv,
    }


def probability(feats: dict[str, float], weights: dict[str, float] = DEFAULT_WEIGHTS) -> float:
    z = weights["bias"] + weights["top1"] * feats["top1"] + weights["rest"] * feats["rest"] + weights["cv"] * feats["cv"]
    return 1 / (1 + math.exp(-z))


def windows(units: list[tuple[int, str]]) -> list[tuple[int, int, int, str]]:
    """(section, start word, end word, text) passages of about WINDOW_WORDS, evenly sampled."""
    passages = []
    for section, text in units:
        words = text.split()
        for start in range(0, len(words), WINDOW_WORDS):
            chunk = words[start : start + WINDOW_WORDS]
            if len(chunk) >= 40:
                passages.append((section, start, start + len(chunk), " ".join(chunk)))
    if len(passages) <= MAX_WINDOWS:
        return passages
    step = len(passages) / MAX_WINDOWS
    return [passages[int(i * step)] for i in range(MAX_WINDOWS)]


def estimate(
    units: list[tuple[int, str]],
    next_choices: NextFn,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    weights = weights or DEFAULT_WEIGHTS
    sampled = windows(units)
    passages = []
    totals = {"top1": 0.0, "top5": 0.0, "top20": 0.0, "rest": 0.0}
    words = 0
    for section, start, end, text in sampled:
        ranks = scan(text, next_choices)
        feats = features(ranks, text)
        passages.append({"section": section, "start": start, "end": end, "percent": round(100 * probability(feats, weights))})
        for key in totals:
            totals[key] += feats[key] * len(ranks)
        words += len(ranks)
    # The overall figure weighs each passage by its length, as the share of AI-like text.
    overall = (
        sum(p["percent"] * (p["end"] - p["start"]) for p in passages) / sum(p["end"] - p["start"] for p in passages)
        if passages
        else 0
    )
    share = {k: (v / words if words else 0.0) for k, v in totals.items()}
    return {
        "percent": round(overall),
        "passages": passages,
        "sampled_windows": len(passages),
        "buckets": {"top1": share["top1"], "top5": share["top5"], "top20": share["top20"], "rest": share["rest"]},
        "note": None if passages else "The Manuscript is too short to estimate.",
    }


def fit(rows: list[tuple[dict[str, float], float]], steps: int = 4000) -> dict[str, float]:
    """Logistic weights for labelled feature rows (plain gradient descent; a few dozen points)."""
    w = dict(DEFAULT_WEIGHTS)
    rate = 0.5
    for _ in range(steps):
        grad = {k: 0.0 for k in w}
        for feats, label in rows:
            err = probability(feats, w) - label
            grad["bias"] += err
            for key in ("top1", "rest", "cv"):
                grad[key] += err * feats[key]
        for key in w:
            w[key] -= rate * grad[key] / len(rows)
    return w


def leave_one_out_accuracy(rows: list[tuple[dict[str, float], float]]) -> float:
    """Share of passages classified right (at 50%) by weights fitted without them."""
    right = 0
    for i, (feats, label) in enumerate(rows):
        weights = fit(rows[:i] + rows[i + 1 :], steps=1500)
        right += (probability(feats, weights) >= 0.5) == (label == 1.0)
    return right / len(rows) if rows else 0.0


def calibration_path() -> Path:
    return resolve_db_path().parent / "review_calibration.json"


def load_calibration() -> dict[str, Any] | None:
    path = calibration_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def calibrate(human: list[str], machine: list[str], next_choices: NextFn) -> dict[str, Any]:
    rows = [(features(scan(t, next_choices), t), 0.0) for t in human]
    rows += [(features(scan(t, next_choices), t), 1.0) for t in machine]
    result = {
        "weights": fit(rows),
        "accuracy": round(leave_one_out_accuracy(rows), 3),
        "human": len(human),
        "machine": len(machine),
    }
    calibration_path().write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
