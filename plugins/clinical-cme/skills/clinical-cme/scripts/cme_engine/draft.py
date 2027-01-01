# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The draft: prepared text by the marks (ADR 0009)."""

import json
import os
import re

from .asides import Asides, quoted
from .card_readings import card_has_figure
from .cards import CARD_RE, card_verdict, round_cards, work_flashcards_on
from .claims_checks import CHECKS_HEADER, EXPERT_MARK, checks_experts, checks_flags
from .clock import answer_blocks, read_times, stamp, stamp_time
from .constants import CAUSES
from .forms import FORM_GIVEN
from .keys import RUBRIC_STEP_MAX_WORDS, key_headers
from .lint import (
    ABBREVIATION_RE,
    BLOCK_DEEPER,
    KIT_LISTENING,
    KIT_READING,
    ROMAN_RE,
    VERIFY_MARK_RE,
    block_id,
    block_sentences,
    citation_ids,
    common_abbreviations,
    figure_section,
    final_kit,
    is_hood_block,
    key_prose,
    kit_section,
    parse_blocks,
    strip_citations,
    under_the_hood_expected,
)
from .prepared import EVIDENCE_BLOCK_RE, STATUS_RE, contradicted_keys
from .round_text import key_id
from .rubric import (
    MAIN_MISSED_MAX,
    UNCONFIRMED_WHY,
    credit_lifts,
    element_costs,
    element_marked,
    element_part_aside,
    elements_aside,
    elements_counted,
    elements_shown,
    is_optional,
    unsaid,
)
from .utilities import CmeError, die, load_json, read_text
from .work import (
    ANSWERS_FILE,
    DRAFT_ITEMS_DIR,
    EVIDENCE_FOR,
    FEEDBACK_FILE,
    FEEDBACK_QUESTIONS_FILE,
    KIT_FOR,
    PLAN_FILE,
    ROUND_FILE,
    SEALED_FILES,
    current_ledger,
    in_work,
    job,
    work_info,
)

# ---------------------------------------------------------------- the draft: prepared text by the marks
#
# ADR 0009: the feedback is assembled from text written and source-checked when the round was
# prepared (the kits' blocks, rule 8) and adapted live to the answer. Once the examiner has marked
# the grading form, `draft` puts the blocks the marks call for into the feedback's order, with the
# answer step by step as marked and the parts only the answer can prompt left as [live: …]. The
# examiner writes those, sends each finished block as it stands unless grading.md §2.3 names a
# reason, and sends the result. `save` then compares the
# blocks offered with the feedback as sent and records, in the session document only, which were
# used as prepared, changed or left out (prepared_feedback).
#
# Issue #749: a message teaches each point once. An element answered well has its step line and
# nothing more; an element marked down is a numbered teaching point, the only place its rule is
# explained, and its step line sends there ("→ ①"). Elements whose teaching blocks rest on the same
# claims are one point, and a sentence whose claims an earlier block of the message already
# carries gets a `repeat` line above its block.

DRAFT_FILES = {"questions": "draft_questions.md", "final": "draft.md"}
DRAFT_SENT = {"draft_questions.md": FEEDBACK_QUESTIONS_FILE, "draft.md": FEEDBACK_FILE}
DRAFT_MESSAGE = {"draft_questions.md": "questions_feedback", "draft.md": "feedback"}  # its stamp
DRAFT_PARTS = ("questions", "case", "all")
MARK_SIGNS = {"hit": "\u2713", "partial": "\u25d0", "missed": "\u2717"}
BLOCKS_LINE_RE = re.compile(r"^[ \t>*_`-]*Blocks[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
BLOCK_REF_RE = re.compile(r"\b(Q[1-9][0-9]?|case)(?:\.(\d+))?[ \t]+([a-z]+)\b", re.I)
LEFTOVER_RE = re.compile(r"<!--\s*/?\s*(?:block|draft|notes|check|repeat|piece)\b|\[live:", re.I)

# The final message in pieces (#928, #929): its draft is written whole, with every mark and cause in, so its
# words, its order and its `repeat` lines are those of one message. A `piece` line only says where it
# is cut to be sent as it is written (`turn --sent --piece`); the log's copy is the pieces joined.
PIECE_RE = re.compile(r"^<!-- piece: (.+) -->\n", re.M)
PIECE_CASE = "case-steps"  # the names `--piece` takes; a question's is its key id
PIECE_POINTS = "case-points"
PIECE_CLOSING = "closing"


def piece_line(name):
    return "<!-- piece: %s -->" % name


def final_pieces(work):
    """[(name, its text)] of the final draft as it is cut (PIECE_RE), in order; [] when none is
    written or it goes out as one message. What stands above the first line (the glossary line)
    goes with the first."""
    path = in_work(work, DRAFT_FILES["final"])
    cut = PIECE_RE.split(read_text(path)) if path else [""]
    return list(zip(cut[1::2], cut[2::2]))


def case_points(work):
    """{the number a step of the case sends to: the elements its point is about} as the final draft
    numbers them now."""
    points = dict(final_pieces(work)).get(PIECE_POINTS) or ""
    return {
        n: re.findall(r"case\.\d+", said)
        for n, said in re.findall(r"^\[live: point (\S+) of case \(([^)]*)\)", points, re.M)
    }


def live(what):
    return "[live: %s]" % what


def evidence_flags(text):
    """{block id: [(claim number, status)]} for the claims of an evidence file that are not
    confirmed and name the prepared blocks that state them (`**Blocks:**`, evidence_check.md §4)."""
    flags = {}
    text = text or ""
    starts = list(EVIDENCE_BLOCK_RE.finditer(text))
    for i, m in enumerate(starts):
        block = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        status = STATUS_RE.search(block)
        refs = BLOCKS_LINE_RE.search(block)
        if not status or not refs:
            continue
        st = status.group(1).strip(" \t*_`").lower()
        if st.startswith("confirmed"):
            continue
        n = re.match(r"#{2,4}[ \t]+(\d+)", m.group(0))
        for kid, el, kind in BLOCK_REF_RE.findall(refs.group(1)):
            flags.setdefault(
                block_id(key_id(kid), int(el) if el else None, kind.lower()), []
            ).append((n.group(1) if n else "?", st.split(".")[0][:40]))
    return flags


def keys_read_once(work, sealed):
    """The keys of a part whose prose states a dose, a threshold or another figure, when no claims check
    vouches for two readings of it (#773): a part without the three checks of a round prepared claims
    first, whose own findings name such keys (claims_checks.py). Item ids only."""
    path, evidence = in_work(work, sealed), in_work(work, EVIDENCE_FOR[sealed])
    if not path or (evidence and read_text(evidence).startswith(CHECKS_HEADER)):
        return []
    return [
        kid
        for kid, prose in key_prose(read_text(path)).items()
        if card_has_figure({"cloze": prose})
    ]


def flag_line(flag):
    """A flag above a block: a claims-first check line as written (`checks_flags`), or the evidence
    checker's (claim number, status)."""
    if isinstance(flag, str):
        return flag
    return "<!-- check: claim %s of the evidence file is %s: correct or qualify it here -->" % flag


STEPS_TITLE = {"focused": "**The answer, step by step**", "case": "**The case, step by step**"}
POINTS_TITLE = "**What to take from it**"
POINT_SIGNS = "".join(chr(c) for c in range(0x2460, 0x2474))  # ① … ⑳
# a rubric written before steps (issue #749), or an element the author gave none
STEP_LIVE = 'this step as an action, in at most %d words, from the element: "%s"'
# a slip is no teaching point: its one line sits on its step (feedback_live.md §4)
SLIP_LIVE = "the slip in one line: name it and state the right value or step"
# the order of the teaching points: a miss before a partial; then a wrong belief (a rule misapplied
# or outdated) before reasoning that turned, a rule not known, a request not made and a figure;
# then the rubric's order. The examiner moves an unsafe or confident error first.
CAUSE_RANK = {
    "knowledge:misapplied": 0,
    "knowledge:outdated": 0,
    "synthesis": 1,
    "knowledge:missing": 2,
    "unclassified": 2,
    "data_gathering": 3,
    "knowledge:numeric": 4,
}
POINT_LIVE = (
    "point %s of %s (%s): its heading is the rule in one sentence, then the learner's own words "
    "and what they show; this is the only place the rule is explained%s"
)
POINT_SHARED = (
    "; these elements rest on the same claims, so they are one point: split it only if they are "
    "separate decisions"
)
POINTS_ORDER_LIVE = (
    "the points most important first: move an unsafe or confident error to the top, and renumber "
    "the arrows on the steps to match"
)
REPEAT_LINE = (
    "<!-- repeat: %d of this block's %d cited sentences rest on claims already stated in %s "
    "(%s): say here only what is new -->"
)
# an element a guideline and an endorsed review answer differently (#795)
EITHER_LIVE = (
    "the two positions: which one the answer took, that both are defended, each with its source, and "
    "why they differ (the block above holds the facts)"
)
# the last line of a prepared block that rests on a review or another tier 3 source (#794): written
# here, from the claims, so that no author can leave it out
EXPERT_LINE_RE = re.compile(r"\n+\*%s: [^*\n]+\*\Z" % EXPERT_MARK)
MODEL_ANSWER_WORDS = 60  # an answer line is shorter; a block prepared as a full plan is cut
MODEL_LONG_LIVE = (
    "the block below was prepared as a full model answer: send only the %s in one or two "
    "sentences; the steps carry the plan and the points its reasons"
)


def point_sign(n):
    """The number of the n-th teaching point of an item as the feedback writes it: ①, ②, …"""
    return POINT_SIGNS[n - 1] if 1 <= n <= len(POINT_SIGNS) else "(%d)" % n


def teaching_points(it, cites=None):
    """The teaching points of a focused question or the case (issue #749): [[element number, …]],
    most important first (CAUSE_RANK). Every element that costs a mark belongs to one, a slip apart
    (its line sits on its step); elements whose teaching blocks share at least half of
    the claims of the one that cites fewer are one point (`cites`: {block id: [(sentence, ids)]})."""
    kid = it.get("key")
    groups = []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not element_costs(e) or e.get("cause") == "slip":
            continue
        ids = {i for _, got in (cites or {}).get(block_id(kid, n, "teach")) or [] for i in got}
        rank = (e["mark"] != "missed", CAUSE_RANK.get(e.get("cause"), 2), n)
        home = next(
            (
                g
                for g in groups
                if any(
                    ids and other and 2 * len(ids & other) >= min(len(ids), len(other))
                    for other in g["ids"]
                )
            ),
            None,
        )
        if home:
            home["elements"].append(n)
            home["ids"].append(ids)
            home["rank"] = min(home["rank"], rank)
        else:
            groups.append({"elements": [n], "ids": [ids], "rank": rank})
    return [g["elements"] for g in sorted(groups, key=lambda g: g["rank"])]


def answer_steps(typ, rubric, points, named=None):
    """The answer step by step, as the learner sees it every time (issue #749): each element's
    mark and its step, a miss with the number of the point that teaches it (`points`: {element
    number: point number}), a slip with its one line. The element itself, and the learner's words
    that earned the mark, stay in the grading form. One set aside has no line (#938), nor an optional one that
    the learner did not do (#939), and a step that names what was set aside (`named`: {element number: that}) is
    written anew without it."""
    lines, stage = [STEPS_TITLE.get(typ, STEPS_TITLE["focused"])], None
    for n, e in elements_shown(rubric):
        if e.get("stage") and e["stage"] != stage:
            stage = e["stage"]
            lines.append("Stage %d" % stage)
        step = str(e.get("step") or "").strip()
        if n in (named or {}):
            step = live(
                STEP_WITHOUT_LIVE % (RUBRIC_STEP_MAX_WORDS, named[n], step or e.get("element"))
            )
        step = step or live(STEP_LIVE % (RUBRIC_STEP_MAX_WORDS, e.get("element")))
        row = "- %s %s" % (MARK_SIGNS.get(e.get("mark"), "?"), step)
        if n in points:
            row += " \u2192 %s" % point_sign(points[n])
        elif e.get("mark") in ("partial", "missed") and e.get("cause") == "slip":
            row += " \u2014 " + live(SLIP_LIVE)
        lines.append(row)
    return lines


def answered_well_today(it):
    """Does the item get its `deeper` block: answered well by its marks (evidence_depth.md)?"""
    if it.get("type") == "mcq":
        return it.get("correct") is True and it.get("confidence") not in ("unsure", "guess")
    marks = [e.get("mark") for _, e in elements_counted(it.get("rubric"))]
    mastery = it.get("mastery")
    return "missed" not in marks and (mastery is None or mastery >= 4)


# one live slot for what the answer calls for around the blocks (#553, #667): the verdict, and the
# credit and key correction only where the answer needs them, never one slot each
VERDICT_LIVE = (
    "the result, two to four sentences opening with the learner's own words: the mastery score, "
    "what was right in one sentence, and what cost marks, named by its point's number and not "
    "explained; only where the answer calls for it, credit for anything defensible outside the "
    "key, and where the evidence differs from the key, the corrected key"
)

# credit for what no source asks for (#939) does not make up for the decision the item is on
CREDIT_LIVE = (
    "the main decision was missed: what the learner did beyond it is credited in words, and lifts the score "
    "over %d by nothing" % MAIN_MISSED_MAX
)

# claims first (issue #452): a teaching block in place of finished text for every mark; the
# examiner writes the feedback on the mark from it, adding no fact it, the key or the answer lacks
TEACH_LIVE = (
    "%s on %s: write the feedback on this mark from the teaching block below (its facts, with "
    "their claims), %s. Add no figure, dose or source the block, the key or the answer does not "
    "hold"
)
TEACH_BY_MARK = (
    "in feedback_guide.md's form: for a miss the full briefing, for a partial what the answer "
    "lacked, for a hit two lines"
)  # an MCQ answered well; a rubric element answered well has its step line and no block (#749)
TEACH_BY_CAUSE = "in the form the cause line above gives"  # a miss with its cause (#716)

# the cause of a miss, given at the marks (issue #716, coding_cause.md): what the feedback on it
# holds, as feedback_live.md §4's table has it; only a rule not known is taught again
CAUSE_FEEDBACK = {
    "knowledge:missing": "the full briefing",
    "unclassified": "the full briefing",
    "knowledge:outdated": "what changed and when, then the current rule",
    "knowledge:numeric": "the figure, and something to hold it by, in a few lines",
    "knowledge:misapplied": "where the rule applies, and why not to this patient",
    "data_gathering": "what in the stem should have prompted the request, and what the result "
    "would have changed",
    "synthesis": "where the answer shows the rule was known, then the step where the reasoning "
    "turned",
    "slip": "one line naming the slip and stating the right value or step, the block dropped",
}


def cause_line(where, mark, cause, block=True):
    """The live line above a miss's feedback: its cause and what the feedback on it holds."""
    full = cause in ("knowledge:missing", "unclassified")
    holds = "what the answer lacked" if full and mark == "partial" else CAUSE_FEEDBACK[cause]
    tail = ""
    if block and not full and cause != "slip":
        tail = "; the block below cut to that, its facts only as they serve it"
    return live(
        "%s (%s), cause %s: the feedback on it holds %s%s" % (where, mark, cause, holds, tail)
    )


# claims first (issue #403): no `partial` block is prepared, so a partial mark gets the `missed`
# block, headed by this line
PARTIAL_FROM_MISSED = (
    "partial mark on %s.%d: the block below (%s) is the briefing written for a miss; cut it to "
    "what the answer lacked"
)


# the one line inviting a challenge (issue #719): where an item was marked down on a key that rests
# on the weakest evidence the round holds, at most once a message, never on a signed or
# corroborated key
INVITE_LIVE = (
    "%s was marked down on a key that rests on %s: say so in one plain sentence, naming the kind "
    "of evidence (never how the skill keeps it), and say a reasoned disagreement is welcome "
    "(feedback_live.md section 4.4)"
)
INVITED = "reasoned disagreement is welcome"  # how a draft's invitation line is found
WEAK_KEY = (
    ("expert opinion, not yet signed", "expert opinion"),
    ("check: not verified", "a source not yet confirmed"),
)


def marked_down(it):
    """Was the item marked down: an MCQ answered wrong, or any rubric element that costs a mark?"""
    if it.get("type") == "mcq":
        return it.get("correct") is False
    return any(element_costs(e) for e in it.get("rubric") or [])


def weak_key(it, flags):
    """What the item's key rests on when it is the weakest standing the round holds (a key on
    expert opinion not yet signed, a claim not verified), from the flags on its `model` block; or
    None."""
    for f in flags.get(block_id(it.get("key"), None, "model"), []):
        text = f if isinstance(f, str) else "check: %s" % f[1]
        for mark, said in WEAK_KEY:
            if mark in text:
                return said
    return None


def repeat_line(bid, cites, carried):
    """The line above a block some of whose cited sentences rest only on claims that a block put
    earlier into the same message carries (issue #749), or None; the block's own claims are then
    noted as carried (`carried`: {claim id: the first block that states it})."""
    cited = [(text, ids) for text, ids in (cites or {}).get(bid) or [] if ids]
    again = [(text, ids) for text, ids in cited if all(i in carried for i in ids)]
    where = []
    for _, ids in again:
        where += [carried[i] for i in ids if carried[i] not in where]
    for _, ids in cited:
        for i in ids:
            carried.setdefault(i, bid)
    if not again:
        return None
    return REPEAT_LINE % (
        len(again),
        len(cited),
        ", ".join(where),
        "; ".join('"%s\u2026"' % " ".join(text.split()[:5]) for text, _ in again),
    )


def draft_item(it, blocks, flags, used, claims_first=False, cites=None, carried=None):
    """The draft of one item's feedback, in the order of feedback_live.md §2. With the plan's
    `claims_first`, a partial mark without its own block gets the `missed` block to cut (rule 8).
    `cites` and `carried` (issue #749): the claims each block's sentences cite, and those the
    message's earlier blocks carry, for the points that share a rule and the `repeat` lines."""
    kid, typ = it.get("key"), it.get("type")
    out = []
    carried = {} if carried is None else carried

    def put(kind, n=None):
        bid = block_id(kid, n, kind)
        text = blocks.get(bid)
        if not text:
            out.append(live("no prepared text for %s: write it from the checked evidence" % bid))
            return
        out.extend(flag_line(f) for f in flags.get(bid, []))
        repeat = repeat_line(bid, cites, carried)
        if repeat:
            out.append(repeat)
        out.extend(["<!-- block: %s -->" % bid, VERIFY_MARK_RE.sub("", text), "<!-- /block -->"])
        used.append(bid)

    title = {"mcq": "**%s**" % kid, "focused": "**%s (focused)**" % kid, "case": "**Case**"}.get(
        typ, kid
    )
    out.append(title)
    given = it.get(FORM_GIVEN) or {}
    for p in given.get("positions") or []:
        out.append(
            live(
                'the learner holds a position on "%s": an answer that follows it is no miss, and '
                "the feedback does not reopen it" % p.get("point")
            )
        )
    deep = (given.get("depth") or {}).get("level", 1) > 1 and answered_well_today(it)
    if typ == "mcq":
        out.append(
            live(
                "the correct letter, the learner's answer and the verdict, opening with their own words"
            )
        )
        put("model")
        put("distractors")
        mark = "hit" if answered_well_today(it) else "missed"
        if it.get("correct") is False:
            out.append(cause_line(kid, "wrong", it.get("cause")))
        if claims_first and not blocks.get(block_id(kid, None, mark)):
            how = TEACH_BY_CAUSE if it.get("correct") is False else TEACH_BY_MARK
            out.append(live(TEACH_LIVE % (mark, kid, how)))
            put("teach")
        else:
            put(mark)
    else:
        rubric = it.get("rubric") or []
        groups = teaching_points(it, cites if claims_first else None)
        points = {n: i for i, g in enumerate(groups, 1) for n in g}
        out.append(live(VERDICT_LIVE))
        out += [live(CREDIT_LIVE)] if credit_lifts(it) else []
        answer = EXPERT_LINE_RE.sub("", blocks.get(block_id(kid, None, "model")) or "")
        if len(answer.split()) > MODEL_ANSWER_WORDS:
            out.append(live(MODEL_LONG_LIVE % ("final diagnosis" if typ == "case" else "decision")))
        put("model")
        if any(e.get("either") for _, e in elements_counted(rubric)):
            out.append(live(EITHER_LIVE))
        out.extend(answer_steps(typ, rubric, points, it.get(STEPS_NAMED)))
        if rubric and not elements_counted(rubric):
            out.append(live(ALL_ASIDE_LIVE % kid))
        if not rubric:
            out.append(live("no rubric block in the key: mark the elements the key holds"))
        if typ == "case":
            out.append(piece_line(PIECE_POINTS))
        if typ == "focused":
            put("decisive")
        if groups:
            out.append(POINTS_TITLE)
        if len(groups) > 1:
            out.append(live(POINTS_ORDER_LIVE))
        for i, group in enumerate(groups, 1):
            marks = ", ".join("%s.%d %s" % (kid, n, rubric[n - 1]["mark"]) for n in group)
            shared = POINT_SHARED if len(group) > 1 else ""
            out.append(live(POINT_LIVE % (point_sign(i), kid, marks, shared)))
            for n in group:
                e = rubric[n - 1]
                out.append(cause_line("%s.%d" % (kid, n), e["mark"], e.get("cause")))
                if claims_first and blocks.get(block_id(kid, n, "teach")):
                    out.append(live(TEACH_LIVE % (e["mark"], "%s.%d" % (kid, n), TEACH_BY_CAUSE)))
                    put("teach", n)
                elif (
                    claims_first
                    and e["mark"] == "partial"
                    and not blocks.get(block_id(kid, n, "partial"))
                ):
                    out.append(live(PARTIAL_FROM_MISSED % (kid, n, block_id(kid, n, "missed"))))
                    put("missed", n)
                else:
                    put(e["mark"], n)
        if typ == "case":
            put("differential")
    if deep:
        put(BLOCK_DEEPER)
    sib = given.get("sibling")
    if sib:
        out.append(
            live(
                "the sibling line: one sentence tying this point to %s, answered on %s"
                % (sib.get("label") or sib.get("subtopic"), sib.get("date"))
            )
        )
    rec = given.get("record")
    if rec:  # feedback_live.md §4.3: the learner's record on the topic, read and not sent
        out += [
            "<!-- notes: record, %s -->" % kid,
            json.dumps(rec, ensure_ascii=False),
            "<!-- /notes -->",
            live(
                "the record line: one or two sentences tying today's result to the learner's "
                "record on this topic, as the notes above show it, with its dates and counts"
            ),
        ]
    return out


def draft_figure_notes(work, aside=()):
    """{key id: [lines]}: each finding of the kits' Figures sections with the figure verified for
    it (or "none found"), for the draft's notes beside its item (ADR 0016); none for an element set
    `aside` (`Q2.1`)."""
    out = {}
    for kit in KIT_FOR.values():
        kp = in_work(work, kit)
        sec = (
            figure_section(CARD_RE.sub("", read_text(kp))) if kp else None
        )  # never a card (rule 13)
        for f in (sec or {}).get("findings") or []:
            el = (
                "%s decisive" % f["item"]
                if f["element"] == "decisive"
                else "%s.%d" % (f["item"], f["element"])
            )
            if el in aside:
                continue
            notes = out.setdefault(f["item"], [])
            notes.append("%s | %s" % (el, " | ".join(f["fields"])))
            notes += ["- " + " | ".join(x) for x in f["figures"]] or ["- none found"]
    return out


def hood_block_of(work, has_case, plan, answered, blocks=None):
    """The id of the Under the hood note of a round prepared before the explanations (#930), from the kit of its
    last part, or None when there is none: no round written since has one, and its explanation is in no draft.
    Only the final message carries it, so it is never read before the round's last answers are
    in; and only for an item the learner answered (`answered`, key ids of the grading form): a
    round stopped before its case gives nothing away of the case set aside."""
    kq = in_work(work, "kit_questions.md")
    if not under_the_hood_expected(plan, read_text(kq) if kq else None):
        return None
    kp = in_work(work, final_kit(has_case))
    if not kp:
        return None
    found = [
        b
        for b, t in parse_blocks(CARD_RE.sub("", read_text(kp)), final_kit(has_case))[0].items()
        if is_hood_block(b) and t and b.split(" ")[0] in answered
    ]
    if blocks is not None:
        found = [b for b in found if blocks.get(b)]
    return found[0] if found else None


DRAFT_HEAD = (
    "<!-- draft: prepared text chosen by your marks. Write each [live: ...] part: what the "
    "answer calls for goes there. Send each finished block as it stands unless a check line "
    "flags it, the key was corrected, the cause of the miss needs it cut, or it says again what "
    "an earlier part of this message says (a repeat line names it): then only what is new; drop "
    "one whole where the answer already showed what it says. Keep a block's Expert opinion line "
    "with whatever you send of it. Each rule is explained once, in its "
    "numbered point; elsewhere it is named by that number. Send it without these comment lines "
    "(grading.md section 2.3). -->"
)
CONTRADICTED_LINE = (
    "<!-- check: the evidence check found %d key(s) contradicted (an MCQ flagged pure "
    "recall, rule 15, counts here too: its key stands): read its Notes, grade against the "
    "guidance, and correct a contradicted key and its blocks -->"
)
# what the examiner set aside while marking (#938) and what is optional (#939): the list that opens the
# draft, one comment line each, and the line above a block that still names it; never sent, as no comment
# line is
NOT_ADVISED_LINE = (
    "<!-- check: not to advise: the actions below were set aside, as leaving them out would have changed "
    "nothing for that patient, or are optional, as no confirmed source asks for them there, or wrong there. No part "
    "of this message asks for one there, now, before discharge or at follow-up, or counts it as missed -->"
)
ASIDE_LINE = "<!-- check: set aside: %s -->"
OPTIONAL_LINE = "<!-- check: optional: %s -->"
OPTIONAL_DONE = "done: credit it, and ask nobody for it"
OPTIONAL_LEFT = "not done: costs nothing"
# one that the round's checker found wrong for this patient (#940): an optional one that earns nothing
WRONG_HERE_LINE = "<!-- check: wrong for this patient: %s -->"
WRONG_DONE = "done: no credit, and say in a line why not here"
ASIDE_UNKNOWN = "; no prepared text could be searched for it: read each block of the item for it"
ASIDE_BLOCK_START = "<!-- check: this text names something in what was set aside"
ASIDE_BLOCK_LINE = ASIDE_BLOCK_START + (
    " or is optional (%s). Take out what asks for that, now or later, or leave the text out; another use of "
    "the same thing stays -->"
)
STEPS_NAMED = "steps_named"  # in the draft's own copy of an item: {element: what its step names}
STEP_WITHOUT_LIVE = (
    "this step as an action, in at most %d words, without what was set aside or is optional (%s), if it asks "
    'for that; another use of the same thing stays: "%s"'
)
ALL_ASIDE_LIVE = (
    "every element of %s was set aside, so it asked for nothing that counts: say so in one line, "
    "score what the answer holds generously and open no gap (grading.md section 2.4)"
)
CLOSING_LINE = live("one line on the score so far") + " The case follows."
# a later piece of the questions' feedback drafted item by item (#717): the first piece's line
# covered the abbreviations of the part's prepared text
LATER_PIECE_GLOSSARY = live(
    "no glossary line here: the first piece's covers the prepared text; spell out at its first "
    "use an abbreviation your own text adds"
)


def _draft_context(work, part):
    """What every draft of `part` reads: the grading form, its items of the part, the plan, the
    round's shape, the kits' blocks and flags (stops while there is no form or no item)."""
    rnd = _grading_form(work)
    items = _draft_items(work, rnd, part)
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
    has_case = (
        bool((plan.get("counts") or {}).get("case"))
        if plan.get("counts")
        else bool(in_work(work, SEALED_FILES[1]))
    )
    # the learner ended the round before the case (issue #140): the questions' draft is the final
    # one, and the case is set aside (unread, or left ungraded once seen); only an Under the hood
    # note on an item answered is read
    set_aside = part == "questions" and has_case and round_ended(work)
    final = part != "questions" or not has_case or set_aside
    answered = {key_id(it["key"]) for it in rnd["items"] if isinstance(it, dict) and it.get("key")}
    blocks, flags, contradicted = _draft_blocks(
        work, final, set_aside, answered, cited=plan.get("claims_first") is True
    )
    return {
        "rnd": rnd,
        "items": items,
        "plan": plan,
        "has_case": has_case,
        "set_aside": set_aside,
        "final": final,
        "answered": answered,
        "blocks": blocks,
        "flags": flags,
        "contradicted": contradicted,
        "asides": _name_asides(work, rnd, items, blocks, flags),
        "cites": block_cites(work, final, set_aside) if plan.get("claims_first") is True else {},
    }


def _name_asides(work, rnd, items, blocks, flags):
    """What the examiner set aside in the round so far (#938), and what is optional (#939), as Asides. Where
    the prepared text of the same item still names it, a block gets a `check` line in `flags`, as one of a
    corrected key does, and a step of `items` is to be written anew (its STEPS_NAMED): not for an optional
    action, which was a line of its own when the steps were written. Another item's text is on another
    patient."""
    graded = _draft_items(work, rnd, "all")
    try:
        st = current_ledger(work, work_info(work))[0]
    except CmeError:
        st = {}
    asides = Asides(graded, st)
    for it in graded:
        if not asides.of[it["key"]]:
            continue
        for bid, text in blocks.items():
            if _block_item(bid) != it["key"] or bid.endswith(" reveal"):  # which advises nothing
                continue
            named = asides.named(it["key"], text)
            if named:
                flags.setdefault(bid, []).append(ASIDE_BLOCK_LINE % quoted(named))
        steps = {}
        for n, e in elements_counted(it.get("rubric")):
            part = element_part_aside(e)
            named = asides.named(it["key"], e.get("step") or e.get("element"))
            named = [a for a in named if not a.get("optional")]
            if part or named:
                steps[n] = '"%s"' % part[0] if part else quoted(named)
        for mine in items:
            if mine["key"] == it["key"]:
                mine[STEPS_NAMED] = steps
    return asides


def _not_advised(asides):
    """The list for the examiner that opens a draft: what was set aside (#938) and what is optional (#939),
    not to be advised."""
    out = [NOT_ADVISED_LINE] if asides else []
    for a in asides:
        why = a["why"] or "nothing would have changed"
        line = ASIDE_LINE
        if a.get("wrong"):
            line = WRONG_HERE_LINE
            why = "%s; %s" % (why, WRONG_DONE if a["done"] else OPTIONAL_LEFT)
        elif a.get("optional"):
            fell = "; its support could not be confirmed" if a["why"] == UNCONFIRMED_WHY else ""
            line, why = OPTIONAL_LINE, (OPTIONAL_DONE if a["done"] else OPTIONAL_LEFT) + fell
        said = "%s: %s (%s)%s" % (a["id"], a["what"], why, "" if a["known"] else ASIDE_UNKNOWN)
        out.append(line % re.sub(r"-{2,}>?", "\u2013", said))
    return out


def write_draft(work, part, at=None):
    """Write the draft of one feedback message (DRAFT_FILES) from the marked grading form and
    the kits' blocks, and stamp when the message was drafted (`draft:<message>`, once: a draft
    run again keeps its first time; `at` for another time than now), the end of marking (#706).
    Returns what `draft` prints: file, blocks used, live parts, flags."""
    stamp_time(at)  # a bad --at stops here, before anything is written
    c = _draft_context(work, part)
    rnd, items, plan, blocks, flags = c["rnd"], c["items"], c["plan"], c["blocks"], c["flags"]
    set_aside, final = c["set_aside"], c["final"]
    _require_marks(items)
    name = DRAFT_FILES["final" if final else "questions"]
    used, lines = [], [DRAFT_HEAD]
    if c["contradicted"]:
        lines.append(CONTRADICTED_LINE % c["contradicted"])
    lines += _not_advised([a for some in c["asides"].of.values() for a in some])
    glossary = len(lines)
    lines.append("")
    # stopped after the questions' feedback: the closing parts of the final feedback only; stopped
    # between its pieces: the items no piece held, too (the first piece had every reveal)
    left = items_unsent(work, _feedback_order(items, part, plan, rnd)) if set_aside else items
    carried = {}  # the claims the message's blocks carry so far (issue #749)
    lines += _draft_feedback(
        work,
        rnd,
        plan,
        part,
        left,
        blocks,
        flags,
        used,
        c["cites"],
        carried,
        reveals=len(left) == len(items),
    )
    lines.append("")
    if not final:
        lines.append(CLOSING_LINE)
    else:
        lines.append(piece_line(PIECE_CLOSING))
        lines += _draft_closing(
            work,
            rnd,
            plan,
            c["has_case"],
            set_aside,
            c["answered"],
            blocks,
            flags,
            used,
            c["cites"],
            carried,
            asides=c["asides"],
        )
    pieces = sum(1 for line in lines if PIECE_RE.match(line + "\n"))
    if not final or pieces < 2:  # one message: nothing of an ended round but its closing parts
        lines, pieces = [line for line in lines if not PIECE_RE.match(line + "\n")], 0
    lines.insert(glossary, _glossary_line(blocks, used))
    with open(os.path.join(work, name), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    stamp(work, "draft:" + DRAFT_MESSAGE[name], at, once=True)
    out = _draft_counts(work, {"file": name, "part": part, "final": final}, lines, used, flags)
    out["sent_as"] = DRAFT_SENT[name]
    if pieces:
        out["pieces"] = pieces  # sent as they are written, cut at the draft's `piece` lines (#928)
    if set_aside:
        out["case_set_aside"] = True
        out["questions_left"] = [it["key"] for it in left]  # their feedback goes in this message
    return _cards_owed(work, items, out)


def write_item_draft(work, key, at=None):
    """The questions' feedback drafted item by item while a case follows (#717): the draft of one
    item, `DRAFT_ITEMS_DIR/<key>.md`, refused only while that item's marks are blank, so its
    feedback can go out (`turn --sent --piece`) while the next is marked. The first item in the
    feedback's order carries the glossary line for the part's prepared text and every reveal; the
    last, the closing line, and with it the whole draft (draft_questions.md, all marks needed) is
    written as `draft --part questions` writes it, for `save`'s comparison. The first item drafted
    stamps `draft:questions_feedback` (once), so a round's marking seconds end at the first item's
    draft. Returns what `draft` prints."""
    stamp_time(at)
    c = _draft_context(work, "questions")
    if c["final"]:
        die(
            "--item drafts one item of the questions' feedback while a case follows, sent item by "
            "item; this draft is the final feedback, one message: run draft without --item"
        )
    rnd, plan, blocks, flags = c["rnd"], c["plan"], c["blocks"], c["flags"]
    order = _feedback_order(c["items"], "questions", plan, rnd)
    keys = [it["key"] for it in order]
    key = key_id(key)
    if key not in keys:
        die(
            "no item %s among the short questions of the grading form: one of %s"
            % (key, ", ".join(keys))
        )
    it = order[keys.index(key)]
    first, last = key == keys[0], key == keys[-1]
    _require_marks(order if last else [it])  # the last item's draft writes the whole one too
    used, lines = [], [DRAFT_HEAD]
    if c["contradicted"]:
        lines.append(CONTRADICTED_LINE % c["contradicted"])
    lines += _not_advised(c["asides"].of[key])
    if first:  # one glossary line for the message, so every abbreviation of the part's blocks
        lines.append(_glossary_line(blocks, [b for b in blocks if _block_item(b) in keys]))
        lines += [""] + _draft_reveals(order, blocks, used)
    else:
        lines.append(LATER_PIECE_GLOSSARY)
    # one invitation a message (#719): none here if an earlier piece of the message holds it
    invited = any(
        INVITED in read_text(os.path.join(work, DRAFT_ITEMS_DIR, k + ".md"))
        for k in keys[: keys.index(key)]
        if os.path.isfile(os.path.join(work, DRAFT_ITEMS_DIR, k + ".md"))
    )
    lines += _draft_item_lines(work, rnd, plan, it, blocks, flags, used, invited, c["cites"], {})
    if last:
        lines += ["", CLOSING_LINE]
    os.makedirs(os.path.join(work, DRAFT_ITEMS_DIR), exist_ok=True)
    name = "%s/%s.md" % (DRAFT_ITEMS_DIR, key)
    with open(os.path.join(work, DRAFT_ITEMS_DIR, key + ".md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    stamp(work, "draft:" + DRAFT_MESSAGE[DRAFT_FILES["questions"]], at, once=True)
    out = _draft_counts(
        work, {"file": name, "part": "questions", "final": False}, lines, used, flags
    )
    out.update(item=key, first=first, last=last, sent_as=FEEDBACK_QUESTIONS_FILE)
    if last:
        out["whole"] = write_draft(work, "questions", at)["file"]
    return _cards_owed(work, [it], out)


def question_order(work):
    """The short questions' key ids in the feedback's order: the order their pieces go out (#717)."""
    rnd = _grading_form(work)
    plan_path = in_work(work, PLAN_FILE)
    plan = (load_json(plan_path) if plan_path else None) or {}
    items = _draft_items(work, rnd, "questions")
    return [it["key"] for it in _feedback_order(items, "questions", plan, rnd)]


def _block_item(bid):
    """The item a block id belongs to: `Q2` of `Q2.1 hit`, `case` of `case model`."""
    return bid.split(" ")[0].split(".")[0]


def _draft_counts(work, out, lines, used, flags):
    """What `draft` prints of a draft's lines: blocks used, live parts, missing text, flags."""
    out = dict({"ok": True}, **out)
    out["blocks"] = len(used)
    out["live"] = sum(line.count("[live:") for line in lines)
    points = sum(1 for line in lines if line.startswith("[live: point "))
    if points:
        out["points"] = points  # the numbered teaching points (issue #749)
    aside = sum(1 for line in lines if line.startswith(ASIDE_LINE.split("%")[0]))
    if aside:
        out["set_aside"] = aside  # actions that count no more and are not advised (#938)
    optional = sum(1 for line in lines if line.startswith(OPTIONAL_LINE.split("%")[0]))
    if optional:
        out["optional"] = optional  # actions that never counted, and are not advised (#939)
    wrong = sum(1 for line in lines if line.startswith(WRONG_HERE_LINE.split("%")[0]))
    if wrong:
        out["wrong"] = wrong  # actions found wrong for the patient at the preparation (#940)
    repeats = sum(1 for line in lines if line.startswith("<!-- repeat:"))
    if repeats:
        out["repeats"] = repeats  # blocks that say again what an earlier one says
    if any(INVITED in line for line in lines):
        out["invitation"] = True  # a key on the weakest evidence, marked down (#719)
    missing = [line for line in lines if line.startswith("[live: no prepared text")]
    if missing:
        out["no_prepared_text"] = len(missing)
    if flags:
        out["checks"] = sum(1 for b in used if b in flags)
    return out


def _cards_owed(work, items, out):
    unsettled = (
        unsettled_cards(work, {it["key"] for it in items}) if work_flashcards_on(work) else 0
    )
    if unsettled:  # the examiner writes their verdicts before `save` (#103)
        out["cards_unverified"] = unsettled
    return out


# ---- write_draft's steps


def _grading_form(work):
    """The grading form as `answer` wrote it; stops without one."""
    path = in_work(work, ROUND_FILE)
    rnd = load_json(path) if path else None
    if not isinstance(rnd, dict) or not isinstance(rnd.get("items"), list):
        die(
            "draft needs the grading form, %s, as `answer` wrote it: file the answers first"
            % ROUND_FILE
        )
    return rnd


def _draft_items(work, rnd, part):
    """The form's items of the part drafted, each with its key id and type; stops if none."""
    sealed = [p for p in (in_work(work, n) for n in SEALED_FILES) if p]
    headers = key_headers(sealed)[0] if sealed else {}
    items = []
    for it in rnd["items"]:
        if not isinstance(it, dict) or not it.get("key"):
            continue
        it = dict(it, key=key_id(it["key"]))
        it.setdefault(
            "type",
            (headers.get(it["key"]) or {}).get("type") or ("case" if it["key"] == "case" else None),
        )
        if part == "all" or (it.get("type") == "case") == (part == "case"):
            items.append(it)
    if not items:
        die(
            "the grading form has no %s to draft: file that part's last answers first"
            % ("case" if part == "case" else "items" if part == "all" else "short questions")
        )
    return items


def _require_marks(items):
    """Marks before text: stop while an MCQ or a rubric element is not marked, or a miss (an
    element marked partial or missed, a wrong MCQ) has no cause (issue #716); or an element marked
    down does not say what it asks for and what leaving it out would have changed (#938); an optional one is hit or
    not done (#939)."""
    unmarked, uncaused, unshown = [], [], []
    for it in items:
        if it.get("type") == "mcq" and it.get("correct") is None:
            unmarked.append("%s correct" % it["key"])
        if it.get("type") == "mcq" and it.get("correct") is False and it.get("cause") not in CAUSES:
            uncaused.append(it["key"])
        left = sum(
            1 for e in it.get("rubric") or [] if not is_optional(e) and not element_marked(e)
        )
        if left:
            unmarked.append("%s: %d rubric element(s)" % (it["key"], left))
        uncaused += [
            "%s.%d" % (it["key"], n)
            for n, e in enumerate(it.get("rubric") or [], 1)
            if element_costs(e) and e.get("cause") not in CAUSES
        ]
        # a slip or a synthesis error says where the knowledge was shown (coding_cause.md)
        if it.get("type") == "mcq" and it.get("correct") is False and _unshown(it):
            unshown.append(it["key"])
        unshown += [
            "%s.%d" % (it["key"], n)
            for n, e in enumerate(it.get("rubric") or [], 1)
            if element_costs(e) and _unshown(e)
        ]
        unmarked += unsaid(it)  # what a mark down has to say (#938)
        # two positions the key accepts (#795): a hit is for the reasoning, never for the side alone
        bare = [
            "%s.%d" % (it["key"], n)
            for n, e in enumerate(it.get("rubric") or [], 1)
            if isinstance(e, dict)
            and e.get("either")
            and e.get("mark") == "hit"
            and not str(e.get("reason") or "").strip()
        ]
        if bare:
            unmarked.append(
                "the learner's `reason` for the side taken on %s, or the mark partial"
                % ", ".join(bare)
            )
    if unshown:
        unmarked.append(
            "a `note` quoting where the knowledge was shown, for the slip or synthesis of %s"
            % ", ".join(unshown)
        )
    if uncaused:
        unmarked.append(
            "the `cause` of %s, one of %s (coding_cause.md)"
            % (", ".join(uncaused), " / ".join(CAUSES))
        )
    if unmarked:
        die(
            "marks before text: mark the grading form first (%s); then run draft again"
            % "; ".join(unmarked)
        )


def _unshown(entry):
    """A cause of slip or synthesis with no `note` to show the knowledge was there."""
    return entry.get("cause") in ("slip", "synthesis") and not str(entry.get("note") or "").strip()


def _draft_blocks(work, final, set_aside, answered, cited=False):
    """The kits' prepared blocks the draft may use, the evidence file's flags on them and the
    count of keys contradicted. Nothing of the case while it is sealed; of a case set aside, only
    its Under the hood note on an item answered. `cited`: written claims first (the plan's
    `claims_first`), so the blocks' claim ids are taken out (issue #402)."""
    blocks, flags, contradicted = {}, {}, 0
    for sealed, kit in KIT_FOR.items():
        case_part = sealed == SEALED_FILES[1]
        if case_part and (not final or set_aside and not in_work(work, kit)):
            continue  # the case is still sealed: nothing of its kit or evidence
        kp = in_work(work, kit)
        if kp:
            got = parse_blocks(CARD_RE.sub("", read_text(kp)), kit)[0]  # never a card (rule 13)
            if cited:
                got = {b: strip_citations(t) for b, t in got.items()}
            if (
                case_part and set_aside
            ):  # set aside: its Under the hood note on an item answered only
                got = {
                    b: t for b, t in got.items() if is_hood_block(b) and b.split(" ")[0] in answered
                }
            blocks.update(got)
        ep = in_work(work, EVIDENCE_FOR[sealed])
        if ep:
            text = read_text(ep)
            # claims first (issue #404): the three checks' findings, each in full, for the examiner;
            # a file the evidence checker wrote (no checks ahead, checked at the session): its flags
            ours = cited and text.startswith(CHECKS_HEADER)
            for k, said in (checks_experts(text) if ours else {}).items():
                if blocks.get(k):
                    blocks[k] = "%s\n\n*%s*" % (blocks[k].rstrip(), said)
            for k, v in (checks_flags(text) if ours else evidence_flags(text)).items():
                if not (case_part and set_aside) or k in blocks:
                    flags.setdefault(k, []).extend(v)
            if not (case_part and set_aside):
                contradicted += contradicted_keys(text) or 0
    return blocks, flags, contradicted


def block_cites(work, final, set_aside):
    """{block id: [(sentence, its claim ids)]} of the kits' blocks a draft may use, read before
    the claim markers are taken out (claims first; issue #749): which claims each sentence rests
    on. Nothing of a case that is still sealed or set aside."""
    cites = {}
    for sealed, kit in KIT_FOR.items():
        if sealed == SEALED_FILES[1] and (not final or set_aside):
            continue
        kp = in_work(work, kit)
        if not kp:
            continue
        for bid, text in parse_blocks(CARD_RE.sub("", read_text(kp)), kit)[0].items():
            cites[bid] = [
                (strip_citations(sentence).strip(), citation_ids(sentence))
                for sentence in block_sentences(text)
            ]
    return cites


def _piece_of(it):
    return PIECE_CASE if it.get("type") == "case" else it["key"]


def _feedback_order(items, part, plan, rnd):
    """The items in the feedback's order (feedback_live.md §2): MCQs, focused questions, the case
    (first with `case_first`), each kind in the round's order."""
    order = {"mcq": 0, "focused": 1, "case": 2}
    if part == "all" and (plan.get("item_order") or rnd.get("item_order")) == "case_first":
        order["case"] = -1
    return sorted(items, key=lambda x: order.get(x.get("type"), 3))


def _draft_reveals(items, blocks, used):
    """A. the reveal, for every item of the part. Returns its lines."""
    lines = []
    for it in items:
        bid = block_id(it["key"], None, "reveal")
        if blocks.get(bid):
            lines += [
                "<!-- block: %s -->" % bid,
                VERIFY_MARK_RE.sub("", blocks[bid]),
                "<!-- /block -->",
            ]
            used.append(bid)
        else:
            lines.append(live("the reveal of %s: its topic and why it was chosen" % it["key"]))
    return lines


def _draft_item_lines(
    work, rnd, plan, it, blocks, flags, used, invited=False, cites=None, carried=None
):
    """One item's feedback, with the invitation to challenge its key (#719) unless the message
    `invited` already, and the figures' notes beside it (ADR 0016). Returns its lines."""
    lines = [""] + draft_item(
        it, blocks, flags, used, plan.get("claims_first") is True, cites, carried
    )
    weak = None if invited or not marked_down(it) else weak_key(it, flags)
    if weak:  # one invitation a message, on the first item it fits (#719)
        lines.append(live(INVITE_LIVE % (it["key"], weak)))
    if "figures" in rnd:  # links beside the rubric row or briefing they belong to (ADR 0016)
        aside = {a["id"] for a in elements_aside(it) if not a["part"]}
        notes = draft_figure_notes(work, aside).get(it["key"])
        if notes:
            lines += ["<!-- notes: Figures, %s -->" % it["key"]] + notes + ["<!-- /notes -->"]
            lines.append(
                live(
                    "figures for %s: each verified link above beside the step or the point it "
                    "belongs to, within the round's cap (feedback_live.md section 2, Figures); "
                    "list each one given in round.json `figures`" % it["key"]
                )
            )
    return lines


def _draft_feedback(
    work, rnd, plan, part, items_shown, blocks, flags, used, cites=None, carried=None, reveals=True
):
    """The items' feedback: the reveals first, for every item of the part (`reveals`: not when an
    earlier piece held them), then each item in the feedback's order, with the figures' notes
    beside it; a `piece` line where each may be cut (#928), the reveals with the first. Returns
    its lines."""
    order = _feedback_order(items_shown, part, plan, rnd)
    lines = [piece_line(_piece_of(it)) for it in order[:1]]
    lines += _draft_reveals(items_shown, blocks, used) if reveals else []
    for it in order:
        if it is not order[0]:
            lines.append(piece_line(_piece_of(it)))
        invited = any(INVITED in line for line in lines)  # one invitation a message (#719)
        lines += _draft_item_lines(
            work, rnd, plan, it, blocks, flags, used, invited, cites, carried
        )
    return lines


# D. the round summary (feedback_live.md §2 D; issue #749): the one place a message repeats
# itself, and only in its short form
SUMMARY_LIVE = (
    "the round summary: under Remember, three to five lines of at most 15 words each, the rules "
    "most worth keeping from this round's points, the questions' included; the mastery scores 0-5 "
    "on one line; then only what no part of this message said: prior gaps re-tested, transfer, "
    "calibration, a correction to an earlier round, the coding line"
)


# what the examiner does with the note of an older round: no reference speaks of it any more
HOOD_LINE = "<!-- draft: an older round's Under the hood note: send it here, under its heading, as it stands -->"


def _draft_closing(
    work,
    rnd,
    plan,
    has_case,
    set_aside,
    answered,
    blocks,
    flags,
    used,
    cites=None,
    carried=None,
    asides=None,
):
    """The closing parts of the final feedback: the case set aside, the round summary, reading,
    listening, an older round's Under the hood note and the reflection prompt. Returns their lines."""
    lines = []
    if set_aside:
        lines.append(
            live('one line: %s (never "sealed": rule 11)' % set_aside_line(work).rstrip("."))
        )
    lines.append(live(SUMMARY_LIVE))
    reading_kit = (
        "kit_case.md" if in_work(work, "kit_case.md") and not set_aside else "kit_questions.md"
    )
    kp = in_work(work, reading_kit)
    body = CARD_RE.sub("", kit_section(read_text(kp), KIT_READING) or "") if kp else None
    if body and body.strip():
        named = [a for key in (asides.of if asides else ()) for a in asides.named(key, body)]
        lines += [ASIDE_BLOCK_LINE % quoted(named)] if named else []
        lines += [
            "<!-- notes: Reading -->",
            VERIFY_MARK_RE.sub("", body.strip()),
            "<!-- /notes -->",
        ]
    lines.append(live("Further reading: at most two pointers, from the notes above where they fit"))
    if "listening" in rnd:
        for sealed, kit in KIT_FOR.items():
            kp = in_work(work, kit) if not (set_aside and sealed == SEALED_FILES[1]) else None
            body = CARD_RE.sub("", kit_section(read_text(kp), KIT_LISTENING) or "") if kp else None
            if body and body.strip():
                lines += ["<!-- notes: Listening -->", body.strip(), "<!-- /notes -->"]
        lines.append(
            live(
                "Listening: up to three episodes for each point that mattered, from listen-match (listening.md)"
            )
        )
    hood = hood_block_of(work, has_case, plan, answered, blocks)
    if hood:  # last before the reflection prompt
        lines.append(HOOD_LINE)
        lines.extend(flag_line(f) for f in flags.get(hood, []))
        repeat = repeat_line(hood, cites, {} if carried is None else carried)
        if repeat:  # the mechanism a point already explained (issue #749)
            lines.append(repeat)
        lines += [
            "",
            "<!-- block: %s -->" % hood,
            VERIFY_MARK_RE.sub("", blocks[hood]),
            "<!-- /block -->",
        ]
        used.append(hood)
    lines.append(live("the reflection prompt"))
    return lines


def _glossary_line(blocks, used):
    """The live part for the glossary line, with the abbreviations the prepared text uses."""
    common = common_abbreviations() or set()
    seen = []
    for b in used:
        for m in ABBREVIATION_RE.finditer(EXPERT_LINE_RE.sub("", blocks.get(b) or "")):
            if (
                m.group(1) not in common
                and not ROMAN_RE.match(m.group(1))
                and m.group(1) not in seen
            ):
                seen.append(m.group(1))
    return live(
        'the glossary line, "Abbreviations: ...", for the abbreviations this message '
        "uses%s" % ("; the prepared text uses %s" % ", ".join(seen) if seen else "")
    )


def round_ended(work):
    """Did the learner end the round open in `work` before its end (`turn --label end-round`, issue
    #140)? It is an `end_round` stamp in the round's times.json."""
    return any(e.get("what") == "end_round" for e in read_times(work)["stamps"])


def pieces_sent(times, message="questions_feedback"):
    """How many pieces of the questions' feedback have gone out while the one that holds the case
    has not (`turn --sent --piece`: the stamp is `open`), or with `message` "feedback" of the final
    one while its last has not; None when it did not go out in pieces, or is complete."""
    return next(
        (
            e.get("pieces") or 0
            for e in times["stamps"]
            if e.get("what") == "sent:" + message and e.get("open")
        ),
        None,
    )


# `**Q2 (focused)**` as the draft has it; `## Q2`, `## Question 2` or `## 2. Q2` as it may be sent
ITEM_HEADING_RE = re.compile(
    r"^(?:[ \t>#*_-]*\*\*|[ \t>]*#{1,6}[ \t]+[*_]*)(?:\d{1,2}[.)][ \t]+)?"
    r"Q(?:uestion[ \t]+)?([1-9][0-9]?)\b",
    re.M,
)


def _headed(text):
    """The items headed in `text`, as key ids."""
    return ["Q" + n for n in ITEM_HEADING_RE.findall(text)]


def feedback_unsent(work, keys):
    """The short questions of `keys` whose feedback is not in what was sent, by the heading its draft
    opens with (`**Q2` or `## Q2`, at the start of a line of feedback_questions.md): never by the count of
    pieces, which need not hold one item each. An item never drafted was never sent. The reveals
    that open the feedback name every item, and may do so in bold: those lines are no item's
    heading (_after_reveals)."""
    path = in_work(work, FEEDBACK_QUESTIONS_FILE)
    text = read_text(path) if path else ""
    whole = in_work(work, DRAFT_FILES["questions"])
    first = next(
        (
            e.get("first")
            for e in read_times(work)["stamps"]
            if e.get("what") == "sent:questions_feedback"
        ),
        None,
    )
    at = len(text) if first is None else first
    sent = set(_after_reveals(work, text[:at], first is not None))
    sent.update(_headed(text[at:]))
    return [
        k
        for k in keys
        if k not in sent or not (whole or in_work(work, os.path.join(DRAFT_ITEMS_DIR, "%s.md" % k)))
    ]


def _after_reveals(work, text, piece):
    """The items headed in `text`, the opening of the questions' feedback (its first piece, or the
    whole message), after its reveals. A prepared reveal is known by its words. One written live is
    known by its place: the headings before the first that comes again, or, in a first piece that
    names every item once, all of them (in doubt an item is given again, never lost)."""
    kit = in_work(work, KIT_FOR[SEALED_FILES[0]])
    for bid, block in (parse_blocks(read_text(kit))[0] if kit else {}).items():
        if bid.endswith(" reveal"):
            for line in strip_citations(VERIFY_MARK_RE.sub("", block)).splitlines():
                text = text.replace(line.strip(), "", 1) if line.strip() else text
    named = _headed(text)
    again = next((i for i, k in enumerate(named) if k in named[:i]), None)
    if again is not None:
        return named[again:]
    order = question_order(work)
    return [] if piece and len(order) > 1 and set(named) >= set(order) else named


def items_unsent(work, order):
    """The items of `order` (the feedback's order) whose feedback the final draft of an ended round
    still owes: all before any went out, none once it is complete, and in between those whose
    piece has not gone out."""
    if not in_work(work, FEEDBACK_QUESTIONS_FILE):
        return order
    if pieces_sent(read_times(work)) is None:
        return []
    owed = feedback_unsent(work, [it["key"] for it in order])
    return [it for it in order if it["key"] in owed]


def case_seen(work):
    """Has the learner seen the case of the round open in `work` (Stage 1 at least)? It went out with
    the questions' feedback (its last piece, when in pieces), or first (case_first, or the case
    alone), or the learner answered it."""
    times = read_times(work)
    have = {e.get("what") for e in times["stamps"]}
    if pieces_sent(times) is None and (
        in_work(work, FEEDBACK_QUESTIONS_FILE) or "sent:questions_feedback" in have
    ):
        return True
    if times.get("first_block") == "case" and "sent:case" in have:
        return True
    return any(name in ("case", "final") for name, _ in answer_blocks(in_work(work, ANSWERS_FILE)))


def set_aside_line(work):
    """The line of the final feedback when the learner ended the round before the case was done
    (issue #140): "unread" only when the case never went out (#141); one they saw is left ungraded."""
    if case_seen(work):
        return "The case is left ungraded, and its topic comes back in a later round."
    return "The case is set aside unread and comes back in a later round."


def unsettled_cards(work, keys):
    """How many cards of the items `keys` have no verdict in form in their part's evidence file
    (evidence_check.md §8): without one `save` never releases them. A count only, never which."""
    files = {
        n: read_text(p)
        for n, p in (
            (n, in_work(work, n))
            for n in SEALED_FILES + tuple(KIT_FOR.values()) + tuple(EVIDENCE_FOR.values())
        )
        if p
    }
    evidence = {kit: files.get(EVIDENCE_FOR[sealed]) for sealed, kit in KIT_FOR.items()}
    return sum(
        1
        for c in round_cards(files)[0]
        if c["item"] in keys
        and not card_verdict(evidence.get(c["kit"]), c.get("fact"), c)["verdict"]
    )


def cmd_draft(args):
    """Put together the draft of a feedback message from the marked grading form and the kits'
    prepared blocks (ADR 0009). Prints file name and counts only."""
    work, _ = job(args)
    if getattr(args, "item", None):
        if args.part != "questions":
            die("--item goes with --part questions: one short question's feedback, ahead (#717)")
        print(json.dumps(write_item_draft(work, args.item, args.at), ensure_ascii=False))
        return
    print(json.dumps(write_draft(work, args.part, args.at), ensure_ascii=False))
