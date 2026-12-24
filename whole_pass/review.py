# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The review: what each reviewer reads, their verdicts, and what becomes of each claim.

`sheets` writes what the reviewers of round N read beside `in/<unit>.txt`: `sheets/<unit>.N.A.txt`,
all claims to be judged; `sheets/<unit>.N.B.txt`, only those that two must read.

`verdicts` is a reviewer's check of its own files `rev/<unit>.N.<A or B>.jsonl`: a verdict on every
claim it was given, and its rewritten and added claims by the reader's rules.

`settle` reads both files. A claim every reviewer it needs calls right goes to `final/`; one with
a fault goes to round N+1 as the reviewer rewrote it, to be judged by others; one dropped is listed
in `left/`. A fact a reviewer found missing enters round N+1 as a claim. After round 3 what is not
settled is left out and listed.

In a batch made since #825 (`strict` in `base.py`): a fix for `condition` or `population` names in
`"from"` the page it was read on, of any part of the document; `not_in_source` names in `"searched"`
the words that `search` was asked for. The second round waits until every part of the document has
its first behind it: what a claim of it then says that a finished one says already is set aside in
`dups/<unit>.2.jsonl`, and its sheet shows the close ones below each claim. A part whose pages are
lists of references, and in which the reader wrote nothing, is closed without reviewers.

Where run.json says "short_rounds": true, a sheet of round 2 or 3 also holds the pages its claims
cite, with the end of the page before and the beginning of the one after; its reviewer reads the
sheet alone, not the whole part, and `search` for the rest."""

import collections
import json
import os
import re

from .alike import dropped, near, same_words
from .base import (
    DROPS,
    FAULTS,
    LABELS,
    LINE_FIELDS,
    LINE_OPTIONAL,
    ROUNDS,
    as_line,
    digest,
    gated,
    load,
    names_of,
    path_of,
    read_json,
    rpath,
    save,
    strict,
)
from .checker import begin, checkers, checking_args, unquoted
from .context import NOTICES, PAGE
from .layout import locked, questions_of, run_of, short_rounds, write_lines
from .search import likely_pages, says_what_about, was_searched
from .state import finals

SHEET_PAGES = "THE PAGES CITED ABOVE (your text for this round: `search` for what stands elsewhere)"
EDGE = 200  # words of the page before and after a cited one


def sheet(claims, which, unit, n, also=(), asked=None, close=None):
    """`asked`: {decision point: its question}, printed below each claim filed there. `close`:
    {claim: [other claims of the document that say much the same]}, printed below it too."""
    lines = ["UNIT %s | round %d | reviewer %s | sheet %s" % (unit, n, which, digest(claims)), ""]
    for i, c in enumerate(claims, 1):
        if which == "B" and not gated(c):
            continue
        page = c["locator"][3:]
        lines.append("%d. [%s | %s | p. %s] %s" % (i, c["point"], c["kind"], page, c["statement"]))
        if "#" in c["point"] and (asked or {}).get(c["point"]):
            lines.append("   the point asks: " + asked[c["point"]])
        for x in (close or {}).get(c["id"], ()):
            lines.append("   CLOSE TO IT (p. %s, a claim): %s" % (x["locator"][3:], x["statement"]))
    numbered = {c["statement"] for c in claims}
    also = [s for s in dict.fromkeys(also) if s not in numbered]
    if also and which == "A":
        lines += ["", "SAID ELSEWHERE (already claims; not missing, do not judge)"]
        lines += ["- " + s for s in also]
    return "\n".join(lines) + "\n"


def judge(claims, votes_a, votes_b):
    """What becomes of each claim: [(claim, "ok"|"fix"|"drop"|"wait", the votes against)]."""
    out = []
    for i, c in enumerate(claims, 1):
        votes = [votes_a.get(i)] + ([votes_b.get(i)] if gated(c) else [])
        if any(v is None for v in votes):
            out.append((c, "wait", []))
        elif any(v["v"] == "drop" for v in votes):
            out.append((c, "drop", [v for v in votes if v["v"] == "drop"]))
        elif any(v["v"] == "fix" for v in votes):
            order = FAULTS + LABELS
            found = [v for v in votes if v["v"] == "fix"]
            out.append((c, "fix", sorted(found, key=lambda v: order.index(v["why"]))))
        else:
            out.append((c, "ok", []))
    return out


def merged(votes):
    """The changed fields of one or two fixes: where both change a field, the graver fault's
    holds (`votes` come gravest first). The next round's reviewers judge the result."""
    to = {}
    for v in reversed(votes):
        to.update(v["to"])
    return to


def read_votes(path, claims, which):
    """({n: vote}, [missing facts], [problems]) of a reviewer's file."""
    votes, new, bad = {}, [], []
    try:
        rows = load(path)
    except ValueError as e:
        return {}, [], ["not JSON lines: %s" % e]
    if not rows or not isinstance(rows[0], dict) or set(rows[0]) != {"sheet"}:
        return {}, [], ['the first line must be {"sheet": "<the code of the sheet>"}']
    if rows[0]["sheet"] != digest(claims):
        return {}, [], ["made for another version of the sheet"]
    for at, r in enumerate(rows[1:], 2):
        if not isinstance(r, dict) or "sheet" in r:
            bad.append("line %d: not a verdict" % at)
            continue
        if "new" in r:
            if which == "A" and isinstance(r["new"], dict):
                new.append(r["new"])
            else:
                bad.append("line %d: only reviewer A adds facts, each an object" % at)
            continue
        n, v, to = r.get("n"), r.get("v"), r.get("to")
        if type(n) is not int or not 1 <= n <= len(claims):
            bad.append("line %d: no such claim" % at)
        elif n in votes:
            bad.append("%d: two verdicts" % n)
        elif v not in ("ok", "fix", "drop"):
            bad.append("%d: v must be ok, fix or drop" % n)
        elif v == "fix" and r.get("why") not in FAULTS + LABELS:
            bad.append("%d: why must be one of %s" % (n, ", ".join(FAULTS + LABELS)))
        elif v == "fix" and (
            not isinstance(to, dict) or not to or set(to) - LINE_FIELDS - LINE_OPTIONAL
        ):
            bad.append('%d: a fix gives the changed fields in "to", and no other' % n)
        elif v == "fix" and all(as_line(claims[n - 1]).get(k) == x for k, x in to.items()):
            bad.append("%d: the fix changes nothing" % n)
        elif v == "drop" and r.get("why") not in DROPS:
            bad.append("%d: why must be one of %s" % (n, ", ".join(DROPS)))
        else:
            votes[n] = r
    need = [i for i, c in enumerate(claims, 1) if which == "A" or gated(c)]
    gone = [i for i in need if i not in votes]
    if gone and not bad:
        bad.append("no verdict on %s" % ", ".join(map(str, gone)))
    return votes, new, bad


def pages_from(vote):
    """The pages a fix says its condition was read on."""
    found = vote.get("from")
    found = found if isinstance(found, list) else [found]
    return found if found and all(type(p) is int for p in found) else []


def unfounded(checker, folder, unit, claim, vote):
    """[problems]: what a verdict must name so that it rests on the whole document, not on the one
    part its reviewer holds."""
    if vote["v"] == "ok":
        return []
    name = checker.meta["units"][unit]["doc"]
    if vote["why"] == "not_in_source" and not (
        was_searched(folder, unit, vote.get("searched"))
        and says_what_about(checker, name, claim, vote["searched"])
    ):
        there = ", ".join(map(str, likely_pages(checker, name, claim)))
        return [
            "not_in_source holds for the whole document: run `search` with what the claim is about"
            ' (its drug, its rarer words), then give those words as "searched"'
            + ("; look at p. " + there if there else "")
        ]
    if vote["v"] == "fix" and vote["why"] in ("condition", "population"):
        pages = pages_from(vote)
        if not pages or not all(1 <= p <= checker.meta["docs"][name]["pages"] for p in pages):
            return ['name the page the %s was read on: "from": 31' % vote["why"]]
    return []


def not_there(checker, unit, claim, vote):
    """What a fix added for a condition and none of the pages it names holds: each figure, and the
    words where not one of them is there (its own words need not be the page's)."""
    pages, new = pages_from(vote), (vote.get("to") or {}).get("statement")
    if vote["v"] != "fix" or not pages or not new:
        return []
    doc = checker.meta["units"][unit]["doc"]
    text = " ".join(checker.lib.pages(int(doc[1:]))[p - 1] for p in pages)
    exact, _, words = dropped(new, claim["statement"])
    figures, turns, others = dropped(" ".join(exact + words), text)
    return figures + (others if len(others) == len(words) else [])


def verdicts(checker, folder, unit, n, which, claims, quote=False):
    """`read_votes`, and what is wrong with the reviewer's own rewritten and added claims. With
    `quote` (the reviewer's own check) a claim is named by its first words and a copied run is
    repeated; else ids and pages only."""
    path = os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))
    if not os.path.isfile(path):
        return {}, [], ["no verdicts of reviewer %s" % which]
    votes, new, bad = read_votes(path, claims, which)
    if strict(checker.meta) and not bad:
        bad = [
            "%d: %s" % (i, why)
            for i, v in sorted(votes.items())
            for why in unfounded(checker, folder, unit, claims[i - 1], v)
        ]
    if bad:
        return votes, new, bad

    def look(at, cid, line):
        why = checker.claim(unit, line)[1]
        if why and quote:
            bad.append("%s %s: %s" % (at, begin(line.get("statement") or ""), "; ".join(why)))
        elif why:
            where = [at] + ([cid] if cid else []) + ["p. %s" % line.get("page")]
            bad.append("%s: %s" % (" ".join(where), "; ".join(unquoted(why))))

    for i, v in votes.items():
        if v["v"] == "fix":
            look(str(i), claims[i - 1]["id"], dict(as_line(claims[i - 1]), **v["to"]))
    for k, line in enumerate(new, 1):
        look("added fact %d" % k, None, line)
    return votes, new, bad


def needs_no_reviewer(meta, unit, claims):
    """Whether a part holds references only and its reader wrote nothing."""
    return bool(not claims and strict(meta) and meta["units"][unit].get("references"))


def held_of(folder, meta, doc):
    """The finished claims of a document: this batch's, and what `units` found held already."""
    out = [c for u in meta["docs"][doc]["units"] for c in finals(folder, u)]
    return out + load(os.path.join(folder, "ref", "held", doc + ".jsonl"))


def ready_for_two(folder, meta, doc, only=None):
    """Whether the second round of a document may begin: all its parts (of `only`, where the queue
    is limited to some) have the first behind them. On the way a claim of it that a finished one
    says in the same words is set aside. Two of the same round both go on, since either may yet be dropped:
    the sheets show them as close."""
    if not strict(meta):
        return True
    units = meta["docs"][doc]["units"]
    if not all(load(path_of(folder, "log", u, 1)) for u in units if only is None or u in only):
        return False
    done = {u: os.path.join(folder, "dups", u + ".2.jsonl") for u in units}
    todo = [u for u in units if not os.path.isfile(done[u])]
    todo = [u for u in todo if load(path_of(folder, "log", u, 1))]
    if not todo:
        return True
    there = held_of(folder, meta, doc)
    for u in todo:
        kept, gone = [], []
        for c in load(rpath(folder, 2, u)):
            twin = next((o for o in there if same_words(o["statement"], c["statement"])), None)
            if twin:
                gone.append(dict(c, **{"for": twin["id"], "twin": twin["statement"]}))
            else:
                kept.append(c)
        # the record first: stopped between the two, the claim is judged, not lost
        save(done[u], gone)
        if gone:
            save(rpath(folder, 2, u), kept)
    return True


def still_judged(folder, unit):
    """The claims of a unit that a later round has still to judge. Those of a settled round are
    finished, left out or stand rewritten in the next: the old wording says nothing any more."""
    for n in range(2, ROUNDS + 1):
        if not load(path_of(folder, "log", unit, n)):
            return load(rpath(folder, n, unit))
    return []


def close_to(folder, meta, doc, claims):
    """{claim: [close claims of the document, finished or still to be judged elsewhere]}. Never the
    superseded wording of a claim: beside it the new one looks like a repeat and is dropped."""
    others = {c["id"]: c for c in held_of(folder, meta, doc)}
    for u in meta["docs"][doc]["units"]:
        others.update((c["id"], c) for c in still_judged(folder, u))
    return {
        c["id"]: near(c["statement"], [o for i, o in others.items() if i != c["id"]])
        for c in claims
    }


def settle_unit(checker, folder, unit, n):
    """Settles round n of a unit. Returns its counts, or {"problems": [...]}: nothing is then
    written, and the reviewer is asked again. The log is written last: a round without its log
    is not settled, and is settled again from the same verdicts."""
    path = rpath(folder, n, unit)
    if not os.path.isfile(path):
        return {"problems": ["not checked yet"]}
    if n > 1 and not load(path_of(folder, "log", unit, n - 1)):
        return {"problems": ["round %d is not settled" % (n - 1)]}
    claims = load(path)
    problems, votes, new = [], {}, []
    # reviewer A reads every unit in round 1, also one in which nothing was written, but for a
    # part that holds references only
    closed = n == 1 and needs_no_reviewer(checker.meta, unit, claims)
    readers = ("A", "B") if any(gated(c) for c in claims) else ("A",)
    for which in () if closed else readers:
        votes[which], more, bad = verdicts(checker, folder, unit, n, which, claims)
        problems += ["%s: %s" % (which, b) for b in bad]
        new += more
    if problems:
        return {"problems": problems}
    again, final, left = [], [], []
    log = [{"unit": checker.meta["units"][unit].get("code"), "sheet": digest(claims)}]
    if closed:
        log[0]["closed"] = "references"
    for c, what, against in judge(claims, votes.get("A", {}), votes.get("B", {})):
        entry = {"id": c["id"], "kind": c["kind"], "what": what, "gated": gated(c)}
        if against:
            entry["why"] = [v["why"] for v in against]
        log.append(entry)
        if what == "ok":
            final.append(c)
        elif what == "drop":
            left.append(dict(as_line(c), why=against[0]["why"], round=n))
        elif n >= ROUNDS:
            left.append(dict(as_line(c), why="not settled: " + against[0]["why"], round=n))
        else:
            fixed, bad = checker.claim(unit, dict(as_line(c), **merged(against)))
            if bad:  # each fix passes alone, not together: the graver one
                fixed, _ = checker.claim(unit, dict(as_line(c), **against[0]["to"]))
            if gated(c):
                fixed["gate"] = True
            again.append(fixed)
    for line in new:
        if n >= ROUNDS:
            left.append(dict(line, why="found missing in the last round", round=n))
            continue
        claim, _ = checker.claim(unit, line)
        log.append({"id": claim["id"], "kind": claim["kind"], "what": "new"})
        again.append(claim)
    if n == 1:  # claims put back by hand, to be judged in round 2
        again += load(os.path.join(folder, "extra", unit + ".jsonl"))
    ids = {c["id"] for c in final}
    for k in range(1, n):
        ids |= {c["id"] for c in load(path_of(folder, "final", unit, k))}
    fresh = []
    for c in again:
        if c["id"] in ids:
            log.append({"id": c["id"], "kind": c["kind"], "what": "already there"})
        else:
            ids.add(c["id"])
            fresh.append(c)
    save(path_of(folder, "final", unit, n), final)
    save(path_of(folder, "left", unit, n), left)
    save(rpath(folder, n + 1, unit), fresh)
    save(path_of(folder, "log", unit, n), log)
    return {"final": len(final), "again": len(fresh), "left": len(left)}


# ---------------------------------------------------------------- commands


def pages_of_part(folder, unit):
    """({page: its lines} of a unit's text, [the notices on them]), without what stands before."""
    with open(os.path.join(folder, "in", unit + ".txt"), encoding="utf-8") as fh:
        text, _, notices = ("\n" + fh.read()).partition("\n" + NOTICES)
    found = re.split(r"\n---- PDF p\. (\d+)\n", text)
    pages = {int(p): x.strip() for p, x in zip(found[1::2], found[2::2])}
    return pages, notices.splitlines()[1:]


def with_pages(pages, notices, claims):
    """The lines at the end of a sheet that hold what its reviewer reads: each cited page whole,
    and `EDGE` words of its neighbours, where a sentence, table or list may go on."""
    cited = {int(c["locator"][3:]) for c in claims}
    lines = ["", SHEET_PAGES]
    for p in sorted(q for q in {x + d for x in cited for d in (-1, 0, 1)} if q in pages):
        words = pages[p].split()
        if p in cited or len(words) <= 2 * EDGE:
            lines += ["", PAGE % p, pages[p]]
            continue
        if p - 1 in cited:
            lines += ["", PAGE % p + ", its beginning", " ".join(words[:EDGE]) + " ..."]
        if p + 1 in cited:
            lines += ["", PAGE % p + ", its end", "... " + " ".join(words[-EDGE:])]
    return lines + (["", NOTICES] + notices if notices else [])


def sheet_alone(folder, unit, n, which):
    """Whether a reviewer reads the sheet in place of the part: the run asks for short rounds and
    this sheet holds its pages. One printed before the setting was switched on does not."""
    path = os.path.join(folder, "sheets", "%s.%d.%s.txt" % (unit, n, which))
    if n < 2 or not short_rounds(folder) or not os.path.isfile(path):
        return False
    with open(path, encoding="utf-8") as fh:
        return SHEET_PAGES in fh.read().splitlines()


def _sheets_args(p):
    p.add_argument("folder")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--docs", nargs="*", default=[])
    p.add_argument("--units", nargs="*", default=[])


def make_sheets(folder, n, docs=(), units=(), only=None):
    """Writes the sheets of round `n`; [{"unit", "claims", "twice"}] of those written. `only`: the
    units the queue is limited to, if it is."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    os.makedirs(os.path.join(folder, "sheets"), exist_ok=True)
    os.makedirs(os.path.join(folder, "rev"), exist_ok=True)
    out, asked, texts = [], questions_of(folder), {}
    short = n > 1 and short_rounds(folder)
    for name in names_of(folder, docs):
        done = os.path.join(folder, "dups", name + ".jsonl")
        if n == 1 and not os.path.isfile(done):
            continue
        if n > 1 and not ready_for_two(folder, meta, name, only):
            continue
        dups = load(done)
        for unit in meta["docs"][name]["units"]:
            claims = load(rpath(folder, n, unit))
            if (units and unit not in units) or (not claims and n > 1):
                continue
            if not os.path.isfile(rpath(folder, n, unit)):
                continue
            if n == 1 and needs_no_reviewer(meta, unit, claims):
                continue
            first, last = meta["units"][unit]["pages"][0], meta["units"][unit]["pages"][-1]
            also = [x["twin"] for x in dups if n == 1 and first <= x["page"] <= last]
            close = close_to(folder, meta, name, claims) if n > 1 and strict(meta) else {}
            b = sum(gated(c) for c in claims)
            if short and name not in texts:  # a neighbour may stand in the part before or after
                parts = {u: pages_of_part(folder, u) for u in meta["docs"][name]["units"]}
                texts[name] = {p: x for pages, _ in parts.values() for p, x in pages.items()}
            for which in ("A", "B") if b else ("A",):
                path = os.path.join(folder, "sheets", "%s.%d.%s.txt" % (unit, n, which))
                lines = sheet(claims, which, unit, n, also, asked, close).splitlines()
                if short:
                    mine = [c for c in claims if which == "A" or gated(c)]
                    lines += with_pages(texts[name], parts[unit][1], mine)
                write_lines(path, lines)
            out.append({"unit": unit, "claims": len(claims), "twice": b})
    return out


def _sheets(a):
    out = make_sheets(a.folder, a.round, a.docs, a.units)
    got = {"round": a.round, "units": len(out)}
    got.update({k: sum(o[k] for o in out) for k in ("claims", "twice")})
    print(json.dumps(got))
    return 0


def notes_on(checker, unit, claims, votes, new):
    """[what a script finds odd] in the claims a reviewer rewrote or added."""
    lines = [
        dict(as_line(claims[i - 1]), **v["to"]) for i, v in sorted(votes.items()) if v["v"] == "fix"
    ]
    out = []
    for line in lines + new:
        claim, _ = checker.claim(unit, line)
        out += ["%s: %s" % (begin(claim["statement"]), x) for x in checker.notes(unit, claim)]
    return out


def _verdicts_args(p):
    p.add_argument("folder")
    p.add_argument("units", nargs="+")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--reviewer", choices=["A", "B"], required=True)
    checking_args(p)


def _verdicts(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {"units": {}})
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    failing = 0
    for unit in a.units:
        if unit not in meta["units"]:
            print("%s: not a unit of this folder" % unit)
            return 2
        claims = load(rpath(a.folder, a.round, unit))
        checker = of(meta["units"][unit]["doc"])
        votes, new, bad = verdicts(checker, a.folder, unit, a.round, a.reviewer, claims, True)
        print("%s: %d verdicts, %d added, %d failing" % (unit, len(votes), len(new), len(bad)))
        for b in bad:
            print("  FAIL " + b)
        if not bad:
            for i, v in sorted(votes.items()):
                lost = not_there(checker, unit, claims[i - 1], v)
                if lost:
                    print("  note %d: not on the page named: %s" % (i, ", ".join(lost)))
            for note in notes_on(checker, unit, claims, votes, new):
                print("  note " + note)
        failing += len(bad)
    return 1 if failing else 0


def _settle_args(p):
    _sheets_args(p)
    checking_args(p)


def _settle(a):
    meta = read_json(os.path.join(a.folder, "meta.json"), {})
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    n, bad = collections.Counter(), {}
    for name in names_of(a.folder, a.docs):
        for unit in meta["docs"][name]["units"]:
            if a.units and unit not in a.units:
                continue
            if load(path_of(a.folder, "log", unit, a.round)):
                continue
            if a.round > 1 and not load(rpath(a.folder, a.round, unit)):
                continue
            with locked(os.path.join(run_of(a.folder), "settlelock")):  # `save` waits for it
                got = settle_unit(of(name), a.folder, unit, a.round)
            if "problems" in got:
                bad[unit] = got["problems"]
            else:
                n.update(got)
                n["units"] += 1
    print(json.dumps({"settled": dict(n), "problems": bad}, indent=1, ensure_ascii=False))
    return 1 if bad else 0


COMMANDS = {
    "sheets": (_sheets_args, _sheets, "what the reviewers of a round read"),
    "verdicts": (_verdicts_args, _verdicts, "a reviewer's check of its own files"),
    "settle": (_settle_args, _settle, "what becomes of each claim of a round"),
}
