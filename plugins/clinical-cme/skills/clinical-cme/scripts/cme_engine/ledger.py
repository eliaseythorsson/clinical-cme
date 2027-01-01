# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The ledger: the engine stamp and ledger format (issues #83, #136), its shape and the load step."""

import copy
import json
import re

from .constants import (
    BANK_SHARED,
    CAP_ERRATA,
    CAP_HISTORY,
    CAP_PREVIOUS,
    CAP_RESOLVED,
    CAP_REVIEWS,
    CAP_SESSIONS,
    DEFAULT_CONFIG,
    DEFAULT_PROFILE,
    SCHEMA,
    SKILL_VERSION,
)
from .layout import CARDS_ON_PAGE, LIMITED, PAGE_LINK
from .misconceptions import BLUEPRINT_FILE, PAST_NOTES, cut_resolved
from .scheduling import ensure_topic
from .usage import MIX_KEYS, PRESET_KEYS, empty_agg
from .utilities import die, iso, parse_date

# ---------------------------------------------------------------- engine stamp and ledger format (issues #83, #136)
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
# fails when they change without a bump. A top-level record no older engine has to keep right
# (LEDGER_CARRIED) is outside the snapshot: an older engine carries an unknown top-level key as it
# is (the load step fills, never drops), so it needs no bump.


def note_utc_offset(st, offset):
    """Record a UTC offset the assistant passed when it differs from the profile's: a change
    that cannot alter what a round contains (NEUTRAL: the prepared round stands). True when
    recorded, and the caller writes the ledger. Nothing is recorded in a ledger a newer engine wrote."""
    if offset is None or newer_engine(st) or st["profile"].get("utc_offset") == offset:
        return False
    st["profile"]["utc_offset"] = offset
    return True


def new_state(today):
    """A new learner's ledger: every field of LEDGER_SHAPE at its default, dated `today`."""
    st = {key: fresh(default) for key, _, default in LEDGER_SHAPE}
    st.update(created=iso(today), updated=iso(today))
    st["review"]["period_start"] = iso(today)
    return st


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


# ---------------------------------------------------------------- the ledger's shape and the load step (issue #83)
#
# Every command reads the ledger through one step, make_current (current_ledger and open_work
# for a work folder; the maintenance tools and `validate` too): check it (a ledger from before
# 7.0 is refused, issue #135), run the named upgrade steps (UPGRADES) in order, fill what it
# lacks from the one declaration of the ledger's shape (LEDGER_SHAPE, with DEFAULT_CONFIG and
# DEFAULT_PROFILE), and stamp this engine's version and ledger format.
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
    """The check of the load step: a version-4 ledger with the fields no ledger was ever without,
    written by an engine of 7.0 or later."""
    if not isinstance(st, dict) or st.get("schema") != SCHEMA:
        die("not a version-%d state file (schema=%r)." % (SCHEMA, (st or {}).get("schema")))
    for k in ("profile", "config", "topics", "gaps", "sessions", "blueprint"):
        if k not in st:
            die("state lacks '%s'" % k)
    if too_old(st):
        die(too_old_line(st))


# The oldest release whose ledgers this engine reads (issue #135). The upgrade steps for ledgers
# written before it are gone: such a ledger is refused before anything reads or writes it, and
# the learner is told so in one line. Its era test is the engine stamp (every write since 6.0
# carries it): none, or older than this. A ledger with a ledger format (8.0 on) is never older.
OLDEST_READ = "7.0"


def too_old(st):
    """True for a ledger last written by an engine from before OLDEST_READ."""
    if ledger_format(st) >= 1:
        return False
    stamp = version_key(st.get(STAMP_KEY))
    return not stamp or stamp < version_key(OLDEST_READ)


def too_old_line(st):
    """The one line the learner is told about a ledger from before OLDEST_READ."""
    stamp = st.get(STAMP_KEY)
    return (
        "This record was last saved by %s, from before %s, which this version (%s) no longer "
        "reads: save it once with a release from %s to 8.8 to bring it up to date, then update the "
        "plugin. Nothing was written."
        % (
            "version %s of the skill" % stamp.strip()
            if isinstance(stamp, str) and stamp.strip()
            else "a version of the skill",
            OLDEST_READ,
            SKILL_VERSION,
            OLDEST_READ,
        )
    )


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
# `deck.waits_sent`: a checksum of cards/to_sign.json as last sent (signatures.py, #841).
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
# Optional top-level records that only the release that writes them reads, and that an older
# engine carries through as they are and leaves nothing wrong by not knowing (ADR 0021): their
# type is checked, but they are not in the format snapshot, so adding one needs no format bump.
# Never one an older engine would have to maintain (an index, a count, a link to other records):
# that goes in LEDGER_OPTIONAL, with a bump.
# `fact_gap_pass`: the open fact-only gaps were turned into cards (#205), {date, job, cards, closed:
# the gaps closed, kept, shown: the round whose close listed them}: never again. An older engine
# neither runs the pass nor lists the gaps; the next close of a newer one lists them.
# `claims_secret`: a random secret (64 hex digits) made once, at the first preparation written
# claims first (issue #422): the key of the HMAC/SHA-256 over a round's id that names the round in
# the readings it submits to the claims bank (claims.claims_round), so that nobody can confirm
# whose round it was by guessing store or round ids. Private: never published in the bank, never
# printed, never on the page. An older engine carries it and only a newer one reads it.
# `network`: the network log (#670), {log: rows of the sites a job asked for and how each answered,
# declined, suggested}: only the steps that take it append to it; an older engine carries it.
# `cards_waiting`: the cards held back only for a signature on a claim they rest on (#711,
# cards.py), each {card, claims, round, since, signed, released}: a newer engine's `save` adds
# and releases them; an older engine carries the list and releases none (they keep waiting).
# `cards_unsigned`: the cards released marked UNSIGNED (#756, cards.py), each {fact, claims, all,
# made, round, signed, doubt}: a newer engine takes the mark off once the claims are signed and
# sets the card aside when one is in doubt; an older engine carries the list and does neither, so
# the mark stays on the card.
# `cards_reread`: the cards on a figure that one helper has read in its source (#773,
# card_readings.py), each {card, round, since, tries, form, form_by, read, released}: a newer engine
# hands them to the next round's checker and releases those two agree on; an older one carries the list.
# `figure_forms`: what this learner's rounds read of the figures in bank claims (#840, readings.py),
# {claim id: {form, said, by, date}}: digests only; an older engine carries it.
# `cards_to_sign`: the cards released on claims no physician had signed (cards.py), each {fact, claims,
# round, made, signed, found}: a newer engine tells the page when one is signed; an older one does not.
# `page_link`: the learner's page's own address, for the page file; an older engine carries it.
# `listening`: {cases: the episodes rounds gave, each with the focus it was chosen for, how well
# it fitted and what the learner said of it (#751, listen.py)}: a newer engine's `save` and
# `testing-note` write it and its `listen-match` learns from it; an older engine carries it.
# `past_notes` (ADR 0042, misconceptions.py): what the learner once held wrong and what is right, of
# gaps no longer in `gaps` or `resolved`; an older engine carries it, and drops the origins of the
# gaps it closes or writes again itself: those entries are then not shown.
# `blueprint_file`: the digest of the data/blueprint.json last written; an older engine that changes
# the blueprint leaves it, and the next write of a newer one sees that it no longer fits.
# `cards_on_page` (layout.deck_home): {on, url, signing, sent, page_signing, lost}: since when the cards
# live in the main page, the deck page they were moved from, and what the main page was sent. An older
# engine drops `deck.home` and carries this; reclaim_cards puts right what it sent elsewhere.
# `concepts_gen`: the generation of data/concepts.json last written (#931, concept.py), so that a job that did
# not read that file never writes over it; an older engine never writes it, and carries the number.
# `claims_wanted` (#805, claims_wanted.py): {subjects: {label: {n, last}}, dismissed}: how many rounds
# looked for a subject in the claims bank in vain. An older engine carries it and counts none of its
# own rounds, which leaves a count too low and nothing else.
# `claims_links` (#942, claims_disputes.py): {session: [the links its disputes made]} of the last rounds, so
# that a dispute corrected later takes back what the bank has of them. An older engine carries it.
LEDGER_CARRIED = {
    "claims_links": dict,
    "fact_gap_pass": dict,
    "claims_secret": str,
    "network": dict,
    "websites_told": dict,  # websites.WEBSITES_TOLD
    "cards_waiting": list,
    "cards_unsigned": list,
    "cards_reread": list,
    "figure_forms": dict,
    "listening": dict,
    PAST_NOTES: list,
    BLUEPRINT_FILE: str,
    CARDS_ON_PAGE: dict,
    "cards_to_sign": list,
    PAGE_LINK: str,
    "claims_out": list,  # bank_own.BANK_OUT
    "claims_page": dict,  # bank_place.BANK_PAGE_KEY
    "bank_started": dict,  # bank_start.BANK_STARTED
    "signing": dict,  # claims_signing.SIGNING_KEY
    "claims_wanted": dict,
    "concepts_gen": int,  # concept.CONCEPTS_GEN
}
# The types of the settings and the profile, read off their defaults; a null default declares
# the type the value has once set.
CONFIG_NULLABLE = {
    "claims_bank": str,
    "claims_signing": str,
    "signing_reminder_days": int,
    "round_set_at": str,
    "usage_set_at": str,
    "extras_set_at": str,
    "spacing_preset_set_at": str,
    "websites": dict,
}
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
    "library": str,
    "tools": dict,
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
    "claims_first": False,
    "helpers": False,
    "prepare_ahead": False,
    "prepare_task": False,
    "testing": False,
    "spotify": False,
    "show_coding": False,
    "reminders": False,
    "round_set_at": None,
    "usage_set_at": None,
    "extras_set_at": None,
    "spacing_preset_set_at": None,
}
# Settings whose empty value (0, "", []) means "not set": they read as the default.
CONFIG_EMPTY = (
    "review_interval_days",
    "intervals_days",
    "guideline_region",
    "guideline_sweeps",
    "usage",
    "spacing_preset",
)
PROFILE_EMPTY = ("specialty",)
# A missing, null or empty round length reads as 20 minutes, whatever a new learner's default
# (the default until 5.0, and what the statistics and the case format read for it).
UNSET_SESSION_MINUTES = 20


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
# engine reads since, in place, and is a no-op afterwards. A new step goes at the end. The steps
# for ledgers from before 7.0 are gone with those ledgers (issue #135, OLDEST_READ).
UPGRADES = (
    (
        "set_by_learner",
        upgrade_set_by_learner,
    ),  # what the learner set, before the usage presets (7.1, issue #93)
)


def fill_defaults(st):
    """Fill what the ledger lacks of its declared shape, the settings and the profile included
    (CONFIG_NULL, CONFIG_EMPTY, PROFILE_EMPTY say how a null or empty value reads). Also run
    after a change is merged into the settings or the profile, so that a null given there reads
    the same. Returns `st`."""
    for key, types, default in LEDGER_SHAPE:
        if key not in st or st[key] is None and not isinstance(None, types):
            st[key] = fresh(default)
    if blank(st["config"].get("session_minutes")):  # missing, null or empty
        st["config"]["session_minutes"] = UNSET_SESSION_MINUTES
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
        # the shared bank's inbox (ADR 0032) is gone (#839); one who sent to it is told so at the move
        cfg = st["config"]
        if cfg.pop("claims_inbox", None) and cfg["claims_first"] and not cfg["claims_bank"]:
            st["bank_started"] = dict(st.get("bank_started") or {}, **{BANK_SHARED: True})
        reclaim_cards(st)
        limited_held(st)
        stamp_ledger(st)
    return st


def limited_held(st):
    """A card held back because its round asked for more than its claim supports stays so (`st` in place). An
    engine that does not know LIMITED lets it go as soon as it finds the claim sound, or signed: it is put back
    as it was, until a card written anew ends the entry."""
    entries = st.get("cards_unsigned")
    for e in entries if isinstance(entries, list) else ():
        if isinstance(e, dict) and parse_date(e.get(LIMITED)) and not e.get("doubt"):
            e["doubt"] = e[LIMITED]
            for k in ("signed", "found"):
                e.pop(k, None)


# ---------------------------------------------------------------- cards an older engine sent elsewhere (ADR 0042)
#
# An engine that knows no `deck.home` sends a round's cards to the deck page they were moved from (or
# makes one), notes the round as sent and drops `home`. `cards_on_page` keeps what this engine knows
# of the main page: `sent`, the round files it holds, and `signing`'s counterpart `page_signing`. A
# round file in `deck.sessions` that is not in `sent` never reached the page: it is owed again from its
# session document (the page adds each card once). What no document holds is made again: a rewrite sent
# on its own (`-rw`, an overnight preparation) is asked for again, its card set aside until then
# (`lost`), and the cards from past rounds may be made once more.

BACKFILL_ROUNDS = {"backfill": "card_backfill", "backfill-gaps": "fact_gap_pass"}


def reclaim_cards(st):
    """Owe again the cards an older engine sent to another page than the main one (the comment
    above). Changes `st` in place; nothing on a ledger this engine wrote last."""
    kept, led = st.get(CARDS_ON_PAGE), st.get("deck")
    if not isinstance(kept, dict) or not isinstance(led, dict):
        return
    if led.get("home") == "page" and not led.get("url"):
        return
    led.update(home="page", url=None)
    # the lists went elsewhere as well: owed again; the page's own signing stands
    for k in ("suspended", "signed_sent", "replies_sent", "signing", "signing_was"):
        led.pop(k, None)
    if kept.get("page_signing"):
        led["signing"] = kept["page_signing"]
    if not isinstance(kept.get("sent"), list):
        return
    away = [x for x in led.get("sessions") or [] if isinstance(x, str) and x not in kept["sent"]]
    led["sessions"] = [x for x in led.get("sessions") or [] if x not in away]
    for x in away:
        if re.match(r"S\d+(-rq\d*)?\Z", x):
            if x not in (led.setdefault("owed", []) or []):
                led["owed"].append(x)
        elif x in BACKFILL_ROUNDS:
            _forget_backfill(st, x)
        else:
            kept["lost"] = [y for y in kept.get("lost") or [] if y != x] + [x]
    # one asked for before its rewrite was sent stays asked for, its card aside
    sent = led.get("rewrite_sent") if isinstance(led.get("rewrite_sent"), dict) else {}
    asked = {e.get("fact") for e in led.get("rewrite") or [] if isinstance(e, dict)}
    for fact, rid in sorted(sent.items()):
        if rid in (kept.get("lost") or []):
            if isinstance(led.get("suggest_done"), dict):
                led["suggest_done"].pop(fact, None)
            if fact not in asked:
                led["rewrite"] = list(led.get("rewrite") or []) + [
                    {"fact": fact, "reason": "flagged", "tags": [], "lost": rid}
                ]


def _forget_backfill(st, rid):
    """Cards from past rounds that went to another page: as if they had not been made yet."""
    made = st.pop(BACKFILL_ROUNDS[rid], None)
    facts = st.get("card_facts") if isinstance(st.get("card_facts"), dict) else {}
    for fact in list(facts):
        if rid in facts[fact]:
            facts[fact] = [r for r in facts[fact] if r != rid]
            if not facts[fact]:
                del facts[fact]
    back = {g.get("id"): g for g in (made or {}).get("closed") or [] if isinstance(g, dict)}
    st["resolved"] = [
        r for r in st["resolved"] if not (r.get("closed_by") == "cards" and r.get("id") in back)
    ]
    open_now = {g.get("topic") for g in st["gaps"]}
    st["gaps"] += [
        {k: v for k, v in g.items() if k != "label"}
        for g in back.values()
        if g.get("topic") not in open_now
    ]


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
            # a type of several is one of a nullable field's two (NUMBER, NONE)
            names = [t for n in names for t in (n if isinstance(n, tuple) else (n,))]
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
    for key, types in list(LEDGER_OPTIONAL.items()) + list(LEDGER_CARRIED.items()):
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


def compact(state):
    s = state
    for g in s.get("gaps") or []:  # repair: every open gap belongs to a known topic
        if g.get("topic") and g["topic"] not in s["topics"]:
            ensure_topic(s, g["topic"])
    while len(s["sessions"]) > CAP_SESSIONS:
        s["previous"].append(to_previous(s["sessions"].pop(0)))
    s["previous"] = s["previous"][-CAP_PREVIOUS:]
    cut_resolved(s, CAP_RESOLVED)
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
        # `stem`, `retests`, `basis`, `pair` (and the case's `twist`): what a hidden retest goes by
        for k in ("key", "subtopic", "recorded_under", "stem", "retests", "basis", "pair"):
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
            {k: g.get(k) for k in ("outcome", "fault", "from", "to") if g.get(k) is not None}
            for g in sess.get("grade_changes") or []
        ],
        "reflection": {"skipped": bool((sess.get("reflection") or {}).get("skipped"))},
    }
    if isinstance(sess.get("timing"), dict):
        out["timing"] = sess["timing"]
    if isinstance(sess.get("usage"), dict):  # the round's usage (#669): the trend reads it
        out["usage"] = sess["usage"]
    if sess.get("case"):
        out["case"] = {
            k: sess["case"].get(k)
            for k in ("topic", "subtopic", "presentation", "diagnosis", "twist")
            if sess["case"].get(k)
        }
    if sess.get("key_learning"):  # how many: whether each was re-checked (guideline_recheck)
        out["points"] = len(sess["key_learning"])
    if sess.get("url"):
        out["url"] = sess["url"]
    if sess.get("block"):
        out["block"] = sess["block"]
    if sess.get("learner_closed_gaps"):
        out["learner_closed_gaps"] = sess["learner_closed_gaps"]
    if sess.get("stops"):
        out["stops"] = sess["stops"]
    if sess.get("why"):  # whether the round had new material: the plan after a review reads it
        out["why"] = sess["why"]
    return out
