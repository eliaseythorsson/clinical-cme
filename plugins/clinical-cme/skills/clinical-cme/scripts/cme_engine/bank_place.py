# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Where the learner's own claims bank lies (ADR 0044): the setting, and its two kinds of place."""

import collections
import hashlib
import re

from .constants import CLAIMS_BANK_REPO, SKILL_REPO
from .usage import claims_first
from .utilities import die

# ---------------------------------------------------------------- the learner's own claims bank: its place (ADR 0044)
#
# `config.claims_bank` names the learner's own, private bank: "page", their own store (the Clinical
# CME page, or the folder that is their store), or "owner/name", a private repository of theirs on
# GitHub. Null: none named, and rounds go on with the shared bank and its inbox as they did
# (ADR 0032, 0033) until that is retired. own_bank is the one reader of the setting; what a place
# holds is the same wherever it lies (claims_format.bank_path and bank_readings_path, and the two
# candidates files), and only bank_own.py and scripts/bank_repo.py know the difference.

BANK_PAGE = "page"
BANK_GITHUB = "github"
BANK_PLACE_FILE = (
    "place.json"  # in W/claims_bank/: what GitHub said of the place, bank_repo.py check
)
Place = collections.namedtuple("Place", "kind repo")  # repo: None for the page

# GitHub's own form of an owner and a repository's name: it goes into addresses and command lines
BANK_REPO_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/(?!\.{1,2}\Z)[A-Za-z0-9._-]{1,100}\Z"
)
BANK_REFUSED = {
    x.replace("https://github.com/", "").lower() for x in (CLAIMS_BANK_REPO, SKILL_REPO)
}

# The page's parts: a bank in a store is packed into files of opaque names, since reading a file by
# a tool call shows its name, and a sub-topic's would tell the learner what the next round is on.
BANK_PARTS = 64


def bank_part(sid):
    """The part of a page bank that holds sub-topic `sid`'s files: two hex digits."""
    return "%02x" % (int(hashlib.sha256(sid.encode("utf-8")).hexdigest(), 16) % BANK_PARTS)


def bank_place_problem(value):
    """Why `value` cannot be `config.claims_bank`, or None."""
    if value is None or value == BANK_PAGE:
        return None
    if not (isinstance(value, str) and BANK_REPO_RE.match(value)) or value.endswith(".git"):
        return (
            'config.claims_bank must be "page", a private GitHub repository of the learner\'s own as '
            '"owner/name", or null'
        )
    if value.lower() in BANK_REFUSED:
        return (
            "config.claims_bank: %s is a public repository; a claims bank of one's own is private"
        )
    return None


def bank_place_value(value):
    """`config.claims_bank` as it is kept (a GitHub address is cut to owner/name). Dies on
    anything that is no place for a bank."""
    if isinstance(value, str):
        value = re.sub(r"^https?://github\.com/", "", value.strip()).rstrip("/")
        value = re.sub(r"\.git\Z", "", value)
    problem = bank_place_problem(value)
    if problem:
        die(problem % value if "%s" in problem else problem)
    return value


def own_bank(st):
    """The learner's own claims bank as a Place, or None: only while rounds are written claims
    first, and never a stored value that is no place (a hand edit): it would go into a command."""
    value = (st.get("config") or {}).get("claims_bank")
    if not value or bank_place_problem(value) or not claims_first(st):
        return None
    return Place(BANK_PAGE, None) if value == BANK_PAGE else Place(BANK_GITHUB, value)
