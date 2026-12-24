# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The feedback as sent, read as text: its parts, what a part repeats, its point numbers."""

import re

# ---------------------------------------------------------------- the feedback as sent: parts, repeats, points
#
# Issue #749: a message teaches each point once. A rule is stated in full in one part (its home:
# the step line of an element answered well, the numbered teaching point of a miss) and elsewhere
# only named, by its point's number ("→ ①"). `save` reads the message as sent for the three things
# this shows in: the words of each part, the sentences of a part that say again what an earlier
# part said, and a point's number that leads nowhere. All three are a record or a warning, never a
# stop, and the comparison reads words only, so it knows a restatement by its wording, not by its
# meaning: a rule said again in other words passes.

FEEDBACK_HEADING_RE = re.compile(r"^#{1,4}\s+(.+?)\s*#*\s*$")
# a part opens at a heading, or at a line that starts in bold ("**The transfusion order.** …"):
# the feedback's sections are written that way, a `#` heading being rare in a chat message. A
# point's heading is its rule in one sentence, so the bold words may be many
FEEDBACK_PART_RE = re.compile(r"^[ \t>]*\*\*([^*\n]{2,200}?)\*\*")
FEEDBACK_TABLE_RULE_RE = re.compile(r"^\s*\|[-: |]+\|\s*$")
FEEDBACK_SOURCE_RE = re.compile(r"https?://|\bdoi\.org/|\bwww\.", re.I)
FEEDBACK_EXPERT_RE = re.compile(r"^\W*expert opinion: ", re.I)  # the engine's mark (#794)
STEP_ROW_RE = re.compile(r"^[ \t>]*(?:[-*+][ \t]+)?[\u2713\u25d0\u2717]")  # ✓ ◐ ✗: a step line
REMEMBER_PART_RE = re.compile(r"^remember\b", re.I)
# "Remember" opens its part however it is marked up: its lines are the message's one repeat
REMEMBER_LINE_RE = re.compile(r"^[ \t>#*_-]*(remember)\b[ \t*_]*[:.]?[ \t*_]*", re.I)
SHORT_FORM_WORDS = 20  # a step line or a line to remember, no longer: the one repeat allowed
FEEDBACK_SPOKEN_RE = re.compile(
    r"[A-Za-z0-9\u00c0-\u024f]"
)  # a word, not a mark ("-", "✓", "→", "①", "·")
FEEDBACK_SENTENCE_RE = re.compile(r"(?<=[.!?;:])[\"'\u201d)\]*_]*\s+(?=[\"'\u201c(\[*_]*[A-Z0-9])")
FEEDBACK_WORD_RE = re.compile(r"[a-z0-9\u00c0-\u024f]+(?:[.,/-][a-z0-9]+)*")
FEEDBACK_STOP_WORDS = frozenset(
    FEEDBACK_WORD_RE.findall(
        "a an the and or but if then than that this these those is are was were be been being am to "
        "of in on at by for with without from as it its into over under after before not no nor so "
        "such can could should would may might must will shall do does did done have has had having "
        "you your yours we our they their he she his her them there here which who whom whose what "
        "when where why how all any each both few more most other some only own same too very also "
        "just about against between during through above below up down out off again further once "
        "per via one two three"
    )
)
STEM_CHARS = 6  # words are compared by their first letters: "tightened" and "tightening" are one
REPEAT_MIN_WORDS = 6  # a sentence with fewer words that carry meaning is not compared
REPEAT_MIN_SHARED = 5  # … and it repeats an earlier one when they share at least this many,
REPEAT_SHARE = 0.5  # … which are at least this share of the shorter of the two
REPEATS_WARNED = 4  # `save` warns from this many repeated sentences in one message
POINT_REF_RE = re.compile(r"\u2192[ \t]*([\u2460-\u2473])")  # "→ ①"
POINT_HOME_RE = re.compile(r"^[ \t>*_#-]*([\u2460-\u2473])", re.M)  # a line that opens with "①"
STEPS_PART_RE = re.compile(r"\bstep by step$", re.I)  # the part an item's steps open (draft.py)


def part_heading(line):
    """The heading a line opens a part with, or None: a `#` heading, the bold words a line
    starts with (without their closing full stop or colon), or a line that starts "Remember"."""
    if REMEMBER_LINE_RE.match(line):
        return "Remember"
    m = FEEDBACK_HEADING_RE.match(line)
    if m:
        return m.group(1)
    m = FEEDBACK_PART_RE.match(line)
    return m.group(1).strip().rstrip(".:").strip() or None if m else None


def feedback_parts(text):
    """The words of a feedback as sent, part by part: [(heading, words)], the text before the
    first heading as "(opening)"; a heading's own words count in its part (#704, #749)."""
    parts = []
    for line in (text or "").splitlines():
        heading = part_heading(line)
        if heading:
            parts.append([heading, 0])
        n = len(FEEDBACK_HEADING_RE.sub(r"\1", line).split())
        if n:
            if not parts:
                parts.append(["(opening)", 0])
            parts[-1][1] += n
    return [(h, n) for h, n in parts]


def _stems(text):
    return {
        w[:STEM_CHARS]
        for w in FEEDBACK_WORD_RE.findall(text.lower())
        if w not in FEEDBACK_STOP_WORDS and (len(w) > 2 or w.isdigit())
    }


def _sentences(text):
    """[(part number, sentence, its stems or None)] of a feedback as sent, the parts numbered as
    `feedback_parts` lists them. None for what is never compared: a step line or a line to
    remember in its short form (the one repeat a message is allowed), a source line, and the mark of
    expert opinion, which each block that rests on a review carries."""
    out, part, name = [], -1, ""
    for line in (text or "").splitlines():
        heading = part_heading(line)
        if heading:
            part, name = part + 1, heading
        if not line.strip() or FEEDBACK_TABLE_RULE_RE.match(line):
            continue
        if part < 0:
            part, name = 0, "(opening)"
        short = sum(1 for w in line.split() if FEEDBACK_SPOKEN_RE.search(w)) <= SHORT_FORM_WORDS
        if short and (STEP_ROW_RE.match(line) or REMEMBER_PART_RE.match(name)):
            out.append((part, line.strip(), None))
            continue
        for cell in line.split("|"):
            for s in FEEDBACK_SENTENCE_RE.split(cell):
                if s.strip():
                    unread = FEEDBACK_SOURCE_RE.search(s) or FEEDBACK_EXPERT_RE.match(line)
                    stems = None if unread else _stems(s)
                    out.append((part, s.strip(), stems))
    return out


def repeated_sentences(text):
    """The sentences of a feedback as sent that say again what an earlier part of the same message
    said (#749): [{"part", "of", "words", "text"}], `part` and `of` the numbers of the two parts as
    `feedback_parts` lists them, `text` the sentence's first words. Two sentences match when they
    share REPEAT_MIN_SHARED words that carry meaning, at least REPEAT_SHARE of the shorter one's."""
    seen, out = [], []
    for part, sentence, stems in _sentences(text):
        if stems is None or len(stems) < REPEAT_MIN_WORDS:
            continue
        best = None
        for earlier, other in seen:
            if earlier == part:
                continue
            shared = len(stems & other)
            if (
                shared >= REPEAT_MIN_SHARED
                and shared >= REPEAT_SHARE * min(len(stems), len(other))
                and (best is None or shared > best[0])
            ):
                best = (shared, earlier)
        if best:
            out.append(
                {
                    "part": part,
                    "of": best[1],
                    "words": len(sentence.split()),
                    "text": " ".join(sentence.split()[:6]),
                }
            )
        seen.append((part, stems))
    return out


def feedback_words(text):
    """What `save` keeps of a feedback's length (#749): [{"part", "words", "repeated"}] in the
    message's order, `repeated` the words of the part's sentences that an earlier part said."""
    parts = [{"part": h, "words": n, "repeated": 0} for h, n in feedback_parts(text)]
    for r in repeated_sentences(text):
        if r["part"] < len(parts):
            parts[r["part"]]["repeated"] += r["words"]
    return parts


def unresolved_points(text):
    """The point numbers a feedback as sent refers to ("→ ①") that open no line of it, each once,
    in order: a step that sends the learner to a point the message does not hold (#749). Each
    item numbers its points from ①, so a step's point is looked for from its own item's steps to
    the next item's; a point named elsewhere (the round summary) may be any item's."""
    items = [[]]  # the lines before the first item's steps, then each item's from its steps on
    for line in (text or "").splitlines():
        if STEPS_PART_RE.search(part_heading(line) or ""):
            items.append([])
        items[-1].append(line)
    homes = [set(POINT_HOME_RE.findall("\n".join(lines))) for lines in items]
    anywhere, out = set().union(*homes), []
    for lines, own in zip(items, homes):
        for line in lines:
            held = own if STEP_ROW_RE.match(line) else anywhere
            for sign in POINT_REF_RE.findall(line):
                if sign not in held and sign not in out:
                    out.append(sign)
    return out
