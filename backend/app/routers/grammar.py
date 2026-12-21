"""Grammar inherits shared paper scope. Never accept a client-supplied passage or answer key."""

from contextlib import closing
import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from app import grammar, knowledge, llm
from app.db import get_connection
from app.routers.knowledge import Source, authorized

router = APIRouter(prefix="/grammar", tags=["grammar"])


class Selection(Source):
    anchor: str = Field(min_length=64, max_length=64)


class Attempt(Selection):
    lesson_id: int = Field(gt=0)
    kind: Literal["comprehension", "writing"]
    response: str = Field(min_length=1, max_length=2500)


def selected(source, digest):
    sentence = next(
        (s for s in grammar.sentences(digest) if s["anchor"] == source.anchor), None
    )
    if not sentence:
        raise HTTPException(409, "The text changed. Reload the paper.")
    return sentence


def scope(source, digest):
    return (
        digest,
        source.id if source.module == "research" else None,
        source.id if source.module == "review" else None,
        source.anchor,
    )


@router.post("/map")
def sentence_map(source: Source):
    digest = authorized(source)
    if not knowledge.ensure_index(source.module, source.id, digest):
        raise HTTPException(
            409, "No readable text yet. Check document processing and retry."
        )
    items = list(grammar.sentences(digest))
    if authorized(source) != digest:
        raise HTTPException(409, "Reload this paper.")
    return items


def guarded(action):
    try:
        return action()
    except (llm.LlmError, ValueError):
        raise HTTPException(
            503,
            "The local model could not produce a valid exercise or feedback. Check Ollama and retry.",
        ) from None


@router.post("/lesson")
def lesson(source: Selection):
    digest = authorized(source)
    sentence = selected(source, digest)
    with closing(get_connection()) as conn:
        row = conn.execute(
            """SELECT id,lesson FROM grammar_lessons WHERE digest=? AND study_id IS ?
            AND manuscript_id IS ? AND anchor=? ORDER BY id DESC LIMIT 1""",
            scope(source, digest),
        ).fetchone()
    data = (
        grammar.check_lesson(sentence["text"], json.loads(row["lesson"]))
        if row
        else guarded(lambda: grammar.teach(digest, sentence))
    )
    if authorized(source) != digest:
        raise HTTPException(409, "Reload this paper.")
    selected(source, digest)
    with closing(get_connection()) as conn, conn:
        key = (
            row["id"]
            if row
            else conn.execute(
                """INSERT INTO grammar_lessons
            (digest,study_id,manuscript_id,anchor,lesson) VALUES (?,?,?,?,?)""",
                (*scope(source, digest), json.dumps(data)),
            ).lastrowid
        )
        history = [
            json.loads(r[0])
            for r in conn.execute(
                "SELECT feedback FROM grammar_attempts WHERE lesson_id=? ORDER BY id DESC LIMIT 10",
                (key,),
            )
        ]
    return dict(
        id=key,
        history=history,
        **{
            k: v
            for k, v in data.items()
            if k not in {"correct", "explanation", "evidence"}
        },
    )


@router.post("/attempt")
def attempt(source: Attempt):
    digest = authorized(source)
    sentence = selected(source, digest)
    with closing(get_connection()) as conn:
        row = conn.execute(
            """SELECT lesson FROM grammar_lessons WHERE digest=? AND study_id IS ?
            AND manuscript_id IS ? AND anchor=? AND id=?""",
            (*scope(source, digest), source.lesson_id),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Exercise unavailable")
    lesson = json.loads(row[0])
    response = source.response.strip()
    if source.kind == "comprehension":
        if response not in {"0", "1", "2"}:
            raise HTTPException(422, "Choose one option.")
        feedback = dict(
            correct=int(response) == lesson["correct"],
            answer=lesson["options"][lesson["correct"]],
            evidence=lesson["evidence"],
            explanation=lesson["explanation"],
            response=lesson["options"][int(response)],
        )
    else:
        if not response or response == sentence["text"]:
            raise HTTPException(422, "Write a revision in your own words.")
        feedback = guarded(
            lambda: grammar.generate(
                grammar.Feedback,
                """Give evaluative comments, not copies of the inputs. In meaning, state whether the rewrite
                preserves the claim and why. In grammar, assess a specific construction or identify an error.
                In clarity, explain what is clearer or less clear. Give one specific next step. Accept equivalent
                wording. Changed quantities, attribution, hedging or causal strength require Revise.""",
                dict(
                    original=sentence["text"],
                    task=lesson["writing_task"],
                    rewrite=response,
                ),
            )
        )
        for field in ("grammar", "meaning", "clarity", "next_step"):
            if feedback[field].strip().casefold() in {
                sentence["text"].casefold(),
                response.casefold(),
            }:
                feedback[field] = (
                    "No independent feedback was provided for this criterion."
                )
                feedback["verdict"] = (
                    "Revise" if feedback["verdict"] == "Revise" else "Unassessed"
                )
        if grammar.quantities(response) != grammar.quantities(sentence["text"]):
            feedback.update(
                verdict="Revise",
                meaning="The numerical details differ from the original.",
                next_step="Keep the original figures, signs and percentages, then try again.",
            )
        feedback["response"] = response
    if authorized(source) != digest:
        raise HTTPException(409, "Reload this paper.")
    selected(source, digest)
    feedback["kind"] = source.kind
    with closing(get_connection()) as conn, conn:
        conn.execute(
            "INSERT INTO grammar_attempts(lesson_id,kind,response,feedback) VALUES(?,?,?,?)",
            (source.lesson_id, source.kind, response, json.dumps(feedback)),
        )
    return feedback
