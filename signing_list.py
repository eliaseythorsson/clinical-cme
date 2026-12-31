#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole of a private claims bank as a list the Signing view can read (#775, #841, ADR 0044).

A page cannot read a private repository, so the job that merges signatures into the bank writes the
bank out in small files and publishes them to the owner's own private page, beside the page's others:

    python3 signing_list.py --bank DIR --out DIR [--merged ISO] [--page FILES.json]
                            [--before list.json] [--at ISO]
    python3 signing_list.py --take-off FILES.json
    python3 signing_list.py --answers ANSWERS.json --bank DIR

`--bank`: a checkout of the bank's `main`. `--merged`: through when the signatures made on the page
are in it (`merged` of the bank's state/deck_signing.json). `--page`: what list_files says of the page.
`--before`: the page's data/signing/list.json as it is; when it was made of the same commit of the bank
nothing is written. Under OUT/data/signing/:

    list.json            how many, in which order, an area and a kind for each claim, and the list's name
    <name>/c000.json …   the claims, PART_CLAIMS or more to a file, in the order they are shown
    <name>/w00.json …    the words of the claims, each with the places of the claims that hold it
    <name>/i00.json …    the place of each claim, by its id

and OUT/publish.json, {"calls": [{"files": [{"as", "path"}], "remove": [paths]}]}: one publish_files
for each, in this order. Mostly it is one. A list too large for one publish goes up in several, under a
name of its own; the last of them brings list.json, which names it, and only then do the files of the
list before go. So the page has a whole list at every moment. The number of files does not grow with the bank; their
size does. It prints counts and sizes only. The view (templates/folio/js/signing-list.js) opens list.json and
one or two files more for each ten claims.

`--take-off` prints {"calls"} that take every file of the list off the page: for a page that others can open.

**Decision points proposed to the owner (#808)** go with the list: those of the bank's
proposals/points.jsonl that are open, or approved and not in the blueprint yet, as `points` of list.json,
with the ids of the claims behind them. A bank without that file has none. With a line there that cannot be
read none is shown: it could be a rejection. His answers are proposals/<id> in the page's database: {id,
action: "approve", "reject" or null (undone), text: the words he approved, at}; the weekly task adds `read`,
from when he cannot take it back, and `refused`, why the bank did not take it.

`--answers` carries them into the checkout DIR with the bank's own tools/point_proposals.py, which decides.
ANSWERS.json: {"audience": get_artifact's `read`, "rules": as db_rules_get gives them, "since": of
deck/signing, "run": the time this run writes as `read`, "answers": [{"id", "updatedAt", "data"}] as listed
before this run marked any}. It prints {"mark": [ids to mark as read], "again": {id: why it is no answer of
his}}. The same file with "marked", the listing after that, carries them: {"done": {id: action}, "refused":
{id: why, for him to mend}, "failed": {id: why the tool could not}}. Whose an answer is is judged by the first
listing alone, since the mark renews `updatedAt`. Nothing counts unless the page and the collection are the owner's
alone. Only an open proposal is answered, so doing it again changes nothing, and it commits nothing.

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
import subprocess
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
PARTS_MAX = 160
WORD_FILES = 48
ID_FILES = 40
CALL_FILES = 250  # of the 256 files, and as many to remove, that one publish takes
CALL_BYTES = 48 * 2**20  # of its 64 MB
GONE = ("withdrawn", "lapsed")
KIND_ORDER = {"dose": 0, "threshold": 1}
OF_A_ROUND = ("rnd-", "exm-")  # how the id of a claim starts that a round wrote
KEPT = (
    "id",
    "point",
    "kind",
    "type",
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
PROPOSALS = "proposals/points.jsonl"  # as the bank's tools/point_proposals.py keeps them
POINT_KEPT = ("id", "subtopic", "text", "tag", "uncited", "claims", "state")
POINT_WAITS = ("open", "approved")
POINT_STATES = POINT_WAITS + ("rejected", "filed")
POINT_ID = re.compile(r"pp-[0-9a-f]{8}\Z")
ANSWERS = "proposals"  # the collection of the page's database
TOOL_SECONDS = 300
# how the bank's tool says that the answer itself will not do; any other reason is not his to mend
HIS_TO_MEND = ("the text: ", "the most a sub-topic may have", "approve it with --cme")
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
    """(claims, {(sub-topic, claim id): its readings}, the same: the days of its disputes) of the
    bank under `root`."""
    claims, readings, disputes = [], {}, {}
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
    path = os.path.join(root, *cme.BANK_DISPUTED.split("/"))
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            for (cid, sub), days in cme.dispute_days(fh.read()).items():
                disputes[sub, cid] = sorted(days)
    return claims, readings, disputes


def read_proposals(root):
    """The bank's proposals for new decision points, or None when a line cannot be read."""
    path, out = os.path.join(root, *PROPOSALS.split("/")), []
    if not os.path.isfile(path):
        return out
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    p = json.loads(line)
                    if not POINT_ID.match(p["id"]) or p["state"] not in POINT_STATES:
                        return None
                    if not all(isinstance(p[k], str) for k in ("subtopic", "text", "tag")):
                        return None
                    if type(p["uncited"]) is not int or p["uncited"] < 0:
                        return None
                    if not all(isinstance(c, str) for c in p["claims"]):
                        return None
                    out.append({k: p[k] for k in POINT_KEPT})
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return out


def entry(claim, readings, disputes=()):
    """What the view shows of a claim. A reading's round is left out, and a dispute is its day. All that
    puts the claim in doubt is there: a signature settles that and no more (claim_doubt). A reading that
    agreed with earlier words of it says nothing of these and is not shown (#906)."""
    out = {k: claim[k] for k in KEPT if claim.get(k) is not None}
    readings = [
        r for r in readings if r["verdict"] == "disagree" or cme.claim_reading_counts(claim, r)
    ]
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
    if disputes:
        out["disputes"] = list(disputes)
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


def build(claims, readings, disputes=None, merged=None, now=None, commit=None, points=()):
    """{path on the page: its document}. `points`: the proposals that wait, if any."""
    rows, marks = ordered(claims, readings)
    disputes = disputes or {}

    def shown(c):
        key = _sub(c), c["id"]
        return entry(c, readings.get(key, []), disputes.get(key, ()))

    size = max(PART_CLAIMS, -(-len(rows) // PARTS_MAX))
    areas = sorted({c["point"].split("-", 1)[0] for c in rows})
    kinds = sorted({c["kind"] for c in rows})
    if max(len(areas), len(kinds)) > len(CODES):
        raise ListRefused("more areas or kinds than the list has letters for")
    out = {}
    parts = [rows[i : i + size] for i in range(0, len(rows), size)]
    for n, part in enumerate(parts):
        out["c%03d.json" % n] = {"claims": [shown(c) for c in part]}
    texts, home = word_files(rows)
    for n, found in enumerate(texts):
        out["w%02d.json" % n] = {"words": found}
    ids = [{} for _ in range(ID_FILES)]
    for at, c in enumerate(rows):
        ids[id_file(c["id"])][c["id"]] = at
    for n, found in enumerate(ids):
        out["i%02d.json" % n] = {"ids": found}
    doc = {
        "kind": KIND,
        "v": VERSION,
        "generated": now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%XZ"),
        "merged": merged,
        "commit": commit,
        "count": len(rows),
        "part": size,
        **marks,
        "areas": areas,
        "kinds": kinds,
        "area": "".join(CODES[areas.index(c["point"].split("-", 1)[0])] for c in rows),
        "kindof": "".join(CODES[kinds.index(c["kind"])] for c in rows),
        "words": home,
    }
    if points:
        doc["points"] = list(points)
    said = hashlib.sha256(json.dumps(doc, sort_keys=True).encode("utf-8"))
    for path in sorted(out):
        said.update(json.dumps(out[path], sort_keys=True).encode("utf-8"))
    name = said.hexdigest()[:16]
    for part in out.values():  # a file of another list than the one opened is known by this
        part["list"] = name
    docs = {"%s/%s/%s" % (FOLDER, name, rel): part for rel, part in out.items()}
    return dict(docs, **{LIST: dict(doc, list=name)})


def chunks(rows, size):
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def calls(files, there):
    """The publishes that put `files` ([{"as", "path"}] with "bytes") on a page that holds the paths
    `there`: first those of the new list, then list.json with what is not of it going."""
    out, now, size = [], [], 0
    for f in [f for f in files if f["as"] != LIST]:
        if now and (len(now) >= CALL_FILES or size + f["bytes"] > CALL_BYTES):
            out, now, size = out + [{"files": now, "remove": []}], [], 0
        now, size = now + [{k: f[k] for k in ("as", "path")}], size + f["bytes"]
    head = next(f for f in files if f["as"] == LIST)
    head = {k: head[k] for k in ("as", "path")}
    if len(now) >= CALL_FILES or size + os.path.getsize(head["path"]) > CALL_BYTES:
        out, now = out + [{"files": now, "remove": []}], []
    new = {f["as"] for f in files}
    old = chunks([p for p in there if p not in new], CALL_FILES)
    out.append({"files": now + [head], "remove": old[0] if old else []})
    return out + [{"files": [], "remove": x} for x in old[1:]]


def paths_there(path):
    """The files of a list that the page holds, from what list_files said of it."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    rows = doc.get("files") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not all(isinstance(f, dict) and "path" in f for f in rows):
        raise ListRefused("%s is not what list_files says of a page" % os.path.basename(path))
    return sorted(f["path"] for f in rows if str(f["path"]).startswith(FOLDER + "/"))


def owners_alone(rules):
    """Whether the page's database lets only its owner read and write ANSWERS."""
    if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
        return False
    held = False
    for r in rules:
        path = str(r.get("path") or "").strip("/")
        if path in ("", ANSWERS) or path.startswith(ANSWERS + "/"):
            if r.get("read") != "owner" or r.get("write") != "owner":
                return False
            held = held or path in ("", ANSWERS)
    return held


def carry_answers(root, path):
    """The owner's answers in the file `path` (the docstring at the top): without `marked` what is to be
    marked as read and what he is asked again, with it what the bank's own tool made of each."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc = doc if isinstance(doc, dict) else {}
    since, run, first = doc.get("since"), doc.get("run"), doc.get("answers")
    marked = doc.get("marked", [])
    if doc.get("audience") != "owner" or not owners_alone(doc.get("rules")):
        raise ListRefused("the page and its answers are not the owner's alone: none counts")
    if not cme.claim_at_ok(since) or not cme.claim_at_ok(run):
        raise ListRefused("`since` and `run` are ISO times")
    if not isinstance(first, list) or not isinstance(marked, list):
        raise ListRefused("no list of answers")
    held = read_proposals(root)
    if held is None:
        raise ListRefused("%s has a line that cannot be read" % PROPOSALS)
    waits = {p["id"] for p in held if p["state"] == "open"}
    good, again = {}, {}
    for cid, at, a in answer_rows(first):
        if cid not in waits or not a.get("action") or a.get("refused"):
            continue
        # a mark renews `updatedAt`, so a listing with this run's own cannot say whose an answer is
        if cme.claim_at_key(a.get("read")) == cme.claim_at_key(run):
            raise ListRefused("`answers` was listed after this run's mark: give the one before it")
        if not cme.claim_at_ok(at) or cme.claim_at_key(at) <= cme.claim_at_key(since):
            again[cid] = "it was written before this page was set up for your answers alone"
        elif a.get("id") != cid or not tool_words(a):
            again[cid] = "it is not an answer as the page writes one"
        else:
            good[cid] = a
    if "marked" not in doc:
        return {"mark": sorted(c for c, a in good.items() if not a.get("read")), "again": again}
    out = {"done": {}, "refused": {}, "failed": {}}
    for cid, _, a in answer_rows(marked):
        if cid not in good or not a.get("read") or dict(a, read=None) != dict(good[cid], read=None):
            continue
        kind, said = ask_tool(root, tool_words(a))
        out[kind][cid] = a["action"] if kind == "done" else said
    return out


def answer_rows(rows):
    """(id, updatedAt, data) of each document of a listing."""
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("data"), dict):
            yield r["id"], r.get("updatedAt"), r["data"]


def tool_words(a):
    """What the bank's tool is told of the answer `a`, or None when it is none."""
    if a.get("action") == "approve" and isinstance(a.get("text"), str) and "\0" not in a["text"]:
        return ["approve", a["id"], "--text=" + a["text"]]
    return ["reject", a["id"]] if a.get("action") == "reject" else None


def ask_tool(root, say):
    """("done", None), ("refused", why) when the answer itself is at fault, or ("failed", why) for anything
    else: then the proposals are as they were, and the answer is carried again next time."""
    path = os.path.join(root, *PROPOSALS.split("/"))
    with open(path, "rb") as fh:
        was = fh.read()
    try:
        tool = [sys.executable, os.path.join("tools", "point_proposals.py")]
        done = subprocess.run(tool + say, cwd=root, capture_output=True, timeout=TOOL_SECONDS)
        said = json.loads(done.stdout.decode("utf-8"))
        if said["ok"] is True:
            return "done", None
        why = str(said["error"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        why = "the bank's point_proposals.py gave no answer (%s)" % type(e).__name__
    with open(path, "wb") as fh:
        fh.write(was)
    return "refused" if any(x in why for x in HIS_TO_MEND) else "failed", why


def commit_of(root):
    """The commit that the checkout `root` stands on, or None when it is none or has changes."""

    def git(*args):
        done = subprocess.run(["git", "-C", root, *args], capture_output=True, encoding="utf-8")
        return done.stdout.strip() if done.returncode == 0 else None

    if git("rev-parse", "--show-prefix") or git("status", "--porcelain") != "":
        return None
    return git("rev-parse", "HEAD")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bank", help="a checkout of the private bank's main")
    ap.add_argument("--out", help="an empty folder outside every clone")
    ap.add_argument("--merged", help="through when the page's signatures are in the bank, ISO")
    ap.add_argument("--page", help="what list_files says of the page, as JSON")
    ap.add_argument("--before", help="the page's list.json as it is now")
    ap.add_argument("--take-off", metavar="FILES", help="as --page: what takes the list off it")
    ap.add_argument("--answers", metavar="ANSWERS", help="his answers to proposed decision points")
    ap.add_argument("--at", help="the time now, ISO")
    args = ap.parse_args(argv)
    try:
        if args.take_off:
            found = chunks(paths_there(args.take_off), CALL_FILES)
            print(json.dumps({"calls": [{"files": [], "remove": x} for x in found]}))
            return 0
        if args.answers:
            if not args.bank:
                ap.error("--answers needs --bank")
            print(json.dumps(carry_answers(args.bank, args.answers), ensure_ascii=False))
            return 0
        return write(ap, args)
    except ListRefused as e:
        print("refused: %s" % e, file=sys.stderr)
        return 1


def write(ap, args):
    if not args.bank or not args.out:
        ap.error("--bank and --out, or --take-off, or --answers")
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
    there, was, commit = paths_there(args.page) if args.page else [], {}, commit_of(args.bank)
    if args.before:
        with open(args.before, encoding="utf-8") as fh:
            was = json.load(fh)
        if not isinstance(was, dict) or was.get("kind") != KIND:
            ap.error("--before: not a list of this kind")
    if commit and was.get("commit") == commit and was.get("v") == VERSION:
        print(json.dumps({"unchanged": True}))
        return 0
    held = read_proposals(args.bank)
    points = [p for p in held or () if p["state"] in POINT_WAITS]
    bank = read_bank(args.bank)
    docs = build(*bank, merged=args.merged, now=args.at, commit=commit, points=points)
    files = []
    for rel, doc in sorted(docs.items()):
        path = os.path.join(os.path.abspath(args.out), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
        files.append({"as": rel, "path": path, "bytes": os.path.getsize(path)})
    todo = calls(files, there)
    with open(os.path.join(args.out, "publish.json"), "w", encoding="utf-8") as fh:
        json.dump({"calls": todo}, fh, indent=1)
    doc = docs[LIST]
    said = {
        "claims": doc["count"],
        "in_doubt": doc["doubt"],
        "waiting": doc["due"] - doc["doubt"],
        "signed": doc["count"] - doc["signed"],
        "files": len(files),
        "bytes": sum(f["bytes"] for f in files),
        "calls": len(todo),
        "points": None if held is None else len(points),
    }
    print(json.dumps(said))
    return 0


if __name__ == "__main__":
    sys.exit(main())
