"""Manuscript → {title, abstract, sections}. The reference list is dropped: it is neither the
Manuscript's argument nor fair game for the similarity check.

PDFs go through GROBID (TEI sections) and fall back to pypdf text; Word files reuse the Files
pipeline's extractor. Plain text is split on heading-like lines.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app import grobid
from app.files.extract import _extract_docx
from app.tei import parse_tei

_REFERENCES = re.compile(r"^\s*(\d+\.?\s*)?(references|bibliography|works cited|literature cited)\s*$", re.I)
_ABSTRACT = re.compile(r"^\s*abstract\s*[:.\-—]?\s*", re.I)
_NUMBERED = re.compile(r"^\s*((\d+(\.\d+)*)|([IVX]+))[.)]?\s+[A-Z]")
_KNOWN_HEADS = re.compile(
    r"^\s*(introduction|background|related work|literature review|methods?|methodology|materials and methods|"
    r"results|findings|discussion|conclusions?|limitations|future work|theoretical framework|"
    r"conceptual framework|evaluation|experiments?)\s*$",
    re.I,
)


def _is_heading(line: str) -> bool:
    text = line.strip()
    if not text or len(text) > 90 or text.endswith((".", ",", ";", ":")) and not _NUMBERED.match(text):
        return False
    if _KNOWN_HEADS.match(text):
        return True
    words = text.split()
    return bool(_NUMBERED.match(text)) and len(words) <= 10


def split_plain_text(text: str) -> dict[str, Any]:
    """Heading-like lines start sections; everything from a References heading on is dropped."""
    lines = [line.rstrip() for line in text.splitlines()]
    title = next((line.strip() for line in lines if line.strip()), "")
    abstract = ""
    sections: list[dict[str, str]] = []
    head, buffer = "", []
    in_abstract = False

    def flush() -> None:
        body = " ".join(" ".join(buffer).split())
        if body:
            sections.append({"head": head, "text": body})

    for line in lines[1:] if title else lines:
        if _REFERENCES.match(line):
            break
        if _ABSTRACT.match(line) and not abstract and not sections:
            in_abstract = True
            rest = _ABSTRACT.sub("", line, count=1).strip()
            buffer = [rest] if rest else []
            continue
        if _is_heading(line):
            if in_abstract:
                abstract = " ".join(" ".join(buffer).split())
                in_abstract = False
            else:
                flush()
            head, buffer = line.strip(), []
            continue
        if line.strip():
            buffer.append(line.strip())
    if in_abstract:
        abstract = " ".join(" ".join(buffer).split())
    else:
        flush()
    return {"title": title, "abstract": abstract, "sections": sections}


def _from_tei(tei: str) -> dict[str, Any]:
    paper = parse_tei(tei)
    return {
        "title": paper.title,
        "abstract": paper.abstract,
        "sections": [{"head": s.head, "text": s.text} for s in paper.sections if s.text.strip()],
    }


def parse_manuscript(path: Path, kind: str, *, use_grobid: bool = True) -> dict[str, Any]:
    if kind == "docx":
        return split_plain_text(_extract_docx(path))
    data = path.read_bytes()
    if use_grobid:
        try:
            parsed = _from_tei(grobid.process_fulltext(data))
            if parsed["sections"]:
                parsed["parser"] = "grobid"
                return parsed
        except (grobid.GrobidUnavailable, ET.ParseError):
            pass
    text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
    parsed = split_plain_text(text)
    parsed["parser"] = "text"
    return parsed


def manuscript_text(parsed: dict[str, Any]) -> str:
    """Abstract plus body as '## heading' blocks, the form the reviewer reads."""
    blocks = []
    if parsed.get("abstract"):
        blocks.append(f"## Abstract\n{parsed['abstract']}")
    for section in parsed.get("sections", []):
        blocks.append(f"## {section['head']}\n{section['text']}" if section["head"] else section["text"])
    return "\n\n".join(blocks)

def evidence_sections(parsed: dict[str, Any]) -> list[tuple[str, str]]:
    return [("Abstract", parsed.get("abstract") or "")] + [
        (section.get("head") or "", section["text"]) for section in parsed.get("sections", [])
    ]
