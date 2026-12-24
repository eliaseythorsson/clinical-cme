# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""`maintain.py stable-copy`: the plugin as one commit has it, put into a clone of the repository
that colleagues install from, `clinical-cme-stable` (issue #168; docs/stable-version.md). The
maintainer's tool: it never ships. Python 3.8+, standard library, and git.

    python3 maintain.py stable-copy --ref v9.0.0 --to <clone of clinical-cme-stable>

It replaces every tracked file of the clone and stages the result. It never commits and never pushes:
its answer ends with the commit's message, for whoever does. The plugin folder is taken from git, not
from the files on disk, and compared afterwards as git trees, so what a colleague gets is that commit's
plugin, byte for byte.

Refused, with nothing changed: a folder that is not the top of a clone of clinical-cme-stable, a clone
with changes in it, a commit that is not on main, and a version that writes an older ledger format
than the one there now, since it could not save to a record the newer one has written (ADR 0021)."""

import io
import json
import os
import re
import subprocess
import tarfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PLUGIN = "plugins/clinical-cme"
SCRIPTS = PLUGIN + "/skills/clinical-cme/scripts/cme_engine/"
TARGET = "clinical-cme-stable"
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
    url = line(to, "remote", "get-url", "origin")
    if not re.search(r"[/:]%s(\.git)?/?$" % re.escape(TARGET), url):
        raise Refused("%s is a clone of %s, not of %s" % (to, url, TARGET))
    if line(to, "status", "--porcelain"):
        raise Refused("%s has changes in it: commit or drop them first" % to)


def build(ref, to, root=ROOT, main=MAIN):
    """Fill the clone `to` with the plugin of `ref`, staged; what was done, as a dict."""
    check_target(to)
    commit = line(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    if not holds(root, "merge-base", "--is-ancestor", commit, main):
        raise Refused("%s is not on %s (fetch first, or merge it): %s" % (ref, main, commit))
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
    # everything is read before anything is removed
    archive = git(root, "archive", "--format=tar", commit, PLUGIN)
    licence = git(root, "show", commit + ":LICENSE.md")
    with open(os.path.join(root, "stable", "marketplace.json"), "rb") as fh:
        market = fh.read()
    with open(os.path.join(root, "stable", "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    for name, value in (("version", version), ("short", commit[:7]), ("commit", commit)):
        readme = readme.replace("{%s}" % name, value)

    git(to, "rm", "-r", "-q", "--ignore-unmatch", ".")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(to)
    os.makedirs(os.path.join(to, ".claude-plugin"), exist_ok=True)
    for rel, data in (
        (".claude-plugin/marketplace.json", market),
        ("README.md", readme.encode("utf-8")),
        ("LICENSE.md", licence),
    ):
        with open(os.path.join(to, *rel.split("/")), "wb") as fh:
            fh.write(data)
    git(to, "add", "-A", "-f", "--", ".claude-plugin", "README.md", "LICENSE.md", "plugins")
    staged = line(to, "rev-parse", "%s:%s" % (line(to, "write-tree"), PLUGIN))
    if staged != line(root, "rev-parse", "%s:%s" % (commit, PLUGIN)):
        raise Refused("the copy is not the plugin of %s: do not commit it" % commit)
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
