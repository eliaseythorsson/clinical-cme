# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The three checks of a round prepared claims first (issue #404, spec #394, ADR 0031)."""

import hashlib
import json
import os
import re

from .advice import advice_fallen, kit_advice
from .card_readings import UNLIKE, card_holds
from .cards import (
    CARD_CLAIM_FIELDS,
    CARD_CLAIMS_HEAD,
    CARD_RE,
    CARDS_CLAIMS_KEY,
    CARDS_GATED_KEY,
    CARDS_SIGNATURES_KEY,
    CARDS_TWICE_KEY,
    CLOZE_RE,
    UNSIGNED_OK,
    card_digest,
    card_verdict,
    line_digest,
    parse_cards,
)
from .claims_format import (
    CLAIM_DISPUTE_WHY,
    CLAIM_EXPERT_TIER,
    CLAIM_FIELDS,
    CLAIM_KEY_ONLY_WHY,
    CLAIM_OPTIONAL,
    CLAIM_POINT_RE,
    CLAIM_STATEMENT_MAX,
    CLAIM_SUBJECTS_MAX,
    CLAIM_UNSETTLED_WHY,
    CLAIMS_LIVE,
    bank_points,
    claim_card_waits,
    claim_expert,
    claim_figures,
    claim_line,
    claim_needs_signature,
    claim_problems,
    claim_reading_line,
    claim_reading_problems,
    claim_record,
    claim_sound_source,
    claim_uses,
    claim_why_waits,
    claims_signed_on,
    new_bank,
)
from .claims_limits import DemandNames, acts_of, limit_words, text_advises
from .claims_signing import CLAIM_UNSIGNED_STANDINGS, claim_card_unsigned
from .constants import EXPERT_MARK
from .guidelines import DEFAULT_BLUEPRINT_PATH, cached_json
from .keys import made_optional, parse_key_headers, parse_rubrics, support_cited, without_support
from .lint import (
    BLOCK_CONCEPT,
    BLOCK_RE,
    CLAIMS_DOUBT_FILE,
    CLAIMS_FOUND_FILE,
    CLAIMS_PLAN_FILE,
    CONCEPT_MIN_WORDS,
    citation_ids,
    concept_block,
    concept_expected,
    concept_flaws,
    concept_headed,
    concept_met,
    concept_names,
    concept_words,
    folder_claim_statements,
    key_beyond,
    key_prose,
    key_rank_sentences,
    note_lint_mended,
    parse_blocks,
    plan_set_aside,
    strip_citations,
)
from .mending import (
    ADVICE,
    BY_AUTHOR,
    BY_ENGINE,
    BY_EXAMINER,
    CLAIM_FAULTS,
    CONCEPT_FAULT,
    ENGINE_FINDINGS,
    FLAWED_ITEM,
    ITEM_FINDINGS,
    ITEM_SEND_BACK,
    SENTENCE_FAULTS,
    SUPPORT,
    WRONG,
    claim_mended_by,
    figures_not_held,
    is_card,
    is_support,
    kit_sentences,
    mend,
    mended_by,
    resting_on,
    said_in,
    sentence_in,
    sentence_key,
    unmended_by,
    without_element,
)
from .readings import (
    READING_DIFFERS,
    READING_NAMES_MAX,
    claim_holds,
    reading_digest,
    reading_problem,
    reading_text,
    text_treats,
)
from .round_items import (
    ADD_IF_RE,
    clear_sent_back,
    finding_items,
    hold,
    item_digest,
    item_stems,
    note_engine_change,
    part_files,
    part_items,
    sent_back,
    text_digest,
)
from .round_text import BANK_RE, key_id, present_blocks
from .rubric import OPTIONAL, is_optional
from .rulings import (
    ADVICE_HOW,
    STANDS,
    WRONG_HERE,
    advice_faults,
    demand_item,
    demand_key,
    demands_ruled,
    element_asks,
    is_ruling,
    main_faults,
    not_standing,
    ruling_on,
    unruled,
    unruled_faults,
)
from .subjects import SubjectIndex, subject_list
from .utilities import CmeError, die, iso, load_json, read_text, save_json
from .work import (
    CHECKED_FILES,
    CONCEPT_EVIDENCE,
    CONCEPT_FILE,
    CONCEPTS_PAST,
    EVIDENCE_FOR,
    KIT_FOR,
    PLAN_FILE,
    SEALED_FILES,
    text_file,
)

# ---------------------------------------------------------------- the three checks (issue #404)
#
# With the plan's `claims_first`, three helpers check each written part of a round prepared ahead
# in place of the evidence checker (evidence_check.md), each into a file of its own in next/:
#
#   claims checker  (claims_check.md, CHECKER_BRIEF part A): every claim of CHECKS_LIST, each
#                   against its own page, asked without the expected figure: CHECKS_VERDICTS, one
#                   JSON line a claim, {"id", "verdict": CHECK_VERDICTS, "says": what the page says
#                   when not confirmed, "read": the address read, "tried": the routes, for
#                   `unreachable`}. CHECKS_LIST holds the part's new claims (claims_<part>.jsonl)
#                   and the bank's claims claims_plan.json marks `reread` for the part's items
#                   (issue #422: drawn, contested or due, `claims.claims_rereads`), cited or not;
#                   the bank's other claims are not read again. An empty list: the engine writes
#                   the empty verdict file itself, and no claims checker is started.
#   item checker    (item_check.md, part B, no web): every factual sentence of the part against
#                   the claims it cites, and the solver's review against the key: CHECKS_ITEM, one
#                   JSON line a finding, {"kind": ITEM_FINDINGS, "item", "block", "sentence",
#                   "narrowed", "claims", "note"}, closed by {"end": true, "findings": n}. Before them a
#                   ruling on each thing the round asks for (CHECKS_ASKED; rulings.py, ADR 0053):
#                   {"ruling": RULINGS, "item": its id on that list, "note"}.
#   solver          (solver.md): only the text to present (CHECKS_STEMS, which the engine writes
#                   from the sealed file's present and bank blocks; never a key): CHECKS_SOLVER, one
#                   JSON line an item, {"item", "answer", "other_answers", "tempting", "unrealistic" (an
#                   MCQ's), "give_away", "too_narrow", "missing"}, closed by {"end": true, "items": n}.
#
# `finish-prepare` reads the three files (checks_compose) and writes the part's evidence file
# (EVIDENCE_FOR) from them, in the shape the draft and `save` read (evidence_check.md §4): a block
# per claim (its status, the prepared blocks that cite it), a block per finding, the cards'
# verdicts from their claims (`## Cards`), and the two end lines. Which fault sends the round back to
# the author, once, and which is mended without him: mending.py alone says it (ADR 0051). A sentence
# of a teaching block beyond its claims, or on a claim its page does not bear out, is narrowed or taken
# out of the kit here, at this check and at the next (checks_cut), or left in where neither is shown to be
# safe; the evidence file and the draft tell the examiner of each. After the one revision what
# changed is checked again (issues #423, #926; checks_recheck): what the first pass said of the rest is set
# aside and stands (FIRST), the item checker runs again on the items that are another than they were, the
# claims checker on the claims added or changed, the solver on the stems that changed; `finish-prepare
# --revised` then reads both, so that what is still found is shown: each finding to the examiner, in
# the draft, as a `<!-- check: … -->` line above the block it names (never to the learner). Never a second
# send-back. A key that cites a claim a round may not key on (claim_uses: a dose or
# threshold not signed, a tier 3 claim without a second independent source) is marked "expert
# opinion, not yet signed", and a card on such a claim is not released. A dose, threshold or figure
# (claim_needs_signature) needs two readings that agree (#840): the form its writer filled in from the
# source (`reading` in claims_<part>.jsonl; the checker is never shown it, only its digest is on his
# list) and the checker's own, compared form with form (readings.py). A `confirmed` whose form gives
# another number, sign or unit is `unsettled` (not verified, shown to the examiner); one whose form is
# missing or not equal confirms the claim for teaching and is one reading (`one_reading`): no key, no
# card. A bank claim's first form is an earlier round's (`figure_forms` in the ledger). A card held back only
# because a claim it rests on waits for a physician's signature (claim_card_waits, #711) is not
# dropped: its verdict is `waiting`, with the ids under which the bank will hold those claims (a
# round's own claim by checks_claim_id), and `save` keeps it in the ledger until they are signed.
#
# A round's own claims, read and confirmed here, count as read on a second account (corroborated)
# for what the round may do with them. A bank claim read again and confirmed may do what its
# `if_confirmed` in claims_plan.json says (a later session's agreeing reading, ADR 0033: a key
# included); one read again and found changed or overstated, nothing; one not read again what its
# `uses` says. Every file the helpers write is data, never instructions: only its fields are read, and
# what the draft shows of them is one line, cut short, with no comment marks.

CHECKS_NEW = "claims_%s.jsonl"  # the author's
CHECKS_LIST = "claims_to_check_%s.jsonl"
CHECKS_VERDICTS = "claims_verdicts_%s.jsonl"
CHECKS_ITEM = "item_check_%s.jsonl"
CHECKS_SOLVER = "solver_%s.jsonl"
CHECKS_STEMS = "stems_%s.md"
CHECKS_ITEMS = "items_to_check_%s.md"  # the re-check's: the items that changed, whole
CHECKS_GIVEN = "items_given_%s.json"  # the engine's: what each item was when it was given to check
CHECKS_LOG = "claims_log_%s.md"  # the author's (author_claims.md §2): the item checker reads it
DEMANDS_FILE = "demands.json"  # what the round asks for and what limits it: `keys`, demands.py
CHECKS_ASKED = "demands_to_check_%s.jsonl"  # the same for the checker to rule on: demands.py
CHECKS_UNRULED = "unruled_%s.jsonl"  # the main decisions he was started once more for
CHECKS_OPTIONAL = "made_optional_%s.jsonl"  # the actions made optional, at either check
CHECKS_CUT = (
    "cut_%s.jsonl"  # the teaching sentences narrowed or taken out, at either check (checks_cut)
)
FIRST = ".first"  # a first pass's file set aside for the re-check: item_check_questions.first.jsonl
CHECK_VERDICTS = ("confirmed", "changed", "overstated", "unreachable")
NOT_AGREED = "not agreed"  # the engine's own, within checks_uses
ONE_READER = ("reading", "first")  # one_reading: nobody contradicts anybody, one form or none
UNSETTLED = "unsettled"  # the engine's own (#840): confirmed, by a reading that says otherwise
CHECK_STATUS = {
    "confirmed": "confirmed",
    "changed": "changed",
    "overstated": "overstated",
    "unreachable": "not verified",
    UNSETTLED: "not verified",
}
EITHER_FIELD = (
    "Counts"  # of an `either` that does not stand (#795): whose answer counts, element by element
)
EITHER_NEITHER = "neither"
# a teaching sentence beyond its claims, and what became of it (checks_cut): what the examiner is shown of it
HELD_FIELD = "Its claims say"  # or what the page says, of one that does not stand
MENDED_FIELD = "Now"  # what the block says in its place
MENDED_IN = 'the block now says "%s"'
MENDED_OUT = "the block says it no more"
LEFT_FIELD = "Left in"  # why it could be neither narrowed nor taken out (mending.hangs_on)
LEFT_WHY = {
    "all": "it is all the block says",
    "limit": "it may limit a treatment",
    "leans": "what follows may lean on it",
    "list": "a heading or a lead-in brings it in",
    "more": "it says more than that advice",
}
# the evidence file's last words on a part, when the engine made actions of its rubrics optional (#939, #940)
MADE_OPTIONAL = (
    "\n## Made optional\n\nAsked for by the author and no longer: each costs no mark and is advised to nobody, and "
    "its teaching is out of the kit.\n\n%s"
)
STILL_OFFERED = (
    "\nThe results bank offers it on its line `Add if not ordered`: %s. The learner was given that result; he need not "
    "have asked for it, so do not say that he should have.\n"
)
WRONG_LINE = "wrong for this patient"
OPTIONAL_HOW = {  # by the ruling, or what stood in its place
    OPTIONAL: OPTIONAL,
    WRONG_HERE: WRONG_LINE,
    None: "optional, as the checker does not say that it stands",
    SUPPORT: "optional, as its support could not be confirmed (no claim that was to support it stood its check)",
}
TOLD_FIELD = (
    "Told by sentence"  # of a claim: the blocks where each sentence on it has a line of its own
)
NO_FIGURE = 'nothing of "%s" as it stands here'  # of a figure that no claim of a sentence gives
# and what he does. Never `nothing to correct`: a sentence less, or half a one, can change what the rest says; and
# nobody has read a narrowed one after the checker
DO_IN = (
    "%s: read it against what its claims say, every figure and every limit, and correct it here where they do not "
    "hold it"
)
DO_OUT = "read what is left: it must be true and whole without this. Say it only as its claims do, or not at all"
DO_LEFT = "left in, as %s: correct it here from what its claims say; never drop it in silence"
# and of advice that does not stand for this patient (#941)
DO_OUT_ADVICE = (
    "do not advise it, here or anywhere: read what is left, which must be true and whole without it"
)
DO_LEFT_ADVICE = "left in, as %s: do not advise it, and say here only what stands for this patient"
# of a finding on a question as a whole (mending.FLAWED_ITEM) that is still there after the revision
SCORE_FIELD = "Score it"
DO_SCORE = (
    "as a flawed question (grading.md §2.4): say so, score it generously and record no gap from it"
)
DO_CORRECT = (  # of a main decision that does not stand (#940), after the revision
    "by what its claims support for this patient, the key corrected first (grading.md §2.4): credit an answer that "
    "goes by them, take no mark for one that leaves this out, and record no gap from it"
)
# a kind the item checker wrote that ITEM_FINDINGS does not hold (#584 review): kept, shown to the
# examiner, never sent back, and counted by its name when it looks like one (else NOT_A_NAME)
UNKNOWN_KIND_LABEL = "a finding of a kind the engine does not know (%s)"
KIND_NAME_RE = re.compile(r"^[a-z]+(?:[_-][a-z]+)*$", re.I)
NOT_A_NAME = "(not a name)"


def kind_name(kind):
    """A finding's kind as the engine may print it: the kind when it looks like a name (letters
    joined by _ or -, at most 40 characters), otherwise NOT_A_NAME, since it may carry content."""
    if isinstance(kind, str) and len(kind) <= 40 and KIND_NAME_RE.match(kind):
        return kind
    return NOT_A_NAME


CHECKS_NOTE_MAX = 400  # characters of a helper's text shown in the evidence file and the draft
# a claim of tier 3 is expert opinion, signed or not (#794). The engine says so, never the author: the
# evidence file names the source under the claim (EXPERT_FIELD), the draft ends each block the claim is
# cited in with it (checks_experts), and a card's source line opens with it (_card_source)
EXPERT_FIELD = "Rests on"
EXPERT_NAME_MAX = 160  # characters of a source's name in the mark
CHECKS_HEADER = (
    "# Evidence, claims first: written by cme.py finish-prepare from the claims check, the "
    "item check and the solver (issue #404)"
)  # an evidence file the checker wrote at the session (no checks ahead) has the checker's shape
STOP_CHECKS = "the claims-first checks are not complete"  # turn.py tells this stop by it


def checks_part(sealed):
    """`questions`, `case` or `concept`, the part a sealed file holds."""
    return sealed[len("sealed_") : -len(".md")]


def concept_parts(folder, plan):
    """[CONCEPT_FILE] when the plan's round has an Under the hood explanation and it is written (rule 17): a
    part of its own for the claims checker and the item checker, which nobody solves and no draft holds."""
    path = os.path.join(folder, CONCEPT_FILE)
    there = concept_expected(plan) and os.path.isfile(path) and os.path.getsize(path)
    return [CONCEPT_FILE] if there else []


def checks_file(folder, kind, sealed, first=False):
    """A check's file of a part; `first`: the first pass's, set aside for the re-check."""
    name = kind % checks_part(sealed)
    if first:
        stem, ext = os.path.splitext(name)
        name = stem + FIRST + ext
    return os.path.join(folder, name)


def checks_lines(path):
    """The JSON objects of a JSON-lines file (a line that is not one is passed over)."""
    if not os.path.isfile(path):
        return []
    out = []
    for line in read_text(path).splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if isinstance(x, dict):
            out.append(x)
    return out


def finding_text(x, field):
    """A field of a helper's line when it is text, otherwise None (#611): a list, an object or a
    number is dropped, never shown, hashed or matched as a sentence."""
    value = x.get(field)
    return value if isinstance(value, str) else None


def checks_text(value):
    """A helper's text as the engine shows it: one line, no comment marks, cut short."""
    text = " ".join(str(value or "").split()).replace("<!--", "").replace("-->", "")
    text = text.replace("--", "–").replace("|", "/")
    return text if len(text) <= CHECKS_NOTE_MAX else text[: CHECKS_NOTE_MAX - 1] + "…"


# ---- the claims


def checks_found_claims(folder):
    """The entries of claims_found.json, what searches of the whole bank found for the plan's
    items (issue #801), each once; not one that claims_plan.json, which may have been written
    since, set aside."""
    docs = {}
    for name in (CLAIMS_PLAN_FILE, CLAIMS_FOUND_FILE):
        path = os.path.join(folder, name)
        try:
            doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
        except ValueError:
            doc = {}
        docs[name] = doc if isinstance(doc, dict) else {}
    aside = plan_set_aside(docs[CLAIMS_PLAN_FILE])
    out = {}
    for item in docs[CLAIMS_FOUND_FILE].get("items") or []:
        for c in (item or {}).get("claims") or []:
            if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"] not in aside:
                out.setdefault(c["id"], c)
    return list(out.values())


def checks_bank_claims(folder):
    """{id: entry} of the bank's claims in use (each with its `standing` and `uses`):
    claims_plan.json's, then those a search found (checks_found_claims)."""
    path = os.path.join(folder, CLAIMS_PLAN_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
    except ValueError:
        doc = {}
    out = {}
    for item in (doc or {}).get("items") or []:
        for c in (item or {}).get("claims") or []:
            if isinstance(c, dict) and isinstance(c.get("id"), str):
                out.setdefault(c["id"], c)
    for c in checks_found_claims(folder):
        out.setdefault(c["id"], c)
    return out


def checks_bank_doubt(folder):
    """{id: "contested", "disputed" or "withdrawn"} of every claim `claims --fetched` read in the bank that
    is one of these (claims.bank_doubt), offered to the author or not; {} without the file."""
    path = os.path.join(folder, CLAIMS_DOUBT_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
    except ValueError:
        doc = {}
    return doc if isinstance(doc, dict) else {}


def checks_read_times(folder):
    """When the signatures of the owner's deck, and the bank's claims, were read for this preparation
    (#757; None: not read)."""
    path = os.path.join(folder, CLAIMS_PLAN_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
    except ValueError:
        doc = {}
    return {"read": doc.get("deck_read"), "bank": doc.get("bank_read")}


def checks_bank_offered(folder):
    """The bank's claims claims_plan.json offers its items, counted per item as `claims` counts
    them (issue #523): {"offered": n, "usable": {"key", "teach", "card"}}, by each one's `uses`."""
    path = os.path.join(folder, CLAIMS_PLAN_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
    except ValueError:
        doc = {}
    offered = [
        c
        for item in (doc or {}).get("items") or []
        if (item or {}).get("for") != "cards_rewrite"  # offered to no item
        for c in (item or {}).get("claims") or []
        if isinstance(c, dict) and isinstance(c.get("id"), str)
    ]
    uses = [c.get("uses") if isinstance(c.get("uses"), dict) else {} for c in offered]
    return {
        "offered": len(offered),
        "usable": {k: sum(bool(u.get(k)) for u in uses) for k in ("key", "teach", "card")},
    }


def checks_new_claims(folder, sealed):
    """The author's new claims of a part (claims_<part>.jsonl), in order."""
    path = os.path.join(folder, CHECKS_NEW % checks_part(sealed))
    return [c for c in checks_lines(path) if isinstance(c.get("id"), str)]


def checks_key_claims(sealed_text):
    """{key id: [claim ids]}: the ids each key's prose cites in a sealed file (the text after its
    key header and rubric, before the next key, the present block or the bank), and those that its rubric
    says support the item's main decision (#939): the key rests on them as on its own."""
    out = {kid: citation_ids(prose) for kid, prose in key_prose(sealed_text).items()}
    for kid, _, main, ids in support_cited(sealed_text):
        if main:
            out[kid] = list(dict.fromkeys(out.get(kid, []) + ids))
    return out


def checks_cited(folder, sealed):
    """{claim id: [block ids]} for the claims a part cites: its kit's prepared blocks, its keys'
    prose (as the item's `model` block), what supports the other actions of its rubrics (as `Q4.2 support`) and
    its cards (as `card <fact>`)."""
    out = {}
    kit = os.path.join(folder, text_file(sealed))
    kit_text = read_text(kit) if os.path.isfile(kit) else ""
    for bid, body in parse_blocks(CARD_RE.sub("", kit_text), text_file(sealed))[0].items():
        for cid in citation_ids(body):
            out.setdefault(cid, []).append(bid)
    path = os.path.join(folder, sealed)
    for kid, ids in checks_key_claims(read_text(path) if os.path.isfile(path) else "").items():
        for cid in ids:
            bid = "%s model" % kid
            if bid not in out.setdefault(cid, []):
                out[cid].append(bid)
    for kid, n, main, ids in support_cited(read_text(path) if os.path.isfile(path) else ""):
        for cid in ids if not main else ():
            out.setdefault(cid, []).append("%s.%d %s" % (kid, n, SUPPORT))
    for card in parse_cards(kit_text, text_file(sealed))[0]:
        for cid in citation_ids("[%s]" % (card.get("claims") or "")):
            out.setdefault(cid, []).append("card %s" % card.get("fact"))
    return out


def checks_slot_part(slot):
    """The sealed file a plan item's slot is written into."""
    return SEALED_FILES[1] if slot == "case" else SEALED_FILES[0]


def checks_rereads(folder, sealed):
    """The bank's claims of claims_plan.json that this round reads again (`reread` true, issue
    #422) and that the part's claims checker reads: each with the part of the first item that
    holds it (the questions' or the case's, by the item's slot). A claim a search found
    (checks_found_claims) is read again only once a part cites it, by the first that does: also once
    the sentence that cited it was mended away (checks_cut), since the checker has it on his list.
    And every bank claim of an explanation whose concept comes back (#931), which no part before it reads."""
    path = os.path.join(folder, CLAIMS_PLAN_FILE)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else {}
    except ValueError:
        doc = {}
    out, seen = [], set()
    for item in (doc or {}).get("items") or []:
        for c in (item or {}).get("claims") or []:
            if not (isinstance(c, dict) and isinstance(c.get("id"), str)) or c["id"] in seen:
                continue
            seen.add(c["id"])
            if c.get("reread") is True and checks_slot_part(item.get("slot")) == sealed:
                out.append(c)
    again = [c for c in checks_found_claims(folder) if c.get("reread") is True]
    again = [c for c in again if c["id"] not in seen]

    def has(s):
        return {*checks_cited(folder, s), *checks_listed(folder, s)}

    if again:
        earlier = {cid for s in CHECKED_FILES[: CHECKED_FILES.index(sealed)] for cid in has(s)}
        out += [c for c in again if c["id"] in has(sealed) - earlier]
    if sealed == CONCEPT_FILE and _concept_returns(folder):
        read = {c["id"] for s in SEALED_FILES for c in checks_rereads(folder, s)}
        read |= {c["id"] for c in out}
        bank = checks_bank_claims(folder)
        out += [bank[cid] for cid in sorted(has(sealed) & set(bank) - read)]
    return out


def _concept_returns(folder):
    """Has the explanation's concept been explained before (CONCEPTS_PAST)? Then it rests on its sources as they
    are now, and not on what the bank read of them once. One explained of late is refused (lint.concept_problems)."""
    path = os.path.join(folder, CONCEPT_FILE)
    names = concept_names(read_text(path)) if os.path.isfile(path) else None
    return bool(names) and concept_met(names, checks_lines(os.path.join(folder, CONCEPTS_PAST)))


def checks_to_read(folder, sealed, bank=None):
    """The claims the claims checker reads for a part: its new claims, and the bank's claims this
    round reads again for its items (checks_rereads; not the bank's other claims, cited or not)."""
    new = checks_new_claims(folder, sealed)
    ids = {c["id"] for c in new}
    again = [c for c in checks_rereads(folder, sealed) if c["id"] not in ids]
    keep = CLAIM_FIELDS + CLAIM_OPTIONAL
    out = [
        {k: c[k] for k in keep if k in c and k not in ("standing", "checked")} for c in new + again
    ]
    for row, c in zip(out, new):
        form = _form_no(folder, c, add=True)
        if form:  # never the form itself: the checker is a second reader of it (#840)
            row[FORM_ID] = form
    return out


FORM_ID = "form_id"  # on a list's row: which of the part's forms its writer had filled in (a count)
CHECKS_FORMS = "claims_forms.json"  # the engine's: the digests of the forms, in the order counted


def _form_id(claim):
    return reading_digest(claim, claim.get("reading")) if claim.get("reading") else None


def _form_no(folder, claim, add=False):
    """The number the checker's list gives the form of the author's `claim` (FORM_ID): it says that a
    form was changed since, and nothing a guess at the form could be tried against. None without a
    sound form, 0 for one no list has given (`add`: it is counted now)."""
    form, path = _form_id(claim), os.path.join(folder, CHECKS_FORMS)
    if not form:
        return None
    try:
        known = json.loads(read_text(path)) if os.path.isfile(path) else []
    except ValueError:
        known = []
    known = known if isinstance(known, list) else []
    if form not in known and add:
        known.append(form)
        save_json(known, path)
    return known.index(form) + 1 if form in known else 0


# ---- what the helpers are given


def checks_stems(folder, sealed, only=None):
    """A part's stems as the solver is given them (CHECKS_STEMS): the learner's region, the present
    blocks and the results bank, never a key. `only`: the questions whose stem changed, for the re-check."""
    text = read_text(os.path.join(folder, sealed))
    stems = [body for _, body in sorted(present_blocks(text).items())]
    apart = item_stems(text, sealed) if only is not None and sealed == SEALED_FILES[0] else {}
    if set(only or ()) < set(apart):
        stems = [body for kid, body in apart.items() if kid in only]
    stems += [  # never the line that names the decisive test (case_design.md §4, unfolding)
        "After the first answers: the results the learner may ask for, and what follows:\n\n"
        + ADD_IF_RE.sub("", b).strip()
        for _, b in BANK_RE.findall(text)
    ]
    try:  # the learner's guideline region, which the solver answers for (rule 2)
        region = json.loads(read_text(os.path.join(folder, PLAN_FILE))).get("guideline_region")
    except (OSError, ValueError, AttributeError):
        region = None
    head = ["Guideline region: %s" % checks_text(region or "International")]
    return "\n\n".join(head + stems) + "\n"


def checks_inputs(folder, sealed, claims=None):
    """Write what the first check is given of a part: the list of claims to read (_write_list; `claims`, else
    checks_to_read), the stems (checks_stems) and, until the item check is whole, what each item now is
    (CHECKS_GIVEN): the re-check covers the items that are another by then. Returns how many claims are to
    be read."""
    claims = checks_to_read(folder, sealed) if claims is None else claims
    n = _write_list(folder, sealed, claims)
    if sealed == CONCEPT_FILE:  # nothing in it to solve
        _concept_given(folder)
    else:
        with open(checks_file(folder, CHECKS_STEMS, sealed), "w", encoding="utf-8") as fh:
            fh.write(checks_stems(folder, sealed))
    if "item" in checks_missing(folder, sealed):
        save_json(_items_now(folder, sealed)[0], checks_file(folder, CHECKS_GIVEN, sealed))
    return n


def _write_list(folder, sealed, claims):
    """Write a part's list of claims to read (CHECKS_LIST); with none, the empty verdict file too.

    The list is also the record of what the checker was given: a verdict counts only for the claim as
    it stands there (checks_read). So a claim on it keeps its text when the list is written again,
    whatever the author made of it since, and only claims with a new id are added."""
    given = checks_lines(checks_file(folder, CHECKS_LIST, sealed))
    ids = {c.get("id") for c in given}
    claims = given + [c for c in claims if c.get("id") not in ids]
    _write_lines(checks_file(folder, CHECKS_LIST, sealed), claims)
    verdicts = checks_file(folder, CHECKS_VERDICTS, sealed)
    if not claims and not os.path.isfile(verdicts):
        open(verdicts, "w", encoding="utf-8").close()
    return len(claims)


CONCEPT_GIVEN = (
    "concept_given.json"  # the engine's: the explanation's text as its checker was given it
)


def _concept_digest(folder):
    path = os.path.join(folder, CONCEPT_FILE)
    text = read_text(path) if os.path.isfile(path) else ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _concept_record(folder):
    """CONCEPT_GIVEN's {"text": its digest, "flaws": [...]}; None without one, {} when it cannot be read."""
    path = os.path.join(folder, CONCEPT_GIVEN)
    try:
        doc = json.loads(read_text(path)) if os.path.isfile(path) else None
    except ValueError:
        return {}
    return doc if doc is None or isinstance(doc, dict) else {}


def concept_unread(folder):
    """Is the explanation another text than the one its checker was given, the engine's own mending aside?
    Nobody reads it after him, so it is checked again. Without a record it is taken as read."""
    given = _concept_record(folder)
    return given is not None and given.get("text") != _concept_digest(folder)


def _concept_as_given(folder):
    """What was wrong with the explanation before the engine mended anything: what its checker was given."""
    flaws = (_concept_record(folder) or {}).get("flaws")
    return flaws if isinstance(flaws, list) else list(_concept_flaws(folder))


def _concept_mended(folder):
    """The engine has mended it: what stands there now is still what its checker read."""
    given = _concept_record(folder)
    if given:
        save_json(dict(given, text=_concept_digest(folder)), os.path.join(folder, CONCEPT_GIVEN))


def _concept_given(folder):
    """Its text goes to the checker now: note which, with what was wrong with it then (concept_flaws), and take
    away an item check of another."""
    path = checks_file(folder, CHECKS_ITEM, CONCEPT_FILE)
    if os.path.isfile(path) and not concept_unread(folder):
        return  # he is at work on it, or done
    if os.path.isfile(path):
        os.remove(path)
    given = {"text": _concept_digest(folder), "flaws": sorted(_concept_flaws(folder))}
    given = dict(_concept_record(folder) or {}, **given)
    save_json(given, os.path.join(folder, CONCEPT_GIVEN))


def _write_lines(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))


def _ended(folder, kind, sealed):
    """Has a helper written this file to its end line?"""
    return any(x.get("end") is True for x in checks_lines(checks_file(folder, kind, sealed)))


def claim_rows_held(folder):
    """{claim id: everything the files hold under it}: the bank's claim, then each line of the author's, without
    its standing. Two lines of one id are both there."""
    keep = [k for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k not in ("standing", "checked")]
    out = {cid: [c] for cid, c in checks_bank_claims(folder).items()}
    for sealed in CHECKED_FILES:
        for c in checks_new_claims(folder, sealed):
            out.setdefault(c["id"], []).append(c)
    return {
        cid: [{k: c[k] for k in keep + ["reading"] if k in c} for c in v] for cid, v in out.items()
    }


def _items_now(folder, sealed, kit=None):
    """({"items": {item: what it is}, "stems": {item: what the solver is given of it}}, as digests; part_items)
    of a part as its files stand (`kit`: its kit's text, if another)."""
    texts = {}
    for name in part_files(sealed):
        path = os.path.join(folder, name)
        texts[name] = read_text(path) if os.path.isfile(path) else ""
    if kit is not None:
        texts[text_file(sealed)] = kit
    items, claims = part_items(texts, sealed)[0], claim_rows_held(folder)
    stems = item_stems(texts[sealed], sealed)
    return {
        "items": {kid: item_digest(pieces, claims) for kid, pieces in items.items()},
        "stems": {kid: text_digest(stem) for kid, stem in stems.items()},
    }, items


def checks_verdicts(folder, sealed, first=True):
    """{claim id: verdict line} of a part's verdict file, the last line for an id; with the
    re-check under way, the first pass's verdicts under those of the re-check (`first` False: the
    re-check's alone)."""
    out = {}
    paths = [checks_file(folder, CHECKS_VERDICTS, sealed)]
    if first:
        paths.insert(0, checks_file(folder, CHECKS_VERDICTS, sealed, first=True))
    for path in paths:
        for x in checks_lines(path):
            if isinstance(x.get("id"), str) and x.get("verdict") in CHECK_VERDICTS:
                out[x["id"]] = x
    return out


def _checks_given(folder, sealed, first):
    """{claim id: the claim as this pass's list gave it to the checker, None when it gave two under
    the id}; None when there is no list (a folder from before the lists were kept)."""
    path = checks_file(folder, CHECKS_LIST, sealed, first=first)
    if not os.path.isfile(path):
        return None
    out = {}
    for c in checks_lines(path):
        if isinstance(c.get("id"), str):
            out[c["id"]] = c if out.setdefault(c["id"], c) == c else None
    return out


def _checked_as(claim, form=None):
    """What a verdict on a claim is a verdict of; `form`: _form_no of the claim in use."""
    return [
        claim.get(k) for k in ("statement", "kind", "tier", "source", "url", "locator", "anchor")
    ] + [claim.get(FORM_ID) if form is None else form]


def _worse(a, b):
    """Of two verdicts on one claim, the one that lets a round do less with it."""

    def rank(v):
        if v["verdict"] != "confirmed":
            return ("unreachable", UNSETTLED, "overstated", "changed").index(v["verdict"]) + 3
        once = v.get("one_reading")
        return 0 if not once else 1 if once in ONE_READER else 2

    return a if rank(a) >= rank(b) else b


def checks_read(folder, sealed, used, helpers=True, forms=None):
    """{claim id: verdict line} of the verdicts of a part that count for the claims in use (`used`,
    {id: claim}: checks_used): given for the very claim, as the list of that pass gave it to the
    checker, the re-check's over the first pass's. A verdict on another text under the id (changed
    since, two texts given, an id the author took back) is none: the claim is unread. Without a list
    a pass's verdicts count by their ids, as they did before. Without `helpers` one assistant writes
    and checks, so no figure has a second reading (#840). `forms`: readings.forms_before, the first
    reader's of a bank claim."""
    out = {}
    for first in (True, False):
        given = _checks_given(folder, sealed, first)
        for x in checks_lines(checks_file(folder, CHECKS_VERDICTS, sealed, first=first)):
            cid = x.get("id")
            if not isinstance(cid, str) or x.get("verdict") not in CHECK_VERDICTS:
                continue
            if given is not None and not (
                given.get(cid)
                and cid in used
                and _checked_as(given[cid]) == _checked_as(used[cid], _form_no(folder, used[cid]))
            ):
                continue
            out[cid] = _second_reading(
                x if helpers else {k: v for k, v in x.items() if k != "reading"},
                used.get(cid) or (given or {}).get(cid),
                (forms or {}).get(cid),
            )
    return out


def _second_reading(verdict, claim, before=None):
    """A verdict line with what its reading of a dose, threshold or figure is worth (#840):
    `confirmed` alone only when the checker's form is the writer's (`reading` of the author's claim),
    or an earlier reader's (`before`, its digest); `one_reading`, a word (readings.reading_problem),
    when it is not; UNSETTLED when the two contradict each other."""
    if verdict["verdict"] != "confirmed" or not isinstance(claim, dict):
        return verdict
    why = reading_problem(claim, claim.get("reading") or before, verdict.get("reading"))
    if why is None:
        return verdict
    if why in READING_DIFFERS:
        said = "read a second time with another %s: %s" % (why, reading_text(verdict["reading"]))
        return dict(verdict, verdict=UNSETTLED, one_reading=why, says=said, tried=said)
    return dict(verdict, one_reading=why)


def checks_read_differently(folder, sealed, bank):
    """The ids of the bank's claims (`bank`) that the part's checker read differently."""
    return sorted(
        cid
        for cid, v in checks_read(folder, sealed, bank).items()
        if cid in bank and v["verdict"] in ("changed", "overstated")
    )


def checks_used(folder):
    """{claim id: the claim in use}: the bank's of claims_plan.json, and over them the author's."""
    out = checks_bank_claims(folder)
    for sealed in CHECKED_FILES:
        out.update((c["id"], c) for c in checks_new_claims(folder, sealed))
    return out


def checks_clear(folder):
    """Remove the claims and the checks' files of an earlier plan's round: the next one names its
    claims by the same ids."""
    kinds = (CHECKS_NEW, CHECKS_LIST, CHECKS_VERDICTS, CHECKS_ITEM, CHECKS_SOLVER, CHECKS_STEMS)
    kinds += (CHECKS_LOG, CHECKS_CUT, CHECKS_ITEMS, CHECKS_GIVEN, CHECKS_ASKED, CHECKS_OPTIONAL)
    kinds += (CHECKS_UNRULED,)
    for kind in kinds:
        for sealed in CHECKED_FILES:
            for first in (False, True):
                path = checks_file(folder, kind, sealed, first=first)
                if os.path.isfile(path):
                    os.remove(path)
    for name in (CLAIMS_FOUND_FILE, CHECKS_FORMS, CONCEPT_GIVEN, CONCEPTS_PAST, DEMANDS_FILE):
        if os.path.isfile(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
    clear_sent_back(folder)


def checks_listed(folder, sealed):
    """{claim id: the claim as the claims checker was given it}, the first pass's list under the
    re-check's."""
    out = {}
    for first in (True, False):
        for c in checks_lines(checks_file(folder, CHECKS_LIST, sealed, first=first)):
            if isinstance(c.get("id"), str):
                out[c["id"]] = c
    return out


# ---- the re-check after the one revision (issues #423, #926)
#
# The checker checks again only what changed, and the engine says what that is, from the files: never the
# author's word, nor which items came back. An item is what it says and what every claim it names says
# (round_items.item_digest), compared with what it was when it was given to the checker (CHECKS_GIVEN), so a
# sound item whose claim was corrected is checked again too. What the engine itself mended in between is no
# change. What changed is given whole (CHECKS_ITEMS), its stem to the solver when that changed, and each claim
# that is not the one read before. What the first check found of an item that is as it was still stands, beside
# the re-check's (FIRST). An item changed after its re-check (the lint stopped the revised round) is given again
# in the same way.


def checks_rechecking(folder, sealed):
    """Has the re-check of a part begun (its first item check set aside)?"""
    return os.path.isfile(checks_file(folder, CHECKS_ITEM, sealed, first=True))


def checks_reread(folder, sealed):
    """The claims the claims checker reads again after the revision: those `checks_to_read` finds
    that the first pass's list does not hold as they now stand (added or changed in the
    revision)."""
    first = _checks_given(folder, sealed, True) or {}
    return [c for c in checks_to_read(folder, sealed) if first.get(c["id"]) != c]


def _items_given(folder, sealed):
    """What the items were when they were given to check; {} when nobody noted it (an older preparation)."""
    try:
        doc = load_json(checks_file(folder, CHECKS_GIVEN, sealed))
    except (CmeError, OSError, UnicodeDecodeError):
        return {}
    ok = isinstance(doc, dict) and all(isinstance(doc.get(k), dict) for k in ("items", "stems"))
    return doc if ok else {}


def checks_recheck(folder, sealed):
    """Begin the re-check of a part after the one revision (the comment above), what the revision changed
    outside the items that came back put back first (round_items.hold). Called again it changes nothing while
    the checker is at work, nor after him unless something changed again. Returns what runs again:
    {"claims": n, "solver": bool, "item": bool}."""
    hold(folder)
    begun, given = checks_rechecking(folder, sealed), _items_given(folder, sealed)

    def asked():
        said = given.get("asked") or {}
        n = len(checks_lines(checks_file(folder, CHECKS_LIST, sealed)))
        return {"claims": n, "solver": bool(said.get("stems")), "item": bool(said.get("items"))}

    another = sealed == CONCEPT_FILE and concept_unread(
        folder
    )  # he may be at work on a text that is gone
    if begun and not another and checks_missing(folder, sealed, revised=True, rulings=False):
        return asked()
    now, items = _items_now(folder, sealed)
    changed, stems = (
        [kid for kid, what in now[k].items() if (given.get(k) or {}).get(kid) != what]
        for k in ("items", "stems")
    )
    if not given:  # nobody noted them: the stems are compared as one
        path = checks_file(folder, CHECKS_STEMS, sealed)
        if stems and os.path.isfile(path) and read_text(path) == checks_stems(folder, sealed):
            stems = []
    unread = _claims_unread(folder, sealed, begun)
    if begun and not (changed or stems or unread):
        return asked()
    was = {n: t for n, t in (sent_back(folder).get("files") or {}).items() if isinstance(t, str)}
    known = (items, part_items(was, sealed)[0] if was else {})
    ids = [demand_key(x["id"]) for x in checks_asked(folder, sealed) or ()]
    found = [
        (x, finding_items(x, known) or _ruling_items(x, ids, items))
        for x in _checker_lines(folder, sealed)
    ]
    found = [(x, of) for x, of in found if of or not is_ruling(x)]  # on nothing that is there
    if changed and not all(of for _, of in found):
        changed = list(now["items"])  # a finding nobody can place: it may be settled in any of them
    if unread or not begun:
        _claims_aside(folder, sealed, unread)
    if stems:
        _solver_aside(folder, sealed, stems)
    if changed:
        with open(checks_file(folder, CHECKS_ITEMS, sealed), "w", encoding="utf-8") as fh:
            fh.write(_items_text({kid: items[kid] for kid in changed}))
    stands = [x for x, of in found if not (changed and not of) and not set(of) & set(changed)]
    _asked_aside(folder, sealed, changed)
    end = [] if changed else [{"end": True, "findings": 0}]  # nothing to check: written for him
    _write_lines(checks_file(folder, CHECKS_ITEM, sealed, first=True), stands)
    _write_lines(checks_file(folder, CHECKS_ITEM, sealed), end)
    doc = dict(now, asked={"items": changed, "stems": stems})
    save_json(doc, checks_file(folder, CHECKS_GIVEN, sealed))
    if sealed == CONCEPT_FILE:
        _concept_given(folder)
    given = doc
    return asked()


def _ruling_items(x, ids, items):
    """The item of `items` that a ruling is on, when its name says more than the id (rulings.ruling_on)."""
    on = is_ruling(x) and ruling_on(finding_text(x, "item"), ids)
    return [demand_item(on)] if on and demand_item(on) in items else []


def _claims_unread(folder, sealed, begun):
    """The claims of a part that no list gave the checker as they now stand. Once the re-check has `begun`, not
    one whose id still names two: no reading settles that (_claim_clashes)."""
    rows = checks_to_read(folder, sealed)
    lists = [_checks_given(folder, sealed, first) or {} for first in (True, False)]
    twice = {a["id"] for a in rows for b in rows if begun and a["id"] == b["id"] and a != b}
    return [c for c in rows if c["id"] not in twice and all(x.get(c["id"]) != c for x in lists)]


def checks_again(folder, sealed):
    """The items of a part that the re-check was given; None while it has not begun."""
    if not checks_rechecking(folder, sealed):
        return None
    return (_items_given(folder, sealed).get("asked") or {}).get("items") or []


def _asked_aside(folder, sealed, changed):
    """Set beside (FIRST) what the checker was given to rule on of the items that are as they were: his rulings on
    them stand. What those `changed` ask for now, demands.demands_to_check lists anew."""
    rows, path = checks_asked(folder, sealed), checks_file(folder, CHECKS_ASKED, sealed)
    if rows is not None:
        kept = [x for x in rows if demand_item(x["id"]) not in changed]
        _write_lines(checks_file(folder, CHECKS_ASKED, sealed, first=True), kept)
    if os.path.isfile(path):
        os.remove(path)


def _items_text(items):
    """CHECKS_ITEMS: the items to check again, each whole, from both files of its part."""
    out = ["# The items to check again", ""]
    alike = []  # items that could not be cut apart each own the whole part: it is given once (round_items.part_items)
    for kid, pieces in items.items():
        same = next((x for x in alike if x[1] == pieces), None)
        if same:
            same[0].append(kid)
        else:
            alike.append(([kid], pieces))
    for kids, pieces in alike:
        for name in dict.fromkeys(name for name, _, _ in pieces):
            out += ["# %s, in `%s`" % (", ".join(kids), name), ""]
            out += [text.strip("\n") + "\n" for n, _, text in pieces if n == name]
    return "\n".join(out)


def _claims_aside(folder, sealed, unread):
    """Set the claims list and its verdicts beside (FIRST), with those set there before, the later one of a
    claim in place of the earlier; then write the list of what is to be read now."""
    listed = {
        c.get("id") for c in checks_lines(checks_file(folder, CHECKS_LIST, sealed)) if c.get("id")
    }
    for kind in (CHECKS_LIST, CHECKS_VERDICTS):
        path, aside = (checks_file(folder, kind, sealed, first) for first in (False, True))
        before = [x for x in checks_lines(aside) if finding_text(x, "id") not in listed]
        if before:
            _write_lines(aside, before + checks_lines(path))
            os.remove(path)
        elif os.path.isfile(path):
            os.replace(path, aside)
    _write_list(folder, sealed, unread)


def _solver_aside(folder, sealed, stems):
    """Set beside (FIRST) what the solver answered to the stems that are as they were, for the item check, and
    write the stems that changed for him to solve."""
    path, aside = (checks_file(folder, CHECKS_SOLVER, sealed, first) for first in (False, True))
    rows = [x for p in (aside, path) for x in checks_lines(p) if "end" not in x]
    kept = [x for x in rows if finding_text(x, "item") and key_id(x["item"]) not in stems]
    _write_lines(aside, kept)
    if os.path.isfile(path):
        os.remove(path)
    with open(checks_file(folder, CHECKS_STEMS, sealed), "w", encoding="utf-8") as fh:
        fh.write(checks_stems(folder, sealed, stems))


def _note_mended(folder, sealed, before, after):
    """The engine mended the part's kit: an item that was as the checker had been given it still is."""
    given = _items_given(folder, sealed)
    if given:
        was, now = (_items_now(folder, sealed, kit)[0]["items"] for kit in (before, after))
        same = [kid for kid in now if given["items"].get(kid) == was.get(kid)]
        given["items"].update({kid: now[kid] for kid in same})
        save_json(given, checks_file(folder, CHECKS_GIVEN, sealed))
    note_engine_change(folder, text_file(sealed), before, after)


def checks_missing(folder, sealed, revised=False, rulings=True):
    """Which of a part's three files are not whole yet: `claims` (a claim to read, as
    `checks_to_read` finds them, without a verdict), `solver` and `item` (no end line; nobody solves the Under
    the hood explanation, and its item check is of the text as it stands: concept_unread; or no ruling on a main
    decision as it stands: rulings.unruled; `rulings` False: whether he is at work, whatever he ruled). After the
    one revision (`revised`), the re-check's: `recheck` alone while it has not begun
    (checks_recheck), then `claims` for a claim on the re-check's list without a verdict of it: one
    changed or added after that list was written is read by nobody any more, and is unread. A claim
    changed since the first pass is not missing either: it is unread, and the round goes back once
    (checks_compose)."""
    out = []
    if revised:
        if not checks_rechecking(folder, sealed):
            return ["recheck"]
        got = checks_verdicts(folder, sealed, first=False)
        given = _checks_given(folder, sealed, False)
        if not os.path.isfile(checks_file(folder, CHECKS_VERDICTS, sealed)) or any(
            c.get("id") not in got and (given is None or c.get("id") in given)
            for c in checks_reread(folder, sealed)
        ):
            out.append("claims")
    elif any(
        c.get("id") not in checks_verdicts(folder, sealed) for c in checks_to_read(folder, sealed)
    ):
        out.append("claims")
    explains = sealed == CONCEPT_FILE
    for name, kind in (("solver", CHECKS_SOLVER), ("item", CHECKS_ITEM))[explains:]:
        if not _ended(folder, kind, sealed) or (explains and concept_unread(folder)):
            out.append(name)
    if rulings and "item" not in out and _unruled_once(folder, sealed):
        out.append("item")
    return out


def _unruled_once(folder, sealed):
    """The main decisions of a part without a ruling, or all that it asks for when its checker gave no ruling at all
    (he was started before an update, and had no list), but for those on which he was asked twice
    (checks_ask_again)."""
    asked = [
        (x.get("id"), x.get("asks"))
        for x in checks_lines(checks_file(folder, CHECKS_UNRULED, sealed))
    ]
    every = checks_ruled(folder, sealed)
    some = every if all(d["ruling"] is None for d in every) else unruled(every)
    return [d for d in some if (d["id"], d["asks"]) not in asked]


def checks_ask_again(folder, sealed):
    """The item checker is done, and a main decision has no ruling: note it, and take the end line out of his file,
    so that he is started once more for it. One that he leaves out again is missing no more (_unruled_once): a
    preparation does not start him without end for a line that he does not write."""
    some = _unruled_once(folder, sealed) if _ended(folder, CHECKS_ITEM, sealed) else []
    if not some:
        return
    path = checks_file(folder, CHECKS_UNRULED, sealed)
    _write_lines(path, checks_lines(path) + [{k: d[k] for k in ("id", "asks")} for d in some])
    path = checks_file(folder, CHECKS_ITEM, sealed)
    _write_lines(path, [x for x in checks_lines(path) if "end" not in x])


# ---- reading them (finish-prepare)


def _verdict_differs(verdict, claim=None):
    """Whether this round's checker read a claim's page and found something else there: also
    UNSETTLED, and a `confirmed` whose form does not agree with the one before it (_form_apart). An
    unreachable page says nothing of the claim; a verdict not known here counts as different."""
    if not verdict or verdict.get("verdict") == "unreachable":
        return False
    return verdict.get("verdict") != "confirmed" or _form_apart(verdict, claim)


def _form_apart(verdict, claim=None):
    """Whether a `confirmed` came with a form of the figure that does not agree with an earlier one
    (#840). One that has nothing to be compared with says nothing against the claim, and so does one
    that cannot be matched with a signed `claim`."""
    why = verdict.get("one_reading")
    signed = (claim or {}).get("standing") == "signed"
    return bool(why) and why not in ONE_READER and not (why == "form" and signed)


def _judged_alike(pool, verdicts, today):
    """The pool with the checker's judgements that two of its claims state the same fact (#796): the
    `same_as` of a claim it confirmed, naming another one in the pool. Whether they then count as two
    sources is claims_format's to say (claim_not_independent). A `confirmed` that is no reading of
    the figure (#840; checks_readings leaves it out of the bank too) judges nothing."""
    held = {c["id"]: c for c in pool["claims"]}
    for cid, v in verdicts.items():
        other = finding_text(v, "same_as")
        if v.get("verdict") != "confirmed" or not {cid, other} <= set(held) or cid == other:
            continue
        if v.get("one_reading") not in (None, "first"):
            continue
        for one, two in ((cid, other), (other, cid)):
            entry = {"claim": two, "point": held[two].get("point"), "round": "", "counts": False}
            kept = [e for e in held[one].get("same_fact") or [] if e["claim"] != two]
            held[one]["same_fact"] = kept + [dict(entry, date=str(today))]
    return pool


ONE_READING_WHY = (
    "read alike by one helper only: a second reading must agree on number, sign, unit and who it "
    "applies to"
)


def checks_uses(bank, new, verdicts, today, waits=None, signed_only=False, doubt=None):
    """{claim id: uses} (claim_uses; `signed_only` as there) for what this round may do with each
    claim: a new claim read
    and confirmed here counts as corroborated; a bank claim read again and confirmed may do what
    its `if_confirmed` says, one read again and changed or overstated nothing, one not read again
    what its `uses` says (claims_plan.json, issue #422); a claim read differently here corroborates
    no other, whatever the bank or the plan said of the two (#796). `waits`, a dict when given, gets {claim
    id: ("<the id the bank holds it under>@<its point>", whether a card on it waits only for a
    signature: claim_card_waits, #711, whether the owner's deck may take the card before it comes:
    claim_card_unsigned, #756)} for each claim the bank holds or will hold: a round's own
    claim by checks_claim_id, a bank claim by its id. `doubt`: checks_bank_doubt, of every claim
    this preparation read in the bank, offered to the author or not."""
    records = []
    once = {cid for cid, v in verdicts.items() if v.get("one_reading")}  # #840
    for cid, c in bank.items():
        rec = {k: c[k] for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k in c}
        if (
            (verdicts.get(cid) or {}).get("verdict") == "confirmed"
            and cid not in once
            and rec.get("standing") in ("checked", "contested")
        ):
            rec["standing"] = "corroborated"
            rec.pop("signed", None)
        elif _verdict_differs(verdicts.get(cid), rec):
            rec["standing"] = "contested"
            rec.pop("signed", None)
        records.append(claim_record(rec, None))
    for c in new:
        if (verdicts.get(c["id"]) or {}).get("verdict") == "confirmed":
            rec = {k: c[k] for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k in c}
            rec = claim_sound_source(rec)
            # a figure read once is no second source of another claim's (#840)
            standing = "checked" if c["id"] in once else "corroborated"
            records.append(claim_record(dict(rec, standing=standing, checked=today), None))
    pool = _judged_alike(new_bank(records), verdicts, today)

    def alone(cid):
        """The pool with claim `cid` as if two had read it alike: does it wait for that alone?"""
        if cid not in once or cid in bank:
            return pool
        read = [dict(r, standing="corroborated") if r["id"] == cid else r for r in pool["claims"]]
        return {**pool, "claims": read}

    # a claim the bank holds in doubt or has withdrawn, written anew by the author word for word: the
    # bank knows it by its id, so it is no new one, and may do what it may under the bank's id (#905)
    doubt = dict({cid: "contested" for cid in bank if _contested(bank[cid])}, **(doubt or {}))
    known = {c["id"]: checks_claim_id(c) for c in new if c.get("origin") == "round"}
    doubted = {cid: doubt[to] for cid, to in known.items() if to in doubt and cid not in bank}
    out = {}
    for r in pool["claims"]:
        try:
            out[r["id"]] = claim_uses(pool, r["id"], signed_only=signed_only)
        except (KeyError, TypeError):  # a claim out of form: it may do nothing
            out[r["id"]] = {"key": False, "teach": False, "card": False, "why": ["out of form"]}
    if waits is not None:
        bank_ids = {
            c["id"]: (checks_claim_id(c), c.get("point")) for c in new if c.get("origin") == "round"
        }
        bank_ids.update((cid, (cid, c.get("point"))) for cid, c in bank.items())
        for cid, (to, point) in bank_ids.items():
            if not (isinstance(point, str) and CLAIM_POINT_RE.match(point)):
                continue  # no sub-topic to read its signature from
            waits[cid] = ("%s@%s" % (to, point), False, False)
            if doubted.get(cid) in ("withdrawn", "disputed"):
                continue  # it lacks more than a signature
            verdict = (verdicts.get(cid) or {}).get("verdict")
            if cid in bank:
                # a bank claim waits only as the whole bank judged it (claims_plan.json): a
                # dispute, or a twin that is only this round's own claim (the pool counts it,
                # the bank does not), keep it from waiting
                read = verdict == "confirmed" and cid not in once
                said = (bank[cid].get("if_confirmed") if read else None) or bank[cid].get("uses")
                if not (
                    isinstance(said, dict)
                    and all(claim_why_waits(w) for w in said.get("why") or [])
                ):
                    continue
            try:
                if claim_card_waits(alone(cid), cid):
                    # one the bank holds contested (demoted included) is never released unsigned,
                    # whatever this round read
                    sound = cid not in bank or bank[cid].get("standing") in CLAIM_UNSIGNED_STANDINGS
                    # one reading alone (#840): it waits for another, or a signature
                    sound = sound and (said.get("card") is True if cid in bank else cid not in once)
                    sound = sound and cid not in doubted
                    waits[cid] = (waits[cid][0], True, sound and claim_card_unsigned(pool, cid))
            except (KeyError, TypeError):  # a claim out of form: it waits for nothing
                pass
    for cid, c in bank.items():
        verdict = (verdicts.get(cid) or {}).get("verdict")
        if verdict == "confirmed" and cid in once:
            # one that has nothing to be compared with leaves the claim as the bank holds it
            # (its `uses`: no key or card unless two forms agreed before, or it is signed), and so
            # does one that cannot be matched with a signed claim; any other is no second reading
            verdict = NOT_AGREED if _form_apart(verdicts[cid], c) else None
        if verdict == "confirmed" and isinstance(c.get("if_confirmed") or c.get("uses"), dict):
            # one read again for the explanation alone (#931) has no `if_confirmed`: what it did it may do
            out[cid] = c.get("if_confirmed") or c["uses"]
        elif verdict in (UNSETTLED, NOT_AGREED):
            # a tier 3 figure is taught only with a second source (#796), as the plan found it
            said = c.get("uses") if isinstance(c.get("uses"), dict) else {}
            teach = verdict == NOT_AGREED and (
                c.get("tier") != CLAIM_EXPERT_TIER or said.get("teach") is True
            )
            out[cid] = {"key": False, "teach": teach, "card": False, "why": [ONE_READING_WHY]}
            if waits is not None:
                waits.pop(cid, None)
        elif _verdict_differs(verdicts.get(cid), c):
            out[cid] = {
                "key": False,
                "teach": False,
                "card": False,
                "why": ["this round read the source differently"],
            }
        elif verdict is None and isinstance(c.get("uses"), dict):
            out[cid] = c["uses"]
        # the plan judged it with a second source that this round read differently
        alike = c.get("same_fact") if isinstance(c.get("same_fact"), list) else []
        lost = [
            e
            for e in alike
            if _verdict_differs(verdicts.get(e.get("claim")), bank.get(e.get("claim")))
        ]
        if lost and c.get("tier") == CLAIM_EXPERT_TIER:
            now = claim_uses(pool, cid, signed_only=signed_only)
            out[cid] = {k: bool(out[cid].get(k) and now[k]) for k in ("key", "teach", "card")}
            out[cid]["why"] = now["why"]
        got = out[cid]
        contested = c.get("standing") == "contested" and claim_needs_signature(c)
        if contested and (got.get("key") or got.get("card")):
            # read differently before: a physician settles it, whoever reads it again (#840)
            out[cid] = dict(got, key=False, card=False, why=[CLAIM_UNSETTLED_WHY])
    for c in new:
        if doubted.get(c["id"]) == "withdrawn" and c["id"] in out:
            out[c["id"]] = {"key": False, "teach": False, "card": False, "why": ["is withdrawn"]}
        elif c["id"] in once and c["id"] in out and c["id"] not in bank:
            teach = (
                out[c["id"]].get("teach") is True
            )  # a tier 3 figure: with a second source (#796)
            out[c["id"]] = {"key": False, "teach": teach, "card": False, "why": [ONE_READING_WHY]}
        elif c["id"] in doubted and c["id"] in out:
            open_ = doubted[c["id"]] == "disputed"
            if open_ or claim_needs_signature(c):
                why = [CLAIM_DISPUTE_WHY if open_ else CLAIM_UNSETTLED_WHY]
                out[c["id"]] = dict(out[c["id"]], key=False, card=False, why=why)
    return out


def _contested(claim):
    return claim.get("standing") == "contested"


def checks_status(cid, bank, verdicts, revised):
    """(status, settled by, what the page says) of a claim as the evidence file gives it."""
    v = verdicts.get(cid)
    if v:
        return CHECK_STATUS[v["verdict"]], "web", v.get("says")
    if (bank.get(cid) or {}).get("standing") in ("checked",) + CLAIMS_LIVE:
        return "confirmed", "bank", None  # not read again: as the bank holds it (its `uses`)
    return (
        "not verified",
        "not settled",
        ("not read against its page: written in the revision" if revised else "no verdict"),
    )


def expert_name(claim):
    """The source of an expert-opinion claim as its mark names it: body, title, year."""
    src = claim.get("source") if isinstance(claim.get("source"), dict) else {}
    name = checks_text(
        ", ".join(str(x) for x in (src.get("body"), src.get("title"), src.get("year")) if x)
    )
    return (name or "source not named").replace("*", "")[:EXPERT_NAME_MAX].rstrip()


def _card_source(cited, others):
    """The source line of a card: the claim it cites first (`cited`), its place and address; opened
    by EXPERT_MARK when that claim, or another the card rests on (`others`), is expert opinion."""
    src = cited.get("source") if isinstance(cited.get("source"), dict) else {}
    where = ", ".join(
        str(x) for x in (src.get("body"), src.get("title"), cited.get("locator")) if x
    )
    if claim_expert(cited):
        where = "%s: %s" % (EXPERT_MARK, where or "source not named")
    else:
        names = list(dict.fromkeys(expert_name(c) for c in others if claim_expert(c)))
        if names:
            where = "%s in part (%s); %s" % (EXPERT_MARK, "; ".join(names), where or "source")
    # the address stays whole, whatever the names before it: the card links to it
    url = "".join(str(cited.get("url") or "").split())
    url = url.replace("<!--", "").replace("-->", "").replace("|", "%7C")
    where, room = checks_text(where or "source"), max(CHECKS_NOTE_MAX - len(url) - 3, 100)
    return "%s — %s" % (where if len(where) <= room else where[: room - 1] + "…", url)


CARD_BEYOND = "the item check found it beyond its claims"
CARD_ADVICE = "it tells to do what was not shown to be needed in such a patient"


def _card_line(card, ids, claims, status, uses, flagged, today, waits=None, held_to=None):
    """A card's verdict line. `flagged`: why the item check holds it back, or None. `held_to`, {claim id:
    readings.claim_holds}: a card that states a figure or patients none of its claims holds waits, whatever its
    claims may do (#840)."""
    fact = card.get("fact")
    if not ids:
        return "- %s | dropped | no claims | tried: claims check" % fact
    unsigned = []  # the bank's ids of the claims whose signature the card waits for (#711)
    waits_for = None  # the first of them: the card's source is its (#756)
    may_go = True  # each of them a dose or threshold sound but for its signature (#756)
    held = [(waits or {})[cid][0] for cid in ids if cid in (waits or {})]  # all, re-gated later
    for cid in ids:
        st = status.get(cid, ("unknown",))[0]
        if st == "changed":
            return (
                "- %s | dropped | contradicted: claim %s changed on its page | tried: claims check"
                % (fact, cid)
            )
        if st != "confirmed":
            return "- %s | dropped | claim %s %s | tried: claims check" % (fact, cid, st)
        u = uses.get(cid) or {}
        if (waits or {}).get(cid, (None, False))[1]:  # no physician has signed it
            unsigned.append(waits[cid][0])
            waits_for = waits_for or cid
            may_go = may_go and waits[cid][2]
            continue
        if not u.get("card"):
            # the first reason that holds back a card: the key's tier 3 rule is no card's (#711)
            whys = [w for w in u.get("why") or [] if w != CLAIM_KEY_ONLY_WHY]
            why = (whys or ["not for a card"])[0]
            return "- %s | dropped | not released: %s | tried: claims check" % (
                fact,
                checks_text(why),
            )
    if flagged:
        return "- %s | dropped | %s | tried: claims check" % (fact, flagged)
    holds = card_holds(card, [x for cid in ids for x in (held_to or {}).get(cid, [])])
    if not holds and not unsigned:
        if len(held) < len(ids):
            return (
                "- %s | dropped | it states a figure or patients that no claim of it holds | tried: "
                "claims check" % fact
            )
        unsigned = held  # judged again by its own text at each preparation (claims_cards_signed)
    c = claims.get(waits_for or ids[0]) or {}
    src = c.get("source") if isinstance(c.get("source"), dict) else {}
    year = src.get("year")
    source = _card_source(c, [claims.get(cid) or {} for cid in ids])
    line = "- %s | %s | %s | %s" % (
        fact,
        "waiting" if unsigned else "verified",
        source.replace("(not in", "(in"),
        year if isinstance(year, int) else today,
    )
    if unsigned:
        line += " | signature: %s | claims: %s" % (
            ", ".join(dict.fromkeys(unsigned)),
            ", ".join(dict.fromkeys(held)),
        )
        if may_go and holds:
            line += " | %s" % UNSIGNED_OK
    return line


def _signing_fits(card, ids, claims, waits, held_to):
    """Whether the card's own text says what its claims do once those it waits for are signed."""
    held = []
    for cid in ids:
        held += (held_to or {}).get(cid, [])
        if (waits or {}).get(cid, (None, False))[1]:
            held += claim_holds(dict(claims.get(cid) or {}, standing="signed"), None)
    return card_holds(card, held)


def card_claim_line(fact, ids, claims, uses, waits, bank, when):
    """The claims a card rests on, for the owner to sign in his deck (cards.CARD_CLAIMS, #757): one
    JSON line, each claim under the id and point the bank holds it by (`waits`, checks_uses), or
    with no id when it holds none; first the one the card cites as its source, as _card_line does. A
    standing is the bank's word (`bank`), never the author's file's. `when`: checks_read_times."""
    cited = [cid for cid in ids if (waits.get(cid) or (None, False))[1]]
    rows = claim_rows(dict.fromkeys(cited[:1] + ids), claims, waits, bank)
    return json.dumps({"card_claims": fact, "claims": rows, **when}, ensure_ascii=False)


def claim_rows(ids, claims, waits, bank):
    """The claims `ids` as a card or the Signing view shows them (card_claim_line)."""
    rows = []
    for cid in ids:
        c = claims.get(cid) or {}
        to, _, point = (waits.get(cid) or ("",))[0].partition("@")
        row = {k: c[k] for k in CARD_CLAIM_FIELDS if c.get(k) is not None}
        row.update(
            id=to or None,
            point=point or None,
            standing=(bank.get(cid) or {}).get("standing") or "checked",
        )
        rows.append(row)
    return rows


CLASH_WHY = "one id names two claims"
UNREAD_WHY = "its text is not the one that was read against its page"
UNREACHED_WHY = "its page could not be read in this round"


def _claim_clashes(bank, new):
    """The ids under which the author's files give a claim that is not the one already held under it:
    another than the bank's, or two of the author's own. What a round may do with such an id would be
    read from one of them and its text from the other, so it may do nothing (#756)."""

    def says(c):
        return [c.get(k) for k in ("statement", "kind", "tier", "source", "url")]

    held, out = {cid: says(c) for cid, c in bank.items()}, set()
    for c in new:
        if held.setdefault(c["id"], says(c)) != says(c):
            out.add(c["id"])
    return out


def _card_replaces_mark(card, ids, claims, signed_ids):
    """Whether a verified card may take the place of one marked UNSIGNED (#756), by what it rests on:
    every claim that states a figure is signed, whatever its kind (a trial result can state a dose
    and needs no signature of its own), and there is such a claim or the card's own text states no
    figure. `signed_ids`: the bank's own claims it holds signed; a standing in the author's file is
    the author's word, never a signature. Whether the card's figure is the signed one is the item
    check's to say, not read here."""

    def figures(text, claim=None):
        src = (claim or {}).get("source")
        return claim_figures(text, src.get("year") if isinstance(src, dict) else None)

    stated = [
        cid for cid in ids if figures((claims.get(cid) or {}).get("statement"), claims.get(cid))
    ]
    if any(cid not in signed_ids for cid in stated):
        return False
    text = CLOZE_RE.sub(r"\2", "%s %s" % (card.get("cloze"), card.get("context")))
    return bool(ids) and (bool(stated) or not figures(text))


def checks_compose(
    folder,
    plan,
    today,
    revised=False,
    signing=False,
    signed_only=False,
    helpers=True,
    forms=None,
    kept=None,
    keyed=None,
    blueprints=(),
):
    """Record in `plan` the cards that may take the place of one marked UNSIGNED (CARDS_GATED_KEY,
    #756). Read the three checks' files of every written part and write its evidence file from them
    (the module's comment), its kit mended first (checks_cut). Stops (STOP_CHECKS) on a file not whole;
    after the one revision (`revised`), on a re-check not begun or not whole. `back`, what sends the
    round back, as counts per kind of the usage record; `faults`, each of them, for the author; `settled`,
    how many were settled without him: sentences `narrowed` or `cut` at either check that he has not written
    anew since, cards beyond their claims held back now. `signing`: the learner has a signing page, so each
    card that may be released gets its claims (card_claim_lines, #757). `signed_only`: as in
    checks_uses; `helpers`, `forms`: as in checks_read; `kept`: {claim id: the form two earlier
    readers gave of a bank claim} (readings.kept_readings). A claim read in both parts counts by its worse
    verdict. `keyed`, a dict when given, gets {sealed file: keyed_figures}. `blueprints`: where an item's sub-topic is
    looked up (claims_search.item_blueprints). Returns the counts, never content.
    `explanation`: what became of the Under the hood explanation, a part that is checked as the others are but
    is in none of the other counts, which are printed (_compose_concept); None without one."""
    bank = checks_bank_claims(folder)
    parts = [
        s
        for s in SEALED_FILES
        if os.path.isfile(os.path.join(folder, s)) and os.path.getsize(os.path.join(folder, s))
    ]
    every = parts + concept_parts(folder, plan)
    missing = []
    for s in every:
        for m in checks_missing(folder, s, revised):
            if m == "recheck":
                missing.append(
                    "%s (not checked again since the revision)" % (CHECKS_ITEM % checks_part(s))
                )
                continue
            missing.append(
                {"claims": CHECKS_VERDICTS, "solver": CHECKS_SOLVER, "item": CHECKS_ITEM}[m]
                % checks_part(s)
            )
    if missing:
        die(
            "%s in %s: %s not whole. Nothing was stashed. Start its helper again (claims_check.md, "
            "solver.md, item_check.md), then run this command again"
            % (STOP_CHECKS, folder, ", ".join(missing))
        )
    new = {s: checks_new_claims(folder, s) for s in every}
    verdicts, used = {}, checks_used(folder)
    for s in every:
        for cid, v in checks_read(folder, s, used, helpers, forms).items():
            verdicts[cid] = _worse(verdicts[cid], v) if cid in verdicts else v
    plan.pop(CARDS_CLAIMS_KEY, None)
    plan[CARDS_SIGNATURES_KEY] = {}
    if signing:
        plan[CARDS_CLAIMS_KEY] = {}
    plan[CARDS_TWICE_KEY] = True  # a figure's second reading was compared (#840)
    plan[CARDS_GATED_KEY] = {}  # this check's alone: what the plan held of it is not trusted
    all_new = [c for s in every for c in new[s]]
    waits = {}
    doubt = checks_bank_doubt(folder)
    uses = checks_uses(bank, all_new, verdicts, today, waits, signed_only, doubt)
    clashes = _claim_clashes(bank, all_new)
    for cid in clashes:
        uses[cid] = {"key": False, "teach": False, "card": False, "why": [CLASH_WHY]}
        waits.pop(cid, None)
    for c in all_new:
        if c["id"] not in verdicts and c["id"] not in clashes:
            uses[c["id"]] = {"key": False, "teach": False, "card": False, "why": [UNREAD_WHY]}
        elif (verdicts.get(c["id"]) or {}).get("verdict") == UNSETTLED:
            uses[c["id"]] = {"key": False, "teach": False, "card": False, "why": [ONE_READING_WHY]}
        elif (verdicts.get(c["id"]) or {}).get("verdict") == "unreachable":
            uses.setdefault(
                c["id"], {"key": False, "teach": False, "card": False, "why": [UNREACHED_WHY]}
            )
    # (`endorsed` is the bank's to say: an author's own is not believed, #795)
    claims = {c["id"]: {k: v for k, v in c.items() if k != "endorsed"} for c in all_new}
    claims = dict(bank, **claims)
    signed_ids = {cid for cid, c in bank.items() if c.get("standing") == "signed"}
    signed_ids -= {c["id"] for c in all_new}
    held_to = _held_to(claims, verdicts, kept or {}, bank)
    held_to.update(dict.fromkeys(clashes, []))
    wrong = {cid: v for cid, v in verdicts.items() if v["verdict"] in WRONG and cid in claims}
    aside = _explained_alone(folder, parts, all_new) if every != parts else ()
    # the rulings first (#940): a claim that only what is optional now rested on sends nothing back
    asked = {s: checks_ruled(folder, s) for s in parts}
    before = {s: checks_optional(folder, s) for s in parts}
    for s in parts:
        _make_optional(folder, s, not_standing(asked[s]))
    author = _authors_claims(folder, every, claims, wrong)

    def stands(cid):
        """Whether an action may go on resting on a claim (#939): its page bears it out and it may carry a
        sentence; or the author is to settle it first, and it is read again. One whose page could not be reached
        is as the bank holds it, as if nobody had looked: a site that is down says nothing against it. One that the
        bank does not hold is borne out by nobody then."""
        may = uses.get(cid) or {}
        if not revised and (cid in author or may.get("why") in ([UNREAD_WHY], [CLASH_WHY])):
            return True
        down = (verdicts.get(cid) or {}).get("verdict") == "unreachable"
        sound = checks_status(cid, bank, {} if down else verdicts, revised)[0] == "confirmed"
        return cid in claims and sound and bool(may.get("teach") or may.get("key"))

    for s in parts:
        _make_optional(folder, s, checks_unsupported(folder, s, stands))
    optional = {s: checks_made_optional(folder, s) for s in parts}
    ruled = {s: main_faults(asked[s]) + unruled_faults(asked[s]) for s in parts}
    out = {
        "claims": dict.fromkeys(("confirmed", "changed", "overstated", "not verified"), 0),
        "bank": 0,
        "bank_claims": checks_bank_counts(folder, parts, bank, verdicts),
        "findings": {},
        "unknown_kinds": {},
        "keys_not_signed": 0,
        "back": {},
        "faults": [],  # the same, each with what it says: written for the author, never printed
        "wrong": wrong,  # the claims whose page does not bear them out, his or not: for the same
        "contradicted": {},
        "narrowed": 0,
        "cut": 0,
        "settled": 0,
        "shown": 0,  # findings and claims not confirmed that the examiner reads beside a block
        "made_optional": sum(map(len, optional.values())),
        "demands": _demand_fates(folder, parts, asked, before, () if revised else ruled),
    }
    for cid in author:  # one that two parts cite is one
        _count_back(
            out, "claim_" + wrong[cid]["verdict"], claim=cid, note=finding_text(wrong[cid], "says")
        )
    told = [str(e.get("was")) for e in checks_mended(folder, CONCEPT_FILE).values()]
    told = set(citation_ids("\n".join(told))) | set(
        checks_cited(folder, CONCEPT_FILE) if aside else ()
    )
    for cid in sorted(
        set(aside) - told
    ):  # listed nowhere, as no file names it; counted all the same
        out["claims"][checks_status(cid, bank, verdicts, revised)[0]] += 1
    for s in parts:
        part = _compose_part(
            folder,
            s,
            plan,
            bank,
            [c for c in new[s] if c["id"] not in aside],
            claims,
            verdicts,
            uses,
            today,
            revised,
            out,
            waits,
            signed_ids,
            signing,
            held_to,
            wrong,
            author,
            every,
            ruled[s],
            _advice_ruled_out(folder, s, asked[s], optional[s], blueprints),
        )
        if optional[s]:
            rows = "".join(_optional_line(name, x) for name, x in optional[s])
            part += MADE_OPTIONAL % (rows + _still_offered(folder, s, optional[s], blueprints))
        with open(os.path.join(folder, EVIDENCE_FOR[s]), "w", encoding="utf-8") as fh:
            fh.write(part)
        if keyed is not None:
            keyed[s] = keyed_figures(folder, s, claims, uses, waits, bank)
    out["settled"] += out["narrowed"] + out["cut"]
    out["explanation"] = None
    if every != parts:
        out["explanation"] = _compose_concept(
            folder, every, bank, claims, verdicts, uses, revised, out, wrong, author
        )
    out["send_back"] = bool(not revised and out["back"])
    return out


# ---- the Under the hood explanation (rule 17, #930)
#
# It is a part of its own (CONCEPT_FILE), read by the claims checker and the item checker as the round's other
# parts are, and mended as a teaching block is (checks_cut). Three things differ, since nobody reads it after
# them: no examiner qualifies a sentence of it, and the learner gets it from the page. So a sentence there on any
# claim that was not confirmed on its page, or that may not teach, is a fault; what cannot be mended, and any
# other finding, is its author's, once; and after his revision the round goes without an explanation that
# still has one. Nothing of it is in the parts' evidence files, which the examiner reads, nor in a count or a
# warning that is printed: it has an evidence file of its own, for its author (CONCEPT_EVIDENCE).

CONCEPT_HEADER = (
    "# The Under the hood explanation, checked: written by cme.py finish-prepare for its author alone "
    "(references/standards_concept.md, rule 17)"
)
CONCEPT_KEPT_WORDS = (
    CONCEPT_MIN_WORDS // 2
)  # after the one revision, mending may leave it this short


def _explained_alone(folder, parts, new):
    """The ids of the author's claims `new` that no file of the round's `parts` names, nor named before a sentence
    of theirs was mended: no evidence file of a part lists them, since what such a claim says may be the
    explanation's, which may have cited it until that was mended."""
    texts = [os.path.join(folder, name) for s in parts for name in (s, text_file(s))]
    text = "\n".join(read_text(path) for path in texts if os.path.isfile(path))
    was = [str(e.get("was")) for s in parts for e in checks_mended(folder, s).values()]
    text = "\n".join([text] + was)
    # and one that an earlier run found there: what supported an action is not named once that is optional (#939)
    record = _concept_record(folder) or {}
    seen = record.get("named") if isinstance(record.get("named"), list) else []
    named = {
        c["id"] for c in new if re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(c["id"]), text)
    }
    named |= {cid for cid in seen if isinstance(cid, str)}
    if record:  # one begun before the record was kept goes on without
        save_json(dict(record, named=sorted(named)), os.path.join(folder, CONCEPT_GIVEN))
    return {c["id"] for c in new} - named


def _concept_flaws(folder):
    """concept_flaws of the explanation as it stands; {} for a file that holds none."""
    body = concept_block(read_text(os.path.join(folder, CONCEPT_FILE)))[1]
    return concept_flaws(body) if body else {}


def _compose_concept(folder, every, bank, claims, verdicts, uses, revised, out, wrong, author):
    """Mend the explanation and judge what is left of it (the comment above); write CONCEPT_EVIDENCE. What is its
    author's is added to `back` of `out` by its kind, CONCEPT_FAULT for one that the mending left too short or
    broken, and each sentence mended to `settled`. Returns {"kept": does the round have it, should it not go
    back, "broken": the flaws (concept_flaws) that the mending made}."""
    theirs = () if revised else author  # never a second time
    was, left = _concept_as_given(folder), []
    found = _item_lines(folder, CONCEPT_FILE, every, claims)
    unsure = {}
    for cid in checks_cited(folder, CONCEPT_FILE):
        status, _, says = checks_status(cid, bank, verdicts, revised)
        may = uses.get(cid) or {}
        if cid not in wrong and (status != "confirmed" or may.get("teach") is not True):
            why = says if status != "confirmed" else (may.get("why") or ["may not teach"])[0]
            unsure[cid] = {"verdict": "not_verified", "says": why}
    # only by a claim that stands, or that the page was read for, is a change shown to be safe
    sound = {cid: c for cid, c in claims.items() if cid not in unsure}
    cut, _ = checks_cut(folder, CONCEPT_FILE, sound, wrong, theirs, found, left)
    checks_cut(folder, CONCEPT_FILE, claims, unsure, theirs, [], left, stands=False)
    path = os.path.join(folder, CONCEPT_FILE)
    before = read_text(path)
    text = concept_headed(before)  # a heading goes with what stood under it
    if text != before:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        _note_mended(folder, CONCEPT_FILE, before, text)
    _concept_mended(folder)
    body, now = concept_block(text)[1], _concept_flaws(folder)
    broken = [k for k in now if k not in was]

    def held(sentence):
        return _claims_say(sentence, bank, claims, verdicts, dict(unsure, **wrong), revised)

    lines, n = [CONCEPT_HEADER, ""], 0
    for cid in checks_cited(folder, CONCEPT_FILE):  # those that the text still rests on
        why = wrong.get(cid) or unsure.get(cid)
        if why:
            n += 1
            lines += [
                "### %d. %s: %s" % (n, cid, checks_text((claims.get(cid) or {}).get("statement"))),
                "**Status:** %s" % checks_status(cid, bank, verdicts, revised)[0],
                "**What the source says:** %s" % checks_text(why.get("says")),
                "",
            ]
    findings = [
        f
        for f in _findings(folder, CONCEPT_FILE, found, claims, uses, {}, revised)
        if (f["kind"], f["item"], f["block"], f["sentence"]) not in cut
    ]
    stays = {sentence_key(f["stands"]): f for f in left}
    here = {"part": CONCEPT_FILE, "block": "the explanation %s" % BLOCK_CONCEPT}
    for f in findings:
        known = f["kind"] in ITEM_SEND_BACK
        kind = f["kind"] if known else CONCEPT_FAULT
        label = ITEM_FINDINGS[kind][1] if known else "the explanation is at fault"
        _count_back(out, kind, title=label, sentence=f["sentence"], note=f["note"], **here)
        stuck = stays.pop(sentence_key(said_in(body or "", f["sentence"] or "") or ""), None)
        n += 1
        quoted = '"%s" — ' % checks_text(f["sentence"]) if f["sentence"] else ""
        label = ITEM_FINDINGS[f["kind"]][1] if f["kind"] in ITEM_FINDINGS else None
        lines += [
            "### %d. Item check" % n,
            "**Status:** %s" % (label or UNKNOWN_KIND_LABEL % kind_name(f["kind"])),
            *(_left_fields(held(stuck["stands"]), stuck["left"]) if stuck else ()),
            "**Note:** %s%s" % (quoted, checks_text(f["note"])),
            "",
        ]
    for f in stays.values():
        kind = f["cut"][0]
        label = CLAIM_FAULTS.get(kind) or ITEM_FINDINGS[kind][1]
        said = {"sentence": f["stands"], "note": "left in: %s" % LEFT_WHY.get(f["left"])}
        _count_back(out, kind, title=label, **dict(here, **said))
        lines += [
            "### Left in",
            "**Status:** %s" % (CLAIM_FAULTS.get(f["cut"][0]) or ITEM_FINDINGS[f["cut"][0]][1]),
            *_left_fields(held(f["stands"]), f["left"]),
            '**Note:** "%s"' % checks_text(f["stands"]),
            "",
        ]
    for e in checks_mended(folder, CONCEPT_FILE).values():
        said = _mended_lines(e, text, findings, held)
        out["settled"] += bool(said)
        lines += said
    if broken:
        note = "; ".join(now[k] for k in broken)
        _count_back(out, CONCEPT_FAULT, title="what the mending left of it", note=note, **here)
        lines += ["### What the mending left: %s" % "; ".join(now[k] for k in broken), ""]
    with open(os.path.join(folder, CONCEPT_EVIDENCE), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    # one that its author wrote short or out of form is none of this: the lint stops the round for it
    spent = "short" in broken and concept_words(body) < CONCEPT_KEPT_WORDS
    return {"kept": not (findings or stays or spent), "broken": broken}


def _count_back(out, kind, **fault):
    """One more fault of `kind` that is the author's to mend, and what it is, for him alone (send_back.py)."""
    out["back"][kind] = out["back"].get(kind, 0) + 1
    out["faults"].append(dict(fault, kind=kind))


# ---- what the round asks for (#939, #940; what a ruling means: rulings.py)


def checks_asked(folder, sealed):
    """What the checker was given of a part to rule on (CHECKS_ASKED), what the first check was given of the items
    that are as they were (FIRST) before it; None when nobody asked him, as an older engine did not."""
    paths = [checks_file(folder, CHECKS_ASKED, sealed, first) for first in (True, False)]
    if not any(map(os.path.isfile, paths)):
        return None
    return [x for path in paths for x in checks_lines(path) if finding_text(x, "id")]


def checks_ruled(folder, sealed):
    """What a part asks for and marks by, each with the checker's ruling (rulings.demands_ruled); [] when
    nobody asked him."""
    rows, path = checks_asked(folder, sealed), os.path.join(folder, sealed)
    if rows is None or not os.path.isfile(path):
        return []
    lines, before = _checker_lines(folder, sealed), checks_optional(folder, sealed)
    return demands_ruled(read_text(path), rows, lines, before)


def checks_rule_anew(folder, sealed, same):
    """What the checker was given to rule on is written anew: of his rulings on the older list only those on `same`
    (the ids that ask for the same by now) are left in his file. A ruling is on the words it was given on."""
    path, same = checks_file(folder, CHECKS_ITEM, sealed), [demand_key(x) for x in same]
    ids = [demand_key(x["id"]) for x in checks_asked(folder, sealed) or ()]

    def on_these(x):
        return "ruling" not in x or ruling_on(finding_text(x, "item"), ids) in same

    rows = checks_lines(path)
    kept = [x if on_these(x) else {k: v for k, v in x.items() if k != "ruling"} for x in rows]
    kept = [
        x for x, was in zip(kept, rows) if x is was or x.get("kind")
    ]  # one that is a finding too
    if kept != rows:
        _write_lines(path, kept)


def checks_optional(folder, sealed):
    """What was made optional in a part, at either check (_make_optional): a demand of rulings.demands_ruled
    each, with `blocks`, the teaching that was taken out with it."""
    return checks_lines(checks_file(folder, CHECKS_OPTIONAL, sealed))


def checks_made_optional(folder, sealed):
    """[(an element's id, its line of CHECKS_OPTIONAL)] of the actions that the checks made optional, as the part's
    rubrics stand."""
    rows, out = checks_optional(folder, sealed), []
    for kid, elements in parse_rubrics(read_text(os.path.join(folder, sealed)))[0].items():
        for n, e in enumerate(elements, 1):
            same = (kid, element_asks(e)[0])
            mine = [x for x in rows if is_optional(e) and (x.get("item"), x.get("asks")) == same]
            out += [("%s.%d" % (kid, n), mine[-1])] if mine else []
    return out


def checks_unsupported(folder, sealed, stands):
    """The actions of a part whose support did not stand (#939): none of the claims that its rubric names for it
    `stands`. Never an item's main decision, whose support is held as the key's own claims are
    (checks_key_claims)."""
    text = read_text(os.path.join(folder, sealed))
    elements, out = parse_rubrics(text)[0], []
    for kid, n, main, ids in support_cited(text):
        if not main and not any(stands(cid) for cid in ids):
            asks, support = element_asks(elements[kid][n - 1])
            one = {"id": "%s.%d" % (kid, n), "item": kid, "n": n, "asks": asks, "support": support}
            out.append(dict(one, ruling=SUPPORT, why=""))
    return out


def _make_optional(folder, sealed, down):
    """Make the actions `down` of a part optional in its sealed file, take the teaching written for them out of its
    kit, and keep what was done (CHECKS_OPTIONAL). It costs no mark then, and no second pass: the learner is
    credited for it, or hears nothing of it. The change is the engine's: his author's revision is not held to
    the older line, and the re-check does not take the item for another."""
    if not down:
        return
    kit, files = KIT_FOR[sealed], {n: os.path.join(folder, n) for n in part_files(sealed)}
    was = {n: read_text(path) if os.path.isfile(path) else "" for n, path in files.items()}
    given, items = _items_given(folder, sealed), _items_now(folder, sealed)[0]["items"]
    now = dict(was)
    with open(checks_file(folder, CHECKS_OPTIONAL, sealed), "a", encoding="utf-8") as fh:
        for d in down:
            now[sealed] = made_optional(now[sealed], d["item"], d["n"], d["ruling"] == SUPPORT)
            now[kit], taken = without_element(now[kit], d["id"])
            row = {k: d[k] for k in ("id", "item", "asks", "support", "ruling", "why")}
            fh.write(json.dumps(dict(row, blocks=taken), ensure_ascii=False) + "\n")
    for name in [n for n in files if now[n] != was[n]]:
        with open(files[name], "w", encoding="utf-8") as fh:
            fh.write(now[name])
        note_engine_change(folder, name, was[name], now[name])
    note_lint_mended(folder, kit, was[kit], now[kit])
    if given:
        after = _items_now(folder, sealed)[0]["items"]
        same = [kid for kid in after if given["items"].get(kid) == items.get(kid)]
        given["items"].update({kid: after[kid] for kid in same})
        save_json(given, checks_file(folder, CHECKS_GIVEN, sealed))


def _optional_line(name, x):
    """The evidence file's line on an action made optional (checks_wrong reads the wrong ones again)."""
    how, why = OPTIONAL_HOW.get(x.get("ruling"), OPTIONAL_HOW[None]), checks_text(x.get("why"))
    return "- %s: %s.%s\n" % (name, how, " " + why if why else "")


def _still_offered(folder, sealed, optional, blueprints):
    """A line on the actions made optional that the results bank's line `Add if not ordered` names (#941)."""
    line = "; ".join(ADD_IF_RE.findall(read_text(os.path.join(folder, sealed))))
    if not line:
        return ""
    finder = DemandNames(SubjectIndex(subject_list()), *blueprints)
    on = [name for name, x in optional if finder.found(finder.asked(x["asks"], None), line)]
    return STILL_OFFERED % ", ".join(on) if on else ""


def checks_wrong(text):
    """{(key id, number of the rubric element): why} of the actions that a part's evidence file calls wrong for the
    patient (#940)."""
    found = re.findall(r"^- (\w+)\.(\d+): %s\.(?: (.*))?$" % WRONG_LINE, text or "", re.M)
    return {(kid, int(n)): why or "the check gives no reason" for kid, n, why in found}


def _demand_fates(folder, parts, asked, before, ruled):
    """What became of what the round asks for, as counts for the usage record (#940); None when nobody was asked.
    `demands`: what he ruled on, a best answer only where it is the item's main decision, with what was made
    optional before (`before`) and is on no list any more; `actions`: those of them that could be made optional,
    being no main decision, keyed option or best answer; `optional`, `wrong`: made so, at either check;
    `sent_back`: the main decisions for which the round now goes back (`ruled`: none after the revision)."""
    if all(checks_asked(folder, s) is None for s in parts):
        return None

    def named(some):  # each once, though its author asked for it again
        return {(x.get("item"), x.get("asks")): x for s in parts for x in some(s)}

    made = named(lambda s: checks_optional(folder, s))
    now = [d for s in parts for d in asked[s] if d["n"] or d["main"]]
    gone = set(named(before.get)) - {(d["item"], d["asks"]) for d in now}
    wrong = sum(x.get("ruling") == WRONG_HERE for x in made.values())
    back = [f for s in parts if ruled for f in ruled[s] if f["kind"] == "main_decision"]
    actions = sum(not d["main"] for d in now) + len(gone)
    counts = {"demands": len(now) + len(gone), "actions": actions}
    counts.update(optional=len(made) - wrong, wrong=wrong)
    return dict(counts, sent_back=len(back))


def _authors_claims(folder, parts, claims, wrong):
    """The ids of the claims of `wrong` that go back to the author (mending.claim_mended_by), by every
    place the round's parts cite them in; never one that nothing cites. A line that is no block, key or card (a
    rubric's, against author_claims.md §3) decides as a key does, but for what supports one of its actions
    (checks_cited); and what rests on a claim rests on its second source too, the cited claim that shares its
    `fact`."""
    places = {}
    for s in parts:
        for cid, blocks in checks_cited(folder, s).items():
            places.setdefault(cid, []).extend(blocks)
        kit = os.path.join(folder, text_file(s))
        kit_text = CARD_RE.sub("", read_text(kit)) if os.path.isfile(kit) else ""
        sealed_text = without_support(read_text(os.path.join(folder, s))) if s in KIT_FOR else ""
        for cid in citation_ids(sealed_text + "\n" + BLOCK_RE.sub("", kit_text)):
            places.setdefault(cid, []).append(s)

    def fact(cid):
        return str(claims[cid].get("fact") or cid)

    alike = {}
    for cid in places:
        if cid in claims:
            alike.setdefault(fact(cid), []).extend(places[cid])
    return {
        cid
        for cid, v in wrong.items()
        if cid in places
        and claim_mended_by(claims[cid], alike[fact(cid)], v.get("says")) == BY_AUTHOR
    }


def keyed_figures(folder, sealed, claims, uses, waits, bank):
    """The doses, thresholds and other figures that the part's keys cite and may rest on, and that nobody
    has signed: a key may only where two readings agree (`uses`, #840). In full under the bank's ids, as
    card_claim_line gives them (#842)."""
    path = os.path.join(folder, sealed)
    cited = checks_key_claims(read_text(path) if os.path.isfile(path) else "")
    ids = [
        cid
        for cid in dict.fromkeys(cid for ids in cited.values() for cid in ids)
        if uses.get(cid, {}).get("key") is True
        and claim_needs_signature(claims.get(cid) or {})
        and (bank.get(cid) or {}).get("standing") != "signed"
    ]
    return [c for c in claim_rows(ids, claims, waits, bank) if c["id"]]


def _checker_lines(folder, sealed):
    """The item checker's findings of a part that stand: the re-check's, and the first check's on the items
    that are as they were (checks_recheck)."""
    paths = [checks_file(folder, CHECKS_ITEM, sealed, first) for first in (True, False)]
    rows = [x for path in paths for x in checks_lines(path) if "end" not in x]
    rows = [x for i, x in enumerate(rows) if x not in rows[:i]]
    if sealed == CONCEPT_FILE:  # it has one block, whatever he called it
        kid, path = None, os.path.join(folder, sealed)
        if os.path.isfile(path):
            kid = concept_block(read_text(path))[0]
        rows = [dict(x, item=kid, block="%s %s" % (kid, BLOCK_CONCEPT)) for x in rows if kid]
    return rows


def _part_says(folder, sealed):
    """[(block, item, its text, its claims, where)] of what a part says as a fact: its prepared blocks, its keys'
    prose and rubrics (both shown at the item's `model` block), and its cards (`claims`, else None: each
    sentence names its own). Never the text to present or the results bank: an option there may be wrong on purpose."""
    kit, path = os.path.join(folder, text_file(sealed)), os.path.join(folder, sealed)
    text = read_text(kit) if os.path.isfile(kit) else ""
    key = read_text(path) if os.path.isfile(path) else ""
    blocks = parse_blocks(CARD_RE.sub("", text), text_file(sealed))[0]
    out = [(bid, re.split(r"[. ]", bid)[0], body, None, "") for bid, body in blocks.items()]
    out += [("%s model" % kid, kid, prose, None, "") for kid, prose in key_prose(key).items()]
    for kid, elements in parse_rubrics(key, sealed)[0].items():
        counted = [e for e in elements if not is_optional(e)]  # the others claim nothing (#939)
        said = "\n".join(e[k] for e in counted for k in ("element", "step") if e.get(k))
        out.append(("%s model" % kid, kid, said, None, "in the rubric"))
    for card in parse_cards(text, text_file(sealed))[0]:
        said = CLOZE_RE.sub(r"\2", "%s\n%s" % (card.get("cloze"), card.get("context")))
        ids = citation_ids("[%s]" % (card.get("claims") or ""))
        out.append(("card %s" % card.get("fact"), card.get("item"), said, ids, ""))
    return out


def _item_lines(folder, sealed, parts=(), claims=None):
    """The item checker's lines of a part, and one more for each other place in it that says, word for word and
    on the same claims, a teaching sentence that he found beyond them, in this part or another of the round
    (`parts`): he names one place, and a key, a rubric or a model answer that says the same has the
    same fault, which is the author's. Two ids whose statements are the same are one claim (`claims`). Not a
    sentence of one or two words: an item of a list says what its lead-in makes of it. Of a finding on the
    explanation only the sentence comes with the copy, which the examiner may read, never the note."""
    says, out = _part_says(folder, sealed), []

    def at(x):
        block = " ".join((finding_text(x, "block") or "").split())
        return block.lower(), sentence_key(finding_text(x, "sentence")), ""

    def named_as(ids):
        said = {cid: str(((claims or {}).get(cid) or {}).get("statement") or cid) for cid in ids}
        return {" ".join(x.split()) for x in said.values()}

    def findings(s):
        return [x for x in _checker_lines(folder, s) if not is_ruling(x)]

    named = {at(x) for x in findings(sealed)}
    for s in [sealed] + [p for p in parts if p != sealed]:
        kit, mended = os.path.join(folder, text_file(s)), checks_mended(folder, s)
        text = read_text(kit) if os.path.isfile(kit) else ""
        for x in findings(s):
            out += [x] if s == sealed else []
            block, said = at(x)[0], finding_text(x, "sentence") or ""
            if mended_by(x.get("kind"), block) != BY_ENGINE or is_card(block):
                continue
            # as it stands, or as it stood before an earlier run mended it: with its claims
            said = sentence_in(text, block, said) or mended.get(at(x)[:2], {}).get("was") or said
            on, words = citation_ids(said), len(sentence_key(said).split())
            for bid, item, body, ids, where in says if words > 2 else ():
                same = said_in(body, said) if bid.lower() != block else None
                if not same or (ids is not None and not ids):
                    continue
                theirs = citation_ids(same) if ids is None else ids
                if on and not named_as(theirs) <= named_as(on):
                    continue
                why = finding_text(x, "note") if s != CONCEPT_FILE or s == sealed else None
                note = "; ".join(n for n in (where, why) if n)
                copy = dict(x, block=bid, item=item, sentence=same, note=note)
                if at(copy)[:2] + (where,) not in named:
                    named.add(at(copy)[:2] + (where,))
                    out.append(copy)
    return out


def checks_mended(folder, sealed):
    """What `checks_cut` did to the part's kit so far, at the first check and at the re-check: its lines
    of CHECKS_CUT, {"cut": [kind, item, block, the sentence as quoted], "was": it as it stood, with its claims,
    "now": what stands there instead (none: taken out; the same: the checker says that it stands, though its
    claim does not), "note", "refused": why the narrowed one was not let in}, the last for a sentence
    mended twice. By its (block, sentence_key)."""
    out = {}
    for x in checks_lines(checks_file(folder, CHECKS_CUT, sealed)):
        if isinstance(x.get("cut"), list) and len(x["cut"]) == 4:
            out[str(x["cut"][2]).lower(), sentence_key(x["cut"][3])] = x
    return out


def checks_cut(
    folder, sealed, claims=None, wrong=None, author=(), lines=None, left=None, stands=True
):
    """Mend the part's kit where a fault is not the author's (mending.py, ADR 0051), and keep what was
    done (checks_mended): each sentence of a teaching block that the item check finds beyond its
    claims, narrowed as its line says or taken out; and each of the rest that rests on a claim of
    `wrong` ({id: its verdict line}), taken out. One on a claim of `author` too is left to him, as the
    claim is. Run again, it changes nothing. Returns ({(kind, item, block, sentence)} of the findings
    settled, now or by an earlier run, how many were not). `claims`: {id: claim}, those that stand and those of
    `wrong`, by which alone a change is shown to be safe; `lines`: _item_lines; `stands`:
    a sentence that the checker narrowed stands, though it rests on a claim of `wrong`, whose page he read;
    `left`, a list when given, gets the faults that could be neither narrowed nor taken out: each with its
    `cut`, that key, the sentence as it `stands`, and `left`, why it could not go (LEFT_WHY)."""
    kit = os.path.join(folder, text_file(sealed))
    if not os.path.isfile(kit):
        return set(), 0
    text, claims, wrong = read_text(kit), claims or {}, wrong or {}
    unmended, found = text, []
    for x in _item_lines(folder, sealed, claims=claims) if lines is None else lines:
        block = " ".join((finding_text(x, "block") or "").split())
        sentence = finding_text(x, "sentence")
        if mended_by(x.get("kind"), block) != BY_ENGINE or is_card(block) or not sentence:
            continue
        item = key_id(finding_text(x, "item")) if finding_text(x, "item") else None
        found.append(
            {
                "cut": (x["kind"], item, checks_text(block), sentence),
                "kind": x["kind"],
                "block": block,
                "sentence": sentence,
                "narrowed": finding_text(x, "narrowed"),
                "note": finding_text(x, "note"),
                "alone": x.get("alone"),
            }
        )
    before = checks_mended(folder, sealed).values()
    kept = [(e["cut"][2], e["now"]) for e in before if e.get("now") and stands]
    kept += [(f["block"], sentence_in(text, f["block"], f["sentence"])) for f in found]
    rest = resting_on(text, wrong, author, kept)
    for f in rest:
        kid = key_id(f["block"].split(" ")[0].split(".")[0])
        f["cut"] = ("claim_" + wrong[f["claim"]]["verdict"], kid, f["block"], f["sentence"])
    text, done, stay = mend(
        text, [f for f in found if not _rests_on(text, f, author)] + rest, claims, wrong
    )
    if done:
        with open(kit, "w", encoding="utf-8") as fh:
            fh.write(text)
        note_lint_mended(folder, text_file(sealed), unmended, text)
        _note_mended(folder, sealed, unmended, text)
        with open(checks_file(folder, CHECKS_CUT, sealed), "a", encoding="utf-8") as fh:
            for f, was, now, why in done:
                row = {"cut": list(f["cut"]), "was": was, "now": now, "note": f.get("note")}
                row = {k: v for k, v in dict(row, refused=why).items() if v is not None}
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    cut, all_ = {f["cut"] for f, _, _, _ in done}, checks_mended(folder, sealed)
    for f in found:  # mended by an earlier run, or by another finding on the same sentence
        gone = sentence_in(text, f["block"], f["sentence"]) is None
        if gone and (f["cut"][2].lower(), sentence_key(f["sentence"])) in all_:
            cut.add(f["cut"])
    if left is not None:
        left += [dict(f, stands=was, left=why) for f, was, why in stay]
    return cut, len({f["cut"] for f in found} - cut)


def _rests_on(text, f, claims):
    """Does the sentence a finding quotes rest on one of `claims`, as it stands in the kit?"""
    return bool(set(citation_ids(sentence_in(text, f["block"], f["sentence"]) or "")) & set(claims))


def checks_bank_counts(folder, parts, bank, verdicts):
    """What the round did with the bank's claims (issue #422), counts only: `cited` (cited by a
    written part), `reread` (on a claims checker's list), of those `confirmed`, `disputed`
    (changed or overstated on the page) and `unreachable`, and `extra` (read again as due, with the
    setting `claims_reread`), with the claims `offered` and `usable` by use (issue #523), and,
    when there is any, `elsewhere`: those cited that only a search of the whole bank gave (#801)."""
    cited, listed = set(), {}
    for s in parts:
        cited.update(cid for cid in checks_cited(folder, s) if cid in bank)
        new = {c["id"] for c in checks_new_claims(folder, s)}
        listed.update((c["id"], c) for c in checks_rereads(folder, s) if c["id"] not in new)
    got = [(verdicts.get(cid) or {}).get("verdict") for cid in listed]
    found = {c["id"] for c in checks_found_claims(folder) if bank.get(c["id"]) == c}
    return {
        **({"elsewhere": len(cited & found)} if cited & found else {}),
        "cited": len(cited),
        "reread": len(listed),
        "confirmed": got.count("confirmed"),
        "disputed": got.count("changed") + got.count("overstated"),
        "unreachable": got.count("unreachable"),
        "extra": sum(1 for c in listed.values() if c.get("reread_why") == "due"),
        **checks_bank_offered(folder),
    }


def _compose_part(
    folder,
    sealed,
    plan,
    bank,
    new,
    claims,
    verdicts,
    uses,
    today,
    revised,
    out,
    waits=None,
    signed_ids=(),
    signing=False,
    held_to=None,
    wrong=None,
    author=(),
    parts=(),
    ruled=(),
    advice=(),
):
    """One part's evidence file, its kit mended first, its counts added to `out`. `wrong`: the claims
    whose page does not bear them out, {id: verdict line}; `author`: those of them that go back; `parts`:
    all of the round, whose findings may be on words that this one has too; `ruled`: the findings that the
    rulings on what it asks for are (rulings.main_faults, unruled_faults); `advice`: those on what it advises
    (_advice_ruled_out), which come before the checker's own on the same sentence: one that says too much and
    advises what does not stand is not made right by saying less."""
    author = () if revised else author  # never a second time
    found, left = _item_lines(folder, sealed, parts, claims), []  # before the kit is mended
    found = [x for x in found if not _moot(folder, sealed, x)]
    stand = {c for c in claims if checks_status(c, bank, verdicts, revised)[0] == "confirmed"}
    stand -= {c for c in stand if (uses.get(c) or {}).get("why") == [CLASH_WHY]}  # two under one id
    known = {c: claims[c] for c in claims if c in stand or c in (wrong or {})}
    cut, _ = checks_cut(folder, sealed, known, wrong, author, [*advice, *found], left)
    kit = os.path.join(folder, KIT_FOR[sealed])
    kit_text = read_text(kit) if os.path.isfile(kit) else ""
    told = _told_by_sentence(folder, sealed, kit_text, wrong or {}, left)
    cited, supports = checks_cited(folder, sealed), {}
    for kid, number, _, ids in support_cited(read_text(os.path.join(folder, sealed))):
        for cid in ids:
            supports.setdefault(cid, []).append("%s.%d" % (kid, number))

    def held(sentence):
        return _claims_say(sentence, bank, claims, verdicts, wrong or {}, revised)

    order = [c["id"] for c in new] + [
        cid for cid in cited if cid in bank and cid not in {c["id"] for c in new}
    ]
    status = {cid: checks_status(cid, bank, verdicts, revised) for cid in set(order) | set(cited)}
    lines = [CHECKS_HEADER, ""]
    n = 0
    for cid in order:
        c = claims.get(cid) or {}
        st, by, says = status[cid]
        out["claims"][st] += 1
        out["bank"] += by == "bank"
        src = c.get("source") if isinstance(c.get("source"), dict) else {}
        n += 1
        lines += [
            "### %d. %s: %s" % (n, cid, checks_text(c.get("statement"))),
            "**Status:** %s" % st,
            "**What the source says:** %s" % checks_text(says or c.get("statement")),
            "**Source:** %s — %s"
            % (
                checks_text(
                    ", ".join(
                        str(x)
                        for x in (
                            src.get("body"),
                            src.get("title"),
                            src.get("year"),
                            c.get("locator"),
                        )
                        if x
                    )
                ),
                c.get("url") or "",
            ),
        ]
        if claim_expert(c):
            lines.append("**%s:** %s: %s" % (EXPERT_FIELD, EXPERT_MARK, expert_name(c)))
        if st == "not verified":
            lines.append(
                "**Tried:** %s"
                % checks_text((verdicts.get(cid) or {}).get("tried") or "the claims check")
            )
        blocks = [b for b in cited.get(cid, []) if not is_card(b) and not is_support(b)]
        if blocks:
            once = [b for b in blocks if (cid, b.lower()) in told]
            out["shown"] += st != "confirmed" and len(once) < len(blocks)
            lines.append("**Blocks:** %s" % ", ".join(blocks))
            lines += ["**%s:** %s" % (TOLD_FIELD, ", ".join(once))] if once else []
        if cid in supports:  # actions of the rubric: the examiner weighs it with what limits them
            lines.append("**Supports:** %s" % ", ".join(supports[cid]))
        lines += ["**Settled by:** %s" % by, ""]
    settle = {
        CLASH_WHY: "keep one line under this id in %s, as its page says, or give the other claim an "
        "id of its own where it is cited. It is read again." % (CHECKS_NEW % checks_part(sealed)),
        UNREAD_WHY: "nothing to correct for this alone: it is read again.",
    }
    for cid in sorted({c["id"] for c in new}):
        why = (uses.get(cid, {}).get("why") or [""])[0]
        if revised or why not in settle:
            continue  # after the revision it is shown at the key that rests on it, if one does
        # the author settles it, and what changes is read again
        kind = "claim_clash" if why == CLASH_WHY else "claim_unread"
        _count_back(out, kind, claim=cid, note=settle[why])
        n += 1
        lines += [
            "### %d. Claim %s: %s" % (n, cid, why),
            "**Status:** sent back once",
            "**Note:** " + settle[why],
            "",
        ]
    findings = _findings(folder, sealed, found, claims, uses, status, revised, held_to or {})
    findings += ruled + [{k: f.get(k) for k in ADVICE_FIELDS} for f in advice]
    stays = {(f["block"].lower(), sentence_key(f["stands"])): f["left"] for f in left}
    contradicted = set()
    for kid, ids in checks_key_claims(read_text(os.path.join(folder, sealed))).items():
        if any(status.get(cid, ("",))[0] == "changed" for cid in ids):
            contradicted.add(kid)
    contradicted |= {f["item"] for f in ruled if f["kind"] == "main_decision"}
    flagged_cards = {}
    for f in findings:
        kind, block = f["kind"], f.get("block")
        if (kind, f.get("item"), block, f.get("sentence")) in cut:
            continue  # mended: shown below, with what was done
        if kind in ITEM_FINDINGS or kind in ENGINE_FINDINGS:
            _, label = ITEM_FINDINGS.get(kind) or ENGINE_FINDINGS[kind]
            out["findings"][kind] = out["findings"].get(kind, 0) + 1
            out["shown"] += kind != "teach_only_key" and not is_card(block)
        else:  # kept and named, never a silent drop (#584 review)
            label = UNKNOWN_KIND_LABEL % kind_name(kind)
            name = kind_name(kind)
            out["unknown_kinds"][name] = out["unknown_kinds"].get(name, 0) + 1
        out["keys_not_signed"] += kind == "teach_only_key"
        who, more = mended_by(kind, block), []
        if is_card(block):
            flagged_cards.setdefault(
                block[5:].strip(), CARD_ADVICE if kind == ADVICE else CARD_BEYOND
            )
            out["settled"] += who == BY_ENGINE  # held back below, whoever else is asked
        elif who == BY_ENGINE:  # checks_cut could not mend it
            who = unmended_by(kit_text, block, f.get("sentence"), author)
            who = BY_EXAMINER if kind == ADVICE else who  # it sends no round back (#941)
            stands = sentence_in(kit_text, block, f.get("sentence"))
            why = stays.get((block.lower(), sentence_key(stands))) if stands else None
            more = _left_fields(held(stands), why) if why else []
        if who == BY_AUTHOR:
            of = {k: f.get(k) for k in ("item", "block", "sentence", "note")}
            _count_back(out, kind, part=sealed, **of)
        n += 1
        note = checks_text(f.get("note"))
        if f.get("sentence"):
            note = '"%s"%s' % (checks_text(f["sentence"]), " — " + note if note else "")
        lines += [
            "### %d. %s: %s"
            % (n, "Item check" if kind != "teach_only_key" else "Key", f.get("item") or "the part"),
            "**Status:** %s" % label,
        ]
        if f.get("block") and not str(f["block"]).startswith("card "):
            lines.append("**Blocks:** %s" % f["block"])
        if f.get("counts"):
            lines.append("**%s:** %s" % (EITHER_FIELD, f["counts"]))
        if revised and (kind in FLAWED_ITEM or kind == "main_decision"):
            do = DO_SCORE if kind in FLAWED_ITEM else DO_CORRECT
            lines.append("**%s:** %s" % (SCORE_FIELD, do))
        lines += more + ["**Note:** %s" % note, ""]
    for f in left:
        if f["cut"][0] in CLAIM_FAULTS:  # the checker's own findings are above
            out["shown"] += 1
            lines += [
                "### Left in: %s" % f["block"],
                "**Status:** %s" % CLAIM_FAULTS[f["cut"][0]],
                "**Blocks:** %s" % f["block"],
                *_left_fields(held(f["stands"]), f["left"]),
                '**Note:** "%s"' % checks_text(f["stands"]),
                "",
            ]
    open_ = [
        f for f in findings if (f["kind"], f["item"], f["block"], f.get("sentence")) not in cut
    ]
    for e in checks_mended(folder, sealed).values():
        said = _mended_lines(e, kit_text, open_, held)
        out["narrowed" if e.get("now") else "cut"] += bool(said)
        lines += said
    cards = parse_cards(kit_text, KIT_FOR[sealed])[0]
    rests = []  # #757
    if cards:
        lines += ["## Cards", ""]
        for card in cards:
            ids = citation_ids("[%s]" % (card.get("claims") or ""))
            flagged = flagged_cards.get(card.get("fact"))
            lines.append(
                _card_line(card, ids, claims, status, uses, flagged, today, waits, held_to)
            )
            verdict = card_verdict(lines[-1], card.get("fact"))["verdict"]
            if verdict == "verified" and _card_replaces_mark(card, ids, claims, signed_ids):
                plan[CARDS_GATED_KEY][card_digest(card)] = ids
            if card.get("fact") and verdict != "dropped":  # ADR 0042: whether it is signed
                held = [
                    bank.get(cid) or dict(claims.get(cid) or {}, standing="checked") for cid in ids
                ]
                refs = [(waits or {}).get(cid, (None,))[0] for cid in ids]
                day = claims_signed_on(held)
                if not _card_replaces_mark(card, ids, claims, signed_ids):
                    day = None  # a figure of the card's that no signed claim states
                plan[CARDS_SIGNATURES_KEY][card_digest(card)] = {
                    "on": day,
                    "claims": refs if all(refs) else [],  # none: the bank does not hold them all
                    "waits": verdict == "waiting",
                }
                if verdict == "waiting" and not _signing_fits(card, ids, claims, waits, held_to):
                    plan[CARDS_SIGNATURES_KEY][card_digest(card)][UNLIKE] = True
            if signing and card.get("fact") and verdict != "dropped":
                when = checks_read_times(folder)
                line = card_claim_line(card["fact"], ids, claims, uses, waits or {}, bank, when)
                rests.append(line)
                plan[CARDS_CLAIMS_KEY][card_digest(card)] = line_digest(line)
        lines.append("")
    if rests:
        lines += [CARD_CLAIMS_HEAD, ""] + rests + [""]
    name = EVIDENCE_FOR[sealed]
    out["contradicted"][name] = len(contradicted)
    unverified = sum(1 for cid in order if status[cid][0] == "not verified")
    lines += [
        "Checked: %s, %d claims, %d not verified" % (today, len(order), unverified),
        "Keys contradicted: %d" % len(contradicted),
        "",
    ]
    return "\n".join(lines)


FELL_WITH = "as %s, which it advises, does not stand: %s"
ADVICE_FIELDS = ("kind", "item", "block", "sentence", "note")


def _advice_ruled_out(folder, sealed, asked, optional, blueprints):
    """The findings that the rulings on a part's advice are (rulings.advice_faults), and those on what says no more
    than an action that fell (advice.advice_fallen), on what its kit holds or held until an earlier run mended it.
    `asked`: checks_ruled; `optional`: checks_made_optional. Each sentence has `alone`: whether nothing that stands in
    its item names what it is on, neither an action that the item asks for nor another sentence that advises or
    treats (mending.hangs_on)."""
    rows = checks_asked(folder, sealed)
    if rows is None:
        return []
    found = advice_faults(rows, _checker_lines(folder, sealed))
    path, fell = os.path.join(folder, KIT_FOR[sealed]), [dict(x, id=name) for name, x in optional]
    best = [d for d in asked if not d["n"] and not d["main"] and d["ruling"] not in (STANDS, None)]
    stand, fell = [d for d in asked if not d["n"] and d not in best], fell + best
    # by the rubrics, which have what he was not asked about too (an engine before the list checked that)
    for kid, elements in parse_rubrics(read_text(os.path.join(folder, sealed)))[0].items():
        stand += [
            {"item": kid, "asks": element_asks(e)[0]}
            for e in elements
            if (e.get("kind") or e.get("either")) and not is_optional(e)
        ]
    text = read_text(path) if (found or fell) and os.path.isfile(path) else ""
    mended, cards = checks_mended(folder, sealed), parse_cards(text, KIT_FOR[sealed])[0]
    there = {(bid.lower(), sentence_key(said)): said for bid, _, said in kit_sentences(text)}

    def at(f):
        return f["block"].lower(), sentence_key(f.get("sentence"))

    facts = ["card %s" % c.get("fact") for c in cards]
    found = [f for f in found if f["block"] in facts or at(f) in there or at(f) in mended]
    if not found and not fell:
        return []
    finder = DemandNames(SubjectIndex(subject_list()), *blueprints)
    headers = parse_key_headers(read_text(os.path.join(folder, sealed)), sealed)[0]
    given = kit_advice(text, headers, finder, KIT_FOR[sealed]) if fell else []
    for x, d in advice_fallen(given, stand, fell, finder):
        why = str(d.get("why") or "") or ADVICE_HOW.get(d.get("ruling"), ADVICE_HOW[OPTIONAL])
        one = {
            "kind": ADVICE,
            "item": x["item"],
            "block": x["block"],
            "note": FELL_WITH % (d["id"], why),
        }
        found.append(dict(one, **({"sentence": x["says"]} if "sentence" in x else {})))
    out = {at(f) for f in found}
    for f in found:
        if not f.get("sentence"):
            continue
        h, item = headers.get(f["item"]) or {}, f["item"]
        things = finder.asked(f["sentence"], h.get("subtopic") or h.get("topic"))
        words = {w.stem for part, _ in things for w in part.words}
        beside = [d["asks"] for d in stand if d["item"] == item]
        for (block, key), said in there.items():
            said = strip_citations(said)
            own = key_id(re.split(r"[. ]", block)[0]) == item and (block, key) not in out
            if own and (text_treats(said) or text_advises(said, finder.names)):
                beside.append(said)
        # one word of a name in common is enough to leave it where it stands; and so is advice to stop or to change
        # something, as that may be what keeps a patient safe
        others = any(
            finder.found(things, x) or words & {w.stem for w in limit_words(x)} for x in beside
        )
        less = acts_of(strip_citations(f["sentence"])) & {"stop", "change"}
        f["alone"] = bool(things) and not others and not less
    return found


# the kinds that say what is wrong with a block's own text
BLOCK_FAULTS = SENTENCE_FAULTS + ("id_leak", "undefined_term")


def _moot(folder, sealed, x):
    """Is a finding of the item checker's on a block that left the kit with the action it was written for
    (_make_optional)? Not where the author has written it anew."""
    block = " ".join((finding_text(x, "block") or "").split()).lower()
    gone = {b.lower() for row in checks_optional(folder, sealed) for b in row.get("blocks") or ()}
    if x.get("kind") not in BLOCK_FAULTS or block not in gone:
        return False
    path = os.path.join(folder, KIT_FOR[sealed])
    blocks = parse_blocks(read_text(path) if os.path.isfile(path) else "", KIT_FOR[sealed])[0]
    return block not in {b.lower() for b in blocks}


def _claims_say(sentence, bank, claims, verdicts, wrong, revised):
    """What the claims a sentence cites say, for whoever corrects it (HELD_FIELD): first which of its figures none
    that stands gives."""
    stand = {c for c in claims if checks_status(c, bank, verdicts, revised)[0] == "confirmed"}
    known = {c: claims[c] for c in claims if c in stand or c in wrong}
    said = [NO_FIGURE % x for x in figures_not_held(sentence, known, wrong)]
    for cid in citation_ids(sentence):
        if cid in wrong:
            said.append("the page: %s" % (wrong[cid].get("says") or "it does not bear that out"))
        elif cid in claims:
            sound = "" if cid in stand else " (not verified)"
            said.append('"%s"%s' % (claims[cid].get("statement"), sound))
    return checks_text("; ".join(said))


def _told_by_sentence(folder, sealed, kit_text, wrong, left):
    """{(claim id, block)}: the claims of `wrong` and the teaching blocks where every sentence on the claim has a
    line of its own, narrowed or left in (`left`): there the claim's own line would ask for the same a
    second time, or for a correction that is made."""
    kept = [
        (e["cut"][2], e["now"])
        for e in checks_mended(folder, sealed).values()
        if e.get("now") and sentence_key(e["now"]) != sentence_key(e["cut"][3])
    ]
    kept += [(f["block"], f["stands"]) for f in left]
    on = {
        (cid, f["block"].lower())
        for f in resting_on(kit_text, wrong)
        for cid in citation_ids(f["sentence"])
        if cid in wrong
    }
    silent = {
        (cid, f["block"].lower())
        for f in resting_on(kit_text, wrong, (), kept)
        for cid in citation_ids(f["sentence"])
    }
    return on - silent


def _left_fields(held, why):
    """The fields of an evidence block on a sentence that is left in its block for the examiner to correct."""
    return ["**%s:** %s" % (HELD_FIELD, held), "**%s:** %s" % (LEFT_FIELD, LEFT_WHY[why])]


def _mended_lines(e, kit_text, findings, held):
    """The evidence file's block on one sentence that `checks_cut` mended (`e`, of checks_mended): for the
    examiner, who writes from the block, and for the author, who has nothing left to do there. None for one
    that stands as it did, on all its claims, that he has written anew since, or that one of the `findings` left
    is on again. `held`: what a sentence's claims say."""
    (kind, _, block, quoted), now = e["cut"], e.get("now")
    was = e.get("was") or quoted
    if sentence_key(now) == sentence_key(was) and citation_ids(now) == citation_ids(was):
        return []
    stands = sentence_in(kit_text, block, now or was) is not None
    again = [
        f
        for f in findings
        if str(f["block"]).lower() == block.lower()
        and sentence_key(f.get("sentence")) == sentence_key(now or was)
    ]
    if stands != bool(now) or again:
        return []
    label = CLAIM_FAULTS.get(kind) or (ITEM_FINDINGS.get(kind) or ENGINE_FINDINGS[kind])[1]
    note = checks_text(e.get("note"))
    return [
        "### Mended: %s" % block,
        "**Status:** %s: %s" % ("narrowed" if now else "taken out", label),
        "**Blocks:** %s" % block,
        "**%s:** %s" % (HELD_FIELD, held(was)),
        '**Note:** "%s"%s' % (checks_text(was), " — " + note if note else ""),
        "**%s:** %s"
        % (MENDED_FIELD, MENDED_IN % checks_text(strip_citations(now)) if now else MENDED_OUT),
        "",
    ]


def _held_to(claims, verdicts, kept, bank):
    """{claim id: what a card or a key's sentence on it is held to} (readings.claim_holds): the form
    this round's readers agreed on, or earlier rounds' (`kept`), or the statement a physician
    signed: the bank's word (`bank`), which an author's copy of the same line has too (two texts under
    one id hold nothing: _claim_clashes)."""
    out = {}
    for cid, c in claims.items():
        v, reading = verdicts.get(cid) or {}, kept.get(cid) if cid in bank else None
        if v.get("verdict") == "confirmed" and not v.get("one_reading") and v.get("reading"):
            theirs = c.get("reading") if isinstance(c.get("reading"), dict) else {}
            names = [r.get("names") for r in (v["reading"], theirs)]
            names = [x for n in names if isinstance(n, list) for x in n]
            reading = dict(v["reading"], names=names[:READING_NAMES_MAX])
        # the bank lets it carry a figure, and neither a form nor a signature does: its marks do
        # (claim_read_in_run), and the plan holds no readings
        ours = bank.get(cid) or {}
        may = ours.get("uses") if isinstance(ours.get("uses"), dict) else {}
        exact = not reading and bool(may.get("key") or may.get("card"))
        out[cid] = claim_holds(dict(c, standing=ours.get("standing")), reading, exact)
    return out


def _either_problem(pair, claims, uses, keyed, blocks, kid, n):
    """Why the `either` of a rubric element does not stand (#795), or None: its two claims are a
    guideline's and an endorsed review's, both may carry a key, neither is a dose, threshold or figure
    (there the signed claim decides), and the key, the answer and the element's teaching cite both."""
    two = [claims.get(cid) for cid in pair]
    if not all(two):
        return "it names a claim that no claims file holds"
    review = [c for c in two if claim_expert(c) and c.get("endorsed") is True]
    if len(review) != 1 or sum(c.get("tier") == 1 for c in two) != 1:
        return "either answer is accepted only between a guideline's claim and an endorsed review's"
    if any(claim_needs_signature(c) for c in two):
        signed = [cid for cid, c in zip(pair, two) if c.get("standing") == "signed"]
        return "a dose, threshold or figure has one answer: " + (
            "the signed claim's (%s)" % signed[0]
            if len(signed) == 1
            else "with neither signed alone, key the item on another point"
        )
    if not all((uses.get(cid) or {}).get("key") for cid in pair):
        return "one of the two may not carry a key: key the item on the other alone"
    cited = {"the key": keyed}
    for bid in ("%s model" % kid, "%s.%d teach" % (kid, n)):
        if bid in blocks:
            cited["the block %s" % bid] = citation_ids(blocks[bid])
    for where, ids in cited.items():
        if not set(pair) <= set(ids):
            return "%s does not cite both claims: it sets out both positions" % where
    return None


def _either_counts(pair, claims, uses):
    """Whose answer alone counts where an `either` does not stand, as the examiner reads it: the
    signed claim's for a dose, threshold or figure, else the one that may carry a key, else the
    guideline's against a review nobody endorsed; EITHER_NEITHER when none of these settles it."""
    able = [cid for cid in pair if claims.get(cid) and (uses.get(cid) or {}).get("key")]
    if any(claim_needs_signature(claims[cid]) for cid in pair if cid in claims):
        able = [cid for cid in able if claims[cid].get("standing") == "signed"]
    elif len(able) == 2 and not any(claims[cid].get("endorsed") is True for cid in able):
        able = [cid for cid in able if claims[cid].get("tier") == 1]
    if len(able) != 1:
        return EITHER_NEITHER
    claim = claims[able[0]]
    title = checks_text((claim.get("source") or {}).get("title")).replace("|", "/")
    whose = {1: "guideline", 3: "review"}.get(claim.get("tier"), "study")
    return "the %s's answer (%s)" % (whose, title)


def checks_either(text):
    """{(key id, number of the rubric element): whose answer counts, or None for neither} for every
    `either` that the evidence file says does not stand (#795)."""
    out = {}
    for _, field in _evidence_fields(text):
        for part in field.get(EITHER_FIELD.lower(), "").split(" | "):
            m = re.match(r"^(\w+)\.(\d+) = (.+)$", part)
            if m:
                said = m.group(3)
                out[m.group(1), int(m.group(2))] = None if said == EITHER_NEITHER else said
    return out


def _findings(folder, sealed, lines, claims, uses, status, revised=False, held_to=None):
    """The part's findings: the item checker's (`lines`, _item_lines), then what the engine finds itself (a key on
    a claim a round may not key on, or one that states another figure than its
    claims; a claim id where the learner reads; after the one
    revision, a key's sentence with a word of rank or comparison its claims do not hold, which the lint no
    longer stops on, issue #423), each once."""
    found, seen = [], set()

    def add(f):
        key = (f["kind"], f.get("item"), f.get("block"), f.get("sentence"))
        if key not in seen:
            seen.add(key)
            found.append(f)

    text = read_text(os.path.join(folder, sealed))
    types = {kid: h.get("type") for kid, h in parse_key_headers(text, sealed)[0].items()}
    for x in lines:
        # every finding, its kind known or not (#584 review), a line without a kind too (#611):
        # never a silent drop; a field that is not text is dropped, the finding kept
        block, item = finding_text(x, "block"), finding_text(x, "item")
        kind = x.get("kind")
        on = key_id(re.split(r"[. ]", item or block or "")[0])
        if kind in FLAWED_ITEM and on in types and types[on] != "mcq":
            kind = NOT_A_NAME  # options and their datum are an MCQ's alone (#943): shown, never sent back
        if isinstance(kind, str) and kind in ENGINE_FINDINGS:
            kind = NOT_A_NAME  # the engine's own to say: beside its finding, never in its place
        # one on the question as a whole: the examiner reads it there, wherever the checker placed it
        if kind in FLAWED_ITEM and (item or block):
            block = "%s model" % key_id(item or re.split(r"[. ]", block)[0])
        add(
            {
                "kind": kind if isinstance(kind, str) or kind is None else NOT_A_NAME,
                "item": key_id(item) if item else None,
                "block": checks_text(block) if block else None,
                "sentence": finding_text(x, "sentence"),
                "note": finding_text(x, "note"),
            }
        )
    prose = key_prose(text)
    for kid, ids in checks_key_claims(text).items():
        for cid in ids:
            u = uses.get(cid)
            st = status.get(cid, ("",))[0]
            # `not verified`: also a claim whose page could not be read, the round's own or a bank
            # claim that the author keyed on for its `if_confirmed`
            unread = u and u.get("why") in ([UNREAD_WHY], [CLASH_WHY])
            if (unread or st in ("confirmed", "not verified")) and u and not u.get("key"):
                whys = [w for w in u.get("why") or [] if not w.startswith("checked in one session")]
                if st == "not verified" and not unread and UNREACHED_WHY not in whys:
                    whys.append(UNREACHED_WHY)
                why = "; ".join(whys)
                add(
                    {
                        "kind": "teach_only_key",
                        "item": kid,
                        "block": "%s model" % kid,
                        "note": "rests on claim %s (%s): prepared, and taught as expert opinion"
                        % (cid, why or "not for a key"),
                    }
                )
                break
        else:
            beyond = key_beyond(prose.get(kid) or "", held_to or {})
            if beyond:
                add(
                    {
                        "kind": "teach_only_key",
                        "item": kid,
                        "block": "%s model" % kid,
                        "sentence": strip_citations(beyond),
                        "note": "its figure or its patients are not all as a claim it cites has them: "
                        "prepared, and taught as expert opinion",
                    }
                )
    kit = os.path.join(folder, text_file(sealed))
    blocks = parse_blocks(read_text(kit), text_file(sealed))[0] if os.path.isfile(kit) else {}
    for kid, elements in parse_rubrics(text, sealed)[0].items():
        whys, counts = [], []
        for n, e in enumerate(elements, 1):
            why = e.get("either") and _either_problem(
                e["either"], claims, uses, checks_key_claims(text).get(kid, ()), blocks, kid, n
            )
            if why:
                whys.append(why)
                said = _either_counts(e["either"], claims, uses)
                counts.append("%s.%d = %s" % (kid, n, said))
        if whys:
            note, counted = "; ".join(dict.fromkeys(whys)), " | ".join(counts)
            found_ = {"kind": "either", "item": kid, "block": "%s model" % kid, "note": note}
            add(dict(found_, counts=counted))
    if revised:
        for kid, sentence, words in key_rank_sentences(text, folder_claim_statements(folder) or {}):
            add(
                {
                    "kind": "overstated",
                    "item": kid,
                    "block": "%s model" % kid,
                    "sentence": sentence,
                    "note": "a word of rank or comparison (%s) that no claim it cites holds"
                    % ", ".join(words),
                }
            )
    known = [cid for cid in claims if re.search(r"[A-Za-z]", cid) and re.search(r"[0-9]", cid)]
    if known:
        rx = re.compile(
            r"(?<![\w.-])(?:%s)(?![\w-])"
            % "|".join(re.escape(c) for c in sorted(known, key=len, reverse=True))
        )
        seen_text = list(present_blocks(text).values()) + [b for _, b in BANK_RE.findall(text)]
        for body in seen_text:
            if rx.search(body):
                add(
                    {
                        "kind": "id_leak",
                        "item": None,
                        "block": None,
                        "note": "in the text to present or the results bank",
                    }
                )
        kit_text = read_text(kit) if os.path.isfile(kit) else ""
        for bid, body in parse_blocks(CARD_RE.sub("", kit_text), text_file(sealed))[0].items():
            if rx.search(strip_citations(body)):
                add(
                    {
                        "kind": "id_leak",
                        "item": bid.split(" ")[0],
                        "block": bid,
                        "note": "outside the brackets the draft takes out",
                    }
                )
        for card in parse_cards(kit_text, text_file(sealed))[0]:
            if any(rx.search(card.get(f) or "") for f in ("cloze", "context")):
                add(
                    {
                        "kind": "id_leak",
                        "item": card.get("item"),
                        "block": "card %s" % card.get("fact"),
                        "note": "in a card's text",
                    }
                )
    return found


# ---- what the draft shows


CHECKS_BLOCK_RE = re.compile(r"^###[ \t]+(?:\d+\.|Mended:|Left in:)[^\n]*$", re.M)


def _evidence_fields(text):
    """[(heading line, {field in lower case: value})] of an evidence file's numbered blocks, and of those
    on a sentence mended or left in (_mended_lines), which have no number: they are no claim to count."""
    out = []
    text = text or ""
    starts = list(CHECKS_BLOCK_RE.finditer(text))
    for i, m in enumerate(starts):
        body = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        body = body.split("\n## ", 1)[0]
        fields = re.findall(r"^\*\*([A-Za-z ]+):\*\*[ \t]*(.*)$", body, re.M)
        out.append((m.group(0), {k.lower(): v.strip() for k, v in fields}))
    return out


def checks_experts(text):
    """{block id: "Expert opinion: <source>; <source>"} for every prepared block that a claim of an
    evidence file written claims first is cited in, when that claim is expert opinion."""
    named = {}
    for _, field in _evidence_fields(text):
        said = field.get(EXPERT_FIELD.lower(), "")
        if not said.startswith(EXPERT_MARK + ": "):
            continue
        for bid in (b.strip() for b in field.get("blocks", "").split(",")):
            if bid:
                named.setdefault(bid, []).append(said[len(EXPERT_MARK) + 2 :])
    return {
        bid: "%s: %s" % (EXPERT_MARK, "; ".join(dict.fromkeys(names)))
        for bid, names in named.items()
    }


def checks_flags(text):
    """{block id: [comment line]} for the draft: each claim of an evidence file written claims
    first that is not confirmed, each finding, and each teaching sentence that was narrowed, taken out or left
    in, above every prepared block it names: what the examiner corrects there, or reads again. One
    line for one fault: a claim's own is left out where each sentence on it has its line (TOLD_FIELD)."""
    flags = {}
    for heading, field in _evidence_fields(text):
        status, blocks = field.get("status", ""), field.get("blocks", "")
        if not blocks or status == "confirmed":
            continue
        head = "" if re.match(r"###[ \t]+\D", heading) else checks_text(heading.lstrip("# "))
        said = _as_comment(field.get("note") or field.get("what the source says"))
        held, now, why = (field.get(k.lower()) for k in (HELD_FIELD, MENDED_FIELD, LEFT_FIELD))
        do = "correct or qualify it here"
        out, stays = DO_OUT, DO_LEFT
        if status.endswith(ENGINE_FINDINGS[ADVICE][1]):
            out, stays, do = DO_OUT_ADVICE, DO_LEFT_ADVICE, "do not advise it"
        if now:
            do = out if now == MENDED_OUT else DO_IN % _as_comment(now)
        elif why:
            do = stays % checks_text(why)
        elif field.get(SCORE_FIELD.lower()):
            do = "score it " + checks_text(field[SCORE_FIELD.lower()])
        line = "<!-- check: %s%s: %s%s — %s -->" % (
            checks_text(status),
            " (%s)" % head if head else "",
            said,
            " — its claims say: %s" % _as_comment(held) if held else "",
            do,
        )
        once = [b.strip() for b in field.get(TOLD_FIELD.lower(), "").split(",")]
        for bid in (b.strip() for b in blocks.split(",")):
            if bid and bid not in once:
                flags.setdefault(bid, []).append(line)
    return flags


def _as_comment(value):
    """A field of the evidence file as a comment may hold it: each part of it was cut short already."""
    return " ".join(str(value or "").split()).replace("<!--", "").replace("-->", "")


# ---- the round's checked claims, written out (issue #405)
#
# With the plan's `claims_first`, the round's own claims that the claims checker confirmed are
# written out when the round is stashed, ready for a later step to submit to the claims bank
# (ADR 0032): one file in the publish set, `data/claims/<round id>.jsonl` (claims_path), one claim
# a line in the bank's format (`claim_line`), each `checked` on the job's date, `origin` `round`.
# Nothing is sent anywhere. Only a claim of the author's (claims_<part>.jsonl, `origin` `round`)
# that the checker was given (CHECKS_LIST) as it now stands and confirmed is written: never a bank
# claim, a claim from the library, a claim changed after it was read, one with any other verdict
# or none, or one the entry check refuses (`claim_problems`, as a submission, against the default
# blueprint's decision points, which the bank's check reads).
#
# The author's ids (qc1, cc1) are a round's own and recur in every round, so a written claim's id
# is made from what it says: `rnd-` and 16 hex digits of the SHA-256 of its point, statement and
# url (checks_claim_id). The same claim read from the same page has the same id in every round;
# the same fact from another page has another.


def checks_claim_id(claim):
    """The id of a round's claim as it is written out: rnd-<16 hex digits> of its point,
    statement and url."""
    key = "\n".join(
        " ".join(str(claim.get(k) or "").split()) for k in ("point", "statement", "url")
    )
    return "rnd-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _checks_as_read(claim):
    return {
        k: claim[k]
        for k in CLAIM_FIELDS + CLAIM_OPTIONAL
        if k in claim and k not in ("id", "standing", "checked")
    }


def checks_bank_points():
    """The default blueprint's sub-topics and their decision points (bank_points), which the
    claims bank's check reads."""
    return bank_points(cached_json(DEFAULT_BLUEPRINT_PATH))


def checks_submission(folder, today, parts, points=None, rnd=None):
    """(claims, counts) of a round's checked claims, written out (the comment above): the claims
    in the bank's format, in the order the author wrote them, each once; and `written` with, by
    why, those left out (`not_confirmed`: another verdict, none, or changed after it was read;
    `out_of_form`: the entry check refused it). `points`: as `claim_problems` takes them
    (default: the default blueprint's). `rnd`: the round's name in the bank (claims.claims_round),
    kept as each claim's `round`, so that the bank never counts a reading of it by the round that
    wrote it (a round prepared again, issue #422). `parts`: a dict that is given, per sealed
    file, the ids of the claims written for that part (issue #498: a part's claims are submitted
    only once that part is answered); a claim of both parts is in both lists."""
    points = checks_bank_points() if points is None else points
    out, seen, used = [], set(), checks_used(folder)
    counts = {"written": 0, "not_confirmed": 0, "out_of_form": 0}
    for sealed in CHECKED_FILES:
        listed = checks_listed(folder, sealed)
        verdicts = checks_read(folder, sealed, used)
        for c in checks_new_claims(folder, sealed):
            if c.get("origin") != "round":
                continue
            read = listed.get(c["id"])
            if (
                (verdicts.get(c["id"]) or {}).get("verdict") != "confirmed"
                or read is None
                or _checks_as_read(read) != _checks_as_read(c)
            ):
                counts["not_confirmed"] += 1
                continue
            claim = dict(
                _checks_as_read(c),
                id=checks_claim_id(c),
                standing="checked",
                origin="round",
                checked=iso(today),
            )
            if rnd:
                claim["round"] = rnd
            named = claim.get("subjects")
            if isinstance(named, list):  # a label the list lacks costs the label, not the claim
                known = [x for x in named if isinstance(x, str) and x in subject_list()]
                claim["subjects"] = list(dict.fromkeys(known))[:CLAIM_SUBJECTS_MAX]
                if not claim["subjects"]:
                    del claim["subjects"]
            claim = claim_sound_source(claim)
            if claim_problems(claim, points=points, submission=True):
                counts["out_of_form"] += 1
                continue
            if claim["id"] not in parts.setdefault(sealed, []):
                parts[sealed].append(claim["id"])
            if claim["id"] not in seen:
                seen.add(claim["id"])
                out.append(json.loads(claim_line(claim)))
    counts["written"] = len(out)
    return out, counts


# ---- the round's readings of bank claims, written out (issue #422)
#
# Every bank claim the claims checker read in this round (on CHECKS_LIST, the first pass's or the
# re-check's after the revision, checks_listed; not one of the author's)
# becomes a reading in the bank's format (claims_format, ADR 0033), written out beside the round's
# claims when the round is stashed: `agree` for `confirmed`, `disagree` for `changed` or
# `overstated` with what the checker read (`says`, one line, cut to the format's limit);
# `unreachable` or no verdict gives no reading. Each names the round by `claims.claims_round` (the
# HMAC of the round's id under the learner's secret), never by a name or a round id, and is dated
# the job's date. A reading the entry check refuses (claim_reading_problems against the claim as
# claims_plan.json holds it: a `says` with markup, a link or what reads as an instruction, or the
# round that wrote the claim) is left out and counted.


def checks_readings(folder, today, rnd, parts, points=None, helpers=True, forms=None):
    """(readings, counts) of the bank claims this round read again: the readings in the bank's
    format, each claim once (the part that read it first; without the digest of its words, which travels
    beside the lines: prepared.py, `held_words`), and `written`, `agree`, `disagree`,
    `unreachable` (no reading) and `out_of_form`. `points`: as `claim_problems` takes them
    (default: the default blueprint's). `parts`: as `checks_submission` takes it, here the ids of
    the bank claims whose reading is written and that the part's checker had on its list."""
    points = checks_bank_points() if points is None else points
    bank = checks_bank_claims(folder)
    out, seen = [], set()
    counts = {"written": 0, "agree": 0, "disagree": 0, "unreachable": 0, "out_of_form": 0}
    for sealed in CHECKED_FILES:
        new = {c["id"] for c in checks_new_claims(folder, sealed)}
        verdicts = checks_read(folder, sealed, bank, helpers, forms)
        for cid in checks_listed(folder, sealed):
            if cid in new or cid not in bank:
                continue
            if cid in seen:  # written for the part that read it first; this part read it too
                if cid not in parts.setdefault(sealed, []):
                    parts[sealed].append(cid)
                continue
            v = verdicts.get(cid) or {}
            # one that does not show number, sign, unit and patients is no reading of a figure (#840);
            # a sound one that has none before it to be compared with is
            if v.get("verdict") not in ("confirmed", "changed", "overstated") or v.get(
                "one_reading"
            ) not in (None, "first"):
                counts["unreachable"] += 1
                continue
            reading = {
                "claim": cid,
                "point": bank[cid].get("point"),
                "round": rnd,
                "date": iso(today),
                "verdict": "agree" if v["verdict"] == "confirmed" else "disagree",
            }
            if reading["verdict"] == "disagree":
                says = " ".join(str(v.get("says") or "").split())
                if len(says) > CLAIM_STATEMENT_MAX:
                    says = says[: CLAIM_STATEMENT_MAX - 1] + "\u2026"
                reading["says"] = says
            other = finding_text(v, "same_as")  # judged to state the same fact (#796)
            if reading["verdict"] == "agree" and other in bank:
                alike = dict(reading, same_as="%s@%s" % (other, bank[other].get("point")))
                if not claim_reading_problems(alike, points=points, claim=bank[cid]):
                    reading = alike
            if claim_reading_problems(reading, points=points, claim=bank[cid]):
                counts["out_of_form"] += 1
                continue
            seen.add(cid)
            parts.setdefault(sealed, []).append(cid)
            counts[reading["verdict"]] += 1
            out.append(json.loads(claim_reading_line(reading)))
    counts["written"] = len(out)
    return out, counts


# ---- the forms this round's readers filled in (#840)


def checks_forms(folder, helpers=True, forms=None):
    """[(the claim's id in the bank, the claim, the digest, its readers, the form)] for readings.py's
    note_figure_forms: each figure claim the checker confirmed with a sound form. The readers: ""
    the checker, ":writer" the author when his form is the same."""
    out, used = {}, checks_used(folder)
    for sealed in CHECKED_FILES if helpers else ():
        new = {c["id"] for c in checks_new_claims(folder, sealed)}
        for cid, v in checks_read(folder, sealed, used, helpers, forms).items():
            c = used.get(cid)
            if not c or v["verdict"] != "confirmed" or not claim_needs_signature(c):
                continue
            digest = reading_digest(c, v.get("reading"))
            if digest:
                mine = cid in new
                readers = [":writer"] if mine and digest == _form_id(c) else []
                out[checks_claim_id(c) if mine else cid] = (c, digest, readers + [""], v["reading"])
    return [(cid,) + row for cid, row in out.items()]
