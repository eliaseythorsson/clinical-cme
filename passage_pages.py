#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Choosing the pages of a document for a decision point (#442, #512, #561): pure functions
over a document's pages, its section headings and the point's card rows. Used by
`passage_claims.py gather`."""

import collections
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package; a test loads this by path
    sys.path.append(HERE)

from passage_common import n_words, page_stems, page_terms, part_terms  # noqa: E402

EMPTY = 25  # a page with fewer words than this has, in effect, no text layer
SECTION_SPAN = 6  # pages either side of a card row its section is taken from, at most
TOP_PER_PART = 3  # pages per part of the decision, by its words
HEADING_PER_PART = 4  # pages per part whose section heading holds its words
# where a guideline keeps the reasons for its recommendations apart from them (NICE's
# "Rationale and impact", "Why the committee made the recommendations")
RATIONALE_HEAD_RE = re.compile(
    r"^\s*(?:rationale(?: and impact)?|why the (?:committee|panel|guideline group) made the "
    r"recommendations?)\b",
    re.I | re.M,
)
REC_NUMBER = r"\d+(?:\.\d+)+"
REC_MENTION_RE = re.compile(
    r"\brecommendations?\s+(%s)(?:\s*(?:to|and|-|–)\s*(%s))?" % (REC_NUMBER, REC_NUMBER),
    re.I,
)
GLOSSARY_RE = re.compile(
    r"^\s*(?:terms used in this guideline|glossary|abbreviations(?: and acronyms)?|definitions"
    r"|references|bibliography)\s*$",
    re.I | re.M,
)
# the same heading opening the page and run on into its first entry: a page rebuilt from the
# index's passages, where a heading line without a number is joined to the text after it
GLOSSARY_START_RE = re.compile(
    r"\s*(?:terms used in this guideline|glossary|abbreviations(?: and acronyms)?|definitions"
    r"|references|bibliography)\s+(?=(?-i:[A-Z0-9(]))",
    re.I,
)


def weighed_terms(terms, df, total):
    """(the stems a part is looked for by in one document, its words the document does not
    hold). Only a word the document holds can tell its pages apart, so a word on no page is not
    asked for (#512: a decision's "counsel", a word its guideline never uses, left the part
    unmatchable whatever page was gathered). A word on more than half the pages is the document's subject
    and tells little: the two least common of those are used only when fewer than two rarer
    words are left (a guideline on a part's own subject otherwise leaves it nothing, or one
    chance word)."""
    held = sorted((s for s in terms if df[s]), key=lambda s: (df[s], s))
    limit = max(2, total * 0.5)
    rare = [s for s in held if df[s] <= limit]
    common = [s for s in held if df[s] > limit]
    weighed = rare if len(rare) >= 2 else rare + common[:2]
    return weighed, sorted(terms[s] for s in terms if not df[s])


def is_glossary(text):
    """A page of terms, abbreviations, references or contents: it matches the decision's words
    without discussing it."""
    head = "\n".join((text or "").splitlines()[:6])
    if GLOSSARY_RE.search(head) or GLOSSARY_START_RE.match(text or ""):
        return True
    if len(re.findall(r"\bdoi\b|\bet al\b", text or "", re.I)) >= 8:
        return True
    # a table of contents: dotted leaders (counted, not lines: a page rebuilt from the index's
    # passages has its lines joined), or most lines ending in a page number
    lines = [x for x in (text or "").splitlines() if x.strip()]
    ends = sum(1 for x in lines if re.search(r"\d\s*$", x))
    dots = len(re.findall(r"\.{4,}|(?:\. ){3,}", text or ""))
    return dots >= 8 or (ends >= 10 and ends >= 0.4 * len(lines))


def number_key(number):
    return tuple(int(x) for x in re.findall(r"\d+", number or ""))


def in_range(number, first, last=None):
    n, a = number_key(number), number_key(first)
    if not n or not a:
        return False
    if not last:
        return n == a
    b = number_key(last)
    return len(n) == len(a) == len(b) and a <= n <= b


def rationale_pages(pages, numbers, after=0):
    """{page: numbers} of the pages, after page `after`, of the part of a guideline that gives
    the reasons for its recommendations (from its first rationale heading on) which name one of
    `numbers` ("Recommendations 1.12.1 to 1.12.3"), with the page after each (the reasons run on);
    issue #442 fault 3: NICE keeps them at the end, far from the recommendation."""
    start = next(
        (i for i, t in enumerate(pages, 1) if i > after and RATIONALE_HEAD_RE.search(t or "")), None
    )
    out = {}
    if not start or not numbers:
        return out
    for i in range(start, len(pages) + 1):
        for m in REC_MENTION_RE.finditer(pages[i - 1] or ""):
            hit = [n for n in numbers if in_range(n, m.group(1), m.group(2))]
            if hit:
                out.setdefault(i, set()).update(hit)
                if i + 1 <= len(pages):
                    out.setdefault(i + 1, set()).update(hit)
    return out


def choose_pages(pages, headings, rows, parts, numbers=()):
    """{page: (priority, reasons, score)} of one document for a point: the card rows' pages
    (0), the rationale linked to their numbers (1), the pages that best match each part of the
    decision (2), the rest of the card rows' sections (3), the pages whose section headings hold
    a part's words (4), and the pages next to a card row (5); with
    {"parts": [the weighed words of each part], "absent": [each part's words the document does
    not hold], "idf", "stems"}."""
    total = len(pages)
    stems = [page_terms(t) for t in pages]
    head_stems = [page_stems(" ".join(sorted(headings.get(i + 1, ())))) for i in range(total)]
    df = collections.Counter(s for st in stems for s in st)
    idf = {s: math.log((total + 1) / (df[s] + 0.5)) for s in df}
    out = {}

    def add(page, prio, why, score=0.0):
        if 1 <= page <= total:
            old = out.get(page)
            if old is None or prio < old[0]:
                out[page] = (
                    prio,
                    [why] + (old[1] if old else []),
                    max(score, old[2] if old else 0),
                )
            elif why not in old[1]:
                old[1].append(why)

    row_pages = sorted({int(r["page"]) for r in rows if r.get("page")})
    for p in row_pages:
        add(p, 0, "card row")
    for p, nums in sorted(
        rationale_pages(pages, list(numbers), after=max(row_pages or [0])).items()
    ):
        add(p, 1, "rationale for " + ", ".join(sorted(nums)))
    weighed, absent = [], []
    for n, part in enumerate(parts, 1):
        found, lacking = weighed_terms(part_terms(part), df, total)
        terms = set(found)
        weighed.append(sorted(terms))
        absent.append(lacking)
        need = min(2, len(terms))
        if not need:
            continue
        scored = []
        for i in range(total):
            if is_glossary(pages[i]) or n_words(pages[i]) < EMPTY:
                continue
            hits = terms & stems[i]
            if len(hits) >= need:
                score = sum(idf[s] for s in hits) + 0.5 * sum(
                    idf.get(s, 0) for s in terms & head_stems[i]
                )
                scored.append((score, -i, i + 1))
        best = sorted(scored, reverse=True)[:TOP_PER_PART]
        for score, _, p in best:
            add(p, 2, "part %d words" % n, score)
        # a figure or a recommendation panel runs on to the next page (fault 4)
        for _, _, p in best:
            if p < total and not is_glossary(pages[p]):
                add(p + 1, 5, "after a part %d page" % n)
        heads = [
            (len(terms & head_stems[i - 1]), -i, i)
            for i in range(1, total + 1)
            if len(terms & head_stems[i - 1]) >= need and not is_glossary(pages[i - 1])
        ]
        for _, _, p in sorted(heads, reverse=True)[:HEADING_PER_PART]:
            add(p, 4, "part %d heading" % n)
    for p in row_pages:
        own = {h for h in headings.get(p, ())}
        for q in range(p - SECTION_SPAN, p + SECTION_SPAN + 1):
            if q != p and own & set(headings.get(q, ())):
                add(q, 3, "card row's section")
        for q in (p - 1, p + 1):
            if 1 <= q <= total and not is_glossary(pages[q - 1]):
                add(q, 5, "next to card row")
    return out, {"parts": weighed, "absent": absent, "idf": idf, "stems": stems}


def matches(parts_terms, stems):
    """Whether a page's words match a part of the decision: two of its weighed words (its one,
    when it has only one)."""
    return any(terms and len(set(terms) & stems) >= min(2, len(terms)) for terms in parts_terms)


def covered(parts_terms, stems_by_page, kept, absent=()):
    """How the kept pages of one document match each part of the decision, {place from 1:
    "no", "one" or "yes"}: a page matches a part when it holds two of its weighed words. A part
    with one weighed word is matched by it: "yes" when that is its only word, "one" when the
    document lacks its others (`absent`: each part's words the document does not hold), since
    one word is thin ground. A part none of whose words the document holds is "no"; a part with
    no word of its own is left out."""
    out = {}
    for n, terms in enumerate(parts_terms, 1):
        lacking = absent[n - 1] if n <= len(absent) else []
        need = min(2, len(terms))
        if not need:
            if lacking:
                out[n] = "no"
        elif not any(len(set(terms) & stems_by_page[doc][p - 1]) >= need for doc, p in kept):
            out[n] = "no"
        else:
            out[n] = "one" if need == 1 and lacking else "yes"
    return out
