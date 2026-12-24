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
    git(to, "remote", "add", "origin", "https://github.com/someone/clinical-cme-stable")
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


@pytest.mark.parametrize("wrong", ["not a clone", "another repository", "inside", "changes"])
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
        git(to, "remote", "set-url", "origin", "https://github.com/someone/clinical-cme")
    elif wrong == "inside":
        target = to / "sub"
        target.mkdir()
    with pytest.raises(sc.Refused):
        sc.build(ref, str(target), root=str(root), main="main")
    assert (to / "mine.txt").read_text() == "mine"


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


def test_the_install_words_send_colleagues_to_the_stable_version():
    guide = read(*(PLUGIN.split("/") + ["README.md"]))
    assert "5. Type `eliaseythorsson/clinical-cme-stable` and confirm." in guide
    for text in (guide, read("README.md")):
        assert "/plugin marketplace add eliaseythorsson/clinical-cme-stable\n" in text
        assert "/plugin install clinical-cme@clinical-cme-stable\n" in text
