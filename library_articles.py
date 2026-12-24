#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The article pass (issue #799): claims from the trials, systematic reviews, reviews and teaching
articles of a library, each read whole, once. The procedure and the briefs are in
`docs/article-pass.md`. Nothing here ships with the plugin. The inputs hold the articles' text:
they are built in a work folder outside every repository. The claims go to the owner's private
bank and to no public one.

    python3 library_articles.py select LIBRARY --bank BANK [-n 10] --out documents.json
        The documents with a record (`library_records.py`) of tier 2 or 3, linked to a sub-topic,
        that no pass has read for it yet (the bank's `passes/documents.jsonl`), the newest first.
        Told apart: those that must wait and why. A linked guideline that no point cites goes
        by the passage pass: `points` are its decision points.

    python3 library_articles.py gather LIBRARY documents.json --out B --bank BANK
        For each, `B/in/<sha>.txt`: its type, tier and source as the claims must carry them, the
        decision points of its sub-topics in any domain, the claims the bank holds there and from
        this source, and the whole text under its locators. `B/meta.json`: the same without text.

    python3 library_articles.py copytest B [--documents SHA ...] --checked YYYY-MM-DD
        Each claim of `B/out/<sha>.jsonl`: the format's own check, the type, tier, source and url
        of the record, a point of a linked sub-topic or the sub-topic alone, a locator of the input, no run of
        eight words shared with the document. Exit 1 on a fault.

    python3 library_articles.py check B --bank BANK --run RUN
        What the independent checker must still read, `B/to_read.json` ([{"id", "code"}]), and the
        counts. The first three batches: every claim. After that a sample, and every claim of a
        kind with more than 5% faults. The checker adds a line a claim to `B/verdicts.jsonl`:
        {"id", "code", "verdict": "confirmed" | "not in source" | "wrong" | "kind" | "point" |
        "locator"}. A verdict is on the line with that code: a claim changed since, in any
        field, is unread. Also the duplicates and the claims that may be misfiled.

    python3 library_articles.py file B --bank CLONE --run RUN --date YYYY-MM-DD
        Writes into CLONE, a clone of the private bank: each document's first 30 claims, in the
        reader's order, that pass; its line in `passes/documents.jsonl`; and `B/readings.jsonl`, the
        checker's agreeing readings, for the bank's `tools/audit.py file`. A document with a fault, a
        duplicate or a claim still to be read is held whole. Commits and pushes nothing.

LIBRARY is the library folder, or `--from-index DIR` as in `passage_claims.py`, whose modules this
file loads from beside it. Printed: file names, ids and counts, never a document's wording.
Python 3.8+, standard library only."""

import argparse
import collections
import hashlib
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
from library_records import Blueprint, open_text, put  # noqa: E402
from passage_common import (  # noqa: E402
    cf,
    ei,
    eight_words,
    grams,
    n_words,
    read_json,
    why_not_private,
    write_json,
)
from passage_misfiled import misfiled  # noqa: E402

MOST = 30  # claims of a document the bank takes
PREFIX = "art-"
FULL_BATCHES = 3  # batches whose every claim is read
SAMPLE, PER_KIND = 70, 6
STOP_SHARE = 0.05
PASSES = os.path.join("passes", "documents.jsonl")  # in the bank
VERDICTS = ("confirmed", "not in source", "wrong", "kind", "point", "locator")
FAULTS = ("not in source", "wrong")  # what the stop rule counts; the others are mended
DOI_IN_URL_RE = re.compile(r"\b(10\.\d{4,9}/[^\s?#\"<>]+)")
PMID_IN_URL_RE = re.compile(
    r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{1,9})|/pubmed/(\d{1,9})|europepmc\.org/article/med/(\d{1,9})",
    re.I,
)
PMC_IN_URL_RE = re.compile(r"(?:ncbi\.nlm\.nih\.gov|europepmc\.org)/(?:.*/)?PMC(\d{1,9})\b", re.I)
HEADING_WORDS = 6  # of a section's heading a locator may hold: it is the author's wording


def tier_of(doc):
    return ei().lf.LIBRARY_TYPES.get(doc.get("type"))


# ---------------------------------------------------------------- which paper a claim is of


def keys_of_url(url):
    """The paper's identifier an address holds: ["pmid:7"], ["pmc:pmc7"], ["doi:10.1/x"] or []."""
    url = urllib.parse.unquote(str(url or ""))
    m = PMID_IN_URL_RE.search(url)
    if m:
        return ["pmid:" + next(x for x in m.groups() if x)]
    m = PMC_IN_URL_RE.search(url)
    if m:
        return ["pmc:pmc" + m.group(1)]
    m = DOI_IN_URL_RE.search(url)
    if not m:
        return []
    # a publisher's page adds its own ending to the DOI
    doi = re.sub(r"(?:/(?:full|abstract|pdf|fulltext|epdf)|\.pdf)$", "", m.group(1).rstrip("/.,;)"))
    if "academic.oup.com/" in url.lower():  # its page's number follows the DOI
        doi = re.sub(r"^(10\.\d+/.+)/\d+$", r"\1", doi)
    return ["doi:" + doi.lower()]


def keys_of_claim(c):
    return set(keys_of_url(c.get("url")) + keys_of_url(c.get("fulltext_url")))


def keys_of_document(d):
    out = ["pmid:" + str(d["pmid"])] if d.get("pmid") else []
    return out + (["doi:" + str(d["doi"]).lower()] if d.get("doi") else keys_of_url(d.get("url")))


def is_of(c, d):
    """Whether claim `c` was read from the library document `d`. The address decides where it is
    the document's, or where both name a paper by the same kind of identifier; else a guideline
    is known by its tag, which no two documents share, and an article by that tag or by its title
    with its journal and year: a title alone is often another paper's too."""
    if d.get("url") and c.get("url") == d["url"]:
        return True
    ours, its = keys_of_claim(c), set(keys_of_document(d))
    if ours & its:
        return True
    key, source = ei().tag_key, c.get("source") or {}
    title = key(source.get("title"))
    tagged = bool(title) and title in {key(t) for t in [d.get("tag"), *(d.get("also") or [])] if t}
    if tagged and tier_of(d) in (1, None):  # a guideline is often printed in two journals
        return True
    if {k.split(":")[0] for k in ours} & {k.split(":")[0] for k in its}:
        return False
    if not (d.get("title") and d.get("journal") and d.get("year")):
        return tagged
    own = source_of(d)
    same = title == key(own["title"]) and key(source.get("body")) == key(own["body"])
    return tagged or (same and source.get("year") == own["year"])


# ---------------------------------------------------------------- the bank


def private_bank(path):
    """`path`, refused unless GitHub says it is private: claims from the owner's articles go to
    his private bank and to no other place."""
    if not os.path.isdir(os.path.join(path, "claims")):
        raise ValueError("%s is no clone of a claims bank" % path)
    why = why_not_private(path)
    if why:
        raise ValueError("articles' claims go to a private bank only, and %s" % why)
    return path


def passes(bank):
    """The lines of the bank's record of documents read, the oldest first."""
    path = os.path.join(bank, PASSES)
    lines = open_text(path).splitlines() if os.path.isfile(path) else []
    return [json.loads(x) for x in lines if x.strip()]


# ---------------------------------------------------------------- select


def due(lib, bank):
    """([(doc, sub-topics to read for)], [{"file", "why"}], {points of linked guidelines})."""
    read = collections.defaultdict(set)
    for p in passes(bank):
        read[p.get("sha")] |= set(p.get("subtopics") or [])
    # a paper the monthly watch found retracted is not read again (article_watch.py, #807)
    gone = set()
    path = os.path.join(bank, "passes", "notices.jsonl")
    for notice in pc.load_jsonl([path]) if os.path.isfile(path) else []:
        if notice.get("kind") == "retraction":
            gone |= set(notice.get("keys") or [])
    docs, wait, points = [], [], set()
    for n, d in sorted(lib.docs.items()):
        if tier_of(d) == 1:
            points |= set(d.get("points") or [])
            continue
        if d.get("unrecorded"):
            wait.append({"file": d.get("file"), "why": "not recognised yet"})
        if tier_of(d) is None or d.get("duplicate_of"):
            continue
        subs = set(d.get("subtopics") or []) - read[d.get("sha")]
        if set(keys_of_document(d) + keys_of_url(d.get("url"))) & gone:
            wait.append({"file": d["file"], "why": "retracted"})
        elif not d.get("subtopics"):
            wait.append({"file": d["file"], "why": "linked to no sub-topic"})
        elif subs and not d.get("passages"):
            wait.append({"file": d["file"], "why": "no text"})
        elif subs and not pc.url_ok(d.get("url")):
            wait.append({"file": d["file"], "why": "no https link: the bank refuses its claims"})
        elif subs:
            docs.append((n, sorted(subs)))
    return docs, wait, points


# ---------------------------------------------------------------- gather


def sections(lib, n):
    """[(locator, text)] of a whole document: a PDF's pages; else its sections in order, each
    known by its number and, where it is short, its heading."""
    d = lib.docs[n]
    if d.get("pages") or str(d.get("file")).lower().endswith(".pdf"):
        return [("p. %d" % k, t) for k, t in enumerate(lib.pages(n), 1) if t.strip()]
    out, last = [], None
    for heading, text in lib.passages(n):
        if last is None or heading != last:
            k = len(out) + 1
            short = heading and len(heading.split()) <= HEADING_WORDS
            out.append(["section %d%s" % (k, ", " + heading if short else ""), heading, text])
            last = heading
        else:
            out[-1][2] += "\n\n" + text
    return [(loc, (heading + "\n\n" if heading else "") + text) for loc, heading, text in out]


def source_of(d):
    """What a claim of the document names as its source: its title, its journal, its year. A
    title the bank's text check refuses gives way to the document's tag."""
    source = {
        "title": str(d.get("title") or d.get("tag"))[:300],
        "body": str(d.get("journal") or "journal not known")[:300],
        "year": d.get("year"),
    }
    for k, other in (("title", d.get("tag")), ("body", "journal not known")):
        probe = {"source": source}
        if any(p.startswith("source %s" % k) for p in cf().claim_problems(probe)):
            source[k] = other
    return source


def gather_one(lib, n, subs, bp, claims):
    """(the input's text, the document's meta)."""
    d = lib.docs[n]
    source, text = source_of(d), sections(lib, n)
    points = {p: t for p, t in bp.points.items() if p.split("#")[0] in subs}
    meta = {
        "doc": n,
        "sha": d["sha"],
        "file": d["file"],
        "tag": d.get("tag"),
        "type": d["type"],
        "tier": tier_of(d),
        "source": source,
        "url": d["url"],
        "authors": d.get("authors") or [],
        "doi": d.get("doi"),
        "pmid": d.get("pmid"),
        "subtopics": subs,
        "points": points,
        "locators": [loc for loc, _ in text],
        "words": sum(n_words(t) for _, t in text),
    }
    live = [c for c in claims if c.get("standing") not in ("withdrawn", "lapsed")]
    near = [c for c in live if str(c.get("point")).split("#")[0] in subs]
    seen = {c["id"] for c in near}
    same = [c for c in live if c.get("url") == d["url"] and c["id"] not in seen]
    head = [
        "DOCUMENT %s" % d["sha"],
        "TYPE FOR CLAIMS: %s" % d["type"],
        "TIER FOR CLAIMS: %d" % meta["tier"],
        "SOURCE FOR CLAIMS: %s" % json.dumps(source, ensure_ascii=False),
        "URL FOR CLAIMS: %s" % d["url"],
        "",
        "SUB-TOPICS AND THEIR DECISION POINTS (file each claim under the point it answers, or "
        "under the sub-topic alone when it answers none):",
    ]
    for sid in subs:
        head.append("%s %s" % (sid, bp.labels.get(sid, "")))
        head += ["  %s: %s" % (p, t) for p, t in points.items() if p.split("#")[0] == sid]
    head += ["", "CLAIMS THE BANK HOLDS (%d); do not write them again:" % len(near + same)]
    head += [
        "- [%s] %s %s (%s)" % (c["kind"], c["point"], c["statement"], c["source"].get("title"))
        for c in near + same
    ]
    head += ["", "THE WHOLE DOCUMENT (%d words):" % meta["words"]]
    return "\n".join(head + ["\n---- %s\n%s" % x for x in text]) + "\n", meta


def gather(lib, chosen, out, bp, claims):
    at = os.path.realpath(out)
    while at != os.path.dirname(at):
        if os.path.exists(os.path.join(at, ".git")):  # a file in a worktree, a folder in a clone
            raise ValueError("--out must be outside every repository: it holds articles' text")
        at = os.path.dirname(at)
    for sub in ("in", "out", "log", "work"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    meta = read_json(os.path.join(out, "meta.json"), {})
    by_sha = {d.get("sha"): n for n, d in lib.docs.items()}
    for one in chosen:
        subs = [s for s in one["subtopics"] if s in bp.labels]
        text, m = gather_one(lib, by_sha[one["sha"]], subs, bp, claims)
        with open(os.path.join(out, "in", one["sha"] + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
        meta[one["sha"]] = m
    write_json(os.path.join(out, "meta.json"), meta)
    return meta


# ---------------------------------------------------------------- the claims of a batch


def claims_of(folder, sha):
    path = os.path.join(folder, "out", sha + ".jsonl")
    return pc.load_jsonl([path]) if os.path.isfile(path) else None


def claim_id(point, statement):
    text = "%s|%s" % (point, statement)
    return PREFIX + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def body_of(folder, sha):
    """The document's text of its input."""
    text = open_text(os.path.join(folder, "in", sha + ".txt"))
    return text[text.index("\nTHE WHOLE DOCUMENT (") :]


def by_locator(body):
    parts = re.split(r"(?m)^---- (.+)$", body)
    return dict(zip(parts[1::2], parts[2::2]))


def figures(text):
    return set(re.findall(r"\d+(?:[.,]\d+)?", text.replace("·", ".")))


def copytest(folder, m, claims, checked=None):
    """[(id, [faults], [notes])] of a document's claims."""
    body = body_of(folder, m["sha"])
    text = by_locator(body)
    # without the locators' lines, so that a run over a page's end is one run
    whole = grams(eight_words(re.sub(r"(?m)^---- .+$", "", body)))
    out, seen = [], set()
    for c in claims:
        faults = ["the bank refuses it: " + p for p in cf().claim_problems(c, submission=True)]
        notes, point = [], str(c.get("point"))
        want = claim_id(point, c.get("statement") or "")
        if c.get("id") != want:
            faults.append("id should be " + want)
        if c.get("id") in seen:
            faults.append("the same claim twice")
        seen.add(c.get("id"))
        # what the document is, from its record, never from the reader
        for k in ("type", "tier", "source", "url"):
            if c.get(k) != m[k]:
                faults.append("%s must be as the input gives it" % k)
        if c.get("standing") != "checked" or c.get("origin") != "library":
            faults.append("standing must be checked, origin library")
        if "anchor" in c:
            faults.append("no anchor: it would be the author's wording")
        if checked and c.get("checked") != checked:
            faults.append("checked must be " + checked)
        if point not in m["points"] and point not in m["subtopics"]:
            faults.append(
                "%s is no sub-topic the document is linked to, nor a point of one" % point
            )
        if c.get("locator") not in text:
            faults.append("locator must be one of the input's, as it stands after ----")
        else:
            at = m["locators"].index(c["locator"])
            near = " ".join(text.get(x, "") for x in m["locators"][max(at - 1, 0) : at + 2])
            lacking = figures(c.get("statement") or "") - figures(near)
            if lacking:
                notes.append("figures not found at the locator: %s" % ", ".join(sorted(lacking)))
        if grams(eight_words(c.get("statement"))) & whole:
            faults.append("a run of eight words is the document's own")
        if pc.kind_flag(c):
            notes.append(pc.KIND_NOTE % c.get("kind"))
        out.append((c.get("id"), faults, notes))
    return out


def batch(folder):
    """{sha: (meta, claims or None)}."""
    meta = read_json(os.path.join(folder, "meta.json"), None)
    if not meta:
        raise ValueError("%s holds no gathered documents" % folder)
    return {sha: (m, claims_of(folder, sha)) for sha, m in sorted(meta.items())}


# ---------------------------------------------------------------- the checker's part


def code_of(c):
    """A hash of a claim's whole line: what a verdict is on."""
    text = json.dumps(c, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def verdicts(folder):
    """({id: the last verdict on the claim as it now stands}, {ids ever read}, {ids a verdict ever
    found at fault})."""
    now = {c["id"]: code_of(c) for _, cs in batch(folder).values() for c in cs or []}
    last, read, faulty = {}, set(), set()
    path = os.path.join(folder, "verdicts.jsonl")
    for v in pc.load_jsonl([path]) if os.path.isfile(path) else []:
        if v.get("verdict") not in VERDICTS:
            raise ValueError("verdicts.jsonl: %s is no verdict" % v.get("verdict"))
        if not v.get("code"):
            raise ValueError("verdicts.jsonl: %s without the code of to_read.json" % v.get("id"))
        read.add(v["id"])
        if v["code"] == now.get(v["id"]):
            last[v["id"]] = v["verdict"]
        if v["verdict"] in FAULTS:
            faulty.add(v["id"])
    return last, read, faulty


def taken(claims):
    """The claims of a document the bank may take: its first MOST, the most useful first."""
    return (claims or [])[:MOST]


def must_read(folder, bank, run):
    """The ids the checker must have read: every claim of the first FULL_BATCHES batches; after
    that a sample (PER_KIND of each kind, SAMPLE in all, drawn by the run's name), every claim
    of a kind whose faults are over STOP_SHARE, and every claim written or changed since the
    check began."""
    mine = [c for _, cs in batch(folder).values() for c in taken(cs)]
    now = {c["id"]: code_of(c) for c in mine}
    began = os.path.join(folder, "check_began.json")
    if not os.path.isfile(began):
        kinds = {c["id"]: c.get("kind") for c in mine}
        write_json(began, {"run": run, "kinds": kinds, "codes": now})
    first, codes = (read_json(began, {})[k] for k in ("kinds", "codes"))
    earlier = {p.get("run") for p in passes(bank)} - {run}
    if len(earlier) < FULL_BATCHES:
        return set(now), True
    rank = sorted(first, key=lambda i: hashlib.sha256((run + i).encode("utf-8")).hexdigest())
    want = set()
    for kind in set(first.values()):
        want |= set([i for i in rank if first[i] == kind][:PER_KIND])
    want |= set([i for i in rank if i not in want][: max(SAMPLE - len(want), 0)])
    _, ever, faulty = verdicts(folder)
    for kind in set(first.values()):
        read = [i for i in first if first[i] == kind and i in ever]
        if read and len(faulty & set(read)) > STOP_SHARE * len(read):
            want |= {i for i in first if first[i] == kind}
    return {i for i in now if i in want or codes.get(i) != now[i]}, False


def may_be_misfiled(folder, bank_claims):
    """Claims more like another point of their document's sub-topics than like their own."""
    got = batch(folder)
    others = collections.defaultdict(list)
    for c in list(bank_claims) + [c for _, cs in got.values() for c in cs or []]:
        others[c.get("point")].append(c)
    out = []
    for m, cs in got.values():
        numbered = [c for c in cs or [] if c.get("point") in m["points"]]
        out += misfiled(numbered, m["points"], (), others)
    return [{"id": i, "point": p, "better": b} for i, p, b in out]


def duplicates(folder, bank_claims):
    """[(id, the other's id, where)] of the claims that must be dropped or reworded. An id is a
    point and a statement: the bank's claim of the same id is this one, filed before, only
    where it is live and says the same of the same page."""
    new = [c for _, cs in batch(folder).values() for c in taken(cs)]
    ids, twice, out = {}, collections.Counter(c["id"] for c in new), []
    for c in new:
        ids[c["id"]] = c
    out += [(i, i, "batch, two documents: drop one") for i, n in sorted(twice.items()) if n > 1]
    held = []
    for o in bank_claims:
        c = ids.get(o["id"])
        if c is None:
            held.append(o)
        elif o.get("standing") in ("lapsed", "withdrawn"):
            out.append((c["id"], o["id"], "bank, %s, same id: reword" % o["standing"]))
        elif any(c.get(k) != o.get(k) for k in ("point", "kind", "url", "locator")):
            out.append((c["id"], o["id"], "bank, same id, not the same claim: drop or reword"))
    return out + [(c["id"], o["id"], w) for _, t, c, o, w in pc.find_dups(new, held) if t == "DUP"]


# ---------------------------------------------------------------- filing


def file_batch(folder, bank, run, date):
    held_claims = pc.bank_claims(bank)
    have = {c["id"] for c in held_claims}
    want, full = must_read(folder, bank, run)
    last = verdicts(folder)[0]
    dups = {i for i, _, _ in duplicates(folder, held_claims)}
    done = {(p["sha"], tuple(p["subtopics"])) for p in passes(bank) if p.get("run") == run}
    per, lines, readings, hold = [], collections.defaultdict(list), [], []
    rnd = hashlib.sha256(("articles-" + run).encode("utf-8")).hexdigest()[:16]
    record = []
    for sha, (m, claims) in batch(folder).items():
        mine = taken(claims)
        why = None
        if claims is None:
            why = "no claims file"
        elif any(f for _, f, _ in copytest(folder, m, claims)):
            why = "a claim fails the copy test"
        elif dups & {c["id"] for c in mine}:
            why = "a duplicate to drop or reword"
        elif want & {c["id"] for c in mine} - set(last):
            why = "claims the checker has not read"
        if why:
            hold.append({"file": m["file"], "why": why})
            continue
        good = [c for c in mine if last.get(c["id"], "confirmed") == "confirmed"]
        one = {
            "file": m["file"],
            "claims": len(good),
            "dropped": len(mine) - len(good),
            "left_out": len(claims) - len(mine),
        }
        per.append(one)
        for c in good:
            if c["id"] not in have:
                lines[cf().bank_path(c["point"])].append(cf().claim_line(dict(c, endorsed=True)))
            if last.get(c["id"]) == "confirmed":
                keep = {"claim": c["id"], "point": c["point"], "round": rnd}
                readings.append(dict(keep, date=date, verdict="agree"))
        if (sha, tuple(m["subtopics"])) not in done:
            line = {k: m[k] for k in ("sha", "tag", "type", "authors", "doi", "pmid", "subtopics")}
            line.update(run=run, date=date, every_claim_read=full, claims=one["claims"])
            line.update(dropped=one["dropped"], left_out=one["left_out"])
            record.append(json.dumps(line, ensure_ascii=False, sort_keys=True))
    for path, new in list(lines.items()) + ([(PASSES, record)] if record else []):
        full_path = os.path.join(bank, *path.replace(os.sep, "/").split("/"))
        old = open_text(full_path) if os.path.isfile(full_path) else ""
        old += "" if not old or old.endswith("\n") else "\n"
        put(full_path, old + "".join(x.rstrip("\n") + "\n" for x in new))
    with open(os.path.join(folder, "readings.jsonl"), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r, sort_keys=True) + "\n" for r in readings))
    return {
        "ok": True,
        "documents": per,
        "claims": sum(x["claims"] for x in per),
        "held": hold,
        "readings": len(readings),
        "every_claim_read": full,
    }


# ---------------------------------------------------------------- command line


def run_check(folder, bank, run):
    claims = pc.bank_claims(bank)
    want, full = must_read(folder, bank, run)
    last, _, faulty = verdicts(folder)
    codes = {c["id"]: code_of(c) for _, cs in batch(folder).values() for c in cs or []}
    unread = [{"id": i, "code": codes[i]} for i in sorted(want - set(last))]
    write_json(os.path.join(folder, "to_read.json"), unread)
    by_kind = collections.Counter(
        c.get("kind") for _, cs in batch(folder).values() for c in cs or []
    )
    return {
        "ok": True,
        "every_claim": full,
        "to_read": len(unread),
        "read": len(last),
        "faulty": sorted(faulty),
        "to_mend": sorted(i for i, v in last.items() if v != "confirmed" and i in want),
        "kinds": dict(by_kind),
        "duplicates": [{"id": i, "other": o, "where": w} for i, o, w in duplicates(folder, claims)],
        "misfiled": may_be_misfiled(folder, claims),
        "ready": not unread,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("library", nargs="?")
    s.add_argument("-n", type=int, default=10)
    s.add_argument("--out", required=True)
    g = sub.add_parser("gather")
    g.add_argument("library", nargs="?")
    g.add_argument("documents")
    g.add_argument("--out", required=True)
    g.add_argument("--blueprint")
    for p in (s, g):
        p.add_argument("--from-index", metavar="DIR")
    c = sub.add_parser("copytest")
    c.add_argument("--documents", nargs="*", default=[])
    c.add_argument("--checked", type=pc.day_arg)
    k = sub.add_parser("check")
    f = sub.add_parser("file")
    f.add_argument("--date", type=pc.day_arg, default=pc.today())
    for p in (c, k, f):
        p.add_argument("folder")
    for p in (s, g, k, f):
        p.add_argument("--bank", required=True)
    for p in (k, f):
        p.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("select", "gather") and not (a.library or a.from_index):
            raise ValueError("give the library folder, or --from-index DIR")
        if a.cmd == "copytest":
            got = batch(a.folder)
            faults, notes, n = [], [], 0
            for sha in a.documents or got:
                if sha not in got or got[sha][1] is None:
                    faults.append({"document": sha, "why": "no claims file"})
                    continue
                for cid, bad, note in copytest(a.folder, *got[sha], checked=a.checked):
                    n += 1
                    faults += [{"id": cid, "why": x} for x in bad]
                    notes += [{"id": cid, "note": x} for x in note]
            said = {"ok": not faults, "claims": n, "faults": faults, "notes": notes}
        elif a.cmd == "check":
            said = run_check(a.folder, a.bank, a.run)
        elif a.cmd == "file":
            said = file_batch(a.folder, private_bank(a.bank), a.run, a.date)
        elif a.cmd == "select":
            lib = pc.open_library(a)
            docs, wait, points = due(lib, a.bank)
            docs.sort(key=lambda x: (-(lib.docs[x[0]].get("year") or 0), lib.docs[x[0]]["file"]))
            chosen = [{"sha": lib.docs[n]["sha"], "subtopics": subs} for n, subs in docs[: a.n]]
            write_json(a.out, chosen)
            files = [lib.docs[n]["file"] for n, _ in docs]
            said = {"ok": True, "chosen": files[: a.n], "later": files[a.n :], "wait": wait}
            said["points"] = sorted(points)
        else:
            path = ei().blueprint_path(a.blueprint)
            if not path:
                raise ValueError("no blueprint.json beside this file: give --blueprint")
            chosen = read_json(a.documents, [])
            meta = gather(
                pc.open_library(a), chosen, a.out, Blueprint(path), pc.bank_claims(a.bank)
            )
            said = {
                "ok": True,
                "documents": [
                    {k: meta[x["sha"]][k] for k in ("sha", "file", "type", "tier", "words")}
                    for x in chosen
                ],
            }
    except ValueError as e:
        said = {"ok": False, "error": str(e)}
    print(json.dumps(said, ensure_ascii=False, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
