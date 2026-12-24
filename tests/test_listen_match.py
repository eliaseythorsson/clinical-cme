# SPDX-License-Identifier: MIT
"""Issues #238 and #751: the Listening section's episodes come from the episode index.
`listen-match` names the marked items of a graded round (a confident error first), lists the
best few episodes for each focus (a point of an item that mattered: the entity an episode has
to be about, the points it should cover, the broad field) and keeps the examiner's choice among
them. The links are built from the index, never searched for. What the learner says of each
episode goes into the ledger, and the matching learns from it."""

import gzip
import json
import os
import re
import time

import pytest

from conftest import ROUND, SKILL
from examples import cme
from test_work_folder import DAY, PART_B, Round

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


def episodes(rows=E, shows=INDEX_SHOWS, built="2026-12-07", kinds=None):
    header, rows = index(rows, shows, built)
    for at, kind in (kinds or {}).items():
        header["shows"][at]["kind"] = kind
    return cme.Episodes(header, rows)


def focus(key):
    """A focus from one of S0045's topics: its entity, the points missed, the broad field."""
    words = S0045[key]
    return {"core": words["topic"], "points": words["specific"], "broad": words["broad"]}


def listed(words, **kw):
    """(show, title) of the shortlist's episodes, best first."""
    found, _ = cme.shortlist(kw.pop("index", None) or episodes(), words, **kw)
    return found


def first(words, **kw):
    found = listed(words, **kw)
    return found[0] if found else None


# ---------------------------------------------------------------- the regression: S0045's five topics


def test_every_topic_of_s0045_gets_an_episode_on_it_first():
    # the owner's bar (issue #238): five of five; each first episode is titled on the topic
    got = {name: first(focus(name)) for name in S0045}
    assert {name: (e["on"], e["show"]) for name, e in got.items()} == {
        "S. aureus bacteraemia": ("title", "Communicable"),
        "alcohol relapse prevention in cirrhosis": ("title", "Core IM | Internal Medicine Podcast"),
        "ocular syphilis": ("title", "JAMA Clinical Reviews"),
        "tuberculosis": ("title", "JAMA Clinical Reviews"),
        "cauda equina syndrome": ("title", "Neuro Podcases"),
    }
    # the SNAP episode covers the cefazolin choice and the inoculum effect: the fullest fit
    assert got["S. aureus bacteraemia"]["covers"] == ["inoculum effect", "cefazolin"]
    assert got["S. aureus bacteraemia"]["fit"] > got["tuberculosis"]["fit"]


# ---------------------------------------------------------------- the regression: S0052's three items (issue #751)

# Real episodes of indexed shows by their titles, dates and lengths (the index of 2026-12-21);
# the identifiers and descriptions are written here. For each item the episode the round gave
# (a news digest, an episode on another disease, an episode on a word of the gap) and the ones
# the owner named as the right ones.
SHOWS_751 = [
    ("Emergency Medicine Cases", "EM", 411665520),
    ("The Curbsiders Internal Medicine Podcast", "Internal medicine", 1198732014),
    ("FOAMcast -  An Emergency Medicine Podcast", "EM", 879281888),
    ("The Fellow on Call: The Heme/Onc Podcast", "Haematology/Oncology", 1602921628),
    ("Core IM | Internal Medicine Podcast", "Internal medicine", 1297791208),
    ("JAMA Editors' Summary", "Journal/news", 128978076),
    ("RCP Medicine Podcast", "Internal medicine", 1460792888),
    ("Talking Rheumatology Spotlight", "Rheumatology", 1620687786),
    ("Annals On Call Podcast", "Internal medicine", 1424411912),
    ("eCritCare Podcast", "ICU", 1470847832),
]
FAR = "Show notes, sponsors and links. " * 25  # past the lead of a description
E_751 = [
    [0, "2015-12-15", 57, "Episode 74 Opioid Misuse in Emergency Medicine", "e-74", "", None,
     "Prescribing opioids safely in the emergency department. " + FAR
     + "Also: opioids in sickle cell disease."],
    [1, "2024-01-15", 54, "#422 LIVE! Inpatient Management of Sickle Cell Crisis, Acute Pain, "
     "RBC Transfusions & Acute Chest Syndrome", "c-422", "", None,
     "Vaso-occlusive crisis in hospital: opioid analgesia, fluids, oxygen and transfusion."],
    [2, "2019-04-30", 27, "Emergent Issues in Sickle Cell Disease", "f-scd", "", None,
     "Pain crisis, acute chest syndrome and stroke; early opioid analgesia."],
    [3, "2024-08-07", None, "Episode 111: Sickle Cell Series - Acute Management of Sickle Cell "
     "Disease", "foc-111", "", None, "Acute pain episodes and acute chest syndrome."],
    [4, "2022-06-01", 43, "#105 Sickle Cell: 5 Pearls Segment", "ci-105", "", None,
     "Transfusion, pain management and disease-modifying treatment."],
    [0, "2015-08-18", 61, "Episode 68 Emergency Management of Sickle Cell Disease", "e-68", "",
     None, "Triage, analgesia within thirty minutes and the pitfalls."],
    [5, "2026-08-21", 12, "Cold and Room-Temperature Platelets in Cardiac Surgery, Arginine "
     "Therapy for Sickle Cell Disease Acute Pain Episodes, Medications for Alcohol Use Disorder, "
     "and more", "j-1", "", None, "This week's issue."],
    [6, "2025-12-18", 48, "Episode 98: Unmasking Myositis: A Multisystem Challenge for Every "
     "Clinician", "rcp-98", "", None, "Idiopathic inflammatory myositis for the generalist."],
    [4, "2025-01-08", 43, "#168 Immune Checkpoint Inhibitor Adverse Events 2.0: 5 Pearls Segment",
     "ci-168", "", None, "Pneumonitis, colitis, dermatitis and endocrinopathies."],
    [1, "2026-11-09", 79, "#545: Immune Checkpoint Inhibitor Complications: Recognizing and "
     "Managing Immune-Related Adverse Events", "c-545", "", None,
     "A head-to-toe approach to immune-related adverse events: myocarditis, myositis and when "
     "to stop the drug."],
    [7, "2025-12-04", 33, "Ep 50: A spotlight on inclusion body myositis", "tr-50", "", None,
     "Inclusion body myositis."],
    [5, "2024-10-11", 11, "Transfusion Thresholds in Acute Brain Injury, Electronic Flu Vaccine "
     "Nudges, a New OTC Daily Contraceptive, and more", "j-2", "", None, "This week's issue."],
    [4, "2024-10-02", 30, "#161 Transfusion Thresholds and the MINT Trial: Beyond Journal Club "
     "with NEJM Group", "ci-161", "", None,
     "Liberal against restrictive transfusion in patients with myocardial infarction."],
    [8, "2024-12-16", 23, "Transfusion Thresholds in Myocardial Infarction", "a-1", "", None,
     "The authors of the trial on what the result means."],
    [9, "2026-09-22", 31, "#Epi 131 - T4P Trial: Platelet Transfusion Thresholds Before ICU "
     "Procedures with Prof Peter Watkinson & Prof Simon Stanworth", "ecc-131", "", None,
     "Platelets before a central line."],
]  # fmt: skip
FOCI_751 = {
    "Q2": {  # sickle cell painful crisis: a strong opioid within 30 minutes, no pethidine
        "core": ["sickle cell", "vaso-occlusive"],
        "points": ["opioid", "pethidine", "analgesia", "pain crisis"],
        "broad": ["haemoglobinopathy"],
    },
    "Q3": {  # checkpoint-inhibitor myositis and myocarditis: troponin, stop the drug
        "core": ["checkpoint inhibitor", "immune-related adverse events", "pembrolizumab"],
        "points": ["myocarditis", "myositis", "troponin"],
        "broad": ["immunotherapy"],
    },
    "case": {  # the transfusion threshold with coronary disease (the MINT trial)
        "core": ["transfusion threshold", "red cell transfusion"],
        "points": ["myocardial infarction", "coronary disease", "MINT"],
        "broad": ["transfusion", "anaemia"],
    },
}
GAVE_751 = {  # what the round gave
    "Q2": "Episode 74 Opioid Misuse in Emergency Medicine",
    "Q3": "Episode 98: Unmasking Myositis: A Multisystem Challenge for Every Clinician",
    "case": "Transfusion Thresholds in Acute Brain Injury, Electronic Flu Vaccine Nudges, a New "
    "OTC Daily Contraceptive, and more",
}
OWNER_751 = {  # the owner's choices (issue #751), a beginning of each title
    "Q2": ("#422 LIVE!", "Episode 111:", "#105 Sickle Cell", "Episode 68 Emergency"),
    "Q3": ("#168 Immune Checkpoint", "#545: Immune Checkpoint"),
    "case": ("#161 Transfusion Thresholds",),
}


def titles_751(key, limit=cme.LISTEN_SHORTLIST, **kw):
    index_751 = episodes(E_751, SHOWS_751, "2026-12-21", **kw)
    return [e["title"] for e in listed(FOCI_751[key], index=index_751, limit=limit)]


@pytest.mark.parametrize("key", sorted(FOCI_751))
def test_s0052_the_owners_episode_is_first_and_the_one_given_is_not(key):
    got = titles_751(key)
    assert got[0].startswith(OWNER_751[key]), got
    assert GAVE_751[key] not in got[:1]
    # every episode the owner named that is on the item's entity is in the shortlist
    assert all(any(t.startswith(o) for t in got) for o in OWNER_751[key]), got


def test_s0052_what_went_wrong_no_longer_does():
    # Q2: an episode on a word of the gap (opioid) with the disease far down its notes comes
    # after every episode titled on the disease
    q2 = titles_751("Q2")
    assert all("Sickle Cell" in t for t in q2) and GAVE_751["Q2"] not in q2
    # Q3: an episode on another disease that shares a word of the gap (myositis) is not listed
    # at all: it does not hold the entity
    assert not [t for t in titles_751("Q3") if "Myositis" in t.split(":")[1][:20]]
    assert GAVE_751["Q3"] not in titles_751("Q3")
    # the case: the news digest, although titled on the threshold, comes after every other
    case = titles_751("case", limit=20, kinds={5: "digest"})
    assert case.index(GAVE_751["case"]) == len(case) - 1 and len(case) > 5
    assert GAVE_751["case"] not in titles_751("case", kinds={5: "digest"})  # not in the five
    index_751 = episodes(E_751, SHOWS_751, kinds={5: "digest"})
    digest = [e for e in listed(FOCI_751["case"], index=index_751, limit=20) if e.get("digest")]
    assert [e["segment"] for e in digest] == [True]  # one part of an 11-minute episode


# ---------------------------------------------------------------- how well an episode fits


def test_the_points_words_alone_list_nothing():
    # "treatment duration" alone fits any disease: an episode has to hold the entity, or
    # failing that the broad field
    words = {"core": ["sarcoidosis"], "points": ["monitoring"], "broad": ["tuberculosis"]}
    found = listed(words)
    assert [e["title"] for e in found][:1] == ["Management of Pulmonary Tuberculosis"]
    assert {e["on"] for e in found} == {"broad"} and all(e["segment"] for e in found)
    assert listed({"core": ["sarcoidosis"], "points": ["monitoring"], "broad": []}) == []


def test_the_entity_in_the_title_comes_before_the_opening_lines_and_those_before_the_notes():
    header, rows = index()
    rows.append([4, "2026-11-01", 30, "Odds and ends", "c-9", "", None,
                 "x " * 300 + "syphilis and lumbar puncture"])  # fmt: skip
    rows.append([4, "2026-11-02", 30, "Loose ends", "c-10", "", None,
                 "Syphilis: when a lumbar puncture is needed."])  # fmt: skip
    found = listed(focus("ocular syphilis"), index=cme.Episodes(header, rows))
    assert [(e["on"], e["fit"], e["title"]) for e in found] == [
        # the entity and the point in its opening lines: a little over a title that covers
        # none of the points (as in issue #238: "in the notes' opening: it wins")
        ("lead", 0.56, "Loose ends"),
        ("title", 0.55, "What Clinicians Should Know About Syphilis"),
        ("title", 0.55, "104: StAR: Neurosyphilis"),
        # the same words far down the notes: after every title on the entity
        ("notes", 0.26, "Odds and ends"),
    ]
    assert [e.get("segment", False) for e in found] == [True, False, False, True]
    assert found[0]["covers"] == found[3]["covers"] == ["lumbar puncture"]
    assert (cme.CORE_AT, cme.POINT_AT, cme.ALONE) == ((1.0, 0.6, 0.3), (1.0, 0.85, 0.7), 0.55)


def test_an_episode_that_covers_more_of_the_points_fits_better_and_a_rarer_word_counts_more():
    header, rows = index()
    rows += [
        [0, "2026-01-01", 30, "Syphilis A", "a", "", None, "Lumbar puncture."],
        [0, "2026-01-01", 30, "Syphilis B", "b", "", None, "Lumbar puncture and desensitisation."],
        [0, "2026-01-01", 30, "Syphilis C", "c", "", None, "Desensitisation."],
        [0, "2026-01-01", 30, "Gout", "d", "", None, "Lumbar puncture."],
        [0, "2026-01-01", 30, "Gout again", "e", "", None, "Lumbar puncture."],
    ]
    words = {"core": ["syphilis"], "points": ["lumbar puncture", "desensitisation"], "broad": []}
    found = listed(words, index=cme.Episodes(header, rows), limit=9)
    fits = {e["title"]: e["fit"] for e in found}
    # both points; then the rarer one (desensitisation: two episodes; lumbar puncture: four)
    plain = "What Clinicians Should Know About Syphilis"  # on the entity, neither point
    assert fits["Syphilis B"] > fits["Syphilis C"] > fits["Syphilis A"] > fits[plain]
    assert fits[plain] == cme.ALONE and max(fits.values()) < 1
    assert found[0]["title"] == "Syphilis B" and "Gout" not in fits


def test_a_round_up_fits_less_than_an_episode_on_the_subject():
    assert first({"core": ["cauda equina"]})["title"] == "Cauda equina syndrome"
    found = listed({"core": ["cauda equina"]})
    assert [(e["title"][:16], e["on"], e.get("roundup", False)) for e in found] == [
        ("Cauda equina syn", "title", False),
        ("Ep 121 Low Back ", "lead", False),  # in its opening lines only
        ("EM Quick Hits 41", "title", True),  # five segments: one part of the episode
    ]
    # titled on it, yet no better a fit than an episode that names it in its opening lines
    assert found[2]["segment"] is True and found[2]["fit"] == round(0.775 * cme.ROUNDUP, 2)
    assert found[1]["fit"] == found[2]["fit"] and found[1]["segment"] is True


@pytest.mark.parametrize(
    "title,show,roundup",
    [
        ("Antibiotics for Appendicitis, Reducing Myopia Progression, and more", "", True),
        ("#523 Hotcakes: Left Atrial Appendage Closure vs AC for Afib", "", True),
        ("#407 DIGEST: Bempedoic acid and cardiac risk", "", True),
        ("Communicable E45: Top infectious diseases papers in 2025", "", True),
        ("#482 Recap from SHM #Converge25", "", True),
        ("Firefighters & Cardiac Death; HFimpEF & Sex Differences; DAPT, DOAC, and LAAO", "", True),
        ("January 2023", "RCEMLearning", True),
        ("June 6 2017 Issue", "Neurology Podcast", True),
        ("Infectious Disease Puscast #77", "Infectious Disease Puscast", True),
        ("Dec 5 2026 This Week in Cardiology", "This Week in Cardiology", True),
        # one subject and its parts is no round-up, nor is a journal club on one trial
        ("#422 LIVE! Inpatient Management of Sickle Cell Crisis, Acute Pain, RBC Transfusions "
         "& Acute Chest Syndrome", "The Curbsiders Internal Medicine Podcast", False),
        ("#161 Transfusion Thresholds and the MINT Trial: Beyond Journal Club with NEJM Group",
         "Core IM | Internal Medicine Podcast", False),
        ("Digestive bleeding", "", False),
        ("Breaking bad news", "", False),
        ("Episode 38: Mucormycosis", "emDOCs.net Emergency Medicine (EM) Podcast", False),
    ],
)  # fmt: skip
def test_what_a_round_up_is_by_its_title(title, show, roundup):
    assert cme.roundup_title(title, show) is roundup


def test_a_digest_show_comes_after_every_other_whatever_its_fit():
    # a show the list calls a digest; and one that is not said to be one but whose titles are
    # all lists of subjects (the index of a build before the lists gave kinds)
    header, rows = index()
    header["shows"].append({"name": "Journal This Week", "area": "Journal/news", "apple": 9})
    rows += [
        [8, "2026-12-0%d" % n, 9, "Syphilis Treatment, Topic %d, Other %d, and more" % (n, n),
         "w%d" % n, "", None, "Lumbar puncture in ocular syphilis."]
        for n in range(1, 10)
    ] + [[8, "2026-11-30", 9, "One subject only", "w0", "", None, ""]]  # fmt: skip
    found = listed(focus("ocular syphilis"), index=cme.Episodes(header, rows), limit=20)
    assert cme.Episodes(header, rows).digests == {8}
    kinds = [e.get("digest", False) for e in found]
    assert kinds == sorted(kinds) and kinds.count(True) == 9
    # a show the list gives a kind is taken at its word, either way
    header["shows"][8]["kind"] = "teaching"
    assert cme.Episodes(header, rows).digests == set()
    header["shows"][8]["kind"], header["shows"][2]["kind"] = "digest", "digest"
    assert cme.Episodes(header, rows).digests == {2, 8}
    found = listed(focus("ocular syphilis"), index=cme.Episodes(header, rows), limit=20)
    assert [e["show"] for e in found if not e.get("digest")] == ["Febrile"]
    assert found[0]["show"] == "Febrile" and found[1].get("digest") is True
    # nine episodes are too few to call a show a digest by its titles
    few = [r for r in rows if r[0] != 8 or r[4] not in ("w1", "w0")]
    header["shows"][8].pop("kind")
    assert 8 not in cme.Episodes(header, few).digests


def test_length_is_no_cut_off():
    # issue #751: a short episode on the point is as good as a long one (the 150-minute and
    # the 3-minute episodes were left out before)
    header, rows = index()
    rows.append([5, "2021-12-23", 3, "Cauda equina in three minutes", "n-3", "", None, ""])
    found = listed({"core": ["cauda equina"]}, index=cme.Episodes(header, rows))
    assert sorted(e["minutes"] for e in found) == [3, 35, 43, 150]
    assert found[0]["minutes"] in (3, 35) and found[0]["fit"] == found[1]["fit"]


def test_avoided_shows_never_an_episode_given_before_never_and_a_repeat_once():
    words = {"core": ["syphilis", "neurosyphilis"]}
    assert first(words)["show"] == "JAMA Clinical Reviews"  # the newer of two titles
    assert first(words, avoid=["JAMA Clinical Reviews"])["show"] == "Febrile"
    assert first(words, avoid=["Core IM"])["show"] == "JAMA Clinical Reviews"
    taken = {("JAMA Clinical Reviews", "What Clinicians Should Know About Syphilis")}
    assert first(words, taken=taken)["show"] == "Febrile"
    assert first({"core": ["alcohol use disorder"]}, avoid=["Core IM", "FOAMcast"]) is None
    header, rows = index()
    rows.append([2, "2026-11-11", 15, "REBOOT: What Clinicians Should Know About Syphilis",
                 "j-2b", "", None, "Stages and testing."])  # fmt: skip
    found = listed(words, index=cme.Episodes(header, rows))
    assert [e["title"] for e in found] == [
        "REBOOT: What Clinicians Should Know About Syphilis",  # the newer airing, once
        "104: StAR: Neurosyphilis",
    ]


def test_a_trusted_show_is_first_only_among_equal_matches():
    # issue #751: the learner's list of shows no longer wins over the fit
    words = {"core": ["syphilis", "neurosyphilis"]}
    header, rows = index()
    rows[1][1] = rows[5][1] = "2025-10-16"  # the two syphilis titles, the same day
    same = cme.Episodes(header, rows)
    assert first(words, index=same)["show"] == "Febrile"  # equal: the index's order
    assert (
        first(words, index=same, trusted=["JAMA Clinical Reviews"])["show"]
        == "JAMA Clinical Reviews"
    )
    assert first(words, trusted=["Febrile"])["show"] == "JAMA Clinical Reviews"  # the newer one
    better = {"core": ["syphilis", "neurosyphilis"], "points": ["otic"]}
    assert first(better, trusted=["JAMA Clinical Reviews"])["show"] == "Febrile"  # the better fit


def test_among_equal_fits_the_episode_whose_title_is_mostly_the_entity_comes_first():
    # the episode on the entity before one that brings it into another subject, though a year
    # older; a guest's name, the show's own words and small words do not count
    header, rows = index()
    rows += [
        [0, "2026-12-01", 30, "Menopause in the rheumatology clinic", "m1", "", None, ""],
        [0, "2025-01-01", 30, "#51 - Menopause", "m2", "", None, ""],
        [0, "2026-11-01", 30, "How to manage menopause for patients with PBC", "m3", "", None, ""],
        [
            0,
            "2025-06-01",
            30,
            "Menopause with Dr. Jane Example of Example University",
            "m4",
            "",
            None,
            "",
        ],
    ]
    found = listed({"core": ["menopause"]}, index=cme.Episodes(header, rows))
    assert [e["title"][:14] for e in found] == [
        "Menopause with",
        "#51 - Menopaus",
        "Menopause in t",
        "How to manage ",
    ]
    assert len({e["fit"] for e in found}) == 1  # the fit is the same: only the order differs
    assert (
        cme._title_words("What Clinicians Should Know About Syphilis", "JAMA Clinical Reviews") == 2
    )
    assert cme._title_words("Core IM 5 Pearls: Gout", "Core IM | Internal Medicine Podcast") == 2
    # never more than ABOUT_IT of an episode's place: a better fit still wins
    better = {"core": ["menopause"], "points": ["rheumatology"]}
    assert first(better, index=cme.Episodes(header, rows))["title"].startswith("Menopause in t")


def test_a_newer_episode_comes_first_among_equal_fits():
    found = listed({"core": ["tuberculosis", "TB"]})
    assert [e["date"] for e in found] == ["2026-12-02", "2026-07-20"]
    assert found[0]["fit"] == found[1]["fit"]


def test_the_words_no_episode_holds_and_those_too_many_hold_are_reported():
    header, rows = index()
    rows += [[0, "2026-01-01", 30, "Heart %d" % n, "h%d" % n, "", None, ""] for n in range(400)]
    found, words = cme.shortlist(
        cme.Episodes(header, rows),
        {
            "core": ["syphilis", "zzz"],
            "points": ["pethidine", "testing"],
            "broad": ["heart"],
        },
    )
    assert words == {"dead": ["zzz", "pethidine"], "wide": ["heart"]} and cme.LISTEN_WIDE == 300
    # a dead point is not counted against an episode: this one covers the only live point
    assert (found[0]["covers"], found[0]["fit"]) == (["testing"], 0.93)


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
    assert (cme.Keyword(keyword).where(text, "") == 0) is found


@pytest.mark.parametrize(
    "keyword,text,found",
    [
        # a hyphen of the keyword is a hyphen, a space or nothing in the text
        ("non-invasive ventilation", "noninvasive ventilation (niv)", True),
        ("non-invasive ventilation", "non invasive ventilation", True),
        ("post-polypectomy", "postpolypectomy surveillance", True),
        ("COVID-19", "covid19 and covid 19", True),
        ("heart failure", "heartfailure", False),  # a space stays a break
        # a medicine under its British or international name and its American one
        ("pethidine", "why not meperidine?", True),
        ("meperidine", "pethidine in labour", True),
        ("paracetamol overdose", "acetaminophen overdose", True),
        ("adrenaline", "epinephrine in anaphylaxis", True),
        ("noradrenaline", "adrenaline", False),
        ("co-trimoxazole", "trimethoprim-sulfamethoxazole for pjp", True),
        ("glyceryl trinitrate", "nitroglycerin infusion", True),
        # the words of a keyword of several words, all in the title in any order
        ("checkpoint inhibitor myocarditis", "myocarditis from immune checkpoint inhibitors", True),
        ("checkpoint inhibitor myocarditis", "checkpoint inhibitors: colitis", False),
        ("vaccination after transplant", "vaccination in adults after stem cell transplant", True),
    ],
)
def test_a_keyword_is_found_however_the_episode_writes_it(keyword, text, found):
    assert (cme.Keyword(keyword).where(text, "") == 0) is found


@pytest.mark.parametrize(
    "keyword,text,found",
    [
        # a last word of one or two letters is not the start of a longer one
        ("group A", "group and critical care", False),
        ("group A", "group a streptococcus", True),
        ("influenza A", "influenza-associated encephalopathy", False),
        ("vitamin D", "vitamin deficiency", False),
        ("vitamin D", "vitamin d3 and falls", True),  # a digit may follow a letter
        ("anti-Xa", "anti-xanthine", False),
        ("penicillin G", "penicillin given early", False),
        ("benzylpenicillin", "penicillin given early", False),  # its American name ends so
        # a last digit is not the start of a longer number; a letter may follow it
        ("stage 3", "stage 30", False),
        ("stage 3", "stage 3a kidney disease", True),
        ("type 1", "type 10", False),
        ("QTc 500", "qtc 5000", False),
        # a roman numeral is not the start of another; two or more may carry a to c
        ("class I", "class iii", False),
        ("class II", "class iii", False),
        ("class II", "class iia", True),
        ("factor VII", "factor viii", False),
        ("factor VII", "recombinant factor viia", True),
        ("factor X", "factor xa inhibitors", False),
        ("factor XI", "factor xi, inhibited", True),
        ("stage III", "stage iiia", True),
        ("stage III", "stage iiiab", False),
        # any other last word is read as before
        ("red cell", "red cells", True),
        ("blood gas", "blood gases", True),
        ("heart rate", "heart rates", True),
    ],
)
def test_a_short_last_word_or_a_number_is_not_the_start_of_another(keyword, text, found):
    assert (cme.Rung([keyword]).where(text, "") == 0) is found
    assert (cme.Keyword(keyword).where(text, "") == 0) is found


@pytest.mark.parametrize(
    "keyword,text",
    [
        ("brain tumours", "a brain tumour in a young adult"),
        ("brain tumours", "brain tumor, or not?"),  # either spelling of the singular too
        ("fibres", "dietary fiber"),
        ("beta-blockers", "betablocker after infarction"),  # the hyphen still counts
        ("biopsies", "liver biopsy"),
        ("opioids", "opioid stewardship"),
        ("inhibitors of SGLT2 cotransporters", "the sglt2 cotransporter and its inhibitor"),
    ],
)
def test_a_plural_keyword_finds_the_singular(keyword, text):
    assert cme.Keyword(keyword).where(text, "") == 0


def test_the_words_of_a_keyword_may_stand_near_each_other_in_the_notes():
    k = cme.Keyword("sickle cell pain crisis")
    assert k.where("emergent issues", "the pain of a sickle cell crisis is undertreated") == 1
    far = "sickle cell disease. " + "x " * 200 + "a pain crisis in gout"
    assert k.where("emergent issues", far) is None  # not within LISTEN_NEAR of each other
    late = "x " * 300 + "the pain of a sickle cell crisis"
    assert k.where("emergent issues", late) == 2 and cme.LISTEN_NEAR == 80
    assert cme.Keyword("pain crisis").where("sickle cell crisis", "acute pain") is None
    # the evidence ladder's reading of a keyword (evidence.py) is as it was: the phrase only
    assert cme.Rung(["sickle cell pain crisis"]).where("pain of a sickle cell crisis", "") is None
    assert cme.Rung(["non-invasive"]).where("noninvasive", "") is None


def test_a_keyword_s_anchor_is_in_every_spelling_of_it():
    assert cme.keyword_anchor("Staphylococcus aureus bacteraemia") == "staphylococcus"
    assert cme.keyword_anchor("haemochromatosis") == "mochromatosis"
    assert cme.keyword_anchor("SAB") == "sab"
    assert cme.keyword_anchor("non-invasive ventilation", True) == "ntilation"
    assert cme.keyword_anchor("COVID-19", True) == "covid"
    assert cme.Keyword("pethidine").anchors == ("ridin", "thidin")  # of meperidine, of pethidine
    assert cme.split_words(" a b ;c;\n; d ") == ["a b", "c", "d"]


# ---------------------------------------------------------------- the links


def test_the_any_app_link_is_the_show_s_apple_id_and_the_episode_s_identifier():
    link = cme.any_app_link(FEBRILE, STAR_SAB)
    assert link == (
        "https://pod.link/1544626580/episode/NDFlN2E3OGYtNmQ2NC00MTQwLTg2MzMtNDJiYmVmNDA1ZTMy"
    )
    assert cme.LISTEN_LINK_RE.match(link)
    for guid in ("https://emergencymedicinecases.com/?p=27005", "tag:soundcloud,2010:tracks/1"):
        code = cme.any_app_link(1, guid).rsplit("/", 1)[1]
        assert re.fullmatch(r"[A-Za-z0-9_-]+", code)  # base64url, unpadded


def test_an_episode_has_its_apple_page_when_the_index_has_it_and_another_link_always():
    episode = first({"core": ["StAR"], "points": ["Staph aureus"]})
    assert episode["apple"] == "https://podcasts.apple.com/us/podcast/x/id1544626580?i=1000662"
    assert episode["link"].startswith("https://pod.link/1544626580/episode/")
    episode = first({"core": ["suspected TB"]})  # a show Apple does not list: its own page
    assert episode["apple"] is None and episode["link"] == "https://runthelist.example/tb"
    header, rows = index()
    rows = [r for r in rows if r[0] == 7]
    rows[0][5] = ""  # nothing to link to: not listed
    assert cme.shortlist(cme.Episodes(header, rows), {"core": ["TB"]})[0] == []


def test_the_shortlist_shows_the_opening_of_the_description():
    episode = first({"core": ["StAR"], "points": ["Staph aureus"]})
    assert episode["about"].startswith("The CID State-of-the-Art Review on Staphylococcus")
    header, rows = index()
    rows[0][7] = "word " * 100
    long = first({"core": ["StAR"], "points": ["Staph aureus"]}, index=cme.Episodes(header, rows))
    assert len(long["about"]) == cme.LISTEN_ABOUT + 1 and long["about"].endswith("…")
    rows[0][7] = ""
    assert "about" not in first(
        {"core": ["StAR"], "points": ["Staph aureus"]}, index=cme.Episodes(header, rows)
    )


# ---------------------------------------------------------------- which items get episodes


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


def test_every_marked_item_a_confident_error_first_then_the_lowest_score_then_the_case():
    items = [
        item("Q1", 5, "sure", "mcq", correct=True),
        item("Q2", 3),
        item("Q3", 2, "sure"),
        item("Q4", 1),
        item("case", 1, typ="case"),
        item("Q5", 0, "sure", "mcq", correct=False),
        {"key": "Q6", "type": "focused"},  # not graded
    ]
    assert [k for k, _ in cme.listening_problems(items)] == ["Q5", "Q3", "case", "Q4", "Q2", "Q1"]
    assert [k for k, _ in cme.listening_problems(items, limit=3)] == ["Q5", "Q3", "case"]


def test_before_the_scores_are_written_the_marks_rank_the_items():
    def marked(key, *marks, **more):
        return dict(
            {
                "key": key,
                "type": "focused",
                "mastery": None,
                "confidence": "unsure",
                "rubric": [{"element": "e%d" % n, "mark": m} for n, m in enumerate(marks)],
            },
            **more,
        )

    items = [
        marked("Q1", "hit", "hit"),
        marked("Q2", "hit", "missed", "partial", "partial"),
        marked("case", "missed", "missed", type="case"),
        {"key": "Q3", "type": "mcq", "mastery": None, "correct": False, "confidence": "sure"},
        {"key": "Q4", "type": "mcq", "mastery": None, "correct": None, "confidence": None},
        marked("Q5", "hit", None),  # not marked through
    ]
    assert [cme.provisional_mastery(it) for it in items] == [5.0, 2.5, 0.0, 0.0, None, None]
    assert [k for k, _ in cme.listening_problems(items)] == ["Q3", "case", "Q2", "Q1"]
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
FOCI = [
    "--focus", "case: Staph aureus; S. aureus | inoculum effect; cefazolin | bacteraemia",
    "--focus", "Q1: syphilis | lumbar puncture",
    "--focus", "Q2: cauda equina | MRI timing",
]  # fmt: skip
KIT = (
    "## Listening\n"
    "Sources | trusted: none | avoid: none\n"
    "case | points: the choice of beta-lactam | names: Staph aureus; S. aureus | broad: bacteraemia\n"
)


def graded_round(tmp_path, config=None, cases=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    rnd = Round(tmp_path).setup(config=config)
    if cases:  # a learner who was given episodes before
        st = rnd.read_json("store", "data", "state.json")
        st["listening"] = {"cases": cases}
        with open(rnd.store("data", "state.json"), "w", encoding="utf-8") as f:
            json.dump(st, f)
    rnd.play_to_feedback(rnd=KEYED)
    return rnd


@pytest.fixture
def graded(tmp_path):
    return graded_round(tmp_path)


def match(rnd, *args, ok=True):
    if ok:
        return rnd.run_json("listen-match", "--work", rnd.path, *args)
    return json.loads(rnd.run("listen-match", "--work", rnd.path, *args, ok=False).stdout)["error"]


def give(rnd, *picks, why="the choice you hesitated on"):
    """Save the round with the picks' links in the feedback as sent, as the examiner gives them."""
    kept = rnd.read_json(cme.LISTEN_PICKS_FILE)["picks"]
    links = "\n".join("%s\n%s" % (p.get("apple") or "", p["link"]) for p in kept)
    rnd.write("feedback.md", "Final feedback\n" + links)
    rnd.write("round.json", dict(ROUND, listening=[{"key": k, "why": why} for k in picks]))
    return rnd.save()


def test_alone_it_names_the_marked_items_their_kit_words_and_where_the_index_is(graded):
    graded.write("kit_case.md", KIT)
    out = match(graded)
    assert [i["key"] for i in out["items"]] == ["case", "Q2", "Q1"]  # by the rule, from the marks
    assert out["index"] == cme.LISTEN_URL and out["index"].endswith(
        "/episode-index/episodes.jsonl.gz"
    )
    assert out["items"][0] == {
        "key": "case",
        "topic": "GEN-11",
        "label": "Bacteraemia",
        "core": ["Staph aureus", "S. aureus"],
        "broad": ["bacteraemia"],
    }
    assert out["items"][1]["core"] == [] and "--focus" in out["then"]
    assert not os.path.exists(graded.p(cme.LISTEN_PICKS_FILE))


def test_a_focus_gets_its_shortlist_without_links_and_the_file_keeps_them(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    out = match(graded, *FOCI)
    assert out["index"] == {"source": "index", "built": "2026-12-07", "episodes": len(E)}
    assert out["bar"] is None and "note" not in out and "--pick" in out["then"]
    assert [(s["focus"], s["key"], s["topic"]) for s in out["shortlists"]] == [
        ("case.1", "case", "GEN-11"),
        ("Q1.1", "Q1", "PULM-04"),
        ("Q2.1", "Q2", "HEME-01"),
    ]
    case = out["shortlists"][0]["episodes"]
    assert [e["n"] for e in case] == list(range(1, len(case) + 1)) and len(case) <= 5
    assert case[0] == {
        "n": 1,
        "show": "Communicable",
        "title": E[2][3],
        "minutes": 71,
        "date": "2025-05-05",
        "fit": 0.93,  # the entity in its title, both points covered in its opening lines
        "on": "title",
        "covers": ["inoculum effect", "cefazolin"],
        "about": E[2][7],
    }
    assert not [e for s in out["shortlists"] for e in s["episodes"] if "link" in e or "apple" in e]
    assert out["shortlists"][2]["dead"] == ["MRI timing"]  # said, so that the examiner sees it
    kept = graded.read_json(cme.LISTEN_PICKS_FILE)
    assert kept["picks"] == [] and kept["index"] == out["index"] and kept["bar"] is None
    first_kept = kept["shortlists"][0]
    assert first_kept["core"] == ["Staph aureus", "S. aureus"]
    assert first_kept["points"] == ["inoculum effect", "cefazolin"]
    assert first_kept["episodes"][0]["link"].startswith("https://pod.link/1757024862/episode/")


def test_a_field_left_empty_takes_the_kit_line_s_words_and_an_item_takes_up_to_four_foci(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    graded.write("kit_case.md", KIT)
    out = match(
        graded, "--focus", "case", "--focus", "case: | cefazolin", "--focus", "case: syphilis"
    )
    kept = graded.read_json(cme.LISTEN_PICKS_FILE)["shortlists"]
    assert [s["focus"] for s in kept] == ["case.1", "case.2", "case.3"]
    assert [s["core"] for s in kept] == [["Staph aureus", "S. aureus"]] * 2 + [["syphilis"]]
    assert [s["points"] for s in kept] == [[], ["cefazolin"], []]
    assert [s["broad"] for s in kept] == [["bacteraemia"]] * 3
    assert (
        out["shortlists"][2]["episodes"][0]["title"] == "What Clinicians Should Know About Syphilis"
    )
    assert cme.LISTEN_FOCI == 4
    assert "at most 4 points" in match(graded, *["--focus", "case"] * 5, ok=False)
    assert "no core words" in match(graded, "--focus", "Q1: | lumbar puncture", ok=False)
    assert "the marked items are case, Q2, Q1" in match(graded, "--focus", "Q7: x", ok=False)
    assert "KEY: core words" in match(graded, "--focus", "case: a | b | c | d", ok=False)
    again = match(graded, "--focus", "Case.7: syphilis")  # a number written with the item
    assert [x["focus"] for x in again["shortlists"]] == ["case.1"]
    assert "then the choice" in match(graded, "--focus", "case", "--pick", "case.1=1", ok=False)


def test_the_choice_writes_the_picks_and_save_completes_the_round_s_entries(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    match(graded, *FOCI)
    out = match(graded, "--pick", "case.1=1", "--pick", "Q1=2")  # an item's only focus by its key
    assert out["none"] == ["Q2.1"] and "withheld" not in out
    assert [(p["focus"], p["show"], p["on"]) for p in out["picks"]] == [
        ("case.1", "Communicable", "title"),
        ("Q1.1", "Febrile", "lead"),  # "Neurosyphilis": the keyword is in its opening lines
    ]
    case = out["picks"][0]
    assert case == {
        "focus": "case.1",
        "key": "case",
        "topic": "GEN-11",
        "label": "Bacteraemia",
        "show": "Communicable",
        "title": E[2][3],
        "minutes": 71,
        "date": "2025-05-05",
        "fit": 0.93,
        "on": "title",
        "apple": "https://podcasts.apple.com/us/podcast/y/id1757024862?i=1000706",
        "link": case["link"],
        "notes": E[2][7],
    }
    kept = graded.read_json(cme.LISTEN_PICKS_FILE)
    assert [p["focus"] for p in kept["picks"]] == ["case.1", "Q1.1"] and len(
        kept["shortlists"]
    ) == 3
    assert kept["picks"][0]["points"] == ["inoculum effect", "cefazolin"]
    saved = give(graded, "case.1", "Q1")
    assert saved["listening"] == 2 and not [w for w in saved["warnings"] if "listening" in w], saved
    assert graded.read_json("publish", "data", "sessions", "S0001.json")["listening"] == [
        {
            "topic": "GEN-11",
            "link": case["link"],
            "show": "Communicable",
            "title": case["title"],
            "minutes": 71,
            "why": "the choice you hesitated on",
            "apple": "https://podcasts.apple.com/us/podcast/y/id1757024862?i=1000706",
            "focus": "case.1",
            "fit": 0.93,
            "on": "title",
        },
        {
            "topic": "PULM-04",
            "link": out["picks"][1]["link"],
            "show": "Febrile",
            "title": "104: StAR: Neurosyphilis",
            "minutes": 41,
            "why": "the choice you hesitated on",
            "focus": "Q1.1",
            "fit": out["picks"][1]["fit"],
            "on": "lead",
            "segment": True,
        },
    ]


def test_what_may_not_be_chosen(graded):
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    assert "run it with --focus first" in match(graded, "--pick", "case.1=1", ok=False)
    match(
        graded,
        "--focus",
        "case: syphilis",
        "--focus",
        "case: neurosyphilis; syphilis",
        "--focus",
        "Q1: syphilis",
    )
    assert "the episodes 1 to 2" in match(graded, "--pick", "case.1=3", ok=False)
    assert "the foci are case.1, case.2, Q1.1" in match(graded, "--pick", "Q2.1=1", ok=False)
    assert "the foci are" in match(graded, "--pick", "case=1", ok=False)  # two foci: say which
    assert "FOCUS=N" in match(graded, "--pick", "case.1", ok=False)
    assert "the same episode twice" in match(graded, "--pick", "case.1=1,Q1.1=1", ok=False)
    assert "named twice; give its episodes together" in match(
        graded, "--pick", "case.1=1", "--pick", "case.1=2", ok=False
    )
    assert "the same episode twice" in match(graded, "--pick", "case.1=1+1", ok=False)
    assert "the episodes 1 to 2" in match(graded, "--pick", "case.1=1+", ok=False)
    out = match(graded, "--pick", "case.1=1,case.2=none,Q1.1=0")
    assert [p["focus"] for p in out["picks"]] == ["case.1"] and out["none"] == ["case.2", "Q1.1"]
    assert match(graded, "--pick", "case.1=none")["picks"] == []  # chosen again: none after all


def test_a_doubted_choice_is_given_only_in_testing_mode(tmp_path):
    # issue #751: nothing rather than a weak episode; in testing mode the learner is shown it and
    # says whether it was worth giving
    for testing in (False, True):
        rnd = graded_round(tmp_path / str(testing), {"testing": testing})
        write_index(rnd.p(cme.LISTEN_INDEX_FILE), *index())
        match(rnd, *FOCI)
        out = match(rnd, "--pick", "case.1=1", "--pick", "Q1.1=1", "--doubt", "Q1")
        if testing:
            assert [(p["focus"], p.get("doubt", False)) for p in out["picks"]] == [
                ("case.1", False),
                ("Q1.1", True),
            ]
            assert "withheld" not in out and out["none"] == ["Q2.1"]
            give(rnd, "case.1", "Q1.1")
            doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
            assert [p.get("doubt", False) for p in doc["listening"]] == [False, True]
        else:
            assert [p["focus"] for p in out["picks"]] == ["case.1"]
            assert out["withheld"] == [
                {"focus": "Q1.1", "show": "JAMA Clinical Reviews", "title": E[4][3]}
            ]
            assert out["none"] == ["Q1.1", "Q2.1"]


def test_without_the_index_it_reads_the_snapshot_shipped_with_the_skill_and_says_so(graded):
    out = match(graded, "--focus", "case: sepsis")
    assert out["index"]["source"] == "snapshot" and re.fullmatch(
        r"\d{4}-\d\d-\d\d", out["index"]["built"]
    )
    assert "shipped with the skill" in out["note"] and out["index"]["episodes"] > 1000
    found = out["shortlists"][0]["episodes"]
    assert found and "about" not in found[0]  # titles only
    assert match(graded, "--pick", "case.1=1")["picks"][0]["link"].startswith("https://")
    with open(graded.p(cme.LISTEN_INDEX_FILE), "wb") as f:
        f.write(b"cut off")  # a download that did not arrive whole: the snapshot again
    assert match(graded, "--focus", "case: sepsis")["index"]["source"] == "snapshot"


def test_a_downloaded_index_damaged_inside_its_stream_falls_back_to_the_snapshot(graded):
    """Issue #384: bytes changed early in episodes.jsonl.gz's compressed stream raise zlib's
    own error, not an OSError: like a download cut off, the shipped snapshot answers."""
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    with open(graded.p(cme.LISTEN_INDEX_FILE), "rb") as f:
        packed = f.read()
    flipped = bytes(b ^ 0xFF for b in packed[20:60])
    with open(graded.p(cme.LISTEN_INDEX_FILE), "wb") as f:
        f.write(packed[:20] + flipped + packed[60:])
    assert match(graded, "--focus", "case: sepsis")["index"]["source"] == "snapshot"


def test_it_refuses_an_ungraded_round(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start()
    assert "grade the round first" in match(rnd, ok=False)


# ---------------------------------------------------------------- what the learner said of an episode (issue #751)


def case(show="Febrile", title="t", fit=0.8, verdict=None, session="S0001", n=1, **more):
    return dict(
        {
            "session": session,
            "focus": "case.%d" % n,
            "topic": "GEN-11",
            "core": ["syphilis"],
            "points": [],
            "broad": [],
            "show": show,
            "title": title,
            "fit": fit,
            "on": "title",
            "verdict": verdict,
            "better": None,
        },
        **more,
    )


def played(tmp_path, config=None):
    """A round in testing mode that gave two episodes, saved and closed."""
    rnd = graded_round(tmp_path, dict({"testing": True}, **(config or {})))
    write_index(rnd.p(cme.LISTEN_INDEX_FILE), *index())
    match(rnd, *FOCI)
    match(rnd, "--pick", "case.1=1", "--pick", "Q1.1=1", "--doubt", "Q1.1")
    give(rnd, "case.1", "Q1.1")
    rnd.write("B.md", PART_B)
    return rnd, rnd.close()


def note(rnd, feedback, ok=True):
    args = ("--today", DAY, "testing-note", "--work", rnd.path, "--feedback", json.dumps(feedback))
    if not ok:
        return json.loads(rnd.run(*args, ok=False).stdout)["error"]
    return rnd.run_json(*args), rnd.read_json("publish", "data", "testing", "S0001.json")


def ledger(rnd):
    return rnd.read_json("publish", "data", "state.json")


def test_save_keeps_each_episode_given_as_a_case_with_its_focus(tmp_path):
    rnd, _ = played(tmp_path)
    cases = ledger(rnd)["listening"]["cases"]
    assert cases == [
        {
            "session": "S0001",
            "focus": "case.1",
            "topic": "GEN-11",
            "core": ["Staph aureus", "S. aureus"],
            "points": ["inoculum effect", "cefazolin"],
            "broad": ["bacteraemia"],
            "show": "Communicable",
            "title": E[2][3],
            "fit": 0.93,
            "on": "title",
            "verdict": None,
            "better": None,
        },
        {
            "session": "S0001",
            "focus": "Q1.1",
            "topic": "PULM-04",
            "core": ["syphilis"],
            "points": ["lumbar puncture"],
            "broad": [],
            "show": "JAMA Clinical Reviews",
            "title": "What Clinicians Should Know About Syphilis",
            "fit": 0.78,  # on the entity; its one point is a word no episode holds: not counted
            "on": "title",
            "verdict": None,
            "better": None,
            "doubt": True,
        },
    ]
    # the session document, not the ledger, holds the links and the reasons
    assert "link" not in json.dumps(cases) and "why" not in json.dumps(cases)
    assert "listening" in cme.LEDGER_CARRIED  # an older engine carries the record as it is


def test_in_testing_mode_the_close_asks_a_verdict_on_each_episode(tmp_path):
    rnd, closed = played(tmp_path / "on")
    assert closed["testing_listening"] == {
        "ask": True,
        "episodes": [
            {"focus": "case.1", "show": "Communicable", "title": E[2][3]},
            {
                "focus": "Q1.1",
                "show": "JAMA Clinical Reviews",
                "title": "What Clinicians Should Know About Syphilis",
                "doubt": True,
            },
        ],
    }
    # with testing off, and for a round that gave no episode, nothing is asked
    off = graded_round(tmp_path / "off")
    write_index(off.p(cme.LISTEN_INDEX_FILE), *index())
    match(off, *FOCI)
    match(off, "--pick", "case.1=1")
    give(off, "case.1")
    off.write("B.md", PART_B)
    assert "testing_listening" not in off.close()
    assert len(ledger(off)["listening"]["cases"]) == 1  # the case is kept all the same
    none = graded_round(tmp_path / "none", {"testing": True})
    none.write("round.json", ROUND)
    none.save()
    none.write("B.md", PART_B)
    assert "testing_listening" not in none.close() and "listening" not in ledger(none)


def test_the_testing_note_writes_the_verdicts_into_the_ledger_and_keeps_the_prepared_round(
    tmp_path,
):
    rnd, closed = played(tmp_path)
    before, prepared = ledger(rnd), rnd.read_json("publish", "data", "prepared.json")
    out, kept = note(
        rnd,
        {
            "waiting": "fine",
            "listening": {
                "case.1": "good",
                "Q1": {"verdict": "wrong", "better": "  Febrile  104 StAR Neurosyphilis "},
                "Q9.1": "weak",
            },
        },
    )
    assert out["listening"] == {"verdicts": ["case.1", "Q1.1"], "unknown": ["Q9.1"]}
    after = ledger(rnd)
    said = [
        (c["focus"], c["verdict"], c["better"], c.get("judged"))
        for c in after["listening"]["cases"]
    ]
    assert said == [
        ("case.1", "good", None, DAY),
        ("Q1.1", "wrong", "Febrile 104 StAR Neurosyphilis", DAY),
    ]
    # a change that cannot alter what a round contains: the prepared round stands
    assert after["gen"] == before["gen"] + 1
    assert after["content_gen"] == before["gen"]  # what a round contains was last changed then
    assert rnd.read_json("publish", "data", "prepared.json") == prepared
    assert kept["feedback"]["waiting"] == "fine"
    check = kept["listening_check"]
    assert [(e["focus"], e["fit"], e["verdict"]) for e in check["episodes"]] == [
        ("case.1", 0.93, "good"),
        ("Q1.1", 0.78, "wrong"),
    ]
    assert check["episodes"][1]["doubt"] is True and check["episodes"][1]["better"]
    assert check["judged"] == 2 and check["bar"] is None  # two verdicts are too few for a bar
    # the judged episodes matched again against the index of the day: the good one is still
    # first; the wrong one is still first too (one verdict moves a show little), and the
    # episode the learner named as better is in the list
    assert check["replay"] == {
        "judged": 2,
        "good": 1,
        "good_first": 1,
        "good_listed": 1,
        "poor": 1,
        "poor_first": 1,
        "better": 1,
        "better_listed": 1,
    }
    # said again the same: nothing changes, and the ledger is not written again
    again, _ = note(rnd, {"listening": {"case.1": "good"}})
    assert "listening" not in again and ledger(rnd)["gen"] == after["gen"]
    changed, _ = note(rnd, {"listening": {"case.1": "weak"}})
    assert changed["listening"] == {"verdicts": ["case.1"], "unknown": []}
    assert "one of good, weak, wrong" in note(rnd, {"listening": {"case.1": "fine"}}, ok=False)
    assert "`listening` is" in note(rnd, {"listening": ["good"]}, ok=False)


def test_a_changed_verdict_keeps_the_better_episode_named_before(tmp_path):
    rnd, _ = played(tmp_path)

    def said(value):
        note(rnd, {"waiting": "fine", "listening": {"Q1.1": value}})
        case = next(c for c in ledger(rnd)["listening"]["cases"] if c["focus"] == "Q1.1")
        return case["verdict"], case["better"]

    assert said({"verdict": "wrong", "better": "Febrile 104"}) == ("wrong", "Febrile 104")
    assert said("weak") == ("weak", "Febrile 104")  # nothing said of it: it stands
    assert said({"verdict": "good", "better": None}) == ("good", "Febrile 104")
    assert said({"verdict": "good", "better": "Core IM 9"}) == ("good", "Core IM 9")
    assert said({"verdict": "good", "better": " "}) == ("good", None)  # taken back


def test_a_note_without_verdicts_writes_no_ledger_and_without_the_index_no_replay(tmp_path):
    rnd, _ = played(tmp_path)
    gen = ledger(rnd)["gen"]
    os.remove(rnd.p(cme.LISTEN_INDEX_FILE))
    out, kept = note(rnd, {"items": 4})
    assert "listening" not in out and ledger(rnd)["gen"] == gen
    assert kept["listening_check"]["replay"] is None and kept["listening_check"]["judged"] == 0
    assert [e["verdict"] for e in kept["listening_check"]["episodes"]] == [None, None]


def test_a_verdict_given_later_keeps_the_round_s_note_and_writes_none_of_its_own(tmp_path):
    # "that episode was great", after listening: in testing mode or out of it
    rnd, _ = played(tmp_path / "a")
    _, filed = note(rnd, {"waiting": "fine", "items": 4, "listening": {"case.1": "good"}})
    later = {"listening": {"Q1.1": {"verdict": "weak", "better": "Febrile 104"}}}
    out = rnd.run_json(
        "--today", DAY, "testing-note", "--work", rnd.path, "--session", "S0001",
        "--feedback", json.dumps(later),
    )  # fmt: skip
    assert out["listening"] == {"verdicts": ["Q1.1"], "unknown": []}
    kept = rnd.read_json("publish", "data", "testing", "S0001.json")
    assert (
        kept["feedback"]
        == filed["feedback"]
        == {
            "waiting": "fine",
            "items": 4,
            "listening": {"case.1": "good"},
        }
    )  # the answers of the day stand
    assert [e["verdict"] for e in kept["listening_check"]["episodes"]] == ["good", "weak"]
    assert [c["verdict"] for c in ledger(rnd)["listening"]["cases"]] == ["good", "weak"]
    # a job that holds no note of the round writes none: only the ledger changes
    other, _ = played(tmp_path / "b")
    out, _ = (
        other.run_json(
            "--today", DAY, "testing-note", "--work", other.path, "--feedback",
            json.dumps({"listening": {"case.1": "wrong"}}),
        ),
        None,
    )  # fmt: skip
    assert out["listening"]["verdicts"] == ["case.1"]
    assert "data/testing/S0001.json" not in [f["as"] for f in out["files"]]
    assert not os.path.exists(other.p("publish", "data", "testing", "S0001.json"))
    assert ledger(other)["listening"]["cases"][0]["verdict"] == "wrong"


def test_a_round_saved_again_keeps_the_verdicts_on_the_episodes_it_still_has():
    st = {"listening": {"cases": [case(title="old", session="S0000", verdict="good")]}}
    given = [
        {
            "focus": "case.1",
            "topic": "GEN-11",
            "show": "Febrile",
            "title": "a",
            "fit": 0.7,
            "on": "lead",
        },
        {
            "focus": "Q1.1",
            "topic": "PULM-04",
            "show": "Febrile",
            "title": "b",
            "fit": 0.5,
            "on": "title",
        },
    ]
    picks = {
        "case.1": {"core": ["x"], "points": ["y"], "broad": []},
        "Q1.1": {"core": ["z"], "roundup": True},
    }
    assert cme.note_cases(st, "S0001", given, picks) == 2
    cme.set_verdicts(
        st, "S0001", {"case.1": ("good", None), "Q1.1": ("weak", "c")}, cme.parse_date(DAY)
    )
    assert cme.note_cases(st, "S0001", given[:1], picks) == 1  # saved again with one episode
    cases = st["listening"]["cases"]
    assert [(c["session"], c["title"], c["verdict"]) for c in cases] == [
        ("S0000", "old", "good"),
        ("S0001", "a", "good"),
    ]
    assert cases[1]["core"] == ["x"] and cases[1]["judged"] == DAY
    assert cme.note_cases(st, "S0001", [], picks) == 0  # and with none: its cases go
    assert [c["session"] for c in st["listening"]["cases"]] == ["S0000"]
    assert cme.note_cases({}, "S0001", None, {}) == 0  # a round without listening writes nothing
    many = {"listening": {"cases": [case(title=str(n), session="S%04d" % n) for n in range(250)]}}
    cme.note_cases(many, "S9999", given, picks)
    kept = many["listening"]["cases"]
    assert len(kept) == cme.LISTEN_CASES_MAX == 200 and kept[-1]["title"] == "b"  # the newest


# ---------------------------------------------------------------- up to three, and again (issue #815)

CODES = ("4a789926", "56196b6e")
SYPHILIS = ("JAMA Clinical Reviews", "What Clinicians Should Know About Syphilis")


def test_an_episode_given_before_comes_again_unless_it_was_judged_weak_or_wrong():
    words = {"core": ["syphilis", "neurosyphilis"]}
    for said, show in (
        ([None], SYPHILIS[0]),
        (["good"], SYPHILIS[0]),
        (["weak"], "Febrile"),
        (["wrong", None], "Febrile"),
        (["wrong", "good"], SYPHILIS[0]),  # the latest verdict counts
        (["good", "weak"], "Febrile"),
    ):
        cases = [case(*SYPHILIS, verdict=v, session="S%04d" % n) for n, v in enumerate(said, 1)]
        assert first(words, taken=cme.judged_poor(cases))["show"] == show, said


def entry(kind, link, sid="S0001", **more):
    return dict({"session": sid, "kind": kind, "link": link, "title": link}, **more)


def test_the_code_of_a_mark_is_the_pages():
    # test_folio_library.py holds the page to the same two
    assert cme.mark_code(entry("reading", "https://example.org/1")) == CODES[0]
    assert cme.mark_code(entry("listening", "https://example.org/\u00e9\U0001f600")) == CODES[1]


def test_a_mark_counts_for_six_weeks_and_damage_counts_for_none():
    one, two = entry("reading", "https://a.org/1"), entry("listening", "https://a.org/2")
    today = cme.parse_date("2026-12-23")

    def done(days):
        return [
            (e["link"][-1], e["done"]) for e in cme.done_lately({"done": days}, [one, two], today)
        ]

    a, b = cme.mark_code(one), cme.mark_code(two)
    assert done({"2026-11-11": a, "2026-11-10": b}) == [("1", "2026-11-11")]  # 42 days, and 43
    assert done({"2026-12-20": a + " " + b}) == [("1", "2026-12-20"), ("2", "2026-12-20")]
    assert done({"2026-12-24": a}) == [("1", "2026-12-24")]  # a device ahead
    assert done({"2026-11-01": a, "2026-12-01": a}) == [("1", "2026-12-01")]
    assert done({"yesterday": a, "2026-12-20": 7}) == []
    for bad in (None, [], {"done": [a]}, {}):
        assert cme.done_lately(bad, [one, two], today) == []


def test_a_round_leaves_out_what_was_marked_as_done_and_names_the_reading(graded):
    link = "https://example.org/guideline"
    listened = entry("listening", "https://pod.link/x", date=DAY)
    listened.update(show=SYPHILIS[0], title=SYPHILIS[1])
    read = entry("reading", link, date=DAY, section="section 9")
    page = graded.read_json("store", "data", "page.json")
    page["library"] = [listened, read]
    graded.write("store/data/page.json", page)
    write_index(graded.p(cme.LISTEN_INDEX_FILE), *index())
    ask = ["--focus", "case: syphilis; neurosyphilis"]

    def titles(*more):
        out = match(graded, *ask, *more)
        return [e["title"] for e in out["shortlists"][0]["episodes"]], out.get("read_lately")

    marks = {"done": {DAY: " ".join(map(cme.mark_code, (listened, read)))}}
    assert SYPHILIS[1] in titles()[0] and titles()[1] is None
    left, lately = titles("--done", json.dumps(marks))
    assert left and SYPHILIS[1] not in left
    assert lately == [{"title": link, "section": "section 9", "link": link, "done": DAY}]
    assert SYPHILIS[1] in titles("--done", '{"done": {}}')[0]
    # alone, for a round with listening off
    assert match(graded, "--done", json.dumps(marks))["read_lately"] == lately


@pytest.mark.parametrize("testing", [False, True])
def test_a_focus_gets_up_to_three_each_with_its_own_name_and_verdict(tmp_path, testing):
    rnd = graded_round(tmp_path, {"testing": testing})
    header, rows = index()
    rows += [
        [2, "2026-10-0%d" % n, 20, "Syphilis, part %d" % n, "s%d" % n, "", None, ""]
        for n in (1, 2, 3)
    ]
    write_index(rnd.p(cme.LISTEN_INDEX_FILE), header, rows)
    match(rnd, "--focus", "case: syphilis; neurosyphilis", "--focus", "Q2: cauda equina")
    assert "at most 3 episodes a focus" in match(rnd, "--pick", "case.1=1+2+3+4", ok=False)
    out = match(rnd, "--pick", "case.1=3+1+2", "--doubt", "case.1=1")
    names = [p["focus"] for p in out["picks"]]
    assert out["none"] == ["Q2.1"]
    if not testing:  # the doubted one is withheld, and the names stay in order
        assert names == ["case.1", "case.1b"] and len(out["withheld"]) == 1
        return
    assert names == ["case.1", "case.1b", "case.1c"]
    assert [p.get("doubt", False) for p in out["picks"]] == [False, True, False]
    saved = give(rnd, *names)
    assert saved["listening"] == 3 and not [w for w in saved["warnings"] if "listening" in w]
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    assert [p["title"] for p in doc["listening"]] == [p["title"] for p in out["picks"]]
    st = rnd.read_json("publish", "data", "state.json")
    said = cme.read_verdicts({"case.1B": "wrong", "case.1": "good"})
    assert cme.set_verdicts(st, "S0001", said, cme.parse_date(DAY)) == (["case.1b", "case.1"], [])


def test_over_the_limit_the_cases_without_a_verdict_go_first():
    said = [case(title="said %d" % n, session="S0001", verdict="good") for n in range(50)]
    rest = [case(title=str(n), session="S0002", verdict=None) for n in range(190)]
    st = {"listening": {"cases": said + rest}}
    given = [{"focus": "case.1", "topic": "T", "show": "S", "title": "new"}]
    cme.note_cases(st, "S0003", given, {})
    kept = st["listening"]["cases"]
    assert len(kept) == 200 and kept[:50] == said and kept[-1]["title"] == "new"


def test_a_show_the_learner_found_good_ranks_up_and_one_found_wrong_down():
    words = {"core": ["syphilis", "neurosyphilis"]}
    assert cme.show_standing([case(verdict=None)]) == {}
    wrong = [case("JAMA Clinical Reviews", str(n), verdict="wrong") for n in range(4)]
    stand = cme.show_standing(wrong + [case("Febrile", "x", verdict="good")])
    assert stand == {"jama clinical reviews": 0.8, "febrile": 1.038}
    assert first(words)["show"] == "JAMA Clinical Reviews"  # the newer of two equal fits
    assert first(words, standing=stand)["show"] == "Febrile"
    # between about 0.65 and 1.15 however many verdicts, and little moved by one
    assert cme.show_standing([case(verdict="wrong")] * 500)["febrile"] == 0.652
    assert cme.show_standing([case(verdict="good")] * 500)["febrile"] == 1.149
    assert cme.show_standing([case(verdict="weak")])["febrile"] == 0.95
    # the fit shown is the episode's own: the standing only orders
    assert first(words, standing=stand)["fit"] == first(words)["fit"]


def test_the_bar_is_read_off_the_verdicts_once_there_are_enough():
    def judged(*pairs):
        return [case(title=str(n), fit=f, verdict=v) for n, (f, v) in enumerate(pairs)]

    good, weak, wrong = "good", "weak", "wrong"
    clear = [
        (0.9, good),
        (0.85, good),
        (0.8, good),
        (0.7, good),
        (0.5, weak),
        (0.45, wrong),
        (0.4, weak),
        (0.3, wrong),
    ]
    assert cme.fit_bar(judged(*clear)) == 0.6  # between the worst good one and the best poor one
    assert cme.fit_bar(judged(*clear[:7])) is None and cme.LISTEN_BAR_MIN == 8  # too few
    assert (
        cme.fit_bar(judged(*clear) + [case(fit=0.2, verdict=None)]) == 0.6
    )  # unjudged: not counted
    # a good one under the poor ones: the cut that sorts most of them rightly, the lowest such
    mixed = clear + [(0.42, good)]
    assert cme.fit_bar(judged(*mixed)) == 0.6
    # the fit does not tell them apart: no bar
    none = [
        (0.9, weak),
        (0.8, good),
        (0.7, wrong),
        (0.6, good),
        (0.5, weak),
        (0.4, good),
        (0.3, wrong),
        (0.2, good),
    ]
    assert cme.fit_bar(judged(*none)) is None
    # fewer than two of either kind: no bar
    assert cme.fit_bar(judged(*[(0.9, good)] * 7 + [(0.2, wrong)])) is None
    assert cme.fit_bar(judged(*[(0.9, weak)] * 8)) is None
    # a cut that sorts fewer than BAR_RIGHT of them rightly is no bar (five of eight here)
    weak_cut = [(0.9, good), (0.5, good), (0.4, good), (0.3, good)]
    weak_cut += [(0.8, wrong), (0.7, weak), (0.6, wrong), (0.2, weak)]
    assert cme.fit_bar(judged(*weak_cut)) is None and cme.BAR_RIGHT == 0.7
    # two cuts sort as many rightly: the lower one, which withholds less
    tie = [(0.9, good), (0.8, good), (0.5, good), (0.45, good)]
    tie += [(0.6, weak), (0.55, wrong), (0.4, weak), (0.3, wrong)]
    assert 0.4 < cme.fit_bar(judged(*tie)) < 0.45
    # every poor one is over every good one: nothing would be left under a bar
    assert cme.fit_bar(judged(*[(0.3, good)] * 4 + [(0.9, wrong)] * 4)) is None


def test_an_episode_under_the_bar_is_marked_and_given_only_in_testing_mode(tmp_path):
    clear = [0.9, 0.85, 0.8, 0.75, 0.6, 0.6, 0.58, 0.57]
    earlier = [
        case("Old show", "Old %d" % n, fit=f, verdict="good" if n < 4 else "weak", session="S0000")
        for n, f in enumerate(clear)
    ]
    for testing in (False, True):
        rnd = graded_round(tmp_path / str(testing), {"testing": testing}, earlier)
        write_index(rnd.p(cme.LISTEN_INDEX_FILE), *index())
        out = match(rnd, *FOCI)
        assert out["bar"] == 0.68
        flags = {
            s["focus"]: [e.get("below_bar", False) for e in s["episodes"]]
            for s in out["shortlists"]
        }
        # Q1.1: on the entity (0.78), and one that only names it in its opening lines (0.47)
        assert flags["case.1"][0] is False and flags["Q1.1"] == [False, True]
        chosen = match(rnd, "--pick", "case.1=1", "--pick", "Q1.1=2")
        if testing:
            assert [p.get("doubt", False) for p in chosen["picks"]] == [False, True]
        else:
            assert [p["focus"] for p in chosen["picks"]] == ["case.1"]
            assert [w["focus"] for w in chosen["withheld"]] == ["Q1.1"]


def test_a_round_s_shortlists_learn_from_the_learner_s_earlier_cases(tmp_path):
    # the command reads the ledger's cases: an episode judged weak is not listed again, and a
    # show found wrong four times drops behind an equal match
    earlier = [case("Communicable", E[2][3], verdict="weak", session="S0000")] + [
        case("JAMA Clinical Reviews", "an earlier episode %d" % n, verdict="wrong", session="S0000")
        for n in range(4)
    ]
    shows = {}
    for name, cases in (("plain", None), ("learnt", earlier)):
        rnd = graded_round(tmp_path / name, cases=cases)
        write_index(rnd.p(cme.LISTEN_INDEX_FILE), *index())
        out = match(rnd, *FOCI, "--focus", "Q1: syphilis; neurosyphilis")
        shows[name] = {s["focus"]: [e["show"] for e in s["episodes"]] for s in out["shortlists"]}
    assert shows["plain"]["case.1"][0] == "Communicable"
    assert "Communicable" not in shows["learnt"]["case.1"]  # judged weak in an earlier round
    assert shows["plain"]["Q1.2"][:2] == ["JAMA Clinical Reviews", "Febrile"]
    assert shows["learnt"]["Q1.2"][:2] == ["Febrile", "JAMA Clinical Reviews"]  # its standing


def test_the_newest_judged_cases_are_matched_again():
    index_now = episodes()
    cases = [
        case("JAMA Clinical Reviews", "What Clinicians Should Know About Syphilis", verdict="good"),
        case(
            "Febrile",
            "104: StAR: Neurosyphilis",
            verdict="weak",
            better="Clinicians should know about syphilis",
        ),
        case("Gone show", "An episode the index no longer holds", verdict="good"),
        case("Febrile", "unjudged", verdict=None),
        dict(case("Febrile", "no keywords kept", verdict="good"), core=[]),
    ]
    assert cme.replay(index_now, cases) == {
        "judged": 3,
        "good": 2,
        "good_first": 1,
        "good_listed": 1,
        "poor": 1,
        "poor_first": 0,
        "better": 1,
        "better_listed": 1,
    }
    # only the newest LISTEN_REPLAY_MAX are matched again
    many = [case("Febrile", "104: StAR: Neurosyphilis", verdict="good") for _ in range(50)]
    assert cme.replay(index_now, many)["judged"] == cme.LISTEN_REPLAY_MAX == 20
    assert cme.replay(index_now, [])["judged"] == 0


def test_the_verdicts_as_the_note_gives_them():
    assert cme.read_verdicts(None) == {}
    assert cme.read_verdicts(
        {
            "case.1": "good",
            "q2.1": {"verdict": "weak"},
            "CASE": {"verdict": "wrong", "better": " a  b "},
        }
    ) == {
        "case.1": ("good", None),
        "Q2.1": ("weak", None),
        "case": ("wrong", "a b"),
    }
    assert cme.LISTEN_VERDICTS == ("good", "weak", "wrong")
    assert cme.focus_id(" Case.2 ") == "case.2" and cme.focus_id("q3") == "Q3"


# ---------------------------------------------------------------- the snapshot, the shows, the speed


def test_the_shipped_snapshot_is_an_index_of_titles_within_the_plugin_s_file_limit():
    assert os.path.getsize(cme.SNAPSHOT_PATH) < 256 * 1024
    header, rows = cme.read_index(cme.SNAPSHOT_PATH)
    assert header["snapshot"] is True and header["per_show"] >= 12 and len(rows) > 1000
    with open(cme.SNAPSHOT_PATH, "rb") as f:
        f.read().decode("utf-8")  # plain text: the plugin ships no binary file
    assert all(len(r) == 8 and r[7] == "" for r in rows)
    assert sum(1 for s in header["shows"] if s.get("apple")) >= 80


def test_eight_foci_on_a_full_sized_index_take_about_a_second_each_at_most():
    # the owner's bar: fast at round time. 15,000 episodes with notes of the usual length
    header, rows = index()
    filler = "Show notes with references, sponsors and a list of segments. " * 20
    rows = [
        [r[0], r[1], r[2], "%s %d" % (r[3], n), "g%d" % n, r[5], r[6], r[7] + filler]
        for n in range(1100)
        for r in rows
    ]
    assert len(rows) > 15000
    index_big = cme.Episodes(header, rows)
    start = time.time()
    for name in list(S0045)[:4] * 2:
        assert cme.shortlist(index_big, focus(name))[0]
    assert time.time() - start < 12.0  # about 1.5 s on a laptop: the bound is for a slow CI runner


def test_the_shipped_list_has_each_show_with_its_area_spotify_link_and_feed():
    with open(SHOWS, encoding="utf-8") as fh:
        data = json.load(fh)
    shows = data["shows"]
    assert len(shows) == 89 and len({s["name"] for s in shows}) == 89
    assert data["general_area"] in data["areas"]
    for s in shows:
        assert set(s) <= {"name", "area", "kind", "spotify", "feed", "feed_checked", "apple"}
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
    topics = cme.listening_topics(KIT_193)
    found = {}
    for key in ("Q1", "Q2"):
        words = {
            "core": cme.split_words(topics[key]["names"]),
            "broad": cme.split_words(topics[key]["broad"]),
        }
        got = listed(words, index=episodes(E_193, SHOWS_193))
        found[key] = [(e["on"], e["minutes"], e["title"]) for e in got]
    assert found == {
        "Q1": [
            ("title", 11, "Episode 38: Mucormycosis"),  # 11 min: under the old floor
            ("broad", 69, "#121 Moulds: Mucorales"),  # titled by the order, not the disease
        ],
        "Q2": [
            ("title", 9, "REBEL Core Cast 122.0 - Neutropenic Fever"),  # 9 min
            ("title", 150, "Febrile neutropenia: the long version"),  # no length is too long
            ("broad", 45, "#185 Neutropenia: 5 Pearls"),  # titled by the parent condition
        ],
    }
    # every show of the four is on the shipped list with its Spotify show and its feed
    with open(SHOWS, encoding="utf-8") as f:
        shipped = {s["name"]: s for s in json.load(f)["shows"]}
    for name, _, _ in SHOWS_193:
        assert shipped[name]["spotify"].startswith("https://open.spotify.com/show/"), name
        assert shipped[name]["feed"].startswith("http"), name


# ---------------------------------------------------------------- a chosen episode's notes


def test_a_chosen_episode_comes_with_more_of_its_notes_than_the_shortlist_shows(graded):
    """An episode's description named its real subject 474 characters in, past the 220 a shortlist
    shows, and its line in the feedback was written from the shortlist (2026-12-24)."""
    header, rows = index()
    rows[2][7] = "word " * 80 + "sprocket disease " + "word " * 100
    write_index(graded.p(cme.LISTEN_INDEX_FILE), header, rows)
    graded.write("kit_case.md", KIT)
    listed = match(graded, "--focus", "case: Communicable")["shortlists"][0]["episodes"]
    (n,) = [e["n"] for e in listed if e["title"] == rows[2][3]]
    assert "sprocket" not in listed[n - 1]["about"] and "notes" not in listed[n - 1]
    (pick,) = match(graded, "--pick", "case.1=%d" % n)["picks"]
    assert "sprocket disease" in pick["notes"] and len(pick["notes"]) == cme.LISTEN_NOTES + 1
    (kept,) = graded.read_json(cme.LISTEN_PICKS_FILE)["picks"]
    assert "notes" not in kept and "about" not in kept  # nor in the ledger, which `save` fills
