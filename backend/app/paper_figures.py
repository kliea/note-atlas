"""Pull a Paper's figures out of its PDF.

A caption is a line that starts like "FIGURE 1. Architecture of the proposed
system." or "Figure 1: FNR control." The graphic is the image or drawing above
that line. Header logos are too small, and too far from a caption, to be picked.
Every captioned figure is kept, in figure-number order. One of them is also
chosen for the framework (architecture or framework diagram first, then a flow).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pymupdf

_CAPTION = re.compile(
    r"^(?:FIGURE|FIG\.?)\s+(\d+)\s*[.:]?\s*(.*)$",
    re.IGNORECASE,
)
_FRAMEWORK = re.compile(
    r"architectur|conceptual|theoret|framework|flow diagram|proposed system",
    re.IGNORECASE,
)
# An embedded image sits just under its caption. A drawn chart can sit further up,
# with axis labels between the drawing and the caption line.
_MAX_GAP = 36.0
_LOOKBACK = 280.0


@dataclass(frozen=True)
class PaperFigure:
    number: int
    caption: str
    png: bytes


def extract_figures(pdf_bytes: bytes) -> tuple[PaperFigure | None, list[PaperFigure]]:
    """(framework figure, every captioned figure). The list is empty when the PDF has none."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        found = [item for page in doc for item in _page_figures(page)]
    by_number: dict[int, PaperFigure] = {}
    for figure in found:
        by_number.setdefault(figure.number, figure)
    figures = [by_number[number] for number in sorted(by_number)]
    return _choose(figures, _FRAMEWORK, _framework_rank), figures


def _page_figures(page: pymupdf.Page) -> list[PaperFigure]:
    blocks = page.get_text("dict")["blocks"]
    lines = _lines(blocks)
    images = [
        pymupdf.Rect(block["bbox"])
        for block in blocks
        if block.get("type") == 1 and _big(pymupdf.Rect(block["bbox"]))
    ]
    figures: list[PaperFigure] = []
    for box, text in lines:
        match = _CAPTION.match(text)
        if match is None:
            continue
        graphic = _graphic_above(images, box) or _cluster_above(page, box, images)
        if graphic is None or graphic.height < 40 or graphic.width < 40:
            continue
        number = int(match.group(1))
        rest = match.group(2).strip(" .:")
        caption = f"FIGURE {number}. {rest}" if rest else f"FIGURE {number}."
        clip = pymupdf.Rect(graphic.x0 - 2, graphic.y0 - 2, graphic.x1 + 2, min(graphic.y1, box.y0) + 2)
        clip = clip & page.rect
        if clip.is_empty or clip.height < 40:
            continue
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=clip, alpha=False)
        figures.append(PaperFigure(number=number, caption=caption, png=pixmap.tobytes("png")))
    return figures


def _lines(blocks: list[dict]) -> list[tuple[pymupdf.Rect, str]]:
    lines: list[tuple[pymupdf.Rect, str]] = []
    for block in blocks:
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
    return lines


def _graphic_above(images: list[pymupdf.Rect], caption: pymupdf.Rect) -> pymupdf.Rect | None:
    candidates: list[tuple[float, pymupdf.Rect]] = []
    for image in images:
        gap = caption.y0 - image.y1
        overlap = min(image.x1, caption.x1) - max(image.x0, caption.x0)
        if -2 <= gap <= _MAX_GAP and overlap > 12 and image.height > 40 and image.width > 40:
            candidates.append((gap, image))
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])[1]


def _big(rect: pymupdf.Rect) -> bool:
    return rect.width > 40 and rect.height > 30


def _cluster_above(
    page: pymupdf.Page,
    caption: pymupdf.Rect,
    images: list[pymupdf.Rect],
) -> pymupdf.Rect | None:
    """The drawing or image above this caption, down to the caption line.

    Axis labels between the graphic and the caption stay in the clip. The top
    of the clip is the graphic itself, so a paragraph above it stays out.
    """
    graphics: list[pymupdf.Rect] = list(images)
    for drawing in page.get_drawings():
        rect = pymupdf.Rect(drawing["rect"])
        if _big(rect) and rect.height < page.rect.height * 0.85:
            graphics.append(rect)
    near = [
        rect
        for rect in graphics
        if -2 <= caption.y0 - rect.y1 <= _LOOKBACK
        and min(rect.x1, caption.x1) - max(rect.x0, caption.x0) > 12
    ]
    if not near:
        return None
    closest = min(near, key=lambda rect: caption.y0 - rect.y1)
    band = [rect for rect in near if rect.y1 >= closest.y0 - 8]
    return pymupdf.Rect(
        min(rect.x0 for rect in band),
        min(rect.y0 for rect in band),
        max(rect.x1 for rect in band),
        caption.y0,
    )


def _choose(figures: list[PaperFigure], pattern: re.Pattern[str], rank) -> PaperFigure | None:
    matches = [figure for figure in figures if pattern.search(figure.caption)]
    if not matches:
        return None
    return min(matches, key=lambda figure: (rank(figure.caption), figure.number))


def _framework_rank(caption: str) -> int:
    text = caption.lower()
    if any(word in text for word in ("architectur", "framework", "conceptual", "theoret")):
        return 0
    if "proposed system" in text:
        return 1
    return 2
