# SPDX-License-Identifier: MIT
"""Issue #238: the Listening section's episodes come from the episode index. `listen-match`
names the items of a graded round that get an episode (a confident error first), and finds each
one's episode by a ladder of keywords: the gap's with the topic's, then the topic's, then the
broad field's. The links are built from the index, never searched for."""

import gzip
import json
import os
import re
import time

import pytest

from conftest import ROUND, SKILL
from examples import cme
from test_work_folder import DAY, Round

SHOWS = os.path.join(SKILL, "templates", "podcast_shows.json")
FEBRILE = 1544626580
STAR_SAB = "41e7a78f-6d64-4140-8633-42bbef405e32"

# The topics of S0045 (2026-12-07), the round whose Listening section found nothing: real
# episodes of listed shows by their titles; the descriptions are written here.
INDEX_SHOWS = [
    ("Febrile", "ID", FEBRILE),
    ("Communicable", "ID", 1757024862),
    ("JAMA Clinical Reviews", "Internal medicine", 1227826263),
    ("FOAMcast -  An Emergency Medicine Podcast", "EM", 884573064),
    ("Core IM | Internal Medicine Podcast", "Internal medicine", 1297791208),
    ("Neuro Podcases", "Neurology", 1537931197),
    ("Emergency Medicine Cases", "EM", 411665520),
    ("Run the List", "Internal medicine", None),
]
E = [  # show, date, minutes, title, guid, link, apple, description
    [
        0,
        "2024-07-15",
        43,
        "106: StAR: Staph aureus bacteremia",
        STAR_SAB,
        "https://febrilepodcast.com/106",
        "https://podcasts.apple.com/us/podcast/x/id1544626580?i=1000662&uo=4",
        "The CID State-of-the-Art Review on Staphylococcus aureus bacteremia: controversies in practice.",
    ],
    [
        0,
        "2024-06-17",
        41,
        "104: StAR: Neurosyphilis",
        "g-104",
        "https://febrilepodcast.com/104",
        None,
        "The CID State-of-the-Art Review on neurosyphilis, ocular and otic syphilis.",
    ],
    [
        1,
        "2025-05-05",
        71,
        "Communicable E26: SNAP out of it: Rethinking anti-staphylococcal penicillins "
        "for S. aureus bacteremia - the SNAP trial PSSA/MSSA results",
        "2a3c3bb4",
        "https://share.transistor.fm/s/2a3c3bb4",
        "https://podcasts.apple.com/us/podcast/y/id1757024862?i=1000706",
        "Cefazolin against flucloxacillin "
        "for MSSA bacteraemia, and what the inoculum effect means for the choice.",
    ],
    [
        2,
        "2025-08-13",
        12,
        "Treatment of Complicated Staphylococcus aureus Bacteremia",
        "j-1",
        "",
        None,
        "A review.",
    ],
    [
        2,
        "2025-10-16",
        15,
        "What Clinicians Should Know About Syphilis",
        "j-2",
        "",
        None,
        "Stages and testing.",
    ],
    [
        2,
        "2026-12-02",
        17,
        "Management of Pulmonary Tuberculosis",
        "j-3",
        "",
        None,
        "Regimens and monitoring.",
    ],
    [
        3,
        "2023-09-06",
        17,
        "Naltrexone for Alcohol Use Disorder",
        "f-1",
        "https://foamcast.org/n",
        None,
        "Starting naltrexone from the emergency department.",
    ],
    [
        4,
        "2026-09-16",
        38,
        "#217 Treatment for Alcohol Use Disorder: 5 Pearls Segment",
        "c-217",
        "",
        None,
        "Pearls on naltrexone, acamprosate and what to offer a patient with cirrhosis.",
    ],
    [
        5,
        "2021-12-22",
        35,
        "Cauda equina syndrome",
        "tag:soundcloud,2010:tracks/1",
        "",
        None,
        "A case.",
    ],
    [
        6,
        "2022-08-16",
        43,
        "EM Quick Hits 41 – IO Limitations, Missed Ectopic Pregnancy, Bronchiolitis, "
        "Cauda Equina Syndrome, Trauma Analgesia",
        "https://emergencymedicinecases.com/?p=27005",
        "",
        None,
        "Five segments.",
    ],
    [
        6,
        "2019-03-05",
        150,
        "Ep 121 Low Back Pain Emergencies",
        "e-121",
        "",
        None,
        "Cauda equina and more.",
    ],
    [
        7,
        "2026-07-20",
        21,
        "Suspected TB: Isolation and Diagnostic Testing",
        "r-1",
        "https://runthelist.example/tb",
        None,
        "Airborne isolation.",
    ],
    [
        0,
        "2026-12-07",
        50,
        "139: M. abscessus Obsession",
        "g-139",
        "",
        None,
        "Nontuberculous mycobacteria.",
    ],
    [
        2,
        "2026-01-10",
        20,
        "Heart Failure With Preserved Ejection Fraction",
        "j-9",
        "",
        None,
        "No infection here.",
    ],
]
S0045 = {
    "S. aureus bacteraemia": {
        "specific": ["inoculum effect", "cefazolin", "treatment duration"],
        "topic": ["Staphylococcus aureus bacteraemia", "Staph aureus", "S. aureus", "SAB"],
        "broad": ["bacteraemia", "bloodstream infection"],
    },
    "alcohol relapse prevention in cirrhosis": {
        "specific": ["baclofen", "acamprosate", "naltrexone"],
        "topic": ["alcohol use disorder", "alcohol-related liver disease"],
        "broad": ["cirrhosis", "addiction"],
    },
    "ocular syphilis": {
        "specific": ["lumbar puncture", "penicillin desensitisation"],
        "topic": ["ocular syphilis", "neurosyphilis", "syphilis"],
        "broad": ["uveitis", "sexually transmitted infection"],
    },
    "tuberculosis": {
        "specific": ["rifampicin interaction", "drug-induced liver injury"],
        "topic": ["tuberculosis", "TB"],
        "broad": ["mycobacteria"],
    },
    "cauda equina syndrome": {
        "specific": ["urinary retention", "MRI timing"],
        "topic": ["cauda equina syndrome", "cauda equina"],
        "broad": ["back pain", "spinal cord compression"],
    },
}


def index(rows=E, shows=INDEX_SHOWS, built="2026-12-07"):
    header = {
        "v": 1,
        "kind": "episode_index",
        "built": built,
        "shows": [{"name": n, "area": a, "apple": i} for n, a, i in shows],
    }
    return header, [list(r) for r in rows]


def write_index(path, header, rows):
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(json.dumps(header) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")


def best(ladder, **kw):
    header, rows = index()
    rung, episodes, tried = cme.match_episodes(header, rows, ladder, **kw)
    return rung, episodes[0] if episodes else None


# ---------------------------------------------------------------- the regression: S0045's five topics


def test_every_topic_of_s0045_gets_an_episode():
    # the owner's bar (issue #238): five of five at any rung
    got = {name: best(ladder) for name, ladder in S0045.items()}
    assert all(episode for _, episode in got.values()), got
    assert {name: (rung, e["show"]) for name, (rung, e) in got.items()} == {
        "S. aureus bacteraemia": ("specific", "Communicable"),
        "alcohol relapse prevention in cirrhosis": (
            "specific",
            "FOAMcast -  An Emergency Medicine Podcast",
        ),
        "ocular syphilis": ("topic", "JAMA Clinical Reviews"),
        "tuberculosis": ("topic", "JAMA Clinical Reviews"),
        "cauda equina syndrome": ("topic", "Neuro Podcases"),
    }


# ---------------------------------------------------------------- the ladder and the order within it


def test_the_gap_s_words_count_only_with_a_word_of_the_topic():
    # "treatment duration" alone fits any disease: without a topic word there is no specific rung
    ladder = {"specific": ["monitoring"], "topic": ["sarcoidosis"], "broad": ["tuberculosis"]}
    rung, episode = best(ladder)
    assert rung == "broad" and episode["title"] == "Management of Pulmonary Tuberculosis"


def test_a_title_on_the_topic_comes_before_the_gap_far_down_the_notes():
    header, rows = index()
    rows.append(
        [
            4,
            "2026-11-01",
            30,
            "Odds and ends",
            "c-9",
            "",
            None,
            "x " * 300 + "syphilis and lumbar puncture",
        ]
    )
    ladder = S0045["ocular syphilis"]
    rung, episodes, _ = cme.match_episodes(header, rows, ladder)
    assert [(e["rung"], e["title"]) for e in episodes[:2]] == [
        ("topic", "What Clinicians Should Know About Syphilis"),
        ("topic", "104: StAR: Neurosyphilis"),
    ]
    assert ("specific", "Odds and ends") in [(e["rung"], e["title"]) for e in episodes]
    rows[-1][7] = "Syphilis: when a lumbar puncture is needed."  # in the notes' opening: it wins
    assert cme.match_episodes(header, rows, ladder)[1][0]["title"] == "Odds and ends"


def test_a_title_about_the_topic_comes_before_a_list_of_segments_and_a_newer_one_first():
    rung, episode = best({"topic": ["cauda equina"]})
    assert episode["title"] == "Cauda equina syndrome" and episode["segment"] is False
    header, rows = index()
    _, episodes, _ = cme.match_episodes(header, rows, {"topic": ["cauda equina"]})
    assert [e["title"][:16] for e in episodes] == [
        "Cauda equina syn",
        "EM Quick Hits 41",
    ]  # 150 min: out
    _, episodes, _ = cme.match_episodes(header, rows, {"topic": ["tuberculosis", "TB"]})
    assert [e["date"] for e in episodes] == ["2026-12-02", "2026-07-20"]


def test_the_gap_found_equally_well_the_episode_titled_on_the_topic_comes_first():
    # found on the real index (2026-12-08): a newer literature round-up that names cefazolin and
    # S. aureus bacteraemia in its notes came before the episode on the SNAP trial
    header, rows = index()
    rows.append(
        [0, "2026-06-24", 25, "Round-up #109", "g-r", "https://febrilepodcast.com/r", None,
         "Papers this fortnight: cefazolin dosing; S. aureus bacteremia outcomes; and more."]
    )  # fmt: skip
    _, episodes, _ = cme.match_episodes(header, rows, S0045["S. aureus bacteraemia"])
    assert [e["show"] + ": " + e["title"][:13] for e in episodes[:2]] == [
        "Communicable: Communicable ",
        "Febrile: Round-up #109",
    ]


def test_a_description_only_match_is_a_segment():
    rung, episode = best({"topic": ["flucloxacillin"]})
    assert rung == "topic" and episode["segment"] is True and episode["show"] == "Communicable"


def test_trusted_shows_first_among_equals_avoided_shows_never_and_no_episode_twice():
    ladder = {"topic": ["syphilis", "neurosyphilis"]}
    assert best(ladder)[1]["show"] == "JAMA Clinical Reviews"  # the newer of two titles
    assert best(ladder, trusted=["Febrile"])[1]["show"] == "Febrile"
    assert best(ladder, avoid=["JAMA Clinical Reviews"])[1]["show"] == "Febrile"
    assert best(ladder, avoid=["Core IM"])[1]["show"] == "JAMA Clinical Reviews"
    taken = {("JAMA Clinical Reviews", "What Clinicians Should Know About Syphilis")}
    assert best(ladder, taken=taken)[1]["show"] == "Febrile"
    assert best({"topic": ["alcohol use disorder"]}, avoid=["Core IM", "FOAMcast"]) == (None, None)


def test_no_match_says_which_rungs_were_tried():
    header, rows = index()
    assert cme.match_episodes(
        header, rows, {"specific": ["zzz"], "topic": [], "broad": ["qqq"]}
    ) == (
        None,
        [],
        ["specific", "broad"],
    )


# ---------------------------------------------------------------- keywords


@pytest.mark.parametrize(
    "keyword,text,found",
    [
        ("bacteraemia", "s. aureus bacteremia in adults", True),
        ("bacteremia", "gram-negative bacteraemia", True),
        ("haemochromatosis", "hemochromatosis", True),
        ("oedema", "pulmonary edema", True),
        ("tumour lysis", "tumor lysis syndrome", True),
        ("randomised", "a randomized trial", True),
        ("sulfonylurea", "sulphonylureas", True),
        ("titre", "antibody titers", True),
        ("heart failure", "heart-failure clinic", True),
        ("staph aureus", "staph  aureus", True),
        ("tuberculosis", "tuberculous meningitis", False),
        ("TB", "tb and hiv", True),
        ("TB", "tbi after a fall", False),
        ("SAB", "sabbatical", False),
        ("stroke", "heatstroke", False),
        ("stroke", "strokes", True),
        ("crohn's disease", "crohn's disease", True),
        ("c. difficile (CDI)", "c. difficile (cdi) colitis", True),
    ],
)
def test_a_keyword_matches_at_the_start_of_a_word_in_either_spelling(keyword, text, found):
    assert bool(re.search(cme.keyword_pattern(keyword), text)) is found
    assert (cme.Rung([keyword]).where(text, "") == 0) is found


def test_a_keyword_s_anchor_is_in_every_spelling_of_it():
    assert cme.keyword_anchor("Staphylococcus aureus bacteraemia") == "staphylococcus"
    assert cme.keyword_anchor("oedema") == "ma"
    assert cme.split_words(" a b ;c;\n; d ") == ["a b", "c", "d"]


# ---------------------------------------------------------------- links: built from the index


def test_the_any_app_link_is_the_show_s_apple_id_and_the_episode_s_identifier():
    # verified by hand on 2026-12-07: this page showed "StAR: Staph aureus bacteremia"
    assert cme.any_app_link(FEBRILE, STAR_SAB) == (
        "https://pod.link/1544626580/episode/NDFlN2E3OGYtNmQ2NC00MTQwLTg2MzMtNDJiYmVmNDA1ZTMy"
    )
    # an identifier that is a web address: base64url, without padding (verified the same day)
    assert cme.any_app_link(1592223193, "https://www.pulmpeeps.com/?p=2358") == (
        "https://pod.link/1592223193/episode/aHR0cHM6Ly93d3cucHVsbXBlZXBzLmNvbS8_cD0yMzU4"
    )
    assert cme.any_app_link(
        1497759201, "heartfailurebeat.podbean.com/a5c95911-3fd9-32b1-a309-47c314e40459"
    ).endswith("MTRlNDA0NTk")


def test_a_pick_has_its_apple_page_when_the_index_has_it_and_another_link_always():
    _, episode = best({"topic": ["staph aureus bacteremia"]}, trusted=["Febrile"])
    assert episode["apple"] == "https://podcasts.apple.com/us/podcast/x/id1544626580?i=1000662"
    assert episode["link"].startswith("https://pod.link/1544626580/episode/")
    _, episode = best({"topic": ["suspected TB"]})  # a show Apple does not list: its own page
    assert episode["apple"] is None and episode["link"] == "https://runthelist.example/tb"
    header, rows = index()
    rows = [r for r in rows if r[0] == 7]
    rows[0][5] = ""  # nothing to link to: not given
    assert cme.match_episodes(header, rows, {"topic": ["TB"]})[1] == []


# ---------------------------------------------------------------- which items get an episode


def item(key, mastery, confidence="unsure", typ="focused", **more):
    return dict(
        {
            "key": key,
            "type": typ,
            "topic": "T-" + key,
            "mastery": mastery,
            "confidence": confidence,
        },
        **more,
    )


def test_a_confident_error_first_then_the_lowest_score_then_the_case():
    items = [
        item("Q1", 5, "sure", "mcq", correct=True),
        item("Q2", 3),
        item("Q3", 2, "sure"),
        item("Q4", 1),
        item("case", 1, typ="case"),
        item("Q5", 0, "sure", "mcq", correct=False),
        {"key": "Q6", "type": "focused"},  # not graded
    ]
    assert [k for k, _ in cme.listening_problems(items)] == ["Q5", "Q3", "case"]
    assert [k for k, _ in cme.listening_problems(items, limit=9)] == [
        "Q5",
        "Q3",
        "case",
        "Q4",
        "Q2",
        "Q1",
    ]


def test_before_the_scores_are_written_the_marks_rank_the_items():
    def marked(key, *marks, **more):
        rubric = [{"id": "%s.%d" % (key, n), "mark": m} for n, m in enumerate(marks, 1)]
        return dict(
            {"key": key, "type": "focused", "mastery": None, "confidence": None, "rubric": rubric},
            **more,
        )

    items = [
        marked("Q1", "hit", "hit"),
        marked("Q2", "hit", "missed", "partial"),
        marked("case", "missed", "missed", type="case"),
        {"key": "Q3", "type": "mcq", "mastery": None, "correct": False, "confidence": "sure"},
        {"key": "Q4", "type": "mcq", "mastery": None, "correct": None, "confidence": None},
        marked("Q5", "hit", None),  # not marked through
    ]
    assert [cme.provisional_mastery(it) for it in items] == [5.0, 2.5, 0.0, 0.0, None, None]
    assert [k for k, _ in cme.listening_problems(items, limit=9)] == ["Q3", "case", "Q2", "Q1"]
    assert cme.provisional_mastery(dict(items[0], mastery=3)) == 3


# ---------------------------------------------------------------- the command, in a round


KEYED = dict(
    ROUND,
    items=[
        dict(ROUND["items"][0], key="case", label="Bacteraemia"),
        dict(ROUND["items"][1], key="Q1", label="Syphilis"),
        dict(ROUND["items"][2], key="Q2", label="Cauda equina"),
    ],
)
WORDS = [
    "--specific", "case=inoculum effect; cefazolin", "--topic", "case=Staph aureus; S. aureus",
    "--broad", "case=bacteraemia", "--specific", "Q1=lumbar puncture", "--topic", "Q1=syphilis",
    "--specific", "Q2=MRI timing", "--topic", "Q2=cauda equina",
]  # fmt: skip


@pytest.fixture
def graded(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.play_to_feedback(rnd=KEYED)
    return rnd


def test_without_the_gap_s_words_it_names_the_items_and_where_the_index_is(graded):
    out = graded.run_json("listen-match", "--work", graded.path)
    assert [i["key"] for i in out["items"]] == [
        "case",
        "Q2",
        "Q1",
    ]  # by the rule, from ROUND's marks
    assert out["index"] == cme.LISTEN_URL and out["index"].endswith(
        "/episode-index/episodes.jsonl.gz"
    )
    assert out["items"][0] == {
        "key": "case",
        "topic": "GEN-11",
        "label": "Bacteraemia",
        "words": {"specific": [], "topic": [], "broad": []},
    }
    assert not os.path.exists(graded.p(cme.LISTEN_PICKS_FILE))


def test_it_matches_each_item_writes_the_picks_and_save_completes_the_round_s_entries(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    out = graded.run_json("listen-match", "--work", graded.path, *WORDS)
    assert out["index"] == {"source": "index", "built": "2026-12-07", "episodes": len(E)}
    assert out["none"] == [] and "note" not in out
    assert [(p["key"], p["rung"], p["show"]) for p in out["picks"]] == [
        ("case", "specific", "Communicable"),
        ("Q2", "topic", "Neuro Podcases"),
        ("Q1", "topic", "JAMA Clinical Reviews"),
    ]
    assert graded.read_json(cme.LISTEN_PICKS_FILE) == {"picks": out["picks"]}
    case = out["picks"][0]
    graded.write("feedback.md", "Final feedback\n%s\n%s\n" % (case["apple"], case["link"]))
    graded.write(
        "round.json", dict(ROUND, listening=[{"key": "case", "why": "the choice you hesitated on"}])
    )
    saved = graded.save()
    assert saved["listening"] == 1 and not [w for w in saved["warnings"] if "listening" in w], saved
    assert graded.read_json("publish", "data", "sessions", "S0001.json")["listening"] == [
        {
            "topic": "GEN-11",
            "link": case["link"],
            "show": "Communicable",
            "title": case["title"],
            "minutes": 71,
            "why": "the choice you hesitated on",
            "apple": "https://podcasts.apple.com/us/podcast/y/id1757024862?i=1000706",
            "rung": "specific",
            "segment": True,
        }
    ]


def test_an_item_without_an_episode_is_listed_with_the_rungs_tried(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    out = graded.run_json(
        "listen-match", "--work", graded.path, "--specific", "Q1=zzz", "--topic", "Q1=qqq",
        "--topic", "case=syphilis", "--topic", "Q2=syphilis",
    )  # fmt: skip
    assert {"key": "Q1", "tried": ["specific", "topic"]} in out["none"]
    assert len({p["title"] for p in out["picks"]}) == len(out["picks"]) == 2  # no episode twice


def test_without_the_index_it_reads_the_snapshot_shipped_with_the_skill_and_says_so(graded):
    out = graded.run_json(
        "listen-match", "--work", graded.path, "--specific", "case=x", "--topic", "case=sepsis"
    )
    assert out["index"]["source"] == "snapshot" and re.fullmatch(
        r"\d{4}-\d\d-\d\d", out["index"]["built"]
    )
    assert "shipped with the skill" in out["note"] and out["index"]["episodes"] > 1000
    assert out["picks"] and out["picks"][0]["link"].startswith("https://")
    with open(graded.p(cme.LISTEN_INDEX_FILE), "wb") as f:
        f.write(b"cut off")  # a download that did not arrive whole: the snapshot again
    again = graded.run_json(
        "listen-match", "--work", graded.path, "--specific", "case=x", "--topic", "case=sepsis"
    )
    assert again["index"]["source"] == "snapshot"


def test_a_downloaded_index_damaged_inside_its_stream_falls_back_to_the_snapshot(graded):
    """Issue #384: bytes changed early in episodes.jsonl.gz's compressed stream raise zlib's
    own error, not an OSError: like a download cut off, the shipped snapshot answers."""
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    with open(graded.p(cme.LISTEN_INDEX_FILE), "rb") as f:
        packed = f.read()
    flipped = bytes(b ^ 0xFF for b in packed[20:60])
    with open(graded.p(cme.LISTEN_INDEX_FILE), "wb") as f:
        f.write(packed[:20] + flipped + packed[60:])
    out = graded.run_json(
        "listen-match", "--work", graded.path, "--specific", "case=x", "--topic", "case=sepsis"
    )
    assert out["index"]["source"] == "snapshot"


def test_it_refuses_an_ungraded_round_and_words_for_an_item_that_gets_no_episode(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start()
    r = rnd.run("listen-match", "--work", rnd.path, ok=False)
    assert "grade the round first" in json.loads(r.stdout)["error"]
    rnd.play_to_feedback(rnd=KEYED, start=False)
    r = rnd.run("listen-match", "--work", rnd.path, "--specific", "Q7=x", ok=False)
    assert "no episode is picked for Q7" in json.loads(r.stdout)["error"]
    r = rnd.run("listen-match", "--work", rnd.path, "--specific", "Q1", ok=False)
    assert "KEY=words" in json.loads(r.stdout)["error"]


# ---------------------------------------------------------------- the snapshot, the shows, the speed


def test_the_shipped_snapshot_is_an_index_of_titles_within_the_plugin_s_file_limit():
    assert os.path.getsize(cme.SNAPSHOT_PATH) < 256 * 1024
    header, rows = cme.read_index(cme.SNAPSHOT_PATH)
    assert header["snapshot"] is True and header["per_show"] >= 12 and len(rows) > 1000
    with open(cme.SNAPSHOT_PATH, "rb") as f:
        f.read().decode("utf-8")  # plain text: the plugin ships no binary file
    assert all(len(r) == 8 and r[7] == "" for r in rows)
    assert sum(1 for s in header["shows"] if s.get("apple")) >= 80


def test_three_ladders_on_a_full_sized_index_take_well_under_a_second_each():
    # the owner's bar: fast at round time. 15,000 episodes with notes of the usual length
    header, rows = index()
    filler = "Show notes with references, sponsors and a list of segments. " * 20
    rows = [
        [r[0], r[1], r[2], "%s %d" % (r[3], n), "g%d" % n, r[5], r[6], r[7] + filler]
        for n in range(1100)
        for r in rows
    ]
    assert len(rows) > 15000
    low = cme.lowered(rows)
    start = time.time()
    for ladder in list(S0045.values())[:3]:
        assert cme.match_episodes(header, rows, ladder, low=low)[1]
    assert time.time() - start < 3.0  # about 0.3 s on a laptop: the bound is for a slow CI runner


def test_the_shipped_list_has_each_show_with_its_area_spotify_link_and_feed():
    with open(SHOWS, encoding="utf-8") as fh:
        data = json.load(fh)
    shows = data["shows"]
    assert len(shows) == 89 and len({s["name"] for s in shows}) == 89
    assert data["general_area"] in data["areas"]
    for s in shows:
        assert set(s) <= {"name", "area", "spotify", "feed", "feed_checked", "apple"}
        assert re.fullmatch(r"https://open\.spotify\.com/show/[A-Za-z0-9]{22}", s["spotify"])
        assert s["feed"] is None or re.match(cme.FEED_URL_RE, s["feed"])
        assert isinstance(s.get("apple", 0), int)
    # issue #287: a show the weekly job cannot read is not shipped (episode_shows_extra.json
    # records it with the reason)
    assert sum(s["feed"] is None for s in shows) == 0
    assert os.path.getsize(SHOWS) < 64 * 1024


# ---------------------------------------------------------------- a field the shows hardly cover


def test_a_block_that_starts_in_a_thinly_covered_field_is_told_once(tmp_path):
    rnd = Round(tmp_path).setup()
    st = rnd.read_json("store", "data", "state.json")
    data = cme.shipped_shows()
    assert cme.thin_coverage(st, "Infectious diseases", data) is None  # four shows
    assert cme.thin_coverage(st, "Radiology", data) == {"area": "Radiology", "shows": 1}
    assert cme.thin_coverage(st, "General internal medicine", data) is None  # the general area
    assert cme.thin_coverage(st, "Dermatology", data) is None  # no area of its own to count
    st["profile"]["podcast_sources"] = {
        "trusted": [],
        "avoid": ["Febrile", "Breakpoints", "Communicable"],
    }
    assert cme.thin_coverage(st, "Infectious diseases", data) == {"area": "ID", "shows": 1}
    st["config"]["listening"] = False
    assert cme.thin_coverage(st, "Radiology", data) is None
    started = rnd.start(DAY)
    assert (
        "thin_coverage" not in started["listening"]
        or started["listening"]["thin_coverage"]["shows"] < 2
    )


# ---------------------------------------------------------------- issue #193: the four episodes the old lookup missed

# The owner's four examples (2026-12-06): real episodes of shipped shows, by their titles and
# lengths; the dates, identifiers and descriptions are written here. Two were under the old
# 15-minute floor, two are titled by the broader term rather than the topic.
SHOWS_193 = [
    ("ID:IOTS - Infectious Disease Insight Of Two Specialists", "ID", 1582476089),
    ("emDOCs.net Emergency Medicine (EM) Podcast", "EM", 1532133524),
    ("REBEL Cast", "EM", 1053698003),
    ("Core IM | Internal Medicine Podcast", "Internal medicine", 1297791208),
]
E_193 = [
    [0, "2025-03-10", 69, "#121 Moulds: Mucorales", "iots-121", "", None,
     "Rhizopus, Mucor and friends: who gets them, how they present and how to treat them."],
    [1, "2022-05-02", 11, "Episode 38: Mucormycosis", "emdocs-38", "", None,
     "Rhino-orbital-cerebral disease in the emergency department."],
    [2, "2024-02-05", 9, "REBEL Core Cast 122.0 - Neutropenic Fever", "rebel-122", "", None,
     "Fever after chemotherapy: cultures and antibiotics within the hour."],
    [3, "2020-11-18", 45, "#185 Neutropenia: 5 Pearls", "coreim-185", "", None,
     "Pearls on the neutrophil count, its causes and when to worry."],
    [0, "2025-01-06", 60, "#118 Aspergillus", "iots-118", "", None, "Moulds, part one."],
    [3, "2021-01-06", 150, "Febrile neutropenia: the long version", "coreim-x", "", None, "Long."],
]  # fmt: skip
# the two topics' lines as the rulebook's example writes them (standards_listening.md)
KIT_193 = (
    "## Listening\n"
    "Sources | trusted: none | avoid: none\n"
    "Q1 | points: … | names: mucormycosis; zygomycosis | broad: Mucorales; invasive fungal "
    "infection; mould infection\n"
    "Q2 | points: … | names: neutropenic fever; febrile neutropenia | broad: neutropenia; "
    "oncologic emergency\n"
)


def test_the_four_episodes_of_issue_193_are_found():
    header, rows = index(E_193, SHOWS_193)
    topics = cme.listening_topics(KIT_193)
    ladder = {
        k: {"topic": cme.split_words(t["names"]), "broad": cme.split_words(t["broad"])}
        for k, t in topics.items()
    }
    found = {}
    for key in ("Q1", "Q2"):
        _, episodes, _ = cme.match_episodes(header, rows, ladder[key])
        found[key] = [(e["rung"], e["minutes"], e["title"]) for e in episodes]
    assert found == {
        "Q1": [
            (
                "topic",
                11,
                "Episode 38: Mucormycosis",
            ),  # 11 min: under the old floor
            ("broad", 69, "#121 Moulds: Mucorales"),  # titled by the order, not the disease
        ],
        "Q2": [
            ("topic", 9, "REBEL Core Cast 122.0 - Neutropenic Fever"),  # 9 min
            ("broad", 45, "#185 Neutropenia: 5 Pearls"),  # titled by the parent condition
        ],  # the 150-minute episode is out of range
    }
    # every show of the four is on the shipped list with its Spotify show and its feed
    with open(SHOWS, encoding="utf-8") as f:
        shipped = {s["name"]: s for s in json.load(f)["shows"]}
    for name, _, _ in SHOWS_193:
        assert shipped[name]["spotify"].startswith("https://open.spotify.com/show/"), name
        assert shipped[name]["feed"].startswith("http"), name
