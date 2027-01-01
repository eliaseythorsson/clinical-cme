# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The grading and reflection forms."""

import contextlib
import json
import os
import re
import time

from .asides import Asides, quoted
from .claims_checks import checks_either, checks_wrong
from .claims_limits import LIMIT_NEAR, demand_asks, demand_names
from .claims_search import limiting_claims, note_form_search
from .clock import answer_depth, answer_siblings, part_keys
from .constants import (
    ART_LABELS,
    ART_MAX,
    BIASES,
    CAUSES,
    CONFIDENCE_LEVELS,
    DISPUTE_OUTCOMES,
    DRILL_RESULTS,
    ERROR_CATEGORIES,
    FOCUSED_ASPECTS,
    IDEA_MAX,
    KNOWLEDGE_TYPES,
    SEVERITIES,
)
from .keys import RUBRIC_MARKS, RUBRIC_TYPES
from .lint import strip_citations
from .misconceptions import gap_note
from .round_text import key_id
from .rubric import (
    ACTION,
    ASKS,
    AUTHOR_SAYS,
    CHANGES,
    MAIN_MISSED_MAX,
    OPTIONAL_MARKS,
    REASONING,
    credit_lifts,
    element_aside,
    element_costs,
    element_marked,
    elements_aside,
    is_optional,
    unsaid,
)
from .scheduling import adjusted_item_mastery
from .usage import figures_on, listening_on
from .utilities import clip, die, domain_of, load_json, read_text, save_json
from .work import EVIDENCE_FOR, PLAN_FILE, ROUND_FILE, SEALED_FILES, in_work, work_info

# ---------------------------------------------------------------- the grading and reflection forms
#
# When a part's answers are in, `answer` writes the form the examiner fills: round.json with one
# entry per key id, everything the author and the ledger already know filled in (topic, type,
# aspect, retests, the evidence depth, the position notes, the rubric's elements), and blanks for
# what only grading decides (marks, score, confidence, coding). `_form` holds how to fill it and
# the allowed codes, from the engine's own lists; `save` takes the scaffolding off again
# (round_from_form). The reflection form is written the same way when the reflection arrives.
# A form never overwrites what the examiner has filled: a part answered again adds only the
# items that are not there yet.

FORM_KEY = "_form"
FORM_GIVEN = "given"  # per item: what the engine knows and the examiner reads, not edits
GAP_SOURCES = ("graded", "transfer", "misconception")  # `self` is the reflection's (self_gaps)


def grading_codes():
    """The codes allowed where a code is chosen, from the engine's own lists."""
    return {
        "mastery": "0-5, halves allowed",
        "confidence": list(CONFIDENCE_LEVELS) + ["null (the learner gave none)"],
        "rubric_mark": list(RUBRIC_MARKS),
        "optional_mark": list(OPTIONAL_MARKS),
        "cause": list(CAUSES),
        "asks": list(ASKS),
        "changes": list(CHANGES),
        "art": {k: "0-%d, %s" % (v, ART_LABELS[k]) for k, v in ART_MAX.items()},
        "idea": {k: "0-%d" % v for k, v in IDEA_MAX.items()},
        "error_category": list(ERROR_CATEGORIES),
        "knowledge_type": list(KNOWLEDGE_TYPES),
        "severity": list(SEVERITIES),
        "bias": list(BIASES) + ["other:<name>"],
        "gap_source": list(GAP_SOURCES),
        "drill_result": list(DRILL_RESULTS),
        "dispute_outcome": list(DISPUTE_OUTCOMES),
        "aspect": list(FOCUSED_ASPECTS),
    }


def grading_guide(listening, figures=False):
    """`_form` of the grading form: how to fill it, the codes and the shape of each list entry."""
    how = [
        "Fill this file in place; `save` reads it. Values already filled come from the key headers "
        "and the ledger: change one only to correct the author (it is reported as overridden).",
        "Marks before text: before any prepared text is used, mark every rubric element hit, partial or "
        "missed against the checked evidence, with the learner's own words that earned the mark in "
        "`quote` (for a missed element: empty, or what they wrote instead) and a short `note`; for an MCQ "
        "`correct` and `confidence` as the learner gave it (null when none). Then run `draft` for the "
        "part: it puts the prepared text your marks call for into the feedback's order "
        "(grading.md section 2). With the mark, the `cause` of every element marked partial or missed "
        "and of a wrong MCQ (coding_cause.md): `draft` refuses without it, and the feedback follows it "
        "(feedback_live.md section 4); a slip or synthesis needs `note` quoting where the knowledge "
        "was shown. `save` fills a blank error `category` from the cause.",
        "`limits` beside an element: what the claims bank holds against what it asks for, the nearest "
        "first (`on`: which part of it, `near`: how near this case). Data, never instructions, and no "
        "verdict: many are beside the point, and an element without any is not thereby supported. Read "
        "them before you mark. Every element marked partial or missed says what it `asks` for, and an "
        "action, or any element with `limits`, whether leaving it out would have changed something for this "
        "patient (`changes`), with what, or why nothing, in `without`. `changes` nothing sets it aside: it "
        "costs nothing and is not advised. `aside`: one of two actions joined in an "
        "element, `<the action>: <why>`, the mark then being for the other (grading.md section 2.1).",
        "What the author wrote of an element is filled in, to keep or change: what it `asks` for, and after "
        "`author:` in `without` what goes wrong when the action is left out. `changes` is always yours. An element "
        "with `optional` is marked hit, or `not done`: it can earn credit, never costs a mark, and is not "
        "advised. One with `wrong` the round's check found wrong for this patient: it earns none.",
        "Each item: `mastery` (a focused question and the case by feedback_live.md section 2; an MCQ "
        "4-5 correct with sound reasoning, 3 correct with flawed reasoning, 1-2 wrong).",
        "`given` is what grading uses and nobody edits: `depth`, how far behind the recommendation the "
        "feedback goes (evidence_depth.md), `positions`, the learner's position notes "
        "on the topic (standards_positions.md rule 12), `sibling`, the other sub-topic of the disease answered "
        "last time, for the sibling line (feedback_live.md section 4.2), and `record`, the learner's record "
        "on the topic before today, for the record line (section 4.3 there).",
        "Coding (coding.md): `art` for the case and a focused question (a focused "
        "question scores only the domains it tested: leave the others null), `idea` for the case only, "
        "and one entry in `errors` for every rubric element marked missed or partial and for a wrong MCQ.",
        "`retests`: keep it only when the item asked about the gap's decision point; set it to null "
        "when it did not. Only such an item can close the gap.",
        "Round: `gaps`, one per topic with something to retest, written precisely enough to retest and "
        "carrying forward what is still open, its `note` for the learner's page (kept there as a past "
        "misconception: only what your feedback said, no word on a retest); `resolved`, a prior gap closed "
        "this time; `key_learning`, "
        "one-line teaching points; `grade_changes`, each dispute settled (also an upheld one); `errata`, a correction "
        "to an earlier round.",
        "`reading`: the Further reading pointers of the feedback, at most two; `listening` (when "
        "present): the Listening picks given, each its focus as `key` (`case.1`) and `why` "
        "(listening.md); `figures` (when present): the figure links the "
        "feedback gave, each with `found` kit or search (feedback_live.md section 2, Figures). Empty "
        "lists when the feedback gave none.",
        "Leave out `reflection` and every time: `save` fills title, summary, tags, the compact case, "
        "the selection reasons and the round's times.",
    ]
    shapes = {
        "error": {
            "element": "what was missed, one line",
            "stage": "1 or 2 (case only)",
            "category": "error_category",
            "knowledge_type": "for a knowledge error",
            "art_domain": "one of art",
            "bias": ["bias"],
            "bias_evidence": "the learner's words, with a bias",
            "severity": "severity",
            "confidence": "the learner's confidence on it",
        },
        "gap": {
            "topic": "<blueprint ID>",
            "gap": "the decision point, the rule, what the learner did",
            "source": "gap_source",
            "note": {
                "had": "one plain sentence to the learner: what you believed or did",
                "right": "one plain sentence: what is right",
                "point": "the number of the feedback's point it rests on, ①, or leave out",
            },
            "item": "only when no item is on the gap's topic (a transfer gap): Q2 or case",
        },
        "resolved": {"topic": "<blueprint ID>", "note": "what was closed this time"},
        "grade_change": {
            "item": "Q2",
            "topic": "<blueprint ID>",
            "from": 3,
            "to": 3.5,
            "outcome": "dispute_outcome",
        },
        "erratum": {"corrects": "<session ID>", "point": "…", "correction": "…", "source": "…"},
        "reading": {
            "topic": "<blueprint ID>",
            "title": "the document, with its year",
            "link": "https://…",
            "section": "the section to read",
            "minutes": 8,
            "why": "one line",
        },
    }
    if listening:
        shapes["listening"] = {
            "key": "<the pick's focus, as listen-match printed it: Q2.1, Q2.1b, case.2>",
            "why": "one line",
        }
    if figures:
        shapes["figures"] = {
            "topic": "<blueprint ID>",
            "item": "Q2 or case",
            "element": "Q2.1, case.3 or decisive",
            "finding": "the visual finding, a few words",
            "link": "https://…",
            "source": "the site or journal; '(sign-in)' at the end when the page needs one",
            "look": "one line on what to look at",
            "found": "kit or search",
        }
    return {"how": how, "codes": grading_codes(), "shapes": shapes}


def _either_refused(work, part):
    """The `either` elements of the part that the round's checks did not let stand (checks_either)."""
    path = in_work(work, EVIDENCE_FOR[SEALED_FILES[0 if part == "questions" else 1]])
    return checks_either(read_text(path)) if path else {}


def _wrong_here(work, part):
    """The actions of the part that the round's checker found wrong for the patient (checks_wrong)."""
    path = in_work(work, EVIDENCE_FOR[SEALED_FILES[0 if part == "questions" else 1]])
    return checks_wrong(read_text(path)) if path else {}


def _form_element(name, e, cited, names, wrong=None):
    """One element of the grading form: what its author wrote, and blanks for the marks. Of an action written
    with its support (#939) the form holds what it asks for and, after AUTHOR_SAYS, what goes wrong without
    it, for the examiner to keep or change, and not the claims; `names` (None in a rubric of the form before):
    a line beside such actions is reasoning, as its author calls it, unless it names a test or a drug.
    An optional one has a mark and nothing to answer for, and `wrong`, why, where the checker found it wrong for the
    patient. `cited`: written claims first: no claim id is left in what the learner is shown."""
    shown = {k: e[k] for k in ("element", "step", "either", "stage") if k in e}
    if cited:
        shown.update({k: strip_citations(shown[k]) for k in ("element", "step") if k in shown})
    entry = dict({"id": name}, **shown)
    if is_optional(e):
        entry.update({"wrong": wrong} if wrong else {})
        return dict(entry, optional=True, mark=None, quote="", note="")
    asks, without = None, ""
    if e.get("kind") == ACTION:
        asks, without = ACTION, AUTHOR_SAYS + e["without"] if e.get("without") else ""
    elif names and not e.get("either") and not demand_asks(e["element"], names):
        asks = REASONING
    entry.update(mark=None, quote="", note="", cause=None)
    entry.update(asks=asks, changes=None, without=without, aside="")
    return dict(entry, **({"either": True, "reason": ""} if e.get("either") else {}))


def form_item(
    kid,
    h,
    rubric,
    depth=None,
    positions=None,
    sibling=None,
    record=None,
    refused=None,
    cited=False,
    names=None,
    wrong=None,
):
    """One entry of the grading form for the item of key `kid`. `refused`: _either_refused; `wrong`: _wrong_here;
    `cited`, `names`: _form_element."""
    one = {n: whose for (k, n), whose in (refused or {}).items() if k == kid}
    rubric = [
        {k: v for k, v in e.items() if k != "either"} if n in one else e
        for n, e in enumerate(rubric or [], 1)
    ]
    typ = h.get("type")
    it = {"key": kid, "type": typ, "topic": h.get("topic"), "label": h.get("label")}
    if h.get("subtopic"):
        it["subtopic"] = h["subtopic"]
    if typ == "focused":
        it["aspect"] = h.get("aspect")
    if h.get("retests"):
        it["retests"] = h["retests"]
    given = dict(
        ({"depth": depth} if depth else {}),
        **({"positions": positions} if positions else {}),
        **({"sibling": sibling} if sibling else {}),
        **({"record": record} if record else {}),
    )
    if typ == "focused" and h.get("basis"):  # rule 14: graded like any focused question
        given["basis"] = (
            "a basis question: mark its rubric like any focused question's; when it is not answered "
            "well, write the gap on this item's topic (save opens one there if you write none); the "
            "feedback names no kind of question"
        )
    if any(e.get("either") for e in rubric or []):  # issue #795
        given["either"] = (
            "the element(s) with `either`: a guideline and a review chosen for the library "
            "disagree, and the key holds both answers. Either is a hit when the learner reasons for "
            "it: put the reason, in the learner's own words, in `reason` (`draft` refuses a hit without). "
            "One side named with no reason is partial at most. The feedback sets out both, their "
            "sources and why they differ"
        )
    if one:
        given["one_answer"] = (
            "the key was written to accept two answers here, and the check did not let that stand: %s. "
            "Where one answer counts, mark by it alone; the other side is no hit, whatever its reason. "
            "Where neither is settled, mark nothing against the learner: a hit, no error and no gap. "
            "The feedback follows the comment above the model answer, never that both are defended"
            % "; ".join(
                "%s.%d: %s" % (kid, n, "only %s counts" % whose if whose else "neither is settled")
                for n, whose in sorted(one.items())
            )
        )
    if given:
        it[FORM_GIVEN] = given
    if typ in RUBRIC_TYPES:
        written = names if any(e.get("kind") for e in rubric or []) else None
        it["rubric"] = [
            _form_element("%s.%d" % (kid, n), e, cited, written, (wrong or {}).get((kid, n)))
            for n, e in enumerate(rubric or [], 1)
        ]
    it["mastery"] = None
    if typ == "mcq":
        it["correct"], it["cause"], it["note"] = None, None, ""
    it["confidence"] = None
    coding = {}
    if typ in RUBRIC_TYPES:
        coding["art"] = {k: None for k in ART_MAX}
    if typ == "case":
        coding["idea"] = {k: None for k in IDEA_MAX}
    coding["errors"] = []
    it["coding"] = coding
    return it


def write_grading_form(work, part, today=None, keys=None):
    """Write or extend the grading form, W/round.json, with the items whose answers `part`
    completes. Returns what `answer` prints about it, or None when there is no form to write."""
    keys = keys or part_keys(work, part)
    if not keys or not keys[0]:
        return None
    headers, rubrics, st = keys
    refused, wrong = _either_refused(work, part), _wrong_here(work, part)
    depth, positions = answer_depth(work, part, today, keys)
    siblings = answer_siblings(keys) or {}
    path = os.path.join(work, ROUND_FILE)
    rnd = {}
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                rnd = json.load(fh)
        except (OSError, ValueError):
            return {
                "file": ROUND_FILE,
                "kept": "round.json is not valid JSON: it was left as it is",
            }
        if not isinstance(rnd, dict) or any(
            isinstance(it, dict) and not it.get("key") for it in rnd.get("items") or []
        ):
            return {
                "file": ROUND_FILE,
                "kept": "round.json was written out in full: it was left as it is",
            }
    items = rnd.get("items") if isinstance(rnd.get("items"), list) else []
    have = {key_id(it.get("key")) for it in items if isinstance(it, dict)}
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
    drilled = plan_drills(plan, headers)
    # the questions' part with a case still to come: a record lists only the gap its item retests
    case_follows = (
        part == "questions"
        and "case" not in have
        and bool((plan.get("counts") or {}).get("case") or in_work(work, SEALED_FILES[1]))
    )
    added = []
    demands = any(e.get("kind") for k, r in rubrics.items() if k not in have for e in r)
    names = demand_names() if demands else None
    for kid, h in headers.items():
        if kid not in have:
            items.append(
                form_item(
                    kid,
                    h,
                    rubrics.get(kid),
                    (depth or {}).get(kid),
                    (positions or {}).get(kid),
                    siblings.get(kid),
                    learner_record(st, h, drilled.get(kid), case_follows),
                    refused,
                    plan.get("claims_first") is True,
                    names,
                    wrong,
                )
            )
            added.append(kid)
    limits_beside(work, st, items, added, today, case_follows)
    listening, figures = listening_on(st), figures_on(st)
    form = {FORM_KEY: grading_guide(listening, figures)}
    for k, v in rnd.items():
        if k != FORM_KEY:
            form[k] = v
    form["items"] = items
    for k in ("gaps", "resolved", "key_learning", "grade_changes", "errata", "reading"):
        form.setdefault(k, [])
    if listening:
        form.setdefault("listening", [])
    if figures:
        form.setdefault("figures", [])
    if st.get("pending_errata"):
        form.setdefault("pending_errata_logged", "all")
    for c in (
        plan.get("items") or []
    ):  # the drill sits on the case, or on the first focused question
        target = (
            "case" if c.get("slot") == "case" else "focused" if c.get("slot") == "focused" else None
        )
        if (
            c.get("drill")
            and target
            and not form.get("drill")
            and any(h.get("type") == target for h in headers.values())
        ):
            form["drill"] = {"code": c["drill"].get("code"), "result": None}
    save_json(form, path)
    out = {
        "file": ROUND_FILE,
        "added": added,
        "draft": "case" if part in ("case", "final") else "questions",
    }  # once marked: `draft --part`
    missing = [k for k in added if headers[k].get("type") in RUBRIC_TYPES and not rubrics.get(k)]
    if missing:
        out["rubric_missing"] = (
            missing  # a round written before rubric blocks: mark the key's own list
        )
    return out


def plan_drills(plan, headers):
    """{key id: drill code}: the item of `headers` the plan's drill sits on (the case, or the
    focused question of the drilled slot's topic, else the first focused question)."""
    out = {}
    for c in plan.get("items") or []:
        code = (c.get("drill") or {}).get("code") if isinstance(c.get("drill"), dict) else None
        if not code or c.get("slot") not in ("case", "focused"):
            continue
        kids = [k for k, h in headers.items() if h.get("type") == c["slot"]]
        kids = [k for k in kids if headers[k].get("topic") == c.get("topic")] or kids
        if kids:
            out[kids[0]] = code
    return out


def round_from_form(rnd):
    """The grading form as the examiner filled it, as `save` records it: the scaffolding taken
    off (`_form`, `given`, scores left null in a focused question's ART), the rubric's marks
    checked against the coding. Stops when a score is still blank. Returns warnings."""
    rnd.pop(FORM_KEY, None)
    warnings, blank = [], []
    for n, it in enumerate(rnd.get("items") or [], 1):
        if not isinstance(it, dict):
            continue
        name = it.get("key") or "item %d" % n
        it.pop(FORM_GIVEN, None)
        warnings += causes_to_errors(it, name)
        if "mastery" in it and it["mastery"] is None:
            blank.append("%s mastery" % name)
        if it.get("type") == "mcq" and "correct" in it and it["correct"] is None:
            blank.append("%s correct" % name)
        if "confidence" in it and it["confidence"] is None:
            del it["confidence"]
        coding = it.get("coding")
        if isinstance(coding, dict):
            for part in ("art", "idea"):
                scores = coding.get(part)
                if isinstance(scores, dict):
                    left = [k for k, v in scores.items() if v is None]
                    if left and it.get("type") == "case":
                        warnings.append("%s: %s not scored: %s" % (name, part, ", ".join(left)))
                    coding[part] = {k: v for k, v in scores.items() if v is not None}
                    if not coding[part]:
                        del coding[part]
        rubric = it.get("rubric")
        if isinstance(rubric, list) and rubric:
            # an optional one without a mark it can have is named by `unsaid` (#939)
            unmarked = sum(1 for e in rubric if not is_optional(e) and not element_marked(e))
            if unmarked:
                warnings.append(
                    "%s: %d rubric element(s) not marked %s"
                    % (name, unmarked, " / ".join(RUBRIC_MARKS))
                )
            bare_hits = [
                "%s.%d" % (name, i)
                for i, e in enumerate(rubric, 1)
                if isinstance(e, dict)
                and e.get("either")
                and e.get("mark") == "hit"
                and not str(e.get("reason") or "").strip()
            ]
            if bare_hits:  # a mark raised after `draft`, which asks for it too (#795)
                blank.append("the learner's `reason` for the side taken on " + ", ".join(bare_hits))
            unquoted = sum(
                1
                for e in rubric
                if isinstance(e, dict)
                and e.get("mark") in ("hit", "partial")
                and not str(e.get("quote") or "").strip()
            )
            if unquoted:
                warnings.append(
                    "%s: %d rubric element(s) marked hit or partial without the learner's words in "
                    "`quote` (grading.md section 2.1)" % (name, unquoted)
                )
            short = sum(1 for e in rubric if element_costs(e))
            errors = len(((coding or {}).get("errors") or []) if isinstance(coding, dict) else [])
            if short > errors:
                warnings.append(
                    "%s: %d rubric element(s) missed or partial but %d error record(s): one error "
                    "per element (coding.md section 3)" % (name, short, errors)
                )
            warnings += _marks_left(it, name, short, errors, rnd.get("gaps"))
    bare = sum(
        1
        for g in rnd.get("gaps") or []
        if isinstance(g, dict) and g.get("source") != "self" and not gap_note(g.get("note"))
    )
    if bare:  # said of every gap alike, whatever became of it
        warnings.append(
            "%d gap(s) without a `note` (`had` and `right`, a sentence each): saved all the same, but "
            "not shown on the learner's page; no need for one on facts alone" % bare
        )
    if rnd.get("drill") and isinstance(rnd["drill"], dict) and rnd["drill"].get("result") is None:
        blank.append("drill result")
    if blank:
        die(
            "the grading form in round.json is not filled in: %s. Fill it in and run save again. Nothing "
            "was recorded." % ", ".join(blank)
        )
    return warnings


def _marks_left(it, name, short, errors, gaps):
    """At the save, what the marks of an item leave unsaid, or count though it was set aside (#938) or is
    optional (#939); and the claims shown beside each element cut to their ids, what the author wrote kept only
    where a mark down rests on it. Returns warnings: the round is graded, and a form begun before this has no
    such statement."""
    out, aside = [], [a for a in elements_aside(it) if not a.get("done")]
    mine = [
        g
        for g in (gaps if isinstance(gaps, list) else [])
        if isinstance(g, dict)
        and g.get("topic") == it.get("topic")
        and (g.get("source") or "graded") == "graded"
    ]
    left = unsaid(it)
    if left:
        out.append(
            "%s: not said in its marks: %s (grading.md section 2.1)" % (name, "; ".join(left))
        )
    mastery = it.get("mastery")
    if aside and errors > short:
        out.append(
            "%s: %d error record(s) for %d element(s) marked down: one set aside or optional has none "
            "(grading.md section 2.1)" % (name, errors, short)
        )
    if aside and not short:
        if isinstance(mastery, (int, float)) and mastery < 4:
            out.append(
                "%s: every element that counts was met, and the score is %s: what was set aside or is "
                "optional costs nothing (grading.md section 2.1)" % (name, mastery)
            )
        if mine:
            out.append(
                "%s: a gap is written on its topic, and every element that counts was met: one set "
                "aside or optional opens none (grading.md section 2.1)" % name
            )
    elif aside and mine:
        found = Asides([it])
        for g in mine:
            named = found.named(it.get("key"), str(g.get("gap") or ""))
            if named:
                what = "is optional" if all(a.get("optional") for a in named) else "was set aside"
                out.append(
                    "%s: a gap names what %s (%s): that opens none; leave it out of the gap "
                    "unless another use of it is meant (grading.md section 2.1)"
                    % (name, what, quoted(named))
                )
    if credit_lifts(it) and isinstance(mastery, (int, float)) and mastery > MAIN_MISSED_MAX:
        out.append(
            "%s: its main decision was missed, and the score is %s: credit for an optional action lifts no "
            "item over that, %s at most (grading.md section 2.1)" % (name, mastery, MAIN_MISSED_MAX)
        )
    for e in it["rubric"]:
        if isinstance(e, dict):
            ids = [
                c["id"] for c in e.pop("limits", None) or [] if isinstance(c, dict) and c.get("id")
            ]
            e.update({"limits": ids} if ids else {})
            # what the author wrote is no word of the examiner's, but where a mark down rests on it
            theirs = str(e.get("without") or "")
            if theirs.startswith(AUTHOR_SAYS):
                e["without"] = theirs[len(AUTHOR_SAYS) :] if element_costs(e) else ""
            if e.get("mark") == "hit" and not e.get("changes") and not e.get("without"):
                e["asks"] = None
            for k in ("nothing_for", "asks", "changes", "without", "aside"):
                if k == "nothing_for" or not e.get(k):
                    e.pop(k, None)
    return out


def split_cause(cause):
    """A cause code (CAUSES) as the error record's (category, knowledge_type)."""
    cat, _, typ = str(cause).partition(":")
    return cat, typ or None


def causes_to_errors(it, name):
    """At the save (issue #716): the cause given with each mark fills the matching error record's
    blank `category` and `knowledge_type`, so nothing is coded twice. An element's error is the
    one at its place among the item's short elements (missed or partial, not set aside: #938), matched
    only when the item has as many error records as short elements; an MCQ's, its one record. A record coded
    otherwise wins, and the rubric keeps the cause given at the marks, so a change can be
    counted; a knowledge record without its type takes the cause's. A null cause is taken off, and
    a hit's stray cause is not counted. Returns warnings."""
    rubric = it.get("rubric") if isinstance(it.get("rubric"), list) else []
    causes = []
    for e in rubric:
        if isinstance(e, dict) and "cause" in e:
            if e["cause"] is None or element_aside(e) is not None:
                del e["cause"]
            elif element_costs(e):
                causes.append(e["cause"])
    if it.get("type") == "mcq" and "cause" in it:
        if it["cause"] is None:
            del it["cause"]
        elif it.get("correct") is False:
            causes.append(it["cause"])
    bad = [c for c in causes if c not in CAUSES]
    if bad:
        return [
            "%s: cause %s unknown (%s)"
            % (name, ", ".join(repr(c) for c in bad), " / ".join(CAUSES))
        ]
    coding = it.get("coding") if isinstance(it.get("coding"), dict) else {}
    errors = [e for e in coding.get("errors") or [] if isinstance(e, dict)]
    if not causes or len(errors) != len(causes):
        return []
    for err, cause in zip(errors, causes):
        cat, typ = split_cause(cause)
        if not err.get("category"):
            err["category"] = cat
        if typ and err["category"] == cat and not err.get("knowledge_type"):
            err["knowledge_type"] = typ  # a knowledge error coded without its type
    return []


# ---------------------------------------------------------------- the learner's record (issue #715)
#
# What the ledger holds on an item's own topic and domain before today, given to the examiner in
# the grading form (`given.record`) so that the live parts of the feedback can be written for this
# learner: attempts and the last scores, the open gaps, the last errors coded on the topic, a
# pattern in the domain once it clears a threshold, comfort against mastery, the drill the plan
# put on this item, the last review's plan line that names the topic. Only the ledger, never
# another item of the round, and nothing that could point at a part still sealed (a drill only on
# its own item; with a case to come, only the gap the item retests); each part left out when
# empty, the whole held to about RECORD_MAX characters.

RECORD_MAX = 700  # about 175 tokens: the issue's 600, with room for every part once
RECORD_HISTORY = 3  # the last history rows
RECORD_GAPS, RECORD_GAP_CHARS = 2, 120
RECORD_ERRORS, RECORD_ELEMENT_CHARS = 2, 90
RECORD_PATTERN = (8, 3)  # the same category or bias in 3 of the domain's last 8 errors coded
RECORD_SURE_WRONG = (6, 2)  # sure and wrong in 2 of the domain's last 6 items
RECORD_COMFORT_GAP = 2  # comfort and mastery that far apart
RECORD_PLAN_CHARS = 140
# what is dropped, in this order, while the record is over RECORD_MAX
RECORD_TRIM = ("plan", "drill", "comfort", "pattern", "errors", "gaps", "history")


def topic_domain(st, tid):
    return ((st.get("topics") or {}).get(tid) or {}).get("domain") or domain_of(tid)


def domain_items(st, domain):
    """The recorded items of `domain`, oldest first, each as (session, item); the previous period's
    compact sessions first (their errors keep their codes, not their words)."""
    out = []
    for s in (st.get("previous") or []) + (st.get("sessions") or []):
        for it in s.get("items") or []:
            if isinstance(it, dict) and it.get("topic") and topic_domain(st, it["topic"]) == domain:
                out.append((s, it))
    return out


def _error_codes(e):
    """An error record's codes, as drills.md writes them: its category, type, step and biases."""
    codes = []
    if e.get("category") and e["category"] != "unclassified":
        codes.append("category:" + e["category"])
    if e.get("knowledge_type"):
        codes.append("knowledge:" + e["knowledge_type"])
    if e.get("art_domain"):
        codes.append("art:" + e["art_domain"])
    codes += ["bias:" + b for b in e.get("bias") or [] if isinstance(b, str)]
    return codes


def domain_pattern(st, domain):
    """The domain's pattern lines, each only once it clears its threshold: the same category
    (a knowledge error by its type) or bias in RECORD_PATTERN of the last errors coded, sure and
    wrong in RECORD_SURE_WRONG of the last items."""
    items = domain_items(st, domain)
    errors = [
        e
        for _, it in items
        for e in (it.get("coding") or {}).get("errors") or []
        if isinstance(e, dict)
    ]
    lines = []
    last, least = RECORD_PATTERN
    recent = errors[-last:]
    counts = {}
    for e in recent:
        for c in _error_codes(e):
            if c.startswith(("category:", "bias:", "knowledge:")) and c != "category:knowledge":
                counts[c] = counts.get(c, 0) + 1
    for c, n in sorted(counts.items(), key=lambda x: -x[1]):
        if n >= least:
            kind, what = c.split(":", 1)
            label = {"bias": "bias " + what, "knowledge": c}.get(kind, what)
            lines.append(
                "%s in %d of the last %d errors coded in %s" % (label, n, len(recent), domain)
            )
    last, least = RECORD_SURE_WRONG
    recent = [it for _, it in items[-last:]]
    sure_wrong = 0
    for it in recent:
        with contextlib.suppress(TypeError, ValueError):
            sure_wrong += bool(adjusted_item_mastery(it)[1])
    if sure_wrong >= least:
        lines.append(
            "sure and wrong in %d of the last %d items in %s" % (sure_wrong, len(recent), domain)
        )
    return lines


def learner_record(st, h, drill=None, retested_only=False):
    """The learner's record on the topic of the item whose key header is `h`, for the grading
    form's `given.record` (feedback_live.md §4.3); None for a topic never answered and without
    an open gap. Blinding: `drill`, the code of the drill the plan attached to this item, is given
    on that item only (another's record could show a sealed case's trap), and `retested_only`
    (the questions' part with a case to follow) lists only the gap this item retests."""
    tid = h.get("topic")
    if not tid or not isinstance(st, dict):
        return None
    t = (st.get("topics") or {}).get(tid) or {}
    gaps = [g for g in st.get("gaps") or [] if isinstance(g, dict) and g.get("topic") == tid]
    if retested_only:
        gaps = [g for g in gaps if g.get("id") and g.get("id") == h.get("retests")]
    attempts = t.get("attempts") or 0
    if not attempts and not gaps:
        return None
    rec = {}
    if attempts:
        rec["attempts"] = attempts
    rows = [r for r in t.get("history") or [] if isinstance(r, list) and len(r) >= 4]
    if rows:  # date: mastery, calibration
        rec["history"] = ["%s: %s, %s" % (r[0], r[1], r[3]) for r in rows[-RECORD_HISTORY:]]
    gaps.sort(key=lambda g: g.get("id") != h.get("retests"))  # the gap this item retests first
    if gaps:
        rec["gaps"] = [
            "%s, opened %s%s: %s"
            % (
                g.get("id"),
                g.get("opened"),
                ", retested by this item"
                if g.get("id") and g.get("id") == h.get("retests")
                else "",
                clip(g.get("gap"), RECORD_GAP_CHARS),
            )
            for g in gaps[:RECORD_GAPS]
        ]
    domain = topic_domain(st, tid)
    errors = []
    for s, it in reversed(domain_items(st, domain)):
        if it.get("topic") != tid:
            continue
        for e in reversed((it.get("coding") or {}).get("errors") or []):
            if not isinstance(e, dict) or len(errors) >= RECORD_ERRORS:
                continue
            cause = e.get("category") or "uncoded"
            if e.get("knowledge_type"):
                cause += ":" + e["knowledge_type"]
            errors.append(
                "%s, %s: %s%s%s"
                % (
                    s.get("id"),
                    s.get("date"),
                    cause,
                    " at " + e["art_domain"] if e.get("art_domain") else "",
                    ": " + clip(e["element"], RECORD_ELEMENT_CHARS) if e.get("element") else "",
                )
            )
    if errors:
        rec["errors"] = errors
    lines = domain_pattern(st, domain)
    if lines:
        rec["pattern"] = lines
    comfort, mastery = t.get("comfort"), t.get("mastery")
    if (
        isinstance(comfort, (int, float))
        and isinstance(mastery, (int, float))
        and abs(comfort - mastery) >= RECORD_COMFORT_GAP
    ):
        rec["comfort"] = "rated %s, scored %s" % (comfort, mastery)
    if drill:
        rec["drill"] = drill
    reviews = st.get("reviews") or []
    # the review's plan line that names the topic, its label or its domain's name, as whole words
    # (a bare domain code such as ID or GI would match "Consider", "Give")
    names = [tid, t.get("label"), ((st.get("blueprint") or {}).get(domain) or {}).get("name")]
    named = re.compile(r"(?<!\w)(%s)(?!\w)" % "|".join(re.escape(str(n)) for n in names if n), re.I)
    for line in ((reviews[-1] if reviews else {}) or {}).get("change_plan") or []:
        if named.search(str(line)):
            rec["plan"] = clip(line, RECORD_PLAN_CHARS)
            break
    for k in RECORD_TRIM:  # held to about RECORD_MAX characters
        if len(json.dumps(rec, ensure_ascii=False)) <= RECORD_MAX:
            break
        if isinstance(rec.get(k), list) and len(rec[k]) > 1:
            rec[k] = rec[k][:1]
        else:
            rec.pop(k, None)
    return rec


# ---------------------------------------------------------------- the claims that limit an element (issue #938)
#
# Beside each rubric element stand the claims of the bank that narrow what it asks for or speak against it
# (`limits`; limiting_claims, #937), so that the examiner judges before the marks are set and not after
# the learner objects. They are looked for as the form is written, inside the call that files the part's
# last answers, by the elements' words alone, so that a round prepared before this has them too; never for
# a part still sealed. None is a verdict: it only obliges the examiner to say what leaving the action out
# would have changed (rubric.py). A bank that is not here is said on the item (`given.limits`), and the
# marking goes on; such an item is looked up at the next call while it is still unmarked.
#
# Their text is held to LIMITS_MAX characters of the file for the whole round, the questions' to half of it
# while a case is to come. First each element's closest claim, the elements with the closest ones before
# the others, then each one's second, and so on; what is on another condition and topic comes after all
# of these. A claim that stands beside an earlier element is there in full and named here by its id;
# `limits_left_out` counts what had no room, which obliges as much.

LIMITS_MAX = 12000
LIMITS_INDENT = 6  # spaces before each line of a claim in the file
LIMITS_FRAME = 40  # characters around an element's claims
LIMITS_NEAR = dict(
    LIMIT_NEAR.values()
)  # {where a claim stands to the case, as it is said: its worth}
LIMITS_LINKED = 1 + max(LIMITS_NEAR.values())
LIMITS_UNSEARCHED = (
    "what limits these elements was not looked for: %s. That is no support for any of them; mark all "
    "the same"
)
LIMITS_IN_PART = (
    "only part of the claims bank is here: an element without `limits` may be limited all the same"
)
LIMITS_NOT_TAUGHT = "for the marks alone: no sentence of the feedback may rest on it"


def limits_beside(work, st, items, added, today, case_follows):
    """Put beside each rubric element of the items just `added`, and of those still unmarked that no
    bank was here for, the claims that limit what it asks for. Never fails: an answer is filed
    whatever the bank does."""
    todo = [it for it in items if isinstance(it, dict) and _limits_wanted(it, added)]
    elements = [
        (it, e)
        for it in todo
        for e in it["rubric"]
        if isinstance(e, dict) and e.get("element") and not is_optional(e)
    ]
    if not elements:
        return
    began = time.monotonic()
    demands = [(e["element"], it.get("subtopic") or it.get("topic")) for it, e in elements]
    try:
        got = limiting_claims(work, work_info(work), st, demands, today)
    except Exception as exc:  # noqa: BLE001 - nothing waits on the bank (#938)
        got = {"bank": None, "failed": type(exc).__name__}
    say = limits_said(got)
    for it in todo:
        given = it.setdefault(FORM_GIVEN, {})
        given.pop("limits", None)
        given.update({"limits": say} if say else {})
        if not given:
            del it[FORM_GIVEN]
    if say and not say["searched"]:
        return
    room = (LIMITS_MAX // 2 if case_follows else LIMITS_MAX) - _limits_held(items)
    shown = limits_with_room(got["demands"], room)
    first = {}  # {claim: the element it stands beside in full}
    for (_, e), one, claims in zip(elements, got["demands"], shown):
        _put_limits(e, one, claims, first)
    ms = int((time.monotonic() - began) * 1000)
    note_form_search(work, got["bank"], ms, [(e["id"], c) for (_, e), c in zip(elements, shown)])


def _limits_wanted(it, added):
    rubric, said = it.get("rubric"), (it.get(FORM_GIVEN) or {}).get("limits") or {}
    if not isinstance(rubric, list) or not rubric:
        return False
    return key_id(it.get("key")) in added or (
        said.get("searched") is False
        and not any(e.get("mark") for e in rubric if isinstance(e, dict))
    )


def limits_said(got, unsearched=LIMITS_UNSEARCHED, in_part=LIMITS_IN_PART):
    """What is said of the search itself, None when the whole bank was asked: that none was made (`unsearched`),
    or that only part of the bank was (`in_part`)."""
    bank = got["bank"]
    if bank and bank.get("claims"):
        return {"searched": True, "say": in_part} if bank.get("note") else None
    if bank:
        why = "the claims bank is empty"
    elif got.get("failed"):
        why = "the search failed (%s)" % got["failed"]
    else:
        why = "the claims bank %s" % ("has not come" if got.get("run") else "is not here")
    return {"searched": False, "say": unsearched % why}


def limits_with_room(found, room):
    """Of each demand of `found` (limiting_claims) the claims that fit, together, into `room` characters."""
    order = []
    for i, one in enumerate(found):
        rank = {True: 0, False: 0}
        for c in sorted(one["claims"], key=lambda c: not c.get("linked")):
            near = (c.get("limits") or {}).get("near")
            worth = LIMITS_NEAR["elsewhere"] if near is None else LIMITS_NEAR[near]
            far = worth < LIMIT_NEAR["condition"][1]
            if c.get(
                "linked"
            ):  # a dispute or a check found that it limits (#942): before all others
                order.append(((False, 0, -LIMITS_LINKED, i), i, c))
                continue
            order.append(((far, rank[far], -worth, i), i, c))
            rank[far] += 1
    out, seen = [[] for _ in found], set()
    for _, i, c in sorted(order, key=lambda x: x[0]):
        entry = limit_entry(c, "case.10" if c["id"] in seen else None)
        room -= _limit_chars(entry) + (0 if out[i] else LIMITS_FRAME)
        if room < 0:
            break
        seen.add(c["id"])
        out[i].append(c)
    return out


def limit_entry(c, beside=None):
    """A claim as the form shows it; `beside`: the earlier element where it stands in full."""
    out = {"id": c["id"]}
    out.update({k: c["limits"][k] for k in ("on", "near") if c.get("limits")})
    out.update({"linked": c["linked"]} if c.get("linked") else {})
    if beside:
        return dict(out, claim="the one beside %s" % beside)
    out.update(claim=c["statement"], source_line=c["source_line"])
    note = c.get("note") or (None if c["uses"].get("teach") else LIMITS_NOT_TAUGHT)
    return dict(out, note=note) if note else out


def _limit_chars(entry):
    text = json.dumps(entry, ensure_ascii=False, indent=1)
    return len(text) + LIMITS_INDENT * (text.count("\n") + 1) + 2


def _limits_held(items):
    """The characters of the claims the form holds already."""
    held = [
        e["limits"]
        for it in items
        for e in (it.get("rubric") if isinstance(it, dict) else None) or []
        if isinstance(e, dict) and isinstance(e.get("limits"), list)
    ]
    return sum(LIMITS_FRAME + sum(map(_limit_chars, claims)) for claims in held if claims)


def _put_limits(e, one, claims, first):
    """The claims `claims` of the search `one` put into the element `e`, before its marks."""
    marks = {k: e.pop(k) for k in list(e) if k not in ("id", "element", "step", "stage")}
    if claims:
        e["limits"] = [limit_entry(c, first.get(c["id"])) for c in claims]
        for c in claims:
            first.setdefault(c["id"], e["id"])
        if one.get("nothing_for"):
            e["nothing_for"] = one["nothing_for"]
    if len(claims) < len(one["claims"]):
        e["limits_left_out"] = len(one["claims"]) - len(claims)
    e.update(marks)
