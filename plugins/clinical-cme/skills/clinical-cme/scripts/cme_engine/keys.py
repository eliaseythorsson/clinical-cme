# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Structured keys: the headers the author writes with each key."""

import os
import re

from .constants import FOCUSED_ASPECTS
from .hidden_retests import mark_pair
from .round_text import BANK_RE, PRESENT_RE, key_id, present_blocks
from .rubric import (
    ACTION,
    MARKS,
    OPTIONAL,
    UNCONFIRMED,
    main_elements,
    nothing_lost,
    opens_with_decision,
)
from .utilities import die, domain_of, is_case, read_text

# ---------------------------------------------------------------- structured keys
#
# The author writes a small header with each key in the sealed files:
#
#   <!-- key: Q1 -->
#   type: mcq
#   topic: CARD-03
#   label: Atrial fibrillation
#   reason: due
#   retests: G0004
#   stem_summary: New AF after surgery, when to anticoagulate
#   <!-- /key -->
#
# `save` builds the round record from these headers: an item of round.json names its key
# ("key": "Q1") and carries only what the examiner decided (score, confidence, coding).
#
# A focused question and the case also carry their rubric in a marked block beside the header,
# one expected element per line (a line "Stage 1" / "Stage 2" groups the case's elements):
#
#   <!-- rubric: Q4 -->
#   - the decision: …
#   - the decisive reason: … :: Give vitamin K alone: no major bleeding
#   <!-- /rubric -->
#
# `answer` copies the elements into the grading form (round.json), to be marked hit, partial or
# missed (issue #76). After " :: " an element carries its step (issue #749): the line the learner
# reads for it in the feedback, an action in at most RUBRIC_STEP_MAX_WORDS words. The element is
# what the examiner marks against and is never printed; a rubric written before steps has none.

# An element that a guideline and an endorsed review answer differently (issue #795) opens with the two
# claims, `- either [qc1, b3]: the decision, reasoned from one of them`: either answer is a hit when
# the learner reasons for it. The ids are taken off the element (`either`, the two).
#
# With `claims_first` an action names its support (issue #939; references/standards_rubric_claims.md):
#
#   - do [qc3, qc7]: <one action> || <what goes wrong without it> :: <step>    an action that counts
#   - do [optional]: <one action> :: <step>                 it can earn credit and never costs a mark
#   - do [optional, unconfirmed]: …      the engine's: its support did not stand the checks (made_optional)
#
# Any other line is reasoning, which rests on the case. An action without support, or that does not say what
# goes wrong, is no demand: it is **read as optional**, so that it costs nobody a mark whatever becomes of
# it, and `keys` tells its author (demand_problems). Never the main decision (rubric.py): without support it
# stops the round. So every rubric of a round that has the form anywhere names its main decision, and a focused
# question on something to do (DOING_ASPECTS) writes it as an action, or as `either`: whether a line asks for
# something is told by the key's aspect, since the words told it of a verb alone (`early senior help` passed).
# `keys` asks that of every round written claims first. A line without the form is read as before; nobody wrote
# `do [` in a rubric until then.

KEY_RE = re.compile(
    r"<!--[ \t]*key:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/key[ \t]*-->",
    re.S,
)
KEY_OPEN_RE = re.compile(r"<!--\s*key\b")
KEY_ID_RE = re.compile(r"^(Q[1-9][0-9]?|case)$")
KEY_TYPES = ("mcq", "focused", "case")
KEY_COMMON = ("type", "topic", "label", "reason")  # every header needs these
KEY_REQUIRED = {
    "mcq": ("stem_summary",),
    "focused": ("stem_summary", "aspect"),
    "case": ("patient", "setting", "presentation", "diagnosis"),
}
KEY_OPTIONAL = {"mcq": (), "focused": ("basis",), "case": ("twist",)}
KEY_ANY = ("domain", "retests", "subtopic")  # optional in every header
KEY_ITEM_FIELDS = (
    "type",
    "topic",
    "label",
    "domain",
    "retests",
    "subtopic",
    "stem_summary",
    "aspect",
    "basis",
)
KEY_CASE_FIELDS = ("patient", "setting", "presentation", "diagnosis", "twist")
KEY_EMPTY = ("", "-", "none", "null", "n/a", "na")
RUBRIC_RE = re.compile(
    r"<!--[ \t]*rubric:[ \t]*([A-Za-z0-9_]+)[ \t]*-->[ \t]*\n(.*?)\n?[ \t]*<!--[ \t]*/rubric[ \t]*-->",
    re.S,
)
RUBRIC_OPEN_RE = re.compile(r"<!--\s*rubric\b")
RUBRIC_BULLET_RE = re.compile(r"^(?:(?:[-*+]|\d+[.)])[ \t]+)?(?:\[[ xX]?\][ \t]+)?")
RUBRIC_STAGE_RE = re.compile(
    r"^[#*_`\s]*stage[ \t]*([1-9])\b[*_`\s]*(?:\([^)]*\))?[*_`\s:.\u2013\u2014-]*(.*)$", re.I
)
RUBRIC_STEP_SEP = " :: "  # the element, then the step the learner reads (issue #749)
RUBRIC_STEP_MAX_WORDS = 20
RUBRIC_EITHER_RE = re.compile(
    r"^either[ \t]*\[[ \t]*([\w.-]+)[ \t]*,[ \t]*([\w.-]+)[ \t]*\][ \t]*:", re.I
)
RUBRIC_EITHER_OPEN_RE = re.compile(r"^either[ \t]*\[", re.I)
RUBRIC_DO_RE = re.compile(r"^[*_`]*do[*_`]*[ \t]*\[([^\]\n]*)\][*_`]*[ \t]*:[*_`]*[ \t]*", re.I)
RUBRIC_DO_OPEN_RE = re.compile(r"^[*_`]*do[*_`]*[ \t]*\[", re.I)
RUBRIC_DO_BARE_RE = re.compile(r"^[*_`]*(do|optional)[*_`]*[ \t]*:", re.I)  # without its brackets
RUBRIC_DO_INSIDE_RE = re.compile(
    r"(?<!\w)do[*_`]*[ \t]*\[[^\]\n]*\]", re.I
)  # `the decision: do [qc1] …`
RUBRIC_WITHOUT_SEP = "||"  # the action, then what goes wrong without it
DOING_ASPECTS = ("management", "testing", "disposition", "prevention")  # of FOCUSED_ASPECTS
RUBRIC_TYPES = ("focused", "case")  # an MCQ's key is its correct option: it has no rubric
RUBRIC_MARKS = MARKS  # ✓ ◐ ✗ in the feedback


def parse_key_headers(text, where="sealed file"):
    """The key headers of one sealed file: ({id: {field: value}}, [problems]). A header that has a
    problem is still returned, marked `_bad`, so that whoever uses it can refuse it. The problems
    name the file, the key and the field, never a value: they can be shown before the answers."""
    headers, problems = {}, []
    found = KEY_RE.findall(text or "")
    if len(KEY_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a key header is not closed, or its first line is not '<!-- key: Q1 -->' "
            "(or '<!-- key: case -->'); close each with '<!-- /key -->'" % where
        )
    for raw_id, body in found:
        kid = key_id(raw_id)
        tag = "%s, key %s" % (where, kid)
        bad = []
        if not KEY_ID_RE.match(kid):
            bad.append("%s: the id must be Q1, Q2, … (the question's number) or case" % tag)
        if kid in headers:
            bad.append("%s: there are two headers with this id" % tag)
        h = {}
        for n, line in enumerate(body.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            m = re.match(r"^[-*+\s]*[*_`]*([A-Za-z][A-Za-z _-]*?)[*_`]*\s*:[*_`]*\s*(.*)$", line)
            if not m:
                bad.append("%s: line %d is not 'field: value'" % (tag, n))
                continue
            name = re.sub(r"[ -]+", "_", m.group(1).strip().lower())
            value = m.group(2).strip().strip("*_`").strip()
            if name in h:
                bad.append("%s: '%s' is given twice" % (tag, name))
            h[name] = value
        typ = (h.get("type") or "").lower()
        h["type"] = typ
        if typ not in KEY_TYPES:
            bad.append("%s: 'type' must be one of %s" % (tag, ", ".join(KEY_TYPES)))
            typ = None
        elif (typ == "case") != (kid == "case"):
            bad.append(
                "%s: the case's header is '<!-- key: case -->' and has type case; questions are Q1, Q2, …"
                % tag
            )
        need = KEY_COMMON + (KEY_REQUIRED[typ] if typ else ())
        for f in need:
            if (h.get(f) or "").lower() in KEY_EMPTY:
                bad.append("%s: '%s' is missing" % (tag, f))
        if typ:
            known = need + KEY_OPTIONAL[typ] + KEY_ANY
            for f in sorted(set(h) - set(known)):
                bad.append(
                    "%s: '%s' is not a field of a %s header (fields: %s)"
                    % (tag, f, typ, ", ".join(known))
                )
        for f in KEY_ANY + (KEY_OPTIONAL[typ] if typ else ()):
            if f in h and h[f].lower() in KEY_EMPTY:
                del h[f]
        if typ == "focused" and h.get("aspect"):
            h["aspect"] = h["aspect"].lower()
            if h["aspect"] not in FOCUSED_ASPECTS:
                bad.append("%s: 'aspect' must be one of %s" % (tag, ", ".join(FOCUSED_ASPECTS)))
        if typ == "focused" and h.get("basis"):
            if h["basis"].lower() != "yes":
                bad.append(
                    "%s: 'basis' is 'yes' on the round's basis question, otherwise left out" % tag
                )
            h["basis"] = h["basis"].lower()
        if h.get("reason", "").lower().replace(" ", "_") == "new_in_domain":
            h["reason"] = "new"  # the ledger knows one word for a topic's first appearance
        if bad:
            h["_bad"] = bad
            problems.extend(bad)
        if kid in headers:  # which of the two is meant cannot be told: neither is used
            headers[kid].setdefault("_bad", []).extend(b for b in bad if "two headers" in b)
        headers.setdefault(kid, h)
    return headers, problems


def key_headers(paths):
    """The key headers of a round's sealed files: ({id: header}, [problems], {file: [ids]})."""
    headers, problems, by_file = {}, [], {}
    for path in paths or []:
        name = os.path.basename(path)
        found, probs = parse_key_headers(read_text(path), name)
        problems.extend(probs)
        by_file[name] = list(found)
        for kid, h in found.items():
            if kid in headers:
                dup = "%s, key %s: another sealed file already has a header with this id" % (
                    name,
                    kid,
                )
                problems.append(dup)
                headers[kid].setdefault("_bad", []).append(dup)
                continue
            headers[kid] = h
    return headers, problems, by_file


TITLE_CHARS = 160


def round_title(text):
    """The title of a round made from what its case or question is about: a capital first, and, when it
    is too long, cut after a whole word."""
    text = " ".join(str(text or "").split())
    if len(text) > TITLE_CHARS:
        text = text[: TITLE_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:—–-(") + "…"
    # a name written with a small letter first stays ("pH 7.1", "mRNA")
    return text if re.match(r"\w*[A-Z]", text.split(" ")[0]) else text[:1].upper() + text[1:]


def fill_round_from_keys(rnd, sealed, plan=None):
    """Build the round record in place: every item of `rnd` that names a key ("key": "Q1") gets
    its topic, label, domain, stem summary, aspect and `retests` from that key's header, and the
    round gets the compact case, the selection reasons and, where it has none, a title and tags.
    A field the examiner did write wins and is listed under `overridden`. Raises CmeError, with
    every problem in one message, when a header an item names is missing or malformed.
    Returns None for a round that names no key (a round record written out in full)."""
    items = rnd.get("items") or []
    if not any(isinstance(it, dict) and it.get("key") for it in items):
        return None
    headers, header_problems, by_file = key_headers(sealed)
    planned = {
        c.get("topic"): c.get("domain")
        for c in (plan or {}).get("items") or []
        if isinstance(c, dict) and c.get("topic") and c.get("domain")
    }
    problems, filled, overridden, graded = [], [], [], set()
    for n, it in enumerate(items, 1):
        if not it.get("key"):
            if not it.get("topic"):
                problems.append(
                    'round.json, item %d: it has neither "key" (the id of its key header, '
                    'e.g. "Q1" or "case") nor a topic' % n
                )
            continue
        kid = key_id(it["key"])
        h = headers.get(kid)
        if h is None:
            problems.append(
                "round.json, item %d: no key header '<!-- key: %s -->' in %s (headers found: %s)"
                % (
                    n,
                    kid,
                    " or ".join(os.path.basename(p) for p in sealed or [])
                    or "the sealed files (none in the work folder)",
                    ", ".join(headers) or "none",
                )
            )
            continue
        if kid in graded:
            problems.append(
                "round.json, item %d: key %s is already used by an earlier item" % (n, kid)
            )
            continue
        graded.add(kid)
        if h.get("_bad"):
            problems.extend(h["_bad"])
            continue
        it["key"] = kid
        for f in KEY_ITEM_FIELDS:
            if f in it:
                if f in h and it[f] != h[f]:
                    overridden.append("%s.%s" % (kid, f))
            elif f in h:
                it[f] = h[f]
        if it.get("retests") is None:
            it.pop("retests", None)
        if "basis" in it:  # the round's basis question (rule 14): true on that item, else left out
            if it["basis"] is True or str(it["basis"]).lower() == "yes":
                it["basis"] = True
            else:
                del it["basis"]
        mark_pair(it, plan)
        it.setdefault("domain", planned.get(it["topic"]) or domain_of(it["topic"]))
        reasons = rnd.get("selection_reasons")
        if not isinstance(reasons, dict):
            reasons = rnd["selection_reasons"] = {}
        reasons.setdefault(it["topic"], h["reason"])
        if h["type"] == "case" and not rnd.get("case"):
            rnd["case"] = {f: h[f] for f in KEY_CASE_FIELDS if h.get(f)}
        filled.append(kid)
    if problems:
        die(
            "the round record cannot be built from the keys: "
            + "; ".join(problems)
            + ". Correct the header in the sealed file (references/standards.md, rule 9), or the "
            '"key" in round.json, and run save again. Nothing was recorded.'
        )
    planned_basis = (plan or {}).get("basis_question")
    if isinstance(planned_basis, dict) and not rnd.get(
        "basis"
    ):  # the plan's basis question, asked or skipped
        rnd["basis"] = {"why": planned_basis.get("why")}
    if (
        not rnd.get("case_format")
        and any(is_case(it) for it in items)
        and (plan or {}).get("case_format")
    ):
        rnd["case_format"] = plan["case_format"]
    case = rnd.get("case") if any(is_case(it) for it in items) else None
    if not rnd.get("title"):
        if case and case.get("presentation"):
            title = " — ".join(x for x in (case["presentation"], case.get("diagnosis")) if x)
        else:
            title = next((it["stem_summary"] for it in items if it.get("stem_summary")), None)
        rnd["title"] = round_title(title)
    if not rnd.get("tags"):
        rnd["tags"] = sorted({it["topic"] for it in items if it.get("topic")})
    if not rnd.get("summary"):
        rnd["summary"] = " ".join(str(x) for x in (rnd.get("key_learning") or [])[:2]) or rnd.get(
            "title"
        )
    out = {"filled": filled, "not_graded": [k for k in headers if k not in graded]}
    if overridden:
        out["overridden"] = overridden
    # a header nobody graded (the learner stopped before the case) cannot block the save
    known = {p for kid in graded for p in headers[kid].get("_bad", [])}
    out["warnings"] = [p for p in header_problems if p not in known]
    return out


def check_key_headers(paths, plan=None):
    """Check the key headers of sealed files before a round is played: ({file: [ids]}, [problems]).
    Every item needs a well-formed header; with `plan`, each file written must have as many
    headers of each type as the plan has items. The problems name files, keys and fields only."""
    headers, problems, by_file = key_headers(paths)
    for name, ids in by_file.items():
        if not ids and present_blocks(
            read_text(next(p for p in paths if os.path.basename(p) == name))
        ):
            problems.append(
                "%s: no key header; each item needs one ('<!-- key: Q1 -->' … '<!-- /key -->', "
                "references/standards.md rule 9)" % name
            )
    if plan:
        want = plan.get("counts") or {}
        have = {"mcqs": 0, "focused": 0, "case": 0}
        for h in headers.values():
            k = {"mcq": "mcqs", "focused": "focused", "case": "case"}.get(h.get("type"))
            if k:
                have[k] += 1
        written = {os.path.basename(p) for p in paths}
        for k, name in (("mcqs", "MCQ"), ("focused", "focused-question"), ("case", "case")):
            part = "sealed_case.md" if k == "case" else "sealed_questions.md"
            if part in written and int(want.get(k) or 0) != have[k]:
                problems.append(
                    "%s: the plan has %d %s item(s), the keys have %d header(s) of that type"
                    % (part, int(want.get(k) or 0), name, have[k])
                )
        problems.extend(_stems_again(headers, plan))
        # two levels (issue #81): an item on a planned topic names the sub-topic the plan gave it
        for c in plan.get("items") or []:
            sub = (c.get("subtopic") or {}).get("id") if isinstance(c, dict) else None
            if not sub:
                continue
            on = [
                (kid, h)
                for kid, h in headers.items()
                if h.get("topic") == c.get("topic") and not h.get("_bad")
            ]
            if on and not any(h.get("subtopic") == sub for _, h in on):
                problems.append(
                    "key %s: the plan gives topic %s the sub-topic %s; write 'subtopic: %s' in its header"
                    % (on[0][0], c["topic"], sub, sub)
                )
    problems.extend(rubric_problems(paths))
    texts = {os.path.basename(path): read_text(path) for path in paths or []}
    first = (plan or {}).get("claims_first") is True
    # an author who began before the form wrote none of it, and his round is prepared as it is
    formed = first and any(has_demands(text) for text in texts.values())
    for name, text in texts.items():
        if first:
            problems.extend(form_problems(text, name))
        problems.extend(demand_problems(text, name, stops=True, decides=formed))
    return by_file, problems


STEM_AGAIN = (4, 0.8)  # a stem of so many words, sharing this part of all their words with another


def _stems_again(headers, plan):
    """The items whose stem summary (a case: its presentation) is nearly that of an earlier item
    of the topic in the plan's `already_used`: a point asked again needs a new case. Compares the
    short line on record, so it finds a copied case and not one reworded."""

    def words(text):
        return set(re.findall(r"[^\W_]+", str(text or "").lower()))

    out, (least, part) = [], STEM_AGAIN
    for c in plan.get("items") or []:
        for kid, h in headers.items():
            if h.get("topic") != c.get("topic") or h.get("type") != c.get("slot"):
                continue
            new = words(h.get("presentation") if kid == "case" else h.get("stem_summary"))
            for x in c.get("already_used") or []:
                old = words(x.get("presentation") if kid == "case" else x.get("stem"))
                if len(new) >= least and len(new & old) >= part * len(new | old):
                    out.append(
                        "key %s: its %s is nearly that of an earlier item in already_used: write a "
                        "new case (another patient, setting and presentation)"
                        % (kid, "presentation" if kid == "case" else "stem_summary")
                    )
                    break
    return out


def _rubric_rows(body):
    """[(the line's number, what stands in it before the element, the element as written, its stage)] of a
    rubric block, in the order that numbers the elements."""
    out, stage = [], None
    for i, line in enumerate(body.splitlines()):
        bare = line.strip()
        bullet = RUBRIC_BULLET_RE.match(bare)
        text = bare[bullet.end() :] if bullet else bare
        m = RUBRIC_STAGE_RE.match(text)
        if m:
            stage, text = int(m.group(1)), m.group(2)
        text = text.strip().strip("#").strip()
        if text:
            out.append((i, line[: line.index(text)], text, stage))
    return out


def _element_and_step(text):
    """(the element, its step or "") of a line: the step follows the last " :: "; a line that only starts or
    ends with the separator is an element."""
    element, sep, step = text.rpartition(RUBRIC_STEP_SEP)
    return (element.strip(), step.strip()) if sep else (text, "")


def _as_demand(m, text):
    """The entry of a line written as a demand (`m`: RUBRIC_DO_RE's match of `text`): its `element`, `step`
    and `kind`, and of an action that counts its `support`, the claim ids, and `without`, what goes wrong
    without it; `lacks`, what of the two is not there; UNCONFIRMED, of one that the engine made optional. What
    goes wrong is looked for on both sides of the step, which the learner reads. None where it asks for nothing."""
    before, _, after = text[m.end() :].partition(RUBRIC_WITHOUT_SEP)
    if RUBRIC_STEP_SEP in before:
        (action, step), without = _element_and_step(before.strip()), after
    else:
        action, (without, step) = before, _element_and_step(after.strip())
    action, without = action.strip(), without.strip(" \t|")
    if not action:
        return None
    ids = [x for x in re.split(r"[\s,;]+", m.group(1)) if x]
    # with a claim beside it too: a source makes no demand of it
    chosen = OPTIONAL in map(str.lower, ids)
    fell = UNCONFIRMED in map(str.lower, ids)
    ids = [x for x in ids if x.lower() not in (OPTIONAL, UNCONFIRMED)]
    out = {"element": action, "step": step, "support": ids, "without": without}
    lacks = [k for k in ("support", "without") if not out[k]]
    if without and nothing_lost(without):
        lacks.append("without")
    decides = opens_with_decision(action)
    out["kind"] = OPTIONAL if (chosen or lacks) and not decides else ACTION
    out["lacks"] = [] if chosen and not decides else lacks
    if chosen:
        del out["without"]
    out[UNCONFIRMED] = fell and out["kind"] == OPTIONAL
    return {k: v for k, v in out.items() if v}


def parse_rubrics(text, where="sealed file"):
    """The rubric blocks of one sealed file: ({id: [{"element", "step"?, "either"?, "stage"?, and of a demand
    "kind", "support"?, "without"?, "lacks"?}]}, [problems]), the elements in the order written. An element's
    step is what follows its last " :: " (issue #749); a line that only starts or ends with the separator is an
    element. The problems name the file, the key and an element's number, never its words."""
    rubrics, problems = {}, []
    found = RUBRIC_RE.findall(text or "")
    if len(RUBRIC_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a rubric block is not closed, or its first line is not '<!-- rubric: Q1 -->' "
            "(or '<!-- rubric: case -->'); close each with '<!-- /rubric -->'" % where
        )
    for raw_id, body in found:
        kid = key_id(raw_id)
        if kid in rubrics:
            problems.append("%s, key %s: there are two rubric blocks with this id" % (where, kid))
            continue
        elements = []
        for n, (_, _, line, stage) in enumerate(_rubric_rows(body), 1):
            demand = RUBRIC_DO_RE.match(line)
            entry = _as_demand(demand, line) if demand else None
            if not entry:
                element, step = _element_and_step(line)
                entry = dict({"element": element}, **({"step": step} if step else {}))
            words = len(entry.get("step", "").split())
            if words > RUBRIC_STEP_MAX_WORDS:
                problems.append(
                    "%s, key %s: the step of rubric element %d is %d words: an action in at "
                    "most %d (references/standards.md rule 9)"
                    % (where, kid, n, words, RUBRIC_STEP_MAX_WORDS)
                )
            two = RUBRIC_EITHER_RE.match(entry["element"])
            rest = entry["element"][two.end() :].strip() if two else ""
            if rest and two.group(1) != two.group(2):
                entry.update(element=rest, either=[two.group(1), two.group(2)])
            elif RUBRIC_EITHER_OPEN_RE.match(entry["element"]):
                problems.append(
                    "%s, key %s: rubric element %d opens with 'either [' and not with two claims and "
                    "the decision, 'either [qc1, qc2]: …' (author_claims.md §3)" % (where, kid, n)
                )
            elif RUBRIC_DO_OPEN_RE.match(entry["element"]):
                problems.append(
                    "%s, key %s: rubric element %d opens with 'do [' and not with its claims and an "
                    "action, 'do [qc1, qc2]: …' (references/standards_rubric_claims.md)"
                    % (where, kid, n)
                )
            if stage:
                entry["stage"] = stage
            elements.append(entry)
        if not elements:
            problems.append(
                "%s, key %s: the rubric block has no elements (one expected element per line)"
                % (where, kid)
            )
        rubrics[kid] = elements
    return rubrics, problems


def rubric_problems(paths):
    """Rule 9, the rubric: every focused question and the case have a rubric block in their sealed
    file, with at least one element, outside the text to present; no block for an MCQ or for a
    key that has no header. Names files and keys only."""
    problems = []
    for path in paths or []:
        name, text = os.path.basename(path), read_text(path)
        headers = parse_key_headers(text, name)[0]
        rubrics, probs = parse_rubrics(text, name)
        problems.extend(probs)
        for kid, h in headers.items():
            if h.get("type") in RUBRIC_TYPES and kid not in rubrics:
                problems.append(
                    "%s, key %s: no rubric block ('<!-- rubric: %s -->', one expected element per "
                    "line, '<!-- /rubric -->'; references/standards.md rule 9)" % (name, kid, kid)
                )
        for kid in rubrics:
            if kid not in headers:
                problems.append(
                    "%s, key %s: a rubric block without a key header in the same file" % (name, kid)
                )
            elif headers[kid].get("type") == "mcq":
                problems.append(
                    "%s, key %s: an MCQ has no rubric block (its key is the correct option)"
                    % (name, kid)
                )
        for block in PRESENT_RE.findall(text) + BANK_RE.findall(text):
            if RUBRIC_OPEN_RE.search(block[1]):
                problems.append(
                    "%s: a rubric block sits inside the text to present or the results bank "
                    "(rule 1.2)" % name
                )
                break
    return problems


# what an author does about an action that is no demand as it stands
LACKS = {
    "support": "names no claim that supports it: open it with 'do [qc1]: …', the claims that say it should be "
    "taken in such a patient",
    "without": "does not say what goes wrong without it: write ' || <what>' after the action",
}
MAIN_LACKS = (
    "%s, key %s: rubric element %d is the main decision and %s. An item whose main decision has no support is "
    "not written: take another decision point (references/standards_rubric_claims.md)"
)
NO_MAIN = (
    "%s, key %s: no rubric element opens with 'the decision:': open the one that holds the item's main "
    "decision so, which is never optional (references/standards_rubric_claims.md)"
)
MAIN_BARE = (
    "%s, key %s: rubric element %d is the main decision of a question on %s and is not written as an action: "
    "'do [qc1]: the decision: … || <what goes wrong without it>'. One that no claim supports is not written: take "
    "another decision point (references/standards_rubric_claims.md)"
)


def has_demands(text):
    """Whether a rubric of a sealed file has a line in the form of an action (#939)."""
    return any(e.get("kind") for some in parse_rubrics(text)[0].values() for e in some)


def demand_problems(text, where, stops=False, decides=False):
    """What is wrong with the actions of a sealed file's rubrics (#939), each with how it is mended. `stops`:
    only what stops a round at `finish-prepare`, as a bad header does: a main decision without support, or one
    that nobody can tell. Any other action without is read as an optional one (_as_demand), which costs no
    second pass. `decides`: every rubric names its main decision, and one on something to do (DOING_ASPECTS) as an
    action or an `either`; else only a rubric that has an action names it. Names the file, the key and the
    element's number, never its words."""
    out, headers = [], parse_key_headers(text, where)[0] if decides else {}
    for kid, elements in parse_rubrics(text, where)[0].items():
        written = elements if decides else [e for e in elements if e.get("kind")]
        aspect = (headers.get(kid) or {}).get("aspect")
        main = main_elements(elements)
        named = [n for n in main if elements[n - 1].get("either")]
        named += [n for n in main if opens_with_decision(elements[n - 1]["element"])]
        if written and not named:
            out.append(NO_MAIN % (where, kid))
        for n in named if aspect in DOING_ASPECTS else ():
            if not (elements[n - 1].get("kind") or elements[n - 1].get("either")):
                out.append(MAIN_BARE % (where, kid, n, aspect))
        for n, e in enumerate(elements, 1):
            lacks = [LACKS[x] for x in e.get("lacks") or ()]
            if lacks and opens_with_decision(e["element"]):
                out.append(MAIN_LACKS % (where, kid, n, ", and ".join(lacks)))
            elif lacks and not stops:
                out.append(
                    "%s, key %s: rubric element %d is an action that %s; or make it optional, 'do [%s]: …' "
                    "(references/standards_rubric_claims.md)"
                    % (where, kid, n, ", and ".join(lacks), OPTIONAL)
                )
    return out


def optional_by_lack(texts):
    """What `finish-prepare` says of the actions in sealed files that lack support or what goes wrong (#939), as
    a count: they are read as optional, and no round goes back for them."""
    every = [e for t in texts for some in parse_rubrics(t)[0].values() for e in some]
    n = sum(1 for e in every if e.get("lacks") and e["kind"] == OPTIONAL)
    return [
        "%d action(s) of the rubrics name no claim that supports them, or do not say what goes wrong without "
        "them: read as optional, so they cost no mark (references/standards_rubric_claims.md)" % n
    ] * bool(n)


def form_problems(text, where):
    """Of a round written claims first, the rubric lines that half have the form of a demand (#939), which
    would be read as reasoning and could cost a mark: what goes wrong without `do [`, `do` or `optional` without
    the brackets, and `do [` after the line's first words."""
    out = []
    for kid, elements in parse_rubrics(text, where)[0].items():
        for n, e in enumerate(elements, 1):
            if e.get("kind") or RUBRIC_DO_OPEN_RE.match(e["element"]):
                continue  # a demand, or one that parse_rubrics says is out of form
            bare = RUBRIC_DO_BARE_RE.match(e["element"])
            bare = bare or RUBRIC_DO_INSIDE_RE.search(e["element"])
            if bare or RUBRIC_WITHOUT_SEP in e["element"] + e.get("step", ""):
                out.append(
                    "%s, key %s: rubric element %d is half written as an action: 'do [qc1, qc2]: <one action> || "
                    "<what goes wrong without it>', or 'do [%s]: <one action>' "
                    "(references/standards_rubric_claims.md)" % (where, kid, n, OPTIONAL)
                )
    return out


def support_cited(text):
    """[(key id, an element's number, whether it is the item's main decision, the claims that its rubric says
    support it)] of a sealed file: of the actions that count."""
    out = []
    for kid, elements in parse_rubrics(text)[0].items():
        main = main_elements(elements)
        for n, e in enumerate(elements, 1):
            if e.get("kind") == ACTION and e.get("support"):
                out.append((kid, n, n in main, e["support"]))
    return out


def without_support(text):
    """A sealed file without the claims that open its rubrics' actions: ids anywhere else in a rubric are
    against the rule."""

    def block(m):
        lines = m.group(0).splitlines(True)
        body_at = 1  # the block's own first line
        for i, before, line, _ in _rubric_rows(m.group(2)):
            demand = RUBRIC_DO_RE.match(line)
            if demand:
                lines[body_at + i] = before + line[demand.end() :] + "\n"
        return "".join(lines)

    return RUBRIC_RE.sub(block, text or "")


def made_optional(text, kid, number, fell=True):
    """A sealed file with element `number` of `kid`'s rubric made an optional one, its place and its step kept;
    the same text when there is no such action (one that accepts either of two positions is one), or it is the
    item's main decision, which is never optional. `fell`: its support did (UNCONFIRMED); else the round's checker
    ruled so, and why stands in the evidence file (#940)."""
    elements = parse_rubrics(text)[0].get(kid) or []
    if not 1 <= number <= len(elements) or number in main_elements(elements):
        return text
    e = elements[number - 1]
    if e.get("kind") != ACTION and not e.get("either"):
        return text

    def block(m):
        if key_id(m.group(1)) != kid:
            return m.group(0)
        lines = m.group(0).splitlines(True)
        i, before, _, _ = _rubric_rows(m.group(2))[number - 1]
        step = RUBRIC_STEP_SEP + e["step"] if e.get("step") else ""
        opened = "do [%s]" % (OPTIONAL + ", " + UNCONFIRMED if fell else OPTIONAL)
        lines[1 + i] = "%s%s: %s%s\n" % (before, opened, e["element"], step)
        return "".join(lines)

    return RUBRIC_RE.sub(block, text, count=0)


# What each field holds, for the table of references/standards.md (rule 9). The table there is
# printed by the repo's `maintain.py key-table` from the KEY_* definitions above and these notes;
# tests/test_standards.py fails when the two differ, so the rulebook cannot drift from what the
# engine reads.
KEY_FIELD_NOTES = {
    "type": "`mcq`, `focused` or `case`",
    "topic": "the blueprint ID (for a `new_in_domain` item, the one you chose)",
    "label": "the topic's label in the blueprint",
    "reason": "the plan's `reason_code` for the item, copied as it is",
    "stem_summary": "about ten words on what the stem asks, for the list of stems already used",
    "aspect": "one of " + ", ".join("`%s`" % a for a in FOCUSED_ASPECTS),
    "patient": 'age and sex ("74F")',
    "setting": 'where the case takes place ("ED")',
    "presentation": 'the presenting problem ("confusion after a marathon")',
    "diagnosis": "the final diagnosis",
    "twist": "what makes this case different from others on the topic",
    "domain": "the domain code, only when the topic ID does not start with it",
    "retests": "the plan's `retest_gap.id`, on an item written on that gap's decision point; "
    "otherwise leave the line out",
    "subtopic": "the plan's `subtopic.id`, where the blueprint has sub-topics for the topic (for a "
    "`new_in_domain` item, the sub-topic you wrote to); otherwise leave the line out",
    "basis": "`yes` on the one focused question written as the plan's `basis_question` (rule 14); "
    "otherwise leave the line out",
}
