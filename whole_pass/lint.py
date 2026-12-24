# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Cheap checks of claims by script. They give notes for a reader, never faults, because each is
wrong too often to stop anything (measured on 55,717 finished claims, which reviewers had passed):

- `number`: a figure of a dose or threshold that the cited page does not hold, in its text or in
  its transcription, with the pages of the document that do hold it. Figures in words and thousands
  are understood. A one-digit figure and one that could be a year are looked for where a unit or %
  follows; a figure of the guideline's own name never is. Of 172 so named among
  the finished claims 158 (92%) were right as they stood, each read against its pages, most resting
  on two pages; 14 had to change. The check as it is now names 311 of 55,883 standing claims; what
  was added since, one-digit figures above all, is not judged. At a reader's hand-back it found 6
  wrong pages in 19.
- `amount`: a recommendation that holds a figure with a unit (no percentage): a dose or threshold?
  Of 40 finished claims about 29 (72%) were right as they stood; at hand-back 7 of 20.
- `no_figure`: a threshold that names no figure, time or grade: is the kind right? About 7 of 30
  finished claims (23%) were right as they stood.

A check is a function of (document, claim, `Pages`) that gives None or a dict of what it found;
`CHECKS` names it with a function that puts the finding in words. They run when a reader or reviewer
checks its lines (`checker.py`), on each correction (`fixes`) and at filing (`file`).

`lint` looks at the finished claims of batches, corrections applied, and writes one line for each
hit to `todo/lint.jsonl`: {"check", "batch", "unit", "id", "page", ...}. Printed: counts."""

import collections
import glob
import json
import os
import re

from .base import save
from .context import page_of
from .layout import batches as all_batches
from .state import standing

UNIT = (
    r"(?:mg|g|mcg|micrograms?|µg|ng|ml|mL|l|L|units?|IU|mmol|mol|mEq|kg|cm|mm|mmHg|kPa|drops?"
    r"|tablets?|capsules?|sachets?|puffs?|ampoules?|vials?|doses|minutes?|min|hours?|h|days?"
    r"|weeks?|months?|years?|times (?:a|per) (?:day|week|year))"
)
NUMBER = r"\d+(?:\.\d+)?"
RANGE = NUMBER + r" ?(?:(?:to|or|[-–]) ?" + NUMBER + " ?)?"
AMOUNT = re.compile(RANGE + "(?:" + UNIT + r")(?!\w)")
MEASURED = re.compile(RANGE + "(?:%|" + UNIT + r")(?!\w)")
# a boundary may be said without a digit: "yearly", "above normal", "Child-Pugh C", "doubles"
SAID = re.compile(
    r"\d|\b(one|two|three|four|five|six|half|twice|once|every|each|first|second|third|daily|weekly"
    r"|monthly|hourly|trimester|yearly|annual\w*|years?|hours?|days?|weeks?|months?|minutes?"
    r"|(?:above|below|limit of) (?:the )?normal|(?:upper|lower) limit|single|doubl\w*|tripl\w*"
    r"|baseline|range|target|grade|stages?|class|category|child-pugh)\b",
    re.I,
)
ONES = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen"]
TEENS += ["eighteen", "nineteen"]
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
WORDS = {w: i for i, w in enumerate(ONES + TEENS, 1)}
WORDS.update({w: 10 * i for i, w in enumerate(TENS, 2)})
SPELLED = re.compile(
    r"\b(?:(?P<tens>%s)[ -](?P<one>%s)|(?P<word>%s))\b(?:[ -](?P<size>hundred|thousand)\b)?"
    % ("|".join(TENS), "|".join(ONES), "|".join(TENS + TEENS + ONES)),
    re.I,
)
HEAD = re.compile(r"-+ PDF p\. (\d+)")
# lines of a unit that are not the page's own: a machine's reading of it, and what stands after
NOT_PAGE = re.compile(r"-- recommendations of p\. |---- NOTICES ON THESE PAGES")


def in_figures(text):
    """A text with its numbers in one form: thousands joined, a raised point as a point, number
    words as figures ("twenty-five" is 25, "two hundred" is 200), a last nought after the point
    dropped."""

    def value(m):
        n = WORDS[(m.group("word") or m.group("tens")).lower()]
        n += WORDS[m.group("one").lower()] if m.group("one") else 0
        return str(n * {"hundred": 100, "thousand": 1000}.get((m.group("size") or "").lower(), 1))

    t = re.sub(r"(\d)[,\u2009\u202f\xa0 ](\d{3})(?!\d)", r"\1\2", text)
    t = re.sub(r"(\d)[·,](\d)", r"\1.\2", t)
    t = re.sub(r"(?<![\d.])\.(?=\d)", "0.", t)
    t = re.sub(r"(\d)\.0+(?!\d)", r"\1", t)
    return SPELLED.sub(value, re.sub(r"(\.\d*[1-9])0+(?!\d)", r"\1", t))


def figures(text):
    """The figures of a text as strings."""
    t = in_figures(text)
    out = set(re.findall(NUMBER, t))
    # "10-20 000": the first figure's thousands are printed once
    return out | {a + "000" for a in re.findall(r"\b(\d{1,3}) ?[-–−] ?\d{1,3}000\b", t)}


def on_page(text):
    """The figures a page holds, "Table 2 100 mg" read both as 2100 and as 2 and 100."""
    apart = re.findall(r"(?<![\d.,])(\d{1,3}) (\d{3})(?!\d)", text)
    return figures(text) | {x for pair in apart for x in pair}


def looked_for(statement):
    """The figures of a claim that its page must hold: those of two digits or more that are no
    year, and any that a unit or % follows ("5 mg", "2000 mg", "1 to 2 weeks")."""
    out = {x for x in figures(statement) if len(x) > 1 and not re.fullmatch(r"(19|20)\d\d", x)}
    for m in MEASURED.finditer(in_figures(statement)):
        out |= set(re.findall(NUMBER, m.group(0)))
    return out


class Pages:
    """The figures of each page of a run's documents, from the units' texts and the
    transcriptions (a checked one before an unchecked)."""

    def __init__(self, run):
        self.run, self._kept = run, {}

    def of(self, doc):
        if doc not in self._kept:
            if len(self._kept) > 30:
                self._kept.clear()
            text = collections.defaultdict(str)
            for path in sorted(glob.glob(os.path.join(self.run, "*", "in", doc + "-*.txt"))):
                page = None
                with open(path, encoding="utf-8") as fh:
                    for line in fh:
                        m = HEAD.match(line)
                        page = int(m.group(1)) if m else page
                        if NOT_PAGE.match(line):  # a wrong figure there would hide a wrong page
                            page = None
                        if page and not m:
                            text[page] += line
            for path in sorted(glob.glob(os.path.join(self.run, "pics", doc, "p*.[vw].md"))):
                page, kind = re.search(r"p(\d+)\.([vw])\.md$", path).groups()
                if kind == "w" and os.path.isfile(path[:-4] + "v.md"):
                    continue
                with open(path, encoding="utf-8") as fh:
                    text[int(page)] += "\n" + fh.read()
            self._kept[doc] = {p: on_page(t) for p, t in sorted(text.items())}
        return self._kept[doc]


def number(doc, claim, pages):
    if claim["kind"] not in ("dose", "threshold"):
        return None
    of = pages.of(doc)
    here = of.get(page_of(claim), set())
    # a figure of the guideline's own name is on no page
    named = figures((claim.get("source") or {}).get("title") or "")
    said = looked_for(claim["statement"]) - named
    missing = sorted(said - here)
    if not missing:
        return None
    elsewhere = {x: [p for p, f in of.items() if x in f][:8] for x in missing}
    return {"missing": missing, "elsewhere": elsewhere, "others_on_page": len(said & here)}


def number_said(claim, found):
    out = []
    for x in found["missing"]:
        on = ", ".join(str(p) for p in found["elsewhere"][x])
        where = "it stands on p. %s" % on if on else "it stands nowhere in the document"
        out.append("%s is not on p. %s; %s" % (x, page_of(claim), where))
    return "; ".join(out) + ". Right page, right figure?"


def amount(doc, claim, pages):
    found = claim["kind"] == "recommendation" and AMOUNT.search(in_figures(claim["statement"]))
    return {"amount": found.group(0)} if found else None


def amount_said(claim, found):
    return "`%s` under `recommendation`: a dose or a threshold?" % found["amount"]


def no_figure(doc, claim, pages):
    if claim["kind"] == "threshold" and not SAID.search(claim["statement"]):
        return {}
    return None


def no_figure_said(claim, found):
    return "a threshold that names no figure, time or grade: is the kind right?"


# {name: (the check, its note in words)}
CHECKS = {
    "number": (number, number_said),
    "amount": (amount, amount_said),
    "no_figure": (no_figure, no_figure_said),
}


def notes(doc, claim, pages, checks=None):
    """[(check, what it found, the note in words)] on one claim."""
    out = []
    for name in checks or CHECKS:
        check, said = CHECKS[name]
        found = check(doc, claim, pages)
        if found is not None:
            out.append((name, found, said(claim, found)))
    return out


def lint(run, batches, checks=None):
    """[hit] on the finished claims of `batches`, and the number of claims looked at."""
    pages, out, n = Pages(run), [], 0
    for b in batches:
        for doc, unit, c in standing(os.path.join(run, b)):
            n += 1
            for name, found, _ in notes(doc, c, pages, checks):
                row = {"check": name, "batch": b, "unit": unit or doc, "id": c["id"]}
                out.append(dict(row, page=page_of(c), **found))
    return out, n


# ---------------------------------------------------------------- commands


def _args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="*", help="default: all")
    p.add_argument("--check", action="append", choices=sorted(CHECKS))


def _lint(a):
    hits, n = lint(a.folder, a.batches or all_batches(a.folder), a.check)
    save(os.path.join(a.folder, "todo", "lint.jsonl"), hits)
    counts = collections.Counter(h["check"] for h in hits)
    print(json.dumps({"claims": n, "hits": dict(counts)}))
    return 0


COMMANDS = {"lint": (_args, _lint, "notes on finished claims, found by script")}
