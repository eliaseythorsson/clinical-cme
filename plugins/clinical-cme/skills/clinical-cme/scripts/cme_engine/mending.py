# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Who mends a fault of a round prepared claims first, and how a sentence is mended (ADR 0051)."""

import re

from .claims_format import (
    CLAIM_INSTRUCTION_RE,
    CLAIM_LINK_RE,
    CLAIM_MARKUP_RE,
    CLAIM_STATEMENT_MAX,
    claim_needs_signature,
)
from .lint import (
    BLOCK_CONCEPT,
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
from .readings import (
    text_advises_against,
    text_brings_figure,
    text_counts_out,
    text_denies,
    text_figures,
    text_forbids,
    text_leans,
    text_limit_list,
    text_limits,
    text_not_less,
)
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
#                gives otherwise or only in part (WRONG) that one of those places rests on, or that is on a
#                dose or its limit, wherever it is cited (claim_mended_by, on_a_dose)
#   BY_ENGINE    such a sentence in a teaching block (TEACH_KINDS), or one there that rests on any other such claim:
#                narrowed as the checker says, or taken out (`mend`). Such a card is held back
#   BY_EXAMINER  the rest: shown to him in the draft, beside its block
#
# A doubt goes to the author: a fault of a block nobody can name, and one of a teaching block whose
# sentence is not there as quoted, since nobody can say what it is about. After the one revision
# nothing goes back: what was his to mend is shown to the examiner. Nobody shows the learner's examiner the
# Under the hood explanation, so what cannot be mended there is the author's, and after his revision
# the round goes without it (claims_checks.py, rule 17).

BY_AUTHOR, BY_ENGINE, BY_EXAMINER = "author", "engine", "examiner"

# the prepared blocks that teach (rule 8), whose sentences the engine may narrow or take out, the Under the
# hood explanation among them (rule 17, `concept`, the one block of its own file: claims_checks.py); never a
# key's prose, the `model` block, the distractors (why an option is wrong), a reveal or a rubric line
TEACH_KINDS = (
    "hit",
    "partial",
    "missed",
    "teach",
    "decisive",
    "differential",
    "pearls",
    "deeper",
    BLOCK_CONCEPT,
)
SENTENCE_FAULTS = ("unsupported", "overstated")
WRONG = ("changed", "overstated")  # the verdicts on a claim whose page does not say all it says
LIMITING_KINDS = ("recommendation", "mechanism")  # advice, or its reason: never a trial's result
# a sentence that rests on such a claim (`claim_<verdict>`, as the usage record names the claim), labelled
# as a finding is
CLAIM_FAULTS = {
    "claim_changed": "a sentence on a claim that its page gives otherwise",
    "claim_overstated": "a sentence on a claim that its page holds only in part",
    "claim_not_verified": "a sentence on a claim that was not confirmed on its page",  # the explanation's alone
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
    # the Under the hood explanation (rule 17, #930)
    "repeated_concept": (True, "the explanation is on a concept the learner has just had"),
    "teach_only_key": (False, "key: expert opinion, not yet signed"),
    "give_away": (False, "the stem gives the answer away"),
    "too_narrow": (False, "the key may be too narrow"),
}
# what only the engine finds, never the checker's to write: an `either` in a rubric (#795) whose two
# claims do not allow it, or with one side left out
ENGINE_FINDINGS = {"either": (True, "the two positions of a key do not stand")}
# and of the Under the hood explanation: the mending left it too short or broken, or its checker found a fault
# that has no kind here; it goes back as this (rule 17, claims_checks.py)
CONCEPT_FAULT = "explanation"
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


def on_a_dose(claim, says=""):
    """Does a WRONG claim bear on a dose, whatever its label: is it of kind `dose` or `threshold`; does it state,
    as a recommendation or a mechanism, a figure to act on (claim_needs_signature, the rule on signatures,
    ADR 0033); does it limit a treatment in words (readings.text_limits: `contraindicated in …`, `halve it
    in …`); or does its page, as the checker `says`, forbid what the claim does not? The claim has no
    field for a limit, and the words are a closed list: what that misses is shown to the examiner, with
    what the page says."""
    if claim_needs_signature(claim):
        return True
    said = str(claim.get("statement") or "")
    return claim.get("kind") in LIMITING_KINDS and (text_limits(said) or text_forbids(says))


def claim_mended_by(claim, places, says=""):
    """Who mends what a WRONG claim, cited in `places` (block ids, all parts of the round), has done to
    it; None for a claim nothing cites. `says`: what the checker read on its page."""
    if not places:
        return None
    if on_a_dose(claim, says):
        return BY_AUTHOR
    return BY_ENGINE if all(teaches(p) or is_card(p) for p in places) else BY_AUTHOR


# ---------------------------------------------------------------- a sentence narrowed or taken out
#
# `mend` puts the checker's narrower sentence in place of one that says more than its claims, or takes
# it out. The checker has the source open, but nobody reads his sentence after him, so it may only say
# less. `narrowing_refused` says what the engine does not let in: whatever it cannot tell from the
# sentence itself, or from the claims it cites (the rules on its words: readings.text_not_less).
#
# A sentence that is not narrowed is taken out, so that a doubt never stands as a fact, but not where that
# would make a fault of its own (`hangs_on`): it is all its block says; it limits a treatment, and a dose
# without its limit is worse than a limit in doubt; the next sentence leans on it, and would then speak of
# another drug; or it is the last of what a line brings in. Such a one **stays as it was, and the examiner is told**,
# with what its claims say (claims_checks.py). It is not taken out with what leans on it, since that may
# be a sound limit, and not sent back, since that is a second pass for a sentence that the owner's rule
# settles here. Works on any prepared text: a kit's blocks (`mend`), or one body of sentences (`narrow`,
# `take_out`).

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


def _stands_at(lines, sentence):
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


def _brings_in(text):
    """Is it a lead-in: `Signs of rust:`, `Why?`, `Two things decide it.`"""
    said = strip_citations(text).strip(" \t*_")
    return said.endswith((":", "?")) or text_counts_out(said)


def _is_title(line):
    """A heading, or a line of bold words that serves as one."""
    if HEADING_RE.match(line):
        return True
    m = re.match(r"\s*(?:\*\*|__)([^*_]+)(?:\*\*|__)\s*:?\s*\Z", line)
    return bool(m) and not citation_ids(line) and not re.search(r"[.!?]\s*\Z", m.group(1))


def _units(lines):
    """What a body holds, in order: [(line number, start, kind, its text)], the kinds: `heading`, `source`
    (a line that names one), `head` (of a table), `row`, `item` (a sentence of a list) and `sentence`."""
    out = []
    for i, line in enumerate(lines):
        if _is_title(line) or CITATION_SOURCE_LINE_RE.match(line):
            out.append((i, 0, "heading" if _is_title(line) else "source", line))
            continue
        if not line.strip() or _is_rule(line):
            continue
        text, spans = _line_parts(line)
        kind = "item" if CITATION_LIST_MARK_RE.match(line) else "sentence"
        if _is_row(line):
            kind = "head" if _is_rule((lines + [""])[i + 1]) else "row"
        out += [(i, a, kind, text[a:b].strip()) for a, b in spans]
    return out


def _still_says(body):
    """Does a body say anything: a sentence, not its headings, source lines, a lead-in (`Two things
    decide it:`) or the head of a table?"""
    return any(
        kind in ("row", "item", "sentence")
        and re.search(r"\w", strip_citations(text))
        and not strip_citations(text).strip(" \t*_").endswith(":")
        for _, _, kind, text in _units(body.split("\n"))
    )


def _without(body, sentence):
    """`body` without the sentence, wherever it stands in it, and without the line that names its source when
    nothing left rests on that; None when the sentence is not there."""
    lines, done, ids = body.split("\n"), False, set()
    while True:
        at = _stands_at(lines, sentence)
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
    return "\n".join(lines) if done else None


def _around(body, sentence):
    """For each place of the sentence: (the units before it, itself, those after it), the lines that name a
    source left out."""
    lines = body.split("\n")
    units, out = [u for u in _units(lines) if u[2] != "source"], []
    for i, _, a, _ in _stands_at(lines, sentence):
        n = next((n for n, u in enumerate(units) if u[0] == i and u[1] >= a), None)
        if n is not None:
            out.append((units[:n], units[n], units[n + 1 :]))
    return out


def _brought_in_by(before, this):
    """(the lead-in, heading or table's head that brings in `this`, or None; whether it is the first thing that
    does): what stands before it, past the others of its list or table."""
    first = len(before)
    while first and this[2] in ("item", "row") and before[first - 1][2] == this[2]:
        first -= 1
    lead = before[first - 1] if first else None
    if lead and not (lead[2] in ("heading", "head") or _brings_in(lead[3])):
        lead = None
    return lead, first == len(before)


def _limits(body, sentence):
    """Does the sentence limit a treatment (text_limits): by itself, with what stands before it (`but in frost it
    fails`), or as one of a list of limits (`Do not give it in:`)?"""
    for before, this, _ in _around(body, sentence):
        lead, _ = _brought_in_by(before, this)
        above = [u for u in before if u[2] == "heading"][-1:] + ([lead] if lead else [])
        said = strip_citations(" ".join(u[3] for u in before))
        if text_limits(strip_citations(this[3]), said):
            return True
        if any(text_limit_list(strip_citations(u[3])) for u in above):
            return True
    return False


def _leaned_on(body, sentence):
    """Does what follows the sentence lean on it: the next sentence (text_leans), or the list or table that it
    brings in?"""
    return any(
        this[2] in ("heading", "head")
        or _brings_in(this[3])
        or text_leans(strip_citations(after[0][3]))
        for _, this, after in _around(body, sentence)
        if after and after[0][2] != "heading"
    )


def hangs_on(body, sentence):
    """Why a sentence may not be taken out of its body, in a word, or None:

    all      the body would say nothing without it
    limit    it limits a treatment, by itself or where it stands (_limits)
    leans    what follows leans on it: `it is contraindicated in frost`, or the list it brings in
    list     it is all that a lead-in, a heading or a table's head brings in, or one of a counted list"""
    left = _without(body, sentence)
    if left is not None and not _still_says(left):
        return "all"
    if _limits(body, sentence):
        return "limit"
    if _leaned_on(body, sentence):
        return "leans"
    for before, this, after in _around(body, sentence):
        lead, first = _brought_in_by(before, this)
        if lead and first and _last_of(lead, this, after):
            return "list"
        if lead and lead[2] != "heading" and text_counts_out(strip_citations(lead[3])):
            return "list"  # `Two things decide it`, and one would be left
    return None


def _last_of(lead, this, after):
    """Does a lead-in, a heading or a table's head bring in nothing but `this`, the first thing after it?"""
    if not after:
        return True
    line, _, kind, _ = after[0]
    if lead[2] == "heading":
        return kind == "heading"
    if this[2] in ("item", "row"):
        return kind != this[2]
    return kind != "sentence" or line - this[0] > 1  # another paragraph


def take_out(body, sentence):
    """`body` without the sentence, wherever it stands in it, and without the line that names its source
    when nothing left rests on that; None when the sentence is not there, or may not go (hangs_on)."""
    return None if hangs_on(body, sentence) else _without(body, sentence)


def narrow(body, sentence, now):
    """`body` with `now` in place of the sentence, wherever it stands; None when it does not. A lead-in keeps its
    colon, and a sentence its full stop."""
    lines = body.split("\n")
    at, new = _stands_at(lines, sentence), {}
    for i, line, a, b in reversed(at):  # from the end of a line, so that the places before it hold
        was, said = line[a:b].rstrip(), now
        if strip_citations(was).rstrip().endswith(":"):
            said = now.rstrip(" .!?:") + ":"
        elif was[-1:] in ".!?" and now[-1:] not in ".!?":
            said = now + "."
        line = new.get(i, line)
        new[i] = line[:a] + said + line[a + len(was) :]
    return "\n".join(new.get(i, line) for i, line in enumerate(lines)) if at else None


def narrowed_text(text):
    """The checker's narrowed sentence as it may go into a kit: one line, no list mark, each claim
    marker before its full stop; "" when he gave none."""
    text = " ".join(text.split()) if isinstance(text, str) else ""
    text = CITATION_LIST_MARK_RE.sub("", text)
    return text if _is_row(text) else line_sentences(text)[0].strip()


def narrowing_refused(was, now, claims, wrong=None, kind=None, leaned=False, limits=False):
    """Why `now` may not take the place of the sentence `was` (a finding of `kind`), in a word, or None:

    form      not one plain sentence, or a table row of other columns; markup, a link, or words that
              read as an instruction, that the sentence has not
    same      it says what the sentence says, which was found to say too much. On a claim found WRONG it
              may: the checker then says that the page bears the sentence out, if not the claim. And an
              `unsupported` one may, without the claim that does not hold it
    claims    a claim id the sentence has not, none at all, or a fact without one
    figure    a number, a unit, how often or another amount the sentence has not (text_brings_figure); or
              one that no claim it cites has, whole, with its unit and how often, where one of those is on a
              dose or states a figure, or was found WRONG: there what the checker says of the page counts
    rank      a word of rank or comparison that no cited claim holds; one found WRONG holds none
    against   it says no, or advises against, where the sentence does not, or the other way round
    limit, part, words, people, order    it is not the sentence with something left out
              (readings.text_not_less); `leaned`: what follows leans on it (_leaned_on); `limits`: it
              limits a treatment where it stands (_limits), if not by itself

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
    same = sentence_key(now) == sentence_key(was)
    if not sentence_key(now) or (same and not (on_wrong or fewer)):
        return "same"
    if not ids or not set(ids) <= set(citation_ids(was)) or uncited_sentences(now):
        return "claims"
    if any(re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(c), says) for c in claims if _IS_ID(c)):
        return "claims"  # an id where the learner would read it
    said, says = (CITATION_LINK_RE.sub(" ", x) for x in (said, says))
    cells = list(zip(said.split("|"), says.split("|")))  # of a table row; else the sentence
    if any(text_brings_figure(a, b) for a, b in cells):
        return "figure"
    sound = [claims.get(c) or {} for c in ids if c not in wrong]
    held = [str(c.get("statement") or "") for c in sound]
    page = [str(wrong[c].get("says") or "") for c in on_wrong]
    if on_wrong or any(claim_needs_signature(c) for c in sound) or any(map(text_figures, held)):
        known = [figure for x in held + page for figure in text_figures(x)]
        if not text_figures(says) <= set(known):
            return "figure"
    if set(rank_words(says)) - {w for statement in held for w in rank_words(statement)}:
        return "rank"
    if any(no(a) != no(b) for no in (text_advises_against, text_denies) for a, b in cells):
        return "against"
    limits = limits or text_limits(said)
    less = [text_not_less(a, b, held, page, leaned, limits) for a, b in cells if not same]
    return next((why for why in less if why), None)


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
    at = _stands_at(body.split("\n"), sentence)
    return at[0][1][at[0][2] : at[0][3]].strip() if at else None


def sentence_in(text, block, sentence):
    """As said_in, for a kit's block; None too when the kit has no such block."""
    found = _block(text, block)
    return said_in(found[1], sentence) if found else None


def _too_long(block, before, after):
    """Would a teaching block be longer than the lint allows (it stops the round), and by this?"""
    words = [len(strip_citations(x).split()) for x in (before, after)]
    return str(block).lower().endswith(" " + BLOCK_TEACH) and words[1] > max(
        words[0], TEACH_MAX_WORDS
    )


def mend(text, faults, claims, wrong=None):
    """A kit's text with the sentences that `faults` name mended, what was done, and what could not be, both in
    the order of the text: (text, [(the fault, the sentence as it stood, the one that stands there now, or None:
    taken out, why its narrowed one was refused, or None)], [(the fault, the sentence, why it was left in:
    hangs_on)]). A fault: {"block", "sentence", "narrowed"?, "kind"?}. One whose sentence is not there is in
    neither list, nor is the second on one sentence. `claims`, `wrong`: as in narrowing_refused."""
    ready, done, left = {}, {}, {}
    for f in faults:
        _, body, start, _ = _block(text, f["block"]) or (None, "", 0, 0)
        at = _stands_at(body.split("\n"), f["sentence"])
        if at:
            i, line, a, b = at[0]
            entry = (f, line[a:b].strip(), narrowed_text(f.get("narrowed")))
            ready.setdefault((start, i, a), entry)

    def refused(body, f, was, now):
        where = _leaned_on(body, was), _limits(body, was)
        return narrowing_refused(was, now, claims, wrong, f.get("kind"), *where) if now else None

    def narrows(place):
        f, was, now = ready[place]
        return bool(now) and not refused(_block(text, f["block"])[1], f, was, now)

    # what is taken out goes first, so that a narrowed sentence has room; and from the end, so that a sentence
    # goes before the one it leans on. Each is judged again at its turn, on what is left
    for place in sorted(sorted(ready, reverse=True), key=narrows):
        f, was, now = ready[place]
        _, body, start, end = _block(text, f["block"])
        why = refused(body, f, was, now)
        new = narrow(body, was, now) if now and not why else None
        if new is not None and _too_long(f["block"], body, new):
            new, why = None, "long"
        if new is None:
            now, new = None, take_out(body, was)
        if new is None:
            left[place] = (f, was, hangs_on(body, was))
            continue
        text = text[:start] + new + text[end:]
        done[place] = (f, was, now, why)
    return text, [done[p] for p in sorted(done)], [left[p] for p in sorted(left)]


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
    the examiner, who is told why it stays (hangs_on)."""
    stands = sentence_in(text, block, sentence)
    if stands is None or set(citation_ids(stands)) & set(author):
        return BY_AUTHOR
    return BY_EXAMINER
