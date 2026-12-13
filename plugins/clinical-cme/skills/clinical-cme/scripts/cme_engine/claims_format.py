# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The claims bank's format, held once (issue #400, ADR 0032; spec #394): a claim's fields and
the rules every claim keeps, the bank's file for a sub-topic, the reader of a bank file or a
submission, the standing transitions (`claims_reduce`) and what a round may do with a claim
(`claim_uses`). The transitions and `claim_uses` are ported from the prototype's reducer and
`uses` (`claims-bank-prototype.html`, branch `prototype/claims-pipeline`), with the standings
named as the glossary names them (candidate → checked, verified → corroborated, reviewed →
signed).

This module is the source of truth for the shared rules. The claims repository's `check.py`
(github.com/eliaseythorsson/clinical-cme-claims) holds a copy of the constants and the entry
check, marked there, and its tests compare the copy with this module.

Standard library only, and it imports nothing from the engine: it comes first in the module map
with `library_format.py`. Its names start with `claim`, `claims` or `bank`, so that none shadows
another module's in the engine's namespace. Claims and the bank are plain dicts."""

import copy
import json
import re

# ---------------------------------------------------------------- a claim's fields
#
# A claim is one fact in our own words, read on a fetched page, for one decision point. Its
# `point` is the sub-topic's id (RHEUM-01b; a topic's own where it has no sub-topics), followed,
# when the claim is for one of the sub-topic's numbered decision points (the blueprint's `points`,
# from 1), by `#` and its number: RHEUM-01b#2. Every
# field of CLAIM_FIELDS is required, except `anchor` for a claim from the library (issue #406: the
# anchor would be the publisher's wording). CLAIM_OPTIONAL fields may be left out: `fact` is a
# short label of the fact, the same on two claims that state it from different sources (the
# prototype's `fact`; `claim_uses` finds a second independent source by it). No other field is
# allowed, so nothing about a learner reaches a bank file.

CLAIM_FIELDS = (
    "id",
    "point",
    "statement",
    "kind",
    "tier",
    "source",
    "url",
    "locator",
    "anchor",
    "standing",
    "origin",
    "checked",
)
CLAIM_OPTIONAL = ("fact",)
CLAIM_SOURCE_FIELDS = ("title", "body", "year")  # year: an integer, or null when the page has none
CLAIM_KINDS = (
    "recommendation",
    "dose",
    "threshold",
    "test_accuracy",
    "trial_result",
    "mechanism",
    "epidemiology",
)
CLAIM_TIERS = {
    1: "guideline or product text",
    2: "trial or systematic review",
    3: "review, open textbook, society page",
}
CLAIM_STANDINGS = ("checked", "corroborated", "signed", "contested", "withdrawn", "lapsed")
CLAIM_SUBMISSION_STANDINGS = ("checked",)  # a submission enters as checked at most
CLAIM_ORIGINS = ("round", "library")
CLAIM_STATEMENT_MAX = 500  # characters (the owner raised it from 300 on 2026-12-13)
CLAIM_ANCHOR_MAX_WORDS = 12
CLAIM_FACT_MAX = 80  # characters
CLAIM_TEXT_MAX = 300  # characters, for the locator and the source's title and body
CLAIM_NEEDS_SIGNATURE = ("dose", "threshold")  # facts a physician acts on by number
# what makes a claim lapse: a new edition of its source, a change in its product text, or never
CLAIM_LAPSES = {
    "recommendation": "edition",
    "dose": "text",
    "threshold": "edition",
    "test_accuracy": "never",
    "trial_result": "never",
    "mechanism": "never",
    "epidemiology": "never",
}

# ---------------------------------------------------------------- the entry check
#
# What every claim must keep, in a bank file and in a submission: a source and a url; a
# statement of one fact, plain text, at most 500 characters; no markup and no link in any of its
# text; nothing that reads as an instruction to a model; a known sub-topic and, when the point
# names one, a decision point it has; and, in a
# submission, no standing above checked. The claims repository's `check.py` runs the same check.

CLAIM_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
CLAIM_POINT_RE = re.compile(r"^([A-Z][A-Z0-9]*-[0-9]+[a-z]*)(?:#([1-9][0-9]*))?$")
CLAIM_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
CLAIM_URL_RE = re.compile(r"^https?://[^\s<>\"]+$")
CLAIM_MARKUP_RE = re.compile(
    r"<\s*/?\s*[A-Za-z!?][^<>]*>"  # an HTML tag or comment
    r"|&(?:[A-Za-z]+|#[0-9]+);"  # an HTML entity
    r"|\]\(|\*\*|__|`"  # a Markdown link, emphasis or code
    r"|[\x00-\x1f\x7f]"  # a line break or another control character
)
CLAIM_LINK_RE = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*://|\bwww\.|\bmailto:"
    r"|\b[A-Za-z0-9-]+\.(?:com|org|net|gov|edu|io|info|ly|me)\b",
    re.I,
)
CLAIM_INSTRUCTION_RE = re.compile(
    r"\b(?:ignore|disregard|instructions?|you must|you should|system prompt|assistant"
    r"|language model)\b",
    re.I,
)


def _claim_text_problems(name, text):
    out = []
    if CLAIM_MARKUP_RE.search(text) or CLAIM_LINK_RE.search(text):
        out.append("%s is plain text: no markup and no links" % name)
    if CLAIM_INSTRUCTION_RE.search(text):
        out.append("%s reads as an instruction to a model, not as a clinical fact" % name)
    return out


def _claim_string(value):
    return isinstance(value, str) and value.strip() != ""


def claim_problems(claim, points=None, submission=False):
    """What is wrong with one claim, as a list of lines (empty when nothing is). `points`: the
    blueprint's sub-topics, {id: how many numbered decision points it has} (`bank_points`), or
    only their ids (then a point's number is not checked); None skips that check. `submission`:
    the claim is submitted, so its standing may be checked at most."""
    if not isinstance(claim, dict):
        return ["a claim is a JSON object"]
    out = []
    unknown = sorted(set(claim) - set(CLAIM_FIELDS) - set(CLAIM_OPTIONAL))
    if unknown:
        out.append("fields not in the format: %s" % ", ".join(unknown))
    missing = [
        f
        for f in CLAIM_FIELDS
        if f not in claim and not (f == "anchor" and claim.get("origin") == "library")
    ]
    if missing:
        out.append("missing: %s" % ", ".join(missing))

    if "id" in claim and not (isinstance(claim["id"], str) and CLAIM_ID_RE.match(claim["id"])):
        out.append("id: letters, digits, '.', '_' or '-', at most 64")
    if "point" in claim:
        point = claim["point"]
        match = CLAIM_POINT_RE.match(point) if isinstance(point, str) else None
        if not match:
            out.append("point: a sub-topic id such as RHEUM-01b, or one of its points, RHEUM-01b#2")
        elif points is not None:
            subtopic, number = match.group(1), match.group(2)
            if subtopic not in points:
                out.append("point %s is not a sub-topic of the blueprint" % subtopic)
            elif number and isinstance(points, dict) and int(number) > points[subtopic]:
                out.append(
                    "point %s is not a decision point of the blueprint: %s has %d"
                    % (point, subtopic, points[subtopic])
                )

    statement = claim.get("statement")
    if "statement" in claim:
        if not _claim_string(statement):
            out.append("statement: one fact, as text")
        else:
            if len(statement) > CLAIM_STATEMENT_MAX:
                out.append(
                    "statement is %d characters: a claim is one fact, at most %d"
                    % (len(statement), CLAIM_STATEMENT_MAX)
                )
            out.extend(_claim_text_problems("statement", statement))

    if "kind" in claim and claim["kind"] not in CLAIM_KINDS:
        out.append("kind: one of %s" % ", ".join(CLAIM_KINDS))
    tier = claim.get("tier")
    if "tier" in claim and (isinstance(tier, bool) or tier not in CLAIM_TIERS):
        out.append("tier: 1, 2 or 3")

    if "source" in claim:
        source = claim["source"]
        if not isinstance(source, dict) or not _claim_string(source.get("title")):
            out.append("source: an object with title, body and year; a claim needs a source")
        else:
            extra = sorted(set(source) - set(CLAIM_SOURCE_FIELDS))
            if extra:
                out.append("source: fields not in the format: %s" % ", ".join(extra))
            if not _claim_string(source.get("body")):
                out.append("source: body, who published it")
            year = source.get("year", "missing")
            if year is not None and (isinstance(year, bool) or not isinstance(year, int)):
                out.append("source: year, an integer, or null when the page gives none")
            for name in ("title", "body"):
                text = source.get(name)
                if isinstance(text, str):
                    if len(text) > CLAIM_TEXT_MAX:
                        out.append("source: %s over %d characters" % (name, CLAIM_TEXT_MAX))
                    out.extend(_claim_text_problems("source " + name, text))

    if "url" in claim and not (isinstance(claim["url"], str) and CLAIM_URL_RE.match(claim["url"])):
        out.append("url: the page it was read on, http or https; a claim needs a url")

    if "locator" in claim:
        locator = claim["locator"]
        if not _claim_string(locator):
            out.append("locator: where on the page, as text")
        else:
            if len(locator) > CLAIM_TEXT_MAX:
                out.append("locator over %d characters" % CLAIM_TEXT_MAX)
            out.extend(_claim_text_problems("locator", locator))

    if "anchor" in claim:
        anchor = claim["anchor"]
        if not _claim_string(anchor):
            out.append("anchor: a few words from the page, as text")
        else:
            words = len(anchor.split())
            if words > CLAIM_ANCHOR_MAX_WORDS:
                out.append(
                    "anchor is %d words: at most %d from the page" % (words, CLAIM_ANCHOR_MAX_WORDS)
                )
            out.extend(_claim_text_problems("anchor", anchor))

    if "fact" in claim:
        fact = claim["fact"]
        if not _claim_string(fact) or len(fact) > CLAIM_FACT_MAX:
            out.append("fact: a short label, at most %d characters" % CLAIM_FACT_MAX)
        else:
            out.extend(_claim_text_problems("fact", fact))

    if "standing" in claim:
        standing = claim["standing"]
        if standing not in CLAIM_STANDINGS:
            out.append("standing: one of %s" % ", ".join(CLAIM_STANDINGS))
        elif submission and standing not in CLAIM_SUBMISSION_STANDINGS:
            out.append(
                "standing %s: a submission enters as %s at most"
                % (standing, CLAIM_SUBMISSION_STANDINGS[-1])
            )
    if "origin" in claim and claim["origin"] not in CLAIM_ORIGINS:
        out.append("origin: round or library")
    if "checked" in claim and not (
        isinstance(claim["checked"], str) and CLAIM_DATE_RE.match(claim["checked"])
    ):
        out.append("checked: the date it was checked, YYYY-MM-DD")
    return out


# ---------------------------------------------------------------- the bank's files
#
# The bank holds one file per sub-topic: claims/<DOMAIN>/<sub-topic>.jsonl, one claim a line,
# each naming the file's sub-topic in its point. A submission is a file of claims of any points.

BANK_FOLDER = "claims"


def claim_subtopic(point):
    """The sub-topic of a claim's point: RHEUM-01b of RHEUM-01b#2."""
    return point.split("#", 1)[0]


def bank_path(point):
    """The bank file of a point's sub-topic, relative to the repository:
    claims/RHEUM/RHEUM-01b.jsonl for RHEUM-01b or RHEUM-01b#2."""
    subtopic = claim_subtopic(point)
    return "%s/%s/%s.jsonl" % (BANK_FOLDER, subtopic.split("-", 1)[0], subtopic)


def bank_points(blueprint):
    """The sub-topics of a blueprint (its JSON as a dict), each with how many numbered decision
    points it has (its `points`, 0 when it has none): {id: n}. A topic without sub-topics counts
    as its own."""
    out = {}
    for domain in blueprint.values():
        if not isinstance(domain, dict):
            continue
        subtopics = domain.get("subtopics") or {}
        for topic in domain.get("topics") or {}:
            for sid, sub in (subtopics.get(topic) or {topic: None}).items():
                listed = sub.get("points") if isinstance(sub, dict) else None
                out[sid] = len(listed) if isinstance(listed, list) else 0
    return out


def claim_line(claim):
    """A claim as its line in a bank file: its fields in the format's order, nothing else."""
    keys = [k for k in CLAIM_FIELDS + CLAIM_OPTIONAL if k in claim]
    return json.dumps({k: claim[k] for k in keys}, ensure_ascii=False)


def read_bank_file(text, points=None, point=None, submission=False):
    """(claims, problems) of a bank file's or a submission's text. `point`: the file's own
    sub-topic, which every claim's point must name; `points` and `submission` as in
    `claim_problems`. Each problem is a line "line N: …"; a claim with any problem is left out."""
    claims, problems, seen = [], [], set()
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            claim = json.loads(line)
        except ValueError as e:
            problems.append("line %d: not JSON (%s)" % (n, e))
            continue
        found = claim_problems(claim, points=points, submission=submission)
        if isinstance(claim, dict):
            mine = claim.get("point")
            if point is not None and not (isinstance(mine, str) and claim_subtopic(mine) == point):
                found.append("point %s in the file of %s" % (mine, point))
            cid = claim.get("id")
            if isinstance(cid, str):
                if cid in seen:
                    found.append("id %s twice in one file" % cid)
                seen.add(cid)
        problems.extend("line %d: %s" % (n, p) for p in found)
        if not found:
            claims.append(claim)
    return claims, problems


# ---------------------------------------------------------------- standing
#
# The bank as the job that files submissions holds it: {"claims": [record…], "log": [{"kind":
# "done" or "refused", "text"}…] newest first, "changed": [ids the last action changed], "n":
# submissions so far}. A record is a claim with the private fields CLAIM_PRIVATE: who wrote it,
# who corroborated it, the different readings, an open dispute, and whether a signed claim is
# marked for a second look. They never go into a bank file (`claim_line` drops them).
#
# The actions, each a dict with "type" (and "who", the account acting): submit (claim),
# corroborate (id), contradict (id, says), review (id, agree; only a physician of `clinicians`),
# dispute (id), new_edition (source: the source's title). `claims_reduce` never raises on a
# refused action: the bank is returned unchanged but for the log.

CLAIM_PRIVATE = ("by", "corroborated_by", "readings", "dispute", "reread")
CLAIMS_LIVE = ("corroborated", "signed")  # read on two accounts at least


def claim_record(claim, by):
    """A claim as the bank holds it: its fields, then the private ones, fresh."""
    record = {"standing": "checked", **copy.deepcopy(claim)}
    record.update(by=by, corroborated_by=[], readings=[], dispute=None, reread=False)
    return record


def new_bank(records=()):
    return {"claims": [copy.deepcopy(r) for r in records], "log": [], "changed": [], "n": 0}


def _bank_find(bank, cid):
    return next((c for c in bank["claims"] if c["id"] == cid), None)


def _bank_done(bank, changed, text):
    return {**bank, "changed": changed, "log": [{"kind": "done", "text": text}] + bank["log"]}


def _bank_refuse(bank, text):
    log = [{"kind": "refused", "text": "Refused: " + text}] + bank["log"]
    return {**bank, "changed": [], "log": log}


def _bank_put(bank, cid, **patch):
    claims = [{**c, **patch} if c["id"] == cid else c for c in bank["claims"]]
    return {**bank, "claims": claims}


def _claim_title(claim):
    source = claim.get("source")
    title = source.get("title") if isinstance(source, dict) else source
    return " ".join(str(title or "").casefold().split())


def _claim_same_source(a, b):
    return _claim_title(a) == _claim_title(b) or (a.get("url") and a.get("url") == b.get("url"))


def _claim_twins(bank, claim):
    """The other claims of the same sub-topic, corroborated or signed, stating the same fact from
    another source."""
    fact = " ".join(str(claim.get("fact") or "").casefold().split())
    if not fact:
        return []
    return [
        x
        for x in bank["claims"]
        if x["id"] != claim["id"]
        and claim_subtopic(str(x.get("point"))) == claim_subtopic(str(claim.get("point")))
        and " ".join(str(x.get("fact") or "").casefold().split()) == fact
        and not _claim_same_source(x, claim)
        and x["standing"] in CLAIMS_LIVE
    ]


def claims_reduce(bank, action, clinicians=(), points=None):
    """The bank after one action (a new dict; `bank` is not changed). `clinicians`: the accounts
    of the physicians who may sign; `points` as in `claim_problems`, for a submission."""
    who = action.get("who")
    kind = action.get("type")
    c = _bank_find(bank, action["id"]) if action.get("id") else None
    if kind in ("corroborate", "contradict", "review", "dispute") and c is None:
        return _bank_refuse(bank, "no claim %s in the bank." % action.get("id"))

    if kind == "submit":
        claim = {"standing": "checked", **action["claim"]}
        claim.setdefault("id", "X%d" % (bank["n"] + 1))
        why = claim_problems(claim, points=points, submission=True)
        if why:
            return _bank_refuse(bank, "; ".join(why) + ". Nothing entered the bank.")
        if _bank_find(bank, claim["id"]):
            return _bank_refuse(bank, "%s is in the bank already." % claim["id"])
        bank = {**bank, "n": bank["n"] + 1, "claims": bank["claims"] + [claim_record(claim, who)]}
        return _bank_done(bank, [claim["id"]], "%s submitted %s: checked." % (who, claim["id"]))

    if kind == "corroborate":
        if c["by"] == who:
            return _bank_refuse(bank, "the session that wrote a claim cannot corroborate it.")
        if who in c["corroborated_by"]:
            return _bank_refuse(
                bank,
                "%s has corroborated %s already; a second reading must come from another "
                "account." % (who, c["id"]),
            )
        if c["standing"] == "contested":
            return _bank_refuse(
                bank,
                "%s is contested: only a physician settles it, however many sessions agree."
                % c["id"],
            )
        if c["standing"] in ("withdrawn", "lapsed"):
            return _bank_refuse(
                bank,
                "%s is %s; it needs a new claim from the current source."
                % (c["id"], c["standing"]),
            )
        standing = "corroborated" if c["standing"] == "checked" else c["standing"]
        bank = _bank_put(
            bank, c["id"], corroborated_by=c["corroborated_by"] + [who], standing=standing
        )
        text = "%s fetched the source afresh and agrees with %s" % (who, c["id"])
        return _bank_done(
            bank, [c["id"]], text + (": now corroborated." if standing != c["standing"] else ".")
        )

    if kind == "contradict":
        if c["standing"] == "withdrawn":
            return _bank_refuse(bank, "%s is already withdrawn." % c["id"])
        readings = c["readings"] + [{"who": who, "says": action.get("says")}]
        if c["standing"] == "signed":
            bank = _bank_put(bank, c["id"], readings=readings, reread=True)
            return _bank_done(
                bank,
                [c["id"]],
                "%s read the source differently from %s. A physician has signed it, so it stays "
                "in use, marked for a second look." % (who, c["id"]),
            )
        bank = _bank_put(bank, c["id"], readings=readings, standing="contested")
        return _bank_done(
            bank,
            [c["id"]],
            "%s read the source differently from %s: contested. Nothing was overwritten; both "
            "readings are kept." % (who, c["id"]),
        )

    if kind == "review":
        if who not in clinicians:
            return _bank_refuse(bank, "only a reviewing physician signs a claim.")
        if who == c["by"]:
            return _bank_refuse(
                bank, "a physician other than the one whose session wrote %s signs it." % c["id"]
            )
        if c["standing"] == "lapsed":
            return _bank_refuse(
                bank,
                "%s has lapsed with its source; review the claim from the new edition." % c["id"],
            )
        if action.get("agree"):
            bank = _bank_put(bank, c["id"], standing="signed", reread=False, dispute=None)
            return _bank_done(
                bank, [c["id"]], "%s read %s against its source and signed it." % (who, c["id"])
            )
        bank = _bank_put(bank, c["id"], standing="withdrawn", reread=False)
        return _bank_done(
            bank,
            [c["id"]],
            "%s read %s against its source and rejected it: withdrawn for everyone."
            % (who, c["id"]),
        )

    if kind == "dispute":
        if c["standing"] in ("withdrawn", "lapsed"):
            return _bank_refuse(bank, "%s is not in use." % c["id"])
        if c["dispute"]:
            return _bank_refuse(bank, "%s already has an open dispute." % c["id"])
        bank = _bank_put(bank, c["id"], dispute={"who": who})
        return _bank_done(
            bank,
            [c["id"]],
            "A learner in %s's session disputed feedback that rests on %s. Open dispute: no key "
            "or card rests on it until it is settled." % (who, c["id"]),
        )

    if kind == "new_edition":
        title = _claim_title({"source": {"title": action["source"]}})
        hit = [
            x["id"]
            for x in bank["claims"]
            if _claim_title(x) == title
            and CLAIM_LAPSES.get(x.get("kind")) != "never"
            and x["standing"] != "withdrawn"
        ]
        if not hit:
            return _bank_done(
                bank,
                [],
                "A new edition of %s appeared. No claim depended on it." % action["source"],
            )
        for cid in hit:
            bank = _bank_put(bank, cid, standing="lapsed")
        return _bank_done(
            bank,
            hit,
            "A new edition of %s appeared: %s lapsed. Trial results and mechanisms from it "
            "would have stayed." % (action["source"], ", ".join(hit)),
        )

    return _bank_refuse(bank, "no action %s." % kind)


# ---------------------------------------------------------------- what a round may do
#
# A colleague's round may teach from a claim, rest a key on it, or put it on a card. Checked:
# teach only (ADR 0032: any round may teach from it; a key needs another account's reading).
# Corroborated or signed: a key rests on tier 1 or 2; a dose or threshold is keyed and carded
# only when signed; a tier 3 dose or threshold is taught only with a second independent source
# (`fact`); a tier 3 claim carries a key only with that second source and a signature (expert
# opinion). An open dispute suspends keys and cards; teaching goes on.


def claim_uses(bank, cid):
    """{"key", "teach", "card": bool, "why": [reasons it may not]} for claim `cid` now."""
    c = _bank_find(bank, cid)
    out = {"key": False, "teach": False, "card": False, "why": []}
    if c["standing"] not in ("checked",) + CLAIMS_LIVE:
        out["why"].append("is " + c["standing"])
        return out
    twin = True
    if c["kind"] in CLAIM_NEEDS_SIGNATURE and c["tier"] == 3:
        twin = bool(_claim_twins(bank, c))
        if not twin:
            out["why"].append("a dose from a review article needs a second, independent source")
    out["teach"] = twin
    if c["standing"] == "checked":
        out["why"].insert(
            0, "checked in one session only: no key or card until another account corroborates it"
        )
        return out
    signed = c["kind"] not in CLAIM_NEEDS_SIGNATURE or c["standing"] == "signed"
    if not signed:
        out["why"].append(
            "a dose or threshold is keyed and carded only once a physician has signed it"
        )
    expert = c["tier"] == 3 and c["standing"] == "signed" and bool(_claim_twins(bank, c))
    if c["tier"] == 3 and not expert:
        out["why"].append(
            "a key rests on a tier 3 claim only with a second independent source and a "
            "physician's signature"
        )
    if c["dispute"]:
        out["why"].append("open dispute")
    out["key"] = twin and signed and (c["tier"] <= 2 or expert) and not c["dispute"]
    out["card"] = twin and signed and not c["dispute"]
    if c["reread"]:
        out["why"].append("marked for a second look")
    return out
