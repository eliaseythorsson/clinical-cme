# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Cards on a figure in a round not written claims first: read by a second helper (issue #773)."""

import json
import os
import re

from .readings import (
    claim_holds,
    kept_reading,
    reading_digest,
    reading_problem,
    text_has_figure,
    text_holds,
)
from .usage import helpers_on, signed_only
from .utilities import iso, parse_date, read_text

# ---------------------------------------------------------------- a card's second reading (#773)
#
# With claims first a dose, a threshold or another figure reaches a card once its writer and the
# checker have each filled in a form of it from the source and the two are equal (readings.py, #840).
# In any other round the author opens no source, so the checker of the round is the first to read
# it: it writes its form under the card's verdict line (`reading: {...}`, figure_readings.md §2), and
# a card on a figure needs one more reader. That is the checker of the next round the learner has:
# another helper, which did not write or check the card. A card whose first form is missing or not
# sound needs two of them, in two rounds. Nothing waits for it, and no helper is started for it alone.
#
# `save`, `close` and `finish-backfill` take such a card out of what they release (hold_unread) and
# keep it whole in the ledger's CARDS_REREAD_KEY: {"card", "round": the round that checked it first,
# "since", "tries", "form": the first reader's form, "form_by": the round of a later first reader,
# "read": the day a second form agreed, "released": the round that released it}.
# `turn` hands the oldest CARDS_REREAD_MAX of another round's to the first checker it starts, at a
# session or when the next round is prepared: CARDS_TO_READ, one JSON line a card, {"id",
# "statement", "context", "source", "date"}, never the first form. The checker follows
# figure_readings.md §1 and writes CARDS_READ, one line a card: {"id", "verdict", "says", "reading"}
# (claims_check.md's). `save` of a round checked at the session, or `finish-prepare`, takes it
# (take_card_readings): an equal form and the next `save` releases the card, its source line saying
# that no physician has signed it; a page that says otherwise, or a form that gives another figure
# or other patients, and the card is gone; one that could not be compared, or a source not opened,
# is tried CARDS_REREAD_TRIES times.
# For a learner who requires signatures (`signed_only`) such a card is not released at all: it rests
# on no claim that could be signed.

CARDS_REREAD_KEY = "cards_reread"
CARDS_REREAD_KEPT = 100  # the cards kept; beyond it the oldest go
CARDS_REREAD_MAX = 6  # cards one checker reads beside its round
CARDS_REREAD_TRIES = 3
CARDS_TO_READ = "cards_to_read.jsonl"
CARDS_READ = "cards_read.jsonl"
_BLANK_RE = re.compile(r"\{\{c\d+::(.*?)(?:::[^{}]*)?\}\}", re.S)


UNLIKE = "unlike"  # on a waiting card: the day a preparation found that no signature releases it


def card_statement(card):
    """What a card says with its blank filled in."""
    return " ".join(_BLANK_RE.sub(r"\1", str(card.get("cloze") or "")).split())


def _card_year(card):
    year = re.match(r"(?:19|20)\d\d", str(card.get("date") or ""))
    return int(year.group(0)) if year else 0


def _as_claim(card):
    """The card as readings.py compares a claim, taken for a dose: its sentence, and those of its
    context that state a figure."""
    context = re.split(r"(?<=[.!?])\s+", str(card.get("context") or ""))
    said = [card_statement(card)] + [t for t in context if text_has_figure(t, _card_year(card))]
    return {
        "kind": "dose",
        "statement": " ".join(said),
        "source": {"year": _card_year(card) or None},
    }


def card_has_figure(card):
    """Whether a card states a dose, a threshold or another figure, in its sentence or its context
    (readings.text_has_figure)."""
    return any(
        text_has_figure(t, _card_year(card))
        for t in (card_statement(card), card.get("context") or "")
    )


def card_holds(card, held):
    """Whether one of the claims a card rests on (`held`, readings.claim_holds of each) holds every
    figure the card states, and its patients; true of a card that states none (#840)."""
    return text_holds(
        card_statement(card), held, _card_year(card), card.get("context") or "", card=True
    )


def signing_frees(st, e):
    """Whether signing its claims can release the waiting card `e` (#841): not when its own text says
    a figure or patients that they do not, as the card holds them, for then it waits signed or not
    (claims_cards_signed, `unlike`). A claim it does not wait for is taken as it stands: by the form two
    readers gave of it, or by its marks. A claim the card only names may hold it: yes, unless the last
    preparation, which read the claims in the bank, found that it does not (UNLIKE)."""
    if e.get(UNLIKE):
        return False
    held = {c.get("id"): c for c in e["card"].get("rests_on") or [] if isinstance(c, dict)}
    claims = [held.get(x.partition("@")[0]) for x in e.get("all") or e["claims"]]
    if not all(c and c.get("statement") for c in claims):
        return True
    asked, said = {x.partition("@")[0] for x in e["claims"]}, []
    for c in claims:
        form = kept_reading(st, c)
        c = dict(c, standing="signed") if c["id"] in asked else c
        said += claim_holds(c, form, exact=form is None)
    return card_holds(e["card"], said)


def first_form(card, evidence):
    """The form the round's checker wrote under its verdict line of the card in `evidence` (the text of
    its files), when it is sound; None without one."""
    line = r"^[ \t]*[-*][ \t]*`?%s`?[ \t]*\|.*\n[ \t]+reading:[ \t]*(\{.*\})[ \t]*$"
    found = re.findall(line % re.escape(card.get("fact") or ""), evidence or "", re.M)
    try:
        reading = json.loads(found[-1]) if found else None
    except ValueError:
        return None
    return reading if reading_digest(_as_claim(card), reading) else None


def cards_reread(st):
    """The ledger's cards that a second helper is to read, or has read; each entry in form."""
    got = st.get(CARDS_REREAD_KEY) if isinstance(st, dict) else None
    return [
        e
        for e in (got if isinstance(got, list) else [])
        if isinstance(e, dict)
        and isinstance(e.get("card"), dict)
        and isinstance(e["card"].get("fact"), str)
        and isinstance(e.get("round"), str)
    ]


def _put(st, entries):
    if entries or CARDS_REREAD_KEY in st:
        st[CARDS_REREAD_KEY] = entries[-CARDS_REREAD_KEPT:]


def _round(rid):
    """The round an entry's round belongs to: the rewrites a preparation sent (`S0005-rw…`) were
    checked by the checker of that round."""
    m = re.match(r"S\d+", str(rid))
    return m.group(0) if m else str(rid)


def hold_unread(st, sid, released, known, today, again=True, evidence=""):
    """(the cards of `released` that may go, how many are held back): a card of round `sid` on a
    figure that only this round's checker has read (`known(card)`: the claims check vouches for it)
    is kept for the next round's checker, or, where signatures are required, not kept. `again`: a save
    run again writes the round's own entries anew (cards from past rounds share one id: only those on
    the same facts)."""
    go, held = [], []
    for c in released or []:
        (go if known(c) or not card_has_figure(c) else held).append(c)
    n = len(held)
    done = {e["card"]["fact"] for e in cards_reread(st) if e.get("read") and e["round"] != sid}
    held = [c for c in held if c["fact"] not in done]  # the one read twice already goes first
    facts = {c["fact"] for c in go + held}
    keep = [
        e
        for e in cards_reread(st)
        # a newer card on the fact takes an older one's place
        if not (again and e["round"] == sid) and e["card"]["fact"] not in facts
    ]
    if not signed_only(st):
        for c in held:
            e, form = {"card": c, "round": sid, "since": iso(today), "tries": 0}, None
            form = first_form(c, evidence)
            keep.append(dict(e, form=form) if form else e)
    _put(st, keep)
    return go, n


def cards_to_read(st, sid):
    """The entries the checker of round `sid` reads, those with a first form before the others: never
    one its own round checked, or read, first."""
    entries = [
        e
        for e in cards_reread(st)
        if _round(sid) not in (_round(e["round"]), _round(e.get("form_by")))
        and not e.get("read")
        and not e.get("released")
    ]
    return sorted(entries, key=lambda e: "form" not in e)[:CARDS_REREAD_MAX]


def _entry_id(e):
    return "card-%s-%s" % (e["round"], re.sub(r"[^a-z0-9]+", "-", e["card"]["fact"]))


def _handed(e):
    """The entry `e` as a checker is given it."""
    return {
        "id": _entry_id(e),
        "statement": card_statement(e["card"]),
        "context": e["card"].get("context") or "",
        "source": e["card"].get("source") or "",
        "date": e["card"].get("date") or "",
    }


def write_cards_to_read(folder, st, sid):
    """Write CARDS_TO_READ into `folder` for the checker started there; (its path, CARDS_READ's), or
    None when no card is to be read, or the answer is there, or helpers are off: the assistant that
    wrote and checked the earlier round is then no second reader (#840)."""
    off = signed_only(st) or not helpers_on(st)
    entries = [] if off else cards_to_read(st, sid)
    path, answer = (os.path.join(folder, n) for n in (CARDS_TO_READ, CARDS_READ))
    if not entries or os.path.isfile(answer):
        return None
    rows = [_handed(e) for e in entries]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return path, answer


def _answers(path):
    """{id: line} of a JSON-lines file; an id given twice counts for nothing."""
    out = {}
    if not os.path.isfile(path):
        return out
    for line in read_text(path).splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if isinstance(x, dict) and isinstance(x.get("id"), str):
            out[x["id"]] = x if out.setdefault(x["id"], x) == x else {}
    return out


def _second_verdict(e, x):
    """`read`, `first` (a sound form, and none before it), `gone` or None (try again) for the entry `e`
    by the checker's line `x`."""
    if not x or x.get("verdict") not in ("confirmed", "changed", "overstated"):
        return None
    if x["verdict"] != "confirmed":
        return "gone"
    why = reading_problem(_as_claim(e["card"]), e.get("form"), x.get("reading"))
    if why in (None, "first"):
        return why or "read"
    return None if why in ("reading", "form") else "gone"


def take_card_readings(folder, st, sid, today):
    """What the checker of round `sid` wrote of the cards it was handed (CARDS_READ in `folder`),
    into the ledger; the file is taken once. An answer counts for the card as it was handed out
    (CARDS_TO_READ), and only a card handed out uses up a try. Returns {"agreed", "dropped",
    "again"}, or None."""
    path = os.path.join(folder, CARDS_READ)
    if not os.path.isfile(path):
        return None
    got, keep = _answers(path), []
    n = {"agreed": 0, "dropped": 0, "again": 0}
    given = _answers(os.path.join(folder, CARDS_TO_READ))
    asked = {_entry_id(e) for e in cards_to_read(st, sid) if given.get(_entry_id(e)) == _handed(e)}
    if not helpers_on(st):
        asked = set()
    for e in cards_reread(st):
        if _entry_id(e) not in asked:
            keep.append(e)
            continue
        said = _second_verdict(e, got.get(_entry_id(e)))
        tries = e.get("tries") if isinstance(e.get("tries"), int) else 0
        if said == "read":
            n["agreed"] += 1
            keep.append(dict(e, read=iso(today)))
        elif said == "first":
            n["again"] += 1
            keep.append(dict(e, form=got[_entry_id(e)]["reading"], form_by=sid))
        elif said is None and tries + 1 < CARDS_REREAD_TRIES:
            n["again"] += 1
            keep.append(dict(e, tries=tries + 1))
        else:
            n["dropped"] += 1
    _put(st, keep)
    os.remove(path)
    return n


def release_reread(st, sid, today, past):
    """`save` of round `sid`: the cards a second helper has read alike, released as the round's; one
    whose fact the learner has a card for by now (`past(entry)`) leaves the list."""
    out, keep = [], []
    for e in cards_reread(st):
        if signed_only(st) or not parse_date(e.get("read")) or _round(e["round"]) == _round(sid):
            keep.append(e)
            continue
        if e.get("released") not in (None, sid) or past(e):
            continue  # released by an earlier round's save, or the learner has it
        out.append(dict(e["card"], session=sid, released=iso(today), signed=False))
        keep.append(dict(e, released=sid))
    _put(st, keep)
    return out
