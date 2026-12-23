#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole-guideline pass (owner, 2026-12-23): every guideline of the owner's library read
cover to cover, once, and every clinically useful fact written as a claim for the public claims
bank, each claim read against the text by a reviewer who did not write it, each dose, threshold
or gated figure by two who do not see each other. The procedure and the briefs are in
`docs/whole-guideline-pass.md`. It replaces the point-by-point pass (`passage_claims.py`, whose
library, copy test and duplicate score it uses) as the way claims are written.

Nothing here ships with the plugin, and nothing it reads or writes is ever committed here: the
inputs hold guideline text and stay in a work folder outside every repository. What it prints
holds ids, pages and counts, never a guideline's wording.

    python3 whole_claims.py units FOLDER --from-index DIR --bank BANK --sources sources.json
                            [--skip skip.json] [--docs TAG ...] [--words 6000]
        `skip.json` holds {tag: {"why"}} for a document left out and {tag: {"why", "pages":
        [[first, last]]}} for chapters left out. Cuts each document into units of whole pages
        and writes `in/<unit>.txt` (the source, the sub-topics whose decision points name it,
        the bank's claims of it, the end of the page before, the pages, the recommendation rows
        read from them), `ref/outline.txt` (every
        sub-topic), `ref/points.txt` (every decision point) and `meta.json`.

    python3 whole_claims.py check FOLDER --from-index DIR UNIT ...
        The reader's lines `out/<unit>.jsonl`, each {"point", "statement", "kind", "page"} and,
        where the statement does not name what it is about, "about": [terms]. Checks each as the
        bank will, tests it for runs of eight words shared with the document, and writes the
        full claims to `r1/<unit>.jsonl`. Exit 1 while a line fails.

    python3 whole_claims.py dedupe FOLDER --bank BANK [--docs ...]
        A guideline says a thing in its summary, its table and its text. Of claims of one
        document that surely say the same (same figures, signs and units, same words that turn a
        fact, no word of the shorter that the longer lacks) the fullest stays; the rest, and
        those the bank holds already, are set aside in `dups/<doc>.jsonl`. The document's units
        must all have been read.

    python3 whole_claims.py sheets FOLDER --round N [--docs ...]
        What the reviewers of round N read beside `in/<unit>.txt`: `sheets/<unit>.N.A.txt`, all
        claims to be judged; `sheets/<unit>.N.B.txt`, only those that wait for a signature.

    python3 whole_claims.py verdicts FOLDER --from-index DIR --round N --reviewer A|B UNIT ...
        A reviewer's check of its own files `rev/<unit>.N.<A or B>.jsonl`: a verdict on every
        claim it was given, and its rewritten and added claims by the reader's rules.

    python3 whole_claims.py settle FOLDER --from-index DIR --round N [--docs ...]
        Reads the verdicts `rev/<unit>.N.A.jsonl` and `.B.jsonl`. A claim every reviewer it
        needs calls right goes to `final/<unit>.jsonl`; one with a fault goes to round N+1 as
        the reviewer rewrote it, to be judged by others; one dropped is listed in `left/`. A fact
        a reviewer found missing enters round N+1 as a claim. After round 3 what is not settled
        is left out and listed.

    python3 whole_claims.py twins FOLDER --bank BANK [--docs ...]
        For each settled document `sheets/<doc>.T.txt`, the pairs of claims close in words but
        not surely one, for an agent to judge (`rev/<doc>.T.jsonl`); names the faults of the
        verdicts there are. `file` refuses a document whose pairs are not judged.

    python3 whole_claims.py report FOLDER
        Counts by document: units, read, written, faults by kind of fault, final, left out.

    python3 whole_claims.py unread FOLDER --from-index DIR --bank BANK [--sources sources.json]
        The library's documents that no live claim of the bank comes from (FOLDER is not read).

    python3 whole_claims.py file FOLDER --bank CLONE --date YYYY-MM-DD [--docs ...]
        Writes the final claims of finished documents (every unit settled) into a clone of the
        bank, each in its sub-topic's file. A document with a unit unsettled is refused.
        With --useful-first, only the claims a physician acts on: every recommendation, dose,
        threshold and test accuracy, and of the rest those an agent sorted as "bank"; the others
        go to `filed/<doc>.held.jsonl`, checked and ready. FOLDER/amend.jsonl, if there, holds
        an audit's corrections: {"id": "...", "to": {...}}, {"id": "...", "drop": true} or
        {"doc": "...", "new": {a whole claim}}.

    python3 whole_claims.py sort FOLDER [--docs ...]
        For each finished document, `sorting/<doc>.txt`: the claims of the other kinds. The
        agent's answers go in `rev/<doc>.S.jsonl`, {"id": "...", "v": "bank" or "hold"}.
"""

import argparse
import collections
import functools
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
import whole_twins as wt  # noqa: E402
from passage_common import (  # noqa: E402
    cf,
    ei,
    eight_words,
    grams,
    named_sources,
    read_json,
    write_json,
)

WHOLE = "whl-"  # the prefix of a claim of this pass: `select` of the old pass does not count it
WORDS = 6000  # words of a unit's own pages at most (one page may be over it alone)
BEFORE = 250  # words of the page before a unit, given for context
ROUNDS = 3
LINE_FIELDS = {"point", "statement", "kind", "page"}
LINE_OPTIONAL = {"about"}
# what a reviewer may call a fault; `kind`, `point` and `page` are labels, counted apart
FAULTS = ("figure", "sign", "strength", "population", "condition", "not_in_source", "unclear")
LABELS = ("kind", "point", "page")
DROPS = ("not_clinical", "duplicate", "not_in_source", "unreadable")
# words a repeated fact may add or lack; every other word must match (`same_fact`)
FILLER = frozenset(["a", "an", "the", "of", "in", "is", "are", "be", "been", "to", "for", "and"])
FILLER |= {"that", "this", "it", "its", "by", "as", "on"}
# words that turn a fact: strength, direction, condition, negation, time, who. Of two statements
# that say the same, both hold the same ones
TURNS = frozenset(
    re.findall(
        r"\w+",
        """not no never without avoid against neither nor cannot unless except only if when while
        until before after during within above below over under more less higher lower greater
        fewer least most up down increase decrease increased decreased raise lower raises lowers
        reduce reduces should may might can could must recommended suggested considered offer
        offered advised contraindicated insufficient first second men women pregnant children
        older younger""",
    )
)
UNITS = r"(?:mg|µg|mcg|micrograms?|ng|g|kg|units?|iu|miu|meq|mmol|µmol|mosm|ml|l|kcal|mmhg)"
AMOUNT = re.compile(r"\d\s?" + UNITS + r"\b", re.I)


def load(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def save(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(path + ".tmp", path)


def claim_id(point, statement):
    return WHOLE + hashlib.sha256(("%s|%s" % (point, statement)).encode("utf-8")).hexdigest()[:16]


def needs_two(claim):
    """Whether a claim is read by two reviewers: it waits for a signature, or it holds an amount
    or a compared figure under a kind that signing does not gate (a mislabel must not decide how
    often a figure is read)."""
    st = claim["statement"].replace("μ", "µ")
    return bool(
        cf().claim_needs_signature(claim) or AMOUNT.search(st) or cf().CLAIM_COMPARED.search(st)
    )


def gated(claim):
    """`gate` stays with a claim through its rounds, whatever a reviewer relabels it to."""
    return bool(claim.get("gate")) or needs_two(claim)


def path_of(folder, what, unit, n):
    return os.path.join(folder, what, "%s.%d.jsonl" % (unit, n))


# ---------------------------------------------------------------- units


def cut(pages, words=WORDS):
    """[[page numbers]] of a document's pages (from 1) in units of at most `words` words; a page
    with no text is left out; a page alone over the limit is a unit of its own."""
    out, now, n = [], [], 0
    for i, text in enumerate(pages, 1):
        w = pc.n_words(text)
        if not w:
            continue
        if now and n + w > words:
            out.append(now)
            now, n = [], 0
        now.append(i)
        n += w
    if now:
        # a short tail joins the unit before it
        if out and n < words * 0.2:
            out[-1] += now
        else:
            out.append(now)
    return out


def doc_rows(db_path, doc, every=False):
    """{page: ["number | strength | level | the recommendation"]} of a document; with `every`,
    each wording of a row on a line of its own (for the copy test)."""
    import sqlite3

    out = collections.defaultdict(list)
    db = sqlite3.connect(db_path)
    try:
        for page, number, strength, level, context, text, full in db.execute(
            "select page, number, strength, level, context, text, expanded from rows where doc=?"
            " order by page, rowid",
            (doc,),
        ):
            if every:
                out[page] += [x for x in (text, full, context) if x]
                continue
            bits = [number, strength, level and "level " + level, context]
            head = " | ".join(str(b) for b in bits if b)
            out[page].append(("[%s] " % head if head else "") + (full or text or ""))
    finally:
        db.close()
    return out


def subtopics(blueprint=None):
    """{sub-topic: (label, [decision])} of the blueprint, retired ones left out."""
    with open(ei().blueprint_path(blueprint), encoding="utf-8") as fh:
        data = json.load(fh)
    out = {}

    def walk(o):
        for k, v in o.items():
            if isinstance(v, dict):
                if isinstance(v.get("label"), str) and re.fullmatch(r"[A-Z]+-\d+[a-z]*", k):
                    kids = [x for x in v if re.fullmatch(r"[A-Z]+-\d+[a-z]+", x)]
                    if not kids and not v.get("retired"):
                        out[k] = (v["label"], [str(p) for p in v.get("points") or []])
                walk(v)

    walk(data)
    return out


def page_url(doc, page):
    """The address a claim from `page` cites: a file that holds several papers (`parts`, a list
    of {"from_page", "url"}) has one for each."""
    url = doc["url"]
    for part in sorted(doc.get("parts") or [], key=lambda p: p["from_page"]):
        if part["from_page"] <= page:
            url = part["url"]
    return url


def make_units(lib, folder, bank, sources, skip=(), tags=(), words=WORDS, blueprint=None):
    subs = subtopics(blueprint)
    os.makedirs(os.path.join(folder, "in"), exist_ok=True)
    os.makedirs(os.path.join(folder, "ref"), exist_ok=True)
    with open(os.path.join(folder, "ref", "outline.txt"), "w", encoding="utf-8") as fh:
        for s, (label, points) in sorted(subs.items()):
            fh.write("%s %s (%d points)\n" % (s, label, len(points)))
    with open(os.path.join(folder, "ref", "points.txt"), "w", encoding="utf-8") as fh:
        for s, (_, points) in sorted(subs.items()):
            for i, p in enumerate(points, 1):
                fh.write("%s#%d %s\n" % (s, i, pc.decision_text(p)))
    linked = collections.defaultdict(set)
    for s, (_, points) in subs.items():
        for p in points:
            for t in named_sources(p):
                linked[ei().tag_key(t)].add(s)
    held = collections.defaultdict(list)
    for c in bank:
        if c.get("standing") not in ("withdrawn", "lapsed"):
            held[ei().tag_key((c.get("source") or {}).get("title"))].append(c)
    meta = read_json(os.path.join(folder, "meta.json"), {"docs": {}, "units": {}})
    wanted = {ei().tag_key(t) for t in tags}
    refused, changed = [], []
    for doc, d in sorted(lib.docs.items()):
        tag = d["tag"]
        key = ei().tag_key(tag)
        if (wanted and key not in wanted) or (tag in skip and not skip[tag].get("pages")):
            continue
        src = sources.get(tag) or {}
        urls = [src.get("url")] + [p["url"] for p in src.get("parts") or []]
        if not all(pc.url_ok(u) for u in urls):
            refused.append(tag)
            continue
        source = {k: src.get(k) for k in ("title", "body", "year")}
        keys = {key, ei().tag_key(source["title"])}
        name = "D%03d" % doc
        pages = lib.pages(doc)
        rows = doc_rows(lib.db_path, doc)
        near = sorted(set().union(*(linked[k] for k in keys)))
        old = [c for k in sorted(keys) for c in held.get(k, [])]
        out = set()
        for first, last in (skip.get(tag) or {}).get("pages") or []:
            out |= set(range(first, last + 1))
        parts = cut(["" if i in out else p for i, p in enumerate(pages, 1)], words)
        meta["docs"][name] = {
            "tag": tag,
            "source": source,
            "url": src["url"],
            "parts": src.get("parts") or [],
            "pages": len(pages),
            "points": sum(len(subs[s][1]) for s in near),
            "bank": len(old),
            "units": ["%s-%02d" % (name, i) for i in range(1, len(parts) + 1)],
        }
        for i, nums in enumerate(parts, 1):
            unit = "%s-%02d" % (name, i)
            text = ["UNIT %s of %d | %s" % (unit, len(parts), tag)]
            text.append("\nSUB-TOPICS WHOSE DECISION POINTS NAME THIS GUIDELINE")
            for s in near:
                text.append("%s %s" % (s, subs[s][0]))
                text += ["  #%d %s" % (n, pc.decision_text(p)) for n, p in enumerate(subs[s][1], 1)]
            mine = [c for c in old if (re.match(r"p\. (\d+)", c.get("locator") or "") or [0, 0])[1]]
            span = [
                c
                for c in mine
                if nums[0] - 1 <= int(re.match(r"p\. (\d+)", c["locator"]).group(1)) <= nums[-1] + 1
            ]
            text.append("\nALREADY IN THE BANK FROM THESE PAGES (do not write again)")
            text += ["- [%s] %s" % (c["point"], c["statement"]) for c in span] or ["- none"]
            prev = [p for p in range(1, nums[0]) if pages[p - 1].strip()]
            if prev:
                tail = " ".join(pages[prev[-1] - 1].split()[-BEFORE:])
                text.append("\n---- END OF THE PAGE BEFORE (context only; write nothing from it)")
                text.append(tail)
            for p in nums:
                text.append("\n---- PDF p. %d" % p)
                text.append(pages[p - 1])
                if rows.get(p):
                    text.append(
                        "-- recommendations of p. %d as read by the index (the page decides)" % p
                    )
                    text += ["* " + r for r in rows[p]]
            body = "\n".join(text) + "\n"
            code = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
            was = (meta["units"].get(unit) or {}).get("code")
            if was and was != code and os.path.isfile(rpath(folder, 1, unit)):
                changed.append(unit)
                continue
            with open(os.path.join(folder, "in", unit + ".txt"), "w", encoding="utf-8") as fh:
                fh.write(body)
            meta["units"][unit] = {
                "code": code,
                "doc": name,
                "pages": nums,
                "words": sum(pc.n_words(pages[p - 1]) for p in nums),
                "rows": sum(len(rows.get(p, ())) for p in nums),
            }
    if changed:
        raise SystemExit(
            "already read, and its text is now another: %s. Use a new folder." % ", ".join(changed)
        )
    write_json(os.path.join(folder, "meta.json"), meta)
    return meta, refused


# ---------------------------------------------------------------- a line into a claim


class Checker:
    """Turns the light lines of a reader or reviewer into the bank's claims, or says why not."""

    def __init__(self, lib, folder, date, blueprint=None):
        self.lib, self.date = lib, date
        self.meta = read_json(os.path.join(folder, "meta.json"), {})
        self.points = set()
        for s, (_, points) in subtopics(blueprint).items():
            self.points.add(s)
            self.points |= {"%s#%d" % (s, i) for i in range(1, len(points) + 1)}
        self._grams = {}

    def grams(self, name):
        if name not in self._grams:
            doc = int(name[1:])
            text = "\n".join(self.lib.pages(doc))
            for lines in doc_rows(self.lib.db_path, doc, every=True).values():
                text += "\n" + "\n".join(lines)
            self._grams = {name: grams(eight_words(text))}  # one document at a time in memory
        return self._grams[name]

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
            "url": page_url(doc, page if type(page) is int else 1),
            "locator": "p. %s" % page,
            "standing": "checked",
            "origin": "library",
            "checked": self.date,
        }
        bad += ["the bank refuses it: " + p for p in cf().claim_problems(claim, submission=True)]
        words = eight_words(st)
        own = self.grams(name)
        at = [i + 1 for i in range(len(words) - 7) if tuple(words[i : i + 8]) in own]
        if at:
            bad.append("eight words in a row from the guideline, from word %s: rephrase" % at)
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
            if pc.kind_flag(claim) or (
                claim["kind"] != "dose" and AMOUNT.search(claim["statement"])
            ):
                notes.append((n, "a figure under `%s`: dose or threshold?" % claim["kind"]))
            good.append((n, claim))
    return [c for _, c in good], bad, notes


# ---------------------------------------------------------------- the same thing said twice


def words_of(text):
    """The words of a statement as `same_fact` compares them: a figure and its unit are one word,
    a sign is a word, a plural is its singular."""
    t = (text or "").lower().replace("μ", "µ")
    t = re.sub(r"(\d)\s?(" + UNITS + r")\b", r"\1\2", t)
    out = re.findall(r">=|<=|[≥≤<>±=~×/%]|[^\W_]+(?:[.,]\d+[^\W\d_]*)*", t)
    return [w[:-1] if len(w) > 4 and re.search(r"[^su\d]s$", w) else w for w in out]


@functools.lru_cache(maxsize=20000)
def compared(statement):
    """(figures, signs and units in order; the words that turn a fact; every other word)."""
    words = words_of(statement)
    exact = tuple(w for w in words if re.search(r"[\d≥≤<>±=~×/%]", w))
    return exact, frozenset(TURNS & set(words)), frozenset(words) - FILLER


def same_fact(a, b):
    """Whether two statements of one document so surely say the same that one may go: the same
    figures, signs and units in the same order, the same words that turn a fact, and every other
    word of the shorter in the longer. Where in doubt they are two facts."""
    a, b = compared(a), compared(b)
    return a[:2] == b[:2] and bool(a[2] and b[2]) and (a[2] <= b[2] or b[2] <= a[2])


def dedupe(claims, bank):
    """(kept, [(claim, the one that stays)]): `claims` of one document, in page order."""
    order = sorted(claims, key=lambda c: (-len(c["statement"]), c["id"]))
    kept, out = [], []
    for c in order:
        twin = next((k for k in bank if same_fact(c["statement"], k["statement"])), None)
        twin = twin or next((k for k in kept if same_fact(c["statement"], k["statement"])), None)
        if twin:
            out.append((c, twin))
        else:
            kept.append(c)
    keep = {c["id"] for c in kept}
    return [c for c in claims if c["id"] in keep], out


# ---------------------------------------------------------------- review


def rpath(folder, n, unit):
    return os.path.join(folder, "r%d" % n, unit + ".jsonl")


def digest(claims):
    return hashlib.sha256(
        "\n".join(c["id"] + "|" + c["kind"] + "|" + c["locator"] for c in claims).encode("utf-8")
    ).hexdigest()[:12]


def sheet(claims, which, unit, n, also=()):
    lines = ["UNIT %s | round %d | reviewer %s | sheet %s" % (unit, n, which, digest(claims)), ""]
    for i, c in enumerate(claims, 1):
        if which == "B" and not gated(c):
            continue
        page = c["locator"][3:]
        lines.append("%d. [%s | %s | p. %s] %s" % (i, c["point"], c["kind"], page, c["statement"]))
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


def as_line(claim):
    line = {
        "point": claim["point"],
        "statement": claim["statement"],
        "kind": claim["kind"],
        "page": int(claim["locator"][3:]),
    }
    if claim.get("about"):
        line["about"] = claim["about"]
    return line


def verdicts(checker, folder, unit, n, which, claims):
    """`read_votes`, and what is wrong with the reviewer's own rewritten and added claims."""
    path = os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))
    if not os.path.isfile(path):
        return {}, [], ["no verdicts of reviewer %s" % which]
    votes, new, bad = read_votes(path, claims, which)
    if bad:
        return votes, new, bad
    for i, v in votes.items():
        if v["v"] == "fix":
            why = checker.claim(unit, dict(as_line(claims[i - 1]), **v["to"]))[1]
            bad += ["%d: %s" % (i, "; ".join(why))] if why else []
    for k, line in enumerate(new, 1):
        why = checker.claim(unit, line)[1]
        bad += ["added fact %d: %s" % (k, "; ".join(why))] if why else []
    return votes, new, bad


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
    # reviewer A reads every unit in round 1, also one in which nothing was written
    for which in ("A", "B") if any(gated(c) for c in claims) else ("A",):
        votes[which], more, bad = verdicts(checker, folder, unit, n, which, claims)
        problems += ["%s: %s" % (which, b) for b in bad]
        new += more
    if problems:
        return {"problems": problems}
    again, final, left = [], [], []
    log = [{"unit": checker.meta["units"][unit].get("code"), "sheet": digest(claims)}]
    for c, what, against in judge(claims, votes["A"], votes.get("B", {})):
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


def settled(folder, unit, code):
    """Whether nothing of a unit is still to be judged. `code`: the unit's text as `meta.json`
    has it; a round settled on another text does not count."""
    for n in range(1, ROUNDS + 1):
        log = load(path_of(folder, "log", unit, n))
        if not log or log[0].get("unit") != code:
            return False
        if not os.path.isfile(rpath(folder, n + 1, unit)):
            return False
        if not load(rpath(folder, n + 1, unit)):
            return True
    return True


def finals(folder, unit):
    """The claims that the logs of a unit's settled rounds call right."""
    out = {}
    for n in range(1, ROUNDS + 1):
        log = load(path_of(folder, "log", unit, n))
        right = {e.get("id") for e in log if e.get("what") == "ok"}
        for c in load(path_of(folder, "final", unit, n)):
            if c["id"] in right:
                out[c["id"]] = c
    return list(out.values())


def of_document(claims, d):
    """The live claims of the bank that come from a document."""
    key = ei().tag_key(d["source"]["title"])
    return [
        c
        for c in claims
        if ei().tag_key((c.get("source") or {}).get("title")) == key
        and c.get("standing") not in ("withdrawn", "lapsed")
    ]


def twins(folder, doc, meta, bank):
    """The close pairs of a settled document (`whole_twins.py`); none with a claim of its own
    that the bank holds already, so that filing twice asks nothing new."""
    d = meta["docs"][doc]
    claims = [c for u in d["units"] for c in finals(folder, u)]
    ids = {c["id"] for c in claims}
    filed = {c["id"] for c in bank} & ids
    old = [c for c in of_document(bank, d) if c["id"] not in ids]
    new = [] if filed else claims
    return wt.pairs_of(new, old, lambda st: set(words_of(st)) - FILLER)


# ---------------------------------------------------------------- report and filing


def report(folder):
    meta = read_json(os.path.join(folder, "meta.json"), {})
    docs, total = {}, collections.Counter()
    why, kinds, first = collections.Counter(), collections.Counter(), collections.Counter()
    soft = set(LABELS + ("duplicate", "not_clinical"))
    for doc, d in sorted(meta["docs"].items()):
        n = collections.Counter(units=len(d["units"]))
        for unit in d["units"]:
            n["read"] += os.path.isfile(rpath(folder, 1, unit))
            n["written"] += len(load(rpath(folder, 1, unit)))
            n["settled"] += settled(folder, unit, meta["units"][unit]["code"])
            n["final"] += len(finals(folder, unit))
            for r in range(1, ROUNDS + 1):
                n["left"] += len(load(path_of(folder, "left", unit, r)))
                for e in load(path_of(folder, "log", unit, r))[1:]:
                    first["found missing"] += e["what"] == "new"
                    if r > 1 or e["what"] not in ("ok", "fix", "drop"):
                        continue
                    first["judged"] += 1
                    kinds[e["kind"]] += 1
                    if e["what"] != "ok":
                        first["labels" if set(e["why"]) <= soft else "faults"] += 1
                        why.update("%s: %s" % (e["kind"], x) for x in e["why"])
        n["dups"] = len(load(os.path.join(folder, "dups", doc + ".jsonl")))
        docs[d["tag"]] = dict(n)
        total.update(n)
    rate = round(100.0 * first["faults"] / first["judged"], 2) if first["judged"] else None
    return {
        "total": dict(total),
        "round_1": dict(first, fault_rate_percent=rate),
        "judged_by_kind": dict(kinds),
        "why": dict(why.most_common()),
        "docs": docs,
    }


def unread(lib, bank, sources):
    """The library's documents that no live claim of the bank comes from."""
    held = {
        ei().tag_key((c.get("source") or {}).get("title"))
        for c in bank
        if c.get("standing") not in ("withdrawn", "lapsed")
    }
    out = []
    for d in lib.docs.values():
        names = {d["tag"], (sources.get(d["tag"]) or {}).get("title") or d["tag"]}
        if not held & {ei().tag_key(t) for t in names}:
            out.append(d["tag"])
    return sorted(out)


USEFUL_KINDS = ("recommendation", "dose", "threshold", "test_accuracy")


def to_sort(claims):
    return [c for c in claims if c["kind"] not in USEFUL_KINDS]


def sorted_out(path, claims):
    """({ids to hold}, [problems]) of the answers in `path` on the claims that need one."""
    need = {c["id"] for c in to_sort(claims)}
    if not need:
        return set(), []
    try:
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
    except OSError:
        return set(), ["not sorted"]
    except ValueError as e:
        return set(), ["not JSON lines: %s" % e]
    got, bad = {}, []
    for at, r in enumerate(rows, 1):
        if not isinstance(r, dict) or r.get("v") not in ("bank", "hold"):
            bad.append("line %d: v must be bank or hold" % at)
        elif not isinstance(r.get("id"), str) or r["id"] in got:
            bad.append("line %d: no id, or a second answer on it" % at)
        else:
            got[r["id"]] = r["v"]
    gone = sorted(need - set(got))
    if gone and not bad:
        bad.append("no answer on %s" % ", ".join(gone))
    return {i for i in need if got.get(i) == "hold"}, bad


def file_claims(folder, bank, names, date, useful_first=False):
    """Writes the final claims of `names` into a clone of the bank. Returns (counts, refused).
    `filed/<doc>.jsonl` lists the claims not written because the bank or the batch says the
    same."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    held = pc.bank_claims(bank)
    ids = {c["id"] for c in held}
    by_sub, refused, n = collections.defaultdict(list), {}, collections.Counter()
    # an audit's corrections, read by a second reader: applied as the claims are written, since
    # the judged pairs answer to the statements as they were
    amend = load(os.path.join(folder, "amend.jsonl"))
    more = [r for r in amend if "new" in r]
    amend = {r["id"]: r for r in amend if "id" in r}
    for doc in names:
        d = meta["docs"][doc]
        open_units = [u for u in d["units"] if not settled(folder, u, meta["units"][u]["code"])]
        if open_units:
            refused[d["tag"]] = open_units
            continue
        claims = [c for u in d["units"] for c in finals(folder, u)]
        pairs = twins(folder, doc, meta, held)
        out, bad = wt.votes(os.path.join(folder, "rev", doc + ".T.jsonl"), pairs)
        if bad:
            refused[d["tag"]] = ["pairs: " + b for b in bad]
            continue
        hold = set()
        if useful_first:
            hold, bad = sorted_out(os.path.join(folder, "rev", doc + ".S.jsonl"), claims)
            if bad:
                refused[d["tag"]] = ["sorting: " + b for b in bad]
                continue
        n["twins"] += len(out)
        kept, twice = dedupe([c for c in claims if c["id"] not in out], of_document(held, d))
        kept = [c for c in kept if not amend.get(c["id"], {}).get("drop")]
        kept = [dict(c, **amend.get(c["id"], {}).get("to", {})) for c in kept]
        kept += [r["new"] for r in more if r["doc"] == doc]
        if useful_first:
            hold |= {r["new"]["id"] for r in more if r["new"]["kind"] not in USEFUL_KINDS}
        n["twice"] += len(twice)
        # a claim that stands in for one a physician acts on is not held back
        stands = [(c, o) if o["id"] in out else (o, c) for c, o, _ in pairs]
        stands = [(k["id"], g) for k, g in stands if g["id"] in out]
        stands += [(k["id"], g) for g, k in twice]
        hold -= {k for k, g in stands if g["id"] not in hold}
        save(
            os.path.join(folder, "filed", doc + ".held.jsonl"),
            [c for c in kept if c["id"] in hold],
        )
        said = [{"id": c["id"], "twin": k["id"]} for c, k in twice]
        save(os.path.join(folder, "filed", doc + ".jsonl"), said)
        for c in kept:
            if c["id"] in ids:
                n["held"] += 1
                continue
            if c["id"] in hold:
                n["for_later"] += 1
                continue
            ids.add(c["id"])
            c = dict(c, checked=date)
            c.pop("gate", None)
            c.pop("about", None)
            by_sub[c["point"].split("#")[0]].append(c)
            n["claims"] += 1
        n["documents"] += 1
    for sub, claims in sorted(by_sub.items()):
        path = os.path.join(bank, "claims", sub.split("-")[0], sub + ".jsonl")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text if not text or text.endswith("\n") else text + "\n")
            for c in sorted(claims, key=lambda c: (c["point"], c["source"]["title"], c["id"])):
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    n["files"] = len(by_sub)
    return dict(n), refused


# ---------------------------------------------------------------- command line


def names_of(folder, tags):
    meta = read_json(os.path.join(folder, "meta.json"), {})
    if not tags:
        return sorted(meta["docs"])
    keys = {ei().tag_key(t) for t in tags}
    got = [n for n, d in meta["docs"].items() if n in tags or ei().tag_key(d["tag"]) in keys]
    if len(got) != len(set(tags)):
        raise SystemExit("not all of these are documents of the folder: %s" % ", ".join(tags))
    return sorted(got)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in (
        "units",
        "check",
        "dedupe",
        "sheets",
        "verdicts",
        "settle",
        "report",
        "unread",
        "twins",
        "sort",
        "file",
    ):
        p = sub.add_parser(name)
        p.add_argument("folder")
        if name in ("units", "check", "verdicts", "settle", "unread"):
            p.add_argument("--from-index", required=True)
            p.add_argument("--blueprint")
        if name in ("units", "dedupe", "unread", "twins", "file"):
            p.add_argument("--bank", required=True)
        if name in ("check", "verdicts"):
            p.add_argument("units", nargs="+")
        elif name not in ("report", "unread"):
            p.add_argument("--docs", nargs="*", default=[])
        if name in ("sheets", "settle", "verdicts"):
            p.add_argument("--round", type=int, required=True)
        if name == "verdicts":
            p.add_argument("--reviewer", choices=["A", "B"], required=True)
        if name in ("sheets", "settle"):
            p.add_argument("--units", nargs="*", default=[])
        if name in ("check", "verdicts", "settle", "file"):
            p.add_argument("--date", type=pc.day_arg, default=pc.today())
        if name == "file":
            p.add_argument("--useful-first", action="store_true")
        if name == "units":
            p.add_argument("--skip")
            p.add_argument("--words", type=int, default=WORDS)
        if name in ("units", "unread"):
            p.add_argument("--sources", required=name == "units")
    a = ap.parse_args(argv)
    folder = a.folder

    if a.cmd == "units":
        lib = pc.Library(a.from_index, from_index=True)
        meta, refused = make_units(
            lib,
            folder,
            pc.bank_claims(a.bank),
            read_json(a.sources, {}),
            read_json(a.skip, {}) if a.skip else {},
            a.docs,
            a.words,
            a.blueprint,
        )
        print(
            json.dumps(
                {
                    "documents": len(meta["docs"]),
                    "units": len(meta["units"]),
                    "words": sum(u["words"] for u in meta["units"].values()),
                    "no_address": refused,
                },
                ensure_ascii=False,
            )
        )
        return 0
    if a.cmd == "check":
        lib = pc.Library(a.from_index, from_index=True)
        checker = Checker(lib, folder, a.date, a.blueprint)
        failing = 0
        for unit in a.units:
            if unit not in checker.meta.get("units", {}):
                print("%s: not a unit of this folder" % unit)
                return 2
            if load(path_of(folder, "log", unit, 1)):
                print("%s: already reviewed, so not read again" % unit)
                return 2
            good, bad, notes = check_unit(checker, folder, unit)
            for n, problems in bad:
                print("%s line %d FAIL: %s" % (unit, n, "; ".join(problems)))
            for n, note in notes:
                print("%s line %d note: %s" % (unit, n, note))
            print("%s: %d right, %d failing" % (unit, len(good or []), len(bad)))
            failing += len(bad)
            if not bad:
                save(rpath(folder, 1, unit), good)
        return 1 if failing else 0
    if a.cmd == "verdicts":
        lib = pc.Library(a.from_index, from_index=True)
        checker = Checker(lib, folder, a.date, a.blueprint)
        failing = 0
        for unit in a.units:
            claims = load(rpath(folder, a.round, unit))
            votes, new, bad = verdicts(checker, folder, unit, a.round, a.reviewer, claims)
            print("%s: %d verdicts, %d added, %d failing" % (unit, len(votes), len(new), len(bad)))
            for b in bad:
                print("  FAIL " + b)
            failing += len(bad)
        return 1 if failing else 0
    if a.cmd == "unread":
        lib = pc.Library(a.from_index, from_index=True)
        found = unread(lib, pc.bank_claims(a.bank), read_json(a.sources, {}) if a.sources else {})
        print(json.dumps({"count": len(found), "documents": found}, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "report":
        print(json.dumps(report(folder), indent=1, ensure_ascii=False))
        return 0

    names = names_of(folder, a.docs)
    meta = read_json(os.path.join(folder, "meta.json"), {})
    if a.cmd == "sort":
        n = collections.Counter()
        for name in names:
            d = meta["docs"][name]
            if not all(settled(folder, u, meta["units"][u]["code"]) for u in d["units"]):
                n["not ready"] += 1
                continue
            rows = to_sort([c for u in d["units"] for c in finals(folder, u)])
            path = os.path.join(folder, "sorting", name + ".txt")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("DOCUMENT %s | %d claims\n\n" % (d["tag"], len(rows)))
                for c in rows:
                    fh.write("%s [%s | %s] %s\n" % (c["id"], c["point"], c["kind"], c["statement"]))
            n["documents"] += 1
            n["claims"] += len(rows)
        print(json.dumps(dict(n)))
        return 0
    if a.cmd == "dedupe":
        bank = [
            c for c in pc.bank_claims(a.bank) if c.get("standing") not in ("withdrawn", "lapsed")
        ]
        n = collections.Counter()
        for name in names:
            d = meta["docs"][name]
            done = os.path.join(folder, "dups", name + ".jsonl")
            if os.path.isfile(done) or not all(
                os.path.isfile(rpath(folder, 1, u)) for u in d["units"]
            ):
                n["not ready or done"] += 1
                continue
            key = ei().tag_key(d["source"]["title"])
            old = [c for c in bank if ei().tag_key((c.get("source") or {}).get("title")) == key]
            where = {u: load(rpath(folder, 1, u)) for u in d["units"]}
            kept, twice = dedupe([c for u in d["units"] for c in where[u]], old)
            keep = {c["id"] for c in kept}
            seen = set()
            for u in d["units"]:
                rows = [c for c in where[u] if c["id"] in keep and c["id"] not in seen]
                seen |= {c["id"] for c in rows}
                save(rpath(folder, 1, u), rows)
            save(
                done,
                [
                    {
                        "id": c["id"],
                        "statement": c["statement"],
                        "twin": k["statement"],
                        "page": int(c["locator"][3:]),
                    }
                    for c, k in twice
                ],
            )
            n["documents"] += 1
            n["set aside"] += len(twice)
            n["kept"] += len(kept)
        print(json.dumps(dict(n)))
        return 0
    if a.cmd == "twins":
        os.makedirs(os.path.join(folder, "sheets"), exist_ok=True)
        bank, n, bad = pc.bank_claims(a.bank), collections.Counter(), {}
        for doc in names:
            units = meta["docs"][doc]["units"]
            if not all(settled(folder, u, meta["units"][u]["code"]) for u in units):
                continue
            pairs = twins(folder, doc, meta, bank)
            with open(os.path.join(folder, "sheets", doc + ".T.txt"), "w", encoding="utf-8") as fh:
                fh.write(wt.sheet(doc, pairs))
            n["documents"] += 1
            n["pairs"] += len(pairs)
            path = os.path.join(folder, "rev", doc + ".T.jsonl")
            if os.path.isfile(path):
                problems = wt.votes(path, pairs)[1]
                if problems:
                    bad[doc] = problems
        print(json.dumps(dict(n, problems=bad)))
        return 1 if bad else 0
    if a.cmd == "sheets":
        os.makedirs(os.path.join(folder, "sheets"), exist_ok=True)
        os.makedirs(os.path.join(folder, "rev"), exist_ok=True)
        out = []
        for name in names:
            d = meta["docs"][name]
            if a.round == 1 and not os.path.isfile(os.path.join(folder, "dups", name + ".jsonl")):
                continue
            dups = load(os.path.join(folder, "dups", name + ".jsonl"))
            for unit in d["units"]:
                claims = load(rpath(folder, a.round, unit))
                if (a.units and unit not in a.units) or (not claims and a.round > 1):
                    continue
                if not os.path.isfile(rpath(folder, a.round, unit)):
                    continue
                first, last = meta["units"][unit]["pages"][0], meta["units"][unit]["pages"][-1]
                also = [x["twin"] for x in dups if first <= x["page"] <= last]
                if a.round > 1:
                    also = []
                b = sum(gated(c) for c in claims)
                for which in ("A", "B") if b else ("A",):
                    p = os.path.join(folder, "sheets", "%s.%d.%s.txt" % (unit, a.round, which))
                    with open(p, "w", encoding="utf-8") as fh:
                        fh.write(sheet(claims, which, unit, a.round, also))
                out.append({"unit": unit, "claims": len(claims), "twice": b})
        print(
            json.dumps(
                {
                    "round": a.round,
                    "units": len(out),
                    "claims": sum(o["claims"] for o in out),
                    "twice": sum(o["twice"] for o in out),
                }
            )
        )
        return 0
    if a.cmd == "settle":
        lib = pc.Library(a.from_index, from_index=True)
        checker = Checker(lib, folder, a.date, a.blueprint)
        n, bad = collections.Counter(), {}
        for name in names:
            for unit in meta["docs"][name]["units"]:
                if a.units and unit not in a.units:
                    continue
                if load(path_of(folder, "log", unit, a.round)):
                    continue
                if a.round > 1 and not load(rpath(folder, a.round, unit)):
                    continue
                got = settle_unit(checker, folder, unit, a.round)
                if "problems" in got:
                    bad[unit] = got["problems"]
                else:
                    n.update(got)
                    n["units"] += 1
        print(json.dumps({"settled": dict(n), "problems": bad}, indent=1, ensure_ascii=False))
        return 1 if bad else 0
    done, refused = file_claims(folder, a.bank, names, a.date, a.useful_first)
    print(json.dumps({"filed": done, "refused": refused}, indent=1, ensure_ascii=False))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
