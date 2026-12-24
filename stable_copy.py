# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""`maintain.py stable-copy`: the plugin as one commit has it, put into a clone of the repository
that colleagues install from, `clinical-cme-stable` (issue #168; docs/stable-version.md). The
maintainer's tool: it never ships. Python 3.8+, standard library, and git.

    python3 maintain.py stable-copy --ref v9.0.0 --to <clone of clinical-cme-stable>

It replaces everything in the clone and stages the result. It never commits and never pushes: its
answer ends with the commit's message, for whoever does. Everything is taken from git, never from the
files on disk: the plugin and the licence from the commit named, the manifest and the README of
`stable/` from main as it is now. The new tree is made and checked before a file of the clone is
touched; a failure after that puts the clone back.

Refused, with nothing changed: a folder that is not the top of a clone of the owner's
clinical-cme-stable; a clone with changes or ignored files in it; a commit that is not on main; a plugin
with a symbolic link or a submodule; and a version that writes an older ledger format than the one
there now, since it could not save to a record the newer one has written (ADR 0021)."""

import json
import os
import re
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PLUGIN = "plugins/clinical-cme"
SCRIPTS = PLUGIN + "/skills/clinical-cme/scripts/cme_engine/"
TARGET = "eliaseythorsson/clinical-cme-stable"
TARGET_URL = re.compile(
    r"(https://([^/@]+@)?github\.com/|(ssh://)?git@github\.com[:/])%s(\.git)?/?"
    % re.escape(TARGET),
    re.I,
)
MAIN = "origin/main"


class Refused(Exception):
    """Why nothing was done, in words for the maintainer."""


def git(repo, *args, **kw):
    """git's answer in `repo`, as bytes; a failure is a refusal with git's own words."""
    p = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, **kw)
    if p.returncode:
        raise Refused("git %s: %s" % (args[0], p.stderr.decode("utf-8", "replace").strip()))
    return p.stdout


def line(repo, *args):
    return git(repo, *args).decode("utf-8").strip()


def holds(repo, *args):
    """Whether a git question that answers by its exit code is answered yes."""
    return not subprocess.run(["git", "-C", repo] + list(args), capture_output=True).returncode


def said(repo, commit, module, name):
    """What `name` is set to in an engine module at a commit; None where it is not found."""
    if not holds(repo, "cat-file", "-e", "%s:%s%s" % (commit, SCRIPTS, module)):
        return None
    text = git(repo, "show", "%s:%s%s" % (commit, SCRIPTS, module)).decode("utf-8")
    m = re.search(r'^%s = "?([\d.]+)"?' % name, text, re.M)
    return m.group(1) if m else None


def check_target(to):
    if not os.path.isdir(to) or not holds(to, "rev-parse", "--git-dir"):
        raise Refused("%s is not a git clone" % to)
    if os.path.realpath(line(to, "rev-parse", "--show-toplevel")) != os.path.realpath(to):
        raise Refused("%s is a folder inside a clone, not its top" % to)
    # as the clone has them written: a cloud session may send github.com through a proxy of its own
    urls = []
    for key in ("remote.origin.url", "remote.origin.pushurl"):
        if holds(to, "config", "--get-all", key):
            urls += line(to, "config", "--get-all", key).splitlines()
    if not urls or not all(TARGET_URL.fullmatch(u) for u in urls):
        raise Refused("%s is not a clone of github.com/%s" % (to, TARGET))
    there = line(to, "status", "--porcelain", "--ignored")
    if there:
        raise Refused(
            "%s has changes or ignored files in it; take a fresh clone: %s" % (to, there[:300])
        )


def entries(repo, tree):
    """Every file of a tree: {path: (mode, object)}."""
    out = {}
    for row in git(repo, "ls-tree", "-r", "-z", "--full-tree", tree).decode("utf-8").split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            mode, _, sha = meta.split()
            out[path] = (mode, sha)
    return out


def make_tree(root, to, plugin, files):
    """The new tree, written into the clone's objects through an index of its own: the plugin's tree
    and `files` ({path: bytes}), nothing else."""
    names = git(root, "rev-list", "--objects", plugin)
    pack = git(root, "pack-objects", "--stdout", "-q", input=names)
    git(to, "unpack-objects", "-q", input=pack)
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        git(to, "read-tree", "--prefix=%s/" % PLUGIN, plugin, env=env)
        for path, data in files.items():
            sha = git(to, "hash-object", "-w", "--stdin", input=data).decode("ascii").strip()
            git(to, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (sha, path), env=env)
        tree = git(to, "write-tree", env=env).decode("ascii").strip()
    want = {"%s/%s" % (PLUGIN, path) for path in entries(root, plugin)} | set(files)
    if set(entries(to, tree)) != want or line(to, "rev-parse", tree + ":" + PLUGIN) != plugin:
        raise Refused("the new tree is not the plugin and its %d files" % len(files))
    return tree


def check_result(to, tree):
    """What is staged is the whole new tree, and the files on disk are what is staged."""
    if line(to, "write-tree") != tree:
        raise Refused("what is staged is not the new tree")
    if not holds(to, "diff", "--quiet") or line(to, "ls-files", "--others"):
        raise Refused("the files on disk are not what is staged")


def put_in_place(to, tree):
    """The new tree staged and on disk; after any failure the clone is as it was. check_target found
    nothing in it but its own commit, so whatever is untracked by then is ours to clean away."""
    has_commit = holds(to, "rev-parse", "--verify", "HEAD")
    before = "HEAD" if has_commit else git(to, "mktree", input=b"").decode("ascii").strip()
    try:
        git(to, "read-tree", "--reset", "-u", tree)
        check_result(to, tree)
    except BaseException:
        git(to, "read-tree", "--reset", "-u", before)
        git(to, "clean", "-ffdxq")
        raise


def build(ref, to, root=ROOT, main=MAIN):
    """Fill the clone `to` with the plugin of `ref`, staged; what was done, as a dict."""
    check_target(to)
    commit = line(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    tip = line(root, "rev-parse", "--verify", main + "^{commit}")
    if not holds(root, "merge-base", "--is-ancestor", commit, tip):
        raise Refused("%s is not on %s (fetch first, or merge it): %s" % (ref, main, commit))
    plugin = line(root, "rev-parse", "%s:%s" % (commit, PLUGIN))
    odd = [p for p, (mode, _) in entries(root, plugin).items() if not mode.startswith("100")]
    if odd:
        raise Refused("symbolic links or submodules in the plugin: %s" % ", ".join(odd))
    version = said(root, commit, "constants.py", "SKILL_VERSION")
    new = said(root, commit, "ledger.py", "LEDGER_FORMAT")
    if version is None or new is None:
        raise Refused("%s states no version or no ledger format" % ref)
    old_version = old = None
    if holds(to, "rev-parse", "--verify", "HEAD"):
        old_version = said(to, "HEAD", "constants.py", "SKILL_VERSION")
        old = said(to, "HEAD", "ledger.py", "LEDGER_FORMAT")
    if old is not None and int(new) < int(old):
        raise Refused(
            "%s writes ledger format %s and the stable version now writes %s: it could not save to "
            "the records of those who have it. Mend it with a newer version instead "
            "(docs/stable-version.md, Back)" % (version, new, old)
        )
    readme = git(root, "show", tip + ":stable/README.md").decode("utf-8")
    for name, value in (("version", version), ("short", commit[:7]), ("commit", commit)):
        readme = readme.replace("{%s}" % name, value)
    files = {
        ".claude-plugin/marketplace.json": git(root, "show", tip + ":stable/marketplace.json"),
        "README.md": readme.encode("utf-8"),
        "LICENSE.md": git(root, "show", commit + ":LICENSE.md"),
    }
    put_in_place(to, make_tree(root, to, plugin, files))
    return {
        "ok": True,
        "version": version,
        "commit": commit,
        "before": old_version,
        "changed": bool(line(to, "status", "--porcelain")),
        "message": "clinical-cme %s (%s)" % (version, commit[:7]),
    }


def cmd_stable_copy(args):
    try:
        print(json.dumps(build(args.ref, args.to)))
    except Refused as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    return 0
