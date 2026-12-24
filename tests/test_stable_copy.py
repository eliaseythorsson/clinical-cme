# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The version colleagues install (issue #168, docs/stable-version.md): `maintain.py stable-copy` puts
the plugin of one commit, and only that, into a clone of clinical-cme-stable. Each test makes its own
small source and target, so nothing here needs the repository's history or the network."""

import importlib.util
import json
import os
import subprocess

import pytest

from conftest import ROOT

PLUGIN = "plugins/clinical-cme"
ENGINE = PLUGIN + "/skills/clinical-cme/scripts/cme_engine/"


def load():
    path = os.path.join(ROOT, "stable_copy.py")
    spec = importlib.util.spec_from_file_location("stable_copy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sc = load()


def git(repo, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    p = subprocess.run(["git", "-C", str(repo)] + who + list(args), capture_output=True, check=True)
    return p.stdout.decode("utf-8").strip()


def write(repo, files):
    for rel, text in files.items():
        path = repo.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def release(repo, version, fmt=1, **files):
    write(
        repo,
        {
            ENGINE + "constants.py": 'SKILL_VERSION = "%s"\n' % version,
            ENGINE + "ledger.py": "LEDGER_FORMAT = %d\n" % fmt,
        },
    )
    write(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", version)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path):
    root, to = tmp_path / "source", tmp_path / "stable"
    for repo in (root, to):
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
    git(to, "remote", "add", "origin", "https://github.com/eliaseythorsson/clinical-cme-stable")
    write(
        root,
        {
            "LICENSE.md": "licence",
            "maintain.py": "not for colleagues",
            PLUGIN + "/run.sh": "#!/bin/sh\n",
            "stable/marketplace.json": "{}\n",
            "stable/README.md": "{version} {short} {commit}\n",
        },
    )
    (root / PLUGIN / "run.sh").chmod(0o755)
    return root, to


def put(repos, ref):
    root, to = repos
    out = sc.build(ref, str(to), root=str(root), main="main")
    if out["changed"]:
        git(to, "commit", "-qm", out["message"])
    return out


def test_the_copy_is_that_commits_plugin_and_not_mains(repos):
    root, to = repos
    first = release(root, "9.0.0")
    git(root, "tag", "v9.0.0")
    release(root, "9.1.0", **{PLUGIN + "/new.md": "later"})
    out = put(repos, "v9.0.0")
    assert (out["version"], out["commit"], out["before"]) == ("9.0.0", first, None)
    assert out["message"] == "clinical-cme 9.0.0 (%s)" % first[:7]
    assert git(to, "rev-parse", "HEAD:" + PLUGIN) == git(root, "rev-parse", first + ":" + PLUGIN)
    top = git(to, "ls-tree", "--name-only", "HEAD").split()
    assert sorted(top) == [".claude-plugin", "LICENSE.md", "README.md", "plugins"]
    assert (to / "README.md").read_text() == "9.0.0 %s %s\n" % (first[:7], first)
    assert git(to, "ls-files", "-s", PLUGIN + "/run.sh").startswith("100755")


def test_forward_and_back_leave_nothing_of_the_other_version(repos):
    root, to = repos
    one = release(root, "9.0.0", **{PLUGIN + "/old.md": "old"})
    git(root, "rm", "-q", PLUGIN + "/old.md")
    two = release(root, "9.1.0", **{PLUGIN + "/new.md": "new"})
    put(repos, one)
    assert put(repos, two)["before"] == "9.0.0"
    assert not (to / PLUGIN / "old.md").exists()
    assert put(repos, two)["changed"] is False
    assert put(repos, one)["before"] == "9.1.0"
    assert (to / PLUGIN / "old.md").exists() and not (to / PLUGIN / "new.md").exists()
    assert git(to, "rev-list", "--count", "HEAD") == "3"  # back is a new commit, never a rewrite


def test_back_past_a_ledger_format_is_refused(repos):
    root, to = repos
    old, new = release(root, "9.0.0", fmt=1), release(root, "9.1.0", fmt=2)
    put(repos, new)
    before = git(to, "rev-parse", "HEAD")
    with pytest.raises(sc.Refused, match="could not save"):
        put(repos, old)
    assert git(to, "rev-parse", "HEAD") == before and not git(to, "status", "--porcelain")


def test_a_commit_that_is_not_on_main_is_refused(repos):
    root, to = repos
    release(root, "9.0.0")
    git(root, "switch", "-qc", "draft")
    draft = release(root, "9.1.0")
    with pytest.raises(sc.Refused, match="not on main"):
        put(repos, draft)
    assert not git(to, "status", "--porcelain")


@pytest.mark.parametrize(
    "wrong",
    ["not a clone", "another repository", "another owner", "pushes elsewhere", "inside", "changes"],
)
def test_a_wrong_target_is_refused_and_left_alone(repos, wrong):
    root, to = repos
    ref = release(root, "9.0.0")
    target = to
    (to / "mine.txt").write_text("mine", encoding="utf-8")
    if wrong != "changes":
        git(to, "add", "-A")
        git(to, "commit", "-qm", "mine")
    if wrong == "not a clone":
        target = to.parent / "nowhere"
    elif wrong == "another repository":
        git(to, "remote", "set-url", "origin", "https://github.com/eliaseythorsson/clinical-cme")
    elif wrong == "another owner":
        git(to, "remote", "set-url", "origin", "https://github.com/someone/clinical-cme-stable")
    elif wrong == "pushes elsewhere":
        git(to, "config", "remote.origin.pushurl", "https://github.com/someone/clinical-cme-stable")
    elif wrong == "inside":
        target = to / "sub"
        target.mkdir()
    with pytest.raises(sc.Refused):
        sc.build(ref, str(target), root=str(root), main="main")
    assert (to / "mine.txt").read_text() == "mine"


def test_the_manifest_and_readme_are_mains_not_the_disks(repos):
    """An edit in `stable/` that is not merged never goes out, committed on a branch or not; and a
    step back keeps the manifest that main has now."""
    root, to = repos
    first = release(root, "9.0.0")
    release(root, "9.1.0", **{"stable/marketplace.json": '{"merged": 1}\n'})
    git(root, "switch", "-qc", "draft")
    release(root, "9.2.0", **{"stable/marketplace.json": '{"draft": 1}\n'})
    write(root, {"stable/marketplace.json": "{}edited", "stable/README.md": "edited"})
    put(repos, first)
    assert (to / ".claude-plugin/marketplace.json").read_text() == '{"merged": 1}\n'
    assert (to / "README.md").read_text().startswith("9.0.0 ")


def test_ignored_files_in_the_clone_are_refused_and_left_alone(repos):
    root, to = repos
    ref = release(root, "9.0.0")
    put(repos, ref)
    (to / ".git/info").mkdir(exist_ok=True)
    (to / ".git/info/exclude").write_text("*.log\n", encoding="utf-8")
    (to / ".claude-plugin/private.log").write_text("mine", encoding="utf-8")
    with pytest.raises(sc.Refused, match="private.log"):
        put(repos, ref)
    assert (to / ".claude-plugin/private.log").read_text() == "mine"


def test_the_staged_tree_holds_the_plugin_and_the_three_files_only(repos):
    root, to = repos
    ref = release(root, "9.0.0")
    git(to, "commit", "-qm", "empty", "--allow-empty")
    write(to, {"plugins/other/x.md": "x", ".claude-plugin/extra.json": "{}", "top.md": "x"})
    git(to, "add", "-A")
    git(to, "commit", "-qm", "by hand")
    put(repos, ref)
    plugin = git(root, "ls-tree", "-r", "--name-only", ref, PLUGIN + "/").split()
    assert sorted(git(to, "ls-files").split()) == sorted(
        plugin + [".claude-plugin/marketplace.json", "LICENSE.md", "README.md"]
    )


def test_a_symbolic_link_in_the_plugin_is_refused_before_anything_changes(repos):
    root, to = repos
    good = release(root, "9.0.0")
    put(repos, good)
    os.symlink("/etc/hosts", str(root / PLUGIN / "link"))
    bad = release(root, "9.1.0")
    with pytest.raises(sc.Refused, match="link"):
        put(repos, bad)
    assert not git(to, "status", "--porcelain", "--ignored")


@pytest.mark.parametrize("first", [True, False])
def test_a_late_failure_puts_the_clone_back(repos, monkeypatch, first):
    """Whatever fails after the files are changed, the clone is as it was: with a version in it, or
    empty before the first one."""
    root, to = repos
    one = release(root, "9.0.0", **{PLUGIN + "/old.md": "old"})
    git(root, "rm", "-q", PLUGIN + "/old.md")
    two = release(root, "9.1.0", **{PLUGIN + "/new.md": "new"})
    if not first:
        put(repos, one)

    def fails(*args):
        assert (to / PLUGIN / "new.md").exists()  # the files are changed by now
        raise sc.Refused("too late")

    monkeypatch.setattr(sc, "check_result", fails)
    with pytest.raises(sc.Refused, match="too late"):
        put(repos, two)
    assert not git(to, "status", "--porcelain", "--ignored")
    assert (to / PLUGIN / "old.md").exists() is not first
    assert not (to / PLUGIN / "new.md").exists()


# ---- what this repository holds of it ----


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_the_two_marketplaces_offer_the_same_plugin_under_two_names():
    """Two marketplaces of one name cannot stand side by side, and the plugin's own name is fixed
    (#56); the source is a plain path and the entry has no version, as in the main one."""
    ours = json.loads(read(".claude-plugin", "marketplace.json"))
    stable = json.loads(read("stable", "marketplace.json"))
    assert (ours["name"], stable["name"]) == ("clinical-cme", "clinical-cme-stable")
    assert stable["plugins"] == ours["plugins"]
    assert [p["name"] for p in stable["plugins"]] == ["clinical-cme"]
