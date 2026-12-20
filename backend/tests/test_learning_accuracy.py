"""Small contrast pairs derived from local paper validation, without private PDFs."""

import json

import pytest

from app import grammar, learn


@pytest.mark.parametrize(
    "source,revision",
    [
        ("The result may improve.", "The result improves."),
        ("We did not observe a change.", "We observed a change."),
        ("We found 12 cases.", "We found 13 cases."),
    ],
)
def test_revisions_preserve_qualifications(source, revision):
    original = {"revision": revision, "improvement": "Shorter."}
    checked = grammar.check_lesson(source, original)
    assert checked["revision"] == source
    assert original["revision"] == revision


def test_main_voice_is_independent_of_relative_clause():
    source = "In this study, we compare methods that are used in clinics."
    lesson = {"revision": source, "tense_voice": "Passive."}
    checked = grammar.check_lesson(source, lesson)
    assert "active voice" in checked["tense_voice"]
    assert "compare" in checked["tense_voice"]
    assert "that are used" in checked["structure"]
    assert "relative clause" in checked["structure"]
    passive = "The methods were compared by two teams."
    lesson["revision"] = passive
    assert grammar.check_lesson(passive, lesson) == lesson


@pytest.mark.parametrize(
    "field,bad,good",
    [
        (
            "Source",
            "We propose a portable viewer.",
            "The Atlas corpus was collected locally.",
        ),
        (
            "Size and population",
            "We compared two types of glasses.",
            "The corpus comprises 120 labeled documents.",
        ),
        (
            "Variables and labels",
            "The viewer improves accessibility.",
            "We assigned binary labels.",
        ),
        ("Splits", "The hardware was compared.", "We held out a test set."),
        (
            "Access and licensing",
            "The viewer is publicly available.",
            "The dataset is publicly available.",
        ),
        (
            "Data access",
            "The corpus was used. See https://example.org",
            "The authors shared the data.",
        ),
    ],
)
def test_generated_and_cached_field_evidence(monkeypatch, field, bad, good):
    topic = "reproduction" if field == "Data access" else "datasets"
    entries = [
        dict(
            field=field,
            ordinal=7,
            quote=q,
            explanation="Paper detail.",
            status="reported",
            next_step="Verify.",
        )
        for q in (bad, good)
    ]

    def chat(messages, schema, **kwargs):
        assert schema["$defs"]["Entry"]["properties"]["ordinal"]["enum"] == [7]
        return json.dumps({"entries": entries})

    monkeypatch.setattr(learn.llm, "chat", chat)
    expected = {"entries": entries[1:], "rejected": 1}
    assert learn.analyze(topic, [{"ordinal": 7, "body": bad + " " + good}]) == expected
    assert learn.filter_cached(topic, {"entries": entries}) == expected


def test_explicit_barrier_required():
    assert not learn.supported(
        "reproduction", "Data access", "Data are available.", "blocked"
    )
    assert learn.supported(
        "reproduction", "Data access", "Data access is restricted.", "blocked"
    )


@pytest.mark.parametrize("field", ["Preparation", "Preprocessing"])
def test_augmented_reality_is_not_data_augmentation(field):
    assert not learn.supported(
        "datasets", field, "We built an augmented reality viewer."
    )
    assert learn.supported("datasets", field, "We augmented the training images.")


def test_missing_benchmark_reference_is_recovered_verbatim(monkeypatch):
    monkeypatch.setattr(learn.llm, "chat", lambda *a, **k: '{"entries":[]}')
    sentence = "We evaluated A and B datasets as benchmark collections."
    passages = [{"ordinal": 5, "body": "Intro. " + sentence + " Results."}]
    guide = learn.analyze("datasets", passages)
    (item,) = guide["entries"]
    assert item["quote"] == sentence and item["ordinal"] == 5
    assert item["status"] == "partial" and guide["rejected"] == 0
    assert not learn.dataset_excerpt([{"ordinal": 1, "body": "A benchmark device."}])
