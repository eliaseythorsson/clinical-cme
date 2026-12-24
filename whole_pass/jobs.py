# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The queue of a run: which agent reads what next. Agents cannot start agents, and many at once
waited on one lock, so one process settles rounds and prints sheets (`advance`), and each worker
asks for its next assignment (`next`), one at a time.

`batch RUN NAME` makes a batch of documents that no batch holds yet, those that most decision
points name first; a document whose text lost signs waits for `--with-lost-signs`.

`next RUN WORKER` prints one assignment (role, brief, units, the check to run) or `WAIT` or
`FINISHED`. A worker never gets a second role on a unit, so no one judges what it wrote or judged;
what is handed out and not done after 45 minutes is handed out again; the nearest to its end goes
first. It starts `advance` when none is alive, unless `--no-advance`. A worker whose own file still
fails its check gets `YOURS FIRST` with the parts, and nothing new.

`advance RUN` sets duplicates aside, settles the rounds whose verdicts are in, prints the sheets of
the next, lists twins; for about 25 minutes, or once with `--once`. A verdict file with a fault
goes to `bad/` after 15 minutes and its unit back to the queue.

`keep RUN w98 w99` keeps workers back for the end, since the last parts need reviewers who have not
seen them: until every part is read `next` tells them `TOO EARLY`, and `status` says when to start
them. `next` also starts `save` (`saving.py`) when the last one is an hour old, and notes each job in
`handed.jsonl` (`watch.py`).

`status RUN` counts, and says which jobs show no file 20 minutes after they were handed out.
`limit RUN BATCH ... [--docs D001 ...] [--parts N]`: the queue hands out only the unsettled parts of
these, then every worker ends; `limit RUN --clear` lifts it. `stop RUN`: every worker gets
`FINISHED` when it next asks and ends after the job in hand; `stop RUN --clear` goes on."""

import collections
import json
import os
import sqlite3
import subprocess
import sys
import time
import traceback

from .alike import dedupe_documents
from .base import (
    ROOT,
    ROUNDS,
    digest,
    ei,
    gated,
    load,
    path_of,
    pc,
    read_json,
    rpath,
)
from .checker import checkers
from .layout import (
    add_batch,
    add_lines,
    bank_for,
    batches,
    blueprint_for,
    index_for,
    is_pictures,
    limits,
    locked,
    put_json,
    run_of,
    setting,
    short_rounds,
)
from .pictures import held_back, list_captions, transcribed, wanted_pages, words_transcribed
from .review import make_sheets, needs_no_reviewer, settle_unit, sheet_alone, verdicts
from .saving import is_due, minutes_since, trouble
from .state import document_settled, settled
from .twins import make_twin_sheets, verdicts_of
from .units import linked_subtopics, make_units, subtopics

STALE = 45 * 60  # seconds after which an assignment is given again
FAULTY = 15 * 60  # seconds a verdict file with a fault may wait for its reviewer
CAP = 20000  # words of one assignment at most: more, and an agent runs out of room
PICTURE = 2500  # words that opening the picture of a page of tables counts for
SILENT = 20 * 60  # seconds without a file after which a job is named
AT_ONCE = 6  # batches open to the queue at a time
SIZE = 70  # parts of a batch
ALIVE = 1500  # seconds one `advance` runs
RANK = {"T": 0, "A3": 0, "B3": 0, "A2": 1, "B2": 1, "A1": 2, "B1": 2, "R": 3}
BRIEFS = os.path.join(ROOT, "docs", "whole-pass")


def meta_of(folder):
    return read_json(os.path.join(folder, "meta.json"), {"docs": {}, "units": {}})


def vote_path(folder, unit, n, which):
    return os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))


def is_done(folder):
    return os.path.isfile(os.path.join(folder, "DONE"))


# ---------------------------------------------------------------- what is to be done


def twin_pairs(folder, doc):
    """How many pairs a document's twin sheet holds; None before it is made."""
    path = os.path.join(folder, "sheets", doc + ".T.txt")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return int(fh.readline().split("|")[1].split()[0])


def open_jobs(folder, meta, only=None, wanted=None):
    """[(role, unit or document)] still to be done in a batch, in the order they stand. Role
    `wait`: what `advance` must do first; role `page`: a part whose page has no picture or no
    transcription yet. `wanted`: the pages worth a transcription, when the caller has them."""
    jobs = every_job(folder, meta, only)
    back = held_back(run_of(folder), folder, meta, wanted)
    if not back:
        return jobs
    tables = is_pictures(folder, meta)
    return [("page" if u in back and (role == "R" or tables) else role, u) for role, u in jobs]


def every_job(folder, meta, only=None):
    """`open_jobs`, whatever pages are missing."""
    out = []
    for unit, x in meta["units"].items():
        if only is not None and unit not in only:
            continue
        if not os.path.isfile(rpath(folder, 1, unit)):
            out.append(("R", unit))
            continue
        if not os.path.isfile(os.path.join(folder, "dups", x["doc"] + ".jsonl")):
            # nothing to do while the document has parts to read; else the duplicates are next
            continue
        for n in range(1, ROUNDS + 1):
            if os.path.isfile(path_of(folder, "log", unit, n)):
                continue
            claims = load(rpath(folder, n, unit))
            if n > 1 and not claims:
                break
            for which in ("A", "B") if any(map(gated, claims)) else ("A",):
                if os.path.isfile(vote_path(folder, unit, n, which)):
                    continue
                sheet = os.path.join(folder, "sheets", "%s.%d.%s.txt" % (unit, n, which))
                out.append((which + str(n) if os.path.isfile(sheet) else "wait", unit))
            break
    for doc in meta["docs"]:
        if document_settled(folder, meta, doc):
            pairs = twin_pairs(folder, doc)
            if pairs is None:
                out.append(("wait", doc))
            elif pairs and not os.path.isfile(verdicts_of(folder, doc)):
                out.append(("T", doc))
    return out


def weight(folder, meta, role, name):
    """The words an assignment costs its reader, roughly."""
    if role == "T":
        return (twin_pairs(folder, name) or 0) * 70
    sheet = os.path.join(folder, "sheets", "%s.%s.%s.txt" % (name, role[-1], role[0]))
    if role[-1] in "23" and sheet_alone(folder, name, int(role[-1]), role[0]):
        with open(sheet, encoding="utf-8") as fh:
            return len(fh.read().split())
    x = meta["units"][name]
    words = x["words"] + x.get("context_words", 0)
    tables = len(x["pages"]) if is_pictures(folder, meta) else 0
    if not tables:  # a page of text whose tables are transcribed: the reader opens these too
        words += words_transcribed(run_of(folder), x)
    later = 0.6 if role[-1] in "23" else 1  # the cited pages, not the whole unit
    return (words + PICTURE * tables) * later


def open_batches(run):
    return [b for b in batches(run) if not is_done(os.path.join(run, b))][:AT_ONCE]


def take(run, worker, now=None):
    """(role, batch folder, [units]) for a worker, noted as handed out; or ("WAIT" or "FINISHED",
    None, [])."""
    now = now or time.time()
    if os.path.exists(os.path.join(run, "STOP")):
        return "FINISHED", None, []
    if worker in kept_back(run) and not at_the_end(run):
        return "TOO EARLY", None, []
    limit, best, waiting = limits(run), None, False
    wanted = {(r["doc"], r["page"]) for r in wanted_pages(run)}
    for name in open_batches(run):
        folder = os.path.join(run, name)
        meta = meta_of(folder)
        given = read_json(os.path.join(folder, "assigned.json"), {})
        seen = set(read_json(os.path.join(folder, "hist.json"), {}).get(worker, []))
        jobs = open_jobs(folder, meta, None if limit is None else limit.get(name, set()), wanted)
        if not jobs and all_settled(folder, meta):
            with open(os.path.join(folder, "DONE"), "w", encoding="utf-8") as fh:
                fh.write("x")
            continue
        waiting = waiting or bool(jobs) or half_read(folder, meta)
        free = [
            (role, u)
            for role, u in jobs
            if role not in ("wait", "page")
            and u not in seen
            and now - given.get(role + " " + u, {}).get("t", 0) >= STALE
        ]
        if free:
            rank = min(RANK[role] for role, _ in free)
            if best is None or rank < best[0]:
                best = (rank, folder, meta, free, given)
    if best is None:
        return ("WAIT" if waiting else "FINISHED"), None, []
    rank, folder, meta, free, given = best
    role = next(r for r, _ in free if RANK[r] == rank)
    units, n, rows = [], 0, []
    for r, u in free:
        if r != role:
            continue
        w = weight(folder, meta, role, u)
        if units and n + w > CAP:
            break
        units.append(u)
        n += w
        job = {"t": int(now), "w": worker, "batch": os.path.basename(folder), "role": role}
        rows.append(dict(job, name=u, words=int(w)))
    hist = read_json(os.path.join(folder, "hist.json"), {})
    hist.setdefault(worker, []).extend(units)
    put_json(os.path.join(folder, "hist.json"), hist)
    given.update({role + " " + u: {"w": worker, "t": int(now)} for u in units})
    put_json(os.path.join(folder, "assigned.json"), given)
    add_lines(os.path.join(run, "handed.jsonl"), rows)
    return role, folder, units


def not_right(run, worker, now=None):
    """["batch/unit"] of the jobs a worker was given and has written, whose check does not pass: it
    asked for the next one too early. What it has not begun, or gave up long ago, is not named."""
    now, out = now or time.time(), []
    for name in open_batches(run):
        folder = os.path.join(run, name)
        meta, of = meta_of(folder), checkers(folder, None, pc.today())
        for job, x in read_json(os.path.join(folder, "assigned.json"), {}).items():
            role, unit = job.split(" ")
            if x["w"] != worker or role == "T" or now - x["t"] >= STALE:
                continue
            if not os.path.isfile(result_of(folder, role, unit)):
                continue
            if role == "R":  # its check writes r1/ when nothing fails
                bad = not os.path.isfile(rpath(folder, 1, unit))
            elif load(path_of(folder, "log", unit, int(role[1:]))):
                bad = False
            else:
                n, checker = int(role[1:]), of(meta["units"][unit]["doc"])
                bad = verdicts(checker, folder, unit, n, role[0], load(rpath(folder, n, unit)))[2]
            if bad:
                out.append("%s/%s" % (name, unit))
    return out


def kept_back(run):
    return read_json(os.path.join(run, "KEPT.json"), [])


def at_the_end(run):
    """Whether nothing is left to be read for the first time in the open batches."""
    limit = limits(run)
    for name in open_batches(run):
        folder = os.path.join(run, name)
        only = None if limit is None else limit.get(name, set())
        if any(role == "R" for role, _ in every_job(folder, meta_of(folder), only)):
            return False
    return True


def result_of(folder, role, name):
    """The file a job ends in."""
    if role == "R":
        return os.path.join(folder, "out", name + ".jsonl")
    if role == "T":
        return verdicts_of(folder, name)
    return vote_path(folder, name, int(role[1:]), role[0])


def silent_jobs(run, now=None):
    """["worker: role part, minutes"] of the jobs handed out a while ago that show no file."""
    now, out = now or time.time(), []
    for name in open_batches(run):
        folder = os.path.join(run, name)
        for job, x in read_json(os.path.join(folder, "assigned.json"), {}).items():
            role, unit = job.split(" ")
            gone = now - x["t"]
            if SILENT < gone < STALE and not os.path.isfile(result_of(folder, role, unit)):
                out.append("%s: %s %s/%s, %d min" % (x["w"], role, name, unit, gone // 60))
    return sorted(out)


def all_settled(folder, meta):
    return bool(meta["docs"]) and all(document_settled(folder, meta, d) for d in meta["docs"])


def half_read(folder, meta):
    """Whether a document is read whole and its duplicates are not set aside yet."""
    return any(
        not os.path.isfile(os.path.join(folder, "dups", doc + ".jsonl"))
        and all(os.path.isfile(rpath(folder, 1, u)) for u in d["units"])
        for doc, d in meta["docs"].items()
    )


def assignment(role, folder, units):
    """What a worker is told."""
    tool = "python3 " + os.path.join(ROOT, "whole_claims.py")
    folder = os.path.abspath(folder)
    briefs, what = ["reader.md"], "UNITS"
    if role == "T":
        head, briefs, what = "twins", ["twins.md"], "DOCUMENTS"
        check = "%s twins %s --docs <DOCUMENT>   (problems must be empty)" % (tool, folder)
    elif role == "R":
        head, what = "reader", "UNITS, in order"
        check = "%s check %s <UNIT>" % (tool, folder)
    else:
        head = "reviewer %s, round %s" % (role[0], role[1])
        briefs.append("reviewer.md")
        check = "%s verdicts %s --round %s --reviewer %s <UNIT>" % (tool, folder, role[1], role[0])
    alone, tables = [], []
    if role[-1] in "23":
        alone = [u for u in units if sheet_alone(folder, u, int(role[-1]), role[0])]
    if alone:
        tables.append(
            "READ: the sheets alone%s; each holds the pages its claims cite. Not $B/in/<UNIT>.txt"
            % ("" if alone == units else " of " + " ".join(alone))
        )
    if is_pictures(folder) and role != "T":
        briefs.append("pictures.md")  # it changes the brief for this batch
    elif role != "T":
        all_units = meta_of(folder)["units"]
        for u in units:
            pages = transcribed(run_of(folder), all_units[u])
            if u in alone:
                cited = {int(c["locator"][3:]) for c in load(rpath(folder, int(role[1:]), u))}
                pages = [p for p in pages if p in cited]
            if pages:
                doc = all_units[u]["doc"]
                names = " ".join("p%d.v.md" % p for p in pages)
                where = os.path.join(run_of(folder), "pics", doc)
                tables.append("TABLES of %s, checked: %s in %s" % (u, names, where))
    find = "%s search %s <UNIT> WORDS   (every page of the unit's document)" % (tool, folder)
    return "\n".join(
        [
            "ROLE: " + head,
            "BRIEFS, in this order: " + ", ".join(os.path.join(BRIEFS, b) for b in briefs),
            "$RUN = %s" % run_of(folder),
            "$B = %s" % folder,
            "%s: %s" % (what, " ".join(units)),
            *tables,
            "CHECK after each: " + check,
        ]
        + (["SEARCH: " + find] if role != "T" else [])
    )


def status(run, now=None):
    """Counts of the whole run; `free`: jobs that could be handed out now."""
    now = now or time.time()
    n, limit = collections.Counter(), limits(run)
    wanted = {(r["doc"], r["page"]) for r in wanted_pages(run)}
    for name in batches(run):
        folder = os.path.join(run, name)
        meta = meta_of(folder)
        n["parts"] += len(meta["units"])
        if is_done(folder):
            n["settled"] += len(meta["units"])
            continue
        n["settled"] += sum(settled(folder, u, x["code"]) for u, x in meta["units"].items())
        given = read_json(os.path.join(folder, "assigned.json"), {})
        only = None if limit is None else limit.get(name, set())
        for role, u in open_jobs(folder, meta, only, wanted):
            n[role] += 1
            late = now - given.get(role + " " + u, {}).get("t", 0) >= STALE
            n["free"] += role not in ("wait", "page") and late
    return dict(n)


def pages_waited_for(run):
    """[(doc, page, why)] of the pages that hold back a part the queue would hand out."""
    limit, out = limits(run), set()
    wanted = {(r["doc"], r["page"]) for r in wanted_pages(run)}
    for name in open_batches(run) if wanted else ():
        folder = os.path.join(run, name)
        meta = meta_of(folder)
        back = held_back(run, folder, meta, wanted)
        only = None if limit is None else limit.get(name, set())
        for role, u in open_jobs(folder, meta, only, wanted) if back else ():
            if role == "page":
                out |= set(back[u])
    return sorted(out)


# ---------------------------------------------------------------- moving the batches on


def current_sheet(folder, unit, n, claims):
    """Whether the sheets of a round are there, made of these claims, and hold the pages where the
    run has come to ask for them; a sheet already judged is left as it was."""
    path = os.path.join(folder, "sheets", "%s.%d." % (unit, n))
    if not os.path.isfile(path + "A.txt"):
        return False
    if any(map(gated, claims)) and not os.path.isfile(path + "B.txt"):
        return False
    with open(path + "A.txt", encoding="utf-8") as fh:
        if digest(claims) not in fh.readline():
            return False
    if n == 1 or not short_rounds(folder):
        return True
    return all(
        sheet_alone(folder, unit, n, which) or os.path.isfile(vote_path(folder, unit, n, which))
        for which in (("A", "B") if any(map(gated, claims)) else ("A",))
    )


def advance(folder, date, bank=None):
    """Takes a batch as far as its files allow. {(unit, round): [problems]} of verdict files with
    a fault."""
    meta, bad = meta_of(folder), {}
    limit = limits(run_of(folder))
    only = None if limit is None else limit.get(os.path.basename(os.path.abspath(folder)), set())
    if bank is None:
        bank = pc.bank_claims(bank_for(folder))
    dedupe_documents(folder, bank)
    of = checkers(folder, None, date)
    for n in range(1, ROUNDS + 1):
        need = []
        for unit, x in meta["units"].items():
            if (
                not os.path.isfile(os.path.join(folder, "dups", x["doc"] + ".jsonl"))
                or not os.path.isfile(rpath(folder, n, unit))
                or os.path.isfile(path_of(folder, "log", unit, n))
            ):
                continue
            claims = load(rpath(folder, n, unit))
            if n > 1 and not claims:
                continue
            if n == 1 and needs_no_reviewer(meta, unit, claims):
                settle_unit(of(x["doc"]), folder, unit, n)
                continue
            if not current_sheet(folder, unit, n, claims):
                need.append(unit)
                continue
            which = ("A", "B") if any(map(gated, claims)) else ("A",)
            if all(os.path.isfile(vote_path(folder, unit, n, w)) for w in which):
                got = settle_unit(of(x["doc"]), folder, unit, n)
                if "problems" in got:
                    bad[(unit, n)] = got["problems"]
        if need:
            make_sheets(folder, n, units=need, only=only)
    new = [
        d
        for d in meta["docs"]
        if twin_pairs(folder, d) is None and document_settled(folder, meta, d)
    ]
    if new:
        make_twin_sheets(folder, bank, new)
    return bad


def set_faulty_aside(folder, bad, now=None):
    """A verdict file with a fault that its reviewer has left goes to `bad/`, its job back to the
    queue. The caller holds the run's lock."""
    now, moved = now or time.time(), []
    path = os.path.join(folder, "assigned.json")
    given = read_json(path, {})
    for (unit, n), problems in bad.items():
        for which in "AB":
            job, votes = "%s%d %s" % (which, n, unit), vote_path(folder, unit, n, which)
            if (
                any(p.startswith(which + ":") for p in problems)
                and os.path.isfile(votes)
                and now - given.get(job, {}).get("t", 0) > FAULTY
            ):
                os.makedirs(os.path.join(folder, "bad"), exist_ok=True)
                name = "%s.%d" % (os.path.basename(votes), int(now))
                os.replace(votes, os.path.join(folder, "bad", name))
                given.pop(job, None)
                moved.append(job)
    if moved:
        put_json(path, given)
    return moved


# ---------------------------------------------------------------- new batches


def new_batch(run, name, index, sources, skip, bank, size=SIZE, lost_signs=False, blueprint=None):
    """Makes the batch `name` of about `size` parts and puts it in BATCHES."""
    folder = os.path.join(run, name)
    if os.path.exists(folder):
        raise SystemExit("%s exists" % name)
    known = set()
    for b in batches(run):
        known |= {d["tag"] for d in meta_of(os.path.join(run, b))["docs"].values()}
    known |= {t for t, v in skip.items() if not v.get("pages")}
    db = sqlite3.connect(os.path.join(index, "library.db"))
    try:
        docs = {i: json.loads(j)["tag"] for i, j in db.execute("select id, json from documents")}
        text = db.execute("select doc, text from passages")
        words, lost = collections.Counter(), set()
        for doc, t in text:
            words[doc] += pc.n_words(t)
            if "\ufffd" in (t or ""):
                lost.add(doc)
    finally:
        db.close()
    links = linked_subtopics(subtopics(blueprint))
    pick = [i for i, t in docs.items() if t not in known and (lost_signs or i not in lost)]
    pick.sort(key=lambda i: (-len(links.get(ei().tag_key(docs[i]), ())), words[i], docs[i]))
    tags, parts = [], 0
    for i in pick:
        n = max(1, round(words[i] / 5400.0))
        if tags and parts + n > size:
            break
        tags.append(docs[i])
        parts += n
    if not tags:
        return {"documents": 0}
    for sub in ("out", "rev", "work"):
        os.makedirs(os.path.join(folder, sub))
    lib = pc.Library(index, from_index=True)
    notices = load(os.path.join(run, "notices.jsonl"))
    meta, refused = make_units(
        lib, folder, bank, sources, skip, tags, blueprint=blueprint, notices=notices
    )
    pages = list_captions(run, folder, lambda doc: lib.pages(int(doc[1:])))
    add_batch(run, name)
    n = {"documents": len(meta["docs"]), "units": len(meta["units"]), "no_address": refused}
    return dict(n, pages_to_transcribe=pages)


# ---------------------------------------------------------------- commands


def _batch_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("name")
    p.add_argument("--size", type=int, default=SIZE, help="parts, about")
    p.add_argument("--with-lost-signs", action="store_true")
    p.add_argument("--from-index")
    p.add_argument("--bank")


def _batch(a):
    folder = os.path.join(a.folder, a.name)
    sources, skip = setting(a.folder, "sources"), setting(a.folder, "skip")
    if not sources:
        raise SystemExit("name the source records: `sources` in the run's run.json")
    got = new_batch(
        a.folder,
        a.name,
        index_for(folder, a.from_index),
        read_json(sources, {}),
        read_json(skip, {}) if skip else {},
        pc.bank_claims(bank_for(folder, a.bank)),
        a.size,
        a.with_lost_signs,
        blueprint_for(folder),
    )
    print(json.dumps(got, ensure_ascii=False))
    return 0


def _next_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("worker")
    p.add_argument("--no-advance", action="store_true")


def start(command, run):
    """A command of this tool in the background; what goes wrong is added to errors.log."""
    with open(os.path.join(run, "errors.log"), "ab") as log:
        subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "whole_claims.py"), command, run],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=log,
            start_new_session=True,
        )


def _next(a):
    if not a.no_advance and not os.path.exists(os.path.join(a.folder, "STOP")):
        start("advance", a.folder)
    if not a.no_advance and is_due(a.folder):
        start("save", a.folder)
    mine = [] if os.path.exists(os.path.join(a.folder, "STOP")) else not_right(a.folder, a.worker)
    if mine:
        role, folder, units = "YOURS FIRST", None, mine
    else:
        with locked(os.path.join(a.folder, "lock")):
            role, folder, units = take(a.folder, a.worker)
    print(role if folder is None else assignment(role, folder, units))
    if role == "YOURS FIRST":
        print(
            "\n".join("%s: its check does not pass yet; mend it, then ask again" % u for u in units)
        )
    if role == "WAIT":
        say_pages(a.folder)
    return 0


def say_pages(run):
    for doc, page, why in pages_waited_for(run):
        print("%s: %s p. %d" % (why, doc, page))


def _advance_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--once", action="store_true")
    p.add_argument("--date", type=pc.day_arg, default=pc.today())


def _advance(a):
    with locked(os.path.join(a.folder, "advlock"), wait=False) as mine:
        if not mine:
            print("another one is at work")
            return 0
        end, code, banks = time.time() + ALIVE, 0, {}
        while True:
            begun = time.time()
            for name in open_batches(a.folder):
                folder = os.path.join(a.folder, name)
                try:
                    where = bank_for(folder)
                    if where not in banks:
                        banks[where] = pc.bank_claims(where)
                    with locked(os.path.join(a.folder, "settlelock")):  # `save` waits for it
                        bad = advance(folder, a.date, banks[where])
                    if bad:
                        with locked(os.path.join(a.folder, "lock")):
                            set_faulty_aside(folder, bad)
                except Exception:  # one batch's trouble must not stop the others
                    code = 1
                    with open(os.path.join(a.folder, "errors.log"), "a", encoding="utf-8") as fh:
                        fh.write("%s %s\n%s\n" % (time.ctime(), name, traceback.format_exc()))
            with open(os.path.join(a.folder, "heartbeat"), "w", encoding="utf-8") as fh:
                fh.write(str(time.time()))
            if a.once or time.time() > end:
                return code
            time.sleep(max(3, 8 - (time.time() - begun)))


def _status(a):
    waits = ["%s: %s p. %d" % (why, d, p) for d, p, why in pages_waited_for(a.folder)]
    got = dict(status(a.folder), **({"parts wait for": waits} if waits else {}))
    silent, kept = silent_jobs(a.folder), kept_back(a.folder)
    if silent:
        got["no file yet"] = silent
    if kept:
        got["kept back"] = {"workers": kept, "start them now": at_the_end(a.folder)}
    if setting(a.folder, "save"):
        got["minutes since saved"] = minutes_since(a.folder)
        got.update(trouble(a.folder))
    print(json.dumps(got))
    return 0


def _limit_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="*")
    p.add_argument("--docs", nargs="*", default=[])
    p.add_argument("--parts", type=int, help="this many at most, in the order they stand")
    p.add_argument("--clear", action="store_true")


def _limit(a):
    path = os.path.join(a.folder, "LIMIT.json")
    if a.clear:
        if os.path.isfile(path):
            os.remove(path)
        print("no limit")
        return 0
    want = []
    for name in a.batches or open_batches(a.folder):
        folder = os.path.join(a.folder, name)
        for unit, x in meta_of(folder)["units"].items():
            if (not a.docs or x["doc"] in a.docs) and not settled(folder, unit, x["code"]):
                want.append([name, unit])
    put_json(path, want[: a.parts])
    print(json.dumps({"parts": len(want[: a.parts])}))
    return 0


def _stop_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--clear", action="store_true")


def _stop(a):
    path = os.path.join(a.folder, "STOP")
    if not a.clear:
        open(path, "w", encoding="utf-8").close()
    elif os.path.isfile(path):
        os.remove(path)
    print("going on" if a.clear else "stopped: every worker ends after the job in hand")
    return 0


def _keep_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("workers", nargs="*", help="two or three; none: nobody is kept back")


def _keep(a):
    put_json(os.path.join(a.folder, "KEPT.json"), a.workers)
    print(json.dumps({"kept back": a.workers}))
    return 0


COMMANDS = {
    "batch": (_batch_args, _batch, "a batch of documents no batch holds yet"),
    "next": (_next_args, _next, "a worker's next assignment"),
    "advance": (_advance_args, _advance, "settles rounds and prints sheets as files come in"),
    "status": (lambda p: p.add_argument("folder", help="the run folder"), _status, "counts"),
    "limit": (_limit_args, _limit, "only these parts are handed out"),
    "stop": (_stop_args, _stop, "nothing more is handed out"),
    "keep": (_keep_args, _keep, "workers kept back for the end"),
}
