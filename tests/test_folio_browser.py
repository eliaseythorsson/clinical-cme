# SPDX-License-Identifier: MIT
"""Folio in a real browser (tests/folio_browser): no script error, no request elsewhere, nothing wider than a
phone, on the shell's own views. For developers: skipped where Playwright or Chrome is missing, as in CI. The
sample learner is checked everywhere, since the pictures rest on it."""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "folio_browser"))
import sample  # noqa: E402  (a folder of tools, not a package)


@pytest.mark.parametrize("variant", sample.VARIANTS)
def test_the_sample_learner_is_whole(variant):
    files, db = sample.sample(variant)
    json.dumps([files, db])
    page = files.get("data/page.json")
    assert (page is None) == (variant in ("setup", "legacy"))
    for m in (page or {}).get("misconceptions", []):
        assert "data/sessions/%s.json" % m["session"] in files
    points = [
        p
        for a in files.get("data/blueprint.json", {}).get("areas", [])
        for t in a["topics"]
        for s in t["subtopics"]
        for p in s["points"]
    ]
    assert page is None or len(points) > 500
    for path, doc in db.items():
        if path.startswith("cards/"):
            assert path == "cards/" + doc["id"]


def test_the_shell_in_a_real_browser():
    pytest.importorskip("playwright.sync_api")
    import shots

    if not shots.chrome():
        pytest.skip("no Chrome here")
    with shots.browser() as shoot:
        for route, width, night, query, do in (
            ("home", 320, False, "", ()),
            ("home", 390, True, "variant=setup&owner=0", ("click:Copy the request",)),
            ("home", 390, False, "variant=first", ("click:Menu",)),
            ("home", 1280, True, "offline=1&latency=50", ()),
            ("parts", 320, True, "", ()),
        ):
            wrong = [w for w in shoot(route, width, night, query, do) if "/icon" not in w]
            assert not wrong, (route, width, query, wrong)


def test_large_text_breaks_no_word_and_widens_nothing():
    pytest.importorskip("playwright.sync_api")
    import shots

    if not shots.chrome():
        pytest.skip("no Chrome here")
    with shots.browser() as shoot:
        for route in ("home", "session-S0043", "progress", "library", "blueprint", "preferences"):
            wrong = [
                w
                for w in shoot(route, 390, text=200)
                if "broken word" in w or "sideways" in w or "reaches past" in w
            ]
            assert not wrong, (route, wrong)


def test_no_control_in_focus_is_hidden_by_the_save_bar():
    pytest.importorskip("playwright.sync_api")
    import shots

    if not shots.chrome():
        pytest.skip("no Chrome here")
    under = """() => {
      const e = document.activeElement, bar = document.getElementById("save-bar");
      const low = e.getBoundingClientRect().top >= bar.getBoundingClientRect().top;
      return !bar.contains(e) && low ? e.id || e.textContent.slice(0, 30) : "";
    }"""
    hidden = []

    def through(page):
        page.set_viewport_size({"width": 390, "height": 600})
        page.locator("#sw-two").click()
        page.locator("#n-mcq").focus()
        for _ in range(45):
            page.keyboard.press("Tab")
            hidden.append(page.evaluate(under))

    with shots.browser() as shoot:
        shoot("preferences", 390, then=through)
    assert len(hidden) == 45 and not [h for h in hidden if h]
