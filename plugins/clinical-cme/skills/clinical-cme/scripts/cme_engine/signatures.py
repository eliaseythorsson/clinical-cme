# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""One physician's entry on a claim: its form, its sum, what it does to a bank (ADR 0033, 0044)."""

import hashlib
import json

from .bank_place import own_bank
from .claims_format import (
    CLAIM_ID_RE,
    CLAIM_OBJECTIONS,
    CLAIM_POINT_RE,
    claim_at_ok,
    claim_signature_key,
    claims_reduce,
)

# ---------------------------------------------------------------- an entry on a claim (#775, #841)
#
# An entry is {id, point, claim, action, note, edit, sign, at, seen, fact, ...} as a page keeps it
# in its database's `signatures`. Between that database and the engine an assistant types it, so
# each carries `sum`, SIGNATURE_SUMMED under a checksum, and the page keeps beside them how many
# there are and one checksum over all their sums (SIGNATURES_COUNT, {"count", "sum"}). The first
# catches a slip in an entry, the second one left out. Both guard against a slip, never against
# somebody who means to deceive: whose the entries are is for the database's rules to say.
#
# When either fails, no signature of the list counts (signatures_checked), but an objection still
# does: a claim held back in error costs a reading, one used in error may cost more. Entries made
# before there were sums have none and count as they did; a list in which only some have one is judged
# by those.

CLAIMS_SIGNER = "owner"  # who signs: the page is its owner's alone
CLAIMS_SIGN_ACTIONS = ("sign", "dispute", "withdraw", "edit", "comment")
CLAIMS_SIGN_NOTE_MAX = 1000  # characters
CLAIMS_DOUBT = ("contested", "withdrawn", "lapsed")
CLAIMS_SEEN = ("statement", "locator", "url")  # not the source's title: the bank may correct it
SIGNATURE_SUMMED = ("id", "point", "claim", "action", "note", "edit", "sign", "at", "seen", "fact")
SIGNATURE_KEPT = SIGNATURE_SUMMED + ("sum",)  # what goes on to the learner's own bank
SIGNING_OWN = "page"  # config.claims_signing: the Signing view of the learner's own page
SIGNING_KEY = "signing"  # the ledger's
SIGNING_DOC = "sign-"  # how the id of a document of signatures starts
SIGNING_ANSWERS_MAX = 200
SIGNATURES_COUNT = "deck/signatures"  # the page's own document of the count and the sum


def _sha(text):
    return "sha256:" + hashlib.sha256(text.encode("ascii")).hexdigest()


def signature_sum(sig):
    """The checksum of one entry, as the page writes it (deck-signing.js, sumOf)."""
    body = {k: sig.get(k) for k in SIGNATURE_SUMMED}
    return _sha(json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":")))


def signatures_count(sigs):
    """{"count", "sum"} over the entries `sigs`, as the page writes it (deck-signing.js, countOf)."""
    sums = sorted(str(s.get("sum") or "") for s in sigs)
    return {"count": len(sums), "sum": _sha("\n".join(sums))}


def signatures_checked(sigs, count):
    """(the entries that may count, why not all of them or None). `count`: the page's own
    {"count", "sum"}, None when it keeps none."""
    summed = [s for s in sigs if isinstance(s, dict) and "sum" in s]
    wrong = sum(1 for s in summed if s["sum"] != signature_sum(s))
    why = None
    if wrong:
        why = "%d of %d entries are not as the page wrote them" % (wrong, len(sigs))
    elif isinstance(count, dict):
        if count.get("count") != len(sigs):
            why = "the page counts %s entries and the file holds %d" % (
                count.get("count"),
                len(sigs),
            )
        elif count.get("sum") != signatures_count(sigs)["sum"]:
            why = "the entries are not those the page counted"
    elif summed:
        why = "the page's own count of them is missing"
    if why is None:
        return sigs, None
    return [s for s in sigs if isinstance(s, dict) and s.get("action") in CLAIM_OBJECTIONS], why


def claims_signature_problem(sig):
    """Why a signature cannot be applied, or None."""
    if not isinstance(sig, dict):
        return "not an object"
    if sig.get("action") not in CLAIMS_SIGN_ACTIONS:
        return "action not one of %s" % ", ".join(CLAIMS_SIGN_ACTIONS)
    if not (isinstance(sig.get("claim"), str) and CLAIM_ID_RE.match(sig["claim"])):
        return "no claim id"
    if not (isinstance(sig.get("point"), str) and CLAIM_POINT_RE.match(sig["point"])):
        return "no point"
    if not claim_at_ok(sig.get("at")):
        return "no time"
    note = sig.get("note")
    if note is not None and not (isinstance(note, str) and len(note) <= CLAIMS_SIGN_NOTE_MAX):
        return "a note that is not text of at most %d characters" % CLAIMS_SIGN_NOTE_MAX
    if sig["action"] in ("dispute", "comment") and not (note or "").strip():
        return "a %s without a note" % sig["action"]
    if sig["action"] == "edit" and not (isinstance(sig.get("edit"), dict) and sig["edit"]):
        return "an edit without its fields"
    if "sign" in sig and not isinstance(sig["sign"], bool):
        return "sign that is not true or false"
    return None


def claim_seen(claim, sig):
    """Whether `claim` still says what was shown when the owner signed it there (#757)."""

    def flat(v):
        return " ".join(str(v or "").split())

    seen = sig.get("seen")
    return isinstance(seen, dict) and all(flat(seen.get(k)) == flat(claim[k]) for k in CLAIMS_SEEN)


def claim_in_doubt(claim):
    """Whether a claim waits for a physician on the signing page, where its standing is shown."""
    return claim.get("standing") in CLAIMS_DOUBT or bool(claim.get("dispute"))


def signature_settles(sig):
    """Whether the entry was made where the claim was shown as being in doubt: only then may a
    signature lift it (the signing page; a card never offers it)."""
    seen = sig.get("seen")
    return isinstance(seen, dict) and seen.get("standing") in CLAIMS_DOUBT


def signature_holds(claim, sig, settles=True):
    """Why a signature or an edit no longer holds for `claim` as it stands ("doubt", "changed"),
    or None. An objection always holds. `settles` false: none lifts a doubt here."""
    if sig["action"] in CLAIM_OBJECTIONS:
        return None
    if claim_in_doubt(claim) and not (settles and signature_settles(sig)):
        return "doubt"
    return None if claim_seen(claim, sig) else "changed"


def signature_apply(bank, sig, cid):
    """The bank after one entry on its claim `cid` (claims_reduce, as the owner's): sign and
    withdraw are a `review`, dispute, edit and comment what they are called."""
    action = {"type": sig["action"], "who": CLAIMS_SIGNER, "id": cid}
    if sig["action"] == "comment":  # a public one: private comments stay on the page
        action.update(note=sig["note"].strip(), at=sig["at"])
    elif sig["action"] == "edit":  # claims_reduce's `edit` (issue #426)
        action.update(fields=sig["edit"], sign=sig.get("sign") is True, at=sig["at"])
    elif sig["action"] != "dispute":
        action.update(type="review", agree=sig["action"] == "sign", date=sig["at"][:10])
    return claims_reduce(bank, action, clinicians=(CLAIMS_SIGNER,))


def signature_order(sig):
    return claim_signature_key(sig["action"], sig["at"])


# ---- a page of one's own: claims_signing.py says how it works (#841)


def own_signing(st):
    """Whether the learner signs on their own Clinical CME page for a claims bank of their own (#841)."""
    return (st.get("config") or {}).get("claims_signing") == SIGNING_OWN and own_bank(
        st
    ) is not None


def signing_state(st):
    got = st.get(SIGNING_KEY)
    return got if isinstance(got, dict) else {}


def signing_merged(st):
    """Through when the signatures made on one's own page are in one's bank, or None: the time last
    carried, or that before the oldest document of signatures the ledger still lists."""
    waits = [
        x.get("from")
        for x in st.get("claims_out") or []
        if isinstance(x, dict) and str(x.get("id")).startswith(SIGNING_DOC)
    ]
    at = waits[0] if waits else signing_state(st).get("carried")
    return at if claim_at_ok(at) else None


def signing_answers(st, found):
    """Keep `found` ([{"id", "point"}]), the claims a round's answers rested on, before those of
    earlier rounds (in place)."""
    state = signing_state(st)
    old = [x for x in state.get("answers") or [] if x not in found]
    if found:
        st[SIGNING_KEY] = dict(state, answers=(found + old)[:SIGNING_ANSWERS_MAX])


def signing_for_page(st):
    """What cards/index.json says of a page of one's own (#841), {} for any other learner:
    `signing_own` {"bank": where the bank lies, "merged", "refused", "answers"}."""
    if not own_signing(st):
        return {}
    refused = signing_state(st).get("refused")
    out = {"bank": own_bank(st).kind, "merged": signing_merged(st)}
    if isinstance(refused, dict) and refused:
        out["refused"] = refused
    if signing_state(st).get("answers"):
        out["answers"] = signing_state(st)["answers"]
    return {"signing_own": out}
