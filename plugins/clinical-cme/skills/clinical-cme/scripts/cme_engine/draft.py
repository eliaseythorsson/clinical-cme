# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The draft: prepared text by the marks (ADR 0009)."""

import json
import os
import re

from .cards import CARD_RE, card_verdict, round_cards, work_flashcards_on
from .claims_checks import CHECKS_HEADER, checks_flags
from .clock import answer_blocks, read_times, stamp, stamp_time
from .constants import CAUSES
from .forms import FORM_GIVEN
from .keys import RUBRIC_MARKS, key_headers
from .lint import (
    ABBREVIATION_RE,
    BLOCK_DEEPER,
    KIT_LISTENING,
    KIT_READING,
    ROMAN_RE,
    VERIFY_MARK_RE,
    block_id,
    common_abbreviations,
    figure_section,
    final_kit,
    is_hood_block,
    kit_section,
    parse_blocks,
    strip_citations,
    under_the_hood_expected,
)
from .prepared import EVIDENCE_BLOCK_RE, STATUS_RE, contradicted_keys
from .round_text import key_id
from .utilities import die, load_json, read_text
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
    in_work,
    job,
)

# ---------------------------------------------------------------- the draft: prepared text by the marks
#
# ADR 0009: the feedback is assembled from text written and source-checked when the round was
# prepared (the kits' blocks, rule 8) and adapted live to the answer. Once the examiner has marked
# the grading form, `draft` puts the blocks the marks call for into the feedback's order, with the
# rubric as marked and the parts only the answer can prompt left as [live: …]. The examiner
# writes those, sends each finished block as it stands unless grading.md §2.3 names a reason, and
# sends the result. `save` then compares the
# blocks offered with the feedback as sent and records, in the session document only, which were
# used as prepared, changed or left out (prepared_feedback).

DRAFT_FILES = {"questions": "draft_questions.md", "final": "draft.md"}
DRAFT_SENT = {"draft_questions.md": FEEDBACK_QUESTIONS_FILE, "draft.md": FEEDBACK_FILE}
DRAFT_MESSAGE = {"draft_questions.md": "questions_feedback", "draft.md": "feedback"}  # its stamp
DRAFT_PARTS = ("questions", "case", "all")
MARK_SIGNS = {"hit": "\u2713", "partial": "\u25d0", "missed": "\u2717"}
BLOCKS_LINE_RE = re.compile(r"^[ \t>*_`-]*Blocks[ \t*_`]*:[ \t*_`]*(.*)$", re.M | re.I)
BLOCK_REF_RE = re.compile(r"\b(Q[1-9][0-9]?|case)(?:\.(\d+))?[ \t]+([a-z]+)\b", re.I)
LEFTOVER_RE = re.compile(r"<!--\s*/?\s*(?:block|draft|notes|check)\b|\[live:", re.I)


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


def flag_line(flag):
    """A flag above a block: a claims-first check line as written (`checks_flags`), or the evidence
    checker's (claim number, status)."""
    if isinstance(flag, str):
        return flag
    return "<!-- check: claim %s of the evidence file is %s: correct or qualify it here -->" % flag


def rubric_lines(rubric):
    """The rubric as the learner sees it every time: element, mark, and the words that earned it."""
    lines, stage = ["**Rubric**"], None
    for e in rubric or []:
        if not isinstance(e, dict):
            continue
        if e.get("stage") and e["stage"] != stage:
            stage = e["stage"]
            lines.append("Stage %d" % stage)
        mark, quote = e.get("mark"), str(e.get("quote") or "").strip().strip('"\u201c\u201d')
        words = (
            '"%s"' % quote
            if quote
            else "not in your answer"
            if mark == "missed"
            else live("the learner's words that earned the mark")
        )
        lines.append("- %s %s \u2014 %s" % (MARK_SIGNS.get(mark, "?"), e.get("element"), words))
    return lines


def answered_well_today(it):
    """Does the item get its `deeper` block: answered well by its marks (evidence_depth.md)?"""
    if it.get("type") == "mcq":
        return it.get("correct") is True and it.get("confidence") not in ("unsure", "guess")
    marks = [e.get("mark") for e in it.get("rubric") or [] if isinstance(e, dict)]
    mastery = it.get("mastery")
    return "missed" not in marks and (mastery is None or mastery >= 4)


# one live slot for what the answer calls for around the blocks (#553, #667): the verdict, and the
# credit and key correction only where the answer needs them, never one slot each
VERDICT_LIVE = (
    "the verdict and the mastery score, opening with the learner's own words; only where the answer "
    "calls for it, credit for anything defensible outside the key, and where the evidence differs "
    "from the key, the corrected key"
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
)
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
    """Was the item marked down: an MCQ answered wrong, or any rubric element partial or missed?"""
    if it.get("type") == "mcq":
        return it.get("correct") is False
    return any(
        isinstance(e, dict) and e.get("mark") in ("partial", "missed")
        for e in it.get("rubric") or []
    )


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


def draft_item(it, blocks, flags, used, claims_first=False):
    """The draft of one item's feedback, in the order of feedback_live.md §2. With the plan's
    `claims_first`, a partial mark without its own block gets the `missed` block to cut (rule 8)."""
    kid, typ = it.get("key"), it.get("type")
    out = []

    def put(kind, n=None):
        bid = block_id(kid, n, kind)
        text = blocks.get(bid)
        if not text:
            out.append(live("no prepared text for %s: write it from the checked evidence" % bid))
            return
        out.extend(flag_line(f) for f in flags.get(bid, []))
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
        out.extend(rubric_lines(it.get("rubric")))
        if not it.get("rubric"):
            out.append(live("no rubric block in the key: mark the elements the key holds"))
        out.append(live(VERDICT_LIVE))
        put("model")
        if typ == "focused":
            put("decisive")
        for n, e in enumerate(it.get("rubric") or [], 1):
            if not isinstance(e, dict) or e.get("mark") not in RUBRIC_MARKS:
                continue
            if e["mark"] != "hit":
                out.append(cause_line("%s.%d" % (kid, n), e["mark"], e.get("cause")))
            if claims_first and blocks.get(block_id(kid, n, "teach")):
                how = TEACH_BY_MARK if e["mark"] == "hit" else TEACH_BY_CAUSE
                out.append(live(TEACH_LIVE % (e["mark"], "%s.%d" % (kid, n), how)))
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
    if typ == "case":
        put("pearls")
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


def draft_figure_notes(work):
    """{key id: [lines]}: each finding of the kits' Figures sections with the figure verified for
    it (or "none found"), for the draft's notes beside its item (ADR 0016)."""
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
            notes = out.setdefault(f["item"], [])
            notes.append("%s | %s" % (el, " | ".join(f["fields"])))
            notes += ["- " + " | ".join(x) for x in f["figures"]] or ["- none found"]
    return out


def hood_block_of(work, has_case, plan, answered, blocks=None):
    """The id of the round's Under the hood block, from the kit of its last part (rule 8), or None
    when there is none (skipped, the plan asks for none, or a round prepared before the note).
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
    "flags it, the key was corrected, or the length (feedback_live.md section 5) needs it "
    "cut; drop one whole where the answer already showed what it says. Send it without "
    "these comment lines (grading.md section 2.3). -->"
)
CONTRADICTED_LINE = (
    "<!-- check: the evidence check found %d key(s) contradicted (an MCQ flagged pure "
    "recall, rule 15, counts here too: its key stands): read its Notes, grade against the "
    "guidance, and correct a contradicted key and its blocks -->"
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
    }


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
    told = set_aside and bool(
        in_work(work, FEEDBACK_QUESTIONS_FILE)
    )  # the questions' feedback went out already
    name = DRAFT_FILES["final" if final else "questions"]
    used, lines = [], [DRAFT_HEAD]
    if c["contradicted"]:
        lines.append(CONTRADICTED_LINE % c["contradicted"])
    glossary = len(lines)
    lines.append("")
    # stopped after the questions' feedback: the closing parts of the final feedback only
    items_shown = [] if told else items
    lines += _draft_feedback(work, rnd, plan, part, items_shown, blocks, flags, used)
    lines.append("")
    if not final:
        lines.append(CLOSING_LINE)
    else:
        lines += _draft_closing(
            work, rnd, plan, c["has_case"], set_aside, c["answered"], blocks, flags, used
        )
    lines.insert(glossary, _glossary_line(blocks, used))
    with open(os.path.join(work, name), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    stamp(work, "draft:" + DRAFT_MESSAGE[name], at, once=True)
    out = _draft_counts(work, {"file": name, "part": part, "final": final}, lines, used, flags)
    out["sent_as"] = DRAFT_SENT[name]
    if set_aside:
        out["case_set_aside"] = True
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
    lines += _draft_item_lines(work, rnd, plan, it, blocks, flags, used, invited)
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
    """The item a block id belongs to: `Q2` of `Q2.1 hit`, `case` of `case pearls`."""
    return bid.split(" ")[0].split(".")[0]


def _draft_counts(work, out, lines, used, flags):
    """What `draft` prints of a draft's lines: blocks used, live parts, missing text, flags."""
    out = dict({"ok": True}, **out)
    out["blocks"] = len(used)
    out["live"] = sum(line.count("[live:") for line in lines)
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
    element marked partial or missed, a wrong MCQ) has no cause (issue #716)."""
    unmarked, uncaused, unshown = [], [], []
    for it in items:
        if it.get("type") == "mcq" and it.get("correct") is None:
            unmarked.append("%s correct" % it["key"])
        if it.get("type") == "mcq" and it.get("correct") is False and it.get("cause") not in CAUSES:
            uncaused.append(it["key"])
        left = sum(
            1
            for e in it.get("rubric") or []
            if not isinstance(e, dict) or e.get("mark") not in RUBRIC_MARKS
        )
        if left:
            unmarked.append("%s: %d rubric element(s)" % (it["key"], left))
        uncaused += [
            "%s.%d" % (it["key"], n)
            for n, e in enumerate(it.get("rubric") or [], 1)
            if isinstance(e, dict)
            and e.get("mark") in ("partial", "missed")
            and e.get("cause") not in CAUSES
        ]
        # a slip or a synthesis error says where the knowledge was shown (coding_cause.md)
        if it.get("type") == "mcq" and it.get("correct") is False and _unshown(it):
            unshown.append(it["key"])
        unshown += [
            "%s.%d" % (it["key"], n)
            for n, e in enumerate(it.get("rubric") or [], 1)
            if isinstance(e, dict) and e.get("mark") in ("partial", "missed") and _unshown(e)
        ]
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
            for k, v in (checks_flags(text) if ours else evidence_flags(text)).items():
                if not (case_part and set_aside) or k in blocks:
                    flags.setdefault(k, []).extend(v)
            if not (case_part and set_aside):
                contradicted += contradicted_keys(text) or 0
    return blocks, flags, contradicted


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


def _draft_item_lines(work, rnd, plan, it, blocks, flags, used, invited=False):
    """One item's feedback, with the invitation to challenge its key (#719) unless the message
    `invited` already, and the figures' notes beside it (ADR 0016). Returns its lines."""
    lines = [""] + draft_item(it, blocks, flags, used, plan.get("claims_first") is True)
    weak = None if invited or not marked_down(it) else weak_key(it, flags)
    if weak:  # one invitation a message, on the first item it fits (#719)
        lines.append(live(INVITE_LIVE % (it["key"], weak)))
    if "figures" in rnd:  # links beside the rubric row or briefing they belong to (ADR 0016)
        notes = draft_figure_notes(work).get(it["key"])
        if notes:
            lines += ["<!-- notes: Figures, %s -->" % it["key"]] + notes + ["<!-- /notes -->"]
            lines.append(
                live(
                    "figures for %s: each verified link above beside the rubric row or briefing it "
                    "belongs to, within the round's cap (feedback_live.md section 2, Figures); "
                    "list each one given in round.json `figures`" % it["key"]
                )
            )
    return lines


def _draft_feedback(work, rnd, plan, part, items_shown, blocks, flags, used):
    """The items' feedback: the reveals first, for every item of the part, then each item in the
    feedback's order, with the figures' notes beside it. Returns its lines."""
    lines = _draft_reveals(items_shown, blocks, used)
    for it in _feedback_order(items_shown, part, plan, rnd):
        invited = any(INVITED in line for line in lines)  # one invitation a message (#719)
        lines += _draft_item_lines(work, rnd, plan, it, blocks, flags, used, invited)
    return lines


def _draft_closing(work, rnd, plan, has_case, set_aside, answered, blocks, flags, used):
    """The closing parts of the final feedback: the case set aside, the gap summary, reading,
    listening, the Under the hood note and the reflection prompt. Returns their lines."""
    lines = []
    if set_aside:
        lines.append(
            live('one line: %s (never "sealed": rule 11)' % set_aside_line(work).rstrip("."))
        )
    lines.append(
        live(
            "the gap summary for the whole round: new gaps, prior gaps re-tested, transfer, "
            "calibration, mastery 0-5 per topic with a one-line reason, the coding line"
        )
    )
    reading_kit = (
        "kit_case.md" if in_work(work, "kit_case.md") and not set_aside else "kit_questions.md"
    )
    kp = in_work(work, reading_kit)
    body = CARD_RE.sub("", kit_section(read_text(kp), KIT_READING) or "") if kp else None
    if body and body.strip():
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
                "Listening: an episode for each point that mattered, from listen-match (listening.md)"
            )
        )
    hood = hood_block_of(work, has_case, plan, answered, blocks)
    if hood:  # last before the reflection prompt (feedback_live.md §2 E3)
        lines.extend(flag_line(f) for f in flags.get(hood, []))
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
        for m in ABBREVIATION_RE.finditer(blocks.get(b) or ""):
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


def case_seen(work):
    """Has the learner seen the case of the round open in `work` (Stage 1 at least)? It went out with
    the questions' feedback, or first (case_first, or the case alone), or the learner answered it."""
    times = read_times(work)
    have = {e.get("what") for e in times["stamps"]}
    if in_work(work, FEEDBACK_QUESTIONS_FILE) or "sent:questions_feedback" in have:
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
