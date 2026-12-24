# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Cheap checks of finished claims by script. They give notes for a reader, never faults: each has
false alarms, and how many was measured on one run (docs/whole-guideline-pass-lessons.md).

`lint` looks at the finished claims of batches, corrections applied, and writes one line for each
hit to `todo/lint.jsonl`: {"check", "batch", "unit", "id", "page", ...}. Printed: counts.

A check is a function of (claim, `Pages`) that gives None or a dict of what it found; `CHECKS`
names them.

- `number`: a figure of a dose or threshold that the cited page does not hold, in its text or in
  its transcription. Figures in words and thousands are understood; a year and a one-digit figure
  are not looked for. `elsewhere` names the pages of the document that do hold it.
- `amount`: a recommendation that holds a figure with a unit (no percentage): a dose or
  threshold?
- `no_figure`: a threshold without a figure."""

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
    r"(?:mg|g|mcg|micrograms?|µg|ml|mL|l|units?|IU|mmol|kg|mmHg|hours?|h|days?|weeks?|months?"
    r"|years?|times (?:a|per) (?:day|week|year))"
)
AMOUNT = re.compile(r"\d+(?:\.\d+)? ?(?:to \d+(?:\.\d+)? ?)?(?:" + UNIT + r")(?!\w)")
SAID = re.compile(
    r"\d|\b(one|two|three|four|five|six|half|twice|once|every|first|second|third|daily|weekly"
    r"|monthly|hourly|trimester|an hour)\b",
    re.I,
)
WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "twelve": 12,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "fifty": 50,
}
HEAD = re.compile(r"-+ PDF p\. (\d+)")


def figures(text):
    """The figures of a text as strings: thousands joined, a raised point as a point, number
    words as figures ("two hundred" is 200), a last nought after the point dropped."""
    t = re.sub(r"(\d)[,\u2009\u202f\xa0 ](\d{3})(?!\d)", r"\1\2", text)
    t = re.sub(r"(\d)[·,](\d)", r"\1.\2", t)
    t = re.sub(r"(?<![\d.])\.(?=\d)", "0.", t)
    out = set(re.findall(r"\d+(?:\.\d+)?", t))
    # "10-20 000": the first figure's thousands are printed once
    out |= {a + "000" for a in re.findall(r"\b(\d{1,3}) ?[-–−] ?\d{1,3}000\b", t)}
    for word, value in WORDS.items():
        for m in re.finditer(r"\b%s\b(?:[ -](hundred|thousand))?" % word, t, re.I):
            size = {"hundred": 100, "thousand": 1000}.get((m.group(1) or "").lower(), 1)
            out.add(str(value * size))
    return {re.sub(r"\.?0+$", "", x) if "." in x else x for x in out}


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
                        if page and not m:
                            text[page] += line
            for path in sorted(glob.glob(os.path.join(self.run, "pics", doc, "p*.[vw].md"))):
                page, kind = re.search(r"p(\d+)\.([vw])\.md$", path).groups()
                if kind == "w" and os.path.isfile(path[:-4] + "v.md"):
                    continue
                with open(path, encoding="utf-8") as fh:
                    text[int(page)] += "\n" + fh.read()
            self._kept[doc] = {p: figures(t) for p, t in sorted(text.items())}
        return self._kept[doc]


def number(doc, claim, pages):
    if claim["kind"] not in ("dose", "threshold"):
        return None
    of = pages.of(doc)
    here = of.get(page_of(claim), set())
    said = {x for x in figures(claim["statement"]) if len(x) > 1}
    missing = sorted(x for x in said - here if not re.fullmatch(r"(19|20)\d\d", x))
    if not missing:
        return None
    elsewhere = {x: [p for p, f in of.items() if x in f][:8] for x in missing}
    return {"missing": missing, "elsewhere": elsewhere, "others_on_page": len(said & here)}


def amount(doc, claim, pages):
    if claim["kind"] == "recommendation" and AMOUNT.search(claim["statement"]):
        return {}
    return None


def no_figure(doc, claim, pages):
    if claim["kind"] == "threshold" and not SAID.search(claim["statement"]):
        return {}
    return None


CHECKS = {"number": number, "amount": amount, "no_figure": no_figure}


def lint(run, batches, checks=None):
    """[hit] on the finished claims of `batches`, and the number of claims looked at."""
    pages, out, n = Pages(run), [], 0
    for b in batches:
        for doc, unit, c in standing(os.path.join(run, b)):
            n += 1
            for name in checks or CHECKS:
                found = CHECKS[name](doc, c, pages)
                if found is not None:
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
