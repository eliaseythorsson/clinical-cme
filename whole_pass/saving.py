# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A run lives in one container; its copy lives on a branch of a private repository.

`save RUN` copies the whole run folder into the clone that `save` in run.json names, with the inputs
that lie outside it (index, bank, source records), commits it on the clone's branch and pushes. It
holds guideline text, so every remote of the clone must be private by GitHub's own answer, and the
branch is never `main`. Only what changed is copied, so it can run every hour: `next` starts it in
the background when the last one is an hour old, from the first assignment on. A page picture goes
once. Agents write meanwhile, so what they changed is copied a second time while nothing is settled
or handed out (`settlelock`, `lock`): the copy is the run as it stood at one moment. Left out:
`idx/` (made again from the index), `trial/`, locks, the `.git` of an input. The branch holds a copy
of a run and nothing else: one with other files is refused. A folder that is a link is followed;
what cannot be read is named by `save` and `status`, as is a saving that failed.

`restore CLONE RUN` makes a run folder from such a branch alone, checks each file against the hash
it was saved with, points run.json at the inputs beside it, and splits the index again. The run is
stopped until `stop RUN --clear`: it may have been stopped or limited after it was saved. It says
what is still to be fetched: a clone of the bank to file into."""

import contextlib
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
# at any depth; a worktree has a file `.git`, and git would take its folder for a link
NOWHERE = {"__pycache__", ".git"}
# of the run folder itself, by their paths in it
NOT_SAVED = {"idx", "trial"}
NOT_FILES = {"lock", "advlock", "savelock", "settlelock", "heartbeat", "saved.json", "pics/lock"}
PLACES = ("run", "inputs", "big")  # the folders of the clone that are ours
OURS = PLACES + ("SAVED.json", "files.jsonl", ".gitattributes")
NO_BRANCH = ("main", "master", "gh-pages", "no branch")  # gh-pages may be a public site


# ---------------------------------------------------------------- what is saved


def files_under(folder, own=False):
    """({path under it: (size, time of change)}, [folders with nothing in them], [what could not be
    read]). `own`: it is the run folder, whose locks and passing files are left out."""
    out, empty, lost = {}, [], []

    def unread(e):
        if not isinstance(e, FileNotFoundError):
            lost.append(os.path.relpath(e.filename, folder))

    for here, dirs, files in os.walk(folder, followlinks=True, onerror=unread):
        rel, keep = os.path.relpath(here, folder), []
        for name in sorted(dirs):
            path = os.path.join(here, name)
            if name in NOWHERE or (own and rel == "." and name in NOT_SAVED):
                continue
            if os.path.islink(path) and _within(here, path):
                lost.append(os.path.normpath(os.path.join(rel, name)))  # a link to where it stands
                continue
            keep.append(name)
        dirs[:] = keep
        if not dirs and not files:
            empty.append(rel)
        for name in files:
            path, as_named = os.path.join(here, name), os.path.normpath(os.path.join(rel, name))
            if name in NOWHERE:
                continue
            if own and (as_named.replace(os.sep, "/") in NOT_FILES or name.endswith(".tmp")):
                continue
            try:
                st = os.stat(path)
            except OSError:
                if os.path.islink(path):
                    lost.append(as_named)
                continue  # else an agent moved it meanwhile
            out[as_named] = (st.st_size, st.st_mtime_ns)
    return out, empty, lost


def _within(path, folder):
    """Whether a path lies in a folder, or is it, all links followed."""
    return (os.path.realpath(path) + os.sep).startswith(os.path.realpath(folder) + os.sep)


def inputs_of(run):
    """{setting of run.json: its path} of those that lie outside the run folder."""
    out = {}
    for name in INPUTS:
        path = setting(run, name)
        if path and not _within(path, run):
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
    """The branch the copy goes to: never the main one, nor one that holds something else."""
    try:
        name = _git(clone, "symbolic-ref", "--short", "HEAD")
    except SystemExit:
        name = "no branch"
    if name in NO_BRANCH:
        raise SystemExit("the clone for the copy is on %s: check out a branch of its own" % name)
    held = _git(clone, "ls-files").splitlines()
    others = [x for x in held if x.split("/")[0] not in OURS]
    if others and "SAVED.json" not in held:
        raise SystemExit(
            "branch %s holds other files (%s ...): make an empty one for the copy,"
            " `git checkout --orphan NAME` and `git rm -rf .`" % (name, others[0])
        )
    return name


def push(clone, branch, text):
    if _git(clone, "status", "--porcelain", "--", *PLACES, "SAVED.json", "files.jsonl"):
        who = ["-c", "user.name=claims run", "-c", "user.email=claims-run@localhost"]
        _git(clone, *who, "commit", "-q", "-m", text)
    _git(clone, "push", "-q", "origin", "HEAD:refs/heads/" + branch)


def wanted(run, inputs):
    """({path in the clone: (path here, (size, time of change))}, empty folders, what is unread)."""
    here, empty, lost = files_under(run, own=True)
    want = {os.path.join("run", rel): (os.path.join(run, rel), st) for rel, st in here.items()}
    for name, path in inputs.items():
        if os.path.isdir(path):
            files, _, more = files_under(path)
            lost += [os.path.join(name, x) for x in more]
            for rel, st in files.items():
                want[os.path.join("inputs", name, rel)] = (os.path.join(path, rel), st)
        else:
            st = os.stat(path)
            want[os.path.join("inputs", name + ".json")] = (path, (st.st_size, st.st_mtime_ns))
    return want, empty, lost


def drop(gone, known, clone):
    """Takes files that are no more out of the clone, and the folders they leave empty: a folder
    may stand now where a file did."""
    for rel in gone:
        for p in known.pop(rel)["at"]:
            path = os.path.join(clone, p)
            if os.path.exists(path):
                os.remove(path)
                with contextlib.suppress(OSError):  # not empty
                    os.removedirs(os.path.dirname(path))


def bring(want, known, clone, branch=None):
    """Copies what the clone does not hold as it is here, by the clone's own list `known`, which is
    brought up to date; how many. With a branch, many files go in several pushes."""
    copied = size = 0
    for rel, (path, st) in sorted(want.items()):
        old = known.get(rel)
        same = old and [old["size"], old["time"]] == list(st)
        if same and all(_there(clone, p) for p in old["at"]):
            continue
        try:
            sha, wrote = _put(path, clone, rel, st[0] > LARGE)
        except FileNotFoundError:
            continue  # moved meanwhile: the next saving has it where it went
        for p in set((old or {}).get("at", [])) - set(wrote):
            if _there(clone, p):
                os.remove(os.path.join(clone, p))
        known[rel] = {"path": rel, "size": st[0], "time": st[1], "sha": sha, "at": wrote}
        copied += 1
        size += st[0]
        if branch and size > AT_ONCE:  # a first copy with its pictures
            _git(clone, "add", "-A", "-f", *(p for p in PLACES if _there(clone, p)))
            push(clone, branch, "Run copy, a part")
            size = 0
    return copied


def save_run(run, clone, now=None):
    """Counts of what was saved. The caller holds the run's `savelock`."""
    now = now or time.time()
    inputs = inputs_of(run)
    for path in [run, *(p for p in inputs.values() if os.path.isdir(p))]:
        if _within(clone, path) or _within(path, clone):
            raise SystemExit("the clone for the copy and %s lie in each other" % path)
    branch = branch_of(private_clone(clone))
    known = {}  # what the clone holds, by its own list: it may not be the one last saved to
    listed = os.path.join(clone, "files.jsonl")
    if os.path.isfile(listed):
        with open(listed, encoding="utf-8") as fh:
            known = {r["path"]: r for r in map(json.loads, fh)}
    want = wanted(run, inputs)[0]
    drop(set(known) - set(want), known, clone)
    copied = bring(want, known, clone, branch)
    # what changed while that was copied; `advance` takes the two locks in this order too
    with locked(os.path.join(run, "settlelock")), locked(os.path.join(run, "lock")):
        want, empty, lost = wanted(run, inputs)
        drop(set(known) - set(want), known, clone)
        copied += bring(want, known, clone)
    write_lines(listed, [json.dumps(r, sort_keys=True) for _, r in sorted(known.items())])
    write_lines(os.path.join(clone, ".gitattributes"), ["* -text"])
    clones = {name: _commit_of(path) for name, path in inputs.items() if os.path.isdir(path)}
    head = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "files": len(known)}
    head.update(inputs=sorted(inputs), clones=clones, empty=empty, unread=lost)
    put_json(os.path.join(clone, "SAVED.json"), head)
    _git(clone, "add", "-A", "-f", ".gitattributes", "SAVED.json", "files.jsonl")
    for p in PLACES:
        if _there(clone, p) or _git(clone, "ls-files", "--", p):
            _git(clone, "add", "-A", "-f", "--", p)
    push(clone, branch, "Run copy %s" % head["at"])
    put_json(
        os.path.join(run, "saved.json"), dict({"at": now}, **({"unread": lost} if lost else {}))
    )
    got = {"files": len(known), "copied": copied, "commit": _git(clone, "rev-parse", "HEAD")[:12]}
    return dict(got, **({"could not be read": lost} if lost else {}))


def _there(clone, rel):
    return os.path.exists(os.path.join(clone, rel))


def minutes_since(run, now=None):
    """Minutes since the last saving that reached GitHub; None when there was none."""
    at = read_json(os.path.join(run, "saved.json"), {}).get("at")
    return None if at is None else int(((now or time.time()) - at) / 60)


def trouble(run):
    """{what to say: about the last saving} for `status`; {} when it went well."""
    last = read_json(os.path.join(run, "saved.json"), {})
    said = {"the last saving failed": last.get("failed"), "not in the copy": last.get("unread")}
    return {k: v for k, v in said.items() if v}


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
    open(os.path.join(run, "STOP"), "w", encoding="utf-8").close()
    index = setting(run, "index")
    if index and os.path.isfile(os.path.join(index, "library.db")):
        split_index(run, index)
    got = {"files": n, "not as saved": len(bad), "saved at": head["at"]}
    got["stopped"] = "`stop RUN --clear` lets it go on"
    if head.get("unread"):
        got["was not in the copy"] = head["unread"]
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
        try:
            print(json.dumps(save_run(a.folder, clone)))
        except (Exception, SystemExit) as e:  # nobody sees what one in the background says
            path = os.path.join(a.folder, "saved.json")
            why = "%s: %s" % (time.strftime("%Y-%m-%d %H:%M"), e or type(e).__name__)
            put_json(path, dict(read_json(path, {}), failed=why))
            raise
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
