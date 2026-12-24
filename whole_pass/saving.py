# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A run lives in one container; its copy lives on a branch of a private repository.

`save RUN` copies the whole run folder into the clone that `save` in run.json names, with the inputs
that lie outside it (index, bank, source records), commits it on the clone's branch and pushes. It
holds guideline text, so every remote of the clone must be private by GitHub's own answer, and the
branch is never `main`. Only what changed is copied, so it can run every hour: `next` starts it in
the background when the last one is an hour old, from the first assignment on. A page picture goes
once. Left out: `idx/` (made again from the index), `trial/`, locks.

`restore CLONE RUN` makes a run folder from such a branch alone, checks each file against the hash
it was saved with, points run.json at the inputs beside it, and splits the index again. It says what
is still to be fetched: a clone of the bank to file into."""

import hashlib
import json
import lzma
import os
import shutil
import subprocess
import time

from .base import read_json
from .filing import private_clone
from .layout import CONFIG, locked, put_json, setting, split_index, write_lines

EVERY = 3600  # seconds between two savings
LARGE = 45 * 1024 * 1024  # bytes above which a file goes in pieces: GitHub refuses 100 MB
AT_ONCE = 400 * 1024 * 1024  # bytes of new files in one push
INPUTS = ("index", "bank", "judged_on", "sources", "skip", "blueprint")
NOT_SAVED = {"idx", "trial", "__pycache__", ".git"}
NOT_FILES = {"lock", "advlock", "savelock", "heartbeat", "saved.json"}
PLACES = ("run", "inputs", "big")  # the folders of the clone that are ours


# ---------------------------------------------------------------- what is saved


def files_under(folder):
    """({path under it: (size, time of change)}, [folders with nothing in them])."""
    out, empty = {}, []
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in NOT_SAVED)
        rel = os.path.relpath(here, folder)
        if not dirs and not files:
            empty.append(rel)
        for name in files:
            if name in NOT_FILES or name.endswith(".tmp"):
                continue
            path = os.path.join(here, name)
            try:
                st = os.stat(path)
            except OSError:
                continue  # an agent moved it meanwhile
            out[os.path.normpath(os.path.join(rel, name))] = (st.st_size, st.st_mtime_ns)
    return out, empty


def inputs_of(run):
    """{setting of run.json: its path} of those that lie outside the run folder."""
    out, root = {}, os.path.realpath(run) + os.sep
    for name in INPUTS:
        path = setting(run, name)
        if path and not (os.path.realpath(path) + os.sep).startswith(root):
            if not os.path.exists(path):
                raise SystemExit("%s of %s is not there: %s" % (name, CONFIG, path))
            out[name] = path
    return out


def _git(folder, *args):
    # as `filing.py` asks about the clone: for this folder, whatever the session has set
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(["git", "-C", folder, *args], capture_output=True, env=env)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip().split("\n")[-1]
        raise SystemExit("git %s: %s" % (args[0], said))
    return done.stdout.decode("utf-8", "replace").strip()


def _commit_of(folder):
    """(commit, address) of a clone, or None of a plain folder."""
    if not os.path.exists(os.path.join(folder, ".git")):
        return None
    try:
        return [_git(folder, "rev-parse", "HEAD"), _git(folder, "remote", "get-url", "origin")]
    except SystemExit:
        return None


def _put(source, clone, rel, large):
    """Copies one file; (its hash, the paths written)."""
    h, wrote = hashlib.sha256(), []
    if not large:
        target = os.path.join(clone, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        with open(target, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest(), [rel]
    # squeezed, and cut into pieces that GitHub takes
    packer, n, out, size = lzma.LZMACompressor(preset=1), 0, None, 0
    with open(source, "rb") as fh:
        while True:
            block = fh.read(1 << 20)
            h.update(block)
            data = packer.compress(block) if block else packer.flush()
            if out is None or size + len(data) > LARGE:
                if out:
                    out.close()
                wrote.append("%s.xz.%03d" % (os.path.join("big", rel), n))
                path = os.path.join(clone, wrote[-1])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                out, size, n = open(path, "wb"), 0, n + 1  # noqa: SIM115 - closed below
            out.write(data)
            size += len(data)
            if not block:
                out.close()
                return h.hexdigest(), wrote


# ---------------------------------------------------------------- saving


def branch_of(clone):
    """The branch the copy goes to; never the main one."""
    try:
        name = _git(clone, "symbolic-ref", "--short", "HEAD")
    except SystemExit:
        name = "no branch"
    if name in ("main", "master", "no branch"):
        raise SystemExit("the clone for the copy is on %s: check out a branch of its own" % name)
    return name


def push(clone, branch, text):
    if _git(clone, "status", "--porcelain", "--", *PLACES, "SAVED.json", "files.jsonl"):
        who = ["-c", "user.name=claims run", "-c", "user.email=claims-run@localhost"]
        _git(clone, *who, "commit", "-q", "-m", text)
    _git(clone, "push", "-q", "origin", "HEAD:refs/heads/" + branch)


def save_run(run, clone, now=None):
    """Counts of what was saved. The caller holds the run's `savelock`."""
    now = now or time.time()
    branch = branch_of(private_clone(clone))
    cache_path = os.path.join(run, "saved.json")
    cache = read_json(cache_path, {}).get("files", {})
    known = {}  # what the clone holds, by its own list
    listed = os.path.join(clone, "files.jsonl")
    if os.path.isfile(listed):
        with open(listed, encoding="utf-8") as fh:
            known = {r["path"]: r for r in map(json.loads, fh)}
    here, empty = files_under(run)
    want = {os.path.join("run", rel): (os.path.join(run, rel), st) for rel, st in here.items()}
    inputs = inputs_of(run)
    for name, path in inputs.items():
        if os.path.isdir(path):
            for rel, st in files_under(path)[0].items():
                want[os.path.join("inputs", name, rel)] = (os.path.join(path, rel), st)
        else:
            st = os.stat(path)
            want[os.path.join("inputs", name + ".json")] = (path, (st.st_size, st.st_mtime_ns))
    rows, copied, size, places = [], 0, 0, set(PLACES)
    for rel, (path, st) in sorted(want.items()):
        old = known.get(rel)
        if old and cache.get(rel) == list(st) and old["size"] == st[0]:
            rows.append(old)
            continue
        try:
            sha, wrote = _put(path, clone, rel, st[0] > LARGE)
        except FileNotFoundError:
            continue  # moved meanwhile: the next saving has it where it went
        for p in set((old or {}).get("at", [])) - set(wrote):
            os.remove(os.path.join(clone, p))
        rows.append({"path": rel, "size": st[0], "time": st[1], "sha": sha, "at": wrote})
        copied += 1
        size += st[0]
        cache[rel] = list(st)
        if size > AT_ONCE:  # a first copy with its pictures goes in several pushes
            _git(clone, "add", "-A", "-f", *sorted(p for p in places if _there(clone, p)))
            push(clone, branch, "Run copy, a part")
            size = 0
    kept = {r["path"] for r in rows}
    for rel, old in known.items():
        if rel not in kept:
            for p in old["at"]:
                if _there(clone, p):
                    os.remove(os.path.join(clone, p))
    write_lines(listed, [json.dumps(r, sort_keys=True) for r in rows])
    write_lines(os.path.join(clone, ".gitattributes"), ["* -text"])
    clones = {name: _commit_of(path) for name, path in inputs.items() if os.path.isdir(path)}
    head = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "files": len(rows)}
    head.update(inputs=sorted(inputs), clones=clones, empty=empty)
    put_json(os.path.join(clone, "SAVED.json"), head)
    _git(clone, "add", "-A", "-f", ".gitattributes", "SAVED.json", "files.jsonl")
    for p in PLACES:
        if _there(clone, p) or _git(clone, "ls-files", "--", p):
            _git(clone, "add", "-A", "-f", "--", p)
    push(clone, branch, "Run copy %s" % head["at"])
    put_json(cache_path, {"at": now, "files": {r: cache[r] for r in sorted(kept)}})
    return {"files": len(rows), "copied": copied, "commit": _git(clone, "rev-parse", "HEAD")[:12]}


def _there(clone, rel):
    return os.path.exists(os.path.join(clone, rel))


def minutes_since(run, now=None):
    """Minutes since the last saving that reached GitHub; None when there was none."""
    at = read_json(os.path.join(run, "saved.json"), {}).get("at")
    return None if at is None else int(((now or time.time()) - at) / 60)


def is_due(run):
    if not setting(run, "save"):
        return False
    since = minutes_since(run)
    return since is None or since * 60 >= EVERY


# ---------------------------------------------------------------- taking it up again


def _back(clone, row, target):
    """Writes one saved file to `target`; whether it is what was saved."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    h, paths = hashlib.sha256(), [os.path.join(clone, p) for p in row["at"]]
    if not all(map(os.path.isfile, paths)):
        return False
    large = row["at"] != [row["path"]]
    unpack = lzma.LZMADecompressor() if large else None
    with open(target, "wb") as out:
        for path in paths:
            with open(path, "rb") as fh:
                for block in iter(lambda fh=fh: fh.read(1 << 20), b""):
                    data = unpack.decompress(block) if large else block
                    h.update(data)
                    out.write(data)
    os.utime(target, ns=(row["time"], row["time"]))  # `late` compares the times of files
    return h.hexdigest() == row["sha"]


def restore(clone, run):
    """(counts, [paths that are not as they were saved])."""
    if os.path.isdir(run) and os.listdir(run):
        raise SystemExit("%s is not empty" % run)
    head = read_json(os.path.join(clone, "SAVED.json"), None)
    if not head:
        raise SystemExit("%s holds no copy of a run" % clone)
    bad, n = [], 0
    with open(os.path.join(clone, "files.jsonl"), encoding="utf-8") as fh:
        for row in map(json.loads, fh):
            top, _, rel = row["path"].partition(os.sep)
            target = os.path.join(run, rel) if top == "run" else os.path.join(run, row["path"])
            if not _back(clone, row, target):
                bad.append(row["path"])
            n += 1
    for rel in head["empty"]:
        os.makedirs(os.path.join(run, rel), exist_ok=True)
    config = read_json(os.path.join(run, CONFIG), {})
    for name in head["inputs"]:
        path = os.path.join("inputs", name)
        config[name] = path if os.path.isdir(os.path.join(run, path)) else path + ".json"
    config.pop("save", None)  # the clone is another now
    put_json(os.path.join(run, CONFIG), config)
    index = setting(run, "index")
    if index and os.path.isfile(os.path.join(index, "library.db")):
        split_index(run, index)
    got = {"files": n, "not as saved": len(bad), "saved at": head["at"]}
    clones = {k: v for k, v in head["clones"].items() if v}
    return dict(got, **({"clones to make again": clones} if clones else {})), bad


# ---------------------------------------------------------------- commands


def _save_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("--to", help="the private clone; default: `save` of run.json")


def _save(a):
    clone = a.to or setting(a.folder, "save")
    if not clone:
        raise SystemExit("name the private clone: --to, or `save` in the run's %s" % CONFIG)
    with locked(os.path.join(a.folder, "savelock"), wait=False) as mine:
        if not mine:
            print("another one is saving")
            return 0
        print(json.dumps(save_run(a.folder, clone)))
    return 0


def _restore_args(p):
    p.add_argument("clone", help="a clone with the saved branch checked out")
    p.add_argument("folder", help="the run folder to make")


def _restore(a):
    got, bad = restore(a.clone, a.folder)
    for path in bad:
        print("NOT AS SAVED " + path)
    print(json.dumps(got))
    return 1 if bad else 0


COMMANDS = {
    "save": (_save_args, _save, "the whole run and its inputs, to a private branch"),
    "restore": (_restore_args, _restore, "a run folder made from the saved branch alone"),
}
