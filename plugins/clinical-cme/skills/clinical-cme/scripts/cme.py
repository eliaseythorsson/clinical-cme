#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates) is CC BY-NC 4.0: LICENSE.md.
"""clinical-cme v8.1.0 state engine (standard library only, Python 3.8+).

The learner's scheduling memory is ONE JSON document, the ledger (state.json); each round also
has a session document, and the page file (data/page.json) holds exactly what the learner's
page may show. This script never talks
to a store or to any assistant tool: the assistant reads the learner's store into a local folder
(the store copy; see references/store.md), opens a work folder on it, and from then on every
command takes only that work folder, `--work W`.

Every command that writes puts its files into the publish set, W/publish/ (store paths:
data/state.json, data/sessions/…), and prints the whole set as `files` ({"as": store path,
"path": local file}, in write order, the ledger last) with `publish`, the path of its manifest
W/publish.json ({"version": the store version read, "files": […]}). The assistant publishes
whatever the set lists; it is cumulative, so a failed publish is covered by the next one.

A job is one work folder. The commands, what each takes and prints, and the files of the work
folder are tabled once, in COMMANDS, MAINTENANCE_COMMANDS and WORK_FILES below: the repo's
`maintain.py command-table` and `maintain.py file-table` print them as references/state_schema.md
(§6, §6.1) holds them. A round in short: start → present → answer (which writes the grading form,
round.json) → save → answer --part reflection (the reflection form) → close.

The learner's date: `open`, `start` and `init` fix the job's date, from `--today YYYY-MM-DD`
(before the command; the learner's local date), else profile.utc_offset, else UTC, and note it in
work.json; every later command of the job reads it there (a `--today` given to it still wins).
"""

# Module map: the sections of this file, in order (each opens with a `# ----…` line of its
# title), and after `->` the commands whose handlers (`cmd_<name>`) it holds: a command's handler
# sits in the section it belongs to. `main`, last, builds the parser and dispatches. The
# maintainer's tools (the pasted tables, blueprint-md, central-checks) are not here: they are the
# repo's maintain.py. tests/test_module_map.py keeps this map and the file in step.
#
#   utilities
#   usage: full or economy (issue #93, ADR 0015)
#   blueprint
#   scheduling
#   sub-topics (issue #81)
#   status
#   the engine stamp and the ledger format (issues #83, #136)
#   the ledger's shape and the load step (issue #83)
#   plan
#   themed blocks (ADR 0003)
#   the plan of a round (issue #85: in three parts)
#   record
#   a round in the ledger: record, amend, undo
#   position notes (issue #75)
#   what the learner sets themselves -> override
#   stats -> stats
#   review, position, snooze, settings, theme -> review, position, snooze, settings, theme
#   a mapping onto a two-level blueprint (issue #81) -> apply-mapping
#   init, blueprint export, validate -> init, blueprint-export, validate
#   store layout, fast path
#   the page file
#   open and start: the neutral status and the first message -> open, start
#   guideline tags (issue #90) -> tag-checks
#   prepared round (drafted ahead) -> prepare, finish-prepare, present
#   the round's text: present blocks, part A, its extras, the page upgrade
#   structured keys
#   the command and file tables
#   the lint of a written round -> keys
#   cards (rule 13; issue #102, ADR 0017)
#   cards the learner asks for (#109) -> request-card
#   the deck (#104, ADR 0017)
#   reviews feed back (#106, ADR 0017)
#   changed sources (#108, ADR 0017)
#   cards from past rounds (#110) -> backfill, finish-backfill
#   the work folder
#   the commit step (issue #85)
#   the store: recognise, publish, rebase (issue #57) -> publish
#   the round's clock (issue #47) -> sent
#   the grading and reflection forms
#   the draft: prepared text by the marks -> draft
#   the round's commands: answer, save, close -> answer, save, close
#   testing mode: verify, testing-note -> verify, testing-note
#   log documents: addendum, review-doc; rebuild-page, import -> addendum, rebuild-page, import, review-doc
#   the round's turns (scripts/turn.py) -> turn
#   main
import argparse
import base64
import contextlib
import copy
import csv
import hashlib
import datetime as dt
import io
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
import zlib

SCHEMA = 4
SKILL_VERSION = "8.1.0"
PAGE_VERSION = "5.8.2"  # templates/page.html carries <meta name="cme-page-version" content="5.8.2">

DEFAULT_CONFIG = {
    # The mix a new learner starts with: one focused question and the case, about 35 minutes
    # (MINUTES_PER). MCQs are the learner's choice (onboarding.md §2).
    "session_minutes": 35,
    "mcqs": 0,
    "focused": 1,  # focused questions per round (mini-case, one free-text question)
    "case": True,
    "round_set_at": None,  # when the round mix (mcqs/focused/case) was last set; see apply_prefs
    "case_format": "unfolding",  # unfolding | discriminate | alternate
    "feedback_depth": "detailed",  # standard | detailed
    "evidence_ladder": True,  # feedback goes further behind the recommendation the more often a
    # topic is answered well (EVIDENCE_DEPTHS)
    "target_sessions_per_week": 3,
    "review_interval_days": 42,
    "intervals_days": [1, 3, 7, 16, 35, 90],
    "new_topics_per_round": 1,
    "lab_units": "SI",
    "blood_gas_units": "mmHg",
    "guideline_region": "International",  # free text; asked at setup: whose guidelines items are written and graded
    # against. International: the major European and US societies, differences
    # flagged (standards.md rule 2); a skipped answer reads as it (issue #56)
    "guideline_sweeps": "custom",  # which guideline tags this install sweeps for newer editions (issue #91):
    # custom: only those the shipped central records do not cover; all; off
    "item_order": "mcqs_first",  # mcqs_first: questions -> their feedback -> case -> its feedback
    "helpers": True,  # helper agents where the app has them: an author drafts the items, a
    # checker verifies the evidence; the conversation grades
    "prepare_ahead": True,  # draft the whole next round after each close
    "prepare_task": False,  # a scheduled task also prepares the round when none is ready
    "testing": False,  # testing mode: feedback check + store check at the end of each round
    "show_coding": True,
    "reminders": False,
    "listening": True,  # one podcast episode per topic at the end of a round (issue #50)
    "figures": True,  # links to real figures of the visual findings the feedback teaches
    # (issue #95, ADR 0016): links only, never an image in an item
    # the extras (issue #113, EXTRAS): each on unless the learner (or their usage preset) turns it off
    "flashcards": True,  # the author writes cards for the facts each item touches (rule 13)
    "under_the_hood": True,  # one Under the hood note per round (rule 8)
    "basis_questions": True,  # about one round in five, a basis question (rule 14)
    "extras_set_at": None,  # when an extra was last set (setup, a chat, the page): see apply_prefs
    "usage": "full",  # how much of the learner's Claude usage rounds take (issue #93, ADR 0015):
    # full | economy (USAGE_PRESETS); read through effective_config
    "usage_set_at": None,  # when `usage` was last set (setup, a chat, the page): see apply_prefs
    "set_by_learner": [],  # the settings a usage preset decides that the learner set themselves:
    # those keep their own value whatever the preset (PRESET_KEYS)
    "resource_preferences": {"free_only": False, "formats": ["guidelines", "review articles"]},
}
DEFAULT_PROFILE = {
    "display_name": None,
    "specialty": "Internal/hospital medicine",
    "subspecialty": None,
    # Where you are / where you're aiming: the learner's own paragraphs, which the author pitches
    # to (standards.md rule 4), and when each was last written (setup, a chat, or the page).
    "journey": "",
    "journey_set_at": None,
    "aim": "",
    "aim_set_at": None,
    # Display only, derived by the assistant from the paragraphs; None: not derived yet.
    "journey_label": None,
    "aim_tags": None,
    "practice_setting": [],
    "goals": [],
    "strengths": [],
    "weaknesses": [],
    "domain_self_ratings": {},
    "domain_emphasis": {},
    "notes": "",
    "onboarded_at": None,
    "podcast_sources": None,  # {"trusted": [shows], "avoid": [shows]}; None until the learner was asked
    "utc_offset": None,  # hours from UTC (-8, 5.5): the fallback for the learner's date when the
    # assistant does not pass it (issue #84); None: UTC
}
# The two open questions, word for word the same at setup (onboarding.md §2) and on the page.
JOURNEY_QUESTION = (
    "In a few sentences, describe where you are in your training or career and how you'd "
    "rate your own knowledge and clinical skills: for example your stage, your specialty, "
    "how independently you work, and what kinds of decisions you're comfortable making."
)
AIM_QUESTION = (
    "What do you want these rounds to help you achieve? For example an exam you're preparing "
    "for, the level you want to reach, where you want to be stronger, or anything else."
)
STAGE_LABELS = ("medical student", "intern", "resident", "fellow", "attending", "senior attending")
AIM_TAGS = (
    "exam",
    "independent practice",
    "specialist-level decisions outside own specialty",
    "keep up to date",
    "teach",
)
PARAGRAPHS = (
    ("journey", "journey_label", "where you are"),
    ("aim", "aim_tags", "where you're aiming"),
)
PARAGRAPH_MAX = 4000  # characters kept of a paragraph
# Settings that cannot change what a round contains (its plan, its items, its keys, its feedback
# notes): changing only these keeps the round prepared ahead. Every other setting, including one
# this list has never heard of, sets it aside. `round_set_at` is here because it only dates the
# mix: the mix itself (mcqs, focused, case) is not. See state_schema.md §8. `flashcards` is here
# because a round's cards only add to it: a round prepared with them keeps them sealed when the
# learner turns them off (`save` releases none), and one prepared without them has none (issue #113).
CONTENT_NEUTRAL_CONFIG = (
    "testing",
    "reminders",
    "prepare_task",
    "prepare_ahead",
    "helpers",
    "show_coding",
    "target_sessions_per_week",
    "review_interval_days",
    "round_set_at",
    "guideline_sweeps",
    "usage_set_at",
    "set_by_learner",
    "flashcards",
    "extras_set_at",
)
# The labels are display only (never used to write an item), and the `_set_at` stamps only date
# the paragraphs: the paragraphs themselves are not here.
CONTENT_NEUTRAL_PROFILE = (
    "display_name",
    "onboarded_at",
    "journey_label",
    "aim_tags",
    "journey_set_at",
    "aim_set_at",
    "utc_offset",
)
# Listening (issue #50; references/standards_listening.md, rule 8): a pick is one Spotify episode of
# 15 to 90 minutes; a kit keeps three candidates per topic.
SPOTIFY_EPISODE_RE = re.compile(r"^https://open\.spotify\.com/episode/[A-Za-z0-9]{22}$")
LISTEN_MINUTES = (15, 90)
LISTEN_CANDIDATES = 3
LISTEN_SOURCES = ("kit", "search")
# Further reading (issue #51; references/feedback_guide.md §2 E): at most two pointers a round,
# each an http(s) link to the document with the section to read.
READING_MAX = 2
READING_LINK_RE = re.compile(r"^https?://[^\s/]+\.[^\s]+$")
# Figures (issue #95, ADR 0016; references/standards_kits.md, rule 8's Figures section): a link to a
# real figure of a visual finding that is a rubric element or the decisive datum of a short
# question, never an image shown in an item. Caps per usage mode: `prepared`, the findings the
# author may name for a round; `round`, the figures a round's feedback may give in all (None: the
# prepared ones plus any the examiner finds for a gap the answer showed, ADR 0016).
FIGURE_CAPS = {"full": {"prepared": 3, "round": None}, "economy": {"prepared": 1, "round": 1}}
FIGURE_FOUND = ("kit", "search")  # prepared with the round; found by the examiner after the answers
FIGURE_SIGN_IN = "(sign-in)"  # marks a source that is only a fallback: the page needs a sign-in
SELF_RATING_FACTOR = {1: 1.6, 2: 1.3, 3: 1.0, 4: 0.8, 5: 0.6}
MIN_RETURN_DAYS = 3  # no tested topic and no open gap comes back sooner than this (ADR 0003)
# Drill-down limit (ADR 0003): no topic is in more than this many rounds in a row, and a topic
# missed again once its drill-down is used up waits at least the pause before it comes back. A
# theme topic seen in this many rounds of the block waits the pause after each further round on
# it (issue #79).
DRILLDOWN_MAX_ROUNDS = 2
DRILLDOWN_PAUSE_DAYS = 7
DRILLDOWN_BLOCK_ROUNDS = 2
# Themed blocks (ADR 0003): a run of rounds on one domain. Shares are of a round's short questions,
# in percent; the case is always on the theme.
BLOCK_LENGTH = 12
BLOCK_SHARES = (("theme", 60), ("repeat", 25), ("wildcard", 15))
# A large backlog (issue #79): while this many topics are overdue, repeats take 40%, the extra
# from the theme's share; the wildcard keeps its 15%. Same order of shares as BLOCK_SHARES.
BACKLOG_OVERDUE = 6
BACKLOG_SHARES = (("theme", 45), ("repeat", 40), ("wildcard", 15))
# Any area can be a theme (issue #80): one with fewer than SHORT_BLOCK_TOPICS blueprint topics gets
# a short block of SHORT_BLOCK_ROUNDS rounds per topic (three topics, six rounds).
SHORT_BLOCK_TOPICS = 4
SHORT_BLOCK_ROUNDS = 2
# The measured weakness of an area in the theme proposal (issue #80): (mean current mastery of its
# tested topics, factor), linear between the points and clamped outside them. Nothing tested: 1.0.
THEME_MASTERY_FACTOR = ((2.5, 1.5), (3.5, 1.0), (4.5, 0.7))
THEME_REST_BLOCKS = (
    4  # a domain's pull as the next theme recovers over this many blocks after its own
)
# Evidence depth (evidence_depth.md): how far behind the recommendation the feedback on an
# item goes when it is answered well. Earned per topic, and per aspect for a focused question:
# (name, answered well this many times in a row before this round). An item that is missed, or
# written on an open gap, is taught at the first depth whatever the topic had reached.
EVIDENCE_DEPTHS = (("guidance", 0), ("studies", 1), ("design", 2), ("frontier", 4))
CONFIDENCE_LEVELS = ("sure", "unsure", "guess")
CONF_PROB = {"sure": 0.9, "unsure": 0.6, "guess": 0.3}
MIN_SESSIONS_FOR_REVIEW = 3
REVIEW_GRACE_DAYS = 21
ART_MAX = {"DG": 2, "PR": 2, "DDX": 2, "TEST": 2, "META": 1, "MGMT": 2}
ART_LABELS = {
    "DG": "hypothesis-directed data gathering",
    "PR": "problem representation",
    "DDX": "prioritised differential",
    "TEST": "high-value testing",
    "META": "metacognition",
    "MGMT": "management and disposition (extension)",
}
IDEA_MAX = {"I": 4, "D": 2, "E": 2, "A": 2}
ERROR_CATEGORIES = ("knowledge", "data_gathering", "synthesis", "slip", "unclassified")
KNOWLEDGE_TYPES = ("missing", "outdated", "misapplied", "numeric")
SEVERITIES = ("minor", "important", "critical")
BIASES = (
    "anchoring",
    "premature_closure",
    "confirmation",
    "availability",
    "base_rate_neglect",
    "representativeness",
    "search_satisficing",
    "framing",
    "overconfidence",
    "omission",
    "commission",
    "unpacking_failure",
)
DRILL_RESULTS = ("avoided", "partial", "fell_for")
DISPUTE_OUTCOMES = ("learner_right", "both_defensible", "upheld")
# A score the learner set themselves ("record it as 4") is not a dispute: the examiner did not
# change its grading. `learner_override` is what rounds recorded by hand before 5.0 used.
LEARNER_SET = "learner_set"
LEARNER_SET_OUTCOMES = (LEARNER_SET, "learner_override")
# The learner's stop (issue #75): "I know this, stop bringing it back". It sets the learner's
# score (this one when they name none), closes the topic's gaps and schedules the topic at the
# longest interval. A position note kept with it lapses when no progress review has confirmed
# it for this many days.
STOP_SCORE = 5
POSITION_LAPSE_DAYS = 182
ITEM_TYPES = ("case", "essay", "mcq", "focused")  # "essay" = the name older ledgers use for a case
FOCUSED_ASPECTS = (
    "diagnosis",
    "interpretation",
    "testing",
    "management",
    "disposition",
    "prevention",
    "prognosis",
)
# Drills that can be built into a mini-case (used only when the round has no full case).
FOCUSED_DRILLS_EXCLUDED = ("bias:anchoring", "bias:search_satisficing", "art:PR", "art:DDX")
ROUND_LIMITS = {"mcqs": (0, 10), "focused": (0, 6)}
# Rough minutes per item, answering plus reading its feedback: the plan's estimate and the one
# the page shows (round_minutes). A one-step case ("discriminate") is shorter than an unfolding one.
MINUTES_PER = {"mcq": 5, "focused": 10, "unfolding": 25, "discriminate": 15}
# Measured time (issue #47). A round is timed from the stamps the engine sets as the round goes
# (round_timing); a stretch without any step longer than IDLE_GAP_MINUTES counts for that long
# and the rest is cut. The estimates move from MINUTES_PER to the learner's own pace over
# PACE_FULL_ROUNDS timed rounds; the hint appears from HINT_MIN_ROUNDS.
IDLE_GAP_MINUTES = 15
PACE_FULL_ROUNDS = 10
HINT_MIN_ROUNDS = 5
TIMED_MIN_MINUTES = 3  # below this the stamps were not set as the round went: not a timed round
PACE_LIMITS = (0.25, 4.0)  # a round's minutes against the defaults for its mix, kept within reason
READING_WPM = 200  # reading the short questions' feedback, when the case came in the same message
LEGACY_MINUTES_CAP = (
    180  # what older versions capped a whole session at: such a value is no measurement
)
GENERIC_WORDS = {
    "acute",
    "chronic",
    "disease",
    "disorder",
    "disorders",
    "management",
    "issues",
    "inpatient",
    "outpatient",
    "basics",
    "common",
    "general",
    "emergencies",
    "emergency",
    "workup",
    "assessment",
    "syndrome",
    "therapy",
    "treatment",
    "approach",
    "patient",
    "care",
    "complications",
    "severe",
    "infection",
    "infections",
    "including",
    "related",
    "selection",
    "control",
    "medical",
    "hospital",
}

# Caps that keep the state small (it is read and written whole every session).
PREPARED_MAX_AGE_DAYS = 30
CAP_SESSIONS = 50  # current-period sessions kept in full
CAP_PREVIOUS = 60  # older sessions kept in compact form
CAP_HISTORY = 8  # per-topic history rows
CAP_RESOLVED = 40
CAP_REVIEWS = 6
CAP_BLOCKS = 24  # finished blocks kept (theme, dates, rounds)
CAP_ERRATA = 40
CLIP_GAP = 400
CLIP_ELEMENT = 220
CLIP_EVIDENCE = 140


# ---------------------------------------------------------------- utilities


class CmeError(Exception):
    """An error the learner or assistant can act on. Raised anywhere in the engine; only main()
    turns it into the printed {"ok": false, "error": …} line and the exit code."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.msg = msg
        self.code = code


def die(msg, code=2):
    raise CmeError(msg, code)


def parse_date(s):
    if not s:
        return None
    if isinstance(s, dt.date):
        return s
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def iso(d):
    return d.isoformat() if d else None


# The learner's date (issue #84). A job's date is fixed once, when the job is opened (`open`,
# `start`, `init`), and noted in work.json (`started`); every later command of the job reads it,
# so a job that crosses midnight dates its start and its save the same. When the job is opened
# the date is the learner's local date the assistant passes (`--today`), else the date at the
# learner's UTC offset (`--utc-offset`, else profile.utc_offset, hours; Python 3.8 has no time
# zones) at `--at` or now, else (`start` in an open job) the job's date, else the sandbox's date
# (UTC), as before. `open` and `start` record a `--utc-offset` that differs from the profile's
# (a content-free change), so unattended jobs later (overnight preparation) date by it. A
# `--today` given to a later command still wins (tests, a step filed late).
UTC_OFFSET_RANGE = (-12, 14)


def given_today(args):
    """The date given with --today, else None."""
    t = getattr(args, "today", None)
    if not t:
        return None
    d = parse_date(t)
    if not d:
        die("--today must be YYYY-MM-DD")
    return d


def utc_offset(value, where="profile.utc_offset"):
    """A UTC offset in hours (a finite whole or decimal number, -12 to 14; a whole number is kept
    as an int), or None. Dies on anything else."""
    if value is None:
        return None
    lo, hi = UTC_OFFSET_RANGE
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not lo <= value <= hi
    ):
        die(
            "%s must be the learner's offset from UTC in hours, a number from %d to %d (Reykjavik 0, "
            "Los Angeles -8, New York -5, Berlin 1, Delhi 5.5), or null" % (where, lo, hi)
        )
    return int(value) if value == int(value) else value


def given_offset(args):
    """The UTC offset given with --utc-offset (hours), else None."""
    v = getattr(args, "utc_offset", None)
    if v is None:
        return None
    try:
        v = float(v)
    except ValueError:
        v = None
    return utc_offset(v, "--utc-offset") if v is not None else utc_offset("x", "--utc-offset")


def given_at(args):
    """The time given with --at, checked before anything is written; None when not given."""
    v = getattr(args, "at", None)
    if v is None:
        return None
    t = parse_stamp(v)
    if not t:
        die("--at must be an ISO time such as 2026-11-26T08:15:00Z, not %r" % v)
    return t


def learner_today(profile, at=None, offset=None):
    """The learner's date at the time `at` (an aware datetime; now when None), at the UTC offset
    `offset`, else the profile's. None when there is neither an offset nor a time: the caller
    falls back to the job's date or the sandbox's date, as the engine has always read it."""
    off = offset if offset is not None else (profile or {}).get("utc_offset")
    if isinstance(off, bool) or not isinstance(off, (int, float)) or not math.isfinite(off):
        off = None
    if off is None and at is None:
        return None
    t = at or dt.datetime.now(dt.timezone.utc)
    return (t.astimezone(dt.timezone.utc) + dt.timedelta(hours=off or 0)).date()


def note_utc_offset(st, offset):
    """Record a UTC offset the assistant passed when it differs from the profile's: a change
    that cannot alter what a round contains (NEUTRAL: the prepared round stands). True when
    recorded, and the caller writes the ledger. Nothing is recorded in a ledger a newer engine wrote."""
    if offset is None or newer_engine(st) or st["profile"].get("utc_offset") == offset:
        return False
    st["profile"]["utc_offset"] = offset
    return True


def job_date(work):
    """The date of the job open in the work folder `work`, or None."""
    if not work or not os.path.isfile(os.path.join(work, WORK_FILE)):
        return None
    try:
        info = load_json(os.path.join(work, WORK_FILE))
    except CmeError:
        return None
    return parse_date(info.get("started")) if isinstance(info, dict) else None


def today_from(args):
    """The date a command works with: --today, else the date of the job open in its work folder,
    else the sandbox's date."""
    return given_today(args) or job_date(getattr(args, "work", None)) or dt.date.today()


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        die("file not found: %s" % path)
    except json.JSONDecodeError as e:
        die("invalid JSON in %s: %s" % (path, e))


def load_json_arg(value):
    if value is None:
        return None
    v = value.strip()
    if v.startswith("{") or v.startswith("["):
        try:
            return json.loads(v)
        except json.JSONDecodeError as e:
            die("invalid inline JSON: %s" % e)
    return load_json(value)


def save_json(obj, path):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".cme-", dir=d)
    try:  # written beside the file, then moved over it: an interrupted write leaves `path` as it was
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return os.path.getsize(path)


def clip(text, n):
    text = str(text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def round_half(x):
    return round(float(x) * 2) / 2.0


def id_num(v):
    m = re.search(r"(\d+)", str(v or ""))
    return int(m.group(1)) if m else 0


def domain_of(tid):
    return re.split(r"[-.]", str(tid), maxsplit=1)[0].upper()


def is_case(it):
    return (it or {}).get("type") in ("case", "essay")


def now_ts():
    return (
        dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )


def check_round_mix(cfg):
    """Validate mcqs / focused / case in a config (after a change). Dies with a plain message."""
    for k, (lo, hi) in ROUND_LIMITS.items():
        try:
            v = int(cfg[k] or 0)  # a change may give null
        except (TypeError, ValueError):
            die("%s must be a whole number" % k)
        if not lo <= v <= hi:
            die("%s must be between %d and %d" % (k, lo, hi))
        cfg[k] = v
    if not isinstance(cfg["case"], bool):
        die("case must be true or false")
    if not cfg["mcqs"] and not cfg["focused"] and not cfg["case"]:
        die("a round needs at least one item: MCQs, focused questions or the case")


def parse_stamp(v):
    """An ISO time as written by the page (`...Z`, with milliseconds) or by now_ts(), as an aware
    datetime; None when it is not one."""
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        t = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def mix_text(counts):
    """A round mix in words: "3 MCQs + 1 focused question + the case"."""
    c = counts or {}
    m, f = int(c.get("mcqs") or 0), int(c.get("focused") or 0)
    parts = []
    if m:
        parts.append("%d MCQ%s" % (m, "" if m == 1 else "s"))
    if f:
        parts.append("%d focused question%s" % (f, "" if f == 1 else "s"))
    if c.get("case"):
        parts.append(
            "the case"
            + (
                " every other round"
                if c.get("case_every") == 2
                else " every %d rounds" % c["case_every"]
                if (c.get("case_every") or 1) > 2
                else ""
            )
        )
    return " + ".join(parts) or "no items"


def apply_prefs(state, prefs, warnings=None):
    """Apply what the learner set on their page (database document cme/prefs): the round mix
    and the two paragraphs, where you are and where you're aiming.

    prefs = {"round": {"mcqs": 2, "focused": 1, "case": true}, "base": <config.round_set_at the
    page saw>, "updated": "<ISO time of the change>",
    "journey": {"text": "…", "updated": "<ISO time>"}, "aim": {"text": "…", "updated": "<ISO time>"}};
    every part is optional. The learner's latest explicit choice wins. The mix:
    - `base` equals the ledger's round_set_at: nothing changed the mix since the page saw it, so
      the page's mix is applied;
    - `updated` equals round_set_at: this document was applied before, nothing to do;
    - otherwise the mix was set elsewhere (in a chat, or by an earlier page document) after the
      page loaded: the document is applied only if its `updated` is later than round_set_at,
      and an older one is ignored.
    Applying sets round_set_at to `updated`, so a document is applied once. A paragraph
    (apply_paragraphs) goes by its own `updated` in the same way. An invalid page setting is
    ignored with a warning, never fatal. Returns the changes applied: the mix settings that
    changed, and "journey" / "aim": "updated" for a new paragraph."""
    if not prefs:
        return {}
    warnings = warnings if warnings is not None else []
    if not isinstance(prefs, dict):
        warnings.append("page settings ignored: expected {round: {...}, base, updated}")
        return {}
    paragraphs = apply_paragraphs(state, prefs, warnings)
    paragraphs.update(apply_usage_pref(state, prefs, warnings))
    paragraphs.update(apply_extras_pref(state, prefs, warnings))
    if "round" not in prefs and any(
        k in prefs for k in [p for p, _, _ in PARAGRAPHS] + ["usage", "extras"]
    ):
        return paragraphs  # a document that holds paragraphs, the usage or the extras only
    if not isinstance(prefs.get("round"), dict) or not prefs.get("updated"):
        warnings.append("page settings ignored: expected {round: {...}, base, updated}")
        return paragraphs
    cfg = state["config"]
    set_at = cfg["round_set_at"]
    if prefs.get("base") != set_at:
        if str(prefs["updated"]) == set_at:
            return paragraphs  # applied before
        mine, theirs = parse_stamp(str(prefs["updated"])), parse_stamp(set_at)
        if set_at is not None and not (mine and theirs and mine > theirs):
            return paragraphs  # overtaken by a later change in a chat
    shown = mix_in_force(
        state
    )  # the mix the page showed: the usage preset's, where the learner has none
    trial = {k: shown[k] for k in ("mcqs", "focused", "case")}
    for k in ("mcqs", "focused", "case"):
        if k in prefs["round"]:
            trial[k] = prefs["round"][k]
    try:
        trial["mcqs"] = int(trial["mcqs"])
        trial["focused"] = int(trial["focused"])
        trial["case"] = bool(trial["case"]) if trial["case"] in (True, False, 0, 1) else None
        ok = (
            trial["case"] is not None
            and all(ROUND_LIMITS[k][0] <= trial[k] <= ROUND_LIMITS[k][1] for k in ROUND_LIMITS)
            and (trial["mcqs"] or trial["focused"] or trial["case"])
        )
    except (TypeError, ValueError):
        ok = False
    if not ok:
        warnings.append("page settings ignored: invalid round mix %s" % json.dumps(prefs["round"]))
        return paragraphs
    changes = {k: v for k, v in trial.items() if shown[k] != v}
    cfg.update(trial)
    note_set_by_learner(cfg, trial)  # a mix saved on the page is the learner's own (issue #93)
    cfg["round_set_at"] = str(prefs["updated"])
    changes.update(paragraphs)
    return changes or {"unchanged": True}


def apply_usage_pref(state, prefs, warnings):
    """The usage the learner chose on their page (issue #93): prefs["usage"] = {"value": "full" or
    "economy", "updated": "<ISO time>"}. Applied when its `updated` is later than
    config.usage_set_at (or that was never set), so it is applied once and a later change made in
    a chat wins. Returns {"usage": <value>} when it changed the setting."""
    doc = prefs.get("usage")
    if doc is None:
        return {}
    value = doc.get("value") if isinstance(doc, dict) else None
    stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
    if value not in USAGE_MODES or not stamp:
        warnings.append(
            "page settings ignored: usage needs {value: %s, updated}" % " or ".join(USAGE_MODES)
        )
        return {}
    cfg = state["config"]
    set_at = cfg.get("usage_set_at")
    theirs = parse_stamp(set_at)
    if set_at is not None and not (theirs and stamp > theirs):
        return {}  # applied before, or overtaken by a later change in a chat
    cfg["usage_set_at"] = str(doc["updated"])
    if usage_mode(cfg) == value:
        return {}
    cfg["usage"] = value
    return {"usage": value}


def apply_extras_pref(state, prefs, warnings):
    """The extras the learner switched on their page (issue #113): prefs["extras"] = {"flashcards":
    true/false, "listening": …, "under_the_hood": …, "basis_questions": …, "updated": "<ISO time>"},
    any of the four (none: the page was set back to the settings as they stand, which overrides an
    earlier page document). Applied once, like the usage: when its `updated` is later than
    config.extras_set_at (or that was never set), so a later change made in a chat wins. Only an
    extra whose value differs from the one in effect (the usage preset's, where the learner set
    none) is applied, and it becomes the learner's own (set_by_learner): saving the page as it
    showed takes nothing away from the preset. Returns {extra: value} for those it changed."""
    doc = prefs.get("extras")
    if doc is None:
        return {}
    stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
    given = {k: v for k, v in doc.items() if k in EXTRAS} if isinstance(doc, dict) else {}
    if not stamp or any(not isinstance(v, bool) for v in given.values()):
        warnings.append(
            "page settings ignored: extras needs {%s: true or false, updated}" % ", ".join(EXTRAS)
        )
        return {}
    cfg = state["config"]
    set_at = cfg.get("extras_set_at")
    theirs = parse_stamp(set_at)
    if set_at is not None and not (theirs and stamp > theirs):
        return {}  # applied before, or overtaken by a later change in a chat
    cfg["extras_set_at"] = str(doc["updated"])
    shown = extras_status(state)
    changes = {k: v for k, v in given.items() if shown[k] != v}
    cfg.update(changes)
    note_set_by_learner(cfg, changes)
    return changes


def apply_paragraphs(state, prefs, warnings):
    """The paragraphs the learner wrote on their page ("Update" under where you are / where
    you're aiming): prefs["journey"] / prefs["aim"] = {"text": "…", "updated": "<ISO time>"}.
    One is applied when its `updated` is later than the time the ledger's paragraph was last
    written (profile.journey_set_at / aim_set_at; none: never dated), so it is applied once and
    a later change made in a chat wins. Applying keeps the learner's words as they are, dates
    the paragraph and clears its label for the assistant to derive again. Returns
    {"journey": "updated", …} for those applied."""
    prof = state.setdefault("profile", {})
    done = {}
    for key, label, name in PARAGRAPHS:
        doc = prefs.get(key)
        if doc is None:
            continue
        text = doc.get("text") if isinstance(doc, dict) else None
        stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
        if not isinstance(text, str) or not text.strip() or not stamp:
            warnings.append("page settings ignored: %s needs {text, updated} (%s)" % (key, name))
            continue
        set_at = prof.get(key + "_set_at")
        theirs = parse_stamp(set_at)
        if set_at is not None and not (theirs and stamp > theirs):
            continue  # applied before, or overtaken by a later change in a chat
        text = text.strip()[:PARAGRAPH_MAX]
        prof[key + "_set_at"] = str(doc["updated"])
        if text != (prof.get(key) or "").strip():
            prof[key] = text
            prof[label] = None
            done[key] = "updated"
    return done


def paragraphs_changed(changes):
    """The paragraphs among the changes apply_prefs returned, in the learner's terms."""
    return [name for key, _, name in PARAGRAPHS if key in (changes or {})]


def page_rewrites(changes):
    """What a page setting changed that a round prepared before it was not written for: the
    paragraphs (what the author pitches to), the usage (who writes the items and how far they
    are checked, issue #93) and an extra that changes what the kits hold (issue #113; not the
    flashcards, CONTENT_NEUTRAL_CONFIG), by its name on the page. Kept in the ledger at once; the
    prepared round is set aside."""
    return (
        paragraphs_changed(changes)
        + (["usage"] if "usage" in (changes or {}) else [])
        + [EXTRAS[k] for k in EXTRAS if k in (changes or {}) and k not in CONTENT_NEUTRAL_CONFIG]
    )


def start_page_changes(changes):
    """What `start` prints of the page settings it applied: the extras as one `"extras":
    "updated"`, never by name, so that nothing `start` prints names the basis questions (rule 14;
    the switches themselves are in `settings` and `init`)."""
    out = {k: v for k, v in (changes or {}).items() if k not in EXTRAS}
    if len(out) < len(changes or {}):
        out["extras"] = "updated"
    return out


STAGE_FROM_ROLE = (  # an old `role`, read for a display label only; first match wins
    ("medical student", r"student"),
    ("intern", r"\bintern\b|foundation"),
    ("resident", r"resident|registrar|trainee|house officer"),
    ("fellow", r"fellow"),
    ("senior attending", r"senior (attending|consultant|physician|specialist)|chief|professor"),
    ("attending", r"attending|consultant|hospitalist|specialist|internist|physician"),
)


def migrate_profile(st):
    """A ledger from before the paragraphs: fold `role` and `notes` into `journey`, and `goals`
    into `aim`, where the paragraph is still empty, in the learner's own words (nothing is
    rephrased or dropped). The old fields stay as they are and are no longer read for the
    pitch. A stage label is read off `role` when that names a stage; otherwise the labels are
    left for the assistant (`labels_needed`). Changes `st` in place; a no-op afterwards."""
    prof = st.get("profile")
    if not isinstance(prof, dict):
        return st

    def words(v):
        if isinstance(v, (list, tuple)):
            return [x.strip() for x in v if isinstance(x, str) and x.strip()]
        return [v.strip()] if isinstance(v, str) and v.strip() else []

    if not words(prof.get("journey")):
        parts = words(prof.get("role")) + words(prof.get("notes"))
        if parts:
            prof["journey"] = "\n\n".join(parts)
            if not prof.get("journey_label"):
                role = " ".join(words(prof.get("role"))).lower()
                prof["journey_label"] = next(
                    (lab for lab, rx in STAGE_FROM_ROLE if role and re.search(rx, role)), None
                )
    if not words(prof.get("aim")):
        parts = words(prof.get("goals"))
        if parts:
            prof["aim"] = "\n".join(parts)
            prof.setdefault("aim_tags", None)
    return st


def canon_domain(st, d):
    """The blueprint area code `d` stands for: `d` itself, or the area that holds topics whose
    id starts with it (EMRG, merged into TOX by issue #80), else `d` unchanged."""
    bp = st.get("blueprint") or {}
    if not d or d in bp:
        return d
    return next(
        (
            a
            for a, info in bp.items()
            if any(domain_of(t) == d for t in (info or {}).get("topics") or {})
        ),
        d,
    )


def topic_domain(st, tid, bpt=None):
    """The area topic `tid` belongs to: its record's, else the blueprint's, else its id prefix."""
    t = (st.get("topics") or {}).get(tid) or {}
    if t.get("domain"):
        return t["domain"]
    return ((bpt if bpt is not None else bp_topics(st)).get(tid) or {}).get("domain") or domain_of(
        tid
    )


def migrate_domains(st):
    """One area, one code (issue #80). Areas the blueprint lists twice under one name (the
    default blueprint had "Emergencies / Toxicology" as TOX and as EMRG) become the first of
    them: its topics join it with their ids, the higher weight stands, and every place the
    ledger names the other code (ratings and emphasis, the block and the blocks, the sessions'
    blocks and items) names the first. A self-rating or emphasis given for both keeps the one
    asking for more practice (the lower rating, the higher emphasis). Then every topic record
    takes its area from the blueprint. Changes `st` in place; a no-op afterwards."""
    bp = st.get("blueprint")
    if not isinstance(bp, dict):
        return st
    first, into = {}, {}
    for d, info in bp.items():
        name = str((info if isinstance(info, dict) else {}).get("name") or d).strip().lower()
        if name in first:
            into[d] = first[name]
        else:
            first[name] = d
    for d, keep in into.items():
        info, tgt = bp.pop(d), bp[keep]
        tgt.setdefault("topics", {})
        for tid, label in (info.get("topics") or {}).items():
            tgt["topics"].setdefault(tid, label)
        for tid, group in (info.get("subtopics") or {}).items():
            tgt.setdefault("subtopics", {}).setdefault(tid, group)
        try:
            tgt["weight"] = max(float(tgt.get("weight", 0.6)), float(info.get("weight", 0.6)))
        except (TypeError, ValueError):
            pass
    prof = st.get("profile") if isinstance(st.get("profile"), dict) else {}

    def num(v):
        v = v.get("rating") if isinstance(v, dict) else v
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    for key, pick in (("domain_self_ratings", min), ("domain_emphasis", max)):
        vals = prof.get(key)
        if not isinstance(vals, dict):
            continue
        for d, keep in into.items():
            if d not in vals:
                continue
            v = vals.pop(d)
            if keep not in vals or num(vals[keep]) is None:
                vals[keep] = v
            elif num(v) is not None and pick(num(v), num(vals[keep])) == num(v) != num(vals[keep]):
                vals[keep] = v
    if into:
        blocks = [st.get("block")] + list(st.get("blocks") or [])
        for s in (st.get("sessions") or []) + (st.get("previous") or []):
            blocks.append(s.get("block") if isinstance(s, dict) else None)
            for it in (s.get("items") or []) if isinstance(s, dict) else []:
                if isinstance(it, dict) and it.get("domain") in into:
                    it["domain"] = into[it["domain"]]
        for b in blocks:
            if isinstance(b, dict):
                if b.get("theme") in into:
                    b["theme"] = into[b["theme"]]
                if isinstance(b.get("declined"), list):
                    b["declined"] = list(dict.fromkeys(into.get(x, x) for x in b["declined"]))
    bpt = bp_topics(st)
    for tid, t in (st.get("topics") or {}).items():
        d = (bpt.get(tid) or {}).get("domain")
        if isinstance(t, dict) and d and t.get("domain") != d:
            t["domain"] = d
    return st


def check_paragraphs(prof):
    """Validate the paragraphs and their labels in a profile (after a change). Dies with a plain
    message."""
    for key, _, name in PARAGRAPHS:
        v = prof.get(key)
        if v is not None and not isinstance(v, str):
            die("%s (%s) must be text: the learner's own paragraph" % (key, name))
        if isinstance(v, str) and len(v) > PARAGRAPH_MAX:
            die("%s (%s) is longer than %d characters" % (key, name, PARAGRAPH_MAX))
    label = prof.get("journey_label")
    if label is not None and label not in STAGE_LABELS:
        die("journey_label must be one of: %s (or null)" % ", ".join(STAGE_LABELS))
    tags = prof.get("aim_tags")
    if tags is not None and (not isinstance(tags, list) or any(t not in AIM_TAGS for t in tags)):
        die(
            "aim_tags must be a list of: %s (an empty list when none fits, or null)"
            % "; ".join(AIM_TAGS)
        )


def set_paragraphs(prof, was, changes):
    """After `changes` were merged into profile `prof` (which was `was`): a paragraph that got new
    words is dated now, so an older page setting no longer applies, and loses its label unless
    the same change gives one."""
    for key, label, _ in PARAGRAPHS:
        if key in changes and (prof.get(key) or "") != (was.get(key) or ""):
            if key + "_set_at" not in changes:
                prof[key + "_set_at"] = now_ts()
            if label not in changes:
                prof[label] = None


def labels_needed(st):
    """What the assistant still has to derive for display: for each paragraph that has words and
    no label yet, the paragraph and the labels to choose from. None when nothing is needed."""
    prof = st["profile"]
    out = {}
    for key, label, name in PARAGRAPHS:
        if isinstance(prof[key], str) and prof[key].strip() and prof[label] is None:
            out[label] = {
                "from": prof[key],
                "paragraph": name,
                "choose": ("one of" if key == "journey" else "any of"),
                "labels": list(STAGE_LABELS if key == "journey" else AIM_TAGS),
            }
    return out or None


def content_gen(st):
    """The ledger generation a prepared round is tied to: that of the last change that could
    alter what a round contains. `gen` itself counts every write; `content_gen` is kept in the
    ledger only while the two differ (after a content-neutral change), so a ledger without it
    needs no migration."""
    g = st.get("content_gen")
    return int(g) if g is not None else st.get("gen")


def bump_gen(st, content=True):
    """Count one more write of the ledger. `content=False`: a change that cannot alter what a
    round contains (CONTENT_NEUTRAL_*, postponing a review); the generation a prepared round
    is tied to stays where it was."""
    was = content_gen(st)
    st["gen"] = int(st.get("gen") or 0) + 1
    if content:
        st.pop("content_gen", None)
    else:
        st["content_gen"] = int(was or 0)
    return st["gen"]


def repeat_write(st, gens):
    """A step run again in the same job (`save`, `close`) counts as the write it repeats: when
    nothing was written since its first run (`gens`: the generation before and after that run),
    the generation goes back to where the first run found it, and the bump_gen that follows gives
    the same generation again."""
    if gens and st.get("gen") == gens[1]:
        st["gen"] = gens[0]


def deep_merge(target, changes):
    for k, v in (changes or {}).items():
        if isinstance(v, dict) and isinstance(target.get(k), dict):
            deep_merge(target[k], v)
        else:
            target[k] = v


# ---------------------------------------------------------------- usage: full or economy (issue #93, ADR 0015)
#
# `config.usage` says how much of the learner's Claude usage rounds take. `full` is the engine as it
# always was. A preset (USAGE_PRESETS) decides some settings for the learner: it is resolved when the
# settings are read (effective_config), never written into the config, so the config keeps what the
# learner (or the default) set, and leaving the preset gives the settings back as they were. A setting
# the learner set themselves (`config.set_by_learner`) keeps their value whatever the preset; the round
# mix counts as one setting (MIX_KEYS: set one of them and the whole mix is theirs). What a preset
# changes beyond the settings (the author's model, how far the evidence check goes) is printed as
# `usage` by `start`, `open`, `settings` and `init`, and in the plan, for SKILL.md and the briefs.
USAGE_MODES = ("full", "economy")
MIX_KEYS = ("mcqs", "focused", "case")
USAGE_PRESETS = {
    "full": {},
    # economy: no evidence deepening, no podcast search, no guideline sweeps of the learner's own, and a
    # smaller round: 2 MCQs and 1 focused question, the case every other round (CASE_EVERY)
    "economy": {
        "evidence_ladder": False,
        "listening": False,
        "guideline_sweeps": "off",
        "mcqs": 2,
        "focused": 1,
        "case": True,
        # the extras it keeps (issue #113): flashcards at smaller caps (CARD_CAPS), Under the
        # hood and the basis questions as in Full
        "flashcards": True,
        "under_the_hood": True,
        "basis_questions": True,
    },
}
# `figures` is decided by no preset (Economy keeps them on and caps them, FIGURE_CAPS), but it is a
# usage setting all the same: what the learner sets is recorded and wins over any preset (ADR 0016).
PRESET_KEYS = (
    "mcqs",
    "focused",
    "case",
    "evidence_ladder",
    "listening",
    "guideline_sweeps",
    "figures",
    "flashcards",
    "under_the_hood",
    "basis_questions",
)
# The extras (issue #113): what a round adds to its items, each one switch, shown once at setup as a
# checklist with its cost (onboarding.md) and on the page; decided by the usage preset unless the
# learner set it (PRESET_KEYS). `listening` is the podcast picks. Each with what the learner reads.
EXTRAS = {
    "flashcards": "Flashcards",
    "listening": "Podcast picks",
    "under_the_hood": "Under the hood",
    "basis_questions": "Basis questions",
}
# per preset (ADR 0023): who writes the items (`examiner`: always the examiner's own model, the one
# the learner started the conversation in), which model checks the sources (`checker`, measured
# 2026-12-02: Sonnet safe but less complete, Opus catches nearly all), the lowest model tier the
# preset is meant for (`min_model`, tier and version: a round started below it is warned about
# first, SKILL.md; `checker` names a tier, the session starts its newest model of it) and
# what the evidence check covers (`full`: the whole verification list, evidence_check.md; `keys`:
# only the claims the keys rest on, capped, §1.1)
USAGE_WORK = {
    "full": {
        "author": "examiner",
        "checker": "opus",
        "min_model": "Claude Opus 5.5",
        "evidence": "full",
    },
    "economy": {
        "author": "examiner",
        "checker": "sonnet",
        "min_model": "Claude Sonnet 5.5",
        "evidence": "keys",
    },
}
CASE_EVERY = {"economy": 2}  # the preset's mix has the case every Nth round (case_in_turn)
# Flashcards (issue #102, ADR 0017): the most cards the author may write per item, by the item's
# type and the usage mode (issue #113). The one place they are set: the plan carries them to the
# author (`card_caps`), the lint and `save` enforce them. With flashcards off every cap is 0.
CARD_CAPS = {
    "full": {"mcq": 3, "focused": 6, "case": 10},
    "economy": {"mcq": 2, "focused": 3, "case": 5},
}


def card_caps(st=None):
    """The cards allowed per item, by item type, for ledger `st`: its usage mode's caps, or 0 for
    each type with flashcards off. Without a ledger, Full's."""
    if st is None:
        return dict(CARD_CAPS["full"])
    if not flashcards_on(st):
        return dict.fromkeys(CARD_CAPS["full"], 0)
    return dict(CARD_CAPS[usage_mode(st["config"])])


def caps_off(caps):
    """Do these caps say flashcards are off (every one 0)?"""
    return bool(caps) and not any(caps.values())


def usage_mode(cfg):
    """The usage mode of a config: `full` unless it names another known mode."""
    v = str(cfg.get("usage") or USAGE_MODES[0]).strip().lower()
    return v if v in USAGE_MODES else USAGE_MODES[0]


def mix_set_by_learner(cfg):
    return any(k in (cfg.get("set_by_learner") or []) for k in MIX_KEYS)


def effective_config(cfg):
    """The settings as they take effect: the config with the usage preset in place of every
    setting it decides that the learner did not set themselves, and `case_every` (1: the case in
    every round the mix has one; 2: every other round, the preset's own mix). Reads only."""
    out = dict(cfg)
    mode = usage_mode(cfg)
    mine = set(cfg.get("set_by_learner") or [])
    own_mix = mix_set_by_learner(cfg)
    preset = USAGE_PRESETS[mode]
    for k, v in preset.items():
        if own_mix if k in MIX_KEYS else k in mine:
            continue
        out[k] = v
    out["case_every"] = (
        CASE_EVERY.get(mode, 1) if any(k in preset for k in MIX_KEYS) and not own_mix else 1
    )
    return out


def usage_status(st):
    """What `start`, `open`, `settings` and `init` print as `usage`: the mode, who writes the items
    and how far the evidence check goes (SKILL.md reads both), the settings the preset decides as
    they take effect, and which of them the learner set themselves (`kept`)."""
    cfg = st["config"]
    mode = usage_mode(cfg)
    eff = effective_config(cfg)
    preset = USAGE_PRESETS[mode]
    mine = set(cfg.get("set_by_learner") or [])
    kept = sorted(
        {
            "mix" if k in MIX_KEYS else k
            for k in preset
            if (mix_set_by_learner(cfg) if k in MIX_KEYS else k in mine)
        }
    )
    return dict(
        USAGE_WORK[mode],
        mode=mode,
        evidence_ladder=bool(eff["evidence_ladder"]),
        listening=eff["listening"] is not False,
        guideline_sweeps=guideline_sweeps(st),
        figures=eff.get("figures") is not False,
        case_every=eff["case_every"],
        kept=kept,
    )


def note_set_by_learner(cfg, changes):
    """Record which settings a usage preset decides were set by the learner in `changes` (a
    settings change, setup, a page setting). `set_by_learner` given in the change replaces the
    list first (`[]`: let the preset decide them all again)."""
    if "set_by_learner" in changes:
        cfg["set_by_learner"] = [k for k in PRESET_KEYS if k in (changes["set_by_learner"] or [])]
    mine = list(cfg.get("set_by_learner") or [])
    for k in PRESET_KEYS:
        if k in changes and k not in mine:
            mine.append(k)
    cfg["set_by_learner"] = [k for k in PRESET_KEYS if k in mine]


def case_in_turn(st):
    """With the preset's case every other round (`case_every` 2): whether the next round has the
    case. It has it unless the last round recorded had one, so it goes by what was played, not by
    a count: a round stopped before its case leaves the case for the next one. Topics not played
    keep their schedule: the case slot is simply not planned."""
    every = effective_config(st["config"])["case_every"]
    if every <= 1:
        return True
    log = st["previous"] + st["sessions"]
    recent = log[-(every - 1) :] if log else []
    return not any(s.get("case") for s in recent)


def listening_on(st):
    """Listening is on unless the learner turned it off (or their usage preset does)."""
    return effective_config(st["config"])["listening"] is not False


def figures_on(st):
    """Figures are on unless the learner turned them off (no preset turns them off)."""
    return effective_config(st["config"]).get("figures") is not False


def flashcards_on(st):
    """Flashcards are on unless the learner turned them off (no preset turns them off)."""
    return effective_config(st["config"]).get("flashcards") is not False


def under_the_hood_on(st):
    return effective_config(st["config"]).get("under_the_hood") is not False


def basis_questions_on(st):
    return effective_config(st["config"]).get("basis_questions") is not False


def extras_status(st):
    """What `settings` and `init` print as `extras` (issue #113): each extra on or off as it takes
    effect, and the cards allowed per item (`card_caps`, all 0 with flashcards off). Not printed by
    `start`: the round's own output never names the basis questions (rule 14)."""
    return {
        "flashcards": flashcards_on(st),
        "card_caps": card_caps(st),
        "listening": listening_on(st),
        "under_the_hood": under_the_hood_on(st),
        "basis_questions": basis_questions_on(st),
    }


def figures_status(st):
    """What `start`, `settings` and the plan say about figures (ADR 0016): whether they are on, how
    many findings the author may name for a round (`prepared`) and how many figures the round's
    feedback may give in all (`round`; None: the prepared ones plus those the examiner finds for a
    gap the answer showed). The caps are the usage mode's (FIGURE_CAPS)."""
    return dict(FIGURE_CAPS[usage_mode(st["config"])], on=figures_on(st))


def under_the_hood_this_round(st, items, basis=None):
    """Is an Under the hood note expected in the round being planned (ADR 0017; rule 8,
    standards_kits.md)? The one place that decides it: the plan carries the answer as
    `under_the_hood`, and the lint and the draft go by the plan. `items` are the round's chosen
    items, `basis` the round's basis question (basis_question_this_round). Every round expects
    one (the author may still skip it with a `none:` line when no mechanism changes a decision)
    except a round with a basis question (#112); one whose author skips it has the note after all
    (under_the_hood_expected reads the skip). The learner's setting `under_the_hood`, resolved
    through the usage presets (ADR 0015, issue #113), turns it off."""
    return basis is None and under_the_hood_on(st)


def under_the_hood_expected(plan, kit_questions=None):
    """Does the round expect an Under the hood note? A plan that says so, or one whose basis
    question the author skipped (rule 14: `kit_questions`, the text of kit_questions.md, has the
    skip line), since that round has no basis question after all, unless the learner turned the
    notes off (the basis question's `note_if_skipped` false, issue #113). A round planned before
    the note existed has no `under_the_hood` and is linted as it was."""
    plan = plan or {}
    if plan.get("under_the_hood") is True:
        return True
    basis = plan.get("basis_question")
    return (
        isinstance(basis, dict)
        and basis.get("note_if_skipped") is not False
        and basis_skipped(kit_questions)
    )


# The basis question (ADR 0017, rule 14, issue #112): about one round in five, one focused question
# of the round asks the basis of its decision. The plan draws it with the plan's own random
# generator (so a seed gives the same plan): never in the round after one that asked one, and
# unannounced (the plan says so to the author only). A round the author could not fit one into
# (`none:` under "## Basis question") owes one: the next eligible round has one for certain,
# until it is made up. At most BASIS_OWED_MAX are owed, so skips never crowd later rounds.
BASIS_CHANCE = 0.2
BASIS_OWED_MAX = 2
BASIS_WHY = ("chance", "make_up")
KIT_BASIS = "Basis question"


def basis_candidates(items):
    """The items of a round that may become its basis question: its focused questions, except the
    one that carries the drill and those that retest a gap (each already has a point to ask)."""
    return [
        c
        for c in items or []
        if c.get("slot") == "focused" and not c.get("drill") and not c.get("retest_gap")
    ]


def basis_asked(session):
    """Did this recorded round ask a basis question?"""
    b = (session or {}).get("basis")
    return isinstance(b, dict) and b.get("asked") is True


def basis_question_eligible(st, items):
    """May the round being planned have a basis question? The one place that decides it (the
    learner's setting `basis_questions`, issue #113, is checked here too): the setting is on, it
    needs a focused question to turn into one (basis_candidates), and the last round recorded did
    not ask one. With the setting off nothing is drawn and what is owed stays owed, for when the
    learner turns them on again."""
    if not basis_questions_on(st) or not basis_candidates(items):
        return False
    done = st["previous"] + st["sessions"]
    return not (done and basis_asked(done[-1]))


def basis_owed(st):
    """How many basis questions the recorded rounds owe, from their `basis` records in order: a
    drawn one the author skipped owes one (at most BASIS_OWED_MAX owed); a make-up asked pays one
    back; a make-up skipped still owes it."""
    owed = 0
    for s in st["previous"] + st["sessions"]:
        b = s.get("basis")
        if not isinstance(b, dict):
            continue
        if b.get("asked") is True:
            if b.get("why") == "make_up":
                owed = max(0, owed - 1)
        elif b.get("why") == "chance":
            owed = min(BASIS_OWED_MAX, owed + 1)
    return owed


def basis_question_this_round(st, items, rng):
    """The round's basis question, as the plan gives it to the author, or None. An eligible round
    has one for certain while one is owed (`why` make_up), otherwise with chance BASIS_CHANCE
    (`why` chance), drawn from `rng`, the plan's generator; an ineligible round draws nothing."""
    if not basis_question_eligible(st, items):
        return None
    if basis_owed(st):
        why = "make_up"
    elif rng.random() < BASIS_CHANCE:
        why = "chance"
    else:
        return None
    out = {
        "why": why,
        "how": (
            "Turn one of the focused questions marked basis_candidate into a basis question "
            "(references/standards.md, rule 14): the one whose decision rests most on how something works "
            "(how a test is measured, how a dose was derived, how an analyser classifies cells). Ask the "
            "basis and the decision inside its clinical setting, and write 'basis: yes' in its key header "
            "(rule 9). Unannounced: nothing the learner reads says what kind of question it is. When no "
            "candidate fits, write '## %s' in kit_questions.md with the one line 'none: <why>'; a later "
            "round makes it up. This round has no Under the hood note, unless you skip the basis question: "
            "then it has one as any round does (rule 8)." % (KIT_BASIS,)
        ),
    }
    if not under_the_hood_on(st):  # the learner turned the notes off: none, even on a skip
        out["how"] = out["how"].rsplit(" This round has no", 1)[0] + (
            " This round has no Under the hood note, even if you skip the basis question (the learner "
            "turned the notes off)."
        )
        out["note_if_skipped"] = False
    return out


def podcast_sources(value, where="podcast_sources"):
    """The learner's podcast sources in their one form: {"trusted": [shows], "avoid": [shows]},
    each a list of names without blanks or repeats. None (never asked) reads as two empty lists.
    Stops on anything else, so a mistyped setting is never stored."""
    if value is None:
        return {"trusted": [], "avoid": []}
    if not isinstance(value, dict) or set(value) - {"trusted", "avoid"}:
        die('%s must be {"trusted": [shows], "avoid": [shows]}' % where)
    out = {}
    for k in ("trusted", "avoid"):
        v = value.get(k)
        v = [] if v is None else [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            die("%s.%s must be a list of show names" % (where, k))
        names = []
        for x in v:
            x = " ".join(x.split())
            if x and x.casefold() not in [n.casefold() for n in names]:
                names.append(x)
        out[k] = names
    return out


def listening_status(st):
    """What `start` and the plan say about listening: whether it is on, the shows to prefer and
    to avoid, and whether the learner is still to be asked for them (once)."""
    on = listening_on(st)
    sources = st["profile"]["podcast_sources"]
    return dict(
        podcast_sources(sources, "profile.podcast_sources"),
        on=on,
        ask_sources=on and sources is None,
    )


def guideline_context(st):
    """Region and specialty the author and the examiner work to (the load step puts the default
    where a ledger has none, or a blank one)."""
    return {
        "guideline_region": st["config"]["guideline_region"],
        "specialty": st["profile"]["specialty"],
    }


def speed_settings(st):
    """The speed settings and testing mode, as `start` and the plan print them."""
    cfg = st["config"]
    return {
        "helpers": bool(cfg["helpers"]),
        "prepare_ahead": bool(cfg["prepare_ahead"]),
        "testing": bool(cfg["testing"]),
    }


def speed_settings_new(path):
    """True while the ledger as stored at `path` was last written before 4.3 (it has no speed
    settings yet): the learner is told once about them (preparing.md section 5). A fact about the
    stored ledger, which the load step has already filled in memory."""
    try:
        cfg = load_json(path).get("config")
    except (CmeError, AttributeError, OSError):
        return False
    return isinstance(cfg, dict) and ("helpers" not in cfg or "prepare_ahead" not in cfg)


def new_state(today):
    """A new learner's ledger: every field of LEDGER_SHAPE at its default, dated `today`."""
    st = {key: fresh(default) for key, _, default in LEDGER_SHAPE}
    st.update(created=iso(today), updated=iso(today))
    st["review"]["period_start"] = iso(today)
    return st


def empty_agg():
    return {
        "sessions": 0,
        "items": 0,
        "minutes": 0,
        "reading_minutes": 0,
        "mcqs": 0,
        "mcq_correct": 0,
        "focused": 0,
        "focused_mastery_sum": 0.0,
        "score_sum": 0.0,
        "score_n": 0,
        "art": {k: [0.0, 0] for k in ART_MAX},
        "art_focused": {k: [0.0, 0] for k in ART_MAX},
        "idea": [0, 0, 0],
        "errors": {
            "category": {},
            "knowledge_type": {},
            "art_domain": {},
            "severity": {},
            "bias": {},
        },
        "calibration": {k: [0, 0.0] for k in CONF_PROB},
        "brier": [0.0, 0],
        "drills": {k: 0 for k in DRILL_RESULTS},
        "disputes": {k: 0 for k in DISPUTE_OUTCOMES},
        "overrides": {"scores": 0, "gaps": 0},
        "reflection_skipped": 0,
    }


def agg_overrides(agg):
    """The all-time counters of what the learner set themselves."""
    return agg["overrides"]


# ---------------------------------------------------------------- blueprint


def weight_from_text(text):
    t = (text or "").strip().lower()
    if t in ("very high", "highest"):
        return 1.3
    if t in ("high", "h"):
        return 1.0
    if t in ("medium", "med", "m"):
        return 0.6
    if t in ("low", "l"):
        return 0.35
    if t in ("very low", "lowest", "minimal"):
        return 0.2
    try:
        return float(t)
    except ValueError:
        return 0.6


BP_ID_RE = r"[A-Z]{2,8}[-.][A-Za-z0-9_\-]+"
ASPECTS_RE = re.compile(r"\s*[(\[]\s*aspects?\s*:\s*([^)\]]*)[)\]]\s*$", re.I)


def parse_aspects(text):
    """The importance of each aspect of a sub-topic, from "management high, testing 0.6":
    {aspect: weight} for the aspects named (FOCUSED_ASPECTS), the weights as in the blueprint's
    areas. Unknown aspects are left out."""
    out = {}
    for part in re.split(r"[,;]", text or ""):
        words = part.strip().split(None, 1)
        if words and words[0].lower() in FOCUSED_ASPECTS:
            out[words[0].lower()] = weight_from_text(words[1] if len(words) > 1 else "medium")
    return out


def blueprint_from_md(text):
    """Parse the markdown blueprint format into {DOMAIN: {name, weight, topics[, subtopics]}}.
    Two levels (issue #81): a bullet indented under a topic that starts with an id is a
    sub-topic of it ("  - CARD-03a  Stroke prevention decision (aspects: management high)"); a
    bullet indented under a sub-topic without an id is one of its decision points. A blueprint
    without indented bullets is the one-level blueprint, as before."""
    bp, cur, topic, sub, sub_indent = {}, None, None, None, None
    for raw in text.splitlines():
        line = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        m = re.match(r"^##\s+(?:[A-Z]\.\s*)?(.+?)\s*\(weight:\s*([^)]+)\)\s*$", line)
        if m:
            cur, topic, sub = (
                {
                    "name": m.group(1).strip(),
                    "weight": weight_from_text(m.group(2)),
                    "code": None,
                    "indent": None,
                },
                None,
                None,
            )
            continue
        if cur is None or not line.startswith(("-", "*", "+")):
            continue
        m = re.match(r"^[-*+]\s+(%s)\s+(.+?)\s*$" % BP_ID_RE, line)
        if m and cur["indent"] is None:
            cur["indent"] = indent  # the area's topics are as indented as its first one
        base = cur["indent"] if cur["indent"] is not None else 0
        if m and indent <= base:
            tid, label = m.group(1), m.group(2)
            # One heading, one area (issue #80): its code is that of its first topic's id; a later
            # topic with another prefix (EMRG-01 under TOX) joins it with its own id.
            d = cur["code"] = cur["code"] or domain_of(tid)
            if d not in bp:
                bp[d] = {"name": cur["name"], "weight": cur["weight"], "topics": {}}
            bp[d]["topics"][tid] = label
            topic, sub = (d, tid), None
            continue
        if indent <= base or topic is None:
            continue
        # a bullet deeper than the sub-topic above is one of its decision points, even when its
        # first word looks like an id ("LDL-cholesterol target …")
        if m and not (sub is not None and sub_indent is not None and indent > sub_indent):
            sub_indent = indent  # a sub-topic of the topic above
            label, aspects = m.group(2), {}
            a = ASPECTS_RE.search(label)
            if a:
                label, aspects = label[: a.start()].rstrip(), parse_aspects(a.group(1))
            sub = {"label": label}
            if aspects:
                sub["aspects"] = aspects
            bp[topic[0]].setdefault("subtopics", {}).setdefault(topic[1], {})[m.group(1)] = sub
        elif sub is not None:  # a decision point of the sub-topic above
            point = re.sub(r"^[-*+]\s+", "", line).strip()
            if point:
                sub.setdefault("points", []).append(point)
    return blueprint_shape(bp)


def blueprint_shape(bp):
    """The blueprint in the shape the ledger keeps (issue #81): per area `topics` ({id: label})
    and, for a two-level blueprint, `subtopics` ({topic id: {sub-topic id: {"label", "points",
    "aspects"}}}). A JSON blueprint may give a topic as {"label", "subtopics": {...}} and a
    sub-topic as its label alone: both are brought to that shape. Dies on a sub-topic id used
    twice, or used as a topic id. A one-level blueprint comes back as it was."""
    if not isinstance(bp, dict):
        die("a blueprint is {area code: {name, weight, topics}}")
    seen, topic_ids = {}, set()
    for d, info in bp.items():
        if isinstance(info, dict):
            topic_ids |= set((info.get("topics") or {}))
    for d, info in bp.items():
        if not isinstance(info, dict):
            continue
        topics = info.get("topics") or {}
        subs = info.get("subtopics") if isinstance(info.get("subtopics"), dict) else {}
        for tid, v in list(topics.items()):
            if isinstance(v, dict):
                topics[tid] = v.get("label") or tid
                if isinstance(v.get("subtopics"), dict) and v["subtopics"]:
                    subs.setdefault(tid, {}).update(v["subtopics"])
        clean = {}
        for tid, group in subs.items():
            if tid not in topics:
                die(
                    "blueprint area %s: sub-topics are listed under %s, which is not one of its topics"
                    % (d, tid)
                )
            out = {}
            for sid, v in (group or {}).items():
                v = {"label": v} if isinstance(v, str) else dict(v or {})
                if sid in seen or sid in topic_ids:
                    die(
                        "blueprint: the id %s is used twice (a sub-topic id must be unique and not a topic id)"
                        % sid
                    )
                seen[sid] = tid
                entry = {"label": str(v.get("label") or sid)}
                points = [str(x).strip() for x in v.get("points") or [] if str(x).strip()]
                if points:
                    entry["points"] = points
                aspects = {
                    a: float(w) for a, w in (v.get("aspects") or {}).items() if a in FOCUSED_ASPECTS
                }
                if aspects:
                    entry["aspects"] = aspects
                out[sid] = entry
            if out:
                clean[tid] = out
        if clean:
            info["subtopics"] = clean
        else:
            info.pop("subtopics", None)
    return bp


def bp_topics(state):
    out = {}
    for d, info in state["blueprint"].items():
        for tid, label in (info.get("topics") or {}).items():
            out[tid] = {"domain": d, "label": label}
    return out


RETIRED_RE = re.compile(r"\(\s*retired\b", re.I)


def is_retired(label):
    """A topic the blueprint keeps only so that old ledgers still resolve its id: its label is
    marked "(retired)" or "(retired: …)". It is never planned (new, due or gap); its record and
    its history stay where they are until a mapping folds it into another (§9)."""
    return bool(RETIRED_RE.search(label or ""))


def bp_live_topics(state):
    """The blueprint's topics that can be planned: bp_topics without the retired ones."""
    return {tid: i for tid, i in bp_topics(state).items() if not is_retired(i.get("label"))}


def bp_subtopics(state):
    """Every sub-topic of the blueprint: {sub-topic id: {"topic", "domain", "label", "points",
    "aspects"}}, in blueprint order. Empty for a one-level blueprint."""
    out = {}
    for d, info in state["blueprint"].items():
        for tid, group in ((info or {}).get("subtopics") or {}).items():
            for sid, v in (group or {}).items():
                out[sid] = dict(v, topic=tid, domain=d)
    return out


def subtopics_of(state, tid):
    """The sub-topic ids of topic `tid`, in blueprint order ([] for a topic without any)."""
    for info in state["blueprint"].values():
        group = ((info or {}).get("subtopics") or {}).get(tid)
        if group:
            return list(group)
    return []


def new_topic_weights(state, eff=None):
    """The pull of each plannable topic (retired ones left out) when new material is drawn: its
    area's effective weight (domain_weights). In a two-level blueprint an area's weight is its
    share of what is tested (issue #82), so it is divided among the area's diseases: the area's
    share of new picks then holds whatever its disease count. A one-level blueprint keeps the
    weight per topic, as before."""
    eff = domain_weights(state) if eff is None else eff
    live = bp_live_topics(state)
    per_area = bool(bp_subtopics(state))
    n = {}
    for i in live.values():
        n[i["domain"]] = n.get(i["domain"], 0) + 1
    return {
        tid: eff.get(i["domain"], 1.0) / (n[i["domain"]] if per_area else 1)
        for tid, i in live.items()
    }


def bp_weights(state):
    return {d: float(info.get("weight", 0.6)) for d, info in state["blueprint"].items()}


def significant_tokens(label):
    label = re.sub(r"\(see[^)]*\)", " ", label or "", flags=re.I)
    out = set()
    for w in re.findall(r"[a-z]+", label.lower()):
        if len(w) < 5 or w in GENERIC_WORDS:
            continue
        out.add(w[:-1] if w.endswith("s") else w)
    return out


def blueprint_refs(topics):
    refs = {}
    for tid, info in topics.items():
        t_ids, doms = set(), set()
        for m in re.finditer(r"\(see(?: also)?\s+([^)]*)\)", info.get("label") or "", flags=re.I):
            for tok in re.split(r"[\s,/;]+", m.group(1)):
                tok = tok.strip().rstrip(".")
                if re.match(r"^[A-Z]{2,8}[.\-][A-Za-z0-9_\-]+$", tok):
                    t_ids.add(tok)
                elif re.match(r"^[A-Z]{2,8}$", tok):
                    doms.add(tok)
        refs[tid] = (t_ids, doms)
    return refs


# ---------------------------------------------------------------- scheduling


def schedule_topic(prev_step, mastery, comfort, misconception, self_gap, intervals, today):
    n = len(intervals)
    k = max(0, min(int(prev_step or 0), n - 1))
    calibration = "not_rated" if comfort is None else "aligned"
    if misconception:
        k_new, interval, calibration = 0, intervals[0], "confident_error"
    else:
        if mastery >= 4:
            k_new = min(k + 1, n - 1)
        elif mastery <= 2:
            k_new = 0
        else:
            k_new = k
        interval = intervals[k_new]
        if comfort is not None:
            delta = comfort - mastery
            if delta >= 2:
                calibration = "overconfident"
                k_new = min(k_new, k)
                interval = min(intervals[k_new], 3)
            elif delta <= -2 and mastery >= 4:
                calibration = "underconfident"
                interval = max(intervals[0], int(round(interval * 0.5)))
    if self_gap:
        interval = min(interval, 7)
    # Whatever the answer, the topic rests a few days: a re-test the next day is answered from the
    # feedback just read, so it neither measures nor builds what the learner will keep.
    interval = max(MIN_RETURN_DAYS, int(interval))
    return k_new, today + dt.timedelta(days=interval), calibration, interval


def adjusted_item_mastery(item):
    m = float(item.get("mastery", 0))
    conf = (item.get("confidence") or "").lower() or None
    correct = item.get("correct")
    misconception = False
    if item.get("set_by") == "learner":
        # the learner's own score is taken as given: no confidence rule is laid over it
        return m, False
    if item.get("type") == "mcq":
        if correct is True and conf == "guess":
            m = min(m, 3.0)
        if correct is False and conf == "sure":
            misconception = True
    elif m <= 2 and conf == "sure":
        misconception = True
    return m, misconception


def item_outcome(it):
    if it.get("type") == "mcq":
        return None if it.get("correct") is None else (1.0 if it.get("correct") else 0.0)
    # calibration compares the confidence with what the examiner graded, also where the learner
    # set the recorded score
    m = (
        it.get("graded")
        if it.get("set_by") == "learner" and it.get("graded") is not None
        else it.get("mastery")
    )
    return None if m is None else max(0.0, min(1.0, float(m) / 5.0))


def gap_ref(g):
    """How an item names the gap it retests: the gap's id; its topic for a gap not yet numbered."""
    return g.get("id") or g.get("topic")


def number_gaps(state):
    """Give every open gap an id (G0001, …). Ledgers written before gaps had ids get them here."""
    n = max([id_num(g.get("id")) for g in state["gaps"] + state["resolved"] if g.get("id")] + [0])
    for g in state["gaps"]:
        if not g.get("id"):
            n += 1
            g["id"] = "G%04d" % n
    return n


def gap_awaits_retest(g):
    """True until an item has tested this gap since it was last written."""
    retested, written = parse_date(g.get("last_retested")), parse_date(g.get("date"))
    return retested is None or written is None or retested < written


def answered_well(mastery, calibration):
    """The bar a retest must clear to close a gap; below it the topic counts as missed."""
    return (
        mastery is not None
        and mastery >= 4
        and calibration not in ("overconfident", "confident_error")
    )


def item_answered_well(it):
    """One recorded item cleared the bar: scored 4 or more as the schedule counts it (a guessed
    MCQ does not), with no misconception."""
    if it.get("mastery") is None:
        return False
    m, misconception = adjusted_item_mastery(it)
    return m >= 4 and not misconception


def answered_in_a_row(st, tid, aspect=None, subtopic=None):
    """How many times in a row, counting back from the last round, the items on topic `tid`
    were answered well; with `aspect`, only its focused questions on that aspect; with
    `subtopic`, only the items recorded on that sub-topic (issue #81)."""
    n = 0
    for s in reversed(st["previous"] + st["sessions"]):
        for it in reversed(s.get("items") or []):
            if (
                it.get("topic") != tid
                or (aspect and it.get("aspect") != aspect)
                or (subtopic and it.get("subtopic") != subtopic)
            ):
                continue
            if not item_answered_well(it):
                return n
            n += 1
    return n


def depth_level(in_a_row):
    return max(i for i, (_, need) in enumerate(EVIDENCE_DEPTHS, 1) if in_a_row >= need)


def gap_on(g, tid, subtopic=None):
    """Is open gap `g` one on topic `tid` that bears on `subtopic`? A gap recorded without a
    sub-topic bears on the whole topic; one with a sub-topic only on that sub-topic."""
    return g.get("topic") == tid and (
        not subtopic or not g.get("subtopic") or g["subtopic"] == subtopic
    )


def evidence_depth(st, tid, aspect=None, retests=False, subtopic=None):
    """The evidence depth an item on topic `tid` earns if it is answered well in the round to
    come: {"level": 1–4, "name", "in_a_row"}. None with the ladder turned off. Counted on the
    item's sub-topic where it has one (issue #81), else on the topic. A focused question goes at
    most one depth beyond what its own aspect has earned; an item on an open gap (`retests`, or
    a gap open on the topic that bears on its sub-topic) stays at the first depth."""
    if not effective_config(st["config"])["evidence_ladder"]:
        return None
    run = answered_in_a_row(st, tid, subtopic=subtopic) if tid else 0
    level = depth_level(run)
    if aspect and level > 1:
        level = min(level, depth_level(answered_in_a_row(st, tid, aspect, subtopic)) + 1)
    if retests or any(gap_on(g, tid, subtopic) for g in st["gaps"]):
        level = 1
    return {"level": level, "name": EVIDENCE_DEPTHS[level - 1][0], "in_a_row": run}


# ---------------------------------------------------------------- sub-topics (issue #81)
#
# The disease (the blueprint topic) returns on schedule; the sub-topic rotates and is recorded.
# Nothing is stored per sub-topic: what it has had (rounds, the last date, the last score) is
# counted from the recorded items that name it, as the evidence depth is.


def subtopic_status(st, tid):
    """What each sub-topic of topic `tid` has had, from the recorded items: {sub-topic id:
    {"rounds", "last", "mastery", "session"}}, `mastery` the mean score (as the schedule counts
    it) of its items in the last round that had it. A sub-topic never tested is absent."""
    out = {}
    for s in st["previous"] + st["sessions"]:
        here = {}
        for it in s.get("items") or []:
            if it.get("topic") == tid and it.get("subtopic") and it.get("mastery") is not None:
                here.setdefault(it["subtopic"], []).append(adjusted_item_mastery(it)[0])
        for sid, ms in here.items():
            prev = out.get(sid) or {"rounds": 0}
            out[sid] = {
                "rounds": prev["rounds"] + 1,
                "last": s.get("date"),
                "session": s.get("id"),
                "mastery": round_half(sum(ms) / len(ms)),
            }
    return out


def last_round_subtopics(st, tid):
    """The sub-topics of the last recorded round that had an item on topic `tid`."""
    for s in reversed(st["previous"] + st["sessions"]):
        items = [it for it in s.get("items") or [] if it.get("topic") == tid]
        if items:
            return {it.get("subtopic") for it in items if it.get("subtopic")}
    return set()


def choose_subtopic(st, tid, gap=None):
    """The sub-topic an item on topic `tid` is written to: (id, why) or (None, None) for a topic
    without sub-topics. A gap's own sub-topic first (`gap`: the open gap the item retests: the
    exact point comes back); else one not yet tested, in blueprint order; else the weakest
    (lowest last score, then tested longest ago). Never the sub-topic of the last round on the
    topic while it has another."""
    subs = subtopics_of(st, tid)
    if not subs:
        return None, None
    if gap and gap.get("subtopic") in subs:
        return gap["subtopic"], "gap"
    status = subtopic_status(st, tid)
    last = last_round_subtopics(st, tid)
    pool = [x for x in subs if x not in last] or subs
    untested = [x for x in pool if x not in status]
    if untested:
        return untested[0], "untested"
    return min(
        pool, key=lambda x: (status[x]["mastery"], status[x]["last"] or "", subs.index(x))
    ), "weakest"


def subtopic_label(st, sid):
    return (bp_subtopics(st).get(sid) or {}).get("label")


def sibling_of(st, tid, subtopic):
    """The sibling sub-topic answered last time (issue #81): the latest recorded item on topic
    `tid` on another sub-topic than `subtopic`, as {"subtopic", "label", "date", "session",
    "mastery"}; None when there is none."""
    if not tid or not subtopic:
        return None
    for s in reversed(st["previous"] + st["sessions"]):
        for it in reversed(s.get("items") or []):
            if it.get("topic") == tid and it.get("subtopic") and it["subtopic"] != subtopic:
                return {
                    "subtopic": it["subtopic"],
                    "label": subtopic_label(st, it["subtopic"]),
                    "date": s.get("date"),
                    "session": s.get("id"),
                    "mastery": it.get("mastery"),
                }
    return None


def subtopic_problems(st, items):
    """The items of a round whose `subtopic` is not a sub-topic of their topic in the ledger's
    blueprint: one line each, naming the item, never its content."""
    subs = bp_subtopics(st)
    out = []
    for n, it in enumerate(items or [], 1):
        sid = it.get("subtopic") if isinstance(it, dict) else None
        if not sid:
            continue
        where = "key %s" % it["key"] if it.get("key") else "item %d" % n
        if sid not in subs:
            out.append("%s: subtopic %s is not in the blueprint" % (where, sid))
        elif subs[sid]["topic"] != it.get("topic"):
            out.append(
                "%s: subtopic %s belongs to topic %s, not %s"
                % (where, sid, subs[sid]["topic"], it.get("topic"))
            )
    return out


def block_rounds_on(st, tid, block):
    """How many earlier rounds of the block `block` (its `theme`, and `round`: the number of the
    round being planned or applied) were on topic `tid`, counting back through the rounds
    recorded with that block (each session keeps its `block`)."""
    if not block or not block.get("theme"):
        return 0
    want, n = int(block.get("round") or 0) - 1, 0
    for s in reversed(st["previous"] + st["sessions"]):
        b = s.get("block") or {}
        if want < 1 or b.get("theme") != block["theme"] or int(b.get("round") or 0) != want:
            break
        n += tid in (s.get("topics") or [])
        want -= 1
    return n


def drilldown_over(state, tid, theme, block=None):
    """True when a miss on topic `tid` in the round being applied should not bring it straight
    back. In the block's theme a topic may be drilled twice in the block (issue #79): over when
    an earlier round of the block (`block`: theme and this round's number) was on it, or the
    round before was. Outside the theme a miss gets one targeted retest: over when the topic
    already had an open gap or was missed the last time it was tested."""
    t = state["topics"].get(tid) or {}
    if theme and t.get("domain") == theme:
        return (
            bool(state["sessions"]) and tid in (state["sessions"][-1].get("topics") or [])
        ) or block_rounds_on(state, tid, block) + 1 >= DRILLDOWN_BLOCK_ROUNDS
    prev = (t.get("history") or [None])[-1]
    return any(g.get("topic") == tid for g in state["gaps"]) or bool(
        prev and not answered_well(prev[1], prev[3])
    )


def ensure_topic(state, tid, domain=None, label=None):
    t = state["topics"].get(tid)
    if not t:
        bpt = bp_topics(state).get(tid) or {}
        t = {
            "domain": (bpt.get("domain") or domain or domain_of(tid)).upper(),
            "label": label or bpt.get("label") or tid,
            "last": None,
            "attempts": 0,
            "mastery": None,
            "step": 0,
            "due": None,
            "comfort": None,
            "calibration": None,
            "history": [],
        }
        state["topics"][tid] = t
    else:
        if label and not t.get("label"):
            t["label"] = label
        t.setdefault("history", [])
    return t


# ---------------------------------------------------------------- status


def review_status(state, today):
    rv = state["review"]
    due = parse_date(rv["next_due"])
    n = len(state["sessions"])
    if due is None:
        return False, None
    if today >= due and n >= MIN_SESSIONS_FOR_REVIEW:
        return True, iso(due)
    if today >= due + dt.timedelta(days=REVIEW_GRACE_DAYS):
        return True, iso(due)
    return False, iso(due)


# ---------------------------------------------------------------- the engine stamp and the ledger format (issues #83, #136)
#
# Every write stamps the ledger with the version of the skill whose engine wrote it (STAMP_KEY,
# the engine stamp: information only, for recovery and support) and with this engine's ledger
# format (FORMAT_KEY, LEDGER_FORMAT; ADR 0021). The format decides who may write: an engine never
# writes a ledger of a newer format than its own, where an older engine would drop or misread
# what the newer one added. A ledger of the same format from a newer release is written as usual,
# so a release does not lock a learner's other devices until each updates. A ledger without a
# format, or with one that is not a whole number, is format 0 (written before #136). Reading is
# never refused.
#
# LEDGER_FORMAT goes up whenever a release adds something an older writer would leave wrong: a
# top-level field (LEDGER_SHAPE, LEDGER_OPTIONAL), an upgrade step (UPGRADES), a change to the card
# shape (CARD_SHAPE). tests/test_ledger_format.py keeps a snapshot of those beside the number and
# fails when they change without a bump.

STAMP_KEY = "skill_version"
FORMAT_KEY = "ledger_format"
LEDGER_FORMAT = 1


def version_key(v):
    """'5.10.2' -> (5, 10, 2): the leading digits of each dotted part, so a suffix ('5.1.0-rc1')
    does not stop the comparison. () for anything else."""
    if not isinstance(v, str):
        return ()
    out = []
    for part in v.strip().split("."):
        m = re.match(r"\d+", part)
        if not m:
            break
        out.append(int(m.group()))
    return tuple(out)


def ledger_format(st):
    """The ledger's format: its FORMAT_KEY when a whole number of 0 or more, else 0."""
    v = st.get(FORMAT_KEY) if isinstance(st, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def newer_engine(st):
    """The format of a ledger written by an engine of a newer ledger format than this one's (one
    this engine must not write), else None."""
    f = ledger_format(st)
    return f if f > LEDGER_FORMAT else None


def stamp_ledger(st):
    """Stamp a ledger this engine writes: its release and its ledger format."""
    st[STAMP_KEY] = SKILL_VERSION
    st[FORMAT_KEY] = LEDGER_FORMAT
    return st


def newer_line(st):
    """The one line the learner is told about a ledger of a newer format."""
    stamp = st.get(STAMP_KEY) if isinstance(st, dict) else None
    return (
        "This record was last saved by a newer version of the skill (%s, ledger format %d; this one is "
        "%s, format %d): update the plugin to continue."
        % (
            stamp if isinstance(stamp, str) and stamp.strip() else "unknown version",
            ledger_format(st),
            SKILL_VERSION,
            LEDGER_FORMAT,
        )
    )


def newer_version(st):
    """What `open` and `validate` report of a ledger of a newer format (`newer_version`), else None."""
    if not newer_engine(st):
        return None
    return {
        "ledger": st.get(STAMP_KEY),
        "format": ledger_format(st),
        "this": SKILL_VERSION,
        "this_format": LEDGER_FORMAT,
        "say": newer_line(st),
    }


def refuse_newer(st, work=None):
    """Stop before anything is written when the ledger is of a newer format than this engine's.
    With a round's files in the work folder (answers given), the message says they are kept and how
    the round is saved once the plugin is updated (store.md §6)."""
    if not newer_engine(st):
        return
    msg = newer_line(st) + " Nothing was written; the page and read-only requests still work."
    if work and in_work(work, ANSWERS_FILE):
        msg += (
            " The round is not lost and must not be reported as saved: its files stay in the work folder %s. "
            "Once the plugin is updated, read the store again, run `open --work %s --store DIR --reread` "
            "and this command again; if this conversation ends first, hand the learner the round's files "
            "(references/store.md section 6, a record saved by a newer version)."
            % (os.path.abspath(work), work)
        )
    die(msg)


# ---------------------------------------------------------------- the ledger's shape and the load step (issue #83)
#
# Every command reads the ledger through one step, make_current (current_ledger and open_work
# for a work folder; the maintenance tools and `validate` too): check it, run the named upgrade
# steps (UPGRADES) in order, fill what it lacks from the one declaration of the ledger's shape
# (LEDGER_SHAPE, with DEFAULT_CONFIG and DEFAULT_PROFILE), and stamp this engine's version and
# ledger format.
# Code after it reads a current ledger, with no default of its own for a ledger field. ADR
# 0003 holds: nothing is migrated as an act of its own; the step runs on every read, is a no-op
# on a current ledger, and what it filled is stored with the next write (it is not a write:
# `gen` stays). A ledger of a newer format is filled for reading only: no upgrade step runs and it
# keeps its stamp and format, so a command that would write it is still refused (refuse_newer).
# Filled are the settings and the top-level fields; the records of history (sessions, topics,
# gaps, blocks) are read as they were written, by readers that know what older engines wrote.
# `schema` stays 4: the ledger format says which engines may write a ledger, and an older engine
# that met a schema 5 would refuse to read it at all, where the format lets it read and not write.


def check_schema(st):
    """The check of the load step: a version-4 ledger with the fields no ledger was ever without."""
    if not isinstance(st, dict) or st.get("schema") != SCHEMA:
        die("not a version-%d state file (schema=%r)." % (SCHEMA, (st or {}).get("schema")))
    for k in ("profile", "config", "topics", "gaps", "sessions", "blueprint"):
        if k not in st:
            die("state lacks '%s'" % k)


def fresh(default):
    """A new copy of a declared default (a callable is called)."""
    return default() if callable(default) else copy.deepcopy(default)


NONE = type(None)
NUMBER = (int, float)
# The ledger's top-level fields: key, the types a value may have, the value a new ledger (and an
# older one without it) gets. Order: as a new ledger is written.
LEDGER_SHAPE = (
    ("schema", int, SCHEMA),
    (STAMP_KEY, str, SKILL_VERSION),  # the engine stamp (information only)
    (FORMAT_KEY, int, LEDGER_FORMAT),  # the ledger format: who may write it (ADR 0021)
    ("gen", int, 0),  # counts every write (content_gen: see LEDGER_OPTIONAL)
    ("created", (str, NONE), None),
    ("updated", (str, NONE), None),
    ("next_id", str, "S0001"),
    ("profile", dict, DEFAULT_PROFILE),
    ("config", dict, DEFAULT_CONFIG),
    ("review", dict, {"last": None, "next_due": None, "period_start": None}),
    ("blueprint", dict, {}),
    ("topics", dict, {}),
    ("gaps", list, []),
    ("resolved", list, []),
    ("sessions", list, []),
    ("previous", list, []),
    ("agg", dict, empty_agg),
    ("reviews", list, []),
    ("drills", list, []),
    ("errata", list, []),
    ("pending_errata", list, []),
    ("teaching_point_checks", dict, {}),
    (
        "unreflected",
        (str, NONE),
        None,
    ),  # the id of the last session while its reflection is awaited
    ("block", (dict, NONE), None),  # the current themed block, set when its first round is recorded
    ("blocks", list, []),  # the finished blocks
    ("positions", list, []),  # the learner's position notes (issue #75)
    ("mappings", list, []),  # the blueprint mappings applied (issue #81)
)
# Kept only while it means something: absent is a value of its own (see content_gen).
# `deck`: the flashcard deck (#104), from the first save that releases cards on a page store:
# {url, sessions: rounds sent, owed: rounds with cards not sent yet, due, as_of}; a folder store
# has one holding only `rewrite`, when a changed source set cards aside (#108).
# `card_facts`: the fact keys of the cards released so far (#105), {fact key: [rounds that released it]},
# from the first save that releases a card: the author's list of facts not to write again.
# `cards` (#108): {cites: {fact key: the guideline tag a released card rests on, ...}}; the cards
# set aside for a changed source are `deck.rewrite` entries (reason source_changed); see card_ledger.
# `card_backfill`: the cards from past rounds were made (#110), {date, items, cards}: never again.
LEDGER_OPTIONAL = {
    "content_gen": int,
    "applied_steps": list,
    "guidelines_gen": int,
    "deck": dict,
    "card_facts": dict,
    "cards": dict,
    "card_backfill": dict,
}
# The types of the settings and the profile, read off their defaults; a null default declares
# the type the value has once set.
CONFIG_NULLABLE = {"round_set_at": str, "usage_set_at": str, "extras_set_at": str}
PROFILE_NULLABLE = {
    "display_name": str,
    "subspecialty": str,
    "journey_set_at": str,
    "aim_set_at": str,
    "journey_label": str,
    "aim_tags": list,
    "onboarded_at": str,
    "podcast_sources": dict,
    "utc_offset": NUMBER,
}
# A setting given as null (an older page, a hand edit) reads as the engine has always read it:
# the counts as 0 and the switches as off; one not listed here reads null as its default.
# `listening`, `figures` and the other extras are on unless they are false.
CONFIG_NULL = {
    "mcqs": 0,
    "focused": 0,
    "new_topics_per_round": 0,
    "case": False,
    "evidence_ladder": False,
    "helpers": False,
    "prepare_ahead": False,
    "prepare_task": False,
    "testing": False,
    "show_coding": False,
    "reminders": False,
    "round_set_at": None,
    "usage_set_at": None,
    "extras_set_at": None,
}
# Settings whose empty value (0, "", []) means "not set": they read as the default.
CONFIG_EMPTY = (
    "review_interval_days",
    "intervals_days",
    "guideline_region",
    "guideline_sweeps",
    "usage",
)
PROFILE_EMPTY = ("specialty",)
# A ledger written before the round mix and its length were settings of their own keeps what every
# round had then, whatever a new learner's default becomes (upgrade step `settings_of_4_2`).
LEGACY_CONFIG = {"mcqs": 3, "focused": 0, "case": True, "session_minutes": 20}


def declared_type(default, nullable, key):
    if default is None:
        return (nullable.get(key, object), NONE)
    if isinstance(default, bool):
        return bool
    if isinstance(default, (int, float)):
        return NUMBER
    return type(default)


def blank(v):
    """An empty value: null, 0, blank text, an empty list or dict (never false)."""
    if v is None:
        return True
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v == 0
    if isinstance(v, str):
        return not v.strip()
    return isinstance(v, (list, dict)) and not v


def fill(target, defaults, null=None, empty=()):
    """Add to `target` what it lacks of `defaults` (a dict within is filled the same way). A null
    value reads as `null` gives it, else as the default; an empty one named in `empty` reads as
    the default (and text there is trimmed). Returns `target`."""
    null = null or {}
    for k, default in defaults.items():
        if k not in target:
            target[k] = fresh(default)
        elif target[k] is None:
            target[k] = null[k] if k in null else fresh(default)
        elif k in empty and blank(target[k]):
            target[k] = fresh(default)
        elif k in empty and isinstance(target[k], str):
            target[k] = target[k].strip()
        elif isinstance(default, dict) and default and isinstance(target[k], dict):
            fill(target[k], default)
    return target


def upgrade_settings_of_4_2(st):
    """Before 4.2 the round mix (mcqs, focused, case) and its length were not settings of their
    own: a ledger without them keeps the mix every round had then, three MCQs and the case in 20
    minutes. A missing or empty length reads as 20 whatever the ledger's era (it was the
    default until 5.0, and what the statistics and the case format read for it); fill_defaults
    reads it so too, after a settings change."""
    cfg = st["config"] if isinstance(st.get("config"), dict) else {}
    for k, v in LEGACY_CONFIG.items():
        if k not in cfg or k == "session_minutes" and blank(cfg[k]):
            cfg[k] = v
    return st


# Until issue #56 a ledger without a guideline region (missing, null or blank) read as "Iceland/Europe";
# since, it reads as "International". A ledger last written by an engine of that era keeps the region
# it was read with: the upgrade step `old_default_region` writes the old value into it. Its era test is
# the engine stamp: none, or not newer than REGION_OLD_DEFAULT_UNTIL (the last version whose default
# it was). A ledger made since is never left without one (`init` writes the default into it).
REGION_OLD_DEFAULT = "Iceland/Europe"
REGION_OLD_DEFAULT_UNTIL = "6.0.0"


def upgrade_old_default_region(st):
    """A ledger from before issue #56 that holds no guideline region of its own read as Iceland/Europe:
    it keeps that, now written into it, so that its rounds do not change without the learner asking.
    A no-op on a ledger that names a region, and on one from a later engine."""
    cfg = st.get("config")
    if not isinstance(cfg, dict) or not blank(cfg.get("guideline_region")):
        return st
    stamp = version_key(st.get(STAMP_KEY))
    if not stamp or stamp <= version_key(REGION_OLD_DEFAULT_UNTIL):
        cfg["guideline_region"] = REGION_OLD_DEFAULT
    return st


def upgrade_blueprint_shape(st):
    """A two-level blueprint given with nested topics is flattened (issue #81); a one-level
    blueprint stays as it is."""
    if isinstance(st.get("blueprint"), dict):
        blueprint_shape(st["blueprint"])
    return st


def upgrade_set_by_learner(st):
    """A ledger from before the usage setting (issue #93) has no `set_by_learner`: what its learner
    set themselves is read off the settings. Its round mix was chosen at setup (or is the mix of
    its era), so the mix is theirs; a preset-decided setting that differs from the default was
    set by them too. So a learner who moves to Economy keeps what they chose. Usage stays full."""
    cfg = st.get("config")
    if not isinstance(cfg, dict) or "set_by_learner" in cfg:
        return st
    mine = list(MIX_KEYS)
    for k in PRESET_KEYS:
        if k not in MIX_KEYS and k in cfg and cfg[k] is not None and cfg[k] != DEFAULT_CONFIG[k]:
            mine.append(k)
    cfg["set_by_learner"] = mine
    return st


# The upgrade steps, oldest first: each brings a ledger written before one change to what the
# engine reads since, in place, and is a no-op afterwards. A new step goes at the end.
UPGRADES = (
    ("settings_of_4_2", upgrade_settings_of_4_2),  # the round mix as a setting of its own
    ("paragraphs", migrate_profile),  # where you are / where you're aiming (issue #55)
    (
        "blueprint_shape",
        upgrade_blueprint_shape,
    ),  # two-level blueprint, flat in the ledger (issue #81)
    ("one_code_per_area", migrate_domains),  # TOX and EMRG one area (issue #80)
    (
        "old_default_region",
        upgrade_old_default_region,
    ),  # no region of its own: Iceland/Europe kept (issue #56)
    (
        "set_by_learner",
        upgrade_set_by_learner,
    ),  # what the learner set, before the usage presets (issue #93)
)


def fill_defaults(st):
    """Fill what the ledger lacks of its declared shape, the settings and the profile included
    (CONFIG_NULL, CONFIG_EMPTY, PROFILE_EMPTY say how a null or empty value reads). Also run
    after a change is merged into the settings or the profile, so that a null given there reads
    the same. Returns `st`."""
    for key, types, default in LEDGER_SHAPE:
        if key not in st or st[key] is None and not isinstance(None, types):
            st[key] = fresh(default)
    if blank(
        st["config"].get("session_minutes")
    ):  # missing, null or empty: as upgrade_settings_of_4_2
        st["config"]["session_minutes"] = LEGACY_CONFIG["session_minutes"]
    fill(st["config"], DEFAULT_CONFIG, CONFIG_NULL, CONFIG_EMPTY)
    fill(st["profile"], DEFAULT_PROFILE, empty=PROFILE_EMPTY)
    fill(st["agg"], empty_agg())
    rv = st["review"]
    for k in ("last", "next_due", "period_start"):
        rv.setdefault(k, None)
    if not rv["period_start"]:
        rv["period_start"] = st["created"]
    return st


def make_current(st):
    """The load step: the ledger `st` as this engine reads it (see above). Changes `st` in place
    and returns it; a no-op on a current ledger. Dies on what is not a ledger."""
    check_schema(st)
    newer = newer_engine(st)
    if not newer:
        for _, step in UPGRADES:
            step(st)
    fill_defaults(st)
    if not newer:
        stamp_ledger(st)
    return st


def upgrades_needed(st):
    """The names of the upgrade steps that would change the stored ledger `st` (not changed)."""
    out, cur = [], copy.deepcopy(st)
    for name, step in UPGRADES:
        before = json.dumps(cur, sort_keys=True)
        step(cur)
        if json.dumps(cur, sort_keys=True) != before:
            out.append(name)
    return out


def shape_problems(st):
    """What in a current ledger does not have its declared type: top-level fields, settings and
    profile. Plain sentences; [] when everything fits."""
    out = []

    def check(where, v, types):
        if types is NUMBER or types == NUMBER:
            ok = isinstance(v, NUMBER) and not isinstance(v, bool)
        else:
            ok = isinstance(v, types) and not (isinstance(v, bool) and types is int)
        if not ok:
            names = types if isinstance(types, tuple) else (types,)
            out.append(
                "%s is %s, not %s"
                % (
                    where,
                    type(v).__name__,
                    " or ".join(
                        "null" if t is NONE else t.__name__ for t in names if t is not object
                    )
                    or "set",
                )
            )

    for key, types, _ in LEDGER_SHAPE:
        check(key, st.get(key), types)
    for key, types in LEDGER_OPTIONAL.items():
        if key in st:
            check(key, st[key], types)
    for section, defaults, nullable in (
        ("config", DEFAULT_CONFIG, CONFIG_NULLABLE),
        ("profile", DEFAULT_PROFILE, PROFILE_NULLABLE),
    ):
        if isinstance(st.get(section), dict):
            for k, default in defaults.items():
                check(
                    "%s.%s" % (section, k), st[section].get(k), declared_type(default, nullable, k)
                )
    return out


# ---------------------------------------------------------------- plan


def domain_weights(state):
    ratings = state["profile"]["domain_self_ratings"]
    emphasis = state["profile"]["domain_emphasis"]
    weights = bp_weights(state)
    domains = (
        set(weights)
        | set(ratings)
        | set(emphasis)
        | {t.get("domain") for t in state["topics"].values()}
    )
    shown = {}  # domain -> [sum, n] of the current mastery of its tested topics
    for t in state["topics"].values():
        if isinstance(t.get("mastery"), (int, float)):
            x = shown.setdefault(t.get("domain"), [0.0, 0])
            x[0] += float(t["mastery"])
            x[1] += 1
    eff = {}
    for d in domains:
        if not d:
            continue
        w = weights.get(d, min(weights.values()) if weights else 1.0)
        r = ratings.get(d)
        r = r.get("rating") if isinstance(r, dict) else r
        try:
            r = int(round(float(r))) if r is not None else None
        except (TypeError, ValueError):
            r = None
        # Corrected for overconfidence: a rating lowers a domain's share only as far as the
        # answers given in that domain bear it out. A 5/5 over a mean mastery of 3 counts as 3.
        # A low rating always counts: asking for more practice costs nothing.
        if r is not None and d in shown:
            r = min(r, max(1, int(math.floor(shown[d][0] / shown[d][1] + 1e-9))))
        w *= SELF_RATING_FACTOR.get(r, 1.0)
        try:
            w *= float(emphasis.get(d, 1.0))
        except (TypeError, ValueError):
            pass
        eff[d] = max(w, 0.0)
    return eff


# ---------------------------------------------------------------- themed blocks (ADR 0003)


def domain_name(st, d):
    return (st["blueprint"].get(d) or {}).get("name") or d


def block_line(st, block):
    """The one line the learner sees about the block: the theme and the position, nothing else."""
    return "Block: %s, round %d of %d" % (
        domain_name(st, block["theme"]),
        block["round"],
        block["length"],
    )


def block_open(st):
    """The ledger's block, if it has one with rounds still to come and a theme the blueprint knows."""
    b = st.get("block")
    if not isinstance(b, dict) or b.get("theme") not in st["blueprint"]:
        return None
    return b if int(b.get("round") or 0) < int(b.get("length") or BLOCK_LENGTH) else None


def block_length(st, theme):
    """The rounds in a block on `theme`: BLOCK_LENGTH, or for an area with fewer than
    SHORT_BLOCK_TOPICS blueprint topics a short block of SHORT_BLOCK_ROUNDS per topic."""
    n = sum(
        1
        for label in (((st["blueprint"].get(theme) or {}).get("topics")) or {}).values()
        if not is_retired(label)
    )
    return SHORT_BLOCK_ROUNDS * n if 0 < n < SHORT_BLOCK_TOPICS else BLOCK_LENGTH


def mastery_factor(mean):
    """How much an area's measured weakness raises its pull as the next theme (issue #80): the
    mean current mastery of its tested topics read off THEME_MASTERY_FACTOR; None (nothing
    tested) counts 1.0."""
    if mean is None:
        return 1.0
    pts = THEME_MASTERY_FACTOR
    if mean <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if mean <= x1:
            return y0 + (y1 - y0) * (mean - x0) / (x1 - x0)
    return pts[-1][1]


def propose_theme(st, exclude=()):
    """The domain proposed as the next theme, with a one-line reason: the weakest domain, or the
    one longest without a block. Returns {"theme", "reason", "ranking"} or None (no blueprint).

    Each domain with at least one blueprint topic is scored as its weight for new material
    (blueprint weight, self-rating corrected for overconfidence, emphasis: see domain_weights),
    times its measured weakness (mastery_factor of the mean mastery of its tested topics), raised
    by 10% per open gap (to 50%), times how long it has gone without a block: a quarter right
    after its own block, back to full after four other blocks; a domain never yet a theme counts
    in full. No chance involved; ties go to blueprint order. The theme of the block just finished
    is not proposed again straight away. A small domain gets a short block (block_length)."""
    bp = st["blueprint"]
    eff = domain_weights(st)
    sizes = {d: len((info or {}).get("topics") or {}) for d, info in bp.items()}
    pool = [d for d in bp if eff.get(d, 0) > 0 and sizes[d]] or [d for d in bp if sizes[d]]
    last = (st.get("block") or {}).get("theme") if isinstance(st.get("block"), dict) else None
    skip = set(exclude) | ({last} if last else set())
    if last and not int(st["block"].get("round") or 0) and st.get("blocks"):
        skip.add(
            st["blocks"][-1].get("theme")
        )  # a block chosen but not begun: the one before it was the last
    pool = [d for d in pool if d not in skip] or [d for d in pool if d not in set(exclude)] or pool
    if not pool:
        return None
    themes = [b.get("theme") for b in st["blocks"]] + ([last] if last else [])
    tested, open_gaps = {}, {}
    for t in st["topics"].values():
        if isinstance(t.get("mastery"), (int, float)):
            tested.setdefault(t.get("domain"), []).append(float(t["mastery"]))
    for g in st["gaps"]:
        d = topic_domain(st, g.get("topic") or "")
        open_gaps[d] = open_gaps.get(d, 0) + 1

    def since(d):  # blocks begun since d's own; None if d was never a theme
        return themes[::-1].index(d) + 1 if d in themes else None

    def score(d):
        rest = min(since(d) or THEME_REST_BLOCKS, THEME_REST_BLOCKS) / float(THEME_REST_BLOCKS)
        mean = sum(tested[d]) / len(tested[d]) if tested.get(d) else None
        return eff.get(d, 0) * mastery_factor(mean) * (1 + 0.1 * min(open_gaps.get(d, 0), 5)) * rest

    order = list(bp)
    ranking = sorted(pool, key=lambda d: (-round(score(d), 6), order.index(d)))
    best = ranking[0]
    why = []
    if tested.get(best):
        m = tested[best]
        why.append(
            "mean %.1f of 5 over %d topic%s tested"
            % (sum(m) / len(m), len(m), "" if len(m) == 1 else "s")
        )
    else:
        why.append("nothing tested yet")
    if open_gaps.get(best):
        why.append("%d open gap%s" % (open_gaps[best], "" if open_gaps[best] == 1 else "s"))
    n = since(best)
    why.append(
        "not yet a theme"
        if n is None
        else "last a theme %d block%s ago" % (n, "" if n == 1 else "s")
    )
    return {
        "theme": best,
        "reason": "%s: %s" % (domain_name(st, best), ", ".join(why)),
        "ranking": ranking,
    }


def next_block(st):
    """(block, starts): the block the next round belongs to, with `round` the rounds already
    recorded in it, and whether that round starts it. A ledger with no block (written before
    blocks, or new) or with a finished one gets a new block on the proposed theme; it is only
    written to the ledger when its first round is recorded (advance_block), so planning reads
    only. (None, False) for a ledger with no blueprint."""
    b = block_open(st)
    if b:
        return dict(
            b, round=int(b.get("round") or 0), length=int(b.get("length") or BLOCK_LENGTH)
        ), False
    p = propose_theme(st)
    if not p:
        return None, False
    return {
        "theme": p["theme"],
        "round": 0,
        "length": block_length(st, p["theme"]),
        "started": None,
        "chosen": "auto",
        "reason": p["reason"],
    }, True


def start_block(st, theme, chosen="auto", reason=None, length=None):
    """Make `theme` the ledger's block, at round 0, filing the block it replaces under `blocks`
    if any round was recorded in it. `chosen` says who picked the theme: "auto" or "learner".
    `length` defaults to the theme's block_length."""
    if theme not in st["blueprint"]:
        die("unknown domain %r: the theme must be one of %s" % (theme, ", ".join(st["blueprint"])))
    old = st.get("block")
    if isinstance(old, dict) and old.get("theme") and int(old.get("round") or 0) > 0:
        st["blocks"].append(
            {k: old.get(k) for k in ("theme", "started", "last", "round", "length", "chosen")}
        )
        st["blocks"] = st["blocks"][-CAP_BLOCKS:]
    length = block_length(st, theme) if length is None else length
    st["block"] = {
        "theme": theme,
        "round": 0,
        "length": int(length),
        "started": None,
        "last": None,
        "chosen": chosen,
        "reason": reason,
    }
    return st["block"]


def advance_block(st, rdate):
    """Count a round recorded on `rdate` in the block, starting the next block first when the
    ledger has none open. Call it before the round is applied: the proposed theme then is the one
    the round was planned on. Returns what the session entry keeps: theme, round, length."""
    b, starts = next_block(st)
    if b is None:
        return None
    b = (
        start_block(st, b["theme"], b.get("chosen") or "auto", b.get("reason"), b["length"])
        if starts
        else st["block"]
    )
    b["round"] = int(b.get("round") or 0) + 1
    b["length"] = int(b.get("length") or BLOCK_LENGTH)
    b["started"] = b.get("started") or iso(rdate)
    b["last"] = iso(rdate)
    return {"theme": b["theme"], "round": b["round"], "length": b["length"]}


def block_status(st):
    """The block as the learner may see it before the next round: theme, position and the line."""
    b, starts = next_block(st)
    if b is None:
        return None
    out = {
        "theme": b["theme"],
        "name": domain_name(st, b["theme"]),
        "round": b["round"] + 1,
        "length": b["length"],
        "starts": starts or b["round"] == 0,
    }  # round 0: chosen, not yet begun
    out["line"] = block_line(st, out)
    return out


# ---- changing the theme (issue #17)


def block_end(st):
    """After the last round of a block: the proposal for the next one, with the one line to tell
    the learner (theme, reason, how to change it). None while the block has rounds to come."""
    b = st.get("block")
    if not isinstance(b, dict) or not b.get("theme") or block_open(st):
        return None
    p = propose_theme(st)
    if not p:
        return None
    return {
        "finished": domain_name(st, b["theme"]),
        "theme": p["theme"],
        "name": domain_name(st, p["theme"]),
        "reason": p["reason"],
        "line": 'Block finished: %s. Next block: %s. To change it, say "pick another" or name an area.'
        % (domain_name(st, b["theme"]), p["reason"]),
    }


def find_domain(st, text):
    """The blueprint domain the learner named: its id, its name, or a part of either that fits
    one domain only."""
    bp = st["blueprint"]
    want = (text or "").strip().lower()
    names = {d: str((info or {}).get("name") or d).lower() for d, info in bp.items()}
    alias = canon_domain(st, want.upper())  # a merged area's old code (EMRG) names its area
    hits = [d for d in bp if want and (d.lower() == want or names[d] == want or d == alias)] or [
        d for d in bp if want and (want in names[d] or d.lower().startswith(want))
    ]
    if len(hits) != 1:
        die(
            "%s domain for %r: the theme must be one of %s"
            % (
                "more than one" if hits else "no",
                text,
                "; ".join("%s (%s)" % (d, domain_name(st, d)) for d in (hits or bp)),
            )
        )
    return hits[0]


def change_theme(st, theme=None, another=False):
    """The learner changes the theme, at the end of a block or in the middle of one: `theme` is
    the domain they named, `another` asks for the next proposal instead. The block the next
    round would have belonged to is replaced by a new one at round 0 (start_block files it if
    any round was recorded in it). Themes turned down with "pick another" are remembered until
    the new block's first round, so asking again moves on down the ranking.
    Returns {"changed", "was", "reason"}. Any area with topics can be named; a small one gets a
    short block (block_length)."""
    cur, _ = next_block(st)
    if cur is None:
        die("the ledger has no blueprint: there is no theme to change")
    old = st.get("block") if isinstance(st.get("block"), dict) else {}
    is_open = block_open(st) is not None
    pending = is_open and int(old.get("round") or 0) == 0
    was = {
        "theme": cur["theme"],
        "name": domain_name(st, cur["theme"]),
        "round": int(cur.get("round") or 0),
        "length": cur["length"],
        "begun": is_open and not pending,
    }
    declined = [d for d in (old.get("declined") or []) if d != cur["theme"]] if pending else []
    if another:
        declined.append(cur["theme"])
        p = propose_theme(st, exclude=declined)
        if p["theme"] in declined:  # every domain turned down: start again from the top
            declined = [cur["theme"]]
            p = propose_theme(st, exclude=declined)
        theme, reason = p["theme"], p["reason"]
    else:
        theme = find_domain(st, theme)
        n = len((st["blueprint"].get(theme) or {}).get("topics") or {})
        if not n:
            die(
                "%s has no topics in the blueprint, so it cannot be a theme"
                % domain_name(st, theme)
            )
        if theme == cur["theme"] and is_open:
            return {"changed": False, "was": was, "reason": old.get("reason")}
        reason = "%s: your choice" % domain_name(st, theme)
    b = start_block(st, theme, "learner", reason)
    if declined:
        b["declined"] = declined
    return {"changed": theme != cur["theme"] or not is_open, "was": was, "reason": reason}


def block_mix(shorts, n, backlog=False):
    """How many of a round's `shorts` short questions go to the theme, to due repeats and to the
    wildcard in round `n` of a block. The shares (60/25/15) are met over the block, not in each
    round: with three short questions a round would otherwise never have a wildcard. Round n gets
    what the first n rounds are owed (largest remainder) less what the first n-1 were given.
    With a large `backlog` (BACKLOG_SHARES, issue #79) the theme hands the repeats what the
    difference of the two shares owes the first n rounds (rounded up, so the first round of a
    backlog gains at once) less what the first n-1 were owed; the wildcard is untouched, so its
    share over the block holds however often the backlog comes and goes."""

    def owed(k):
        quota = [shorts * k * pct for _, pct in BLOCK_SHARES]
        got = [q // 100 for q in quota]
        for i in sorted(range(len(got)), key=lambda i: (-(quota[i] % 100), i))[
            : shorts * k - sum(got)
        ]:
            got[i] += 1
        return got

    mix = [max(0, a - b) for a, b in zip(owed(max(1, n)), owed(max(1, n) - 1))]
    while sum(mix) > shorts:
        mix[mix.index(max(mix))] -= 1
    mix[0] += shorts - sum(mix)
    mix = {name: mix[i] for i, (name, _) in enumerate(BLOCK_SHARES)}
    if backlog:
        extra = dict(BACKLOG_SHARES)["repeat"] - dict(BLOCK_SHARES)["repeat"]

        def ceil_owed(k):
            return -(-shorts * k * extra // 100)

        shift = min(mix["theme"], ceil_owed(max(1, n)) - ceil_owed(max(1, n) - 1))
        mix["theme"] -= shift
        mix["repeat"] += shift
    return mix


def next_case_format(st):
    """The format the next round's case takes: the setting, alternating when asked to, and one
    step when the session is too short for an unfolding case."""
    cfg = st["config"]
    fmt = cfg["case_format"]
    if fmt == "alternate":
        last_fmt = next(
            (s.get("format") for s in reversed(st["sessions"]) if s.get("format")), None
        )
        fmt = "discriminate" if last_fmt == "unfolding" else "unfolding"
    if int(cfg["session_minutes"]) <= 12 and fmt == "unfolding":
        fmt = "discriminate"
    return fmt


def round_minutes(mcqs, focused, case, fmt="unfolding"):
    """The estimate for a round of this mix, feedback included (MINUTES_PER)."""
    return (
        MINUTES_PER["mcq"] * int(mcqs or 0)
        + MINUTES_PER["focused"] * int(focused or 0)
        + (MINUTES_PER.get(fmt, MINUTES_PER["unfolding"]) if case else 0)
    )


def median(values):
    v = sorted(values)
    return (
        None
        if not v
        else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2.0)
    )


def round_timing(stamps):
    """The measured time of a round from its stamps, [{"what", "at"}, …] in any order:
    {"started_at", "ended_at", "minutes", "timing": {"answering", "waiting", "reading",
    "idle_cut"}} in minutes, or None with fewer than two usable stamps.

    A stamp is a message from the learner arriving (`start`, `answer:<part>`, `close`), a
    message going out (`sent:<part>`) or another step (`save`, `answer:notes`). The time
    after a message arrived, until the next one goes out, is the learner **waiting**; the time
    after one went out is the learner's: **reading** after the final feedback, **answering**
    after anything else. The short questions' feedback and the case go out in one message, so
    the time after it is answering, less the time its words take to read (READING_WPM, at most
    half). A stretch between two stamps longer than IDLE_GAP_MINUTES counts for that long; the
    rest is `idle_cut`. The round ends when the reflection arrives."""
    events = []
    for i, e in enumerate(stamps or []):
        t = parse_stamp(e.get("at")) if isinstance(e, dict) else None
        if t and isinstance(e.get("what"), str):
            w = e["what"]  # at the same second: the start, then what arrived, then what went out
            events.append((t, 0 if w == "start" else 2 if w.startswith("sent:") else 1, i, w, e))
    whats = [ev[3] for ev in events]
    # `save` stands for the final feedback only where nothing else says when that went out
    events = sorted(
        (ev[0], ev[1:3], ev[3], ev[4])
        for ev in events
        if not (ev[3] == "save" and "sent:feedback" in whats)
    )
    seen, kept = set(), []
    for ev in events:  # the first of each step counts: a command run again changes nothing
        w = ev[2]
        if w in seen and (w.startswith("sent:") or w in ("start", "save", "close")):
            continue
        seen.add(w)
        kept.append(ev)
        if w in ("close", "answer:reflection"):
            break  # the reflection arrived: the round ends here
    if len(kept) < 2:
        return None
    has_case = any(w in ("answer:case", "answer:final", "sent:stage2", "sent:case") for w in whats)
    final = "feedback" if "sent:feedback" in whats or has_case else "questions_feedback"
    cap = IDLE_GAP_MINUTES * 60.0
    secs = {"answering": 0.0, "waiting": 0.0, "reading": 0.0, "idle_cut": 0.0}
    mode, words = "waiting", None
    for (t0, _, w, e), (t1, _, _, _) in zip(kept, kept[1:]):
        if w.startswith("sent:"):
            part = w[5:]
            mode = "reading" if part in (final, "close") else "answering"
            words = e.get("words") if part == "questions_feedback" and mode == "answering" else None
        elif w == "save" and "sent:feedback" not in whats and mode == "waiting":
            mode, words = (
                "reading",
                None,
            )  # no stamp for the final feedback: it was out when it was saved
        elif w == "start" or (w.startswith("answer:") and w != "answer:notes") or w == "close":
            mode, words = "waiting", None
        gap = max(0.0, (t1 - t0).total_seconds())
        counted = min(gap, cap)
        secs["idle_cut"] += gap - counted
        if mode == "answering" and isinstance(words, (int, float)) and words > 0:
            read = min(counted / 2.0, words * 60.0 / READING_WPM)
            secs["reading"] += read
            counted -= read
            words = None  # read once
        secs[mode] += counted
    active = secs["answering"] + secs["waiting"] + secs["reading"]
    return {
        "started_at": kept[0][3]["at"],
        "ended_at": kept[-1][3]["at"],
        "minutes": max(1, int(round(active / 60.0))),
        "timing": {k: round(v / 60.0, 1) for k, v in secs.items()},
    }


def is_timed(sess):
    """A session whose minutes were measured from stamps. Sessions of older versions are not:
    they have no `timing`, and their minutes were the time from start to end capped at 180
    (LEGACY_MINUTES_CAP), which a session left open reached."""
    m, t = sess.get("minutes"), sess.get("timing")
    if not isinstance(t, dict) or not isinstance(m, (int, float)) or isinstance(m, bool):
        return False
    return m >= TIMED_MIN_MINUTES and not (m == LEGACY_MINUTES_CAP and t.get("answering") is None)


def session_default_minutes(sess):
    """What MINUTES_PER gives for the items a past session had."""
    fmt = sess.get("format")
    return round_minutes(
        sess.get("mcqs"), sess.get("focused"), fmt in ("unfolding", "discriminate"), fmt
    )


def timed_rounds(st):
    """The last timed rounds (at most PACE_FULL_ROUNDS), oldest first."""
    rounds = [
        s for s in st["previous"] + st["sessions"] if is_timed(s) and session_default_minutes(s) > 0
    ]
    return rounds[-PACE_FULL_ROUNDS:]


def pace(st):
    """How the learner's measured rounds compare with the defaults:
    {"rounds": n, "own": f, "factor": b, "median_minutes": m}.

    Minutes are measured per round, not per item, so they are not shared out among item
    types: each timed round gives one number, its minutes over what MINUTES_PER gives for its
    own mix, and `own` is the median of those over the last timed rounds. `factor` is what
    every estimate is multiplied by: 1 (the defaults) with no timed round, moving a tenth of
    the way to `own` with each timed round, and `own` itself from PACE_FULL_ROUNDS."""
    rounds = timed_rounds(st)
    n = len(rounds)
    if not n:
        return {"rounds": 0, "own": None, "factor": 1.0, "median_minutes": None}
    own = median(
        [
            min(
                PACE_LIMITS[1],
                max(PACE_LIMITS[0], s["minutes"] / float(session_default_minutes(s))),
            )
            for s in rounds
        ]
    )
    w = min(n, PACE_FULL_ROUNDS) / float(PACE_FULL_ROUNDS)
    return {
        "rounds": n,
        "own": round(own, 3),
        "factor": round(1.0 + w * (own - 1.0), 3),
        "median_minutes": int(round(median([s["minutes"] for s in rounds]))),
    }


def paced(minutes, factor):
    """An estimate at the learner's pace, in whole minutes (the default itself at factor 1)."""
    return minutes if factor == 1.0 else int(round(minutes * factor))


def based_on(n):
    """How an estimate that uses the learner's own times says so; None for the defaults."""
    return (
        None
        if not n
        else "based on your last round"
        if n == 1
        else "based on your last %d rounds" % n
    )


def mix_estimate(st):
    """(the round mix in force, the minutes a round of it is estimated to take at the learner's
    pace, the number of timed rounds that pace rests on)."""
    mix = plan_counts(st)
    mix["case"] = bool(mix["case"])
    p = pace(st)
    return (
        mix,
        paced(
            round_minutes(mix["mcqs"], mix["focused"], mix["case"], next_case_format(st)),
            p["factor"],
        ),
        p["rounds"],
    )


def time_hint(st):
    """Once HINT_MIN_ROUNDS rounds are timed: {"text", "median", "budget", "rounds", "drop",
    "saves"}, the sentence the close and the page show. Over budget, it names the one change
    to the mix in force (some MCQs, some focused questions, the case, or a one-step case) that
    brings a round nearest the budget, at the learner's own pace; None before that."""
    p = pace(st)
    if p["rounds"] < HINT_MIN_ROUNDS:
        return None
    budget = int(st["config"]["session_minutes"])
    med = p["median_minutes"]
    out = {"median": med, "budget": budget, "rounds": p["rounds"], "drop": None, "saves": None}
    if med <= budget:
        out["text"] = "Your rounds take a median of %d min, within your budget of %d." % (
            med,
            budget,
        )
        return out
    mix, fmt, own = mix_estimate(st)[0], next_case_format(st), p["own"]
    now = round_minutes(mix["mcqs"], mix["focused"], mix["case"], fmt) * own
    items = mix["mcqs"] + mix["focused"] + (1 if mix["case"] else 0)
    options = []  # (minutes saved, what to say), smallest change first
    for key, one, many in (
        ("mcqs", "MCQ", "MCQs"),
        ("focused", "focused question", "focused questions"),
    ):
        per = MINUTES_PER["mcq" if key == "mcqs" else "focused"] * own
        for k in range(1, mix[key] + 1):
            if items - k >= 1:
                options.append(
                    (k * per, "dropping %s" % ("one %s" % one if k == 1 else "%d %s" % (k, many)))
                )
    if mix["case"]:
        if fmt == "unfolding":
            options.append(
                (
                    (MINUTES_PER["unfolding"] - MINUTES_PER["discriminate"]) * own,
                    "a one-step case instead of an unfolding one",
                )
            )
        if items > 1:
            options.append((MINUTES_PER[fmt] * own, "dropping the case"))
    text = "Your rounds take a median of %d min against your budget of %d" % (med, budget)
    if options:
        saves, what = min(options, key=lambda o: abs(now - o[0] - budget))
        out["drop"], out["saves"] = what, int(round(saves))
        text += "; %s would save about %d min" % (what, out["saves"])
    out["text"] = text + "."
    return out


def all_sessions_for_novelty(state):
    """(cases, stems) from current and previous sessions, oldest first."""
    cases, stems = [], []
    for s in state["previous"] + state["sessions"]:
        if s.get("case"):
            c = dict(s["case"])
            c["id"] = s.get("id")
            c["date"] = s.get("date")
            cases.append(c)
        for it in s.get("items") or []:
            if it.get("type") in ("mcq", "focused") and it.get("stem"):
                x = {
                    "id": s.get("id"),
                    "date": s.get("date"),
                    "topic": it.get("topic"),
                    "kind": it["type"],
                    "stem": it["stem"],
                }
                for k in ("subtopic", "aspect"):
                    if it.get(k):
                        x[k] = it[k]
                stems.append(x)
    return cases, stems


# ---------------------------------------------------------------- the plan of a round (issue #85: in three parts)
#
# plan_round = eligibility (Eligible: which topics may come in, and in what order of urgency) +
# slotting (slotted: each slot of the round filled, by the block's shares) + the author's brief
# (briefed: what each item is to be written on, and the plan around it). One random generator
# runs through slotting and the brief, in that order, so a seed gives the same plan.

# The one-off options of a round's plan (`start`, and none for `prepare`): (name, default, type).
# The command line takes them as --mcqs N, --focused N, --domain D, --seed N and the flags.
PLAN_OPTIONS = (
    ("focused", None, int),
    ("mcqs", None, int),
    ("domain", None, str),
    ("seed", None, int),
    ("allow_repeat", False, bool),
    ("no_drill", False, bool),
    ("force_drill", False, bool),
    ("no_new", False, bool),
    ("no_case", False, bool),
    ("case", False, bool),
)  # the case this round, also on an Economy round without it (#93)


def plan_options(given=None):
    """The plan options as a plain dict, each at its default unless `given` (a dict, or anything
    with the options as attributes, such as parsed command-line arguments) sets it."""
    get = given.get if isinstance(given, dict) else (lambda k, d: getattr(given, k, d))
    return {name: get(name, default) for name, default, _ in PLAN_OPTIONS}


def plan_options_given(given):
    """Was any one-off plan option given (then a prepared round, written without them, does not fit)?"""
    opts = plan_options(given)  # a number counts when given, a domain or a flag when set
    return any(
        opts[name] is not None if kind is int else bool(opts[name])
        for name, _, kind in PLAN_OPTIONS
    )


def round_size(st, opts):
    """(case, mcqs, focused): the round's counts, the mix in force unless an option changes it."""
    mix = plan_counts(st)
    if opts["case"] and opts["no_case"]:
        die("--case and --no-case cannot both be given")
    n_case = 0 if opts["no_case"] else 1 if opts["case"] else mix["case"]
    n_mcqs = opts["mcqs"] if opts["mcqs"] is not None else mix["mcqs"]
    n_focused = opts["focused"] if opts["focused"] is not None else mix["focused"]
    for name, v in (("--mcqs", n_mcqs), ("--focused", n_focused)):
        lo, hi = ROUND_LIMITS[name[2:]]
        if not lo <= v <= hi:
            die("%s must be between %d and %d" % (name, lo, hi))
    if n_case + n_mcqs + n_focused == 0:
        die("the round would be empty: ask for at least one MCQ, focused question or the case")
    return n_case, n_mcqs, n_focused


def pick_weighted(rng, pool):
    """One entry of `pool` ([(weight, …)]) drawn by weight, or None when nothing weighs."""
    total = sum(w for w, _, _ in pool)
    if total <= 0:
        return None
    x, acc = rng.uniform(0, total), 0.0
    for item in pool:
        acc += item[0]
        if x <= acc:
            return item
    return pool[-1]


class Eligible:
    """Eligibility, the first part of a plan of ledger `st` as of `today`: the block and its
    theme (none in a one-off --domain round), the topics held back (rest: tested in the last few
    days; the drill-down limit: in each of the last rounds; the pause of a theme topic missed in
    two rounds of its block; retired; outside a one-off domain), then what waits: the due topics
    by urgency (`due_ids`) and the gaps ready for their retest (`gap_ids`). Also what new material
    there is (by domain weight) and the reasons the author is given."""

    def __init__(self, st, opts, today):
        self.st, self.today = st, today
        self.topics = topics = st["topics"]
        self.bpt = bpt = bp_topics(st)
        self.live = bp_live_topics(st)
        self.eff = domain_weights(st)
        self.pull = new_topic_weights(st, self.eff)
        self.log = log = st["sessions"]
        self.allow_repeat = opts["allow_repeat"]
        self.restrict = restrict = (
            canon_domain(st, opts["domain"].upper()) if opts["domain"] else None
        )
        # The block this round belongs to. Its theme steers the round unless the learner asked for a
        # one-off domain round (--domain), which still counts as a round of the block.
        self.block = block = block_status(st)
        self.theme = theme = block["theme"] if block and not restrict else None
        # A large backlog (issue #79): topics whose date has come, counted as `status` counts them.
        self.overdue = sum(
            1 for t in topics.values() if parse_date(t.get("due")) and parse_date(t["due"]) <= today
        )
        self.backlog = bool(theme) and self.overdue >= BACKLOG_OVERDUE

        # Tested in the last few days: left to rest, whatever its due date says (a ledger written by
        # an older version can hold a topic due the day after a miss).
        self.resting = {
            tid
            for tid, t in topics.items()
            if parse_date(t.get("last")) and (today - parse_date(t["last"])).days < MIN_RETURN_DAYS
        }
        # In each of the last two rounds: left out of this one, due or not (the drill-down limit).
        self.history = history = st["previous"] + log
        last_rounds = [set(s.get("topics") or []) for s in history[-DRILLDOWN_MAX_ROUNDS:]]
        self.drilled = (
            set.intersection(*last_rounds) if len(last_rounds) == DRILLDOWN_MAX_ROUNDS else set()
        )
        # A theme topic missed when it was seen in two rounds of the block waits for its date (the
        # pause, issue #79): no gap retest or revisit brings it back sooner, as with the learner's
        # stop (issue #75); in a one-off --domain round of the block too.
        self.paused = {
            tid
            for tid, t in topics.items()
            if block
            and topic_domain(st, tid, bpt) == block["theme"]
            and (parse_date(t.get("due")) or today) > today
            and t.get("history")
            and not answered_well(t["history"][-1][1], t["history"][-1][3])
            and block_rounds_on(st, tid, block) >= DRILLDOWN_BLOCK_ROUNDS
        }
        self.recent = set()
        for s in log[-3:]:
            self.recent.update(s.get("topics") or [])
        self.recent_domains = [
            topic_domain(st, t, bpt) for s in log[-10:] for t in (s.get("topics") or [])
        ]

        self.gaps_by_topic = gaps_by_topic = {g["topic"]: g for g in st["gaps"] if g.get("topic")}
        gap_rank = self.gap_rank
        due = []
        for tid, t in topics.items():
            nd = parse_date(t.get("due"))
            if nd and nd <= today and self.allowed(tid):
                urgency = 0 if t.get("calibration") in ("overconfident", "confident_error") else 1
                g = gaps_by_topic.get(tid)
                due.append(
                    (
                        (
                            urgency,
                            gap_rank(g) if g else 9,
                            -(today - nd).days,
                            t.get("mastery") if t.get("mastery") is not None else 0,
                        ),
                        tid,
                    )
                )
        due.sort()
        self.due_ids = due_ids = [tid for _, tid in due]

        self.gap_ids = gap_ids = []
        for tid, g in sorted(
            gaps_by_topic.items(), key=lambda kv: (gap_rank(kv[1]), kv[1].get("date") or "")
        ):
            if tid in due_ids or not self.allowed(tid):
                continue
            # One targeted re-test of a gap that no item has tested since it was written, once the
            # gap is a few days old; after that the gap comes back with its topic's spacing.
            gd = parse_date(g.get("date"))
            if gap_awaits_retest(g) and (
                gd is None or (today - gd).days >= MIN_RETURN_DAYS or self.allow_repeat
            ):
                gap_ids.append(tid)
            # A gap of the theme whose topic was last tested under another theme: the pause it was
            # given outside the theme ends with its domain's block (also after a change of theme).
            elif (
                theme
                and topics.get(tid, {}).get("domain") == theme
                and theme
                != next(
                    (
                        (s.get("block") or {}).get("theme")
                        for s in reversed(history)
                        if tid in (s.get("topics") or [])
                    ),
                    theme,
                )
            ):
                gap_ids.append(tid)

    def allowed(self, tid):
        if tid in self.bpt and tid not in self.live:  # retired from the blueprint: never planned
            return False
        if (
            tid in self.resting or tid in self.drilled or tid in self.paused
        ) and not self.allow_repeat:
            return False
        if self.restrict and topic_domain(self.st, tid, self.bpt) != self.restrict:
            return False
        return True

    @staticmethod
    def gap_rank(g):
        src = g.get("source") or []
        src = [src] if isinstance(src, str) else src
        if "misconception" in src:
            return 0
        if "self" in src:
            return 1
        if "transfer" in src:
            return 2
        return 3

    def dom(self, tid):
        return topic_domain(self.st, tid, self.bpt)

    def new_candidates(self):
        pool = []
        for tid, info in self.bpt.items():
            d = info["domain"]
            if tid in self.topics or tid in self.recent or not self.allowed(tid):
                continue
            w = self.pull.get(tid, 0.0) / (1.0 + self.recent_domains.count(d))
            if w > 0:
                pool.append((w, tid, d))
        return pool

    def domain_only_candidates(self, exclude):
        pool = []
        for d, w in self.eff.items():
            if d in exclude or (self.restrict and d != self.restrict):
                continue
            w = w / (1.0 + self.recent_domains.count(d))
            if w > 0:
                pool.append((w, None, d))
        return pool

    def label_of(self, tid):
        return (self.topics.get(tid) or {}).get("label") or (self.bpt.get(tid) or {}).get("label")

    def reason_for(self, tid, code):
        t = self.topics.get(tid) or {}
        if code == "due":
            text = "spaced review due %s" % t.get("due")
            if t.get("mastery") is not None:
                text += "; last %s/5 on %s" % (t.get("mastery"), t.get("last"))
            if t.get("calibration") in ("overconfident", "confident_error"):
                text += "; flagged %s last time" % t["calibration"].replace("_", " ")
            g = self.gaps_by_topic.get(tid)
            if g:
                text += "; open gap: %s" % clip(g.get("gap"), 240)
            return text
        if code == "gap":
            g = self.gaps_by_topic.get(tid) or {}
            src = g.get("source") or []
            return "open gap (%s) from %s: %s" % (
                ", ".join([src] if isinstance(src, str) else src),
                g.get("date"),
                clip(g.get("gap"), 240),
            )
        if code == "new":
            if self.theme and self.dom(tid) == self.theme:
                return "not yet tested; in the block's theme"
            return (
                "not yet tested; chosen by domain weight (blueprint, your self-ratings, emphasis)"
            )
        if code == "revisit":
            text = (
                "the block's theme; tested before, not yet due (last %s/5 on %s): "
                "ask about another decision point of the topic" % (t.get("mastery"), t.get("last"))
            )
            return text
        return code


def slotted(st, el, size, opts, rng):
    """Slotting, the second part of a plan: the case first (a block's case on its theme), then the
    short questions, focused before MCQs. In a block each short slot draws on one share (repeat,
    theme, wildcard: block_mix) and a share with nothing to give passes its slot on; outside a
    block (a one-off domain round) they take what is due, then the gaps, then something new.
    Items of the round stay apart (unrelated topics, other domains where they can). Returns
    (the items chosen, the block's mix or None)."""
    n_case, n_mcqs, n_focused = size
    cfg = st["config"]
    topics, bpt, live, eff, log, today = el.topics, el.bpt, el.live, el.eff, el.log, el.today
    restrict, block, theme, backlog = el.restrict, el.block, el.theme, el.backlog
    due_ids, gap_ids = el.due_ids, el.gap_ids
    allowed, dom, label_of, reason_for = el.allowed, el.dom, el.label_of, el.reason_for
    new_candidates, domain_only_candidates = el.new_candidates, el.domain_only_candidates

    def weighted_pick(pool):
        return pick_weighted(rng, pool)

    labels = {tid: {"label": label_of(tid) or ""} for tid in set(bpt) | set(topics)}
    refs = blueprint_refs(labels)

    def related(a, b):
        if not a or not b:
            return False
        if a == b:
            return True
        ra_t, ra_d = refs.get(a, (set(), set()))
        rb_t, rb_d = refs.get(b, (set(), set()))
        da, db = topic_domain(st, a, bpt), topic_domain(st, b, bpt)
        if b in ra_t or a in rb_t or (ra_t & rb_t) or db in ra_d or da in rb_d:
            return True
        return bool(significant_tokens(labels[a]["label"]) & significant_tokens(labels[b]["label"]))

    chosen, used_topics, used_domains, case_topics, case_domains = [], set(), [], [], []

    def mcq_ok(tid, domain, level):
        if tid in used_topics:
            return False
        if tid and any(related(tid, c) for c in case_topics):
            return False
        shared = bool(restrict) or domain == theme  # a domain several items of the round may share
        if level <= 1 and not shared and domain in case_domains:
            return False
        if level == 0 and not shared and domain in used_domains:
            return False
        if (
            level <= 1
            and tid
            and any(
                related(tid, c["topic"]) for c in chosen if c["slot"] != "case" and c.get("topic")
            )
        ):
            return False
        return True

    def take(slot, level=0, new_only=False):
        sources = () if new_only else ((due_ids, "due"), (gap_ids, "gap"))
        for source, code in sources:
            for tid in source:
                if tid in used_topics:
                    continue
                d = topic_domain(st, tid, bpt)
                if slot != "case" and not mcq_ok(tid, d, level):
                    continue
                return {
                    "slot": slot,
                    "topic": tid,
                    "label": label_of(tid),
                    "domain": d,
                    "reason_code": code,
                    "reason": reason_for(tid, code),
                }
        pool = new_candidates()
        if slot != "case":
            pool = [x for x in pool if mcq_ok(x[1], x[2], level)]
        pick = weighted_pick(pool)
        if pick:
            return {
                "slot": slot,
                "topic": pick[1],
                "label": label_of(pick[1]),
                "domain": pick[2],
                "reason_code": "new",
                "reason": reason_for(pick[1], "new"),
            }
        excl = set(case_domains if slot != "case" and not restrict else [])
        if slot != "case" and level == 0:
            excl |= set(used_domains)
        pick = weighted_pick(domain_only_candidates(excl))
        if pick:
            return {
                "slot": slot,
                "topic": None,
                "domain": pick[2],
                "reason_code": "new_in_domain",
                "reason": "under-sampled domain; choose a specific untested topic in it"
                + ("" if slot == "case" else ", unrelated to the case"),
            }
        return None

    def separation(item, level):
        return (
            "no case this round; unrelated to the other questions"
            if not case_topics
            else "same domain as the case (the block's theme), unrelated topic"
            if item["domain"] in case_domains and item["domain"] == theme
            else "same domain as the case (domain round), unrelated topic"
            if item["domain"] in case_domains
            else "other domain"
            if level == 0
            else "other domain than the case"
        )

    def take_short(slot, new_only=False):
        for level in (0, 1, 2):
            if level == 2 and not restrict and [d for d in eff if d not in case_domains]:
                break
            item = take(slot, level, new_only)
            if item:
                item["separation"] = separation(item, level)
                return item
        return None

    # ---- a round of a themed block: each slot draws on one share (theme, repeat, wildcard)

    def fits(slot, tid, d, level):
        return tid not in used_topics and (slot == "case" or mcq_ok(tid, d, level))

    def entry(slot, tid, d, code, share):
        return {
            "slot": slot,
            "topic": tid,
            "label": label_of(tid),
            "domain": d,
            "share": share,
            "reason_code": code,
            "reason": reason_for(tid, code),
        }

    last_case = (log[-1].get("case") or {}).get("topic") if log else None

    def take_waiting(slot, level, share, where=None):
        """The most urgent due topic, then a gap ready for its retest. `where`: True for the
        theme only, False for the other domains only. The case is not on the topic of the last
        round's case while the theme has anything else to give (level 0)."""
        for source, code in ((due_ids, "due"), (gap_ids, "gap")):
            for tid in source:
                if where is not None and (dom(tid) == theme) != where:
                    continue
                if slot == "case" and level == 0 and tid == last_case:
                    continue
                if fits(slot, tid, dom(tid), level):
                    return entry(slot, tid, dom(tid), code, share)
        return None

    def take_new(slot, level, share, in_theme):
        pick = weighted_pick(
            [
                x
                for x in new_candidates()
                if (x[2] == theme) == in_theme and fits(slot, x[1], x[2], level)
            ]
        )
        return entry(slot, pick[1], pick[2], "new", share) if pick else None

    def take_theme(slot, level, new_first=False):
        """Theme material: what is due or awaits a retest in the theme, then an untested topic,
        then the theme topic tested longest ago (another decision point of it)."""
        item = None
        if not new_first:
            item = take_waiting(slot, level, "theme", True)
        item = item or take_new(slot, level, "theme", True)
        if not item and new_first:
            item = take_waiting(slot, level, "theme", True)
        if item:
            return item
        # a topic the learner stopped is not revisited before its date comes (issue #75)
        seen = sorted(
            (t.get("last") or "", t.get("mastery") if t.get("mastery") is not None else 0, tid)
            for tid, t in topics.items()
            if dom(tid) == theme
            and allowed(tid)
            and not (t.get("stopped") and (parse_date(t.get("due")) or today) > today)
        )
        for _, _, tid in seen:
            if slot == "case" and level == 0 and tid == last_case:
                continue
            if fits(slot, tid, theme, level):
                return entry(slot, tid, theme, "revisit", "theme")
        # no untested topic of the theme left for the author to choose (the others resting,
        # drilled or paused, or taken by this round's items left to the author): a short question
        # goes elsewhere rather than to a topic the limits hold back; the case stays on the theme
        untested = [
            tid
            for tid, i in live.items()
            if i["domain"] == theme and tid not in topics and tid not in used_topics
        ]
        tested_out = (
            slot != "case"
            and any(i["domain"] == theme for i in live.values())
            and len(untested)
            <= sum(1 for c in chosen if c.get("topic") is None and c.get("domain") == theme)
        )
        if (eff.get(theme, 0) > 0 or theme in bp_weights(st)) and not tested_out:
            return {
                "slot": slot,
                "topic": None,
                "domain": theme,
                "share": "theme",
                "reason_code": "new_in_domain",
                "reason": "the block's theme; choose a specific untested topic in it"
                + ("" if slot == "case" else ", unrelated to the case"),
            }
        return None

    def take_wildcard(slot, level):
        """Something new from outside the theme, by domain weight."""
        item = take_new(slot, level, "wildcard", False)
        if item:
            return item
        excl = set(case_domains) | {theme} | (set(used_domains) if level == 0 else set())
        pick = weighted_pick(domain_only_candidates(excl))
        if pick:
            return {
                "slot": slot,
                "topic": None,
                "domain": pick[2],
                "share": "wildcard",
                "reason_code": "new_in_domain",
                "reason": "under-sampled domain; choose a specific untested topic in it, unrelated to the case",
            }
        return None

    def take_share(slot, share, new_first=False):
        """A short question for one share. A share with nothing to give passes its slot on: a
        repeat or wildcard slot to the theme, and the theme to whatever the ledger has."""
        # a repeat slot goes first to what waits outside the theme: the theme's own slots take the rest
        for level, where in ((0, False), (1, False), (1, None)):
            item = (
                take_waiting(slot, level, "repeat", where)
                if share == "repeat"
                else take_wildcard(slot, level)
                if share == "wildcard" and where is False
                else None
            )
            if item:
                item["separation"] = separation(item, level)
                return item
        for level in (1, 2):
            item = take_theme(slot, level, new_first)
            if item:
                item["separation"] = separation(item, level)
                return item
        item = take_short(slot)
        if item:
            item["share"] = "repeat" if item["reason_code"] in ("due", "gap") else "wildcard"
        return item

    for _ in range(n_case):
        # the case of a block is always on its theme
        item = (take_theme("case", 0) or take_theme("case", 1)) if theme else None
        item = item or take("case")
        if item:
            chosen.append(item)
            used_topics.add(item["topic"])
            used_domains.append(item["domain"])
            case_topics.append(item["topic"])
            case_domains.append(item["domain"])

    def last_session_had_new():
        return bool(log) and any(v == "new" for v in (log[-1].get("why") or {}).values())

    # Short items: focused questions take the due and gap topics before the MCQs (free text shows
    # the reasoning on a re-tested decision point); the last short slot may be kept for a new topic.
    shorts = ["focused"] * n_focused + ["mcq"] * n_mcqs
    total = n_case + len(shorts)
    wants_new = int(cfg["new_topics_per_round"]) > 0 and not opts["no_new"]
    reserve_new = (
        wants_new and len(shorts) >= 1 and total >= 2 and (total >= 4 or not last_session_had_new())
    )
    mix = block_mix(len(shorts), block["round"], backlog) if theme else None
    # Due repeats take the first slots (the focused questions, when the round has them), then the
    # theme, then the wildcard.
    shares = (
        [
            name
            for name, _ in sorted(BLOCK_SHARES, key=lambda x: x[0] != "repeat")
            for _ in range(mix[name])
        ]
        if theme
        else [None] * len(shorts)
    )
    for i, (slot, share) in enumerate(zip(shorts, shares)):
        item = None
        if share:
            # the last theme slot is kept for new theme material when the round has nothing new yet
            last_theme = share == "theme" and "theme" not in shares[i + 1 :]
            item = take_share(
                slot,
                share,
                new_first=reserve_new
                and last_theme
                and not mix["wildcard"]
                and not any(c["reason_code"].startswith("new") for c in chosen),
            )
        else:
            if (
                reserve_new
                and i == len(shorts) - 1
                and not any(c["reason_code"].startswith("new") for c in chosen)
            ):
                item = take_short(slot, new_only=True)
            item = item or take_short(slot)
        if item:
            chosen.append(item)
            used_topics.add(item.get("topic"))
            used_domains.append(item["domain"])
    return chosen, mix


def briefed(st, el, chosen, mix, opts, rng):
    """The author's brief, the last part of a plan: the drill, the gap to retest, the sub-topic,
    the learner's position notes, what was already used, the aspect and the evidence depth of
    each item, and the plan around them (format, order, estimate, the settings the author writes
    to, the block). Returns the plan."""
    cfg, today = st["config"], el.today
    gaps_by_topic, block, backlog, overdue = el.gaps_by_topic, el.block, el.backlog, el.overdue
    fmt = next_case_format(st)

    drill = None
    active = [
        d for d in st["drills"] if not parse_date(d.get("until")) or parse_date(d["until"]) >= today
    ]
    cases = [c for c in chosen if c["slot"] == "case"]
    target = cases[0] if cases else next((c for c in chosen if c["slot"] == "focused"), None)
    if target is not None and target["slot"] == "focused":
        active = [d for d in active if d.get("code") not in FOCUSED_DRILLS_EXCLUDED]
    if active and target is not None and not opts["no_drill"]:
        d = active[rng.randrange(len(active))]
        if opts["force_drill"] or rng.random() < float(d.get("rate", 0.33)):
            drill = {
                "code": d.get("code"),
                "pattern": d.get("description") or d.get("code"),
                "how": (
                    "Build the case so this pattern is tempting but avoidable from the data "
                    "(case_design.md section 9). Keep it blind; reveal it in the feedback."
                    if target["slot"] == "case"
                    else "Build this focused question so the pattern is tempting but avoidable from "
                    "the vignette (case_design.md sections 9 and 11). Keep it blind; reveal it "
                    "in the feedback."
                ),
            }
            target["drill"] = drill

    for c in chosen:
        g = gaps_by_topic.get(c.get("topic"))
        if g:
            c["retest_gap"] = {
                "id": gap_ref(g),
                "gap": clip(g.get("gap"), CLIP_GAP),
                "how": "Write this item on the gap's decision point, in a new clinical context, and "
                "write the line 'retests: %s' in the item's key header (references/standards.md, "
                "rule 9). Only an item that says so, answered well, closes the gap." % gap_ref(g),
            }
    # two levels (issue #81): the topic (the disease) came by its schedule; the sub-topic rotates
    # within it, the gap's own sub-topic first, so a missed point comes back exactly
    sub_info = bp_subtopics(st)
    for c in chosen:
        sid, why = (
            choose_subtopic(st, c.get("topic"), gaps_by_topic.get(c.get("topic")))
            if c.get("topic")
            else (None, None)
        )
        if sid:
            info = sub_info[sid]
            c["subtopic"] = dict(
                {"id": sid, "label": info["label"], "why": why},
                **{k: info[k] for k in ("points", "aspects") if info.get(k)},
            )
            c["subtopic"]["how"] = (
                "Write this item on the sub-topic, on one of its decision points (or another of the same "
                "sub-topic), and write the line 'subtopic: %s' in the item's key header (references/standards.md, "
                "rule 9)."
                % sid
                + (" It retests the gap: ask about the gap's own point." if why == "gap" else "")
            )
    for c in chosen:
        notes = standing_positions(st, today, c.get("topic")) if c.get("topic") else []
        if notes:
            c["positions"] = {
                "notes": [position_for_round(p) for p in notes],
                "how": "The learner holds this position on that decision point (their words). Key no item "
                "on the disputed point, and write the kit so the learner is not marked down for it "
                "(references/standards.md, rule 12). Any other decision point of the topic is open.",
            }
    used_cases, used_stems = all_sessions_for_novelty(st)
    for c in chosen:
        same = [x for x in used_cases if x.get("topic") == c.get("topic")]
        same += [x for x in used_stems if x.get("topic") == c.get("topic")]
        if same:
            c["already_used"] = same[-12:]
    # Focused questions: suggest the aspect tested least recently, so rounds vary what is asked.
    last_seen = {a: -1 for a in FOCUSED_ASPECTS}
    for n, x in enumerate(used_stems):
        if x.get("kind") == "focused" and x.get("aspect") in last_seen:
            last_seen[x["aspect"]] = n
    taken = []
    for c in chosen:
        if c["slot"] != "focused":
            continue
        pref = (
            "diagnosis",
            "testing",
            "management",
            "interpretation",
            "disposition",
            "prevention",
            "prognosis",
        )
        options = [a for a in pref if a not in taken] or list(pref)
        weights = (c.get("subtopic") or {}).get("aspects") or {}
        if any(a in weights for a in options):
            # the sub-topic says which aspects matter most: each is asked in proportion to its
            # importance (the one furthest behind its share first)
            sid = c["subtopic"]["id"]
            asked = {
                a: sum(1 for x in used_stems if x.get("subtopic") == sid and x.get("aspect") == a)
                for a in weights
            }
            options = [a for a in options if a in weights]
            aspect = min(
                options,
                key=lambda a: ((asked[a] + 1) / max(weights[a], 0.01), last_seen[a], pref.index(a)),
            )
        else:
            aspect = min(options, key=lambda a: (last_seen[a], pref.index(a)))
        taken.append(aspect)
        c["aspect_hint"] = aspect
        c["aspect_note"] = (
            "Suggested aspect (least recently tested). If this item re-tests an open "
            "gap, ask about the gap's decision point instead, whatever its aspect."
        )
    for c in chosen:
        # the evidence depth the item earns if it is answered well (the first depth is not
        # written): the author prepares the notes for it; `answer` gives the examiner the figure
        d = evidence_depth(
            st,
            c.get("topic"),
            c.get("aspect_hint"),
            bool(c.get("retest_gap")),
            (c.get("subtopic") or {}).get("id"),
        )
        if d and d["level"] > 1:
            c["depth"] = dict(
                d,
                how="If this item is answered well its feedback goes to this depth: write "
                "the notes for it under 'Deeper' in the item's kit section and put its "
                "studies on the verification list (references/standards.md, rule 8).",
            )
    # the basis question (rule 14): drawn last, after the drill, so the rest of the plan is the
    # same with or without it; the candidates are marked for the author, never for the learner
    basis = basis_question_this_round(st, chosen, rng)
    if basis:
        for c in basis_candidates(chosen):
            c["basis_candidate"] = True
    order = cfg["item_order"]
    by_slot = {k: [c for c in chosen if c["slot"] == k] for k in ("case", "mcq", "focused")}
    present = (
        by_slot["mcq"] + by_slot["focused"] + by_slot["case"]
        if order != "case_first"
        else by_slot["case"] + by_slot["mcq"] + by_slot["focused"]
    )
    own_pace = pace(st)
    est = paced(
        round_minutes(len(by_slot["mcq"]), len(by_slot["focused"]), len(by_slot["case"]), fmt),
        own_pace["factor"],
    )
    plan = {
        "ok": True,
        "date": iso(today),
        "session_id": st.get("next_id"),
        "case_format": fmt if by_slot["case"] else None,
        "item_order": order,
        "presentation_order": [
            "%s %s" % (c["slot"], c.get("topic") or c.get("domain")) for c in present
        ],
        "counts": {
            "mcqs": len(by_slot["mcq"]),
            "focused": len(by_slot["focused"]),
            "case": len(by_slot["case"]),
        },
        "estimated_minutes": est,
        "lab_units": cfg["lab_units"],
        "blood_gas_units": cfg["blood_gas_units"],
        "session_minutes": cfg["session_minutes"],
        **guideline_context(st),
        "feedback_depth": cfg["feedback_depth"],
        "show_coding": cfg["show_coding"],
        "evidence_ladder": bool(effective_config(cfg)["evidence_ladder"]),
        **speed_settings(st),
        # with a usage preset other than full (issue #93): who writes the items and how far the
        # evidence check goes (author.md; absent: full, the examiner's model and the whole list)
        **(
            {
                "usage": {
                    k: v for k, v in usage_status(st).items() if k in ("mode", "author", "evidence")
                }
            }
            if usage_mode(cfg) != "full"
            else {}
        ),
        # listening (rule 8): whether the kits get a "## Listening" section, and whose shows
        "listening": listening_on(st),
        "podcast_sources": podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        ),
        # figures (ADR 0016): whether the kits get a "## Figures" section, and the caps of the usage mode
        "figures": figures_status(st),
        # the cards the author may write per item, by type (rule 13, standards_cards.md)
        "card_caps": card_caps(st),
        # the fact keys the learner already has cards for (#105): write only new facts, or mark
        # a card `update: yes` when the checked source now says something different; {} with
        # flashcards off (#113: no card is written)
        "card_facts": {} if caps_off(card_caps(st)) else card_facts_for_author(st),
        # the suspended cards to rewrite (#106, deck.md §5), each an update of its fact key: only
        # when there are any, and never with flashcards off
        **(
            {"cards_rewrite": cards_rewrite(st)}
            if cards_rewrite(st) and not caps_off(card_caps(st))
            else {}
        ),
        # the Under the hood note (rule 8): whether the last kit of the round holds one
        "under_the_hood": under_the_hood_this_round(st, chosen, basis),
        # the basis question (rule 14): None, or {why, how} for one of the items marked basis_candidate
        "basis_question": basis,
        # what the author pitches to (standards.md rule 4): the learner's own paragraphs, never
        # the labels derived from them
        "profile": dict(
            {k: st["profile"][k] for k in ("journey", "aim", "subspecialty", "practice_setting")},
            specialty=guideline_context(st)["specialty"],
        ),
        "recent_cases_any_topic": used_cases[-15:],
        # the block: `line` is what the learner is told (theme and position); `mix` is how this
        # round's short questions were shared out (None in a one-off domain round)
        "block": dict(
            block,
            mix=mix,
            **(
                {"backlog": {"overdue": overdue, "shares": dict(BACKLOG_SHARES)}} if backlog else {}
            ),
        )
        if block
        else None,
        "items": chosen,
        "pending_errata": st["pending_errata"],
        **(
            {"estimate_rounds": own_pace["rounds"]} if own_pace["rounds"] else {}
        ),  # the estimate is at the learner's pace
        "note": "Blind: do not reveal topics, reasons or the drill before all answers are in. The "
        "learner is told the block's theme and position (block.line) and nothing more "
        "specific: never which items are on the theme, nor the domain of any other item. "
        "Make every vignette and stem clearly different from already_used and "
        "recent_cases_any_topic (patient, setting, presentation, twist). MCQs and focused "
        "questions are presented together and get their feedback before the case is shown; "
        "neither they nor their feedback may cue the case.",
    }
    return plan


def plan_round(st, options, today):
    """The plan for the next round of ledger `st` as of `today`, as a dict. `options`: the one-off
    options of the round (PLAN_OPTIONS; a dict, or parsed command-line arguments; None: none).
    Reads only; writes and prints nothing."""
    opts = plan_options(options)
    size = round_size(st, opts)
    rng = random.Random(
        opts["seed"]
        if opts["seed"] is not None
        else int(today.strftime("%Y%m%d")) * 100 + len(st["sessions"])
    )
    el = Eligible(st, opts, today)
    chosen, mix = slotted(st, el, size, opts, rng)
    return briefed(st, el, chosen, mix, opts, rng)


def plan_summary(plan, out):
    """What plan, start and prepare print about a plan: counts only, never topics."""
    counts = plan["counts"]
    return {
        "ok": True,
        "out": out,
        "items": len(plan["items"]),
        "mcqs": counts["mcqs"],
        "focused": counts["focused"],
        "case": counts["case"],
        "case_format": plan["case_format"],
        "estimated_minutes": plan["estimated_minutes"],
        **({"estimate_rounds": plan["estimate_rounds"]} if plan.get("estimate_rounds") else {}),
        "item_order": plan["item_order"],
        "session_id": plan["session_id"],
        "block": (plan.get("block") or {}).get("line"),
    }


# ---------------------------------------------------------------- record


def validate_round(rnd):
    w = []
    for i, it in enumerate(rnd.get("items") or []):
        tag = "item %d (%s %s)" % (i + 1, it.get("type"), it.get("topic"))
        if it.get("type") not in ITEM_TYPES:
            w.append("%s: type must be case, focused or mcq" % tag)
        try:
            m = float(it.get("mastery"))
            if not 0 <= m <= 5:
                w.append("%s: mastery out of range" % tag)
        except (TypeError, ValueError):
            w.append("%s: mastery missing" % tag)
        if it.get("retests") is not None and not isinstance(it["retests"], str):
            w.append("%s: 'retests' must be the id of the gap the item retests" % tag)
        c = it.get("coding")
        if not isinstance(c, dict):
            w.append("%s: coding block missing" % tag)
            continue
        if it.get("type") != "mcq":
            for k, v in (c.get("art") or {}).items():
                if k not in ART_MAX or not isinstance(v, (int, float)) or not 0 <= v <= ART_MAX[k]:
                    w.append("%s: bad ART score %s=%r" % (tag, k, v))
            if not c.get("art"):
                w.append(
                    "%s: %s needs ART scores (%s)"
                    % (
                        tag,
                        "focused question" if it.get("type") == "focused" else "case",
                        "the domains it tested"
                        if it.get("type") == "focused"
                        else "all that apply",
                    )
                )
        if it.get("type") == "focused":
            if c.get("idea"):
                w.append("%s: Revised-IDEA is scored for the case only; drop 'idea'" % tag)
            if it.get("aspect") not in FOCUSED_ASPECTS:
                w.append(
                    "%s: focused question needs 'aspect', one of %s"
                    % (tag, ", ".join(FOCUSED_ASPECTS))
                )
            for k, v in (c.get("idea") or {}).items():
                if (
                    k not in IDEA_MAX
                    or not isinstance(v, (int, float))
                    or not 0 <= v <= IDEA_MAX[k]
                ):
                    w.append("%s: bad Revised-IDEA score %s=%r" % (tag, k, v))
        for e in c.get("errors") or []:
            if e.get("category") not in ERROR_CATEGORIES:
                w.append("%s: error category %r unknown" % (tag, e.get("category")))
            if e.get("category") == "knowledge" and e.get("knowledge_type") not in KNOWLEDGE_TYPES:
                w.append("%s: knowledge error needs knowledge_type" % tag)
            if e.get("severity") not in SEVERITIES:
                w.append("%s: severity %r unknown" % (tag, e.get("severity")))
            if e.get("art_domain") and e["art_domain"] not in ART_MAX:
                w.append("%s: art_domain %r unknown" % (tag, e.get("art_domain")))
            for b in e.get("bias") or []:
                if b not in BIASES and not str(b).startswith("other:"):
                    w.append("%s: bias %r unknown" % (tag, b))
            if e.get("bias") and not e.get("bias_evidence"):
                w.append("%s: a bias needs bias_evidence (the learner's words)" % tag)
        if it.get("type") in ("mcq", "focused") and not it.get("stem_summary"):
            w.append(
                "%s: %s needs stem_summary"
                % (tag, "MCQ" if it.get("type") == "mcq" else "focused question")
            )
    if rnd.get("drill") and rnd["drill"].get("result") not in DRILL_RESULTS:
        w.append("drill.result must be one of %s" % (DRILL_RESULTS,))
    for k in ("title", "summary", "tags"):
        if not rnd.get(k):
            w.append("round needs '%s'" % k)
    if sum(1 for it in rnd.get("items") or [] if is_case(it)) > 1:
        w.append("a round has at most one case")
    if not rnd.get("case") and any(is_case(it) for it in rnd.get("items") or []):
        w.append("round needs a compact 'case' description for the novelty index")
    return w


def compact_item(it):
    typ = "case" if is_case(it) else "focused" if it.get("type") == "focused" else "mcq"
    out = {
        "type": typ,
        "topic": it.get("topic"),
        "mastery": it.get("mastery"),
        "confidence": it.get("confidence"),
    }
    for k in (
        "subtopic",
        "recorded_under",
    ):  # issue #81: the sub-topic it tested; the topic a mapping moved it from
        if it.get(k):
            out[k] = it[k]
    if typ == "mcq":
        out["correct"] = it.get("correct")
    if it.get("set_by") == "learner":  # `mastery` is the learner's score, `graded` the examiner's
        out["graded"], out["set_by"] = it.get("graded"), "learner"
    if typ == "focused" and it.get("aspect"):
        out["aspect"] = it["aspect"]
    if it.get("retests"):
        out["retests"] = it["retests"]
    if typ == "focused" and it.get("basis") is True:
        out["basis"] = True
    if typ != "case" and (it.get("stem_summary") or it.get("stem")):
        out["stem"] = clip(it.get("stem_summary") or it.get("stem"), 90)
    c = it.get("coding") or {}
    coding = {}
    if c.get("art"):
        coding["art"] = c["art"]
    if c.get("idea"):
        coding["idea"] = c["idea"]
    errs = []
    for e in c.get("errors") or []:
        ce = {
            "element": clip(e.get("element"), CLIP_ELEMENT),
            "category": e.get("category"),
            "severity": e.get("severity"),
        }
        for k in ("stage", "knowledge_type", "art_domain", "confidence"):
            if e.get(k) is not None:
                ce[k] = e[k]
        if e.get("bias"):
            ce["bias"] = e["bias"]
            ce["bias_evidence"] = clip(e.get("bias_evidence"), CLIP_EVIDENCE)
        errs.append(ce)
    coding["errors"] = errs
    out["coding"] = coding
    return out


def agg_add_session(agg, s, sign=1):
    """Count session entry `s` in the all-time aggregates; `sign=-1` takes it out again (a round
    undone, undo_round). Sums of fractions are kept to six decimals, so that taking a session out
    and counting it again gives the same numbers."""

    def add(d, k, v):
        d[k] = (
            round(d.get(k, 0) + sign * v, 6)
            if isinstance(v, float) or isinstance(d.get(k), float)
            else d.get(k, 0) + sign * v
        )

    def pair(p, i, v):
        p[i] = (
            round(p[i] + sign * v, 6)
            if isinstance(v, float) or isinstance(p[i], float)
            else p[i] + sign * v
        )

    add(agg, "sessions", 1)
    add(agg, "items", len(s.get("items") or []))
    add(agg, "minutes", int(s.get("minutes") or 0))
    add(agg, "reading_minutes", int(s.get("reading_minutes") or 0))
    add(agg, "mcqs", int(s.get("mcqs") or 0))
    add(agg, "mcq_correct", int(s.get("mcq_correct") or 0))
    if isinstance(s.get("score"), (int, float)):
        add(agg, "score_sum", float(s["score"]))
        add(agg, "score_n", 1)
    for it in s.get("items") or []:
        c = it.get("coding") or {}
        if it.get("type") == "focused":
            add(agg, "focused", 1)
            if isinstance(it.get("mastery"), (int, float)):
                add(agg, "focused_mastery_sum", float(it["mastery"]))
        # ART from the full case only, so the profile stays comparable across periods;
        # focused questions (which score only the domains they test) are counted apart.
        art_bucket = agg["art_focused"] if it.get("type") == "focused" else agg["art"]
        for k, v in (c.get("art") or {}).items():
            if k in art_bucket and isinstance(v, (int, float)):
                pair(art_bucket[k], 0, float(v) / ART_MAX[k])
                pair(art_bucket[k], 1, 1)
        idea = c.get("idea") or {}
        if idea and all(isinstance(idea.get(k), (int, float)) for k in IDEA_MAX):
            tot = sum(idea[k] for k in IDEA_MAX)
            pair(agg["idea"], 0, tot)
            pair(agg["idea"], 1, 1)
            pair(agg["idea"], 2, 1 if tot >= 6 else 0)
        for e in c.get("errors") or []:
            for key, v in [
                (k, e.get(k)) for k in ("category", "knowledge_type", "art_domain", "severity")
            ] + [("bias", b) for b in e.get("bias") or []]:
                if v:
                    add(agg["errors"][key], v, 1)
                    if agg["errors"][key][v] == 0:
                        del agg["errors"][key][v]  # taken out again: no trace of it
        conf = (it.get("confidence") or "").lower()
        out = item_outcome(it)
        if conf in CONF_PROB and out is not None:
            pair(agg["calibration"][conf], 0, 1)
            pair(agg["calibration"][conf], 1, out)
            pair(agg["brier"], 0, (CONF_PROB[conf] - out) ** 2)
            pair(agg["brier"], 1, 1)
    d = s.get("drill")
    if isinstance(d, dict) and d.get("result") in DRILL_RESULTS:
        add(agg["drills"], d["result"], 1)
    for g in s.get("grade_changes") or []:
        if g.get("outcome") in agg["disputes"]:
            add(agg["disputes"], g["outcome"], 1)
        elif g.get("outcome") in LEARNER_SET_OUTCOMES:
            add(agg_overrides(agg), "scores", 1)
    if s.get("learner_closed_gaps"):
        add(agg_overrides(agg), "gaps", len(s["learner_closed_gaps"]))
    if s.get("stops"):
        add(agg_overrides(agg), "stops", len(s["stops"]))
        if agg_overrides(agg)["stops"] == 0:
            del agg_overrides(agg)["stops"]  # taken out again: no trace of it
    if (s.get("reflection") or {}).get("skipped"):
        add(agg, "reflection_skipped", 1)


def apply_round(state, rnd, today, theme=None, gap_ids=None, block=None):
    """Apply the graded round `rnd` to the ledger `state`, appending its session entry; `theme`
    is the theme of the block the round was recorded in, `block` that block as the session keeps
    it (theme, the round's number in it, length). The entry keeps an undo record (`undo`)
    of only what the round changed, so that undo_round can take it out again. `gap_ids`: the ids
    a round applied again gives the gaps it opens ({topic: id}), so that they keep the ids they
    had. The aggregates are the caller's (agg_add_session, once the entry is final).
    Returns (entry, summary, warnings, errata_ids, changes): `changes` are the gaps the learner
    closed (`learner_closed_gaps` in the round, after its grading), for the log."""
    if not rnd.get("items"):
        die("round JSON must contain a non-empty 'items' list")
    warnings = validate_round(rnd)
    rdate = parse_date(rnd.get("date")) or today
    cfg = state["config"]
    intervals = [int(x) for x in cfg["intervals_days"]]
    refl = rnd.get("reflection") or {}
    comfort_map = refl.get("topic_comfort") or {}

    by_topic = {}
    for it in rnd["items"]:
        tid = it.get("topic")
        if not tid:
            die("every item needs a 'topic' id")
        conf = it.get("confidence")
        if conf and str(conf).lower() not in CONFIDENCE_LEVELS:
            die("confidence must be one of %s" % (CONFIDENCE_LEVELS,))
        by_topic.setdefault(tid, []).append(it)

    gaps_in = list(rnd.get("gaps") or []) + list(refl.get("self_gaps") or [])
    new_gaps_by_topic = {}
    for g in gaps_in:
        if not g.get("topic") or not g.get("gap"):
            die("each gap needs 'topic' and 'gap'")
        new_gaps_by_topic.setdefault(g["topic"], []).append(g)
    self_gap_topics = {g["topic"] for g in gaps_in if g.get("source") == "self"}
    self_gap_topics |= set(
        rnd.get("self_gap_topics") or []
    )  # a round recorded by 5.0 or earlier applied again

    resolved_by_topic = {}
    for r in rnd.get("resolved") or []:
        if isinstance(r, str):
            r = {"topic": r, "note": None}
        resolved_by_topic.setdefault(r.get("topic"), []).append(r.get("note"))
    # the learner's stops (issue #75): the topic goes to the longest interval and its gaps close
    stops = {}
    for s in rnd.get("stops") or []:
        s = {"topic": s} if isinstance(s, str) else dict(s or {})
        if not s.get("topic"):
            die("each stop needs 'topic'")
        stops.setdefault(s["topic"], s)

    summary = {}
    number_gaps(state)
    gap_index = {g.get("topic"): g for g in state["gaps"]}
    closures = closure_topics(
        state, rnd.get("learner_closed_gaps") or [], set(by_topic) | set(new_gaps_by_topic), gap_ids
    )
    touched = list(
        dict.fromkeys(
            list(by_topic)
            + list(new_gaps_by_topic)
            + [t for t in resolved_by_topic if t]
            + [t for _, t in closures if t]
            + list(stops)
        )
    )
    before = touched_before(state, touched)
    inputs = {
        tid: [
            {
                k: (clip(g[k], CLIP_GAP) if k == "gap" else g[k])
                for k in ("gap", "source", "auto", "domain", "label", "subtopic")
                if g.get(k) is not None
            }
            for g in gs
        ]
        for tid, gs in new_gaps_by_topic.items()
    }
    # the sub-topic a gap is on (issue #81): the one it names, else the one this round's items on
    # its topic were on, when they were on one
    item_subs = {}
    for tid, items in by_topic.items():
        subs = {i.get("subtopic") for i in items}
        if len(subs) == 1 and None not in subs:
            item_subs[tid] = subs.pop()
    for it in rnd["items"]:
        g = gap_index.get(it["topic"])
        if it.get("retests") and (not g or it["retests"] not in (g["id"], it["topic"])):
            warnings.append(
                "%s %s: 'retests' names %s, which is not an open gap on that topic"
                % (it.get("type"), it["topic"], it["retests"])
            )
    for tid, items in by_topic.items():
        t = ensure_topic(
            state,
            tid,
            items[0].get("domain"),
            next((i.get("label") for i in items if i.get("label")), None),
        )
        adj = [adjusted_item_mastery(i) for i in items]
        mastery = round_half(sum(m for m, _ in adj) / len(adj))
        misconception = any(mc for _, mc in adj)
        comfort = comfort_map.get(tid)
        try:
            comfort = None if comfort is None else max(1, min(5, int(round(float(comfort)))))
        except (TypeError, ValueError):
            comfort = None
        step, due, calibration, interval = schedule_topic(
            t.get("step"), mastery, comfort, misconception, tid in self_gap_topics, intervals, rdate
        )
        limited = (
            not answered_well(mastery, calibration)
            and interval < DRILLDOWN_PAUSE_DAYS
            and drilldown_over(state, tid, theme, block)
        )
        if limited:  # the drill-down on this topic is used up: it comes back later, not next round
            interval, due = DRILLDOWN_PAUSE_DAYS, rdate + dt.timedelta(days=DRILLDOWN_PAUSE_DAYS)
        if tid in stops:  # the learner's stop: the longest interval, whatever the rules above said
            limited, step, interval = False, len(intervals) - 1, intervals[-1]
            due = rdate + dt.timedelta(days=interval)
        t.update(
            {
                "last": iso(rdate),
                "attempts": int(t.get("attempts") or 0) + 1,
                "mastery": mastery,
                "step": step,
                "due": iso(due),
                "comfort": comfort,
                "calibration": calibration,
            }
        )
        if tid in stops:
            t["stopped"] = iso(rdate)
        else:
            t.pop("stopped", None)  # tested again: the stop has done its work
        t["history"].append([iso(rdate), mastery, comfort, calibration])
        t["history"] = t["history"][-CAP_HISTORY:]
        if misconception and not any(
            g.get("source") == "misconception" for g in new_gaps_by_topic.get(tid, [])
        ):
            wrong = next(
                (i.get("subtopic") for i, (_, mc) in zip(items, adj) if mc and i.get("subtopic")),
                None,
            )
            new_gaps_by_topic.setdefault(tid, []).append(
                dict(
                    {
                        "topic": tid,
                        "source": "misconception",
                        "auto": True,
                        "gap": "Confident but incorrect answer on %s; re-test the same decision point."
                        % iso(rdate),
                    },
                    **({"subtopic": wrong} if wrong else {}),
                )
            )
        # a basis question missed (rule 14): a gap on the item's own clinical topic, unless the
        # examiner wrote one there (or the misconception above did)
        missed = next(
            (i for i in items if i.get("basis") is True and not item_answered_well(i)), None
        )
        if missed and not any(g.get("source") != "self" for g in new_gaps_by_topic.get(tid, [])):
            new_gaps_by_topic.setdefault(tid, []).append(
                dict(
                    {
                        "topic": tid,
                        "source": "graded",
                        "auto": True,
                        "gap": "Missed the basis of a decision on %s (%s); re-test the decision and what it rests on."
                        % (
                            iso(rdate),
                            clip(missed.get("stem_summary") or "the basis question", 90),
                        ),
                    },
                    **({"subtopic": missed["subtopic"]} if missed.get("subtopic") else {}),
                )
            )
        summary[tid] = {
            "mastery": mastery,
            "step": step,
            "due": iso(due),
            "interval_days": interval,
            "calibration": calibration,
            "comfort": comfort,
            "misconception": misconception,
        }
        if limited:
            summary[tid]["drilldown_limit"] = True
        if tid in stops:
            summary[tid]["stopped"] = True

    for tid in [t for t in new_gaps_by_topic if t not in self_gap_topics and t not in by_topic]:
        g0 = new_gaps_by_topic[tid][0]  # e.g. a transfer gap on a topic not tested this round
        ensure_topic(state, tid, g0.get("domain"), g0.get("label"))
    for tid in [t for t in new_gaps_by_topic if t in self_gap_topics and t not in by_topic]:
        g0 = new_gaps_by_topic[tid][0]
        t = ensure_topic(state, tid, g0.get("domain"), g0.get("label"))
        target = rdate + dt.timedelta(days=7)
        cur = parse_date(t.get("due"))
        if cur is None or cur > target:
            t["due"] = iso(target)
        summary[tid] = {"self_reported_only": True, "due": t["due"]}
    for tid in [t for t in stops if t not in by_topic]:
        # a stop on a topic this round wrote a gap on without testing it (the stop was said on an
        # earlier round's item): the topic goes to the longest interval all the same
        t = ensure_topic(state, tid)
        t.update(
            {
                "step": len(intervals) - 1,
                "due": iso(rdate + dt.timedelta(days=intervals[-1])),
                "stopped": iso(rdate),
            }
        )
        summary.setdefault(tid, {}).update({"due": t["due"], "stopped": True})

    gaps = state["gaps"]
    for tid in list(by_topic) + [t for t in new_gaps_by_topic if t not in by_topic]:
        existing = gap_index.get(tid)
        new = new_gaps_by_topic.get(tid)
        mastery = summary.get(tid, {}).get("mastery")
        cal = summary.get(tid, {}).get("calibration")
        notes = [n for n in resolved_by_topic.get(tid, []) if n]
        # the items of this round that say they test the open gap (by its id; by its topic for a
        # round planned before the gap had an id)
        retests = [
            i
            for i in by_topic.get(tid, [])
            if existing and i.get("retests") in (existing["id"], tid)
        ]
        if existing and tid in by_topic and not retests:
            warnings.append(
                "%s has open gap %s and no item says it retests it; if an item tested that "
                'point, add "retests": "%s" to it (the gap stays open otherwise)'
                % (tid, existing["id"], existing["id"])
            )
        if new:
            graded = [g["gap"] for g in new if g.get("source") != "self"]
            selfrep = [g["gap"] for g in new if g.get("source") == "self"]
            sources = sorted({g.get("source") or "graded" for g in new})
            gap_text = "; ".join(graded) if graded else "; ".join(selfrep)
            if existing and all(g.get("auto") for g in new if g.get("source") != "self"):
                gap_text = (
                    "%s | %s" % (existing.get("gap"), gap_text) if existing.get("gap") else gap_text
                )
                sources = sorted(set(sources) | set(existing.get("source") or []))
            entry = {
                "topic": tid,
                "gap": clip(gap_text, CLIP_GAP),
                "self": clip("; ".join(selfrep), 200) or None,
                "source": sources,
                "date": iso(rdate),
                "opened": (existing or {}).get("opened")
                or (existing or {}).get("date")
                or iso(rdate),
            }
            sub = (
                next(
                    (
                        g.get("subtopic")
                        for g in new
                        if g.get("subtopic") and g.get("source") != "self"
                    ),
                    None,
                )
                or next((g.get("subtopic") for g in new if g.get("subtopic")), None)
                or item_subs.get(tid)
                or (existing or {}).get("subtopic")
            )
            if sub:
                entry["subtopic"] = sub
            if existing:
                entry["id"] = existing["id"]
                # a gap written again after its retest has had its one targeted retest
                if tid in by_topic and (retests or not gap_awaits_retest(existing)):
                    entry["last_retested"] = iso(rdate)
                gaps.remove(existing)
            else:
                entry["id"] = gap_id_for(state, tid, gap_ids)
            gaps.append(entry)
            gap_index[tid] = entry
            for n in notes:
                state["resolved"].append(
                    {"topic": tid, "note": clip(n, 200), "resolved": iso(rdate), "partial": True}
                )
        elif existing and tid in by_topic:
            ex_date = parse_date(existing.get("date"))
            # A gap closes only on an item that tested that gap and was answered well. A good
            # score on another point of the same topic says nothing about the point that was missed.
            answered = [adjusted_item_mastery(i) for i in retests]
            well = (
                bool(answered)
                and not any(mc for _, mc in answered)
                and round_half(sum(m for m, _ in answered) / len(answered)) >= 4
            )
            summary.setdefault(tid, {})["gap_retested"] = bool(retests)
            if (
                well
                and cal not in ("overconfident", "confident_error")
                and (ex_date is None or ex_date < rdate)
            ):
                gaps.remove(existing)
                del gap_index[tid]
                state["resolved"].append(
                    {
                        "id": existing["id"],
                        "topic": tid,
                        "note": clip(existing.get("gap"), 200),
                        "opened": existing.get("opened") or existing.get("date"),
                        "resolved": iso(rdate),
                        "partial": False,
                    }
                )
                summary.setdefault(tid, {})["gap_resolved"] = True
            else:
                if retests:
                    existing["last_retested"] = iso(rdate)
                for n in notes:
                    state["resolved"].append(
                        {
                            "topic": tid,
                            "note": clip(n, 200),
                            "resolved": iso(rdate),
                            "partial": True,
                        }
                    )
        elif notes:
            for n in notes:
                state["resolved"].append(
                    {"topic": tid, "note": clip(n, 200), "resolved": iso(rdate), "partial": True}
                )

    # the gaps the learner closes, after the round: a gap it opened can be closed too
    changes, closed = [], []
    for req, tid in closures:
        if tid is None:  # closed elsewhere since this round first closed it: kept as it was
            closed.append(
                dict(
                    {"id": req["gap"], "topic": req.get("topic")},
                    **({"stop": True} if req.get("stop") else {}),
                )
            )
            continue
        if req.get("again") and not any(
            req["gap"] in (g.get("id"), g.get("topic")) for g in state["gaps"]
        ):
            continue  # its retest, answered well this time, closed it
        ch = learner_close_gap(
            state,
            req,
            req.get("date") or iso(rdate),
            sid=rnd.get("log_id") or rnd.get("id") or state["next_id"],
        )
        closed.append(
            dict(
                {"id": ch["gap"], "topic": ch["topic"]},
                **({"stop": True} if ch.get("stop") else {}),
            )
        )
        if not req.get("again"):
            summary.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
            changes.append(ch)
    # a stop closes every gap still open on its topic, the ones this round opened included
    for tid, s in stops.items():
        for g in [g for g in state["gaps"] if g.get("topic") == tid]:
            ch = learner_close_gap(
                state,
                {"gap": g["id"], "stop": True},
                s.get("date") or iso(rdate),
                sid=rnd.get("log_id") or rnd.get("id") or state["next_id"],
            )
            closed.append({"id": ch["gap"], "topic": tid, "stop": True})
            summary.setdefault(tid, {})["gap_closed_by_learner"] = True
            if not s.get("again"):
                changes.append(ch)

    ratings = state["profile"].setdefault("domain_self_ratings", {})
    ratings_before = copy.deepcopy(ratings)
    for tid, s in summary.items():
        c = s.get("comfort")
        if c is None:
            continue
        d = state["topics"][tid]["domain"]
        prev = ratings.get(d)
        prev = prev.get("rating") if isinstance(prev, dict) else prev
        ratings[d] = c if prev is None else round((2 * float(prev) + c) / 3.0, 1)

    # session entry
    # time: measured from the round's stamps (`save` and `close` put `timing` there from the
    # work folder; a round.json may carry its own `stamps`). Without stamps there is only the
    # start and the end: no idle time can be cut from that, so a whole session of more than
    # LEGACY_MINUTES_CAP minutes is not recorded as a duration at all, and none is `timing`.
    timing = rnd.get("timing") if isinstance(rnd.get("timing"), dict) else None
    if timing is None and rnd.get("stamps"):
        measured = round_timing(rnd["stamps"])
        if measured:
            timing = measured["timing"]
            rnd.update({k: measured[k] for k in ("started_at", "ended_at", "minutes")})
    started, ended, minutes = rnd.get("started_at"), rnd.get("ended_at"), rnd.get("minutes")
    if minutes is None and started and ended:
        a, b = parse_stamp(str(started)), parse_stamp(str(ended))
        minutes = max(1, int(round((b - a).total_seconds() / 60.0))) if a and b and b >= a else None
        if minutes is not None and minutes > LEGACY_MINUTES_CAP:
            minutes = None
    mcq_items = [it for it in rnd["items"] if it.get("type") == "mcq"]
    has_case = any(is_case(it) for it in rnd["items"])
    all_m = [adjusted_item_mastery(it)[0] for it in rnd["items"]]
    sid = rnd.get("log_id") or rnd.get("id") or state["next_id"]
    if any(x.get("id") == sid for x in state["sessions"] + state["previous"]):
        die("session id %s is already recorded" % sid)
    entry = {
        "id": sid,
        "date": iso(rdate),
        "started_at": started,
        "ended_at": ended,
        "minutes": minutes,
        "reading_minutes": refl.get("reading_minutes", rnd.get("reading_minutes")),
        "title": clip(rnd.get("title"), 120),
        "summary": clip(rnd.get("summary"), 300),
        "tags": rnd.get("tags") or [],
        "topics": list(by_topic.keys()),
        "format": rnd.get("case_format") if has_case else None,
        "mcqs": len(mcq_items),
        "mcq_correct": sum(1 for it in mcq_items if it.get("correct") is True),
        "focused": sum(1 for it in rnd["items"] if it.get("type") == "focused"),
        "score": round(sum(all_m) / len(all_m), 2),
        "items": [compact_item(it) for it in rnd["items"]],
        "why": rnd.get("selection_reasons") or {},
        "self_performance": refl.get("performance"),
        "self_comfort": {k: v for k, v in comfort_map.items()},
        "reflection": {
            "solid": clip(refl.get("solid"), 300),
            "gaps": clip(refl.get("gaps"), 300),
            "skipped": bool(refl.get("skipped")),
        }
        if rnd.get("reflection") is not None
        else None,
        "key_learning": [clip(k, 200) for k in rnd.get("key_learning") or []],
        "case": {
            k: clip(rnd["case"].get(k), 80)
            for k in ("patient", "setting", "presentation", "diagnosis", "twist")
            if rnd["case"].get(k)
        }
        if rnd.get("case") and has_case
        else None,
        "grade_changes": rnd.get("grade_changes") or [],
        "drill": rnd.get("drill"),
    }
    if timing is not None:
        entry["timing"] = {
            k: timing.get(k) for k in ("answering", "waiting", "reading", "idle_cut")
        }
    # the basis question (rule 14): planned (`why`, from the plan) and whether an item asked it;
    # basis_owed and basis_question_eligible read these records
    asked = any(it.get("basis") is True for it in rnd["items"])
    if asked or isinstance(rnd.get("basis"), dict):
        entry["basis"] = {"why": (rnd.get("basis") or {}).get("why"), "asked": asked}
    if entry["case"] is not None:
        entry["case"]["topic"] = next((it["topic"] for it in rnd["items"] if is_case(it)), None)
        sub = next((it.get("subtopic") for it in rnd["items"] if is_case(it)), None)
        if sub:
            entry["case"]["subtopic"] = sub

    # errata
    errata_ids = []
    n = max([id_num(e.get("id")) for e in state["errata"] + state["pending_errata"]] + [0]) + 1
    for e in rnd.get("errata") or []:
        if not e.get("corrects") or not e.get("correction"):
            die("each erratum needs 'corrects' (session id) and 'correction'")
        # an erratum is logged once: the same round applied again finds it logged already
        same = next(
            (
                x
                for x in state["errata"]
                if x.get("logged_in") == sid
                and x.get("corrects") == e["corrects"]
                and x.get("correction") == e["correction"]
            ),
            None,
        )
        if same:
            errata_ids.append(same["id"])
            continue
        e = dict(e, id="E%04d" % n, found=e.get("found") or iso(rdate), logged_in=sid)
        n += 1
        state["errata"].append(e)
        errata_ids.append(e["id"])
    wanted = rnd.get("pending_errata_logged") or []
    if wanted == "all":
        wanted = [e.get("id") for e in state["pending_errata"]]
    for eid in wanted:
        hit = next((e for e in state["pending_errata"] if e.get("id") == eid), None)
        if not hit and any(
            e.get("id") == eid and e.get("logged_in") == sid for e in state["errata"]
        ):
            errata_ids.append(eid)
            continue
        if not hit:
            warnings.append("pending erratum %s not found" % eid)
            continue
        state["pending_errata"].remove(hit)
        state["errata"].append(dict(hit, logged_in=sid))
        errata_ids.append(eid)
    errata_ids = list(dict.fromkeys(errata_ids))
    if errata_ids:
        entry["errata"] = errata_ids
    if closed:
        entry["learner_closed_gaps"] = closed
    if stops:
        entry["stops"] = [
            {k: s[k] for k in ("topic", "date", "item") if s.get(k) is not None}
            for s in stops.values()
        ]
    entry["undo"] = undo_record(state, before, by_topic, inputs, resolved_by_topic, ratings_before)

    state["sessions"].append(entry)
    state["next_id"] = "S%04d" % (max(id_num(sid), id_num(state["next_id"]) - 1) + 1)
    state["updated"] = iso(today)
    return entry, summary, warnings, errata_ids, changes


# ---------------------------------------------------------------- a round in the ledger: record, amend, undo
#
# A round is recorded once (record_round). Every later change to it, whether `save` run again, the
# reflection (`close`), a dispute, a learner-set score or a gap the learner closes, is the same
# step: undo the round (undo_round) and apply it again with the amended input (apply_round_again),
# through the one apply_round. To undo it, each session entry keeps an undo record (`undo`) of only
# what the round changed, and only for the topics on which it is still the latest round: recording
# a later round on a topic takes the topic out of the earlier round's record (claim_topics). So a
# round applied again changes the schedule of the topics it was the last to touch; a topic tested
# since keeps the schedule the later round gave it, and only the record of the round changes.


def touched_before(state, tids):
    """What a round is about to change on topics `tids`: the topic without its history, its
    history, its open gap with the gap's place in the list, the number of its resolved gaps."""
    out = {}
    for tid in tids:
        t = state["topics"].get(tid)
        at = None
        for i, g in enumerate(state["gaps"]):
            if g.get("topic") == tid:
                at = [i, copy.deepcopy(g)]
        out[tid] = {
            "topic": None
            if t is None
            else copy.deepcopy({k: v for k, v in t.items() if k != "history"}),
            "history": list((t or {}).get("history") or []),
            "gap": at,
            "resolved": sum(1 for r in state["resolved"] if r.get("topic") == tid),
        }
    return out


def undo_record(state, before, tested, inputs, notes, ratings_before):
    """The undo record of a round just applied: per topic it touched, the values it changed
    (`was`; `new`: it created the topic), whether it added a history row (`row`, with the rows the
    cap cut, `cut`), the gap before it (`gap`: [place, gap], or null for none) when the round
    changed it, how many resolved entries it added (`resolved`), and the round's own input on the
    topic, so the round can be applied again from its session entry (`in`: its gaps; `notes`:
    its partly resolved notes). `ratings`: the comfort ratings before it, per domain it changed."""
    topics = {}
    for tid, b in before.items():
        t = state["topics"].get(tid)
        rec = {}
        if b["topic"] is None:
            if t is not None:
                rec["new"] = True
        elif t is not None:
            was = {k: v for k, v in b["topic"].items() if t.get(k) != v}
            if was:
                rec["was"] = was
            added = [k for k in t if k != "history" and k not in b["topic"]]
            if added:  # a key the round put on the topic (`stopped`): taken off again
                rec["added"] = added
            if tid in tested:
                rec["row"] = True
                cut = b["history"][: max(0, len(b["history"]) + 1 - len(t.get("history") or []))]
                if cut:
                    rec["cut"] = cut
        now = None
        for g in state["gaps"]:
            if g.get("topic") == tid:
                now = g
        if (b["gap"] or [None, None])[1] != now:
            rec["gap"] = b["gap"]
        n = sum(1 for r in state["resolved"] if r.get("topic") == tid) - b["resolved"]
        if n > 0:
            rec["resolved"] = n
        if inputs.get(tid):
            rec["in"] = inputs[tid]
        kept = [clip(x, 200) for x in notes.get(tid) or [] if x]
        if kept:
            rec["notes"] = kept
        topics[tid] = rec
    out = {"topics": topics}
    ratings = state["profile"]["domain_self_ratings"]
    changed = {d: ratings_before.get(d) for d in ratings if ratings.get(d) != ratings_before.get(d)}
    if changed:
        out["ratings"] = changed
    return out


def gap_id_for(state, tid, gap_ids=None):
    """The id of a gap a round opens on `tid`: the one it had when the round was applied before,
    if it is free, else the next number."""
    want = (gap_ids or {}).get(tid)
    if want and all(g.get("id") != want for g in state["gaps"] + state["resolved"]):
        return want
    return "G%04d" % (number_gaps(state) + 1)


def closure_topics(state, reqs, tested, gap_ids=None):
    """The gaps a round's `learner_closed_gaps` name, each with its topic: [(req, topic)], `req`
    as {"gap": ref, "note", "date", "again"}. A gap counts if it is open or the round may open it
    (on a topic it tests or writes a gap on; by the id it had when the round was applied before).
    `again` marks a closure the round already had: if its gap is no longer there to close (it
    was closed elsewhere), the topic is None and the closure is kept as it was."""
    out = []
    for req in reqs:
        req = {"gap": req} if isinstance(req, str) else dict(req or {})
        ref = req.get("gap") or req.get("id") or req.get("topic")
        req["gap"] = ref
        g = next((x for x in state["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        tid = (
            g["topic"]
            if g
            else ref
            if ref in tested
            else next((t for t, i in (gap_ids or {}).items() if i == ref and t in tested), None)
        )
        if tid is None and not req.get("again"):
            die(
                "no open gap %s to close (open: %s)"
                % (
                    ref,
                    ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in state["gaps"])
                    or "none",
                )
            )
        out.append((req, tid))
    return out


def restore(state, snap):
    """Put back the whole tables 5.0 kept for a round still unreflected (`_snapshot`): read once,
    to close such a round. The tables are as that engine wrote them: they go through the fill of
    the load step again."""
    state["topics"], state["gaps"], state["resolved"], state["agg"] = (
        snap["topics"],
        snap["gaps"],
        snap["resolved"],
        snap["agg"],
    )
    state["profile"]["domain_self_ratings"] = snap["ratings"]
    state["errata"], state["pending_errata"], state["next_id"] = (
        snap["errata"],
        snap["pending_errata"],
        snap["next_id"],
    )
    fill_defaults(state)


def legacy_undo(st, sess, later):
    """An undo record for a round recorded by 5.0 or earlier, which keeps none: the topics on which it is
    still the latest round, put back to the step it started from (`steps_before`) and the history
    row before it. Its gaps, resolved gaps and comfort ratings are not known: they stay as they
    are (`partial`)."""
    date, topics = sess.get("date"), {}
    for tid in sess.get("topics") or []:
        t = st["topics"].get(tid)
        hist = (t or {}).get("history") or []
        if tid in later or not t or t.get("last") != date or not hist or hist[-1][0] != date:
            continue
        prev = hist[-2] if len(hist) > 1 else [None, None, None, None]
        topics[tid] = {
            "row": True,
            "was": {
                "step": (sess.get("steps_before") or {}).get(tid, t.get("step")),
                "attempts": max(0, int(t.get("attempts") or 1) - 1),
                "last": prev[0],
                "mastery": prev[1],
                "comfort": prev[2],
                "calibration": prev[3],
            },
        }
    return {"topics": topics, "partial": True}


def later_owned(st, pos):
    """The topics and comfort-rating domains a round after position `pos` owns (it changed them
    last): a round applied again leaves them as they are."""
    tids, doms = set(), set()
    for s in st["sessions"][pos + 1 :]:
        u = s.get("undo")
        if u is not None:
            tids |= set(u.get("topics") or {})
            doms |= set(u.get("ratings") or {})
            continue
        tids |= set(
            s.get("topics") or []
        )  # a round recorded by 5.0 or earlier: what it is known to touch
        tids |= {g.get("topic") for g in st["gaps"] if g.get("date") == s.get("date")}
        tids |= {r.get("topic") for r in st["resolved"] if r.get("resolved") == s.get("date")}
        doms |= {
            (st["topics"].get(t) or {}).get("domain") or domain_of(t)
            for t in s.get("self_comfort") or {}
        }
    return tids, doms


def claim_topics(st, pos):
    """The round at `pos` is now the latest on the topics and ratings its undo record holds:
    earlier rounds give them up."""
    u = st["sessions"][pos].get("undo") or {}
    tids, doms = set(u.get("topics") or {}), set(u.get("ratings") or {})
    for s in st["sessions"][:pos]:
        v = s.get("undo")
        if not v:
            continue
        for tid in tids & set(v.get("topics") or {}):
            del v["topics"][tid]
        for d in doms & set(v.get("ratings") or {}):
            del v["ratings"][d]
        if "ratings" in v and not v["ratings"]:
            del v["ratings"]


def owner_of(st, tid):
    """The round that is the latest on topic `tid` and can apply again on it, or None."""
    return next(
        (s for s in reversed(st["sessions"]) if tid in ((s.get("undo") or {}).get("topics") or {})),
        None,
    )


def undo_round(st, pos, u=None):
    """Take the round at position `pos` out of the ledger: its session entry, what it counts in
    the aggregates, and what its undo record `u` (default: the entry's) says it changed. A round
    saved by 5.0 and still unreflected keeps the whole tables it started from (`_snapshot`)
    instead: they are put back."""
    sess = st["sessions"].pop(pos)
    if st.get("unreflected") == sess.get("id"):
        st["unreflected"] = None
    if sess.get("_snapshot"):
        restore(st, copy.deepcopy(sess["_snapshot"]))
        return sess
    agg_add_session(st["agg"], sess, -1)
    u = u if u is not None else sess.get("undo") or {}
    recs = u.get("topics") or {}
    for tid, rec in recs.items():
        n = int(rec.get("resolved") or 0)
        for i in range(len(st["resolved"]) - 1, -1, -1):
            if n <= 0:
                break
            if st["resolved"][i].get("topic") == tid:
                del st["resolved"][i]
                n -= 1
    moved = {tid: rec["gap"] for tid, rec in recs.items() if "gap" in rec}
    if moved:
        st["gaps"] = [g for g in st["gaps"] if g.get("topic") not in moved]
        for at, g in sorted((x for x in moved.values() if x), key=lambda x: x[0]):
            st["gaps"].insert(min(int(at), len(st["gaps"])), copy.deepcopy(g))
    for tid, rec in recs.items():
        t = st["topics"].get(tid)
        if t is None:
            continue
        if rec.get("new"):
            del st["topics"][tid]
            continue
        t.update(copy.deepcopy(rec.get("was") or {}))
        for k in rec.get("added") or []:
            t.pop(k, None)
        if rec.get("row"):
            t["history"] = list(rec.get("cut") or []) + (t.get("history") or [])[:-1]
    ratings = st["profile"].setdefault("domain_self_ratings", {})
    for d, v in (u.get("ratings") or {}).items():
        if v is None:
            ratings.pop(d, None)
        else:
            ratings[d] = v
    return sess


def round_from_entry(st, sess):
    """The round input that applied again gives session entry `sess` back: the entry itself (its
    items, scores, comfort, reflection, ...) with the gaps and notes its undo record keeps, and
    the gaps the learner closed in it. For a 5.0 round still unreflected: the round it kept."""
    if sess.get("_round") is not None:
        return copy.deepcopy(sess["_round"])
    recs = (sess.get("undo") or {}).get("topics") or {}
    gaps, self_gaps, notes = [], [], []
    for tid, rec in recs.items():
        for g in rec.get("in") or []:
            (self_gaps if g.get("source") == "self" else gaps).append(dict(g, topic=tid))
        notes += [{"topic": tid, "note": n} for n in rec.get("notes") or []]
    items = []
    for it in sess.get("items") or []:
        it = copy.deepcopy(it)
        if it.get("stem") and not it.get("stem_summary"):
            it["stem_summary"] = it.pop("stem")
        items.append(it)
    rnd = {
        "log_id": sess["id"],
        "date": sess.get("date"),
        "items": items,
        "gaps": gaps,
        "resolved": notes,
        "case_format": sess.get("format"),
        "selection_reasons": copy.deepcopy(sess.get("why") or {}),
        "grade_changes": copy.deepcopy(sess.get("grade_changes") or []),
        "drill": copy.deepcopy(sess.get("drill")),
    }
    if isinstance(sess.get("basis"), dict):
        rnd["basis"] = {"why": sess["basis"].get("why")}
    for k in (
        "started_at",
        "ended_at",
        "minutes",
        "reading_minutes",
        "title",
        "summary",
        "tags",
        "key_learning",
        "case",
        "timing",
    ):
        if sess.get(k) is not None:
            rnd[k] = copy.deepcopy(sess[k])
    if sess.get("reflection") is not None:
        refl = dict(
            copy.deepcopy(sess["reflection"]),
            performance=sess.get("self_performance"),
            topic_comfort=copy.deepcopy(sess.get("self_comfort") or {}),
            self_gaps=self_gaps,
        )
        if sess.get("reading_minutes") is not None:
            refl["reading_minutes"] = sess["reading_minutes"]
        rnd["reflection"] = refl
    if (
        sess.get("undo") is None
    ):  # recorded by 5.0 or earlier: its self-reported gaps are known only from the gaps
        rnd["self_gap_topics"] = sorted(
            g["topic"]
            for g in st["gaps"]
            if g.get("topic") in (sess.get("topics") or [])
            and "self" in (g.get("source") or [])
            and g.get("date") == sess.get("date")
        )
    # the learner's stops are applied again, and close their gaps again with them; a stop made
    # outright (no round of the period was the latest on its topic) stays as it was
    stops = [dict(s, again=True) for s in sess.get("stops") or [] if not s.get("outright")]
    if stops:
        rnd["stops"] = stops
    closed = []
    for c in sess.get("learner_closed_gaps") or []:
        if c.get("stop") and c.get("topic") in {s["topic"] for s in stops}:
            continue
        r = next(
            (
                x
                for x in reversed(st["resolved"])
                if x.get("closed_by") == "learner" and x.get("id") == c.get("id")
            ),
            {},
        )
        closed.append(
            dict(
                {
                    "gap": c.get("id"),
                    "topic": c.get("topic"),
                    "note": r.get("learner_note"),
                    "date": r.get("resolved"),
                    "again": True,
                },
                **({"stop": True} if c.get("stop") else {}),
            )
        )
    if closed:
        rnd["learner_closed_gaps"] = closed
    return rnd


def apply_round_again(st, sess, rnd, today):
    """Undo round `sess` and apply `rnd`, the same round with amended input, in its place. On the
    topics and comfort ratings a later round owns, the later round's values stay (decision 2 of
    issue #74: only the latest round on a topic is applied again). Returns what apply_round does."""
    if (sess.get("undo") or {}).get("frozen"):
        die(
            "round %s was recorded before the blueprint mapping of %s: it can no longer be applied again "
            "(its scores stay as recorded; a gap closed or a stop said on one of its topics applies "
            "outright)" % (sess.get("id"), sess["undo"]["frozen"])
        )
    pos = st["sessions"].index(sess)
    later_t, later_d = later_owned(st, pos)
    u = sess.get("undo")
    legacy = u is None and not sess.get("_snapshot")
    if legacy:
        u = legacy_undo(st, sess, later_t)
    partial = bool((u or {}).get("partial"))
    owned = set((u or {}).get("topics") or {})
    # the topics the amended round may touch that it must leave as they are
    refl = rnd.get("reflection") or {}
    cand = (
        {it.get("topic") for it in rnd.get("items") or []}
        | {g.get("topic") for g in rnd.get("gaps") or []}
        | {g.get("topic") for g in refl.get("self_gaps") or []}
        | {(r if isinstance(r, str) else r.get("topic")) for r in rnd.get("resolved") or []}
    )
    blocked = {t for t in cand if t and (t in later_t or (partial and t not in owned))}
    gaps_kept = (
        {t for t in cand if t} if partial else set()
    )  # a round recorded by 5.0 or earlier: its gaps are not known
    number_gaps(st)
    frozen = {}
    for tid in blocked | gaps_kept:
        gap = None
        for i, g in enumerate(st["gaps"]):
            if g.get("topic") == tid:
                gap = [i, copy.deepcopy(g)]
        frozen[tid] = (copy.deepcopy(st["topics"].get(tid)), gap)
    ratings_now = copy.deepcopy(st["profile"]["domain_self_ratings"])
    # the gaps it opened keep their ids when it opens them again
    gap_ids = {g["topic"]: g["id"] for g in st["gaps"] if g.get("topic") in owned and g.get("id")}
    for r in st["resolved"]:
        if r.get("topic") in owned and r.get("id"):
            gap_ids.setdefault(r["topic"], r["id"])
    old = undo_round(st, pos, u)
    tail, st["sessions"] = st["sessions"][pos:], st["sessions"][:pos]
    try:
        entry, summary, warnings, errata_ids, changes = apply_round(
            st, rnd, today, (old.get("block") or {}).get("theme"), gap_ids, old.get("block")
        )
    finally:
        st["sessions"] += tail
    for k in ("block", "url"):
        if old.get(k):
            entry[k] = old[k]
    outright = [s for s in old.get("stops") or [] if s.get("outright")]
    if outright:
        entry["stops"] = list(entry.get("stops") or []) + outright
    errata = list(dict.fromkeys(list(old.get("errata") or []) + list(entry.get("errata") or [])))
    if errata:
        entry["errata"] = errata
    recs = entry["undo"]["topics"]
    for tid in [t for t in recs if t in blocked or t in gaps_kept]:
        n = int(recs[tid].get("resolved") or 0)
        for i in range(len(st["resolved"]) - 1, -1, -1):
            if n <= 0:
                break
            if st["resolved"][i].get("topic") == tid:
                del st["resolved"][i]
                n -= 1
        t0, g0 = frozen[tid]
        st["gaps"] = [g for g in st["gaps"] if g.get("topic") != tid]
        if g0:
            st["gaps"].insert(min(g0[0], len(st["gaps"])), g0[1])
        if tid not in blocked:
            for k in ("gap", "resolved", "in", "notes"):
                recs[tid].pop(k, None)
            continue
        if t0 is None:
            st["topics"].pop(tid, None)
        else:
            st["topics"][tid] = t0
        del recs[tid]
        summary.setdefault(tid, {})["tested_since"] = True
    ratings = st["profile"].setdefault("domain_self_ratings", {})
    for d in set(ratings) | set(ratings_now):
        if partial or d in later_d:
            if d in ratings_now:
                ratings[d] = ratings_now[d]
            else:
                ratings.pop(d, None)
            (entry["undo"].get("ratings") or {}).pop(d, None)
    if not entry["undo"].get("ratings"):
        entry["undo"].pop("ratings", None)
    if partial:
        entry["undo"]["partial"] = True
    if rnd.get("reflection") is None:  # still waiting for its reflection
        st["unreflected"] = entry["id"]
    agg_add_session(st["agg"], entry)
    claim_topics(st, pos)
    return entry, summary, warnings, errata_ids, changes


def compact(state):
    s = state
    for g in s.get("gaps") or []:  # repair: every open gap belongs to a known topic
        if g.get("topic") and g["topic"] not in s["topics"]:
            ensure_topic(s, g["topic"])
    while len(s["sessions"]) > CAP_SESSIONS:
        s["previous"].append(to_previous(s["sessions"].pop(0)))
    s["previous"] = s["previous"][-CAP_PREVIOUS:]
    s["resolved"] = s["resolved"][-CAP_RESOLVED:]
    s["reviews"] = s["reviews"][-CAP_REVIEWS:]
    s["errata"] = s["errata"][-CAP_ERRATA:]
    for t in s["topics"].values():
        t["history"] = (t.get("history") or [])[-CAP_HISTORY:]


def to_previous(sess):
    """Compact form of a session for the previous-period list: coding without free text."""
    items = []
    for it in sess.get("items") or []:
        c = it.get("coding") or {}
        ci = {
            "type": it.get("type"),
            "topic": it.get("topic"),
            "mastery": it.get("mastery"),
            "confidence": it.get("confidence"),
        }
        for k in ("subtopic", "recorded_under"):
            if it.get(k):
                ci[k] = it[k]
        if it.get("type") == "mcq":
            ci["correct"] = it.get("correct")
        if it.get("set_by") == "learner":
            ci["graded"], ci["set_by"] = it.get("graded"), "learner"
        if it.get("type") == "focused" and it.get("aspect"):
            ci["aspect"] = it["aspect"]
        cc = {}
        if c.get("art"):
            cc["art"] = c["art"]
        if c.get("idea"):
            cc["idea"] = c["idea"]
        cc["errors"] = [
            {
                k: e.get(k)
                for k in ("category", "knowledge_type", "art_domain", "severity", "bias")
                if e.get(k)
            }
            for e in c.get("errors") or []
        ]
        ci["coding"] = cc
        items.append(ci)
    out = {
        "id": sess.get("id"),
        "date": sess.get("date"),
        "title": sess.get("title"),
        "topics": sess.get("topics"),
        "score": sess.get("score"),
        "minutes": sess.get("minutes"),
        "mcqs": sess.get("mcqs"),
        "mcq_correct": sess.get("mcq_correct"),
        "focused": sess.get("focused") or 0,
        "format": sess.get("format"),
        "items": items,
        "drill": sess.get("drill"),
        "grade_changes": [
            {k: g.get(k) for k in ("outcome", "from", "to") if g.get(k) is not None}
            for g in sess.get("grade_changes") or []
        ],
        "reflection": {"skipped": bool((sess.get("reflection") or {}).get("skipped"))},
    }
    if isinstance(sess.get("timing"), dict):
        out["timing"] = sess["timing"]
    if sess.get("case"):
        out["case"] = {
            k: sess["case"].get(k)
            for k in ("topic", "subtopic", "presentation", "diagnosis")
            if sess["case"].get(k)
        }
    if sess.get("url"):
        out["url"] = sess["url"]
    if sess.get("block"):
        out["block"] = sess["block"]
    if sess.get("learner_closed_gaps"):
        out["learner_closed_gaps"] = sess["learner_closed_gaps"]
    if sess.get("stops"):
        out["stops"] = sess["stops"]
    return out


def record_round(st, rnd, today, again=None):
    """Apply the graded round `rnd` to ledger `st` (changed in place; `rnd` may be changed too).
    `again`: the session entry of this same round, recorded before (`save` run again): it is
    undone and `rnd` applied in its place, in the block it was counted in. Returns what record
    and save report about it."""
    if not rnd.get(
        "date"
    ):  # the round is dated when it is recorded; reflecting later keeps that date
        rnd["date"] = iso(today)
    # finalize a still-unreflected earlier session: it stays recorded with the reflection skipped
    if st.get("unreflected") and not again:
        for s in st["sessions"]:
            if s.get("id") == st["unreflected"]:
                s.pop("_snapshot", None)
                s.pop("_round", None)
                if s.get("reflection") is None:
                    agg_add_session(st["agg"], s, -1)
                    s["reflection"] = {"skipped": True}
                    agg_add_session(st["agg"], s)
        st["unreflected"] = None
    if again:
        entry, summary, warnings, errata_ids, changes = apply_round_again(st, again, rnd, today)
    else:
        # The round counts in its block here, once: applying it again keeps the block it was counted in.
        in_block = advance_block(st, parse_date(rnd.get("date")) or today)
        entry, summary, warnings, errata_ids, changes = apply_round(
            st, rnd, today, (in_block or {}).get("theme"), block=in_block
        )
        if in_block:
            entry["block"] = in_block
        agg_add_session(st["agg"], entry)
        claim_topics(st, len(st["sessions"]) - 1)
    if rnd.get("reflection") is None:
        st["unreflected"] = entry["id"]
    count_write(st, today, ROUND, log=True)
    out = {
        "gen": st["gen"],
        "session_id": entry["id"],
        "next_id": st["next_id"],
        "score": entry["score"],
        "topics": summary,
        "errata_ids": errata_ids,
        "errata_to_log": [e for e in st["errata"] if e.get("id") in errata_ids],
        "open_gaps": len(st["gaps"]),
        "reflection_pending": rnd.get("reflection") is None,
        "warnings": warnings,
    }
    if changes:
        out["learner_changes"] = changes
    return out


def report(out, size, result):
    """The printed result of a command that wrote the ledger: ok, out and bytes first."""
    return dict({"ok": True, "out": out, "bytes": size}, **result)


def reflect_round(st, refl, today, session=None, measured=None, base=None):
    """Apply the reflection `refl` to the unreflected session of ledger `st` (or to `session`):
    the round is undone and applied again with the reflection (apply_round_again), changing `st`
    in place. `base`: the round as it stood before its reflection (round_from_entry), when `close`
    runs again on a round it closed. Returns what reflect and close report about it. `measured`:
    the round's time now that the reflection has arrived (round_timing), replacing what `save` had."""
    sid = session or st.get("unreflected")
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if not sess or (base is None and sid != st.get("unreflected")):
        die(
            "no unreflected session to update (last: %s)"
            % (st["sessions"][-1].get("id") if st["sessions"] else None)
        )
    rnd = copy.deepcopy(base) if base is not None else round_from_entry(st, sess)
    rnd["reflection"] = refl
    if measured:
        rnd.update(measured)
    for k in ("grade_changes", "errata", "key_learning", "resolved"):
        if refl.get(k):
            rnd[k] = list(rnd.get(k) or []) + list(refl[k])
    if refl.get("items"):  # grade changes expressed as new item scores
        by = {(i.get("type"), i.get("topic")): i for i in rnd["items"]}
        for ch in refl["items"]:
            it = by.get((ch.get("type"), ch.get("topic")))
            if it:
                it.update({k: v for k, v in ch.items() if k not in ("type", "topic")})
    # what the learner set themselves: after any dispute, so `graded` is the examiner's last word
    rdate = iso(parse_date(rnd.get("date")) or today)
    changes = []
    for req in refl.get("learner_scores") or []:
        ch = learner_score(find_item(rnd["items"], req, sid), req, rdate)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [ch.pop("grade_change")]
        changes.append(ch)
    said = []
    for req in refl.get("learner_stops") or []:
        stop, gc, ch = learner_stop(rnd["items"], req, sid, rdate)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [gc]
        rnd["stops"] = list(rnd.get("stops") or []) + [stop]
        said.append((req, ch))
    rnd["learner_closed_gaps"] = list(rnd.get("learner_closed_gaps") or []) + [
        dict({"gap": req} if isinstance(req, str) else req, date=rdate)
        for req in refl.get("learner_closed_gaps") or []
    ]
    entry, summary, warnings, errata_ids, closed = apply_round_again(st, sess, rnd, today)
    # the position notes said with the stops: `close` run again puts this round's in afresh
    st["positions"] = [
        p
        for p in st["positions"]
        if not (p.get("session") == sid and p.get("from") == "reflection")
    ]
    changes += stop_changes(st, said, sid, rdate, "reflection") + closed
    lapse_positions(st, today)
    if (
        st.get("unreflected") == sid
    ):  # a later round still waiting for its own reflection keeps waiting
        st["unreflected"] = None
    count_write(st, today, ROUND, log=True)
    out = {
        "gen": st["gen"],
        "session_id": entry["id"],
        "topics": summary,
        "open_gaps": len(st["gaps"]),
        "errata_ids": errata_ids,
        "errata_to_log": [e for e in st["errata"] if e.get("id") in errata_ids],
        "warnings": warnings,
    }
    if changes:
        out["learner_changes"] = changes
    return out


# ---------------------------------------------------------------- position notes (issue #75)
#
# What the learner holds on one decision point of a topic, in their own words, said with a stop.
# Every later round on the topic carries it to the author (no item is keyed on that point) and to
# the examiner (the learner is not marked down on it). It ends when the learner drops it, when a
# progress review drops it, or when no review has confirmed it for POSITION_LAPSE_DAYS.


def position_input(req):
    """(point, text) of the position note a stop request carries, or None."""
    p = (req or {}).get("position")
    if not p:
        return None
    p = {"text": p} if isinstance(p, str) else p
    point = clip((p.get("point") or "").strip(), 160) if isinstance(p, dict) else ""
    text = (p.get("text") or "").strip() if isinstance(p, dict) else ""
    if not point or not text:
        die(
            "a position note needs 'point' (the one decision point, in a few words) and 'text' "
            "(what the learner holds, in their own words)"
        )
    return point, clip(text, 600)


def set_position(st, tid, point, text, date, sid, source):
    """Keep the learner's position note on topic `tid`; the same note said again is kept once."""
    pos = st["positions"]
    same = next(
        (
            p
            for p in pos
            if p.get("topic") == tid and p.get("point") == point and p.get("text") == text
        ),
        None,
    )
    if same:
        return same
    p = {
        "id": "P%04d" % (max([id_num(x.get("id")) for x in pos] + [0]) + 1),
        "topic": tid,
        "point": point,
        "text": text,
        "set": date,
        "confirmed": date,
        "session": sid,
        "from": source,
    }
    pos.append(p)
    return p


def position_lapses(p):
    d = parse_date(p.get("confirmed") or p.get("set"))
    return d + dt.timedelta(days=POSITION_LAPSE_DAYS) if d else None


def standing_positions(st, today, tid=None):
    """The position notes in force on `today` (on topic `tid`), oldest first."""
    return [
        p
        for p in st["positions"]
        if (tid is None or p.get("topic") == tid)
        and (position_lapses(p) is None or position_lapses(p) >= today)
    ]


def lapse_positions(st, today):
    """Take the notes no review has confirmed for POSITION_LAPSE_DAYS out of the ledger."""
    keep = standing_positions(st, today)
    gone = [p for p in st["positions"] if p not in keep]
    st["positions"] = keep
    return gone


def position_for_round(p):
    """A note as the author and the examiner get it."""
    out = {k: p[k] for k in ("id", "point", "text", "set") if p.get(k)}
    if p.get("reopened"):
        out["reopened"] = p["reopened"]
    return out


# ---------------------------------------------------------------- what the learner sets themselves


def find_item(items, req, sid):
    """The item of a round a learner-set score names: by topic, and by type where the round has
    more than one item on that topic."""
    if not isinstance(req, dict) or not req.get("topic"):
        die(
            "a learner-set score needs 'topic' (and 'type' when the round has two items on it) and 'score'"
        )
    typ = "case" if req.get("type") == "essay" else req.get("type")
    hits = [
        i
        for i in items
        if i.get("topic") == req["topic"]
        and (not typ or ("case" if is_case(i) else i.get("type")) == typ)
    ]
    if len(hits) != 1:
        die(
            "learner-set score: %s in round %s (items: %s)"
            % (
                "no item %s%s" % (typ + " " if typ else "", req["topic"])
                if not hits
                else "%d items on %s, name the 'type'" % (len(hits), req["topic"]),
                sid,
                ", ".join("%s %s" % (i.get("type"), i.get("topic")) for i in items),
            )
        )
    return hits[0]


def learner_score(it, req, date):
    """Set the score of item `it` to the learner's own. `mastery` becomes the learner's score
    (the one scheduling uses), `graded` keeps the examiner's, `set_by` says whose `mastery` is.
    Returns the change for the log, with the `grade_change` entry for the ledger."""
    try:
        score = float(req.get("score"))
    except (TypeError, ValueError):
        score = -1.0
    if not 0 <= score <= 5:
        die("learner-set score for %s: 'score' must be a number from 0 to 5" % req.get("topic"))
    score = int(score) if score == int(score) else score
    graded = it.get("graded") if it.get("set_by") == "learner" else it.get("mastery")
    it.update({"mastery": score, "graded": graded, "set_by": "learner"})
    label = req.get("item") or "%s %s" % (
        "case" if is_case(it) else it.get("type"),
        it.get("topic"),
    )
    note = clip(req.get("note"), 200)
    gc = {
        "item": label,
        "topic": it.get("topic"),
        "from": graded,
        "to": score,
        "outcome": LEARNER_SET,
        "examiner": graded,
        "learner": score,
        "date": date,
    }
    if note:
        gc["note"] = note
    return {
        "kind": "score",
        "item": label,
        "topic": it.get("topic"),
        "examiner": graded,
        "learner": score,
        "set_by": "learner",
        "date": date,
        "note": note,
        "grade_change": gc,
    }


def learner_stop(items, req, sid, date):
    """ "I know this, stop bringing it back", said of one item of round `sid` (issue #75): the
    learner's score on it (STOP_SCORE when they name none), a learner-set score marked `stop`.
    Returns (stop, grade_change, change): the stop for the round's input (`stops`: apply_round
    closes the topic's gaps and schedules it at the longest interval), the `grade_changes` entry
    and the change for the log."""
    if not isinstance(req, dict) or not req.get("topic"):
        die(
            "a stop needs 'topic' (and 'type' when the round has two items on it); 'score' and "
            "'position' are optional"
        )
    req = dict(req, score=STOP_SCORE if req.get("score") is None else req["score"])
    position_input(req)  # a malformed note stops here, before anything is applied
    ch = learner_score(find_item(items, req, sid), req, date)
    gc = dict(ch.pop("grade_change"), stop=True)
    ch["kind"] = "stop"
    return {"topic": req["topic"], "date": date, "item": ch["item"]}, gc, ch


def stop_changes(st, said, sid, date, source):
    """The changes for the log of the stops `said` ([(request, change)]) once they are applied,
    with the position note each may carry, which goes into the ledger here."""
    out = []
    for req, ch in said:
        note = position_input(req)
        if note:
            p = set_position(st, ch["topic"], note[0], note[1], date, sid, source)
            ch["position"] = {k: p[k] for k in ("id", "point", "text")}
        out.append(ch)
    return out


def learner_close_gap(st, req, date, sess=None, sid=None):
    """Close an open gap because the learner asked: it moves to `resolved` marked
    `closed_by: learner`, and no retest follows (the topic keeps the due date its score gave
    it). `req` names the gap by id or by topic. With `sess`, the closure is listed in that
    session entry (the caller counts it in the aggregates). Returns the change for the log."""
    if isinstance(req, str):
        req = {"gap": req}
    ref = (req or {}).get("gap") or (req or {}).get("id") or (req or {}).get("topic")
    g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
    if not g:
        die(
            "no open gap %s to close (open: %s)"
            % (
                ref,
                ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in st["gaps"]) or "none",
            )
        )
    st["gaps"].remove(g)
    note = clip(req.get("note"), 200)
    sid = (sess or {}).get("id") or sid
    st["resolved"].append(
        {
            "id": g.get("id"),
            "topic": g.get("topic"),
            "note": clip(g.get("gap"), 200),
            "opened": g.get("opened") or g.get("date"),
            "resolved": date,
            "partial": False,
            "closed_by": "learner",
            "learner_note": note,
            "session": sid,
        }
    )
    stop = bool(req.get("stop"))
    if stop:  # closed by the learner's stop on the topic, not by a request of its own
        st["resolved"][-1]["stop"] = True
    if sess is not None:
        sess.setdefault("learner_closed_gaps", []).append(
            dict({"id": g.get("id"), "topic": g.get("topic")}, **({"stop": True} if stop else {}))
        )
    ch = {
        "kind": "gap",
        "gap": g.get("id"),
        "topic": g.get("topic"),
        "text": clip(g.get("gap"), 200),
        "closed_by": "learner",
        "date": date,
        "note": note,
    }
    if stop:
        ch["stop"] = True
    return ch


def learner_changes_md(changes, heading):
    """The learner's own changes as they are written into the session document."""
    lines = []
    for c in changes:
        if c["kind"] == "score":
            line = (
                "- %s (%s): the examiner's score %s, the learner's score %s. Recorded and scheduled with "
                "the learner's score, at the learner's request."
                % (c["item"], c["topic"], c["examiner"], c["learner"])
            )
        elif c["kind"] == "stop":
            line = (
                '- %s (%s): stopped by the learner ("I know this, stop bringing it back"). The examiner\'s '
                "score %s, the learner's score %s; the topic's open gaps closed and the topic scheduled at "
                "the longest interval." % (c["item"], c["topic"], c["examiner"], c["learner"])
            )
            if c.get("position"):
                line += ' Position note on %s, in the learner\'s words: "%s"' % (
                    c["position"]["point"],
                    c["position"]["text"],
                )
        elif c.get("stop"):
            line = "- Gap %s (%s) closed with the learner's stop, not by a retest: %s" % (
                c["gap"],
                c["topic"],
                c.get("text") or "",
            )
        else:
            line = "- Gap %s (%s) closed by the learner, not by a retest: %s" % (
                c["gap"],
                c["topic"],
                c.get("text") or "",
            )
        lines.append(line + (" Learner's note: %s" % c["note"] if c.get("note") else ""))
    return "%s\n\n%s\n" % (heading, "\n".join(lines))


def amend_round(st, sid, scores, closes, date, today, stops=()):
    """After the close: the learner sets scores of round `sid` themselves (`scores`, entries of
    `learner_scores`), closes gaps (`closes`, entries of `learner_closed_gaps`) and stops topics
    (`stops`, entries of `learner_stops`), dated `date`. Each is an amended input of a round,
    applied again (apply_round_again), so a score set or a stop said now is scheduled exactly as
    the same said in the reflection. A gap closed, or a stop's schedule and gaps, is an amendment
    of the round that is the latest on its topic; where no round of this period is, the gap is
    closed (the topic stopped) outright and listed in round `sid`. Returns (changes, topics,
    warnings)."""
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if not sess and (scores or stops):
        die(
            "round %s is %s: its scores can no longer be changed (a note can still be added with addendum)"
            % (
                sid,
                "from before the last progress review"
                if has_session(st, sid)
                else "not in the ledger",
            )
        )
    frozen = (sess.get("undo") or {}).get("frozen") if sess else None
    if frozen and scores:
        die(
            "round %s was recorded before the blueprint mapping of %s: its scores can no longer be changed "
            "(a note can still be added with addendum)" % (sid, frozen)
        )
    changes, topics, warnings, again = [], {}, [], {}
    if scores or stops:
        rnd = round_from_entry(st, sess)
        if not frozen:  # a round frozen by a mapping is not applied again: its stops apply outright
            again[sid] = rnd
        for req in scores:
            ch = learner_score(find_item(rnd["items"], req, sid), req, date)
            rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [ch.pop("grade_change")]
            changes.append(ch)
    said, outright_stops = [], []
    for req in stops:
        stop, gc, ch = learner_stop(rnd["items"], req, sid, date)
        rnd["grade_changes"] = list(rnd.get("grade_changes") or []) + [gc]
        owner = owner_of(st, stop["topic"])
        if owner is None:
            outright_stops.append(stop)
        else:
            o = again.get(owner["id"]) or again.setdefault(owner["id"], round_from_entry(st, owner))
            o["stops"] = [x for x in o.get("stops") or [] if x.get("topic") != stop["topic"]] + [
                stop
            ]
        said.append((req, ch))
    outright = []
    for req in closes:
        req = {"gap": req} if isinstance(req, str) else dict(req or {})
        ref = req.get("gap") or req.get("id") or req.get("topic")
        g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        if not g:
            die(
                "no open gap %s to close (open: %s)"
                % (
                    ref,
                    ", ".join("%s %s" % (x.get("id"), x.get("topic")) for x in st["gaps"])
                    or "none",
                )
            )
        owner = owner_of(st, g["topic"])
        if owner is None:
            outright.append(req)
            continue
        rnd = again.get(owner["id"]) or again.setdefault(owner["id"], round_from_entry(st, owner))
        rnd["learner_closed_gaps"] = list(rnd.get("learner_closed_gaps") or []) + [
            dict(req, gap=g["id"], date=date)
        ]
    gap_changes = []
    for oid in [s["id"] for s in st["sessions"] if s["id"] in again]:
        entry, summary, _, _, closed = apply_round_again(
            st, next(s for s in st["sessions"] if s["id"] == oid), again[oid], today
        )
        gap_changes += closed
        for ch in closed:
            topics.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
        if oid != sid:
            continue
        for req in scores:
            tid = req["topic"]
            if tid in entry["undo"]["topics"]:
                topics.setdefault(tid, {}).update(
                    {
                        k: summary[tid][k]
                        for k in ("mastery", "step", "due", "interval_days", "calibration")
                    }
                )
            else:
                warnings.append(
                    "%s has been tested again since %s: the score is recorded, its schedule is "
                    "left as the later round set it" % (tid, sid)
                )
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if (outright or outright_stops) and sess is not None:
        agg_add_session(st["agg"], sess, -1)  # counted again below, with what it now lists
    for req in outright:
        ch = learner_close_gap(st, req, date, sess, sid)
        if sess is None:
            agg_overrides(st["agg"])["gaps"] += (
                1  # a round of an earlier period: counted all the same
            )
        topics.setdefault(ch["topic"], {})["gap_closed_by_learner"] = True
        gap_changes.append(ch)
    intervals = [int(x) for x in st["config"]["intervals_days"]]
    for (
        stop
    ) in outright_stops:  # no round of this period is the latest on the topic: stopped as it stands
        t = ensure_topic(st, stop["topic"])
        t.update(
            {
                "step": len(intervals) - 1,
                "stopped": date,
                "due": iso(parse_date(date) + dt.timedelta(days=intervals[-1])),
            }
        )
        for g in [g for g in st["gaps"] if g.get("topic") == stop["topic"]]:
            gap_changes.append(
                learner_close_gap(st, {"gap": g["id"], "stop": True}, date, sess, sid)
            )
        sess.setdefault("stops", []).append(dict(stop, outright=True))
    if (outright or outright_stops) and sess is not None:
        agg_add_session(st["agg"], sess)
    for req, ch in said:
        t = st["topics"].get(ch["topic"]) or {}
        topics.setdefault(ch["topic"], {}).update(
            {"stopped": True, "step": t.get("step"), "due": t.get("due")}
        )
    changes += stop_changes(st, said, sid, date, "override") + gap_changes
    lapse_positions(st, today)
    return changes, topics, warnings


def cmd_override(args):
    """After the close: the learner sets a score of a closed round themselves (--scores), closes
    a gap by request (--close-gaps) or stops a topic, "I know this, stop bringing it back"
    (--stops, with an optional position note). The ledger, the session document (its
    `learner_changes` and a line in the addendum) and the page file go into the publish set.
    Before the close they belong in the reflection JSON (`learner_scores`,
    `learner_closed_gaps`, `learner_stops`), which `close` handles the same way."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    scores = (load_json_arg(args.scores) if args.scores else None) or []
    closes = (load_json_arg(args.close_gaps) if args.close_gaps else None) or []
    stops = (load_json_arg(args.stops) if args.stops else None) or []
    scores, closes, stops = (
        [x] if isinstance(x, (dict, str)) else list(x) for x in (scores, closes, stops)
    )
    if not scores and not closes and not stops:
        die(
            'override needs --scores \'[{"topic": …, "score": N}]\', --close-gaps \'[{"gap": "G0007"}]\' '
            "or --stops '[{\"topic\": …}]'"
        )
    if st.get("unreflected"):
        die(
            "round %s is not closed yet: put `learner_scores`, `learner_closed_gaps` and `learner_stops` in its "
            'reflection JSON and run close (`{"skipped": true}` with them when there is no reflection)'
            % st["unreflected"]
        )
    sid = job_session(work, info, st, args.session)
    if (scores or stops) and not any(x.get("id") == sid for x in st["sessions"]):
        die(
            "round %s is %s: its scores can no longer be changed (a note can still be added with addendum)"
            % (
                sid,
                "from before the last progress review"
                if has_session(st, sid)
                else "not in the ledger",
            )
        )
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    changes, topics, warnings = amend_round(st, sid, scores, closes, iso(today), today, stops)
    sess = next((x for x in st["sessions"] if x.get("id") == sid), None)
    if scores or stops:
        doc["score"] = sess["score"]
    doc["learner_changes"] = list(doc.get("learner_changes") or []) + changes
    doc["addendum"] = (
        (doc.get("addendum") or "").rstrip()
        + "\n\n"
        + learner_changes_md(changes, "## Set by the learner · %s" % iso(today))
    ).strip() + "\n"

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "session": sid,
            "learner_changes": changes,
            "topics": topics,
            "open_gaps": len(st["gaps"]),
            "warnings": warnings,
        }
        if scores or stops:
            out["score"] = sess["score"]
        return out

    # never content-neutral: a learner-set score moves the topic's step and due date, a closed gap
    # takes its retest out of the plan, so a round prepared before this was planned on other facts
    commit(work, info, report, st, today, ROUND, log=True, session=doc, indent=1)


# ---------------------------------------------------------------- stats


def coding_analytics(log):
    items = [(s, it) for s in log for it in (s.get("items") or [])]
    coded = [(s, it, it.get("coding")) for s, it in items if it.get("coding")]
    art = {k: {"n": 0, "sum": 0.0, "scores": {}} for k in ART_MAX}
    art_f = {k: {"n": 0, "sum": 0.0, "scores": {}} for k in ART_MAX}
    idea_tot, idea_dom, errs = [], {k: [] for k in IDEA_MAX}, []
    for s, it, c in coded:
        bucket = art_f if it.get("type") == "focused" else art
        for k, v in (c.get("art") or {}).items():
            if k in bucket and isinstance(v, (int, float)):
                bucket[k]["n"] += 1
                bucket[k]["sum"] += float(v) / ART_MAX[k]
                bucket[k]["scores"][str(v)] = bucket[k]["scores"].get(str(v), 0) + 1
        idea = c.get("idea") or {}
        if idea and all(isinstance(idea.get(k), (int, float)) for k in IDEA_MAX):
            idea_tot.append(sum(idea[k] for k in IDEA_MAX))
            for k in IDEA_MAX:
                idea_dom[k].append(idea[k])
        for e in c.get("errors") or []:
            errs.append(
                dict(
                    e,
                    id=s.get("id"),
                    date=s.get("date"),
                    topic=it.get("topic"),
                    item_type=it.get("type"),
                )
            )

    def count(key, multi=False):
        out = {}
        for e in errs:
            vals = e.get(key) or []
            for v in vals if multi else [vals]:
                if v:
                    out.setdefault(v, []).append(e.get("id"))
        return {
            k: {"n": len(v), "sessions": sorted(set(x for x in v if x), key=id_num)}
            for k, v in sorted(out.items(), key=lambda kv: -len(kv[1]))
        }

    table, brier, exp_all, obs_all = {}, [], [], []
    for s, it in items:
        conf = (it.get("confidence") or "").lower()
        out = item_outcome(it)
        if conf in CONF_PROB and out is not None:
            row = table.setdefault(conf, {"n": 0, "expected": CONF_PROB[conf], "obs_sum": 0.0})
            row["n"] += 1
            row["obs_sum"] += out
            brier.append((CONF_PROB[conf] - out) ** 2)
            exp_all.append(CONF_PROB[conf])
            obs_all.append(out)
    for row in table.values():
        row["observed"] = round(row.pop("obs_sum") / row["n"], 2)
        row["gap"] = round(row["expected"] - row["observed"], 2)
    drills = [s.get("drill") for s in log if isinstance(s.get("drill"), dict)]
    gch = [g for s in log for g in (s.get("grade_changes") or [])]
    own = [g for g in gch if g.get("outcome") in LEARNER_SET_OUTCOMES]
    disputes = [g for g in gch if g.get("outcome") not in LEARNER_SET_OUTCOMES]
    shifts = [g for g in own if all(isinstance(g.get(k), (int, float)) for k in ("from", "to"))]
    scores = [s.get("score") for s in log if isinstance(s.get("score"), (int, float))]
    return {
        "sessions": len(log),
        "items": len(items),
        "items_coded": len(coded),
        "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        "art_domains": {
            k: {
                "label": ART_LABELS[k],
                "n": v["n"],
                "mean_fraction_of_max": round(v["sum"] / v["n"], 2) if v["n"] else None,
                "score_counts": v["scores"],
            }
            for k, v in art.items()
        },
        "art_domains_focused": {
            k: {
                "n": v["n"],
                "mean_fraction_of_max": round(v["sum"] / v["n"], 2) if v["n"] else None,
            }
            for k, v in art_f.items()
            if v["n"]
        },
        "items_by_type": {
            t: sum(1 for _, i in items if (i.get("type") == t or (t == "case" and is_case(i))))
            for t in ("case", "focused", "mcq")
        },
        "revised_idea": {
            "n": len(idea_tot),
            "mean_total": round(sum(idea_tot) / len(idea_tot), 2) if idea_tot else None,
            "share_high_quality": round(sum(1 for t in idea_tot if t >= 6) / len(idea_tot), 2)
            if idea_tot
            else None,
            "domain_means": {
                k: round(sum(v) / len(v), 2) if v else None for k, v in idea_dom.items()
            },
        },
        "errors": {
            "total": len(errs),
            "per_session": round(len(errs) / len(log), 2) if log else None,
            "by_category": count("category"),
            "by_knowledge_type": count("knowledge_type"),
            "by_reasoning_step": count("art_domain"),
            "by_severity": count("severity"),
            "by_bias": count("bias", multi=True),
            "critical": [
                {"id": e["id"], "topic": e["topic"], "element": e.get("element")}
                for e in errs
                if e.get("severity") == "critical"
            ],
            "with_bias_evidence": [
                {
                    "id": e["id"],
                    "topic": e["topic"],
                    "bias": e.get("bias"),
                    "evidence": e.get("bias_evidence"),
                }
                for e in errs
                if e.get("bias")
            ],
        },
        "confidence_calibration": {
            "table": table,
            "brier_score": round(sum(brier) / len(brier), 3) if brier else None,
            "overconfidence_index": round(
                sum(exp_all) / len(exp_all) - sum(obs_all) / len(obs_all), 2
            )
            if obs_all
            else None,
            "items_with_confidence": len(brier),
        },
        "reflection_skipped_share": round(
            sum(1 for s in log if (s.get("reflection") or {}).get("skipped")) / len(log), 2
        )
        if log
        else None,
        "drills": {
            "n": len(drills),
            "results": {r: sum(1 for d in drills if d.get("result") == r) for r in DRILL_RESULTS},
            "by_code": {
                c: [d.get("result") for d in drills if d.get("code") == c]
                for c in sorted({d.get("code") for d in drills if d.get("code")})
            },
        },
        "grade_disputes": {
            "n": len(disputes),
            "outcomes": {
                o: sum(1 for g in disputes if g.get("outcome") == o) for o in DISPUTE_OUTCOMES
            },
        },
        # what the learner set themselves: not disputes, the examiner's grading did not change
        "learner_overrides": {
            "scores": len(own),
            "mean_change": round(sum(g["to"] - g["from"] for g in shifts) / len(shifts), 2)
            if shifts
            else None,
            "gaps_closed": sum(len(s.get("learner_closed_gaps") or []) for s in log),
            # "I know this, stop bringing it back": counted apart (its score is among `scores`)
            "stops": sum(len(s.get("stops") or []) for s in log),
        },
    }


def agg_analytics(agg):
    cal = {
        k: {
            "n": v[0],
            "expected": CONF_PROB[k],
            "observed": round(v[1] / v[0], 2) if v[0] else None,
        }
        for k, v in agg["calibration"].items()
        if v[0]
    }
    return {
        "sessions": agg["sessions"],
        "items": agg["items"],
        "mean_score": round(agg["score_sum"] / agg["score_n"], 2) if agg["score_n"] else None,
        "minutes": agg["minutes"],
        "reading_minutes": agg["reading_minutes"],
        "mcq_accuracy": round(agg["mcq_correct"] / agg["mcqs"], 2) if agg["mcqs"] else None,
        "focused": agg.get("focused", 0),
        "focused_mean_mastery": round(agg.get("focused_mastery_sum", 0.0) / agg["focused"], 2)
        if agg.get("focused")
        else None,
        "art_domains_focused": {
            k: {"n": v[1], "mean_fraction_of_max": round(v[0] / v[1], 2)}
            for k, v in (agg.get("art_focused") or {}).items()
            if v[1]
        },
        "art_domains": {
            k: {
                "label": ART_LABELS[k],
                "n": v[1],
                "mean_fraction_of_max": round(v[0] / v[1], 2) if v[1] else None,
            }
            for k, v in agg["art"].items()
        },
        "revised_idea": {
            "n": agg["idea"][1],
            "mean_total": round(agg["idea"][0] / agg["idea"][1], 2) if agg["idea"][1] else None,
            "share_high_quality": round(agg["idea"][2] / agg["idea"][1], 2)
            if agg["idea"][1]
            else None,
        },
        "errors": agg["errors"],
        "confidence_calibration": {
            "table": cal,
            "brier_score": round(agg["brier"][0] / agg["brier"][1], 3) if agg["brier"][1] else None,
            "items_with_confidence": agg["brier"][1],
        },
        "drills": agg["drills"],
        "grade_disputes": agg["disputes"],
        "learner_overrides": {
            "scores": agg_overrides(agg)["scores"],
            "gaps_closed": agg_overrides(agg)["gaps"],
            "stops": agg_overrides(agg).get("stops", 0),
        },
        "reflection_skipped": agg["reflection_skipped"],
    }


def timing_stats(st):
    """Measured time over the last timed rounds, for the review: medians per round, the pace
    against the defaults and the hint. Sessions without stamps (older versions) are left out."""
    rounds = timed_rounds(st)
    p = pace(st)
    hint = time_hint(st)
    med = lambda k: median([float((s["timing"].get(k)) or 0) for s in rounds])
    return {
        "timed_rounds": len(rounds),
        "session_ids": [s.get("id") for s in rounds],
        "median_minutes": p["median_minutes"],
        "budget_minutes": st["config"]["session_minutes"],
        "median_answering": med("answering"),
        "median_waiting": med("waiting"),
        "median_reading": med("reading"),
        "idle_cut_total": round(sum(float(s["timing"].get("idle_cut") or 0) for s in rounds), 1),
        "pace": p["own"],
        "estimate_factor": p["factor"],
        "hint": hint["text"] if hint else None,
    }


def cmd_stats(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    cfg, prof, rv = st["config"], st["profile"], st["review"]
    log = st["sessions"]
    start = parse_date(rv["period_start"])
    days = max(1, (today - start).days + 1) if start else None
    weeks = days / 7.0 if days else None
    minutes = [s.get("minutes") for s in log if isinstance(s.get("minutes"), (int, float))]
    reading = [
        s.get("reading_minutes") for s in log if isinstance(s.get("reading_minutes"), (int, float))
    ]
    mcq_total = sum(int(s.get("mcqs") or 0) for s in log)
    mcq_correct = sum(int(s.get("mcq_correct") or 0) for s in log)
    focused_m = [
        float(it.get("mastery") or 0)
        for s in log
        for it in s.get("items") or []
        if it.get("type") == "focused"
    ]
    period_ids = {s.get("id") for s in log}
    per_domain, calib = {}, {}
    improved, declined = [], []
    for tid, t in st["topics"].items():
        hist = [
            h
            for h in t.get("history") or []
            if parse_date(h[0]) and start and parse_date(h[0]) >= start
        ]
        if hist:
            d = t.get("domain") or domain_of(tid)
            dd = per_domain.setdefault(d, {"topics": 0, "attempts": 0, "mastery_sum": 0.0})
            dd["topics"] += 1
            dd["attempts"] += len(hist)
            dd["mastery_sum"] += float(hist[-1][1] or 0)
            for h in hist:
                calib[h[3] or "not_rated"] = calib.get(h[3] or "not_rated", 0) + 1
        full = t.get("history") or []
        if len(full) >= 2 and full[0][1] is not None and full[-1][1] is not None:
            if full[-1][1] - full[0][1] >= 1.5:
                improved.append({"topic": tid, "from": full[0][1], "to": full[-1][1]})
            elif full[0][1] - full[-1][1] >= 1.5:
                declined.append({"topic": tid, "from": full[0][1], "to": full[-1][1]})
    for v in per_domain.values():
        v["mean_latest_mastery"] = round(v.pop("mastery_sum") / v["topics"], 2)
    perf = [
        s.get("self_performance")
        for s in log
        if isinstance(s.get("self_performance"), (int, float))
    ]
    scores = [s.get("score") for s in log if isinstance(s.get("score"), (int, float))]
    long_open = [
        g
        for g in st["gaps"]
        if parse_date(g.get("opened") or g.get("date"))
        and (today - parse_date(g.get("opened") or g.get("date"))).days >= 60
    ]
    conf_err = {
        tid: n
        for tid, t in st["topics"].items()
        for n in [sum(1 for h in t.get("history") or [] if h[3] == "confident_error")]
        if n >= 2
    }
    learning = [
        {"id": s.get("id"), "n": i + 1, "date": s.get("date"), "point": k}
        for s in log
        for i, k in enumerate(s.get("key_learning") or [])
    ]
    checks = st["teaching_point_checks"]
    unchecked = [p for p in learning if "%s.%s" % (p["id"], p["n"]) not in checks]
    blind = []
    named = " ".join(((s.get("reflection") or {}).get("gaps") or "") for s in log).lower()
    for g in st["gaps"]:
        lbl = (st["topics"].get(g["topic"]) or {}).get("label") or ""
        if "self" not in (g.get("source") or []) and not (
            significant_tokens(lbl) & set(re.findall(r"[a-z]{5,}", named))
        ):
            blind.append({"topic": g["topic"], "label": lbl, "gap": g.get("gap")})
    in_period = [
        g
        for g in st["resolved"]
        if parse_date(g.get("resolved")) and start and parse_date(g["resolved"]) >= start
    ]
    out = {
        "ok": True,
        "period_start": iso(start),
        "period_end": iso(today),
        "sessions": len(log),
        "sessions_per_week": round(len(log) / weeks, 2) if weeks else None,
        "target_sessions_per_week": cfg["target_sessions_per_week"],
        "minutes_recorded": sum(minutes),
        "sessions_without_timing": len(log) - len(minutes),
        "estimated_total_minutes": sum(minutes)
        + (len(log) - len(minutes)) * int(cfg["session_minutes"]),
        "reading_minutes_reported": sum(reading),
        "timing": timing_stats(st),
        "items": {
            "cases": sum(1 for s in log for it in s.get("items") or [] if is_case(it)),
            "focused": len(focused_m),
            "focused_mean_mastery": round(sum(focused_m) / len(focused_m), 2)
            if focused_m
            else None,
            "mcqs": mcq_total,
            "mcq_correct": mcq_correct,
            "mcq_accuracy": round(mcq_correct / mcq_total, 2) if mcq_total else None,
        },
        "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        "mean_self_performance": round(sum(perf) / len(perf), 2) if perf else None,
        "per_domain": per_domain,
        "domains_not_covered": sorted(d for d in bp_weights(st) if d not in per_domain),
        "calibration_counts": calib,
        "topics_improved": improved,
        "topics_declined": declined,
        "gaps_resolved": [g for g in in_period if g.get("closed_by") != "learner"],
        "gaps_closed_by_learner": [g for g in in_period if g.get("closed_by") == "learner"],
        "open_gaps": st["gaps"],
        "gaps_open_60_days_or_more": long_open,
        "topics_with_repeated_confident_errors": conf_err,
        "graded_gaps_never_self_reported": blind,
        "key_learning": learning,
        "teaching_points_unchecked": unchecked,
        "domain_self_ratings": prof["domain_self_ratings"],
        "domain_emphasis": prof["domain_emphasis"],
        "journey": prof["journey"],
        "aim": prof["aim"],
        "goals": prof["goals"],
        "analysis": {
            "period": coding_analytics(log),
            "previous_period": coding_analytics(st["previous"]) if st["previous"] else None,
            "all_time": agg_analytics(st["agg"]),
        },
        "period_session_ids": sorted(period_ids, key=id_num),
        "previous_reviews": [
            {
                "date": r.get("date"),
                "doc": r.get("doc"),
                "headline": r.get("headline"),
                "change_plan": r.get("change_plan"),
            }
            for r in st["reviews"]
        ],
        "active_drills": st["drills"],
        "pending_errata": st["pending_errata"],
        "errata": st["errata"],
        # the learner's position notes in force, each listed at the review to keep or drop
        "positions": [
            dict(
                p,
                label=(st["topics"].get(p.get("topic")) or {}).get("label"),
                lapses=iso(position_lapses(p)),
            )
            for p in standing_positions(st, today)
        ],
        # the blueprint's guideline tags (issue #90): what their check records say, for the review
        "guidelines": stats_guidelines(work, info, st, today),
    }
    print(json.dumps(out, indent=1, ensure_ascii=False))


# ---------------------------------------------------------------- review, position, snooze, settings, theme


def cmd_review(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    rv = load_json_arg(args.review) or {}
    prof, cfg = st["profile"], st["config"]
    if rv.get("config_changes"):
        deep_merge(cfg, rv["config_changes"])
    if rv.get("profile_changes"):
        was = copy.deepcopy(prof)
        deep_merge(prof, rv["profile_changes"])
        set_paragraphs(prof, was, rv["profile_changes"])
        check_paragraphs(prof)
    fill_defaults(st)  # a null given reads as it does in a stored ledger
    for d, r in (rv.get("domain_self_ratings") or {}).items():
        prof["domain_self_ratings"][canon_domain(st, d.upper())] = r
    for d, e in (rv.get("domain_emphasis") or {}).items():
        prof["domain_emphasis"][canon_domain(st, d.upper())] = e
    warnings = []
    iv = int(cfg["review_interval_days"])
    if not 30 <= iv <= 90:
        warnings.append("review_interval_days %d is outside the recommended 30–90" % iv)
    next_due = today + dt.timedelta(days=iv)
    entry = {
        "date": iso(today),
        "doc": rv.get("doc") or rv.get("report_file"),
        "period_start": st["review"]["period_start"],
        "sessions": len(st["sessions"]),
        "headline": clip(rv.get("headline") or (rv.get("analysis") or {}).get("headline"), 400),
        "summary": clip(rv.get("summary"), 400),
        "goals": rv.get("goals"),
        "change_plan": rv.get("change_plan"),
        "deep_analysis": bool(rv.get("deep_analysis")),
        "learner_feedback": rv.get("learner_feedback"),
        "config_changes": rv.get("config_changes"),
        "key_figures": rv.get("key_figures") or rv.get("stats"),
    }
    if "drill_targets" in rv:
        drills = []
        for d in rv["drill_targets"] or []:
            if not d.get("code"):
                die("each drill target needs a 'code' such as bias:premature_closure")
            drills.append(
                {
                    "code": d["code"],
                    "description": d.get("description"),
                    "rate": max(0.0, min(1.0, float(d.get("rate", 0.33)))),
                    "set": iso(today),
                    "until": d.get("until") or iso(next_due),
                }
            )
        st["drills"] = drills
        entry["drill_targets"] = drills
    checks = st["teaching_point_checks"]
    n = max([id_num(e.get("id")) for e in st["errata"] + st["pending_errata"]] + [0]) + 1
    new_errata = []
    for c in rv.get("teaching_point_checks") or []:
        if not c.get("id") or c.get("status") not in (
            "current",
            "changed",
            "superseded",
            "uncertain",
        ):
            die("teaching_point_checks need 'id' and status current|changed|superseded|uncertain")
        checks[c["id"]] = {
            "checked": iso(today),
            "status": c["status"],
            "note": clip(c.get("note"), 300),
            "source": clip(c.get("source"), 200),
        }
        if c["status"] in ("changed", "superseded"):
            e = {
                "id": "E%04d" % n,
                "corrects": c["id"].split(".")[0],
                "point_id": c["id"],
                "point": clip(c.get("point"), 300),
                "correction": clip(c.get("note"), 400),
                "source": clip(c.get("source"), 200),
                "found": iso(today),
                "found_at": "review",
            }
            n += 1
            st["pending_errata"].append(e)
            checks[c["id"]]["erratum"] = e["id"]
            new_errata.append(e["id"])
    entry["errata_found"] = new_errata
    pos = rv.get("positions") or {}
    if pos:
        held = {p.get("id"): p for p in st["positions"]}
        for pid in list(pos.get("keep") or []) + list(pos.get("drop") or []):
            if pid not in held:
                die("no position note %s (notes: %s)" % (pid, ", ".join(held) or "none"))
        for pid in pos.get("keep") or []:
            held[pid]["confirmed"] = iso(today)
        st["positions"] = [
            p for p in st["positions"] if p.get("id") not in set(pos.get("drop") or [])
        ]
        entry["positions"] = {
            "kept": list(pos.get("keep") or []),
            "dropped": list(pos.get("drop") or []),
        }
    lapsed = lapse_positions(st, today)
    if lapsed:
        entry.setdefault("positions", {})["lapsed"] = [p["id"] for p in lapsed]
    st["reviews"].append(entry)
    # close the period: current sessions become the previous period
    st["previous"] = [to_previous(s) for s in st["sessions"]]
    st["sessions"] = []
    st["unreflected"] = None
    st["review"] = {
        "last": iso(today),
        "next_due": iso(next_due),
        "period_start": iso(today + dt.timedelta(days=1)),
    }

    def report():
        return {
            "ok": True,
            "gen": st["gen"],
            "reviews": len(st["reviews"]),
            "next_review_due": iso(next_due),
            "drills": st["drills"],
            "positions": entry.get("positions"),
            "pending_errata": [e["id"] for e in st["pending_errata"]],
            "warnings": warnings,
        }

    commit(work, info, report, st, today, ROUND, log=True, then=written, indent=1)


def cmd_position(args):
    """The learner's position notes (issue #75). Alone: the notes in force, writing nothing.
    `--drop ID`: the learner takes a note back (at any time). `--reopened ID`: the checker found
    that guidance on that point changed since the note was written and the examiner raised it
    once more; it is not raised again. The ledger and the page file go into the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    held = {p.get("id"): p for p in standing_positions(st, today)}

    def listed():
        return [
            dict(position_for_round(p), topic=p.get("topic"), lapses=iso(position_lapses(p)))
            for p in standing_positions(st, today)
        ]

    if not args.drop and not args.reopened:
        print(json.dumps({"ok": True, "positions": listed()}, indent=1, ensure_ascii=False))
        return
    for pid in [x for x in (args.drop, args.reopened) if x]:
        if pid not in held:
            die("no position note %s in force (notes: %s)" % (pid, ", ".join(held) or "none"))
    if args.reopened:
        if held[args.reopened].get("reopened"):
            die(
                "position note %s was raised once more already, on %s: it is not raised again"
                % (args.reopened, held[args.reopened]["reopened"])
            )
        held[args.reopened]["reopened"] = iso(today)
    if args.drop:
        st["positions"] = [p for p in st["positions"] if p.get("id") != args.drop]
    lapse_positions(st, today)
    # a round prepared ahead stays usable: it was written to respect the note, and the examiner
    # reads the notes from the ledger when grading
    commit(
        work,
        info,
        lambda: {
            "ok": True,
            "gen": st["gen"],
            "dropped": args.drop,
            "reopened": args.reopened,
            "positions": listed(),
        },
        st,
        today,
        NEUTRAL,
        indent=1,
    )


def cmd_snooze(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    st["review"]["next_due"] = iso(today + dt.timedelta(days=args.days))
    # when the review is due does not change a round: the prepared one stays
    commit(
        work,
        info,
        lambda: {"ok": True, "gen": st["gen"], "next_review_due": st["review"]["next_due"]},
        st,
        today,
        NEUTRAL,
    )


def changed_keys(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def round_estimate(st):
    """What settings and init print about the round: the mix, its estimate and, once rounds
    are timed, what the estimate rests on (`basis`) and the hint."""
    mix, minutes, n = mix_estimate(st)
    force = mix_in_force(st)
    out = {"mix": mix_text(force if force["case_every"] > 1 else mix), "estimated_minutes": minutes}
    if force["case_every"] > 1:
        out["next_round"] = mix_text(
            mix
        )  # the estimate is for the next round, with or without its case
    if n:
        out["basis"] = based_on(n)
    hint = time_hint(st)
    if hint:
        out["time_hint"] = hint["text"]
    return out


def settings_in_effect(st, section):
    """The config or the profile of a ledger with listening and the podcast sources in the
    form they take effect in, for comparing two versions of the settings."""
    out = dict(st[section])
    if section == "config":
        out = effective_config(out)  # the usage preset's settings as they take effect
        out["listening"] = out["listening"] is not False
        for k in ("figures", "flashcards", "under_the_hood", "basis_questions"):
            out[k] = out.get(k) is not False
        out["evidence_ladder"] = bool(out["evidence_ladder"])
    else:
        out["podcast_sources"] = podcast_sources(out["podcast_sources"], "profile.podcast_sources")
    return out


def check_setting_changes(changes):
    """Refuse a settings change the engine would not store as given: an on/off setting that is
    not true or false (null included), and a session length that is not a positive number of
    minutes (null leaves the length to the default, 20, as in a stored ledger)."""
    if not isinstance(changes, dict):
        die("config changes must be a JSON object")
    for k in (
        "listening",
        "evidence_ladder",
        "figures",
        "flashcards",
        "under_the_hood",
        "basis_questions",
    ):
        if k in changes and not isinstance(changes[k], bool):
            die("config.%s must be true or false" % k)
    if "guideline_sweeps" in changes and changes["guideline_sweeps"] not in GUIDELINE_SWEEPS:
        die("config.guideline_sweeps must be one of %s" % ", ".join(GUIDELINE_SWEEPS))
    if "usage" in changes and changes["usage"] not in USAGE_MODES:
        die("config.usage must be one of %s" % ", ".join(USAGE_MODES))
    mine = changes.get("set_by_learner", [])
    if not isinstance(mine, list) or any(k not in PRESET_KEYS for k in mine):
        die("config.set_by_learner must be a list of settings among %s" % ", ".join(PRESET_KEYS))
    v = changes.get("session_minutes")
    if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
        die("config.session_minutes must be a positive number of minutes")


def cmd_settings(args):
    """Change settings: the changed ledger goes into the publish set, with the page file and the
    page if it is out of date, so a settings change is one command. A change that can alter
    what a round contains also empties the prepared round; one that cannot (CONTENT_NEUTRAL_*)
    keeps it. `prepared` in the output says which, and why."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    was = copy.deepcopy({k: st.get(k) for k in ("config", "profile", "blueprint")})
    cfg_changes = load_json_arg(args.config) if args.config else {}
    prof_changes = load_json_arg(args.profile) if args.profile else {}
    check_setting_changes(cfg_changes or {})
    deep_merge(st["config"], cfg_changes or {})
    note_set_by_learner(st["config"], cfg_changes or {})
    if "usage" in (cfg_changes or {}) and "usage_set_at" not in cfg_changes:
        st["config"]["usage_set_at"] = (
            now_ts()
        )  # a later page setting of the usage is judged against it
    if any(k in EXTRAS for k in cfg_changes or {}) and "extras_set_at" not in cfg_changes:
        st["config"]["extras_set_at"] = now_ts()  # and one of the extras against this
    if "utc_offset" in (prof_changes or {}):
        utc_offset(prof_changes["utc_offset"])
    deep_merge(st["profile"], prof_changes or {})
    fill_defaults(st)  # a null given reads as it does in a stored ledger
    set_paragraphs(st["profile"], was["profile"] or {}, prof_changes or {})
    check_paragraphs(st["profile"])
    if "podcast_sources" in (prof_changes or {}):
        st["profile"]["podcast_sources"] = podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        )
    if any(k in (cfg_changes or {}) for k in ("mcqs", "focused", "case")):
        check_round_mix(st["config"])
        if "round_set_at" not in cfg_changes:
            st["config"]["round_set_at"] = (
                now_ts()
            )  # a new value: any earlier page setting is now superseded
    if "review_interval_days" in (cfg_changes or {}):
        anchor = (
            parse_date(st["review"]["last"]) or parse_date(st["review"]["period_start"]) or today
        )
        st["review"]["next_due"] = iso(
            anchor + dt.timedelta(days=int(st["config"]["review_interval_days"]))
        )
    if args.blueprint:
        st["blueprint"] = read_blueprint(args.blueprint)
        migrate_domains(st)
    # what changed decides whether the round prepared ahead still stands: the values, not the
    # keys that were sent (setting a value it already has changes nothing). Listening and the
    # podcast sources are compared as they take effect: a ledger without them has listening on
    # and no sources, so saying so again changes nothing.
    affects = [
        k
        for k in changed_keys(settings_in_effect(was, "config"), settings_in_effect(st, "config"))
        if k not in CONTENT_NEUTRAL_CONFIG
    ]
    affects += [
        "profile." + k
        for k in changed_keys(settings_in_effect(was, "profile"), settings_in_effect(st, "profile"))
        if k not in CONTENT_NEUTRAL_PROFILE
    ]
    if args.blueprint and st["blueprint"] != was["blueprint"]:
        affects.append("blueprint")

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "config": st["config"],
            "review": st["review"],
            **guideline_context(st),
            "listening": listening_status(st),
            "figures": figures_status(st),
            "extras": extras_status(st),
            "usage": usage_status(st),
        }
        out["round"] = round_estimate(st)  # what to confirm a new mix with
        if any(k in (prof_changes or {}) for k in ("journey", "aim", "journey_label", "aim_tags")):
            out["profile"] = {
                k: st["profile"][k] for k in ("journey", "journey_label", "aim", "aim_tags")
            }
        if labels_needed(st):
            out["labels_needed"] = labels_needed(st)
        out["prepared"] = (
            {
                "kept": False,
                "changed": affects,
                "why": "set aside: %s can change what a round contains, so the next round is "
                "planned and written at its start" % ", ".join(affects),
            }
            if affects
            else {
                "kept": True,
                "why": "kept: nothing that changes what a round contains was changed",
            }
        )
        return out

    commit(work, info, report, st, today, ROUND if affects else NEUTRAL)


def cmd_theme(args):
    """The learner changes the theme of the block: `--set DOMAIN` (an id, a name or part of one)
    or `--another` (the next proposal). With neither, prints the block, the proposal and the
    domains to choose from, and writes nothing. Like `settings`, the changed ledger goes into
    the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    if not args.set and not args.another:
        p = propose_theme(st) or {"ranking": []}
        bp = st["blueprint"]
        order = p["ranking"] + [d for d in bp if d not in p["ranking"]]
        print(
            json.dumps(
                {
                    "ok": True,
                    "changed": False,
                    "block": status_block(st),
                    "next_block": block_end(st),
                    "choices": [
                        {
                            "id": d,
                            "name": domain_name(st, d),
                            "topics": len((bp[d] or {}).get("topics") or {}),
                        }
                        for d in order
                    ],
                },
                ensure_ascii=False,
            )
        )
        return
    if args.set and args.another:
        die("theme takes --set DOMAIN or --another, not both")
    res = change_theme(st, theme=args.set, another=args.another)
    block = status_block(st)
    out = {
        "ok": True,
        "changed": res["changed"],
        "block": block,
        "was": res["was"],
        "say": ("New block: %s. Round 1 of %d." % (res["reason"], block["length"]))
        if res["changed"]
        else "%s is already the theme. %s." % (block["name"], block["line"]),
    }
    if not res["changed"]:
        print(json.dumps(out, ensure_ascii=False))
        return
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, ROUND)


# ---------------------------------------------------------------- a mapping onto a two-level blueprint (issue #81)
#
# A ledger with history moves to a two-level blueprint once: a mapping file says, for past items,
# which sub-topic each actually tested (which may sit under another disease), for open gaps where
# they go, and which retired diseases fold into another. Each past question goes to the sub-topic
# it tested; sub-topics never tested start as new; a disease keeps its due date. The mapping is
# applied through the normal write path (`apply-mapping`), never by editing the ledger by hand.

MAPPING_TYPES = {"mcq": "mcq", "focused": "focused", "case": "case", "essay": "case"}


def read_mapping(path):
    """The mapping file as {"name", "items": [...], "gaps": [...], "topics": [...], "text"}: JSON
    (state_schema.md §9) or a markdown table with the columns Session, Item, Recorded under and
    Goes to (a row whose Session is "gap" maps the open gap on its topic; "topic" retires the
    topic into the one it goes to; a Session cell may list several sessions; the first id in
    Goes to is the target, so "CARD-02d (touches CARD-10b)" and "stays GEN-10" read as meant)."""
    try:
        text = read_text(path)
    except OSError:
        die("mapping file not found: %s" % path)
    if path.endswith(".json"):
        try:
            m = json.loads(text)
        except json.JSONDecodeError as e:
            die("invalid JSON in %s: %s" % (path, e))
        if not isinstance(m, dict):
            die('a mapping file is {"items": [...], "gaps": [...], "topics": [...]}')
        out = {k: list(m.get(k) or []) for k in ("items", "gaps", "topics")}
        out["name"] = m.get("name") or os.path.basename(path)
    else:
        out = {"items": [], "gaps": [], "topics": [], "name": os.path.basename(path)}
        cols = None
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("|"):
                cols = None if not line else cols
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            low = [c.lower().strip("*_` ") for c in cells]
            if "session" in low and "goes to" in low:
                cols = {name: low.index(name) for name in low}
                continue
            if cols is None or all(re.match(r"^:?-+:?$", c) for c in cells if c):
                continue
            cell = lambda name: (
                cells[cols[name]] if name in cols and cols[name] < len(cells) else ""
            )
            to = re.search(BP_ID_RE, cell("goes to"))
            under = re.search(BP_ID_RE, cell("recorded under"))
            if not to:
                continue
            kind = cell("session").lower().strip("*_` ")
            if kind == "gap":
                out["gaps"].append({"topic": under.group(0) if under else None, "to": to.group(0)})
            elif kind in ("topic", "disease"):
                out["topics"].append(
                    {"topic": under.group(0) if under else None, "to": to.group(0)}
                )
            else:
                for sid in re.findall(r"S\d{4}", cell("session")):
                    e = {
                        "session": sid,
                        "type": cell("item").lower().strip("*_` "),
                        "topic": under.group(0) if under else None,
                        "to": to.group(0),
                    }
                    if cell("stem"):
                        e["stem"] = cell("stem")
                    out["items"].append(e)
    out["text"] = text
    return out


def mapping_target(st, to):
    """(topic, sub-topic) that `to` names in the ledger's blueprint: a sub-topic (and its
    topic), or a topic alone; None when the blueprint has neither."""
    subs = bp_subtopics(st)
    if to in subs:
        return subs[to]["topic"], to
    if to in bp_topics(st):
        return to, None
    return None


def merge_gaps(kept, others):
    """One open gap from several the mapping puts on one topic (the ledger keeps one per topic):
    the texts joined, every source, the earliest opening, and still awaiting its retest if any
    of them was."""
    g = dict(kept)
    texts = [x.get("gap") for x in [kept] + others if x.get("gap")]
    g["gap"] = clip("; ".join(dict.fromkeys(texts)), CLIP_GAP)
    srcs = set()
    for x in [kept] + others:
        v = x.get("source") or []
        srcs |= set([v] if isinstance(v, str) else v)
    g["source"] = sorted(srcs)
    opened = [
        x.get("opened") or x.get("date")
        for x in [kept] + others
        if x.get("opened") or x.get("date")
    ]
    if opened:
        g["opened"] = min(opened)
    dates = [x.get("date") for x in [kept] + others if x.get("date")]
    if dates:
        g["date"] = max(dates)
    selves = [x.get("self") for x in [kept] + others if x.get("self")]
    g["self"] = clip("; ".join(selves), 200) if selves else kept.get("self")
    if any(gap_awaits_retest(x) for x in [kept] + others):
        g.pop("last_retested", None)
    if not g.get("subtopic"):
        sub = next((x.get("subtopic") for x in others if x.get("subtopic")), None)
        if sub:
            g["subtopic"] = sub
    return g


def apply_mapping(st, mapping, today):
    """Apply `mapping` (read_mapping) to ledger `st`, in place. Every problem is collected and
    the command stops with all of them before anything changes. Returns what apply-mapping
    prints."""
    problems = []
    if st.get("unreflected"):
        die(
            "round %s is waiting for its reflection: close it (or record it as skipped) before the mapping "
            "is applied" % st["unreflected"]
        )
    digest = hashlib.sha256(mapping["text"].encode("utf-8")).hexdigest()
    done = next((m for m in st["mappings"] if m.get("sha256") == digest), None)
    if done:
        die("this mapping was applied on %s already: nothing to do" % done.get("date"))
    if not bp_subtopics(st):
        die(
            "the ledger's blueprint has no sub-topics: set the two-level blueprint first "
            "(`settings --work W --blueprint FILE`, in the same job), then apply the mapping"
        )
    number_gaps(st)  # gaps from older ledgers are named by id from here on
    bpt = bp_topics(st)
    history = st["previous"] + st["sessions"]
    by_id = {s.get("id"): s for s in history}
    # items: each entry names one recorded item, by session, type and the topic it was recorded under
    moves, seen = [], {}
    for n, e in enumerate(mapping["items"], 1):
        e = e if isinstance(e, dict) else {}
        tag = "items[%d] (%s %s %s)" % (n, e.get("session"), e.get("type"), e.get("topic"))
        sess = by_id.get(e.get("session"))
        typ = MAPPING_TYPES.get(str(e.get("type") or "").lower())
        target = mapping_target(st, e.get("to"))
        if sess is None:
            problems.append("%s: no session %s in the ledger" % (tag, e.get("session")))
            continue
        if typ is None:
            problems.append("%s: 'type' must be mcq, focused or case" % tag)
            continue
        if target is None:
            problems.append(
                "%s: 'to' %s is neither a sub-topic nor a topic of the blueprint"
                % (tag, e.get("to"))
            )
            continue
        cands = [
            it
            for it in sess.get("items") or []
            if ("case" if is_case(it) else it.get("type")) == typ
            and (it.get("recorded_under") or it.get("topic")) == e.get("topic")
        ]
        if e.get("stem"):
            cands = [
                it for it in cands if str(e["stem"]).lower() in str(it.get("stem") or "").lower()
            ]
        if e.get("n") is not None:
            try:
                cands = [cands[int(e["n"]) - 1]]
            except (ValueError, IndexError):
                cands = []
        if len(cands) != 1:
            problems.append(
                "%s: %s"
                % (
                    tag,
                    "no such item"
                    if not cands
                    else '%d items match: add "stem" (words of its stem) or "n"' % len(cands),
                )
            )
            continue
        if id(cands[0]) in seen:
            problems.append("%s: the same item as items[%d]" % (tag, seen[id(cands[0])]))
            continue
        seen[id(cands[0])] = n
        moves.append((sess, cands[0], target))
    # retired topics: every item and gap still on them goes to the topic named
    retire = {}
    for n, e in enumerate(mapping["topics"], 1):
        e = e if isinstance(e, dict) else {}
        tag = "topics[%d] (%s)" % (n, e.get("topic"))
        src, dst = e.get("topic"), e.get("to")
        if not src or (
            src not in st["topics"]
            and not any(it.get("topic") == src for s in history for it in s.get("items") or [])
        ):
            problems.append("%s: no topic %s in the ledger" % (tag, src))
        elif dst not in bpt or dst == src:
            problems.append("%s: 'to' must be another topic of the blueprint" % tag)
        else:
            retire[src] = dst
    # gaps: by id, or as the open gap on a topic
    gap_to = {}
    for n, e in enumerate(mapping["gaps"], 1):
        e = e if isinstance(e, dict) else {}
        ref = e.get("gap") or e.get("topic")
        tag = "gaps[%d] (%s)" % (n, ref)
        g = next((x for x in st["gaps"] if ref and ref in (x.get("id"), x.get("topic"))), None)
        target = mapping_target(st, e.get("to"))
        if g is None:
            problems.append("%s: no open gap %s" % (tag, ref))
        elif target is None:
            problems.append(
                "%s: 'to' %s is neither a sub-topic nor a topic of the blueprint"
                % (tag, e.get("to"))
            )
        elif id(g) in gap_to:
            problems.append("%s: that gap is mapped twice" % tag)
        else:
            gap_to[id(g)] = target
    if problems:
        die("the mapping cannot be applied: " + "; ".join(problems) + ". Nothing was changed.")

    date = iso(today)
    topics_before = copy.deepcopy(st["topics"])
    affected, changed_sessions, moved_out = set(), set(), []
    sources = {}  # a topic the mapping gives items to: the topics they came from, latest last

    def move(sess, it, topic, sub):
        was = it.get("topic")
        if topic != was:
            it.setdefault("recorded_under", was)
            it["topic"] = topic
            affected.update((was, topic))
            sources.setdefault(topic, []).append((sess.get("date") or "", was))
        if sub:
            it["subtopic"] = sub
        else:
            it.pop("subtopic", None)
        changed_sessions.add(sess.get("id"))
        moved_out.append(
            dict(
                {
                    "session": sess.get("id"),
                    "type": "case" if is_case(it) else it.get("type"),
                    "from": it.get("recorded_under") or was,
                    "topic": topic,
                },
                **({"subtopic": sub} if sub else {}),
            )
        )

    for sess, it, (topic, sub) in moves:
        move(sess, it, topic, sub)
    for sess in history:
        for it in sess.get("items") or []:
            if it.get("topic") in retire:
                move(sess, it, retire[it["topic"]], None)
    for sess in history:  # what each session says it tested follows its items
        if sess.get("id") not in changed_sessions:
            continue
        old = list(sess.get("topics") or [])
        sess["topics"] = list(
            dict.fromkeys(it.get("topic") for it in sess.get("items") or [] if it.get("topic"))
        )
        why = sess.get("why")
        if isinstance(why, dict):
            for it in sess.get("items") or []:
                if it.get("recorded_under") in why and it["recorded_under"] not in sess["topics"]:
                    why.setdefault(it["topic"], why[it["recorded_under"]])
            for tid in [t for t in why if t in old and t not in sess["topics"]]:
                del why[tid]
        case = sess.get("case")
        it = next((x for x in sess.get("items") or [] if is_case(x)), None)
        if isinstance(case, dict) and it is not None:
            case["topic"] = it.get("topic")
            if it.get("subtopic"):
                case["subtopic"] = it["subtopic"]
            else:
                case.pop("subtopic", None)
    # gaps: moved, and merged where two land on one topic (the ledger keeps one open gap per topic)
    gaps_out, merged, staged = [], [], []
    for g in st["gaps"]:
        ng = dict(g)
        target = gap_to.get(id(g)) or (
            (retire[g["topic"]], None) if g.get("topic") in retire else None
        )
        if target:
            topic, sub = target
            if topic != g.get("topic"):
                ng.setdefault("recorded_under", g.get("topic"))
                affected.update((g.get("topic"), topic))
            ng["topic"] = topic
            if sub:
                ng["subtopic"] = sub
            elif topic != g.get("topic"):
                ng.pop("subtopic", None)
            gaps_out.append(
                {"id": g.get("id"), "from": g.get("topic"), "topic": topic, "subtopic": sub}
            )
        staged.append((g, ng))
    groups = {}
    for g, ng in staged:
        groups.setdefault(ng["topic"], []).append((g, ng))
    new_gaps = []
    for g, ng in staged:
        group = groups[ng["topic"]]
        if len(group) == 1:
            new_gaps.append(ng)
            continue
        kept = next((x for x in group if x[0].get("topic") == ng["topic"]), group[0])
        if kept[0] is not g:
            continue
        others = [x[1] for x in group if x is not kept]
        new_gaps.append(merge_gaps(ng, others))
        merged += [{"id": o.get("id"), "into": ng.get("id"), "topic": ng["topic"]} for o in others]
    st["gaps"] = new_gaps
    # retired topics: their record goes to the topic they fold into, unless it has its own
    for src, dst in retire.items():
        affected.update((src, dst))
        rec = st["topics"].pop(src, None)
        if rec is not None and dst not in st["topics"]:
            rec = dict(rec, domain=bpt[dst]["domain"], label=bpt[dst]["label"])
            st["topics"][dst] = rec
        for p in st["positions"]:
            if p.get("topic") == src:
                p["topic"] = dst
    # a topic that gets items and has no record yet: built from its items, on the schedule (step
    # and due date) of the topic its latest item came from
    new_records = []
    intervals = [int(x) for x in st["config"]["intervals_days"]]
    for tid, srcs in sources.items():
        if tid in st["topics"]:
            continue
        rows = []
        for sess in history:
            ms = [
                adjusted_item_mastery(it)[0]
                for it in sess.get("items") or []
                if it.get("topic") == tid and it.get("mastery") is not None
            ]
            if ms:
                rows.append([sess.get("date"), round_half(sum(ms) / len(ms)), None, "not_rated"])
        if not rows:
            continue
        src = topics_before.get(sorted(srcs)[-1][1]) or {}
        t = ensure_topic(st, tid)
        step = max(0, min(int(src.get("step") or 0), len(intervals) - 1))
        due = src.get("due") or iso(parse_date(rows[-1][0]) + dt.timedelta(days=intervals[step]))
        t.update(
            {
                "last": rows[-1][0],
                "attempts": len(rows),
                "mastery": rows[-1][1],
                "step": step,
                "due": due,
                "calibration": "not_rated",
                "history": rows[-CAP_HISTORY:],
            }
        )
        new_records.append({"topic": tid, "due": due, "from": sorted(srcs)[-1][1]})
    # the rounds the mapping changed, or that were the latest on a topic it changed, can no longer
    # be applied again: their undo records no longer fit the ledger (state_schema.md §9)
    affected.discard(None)
    frozen = []
    for sess in st["sessions"]:
        u = sess.get("undo")
        owns = (
            set((u or {}).get("topics") or {}) if u is not None else set(sess.get("topics") or [])
        )
        if sess.get("id") in changed_sessions or owns & affected:
            sess["undo"] = dict(u or {}, topics={}, frozen=date)
            sess["undo"].pop("partial", None)
            frozen.append(sess.get("id"))
    for g in st["gaps"]:
        if g.get("topic") and g["topic"] not in st["topics"]:
            ensure_topic(st, g["topic"])
    entry = {
        "date": date,
        "name": mapping.get("name"),
        "sha256": digest,
        "items": len(moved_out),
        "gaps": len(gaps_out),
        "topics": sorted(retire),
    }
    if merged:
        entry["merged"] = merged
    st["mappings"].append(entry)
    out = {
        "mapping": mapping.get("name"),
        "items": moved_out,
        "gaps": gaps_out,
        "merged": merged,
        "retired": [{"topic": a, "into": b} for a, b in retire.items()],
        "new_records": new_records,
        "frozen": frozen,
        "not_in_blueprint": sorted(
            t for t in st["topics"] if t not in bpt or is_retired(bpt[t]["label"])
        ),
    }
    return out


def cmd_apply_mapping(args):
    """Apply a mapping file to the ledger (issue #81): past items to the sub-topics they tested,
    open gaps to theirs, retired topics folded into others. Through the publish set like any
    change; `--check` prints what it would do and writes nothing."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    res = apply_mapping(st, read_mapping(args.mapping), today)
    out = dict({"ok": True, "check": bool(args.check)}, **res)
    if args.check:
        print(json.dumps(out, ensure_ascii=False))
        return
    lapse_positions(st, today)
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, ROUND)


# ---------------------------------------------------------------- init, blueprint export, validate


def read_blueprint(path):
    try:
        text = read_text(path)
    except OSError:
        die("blueprint not found: %s" % path)
    if path.endswith(".json"):
        try:
            return blueprint_shape(json.loads(text))
        except json.JSONDecodeError as e:
            die("invalid JSON in %s: %s" % (path, e))
    return blueprint_from_md(text)


def cmd_init(args):
    """Setup: the first ledger of a new learner, written into the publish set of the work folder
    with its page file, no prepared round and the page. The work folder needs no store yet; if
    one was read into it with `open` and already holds a ledger, --start-over is needed. The
    date: --today, else the learner's date at the UTC offset given in the profile, else UTC
    (never the date of an earlier job in the folder)."""
    work = args.work
    profile = load_json_arg(args.profile) or {}
    if isinstance(profile, dict) and "utc_offset" in profile:
        utc_offset(profile["utc_offset"])
    today = (
        given_today(args)
        or learner_today(profile if isinstance(profile, dict) else {})
        or dt.date.today()
    )
    os.makedirs(work, exist_ok=True)
    info = work_info(work)
    if info.get("state") and os.path.isfile(info["state"]) and not args.start_over:
        die(
            "the store read into this work folder already holds a ledger: change it with `settings`, "
            "or pass --start-over if the learner asked to start again from nothing"
        )
    if info.get("state") and os.path.isfile(info["state"]):
        refuse_newer(current_ledger(work, info)[0])  # never a way around the refusal
    st = new_state(today)
    deep_merge(st["profile"], profile)
    cfg_changes = load_json_arg(args.config) or {}
    check_setting_changes(cfg_changes)
    deep_merge(st["config"], cfg_changes)
    note_set_by_learner(
        st["config"], cfg_changes
    )  # what setup was told counts as the learner's own
    if "usage" in cfg_changes:
        st["config"]["usage_set_at"] = st["config"]["usage_set_at"] or now_ts()
    if any(k in EXTRAS for k in cfg_changes):
        st["config"]["extras_set_at"] = st["config"]["extras_set_at"] or now_ts()
    if blank(
        st["config"].get("guideline_region")
    ):  # a skipped answer: today's default, never an older one
        st["config"]["guideline_region"] = DEFAULT_CONFIG["guideline_region"]
    make_current(
        st
    )  # a profile given in the old fields (role, goals, notes) is folded too; a null reads as always
    check_paragraphs(st["profile"])
    for key, _, _ in PARAGRAPHS:
        if st["profile"][key].strip() and not st["profile"][key + "_set_at"]:
            st["profile"][key + "_set_at"] = now_ts()
    if st["profile"]["podcast_sources"] is not None:
        st["profile"]["podcast_sources"] = podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        )
    st["profile"]["onboarded_at"] = iso(today)
    check_round_mix(st["config"])
    st["config"]["round_set_at"] = st["config"]["round_set_at"] or now_ts()
    st["blueprint"] = read_blueprint(args.blueprint)
    migrate_domains(st)
    iv = int(st["config"]["review_interval_days"])
    st["review"] = {
        "last": None,
        "next_due": iso(today + dt.timedelta(days=iv)),
        "period_start": iso(today),
    }
    st["gen"] = 0  # no write yet: the commit step counts this first one as generation 1
    if not info:
        info = {"store": None, "state": None, "version": None, "prefs": None}
    info.update({"session_id": st["next_id"], "started": iso(today)})
    if (
        args.start_over
    ):  # nothing of the old ledger is carried on: not its page file, not this job's files
        info["state"] = None
        for rel in (STATE_PATH, PAGE_PATH):
            if in_work(work, os.path.join(PUBLISH_DIR, rel)):
                os.remove(os.path.join(work, PUBLISH_DIR, rel))
    save_json(info, os.path.join(work, WORK_FILE))

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "domains": list(st["blueprint"]),
            "topics": len(bp_live_topics(st)),
        }
        out["round"] = round_estimate(st)
        out["usage"] = usage_status(st)
        out["extras"] = extras_status(st)
        if labels_needed(st):
            out["labels_needed"] = labels_needed(st)
        return out

    def then(out, path):
        if not store_file(
            work, info, "index.html"
        ):  # a new store: the page goes with the first ledger
            publish_text(work, "index.html", read_text(PAGE_TEMPLATE))
        out = written(out, path)
        out["work"] = os.path.abspath(work)
        return out

    # the first write of the ledger: generation 1, no prepared round
    commit(work, info, report, st, today, ROUND, fresh_page=bool(args.start_over), then=then)


BLUEPRINT_REPO = "https://github.com/eliaseythorsson/clinical-cme"


def blueprint_slug(text):
    """'Paediatrics / neonatology' -> 'paediatrics-neonatology': a file name for a shared blueprint."""
    out = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return out[:60].strip("-") or "specialty"


def cmd_blueprint_export(args):
    """A blueprint drafted at setup, as files the learner can send back to the repo (issue #56;
    blueprints/README.md): the blueprint as the ledger holds it, and a note of what it is for. Nothing
    of the learner goes into either (no paragraphs, history, scores or name); the ledger is not
    written."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    prof, bp = st["profile"], st["blueprint"]
    if not bp:
        die("the ledger holds no blueprint to export")
    specialty = " / ".join(
        x
        for x in (prof.get("specialty"), prof.get("subspecialty"))
        if isinstance(x, str) and x.strip()
    )
    slug = blueprint_slug(specialty)
    os.makedirs(args.out, exist_ok=True)
    jpath, mpath = os.path.join(args.out, slug + ".json"), os.path.join(args.out, slug + ".md")
    save_json(bp, jpath)
    topics = {d: [t for t in (info_ or {}).get("topics") or {}] for d, info_ in bp.items()}
    subs = sum(
        len(g or {})
        for info_ in bp.values()
        for g in ((info_ or {}).get("subtopics") or {}).values()
    )
    lines = [
        "# Blueprint: %s" % (specialty or "specialty"),
        "",
        'Drafted at setup on %s with the clinical-cme skill %s, for the guideline region "%s".'
        % (iso(today), SKILL_VERSION, st["config"]["guideline_region"]),
        "Practice setting: %s." % (", ".join(prof.get("practice_setting") or []) or "not given"),
        "",
        "To contribute it: open an issue or a pull request at %s that adds `%s` to `blueprints/` "
        "(blueprints/README.md says how it is checked). Licence of contributed blueprints: CC BY-NC 4.0."
        % (BLUEPRINT_REPO, slug + ".json"),
        "",
        "| Area | Name | Weight | Topics |",
        "|---|---|---|---|",
    ]
    for d, info_ in bp.items():
        lines.append(
            "| %s | %s | %s | %d |"
            % (d, (info_ or {}).get("name") or d, (info_ or {}).get("weight", ""), len(topics[d]))
        )
    lines += [
        "",
        "%d areas, %d topics, %d sub-topics." % (len(bp), sum(map(len, topics.values())), subs),
        "",
    ]
    with open(mpath, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(
        json.dumps(
            {
                "ok": True,
                "specialty": specialty,
                "files": [jpath, mpath],
                "areas": len(bp),
                "topics": sum(map(len, topics.values())),
                "subtopics": subs,
                "send_to": BLUEPRINT_REPO + "/issues/new",
            },
            ensure_ascii=False,
        )
    )


def cmd_validate(args):
    """Check a ledger against its declared shape (LEDGER_SHAPE, the settings and the profile, as
    the load step leaves it) and its own references. `upgrades` names the upgrade steps the stored
    ledger still needs (they run on every read; the next write stores them)."""
    if args.work:
        work, info = job(args)
        path = current_ledger(work, info)[1]
    elif args.state:
        path = args.state
    else:
        die("validate needs --work WORK_FOLDER (or a ledger file)")
    raw = load_json(path)
    check_schema(raw)
    upgrades = [] if newer_engine(raw) else upgrades_needed(raw)
    newer = newer_version(raw)
    st = make_current(raw)
    problems = shape_problems(st)
    seen = set()
    for s in st["sessions"] + st["previous"]:
        if not isinstance(s, dict):
            problems.append("a session that is not an object")
            continue
        if s.get("id") in seen:
            problems.append("duplicate session id %s" % s.get("id"))
        seen.add(s.get("id"))
    if st["next_id"] in seen:
        problems.append("next_id %s already used" % st["next_id"])
    if st["unreflected"] and st["unreflected"] not in seen:
        problems.append(
            "unreflected names session %s, which is not in the ledger" % st["unreflected"]
        )
    for tid, t in st["topics"].items():
        if isinstance(t, dict) and t.get("due") and not parse_date(t["due"]):
            problems.append("topic %s has a bad due date" % tid)
    gap_ids = set()
    for g in st["gaps"]:
        if g.get("topic") not in st["topics"]:
            problems.append("gap for unknown topic %s" % g.get("topic"))
        if g.get("id") and g["id"] in gap_ids:
            problems.append("duplicate gap id %s" % g["id"])
        gap_ids.add(g.get("id"))
    if isinstance(st["block"], dict) and st["block"].get("theme") not in st["blueprint"]:
        problems.append(
            "the block's theme %s is not an area of the blueprint" % st["block"].get("theme")
        )
    size = os.path.getsize(path)
    out = {
        "ok": not problems,
        "bytes": size,
        "sessions": len(st["sessions"]),
        "previous": len(st["previous"]),
        "topics": len(st["topics"]),
        "upgrades": upgrades,
        "problems": problems,
    }
    if newer:
        out["newer_version"] = newer
    print(json.dumps(out))
    return 0 if not problems else 1


# ---------------------------------------------------------------- store layout, fast path

# Every store keeps the same documents, at these relative paths.
STATE_PATH = "data/state.json"
PAGE_PATH = "data/page.json"  # the page file: exactly what the page may show (see page_doc)
OLD_INDEX_PATH = "data/index.json"  # what the page read before page 5.1; read once more, to migrate
PREPARED_PATH = (
    "data/prepared.json"  # the next round's short questions, drafted ahead (see cmd_prepare)
)
PAGE_SCHEMA = 1


def session_path(sid):
    return "data/sessions/%s.json" % sid


def review_path(date):
    return "data/reviews/%s.json" % date


# ---------------------------------------------------------------- the page file
#
# data/page.json is all the page reads of the store, apart from the session and review
# documents it opens when asked. It is rebuilt from the ledger on every write, so the blinding
# of the page is decided here and tested in Python: past sessions, topics already tested, the
# round mix, the block's theme, reviews and settings. Never an open gap, a topic's due date, a
# topic not yet tested, an active drill, the reason for a theme or the prepared round.

PAGE_SESSION_KEYS = (
    "id",
    "date",
    "title",
    "summary",
    "tags",
    "topics",
    "score",
    "minutes",
    "format",
    "drill",
    "reflected",
)  # `minutes`: the active time of the round (idle time cut)


def page_session(doc):
    """What the page lists of one past session (from its session document or the ledger)."""
    e = {k: doc.get(k) for k in PAGE_SESSION_KEYS}
    e["tags"], e["topics"] = list(e["tags"] or []), list(e["topics"] or [])
    if isinstance(e["drill"], dict):
        e["drill"] = e["drill"].get("code")
    if doc.get("url"):
        e["url"] = doc["url"]
    return e


# The library (issue #51): the reading pointers, listening picks and figure links (ADR 0016) of
# past sessions, and their Under the hood notes (#111), as the page's "Reading, listening &
# figures" view lists them. Only what a saved session document holds goes in, so nothing of it
# can be about a coming round; the reasons (`why`) stay in the session document, since they are
# written about what the learner missed. A note has no link and no minutes: its own text (`text`)
# is shown on the page instead, as safe Markdown.
PAGE_LIBRARY_MAX = 100
PAGE_LIBRARY_KINDS = {
    "reading": ("section",),
    "listening": ("show",),
    "figures": ("source", "look"),
    "under_the_hood": ("text",),
}  # kind: its own fields
PAGE_LIBRARY_BASE = ("session", "date", "kind", "topic", "label", "title", "link", "minutes")
PAGE_LIBRARY_UNLINKED = ("under_the_hood",)


def page_library_entry(e):
    """One library entry in its fixed form, or None for anything that is not one."""
    if not isinstance(e, dict) or e.get("kind") not in PAGE_LIBRARY_KINDS or not e.get("session"):
        return None
    linked = e["kind"] not in PAGE_LIBRARY_UNLINKED
    if not (
        isinstance(e.get("title"), str) and isinstance(e.get("link" if linked else "text"), str)
    ):
        return None
    base = [k for k in PAGE_LIBRARY_BASE if linked or k not in ("link", "minutes")]
    return {k: e.get(k) for k in base + list(PAGE_LIBRARY_KINDS[e["kind"]])}


def page_library_of(doc):
    """The library entries of one session document: its `reading` list, then its `listening`,
    then its `figures` (a figure's title is the finding it shows), then its Under the hood note."""
    out = []
    for kind in PAGE_LIBRARY_KINDS:
        items = doc.get(kind)
        items = [items] if isinstance(items, dict) else items
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict):
                it = dict(it, title=it.get("finding")) if kind == "figures" else it
                out.append(
                    page_library_entry(
                        dict(it, session=doc.get("id"), date=doc.get("date"), kind=kind, label=None)
                    )
                )
    return [e for e in out if e]


def page_lists(path, old_index=None):
    """The lists a page file carries from one write to the next, {"sessions", "reviews",
    "library"}: from the page file at `path`, else from the index older versions kept
    (`old_index`), else empty. The ledger drops old sessions (§5 of the schema), so these lists
    are the only place their entries stay; a missing or damaged file loses nothing the ledger
    or `rebuild-page` cannot put back."""
    for p in (path, old_index):
        if not p or not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(doc, dict) and isinstance(doc.get("sessions"), list):
            reviews, library = doc.get("reviews"), doc.get("library")
            return {
                "library": [
                    e
                    for e in map(page_library_entry, library if isinstance(library, list) else [])
                    if e
                ],
                "sessions": [
                    page_session(e) for e in doc["sessions"] if isinstance(e, dict) and e.get("id")
                ],
                "reviews": [
                    {k: r.get(k) for k in ("date", "title", "headline")}
                    for r in (reviews if isinstance(reviews, list) else [])
                    if isinstance(r, dict) and r.get("date")
                ],
            }
    return {"sessions": [], "reviews": [], "library": []}


def page_put_session(lists, doc):
    e = page_session(doc)
    old = next((x for x in lists["sessions"] if x.get("id") == e["id"]), None)
    if old and e.get("minutes") is None:
        e["minutes"] = old.get("minutes")
    lists["sessions"] = [x for x in lists["sessions"] if x.get("id") != e["id"]] + [e]
    # the session's reading and listening, as its document has them now
    lists["library"] = [
        x for x in lists.get("library") or [] if x.get("session") != e["id"]
    ] + page_library_of(doc)


def page_put_review(lists, doc):
    e = {"date": doc.get("date"), "title": doc.get("title"), "headline": doc.get("headline")}
    lists["reviews"] = [x for x in lists["reviews"] if x.get("date") != e["date"]] + [e]


def page_deck(st):
    """The page file's `deck`: {url, cards_due, as_of}, or null while the learner has no deck."""
    d = st.get("deck")
    if not isinstance(d, dict) or not d.get("url"):
        return None
    out = {"url": d["url"], "cards_due": d.get("due"), "as_of": d.get("as_of")}
    out.update(page_deck_review(st, d.get("review")))
    return out


def page_deck_review(st, rev):
    """#106: what the page shows of the deck's reviews as of the last close that read them: how
    many cards are struggling, and recall by topic, only for topics already tested, in the order
    of their ids (never by recall, never marking the topics a struggling card will bring back)."""
    if not isinstance(rev, dict):
        return {"struggling": None, "recall": [], "recall_days": None}
    rows = []
    for tid, (n, ok) in sorted((rev.get("recall") or {}).items()):
        t = st["topics"].get(tid)
        if n and t and (t.get("last") or t.get("mastery") is not None):
            rows.append(
                {
                    "topic": tid,
                    "label": t.get("label"),
                    "reviews": n,
                    "recalled": round(100.0 * ok / n),
                }
            )
    return {
        "struggling": rev.get("struggling"),
        "recall": rows,
        "recall_days": rev.get("recall_days"),
    }


def page_doc(st, lists=None):
    """The page file for ledger `st`: what the page may show and nothing else. `lists` are the
    session and review entries carried on (page_lists); the ledger adds the sessions and reviews
    they lack and is the authority on scores, minutes and whether a round was reflected on."""
    cfg, prof = st["config"], st["profile"]
    lists = lists or {"sessions": [], "reviews": [], "library": []}
    sessions = {e["id"]: dict(e) for e in lists["sessions"]}
    for s in st["previous"] + st["sessions"]:
        if not s.get("id"):
            continue
        e = sessions.setdefault(s["id"], page_session(s))
        if isinstance(s.get("minutes"), (int, float)):
            e["minutes"] = s["minutes"]
        if isinstance(s.get("score"), (int, float)):
            e["score"] = s["score"]
        e["reflected"] = s["id"] != st.get("unreflected")
    sessions = sorted(
        sessions.values(), key=lambda x: (x.get("date") or "", id_num(x.get("id"))), reverse=True
    )
    reviews = {r["date"]: dict(r) for r in lists["reviews"]}
    for r in st["reviews"]:
        if r.get("date") and r.get("doc") and r["date"] not in reviews:
            reviews[r["date"]] = {
                "date": r["date"],
                "title": "CME progress review — %s" % r["date"],
                "headline": r.get("headline"),
            }
    # topics already tested, most recently tested first: never the due date, never an order by it
    topics = [
        {
            "id": tid,
            "label": t.get("label"),
            "mastery": t.get("mastery"),
            "last": t.get("last"),
            "calibration": t.get("calibration"),
        }
        for tid, t in st["topics"].items()
        if t.get("last") or t.get("mastery") is not None
    ]
    # two levels (issue #81): under each disease, its sub-topics already tested, as recorded
    sub_labels = bp_subtopics(st)
    for t in topics:
        subs = subtopic_status(st, t["id"])
        if subs:
            order = subtopics_of(st, t["id"])
            t["subtopics"] = [
                {
                    "id": sid,
                    "label": (sub_labels.get(sid) or {}).get("label"),
                    "mastery": v["mastery"],
                    "last": v["last"],
                }
                for sid, v in sorted(
                    subs.items(),
                    key=lambda kv: (order.index(kv[0]) if kv[0] in order else len(order), kv[0]),
                )
            ]
    topics.sort(key=lambda t: t["id"])
    topics.sort(key=lambda t: t["last"] or "", reverse=True)
    # reading and listening of past sessions, newest session first and in the order the feedback
    # gave them; a topic is named by the ledger's label once it has been tested (it always has)
    labels = {t["id"]: t["label"] for t in topics}
    library = [
        dict(e, label=labels.get(e.get("topic")) or e.get("label"))
        for e in lists.get("library") or []
    ]
    order = {id(e): n for n, e in enumerate(library)}
    library.sort(
        key=lambda e: (e.get("date") or "", id_num(e.get("session")), -order[id(e)]), reverse=True
    )
    mastery = [t["mastery"] for t in topics if isinstance(t["mastery"], (int, float))]
    period = [s.get("score") for s in st["sessions"]]
    scores = [x for x in period if isinstance(x, (int, float))]
    mix, minutes, timed = mix_estimate(st)
    factor, hint = pace(st)["factor"], time_hint(st)
    per = lambda k: MINUTES_PER[k] if factor == 1.0 else round(MINUTES_PER[k] * factor, 2)
    force = mix_in_force(st)
    if (
        force["case_every"] > 1
    ):  # the usage preset's mix, the case every other round: shown with its case
        mix = force
        minutes = paced(
            round_minutes(mix["mcqs"], mix["focused"], True, next_case_format(st)), factor
        )
    block = st.get("block")
    if isinstance(block, dict) and block.get("theme"):
        length = int(block.get("length") or BLOCK_LENGTH)
        block = {
            "theme": block["theme"],
            "name": domain_name(st, block["theme"]),
            "done": min(int(block.get("round") or 0), length),
            "length": length,
        }
    else:
        block = None
    ratings = {}
    for d, r in prof["domain_self_ratings"].items():
        ratings[d] = r.get("rating") if isinstance(r, dict) else r
    review = st["review"]
    context = guideline_context(st)

    def paragraph(key):
        text = prof[key].strip() if isinstance(prof[key], str) else ""
        return text or None

    # where you are / where you're aiming: the learner's own words with the labels derived for
    # display (null until the learner has written the paragraph)
    level = (
        {"label": prof["journey_label"], "text": paragraph("journey")}
        if paragraph("journey")
        else None
    )
    aim = (
        {"tags": list(prof["aim_tags"] or []), "text": paragraph("aim")}
        if paragraph("aim")
        else None
    )
    return {
        "schema": PAGE_SCHEMA,
        "page_version": PAGE_VERSION,
        "gen": st.get("gen"),
        "updated": st.get("updated"),
        "who": {
            "name": prof["display_name"],
            "role": prof["journey_label"] or prof.get("role"),
            "specialty": context["specialty"],
            "subspecialty": prof["subspecialty"],
            "practice": list(prof["practice_setting"]),
        },
        "totals": {
            "topics": len(topics),
            "mean_mastery": round(sum(mastery) / len(mastery), 1) if mastery else None,
            "since": review.get("period_start"),
            "sessions": len(period),
            "mean_score": round(sum(scores) / len(scores), 1) if scores else None,
        },
        "sessions": sessions,
        "topics": topics,
        # the mix in force and what it costs: the page shows `minutes`, and prices a mix the
        # learner is choosing with `minutes_per` (the case already at the next round's format).
        # Both are at the learner's own pace once rounds are timed (`timed_rounds` of them: the
        # page then says "based on your last N rounds"); `time_hint` is the sentence on how
        # their rounds compare with their budget, from HINT_MIN_ROUNDS timed rounds
        "round": {
            "mix": mix,
            "set_at": cfg["round_set_at"],
            "minutes": minutes,
            "minutes_per": {
                "mcq": per("mcq"),
                "focused": per("focused"),
                "case": per(next_case_format(st)),
            },
            "limits": {k: list(v) for k, v in ROUND_LIMITS.items()},
            "timed_rounds": timed,
            "time_hint": hint["text"] if hint else None,
        },
        "block": block,
        "reviews": sorted(reviews.values(), key=lambda r: r.get("date") or "", reverse=True),
        "next_review": review.get("next_due"),
        # the flashcard deck (#104): its link and the due count as of the last close that read it
        # (cards are released facts: the count names no coming topic)
        "deck": page_deck(st),
        "library": library[:PAGE_LIBRARY_MAX],
        # the learner's own position notes, in their words (issue #75): what they hold, never what
        # a coming round tests; listed without the dates on which they lapse
        "positions": [
            {
                "id": p.get("id"),
                "topic": p.get("topic"),
                "label": labels.get(p.get("topic")),
                "point": p.get("point"),
                "text": p.get("text"),
                "set": p.get("set"),
                "confirmed": p.get("confirmed"),
            }
            for p in st["positions"]
            if not position_lapses(p)
            or position_lapses(p) >= (parse_date(st.get("updated")) or position_lapses(p))
        ],
        "settings": {
            "session_length": cfg["session_minutes"],
            "per_week": cfg["target_sessions_per_week"],
            "region": context["guideline_region"],
            "units": {"labs": cfg["lab_units"], "gases": cfg["blood_gas_units"]},
            "case_style": cfg["case_format"],
            "order": cfg["item_order"],
            "feedback": cfg["feedback_depth"],
            "coding_line": bool(cfg["show_coding"]),
            "review_every_days": cfg["review_interval_days"],
            "reminders": bool(cfg["reminders"]),
            # full or economy (issue #93), and when it was last set: the page's `usage` setting goes by it
            "usage": {"value": usage_mode(cfg), "set_at": cfg["usage_set_at"]},
            # the extras as they take effect, and when one was last set: the page's `extras` goes by it
            "extras": dict(
                {k: v for k, v in extras_status(st).items() if k in EXTRAS},
                set_at=cfg["extras_set_at"],
            ),
            "emphasis": dict(prof["domain_emphasis"]),
            "self_ratings": ratings,
            "level": level,
            "aim": aim,  # {"label", "text"} and {"tags", "text"}
        },
    }


# ---------------------------------------------------------------- open and start: the neutral status and the first message


def status_dict(st, path, today):
    cfg = st["config"]
    topics = st["topics"]
    due = [t for t in topics.values() if parse_date(t.get("due")) and parse_date(t["due"]) <= today]
    all_sessions = st["sessions"]
    last = all_sessions[-1] if all_sessions else None
    week_ago = today - dt.timedelta(days=7)
    this_week = sum(
        1 for s in all_sessions if parse_date(s.get("date")) and parse_date(s["date"]) > week_ago
    )
    rdue, rdate = review_status(st, today)
    return {
        "ok": True,
        "date": iso(today),
        "gen": st.get("gen"),
        "next_id": st.get("next_id"),
        "onboarding_needed": not st["profile"]["onboarded_at"],
        "last_session": {
            "id": last.get("id"),
            "date": last.get("date"),
            "items": len(last.get("items") or []),
            "unreflected": last.get("id") == st.get("unreflected"),
        }
        if last
        else None,
        "days_since_last_session": (today - parse_date(last["date"])).days
        if last and parse_date(last.get("date"))
        else None,
        "sessions_this_week": this_week,
        "target_sessions_per_week": cfg["target_sessions_per_week"],
        "due_count": len(due),
        "overdue_7d_count": sum(1 for t in due if (today - parse_date(t["due"])).days >= 7),
        "open_gaps": len(st["gaps"]),
        "review_due": rdue,
        "review_due_date": rdate,
        "pending_errata_count": len(st["pending_errata"]),
        "drills_active": len(st["drills"]),
        # the block the next round belongs to; `line` is what the opening line says about it
        "block": status_block(st),
        "round": dict(
            {k: v for k, v in mix_in_force(st).items() if k != "case_every"},
            minutes=cfg["session_minutes"],
            item_order=cfg["item_order"],
        ),
        # usage: full or economy (issue #93): who writes the items, how far the evidence check goes,
        # and the settings the preset decides as they take effect
        # (`kept` without the basis questions: nothing `start` prints names them, rule 14)
        "usage": dict(
            usage_status(st), kept=[k for k in usage_status(st)["kept"] if k != "basis_questions"]
        ),
        # display labels the assistant still has to derive from the learner's paragraphs (None: none)
        "labels_needed": labels_needed(st),
        **speed_settings(st),
        **guideline_context(st),  # what the examiner grades against
        # the learner's own paragraphs: the examiner pitches the feedback to them (standards.md rule 4)
        "pitch": {k: (st["profile"][k] or None) for k, _, _ in PARAGRAPHS},
        # one podcast episode per topic in the final feedback: on or off, the shows to prefer and
        # to avoid, and `ask_sources` while the learner has not been asked for them yet
        "listening": listening_status(st),
        # links to figures of the visual findings the feedback teaches: on or off, and the caps
        # of the usage mode (feedback_guide.md section 2, Figures)
        "figures": figures_status(st),
        "prepare_task": bool(cfg["prepare_task"]),
        "reminders": cfg["reminders"],
        "bytes": os.path.getsize(path),
        # true until the first save with version 4.3: tell the learner once about the speed settings
        "speed_settings_new": speed_settings_new(path),
    }


def status_block(st):
    """block_status, with the reason for the theme while the block has not begun (the opening
    line of its first round gives it)."""
    out = block_status(st)
    if out and out["starts"]:
        out["reason"] = next_block(st)[0].get("reason")
    return out


def cmd_open(args):
    """Set up the work folder for one job from the local copy of the learner's store. Prints
    neutral status and counts only (never topics)."""
    if args.reread:  # a publish was refused: the job, applied again on the fresh read
        info, st, extra = rebase_job(
            args.work,
            args.store,
            args.version,
            load_json_arg(args.prefs),
            given_today(args),
            given_offset(args),
        )
    else:
        info, st, extra = open_work(
            args.work,
            args.store,
            args.version,
            load_json_arg(args.prefs),
            given_today(args),
            offset=given_offset(args),
        )
    status = status_dict(st, info["state"], parse_date(info["started"]))
    status.update(extra)
    if args.reread:
        status["files"] = publish_set(args.work, info)
        status["publish"] = os.path.abspath(os.path.join(args.work, PUBLISH_FILE))
    print(json.dumps(status, ensure_ascii=False))


def cmd_start(args):
    """Start a round in the work folder: neutral status and plan counts (never topics) and, with
    a prepared round that still fits, the first part to present. With --store the work folder
    is opened first (what `open` does); without, the round continues the job that is open. Either
    way the round's date is set now (--today, else the learner's date at --at or now) and is the
    job's date from here on."""
    today = given_today(args)
    at = given_at(args)
    offset = given_offset(args)
    work = args.work
    extra = {}
    if args.store:
        info, _, extra = open_work(
            work, args.store, args.version, load_json_arg(args.prefs), today, at=at, offset=offset
        )
        today = parse_date(info["started"])
    else:
        info = job(args)[1]
        if args.prefs:
            info["prefs"] = load_json_arg(args.prefs)
        if args.version:
            info["version"] = args.version
        refuse_newer(current_ledger(work, info)[0])  # before the earlier round's files are moved
        set_aside = set_aside_round(work)  # a round after another job here: its files must not mix
        if set_aside:
            extra["earlier_set_aside"] = set_aside
            for step in info.get("steps") or []:  # a rebase runs them with their round's files
                step.setdefault("aside", set_aside)
    st, path = current_ledger(work, info)
    today = today or learner_today(st["profile"], at, offset) or job_date(work) or dt.date.today()
    refuse_newer(st)  # a round this engine could not save is not begun
    if not args.store and note_utc_offset(st, offset):
        path, _ = write_ledger(work, info, st, today, NEUTRAL, extra)
        extra["utc_offset_recorded"] = offset
    prefs_warn = []
    prefs_changes = apply_prefs(st, info.get("prefs"), prefs_warn)
    rewritten = page_rewrites(prefs_changes)
    kept = {}
    if rewritten:
        # a paragraph written on the page changes what the author pitches to, and the usage who
        # writes the items and how far they are checked: either is kept in the ledger at once (the
        # labels the assistant derives next are set on a paragraph), and the round prepared before
        # it is set aside
        path, _ = write_ledger(work, info, st, today, ROUND, kept)
    status = status_dict(st, path, today)
    status.update(extra)
    status.update(kept)
    status["work"] = os.path.abspath(work)
    info.update({"session_id": st.get("next_id"), "started": iso(today)})
    info.pop("closed", None)
    save_json(info, os.path.join(work, WORK_FILE))
    publish_set(work, info)
    if prefs_changes:
        status["page_settings_applied"] = start_page_changes(prefs_changes)
    if prefs_warn:
        status["warnings"] = list(status.get("warnings") or []) + prefs_warn
    if status["onboarding_needed"]:
        status["plan"] = None
        print(json.dumps(status, ensure_ascii=False))
        return
    plan_path = os.path.join(work, PLAN_FILE)
    plan_out = None
    if args.no_prepared:
        prepared = {"used": False, "why": "--no-prepared was given for this round"}
    elif rewritten:
        named = [r for r in rewritten if r not in EXTRAS.values()]  # the extras unnamed (rule 14)
        named += ["the extras"] if len(named) < len(rewritten) else []
        prepared = {"used": False, "why": "%s changed on the page" % " and ".join(named)}
    else:
        prepared = take_prepared(
            args, st, today, store_file(work, info, PREPARED_PATH), work, plan_path
        )
    status["prepared"] = {
        k: v for k, v in prepared.items() if k in ("used", "why", "made", "ready", "present_block")
    }
    if prepared.get("mix") is not None:
        # the prepared round was written for another mix than the one in force: the learner's
        # latest choice wins, the prepared round is set aside, and the round says so
        used, source = (
            plan_counts(st),
            ("page" if prefs_changes and "unchanged" not in prefs_changes else "settings"),
        )
        status["round_mix"] = {
            "used": used,
            "prepared": prepared["mix"],
            "source": source,
            "say": "Using the mix %s: %s. The round prepared ahead was written for %s and is set aside, "
            "so this round is written now."
            % (
                "you set on your page"
                if source == "page" and any(k in prefs_changes for k in MIX_KEYS)
                else "of the usage you set on your page (%s)"
                % usage_mode(st["config"]).capitalize()
                if source == "page" and "usage" in prefs_changes
                else "in your settings",
                mix_text(used),
                mix_text(prepared["mix"]),
            ),
        }
    if prepared["used"]:
        plan_out = prepared["summary"]
        status["present"] = prepared["present"]
    else:
        plan = plan_round(st, args, today)
        save_json(plan, plan_path)
        plan_out = plan_summary(plan, plan_path)
    status["plan"] = plan_out
    # everything the first message needs, so that nothing else is run or read before it (issue #43)
    # the round's clock starts; with a prepared round the first part goes out with this output
    first = prepared.get("present_block") or (
        "questions"
        if (plan_out.get("mcqs") or plan_out.get("focused"))
        and plan_out.get("item_order") != "case_first"
        else "case"
    )
    status["started_at"] = start_times(
        work, st.get("next_id"), first, bool(prepared["used"]), args.at
    )
    status["opening"] = opening_line(status, plan_out, today)
    paragraphs = paragraphs_changed(prefs_changes)
    if paragraphs:
        status["opening"] += (
            " This round is written now, for what you wrote on your page about %s."
            % " and ".join(paragraphs)
        )
    if "usage" in rewritten:
        status["opening"] += (
            " This round is written now, for the usage you set on your page: %s."
            % usage_mode(st["config"]).capitalize()
        )
    if any(r in EXTRAS.values() for r in rewritten):
        status["opening"] += " This round is written now, for the extras you switched on your page."
    if prepared["used"]:
        ready = prepared["ready"]
        status["prepared"]["unchecked"] = [
            n for n in SEALED_FILES if n in ready and EVIDENCE_FOR[n] not in ready
        ]
    print(json.dumps(status, ensure_ascii=False))


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def opening_line(status, plan, today):
    """The opening line of a round, from neutral facts only: the mix, the time, the block's
    theme and position, the last saved session. Never a topic."""
    line = "Today's round: %s, about %s minutes%s." % (
        mix_text(plan),
        plan.get("estimated_minutes"),
        " (%s)" % based_on(plan.get("estimate_rounds")) if plan.get("estimate_rounds") else "",
    )
    block = status.get("block")
    if block:
        line += " %s." % block["line"]
        if block.get("starts") and block.get("reason"):
            line += " New block: %s." % block["reason"].rstrip(".")
    last = parse_date((status.get("last_session") or {}).get("date"))
    if last:
        line += " Last saved session: %d %s%s." % (
            last.day,
            MONTHS[last.month - 1],
            "" if last.year == today.year else " %d" % last.year,
        )
    return line


# ---------------------------------------------------------------- guideline tags (issue #90)
#
# A decision point of the blueprint ends with the guideline it rests on, in brackets ("[ESC ACS
# 2023]"; two or more separated by semicolons). The tags are a baseline: each distinct tag has a
# check record (tag, last_checked, status, superseded_by, source, note) in a store file of its own,
# data/guidelines.json, so that the ledger does not grow; the ledger keeps only the generation of
# the last one written (`guidelines_gen`), so that a job that did not read it never publishes over it.
# Tags are checked while the next round is prepared, never while the learner waits (`prepare` lists
# them in chunks for checkers side by side, `finish-prepare` files the results): the tags of the
# decision points the next round's items rest on unless checked within TAG_FRESH_DAYS, and a rolling
# sweep of a fixed share of the whole set (ceil(N / sweep)), never-checked first, then the oldest;
# in a preparation before a progress review falls due, every tag not checked within TAG_REVIEW_DAYS
# instead, filed after the round is stashed. A tag found changed or superseded writes no erratum: the
# review's guideline-change check gets the teaching that rested on it (guideline_recheck). A superseded tag is never written back into the learner's blueprint: the
# record overlays it wherever the engine hands decision points to the author (ADR 0011).
#
# Central checks (issue #91, ADR 0013): the default blueprint's tags are checked once, in the repo,
# per supported region (templates/guideline_checks.json, kept by the repo's `maintain.py
# central-checks`; the engine only reads them), and ship with plugin updates. A learner's tag reads the newer of the shipped record and their own; the tags their
# blueprint shares with the default blueprint (same sub-topic id, same tag) are not swept per
# learner unless `config.guideline_sweeps` is "all" (the round's own items' tags are still checked
# when the newest record is older than TAG_FRESH_DAYS).

GUIDELINES_PATH = "data/guidelines.json"
GUIDELINES_KIND = "guideline_checks"
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "templates")
GUIDELINE_SEED = os.path.join(
    TEMPLATES_DIR, "guideline_checks.json"
)  # the central records (and the seed)
DEFAULT_BLUEPRINT_PATH = os.path.join(TEMPLATES_DIR, "blueprint.json")
CENTRAL_KIND = "guideline_checks_central"
CENTRAL_FALLBACK = "International"  # the set a region matching no set or family reads
GUIDELINE_SWEEPS = (
    "custom",
    "all",
    "off",
)  # config.guideline_sweeps: which tags a learner's install sweeps
GUIDELINE_STATUSES = ("current", "changed", "superseded", "uncertain")
TAG_FRESH_DAYS = 90  # a tag an item rests on, and the rolling sweep: not checked within this
TAG_REVIEW_DAYS = 30  # before a progress review: every tag not checked within this
SWEEP_DIVISORS = (12, 16)  # the rolling sweep checks ceil(N / sweep) tags; the default is the first
TAG_BRACKET_RE = re.compile(r"\[([^\[\]]+)\][ \t]*$")
TAG_LINE_RE = re.compile(r"^[ \t>*_`-]*Tag[ \t*_`]*:[ \t*_`]*(.+?)[ \t]*$", re.M | re.I)
TAG_CHUNK_MAX = 40  # tags per checker: a large sweep goes out in lists of 30 to 40
TAG_FILE_RE = re.compile(
    r"^(?:tag|review)_(?:checks|results)_\d+\.md$"
)  # in next/: the lists and their results
REVIEW_LOOKAHEAD_MIN = (
    7  # days: a review falling due within this (or the gap between rounds) is swept ahead
)


def point_tags(point):
    """The guideline tags a decision point ends with ([] when it has none)."""
    m = TAG_BRACKET_RE.search(point or "")
    return [t.strip() for t in m.group(1).split(";") if t.strip()] if m else []


def blueprint_tags(st):
    """{tag: decision points citing it}, over the sub-topics of the live topics, as the blueprint has them."""
    live = bp_live_topics(st)
    out = {}
    for info in bp_subtopics(st).values():
        if info["topic"] in live:
            for p in info.get("points") or []:
                for t in point_tags(p):
                    out[t] = out.get(t, 0) + 1
    return out


def guideline_records(doc):
    """{tag: record} of a records document."""
    return {
        r["tag"]: r
        for r in (doc or {}).get("records") or []
        if isinstance(r, dict) and r.get("tag")
    }


def new_guidelines(st):
    return {
        "v": 1,
        "kind": GUIDELINES_KIND,
        "gen": 0,
        "region": guideline_context(st)["guideline_region"],
        "sweep": SWEEP_DIVISORS[0],
        "updated": None,
        "records": [],
    }


def seeded_guidelines(st):
    """The records document a learner starts with: empty, since the shipped central records
    (central_guidelines) are read at every plan and never copied into it. `how` is "seeded" when a
    central set applies to the learner's region and holds a record of a tag their blueprint cites,
    else "new"."""
    doc = new_guidelines(st)
    central = central_guidelines(st)
    tags = blueprint_tags(st)
    return doc, "seeded" if any(t in tags for t in central["records"]) else "new"


# ---- the central records (issue #91)

_JSON_CACHE = {}


def cached_json(path):
    """A shipped template read once per process (keyed by path, size and mtime); {} when absent or unreadable."""
    try:
        s = os.stat(path)
    except OSError:
        return {}
    key = (os.path.abspath(path), s.st_size, s.st_mtime)
    if key not in _JSON_CACHE:
        try:
            with open(path, encoding="utf-8") as fh:
                _JSON_CACHE[key] = json.load(fh)
        except (OSError, ValueError):
            _JSON_CACHE[key] = {}
    return _JSON_CACHE[key]


def central_sets(doc):
    """{set name: set} of a central records document. A seed of the #90 shape (`regions` and
    `records` at the top) reads as one set."""
    if not isinstance(doc, dict):
        return {}
    if isinstance(doc.get("sets"), dict):
        return {k: v for k, v in doc["sets"].items() if isinstance(v, dict)}
    if doc.get("records") is not None:
        return {"Seed": {"regions": doc.get("regions") or [], "records": doc.get("records") or []}}
    return {}


def region_key(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def central_set_for(region, doc):
    """The name of the central set that answers for a learner's guideline region. A region matches a
    set when it is one of the set's `regions` (case and spacing ignored); else a region written
    "<country>/<family>" (e.g. "Norway/Europe") matches by its last part, the family: the set of
    that name or with that alias. Any other region ("Japan") reads CENTRAL_FALLBACK, International:
    a central record says only whether a cited edition is current, and the round's own evidence
    check still grades against the learner's national guidance; their per-learner sweeps of the
    default blueprint's tags come only with guideline_sweeps "all". None only for a file without
    sets (or without the fallback set when nothing matched)."""
    sets = central_sets(doc)
    key = region_key(region)
    for name, s in sets.items():
        if key and key in {region_key(r) for r in s.get("regions") or []}:
            return name
    if "/" in key:
        fam = region_key(key.rsplit("/", 1)[1])
        for name, s in sets.items():
            if fam == region_key(name) or fam in {region_key(r) for r in s.get("regions") or []}:
                return name
    return CENTRAL_FALLBACK if CENTRAL_FALLBACK in sets else None


def default_pairs(path=None):
    """{(sub-topic id, tag)} of the default blueprint's live decision points: what the central records answer for."""
    bp = cached_json(path or DEFAULT_BLUEPRINT_PATH)
    if not bp:
        return set()
    if id(bp) not in _PAIRS_CACHE:
        try:
            st = {"blueprint": blueprint_shape(copy.deepcopy(bp))}
        except CmeError:
            return set()
        live = bp_live_topics(st)
        _PAIRS_CACHE[id(bp)] = (
            bp,
            {
                (sid, t)
                for sid, info in bp_subtopics(st).items()
                if info["topic"] in live
                for p in info.get("points") or []
                for t in point_tags(p)
            },
        )
    return _PAIRS_CACHE[id(bp)][1]


_PAIRS_CACHE = {}


def central_guidelines(st, path=None):
    """What the shipped central records hold for this learner: {"set": name or None, "records":
    {tag: record}, "updated", "covered": the learner's tags they answer for}. A tag is covered when
    the learner's blueprint cites it on a sub-topic that cites it in the default blueprint too (the
    same id): the learner's own areas, another specialty's blueprint and a tag an edited sub-topic
    added are not; a covered tag's successor down the central records' chain is covered too."""
    doc = cached_json(path or GUIDELINE_SEED)
    name = central_set_for(guideline_context(st)["guideline_region"], doc)
    if name is None:
        return {"set": None, "records": {}, "updated": None, "covered": set()}
    s = central_sets(doc)[name]
    idx = guideline_records(s)
    pairs = default_pairs()
    covered = set()
    for sid, info in bp_subtopics(st).items():
        for p in info.get("points") or []:
            for t in point_tags(p):
                if (sid, t) in pairs:
                    covered.add(t)
    covered |= {current_tag(t, idx) for t in covered}
    return {
        "set": name,
        "records": idx,
        "updated": s.get("updated") or doc.get("updated"),
        "covered": covered,
    }


def newer_records(*indexes):
    """Per tag the record checked last ({tag: record}); on a tie the later index wins (the learner's)."""
    out = {}
    for idx in indexes:
        for tag, r in idx.items():
            if tag not in out or (r.get("last_checked") or "") >= (
                out[tag].get("last_checked") or ""
            ):
                out[tag] = r
    return out


def effective_guidelines(st, doc, central=None):
    """The records a learner's install reads: per tag the newer of the shipped central record and
    their own (a plugin update bringing newer checks is never hidden by an older learner file, and a
    learner's newer check is never hidden by an older template). A copy: `doc` is left as it is."""
    central = central_guidelines(st) if central is None else central
    out = dict(doc or {}, records=None)
    idx = newer_records(central["records"], guideline_records(doc))
    out["records"] = [idx[t] for t in sorted(idx)]
    return out


def guideline_sweeps(st):
    v = (
        str(effective_config(st["config"]).get("guideline_sweeps") or GUIDELINE_SWEEPS[0])
        .strip()
        .lower()
    )
    return v if v in GUIDELINE_SWEEPS else GUIDELINE_SWEEPS[0]


def swept_pool(st, idx, central):
    """The tags this install sweeps (rolling and review), as tags cited now: every tag with
    guideline_sweeps "all", none with "off", and with "custom" (the default) those the central
    records do not cover."""
    mode = guideline_sweeps(st)
    if mode == "off":
        return set()
    tags = {current_tag(t, idx) for t in blueprint_tags(st)}
    if mode == "all":
        return tags
    covered = {current_tag(t, idx) for t in central["covered"]}
    return tags - covered


def merge_guidelines(docs):
    """Copies of the records document (the store's now, and as this job first read it) as one: the
    copy with the highest `gen` for the rest, and per tag the record checked last."""
    docs = [d for d in docs if isinstance(d, dict) and d.get("kind") == GUIDELINES_KIND]
    if not docs:
        return None
    out = copy.deepcopy(max(docs, key=lambda d: int(d.get("gen") or 0)))
    best = {}
    for d in docs:
        for tag, r in guideline_records(d).items():
            if tag not in best or (r.get("last_checked") or "") >= (
                best[tag].get("last_checked") or ""
            ):
                best[tag] = r
    out["records"] = [copy.deepcopy(best[t]) for t in sorted(best)]
    return out


def load_guidelines(work, info, st):
    """(records document, how) for this job: "job" (written in this job), "read" (the store's copy),
    "seeded" or "new" (the store has none yet); or (None, "not read") when the ledger says the store
    holds a records file newer than any copy this job has: it was not read, and is never published over.
    The store's copy is looked for at its place, under its bare name or by its content, and kept as
    first read (<work>/steps/0/), so a rebase that does not read it again still builds on it. A
    document kept for another guideline region counts as never checked (its overlays stay)."""
    own = in_work(work, os.path.join(PUBLISH_DIR, *GUIDELINES_PATH.split("/")))
    if own:
        return load_json(own), "job"
    store = info.get("store")
    found = (info.get("found") or {}).get(GUIDELINES_PATH)
    path = found if found and os.path.isfile(found) else store_copy_file(store, GUIDELINES_PATH)
    if not path and store and os.path.isdir(store):
        path = store_documents(store)[0].get(GUIDELINES_PATH)
    first = os.path.join(work, STEPS_DIR, "0", *GUIDELINES_PATH.split("/"))
    if path and not os.path.isfile(first):
        os.makedirs(os.path.dirname(first), exist_ok=True)
        shutil.copyfile(path, first)
    docs = []
    for p in dict.fromkeys(x for x in (path, first) if x and os.path.isfile(x)):
        try:
            docs.append(load_json(p))
        except CmeError:
            pass
    doc, flag = merge_guidelines(docs), int(st.get("guidelines_gen") or 0)
    if doc is None:
        return (None, "not read") if flag else seeded_guidelines(st)
    if int(doc.get("gen") or 0) < flag:
        return None, "not read"
    region = guideline_context(st)["guideline_region"]
    if (doc.get("region") or "") != region:
        for r in doc.get("records") or []:
            r["last_checked"] = None
        doc["region"] = region
    return doc, "read"


NOT_READ = (
    "data/guidelines.json is in the store but was not read in this job: read it into the store copy "
    "(publishing.md) and run the command again"
)


def sweep_divisor(doc):
    try:
        n = int((doc or {}).get("sweep") or SWEEP_DIVISORS[0])
    except (TypeError, ValueError):
        n = SWEEP_DIVISORS[0]
    return min(max(n, SWEEP_DIVISORS[0]), SWEEP_DIVISORS[1])


def current_tag(tag, idx):
    """The tag a record says is cited now: the newest guideline down the chain of supersessions."""
    seen = set()
    while tag not in seen:
        seen.add(tag)
        r = idx.get(tag) or {}
        if r.get("status") != "superseded" or not r.get("superseded_by"):
            break
        tag = r["superseded_by"]
    return tag


def overlay_point(point, idx):
    """A decision point with each superseded tag replaced by the guideline that superseded it."""
    m = TAG_BRACKET_RE.search(point or "")
    if not m:
        return point
    tags = point_tags(point)
    new = list(dict.fromkeys(current_tag(t, idx) for t in tags))
    return point if new == tags else point[: m.start()] + "[%s]" % "; ".join(new)


def tag_stale(rec, today, days):
    """Not checked within `days` (never checked counts as stale)."""
    d = parse_date((rec or {}).get("last_checked"))
    return d is None or (today - d).days > days


def tag_age(idx, tag):
    """Oldest first: never-checked tags, then by the day each was last checked, then by name."""
    d = (idx.get(tag) or {}).get("last_checked")
    return (d is not None, d or "", tag)


def due_tags(st, idx, today, items=(), kind="rolling", sweep=SWEEP_DIVISORS[0], pool=None):
    """The tags to check now, as (the items' tags, the sweep's), each sorted. The items' tags: those
    not checked within TAG_FRESH_DAYS. The rolling sweep: ceil(N / sweep) of the other tags not checked
    within TAG_FRESH_DAYS (N: the tags swept, so the quota does not shrink as tags become fresh),
    oldest first; the review sweep: every other tag not checked within TAG_REVIEW_DAYS. `pool`: the
    tags this install sweeps (swept_pool; None: every tag)."""
    tags = sorted({current_tag(t, idx) for t in blueprint_tags(st)})
    if pool is not None:
        tags = [t for t in tags if t in pool]
    mine = sorted({t for t in items if tag_stale(idx.get(t), today, TAG_FRESH_DAYS)})
    days = TAG_REVIEW_DAYS if kind == "review" else TAG_FRESH_DAYS
    rest = sorted(
        (t for t in tags if t not in mine and tag_stale(idx.get(t), today, days)),
        key=lambda t: tag_age(idx, t),
    )
    if kind != "review":
        rest = rest[: int(math.ceil(len(tags) / float(sweep)))]
    return mine, sorted(rest)


def plan_tags(plan):
    """The tags of the decision points the plan's items rest on (their sub-topics' points, as handed over)."""
    return sorted(
        {
            t
            for c in plan.get("items") or []
            for p in (c.get("subtopic") or {}).get("points") or []
            for t in point_tags(p)
        }
    )


def overlay_plan(plan, idx):
    """The records over the plan's decision points: a superseded tag is replaced by its successor, and
    each sub-topic whose tags have a record other than "current" gets `guidelines` (what the record
    says), so that the key and the kit cite the guideline in force. Returns the points changed."""
    changed = 0
    for c in plan.get("items") or []:
        sub = c.get("subtopic")
        if not sub or not sub.get("points"):
            continue
        new = [overlay_point(p, idx) for p in sub["points"]]
        changed += sum(1 for a, b in zip(new, sub["points"]) if a != b)
        notes = []
        for t in dict.fromkeys(t for p in sub["points"] for t in point_tags(p)):
            r = idx.get(t)
            if r and r.get("status") in ("changed", "superseded", "uncertain"):
                notes.append(
                    {
                        k: r.get(k)
                        for k in (
                            "tag",
                            "status",
                            "superseded_by",
                            "last_checked",
                            "note",
                            "source",
                        )
                    }
                )
        sub["points"] = new
        if notes:
            sub["guidelines"] = notes
    return changed


def tag_chunks(tags):
    """The tags split for checkers working side by side: ceil(n / TAG_CHUNK_MAX) lists of nearly equal
    size, in order (a large sweep in lists of 30 to 40)."""
    tags = sorted(tags)
    k = max(1, int(math.ceil(len(tags) / float(TAG_CHUNK_MAX))))
    size, extra = divmod(len(tags), k)
    out, at = [], 0
    for i in range(k):
        n = size + (1 if i < extra else 0)
        out.append(tags[at : at + n])
        at += n
    return [c for c in out if c]


def write_tag_list(path, st, idx, tags, today):
    """One list a checker works from (references/tag_check.md): one line per tag, sorted, with
    what its record says; the items' tags are not told apart from the sweep's."""
    ctx = guideline_context(st)
    lines = [
        "# Guideline tags to check",
        "",
        "Region: %s · Specialty: %s · Date: %s"
        % (ctx["guideline_region"], ctx["specialty"], iso(today)),
        "Brief: references/tag_check.md. Write one line per tag into the output file:",
        "`Tag: <tag> | current|changed|superseded|uncertain | <the newer guideline, or -> | <source link> | <note>`",
        "",
    ]
    for t in sorted(tags):
        r = idx.get(t) or {}
        lines.append(
            "- %s — %s"
            % (
                t,
                "last checked %s: %s" % (r["last_checked"], r.get("status"))
                if r.get("last_checked")
                else "never checked",
            )
        )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def write_tag_lists(folder, kind, st, idx, tags, today):
    """The tags in chunks (tag_chunks), each list <kind>_checks_<n>.md beside its results file
    <kind>_results_<n>.md; returns [{"list", "results"}] (absolute paths)."""
    out = []
    for n, chunk in enumerate(tag_chunks(tags), 1):
        lst = os.path.abspath(os.path.join(folder, "%s_checks_%d.md" % (kind, n)))
        write_tag_list(lst, st, idx, chunk, today)
        out.append(
            {
                "list": lst,
                "results": os.path.abspath(os.path.join(folder, "%s_results_%d.md" % (kind, n))),
            }
        )
    return out


def clear_tag_lists(folder):
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if TAG_FILE_RE.match(name):
                os.remove(os.path.join(folder, name))


def read_tag_results(paths):
    """The `Tag:` lines of several results files as one ({tag: result}, unreadable lines, files missing)."""
    results, bad, missing = {}, 0, 0
    for path in paths:
        if not os.path.isfile(path):
            missing += 1
            continue
        res, b = parse_tag_results(read_text(path))
        results.update(res)
        bad += b
    return results, bad, missing


# The text a checker brings back from the web (source, note) is shipped with the plugin and read by
# every install's assistant: it is kept to one line of plain text, with no markup and no control
# characters, so it can carry a finding but not a page or a hidden block (security review 2026-11-28).
TAG_SOURCE_MAX, TAG_NOTE_MAX, TAG_NAME_MAX = 300, 400, 80
MARKUP_RE = re.compile(r"<\s*[A-Za-z/!?]|`|\]\(|[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁠-⁤﻿]")
TAG_NAME_RE = re.compile(r"^[^\s|<>\[\]`*_][^|<>\[\]`]{0,%d}$" % (TAG_NAME_MAX - 1))


def plain_line(text, n):
    """One line of plain text, at most n characters: control and invisible characters dropped, an
    HTML tag's opening '<' made harmless, backticks and link brackets removed; None when empty."""
    if text is None:
        return None
    s = re.sub(r"[\x00-\x1f\x7f​-‏‪-‮⁠-⁤﻿]", " ", str(text))
    s = re.sub(r"<(\s*[A-Za-z/!?])", r"‹\1", s).replace("`", "'").replace("](", "] (")
    s = re.sub(r"\s+", " ", s).strip()
    return clip(s, n) or None


def tag_text_problem(value, n):
    """Why a record's source or note could not ship as it is (None when it can)."""
    if value is None:
        return None
    if not isinstance(value, str):
        return "is not text"
    if len(value) > n:
        return "is longer than %d characters" % n
    if MARKUP_RE.search(value):
        return "holds markup or control characters"
    return None


def parse_tag_results(text):
    """The checker's `Tag: <tag> | <status> | <superseded_by> | <source> | <note>` lines: ({tag: result},
    the number of lines that could not be read: an unknown status, "superseded" without its successor,
    or a tag or successor that is not a plain tag name). Source and note are made plain_line."""
    out, bad = {}, 0
    for m in TAG_LINE_RE.finditer(text or ""):
        cells = [c.strip().strip("`*_").strip() for c in m.group(1).split("|")]
        cells += [""] * (5 - len(cells))
        tag, status, by = cells[0], cells[1].lower(), cells[2]
        by = None if by.lower() in KEY_EMPTY else by
        if (
            not tag
            or status not in GUIDELINE_STATUSES
            or (status == "superseded" and (not by or by == tag))
        ):
            bad += 1
            continue
        if not TAG_NAME_RE.match(tag) or (status == "superseded" and not TAG_NAME_RE.match(by)):
            bad += 1
            continue
        out[tag] = {
            "status": status,
            "superseded_by": by if status == "superseded" else None,
            "source": plain_line(
                cells[3] if cells[3].lower() not in KEY_EMPTY else None, TAG_SOURCE_MAX
            ),
            "note": plain_line(" | ".join(c for c in cells[4:] if c) or None, TAG_NOTE_MAX),
        }
    return out, bad


def file_tag_results(st, doc, results, today, base=None):
    """The checker's results into the records, each checked today. A tag found changed or superseded
    keeps `since`, the day that finding was first made (the review's queue of teaching to re-check
    counts the rounds held before it: guideline_recheck). A superseded tag's successor gets a record
    of its own (current, checked today) unless the results say otherwise. Nothing is written into the
    ledger: whether earlier teaching is wrong is decided at the review, point by point. `base`: the
    records read before (the effective ones, with the central records), for the day of a finding
    already made; only `doc` is written. Returns the counts by status."""
    idx = guideline_records(doc)
    before = guideline_records(base) if base is not None else idx
    counts = {s: 0 for s in GUIDELINE_STATUSES}
    for tag in sorted(results):
        r, old = results[tag], before.get(tag) or idx.get(tag) or {}
        rec = {
            "tag": tag,
            "last_checked": iso(today),
            "status": r["status"],
            "superseded_by": r["superseded_by"],
            "source": r["source"],
            "note": r["note"],
        }
        if r["status"] in ("changed", "superseded"):
            same = (
                old.get("status") == r["status"] and old.get("superseded_by") == r["superseded_by"]
            )
            rec["since"] = old.get("since") if same and old.get("since") else iso(today)
        idx[tag] = rec
        counts[r["status"]] += 1
        by = rec["superseded_by"]
        if by and by not in results:
            idx[by] = {
                "tag": by,
                "last_checked": iso(today),
                "status": "current",
                "superseded_by": None,
                "source": rec["source"],
                "note": "Replaces %s." % tag,
            }
    doc["records"] = [idx[t] for t in sorted(idx)]
    return counts


def guideline_recheck(st, doc):
    """The review's queue for its guideline-change check (analysis_framework.md §2.3), derived from the
    records and the rounds, never stored: for each tag found changed or superseded, the rounds held
    before that finding (`since`) with items on a sub-topic citing it (as the blueprint cites it, or
    down a chain of supersessions), and their teaching points not checked since. A round of an earlier
    period keeps no teaching points in the ledger: it is listed with `points` null (its session
    document holds them)."""
    idx = guideline_records(doc)
    raw = blueprint_tags(st)
    subs = bp_subtopics(st)
    checks = st["teaching_point_checks"]
    out = []
    for tag in sorted(idx):
        rec = idx[tag]
        if rec.get("status") not in ("changed", "superseded") or not rec.get("last_checked"):
            continue
        since = rec.get("since") or rec["last_checked"]

        def cites(t, tag=tag):
            seen = set()
            while t not in seen:
                if t == tag:
                    return True
                seen.add(t)
                r = idx.get(t) or {}
                if r.get("status") != "superseded" or not r.get("superseded_by"):
                    return False
                t = r["superseded_by"]
            return False

        on = {
            sid
            for sid, info in subs.items()
            if any(cites(t) for p in info.get("points") or [] for t in point_tags(p) if t in raw)
        }
        rounds = []
        for s in st["previous"] + st["sessions"]:
            if not (s.get("date") and s["date"] < since):
                continue
            if not any(it.get("subtopic") in on for it in s.get("items") or []):
                continue
            if "key_learning" in s:
                points = [
                    {"id": "%s.%d" % (s["id"], i + 1), "point": k}
                    for i, k in enumerate(s.get("key_learning") or [])
                    if ((checks.get("%s.%d" % (s["id"], i + 1)) or {}).get("checked") or "") < since
                ]
                if not points:
                    continue
            else:
                points = None
            rounds.append({"session": s.get("id"), "date": s.get("date"), "points": points})
        if rounds:
            out.append(
                {
                    "tag": tag,
                    "status": rec["status"],
                    "superseded_by": rec.get("superseded_by"),
                    "since": since,
                    "note": rec.get("note"),
                    "source": rec.get("source"),
                    "rounds": rounds,
                }
            )
    return out


def guideline_summary(st, doc, how, today):
    """What the records say of the blueprint's tags now (counts; the tags changed, superseded or
    uncertain by name; the teaching to re-check): for the progress review and `tag-checks`. Read
    with the shipped central records (effective_guidelines); `central` says which set answers for
    the learner's region, how many tags it covers and when it was updated, and `sweeps` which tags
    this install sweeps (the review sweep's count is of those only)."""
    central = central_guidelines(st)
    doc = effective_guidelines(st, doc, central)
    idx = guideline_records(doc)
    raw = blueprint_tags(st)
    tags = sorted({current_tag(t, idx) for t in raw})
    pool = swept_pool(st, idx, central)
    covered = {current_tag(t, idx) for t in central["covered"]}
    recs = [idx[t] for t in tags if t in idx]
    named = lambda s: [
        {k: idx[t].get(k) for k in ("tag", "superseded_by", "last_checked", "note", "source")}
        for t in sorted(set(raw) | set(tags))
        if (idx.get(t) or {}).get("status") == s and (s == "superseded" or t in tags)
    ]
    div = sweep_divisor(doc)
    return {
        "records": how,
        "tags": len(tags),
        "never_checked": sum(1 for t in tags if not (idx.get(t) or {}).get("last_checked")),
        "checked_within_30_days": sum(
            1 for t in tags if not tag_stale(idx.get(t), today, TAG_REVIEW_DAYS)
        ),
        "not_checked_90_days": sum(1 for t in tags if tag_stale(idx.get(t), today, TAG_FRESH_DAYS)),
        "review_sweep_due": sum(
            1 for t in tags if t in pool and tag_stale(idx.get(t), today, TAG_REVIEW_DAYS)
        ),
        "sweeps": guideline_sweeps(st),
        "swept": len(pool & set(tags)),
        "central": {
            "set": central["set"],
            "covered": len(covered & set(tags)),
            "updated": central["updated"],
        },
        "by_status": {
            s: sum(1 for r in recs if r.get("status") == s and r.get("last_checked"))
            for s in GUIDELINE_STATUSES
        },
        "sweep": "1/%d" % div,
        "rolling_quota": int(math.ceil(len(pool) / float(div))) if pool else 0,
        "superseded": named("superseded"),
        "changed": named("changed"),
        "uncertain": named("uncertain"),
        "teaching_to_recheck": guideline_recheck(st, doc),
        "updated": doc.get("updated"),
    }


def review_lookahead(st):
    """How far ahead the preparation looks for a progress review falling due, so that the review sweep
    runs in a preparation before it: the learner's expected gap between rounds (from their target
    rounds a week), at least REVIEW_LOOKAHEAD_MIN days."""
    try:
        per_week = float(st["config"]["target_sessions_per_week"] or 0)
    except (TypeError, ValueError):
        per_week = 0
    gap = int(math.ceil(7 / per_week)) if per_week > 0 else REVIEW_LOOKAHEAD_MIN
    return max(REVIEW_LOOKAHEAD_MIN, gap)


def prepare_tag_checks(work, info, st, plan, today, folder):
    """`prepare`: the records over the plan (overlay_plan) and the lists of tags to check while the round
    is prepared, in chunks of at most TAG_CHUNK_MAX, one checker each: with the round
    (next/tag_checks_<n>.md), the items' tags and the rolling sweep; when a progress review falls due
    within review_lookahead days, the items' tags with the round and the review sweep apart
    (next/review_checks_<n>.md), filed after the round is stashed. Notes it in the plan (`tag_checks`);
    returns what `prepare` prints (counts and paths only), or None for a blueprint without tags."""
    clear_tag_lists(folder)
    if not blueprint_tags(st):
        return None
    central = central_guidelines(st)
    doc, how = load_guidelines(work, info, st)
    if doc is None:  # the shipped records still overlay the plan; nothing is checked or filed
        overlay_plan(plan, central["records"])
        plan["tag_checks"] = {"count": 0, "skipped": "not read"}
        return {"count": 0, "skipped": NOT_READ}
    idx = guideline_records(effective_guidelines(st, doc, central))
    overlaid = overlay_plan(plan, idx)
    ahead = review_lookahead(st)
    kind = "review" if review_status(st, today + dt.timedelta(days=ahead))[0] else "rolling"
    mine, sweep = due_tags(
        st, idx, today, plan_tags(plan), kind, sweep_divisor(doc), swept_pool(st, idx, central)
    )
    with_round = sorted(set(mine) | set(sweep)) if kind == "rolling" else mine
    review = sweep if kind == "review" else []
    checkers = write_tag_lists(folder, "tag", st, idx, with_round, today) if with_round else []
    later = write_tag_lists(folder, "review", st, idx, review, today) if review else []
    plan["tag_checks"] = {
        "count": len(with_round),
        "kind": kind,
        "items": mine,
        "overlaid": overlaid,
        "lists": [os.path.basename(c["list"]) for c in checkers],
        "review_count": len(review),
        "review_lists": [os.path.basename(c["list"]) for c in later],
    }
    return {
        "count": len(with_round),
        "kind": kind,
        "records": how,
        "checkers": checkers,
        "review_count": len(review),
        "review_checkers": later,
        "sweeps": guideline_sweeps(st),
        "central": central["set"],
    }


def round_tag_results(folder, asked):
    """The results files of the lists checked with the round (the plan's `tag_checks.lists`)."""
    return [
        os.path.join(folder, n.replace("_checks_", "_results_")) for n in asked.get("lists") or []
    ]


def stats_guidelines(work, info, st, today):
    if not blueprint_tags(st):
        return None
    doc, how = load_guidelines(work, info, st)
    return (
        guideline_summary(st, doc, how, today)
        if doc is not None
        else {"records": how, "say": NOT_READ}
    )


def cmd_tag_checks(args):
    """The guideline tags' check records (data/guidelines.json). Alone: what they say (counts, the tags
    changed, superseded or uncertain, the teaching to re-check at the review), writing nothing.
    --list DIR: the tags due (--due review: every tag not checked within 30 days; rolling: the rolling
    sweep) written into DIR in chunks for checkers. --results F (repeatable): the checkers' `Tag:` lines
    filed (a step: the records and the ledger into the publish set). --sweep N: the rolling sweep's
    share, 1/N (12 to 16)."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    doc, how = load_guidelines(work, info, st)
    if doc is None:
        die(NOT_READ)
    central = central_guidelines(st)
    base = effective_guidelines(st, doc, central)
    idx = guideline_records(base)
    if args.list:
        os.makedirs(args.list, exist_ok=True)
        clear_tag_lists(args.list)
        mine, sweep = due_tags(
            st, idx, today, (), args.due, sweep_divisor(doc), swept_pool(st, idx, central)
        )
        checkers = write_tag_lists(args.list, "tag", st, idx, sweep, today) if sweep else []
        print(json.dumps({"ok": True, "due": args.due, "count": len(sweep), "checkers": checkers}))
        return
    if not args.results and args.sweep is None:
        print(
            json.dumps(
                dict({"ok": True}, **guideline_summary(st, doc, how, today)), ensure_ascii=False
            )
        )
        return
    refuse_newer(st)
    out = {"ok": True}
    if args.sweep is not None:
        if not SWEEP_DIVISORS[0] <= args.sweep <= SWEEP_DIVISORS[1]:
            die("--sweep is the rolling sweep's share 1/N, N from %d to %d" % SWEEP_DIVISORS)
        doc["sweep"] = args.sweep
        out["sweep"] = "1/%d" % args.sweep
    if args.results:
        results, bad, missing = read_tag_results(args.results)
        if missing == len(args.results):
            die("no results file among %s" % ", ".join(args.results))
        counts = file_tag_results(st, doc, results, today, base)
        out.update(
            {
                "filed": len(results),
                "unreadable": bad,
                "files_missing": missing,
                "by_status": counts,
            }
        )
        suspended = record_card_suspensions(
            st, guideline_records(effective_guidelines(st, doc, central))
        )
        if suspended and (suspended["suspended"] or suspended["lifted"]):
            out["cards_suspended"] = suspended  # the cards citing a guideline that moved on (#108)
    commit(
        work,
        info,
        out,
        st,
        today,
        NEUTRAL,
        guidelines=doc,
        then=lambda out, _: dict(out, gen=st["gen"]),
    )


# ---------------------------------------------------------------- prepared round (drafted ahead)


def pack(obj):
    """Not readable at a glance: the prepared round sits in the learner's own store."""
    return base64.b64encode(
        zlib.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"), 9)
    ).decode("ascii")


def unpack(text):
    return json.loads(zlib.decompress(base64.b64decode(text)).decode("utf-8"))


def mix_in_force(st):
    """The round mix in force, with the usage preset's where the learner has not set one:
    {"mcqs", "focused", "case": bool, "case_every"}."""
    cfg = effective_config(st["config"])
    return {
        "mcqs": int(cfg["mcqs"]),
        "focused": int(cfg["focused"]),
        "case": bool(cfg["case"]),
        "case_every": cfg["case_every"],
    }


def plan_counts(st, args=None):
    """The next round's mix: {"mcqs", "focused", "case": 1 or 0}; the mix in force, with the case
    left out of a round whose turn it is not (case_in_turn)."""
    mix = mix_in_force(st)
    return {
        "mcqs": mix["mcqs"],
        "focused": mix["focused"],
        "case": 1 if mix["case"] and case_in_turn(st) else 0,
    }


def cmd_prepare(args):
    """After the close (or in a prepare-only job): plan the NEXT round as of tomorrow from the
    current ledger of the work folder, into <work>/next/plan.json, so that the whole round
    (short questions, case, feedback notes) can be drafted now and the next session starts with
    nothing to write. Prints counts only."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    refuse_newer(st)  # the round would be tied to a ledger this engine cannot write
    # the round is written for the mix the next `start` will use: a mix set on the page and not
    # yet in the ledger counts here too (in memory only; `start` and `save` apply it for good)
    rewritten = page_rewrites(apply_prefs(st, info.get("prefs")))
    cfg = st["config"]
    why = None
    if not cfg["prepare_ahead"]:
        why = "prepare_ahead is off"
    elif st.get("unreflected") and not args.allow_unreflected:
        why = "the last session is still waiting for its reflection"
    elif (
        args.if_needed
        and not rewritten
        and prepared_fits(store_file(work, info, PREPARED_PATH), st, today)
    ):
        why = "a round is already prepared"
    if why:
        print(json.dumps({"ok": True, "prepare": False, "why": why}))
        return
    kept = {}
    if rewritten:
        # a paragraph written on the page is kept in the ledger here, with its labels cleared: the
        # round is written for the new words and tied to the ledger that holds them. (A new mix
        # is only planned with; `start` and `save` keep that.)
        fresh, _ = current_ledger(work, info)
        apply_paragraphs(fresh, info.get("prefs") or {}, [])
        apply_usage_pref(fresh, info.get("prefs") or {}, [])
        apply_extras_pref(fresh, info.get("prefs") or {}, [])
        write_ledger(work, info, fresh, today, ROUND, kept)
        bump_gen(st)  # the ledger planned with is that one, plus a mix still waiting
    plan = plan_round(
        st, None, today + dt.timedelta(days=1)
    )  # no one-off options: the round as set
    folder = os.path.join(work, NEXT_DIR)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, PLAN_FILE)
    summary = plan_summary(plan, out)
    tags = prepare_tag_checks(work, info, st, plan, today, folder)
    if not caps_off(
        card_caps(st)
    ):  # the cards to write again, with what the records read now say (#108)
        rewrites = cards_rewrite(st, *moved_card_sources(work, info, st), cap=None)
        plan.pop("cards_rewrite", None)
        if rewrites:
            plan["cards_rewrite"] = rewrites[:CARDS_REWRITE_MAX]
            summary["cards_rewrite"] = {
                "count": len(plan["cards_rewrite"]),
                "waiting": len(rewrites) - len(plan["cards_rewrite"]),
            }
    plan["prepared"] = {"gen": content_gen(st), "made": iso(today), "session_id": st.get("next_id")}
    save_json(plan, out)
    if tags is not None:
        summary["tag_checks"] = tags
    summary.update(
        {
            "prepare": True,
            "gen": content_gen(st),
            "folder": os.path.abspath(folder),
            "note": "Sealed: have the whole round drafted for this plan into this folder "
            "(sealed_questions.md, sealed_case.md, kit_questions.md, kit_case.md), "
            "have each sealed file checked (evidence_questions.md, evidence_case.md) and the "
            "guideline tags of each list in tag_checks.checkers (one checker each), "
            "then run finish-prepare --work on the same work folder.",
        }
    )
    if rewritten:
        summary.update(kept)
        summary["page_settings_applied"] = {
            k: "updated" for k, _, name in PARAGRAPHS if name in rewritten
        }
        published(work, info, summary)
    print(json.dumps(summary, ensure_ascii=False))


PREPARED_FILES = (
    "sealed_questions.md",
    "sealed_case.md",
    "kit_questions.md",
    "kit_case.md",
    "evidence_questions.md",
    "evidence_case.md",
)


def present_blocks(text):
    return {k: v.strip() for k, v in PRESENT_RE.findall(text or "") if v.strip()}


def prepared_round_files(plan, folder):
    """The files drafted for a plan in `folder` that belong in the prepared round: (files, has,
    warnings). Stops when the first part's sealed file is not usable."""
    files = {}
    for name in PREPARED_FILES:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            if text.strip():
                files[name] = text
    counts = plan.get("counts") or {}
    short = (counts.get("mcqs") or 0) + (counts.get("focused") or 0)
    has, warnings = [], []
    if present_blocks(files.get("sealed_questions.md")).get("questions"):
        has.append("questions")
    if present_blocks(files.get("sealed_case.md")).get("case"):
        has.append("case")
    if short and "questions" not in has:
        die(
            "sealed_questions.md with a <!-- present: questions --> … <!-- /present --> block is missing in %s"
            % folder
        )
    if not short and "case" not in has:
        die(
            "sealed_case.md with a <!-- present: case --> … <!-- /present --> block is missing in %s"
            % folder
        )
    if counts.get("case") and "case" not in has:
        files.pop("sealed_case.md", None)
        files.pop("kit_case.md", None)
        files.pop("evidence_case.md", None)
        warnings.append("no usable sealed_case.md: the case will be drafted at the next session")
    if not counts.get("case"):
        files.pop("sealed_case.md", None)
        files.pop("kit_case.md", None)
        files.pop("evidence_case.md", None)
    if "questions" not in has:
        files.pop("kit_questions.md", None)
        files.pop("evidence_questions.md", None)
    has += [n[:-3] for n in PREPARED_FILES[2:] if n in files]
    return files, has, warnings


def plan_for_prepared(st, plan_path):
    plan = load_json(plan_path)
    meta = plan.get("prepared") or {}
    if meta.get("gen") != content_gen(st):
        die(
            "this plan was not made by `prepare` from this ledger (gen %s, ledger %s): run `prepare` again"
            % (meta.get("gen"), content_gen(st))
        )
    return plan


def prepared_doc(st, plan, files, has):
    """The prepared round as it is kept in the store (data/prepared.json), packed."""
    return {
        "v": 2,
        "gen": content_gen(st),
        "made": (plan.get("prepared") or {}).get("made"),
        "session_id": st.get("next_id"),
        "counts": plan.get("counts") or {},
        "has": has,
        "payload": pack({"plan": plan, "files": files}),
    }


# The last two lines of an evidence file, as references/evidence_check.md §4 prescribes them.
CHECKED_RE = re.compile(
    r"^[ \t>*_`-]*Checked[ \t*_`]*:[ \t*_`]*(\S.*?),[ \t]*(\d+)[ \t]+claims?[ \t]*,"
    r"[ \t]*(\d+)[ \t]+not[ \t]+verified[ \t*_`.]*$",
    re.M | re.I,
)
EVIDENCE_BLOCK_RE = re.compile(r"^#{2,4}[ \t]+\d+[.)]", re.M)
STATUS_RE = re.compile(r"^[ \t>*_`-]*Status[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
TRIED_RE = re.compile(r"^[ \t>*_`-]*Tried[ \t*_`]*:[ \t*_`]*\S", re.M | re.I)
# A part goes back to its checker once when more than this share of its claims is not verified.
NOT_VERIFIED_MAX = (1, 3)
CONTRADICTED_RE = re.compile(
    r"^[ \t>*_`-]*Keys contradicted[ \t*_`]*:[ \t*_`]*(\d+)[ \t*_`.]*$", re.M | re.I
)
EVIDENCE_FOR = {
    "sealed_questions.md": "evidence_questions.md",
    "sealed_case.md": "evidence_case.md",
}
NEXT_DIR = "next"  # in the work folder: the next round's plan and drafts


def contradicted_keys(text):
    """The number on an evidence file's `Keys contradicted: <n>` line (the last one, if the
    file was written twice), or None when the file has no such line."""
    found = CONTRADICTED_RE.findall(text or "")
    return int(found[-1]) if found else None


def checked_counts(text):
    """What an evidence file says of its own check, from its `Checked: <date>, <n> claims, <n> not
    verified` line (the last one, if the file was written twice) and the claim blocks under it:
    {"claims", "not_verified", "untried"}, or None when the line is missing or cannot be read
    (also when it counts no claims, or more not verified than claims).

    `not_verified` is the larger of the line's number and the blocks whose status is "not
    verified", so that a line that undercounts its own blocks is not believed; `untried` is how
    many of those blocks have no `Tried:` line (no other route was attempted)."""
    text = text or ""
    lines = list(CHECKED_RE.finditer(text))
    if not lines:
        return None
    claims, not_verified = int(lines[-1].group(2)), int(lines[-1].group(3))
    if claims < 1 or not_verified > claims:
        return None
    body = text[lines[-2].end() if len(lines) > 1 else 0 : lines[-1].start()]
    starts = [m.start() for m in EVIDENCE_BLOCK_RE.finditer(body)]
    open_blocks = []
    for i, at in enumerate(starts):
        block = body[at : starts[i + 1] if i + 1 < len(starts) else len(body)]
        status = STATUS_RE.search(block)
        if status and re.match(r"not[ \t]+verified\b", status.group(1).strip(" \t*_`"), re.I):
            open_blocks.append(block)
    return {
        "claims": claims,
        "not_verified": min(claims, max(not_verified, len(open_blocks))),
        "untried": sum(1 for b in open_blocks if not TRIED_RE.search(b)),
    }


def needs_recheck(counts):
    """Does this part go back to its checker for one retry pass? Yes when more than a third of its
    claims is not verified, or when a claim was given up without another route being tried."""
    num, den = NOT_VERIFIED_MAX
    return counts["not_verified"] * den > counts["claims"] * num or counts["untried"] > 0


def not_verified_line(name, counts):
    line = "%s: %d of %d claims not verified" % (name, counts["not_verified"], counts["claims"])
    if counts["untried"]:
        line += ", %d without a `Tried:` line" % counts["untried"]
    return line


def cmd_finish_prepare(args):
    """After the checkers: lint the round drafted in <work>/next against the rulebook
    (references/standards.md), read the evidence files' counts of contradicted keys and, when the
    round is clean (or was revised), pack it and add it to the publish set as data/prepared.json.

    Definite problems stop the command and nothing is stashed: a missing or malformed key header
    (so that it is not found only at `save`, in the middle of the round), a missing kit or kit
    section, and an evidence file that is missing, empty or without its two count lines (never
    read as "nothing contradicted" or "everything verified").
    Judgement calls go back once: an abbreviation that looks undefined, time anchors that look
    mixed and a contradicted key to the author (`"revise": true`); a part with more than a third
    of its claims not verified, or a claim given up without another route tried, to its checker
    (`"recheck": [files]`), as are a kit's listening candidates that are not three episodes in
    form. With --revised whatever is still found is accepted and listed under `warnings`.
    Prints counts, file names and the names of keys, fields and kit sections only; what the lint
    found is written to <work>/next/lint.md, which only the author reads."""
    work, info = job(args)
    folder = os.path.join(work, NEXT_DIR)
    plan_path = os.path.join(folder, PLAN_FILE)
    if not os.path.isfile(plan_path):
        die("no plan in %s: run `prepare --work %s` first" % (folder, work))
    st, _ = current_ledger(work, info)
    plan = plan_for_prepared(st, plan_path)
    files, has, warnings = prepared_round_files(plan, folder)
    _, key_problems = check_key_headers(
        [os.path.join(folder, n) for n in SEALED_FILES if n in files], plan
    )
    lint = lint_round(files, plan, kits_required=True, candidates=not args.no_evidence)
    if key_problems or lint["blocking"]:
        stops = []
        if key_problems:
            stops.append(
                "the key headers are not complete in %s: %s" % (folder, "; ".join(key_problems))
            )
        if lint["blocking"]:
            stops.append(
                "the kits are not complete in %s: %s" % (folder, "; ".join(lint["blocking"]))
            )
        die(
            "%s. Nothing was stashed. Have them corrected in the files (references/standards.md, rule 9 for "
            "key headers, rule 8 for kits; `keys` runs this check alone), then run this command again"
            % ". Also, ".join(stops)
        )
    out = {"ok": True}
    if args.no_evidence:
        # no checker was run (no helpers): the evidence is checked at the session, after the answers
        for name in EVIDENCE_FOR.values():
            files.pop(name, None)
        has = [h for h in has if not h.startswith("evidence_")]
        out.update({"evidence": "not checked", "contradicted": None})
        total, checked = 0, {}
    else:
        per_file, checked, problems = {}, {}, []
        for sealed, evidence in EVIDENCE_FOR.items():
            if sealed not in files:
                continue
            path = os.path.join(folder, evidence)
            if evidence not in files:
                problems.append(
                    "%s is %s" % (evidence, "empty" if os.path.exists(path) else "missing")
                )
                continue
            n, counts = contradicted_keys(files[evidence]), checked_counts(files[evidence])
            if counts is None:
                problems.append(
                    "%s has no readable `Checked: <date>, <n> claims, <n> not verified` line"
                    % evidence
                )
            if n is None:
                problems.append("%s has no `Keys contradicted: <n>` line" % evidence)
            if n is not None and counts is not None:
                per_file[evidence], checked[evidence] = n, counts
        if problems:
            die(
                "the evidence check is not complete in %s: %s. Nothing was stashed. Run the checker for it "
                "again (references/evidence_check.md), or pass --no-evidence if no checker is run in this session"
                % (folder, "; ".join(problems))
            )
        total = sum(per_file.values())
        out.update(
            {
                "evidence": per_file,
                "contradicted": total,
                "not_verified": checked,
                "not_verified_total": sum(c["not_verified"] for c in checked.values()),
                "claims_total": sum(c["claims"] for c in checked.values()),
            }
        )
    # the guideline tags checked with the round (issue #90): counted now, filed when the round is stashed;
    # a review sweep (review_checks_<n>.md) is never waited for: `tag-checks --results` files it afterwards
    asked = plan.get("tag_checks") or {}
    results, tagged = {}, None
    if asked.get("lists"):
        results, bad, missing = read_tag_results(round_tag_results(folder, asked))
        tagged = {
            "asked": asked.get("count") or 0,
            "answered": len(results),
            "unreadable": bad,
            "by_status": {
                s: sum(1 for r in results.values() if r["status"] == s) for s in GUIDELINE_STATUSES
            },
            "items_changed": sum(
                1
                for t in asked.get("items") or []
                if (results.get(t) or {}).get("status") in ("changed", "superseded")
            ),
        }
        if missing:
            tagged["results_missing"] = (
                "%d of %d: those tags come due again at the next preparation"
                % (missing, len(asked["lists"]))
            )
        out["tag_checks"] = tagged
    flagged = [name for name, counts in checked.items() if needs_recheck(counts)]
    # the cards' source check (issue #103): the checker's verdict on every card of its part, or the
    # card is never released; a verdict missing, out of form or given up too soon sends it back once
    carded = {}
    if not args.no_evidence:
        kit_cards = {}
        for c in round_cards(files, caps=plan.get("card_caps"))[0]:
            kit_cards.setdefault(c["kit"], []).append(c)
        for sealed, kit in KIT_FOR.items():
            if kit_cards.get(kit) and EVIDENCE_FOR[sealed] in files:
                carded[EVIDENCE_FOR[sealed]] = card_checks(
                    kit_cards[kit], files[EVIDENCE_FOR[sealed]]
                )
        if carded:
            out["cards"] = carded
    recard = [name for name, counts in carded.items() if cards_need_recheck(counts)]
    # listening candidates are the checker's (it searched for them): a kit whose candidates are
    # not three episodes in form sends its checker back once, not the author
    relisten = [
        EVIDENCE_FOR[sealed]
        for sealed, kit in KIT_FOR.items()
        if any(r["rule"] == 8 and r["file"] == kit for r in lint["review"])
    ]
    # so are the figures under the Figures sections' finding lines (ADR 0016): one retry, then
    # whatever is still found is a warning; the finding lines themselves (the author's) only warn
    refigure = [
        EVIDENCE_FOR[sealed]
        for sealed, kit in KIT_FOR.items()
        if any(r["by"] == "checker" and r["file"] == kit for r in lint["figures"])
    ]
    out["lint"] = lint_summary(lint, write_lint_details(folder, lint))
    out["revise"] = (
        bool(
            total
            or any(r["rule"] != 8 for r in lint["review"])
            or (tagged or {}).get("items_changed")
        )
        and not args.revised
    )
    recheck = (
        []
        if args.revised
        else [
            n
            for n in EVIDENCE_FOR.values()
            if n in flagged or n in relisten or n in refigure or n in recard
        ]
    )
    if not args.no_evidence:
        out["recheck"] = recheck
    figure_lines = [l for l in lint_lines(lint) if "Figures section" in l]
    if args.revised:
        out["revised"] = True
        warnings = warnings + [
            "accepted after one revision: %s" % line
            for line in lint_lines(lint)
            if line not in figure_lines
        ]
        warnings = warnings + [
            "accepted after one retry: %s (references/evidence_check.md §3); state these "
            "claims qualitatively or leave them out" % not_verified_line(name, checked[name])
            for name in flagged
        ]
    # never a block (ADR 0016): listed as warnings, but for the checker's part while it is sent back
    retrying = bool(recheck) and not args.revised
    if not retrying:  # the cards that will not be released: counts only, never which
        warnings = warnings + [
            cards_line(name, counts)
            for name, counts in carded.items()
            if counts["verified"] < counts["cards"]
        ]
    warnings = warnings + [
        "figures: %s" % line
        for line in figure_lines
        if not (retrying and "verified figure" in line)
    ]
    warnings = warnings + lint["notes"]
    if warnings:
        out["warnings"] = warnings
    if out["revise"] or recheck:
        steps = []
        if recheck:
            steps.append(
                "start the checker once more for %s (same prompt; it finds its own file and retries "
                "only what is not verified, the cards without a verdict or dropped for a source not "
                "reached, the listening candidates that are not complete and the figures not in form, "
                "references/evidence_check.md §3, §6, §7 and §8) and wait for it"
                % " and ".join(recheck)
            )
        if out["revise"] or flagged:
            steps.append(
                "start the author once more with Parts `revise` on this folder (it reads the evidence "
                "files, the tag results (tag_results_<n>.md) and lint.md there) and wait for it"
            )
        out.update(
            {
                "stashed": False,
                "next": "%s, then run this command again with --revised" % "; then ".join(steps),
            }
        )
        print(json.dumps(out, ensure_ascii=False))
        return
    doc = None
    if results:
        doc, how = load_guidelines(work, info, st)
        if doc is None:
            tagged["filed"], tagged["not_filed"] = 0, NOT_READ
        else:
            file_tag_results(st, doc, results, today_from(args), effective_guidelines(st, doc))
            tagged["filed"] = len(results)
    # the cards citing a guideline the records now say moved on are suspended (#108)
    suspended = suspend_for_records(work, info, st, doc)
    if suspended and (suspended["suspended"] or suspended["lifted"]):
        out["cards_suspended"] = suspended

    def stashed(out, _):
        publish_json(work, PREPARED_PATH, prepared_doc(st, plan, files, has))
        out.update({"gen": content_gen(st), "has": has, "stashed": True})
        return out

    # the guideline records filed with the round: a write that cannot alter it
    moved = bool(suspended and (suspended["new"] or suspended["lifted"]))
    commit(
        work,
        info,
        out,
        st,
        today_from(args),
        None if doc is None and not moved else NEUTRAL,
        guidelines=doc,
        then=stashed,
    )


def cmd_present(args):
    """Print only the text the learner is to see (one present block) from the sealed files of
    the work folder, so the assistant can send it without opening the keys. `--block bank`
    prints the case's results bank (results, course, Stage 2 questions), which is all that is
    needed to send Stage 2."""
    files = list(args.files or [])
    if not files:
        if not args.work:
            die("present needs --work WORK_FOLDER")
        files = [p for p in (in_work(args.work, n) for n in SEALED_FILES) if p]
        if not files:
            die("no sealed files (%s) in the work folder %s" % (", ".join(SEALED_FILES), args.work))
    pres = blocks(files, BANK_RE if args.block == "bank" else PRESENT_RE)
    body = CARD_RE.sub("", pres.get(args.block) or "").strip()  # a card is never shown (rule 13)
    if CARD_OPEN_RE.search(body):
        die(
            "the %s block holds a card marker that is not a whole card: nothing was printed. Cards go "
            "in the kit, under '## Cards' (references/standards_cards.md, rule 13); run `cme.py keys`"
            % args.block
        )
    if not body:
        die("no <!-- present: %s --> block in %s" % (args.block, ", ".join(files)))
    # the first part of a round written now goes out as soon as it is printed: note when
    work = args.work or os.path.dirname(os.path.abspath(files[0]))
    if (
        os.path.isfile(os.path.join(work, TIMES_FILE))
        and read_times(work).get("first_block") == args.block
    ):
        stamp(work, "sent:" + args.block, args.at, once=True)
    sys.stdout.write(body.strip() + "\n")


def prepared_fits(path, st, today):
    """Is the prepared round in `path` still usable for this ledger with its normal mix?"""
    if not path:
        return False
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return False
    made = parse_date(doc.get("made")) if isinstance(doc, dict) else None
    return bool(
        isinstance(doc, dict)
        and doc.get("payload")
        and doc.get("gen") == content_gen(st)
        and doc.get("session_id") == st.get("next_id")
        and doc.get("counts") == plan_counts(st)
        and made
        and 0 <= (today - made).days <= PREPARED_MAX_AGE_DAYS
    )


def take_prepared(args, st, today, path, work, plan_path):
    """Use the round prepared at the last close (`path`, the store's data/prepared.json) if it
    still fits: same mix, nothing that changes a round written to the ledger since
    (content_gen), no one-off options, not too old, none of its topics tested today. Its plan
    goes to `plan_path`, its files into the work folder. When it was written for another mix
    than the ledger now asks for, `mix` in the answer is the mix it was written for."""

    def no(why, **more):
        return dict({"used": False, "why": why}, **more)

    if not path or not os.path.exists(path):
        return no("no prepared round")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return no("unreadable")
    if not isinstance(doc, dict) or not doc.get("payload"):
        return no("no prepared round")
    if plan_options_given(args):
        return no("one-off options were given for this round")
    if doc.get("counts") != plan_counts(st):  # before the generation: the more telling reason
        return no("the round mix changed", mix=doc.get("counts") or {})
    if doc.get("gen") != content_gen(st) or doc.get("session_id") != st.get("next_id"):
        return no("the ledger changed since it was prepared")
    made = parse_date(doc.get("made"))
    if not made or (today - made).days > PREPARED_MAX_AGE_DAYS or made > today:
        return no("too old")
    try:
        inner = unpack(doc["payload"])
        plan = inner["plan"]
        files = inner.get("files") or {"sealed_questions.md": inner["sealed"]}
    except Exception:
        return no("unreadable")
    if (plan.get("counts") or {}) != plan_counts(
        st
    ):  # the plan itself, not only the label on the pack
        return no("the round mix changed", mix=plan.get("counts") or {})
    now, was = block_status(st) or {}, plan.get("block") or {}
    if (now.get("theme"), now.get("round")) != (was.get("theme"), was.get("round")):
        return no("it was not prepared for this round of the block")
    q_text = present_blocks(files.get("sealed_questions.md")).get("questions")
    c_text = present_blocks(files.get("sealed_case.md")).get("case")
    if (
        plan.get("item_order") == "case_first" and c_text
    ):  # the case goes out first (requests.md §3)
        q_text = None
    first = q_text or c_text
    if not first:
        return no("unreadable")
    for it in plan.get("items") or []:
        t = st["topics"].get(it.get("topic") or "")
        if t and parse_date(t.get("last")) == today:
            return no("one of its topics was tested today")
    plan["date"] = iso(today)
    # settings that do not change the round may have changed since: the plan carries today's
    plan.update(show_coding=st["config"]["show_coding"], **speed_settings(st))
    plan["prepared"] = dict(plan.get("prepared") or {}, used=True)
    save_json(plan, plan_path)
    written = []
    for name in PREPARED_FILES:
        if files.get(name):
            with open(os.path.join(work, name), "w", encoding="utf-8") as fh:
                fh.write(files[name])
            written.append(name)
    items = plan.get("items") or []
    counts = plan.get("counts") or {}
    summary = {
        "ok": True,
        "out": plan_path,
        "items": len(items),
        "mcqs": counts.get("mcqs"),
        "focused": counts.get("focused"),
        "case": counts.get("case"),
        "case_format": plan.get("case_format"),
        "estimated_minutes": plan.get("estimated_minutes"),
        **({"estimate_rounds": plan["estimate_rounds"]} if plan.get("estimate_rounds") else {}),
        "item_order": plan.get("item_order"),
        "session_id": st.get("next_id"),
        "prepared": True,
    }
    return {
        "used": True,
        "made": doc.get("made"),
        "summary": summary,
        "ready": written,
        "present": first,
        "present_block": "questions" if q_text else "case",
    }


# ---------------------------------------------------------------- the round's text: present blocks, part A, its extras, the page upgrade

PRESENT_RE = re.compile(
    r"<!--\s*present:\s*([a-z0-9_]+)\s*-->\s*\n(.*?)\n?\s*<!--\s*/present\s*-->", re.S
)
BANK_RE = re.compile(r"<!--\s*(bank)\s*-->\s*\n(.*?)\n?\s*<!--\s*/bank\s*-->", re.S)
ANSWER_RE = re.compile(
    r"<!--\s*answers:\s*([a-z0-9_]+)\s*-->\s*\n(.*?)\n?\s*<!--\s*/answers\s*-->", re.S
)
PART_A_SECTIONS = {
    "questions": "### Questions — as presented",
    "a_questions": "### Your answers — questions (verbatim)",
    "case": "### Case — as presented",
    "a_case": "### Your answers — case (verbatim)",
    "stage2": "### Stage 2 — as presented",
    "a_final": "### Your final answers (verbatim)",
    "fb_questions": "### Feedback — questions (as sent)",
}


def blocks(paths, rx):
    out = {}
    for p in paths or []:
        with open(p, "r", encoding="utf-8") as fh:
            for name, body in rx.findall(fh.read()):
                out[name] = (out.get(name, "") + "\n\n" + body.strip()).strip()
    return out


def assemble_part_a(
    sealed, answers, feedback, item_order, warnings, feedback_questions=None, stage2=None
):
    """Part A in the order of the round. With mcqs_first the short questions are graded before
    the case is shown, so their feedback (if sent on its own) follows their answers. `stage2` is
    Stage 2 as it was sent (the work folder's stage2.md); it replaces a stage2 present block."""
    pres = blocks(sealed, PRESENT_RE)
    if stage2 and stage2.strip():
        pres["stage2"] = stage2.strip()
    ans = blocks(answers, ANSWER_RE)
    fb = fbq = None
    if feedback:
        with open(feedback, "r", encoding="utf-8") as fh:
            fb = fh.read().strip()
    if feedback_questions:
        with open(feedback_questions, "r", encoding="utf-8") as fh:
            fbq = fh.read().strip() or None
    mcq = [("questions", pres.get("questions")), ("a_questions", ans.get("questions"))]
    if fbq:
        if pres.get("questions"):
            mcq.append(("fb_questions", fbq))
        else:
            warnings.append(
                "part A: --feedback-questions given but no <!-- present: questions --> block; "
                "it was put before the final feedback"
            )
            fb = (fbq + "\n\n" + fb) if fb else fbq
    case = [("case", pres.get("case")), ("a_case", ans.get("case"))]
    stage2 = [("stage2", pres.get("stage2")), ("a_final", ans.get("final"))]
    order = (case + mcq + stage2) if item_order == "case_first" else (mcq + case + stage2)
    parts = []
    for key, body in order:
        if body is None:
            if key in ("stage2", "a_final") and not pres.get("stage2"):
                continue
            if key in ("questions", "a_questions") and not pres.get("questions"):
                continue
            if key in ("case", "a_case") and not pres.get("case"):
                continue
            warnings.append("part A: no '%s' block found; wrote 'None.'" % key)
            body = "None."
        parts.append("%s\n\n%s" % (PART_A_SECTIONS[key], body))
    for k, p in (("questions", "questions"), ("case", "case"), ("final", "stage2")):
        if ans.get(k) and not pres.get(p):
            warnings.append(
                "part A: answers '%s' found but no <!-- present: %s --> block in the sealed draft"
                % (k, p)
            )
    if ans.get("notes"):
        parts.append("### Notes\n\n%s" % ans["notes"])
    if fb:
        parts.append("### Feedback (as sent)\n\n%s" % fb)
    else:
        warnings.append("part A: no final feedback file (--feedback)")
    if not pres:
        warnings.append("part A: the sealed draft has no <!-- present: … --> blocks")
    return "\n\n".join(parts) + "\n"


def session_doc_a(rnd, sid, md, today):
    """Part A of a round's session document, dated as the round (else the job's date, `today`)."""
    doc = {
        "id": sid,
        "date": rnd.get("date") or iso(today),
        "title": rnd.get("title"),
        "summary": rnd.get("summary"),
        "tags": rnd.get("tags") or [],
        "topics": sorted({it.get("topic") for it in rnd.get("items") or [] if it.get("topic")}),
        "score": None,
        "format": round_format(rnd),
        "drill": (rnd.get("drill") or {}).get("code"),
        "transcript": md,
        "closing": None,
        "reflected": False,
    }
    if rnd.get("items"):
        ms = [adjusted_item_mastery(it)[0] for it in rnd["items"]]
        doc["score"] = round(sum(ms) / len(ms), 2)
    return doc


def listening_picks(rnd, warnings):
    """Take the examiner's `listening` list out of the round (it belongs to the session document,
    not to the ledger) and return it as the document keeps it: one pick per topic of the round,
    each {topic, link, show, title, minutes, why} and, when given, `source` ("kit": a candidate
    prepared with the round; "search": found after grading). None when the round has no such
    list (listening is off). A pick that is not complete is left out, with a warning that names
    its place in the list and what is missing."""
    raw = rnd.pop("listening", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'listening' must be a list of picks; it was left out of the session document"
        )
        return None
    topics = [it.get("topic") for it in rnd.get("items") or [] if isinstance(it, dict)]
    picks, seen = [], set()
    for n, p in enumerate(raw, 1):
        tag = "listening pick %d" % n
        if not isinstance(p, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        topic = p.get("topic")
        link = str(p.get("link") or "").strip().split("?")[0]
        try:
            minutes = int(round(float(p.get("minutes"))))
        except (TypeError, ValueError):
            minutes = None
        wrong = [
            k for k in ("show", "title", "why") if not (isinstance(p.get(k), str) and p[k].strip())
        ]
        if topic not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        elif topic in seen:
            wrong.append("topic (one pick per topic)")
        if not SPOTIFY_EPISODE_RE.match(link):
            wrong.append("link (https://open.spotify.com/episode/<id>)")
        if minutes is None or minutes < 1:
            wrong.append("minutes")
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
            continue
        seen.add(topic)
        pick = {
            "topic": topic,
            "link": link,
            "show": p["show"].strip(),
            "title": p["title"].strip(),
            "minutes": minutes,
            "why": p["why"].strip(),
        }
        if p.get("source") in LISTEN_SOURCES:
            pick["source"] = p["source"]
        picks.append(pick)
    return picks


def reading_pointers(rnd, warnings):
    """Take the examiner's `reading` list out of the round (like `listening`, it belongs to the
    session document, not to the ledger) and return it as the document keeps it: the pointers
    of the feedback's Further reading section, each {topic, title, link, section, minutes, why}.
    None when the round has no such list. A pointer that is not complete is left out, with a
    warning that names its place in the list and what is missing; so is one beyond READING_MAX."""
    raw = rnd.pop("reading", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'reading' must be a list of pointers; it was left out of the session document"
        )
        return None
    topics = [it.get("topic") for it in rnd.get("items") or [] if isinstance(it, dict)]
    out = []
    for n, p in enumerate(raw, 1):
        tag = "reading pointer %d" % n
        if not isinstance(p, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        link = str(p.get("link") or "").strip()
        try:
            minutes = int(round(float(p.get("minutes"))))
        except (TypeError, ValueError):
            minutes = None
        wrong = [
            k
            for k in ("title", "section", "why")
            if not (isinstance(p.get(k), str) and p[k].strip())
        ]
        if p.get("topic") not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        if not READING_LINK_RE.match(link):
            wrong.append("link (the document's own http(s) address)")
        if minutes is None or minutes < 1:
            wrong.append("minutes")
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
        elif len(out) >= READING_MAX:
            warnings.append(
                "%s: left out of the session document; a round has at most %d" % (tag, READING_MAX)
            )
        else:
            out.append(
                {
                    "topic": p["topic"],
                    "title": p["title"].strip(),
                    "link": link,
                    "section": p["section"].strip(),
                    "minutes": minutes,
                    "why": p["why"].strip(),
                }
            )
    return out


def figure_links(rnd, warnings, caps=None):
    """Take the examiner's `figures` list out of the round (like `reading`, it belongs to the
    session document, not to the ledger; ADR 0016) and return it as the document keeps it: the
    figure links the feedback gave, each {topic, item, element, finding, link, source, look,
    found} and `sign_in` true when the source is marked "(sign-in)". None when the round has no
    such list. A figure that is not complete is left out with a warning naming its place in the
    list and what is missing; so is one beyond the usage mode's caps (`caps`, FIGURE_CAPS): with
    a cap on the round (Economy) a figure the examiner found for a gap the answer showed
    (`found` search) outranks a prepared one; without one (Full) the prepared figures are capped
    and those found after the answers come on top."""
    raw = rnd.pop("figures", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'figures' must be a list of figure links; it was left out of the session document"
        )
        return None
    caps = caps or FIGURE_CAPS["full"]
    if caps.get("on") is False:  # the learner turned figures off: none is recorded
        if raw:
            warnings.append(
                "round 'figures': figures are off in the settings; %d left out of the session "
                "document" % len(raw)
            )
        return None
    items = [it for it in rnd.get("items") or [] if isinstance(it, dict)]
    topics = [it.get("topic") for it in items]
    keys = {key_id(it["key"]): it.get("topic") for it in items if it.get("key")}
    good, links = [], set()
    for n, f in enumerate(raw, 1):
        tag = "figure %d" % n
        if not isinstance(f, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        link = str(f.get("link") or "").strip()
        wrong = [
            k
            for k in ("finding", "source", "look")
            if not (isinstance(f.get(k), str) and f[k].strip())
        ]
        if f.get("topic") not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        item = (
            key_id(f.get("item")) if isinstance(f.get("item"), str) and f["item"].strip() else None
        )
        if item is not None and keys and item not in keys:
            wrong.append("item (one of this round's: %s)" % ", ".join(keys))
        if not READING_LINK_RE.match(link):
            wrong.append("link (the figure page's own http(s) address)")
        elif link in links:
            wrong.append("link (given twice)")
        if f.get("found") not in FIGURE_FOUND:
            wrong.append("found (%s)" % " or ".join(FIGURE_FOUND))
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
            continue
        links.add(link)
        fig = {
            "topic": f["topic"],
            "item": item,
            "element": str(f.get("element") or "").strip() or None,
            "finding": f["finding"].strip(),
            "link": link,
            "source": f["source"].strip(),
            "look": f["look"].strip(),
            "found": f["found"],
        }
        if fig["source"].lower().endswith(FIGURE_SIGN_IN):
            fig["sign_in"] = True
        good.append((n, fig))
    keep = good
    if caps.get("round") is not None and len(good) > caps["round"]:
        ranked = sorted(
            good, key=lambda x: (x[1]["found"] != "search", x[0])
        )  # a gap the answer showed first
        keep = sorted(ranked[: caps["round"]], key=lambda x: x[0])
        for n, _ in sorted(ranked[caps["round"] :]):
            warnings.append(
                "figure %d: left out of the session document; with this usage a round has at most %d "
                "figure%s in all" % (n, caps["round"], "" if caps["round"] == 1 else "s")
            )
    elif caps.get("prepared") is not None:
        kit = [x for x in good if x[1]["found"] == "kit"]
        over = {n for n, _ in kit[caps["prepared"] :]}
        for n in sorted(over):
            warnings.append(
                "figure %d: left out of the session document; a round has at most %d prepared figures "
                "(those found after the answers come on top)" % (n, caps["prepared"])
            )
        keep = [x for x in good if x[0] not in over]
    return [fig for _, fig in keep]


def round_format(rnd):
    """The case format, or a label for rounds without a case (shown on the page)."""
    items = rnd.get("items") or []
    if any(is_case(it) for it in items):
        return rnd.get("case_format")
    kinds = sorted({it.get("type") for it in items if it.get("type") in ("mcq", "focused")})
    return {
        ("focused",): "focused questions",
        ("mcq",): "MCQs only",
        ("focused", "mcq"): "MCQs and focused questions",
    }.get(tuple(kinds))


PAGE_TEMPLATE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, "templates", "page.html"
)
PAGE_VERSION_RE = re.compile(r'<meta\s+name="cme-page-version"\s+content="([0-9.]+)"')


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def page_upgrade(work, info, warnings):
    """If the learner's live page (index.html, read with the ledger) is older than this skill's
    template, put the template into the publish set so it is published with the ledger.
    Returns {"from", "to"} when it did."""
    live_page = store_file(work, info, "index.html")
    if not live_page:
        return None
    try:
        m = PAGE_VERSION_RE.search(read_text(live_page))
    except OSError:
        warnings.append("could not read %s; the page was not checked" % live_page)
        return None
    live = m.group(1) if m else "0"
    if version_tuple(live) >= version_tuple(PAGE_VERSION):
        return None
    publish_text(work, "index.html", read_text(PAGE_TEMPLATE))
    return {"from": live, "to": PAGE_VERSION}


# ---------------------------------------------------------------- structured keys
#
# The author writes a small header with each key in the sealed files:
#
#   <!-- key: Q1 -->
#   type: mcq
#   topic: CARD-03
#   label: Atrial fibrillation
#   reason: due
#   retests: G0004
#   stem_summary: New AF after surgery, when to anticoagulate
#   <!-- /key -->
#
# `save` builds the round record from these headers: an item of round.json names its key
# ("key": "Q1") and carries only what the examiner decided (score, confidence, coding).
#
# A focused question and the case also carry their rubric in a marked block beside the header,
# one expected element per line (a line "Stage 1" / "Stage 2" groups the case's elements):
#
#   <!-- rubric: Q4 -->
#   - the decision: …
#   - the decisive reason: …
#   <!-- /rubric -->
#
# `answer` copies the elements into the grading form (round.json), to be marked hit, partial or
# missed (issue #76).

KEY_RE = re.compile(
    r"<!--[ \t]*key:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/key[ \t]*-->",
    re.S,
)
KEY_OPEN_RE = re.compile(r"<!--\s*key\b")
KEY_ID_RE = re.compile(r"^(Q[1-9][0-9]?|case)$")
KEY_TYPES = ("mcq", "focused", "case")
KEY_COMMON = ("type", "topic", "label", "reason")  # every header needs these
KEY_REQUIRED = {
    "mcq": ("stem_summary",),
    "focused": ("stem_summary", "aspect"),
    "case": ("patient", "setting", "presentation", "diagnosis"),
}
KEY_OPTIONAL = {"mcq": (), "focused": ("basis",), "case": ("twist",)}
KEY_ANY = ("domain", "retests", "subtopic")  # optional in every header
KEY_ITEM_FIELDS = (
    "type",
    "topic",
    "label",
    "domain",
    "retests",
    "subtopic",
    "stem_summary",
    "aspect",
    "basis",
)
KEY_CASE_FIELDS = ("patient", "setting", "presentation", "diagnosis", "twist")
KEY_EMPTY = ("", "-", "none", "null", "n/a", "na")
RUBRIC_RE = re.compile(
    r"<!--[ \t]*rubric:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/rubric[ \t]*-->",
    re.S,
)
RUBRIC_OPEN_RE = re.compile(r"<!--\s*rubric\b")
RUBRIC_BULLET_RE = re.compile(r"^(?:(?:[-*+]|\d+[.)])[ \t]+)?(?:\[[ xX]?\][ \t]+)?")
RUBRIC_STAGE_RE = re.compile(
    r"^[#*_`\s]*stage[ \t]*([1-9])\b[*_`\s]*(?:\([^)]*\))?[*_`\s:.\u2013\u2014-]*(.*)$", re.I
)
RUBRIC_TYPES = ("focused", "case")  # an MCQ's key is its correct option: it has no rubric
RUBRIC_MARKS = ("hit", "partial", "missed")  # ✓ ◐ ✗ in the feedback
RECORD_FILE = "record.json"  # written by save: the round record as it was recorded
PLAN_FILE = "plan.json"


def key_id(text):
    """A key's id as written, in its one spelling: Q1, Q2, … or case."""
    t = str(text or "").strip()
    return "case" if t.lower() == "case" else t.upper()


def parse_key_headers(text, where="sealed file"):
    """The key headers of one sealed file: ({id: {field: value}}, [problems]). A header that has a
    problem is still returned, marked `_bad`, so that whoever uses it can refuse it. The problems
    name the file, the key and the field, never a value: they can be shown before the answers."""
    headers, problems = {}, []
    found = KEY_RE.findall(text or "")
    if len(KEY_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a key header is not closed, or its first line is not '<!-- key: Q1 -->' "
            "(or '<!-- key: case -->'); close each with '<!-- /key -->'" % where
        )
    for raw_id, body in found:
        kid = key_id(raw_id)
        tag = "%s, key %s" % (where, kid)
        bad = []
        if not KEY_ID_RE.match(kid):
            bad.append("%s: the id must be Q1, Q2, … (the question's number) or case" % tag)
        if kid in headers:
            bad.append("%s: there are two headers with this id" % tag)
        h = {}
        for n, line in enumerate(body.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            m = re.match(r"^[-*+\s]*[*_`]*([A-Za-z][A-Za-z _-]*?)[*_`]*\s*:[*_`]*\s*(.*)$", line)
            if not m:
                bad.append("%s: line %d is not 'field: value'" % (tag, n))
                continue
            name = re.sub(r"[ -]+", "_", m.group(1).strip().lower())
            value = m.group(2).strip().strip("*_`").strip()
            if name in h:
                bad.append("%s: '%s' is given twice" % (tag, name))
            h[name] = value
        typ = (h.get("type") or "").lower()
        h["type"] = typ
        if typ not in KEY_TYPES:
            bad.append("%s: 'type' must be one of %s" % (tag, ", ".join(KEY_TYPES)))
            typ = None
        elif (typ == "case") != (kid == "case"):
            bad.append(
                "%s: the case's header is '<!-- key: case -->' and has type case; questions are Q1, Q2, …"
                % tag
            )
        need = KEY_COMMON + (KEY_REQUIRED[typ] if typ else ())
        for f in need:
            if (h.get(f) or "").lower() in KEY_EMPTY:
                bad.append("%s: '%s' is missing" % (tag, f))
        if typ:
            known = need + KEY_OPTIONAL[typ] + KEY_ANY
            for f in sorted(set(h) - set(known)):
                bad.append(
                    "%s: '%s' is not a field of a %s header (fields: %s)"
                    % (tag, f, typ, ", ".join(known))
                )
        for f in KEY_ANY + (KEY_OPTIONAL[typ] if typ else ()):
            if f in h and h[f].lower() in KEY_EMPTY:
                del h[f]
        if typ == "focused" and h.get("aspect"):
            h["aspect"] = h["aspect"].lower()
            if h["aspect"] not in FOCUSED_ASPECTS:
                bad.append("%s: 'aspect' must be one of %s" % (tag, ", ".join(FOCUSED_ASPECTS)))
        if typ == "focused" and h.get("basis"):
            if h["basis"].lower() != "yes":
                bad.append(
                    "%s: 'basis' is 'yes' on the round's basis question, otherwise left out" % tag
                )
            h["basis"] = h["basis"].lower()
        if h.get("reason", "").lower().replace(" ", "_") == "new_in_domain":
            h["reason"] = "new"  # the ledger knows one word for a topic's first appearance
        if bad:
            h["_bad"] = bad
            problems.extend(bad)
        if kid in headers:  # which of the two is meant cannot be told: neither is used
            headers[kid].setdefault("_bad", []).extend(b for b in bad if "two headers" in b)
        headers.setdefault(kid, h)
    return headers, problems


def key_headers(paths):
    """The key headers of a round's sealed files: ({id: header}, [problems], {file: [ids]})."""
    headers, problems, by_file = {}, [], {}
    for path in paths or []:
        name = os.path.basename(path)
        found, probs = parse_key_headers(read_text(path), name)
        problems.extend(probs)
        by_file[name] = list(found)
        for kid, h in found.items():
            if kid in headers:
                dup = "%s, key %s: another sealed file already has a header with this id" % (
                    name,
                    kid,
                )
                problems.append(dup)
                headers[kid].setdefault("_bad", []).append(dup)
                continue
            headers[kid] = h
    return headers, problems, by_file


def fill_round_from_keys(rnd, sealed, plan=None):
    """Build the round record in place: every item of `rnd` that names a key ("key": "Q1") gets
    its topic, label, domain, stem summary, aspect and `retests` from that key's header, and the
    round gets the compact case, the selection reasons and, where it has none, a title and tags.
    A field the examiner did write wins and is listed under `overridden`. Raises CmeError, with
    every problem in one message, when a header an item names is missing or malformed.
    Returns None for a round that names no key (a round record written out in full)."""
    items = rnd.get("items") or []
    if not any(isinstance(it, dict) and it.get("key") for it in items):
        return None
    headers, header_problems, by_file = key_headers(sealed)
    planned = {
        c.get("topic"): c.get("domain")
        for c in (plan or {}).get("items") or []
        if isinstance(c, dict) and c.get("topic") and c.get("domain")
    }
    problems, filled, overridden, graded = [], [], [], set()
    for n, it in enumerate(items, 1):
        if not it.get("key"):
            if not it.get("topic"):
                problems.append(
                    'round.json, item %d: it has neither "key" (the id of its key header, '
                    'e.g. "Q1" or "case") nor a topic' % n
                )
            continue
        kid = key_id(it["key"])
        h = headers.get(kid)
        if h is None:
            problems.append(
                "round.json, item %d: no key header '<!-- key: %s -->' in %s (headers found: %s)"
                % (
                    n,
                    kid,
                    " or ".join(os.path.basename(p) for p in sealed or [])
                    or "the sealed files (none in the work folder)",
                    ", ".join(headers) or "none",
                )
            )
            continue
        if kid in graded:
            problems.append(
                "round.json, item %d: key %s is already used by an earlier item" % (n, kid)
            )
            continue
        graded.add(kid)
        if h.get("_bad"):
            problems.extend(h["_bad"])
            continue
        it["key"] = kid
        for f in KEY_ITEM_FIELDS:
            if f in it:
                if f in h and it[f] != h[f]:
                    overridden.append("%s.%s" % (kid, f))
            elif f in h:
                it[f] = h[f]
        if it.get("retests") is None:
            it.pop("retests", None)
        if "basis" in it:  # the round's basis question (rule 14): true on that item, else left out
            if it["basis"] is True or str(it["basis"]).lower() == "yes":
                it["basis"] = True
            else:
                del it["basis"]
        it.setdefault("domain", planned.get(it["topic"]) or domain_of(it["topic"]))
        reasons = rnd.get("selection_reasons")
        if not isinstance(reasons, dict):
            reasons = rnd["selection_reasons"] = {}
        reasons.setdefault(it["topic"], h["reason"])
        if h["type"] == "case" and not rnd.get("case"):
            rnd["case"] = {f: h[f] for f in KEY_CASE_FIELDS if h.get(f)}
        filled.append(kid)
    if problems:
        die(
            "the round record cannot be built from the keys: "
            + "; ".join(problems)
            + ". Correct the header in the sealed file (references/standards.md, rule 9), or the "
            '"key" in round.json, and run save again. Nothing was recorded.'
        )
    planned_basis = (plan or {}).get("basis_question")
    if isinstance(planned_basis, dict) and not rnd.get(
        "basis"
    ):  # the plan's basis question, asked or skipped
        rnd["basis"] = {"why": planned_basis.get("why")}
    if (
        not rnd.get("case_format")
        and any(is_case(it) for it in items)
        and (plan or {}).get("case_format")
    ):
        rnd["case_format"] = plan["case_format"]
    case = rnd.get("case") if any(is_case(it) for it in items) else None
    if not rnd.get("title"):
        if case and case.get("presentation"):
            rnd["title"] = clip(
                " — ".join(x for x in (case["presentation"], case.get("diagnosis")) if x), 90
            )
        else:
            rnd["title"] = clip(
                next((it["stem_summary"] for it in items if it.get("stem_summary")), None), 90
            )
    if not rnd.get("tags"):
        rnd["tags"] = sorted({it["topic"] for it in items if it.get("topic")})
    if not rnd.get("summary"):
        rnd["summary"] = " ".join(str(x) for x in (rnd.get("key_learning") or [])[:2]) or rnd.get(
            "title"
        )
    out = {"filled": filled, "not_graded": [k for k in headers if k not in graded]}
    if overridden:
        out["overridden"] = overridden
    # a header nobody graded (the learner stopped before the case) cannot block the save
    known = {p for kid in graded for p in headers[kid].get("_bad", [])}
    out["warnings"] = [p for p in header_problems if p not in known]
    return out


def check_key_headers(paths, plan=None):
    """Check the key headers of sealed files before a round is played: ({file: [ids]}, [problems]).
    Every item needs a well-formed header; with `plan`, each file written must have as many
    headers of each type as the plan has items. The problems name files, keys and fields only."""
    headers, problems, by_file = key_headers(paths)
    for name, ids in by_file.items():
        if not ids and present_blocks(
            read_text(next(p for p in paths if os.path.basename(p) == name))
        ):
            problems.append(
                "%s: no key header; each item needs one ('<!-- key: Q1 -->' … '<!-- /key -->', "
                "references/standards.md rule 9)" % name
            )
    if plan:
        want = plan.get("counts") or {}
        have = {"mcqs": 0, "focused": 0, "case": 0}
        for h in headers.values():
            k = {"mcq": "mcqs", "focused": "focused", "case": "case"}.get(h.get("type"))
            if k:
                have[k] += 1
        written = {os.path.basename(p) for p in paths}
        for k, name in (("mcqs", "MCQ"), ("focused", "focused-question"), ("case", "case")):
            part = "sealed_case.md" if k == "case" else "sealed_questions.md"
            if part in written and int(want.get(k) or 0) != have[k]:
                problems.append(
                    "%s: the plan has %d %s item(s), the keys have %d header(s) of that type"
                    % (part, int(want.get(k) or 0), name, have[k])
                )
        # two levels (issue #81): an item on a planned topic names the sub-topic the plan gave it
        for c in plan.get("items") or []:
            sub = (c.get("subtopic") or {}).get("id") if isinstance(c, dict) else None
            if not sub:
                continue
            on = [
                (kid, h)
                for kid, h in headers.items()
                if h.get("topic") == c.get("topic") and not h.get("_bad")
            ]
            if on and not any(h.get("subtopic") == sub for _, h in on):
                problems.append(
                    "key %s: the plan gives topic %s the sub-topic %s; write 'subtopic: %s' in its header"
                    % (on[0][0], c["topic"], sub, sub)
                )
    problems.extend(rubric_problems(paths))
    return by_file, problems


def parse_rubrics(text, where="sealed file"):
    """The rubric blocks of one sealed file: ({id: [{"element", "stage"?}]}, [problems]), the
    elements in the order written. The problems name the file and the key, never an element."""
    rubrics, problems = {}, []
    found = RUBRIC_RE.findall(text or "")
    if len(RUBRIC_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a rubric block is not closed, or its first line is not '<!-- rubric: Q1 -->' "
            "(or '<!-- rubric: case -->'); close each with '<!-- /rubric -->'" % where
        )
    for raw_id, body in found:
        kid = key_id(raw_id)
        if kid in rubrics:
            problems.append("%s, key %s: there are two rubric blocks with this id" % (where, kid))
            continue
        stage, elements = None, []
        for line in body.splitlines():
            line = line.strip()
            bullet = RUBRIC_BULLET_RE.match(line)
            text_ = line[bullet.end() :] if bullet else line
            m = RUBRIC_STAGE_RE.match(text_)
            if m:
                stage, text_ = int(m.group(1)), m.group(2)
            text_ = text_.strip().strip("#").strip()
            if text_:
                elements.append(dict({"element": text_}, **({"stage": stage} if stage else {})))
        if not elements:
            problems.append(
                "%s, key %s: the rubric block has no elements (one expected element per line)"
                % (where, kid)
            )
        rubrics[kid] = elements
    return rubrics, problems


def rubric_problems(paths):
    """Rule 9, the rubric: every focused question and the case have a rubric block in their sealed
    file, with at least one element, outside the text to present; no block for an MCQ or for a
    key that has no header. Names files and keys only."""
    problems = []
    for path in paths or []:
        name, text = os.path.basename(path), read_text(path)
        headers = parse_key_headers(text, name)[0]
        rubrics, probs = parse_rubrics(text, name)
        problems.extend(probs)
        for kid, h in headers.items():
            if h.get("type") in RUBRIC_TYPES and kid not in rubrics:
                problems.append(
                    "%s, key %s: no rubric block ('<!-- rubric: %s -->', one expected element per "
                    "line, '<!-- /rubric -->'; references/standards.md rule 9)" % (name, kid, kid)
                )
        for kid in rubrics:
            if kid not in headers:
                problems.append(
                    "%s, key %s: a rubric block without a key header in the same file" % (name, kid)
                )
            elif headers[kid].get("type") == "mcq":
                problems.append(
                    "%s, key %s: an MCQ has no rubric block (its key is the correct option)"
                    % (name, kid)
                )
        for block in PRESENT_RE.findall(text) + BANK_RE.findall(text):
            if RUBRIC_OPEN_RE.search(block[1]):
                problems.append(
                    "%s: a rubric block sits inside the text to present or the results bank "
                    "(rule 1.2)" % name
                )
                break
    return problems


# What each field holds, for the table of references/standards.md (rule 9). The table there is
# printed by the repo's `maintain.py key-table` from the KEY_* definitions above and these notes; tests/test_standards.py
# fails when the two differ, so the rulebook cannot drift from what the engine reads.
KEY_FIELD_NOTES = {
    "type": "`mcq`, `focused` or `case`",
    "topic": "the blueprint ID (for a `new_in_domain` item, the one you chose)",
    "label": "the topic's label in the blueprint",
    "reason": "the plan's `reason_code` for the item, copied as it is",
    "stem_summary": "about ten words on what the stem asks, for the list of stems already used",
    "aspect": "one of " + ", ".join("`%s`" % a for a in FOCUSED_ASPECTS),
    "patient": 'age and sex ("74F")',
    "setting": 'where the case takes place ("ED")',
    "presentation": 'the presenting problem ("confusion after a marathon")',
    "diagnosis": "the final diagnosis",
    "twist": "what makes this case different from others on the topic",
    "domain": "the domain code, only when the topic ID does not start with it",
    "retests": "the plan's `retest_gap.id`, on an item written on that gap's decision point; "
    "otherwise leave the line out",
    "subtopic": "the plan's `subtopic.id`, where the blueprint has sub-topics for the topic (for a "
    "`new_in_domain` item, the sub-topic you wrote to); otherwise leave the line out",
    "basis": "`yes` on the one focused question written as the plan's `basis_question` (rule 14); "
    "otherwise leave the line out",
}
# ---------------------------------------------------------------- the command and file tables
#
# The command table (§6) and the work-folder file table (§6.1) of references/state_schema.md are
# printed from these rows by the repo's `maintain.py command-table` and `file-table`, between their
# markers, as its `key-table` prints rule 9; tests/test_tables.py fails when a copy differs, or when
# a command of the parser is missing from the table. The engine never reads them. The cells are Markdown, as they stand in the table.

COMMANDS = (
    (
        "`open --work W --store DIR [--version V] [--prefs J] [--utc-offset H] [--reread]`",
        "Set up the work folder for any job from `DIR`, the local copy of the store as just read: "
        "the store's layout (`DIR/data/state.json`, `DIR/data/page.json`, `DIR/data/prepared.json`, "
        "`DIR/index.html`, `DIR/data/sessions/<id>.json`), the files side by side "
        "(`DIR/state.json`, …), or the files under whatever names the read tool gave them: each "
        "document is recognised by its content (`recognised` lists those; where two files hold the "
        "same document, the one at its store path counts, then the one under its bare name, then the "
        "higher `gen`; never the newer file). `V` is what makes it a page store (the assistant carries "
        "the publish set); without it, a folder store (`publish` writes it); `store_kind` says which. Writes "
        "`W/work.json`, with the job's date (`--today`, else the date "
        "at `--utc-offset H` or the learner's `utc_offset`, else UTC; every later command of the job "
        "reads it), and an empty manifest carrying `V`, the store version read. A `--utc-offset` "
        "that differs from the profile's is recorded in the ledger, into the publish set, without "
        "setting the prepared round aside (`utc_offset_recorded`). If `W` holds an earlier job (answers, a "
        "publish set, drafts of a next round),"
        " its files are first moved to `W/earlier/<n>/` (`earlier_set_aside`). Prints neutral "
        "status: `gen`, `next_id`, counts, `review_due`, `testing`, the block; never a topic. "
        "With `newer_version` the ledger is of a newer ledger format than this engine's (`say`: "
        "the line for the learner): read-only requests go on, and every command that would write the "
        "ledger (`start` and `prepare` too) stops with nothing written (§1, `store.md` §6). "
        "`--reread`: the same job on a fresh read after a refused publish (`publishing.md`): the "
        "job's own files stay and the engine applies the job's steps (every command that wrote) the "
        "fresh ledger does not hold yet (each step's token goes into the ledger it publishes, "
        "`applied_steps`) again on it, printing the new publish set as `files` and `rebased` (`steps`, "
        "`renumbered`, `say`: one line for the learner, null when the rebase changed nothing of "
        "theirs). This job's round already in the store is not recorded twice; a round another "
        "device recorded from the same ledger is kept, and this one is renumbered and applied after "
        "it; a round prepared ahead on the ledger as it was is dropped.",
    ),
    (
        "`start --work W [--store DIR [--version V]] [--prefs J] [--utc-offset H] [plan options] [--no-prepared]`",
        "Start a round. With `--store` it does what `open` does first; without, it continues the job"
        " that is open (a settings change or a late reflection earlier in the same conversation), "
        "from the ledger that job wrote. Either way it sets the job's date afresh and records "
        "`--utc-offset` as `open` does (with `--at`, the learner's date at that time; without "
        "`--store`, `--today` or an offset, the open job's date). The plan is written to "
        "`W/plan.json`. Prints the neutral "
        "status with the plan's counts (MCQs, focused, case, `estimated_minutes`, and "
        "`estimate_rounds` when the estimate is at the learner's own pace, §6.2) under `plan`, plus "
        "`helpers`, `prepare_ahead` and `speed_settings_new`. No topic names. With a plan it also "
        "prints what the first message needs, so that nothing else is run or read before it: "
        '`opening` (the opening line, word for word: the mix, the minutes, "(based on your last N '
        "rounds)\" once rounds are timed, the block's line, with its reason when a block starts, and "
        "the last saved session) and `started_at` (when the round's clock started, §6.2; nothing to "
        "copy). `--prefs` is the page's `cme/prefs` document (§7.1); `page_settings_applied` says "
        "when it changed the mix or brought a new paragraph (which `start` writes to the ledger at "
        "once, into the publish set; §7.1), `pitch` holds the learner's two paragraphs for the "
        "examiner and `labels_needed` the display labels still to derive (§1), and `round_mix` says "
        "when a prepared round was written for another mix than the one in force (§8). The prepared "
        "round is read from the store copy (§8): when it still fits, `prepared.used` is true, "
        "`present` holds the first part's text to send (`prepared.present_block` says which) and the"
        " drafted files (`prepared.ready`: `sealed_questions.md`, `sealed_case.md`, "
        "`kit_questions.md`, `kit_case.md`, `evidence_questions.md`, `evidence_case.md`) are written"
        " into the work folder, with `prepared.unchecked` naming the sealed files that came without "
        "an evidence file (start a checker for each); otherwise `prepared.why` says why not and the "
        "round is planned as usual. Plan options, for this round only: `--mcqs N`, `--focused N`, "
        "`--no-case`, `--case` (the case also on a round without it, such as Economy's every other "
        "round), `--domain CODE`, `--no-new`, `--allow-repeat`, `--no-drill`.",
    ),
    (
        "`present --work W --block questions\\|case\\|bank`",
        "Print only the text the learner is to see from the sealed files in `W` (one `present` "
        "block, or the case's results bank), so it can be sent without opening the keys. For the "
        "first part of a round written now it also notes that the part went out (§6.2). A card "
        "(rule 13) is never printed: a block holding a card marker that is not a whole card is refused.",
    ),
    (
        "`answer --work W --part questions\\|case\\|final\\|notes\\|reflection [--file F \\| --text T]`",
        "Append what the learner answered for one part to `W/answers.md`, exactly as given (default:"
        " standard input). Earlier parts are never rewritten; the same text for the same part is "
        "added once; a second message for a part is added after the first. Prints the part names "
        "filed so far, never the text. With a part that completes its answers (`questions`; `final`;"
        " `case` for a one-step case) it also prints `depth`: the evidence depth of each of that "
        "part's items by key id (`level` 1–4, `name`, `in_a_row`; §4.2), read from the key headers "
        "and the ledger, for the feedback about to be written. No `depth` with `evidence_ladder` "
        "false. It also prints `positions`: the learner's position notes in force on each item's "
        "topic, by key id (`standards_positions.md` rule 12), for the grading. With such a part it also writes "
        "the **grading form** into `W/round.json` (§2), and with `reflection` the **reflection form** "
        "into `W/reflection.json` (§3), and prints `form` (the file, the key ids `added`, "
        "`draft`, the part to give `draft` once the form is marked, `rubric_missing` for a focused "
        "question or case whose key has no rubric block); a form never "
        "overwrites what was filled in. It also notes when it ran, as "
        "the time the learner's message arrived (§6.2): run it first when a message arrives.",
    ),
    (
        "`draft --work W --part questions\\|case\\|all`",
        "Once the grading form is marked (every rubric element hit, partial or missed with the "
        "learner's words, every MCQ's `correct`; refused while one is blank: marks before text), put "
        "together the draft of a feedback message from the kits' prepared blocks (`standards_kits.md` "
        "rule 8; ADR 0009): the reveals, then per item the rubric as marked and the blocks its marks "
        "call for, with `[live: …]` where only the examiner can write and a `check` line above a "
        "block whose claim the evidence file does not confirm; the final message also gets the "
        "kit's reading and listening notes. Writes `W/draft_questions.md` (the questions' feedback, "
        "with a case still to come) or `W/draft.md` (the final feedback; `all`: every item, as with "
        "`case_first`). A round the learner ended before its case (`turn --label end-round`, an `end_round` "
        "stamp in `W/times.json`) gets its final draft from `questions`, `case_set_aside` printed: nothing of the "
        "case's kit or evidence file but an Under the hood note on an item answered, and, when the "
        "questions' feedback went out already, only the closing parts. Prints counts only: `blocks`, "
        "`live`, `checks`, `no_prepared_text`, `sent_as`, and `cards_unverified` (the cards of these items with no verdict in the part's "
        "evidence file: check them and write their lines, `evidence_check.md` §5 and §8, before "
        "`save`, which never releases them otherwise).",
    ),
    (
        "`sent --work W --part questions\\|questions_feedback\\|case\\|stage2\\|feedback\\|close [--at "
        "T]`",
        "Not part of a normal round. Notes when a message went out, where the engine cannot tell "
        "(§6.2): no file was written as sent, or it was written late. Its stamp carries `by: sent` (said "
        "to be out, not only printed), which `turn` reads, whoever ran it.",
    ),
    (
        "`turn --work W [--label answer\\|notes\\|reflection\\|end-round\\|dispute\\|set-score\\|topic-stop\\|card-request "
        "\\| --sent] "
        "[--store DIR [--version V] [--prefs J] "
        "[--utc-offset H] [plan options] [--no-prepared] [--resume]] [--deck J]`",
        "One step of a round (ADR 0020; `scripts/turn.py`), for every round shape: short questions, a "
        "one-step or unfolding case, both, and `case_first`. Reads the round's **phase** from the work "
        "folder (`start`, `writing`, `asked`, `questions` (case_first: the short questions to send after "
        "Stage 1), `case` (the case out, its answer awaited), `stage2` (Stage 2 to send), `final` (the final "
        "answers awaited), `marking`, `questions_feedback` (the questions' feedback, then the case), "
        "`feedback`, `saving`, `reflection`, `closing`, `closed`, `ended` (the learner ended the round before any "
        "item could be graded: nothing is recorded); before a round, `late_reflection`, `late_closing`, "
        "`late_closed`: below), whatever started it: the older commands included, the "
        "first message counted as out once `sent` stamped it or the learner answered it. With `--store` it "
        "starts the round (`start`, with its one-off options: `--mcqs`, `--focused`, `--domain`, `--case`, "
        "`--no-case`, `--no-prepared` and the rest; `--resume` when the learner says a round stopped before its "
        "end, a usage limit or a closed chat: `say` opens with one line, read from the store: the last round saved "
        "(in full, or without its reflection) and whether a round after it comes back with the same prepared "
        "questions or as a new round, `store.md` §6; a last round saved without its reflection: `open` only, and "
        "`say` offers that reflection in one line sent alone (phase `late_reflection`, `next.decline`: a skip is "
        "`turn` with nothing given, nothing filed, and the round starts); the reflection is filed with `--label "
        "reflection` and closed by `turn` (`late_closing`, then `late_closed`: publish), and the next `turn` "
        "starts the round with the options given, its first `say` line that the reflection is saved, "
        "`store.md` §6); with `--label` it files the learner's message on standard input under "
        "that label, refused in one line (why, and the labels the phase takes) where the phase does not take "
        "it: `answer` (to the part the phase awaits), `notes`, `reflection`; `end-round` (the learner ends the "
        "round: filed as notes, an `end_round` stamp; with short questions answered the round is graded, saved and "
        "closed on them, the case set aside (unread, or left ungraded once seen), with none nothing is recorded); `dispute` (once a grade "
        "has gone out: filed as notes, `disputes.md` to read, and the reply, sent alone and given to `--sent`, "
        "filed after it; `turn` takes no step until it is); `set-score` (a score the learner sets or a gap "
        "they close, once a grade has gone out) and `topic-stop` (the learner's **Stop** of a topic, \"stop "
        'bringing it back"): filed as notes, `disputes.md` §1 or §2, done without arguing, an entry in the '
        "reflection form, which the reflection's turn reminds of; `card-request` (filed as notes; written once an item is graded, then checked as `request-card` "
        "checks it at the next `turn`, with a checker for its verdict); with `--sent` it files the text just "
        "sent (on standard input): the first message and the "
        "questions after Stage 1 are checked to hold the text as presented, the questions' feedback is "
        "written as `W/feedback_questions.md` without the case that follows it, Stage 2 as `W/stage2.md`, "
        "the final feedback as `W/feedback.md`, and the time each went out is noted (`sent`); with neither "
        "it takes the step the phase waits for (`present`, `draft`, `save`, `close`, each as its own command "
        "would, steps noted alike). Prints `phase`, `filed` and `next`: `read` (references whose trigger the "
        "engine knows), `open` (work files whose part is answered), `say`, `present` (exactly as "
        "printed), `bank` and `add_if_not_ordered` (Stage 2: the results bank, never a key), `send`, `attach` (files that go with the message `send` describes, never to the store: "
        "the close's Anki file), `mark` (the form and what to fill), `write`, `verify`, `fix` (a gap in the "
        "form, a refused draft, a save's warnings), `helpers` (role, model, brief, `after` for one that waits on another), `publish` (`files`, "
        "`store`, `run` for a folder), `result` (the step's own output, once its part is answered), "
        "`keep`, `end` (the turn's last line), `then` (`turn`, `turn --sent`, `wait` with `expect`: the "
        "labels the next message may carry, `done`). Before a part's answers are filed, nothing in `next` "
        "carries that part's content beyond the text presented; before the case's last answer nothing names "
        "its sealed file, kit or evidence file but a helper's brief.",
    ),
    (
        "`request-card --work W`",
        'A card the learner asks for in a round ("make a card for …", `requests.md` §4): checks '
        "`W/requested_cards.md` as the lint checks a kit's cards (`standards_cards.md` rule 13), "
        "and that each names an item already graded (or `round`, with the topic of one among its "
        "tags; no tag the topic of an item not graded yet), and counts the verdicts in `W/evidence_requests.md` (`evidence_check.md` §8). Writes "
        "nothing. Prints `ok`, `cards`, `problems` (file, item id and card number only), `verdicts` "
        "(`verified`, `dropped`, `waiting`), `check` (the checker's list and output file), "
        "`released_at` (`save`, or `close` once the round is saved) and `deck` (a page store). A "
        "verified one is released with the round's cards and its tags; a fact already among the "
        "round's cards is released once. A fact key the learner already has a card for (`card_facts`, or a "
        "card to rewrite, the plan's `cards_rewrite`) is refused unless the card is marked `update: yes`, as "
        "in a kit (#105). With flashcards off it stops: no card is written or released.",
    ),
    (
        "`save --work W [--deck J]`",
        "First save after the final feedback: the round is recorded in the ledger from the grading "
        "form as filled in (`W/round.json`, §2; a blank score stops it, nothing recorded), the session "
        "document is written (part A assembled in the order of the round from the sealed `present` "
        "blocks, Stage 2 as sent, the answers, the questions' feedback and the final feedback), with"
        " the page file (§7) and an emptied `data/prepared.json`. Everything is found by its fixed "
        "name (§6.1); the page settings given at the start are applied so the mix is kept in the "
        "ledger. Prints per-topic next due, warnings, `errata_to_log`, and `files`. If the learner's"
        " `index.html` is older than the skill's template, the new one joins the publish set "
        "(`page_upgraded`). Run again in the same job, it undoes the round and records it again "
        "(§3.1), so it gives the same result (a settings change made earlier in the same job is "
        "kept). Records the time measured so far (`minutes`, `timing`; §6.2) and, when a draft was "
        "made, which of its prepared blocks reached the feedback as sent as prepared, changed or not "
        "at all (`prepared_feedback`: in the session document only, `session_log.md` §2; counts in the "
        "output). The cards of the items graded leave the kits for the session document (`cards`, "
        "`standards_cards.md` rule 13; §2) only when the checker verified them (a `verified` line in "
        "the part's evidence file, `evidence_check.md` §8; its source and date go on the card); a card "
        "dropped by the check, or without a verdict, is never released, and a card of an item never "
        "reached (a stop) stays sealed. Prints counts only: `cards` (`released`, `sealed`, `dropped`, "
        "`unchecked`; `repeated`, `updated` when any; `requested`: the learner's requested cards among those "
        "released, when there were any; `deck`: a page store, whose close sends them to the "
        "flashcard deck). A card whose fact key the learner already has (ledger `card_facts`, §1) is "
        "released only when marked `update: yes`, and a second card on a fact key already released in the "
        "round is left out (the first kept; counted in `repeated`); `save` keeps the fact keys it released in `card_facts` "
        "(run again, it takes its round out first), which the plan gives the author. A rewrite of a "
        "suspended card (`<!-- card: rewrite -->`, the plan's `cards_rewrite`, `deck.md` §5) is such an "
        "update, released whatever was graded. A page store "
        "keeps the round as owed to the deck (ledger `deck.owed`, §1) until a close sends it; `deck_owed` "
        "names earlier rounds still owed (a close that never ran), whose session files the close needs in "
        "the store copy (`deck.md`). Each released card citing a guideline (`guideline`, rule 13) goes into "
        "the ledger's index `cards.cites` (§1, issue #108); a card released as an update (a rewrite too) "
        "ends its suspension for a changed source (its `deck.rewrite` entry). `deck_suspend`: a "
        "page store with a deck, how many suspensions (or their ends), and answers to the learner's card "
        "suggestions, the deck has not been sent yet; the close then has a deck step even without cards. "
        "With `--deck J` (as for `close`; a page store) `save` sends them itself: it writes the deck's files "
        "and reads its summary back as the close does, and prints `deck` (`files` to publish, `cards`, `due`, "
        "`as_of`, the feedback counts); the round is then not owed, so its cards reach the deck even if the "
        "reflection never comes.",
    ),
    (
        "`close --work W [--reflection J] [--session ID] [--deck J]`",
        "Second save: the reflection is applied and part B goes into the session document, with the "
        "page file. It continues from the current ledger: the one `save` wrote in this job, or, for "
        "a reflection given at a later session, the ledger as read; the session document then comes "
        "from the store copy (`data/sessions/<id>.json`), and the command stops if it was not read. "
        "The reflection JSON is `W/reflection.json` (the reflection form as filled in, §3) unless "
        "given inline. Can be run again after a "
        "correction to `B.md` or to the reflection (§3.1), until `override` changes the round. "
        "Completes the round's measured time (the reading of the final feedback, up to the "
        "reflection) and prints `time_hint` once five rounds are timed (§6.2): one line of the "
        "closing message. When the session document holds released cards, writes them as an "
        "Anki-importable file, `W/anki/clinical-cme-cards-<id>.txt`, and prints `cards` (`count`, `from_gap`, `anki`: "
        "its path; `deliver`: the delivery step, `attach` (the file), `to` (the close message), `deck` (a "
        "page store's deck comes first, the file attached as well) and `step` in words: the work folder is "
        "not the learner's, so the file reaches them only attached). A page store also sends them to the "
        'flashcard deck (`deck.md`): `--deck J` is `{"url": <the deck\'s link>, "summary": <its '
        "`deck/summary` document as read, or null>}`; it writes `W/deck/` (the deck page, "
        "unless the summary's `version` is DECK_VERSION or newer, "
        "`cards/index.json`, `cards/<id>.json`), keeps the link, the rounds sent and the due snapshot "
        "in the ledger (`deck`, §1) for the page file (§7), and prints `deck` (`title`, `url`, `create`: "
        "no deck known yet, `cards`, `due`, `as_of`, `files`: to publish to the deck). Run again, it "
        "lists the round once and writes the same files. It also sends the cards of earlier rounds still "
        "owed (`deck_owed` of `save`) whose session file this job has (publish set or store copy; then "
        "`deck.rounds` lists every round sent); one not read stays owed and is named in `deck.owed`. "
        "Without cards to send, `--deck` updates the snapshot only. With the summary it also feeds the "
        "reviews back (`deck.md` §5): a struggling card (STRUGGLING_LAPSES lapses) opens a candidate gap "
        "on its topic, suspended cards go on the list the next plan gives as `cards_rewrite`, and the page "
        "file gets the struggling count and recall by topic; prints counts only (`deck.struggling`, "
        "`deck.gaps_opened`, `deck.to_rewrite`, `deck.flagged_new`: cards flagged wrong since the last "
        "close that read the summary). A folder store gets the Anki file alone. "
        "A requested card (`request-card`) asked for, or verified, after `save` joins the round's cards here "
        "(`cards.requested`, `cards.requested_now`: added by this close), and its fact key the ledger's "
        "`card_facts`. "
        "When the cards suspended for a changed source (ledger `deck.rewrite`, reason `source_changed`, issue #108) differ from "
        "the list last sent (`deck.suspended`), or whenever it writes files and some are suspended, it writes "
        "`W/deck/cards/suspended.json` (`{schema, cards: [{id, fact, session, reason}]}`), which the deck "
        "page applies, and prints `deck.suspended` (how many). In testing mode with flashcards on it prints "
        "`testing_cards` (`released`, `flagged_since_last`, `ask`: the close message asks the cards question; "
        "`requests.md` §2).",
    ),
    (
        "`override --work W [--scores J] [--close-gaps J] [--stops J] [--session ID]`",
        "After the close: a score the learner sets themselves, a gap closed at the learner's request"
        " and a stop with its position note (the entries of `learner_scores`, `learner_closed_gaps` "
        "and `learner_stops`, §3). Writes the ledger, the session document (`learner_changes`, a "
        '"Set by the learner" addendum) and the page file into the publish set. Refused while the '
        "round is unreflected (use the reflection JSON) and, for scores, for a round from before the"
        " last review.",
    ),
    (
        "`addendum --work W --md ADD.md [--session ID]`",
        "Append later discussion to a session document (default: the last session; the document "
        "comes from the publish set or the store copy).",
    ),
    (
        "`prepare --work W [--if-needed] [--allow-unreflected]`",
        "Plan the next round (as of tomorrow) from the current ledger, into `W/next/plan.json`. "
        'Prints counts only, or `"prepare": false` with the reason (setting off, reflection pending,'
        " or — with `--if-needed` — a usable round is already prepared in the store). `--allow-"
        "unreflected` plans although the last session has no reflection yet (the scheduled task uses"
        " it). A paragraph the learner wrote on the page (in the `--prefs` given to `open`) is "
        "written to the ledger first, into the publish set, and reported as `page_settings_applied` "
        "with the `files` (§7.1); a round prepared for the old words does not count as usable. With "
        "guideline tags in the blueprint (issue #90, ADR 0011) it reads the check records, per tag the "
        "newer of the learner's (`data/guidelines.json`) and the shipped central record for their "
        "region (`templates/guideline_checks.json`, issue #91, ADR 0013), puts the guideline that "
        "superseded a tag in its place in the plan's decision points (`subtopic.guidelines` says what "
        "the record holds) and lists the tags to check now, in lists of at most 40, one checker each: "
        "with the round (`W/next/tag_checks_<n>.md` → `tag_results_<n>.md`), the tags of the items' "
        "decision points not checked within 90 days and the rolling sweep (ceil(N/12) of the swept tags "
        "not checked within 90 days, never-checked first, then the oldest); when a progress review falls "
        "due within the gap between rounds (at least 7 days), the items' tags with the round and every "
        "other swept tag not checked within 30 days apart (`W/next/review_checks_<n>.md` → "
        "`review_results_<n>.md`), filed with `tag-checks --results` after the round is stashed. The "
        "swept tags (`config.guideline_sweeps`): `custom`, the default, those the central records do "
        "not cover; `all`; `off`, none. Prints `tag_checks` (`count`, `kind`: rolling or review, "
        "`checkers` and `review_checkers`: `list` and `results` paths, `review_count`, `sweeps`, "
        "`central`: the set read; `skipped` when the store holds records this job did not read: the "
        "central records then still overlay the plan). The plan's `cards_rewrite` (the cards to write "
        "again, at most 6; `deck.md` §5, §6) also takes, first, the cards set aside for a changed source "
        "(issue #108: those the ledger holds suspended, and those the records read now say rest on a "
        "guideline that moved on; the oldest round first, each with the tag cited and the one cited "
        "`now`, what the record says, topic and tags); `cards_rewrite` is printed (`count`, `waiting`: "
        "those left for a later round). A plan `start` makes takes the ledger's, without reading the records.",
    ),
    (
        "`finish-prepare --work W [--revised] [--no-evidence]`",
        "After the checkers: finish preparing the round planned in `W/next/plan.json` and drafted in"
        " `W/next`. First lints it against the rulebook (`standards_lint.md`). **Blocking**: "
        "the key headers of the sealed files against the plan, as `keys --plan` checks them, and the"
        " kits and their sections (rule 8); a problem is an error (exit 2, nothing stashed) that "
        "lists every one by file, key, field or section, whatever the evidence says and also with "
        "`--no-evidence` or `--revised`. **Judgement calls** (an abbreviation that looks undefined, "
        "rule 5; time anchors that look mixed, rule 6): counted in `lint` (`abbreviations`, "
        "`time_anchors`, `where` by file, `details`: the path of `W/next/lint.md`, where the "
        "findings are written for the author and never printed). Then reads the last two lines of "
        "each evidence file (`Checked: <date>, <n> claims, <n> not verified` and `Keys contradicted:"
        " <n>`, `evidence_check.md` §4) for every sealed part the round has, and prints counts and "
        "file names only: `evidence` (keys contradicted per file), `contradicted` (the total), "
        '`not_verified` (per file: `claims`, `not_verified`, and `untried`, the "not verified" '
        "blocks without a `Tried:` line; `not_verified` is the larger of the line's number and the "
        "blocks so marked), `not_verified_total`, `claims_total`, `recheck` (the evidence files that"
        " go back to their checker: more than a third of the file's claims not verified, or any "
        "`untried`; also a part whose cards are not settled, see `cards`), `revise` and `stashed`. With "
        "cards in a part's kit (rule 13), `cards` per evidence file: `cards`, `verified`, `dropped`, "
        "`missing` (no verdict line, `evidence_check.md` §8), `out_of_form`, `untried` (dropped without "
        "a `tried:` part) and `unreached` (dropped for any reason but a contradiction); any of the "
        "first three, or more than a third `unreached`, sends that file back to its checker once; a "
        "card not verified then is never released (a warning, counts only). Nothing contradicted, no judgement call and no file to "
        "recheck → the round is packed and joins the publish set as `data/prepared.json` (§8) in the"
        ' same command. Otherwise → `"stashed": false` and a `next` line: the checker retries the '
        'files in `recheck` once, then the author revises once (`"revise": true` when a key is '
        "contradicted or the lint made a judgement call; after a retry it also carries what was "
        "confirmed into the kits), and the command is run again with `--revised`, which stashes; "
        'what is still found is then listed under `warnings` ("accepted after one revision: …", '
        '"accepted after one retry: … n of m claims not verified"). An evidence file that is '
        "missing, empty or without either count line in that form (also one that counts no claims, "
        "or more not verified than claims) is an error (exit 2, nothing stashed), never a count of "
        "zero. `--no-evidence` is for a session that runs no checker: the round is stashed without "
        "evidence files, so the sources are checked at the session; the lint runs all the same. The "
        "first part's sealed file must be there; a missing case is a warning (it is then written at "
        "the next session). With tag lists from `prepare` for the round, it reads their checkers' `Tag:` "
        "lines (`W/next/tag_results_<n>.md`, `tag_check.md`) and prints `tag_checks` (counts by "
        "status; `items_changed`: tags of the items found changed or superseded, which sends the author "
        "back once, `revise`); when the round is stashed it files them as `tag-checks --results` does. "
        "Missing results hold nothing up: those tags come due again. The review sweep is not read here. "
        "With released cards citing a guideline (ledger `cards.cites`, issue #108), it then suspends every "
        "one whose guideline the records (the ones filed, or the store's read now, with the central "
        "records) say is superseded, or changed after the card was checked, and lifts a suspension whose "
        "finding was taken back (ledger `deck.rewrite`, reason `source_changed`; a content-neutral write); prints "
        "`cards_suspended` (`suspended`, `new`, `lifted`) when any is.",
    ),
    (
        "`backfill --work W [--read] [--lint]`",
        "Cards from past rounds, once per learner (#110, `backfill.md`). Selects the past items to write "
        "cards for from the ledger alone (never the prepared round or a plan): the items on an open gap "
        "(its topic, and its sub-topic where both name one, in rounds from the day it opened) and those of a "
        "**recurring decision** (one sub-topic, or one topic where the items name none, tested in 3 rounds "
        "or more), the 2 most recent per gap or decision, at most 20 items; not a basis question, an item "
        "of a round that released cards, or of a topic stopped or no longer in the blueprint. An item counts "
        "only when its round's session document holds its stem and its key (the part as presented and the "
        "feedback as sent, neither empty nor a summary); one without them is skipped. First it prints "
        "`ready` false and `read`, the session documents to read into the store copy; with `--read` "
        "(a document the store does not hold is skipped) it writes `W/backfill/plan.json` (for the author: "
        "the items, `card_caps`, `max_cards`: 40, Economy 20, `card_facts`) and the rounds' transcripts "
        "(`W/backfill/sources/`), and prints counts only (`items`, `rounds`, `skipped`). `backfill` false "
        "with `why`: `flashcards_off`, `done` (made already: it adds nothing) or `nothing_eligible`. "
        "Writes nothing to the store. `--lint`: the author's check of `kit_backfill.md` (rule 13, as a "
        "round's cards: form, the item's topic among the tags, the caps, a fact key new to the learner "
        "and once in the kit, no `update`); names card numbers and item ids only; exit code 1 on a problem.",
    ),
    (
        "`finish-backfill --work W [--revised] [--deck J]`",
        "After the author and the checker: counts the verdicts of `evidence_backfill.md` (`evidence_check.md` "
        "§8) and, when a card has none in form or too many were dropped unreached, prints `recheck` and "
        "releases nothing (the checker once more, then `--revised`). Otherwise releases the cards the checker "
        "verified, under the caps of the usage mode in force and the fact-key rules of a round (a card "
        "malformed, over a cap or on a fact the learner has is left out, with a warning; of two cards on one "
        "fact key the first is kept): their fact keys join `card_facts` (round `backfill`), the ledger keeps "
        "`card_backfill` (never run again; another job applied again on it is refused), the Anki file "
        "`W/anki/clinical-cme-cards-backfill.txt` is written, and a page store's deck gets them as "
        "`cards/backfill.json` (`--deck` as for `close`; `deck.files` to publish), each marked `backfill` so "
        "the deck queues them behind the rounds' new cards; no gap mark. The prepared round is kept. Run "
        "again in the same job, it gives the same result. Prints counts only (`cards`: `released`, "
        "`dropped`, `unchecked`, `repeated`, `left_out`).",
    ),
    (
        "`tag-checks --work W [--list DIR [--due review\\|rolling]] [--results F …] [--sweep N]`",
        "The guideline tags' check records (`data/guidelines.json`, issue #90, read with the shipped "
        "central records, issue #91). Alone: what they say of the blueprint's tags (`tags`, "
        "`never_checked`, `checked_within_30_days`, `not_checked_90_days`, `review_sweep_due` (of the "
        "swept tags), `sweeps`, `swept`, `central` (`set`, `covered`, `updated`), `by_status`, the "
        "`superseded`, `changed` and `uncertain` tags by name, `sweep`, `rolling_quota`, and "
        "`teaching_to_recheck`: per tag found "
        "changed or superseded, the rounds held before that finding on a sub-topic citing it, with their "
        "teaching points not checked since, for the review's guideline-change check); writes nothing. "
        "`--list DIR`: the tags due written into `DIR` in lists of at most 40 (`tag_checks_<n>.md`, one "
        "checker each, results to `tag_results_<n>.md`; `--due review`, the default: every swept tag not "
        "checked within 30 days; `rolling`: the rolling sweep); prints `count` and `checkers`. `--results "
        "F` (once per file): the checkers' `Tag: <tag> | <status> | <superseded_by> | <source> | <note>` "
        "lines filed, each checked on the job's date; a superseded tag's successor gets a record of its "
        "own; a tag found changed or superseded keeps the day of that finding (`since`); no erratum is "
        "written. `--sweep N`: the rolling sweep's share, 1/N, N from 12 to 16. Either writes the records "
        "and the ledger (`guidelines_gen`; the prepared round stays) into the publish set. Refused when "
        "the store holds records this job did not read. `--results` also suspends the cards citing a "
        "guideline that moved on, as `finish-prepare` does (`cards_suspended`, issue #108).",
    ),
    (
        "`keys DIR\\|SEALED… [--plan PLAN]`",
        "The author's check before finishing: the key headers and rubric blocks of sealed files "
        "(`standards.md` rule 9) and, for a folder, the kits' sections (rule 8; a kit not written yet is not a problem "
        "here). Prints the key ids each file has and `problems`, naming file, key, field and section"
        " only, never a topic or a value; with `--plan`, also whether the number of headers of each "
        "type matches the plan's counts. `review` lists the lint's judgement calls as counts per "
        "file; the findings go to `lint.md` in the folder (`details`). Exit code 1 when there is a "
        "problem; `review` alone does not fail it.",
    ),
    (
        "`publish --work W [--to DIR]`",
        "Publish the job's publish set through its store's adapter. A folder store (or `--to DIR`, "
        "for a new learner's first files): the engine writes every file into the folder at its store "
        "path, in write order (the ledger last), after checking that the folder's ledger is the one "
        "the job read there or its last write left; if another device saved first it applies the job "
        "again on the folder as it is now (as `open --reread` does) and writes then (`rebased`, with "
        "its `say`); refused a second time, it stops with nothing more written. Prints `written` and "
        "`gen`. A page store: prints the publish set to carry (`files`, `version`) and writes nothing.",
    ),
    (
        "`verify --work W --store CHECK`",
        "Testing mode: compare the publish set with the store read again into `CHECK`; the result is"
        " also written to `W/verify.json`.",
    ),
    (
        "`testing-note --work W --feedback J`",
        "Testing mode: the learner's quick feedback and `W/verify.json`, as `data/testing/<id>.json`"
        " for this job's round, with `cards_check` (the close's `testing_cards`: cards released, "
        "flagged since the last close; null without it).",
    ),
    (
        "`stats --work W`",
        "Review figures: period, previous period, all time; gaps, calibration, teaching points "
        "unchecked, blind spots; `timing` (medians of the last timed rounds: minutes, answering, "
        "waiting, reading; the pace; the hint); `positions`, the notes in force with their topic's "
        "`label` and the day each `lapses`; `guidelines`, what the guideline tags' check records say "
        "(as `tag-checks` alone prints it). Writes nothing.",
    ),
    (
        "`review --work W --review REVIEW.json`",
        'Record a review; closes the period. Its `positions` (`{"keep": [ids], "drop": [ids]}`) '
        "confirm or end position notes; lapsed notes leave the ledger.",
    ),
    (
        "`review-doc --work W --md REPORT.md [--headline H] [--date D] [--title T]`",
        "A review report as `data/reviews/<date>.json`, listed in the page file.",
    ),
    (
        "`position --work W [--drop ID \\| --reopened ID]`",
        "The learner's position notes (§1). Alone: the notes in force (`id`, `point`, `text`, `set`,"
        " `topic`, `lapses`), writing nothing. `--drop`: the learner takes one back. `--reopened`: "
        "the examiner raised a changed guideline on it once more (`standards_positions.md` rule 12); refused "
        "the second time. The ledger and the page file go into the publish set; the prepared round "
        "is kept.",
    ),
    ("`snooze --work W [--days 7]`", "Postpone a due review. Keeps the prepared round."),
    (
        "`settings --work W [--config J] [--profile J] [--blueprint FILE]`",
        "Change settings: the changed ledger, the page file and the page if it is out of date go "
        "into the publish set, with an emptied `data/prepared.json` when the change can alter a "
        "round; `prepared` says whether the prepared round was kept and why (§8). A change to "
        "`mcqs`, `focused` or `case` is checked (at least one item) and supersedes any older page "
        "setting; a refused change writes nothing. Prints `round`: the mix in force in words, its "
        '`estimated_minutes`, and once rounds are timed `basis` ("based on your last N rounds") and '
        '`time_hint` (§6.2). `--profile \'{"journey": "…"}\'` or `\'{"aim": "…"}\'` stores a new '
        "paragraph in the learner's words, dates it and clears its label unless the same change "
        'gives one; `\'{"journey_label": "…", "aim_tags": […]}\'` sets the display labels (from their '
        "fixed lists, §1) and keeps the prepared round. With a paragraph or a label in the change it"
        " prints `profile` (the two paragraphs and their labels), and `labels_needed` while a label "
        "is still to derive.",
    ),
    (
        "`theme --work W [--set DOMAIN \\| --another]`",
        "The learner changes the theme of the block (§4.1): `--set` a domain by id or name, "
        "`--another` the next proposal. Prints `block`, `was`, `say` and, like `settings`, the "
        "`files` to publish. Alone: the block, the proposal and the domains to choose from; writes "
        "nothing.",
    ),
    (
        "`apply-mapping --work W --mapping FILE [--check]`",
        "Move a ledger with history onto a two-level blueprint, once (§9): the mapping file (JSON, or "
        "a markdown table) says which sub-topic each past item tested, where each open gap goes and "
        "which retired topics fold into another. Items keep their scores and the topic they were "
        "recorded under (`recorded_under`); a topic keeps its due date; gaps landing on one topic "
        "are merged. Set the two-level blueprint with `settings --blueprint` first. Refused while a "
        "round awaits its reflection, and for a mapping already applied. Prints what moved (`items`, "
        "`gaps`, `merged`, `retired`, `new_records`), the rounds that can no longer be applied again "
        "(`frozen`), topic records left outside the blueprint or on a retired topic "
        "(`not_in_blueprint`) and, like `settings`, "
        "the `files` to publish. `--check`: the same, written nowhere.",
    ),
    (
        "`blueprint-export --work W --out DIR`",
        "The ledger's blueprint as files to contribute to the repo's `blueprints/` (a specialty drafted at "
        "setup): `DIR/<specialty>.json` and a note `DIR/<specialty>.md` (what it is for, its areas, how to "
        "send it). Nothing of the learner goes into them; nothing is written to the store. Prints the "
        "`files` and `send_to`.",
    ),
    (
        "`init --work W --profile J --config J --blueprint FILE [--start-over]`",
        "Setup: the first ledger, its page file and the page, into the publish set. Prints `round` "
        "(the mix in words and its `estimated_minutes`) to confirm the mix with, and `labels_needed`"
        " when a paragraph came without its label. A profile given in the old fields (`role`, "
        "`goals`, `notes`) is folded into the paragraphs (§1). `W` needs no store yet. In a work "
        "folder opened on a store that already holds a ledger it stops unless `--start-over` is "
        "given.",
    ),
)
MAINTENANCE_COMMANDS = (
    (
        "`import EXPORT.json --out-dir D`",
        "A page export into the file layout (`store.md` §6, a damaged ledger).",
    ),
    (
        "`rebuild-page ROOT`",
        "Rebuild `ROOT/data/page.json` (§7) from the session and review files and the ledger of a "
        "folder in the store's layout; `reindex` is its old name and still works.",
    ),
    (
        "`validate STATE` (or `validate --work W`)",
        "Check the ledger, as the load step reads it, against its declared shape (top-level fields, settings,"
        " profile) and its own references; `upgrades` names the upgrade steps the stored ledger still needs.",
    ),
)
WORK_FILES = (
    (
        "`work.json`",
        "`open`, `start`: the store copy and the documents found in it (`found`), the store's kind, "
        "the ledger as read (`read`: its `gen`, `sha`, settings), the store version, the session ID, "
        "the page settings, the job's date (`started`: the learner's date, fixed for the job); "
        "`save`, `close`: the round each recorded (`saved`, `closed`), so that either can be run "
        "again in this job; every command that writes: itself, as one of the job's `steps` (a rebase"
        " runs them again), with the job's id (`job`) that makes its token; `publish` to a folder: "
        "the ledger it wrote (`wrote`); `turn --store`: the last saved round's reflection offered before the "
        "round, with the round's options, until the round starts (`late_reflection`)",
        "every command",
    ),
    (
        "`ledger_read.json`",
        "`open`, `start` on a folder store: the ledger as read, so that another device writing to the "
        "folder meanwhile changes nothing of the job until `publish` checks the folder",
        "the commands that follow, while the publish set holds no ledger",
    ),
    ("`plan.json`", "`start`", "whoever writes the items"),
    (
        "`sealed_questions.md`, `sealed_case.md`, `kit_*.md`, `evidence_*.md`",
        "the author and the checker, or `start` from a prepared round",
        "`present`, the examiner once a part is answered, `save` (the `present` blocks; the cards of "
        "the items graded, from the kits, released only with the checker's `verified` line in the "
        "evidence file)",
    ),
    (
        "`requested_cards.md`, `evidence_requests.md`",
        "the examiner: the cards the learner asked for in the round (`requests.md` §4); the checker, "
        "or the examiner without helpers: their verdicts (`evidence_check.md` §8)",
        "`request-card`, `save` and `close` (released with the round's cards when verified)",
    ),
    (
        "`answers.md`",
        "`answer`, one block per part (`<!-- answers: questions -->` … `<!-- /answers -->`)",
        "`save` (questions, case, final, notes), `close` (reflection)",
    ),
    (
        "`feedback_questions.md`, `stage2.md`, `feedback.md`",
        "the examiner: each message exactly as sent (`turn --sent`: `feedback.md`, as given)",
        "`save`",
    ),
    (
        "`draft_questions.md`, `draft.md`",
        "`draft`: the feedback's prepared text chosen by the marks, with the live parts to write",
        "the examiner; `save` (which blocks were used as prepared, changed or left out)",
    ),
    (
        "`round.json` (§2)",
        "`answer`: the grading form, one entry per key id, once a part's answers are in; the examiner "
        "fills it in",
        "`save`",
    ),
    (
        "`record.json` (§2), `A.md`",
        "`save`: the round record, built from the key headers and `round.json`; part A as assembled",
        "the simulation's checks; anyone who wants to see what was recorded",
    ),
    (
        "`reflection.json` (§3), `B.md` (`session_log.md` §3)",
        "`answer --part reflection`: the reflection form, which the examiner fills in; `B.md`: the "
        "examiner",
        "`close`",
    ),
    (
        "`next/`",
        "`prepare` (`plan.json`; `tag_checks_<n>.md` and `review_checks_<n>.md`, the guideline tags to "
        "check), the author and the checkers (the next round's files; `tag_results_<n>.md`, "
        "`review_results_<n>.md`, the tags' results), `finish-prepare` (`lint.md`: what the lint found, "
        "for the author)",
        "`finish-prepare` (`tag_results_<n>.md`), `tag-checks --results` (`review_results_<n>.md`); the "
        "author for `lint.md` and the tag results; a tag checker for its list",
    ),
    (
        "`publish/`",
        "every command that writes: the newest version of each store file this job changed, at its "
        "store path",
        "the commands that follow (the current ledger is `publish/data/state.json`), `verify`, "
        "whoever publishes",
    ),
    (
        "`publish.json`",
        'every command that writes: `{"version": <store version read>, "files": [{"as", "path"}, '
        "…]}`, in write order",
        "whoever publishes",
    ),
    ("`verify.json`", "`verify`", "`testing-note`"),
    (
        "`times.json`",
        "`start`, `present`, `answer`, `sent`, `save`, `close`: when each step of the round happened"
        " (§6.2); `turn` through them, and `end_round` when the learner ended the round (`turn --label end-round`)",
        "`save`, `close`",
    ),
    (
        "`anki/`",
        "`close`: the round's released cards as an Anki-importable file, `clinical-cme-cards-<id>.txt` "
        "(tab-separated, Cloze note type); `finish-backfill`: `clinical-cme-cards-backfill.txt`",
        "the learner, offered at the close",
    ),
    (
        "`deck/`",
        "`close` and `finish-backfill`, page store: the files for the flashcard deck artifact, `index.html` (the deck page, with the Anki header filled in; "
        "only when the deck's is older or not known), `cards/index.json` (the rounds sent), `cards/<id>.json` (the round's cards with their deck ids) "
        "and `cards/suspended.json` (the cards set aside for a changed source, issue #108)",
        "the assistant, published to the deck (`deck.md`)",
    ),
    (
        "`backfill/`",
        "`backfill`: `plan.json` (the items, for the author) and `sources/<id>.md` (each round's transcript); "
        "the author: `kit_backfill.md`; the checker: `evidence_backfill.md`",
        "`backfill --lint`, `finish-backfill`; the author and the checker (never the assistant)",
    ),
    (
        "`close_from.json`",
        "`close`: the round as it stood before its reflection, and its entry as `close` left it, so "
        "that `close` can be run again (§3.1)",
        "`close`",
    ),
    (
        "`kept/`",
        "a rebase: the job's log documents (`data/sessions/…`) as the store holds them: as first read, "
        "then as the last of the job's steps the fresh ledger lists left them",
        "the commands of the rebase, which reads only the top-level files of the store again",
    ),
    (
        "`steps/`",
        "every command that writes: a file named in its options, as it was given (`<n>-<name>`), and "
        "the log documents of the publish set as the step left it (`<n>/`); a log document read from "
        "the store, and the guideline tags' records, as first read (`0/`)",
        "a rebase",
    ),
    (
        "`earlier/<n>/`",
        "`open`, `start`: the files of an earlier job in the same folder, set aside",
        "nobody",
    ),
)
# ---------------------------------------------------------------- the lint of a written round
#
# The rulebook (references/standards.md) holds the rules for writing items. What can be checked
# mechanically is checked here, by `finish-prepare` (a round prepared ahead) and by `keys` (the
# author's own check), in two categories:
#
#   blocking   definite problems: a malformed key header (rule 9, check_key_headers) and a kit
#              or kit section that is missing (rule 8). Nothing is stashed.
#   review     judgement calls, found by heuristics: an abbreviation in the presented text that
#              is not spelled out at first use (rule 5) and time anchors that look mixed
#              (rule 6). The author revises once; what is still found is accepted with a warning.
#
# The lint prints file names, key ids, section names and counts only. What it found (the
# abbreviations, the phrases) names content, so it goes to lint.md beside the sealed files.

STANDARDS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "standards.md"
)
LINT_FILE = "lint.md"
KIT_FOR = {"sealed_questions.md": "kit_questions.md", "sealed_case.md": "kit_case.md"}
# Rule 8: the sections a kit must have, each under a Markdown heading that starts with the name.
# kit_questions.md has one heading per question ("## Q1") instead, and "Reading" only in a round
# without a case. Both kits end with "Listening" unless the learner turned listening off: one
# line per topic of the kit ("Q1 | points: …", written by the author), and under it the
# candidate episodes (found by the checker), one line each:
#   - <link> | <show> | <title> | <n> min | covers: … | matches: …
KIT_CASE_SECTIONS = (
    "Reveal",
    "Model answer",
    "Differential",
    "Briefing",
    "Pearls",
    "Reading",
)  # the rubric: in the key
KIT_READING = "Reading"
KIT_LISTENING = "Listening"
# Both kits also have "Figures" unless the learner turned figures off (ADR 0016; rule 8's Figures
# section in standards_kits.md): one line per visual finding that is a rubric element or the
# decisive datum of a short question, written by the author, and under it the figure the checker
# verified, or "none found":
#   case.2 | must show: <what the image must show>
#   - <http(s) link> | <source>[ (sign-in)] | look: <what to look at>
# or, alone, "none: <why>" when no finding qualifies. Its lint warns and never blocks.
KIT_FIGURES = "Figures"
FIGURE_SLOT_RE = re.compile(
    r"^[*_`]*(Q[1-9][0-9]?|case)(?:\.(\d+)|[ \t]+(decisive))[*_`]*[ \t]*(?:\||$)", re.I
)
FIGURE_FIELDS = 3
# The feedback's finished text sits in the kits as prepared blocks (rule 8; ADR 0009), one per
# part of an item's feedback and one per rubric element and mark:
#   <!-- block: Q1 model -->           the item's own text (BLOCK_ITEM_KINDS)
#   <!-- block: Q4.2 missed -->        the 2nd element of Q4's rubric block, marked missed
#   <!-- /block -->
# An item the plan gives an evidence depth beyond the first also has a `deeper` block.
BLOCK_RE = re.compile(
    r"<!--[ \t]*block:[ \t]*([A-Za-z0-9_]+?)(?:\.(\d+))?[ \t]+([A-Za-z]+)[ \t]*-->[ \t]*\n"
    r"(.*?)\n?[ \t]*<!--[ \t]*/block[ \t]*-->",
    re.S,
)
BLOCK_OPEN_RE = re.compile(r"<!--\s*block\b")
BLOCK_ITEM_KINDS = {
    "mcq": ("reveal", "model", "distractors", "hit", "missed"),
    "focused": ("reveal", "model", "decisive"),
    "case": ("reveal", "model", "differential", "pearls"),
}
BLOCK_DEEPER = "deeper"
KIT_DEEPER = BLOCK_DEEPER
# The Under the hood note (rule 8, standards_kits.md; ADR 0017): one per round, in the kit of the
# round's last part (kit_case.md when the round has a case), under "## Under the hood", as the
# block `<id> hood` (the key id of the item whose decision it serves), or a line "none: why".
KIT_HOOD = "Under the hood"
BLOCK_HOOD = "hood"
HOOD_MAX_WORDS = 150
HOOD_CLOSE = "How this changes what you do"
HOOD_MARKUP = " \t*_#>`"
KIT_QUESTION_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]*[*_`]*(Q[1-9][0-9]?)\b", re.I | re.M)
LISTEN_BULLET_RE = re.compile(r"^[ \t>]*(?:[-*+]|\d+[.)])?[ \t]*")
LISTEN_TOPIC_RE = re.compile(r"^[*_`]*(Q[1-9][0-9]?|case)[*_`]*[ \t]*(?:\||$)", re.I)
LISTEN_LENGTH_RE = re.compile(r"^(?:about[ \t]+|~[ \t]*)?(\d{1,3})[ \t]*min", re.I)
LISTEN_FIELDS = 6
HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]*(.+?)[ \t#:]*$", re.M)

# Rule 5: the abbreviations that need no spelling out are listed in the rulebook, between these
# two markers. That list is the only source: there is no copy of it here.
ABBREVIATIONS_RE = re.compile(
    r"<!--\s*common-abbreviations\s*-->(.*?)<!--\s*/common-abbreviations\s*-->", re.S
)
ABBREVIATION_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,6})s?(?![A-Za-z0-9])")
ROMAN_RE = re.compile(r"^[IVX]+$")

# Rule 6: phrases that count from now, and phrases that count from a numbered day.
_NUM = r"(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|few|several|couple of)"
_ORD = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)"
TIME_NOW_RE = re.compile(
    r"\b" + _NUM + r"\s+(?:minutes?|mins?|hours?|hrs?|days?|nights?|weeks?)\s+ago\b"
    r"|\bsince\s+(?:this\s+morning|yesterday|last\s+night|last\s+week)\b"
    r"|\b(?:this\s+morning|yesterday|last\s+night|earlier\s+today)\b",
    re.I,
)
TIME_DAY_RE = re.compile(
    r"\bday\s*\d+\b|\bday\s+(?:zero|one|two|three|four|five|six|seven|eight|nine|ten)\b"
    r"|\b(?:hospital|admission|post-?operative|post-?op|treatment|ICU)\s+day\b"
    r"|\b" + _ORD + r"\s+(?:hospital\s+|admission\s+|post-?operative\s+)?day\b|\bPOD\s*\d+\b",
    re.I,
)
QUESTION_START_RE = re.compile(r"(?m)^(?=[ \t>*_#]{0,6}(?:Question|Q)[ \t]*\d+)")


# Rule 11: words that belong to the skill's own machinery and never reach the learner.
INTERNAL_TERMS_RE = re.compile(
    r"\brule\s+\d+(?:\.\d+)?\b|\b[\w-]+\.(?:md|json|py)\b|\bcme\.py\b|\bkey[ -]headers?\b"
    r"|\bkits?\b|\bkit_(?:questions|case)\b|\bsealed(?:_\w+)?\b|\blint\b|\bresults bank\b"
    r"|\bverification list\b|\bpublish set\b|\bwork folder\b|\bthe (?:author|checker)\b"
    r"|\bbasis[ -]questions?\b",
    re.I,
)


def internal_terms(text):
    """The words of the skill's own machinery in a text meant for the learner (rule 11), in
    order of appearance, each once."""
    seen = []
    for m in INTERNAL_TERMS_RE.finditer(text or ""):
        w = m.group(0)
        if w.lower() not in [x.lower() for x in seen]:
            seen.append(w)
    return seen


def common_abbreviations(path=None):
    """The abbreviations the rulebook lists as needing no spelling out (rule 5), or None when the
    rulebook or its list cannot be read."""
    try:
        m = ABBREVIATIONS_RE.search(read_text(path or STANDARDS_FILE))
    except OSError:
        return None
    if not m:
        return None
    return {w for w in re.split(r"[\s,;]+", m.group(1).strip()) if w}


def kit_headings(text):
    return [h.strip().strip("*_`").strip().lower() for h in HEADING_RE.findall(text or "")]


def kit_section(text, name):
    """The body of the kit's first section whose heading starts with `name` (to the next
    heading), or None when there is no such heading."""
    heads = list(HEADING_RE.finditer(text or ""))
    for i, m in enumerate(heads):
        if m.group(1).strip().strip("*_`").strip().lower().startswith(name.lower()):
            return text[m.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)]
    return None


def listening_topics(text):
    """The "Listening" section of a kit, read: {topic id: {"entries": [[field, …]], "none": bool}}
    in the order written ("Q1", …, "case"), or None when the kit has no such section. A line
    that starts with a key id opens a topic; under it every line with a link or with fields is
    one candidate, and a line starting "none" says that fewer than three were kept on purpose."""
    body = kit_section(text, KIT_LISTENING)
    if body is None:
        return None
    topics, current = {}, None
    for line in body.splitlines():
        line = LISTEN_BULLET_RE.sub("", line, count=1).strip()
        if not line:
            continue
        m = LISTEN_TOPIC_RE.match(line)
        if m:
            kid = m.group(1)
            kid = "case" if kid.lower() == "case" else kid.upper()
            current = topics.setdefault(kid, {"entries": [], "none": False})
        elif current is None or line.lower().startswith("sources"):
            continue
        elif line.strip("*_`").lower().startswith("none"):
            current["none"] = True
        elif "|" in line or "spotify.com" in line:
            current["entries"].append([f.strip() for f in line.split("|")])
    return topics


def listening_entry_flaws(fields, avoid=()):
    """What is wrong with one candidate line, as words that name no content: [] when it has its
    six fields, a link to one Spotify episode, a length of 15 to 90 minutes and a show the
    learner does not avoid."""
    flaws = []
    if len(fields) != LISTEN_FIELDS or not all(fields):
        flaws.append("fields")
    link = fields[0].strip("<>") if fields else ""
    if not SPOTIFY_EPISODE_RE.match(link):
        flaws.append("link")
    m = LISTEN_LENGTH_RE.match(fields[3]) if len(fields) > 3 else None
    if not m or not LISTEN_MINUTES[0] <= int(m.group(1)) <= LISTEN_MINUTES[1]:
        flaws.append("length")
    if len(fields) > 1 and fields[1].strip("*_`").casefold() in [a.casefold() for a in avoid]:
        flaws.append("avoided show")
    return flaws


def listening_findings(files, plan=None):
    """Rule 8, the judgement call on the candidates the checker kept: per kit and topic, lines
    that are not a candidate in form (fields, link, length, an avoided show), fewer than three
    candidates with no "none" line, or more than three. Names files, key ids and counts only."""
    if plan is not None and plan.get("listening") is False:
        return []
    avoid = ((plan or {}).get("podcast_sources") or {}).get("avoid") or []
    found = []
    for kit in KIT_FOR.values():
        for kid, topic in (listening_topics(files.get(kit)) or {}).items():
            flaws = [f for e in topic["entries"] for f in listening_entry_flaws(e, avoid)]
            bad = sum(1 for e in topic["entries"] if listening_entry_flaws(e, avoid))
            n = len(topic["entries"])
            said = []
            if bad:
                said.append(
                    "%d of %d candidate%s malformed (%s)"
                    % (bad, n, "" if n == 1 else "s", ", ".join(sorted(set(flaws))))
                )
            if n - bad < LISTEN_CANDIDATES and not topic["none"]:
                said.append(
                    "%d usable candidate%s, %d wanted (or a line 'none: why')"
                    % (n - bad, "" if n - bad == 1 else "s", LISTEN_CANDIDATES)
                )
            if n > LISTEN_CANDIDATES:
                said.append("%d candidates, %d wanted" % (n, LISTEN_CANDIDATES))
            if said:
                found.append(
                    {
                        "rule": 8,
                        "file": kit,
                        "where": "Listening, %s" % kid,
                        "detail": "; ".join(said),
                    }
                )
    return found


def figure_section(text):
    """The "Figures" section of a kit, read: {"findings": [{"item", "element", "fields", "figures":
    [[field, …]], "none": bool}], "none": bool, "stray": n}, or None when the kit has no such
    section. A line that starts with a key id and an element (`case.2`, `Q1 decisive`) is one
    finding; under it a line with fields or a link is its figure, and "none found" says the
    checker found none; "none: why" before any finding says no finding qualifies."""
    body = kit_section(text, KIT_FIGURES)
    if body is None:
        return None
    out, current = {"findings": [], "none": False, "stray": 0}, None
    for line in body.splitlines():
        line = LISTEN_BULLET_RE.sub("", line, count=1).strip()
        if not line:
            continue
        m = FIGURE_SLOT_RE.match(line)
        if m:
            current = {
                "item": key_id(m.group(1)),
                "element": int(m.group(2)) if m.group(2) else "decisive",
                "fields": [f.strip() for f in line.split("|")[1:]],
                "figures": [],
                "none": False,
            }
            out["findings"].append(current)
        elif line.strip("*_`").lower().startswith("none"):
            if current is None:
                out["none"] = True
            else:
                current["none"] = True
        elif current is not None and ("|" in line or "://" in line):
            current["figures"].append([f.strip() for f in line.split("|")])
        elif "|" in line or "://" in line:
            out["stray"] += 1
    return out


def figure_line_flaws(fields):
    """What is wrong with one figure line the checker wrote, as words that name no content: []
    when it has its three fields, an http(s) link and a `look:` line."""
    flaws = []
    if len(fields) != FIGURE_FIELDS or not all(fields):
        flaws.append("fields")
    if not READING_LINK_RE.match(fields[0].strip("<>") if fields else ""):
        flaws.append("link")
    if len(fields) < 3 or not fields[2].lower().startswith("look:") or not fields[2][5:].strip():
        flaws.append("look")
    return flaws


def figure_findings(files, plan=None, candidates=False):
    """The Figures sections of the kits (ADR 0016), as warnings that never block: [{"file",
    "where", "detail", "by"}], `by` "author" for the finding lines (a missing section, a line out
    of form, an item or element the round does not have, more findings than the usage mode allows)
    and "checker" for the figures under them, looked at only once the checker has run
    (`candidates`). Names files, key ids, element numbers and counts only."""
    fig = (plan or {}).get("figures")
    if isinstance(fig, dict) and fig.get("on") is False or fig is False:
        return []
    cap = (fig or {}).get("prepared") if isinstance(fig, dict) else None
    found, total = [], 0
    for sealed, kit in KIT_FOR.items():
        if sealed not in files or kit not in files or not present_blocks(files[sealed]):
            continue
        headers = {
            k: h
            for k, h in parse_key_headers(files[sealed], sealed)[0].items()
            if (k == "case") == (kit == "kit_case.md")
        }
        rubrics = parse_rubrics(files[sealed], sealed)[0]
        sec = figure_section(files[kit])
        if sec is None:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "no '## Figures' section (one line per visual finding, or 'none: why')",
                }
            )
            continue
        if not sec["findings"] and not sec["none"]:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "no finding line and no 'none: why' line",
                }
            )
        if sec["stray"]:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "%d line%s under no finding"
                    % (sec["stray"], "" if sec["stray"] == 1 else "s"),
                }
            )
        total += len(sec["findings"])
        for f in sec["findings"]:
            el = f["element"]
            where = "Figures, %s" % (
                "%s decisive" % f["item"] if el == "decisive" else "%s.%d" % (f["item"], el)
            )
            said = []
            if f["item"] not in headers:
                said.append("item (a key of this kit: %s)" % ", ".join(headers))
            elif el == "decisive" and headers[f["item"]].get("type") == "case":
                said.append("element (the case's figures go with a rubric element: case.<n>)")
            elif el != "decisive" and not 1 <= el <= len(rubrics.get(f["item"]) or []):
                said.append("element (its rubric has %d)" % len(rubrics.get(f["item"]) or []))
            if (
                len(f["fields"]) != 1
                or not f["fields"][0].lower().startswith("must show:")
                or not f["fields"][0][10:].strip()
            ):
                said.append("fields ('<item>.<n> | must show: …')")
            if said:
                found.append(
                    {"file": kit, "where": where, "by": "author", "detail": "; ".join(said)}
                )
            if not candidates:
                continue
            bad = [x for line in f["figures"] for x in figure_line_flaws(line)]
            said = []
            if bad:
                said.append("figure line malformed (%s)" % ", ".join(sorted(set(bad))))
            if len(f["figures"]) > 1:
                said.append("%d figures, one wanted" % len(f["figures"]))
            if not f["figures"] and not f["none"]:
                said.append("no figure and no 'none found' line")
            if said:
                found.append(
                    {"file": kit, "where": where, "by": "checker", "detail": "; ".join(said)}
                )
    if cap is not None and total > cap:
        found.append(
            {
                "file": "kit_questions.md" if "kit_questions.md" in files else "kit_case.md",
                "where": "Figures",
                "by": "author",
                "detail": "%d findings in the round, at most %d with this usage" % (total, cap),
            }
        )
    return found


def question_sections(text):
    """{key id: the kit's text for that question}, from its heading to the next question's."""
    heads = list(KIT_QUESTION_HEADING_RE.finditer(text or ""))
    return {
        m.group(1).upper(): text[
            m.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)
        ]
        for i, m in enumerate(heads)
    }


def deep_topics(plan):
    """The topics the plan gives an evidence depth beyond the first."""
    deep = {
        c.get("topic")
        for c in (plan or {}).get("items") or []
        if (c.get("depth") or {}).get("level", 1) > 1
    }
    deep.discard(None)
    return deep


def block_id(kid, n, kind):
    """A prepared block's id as the draft and the log write it: "Q1 model", "Q4.2 missed"."""
    return "%s%s %s" % (kid, ".%d" % n if n else "", kind)


def parse_blocks(text, where="kit"):
    """The prepared blocks of a kit (or a draft): ({block id: text}, [problems]), in the order
    written. The problems name the file and the block id, never its text."""
    blocks, problems = {}, []
    found = BLOCK_RE.findall(text or "")
    if len(BLOCK_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a prepared block is not closed, or its first line is not '<!-- block: Q1 model -->' "
            "(close each with '<!-- /block -->')" % where
        )
    for raw_id, n, kind, body in found:
        bid = block_id(key_id(raw_id), int(n) if n else None, kind.lower())
        if bid in blocks:
            problems.append("%s: two prepared blocks '%s'" % (where, bid))
            continue
        blocks[bid] = body.strip()
    return blocks, problems


def required_blocks(kid, typ, rubric, deep=False):
    """The block ids rule 8 asks of the item `kid`: its own kinds, one per rubric element and mark
    (a focused question and the case), and `deeper` when the plan gives it a depth."""
    want = [block_id(kid, None, k) for k in BLOCK_ITEM_KINDS.get(typ, ())]
    if typ in RUBRIC_TYPES:
        want += [block_id(kid, n, m) for n in range(1, len(rubric or []) + 1) for m in RUBRIC_MARKS]
    if deep:
        want.append(block_id(kid, None, BLOCK_DEEPER))
    return want


def block_problems(sealed, kit, sealed_text, kit_text, plan):
    """Rule 8, the prepared blocks: every block the items of `sealed` need is in `kit`, with text,
    and no block names a key, an element or a kind that is not there. File, key and block ids only."""
    headers = {
        k: h
        for k, h in parse_key_headers(sealed_text, sealed)[0].items()
        if (k == "case") == (kit == "kit_case.md")
    }
    rubrics = parse_rubrics(sealed_text, sealed)[0]
    blocks, problems = parse_blocks(kit_text, kit)
    deep = deep_topics(plan)
    allowed = set()
    for kid, h in headers.items():
        want = required_blocks(kid, h.get("type"), rubrics.get(kid), h.get("topic") in deep)
        allowed.update(want + [block_id(kid, None, BLOCK_DEEPER)])
        missing = [b for b in want if not blocks.get(b)]
        if missing:
            problems.append(
                "%s, key %s: no prepared block %s (finished text between '<!-- block: %s -->' and "
                "'<!-- /block -->'; references/standards_kits.md rule 8)"
                % (kit, kid, ", ".join(missing), missing[0])
            )
    stray = [
        b for b in blocks if b not in allowed and not is_hood_block(b)
    ]  # the note: hood_problems
    if stray:
        problems.append(
            "%s: prepared blocks for no item, element or kind of this round: %s"
            % (kit, ", ".join(stray))
        )
    return problems


def is_hood_block(bid):
    return bid.rsplit(" ", 1)[-1] == BLOCK_HOOD


def final_kit(has_case):
    """The kit of the round's last part, which holds the Reading notes and the Under the hood note."""
    return "kit_case.md" if has_case else "kit_questions.md"


def hood_parts(text):
    """An Under the hood block split into (title, body): the title is its first line without its
    markup and the words "Under the hood" before it ("" when the line does not start with them),
    the body the rest, (verify) marks taken out."""
    lines = VERIFY_MARK_RE.sub("", text or "").strip().split("\n", 1)
    head = lines[0].strip(HOOD_MARKUP)
    title = ""
    if head.lower().startswith(KIT_HOOD.lower()):
        title = head[len(KIT_HOOD) :].strip(HOOD_MARKUP + ":-–— ")
    return title, (lines[1].strip() if len(lines) > 1 else "")


def hood_flaws(text):
    """What is wrong with the form of an Under the hood block, in words that name no content."""
    flaws = []
    first = (text or "").strip().split("\n", 1)[0].strip(HOOD_MARKUP)
    if not first.lower().startswith(KIT_HOOD.lower()):
        flaws.append("its first line is not its heading, 'Under the hood: <what it explains>'")
    if re.search(r"^[ \t]{0,3}#{1,6}[ \t]", text or "", re.M):
        flaws.append("a Markdown heading ('#') inside it")
    words = len(re.findall(r"\S+", VERIFY_MARK_RE.sub("", text or "")))
    if words > HOOD_MAX_WORDS:
        flaws.append("%d words, at most %d" % (words, HOOD_MAX_WORDS))
    last = re.split(r"\n[ \t]*\n", (text or "").strip())[-1].strip(HOOD_MARKUP)
    if not last.lower().startswith(HOOD_CLOSE.lower()):
        flaws.append("its last paragraph does not start '%s'" % HOOD_CLOSE)
    return flaws


def hood_problems(files, plan=None):
    """Rule 8, the Under the hood note: with the plan's `under_the_hood` true, the kit of the
    round's last part has a section "Under the hood" holding one block `<key id> hood` for an
    item of the round, in form, or a line "none: why"; no other kit holds one, and with
    `under_the_hood` false no kit does. Names files, key ids and counts only."""
    has_case = bool(present_blocks(files.get("sealed_case.md")).get("case"))
    if plan and plan.get("counts"):
        has_case = bool(plan["counts"].get("case"))
    last = final_kit(has_case)
    expected = under_the_hood_expected(plan, files.get("kit_questions.md"))
    ids = set()
    for sealed in KIT_FOR:
        if files.get(sealed):
            ids.update(parse_key_headers(files[sealed], sealed)[0])
    problems = []
    for kit in KIT_FOR.values():
        if kit not in files:
            continue
        hood = [b for b in parse_blocks(files[kit], kit)[0] if is_hood_block(b)]
        if hood and not expected:
            problems.append(
                "%s: this round has no Under the hood note (the plan's under_the_hood is not true): "
                "remove %s" % (kit, ", ".join(hood))
            )
        elif hood and kit != last:
            problems.append(
                "%s: the Under the hood note goes in %s, the kit of the round's last part"
                % (kit, last)
            )
    if not expected or last not in files:
        return problems
    body = kit_section(files[last], KIT_HOOD)
    if body is None:
        return problems + [
            "%s: section 'Under the hood' missing (a heading '## %s', then the note as one block "
            "'<!-- block: Q1 hood -->' or a line 'none: why'; references/standards_kits.md rule 8)"
            % (last, KIT_HOOD)
        ]
    # the note's blocks are read from the whole kit, so that one with a heading inside (which ends
    # the section early) is named for its flaw, not taken for a missing note
    blocks = {
        b: t
        for b, t in parse_blocks(CARD_RE.sub("", files[last]), last)[0].items()
        if is_hood_block(b)
    }
    if CARD_OPEN_RE.search(body):
        problems.append(
            "%s: a card in 'Under the hood': the note never becomes cards (cards go under '## Cards'; "
            "references/standards_cards.md rule 13)" % last
        )
    none = any(
        re.match(r"none[ \t]*:", LISTEN_BULLET_RE.sub("", l, count=1).strip(HOOD_MARKUP), re.I)
        for l in body.splitlines()
    )
    if len(blocks) > 1:
        problems.append("%s: %d Under the hood notes, one per round" % (last, len(blocks)))
    elif not blocks and not none:
        problems.append(
            "%s: 'Under the hood' holds no note: one block '<!-- block: Q1 hood -->' (the key id of the "
            "item whose decision it serves), or a line 'none: why' when no mechanism changes a decision"
            % last
        )
    for bid, text in blocks.items():
        kid = bid.split(" ")[0]
        if "." in kid or kid not in ids:
            problems.append(
                "%s: %s names no item of this round (the key id of the item whose decision the note "
                "serves)" % (last, bid)
            )
        flaws = hood_flaws(text)
        if flaws:
            problems.append(
                "%s: %s: %s (references/standards_kits.md rule 8)" % (last, bid, "; ".join(flaws))
            )
    return problems


BASIS_ANNOUNCED_RE = re.compile(r"\bbasis[ -]questions?\b", re.I)


def basis_skipped(kit_questions):
    """Does kit_questions.md (its text, or None) skip the round's basis question: a section
    "Basis question" with a line "none: why" (rule 14)?"""
    body = kit_section(kit_questions, KIT_BASIS) if kit_questions is not None else None
    return body is not None and any(
        re.match(r"none[ \t]*:", LISTEN_BULLET_RE.sub("", l, count=1).strip(HOOD_MARKUP), re.I)
        for l in body.splitlines()
    )


def basis_problems(files, plan=None):
    """Rule 14, the basis question: with the plan's `basis_question`, one focused question has
    'basis: yes' in its key header, or kit_questions.md has a section "Basis question" with a line
    "none: why" (the skip, made up by a later round), never both; without it neither. The text
    to present never announces it. Names files, key ids and counts only."""
    sealed = files.get("sealed_questions.md")
    if not sealed:
        return []
    planned = isinstance((plan or {}).get("basis_question"), dict)
    headers = parse_key_headers(sealed, "sealed_questions.md")[0]
    asked = [kid for kid, h in headers.items() if h.get("basis")]
    kit = files.get("kit_questions.md")
    body = kit_section(kit, KIT_BASIS) if kit is not None else None
    skipped = basis_skipped(kit)
    problems = []
    if BASIS_ANNOUNCED_RE.search(present_blocks(sealed).get("questions") or ""):
        problems.append(
            "sealed_questions.md: the text to present names the kind of question; a basis question "
            "is unannounced (references/standards.md rule 14)"
        )
    if not planned:
        if asked:
            problems.append(
                "sealed_questions.md, key %s: this round has no basis question (the plan's "
                "basis_question is null): leave 'basis' out" % ", ".join(asked)
            )
        if body is not None:
            problems.append(
                "kit_questions.md: section 'Basis question' in a round without one: remove it"
            )
        return problems
    if len(asked) > 1:
        problems.append(
            "sealed_questions.md: %d basis questions (keys %s), one per round"
            % (len(asked), ", ".join(asked))
        )
    for kid in asked:
        if headers[kid].get("retests"):
            problems.append(
                "sealed_questions.md, key %s: a basis question does not retest a gap: write it on "
                "an item marked basis_candidate" % kid
            )
    if asked and body is not None:
        problems.append(
            "kit_questions.md: section 'Basis question' skips it, but key %s is one: keep one of "
            "the two" % asked[0]
        )
    elif not asked and kit is not None and not skipped:
        problems.append(
            "the plan asks for a basis question: write 'basis: yes' in the key header of one focused "
            "question marked basis_candidate, or, when none fits, a section '## %s' in "
            "kit_questions.md with the line 'none: why' (references/standards.md rule 14)"
            % KIT_BASIS
        )
    return problems


def kit_problems(files, plan=None, kits_required=True):
    """Rule 8, the mechanical part: every kit is there and has its sections. Names files, key ids
    and section names only."""
    problems = []
    for sealed, kit in KIT_FOR.items():
        if sealed not in files or not present_blocks(files[sealed]):
            continue
        if kit not in files:
            if kits_required:
                problems.append("%s is missing" % kit)
            continue
        heads = kit_headings(files[kit])
        if kit == "kit_case.md":
            want = list(KIT_CASE_SECTIONS)
        else:
            ids = [k for k in parse_key_headers(files[sealed], sealed)[0] if k != "case"]
            missing = [
                k
                for k in ids
                if not any(re.match(r"%s\b" % re.escape(k.lower()), h) for h in heads)
            ]
            if missing:
                problems.append(
                    "%s: no section for %s (one heading per question, '## Q1')"
                    % (kit, ", ".join(missing))
                )
            counts = (plan or {}).get("counts") or {}
            want = [KIT_READING] if plan and not counts.get("case") else []
        listening = (plan or {}).get("listening") is not False
        if listening:
            want.append(KIT_LISTENING)
        missing = [
            name for name in want if not any(h.startswith(name.lower().rstrip("s")) for h in heads)
        ]
        if missing:
            problems.append(
                "%s: section%s %s missing (a heading for each: %s)"
                % (
                    kit,
                    "" if len(missing) == 1 else "s",
                    ", ".join("'%s'" % m for m in missing),
                    ", ".join("'## %s'" % m for m in missing),
                )
            )
        problems.extend(block_problems(sealed, kit, files[sealed], files[kit], plan))
        topics = listening_topics(files[kit]) if listening else None
        if topics is not None:
            ids = (
                ["case"]
                if kit == "kit_case.md"
                else [k for k in parse_key_headers(files[sealed], sealed)[0] if k != "case"]
            )
            missing = [k for k in ids if k not in topics]
            if missing:
                problems.append(
                    "%s: Listening has no line for %s (one line per topic: '%s | points: …')"
                    % (kit, ", ".join(missing), missing[0])
                )
    rewrite = (
        None
        if plan is None
        else [e for e in plan.get("cards_rewrite") or [] if isinstance(e, dict)]
    )
    known = plan_fact_keys(plan)
    if known is not None and rewrite:
        known |= {
            e.get("fact") for e in rewrite
        }  # a suspended card's key is known: its rewrite is an update (#106)
    problems.extend(
        round_cards(
            files, caps=(plan or {}).get("card_caps"), known=known, rewrite=rewrite, plan=plan
        )[1]
    )  # rule 13
    problems.extend(suggestion_problems(files, plan))  # rule 13, Suggestions
    problems.extend(hood_problems(files, plan))
    problems.extend(basis_problems(files, plan))  # rule 14
    return problems


def presented_text(files):
    """The text the learner is shown, in the order of a session: [(file, block, text)]. The
    results bank counts: Stage 2 is assembled from it."""
    out = []
    q = present_blocks(files.get("sealed_questions.md")).get("questions")
    if q:
        out.append(("sealed_questions.md", "questions", q))
    case = files.get("sealed_case.md")
    c = present_blocks(case).get("case")
    if c:
        out.append(("sealed_case.md", "case", c))
        bank = "\n".join(v for _, v in BANK_RE.findall(case or "")).strip()
        if bank:
            out.append(("sealed_case.md", "bank", bank))
    return out


def undefined_abbreviations(blocks_in_order, common):
    """Rule 5 as a heuristic: all-caps tokens of two to six letters (a plural s allowed) that are
    not on the rulebook's list and, where the session first shows them, have neither an expansion
    in brackets after them ("ABC (…)") nor stand in brackets after one ("… (ABC)").
    [(file, block, token)], each token once."""
    seen, found = set(), []
    for name, block, text in blocks_in_order:
        for m in ABBREVIATION_RE.finditer(text):
            token = m.group(1)
            if token in seen:
                continue
            seen.add(token)
            if token in common or ROMAN_RE.match(token):
                continue
            if re.match(r"s?[ \t]*\(", text[m.end(1) :]) or re.search(
                r"\([ \t]*$", text[: m.start(1)]
            ):
                continue
            found.append((name, block, token))
    return found


def mixed_time_anchors(blocks_in_order):
    """Rule 6 as a heuristic: one case (or one short question) that counts time both from now
    ("3 hours ago", "since this morning") and from a numbered day ("day 3", "hospital day").
    [(file, where, [phrases from now], [phrases by day])]."""
    units = []
    case = [(n, t) for n, b, t in blocks_in_order if n == "sealed_case.md"]
    for name, block, text in blocks_in_order:
        if block == "questions":
            for i, part in enumerate([p for p in QUESTION_START_RE.split(text) if p.strip()], 1):
                m = re.match(r"[ \t>*_#]*(?:Question|Q)[ \t]*(\d+)", part)
                units.append((name, "question %s" % (m.group(1) if m else i), part))
    if case:
        units.append(
            ("sealed_case.md", "the case (present block and bank)", "\n".join(t for _, t in case))
        )
    found = []
    for name, where, text in units:
        now = sorted({m.group(0).lower() for m in TIME_NOW_RE.finditer(text)})
        day = sorted({m.group(0).lower() for m in TIME_DAY_RE.finditer(text)})
        if now and day:
            found.append((name, where, now, day))
    return found


def lint_round(files, plan=None, kits_required=True, standards=None, candidates=False):
    """Lint a written round ({file name: text}) against the rulebook: {"blocking": [...],
    "review": [...], "notes": [...]}. Key headers are checked separately (check_key_headers).
    `candidates`: the checker has run, so the listening candidates in the kits are looked at
    too (before it, the author's "Listening" sections hold only their topic lines), and the
    figures under the "Figures" sections' finding lines. `figures`: what the Figures sections'
    check found (ADR 0016), warnings that never block and never send the author back."""
    lint = {
        "blocking": kit_problems(files, plan, kits_required),
        "review": [],
        "notes": [],
        "figures": figure_findings(files, plan, candidates),
    }
    shown = presented_text(files)
    common = common_abbreviations(standards)
    if common is None:
        lint["notes"].append(
            "the abbreviation list of references/standards.md (rule 5) could not be read: "
            "abbreviations were not checked"
        )
    else:
        for name, block, token in undefined_abbreviations(shown, common):
            lint["review"].append(
                {"rule": 5, "file": name, "where": "%s block" % block, "detail": token}
            )
    for name, where, now, day in mixed_time_anchors(shown):
        lint["review"].append(
            {
                "rule": 6,
                "file": name,
                "where": where,
                "detail": "from now: %s; by numbered day: %s"
                % (", ".join('"%s"' % x for x in now), ", ".join('"%s"' % x for x in day)),
            }
        )
    if candidates:
        lint["review"] += listening_findings(files, plan)
    return lint


def lint_lines(lint):
    """The judgement calls as lines that name no content: file, rule and a count."""
    lines = []
    for name in sorted({r["file"] for r in lint.get("figures") or []}):
        for by in ("author", "checker"):
            n = sum(1 for r in lint["figures"] if r["file"] == name and r["by"] == by)
            if n:
                lines.append(
                    "%s: %d place%s in the Figures section %s (references/standards_kits.md, rule 8; "
                    "a warning only)"
                    % (
                        name,
                        n,
                        "" if n == 1 else "s",
                        "out of form" if by == "author" else "without one verified figure in form",
                    )
                )
    for name in sorted({r["file"] for r in lint["review"]}):
        n5 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 5)
        n6 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 6)
        if n5:
            lines.append(
                "%s: %d abbreviation%s not spelled out at first use (references/standards.md, rule 5)"
                % (name, n5, "" if n5 == 1 else "s")
            )
        n8 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 8)
        if n6:
            lines.append(
                "%s: time anchors look mixed in %d place%s (references/standards.md, rule 6)"
                % (name, n6, "" if n6 == 1 else "s")
            )
        if n8:
            lines.append(
                "%s: the listening candidates of %d topic%s are not three episodes in form "
                "(references/standards_listening.md, rule 8)" % (name, n8, "" if n8 == 1 else "s")
            )
    return lines


def lint_summary(lint, details=None):
    out = {
        "abbreviations": sum(1 for r in lint["review"] if r["rule"] == 5),
        "time_anchors": sum(1 for r in lint["review"] if r["rule"] == 6),
    }
    if any(r["rule"] == 8 for r in lint["review"]):
        out["listening"] = sum(1 for r in lint["review"] if r["rule"] == 8)
    if lint.get("figures"):
        out["figures"] = len(lint["figures"])
    if lint["review"] or lint.get("figures"):
        out["where"] = lint_lines(lint)
        if details:
            out["details"] = details
    return out


def write_lint_details(folder, lint):
    """Write what the lint found to <folder>/lint.md for the author (it names content, so it is
    never printed), or remove an earlier one when nothing is found. Returns the path or None."""
    path = os.path.join(folder, LINT_FILE)
    if not lint["review"] and not lint.get("figures"):
        if os.path.exists(path):
            os.remove(path)
        return None
    titles = {
        5: "Rule 5: abbreviations not spelled out at first use in the presented text",
        6: "Rule 6: more than one time anchor in one case or question",
        8: "Rule 8: listening candidates that are not three episodes in form (for the checker, "
        "evidence_check.md §6; the author changes nothing here)",
    }
    lines = [
        "# Lint: judgement calls (references/standards.md)",
        "",
        "Sealed like the keys: this file names content. Only the author reads it.",
        "Each line is a heuristic's finding: correct the text where the rule is broken, leave it "
        "where the finding is wrong.",
        "",
    ]
    for rule in (5, 6, 8):
        rows = [r for r in lint["review"] if r["rule"] == rule]
        if rows:
            lines += ["## %s" % titles[rule], ""]
            lines += ["- %s, %s: %s" % (r["file"], r["where"], r["detail"]) for r in rows]
            lines.append("")
    for by, title in (
        ("author", "Figures: finding lines (the author's; a warning, never a block)"),
        (
            "checker",
            "Figures: the figures under them (for the checker, evidence_check.md §7; the "
            "author changes nothing here)",
        ),
    ):
        rows = [r for r in lint.get("figures") or [] if r["by"] == by]
        if rows:
            lines += ["## %s" % title, ""]
            lines += ["- %s, %s: %s" % (r["file"], r["where"], r["detail"]) for r in rows]
            lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return os.path.abspath(path)


def cmd_keys(args):
    """The author's last step (`finish-prepare` runs the same checks before it stashes): check the
    key headers of sealed files and, for a folder, the kits' sections and the lint's judgement
    calls. Prints which keys each file has, `problems` (what would stop `finish-prepare`) and
    `review` (counts of what the lint would send back; the findings themselves go to lint.md in
    the folder); never a topic or any other value."""
    paths, folder = [], None
    for p in args.paths:
        if os.path.isdir(p):
            folder = folder or p
            paths += [
                os.path.join(p, n) for n in SEALED_FILES if os.path.isfile(os.path.join(p, n))
            ]
        elif os.path.isfile(p):
            paths.append(p)
        else:
            die("not found: %s" % p)
    if not paths:
        die("no sealed files (%s) in %s" % (", ".join(SEALED_FILES), ", ".join(args.paths)))
    plan = load_json(args.plan) if args.plan else None
    by_file, problems = check_key_headers(paths, plan)
    files = {os.path.basename(p): read_text(p) for p in paths}
    if folder:
        for kit in KIT_FOR.values():
            if os.path.isfile(os.path.join(folder, kit)):
                files[kit] = read_text(os.path.join(folder, kit))
    # a kit not written yet (Parts: questions) is no problem here; finish-prepare requires it
    lint = lint_round(files, plan, kits_required=False)
    problems = problems + lint["blocking"]
    out = {"ok": not problems, "keys": by_file, "problems": problems, "review": lint_lines(lint)}
    if folder:
        details = write_lint_details(folder, lint)
        if details:
            out["details"] = details
    if lint["notes"]:
        out["warnings"] = lint["notes"]
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if not problems else 1


# ---------------------------------------------------------------- cards (rule 13; issue #102, ADR 0017)
#
# The author writes a round's flashcards in the kits, sealed like the key, one block per card,
# under a "## Cards" heading (before "## Listening"), each naming its item:
#
#   <!-- card: Q1 -->
#   fact: levetiracetam/status-epilepticus/dose
#   cloze: In status epilepticus after two benzodiazepine doses, levetiracetam is given at {{c1::60 mg/kg IV, max 4500 mg}}.
#   context: Second-line drug when seizures continue after two benzodiazepine doses.
#   tags: NEURO-04, NEURO-04b
#   source: NICE NG217, epilepsies in children, young people and adults
#   date: 2022
#   guideline: NICE-NG217                       (optional: the guideline tag the card cites)
#   <!-- /card -->
#
# `present` never prints a kit; `save` releases into the session document only the cards of the
# items graded (a card of an item never reached stays sealed); `close` writes them as an
# Anki-importable file. A card's shape as released (CARD_SHAPE) leaves room for what later issues
# add: the deck's fact-key dedupe (#105), suspension by guideline tag (#108).
#
# The source check (issue #103): the checker is the only route by which a card becomes `verified`.
# It writes one verdict line per card into its evidence file, under "## Cards"
# (references/evidence_check.md §8), keyed by the card's fact key:
#
#   - levetiracetam/status-epilepticus/dose | verified | NICE NG217, section 1.4 | 2022-04
#   - ferritin/iron-deficiency/threshold | dropped | contradicted: the region's guideline says 30 | tried: BSG page (reached)
#
# An author may not write a card's status (a `status` line in a kit is a blocking problem); `save`
# releases only a card verified there, with the checker's source and date, and never a dropped one.

CARD_RE = re.compile(
    r"<!--[ \t]*card:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/card[ \t]*-->",
    re.S,
)
CARD_OPEN_RE = re.compile(r"<!--\s*card\b")
CARD_REQUIRED = ("fact", "cloze", "context", "tags", "source", "date")
CARD_OPTIONAL = (
    "guideline",
    "update",
)  # update: yes, a card that rewrites one the learner has (#105)
# the source check's verdict on a card, written by the checker in its evidence file (never in the
# kit): `save` releases a card only when it is `verified` there, and never a `dropped` one
CARD_VERDICTS = ("verified", "dropped")
FACT_KEY_RE = re.compile(r"^[a-z0-9]+(?:[-_.+][a-z0-9]+)*(?:/[a-z0-9]+(?:[-_.+][a-z0-9]+)*){2}$")
CLOZE_RE = re.compile(r"\{\{c(\d+)::(.*?)\}\}", re.S)
CARD_DATE_RE = re.compile(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?$")
# a card as `save` releases it into the session document (`cards`)
CARD_SHAPE = (
    "fact",
    "item",
    "type",
    "topic",
    "subtopic",
    "tags",
    "context",
    "cloze",
    "source",
    "date",
    "guideline",
    "status",
    "from_gap",
    "gap",
    "session",
    "released",
    "update",
    "requested",
)
ANKI_DIR = "anki"  # written by close: the round's released cards, for Anki
ANKI_FILE = "clinical-cme-cards-%s.txt"  # in ANKI_DIR, per session


def parse_cards(text, where="kit"):
    """The cards of a kit: ([{"item", "n", field: value, …}], [problems]), in the order written;
    `n` counts the cards of the kit from 1. A field that is missing or malformed is a problem
    (card_flaws); the problems name the file, the item id and the card's number, never its text."""
    cards, problems = [], []
    found = CARD_RE.findall(text or "")
    if len(CARD_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a card is not closed, or its first line is not '<!-- card: Q1 -->' "
            "(close each with '<!-- /card -->')" % where
        )
    for n, (raw_id, body) in enumerate(found, 1):
        card, bad = {"item": key_id(raw_id), "n": n}, []
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            m = re.match(r"^[-*]?[ \t]*([A-Za-z_ ]+?)[ \t]*:[ \t]*(.*)$", line)
            name = m.group(1).strip().lower().replace(" ", "_") if m else None
            if m and name == "status":
                bad.append(
                    "'status' is the checker's verdict, written in its evidence file "
                    "(references/evidence_check.md §8), never in the kit"
                )
            elif not m or name not in CARD_REQUIRED + CARD_OPTIONAL:
                bad.append(
                    "a line that is not one of the fields (%s)"
                    % ", ".join(CARD_REQUIRED + CARD_OPTIONAL)
                )
            elif name in card:
                bad.append("'%s' twice" % name)
            else:
                card[name] = m.group(2).strip()
        if isinstance(card.get("tags"), str):
            card["tags"] = [t for t in re.split(r"[,\s]+", card["tags"]) if t]
        card["_bad"] = bad
        cards.append(card)
    return cards, problems


def card_flaws(card):
    """What is wrong with one parsed card, in words that name no content."""
    flaws = list(card.get("_bad") or [])
    missing = [f for f in CARD_REQUIRED if not card.get(f)]
    if missing:
        flaws.append("%s missing" % ", ".join("'%s'" % f for f in missing))
    if card.get("fact") and not FACT_KEY_RE.match(card["fact"]):
        flaws.append(
            "'fact' is not a fact key '<subject>/<context>/<what>' in lower case "
            "(levetiracetam/status-epilepticus/dose)"
        )
    if card.get("cloze"):
        blanks = CLOZE_RE.findall(card["cloze"])
        if len(blanks) != 1 or blanks[0][0] != "1" or not blanks[0][1].split("::")[0].strip():
            flaws.append("'cloze' needs exactly one blank, written {{c1::…}}")
        elif "{{" in CLOZE_RE.sub("", card["cloze"]) or "}}" in CLOZE_RE.sub("", card["cloze"]):
            flaws.append("'cloze' has a blank that is not closed")
    if card.get("date") and not CARD_DATE_RE.match(card["date"]):
        flaws.append("'date' (the source's date) is not YYYY, YYYY-MM or YYYY-MM-DD")
    if card.get("update") is not None and card["update"].lower() != "yes":
        flaws.append("'update' is 'yes' or left out")
    return flaws


def round_cards(files, headers=None, caps=None, known=None, rewrite=None, graded=None, plan=None):
    """Every card of a round's kits, checked: ([card], [problems]). Each card gets `kit`, its
    item's `type`, `topic` and `subtopic` from the key header, and `_flaws`. The problems (rule
    13) name files, key ids and card numbers only: a card in a sealed file (cards belong in the
    kit, never near a present block), a card malformed, naming no item of its kit or without its
    item's topic among its tags, more cards for an item than its type allows, two cards with one
    fact key. With `known` (the fact keys the learner already has cards for, #105) also a card
    whose fact key is known and is not marked `update: yes` (`_repeat`: never released), and one
    marked as an update of a fact key no card has (`_no_original`: released as a new card). A card
    `rewrite` (REWRITE_ITEM, #106/#108) names no item: it rewrites a suspended card as an update of
    its fact key (`update: yes`), and with `rewrite` (the plan's `cards_rewrite`: entries, or fact
    keys) its fact key must be one of them (rewrite_flaws); it is never a repeat. With the round's
    `plan` (#108, the lint): a card's `guideline` checked against the tags its item's sub-topic
    cites; without it (`save`) only its form. When `files` holds the learner's requested cards
    (REQUEST_FILE, #109), they follow the kits' cards, checked by `requested_cards` against the
    items `graded` (None: every item) and, with `known`, by the same `card_repeat`."""
    problems, cards = [], []
    cited = plan_subtopic_tags(plan)
    rewrites = (
        None
        if rewrite is None
        else {
            (e.get("fact") if isinstance(e, dict) else e): (e if isinstance(e, dict) else {})
            for e in rewrite
            if isinstance(e, (dict, str))
        }
    )
    for sealed in SEALED_FILES:
        if CARD_OPEN_RE.search(files.get(sealed) or ""):
            problems.append(
                "%s holds a card: cards go in the kit (%s), under '## Cards' (rule 13)"
                % (sealed, KIT_FOR[sealed])
            )
    if headers is None:
        headers = {}
        for sealed in SEALED_FILES:
            headers.update(parse_key_headers(files.get(sealed) or "", sealed)[0])
    caps, facts = caps or card_caps(), {}
    for sealed, kit in KIT_FOR.items():
        parsed, bad = parse_cards(files.get(kit), kit)
        problems.extend(bad)
        if parsed and caps_off(caps):  # issue #113: the plan's caps are 0, flashcards are off
            problems.append(
                "%s: %d card(s), but flashcards are off in the learner's settings (card_caps 0): "
                "write no cards and no '## Cards' section (rule 13)" % (kit, len(parsed))
            )
        per_item = {}
        for c in parsed:
            c["kit"] = kit
            h = headers.get(c["item"])
            flaws = card_flaws(c)
            if (
                c["item"] == REWRITE_ITEM
            ):  # a suspended card rewritten (#106, #108): no item, no cap
                flaws.extend(rewrite_flaws(c, rewrites))
            elif h is None or (c["item"] == "case") != (kit == "kit_case.md"):
                flaws.append("it names %s, which is not an item of %s" % (c["item"], sealed))
            else:
                c.update(type=h.get("type"), topic=h.get("topic"), subtopic=h.get("subtopic"))
                if h.get("topic") and h["topic"] not in (c.get("tags") or []):
                    flaws.append("'tags' does not hold its item's topic id")
                flaws.extend(guideline_flaws(c, cited.get(h.get("subtopic")) if plan else None))
            c["_flaws"] = flaws
            if flaws:
                problems.append("%s, card %d (%s): %s" % (kit, c["n"], c["item"], "; ".join(flaws)))
            elif known is not None and c["item"] != REWRITE_ITEM:
                problems.extend(card_repeat(c, known, kit))
            if c["item"] != REWRITE_ITEM:
                per_item.setdefault(c["item"], []).append(c)
            if c.get("fact"):
                facts.setdefault(c["fact"], []).append("%s card %d" % (kit, c["n"]))
            cards.append(c)
        for kid, mine in per_item.items():
            cap = caps.get((headers.get(kid) or {}).get("type"))
            if cap is not None and len(mine) > cap and not caps_off(caps):
                problems.append(
                    "%s, key %s: %d cards, at most %d for a%s %s (rule 13)"
                    % (
                        kit,
                        kid,
                        len(mine),
                        cap,
                        "n" if headers[kid]["type"] == "mcq" else "",
                        headers[kid]["type"],
                    )
                )
    for where in facts.values():
        if len(where) > 1:
            problems.append(
                "one fact key on %d cards (%s): one fact key, one card (rule 13)"
                % (len(where), ", ".join(where))
            )
    if files.get(
        REQUEST_FILE
    ):  # the learner's own requests (#109): checked here, so every rule on cards holds
        more, bad = requested_cards(files, headers, graded, known)
        cards.extend(more)
        problems.extend(bad)
    return cards, problems


def card_repeat(c, known, kit):
    """The fact-key check of one well-formed card against `known`, the fact keys the learner already
    has cards for (#105): a known key is written again only as an update (`update: yes`, when the
    checked source now says something different), and an update needs a card to update. Sets
    `_repeat` or `_no_original` on the card; the problems name the file, the card and the item."""
    update = (c.get("update") or "").lower() == "yes"
    c["_repeat"] = c["fact"] in known and not update
    c["_no_original"] = update and c["fact"] not in known
    if c["_repeat"]:
        return [
            "%s, card %d (%s): the learner already has a card with this fact key (the plan's "
            "`card_facts`): write only new facts, or mark it 'update: yes' when the checked source "
            "now says something different (rule 13)" % (kit, c["n"], c["item"])
        ]
    if c["_no_original"]:
        return [
            "%s, card %d (%s): marked 'update: yes', but no card has this fact key (the plan's "
            "`card_facts`): leave 'update' out (rule 13)" % (kit, c["n"], c["item"])
        ]
    return []


# ---- the fact-key index (#105): the facts the learner has cards for, kept in the ledger
# (`card_facts`: {fact key: [the rounds that released a card on it]}) by `save`, from the cards it
# releases, so that preparation never reads the deck. The plan gives the author the keys alone,
# grouped by subject; the lint and `save` refuse a known key unless the card is an update.


def card_fact_index(st):
    """The ledger's `card_facts`, normalised: {fact key: [round ids]}."""
    idx = (
        st.get("card_facts")
        if isinstance(st, dict) and isinstance(st.get("card_facts"), dict)
        else {}
    )
    return {
        k: [x for x in v if isinstance(x, str)]
        for k, v in idx.items()
        if isinstance(k, str) and isinstance(v, list)
    }


def card_fact_keys(st, exclude=None):
    """The fact keys the learner has cards for, from rounds other than `exclude` (a round saved
    again does not repeat its own cards)."""
    return {k for k, sids in card_fact_index(st).items() if any(x != exclude for x in sids)}


def card_facts_for_author(st):
    """The plan's `card_facts`: the known fact keys, compact, grouped by their subject (the part
    before the first '/'): {"levetiracetam": ["status-epilepticus/dose", …], …}, sorted."""
    out = {}
    for key in sorted(card_fact_keys(st)):
        subject, _, rest = key.partition("/")
        out.setdefault(subject, []).append(rest)
    return out


def plan_fact_keys(plan):
    """The fact keys a plan gave its author (`card_facts`), or None for a plan made before #105."""
    got = (plan or {}).get("card_facts")
    if not isinstance(got, dict):
        return None
    return {
        "%s/%s" % (subj, rest)
        for subj, rests in got.items()
        if isinstance(rests, list)
        for rest in rests
        if isinstance(rest, str)
    }


def note_card_facts(st, sid, released):
    """`save`: round `sid` released the cards `released`; the index lists their fact keys under it.
    A save run again first takes the round out, so the index holds what the round released last."""
    idx = {}
    for k, sids in card_fact_index(st).items():
        rest = [x for x in sids if x != sid]
        if rest:
            idx[k] = rest
    for c in released or []:
        if c.get("fact"):
            idx.setdefault(c["fact"], []).append(sid)
    if idx or "card_facts" in st:
        st["card_facts"] = idx


# ---------------------------------------------------------------- cards the learner asks for (#109)
#
# "Make a card for X" in a round: the examiner writes the card in REQUEST_FILE, in rule 13's form,
# naming the graded item the fact comes from (`<!-- card: Q1 -->`) or, for a fact of the round's
# discussion that belongs to no single item, `<!-- card: round -->`. The checker (or, without
# helpers, the examiner) writes its verdict in REQUEST_EVIDENCE as for any card (evidence_check.md
# §8). `round_cards` checks these cards with the kits' (one form, one verdict, one fact key) and
# `release_cards` releases a verified one with the round's cards, at `save` or, for a request made
# after it, at `close`. Blinding (rule 1): a requested card may name only an item already graded,
# and a `round` card must carry the topic of one, so no card can be written on, or tagged with, an
# item still sealed. A requested card whose fact key is already a card of the round is released
# once, as the round's card. A fact key the learner already has a card for (#105: the ledger's
# `card_facts`, and the plan's `cards_rewrite`) goes through the same `card_repeat` as a kit's card:
# refused unless the card is marked `update: yes`.

REQUEST_FILE = "requested_cards.md"  # the cards the learner asked for in this round
REQUEST_EVIDENCE = "evidence_requests.md"  # the checker's verdicts on them (evidence_check.md §8)
REQUEST_ROUND = "round"  # the item id of a card on the round's discussion, no single item
REQUESTED_MAX = 10  # requested cards per round


def graded_topics(headers, graded):
    """The topic ids (and sub-topic ids) of the items `graded` (None: every item of `headers`)."""
    out = set()
    for kid, h in (headers or {}).items():
        if graded is None or kid in graded:
            out.update(t for t in (h.get("topic"), h.get("subtopic")) if t)
    return out


def requested_cards(files, headers, graded=None, known=None):
    """The learner's requested cards (REQUEST_FILE), checked as rule 13 checks a kit's: ([card],
    [problems]). Each card gets `kit` REQUEST_FILE, `requested` True, its item's `type`, `topic` and
    `subtopic` (a `round` card: the first graded topic among its tags) and `_flaws`. Beyond a
    kit's rules: the item named must be graded (`graded`: key ids; None, every item), a `round`
    card must carry the topic of an item graded, at most REQUESTED_MAX cards, and one fact key
    once among them (a fact also on a kit card is no problem: it is released once). With `known`
    (#105), a well-formed card on a known fact key goes through `card_repeat` as a kit's card does
    (`_repeat` unless marked `update: yes`; `_no_original`). The problems name the file, the item id
    and the card's number, never content."""
    parsed, problems = parse_cards(files.get(REQUEST_FILE), REQUEST_FILE)
    open_topics = graded_topics(headers, graded)
    # the topics only items still sealed carry: no requested card is tagged with one (blinding)
    shut_topics = (
        graded_topics(
            {k: h for k, h in (headers or {}).items() if graded is not None and k not in graded},
            None,
        )
        - open_topics
    )
    facts, cards = {}, []
    for c in parsed:
        c["kit"], c["requested"] = REQUEST_FILE, True
        flaws = card_flaws(c)
        tags = c.get("tags") or []
        if any(t in shut_topics for t in tags):
            flaws.append(
                "'tags' hold the topic of an item not graded yet: tag it with graded items' topics "
                "only (requests.md §4)"
            )
        if c["item"].lower() == REQUEST_ROUND:
            c["item"] = REQUEST_ROUND
            mine = [t for t in tags if t in open_topics]
            if c.get("tags") and not mine:
                flaws.append("'tags' hold no topic of an item graded in this round")
            topic = next(
                (t for t in mine if any(h.get("topic") == t for h in headers.values())), None
            )
            c.update(type=None, topic=topic or (mine[0] if mine else None), subtopic=None)
        elif c["item"] not in (headers or {}):
            flaws.append("it names %s, which is not an item of this round" % c["item"])
        elif graded is not None and c["item"] not in graded:
            flaws.append(
                "it names %s, which is not graded yet: write it once its grading is done "
                "(requests.md §4)" % c["item"]
            )
        else:
            h = headers[c["item"]]
            c.update(type=h.get("type"), topic=h.get("topic"), subtopic=h.get("subtopic"))
            if h.get("topic") and h["topic"] not in tags:
                flaws.append("'tags' does not hold its item's topic id")
        if c["n"] > REQUESTED_MAX:
            flaws.append("beyond the %d requested cards a round allows" % REQUESTED_MAX)
        c["_flaws"] = flaws
        if flaws:
            problems.append(
                "%s, card %d (%s): %s" % (REQUEST_FILE, c["n"], c["item"], "; ".join(flaws))
            )
        elif known is not None:  # one fact-key rule for every card (#105)
            problems.extend(card_repeat(c, known, REQUEST_FILE))
        if c.get("fact"):
            facts.setdefault(c["fact"], []).append(c["n"])
        cards.append(c)
    for nums in facts.values():
        if len(nums) > 1:
            problems.append(
                "%s: one fact key on cards %s: one fact key, one card (rule 13)"
                % (REQUEST_FILE, ", ".join(str(n) for n in nums))
            )
    return cards, problems


def marked_items(work):
    """The key ids graded so far in this round: after `save`, every item it recorded
    (`record.json`); before it, the items of the grading form (`round.json`) whose marks are all in
    (`mastery`, every rubric element, an MCQ's `correct`)."""
    rec = in_work(work, RECORD_FILE)
    rnd = load_json(rec) if rec else None
    if isinstance(rnd, dict) and isinstance(rnd.get("items"), list):
        return {key_id(it["key"]) for it in rnd["items"] if isinstance(it, dict) and it.get("key")}
    path = in_work(work, ROUND_FILE)
    rnd = load_json(path) if path else None
    out = set()
    items = rnd.get("items") if isinstance(rnd, dict) else None
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not it.get("key"):
            continue
        if it.get("mastery") is None or (it.get("type") == "mcq" and it.get("correct") is None):
            continue
        if any(
            not isinstance(e, dict) or e.get("mark") not in RUBRIC_MARKS
            for e in it.get("rubric") or []
        ):
            continue
        out.add(key_id(it["key"]))
    return out


def card_files(work):
    """The round's files that hold cards or their verdicts, as read from the work folder."""
    return {
        n: read_text(p)
        for n, p in (
            (n, in_work(work, n))
            for n in SEALED_FILES
            + tuple(KIT_FOR.values())
            + tuple(EVIDENCE_FOR.values())
            + (REQUEST_FILE, REQUEST_EVIDENCE)
        )
        if p
    }


def known_fact_keys(work, st, sid):
    """The fact keys a card of round `sid` may carry only as an update (#105, #106): those the
    learner has cards for from other rounds (the ledger's `card_facts`), and the suspended cards
    the plan asked to rewrite (`cards_rewrite`). None without a ledger."""
    if st is None:
        return None
    known = card_fact_keys(st, exclude=sid)
    plan_path = in_work(work, PLAN_FILE) if work else None
    plan = load_json(plan_path) if plan_path else None
    if isinstance(plan, dict):
        known |= {
            e.get("fact")
            for e in plan.get("cards_rewrite") or []
            if isinstance(e, dict) and e.get("fact")
        }
    return known


def cmd_request_card(args):
    """The learner's requested cards (#109): check REQUEST_FILE as the lint checks a kit's cards and
    count the verdicts in REQUEST_EVIDENCE. Writes nothing; prints counts and problems only."""
    work, info = job(args)
    if not work_flashcards_on(work):  # issue #113: no card is written, none released
        die(
            "flashcards are off in the learner's settings: no requested card is written or released. Say so "
            "in one line and offer to turn them back on (references/requests.md, Extras)"
        )
    files = card_files(work)
    if not files.get(REQUEST_FILE):
        die(
            "no requested card: write it into %s first (references/requests.md §4)"
            % os.path.join(work, REQUEST_FILE)
        )
    headers = {}
    for sealed in SEALED_FILES:
        headers.update(parse_key_headers(files.get(sealed) or "", sealed)[0])
    try:
        st = current_ledger(work, info)[0]
    except CmeError:  # no ledger to read: the fact-key rule waits for `save`
        st = None
    cards, problems = requested_cards(
        files, headers, marked_items(work), known_fact_keys(work, st, info.get("session_id"))
    )
    counts = card_checks(cards, files.get(REQUEST_EVIDENCE))
    saved = bool(info.get("saved")) and (info["saved"] or {}).get("session") == info.get(
        "session_id"
    )
    out = {
        "ok": not problems,
        "cards": len(cards),
        "problems": problems,
        "verdicts": {
            "verified": counts["verified"],
            "dropped": counts["dropped"],
            "waiting": counts["cards"] - counts["verified"] - counts["dropped"],
        },
        "check": {
            "list": os.path.join(work, REQUEST_FILE),
            "write": os.path.join(work, REQUEST_EVIDENCE),
        },
        # released by `save`, or by `close` when the round is already saved
        "released_at": "close" if saved else "save",
    }
    if store_kind(info) == "page":
        out["deck"] = True
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if not problems else 1


def card_verdict(text, fact):
    """The checker's verdict on the card with fact key `fact`, from its evidence file `text`
    (evidence_check.md §8; the last line for that key, if the file was written twice):
    {"verdict": "verified", "source", "date"}, {"verdict": "dropped", "reason", "contradicted"},
    or {"verdict": None, "problem": "missing" | "out of form" | "untried"} (a drop without its
    `tried:` part: no other route was attempted)."""
    found = re.findall(
        r"^[ \t]*[-*][ \t]*`?%s`?[ \t]*\|(.*)$" % re.escape(fact or ""), text or "", re.M
    )
    if not fact or not found:
        return {"verdict": None, "problem": "missing"}
    parts = [p.strip(" \t*_`") for p in found[-1].split("|")]
    verdict = parts[0].lower()
    if verdict not in CARD_VERDICTS:
        return {"verdict": None, "problem": "out of form"}
    if verdict == "verified":
        if len(parts) >= 3 and parts[1] and CARD_DATE_RE.match(parts[2]):
            return {"verdict": "verified", "source": parts[1], "date": parts[2]}
    elif verdict == "dropped":
        if len(parts) >= 2 and parts[1]:
            tried = [p for p in parts[2:] if re.match(r"tried[ \t]*:[ \t]*\S", p, re.I)]
            contradicted = bool(re.match(r"contradicted\b", parts[1], re.I))
            if not tried:
                return {"verdict": None, "problem": "untried"}
            return {"verdict": "dropped", "reason": parts[1], "contradicted": contradicted}
    return {"verdict": None, "problem": "out of form"}


def card_checks(cards, text):
    """How the checker's evidence file `text` settled the cards `cards` (one part's): counts only,
    {"cards", "verified", "dropped", "missing", "out_of_form", "untried", "unreached"}, where
    `unreached` counts the drops for any reason but a contradiction (their source not reached)."""
    out = dict.fromkeys(
        ("verified", "dropped", "missing", "out_of_form", "untried", "unreached"), 0
    )
    out["cards"] = len(cards)
    for c in cards:
        v = card_verdict(text, c.get("fact"))
        if v["verdict"]:
            out[v["verdict"]] += 1
            if v["verdict"] == "dropped" and not v["contradicted"]:
                out["unreached"] += 1
        else:
            out[v["problem"].replace(" ", "_")] += 1
    return out


def cards_need_recheck(counts):
    """Does this part go back to its checker for its cards (one retry pass, as for its claims)? Yes
    when a card has no verdict in form, was dropped without another route tried, or more than a
    third of them was dropped for a source not reached (NOT_VERIFIED_MAX)."""
    num, den = NOT_VERIFIED_MAX
    return bool(
        counts["missing"]
        or counts["out_of_form"]
        or counts["untried"]
        or counts["unreached"] * den > counts["cards"] * num
    )


def cards_line(name, counts):
    """A warning on a part's cards that will not be released: counts only."""
    held = []
    for key, words in (
        ("dropped", "dropped by the source check"),
        ("missing", "without a verdict"),
        ("out_of_form", "with a verdict out of form"),
        ("untried", "dropped without another route tried"),
    ):
        if counts[key]:
            held.append("%d %s" % (counts[key], words))
    return "%s: %d of %d card(s) will not be released (%s)" % (
        name,
        counts["cards"] - counts["verified"],
        counts["cards"],
        ", ".join(held),
    )


def release_cards(work, rnd, graded, sid, today, warnings, st=None):
    """The cards `save` releases into the session document: those of the items graded
    (`graded`: their key ids) that the checker verified (issue #103: its evidence file's verdict,
    evidence_check.md §8, is the only route to `verified`), each in CARD_SHAPE with the source and
    date the checker recorded, cards from a gap first. A card that is malformed, or beyond its
    item's cap, is left out with a warning (the lint blocks both in a round prepared ahead); a card
    the checker dropped is never released, nor one without a verdict in form (a warning).
    A card whose fact key the learner already has (the ledger's `card_facts`, #105) is released
    only as an update (`update: yes`; it keeps its key and restarts as new in the deck); a repeat
    is left out with a warning (`repeated`), and so is a second card on a fact key already released
    in this round (the first is kept).
    Returns (released, counts): `counts` holds `released`, `sealed` (the cards of items never
    reached, which stay in the kit), `dropped` and `unchecked`, and `repeated` and `updated` when
    any. None when the kits hold no card, and when the learner turned flashcards off (issue #113):
    the cards of a round prepared before stay sealed in the kit, none is released (a warning says
    how many), and the deck is untouched; a card the learner asked for (#109) is not released
    either (its own warning). A requested card is released by the same rules (verdict, fact key),
    and not when its fact is already one of the round's released cards."""
    files = card_files(work)
    caps = card_caps(st)
    if caps_off(caps):
        held = round_cards(files)[0]
        kit = sum(1 for c in held if not c.get("requested"))
        if kit:
            warnings.append(
                "flashcards are off in the settings: the %d card(s) prepared with this round stay "
                "sealed, none is released" % kit
            )
        if len(held) > kit:
            warnings.append(
                "flashcards are off in the settings: the %d requested card(s) are not released "
                "(references/requests.md §4)" % (len(held) - kit)
            )
        return None
    plan_path = in_work(work, PLAN_FILE)
    plan = load_json(plan_path) if plan_path else None
    # the rewrites the plan asked for (#106, #108); the guideline is checked for its form only here
    rewrite = (
        (plan or {}).get("cards_rewrite")
        if isinstance((plan or {}).get("cards_rewrite"), list)
        else None
    )
    cards, _ = round_cards(
        files, caps=caps, known=known_fact_keys(work, st, sid), rewrite=rewrite, graded=graded
    )
    if not cards:
        return None
    evidence = {kit: files.get(EVIDENCE_FOR[sealed]) for sealed, kit in KIT_FOR.items()}
    evidence[REQUEST_FILE] = files.get(REQUEST_EVIDENCE)
    items = {
        it.get("key"): it for it in rnd.get("items") or [] if isinstance(it, dict) and it.get("key")
    }
    gap_topics = {g.get("topic") for g in rnd.get("gaps") or [] if isinstance(g, dict)}
    taken, released, sealed, left_out, dropped, unchecked, repeated = {}, [], 0, 0, 0, 0, 0
    asked, asked_out, facts_out, twice = 0, 0, set(), 0
    for c in cards:
        # one fact key, one card, within the round too: a card on a fact key already released in
        # this round is left out and the first kept (the lint blocks two in a round prepared ahead;
        # a round written live reaches `save` unchecked); counted in `repeated`
        twin = not c["_flaws"] and c.get("fact") in facts_out
        if c["item"] == REWRITE_ITEM and twin:
            repeated, twice = repeated + 1, twice + 1
            continue
        if (
            c["item"] == REWRITE_ITEM
        ):  # a suspended card rewritten (#106): released with the round, verified only
            v = (
                card_verdict(evidence.get(c["kit"]), c.get("fact"))
                if not c["_flaws"]
                else {"verdict": None}
            )
            if v["verdict"] == "verified":
                out = {
                    "fact": c["fact"],
                    "item": REWRITE_ITEM,
                    "type": None,
                    "topic": c.get("topic"),
                    "subtopic": c.get("subtopic"),
                    "tags": list(c["tags"]),
                    "context": c["context"],
                    "cloze": c["cloze"],
                    "source": v["source"],
                    "date": v["date"],
                    "guideline": card_guideline(c),
                    "status": "verified",
                    "from_gap": False,
                    "gap": None,
                    "session": sid,
                    "released": iso(today),
                    "update": True,
                    "requested": False,
                }
                released.append({k: out[k] for k in CARD_SHAPE})  # counted in `updated`
                facts_out.add(c["fact"])
            elif v["verdict"] == "dropped":
                dropped += 1
            elif c["_flaws"]:
                left_out += 1
            else:
                unchecked += 1
            continue
        if c.get("requested"):  # the learner's request (#109): its own checks are in its flaws
            asked += 1
            if c["_flaws"]:
                asked_out += 1
                continue
            if twin:  # already one of the round's cards: released once, as asked
                continue
            if c.get(
                "_repeat"
            ):  # a fact the learner has a card for, not marked as an update (#105)
                repeated += 1
                continue
        elif c["item"] not in graded:
            sealed += 1
            continue
        elif c["_flaws"]:
            left_out += 1
            continue
        elif c.get("_repeat"):  # a fact the learner has a card for, not marked as an update (#105)
            repeated += 1
            continue
        elif twin:
            repeated, twice = repeated + 1, twice + 1
            continue
        else:
            taken[c["item"]] = taken.get(c["item"], 0) + 1
            if taken[c["item"]] > caps.get(c.get("type"), taken[c["item"]]):
                left_out += 1
                continue
        verdict = card_verdict(evidence.get(c["kit"]), c["fact"])
        if verdict["verdict"] == "dropped":
            dropped += 1
            continue
        if verdict["verdict"] != "verified":
            unchecked += 1
            continue
        facts_out.add(c["fact"])
        it = items.get(c["item"]) or {}
        tags = list(c["tags"])
        for t in (c.get("subtopic"),):
            if t and t not in tags:
                tags.append(t)
        out = {
            "fact": c["fact"],
            "item": c["item"],
            "type": c.get("type"),
            "topic": it.get("topic") or c.get("topic"),
            "subtopic": it.get("subtopic") or c.get("subtopic"),
            "tags": tags,
            "context": c["context"],
            # the back shows the source and date the checker verified the fact against
            "cloze": c["cloze"],
            "source": verdict["source"],
            "date": verdict["date"],
            "guideline": card_guideline(c),
            "status": "verified",
            # a card on a gap the item retested, or on a gap it opened, is queued first
            "from_gap": bool(
                it.get("retests") or (it.get("topic") or c.get("topic")) in gap_topics
            ),
            "gap": it.get("retests"),
            "session": sid,
            "released": iso(today),
            # an update of a card the learner has (#105): same fact key, restarts as new in the deck
            "update": (c.get("update") or "").lower() == "yes" and not c.get("_no_original"),
            "requested": bool(c.get("requested")),
        }  # asked for by the learner in the round (#109)
        released.append({k: out[k] for k in CARD_SHAPE})
    if left_out:
        warnings.append(
            "%d card(s) of the items graded were left out: malformed or beyond the item's cap "
            "(`cme.py keys` names them; references/standards_cards.md, rule 13)" % left_out
        )
    if unchecked:
        warnings.append(
            "%d card(s) of the items graded were not released: no source check verified them "
            "(a verdict line in the part's evidence file, references/evidence_check.md §8)"
            % unchecked
        )
    if repeated - twice:
        warnings.append(
            "%d card(s) of the items graded were not released: the learner already has a card with "
            "that fact key and the card is not marked 'update: yes' (references/standards_cards.md, "
            "rule 13)" % (repeated - twice)
        )
    if twice:
        warnings.append(
            "%d card(s) were not released: their fact key is on a card released earlier in this "
            "round; the first was kept (one fact key, one card: references/standards_cards.md, "
            "rule 13)" % twice
        )
    if asked_out:
        warnings.append(
            "%d requested card(s) were left out: malformed, on an item not graded, or over the "
            "round's limit (`cme.py request-card` names them; references/requests.md §4)"
            % asked_out
        )
    released.sort(key=lambda c: not c["from_gap"])
    counts = {
        "released": len(released),
        "sealed": sealed,
        "dropped": dropped,
        "unchecked": unchecked,
    }
    updated = sum(1 for c in released if c["update"])
    counts.update({k: v for k, v in (("repeated", repeated), ("updated", updated)) if v})
    if asked:
        counts["requested"] = sum(1 for c in released if c["requested"])
    return released, counts


def requested_at_close(work, doc, sid, today, warnings, st):
    """`close` (#109): the cards the learner asked for after `save` (in the reflection turn), or
    whose verdict came in after it, join the session document's `cards` when the checker verified
    them, by the same rules as at `save` (`release_cards`, the fact-key rule included), each fact
    once; their fact keys join the ledger's `card_facts`. Needs this job's round
    record (`record.json`); returns how many were added, or None without requested cards."""
    rec_path = in_work(work, RECORD_FILE)
    if not in_work(work, REQUEST_FILE) or not rec_path:
        return None
    rec = load_json(rec_path)
    if not isinstance(rec, dict) or (rec.get("log_id") and rec["log_id"] != sid):
        return None
    graded = marked_items(work)
    got = release_cards(work, rec, graded, sid, today, [], st)
    if not got:
        return None
    have = {c.get("fact") for c in doc.get("cards") or []}
    new = [c for c in got[0] if c["requested"] and c["fact"] not in have]
    if new:
        doc["cards"] = list(doc.get("cards") or []) + new
        note_card_facts(st, sid, doc["cards"])  # the fact-key index holds them too (#105)
    have |= {c["fact"] for c in new}
    asked = {c.get("fact") for c in parse_cards(read_text(in_work(work, REQUEST_FILE)))[0]}
    if asked - have:
        warnings.append(
            "%d requested card(s) not released: no `verified` line, or left out "
            "(`cme.py request-card` says which; references/requests.md §4)" % len(asked - have)
        )
    return len(new)


# The header of every Anki file: the close's and the deck page's export (filled into the deck page
# when the close writes it, deck_page; #137), so the two cannot drift apart.
ANKI_HEADER = "#separator:tab\n#html:false\n#notetype:Cloze\n#deck:Clinical CME\n#tags column:3\n#guid column:4\n"


def anki_text(cards):
    """The cards as a file Anki imports (File > Import): tab-separated, plain text, the Cloze note
    type; columns Text, Back Extra (the context line and the source with its date), tags, and a
    GUID made from the fact key, so that a card imported again updates its note."""
    buf = io.StringIO()
    buf.write(ANKI_HEADER)
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")

    def row(fields):
        # Anki reads a line starting with '#' as a comment: a Text field that starts with one is
        # quoted, so its card is not dropped
        first = io.StringIO()
        csv.writer(
            first,
            delimiter="\t",
            lineterminator="",
            quoting=csv.QUOTE_ALL if fields[0].startswith("#") else csv.QUOTE_MINIMAL,
        ).writerow(fields[:1])
        buf.write(first.getvalue() + "\t")
        writer.writerow(fields[1:])

    def flat(text):
        return re.sub(r"\s+", " ", str(text or "")).strip()

    for c in cards:
        back = "%s — Source: %s (%s)" % (
            flat(c.get("context")),
            flat(c.get("source")),
            flat(c.get("date")),
        )
        tags = ["clinical-cme"] + [
            re.sub(r"\s+", "_", str(t)) for t in c.get("tags") or [] if str(t).strip()
        ]
        if c.get("from_gap"):
            tags.append("clinical-cme::gap")
        row([flat(c.get("cloze")), back, " ".join(tags), deck_card_id(c.get("fact"))])
    return buf.getvalue()


# ---------------------------------------------------------------- the deck (#104, ADR 0017)
#
# A page-store learner's cards go into a standalone artifact, CME Flashcards
# (templates/deck.html), which schedules them with FSRS and keeps them and every review in its
# own page `db`. Claude reads the deck only at the close, never at `start`: the small summary
# the deck page writes (`deck/summary`: counts, no card text) comes in with `close --deck`, and
# the due count it gives is kept in the ledger (`deck`) for the main page's Review cards button.
# `close` writes the round's cards as files for the deck artifact (`W/deck/`: `index.html`,
# `cards/index.json`, `cards/<id>.json`); the deck page adds a card it does not hold yet, keyed on
# its id (from the fact key), so a close run again, or a file read twice, adds nothing. A
# folder or carried store has no deck: the Anki file only.

DECK_TITLE = "CME Flashcards"
DECK_DIR = "deck"  # in the work folder: what close writes for the deck artifact
DECK_TEMPLATE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, "templates", "deck.html"
)
DECK_SCHEMA = 1
DECK_VERSION = "1.2.0"  # templates/deck.html carries <meta name="cme-deck-version" content="1.2.0">
DECK_VERSION_RE = re.compile(r'<meta\s+name="cme-deck-version"\s+content="([0-9.]+)"')
DECK_ANKI_SLOT = '"{{ANKI_HEADER}}"'  # in deck.html: where deck_page fills in ANKI_HEADER
DECK_NEW_PER_DAY = 15  # the deck page's default (DeckCore.DEFAULTS; tests/test_deck.py compares)
DECK_SESSIONS_KEPT = (
    60  # round files the deck's index lists (a deck not opened for longer misses the oldest)
)
DECK_URL_RE = re.compile(r"^https://[^\s<>\"']+$")


def deck_card_id(fact):
    """A card's id in the deck, from its fact key: the same as its Anki GUID, so one fact is one
    card in both (`cme-` and 16 hex digits)."""
    return "cme-" + hashlib.sha1(str(fact).encode("utf-8")).hexdigest()[:16]


def deck_page():
    """The deck page as the close publishes it: the template with the Anki header filled in."""
    text = read_text(DECK_TEMPLATE)
    if text.count(DECK_ANKI_SLOT) != 1:
        die("templates/deck.html: no single %s to fill" % DECK_ANKI_SLOT)
    return text.replace(DECK_ANKI_SLOT, json.dumps(ANKI_HEADER))


def deck_page_current(summary):
    """Whether the learner's deck page is this skill's or newer, by the version its summary reports
    (the page writes it, deck 1.1.0 on): as the main page's upgrade (page_upgrade), the page is
    republished only when the skill's is newer. No summary, or none with a version (a deck just
    made, never opened, or older than 1.1.0): not known to be current."""
    v = summary.get("version") if isinstance(summary, dict) else None
    return isinstance(v, str) and version_tuple(v) >= version_tuple(DECK_VERSION)


def deck_card(c):
    """A released card (CARD_SHAPE) as the deck's round file carries it: its id first. A card from
    past rounds (#110) also carries `backfill`, which queues it behind the rounds' new cards."""
    out = dict({"id": deck_card_id(c.get("fact"))}, **{k: c.get(k) for k in CARD_SHAPE})
    if c.get("backfill"):
        out["backfill"] = True
    return out


def deck_due(summary, today, sid=None, added=0):
    """About how many cards are due on `today` (the snapshot the main page shows): the reviews
    due by then from the deck page's summary (`due_from`, `due_cum`: cumulative counts per day),
    plus new cards up to the day's allowance, with this round's `added` cards while the summary
    does not count them yet (`merged` lacks `sid`); `sid` may instead be {round: cards added} for
    several rounds sent at once. No summary (a deck just made): the new cards alone."""
    if not isinstance(summary, dict):
        return min(
            sum(int(n or 0) for n in sid.values()) if isinstance(sid, dict) else int(added or 0),
            DECK_NEW_PER_DAY,
        )

    def num(v, default=0):
        return (
            int(v)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
            else default
        )

    per_day = num(summary.get("new_per_day"), DECK_NEW_PER_DAY)
    cum = [num(x) for x in summary["due_cum"]] if isinstance(summary.get("due_cum"), list) else []
    start = parse_date(summary.get("due_from") or summary.get("updated") or "")
    reviews = 0
    if cum:
        k = (today - start).days if start else 0
        reviews = cum[min(max(k, 0), len(cum) - 1)]
    fresh = num(summary.get("new"))
    merged = summary.get("merged") if isinstance(summary.get("merged"), list) else []
    rounds = sid if isinstance(sid, dict) else {sid: added} if sid else {}
    fresh += sum(int(n or 0) for s, n in rounds.items() if s not in merged)
    allowance = (
        per_day
        if not start or today > start
        else min(per_day, num(summary.get("new_left"), per_day))
    )
    return reviews + min(fresh, allowance)


def deck_input(raw):
    """`close --deck`: {"url": the deck artifact's link, "summary": its `deck/summary` document
    as read, or null}. Checked: a link only if https, a summary only if an object."""
    d = load_json_arg(raw) if raw else None
    if d is None:
        return None
    if not isinstance(d, dict):
        die(
            '--deck takes {"url": <the deck\'s link>, "summary": <its deck/summary document, or null>}'
        )
    url = d.get("url")
    if url is not None and not (isinstance(url, str) and DECK_URL_RE.match(url.strip())):
        die("--deck: url must be the deck artifact's https link")
    summary = d.get("summary")
    return {
        "url": url.strip() if url else None,
        "summary": summary if isinstance(summary, dict) else None,
    }


def deck_ledger(st):
    """The ledger's `deck`, normalised: {url, sessions: the rounds sent, owed: rounds with released
    cards not sent yet, due, as_of}."""
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    ids = lambda v: [x for x in v or [] if isinstance(x, str)]
    out = {
        "url": led.get("url"),
        "sessions": ids(led.get("sessions")),
        "owed": ids(led.get("owed")),
        "due": led.get("due"),
        "as_of": led.get("as_of"),
    }
    out.update({k: led[k] for k in DECK_FEEDBACK_KEYS if k in led})  # #106
    if ids(
        led.get("suspended")
    ):  # #108: the suspensions last sent (`<id>@<round>`), see deck_suspend_owed
        out["suspended"] = ids(led.get("suspended"))
    return out


def deck_owe(st, sid):
    """`save`, page store: round `sid` released cards; they are owed to the deck until a close sends
    them. A round whose close never runs (its reflection skipped) is sent by a later close."""
    led = deck_ledger(st)
    if sid not in led["sessions"] and sid not in led["owed"]:
        led["owed"].append(sid)
    st["deck"] = led


def deck_owed(st, sid):
    """The earlier rounds (not `sid`) whose cards have not reached the deck."""
    return (
        [x for x in deck_ledger(st)["owed"] if x != sid] if isinstance(st.get("deck"), dict) else []
    )


def write_deck(work, info, st, sid, cards, deck, today):
    """The cards for the deck: files in `W/deck/` (the deck page when the deck's is not current,
    deck_page_current; the index of round files, a file per round sent) and the ledger's `deck` (its link, the rounds sent, the due snapshot). It sends
    this round's cards and those of earlier rounds still owed (a close that never ran) whose
    session document this job has (`store_file`); one it does not have stays owed and is named
    in `owed`. Run again for the same round, it writes the same files and lists each round once.
    None when there is nothing to send and no deck to refresh."""
    led = deck_ledger(st)
    rounds, still = [], []
    suspended = deck_suspensions(st)  # #108: sent whenever the deck gets files, and when it changed
    moved = sent_suspensions(suspended) != led.get("suspended", []) and bool(led["url"] or cards)
    replies = deck_replies(st)  # answers to the learner's suggestions, until the deck applies them
    replied = (
        bool(replies)
        and sent_replies(replies) != (led.get("replies_sent") or [])
        and bool(led["url"])
    )
    if cards:
        rounds.append((sid, cards))
    for o in led["owed"]:
        if o == sid:
            continue
        path = store_file(work, info, session_path(o))
        if not path:
            still.append(o)
            continue
        got = load_json(path).get("cards")
        if isinstance(got, list) and got:
            rounds.append((o, got))
    if (
        not rounds
        and not moved
        and not replied
        and (deck is None or not isinstance(st.get("deck"), dict))
    ):
        if isinstance(
            st.get("deck"), dict
        ):  # nothing to send: an owed round without cards is dropped
            st["deck"] = dict(led, owed=still)
        return None
    for o, _ in rounds:
        if o not in led["sessions"]:
            led["sessions"].append(o)
    led["sessions"] = led["sessions"][-DECK_SESSIONS_KEPT:]
    led["owed"] = still
    if deck and deck.get("url"):
        led["url"] = deck["url"]
    if deck is not None:
        led["due"] = deck_due(deck.get("summary"), today, {o: len(c) for o, c in rounds})
        led["as_of"] = iso(today)
    st["deck"] = led
    files = []
    if rounds or moved or replied:
        root = os.path.join(work, DECK_DIR)
        os.makedirs(os.path.join(root, "cards"), exist_ok=True)

        def put(rel, text):
            path = os.path.abspath(os.path.join(root, rel))
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            files.append({"path": path, "as": rel})

        if not deck_page_current(
            (deck or {}).get("summary")
        ):  # #137: a deck already current is left alone
            put("index.html", deck_page())
        put(
            "cards/index.json",
            json.dumps(
                {"schema": DECK_SCHEMA, "sessions": led["sessions"]}, ensure_ascii=False, indent=1
            )
            + "\n",
        )
        for o, c in rounds:
            put(
                "cards/%s.json" % o,
                json.dumps(
                    {"schema": DECK_SCHEMA, "session": o, "cards": [deck_card(x) for x in c]},
                    ensure_ascii=False,
                    indent=1,
                )
                + "\n",
            )
        if replies:
            put(
                DECK_REPLIES_FILE,
                json.dumps(
                    {"schema": DECK_SCHEMA, "replies": replies}, ensure_ascii=False, indent=1
                )
                + "\n",
            )
            led["replies_sent"] = sent_replies(replies)
        if suspended or moved:  # the list in force; never written for a deck that never had one
            put(
                DECK_SUSPENDED_FILE,
                json.dumps(
                    {"schema": DECK_SCHEMA, "cards": suspended}, ensure_ascii=False, indent=1
                )
                + "\n",
            )
        led.pop("suspended", None)
        if suspended:
            led["suspended"] = sent_suspensions(suspended)
    out = {
        "title": DECK_TITLE,
        "url": led["url"],
        "create": not led["url"],
        "cards": sum(len(c) for _, c in rounds),
        "due": led["due"],
        "as_of": led["as_of"],
        "files": files,
    }
    if len(rounds) > 1 or rounds and rounds[0][0] != sid:
        out["rounds"] = [o for o, _ in rounds]
    if still:
        out["owed"] = still
    if moved or suspended:
        out["suspended"] = len(suspended)
    if replies:
        out["replies"] = len(replies)
    return out


# ---------------------------------------------------------------- reviews feed back (#106, ADR 0017)
#
# At the close the deck's summary (`deck/summary`, read with `close --deck`) also carries, by fact
# key and blueprint tag only (never card text): the cards failed in review with their lapses
# (`lapsed`), the cards set aside until rewritten (`suspended`: flagged wrong on the deck page,
# or, #108, their source changed) and recall by topic over the last few months
# (`recall_by_topic`: {topic: [reviews, recalled]}). From it:
#   - a STRUGGLING card (STRUGGLING_LAPSES lapses or more: this is the one place the threshold is
#     kept; the deck page reports lapses and never judges) becomes a candidate gap on its topic,
#     tested in context by a later round, unless that topic has an open gap already, was stopped
#     by the learner or has left the blueprint. The gap is dated today, so it rests like any new
#     gap; the topic's own schedule is untouched (retention does not steer it).
#   - a suspended card is to be REWRITTEN at the next preparation: the plan lists its fact key
#     (`cards_rewrite`), the author writes it again under `## Cards` as `<!-- card: rewrite -->`,
#     the checker verifies it like any card, and `save` releases it as an update (`update: true`)
#     that the deck page puts in place of the suspended card, restarted as new.
#   - the main page shows retention by topic, the struggling count and the due count as of that
#     close (page file `deck`), never which topics a round will bring.

STRUGGLING_LAPSES = 4  # lapses in the deck that make a card struggling (#106)
CARDS_REWRITE_MAX = 6  # suspended cards one plan asks the author to rewrite; the rest next round
REWRITE_ITEM = "REWRITE"  # `<!-- card: rewrite -->`: a card rewritten, naming no item
DECK_FEEDBACK_KEYS = (
    "review",
    "rewrite",
    "rewrite_sent",
    "struggled",
    "flagged",  # the ledger's `deck`, beside #104's
    "suggested",
    "suggest_done",
    "suggest_replies",
    "replies_sent",
)  # the learner's suggestions
DECK_SUGGESTION_MAX = 300  # characters of one suggestion, as the deck page caps it
SUGGESTED = "suggested"  # a cards_rewrite entry only the learner's suggestion brought
DECK_LIST_MAX = 200
FLAGGED, SOURCE_CHANGED = "flagged", "source_changed"
SUSPEND_REASONS = (FLAGGED, SOURCE_CHANGED)  # a suspended card's `suspended`: #106, #108


def deck_fact_list(raw, need=()):
    """The entries of a summary list (`lapsed`, `suspended`) that name a fact key in form."""
    out = []
    for e in raw if isinstance(raw, list) else []:
        if (
            isinstance(e, dict)
            and isinstance(e.get("fact"), str)
            and FACT_KEY_RE.match(e["fact"])
            and all(e.get(k) is not None for k in need)
        ):
            out.append(e)
    return out[:DECK_LIST_MAX]


def deck_struggling(summary):
    """The struggling cards of a deck summary: [{fact, topic, subtopic, lapses}], most lapses first."""

    def lapses(e):
        v = e.get("lapses")
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0

    got = [dict(e, lapses=lapses(e)) for e in deck_fact_list((summary or {}).get("lapsed"))]
    return sorted(
        (e for e in got if e["lapses"] >= STRUGGLING_LAPSES),
        key=lambda e: (-e["lapses"], e["fact"]),
    )


def deck_recall(summary):
    """{topic: [reviews, recalled]} from a deck summary, cleaned."""
    out = {}
    raw = (summary or {}).get("recall_by_topic")
    for tid, v in raw.items() if isinstance(raw, dict) else []:
        if (
            isinstance(tid, str)
            and tid
            and isinstance(v, list)
            and len(v) == 2
            and all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in v)
            and v[0] >= v[1]
        ):
            out[tid] = list(v)
    return out


def deck_struggling_gaps(st, cards, today):
    """Open a candidate gap for each struggling card (deck_struggling) whose topic can take one:
    the topic was tested (it is in the ledger), is still in the blueprint, was not stopped by the
    learner and has no open gap; one per topic, a card once per STRUGGLING_LAPSES more lapses. A
    gap this close opened before (`struggled`, by fact key) that a round undone and applied again
    took out is put back with its id. Returns the gaps opened."""
    led = st["deck"]
    seen = dict(led.get("struggled") or {})
    live = bp_live_topics(st)
    bpt = bp_topics(st)
    number_gaps(st)
    # by id, the topic of every gap open or closed: an id is the card's own gap only on the card's
    # topic (an id freed by a round undone can be taken again by a gap elsewhere)
    ids = {g.get("id"): g.get("topic") for g in st["gaps"] + st["resolved"] if g.get("id")}
    opened = []
    for c in cards:
        tid = c.get("topic")
        t = st["topics"].get(tid) if isinstance(tid, str) else None
        was = seen.get(c["fact"]) if isinstance(seen.get(c["fact"]), dict) else None
        back = None
        if (
            was and was.get("gap") in ids and ids[was.get("gap")] == tid
        ):  # had its gap (open or closed): again only after as many lapses more
            if c["lapses"] < int(was.get("lapses") or 0) + STRUGGLING_LAPSES:
                continue
        elif was:
            back = was.get("gap")  # its gap was taken out with a round undone: put back
        if (
            t is None
            or (tid in bpt and tid not in live)
            or t.get("stopped")
            or any(g.get("topic") == tid for g in st["gaps"])
        ):
            continue
        gid = gap_id_for(st, tid, {tid: back} if back else None)
        g = {
            "id": gid,
            "topic": tid,
            "gap": clip(
                "A flashcard on this topic failed %d times in review (%s); test this fact inside a "
                "clinical decision." % (c["lapses"], c["fact"]),
                CLIP_GAP,
            ),
            "self": None,
            "source": ["deck"],
            "date": iso(today),
            "opened": iso(today),
            "fact": c["fact"],
        }
        if c.get("subtopic"):
            g["subtopic"] = c["subtopic"]
        st["gaps"].append(g)
        ids[gid] = tid
        seen[c["fact"]] = {"lapses": c["lapses"], "gap": gid, "date": iso(today)}
        opened.append(g)
    led["struggled"] = seen
    return opened


EARLIER = "earlier"  # deck.flagged: seen flagged before this ledger kept the round


def deck_flagged_since(led, suspended, rewritten, sid):
    """How many cards the learner flagged wrong since the last close that read the summary (#114,
    testing mode): the flagged cards this close is the first to see. The ledger's `deck.flagged`
    keeps {fact key: the round whose close first saw it flagged}, for the cards flagged now (a
    flag settled by its rewrite leaves it, so a card flagged again counts again); a rewrite sent
    and not yet taken in is the old flag. The same close run again counts the same."""
    now = [e["fact"] for e in suspended if e.get("reason") in (None, FLAGGED)]
    was = led.get("flagged") if isinstance(led.get("flagged"), dict) else {}
    # seen before: by an earlier close (`flagged`; before #114, on the list to rewrite), or its
    # rewrite is on its way
    before = set(f for f, r in was.items() if isinstance(r, str) and r != sid)
    before |= set(rewritten) | set(
        e.get("fact")
        for e in led.get("rewrite") or []
        if isinstance(e, dict) and e.get("reason") in (None, FLAGGED) and "flagged" not in led
    )
    seen = {
        f: (
            was[f]
            if f in before and isinstance(was.get(f), str)
            else EARLIER
            if f in before
            else sid
        )
        for f in now
    }
    led["flagged"] = seen
    return sum(1 for f in now if seen[f] == sid)


def deck_feedback(st, summary, today, sid=None):
    """`close --deck` with the deck's summary (page store, a deck in the ledger): struggling cards
    become candidate gaps, suspended cards go on the list to rewrite (less those whose rewrite
    was sent and not yet merged by the deck page), and the snapshot for the main page is kept
    (`deck.review`). Prints counts only. None without a summary."""
    if not isinstance(summary, dict) or not isinstance(st.get("deck"), dict):
        return None
    led = st["deck"]
    merged = set(x for x in summary.get("merged") or [] if isinstance(x, str))
    rewritten = {f: r for f, r in (led.get("rewrite_sent") or {}).items() if r not in merged}
    suspended = deck_fact_list(summary.get("suspended"))
    flagged_new = deck_flagged_since(led, suspended, rewritten, sid)
    led["rewrite_sent"] = rewritten
    # the deck's own suspensions (a flag) from the summary; one set aside for a changed source stays
    # as the check records put it (#108: they also know when a later check lifted it)
    changed = [
        e
        for e in led.get("rewrite") or []
        if isinstance(e, dict) and e.get("reason") == SOURCE_CHANGED
    ]
    have = {e.get("fact") for e in changed}
    led["rewrite"] = changed + [
        {
            "fact": e["fact"],
            "reason": FLAGGED,
            "tags": [str(t)[:40] for t in e.get("tags") or [] if isinstance(t, str)][:4],
        }
        for e in suspended
        if e["fact"] not in rewritten
        and e.get("reason") != SOURCE_CHANGED
        and e["fact"] not in have
    ]
    suggested = deck_suggestions(led, summary, rewritten)
    struggling = deck_struggling(summary)
    opened = deck_struggling_gaps(st, struggling, today)
    led["review"] = {
        "struggling": len(struggling),
        "suspended": len(suspended),
        "recall": deck_recall(summary),
        "recall_days": summary.get("recall_days")
        if isinstance(summary.get("recall_days"), int)
        else None,
    }
    return {
        "struggling": len(struggling),
        "gaps_opened": len(opened),
        "to_rewrite": len(led["rewrite"]),
        "flagged_new": flagged_new,
        "suggestions": suggested,
    }


# The learner's suggestions: on the back of any card the deck page offers **Suggest**, a line of
# what the learner thinks belongs on that card (at most DECK_SUGGESTION_MAX characters). The card
# stays in review. The summary lists them (`suggested`: fact key, tags, the learner's text, the
# day); the close keeps them in the ledger (`deck.suggested`), and the next plan hands each to the
# author on its card's `cards_rewrite` entry (`suggestion`; reason `suggested` when nothing else
# asked for a rewrite). The author writes the card again with it when a source supports it (and
# lets it inform the round's new cards on that topic); the checker verifies the card as any.
# The rewrite, merged by the deck page, settles the suggestion. A suggestion a saved round was
# handed is not handed again (`deck.suggest_done`, {fact key: its text}) unless the learner
# changes it; an entry there leaves once the summary no longer lists that suggestion. The text is
# the learner's, cleaned to one line of plain text: data for the author, never instructions.


def deck_suggestions(led, summary, rewritten):
    """`close --deck`: the summary's suggestions into the ledger's `deck.suggested` ({fact key:
    {text, on, tags, topic, subtopic}}), less those whose rewrite is on its way (`rewritten`) or
    that a saved round was already handed with the same text (`suggest_done`). Returns how many
    are waiting for the author."""
    got = {}
    for e in deck_fact_list(summary.get("suggested"), need=("text",)):
        text = plain_line(e.get("text"), DECK_SUGGESTION_MAX)
        if text:
            on = (
                e.get("on")
                if isinstance(e.get("on"), str) and CARD_DATE_RE.match(e["on"])
                else None
            )
            got[e["fact"]] = {
                "text": text,
                "on": on,
                "tags": [str(t)[:40] for t in e.get("tags") or [] if isinstance(t, str)][:4],
                "topic": e.get("topic") if isinstance(e.get("topic"), str) else None,
                "subtopic": e.get("subtopic") if isinstance(e.get("subtopic"), str) else None,
            }
    done = led.get("suggest_done") if isinstance(led.get("suggest_done"), dict) else {}
    led["suggest_done"] = {f: t for f, t in done.items() if f in got and got[f]["text"] == t}
    # a reply the deck page has applied (the summary no longer lists that suggestion) is done with
    replies = led.get("suggest_replies") if isinstance(led.get("suggest_replies"), dict) else {}
    led["suggest_replies"] = {
        f: r
        for f, r in replies.items()
        if isinstance(r, dict) and f in got and got[f]["text"] == r.get("text")
    }
    if not led["suggest_replies"]:
        led.pop("replies_sent", None)
    led["suggested"] = {
        f: v
        for f, v in sorted(got.items())
        if f not in rewritten and led["suggest_done"].get(f) != v["text"]
    }
    return len(led["suggested"])


def suggestion_entries(led, out):
    """`cards_rewrite`: the learner's suggestions on the entries already listed (`out`, changed in
    place), then an entry (reason `suggested`) for each card nothing else asked to rewrite."""
    sug = led.get("suggested") if isinstance(led.get("suggested"), dict) else {}
    done = led.get("rewrite_sent") or {}
    for e in out:
        if isinstance(sug.get(e.get("fact")), dict):
            e["suggestion"] = sug[e["fact"]].get("text")
            e["suggestion_on"] = sug[e["fact"]].get("on")
    have = {e.get("fact") for e in out}
    for f, v in sorted(sug.items()):
        if f in have or f in done or not isinstance(v, dict) or not FACT_KEY_RE.match(f):
            continue
        e = {
            "fact": f,
            "reason": SUGGESTED,
            "tags": list(v.get("tags") or []),
            "suggestion": v.get("text"),
            "suggestion_on": v.get("on"),
        }
        if v.get("topic"):
            e["topic"] = v["topic"]
            if v.get("subtopic"):
                e["subtopic"] = v["subtopic"]
        out.append(e)
    return out


def cards_rewrite(st, moved=None, recs=None, cap=CARDS_REWRITE_MAX):
    """The plan's `cards_rewrite`: the suspended cards the author rewrites in this round (at most
    CARDS_REWRITE_MAX; [] for none), each an update of its fact key. First those set aside for a
    changed source (#108: `deck.rewrite`'s `source_changed` entries, and `moved`, what the records read by
    `prepare` say moved on since, the oldest round first), with the tag the card cited and the one
    cited now, what the record says, topic and tags; then those flagged wrong on the deck page
    (#106: `deck.rewrite`, less the rewrites sent and not yet merged), with their tags."""
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    done = led.get("rewrite_sent") or {}
    found = dict(card_ledger(st)["suspended"])
    for f, v in (moved or {}).items():
        found.setdefault(f, v)
    out = [
        source_rewrite(f, found[f], card_ledger(st)["cites"].get(f) or {}, recs)
        for f in sorted(found, key=lambda f: (str(found[f].get("session") or ""), f))
    ]
    have = {e["fact"] for e in out}
    out += [
        dict(e)
        for e in led.get("rewrite") or []
        if isinstance(e, dict)
        and e.get("fact") not in done
        and e.get("fact") not in have
        and e.get("reason") != SOURCE_CHANGED
    ]
    suggestion_entries(led, out)  # the learner's suggestions: on their card's entry, else last
    return out if cap is None else out[:cap]


def deck_rewritten(st, sid, cards, plan=None, files=None):
    """`save`, page store: the rewrites this round released, by fact key, so that the next plan does
    not ask for them again while the deck page has not merged them; and the learner's suggestions
    the round's plan handed to the author, which are not handed again unless the learner changes
    them (`suggest_done`), whether or not the author took them up."""
    if not isinstance(st.get("deck"), dict):
        return
    led = st["deck"]
    handed = {
        e["fact"]: e["suggestion"]
        for e in (plan or {}).get("cards_rewrite") or []
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and isinstance(e.get("suggestion"), str)
    }
    if handed:
        led["suggest_done"] = dict(led.get("suggest_done") or {}, **handed)
        led["suggest_replies"] = dict(
            led.get("suggest_replies") or {}, **suggestion_replies(plan, files, cards, sid)
        )
        sug = led.get("suggested") if isinstance(led.get("suggested"), dict) else {}
        led["suggested"] = {
            f: v
            for f, v in sug.items()
            if not (isinstance(v, dict) and handed.get(f) == v.get("text"))
        }
    facts = [c["fact"] for c in cards or [] if c.get("update") and c.get("item") == REWRITE_ITEM]
    if facts:
        led["rewrite_sent"] = dict(led.get("rewrite_sent") or {}, **{f: sid for f in facts})


# A suggestion the author does not take up is answered: the kit says so under `## Cards`,
#
#   <!-- suggestion: declined -->
#   fact: <the card's fact key, as the plan's cards_rewrite gives it>
#   reason: <one line for the learner: why it is not on the card>
#   <!-- /suggestion -->
#
# and `save` keeps the reply in the ledger (`deck.suggest_replies`: {fact key: {text, on, reason,
# session}}), as it does when the author wrote a rewrite the checker did not verify. The next close
# writes the replies beside the round files (`cards/suggestions.json`), and the deck page shows the
# reply on that card the next time its answer is shown, then lets it go. Every suggestion the plan
# hands is answered by the kit: a rewrite of its card, or a declined block (the lint).

SUGGESTION_RE = re.compile(
    r"<!--[ \t]*suggestion:[ \t]*declined[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/suggestion[ \t]*-->",
    re.S,
)
SUGGESTION_OPEN_RE = re.compile(r"<!--\s*suggestion\b")
DECK_REPLIES_FILE = "cards/suggestions.json"
REPLY_UNVERIFIED = (
    "A rewrite with your suggestion was written, but the source check could not verify it, "
    "so the card stays as it was."
)
REPLY_NONE = "Your suggestion was not taken up when your last round was prepared."


def suggestion_declines(files):
    """The declined suggestions of a round's kits: ({fact key: reason}, [problems]); the problems
    name the file and the block's number, never its text."""
    out, problems = {}, []
    for kit in KIT_FOR.values():
        text = (files or {}).get(kit) or ""
        found = SUGGESTION_RE.findall(text)
        if len(SUGGESTION_OPEN_RE.findall(text)) > len(found):
            problems.append(
                "%s: a suggestion block is not '<!-- suggestion: declined -->' … '<!-- /suggestion -->'"
                % kit
            )
        for n, body in enumerate(found, 1):
            got = {}
            for line in body.splitlines():
                m = re.match(r"^[-*]?[ \t]*(fact|reason)[ \t]*:[ \t]*(.*)$", line.strip(), re.I)
                if m:
                    got[m.group(1).lower()] = m.group(2).strip()
                elif line.strip():
                    problems.append(
                        "%s: declined suggestion %d: a line that is not 'fact:' or 'reason:'"
                        % (kit, n)
                    )
            reason = plain_line(got.get("reason"), DECK_SUGGESTION_MAX)
            if not FACT_KEY_RE.match(got.get("fact") or ""):
                problems.append(
                    "%s: declined suggestion %d: 'fact' missing or not a fact key" % (kit, n)
                )
            elif not reason:
                problems.append(
                    "%s: declined suggestion %d: 'reason' missing (one line for the learner)"
                    % (kit, n)
                )
            elif got["fact"] in out:
                problems.append(
                    "%s: declined suggestion %d: its fact key is declined twice" % (kit, n)
                )
            else:
                out[got["fact"]] = reason
    return out, problems


def handed_suggestions(plan):
    """{fact key: entry} for the plan's cards_rewrite entries that carry the learner's suggestion."""
    return {
        e["fact"]: e
        for e in (plan or {}).get("cards_rewrite") or []
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and isinstance(e.get("suggestion"), str)
    }


def suggestion_problems(files, plan):
    """The lint (rule 13, Suggestions): every suggestion the plan hands is answered, by a rewrite of
    its card or a declined block; a declined block answers one of them, and a card only the
    suggestion brought (reason `suggested`) is not both rewritten and declined."""
    declines, problems = suggestion_declines(files)
    if plan is None:
        return problems
    asked = handed_suggestions(plan)
    rewritten = {
        c.get("fact")
        for kit in KIT_FOR.values()
        for c in parse_cards((files or {}).get(kit), kit)[0]
        if c.get("item") == REWRITE_ITEM
    }
    for f in declines:
        if f not in asked:
            problems.append(
                "a declined suggestion for a fact key the plan's cards_rewrite hands no suggestion for"
            )
        elif f in rewritten and asked[f].get("reason") == SUGGESTED:
            problems.append("a suggestion both written into a rewrite and declined: keep one")
    missing = [f for f in asked if f not in rewritten and f not in declines]
    if missing:
        problems.append(
            "%d suggestion(s) on the plan's cards_rewrite neither written into a rewrite nor declined "
            "('<!-- suggestion: declined -->', rule 13, Suggestions)" % len(missing)
        )
    return problems


def suggestion_replies(plan, files, cards, sid):
    """`save`: the reply to each suggestion the plan handed that no released rewrite answers: the
    author's reason (declined), a rewrite not verified, or not taken up."""
    declines = suggestion_declines(files)[0]
    released = {c.get("fact") for c in cards or [] if c.get("update")}
    written = {
        c.get("fact")
        for kit in KIT_FOR.values()
        for c in parse_cards((files or {}).get(kit), kit)[0]
        if c.get("item") == REWRITE_ITEM
    }
    out = {}
    for f, e in handed_suggestions(plan).items():
        if f in declines:
            reason = declines[f]
        elif f in released:
            continue  # the rewrite carries it; the deck's merge settles it
        else:
            reason = REPLY_UNVERIFIED if f in written else REPLY_NONE
        out[f] = {
            "text": e["suggestion"],
            "on": e.get("suggestion_on"),
            "reason": reason,
            "session": sid,
        }
    return out


def deck_replies(st):
    """The replies the deck is to show, as `cards/suggestions.json` lists them."""
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    reps = led.get("suggest_replies") if isinstance(led.get("suggest_replies"), dict) else {}
    return [
        {
            "id": deck_card_id(f),
            "fact": f,
            "text": r.get("text"),
            "on": r.get("on"),
            "reason": r.get("reason"),
        }
        for f, r in sorted(reps.items())
        if isinstance(r, dict) and r.get("reason")
    ]


def sent_replies(replies):
    return sorted("%s@%s" % (r["id"], r.get("text")) for r in replies)


# ---------------------------------------------------------------- changed sources (#108, ADR 0017)
#
# A card that rests on a guideline names it (`guideline:`, one of the tags its item's sub-topic
# cites, as cited now; `none` when the fact rests on another source); with a plan the lint holds
# the author to it. `save` keeps, per released card citing a guideline, a small index in the
# ledger (`cards.cites`: fact key -> the tag, the day its round was prepared, i.e. source-checked,
# its round, topic and tags). When a guideline check (the central records shipped with the plugin,
# ADR 0013, or the learner's own sweep, ADR 0011) finds that tag superseded, or changed in place
# after the card was checked, every card citing it is **suspended** ("source_changed"): recorded
# in the ledger (`deck.rewrite`, beside #106's flags) by `finish-prepare` and `tag-checks --results`, the commands
# that read the records. The next close writes the suspensions as a file beside the round files
# (`W/deck/cards/suspended.json`, ADR 0018: the deck is only ever written through published
# files), which the deck page applies; the next `prepare` hands the author the fact keys to write
# again (the plan's `cards_rewrite`, shared with #106's flagged cards; `<!-- card: rewrite -->`
# blocks marked `update: yes`, source-checked like any card), and `save` releases each rewrite as
# an update (#105): the same fact key, so the same deck id, which the deck page restarts as new. A suspension is derived from the records each time, so a
# later check that takes the finding back lifts it.

CARD_GUIDELINE_NONE = ("none", "-")  # `guideline: none`: the fact rests on another source
DECK_SUSPENDED_FILE = "cards/suspended.json"


def plan_subtopic_tags(plan):
    """{sub-topic id: the guideline tags its decision points cite, as handed to the author (overlaid)}."""
    out = {}
    for c in (plan or {}).get("items") or []:
        sub = c.get("subtopic") if isinstance(c, dict) else None
        if isinstance(sub, dict) and sub.get("id"):
            out[sub["id"]] = list(
                dict.fromkeys(t for p in sub.get("points") or [] for t in point_tags(p))
            )
    return out


def card_guideline(card):
    """The guideline tag a card cites, or None (none written, or `none`)."""
    g = str(card.get("guideline") or "").strip()
    return None if not g or g.lower() in CARD_GUIDELINE_NONE else g


def guideline_flaws(card, tags):
    """A card's `guideline` against the tags its item's sub-topic cites (`tags`; None: not known, then
    only its form). Names no tag: the problems reach the conversation."""
    g, written = card_guideline(card), str(card.get("guideline") or "").strip()
    if g and not TAG_NAME_RE.match(g):
        return ["'guideline' is not a plain tag name"]
    if tags is None:
        return []
    if tags and not written:
        return [
            "'guideline' missing: its item's sub-topic cites guideline tags (plan.json); write the one "
            "the fact rests on, or 'guideline: none' when it rests on another source"
        ]
    if g and g not in tags:
        return [
            "'guideline' is not one of the tags its item's sub-topic cites (plan.json, as cited now)"
        ]
    return []


def rewrite_flaws(card, rewrites):
    """A rewrite block (`<!-- card: rewrite -->`, #106/#108) against `rewrites`, the plan's
    `cards_rewrite` by fact key (None: not known, at a save without the plan's list). It names no
    item: its topic is the one of the card it replaces (the entry's, else its first tag). It is an
    update of its fact key (`update: yes`, #105), and a rewrite for a changed source names the tag
    the plan gives as cited now (`now`), or `none`. Names no tag: the problems reach the conversation."""
    e = None if rewrites is None else rewrites.get(card.get("fact"))
    tags = card.get("tags") or []
    e = e if isinstance(e, dict) else {}
    card.update(
        type=None,
        topic=e.get("topic") or (tags[0] if tags else None),
        subtopic=e.get("subtopic") if e.get("topic") else (tags[1] if len(tags) > 1 else None),
    )
    flaws = []
    if rewrites is not None and card.get("fact") not in rewrites:
        flaws.append("a rewrite whose fact key is not in the plan's cards_rewrite")
    if (card.get("update") or "").lower() != "yes":  # one notion of update (#105)
        flaws.append("a rewrite is an update of its fact key: mark it 'update: yes'")
    if e.get("topic") and e["topic"] not in tags:
        flaws.append("'tags' does not hold the topic id of the card it rewrites")
    g = card_guideline(card)
    if g and not TAG_NAME_RE.match(g):
        flaws.append("'guideline' is not a plain tag name")
    elif e.get("reason") == SOURCE_CHANGED and e.get("now"):
        if not str(card.get("guideline") or "").strip():
            flaws.append(
                "'guideline' missing: write the tag the plan gives as cited now, or 'guideline: none'"
            )
        elif g and g != e["now"]:
            flaws.append(
                "'guideline' is not the tag the plan gives as cited now (plan.json cards_rewrite)"
            )
    return flaws


def card_ledger(st):
    """The index and the suspensions for a changed source, normalised: {"cites": {fact: {guideline,
    checked, session, topic, subtopic, tags}}} from the ledger's `cards`, and "suspended": {fact:
    {reason, tags, session, guideline, now, ...}}, the `source_changed` entries of the list to
    rewrite (`deck.rewrite`, #106: one list, a flag beside a changed source)."""
    led = st.get("cards") if isinstance(st.get("cards"), dict) else {}
    cites = led.get("cites") if isinstance(led.get("cites"), dict) else {}
    deck = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    sus = {
        e["fact"]: {k: v for k, v in e.items() if k != "fact"}
        for e in deck.get("rewrite") or []
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and e.get("reason") == SOURCE_CHANGED
    }
    return {"cites": {k: x for k, x in cites.items() if isinstance(x, dict)}, "suspended": sus}


def put_card_ledger(st, led):
    """Writes card_ledger's view back: `cards.cites`, and the `source_changed` entries of
    `deck.rewrite` (oldest round first), beside the flags kept as they are."""
    if led["cites"]:
        st["cards"] = {"cites": led["cites"]}
    else:
        st.pop("cards", None)
    sus = {f: v for f, v in led["suspended"].items() if v.get("reason") == SOURCE_CHANGED}
    deck = st.get("deck") if isinstance(st.get("deck"), dict) else None
    if deck is None and not sus:
        return
    if deck is None:  # a folder store (no deck page): the list to rewrite all the same
        deck = st["deck"] = {}
    flags = [
        e
        for e in deck.get("rewrite") or []
        if isinstance(e, dict) and e.get("reason") != SOURCE_CHANGED
    ]
    deck["rewrite"] = [
        dict({"fact": f}, **sus[f])
        for f in sorted(sus, key=lambda f: (str(sus[f].get("session") or ""), f))
    ] + flags


def note_card_sources(st, released, plan, today):
    """`save`: the released cards into the ledger's index of what each cites (a card without a
    guideline leaves it); a card released again (a rewrite) is no longer suspended. `checked`: the
    day the round was prepared, when its checker verified the cards (the day of the save for a round
    written at the session)."""
    if not released:
        return
    made = parse_date(((plan or {}).get("prepared") or {}).get("made")) or today
    led = card_ledger(st)
    for c in released:
        led["suspended"].pop(c["fact"], None)
        if c.get("guideline"):
            led["cites"][c["fact"]] = {
                "guideline": c["guideline"],
                "checked": iso(min(made, today)),
                "session": c.get("session"),
                "topic": c.get("topic"),
                "subtopic": c.get("subtopic"),
                "tags": list(c.get("tags") or []),
            }
        else:
            led["cites"].pop(c["fact"], None)
    put_card_ledger(st, led)


def changed_card_sources(st, idx):
    """The cards whose guideline the records `idx` (effective: central and the learner's) say has
    moved on: superseded (a successor down the chain), or changed in place after the card was
    checked (the finding's `since`). {fact: what the suspension records}."""
    out = {}
    for fact, e in card_ledger(st)["cites"].items():
        tag = e.get("guideline")
        r = idx.get(tag) or {}
        since = r.get("since") or r.get("last_checked")
        if r.get("status") == "superseded" and r.get("superseded_by"):
            pass
        elif not (r.get("status") == "changed" and since and since > str(e.get("checked") or "")):
            continue
        out[fact] = {
            "reason": SOURCE_CHANGED,
            "session": e.get("session"),
            "guideline": tag,
            "status": r["status"],
            "now": current_tag(tag, idx),
            "since": since,
            "topic": e.get("topic"),
            "subtopic": e.get("subtopic"),
            "tags": e.get("tags") or [],
        }
    return out


def record_card_suspensions(st, idx, complete=True):
    """The suspensions for a changed source, recorded in the ledger from the records `idx`: every card
    citing a guideline they say moved on is suspended, and one whose finding was taken back (a later
    check) is no longer. `complete`: `idx` holds the learner's records too; without them (the records
    file not read) nothing is lifted. Another reason (#106's flag) is left as it is. Returns counts
    ({suspended, new, lifted}), or None when no released card cites a guideline."""
    led = card_ledger(st)
    if not led["cites"] and not led["suspended"]:
        return None
    before = {f for f, v in led["suspended"].items() if v.get("reason") == SOURCE_CHANGED}
    found = changed_card_sources(st, idx)
    keep = {
        f: v
        for f, v in led["suspended"].items()
        if v.get("reason") != SOURCE_CHANGED or not complete
    }
    for f, v in found.items():
        if f not in keep or keep[f].get("reason") == SOURCE_CHANGED:
            keep[f] = v
    led["suspended"] = keep
    put_card_ledger(st, led)
    now = {f for f, v in keep.items() if v.get("reason") == SOURCE_CHANGED}
    return {"suspended": len(now), "new": len(now - before), "lifted": len(before - now)}


def suspend_for_records(work, info, st, doc=None):
    """`finish-prepare`: the suspensions from the records as they stand once the round's tag results
    are filed (`doc`, or the store's records file read now; the shipped central records always).
    Returns record_card_suspensions' counts, or None."""
    if not card_ledger(st)["cites"] and not card_ledger(st)["suspended"]:
        return None
    complete = True
    if doc is None:
        doc, _ = load_guidelines(work, info, st) if blueprint_tags(st) else (None, None)
        complete = doc is not None
    return record_card_suspensions(st, guideline_records(effective_guidelines(st, doc)), complete)


def moved_card_sources(work, info, st):
    """`prepare`: the cards the records read now (central, and the learner's if read) say rest on a
    guideline that moved on, before `finish-prepare` records them (changed_card_sources), with
    the records, so that the rewrite can say what changed; ({}, {}) when no card cites one."""
    if not card_ledger(st)["cites"]:
        return {}, {}
    doc = load_guidelines(work, info, st)[0] if blueprint_tags(st) else None
    recs = guideline_records(effective_guidelines(st, doc))
    return changed_card_sources(st, recs), recs


def source_rewrite(fact, v, e, recs=None):
    """One entry of the plan's `cards_rewrite` for a card set aside for a changed source (#108):
    `v` its suspension, `e` its line of the index (`cards.cites`), `recs` the records read now."""
    r = (recs or {}).get(v.get("guideline")) or {}
    out = {
        "fact": fact,
        "reason": v.get("reason") or SOURCE_CHANGED,
        "tags": list(v.get("tags") or e.get("tags") or []),
        "topic": v.get("topic") or e.get("topic"),
        "subtopic": v.get("subtopic") or e.get("subtopic"),
        "guideline": v.get("guideline"),
        "now": v.get("now") or v.get("guideline"),
        "status": v.get("status"),
        "since": v.get("since"),
    }
    if r.get("note") or r.get("source"):
        out.update(note=r.get("note"), record_source=r.get("source"))
    return out


def deck_suspensions(st):
    """What the deck sets aside, as `cards/suspended.json` lists it: per suspended card its deck id,
    fact key, the round of the version suspended (a rewritten card, from a later round, is not) and
    the reason."""
    return [
        {"id": deck_card_id(f), "fact": f, "session": v.get("session"), "reason": v.get("reason")}
        for f, v in sorted(card_ledger(st)["suspended"].items())
        if v.get("reason") == SOURCE_CHANGED
    ]


def sent_suspensions(suspended):
    """The suspensions as the ledger's `deck.suspended` keeps them, to tell whether a close has
    something new to send: `<deck id>@<round>`."""
    return sorted("%s@%s" % (x["id"], x.get("session")) for x in suspended)


def deck_suspend_owed(st):
    """`save`, page store with a deck: how many suspensions (or lifts) the deck has not been sent
    yet; the close then has a deck step even without cards (deck.md)."""
    led = deck_ledger(st)
    if not led["url"]:
        return 0
    now, sent = set(sent_suspensions(deck_suspensions(st))), set(led.get("suspended", []))
    replies = set(sent_replies(deck_replies(st))) - set(led.get("replies_sent") or [])
    return len(now ^ sent) + len(replies)


# ---------------------------------------------------------------- cards from past rounds (#110)
#
# A learner whose rounds were played before cards existed can have cards written once for the
# past items that matter most: those on an OPEN GAP, and those of a RECURRING DECISION (the same
# sub-topic, or the same topic where the items name none, tested in BACKFILL_RECURRING_ROUNDS
# rounds or more). An item qualifies only when its round's session document holds its stem and
# its key as revealed (the part as presented and the feedback as sent); a basis question, an item
# of a round that released cards already, of a topic the learner stopped or that left the
# blueprint, does not. `backfill` selects them from the ledger and the session documents alone:
# never the prepared round, never the next round's plan, so it reveals nothing of what is to come
# (the cards carry no gap mark either). The author writes the cards (references/author_backfill.md),
# the checker gives each its verdict as for a round (evidence_check.md §8), `finish-backfill`
# releases the verified ones under the fact-key rules of #105 and the caps of #113, and sends them
# to the deck (page store) behind the rounds' new cards, or as an Anki file. Once only: the ledger
# keeps `card_backfill`; a second run adds nothing.

BACKFILL_ID = "backfill"  # its "round" in card_facts and in the deck's index
BACKFILL_ITEM = "BACKFILL"  # a released backfill card's `item`
BACKFILL_DIR = "backfill"  # in the work folder: plan, sources, kit, evidence
BACKFILL_KIT = "kit_backfill.md"
BACKFILL_EVIDENCE = "evidence_backfill.md"
BACKFILL_RECURRING_ROUNDS = 3  # a decision tested in this many rounds or more recurs
BACKFILL_PER_DECISION = 2  # the most recent items taken per gap or recurring decision
BACKFILL_ITEMS_MAX = 20  # items one backfill writes cards for
BACKFILL_CARDS_MAX = {"full": 40, "economy": 20}  # cards in all, by usage mode


def backfill_path(work, *parts):
    return os.path.join(work, BACKFILL_DIR, *parts)


def past_items(st):
    """Every recorded item, oldest round first: {session, date, n, type, topic, subtopic, stem,
    basis, mastery}."""
    out = []
    for s in st["previous"] + st["sessions"]:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        for n, it in enumerate(s.get("items") or []):
            if not isinstance(it, dict):
                continue
            out.append(
                {
                    "session": s["id"],
                    "date": str(s.get("date") or ""),
                    "n": n,
                    "type": "case" if is_case(it) else it.get("type"),
                    "topic": it.get("topic"),
                    "subtopic": it.get("subtopic"),
                    "stem": it.get("stem") or it.get("stem_summary"),
                    "basis": it.get("basis") is True,
                    "mastery": it.get("mastery"),
                }
            )
    return out


def backfill_candidates(st):
    """The past items a backfill may write cards for, in order (open gaps first, oldest gap first;
    then recurring decisions, most often tested first), each {item, why: "gap" | "recurring",
    gap: the gap's description or None}, and the counts of the items left out by the ledger alone
    (`basis`, `carded`: its round released cards, `topic`: stopped or no longer in the blueprint).
    Reads the ledger only: never the prepared round or a plan."""
    carded = {x for sids in card_fact_index(st).values() for x in sids}
    live, bpt = bp_live_topics(st), bp_topics(st)
    skipped, items = {"basis": 0, "carded": 0, "topic": 0}, []
    for it in past_items(st):
        tid = it["topic"]
        t = st["topics"].get(tid) if isinstance(tid, str) else None
        if it["basis"]:
            skipped["basis"] += 1
        elif it["session"] in carded:
            skipped["carded"] += 1
        elif not tid or (tid in bpt and tid not in live) or (t or {}).get("stopped"):
            skipped["topic"] += 1
        else:
            items.append(it)
    picked, seen = [], set()

    def take(group, why, gap=None):
        for it in sorted(group, key=lambda x: (x["date"], x["session"], x["n"]), reverse=True)[
            :BACKFILL_PER_DECISION
        ]:
            k = (it["session"], it["n"])
            if k not in seen:
                seen.add(k)
                picked.append({"item": it, "why": why, "gap": gap})

    for g in sorted(
        (g for g in st["gaps"] if isinstance(g, dict)),
        key=lambda g: (str(g.get("opened") or g.get("date") or ""), str(g.get("id") or "")),
    ):
        since = str(g.get("opened") or g.get("date") or "")
        take(
            [
                it
                for it in items
                if it["topic"] == g.get("topic")
                and it["date"] >= since
                and (not g.get("subtopic") or not it["subtopic"] or it["subtopic"] == g["subtopic"])
            ],
            "gap",
            g.get("gap"),
        )
    groups = {}
    for it in items:
        groups.setdefault((it["topic"], it["subtopic"] or ""), []).append(it)

    def mean(v):
        ms = [x["mastery"] for x in v if isinstance(x["mastery"], (int, float))]
        return sum(ms) / len(ms) if ms else 0

    recurring = [
        (k, v)
        for k, v in groups.items()
        if len({x["session"] for x in v}) >= BACKFILL_RECURRING_ROUNDS
    ]
    for k, v in sorted(
        recurring, key=lambda kv: (-len({x["session"] for x in kv[1]}), mean(kv[1]), kv[0])
    ):
        take(v, "recurring")
    return picked, skipped


def transcript_parts(text):
    """{heading in lower case: its text} of a session document's transcript (`### ` headings)."""
    out, key = {}, None
    for line in str(text or "").splitlines():
        if line.startswith("### "):
            key = line[4:].strip().lower()
            out[key] = []
        elif key is not None:
            out[key].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def stored_key_and_stem(doc, typ):
    """Does session document `doc` hold an item of type `typ` with its stem and its key? Yes when
    its transcript has the part as presented ("Questions — as presented", or "Case — as presented"
    for the case) and the feedback as sent ("Feedback (as sent)", or for a short question also
    "Feedback — questions (as sent)"), neither empty, "None." nor a summary in place of the text."""
    parts = transcript_parts((doc or {}).get("transcript"))

    def has(*starts):
        return any(
            k.startswith(s) and v and v != "None." and not v.startswith("[Not reproduced verbatim")
            for k, v in parts.items()
            for s in starts
        )

    if typ == "case":
        return has("case — as presented") and has("feedback (as sent)")
    return has("questions — as presented") and has("feedback (as sent)", "feedback — questions")


def backfill_lint(text, plan, known):
    """The cards of a backfill kit, checked as a round's are (rule 13): ([card], [problems]), the
    problems naming the card's number and item id only. A card must name an item of the plan, hold
    its topic among its tags, keep to its item's cap and the plan's total, carry a fact key no card
    of the learner has (`known`) and that no other card of the kit repeats; a backfill writes new
    facts only, never an update."""
    items = {i["id"]: i for i in (plan or {}).get("items") or [] if isinstance(i, dict)}
    caps = (plan or {}).get("card_caps") or card_caps()
    cards, problems = parse_cards(text, BACKFILL_KIT)
    per, facts = {}, {}
    for c in cards:
        flaws = card_flaws(c)
        it = items.get(c["item"])
        if it is None:
            flaws.append("it names %s, which is not an item of the backfill plan" % c["item"])
        else:
            c.update(
                type=it.get("type"),
                topic=it.get("topic"),
                subtopic=it.get("subtopic"),
                session=it.get("session"),
                round_date=it.get("date"),
            )
            if it.get("topic") not in (c.get("tags") or []):
                flaws.append("'tags' does not hold its item's topic id")
        if c.get("update") is not None:
            flaws.append("a card from past rounds writes a new fact: leave 'update' out")
        c["_flaws"] = flaws
        if flaws:
            problems.append(
                "%s, card %d (%s): %s" % (BACKFILL_KIT, c["n"], c["item"], "; ".join(flaws))
            )
        elif c["fact"] in known:
            c["_repeat"] = True
            problems.append(
                "%s, card %d (%s): the learner already has a card with this fact key (the plan's "
                "`card_facts`): write only new facts (rule 13)" % (BACKFILL_KIT, c["n"], c["item"])
            )
        if it is not None:
            per.setdefault(c["item"], []).append(c)
        if c.get("fact"):
            facts.setdefault(c["fact"], []).append("card %d" % c["n"])
    for kid, mine in per.items():
        cap = caps.get(items[kid].get("type"))
        if cap is not None and len(mine) > cap:
            problems.append(
                "%s, item %s: %d cards, at most %d for its type (rule 13)"
                % (BACKFILL_KIT, kid, len(mine), cap)
            )
    for where in facts.values():
        if len(where) > 1:
            problems.append(
                "one fact key on %d cards (%s): one fact key, one card (rule 13)"
                % (len(where), ", ".join(where))
            )
    most = (plan or {}).get("max_cards")
    if isinstance(most, int) and len(cards) > most:
        problems.append("%s: %d cards, at most %d in all" % (BACKFILL_KIT, len(cards), most))
    return cards, problems


def backfill_release(cards, evidence, plan, today, caps=None, most=None):
    """The verified cards of a backfill, in CARD_SHAPE with `backfill` true, ordered by the round
    they come from (never by why the item was chosen), the counts: released, dropped, unchecked,
    repeated, left_out (malformed or over a cap), and how many of `repeated` were a second card on
    a fact key already released in this backfill (the first kept, as `release_cards` does, #114).
    `caps` (per item, by type) and `most` (in all) default to the plan's."""
    caps = caps or (plan or {}).get("card_caps") or card_caps()
    most = (plan or {}).get("max_cards") or 0 if most is None else most
    counts = dict.fromkeys(("released", "dropped", "unchecked", "repeated", "left_out"), 0)
    taken, out, facts_out, twice = {}, [], set(), 0
    for c in cards:
        if c["_flaws"]:
            counts["left_out"] += 1
            continue
        if c.get("_repeat"):
            counts["repeated"] += 1
            continue
        if c["fact"] in facts_out:  # one fact key, one card: the first released is kept
            counts["repeated"] += 1
            twice += 1
            continue
        taken[c["item"]] = taken.get(c["item"], 0) + 1
        if taken[c["item"]] > caps.get(c.get("type"), taken[c["item"]]) or len(out) >= most:
            counts["left_out"] += 1
            continue
        v = card_verdict(evidence, c["fact"])
        if v["verdict"] != "verified":
            counts["dropped" if v["verdict"] == "dropped" else "unchecked"] += 1
            continue
        tags = list(c["tags"])
        if c.get("subtopic") and c["subtopic"] not in tags:
            tags.append(c["subtopic"])
        card = {
            "fact": c["fact"],
            "item": BACKFILL_ITEM,
            "type": c.get("type"),
            "topic": c.get("topic"),
            "subtopic": c.get("subtopic"),
            "tags": tags,
            "context": c["context"],
            "cloze": c["cloze"],
            "source": v["source"],
            "date": v["date"],
            "guideline": c.get("guideline"),
            "status": "verified",
            "from_gap": False,
            "gap": None,
            "session": c.get("session"),
            "released": iso(today),
            "update": False,
            "requested": False,
        }
        facts_out.add(c["fact"])
        out.append(
            dict(
                {k: card[k] for k in CARD_SHAPE},
                backfill=True,
                _order=(str(c.get("round_date") or ""), str(c.get("session") or ""), c["n"]),
            )
        )
    out.sort(key=lambda x: x["_order"])
    for c in out:
        c.pop("_order")
    counts["released"] = len(out)
    return out, counts, twice


def backfill_under_way(work):
    """A round is under way in this work folder (its plan or sealed files, no record yet)."""
    return any(in_work(work, n) for n in SEALED_FILES + (PLAN_FILE, ANSWERS_FILE)) and not in_work(
        work, RECORD_FILE
    )


def cmd_backfill(args):
    """Cards from past rounds (#110): select the past items, write the author's plan and the
    rounds' transcripts into W/backfill/; `--lint`: the author's check of the kit it wrote."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    if args.lint:
        plan_path = backfill_path(work, PLAN_FILE)
        if not os.path.isfile(plan_path):
            die(
                "no backfill plan in %s: run `backfill --work %s` first"
                % (backfill_path(work), work)
            )
        plan = load_json(plan_path)
        cards, problems = backfill_lint(
            read_text(backfill_path(work, BACKFILL_KIT))
            if os.path.isfile(backfill_path(work, BACKFILL_KIT))
            else "",
            plan,
            plan_fact_keys(plan) or set(),
        )
        print(json.dumps({"ok": not problems, "cards": len(cards), "problems": problems}, indent=1))
        return 1 if problems else 0
    refuse_newer(st, work)

    def nothing(why, **more):
        print(json.dumps(dict({"ok": True, "backfill": False, "why": why}, **more), indent=1))

    if caps_off(card_caps(st)):
        return nothing("flashcards_off")
    if isinstance(st.get("card_backfill"), dict):
        return nothing("done", date=st["card_backfill"].get("date"))
    if backfill_under_way(work):
        die(
            "a round is under way in this work folder: run the backfill in a job of its own (`open`)"
        )
    picked, skipped = backfill_candidates(st)
    picked = picked[: BACKFILL_ITEMS_MAX * 2]
    sids = []
    for p in picked:
        if p["item"]["session"] not in sids:
            sids.append(p["item"]["session"])
    missing = [s for s in sids if not store_file(work, info, session_path(s))]
    if missing and not args.read:
        print(
            json.dumps(
                {
                    "ok": True,
                    "backfill": True,
                    "ready": False,
                    "read": [session_path(s) for s in missing],
                    "next": "read these session documents from the store into the store copy, then run "
                    "`backfill --work W --read` (a document the store does not hold is skipped)",
                },
                indent=1,
            )
        )
        return 0
    skipped.update(no_document=0, no_key=0)
    chosen, docs = [], {}
    for p in picked:
        if len(chosen) >= BACKFILL_ITEMS_MAX:
            break
        it = p["item"]
        if it["session"] not in docs:
            path = store_file(work, info, session_path(it["session"]))
            docs[it["session"]] = load_json(path) if path else None
        doc = docs[it["session"]]
        if doc is None:
            skipped["no_document"] += 1
        elif doc.get("cards"):
            skipped["carded"] += 1
        elif not stored_key_and_stem(doc, it["type"]):
            skipped["no_key"] += 1
        else:
            chosen.append(p)
    if not chosen:
        return nothing("nothing_eligible", skipped=skipped)
    folder = backfill_path(work)
    if os.path.isdir(folder):
        shutil.rmtree(folder)  # a new selection: nothing of an earlier one is kept
    os.makedirs(os.path.join(folder, "sources"))
    bpt = bp_topics(st)
    items = []
    for k, p in enumerate(chosen, 1):
        it = p["item"]
        src = os.path.join("sources", "%s.md" % it["session"])
        if not os.path.isfile(os.path.join(folder, src)):
            with open(os.path.join(folder, src), "w", encoding="utf-8") as fh:
                fh.write(str(docs[it["session"]].get("transcript") or ""))
        tid = it["topic"]
        items.append(
            {
                "id": "B%02d" % k,
                "session": it["session"],
                "date": it["date"],
                "type": it["type"],
                "topic": tid,
                "label": (bpt.get(tid) or st["topics"].get(tid) or {}).get("label"),
                "subtopic": it["subtopic"],
                "stem": it["stem"],
                "why": p["why"],
                "gap": p["gap"],
                "source": src,
            }
        )
    caps = card_caps(st)
    cfg = st["config"]
    plan = {
        "kind": "card_backfill",
        "made": iso(today),
        **guideline_context(st),
        "lab_units": cfg["lab_units"],
        "blood_gas_units": cfg["blood_gas_units"],
        "card_caps": caps,
        "max_cards": BACKFILL_CARDS_MAX[usage_mode(cfg)],
        "card_facts": card_facts_for_author(st),
        "items": items,
        "work": os.path.abspath(work),  # for the author's check: `backfill --work <work> --lint`
        "write": os.path.abspath(os.path.join(folder, BACKFILL_KIT)),
        "evidence": os.path.abspath(os.path.join(folder, BACKFILL_EVIDENCE)),
    }
    save_json(plan, os.path.join(folder, PLAN_FILE))
    print(
        json.dumps(
            {
                "ok": True,
                "backfill": True,
                "ready": True,
                "items": len(items),
                "rounds": len({i["session"] for i in items}),
                "max_cards": plan["max_cards"],
                "skipped": skipped,
                "plan": os.path.abspath(os.path.join(folder, PLAN_FILE)),
                "kit": plan["write"],
                "evidence": plan["evidence"],
            },
            indent=1,
        )
    )
    return 0


def cmd_finish_backfill(args):
    """Release the backfill's verified cards: the fact-key index, the ledger's `card_backfill`,
    the Anki file and, for a page store, the deck's files (`--deck` as at the close)."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    refuse_newer(st, work)
    if caps_off(card_caps(st)):
        die("flashcards are off in the learner's settings: no cards from past rounds")
    made = st.get("card_backfill")
    # once per learner: only this job may run it again (the same result); another job, one that
    # ran on an older read of the store and is applied again on the new one, adds nothing
    if isinstance(made, dict) and made.get("job") != info.get("job"):
        die(
            "cards from past rounds were made on %s already: running it again adds nothing"
            % made.get("date")
        )
    plan_path = backfill_path(work, PLAN_FILE)
    if not os.path.isfile(plan_path):
        die("no backfill plan in %s: run `backfill --work %s` first" % (backfill_path(work), work))
    plan = load_json(plan_path)
    kit = (
        read_text(backfill_path(work, BACKFILL_KIT))
        if os.path.isfile(backfill_path(work, BACKFILL_KIT))
        else ""
    )
    if not kit.strip():
        die(
            "%s is missing or empty: start the author (references/author_backfill.md) first"
            % BACKFILL_KIT
        )
    evidence = (
        read_text(backfill_path(work, BACKFILL_EVIDENCE))
        if os.path.isfile(backfill_path(work, BACKFILL_EVIDENCE))
        else ""
    )
    if not evidence.strip():
        die(
            "%s is missing or empty: start the checker on %s first"
            % (BACKFILL_EVIDENCE, BACKFILL_KIT)
        )
    deck = deck_input(args.deck)
    cards, problems = backfill_lint(kit, plan, card_fact_keys(st, exclude=BACKFILL_ID))
    # the verdicts that matter: those of the cards that can be released (a card left out by the
    # lint, or on a fact the learner has, needs none)
    checks = card_checks([c for c in cards if not c["_flaws"] and not c.get("_repeat")], evidence)
    if cards_need_recheck(checks) and not args.revised:
        print(
            json.dumps(
                {
                    "ok": True,
                    "released": False,
                    "recheck": [BACKFILL_EVIDENCE],
                    "cards": {
                        k: checks[k]
                        for k in (
                            "cards",
                            "verified",
                            "dropped",
                            "missing",
                            "out_of_form",
                            "untried",
                            "unreached",
                        )
                    },
                    "next": "start the checker once more with the same prompt, then run finish-backfill "
                    "again with --revised",
                },
                indent=1,
            )
        )
        return 0
    # the caps of the usage mode in force now (the settings may have changed since `backfill`)
    most = BACKFILL_CARDS_MAX[usage_mode(st["config"])]
    if isinstance(plan.get("max_cards"), int):
        most = min(most, plan["max_cards"])
    released, counts, twice = backfill_release(
        cards, evidence, plan, today, caps=card_caps(st), most=most
    )
    page = store_kind(info) == "page"
    if page and released and deck is None:
        die(
            "a page store sends the cards to the deck: pass --deck as at the close (references/deck.md §2)"
        )
    warnings = []
    if problems:
        warnings.append(
            "%d problem(s) in %s (rule 13): those cards were left out"
            % (len(problems), BACKFILL_KIT)
        )
    if counts["dropped"] or counts["unchecked"]:
        warnings.append(
            "%d card(s) not released: dropped by the source check or without a verdict"
            % (counts["dropped"] + counts["unchecked"])
        )
    if twice:
        warnings.append(
            "%d card(s) were not released: their fact key is on a card released earlier in this "
            "backfill; the first was kept (one fact key, one card: references/standards_cards.md, "
            "rule 13)" % twice
        )
    note_card_facts(st, BACKFILL_ID, released)
    note_card_sources(
        st, released, None, today
    )  # a card resting on a guideline is suspended if it changes (#108)
    st["card_backfill"] = {
        "date": iso(today),
        "items": len(plan.get("items") or []),
        "cards": len(released),
        "job": info.get("job"),
    }
    out = {"ok": True, "released": True, "cards": counts}
    if released:
        os.makedirs(os.path.join(work, ANKI_DIR), exist_ok=True)
        anki = os.path.abspath(os.path.join(work, ANKI_DIR, ANKI_FILE % BACKFILL_ID))
        with open(anki, "w", encoding="utf-8", newline="") as fh:
            fh.write(anki_text(released))
        out["anki"] = anki
        if page:
            sent = write_deck(work, info, st, BACKFILL_ID, released, deck, today)
            if sent is not None:
                out["deck"] = sent
    if warnings:
        out["warnings"] = warnings
    # the prepared round stays: a card it holds on a fact now carded is not released at its save
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL, indent=1)


# ---------------------------------------------------------------- the work folder
#
# One job is worked on in one scratch folder: a round, or a settings change, a theme change,
# a review, or preparing the next round. `open` (or `start --store`) notes there where the
# local copy of the learner's store is; from then on every command needs only `--work`.
#
# Every file there has a fixed name: WORK_FILES (with the command tables, above) says which
# command writes each and who reads it.
#
# The current ledger of a job is the one in the publish set, or the one read while nothing
# has been written. Any other store file is looked up in the publish set first, then in the
# store copy.

WORK_FILE = "work.json"  # written by open/start: the store copy, the ledger read, the page settings
LATE_KEY = "late_reflection"  # work.json: the last saved round's reflection offered before a round (turn.py)
ANSWERS_FILE = "answers.md"  # written by answer, one block per part
ANSWER_PARTS = ("questions", "case", "final", "notes", "reflection")
SEALED_FILES = ("sealed_questions.md", "sealed_case.md")
STAGE2_FILE = "stage2.md"  # Stage 2 exactly as sent
FEEDBACK_QUESTIONS_FILE = "feedback_questions.md"
FEEDBACK_FILE = "feedback.md"
ROUND_FILE = "round.json"
REFLECTION_FILE = "reflection.json"
PART_A_FILE = "A.md"  # written by save: part A as it went into the session document
PART_B_FILE = "B.md"
CLOSE_FROM_FILE = "close_from.json"  # written by close: the round as it stood before its reflection (close can run again)
OLD_WORK_FILES = (
    "before_save.json",
    "before_close.json",
)  # what 5.0 kept to run save and close again
VERIFY_FILE = "verify.json"
LEDGER_READ_FILE = "ledger_read.json"  # written by open/start on a folder store: the ledger as read
TIMES_FILE = "times.json"  # written by every step of a round: when it happened (issue #47)
PUBLISH_DIR = "publish"
PUBLISH_FILE = "publish.json"
KEPT_DIR = "kept"  # the log documents this job published, for a rebase (issue #57)
STEPS_DIR = "steps"  # the files a step was given, as it was given them
EARLIER_DIR = "earlier"
# what one round leaves in the work folder, and what a whole job leaves
ROUND_FILES = (
    PREPARED_FILES
    + (
        ANSWERS_FILE,
        STAGE2_FILE,
        FEEDBACK_QUESTIONS_FILE,
        FEEDBACK_FILE,
        ROUND_FILE,
        RECORD_FILE,
        REFLECTION_FILE,
        PART_A_FILE,
        PART_B_FILE,
        CLOSE_FROM_FILE,
        VERIFY_FILE,
        PLAN_FILE,
        TIMES_FILE,
        NEXT_DIR,
        ANKI_DIR,
        REQUEST_FILE,
        REQUEST_EVIDENCE,
    )
    + OLD_WORK_FILES
)
JOB_FILES = ROUND_FILES + (
    BACKFILL_DIR,
    WORK_FILE,
    PUBLISH_FILE,
    PUBLISH_DIR,
    KEPT_DIR,
    STEPS_DIR,
    LEDGER_READ_FILE,
)
REFLECTION_HEADING_RE = re.compile(r"^###\s+Reflection\b", re.M)
ANSWER_MARK_RE = re.compile(r"<!--\s*/?\s*answers\b")
# The write order of the publish set: log entries before the page file that lists them, the
# ledger last, so an interrupted write never leaves a ledger that points at a missing file.
PUBLISH_FIRST = ("data/sessions/", "data/reviews/", "data/testing/")
PUBLISH_LAST = (PAGE_PATH, "index.html", GUIDELINES_PATH, PREPARED_PATH, STATE_PATH)


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def work_info(work):
    """What `open` noted in the work folder ({} when no job was opened there)."""
    path = os.path.join(work, WORK_FILE)
    info = load_json(path) if os.path.isfile(path) else {}
    return info if isinstance(info, dict) else {}


def job(args):
    """(work folder, what `open` noted there) for a command that works on an open job."""
    work = args.work
    info = work_info(work)
    if not info:
        die(
            "no job is open in the work folder %s: read the store into a folder and run `open --work %s "
            "--store DIR` first (`start --work %s --store DIR` for a round)" % (work, work, work)
        )
    return work, info


def in_work(work, name):
    """The path of a file in the work folder, or None when it is not there."""
    path = os.path.join(work, name) if work else None
    return path if path and os.path.isfile(path) else None


def store_copy_file(store, rel):
    """A store file in a local copy of the store: at its store path, or flat (the data/ folder
    left out, or the bare file name), as a read tool may have saved it."""
    if not store:
        return None
    cands = [os.path.join(store, *rel.split("/"))]
    if rel.startswith("data/"):
        cands.append(os.path.join(store, *rel.split("/")[1:]))
    cands.append(os.path.join(store, os.path.basename(rel)))
    return next((p for p in cands if os.path.isfile(p)), None)


def store_file(work, info, rel):
    """The newest version this job has of a store file: the publish set's, else what a rebase put
    back in <work>/kept/, else the store copy's, else None."""
    mine = in_work(work, os.path.join(PUBLISH_DIR, *rel.split("/"))) or in_work(
        work, os.path.join(KEPT_DIR, *rel.split("/"))
    )
    if mine:
        return mine
    found = (info.get("found") or {}).get(rel)
    path = (found if found and os.path.isfile(found) else None) or store_copy_file(
        info.get("store"), rel
    )
    if path and rel.startswith(STORE_DIRS) and work:
        # a log document as this job first read it (<work>/steps/0/): a rebase starts from it, not from
        # the store's copy, which a write of this job that stopped half-way may already have changed
        first = os.path.join(work, STEPS_DIR, "0", *rel.split("/"))
        if not os.path.isfile(first):
            os.makedirs(os.path.dirname(first), exist_ok=True)
            shutil.copyfile(path, first)
    return path


def current_ledger(work, info):
    """(ledger, its path): the ledger in the publish set, else the ledger as it was read."""
    path = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/"))) or info.get("state")
    if not path or not os.path.isfile(path):
        die(
            "no ledger in the work folder %s: run `open --work %s --store DIR` on a fresh read of the store "
            "(for a new learner: `init --work %s …`)" % (work, work, work)
        )
    return make_current(load_json(path)), path


def has_session(st, sid):
    return any(s.get("id") == sid for s in st["sessions"] + st["previous"])


def publish_path(work, rel):
    path = os.path.abspath(os.path.join(work, PUBLISH_DIR, *rel.split("/")))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def publish_json(work, rel, obj):
    """Put a JSON document into the publish set at its store path; returns the local path."""
    path = publish_path(work, rel)
    save_json(obj, path)
    return path


def publish_text(work, rel, text):
    path = publish_path(work, rel)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def publish_order(rel):
    if rel in PUBLISH_LAST:
        return (2, PUBLISH_LAST.index(rel), rel)
    return (0 if rel.startswith(PUBLISH_FIRST) else 1, 0, rel)


def publish_set(work, info):
    """Rebuild the manifest (<work>/publish.json) from what the publish set holds and return its
    files, [{"as": store path, "path": local file}], in write order: the ledger last."""
    root = os.path.join(work, PUBLISH_DIR)
    rels = []
    for folder, _, names in os.walk(root):
        for n in names:
            if not n.startswith("."):
                rels.append(os.path.relpath(os.path.join(folder, n), root).replace(os.sep, "/"))
    files = [
        {"as": rel, "path": os.path.abspath(os.path.join(root, *rel.split("/")))}
        for rel in sorted(rels, key=publish_order)
    ]
    save_json({"version": info.get("version"), "files": files}, os.path.join(work, PUBLISH_FILE))
    return files


def published(work, info, out):
    """Add the whole publish set to what a writing command prints: `files` in write order and
    `publish`, the manifest's path. Whoever carries files to the store publishes all of it."""
    note_step(work, info)
    out["files"] = publish_set(work, info)
    out["publish"] = os.path.abspath(os.path.join(work, PUBLISH_FILE))
    return out


def publish_page(work, info, st, session=None, review=None, fresh=False):
    """Put the page file for the ledger `st` into the publish set (with a new or changed session
    or review document, which is put there too). The lists of past sessions and reviews are
    carried on from the page file this job has (`fresh`: from nothing but the ledger)."""
    lists = page_lists(
        None if fresh else store_file(work, info, PAGE_PATH),
        None if fresh else store_file(work, info, OLD_INDEX_PATH),
    )
    if session:
        publish_json(work, session_path(session["id"]), session)
        page_put_session(lists, session)
    if review:
        publish_json(work, review_path(review["date"]), review)
        page_put_review(lists, review)
    return publish_json(work, PAGE_PATH, page_doc(st, lists))


def publish_ledger(
    work, info, st, out, session=None, review=None, empty_prepared=False, fresh_page=False
):
    """Put the ledger `st` into the publish set with what goes with it: the page file (with a new
    session or review document, which is put there too), an emptied prepared round when the
    change makes the prepared one unusable, and the page if the learner's is out of date.
    The ledger is stamped with this engine's version and format; one of a newer format is refused
    (refuse_newer), with nothing written. Notes `page_upgraded` and warnings in `out`; returns
    the ledger's local path."""
    refuse_newer(st, work)  # before any file goes into the publish set
    stamp_ledger(st)
    add_token(st, info)
    path = publish_json(work, STATE_PATH, st)
    publish_page(work, info, st, session=session, review=review, fresh=fresh_page)
    if empty_prepared:
        publish_json(work, PREPARED_PATH, {"v": 1, "empty": True})
    warnings = []
    up = page_upgrade(work, info, warnings)
    if up:
        out["page_upgraded"] = up
    if warnings:
        out["warnings"] = list(out.get("warnings") or []) + warnings
    return path


# ---------------------------------------------------------------- the commit step (issue #85)
#
# A command that writes the ledger changes it in memory and says what kind of change it was: one
# that can alter what a round contains (ROUND) or one that cannot (NEUTRAL: CONTENT_NEUTRAL_*, the
# review's date, a position note, the guideline records). From that alone the commit step counts
# the generation (content_gen moves only with ROUND), dates the ledger, compacts it (`log`: the
# change touched the log), puts it into the publish set with its page file and, for ROUND, an
# emptied prepared round; then the step's token and journal entry, the publish set and the output.

NEUTRAL, ROUND = "neutral", "round"


def count_write(st, today, alters, log=False):
    """The ledger's side of a write: compacted when the change touched the log (`log`), one
    generation on (the generation a prepared round is tied to only for a ROUND change), dated
    `today`. Returns the new generation."""
    if log:
        compact(st)
    bump_gen(st, content=alters != NEUTRAL)
    st["updated"] = iso(today)
    return st["gen"]


def write_ledger(
    work,
    info,
    st,
    today,
    alters,
    out=None,
    log=False,
    session=None,
    review=None,
    keep_prepared=False,
    fresh_page=False,
    counted=False,
):
    """Count the write (count_write) and put the ledger into the publish set with what goes with it
    (publish_ledger): the page file, a new or changed session or review document, an emptied
    prepared round for a ROUND change (`keep_prepared`: `close` only, see cmd_close). `out`: what
    the command reports, or a function making it once the generation is counted (called before
    any file goes into the publish set); publish_ledger notes the page's state in it. `counted`:
    the write was counted already (record_round and reflect_round count it, since what they report
    carries the generation). Returns (the ledger's local path, out)."""
    if not counted:
        count_write(st, today, alters, log)
    out = out() if callable(out) else ({} if out is None else out)
    path = publish_ledger(
        work,
        info,
        st,
        out,
        session=session,
        review=review,
        empty_prepared=alters == ROUND and not keep_prepared,
        fresh_page=fresh_page,
    )
    return path, out


def put_guidelines(work, st, doc, today):
    """The guideline check records into the publish set, a generation on, the ledger noting that
    generation (`guidelines_gen`); the ledger is written with them, as a NEUTRAL change."""
    refuse_newer(st, work)  # before any file goes into the publish set
    doc["gen"] = max(int(doc.get("gen") or 0), int(st.get("guidelines_gen") or 0)) + 1
    doc["updated"] = iso(today)
    doc["region"] = guideline_context(st)["guideline_region"]
    publish_json(work, GUIDELINES_PATH, doc)
    st["guidelines_gen"] = doc["gen"]


def written(out, path):
    """A `then` for commit: the ledger's local path and size added to what the command reports."""
    out.update({"out": path, "bytes": os.path.getsize(path)})
    return out


def commit(
    work,
    info,
    out,
    st=None,
    today=None,
    alters=None,
    log=False,
    session=None,
    review=None,
    keep_prepared=False,
    counted=False,
    fresh_page=False,
    guidelines=None,
    files=(),
    then=None,
    indent=None,
    ascii=False,
):
    """The one commit step of a command that writes the publish set, and its output: the guideline
    records (`guidelines`), the ledger `st` changed in the way `alters` says (write_ledger; None: the
    ledger is not changed, and a `review` document goes in with the page file alone), the documents
    in `files` ((store path, object)), then `then(out, ledger path)` for what the command reports
    about the written files, then the step's token and journal entry and the publish set
    (published), printed (`indent`, `ascii`: as each command has always printed)."""
    path = None
    if guidelines is not None:
        put_guidelines(work, st, guidelines, today)
    if alters is not None:
        path, out = write_ledger(
            work,
            info,
            st,
            today,
            alters,
            out,
            log=log,
            session=session,
            review=review,
            keep_prepared=keep_prepared,
            fresh_page=fresh_page,
            counted=counted,
        )
    elif review is not None:
        publish_page(work, info, st, review=review)
    for rel, obj in files:
        publish_json(work, rel, obj)
    if then is not None:
        out = then(out, path)
    print(json.dumps(published(work, info, out), indent=indent, ensure_ascii=ascii))


def set_aside(work, names):
    """Move the named files and folders of the work folder into earlier/<n>/; returns that
    folder, or None when none of them is there."""
    there = [n for n in names if os.path.exists(os.path.join(work, n))]
    if not there:
        return None
    earlier = os.path.join(work, EARLIER_DIR)
    n = 1
    while os.path.exists(os.path.join(earlier, str(n))):
        n += 1
    dest = os.path.join(earlier, str(n))
    os.makedirs(dest)
    for name in there:
        os.replace(os.path.join(work, name), os.path.join(dest, name))
    return os.path.abspath(dest)


def set_aside_earlier_job(work):
    """A new job in a work folder that holds an earlier one: move everything of the earlier job
    (its answers and feedback, its publish set, its next round) into earlier/<n>/, so nothing
    of it can end up in the new job's log or publish set. Nothing happens in a folder where no
    job has got as far as an answer, a draft of the next round or a written file."""
    if not any(
        os.path.exists(os.path.join(work, n))
        for n in (ANSWERS_FILE, RECORD_FILE, PUBLISH_DIR, NEXT_DIR)
    ):
        return None
    return set_aside(work, JOB_FILES)


def set_aside_round(work):
    """A round started in a job that already holds a round's files (a late reflection closed
    first, or a second round): move the earlier round's files aside. The publish set stays:
    it is the job's, and the new round continues from its ledger."""
    if not any(os.path.exists(os.path.join(work, n)) for n in (ANSWERS_FILE, RECORD_FILE)):
        return None
    return set_aside(work, ROUND_FILES)


# ---------------------------------------------------------------- the store: recognise, publish, rebase (issue #57)
#
# The engine handles the store; the assistant only carries files.
#
# - Recognise. `open` (and `start --store`) finds every store document in the store copy by its
#   place, its bare name or, whatever name the read tool saved it under, its content
#   (store_documents). Where two files hold the same document, the one written last counts.
# - Publish. One seam, two adapters (publish_job). The page: the publish set is emitted
#   (`files`, publish.json) and the assistant carries it to the artifact in one publish call,
#   which the artifact refuses when another device saved first. A folder: `publish` writes the
#   publish set into the folder itself, in write order, after checking that the folder's ledger
#   is still the one this job read or last wrote there (write_folder).
# - Rebase. Every command that writes notes itself in work.json as a step of the job
#   (note_step). When a publish is refused because the store moved on, the job is opened again
#   on a fresh read and its steps are applied again on top of it (rebase_job): a round is applied
#   again to the fresh ledger as recorded; a round another device recorded from the same ledger
#   is kept, and this job's round is renumbered and applied after it. A clean rebase says
#   nothing; when something of the learner's changed meanwhile, one line says what (`say`).

STORE_DOCS = (STATE_PATH, PAGE_PATH, OLD_INDEX_PATH, PREPARED_PATH, "index.html", GUIDELINES_PATH)
STORE_DIRS = ("data/sessions/", "data/reviews/", "data/testing/")
SESSION_ID_RE = re.compile(r"^S\d{3,}$")
RECOGNISE_MAX_BYTES = 8 * 1024 * 1024  # larger files are not store documents
# the commands that write the publish set, as steps of a job: a rebase applies them again in order
# (`prepare` writes only what the next `start` or `save` writes again: it is not a step)
STEP_COMMANDS = (
    "init",
    "settings",
    "theme",
    "review",
    "review-doc",
    "position",
    "snooze",
    "override",
    "apply-mapping",
    "save",
    "close",
    "addendum",
    "testing-note",
    "finish-prepare",
    "tag-checks",
    "finish-backfill",
)
_RUN = {"argv": None, "cmd": None, "replaying": False}


def store_name(rel):
    """The store path a file of a store copy stands for by its place or bare name, or None."""
    if rel in STORE_DOCS or (
        rel.startswith(STORE_DIRS) and rel.endswith(".json") and rel.count("/") == 2
    ):
        return rel
    if ("data/" + rel) in STORE_DOCS or (
        ("data/" + rel).startswith(STORE_DIRS) and rel.count("/") == 1 and rel.endswith(".json")
    ):
        return "data/" + rel
    base = rel.rsplit("/", 1)[-1]
    if base == "index.html":
        return base
    if "data/" + base in STORE_DOCS:
        return "data/" + base
    if base.endswith(".json") and SESSION_ID_RE.match(base[:-5]):
        return session_path(base[:-5])
    return None


def store_role(path):
    """The store path of the document a file holds, read from its content, or None: the ledger,
    the page file, the old index, the prepared round, the page, a session, review or testing
    document."""
    try:
        if os.path.getsize(path) > RECOGNISE_MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            text = fh.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    head = text.lstrip()[:1]
    if head not in ("{", "["):
        return "index.html" if PAGE_VERSION_RE.search(text) else None
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    if (
        "next_id" in doc
        and isinstance(doc.get("topics"), dict)
        and ("gen" in doc or "schema" in doc)
    ):
        return STATE_PATH
    if "page_version" in doc and isinstance(doc.get("sessions"), list):
        return PAGE_PATH
    if doc.get("kind") == GUIDELINES_KIND and isinstance(doc.get("records"), list):
        return GUIDELINES_PATH
    if "v" in doc and ("payload" in doc or doc.get("empty") is True):
        return PREPARED_PATH
    sid = doc.get("id")
    if isinstance(sid, str) and SESSION_ID_RE.match(sid) and "transcript" in doc:
        return session_path(sid)
    if isinstance(doc.get("date"), str) and "report" in doc:
        return review_path(doc["date"])
    if isinstance(doc.get("session"), str) and "store_check" in doc:
        return "data/testing/%s.json" % doc["session"]
    if isinstance(doc.get("sessions"), list) and "topics" not in doc and "state" not in doc:
        return OLD_INDEX_PATH
    return None


def store_documents(store):
    """{store path: local file} for every store document in the store copy `store`: a file at its
    store path or under its bare name, else, whatever its name, by its content (store_role). Where
    two files hold the same document (a fresh read copied in beside an earlier one under other
    names, a sync tool's "conflicted copy"), the file at its store path wins, then one under its bare
    name, then one found by content; between files of the same kind, the higher `gen` (never the
    time a file was written). The log's
    folders (sessions/, reviews/, testing/) are not walked: their documents are found by path. Returns
    (documents, {store path: file name} of those found by content alone)."""
    found, by_content = {}, {}
    if not store or not os.path.isdir(store):
        return found, by_content
    best = {}
    for folder, dirs, names in os.walk(store):
        # the log's folders hold documents at their store paths, found there by path when asked
        # for (store_file): never walked, so a job opens as fast whatever the history
        here = os.path.relpath(folder, store).replace(os.sep, "/")
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and not (here in (".", "data") and d in ("sessions", "reviews", "testing"))
        )
        for n in sorted(names):
            if n.startswith(".") or n.endswith(".cme-tmp"):
                continue
            path = os.path.join(folder, n)
            rel = os.path.relpath(path, store).replace(os.sep, "/")
            role = store_name(rel)
            how = 2 if role == rel else 1
            if role is None:
                role, how = store_role(path), 0
            if role is None:
                continue
            key = (how, doc_gen(path) if how < 2 else 0, rel)
            if role not in best or key[:2] > best[role][0][:2]:
                best[role] = (key, os.path.abspath(path))
    for role, (key, path) in best.items():
        found[role] = path
        if key[0] == 0:
            by_content[role] = os.path.relpath(path, store).replace(os.sep, "/")
    return found, by_content


def doc_gen(path):
    """The `gen` a store document carries (the ledger, the page file, the prepared round), else -1."""
    try:
        doc = load_json(path)
        return int(doc.get("gen")) if isinstance(doc, dict) and doc.get("gen") is not None else -1
    except (CmeError, OSError, TypeError, ValueError, AttributeError):
        return -1


def file_sha(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read_summary(st, path):
    """What a job keeps of the ledger it read: enough to tell the folder's ledger moved (`sha`) and
    what of the learner's another device changed meanwhile (the settings and the profile)."""
    return {
        "gen": st.get("gen"),
        "next_id": st.get("next_id"),
        "sha": file_sha(path),
        "config": copy.deepcopy(st.get("config")),
        "profile": copy.deepcopy(st.get("profile")),
    }


STEP_FILE_ARGS = (
    "--md",
    "--mapping",
    "--feedback",
    "--review",
    "--reflection",
    "--scores",
    "--close-gaps",
    "--stops",
    "--config",
    "--profile",
    "--blueprint",
    "--results",
)


APPLIED_STEPS_MAX = 64  # the step tokens a ledger keeps: the latest jobs' writes


def note_step(work, info):
    """The command now running is a step of the job: noted in work.json (`steps`, each its own
    entry) so a rebase can apply it again, and its **token** (the job's id and the step's number)
    added to the ledger it publishes (`applied_steps`, the latest APPLIED_STEPS_MAX), so that a
    rebase can tell from the fresh ledger alone which steps the store already holds: no step is
    applied twice, whether or not anyone said the publish landed. A step that wrote no ledger
    (an addendum, a review document) publishes the ledger with only its token added. A file
    named in its options is kept as it was given (<work>/steps/<n>-<name>), and the log
    documents of the publish set as the step left it (<work>/steps/<n>/), which is what the store
    holds once a publish of that set landed. While a rebase applies a step again, the step keeps
    its token and its entry."""
    step = step_now(info)
    if step is None:
        return
    steps = info.setdefault("steps", [])
    if step.get("new"):
        step.pop("new")
        n = step["n"]
        argv = list(_RUN["argv"] or [])
        for i, a in enumerate(argv[:-1]):
            if a in STEP_FILE_ARGS and os.path.isfile(argv[i + 1]):
                keep = os.path.join(
                    os.path.abspath(work), STEPS_DIR, "%d-%s" % (n, os.path.basename(argv[i + 1]))
                )
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copyfile(argv[i + 1], keep)
                argv[i + 1] = keep
        step.update(argv=argv, cwd=os.getcwd())
        steps.append(step)
    stamp_token(work, info, step["token"])
    snap = os.path.join(work, STEPS_DIR, str(step["n"]))
    if os.path.isdir(snap):
        shutil.rmtree(snap)
    for d in ("sessions", "reviews", "testing"):
        src = os.path.join(work, PUBLISH_DIR, "data", d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(snap, "data", d))
    save_json(info, os.path.join(work, WORK_FILE))


def step_now(info):
    """The step the command now running is, or None when it is no step: while a rebase runs a step
    again, that step; a `save` or `close` run again as it stands, the step it repeats (it is applied
    again in place); else a new step ({"new": True}, noted by note_step)."""
    if _RUN["cmd"] not in STEP_COMMANDS:
        return None
    if _RUN["replaying"]:
        return _RUN.get("step")
    steps = info.setdefault("steps", [])
    last = steps[-1] if steps else None
    if (
        last
        and last["cmd"] in ("save", "close")
        and last["cmd"] == _RUN["cmd"]
        and not last.get("aside")
        and last.get("given") == _RUN["argv"]
    ):
        return last
    if not info.get("job"):
        info["job"] = new_job_id()
    n = len(steps) + 1
    return {
        "n": n,
        "token": "%s.%d" % (info["job"], n),
        "cmd": _RUN["cmd"],
        "given": list(_RUN["argv"] or []),
        "new": True,
    }


def add_token(st, info):
    """The running step's token added to the ledger `st` it writes (see note_step)."""
    step = step_now(info)
    if step is None:
        return
    tokens = [t for t in st.get("applied_steps") or [] if t != step["token"]] + [step["token"]]
    st["applied_steps"] = tokens[-APPLIED_STEPS_MAX:]


def new_job_id():
    return base64.b32encode(os.urandom(5)).decode("ascii").lower()


def stamp_token(work, info, token):
    """Add a step's token to the ledger of the publish set (the current ledger, when the step wrote
    none). Not to a ledger of a newer format, which this one never writes."""
    path = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/"))) or info.get("state")
    if not path or not os.path.isfile(path):
        return
    st = make_current(load_json(path))
    if newer_engine(st) or (st.get("applied_steps") or [])[-1:] == [token]:
        return
    tokens = [t for t in st.get("applied_steps") or [] if t != token] + [token]
    st["applied_steps"] = tokens[-APPLIED_STEPS_MAX:]
    stamp_ledger(st)
    publish_json(work, STATE_PATH, st)


def run_step(step):
    """Run one noted step again, in this process; returns (exit status, what it printed, parsed)."""
    buf = io.StringIO()
    saved, cwd = dict(_RUN), os.getcwd()
    try:
        if step.get("cwd") and os.path.isdir(step["cwd"]):
            os.chdir(step["cwd"])
        _RUN["replaying"], _RUN["step"] = True, step
        with contextlib.redirect_stdout(buf):
            try:
                code = main(list(step["argv"]))
            except SystemExit as e:  # argparse
                code = e.code if isinstance(e.code, int) else 2
    finally:
        os.chdir(cwd)
        _RUN.clear()
        _RUN.update(saved)
    text = buf.getvalue()
    try:
        out = json.loads(text)
    except ValueError:
        out = {"ok": code == 0, "printed": text.strip()[-400:]}
    return code, out


def files_back(work, aside):
    """For a step of an earlier round of this job (set aside when the next round began): the earlier
    round's files back into the work folder and the current round's out of the way; returns what
    puts everything back."""
    current = set_aside(work, ROUND_FILES)
    for n in os.listdir(aside):
        os.replace(os.path.join(aside, n), os.path.join(work, n))

    def put_back():
        for n in ROUND_FILES:
            src = os.path.join(work, n)
            if os.path.exists(src):
                dst = os.path.join(aside, n)
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                os.replace(src, dst)
        if current:
            for n in os.listdir(current):
                os.replace(os.path.join(current, n), os.path.join(work, n))
            os.rmdir(current)

    return put_back


def renumber_round(work, old, new):
    """This job's round gets the id `new` in place of `old` (another device recorded `old`)."""
    for name, key in ((ROUND_FILE, "log_id"), (TIMES_FILE, "session")):
        path = in_work(work, name)
        if path:
            doc = load_json(path)
            if isinstance(doc, dict) and doc.get(key) == old:
                doc[key] = new
                save_json(doc, path)


SETTING_NAMES = (
    ("the round mix", ("mcqs", "focused", "case")),
    ("the session length", ("session_minutes",)),
)
PROFILE_IGNORED = (
    "utc_offset",
    "domain_self_ratings",
    "journey_set_at",
    "aim_set_at",
    "journey_label",
    "aim_tags",
    "onboarded_at",
    "podcast_sources",
)


def settings_diff(a, b):
    """The learner's own settings that differ between two ledgers (or what read_summary keeps of
    one): config keys, and profile keys as "profile.<key>"."""
    if not a or not b:
        return set()
    ca, cb, pa, pb = (
        a.get("config") or {},
        b.get("config") or {},
        a.get("profile") or {},
        b.get("profile") or {},
    )
    return {k for k in set(ca) | set(cb) if k != "round_set_at" and ca.get(k) != cb.get(k)} | {
        "profile." + k
        for k in set(pa) | set(pb)
        if k not in PROFILE_IGNORED and pa.get(k) != pb.get(k)
    }


def settings_words(keys):
    """Changed settings in words: "the round mix", "the session length", "your settings", "your profile"."""
    keys, out = set(keys), []
    for name, ks in SETTING_NAMES:
        if keys & set(ks):
            out.append(name)
            keys -= set(ks)
    if any(not k.startswith("profile.") for k in keys):
        out.append("your settings")
    if any(k.startswith("profile.") for k in keys):
        out.append("your profile")
    return " and ".join(out)


def rebase_line(base, fresh, result, renumbered, cmds):
    """The one line a rebase says, or None for a clean one: when this job's round was renumbered
    after another device's; when another device changed the round mix of a round played here (the
    round keeps the mix it was played with); when this job changed a setting another device had
    changed meanwhile (this job's change replaces it). Anything else the other device did stays as
    it did it, and is not mentioned."""
    theirs = settings_diff(base, fresh)
    parts = []
    if renumbered:
        parts.append(
            "Another device saved a round (%s) while this one was open; both are kept, this one after it "
            "as %s." % (renumbered["from"], renumbered["to"])
        )
    if ("save" in cmds or "close" in cmds) and theirs & {"mcqs", "focused", "case"}:
        parts.append(
            "Your other device changed the round mix meanwhile; this round kept the mix it was played with."
        )
    both = theirs & settings_diff(fresh, result)
    if both:
        parts.append(
            "Your other device changed %s meanwhile; the change made here replaces it."
            % settings_words(both)
        )
    return " ".join(parts) or None


def rebase_job(work, store, version, prefs=None, today=None, offset=None):
    """The job of the work folder, applied again on a fresh read of the store (`store`), after a
    publish was refused because another device saved first. The work folder is opened again on
    it (open_work with `reread`: the publish set goes, the job's own files stay). Which of the
    job's steps the store holds already is read off the fresh ledger: every step up to the last
    whose token it lists (a publish carries all the steps before it). The log documents as that
    publish carried them go to <work>/kept/ (the page's rebase reads only the top-level files
    again); the steps after it are run again in order. This job's round: in the store already →
    not recorded twice; its id taken by a round another device recorded from the same ledger →
    both are kept, this one renumbered to the next id and applied after it. A round prepared
    ahead for the ledger as it was is dropped (the next round is written then). Returns (work.json,
    the ledger, what to print: `rebased` with `say`)."""
    old = work_info(work)
    if not old:
        die("--reread continues a job after a refused publish, and no job is open in %s" % work)
    steps = [s for s in old.get("steps") or [] if isinstance(s, dict) and s.get("argv")]
    base, saved = old.get("read"), old.get("saved") or {}
    info, st, extra = open_work(
        work,
        store,
        version,
        prefs,
        today,
        reread=True,
        offset=offset if offset is not None else old.get("offset"),
    )
    result = {"steps": [], "say": None}
    extra["rebased"] = result
    tokens = set(st.get("applied_steps") or [])
    landed = max([k for k, s in enumerate(steps) if s.get("token") in tokens], default=-1)
    # the job's own log documents as the store holds them: as the job first read them, then as the
    # last publish that landed carried them; never a copy a write that stopped half-way left
    kept = os.path.join(work, KEPT_DIR)
    if os.path.isdir(kept):
        shutil.rmtree(kept)
    for snap in [os.path.join(work, STEPS_DIR, "0")] + (
        [os.path.join(work, STEPS_DIR, str(steps[landed]["n"]))] if landed >= 0 else []
    ):
        for folder, _, names in os.walk(snap):
            for n in names:
                src = os.path.join(folder, n)
                dst = os.path.join(kept, os.path.relpath(src, snap))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
    pending = steps[landed + 1 :]
    if extra.get("newer_version") or not pending:
        for s in steps:
            result["steps"].append({"cmd": s.get("cmd"), "applied": "already in the store"})
        return info, st, extra
    skip, renumbered = set(), None
    sid = saved.get("session")
    entry = next((s for s in st["sessions"] if s.get("id") == sid), None) if sid else None
    in_store = {s.get("cmd") for s in steps[: landed + 1] if not s.get("aside")}
    if entry is not None and "save" in in_store:
        skip.add("save")  # this job's round is in the store: never recorded twice
        info["saved"] = dict(saved, gen=None)
        if "close" in in_store:
            skip.add("close")
            info["closed"] = sid
    elif entry is not None and (base or {}).get("next_id") == sid:
        new = st.get("next_id")
        renumber_round(work, sid, new)
        info["session_id"] = new
        renumbered = {"from": sid, "to": new}
    save_json(info, os.path.join(work, WORK_FILE))
    replayed = []
    for k, step in enumerate(steps):
        cmd = step.get("cmd")
        if k <= landed:
            result["steps"].append({"cmd": cmd, "applied": "already in the store"})
            continue
        put_back = (
            files_back(work, step["aside"])
            if step.get("aside") and os.path.isdir(step["aside"])
            else None
        )
        try:
            code, out = run_step(step)
        finally:
            if put_back:
                put_back()
        if code != 0 or out.get("ok") is False:
            why = out.get("error") or out.get("printed") or "exit status %s" % code
            if (
                cmd == "finish-prepare"
            ):  # planned on the ledger as it was: the next round is written then
                dropped = {
                    "cmd": cmd,
                    "applied": "dropped: the round prepared ahead was planned on the ledger as it was",
                }
                plan_path = os.path.join(work, NEXT_DIR, PLAN_FILE)
                asked = (
                    (load_json(plan_path).get("tag_checks") or {})
                    if os.path.isfile(plan_path)
                    else {}
                )
                checked = [
                    f
                    for f in round_tag_results(os.path.join(work, NEXT_DIR), asked)
                    if os.path.isfile(f)
                ]
                if checked:
                    # the guideline tags it checked do not depend on the ledger: filed all the same
                    argv = ["tag-checks", "--work", os.path.abspath(work)]
                    for f in checked:
                        argv += ["--results", os.path.abspath(f)]
                    code, out = run_step(dict(step, argv=argv))
                    if code == 0 and out.get("ok") is not False:
                        dropped["tag_checks"] = "filed"
                        replayed.append("tag-checks")
                result["steps"].append(dropped)
                continue
            die(
                "this job could not be applied again on the store as read now: `%s` stopped: %s. Nothing of the "
                "job is lost: its files are in %s (store.md section 6)"
                % (cmd, why, os.path.abspath(work))
            )
        result["steps"].append({"cmd": cmd, "applied": True})
        replayed.append(cmd)
    info = work_info(work)
    info["steps"] = steps
    save_json(info, os.path.join(work, WORK_FILE))
    if renumbered:
        result["renumbered"] = renumbered
    done = current_ledger(work, info)[0]
    result["say"] = rebase_line(base, st, done, renumbered, replayed)
    return info, done, extra


def write_folder(work, info, folder):
    """The folder adapter: write the publish set into `folder`, in write order (the ledger last),
    each file whole (written beside, then moved into place). Only while the folder's ledger is
    the one this job read there, or the one its last write left: otherwise nothing is written and
    None is returned (another device saved first)."""
    files = publish_set(work, info)
    # a folder kept with its files side by side (state.json, page.json, sessions/…) stays so: one
    # place for each document, never a second ledger under data/
    flat = os.path.isfile(os.path.join(folder, "state.json")) and not os.path.isfile(
        os.path.join(folder, *STATE_PATH.split("/"))
    )
    place = lambda rel: os.path.join(
        folder, *(rel[5:] if flat and rel.startswith("data/") else rel).split("/")
    )
    ledger = place(STATE_PATH)
    expected = info.get("wrote") or (info.get("read") or {}).get("sha")
    if file_sha(ledger) != expected:
        return None
    for f in files:
        dst = place(f["as"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".cme-tmp"
        shutil.copyfile(f["path"], tmp)
        os.replace(tmp, dst)
    if os.path.isfile(ledger):
        info["wrote"] = file_sha(ledger)
    save_json(info, os.path.join(work, WORK_FILE))
    return [f["as"] for f in files]


def store_kind(info):
    """The job's store: "page" (read with a version: the assistant carries the publish set) or
    "folder" (the engine writes it)."""
    return info.get("kind") or ("page" if info.get("version") else "folder")


def publish_job(work, info, folder=None):
    """The one seam to the store. The page: the publish set as it is to be carried, the version
    it is pinned to (nothing is written). A folder: the publish set written into it (write_folder);
    when another device saved first, the job is applied again on the folder as it is now
    (rebase_job) and written then; refused a second time, it stops with nothing more written."""
    if folder:
        info["store"], info["kind"] = os.path.abspath(folder), "folder"
        os.makedirs(info["store"], exist_ok=True)
        save_json(info, os.path.join(work, WORK_FILE))
    if store_kind(info) == "page":
        return {
            "ok": True,
            "store": "page",
            "version": info.get("version"),
            "files": publish_set(work, info),
            "publish": os.path.abspath(os.path.join(work, PUBLISH_FILE)),
        }
    folder = info.get("store")
    if not folder:
        die(
            "publish: this job has no store folder (a new learner: `publish --work %s --to <folder>`)"
            % work
        )
    out = {"ok": True, "store": "folder", "folder": folder}
    written = write_folder(work, info, folder)
    if written is None:
        if not info.get("read"):
            die(
                "the folder %s already holds a ledger, and this job did not read it: open the job on it "
                "(`open --work %s --store %s`), or set up elsewhere" % (folder, work, folder)
            )
        info, _, extra = rebase_job(work, folder, None)
        if extra.get("newer_version"):
            die(
                "the ledger in %s was saved by a newer version of the skill: %s Nothing was written; the "
                "job's files are in %s (store.md section 6)"
                % (folder, extra["newer_version"]["say"], work)
            )
        out["rebased"] = extra["rebased"]
        written = write_folder(work, info, folder)
        if written is None:
            die(
                "the folder %s changed again while this job was applied to it: nothing more was written; "
                "run `publish --work %s` again (store.md section 6)" % (folder, work)
            )
    led = os.path.join(folder, *STATE_PATH.split("/"))
    out.update(
        {
            "written": written,
            "gen": (load_json(led) or {}).get("gen") if os.path.isfile(led) else None,
        }
    )
    return out


def cmd_publish(args):
    """Publish the job's publish set through the store's adapter: a folder is written by the
    engine (with the check, and the rebase when another device saved first); for the page it
    prints what to carry."""
    work, info = job(args)
    print(json.dumps(publish_job(work, info, args.to), indent=1, ensure_ascii=False))


def open_work(work, store, version, prefs, today=None, reread=False, at=None, offset=None):
    """Set up the work folder for one job from `store`, the local copy of the learner's store
    as it was just read (the store's layout, or its files side by side). Returns (what was
    noted in work.json, the ledger, what to add to the printed status).
    `reread`: the same job on a fresh read of the store, after a publish was refused because
    the store had moved on. The job's own files stay (answers, feedback, round.json, the next
    round's drafts); what was computed from the old read goes, and the commands are run again.
    `today`: the date given with --today; without it the job's date is the learner's date now
    (learner_today, at the time `at` and the UTC offset `offset` when given), or on a reread the
    date the job already has. An `offset` that differs from the profile's is recorded in the
    ledger, into the publish set (note_utc_offset; `utc_offset_recorded`). The job's date is noted in
    work.json (`started`)."""
    store = os.path.abspath(store)
    if not os.path.isdir(store):
        die("the store copy %s is not a folder: read the store's files into a folder first" % store)
    found, by_content = store_documents(store)
    ledger = found.get(STATE_PATH)
    if not ledger:
        die(
            "no ledger (%s, or state.json) in the store copy %s. A new learner has none yet: "
            "set up with `init --work %s …`" % (STATE_PATH, store, work)
        )
    st = make_current(load_json(ledger))
    os.makedirs(work, exist_ok=True)
    inside = os.path.relpath(store, os.path.abspath(work)).split(os.sep)[0]
    if inside in JOB_FILES + (EARLIER_DIR,):
        die(
            "the store copy cannot be %s inside the work folder: that name is the engine's. "
            "Read the store into another folder, for example <work>/store" % inside
        )
    extra = {
        "work": os.path.abspath(work),
        "store": store,
        "store_version": version,
        "store_layout": "data" if ledger.endswith(os.path.join("data", "state.json")) else "flat",
        "store_files": [rel for rel in STORE_DOCS if rel in found],
        "store_kind": "page" if version else "folder",
    }
    if by_content:  # saved by the read tool under other names: found by what they hold
        extra["recognised"] = by_content
    if newer_engine(st):  # read-only requests go on; a command that writes is refused
        extra["newer_version"] = newer_version(st)
    earlier = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/")))
    earlier_gen = None
    if earlier:
        try:
            earlier_gen = int(load_json(earlier).get("gen") or 0)
        except (CmeError, AttributeError, TypeError, ValueError):
            earlier_gen = None
    old = work_info(work) if reread else {}
    if reread:
        if not old:
            die("--reread continues a job after a refused publish, and no job is open in %s" % work)
        for name in (PUBLISH_DIR, CLOSE_FROM_FILE, VERIFY_FILE) + OLD_WORK_FILES:
            path = os.path.join(work, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.remove(path)
        prefs = prefs if prefs is not None else work_info(work).get("prefs")
        today = today or parse_date(work_info(work).get("started"))
        extra["reread"] = True
    today = today or learner_today(st["profile"], at, offset) or dt.date.today()
    aside = None if reread else set_aside_earlier_job(work)
    if not reread:  # what a job that wrote nothing left of its reads is not this job's
        for name in (STEPS_DIR, KEPT_DIR):
            if os.path.isdir(os.path.join(work, name)):
                shutil.rmtree(os.path.join(work, name))
    if aside:
        extra["earlier_set_aside"] = aside
        if earlier_gen is not None and earlier_gen > int(st.get("gen") or 0):
            extra["warnings"] = [
                "the store copy (gen %s) is older than the ledger the earlier job in this work "
                "folder wrote (gen %s): read the store again if that job was published; if its "
                "publish failed, its files are in %s"
                % (st.get("gen"), earlier_gen, os.path.join(aside, PUBLISH_DIR))
            ]
    if not version:
        # a folder store is its own store copy, which another device may write to while this job
        # runs: the job works on the ledger as read until it publishes (write_folder checks the folder)
        shutil.copyfile(ledger, os.path.join(work, LEDGER_READ_FILE))
        ledger = os.path.join(work, LEDGER_READ_FILE)
    info = {
        "store": store,
        "state": os.path.abspath(ledger),
        "session_id": st.get("next_id"),
        "version": version,
        "prefs": prefs,
        "started": iso(today),
        "kind": "page" if version else "folder",
        "found": found,
        "read": read_summary(st, found[STATE_PATH]),
        "offset": offset,
        "steps": old.get("steps") or [],
        "job": old.get("job") or new_job_id(),
    }
    if old.get(LATE_KEY):  # a reflection offered before the round (turn.py): the same job goes on
        info[LATE_KEY] = old[LATE_KEY]
    save_json(info, os.path.join(work, WORK_FILE))
    if note_utc_offset(st, offset):
        write_ledger(work, info, st, today, NEUTRAL, extra)
        extra["utc_offset_recorded"] = offset
    publish_set(work, info)
    return info, st, extra


# ---------------------------------------------------------------- the round's clock (issue #47)
#
# Nobody types a time. Every command of a round that the protocol already runs notes when it
# ran in <work>/times.json: `start` (the learner asked for a round; with a prepared round the
# first part goes out with it), `present` of the first part (a round written now: it goes out
# then), `answer` (a message from the learner arrived), `save` and `close` (the reflection
# arrived). What the assistant sent in between is timed by the file it writes "exactly as
# sent" straight after sending (feedback_questions.md, stage2.md, feedback.md): the next
# command notes the file's own time, once. `sent` sets such a time by hand, and `--at` gives
# any of these commands another time than now (tests, a step filed late).

SENT_PARTS = ("questions", "questions_feedback", "case", "stage2", "feedback", "close")
SENT_FILES = (
    ("questions_feedback", FEEDBACK_QUESTIONS_FILE),
    ("stage2", STAGE2_FILE),
    ("feedback", FEEDBACK_FILE),
)


def stamp_time(at):
    """The time a stamp gets: now, or `--at` (which must be an ISO time)."""
    if at is None:
        return now_ts()
    t = parse_stamp(at)
    if not t:
        die("--at must be an ISO time such as 2026-11-26T08:15:00Z, not %r" % at)
    return t.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_times(work):
    path = os.path.join(work, TIMES_FILE)
    try:
        doc = load_json(path) if os.path.isfile(path) else {}
    except CmeError:
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    if not isinstance(doc.get("stamps"), list):
        doc["stamps"] = []
    return doc


def note_sent_files(work, doc, before=None):
    """Note, once each, when the messages filed "exactly as sent" went out: the file's own
    time (never later than `before`, the step being stamped now), with its length in words."""
    have = {e.get("what") for e in doc["stamps"]}
    for part, name in SENT_FILES:
        path = in_work(work, name)
        if not path or "sent:" + part in have:
            continue
        t = dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).replace(
            microsecond=0
        )
        limit = parse_stamp(before) if before else None
        if limit and t > limit:
            t = limit
        doc["stamps"].append(
            {
                "what": "sent:" + part,
                "at": t.isoformat().replace("+00:00", "Z"),
                "words": len(read_text(path).split()),
                "from": name,
            }
        )


def stamped(work, what, at=None, once=False):
    """The work folder's times with step `what` noted (now, or at `at`), and when the files
    written as sent went out; not written yet (a command that fails leaves no trace). `once`:
    a step that is run again keeps its first time. With `--at` the sent files are not timed by
    their own clock: use `sent --at`."""
    doc = read_times(work)
    when = stamp_time(at)
    if at is None:
        note_sent_files(work, doc, when)
    if not (once and any(e.get("what") == what for e in doc["stamps"])):
        doc["stamps"].append({"what": what, "at": when})
    return doc


def stamp(work, what, at=None, once=False):
    """Note step `what` in the work folder's times.json; returns the time it has there."""
    doc = stamped(work, what, at, once)
    save_json(doc, os.path.join(work, TIMES_FILE))
    return [e["at"] for e in doc["stamps"] if e.get("what") == what][0 if once else -1]


def start_times(work, session, first_block, sent, at=None):
    """A round starts: a new times.json for it. `first_block`: the part that goes out first;
    `sent`: it goes out with this very command (a prepared round)."""
    when = stamp_time(at)
    stamps = [{"what": "start", "at": when}] + (
        [{"what": "sent:" + first_block, "at": when}] if sent else []
    )
    save_json(
        {"session": session, "first_block": first_block, "stamps": stamps},
        os.path.join(work, TIMES_FILE),
    )
    return when


def measured_time(doc, sid):
    """The round's measured time (round_timing) from the work folder's stamps `doc`, or None
    when they are not this round's (a reflection given in a later session) or no answer was
    filed as the round went (nothing then says when the learner's messages arrived)."""
    if not sid or doc.get("session") != sid:
        return None
    if not any(str(e.get("what")).startswith("answer:") for e in doc["stamps"]):
        return None
    return round_timing(doc["stamps"])


def cmd_sent(args):
    """Note when a message went out, for a part the engine cannot time itself (no file written
    as sent, or the file written late). Replaces the time taken from the file."""
    if not os.path.isdir(args.work):
        die("work folder not found: %s" % args.work)
    doc = read_times(args.work)
    what = "sent:" + args.part
    doc["stamps"] = [e for e in doc["stamps"] if e.get("what") != what]
    e = {
        "what": what,
        "at": stamp_time(args.at),
        "by": "sent",
    }  # said to be out, not only printed (#140)
    name = dict(SENT_FILES).get(args.part)
    if name and in_work(args.work, name):
        e["words"] = len(read_text(in_work(args.work, name)).split())
    doc["stamps"].append(e)
    save_json(doc, os.path.join(args.work, TIMES_FILE))
    print(json.dumps({"ok": True, "sent": args.part, "at": e["at"]}, ensure_ascii=False))


def answer_blocks(path):
    """[(part, text)] of an answers file, in the order they were added."""
    if not path or not os.path.isfile(path):
        return []
    return [(name, body.strip()) for name, body in ANSWER_RE.findall(read_text(path))]


def part_keys(work, part):
    """The key headers of the items whose answers `part` completes, in the order written, with
    their rubrics and the ledger they are graded against: (headers, rubrics, ledger), or None.
    Only for a part whose sealed file may now be opened: the questions, and the case once its
    last answer is in (`case` for a one-step case, `final` for an unfolding one)."""
    name = {"questions": SEALED_FILES[0], "final": SEALED_FILES[1], "case": SEALED_FILES[1]}.get(
        part
    )
    sealed, info = in_work(work, name) if name else None, work_info(work)
    if not sealed or not info:
        return None
    if part == "case":
        plan_path = in_work(work, PLAN_FILE)
        fmt = (load_json(plan_path) if plan_path else {}).get("case_format")
        if fmt != "discriminate":  # an unfolding case stays sealed until its final answers
            return None
    try:
        st, _ = current_ledger(work, info)
        text = read_text(sealed)
        headers = parse_key_headers(text, name)[0]
        rubrics = parse_rubrics(text, name)[0]
    except (CmeError, OSError):
        return None
    headers = {
        k: h
        for k, h in headers.items()
        if not h.get("_bad") and (k == "case") == (name == SEALED_FILES[1])
    }
    return headers, rubrics, st


def answer_depth(work, part, today=None, keys=None):
    """What the examiner grades with for each item whose answers this part completes, by key id:
    its evidence depth ({"Q1": {"level", "name", "in_a_row"}}, evidence_depth.md) and the
    learner's position notes on its topic ({"Q1": [{"id", "point", "text", "set"}]},
    standards_positions.md rule 12). Read from the key headers and the ledger as it stands before the
    round is recorded. Returns (depth, positions), each None where there is nothing to say (no
    job open here, no key headers, the ladder turned off, no note): filing an answer never
    fails over it."""
    keys = keys or part_keys(work, part)
    if not keys:
        return None, None
    headers, _, st = keys
    out, notes = {}, {}
    for kid, h in headers.items():
        d = evidence_depth(
            st, h.get("topic"), h.get("aspect"), bool(h.get("retests")), h.get("subtopic")
        )
        if d:
            out[kid] = d
        held = (
            standing_positions(st, today or dt.date.today(), h.get("topic"))
            if h.get("topic")
            else []
        )
        if held:
            notes[kid] = [position_for_round(p) for p in held]
    return out or None, notes or None


def answer_siblings(keys):
    """For each item whose answers a part completes and that names a sub-topic: the sibling
    sub-topic of its topic answered last time ({"Q1": {"subtopic", "label", "date", "session",
    "mastery"}}), for the feedback's sibling line (feedback_guide.md §4.2); None when none has one."""
    if not keys:
        return None
    headers, _, st = keys
    out = {kid: sibling_of(st, h.get("topic"), h.get("subtopic")) for kid, h in headers.items()}
    return {k: v for k, v in out.items() if v} or None


# ---------------------------------------------------------------- the grading and reflection forms
#
# When a part's answers are in, `answer` writes the form the examiner fills: round.json with one
# entry per key id, everything the author and the ledger already know filled in (topic, type,
# aspect, retests, the evidence depth, the position notes, the rubric's elements), and blanks for
# what only grading decides (marks, score, confidence, coding). `_form` holds how to fill it and
# the allowed codes, from the engine's own lists; `save` takes the scaffolding off again
# (round_from_form). The reflection form is written the same way when the reflection arrives.
# A form never overwrites what the examiner has filled: a part answered again adds only the
# items that are not there yet.

FORM_KEY = "_form"
FORM_GIVEN = "given"  # per item: what the engine knows and the examiner reads, not edits
GAP_SOURCES = ("graded", "transfer", "misconception")  # `self` is the reflection's (self_gaps)


def grading_codes():
    """The codes allowed where a code is chosen, from the engine's own lists."""
    return {
        "mastery": "0-5, halves allowed",
        "confidence": list(CONFIDENCE_LEVELS) + ["null (the learner gave none)"],
        "rubric_mark": list(RUBRIC_MARKS),
        "art": {k: "0-%d, %s" % (v, ART_LABELS[k]) for k, v in ART_MAX.items()},
        "idea": {k: "0-%d" % v for k, v in IDEA_MAX.items()},
        "error_category": list(ERROR_CATEGORIES),
        "knowledge_type": list(KNOWLEDGE_TYPES),
        "severity": list(SEVERITIES),
        "bias": list(BIASES) + ["other:<name>"],
        "gap_source": list(GAP_SOURCES),
        "drill_result": list(DRILL_RESULTS),
        "dispute_outcome": list(DISPUTE_OUTCOMES),
        "aspect": list(FOCUSED_ASPECTS),
    }


def grading_guide(listening, figures=False):
    """`_form` of the grading form: how to fill it, the codes and the shape of each list entry."""
    how = [
        "Fill this file in place; `save` reads it. Values already filled come from the key headers "
        "and the ledger: change one only to correct the author (it is reported as overridden).",
        "Marks before text: before any prepared text is used, mark every rubric element hit, partial or "
        "missed against the checked evidence, with the learner's own words that earned the mark in "
        "`quote` (for a missed element: empty, or what they wrote instead) and a short `note`; for an MCQ "
        "`correct` and `confidence` as the learner gave it (null when none). Then run `draft` for the "
        "part: it puts the prepared text your marks call for into the feedback's order "
        "(grading.md section 2).",
        "Each item: `mastery` (a focused question and the case by feedback_guide.md section 2; an MCQ "
        "4-5 correct with sound reasoning, 3 correct with flawed reasoning, 1-2 wrong).",
        "`given` is what grading uses and nobody edits: `depth`, how far behind the recommendation the "
        "feedback goes (evidence_depth.md), `positions`, the learner's position notes "
        "on the topic (standards_positions.md rule 12), and `sibling`, the other sub-topic of the disease answered "
        "last time, for the sibling line (feedback_guide.md section 4.2).",
        "Coding (coding.md): `art` for the case and a focused question (a focused "
        "question scores only the domains it tested: leave the others null), `idea` for the case only, "
        "and one entry in `errors` for every rubric element marked missed or partial and for a wrong MCQ.",
        "`retests`: keep it only when the item asked about the gap's decision point; set it to null "
        "when it did not. Only such an item can close the gap.",
        "Round: `gaps`, one per topic with something to retest, written precisely enough to retest and "
        "carrying forward what is still open; `resolved`, a prior gap closed this time; `key_learning`, "
        "one-line teaching points; `grade_changes`, each dispute settled (also an upheld one); `errata`, a correction "
        "to an earlier round.",
        "`reading`: the Further reading pointers of the feedback, at most two; `listening` (when "
        "present): the Listening picks, one per topic; `figures` (when present): the figure links the "
        "feedback gave, each with `found` kit or search (feedback_guide.md section 2, Figures). Empty "
        "lists when the feedback gave none.",
        "Leave out `reflection` and every time: `save` fills title, summary, tags, the compact case, "
        "the selection reasons and the round's times.",
    ]
    shapes = {
        "error": {
            "element": "what was missed, one line",
            "stage": "1 or 2 (case only)",
            "category": "error_category",
            "knowledge_type": "for a knowledge error",
            "art_domain": "one of art",
            "bias": ["bias"],
            "bias_evidence": "the learner's words, with a bias",
            "severity": "severity",
            "confidence": "the learner's confidence on it",
        },
        "gap": {
            "topic": "<blueprint ID>",
            "gap": "the decision point, the rule, what the learner did",
            "source": "gap_source",
        },
        "resolved": {"topic": "<blueprint ID>", "note": "what was closed this time"},
        "grade_change": {
            "item": "Q2",
            "topic": "<blueprint ID>",
            "from": 3,
            "to": 3.5,
            "outcome": "dispute_outcome",
        },
        "erratum": {"corrects": "<session ID>", "point": "…", "correction": "…", "source": "…"},
        "reading": {
            "topic": "<blueprint ID>",
            "title": "the document, with its year",
            "link": "https://…",
            "section": "the section to read",
            "minutes": 8,
            "why": "one line",
        },
    }
    if listening:
        shapes["listening"] = {
            "topic": "<blueprint ID>",
            "link": "https://open.spotify.com/episode/<22 letters and digits>",
            "show": "…",
            "title": "…",
            "minutes": 52,
            "why": "one line",
            "source": "kit or search",
        }
    if figures:
        shapes["figures"] = {
            "topic": "<blueprint ID>",
            "item": "Q2 or case",
            "element": "Q2.1, case.3 or decisive",
            "finding": "the visual finding, a few words",
            "link": "https://…",
            "source": "the site or journal; '(sign-in)' at the end when the page needs one",
            "look": "one line on what to look at",
            "found": "kit or search",
        }
    return {"how": how, "codes": grading_codes(), "shapes": shapes}


def form_item(kid, h, rubric, depth=None, positions=None, sibling=None):
    """One entry of the grading form for the item of key `kid`."""
    typ = h.get("type")
    it = {"key": kid, "type": typ, "topic": h.get("topic"), "label": h.get("label")}
    if h.get("subtopic"):
        it["subtopic"] = h["subtopic"]
    if typ == "focused":
        it["aspect"] = h.get("aspect")
    if h.get("retests"):
        it["retests"] = h["retests"]
    given = dict(
        ({"depth": depth} if depth else {}),
        **({"positions": positions} if positions else {}),
        **({"sibling": sibling} if sibling else {}),
    )
    if typ == "focused" and h.get("basis"):  # rule 14: graded like any focused question
        given["basis"] = (
            "a basis question: mark its rubric like any focused question's; when it is not answered "
            "well, write the gap on this item's topic (save opens one there if you write none)"
        )
    if given:
        it[FORM_GIVEN] = given
    if typ in RUBRIC_TYPES:
        it["rubric"] = [
            dict({"id": "%s.%d" % (kid, n)}, **dict(e, mark=None, quote="", note=""))
            for n, e in enumerate(rubric or [], 1)
        ]
    it["mastery"] = None
    if typ == "mcq":
        it["correct"] = None
    it["confidence"] = None
    coding = {}
    if typ in RUBRIC_TYPES:
        coding["art"] = {k: None for k in ART_MAX}
    if typ == "case":
        coding["idea"] = {k: None for k in IDEA_MAX}
    coding["errors"] = []
    it["coding"] = coding
    return it


def write_grading_form(work, part, today=None, keys=None):
    """Write or extend the grading form, W/round.json, with the items whose answers `part`
    completes. Returns what `answer` prints about it, or None when there is no form to write."""
    keys = keys or part_keys(work, part)
    if not keys or not keys[0]:
        return None
    headers, rubrics, st = keys
    depth, positions = answer_depth(work, part, today, keys)
    siblings = answer_siblings(keys) or {}
    path = os.path.join(work, ROUND_FILE)
    rnd = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                rnd = json.load(fh)
        except (OSError, ValueError):
            return {
                "file": ROUND_FILE,
                "kept": "round.json is not valid JSON: it was left as it is",
            }
        if not isinstance(rnd, dict) or any(
            isinstance(it, dict) and not it.get("key") for it in rnd.get("items") or []
        ):
            return {
                "file": ROUND_FILE,
                "kept": "round.json was written out in full: it was left as it is",
            }
    items = rnd.get("items") if isinstance(rnd.get("items"), list) else []
    have = {key_id(it.get("key")) for it in items if isinstance(it, dict)}
    added = []
    for kid, h in headers.items():
        if kid not in have:
            items.append(
                form_item(
                    kid,
                    h,
                    rubrics.get(kid),
                    (depth or {}).get(kid),
                    (positions or {}).get(kid),
                    siblings.get(kid),
                )
            )
            added.append(kid)
    listening, figures = listening_on(st), figures_on(st)
    form = {FORM_KEY: grading_guide(listening, figures)}
    for k, v in rnd.items():
        if k != FORM_KEY:
            form[k] = v
    form["items"] = items
    for k in ("gaps", "resolved", "key_learning", "grade_changes", "errata", "reading"):
        form.setdefault(k, [])
    if listening:
        form.setdefault("listening", [])
    if figures:
        form.setdefault("figures", [])
    if st.get("pending_errata"):
        form.setdefault("pending_errata_logged", "all")
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
    for c in (
        plan.get("items") or []
    ):  # the drill sits on the case, or on the first focused question
        target = (
            "case" if c.get("slot") == "case" else "focused" if c.get("slot") == "focused" else None
        )
        if (
            c.get("drill")
            and target
            and not form.get("drill")
            and any(h.get("type") == target for h in headers.values())
        ):
            form["drill"] = {"code": c["drill"].get("code"), "result": None}
    save_json(form, path)
    out = {
        "file": ROUND_FILE,
        "added": added,
        "draft": "case" if part in ("case", "final") else "questions",
    }  # once marked: `draft --part`
    missing = [k for k in added if headers[k].get("type") in RUBRIC_TYPES and not rubrics.get(k)]
    if missing:
        out["rubric_missing"] = (
            missing  # a round written before rubric blocks: mark the key's own list
        )
    return out


def round_from_form(rnd):
    """The grading form as the examiner filled it, as `save` records it: the scaffolding taken
    off (`_form`, `given`, scores left null in a focused question's ART), the rubric's marks
    checked against the coding. Stops when a score is still blank. Returns warnings."""
    rnd.pop(FORM_KEY, None)
    warnings, blank = [], []
    for n, it in enumerate(rnd.get("items") or [], 1):
        if not isinstance(it, dict):
            continue
        name = it.get("key") or "item %d" % n
        it.pop(FORM_GIVEN, None)
        if "mastery" in it and it["mastery"] is None:
            blank.append("%s mastery" % name)
        if it.get("type") == "mcq" and "correct" in it and it["correct"] is None:
            blank.append("%s correct" % name)
        if "confidence" in it and it["confidence"] is None:
            del it["confidence"]
        coding = it.get("coding")
        if isinstance(coding, dict):
            for part in ("art", "idea"):
                scores = coding.get(part)
                if isinstance(scores, dict):
                    left = [k for k, v in scores.items() if v is None]
                    if left and it.get("type") == "case":
                        warnings.append("%s: %s not scored: %s" % (name, part, ", ".join(left)))
                    coding[part] = {k: v for k, v in scores.items() if v is not None}
                    if not coding[part]:
                        del coding[part]
        rubric = it.get("rubric")
        if isinstance(rubric, list) and rubric:
            marks = [e.get("mark") if isinstance(e, dict) else None for e in rubric]
            unmarked = sum(1 for m in marks if m not in RUBRIC_MARKS)
            if unmarked:
                warnings.append(
                    "%s: %d rubric element(s) not marked %s"
                    % (name, unmarked, " / ".join(RUBRIC_MARKS))
                )
            unquoted = sum(
                1
                for e in rubric
                if isinstance(e, dict)
                and e.get("mark") in ("hit", "partial")
                and not str(e.get("quote") or "").strip()
            )
            if unquoted:
                warnings.append(
                    "%s: %d rubric element(s) marked hit or partial without the learner's words in "
                    "`quote` (grading.md section 2.1)" % (name, unquoted)
                )
            short = sum(1 for m in marks if m in ("partial", "missed"))
            errors = len(((coding or {}).get("errors") or []) if isinstance(coding, dict) else [])
            if short > errors:
                warnings.append(
                    "%s: %d rubric element(s) missed or partial but %d error record(s): one error "
                    "per element (coding.md section 3)" % (name, short, errors)
                )
    if rnd.get("drill") and isinstance(rnd["drill"], dict) and rnd["drill"].get("result") is None:
        blank.append("drill result")
    if blank:
        die(
            "the grading form in round.json is not filled in: %s. Fill it in and run save again. Nothing "
            "was recorded." % ", ".join(blank)
        )
    return warnings


# ---------------------------------------------------------------- the draft: prepared text by the marks
#
# ADR 0009: the feedback is assembled from text written and source-checked when the round was
# prepared (the kits' blocks, rule 8) and adapted live to the answer. Once the examiner has marked
# the grading form, `draft` puts the blocks the marks call for into the feedback's order, with the
# rubric as marked and the parts only the answer can prompt left as [live: …]. The examiner
# writes those, rewrites or drops any block, and sends the result. `save` then compares the
# blocks offered with the feedback as sent and records, in the session document only, which were
# used as prepared, changed or left out (prepared_feedback).

DRAFT_FILES = {"questions": "draft_questions.md", "final": "draft.md"}
DRAFT_SENT = {"draft_questions.md": FEEDBACK_QUESTIONS_FILE, "draft.md": FEEDBACK_FILE}
DRAFT_PARTS = ("questions", "case", "all")
MARK_SIGNS = {"hit": "\u2713", "partial": "\u25d0", "missed": "\u2717"}
VERIFY_MARK_RE = re.compile(r"[ \t]*\(verify\)", re.I)
BLOCKS_LINE_RE = re.compile(r"^[ \t>*_`-]*Blocks[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
BLOCK_REF_RE = re.compile(r"\b(Q[1-9][0-9]?|case)(?:\.(\d+))?[ \t]+([a-z]+)\b", re.I)
LEFTOVER_RE = re.compile(r"<!--\s*/?\s*(?:block|draft|notes|check)\b|\[live:", re.I)


def live(what):
    return "[live: %s]" % what


def evidence_flags(text):
    """{block id: [(claim number, status)]} for the claims of an evidence file that are not
    confirmed and name the prepared blocks that state them (`**Blocks:**`, evidence_check.md §4)."""
    flags = {}
    text = text or ""
    starts = list(EVIDENCE_BLOCK_RE.finditer(text))
    for i, m in enumerate(starts):
        block = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        status = STATUS_RE.search(block)
        refs = BLOCKS_LINE_RE.search(block)
        if not status or not refs:
            continue
        st = status.group(1).strip(" \t*_`").lower()
        if st.startswith("confirmed"):
            continue
        n = re.match(r"#{2,4}[ \t]+(\d+)", m.group(0))
        for kid, el, kind in BLOCK_REF_RE.findall(refs.group(1)):
            flags.setdefault(
                block_id(key_id(kid), int(el) if el else None, kind.lower()), []
            ).append((n.group(1) if n else "?", st.split(".")[0][:40]))
    return flags


def rubric_lines(rubric):
    """The rubric as the learner sees it every time: element, mark, and the words that earned it."""
    lines, stage = ["**Rubric**"], None
    for e in rubric or []:
        if not isinstance(e, dict):
            continue
        if e.get("stage") and e["stage"] != stage:
            stage = e["stage"]
            lines.append("Stage %d" % stage)
        mark, quote = e.get("mark"), str(e.get("quote") or "").strip().strip('"\u201c\u201d')
        words = (
            '"%s"' % quote
            if quote
            else "not in your answer"
            if mark == "missed"
            else live("the learner's words that earned the mark")
        )
        lines.append("- %s %s \u2014 %s" % (MARK_SIGNS.get(mark, "?"), e.get("element"), words))
    return lines


def answered_well_today(it):
    """Does the item get its `deeper` block: answered well by its marks (evidence_depth.md)?"""
    if it.get("type") == "mcq":
        return it.get("correct") is True and it.get("confidence") not in ("unsure", "guess")
    marks = [e.get("mark") for e in it.get("rubric") or [] if isinstance(e, dict)]
    mastery = it.get("mastery")
    return "missed" not in marks and (mastery is None or mastery >= 4)


def draft_item(it, blocks, flags, used):
    """The draft of one item's feedback, in the order of feedback_guide.md §2."""
    kid, typ = it.get("key"), it.get("type")
    out = []

    def put(kind, n=None):
        bid = block_id(kid, n, kind)
        text = blocks.get(bid)
        if not text:
            out.append(live("no prepared text for %s: write it from the checked evidence" % bid))
            return
        for claim, status in flags.get(bid, []):
            out.append(
                "<!-- check: claim %s of the evidence file is %s: correct or qualify it here -->"
                % (claim, status)
            )
        out.extend(["<!-- block: %s -->" % bid, VERIFY_MARK_RE.sub("", text), "<!-- /block -->"])
        used.append(bid)

    title = {"mcq": "**%s**" % kid, "focused": "**%s (focused)**" % kid, "case": "**Case**"}.get(
        typ, kid
    )
    out.append(title)
    given = it.get(FORM_GIVEN) or {}
    for p in given.get("positions") or []:
        out.append(
            live(
                'the learner holds a position on "%s": an answer that follows it is no miss, and '
                "the feedback does not reopen it" % p.get("point")
            )
        )
    deep = (given.get("depth") or {}).get("level", 1) > 1 and answered_well_today(it)
    if typ == "mcq":
        out.append(
            live(
                "the correct letter, the learner's answer and the verdict, opening with their own words"
            )
        )
        put("model")
        put("distractors")
        put("hit" if answered_well_today(it) else "missed")
    else:
        out.extend(rubric_lines(it.get("rubric")))
        if not it.get("rubric"):
            out.append(live("no rubric block in the key: mark the elements the key holds"))
        out.append(live("the verdict and the mastery score, opening with the learner's own words"))
        put("model")
        if typ == "focused":
            put("decisive")
        for n, e in enumerate(it.get("rubric") or [], 1):
            if isinstance(e, dict) and e.get("mark") in RUBRIC_MARKS:
                put(e["mark"], n)
        if typ == "case":
            put("differential")
    if deep:
        put(BLOCK_DEEPER)
    if typ == "case":
        put("pearls")
    if typ != "mcq":
        out.append(
            live(
                "credit for anything defensible outside the key; where the evidence differs from "
                "the key, say so and correct it"
            )
        )
    sib = given.get("sibling")
    if sib:
        out.append(
            live(
                "the sibling line: one sentence tying this point to %s, answered on %s"
                % (sib.get("label") or sib.get("subtopic"), sib.get("date"))
            )
        )
    return out


def draft_figure_notes(work):
    """{key id: [lines]}: each finding of the kits' Figures sections with the figure verified for
    it (or "none found"), for the draft's notes beside its item (ADR 0016)."""
    out = {}
    for kit in KIT_FOR.values():
        kp = in_work(work, kit)
        sec = (
            figure_section(CARD_RE.sub("", read_text(kp))) if kp else None
        )  # never a card (rule 13)
        for f in (sec or {}).get("findings") or []:
            el = (
                "%s decisive" % f["item"]
                if f["element"] == "decisive"
                else "%s.%d" % (f["item"], f["element"])
            )
            notes = out.setdefault(f["item"], [])
            notes.append("%s | %s" % (el, " | ".join(f["fields"])))
            notes += ["- " + " | ".join(x) for x in f["figures"]] or ["- none found"]
    return out


def hood_block_of(work, has_case, plan, answered, blocks=None):
    """The id of the round's Under the hood block, from the kit of its last part (rule 8), or None
    when there is none (skipped, the plan asks for none, or a round prepared before the note).
    Only the final message carries it, so it is never read before the round's last answers are
    in; and only for an item the learner answered (`answered`, key ids of the grading form): a
    round stopped before its case gives nothing away of the case set aside."""
    kq = in_work(work, "kit_questions.md")
    if not under_the_hood_expected(plan, read_text(kq) if kq else None):
        return None
    kp = in_work(work, final_kit(has_case))
    if not kp:
        return None
    found = [
        b
        for b, t in parse_blocks(CARD_RE.sub("", read_text(kp)), final_kit(has_case))[0].items()
        if is_hood_block(b) and t and b.split(" ")[0] in answered
    ]
    if blocks is not None:
        found = [b for b in found if blocks.get(b)]
    return found[0] if found else None


def write_draft(work, part):
    """Write the draft of one feedback message (DRAFT_FILES) from the marked grading form and
    the kits' blocks. Returns what `draft` prints: file, blocks used, live parts, flags."""
    path = in_work(work, ROUND_FILE)
    rnd = load_json(path) if path else None
    if not isinstance(rnd, dict) or not isinstance(rnd.get("items"), list):
        die(
            "draft needs the grading form, %s, as `answer` wrote it: file the answers first"
            % ROUND_FILE
        )
    sealed = [p for p in (in_work(work, n) for n in SEALED_FILES) if p]
    headers = key_headers(sealed)[0] if sealed else {}
    items = []
    for it in rnd["items"]:
        if not isinstance(it, dict) or not it.get("key"):
            continue
        it = dict(it, key=key_id(it["key"]))
        it.setdefault(
            "type",
            (headers.get(it["key"]) or {}).get("type") or ("case" if it["key"] == "case" else None),
        )
        if part == "all" or (it.get("type") == "case") == (part == "case"):
            items.append(it)
    if not items:
        die(
            "the grading form has no %s to draft: file that part's last answers first"
            % ("case" if part == "case" else "items" if part == "all" else "short questions")
        )
    unmarked = []
    for it in items:
        if it.get("type") == "mcq" and it.get("correct") is None:
            unmarked.append("%s correct" % it["key"])
        left = sum(
            1
            for e in it.get("rubric") or []
            if not isinstance(e, dict) or e.get("mark") not in RUBRIC_MARKS
        )
        if left:
            unmarked.append("%s: %d rubric element(s)" % (it["key"], left))
    if unmarked:
        die(
            "marks before text: mark the grading form first (%s); then run draft again"
            % "; ".join(unmarked)
        )
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
    has_case = (
        bool((plan.get("counts") or {}).get("case"))
        if plan.get("counts")
        else bool(in_work(work, SEALED_FILES[1]))
    )
    # the learner ended the round before the case (issue #140): the questions' draft is the final
    # one, and the case is set aside (unread, or left ungraded once seen); only an Under the hood note on an item answered is read
    set_aside = part == "questions" and has_case and round_ended(work)
    final = part != "questions" or not has_case or set_aside
    answered = {key_id(it["key"]) for it in rnd["items"] if isinstance(it, dict) and it.get("key")}
    blocks, flags, contradicted = {}, {}, 0
    for sealed, kit in KIT_FOR.items():
        case_part = sealed == SEALED_FILES[1]
        if case_part and (not final or set_aside and not in_work(work, kit)):
            continue  # the case is still sealed: nothing of its kit or evidence
        kp = in_work(work, kit)
        if kp:
            got = parse_blocks(CARD_RE.sub("", read_text(kp)), kit)[0]  # never a card (rule 13)
            if (
                case_part and set_aside
            ):  # set aside: its Under the hood note on an item answered only
                got = {
                    b: t for b, t in got.items() if is_hood_block(b) and b.split(" ")[0] in answered
                }
            blocks.update(got)
        ep = in_work(work, EVIDENCE_FOR[sealed])
        if ep:
            text = read_text(ep)
            for k, v in evidence_flags(text).items():
                if not (case_part and set_aside) or k in blocks:
                    flags.setdefault(k, []).extend(v)
            if not (case_part and set_aside):
                contradicted += contradicted_keys(text) or 0
    told = set_aside and bool(
        in_work(work, FEEDBACK_QUESTIONS_FILE)
    )  # the questions' feedback went out already
    name = DRAFT_FILES["final" if final else "questions"]
    used, lines = (
        [],
        [
            "<!-- draft: prepared text chosen by your marks. Write each [live: ...] part, rewrite or "
            "drop any block the answer calls for, then send it without these comment lines "
            "(grading.md section 2). -->"
        ],
    )
    if contradicted:
        lines.append(
            "<!-- check: the evidence check found %d key(s) contradicted: grade against the "
            "guidance, and correct the key and its blocks -->" % contradicted
        )
    glossary = len(lines)
    lines.append("")
    if told:  # stopped after the questions' feedback: the closing parts of the final feedback only
        items_shown = []
    else:
        items_shown = items
    for it in items_shown:  # A. the reveal, for every item of the part
        bid = block_id(it["key"], None, "reveal")
        if blocks.get(bid):
            lines += [
                "<!-- block: %s -->" % bid,
                VERIFY_MARK_RE.sub("", blocks[bid]),
                "<!-- /block -->",
            ]
            used.append(bid)
        else:
            lines.append(live("the reveal of %s: its topic and why it was chosen" % it["key"]))
    order = {"mcq": 0, "focused": 1, "case": 2}
    if part == "all" and (plan.get("item_order") or rnd.get("item_order")) == "case_first":
        order["case"] = -1
    figure_notes = draft_figure_notes(work) if "figures" in rnd else {}
    for it in sorted(items_shown, key=lambda x: order.get(x.get("type"), 3)):
        lines += [""] + draft_item(it, blocks, flags, used)
        if "figures" in rnd:  # links beside the rubric row or briefing they belong to (ADR 0016)
            notes = figure_notes.get(it["key"])
            if notes:
                lines += ["<!-- notes: Figures, %s -->" % it["key"]] + notes + ["<!-- /notes -->"]
                lines.append(
                    live(
                        "figures for %s: each verified link above beside the rubric row or briefing it "
                        "belongs to, within the round's cap (feedback_guide.md section 2, Figures); "
                        "list each one given in round.json `figures`" % it["key"]
                    )
                )
    lines.append("")
    if not final:
        lines.append(live("one line on the score so far") + " The case follows.")
    else:
        if set_aside:
            lines.append(
                live('one line: %s (never "sealed": rule 11)' % set_aside_line(work).rstrip("."))
            )
        lines.append(
            live(
                "the gap summary for the whole round: new gaps, prior gaps re-tested, transfer, "
                "calibration, mastery 0-5 per topic with a one-line reason, the coding line"
            )
        )
        reading_kit = (
            "kit_case.md" if in_work(work, "kit_case.md") and not set_aside else "kit_questions.md"
        )
        kp = in_work(work, reading_kit)
        body = CARD_RE.sub("", kit_section(read_text(kp), KIT_READING) or "") if kp else None
        if body and body.strip():
            lines += [
                "<!-- notes: Reading -->",
                VERIFY_MARK_RE.sub("", body.strip()),
                "<!-- /notes -->",
            ]
        lines.append(
            live("Further reading: at most two pointers, from the notes above where they fit")
        )
        if "listening" in rnd:
            for sealed, kit in KIT_FOR.items():
                kp = in_work(work, kit) if not (set_aside and sealed == SEALED_FILES[1]) else None
                body = (
                    CARD_RE.sub("", kit_section(read_text(kp), KIT_LISTENING) or "") if kp else None
                )
                if body and body.strip():
                    lines += ["<!-- notes: Listening -->", body.strip(), "<!-- /notes -->"]
            lines.append(
                live(
                    "Listening: one episode per topic, the candidate that matches the learner's gap"
                )
            )
        hood = hood_block_of(work, has_case, plan, answered, blocks)
        if hood:  # last before the reflection prompt (feedback_guide.md §2 E3)
            for claim, status in flags.get(hood, []):
                lines.append(
                    "<!-- check: claim %s of the evidence file is %s: correct or qualify it here -->"
                    % (claim, status)
                )
            lines += [
                "",
                "<!-- block: %s -->" % hood,
                VERIFY_MARK_RE.sub("", blocks[hood]),
                "<!-- /block -->",
            ]
            used.append(hood)
        lines.append(live("the reflection prompt"))
    common = common_abbreviations() or set()
    seen = []
    for b in used:
        for m in ABBREVIATION_RE.finditer(blocks.get(b) or ""):
            if (
                m.group(1) not in common
                and not ROMAN_RE.match(m.group(1))
                and m.group(1) not in seen
            ):
                seen.append(m.group(1))
    lines.insert(
        glossary,
        live(
            'the glossary line, "Abbreviations: ...", for the abbreviations this message '
            "uses%s" % ("; the prepared text uses %s" % ", ".join(seen) if seen else "")
        ),
    )
    with open(os.path.join(work, name), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    out = {
        "ok": True,
        "file": name,
        "part": part,
        "final": final,
        "blocks": len(used),
        "sent_as": DRAFT_SENT[name],
        "live": sum(l.count("[live:") for l in lines),
    }
    if set_aside:
        out["case_set_aside"] = True
    missing = [l for l in lines if l.startswith("[live: no prepared text")]
    if missing:
        out["no_prepared_text"] = len(missing)
    if flags:
        out["checks"] = sum(1 for b in used if b in flags)
    unsettled = (
        unsettled_cards(work, {it["key"] for it in items}) if work_flashcards_on(work) else 0
    )
    if unsettled:  # the examiner writes their verdicts before `save` (#103)
        out["cards_unverified"] = unsettled
    return out


def round_ended(work):
    """Did the learner end the round open in `work` before its end (`turn --label end-round`, issue
    #140)? It is an `end_round` stamp in the round's times.json."""
    return any(e.get("what") == "end_round" for e in read_times(work)["stamps"])


def case_seen(work):
    """Has the learner seen the case of the round open in `work` (Stage 1 at least)? It went out with
    the questions' feedback, or first (case_first, or the case alone), or the learner answered it."""
    times = read_times(work)
    have = {e.get("what") for e in times["stamps"]}
    if in_work(work, FEEDBACK_QUESTIONS_FILE) or "sent:questions_feedback" in have:
        return True
    if times.get("first_block") == "case" and "sent:case" in have:
        return True
    return any(name in ("case", "final") for name, _ in answer_blocks(in_work(work, ANSWERS_FILE)))


def set_aside_line(work):
    """The line of the final feedback when the learner ended the round before the case was done
    (issue #140): "unread" only when the case never went out (#141); one they saw is left ungraded."""
    if case_seen(work):
        return "The case is left ungraded, and its topic comes back in a later round."
    return "The case is set aside unread and comes back in a later round."


def work_flashcards_on(work):
    """Are flashcards on in the ledger of the job open in `work` (issue #113)? True when it cannot
    be read: the draft then asks for the cards' verdicts as before."""
    try:
        info = work_info(work)
        return flashcards_on(current_ledger(work, info)[0]) if info else True
    except CmeError:
        return True


def unsettled_cards(work, keys):
    """How many cards of the items `keys` have no verdict in form in their part's evidence file
    (evidence_check.md §8): without one `save` never releases them. A count only, never which."""
    files = {
        n: read_text(p)
        for n, p in (
            (n, in_work(work, n))
            for n in SEALED_FILES + tuple(KIT_FOR.values()) + tuple(EVIDENCE_FOR.values())
        )
        if p
    }
    evidence = {kit: files.get(EVIDENCE_FOR[sealed]) for sealed, kit in KIT_FOR.items()}
    return sum(
        1
        for c in round_cards(files)[0]
        if c["item"] in keys and not card_verdict(evidence.get(c["kit"]), c.get("fact"))["verdict"]
    )


def cmd_draft(args):
    """Put together the draft of a feedback message from the marked grading form and the kits'
    prepared blocks (ADR 0009). Prints file name and counts only."""
    work, _ = job(args)
    print(json.dumps(write_draft(work, args.part), ensure_ascii=False))


# ---------------------------------------------------------------- the round's commands: answer, save, close


def shingles(text, n=3):
    words = re.findall(r"[a-z0-9\u00c0-\u024f]+(?:[.,/-][a-z0-9]+)*", (text or "").lower())
    return {tuple(words[i : i + n]) for i in range(max(1, len(words) - n + 1))} if words else set()


def block_use(block, sent):
    """How a prepared block reached the feedback as sent: "as_prepared", "changed" or "discarded",
    by the share of its three-word runs that are in the message."""
    mine = shingles(VERIFY_MARK_RE.sub("", block))
    if not mine:
        return "as_prepared"
    share = len(mine & sent) / float(len(mine))
    return "as_prepared" if share >= 0.9 else "changed" if share >= 0.2 else "discarded"


def prepared_feedback(work, warnings):
    """What `save` records in the session document of the prepared text: the blocks each draft
    offered, sorted by how they reached the feedback as sent. None when no draft was made."""
    out, any_draft = {"offered": 0, "as_prepared": [], "changed": [], "discarded": []}, False
    for name, sent_name in DRAFT_SENT.items():
        dp = in_work(work, name)
        if not dp:
            continue
        any_draft = True
        sp = in_work(work, sent_name)
        if name == DRAFT_FILES["questions"] and not sp:
            sp = in_work(work, FEEDBACK_FILE)
        sent = shingles(read_text(sp)) if sp else set()
        for bid, text in parse_blocks(read_text(dp), name)[0].items():
            out["offered"] += 1
            out[block_use(text, sent)].append(bid)
    if not any_draft:
        if any(
            parse_blocks(read_text(p))[0] for p in (in_work(work, k) for k in KIT_FOR.values()) if p
        ):
            warnings.append(
                "the kits hold prepared blocks but no draft was made: mark the grading form, run "
                "`draft`, and write the feedback from it (grading.md section 2)"
            )
        return None
    return out


def under_the_hood_note(work, rnd):
    """What `save` keeps in the session document of the round's Under the hood note (ADR 0017):
    {"item", "topic", "title", "text"}, the prepared and source-checked text, when the final
    draft offered it and the final feedback as sent carries it (not left out). None otherwise:
    no note this round, no final draft, or the round ended before its last part."""
    dp, sp = in_work(work, DRAFT_FILES["final"]), in_work(work, FEEDBACK_FILE)
    if not dp or not sp:
        return None
    answered = {
        key_id(it.get("key") or ""): it for it in rnd.get("items") or [] if isinstance(it, dict)
    }
    hood = [
        (b, t)
        for b, t in parse_blocks(read_text(dp), DRAFT_FILES["final"])[0].items()
        if is_hood_block(b) and b.split(" ")[0] in answered
    ]
    if not hood or block_use(hood[0][1], shingles(read_text(sp))) == "discarded":
        return None
    bid, text = hood[0]
    kid = bid.split(" ")[0]
    topic = next(
        (
            it.get("topic")
            for it in rnd.get("items") or []
            if isinstance(it, dict) and key_id(it.get("key") or "") == kid
        ),
        None,
    )
    title, body = hood_parts(text)
    return {"item": kid, "topic": topic, "title": title or KIT_HOOD, "text": body}


def reflection_guide(items, ask_sources):
    """`_form` of the reflection form."""
    how = [
        "Fill this file in place from the learner's reflection; `close` reads it. Skipped → set "
        "`skipped` true and leave the rest.",
        "`topic_comfort` 1-5 per topic as the learner rated it, `performance` 1-5, `solid` and `gaps` "
        "in the learner's words, `reading_minutes` the further reading they report (null when none).",
        "`self_gaps`: each shaky area as a precise gap on a blueprint ID (source self); an ID the "
        "blueprint lacks gets `domain` and `label` too.",
        "`grade_changes`: every dispute settled now, one entry each, also when the grade stands "
        "(`upheld`, `from` = `to`) and when the learner challenged a teaching point rather than a mark "
        "(the item's score as `from` and `to`, the outcome saying who was right); `items` (the item's "
        "new score and coding, matched by type and topic) only when a score changed. Not for a score "
        "the learner sets: that is `learner_scores`.",
        '`learner_scores` ("record it as 4"), `learner_closed_gaps` ("close that gap") and '
        '`learner_stops` ("I know this, stop bringing it back", with the position note when the '
        "learner gave one): only what the learner said, matched by topic, and by type where the round "
        "has two items on it (disputes.md).",
    ]
    if ask_sources:
        how.append(
            "`podcast_sources`: the shows the learner named to trust or to avoid, if asked this "
            "round; leave null when none were named."
        )
    how.append(
        'With it, write B.md (session_log.md section 3): "### Discussion (verbatim)", "### Grade '
        'changes" (each dispute, from → to, the reason and the outcome; "None." otherwise), '
        '"### Coded analysis" (from the `coding` of each item in record.json), "### Errata" only '
        "when there are any; `close` adds the reflection above them."
    )
    shapes = {
        "self_gap": {
            "topic": "<blueprint ID>",
            "gap": "…",
            "source": "self",
            "domain": "only for a new ID",
            "label": "only for a new ID",
        },
        "grade_change": {
            "item": "Q2",
            "topic": "<blueprint ID>",
            "from": 3,
            "to": 3.5,
            "outcome": list(DISPUTE_OUTCOMES),
        },
        "item": {"type": "case", "topic": "<blueprint ID>", "mastery": 3.5},
        "learner_score": {
            "item": "Q2",
            "type": "mcq",
            "topic": "<blueprint ID>",
            "score": 4,
            "note": "the learner's words",
        },
        "learner_closed_gap": {
            "gap": "<gap ID>, or topic: <blueprint ID>",
            "note": "the learner's words",
        },
        "learner_stop": {
            "item": "Q3",
            "type": "focused",
            "topic": "<blueprint ID>",
            "score": "%d unless the learner named one" % STOP_SCORE,
            "position": {"point": "the one decision point", "text": "the learner's words"},
        },
    }
    if ask_sources:
        shapes["podcast_sources"] = {"trusted": ["show"], "avoid": ["show"]}
    return {"how": how, "round": items, "shapes": shapes}


def reflection_items(work, st):
    """The items the reflection is about: [{"item"?, "type", "topic", "label"}], from the round
    record of this job, otherwise from the unreflected session of the ledger."""
    rec = in_work(work, RECORD_FILE)
    try:
        rnd = load_json(rec) if rec else None
    except CmeError:
        rnd = None
    labels = bp_topics(st)
    out = []
    if rnd and rnd.get("log_id") == st.get("unreflected"):
        for it in rnd.get("items") or []:
            out.append(
                dict(
                    ({"item": it["key"]} if it.get("key") else {}),
                    type=it.get("type"),
                    topic=it.get("topic"),
                    label=it.get("label"),
                )
            )
        return out
    sess = next((s for s in st["sessions"] if s.get("id") == st.get("unreflected")), None)
    for it in (sess or {}).get("items") or []:
        out.append(
            {
                "type": it.get("type"),
                "topic": it.get("topic"),
                "label": (
                    (labels.get(it.get("topic")) or {}).get("label")
                    or (st.get("topics", {}).get(it.get("topic")) or {}).get("label")
                ),
            }
        )
    return out


def write_reflection_form(work):
    """Write the reflection form, W/reflection.json, when the reflection arrives and there is none
    yet. Returns what `answer` prints about it, or None."""
    info = work_info(work)
    path = os.path.join(work, REFLECTION_FILE)
    if not info:
        return None
    if os.path.isfile(path):
        return {
            "file": REFLECTION_FILE,
            "kept": "reflection.json is already there: it was left as it is",
        }
    try:
        st, _ = current_ledger(work, info)
    except CmeError:
        return None
    if not st.get("unreflected"):
        return None
    items = reflection_items(work, st)
    ask = listening_status(st).get("ask_sources")
    form = {
        FORM_KEY: reflection_guide(items, ask),
        "topic_comfort": {it["topic"]: None for it in items if it.get("topic")},
        "performance": None,
        "solid": "",
        "gaps": "",
        "reading_minutes": None,
        "skipped": False,
        "self_gaps": [],
        "grade_changes": [],
        "items": [],
        "learner_scores": [],
        "learner_closed_gaps": [],
        "learner_stops": [],
    }
    if ask:
        form["podcast_sources"] = None
    save_json(form, path)
    return {
        "file": REFLECTION_FILE,
        "session": st["unreflected"],
        "topics": len(form["topic_comfort"]),
    }


def reflection_from_form(refl):
    """The reflection form as filled, as `close` applies it: the scaffolding and blanks taken off."""
    if not isinstance(refl, dict):
        return refl
    refl = dict(refl)
    refl.pop(FORM_KEY, None)
    if isinstance(refl.get("topic_comfort"), dict):
        refl["topic_comfort"] = {k: v for k, v in refl["topic_comfort"].items() if v is not None}
    for k in ("performance", "reading_minutes", "podcast_sources"):
        if k in refl and refl[k] is None:
            del refl[k]
    for k in ("solid", "gaps"):
        if refl.get(k) == "":
            del refl[k]
    stops = []
    for req in refl.get("learner_stops") or []:
        if isinstance(req, dict):
            req = {k: v for k, v in req.items() if v is not None}
            pos = req.get("position")
            if isinstance(pos, dict) and not any(
                (pos.get(k) or "").strip() for k in ("point", "text")
            ):
                del req["position"]
        stops.append(req)
    if "learner_stops" in refl:
        refl["learner_stops"] = stops
    return refl


def cmd_answer(args):
    """Append what the learner answered for one part to the work folder's answers.md, as it was
    written. Earlier parts are never rewritten; the same text for the same part is added once."""
    if not os.path.isdir(args.work):
        die("work folder not found: %s" % args.work)
    if args.file:
        try:
            text = read_text(args.file)
        except OSError:
            die("file not found: %s" % args.file)
    elif args.text is not None:
        text = args.text
    else:
        text = sys.stdin.read()
    text = text.strip("\n")
    if not text.strip():
        die("no answer text: give --file, --text, or the text on standard input")
    stamp_time(args.at)  # a bad --at stops here, before anything is written
    if ANSWER_MARK_RE.search(text):
        die(
            "the text holds an answers marker (<!-- answers … -->); remove that line and add it again"
        )
    path = os.path.join(args.work, ANSWERS_FILE)
    have = answer_blocks(path)
    out = {"ok": True, "part": args.part, "chars": len(text)}
    if (args.part, text.strip()) in have:
        out["already_added"] = True
    else:
        before = read_text(path) if os.path.isfile(path) else ""
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(
                ("\n" if before and not before.endswith("\n") else "")
                + "<!-- answers: %s -->\n%s\n<!-- /answers -->\n" % (args.part, text)
            )
        have.append((args.part, text.strip()))
        out["at"] = stamp(
            args.work, "answer:" + args.part, args.at
        )  # when the learner's message arrived
    out["parts"] = [name for name, _ in have]
    keys = part_keys(args.work, args.part)
    depth, positions = answer_depth(args.work, args.part, today_from(args), keys)
    if depth:
        out["depth"] = depth
    if positions:
        out["positions"] = positions
    siblings = answer_siblings(keys)
    if siblings:
        out["siblings"] = siblings
    # the form the examiner fills: the grading form once a part's answers are in, the
    # reflection form when the reflection arrives
    form = (
        write_reflection_form(args.work)
        if args.part == "reflection"
        else write_grading_form(args.work, args.part, today_from(args), keys)
    )
    if form:
        out["form"] = form
    print(json.dumps(out, ensure_ascii=False))


def cmd_save(args):
    """First save after the feedback: record the round, the session document (part A) and the
    page file, in one go, into the publish set. Everything is found in the work folder by its fixed
    name. It starts from the current ledger (so a settings change made earlier in the same job is
    kept). Run again in the same job, it undoes the round it recorded and records it again
    (record_round with `again`), so it gives the same result."""
    work, info = job(args)
    today = today_from(args)
    round_src = in_work(work, ROUND_FILE)
    if not round_src:
        die("save needs %s in the work folder" % ROUND_FILE)
    rnd = load_json(round_src) or {}
    cur, _ = current_ledger(work, info)
    refuse_newer(cur, work)  # before anything is written: the round's files stay as they are
    sid = rnd.get("log_id") or info.get("session_id") or cur.get("next_id")
    if info.get("closed") == sid:
        die(
            "round %s is already closed in this work folder: saving it again would undo its reflection"
            % sid
        )
    again = None
    if has_session(cur, sid):
        again = next((s for s in cur["sessions"] if s.get("id") == sid), None)
        if (info.get("saved") or {}).get("session") != sid or again is not cur["sessions"][-1]:
            die(
                "the ledger read from the store already holds round %s: start the round again on a fresh "
                "read of the store (`start --work %s --store DIR`)" % (sid, work)
            )
    sealed = [p for p in (in_work(work, n) for n in SEALED_FILES) if p]
    answers = [p for p in (in_work(work, ANSWERS_FILE),) if p]
    feedback = in_work(work, FEEDBACK_FILE)
    feedback_questions = in_work(work, FEEDBACK_QUESTIONS_FILE)
    stage2 = in_work(work, STAGE2_FILE)
    rnd["log_id"] = sid
    if not rnd.get("date"):
        rnd["date"] = iso(today)
    warnings = []
    # the time so far, from the stamps (the reflection is still to come: `close` completes it)
    times = stamped(work, "save", args.at, once=True)
    measured = measured_time(times, sid)
    if measured:
        rnd.update(measured)
    # the grading form as filled (answer wrote it), without its scaffolding
    warnings.extend(round_from_form(rnd))
    # the round record: what the author wrote in the key headers + what the examiner graded
    plan_path = in_work(work, PLAN_FILE)
    keys = fill_round_from_keys(rnd, sealed, load_json(plan_path) if plan_path else None)
    if keys:
        warnings.extend(keys.pop("warnings"))
    wrong = subtopic_problems(cur, rnd.get("items"))
    if wrong:
        die(
            "the round names a sub-topic the blueprint does not have under its topic: "
            + "; ".join(wrong)
            + ". Correct 'subtopic' in the key header (references/standards.md, rule 9), or in round.json, "
            "and run save again. Nothing was recorded."
        )
    reading = reading_pointers(rnd, warnings)  # after the keys: the items have their topics
    listening = listening_picks(rnd, warnings)
    figures = figure_links(rnd, warnings, figures_status(cur))
    if not feedback and not feedback_questions:
        die("save needs the feedback as sent: %s in the work folder" % FEEDBACK_FILE)
    st = cur
    gen_before = st.get("gen")
    if again is not None:
        repeat_write(st, info["saved"]["gen"])
    # the round mix set on the page is kept in the ledger from now on
    prefs_changes = apply_prefs(st, info.get("prefs"), warnings)
    # the cards of the items graded leave the kit (rule 13); an item never reached keeps its own
    # sealed, and so does every card with flashcards off, a page setting included (issue #113)
    cards = release_cards(
        work, rnd, set((keys or {}).get("filled") or []), sid, today, warnings, st
    )
    md = assemble_part_a(
        sealed,
        answers,
        feedback,
        rnd.get("item_order") or st["config"]["item_order"],
        warnings,
        feedback_questions,
        read_text(stage2) if stage2 else None,
    )
    for label, path in (
        ("questions' feedback", feedback_questions),
        ("final feedback", feedback),
        ("Stage 2", stage2),
    ):
        found = internal_terms(read_text(path)) if path else []
        if found:  # plain language: logged as sent; next time, write it for the learner
            warnings.append(
                "the %s as sent names the skill's own machinery (%s): feedback_guide.md "
                "section 6.3" % (label, ", ".join(found))
            )
        if path and LEFTOVER_RE.search(read_text(path)):
            warnings.append(
                "the %s as sent still holds the draft's comment lines or a [live: …] part: "
                "logged as sent (grading.md section 2)" % label
            )
    adapted = prepared_feedback(work, warnings)
    hood = under_the_hood_note(work, rnd)
    res = record_round(st, copy.deepcopy(rnd), today, again)
    if (
        again is None
    ):  # before any file is written: a save interrupted after the ledger can run again
        info["saved"] = {"session": sid, "gen": [gen_before, st["gen"]]}
        save_json(info, os.path.join(work, WORK_FILE))
    doc = session_doc_a(rnd, sid, md, today)
    if measured:
        doc["minutes"], doc["timing"] = measured["minutes"], measured["timing"]
        res["minutes"], res["timing"] = measured["minutes"], measured["timing"]
    if reading is not None:
        doc["reading"] = reading
    if listening is not None:
        doc["listening"] = listening
    if figures is not None:
        doc["figures"] = figures
    if hood is not None:
        doc["under_the_hood"] = hood  # the round's Under the hood note, as sent (rule 8)
    if adapted is not None:
        doc["prepared_feedback"] = (
            adapted  # the log only: never in the feedback, never in the ledger
        )
    if cards is not None:
        doc["cards"] = cards[0]  # the session document only: `close` writes the Anki file
    note_card_facts(st, sid, cards[0] if cards else [])  # the fact-key index for the author (#105)
    if cards and cards[0] and store_kind(info) == "page":
        deck_owe(st, sid)  # owed to the deck until a close sends it (#104)
    if (
        store_kind(info) == "page"
    ):  # rewrites sent and suggestions handed: not asked for again (#106)
        deck_rewritten(
            st,
            sid,
            cards[0] if cards else [],
            load_json(plan_path) if plan_path else None,
            card_files(work),
        )
    if cards:  # what each card cites, for a changed source (#108)
        note_card_sources(st, cards[0], load_json(plan_path) if plan_path else None, today)
    # `--deck` (a page store): the cards go to the deck now, not at the close, so that a round whose
    # reflection never comes still reaches it; its summary feeds back as at the close
    deck = deck_input(getattr(args, "deck", None)) if store_kind(info) == "page" else None
    sent_deck = fed = None
    if deck is not None:
        sent_deck = write_deck(work, info, st, sid, cards[0] if cards else [], deck, today)
        fed = deck_feedback(st, deck.get("summary"), today, sid)
        if fed is not None:
            sent_deck = dict(
                sent_deck or {"title": DECK_TITLE, "url": st["deck"].get("url"), "files": []}, **fed
            )
    owed = deck_owed(st, sid) if store_kind(info) == "page" else []
    suspend = deck_suspend_owed(st) if store_kind(info) == "page" else 0

    def then(rec, path):
        page_warnings = list(rec.get("warnings") or [])
        rec = report(path, os.path.getsize(path), dict(res, **rec))
        rec["warnings"] = (
            list(res.get("warnings") or []) + page_warnings
        )  # the round's own and the page's
        with open(os.path.join(work, PART_A_FILE), "w", encoding="utf-8") as fh:
            fh.write(md)
        if prefs_changes:
            rec["page_settings_applied"] = prefs_changes
        if keys:
            rec["keys"] = keys
        if reading is not None:
            rec["reading"] = len(reading)
        if listening is not None:
            rec["listening"] = len(listening)
        if figures is not None:
            rec["figures"] = len(figures)
        if cards is not None:
            rec["cards"] = dict(cards[1])
            # `deck`: a page store, whose close sends the cards to the flashcard deck (references/deck.md)
            if cards[0] and store_kind(info) == "page" and sid in deck_ledger(st)["owed"]:
                rec["cards"]["deck"] = True
        if owed:  # earlier rounds whose close never ran: their cards go with this close
            rec["deck_owed"] = owed
        if (
            suspend
        ):  # cards to set aside in the deck, or to bring back: the close sends the list (#108)
            rec["deck_suspend"] = suspend
        if sent_deck is not None:  # sent now (`--deck`): files to publish to the deck
            rec["deck"] = sent_deck
        if deck is not None and sid not in deck_ledger(st)["owed"]:
            info["deck_sent"] = sid  # the close does not send this round's cards again
        else:
            info.pop("deck_sent", None)
        if fed is not None:  # for the close's testing-mode check (#114)
            info["deck_fed"] = dict(fed, session=sid)
        else:
            info.pop("deck_fed", None)
        save_json(info, os.path.join(work, WORK_FILE))
        if hood is not None:
            rec["under_the_hood"] = True
        if adapted is not None:
            rec["prepared_feedback"] = {
                k: (v if isinstance(v, int) else len(v)) for k, v in adapted.items()
            }
        save_json(
            rnd, os.path.join(work, RECORD_FILE)
        )  # the round record as recorded, beside round.json
        if times.get("session") == sid:
            save_json(times, os.path.join(work, TIMES_FILE))
        if block_end(st):
            rec["next_block"] = block_end(st)  # tell the learner its `line` in the closing message
        rec["warnings"] = list(rec.get("warnings") or []) + warnings
        rec["transcript_chars"] = len(md)
        return rec

    commit(work, info, {}, st, today, ROUND, counted=True, session=doc, then=then, indent=1)


def anki_delivery(anki, deck):
    """The close's delivery step for the round's Anki file (#132): the work folder is the
    assistant's, never the learner's, so the file reaches them only attached to the close
    message. A page store's deck comes first; the file goes with it, for those who use Anki."""
    where = (
        "%s (in the work folder, which the learner cannot open: never say the file is in their "
        "folder or store)" % anki
    )
    if deck:
        step = (
            "the cards go to the deck first (deck.md §2): one line on them in their deck; attach the "
            "Anki file to the close message as well, for Anki: %s" % where
        )
    else:
        step = (
            "attach the Anki file to the close message, with one line that it imports into Anki: %s"
            % where
        )
    return {"attach": anki, "to": "the close message", "deck": bool(deck), "step": step}


def cmd_close(args):
    """Second save after the reflection: apply the reflection, add part B to the session
    document, update the page file, all into the publish set. It continues from the current ledger
    (what `save` wrote in this job, or the ledger as read when the reflection is given at a
    later session) and reads reflection.json, B.md and the reflection added with `answer` from
    the work folder; the session document comes from the publish set or the store copy."""
    work, info = job(args)
    today = today_from(args)
    reflection = args.reflection or in_work(work, REFLECTION_FILE)
    if not reflection:
        die(
            "close needs the reflection: %s in the work folder, or --reflection '<json>'"
            % REFLECTION_FILE
        )
    st, _ = current_ledger(work, info)
    refuse_newer(st, work)  # before anything is written: the round's files stay as they are
    frm = in_work(work, CLOSE_FROM_FILE)
    again = load_json(frm) if not st.get("unreflected") and info.get("closed") and frm else None
    if again:  # run again after a correction: the round as it stood before its reflection
        sid = again["session"]
        sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
        if sess != again["entry"]:
            die(
                "round %s was changed after its close (override): close cannot run again; a further change "
                "goes in with override" % sid
            )
        base = again["round"]
        repeat_write(st, again["gen"])
    else:
        sid = args.session or st.get("unreflected")
        own = (info.get("saved") or {}).get("session")
        mine = (
            next((s for s in st["sessions"] if s.get("id") == own), None)
            if own and not args.session
            else None
        )
        if mine is not None and own != sid and (mine.get("reflection") or {}).get("skipped"):
            # this job's round, finalised without its reflection by a round another device saved
            # meanwhile (a rebase): its reflection is applied to it all the same, never dropped
            sid = own
        sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
        if sess is not None and sess is mine and sid != st.get("unreflected"):
            base = round_from_entry(st, sess)
            base.pop("reflection", None)
        elif not sess or sid != st.get("unreflected"):
            die(
                "no unreflected session to update (last: %s)"
                % (st["sessions"][-1].get("id") if st["sessions"] else None)
            )
        else:
            base = round_from_entry(st, sess)
    gen_before = st.get("gen")
    times = stamped(
        work, "close", args.at, once=True
    )  # the reflection arrived: the round's clock stops
    measured = measured_time(times, sid)
    deck = deck_input(args.deck)  # the deck as read at the close (#104), before anything is written
    refl = reflection_from_form(
        load_json_arg(reflection) or {}
    )  # the reflection form, without its scaffolding
    res = reflect_round(st, refl, today, sid, measured, base)
    md_path = in_work(work, PART_B_FILE)
    md_b = read_text(md_path) if md_path else ""
    said = "\n\n".join(
        body for name, body in answer_blocks(in_work(work, ANSWERS_FILE)) if name == "reflection"
    )
    if said and not REFLECTION_HEADING_RE.search(md_b):
        md_b = "### Reflection (verbatim)\n\n%s\n\n%s" % (said, md_b.lstrip("\n"))
    if not md_b.strip():
        die(
            "close needs part B: %s in the work folder, or the reflection added with "
            "`answer --part reflection`" % PART_B_FILE
        )
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    if doc.get("id") and doc["id"] != sid:
        die("session document %s does not match the reflected session %s" % (doc.get("id"), sid))
    # the podcast sources are asked for once, in the first Listening section: what the learner
    # answered is in the reflection; no answer is kept as "none named", so it is not asked again
    if refl.get("podcast_sources") is not None:
        st["profile"]["podcast_sources"] = podcast_sources(
            refl["podcast_sources"], "reflection podcast_sources"
        )
        res["podcast_sources"] = st["profile"]["podcast_sources"]
    elif st["profile"]["podcast_sources"] is None and "listening" in doc:
        st["profile"]["podcast_sources"] = podcast_sources(None)
    doc["closing"] = md_b
    doc["reflected"] = True
    doc.pop("learner_changes", None)  # close can run again: only this run's count
    if res.get(
        "learner_changes"
    ):  # in the log whoever wrote part B: both scores, who closed the gap
        doc["learner_changes"] = res["learner_changes"]
        doc["closing"] = (
            md_b.rstrip()
            + "\n\n"
            + learner_changes_md(res["learner_changes"], "### Set by the learner")
        )
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if sess and isinstance(sess.get("score"), (int, float)):
        doc["score"] = sess["score"]
    if sess and isinstance(sess.get("timing"), dict):
        doc["minutes"], doc["timing"] = sess.get("minutes"), sess["timing"]
        res["minutes"], res["timing"] = sess.get("minutes"), sess["timing"]
    hint = time_hint(st)
    if hint:
        res["time_hint"] = hint["text"]  # one line of the closing message
    asked = requested_at_close(work, doc, sid, today, res.setdefault("warnings", []), st)
    if not res["warnings"]:
        res.pop("warnings")
    if doc.get("cards"):  # the round's released cards, for Anki (rule 13)
        os.makedirs(os.path.join(work, ANKI_DIR), exist_ok=True)
        anki = os.path.abspath(os.path.join(work, ANKI_DIR, ANKI_FILE % sid))
        with open(anki, "w", encoding="utf-8", newline="") as fh:
            fh.write(anki_text(doc["cards"]))
        res["cards"] = {
            "count": len(doc["cards"]),
            "from_gap": sum(1 for c in doc["cards"] if c.get("from_gap")),
            "anki": anki,
        }
        if (
            asked is not None
        ):  # the learner's requested cards in the round's (#109), those added now among them
            res["cards"]["requested"] = sum(1 for c in doc["cards"] if c.get("requested"))
            res["cards"]["requested_now"] = asked
    if store_kind(info) == "page":  # the deck (#104): its files, the due snapshot
        mine = (
            [] if info.get("deck_sent") == sid else doc.get("cards") or []
        )  # the save sent them (`save --deck`)
        sent = write_deck(work, info, st, sid, mine, deck, today)
        if sent is not None:
            res["deck"] = sent
        fed = deck_feedback(st, (deck or {}).get("summary"), today, sid)  # reviews feed back (#106)
        if fed is not None:
            res.setdefault(
                "deck", {"title": DECK_TITLE, "url": st["deck"].get("url"), "files": []}
            ).update(fed)
    else:
        fed = None
    if res.get("cards"):  # the file reaches the learner only attached (#132)
        res["cards"]["deliver"] = anki_delivery(res["cards"]["anki"], "deck" in res)
    if (
        fed is None
        and isinstance(info.get("deck_fed"), dict)
        and info["deck_fed"].get("session") == sid
    ):
        fed = info["deck_fed"]  # the save read the deck's summary (`save --deck`)
    cards_check = testing_cards(st, doc, fed)  # testing mode (#114): the cards question, the flags
    if cards_check is not None:
        res["testing_cards"] = cards_check

    def then(ref, path):
        page_warn = ref.pop("warnings", [])
        ref = report(path, os.path.getsize(path), dict(res, **ref))
        ref["warnings"] = list(ref.get("warnings") or []) + page_warn
        save_json(
            {
                "session": sid,
                "round": base,
                "gen": [gen_before, st["gen"]],
                "entry": next(s for s in st["sessions"] if s.get("id") == sid),
            },
            os.path.join(work, CLOSE_FROM_FILE),
        )
        info["closed"] = sid
        if cards_check is not None:
            info["testing_cards"] = dict(cards_check, session=sid)  # for `testing-note`
        else:
            info.pop("testing_cards", None)
        save_json(info, os.path.join(work, WORK_FILE))
        if times.get("session") == sid:
            save_json(times, os.path.join(work, TIMES_FILE))
        if block_end(st):
            ref["next_block"] = block_end(st)  # tell the learner its `line` in the closing message
        return ref

    # the prepared round is left as it is: the reflection moves content_gen, so a round prepared
    # before it no longer fits (prepared_fits), and the next one is prepared after this close
    commit(
        work,
        info,
        {},
        st,
        today,
        ROUND,
        counted=True,
        session=doc,
        keep_prepared=True,
        then=then,
        indent=1,
    )


# ---------------------------------------------------------------- testing mode: verify, testing-note


def same_content(a, b):
    if a.endswith(".json"):
        try:
            return load_json(a) == load_json(b)
        except CmeError:
            return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return fa.read() == fb.read()


def cmd_verify(args):
    """Testing mode: compare the publish set with what the store holds after the save (a fresh
    read of the store in --store). Writes <work>/verify.json."""
    work, info = job(args)
    wanted = publish_set(work, info)
    if not wanted:
        die("verify: the publish set of %s is empty, nothing was written in this job" % work)
    missing, mismatched = [], []
    found = store_documents(args.store)[0]
    for f in wanted:
        got = found.get(f["as"]) or store_copy_file(args.store, f["as"])
        if not got:
            missing.append(f["as"])
        elif not same_content(f["path"], got):
            mismatched.append(f["as"])
    res = {
        "ok": not missing and not mismatched,
        "checked": len(wanted),
        "missing": missing,
        "mismatched": mismatched,
    }
    save_json(res, os.path.join(work, VERIFY_FILE))
    print(json.dumps(res, indent=1))


def job_session(work, info, st, session=None):
    """The session a job's note or addendum belongs to: the one named, else this job's round
    when it is recorded, else the round closed in this job, else the last one in the ledger."""
    if session:
        return session
    for sid in (info.get("session_id"), info.get("closed")):
        if sid and has_session(st, sid):
            return sid
    log = st["previous"] + st["sessions"]
    if not log:
        die("the ledger holds no session yet")
    return log[-1].get("id")


def testing_cards(st, doc, fed):
    """Testing mode (#114): what `close` prints as `testing_cards` and `testing-note` keeps with the
    note: `released`, the cards this round released, and `flagged_since_last`, the cards flagged
    wrong on the deck page since the last close that read its summary (null when this close read
    none: a folder store, or no deck yet). `ask` says whether the close message asks the cards
    question (the round released cards). None when testing mode or flashcards are off."""
    if not st["config"].get("testing") or not flashcards_on(st):
        return None
    released = len(doc.get("cards") or [])
    return {
        "released": released,
        "flagged_since_last": fed.get("flagged_new") if fed else None,
        "ask": released > 0,
    }


def cmd_testing_note(args):
    """Testing mode: the learner's quick feedback and the store check (<work>/verify.json, when
    `verify` was run), added to the publish set as data/testing/<id>.json."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    sid = job_session(work, info, st, args.session)
    fb = load_json_arg(args.feedback) or {}
    ver = in_work(work, VERIFY_FILE)
    cards = info.get("testing_cards") if isinstance(info.get("testing_cards"), dict) else None
    note = {
        "session": sid,
        "date": iso(today),
        "skill_version": SKILL_VERSION,
        "feedback": fb,
        "store_check": load_json(ver) if ver else None,
        # the cards question's context (#114): what the round released, the flags since the last close
        "cards_check": {k: cards.get(k) for k in ("released", "flagged_since_last")}
        if cards and cards.get("session") == sid
        else None,
    }
    commit(
        work,
        info,
        {"ok": True, "session": sid},
        files=[("data/testing/%s.json" % sid, note)],
        indent=1,
        ascii=True,
    )


# ---------------------------------------------------------------- log documents: addendum, review-doc; rebuild-page, import


def cmd_addendum(args):
    """Append a discussion that continued after the close to a session document (default: the
    last session), into the publish set."""
    work, info = job(args)
    st, _ = current_ledger(work, info)
    sid = job_session(work, info, st, args.session)
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    try:
        add = read_text(args.md).strip()
    except OSError:
        die("file not found: %s" % args.md)
    doc["addendum"] = ((doc.get("addendum") or "").rstrip() + "\n\n" + add).strip() + "\n"
    commit(
        work,
        info,
        {"ok": True, "session": sid, "chars": len(doc["addendum"])},
        files=[(session_path(doc.get("id") or sid), doc)],
        ascii=True,
    )


def layout_file(root, rel, obj):
    """Write a store document into a folder in the store's layout (the maintenance tools)."""
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    save_json(obj, path)
    return {"as": rel, "path": os.path.abspath(path)}


def cmd_rebuild_page(args):
    """Maintenance: rebuild data/page.json in a folder holding the store's layout, from the
    session and review files and the ledger (the old name of this command is `reindex`). A page
    file or an old index already there supplies the entries of sessions whose files are missing."""
    root = args.root
    ledger = os.path.join(root, *STATE_PATH.split("/"))
    if not os.path.exists(ledger):
        die(
            "no ledger at %s: the page file is built from the ledger and the session files" % ledger
        )
    st = make_current(load_json(ledger))
    lists = page_lists(store_copy_file(root, PAGE_PATH), store_copy_file(root, OLD_INDEX_PATH))
    sdir = os.path.join(root, "data", "sessions")
    for fn in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
        if fn.endswith(".json"):
            page_put_session(lists, load_json(os.path.join(sdir, fn)))
    rdir = os.path.join(root, "data", "reviews")
    for fn in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if fn.endswith(".json"):
            page_put_review(lists, load_json(os.path.join(rdir, fn)))
    page = page_doc(st, lists)
    f = layout_file(root, PAGE_PATH, page)
    print(
        json.dumps(
            {
                "ok": True,
                "files": [f],
                "sessions": len(page["sessions"]),
                "reviews": len(page["reviews"]),
            }
        )
    )


def cmd_import(args):
    """Split a page export ({state, sessions, reviews}) into the file layout, ready to publish
    or copy: session and review files first, then the page file, the ledger last."""
    src = load_json(args.export)
    state = src.get("state") if isinstance(src, dict) else None
    if not state:
        die("the export has no 'state' (a Clinical CME page export is {state, sessions, reviews})")
    read = make_current(
        copy.deepcopy(state)
    )  # the page is built from the ledger as the engine reads it; the
    os.makedirs(args.out_dir, exist_ok=True)  # ledger itself is written as it came
    files = []
    lists = {"sessions": [], "reviews": [], "library": []}
    for d in src.get("sessions") or []:
        if not d.get("id"):
            continue
        files.append(layout_file(args.out_dir, session_path(d["id"]), d))
        page_put_session(lists, d)
    for r in src.get("reviews") or []:
        date = r.get("date") or r.get("id")
        if not date:
            continue
        r = dict(r, date=date)
        files.append(layout_file(args.out_dir, review_path(date), r))
        page_put_review(lists, r)
    files.append(layout_file(args.out_dir, PAGE_PATH, page_doc(read, lists)))
    files.append(layout_file(args.out_dir, STATE_PATH, state))
    print(
        json.dumps(
            {
                "ok": True,
                "gen": state.get("gen"),
                "next_id": state.get("next_id"),
                "sessions": len(src.get("sessions") or []),
                "reviews": len(src.get("reviews") or []),
                "files": files,
            },
            indent=1,
            ensure_ascii=False,
        )
    )


def cmd_review_doc(args):
    """Wrap a review report (Markdown) as data/reviews/<date>.json and list it in the page file,
    both into the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    try:
        text = read_text(args.md)
    except OSError:
        die("file not found: %s" % args.md)
    date = args.date or iso(today)
    doc = {
        "date": date,
        "title": args.title or "CME progress review — %s" % date,
        "headline": args.headline,
        "report": text,
    }
    commit(work, info, {"ok": True, "doc": "reviews/%s" % date}, st, review=doc)


# ---------------------------------------------------------------- the round's turns (scripts/turn.py)

TURN_LABELS = (
    "answer",
    "notes",
    "reflection",
    "end-round",
    "dispute",
    "set-score",
    "topic-stop",
    "card-request",
)  # a learner's message (ADR 0020)


def cmd_turn(args):
    """One step of a round from the learner's message or the text just sent: the round logic lives
    in turn.py beside this file (ADR 0020), compiled and run here with this engine's namespace, so
    it works as a process and in the tests' process alike, and writes nothing into the skill."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "turn.py")
    module = {"__name__": "cme_turn", "__file__": path, "__builtins__": __builtins__}
    with open(path, "r", encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec", dont_inherit=True), module)
    import types

    return module["run"](types.SimpleNamespace(**globals()), args)


# ---------------------------------------------------------------- main


def round_options(s):
    """The round's one-off options, then --no-prepared, then the flags: `start`'s, and `turn --store`'s."""
    for name, _, kind in PLAN_OPTIONS:
        if kind is not bool:
            s.add_argument("--" + name.replace("_", "-"), **({"type": int} if kind is int else {}))
    s.add_argument("--no-prepared", action="store_true")
    for name, _, kind in PLAN_OPTIONS:
        if kind is bool:
            s.add_argument("--" + name.replace("_", "-"), action="store_true")


def build_parser():
    """The command line: every command with its options (the table of them: COMMANDS)."""
    ap = argparse.ArgumentParser(
        prog="cme.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--today")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name, fn, work=True):
        s = sub.add_parser(name)
        if work:
            s.add_argument("--work", required=True)
        s.set_defaults(fn=fn)
        return s

    s = command("open", cmd_open)
    s.add_argument("--store", required=True)
    s.add_argument("--version")
    s.add_argument("--utc-offset")
    s.add_argument("--prefs")
    s.add_argument("--reread", action="store_true")
    s = command("start", cmd_start)
    s.add_argument("--store")
    s.add_argument("--version")
    s.add_argument("--prefs")
    s.add_argument("--utc-offset")
    round_options(s)
    s = command("answer", cmd_answer)
    s.add_argument("--part", required=True, choices=ANSWER_PARTS)
    s.add_argument("--file")
    s.add_argument("--text")
    s = command("sent", cmd_sent)
    s.add_argument("--part", required=True, choices=SENT_PARTS)
    s = command("present", cmd_present, work=False)
    s.add_argument("files", nargs="*")
    s.add_argument("--work")
    s.add_argument("--block", required=True)
    s = command("draft", cmd_draft)
    s.add_argument("--part", required=True, choices=DRAFT_PARTS)
    s = command("turn", cmd_turn)
    s.add_argument("--label", choices=TURN_LABELS)
    s.add_argument("--sent", action="store_true")
    s.add_argument("--store")
    s.add_argument("--version")
    s.add_argument("--prefs")
    s.add_argument("--utc-offset")
    s.add_argument("--deck")
    s.add_argument("--resume", action="store_true")
    round_options(s)  # `turn --store`: the same one-off options as `start` (#141)
    s = command("request-card", cmd_request_card)
    s = command("save", cmd_save)
    s.add_argument("--deck")
    s = command("close", cmd_close)
    s.add_argument("--reflection")
    s.add_argument("--session")
    s.add_argument("--deck")
    s = command("addendum", cmd_addendum)
    s.add_argument("--md", required=True)
    s.add_argument("--session")
    s = command("override", cmd_override)
    s.add_argument("--scores")
    s.add_argument("--close-gaps")
    s.add_argument("--stops")
    s.add_argument("--session")
    s = command("prepare", cmd_prepare)
    s.add_argument("--if-needed", action="store_true")
    s.add_argument("--allow-unreflected", action="store_true")
    s = command("finish-prepare", cmd_finish_prepare)
    s.add_argument("--revised", action="store_true")
    s.add_argument("--no-evidence", action="store_true")
    s = command("backfill", cmd_backfill)
    s.add_argument("--read", action="store_true")
    s.add_argument("--lint", action="store_true")
    s = command("finish-backfill", cmd_finish_backfill)
    s.add_argument("--revised", action="store_true")
    s.add_argument("--deck")
    s = command("tag-checks", cmd_tag_checks)
    s.add_argument("--list")
    s.add_argument("--results", action="append")
    s.add_argument("--due", choices=("review", "rolling"), default="review")
    s.add_argument("--sweep", type=int)
    s = command("keys", cmd_keys, work=False)
    s.add_argument("paths", nargs="+")
    s.add_argument("--plan")
    s = command("verify", cmd_verify)
    s.add_argument("--store", required=True)
    s = command("publish", cmd_publish)
    s.add_argument("--to")
    s = command("testing-note", cmd_testing_note)
    s.add_argument("--feedback", required=True)
    s.add_argument("--session")
    s = command("stats", cmd_stats)
    s.add_argument("--all", action="store_true")
    s = command("review", cmd_review)
    s.add_argument("--review", required=True)
    s = command("review-doc", cmd_review_doc)
    s.add_argument("--md", required=True)
    s.add_argument("--date")
    s.add_argument("--title")
    s.add_argument("--headline")
    s = command("position", cmd_position)
    s.add_argument("--drop")
    s.add_argument("--reopened")
    s = command("snooze", cmd_snooze)
    s.add_argument("--days", type=int, default=7)
    s = command("settings", cmd_settings)
    s.add_argument("--config")
    s.add_argument("--profile")
    s.add_argument("--blueprint")
    s = command("blueprint-export", cmd_blueprint_export)
    s.add_argument("--out", required=True)
    s = command("theme", cmd_theme)
    s.add_argument("--set")
    s.add_argument("--another", action="store_true")
    s = command("apply-mapping", cmd_apply_mapping)
    s.add_argument("--mapping", required=True)
    s.add_argument("--check", action="store_true")
    s = command("init", cmd_init)
    s.add_argument("--profile", default="{}")
    s.add_argument("--config", default="{}")
    s.add_argument("--blueprint", required=True)
    s.add_argument("--start-over", action="store_true")
    # maintenance tools, outside the protocol: they take their own files and folders
    s = command("validate", cmd_validate, work=False)
    s.add_argument("state", nargs="?")
    s.add_argument("--work")
    for name in (
        "rebuild-page",
        "reindex",
    ):  # reindex: the name it had while the page read an index
        s = command(name, cmd_rebuild_page, work=False)
        s.add_argument("root")
    s = command("import", cmd_import, work=False)
    s.add_argument("export")
    s.add_argument("--out-dir", required=True)

    for p in sub.choices.values():
        p.add_argument("--today", dest="today_sub")
    for name in (
        "start",
        "answer",
        "sent",
        "present",
        "save",
        "close",
        "turn",
    ):  # the round's clock: another time than now
        sub.choices[name].add_argument("--at")
    return ap


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    _RUN.update(argv=argv, cmd=args.cmd)
    if getattr(args, "today_sub", None):
        args.today = args.today_sub
    try:
        return args.fn(args) or 0
    except CmeError as e:
        print(json.dumps({"ok": False, "error": e.msg}, ensure_ascii=False))
        return e.code


if __name__ == "__main__":
    sys.exit(main())
