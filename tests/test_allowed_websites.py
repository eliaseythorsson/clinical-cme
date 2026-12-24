# SPDX-License-Identifier: MIT
"""Issue #593: `hooks/allowed_websites.txt`, the entries a learner adds to "Allowed websites".
Every entry is a host the fetch gate reads, written once, and one that answered the shell
reader with a page in the committed survey (`docs/fetch-survey.md`)."""

import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PLUGIN = os.path.join(ROOT, "plugins", "clinical-cme")
SCRIPTS = os.path.join(PLUGIN, "skills", "clinical-cme", "scripts")
LIST = os.path.join(PLUGIN, "hooks", "allowed_websites.txt")


def load(path, name):
    module = types.ModuleType(name)
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the repo's own file
    return module


check = load(os.path.join(SCRIPTS, "check_sites.py"), "check_sites")
reader = check.load_reader()
gate = reader.load_gate()
hosts = reader.load_hosts(gate)


def entries():
    """[(entry as written, the host the check asks)] as `check_sites.py` reads the list."""
    return check.entries_of(check.read_list(LIST, gate.MAX_LIST), gate)


def test_every_entry_is_a_host_name_the_gate_reads():
    found = entries()
    assert len(found) >= 30
    for entry, host in found:
        assert entry is not None and host is not None, (entry, host)  # a tree has a check host
        assert gate.judge("https://%s/x" % host, hosts)[0], entry
        assert not gate.refused_entry(host), entry  # no registry, no open host
        if entry.startswith("*."):
            assert host.endswith(entry[1:]) and gate.judge("https://%s/x" % entry[2:], hosts)[0]
        else:
            assert entry == host


def test_the_number_of_entries_is_the_same_wherever_it_is_written():
    count = len(entries())
    skill = os.path.join(PLUGIN, "skills", "clinical-cme")
    for path, words in (
        (os.path.join(PLUGIN, "README.md"), "%d medical websites"),
        (os.path.join(skill, "references", "websites_setup.md"), "the %d entries"),
        (os.path.join(ROOT, "docs", "fetch-survey.md"), "learner adds: %d."),
        (os.path.join(ROOT, "docs", "fetch-survey.md"), "writes them (%d):"),
    ):
        with open(path, encoding="utf-8") as fh:
            assert words % count in " ".join(fh.read().split()), path
    assert "www.shotuk.org" in [entry for entry, _host in entries()]  # #606


def test_no_entry_is_written_twice_and_none_is_covered_by_a_tree_of_the_list():
    written = [entry for entry, _host in entries()]
    assert len(written) == len(set(written))
    trees = [entry[1:] for entry in written if entry.startswith("*.")]
    for entry in written:
        assert not any(entry.endswith(tree) for tree in trees if not entry.startswith("*."))


def test_the_file_is_small_plain_text_with_its_reason_at_the_top():
    assert os.path.getsize(LIST) < 16 * 1024  # far under the gate's and the directory's limits
    with open(LIST, encoding="utf-8") as fh:
        text = fh.read()
    assert text.startswith("# The websites a learner adds") and "docs/fetch-survey.md" in text
    assert re.fullmatch(r"[\x20-\x7e\n]*", text)


def test_the_engine_reads_the_same_entries():
    sys.path.insert(0, SCRIPTS)
    try:
        from cme_engine import websites
    finally:
        sys.path.remove(SCRIPTS)
    assert websites.websites_entries(LIST) == [entry for entry, _host in entries()]


def test_every_entry_earned_its_place_in_the_committed_survey():
    with open(os.path.join(ROOT, "docs", "fetch-survey.md"), encoding="utf-8") as fh:
        text = fh.read()
    part = text[text.index("## What a learner enters") : text.index("## Left out")]
    earned = re.findall(r"`([^`]+)`", part.split("\n\n", 2)[2])
    assert [entry for entry, _host in entries()] == earned
    left = text[text.index("## Left out") : text.index("## Hosts the reader")]
    for entry, _host in entries():
        assert "| `%s` | `" % entry not in left.replace("| `%s` | `%s` |" % (entry, entry), "")
