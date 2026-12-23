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
        document that say the same (same figures, same negations, nearly the same words) the
        fullest stays; the rest, and those the bank holds already, are set aside in
        `dups/<doc>.jsonl`. The document's units must all have been read.

    python3 whole_claims.py sheets FOLDER --round N [--docs ...]
        What the reviewers of round N read beside `in/<unit>.txt`: `sheets/<unit>.N.A.txt`, all
        claims to be judged; `sheets/<unit>.N.B.txt`, only those that wait for a signature.

    python3 whole_claims.py settle FOLDER --from-index DIR --round N [--docs ...]
        Reads the verdicts `rev/<unit>.N.A.jsonl` and `.B.jsonl`. A claim every reviewer it
        needs calls right goes to `final/<unit>.jsonl`; one with a fault goes to round N+1 as
        the reviewer rewrote it, to be judged by others; one dropped is listed in `left/`. A fact
        a reviewer found missing enters round N+1 as a claim. After round 3 what is not settled
        is left out and listed.

    python3 whole_claims.py report FOLDER
        Counts by document: units, read, written, faults by kind of fault, final, left out.

    python3 whole_claims.py file FOLDER --bank CLONE --date YYYY-MM-DD [--subjects FILE] [--docs ...]
        Writes the final claims of finished documents (every unit settled) into a clone of the
        bank, each in its sub-topic's file. A document with a unit unsettled is refused.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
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
SAME, CLOSE = 0.88, 0.72
# what a reviewer may call a fault; `kind`, `point` and `page` are labels, counted apart
FAULTS = ("figure", "sign", "strength", "population", "condition", "not_in_source", "unclear")
LABELS = ("kind", "point", "page")
DROPS = ("not_clinical", "duplicate", "not_in_source", "unreadable")
NEGATION = frozenset(
    ["not", "no", "never", "without", "avoid", "against", "neither", "nor", "cannot"]
    + ["contraindicated", "insufficient"]
)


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


def gated(claim):
    """Whether a claim is read by two reviewers: it waits for a signature."""
    return bool(cf().claim_needs_signature(claim))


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


def doc_rows(db_path, doc):
    """{page: ["number | strength | level | the recommendation"]} of a document."""
    import sqlite3

    out = collections.defaultdict(list)
    db = sqlite3.connect(db_path)
    try:
        for page, number, strength, level, context, text, full in db.execute(
            "select page, number, strength, level, context, text, expanded from rows where doc=?"
            " order by page, rowid",
            (doc,),
        ):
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
    refused = []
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
            with open(os.path.join(folder, "in", unit + ".txt"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(text) + "\n")
            meta["units"][unit] = {
                "doc": name,
                "pages": nums,
                "words": sum(pc.n_words(pages[p - 1]) for p in nums),
                "rows": sum(len(rows.get(p, ())) for p in nums),
            }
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
            text = "\n".join(self.lib.pages(int(name[1:])))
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
        if not isinstance(page, int) or not 1 <= page <= doc["pages"]:
            bad.append("page must be a page number of the document")
        elif (
            not self.meta["units"][unit]["pages"][0]
            <= page
            <= self.meta["units"][unit]["pages"][-1]
        ):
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
            "url": page_url(doc, page if isinstance(page, int) else 1),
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
            if problems:
                bad.append((n, problems))
                continue
            seen.add(claim["id"])
            if pc.kind_flag(claim):
                notes.append((n, "a figure under `%s`: dose or threshold?" % claim["kind"]))
            good.append(claim)
    return good, bad, notes


# ---------------------------------------------------------------- the same thing said twice


def figures(text):
    return collections.Counter(re.findall(r"\d+(?:[.,]\d+)?", text or ""))


def negations(text):
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if w in NEGATION}


def same_fact(a, b):
    """Whether two statements of one document say the same: the same figures, the same
    negations, and nearly the same words. A figure or a negation more or less is another fact."""
    if set(figures(a)) != set(figures(b)) or negations(a) != negations(b):
        return False
    return pc.dup_score(a, b) >= SAME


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
    """What becomes of each claim: [(claim, "ok"|"fix"|"drop"|"wait", vote)]."""
    out = []
    for i, c in enumerate(claims, 1):
        votes = [votes_a.get(i)] + ([votes_b.get(i)] if gated(c) else [])
        if any(v is None for v in votes):
            out.append((c, "wait", None))
            continue
        drop = next((v for v in votes if v["v"] == "drop"), None)
        fix = next((v for v in votes if v["v"] == "fix"), None)
        if drop:
            out.append((c, "drop", drop))
        elif fix:
            out.append((c, "fix", fix))
        else:
            out.append((c, "ok", None))
    return out


def read_votes(path, claims, which):
    """({n: vote}, [missing facts], [problems]) of a reviewer's file."""
    votes, new, bad = {}, [], []
    rows = []
    try:
        rows = load(path)
    except ValueError as e:
        bad.append("not JSON lines: %s" % e)
    if rows and rows[0].get("sheet") not in (None, digest(claims)):
        bad.append("made for another version of the sheet")
        return {}, [], bad
    for r in rows:
        if "sheet" in r:
            continue
        if "new" in r:
            new.append(r["new"])
            continue
        n, v = r.get("n"), r.get("v")
        if not isinstance(n, int) or not 1 <= n <= len(claims):
            bad.append("no claim %r" % n)
        elif v not in ("ok", "fix", "drop"):
            bad.append("%d: v must be ok, fix or drop" % n)
        elif v == "fix" and r.get("why") not in FAULTS + LABELS:
            bad.append("%d: why must be one of %s" % (n, ", ".join(FAULTS + LABELS)))
        elif v == "fix" and not isinstance(r.get("to"), dict):
            bad.append('%d: a fix gives the changed fields in "to"' % n)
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


def settle_unit(checker, folder, unit, n):
    """Settles round n of a unit. Returns its counts, or {"problems": [...]}: nothing is then
    written, and the reviewer is asked again."""
    path = rpath(folder, n, unit)
    if not os.path.isfile(path):
        return {"problems": ["not checked yet (no %s)" % path]}
    claims = load(path)
    needs_b = any(gated(c) for c in claims)
    problems, votes, new = [], {}, []
    for which in ("A", "B") if needs_b else ("A",):
        p = os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))
        if claims and not os.path.isfile(p):
            problems.append("no verdicts of reviewer %s" % which)
            continue
        votes[which], more, bad = read_votes(p, claims, which)
        problems += ["%s: %s" % (which, b) for b in bad]
        new += more
    again, final, left, log = [], [], [], []
    for c, what, vote in judge(claims, votes.get("A", {}), votes.get("B", {})):
        if what == "wait":
            continue
        entry = {"id": c["id"], "kind": c["kind"], "what": what, "gated": gated(c)}
        if vote:
            entry["why"] = vote["why"]
        log.append(entry)
        if what == "ok":
            final.append(c)
        elif what == "drop":
            left.append(dict(as_line(c), why=vote["why"], round=n))
        else:
            line = as_line(c)
            line.update({k: v for k, v in vote["to"].items() if k in LINE_FIELDS | LINE_OPTIONAL})
            if n >= ROUNDS:
                left.append(dict(as_line(c), why="not settled: " + vote["why"], round=n))
                continue
            fixed, bad = checker.claim(unit, line)
            if bad:
                problems.append("the fix of %s: %s" % (c["id"], "; ".join(bad)))
            else:
                again.append(fixed)
    for line in new:
        if n >= ROUNDS:
            left.append(dict(line, why="found missing in the last round", round=n))
            continue
        claim, bad = checker.claim(unit, line)
        if bad:
            problems.append("a missing fact (p. %s): %s" % (line.get("page"), "; ".join(bad)))
        else:
            log.append({"id": claim["id"], "kind": claim["kind"], "what": "new"})
            again.append(claim)
    if problems:
        return {"problems": problems}
    if n > 1:
        final = load(os.path.join(folder, "final", unit + ".jsonl")) + final
    ids, unique = set(), []
    for c in final:
        if c["id"] not in ids:
            ids.add(c["id"])
            unique.append(c)
    fresh = []
    for c in again:
        if c["id"] not in ids and not any(
            same_fact(c["statement"], k["statement"]) for k in unique
        ):
            ids.add(c["id"])
            fresh.append(c)
    save(os.path.join(folder, "final", unit + ".jsonl"), unique)
    save(os.path.join(folder, "left", "%s.%d.jsonl" % (unit, n)), left)
    save(os.path.join(folder, "log", "%s.%d.jsonl" % (unit, n)), log)
    save(rpath(folder, n + 1, unit), fresh)
    return {"final": len(final), "again": len(fresh), "left": len(left)}


def settled(folder, unit):
    """Whether nothing of a unit is still to be judged."""
    for n in range(1, ROUNDS + 1):
        if not os.path.isfile(os.path.join(folder, "log", "%s.%d.jsonl" % (unit, n))):
            return False
        if not load(rpath(folder, n + 1, unit)):
            return True
    return True


# ---------------------------------------------------------------- report and filing


def report(folder):
    meta = read_json(os.path.join(folder, "meta.json"), {})
    docs, total = {}, collections.Counter()
    why, kinds, first = collections.Counter(), collections.Counter(), collections.Counter()
    for name, d in sorted(meta["docs"].items()):
        n = collections.Counter(units=len(d["units"]))
        for unit in d["units"]:
            n["read"] += os.path.isfile(rpath(folder, 1, unit))
            n["written"] += len(load(rpath(folder, 1, unit)))
            n["settled"] += settled(folder, unit)
            n["final"] += len(load(os.path.join(folder, "final", unit + ".jsonl")))
            for r in range(1, ROUNDS + 1):
                n["left"] += len(load(os.path.join(folder, "left", "%s.%d.jsonl" % (unit, r))))
                for e in load(os.path.join(folder, "log", "%s.%d.jsonl" % (unit, r))):
                    if r == 1 and e["what"] != "new":
                        first["judged"] += 1
                        kinds[e["kind"]] += 1
                        if e["what"] != "ok":
                            label = e.get("why") in LABELS + ("duplicate", "not_clinical")
                            first["labels" if label else "faults"] += 1
                            why["%s: %s" % (e["kind"], e["why"])] += 1
                    first["found missing"] += e["what"] == "new"
        n["dups"] = len(load(os.path.join(folder, "dups", name + ".jsonl")))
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


def file_claims(folder, bank, names, date, labels=None):
    """Writes the final claims of `names` into a clone of the bank. Returns (counts, refused)."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    held = pc.bank_claims(bank)
    ids = {c["id"] for c in held}
    by_sub, refused, n = collections.defaultdict(list), {}, collections.Counter()
    for name in names:
        d = meta["docs"][name]
        open_units = [u for u in d["units"] if not settled(folder, u)]
        if open_units:
            refused[d["tag"]] = open_units
            continue
        claims = [c for u in d["units"] for c in load(os.path.join(folder, "final", u + ".jsonl"))]
        key = ei().tag_key(d["source"]["title"])
        old = [
            c
            for c in held
            if ei().tag_key((c.get("source") or {}).get("title")) == key
            and c.get("standing") not in ("withdrawn", "lapsed")
        ]
        kept, twice = dedupe(claims, old)
        n["twice"] += len(twice)
        for c in kept:
            if c["id"] in ids:
                n["held"] += 1
                continue
            ids.add(c["id"])
            c = dict(c, checked=date)
            about = c.pop("about", None)
            if labels:
                found = labels(c["statement"], about or [])
                if found:
                    c["subjects"] = found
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
    for name in ("units", "check", "dedupe", "sheets", "settle", "report", "file"):
        p = sub.add_parser(name)
        p.add_argument("folder")
        if name in ("units", "check", "settle"):
            p.add_argument("--from-index", required=True)
            p.add_argument("--blueprint")
        if name in ("units", "dedupe", "file"):
            p.add_argument("--bank", required=True)
        if name == "check":
            p.add_argument("units", nargs="+")
        elif name != "report":
            p.add_argument("--docs", nargs="*", default=[])
        if name in ("sheets", "settle"):
            p.add_argument("--round", type=int, required=True)
            p.add_argument("--units", nargs="*", default=[])
        if name in ("check", "settle", "file"):
            p.add_argument("--date", type=pc.day_arg, default=pc.today())
        if name == "units":
            p.add_argument("--sources", required=True)
            p.add_argument("--skip")
            p.add_argument("--words", type=int, default=WORDS)
        if name == "file":
            p.add_argument("--subjects")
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
    if a.cmd == "report":
        print(json.dumps(report(folder), indent=1, ensure_ascii=False))
        return 0

    names = names_of(folder, a.docs)
    meta = read_json(os.path.join(folder, "meta.json"), {})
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
                if os.path.isfile(os.path.join(folder, "log", "%s.%d.jsonl" % (unit, a.round))):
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
    labels = None
    if a.subjects:
        import whole_subjects

        labels = whole_subjects.Labels(read_json(a.subjects, {})).of
    done, refused = file_claims(folder, a.bank, names, a.date, labels)
    print(json.dumps({"filed": done, "refused": refused}, indent=1, ensure_ascii=False))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
