#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The owner corrects what a library document is, or where it belongs, in any chat, and its claims
follow (issue #800; spec #793, user story 10). Nothing here ships with the plugin.

    python3 library_correct.py FILE --index DIR --bank CLONE [--type TYPE] [--specialty CARD]
                               [--link ID ...] [--unlink ID ...] [--move FROM TO]
        "That one is a review, not a guideline": --type review.
        "This belongs under acid-base": --move <the sub-topic it stands under> <the right one>, or
        --link where it belongs there too. FILE is the document's file, by name; DIR holds
        `library.db` of the private index; CLONE is a clone of the private bank.

The word is kept in the bank (`passes/corrections.jsonl`). The passes read it at once over the
index (`library_format.correct_onto`), and the next "update the library" puts it into the record
(`library_records.py update --bank`). In the same step the document's claims change:
- another type gives them that type, its tier and its mark; id, history and signature stay. What
  they may do follows from the tier when a round next reads the bank. Corrected to more trust,
  they are due to be read again (`passes/reread.jsonl`, `article_watch.py due`);
- --move takes the claims filed under FROM, with their readings, to TO.
Commits and pushes nothing. Prints one line for the owner, and ids. Python 3.8+, standard library
only; the files `article_watch.py` loads beside it."""

import argparse
import datetime as dt
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
from article_watch import REREAD, append, documents, live  # noqa: E402
from library_articles import private_bank  # noqa: E402
from library_records import Blueprint, link_problem  # noqa: E402
from passage_common import cf, ei  # noqa: E402


def the_document(docs, name):
    name = name.replace(os.sep, "/")
    found = [d for d in docs if d.get("file") == name]
    found = found or [d for d in docs if os.path.basename(str(d.get("file"))) == name]
    if len(found) != 1:
        raise ValueError("%d documents named %s: give its path in the library" % (len(found), name))
    return found[0]


def is_of(c, d):
    """Whether a claim was read from the library document `d`."""
    if c.get("origin") != "library":
        return False
    key = ei().tag_key
    titles = {key(t) for t in [d.get("tag"), d.get("title")] + list(d.get("also") or []) if t}
    return bool(d.get("url") and c.get("url") == d["url"]) or (
        key((c.get("source") or {}).get("title")) in titles
    )


def read_folder(bank, name):
    """{path: its lines, read} of the bank's `claims` or `readings`."""
    pattern = os.path.join(glob.escape(bank), name, "*", "*.jsonl")
    return {p: pc.load_jsonl([p]) for p in sorted(glob.glob(pattern))}


def write_changed(before, after, line):
    for path in sorted(after):
        if before.get(path) != after[path]:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("".join(line(x).rstrip("\n") + "\n" for x in after[path]))


def follow(bank, d, kind, move, day):
    """The claims of document `d` changed in the bank: (changed ids, moved ids, ids to be read
    again). Nothing is written when one would not stand."""
    claims, readings = read_folder(bank, "claims"), read_folder(bank, "readings")
    tier = ei().lf.LIBRARY_TYPES.get(kind)
    new, changed, again, home = {p: [] for p in claims}, [], [], {}
    for path, cs in claims.items():
        for c in cs:
            to = path
            if is_of(c, d) and live(c):
                was, c = c, dict(c)
                if kind and (c.get("type"), c["tier"]) != (kind, tier):
                    c.update(type=kind, tier=tier)
                    c.pop("endorsed", None)
                    if tier > 1:  # a guideline needs no mark that a physician chose it
                        c["endorsed"] = True
                    changed.append(c["id"])
                    if tier < was["tier"]:
                        again.append(c)
                if move and move[0] in (c["point"], c["point"].split("#")[0]):
                    c["point"] = move[1]
                    to = os.path.join(bank, *cf().bank_path(move[1]).split("/"))
                    home[was["point"].split("#")[0], c["id"]] = move[1]
                wrong = cf().claim_problems(c)
                if wrong:
                    raise ValueError("claim %s would not stand: %s" % (c["id"], "; ".join(wrong)))
            new.setdefault(to, []).append(c)
    new_readings = {p: [] for p in readings}
    for path, rs in readings.items():
        for r in rs:
            point, to = home.get((str(r.get("point")).split("#")[0], r.get("claim"))), path
            if point:
                r = dict(r, point=point)
                to = os.path.join(bank, *cf().bank_readings_path(point).split("/"))
            new_readings.setdefault(to, []).append(r)
    write_changed(claims, new, cf().claim_line)
    write_changed(readings, new_readings, cf().claim_reading_line)
    why = {"since": day, "why": "its source was corrected to %s" % kind}
    append(bank, REREAD, [dict(why, claim=c["id"], point=c["point"]) for c in again])
    return sorted(changed), sorted(i for _, i in home), sorted(c["id"] for c in again)


def correct(a, bank, bp, now):
    path = os.path.join(bank, ei().lf.CORRECTIONS_FILE)
    earlier = pc.load_jsonl([path]) if os.path.isfile(path) else []
    d = ei().lf.correct_onto(the_document(documents(a.index), a.file), earlier)
    link, unlink = list(a.link), list(a.unlink)
    if a.move:
        if a.move[0] not in (d.get("subtopics") or []) + (d.get("points") or []):
            raise ValueError("%s is not linked to %s" % (d["file"], a.move[0]))
        link, unlink = link + [a.move[1]], unlink + [a.move[0]]
    if not (a.type or a.specialty or link or unlink):
        raise ValueError("say what to correct: --type, --specialty, --link, --unlink or --move")
    wrong = link_problem([i for i in link if "#" not in i], [i for i in link if "#" in i], bp)
    if not wrong and a.specialty and a.specialty not in bp.domains:
        wrong = "specialty must be one of %s" % ", ".join(bp.domains)
    if wrong:
        raise ValueError(wrong)
    changed, moved, again = follow(bank, d, a.type, a.move, now[:10])
    line = {"at": now, "type": a.type, "specialty": a.specialty, "link": link, "unlink": unlink}
    line = {k: v for k, v in line.items() if v}
    append(bank, ei().lf.CORRECTIONS_FILE, [dict(line, sha=d["sha"])])
    told = []
    if a.type:
        was = d.get("type") or "not known"
        told.append("%s, was %s: %d claims changed" % (a.type, was, len(changed)))
    if again:
        told.append("%d to be read again" % len(again))
    if a.move:
        told.append("%d claims moved from %s to %s" % ((len(moved),) + tuple(a.move)))
    if a.link:
        told.append("linked to " + ", ".join(a.link))
    if a.unlink:
        told.append("no longer linked to " + ", ".join(a.unlink))
    if a.specialty:
        told.append("specialty " + a.specialty)
    said = {"ok": True, "line": "%s: %s" % (d["file"], "; ".join(told))}
    return dict(said, changed=changed, moved=moved, to_read_again=again)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file")
    ap.add_argument("--index", required=True)
    ap.add_argument("--bank", required=True)
    ap.add_argument("--blueprint")
    ap.add_argument("--type", choices=list(ei().lf.LIBRARY_TYPES))
    ap.add_argument("--specialty")
    ap.add_argument("--link", nargs="*", default=[])
    ap.add_argument("--unlink", nargs="*", default=[])
    ap.add_argument("--move", nargs=2, metavar=("FROM", "TO"))
    ap.add_argument("--now", help="the time of the correction (default: now, UTC)")
    a = ap.parse_args(argv)
    now = a.now or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        path = ei().blueprint_path(a.blueprint)
        if not path:
            raise ValueError("no blueprint.json beside this file: give --blueprint")
        said = correct(a, private_bank(a.bank), Blueprint(path), now)
    except ValueError as e:
        said = {"ok": False, "error": str(e)}
    print(json.dumps(said, ensure_ascii=False, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
