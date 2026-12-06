# SPDX-License-Identifier: MIT
"""Issue #211: podcast shows with their RSS feeds. A shipped default list
(templates/podcast_shows.json), the learner's own shows ("my shows", `podcast_sources.trusted` with
`feeds`) read first, the feeds of a round in `feeds.json` beside the plan, and the checker's
matcher `cme.py feed-match`, which finds a topic's episodes in a fetched feed by its names."""

import json
import os
import re

import pytest

from conftest import CME, SKILL, run_script
from examples import cme
from test_finish_prepare import DAY, Next
from test_work_folder import Round

FEEDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "feeds")
SHOWS = os.path.join(SKILL, "templates", "podcast_shows.json")


def feed_match(names, *feeds, ok=True):
    out = []
    for name in feeds:
        r = run_script(CME, ["feed-match", "--names", names, "--file", os.path.join(FEEDS, name)])
        assert (r.returncode == 0) is ok, r.stdout + r.stderr
        out.append(json.loads(r.stdout))
    return out


# ---------------------------------------------------------------- the matcher on feed entries


def test_the_four_missed_episodes_are_found_by_their_names_in_the_feeds():
    """The four episodes of #193: titled by the organism or the parent condition, two of them
    under the old 15-minute floor."""
    fungal = feed_match("mucormycosis; Mucorales; zygomycosis", "idiots.xml", "emdocs.xml")
    found = {(m["title"], m["minutes"]) for r in fungal for m in r["matched"]}
    assert found == {("121. Moulds: Mucorales", 69), ("Episode 38: Mucormycosis", 11)}
    fever = feed_match(
        "neutropenic fever; febrile neutropenia; neutropenia", "rebel_core_cast.xml", "core_im.xml"
    )
    found = {(m["title"], m["minutes"]) for r in fever for m in r["matched"]}
    assert found == {("122.0 - Neutropenic Fever", 9), ("#185 Neutropenia: 5 Pearls Segment", 45)}


def test_the_matcher_keeps_5_to_120_minutes_and_says_what_matched_where():
    emdocs, core_im = feed_match("mucormycosis; neutropenia", "emdocs.xml", "core_im.xml")
    assert emdocs["entries"] == 2 and emdocs["out_of_range"] == 1  # the 3-minute one
    assert core_im["entries"] == 3 and core_im["out_of_range"] == 1  # the 150-minute one
    (pearls,) = core_im["matched"]
    assert pearls["names"] == ["neutropenia"] and pearls["in"] == "title"
    (idiots,) = feed_match("amphotericin", "idiots.xml")
    (hit,) = idiots["matched"]
    assert hit["in"] == "description" and hit["link"] == "https://example.org/idiots/121"


def test_a_name_matches_at_the_start_of_a_word_only():
    (r,) = feed_match("tropenic", "rebel_core_cast.xml")
    assert r["matched"] == []
    (r,) = feed_match("NEUTROPENIC", "rebel_core_cast.xml")
    assert len(r["matched"]) == 1


def test_the_feed_can_come_on_standard_input():
    with open(os.path.join(FEEDS, "emdocs.xml"), encoding="utf-8") as fh:
        r = run_script(CME, ["feed-match", "--names", "mucormycosis"], input=fh.read())
    assert r.returncode == 0, r.stderr
    assert [m["minutes"] for m in json.loads(r.stdout)["matched"]] == [11]


@pytest.mark.parametrize(
    "value,minutes",
    [("540", 9), ("11:02", 11), ("01:09:12", 69), ("", None), ("about an hour", None)],
)
def test_the_length_of_an_episode(value, minutes):
    assert cme.duration_minutes(value) == minutes


def test_a_feed_with_entities_or_no_names_is_refused(tmp_path):
    bomb = tmp_path / "bomb.xml"
    bomb.write_text('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss>&a;</rss>')
    r = run_script(CME, ["feed-match", "--names", "x", "--file", str(bomb)])
    assert r.returncode != 0 and "entities" in r.stdout
    wide = tmp_path / "wide.xml"  # UTF-16 hides "<!ENTITY" from a byte search
    wide.write_bytes(
        '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE r [<!ENTITY a "neutropenia">]>'
        "<rss><channel><item><title>&a;</title></item></channel></rss>".encode("utf-16")
    )
    r = run_script(CME, ["feed-match", "--names", "neutropenia", "--file", str(wide)])
    assert r.returncode != 0 and "entities" in r.stdout
    r = run_script(
        CME, ["feed-match", "--names", " ; ", "--file", os.path.join(FEEDS, "emdocs.xml")]
    )
    assert r.returncode != 0 and "--names" in r.stdout


# ---------------------------------------------------------------- the shipped list


def test_the_shipped_list_has_each_show_with_its_area_spotify_link_and_feed():
    with open(SHOWS, encoding="utf-8") as fh:
        data = json.load(fh)
    shows = data["shows"]
    assert len(shows) == 95 and len({s["name"] for s in shows}) == 95
    assert data["general_area"] in data["areas"]
    for s in shows:
        assert set(s) <= {"name", "area", "spotify", "feed", "feed_checked"}
        assert re.fullmatch(r"https://open\.spotify\.com/show/[A-Za-z0-9]{22}", s["spotify"])
        assert s["feed"] is None or re.match(cme.FEED_URL_RE, s["feed"])
    assert sum(s["feed"] is None for s in shows) == 6
    assert [s["name"] for s in shows if s.get("feed_checked") is False] == [
        "ER-Rx: An ER + ICU Podcast"
    ]
    assert os.path.getsize(SHOWS) < 64 * 1024


# ---------------------------------------------------------------- the learner's shows, and a round's feeds


def test_a_trusted_show_can_carry_its_feed_and_nothing_else_can():
    form = cme.podcast_sources(
        {"trusted": ["My Show", "Other"], "avoid": [], "feeds": {"my  show": " https://x.org/rss "}}
    )
    assert form == {
        "trusted": ["My Show", "Other"],
        "avoid": [],
        "feeds": {"My Show": "https://x.org/rss"},
    }
    assert cme.podcast_sources({"trusted": ["A"], "avoid": [], "feeds": {}}) == {
        "trusted": ["A"],
        "avoid": [],
    }
    with pytest.raises(cme.CmeError, match="not on the trusted list"):
        cme.podcast_sources({"trusted": [], "avoid": ["B"], "feeds": {"B": "https://x.org"}})
    for bad in ("feed.xml", "file:///etc/passwd", "https://x.org/$(id)", "https://x.org/a'b"):
        with pytest.raises(cme.CmeError, match="http"):
            cme.podcast_sources({"trusted": ["A"], "feeds": {"A": bad}})


def state(trusted=(), avoid=(), feeds=None, listening=True):
    with open(os.path.join(SKILL, "templates", "blueprint.json"), encoding="utf-8") as fh:
        bp = json.load(fh)
    src = {"trusted": list(trusted), "avoid": list(avoid)}
    if feeds:
        src["feeds"] = feeds
    return {
        "blueprint": bp,
        "config": {"listening": listening},
        "profile": {"podcast_sources": src},
    }


PLAN = {
    "items": [
        {"slot": "mcq", "topic": "ID-05", "domain": "ID"},
        {"slot": "mcq", "topic": "HEME-05", "domain": "HEME"},
        {"slot": "case", "topic": "PULM-04", "domain": "PULM"},
    ]
}


def test_the_learners_shows_come_first_then_the_shipped_shows_of_the_topics_areas():
    st = state(
        trusted=["My Own Show", "Core IM", "Unknown Show"],
        avoid=["Breakpoints"],
        feeds={"My Own Show": "https://example.org/mine.rss"},
    )
    feeds = cme.podcast_feeds(st, PLAN)
    q = feeds["questions"]
    assert [f["show"] for f in q[:2]] == ["My Own Show", "Core IM"]  # Core IM: the shipped feed
    assert all(f["mine"] for f in q[:2]) and not any(f["mine"] for f in q[2:])
    names = [f["show"] for f in q]
    assert "ID:IOTS - Infectious Disease Insight Of Two Specialists" in names
    assert "Breakpoints" not in names  # avoided
    assert (
        "The Fellow on Call: The Heme/Onc Podcast" in names
    )  # HEME, topped up from the general area
    assert len(names) == len(set(names)) <= cme.LISTEN_FEEDS_MAX
    assert feeds["no_feed"] == ["Unknown Show"]
    case_areas = {f.get("area") for f in feeds["case"] if not f["mine"]}
    assert case_areas <= {"Pulmonology", "ICU"}  # Pulmonary & Critical Care
    assert all(f["feed"] and "rss.buzzsprout.com/1028296" not in f["feed"] for f in feeds["case"])


def shows_of(st, *items):
    return [f["show"] for f in cme.podcast_feeds(st, {"items": list(items)})["case"]]


def test_a_topic_reaches_the_shows_its_label_names_whatever_its_domain():
    """The owner's misses (#193): febrile neutropenia sits in the haematology domain, mucormycosis
    in its invasive fungal sub-topic; both must reach the ID shows and the general area's lead."""
    fungal = {"label": "Persistent fever, neutropenic enterocolitis, invasive fungal infection"}
    for item in (
        {"slot": "case", "topic": "HEME-08", "domain": "HEME"},
        {"slot": "case", "topic": "HEME-08", "domain": "HEME", "subtopic": fungal},
        {"slot": "case", "topic": "ID-11", "domain": "ID"},
    ):
        names = shows_of(state(), item)
        assert "ID:IOTS - Infectious Disease Insight Of Two Specialists" in names, item
        assert "Core IM | Internal Medicine Podcast" in names, item
        assert len(names) == cme.LISTEN_FEEDS_PER_TOPIC
    names = shows_of(state(), {"slot": "case", "topic": "HEME-08", "domain": "HEME"})
    assert "The Fellow on Call: The Heme/Onc Podcast" in names  # the domain's own show too
    # two areas take turns: the small one is not crowded out by the large one
    assert "PulmPEEPs" in shows_of(state(), {"slot": "case", "topic": "PULM-04", "domain": "PULM"})


def test_the_topics_of_a_kit_take_turns_up_to_the_cap():
    items = [
        {"slot": "mcq", "topic": t, "domain": t.split("-")[0]}
        for t in ("ID-11", "CARD-01", "NEURO-01", "RENAL-01", "PULM-01", "GI-01")
    ]
    q = cme.podcast_feeds(state(), {"items": items})["questions"]
    assert len(q) == cme.LISTEN_FEEDS_MAX
    areas = {f["area"] for f in q}
    assert {"ID", "Cardiology", "Neurology", "Internal medicine", "GI/Hepatology"} <= areas


def test_no_feeds_with_listening_off():
    assert cme.podcast_feeds(state(listening=False), PLAN) is None


def test_start_and_prepare_write_the_feeds_beside_the_plan(tmp_path):
    os.makedirs(tmp_path / "a")
    r = Round(tmp_path / "a")
    r.init(
        today=DAY,
        profile={
            "podcast_sources": {
                "trusted": ["Mine"],
                "avoid": [],
                "feeds": {"Mine": "https://example.org/mine.rss"},
            }
        },
    )
    r.start()
    feeds = r.read_json("feeds.json")
    assert feeds["questions"][0] == {
        "show": "Mine",
        "feed": "https://example.org/mine.rss",
        "mine": True,
    }
    assert len(feeds["questions"]) > 1 and feeds["no_feed"] == []
    os.makedirs(tmp_path / "b")
    os.makedirs(tmp_path / "c")
    nxt = Next(tmp_path / "b").setup()
    assert nxt.read_json("next", "feeds.json")["questions"]
    off = Next(tmp_path / "c").setup(config={"listening": False})
    assert not os.path.exists(off.p("next", "feeds.json"))
