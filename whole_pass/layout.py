# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Where the files of a run lie. A **batch** is a folder of documents read together; a **run** is
the folder that holds the batches and what they share. Both lie outside every repository.

    RUN/run.json        {"index": DIR, "bank": DIR, "sources": FILE, "skip": FILE,
                        "blueprint": FILE, "judged_on": DIR, "save": DIR}; paths may be relative to RUN; every
                        entry may be left out, and the command's own option goes before it.
                        "short_rounds": true gives rounds 2 and 3 only the pages cited (`review.py`);
                        "rest_words": N words of the document's other pages for a part (`context.py`)
    RUN/BATCHES         the batches in the order they are read, one name a line
    RUN/STOP            while it is there the queue hands nothing out (`stop`)
    RUN/LIMIT.json      [[batch, unit]]: the queue hands out these only (`limit`)
    RUN/KEPT.json       workers kept back for the end (`keep`)
    RUN/handed.jsonl    each job handed out: to whom, what, how many words
    RUN/tokens.jsonl    what each agent used (`tokens`)
    RUN/saved.json      when the run was last saved, and what went wrong (`save`)
    RUN/notices.jsonl   lines put at the end of a unit's text (`units.py`)
    RUN/idx/<doc>/      the index of one document alone (`split-index`): quick to open
    RUN/pics/           page pictures and their transcriptions (`pictures.py`)
    RUN/prose/          running text the extraction lost (`pictures.py`)
    RUN/fixes/*.jsonl   corrections a second reader has read (`fixes.py`)
    RUN/todo/           corrections and lists that wait for a reader
    RUN/safe/ place/ audit/     sheets of the readings after a batch
    RUN/problems/       what went wrong, a file a worker
    RUN/<batch>/        in ref out r1..r4 sheets rev log final left dups sorting filed work,
                        meta.json, assigned.json, hist.json, amend.jsonl, fixes.json,
                        DONE (all is judged), CLOSED.json (it was filed on trial with no problem);
                        `bank/` where the batch is judged against a copy of the bank of its own,
                        `judged/` what `close` kept of the bank the others were judged against
    RUN/trial/          throwaway copies of the bank, while `close` runs

A folder named `pic...`, or one whose meta.json says {"pictures": true}, is a batch of tables and
figures. `split-index` writes `idx/`."""

import collections
import contextlib
import json
import os
import re
import sqlite3

from .base import read_json

CONFIG = "run.json"
TABLES = ("documents", "passages", "rows")
DOC = re.compile(r"D\d{3,}")


def run_of(folder):
    """The run folder a batch folder lies in."""
    return os.path.dirname(os.path.abspath(folder))


def setting(run, name):
    """A path of run.json, made absolute; None where it is not given."""
    value = read_json(os.path.join(run, CONFIG), {}).get(name)
    return os.path.normpath(os.path.join(run, value)) if isinstance(value, str) and value else None


def short_rounds(folder):
    """Whether the run's sheets of rounds 2 and 3 hold the pages they need (`review.py`). Off
    unless run.json says so; never in a batch of tables, whose parts are short."""
    on = read_json(os.path.join(run_of(folder), CONFIG), {}).get("short_rounds")
    return on is True and not is_pictures(folder)


def rest_words(folder):
    """Words that a part gets of what the rest of its document says (`context.ROOM`), where the run
    wants another number; what contraindicates its own drugs keeps its room beside these."""
    n = read_json(os.path.join(run_of(folder), CONFIG), {}).get("rest_words")
    return n if type(n) is int and n >= 0 else None


def batches(run):
    path = os.path.join(run, "BATCHES")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [x.strip() for x in fh if x.strip()]


def limits(run):
    """{batch: {unit}} of LIMIT.json, or None where there is no limit."""
    path = os.path.join(run, "LIMIT.json")
    if not os.path.isfile(path):
        return None
    out = collections.defaultdict(set)
    for batch, unit in read_json(path, []):
        out[batch].add(unit)
    return out


def add_batch(run, name):
    """Puts a new batch at the end of BATCHES."""
    with open(os.path.join(run, "BATCHES"), "a", encoding="utf-8") as fh:
        fh.write(name + "\n")


def is_pictures(folder, meta=None):
    meta = meta or read_json(os.path.join(folder, "meta.json"), {})
    return bool(meta.get("pictures")) or os.path.basename(os.path.abspath(folder)).startswith("pic")


def pictures_of(folder):
    """The folder of transcriptions whose wording a batch of tables and figures may not copy."""
    return os.path.join(run_of(folder), "pics") if is_pictures(folder) else None


def index_for(folder, given=None, doc=None):
    """The index a command reads: the one given, the document's own, or the run's."""
    if given:
        return given
    run = run_of(folder)
    own = os.path.join(run, "idx", doc or "")
    if doc and os.path.isfile(os.path.join(own, "library.db")):
        return own
    found = setting(run, "index")
    if not found:
        raise SystemExit("name the index: --from-index, or `index` in the run's %s" % CONFIG)
    return found


def blueprint_for(folder, given=None):
    """The blueprint whose points a claim is filed under; None is the plugin's own."""
    return given or setting(run_of(folder), "blueprint")


def bank_for(folder, given=None):
    """The bank a batch is compared with: the one given, its own copy, or the run's."""
    own = os.path.join(folder, "bank")
    found = given or (own if os.path.isdir(own) else setting(run_of(folder), "bank"))
    if not found:
        raise SystemExit("name the bank: --bank, or `bank` in the run's %s" % CONFIG)
    return found


def questions_of(folder):
    """{decision point: its question} of a batch's `ref/points.txt`."""
    path = os.path.join(folder, "ref", "points.txt")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return dict(x.rstrip("\n").split(" ", 1) for x in fh if " " in x)


def references(run):
    """({point: its question}, {sub-topic: its label}) of the first batch that has them."""
    for name in batches(run):
        ref = os.path.join(run, name, "ref")
        if os.path.isdir(ref):
            out = []
            for part in ("points.txt", "outline.txt"):
                with open(os.path.join(ref, part), encoding="utf-8") as fh:
                    out.append(dict(x.rstrip("\n").split(" ", 1) for x in fh if x.strip()))
            return tuple(out)
    raise SystemExit("no batch of this run has a ref/ folder")


def put_json(path, data):
    """Written beside and moved into place: another process never reads half of it."""
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(path + ".tmp", path)


@contextlib.contextmanager
def locked(path, wait=True):
    """Holds the lock file `path`; gives False, without waiting, where another holds it."""
    import fcntl  # the pass runs on Linux and macOS; importing this module must work anywhere

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except OSError:
            yield False
            return
        yield True


def split_index(run, index):
    """Each document's part of the index as `idx/<doc>/library.db`; one made from the same text is
    left as it is. Returns the names of those written."""
    old = sqlite3.connect(os.path.join(index, "library.db"))
    done = []
    try:
        made = [
            (n, s)
            for n, s in old.execute("select name, sql from sqlite_master where type='table'")
            if n in TABLES
        ]
        for (doc,) in old.execute("select id from documents").fetchall():
            rows = {
                n: old.execute(
                    "select * from %s where %s=? order by rowid"
                    % (n, "id" if n == "documents" else "doc"),
                    (doc,),
                ).fetchall()
                for n, _ in made
            }
            folder = os.path.join(run, "idx", "D%03d" % doc)
            path = os.path.join(folder, "library.db")
            if os.path.isfile(path) and _rows(path, made) == rows:
                continue
            os.makedirs(folder, exist_ok=True)
            if os.path.isfile(path + ".tmp"):
                os.remove(path + ".tmp")
            new = sqlite3.connect(path + ".tmp")
            for n, sql in made:
                new.execute(sql)
                if rows[n]:
                    marks = ",".join("?" * len(rows[n][0]))
                    new.executemany("insert into %s values(%s)" % (n, marks), rows[n])
            new.commit()
            new.close()
            os.replace(path + ".tmp", path)
            done.append("D%03d" % doc)
    finally:
        old.close()
    return done


def _rows(path, made):
    db = sqlite3.connect(path)
    try:
        return {n: db.execute("select * from %s order by rowid" % n).fetchall() for n, _ in made}
    except sqlite3.Error:
        return None
    finally:
        db.close()


def add_lines(path, rows):
    """Puts JSON lines at the end of a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def write_lines(path, lines):
    """Whole or not at all, one item a line."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.writelines(x + "\n" for x in lines)
    os.replace(path + ".tmp", path)


# ---------------------------------------------------------------- commands


def _split_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--from-index")


def _split(a):
    done = split_index(a.folder, index_for(os.path.join(a.folder, "x"), a.from_index))
    print(json.dumps({"written": len(done)}))
    return 0


COMMANDS = {"split-index": (_split_args, _split, "each document's index in a folder of its own")}
