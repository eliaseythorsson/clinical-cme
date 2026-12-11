# SPDX-License-Identifier: MIT
"""Follows #344: an opening summary table whose statements the body gives again in other
wording is left unread for the files whose settings (DOCUMENTS) give `summary_pages`, so their
rows are the body's. evidence_rows.py does not ship; every text here is generated, none is a
guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)

MARK = "(Strong recommendation; moderate quality evidence)"
SUMMARY = "Widgets should be polished before every sprocket check. " + MARK
BODY = "Widgets should be polished before each check of the sprockets. " + MARK


def _pages():
    pages = ["Title page of the widget guideline.\n"] * 3
    pages += [SUMMARY + "\n"] + ["Summary goes on.\n"] * 3  # pages 4-7: the summary
    pages += [BODY + "\n"] + ["Body text on gadgets.\n"] * 3  # pages 8-11: the body
    return pages


def test_the_named_files_summary_pages_are_blank_and_keep_their_numbers():
    pages = _pages()
    out = er.without_summary(pages, "IAP 2025.pdf")
    assert len(out) == len(pages)
    assert out[3:7] == [""] * 4
    assert out[:3] == pages[:3] and out[7:] == pages[7:]
    assert er.without_summary(pages, "Other widgets 2025.pdf") == pages


def test_the_rows_of_the_named_file_come_from_the_body(monkeypatch):
    monkeypatch.setattr(er, "pdf_pages", lambda path, *a, **kw: _pages())
    named = er.graded("/library/IAP 2025.pdf")
    assert [(r["page"], r["strength"], r["certainty"]) for r in named] == [
        (8, "strong", "moderate")
    ]
    assert "each check" in named[0]["text"]
    # any other file is read as before: the summary's statement first
    other = er.graded("/library/Other widgets 2025.pdf")
    assert [r["page"] for r in other][0] == 4
