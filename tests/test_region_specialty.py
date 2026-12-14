"""Region and specialty: defaults at setup, a one-line change later, and what the author and examiner see."""

import pytest

from examples import cme


def start(work, today="2026-11-02", publish=False):
    if publish:
        work.publish()
    out = work.start(today)
    return out, work.read_json("plan.json")


def test_setup_defaults_to_international_and_internal_medicine(work):
    work.init()
    st = work.read_ledger()
    assert st["config"]["guideline_region"] == "International"
    assert st["profile"]["specialty"] == "Internal/hospital medicine"
    status, plan = start(work)
    for seen in (status, plan):  # examiner (start output) and author (plan file)
        assert seen["guideline_region"] == "International"
        assert seen["specialty"] == "Internal/hospital medicine"
    assert plan["profile"]["specialty"] == "Internal/hospital medicine"


def test_setup_answers_replace_the_defaults(work):
    work.init(config={"guideline_region": "UK"}, profile={"specialty": "Cardiology"})
    status, plan = start(work)
    assert (status["guideline_region"], status["specialty"]) == ("UK", "Cardiology")
    assert (plan["guideline_region"], plan["specialty"]) == ("UK", "Cardiology")


def test_one_settings_call_changes_either_later(work):
    work.init()
    work.open()
    out = work.run_json(
        "settings", "--work", work.path, "--config", '{"guideline_region": "North America"}'
    )
    assert out["guideline_region"] == "North America"
    assert out["specialty"] == "Internal/hospital medicine"  # untouched
    out = work.run_json("settings", "--work", work.path, "--profile", '{"specialty": "Geriatrics"}')
    assert (out["guideline_region"], out["specialty"]) == ("North America", "Geriatrics")
    status, plan = start(work, publish=True)
    assert (status["guideline_region"], status["specialty"]) == ("North America", "Geriatrics")
    assert (plan["guideline_region"], plan["profile"]["specialty"]) == (
        "North America",
        "Geriatrics",
    )


@pytest.mark.parametrize("skipped", ["", "  ", None])
def test_a_skipped_region_at_setup_is_international(work, skipped):
    work.init(config={"guideline_region": skipped})
    assert work.read_ledger()["config"]["guideline_region"] == "International"
    status, plan = start(work)
    assert status["guideline_region"] == plan["guideline_region"] == "International"


def test_a_ledger_without_a_region_gets_the_default():
    # a missing or blank region reads as International whatever the ledger's stamp: the ledgers
    # that read it as the old default (before 7.0) are no longer read at all (issues #56, #135)
    for stamp in (cme.SKILL_VERSION, "7.0.0"):
        for region in (None, "", "  "):
            st = cme.new_state(cme.parse_date("2026-01-05"))
            st["skill_version"], st["config"]["guideline_region"] = stamp, region
            assert cme.upgrades_needed(st) == []
            assert cme.make_current(st)["config"]["guideline_region"] == "International"


def test_no_iceland_default_in_the_shipped_plugin():
    # issue #56: Iceland/Europe is named only as a region the central tag checks are for (and its
    # alias in guideline_records.md, once state_schema.md §10), and in the changelog; the upgrade
    # step that kept it went with #135
    import glob
    import os

    from conftest import ROOT

    plugin = os.path.join(ROOT, "plugins", "clinical-cme")
    naming = set()
    for path in glob.glob(os.path.join(plugin, "**", "*"), recursive=True):
        if os.path.isfile(path) and path.endswith((".md", ".py", ".json", ".html")):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            assert "Icelandic" not in text, path
            if "Iceland" in text:
                naming.add(os.path.basename(path))
    assert naming <= {"guideline_records.md", "guideline_checks.json", "CHANGELOG.md"}
    assert cme.DEFAULT_CONFIG["guideline_region"] == "International"


def test_the_engines_messages_give_no_icelandic_examples():
    # issue #135: the leftover Reykjavik example (the UTC offset message) is neutral
    import glob
    import os

    scripts = os.path.dirname(cme.__file__)
    for path in glob.glob(os.path.join(scripts, "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        assert "Reykjavik" not in text and "Iceland" not in text, path
