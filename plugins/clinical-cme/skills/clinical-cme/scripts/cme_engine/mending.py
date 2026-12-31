# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Who mends a fault of a round prepared claims first, and how a sentence is mended (ADR 0051)."""

import re

from .claims_format import (
    CLAIM_INSTRUCTION_RE,
    CLAIM_LINK_RE,
    CLAIM_MARKUP_RE,
    CLAIM_NEEDS_SIGNATURE,
    CLAIM_STATEMENT_MAX,
)
from .lint import (
    BLOCK_RE,
    BLOCK_TEACH,
    CITATION_LINK_RE,
    CITATION_LIST_MARK_RE,
    CITATION_SOURCE_LINE_RE,
    HEADING_RE,
    TEACH_MAX_WORDS,
    block_id,
    citation_ids,
    line_sentences,
    rank_words,
    strip_citations,
    uncited_sentences,
)
from .readings import text_advises_against, text_brings_figure, text_denies, text_numbers
from .round_text import key_id

# ---------------------------------------------------------------- who mends a fault (ADR 0051)
#
# The one place that says what becomes of a fault the checks find in a round written claims first.
# The round goes back to its author at most once, and only for a fault that bears on an answer or a
# dose:
#
#   BY_AUTHOR    a sentence beyond its claims in a key, a rubric, a stem, the results bank, a model answer,
#                the reasons against the other options, or anywhere but a teaching block or a card; every
#                other kind that ITEM_FINDINGS and ENGINE_FINDINGS say goes back; and a claim its page
#                gives otherwise or only in part (WRONG) that one of those places rests on, or that is a
#                dose or a threshold, wherever it is cited (claim_mended_by)
#   BY_ENGINE    such a sentence in a teaching block (TEACH_KINDS), or one there that rests on any other such claim:
#                narrowed as the checker says, or taken out (`mend`). Such a card is held back
#   BY_EXAMINER  the rest: shown to him in the draft, beside its block
#
# A doubt goes to the author: a fault of a block nobody can name, and one of a teaching block whose
# sentence is not there as quoted, since nobody can say what it is about. After the one revision
# nothing goes back: what was his to mend is shown to the examiner.

BY_AUTHOR, BY_ENGINE, BY_EXAMINER = "author", "engine", "examiner"

# the prepared blocks that teach (rule 8), whose sentences the engine may narrow or take out; never a
# key's prose, the `model` block, the distractors (why an option is wrong), a reveal, the Under the hood
# note or a rubric line
TEACH_KINDS = ("hit", "partial", "missed", "teach", "decisive", "differential", "pearls", "deeper")
SENTENCE_FAULTS = ("unsupported", "overstated")
WRONG = ("changed", "overstated")  # the verdicts on a claim whose page does not say all it says
# a sentence that rests on such a claim (`claim_<verdict>`, as the usage record names the claim), labelled
# as a finding is
CLAIM_FAULTS = {
    "claim_changed": "a sentence on a claim that its page gives otherwise",
    "claim_overstated": "a sentence on a claim that its page holds only in part",
}
# the item check's findings: (sends the round back once, the label the examiner reads)
ITEM_FINDINGS = {
    "unsupported": (True, "a sentence no cited claim holds"),
    "overstated": (True, "a sentence that says more than its claims"),
    "missing_fact": (True, "the key rests on a fact the author logged as missing"),
    "id_leak": (True, "claim ids in text the learner sees"),
    "solver_disagrees": (True, "the solver's answer differs from the key"),
    "second_answer": (True, "a second defensible answer the key does not accept"),
    # issue #554: against the rulebook, read by the item checker without it (item_check.md)
    "undefined_term": (True, "a term the learner would act on, its content not named"),  # rule 11
    "not_clinical": (True, "the decision is how a document is written, not a clinical choice"),
    "teach_only_key": (False, "key: expert opinion, not yet signed"),
    "give_away": (False, "the stem gives the answer away"),
    "too_narrow": (False, "the key may be too narrow"),
}
# what only the engine finds, never the checker's to write: an `either` in a rubric (#795) whose two
# claims do not allow it, or with one side left out
ENGINE_FINDINGS = {"either": (True, "the two positions of a key do not stand")}
# the kinds that can send a round back (SENTENCE_FAULTS among them: not from a teaching block or a card)
ITEM_SEND_BACK = tuple(k for k, (back, _) in ITEM_FINDINGS.items() if back)


def teaches(block):
    """Is this the id of a teaching block (`Q1 teach`, `Q4.2 missed`, `case differential`)?"""
    return str(block or "").strip().rsplit(" ", 1)[-1].lower() in TEACH_KINDS


def is_card(block):
    """Is this how a finding names a card (`card <fact key>`)?"""
    return str(block or "").strip().lower().startswith("card ")


def mended_by(kind, block):
    """Who mends a finding of `kind` in `block`. A kind the engine does not know is shown."""
    known = ITEM_FINDINGS.get(kind) or ENGINE_FINDINGS.get(kind) if isinstance(kind, str) else None
    if not (known and known[0]):
        return BY_EXAMINER
    if kind in SENTENCE_FAULTS and (teaches(block) or is_card(block)):
        return BY_ENGINE
    return BY_AUTHOR


def claim_mended_by(claim, places):
    """Who mends what a WRONG claim, cited in `places` (block ids, all parts of the round), has done to
    it; None for a claim nothing cites."""
    if not places:
        return None
    if claim.get("kind") in CLAIM_NEEDS_SIGNATURE:  # a dose or a threshold
        return BY_AUTHOR
    return BY_ENGINE if all(teaches(p) or is_card(p) for p in places) else BY_AUTHOR


# ---------------------------------------------------------------- a sentence narrowed or taken out
#
# `mend` puts the checker's narrower sentence in place of one that says more than its claims, or takes
# it out. The checker has the source open, but nobody reads his sentence after him, so it may only say
# less. `narrowing_refused` says what the engine does not let in: whatever it cannot tell from the
# sentence itself, or from the claims it cites. A refused one is no reason to keep the sentence: that is
# taken out, but for a block's only one, which stays as it was and is shown to the examiner. Works on
# any prepared text: a kit's blocks (`mend`), or one body of sentences (`narrow`, `take_out`).

# characters of a narrowed sentence, or as long as the one it replaces
NARROWED_MAX = CLAIM_STATEMENT_MAX
# what the kit and the draft read as theirs
_NOT_PLAIN = re.compile(r"\[live:|[][{}]|<!--|-->", re.I)
# an id that no word of a sentence can be
_IS_ID = re.compile(r"(?=.*[A-Za-z])(?=.*[0-9])").match


def sentence_key(text):
    """A sentence as two are compared: without its claim ids, list mark, emphasis, closing
    punctuation and case, in one spelling of dashes and quotes."""
    text = strip_citations(re.sub(r"^[ \t>]*(?:[-*+]|[0-9]{1,3}[.)])[ \t]+", "", text or ""))
    text = re.sub(r"[‐-―−]", "-", re.sub(r"[‘’]", "'", re.sub(r"[“”]", '"', text)))
    return " ".join(re.sub(r"[*_`]+", "", text).split()).strip(" \t.!?:;|\"'()").lower()


def _is_row(line):
    return line.lstrip().startswith("|")


def _is_rule(line):
    """The line of dashes under a table's head."""
    return _is_row(line) and not re.search(r"[^\s|:-]", line)


def _line_parts(line):
    """(the line, [(start, end)] of its sentences) as `line_sentences` has them; a table row is one."""
    return (line, [(0, len(line))]) if _is_row(line) else line_sentences(line)


def _places(lines, sentence):
    """Where a body's sentences read as `sentence`: [(line number, the line, start, end)]. A table row
    is found by one of its cells or sentences too, when it is the only one that holds it."""
    want, found, rows = sentence_key(sentence), [], []
    for i, line in enumerate(lines if want else ()):
        text, spans = _line_parts(line)
        found += [(i, text, a, b) for a, b in spans if sentence_key(text[a:b]) == want]
        if _is_row(line):
            cells = [line_sentences(cell) for cell in line.split("|")]
            said = [whole[a:b] for whole, spans in cells for a, b in spans + [(0, len(whole))]]
            rows += [(i, line, 0, len(line))] * (want in [sentence_key(x) for x in said])
    return found or (rows if len(rows) == 1 else [])


def _still_says(body):
    """Does a body say anything: a sentence, not its headings, source lines, a lead-in (`Two things
    decide it:`) or the head of a table?"""
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if HEADING_RE.match(line) or CITATION_SOURCE_LINE_RE.match(line):
            continue
        if _is_rule(line) or (_is_row(line) and _is_rule((lines + [""])[i + 1])):
            continue
        text, spans = _line_parts(line)
        for a, b in spans:
            said = strip_citations(text[a:b]).strip(" \t*_")
            if re.search(r"\w", said) and not said.endswith(":"):
                return True
    return False


def take_out(body, sentence):
    """`body` without the sentence, wherever it stands in it, and without the line that names its source
    when nothing left rests on that; None when the sentence is not there, or when the body would say
    nothing without it."""
    lines, done, ids = body.split("\n"), False, set()
    while True:
        at = _places(lines, sentence)
        if not at:
            break
        i, line, a, b = at[0]
        ids |= set(citation_ids(line[a:b]))
        rest = "" if _is_row(line) else (line[:a] + line[b:]).rstrip()
        mark = CITATION_LIST_MARK_RE.match(rest + " ")
        words = rest[mark.end() :] if mark else rest  # "- " or "1." alone is no sentence
        lines[i : i + 1] = [rest] if sentence_key(words) else []
        done = True
    sources = [x for x in lines if CITATION_SOURCE_LINE_RE.match(x) and citation_ids(x)]
    ids -= {c for x in lines if x not in sources for c in citation_ids(x)}
    lines = [x for x in lines if not (x in sources and set(citation_ids(x)) <= ids)]
    out = "\n".join(lines)
    return out if done and _still_says(out) else None


def narrow(body, sentence, now):
    """`body` with `now` in place of the sentence, wherever it stands; None when it does not."""
    lines = body.split("\n")
    at, new = _places(lines, sentence), {}
    for i, line, a, b in reversed(at):  # from the end of a line, so that the places before it hold
        was = line[a:b].rstrip()
        ends = re.search(r"[.!?]\Z", was) and not re.search(r"[.!?]\Z", now)
        line = new.get(i, line)
        new[i] = line[:a] + now + ("." if ends else "") + line[a + len(was) :]
    return "\n".join(new.get(i, line) for i, line in enumerate(lines)) if at else None


def narrowed_text(text):
    """The checker's narrowed sentence as it may go into a kit: one line, no list mark, each claim
    marker before its full stop; "" when he gave none."""
    text = " ".join(text.split()) if isinstance(text, str) else ""
    text = CITATION_LIST_MARK_RE.sub("", text)
    return text if _is_row(text) else line_sentences(text)[0].strip()


def narrowing_refused(was, now, claims, wrong=None, kind=None):
    """Why `now` may not take the place of the sentence `was` (a finding of `kind`), in a word, or None:

    form      not one plain sentence, or a table row of other columns; markup, a link, or words that
              read as an instruction, that the sentence has not
    same      it says what the sentence says, which was found to say too much. On a claim found WRONG it
              may: the checker then says that the page bears the sentence out, if not the claim. And an
              `unsupported` one may, without the claim that does not hold it
    claims    a claim id the sentence has not, none at all, or a fact without one
    figure    a number, a unit, how often or another amount the sentence has not (text_brings_figure); on a
              claim found WRONG, a number that neither the checker says its page has nor another cited one
    rank      a word of rank or comparison that no cited claim holds; one found WRONG holds none
    against   it says no, or advises against, where the sentence does not, or the other way round

    `claims`: {id: claim}; `wrong`: {id: the checker's line on it}, those found WRONG."""
    wrong = wrong or {}
    if len(now) > max(len(was), NARROWED_MAX) or was.count("|") != now.count("|"):
        return "form"
    if HEADING_RE.match(now) or CITATION_SOURCE_LINE_RE.match(now) or len(_line_parts(now)[1]) != 1:
        return "form"
    said, says = strip_citations(was), strip_citations(now)
    for rx in (CLAIM_MARKUP_RE, CLAIM_LINK_RE, CLAIM_INSTRUCTION_RE, _NOT_PLAIN):
        theirs = {m.group(0).lower() for m in rx.finditer(said)}
        if any(m.group(0).lower() not in theirs for m in rx.finditer(says)):
            return "form"
    ids, on_wrong = citation_ids(now), [c for c in citation_ids(was) if c in wrong]
    fewer = kind == "unsupported" and set(ids) < set(citation_ids(was))
    if not sentence_key(now) or (
        sentence_key(now) == sentence_key(was) and not (on_wrong or fewer)
    ):
        return "same"
    if not ids or not set(ids) <= set(citation_ids(was)) or uncited_sentences(now):
        return "claims"
    if any(re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(c), says) for c in claims if _IS_ID(c)):
        return "claims"  # an id where the learner would read it
    said, says = (CITATION_LINK_RE.sub(" ", x) for x in (said, says))
    cells = list(zip(said.split("|"), says.split("|")))  # of a table row; else the sentence
    if any(text_brings_figure(a, b) for a, b in cells):
        return "figure"
    held = [str((claims.get(c) or {}).get("statement") or "") for c in ids if c not in wrong]
    read = " ; ".join(held + [str(wrong[c].get("says") or "") for c in on_wrong])
    if on_wrong and not text_numbers(says) <= text_numbers(read):
        return "figure"
    if set(rank_words(says)) - {w for statement in held for w in rank_words(statement)}:
        return "rank"
    if any(no(a) != no(b) for no in (text_advises_against, text_denies) for a, b in cells):
        return "against"
    return None


def _blocks(text):
    """[(block id, its text, where that starts and ends in the kit)]."""
    return [
        (
            block_id(key_id(m.group(1)), int(m.group(2)) if m.group(2) else None, m.group(3)),
            m.group(4),
            m.start(4),
            m.end(4),
        )
        for m in BLOCK_RE.finditer(text)
    ]


def _block(text, block):
    want = " ".join(str(block or "").split()).lower()
    return next((b for b in _blocks(text) if b[0].lower() == want), None)


def said_in(body, sentence):
    """A sentence as it stands in a body of them, its claim ids with it; None when it is not there."""
    at = _places(body.split("\n"), sentence)
    return at[0][1][at[0][2] : at[0][3]].strip() if at else None


def sentence_in(text, block, sentence):
    """As said_in, for a kit's block; None too when the kit has no such block."""
    found = _block(text, block)
    return said_in(found[1], sentence) if found else None


def _change(text, block, change):
    """A kit with one block's text as `change` gives it, or None when it gives none."""
    _, body, start, end = _block(text, block)
    body = change(body)
    return None if body is None else text[:start] + body + text[end:]


def _too_long(block, before, after):
    """Would a teaching block be longer than the lint allows (it stops the round), and by this?"""
    words = [len(strip_citations(x).split()) for x in (before, after)]
    return str(block).lower().endswith(" " + BLOCK_TEACH) and words[1] > max(
        words[0], TEACH_MAX_WORDS
    )


def mend(text, faults, claims, wrong=None):
    """A kit's text with the sentences that `faults` name mended, and what was done: [(the fault, the
    sentence that stands there now, or None: taken out, why its narrowed one was refused, or None)]. A
    fault: {"block", "sentence", "narrowed"?, "kind"?}. One whose sentence is not there, or is all its block says
    and cannot be narrowed, is not in the list: nothing was done. Those to take out go first, so that a
    block keeps what can be narrowed. `claims`, `wrong`: as in narrowing_refused."""
    ready, done = [], []
    for f in faults:
        was = sentence_in(text, f["block"], f["sentence"])
        if was is None:
            continue
        now = narrowed_text(f.get("narrowed"))
        why = narrowing_refused(was, now, claims, wrong, f.get("kind")) if now else None
        ready.append((f, was, "" if why else now, why))
    for f, was, now, why in sorted(ready, key=lambda r: bool(r[2])):
        new = None
        if now:
            new = _change(text, f["block"], lambda body, was=was, now=now: narrow(body, was, now))
            if new and _too_long(
                f["block"], _block(text, f["block"])[1], _block(new, f["block"])[1]
            ):
                new, now, why = None, "", "long"
        if not now:
            new = _change(text, f["block"], lambda body, was=was: take_out(body, was))
        if new is not None:
            text = new
            done.append((f, now or None, why))
    return text, done


def resting_on(text, wrong, spare=(), kept=()):
    """The sentences of a kit's teaching blocks that rest on a claim of `wrong`, as faults for `mend`: a
    checker who said nothing of one has not shown that it stands. Not one that rests on a claim of `spare`
    too, nor one the checker has narrowed (`kept`: [(block, the sentence as it stands now)]), nor a line
    that names a source, which goes with what rests on it (take_out)."""
    kept = {(str(b).lower(), sentence_key(s)) for b, s in kept}
    out = []
    for bid, body, _, _ in _blocks(text):
        for line in body.split("\n") if teaches(bid) else ():
            whole, spans = _line_parts(line)
            for a, b in () if CITATION_SOURCE_LINE_RE.match(line) else spans:
                ids = citation_ids(whole[a:b])
                on = next((c for c in ids if c in wrong), None)
                if on is None or set(ids) & set(spare):
                    continue
                if (bid.lower(), sentence_key(whole[a:b])) not in kept:
                    out.append({"block": bid, "sentence": whole[a:b].strip(), "claim": on})
    return out


def unmended_by(text, block, sentence, author=()):
    """Who mends a fault of a teaching block that `mend` left as it is: the author, when its sentence is
    not there as quoted, or rests on a claim that goes back to him (`author`), as he then mends both; else
    the examiner is shown it, the block's only sentence."""
    stands = sentence_in(text, block, sentence)
    if stands is None or set(citation_ids(stands)) & set(author):
        return BY_AUTHOR
    return BY_EXAMINER
