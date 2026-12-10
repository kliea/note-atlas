"""Captioned tables are kept, including ones set as plain text with no rules."""

from __future__ import annotations

import pymupdf

from app.paper_tables import extract_tables


def test_rows_under_a_table_caption_are_kept() -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=576, height=700)
    page.insert_text((72, 80), "Table 1. Control experiment results.", fontsize=11)
    page.insert_text((72, 110), "Category    True    Found", fontsize=11)
    page.insert_text((72, 128), "Key         29      29", fontsize=11)
    page.insert_text((72, 146), "Total       85      84", fontsize=11)
    page.insert_text(
        (72, 190),
        "The evaluation focuses on annotation detection rather than on the extracted field values.",
        fontsize=11,
    )
    data = doc.tobytes()
    doc.close()
    tables = extract_tables(data)
    assert [table.number for table in tables] == [1]
    assert tables[0].caption.startswith("TABLE 1.")
    assert "Control experiment" in tables[0].caption
    assert tables[0].png.startswith(b"\x89PNG")


def test_a_mention_of_a_table_is_not_a_caption() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "The counts are broken down by category in Table 3.", fontsize=11)
    data = doc.tobytes()
    doc.close()
    assert extract_tables(data) == []
