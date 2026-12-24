# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A claims bank and the Signing view for every learner (#842, ADR 0044): at setup, or at a save or close."""

from .bank_place import BANK_PAGE, BANK_PAGE_KEY, bank_listed, own_bank
from .constants import BANK_SHARED
from .layout import deck_home
from .signatures import SIGNING_OWN
from .usage import claims_first, effective_config

# ---------------------------------------------------------------- a bank for every learner (#842)
#
# `init` gives a new learner a bank on their page (bank_at_setup). A learner from before that is moved
# by their next round, and told in its closing message: a ledger already written claims first at the
# save, before what the round adds is filed, so that nothing of it is lost; every other at the end of
# the close, just before the next round is prepared, so that the round in hand ends as it began.
#
# BANK_STARTED in the ledger, {"told": bool}, says that this is settled, by the move or by
# the learner's own word (bank_chosen), and it is never done twice. Its `signing` goes with the bank
# (the owner, 2026-12-24): SIGNING_OWED while the Signing view is still to be turned on
# (signing_start), as it is once the cards live on a page of the learner's; SIGNING_CHOSEN once they
# have said themselves whether they want it. A folder has no page, so there it stays owed. Turned on is
# not set up: only a session can do that (signing_setup.md), and the close asks for it until it is.
# Nobody is moved who
#   - has a bank already;
#   - was written claims first once and has turned it off (`claims_secret` is what that leaves);
#   - does not have rounds prepared ahead: only those read the bank and add to it.
#
# Until #839 there was a shared bank too, which a ledger with an inbox (`claims_inbox`) sent to. Such a
# ledger loses the setting when it is read (ledger.make_current), which leaves BANK_SHARED here, so
# that the message says what became of it. A signing page of its own stays as it is.

BANK_STARTED = "bank_started"
BANK_NEW = {"claims_first": True, "claims_bank": BANK_PAGE}
SIGNING_OWED = "owed"
SIGNING_CHOSEN = "chosen"
SIGNING_SAY = "signing_told"  # in BANK_STARTED, false: turned on since, and not told yet
BANK_MOVED_SAY = (
    "New: you now have your own claims bank, private to you: the medical facts behind your rounds, each "
    "with its source. It starts empty and grows with every round; all you had is as it was. To do "
    "without it, say \u201cclaims first off\u201d."
)
BANK_SHARED_SAY = "The shared claims bank has ended: your rounds no longer read it, and nothing is sent to it any more."
SIGNING_NEW_SAY = (
    "Your page also gets a Signing view. Two helpers read each dose and threshold separately, and one "
    "they agree on is used at once. No physician has checked it unless you sign it: that is yours to "
    "do, and your responsibility. Your rounds never wait for it. Keep the page to yourself: signatures "
    "do not count while it is shared. To do without the view, say \u201cturn signing off\u201d."
)
SIGNING_FOLDER_SAY = (
    "Two helpers read each dose and threshold separately, and one they agree on is used at once. No "
    "physician has checked it, and you cannot sign it: signing needs a Clinical CME page, and your "
    "record is kept in a folder."
)


def bank_started(st):
    mark = st.get(BANK_STARTED)
    return mark if isinstance(mark, dict) else None


def bank_at_setup(st, changes):
    """`init`: a new learner's bank on their own page, unless `changes` names either setting, or their
    rounds are not prepared ahead: nothing would be added to it. They get it once they are."""
    ahead = effective_config(st["config"]).get("prepare_ahead") is not False
    if ahead and not any(k in changes for k in BANK_NEW):
        st["config"].update(BANK_NEW)
        st[BANK_STARTED] = {"told": True, "signing": SIGNING_OWED}  # setup says it
    bank_chosen(st, changes)


def bank_chosen(st, changes):
    """The learner's own word on it (`init`, `settings`): a bank named or taken away, or claims first
    turned off, is never changed for them. Turned on with no bank named: they are given one. A bank
    they turn on themselves brings signing with it, unless they have had their word on that."""
    if "claims_bank" in changes or changes.get("claims_first") is False:
        st[BANK_STARTED] = dict(bank_started(st) or {}, told=True)
    elif changes.get("claims_first") is True and not st["config"].get("claims_bank"):
        st[BANK_STARTED] = {k: v for k, v in (bank_started(st) or {}).items() if k != "told"}
    mark = bank_started(st)
    if "claims_signing" in changes:  # also before there is a bank: the move leaves it so
        st[BANK_STARTED] = dict(mark or {}, signing=SIGNING_CHOSEN)
    elif (
        (changes.get("claims_bank") or changes.get("claims_first"))
        and own_bank(st)
        and not st["config"].get("claims_signing")
        and (mark or {}).get("signing") is None
    ):
        st[BANK_STARTED] = dict(mark or {}, told=True, signing=SIGNING_OWED)


def bank_to_move(st):
    """Whether this learner is still to be given a bank on their page (the rules above)."""
    cfg = st["config"]
    if "told" in (bank_started(st) or {}) or cfg.get("claims_bank"):
        return False
    if st.get("claims_secret") and not claims_first(st):
        return False
    return effective_config(cfg).get("prepare_ahead") is not False


def bank_move_learner(st):
    """Give an existing learner their bank (in place); whether it was done."""
    if not bank_to_move(st):
        return False
    st["config"].update(BANK_NEW)
    st[BANK_STARTED] = dict({"signing": SIGNING_OWED}, **dict(bank_started(st) or {}, told=False))
    return True


def signing_start(st, kind):
    """Turn the Signing view on (in place) for a learner who is owed it, once there is a place for it:
    their store (`kind`, work.store_kind) is a page and their cards live on it. Whether it was done."""
    mark, cfg = bank_started(st), st["config"]
    if not mark or mark.get("signing") != SIGNING_OWED or not own_bank(st):
        return False
    if kind != "page" or deck_home(st) != "page" or cfg.get("claims_signing"):
        return False
    cfg["claims_signing"] = SIGNING_OWN
    st[BANK_STARTED] = dict(
        {k: v for k, v in mark.items() if k != "signing"}, **{SIGNING_SAY: False}
    )
    return True


def bank_new(st):
    """Whether this learner's bank on their page is new and takes the place of the shared one: nothing
    has been merged into it or listed for it."""
    mark, place = bank_started(st) or {}, own_bank(st)
    fresh = mark.get("told") is False or mark.get(BANK_SHARED)
    return bool(fresh and place and place.kind == BANK_PAGE) and not (
        (st.get(BANK_PAGE_KEY) or {}).get("parts") or bank_listed(st)
    )


def bank_told(st):
    """`init`: what is new is said by the setup itself."""
    if bank_started(st):
        st[BANK_STARTED].pop(SIGNING_SAY, None)


def bank_moved_say(st, kind="page"):
    """What tells a learner who was moved, or whose signing was turned on, once: from the close that
    takes it."""
    mark, out = bank_started(st), []
    if not mark:
        return None
    if mark.get("told") is False:
        mark["told"] = True
        out.append(BANK_MOVED_SAY)
        if kind != "page":
            out.append(SIGNING_FOLDER_SAY)
    if own_bank(st) and mark.pop(BANK_SHARED, None):  # said to one who is not moved too
        out.insert(1, BANK_SHARED_SAY)
    if mark.pop(SIGNING_SAY, None) is False:
        out.append(SIGNING_NEW_SAY)
    return " ".join(out) if out and own_bank(st) else None
