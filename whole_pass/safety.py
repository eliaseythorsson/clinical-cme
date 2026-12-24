# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The reading for warnings: a dose true to its page can be dangerous alone, when the guideline
says elsewhere who must not have the drug. Its unit is the drug, not the claim: mended one by one,
claims left their sisters without the warning.

`safety-drugs` prints, for each drug, class, test, device or procedure of a document, all its
finished claims (corrections applied) and every place where the document warns of it: a sentence
that names it, or its class, with a word of `WARNS`. Drugs of one class stand together. What
stands in a figure or table is looked for as withdrawn or not recommended elsewhere, and the
answer printed. Drugs with claims from tables and figures come first. Claims to act on for which no
warning was found, or that name no such thing, stand at the end, by document. It writes `safe/<set>/<NN>.txt` and
`safe/<set>/groups.json`.

One agent reads a sheet (docs/whole-pass/safety.md) and proposes, in `todo/safe_<set>_<NN>.jsonl`;
`safety-check` names what the file leaves open: a drug nobody answered for, a warning that its page
does not print, a sister claim without the warning, a condition of the old text gone from the new.
A second agent (docs/whole-pass/second-reader.md) decides, in `fixes/safe_<set>_<NN>.jsonl`;
`safety-check --second` names what is left undecided there, and what its wording lost.

`sisters` writes `todo/sisters.jsonl`: claims that still hold what any correction in `fixes/` took
out of another claim on the same thing.

`safety-sheets` prints all finished claims of a document in page order, without the warnings."""

import collections
import glob
import json
import os
import re

from .alike import FILLER, dropped, words_of
from .base import load, read_json, save
from .context import page_of
from .doctext import running_text, sentences, transcriptions
from .layout import batches as all_batches
from .layout import is_pictures, put_json, write_lines
from .readings import in_sheets
from .state import finals, standing
from .subjects import family, group, kind_of, names_in

SHEET = 1700  # claims of a sheet at most, unless one document holds more
LINES = 500  # claims and warnings of a drug sheet at most, unless one drug has more
SHOWN = 60  # words of a warning that a sheet shows; the page holds the rest
LONG = 500  # characters of a claim at most
ACTED_ON = ("dose", "recommendation", "threshold")

# what a guideline warns with, the gravest first: a warning names one of these as its strength
WARNS = collections.OrderedDict(
    (name, re.compile(words, re.I))
    for name, words in (
        (
            "withdrawn",
            r"withdrawn|no longer (?:available|licen[sc]ed|marketed|recommended|used|advised)"
            r"|off the market|suspended",
        ),
        ("contraindicated", r"contra-?indicat"),
        (
            "not recommended",
            r"\bnot (?:be )?(?:\w+ly )?(?:recommended|advised|indicated|appropriate|suitable"
            r"|licen[sc]ed|approved|used|given|started|combined|offered)|against"
            r"|\b(?:should|must|do|can|shall|may) ?not\b|\bnever\b|avoid|refrain|harmful|unsafe"
            r"|ineligible",
        ),
        (
            "only if",
            r"\bonly (?:if|when|after|in|with|for|by|once|under)\b|unless|provided that"
            r"|(?:restricted|limited) to|reserved for",
        ),
        (
            "caution",
            r"caution|careful|warning|toxic|fatal|life-threatening|serious adverse|risk of"
            r"|increased risk",
        ),
        (
            "group",
            r"pregnan|breast-?feed|lactat|teratogen|\b(?:renal|kidney|hepatic|liver) "
            r"(?:impairment|failure|insufficiency|dysfunction|disease)|\begfr\b"
            r"|creatinine clearance|\bcrcl\b|cirrhosis|child-pugh|g6pd|allerg|hypersensitiv",
        ),
        (
            "interaction",
            r"interact|concomitant|co-?administ|combin(?:ed|ation|ing) with|concurrent"
            r"|together with",
        ),
        (
            "stop or test first",
            r"\b(?:stop|discontinu|withh[eo]ld|interrupt)|\bbefore (?:starting|initiati|treat"
            r"|giving|use)|prior to|\bbaseline\b|screen(?:ed|ing)? for|\bexclude",
        ),
    )
)
GRAVE = ("withdrawn", "contraindicated", "not recommended")
SUMMARY = re.compile(
    r"\b(?:abstract|executive summary|key (?:points|messages|recommendations)|at a glance"
    r"|summary of (?:the )?recommendations)\b",
    re.I,
)

# ---------------------------------------------------------------- the claims of a document


def claims_of(run, batches):
    """{document: [{"batch", "unit", "tag", "claim", "drawn"}]} in page order; `drawn`: from a
    batch of tables and figures."""
    out = collections.defaultdict(list)
    for b in batches:
        folder = os.path.join(run, b)
        docs = read_json(os.path.join(folder, "meta.json"), {})["docs"]
        drawn = is_pictures(folder)
        for doc, unit, c in standing(folder):
            row = {"batch": b, "unit": unit or doc, "tag": docs[doc]["tag"], "drawn": drawn}
            out[doc].append(dict(row, claim=c))
    for rows in out.values():
        rows.sort(key=lambda r: page_of(r["claim"]) or 0)
    return out


def line_of(claim):
    mark = "*" if claim["kind"] in ACTED_ON else "-"
    return "%s p%s %s %s" % (claim["id"], page_of(claim), mark, claim["statement"])


def subjects_of(claim):
    return names_in(" . ".join([claim["statement"]] + (claim.get("about") or [])))


# ---------------------------------------------------------------- where the document warns


class Warnings:
    """Where a document warns of what. `places`: {name: {(page, sentence): [strengths]}};
    `figures`: {name: {pages whose transcription names it}}; `summary`: pages of an abstract or
    of key points."""

    def __init__(self, run, doc):
        self.places = collections.defaultdict(dict)
        self.figures = collections.defaultdict(set)
        self.text, drawn = running_text(run, doc), transcriptions(run, doc)
        self.summary = {p for p, t in self.text.items() if SUMMARY.search(t[:600])}
        for page, text in self.text.items():
            lines = sentences(text)
            after = sentences(self.text.get(page + 1, ""))[:1]
            if lines and after and lines[-1][-1] not in ".;:!?":  # it goes on over the page
                lines[-1] += " " + after[0]
            self._page(page, lines, False)
        for page, text in drawn.items():
            self._page(page, sentences(text, line_by_line=True), True)
            self.text[page] = self.text.get(page, "") + "\n" + text

    def _page(self, page, lines, drawn):
        """A sentence that names nothing speaks of what the one before it named; a row of a table
        that names nothing, of what the last row or title did."""
        before = ()
        for line in lines:
            strengths = [k for k, words in WARNS.items() if words.search(line)]
            names = names_in(line)
            if drawn:
                for n in names:
                    self.figures[n].add(page)
            if strengths:
                for n in names or before:
                    self.places[n][(page, line)] = strengths
            before = names or (before if drawn else ())

    def of(self, names, strengths=tuple(WARNS)):
        """[(page, name, strengths, sentence)] on any of the names, in page order."""
        found = {}
        for n in names:
            for (page, line), said in self.places.get(n, {}).items():
                if set(said) & set(strengths):
                    found.setdefault((page, line), (n, said))
        return [(p, n, said, line) for (p, line), (n, said) in sorted(found.items())]


# ---------------------------------------------------------------- the sheets, drug by drug


def groups_of(run, batches):
    """[one drug, or the drugs of one class, of one document], those with claims from tables and
    figures first. A row: {"doc", "tag", "about", "names", "claims", "places", "figures"}; `about`
    is None for the claims to act on that no warning was found for."""
    out = []
    for doc, rows in sorted(claims_of(run, batches).items()):
        warnings = Warnings(run, doc)
        together, shown = collections.defaultdict(dict), set()
        for r in rows:
            for n in subjects_of(r["claim"]):
                together[group(n)].setdefault(n, []).append(r)
        for about, by_name in sorted(together.items()):
            mine = {r["claim"]["id"]: r for n in by_name.values() for r in n}
            if not any(r["claim"]["kind"] in ACTED_ON for r in mine.values()):
                continue
            names = {x for n in by_name for x in family(n)}
            # what is said of one drug of a class that the claims name as a whole
            like = {n for n in warnings.places if group(n) == about} if about in by_name else set()
            places = warnings.of(names)
            places += [p for p in warnings.of(like - names, GRAVE) if p not in places]
            if not places:
                continue
            shown |= set(mine)
            drawn = {n: sorted(warnings.figures[n]) for n in by_name if n in warnings.figures}
            out.append(
                {
                    "doc": doc,
                    "tag": rows[0]["tag"],
                    "about": about,
                    "names": {n: [r["claim"]["id"] for r in x] for n, x in by_name.items()},
                    "claims": [r for r in rows if r["claim"]["id"] in mine],
                    "places": sorted(places),
                    "figures": {
                        n: (pages, sorted({p for p, *_ in warnings.of(family(n), GRAVE)}))
                        for n, pages in drawn.items()
                    },
                    "summary": sorted(warnings.summary),
                }
            )
        rest = [r for r in rows if r["claim"]["id"] not in shown]
        rest = [r for r in rest if r["claim"]["kind"] in ACTED_ON]
        if rest:
            row = {"doc": doc, "tag": rows[0]["tag"], "about": None, "names": {}, "places": []}
            out.append(dict(row, claims=rest, figures={}, summary=[]))
    out.sort(key=lambda g: (g["about"] is None, not any(r["drawn"] for r in g["claims"])))
    return out


def pages_said(pages):
    return ", ".join(map(str, pages)) or "nowhere"


def block(n, g):
    """The lines of a sheet on one group."""
    if g["about"] is None:
        lines = ["", "=== %d. %s %s | no warning found by script" % (n, g["doc"], g["tag"])]
        return lines + [line_of(r["claim"]) for r in g["claims"]]
    names = ", ".join("%s (%s)" % (x, kind_of(x)) for x in sorted(g["names"]))
    lines = ["", "=== %d. %s %s | %s: %s" % (n, g["doc"], g["tag"], g["about"], names)]
    for name, (pages, grave) in sorted(g["figures"].items()):
        lines.append(
            "IN A TABLE OR FIGURE: %s, p. %s; withdrawn, contraindicated or not recommended: p. %s"
            % (name, pages_said(pages), pages_said(grave))
        )
    lines.append("CLAIMS (%d)" % len(g["claims"]))
    lines += [line_of(r["claim"]) for r in g["claims"]]
    lines.append("WHERE THE DOCUMENT WARNS (%d)" % len(g["places"]))
    for page, name, said, text in g["places"]:
        words = text.split()
        text = " ".join(words[:SHOWN]) + (" ..." if len(words) > SHOWN else "")
        where = " (summary)" if page in g["summary"] else ""
        lines.append("p. %d%s [%s: %s] %s" % (page, where, name, ", ".join(said), text))
    return lines


def drug_sheets(run, name, batches, size=LINES):
    """Writes the sheets of a set and its `groups.json`; counts."""
    groups = groups_of(run, batches)
    folder = os.path.join(run, "safe", name)
    weights = [(i, len(g["claims"]) + len(g["places"])) for i, g in enumerate(groups)]
    sheets = in_sheets(weights, size) if groups else []
    kept = {}
    for number, mine in enumerate(sheets, 1):
        key, lines, kept_here = "%02d" % number, [], []
        for n, i in enumerate(mine, 1):
            g = groups[i]
            lines += block(n, g)
            row = {k: g[k] for k in ("doc", "about", "names", "summary")}
            row["places"] = sorted({(p, s) for p, _, said, _ in g["places"] for s in said})
            row["claims"] = {
                r["claim"]["id"]: dict(
                    batch=r["batch"],
                    unit=r["unit"],
                    kind=r["claim"]["kind"],
                    acted_on=r["claim"]["kind"] in ACTED_ON,
                    statement=r["claim"]["statement"],
                )
                for r in g["claims"]
            }
            kept_here.append(row)
        write_lines(os.path.join(folder, key + ".txt"), lines)
        kept[key] = kept_here
    if sheets:
        put_json(os.path.join(folder, "groups.json"), kept)
    named = [g for g in groups if g["about"]]
    return {
        "sheets": len(sheets),
        "groups": len(named),
        "claims": len({r["claim"]["id"] for g in named for r in g["claims"]}),
        "claims without a warning": sum(len(g["claims"]) for g in groups if not g["about"]),
        "warnings": sum(len(g["places"]) for g in groups),
    }


# ---------------------------------------------------------------- what an answer leaves open


def squeezed(text):
    return " ".join(str(text or "").split())


def lost_words(old, new, more=()):
    """What a correction lost of the old text, `more` the claims that a split put beside it."""
    exact, turns, words = dropped(old, " . ".join([new] + list(more)))
    return exact + turns, words


def wording(row, old, halves):
    """[problems] of a new text against the old one."""
    new = squeezed((row.get("to") or {}).get("statement"))
    if not new or new == old:
        return ["%s: no new statement" % row["id"]]
    bad = ["%s: over %d characters: split it" % (row["id"], LONG)] if len(new) > LONG else []
    gone, words = lost_words(old, new, halves.get(row["id"], ()))
    said = row.get("gone") or {}
    gone = [w for w in gone + words if not str(said.get(w) or "").strip()]
    if gone:
        bad.append(
            '%s: gone from the old text: %s. Put it back, split the claim, or say why in "gone"'
            % (row["id"], ", ".join(gone))
        )
    return bad


def twice(rows):
    """[problems]: two lines for one claim, of which only one could stand."""
    seen = collections.Counter(r["id"] for r in rows if r.get("id") and "clash" not in r)
    return [
        "%s: %d lines for one claim: write one text that holds it all" % (i, n)
        for i, n in seen.items()
        if n > 1
    ]


def no_warning_added(row, old):
    """[note] where a new text holds no more words of warning than the old."""
    found = [
        sum(len(words.findall(t)) for words in WARNS.values())
        for t in (old, squeezed((row.get("to") or {}).get("statement")))
    ]
    return [] if found[1] > found[0] else ["%s: no warning seen in the new text" % row["id"]]


def halves_of(rows):
    """{claim: [statements of the claims split off it]}."""
    out = collections.defaultdict(list)
    for r in rows:
        if "new" in r and r.get("rest_of"):
            out[r["rest_of"]].append(str(r["new"].get("statement") or ""))
    return out


def printed(warnings, row, names):
    """([problems], [notes]): a warning names pages that print it of this very drug, or of its
    class. Where a page has the word and the name, but not together, only a reader can tell."""
    if row.get("strength") not in WARNS:
        return ["strength must be one of: " + ", ".join(WARNS)], []
    pages = row.get("pages")
    if not isinstance(pages, list) or not pages or not all(type(p) is int for p in pages):
        return ["pages must be a list of page numbers"], []
    if row.get("picture"):  # read from the page's image, where the text was lost
        return [], []
    wide = {x for n in names for x in family(n)}
    there = [x for x in warnings.places if x in wide or set(family(x)) & set(names)]
    out, notes = [], []
    for p in pages:
        said = [s for x in there for (q, _), s in warnings.places[x].items() if q == p]
        if any(row["strength"] in s for s in said):
            continue
        text = warnings.text.get(p, "")
        if WARNS[row["strength"]].search(text) and names_in(text) & (wide | set(there)):
            notes.append("p. %d says %s, perhaps of something else" % (p, row["strength"]))
        else:
            out.append("p. %d does not say %s of it" % (p, row["strength"]))
    if not out and set(pages) <= warnings.summary:
        out.append("only a summary is cited: find the place in the body that says it in full")
    return out, notes


def n_of(row):
    return row.get("warning", 1)


def warnings_in(change):
    """The numbers of the warnings that a changed claim takes in."""
    n = (change or {}).get("warning", 1) if change else ()
    return tuple(n) if isinstance(n, (list, tuple)) else (n,)


def likely_sisters(claims, ids, changes, n):
    """Of `ids`, those that must be answered for one by one: every dose, and what shares half its
    words with a claim that takes warning `n`. "The rest stay" is no answer for them."""
    mended = [words_of(claims[i]["statement"]) for i in claims if n in warnings_in(changes.get(i))]
    mended = [set(w) - FILLER for w in mended]
    out = []
    for i in ids:
        words = set(words_of(claims[i]["statement"])) - FILLER
        near = any(2 * len(words & m) >= min(len(words), len(m)) for m in mended)
        if near or (mended and claims[i]["kind"] == "dose"):
            out.append(i)
    return out


def check_sheet(run, groups, rows):
    """([problems], [notes]) of the answers to a sheet."""
    bad, notes, warned = twice(rows), [], {}
    changes = {r["id"]: r for r in rows if r.get("id") and "to" in r}
    halves = halves_of(rows)
    known = {i: c for g in groups for i, c in g["claims"].items()}
    for i, r in changes.items():
        if i not in known:
            bad.append("%s is not on this sheet" % i)
            continue
        if (r.get("batch"), r.get("unit")) != (known[i]["batch"], known[i]["unit"]):
            bad.append("%s stands in %s %s" % (i, known[i]["batch"], known[i]["unit"]))
        bad += wording(r, known[i]["statement"], halves)
        notes += no_warning_added(r, known[i]["statement"])
    answers = collections.defaultdict(list)
    for r in rows:
        if "group" in r:
            answers[r["group"]].append(r)
    for n, g in enumerate(groups, 1):
        mine, at = answers.pop(n, []), "group %d" % n
        if not mine:
            bad.append("%s (%s, %s): no answer" % (at, g["doc"], g["about"] or "no name"))
        for r in mine:
            if g["about"] is None:
                continue
            if r.get("none") is True:
                grave = sorted({p for p, s in g["places"] if s in GRAVE[:2]})
                if grave and not r.get("why"):
                    bad.append(
                        '%s, %s: p. %s says withdrawn or contraindicated: say in "why" what nobody'
                        " needs to add" % (at, g["about"], pages_said(grave))
                    )
                continue
            about = r.get("about") or g["about"]
            if about != g["about"] and about not in g["names"]:
                bad.append("%s: %s is not of this group" % (at, about))
                continue
            if g["doc"] not in warned:
                warned[g["doc"]] = Warnings(run, g["doc"])
            names = [about] if about != g["about"] else [about] + sorted(g["names"])
            wrong, unsure = printed(warned[g["doc"]], r, names)
            bad += ["%s, %s: %s" % (at, about, p) for p in wrong]
            notes += ["%s, %s: %s" % (at, about, p) for p in unsure]
            also = {p for p, s in g["places"] if s == r.get("strength")} - set(r.get("pages") or [])
            if also:
                notes.append("%s, %s: also p. %s" % (at, about, pages_said(sorted(also))))
            ids = g["claims"] if about == g["about"] else g["names"][about]
            stays = r.get("stays") or {}
            left = [i for i in ids if g["claims"][i]["acted_on"] and not stays.get(i)]
            left = [i for i in left if n_of(r) not in warnings_in(changes.get(i))]
            if stays.get("rest"):
                left = likely_sisters(g["claims"], left, changes, n_of(r))
            if left:
                bad.append("%s, %s: neither changed nor in stays: %s" % (at, about, " ".join(left)))
    bad += ["there is no group %s" % n for n in answers]
    return bad, notes


def check_second(groups, proposed, decided):
    """([problems], [notes]) of the second reader's file: each proposal decided, nothing lost on
    the way."""
    known = {i: c for g in groups for i, c in g["claims"].items()}
    halves, seen = halves_of(decided), {r["id"] for r in decided if r.get("id")}
    bad = [
        '%s: not decided; to refuse it write {"batch", "unit", "id", "v": "no", "why"}' % r["id"]
        for r in proposed
        if r.get("id") and "to" in r and r["id"] not in seen
    ]
    bad, notes = twice(decided) + bad, []
    for r in decided:
        if r.get("id") in known and "to" in r and r.get("v") != "no":
            bad += wording(r, known[r["id"]]["statement"], halves)
            notes += no_warning_added(r, known[r["id"]]["statement"])
    return bad, notes


# ---------------------------------------------------------------- the same reading elsewhere


def sisters(run, batches):
    """[{"of": the corrected claim, "batch", "unit", "id", "still": [words]}]: claims of the same
    document, on the same thing, that still hold what a correction in `fixes/` took out of a
    claim: a figure, a sign, a word that turns a fact. For the second reader, not a verdict."""
    rows = [r for p in sorted(glob.glob(os.path.join(run, "fixes", "*.jsonl"))) for r in load(p)]
    rows = [r for r in rows if r.get("v") != "no" and "statement" in (r.get("to") or {})]
    before = {
        c["id"]: c
        for b in batches
        for u in read_json(os.path.join(run, b, "meta.json"), {})["units"]
        for c in finals(os.path.join(run, b), u)
    }
    now, out = claims_of(run, batches), {}
    for r in rows:
        old = before.get(r.get("id"))
        exact, turns, _ = dropped(old["statement"], r["to"]["statement"]) if old else ((), (), ())
        gone = set(exact) | set(turns)
        if not gone:
            continue
        names, was = subjects_of(old), set(words_of(old["statement"])) - FILLER
        for other in now[r["unit"].split("-")[0]]:
            c = other["claim"]
            words = set(words_of(c["statement"])) - FILLER
            if (
                c["id"] != r["id"]
                and gone <= words
                and 2 * len(was & words) >= min(len(was), len(words))
                and (not names or names & subjects_of(c))
            ):
                row = {"of": r["id"], "batch": other["batch"], "unit": other["unit"], "id": c["id"]}
                out[r["id"], c["id"]] = dict(row, still=sorted(gone))
    return list(out.values()), len(rows)


# ---------------------------------------------------------------- whole documents


def safety_sheets(run, name, batches, size=SHEET):
    """Writes the sheets of a set, whole documents to each; [claims a sheet]."""
    claims = claims_of(run, batches)
    sheets = in_sheets([(d, len(claims[d])) for d in sorted(claims)], size) if claims else []
    where = {r["claim"]["id"]: [r["batch"], r["unit"]] for d in claims.values() for r in d}
    for i, docs in enumerate(sheets, 1):
        lines = []
        for d in docs:
            lines += ["", "=== %s %s (%d claims)" % (d, claims[d][0]["tag"], len(claims[d]))]
            lines += [line_of(r["claim"]) for r in claims[d]]
        write_lines(os.path.join(run, "safe", name, "%02d.txt" % i), lines)
    if sheets:
        put_json(os.path.join(run, "safe", name, "where.json"), where)
    return [sum(len(claims[d]) for d in docs) for docs in sheets]


# ---------------------------------------------------------------- commands


def _args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--set", required=True)


def _sheets(a):
    n = safety_sheets(a.folder, a.set, a.batches)
    print(json.dumps({"sheets": len(n), "claims": sum(n), "each": n}))
    return 0


def _drugs(a):
    print(json.dumps(drug_sheets(a.folder, a.set, a.batches)))
    return 0


def _check_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--set", required=True)
    p.add_argument("--second", action="store_true", help="the second reader's files")
    p.add_argument("sheets", nargs="*", help="default: all of the set")


def _check(a):
    groups = read_json(os.path.join(a.folder, "safe", a.set, "groups.json"), {})
    failing = 0
    for key in a.sheets or sorted(groups):
        if key not in groups:
            print("%s: no such sheet" % key)
            return 2
        name, notes = "safe_%s_%s.jsonl" % (a.set, key), []
        try:
            rows = load(os.path.join(a.folder, "todo", name))
            if a.second:
                decided = load(os.path.join(a.folder, "fixes", name))
                bad, notes = check_second(groups[key], rows, decided)
            else:
                bad, notes = check_sheet(a.folder, groups[key], rows)
        except ValueError as e:
            bad = ["not JSON lines: %s" % e]
        for b in bad:
            print("%s FAIL: %s" % (key, b))
        for n in notes:
            print("%s note: %s" % (key, n))
        failing += len(bad)
    print("%d failing" % failing)
    return 1 if failing else 0


def _sisters(a):
    found, n = sisters(a.folder, a.batches or all_batches(a.folder))
    save(os.path.join(a.folder, "todo", "sisters.jsonl"), found)
    print(json.dumps({"corrections": n, "sisters": len(found)}))
    return 0


def _sisters_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="*", help="default: all")


COMMANDS = {
    "safety-drugs": (_args, _drugs, "all claims on a drug beside every warning on it"),
    "safety-check": (_check_args, _check, "what an answer to those sheets leaves open"),
    "safety-sheets": (_args, _sheets, "all claims of a document, for one joint reading"),
    "sisters": (_sisters_args, _sisters, "claims that still say what a correction took out"),
}
