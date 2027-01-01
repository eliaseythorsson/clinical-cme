# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A prepared round, drafted ahead."""

import base64
import datetime as dt
import hashlib
import json
import os
import re
import sys
import zlib

from .bank_merge import BANK_OUT_WORDS
from .bank_own import bank_large_say, bank_publish, disputes_leave, signatures_leave
from .bank_place import own_bank
from .card_readings import take_card_readings
from .cards import (
    CARD_OPEN_RE,
    CARD_RE,
    CARDS_GATED_KEY,
    CARDS_REWRITE_MAX,
    CARDS_SIGNATURES_KEY,
    CARDS_SIGNED_FILE,
    CARDS_TWICE_KEY,
    NOT_VERIFIED_MAX,
    card_checks,
    cards_line,
    cards_need_recheck,
    cards_rewrite,
    cards_to_recheck,
    deck_input,
    deck_suspensions,
    mark_signed_cards,
    moved_card_sources,
    refresh_signing,
    round_cards,
    send_rewrites_at_prepare,
    settle_signed_later,
    settle_unsigned_cards,
    signing_lost,
    suspend_for_records,
)
from .claims import DISPUTES_JOB, claims_round, claims_secret
from .claims_checks import (
    checks_bank_claims,
    checks_bank_points,
    checks_cited,
    checks_claim_id,
    checks_compose,
    checks_forms,
    checks_listed,
    checks_mended,
    checks_new_claims,
    checks_optional,
    checks_read_differently,
    checks_readings,
    checks_submission,
)
from .claims_format import (
    CLAIM_FINDING_PREFIX,
    CLAIM_STATEMENT_MAX,
    CLAIM_VERDICTS,
    claim_digest_ok,
    claim_disputed_problems,
    claim_exact,
    claim_finding_problems,
    claim_line,
    claim_reading_line,
    claim_reading_problems,
    read_bank_file,
    read_readings_file,
)
from .claims_search import claims_found_ok, item_blueprints
from .claims_signing import IN_USE_JOB, signs_claims
from .claims_used import SIDE_KEY, claims_used, live_claims, side_searches
from .clock import note_sent_back, prep_cost, read_times, stamp
from .concept import (
    CONCEPT_KEY,
    concept_given,
    concept_ready,
    concept_take,
    concepts_for_author,
    concepts_to_keep,
)
from .constants import (
    CLAIMS_SEARCHES_FILE,
    CLAIMS_SUBMISSION_FILE,
    LADDER_STEPS,
    LIVE_FINDINGS_FILE,
    PARAGRAPHS,
    PREPARED_MAX_AGE_DAYS,
    ROUND_CLAIMS_FILE,
    SKILL_VERSION,
)
from .guidelines import (
    GUIDELINE_STATUSES,
    NOT_READ,
    downgrade_not_read,
    effective_guidelines,
    file_tag_results,
    load_guidelines,
    prepare_tag_checks,
    read_tag_results_twice,
    round_tag_results,
    tag_not_read,
)
from .keys import check_key_headers, optional_by_lack
from .layout import PREPARED_PATH, claims_path, readings_path
from .lint import (
    CLAIMS_DOUBT_FILE,
    CLAIMS_FOUND_FILE,
    CLAIMS_PLAN_FILE,
    concept_expected,
    concept_files,
    concept_problems,
    folder_claim_statements,
    lint_judged,
    lint_lines,
    lint_once,
    lint_round,
    lint_summary,
    repeated_claims_problem,
    write_lint_details,
)
from .network import take_network
from .plan import plan_options_given, plan_round, plan_summary
from .readings import forms_before, kept_readings, note_figure_forms
from .record import dispute_fault, dispute_won
from .round_items import clear_sent_back, hold, lift_hold
from .round_text import BANK_RE, PRESENT_RE, blocks, key_id, present_blocks
from .send_back import write_sent_back
from .signatures import signing_again, signing_settled
from .store import NEUTRAL, ROUND, commit, published, write_ledger
from .themed_blocks import block_status, plan_counts
from .usage import (
    apply_extras_pref,
    apply_prefs,
    apply_usage_pref,
    caps_off,
    card_caps,
    claims_first,
    helpers_on,
    signed_only,
    speed_settings,
    under_the_hood_this_round,
)
from .utilities import (
    CmeError,
    apply_paragraphs,
    bump_gen,
    content_gen,
    die,
    iso,
    load_json,
    page_rewrites,
    parse_date,
    read_text,
    save_json,
    today_from,
)
from .websites import listed_entry, plugin_sites
from .work import (
    CHECKED_FILES,
    CONCEPT_FILE,
    CONCEPT_READY,
    ENGINE_FILES,
    EVIDENCE_FOR,
    KIT_FOR,
    NEXT_DIR,
    PLAN_FILE,
    PREPARED_FILES,
    SEALED_FILES,
    TIMES_FILE,
    current_ledger,
    engine_file_changed,
    in_work,
    job,
    publish_json,
    publish_text,
    refuse_newer,
    store_file,
    store_kind,
)

# ---------------------------------------------------------------- prepared round (drafted ahead)


def pack(obj):
    """Not readable at a glance: the prepared round sits in the learner's own store."""
    return base64.b64encode(
        zlib.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"), 9)
    ).decode("ascii")


def unpack(text):
    return json.loads(zlib.decompress(base64.b64decode(text)).decode("utf-8"))


# An engine before #936 would read a round of this one wrong: an optional action (`do [optional]: …`) is to it an
# element like any other, and costs a mark. It reads no version, but it takes a round without a `payload` for none:
# it says that there is no prepared round, writes the next one live and leaves the file alone until its own save
# or preparation replaces it, as it would any round that no longer fits the ledger. So the round stands under
# PACKED, and `payload` is there and empty: by that name the older engine still knows the file for what it is, and
# carries its `claims` on. This engine reads both forms.
PREPARED_V, PACKED = 3, "packed"


def prepared_payload(doc):
    """The packed round of a prepared document, in this form or the one before; None for any other, an empty one, or
    one of a later form, which this engine would read wrong in its turn."""
    if not isinstance(doc, dict) or (isinstance(doc.get("v"), int) and doc["v"] > PREPARED_V):
        return None
    return doc.get(PACKED) or doc.get("payload") or None


def cmd_prepare(args):
    """After the close (or in a prepare-only job): plan the NEXT round as of tomorrow from the
    current ledger of the work folder, into <work>/next/plan.json, so that the whole round
    (short questions, case, feedback notes) can be drafted now and the next session starts with
    nothing to write. Prints counts only."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    refuse_newer(st)  # the round would be tied to a ledger this engine cannot write
    # the round is written for the mix the next `start` will use: a mix set on the page and not
    # yet in the ledger counts here too (in memory only; `start` and `save` apply it for good)
    rewritten = page_rewrites(apply_prefs(st, info.get("prefs")))
    cfg = st["config"]
    why = None
    if not cfg["prepare_ahead"]:
        why = "prepare_ahead is off"
    elif st.get("unreflected") and not args.allow_unreflected:
        why = "the last session is still waiting for its reflection"
    elif (
        args.if_needed
        and not rewritten
        and prepared_fits(store_file(work, info, PREPARED_PATH), st, today)
    ):
        why = "a round is already prepared"
    if why:
        print(json.dumps({"ok": True, "prepare": False, "why": why}))
        return
    kept = {}
    if rewritten:
        # a paragraph written on the page is kept in the ledger here, with its labels cleared: the
        # round is written for the new words and tied to the ledger that holds them. (A new mix
        # is only planned with; `start` and `save` keep that.)
        fresh, _ = current_ledger(work, info)
        apply_paragraphs(fresh, info.get("prefs") or {}, [])
        apply_usage_pref(fresh, info.get("prefs") or {}, [])
        apply_extras_pref(fresh, info.get("prefs") or {}, [])
        write_ledger(work, info, fresh, today, ROUND, kept)
        bump_gen(st)  # the ledger planned with is that one, plus a mix still waiting
    plan = plan_round(
        st, None, today + dt.timedelta(days=1)
    )  # no one-off options: the round as set
    folder = os.path.join(work, NEXT_DIR)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, PLAN_FILE)
    summary = plan_summary(plan, out)
    tags = prepare_tag_checks(work, info, st, plan, today, folder)
    if not caps_off(
        card_caps(st)
    ):  # the cards to write again, with what the records read now say (#108)
        rewrites = cards_rewrite(
            st, *moved_card_sources(work, info, st), cap=None, gated=claims_first(st)
        )
        plan.pop("cards_rewrite", None)
        if rewrites:
            plan["cards_rewrite"] = rewrites[:CARDS_REWRITE_MAX]
            summary["cards_rewrite"] = {
                "count": len(plan["cards_rewrite"]),
                "waiting": len(rewrites) - len(plan["cards_rewrite"]),
            }
    if claims_first(st):  # written claims first (spec #394): the brief and the lint follow it
        plan["claims_first"] = True
    plan["under_the_hood"] = under_the_hood_this_round(st)  # its explanation, rule 17
    if plan["under_the_hood"]:  # what was explained before, and what was missed (#931)
        plan["concepts"] = concepts_for_author(work, info, st, plan, today, folder)
    plan["prepared"] = {"gen": content_gen(st), "made": iso(today), "session_id": st.get("next_id")}
    save_json(plan, out)
    if tags is not None:
        summary["tag_checks"] = tags
    summary.update(
        {
            "prepare": True,
            "gen": content_gen(st),
            "folder": os.path.abspath(folder),
            "note": "Sealed: have the whole round drafted for this plan into this folder "
            "(sealed_questions.md, sealed_case.md, kit_questions.md, kit_case.md), "
            "have each sealed file checked (evidence_questions.md, evidence_case.md) and the "
            "guideline tags of each list in tag_checks.checkers (one checker each), "
            "then run finish-prepare --work on the same work folder.",
        }
    )
    if rewritten:
        summary.update(kept)
        summary["page_settings_applied"] = {
            k: "updated" for k, _, name in PARAGRAPHS if name in rewritten
        }
        published(work, info, summary)
    print(json.dumps(summary, ensure_ascii=False))


def prepared_round_files(plan, folder):
    """The files drafted for a plan in `folder` that belong in the prepared round: (files, has,
    warnings). Stops when the first part's sealed file is not usable."""
    files = {}
    for name in PREPARED_FILES:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if text.strip():
                files[name] = text
    counts = plan.get("counts") or {}
    short = (counts.get("mcqs") or 0) + (counts.get("focused") or 0)
    has, warnings = [], []
    if present_blocks(files.get("sealed_questions.md")).get("questions"):
        has.append("questions")
    if present_blocks(files.get("sealed_case.md")).get("case"):
        has.append("case")
    if short and "questions" not in has:
        die(
            "sealed_questions.md with a <!-- present: questions --> … <!-- /present --> block is missing in %s"
            % folder
        )
    if not short and "case" not in has:
        die(
            "sealed_case.md with a <!-- present: case --> … <!-- /present --> block is missing in %s"
            % folder
        )
    if counts.get("case") and "case" not in has:
        files.pop("sealed_case.md", None)
        files.pop("kit_case.md", None)
        files.pop("evidence_case.md", None)
        warnings.append("no usable sealed_case.md: the case will be drafted at the next session")
    if not counts.get("case"):
        files.pop("sealed_case.md", None)
        files.pop("kit_case.md", None)
        files.pop("evidence_case.md", None)
    if "questions" not in has:
        files.pop("kit_questions.md", None)
        files.pop("evidence_questions.md", None)
    has += [n[:-3] for n in PREPARED_FILES[2:] if n in files]
    return files, has, warnings


def plan_for_prepared(st, plan_path):
    plan = load_json(plan_path)
    meta = plan.get("prepared") or {}
    if meta.get("gen") != content_gen(st):
        die(
            "this plan was not made by `prepare` from this ledger (gen %s, ledger %s): run `prepare` again"
            % (meta.get("gen"), content_gen(st))
        )
    return plan


def prepared_doc(st, plan, files, has, claims=None, own=None, concept=None):
    """The prepared round as it is kept in the store (data/prepared.json), packed. `claims`: the
    round's claims and readings written out (_write_claims_out's carry), packed beside it, for the
    learner's store and a later preparation of the same round id. `own`: this preparation's own
    claims and readings by part (_write_claims_out's), packed inside the round itself, so that
    they go where its sealed files go and with nothing of another preparation (issue #498). `concept`: its
    Under the hood explanation (concept_ready), packed beside them: no file of the round, so `has` is silent."""
    # the author's list of concepts stays behind: the round has no use for it
    plan = {k: v for k, v in plan.items() if k != "concepts"}
    inner = {"plan": plan, "files": files, **({"claims": own} if own else {})}
    if concept:
        inner[CONCEPT_KEY] = concept
    doc = {
        "v": PREPARED_V,
        "gen": content_gen(st),
        "made": (plan.get("prepared") or {}).get("made"),
        "session_id": st.get("next_id"),
        "counts": plan.get("counts") or {},
        "has": has,
        "payload": "",
        PACKED: pack(inner),
    }
    if claims:
        doc["claims"] = pack(claims)
    return doc


# The last two lines of an evidence file, as references/evidence_check.md §4 prescribes them.
CHECKED_RE = re.compile(
    r"^[ \t>*_`-]*Checked[ \t*_`]*:[ \t*_`]*(\S.*?),[ \t]*(\d+)[ \t]+claims?[ \t]*,"
    r"[ \t]*(\d+)[ \t]+not[ \t]+verified[ \t*_`.]*$",
    re.M | re.I,
)
EVIDENCE_BLOCK_RE = re.compile(r"^#{2,4}[ \t]+\d+[.)]", re.M)
STATUS_RE = re.compile(r"^[ \t>*_`-]*Status[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
TRIED_RE = re.compile(r"^[ \t>*_`-]*Tried[ \t*_`]*:[ \t*_`]*\S", re.M | re.I)
CONTRADICTED_RE = re.compile(
    r"^[ \t>*_`-]*Keys contradicted[ \t*_`]*:[ \t*_`]*(\d+)[ \t*_`.]*$", re.M | re.I
)
# A fetch that was refused (issue #555: the plugin's fetch gate, or a permission denied), as the
# checkers write it among the routes tried (checker_rules.md §2): `refused: <host>` on a `Tried:`
# line or in a card's `tried:` part. Only a plain host name is read, never an address.
TRIED_LINE_RE = re.compile(r"^.*\btried[ \t*_`]*:.*$", re.M | re.I)
REFUSED_RE = re.compile(r"\brefused:[ \t]*`?([A-Za-z0-9.-]{1,253})")
REFUSED_HOST_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
FETCH_REFUSED_HOSTS_MAX = 20  # the hosts finish-prepare names; the count is of every refusal
# A host the plugin lists that the learner's account does not allow (issue #598): the shell reader's
# `not allowed: <host>` (ADR 0038), written among the routes tried as a refusal is. A name that runs
# on into anything (a path, a port, a user, a query, another script's letter) is no host name here:
# a host ends at the line's end, a space, a backtick or `,;)`. `not reached: <host> …` (the site's
# own refusal, such as a browser check) is not this.
NOT_ALLOWED_RE = re.compile(r"\bnot[ \t]+allowed:[ \t]*`?([A-Za-z0-9.-]{1,253})(?=$|[ \t`,;)])")


def fetch_refused(texts):
    """{"count", "hosts"} of the fetches a round's evidence files record as refused: every
    `refused: <host>` among the routes tried, and the host names (lower case, sorted, at most
    FETCH_REFUSED_HOSTS_MAX). Host names only: what follows `refused:` and is not one is skipped."""
    return tried_hosts(texts, REFUSED_RE)


def fetch_not_allowed(texts):
    """{"count", "hosts"} of the fetches the learner's account did not allow (issue #598): every
    `not allowed: <host>` among the routes tried, read as `fetch_refused` reads its own."""
    return tried_hosts(texts, NOT_ALLOWED_RE)


def tried_hosts(texts, found):
    """{"count", "hosts"} of the host names `found` (a pattern) takes from the routes tried."""
    count, hosts = 0, set()
    for text in texts:
        for line in TRIED_LINE_RE.findall(text or ""):
            for raw in found.findall(line):
                host = raw.lower().rstrip(".")
                if REFUSED_HOST_RE.match(host):
                    count += 1
                    hosts.add(host)
    return {"count": count, "hosts": sorted(hosts)[:FETCH_REFUSED_HOSTS_MAX]}


# What a prepared round tells the learner of the sites their account lacks (issue #598); the
# words are the owner's (2026-12-21).
NOT_ALLOWED_SAY = (
    "Some sources for this round could not be checked: your account doesn't yet allow these "
    "websites: %s. You can add them in Settings > Capabilities > Allowed websites, one at a time."
)


def not_allowed_line(kept, path=None):
    """{"entries", "say"}: the line of a prepared round for the sites its checkers found the
    learner's account does not allow (`finish-prepare`'s `fetch_not_allowed`, kept in its plan),
    or None. Each is named as the learner adds it (`listed_entry`: the host as it failed, or
    `*.name` for a host under a listed tree), and only a site on the plugin's list: a learner is
    never asked to allow a site the plugin does not list, whatever a checker wrote, and with no
    list to read nothing is named."""
    if not isinstance(kept, dict) or not isinstance(kept.get("hosts"), list):
        return None
    listed = plugin_sites(path)
    named = []
    for h in kept["hosts"][:FETCH_REFUSED_HOSTS_MAX]:
        entry = listed_entry(h, listed) if isinstance(h, str) and REFUSED_HOST_RE.match(h) else None
        if entry and entry not in named:
            named.append(entry)
    if not named:
        return None
    return {"entries": named, "say": NOT_ALLOWED_SAY % ", ".join(named)}


SETTLED_RE = re.compile(r"^[ \t>*_`-]*Settled by[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)


def claim_blocks(text):
    """The claim blocks of an evidence file: those after the last end lines but one, as
    `checked_counts` reads them, each without the Cards section after the last claim."""
    text = text or ""
    lines = list(CHECKED_RE.finditer(text))
    body = text[
        lines[-2].end() if len(lines) > 1 else 0 : lines[-1].start() if lines else len(text)
    ]
    starts = [m.start() for m in EVIDENCE_BLOCK_RE.finditer(body)]
    return [
        body[at : starts[i + 1] if i + 1 < len(starts) else len(body)].split("\n## ", 1)[0]
        for i, at in enumerate(starts)
    ]


def block_step(block):
    """The step of the ladder a claim block's `Settled by:` line names, or `unrecorded`."""
    said = SETTLED_RE.search(block)
    value = " ".join(said.group(1).strip(" \t*_`.").lower().split()) if said else ""
    return next((s for s in LADDER_STEPS if value.startswith(s)), "unrecorded")


def ladder_steps(text):
    """How the claims of an evidence file were settled, by the step of the ladder each block's
    `Settled by:` line names (LADDER_STEPS, issue #273; `unrecorded` for a block without one),
    the blocks after the last end lines but one, as `checked_counts` reads them: {step: n}, the
    steps no claim took left out."""
    out = {}
    for block in claim_blocks(text):
        step = block_step(block)
        out[step] = out.get(step, 0) + 1
    return {s: out[s] for s in LADDER_STEPS + ("unrecorded",) if s in out}


def settled_by(texts):
    """How a played round's claims were settled, over its evidence files `texts`: {step: n} as
    `ladder_steps` counts them, with `bank` apart (a claim of the learner's claims bank that was
    not read again; claims first), which the ladder does not name (issue #551)."""
    out = {}
    for text in texts:
        for block in claim_blocks(text):
            said = SETTLED_RE.search(block)
            word = said.group(1).strip(" \t*_`.").lower() if said else ""
            step = "bank" if word == "bank" else block_step(block)
            out[step] = out.get(step, 0) + 1
    return {s: out[s] for s in ("bank",) + LADDER_STEPS + ("unrecorded",) if s in out}


NEW_CLAIM_RE = re.compile(r"^###\s*\d+\.\s*[qc]c\d")  # the author's own ids (author_claims.md §2)
WEB_PAGE_RE = re.compile(r"^[ \t>*_`-]*Source[ \t*_`]*:.*?(https?://[^\s<>)\]]+)", re.M | re.I)


def settled_web(texts):
    """What the claims settled on the web were (#914): `new` (written for this round), `bank_again` (a
    bank claim read again on its page) and `pages`, the different pages their sources name. One page
    settles many claims, so `pages` is what the web cost, and `settled_by`'s `web` is not."""
    out, pages = {"new": 0, "bank_again": 0}, set()
    for text in texts:
        for block in claim_blocks(text):
            if block_step(block) != "web":
                continue
            out["new" if NEW_CLAIM_RE.match(block.lstrip()) else "bank_again"] += 1
            page = WEB_PAGE_RE.search(block)
            if page:
                pages.add(page.group(1).split("#")[0].rstrip("/.,;"))
    return dict(out, pages=len(pages)) if out["new"] or out["bank_again"] else None


# A claim settled on the web from a paper names it (issue #277; evidence_check.md §4):
# `**Paper:** doi:<doi> | pmid:<pmid>; kind: RCT; journal: <name>; year: <yyyy>; author: <first
# author's surname>; acronym: <trial's>; contradicts row: <row id or none>`, every part but an id
# optional, with the markdown noise the other lines may have.
PAPER_RE = re.compile(r"^[ \t>*_`-]*Paper[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
BLOCKS_RE = re.compile(r"^[ \t>*_`-]*Blocks[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
DOI_RE = re.compile(r"(?:doi\s*:\s*|doi\.org/)?(10\.\d{4,9}/[^\s|;,`*]+)", re.I)
PMID_RE = re.compile(r"pmid\s*:?\s*(\d{1,9})\b", re.I)
PAPER_KIND_WORDS = (
    ("meta-analysis", ("meta-analysis", "meta analysis", "metaanalysis", "network meta")),
    ("systematic review", ("systematic review",)),
    ("RCT", ("rct", "randomised", "randomized", "trial")),
    ("review", ("review",)),
)


def _paper_kind(value):
    v = " ".join(value.lower().split())
    for kind, words in PAPER_KIND_WORDS:
        if any(w in v for w in words):
            return kind
    return None


def paper_line(value):
    """One `Paper:` line's value read: {doi, pmid, kind, journal, year, author, acronym,
    contradicts}, or None when it names neither a DOI nor a PubMed id."""
    value = value.strip(" \t*_`")
    doi, pmid = DOI_RE.search(value), PMID_RE.search(value)
    if not doi and not pmid:
        return None
    out = {
        "doi": doi.group(1).rstrip(".)").lower() if doi else None,
        "pmid": pmid.group(1) if pmid else None,
        "kind": None,
        "journal": None,
        "year": None,
        "author": None,
        "acronym": None,
        "contradicts": None,
    }
    for part in re.split(r";", value):
        name, sep, val = part.partition(":")
        if not sep:
            continue
        name = " ".join(name.strip(" \t*_`|").lower().split())
        val = " ".join(val.strip(" \t*_`.").split())
        if not val or val.lower() in ("none", "n/a", "-", "no", "unknown"):
            continue
        if name == "kind":
            out["kind"] = _paper_kind(val)
        elif name == "journal":
            out["journal"] = val
        elif name == "year":
            year = re.search(r"(?:19|20)\d{2}", val)
            out["year"] = year.group(0) if year else None
        elif name in ("author", "first author"):
            out["author"] = val
        elif name == "acronym":
            out["acronym"] = val
        elif name in ("contradicts row", "contradicts"):
            out["contradicts"] = val.strip("`")
    return out


def paper_notes(text):
    """The papers an evidence file names, one per claim block settled by `web` with a readable
    `Paper:` line: that line read (`paper_line`) with `blocks`, the ids of the items its
    `Blocks:` line names (Q1, case)."""
    out = []
    for block in claim_blocks(text):
        found = PAPER_RE.search(block)
        if not found or block_step(block) != "web":
            continue
        paper = paper_line(found.group(1))
        if paper is None:
            continue
        said = BLOCKS_RE.search(block)
        ids = re.findall(r"\b(Q\d+|case)\b", said.group(1), re.I) if said else []
        paper["blocks"] = list(dict.fromkeys(key_id(i) for i in ids))
        out.append(paper)
    return out


def round_paper_notes(work):
    """The papers the evidence files of the work folder name (`paper_notes`), both parts."""
    notes = []
    for name in EVIDENCE_FOR.values():
        path = in_work(work, name)
        if path:
            notes.extend(paper_notes(read_text(path)))
    return notes


def contradicted_keys(text):
    """The number on an evidence file's `Keys contradicted: <n>` line (the last one, if the
    file was written twice), or None when the file has no such line."""
    found = CONTRADICTED_RE.findall(text or "")
    return int(found[-1]) if found else None


def checked_counts(text):
    """What an evidence file says of its own check, from its `Checked: <date>, <n> claims, <n> not
    verified` line (the last one, if the file was written twice) and the claim blocks under it:
    {"claims", "not_verified", "untried"}, or None when the line is missing or cannot be read
    (also when it counts no claims, or more not verified than claims).

    `not_verified` is the larger of the line's number and the blocks whose status is "not
    verified", so that a line that undercounts its own blocks is not believed; `untried` is how
    many of those blocks have no `Tried:` line (no other route was attempted)."""
    text = text or ""
    lines = list(CHECKED_RE.finditer(text))
    if not lines:
        return None
    claims, not_verified = int(lines[-1].group(2)), int(lines[-1].group(3))
    if claims < 1 or not_verified > claims:
        return None
    body = text[lines[-2].end() if len(lines) > 1 else 0 : lines[-1].start()]
    starts = [m.start() for m in EVIDENCE_BLOCK_RE.finditer(body)]
    open_blocks = []
    for i, at in enumerate(starts):
        block = body[at : starts[i + 1] if i + 1 < len(starts) else len(body)]
        status = STATUS_RE.search(block)
        if status and re.match(r"not[ \t]+verified\b", status.group(1).strip(" \t*_`"), re.I):
            open_blocks.append(block)
    return {
        "claims": claims,
        "not_verified": min(claims, max(not_verified, len(open_blocks))),
        "untried": sum(1 for b in open_blocks if not TRIED_RE.search(b)),
    }


def needs_recheck(counts):
    """Does this part go back to its checker for one retry pass? Yes when more than a third of its
    claims is not verified, or when a claim was given up without another route being tried."""
    return claims_to_recheck(counts) > 0


def claims_to_recheck(counts):
    """How many of a part's claims send it back to its checker (needs_recheck): all not verified when
    they are too many, else only those given up without another route tried."""
    num, den = NOT_VERIFIED_MAX
    many = counts["not_verified"] * den > counts["claims"] * num
    return counts["not_verified"] if many else counts["untried"]


def not_verified_line(name, counts):
    line = "%s: %d of %d claims not verified" % (name, counts["not_verified"], counts["claims"])
    if counts["untried"]:
        line += ", %d without a `Tried:` line" % counts["untried"]
    return line


def cmd_finish_prepare(args):
    """After the checkers: lint the round drafted in <work>/next against the rulebook
    (references/standards.md), read the evidence files' counts of contradicted keys and, when the
    round is clean (or was revised), pack it and add it to the publish set as data/prepared.json.

    Definite problems stop the command and nothing is stashed: a missing or malformed key header
    (so that it is not found only at `save`, in the middle of the round), a missing kit or kit
    section, and an evidence file that is missing, empty or without its two count lines (never
    read as "nothing contradicted" or "everything verified").
    Judgement calls go back once: an abbreviation that looks undefined, time anchors that look
    mixed and a contradicted key to the author (`"revise": true`); a part with more than a third
    of its claims not verified, or a claim given up without another route tried, to its checker
    (`"recheck": [files]`). With --revised whatever is still found is accepted and listed under `warnings`.
    A judgement call of the lint that the author's last `keys` showed on the same text is accepted
    at once and sends nothing back (#924).
    Prints counts, file names and the names of keys, fields and kit sections only; what the lint
    found is written to <work>/next/lint.md, which only the author reads."""
    work, info = job(args)
    folder = os.path.join(work, NEXT_DIR)
    plan_path = os.path.join(folder, PLAN_FILE)
    if not os.path.isfile(plan_path):
        die("no plan in %s: run `prepare --work %s` first" % (folder, work))
    st, _ = current_ledger(work, info)
    plan = plan_for_prepared(st, plan_path)
    for key in (CARDS_GATED_KEY, CARDS_SIGNATURES_KEY, CARDS_TWICE_KEY):
        plan.pop(key, None)  # written below by the claims check, never handed in (#756)
    for name in (CLAIMS_PLAN_FILE, CLAIMS_DOUBT_FILE) if plan.get("claims_first") is True else ():
        if engine_file_changed(info, folder, name):
            die(
                "%s in %s is not as the engine wrote it, so what it says of a claim is not taken. "
                "Nothing was stashed. Run `claims --work %s --fetched` again, then this command"
                % (name, folder, work)
            )
    if plan.get("claims_first") is True and not claims_found_ok(st, info, folder):
        die(
            "%s in %s is not as `claims-search` wrote it, so what it says of a claim is not taken. "
            "Nothing was stashed. Remove it, run the searches again (`claims-search --work %s "
            "--item N --find …`), then this command" % (CLAIMS_FOUND_FILE, folder, work)
        )
    # what the revision changed outside the items that came back is as it was checked (#926)
    put_back = hold(folder) if args.revised else 0
    # claims first (issue #404): the evidence files are written here, from the three checks' files
    keyed = {}
    checks = (
        checks_compose(
            folder,
            plan,
            today_from(args),
            revised=args.revised,
            signing=signs_claims(st),
            signed_only=signed_only(st),
            helpers=helpers_on(st),
            forms=forms_before(st, st.get("next_id")),
            kept=kept_readings(st),
            keyed=keyed,
            blueprints=item_blueprints(st),
        )
        if plan.get("claims_first") is True and not args.no_evidence
        else None
    )
    files, has, warnings = prepared_round_files(plan, folder)
    _, key_problems = check_key_headers(
        [os.path.join(folder, n) for n in SEALED_FILES if n in files], plan
    )
    explained = dict((checks or {}).get("explanation") or {})
    known = folder_claim_statements(folder)
    if args.revised and not _concept_holds(folder, files, plan, known, explained):
        explained["kept"] = False  # the round is never stopped for it again: it goes without
    lint = lint_round(
        dict(files, **concept_files(folder)),
        plan,
        kits_required=True,
        candidates=not args.no_evidence,
        claims=known,
        revised=args.revised,
        spared=None
        if args.revised and explained.get("kept") is False
        else explained.get("broken", ()),
    )
    _stop_on_incomplete(folder, key_problems, lint, args.revised)
    lint["notes"] += repeated_claims_problem(folder, plan)  # never a stop: read again (#756)
    lint["notes"] += optional_by_lack(files.get(n) for n in SEALED_FILES)
    if checks is not None:
        own = [text for name, text in files.items() if name not in EVIDENCE_FOR.values()]
        own += [
            e["was"] for s in SEALED_FILES for e in checks_mended(folder, s).values() if "was" in e
        ]
        # and what was taken out with an action made optional, and why it was (#940)
        made = [x for s in SEALED_FILES for x in checks_optional(folder, s)]
        own += [str(t) for x in made for t in (x.get("why"), *(x.get("blocks") or {}).values())]
        lint_once(lint, EVIDENCE_FOR.values(), own)
    # what the author saw at his last check and left alone sends nothing back (#924)
    judged = [] if args.revised else lint_judged(folder, lint)
    out = {"ok": True}
    if args.no_evidence:
        # no checker was run (no helpers): the evidence is checked at the session, after the answers
        for name in EVIDENCE_FOR.values():
            files.pop(name, None)
        has = [h for h in has if not h.startswith("evidence_")]
        out.update({"evidence": "not checked", "contradicted": None})
        total, checked = 0, {}
    elif checks is not None:
        total, checked = _checks_counts(checks, files, out)
    else:
        total, checked = _evidence_counts(folder, files, out)
    refused = fetch_refused(files.get(name) for name in EVIDENCE_FOR.values())
    if refused["count"]:  # issue #555: for tuning the fetch gate's list of hosts
        out["fetch_refused"] = refused
    if not args.no_evidence:  # kept with the round for its testing note (issue #573)
        plan["prepared"] = dict(plan.get("prepared") or {}, fetch_refused=refused)
    not_allowed = fetch_not_allowed(files.get(name) for name in EVIDENCE_FOR.values())
    if not_allowed["count"]:  # issue #598: the sites the learner's account lacks, named at start
        out["fetch_not_allowed"] = not_allowed
        if not args.no_evidence:
            plan["prepared"] = dict(plan["prepared"], fetch_not_allowed=not_allowed)
    # the engine whose lint the kits passed: `save` holds a round's cards to the form of the
    # engine that prepared them (kits_in_statement_form, ADR 0039)
    plan["prepared"] = dict(plan.get("prepared") or {}, engine=SKILL_VERSION)
    results, tagged, moved_tags = _tag_check_counts(folder, plan, out)
    flagged = [name for name, counts in checked.items() if needs_recheck(counts)]
    carded = {} if args.no_evidence else _card_checks(files, plan, out, signed_only(st))
    recheck = _sent_back(args, folder, out, lint, total, tagged, flagged, carded, checks)
    note_sent_back(
        folder,
        _sent_back_kinds(out, recheck, lint, total, tagged, checked, flagged, carded, checks),
        # what the claims check mended or held back without the author, at either check (ADR 0051)
        checks["settled"] if checks is not None else None,
        accepted=None if args.revised else len(judged),
        demands=(checks or {}).get("demands"),
    )
    cost = prep_cost(folder)
    if cost:  # carried into the usage of the round once it is played (#913)
        plan["prepared"]["cost"] = cost
    warnings = _finish_warnings(args, out, warnings, lint, checked, flagged, carded, recheck)
    if checks is not None:
        warnings = warnings + _checks_warnings(args, checks)
    if (tagged or {}).get("named_twice"):
        warnings = warnings + [named_twice_line(tagged["named_twice"])]
    warnings = warnings + [
        "accepted as the author left it: %s" % line for line in lint_lines({"review": judged})
    ]
    if checks is not None and out["revise"]:  # which items, for the author alone (#926)
        write_sent_back(folder, plan, checks, lint["review"], LINT_KINDS, moved_tags)
    elif not args.revised:
        clear_sent_back(folder)
    if put_back:
        warnings = warnings + [PUT_BACK % put_back]
    if warnings:
        out["warnings"] = warnings
    if out["revise"] or recheck:
        out.update(
            {
                "stashed": False,
                "next": "%s, then run this command again with --revised"
                % "; then ".join(_send_back_steps(out, recheck, flagged, checks is not None)),
            }
        )
        print(json.dumps(out, ensure_ascii=False))
        return
    concept = concept_ready(folder) if explained.get("kept") else None
    if concept_expected(plan):  # that there is one, and nothing of it (rule 17)
        out["under_the_hood"] = bool(concept)
        if not concept:
            out.setdefault("warnings", []).append(NO_CONCEPT % CONCEPT_WHY[checks is not None])
    _stash_prepared(args, work, info, st, plan, files, has, results, tagged, out, keyed, concept)


NO_CONCEPT = "the round goes without its Under the hood explanation: %s"
CONCEPT_WHY = {
    False: "no checker has read it",
    True: "what its check found was not settled in the one revision",
}


def _concept_holds(folder, files, plan, known, explained):
    """After the one revision: is there an explanation that the lint finds nothing wrong with?"""
    if not explained.get("kept"):
        return False
    texts = dict(files, **concept_files(folder))
    found = concept_problems(texts, plan, known, spared=explained["broken"])
    return not any(p.startswith(CONCEPT_FILE) for p in found)


# ---- cmd_finish_prepare's steps

# How its stops begin, each followed by " in <folder>: <what>": `turn --prepare` tells them apart by
# these (the key headers and kits go back to the author, an evidence file to its checker), so a
# change of wording here is a change there too
STOP_HEADERS = "the key headers are not complete"
STOP_KITS = "the kits are not complete"
STOP_EVIDENCE = "the evidence check is not complete"
PUT_BACK = (
    "%d item(s), claim(s) or file(s) were changed in the revision where nothing came back: put back as they "
    "were"
)


def _stop_on_incomplete(folder, key_problems, lint, revised=False):
    """Stop, with nothing stashed, on key headers or kits that are not complete. After the revision the author
    may then have to change any item, and each that he changes is checked again (round_items.py)."""
    if not (key_problems or lint["blocking"]):
        return
    if revised:
        lift_hold(folder)
    note_sent_back(folder, {"key_header": len(key_problems), "kit": len(lint["blocking"])})
    stops = []
    if key_problems:
        stops.append("%s in %s: %s" % (STOP_HEADERS, folder, "; ".join(key_problems)))
    if lint["blocking"]:
        stops.append("%s in %s: %s" % (STOP_KITS, folder, "; ".join(lint["blocking"])))
    die(
        "%s. Nothing was stashed. Have them corrected in the files (references/standards.md, rule 9 for "
        "key headers, rule 8 for kits; `keys` runs this check alone), then run this command again"
        % ". Also, ".join(stops)
    )


def _evidence_counts(folder, files, out):
    """The evidence files' counts (keys contradicted; claims checked and not verified), added to
    `out`; stops, with nothing stashed, on a file missing, empty or without its count lines.
    Returns (keys contradicted in all, {evidence file: its counts of claims})."""
    per_file, checked, problems = {}, {}, []
    for sealed, evidence in EVIDENCE_FOR.items():
        if sealed not in files:
            continue
        path = os.path.join(folder, evidence)
        if evidence not in files:
            problems.append("%s is %s" % (evidence, "empty" if os.path.exists(path) else "missing"))
            continue
        n, counts = contradicted_keys(files[evidence]), checked_counts(files[evidence])
        if counts is None:
            problems.append(
                "%s has no readable `Checked: <date>, <n> claims, <n> not verified` line" % evidence
            )
        if n is None:
            problems.append("%s has no `Keys contradicted: <n>` line" % evidence)
        if n is not None and counts is not None:
            per_file[evidence], checked[evidence] = n, counts
    if problems:
        die(
            "%s in %s: %s. Nothing was stashed. Run the checker for it "
            "again (references/evidence_check.md), or pass --no-evidence if no checker is run in this session"
            % (STOP_EVIDENCE, folder, "; ".join(problems))
        )
    total = sum(per_file.values())
    steps = {name: ladder_steps(files[name]) for name in checked}
    steps_total = {}
    for counts in steps.values():
        for step, n in counts.items():
            steps_total[step] = steps_total.get(step, 0) + n
    out.update(
        {
            "evidence": per_file,
            "contradicted": total,
            "not_verified": checked,
            "not_verified_total": sum(c["not_verified"] for c in checked.values()),
            "claims_total": sum(c["claims"] for c in checked.values()),
            "steps": steps,
            "steps_total": steps_total,
        }
    )
    return total, checked


def _checks_counts(checks, files, out):
    """Claims first (issue #404): the counts of the three checks, as `checks_compose` read them,
    added to `out` (`evidence`, `contradicted` and `checks`); no claim goes back to a checker.
    Returns (keys contradicted in all, {}: nothing for the evidence checker's retry)."""
    per_file = {k: v for k, v in checks["contradicted"].items() if k in files}
    total = sum(per_file.values())
    out.update(
        {
            "evidence": per_file,
            "contradicted": total,
            "checks": {
                "claims": checks["claims"],
                "bank": checks["bank"],
                "bank_claims": checks["bank_claims"],
                "findings": checks["findings"],
                "keys_not_signed": checks["keys_not_signed"],
                "narrowed": checks["narrowed"],
                "cut": checks["cut"],
            },
        }
    )
    if checks["made_optional"]:  # actions of the rubrics that were not to stand (#939, #940)
        out["checks"]["made_optional"] = checks["made_optional"]
    if checks.get("unknown_kinds"):  # #584 review: never a silent drop
        out["checks"]["unknown_kinds"] = checks["unknown_kinds"]
    return total, {}


def _checks_warnings(args, checks):
    """Claims first: what the examiner is shown in the draft, as counts (never which)."""
    out = []
    if checks["keys_not_signed"]:
        out.append(
            "%d key(s) rest on a claim not yet signed (a dose, threshold or figure, or tier 3) or not "
            "read as it now stands: kept, "
            "marked for the examiner as expert opinion, not yet signed; their cards are not "
            "released" % checks["keys_not_signed"]
        )
    if checks["narrowed"] or checks["cut"]:
        out.append(
            "settled without the author: %d teaching sentence(s) narrowed to their claims, %d "
            "teaching sentence(s) taken out of the kits; the draft tells the examiner which, to read "
            "each block again" % (checks["narrowed"], checks["cut"])
        )
    if checks["made_optional"]:
        out.append(
            "%d action(s) of the rubrics made optional, as the check did not bear out that they should be done in "
            "that patient: they cost no mark, and their teaching is out of the kits "
            "(references/standards_rubric_claims.md)" % checks["made_optional"]
        )
    unknown = checks.get("unknown_kinds") or {}
    if unknown:
        out.append(
            "the item check wrote %d finding(s) of a kind the engine does not know (%s): shown to "
            "the examiner, never sent back; item_check.md lists the kinds"
            % (sum(unknown.values()), ", ".join(sorted(unknown)))
        )
    shown = checks["shown"]
    if shown and (args.revised or not checks["send_back"]):
        out.append(
            "%s%d finding(s) of the claims check, the item check and the solver: shown to the "
            "examiner in the draft"
            % (
                "accepted after one revision, still found at the re-check: "
                if args.revised
                else "",
                shown,
            )
        )
    return out


def _tag_check_counts(folder, plan, out):
    """The guideline tags checked with the round (issue #90): counted now, filed when the round is
    stashed; a review sweep (review_checks_<n>.md) is never waited for: `tag-checks --results`
    files it afterwards. Returns (the results by tag, their counts or None, the items' tags no longer in
    force: {tag: its result, None when named twice}), the counts also in `out`."""
    asked = plan.get("tag_checks") or {}
    results, tagged, moved = {}, None, {}
    if asked.get("lists"):
        results, bad, missing, twice = read_tag_results_twice(round_tag_results(folder, asked))
        # an item's tag named twice is not known to be current: back once, as a change (#629)
        moved = {
            t: results.get(t)
            for t in asked.get("items") or []
            if t in twice or (results.get(t) or {}).get("status") in ("changed", "superseded")
        }
        filed = [downgrade_not_read(r)[0] for r in results.values()]  # as they are filed (#639)
        tagged = {
            "asked": asked.get("count") or 0,
            "answered": len(results),
            "unreadable": bad,
            "by_status": {s: sum(1 for r in filed if r["status"] == s) for s in GUIDELINE_STATUSES},
            # `current` lines filed `uncertain`: no page read (#579), as `tag-checks --results`
            "not_read": sorted(t for t, r in results.items() if tag_not_read(r)),
            "items_changed": len(moved),
        }
        if twice:  # not filed, so due again at the next preparation (#629)
            tagged["named_twice"] = twice
        if missing:
            tagged["results_missing"] = (
                "%d of %d: those tags come due again at the next preparation"
                % (
                    missing,
                    len(asked["lists"]),
                )
            )
        out["tag_checks"] = tagged
    return results, tagged, moved


def _card_checks(files, plan, out, signed_only=False):
    """The cards' source check (issue #103): the checker's verdict on every card of its part, or
    the card is never released; a verdict missing, out of form or given up too soon sends it back
    once. Returns {evidence file: its counts of cards}, also in `out` when there are any."""
    carded = {}
    kit_cards = {}
    for c in round_cards(files, caps=plan.get("card_caps"))[0]:
        kit_cards.setdefault(c["kit"], []).append(c)
    for sealed, kit in KIT_FOR.items():
        if kit_cards.get(kit) and EVIDENCE_FOR[sealed] in files:
            carded[EVIDENCE_FOR[sealed]] = card_checks(
                kit_cards[kit], files[EVIDENCE_FOR[sealed]], signed_only
            )
    if carded:
        out["cards"] = carded
    return carded


def _sent_back(args, folder, out, lint, total, tagged, flagged, carded, checks=None):
    """What goes back once, with the lint's summary (its details written to lint.md): to the
    author (`out["revise"]`), and to the checkers (the evidence files whose checker runs again,
    returned and, when checkers ran, in `out["recheck"]`). Claims first (`checks`): what mending.py
    says is the author's goes to him once; nothing goes back to a checker."""
    recard = [name for name, counts in carded.items() if cards_need_recheck(counts)]
    # the figures under the Figures sections' finding lines are the checker's (ADR 0016): one retry, then
    # whatever is still found is a warning; the finding lines themselves (the author's) only warn
    refigure = [
        EVIDENCE_FOR[sealed]
        for sealed, kit in KIT_FOR.items()
        if any(r["by"] == "checker" and r["file"] == kit for r in lint["figures"])
    ]
    out["lint"] = lint_summary(lint, write_lint_details(folder, lint))
    out["revise"] = (
        bool(
            total
            or any(r["rule"] != 8 for r in lint["review"])
            or (tagged or {}).get("items_changed")
            or (checks or {}).get("send_back")
        )
        and not args.revised
    )
    recheck = (
        []
        if args.revised or checks is not None
        else [n for n in EVIDENCE_FOR.values() if n in flagged or n in refigure or n in recard]
    )
    if not args.no_evidence:
        out["recheck"] = recheck
    return recheck


# by rule, or by its check where a rule has two
LINT_KINDS = {
    3: "unit",
    5: "abbreviation",
    6: "time_anchor",
    13: "known_fact",
    "judgement": "judgement_card",
}


def _sent_back_kinds(out, recheck, lint, total, tagged, checked, flagged, carded, checks):
    """What `_sent_back` sent the round back for, as counts per kind (#921; SENT_BACK_KINDS): only
    the kinds that send back, never which item or sentence. {} when it did not go back."""
    kinds = {}

    def add(kind, n):
        if n:
            kinds[kind] = kinds.get(kind, 0) + int(n)

    if out["revise"]:
        for r in lint["review"]:
            add(
                LINT_KINDS.get(r.get("check") or r["rule"]), r["rule"] in LINT_KINDS
            )  # never rule 8
        add("guideline_tag", (tagged or {}).get("items_changed"))
        if checks is None:  # claims first, a key is contradicted by a changed claim, counted below
            add("key_contradicted", total)
        else:
            for kind, n in checks["back"].items():
                add(kind, n)
    for name in recheck:
        if name in flagged:
            add("claim_not_verified", claims_to_recheck(checked[name]))
        if name in carded:
            add("card", cards_to_recheck(carded[name]))
        kit = next(KIT_FOR[s] for s, e in EVIDENCE_FOR.items() if e == name)
        add("figure", sum(1 for r in lint["figures"] if r["by"] == "checker" and r["file"] == kit))
    return kinds


def named_twice_line(tags):
    """The warning for tags the tag checkers named on more than one line (#629): ids only."""
    return (
        "tag results: %d tag(s) named on more than one line, not filed (due again at the next "
        "preparation; an item citing one goes back once): %s" % (len(tags), ", ".join(tags))
    )


def _finish_warnings(args, out, warnings, lint, checked, flagged, carded, recheck):
    """The warnings: what was accepted after the one revision or retry (`out["revised"]`), the
    cards that will not be released, the figures and the lint's notes."""
    figure_lines = [line for line in lint_lines(lint) if "Figures section" in line]
    if args.revised:
        out["revised"] = True
        warnings = warnings + [
            "accepted after one revision: %s" % line
            for line in lint_lines(lint)
            if line not in figure_lines
        ]
        warnings = warnings + [
            "accepted after one retry: %s (references/checker_rules.md §2); state these "
            "claims qualitatively or leave them out" % not_verified_line(name, checked[name])
            for name in flagged
        ]
    # never a block (ADR 0016): listed as warnings, but for the checker's part while it is sent back
    retrying = bool(recheck) and not args.revised
    if not retrying:  # the cards that will not be released: counts only, never which
        warnings = warnings + [
            cards_line(name, counts)
            for name, counts in carded.items()
            if counts["verified"] < counts["cards"]
        ]
    warnings = warnings + [
        "figures: %s" % line
        for line in figure_lines
        if not (retrying and "verified figure" in line)
    ]
    return warnings + lint["notes"]


def _send_back_steps(out, recheck, flagged, claims_first=False):
    """What to do before the command is run again with --revised."""
    if claims_first:  # issue #404: the evidence files hold the three checks' findings
        return [
            "start the author once more with Parts `revise` on this folder (it reads there which items "
            "came back and for what, send_back.md, and mends those alone) and wait for it"
        ]
    steps = []
    if recheck:
        steps.append(
            "start the checker once more for %s (same prompt; it finds its own file and retries "
            "only what is not verified, the cards without a verdict or dropped for a source not "
            "reached, and the figures not in form, "
            "references/checker_rules.md §2, evidence_figures.md, evidence_check.md §8) and wait for it"
            % " and ".join(recheck)
        )
    if out["revise"] or flagged:
        steps.append(
            "start the author once more with Parts `revise` on this folder (it reads the evidence "
            "files, the tag results (tag_results_<n>.md) and lint.md there) and wait for it"
        )
    return steps


def _stash_prepared(args, work, info, st, plan, files, has, results, tagged, out, keyed, concept):
    """File the tag results with the round and stash it as data/prepared.json, through the
    publish set. `concept`: its Under the hood explanation (concept_ready), or None."""
    doc = None
    if results:
        doc, how = load_guidelines(work, info, st)
        if doc is None:
            tagged["filed"], tagged["not_filed"] = 0, NOT_READ
        else:
            file_tag_results(st, doc, results, today_from(args), effective_guidelines(st, doc))
            tagged["filed"] = len(results)
    # the cards citing a guideline the records now say moved on are suspended (#108)
    listed = deck_suspensions(st)
    suspended = suspend_for_records(work, info, st, doc)
    if suspended and (suspended["suspended"] or suspended["lifted"]):
        out["cards_suspended"] = suspended
    # the rewrites and the answers to the learner's suggestions go to the deck now (`--deck`), not
    # when the round is played; without --deck (or unchecked) they wait for its save, as before
    deck = deck_input(getattr(args, "deck", None))
    sent = None
    if deck is not None and not args.no_evidence and store_kind(info) == "page":
        sent = send_rewrites_at_prepare(work, info, st, plan, files, deck, today_from(args))
        if sent is not None:
            out["deck"] = sent

    claims_out = plan.get("claims_first") is True and not args.no_evidence
    secret = noted = None
    if claims_out:  # the learner's claims secret, kept in the ledger from now on (issue #422)
        secret = claims_secret(st, info)
        if st.get("claims_secret") != secret:
            st["claims_secret"] = secret
        else:
            secret = None  # already in the ledger: no write for it
        noted = note_figure_forms(  # what this round's readers read of its figures (#840)
            st,
            st.get("next_id"),
            checks_forms(
                os.path.join(work, NEXT_DIR), helpers_on(st), forms_before(st, st.get("next_id"))
            ),
            today_from(args),
        )
    # the learner's own bank: what `claims --fetched` merged into it, or bank_repo.py did (ADR 0044)
    banked = bank_publish(work, info, st, today_from(args))
    old = info.pop(
        DISPUTES_JOB, None
    )  # before the signatures: a later one settles a dispute (#905)
    banked = disputes_leave(work, info, st, SKILL_VERSION, old) or banked
    banked = signatures_leave(work, info, st, SKILL_VERSION) or banked  # #841
    found = info.pop(IN_USE_JOB, None) or {}
    banked = signing_settled(st, found.get("ids") or []) or banked  # #842
    if found.get("again"):
        signing_again(st, found["again"])
        banked = True
    if found.get("lost"):
        signing_lost(st)
        banked = True
    if bank_large_say(info, st):
        out["bank_large"] = bank_large_say(info, st)
    # the waiting cards whose claims `claims --fetched` found signed: the next save releases them
    marked, settled = _cards_signed(work, info, st, today_from(args)) if claims_out else (0, 0)
    # what the checker read of earlier rounds' cards on a figure (#773): the next save releases them
    twice = take_card_readings(
        os.path.join(work, NEXT_DIR), st, st.get("next_id"), today_from(args)
    )
    if twice:
        out["cards_read_twice"] = twice
    if store_kind(info) == "page" and refresh_signing(
        work, st
    ):  # what is in doubt now is not in use
        banked = True
    if marked:
        out["cards_signed"] = marked
    if settled:  # cards that may go, or went, into the owner's deck marked UNSIGNED (#756)
        out["cards_settled"] = settled

    def stashed(out, _):
        carry = own = None
        if claims_out:  # before the prepared round is replaced: it may carry earlier claims
            out["claims_out"], carry, own = _write_claims_out(
                work, info, st, today_from(args), keyed
            )
        # nothing is submitted here (issue #498): the round is sealed until it is answered, so its
        # own claims travel inside it and `save` writes the submission (round_submission)
        packed = prepared_doc(st, plan, files, has, carry, own, concept)
        publish_json(work, PREPARED_PATH, packed)
        out.update({"gen": content_gen(st), "has": has, "stashed": True})
        return out

    # the guideline records filed with the round: a write that cannot alter it (the claims
    # secret, made now, likewise)
    moved = deck_suspensions(st) != listed  # a deleted card too, which the counts leave out
    # the concepts given since, into the store's file of them (#931)
    had = concepts_to_keep(work, info, st, today_from(args)) if concept_expected(plan) else []
    taken = take_network(work, info, st, today_from(args), "prepare")  # the fetches (#670)
    commit(
        work,
        info,
        out,
        st,
        today_from(args),
        None
        if doc is None
        and not moved
        and sent is None
        and secret is None
        and taken is None
        and not marked
        and not settled
        and not twice
        and not noted
        and not banked
        and not had
        else NEUTRAL,
        guidelines=doc,
        files=had,
        then=stashed,
    )


def _cards_signed(work, info, st, today):
    """#711: mark the waiting cards that `claims --fetched` found signed (W/next's
    CARDS_SIGNED_FILE, data: only its fact keys are read), and settle those that may go, or went,
    into the owner's deck marked UNSIGNED (#756); returns how many were marked and settled now."""
    folder = os.path.join(work, NEXT_DIR)
    if CARDS_SIGNED_FILE not in (info.get(ENGINE_FILES) or {}) or engine_file_changed(
        info, folder, CARDS_SIGNED_FILE
    ):
        return 0, 0  # not the engine's own words: nothing is signed by it; the next one judges
    path = os.path.join(folder, CARDS_SIGNED_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        facts = doc.get("facts")
    except (OSError, ValueError, AttributeError):
        return 0, 0
    if not isinstance(facts, list):
        return 0, 0
    marked = mark_signed_cards(st, [f for f in facts if isinstance(f, str)], today, doc)
    later = settle_signed_later(st, doc, today)
    return marked, settle_unsigned_cards(st, doc, today) + later


def carried_claims(work, info, sid):
    """{"claims": text, "readings": text} that the store's prepared round (data/prepared.json, or
    the empty one that replaced it) carries for the round `sid` (issue #522): the claims and
    readings an earlier preparation of the same round id wrote out. The session reads that file
    at every start; it never reads data/claims/. Empty texts when there are none."""
    none = {"claims": "", "readings": ""}
    path = store_file(work, info, PREPARED_PATH)
    try:
        with open(path, encoding="utf-8") as fh:
            carry = unpack(json.load(fh)["claims"])
    except (TypeError, KeyError, ValueError, OSError, zlib.error):
        return none  # none carried, or not in form: nothing to keep
    if not isinstance(carry, dict) or carry.get("round") != sid:
        return none
    return {k: carry[k] if isinstance(carry.get(k), str) else "" for k in none}


def _kept_lines(work, info, rel, carried, read, key, new):
    """The earlier lines of a claims or readings file to keep: the file's own (the publish set's,
    or the store copy's when the session brought it), then those the prepared round carries, each
    `key` once, none that the new lines write again."""
    path = store_file(work, info, rel)
    seen, kept = {x[key] for x in new}, []
    for line in read(read_text(path) if path else "")[0] + read(carried)[0]:
        if line.get(key) not in seen:
            seen.add(line.get(key))
            kept.append(line)
    return kept


def _write_claims_out(work, info, st, today, keyed=None):
    """Claims first (issue #405): the round's claims the claims checker confirmed, written out
    with standing checked into the publish set (claims_path, with the round's id), for a later
    step to submit to the claims bank; nothing is sent. Beside it (issue #422), the round's
    readings of the bank claims it read again (readings_path; checks_readings).

    The round prepared again under the same id (`--replace`, or a prepared round set aside and
    prepared anew; issue #522): the earlier preparation's claims and readings are kept, a claim of
    the same id or a reading of the same claim written anew (the bank keeps one reading of a claim
    a round). They come from the files when this job has them, else from the copy the store's
    prepared round carries (carried_claims), which is how they reach a preparation at all: no step
    reads data/claims/. Returns (counts and the store paths only; the carry: every line written,
    for prepared_doc to pack beside the round; and this preparation's own lines by part,
    `{"v": 1, "parts": {sealed file: {"claims": [...], "readings": [...]}}}`, none of them kept
    from an earlier preparation, for prepared_doc to pack inside the round: issue #498)."""
    folder = os.path.join(work, NEXT_DIR)
    sid = st.get("next_id")
    rnd = claims_round(claims_secret(st, info), sid)
    carried = carried_claims(work, info, sid)
    of_claims, of_readings = {}, {}
    claims, counts = checks_submission(folder, today, rnd=rnd, parts=of_claims)
    rel = claims_path(sid)
    kept = _kept_lines(
        work,
        info,
        rel,
        carried["claims"],
        lambda t: read_bank_file(t, submission=True),
        "id",
        claims,
    )
    out = dict(counts, file=None, kept=len(kept))
    carry = {"round": sid, "claims": "", "readings": ""}
    if kept or claims:
        carry["claims"] = "".join(claim_line(c) + "\n" for c in kept + claims)
        publish_text(work, rel, carry["claims"])
        out["file"] = rel
    forms = forms_before(st, sid)
    readings, read = checks_readings(
        folder, today, rnd, parts=of_readings, helpers=helpers_on(st), forms=forms
    )
    rel = readings_path(sid)
    kept = _kept_lines(work, info, rel, carried["readings"], read_readings_file, "claim", readings)
    read.update(file=None, kept=len(kept))
    if kept or readings:
        carry["readings"] = "".join(claim_reading_line(r) + "\n" for r in kept + readings)
        publish_text(work, rel, carry["readings"])
        read["file"] = rel
    out["readings"] = read
    own = {"v": 1, "parts": {}}
    bank = checks_bank_claims(folder)
    for sealed in CHECKED_FILES:
        part = {
            "claims": [c for c in claims if c["id"] in of_claims.get(sealed, ())],
            "readings": [r for r in readings if r["claim"] in of_readings.get(sealed, ())],
        }
        # the bank claims the part cites, by id with their points: a live finding or a dispute
        # at the session names one by id, and the close files it on its point (#713, #719)
        held = {
            cid: bank[cid]["point"]
            for cid in sorted(
                set(checks_cited(folder, sealed)) | set(checks_listed(folder, sealed))
            )
            if cid in bank
            and isinstance(bank[cid].get("point"), str)
            and bank[cid].get("round") != rnd
        }
        if held:
            part["held"] = held
            # and what each said, by its digest (#906): the part's readings, and a live finding on one,
            # are of those words. Never in the reading's own line: an older engine that saves the
            # round, or merges its document, would leave the whole line out and call it done
            part["held_words"] = {cid: claim_exact(bank[cid]) for cid in held}
        # those the checker read differently, whether or not its words made a reading: a search
        # while grading gives none of them (claims_search.py)
        doubted = checks_read_differently(folder, sealed, bank)
        if doubted:
            part["doubted"] = doubted
        # the ids the part's keys cite its own new claims by, as the bank will know them; and the
        # figures nobody has signed that a key may rest on, two readings agreeing on each (#842)
        ids = {
            c["id"]: checks_claim_id(c)
            for c in checks_new_claims(folder, sealed)
            if c.get("origin") == "round" and checks_claim_id(c) in of_claims.get(sealed, ())
        }
        if ids:
            part["ids"] = ids
        if (keyed or {}).get(sealed):
            part["figures"] = keyed[sealed]
        side = side_searches(folder, sealed)  # sealed until the save (issue #803)
        if side:
            part[SIDE_KEY] = side
        if part["claims"] or part["readings"] or held or doubted or side:
            own["parts"][sealed] = part
    return (
        out,
        carry if carry["claims"] or carry["readings"] else None,
        own if own["parts"] else None,
    )


# ---- what the round adds to the learner's claims bank, written at the save (issue #498, ADR 0044)
#
# Blinding decides when and from what. A round's claims name its topics and keyed facts, so nothing
# is written or named before the round's answers are in: `finish-prepare` packs the preparation's own
# claims and readings, by part, inside the prepared round (prepared_doc's `own`); `start` puts them
# in the work folder with the round's other files, tied to the plan by the prepared round's key
# (take_prepared); `save` makes the round's document from that file alone (round_submission). It never
# reads the store's prepared round, the publish set or next/, which may by then hold another
# round under the same round id (the next id moves on only with the save; `--replace`), and it
# takes a part's lines only when that part is in the round as recorded, so a case set aside keeps
# its claims sealed. A round written at the session, or prepared by an engine before this one,
# carries no such file and submits nothing.


SUBMISSION_SUMMED = ("round", "created", "claims", "readings", "engine")
SUBMISSION_SUMMED_IF_HELD = ("findings", "disputed")


def submission_checksum(doc):
    """What the shared bank's inbox had each document sum to (#498). Nothing here writes it any more
    (#839). It stays while the owner's bank holds its merge: that bank's own check sets the two against
    each other before every push, and refuses the push when this is gone (its
    tests/test_parity.py). It goes once the check there no longer asks for it."""
    body = {k: doc.get(k) for k in SUBMISSION_SUMMED}
    body["claims"], body["readings"] = body["claims"] or [], body["readings"] or []
    for k in SUBMISSION_SUMMED_IF_HELD:  # summed only when held: older documents keep their sum
        if k in doc:
            body[k] = doc[k]
    text = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("ascii")).hexdigest()


def round_claims(work):
    """The claims the round in the work folder carries (ROUND_CLAIMS_FILE's `parts`), when they
    are the plan's: brought by the `start` that took this plan from a prepared round, whose key
    both hold. None otherwise."""
    try:
        held = load_json(os.path.join(work, ROUND_CLAIMS_FILE))
        taken = load_json(os.path.join(work, PLAN_FILE)).get("prepared") or {}
    except (CmeError, OSError, AttributeError):
        return None
    if not isinstance(held, dict) or held.get("v") != 1 or not isinstance(held.get("parts"), dict):
        return None
    key = taken.get("claims")
    if taken.get("used") is not True or not (
        isinstance(key, str) and key and key == held.get("key")
    ):
        return None
    return held["parts"]


def drop_round_claims(work):
    """A round begins: nothing of an earlier round's claims, submission or explanation stays in the folder."""
    for name in (
        ROUND_CLAIMS_FILE,
        CLAIMS_SUBMISSION_FILE,
        LIVE_FINDINGS_FILE,
        CLAIMS_SEARCHES_FILE,
        CONCEPT_READY,
    ):
        path = os.path.join(work, name)
        if os.path.isfile(path):
            os.remove(path)


SUBMISSION_PARTS = {"mcq": SEALED_FILES[0], "focused": SEALED_FILES[0], "case": SEALED_FILES[1]}


def _graded_parts(rnd):
    """The sealed files of the parts that the round as recorded has an item of."""
    return {
        SUBMISSION_PARTS.get(it.get("type"))
        for it in rnd.get("items") or []
        if isinstance(it, dict)
    }


def round_claims_used(work, rnd):
    """The session document's `claims_used` (claims_used.py), None with nothing to say."""
    return claims_used(round_claims(work), _graded_parts(rnd), live_claims(work))


def round_submission(work, st, rnd, created, warnings=None):
    """What the round just saved adds to the learner's claims bank, claims first (#498, ADR 0044):
    `{id, round, created, claims, readings, engine}`, which the caller leaves in the store
    (bank_own.bank_leave); None with nothing to add. `rnd`: the round as recorded; only the parts
    with an item in it are taken. `created`: the round's first save, so that a save run again makes
    the same document. `round` is the lines' round (the round's anonymous hash), else null. Lines a
    damaged file holds (no key, not an object, a part that is not an object) are left out, and
    `warnings` gets their count only, never a line (#612)."""
    path = os.path.join(work, CLAIMS_SUBMISSION_FILE)
    if os.path.isfile(path):
        os.remove(path)
    parts = round_claims(work) if own_bank(st) else None
    if not parts:
        return None
    graded = _graded_parts(rnd)
    if concept_given(work, st, rnd):  # the explanation's claims go with it
        graded.add(CONCEPT_FILE)
    claims, readings, words = [], [], {}
    left_out = {"parts": 0, "claims": 0, "readings": 0}
    for sealed in CHECKED_FILES:  # a part not in the record keeps its lines sealed
        part = parts.get(sealed) if sealed in graded else None
        if part is not None and not isinstance(part, dict):
            left_out["parts"] += 1
        if not isinstance(part, dict):
            continue
        for kind, key, into in (("claims", "id", claims), ("readings", "claim", readings)):
            for line in part.get(kind) or []:
                # a line without its key is left out: only a damaged file holds one (#612)
                if not (isinstance(line, dict) and isinstance(line.get(key), str)):
                    left_out[kind] += 1
                elif line[key] not in [x[key] for x in into]:
                    into.append(line)
                    if kind == "readings":
                        words.update(_read_words(part, line[key]))
    if any(left_out.values()) and warnings is not None:
        warnings.append(
            "left out of what goes to the claims bank, from a damaged %s: %d part(s) not an object, "
            "%d claim line(s) without an id, %d reading line(s) without a claim"
            % (ROUND_CLAIMS_FILE, left_out["parts"], left_out["claims"], left_out["readings"])
        )
    if not (claims or readings):
        return None
    rounds = {x.get("round") for x in readings + claims if isinstance(x.get("round"), str)}
    doc = {
        "round": rounds.pop() if len(rounds) == 1 else None,
        "created": created,
        "claims": claims,
        "readings": readings,
        "engine": SKILL_VERSION,
    }
    if words:
        doc[BANK_OUT_WORDS] = words
    return dict(doc, id=_submission_id(doc))


def _read_words(part, cid):
    """{cid: the digest of what bank claim `cid` said as the round held it}, by a part's
    `held_words`; {} for a round prepared before #906, or a damaged one."""
    words = part.get("held_words") if isinstance(part, dict) else None
    digest = words.get(cid) if isinstance(words, dict) else None
    return {cid: digest} if claim_digest_ok(digest) else {}


def _submission_id(doc):
    return "%s-%s" % (
        (doc["round"] or hashlib.sha256(json.dumps(doc["claims"]).encode()).hexdigest())[:16],
        re.sub(r"[^0-9TZ]", "", doc["created"]),
    )


# ---- the close's submission: live findings and disputed claims (issues #713, #719)
#
# What the examiner read on a page while grading, beyond the evidence file, and what a dispute
# put in doubt, reach the bank in a document of their own, written at the close: the findings are
# written after the feedback has gone out (outside the learner's wait, LIVE_FINDINGS_FILE), and a
# dispute's outcome is known only with the reflection's `grade_changes`. The owner's rules
# (#713, 2026-12-21): only a fact from a page the examiner actually read goes in (`read` true); a
# finding on a bank claim this round held is a reading of that claim (agree, or disagree with
# what was read as `says`), not a new claim; every other finding is a candidate with an `exm-`
# id, which the bank keeps apart until its weekly task has read it against its page; no cap. A
# dispute settled learner_right or both_defensible on a point that rests on a bank claim lists
# the claim as `disputed` (#719 part 3) when the claim was at fault (#942; a demand at fault makes a link:
# claims_disputes.py): its id and the outcome, never a word of the debate. So does
# one on a claim that this round wrote (#905): the examiner names it by the author's id (qc2), the
# bank gets it by its own (checks_claim_id), under which the save's document brought the claim. A
# reflection given in a later conversation files its disputes too, and those alone: which claims the
# round held it reads from the session document (claims_held). What
# prompted a finding (`prompted`, the learner's answer) stays in the work folder: nothing of a
# learner leaves it.


def claim_names(parts):
    """{name: (id in the bank, point)} of the claims a round held, `parts` as round_claims gives them:
    the bank's by their ids, those the round wrote itself by the author's (qc2) and by the bank's."""
    out = {}
    for part in (parts or {}).values():
        if not isinstance(part, dict):
            continue
        held = part.get("held") if isinstance(part.get("held"), dict) else {}
        mine = {
            c["id"]: c.get("point")
            for c in part.get("claims") or []
            if isinstance(c, dict) and isinstance(c.get("id"), str)
        }
        points = {k: v for k, v in dict(mine, **held).items() if isinstance(v, str)}
        out.update({cid: (cid, point) for cid, point in points.items()})
        ids = part.get("ids") if isinstance(part.get("ids"), dict) else {}
        out.update({name: (cid, points[cid]) for name, cid in ids.items() if cid in points})
    return out


def claims_held(work, rnd):
    """The session document's `claims_held` (#905), {} with nothing to say: {name: {"claim": "<id in the
    bank>@<point>", "items": the keys (Q2, case) whose prepared text cites it, "cards": the facts of the
    cards that do}} of the claims behind the parts in the record, so that a reflection given in a later
    conversation, which has none of the round's files, can still say what a dispute rests on. Ids alone:
    no claim's words, and nothing of a part that is still sealed."""
    parts, graded, out = round_claims(work) or {}, _graded_parts(rnd), {}
    for sealed in SEALED_FILES:
        names = claim_names({sealed: parts.get(sealed)}) if sealed in graded else {}
        for name, where in (checks_cited(work, sealed) if names else {}).items():
            if name not in names:
                continue
            row = out.setdefault(name, {"claim": "%s@%s" % names[name], "items": [], "cards": []})
            for block in where:
                item = re.match(r"(Q\d+|case)\b", block)
                if block.startswith("card "):
                    row["cards"].append(block[len("card ") :])
                elif item and item.group(1) not in row["items"]:
                    row["items"].append(item.group(1))
    return out


def names_held(doc):
    """claim_names of a session document's `claims_held`."""
    out, held = {}, doc.get("claims_held")
    for name, row in (held if isinstance(held, dict) else {}).items():
        cid, _, point = str(row.get("claim") if isinstance(row, dict) else "").partition("@")
        if cid and point:
            out[name] = out[cid] = (cid, point)
    return out


def claims_lost(refl, names):
    """[(id in the bank, point, outcome)] of the disputes in the reflection that the learner won, or that
    left both views standing, with the claim at fault: the claim each rests on, by `names` (claim_names).
    One that the round did not hold is given as it was named, without a point. Where the demand was at fault, or the
    marking alone, the claim stays as it is (#942)."""
    out = []
    for g in (refl or {}).get("grade_changes") or []:
        if not dispute_won(g) or dispute_fault(g) not in (None, "claim"):
            continue
        if g.get("claim"):  # else it rests on no claim
            known = names.get(g["claim"]) if isinstance(g["claim"], str) else None
            out.append((known or (g["claim"], None)) + (g["outcome"],))
    return out


def _finding_id(point, statement, url):
    key = "\n".join(str(x) for x in (point, statement, url))
    return CLAIM_FINDING_PREFIX + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _finding_text(value):
    return " ".join(str(value or "").split())


def close_submission(work, st, info, sid, lost, created, today, warnings=None, late=False):
    """What the close adds to the learner's claims bank (the comment above): the live findings and the
    disputed claims (`lost`: claims_lost), as (the document with its `id`, how many were left out by
    why); None with nothing to add. `created`: the close's first time, so a close run again makes the
    same document. `late`: the round was saved in another conversation, so nothing else in this work
    folder is that round's."""
    if not own_bank(st):
        return None
    try:
        held = load_json(os.path.join(work, LIVE_FINDINGS_FILE))
    except (CmeError, OSError):
        held = None
    found = held.get("findings") if isinstance(held, dict) and not late else None
    found = found if isinstance(found, list) else []
    if not found and not lost:
        return None
    secret = claims_secret(st, info)
    if st.get("claims_secret") != secret:
        st["claims_secret"] = secret  # the round's name stays the same at every later close
    rnd = claims_round(secret, sid)
    date = iso(today)
    points = checks_bank_points()
    bank, said = {}, {}  # the bank claims this round cited, by id: their points, and their words
    for part in (round_claims(work) or {}).values():
        held = part.get("held") if isinstance(part, dict) else None
        if isinstance(held, dict):
            bank.update({k: {"point": v} for k, v in held.items() if isinstance(v, str)})
            for k in held:
                said.update(_read_words(part, k))
    try:  # what the save's submission sent already: its claims are this round's own
        saved = load_json(os.path.join(work, CLAIMS_SUBMISSION_FILE))
    except (CmeError, OSError):
        saved = None
    saved = saved if isinstance(saved, dict) else {}
    own = {c.get("id") for c in saved.get("claims") or [] if isinstance(c, dict)}
    read = {r.get("claim") for r in saved.get("readings") or [] if isinstance(r, dict)}
    left = dict.fromkeys(("not_read", "not_this_rounds", "read_already", "out_of_form"), 0)
    findings, readings, disputed = [], [], []
    for f in found:
        if not isinstance(f, dict) or f.get("read") is not True:
            left["not_read"] += 1  # a snippet, a refused fetch or the examiner's own knowledge
            continue
        statement = _finding_text(f.get("statement"))
        cid = f.get("claim")
        if cid:
            entry = bank.get(cid) if isinstance(cid, str) else None
            if entry is None or cid in own:
                left["not_this_rounds"] += 1  # no bank claim this round held, or its own
                continue
            if cid in read:
                left["read_already"] += 1  # a round reads a claim once
                continue
            reading = {
                "claim": cid,
                "point": entry.get("point"),
                "round": rnd,
                "date": date,
                "verdict": f.get("verdict"),
            }
            if reading["verdict"] == "disagree":
                reading["says"] = statement[:CLAIM_STATEMENT_MAX]
            if reading["verdict"] not in CLAIM_VERDICTS or claim_reading_problems(
                reading, points=points
            ):
                left["out_of_form"] += 1
                continue
            read.add(cid)
            readings.append(json.loads(claim_reading_line(reading)))
            continue
        finding = {
            "id": _finding_id(f.get("point"), statement, f.get("url")),
            "point": f.get("point"),
            "statement": statement,
            "kind": f.get("kind"),
            "tier": f.get("tier"),
            "source": f.get("source"),
            "url": f.get("url"),
            "locator": _finding_text(f.get("locator")),
            "date": date,
            "round": rnd,
        }
        if claim_finding_problems(finding, points=points):
            left["out_of_form"] += 1
            continue
        if finding["id"] not in [x["id"] for x in findings]:
            findings.append(finding)
    for cid, point, outcome in lost:
        if point is None:
            left["not_this_rounds"] += 1
            continue
        item = {
            "claim": cid,
            "point": point,
            "round": rnd,
            "date": date,
            "outcome": outcome,
        }
        if claim_disputed_problems(item, points=points):
            left["out_of_form"] += 1
        elif cid not in [x["claim"] for x in disputed]:
            disputed.append(item)
    if left["out_of_form"] and warnings is not None:
        warnings.append(
            "%d live finding(s) or disputed claim(s) left out of the close's submission: not "
            "in the bank's form (live_findings.md)" % left["out_of_form"]
        )
    if not (findings or readings or disputed):
        return None
    doc = {"round": rnd, "created": created, "claims": [], "readings": readings}
    if findings:
        doc["findings"] = findings
    if disputed:
        doc["disputed"] = disputed
    words = {r["claim"]: said[r["claim"]] for r in readings if r["claim"] in said}
    if words:
        doc[BANK_OUT_WORDS] = words
    doc["engine"] = SKILL_VERSION
    return dict(doc, id=_submission_id(doc)), {k: v for k, v in left.items() if v}


def cmd_present(args):
    """Print only the text the learner is to see (one present block) from the sealed files of
    the work folder, so the assistant can send it without opening the keys. `--block bank`
    prints the case's results bank (results, course, Stage 2 questions), which is all that is
    needed to send Stage 2."""
    files = list(args.files or [])
    if not files:
        if not args.work:
            die("present needs --work WORK_FOLDER")
        files = [p for p in (in_work(args.work, n) for n in SEALED_FILES) if p]
        if not files:
            die("no sealed files (%s) in the work folder %s" % (", ".join(SEALED_FILES), args.work))
    pres = blocks(files, BANK_RE if args.block == "bank" else PRESENT_RE)
    body = CARD_RE.sub("", pres.get(args.block) or "").strip()  # a card is never shown (rule 13)
    if CARD_OPEN_RE.search(body):
        die(
            "the %s block holds a card marker that is not a whole card: nothing was printed. Cards go "
            "in the kit, under '## Cards' (references/standards_cards.md, rule 13); run `cme.py keys`"
            % args.block
        )
    if not body:
        die("no <!-- present: %s --> block in %s" % (args.block, ", ".join(files)))
    # the first part of a round written now goes out as soon as it is printed: note when
    work = args.work or os.path.dirname(os.path.abspath(files[0]))
    if (
        os.path.isfile(os.path.join(work, TIMES_FILE))
        and read_times(work).get("first_block") == args.block
    ):
        stamp(work, "sent:" + args.block, args.at, once=True)
    sys.stdout.write(body.strip() + "\n")


def prepared_fits(path, st, today):
    """Is the prepared round in `path` still usable for this ledger with its normal mix?"""
    if not path:
        return False
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return False
    made = parse_date(doc.get("made")) if isinstance(doc, dict) else None
    return bool(
        prepared_payload(doc)
        and doc.get("gen") == content_gen(st)
        and doc.get("session_id") == st.get("next_id")
        and doc.get("counts") == plan_counts(st)
        and made
        and 0 <= (today - made).days <= PREPARED_MAX_AGE_DAYS
    )


def take_prepared(args, st, today, path, work, plan_path):
    """Use the round prepared at the last close (`path`, the store's data/prepared.json) if it
    still fits: same mix, nothing that changes a round written to the ledger since
    (content_gen), no one-off options, not too old, none of its topics tested today. Its plan
    goes to `plan_path`, its files into the work folder. When it was written for another mix
    than the ledger now asks for, `mix` in the answer is the mix it was written for."""

    def no(why, **more):
        return dict({"used": False, "why": why}, **more)

    if not path or not os.path.exists(path):
        return no("no prepared round")
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (ValueError, OSError):
        return no("unreadable")
    if not prepared_payload(doc):
        return no("no prepared round")
    if plan_options_given(args):
        return no("one-off options were given for this round")
    if doc.get("counts") != plan_counts(st):  # before the generation: the more telling reason
        return no("the round mix changed", mix=doc.get("counts") or {})
    if doc.get("gen") != content_gen(st) or doc.get("session_id") != st.get("next_id"):
        return no("the ledger changed since it was prepared")
    made = parse_date(doc.get("made"))
    if not made or (today - made).days > PREPARED_MAX_AGE_DAYS or made > today:
        return no("too old")
    try:
        inner = unpack(prepared_payload(doc))
        plan = inner["plan"]
        files = inner.get("files") or {"sealed_questions.md": inner["sealed"]}
    except Exception:
        return no("unreadable")
    if (plan.get("counts") or {}) != plan_counts(
        st
    ):  # the plan itself, not only the label on the pack
        return no("the round mix changed", mix=plan.get("counts") or {})
    now, was = block_status(st) or {}, plan.get("block") or {}
    if (now.get("theme"), now.get("round")) != (was.get("theme"), was.get("round")):
        return no("it was not prepared for this round of the block")
    q_text = present_blocks(files.get("sealed_questions.md")).get("questions")
    c_text = present_blocks(files.get("sealed_case.md")).get("case")
    if (
        plan.get("item_order") == "case_first" and c_text
    ):  # the case goes out first (requests.md §3)
        q_text = None
    first = q_text or c_text
    if not first:
        return no("unreadable")
    for it in plan.get("items") or []:
        t = st["topics"].get(it.get("topic") or "")
        if t and parse_date(t.get("last")) == today:
            return no("one of its topics was tested today")
    plan["date"] = iso(today)
    # settings that do not change the round may have changed since: the plan carries today's
    plan.update(show_coding=st["config"]["show_coding"], **speed_settings(st))
    plan["prepared"] = dict(plan.get("prepared") or {}, used=True)
    plan["prepared"].pop("claims", None)
    key = hashlib.sha256(prepared_payload(doc).encode("utf-8")).hexdigest()
    concept_take(work, plan, inner.get(CONCEPT_KEY), key)
    own = inner.get("claims")
    if isinstance(own, dict) and own.get("v") == 1 and isinstance(own.get("parts"), dict):
        # the round's own claims come with it (issue #498), tied to this plan by the key of the
        # prepared round they were packed in; nothing of them is printed, and nobody opens the
        # file before `save` writes the submission from it
        plan["prepared"]["claims"] = key
        save_json(dict(own, key=key), os.path.join(work, ROUND_CLAIMS_FILE))
    save_json(plan, plan_path)
    written = []
    for name in PREPARED_FILES:
        if files.get(name):
            with open(os.path.join(work, name), "w", encoding="utf-8") as fh:
                fh.write(files[name])
            written.append(name)
    items = plan.get("items") or []
    counts = plan.get("counts") or {}
    summary = {
        "ok": True,
        "out": plan_path,
        "items": len(items),
        "mcqs": counts.get("mcqs"),
        "focused": counts.get("focused"),
        "case": counts.get("case"),
        "case_format": plan.get("case_format"),
        "estimated_minutes": plan.get("estimated_minutes"),
        **({"estimate_rounds": plan["estimate_rounds"]} if plan.get("estimate_rounds") else {}),
        "item_order": plan.get("item_order"),
        "session_id": st.get("next_id"),
        "prepared": True,
    }
    return {
        "used": True,
        "made": doc.get("made"),
        "summary": summary,
        "ready": written,
        "present": first,
        "present_block": "questions" if q_text else "case",
    }
