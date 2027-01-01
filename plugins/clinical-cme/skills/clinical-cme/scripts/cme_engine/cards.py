# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Cards (rule 13; ADR 0017): a round's cards, those the learner asks for, the deck, its
reviews and changed sources."""

import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
from urllib.parse import urlsplit

from .blueprint import bp_live_topics, bp_topics
from .card_readings import (
    CARDS_REREAD_KEY,
    UNLIKE,
    cards_reread,
    hold_unread,
    release_reread,
    signing_frees,
    take_card_readings,
)
from .claims_format import CLAIM_ID_RE, CLAIM_POINT_RE
from .constants import ANKI_HEADER, CLIP_GAP, FIGURE_SIGN_IN
from .guidelines import (
    NOT_READ,
    SWEEP_DIVISORS,
    TAG_NAME_RE,
    blueprint_tags,
    central_guidelines,
    clear_tag_lists,
    current_tag,
    due_tags,
    earlier_change,
    effective_guidelines,
    file_tag_results,
    guideline_records,
    guideline_summary,
    load_guidelines,
    plain_line,
    point_tags,
    read_tag_results_twice,
    sweep_divisor,
    swept_pool,
    tag_not_read,
    write_tag_lists,
)
from .keys import parse_key_headers
from .layout import CARDS_ON_PAGE, DECK_HOMES, LIMITED, deck_home, session_path
from .record import gap_id_for
from .round_text import ANKI_SLOT, figure_line_flaws, key_id, version_tuple
from .rubric import element_marked
from .scheduling import carded_fact_topics, number_gaps
from .signatures import (
    SIGNING_OWN,
    SIGNING_WAITS_FILE,
    SIGNING_WAITS_SENT,
    own_signing,
    signing_blocked,
    signing_figures,
    signing_for_page,
    signing_here,
    signing_keep,
    signing_texts,
    signing_waits_doc,
)
from .spacing import spacing_policy
from .store import NEUTRAL, commit
from .usage import (
    caps_off,
    card_caps,
    card_figure_room,
    cards_per_round,
    flashcards_on,
    helpers_on,
    signed_only,
)
from .utilities import (
    CmeError,
    clip,
    die,
    id_num,
    iso,
    load_json,
    load_json_arg,
    parse_date,
    read_text,
    today_from,
)
from .work import (
    EVIDENCE_FOR,
    KIT_FOR,
    PLAN_FILE,
    RECORD_FILE,
    REQUEST_EVIDENCE,
    REQUEST_FILE,
    ROUND_FILE,
    SEALED_FILES,
    current_ledger,
    in_work,
    job,
    publish_text,
    refuse_newer,
    store_file,
    store_kind,
    work_info,
)

# ---------------------------------------------------------------- cards (rule 13; issue #102, ADR 0017)
#
# The author writes a round's flashcards in the kits, sealed like the key, one block per card,
# under a "## Cards" heading (before "## Listening"), each naming its item:
#
#   <!-- card: Q1 -->
#   fact: levetiracetam/status-epilepticus/dose
#   cloze: After two benzodiazepine doses in status epilepticus, give levetiracetam {{c1::60 mg/kg IV, max 4500 mg}}.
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
#   - ferritin/iron-deficiency/threshold | dropped | contradicted: the guideline says 30 | tried: BSG page (reached)
#
# An author may not write a card's status (a `status` line in a kit is a blocking problem); `save`
# releases only a card verified there, with the checker's source and date, and never a dropped one.
# With claims first the engine writes these lines from the claims check, and a card held back only
# because a claim it rests on is not yet signed (a dose, threshold or figure; ADR 0033) is
# `waiting`, with its source and date and the bank's ids of those claims (#711):
#
#   - levetiracetam/status-epilepticus/dose | waiting | NICE NG217, section 1.4 | 2022 |
#     signature: rnd-0123456789abcdef@NEURO-04b#2 | claims: rnd-0123456789abcdef@NEURO-04b#2
#     (one line in the file)
#
# with ` | unsigned: ok` after it when two readings agree on each of those claims, so that nothing
# but the signature is lacking (#840): `save` then releases it, its source line saying that no
# physician has signed it (with `unsigned_cards`, #756, marked UNSIGNED too), unless the learner
# requires signatures (`signed_only`)
# (each claim as `<id>@<point>`: its sub-topic is the bank file its signature is read from;
# `signature` the claims it waits for, `claims` every claim of the card the bank holds, all of
# which must carry a card when it is released)
# `save` keeps such a card in the ledger (`cards_waiting`) and releases it when they are signed.
# A part goes back to its checker once when more than this share of its claims is not verified.
NOT_VERIFIED_MAX = (1, 3)

CARD_RE = re.compile(
    r"<!--[ \t]*card:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/card[ \t]*-->",
    re.S,
)
CARD_OPEN_RE = re.compile(r"<!--\s*card\b")
CARD_REQUIRED = ("fact", "cloze", "context", "tags", "source", "date")
CARD_OPTIONAL = (
    "guideline",
    "update",  # update: yes, a card that rewrites one the learner has (#105)
    "visual",  # the author's: what an image of the fact must show (#206)
    "figure",  # the checker's: the figure it verified for a visual card, or "none found" (#206)
    "claims",  # claims first (#402): the ids of the claims the card rests on; never released
)
# A card's `context` (#664): one to CONTEXT_SENTENCES_MAX sentences with no blank, on the back
# only: the first says when the fact matters; any after it explain the fact (why, the caveat, the
# neighbouring fact). The checker verifies each sentence after the first against the card's own
# source and deletes one it cannot (evidence_check.md §8); the first always stays.
CONTEXT_SENTENCES_MAX = 3
# A card split from a statement (#664): a rewrite of a statement the plan lists (`cards_rewrite`)
# is written as single cards keyed under it (`<statement>/<what>`); each released one carries
# CARD_REPLACES, the statement's key, and the deck lays the statement's blanks to rest.
CARD_REPLACES = "replaces"
# A requested card on a fact whose card the learner deleted (#758) goes out as an update, so that it
# takes the deleted card's place. The ledger's word on the deletion may be a round old: the card
# carries CARD_AGAIN, and the deck then leaves a card brought back since as it is.
CARD_AGAIN = "again"
# A visual card (#206; rule 13, evidence_figures.md): the author marks a card whose fact is seen
# (an imaging sign, an ECG pattern, a rash) with `visual: <what the image must show>`; the
# checker, which searches, adds `figure: <link> | <source>[ (sign-in)] | look: <what to look at>`
# by the rule for feedback figures, or `figure: none found`. A released card carries the figure
# as CARD_FIGURE, {"link", "source", "look"} (and `sign_in`), outside CARD_SHAPE like `backfill`;
# the deck shows it on the card's back only. A figure line out of form is a warning, never a block.
CARD_FIGURE = "figure"
FIGURE_NONE = "none found"
# the source check's verdict on a card, written by the checker in its evidence file (never in the
# kit): `save` releases a card only when it is `verified` there, and never a `dropped` one; a
# `waiting` one (the engine's, #711) waits in the ledger for its claims' signature
CARD_VERDICTS = ("verified", "dropped", "waiting")
# The claims a card rests on, for the owner's own deck (#757): he signs, edits or rejects each on
# the card's back. `finish-prepare` writes them in the evidence file, only for a learner with a
# signing page (claims_checks.card_claim_lines), one JSON line a card under CARD_CLAIMS_HEAD:
#
#   {"card_claims": "<fact key>", "claims": [{<CARD_CLAIM_FIELDS>}, ...], "read": <time or null>,
#    "bank": <time or null>}
#
# and a released card carries them as CARD_CLAIMS, outside CARD_SHAPE like CARD_FIGURE, with `read`
# (CARD_CLAIMS_READ): when the signatures of his deck were last read for the preparation that wrote
# the card, so that an entry he made after it is known not to be in the card (claims_moved). A
# checker and the examiner write in that file too, so a line counts only when the plan holds its
# digest under the card's (CARDS_CLAIMS_KEY, as CARDS_GATED_KEY). A card
# without them (older, or another learner's) has no signing controls in the deck: none is matched to
# a claim by its text. `id` is null for a claim the bank does not hold (a library's): shown, not
# signed.
CARD_CLAIMS = "rests_on"
CARD_CLAIMS_READ = "claims_read"
CARD_CLAIMS_BANK = (
    "claims_bank"  # when the bank's claims were read for it: what the merge had put there
)
CLAIMS_MERGE_HOURS = (
    3  # from the time a merge is named by until its claims are in the bank, at most
)
CARDS_CLAIMS_KEY = "cards_claims"  # the plan's {card_digest: line_digest of its claims line}
# Whether a physician has signed the fact on a card (ADR 0042), for every learner whose round knows
# the claims it rests on: the claims check notes it in the plan by the card's digest, {"on": the day
# or null, "claims": [`<id>@<point>`]}, and a released card carries `signed`, {"on": day} or false,
# outside CARD_SHAPE; a card whose claims are not known carries nothing. One released `false` is
# kept in the ledger's CARDS_TO_SIGN_KEY, and when a later preparation reads its claims signed the day
# goes to the page in DECK_SIGNED_FILE, for SIGNED_SENT_DAYS. It adds to the UNSIGNED mark (#756) and
# never replaces it.
CARD_SIGNED = "signed"
CARDS_SIGNATURES_KEY = "cards_signatures"
CARDS_TWICE_KEY = (
    "figures_read_twice"  # the plan's: its claims check compared second readings (#840)
)
CARDS_TO_SIGN_KEY = "cards_to_sign"
CARDS_TO_SIGN_MAX = 300  # beyond it the oldest go: their cards go on saying that nobody signed
SIGNED_SENT_DAYS = 90
TO_SIGN_READ = 4  # sub-topics whose bank files one preparation reads for them
CARD_CLAIMS_HEAD = "## Card claims"
CARD_CLAIM_FIELDS = (
    "id",
    "point",
    "kind",
    "type",  # the kind of document it comes from (#800), for the Signing view
    "tier",
    "standing",
    "statement",
    "source",
    "locator",
    "url",
    "fulltext_url",
    "anchor",
)
# the plan's record of the round's cards that passed the claims gate on signed figures (or on none),
# {card_digest: the ids of the claims it rests on}: `finish-prepare` writes it from the claims check
# into the plan it stashes (claims_checks.py), and only such a card may take the place of one marked
# UNSIGNED (keeps_mark, #756). Never read from an evidence file: a checker or the examiner writes there
CARDS_GATED_KEY = "cards_gated"
UNSIGNED_OK = "unsigned: ok"  # a waiting line's last part (#756)
SIGNATURE_RE = re.compile(r"^signature[ \t]*:[ \t]*(\S.*)$", re.I)
HELD_RE = re.compile(r"^claims[ \t]*:[ \t]*(\S.*)$", re.I)
FACT_KEY_RE = re.compile(r"^[a-z0-9]+(?:[-_.+][a-z0-9]+)*(?:/[a-z0-9]+(?:[-_.+][a-z0-9]+)*){2}$")
# One fact, one blank (#664, ADR 0039): every card written now is one self-contained fact, keyed
# `<subject>/<context>/<what>`, with exactly one blank and at most CARD_SENTENCES_MAX sentences.
# Its group, `<subject>/<context>` (card_group), is what the deck buries by: one card of a group a
# day. A statement card (#201: one key `<subject>/<setting>` for up to six blanks, each its own
# review) is an older card's form only: the learner's statements stay in the deck as they are and
# their keys in `card_facts`, but no card is written in it any more (card_flaws).
STATEMENT_KEY_RE = re.compile(r"^[a-z0-9]+(?:[-_.+][a-z0-9]+)*/[a-z0-9]+(?:[-_.+][a-z0-9]+)*$")
CARD_KEY_RE = re.compile(r"^[a-z0-9]+(?:[-_.+][a-z0-9]+)*(?:/[a-z0-9]+(?:[-_.+][a-z0-9]+)*){1,2}$")
CARD_BLANKS_MAX = 1
CARD_SENTENCES_MAX = 2
# A round prepared before one fact, one blank (ADR 0039) and played after it: its kits passed the
# lint of the engine that prepared them, in #201's statement form (a statement key, up to
# STATEMENT_BLANKS_MAX blanks c1..cN, up to STATEMENT_SENTENCES_MAX sentences). `save` releases
# them in that form, as statements, rather than leave them out as malformed: older statements are
# still cards of the deck (ADR 0039), and the checker verified these. A kit prepared from
# ONE_BLANK_SINCE on carries the engine's version (`finish-prepare`: the plan's
# `prepared.engine`) and is held to the new form; a prepared round without one was linted before
# this was recorded (kits_in_statement_form).
ONE_BLANK_SINCE = "8.16.0"
STATEMENT_BLANKS_MAX = 6
STATEMENT_SENTENCES_MAX = 3
CLOZE_RE = re.compile(r"\{\{c(\d+)::(.*?)\}\}", re.S)
# the end of a sentence: . ! or ? (a closing quote or bracket after it) before a space and a
# capital or an opening bracket, or at the end; a decimal point (7.5 mg) or "e.g. a" is not one
SENTENCE_END_RE = re.compile(r"[.!?][\"')\]]*(?=\s+[A-Z(\[]|\s*$)")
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


def card_flaws(card, statements=False):
    """What is wrong with one parsed card, in words that name no content. With `statements` (a kit
    prepared before ONE_BLANK_SINCE, kits_in_statement_form) a card may also be in #201's
    statement form (statement_flaws)."""
    flaws = list(card.get("_bad") or [])
    missing = [f for f in CARD_REQUIRED if not card.get(f)]
    if missing:
        flaws.append("%s missing" % ", ".join("'%s'" % f for f in missing))
    if statements:
        flaws.extend(statement_flaws(card))
    elif card.get("fact") and not FACT_KEY_RE.match(card["fact"]):
        flaws.append(
            "'fact' is not a fact key '<subject>/<context>/<what>' "
            "(levetiracetam/status-epilepticus/dose), in lower case: one fact, one card (a "
            "statement key '<subject>/<setting>' is an older card's)"
        )
    if card.get("cloze") and not statements:
        flaws.extend(cloze_flaws(card["cloze"]))
    if card.get("context") and not statements:
        flaws.extend(context_flaws(card["context"]))
    if card.get("date") and not CARD_DATE_RE.match(card["date"]):
        flaws.append("'date' (the source's date) is not YYYY, YYYY-MM or YYYY-MM-DD")
    if card.get("update") is not None and card["update"].lower() != "yes":
        flaws.append("'update' is 'yes' or left out")
    if card.get("visual") is not None and not card["visual"]:
        flaws.append("'visual' says what an image of the fact must show, or is left out")
    flaw = not_in_flaw(card.get("source"), card_guideline(card))
    if flaw:
        flaws.append(flaw)
    return flaws


# A card's source (rule 13, issue #132): its tagged guideline (`guideline:`) where that guideline
# states the fact; when it does not, another reputable source, and the card says so openly, with
# the mark `(not in <tag>)` in its source (`source: ESH 2023, pregnancy section (not in ESC hypertension
# 2024)`). The mark names the card's own tag; a card that rests on no guideline (`guideline: none`)
# carries none. It holds for the author's `source` (card_flaws: blocking) and for the source the
# checker verified the fact against (card_verdict: out of form, the checker goes back once), which
# is the one the deck's back shows, mark included. Whether the tagged guideline states the fact is
# the checker's to find (evidence_check.md §8); the engine checks the mark's form only.
NOT_IN_RE = re.compile(r"\(\s*not\s+in\s+([^()]*?)\s*\)", re.I)


def same_tag(a, b):
    """Two spellings of one guideline tag (`ESC ACS 2023`, `ESC-ACS-2023`)."""

    def flat(t):
        return " ".join(re.findall(r"[a-z0-9]+", str(t or "").lower()))

    return bool(flat(a)) and flat(a) == flat(b)


def not_in_flaw(source, guideline, field="'source'"):
    """What is wrong with the `(not in <tag>)` mark of a source, against the card's guideline tag
    (`guideline`, card_guideline: None for none): None when the source has no mark or its mark
    names that tag. Names no tag: the problems reach the conversation."""
    marks = NOT_IN_RE.findall(source or "")
    if not marks:
        return None
    if len(marks) > 1:
        return (
            "%s has more than one '(not in …)' mark: one, naming the card's guideline tag" % field
        )
    if guideline is None:
        return (
            "%s says '(not in …)', but the card names no guideline tag: the mark is only for a card "
            "whose tagged guideline does not state the fact" % field
        )
    if not same_tag(marks[0], guideline):
        return "the '(not in …)' mark in %s does not name the card's 'guideline' tag" % field
    return None


def card_figure_fields(card):
    """The fields of a card's `figure:` line, split at '|'; None without one, [] for 'none found'."""
    raw = card.get("figure") if isinstance(card, dict) else None
    if raw is None:
        return None
    if raw.strip("*_` .").lower() == FIGURE_NONE:
        return []
    return [f.strip() for f in raw.split("|")]


def card_figure_flaws(card):
    """What is wrong with a card's figure (#206), as words that name no content, each with who
    mends it: [(by, detail)], `by` "author" or "checker". A figure on a card with no `visual`
    line; and, once the checker has run, a visual card without a figure line or 'none found',
    or with a line out of form (figure_line_flaws). Warnings only: a figure never stops a card."""
    fields = card_figure_fields(card)
    if not card.get("visual"):
        return [("author", "a figure line on a card with no 'visual' line")] if fields else []
    if fields is None:
        return [("checker", "no figure line and no 'figure: none found'")]
    bad = figure_line_flaws(fields) if fields else []
    return [("checker", "figure line malformed (%s)" % ", ".join(bad))] if bad else []


def card_figure(card):
    """The figure a released card carries (CARD_FIGURE): {"link", "source", "look"}, with
    `sign_in` true for a source marked "(sign-in)"; None for a card that is not visual, has no
    figure, 'none found', or a figure line out of form."""
    fields = card_figure_fields(card)
    if not card.get("visual") or not fields or figure_line_flaws(fields):
        return None
    out = {"link": fields[0].strip("<>"), "source": fields[1], "look": fields[2][5:].strip()}
    if out["source"].lower().endswith(FIGURE_SIGN_IN):
        out["sign_in"] = True
    return out


def with_figure(out, c):
    """A released card `out` (CARD_SHAPE) with the figure of its kit card `c`, when it has one."""
    fig = card_figure(c)
    if fig:
        out[CARD_FIGURE] = fig
    return out


def cloze_blanks(text):
    """The blanks of a cloze, in order: [(number, answer)]."""
    return [(int(n), body.split("::")[0]) for n, body in CLOZE_RE.findall(text or "")]


def cloze_sentences(text):
    """How many sentences a cloze has, read with its blanks filled in."""
    plain = CLOZE_RE.sub(lambda m: m.group(2).split("::")[0], text or "").strip()
    return len(SENTENCE_END_RE.findall(plain)) or (1 if plain else 0)


def cloze_flaws(text):
    """What is wrong with a card's cloze (rule 13, #664), in words that name no content: exactly
    one blank, {{c1::…}}, not empty and closed, in at most CARD_SENTENCES_MAX sentences."""
    blanks = cloze_blanks(text)
    rest = CLOZE_RE.sub("", text)
    flaws = []
    if not blanks or blanks[0][0] != 1 or any(not a.strip() for _, a in blanks):
        flaws.append("'cloze' needs one blank, {{c1::…}}, not empty")
    elif len(blanks) > CARD_BLANKS_MAX:
        flaws.append(
            "'cloze' has %d blanks: one fact, one blank; write each other fact as its own card"
            % len(blanks)
        )
    elif "{{" in rest or "}}" in rest:
        flaws.append("'cloze' has a blank that is not closed")
    if cloze_sentences(text) > CARD_SENTENCES_MAX:
        flaws.append(
            "'cloze' has more than %d sentences: the explanation goes in 'context'"
            % CARD_SENTENCES_MAX
        )
    return flaws


def statement_flaws(card):
    """What is wrong with the key and cloze of a card by #201's rules, the form a kit prepared
    before ONE_BLANK_SINCE was linted in: a fact key or a statement key; one to
    STATEMENT_BLANKS_MAX blanks numbered c1..cN, each once and not empty, every blank closed, at
    most STATEMENT_SENTENCES_MAX sentences; more than one blank only under a statement key. In
    words that name no content."""
    key, text, flaws = card.get("fact"), card.get("cloze"), []
    if key and not CARD_KEY_RE.match(key):
        flaws.append(
            "'fact' is not a fact key '<subject>/<context>/<what>' or a statement key "
            "'<subject>/<setting>', in lower case"
        )
    if not text:
        return flaws
    blanks = cloze_blanks(text)
    nums = [n for n, _ in blanks]
    if (
        not blanks
        or sorted(nums) != list(range(1, len(nums) + 1))
        or any(not a.strip() for _, a in blanks)
    ):
        flaws.append("'cloze' needs its blanks numbered from 1, each number once and none empty")
    elif len(blanks) > STATEMENT_BLANKS_MAX:
        flaws.append(
            "'cloze' has %d blanks: a statement has at most %d"
            % (len(blanks), STATEMENT_BLANKS_MAX)
        )
    elif "{{" in CLOZE_RE.sub("", text) or "}}" in CLOZE_RE.sub("", text):
        flaws.append("'cloze' has a blank that is not closed")
    elif len(blanks) > 1 and not STATEMENT_KEY_RE.match(key or ""):
        flaws.append("'cloze' has %d blanks under a key that is not a statement's" % len(blanks))
    if cloze_sentences(text) > STATEMENT_SENTENCES_MAX:
        flaws.append("'cloze' has more than %d sentences" % STATEMENT_SENTENCES_MAX)
    return flaws


def kits_in_statement_form(plan):
    """Whether the round's kits may hold #201's statements: a round prepared ahead (the plan's
    `prepared`, taken at `start`) whose kits were linted by an engine before ONE_BLANK_SINCE, or by
    one that did not record its version (`prepared.engine`, recorded since)."""
    meta = (plan or {}).get("prepared") if isinstance(plan, dict) else None
    if not isinstance(meta, dict) or not meta.get("used"):
        return False
    engine = meta.get("engine")
    return not isinstance(engine, str) or version_tuple(engine) < version_tuple(ONE_BLANK_SINCE)


def in_statement_form(c):
    """A released or kit card in #201's statement form: a statement key, or more than one blank."""
    return (
        bool(STATEMENT_KEY_RE.match(c.get("fact") or ""))
        or len(cloze_blanks(c.get("cloze") or "")) > 1
    )


def context_flaws(text):
    """What is wrong with a card's `context` (#664), in words that name no content: one to
    CONTEXT_SENTENCES_MAX sentences, with no blank."""
    flaws = []
    if "{{" in text or "}}" in text:
        flaws.append("'context' holds a blank: only 'cloze' has one")
    if cloze_sentences(text) > CONTEXT_SENTENCES_MAX:
        flaws.append("'context' has more than %d sentences" % CONTEXT_SENTENCES_MAX)
    return flaws


def card_group(key):
    """A card's group (#664): `<subject>/<context>` of a fact key, or the statement key itself.
    The deck shows one card of a group a day. None for a key in neither form."""
    key = str(key or "")
    if FACT_KEY_RE.match(key):
        return key.rsplit("/", 1)[0]
    return key if STATEMENT_KEY_RE.match(key) else None


def with_replaces(out, c):
    """A released card `out` with, for a card split from a statement (`_replaces`), the
    statement's key (CARD_REPLACES), and for one asked for in place of a deleted card, CARD_AGAIN."""
    if c.get("_replaces"):
        out[CARD_REPLACES] = c["_replaces"]
    if c.get("_again"):
        out[CARD_AGAIN] = True
    return out


def round_cards(
    files,
    headers=None,
    caps=None,
    known=None,
    rewrite=None,
    graded=None,
    plan=None,
    statements=False,
):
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
    items `graded` (None: every item) and, with `known`, by the same `card_repeat`. With
    `statements` (`save`, a kit prepared before ONE_BLANK_SINCE: kits_in_statement_form) the kits'
    cards may be in #201's statement form; the learner's requests, written at the session, never."""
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
            flaws = card_flaws(c, statements)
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
    budget, mine = (plan or {}).get("cards_per_round"), item_cards(cards)
    if isinstance(budget, int) and budget and len(mine) > budget:  # issue #203: the round's budget
        problems.append(
            "the kits hold %d cards for the round's items, at most %d (the plan's cards_per_round; "
            "one fact, one card): "
            "keep the gap items' cards first, then those a wrong answer would hurt most (rule 13)"
            % (len(mine), budget)
        )
    if files.get(
        REQUEST_FILE
    ):  # the learner's own requests (#109): checked here, so every rule on cards holds
        more, bad = requested_cards(files, headers, graded, known)
        cards.extend(more)
        problems.extend(bad)
    return cards, problems


def item_cards(cards):
    """The cards written for the round's items: not a rewrite (no item) nor the learner's request,
    which the budget (`cards_per_round`, issue #203) does not count."""
    return [c for c in cards if c["item"] != REWRITE_ITEM and not c.get("requested")]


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


def card_facts_for_author(st, past=False):
    """The plan's `card_facts`: the known fact keys, compact, grouped by their subject (the part
    before the first '/'): {"levetiracetam": ["status-epilepticus/dose", …], …}, sorted. A card
    the learner deleted (#758) stays on it, so that its fact is not written again; an old
    statement deleted does not, so that a later round may card its facts one by one, except for the
    jobs that card past rounds (`past`: their facts are not made again)."""
    out = {}
    keys = card_fact_keys(st)
    if not past:
        keys -= {k for k in deck_deleted(st) if STATEMENT_KEY_RE.match(k)}
    for key in sorted(keys):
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
    forget_unsigned_cards(st, released)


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
        if any(not element_marked(e) for e in it.get("rubric") or []):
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
    known = known_fact_keys(work, st, info.get("session_id"))
    cards, problems = requested_cards(
        files,
        headers,
        marked_items(work),
        # a card the learner deleted may be asked for again as a new one (#758)
        known if known is None else known - deck_deleted(st),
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


def card_verdict(text, fact, card=None):
    """The checker's verdict on the card with fact key `fact`, from its evidence file `text`
    (evidence_check.md §8; the last line for that key, if the file was written twice):
    {"verdict": "verified", "source", "date"}, {"verdict": "dropped", "reason", "contradicted"},
    {"verdict": "waiting", "source", "date", "claims": [the claims to be signed, `<id>@<point>`],
    "all": [every claim of the card the bank holds]} (#711), with "unsigned": True when the line
    says that the card may go into the owner's own deck marked UNSIGNED (#756),
    or {"verdict": None, "problem": "missing" | "out of form" | "untried"} (a drop without its
    `tried:` part: no other route was attempted). With the `card`, a verified source whose
    `(not in <tag>)` mark does not name the card's guideline tag is out of form (#132)."""
    found = re.findall(
        r"^[ \t]*[-*][ \t]*`?%s`?[ \t]*\|(.*)$" % re.escape(fact or ""), text or "", re.M
    )
    if not fact or not found:
        return {"verdict": None, "problem": "missing"}
    parts = [p.strip(" \t*_`") for p in found[-1].split("|")]
    verdict = parts[0].lower()
    if verdict not in CARD_VERDICTS:
        return {"verdict": None, "problem": "out of form"}
    if verdict == "verified" and len(parts) >= 3 and parts[1] and CARD_DATE_RE.match(parts[2]):
        if card is not None and not_in_flaw(parts[1], card_guideline(card)):
            return {"verdict": None, "problem": "out of form"}
        return {"verdict": "verified", "source": parts[1], "date": parts[2]}
    unsigned = verdict == "waiting" and parts[-1] == UNSIGNED_OK
    if unsigned:
        parts = parts[:-1]
    if verdict == "waiting" and len(parts) in (4, 5) and parts[1] and CARD_DATE_RE.match(parts[2]):
        sig = SIGNATURE_RE.match(parts[3])
        ids = [x.strip() for x in sig.group(1).split(",")] if sig else []
        held = HELD_RE.match(parts[4]) if len(parts) == 5 else None
        every = [x.strip() for x in held.group(1).split(",")] if held else list(ids)
        if (
            ids
            and len(parts) == 4 + bool(held)
            and all(signature_claim(x) for x in ids + every)
            and (card is None or not not_in_flaw(parts[1], card_guideline(card)))
        ):
            out = {
                "verdict": "waiting",
                "source": parts[1],
                "date": parts[2],
                "claims": list(dict.fromkeys(ids)),
                "all": list(dict.fromkeys(every + ids)),
            }
            return dict(out, unsigned=True) if unsigned else out
        return {"verdict": None, "problem": "out of form"}
    if verdict == "dropped" and len(parts) >= 2 and parts[1]:
        tried = [p for p in parts[2:] if re.match(r"tried[ \t]*:[ \t]*\S", p, re.I)]
        contradicted = bool(re.match(r"contradicted\b", parts[1], re.I))
        if not tried:
            return {"verdict": None, "problem": "untried"}
        return {"verdict": "dropped", "reason": parts[1], "contradicted": contradicted}
    return {"verdict": None, "problem": "out of form"}


def unsigned_plain(st, plan, today):
    """Whether `save` releases a card of the round of `plan` on a dose, threshold or figure that two
    readings agree on and nobody has signed, as any card, its source line saying so (#840): not for a
    learner who requires signatures, nor where such a card is marked UNSIGNED (`unsigned_cards`, #756:
    waiting_at_save releases it), nor once what the round's check found is older than
    UNSIGNED_OK_DAYS: it then waits for the next preparation to judge it again."""
    config = (st or {}).get("config") or {}
    if signed_only(st) or (config.get("unsigned_cards") is True and deck_signing(st)):
        return False
    made = plan.get("prepared") if isinstance(plan, dict) else None
    made = parse_date((made or {}).get("made")) if isinstance(made, dict) else None
    return unsigned_ok_stands({"unsigned_ok": iso(made or today)}, today)


def card_released_as(v, plain, card, plan):
    """The verdict `v` (card_verdict) of a card `save` may release: a verified one, or, with `plain`
    (unsigned_plain), one that lacks only the signature, by the claims check of this very round
    (read_twice); None for any other."""
    if v["verdict"] == "verified":
        # the claims check itself had it wait: the line was changed since
        return None if (card_signature(card, plan) or {}).get("waits") else v
    lacks = v["verdict"] == "waiting" and v.get("unsigned") and read_twice(card, plan)
    return v if plain and lacks else None


def read_twice(card, plan):
    """Whether the claims check of a round prepared claims first judged `card` as it stands and compared
    its figures' second readings (#840). An evidence file says it too, but a checker and the examiner
    write there, and an older engine compared nothing."""
    return card_vouched(card, plan) and plan.get(CARDS_TWICE_KEY) is True


def line_digest(line):
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:16]


def card_claims(text, card, plan):
    """(claims, {CARD_CLAIMS_READ, CARD_CLAIMS_BANK}) of the kit card `card` as the evidence file
    `text` gives them (CARD_CLAIMS), from the line whose digest the plan holds for the card as it is
    written; ([], {}) when it does not. Only the fields of CARD_CLAIM_FIELDS, of a claim with a
    statement and, when it names one, an id and a point in form."""
    known = plan.get(CARDS_CLAIMS_KEY) if isinstance(plan, dict) else None
    known = known.get(card_digest(card)) if isinstance(known, dict) else None
    at = (text or "").find("\n%s\n" % CARD_CLAIMS_HEAD)
    if at < 0 or not known:
        return [], {}
    for line in text[at:].splitlines():
        if not line.startswith('{"card_claims"') or line_digest(line) != known:
            continue
        doc = json.loads(line)
        found = [
            {k: c[k] for k in CARD_CLAIM_FIELDS if k in c}
            for c in doc["claims"]
            if isinstance(c, dict)
            and isinstance(c.get("statement"), str)
            and (c.get("id") is None or signature_claim("%s@%s" % (c["id"], c.get("point"))))
        ]
        return found, {CARD_CLAIMS_READ: doc.get("read"), CARD_CLAIMS_BANK: doc.get("bank")}
    return [], {}


def with_claims(out, text, st, card, plan):
    """A released card `out` with the claims it rests on, for a learner with a signing page (#757)."""
    found, when = card_claims(text, card, plan) if deck_signing(st) else ([], {})
    if found:
        out.update({CARD_CLAIMS: found}, **when)
    known = card_signature(card, plan)
    if known:
        out[CARD_SIGNED] = {"on": known["on"]} if known.get("on") else False
    return out


def card_signature(card, plan):
    """What the claims check noted of the signature of `card` as it is written, or None."""
    known = plan.get(CARDS_SIGNATURES_KEY) if isinstance(plan, dict) else None
    known = known.get(card_digest(card)) if isinstance(known, dict) else None
    return known if isinstance(known, dict) and plan.get("prepared") else None


def cards_to_sign(st):
    got = st.get(CARDS_TO_SIGN_KEY) if isinstance(st, dict) else None
    return [
        e
        for e in (got if isinstance(got, list) else [])
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and isinstance(e.get("round"), str)
        and isinstance(e.get("claims"), list)
        and e["claims"]
        and all(signature_claim(x) for x in e["claims"])
    ]


def note_cards_to_sign(st, sid, released, plan, today):
    """`save`: the cards round `sid` released on claims nobody has signed yet; one released again
    takes the place of the one before. A card released unsigned on a dose, threshold or figure has
    its own list (cards_unsigned)."""
    new = []
    listed = {e["fact"] for e in cards_unsigned(st) if e["round"] == sid}
    for c in released or []:
        known = card_signature(c, plan) if c.get(CARD_SIGNED) is False else None
        if known and known.get("claims") and not c.get(CARD_UNSIGNED) and c["fact"] not in listed:
            new.append(
                {"fact": c["fact"], "claims": known["claims"], "round": sid, "made": iso(today)}
            )
    gone = {f for c in released or [] for f in (c.get("fact"), c.get(CARD_REPLACES))}
    keep = [e for e in cards_to_sign(st) if e["round"] != sid and e["fact"] not in gone]
    if keep or new or CARDS_TO_SIGN_KEY in st:
        st[CARDS_TO_SIGN_KEY] = (keep + new)[-CARDS_TO_SIGN_MAX:]


def seed_cards_to_sign(st, docs, today):
    """`settings --deck-home page`: the cards of earlier rounds that name the claims they rest on
    (`rests_on`, #757), from the session documents `docs`, so that
    their signatures, those made on the old deck's cards too, reach the page once the bank has them.
    Returns how many were added."""
    held = {e["fact"] for e in cards_to_sign(st) + cards_unsigned(st)}
    new = {}
    for doc in sorted(docs, key=lambda d: id_num(d.get("id"))):
        for c in doc.get("cards") or []:
            if not isinstance(c, dict) or c.get("fact") in held:
                continue
            new.pop(c.get("fact"), None)  # a later card on the fact takes its place
            on = c.get(CARD_CLAIMS) if isinstance(c.get(CARD_CLAIMS), list) else []
            refs = ["%s@%s" % (x.get("id"), x.get("point")) for x in on if isinstance(x, dict)]
            if refs and all(signature_claim(x) for x in refs):
                new[c["fact"]] = {
                    "fact": c["fact"],
                    "claims": refs,
                    "round": c.get("session") or doc.get("id"),
                    "made": c.get("released") or doc.get("date") or "",
                }
                said = c.get(CARD_SIGNED)  # a deck page of its own did not keep this field
                if isinstance(said, dict) and parse_date(said.get("on")):
                    new[c["fact"]].update(signed=said["on"], found=iso(today))
    if new:
        st[CARDS_TO_SIGN_KEY] = (list(new.values()) + cards_to_sign(st))[-CARDS_TO_SIGN_MAX:]
    return len(new)


def settle_signed_later(st, doc, today):
    """`finish-prepare`: the days on which the claims of cards already released were signed, as
    `claims --fetched` found them (`later`). Returns how many cards were found signed now."""
    later = doc.get("later") if isinstance(doc.get("later"), dict) else {}
    entries, n = [], 0
    for e in cards_to_sign(st):
        said = parse_date(e.get("found"))
        if said and (today - said).days > SIGNED_SENT_DAYS:
            continue
        day = later.get(e["fact"])
        if not e.get("signed") and parse_date(day):
            e, n = dict(e, signed=day, found=iso(today)), n + 1
        entries.append(e)
    if CARDS_TO_SIGN_KEY in st:
        st[CARDS_TO_SIGN_KEY] = entries
    return n


def claims_moved(st, card):
    """Whether the owner has disputed or edited, on another card, a claim that `card` rests on since
    the preparation that wrote it read his deck (#757): it says what he rejected or corrected, so it is
    not released. His deck names those claims in its summary (note_deck_claims)."""
    led = st.get("deck") if isinstance(st, dict) and isinstance(st.get("deck"), dict) else {}
    moved = led.get("claims_moved") if isinstance(led.get("claims_moved"), dict) else {}
    return deck_signing(st) and any(
        c.get("id") in moved and not knew_entry(card, *moved[c["id"]])
        for c in card.get(CARD_CLAIMS) or []
    )


def knew_entry(card, at, merged=None):
    """Whether the preparation that wrote `card` knew the owner's entry made at `at` (#757): it had
    read his deck since, or the bank after the merge (`merged`) that carried the entry there. The deck
    page judges a card in the same way (DeckSigning.knew)."""
    if str(card.get(CARD_CLAIMS_READ) or "")[:19] >= at[:19]:
        return True
    if not merged or at[:19] > merged[:19]:
        return False
    there = dt.datetime.fromisoformat(merged[:19]) + dt.timedelta(hours=CLAIMS_MERGE_HOURS)
    return str(card.get(CARD_CLAIMS_BANK) or "")[:19] >= there.isoformat()


def note_deck_claims(st, summary):
    """`--deck`: the claims the owner disputed or edited on his cards (the summary's `claims_moved`:
    [{id, at, merged}]) into the ledger's `deck.claims_moved`, before a card is released. They only ever hold a
    card back; nothing here signs one. No list (another learner's deck, or an older one): unchanged."""
    raw = summary.get("claims_moved") if isinstance(summary, dict) else None
    if not isinstance(raw, list) or not isinstance(st.get("deck"), dict) or not deck_signing(st):
        return
    st["deck"]["claims_moved"] = {
        e["id"]: [e["at"]] + ([e["merged"]] if _deck_time(e.get("merged")) else [])
        for e in raw[:DECK_LIST_MAX]
        if isinstance(e, dict)
        and isinstance(e.get("id"), str)
        and CLAIM_ID_RE.match(e["id"])
        and _deck_time(e.get("at"))
    }


def _deck_time(x):
    return isinstance(x, str) and bool(DECK_AT_RE.match(x))


def deck_signing(st):
    """Whether the learner's deck may sign claims (#757): a signing page is set (`claims_signing`,
    a slug by settings.py's check), so he is the owner whose signatures count, or the learner's own
    page for a bank of their own (#841)."""
    set_to = ((st or {}).get("config") or {}).get("claims_signing")
    return own_signing(st) if set_to == SIGNING_OWN else bool(set_to)


def signature_claim(text):
    """(id, point) of a waiting card's claim written `<id>@<point>` (#711), or None."""
    cid, _, point = str(text).partition("@")
    if CLAIM_ID_RE.match(cid) and CLAIM_POINT_RE.match(point):
        return cid, point
    return None


def card_checks(cards, text, signed_only=False):
    """How the checker's evidence file `text` settled the cards `cards` (one part's): counts only,
    {"cards", "verified", "dropped", "waiting", "missing", "out_of_form", "untried", "unreached"},
    where `unreached` counts the drops for any reason but a contradiction (their source not
    reached) and `waiting` the cards that wait for a signature (#711), or for a second reading; one
    that two readings agree on counts as verified unless the learner requires signatures (#840)."""
    out = dict.fromkeys(
        ("verified", "dropped", "waiting", "missing", "out_of_form", "untried", "unreached"), 0
    )
    out["cards"] = len(cards)
    for c in cards:
        v = card_verdict(text, c.get("fact"), c)
        if v["verdict"] == "waiting" and v.get("unsigned") and not signed_only:
            out["verified"] += 1
        elif v["verdict"]:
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
    return bool(cards_to_recheck(counts))


def cards_to_recheck(counts):
    """How many of a part's cards send it back to its checker (cards_need_recheck)."""
    num, den = NOT_VERIFIED_MAX
    many = counts["unreached"] * den > counts["cards"] * num
    return (
        counts["missing"]
        + counts["out_of_form"]
        + counts["untried"]
        + (counts["unreached"] if many else 0)
    )


def cards_line(name, counts):
    """A warning on a part's cards that will not be released: counts only."""
    held = []
    for key, words in (
        (
            "waiting",
            "waiting for a physician's signature, a second reading that agrees or a text that says its claim's figure",
        ),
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


def release_cards(
    work,
    rnd,
    graded,
    sid,
    today,
    warnings,
    st=None,
    figures_given=0,
    waiting=None,
    told=None,
    held_topics=None,
):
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
    and not when its fact is already one of the round's released cards, or the fact of a card that
    waits for a signature (#711). With a figure cap on the
    round (Economy, #232) a card keeps its figure only as far as the cap leaves room after the
    `figures_given` the feedback gave (card_figure_room): gap cards first, the rest are released
    without theirs (a warning). A card of an item graded whose verdict is `waiting` (#711) is not
    released: it goes into `waiting` when a list is given, with its claims (counted in `counts`'s
    `waiting` when any). `told(card)`: the action set aside while marking that the card tells the learner to
    do, or None (#938): such a card is held back, a requested one too, named in a warning (`set_aside`), and
    its topic put into `held_topics`; one that may as well be on an action that was missed goes out with a warning."""
    files = card_files(work)
    caps = card_caps(st)
    if caps_off(caps):
        _cards_held_off(files, warnings)
        return None
    plan_path = in_work(work, PLAN_FILE)
    plan = load_json(plan_path) if plan_path else None
    # the rewrites the plan asked for (#106, #108); the guideline is checked for its form only here
    rewrite = (
        (plan or {}).get("cards_rewrite")
        if isinstance((plan or {}).get("cards_rewrite"), list)
        else None
    )
    # a round prepared before one fact, one blank keeps its statements (ADR 0039): released as
    # statements, never left out as malformed
    statements = kits_in_statement_form(plan)
    cards, _ = round_cards(
        files,
        caps=caps,
        known=known_fact_keys(work, st, sid),
        rewrite=rewrite,
        graded=graded,
        statements=statements,
    )
    if not cards:
        return None
    evidence = {kit: files.get(EVIDENCE_FOR[sealed]) for sealed, kit in KIT_FOR.items()}
    evidence[REQUEST_FILE] = files.get(REQUEST_EVIDENCE)
    items = {
        it.get("key"): it for it in rnd.get("items") or [] if isinstance(it, dict) and it.get("key")
    }
    gap_topics = {g.get("topic") for g in rnd.get("gaps") or [] if isinstance(g, dict)}
    # a fact-only miss opens no gap, its cards take the gap's place (issue #228): queued first
    gap_topics |= carded_fact_topics(rnd.get("items"), spacing_policy(st))
    taken, released, facts_out = {}, [], set()
    n = dict.fromkeys(
        (
            "sealed",
            "left_out",
            "dropped",
            "unchecked",
            "repeated",
            "asked",
            "asked_out",
            "twice",
            "waiting",
            "deleted",
            "mark_kept",
            "moved",
            "asked_waiting",
            "set_aside",
        ),
        0,
    )
    deleted, marked = deck_deleted(st), marked_unsigned(st)
    # the facts whose card waits for a signature (#711), this round's added as they are met
    unsigned = {e["card"]["fact"] for e in cards_still_waiting(st or {})}
    gated = cards_gated(plan)
    plain = unsigned_plain(st, plan, today)  # #840
    for c in cards:
        # #758: the learner deleted it, and did not ask for it
        if is_deleted_card(c, deleted) and (c["item"] == REWRITE_ITEM or c["item"] in graded):
            n["deleted"] += 1
            continue
        if c.get("requested") and c.get("fact") in deleted:  # asked for again: it takes its place
            # one the examiner did not mark an update is for a deleted card only (CARD_AGAIN)
            c["_again"] = (c.get("update") or "").lower() != "yes"
            c.update(update="yes", _repeat=False, _no_original=False)
        # one fact key, one card, within the round too: a card on a fact key already released in
        # this round is left out and the first kept (the lint blocks two in a round prepared ahead;
        # a round written live reaches `save` unchecked); counted in `repeated`
        twin = not c["_flaws"] and c.get("fact") in facts_out
        if c["item"] == REWRITE_ITEM:
            out = _released_rewrite(c, twin, evidence, sid, today, n, marked, gated, plain, plan)
            if out is not None:
                out = with_claims(out, evidence.get(c["kit"]), st, c, plan)
                if claims_moved(st, out):
                    n["moved"] += 1
                    continue
                verdict = card_verdict(evidence.get(c["kit"]), c["fact"], c)
                out = held_claims(out, verdict, plan)  # its claims may lack a signature still
                released.append(out)  # counted in `updated`
                facts_out.add(c["fact"])
            elif not twin and waiting is not None:
                again = _reworded_waits(c, evidence, sid, today, st, plan)
                if again:
                    n["unchecked"], n["waiting"] = n["unchecked"] - 1, n["waiting"] + 1
                    waiting.append(again)
            continue
        if not _card_may_go(c, twin, graded, caps, taken, n):
            continue
        verdict = card_verdict(evidence.get(c["kit"]), c["fact"], c)
        if verdict["verdict"] == "dropped":  # settled: nothing to ask the examiner about it (#941)
            n["dropped"] += 1
            continue
        aside = told(c) if told else None
        if aside:
            say = CARD_IN_DOUBT if aside.get("doubt") else CARD_TELLS_ASIDE
            who = ASKED_CARD if c.get("requested") else "the card"
            what = ASIDE_IS[bool(aside.get("optional"))]
            warnings.append(say % (who, c["fact"], c["item"], what, aside["id"], aside["what"]))
            if not aside.get("doubt"):
                n["set_aside"] += 1
                if held_topics is not None and c.get("topic"):
                    held_topics.add(c["topic"])
                continue
        goes = card_released_as(verdict, plain, c, plan) and not c.get("requested")
        if verdict["verdict"] == "waiting" and not c.get("requested") and not goes:
            n["waiting"] += 1
            unsigned.add(c["fact"])
            if waiting is not None:
                held = _released_card(
                    c, items.get(c["item"]) or {}, gap_topics, verdict, sid, today
                )
                with_claims(held, evidence.get(c["kit"]), st, c, plan)
                waiting.append(
                    dict(
                        held,
                        claims=verdict["claims"],
                        all=verdict["all"],
                        may_go_unsigned=bool(verdict.get("unsigned")) and read_twice(c, plan),
                        **_worded_unlike(c, plan),
                    )
                )
            continue
        if not goes and not (verdict["verdict"] == "verified" and c.get("requested")):
            n["unchecked"] += 1
            continue
        if keeps_mark(c, marked, gated):
            n["mark_kept"] += 1
            continue
        if c.get("requested") and c["fact"] in unsigned:
            # asked for or not, a dose or threshold no physician has signed is no card (ADR 0033): the
            # checker of a request reads a page and knows no signature. The card that waits comes
            # when it is signed
            n["asked_waiting"] += 1
            continue
        out = _released_card(c, items.get(c["item"]) or {}, gap_topics, verdict, sid, today)
        out = held_claims(with_claims(out, evidence.get(c["kit"]), st, c, plan), verdict, plan)
        if claims_moved(st, out):
            n["moved"] += 1
            continue
        facts_out.add(c["fact"])
        released.append(out)
    released.sort(key=lambda c: not c["from_gap"])
    # the round's budget (issue #203): beyond it, the last of the items' cards are left out, so
    # the gap cards (first) are kept; a budget lowered after the round was prepared applies here
    over = item_cards(released)[cards_per_round(st) :]
    released = [c for c in released if not any(c is o for o in over)]
    n["left_out"] += len(over)
    _cap_card_figures(released, card_figure_room(st, figures_given), warnings)
    _release_warnings(n, warnings)
    kept = sum(1 for c in released if in_statement_form(c)) if statements else 0
    if kept:
        warnings.append(
            "%d card(s) released as statements (several blanks under one key): the round was "
            "prepared before one fact, one blank (%s); the deck keeps them as older cards "
            "(ADR 0039)" % (kept, ONE_BLANK_SINCE)
        )
    counts = {
        "released": len(released),
        "sealed": n["sealed"],
        "dropped": n["dropped"],
        "unchecked": n["unchecked"],
    }
    updated = sum(1 for c in released if c["update"])
    counts.update(
        {
            k: v
            for k, v in (
                ("repeated", n["repeated"]),
                ("updated", updated),
                ("waiting", n["waiting"]),
                ("set_aside", n["set_aside"]),
            )
            if v
        }
    )
    if n["asked"]:
        counts["requested"] = sum(1 for c in released if c["requested"])
    return released, counts


ASKED_CARD = "the requested card"
ASIDE_IS = ("was set aside while marking", "is optional for that patient")  # [an optional element]
CARD_TELLS_ASIDE = (
    "%s %s (%s) is held back: it tells the learner to do what %s (%s: %s). If it is "
    "on another use of the same thing, write it as a requested card, the same fact key if you like, in words "
    "that say which use (references/requests.md §4)"
)
CARD_IN_DOUBT = (
    "%s %s (%s) is released, as it fits an action that was missed as well as one that %s (%s: %s): "
    "if it tells the learner to do that, say so in a line of correction"
)


# ---- release_cards' steps; `n` holds its counts


def _cap_card_figures(released, room, warnings):
    """Economy (#232): the released cards (gap cards first) keep their figures up to `room` (None:
    no cap); the others are released without theirs, with a warning (a count only)."""
    if room is None:
        return
    with_fig = [c for c in released if CARD_FIGURE in c]
    for c in with_fig[room:]:
        del c[CARD_FIGURE]
    if len(with_fig) > room:
        warnings.append(
            "%d card figure(s) left out: with this usage the round's figure cap counts the "
            "feedback's and the cards' together, the feedback's first, then a gap card's "
            "(references/standards_cards_writing.md, rule 13)" % (len(with_fig) - room)
        )


def _cards_held_off(files, warnings):
    """Flashcards off (issue #113): the warnings for the cards that stay sealed in the kit and
    the requested cards not released."""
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


# without helpers one assistant writes, checks and would read again: never two readings (#840)
WAITS_FOR_HELPER = (
    "are kept back: helper agents are off, and it takes a second helper to read it in its source. "
    "They come once a round has run with helpers on"
)


def cards_second_reading(work, st, sid, today, cards, plan, warnings):
    """`save` (#773): of the cards `release_cards` gave (`cards`, or None), those on a figure that
    this round's checker alone has read wait for the next round's (card_readings.py); what this
    round's checker read of earlier rounds' cards is taken, and those two helpers have read alike go
    out with the round's. Returns the cards and counts, with `second_reading` the number held back
    and `read_twice` the number released, when any."""
    take_card_readings(work, st, sid, today)
    if caps_off(card_caps(st)):
        return cards
    released, counts = cards or ([], None)
    go, held = hold_unread(
        st,
        sid,
        released,
        lambda c: HELD in c or card_vouched(c, plan),
        today,
        evidence=evidence_text(work),
    )
    if held:
        why = (
            "were not released: the learner requires a physician's signature on one, and it rests on "
            "no claim that could be signed"
            if signed_only(st)
            else WAITS_FOR_HELPER
            if not helpers_on(st)
            else "wait for a second helper to read it in its source, with the next round"
        )
        warnings.append("%d card(s) on a dose, a threshold or another figure %s" % (held, why))
    facts = {c["fact"] for c in go} | deck_deleted(st)
    more = release_reread(
        st, sid, today, lambda e: e["card"]["fact"] in facts or waited_past(st, e, sid)
    )
    if counts is None and not more:
        return cards
    counts = counts or {"released": 0, "sealed": 0, "dropped": 0, "unchecked": 0}
    counts = dict(counts, released=len(go) + len(more))
    if held:
        counts["second_reading"] = held
    if more:
        counts["read_twice"] = len(more)
    return go + more, counts


def evidence_text(work):
    """The round's evidence files as one text, a requested card's last."""
    paths = [in_work(work, name) for name in list(EVIDENCE_FOR.values()) + [REQUEST_EVIDENCE]]
    return "\n".join(read_text(p) for p in paths if p)


def card_vouched(card, plan):
    """Whether the claims check of a round written claims first has judged `card` as it stands: its
    figures have the two readings they need (#840)."""
    return card_signature(card, plan) is not None


def held_claims(out, verdict, plan):
    """A released card with the claims whose signature it lacks (HELD, #840), for take_held."""
    if verdict["verdict"] == "waiting":
        made = plan.get("prepared") if isinstance(plan, dict) else None
        made = made.get("made") if isinstance(made, dict) else None
        out.setdefault(CARD_SIGNED, False)
        out[HELD] = {"claims": verdict["claims"], "all": verdict["all"], "made": made or ""}
    return out


def _rewrite_card(c, v, sid, today, plan):
    """A rewrite in CARD_SHAPE, by its verdict `v`."""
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
        # a card split from a statement (#664) is a new card (the statement is laid to rest), and so
        # is one worded anew that no deck ever had
        "update": not c.get("_replaces") and not (_wording_entry(plan, c["fact"]) or {}).get("new"),
        "requested": False,
    }
    return with_replaces(with_figure({k: out[k] for k in CARD_SHAPE}, c), c)


def _released_rewrite(
    c, twin, evidence, sid, today, n, marked=(), gated=(), plain=False, plan=None
):
    """A suspended card rewritten (#106): released with the round, as an update, when verified or
    (`plain`, card_released_as) lacking only a signature; one
    in place of a card marked UNSIGNED (`marked`) only when it passed the claims gate (keeps_mark).
    Returns the card released, or None (counted in `n`)."""
    if twin:
        n["repeated"], n["twice"] = n["repeated"] + 1, n["twice"] + 1
        return None
    v = (
        card_verdict(evidence.get(c["kit"]), c.get("fact"), c)
        if not c["_flaws"]
        else {"verdict": None}
    )
    goes = card_released_as(v, plain, c, plan)
    if goes and keeps_mark(c, marked, gated):
        n["mark_kept"] += 1
        return None
    if goes:
        return _rewrite_card(c, v, sid, today, plan)
    if v["verdict"] == "dropped":
        n["dropped"] += 1
    elif c["_flaws"]:
        n["left_out"] += 1
    else:
        n["unchecked"] += 1
    return None


def _card_may_go(c, twin, graded, caps, taken, n):
    """Whether a card of an item (or one the learner requested) goes on to its verdict: not when
    its item was never graded, it is malformed, beyond its item's cap, a repeat of a fact the
    learner has a card for (#105) or of one released in this round (each counted in `n`)."""
    if c.get("requested"):  # the learner's request (#109): its own checks are in its flaws
        n["asked"] += 1
        if c["_flaws"]:
            n["asked_out"] += 1
            return False
        if twin:  # already one of the round's cards: released once, as asked
            return False
        if c.get("_repeat"):  # a fact the learner has a card for, not marked as an update (#105)
            n["repeated"] += 1
            return False
        return True
    if c["item"] not in graded:
        n["sealed"] += 1
        return False
    if c["_flaws"]:
        n["left_out"] += 1
        return False
    if c.get("_repeat"):  # a fact the learner has a card for, not marked as an update (#105)
        n["repeated"] += 1
        return False
    if twin:
        n["repeated"], n["twice"] = n["repeated"] + 1, n["twice"] + 1
        return False
    taken[c["item"]] = taken.get(c["item"], 0) + 1
    if taken[c["item"]] > caps.get(c.get("type"), taken[c["item"]]):
        n["left_out"] += 1
        return False
    return True


def _released_card(c, it, gap_topics, verdict, sid, today):
    """A card of the item `it` (the grading form's), verified, in CARD_SHAPE."""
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
        "from_gap": bool(it.get("retests") or (it.get("topic") or c.get("topic")) in gap_topics),
        "gap": it.get("retests"),
        "session": sid,
        "released": iso(today),
        # an update of a card the learner has (#105): same fact key, restarts as new in the deck
        "update": (c.get("update") or "").lower() == "yes" and not c.get("_no_original"),
        "requested": bool(c.get("requested")),
    }  # asked for by the learner in the round (#109)
    return with_replaces(with_figure({k: out[k] for k in CARD_SHAPE}, c), c)


def _release_warnings(n, warnings):
    """The warnings for the cards of the items graded that were not released."""
    if n["left_out"]:
        warnings.append(
            "%d card(s) of the items graded were left out: malformed, beyond the item's cap or "
            "beyond the cards per round "
            "(`cme.py keys` names them; references/standards_cards_writing.md, rule 13)"
            % n["left_out"]
        )
    if n["unchecked"]:
        warnings.append(
            "%d card(s) of the items graded were not released: no source check verified them "
            "(a verdict line in the part's evidence file, references/evidence_check.md §8)"
            % n["unchecked"]
        )
    if n["repeated"] - n["twice"]:
        warnings.append(
            "%d card(s) of the items graded were not released: the learner already has a card with "
            "that fact key and the card is not marked 'update: yes' (references/standards_cards_writing.md, "
            "rule 13)" % (n["repeated"] - n["twice"])
        )
    if n["deleted"]:
        warnings.append(
            "%d card(s) were not released: the learner deleted the card on that fact "
            "(references/deck.md §3)" % n["deleted"]
        )
    if n["moved"]:
        warnings.append(
            "%d card(s) were not released: the owner has since disputed or edited a claim they rest "
            "on, on another card of his deck (references/deck.md §8)" % n["moved"]
        )
    if n["mark_kept"]:
        warnings.append(
            "%d card(s) were not released: the learner's card on that fact is marked UNSIGNED, and "
            "only a card checked claims first may take its place (references/deck.md §7)"
            % n["mark_kept"]
        )
    if n["asked_waiting"]:
        warnings.append(
            "%d requested card(s) were not released: the card on that fact waits for a second "
            "reading of its dose, threshold or figure that agrees, or for a physician's signature; say so in one "
            "line" % n["asked_waiting"]
        )
    if n["twice"]:
        warnings.append(
            "%d card(s) were not released: their fact key is on a card released earlier in this "
            "round; the first was kept (one fact key, one card: references/standards_cards.md, "
            "rule 13)" % n["twice"]
        )
    if n["asked_out"]:
        warnings.append(
            "%d requested card(s) were left out: malformed, on an item not graded, or over the "
            "round's limit (`cme.py request-card` names them; references/requests.md §4)"
            % n["asked_out"]
        )


def requested_at_close(work, doc, sid, today, warnings, st, told=None):
    """`close` (#109): the cards the learner asked for after `save` (in the reflection turn), or
    whose verdict came in after it, join the session document's `cards` when the checker verified
    them, by the same rules as at `save` (`release_cards`, the fact-key rule included), each fact
    once; their fact keys join the ledger's `card_facts`. With Economy a requested card keeps its
    figure only when the round has given none yet (#232). `told`: as release_cards has it, so that a card
    of the kit that the save held back does not stand in a requested one's place. Needs this job's round
    record (`record.json`); returns how many were added, or None without requested cards."""
    rec_path = in_work(work, RECORD_FILE)
    if not in_work(work, REQUEST_FILE) or not rec_path:
        return None
    rec = load_json(rec_path)
    if not isinstance(rec, dict) or (rec.get("log_id") and rec["log_id"] != sid):
        return None
    graded = marked_items(work)
    # the round's figures so far, the feedback's and the released cards' (Economy's cap, #232)
    given = len(doc.get("figures") or []) + sum(
        1 for c in doc.get("cards") or [] if isinstance(c, dict) and CARD_FIGURE in c
    )
    said = []
    got = release_cards(work, rec, graded, sid, today, said, st, given, told=told)
    warnings += [x for x in said if x.startswith(ASKED_CARD)]
    if not got:
        return None
    for c in got[0]:  # the round's own cards: `save` has noted theirs
        c.pop(HELD, None)
    have = {c.get("fact") for c in doc.get("cards") or []}
    new = [c for c in got[0] if c["requested"] and c["fact"] not in have]
    new = _asked_read_twice(work, st, sid, today, new, warnings)
    if new:
        doc["cards"] = list(doc.get("cards") or []) + new
        note_card_facts(st, sid, doc["cards"])  # the fact-key index holds them too (#105)
        plan_path = in_work(work, PLAN_FILE)  # and what they cite, for a changed source (#108)
        note_card_sources(st, new, load_json(plan_path) if plan_path else None, today)
    have |= {c["fact"] for c in new}
    asked = {c.get("fact") for c in parse_cards(read_text(in_work(work, REQUEST_FILE)))[0]}
    if asked - have:
        warnings.append(
            "%d requested card(s) not released: no `verified` line, or left out "
            "(`cme.py request-card` says which; references/requests.md §4)" % len(asked - have)
        )
    return len(new)


def _asked_read_twice(work, st, sid, today, new, warnings):
    """Of the cards asked for after `save`, those that may go; one on a figure waits (#773), beside
    those of the round that wait already."""
    before = cards_reread(st)
    waits = {e["card"]["fact"] for e in before if e["round"] == sid}
    new = [c for c in new if c["fact"] not in waits]
    evidence = evidence_text(work)
    go, held = hold_unread(st, sid, new, lambda c: False, today, evidence=evidence)
    if before or CARDS_REREAD_KEY in st:
        st[CARDS_REREAD_KEY] = before + [e for e in cards_reread(st) if e not in before]
    if held:
        warnings.append(
            "%d requested card(s) on a dose, a threshold or another figure wait for a second helper "
            "to read it in its source, with the next round: say so in one line" % held
        )
    return go


def signed_words(c):
    """Whether a physician has signed the fact of a card, as its source line says it in the Anki file
    and in a deck of its own (#840); nothing for a card of which that is not known."""
    if CARD_SIGNED not in c:
        return ""
    on = c[CARD_SIGNED].get("on") if isinstance(c[CARD_SIGNED], dict) else None
    return " — Signed by a physician, %s." % on if on else " — No physician has signed this fact."


def anki_text(cards):
    """The cards as a file Anki imports (File > Import): tab-separated, plain text, the Cloze note
    type; columns Text, Back Extra (the context, one to three sentences since #664, and the source
    with its date), tags, and a
    GUID made from the fact key, so that a card imported again updates its note. A card with a
    figure (CARD_FIGURE, #206) carries it on Back Extra after the source, as the deck's own plain
    Anki export does (#208): the two files stay the same."""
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
        back += signed_words(c)
        fig = c.get(CARD_FIGURE) if isinstance(c.get(CARD_FIGURE), dict) else {}
        link, source, look = (flat(fig.get(k)) for k in ("link", "source", "look"))
        if re.match(r"https?://\S+\Z", link, re.I) and source and look:  # the deck's figureOf
            back += " — Figure: %s %s Look at %s" % (source, link, look)
        tags = ["clinical-cme"] + [
            re.sub(r"\s+", "_", str(t)) for t in c.get("tags") or [] if str(t).strip()
        ]
        if c.get("from_gap"):
            tags.append("clinical-cme::gap")
        if c.get(CARD_UNSIGNED):  # its Text opens with UNSIGNED_MARK (#756)
            tags.append("clinical-cme::unsigned")
        row([flat(c.get("cloze")), back, " ".join(tags), deck_card_id(c.get("fact"))])
    return buf.getvalue()


# ---------------------------------------------------------------- cards waiting for a signature (#711)
#
# A card held back only because a claim it rests on is not yet signed (its verdict `waiting`; a
# dose, threshold or figure, ADR 0033 as amended) is not lost. `save` keeps it in the ledger's
# `cards_waiting`, as it would be released, with the claims it waits for (`<id>@<point>`). The next
# preparation with claims first reads those claims' bank files too, with the owner's signatures
# from his signing page (`claims`, claims_signing.py), and names each card whose claims may all
# carry a card now (CARDS_SIGNED_FILE); `finish-prepare` marks those cards `signed` in the ledger;
# the next `save` releases them with its round's cards (beyond that round's budget: they were
# within their own round's), so they reach the Anki file and the deck as the round's cards do. A
# card whose fact the learner has a card for meanwhile is dropped from the list. The close says
# how many still wait and where they are signed. Each entry: {"card": the card in CARD_SHAPE,
# "claims": [...], "round": the round that wrote it, "since": its save's date, and "signed": the
# date its claims were found signed, "released": the round that released it}. An old ledger has
# no list: nothing waits.

CARDS_WAITING_KEY = "cards_waiting"
CARDS_WAITING_MAX = 200  # the cards kept waiting; beyond it the oldest go
CARDS_SIGNED_FILE = "cards_signed.json"  # W/next: the waiting cards `claims --fetched` found signed


def cards_waiting(st):
    """The ledger's waiting cards, each entry in form (the rest are left out)."""
    got = st.get(CARDS_WAITING_KEY) if isinstance(st, dict) else None
    out = []
    for e in got if isinstance(got, list) else []:
        if (
            isinstance(e, dict)
            and isinstance(e.get("card"), dict)
            and isinstance(e["card"].get("fact"), str)
            and isinstance(e.get("claims"), list)
            and e["claims"]
            and all(signature_claim(x) for x in e["claims"] + waiting_all(e))
            and isinstance(e.get("round"), str)
        ):
            out.append(e)
    return out


def waiting_all(e):
    """Every claim of a waiting card the bank holds (`all`; an entry without one: its `claims`)."""
    got = e.get("all")
    return list(got) if isinstance(got, list) and got else list(e.get("claims") or [])


def waited_past(st, e, sid=None):
    """Whether the learner has a card meanwhile on the fact of the waiting card `e`, from a round
    other than `sid`. A card that updates one (`update`) waits on over the card it is to replace:
    only a card from its own round or a later one has taken its place."""
    rounds = [x for x in card_fact_index(st).get(e["card"]["fact"], []) if x != sid]
    if e["card"].get("update") is True:
        rounds = [x for x in rounds if id_num(x) >= id_num(e["round"])]
    return bool(rounds)


def cards_still_waiting(st):
    """The waiting cards whose claims are not yet found signed, but for a fact the learner has a
    card for meanwhile (dropped from the list at the next save)."""
    return [e for e in cards_waiting(st) if not e.get("signed") and not waited_past(st, e)]


def cards_to_free(st):
    """Those of them that a signature can release: what the close counts and the Signing view lists."""
    return [e for e in cards_still_waiting(st) if not e.get(NOT_HELD) and signing_frees(st, e)]


# A waiting card one of whose claims the learner's bank does not hold: it was in the shared bank (#839).
# No reading and no signature reaches such a claim, so the card never comes by itself. It is kept, with
# NOT_HELD, the day this was found, and the close says so once (NOT_HELD_TOLD: that round). Judged anew by
# each preparation that has read the bank whole for it.
NOT_HELD = "not_held"
NOT_HELD_TOLD = "not_held_told"


def cards_without_claims(st, have):
    """{fact: round} of the waiting cards one of whose claims is not among the ids `have`. Not one worded
    anew for the round that is still to be played (REWRITES_ID): its new claim reaches the bank with that
    round's save."""
    nxt = st.get("next_id")
    return {
        e["card"]["fact"]: e["round"]
        for e in cards_still_waiting(st)
        if e["round"].split("-")[0] != nxt
        and any(signature_claim(x)[0] not in have for x in waiting_all(e))
    }


def note_not_held(st, found, today):
    """Mark the waiting cards of `found` (cards_without_claims) and no others (in place); how many
    entries changed."""
    n, entries = 0, cards_waiting(st)
    for e in entries:
        lacks = found.get(e["card"]["fact"]) == e["round"]
        if e.get("signed") or lacks == bool(e.get(NOT_HELD)):
            continue
        n += 1
        if lacks:
            e[NOT_HELD] = iso(today)
        else:
            e.pop(NOT_HELD), e.pop(NOT_HELD_TOLD, None)
    if n:
        st[CARDS_WAITING_KEY] = entries
    return n


def not_held_at_close(st, sid):
    """What the close of round `sid` prints as `cards_not_held` (in place: told once), or None."""
    entries, n = cards_waiting(st), 0
    for e in entries:
        if e.get(NOT_HELD) and not e.get("signed") and e.get(NOT_HELD_TOLD) in (None, sid):
            e[NOT_HELD_TOLD] = sid
            n += not waited_past(st, e)
    if not n:
        return None
    st[CARDS_WAITING_KEY] = entries
    if n == 1:
        line = (
            "1 card that waited rests on a fact your claims bank does not hold, so it will not come by "
            "itself. It is kept in your record."
        )
    else:
        line = (
            "%d cards that waited rest on facts your claims bank does not hold, so they will not come by "
            "themselves. They are kept in your record." % n
        )
    line += " When a later round writes a card on the same fact, that one comes instead."
    return {"count": n, "line": line}


# A waiting card that no signature releases, as its own text does not say what its claims do, goes
# back to the author once: `claims --fetched` finds it (`reword`, claims_cards_signed), puts it on the
# plan's `cards_rewrite` (reason WORDING) and its claims into claims_plan.json. He writes a claim of the
# card's one figure for it: a card says every figure of its claim, so one with several carries no card of
# one; and a claim from before #840 has no form kept, so read once more it releases nothing, while a new
# one is read by its writer and the checker in that very preparation. The round's checks judge
# the new text as any card's: it is released with the round's rewrites, or takes the old one's place in
# the list when it lacks only a signature. Either way, and when nothing came of it, the entry is marked
# REWORDED (the round) and its turn counted (REWORD_TURNS). A turn that failed or was skipped is given back
# until CARDS_REWORD_TURNS are used; those with the fewest go first, on CARDS_REWORD_MAX places of their
# own beside the suspended cards' (CARDS_REWRITE_MAX), so that neither waits for the other.
WORDING = "wording"
REWORDED = "reworded"
REWORD_TURNS = "reword_turns"
CARDS_REWORD_TURNS = 3
CARDS_REWORD_MAX = (
    12  # waiting cards one plan has worded anew; the rest next round (owner, 2026-12-24)
)


def reword_turns(e):
    """How many turns the waiting card `e` has had; a mark from before they were counted is one."""
    n = e.get(REWORD_TURNS)
    return n if type(n) is int and n > 0 else int(bool(e.get(REWORDED)))


def reword_done(e):
    return reword_turns(e) >= CARDS_REWORD_TURNS


def _turn_taken(e, sid):
    """The marks of the waiting card `e` once round `sid` has had its turn: counted once a round, a save
    run again included."""
    return {REWORDED: sid, REWORD_TURNS: reword_turns(e) + (e.get(REWORDED) != sid)}


def cards_off_wording(st):
    """The waiting cards that no signature releases as they are worded."""
    gone = deck_deleted(st)
    return [
        e
        for e in cards_still_waiting(st)
        if e["card"]["fact"] not in gone and not e.get(NOT_HELD) and not signing_frees(st, e)
    ]


def wording_rewrites(st, facts):
    """The entries of `cards_rewrite` for the waiting cards on `facts`, those with the fewest turns first."""
    out, known = [], card_fact_keys(st)
    for e in sorted(cards_still_waiting(st), key=reword_turns):
        c = e["card"]
        if c["fact"] not in facts or reword_done(e) or c["fact"] in deck_deleted(st):
            continue
        entry = {"fact": c["fact"], "reason": WORDING}
        entry.update({k: c[k] for k in ("tags", "topic", "subtopic") if c.get(k)})
        entry["guideline"] = c.get("guideline") or "none"
        entry["claims"] = list(dict.fromkeys(signature_claim(x)[0] for x in waiting_all(e)))
        entry["how"] = (
            "never released: its text did not say what its claims do. Read the page of `claims` (in "
            "claims_plan.json, under `for`: cards_rewrite) again and write a new claim, with its `reading`, "
            "of this card's one figure with its patients and what the page ties to it (maximum, adjustment, "
            "route, companion drug, duration); then the card in that claim's words, abbreviations "
            "and order, citing it, and "
            "beside it any claim that a warning in its `context` rests on, the warning in that claim's words, "
            "its drug named. The page did not open: write it "
            "from `claims` and cite them, every figure and patient of one"
        )
        if c["fact"] not in known:
            entry["new"] = True  # no deck has a card on it: the rewrite is no update there
        out.append(entry)
    return out


def _wording_entry(plan, fact):
    """The plan's entry for a waiting card worded anew, or None."""
    asked = plan.get("cards_rewrite") if isinstance(plan, dict) else None
    for e in asked if isinstance(asked, list) else []:
        if isinstance(e, dict) and e.get("fact") == fact and e.get("reason") == WORDING:
            return e
    return None


def _reworded_waits(c, evidence, sid, today, st, plan):
    """A card worded anew that lacks only a signature or a second reading, as note_waiting_cards takes
    it, or None."""
    if c["_flaws"] or not _wording_entry(plan, c.get("fact")):
        return None
    text = evidence.get(c["kit"])
    v = card_verdict(text, c["fact"], c)
    if v["verdict"] != "waiting":
        return None
    out = _rewrite_card(c, v, sid, today, plan)
    with_claims(out, text, st, c, plan)
    ok = bool(v.get("unsigned")) and read_twice(c, plan)
    return dict(
        out,
        claims=v["claims"],
        all=v["all"],
        may_go_unsigned=ok,
        **_turn_taken(
            next((e for e in cards_waiting(st) if e["card"]["fact"] == c["fact"]), {}), sid
        ),
        **_worded_unlike(c, plan),
    )


def _worded_unlike(c, plan):
    """What the round's claims check found of a card that waits: whether no signature releases it."""
    return {UNLIKE: True} if (card_signature(c, plan) or {}).get(UNLIKE) else {}


def note_reworded(st, sid, plan):
    """Round `sid`, whose rewrites are settled now: the waiting cards its plan had worded anew have had
    their turn, whatever came of it."""
    entries = cards_waiting(st)
    mine = [e for e in entries if _wording_entry(plan, e["card"]["fact"])]
    for e in mine:
        e.update(_turn_taken(e, sid))
    if mine:
        st[CARDS_WAITING_KEY] = entries


def waiting_subtopics(st):
    """The sub-topics whose bank files hold the claims the waiting cards wait for, and those the
    cards released marked UNSIGNED rest on until they are signed (#756)."""
    out = []
    unsigned = [e for e in cards_unsigned(st) if not e.get("signed")]
    for e in cards_still_waiting(st) + [e for e in unsigned if not e.get(PLAIN)]:
        for x in waiting_all(e):
            sid = signature_claim(x)[1].split("#", 1)[0]
            if sid not in out:
                out.append(sid)
    # and a few of those behind the other cards nobody had signed, in turn from round to round
    more = [
        signature_claim(x)[1].split("#", 1)[0]
        for e in cards_to_sign(st)
        if not e.get("signed")
        for x in e["claims"]
    ]
    # of the cards released on a figure nobody has signed (#840) more each time: a claim found wrong
    # since sets its card aside
    plain = [
        signature_claim(x)[1].split("#", 1)[0]
        for e in unsigned
        if e.get(PLAIN)
        for x in waiting_all(e)
    ]
    texts = signing_texts(st)  # and those that decided an answer (#842)
    plain += [
        str(texts[c].get("point")).split("#", 1)[0] for c in signing_figures(st) if c in texts
    ]
    for sids, n in ((plain, PLAIN_READ), (more, TO_SIGN_READ)):
        sids = [sid for sid in dict.fromkeys(sids) if sid not in out]
        at = id_num(st.get("next_id")) * n % len(sids) if sids else 0
        out += (sids[at:] + sids[:at])[:n]
    return out


def note_waiting_cards(st, sid, waiting, today, made=None, unsigned=False):
    """`save`: round `sid`, prepared on `made` (default: today), holds back the cards `waiting`
    (CARD_SHAPE, each with `claims`) for a signature; with `unsigned` (such cards may be released)
    those that lack nothing else are marked so (`unsigned_ok`). A save run again first takes out the
    round's own entries; a card on a fact already waiting takes its place; a card released by an
    earlier round's save leaves the list."""
    # the round's own cards an earlier save of it released marked UNSIGNED (#756)
    gone = {e["fact"] for e in cards_unsigned(st) if e["round"] == sid}
    keep = [
        e
        for e in cards_waiting(st)
        if e["round"] != sid
        and e.get("released") in (None, sid)
        and (e.get("released") or not waited_past(st, e, sid))  # a fact had meanwhile waits no more
    ]
    for c in waiting or []:
        if any(e["card"]["fact"] == c["fact"] and e.get("signed") for e in keep):
            continue  # one already signed is released first; this one is not kept twice
        keep = [e for e in keep if e["card"]["fact"] != c["fact"]]
        extra = (CARD_FIGURE, CARD_REPLACES, CARD_CLAIMS, CARD_CLAIMS_READ, CARD_CLAIMS_BANK)
        card = {k: c.get(k) for k in CARD_SHAPE + extra if k in c}
        card.update(status="waiting", released=None)
        entry = {
            "card": card,
            "claims": list(c["claims"]),
            "all": list(c.get("all") or c["claims"]),
            "round": sid,
            "since": iso(today),
            "made": iso(min(made or today, today)),
        }
        if c.get(REWORDED):
            entry.update({k: c[k] for k in (REWORDED, REWORD_TURNS) if c.get(k)})
        if c.get(UNLIKE):
            entry[UNLIKE] = entry["made"]
        if not c.get("may_go_unsigned"):
            entry["reread"] = (
                True  # its claim needs a later reading that agrees, or a signature (#840)
            )
        elif unsigned:
            entry["unsigned_ok"] = entry["made"]  # the day its check was made
            entry[TWICE] = True
            if c["fact"] in gone:
                entry["released"] = sid
        keep.append(entry)
    keep = keep[-CARDS_WAITING_MAX:]
    if keep or CARDS_WAITING_KEY in st:
        st[CARDS_WAITING_KEY] = keep


def judged_with(e, doc):
    """A waiting card's entry, its claims judged again by a preparation (#757): `doc`, what it found,
    says when it had read the owner's deck (`deck_read`) and the bank (`bank_read`)."""
    when = {CARD_CLAIMS_READ: doc.get("deck_read"), CARD_CLAIMS_BANK: doc.get("bank_read")}
    if e["card"].get(CARD_CLAIMS):
        e["card"] = dict(e["card"], **{k: v for k, v in when.items() if v})


def mark_signed_cards(st, facts, today, doc=None):
    """`finish-prepare`: the waiting cards on `facts` (what `claims --fetched` found signed) are
    marked signed, for the next `save` to release. Returns how many were marked now."""
    facts, n = set(facts or ()), 0
    entries = cards_waiting(st)
    for e in entries:
        if not e.get("signed") and e["card"]["fact"] in facts:
            e["signed"] = iso(today)
            day = ((doc or {}).get("on") or {}).get(e["card"]["fact"])
            if parse_date(day):  # the day of the signature, not the day it was read
                e["signed_on"] = day
            judged_with(e, doc or {})
            n += 1
    if n:
        st[CARDS_WAITING_KEY] = entries
    return n


def release_signed_cards(st, sid, today, have=()):
    """`save` of round `sid`: the waiting cards marked signed (or released by this round's save
    before, when it runs again), released as the round's cards; a card on a fact the learner has
    from another round, or among `have` (this round's), leaves the list unreleased."""
    known = set(have) | deck_deleted(st)
    out, keep = [], []
    for e in cards_waiting(st):
        if (
            not e.get("signed")
            or e.get("released") not in (None, sid)
            or claims_moved(st, e["card"])  # #757: it waits for the next preparation
        ):
            keep.append(
                {k: v for k, v in e.items() if k != "signed"}
                if e.get("signed") and not e.get("released")
                else e
            )
            continue
        if e["card"]["fact"] in known or waited_past(st, e, sid):
            continue  # the learner has it already: nothing to release
        card = dict(e["card"], status="verified", session=sid, released=iso(today))
        card[CARD_SIGNED] = {"on": e.get("signed_on") or e["signed"]}
        if isinstance(card.get(CARD_CLAIMS), list):  # #757: those it waited for are signed now
            waited = {signature_claim(x)[0] for x in e["claims"]}
            card[CARD_CLAIMS] = [
                dict(c, standing="signed") if c.get("id") in waited else c
                for c in card[CARD_CLAIMS]
                if isinstance(c, dict)
            ]
        out.append(card)
        keep.append(dict(e, released=sid))
    if out or CARDS_WAITING_KEY in st:
        st[CARDS_WAITING_KEY] = keep
    return out


# ---------------------------------------------------------------- cards marked UNSIGNED (#756)
#
# Since #840 a card whose claims lack nothing but the signature of a dose, threshold or figure that
# two readings agree on is released as any card, `signed` false: its source line says that no
# physician has signed it (`plain` in the list below). Only a learner who requires signatures
# (`signed_only`) lets it wait. With the owner's setting `unsigned_cards` on
# (claims_signing.unsigned_cards; off by default, and nothing here turns it on) it is marked UNSIGNED
# too, and reviews, however many
# succeed, never take the mark off. A card may go when the check of its own round says so (its
# verdict line, UNSIGNED_OK) or, for one already waiting when the setting came on, when the next
# preparation finds it so in the bank (`claims --fetched`): `unsigned_ok` on its entry, judged
# again at every preparation. It is released with a round's cards, as one signed since is.
#
# The mark is in the card's own text (UNSIGNED_MARK opens its cloze), so no view, export or older
# deck page can show the card without it, and as a field (CARD_UNSIGNED), from which the deck page
# puts its notice above the card, before and after the answer.
#
# What becomes of the mark: the ledger's `cards_unsigned` keeps {fact, claims, all, made, round,
# tags, topic, subtopic} for each card released so. A preparation that finds its claims signed marks
# it `signed`, and the deck takes the mark off (DECK_SIGNED_FILE), the schedule untouched; one that
# finds a claim contested, disputed, withdrawn, lapsed or edited since marks it in `doubt`: the deck
# sets the card aside (reason CLAIM_DOUBT) until it is rewritten from a claim that holds, or the
# claim is signed as it stood. A verified card on the same fact (a rewrite) ends the entry.
# One in doubt because the round asked for more than its claim supports (LIMITED, #942: a dispute with the demand at
# fault) waits for that rewrite alone: the claim is sound, and no signature on it says that the card is.

CARDS_UNSIGNED_KEY = "cards_unsigned"
CARDS_UNSIGNED_MAX = 500  # beyond it the oldest go, and keep their mark
UNSIGNED_OK_DAYS = 7  # the weekly audit reads the bank again
CARD_UNSIGNED = "unsigned"  # on a released card, outside CARD_SHAPE like CARD_FIGURE
UNSIGNED_MARK = "[UNSIGNED: no physician has signed this figure] "  # deck.html holds the same
TWICE = "twice"  # on a waiting card with `unsigned_ok`: two forms of its figures were equal (#840)
PLAIN = "plain"  # on an entry of `cards_unsigned`: its card carries no mark (#840)
PLAIN_READ = 12  # sub-topics whose bank files one preparation reads for the entries that are PLAIN
HELD = "_held"  # on a card within `save` alone: the claims whose signature it lacks (take_held)


def cards_unsigned(st):
    """The ledger's cards released marked UNSIGNED, each entry in form."""
    got = st.get(CARDS_UNSIGNED_KEY) if isinstance(st, dict) else None
    return [
        e
        for e in (got if isinstance(got, list) else [])
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and isinstance(e.get("round"), str)
        and isinstance(e.get("claims"), list)
        and e["claims"]
        and all(signature_claim(x) for x in e["claims"] + waiting_all(e))
    ]


def claims_in_use(st):
    """The claims that need a signature (a dose, a threshold or a figure under another kind), that two
    readings agree on, that are in use and that nobody has signed (#842), in full (signing_texts), with
    `cards`, how many cards rest on it, and `answer`, whether an answer did: those behind a card first,
    the newest first. This alone says what is in use: the close counts it and the Signing view shows it.
    None with a card set aside, or found in doubt: it is not in use."""
    texts, gone, cards, aside = signing_texts(st), deck_deleted(st), {}, set()
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    away = {
        e.get("fact")
        for e in led.get("rewrite") or []
        if isinstance(e, dict) and e.get("reason") in SUSPEND_REASONS
    }
    for e in reversed(cards_unsigned(st)):
        ids = [signature_claim(x)[0] for x in e["claims"]]
        if e.get("doubt") or e["fact"] in away:
            aside.update(ids)
        elif not e.get("signed") and e["fact"] not in gone:
            for cid in ids:
                cards[cid] = cards.get(cid, 0) + 1
    answers = signing_figures(st)
    return [
        dict(texts[cid], cards=cards.get(cid, 0), answer=cid in answers)
        for cid in dict.fromkeys(list(cards) + answers)
        if cid in texts and cid not in aside
    ]


def keep_in_use(st, card, claims):
    """A card released on `claims` (`<id>@<point>`), figures that two readings agree on: kept in full
    for signing, when the learner signs on their own page."""
    ids = {signature_claim(x)[0] for x in claims}
    if signing_here(st):
        signing_keep(st, [c for c in card.get(CARD_CLAIMS) or [] if c.get("id") in ids])


def unsigned_ok_stands(e, today):
    """Whether what the last preparation (or the round's own check) said of a waiting card still
    holds at `today`: a claim can be contested after it, and a save reads no bank, so after
    UNSIGNED_OK_DAYS the card waits for the next preparation to judge it again."""
    said = parse_date(e.get("unsigned_ok"))
    return said is not None and 0 <= (today - said).days <= UNSIGNED_OK_DAYS


def put_cards_unsigned(st, entries):
    if entries or CARDS_UNSIGNED_KEY in st:
        st[CARDS_UNSIGNED_KEY] = entries[-CARDS_UNSIGNED_MAX:]


def unsigned_entry(card, held, sid, plain=False):
    """What `cards_unsigned` keeps of a card released unsigned."""
    out = {
        "fact": card["fact"],
        "claims": list(held["claims"]),
        "all": waiting_all(held),
        "made": held.get("made") or "",
        "round": sid,
        "tags": list(card.get("tags") or []),
        "topic": card.get("topic"),
        "subtopic": card.get("subtopic"),
    }
    return dict(out, **{PLAIN: True}) if plain else out


def take_held(st, sid, released):
    """The round's cards released on claims nobody has signed (HELD) into `cards_unsigned`, so that a
    claim found wrong later sets the card aside, and a signature reaches its source line (#840)."""
    for c in released:
        if HELD in c:
            keep_in_use(st, c, c[HELD]["claims"])
    new = [unsigned_entry(c, c.pop(HELD), sid, plain=True) for c in released if HELD in c]
    gone = {e["fact"] for e in new}
    if sid not in deck_ledger(st)["sessions"]:  # a save run again, before the deck had its cards
        gone |= {e["fact"] for e in cards_unsigned(st) if e["round"] == sid and e.get(PLAIN)}
    put_cards_unsigned(st, [e for e in cards_unsigned(st) if e["fact"] not in gone] + new)


def release_unsigned_cards(st, sid, today, have=(), plain=False):
    """`save` of round `sid`, unless the learner requires signatures: the waiting cards that may go
    unsigned, released as the round's cards, with the mark (#756) or `plain` without it (#840), and
    noted in `cards_unsigned`."""
    known = card_fact_keys(st, exclude=sid) | set(have) | deck_deleted(st)
    out, keep, noted = [], [], []
    for e in cards_waiting(st):
        if (
            e.get("signed")
            or e.get("released") not in (None, sid)
            # one this round's save released already is released again whatever its age: it may be in
            # the deck
            or not (e.get("released") == sid or unsigned_ok_stands(e, today))
            or e["card"]["fact"] in known
            or claims_moved(st, e["card"])
            # an older engine's word for it compared no forms: only the owner's mark goes on it
            or (plain and e.get(TWICE) is not True)
        ):
            keep.append(e)
            continue
        card = dict(e["card"], status="unsigned", session=sid, released=iso(today))
        if plain:
            card["status"] = "verified"
        else:
            card.update(
                {"cloze": UNSIGNED_MARK + str(card.get("cloze") or ""), CARD_UNSIGNED: True}
            )
        card[CARD_SIGNED] = False
        out.append(card)
        keep.append(dict(e, released=sid))
        noted.append(unsigned_entry(card, e, sid, plain))
        if e.get(TWICE) is True:
            keep_in_use(st, card, e["claims"])
    if out:
        st[CARDS_WAITING_KEY] = keep
    before = [  # a save run again; the round's own cards are take_held's
        e
        for e in cards_unsigned(st)
        if e["round"] != sid or (e.get(PLAIN) and e["fact"] in set(have))
    ]
    put_cards_unsigned(st, before + noted)
    return out


def unrelease_unsigned_cards(st, sid):
    """`save` of round `sid` run again with the setting off since: what its earlier save released
    marked UNSIGNED, and no deck has, waits again as if it never had."""
    if sid in deck_ledger(st)["sessions"]:
        return  # in the deck already: the entries settle the mark there
    entries = cards_unsigned(st)
    facts = {e["fact"] for e in entries if e["round"] == sid}
    if not facts:
        return
    put_cards_unsigned(st, [e for e in entries if e["round"] != sid])
    st[CARDS_WAITING_KEY] = [
        {k: v for k, v in e.items() if k != "released"}
        if e.get("released") == sid and e["card"]["fact"] in facts
        else e
        for e in cards_waiting(st)
    ]


def settle_unsigned_cards(st, doc, today):
    """`finish-prepare`: what `claims --fetched` found (`doc`, CARDS_SIGNED_FILE) of the waiting
    cards (`unsigned`: may go unsigned; `edited`: their text is no longer the claim's, dropped) and
    of the cards released marked UNSIGNED (`settled`). Returns how many entries changed."""

    def facts(name):
        got = doc.get(name)
        return {f for f in got if isinstance(f, str)} if isinstance(got, list) else set()

    n, ok, stale, keep = 0, facts("unsigned"), facts("edited"), []
    if isinstance(doc.get(NOT_HELD), dict):  # only when the bank was read whole for them
        n += note_not_held(st, doc[NOT_HELD], today)
    off, like = (doc[k] if isinstance(doc.get(k), dict) else {} for k in (UNLIKE, "like"))
    for e in cards_waiting(st):
        if not e.get("signed") and not e.get("released"):
            # judged anew each time, but for a card this very preparation worded anew (another round's)
            fact, was = e["card"]["fact"], bool(e.get(UNLIKE))
            if (off if not was else like).get(fact) == e["round"]:
                n += 1
                e = {k: v for k, v in e.items() if k != UNLIKE}
                if not was:
                    e[UNLIKE] = iso(today)
            if e["card"]["fact"] in stale:
                n += 1
                continue
            now = iso(today) if e["card"]["fact"] in ok else None
            # judged anew: a day later is a later date
            if now != e.get("unsigned_ok") or bool(now) != bool(e.get(TWICE)):
                n += 1
                e = {k: v for k, v in e.items() if k not in ("unsigned_ok", TWICE)}
                if now:
                    e["unsigned_ok"], e[TWICE] = now, True
                    judged_with(e, doc)
        keep.append(e)
    if n:
        st[CARDS_WAITING_KEY] = keep
    settled = doc.get("settled") if isinstance(doc.get("settled"), dict) else {}
    entries, moved = cards_unsigned(st), 0
    for e in entries:
        state = settled.get(e["fact"])
        if e.get("signed") or state not in ("signed", "doubt", "open"):
            continue
        if e.get(LIMITED):  # only a card written anew settles it (limited_held)
            continue
        was = "doubt" if e.get("doubt") else "open"
        if state == was:
            continue
        moved += 1
        e.pop("doubt", None)
        if state != "open":
            e[state] = iso(today)
            if state == "signed" and e.get(PLAIN):
                e["found"] = iso(today)
        day = (doc.get("on") or {}).get(e["fact"])
        if state == "signed" and parse_date(day):
            e["signed"] = day
    if moved:
        put_cards_unsigned(st, entries)
    return n + moved


def cards_lost(st, sid, doc, lost, today, limited=()):
    """`close` of round `sid` (its document `doc`): the learner has just shown the claims `lost` (ids in the
    bank) to be wrong, or both views stand. The cards that rest on one are set aside at once, as the next
    preparation would once it finds the claim contested (settle_unsigned_cards): those released on a
    figure in any round, and this round's others by the document's `claims_held` (#905). A signature from
    before the dispute goes with it (ADR 0044). `limited`: claims that stand, on which this round rested a
    demand that went beyond them (#942): of the cards on those, this round's own alone, since they may teach that
    demand; each waits to be written anew, or for a close run again with the dispute corrected. Returns the
    facts of this round's: not to be handed over."""
    held = doc.get("claims_held") if isinstance(doc.get("claims_held"), dict) else {}
    lost, limited = set(lost), set(limited)
    on = {}  # {fact: the claims it rests on, "<id>@<point>"} of the round's cards on one lost
    for row in held.values():
        if isinstance(row, dict) and str(row.get("claim")).partition("@")[0] in lost | limited:
            for fact in row.get("cards") or []:
                on.setdefault(fact, []).append(row["claim"])
    entries, out = cards_unsigned(st), set()
    for e in entries:
        rests = {signature_claim(x)[0] for x in e["claims"] + waiting_all(e)}
        if e.get(LIMITED) and e["round"] == sid and not rests & limited:
            e.pop(LIMITED)
            e.pop("doubt", None)
        if not rests & (lost | limited if e["round"] == sid else lost):
            continue
        if not rests & lost:
            e[LIMITED] = iso(today)
        else:
            e.pop(LIMITED, None)
        for k in ("signed", "found"):
            e.pop(k, None)
        e.setdefault("doubt", iso(today))
        if e["round"] == sid:
            out.add(e["fact"])
    known, new = {e["fact"] for e in entries}, []
    for c in doc.get("cards") or []:
        if c.get("fact") in on and c["fact"] not in out:
            out.add(c["fact"])
            if c["fact"] not in known:
                e = unsigned_entry(
                    c, {"claims": on[c["fact"]], "made": c.get("released")}, sid, True
                )
                if not {signature_claim(x)[0] for x in on[c["fact"]]} & lost:
                    e[LIMITED] = iso(today)
                new.append(dict(e, doubt=iso(today)))
    put_cards_unsigned(st, entries + new)
    if new and CARDS_TO_SIGN_KEY in st:  # each has its place in one of the lists
        st[CARDS_TO_SIGN_KEY] = [e for e in cards_to_sign(st) if e["fact"] not in out]
    return out


def cards_limited(st, facts):
    """How many of the cards `facts` are held back for what their round asked, not for their claim (#942)."""
    return len({e["fact"] for e in cards_unsigned(st) if e.get(LIMITED)} & set(facts))


def cards_lost_say(n, much=0):
    """What `close` prints as `cards_lost`: how many of the round's cards it held back (`n`), and one line:
    those whose claim is in doubt, and the `much` on a sound one that the round had asked too much of."""
    out = []
    if n - much:
        line = "%d card%s from this round %s held back: what %s is in doubt after what we settled."
        few = n - much == 1
        out.append(line % ((1, "", "is", "it says") if few else (n - much, "s", "are", "they say")))
    if much:
        line = (
            "%d card%s from this round %s held back until written anew: the fact stands, but the round asked for "
            "more than it supports."
        )
        out.append(line % ((1, "", "is") if much == 1 else (much, "s", "are")))
    return {"count": n, "line": " ".join(out)}


def marked_unsigned(st):
    """The facts of the cards whose UNSIGNED mark stands: released so, and not found signed."""
    return {e["fact"] for e in cards_unsigned(st) if not e.get("signed") and not e.get(PLAIN)}


def card_digest(card):
    """What names one card as written: its fact key and its texts, so that the plan's record of a
    card stands for no other text on the fact, and tells whoever reads the plan nothing of it."""
    text = "\n".join(str(card.get(k) or "") for k in ("fact", "cloze", "context"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def cards_gated(plan):
    """The digests of the plan's CARDS_GATED_KEY: none in a round not prepared ahead."""
    plan = plan if isinstance(plan, dict) else {}
    got = plan.get(CARDS_GATED_KEY) if plan.get("prepared") else None
    return set(got) if isinstance(got, dict) else set()


def keeps_mark(c, marked, gated):
    """Whether card `c` may not take the place of a card marked UNSIGNED (`marked`: their facts): it
    would (the same fact, or a card split from it) and the claims gate did not pass it as it is
    written (`gated`: the plan's record, cards_gated). Nothing in an evidence file counts here. A
    checker at the session reads a page and calls the card verified; that is no signature, and the
    physician may have rejected the very claim. A rewrite for any reason, an update and a card the
    learner asked for alike."""
    return bool({c.get("fact"), c.get("_replaces")} & set(marked)) and card_digest(c) not in gated


def forget_unsigned_cards(st, released):
    """A verified card on the fact of one marked UNSIGNED, or split from it, has taken its place in
    the deck (`keeps_mark` let it): nothing is left to settle."""
    new = {
        f
        for c in released or []
        if not c.get(CARD_UNSIGNED)
        for f in (c.get("fact"), c.get(CARD_REPLACES))
    }
    # one released unsigned by this very round (take_held) is the card itself (#840)
    own = {(c.get("fact"), c.get("session")) for c in released or []}
    entries = cards_unsigned(st)
    keep = [
        e
        for e in entries
        if e["fact"] not in new or e.get(PLAIN) and (e["fact"], e["round"]) in own
    ]
    if len(keep) != len(entries):
        put_cards_unsigned(st, keep)


def deck_signed(st):
    """The cards signed since they were released, as DECK_SIGNED_FILE lists them: per card its deck id,
    the round that released it and the day of the signature. The deck takes the UNSIGNED mark off
    one that has it."""
    return [
        {"id": deck_card_id(e["fact"]), "session": e["round"], "signed": e["signed"]}
        for e in cards_unsigned(st) + cards_to_sign(st)
        if e.get("signed")
    ]


def _found_lately(e, today):
    said = parse_date(e.get("found"))
    return bool(said and today) and (today - said).days <= SIGNED_SENT_DAYS


def note_deck_signed(st, summary, today=None):
    """`close --deck`: the entries whose mark the deck has taken off leave the ledger: signed, their
    round merged, and their fact no longer in the summary's `unsigned`."""
    left, merged = summary.get("unsigned"), summary.get("merged")
    if not isinstance(left, list) or not isinstance(merged, list):
        return
    entries = cards_unsigned(st)
    keep = [
        e
        for e in entries
        if not e.get("signed")
        or e["fact"] in left
        or e["round"] not in merged
        or (e.get(PLAIN) and _found_lately(e, today))  # the page has no list of these to tell by
    ]
    if len(keep) != len(entries):
        put_cards_unsigned(st, keep)
        now = set(sent_suspensions(deck_signed(st)))
        st["deck"]["signed_sent"] = [x for x in st["deck"].get("signed_sent") or [] if x in now]


def waiting_at_save(st, sid, today, cards, waiting, made=None, unsigned=False, plain=False):
    """`save` (#711): the round's cards that wait for a signature (`waiting`) go into the ledger,
    and the earlier rounds' cards found signed since are released with the round's (`cards`, as
    `release_cards` returned it, or None); with flashcards off none is released and they keep
    waiting. With `unsigned` (the owner's setting, #756) those that lack only the signature of a
    dose or threshold are released marked UNSIGNED (`unsigned` in the counts, taken out of
    `waiting`); with `plain` (#840) without the mark. Returns the round's cards and counts,
    `released` with them and `signed` their number when any."""
    if not unsigned and not plain:
        unrelease_unsigned_cards(st, sid)
    note_waiting_cards(st, sid, waiting, today, made, unsigned or plain)
    if caps_off(card_caps(st)):
        return cards
    have = [c["fact"] for c in (cards or ([],))[0]]
    take_held(st, sid, (cards or ([],))[0])
    signed = release_signed_cards(st, sid, today, have)
    marked = []
    if unsigned or plain:
        done = have + [c["fact"] for c in signed]
        marked = release_unsigned_cards(st, sid, today, done, plain=not unsigned)
    if not signed and not marked:
        return cards
    released, counts = cards or ([], {"released": 0, "sealed": 0, "dropped": 0, "unchecked": 0})
    counts = dict(counts, released=counts["released"] + len(signed) + len(marked))
    if signed:
        counts["signed"] = len(signed)
    if marked:
        counts["unsigned"] = len(marked)
        own = {c["fact"] for c in waiting or []}
        left = counts.get("waiting", 0) - sum(1 for c in marked if c["fact"] in own)
        counts.pop("waiting", None)
        if left > 0:
            counts["waiting"] = left
    return released + signed + marked, counts


# ---------------------------------------------------------------- the deck (#104, ADR 0017)
#
# Where a page-store learner's cards live is `layout.deck_home` (ADR 0042). At home "page" the main
# page schedules them and keeps them and every review in its database: a round's card files join the
# publish set as cards/..., one publish with the store, and no second page is made or written. At
# home "own" they still live in a standalone artifact, CME Flashcards (templates/deck.html), made
# before page 6.0.0, whose files go to `W/deck/` for a publish of their own, until
# `settings --deck-home page` says that they have been moved. All else is the same for both.
#
# The page schedules the cards with FSRS and keeps every review in its database. Claude reads of it
# only the small summary the page writes (`deck/summary`: counts, no card text), at a save or a
# close and never at `start`: it comes in with `--deck`, and the due count it gives is kept in the
# ledger (`deck`) for the page. The files are `cards/index.json` and `cards/<id>.json`; the page
# adds a card it does not hold yet, keyed on its id (from the fact key), so a close run again, or
# a file read twice, adds nothing. A folder or carried store has no deck: the Anki file only.

DECK_TITLE = "CME Flashcards"
DECK_DIR = "deck"  # in the work folder: what close writes for the deck artifact
DECK_SIGNED_FILE = "cards/signed.json"  # the cards whose UNSIGNED mark goes (#756)
DECK_TEMPLATE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates", "deck.html"
)
DECK_SCHEMA = 1
DECK_VERSION = "1.7.4"  # templates/deck.html carries <meta name="cme-deck-version" content="1.7.4">
DECK_VERSION_RE = re.compile(r'<meta\s+name="cme-deck-version"\s+content="([0-9.]+)"')
DECK_NEW_PER_DAY = 15  # the deck page's default (DeckCore.DEFAULTS; tests/test_deck.py compares)
DECK_SESSIONS_KEPT = (
    60  # round files the deck's index lists (a deck not opened for longer misses the oldest)
)
DECK_URL_RE = re.compile(r"^https://[^\s<>\"']+$")
DECK_AT_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}(?:\.[0-9]+)?Z$")


def deck_card_id(fact):
    """A card's id in the deck, from its fact key: the same as its Anki GUID, so one fact is one
    card in both (`cme-` and 16 hex digits)."""
    return "cme-" + hashlib.sha1(str(fact).encode("utf-8")).hexdigest()[:16]


def deck_page():
    """The deck page as the close publishes it: the template with the Anki header filled in."""
    text = read_text(DECK_TEMPLATE)
    if text.count(ANKI_SLOT) != 1:
        die("templates/deck.html: no single %s to fill" % ANKI_SLOT)
    return text.replace(ANKI_SLOT, json.dumps(ANKI_HEADER))


def deck_page_current(summary):
    """Whether the learner's deck page is this skill's or newer, by the version its summary reports
    (the page writes it, deck 1.1.0 on): as the main page's upgrade (page_upgrade), the page is
    republished only when the skill's is newer. No summary, or none with a version (a deck just
    made, never opened, or older than 1.1.0): not known to be current."""
    v = summary.get("version") if isinstance(summary, dict) else None
    return isinstance(v, str) and version_tuple(v) >= version_tuple(DECK_VERSION)


def deck_card(c):
    """A released card (CARD_SHAPE) as the deck's round file carries it: its id first. A card from
    past rounds (#110) also carries `backfill`, which queues it behind the rounds' new cards, a
    visual card its verified figure (CARD_FIGURE, #206), and a card split from a statement the
    statement's key (CARD_REPLACES, #664)."""
    out = dict({"id": deck_card_id(c.get("fact"))}, **{k: c.get(k) for k in CARD_SHAPE})
    if c.get("backfill"):
        out["backfill"] = True
    if isinstance(c.get(CARD_FIGURE), dict):  # #206: shown on the card's back only
        out[CARD_FIGURE] = dict(c[CARD_FIGURE])
    if c.get(CARD_UNSIGNED):  # #756: its cloze opens with UNSIGNED_MARK
        out[CARD_UNSIGNED] = True
    if CARD_SIGNED in c:  # ADR 0042: {"on": day} or false; none when its claims are not known
        out[CARD_SIGNED] = c[CARD_SIGNED]
    if isinstance(c.get(CARD_REPLACES), str) and c[CARD_REPLACES]:  # #664: a statement split
        out[CARD_REPLACES] = c[CARD_REPLACES]
    if c.get(CARD_AGAIN) is True:  # #758: only in place of a deleted card
        out[CARD_AGAIN] = True
    if isinstance(c.get(CARD_CLAIMS), list) and c[CARD_CLAIMS]:  # #757: the owner's deck only
        out[CARD_CLAIMS] = c[CARD_CLAIMS]
        out.update({k: c.get(k) for k in (CARD_CLAIMS_READ, CARD_CLAIMS_BANK)})
    return out


def deck_due(summary, today, sid=None, added=0):
    """About how many cards are due on `today` (the snapshot the main page shows): the reviews
    due by then from the deck page's summary (`due_from`, `due_cum`: cumulative counts per day),
    plus new cards up to the day's allowance, with this round's `added` cards while the summary
    does not count them yet (`merged` lacks `sid`); `sid` may instead be {round: cards added} for
    several rounds sent at once. No summary (a deck just made): the new cards alone. A page that
    says what waits on each coming day (`queue_ahead`: {from, n: [that day, the next, …]}, one card
    of a group a day, #664) is taken at its word for the days it names; only the cards it does not
    count yet are added."""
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
    ahead = summary.get("queue_ahead") if isinstance(summary.get("queue_ahead"), dict) else {}
    first, days = parse_date(ahead.get("from") or ""), ahead.get("n")
    at = (today - first).days if first else -1
    if isinstance(days, list) and 0 <= at < len(days) and num(days[at], -1) >= 0:
        counted = min(num(summary.get("new")), allowance)
        return num(days[at]) + min(fresh, allowance) - counted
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
    if d.get("signing") is not None and not (
        isinstance(d["signing"], str) and DECK_AT_RE.match(d["signing"])
    ):
        die(
            "--deck: signing is the time written into deck/signing as `since` (references/signing_setup.md)"
        )
    summary = d.get("summary")  # the main page's own database holds it at home "page"
    return {
        "url": url.strip() if url else None,
        "summary": summary if isinstance(summary, dict) else None,
        "signing": d.get("signing"),
    }


def deck_nothing_sent(st):
    """What a step prints as `deck` when it read the summary and had nothing to send."""
    if deck_home(st) == "page":
        return {"home": "page", "files": []}
    return {"home": "own", "title": DECK_TITLE, "url": deck_ledger(st).get("url"), "files": []}


def deck_id(url):
    """The id in a deck's link, whatever stands after it (a slash, a query, a title): its UUID, else
    what follows `artifact`."""
    path = urlsplit(url or "").path
    found = re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", path, re.I)
    if found:
        return found.group(0).lower()
    parts = [""] + path.strip("/").split("/")
    return next((b for a, b in zip(parts, parts[1:]) if a in ("artifact", "artifacts")), parts[-1])


def deck_ledger(st):
    """The ledger's `deck`, normalised: {url, sessions: the rounds sent, owed: rounds with released
    cards not sent yet, due, as_of}."""
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}

    def ids(v):
        return [x for x in v or [] if isinstance(x, str)]

    out = {
        "url": led.get("url"),
        "sessions": ids(led.get("sessions")),
        "owed": ids(led.get("owed")),
        "due": led.get("due"),
        "as_of": led.get("as_of"),
    }
    if led.get("home") in DECK_HOMES:
        out["home"] = led["home"]
    out.update({k: led[k] for k in DECK_FEEDBACK_KEYS if k in led})  # #106
    if ids(
        led.get("suspended")
    ):  # #108: the suspensions last sent (`<id>@<round>`), see deck_suspend_owed
        out["suspended"] = ids(led.get("suspended"))
    return out


def deck_there(st):
    """Whether there is a deck to send a list to: the main page, or a deck page with a known link."""
    return deck_home(st) == "page" or bool(deck_ledger(st)["url"])


def set_deck_home(st, home, url, today):
    """`settings --deck-home`: the cards have been moved to the main page ("page"), or go back to
    the deck page they came from ("own", its link `url` or the one kept at the move). What was sent
    to the old home only as a list (set aside, signed, replies) is owed again to the new one, and
    signing is set up afresh there (signing_setup.md). Returns what the command prints of it."""
    was = deck_home(st)
    led = deck_ledger(st)
    kept = st.get(CARDS_ON_PAGE) if isinstance(st.get(CARDS_ON_PAGE), dict) else {}
    if url is not None and not DECK_URL_RE.match(url):
        die("--deck-url must be the deck page's https link")
    if home == "page":
        if url:
            die("--deck-url goes with --deck-home own")
        if led["url"] or not kept:
            kept = {
                "on": iso(today),
                "url": led["url"],
                "signing": led.get("signing"),
                "sent": list(led["sessions"]),
            }
        st[CARDS_ON_PAGE] = kept
        led["url"] = None
    else:
        url = url or kept.get("url") or led["url"]
        if not url:
            die("--deck-home own needs --deck-url: no deck page is known")
        led["url"] = url
        st.pop(CARDS_ON_PAGE, None)
    if was != home:
        for k in ("suspended", "signed_sent", "replies_sent", "signing", "signing_was"):
            led.pop(k, None)
        if home == "own" and kept.get("signing"):
            led["signing"] = kept["signing"]
    led["home"] = home
    st["deck"] = led
    return {"was": was, "home": home, "url": led["url"], "owed": len(led["owed"])}


def signing_index(st, led):
    """cards/index.json's text: the round files and, once the page is set up for it, signing."""
    index = {"schema": DECK_SCHEMA, "sessions": led["sessions"]}
    if deck_signing(st) and led.get("signing"):
        index["signing"] = led["signing"]  # #757: without it the page shows no signing controls
        used = claims_in_use(st) if signing_here(st) else []
        index.update(signing_for_page(st, cards_to_free(st), used))  # #841, #842
    return json.dumps(index, ensure_ascii=False, indent=1) + "\n"


def signing_time(since):
    """`--signing`: the time the session wrote into deck/signing. Dies on anything else."""
    if not (isinstance(since, str) and DECK_AT_RE.match(since)):
        die(
            "--signing is the time written into deck/signing as `since` (references/signing_setup.md), "
            "or `refused`"
        )
    return since


def set_signing(work, st, since=None):
    """The Signing view of the learner's own page, on or off as `claims_signing` says, before there
    is a card and between rounds too (#842): cards/index.json into the publish set, which is what opens
    or shuts it. `since`: the page has just been set up (signing_setup.md). Whether signing is on."""
    if deck_home(st) != "page":
        return False
    led = deck_ledger(st)
    if since:
        led.update(home="page", signing=since)
        led.pop("signing_was", None)
        if isinstance(st.get(CARDS_ON_PAGE), dict):
            st[CARDS_ON_PAGE]["page_signing"] = since
    if not led.get("signing"):
        return False
    publish_text(work, "cards/index.json", signing_index(st, led))
    text, asked = signing_waits_doc(st, cards_to_free(st), claims_in_use(st))
    if text and (asked or led.get(SIGNING_WAITS_SENT)):  # an empty list too, once it had one
        publish_text(work, SIGNING_WAITS_FILE, text)
        led[SIGNING_WAITS_SENT] = asked
    st["deck"] = led
    return own_signing(st)


def refresh_signing(work, st):
    """After a preparation has read the bank: the lists the Signing view shows, when they changed (#842).
    Whether they did."""
    asked = signing_waits_doc(st, cards_to_free(st), claims_in_use(st))[1]
    led = deck_ledger(st)
    if not signing_here(st) or not led.get("signing") or asked == led.get(SIGNING_WAITS_SENT):
        return False
    return set_signing(work, st) or deck_home(st) == "page"


def signing_lost(st):
    """The page's own word (`deck/signing`) is not the time the ledger holds, as after a publish that
    was refused: signing is to be set up again (#842)."""
    led = deck_ledger(st)
    if own_signing(st) and deck_home(st) == "page" and led.get("signing"):
        led["signing_was"] = led.pop("signing")
        st["deck"] = led
        if isinstance(st.get(CARDS_ON_PAGE), dict):
            st[CARDS_ON_PAGE].pop("page_signing", None)


def signing_lacks(st):
    """Whether signing is turned on for the learner's own page and the page not set up for it yet."""
    return own_signing(st) and deck_home(st) == "page" and not deck_ledger(st).get("signing")


def deck_owe(st, sid):
    """`save`, page store: round `sid` released cards; they are owed to the deck until a close sends
    them. A round whose close never runs (its reflection skipped) is sent by a later close."""
    led = deck_ledger(st)
    if sid not in led["sessions"] and sid not in led["owed"]:
        led["owed"].append(sid)
    st["deck"] = led


def round_of_file(fid):
    """The round whose session document holds the cards of the deck's round file `fid`: `S0007` for
    `S0007` and for the later files of cards asked for (`S0007-rq`, `-rq2`); None for another file."""
    m = re.match(r"(S\d+)(?:-rq\d*)?\Z", str(fid))
    return m.group(1) if m else None


def deck_owed(st, sid):
    """The earlier rounds (not `sid`) whose cards have not reached the deck."""
    if not isinstance(st.get("deck"), dict):
        return []
    rounds = dict.fromkeys(round_of_file(x) or x for x in deck_ledger(st)["owed"])
    return [x for x in rounds if x != sid]


def deck_parts(info, sid, cards, by):
    """The round files the job has written for round `sid`, in order, with the one that its `cards`
    need now (#767): [{"round", "id", "facts", "by"}] (`by`: the step that sends it, `save` or
    `close`; a save with the deck sends them all). The deck
    page reads each file once, so a card added after the round's own file went (`<sid>`) goes in
    the next file: `<sid>-rq`, `<sid>-rq2`, and so on. The job keeps the list as `deck_files`."""
    parts = [
        dict(p, by="save") if by == "save" else p
        for p in info.get("deck_files") or []
        if p.get("round") == sid
    ]
    facts = [c.get("fact") for c in cards]
    if not parts and info.get("deck_sent") == sid:  # a job whose save kept no list: all it had
        parts = [{"round": sid, "id": sid, "facts": facts, "by": "save"}]
    sent = {f for p in parts for f in p["facts"]}
    new = [f for f in facts if f not in sent]
    if new or not parts:
        n = len(parts)
        fid = REQUESTED_ID % (sid, n if n > 1 else "") if parts else sid
        parts.append({"round": sid, "id": fid, "facts": new, "by": by})
    return parts


def deck_parts_cards(parts, sid, cards, by):
    """What the step `by` writes of `parts`, all of it again when it is run again: (the cards of the
    round's own file, [(file id, its cards)] of the later ones)."""
    got = [
        (p["id"], [c for c in cards if c.get("fact") in p["facts"]]) for p in parts if p["by"] == by
    ]
    return dict(got).get(sid) or [], [(i, c) for i, c in got if i != sid and c]


def write_deck(work, info, st, sid, cards, deck, today, late=(), again=()):
    """The cards for the deck: files in `W/deck/` (the deck page when the deck's is not current,
    deck_page_current; the index of round files, a file per round sent) and the ledger's `deck`
    (its link, the rounds sent, the due snapshot). It sends this round's cards and those of earlier
    rounds still owed (a close that never ran) whose session document this job has (`store_file`);
    one it does not have stays owed and is named in `owed`. Run again for the same round, it writes
    the same files and lists each round once. None when there is nothing to send and no deck to
    refresh. `late`: this round's later files (deck_parts), written with them. `again`:
    [(file id, cards)] the save has sent already, written whenever anything else is, in case its
    publish failed (a deck that has read a file skips it)."""
    led, own = deck_ledger(st), deck_home(st) == "own"
    if not own:  # every round's cards stay with the main page from now on
        led["home"] = "page"
        led["url"] = None
    known = deck_there(st)
    rounds, still = [], []
    suspended = deck_suspensions(st)  # #108: sent whenever the deck gets files, and when it changed
    moved = sent_suspensions(suspended) != led.get("suspended", []) and bool(known or cards or late)
    rewritten = deck_rewrites_sent(st)  # the cards that stay aside until the deck has their rewrite
    signed = deck_signed(st)  # #756: the marks that go, sent until the deck has taken them off
    unmarked = sent_suspensions(signed) != (led.get("signed_sent") or []) and known
    replies = deck_replies(st)  # answers to the learner's suggestions, until the deck applies them
    replied = bool(replies) and sent_replies(replies) != (led.get("replies_sent") or []) and known
    # #841: the claims that cards wait for, wherever the bank lies, for the Signing view
    waits, waits_sum = signing_waits_doc(st, cards_to_free(st), claims_in_use(st))
    asked = waits is not None and waits_sum != led.get(SIGNING_WAITS_SENT)
    asked = asked and known and bool(led.get("signing"))
    # signing just set up on the page (signing_setup.md) after the save sent the cards: without its time in
    # the index the page offers no signing (#842)
    since = deck.get("signing") if deck and own_signing(st) else None
    asked = asked or bool(known and since and since != led.get("signing"))
    if cards:
        rounds.append((sid, cards))
    rounds.extend(late)
    for o in led["owed"]:
        if o == sid:
            continue
        path = store_file(work, info, session_path(round_of_file(o) or o))
        if not path:
            still.append(o)
            continue
        got = load_json(path).get("cards")
        if isinstance(got, list) and o != round_of_file(
            o
        ):  # a later file: the cards asked for alone
            got = [c for c in got if isinstance(c, dict) and c.get("requested")]
        if isinstance(got, list) and got:
            rounds.append((o, got))
    if (
        not rounds
        and not moved
        and not unmarked
        and not replied
        and not asked
        and (deck is None or not isinstance(st.get("deck"), dict))
    ):
        if isinstance(
            st.get("deck"), dict
        ):  # nothing to send: an owed round without cards is dropped
            st["deck"] = dict(led, owed=still)
        return None
    if rounds or moved or replied:
        rounds = list(again) + rounds
    for o, _ in rounds:
        if o not in led["sessions"]:
            led["sessions"].append(o)
    led["sessions"] = led["sessions"][-DECK_SESSIONS_KEPT:]
    led["owed"] = still
    if rounds and not own:
        st.setdefault(CARDS_ON_PAGE, {"on": iso(today), "url": None, "signing": None})
    if own and deck and deck.get("url"):
        if deck_id(deck["url"]) != deck_id(led["url"]):
            was = led.pop("signing", None)  # another deck, or a link not known for the same one
            if was:
                led["signing_was"] = (
                    was  # so that a set-up of ours is known again (signing_setup.md)
                )
        led["url"] = deck["url"]
    if deck and deck.get("signing") and deck_signing(st):
        led["signing"] = deck["signing"]
        led.pop("signing_was", None)
    # no summary read, with the cards on the main page: the count read last stands
    if deck is not None and (own or deck.get("summary") or not led["as_of"]):
        led["due"] = deck_due(deck.get("summary"), today, {o: len(c) for o, c in rounds})
        led["as_of"] = iso(today)
    if not own and isinstance(st.get(CARDS_ON_PAGE), dict):  # ledger.reclaim_cards goes by it
        st[CARDS_ON_PAGE].update(sent=list(led["sessions"]), page_signing=led.get("signing"))
    st["deck"] = led
    files = []
    if rounds or moved or unmarked or replied or asked:
        root = os.path.join(work, DECK_DIR)
        os.makedirs(os.path.join(root, "cards"), exist_ok=True) if own else None

        def put(rel, text):
            if not own:  # in the publish set, one publish with the store: not in `files` again
                publish_text(work, rel, text)
                return
            path = os.path.abspath(os.path.join(root, rel))
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            files.append({"path": path, "as": rel})

        # #137: a deck page already current is left alone
        if own and not deck_page_current((deck or {}).get("summary")):
            put("index.html", deck_page())
        if signing_here(st) and led.get("signing") and (waits_sum or asked):
            put(SIGNING_WAITS_FILE, waits)  # an empty list too, once it had one
            led[SIGNING_WAITS_SENT] = waits_sum
        put("cards/index.json", signing_index(st, led))
        for o, c in rounds:
            sent = [deck_card(x) for x in c]
            for x in sent if own else []:  # the old deck page shows no `signed`: its source says it
                if x.get(CARD_SIGNED) is False and not x.get(CARD_UNSIGNED):
                    x["source"] = "%s%s" % (x.get("source") or "", signed_words(x))
            put(
                "cards/%s.json" % o,
                json.dumps(
                    {"schema": DECK_SCHEMA, "session": o, "cards": sent},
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
        if signed or unmarked:
            put(
                DECK_SIGNED_FILE,
                json.dumps({"schema": DECK_SCHEMA, "cards": signed}, ensure_ascii=False, indent=1)
                + "\n",
            )
            led["signed_sent"] = sent_suspensions(signed)
        if suspended or moved:  # the list in force; never written for a deck that never had one
            put(
                DECK_SUSPENDED_FILE,
                json.dumps(
                    dict(
                        {"schema": DECK_SCHEMA, "cards": suspended},
                        **({"rewritten": rewritten} if rewritten else {}),
                    ),
                    ensure_ascii=False,
                    indent=1,
                )
                + "\n",
            )
        led.pop("suspended", None)
        if suspended:
            led["suspended"] = sent_suspensions(suspended)
    out = {
        "home": "own" if own else "page",
        **({"title": DECK_TITLE, "url": led["url"], "create": not led["url"]} if own else {}),
        "cards": sum(len(c) for _, c in rounds),
        "due": led["due"],
        "as_of": led["as_of"],
        "files": files,
    }
    if len(rounds) > 1 or rounds and rounds[0][0] != sid:
        out["rounds"] = [o for o, _ in rounds]
    if still:
        out["owed"] = list(dict.fromkeys(round_of_file(o) or o for o in still))
    shown = sum(
        1 for x in suspended if x["fact"] not in deck_deleted(st)
    )  # #758: not a deleted one
    if moved or shown:
        out["suspended"] = shown
    if replies:
        out["replies"] = len(replies)
    if signed:
        out["signed"] = len(signed)
    # old entries are in the way: only the learner's word goes on from there (#905)
    stopped = own_signing(st) and signing_blocked(st)
    if deck_signing(st) and not led.get("signing") and not stopped:
        out["signing"] = "not set up: references/signing_setup.md, then pass `signing` in --deck"
        if led.get("signing_was"):
            out["signing"] += "; a `since` of %s is ours" % led["signing_was"]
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
#   - with config.spacing.card_pullback_days above 0 (#197), a struggling card also PULLS ITS TOPIC
#     BACK: the topic's due date comes that many days sooner, never sooner than min_return_days
#     from the close and never later than it was; once per card per struggle (again only after
#     STRUGGLING_LAPSES lapses more, or once a rewrite restarted it), one pull per topic a close.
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
    "pulled",  # #197
    "flagged",  # the ledger's `deck`, beside #104's
    "suggested",
    "suggest_done",
    "suggest_replies",
    "replies_sent",  # the learner's suggestions
    "deleted",  # #758
    "signing",  # #757: since when only the owner can write a signature in his deck
    SIGNING_WAITS_SENT,  # #841
    "signing_was",  # that of the deck known before by another link
    "claims_moved",
    "signed_sent",  # #756
    "resent",  # the rounds owed again because the deck never got their file (deck_lost)
)
DECK_SUGGESTION_MAX = 300  # characters of one suggestion, as the deck page caps it
SUGGESTED = "suggested"  # a cards_rewrite entry only the learner's suggestion brought
DECK_LIST_MAX = 200
FLAGGED, SOURCE_CHANGED = "flagged", "source_changed"
CLAIM_DOUBT = "claim_doubt"  # a card marked UNSIGNED whose claim was found wrong or changed (#756)
SUSPEND_REASONS = (FLAGGED, SOURCE_CHANGED, CLAIM_DOUBT)  # a suspended card's `suspended`


def deck_fact_list(raw, need=()):
    """The entries of a summary list (`lapsed`, `suspended`) that name a fact key in form."""
    out = []
    for e in raw if isinstance(raw, list) else []:
        if (
            isinstance(e, dict)
            and isinstance(e.get("fact"), str)
            and CARD_KEY_RE.match(e["fact"])
            and all(e.get(k) is not None for k in need)
        ):
            out.append(e)
    return out[:DECK_LIST_MAX]


# Deleted cards (#758): the learner deletes any card on the deck page, which keeps it out of review
# and out of reach of every round's file until it is brought back there. The summary names the
# deleted cards by fact key (`deleted`), and says when no old statement is left (`no_statements`)
# in place of naming those; the close keeps the keys in the ledger (`deck.deleted`, replaced from
# each summary, so a card brought back leaves it). From it: the fact is not written, rewritten or
# released again, unless the learner asks for the card in a round (`requested`).
DECK_DELETED_MAX = 1000


def deck_deleted(st):
    """The fact keys of the cards the learner deleted, as of the last close that read the deck."""
    led = st.get("deck") if isinstance(st, dict) and isinstance(st.get("deck"), dict) else {}
    got = led.get("deleted")
    return {f for f in got if isinstance(f, str)} if isinstance(got, list) else set()


def note_deck_deleted(st, summary):
    note_deck_claims(st, summary)  # #757: read at the same moments, for the same reason
    _note_deleted(st, summary)


def _note_deleted(st, summary):
    """`--deck`: the summary's deleted cards into the ledger's `deck.deleted`, before the job's
    cards are released (`save`, `close`, `finish-prepare`), so that none goes out on a card deleted
    since. No summary, one without the list (a deck page older than 1.5.0) or no deck in the
    ledger: nothing changes."""
    raw = summary.get("deleted") if isinstance(summary, dict) else None
    if not isinstance(raw, list) or not isinstance(st.get("deck"), dict):
        return
    facts = {f for f in raw[:DECK_DELETED_MAX] if isinstance(f, str) and CARD_KEY_RE.match(f)}
    if summary.get("no_statements") is True:
        facts |= {f for f in card_fact_index(st) if STATEMENT_KEY_RE.match(f)}
    if facts:
        st["deck"]["deleted"] = sorted(facts)
    else:
        st["deck"].pop("deleted", None)


def is_deleted_card(c, deleted):
    """Whether a kit's card would bring back one the learner deleted: its fact, or the statement it
    was split from. Never a card they asked for in the round."""
    return not c.get("requested") and (c.get("fact") in deleted or c.get("_replaces") in deleted)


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


def _pull_topic(st, tid):
    """(topic, due) of a topic a struggling card may pull back: tested (with a due date), still in
    the blueprint and not stopped by the learner; else (None, None)."""
    t = st["topics"].get(tid) if isinstance(tid, str) else None
    due = parse_date(t.get("due")) if t else None
    bpt = bp_topics(st)
    if due is None or (tid in bpt and tid not in bp_live_topics(st)) or t.get("stopped"):
        return None, None
    return t, due


def deck_pulls_held(st):
    """{topic: the date a struggling card pulled it to} for every pull still holding (#197): the
    pull-back on, and the topic not tested since (its `attempts` as they were at the pull)."""
    if spacing_policy(st).card_pullback_days <= 0 or not isinstance(st.get("deck"), dict):
        return {}
    held = {}
    for e in (st["deck"].get("pulled") or {}).values():
        date = parse_date(e.get("due")) if isinstance(e, dict) else None
        t, _ = _pull_topic(st, e.get("topic")) if date else (None, None)
        if t is not None and t.get("attempts") == e.get("attempts"):
            held[e["topic"]] = min(date, held.get(e["topic"], date))
    return held


def deck_hold_pulls(st):
    """Put back the date of every pull still holding (#197) where the topic's due date is later:
    the reflection sets the dates of the round's topics afresh, and a `save --deck` (or a close
    run again) pulled before it. Never a further pull: the recorded date, nothing sooner.
    Returns the topics moved: {topic: {topic, was, due}}."""
    moved = {}
    for tid, date in deck_pulls_held(st).items():
        t, due = _pull_topic(st, tid)
        if date < due:
            t["due"] = iso(date)
            moved[tid] = {"topic": tid, "was": iso(due), "due": iso(date)}
    return moved


def deck_struggling_pullback(st, cards, today):
    """Struggling cards pull their topic back (issue #197; config.spacing.card_pullback_days, 0:
    off): the due date of a struggling card's topic comes card_pullback_days sooner, never sooner
    than min_return_days from today and never later than it was. Only a topic tested (with a due
    date), still in the blueprint and not stopped by the learner. A card's struggle is answered
    once (the ledger's `deck.pulled`, by fact key: {lapses, topic, date}, and the card that moved
    its topic also `due`, the date set, and `attempts`, the topic's attempts then): again only after
    STRUGGLING_LAPSES lapses more, or when its lapses fell (a rewrite restarted it); a struggle
    seen while the topic is due within the floor anyway is answered by that return. One pull per
    topic a close. A pull holds until the topic is tested again (deck_hold_pulls: `close` puts it
    back after the reflection, with or without the deck's summary), and the plan's nearness delay
    (#198) leaves a topic whose pull holds alone. Returns the topics moved: [{topic, was, due}]."""
    policy = spacing_policy(st)
    if policy.card_pullback_days <= 0:
        return []
    led = st["deck"]
    seen = dict(led.get("pulled") or {})
    moved = deck_hold_pulls(st)  # a pull holds while its topic was not tested since

    def move(tid, t, due, new):
        if new < due:
            t["due"] = iso(new)
            moved.setdefault(tid, {"topic": tid, "was": iso(due)})["due"] = iso(new)
            return True
        return False

    floor = today + dt.timedelta(days=policy.min_return_days)
    done = set()
    for c in cards:
        was = seen.get(c["fact"]) if isinstance(seen.get(c["fact"]), dict) else None
        before = int(was.get("lapses") or 0) if was else None
        if before is not None and before <= c["lapses"] < before + STRUGGLING_LAPSES:
            continue  # this struggle was answered already
        tid = c.get("topic")
        t, due = _pull_topic(st, tid)
        if t is None:
            continue
        entry = seen[c["fact"]] = {"lapses": c["lapses"], "topic": tid, "date": iso(today)}
        if tid in done:
            continue  # one pull per topic a close
        done.add(tid)
        new = max(floor, due - dt.timedelta(days=policy.card_pullback_days))
        if move(tid, t, due, new):
            entry.update(due=iso(new), attempts=t.get("attempts"))
    led["pulled"] = seen
    return list(moved.values())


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


def deck_lost(led, merged):
    """The round files the deck was sent and never got (a publish that failed): the deck reads the
    files in the order of its index, so one it has not read (`merged`) between two it has was not
    there. One after the last read is only not read yet, and a deck made anew has read none of the
    rounds before its first."""
    read = [i for i, x in enumerate(led.get("sessions") or []) if x in merged]
    if not read:
        return set()
    return {x for x in led["sessions"][read[0] : read[-1]] if x not in merged}


def deck_feedback(st, summary, today, sid=None):
    """`close --deck` with the deck's summary (page store, a deck in the ledger): struggling cards
    become candidate gaps (and, with card_pullback_days, pull their topic back, #197), suspended
    cards go on the list to rewrite (less those whose rewrite was sent and not yet merged by the
    deck page), and the snapshot for the main page is kept
    (`deck.review`). Prints counts only. None without a summary."""
    if not isinstance(summary, dict) or not isinstance(st.get("deck"), dict):
        return None
    led = st["deck"]
    merged = set(x for x in summary.get("merged") or [] if isinstance(x, str))
    sent = led.get("rewrite_sent") or {}
    rewritten = {f: r for f, r in sent.items() if r not in merged}
    for f in set(sent) - set(rewritten):  # rewritten, so new again: its struggles start over too
        for k in ("struggled", "pulled"):
            if isinstance(led.get(k), dict):
                led[k].pop(f, None)
    suspended = deck_fact_list(summary.get("suspended"))
    # a round's cards the deck never got are owed again, once, those asked for since its own file
    # went (`-rq`) too; a rewrite sent on its own (no session document holds it) is asked for again
    on_page = st[CARDS_ON_PAGE] if isinstance(st.get(CARDS_ON_PAGE), dict) else {}
    lost = deck_lost(led, merged) | set(on_page.get("lost") or [])
    again = [x for x in sorted(lost) if round_of_file(x) and x not in (led.get("resent") or [])]
    if again:
        led["owed"] = list(dict.fromkeys(list(led.get("owed") or []) + again))
        led["resent"] = (list(led.get("resent") or []) + again)[-DECK_SESSIONS_KEPT:]
    gone = {f for f, r in rewritten.items() if r in lost and not round_of_file(r)}
    aside = {e["fact"] for e in suspended}
    rewritten = {f: r for f, r in rewritten.items() if f not in gone or f in aside}
    for f in gone:
        if isinstance(led.get("suggest_done"), dict):
            led["suggest_done"].pop(f, None)
    flagged_new = deck_flagged_since(led, suspended, rewritten, sid)
    note_deck_deleted(st, summary)
    note_deck_signed(st, summary, today)
    led["rewrite_sent"] = rewritten
    if on_page.get("lost"):  # a rewrite written again, or dropped, leaves the list
        on_page["lost"] = [x for x in on_page["lost"] if x in rewritten.values()]
    # the deck's own suspensions (a flag) from the summary; one set aside for a changed source stays
    # as the check records put it (#108: they also know when a later check lifted it)
    changed = [
        e
        for e in led.get("rewrite") or []
        if isinstance(e, dict) and e.get("reason") == SOURCE_CHANGED
    ]
    have = {e.get("fact") for e in changed}
    led["rewrite"] = changed + [
        dict(
            {
                "fact": e["fact"],
                "reason": FLAGGED,
                "tags": [str(t)[:40] for t in e.get("tags") or [] if isinstance(t, str)][:4],
            },
            **({"lost": rewritten[e["fact"]]} if e["fact"] in gone else {}),
        )
        for e in suspended
        if (
            e["fact"] in gone
            or e["fact"] not in rewritten
            and e.get("reason") not in (SOURCE_CHANGED, CLAIM_DOUBT)
        )
        and e["fact"] not in have
    ]
    on_its_way = {f: r for f, r in rewritten.items() if f not in gone}
    suggested = deck_suggestions(led, summary, on_its_way)
    struggling = deck_struggling(summary)
    opened = deck_struggling_gaps(st, struggling, today)
    pulled = deck_struggling_pullback(st, struggling, today)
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
        "topics_pulled": len(pulled),
        "to_rewrite": sum(1 for e in led["rewrite"] if e.get("fact") not in deck_deleted(st)),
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
        if f in have or f in done or not isinstance(v, dict) or not CARD_KEY_RE.match(f):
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


LIMITED_HOW = (
    "its claims hold, but a dispute showed that the round asked for more than they support: write it from them "
    "and from what limits them (`limited_by` in claims_plan.json, or `claims-search --demand`), as what the claim "
    "says and never as something always to be done"
)


def waiting_ids(e):
    return [signature_claim(x)[0] for x in waiting_all(e)]


def cards_rewrite(st, moved=None, recs=None, cap=CARDS_REWRITE_MAX, gated=True):
    """The plan's `cards_rewrite`: the suspended cards the author rewrites in this round (at most
    CARDS_REWRITE_MAX; [] for none), each an update of its fact key. First those set aside for a
    changed source (#108: `deck.rewrite`'s `source_changed` entries, and `moved`, what the records read by
    `prepare` say moved on since, the oldest round first), with the tag the card cited and the one
    cited now, what the record says, topic and tags; then those flagged wrong on the deck page
    (#106: `deck.rewrite`, less the rewrites sent and not yet merged), with their tags. A plan not
    prepared claims first (`gated` false) names no card marked UNSIGNED (#756): its rewrite would
    not be released (keeps_mark), so it waits, with any suggestion on it, for one that is."""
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
    # #756: the cards marked UNSIGNED whose claim is in doubt
    doubted = [
        dict(
            {"fact": e["fact"], "reason": CLAIM_DOUBT},
            **{k: e[k] for k in ("tags", "topic", "subtopic") if e.get(k)},
            **({"how": LIMITED_HOW, "claims": waiting_ids(e)} if e.get(LIMITED) else {}),
        )
        for e in cards_unsigned(st)
        if e.get("doubt") and e["fact"] not in have
    ]
    out += doubted
    have |= {e["fact"] for e in doubted}
    out += [
        {k: v for k, v in e.items() if k != "lost"}
        for e in led.get("rewrite") or []
        if isinstance(e, dict)
        # its rewrite is on its way, unless that is the one the deck never got (deck_lost)
        and (e.get("fact") not in done or done[e["fact"]] == e.get("lost"))
        and e.get("fact") not in have
        and e.get("reason") != SOURCE_CHANGED
    ]
    suggestion_entries(led, out)  # the learner's suggestions: on their card's entry, else last
    left = deck_deleted(st)  # #758: none for a card deleted
    if not gated:
        left = left | marked_unsigned(st)
    out = [e for e in out if e.get("fact") not in left]
    return out if cap is None else out[:cap]


def deck_rewritten(st, sid, cards, plan=None, files=None):
    """`save`, page store: the rewrites this round released, by fact key, so that the next plan does
    not ask for them again while the deck page has not merged them; and the learner's suggestions
    the round's plan handed to the author, which are not handed again unless the learner changes
    them (`suggest_done`), whether or not the author took them up."""
    if not isinstance(st.get("deck"), dict):
        return
    led = st["deck"]
    deleted = deck_deleted(st)  # #758: no answer to a suggestion on a card deleted since
    handed = {
        e["fact"]: e["suggestion"]
        for e in (plan or {}).get("cards_rewrite") or []
        if isinstance(e, dict)
        and isinstance(e.get("fact"), str)
        and isinstance(e.get("suggestion"), str)
        and e["fact"] not in deleted
    }
    if handed:
        led["suggest_done"] = dict(led.get("suggest_done") or {}, **handed)
        replies = suggestion_replies(plan, files, cards, sid)
        led["suggest_replies"] = dict(
            led.get("suggest_replies") or {}, **{f: r for f, r in replies.items() if f in handed}
        )
        sug = led.get("suggested") if isinstance(led.get("suggested"), dict) else {}
        led["suggested"] = {
            f: v
            for f, v in sug.items()
            if not (isinstance(v, dict) and handed.get(f) == v.get("text"))
        }
    # a card split from a statement answers for the statement (#664)
    facts = [
        c.get(CARD_REPLACES) or c["fact"]
        for c in cards or []
        if c.get(CARD_REPLACES) or c.get("update") and c.get("item") == REWRITE_ITEM
    ]
    if facts:
        led["rewrite_sent"] = dict(led.get("rewrite_sent") or {}, **{f: sid for f in facts})


def deck_rewrites_sent(st):
    """The rewrites the deck has not been seen to read, as `cards/suspended.json` lists them
    (`rewritten`: the card's deck id and the round of its rewrite). A card that is no longer set
    aside because it was rewritten comes back only as that rewrite: were its file missing or not yet
    read, the outdated text would be reviewed again."""
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    sent = led.get("rewrite_sent") if isinstance(led.get("rewrite_sent"), dict) else {}
    return [{"id": deck_card_id(f), "fact": f, "session": r} for f, r in sorted(sent.items())]


# The rewrites of a round prepared ahead go to the deck when it is stashed, not when it is played
# (`finish-prepare --deck`): they name no item, so nothing about them waits for the answers, and a
# suggestion made between rounds is answered as soon as the round after it is prepared instead of a
# round later still. They go as a round file of their own (REWRITES_ID: the deck merges each file
# once, and the round's own file comes with its save), the ledger notes them as `save` would
# (fact keys, what each cites, rewrites sent, suggestions handed and their answers), and the kits
# and the plan stashed keep neither the rewrites nor the declined suggestions, so the save does not
# release or answer them again.

# the deck's round file of the rewrites sent at finish-prepare; a round id prepared for again
# (set aside meanwhile) with other rewrites: `-rw2`, `-rw3`, since the deck reads a file once
REWRITES_ID = "%s-rw%s"
REQUESTED_ID = "%s-rq%s"  # the deck's round file of cards added after its own went (deck_parts)


def strip_rewrites(files):
    """The kits without their rewrite cards and declined suggestions (changed in place)."""
    for kit in KIT_FOR.values():
        text = files.get(kit)
        if not text:
            continue
        text = CARD_RE.sub(lambda m: "" if key_id(m.group(1)) == REWRITE_ITEM else m.group(0), text)
        files[kit] = re.sub(r"\n{3,}", "\n\n", SUGGESTION_RE.sub("", text))


def rewrites_id(info, st, facts):
    """The id of the round file for the rewrites of `facts`: a new one, unless this job sent the
    very same before (`finish-prepare` run again; `rewrites_sent` in work.json)."""
    nxt, mine = st.get("next_id") or "next", info.get("rewrites_sent")
    if isinstance(mine, dict) and mine.get("next") == nxt and mine.get("facts") == facts:
        return mine["id"]
    used = set(deck_ledger(st)["sessions"]) | {
        x for rounds in card_fact_index(st).values() for x in rounds
    }
    n = 1
    while REWRITES_ID % (nxt, n if n > 1 else "") in used:
        n += 1
    info["rewrites_sent"] = {
        "next": nxt,
        "facts": facts,
        "id": REWRITES_ID % (nxt, n if n > 1 else ""),
    }
    return info["rewrites_sent"]["id"]


def _put_reworded(st, rid, again, plan, today):
    """The cards of `again` (_reworded_waits) into the ledger, each in the place of the one it words
    anew, and every card the plan had worded anew marked so."""
    fresh = {}
    note_waiting_cards(fresh, rid, again, today, None, unsigned_plain(st, plan, today))
    new = {e["card"]["fact"]: e for e in cards_waiting(fresh)}
    if new:
        st[CARDS_WAITING_KEY] = [new.get(e["card"]["fact"], e) for e in cards_waiting(st)]
    note_reworded(st, rid, plan)


def send_rewrites_at_prepare(work, info, st, plan, files, deck, today):
    """`finish-prepare --deck` (a page store, flashcards on, the plan asked for rewrites): release
    the verified rewrites of the round prepared now into the deck and answer the suggestions the
    plan handed, as `save` would; take them out of `plan` and `files` (the stash). Returns what
    finish-prepare prints under `deck` (files to publish, `rewrites`, `replies`), or None when
    nothing was sent (the plan asked for no rewrite)."""
    asked = plan.get("cards_rewrite")
    if not isinstance(asked, list) or not asked:
        return None
    evidence = {kit: files.get(EVIDENCE_FOR[sealed]) for sealed, kit in KIT_FOR.items()}
    cards, _ = round_cards(files, caps=plan.get("card_caps"), rewrite=asked)
    rid = rewrites_id(
        info,
        st,
        sorted({card_digest(c) for c in cards if c["item"] == REWRITE_ITEM}),
    )
    n = dict.fromkeys(
        ("left_out", "dropped", "unchecked", "repeated", "twice", "deleted", "mark_kept", "moved"),
        0,
    )
    marked, plain = marked_unsigned(st), unsigned_plain(st, plan, today)
    released, facts, again = [], set(), []
    note_deck_deleted(st, (deck or {}).get("summary"))
    deleted = deck_deleted(st)
    for c in cards:
        if c["item"] != REWRITE_ITEM:
            continue
        if is_deleted_card(c, deleted):  # #758: deleted since the plan asked for its rewrite
            n["deleted"] += 1
            continue
        twin = not c["_flaws"] and c.get("fact") in facts
        out = _released_rewrite(
            c, twin, evidence, rid, today, n, marked, cards_gated(plan), plain, plan
        )
        if out is not None:
            out = with_claims(out, evidence.get(c["kit"]), st, c, plan)
            held_claims(out, card_verdict(evidence.get(c["kit"]), c["fact"], c), plan)
            if claims_moved(st, out):
                n["moved"] += 1
                continue
            released.append(out)
            facts.add(out["fact"])
        elif not twin:
            waits = _reworded_waits(c, evidence, rid, today, st, plan)
            again += [waits] if waits else []
    _put_reworded(st, rid, again, plan, today)
    replies_before = len(deck_replies(st))
    released, unread = hold_unread(
        st, rid, released, lambda c: HELD in c or card_vouched(c, plan), today
    )
    if released:
        take_held(st, rid, released)
        note_card_facts(st, rid, released)
        note_cards_to_sign(st, rid, released, plan, today)
        note_card_sources(st, released, plan, today)
    deck_rewritten(st, rid, released, plan, files)
    plan.pop("cards_rewrite", None)
    plan["cards_rewrite_sent"] = rid
    strip_rewrites(files)
    sent = write_deck(work, info, st, rid, released, deck, today)
    out = dict(sent or deck_nothing_sent(st))
    out.update(
        {
            "rewrites": len(released),
            "replies": max(0, len(deck_replies(st)) - replies_before),
            "not_sent": n["dropped"]
            + n["unchecked"]
            + n["left_out"]
            + n["twice"]
            + n["mark_kept"]
            + n["moved"]
            + unread,
        }
    )
    if n["deleted"]:
        out["deleted"] = n["deleted"]
    return out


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
            if not CARD_KEY_RE.match(got.get("fact") or ""):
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
# cites, as cited now; `none` when the fact rests on another source); with a plan the lint holds the
# author to it. `save` keeps, per released card citing a guideline, a small index in the ledger
# (`cards.cites`: fact key -> the tag, the day its round was prepared, i.e. source-checked, its
# round, topic and tags). When a guideline check (the central records shipped with the plugin, ADR
# 0013, or the learner's own sweep, ADR 0011) finds that tag superseded, or changed in place after
# the card was checked, every card citing it is **suspended** ("source_changed"): recorded in the
# ledger (`deck.rewrite`, beside #106's flags) by `finish-prepare` and `tag-checks --results`, the
# commands that read the records. The next close writes the suspensions as a file beside the round
# files (`W/deck/cards/suspended.json`, ADR 0018: the deck is only ever written through published
# files), which the deck page applies; the next `prepare` hands the author the fact keys to write
# again (the plan's `cards_rewrite`, shared with #106's flagged cards; `<!-- card: rewrite -->`
# blocks marked `update: yes`, source-checked like any card), and `save` releases each rewrite as an
# update (#105): the same fact key, so the same deck id, which the deck page restarts as new. A
# suspension is derived from the records each time, so a later check that takes the finding back
# lifts it.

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
    fact = card.get("fact") or ""
    parent = fact.rsplit("/", 1)[0] if FACT_KEY_RE.match(fact) else None
    # one fact, one blank (#664): a statement the plan lists is rewritten as single cards keyed
    # under it, each a new card that lays the statement to rest (CARD_REPLACES), never an update
    split = (
        rewrites is not None
        and fact not in rewrites
        and parent in rewrites
        and bool(STATEMENT_KEY_RE.match(parent or ""))
    )
    card["_replaces"] = parent if split else None
    e = None if rewrites is None else rewrites.get(parent if split else fact)
    tags = card.get("tags") or []
    e = e if isinstance(e, dict) else {}
    card.update(
        type=None,
        topic=e.get("topic") or (tags[0] if tags else None),
        subtopic=e.get("subtopic") if e.get("topic") else (tags[1] if len(tags) > 1 else None),
    )
    flaws = []
    if rewrites is not None and fact not in rewrites and not split:
        flaws.append(
            "a rewrite whose fact key is not in the plan's cards_rewrite, nor under a statement "
            "key it lists"
        )
    if split and (card.get("update") or "").lower() == "yes":
        flaws.append(
            "a card split from a statement is a new card: leave 'update' out (the statement is "
            "laid to rest)"
        )
    elif not split and (card.get("update") or "").lower() != "yes":  # one notion of update (#105)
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
    written at the session). A card that waited for a signature was checked when its own round was
    prepared, not this one: a change found while it waited is a change after its check."""
    if not released:
        return
    made = parse_date(((plan or {}).get("prepared") or {}).get("made")) or today
    waited = {
        (e["card"]["fact"], e.get("released")): parse_date(e.get("made") or e.get("since"))
        for e in cards_waiting(st)
    }
    led = card_ledger(st)
    for c in released:
        led["suspended"].pop(c["fact"], None)
        if c.get(CARD_REPLACES):  # the statement it was split from is laid to rest (#664)
            led["suspended"].pop(c[CARD_REPLACES], None)
            led["cites"].pop(c[CARD_REPLACES], None)
        if c.get("guideline"):
            led["cites"][c["fact"]] = {
                "guideline": c["guideline"],
                "checked": iso(min(waited.get((c["fact"], c.get("session"))) or made, made, today)),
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
    checked (the finding's `since`; also when a later check says `current`: earlier_change, so the
    card stays aside until it is rewritten or the finding is taken back). {fact: what the
    suspension records}. A card the learner deleted is among them (#758): no rewrite is asked for
    (cards_rewrite), and brought back it is set aside."""
    out = {}
    for fact, e in card_ledger(st)["cites"].items():
        tag = e.get("guideline")
        r = idx.get(tag) or {}
        if r.get("status") == "superseded" and r.get("superseded_by"):
            status, since = "superseded", r.get("since") or r.get("last_checked")
        else:
            status, since = "changed", (earlier_change(r) or {}).get("since")
            if not (since and since > str(e.get("checked") or "")):
                continue
        out[fact] = {
            "reason": SOURCE_CHANGED,
            "session": e.get("session"),
            "guideline": tag,
            "status": status,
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
    file not read) nothing is lifted. Another reason (#106's flag) is left as it is. Returns counts,
    a card the learner deleted (#758) in none of them: the learner is told of these cards
    ({suspended, new, lifted}), or None when no released card cites a guideline."""
    led = card_ledger(st)
    if not led["cites"] and not led["suspended"]:
        return None
    deleted = deck_deleted(st)
    before = {f for f, v in led["suspended"].items() if v.get("reason") == SOURCE_CHANGED} - deleted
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
    now = {f for f, v in keep.items() if v.get("reason") == SOURCE_CHANGED} - deleted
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
    if r.get("status") != "superseded":  # the amendment's own note, not a later check's
        r = earlier_change(r) or r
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
    ] + [
        {
            "id": deck_card_id(e["fact"]),
            "fact": e["fact"],
            "session": e["round"],
            "reason": CLAIM_DOUBT,
        }
        for e in cards_unsigned(st)  # #756
        if e.get("doubt") and e["fact"] not in card_ledger(st)["suspended"]
    ]


def sent_suspensions(suspended):
    """The suspensions as the ledger's `deck.suspended` keeps them, to tell whether a close has
    something new to send: `<deck id>@<round>`."""
    return sorted("%s@%s" % (x["id"], x.get("session")) for x in suspended)


def deck_suspend_owed(st):
    """`save`, page store with a deck: how many suspensions (or lifts) the deck has not been sent
    yet; the close then has a deck step even without cards (deck.md)."""
    led = deck_ledger(st)
    if not deck_there(st):
        return 0
    now, sent = set(sent_suspensions(deck_suspensions(st))), set(led.get("suspended", []))
    replies = set(sent_replies(deck_replies(st))) - set(led.get("replies_sent") or [])
    signed = set(sent_suspensions(deck_signed(st))) ^ set(led.get("signed_sent") or [])
    return len(now ^ sent) + len(replies) + len(signed)


def work_flashcards_on(work):
    """Are flashcards on in the ledger of the job open in `work` (issue #113)? True when it cannot
    be read: the draft then asks for the cards' verdicts as before."""
    try:
        info = work_info(work)
        return flashcards_on(current_ledger(work, info)[0]) if info else True
    except CmeError:
        return True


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
        results, bad, missing, twice = read_tag_results_twice(args.results)
        if missing == len(args.results):
            die("no results file among %s" % ", ".join(args.results))
        counts = file_tag_results(st, doc, results, today, base)
        out.update(
            {
                "filed": len(results),
                "unreadable": bad,
                "files_missing": missing,
                "by_status": counts,
                # `current` lines filed `uncertain`: no page read (#579); due again next check
                "not_read": sorted(t for t, r in results.items() if tag_not_read(r)),
            }
        )
        if twice:  # not filed: due again at the next preparation (#629)
            out["named_twice"] = twice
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
