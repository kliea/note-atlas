"""Pull every table out of a Paper's PDF.

A caption is a line that starts like "Table 1. Control experiment results."
A ruled table is taken from the page's table finder. A table set in plain
text, with no rules, is the block of rows under that caption, stopping at the
next sentence. Mentions such as "see Table 1" are not captions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pymupdf

_CAPTION = re.compile(r"^(?:TABLE|TAB\.)\s+(\d+)\s*[.:]?\s*(.*)$", re.IGNORECASE)
_SENTENCE = re.compile(r"[A-Za-z]{3,}")
# Rows sit under the caption. Farther than this is the next section.
_LOOKDOWN = 320.0


@dataclass(frozen=True)
class PaperTable:
    number: int
    caption: str
    png: bytes


def extract_tables(pdf_bytes: bytes) -> list[PaperTable]:
    """Every table, in table-number order. Empty when the PDF has none."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        found = [item for page in doc for item in _page_tables(page)]
    by_number: dict[int, PaperTable] = {}
    for table in found:
        by_number.setdefault(table.number, table)
    return [by_number[number] for number in sorted(by_number)]


def _page_tables(page: pymupdf.Page) -> list[PaperTable]:
    lines = _lines(page)
    captions = [(box, _CAPTION.match(text)) for box, text in lines]
    captions = [(box, match) for box, match in captions if match is not None]
    finder = _finder_tables(page)
    used: set[int] = set()
    tables: list[PaperTable] = []
    for box, match in captions:
        number = int(match.group(1))
        rest = match.group(2).strip(" .:")
        caption = f"TABLE {number}. {rest}" if rest else f"TABLE {number}."
        body = _rows_below(box, lines)
        graphic = body
        for index, rect in enumerate(finder):
            if index in used:
                continue
            if _near(rect, box) or (body is not None and _overlaps(rect, body)):
                graphic = rect | body if body is not None else rect
                used.add(index)
                break
        if graphic is None:
            continue
        rendered = _render(page, box, graphic)
        if rendered is not None:
            tables.append(PaperTable(number=number, caption=caption, png=rendered))
    next_number = max((table.number for table in tables), default=0) + 1
    for index, rect in enumerate(finder):
        if index in used or rect.height < 24 or rect.width < 80:
            continue
        rendered = _render(page, None, rect)
        if rendered is None:
            continue
        tables.append(PaperTable(number=next_number, caption=f"TABLE {next_number}.", png=rendered))
        next_number += 1
    return tables


def _finder_tables(page: pymupdf.Page) -> list[pymupdf.Rect]:
    try:
        found = page.find_tables()
    except Exception:
        return []
    rects: list[pymupdf.Rect] = []
    for table in found.tables:
        rect = pymupdf.Rect(table.bbox)
        rows = table.extract() or []
        if rect.height < 24 or rect.width < 80 or len(rows) < 2:
            continue
        if rect.height > page.rect.height * 0.85:
            continue
        rects.append(rect)
    return rects


def _lines(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, str]]:
    lines: list[tuple[pymupdf.Rect, str]] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = re.sub(
                r"\s+",
                " ",
                " ".join(span.get("text", "") for span in line.get("spans", [])),
            ).strip()
            if text:
                lines.append((pymupdf.Rect(line["bbox"]), text))
    lines.sort(key=lambda item: (item[0].y0, item[0].x0))
    return lines


def _rows_below(caption: pymupdf.Rect, lines: list[tuple[pymupdf.Rect, str]]) -> pymupdf.Rect | None:
    rows: list[pymupdf.Rect] = []
    for box, text in lines:
        if box.y0 < caption.y1 - 1:
            continue
        if box.y0 - caption.y1 > _LOOKDOWN:
            break
        if rows and _ends_table(text):
            break
        if _ends_table(text):
            continue
        rows.append(box)
    if len(rows) < 2:
        return None
    return pymupdf.Rect(
        min(box.x0 for box in rows),
        min(box.y0 for box in rows),
        max(box.x1 for box in rows),
        max(box.y1 for box in rows),
    )


def _ends_table(text: str) -> bool:
    if _CAPTION.match(text) or re.match(r"^(?:FIGURE|FIG\.?)\s+\d+", text, re.IGNORECASE):
        return True
    if text.lower().startswith("http"):
        return True
    return len(_SENTENCE.findall(text)) >= 8 and "." in text


def _near(table: pymupdf.Rect, caption: pymupdf.Rect) -> bool:
    gap = table.y0 - caption.y1
    above = caption.y0 - table.y1
    overlap = min(table.x1, caption.x1) - max(table.x0, caption.x0)
    return overlap > 12 and (-4 <= gap <= 48 or -4 <= above <= 36)


def _overlaps(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    inter = a & b
    if inter.is_empty:
        return False
    smaller = min(a.get_area(), b.get_area())
    return smaller > 0 and inter.get_area() >= 0.3 * smaller


def _render(page: pymupdf.Page, caption: pymupdf.Rect | None, graphic: pymupdf.Rect) -> bytes | None:
    top = graphic.y0 if caption is None else min(graphic.y0, caption.y0)
    bottom = graphic.y1 if caption is None else max(graphic.y1, caption.y1)
    left = graphic.x0 if caption is None else min(graphic.x0, caption.x0)
    right = graphic.x1 if caption is None else max(graphic.x1, caption.x1)
    clip = pymupdf.Rect(left - 2, top - 2, right + 2, bottom + 2) & page.rect
    if clip.is_empty or clip.height < 24 or clip.width < 40:
        return None
    return page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=clip, alpha=False).tobytes("png")
