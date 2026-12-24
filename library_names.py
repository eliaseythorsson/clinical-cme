#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Names and folders for the documents of a library (issue #798, ADR 0046), after
`library_records.py` has recognised them. Part of "update the library"
(`docs/tasks/library-update.md`). Nothing here ships with the plugin.

    python3 library_names.py plan FOLDER [--blueprint blueprint.json]
        What `sort` would do, and nothing done: every move, old path and new, and what stays
        where it is with the reason. `plan` is the plan's mark.

    python3 library_names.py sort FOLDER [--shown PLAN] [--blueprint blueprint.json]
        A new article is named `<journal or series> <short title> <year>`, a new guideline by its
        tag, and every document goes into the folder of its specialty (the blueprint's domains;
        `Unsorted` where none is known). A document of the last built index at the first update
        keeps its file name (with no index, every file then there). Every file there at the
        first update is moved for the first time only with `--shown` and the mark of
        the plan the owner was shown: the run does nothing if the plan is another by now. New
        documents, and later moves, need none.

    python3 library_names.py undo FOLDER [--run RUN]
        Puts back what a run (by default the last one not undone) moved. What it puts back is
        not sorted again until its record is corrected (`library_records.py set`).

A move takes along what belongs to the file: its entry in `library.json` (with the "checked" mark)
and the kept reading of a model (`_rows/<name>.ai.jsonl`). Everything else in `_rows/` is kept by
the document's hash and needs no move. Nothing is ever overwritten or deleted: a name taken is
told apart with a number, a duplicate stays where it is, and so does a file the owner has moved
since. Each run is a file in `FOLDER/_records/moves/`, written whole before the first move, so a
run that was cut off is finished by the next command. Printed: file names and counts.
Python 3.8+, standard library only; `library_records.py` and what it loads beside it."""

import argparse
import datetime as dt
import fnmatch
import glob
import hashlib
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
from library_records import Blueprint, Folder, placeholders, put, read_whole, tidy  # noqa: E402
from passage_common import ei  # noqa: E402

UNSORTED = "Unsorted"
LONGEST = 120  # characters of a file's name without its ending


def real(folder, rel):
    return os.path.join(folder.path, *rel.split("/"))


def same(rel):
    """A path as a Mac's disk compares it: "A.pdf" and "a.pdf" are one name there."""
    return unicodedata.normalize("NFC", rel).casefold()


def reading_of(rel):
    """The path of the model's reading kept for the document `rel`."""
    lf = ei().lf
    return "%s/%s%s" % (lf.AI_FOLDER, os.path.splitext(rel)[0], lf.AI_SUFFIX)


def folder_names(bp):
    """{domain: its folder's name}, each once also where capitals do not count."""
    out, seen = {}, {UNSORTED.casefold()}
    for domain, name in bp.domains.items():
        name = tidy(name) or domain
        if name.casefold() in seen:
            name = "%s (%s)" % (name, domain)
        seen.add(name.casefold())
        out[domain] = name
    return out


def on_disk(folder, rel):
    """`rel` as the disk spells it: a folder that is there as "cardiology" is that folder on a
    Mac, whatever the plan calls it, and the file is then listed under it."""
    parts, here = [], folder.path
    for part in rel.split("/"):
        there = os.listdir(here) if os.path.isdir(here) else []
        if part not in there:
            part = next((x for x in sorted(there) if same(x) == same(part)), part)
        parts.append(part)
        here = os.path.join(here, part)
    return "/".join(parts)


def held(folder, rel):
    """Whether something has the path `rel`, on the disk or, by its placeholder, in iCloud."""
    path = real(folder, rel)
    away = os.path.join(os.path.dirname(path), ".%s.icloud" % os.path.basename(path))
    return os.path.lexists(path) or os.path.lexists(away)


def away(folder, rel):
    return held(folder, rel) and not os.path.lexists(real(folder, rel))


def bare(rel):
    """A path as `same` has it, without its ending: what a kept reading is found by."""
    return same(os.path.splitext(rel)[0])


def candidates(rec, where):
    """The paths a document may get, the best first; the one it has for a name to keep."""
    stem, ext = os.path.splitext(os.path.basename(rec["file"]))
    if rec.get("keeps_name"):
        yield "%s/%s%s" % (where, stem, ext)
        return
    stem = tidy(str(rec.get("tag") or "").replace("/", " "))[:LONGEST].strip(" .") or tidy(stem)
    yield "%s/%s%s" % (where, stem, ext.lower())
    for n in range(2, 1000):
        yield "%s/%s (%d)%s" % (where, stem, n, ext.lower())


def make_plan(folder, bp):
    """(moves, stay): [{"from", "to", "sha"}], and [{"file", "why"}] of the documents that are
    not in their place and are left."""
    names, moves, stay = folder_names(bp), [], []
    ignore = [str(p) for p in folder.told.get("ignore") or []]
    files = set(folder.files())
    away_ = placeholders(folder.path)
    # a name is taken with every ending it may have: a kept reading goes by the name alone
    taken = {}
    for f in list(files) + away_:
        taken.setdefault(bare(f), set()).add(f)
    recs = sorted((r for r in folder.records() if r["file"] in files), key=lambda r: r["file"])
    for f in sorted(files - {r["file"] for r in recs}):
        stay.append({"file": f, "why": "no record: a duplicate, or not recognised yet"})
    for f in away_:
        stay.append({"file": f, "why": "in iCloud only: download it first"})
    for rec in recs:
        rel = rec["file"]
        why = None
        if rec.get("duplicate_of"):
            why = "a duplicate of a document the library has"
        elif rec.get("pubmed") == "waiting" and not rec.get("keeps_name"):
            why = "PubMed has not answered: what it is, and its name, are not known yet"
        elif rec.get("placed") and same(rec["placed"]) != same(rel):
            why = "moved since it was sorted: left where it was put"
        elif away(folder, reading_of(rel)):
            why = "its kept reading is in iCloud only: download it first"
        elif len(taken[bare(rel)]) > 1 and held(folder, reading_of(rel)):
            why = "it shares its name, and a kept reading, with a file of another kind"
        if why:
            stay.append({"file": rel, "why": why})
            continue
        where = on_disk(folder, names.get(rec.get("specialty"), UNSORTED))
        to = None
        for path in candidates(rec, where):
            if same(path) == same(rel):
                to = rel
                break
            if bare(path) in taken and taken[bare(path)] != {rel}:
                continue
            new = reading_of(path)
            if not held(folder, path) and (
                same(new) == same(reading_of(rel)) or not held(folder, new)
            ):
                to = path
                break
        if to is None:
            why = "its name is taken in %s: it keeps its name, so it stays" % where
        elif any(fnmatch.fnmatch(to, p) or fnmatch.fnmatch(to.split("/")[-1], p) for p in ignore):
            why = "its new name is one library.json says to ignore"
        if why:
            stay.append({"file": rel, "why": why})
        elif to != rel:
            taken.setdefault(bare(to), set()).add(to)
            moves.append({"from": rel, "to": to, "sha": rec["sha"]})
    return moves, stay


def mark_of(moves):
    text = json.dumps(moves, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- runs


def runs(folder):
    """[(path, run)] of the runs on record, the oldest first."""
    found = sorted(glob.glob(os.path.join(glob.escape(folder.private("moves")), "*.json")))
    return [(p, read_whole(p, {})) for p in found]


def write_run(path, run):
    put(path, json.dumps(run, indent=1, ensure_ascii=False) + "\n")


def new_run(folder, moves, **more):
    """A run on record before its first move."""
    number = 1 + max([int(r["run"]) for _, r in runs(folder)] or [0])
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    run = dict({"run": number, "at": now, "done": False, "moves": moves}, **more)
    path = folder.private(os.path.join("moves", "%04d.json" % number))
    write_run(path, run)
    return path, run


def step(folder, old, new, sha=None):
    """One file moved, never onto another. True when `new` holds it afterwards; a step done
    before is done."""
    a, b = real(folder, old), real(folder, new)
    if os.path.lexists(b):
        return not os.path.lexists(a) and (sha is None or ei().file_sha(b) == sha)
    if not os.path.isfile(a) or (sha is not None and ei().file_sha(a) != sha):
        return False
    os.makedirs(os.path.dirname(b), exist_ok=True)
    os.rename(a, b)
    return True


def move_pair(folder, m):
    """One document and its kept reading, both or neither. Gives why it could not be done, or
    None. OSError only where the document moved, its reading could not and the document could
    not be put back: the run then stays open, and the next command goes on with it."""
    old, new = reading_of(m["from"]), reading_of(m["to"])
    if same(old) == same(new):
        old = None
    # a reading that could not follow would be lost to its document
    if old and os.path.lexists(real(folder, old)) and held(folder, new):
        return "a kept reading lies in the place of its own"
    try:
        if not step(folder, m["from"], m["to"], m["sha"]):
            return "gone, changed, or its place is taken"
    except OSError as e:
        return "refused: %s" % (e.strerror or type(e).__name__)
    if old and os.path.lexists(real(folder, old)):
        try:
            step(folder, old, new)
        except OSError as e:
            os.rename(real(folder, m["to"]), real(folder, m["from"]))
            return "refused: its kept reading, %s" % (e.strerror or type(e).__name__)
    return None


def carry_out(folder, path, run):
    """Does the moves of a run on record, from its start or from where it was cut off, then the
    entries of library.json, in one write. A move that cannot be done is marked with `why`."""
    by_sha = {r["sha"]: r for r in folder.records()}
    for m in run["moves"]:
        why = move_pair(folder, m)
        if why:
            m["why"] = why
            continue
        m.pop("why", None)
        rec = by_sha.get(m["sha"])
        if rec is not None:
            # the path as the disk gives it back, by which the build looks for the entry. After
            # an undo the record still says where the run had put it: `make_plan` then leaves
            # it alone, as it does a file the owner has moved
            rec["file"] = on_disk(folder, m["to"])
            rec["placed"] = m["from"] if run.get("undoes") else rec["file"]
    folder.save()
    run["done"] = True
    write_run(path, run)
    return run


def finish(folder):
    """Finishes a run that was cut off."""
    for path, run in runs(folder):
        if not run.get("done"):
            carry_out(folder, path, run)


def told(run, stay=()):
    return {
        "ok": True,
        "run": run["run"],
        "moved": [{"from": m["from"], "to": m["to"]} for m in run["moves"] if not m.get("why")],
        "failed": [{"file": m["from"], "why": m["why"]} for m in run["moves"] if m.get("why")],
        "stay": list(stay),
    }


def sort(folder, bp, shown=None):
    finish(folder)
    moves, stay = make_plan(folder, bp)
    if not moves:
        return {"ok": True, "moved": [], "failed": [], "stay": stay}
    mark = mark_of(moves)
    # `keeps_name`, true or false, is on every file that was here before the first update
    placed = {r["sha"] for r in folder.records() if "placed" in r or "keeps_name" not in r}
    if shown != mark and (shown or not placed >= {m["sha"] for m in moves}):
        why = "is not the plan now" if shown else "is needed"
        raise ValueError(
            "this moves files the owner had before: --shown %s. Run `plan`, show him its moves, "
            "and after his yes give its mark" % why
        )
    return told(carry_out(folder, *new_run(folder, moves)), stay)


def back_already(folder, m):
    """Whether an earlier undo has put this document back."""
    a, b = (real(folder, m[k]) for k in ("from", "to"))
    return os.path.isfile(a) and not os.path.lexists(b) and ei().file_sha(a) == m["sha"]


def undo(folder, number=None):
    finish(folder)
    # what the disk refused to put back may be tried again: such a run is not undone yet
    undone = {
        r["undoes"]
        for _, r in runs(folder)
        if r.get("undoes") and not any(m.get("why", "").startswith("refused") for m in r["moves"])
    }
    open_ = [r for _, r in runs(folder) if not r.get("undoes") and r["run"] not in undone]
    open_ = [r for r in open_ if not all(m.get("why") for m in r["moves"])]
    found = [r for r in open_ if number in (None, r["run"])]
    if not found:
        raise ValueError("no run to undo" if number is None else "no run %s to undo" % number)
    run = found[-1]
    back = [
        {"from": m["to"], "to": m["from"], "sha": m["sha"]}
        for m in reversed(run["moves"])
        if not m.get("why") and not back_already(folder, m)
    ]
    return dict(
        told(carry_out(folder, *new_run(folder, back, undoes=run["run"]))), undid=run["run"]
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "sort", "undo"):
        p = sub.add_parser(name)
        p.add_argument("folder")
        if name != "undo":
            p.add_argument("--blueprint")
    sub.choices["sort"].add_argument("--shown", help="the mark of the plan the owner was shown")
    sub.choices["undo"].add_argument("--run", type=int)
    a = ap.parse_args(argv)
    try:
        if not os.path.isdir(a.folder):
            raise ValueError("%s is not a folder" % a.folder)
        folder = Folder(a.folder)
        if not folder.records():
            raise ValueError("no records: run library_records.py update first")
        if a.cmd == "undo":
            said = undo(folder, a.run)
        else:
            path = ei().blueprint_path(a.blueprint)
            if not path:
                raise ValueError("no blueprint.json beside this file: give --blueprint")
            if a.cmd == "sort":
                said = sort(folder, Blueprint(path), a.shown)
            else:
                moves, stay = make_plan(folder, Blueprint(path))
                said = {
                    "ok": True,
                    "plan": mark_of(moves),
                    "count": len(moves),
                    "moves": [{"from": m["from"], "to": m["to"]} for m in moves],
                    "stay": stay,
                }
    except (OSError, ValueError) as e:
        said = {"ok": False, "error": str(e)}
    print(json.dumps(said, ensure_ascii=False, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
