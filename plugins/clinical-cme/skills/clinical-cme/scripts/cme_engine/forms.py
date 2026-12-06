# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The grading and reflection forms."""

import json
import os

from .clock import answer_depth, answer_siblings, part_keys
from .constants import (
    ART_LABELS,
    ART_MAX,
    BIASES,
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
from .round_text import key_id
from .usage import figures_on, listening_on
from .utilities import die, load_json, save_json
from .work import PLAN_FILE, ROUND_FILE, in_work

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
        "(grading.md section 2).",
        "Each item: `mastery` (a focused question and the case by feedback_guide.md section 2; an MCQ "
        "4-5 correct with sound reasoning, 3 correct with flawed reasoning, 1-2 wrong).",
        "`given` is what grading uses and nobody edits: `depth`, how far behind the recommendation the "
        "feedback goes (evidence_depth.md), `positions`, the learner's position notes "
        "on the topic (standards_positions.md rule 12), and `sibling`, the other sub-topic of the disease answered "
        "last time, for the sibling line (feedback_guide.md section 4.2).",
        "Coding (coding.md): `art` for the case and a focused question (a focused "
        "question scores only the domains it tested: leave the others null), `idea` for the case only, "
        "and one entry in `errors` for every rubric element marked missed or partial and for a wrong MCQ.",
        "`retests`: keep it only when the item asked about the gap's decision point; set it to null "
        "when it did not. Only such an item can close the gap.",
        "Round: `gaps`, one per topic with something to retest, written precisely enough to retest and "
        "carrying forward what is still open; `resolved`, a prior gap closed this time; `key_learning`, "
        "one-line teaching points; `grade_changes`, each dispute settled (also an upheld one); `errata`, a correction "
        "to an earlier round.",
        "`reading`: the Further reading pointers of the feedback, at most two; `listening` (when "
        "present): the Listening picks, up to two per topic; `figures` (when present): the figure links the "
        "feedback gave, each with `found` kit or search (feedback_guide.md section 2, Figures). Empty "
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
            "topic": "<blueprint ID>",
            "link": "https://open.spotify.com/episode/<22 letters and digits>",
            "show": "…",
            "title": "…",
            "minutes": 52,
            "why": "one line",
            "source": "kit or search",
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


def form_item(kid, h, rubric, depth=None, positions=None, sibling=None):
    """One entry of the grading form for the item of key `kid`."""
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
    )
    if typ == "focused" and h.get("basis"):  # rule 14: graded like any focused question
        given["basis"] = (
            "a basis question: mark its rubric like any focused question's; when it is not answered "
            "well, write the gap on this item's topic (save opens one there if you write none)"
        )
    if given:
        it[FORM_GIVEN] = given
    if typ in RUBRIC_TYPES:
        it["rubric"] = [
            dict({"id": "%s.%d" % (kid, n)}, **dict(e, mark=None, quote="", note=""))
            for n, e in enumerate(rubric or [], 1)
        ]
    it["mastery"] = None
    if typ == "mcq":
        it["correct"] = None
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
    added = []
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
                )
            )
            added.append(kid)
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
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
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
            marks = [e.get("mark") if isinstance(e, dict) else None for e in rubric]
            unmarked = sum(1 for m in marks if m not in RUBRIC_MARKS)
            if unmarked:
                warnings.append(
                    "%s: %d rubric element(s) not marked %s"
                    % (name, unmarked, " / ".join(RUBRIC_MARKS))
                )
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
            short = sum(1 for m in marks if m in ("partial", "missed"))
            errors = len(((coding or {}).get("errors") or []) if isinstance(coding, dict) else [])
            if short > errors:
                warnings.append(
                    "%s: %d rubric element(s) missed or partial but %d error record(s): one error "
                    "per element (coding.md section 3)" % (name, short, errors)
                )
    if rnd.get("drill") and isinstance(rnd["drill"], dict) and rnd["drill"].get("result") is None:
        blank.append("drill result")
    if blank:
        die(
            "the grading form in round.json is not filled in: %s. Fill it in and run save again. Nothing "
            "was recorded." % ", ".join(blank)
        )
    return warnings
