# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The three checks of a round prepared claims first (issue #404, spec #394, ADR 0031)."""

import hashlib
import json
import os
import re

from .cards import CARD_RE, parse_cards
from .claims_format import (
    CLAIM_FIELDS,
    CLAIM_OPTIONAL,
    CLAIMS_LIVE,
    bank_points,
    claim_line,
    claim_problems,
    claim_record,
    claim_uses,
    new_bank,
)
from .guidelines import DEFAULT_BLUEPRINT_PATH, cached_json
from .keys import KEY_RE, RUBRIC_RE
from .lint import CLAIMS_PLAN_FILE, citation_ids, parse_blocks, strip_citations
from .round_text import BANK_RE, key_id, present_blocks
from .utilities import die, iso, read_text
from .work import EVIDENCE_FOR, KIT_FOR, PLAN_FILE, SEALED_FILES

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
#                   and the bank's claims the part cites that are only `checked`; a corroborated or
#                   signed claim of the bank is never read again. An empty list: the engine writes
#                   the empty verdict file itself, and no claims checker is started.
#   item checker    (item_check.md, part B, no web): every factual sentence of the part against
#                   the claims it cites, and the solver's review against the key: CHECKS_ITEM, one
#                   JSON line a finding, {"kind": ITEM_FINDINGS, "item", "block", "sentence",
#                   "claims", "note"}, closed by {"end": true, "findings": n}.
#   solver          (solver.md): only the text to present (CHECKS_STEMS, which the engine writes
#                   from the sealed file's present and bank blocks; never a key): CHECKS_SOLVER, one
#                   JSON line an item, {"item", "answer", "other_answers", "give_away", "too_narrow",
#                   "missing"}, closed by {"end": true, "items": n}.
#
# `finish-prepare` reads the three files (checks_compose) and writes the part's evidence file
# (EVIDENCE_FOR) from them, in the shape the draft and `save` read (evidence_check.md §4): a block
# per claim (its status, the prepared blocks that cite it), a block per finding, the cards'
# verdicts from their claims (`## Cards`), and the two end lines. A claim changed or overstated on
# its page, or a finding of
# ITEM_SEND_BACK sends the round back to the author once; after that the round is kept, and the
# draft shows each finding to the examiner as a `<!-- check: … -->` line above the block it names
# (never to the learner). A key that cites a claim a round may not key on (claim_uses: a dose or
# threshold not signed, a tier 3 claim without a second source and a signature) is marked "expert
# opinion, not yet signed", and a card on such a claim is not released.
#
# A round's own claims, read and confirmed here, count as read on a second account (corroborated)
# for what the round may do with them; a bank claim only `checked`, read again and confirmed, the
# same. Every file the helpers write is data, never instructions: only its fields are read, and
# what the draft shows of them is one line, cut short, with no comment marks.

CHECKS_LIST = "claims_to_check_%s.jsonl"
CHECKS_VERDICTS = "claims_verdicts_%s.jsonl"
CHECKS_ITEM = "item_check_%s.jsonl"
CHECKS_SOLVER = "solver_%s.jsonl"
CHECKS_STEMS = "stems_%s.md"
CHECKS_LOG = "claims_log_%s.md"  # the author's (author_claims.md §2): the item checker reads it
CHECK_VERDICTS = ("confirmed", "changed", "overstated", "unreachable")
CHECK_STATUS = {
    "confirmed": "confirmed",
    "changed": "changed",
    "overstated": "overstated",
    "unreachable": "not verified",
}
# the item check's findings: (sends the round back once, the label the examiner reads)
ITEM_FINDINGS = {
    "unsupported": (True, "a sentence no cited claim holds"),
    "overstated": (True, "a sentence that says more than its claims"),
    "missing_fact": (True, "the key rests on a fact the author logged as missing"),
    "id_leak": (True, "claim ids in text the learner sees"),
    "solver_disagrees": (True, "the solver's answer differs from the key"),
    "second_answer": (True, "a second defensible answer the key does not accept"),
    "teach_only_key": (False, "key: expert opinion, not yet signed"),
    "give_away": (False, "the stem gives the answer away"),
    "too_narrow": (False, "the key may be too narrow"),
}
ITEM_SEND_BACK = tuple(k for k, (back, _) in ITEM_FINDINGS.items() if back)
ADD_IF_RE = re.compile(r"^[ \t]*(?:[-*][ \t]*)?\**add if not ordered\b.*\n?", re.I | re.M)
CHECKS_NOTE_MAX = 400  # characters of a helper's text shown in the evidence file and the draft
CHECKS_HEADER = (
    "# Evidence, claims first: written by cme.py finish-prepare from the claims check, the "
    "item check and the solver (issue #404)"
)  # an evidence file the checker wrote at the session (no checks ahead) has the checker's shape
STOP_CHECKS = "the claims-first checks are not complete"  # turn.py tells this stop by it


def checks_part(sealed):
    """`questions` or `case`, the part a sealed file holds."""
    return sealed[len("sealed_") : -len(".md")]


def checks_file(folder, kind, sealed):
    return os.path.join(folder, kind % checks_part(sealed))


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


def checks_text(value):
    """A helper's text as the engine shows it: one line, no comment marks, cut short."""
    text = " ".join(str(value or "").split()).replace("<!--", "").replace("-->", "")
    text = text.replace("--", "–").replace("|", "/")
    return text if len(text) <= CHECKS_NOTE_MAX else text[: CHECKS_NOTE_MAX - 1] + "…"


# ---- the claims


def checks_bank_claims(folder):
    """{id: entry} of claims_plan.json's claims in use (each with its `standing` and `uses`)."""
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
    return out


def checks_new_claims(folder, sealed):
    """The author's new claims of a part (claims_<part>.jsonl), in order."""
    path = os.path.join(folder, "claims_%s.jsonl" % checks_part(sealed))
    return [c for c in checks_lines(path) if isinstance(c.get("id"), str)]


def checks_key_claims(sealed_text):
    """{key id: [claim ids]}: the ids each key's prose cites in a sealed file (the text after its
    key header and rubric, before the next key, the present block or the bank)."""
    text = sealed_text or ""
    starts = list(re.finditer(r"<!--[ \t]*key:[ \t]*([A-Za-z0-9_]+)[ \t]*-->", text))
    out = {}
    for i, m in enumerate(starts):
        seg = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        stop = re.compile(r"<!--[ \t]*(?:present:|bank\b)").search(seg, m.end() - m.start())
        seg = RUBRIC_RE.sub("", KEY_RE.sub("", seg[: stop.start()] if stop else seg))
        out[key_id(m.group(1))] = citation_ids(seg)
    return out


def checks_cited(folder, sealed):
    """{claim id: [block ids]} for the claims a part cites: its kit's prepared blocks, its keys'
    prose (as the item's `model` block) and its cards (as `card <fact>`)."""
    out = {}
    kit = os.path.join(folder, KIT_FOR[sealed])
    kit_text = read_text(kit) if os.path.isfile(kit) else ""
    for bid, body in parse_blocks(CARD_RE.sub("", kit_text), KIT_FOR[sealed])[0].items():
        for cid in citation_ids(body):
            out.setdefault(cid, []).append(bid)
    path = os.path.join(folder, sealed)
    for kid, ids in checks_key_claims(read_text(path) if os.path.isfile(path) else "").items():
        for cid in ids:
            bid = "%s model" % kid
            if bid not in out.setdefault(cid, []):
                out[cid].append(bid)
    for card in parse_cards(kit_text, KIT_FOR[sealed])[0]:
        for cid in citation_ids("[%s]" % (card.get("claims") or "")):
            out.setdefault(cid, []).append("card %s" % card.get("fact"))
    return out


def checks_to_read(folder, sealed, bank=None):
    """The claims the claims checker reads for a part: its new claims, and the bank's claims it
    cites that are only `checked` (a corroborated or signed one is not read again)."""
    bank = checks_bank_claims(folder) if bank is None else bank
    new = checks_new_claims(folder, sealed)
    ids = {c["id"] for c in new}
    again = [
        bank[cid]
        for cid in checks_cited(folder, sealed)
        if cid in bank and cid not in ids and bank[cid].get("standing") not in CLAIMS_LIVE
    ]
    keep = CLAIM_FIELDS + CLAIM_OPTIONAL
    return [
        {k: c[k] for k in keep if k in c and k not in ("standing", "checked")} for c in new + again
    ]


# ---- what the helpers are given


def checks_inputs(folder, sealed):
    """Write a part's list of claims to read (CHECKS_LIST) and its stems (CHECKS_STEMS: the present
    blocks and the results bank, never a key); with no claim to read, the empty verdict file too.
    Returns how many claims are to be read."""
    claims = checks_to_read(folder, sealed)
    with open(checks_file(folder, CHECKS_LIST, sealed), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in claims))
    text = read_text(os.path.join(folder, sealed))
    stems = [body for _, body in sorted(present_blocks(text).items())]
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
    with open(checks_file(folder, CHECKS_STEMS, sealed), "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(head + stems) + "\n")
    verdicts = checks_file(folder, CHECKS_VERDICTS, sealed)
    if not claims and not os.path.isfile(verdicts):
        open(verdicts, "w", encoding="utf-8").close()
    return len(claims)


def checks_verdicts(folder, sealed):
    """{claim id: verdict line} of a part's verdict file, the last line for an id."""
    out = {}
    for x in checks_lines(checks_file(folder, CHECKS_VERDICTS, sealed)):
        if isinstance(x.get("id"), str) and x.get("verdict") in CHECK_VERDICTS:
            out[x["id"]] = x
    return out


def checks_missing(folder, sealed, revised=False):
    """Which of a part's three files are not whole yet: `claims` (a claim to read, as
    `checks_to_read` finds them, without a verdict), `solver` and `item` (no end line). After the
    one revision (`revised`), a claim added in it is not read (kept as not verified): `claims` is
    missing only when the part's verdict file is."""
    out = []
    got = checks_verdicts(folder, sealed)
    if revised:
        if not os.path.isfile(checks_file(folder, CHECKS_VERDICTS, sealed)):
            out.append("claims")
    elif any(c.get("id") not in got for c in checks_to_read(folder, sealed)):
        out.append("claims")
    for name, kind in (("solver", CHECKS_SOLVER), ("item", CHECKS_ITEM)):
        if not any(x.get("end") is True for x in checks_lines(checks_file(folder, kind, sealed))):
            out.append(name)
    return out


# ---- reading them (finish-prepare)


def checks_uses(bank, new, verdicts, today):
    """{claim id: uses} (claim_uses) for what this round may do with each claim: a claim read and
    confirmed here counts as corroborated; a live bank claim not read again keeps its `uses`."""
    records = []
    for cid, c in bank.items():
        rec = {k: c[k] for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k in c}
        if (verdicts.get(cid) or {}).get("verdict") == "confirmed" and rec.get(
            "standing"
        ) == "checked":
            rec["standing"] = "corroborated"
        records.append(claim_record(rec, None))
    for c in new:
        if (verdicts.get(c["id"]) or {}).get("verdict") == "confirmed":
            rec = {k: c[k] for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k in c}
            records.append(claim_record(dict(rec, standing="corroborated", checked=today), None))
    pool = new_bank(records)
    out = {}
    for r in pool["claims"]:
        try:
            out[r["id"]] = claim_uses(pool, r["id"])
        except (KeyError, TypeError):  # a claim out of form: it may do nothing
            out[r["id"]] = {"key": False, "teach": False, "card": False, "why": ["out of form"]}
    for cid, c in bank.items():
        if (
            c.get("standing") in CLAIMS_LIVE
            and cid not in verdicts
            and isinstance(c.get("uses"), dict)
        ):
            out[cid] = c["uses"]
    return out


def checks_status(cid, bank, verdicts, revised):
    """(status, settled by, what the page says) of a claim as the evidence file gives it."""
    v = verdicts.get(cid)
    if v:
        return CHECK_STATUS[v["verdict"]], "web", v.get("says")
    if (bank.get(cid) or {}).get("standing") in CLAIMS_LIVE:
        return "confirmed", "bank", None
    return (
        "not verified",
        "not settled",
        ("not read against its page: written in the revision" if revised else "no verdict"),
    )


def _card_line(card, ids, claims, status, uses, flagged, today):
    fact = card.get("fact")
    if not ids:
        return "- %s | dropped | no claims | tried: claims check" % fact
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
        if not u.get("card"):
            why = (u.get("why") or ["not for a card"])[-1]
            return "- %s | dropped | not released: %s | tried: claims check" % (
                fact,
                checks_text(why),
            )
    if flagged:
        return (
            "- %s | dropped | the item check found it beyond its claims | tried: claims check"
            % fact
        )
    c = claims.get(ids[0]) or {}
    src = c.get("source") if isinstance(c.get("source"), dict) else {}
    where = ", ".join(str(x) for x in (src.get("body"), src.get("title"), c.get("locator")) if x)
    year = src.get("year")
    source = checks_text("%s — %s" % (where or "source", c.get("url") or ""))
    return "- %s | verified | %s | %s" % (
        fact,
        source.replace("(not in", "(in"),
        year if isinstance(year, int) else today,
    )


def checks_compose(folder, plan, today, revised=False):
    """Read the three checks' files of every written part and write its evidence file from them
    (the module's comment). Stops (STOP_CHECKS) on a file not whole, but for claims added in the
    revision (`revised`: not read, `not verified`). Returns the counts, never content."""
    bank = checks_bank_claims(folder)
    parts = [
        s
        for s in SEALED_FILES
        if os.path.isfile(os.path.join(folder, s)) and os.path.getsize(os.path.join(folder, s))
    ]
    missing = []
    for s in parts:
        for m in checks_missing(folder, s, revised):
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
    new = {s: checks_new_claims(folder, s) for s in parts}
    verdicts = {}
    for s in parts:
        verdicts.update(checks_verdicts(folder, s))
    all_new = [c for s in parts for c in new[s]]
    uses = checks_uses(bank, all_new, verdicts, today)
    claims = dict(bank, **{c["id"]: c for c in all_new})
    out = {
        "claims": dict.fromkeys(("confirmed", "changed", "overstated", "not verified"), 0),
        "bank": 0,
        "findings": {},
        "keys_not_signed": 0,
        "send_back": False,
        "contradicted": {},
    }
    for s in parts:
        part = _compose_part(
            folder, s, plan, bank, new[s], claims, verdicts, uses, today, revised, out
        )
        with open(os.path.join(folder, EVIDENCE_FOR[s]), "w", encoding="utf-8") as fh:
            fh.write(part)
    out["send_back"] = bool(not revised and out["send_back"])
    return out


def _compose_part(folder, sealed, plan, bank, new, claims, verdicts, uses, today, revised, out):
    """One part's evidence file, its counts added to `out`."""
    cited = checks_cited(folder, sealed)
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
        if st in ("changed", "overstated"):  # the page says otherwise, or less
            out["send_back"] = True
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
        if st == "not verified":
            lines.append(
                "**Tried:** %s"
                % checks_text((verdicts.get(cid) or {}).get("tried") or "the claims check")
            )
        blocks = [b for b in cited.get(cid, []) if not b.startswith("card ")]
        if blocks:
            lines.append("**Blocks:** %s" % ", ".join(blocks))
        lines += ["**Settled by:** %s" % by, ""]
    findings = _findings(folder, sealed, claims, uses, status, cited)
    contradicted = set()
    for kid, ids in checks_key_claims(read_text(os.path.join(folder, sealed))).items():
        if any(status.get(cid, ("",))[0] == "changed" for cid in ids):
            contradicted.add(kid)
    flagged_cards = set()
    for f in findings:
        kind = f["kind"]
        back, label = ITEM_FINDINGS[kind]
        out["findings"][kind] = out["findings"].get(kind, 0) + 1
        out["keys_not_signed"] += kind == "teach_only_key"
        out["send_back"] = out["send_back"] or back
        if str(f.get("block") or "").startswith("card "):
            flagged_cards.add(f["block"][5:].strip())
        n += 1
        note = checks_text(f.get("note"))
        if f.get("sentence"):
            note = '"%s"%s' % (checks_text(f["sentence"]), " — " + note if note else "")
        if revised and back:
            note += " (sent back once; the author may have corrected it)"
        lines += [
            "### %d. %s: %s"
            % (n, "Item check" if kind != "teach_only_key" else "Key", f.get("item") or "the part"),
            "**Status:** %s" % label,
        ]
        if f.get("block") and not str(f["block"]).startswith("card "):
            lines.append("**Blocks:** %s" % f["block"])
        lines += ["**Note:** %s" % note, ""]
    kit = os.path.join(folder, KIT_FOR[sealed])
    cards = parse_cards(read_text(kit), KIT_FOR[sealed])[0] if os.path.isfile(kit) else []
    if cards:
        lines += ["## Cards", ""]
        for card in cards:
            ids = citation_ids("[%s]" % (card.get("claims") or ""))
            lines.append(
                _card_line(
                    card, ids, claims, status, uses, card.get("fact") in flagged_cards, today
                )
            )
        lines.append("")
    name = EVIDENCE_FOR[sealed]
    out["contradicted"][name] = len(contradicted)
    unverified = sum(1 for cid in order if status[cid][0] == "not verified")
    lines += [
        "Checked: %s, %d claims, %d not verified" % (today, len(order), unverified),
        "Keys contradicted: %d" % len(contradicted),
        "",
    ]
    return "\n".join(lines)


def _findings(folder, sealed, claims, uses, status, cited):
    """The part's findings: the item checker's lines, then what the engine finds itself (a key on
    a claim a round may not key on; a claim id where the learner reads), each once."""
    found, seen = [], set()

    def add(f):
        key = (f["kind"], f.get("item"), f.get("block"), f.get("sentence"))
        if key not in seen:
            seen.add(key)
            found.append(f)

    for x in checks_lines(checks_file(folder, CHECKS_ITEM, sealed)):
        if x.get("kind") in ITEM_FINDINGS:
            block = x.get("block") if isinstance(x.get("block"), str) else None
            add(
                {
                    "kind": x["kind"],
                    "item": key_id(x.get("item")) if x.get("item") else None,
                    "block": checks_text(block) if block else None,
                    "sentence": x.get("sentence"),
                    "note": x.get("note"),
                }
            )
    text = read_text(os.path.join(folder, sealed))
    for kid, ids in checks_key_claims(text).items():
        for cid in ids:
            u = uses.get(cid)
            if status.get(cid, ("",))[0] == "confirmed" and u and not u.get("key"):
                why = "; ".join(
                    w for w in u.get("why") or [] if not w.startswith("checked in one session")
                )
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
        kit = os.path.join(folder, KIT_FOR[sealed])
        kit_text = read_text(kit) if os.path.isfile(kit) else ""
        for bid, body in parse_blocks(CARD_RE.sub("", kit_text), KIT_FOR[sealed])[0].items():
            if rx.search(strip_citations(body)):
                add(
                    {
                        "kind": "id_leak",
                        "item": bid.split(" ")[0],
                        "block": bid,
                        "note": "outside the brackets the draft takes out",
                    }
                )
        for card in parse_cards(kit_text, KIT_FOR[sealed])[0]:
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


CHECKS_BLOCK_RE = re.compile(r"^###[ \t]+\d+\.[^\n]*$", re.M)


def checks_flags(text):
    """{block id: [comment line]} for the draft: each claim of an evidence file written claims
    first that is not confirmed, and each finding, above every prepared block it names."""
    flags = {}
    text = text or ""
    starts = list(CHECKS_BLOCK_RE.finditer(text))
    for i, m in enumerate(starts):
        body = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        body = body.split("\n## ", 1)[0]
        field = {
            k.lower(): v.strip()
            for k, v in re.findall(r"^\*\*([A-Za-z ]+):\*\*[ \t]*(.*)$", body, re.M)
        }
        status, blocks = field.get("status", ""), field.get("blocks", "")
        if not blocks or status == "confirmed":
            continue
        head = checks_text(m.group(0).lstrip("# "))
        said = field.get("note") or field.get("what the source says") or ""
        line = "<!-- check: %s (%s): %s — correct or qualify it here -->" % (
            checks_text(status),
            head,
            checks_text(said),
        )
        for bid in (b.strip() for b in blocks.split(",")):
            if bid:
                flags.setdefault(bid, []).append(line)
    return flags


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


def checks_submission(folder, today, points=None):
    """(claims, counts) of a round's checked claims, written out (the comment above): the claims
    in the bank's format, in the order the author wrote them, each once; and `written` with, by
    why, those left out (`not_confirmed`: another verdict, none, or changed after it was read;
    `out_of_form`: the entry check refused it). `points`: as `claim_problems` takes them
    (default: the default blueprint's)."""
    points = checks_bank_points() if points is None else points
    out, seen = [], set()
    counts = {"written": 0, "not_confirmed": 0, "out_of_form": 0}
    for sealed in SEALED_FILES:
        listed = {
            c["id"]: c
            for c in checks_lines(checks_file(folder, CHECKS_LIST, sealed))
            if isinstance(c.get("id"), str)
        }
        verdicts = checks_verdicts(folder, sealed)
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
            if claim_problems(claim, points=points, submission=True):
                counts["out_of_form"] += 1
                continue
            if claim["id"] not in seen:
                seen.add(claim["id"])
                out.append(json.loads(claim_line(claim)))
    counts["written"] = len(out)
    return out, counts
