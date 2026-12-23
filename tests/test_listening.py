"""Issues #50, #238: podcast episodes at the end of a round, up to three, of 5 to 120 minutes.
The kits hold each topic's keywords under "## Listening" (rule 8 of references/standards.md),
linted at `finish-prepare`; after grading `listen-match` finds the episodes in the episode
index (tests/test_listen_match.py); the examiner's picks go from round.json into the session
document as its `listening` list; the learner's shows to prefer and to avoid live in
`profile.podcast_sources` and `config.listening` turns it all off. Both settings change what a
kit holds, so changing them sets the round prepared ahead aside."""

import json
import os

import pytest

from conftest import REFLECTION, ROUND, SKILL
from examples import cme
from test_finish_prepare import DAY, Next
from test_prepared_kept import (  # noqa: F401 (fixtures)
    names,
    settings,
    stored_prepared,
    template,
    w,
)
from test_standards import edit, read, refused
from test_work_folder import Round

LINK = "https://pod.link/1544626580/episode/NDFlN2E3OGYtNmQ2NC00MTQwLTg2MzMtNDJiYmVmNDA1ZTMy"
APPLE = "https://podcasts.apple.com/us/podcast/x/id1544626580?i=1000662"
OLD_LINK = "https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"  # a session of before #238
PICKS = [
    {
        "topic": "GEN-11",
        "link": LINK,
        "apple": APPLE,
        "show": "Example Show",
        "title": "Episode one",
        "minutes": 42,
        "why": "covers the step you missed",
        "rung": "specific",
        "segment": True,
    },
    {
        "topic": "PULM-04",
        "link": "https://example.org/episodes/two",
        "show": "Other Show",
        "title": "Episode two",
        "minutes": "31",
        "why": "the threshold you were unsure of",
        "rung": "topic",
    },
]


@pytest.fixture
def nxt(tmp_path):
    return Next(tmp_path).setup()


@pytest.fixture
def rnd(tmp_path):
    return Round(tmp_path).setup()


# ---------------------------------------------------------------- the kit section: definite problems block


@pytest.mark.parametrize("kit", ["kit_questions.md", "kit_case.md"])
def test_a_kit_without_its_listening_section_blocks_the_stash(nxt, kit):
    edit(nxt, kit, "## Listening\n", "")
    error = refused(nxt)
    assert "%s: section 'Listening' missing (a heading for each: '## Listening')" % kit in error
    assert "rule 8 for kits" in error


def test_a_topic_without_its_line_in_the_listening_section_blocks_the_stash(nxt):
    edit(nxt, "kit_questions.md", "Q2 | points:", "Second | points:")
    assert "kit_questions.md: Listening has no line for Q2" in refused(nxt)
    edit(nxt, "kit_questions.md", "Second | points:", "Q2 | points:")
    edit(nxt, "kit_case.md", "case | points:", "The case, points:")
    assert "kit_case.md: Listening has no line for case" in refused(nxt)


def test_with_listening_off_the_plan_says_so_and_the_kits_need_no_section(tmp_path):
    nxt = Next(tmp_path).setup(config={"listening": False})
    plan = nxt.read_json("next", "plan.json")
    assert plan["listening"] is False
    assert "Listening" not in read(nxt.p("next", "kit_case.md"))  # the example author left it out
    _, out = nxt.check().finish()
    assert out["stashed"] is True and out["recheck"] == []


# ---------------------------------------------------------------- the keywords (issues #210, #238)

NAMES = "| names: SEALED disease; SEALED synonym"
BROAD = " | broad: SEALED field; SEALED syndrome"


def test_the_example_round_has_its_names_and_no_warning_about_them(nxt):
    assert NAMES in read(nxt.p("next", "kit_questions.md"))
    _, out = nxt.check().finish()
    assert out["stashed"] is True and "warnings" not in out


@pytest.mark.parametrize(
    "names,says",
    [
        ("| names:", "empty"),
        ("| names: ; ", "empty"),
        ("| names: https://open.spotify.com/show/abc", "not plain text"),
        ("| names: mucormycosis; www.example.org", "not plain text"),
        ("| names: [Mucorales](https://example.org)", "not plain text"),
        ("| names: **mucormycosis**; Mucorales", "not plain text"),
    ],
)
def test_a_names_field_that_is_empty_or_not_plain_text_blocks_the_stash(nxt, names, says):
    edit(nxt, "kit_case.md", NAMES, names)
    error = refused(nxt)
    assert "kit_case.md: Listening, case: the names field is %s" % says in error
    assert "SEALED" not in error


@pytest.mark.parametrize(
    "names,flaw",
    [
        ("mucormycosis; Mucorales; zygomycosis", None),
        ("neutropenic fever; febrile neutropenia; neutropenia", None),
        ("Staphylococcus aureus; S. aureus; MRSA", None),
        ("trimethoprim-sulfamethoxazole; co-trimoxazole; TMP-SMX", None),
        ("", "empty"),
        (" ; ;", "empty"),
        ("mucormycosis (Mucorales); zygomycosis", None),
        ("COVID-19; SARS-CoV-2", None),
        ("Crohn's disease; inflammatory bowel disease", None),
        ("[Mucorales](x)", "not plain text"),
        ("mucormycosis <Mucorales>", "not plain text"),
        ("see example.com", "not plain text"),
        ("`mucormycosis`", "not plain text"),
    ],
)
def test_what_counts_as_plain_names(names, flaw):
    assert cme.listening_names_flaw(names) == flaw


def test_reading_the_listening_section():
    kit = (
        "## Q1\nnotes\n\n## Listening\nSources | trusted: A | avoid: B\n"
        "**Q1** | points: one; two | Names: mucormycosis; zygomycosis | broad: Mucorales; mould\n"
        "1. %s | Show | Title | 45 min | covers: x | matches: one\n"
        "- none: one only\n"
        "q2 | points: three\n"
        "## Reading\n- https://example.org | not a topic line\n" % OLD_LINK
    )
    topics = cme.listening_topics(kit)  # a kit of before #238 has candidate lines: passed over
    assert topics == {
        "Q1": {"names": "mucormycosis; zygomycosis", "broad": "Mucorales; mould"},
        "Q2": {"names": None, "broad": None},
    }
    assert cme.listening_topics("## Q1\nnotes\n") is None


@pytest.mark.parametrize("field,gone", [("names", NAMES), ("broad", BROAD)])
def test_a_kit_without_a_keyword_field_still_goes_through_with_a_warning(nxt, field, gone):
    # a kit written before the field existed: the examiner gives listen-match the keywords
    text = read(nxt.p("next", "kit_questions.md")).replace(gone, "")
    nxt.write(os.path.join("next", "kit_questions.md"), text)
    r, out = nxt.check().finish()
    assert out["stashed"] is True and out["revise"] is False and out["recheck"] == []
    assert len(out["warnings"]) == 1 and out["warnings"][0].startswith(
        "kit_questions.md: Listening, Q1, Q2, Q3: no '%s:' field, " % field
    )
    assert out["warnings"][0].endswith(
        "(references/standards_listening.md, rule 8; a warning only)"
    )
    assert "SEALED" not in r.stdout


def test_the_authors_check_warns_of_a_topic_line_without_names(nxt):
    text = read(nxt.p("next", "kit_case.md")).replace(NAMES, "")
    nxt.write(os.path.join("next", "kit_case.md"), text)
    r = nxt.run("keys", nxt.p("next"), "--plan", nxt.p("next", "plan.json"))
    out = json.loads(r.stdout)
    assert out["ok"] is True and out["problems"] == []
    assert (
        len(out["warnings"]) == 1
        and "kit_case.md: Listening, case: no 'names:' field" in (out["warnings"][0])
    )


def test_a_broad_field_that_is_not_plain_text_blocks_the_stash(nxt):
    edit(nxt, "kit_case.md", BROAD, " | broad: [field](https://example.org)")
    error = refused(nxt)
    assert "kit_case.md: Listening, case: the broad field is not plain text" in error
    assert "SEALED" not in error


def test_the_rulebooks_example_has_its_keywords_in_form():
    text = read(os.path.join(SKILL, "references", "standards_listening.md"))
    start = text.index("```\n## Listening") + 4
    example = text[start : text.index("```", start)]
    topics = cme.listening_topics(example)
    for kid in ("Q1", "Q2"):
        for field in ("names", "broad"):
            assert topics[kid][field] and cme.listening_names_flaw(topics[kid][field]) is None
    # the motivating misses of #193: episodes titled by the broader term ("Moulds: Mucorales",
    # "Neutropenia: 5 Pearls"), which is what `broad:` is for
    rule = text[: text.index("```\n## Listening")]
    assert "`broad:`" in rule and "Mucorales" in rule and "neutropenia" in rule
    # no checker searches for an episode any more (#238)
    route = read(os.path.join(SKILL, "references", "evidence_check.md"))
    six = route[route.index("## 6. Listening") : route.index("## 7. Figures")]
    assert "searches for no" in " ".join(six.split()) and "spotify" not in route.lower()


# ---------------------------------------------------------------- the picks: from round.json into the session document


def test_save_writes_the_picks_into_the_session_document_and_not_into_the_ledger(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    saved = rnd.save()
    assert saved["listening"] == 2
    # the example feedback holds no link: `save` says so for each link of each pick
    assert [w for w in saved["warnings"] if "without a `note`" not in w] == [
        "listening: the link of the pick for GEN-11 is not in the feedback as sent; give the "
        "learner the link as listen-match printed it",
        "listening: the apple of the pick for GEN-11 is not in the feedback as sent; give the "
        "learner the link as listen-match printed it",
        "listening: the link of the pick for PULM-04 is not in the feedback as sent; give the "
        "learner the link as listen-match printed it",
    ]
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert doc["listening"] == [
        dict(PICKS[0]),
        dict(PICKS[1], minutes=31),
    ]
    assert "pod.link" not in json.dumps(rnd.read_json("publish", "data", "state.json"))
    assert "listening" not in rnd.read_json("record.json")
    # the close keeps the list; saving again gives the same document
    again = rnd.save()
    assert again["listening"] == 2
    rnd.answer("reflection")
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03")
    assert (
        rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"] == doc["listening"]
    )


def test_a_pick_names_its_item_and_save_completes_it_from_what_listen_match_wrote(rnd):
    rnd.play_to_feedback(
        rnd=dict(
            ROUND,
            listening=[{"key": "q1", "why": "the step you missed"}, {"key": "Q9", "why": "w"}],
        )
    )
    matched = dict(PICKS[0], key="Q1", date="2024-07-15", label="A label")
    matched.pop("why")
    rnd.write("listening_picks.json", {"picks": [matched]})
    saved = rnd.save()
    kept = rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"]
    assert kept == [dict(PICKS[0], why="the step you missed")]
    assert saved["listening"] == 1
    assert any(w.startswith("listening pick 2: left out") for w in saved["warnings"])


def test_a_pick_that_is_not_complete_is_left_out_with_a_warning(rnd):
    picks = [
        PICKS[0],
        dict(PICKS[1], link="episodes/two"),
        {
            "topic": "CARD-99",
            "link": OLD_LINK,
            "show": "S",
            "title": "T",
            "minutes": 20,
            "why": "w",
        },
        dict(PICKS[0], title="again"),
        {"topic": "HEME-01", "link": OLD_LINK, "show": "S", "title": "", "minutes": 0, "why": "w"},
        dict(PICKS[1], apple="https://example.org/not-apple"),
    ]
    rnd.play_to_feedback(rnd=dict(ROUND, listening=picks))
    saved = rnd.save()
    assert [
        p["topic"] for p in rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"]
    ] == ["GEN-11"]
    left = [w for w in saved["warnings"] if w.startswith("listening pick")]
    assert saved["listening"] == 1 and len(left) == 5
    assert left[0].startswith("listening pick 2: left out of the session document; correct link")
    assert "topic (one of this round's:" in left[1]
    assert "link (the same episode twice)" in left[2]
    assert left[3].endswith("correct title, minutes")
    assert "apple (the episode's Apple Podcasts page)" in left[4]


def test_an_item_gets_up_to_twelve_picks_and_a_length_may_be_unknown(rnd):
    # issue #751: an episode for each point of an item that mattered, of any length
    picks = [
        dict(PICKS[0], link="https://example.org/e/%d" % n, minutes=None if n == 2 else 60 * n)
        for n in range(1, 14)
    ]
    rnd.play_to_feedback(rnd=dict(ROUND, listening=picks))
    saved = rnd.save()
    kept = rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"]
    assert [p["minutes"] for p in kept][:4] == [60, None, 180, 240]
    assert len(kept) == 12 == cme.LISTEN_FOCI * cme.LISTEN_EACH
    assert (
        "listening pick 13: left out of the session document; correct the list (at most 12 "
        "episodes an item)" in saved["warnings"]
    )


def test_a_session_of_an_earlier_version_keeps_its_spotify_link(rnd):
    old = {
        "topic": "GEN-11",
        "link": OLD_LINK,
        "show": "S",
        "title": "T",
        "minutes": 42,
        "why": "w",
    }
    rnd.play_to_feedback(rnd=dict(ROUND, listening=[old]))
    rnd.save()
    assert rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"] == [old]


def test_a_round_without_listening_has_no_list_and_an_empty_list_is_kept(rnd):
    rnd.play_to_feedback()
    assert "listening" not in rnd.save()
    assert "listening" not in rnd.read_json("publish", "data", "sessions", "S0001.json")
    rnd.write("round.json", dict(ROUND, listening=[]))  # nothing suitable for any topic
    assert rnd.save()["listening"] == 0
    assert rnd.read_json("publish", "data", "sessions", "S0001.json")["listening"] == []


# ---------------------------------------------------------------- the sources: asked once


def test_start_says_whether_listening_is_on_and_that_the_sources_are_still_to_be_asked(rnd):
    out = rnd.start()
    assert out["listening"] == {"on": True, "trusted": [], "avoid": [], "ask_sources": True}


def test_the_answer_given_with_the_reflection_is_kept_and_not_asked_again(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    closed = rnd.close(
        "2026-11-03",
        dict(
            REFLECTION,
            podcast_sources={
                "trusted": [" The  Curbsiders ", "the curbsiders"],
                "avoid": "Example Show",
            },
        ),
    )
    assert closed["podcast_sources"] == {"trusted": ["The Curbsiders"], "avoid": ["Example Show"]}
    st = rnd.read_json("publish", "data", "state.json")
    assert st["profile"]["podcast_sources"] == closed["podcast_sources"]
    rnd.publish()
    rnd.forget_job()
    out = rnd.start("2026-11-06")
    assert out["listening"] == {
        "on": True,
        "trusted": ["The Curbsiders"],
        "avoid": ["Example Show"],
        "ask_sources": False,
    }


def test_no_answer_counts_as_none_named_once_listening_was_shown(rnd):
    rnd.play_to_feedback(rnd=dict(ROUND, listening=PICKS))
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03", {"skipped": True})
    assert rnd.read_json("publish", "data", "state.json")["profile"]["podcast_sources"] == {
        "trusted": [],
        "avoid": [],
    }


def test_a_round_without_a_listening_section_leaves_the_question_for_later(rnd):
    rnd.play_to_feedback()
    rnd.save()
    rnd.write("B.md", "### Discussion (verbatim)\n\nNone.\n")
    rnd.close("2026-11-03")
    assert rnd.read_json("publish", "data", "state.json")["profile"]["podcast_sources"] is None


def test_sources_given_at_setup_are_kept_in_their_one_form(tmp_path):
    r = Round(tmp_path)
    r.init(today=DAY, profile={"podcast_sources": {"trusted": ["A", "a ", ""], "avoid": None}})
    assert r.read_ledger()["profile"]["podcast_sources"] == {"trusted": ["A"], "avoid": []}
    assert r.start()["listening"]["ask_sources"] is False


# ---------------------------------------------------------------- the settings, and the prepared round


@pytest.mark.parametrize(
    "flag,change,named",
    [
        ("--config", {"listening": False}, "listening"),
        (
            "--profile",
            {"podcast_sources": {"trusted": ["Example Show"]}},
            "profile.podcast_sources",
        ),
        ("--profile", {"podcast_sources": {"avoid": ["Example Show"]}}, "profile.podcast_sources"),
    ],
)
def test_listening_settings_change_the_kits_so_the_prepared_round_is_set_aside(
    w, flag, change, named
):
    out = settings(w, flag, json.dumps(change))
    assert out["prepared"]["kept"] is False and out["prepared"]["changed"] == [named]
    assert "data/prepared.json" in names(out)
    assert out["listening"]["on"] is (flag != "--config")


@pytest.mark.parametrize(
    "flag,change",
    [
        ("--config", {"listening": True}),  # it is on already
        (
            "--profile",
            {"podcast_sources": {"trusted": [], "avoid": []}},
        ),  # "none": what the round was written with
    ],
)
def test_saying_what_already_holds_keeps_the_prepared_round(w, flag, change):
    packed = stored_prepared(w)
    out = settings(w, flag, json.dumps(change))
    assert out["prepared"]["kept"] is True and "data/prepared.json" not in names(out)
    assert stored_prepared(w) == packed


def test_a_ledger_older_than_the_setting_has_listening_on(w):
    st = w.read_ledger()
    st["config"].pop("listening")
    st["profile"].pop("podcast_sources")
    w.write_ledger(st)
    out = settings(w, "--config", json.dumps({"listening": True}))
    assert (
        out["prepared"]["kept"] is True
        and out["listening"]["on"] is True
        and out["listening"]["ask_sources"] is True
    )


def test_sources_are_stored_in_one_form_and_a_mistyped_setting_is_refused(w):
    out = settings(
        w, "--profile", json.dumps({"podcast_sources": {"trusted": ["A", "B"], "avoid": ["C"]}})
    )
    assert out["listening"] == {
        "on": True,
        "trusted": ["A", "B"],
        "avoid": ["C"],
        "ask_sources": False,
    }
    out = settings(
        w, "--profile", json.dumps({"podcast_sources": {"avoid": []}})
    )  # one list changed, the other kept
    assert out["listening"]["trusted"] == ["A", "B"] and out["listening"]["avoid"] == []
    for flag, bad in (
        ("--profile", {"podcast_sources": ["A"]}),
        ("--profile", {"podcast_sources": {"liked": ["A"]}}),
        ("--profile", {"podcast_sources": {"trusted": [1]}}),
        ("--config", {"listening": "no"}),
    ):
        r = w.run("--today", DAY, "settings", "--work", w.path, flag, json.dumps(bad), ok=False)
        assert r.returncode != 0 and json.loads(r.stdout)["ok"] is False


def test_the_references_give_what_the_constants_do():
    # issues #209, #238, #751: the constants, rule 8's Listening section and the examiner's
    # reference agree: an episode for each point that mattered, up to four an item, of any
    # length, chosen from a shortlist of five
    def flat(name):
        return " ".join(read(os.path.join(SKILL, "references", name)).split())

    assert (cme.LISTEN_FOCI, cme.LISTEN_SHORTLIST) == (4, 5)
    assert not hasattr(cme, "LISTEN_MINUTES") and not hasattr(cme, "LISTEN_PICKS")
    listening = flat("listening.md")
    assert "up to four an item" in listening and "up to five `episodes` a focus" in listening
    assert "of any length" in listening and "minutes" not in listening.replace("52 min", "")
    assert "An episode may be of any length" in flat("standards_listening.md")
    assert "up to three for each point" in listening and cme.LISTEN_EACH == 3
    assert "5 to 120" not in listening and "--pick case.1=2+1+4" in listening
    assert "listen-match" in listening and "spotify" not in listening.lower()
    # the index's address is written into the reference, so that the download and the first
    # call are one step
    assert "'%s'" % cme.LISTEN_URL in listening
    # testing mode asks a verdict on every episode given, and a verdict may come at any time
    requests = flat("requests.md")
    assert "`testing_listening`" in requests and "good, weak or wrong" in requests
    assert (
        "**A verdict on an episode**" in requests and '"listening": {"case.1": "good"' in requests
    )
