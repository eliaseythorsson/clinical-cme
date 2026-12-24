# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A reader's or reviewer's light line made into the bank's claim, or the reasons why not.

`check` reads the reader's lines `out/<unit>.jsonl`, each {"point", "statement", "kind", "page"}
and, where the statement does not name what it is about, "about": [terms]. It checks each as the
bank will, tests it for runs of eight words shared with the document, and writes the full claims to
`r1/<unit>.jsonl`. Exit 1 while a line fails. A failure names the claim by its first words, never by
its line alone, with its page; the words shared are printed (they are the claim's own). A note
(`lint.py`) stops nothing. Under each decision point its question is printed with the claims filed
there.

In the eight-word test a figure with its interval is one word: "0.80 (95% CI 0.70 to 0.91)" can be
said in no other way."""

import glob
import json
import os
import re

from passage_common import doubtful_cutoffs, eight_words, grams

from . import lint, units, units_check
from .alike import same_fact
from .base import (
    AMOUNT,
    LINE_FIELDS,
    LINE_OPTIONAL,
    cf,
    claim_id,
    load,
    needs_two,
    path_of,
    pc,
    read_json,
    rpath,
    save,
)
from .context import page_of
from .layout import blueprint_for, index_for, pictures_of, run_of

FIGURE = r"[-−]?\d+(?:[.,·]\d+)*\s?%?"
INTERVAL = re.compile(
    r"(?P<first>"
    + FIGURE
    + r")\s?[(\[,;:]*\s?(?:9\d(?:\.\d)?\s?%\s?)?(?:CIs?|CrI|confidence intervals?)"
    r"\s?[,:=]?\s?(?P<low>" + FIGURE + r")\s?(?:to|[-–—−,;])\s?(?P<high>" + FIGURE + r")",
    re.I,
)


def own_words(text):
    """The words the eight-word test compares, a figure with its interval as one."""

    def one(m):
        return " interval%s " % "x".join(re.sub(r"\D", "", m.group(k)) for k in m.groupdict())

    return eight_words(INTERVAL.sub(one, text or ""))


def begin(statement):
    """A claim by its first words, as a failure or note names it."""
    st = " ".join(str(statement).split())
    return '"%s"' % (st if len(st) <= 40 else st[:40] + "...")


COPIED = 'eight words in a row from p. %d of the guideline, "%s": rephrase'


def unquoted(problems):
    """Problems without the guideline's words that a copied run repeats: for every output but the
    writer's own check, since what is printed there may be pasted into a report."""
    return [re.sub(r'(of the guideline), "[^"]*"(: rephrase)', r"\1\2", p) for p in problems]


class Checker:
    """Turns the light lines of a reader or reviewer into the bank's claims, or says why not."""

    def __init__(self, lib, folder, date, blueprint=None):
        self.lib, self.date = lib, date
        self.meta = read_json(os.path.join(folder, "meta.json"), {})
        self.points = {}  # each sub-topic and point: the question it asks, or the label
        for s, (label, points) in units.subtopics(blueprint).items():
            self.points[s] = label
            for i, p in enumerate(points, 1):
                self.points["%s#%d" % (s, i)] = pc.decision_text(p)
        self.pages = lint.Pages(run_of(folder))
        self.pictures = pictures_of(folder)
        self.checked = os.path.join(run_of(folder), "pics")
        self._grams = {}

    def grams(self, name):
        """{eight words in a row: the page they stand on} of a document."""
        if name not in self._grams:
            doc, out = int(name[1:]), {}
            texts = list(enumerate(self.lib.pages(doc), 1))
            rows = units.doc_rows(self.lib.db_path, doc, every=True)
            texts += [(page, "\n".join(lines)) for page, lines in rows.items()]
            if self.pictures:  # a unit of tables: the transcriptions are the guideline's words too
                for path in sorted(glob.glob(os.path.join(self.pictures, name, "p*.v.md"))):
                    with open(path, encoding="utf-8") as fh:
                        texts.append((int(re.search(r"p(\d+)\.v\.md$", path).group(1)), fh.read()))
            whole = []  # (word, page) of the running text: a run may go over a page's end
            for page, text in texts[: len(self.lib.pages(doc))]:
                whole += [(w, page) for w in own_words(text)]
            for k in range(len(whole) - 7):
                out.setdefault(tuple(w for w, _ in whole[k : k + 8]), whole[k][1])
            for page, text in texts[len(self.lib.pages(doc)) :]:
                for g in grams(own_words(text)):
                    out.setdefault(g, page)
            self._grams = {name: out}  # one document at a time in memory
        return self._grams[name]

    def misprinted(self, name, page, statement):
        """The figures of a claim that its document gives only in a line marked as impossible."""
        path = os.path.join(self.checked, name, "p%s.v.md" % page)
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as fh:
            text = fh.read()

        def elsewhere():
            pages = self.lib.pages(int(name[1:]))
            return "\n".join(t for p, t in enumerate(pages, 1) if p != page)

        return units_check.only_marked(statement, text, elsewhere)

    def shared(self, name, statement):
        """[(the words in a row that the document has too, their page)] of a statement."""
        words, own, out = own_words(statement), self.grams(name), []
        for i in range(len(words) - 7):
            page = own.get(tuple(words[i : i + 8]))
            if page is None:
                continue
            if out and i <= out[-1][1]:
                out[-1][1] = i + 8
            else:
                out.append([i, i + 8, page])
        return [(" ".join(words[a:b]), page) for a, b, page in out]

    def notes(self, unit, claim):
        """[what a script finds odd in a claim], in words."""
        found = lint.notes(self.meta["units"][unit]["doc"], claim, self.pages)
        out = [said for _, _, said in found]
        if "amount" not in [name for name, _, _ in found] and (
            pc.kind_flag(claim) or (claim["kind"] != "dose" and AMOUNT.search(claim["statement"]))
        ):
            out.append("a figure under `%s`: a dose or a threshold?" % claim["kind"])
        there = self.meta["units"][unit].get("repeats", {}).get(str(page_of(claim)))
        if there is not None:
            pages = " (p. %s)" % ", ".join(map(str, there)) if there else ""
            out.append(
                "p. %s is a summary or repeats other pages%s: where the full text says it with its"
                " conditions, the claim must have them" % (page_of(claim), pages)
            )
        return out

    def claim(self, unit, line):
        """(claim, [problems])."""
        name = self.meta["units"][unit]["doc"]
        doc = self.meta["docs"][name]
        bad = []
        fields = set(line) - {"n"}
        if LINE_FIELDS - fields:
            return None, ["missing " + ",".join(sorted(LINE_FIELDS - fields))]
        if fields - LINE_FIELDS - LINE_OPTIONAL:
            return None, ["not a field: " + ",".join(sorted(fields - LINE_FIELDS - LINE_OPTIONAL))]
        st = " ".join(str(line["statement"]).split())
        page = line["page"]
        if line["point"] not in self.points:
            bad.append("no such sub-topic or point: %s" % line["point"])
        if type(page) is not int or not 1 <= page <= doc["pages"]:
            bad.append("page must be a page number of the document")
        elif page not in self.meta["units"][unit]["pages"]:
            bad.append("page %d is not in this unit" % page)
        if "\ufffd" in st:
            bad.append("holds the mark of an unreadable character")
        read = self.lib.pages(int(name[1:])) if not self.pictures else ()
        if type(page) is int and 1 <= page <= len(read):  # a transcription read the page itself
            for figure in doubtful_cutoffs(st, read[page - 1]):
                bad.append(
                    "the sign before %s on page %d is lost or doubtful in the text: list the page, "
                    "or leave the figure out" % (figure, page)
                )
        about = line.get("about") or []
        if not isinstance(about, list) or not all(isinstance(a, str) and a.strip() for a in about):
            bad.append("about must be a list of terms")
            about = []
        claim = {
            "id": claim_id(line["point"], st),
            "point": line["point"],
            "statement": st,
            "kind": line["kind"],
            "tier": 1,
            "source": doc["source"],
            "url": units.page_url(doc, page if type(page) is int else 1),
            "locator": "p. %s" % page,
            "standing": "checked",
            "origin": "library",
            "checked": self.date,
        }
        bad += ["the bank refuses it: " + p for p in cf().claim_problems(claim, submission=True)]
        odd = self.misprinted(name, page, st)
        if odd:
            bad.append(
                "%s stands only in a line that cannot be right as printed ([CHECK] in the"
                " transcription): leave it out" % ", ".join(odd)
            )
        for words, there in self.shared(name, st):
            bad.append(COPIED % (there, words))
        if needs_two(claim):
            claim["gate"] = True
        if about:
            claim["about"] = [" ".join(a.split()) for a in about][:6]
        return claim, bad


def check_unit(checker, folder, unit):
    """(claims, [(line number, [problems])], [(line number, note)])."""
    path = os.path.join(folder, "out", unit + ".jsonl")
    if not os.path.isfile(path):
        return None, [(0, ["no file %s" % path])], []
    good, bad, notes, seen = [], [], [], set()
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            if not raw.strip():
                continue
            try:
                line = json.loads(raw)
            except ValueError as e:
                bad.append((n, ["not JSON: %s" % e]))
                continue
            claim, problems = checker.claim(unit, line)
            if claim and claim["id"] in seen:
                problems.append("the same claim twice")
            twin = claim and next(
                (k for k, c in good if same_fact(c["statement"], claim["statement"])), 0
            )
            if twin and not problems:
                problems.append(
                    "says the same as line %d: did a rewrite land on the wrong line?" % twin
                )
            if problems:
                bad.append((n, problems))
                continue
            seen.add(claim["id"])
            notes += [(n, x) for x in checker.notes(unit, claim)]
            good.append((n, claim))
    return [c for _, c in good], bad, notes


def lines_of(folder, unit):
    """{line number: the line} of a reader's file, those that are JSON objects."""
    out, path = {}, os.path.join(folder, "out", unit + ".jsonl")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for n, raw in enumerate(fh, 1):
                try:
                    line = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(line, dict):
                    out[n] = line
    return out


def named(line):
    """A line by its claim's first words and page."""
    line = line or {}
    return "%s p. %s" % (begin(line.get("statement") or ""), line.get("page"))


def questions(checker, claims):
    """The question of each decision point with the claims filed under it."""
    under = {}
    for c in claims:
        if "#" in c["point"]:
            under.setdefault(c["point"], []).append(begin(c["statement"]))
    if not under:
        return []
    out = ["Does each claim answer its point's own verb (start, choose, test, stop)? Else no #:"]
    for point in sorted(under):
        out.append("  %s %s" % (point, checker.points[point]))
        out += ["    " + x for x in under[point]]
    return out


def checkers(folder, given, date, blueprint=None):
    """checkers(...)(doc) gives the `Checker` of a document: one for all where an index is named
    or the run has not split it, else one a document, opened when first asked for."""
    kept = {}

    def of(doc):
        index = index_for(folder, given, doc)
        if index not in kept:
            if len(kept) > 40:
                kept.clear()
            lib = pc.Library(index, from_index=True)
            kept[index] = Checker(lib, folder, date, blueprint_for(folder, blueprint))
        return kept[index]

    return of


# ---------------------------------------------------------------- commands


def checking_args(p):
    p.add_argument("--from-index")
    p.add_argument("--blueprint")
    p.add_argument("--date", type=pc.day_arg, default=pc.today())


def _check_args(p):
    p.add_argument("folder")
    p.add_argument("units", nargs="+")
    checking_args(p)


def _check(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {"units": {}})
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    failing = 0
    for unit in a.units:
        if unit not in meta["units"]:
            print("%s: not a unit of this folder" % unit)
            return 2
        if load(path_of(a.folder, "log", unit, 1)):
            print("%s: already reviewed, so not read again" % unit)
            return 2
        checker = of(meta["units"][unit]["doc"])
        good, bad, notes = check_unit(checker, a.folder, unit)
        lines = lines_of(a.folder, unit)
        for n, problems in bad:
            print("%s line %d %s FAIL: %s" % (unit, n, named(lines.get(n)), "; ".join(problems)))
        for n, note in notes:
            print("%s line %d %s note: %s" % (unit, n, named(lines.get(n)), note))
        for line in questions(checker, good or []):
            print(line)
        print("%s: %d right, %d failing" % (unit, len(good or []), len(bad)))
        failing += len(bad)
        if not bad:
            save(rpath(a.folder, 1, unit), good)
    return 1 if failing else 0


COMMANDS = {"check": (_check_args, _check, "a reader's lines, made into claims or refused")}
