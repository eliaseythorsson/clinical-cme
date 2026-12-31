# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""One physician's entry on a claim: its form, its sum, what it does to a bank (ADR 0033, 0044)."""

import datetime
import hashlib
import json

from .bank_place import own_bank
from .claims_format import (
    CLAIM_ID_RE,
    CLAIM_OBJECTIONS,
    CLAIM_POINT_RE,
    claim_at_key,
    claim_at_ok,
    claim_doubt,
    claim_exact,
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
SIGNING_WAITS_FILE = "cards/to_sign.json"  # the claims cards still wait for, for the Signing view
SIGNING_WAITS_SENT = "waits_sent"  # the ledger's `deck`: a checksum of that file as last sent
SIGNING_TEXTS = "texts"  # in SIGNING_KEY: signing_texts
SIGNING_SETTLED = "settled"  # in SIGNING_KEY: the ids signing_settled took off, never kept anew
SIGNING_TEXTS_MAX = 300
SIGNING_BLOCKED = "blocked"  # in SIGNING_KEY: only the learner's word goes on from there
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


def signature_digest(sig):
    """The digest of the wording that an entry of the Signing view was made on (`seen.digest`: all of
    claim_exact, #775), or None: an entry made on a card, or before there were digests."""
    seen = sig.get("seen")
    return seen.get("digest") if isinstance(seen, dict) else None


def claim_seen(claim, sig):
    """Whether `claim` still says what was shown when the owner signed it there (#757): the whole
    wording by its digest where the entry has one (#775), else statement, place and address."""
    if signature_digest(sig) is not None and signature_digest(sig) != claim_exact(claim):
        return False

    def flat(v):
        return " ".join(str(v or "").split())

    seen = sig.get("seen")
    return isinstance(seen, dict) and all(flat(seen.get(k)) == flat(claim[k]) for k in CLAIMS_SEEN)


def claim_in_doubt(claim):
    """Whether a claim waits for a physician on the signing page, where its standing is shown."""
    return claim.get("standing") in CLAIMS_DOUBT or bool(claim.get("dispute"))


def signature_settles(sig, claim, disputed=None):
    """Whether the entry was made where `claim` was shown as being in doubt, with every reading that
    disagrees and every dispute that is on it now (`disputed`: their days) on the screen (`seen.doubt`,
    #775): only then may a signature lift it (the Signing view; a card never offers it). One that came
    after what the signer saw, whatever its day, he settles by a new entry (ADR 0044)."""
    seen = sig.get("seen")
    return (
        isinstance(seen, dict)
        and seen.get("standing") in CLAIMS_DOUBT
        and claim.get("standing") not in ("withdrawn", "lapsed")
        and seen.get("doubt") == claim_doubt(claim.get("readings"), disputed)
    )


# A list is published some minutes after it was made, and a page that stands open shows the one before
# until then: it is taken for seen an hour after its time.
LIST_SEEN_AFTER = datetime.timedelta(hours=1)


def signed_on_old_words(claim, sig, lists, own=()):
    """Whether a sign or an edit made on the owner's older page, which says nothing of the words it was
    made on, was made on others than the bank holds (#775), as the bank's own merge judges it: the
    claim was changed since the list it was made on, the last of `lists` (the times of those the page
    has had) by the entry's time; or the entry is older than every list known. `lists` None: nothing is
    known of them, and only a change since the entry itself counts. A change dated by its day alone
    may have been made at any time of it. An earlier edit of the owner's own, on either page (`own`: their
    moments, claim_at_key), is no change he does not know of: his later word stands."""
    if sig["action"] not in ("sign", "edit") or signature_taken(claim, sig):
        return False
    at = claim_at_key(sig["at"])[:19]
    his = {t for t in own if t < claim_at_key(sig["at"])}
    changed = [str(h.get("at")) for h in claim.get("history") or [] if isinstance(h, dict)]
    changed = [t for t in changed if claim_at_key(t) not in his]
    since = at
    if lists is not None:
        shown = [claim_at_key(x)[:19] for x in lists if claim_at_ok(x)]
        shown = [x for x in shown if _moment(x) + LIST_SEEN_AFTER <= _moment(at)]
        if not shown:
            return True
        since = max(shown)
    for t in changed:
        if len(t) == 10 and t >= since[:10]:
            return True
        if len(t) > 10 and claim_at_ok(t):
            t = claim_at_key(t)[:19]
            if t > since or (t == since and lists is not None):
                return True
    return False


def _moment(at):
    return datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%S")


def signature_taken(claim, sig):
    """Whether the edit `sig` is in `claim` already: made from it, or the same words signed by
    another entry (one tried again on the page)."""
    if sig["action"] != "edit":
        return False
    if any(h.get("at") == sig["at"] for h in claim.get("history") or [] if isinstance(h, dict)):
        return True
    same = all(claim.get(k) == v for k, v in sig["edit"].items())
    return same and (claim.get("standing") == "signed" or sig.get("sign") is not True)


def signature_holds(claim, sig, settles=True, disputed=None):
    """Why a signature or an edit no longer holds for `claim` as it stands ("doubt", "changed"),
    or None. An objection always holds. `settles` false: none lifts a doubt here."""
    if sig["action"] in CLAIM_OBJECTIONS:
        return None
    if claim_in_doubt(claim) and not (settles and signature_settles(sig, claim, disputed)):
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


def signing_here(st):
    """Whether the Signing view of the learner's page shows a bank of their own: signing is theirs there
    (own_signing), or they still have a signing page of the owner's kind beside it (#775)."""
    return own_bank(st) is not None and bool((st.get("config") or {}).get("claims_signing"))


def signing_state(st):
    got = st.get(SIGNING_KEY)
    return got if isinstance(got, dict) else {}


def signing_blocked(st, on=None):
    """Whether set-up stopped at entries that stand there (#842): no close asks for it again until the
    learner has said so. `on`: set it, or lift it."""
    state = {k: v for k, v in signing_state(st).items() if k != SIGNING_BLOCKED}
    if on is not None and signing_state(st):
        st[SIGNING_KEY] = state
    if on:
        st[SIGNING_KEY] = dict(state, **{SIGNING_BLOCKED: True})
    return signing_state(st).get(SIGNING_BLOCKED) is True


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
    """Keep `found` ([{"id", "point"}], with `figure`, its kind, for a dose, a threshold or another figure
    nobody had signed), the claims a round's answers rested on, before those of earlier rounds (in place)."""
    state, new = signing_state(st), {x["id"] for x in found}
    old = [x for x in state.get("answers") or [] if isinstance(x, dict) and x.get("id") not in new]
    if found:
        st[SIGNING_KEY] = dict(state, answers=(found + old)[:SIGNING_ANSWERS_MAX])


def signing_figures(st):
    """The ids of the doses, thresholds and other figures that decided an answer (#842)."""
    rows = signing_state(st).get("answers") or []
    return [x["id"] for x in rows if isinstance(x, dict) and x.get("figure")]


def signing_texts(st):
    """{id: the claim as it was read twice} of the claims in use that nobody has signed: what the
    Signing view shows of them and the close counts, wherever the bank lies (#842)."""
    got = signing_state(st).get(SIGNING_TEXTS)
    return got if isinstance(got, dict) else {}


def signing_keep(st, claims):
    """Keep `claims` (cards.CARD_CLAIM_FIELDS), figures two readings agree on, in use from now on."""
    done = signing_state(st).get(SIGNING_SETTLED) or []  # a round prepared before that knew it not
    new = {c["id"]: c for c in claims if c.get("id") and c.get("statement") and c["id"] not in done}
    if new:
        old = {k: v for k, v in signing_texts(st).items() if k not in new}
        rows = list(dict(old, **new).items())[-SIGNING_TEXTS_MAX:]
        st[SIGNING_KEY] = dict(signing_state(st), **{SIGNING_TEXTS: dict(rows)})


def signing_settled(st, ids):
    """These claims are not in use and unsigned any more (in place): the learner has had their word
    on them, or the bank holds them signed, in doubt or in other words. One the learner's bank does
    not take is shown by the page as refused."""
    state, ids = signing_state(st), {x for x in ids if isinstance(x, str)}
    done = state.get(SIGNING_SETTLED) or []
    if not signing_here(st) or not ids - set(done):
        return False
    st[SIGNING_KEY] = dict(
        state,
        settled=([x for x in done if x not in ids] + sorted(ids))[-SIGNING_TEXTS_MAX:],
        answers=[
            {k: v for k, v in x.items() if k != "figure"} if x.get("id") in ids else x
            for x in state.get("answers") or []
        ],
        **{SIGNING_TEXTS: {k: v for k, v in signing_texts(st).items() if k not in ids}},
    )
    return True


def signing_again(st, ids):
    """These may be taken into use anew (in place): the bank holds them sound and unsigned."""
    done = signing_state(st).get(SIGNING_SETTLED) or []
    st[SIGNING_KEY] = dict(signing_state(st), settled=[x for x in done if x not in ids])


def signing_doubted(doc):
    """The claims that a document for the learner's bank puts in doubt: disputed with success, or read
    differently. The bank holds each contested once it is merged, whatever a preparation reads (#842)."""
    out = [x.get("claim") for x in doc.get("disputed") or [] if isinstance(x, dict)]
    return out + [
        x.get("claim")
        for x in doc.get("readings") or []
        if isinstance(x, dict) and x.get("verdict") == "disagree"
    ]


def signing_waits(waiting):
    """(claims, without): the claims the cards still waiting (cards.py, cards_still_waiting) wait
    for. `claims`: in full as the card holds them, with `cards`, how many wait for each, the most
    first; `without`: [{"id", "point"}] of those a card names only."""
    claims, without = {}, {}
    for e in waiting:
        held = {c.get("id"): c for c in e["card"].get("rests_on") or [] if isinstance(c, dict)}
        for x in e["claims"]:
            cid, _, point = x.partition("@")
            if held.get(cid, {}).get("statement"):
                n = claims.get(cid, {}).get("cards", 0)
                claims[cid] = dict(held[cid], cards=n + 1)  # the newest card's words
            else:
                without[cid] = {"id": cid, "point": point}
    rows = sorted(claims.values(), key=lambda c: -c["cards"])
    return rows, [x for cid, x in without.items() if cid not in claims]


def signing_waits_doc(st, waiting, used=()):
    """(SIGNING_WAITS_FILE's text, its checksum) for a page of one's own, (None, None) without:
    `claims` that cards wait for and, first in the view, `use`: `used` (cards.claims_in_use)."""
    if not signing_here(st):
        return None, None
    doc = {"schema": 1, "claims": signing_waits(waiting)[0], "use": list(used)}
    text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    held = doc["claims"] or doc["use"]
    return text, _sha(json.dumps(doc, sort_keys=True)) if held else None


def signing_for_page(st, waiting=(), used=()):
    """What cards/index.json says of a page of one's own (#841), {} for any other learner:
    `signing_own` {"bank": where the bank lies, "merged", "refused", "answers", "waits": whether
    SIGNING_WAITS_FILE names claims that cards wait for, "use": whether it names claims in use (#842)}.
    For the owner of a signing page beside it `signing_list` holds `bank`, `waits`, `use` and `answers`
    alone: the weekly merge carries his signatures, and `deck/signing` says how far (#775)."""
    if not signing_here(st):
        return {}
    refused = signing_state(st).get("refused")
    own, out = own_signing(st), {"bank": own_bank(st).kind}
    if own:
        out["merged"] = signing_merged(st)
    if own and isinstance(refused, dict) and refused:
        out["refused"] = refused
    rows, without = signing_waits(waiting)
    if rows:
        out["waits"] = True
    if used:
        out["use"] = True
    known = {x["id"] for x in without}
    answers = without + [
        {k: x[k] for k in ("id", "point")}
        for x in signing_state(st).get("answers") or []
        if x["id"] not in known
    ]
    if answers:
        out["answers"] = answers
    return {"signing_own" if own else "signing_list": out}
