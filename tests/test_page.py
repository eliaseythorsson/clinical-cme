"""The learner's page as the engine ships it (issue #54): its version, and an older page in a store
replaced once, with every file and the page file it reads. A made-up ledger (STATE) and the store it
makes (`store_with`) serve the page's own tests, tests/test_folio_*.py. That the page file gives nothing
away is tested in tests/test_page_file.py."""

import copy
import json
import os
import shutil

import pytest

from conftest import load_engine

STATE = {
    "schema": 4,
    "skill_version": "8.0.0",
    "gen": 3,
    "next_id": "S0004",
    "updated": "2020-03-05",
    "config": {
        "mcqs": 2,
        "focused": 1,
        "case": True,
        "session_minutes": 30,
        "round_set_at": "2020-01-01T10:00:00Z",
        "target_sessions_per_week": 3,
        "guideline_region": "UK",
        "lab_units": "SI",
        "blood_gas_units": "kPa",
    },
    "profile": {
        "display_name": "Dr Example",
        "specialty": "Geriatrics",
        "domain_self_ratings": {"AAA": {"rating": 2}},
    },
    "topics": {
        # overdue and weakest: a page ordered by urgency would list this first
        "AAA-01": {"label": "Alpha topic", "mastery": 2, "last": "2020-01-02", "due": "2020-01-09"},
        "BBB-02": {"label": "Beta topic", "mastery": 4, "last": "2020-03-04", "due": "2031-05-06"},
        "CCC-03": {"label": "Gamma topic", "mastery": 5, "last": "2020-02-03", "due": "2020-02-20"},
        # named by the learner as shaky, never tested: it has a gap and no result
        "DDD-04": {
            "label": "UNTESTED-GAP-TOPIC",
            "mastery": None,
            "last": None,
            "due": "2020-01-05",
        },
    },
    "gaps": [
        {
            "id": "G0001",
            "topic": "AAA-01",
            "gap": "SECRET-GAP-TEXT",
            "source": ["graded"],
            "opened": "2020-01-02",
        }
    ],
    "sessions": [
        {
            "id": "S0001",
            "date": "2020-03-04",
            "title": "PAST-SESSION-TITLE",
            "score": 3.5,
            "minutes": 31,
        },
        {"id": "S0002", "date": "2020-03-05", "title": "OTHER-PAST-SESSION", "score": 4.5},
    ],
    "review": {"next_due": "2031-01-01", "period_start": "2020-03-01"},
    "drills": [{"code": "bias:SECRET-DRILL"}],
    "blueprint": {
        "AAA": {
            "name": "Alphology",
            "weight": 1.0,
            "topics": {"AAA-01": "Alpha topic", "AAA-09": "UNTESTED-TOPIC"},
        }
    },
    "block": {
        "theme": "AAA",
        "round": 4,
        "length": 12,
        "started": "2020-01-02",
        "reason": "SECRET-REASON",
    },
}
SECRETS = (
    "SECRET-GAP-TEXT",
    "SECRET-DRILL",
    "SECRET-REASON",
    "UNTESTED-TOPIC",
    "UNTESTED-GAP-TOPIC",
    "DDD-04",
    "G0001",
)


def load_cme():
    return load_engine()


def store_with(root, state=STATE, page=True, extra=None):
    """A store folder as the page is served it: the ledger (which the page must not read), the
    page file the engine writes for it, and any other files."""
    data = os.path.join(str(root), "data")
    os.makedirs(data, exist_ok=True)
    with open(os.path.join(data, "state.json"), "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    if page:
        cme = load_cme()
        doc = cme.page_doc(cme.make_current(copy.deepcopy(state))) if page is True else page
        with open(os.path.join(data, "page.json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    for rel, obj in (extra or {}).items():
        path = os.path.join(str(root), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
    return str(root)


# ---- node in CI ---------------------------------------------------------------------------------


# ---- the template itself ----------------------------------------------------------------------


def test_template_version_matches_cme():
    cme = load_cme()
    index = dict(cme.page_files())["index.html"]
    with open(index, encoding="utf-8") as fh:
        m = cme.PAGE_VERSION_RE.search(fh.read())
    assert m and m.group(1) == cme.PAGE_VERSION
    assert cme.version_tuple(cme.PAGE_VERSION) > cme.version_tuple(
        "5.0.0"
    )  # bumped with the page file


# ---- the one-time upgrade ---------------------------------------------------------------------


@pytest.mark.parametrize("old", ["4.2.1", "5.0.0"])
def test_older_page_is_upgraded_once(tmp_path, old):
    cme = load_cme()
    store = tmp_path / "store"
    store.mkdir()
    (store / "index.html").write_text(
        '<meta name="cme-page-version" content="%s">Open gaps' % old, encoding="utf-8"
    )
    work = tmp_path / "work"
    work.mkdir()
    info = {"store": str(store)}
    warnings = []
    assert cme.page_upgrade(str(work), info, warnings) == {"from": old, "to": cme.PAGE_VERSION}
    new = (work / "publish" / "index.html").read_text(encoding="utf-8")
    assert 'content="%s"' % cme.PAGE_VERSION in new
    assert {f["as"] for f in cme.publish_set(str(work), info)} == {
        rel for rel, _ in cme.page_files()
    }
    # the upgraded page is in the publish set and current, so the next save leaves it alone
    assert cme.page_upgrade(str(work), info, warnings) is None
    # and so does a later job, once it is in the store
    shutil.copytree(work / "publish", store, dirs_exist_ok=True)
    later = tmp_path / "later"
    later.mkdir()
    assert cme.page_upgrade(str(later), info, warnings) is None
    assert not (later / "publish").exists()
    assert warnings == []


def test_a_page_that_read_the_ledger_is_replaced_together_with_its_first_page_file(work):
    """The upgrade path of this version: a store whose page still reads the ledger and the index
    gets the new page and the page file it needs in the same publish set."""
    work.init()
    os.remove(work.store("data", "page.json"))  # a store from before the page file
    work.write(
        os.path.join("store", "data", "index.json"), {"schema": 1, "sessions": [], "reviews": []}
    )
    work.write(
        os.path.join("store", "index.html"),
        '<meta name="cme-page-version" content="5.0.0">state.gaps',
    )
    saved = work.save_round("2026-11-02")
    names = [f["as"] for f in saved["files"]]
    assert saved["page_upgraded"] == {"from": "5.0.0", "to": load_cme().PAGE_VERSION}
    assert (
        names.index("data/page.json") < names.index("index.html") < names.index("data/state.json")
    )
    assert "data/index.json" not in names
    assert work.read_json("publish", "data", "page.json")["page_version"] == load_cme().PAGE_VERSION
    assert {rel for rel, _ in load_cme().page_files()} <= set(names)


# ---- what the page renders --------------------------------------------------------------------


# ---- the estimate is the engine's ---------------------------------------------------------------


# ---- export: a full backup, with a warning ------------------------------------------------------


# ---- a store from before the page file ----------------------------------------------------------


HOSTILE = (
    '**Feedback** with a [guideline](https://www.escardio.org/x) and <img src=x onerror="alert(1)">\n\n'
    "<script>alert(2)</script>\n\n[read this](javascript:alert(3)) <javascript:alert(4)> "
    "![tracker](https://evil.example/pixel.png)\n"
)


# ---- your tools (issue #439) ------------------------------------------------------------------


# ---- websites to add (issue #733) -------------------------------------------------------------
