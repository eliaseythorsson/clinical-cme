# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Where a store keeps its documents."""


# ---------------------------------------------------------------- store layout, fast path

# Every store keeps the same documents, at these relative paths.
STATE_PATH = "data/state.json"
PAGE_PATH = "data/page.json"  # the page file: exactly what the page may show (see page_doc)
OLD_INDEX_PATH = "data/index.json"  # what the page read before page 5.1; read once more, to migrate
PREPARED_PATH = (
    "data/prepared.json"  # the next round's short questions, drafted ahead (see cmd_prepare)
)
PAGE_SCHEMA = 1
PAGE_LINK = "page_link"  # in the ledger: the page's own https address, once it was given


def session_path(sid):
    return "data/sessions/%s.json" % sid


def review_path(date):
    return "data/reviews/%s.json" % date


def claims_path(sid):
    """A round's checked claims, written out at `finish-prepare` with `claims_first` for a later
    step to submit to the claims bank (issue #405): one claim a line, in the bank's format."""
    return "data/claims/%s.jsonl" % sid


def readings_path(sid):
    """A round's readings of bank claims, written out beside its claims at `finish-prepare` with
    `claims_first` (issue #422): one reading a line, in the bank's format. A file of its own, as
    the bank's check takes a submission's readings (`check.py --submission CLAIMS --readings
    READINGS`)."""
    return "data/claims/%s.readings.jsonl" % sid


GUIDELINES_PATH = "data/guidelines.json"
GUIDELINES_KIND = "guideline_checks"
CONCEPTS_PATH = "data/concepts.json"  # what the rounds have explained, one row a round (concept.py)
CONCEPTS_KIND = "concepts_given"
STORE_DIRS = ("data/sessions/", "data/reviews/", "data/testing/")
BLUEPRINT_PATH = "data/blueprint.json"  # the blueprint as the page shows it; no job reads it
# the page's own folders in a page or folder store: never searched for a store document
PAGE_FOLDERS = ("cards", "css", "fonts", "js")
PAGE_FILE_ENDS = (".css", ".js", ".svg", ".png", ".woff2")  # never a store document


# ---------------------------------------------------------------- where the cards live (ADR 0042)
#
# The ledger's `deck.home`: "page", the learner's cards live in the main page (its files under
# cards/, its database), or "own", they still live in a deck page of their own (CME Flashcards, made
# before page 6.0.0). Unset, a deck with a link is "own" and any other ledger "page".
# `settings --deck-home` changes it, once the cards have been moved. `cards_on_page` ({"on", "url" and
# "signing" of the deck page they were moved from, or null}) says so too, from the first card sent:
# an engine that knows no home rebuilds `deck` without it.

DECK_HOMES = ("page", "own")
# on an entry of `cards_unsigned` in `doubt`, the day it was put there: the demand its card may teach is, not its
# claim (#942; cards.py, ledger.limited_held)
LIMITED = "limited"
CARDS_ON_PAGE = "cards_on_page"


def deck_home(st):
    led = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    if led.get("home") in DECK_HOMES:
        return led["home"]
    if isinstance(st.get(CARDS_ON_PAGE), dict):
        return "page"
    return "own" if led.get("url") else "page"
