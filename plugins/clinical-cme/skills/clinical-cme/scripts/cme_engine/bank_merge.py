# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a round adds to the learner's own claims bank, merged into its files (ADR 0044)."""

import hashlib
import json

from .claims_format import (
    BANK_LINKS,
    CLAIM_LINK_FIELDS,
    CLAIM_LINK_OPTIONAL,
    CLAIM_POINT_RE,
    CLAIM_PRIVATE,
    CLAIM_READING_DIGEST,
    CLAIMS_LIVE,
    bank_from_files,
    bank_path,
    bank_readings_path,
    bank_text_known,
    claim_digest_ok,
    claim_disputed_problems,
    claim_finding_problems,
    claim_line,
    claim_link_known,
    claim_link_line,
    claim_link_problems,
    claim_problems,
    claim_reading_known,
    claim_reading_line,
    claim_reading_problems,
    claim_same_as,
    claim_subtopic,
    claims_judged,
    claims_reduce,
    claims_same_fact,
    read_bank_file,
    read_readings_file,
)
from .signatures import (
    claims_signature_problem,
    signature_apply,
    signature_holds,
    signature_order,
    signature_taken,
)

# ---------------------------------------------------------------- what a round adds, merged into the bank
#
# A session never edits a bank's files: it writes one document (BANK_OUT_KIND: the claims it wrote
# and checked, its readings of the bank's claims, what the examiner read while grading and the
# claims a dispute put in doubt), and bank_merge puts it into the files, the same for a page and a
# repository. It is pure: the texts of the files in, the texts that changed out. Merging a document
# again adds nothing: a claim is known by its id, a reading by its claim and round, a finding by its
# id, a disputed claim by its claim and round. The standings follow claims_reduce, as everywhere.
#
# A bank file with a line that fails the format is never written from what could be read of it:
# BankFileRefused, nothing is changed, and the document waits. So does one that holds a list this
# engine does not know (a newer one wrote it). A line of the document itself that fails, or a
# reading of a claim the bank does not hold, is left out and counted: waiting would not mend it.

BANK_OUT_KIND = "claims_out"
BANK_OUT_SUMMED = ("id", "created", "round", "claims", "readings", "findings", "disputed", "engine")
BANK_OUT_LISTS = ("claims", "readings", "findings", "disputed")
# what the learner signed on their own page (#841): in a document, and in its sum, only when it holds any
BANK_OUT_SIGNATURES = "signatures"
# what each claim said when the round read it (#906): {claim id: its digest, claim_exact}, in a document,
# and in its sum, only when a reading has one. Beside the readings and not in their lines: an engine
# that does not know the field leaves the whole document waiting, where a line with a field it does not
# know would be left out, a reading that disagrees with it, and the document called done
BANK_OUT_WORDS = "read_words"
# the links that a dispute made, or that the bank's owner takes back (#942): in a document, and in its sum,
# only when it holds any, and then in one that holds nothing else (bank_own.links_leave). An engine from before
# them leaves that document waiting, and merges all that the round left beside it as it always did
BANK_OUT_LINKS = "links"
BANK_OUT_IF_HELD = (BANK_OUT_SIGNATURES, BANK_OUT_WORDS, BANK_OUT_LINKS)
BANK_OUT_FIELDS = ("kind", "checksum") + BANK_OUT_IF_HELD + BANK_OUT_SUMMED
BANK_REFUSED_SIGNATURES = (
    "refused_signatures"  # beside the counts: {entry id: {"why", "reason", "claim"}}
)
# the claim as it stands, for the view: the card it was signed on still says the old words
BANK_REFUSED_CLAIM = (
    "id",
    "point",
    "kind",
    "tier",
    "standing",
    "statement",
    "source",
    "locator",
    "url",
    "fulltext_url",
    "anchor",
)
BANK_SIGNATURE_WHY = {
    "changed": "the claim has changed since you signed it: look at it again",
    "doubt": "the claim was in doubt by then: settle it here",
    "other": "the claim cannot be changed so",
    "unknown": "your bank does not hold this claim",
}
BANK_FINDINGS = "candidates/findings.jsonl"
BANK_DISPUTED = "candidates/disputed.jsonl"
BANK_CANDIDATES = "candidates"  # as bank_part takes it: where a page bank keeps both


class BankFileRefused(ValueError):
    """A bank file, or a document, that cannot be merged as it stands. Its text names a file and
    a line, never what the line says."""


def bank_out_checksum(doc):
    body = {k: doc.get(k) for k in BANK_OUT_SUMMED}
    body.update({k: doc[k] for k in BANK_OUT_IF_HELD if k in doc})
    text = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("ascii")).hexdigest()


def bank_out_problem(doc):
    """Why `doc` is no document a round wrote for its bank, as it wrote it, or None."""
    if not isinstance(doc, dict) or doc.get("kind") != BANK_OUT_KIND:
        return "not a round's document for the bank"
    links = doc.get(BANK_OUT_LINKS, [])
    newer = [x for x in links if isinstance(x, dict)] if isinstance(links, list) else []
    known = set(CLAIM_LINK_FIELDS + CLAIM_LINK_OPTIONAL)
    if set(doc) - set(BANK_OUT_FIELDS) or any(set(x) - known for x in newer):
        return "it holds what this version does not know: update the plugin"
    if (
        not isinstance(doc.get("id"), str)
        or not all(isinstance(doc.get(k), list) for k in BANK_OUT_LISTS)
        or not isinstance(doc.get(BANK_OUT_SIGNATURES, []), list)
        or not isinstance(links, list)
        or not isinstance(doc.get(BANK_OUT_WORDS, {}), dict)
        or not all(map(claim_digest_ok, doc.get(BANK_OUT_WORDS, {}).values()))
    ):
        return "not in form"
    if doc.get("checksum") != bank_out_checksum(doc):
        return "changed since it was written"
    return None


def bank_out_subtopics(doc):
    """The sub-topics whose bank files a document needs; those of a line out of form left out."""
    points = [
        x.get("point")
        for k in ("claims", "readings", "disputed", BANK_OUT_SIGNATURES)
        for x in doc.get(k) or []
        if isinstance(x, dict)
    ]
    # the claim a reading judged to state the same fact lies in another file, mostly (#796)
    points += [
        (claim_same_as(x.get("same_as")) or (None, None))[1]
        for x in doc["readings"]
        if isinstance(x, dict)
    ]
    # by the format's own pattern: a sub-topic goes into a path
    return sorted(
        {claim_subtopic(p) for p in points if isinstance(p, str) and CLAIM_POINT_RE.match(p)}
    )


def bank_rels(doc):
    """The bank files a document needs to be merged, by their paths in the bank. A candidates file
    only when the document has a use for it: its own entries, and for new claims and for
    signatures the disputes that may have come before them."""
    out = []
    for sid in bank_out_subtopics(doc):
        out += [bank_path(sid), bank_readings_path(sid)]
    return out + [
        rel
        for rel, needed in (
            (BANK_FINDINGS, doc["findings"]),
            (BANK_DISPUTED, doc["disputed"] or doc["claims"] or doc.get(BANK_OUT_SIGNATURES)),
            (BANK_LINKS, doc.get(BANK_OUT_LINKS)),
        )
        if needed
    ]


def bank_rel_known(rel):
    """Whether `rel` is a path a bank's file has (what a page's part names becomes a path)."""
    if rel == BANK_LINKS:
        return True
    sid = rel.rsplit("/", 1)[-1][: -len(".jsonl")]
    if CLAIM_POINT_RE.match(sid) and rel in (bank_path(sid), bank_readings_path(sid)):
        return True
    return rel in (BANK_FINDINGS, BANK_DISPUTED)


def _bank_lines(rel, text, key, test):
    """The entries of a candidates file, each checked."""
    out = []
    for n, line in enumerate((text or "").splitlines(), 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            raise BankFileRefused("%s line %d: not JSON" % (rel, n)) from None
        if test(entry):
            raise BankFileRefused("%s line %d: not in the bank's form" % (rel, n))
        out.append(key(entry))
    return out


def disputes_before(text):
    """{(claim, sub-topic): the latest day} of the disputes merged so far. A damaged line is passed
    over: it holds up only a document with disputes of its own."""
    out = {}
    for line in (text or "").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not claim_disputed_problems(entry):
            key = entry["claim"], claim_subtopic(entry["point"])
            out[key] = max(entry["date"], out.get(key, ""))
    return out


def dispute_days(text):
    """{(claim, sub-topic): the days} of every dispute merged so far, passing over a damaged line."""
    out = {}
    for line in (text or "").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not claim_disputed_problems(entry):
            key = entry["claim"], claim_subtopic(entry["point"])
            out.setdefault(key, []).append(entry["date"])
    return out


def _appended(text, lines):
    text = text or ""
    if text and not text.endswith("\n"):
        text += "\n"
    return text + "".join(x + "\n" for x in lines)


def _merge_signatures(bank, sigs, counts, refused, disputed, edited):
    """The bank after the learner's own entries, in the order of their times; those that no longer
    hold go into `refused` ({entry id: {"why", "reason", "claim": as it stands, when the bank has it}}).
    One the bank has taken already is passed over. `disputed`: {claim id: the days of the disputes
    on it}; `edited` is filled with the ids of the claims whose text an entry changed."""
    for sig in sorted(sigs, key=signature_order):
        claim = next((c for c in bank["claims"] if c["id"] == sig["claim"]), None)
        if claim is not None and signature_taken(claim, sig):
            counts["passed_over"] += 1
            continue
        why = (
            "unknown"
            if claim is None
            else signature_holds(claim, sig, disputed=disputed.get(claim["id"]))
        )
        after = None if why else signature_apply(bank, sig, sig["claim"])
        if after and after["changed"]:
            bank = after
            counts[BANK_OUT_SIGNATURES] += 1
            if sig["action"] == "edit":
                edited.add(sig["claim"])
        elif why or sig["action"] == "edit":
            why = why or "other"
            counts["refused"] += 1
            row = {"why": why, "reason": BANK_SIGNATURE_WHY[why]}
            if claim is not None:
                filed = _as_filed(claim)
                row["claim"] = {k: filed[k] for k in BANK_REFUSED_CLAIM if k in filed}
                differ = [r for r in claim.get("readings") or [] if r.get("verdict") == "disagree"]
                if (
                    differ
                ):  # what puts it in doubt: only what is on the screen can be settled (#775)
                    row["claim"]["differ"] = [
                        {k: r.get(k) for k in ("date", "says")} for r in differ
                    ]
                if disputed.get(claim["id"]):
                    row["claim"]["disputes"] = sorted(disputed[claim["id"]])
            refused[str(sig.get("id"))] = row
        else:
            counts["passed_over"] += 1  # an objection to a claim that is held back already
    return bank


def _as_filed(record):
    """A record as its bank file has it: an open dispute reads as contested and unsigned, since a
    file holds no dispute (as the bank's own tools write it)."""
    out = {k: v for k, v in record.items() if k not in CLAIM_PRIVATE}
    if record.get("dispute") and out.get("standing") not in ("withdrawn", "lapsed"):
        out["standing"] = "contested"
        out.pop("signed", None)
    return out


def _merge_subtopic(files, sid, lines, counts, aside, sigs=(), refused=None, edited=None):
    """(the changed texts of one sub-topic's two files, the readings counted). `lines`: the
    document's claims, readings and the claims a dispute has newly put in doubt, {id: its day};
    `sigs`: the learner's own entries, `refused` filled with those that no longer hold, `edited` with
    the claims whose text one changed."""
    claims, readings, disputed = lines
    fresh = dict(disputed)  # this document's own, before those merged earlier are added
    earlier = disputes_before(files.get(BANK_DISPUTED)) if claims or sigs else {}
    rel, read_rel = bank_path(sid), bank_readings_path(sid)
    text, read_text = files.get(rel) or "", files.get(read_rel) or ""
    held, problems = read_bank_file(text, point=sid)
    if problems:
        raise BankFileRefused("%s %s" % (rel, problems[0].split(":", 1)[0]))
    # a field this version does not know is passed over: the file's own lines are never written again
    known, problems = read_readings_file(
        bank_text_known(read_text, claim_reading_known), point=sid, own=True
    )
    if problems:
        raise BankFileRefused("%s %s" % (read_rel, problems[0].split(":", 1)[0]))
    bank, before = bank_from_files(held, known), {c["id"]: c for c in held}
    for claim in claims:
        if claim_problems(claim, submission=True) or claim.get("id") in aside:
            counts["refused"] += 1
            continue
        if any(c["id"] == claim["id"] for c in bank["claims"]):
            counts["passed_over"] += 1
            continue
        bank = claims_reduce(bank, {"type": "submit", "who": claim.get("round"), "claim": claim})
        counts["claims" if bank["changed"] else "refused"] += 1
        # the document with a dispute on it may have been merged before the one that brings it
        day = earlier.get((claim["id"], sid))
        if day:
            disputed[claim["id"]] = max(day, disputed.get(claim["id"], ""))
    new, counted = [], []
    for reading in readings:
        record = None
        if not claim_reading_problems(reading):
            record = next((c for c in bank["claims"] if c["id"] == reading["claim"]), None)
        if record is None or claim_reading_problems(reading, claim=record):
            counts["refused"] += 1
            continue
        if any(x["who"] == reading["round"] for x in record["readings"]):
            counts["passed_over"] += 1
            continue
        bank = claims_reduce(bank, {"type": "read", "reading": reading})
        if not bank["changed"]:  # withdrawn or lapsed since: nothing is read of it any more
            counts["refused"] += 1
            continue
        counts["readings"] += 1
        new.append(claim_reading_line(reading))
        counted.append(reading)
    for record in bank["claims"]:
        # the user won a dispute that rests on it, or both views held: no round uses it before it
        # has read it again. Their signature from before goes with it, so that no key or card rests
        # on a dose they showed to be wrong; one of a later day settles the dispute (ADR 0044)
        day = disputed.get(record["id"])
        settled = record["standing"] == "signed" and record.get("signed", "") > (day or "")
        # (a claim demoted from signed is contested already, and keeps its `signed` until now)
        if day and not settled and record["standing"] in ("checked", "contested") + CLAIMS_LIVE:
            record["standing"] = "contested"
            record.pop("signed", None)
    past = dispute_days(files.get(BANK_DISPUTED)) if sigs else {}
    days = {cid: list(rows) for (cid, at), rows in past.items() if at == sid}
    for cid, day in fresh.items():
        days.setdefault(cid, []).append(day)
    bank = _merge_signatures(bank, sigs, counts, refused, days, edited)
    now = [_as_filed(c) for c in bank["claims"]]
    out = {}
    if [c for c in now if before.get(c["id"]) != c]:
        # a claim that did not change keeps its line, byte for byte
        raw = [x for x in text.splitlines() if x.strip()]
        kept = {c["id"]: line for c, line in zip(held, raw)}
        out[rel] = "".join(
            (kept[c["id"]] if before.get(c["id"]) == c else claim_line(c)) + "\n" for c in now
        )
    if new:
        out[read_rel] = _appended(read_text, new)
    return out, counted


def _merge_same_fact(files, out, sids, readings, edited=()):
    """The judgements of the counted `readings` that two claims state the same fact, put on both, and
    those of the files at hand worked out again (claims_judged, claims_same_fact, #796): the changed
    texts go into `out`. A claim whose other one is in a file not at hand keeps its note of it, on
    which nothing is decided (claim_uses looks at the other claim itself). An id that two of the
    files hold names no one claim (a bank already broken): those lines are left as they are.
    `edited`: the claims a signature of this document gave another text, which comes after its
    readings: a judgement made on the old text is not put back."""
    lines = {}
    for sid in sids:
        rel = bank_path(sid)
        raw = [x for x in (out.get(rel) or files.get(rel) or "").splitlines() if x.strip()]
        lines[rel] = [(json.loads(x), x) for x in raw]  # each file has passed the format's check
    ids = [c["id"] for rows in lines.values() for c, _ in rows]
    twice = {x for x in ids if ids.count(x) > 1} if len(set(ids)) < len(ids) else set()
    before = {"claims": [c for rows in lines.values() for c, _ in rows if c["id"] not in twice]}
    bank = before
    for reading in readings:
        other = claim_same_as(reading.get("same_as"))
        if other and not {reading["claim"], other[0]} & set(edited):
            bank = claims_judged(bank, reading)
    bank, _ = claims_same_fact(bank)
    held = {c["id"]: c for c in before["claims"]}
    changed = {c["id"] for c in bank["claims"] if c != held[c["id"]]}
    now = {c["id"]: c for c in bank["claims"]}
    for rel, rows in lines.items():
        if any(c["id"] in changed for c, _ in rows):
            out[rel] = "".join(
                (claim_line(now[c["id"]]) if c["id"] in changed else x) + "\n" for c, x in rows
            )


def _merge_links(text, links, counts):
    """The text of the bank's links with a document's `links` in it, None when they change nothing. Every line
    stays as it is, also a damaged one or a newer version's, but that of a link which is made again on what
    its claims say now, or which its owner takes back. One taken back never comes again by itself: it stays,
    also where the link that it takes back has not come yet."""
    lines, at = [x for x in (text or "").splitlines() if x.strip()], {}
    for n, line in enumerate(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not claim_link_problems(claim_link_known(row)):
            at.setdefault(row["id"], (n, row))
    before = list(lines)
    for link in links:
        if claim_link_problems(link):
            counts["refused"] += 1
            continue
        n, held = at.get(link["id"], (len(lines), None))
        again = held is not None and (
            "undone" in link
            or link["date"] >= held["date"]
            and link.get("words") != held.get("words")
        )
        if held is not None and ("undone" in held or not again):
            counts["passed_over"] += 1
            continue
        if held is None:
            lines.append(claim_link_line(link))
        elif "undone" in link:
            link = dict(held, undone=link["undone"])
            lines[n] = json.dumps(link, ensure_ascii=False)
        else:
            link = dict(held, **link)
            lines[n] = json.dumps(link, ensure_ascii=False)
        at[link["id"]] = (n, link)
        counts[BANK_OUT_LINKS] += 1
    return None if lines == before else "".join(x + "\n" for x in lines)


def _with_words(reading, doc):
    """A reading of `doc` as the bank files it: with the digest of the words it was made on."""
    cid = reading.get("claim")
    digest = doc.get(BANK_OUT_WORDS, {}).get(cid) if isinstance(cid, str) else None
    return dict(reading, **{CLAIM_READING_DIGEST: digest}) if digest else reading


def _dispute_key(entry):
    return entry["claim"], entry["round"]


_dispute_problem = claim_disputed_problems


def bank_merge(files, doc, aside=()):
    """({path: text} of the bank files that `doc` changes, the counts) of merging a round's
    document into `files` ({path in the bank: text}; one that is missing is empty). `aside`: ids
    of claims the bank has set aside, which no document brings back. Raises BankFileRefused, with
    nothing changed, on a document or a bank file that cannot be merged as it stands."""
    problem = bank_out_problem(doc)
    if problem:
        raise BankFileRefused(problem)
    more = (BANK_OUT_SIGNATURES, BANK_OUT_LINKS)
    counts = dict.fromkeys(BANK_OUT_LISTS + more + ("passed_over", "refused"), 0)
    by_sid = {sid: ([], [], {}) for sid in bank_out_subtopics(doc)}
    sigs = {sid: [] for sid in by_sid}
    for sig in doc.get(BANK_OUT_SIGNATURES) or []:
        if claims_signature_problem(sig):
            counts["refused"] += 1
        else:
            sigs[claim_subtopic(sig["point"])].append(sig)
    for n, kind in enumerate(("claims", "readings")):
        for line in doc[kind]:
            point = line.get("point") if isinstance(line, dict) else None
            sid = claim_subtopic(point) if isinstance(point, str) else None
            if sid in by_sid:
                by_sid[sid][n].append(_with_words(line, doc) if kind == "readings" else line)
            else:
                counts["refused"] += 1
    out, refused, counted, edited = {}, {}, [], set()
    # a dispute merged before counts once: the user may have settled the claim since
    # (the file is read only for a document with disputes: a damaged line in it holds up no other)
    before = files.get(BANK_DISPUTED) if doc["disputed"] else ""
    known = set(_bank_lines(BANK_DISPUTED, before, _dispute_key, _dispute_problem))
    for entry in doc["disputed"]:
        if not _dispute_problem(entry) and _dispute_key(entry) not in known:
            days = by_sid[claim_subtopic(entry["point"])][2]
            days[entry["claim"]] = max(entry["date"], days.get(entry["claim"], ""))
    for sid, lines in sorted(by_sid.items()):
        changed, new = _merge_subtopic(files, sid, lines, counts, aside, sigs[sid], refused, edited)
        out.update(changed)
        counted += new
    _merge_same_fact(files, out, by_sid, counted, edited)
    for kind, rel, test, key in (
        ("findings", BANK_FINDINGS, claim_finding_problems, lambda x: x["id"]),
        ("disputed", BANK_DISPUTED, _dispute_problem, _dispute_key),
    ):
        if not doc[kind]:
            continue
        seen, new = set(_bank_lines(rel, files.get(rel), key, test)), []
        for entry in doc[kind]:
            if test(entry) or (kind == "findings" and entry["id"] in aside):
                counts["refused"] += 1
            elif key(entry) in seen:
                counts["passed_over"] += 1
            else:
                seen.add(key(entry))
                new.append(json.dumps(entry, ensure_ascii=False))
                counts[kind] += 1
        if new:
            out[rel] = _appended(files.get(rel), new)
    links = _merge_links(files.get(BANK_LINKS), doc.get(BANK_OUT_LINKS) or [], counts)
    if links is not None:
        out[BANK_LINKS] = links
    for k in more:
        if k not in doc:
            counts.pop(k)
    if refused:
        counts[BANK_REFUSED_SIGNATURES] = refused
    return out, counts
