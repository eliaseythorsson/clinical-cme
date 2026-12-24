# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""One guideline can give the same limit with another sign, value or unit in its text, a table and
a figure. Found by script, judged by an agent (docs/whole-pass/conflicts.md).

`conflicts` lists the claims of a document, corrections applied, that say nearly the same words
of the same thing but another figure: `conflict/<set>/<NN>.txt`, each pair with both pages, and
`pairs.json`. The sheet's first line gives a code of its pairs, and so must the answers': a sheet
made anew after corrections has other pairs under the same numbers. The agent answers in
`conflict/<set>/<NN>.jsonl` and writes its corrections to `fixes/conflict_<set>_<NN>.jsonl`.

`conflicts-check` names what is left open: a pair without an answer; a misreading that no
correction mends; two situations that the claims do not name; a guideline that disagrees with
itself where a claim does not say what the other place says."""

import collections
import fractions
import functools
import hashlib
import json
import os
import re

from .alike import FILLER, words_of
from .base import load, read_json
from .context import page_of
from .corrections import changes_of, one_of, waiting
from .layout import put_json, write_lines
from .readings import in_sheets
from .safety import claims_of
from .subjects import names_in

ALIKE = 0.7  # the share of the shorter claim's words, figures and signs left out, that both hold
LEAST = 3  # such words that the shorter must have
PAIRS = 60  # pairs of a sheet at most, unless one document has more
KINDS = ("dose", "threshold", "recommendation")

NUMBER = r"\d+(?:\.\d+)*"
UNIT = (
    r"%|per ?cent|mg/kg|mg/dl|mg/l|mg|µg|mcg|micrograms?|ng/ml|ng|g/l|g/dl|g|kg/m2|kg/m²|kg|units?"
    r"|iu|meq|mmol/l|mmol|µmol/l|µmol|mosm|ml/min(?:/1\.73 ?m²?2?)?|ml/kg|ml|l|kcal|mmhg|mm|cm"
    r"|ms|msec|bpm|beats|seconds?|minutes?|min|hours?|h|days?|weeks?|months?|years?|points?|°c"
)
# the ways a sign is printed, before a figure or after it
BEFORE = {
    "≥": "≥|>=|at least|no less than|not less than|a minimum of|from",
    "≤": "≤|<=|at most|no more than|not more than|up to|within|until",
    ">": ">|above|over|more than|greater than|higher than|exceeds|exceeding|exceed|after",
    "<": "<|below|under|less than|fewer than|lower than",
}
AFTER = {
    "≥": "or (?:more|above|over|higher|greater|longer|older)|and (?:above|over|older)",
    "≤": "or (?:less|below|under|lower|fewer|shorter|younger)|and (?:below|under)",
}
MEASURE = re.compile(
    r"(?:(?P<before>%s) (?:a |an |the |about |of )*)?(?<![\w.-])(?P<low>%s)"
    r"(?: ?(?:to|-|\u2013) ?(?P<high>%s))?(?: ?(?P<unit>(?:%s)(?!\w)))?(?:(?: \w+)? (?P<after>%s))?"
    % ("|".join(BEFORE.values()), NUMBER, NUMBER, UNIT, "|".join(AFTER.values()))
)
SAME_UNIT = {
    "per cent": "%",
    "percent": "%",
    "mcg": "µg",
    "microgram": "µg",
    "h": "hour",
    "min": "minute",
    "msec": "ms",
    "kg/m²": "kg/m2",
    "beats": "bpm",
    "iu": "unit",
}
# units that are turned into each other before two values are compared: each family is closed
_F = fractions.Fraction
FAMILIES = {
    "mass": {"ng": _F(1, 1000), "µg": _F(1), "mg": _F(10**3), "g": _F(10**6), "kg": _F(10**9)},
    "volume": {"ml": _F(1), "l": _F(1000)},
    "time": {
        "ms": _F(1, 1000),
        "second": _F(1),
        "minute": _F(60),
        "hour": _F(3600),
        "day": _F(86400),
        "week": _F(7 * 86400),
        "month": _F(1461 * 86400, 48),
        "year": _F(1461 * 86400, 4),
    },
}
FAMILY = {unit: (name, size) for name, all_ in FAMILIES.items() for unit, size in all_.items()}
AMOUNT = re.compile(r"\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?")
CALENDAR = {"month", "year"}  # of no fixed length: 30 days are a month, 12 weeks are not three
ROUNDED = _F(1, 50)  # what a month or a year may be off, against days or weeks
# words that carry a sign: another one is a difference, not another subject
SIGNS = set(
    re.findall(r"[a-z]+", " ".join(BEFORE.values()) + " or more higher greater older less minimum")
)


def sign_of(before, after):
    if after:
        return next(s for s, words in AFTER.items() if re.fullmatch(words, after))
    return next((s for s, w in BEFORE.items() if before and before in w.split("|")), "=")


def spaced(text):
    """A text with its signs apart from the figures, thousands joined, a raised point as a point."""
    t = " ".join((text or "").lower().replace("μ", "µ").split())
    t = re.sub(r"(\d)[,\u2009\u202f\xa0 ](\d{3})(?!\d)", r"\1\2", t)
    t = re.sub(r"(\d)[·,](\d)", r"\1.\2", t)
    return re.sub(r"(>=|<=|[≥≤<>]) ?", r"\1 ", t)


@functools.lru_cache(maxsize=60000)
def measures(statement):
    """{(sign, value, unit)} of a statement; a range is one value, a year alone none."""
    out = set()
    for m in MEASURE.finditer(spaced(statement)):
        unit = m.group("unit") or ""
        unit = unit[:-1] if unit.endswith("s") and unit not in ("ms", "beats") else unit
        if not unit and re.fullmatch(r"(?:19|20)\d\d", m.group("low")):
            continue
        value = m.group("low") + ("-" + m.group("high") if m.group("high") else "")
        out.add((sign_of(m.group("before"), m.group("after")), value, SAME_UNIT.get(unit, unit)))
    return frozenset(out)


def family_of(value, unit):
    """The family of an amount, or None: another unit, or no number ("1.2.3")."""
    return FAMILY[unit][0] if unit in FAMILY and AMOUNT.fullmatch(value) else None


@functools.lru_cache(maxsize=60000)
def size_of(value, unit):
    """The ends of an amount in units of one size for its family."""
    return tuple(fractions.Fraction(end) * FAMILY[unit][1] for end in value.split("-"))


def equal(one, other):
    """Whether two (value, unit) are one amount: "1 g" and "1000 mg", "12 months" and "1 year"."""
    if one == other or not family_of(*one) or family_of(*one) != family_of(*other):
        return one == other
    x, y = size_of(*one), size_of(*other)
    off = ROUNDED if len(CALENDAR & {one[1], other[1]}) == 1 else 0
    return len(x) == len(y) and all(abs(p - q) <= off * max(p, q) for p, q in zip(x, y))


def in_one_wording(a, b):
    """Two sets of measures with one amount given in two units written in one way."""
    amounts = sorted({m[1:] for m in a | b})
    same = {m: next(n for n in amounts if equal(m, n)) for m in amounts}
    return [{(sign,) + same[value, unit] for sign, value, unit in side} for side in (a, b)]


def differences(a, b):
    """[what two sets of measures disagree in]: one value with two signs or two units, or, in one
    unit or in units of one family, a value on each side that the other lacks ("5 mg, at most 20
    mg", "5 mg, at most 40 mg"; "1 g", "500 mg")."""
    a, b = in_one_wording(a, b)
    out, by_unit = [], [collections.defaultdict(dict), collections.defaultdict(dict)]
    for side, found in zip(by_unit, (a, b)):
        for sign, value, unit in found:
            side[unit].setdefault(value, set()).add(sign)
    for unit in sorted(set(by_unit[0]) & set(by_unit[1])):
        x, y = by_unit[0][unit], by_unit[1][unit]
        common = set(x) & set(y)
        out += ["sign at %s %s" % (v, unit) for v in sorted(common) if x[v] - y[v] and y[v] - x[v]]
        x, y = sorted(set(x) - common), sorted(set(y) - common)
        if x and y:
            out.append("value: %s and %s %s" % (", ".join(x), ", ".join(y), unit))
    units = [collections.defaultdict(set), collections.defaultdict(set)]
    for side, found in zip(units, (a, b)):
        for _, value, unit in found:
            side[value].add(unit)
    told = set()
    for value in sorted(set(units[0]) & set(units[1])):
        x, y = units[0][value], units[1][value]
        if not x & y and "" not in x | y:
            told.add(value)
            out.append(
                "unit of %s: %s and %s" % (value, ", ".join(sorted(x)), ", ".join(sorted(y)))
            )
    x, y = {m[1:] for m in a}, {m[1:] for m in b}
    x, y = sorted(x - y), sorted(y - x)
    for family in FAMILIES:
        one, other = ([m for m in side if family_of(*m) == family] for side in (x, y))
        # said above: two values in one unit, one value in two units
        said = any(p[1] == q[1] or p[0] == q[0] and p[0] in told for p in one for q in other)
        if one and other and not said:
            out.append(
                "value: %s and %s" % tuple(", ".join(map(" ".join, z)) for z in (one, other))
            )
    return [" ".join(x.split()) for x in out]


@functools.lru_cache(maxsize=60000)
def subject_words(statement):
    """The words of a statement without its figures, signs and the words that carry a sign."""
    words = set(words_of(statement)) - FILLER - SIGNS
    return frozenset(w for w in words if not re.search(r"[\d≥≤<>±=~×/%]", w))


def may_conflict(a, b):
    """What two statements of one document disagree in, or []: nearly the same words, no other
    drug or test, another figure."""
    x, y = subject_words(a), subject_words(b)
    small = min(len(x), len(y))
    if small < LEAST or len(x & y) < ALIKE * small:
        return []
    found = differences(measures(a), measures(b))
    if found:
        names = names_in(a), names_in(b)
        if names[0] and names[1] and not names[0] & names[1]:
            return []
    return found


def conflicts(run, batches):
    """{document: [{"a", "b", "differ"}]}: the pairs of its claims that may conflict, `a` and `b`
    rows of `claims_of`."""
    out = {}
    for doc, rows in sorted(claims_of(run, batches).items()):
        rows = [
            r for r in rows if r["claim"]["kind"] in KINDS and measures(r["claim"]["statement"])
        ]
        found = []
        for i, a in enumerate(rows):
            for b in rows[i + 1 :]:
                differ = may_conflict(a["claim"]["statement"], b["claim"]["statement"])
                if differ:
                    found.append({"a": a, "b": b, "differ": differ})
        if found:
            out[doc] = found
    return out


def code_of(pairs):
    """The code of a sheet: its pairs, their texts and their order."""
    text = json.dumps(pairs, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def conflict_sheets(run, name, batches, size=PAIRS):
    """Writes the sheets of a set and `pairs.json`; counts."""
    found = conflicts(run, batches)
    folder, kept = os.path.join(run, "conflict", name), {}
    sheets = in_sheets([(d, len(p)) for d, p in found.items()], size) if found else []
    for number, docs in enumerate(sheets, 1):
        lines, mine = [], []
        for doc in docs:
            lines += ["", "=== %s %s" % (doc, found[doc][0]["a"]["tag"])]
            for pair in found[doc]:
                row = {"doc": doc, "differ": pair["differ"]}
                lines += ["", "%d. %s" % (len(mine) + 1, "; ".join(pair["differ"]))]
                for side in "ab":
                    r = pair[side]
                    c = r["claim"]
                    lines.append(
                        "   %s: %s %s %s p. %s [%s] %s"
                        % (
                            side,
                            c["id"],
                            r["batch"],
                            r["unit"],
                            page_of(c),
                            c["kind"],
                            c["statement"],
                        )
                    )
                    row[side] = {"id": c["id"], "statement": c["statement"]}
                mine.append(row)
        key = "%02d" % number
        lines.insert(0, "SHEET %s | %d pairs | sheet %s" % (key, len(mine), code_of(mine)))
        write_lines(os.path.join(folder, key + ".txt"), lines)
        kept[key] = mine
    if sheets:
        put_json(os.path.join(folder, "pairs.json"), kept)
    return {"sheets": len(sheets), "documents": len(found), "pairs": sum(map(len, found.values()))}


# ---------------------------------------------------------------- the answers

ANSWERS = ("misread", "situations", "guideline", "agree")


def corrected(run):
    """{claim: its statement as waiting corrections leave it, or None where they drop it}. Where
    several are not merged yet, a drop holds, else the last."""
    by_id, out = collections.defaultdict(list), {}
    for name, r in waiting(run):
        if r.get("id"):
            by_id[r["id"]].append((name, r))
    for cid, rows in by_id.items():
        one = one_of(rows)[0]
        for r in [one] if one else [r for _, r in rows]:
            if r.get("drop"):
                out[cid] = None
            elif "statement" in changes_of(r) and out.get(cid, "") is not None:
                out[cid] = changes_of(r)["statement"]
    return out


def open_question(pair, answer, now):
    """What an answer leaves open, or None. `now`: `corrected`."""
    texts = {s: now.get(pair[s]["id"], pair[s]["statement"]) for s in "ab"}
    v = answer.get("v")
    if v not in ANSWERS:
        return "v must be one of " + ", ".join(ANSWERS)
    if v == "misread":
        if all(texts[s] == pair[s]["statement"] for s in "ab"):
            return "misread, and no correction of either in fixes/"
        if all(texts.values()) and may_conflict(texts["a"], texts["b"]):
            return "corrected, and they still differ"
        return None
    if v == "agree":
        return None if answer.get("why") else "why do they agree?"
    if not all(texts.values()):
        return "both stay, and one is dropped in fixes/"
    if v == "situations":
        for s in "ab":
            named = " ".join(str(answer.get(s) or "").lower().split())
            if not named or named not in " ".join(texts[s].lower().split()):
                return "%s must be the words of claim %s that name its situation" % (s, s)
        if " ".join(str(answer["a"]).lower().split()) == " ".join(str(answer["b"]).lower().split()):
            return "a and b name the same situation"
        return None
    own = {s: measures(pair[s]["statement"]) for s in "ab"}
    for s, other in ("ab", "ba"):
        if not own[other] - own[s] <= measures(texts[s]):
            return "claim %s does not say what the other place says" % s
    return None


def check_conflicts(pairs, rows, now):
    """[problems] of the answers to a sheet."""
    if rows[:1] != [{"sheet": code_of(pairs)}]:
        return ["the first line must give the code of this sheet"]
    got, bad = {}, []
    for at, r in enumerate(rows[1:], 2):
        p = r.get("p")
        if type(p) is not int or not 1 <= p <= len(pairs) or p in got:
            bad.append("line %d: no such pair, or a second answer to it" % at)
            continue
        got[p] = r
        why = open_question(pairs[p - 1], r, now)
        if why:
            bad.append("%d: %s" % (p, why))
    gone = [str(i) for i in range(1, len(pairs) + 1) if i not in got]
    return bad + (["no answer to %s" % ", ".join(gone)] if gone else [])


# ---------------------------------------------------------------- commands


def _args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--set", required=True)


def _conflicts(a):
    print(json.dumps(conflict_sheets(a.folder, a.set, a.batches)))
    return 0


def _check_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--set", required=True)
    p.add_argument("sheets", nargs="*", help="default: all of the set")


def _check(a):
    folder = os.path.join(a.folder, "conflict", a.set)
    sheets, now, failing = read_json(os.path.join(folder, "pairs.json"), {}), corrected(a.folder), 0
    for key in a.sheets or sorted(sheets):
        if key not in sheets:
            print("%s: no such sheet" % key)
            return 2
        try:
            bad = check_conflicts(sheets[key], load(os.path.join(folder, key + ".jsonl")), now)
        except ValueError as e:
            bad = ["not JSON lines: %s" % e]
        for b in bad:
            print("%s FAIL: %s" % (key, b))
        failing += len(bad)
    print("%d failing" % failing)
    return 1 if failing else 0


COMMANDS = {
    "conflicts": (_args, _conflicts, "claims that give one limit in two ways"),
    "conflicts-check": (_check_args, _check, "what the answers to those pairs leave open"),
}
