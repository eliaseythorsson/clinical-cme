# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What the lead of a run watches: what each step costs, what went wrong, and files that lie where
no other agent looks.

`tokens RUN --add w012=183000 ...` notes what an agent used, as its report says (a later number for
the same agent replaces the earlier; `--step` for one that took no jobs from the queue, such as an
auditor). `tokens RUN` shares each agent's tokens among the jobs it was given, by their words, and
gives them per step and per part. It is an estimate: nobody measures a single job. When ten settled
parts or more are known and their mean for reading, reviewing and twins is above 180,000 (owner,
2026-12-24), it stops the queue and exits 1: show the owner what each step costs and prevents.

`problems RUN [BATCH]` adds up the problem logs of the workers, the commonest first, and names lines
that are not in the one format. The lead reads it at the end of each batch.

`strays RUN` names files that lie outside the places `layout.py` lists: in the run folder, in a
batch, loose in a `work/` folder, and in the machine's folder for temporary files. It deletes
nothing."""

import collections
import glob
import json
import os
import re
import tempfile
import time

from .base import load, read_json
from .layout import batches, setting
from .state import settled

MOST = 180000  # tokens a part for reading and reviewing (owner, 2026-12-24)
ENOUGH = 10  # settled parts before a mean is one
STEPS = {"R": "reading", "T": "twins", "W": "transcribing", "V": "checking transcriptions"}
COUNTED = ("reading", "review", "twins")  # of these the limit speaks

RUN_FILES = {
    "run.json", "BATCHES", "STOP", "LIMIT.json", "KEPT.json", "LEFTOUT.md", "notices.jsonl",
    "errors.log", "lock", "advlock", "savelock", "settlelock", "heartbeat", "saved.json", "handed.jsonl",
    "tokens.jsonl", "sources.json", "skip.json", "blueprint.json", "private_titles.json",
}  # fmt: skip
RUN_FOLDERS = {
    "idx", "pics", "prose", "fixes", "todo", "safe", "place", "audit", "problems", "trial", "work",
    "inputs", "bank",
}  # fmt: skip
BATCH_FILES = {
    "meta.json", "assigned.json", "hist.json", "amend.jsonl", "DONE", "CLOSED.json",
}  # fmt: skip
BATCH_FOLDERS = {
    "in", "ref", "out", "r1", "r2", "r3", "r4", "sheets", "rev", "log", "final", "left", "dups",
    "sorting", "filed", "work", "chk", "bank", "judged", "extra", "bad", "searched",
}  # fmt: skip
RESULTS = re.compile(r"D\d{3,}(?:-\d+)?(?:\.\d)?(?:\.[A-Z])?\.jsonl")
LOOSE = (".py", ".sh", ".json", ".jsonl", ".txt", ".md", ".jpg", ".png")


# ---------------------------------------------------------------- tokens


def step_of(role):
    if role[0] in "AB" and role[1:].isdigit():
        return "review, round " + role[1:]
    return STEPS.get(role, role)


def costs(run):
    """({step: tokens}, {(batch, part): tokens for reading and reviewing}, workers unknown)."""
    used = {r["w"]: r for r in load(os.path.join(run, "tokens.jsonl"))}
    jobs = collections.defaultdict(list)
    for r in load(os.path.join(run, "handed.jsonl")):
        jobs[r["w"]].append(r)
    steps, parts, open_parts = collections.Counter(), collections.Counter(), set()
    documents = {}
    for name in batches(run):
        meta = read_json(os.path.join(run, name, "meta.json"), {"docs": {}})
        documents[name] = {d: x["units"] for d, x in meta["docs"].items()}
    for w, rows in jobs.items():
        words = sum(max(r["words"], 1) for r in rows)
        for r in rows:
            step = step_of(r["role"])
            units = documents.get(r["batch"], {}).get(r["name"], [r["name"]])  # a twins job
            here = [(r["batch"], u) for u in units]
            if not step.startswith(COUNTED):
                here = []
            if w not in used:
                open_parts |= set(here)
                continue
            share = float(used[w]["tokens"]) * max(r["words"], 1) / words
            steps[step] += share
            for part in here:
                parts[part] += share / len(here)
    for w, r in used.items():
        if w not in jobs:
            steps[r.get("step") or "not from the queue"] += r["tokens"]
    known = {p: n for p, n in parts.items() if p not in open_parts}
    return steps, known, sorted(set(jobs) - set(used))


def token_report(run, most=MOST):
    steps, parts, unknown = costs(run)
    metas = {b: read_json(os.path.join(run, b, "meta.json"), {}) for b in {b for b, _ in parts}}
    done = {
        (b, u): n
        for (b, u), n in parts.items()
        if settled(os.path.join(run, b), u, metas[b]["units"][u]["code"])
    }
    mean = sum(done.values()) / len(done) if done else None
    return {
        "tokens by step": {k: int(round(n)) for k, n in sorted(steps.items())},
        "settled parts known": len(done),
        "tokens a part": None if mean is None else int(round(mean)),
        "parts above the limit": sum(n > most for n in done.values()),
        "agents without a number": unknown,
        "above the limit": len(done) >= ENOUGH and mean > most,
    }


# ---------------------------------------------------------------- problems


def problems(run, batch=None):
    """([{"problem", "seen", "where", "fix"}], [lines not in the format])."""
    sums, bad = {}, []
    for path in sorted(glob.glob(os.path.join(run, "problems", "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        for at, raw in enumerate(lines, 1):
            if not raw.strip():
                continue
            try:
                r = json.loads(raw)
                where, what, seen = r["where"], r["problem"], r.get("seen", 1)
                if not (isinstance(where, str) and isinstance(what, str) and type(seen) is int):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                bad.append("%s line %d" % (os.path.basename(path), at))
                continue
            if batch and re.split(r"[/ ]", where.strip())[0] != batch:
                continue
            row = sums.setdefault(what.strip(), {"problem": what.strip(), "seen": 0, "where": []})
            row["seen"] += seen
            row["where"].append(where)
            if r.get("fix"):
                row.setdefault("fix", r["fix"])
    return sorted(sums.values(), key=lambda r: -r["seen"]), bad


# ---------------------------------------------------------------- files elsewhere


def _loose(folder, files, folders):
    """What a folder holds beside the names it may hold."""
    if not os.path.isdir(folder):
        return []
    out = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name not in (folders if os.path.isdir(path) else files) and not name.endswith(".tmp"):
            out.append(path)
    return out


def _loose_files(folder):
    return [p for p in _loose(folder, set(), set()) if os.path.isfile(p)]


def strays(run, hours=24, elsewhere=None, now=None):
    """[path] of files where no other agent looks."""
    names = set(batches(run))
    own = [setting(run, k) for k in read_json(os.path.join(run, "run.json"), {})]
    own = {os.path.relpath(p, run).split(os.sep)[0] for p in own if p}
    out = _loose(run, RUN_FILES | own, RUN_FOLDERS | names | own)
    out += _loose_files(os.path.join(run, "work"))
    for name in sorted(names):
        folder = os.path.join(run, name)
        out += _loose(folder, BATCH_FILES, BATCH_FOLDERS)
        out += _loose_files(os.path.join(folder, "work"))
        for sub in ("out", "rev", "chk"):
            found = _loose(os.path.join(folder, sub), set(), set())
            out += [p for p in found if not RESULTS.fullmatch(os.path.basename(p))]
    since = (now or time.time()) - hours * 3600
    elsewhere = elsewhere or tempfile.gettempdir()
    if not os.path.realpath(run).startswith(os.path.realpath(elsewhere) + os.sep):
        for path in glob.glob(os.path.join(elsewhere, "*")):
            if path.endswith(LOOSE) and os.path.isfile(path) and os.path.getmtime(path) > since:
                out.append(path)
    return out


# ---------------------------------------------------------------- commands


def _tokens_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--add", nargs="+", default=[], metavar="AGENT=TOKENS")
    p.add_argument(
        "--limit", type=int, default=MOST, help="tokens a part; higher: the owner's word"
    )
    p.add_argument("--step", help="what an agent did that took no jobs from the queue")


def _tokens(a):
    rows = []
    for x in a.add:
        m = re.fullmatch(r"([\w-]+)=(\d[\d,_]*)", x)
        if not m:
            raise SystemExit("not AGENT=TOKENS: %s" % x)
        row = {
            "w": m.group(1),
            "tokens": int(re.sub("[,_]", "", m.group(2))),
            "t": int(time.time()),
        }
        rows.append(dict(row, **({"step": a.step} if a.step else {})))
    with open(os.path.join(a.folder, "tokens.jsonl"), "a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    got = token_report(a.folder, a.limit)
    print(json.dumps(got))
    if got["above the limit"]:
        open(os.path.join(a.folder, "STOP"), "w", encoding="utf-8").close()
        print("STOPPED: a part costs more than %d. Show the owner what each step costs." % a.limit)
        return 1
    return 0


def _problems_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batch", nargs="?")


def _problems(a):
    rows, bad = problems(a.folder, a.batch)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    for b in bad:
        print("NOT IN THE FORMAT " + b)
    return 1 if bad else 0


def _strays_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--hours", type=float, default=24, help="how old a temporary file may be")


def _strays(a):
    found = strays(a.folder, a.hours)
    for path in found:
        print(path)
    print(json.dumps({"files elsewhere": len(found)}))
    return 1 if found else 0


COMMANDS = {
    "tokens": (_tokens_args, _tokens, "what each step and each part costs"),
    "problems": (_problems_args, _problems, "the workers' problem logs, added up"),
    "strays": (_strays_args, _strays, "files that lie where no other agent looks"),
}
