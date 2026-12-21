"""Regressions observed while validating existing research PDFs and upgrade snapshots."""

from contextlib import closing
import json
import pytest

from app import db, grammar, learn, llm, tei
from app.routers import progress


def test_upgrade_failure_rolls_back_ddl_and_can_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "isolated.db"))
    db.init_db()
    db.migrate_down(19)

    def fail(conn):
        conn.execute("CREATE TABLE interrupted_upgrade(id INTEGER)")
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(progress, "migrate", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            db.migrate()
    with closing(db.get_connection()) as conn:
        assert (
            conn.execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
            == 19
        )
        assert not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN ('interrupted_upgrade','documents','passages')"
        ).fetchall()
        db.migrate(conn)
        db.migrate(conn)
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_tei_adjacent_sentences_and_inline_punctuation():
    xml = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><abstract><p>
    <s>See <ref>Fig. 1</ref>.</s><s>Another result follows.</s></p></abstract></teiHeader>
    <text><body><div><head>Results</head><p><s>First.</s><s>Second.</s></p></div></body></text></TEI>"""
    assert tei.evidence_sections(xml)[0] == (
        "Abstract",
        "See Fig. 1. Another result follows.",
    )
    assert tei.parse_tei(xml).abstract == "See Fig. 1. Another result follows."


@pytest.mark.parametrize(
    "topic,field,quote",
    [
        ("reproduction", "Data access", "The glasses are too expensive."),
        (
            "reproduction",
            "Randomness and splits",
            "Achieving depth tracking is difficult.",
        ),
        ("datasets", "Access and licensing", "The corpus contains 9976 documents."),
        ("methods", "Sampling", "The smartphone was selected for speed."),
        ("formulas", "Definition", "PðCkÞ¼ TPðCkÞ"),
    ],
)
def test_literal_but_misclassified_quote_is_not_evidence(
    monkeypatch, topic, field, quote
):
    entry = dict(
        ordinal=1,
        field=field,
        quote=quote,
        explanation="Observed in the paper.",
        status="reported",
        next_step="Check.",
    )
    monkeypatch.setattr(llm, "chat", lambda *a, **kw: json.dumps({"entries": [entry]}))
    assert learn.analyze(topic, [dict(ordinal=1, body=quote)]) == {
        "entries": [],
        "rejected": 1,
    }


def test_grammar_schema_pins_evidence_to_original(monkeypatch):
    def chat(*args, **kwargs):
        assert kwargs["schema"]["properties"]["evidence"]["enum"] == [
            "An exact source sentence."
        ]
        raise llm.LlmError("checked")

    monkeypatch.setattr(llm, "chat", chat)
    with pytest.raises(llm.LlmError, match="checked"):
        grammar.generate(
            grammar.Lesson, "Read", {"sentence": "An exact source sentence."}
        )


def test_comparison_schema_keeps_citation_scopes_separate():
    from app.routers.knowledge import answer_schema

    fields = answer_schema(
        [{"module": "review", "citation": 1}, {"module": "research", "citation": 2}],
        True,
    )["properties"]
    assert fields["manuscript_citation"]["enum"] == [0, 1]
    assert fields["paper_citation"]["enum"] == [0, 2]
