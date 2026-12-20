"""Offline retrieval benchmark. Run from backend with python -m scripts.benchmark_shared."""

from collections import defaultdict
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import knowledge, research_store
from app.config import embed_model
from app.db import init_db

SECTIONS = [
    (
        "Participants",
        "The cohort included 240 secondary school pupils recruited from rural districts.",
    ),
    ("Acquisition", "Images were collected with a Zephyr-X17 scanner at 600 dpi."),
    ("Preprocessing", "Missing values were replaced with the median of each column."),
    ("Training", "We optimized the network with AdamW and a learning rate of 0.0003."),
    (
        "Validation",
        "Five disjoint folds ensured no individual appeared in both training and evaluation partitions.",
    ),
    ("Results", "Macro F1 increased from 0.71 to 0.84 after augmentation."),
    (
        "Limitations",
        "All observations came from one hospital, restricting generalizability.",
    ),
    ("Ethics", "Guardians provided written consent before enrollment."),
    (
        "Availability",
        "Anonymized records are deposited in the Riverstone repository under accession RS902.",
    ),
    ("Efficiency", "Inference required 18 milliseconds per image on a laptop CPU."),
    (
        "Ablation",
        "Removing the attention layer reduced accuracy by seven percentage points.",
    ),
    ("Reliability", "Two independent raters achieved a Cohen kappa of 0.86."),
]
# One labeled section per answerable query. None means no supporting passage.
CASES = [
    ("exact", "Zephyr-X17 scanner", "Acquisition"),
    ("exact", "AdamW learning rate", "Training"),
    ("exact", "RS902", "Availability"),
    ("exact", "Cohen kappa", "Reliability"),
    ("exact", "macro F1", "Results"),
    ("exact", "inference milliseconds", "Efficiency"),
    ("paraphrase", "How many children took part?", "Participants"),
    ("paraphrase", "How did they impute absent entries?", "Preprocessing"),
    ("paraphrase", "How did they prevent patient leakage across splits?", "Validation"),
    (
        "paraphrase",
        "Why might the findings fail to transfer to other clinics?",
        "Limitations",
    ),
    ("paraphrase", "Who signed permission for minors to participate?", "Ethics"),
    ("paraphrase", "What happened when attention was disabled?", "Ablation"),
    ("paraphrase", "Where can I download the deidentified dataset?", "Availability"),
    ("paraphrase", "How fast are predictions on portable computers?", "Efficiency"),
    ("unrelated", "How do tides affect coral reefs?", None),
    ("unrelated", "Which lunar rocks contain titanium?", None),
    ("unrelated", "Who composed the symphony?", None),
    ("unrelated", "What is the boiling point of ethanol?", None),
]


def evaluate(digest, mode):
    ranks = defaultdict(list)
    negatives = []
    misses = []
    for group, question, expected in CASES:
        hits = knowledge.search(digest, question, mode=mode)
        if any(hit["fallback"] for hit in hits):
            raise RuntimeError("Cannot benchmark hybrid retrieval in fallback mode")
        if expected is None:
            negatives.append(not hits)
            continue
        rank = next((i for i, h in enumerate(hits, 1) if h["section"] == expected), 0)
        ranks[group].append(rank)
        if rank != 1:
            misses.append([question, expected, rank])
    all_ranks = ranks["exact"] + ranks["paraphrase"]

    def fraction(values):
        return round(sum(values) / len(values), 4)

    return {
        "recall@1": fraction([r == 1 for r in all_ranks]),
        "recall@5": fraction([r > 0 for r in all_ranks]),
        "MRR@5": fraction([1 / r if r else 0 for r in all_ranks]),
        "exact@1": fraction([r == 1 for r in ranks["exact"]]),
        "paraphrase@1": fraction([r == 1 for r in ranks["paraphrase"]]),
        "unrelated_abstention": fraction(negatives),
        "outside_top_1": misses,
    }


def main():
    with (
        TemporaryDirectory() as tmp,
        patch.dict(os.environ, DB_PATH=str(Path(tmp) / "bench.db")),
    ):
        init_db()
        key = research_store.create_paper_upload(
            "fixture.pdf", b"%PDF benchmark", "parse"
        )
        knowledge.ingest("research", key, "", sections=SECTIONS)
        digest = knowledge.resolve("research", key)
        print(
            json.dumps(
                {
                    "model": embed_model(),
                    "questions": len(CASES),
                    **{
                        mode: evaluate(digest, mode)
                        for mode in ("keyword", "semantic", "hybrid")
                    },
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
