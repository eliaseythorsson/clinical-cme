# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The text of a unit: its own pages, and what is put before and after them so that they can be
read with the rest of the guideline in view.

A section is a function of (document, the unit's page numbers) that gives lines, or none. `BEFORE`
and `AFTER` list them in the order they are printed: a new one is written here and named there.
`units.py` measures nothing of it: a unit's `words` are those of its own pages."""

import re

from .base import BEFORE as TAIL
from .base import pc

# what the headings of a unit's text begin with; `pictures.py` finds its way by the first two
SUBTOPICS = "SUB-TOPICS WHOSE DECISION POINTS NAME THIS GUIDELINE"
HELD = "ALREADY IN THE BANK FROM THESE PAGES (do not write again)"
PAGE = "---- PDF p. %d"


class Document:
    """One document as its units' texts need it. `pages`: the text of each, from page 1; `rows`:
    {page: [recommendation as the index read it]}; `held`: the bank's live claims of it; `near`:
    [(sub-topic, label, [decision])] whose decision points name it; `notices`: the run's
    `notices.jsonl` rows of it."""

    def __init__(self, name, tag, pages, rows, held, near, notices=()):
        self.name, self.tag, self.pages, self.rows = name, tag, pages, rows
        self.held, self.near, self.notices = held, near, list(notices)


def page_of(claim):
    """The page a claim cites, or None."""
    m = re.match(r"p\. (\d+)", claim.get("locator") or "")
    return int(m.group(1)) if m else None


def subtopics_of(doc, nums):
    out = ["\n" + SUBTOPICS]
    for s, label, points in doc.near:
        out.append("%s %s" % (s, label))
        out += ["  #%d %s" % (n, pc.decision_text(p)) for n, p in enumerate(points, 1)]
    return out


def held_claims(doc, nums):
    near = [c for c in doc.held if nums[0] - 1 <= (page_of(c) or -9) <= nums[-1] + 1]
    lines = ["- [%s] %s" % (c["point"], c["statement"]) for c in near]
    return ["\n" + HELD] + (lines or ["- none"])


def page_before(doc, nums):
    prev = [p for p in range(1, nums[0]) if doc.pages[p - 1].strip()]
    if not prev:
        return []
    return [
        "\n---- END OF THE PAGE BEFORE (context only; write nothing from it)",
        " ".join(doc.pages[prev[-1] - 1].split()[-TAIL:]),
    ]


def notices(doc, nums):
    """Corrections printed elsewhere in the document, and signs that may be lost."""
    mine = [n for n in doc.notices if n.get("page") is None or n["page"] in nums]
    lines = [
        "- %s%s" % ("p. %d: " % n["page"] if n.get("page") is not None else "", n["text"])
        for n in mine
    ]
    return ["\n---- NOTICES ON THESE PAGES (they go before the text above)"] + lines if mine else []


BEFORE = [subtopics_of, held_claims, page_before]
AFTER = [notices]


def own_pages(doc, nums):
    out = []
    for p in nums:
        out += ["\n" + PAGE % p, doc.pages[p - 1]]
        if doc.rows.get(p):
            out.append("-- recommendations of p. %d as read by the index (the page decides)" % p)
            out += ["* " + r for r in doc.rows[p]]
    return out


def unit_text(doc, unit, of, nums):
    lines = ["UNIT %s of %d | %s" % (unit, of, doc.tag)]
    for section in BEFORE + [own_pages] + AFTER:
        lines += section(doc, nums)
    return "\n".join(lines) + "\n"
