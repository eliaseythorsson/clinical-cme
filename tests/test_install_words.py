# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The install words send colleagues to the stable version (issue #168, docs/stable-version.md)."""

import os

from conftest import ROOT


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


GUIDE = read("plugins", "clinical-cme", "README.md")


def test_every_install_route_is_the_stable_repository():
    assert "5. Type `eliaseythorsson/clinical-cme-stable` and confirm." in GUIDE
    for text in (GUIDE, read("README.md")):
        assert "/plugin marketplace add eliaseythorsson/clinical-cme-stable\n" in text
        assert "/plugin install clinical-cme@clinical-cme-stable\n" in text
        assert "marketplace add eliaseythorsson/clinical-cme\n" not in text
        # a listing in Claude's directory is on hold (#167), so no route goes through it
        assert "listed" not in text and "Claude directory" not in text


def test_the_new_marketplace_is_added_before_the_old_plugin_is_removed():
    change = GUIDE.split("**If you already have the plugin")[1].split("Your record is not")[0]
    steps = [
        change.index(w) for w in ("Add the new marketplace", "remove the plugin", "Add the plugin")
    ]
    assert steps == sorted(steps)
