# SPDX-License-Identifier: MIT
"""Run Folio (templates/folio) under node from a test: `run(...)` opens the page as the learner has it
and gives back what it became; `core(...)` evaluates a snippet with the scripts that have no page. The
spec, the actions and the output are documented at the top of tests/folio_harness.js.

    out = folio.run(tmp_path, page={...}, db={}, today="2026-12-22", actions=["#cards-link", ...])
    out.seen("home-root"); out["db"]["cme/prefs"]; out.flat()["ids"]["home-line"]

An error on the page (thrown, logged or an unhandled rejection) fails the run unless `errors=True`; an
action on something that is not on the screen fails it unless `strict=False` (ported tests that tap what
is hidden to show that nothing happens)."""

import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import SKILL, load_engine

FOLDER = os.path.join(SKILL, "templates", "folio")
HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "folio_harness.js")
SLOT = '"{{ANKI_HEADER}}"'
DAY = "2026-12-22"


def node():
    """The node binary. Without it the tests are skipped, except in CI, where that is a failure."""
    exe = shutil.which("node")
    if not exe:
        if os.environ.get("CI"):
            pytest.fail("node is not installed, and CI must run the page's tests (tests.yml)")
        pytest.skip("node is not installed")
    return exe


def filled():
    """What publishing puts into the scripts: the Anki header of the engine (cards.py)."""
    return {"js/deck-comforts.js": [[SLOT, json.dumps(load_engine().ANKI_HEADER)]]}


def text(*parts):
    """A file of the page as it stands: text("js", "home.js"), text("folio.css")."""
    with open(os.path.join(FOLDER, *parts), encoding="utf-8") as fh:
        return fh.read()


class Result(dict):
    """The harness's output, with short ways to what tests ask most."""

    def seen(self, name=None):
        """What the learner sees, of the whole page or of one element."""
        return self["seen"] if name is None else self["ids"][name]["seen"]

    def html(self, name):
        return self["ids"][name]["html"]

    def shown(self, name):
        """Is this element there and on the screen?"""
        return name in self["ids"] and self["ids"][name]["visible"]

    def flat(self):
        """The shape page_harness.js gave: `ids` as text or HTML, `hidden`, `tab`, `styles`, `db` as
        the list of writes and `db_docs` as the documents."""
        ids = self["ids"]
        return dict(
            self,
            ids={k: v["html"] if "<" in v["html"] else v["text"] for k, v in ids.items()},
            hidden={k: v["hidden"] for k, v in ids.items()},
            tab={k: v["tab"] for k, v in ids.items()},
            styles={
                k: dict(re.findall(r"([\w-]+):\s*([^;]+)", v["attrs"]["style"]))
                for k, v in ids.items()
                if "style" in v["attrs"]
            },
            db=self["wrote"],
            db_docs=self["db"] or {},
        )


def write_store(root, page=None, sessions=None, reviews=None, blueprint=None, cards=None, **more):
    """A store folder: data/page.json, the session and review documents, data/blueprint.json, round
    files ({name: doc} under cards/) and any other file, {"data/x.json": doc}."""
    files = {}
    if page is not None:
        files["data/page.json"] = page
    if blueprint is not None:
        files["data/blueprint.json"] = blueprint
    for folder, docs in (("sessions", sessions), ("reviews", reviews)):
        for name, doc in (docs or {}).items():
            files["data/%s/%s.json" % (folder, name)] = doc
    for name, doc in (cards or {}).items():
        files["cards/%s.json" % name] = doc
    files.update(more.get("extra") or {})
    for rel, doc in files.items():
        path = os.path.join(str(root), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    return str(root)


def _node(args, **env):
    r = subprocess.run(
        [node(), HARNESS, *args],
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        env=dict(os.environ, **env),
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def run(tmp_path, actions=(), errors=False, strict=True, today=DAY, folder=FOLDER, **spec):
    """Open the page. `store=<folder>`, or `page=`, `sessions=`, `reviews=`, `blueprint=`, `cards=`,
    `extra=` to have one written under tmp_path; everything else goes into the spec as it is."""
    n = len(list(tmp_path.glob("folio-*.json")))
    parts = {
        k: spec.pop(k)
        for k in ("page", "sessions", "reviews", "blueprint", "cards", "extra")
        if k in spec
    }
    if parts:
        assert "store" not in spec, "either a store or its parts"
        spec["store"] = write_store(tmp_path / ("store-%d" % n), **parts)
    for k in ("store", "files"):
        if spec.get(k):
            spec[k] = str(spec[k])
    spec = dict({"replace": filled()}, **spec)
    spec.update(actions=list(actions), strict=strict, today=today)
    path = tmp_path / ("folio-%d.json" % n)
    path.write_text(json.dumps(spec), encoding="utf-8")
    out = Result(_node([folder, "page", str(path)]))
    assert errors or not out["errors"], "\n".join(out["errors"])
    return out


def core(tmp_path, snippet, folder=FOLDER):
    """The value of a snippet that sees FSRS, DeckCore, DeckComforts, DeckFigures, DeckSigning, Chain."""
    path = tmp_path / "snippet.js"
    path.write_text(snippet, encoding="utf-8")
    return _node([folder, "core", str(path)], FOLIO_REPLACE=json.dumps(filled()))
