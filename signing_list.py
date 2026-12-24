#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole of a private claims bank as a list the Signing view can read (#775, #841, ADR 0044).

A page cannot read a private repository, so the job that merges signatures into the bank writes the
bank out in small files and publishes them to the owner's own private page, beside the page's others:

    python3 signing_list.py --bank DIR --out DIR [--merged ISO] [--before list.json] [--at ISO]

`--bank`: a checkout of the bank's `main`. `--merged`: through when the signatures made on the page
are in it (`merged` of the bank's state/deck_signing.json). `--before`: the page's data/signing/list.json
as it is, so that files the new list no longer has are taken away. It writes, under OUT/data/signing/:

    list.json   how many, in which order, and an area and a kind for each claim
    c000.json … the claims, PART_CLAIMS or more to a file, in the order they are shown
    w00.json …  the words of the claims, each with the places of the claims that hold it, for the search
    i00.json …  the place of each claim, by its id

and OUT/publish.json, {"files": [{"as", "path"}], "remove": [paths]}: what publish_files takes. It
prints counts and sizes only. The view (templates/folio/js/signing-list.js) opens list.json and one or
two files more for each ten claims, however large the bank is.

The order: claims in doubt (demoted from signed first); then those waiting for a signature (a dose, a
threshold, a figure under another kind, or tier 3), those that rounds wrote or read again before the
others, each lot spread over areas, sub-topics (the fewest signed first) and kinds in turn; then those
that need no signature; and the signed ones last, which only a search or a filter shows. Which claims are
in use or have a card waiting is the learner's own record, never the bank's: the view puts those first.
Withdrawn and lapsed claims are left out.

**The files hold the bank's claims.** OUT must lie outside every clone and is removed after the publish,
and they go to a page that nobody but its owner can open, never anywhere else. A bank with a line that
the format refuses is not written out."""

import argparse
import collections
import datetime
import glob
import hashlib
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from maintain_engine import cme  # noqa: E402  (beside this file)

KIND = "signing_list"
VERSION = 1
FOLDER = "data/signing"
LIST = FOLDER + "/list.json"
PART_CLAIMS = 250  # claims in a file, more only when the files would be over PARTS_MAX
PARTS_MAX = 160  # with the words and the ids under the 256 files that one publish takes
WORD_FILES = 48
ID_FILES = 40
GONE = ("withdrawn", "lapsed")
KIND_ORDER = {"dose": 0, "threshold": 1}
OF_A_ROUND = ("rnd-", "exm-")  # how the id of a claim starts that a round wrote
KEPT = (
    "id",
    "point",
    "kind",
    "tier",
    "standing",
    "signed",
    "statement",
    "source",
    "locator",
    "url",
    "fulltext_url",
    "anchor",
)
# a letter for each area and kind: a string of them says it for every claim, by its place
CODES = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
# as signing-list.js cuts a search: a number keeps its decimals ("2.5")
WORD = re.compile(r"[0-9]+(?:[.,][0-9]+)*|[^\W\d_]+")


class ListRefused(Exception):
    """The bank cannot be written out as it stands."""


def words(text):
    """The words of a text for the search: lower case, without accents."""
    plain = unicodedata.normalize("NFKD", str(text or "")).lower()
    return WORD.findall(re.sub("[\u0300-\u036f]", "", plain))


def id_file(cid):
    return int(hashlib.sha256(cid.encode("utf-8")).hexdigest()[-4:], 16) % ID_FILES


def read_bank(root):
    """(claims, {(sub-topic, claim id): its readings}) of the bank under `root`."""
    claims, readings = [], {}
    for path in sorted(glob.glob(os.path.join(root, "claims", "*", "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            found, problems = cme.read_bank_file(fh.read(), point=os.path.basename(path)[:-6])
        if problems:
            raise ListRefused("%s: %d lines" % (os.path.relpath(path, root), len(problems)))
        claims += found
    for path in sorted(glob.glob(os.path.join(root, "readings", "*", "*.jsonl"))):
        sub = os.path.basename(path)[:-6]
        with open(path, encoding="utf-8") as fh:
            found, problems = cme.read_readings_file(fh.read(), point=sub, own=True)
        if problems:
            raise ListRefused("%s: %d lines" % (os.path.relpath(path, root), len(problems)))
        for r in found:
            readings.setdefault((sub, r["claim"]), []).append(r)
    if not claims:
        raise ListRefused("no claims: is this a checkout of the bank?")
    return claims, readings


def entry(claim, readings):
    """What the view shows of a claim. A reading's round is left out."""
    out = {k: claim[k] for k in KEPT if claim.get(k) is not None}
    if claim["standing"] == "contested":
        out["readings"] = [
            dict({"date": r["date"], "verdict": r["verdict"]}, **_says(r))
            for r in sorted(readings, key=lambda r: r["date"])
        ]
    elif readings:
        out["agree"] = sum(r["verdict"] == "agree" for r in readings)
        differ = [dict({"date": r["date"]}, **_says(r)) for r in readings if _says(r)]
        if differ:
            out["differ"] = differ
    if claim.get("history"):
        out["edited"] = [len(claim["history"]), claim["history"][-1]["at"][:10]]
    if claim.get("comments"):
        out["comments"] = claim["comments"]
    return out


def _says(reading):
    return {"says": reading.get("says")} if reading["verdict"] == "disagree" else {}


def _turns(groups):
    return [g[n] for n in range(max(map(len, groups), default=0)) for g in groups if n < len(g)]


def _split(rows, key, order=None):
    by = {}
    for x in rows:
        by.setdefault(key(x), []).append(x)
    return [by[k] for k in sorted(by, key=order)]


def spread(claims, signed):
    """`claims` with the areas, in each its sub-topics (the fewest signed first), and in each the
    kinds taking turns."""
    rows = sorted(claims, key=lambda c: (c["standing"] != "corroborated", c["point"], c["id"]))
    areas = []
    for area in _split(rows, lambda c: c["point"].split("-", 1)[0]):
        subs = _split(area, _sub, lambda sub: (signed[sub], sub))
        kinds = [_turns(_split(sub, lambda c: KIND_ORDER.get(c["kind"], 2))) for sub in subs]
        areas.append(_turns(kinds))
    return _turns(areas)


def _sub(claim):
    return cme.claim_subtopic(claim["point"])


def ordered(claims, readings):
    """(the claims in the list's order, {"doubt", "due", "signed"}: where the claims in doubt and
    those waiting for a signature end, and where the signed ones begin)."""
    signed = collections.Counter(_sub(c) for c in claims if c["standing"] == "signed")
    doubt, due, rest, done = [], {}, [], []
    for c in claims:
        if c["standing"] in GONE:
            continue
        mine = readings.get((_sub(c), c["id"]), [])
        if c["standing"] == "contested":
            differ = sum(r["verdict"] == "disagree" for r in mine)
            doubt.append(((not c.get("signed"), -differ, c["point"], c["id"]), c))
        elif c["standing"] == "signed":
            done.append(c)
        elif cme.claim_needs_signature(c) or c["tier"] == 3:
            # a reading without the mark of the whole-library run is a round's that used it
            used = sum(1 for r in mine if not r.get("exact")) + c["id"].startswith(OF_A_ROUND)
            due.setdefault(-used, []).append(c)
        else:
            rest.append(c)
    first = [c for _, c in sorted(doubt, key=lambda x: x[0])]
    waits = [c for used in sorted(due) for c in spread(due[used], signed)]
    done.sort(key=lambda c: c["id"])
    done.sort(key=lambda c: c.get("signed") or "", reverse=True)
    rows = first + waits + spread(rest, signed) + done
    marks = {
        "doubt": len(first),
        "due": len(first) + len(waits),
        "signed": len(rows) - len(done),
    }
    return rows, marks


def word_files(rows):
    """([{word: places}], {the first two letters of a word: its file}). The places of a word go up:
    each is written as the step from the one before."""
    places = {}
    for at, c in enumerate(rows):
        src = c["source"]
        text = [c["statement"], src.get("title"), src.get("body"), c.get("locator"), c["point"]]
        text += [c.get("fact"), src.get("year"), " ".join(c.get("subjects") or [])]
        for w in set(words(" ".join(str(x) for x in text if x))):
            places.setdefault(w, []).append(at)
    size = collections.Counter()
    for w, found in places.items():
        size[w[:2]] += 4 * len(found) + len(w) + 6
    load, home = [0] * WORD_FILES, {}
    for start, n in sorted(size.items(), key=lambda x: (-x[1], x[0])):
        k = load.index(min(load))
        load[k] += n
        home[start] = k
    files = [{} for _ in range(WORD_FILES)]
    for w in sorted(places):
        found = places[w]
        files[home[w[:2]]][w] = [b - a for a, b in zip([0] + found, found)]
    return files, dict(sorted(home.items()))


def build(claims, readings, merged=None, now=None):
    """{path on the page: its document}."""
    rows, marks = ordered(claims, readings)
    size = max(PART_CLAIMS, -(-len(rows) // PARTS_MAX))
    areas = sorted({c["point"].split("-", 1)[0] for c in rows})
    kinds = sorted({c["kind"] for c in rows})
    if max(len(areas), len(kinds)) > len(CODES):
        raise ListRefused("more areas or kinds than the list has letters for")
    out = {}
    parts = [rows[i : i + size] for i in range(0, len(rows), size)]
    for n, part in enumerate(parts):
        out["%s/c%03d.json" % (FOLDER, n)] = {
            "claims": [entry(c, readings.get((_sub(c), c["id"]), [])) for c in part]
        }
    texts, home = word_files(rows)
    for n, found in enumerate(texts):
        out["%s/w%02d.json" % (FOLDER, n)] = {"words": found}
    ids = [{} for _ in range(ID_FILES)]
    for at, c in enumerate(rows):
        ids[id_file(c["id"])][c["id"]] = at
    for n, found in enumerate(ids):
        out["%s/i%02d.json" % (FOLDER, n)] = {"ids": found}
    doc = {
        "kind": KIND,
        "v": VERSION,
        "generated": now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%XZ"),
        "merged": merged,
        "count": len(rows),
        "part": size,
        **marks,
        "areas": areas,
        "kinds": kinds,
        "area": "".join(CODES[areas.index(c["point"].split("-", 1)[0])] for c in rows),
        "kindof": "".join(CODES[kinds.index(c["kind"])] for c in rows),
        "words": home,
        "files": sorted(p[len(FOLDER) + 1 :] for p in out),
    }
    said = hashlib.sha256(json.dumps(doc, sort_keys=True).encode("utf-8"))
    for path in sorted(out):
        said.update(json.dumps(out[path], sort_keys=True).encode("utf-8"))
    name = said.hexdigest()[:16]
    for part in out.values():  # a file of another list than the one opened is known by this
        part["list"] = name
    return dict(out, **{LIST: dict(doc, list=name)})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bank", required=True, help="a checkout of the private bank's main")
    ap.add_argument("--out", required=True, help="an empty folder outside every clone")
    ap.add_argument("--merged", help="through when the page's signatures are in the bank, ISO")
    ap.add_argument("--before", help="the page's list.json as it is now")
    ap.add_argument("--at", help="the time now, ISO")
    args = ap.parse_args(argv)
    for name in ("merged", "at"):
        if getattr(args, name) and not cme.claim_at_ok(getattr(args, name)):
            ap.error("--%s: an ISO time" % name)
    if os.path.isdir(args.out) and os.listdir(args.out):
        ap.error("--out: an empty folder")
    at = os.path.abspath(args.out)
    while at != os.path.dirname(at):
        if os.path.exists(os.path.join(at, ".git")):
            ap.error("--out lies in a clone: these files hold the bank's claims")
        at = os.path.dirname(at)
    gone = []
    if args.before:
        with open(args.before, encoding="utf-8") as fh:
            was = json.load(fh)
        if was.get("kind") != KIND:
            ap.error("--before: not a list of this kind")
        gone = [FOLDER + "/" + n for n in was["files"] if re.match(r"[ciw][0-9a-f]+\.json\Z", n)]
    try:
        docs = build(*read_bank(args.bank), merged=args.merged, now=args.at)
    except ListRefused as e:
        print("refused: %s" % e, file=sys.stderr)
        return 1
    files, total = [], 0
    for rel, doc in sorted(docs.items()):
        path = os.path.join(os.path.abspath(args.out), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
        total += os.path.getsize(path)
        files.append({"as": rel, "path": path})
    with open(os.path.join(args.out, "publish.json"), "w", encoding="utf-8") as fh:
        json.dump({"files": files, "remove": [p for p in gone if p not in docs]}, fh, indent=1)
    doc = docs[LIST]
    print(
        json.dumps(
            {
                "claims": doc["count"],
                "in_doubt": doc["doubt"],
                "waiting": doc["due"] - doc["doubt"],
                "signed": doc["count"] - doc["signed"],
                "files": len(files),
                "bytes": total,
                "removed": len([p for p in gone if p not in docs]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
