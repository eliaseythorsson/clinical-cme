# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A claims bank for every learner (#842, ADR 0044): made at setup, and an existing learner's at a save or close."""

from .bank_place import BANK_PAGE, own_bank
from .usage import claims_first, effective_config

# ---------------------------------------------------------------- a bank for every learner (#842)
#
# `init` gives a new learner a bank on their page (bank_at_setup). A learner from before that is moved
# by their next round, and told in its closing message: a ledger already written claims first at the
# save, before what the round adds is filed, so that nothing of it is lost; every other at the end of
# the close, just before the next round is prepared, so that the round in hand ends as it began.
#
# BANK_STARTED in the ledger, {"told": bool}, says that this is settled, by the move or by
# the learner's own word (bank_chosen), and it is never done twice. Nobody is moved who
#   - has an inbox, a signing page of the owner's kind or a place of their own already: the owner, who
#     works with the shared bank until he names his own (#846), and anyone invited to it;
#   - was written claims first once and has turned it off (`claims_secret` is what that leaves);
#   - does not have rounds prepared ahead: only those read the bank and add to it.

BANK_STARTED = "bank_started"
BANK_NEW = {"claims_first": True, "claims_bank": BANK_PAGE}
BANK_MOVED_SAY = (
    "New: you now have your own claims bank: the medical facts behind your rounds, each with its "
    "source. It is private, it starts empty, and it grows with every round. Your sessions, scores, "
    "cards and settings are as they were, and there is nothing for you to do. If you would rather "
    "do without it, say \u201cclaims first off\u201d."
)


def bank_started(st):
    mark = st.get(BANK_STARTED)
    return mark if isinstance(mark, dict) else None


def bank_at_setup(st, changes):
    """`init`: a new learner's bank on their own page, unless `changes` names either setting."""
    if not any(k in changes for k in BANK_NEW):
        st["config"].update(BANK_NEW)
        st[BANK_STARTED] = {"told": True}  # setup says it
    bank_chosen(st, changes)


def bank_chosen(st, changes):
    """The learner's own word on it (`init`, `settings`): a bank named or taken away, or claims first
    turned off, is never changed for them. Turned on with no bank named: they are given one."""
    if "claims_bank" in changes or changes.get("claims_first") is False:
        st[BANK_STARTED] = {"told": True}
    elif changes.get("claims_first") is True and not st["config"].get("claims_bank"):
        st.pop(BANK_STARTED, None)


def bank_to_move(st):
    """Whether this learner is still to be given a bank on their page (the rules above)."""
    cfg = st["config"]
    if bank_started(st) or cfg.get("claims_bank") or cfg.get("claims_inbox"):
        return False
    if cfg.get("claims_signing") not in (
        None,
        BANK_PAGE,
    ):  # "page": the view of a bank of their own
        return False
    if st.get("claims_secret") and not claims_first(st):
        return False
    return effective_config(cfg).get("prepare_ahead") is not False


def bank_move_learner(st):
    """Give an existing learner their bank (in place); whether it was done."""
    if not bank_to_move(st):
        return False
    st["config"].update(BANK_NEW)
    st[BANK_STARTED] = {"told": False}
    return True


def bank_moved_say(st):
    """The line that tells a learner who was moved, once: from the close that takes it."""
    mark = bank_started(st)
    if not mark or mark.get("told") is not False:
        return None
    mark["told"] = True
    return BANK_MOVED_SAY if own_bank(st) else None
