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
STORE_DIRS = ("data/sessions/", "data/reviews/", "data/testing/")
