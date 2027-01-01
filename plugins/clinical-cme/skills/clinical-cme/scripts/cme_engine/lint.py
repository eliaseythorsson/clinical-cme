# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The lint of a written round (references/standards.md)."""

import hashlib
import json
import os
import re

from .card_readings import card_holds
from .cards import (
    CARD_OPEN_RE,
    CARD_RE,
    FACT_KEY_RE,
    REWRITE_ITEM,
    card_figure_flaws,
    cloze_blanks,
    parse_cards,
    plan_fact_keys,
    round_cards,
    suggestion_problems,
)
from .claims_format import claim_needs_signature
from .keys import (
    KEY_RE,
    RUBRIC_MARKS,
    RUBRIC_RE,
    RUBRIC_TYPES,
    check_key_headers,
    parse_key_headers,
    parse_rubrics,
    support_cited,
)
from .library_format import fold_text
from .readings import claim_holds, reading_digest, text_has_number, text_holds
from .round_text import BANK_RE, figure_line_flaws, key_id, present_blocks
from .rubric import is_optional
from .usage import KIT_BASIS
from .utilities import CmeError, die, load_json, read_text
from .work import CONCEPT_FILE, KIT_FOR, SEALED_FILES

# ---------------------------------------------------------------- the lint of a written round
#
# The rulebook (references/standards.md) holds the rules for writing items. What can be checked
# mechanically is checked here, by `finish-prepare` (a round prepared ahead) and by `keys` (the
# author's own check), in two categories:
#
#   blocking   definite problems: a malformed key header (rule 9, check_key_headers), a kit
#              or kit section that is missing (rule 8) and a D-dimer in DDU (rule 3.4). Nothing
#              is stashed.
#   review     judgement calls, found by heuristics: an abbreviation in the presented text that
#              is not spelled out at first use (rule 5), a D-dimer value without FEU (rule 3.4),
#              time anchors that look mixed
#              (rule 6), a card whose key nests with a known one (rule 13, known facts) and a
#              card whose blank is a judgement (rule 13, #554). The author revises once; what is
#              still found is accepted with a warning. One that the author's last `keys` showed,
#              on text not changed since, is accepted as it stands (lint_judged, #924).
#
# The lint prints file names, key ids, section names and counts only. What it found (the
# abbreviations, the phrases) names content, so it goes to lint.md beside the sealed files.


def under_the_hood_expected(plan, kit_questions=None):
    """Did a round prepared before #930 expect an Under the hood note in the kit of its last part? A plan that
    says so, or one whose basis question the author skipped (`kit_questions`, the text of kit_questions.md, has
    the skip line) unless the learner had turned the notes off (`note_if_skipped` false, issue #113). Such a
    round is played as it was written; no new one has a note (concept_expected)."""
    plan = plan or {}
    if plan.get("under_the_hood") is True:
        return True
    basis = plan.get("basis_question")
    return (
        isinstance(basis, dict)
        and basis.get("note_if_skipped") is not False
        and basis_skipped(kit_questions)
    )


def concept_expected(plan):
    """Does the round have an Under the hood explanation (rule 17)? One prepared claims first while the setting
    is on (the plan's `under_the_hood`), since nobody reads it after the checker, who reads it by its claims. A
    round written at the session has no `claims_first` in its plan."""
    plan = plan or {}
    return plan.get("claims_first") is True and plan.get("under_the_hood") is True


STANDARDS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "references",
    "standards.md",
)
LINT_FILE = "lint.md"
# in next/: which judgement calls the author's last check showed, as digests alone (#924)
LINT_SEEN_FILE = "lint_seen.json"
# Rule 8: the sections a kit must have, each under a Markdown heading that starts with the name.
# kit_questions.md has one heading per question ("## Q1") instead, and "Reading" only in a round
# without a case. Both kits end with "Listening" unless the learner turned listening off: one
# line per topic of the kit ("Q1 | points: … | names: … | broad: …", written by the author: the
# point and its failure points, the topic's keywords and the broader field's, issues #210, #238).
KIT_CASE_SECTIONS = (
    "Reveal",
    "Model answer",
    "Differential",
    "Briefing",
    "Reading",
)  # the rubric: in the key; no "Pearls" since issue #749 (a kit that has it is read as before)
KIT_READING = "Reading"
KIT_LISTENING = "Listening"
# Both kits also have "Figures" unless the learner turned figures off (ADR 0016; rule 8's Figures
# section in standards_kits_figures.md): one line per visual finding that is a rubric element or the
# decisive datum of a short question, written by the author, and under it the figure the checker
# verified, or "none found":
#   case.2 | must show: <what the image must show>
#   - <http(s) link> | <source>[ (sign-in)] | look: <what to look at>
# or, alone, "none: <why>" when no finding qualifies. Its lint warns and never blocks.
KIT_FIGURES = "Figures"
FIGURE_SLOT_RE = re.compile(
    r"^[*_`]*(Q[1-9][0-9]?|case)(?:\.(\d+)|[ \t]+(decisive))[*_`]*[ \t]*(?:\||$)", re.I
)
# The feedback's finished text sits in the kits as prepared blocks (rule 8; ADR 0009), one per
# part of an item's feedback and one per rubric element and mark it can lose a mark by:
#   <!-- block: Q1 model -->           the item's own text (BLOCK_ITEM_KINDS)
#   <!-- block: Q4.2 missed -->        the 2nd element of Q4's rubric block, marked missed
#   <!-- /block -->
# An item the plan gives an evidence depth beyond the first also has a `deeper` block. Since
# issue #749 the feedback teaches each point once: an element answered well has its step line and
# no block, and the case has no pearls. A kit written before that holds an `n hit` block per
# element and `case pearls`: allowed (BLOCK_ITEM_OPTIONAL, RUBRIC_MARKS), never asked for.
BLOCK_RE = re.compile(
    r"<!--[ \t]*block:[ \t]*([A-Za-z0-9_]+?)(?:\.(\d+))?[ \t]+([A-Za-z]+)[ \t]*-->[ \t]*\n"
    r"(.*?)\n?[ \t]*<!--[ \t]*/block[ \t]*-->",
    re.S,
)
BLOCK_OPEN_RE = re.compile(r"<!--\s*block\b")
BLOCK_ITEM_KINDS = {
    "mcq": ("reveal", "model", "distractors", "hit", "missed"),
    "focused": ("reveal", "model", "decisive"),
    "case": ("reveal", "model", "differential"),
}
BLOCK_ITEM_OPTIONAL = {"case": ("pearls",)}
ELEMENT_BLOCK_MARKS = ("partial", "missed")  # a block per element and mark that costs marks
BLOCK_DEEPER = "deeper"
KIT_DEEPER = BLOCK_DEEPER
# The Under the hood explanation (rule 17, standards_concept.md; ADR 0017): one a round, in a sealed file of its
# own (CONCEPT_FILE), which holds it as the one block `<key id> concept` of the item it belongs to. Before #930 a
# round had a note of at most 150 words in the kit of its last part, the block `<id> hood`: a round prepared then
# is still played as it was written (is_hood_block, hood_parts), and no kit written since may hold either.
KIT_HOOD = "Under the hood"
BLOCK_HOOD = "hood"
BLOCK_CONCEPT = "concept"
CONCEPT_MIN_WORDS, CONCEPT_MAX_WORDS = 500, 1000
CONCEPT_OPENING_MAX = 2  # sentences of its first paragraph, on what it has to do with the item
CONCEPT_CLAIM_RE = re.compile(r"hc\d+\Z")  # the id of a claim of its own (claims_concept.jsonl)
# the line above its block that names the concept, by which its repeats are counted (#931)
CONCEPT_NAMES_RE = re.compile(
    r"<!--[ \t]*concept[ \t]*:([^|\n]*)\|[ \t]*also[ \t]*:([^\n]*?)-->", re.I
)
HEAD_FIGURE_RE = re.compile(r"(?<![\w-])\d")  # not that of a name: B12, COVID-19
CONCEPT_FIGURE_RE = re.compile(r"\d+(?:[.,]\d+)*")
CONCEPT_NOT_ITS = (
    "claims_case.jsonl"  # the case's: an explanation that belongs to a question cites none of it
)
HOOD_MARKUP = " \t*_#>`"
KIT_QUESTION_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]*[*_`]*(Q[1-9][0-9]?)\b", re.I | re.M)
LISTEN_BULLET_RE = re.compile(r"^[ \t>]*(?:[-*+]|\d+[.)])?[ \t]*")
LISTEN_TOPIC_RE = re.compile(r"^[*_`]*(Q[1-9][0-9]?|case)[*_`]*[ \t]*(?:\||$)", re.I)
# the topic line's names to search by (issue #210): disease, organism or drug names and their
# synonyms, separated by ";", in plain words: no link, no markup. Parentheses, hyphens,
# apostrophes and digits are names' own ("COVID-19", "Crohn's", "mucormycosis (Mucorales)")
LISTEN_NAMES_RE = re.compile(r"^[*_`]*(names|broad)[*_`]*[ \t]*:[ \t]*(.*)$", re.I)
LISTEN_NAMES_NOT_PLAIN_RE = re.compile(r"[\[\]<>*_`#{}\\]|://|\bwww\.|\.(?:com|org|net)\b", re.I)
HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]*(.+?)[ \t#:]*$", re.M)

# Rule 5: the abbreviations that need no spelling out are listed in the rulebook, between these
# two markers. That list is the only source: there is no copy of it here.
ABBREVIATIONS_RE = re.compile(
    r"<!--\s*common-abbreviations\s*-->(.*?)<!--\s*/common-abbreviations\s*-->", re.S
)
ABBREVIATION_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,6})s?(?![A-Za-z0-9])")
ROMAN_RE = re.compile(r"^[IVX]+$")

# Rule 6: phrases that count from now, and phrases that count from a numbered day.
_NUM = r"(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|few|several|couple of)"
_ORD = r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)"
TIME_NOW_RE = re.compile(
    r"\b" + _NUM + r"\s+(?:minutes?|mins?|hours?|hrs?|days?|nights?|weeks?)\s+ago\b"
    r"|\bsince\s+(?:this\s+morning|yesterday|last\s+night|last\s+week)\b"
    r"|\b(?:this\s+morning|yesterday|last\s+night|earlier\s+today)\b",
    re.I,
)
TIME_DAY_RE = re.compile(
    r"\bday\s*\d+\b|\bday\s+(?:zero|one|two|three|four|five|six|seven|eight|nine|ten)\b"
    r"|\b(?:hospital|admission|post-?operative|post-?op|treatment|ICU)\s+day\b"
    r"|\b" + _ORD + r"\s+(?:hospital\s+|admission\s+|post-?operative\s+)?day\b|\bPOD\s*\d+\b",
    re.I,
)
QUESTION_START_RE = re.compile(r"(?m)^(?=[ \t>*_#]{0,6}(?:Question|Q)[ \t]*\d+)")

# Rule 3.4 (#466): D-dimer in FEU only. An assay-unit label the rule bars ("DDU", "D-dimer units")
# is blocking anywhere in the round's files: a key that turns on converting units must name one.
# A D-dimer value with a mass unit and no "FEU" near it is a judgement call.
DDU_RE = re.compile(r"(?<![A-Za-z0-9])DDUs?(?![A-Za-z0-9])|\bD-?\s?dimer[ \t]+units?\b", re.I)
D_DIMER_VALUE_RE = re.compile(
    r"\bD-?\s?dimers?\b[^\n.;]{0,60}?\d+(?:[.,]\d+)?[ \t]*(?:µg|μg|ug|mg|ng)[ \t]*/[ \t]*(?:dL|mL|L)\b",
    re.I,
)


# Claims first (spec #394, issue #402; references/author_claims.md, standards_lint_claims.md): with the
# plan's `claims_first` true, every factual sentence of a prepared block ends with the ids of the
# claims it rests on, in square brackets, "[qc3]" or "[qc3, cc1]", and every card names them on
# a `claims:` line; so does every factual sentence of a key's prose (#939, key_citations). A claim id is a claim's `id`
# (letters, digits, '.', '_' or '-', a letter in it: "[12]" is no marker). A sentence is
# factual, for the lint, when it holds a digit (outside a link or a marker) or one of the words of
# CITATION_WORDS_RE, and in a key also when it says that something settles or decides, is needed or should
# be done (KEY_DEMAND_RE); a heading, a source line and a reveal block are not checked. The draft strips
# the markers, so the examiner and the learner never see them; none may stand in a present block
# or the results bank.
CLAIM_ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
CITATION_MARK_RE = re.compile(  # never a link's text: "[NICE](https://...)" is not a marker
    r"[ \t]*\[[ \t]*(%s(?:[ \t]*,[ \t]*%s)*)[ \t]*\](?!\()" % (CLAIM_ID_PATTERN, CLAIM_ID_PATTERN)
)
CITATION_END_RE = re.compile(r"(?:%s)$" % CITATION_MARK_RE.pattern)  # a marker that ends a text
CITATION_LIST_MARK_RE = re.compile(r"^[ \t>]*(?:[-*+]|[0-9]{1,3}[.)])[ \t]+")  # "1. ", "- "
CITATION_WORDS_RE = re.compile(
    r"\b(?:recommend\w*|(?:contra)?indicated|first-line|second-line|guidelines?)\b", re.I
)
# What a key says of a test or a treatment without a figure (#939): `torvin settles the diagnosis`, in the
# round of #936, had neither a digit nor a word of CITATION_WORDS_RE, so nobody asked for its source. Not what
# an answer has to hold to score, which is the key's own business (_KEY_SCORING_RE)
KEY_DEMAND_RE = re.compile(
    r"\b(?:settl(?:e|es|ed|ing)|decid(?:e|es|ed|ing)|decisive|clinch(?:es|ed)?)\b"
    r"|\b(?:is|are|was|were|be|been|not|still|also|always|never)\s+(?:\w+ly\s+)?"
    r"(?:needed|required|necessary|essential|mandatory|warranted|called\s+for)\b"
    r"|\b(?:needs?|requires?|should|must|ought\s+to|ha(?:s|ve)\s+to)\b",
    re.I,
)
_ANSWERING = r"(?:the\s+)?(?:full\s+|half\s+)?(?:learners?|answers?|candidates?|examiners?|marks?|credit|scores?)"
_KEY_SCORING_RE = re.compile(
    r"\b%s\b[^.;:]{0,30}?\b(?:needs?|requires?|should|must|ought\s+to|ha(?:s|ve)\s+to)\b"
    r"|\b(?:needs?|requires?|must\s+(?:give|name|state|say|mention|include|have))\s+(?:both\s+)?"
    r"(?:the|a|an|its|his|her|their)?\s*(?:reasons?|reasoning|rationale|why)\b"
    r"|\bscor(?:e|es|ed|ing)\s*(?:at\s+most\s+|at\s+least\s+|of\s+|:\s*)?[0-5](?:\.5)?\b(?:\s*(?:/|of|out\s+of)\s*5\b)?"
    r"|(?<![\w.])[0-5](?:\.5)?\s*/\s*5\b(?!\s*\w*(?:mm|mg|mL))"
    r"|\b(?:must|should|needs?\s+to|ha(?:s|ve)\s+to)\s+(?:also\s+)?(?:name|state|mention|say|justify)\b"
    % _ANSWERING,
    re.I,
)
# Three kinds of line in a key are its own business (the review of #939 found 19 of 28 such lines flagged):
#
#   how it is marked      `Scoring: 5 = all elements; 4 = without the dose`, `At most 3 without the reason`: a bare
#                         number up to 5 is a score, and what it `needs` is an answer's
#   what is accepted      `Acceptable: …`, `Unacceptable: …`: the same, but for a word of CITATION_WORDS_RE
#   the patient's own     a number that stands in the item's own text, with the same unit if it has one, and neither
#                         bounds (`above 65`, `for 3 days`) nor is a dose
#
# A figure with a unit is a figure in all of them: a dose in the scoring line is asked for its claim.
_DOSE = (
    r"(?:m?g|[m\u00b5\u03bcu]g|mcg|ng|kg|m?l|m?mol|m?iu|units?|(?:micro|milli)?grams?|tablets?|capsules?|doses?|puffs?"
    r"|drops?|times)\b(?!\s*/\s*(?:d?l|m?mol|min)\b)"
)
_UNIT = (
    r"(?:[%%\u2030\u00b0]|%s|(?:d?l|[\u00b5\u03bcu]mol|m?mol|m?g|mm(?:hg)?|cm|kpa|bpm|lit(?:re|er)s?|h|hrs?|min|s|hours?"
    r"|minutes?|seconds?|days?|nights?|weeks?|months?|years?|beats|breaths|per|courses?|cycles?)\b)"
    % _DOSE
)
_SCORE = r"(?<![\w.,/-])[0-5](?:[.,]5)?(?:\s*(?:[-\u2013]|to|or)\s*[0-5](?:[.,]5)?)?"
_BARE = r"(?![\w%%]|[.,/]\d|\s*[-\u2013/]?\s*%s)" % _UNIT
_KEY_SCORE_RE = re.compile(
    r"(?:\A|(?<=[;,(:]))[\s*_]*%(n)s\s*(?:[=:]|[-\u2013\u2014]\s)|\(\s*%(n)s\s*\)|%(n)s\s+(?:at\s+(?:most|best)|marks?)\b"
    r"|\b(?:at\s+most|not?\s+more\s+than|max(?:imum)?(?:\s+of)?|capped\s+at|worth|gives|gets|earns)\s+%(n)s"
    r"(?=\s*(?:[.,;:)](?!\d)|\Z|(?:without|if|when|where|unless|for|with|because)\b))"
    % {"n": _SCORE},
    re.I,
)
_SCORE_ALONE_RE = re.compile(_SCORE + _BARE, re.I)
_KEY_OPENS = r"\A[\s>*_`-]*"
_MARKS_LINE_RE = re.compile(
    _KEY_OPENS
    + r"(?:scor(?:ing|es?)|marks?|marking|grading|credit|mastery|(?:full|half|partial)(?:\s+(?:marks?|credit))?)"
    r"\b[^.:=]{0,40}[:=]|%s(?:(?:mastery|(?:full|half|partial)\s+(?:marks?|credit))\b|[0-5](?:\.5)?\s*=)"
    % _KEY_OPENS,
    re.I,
)
_MARKS_RE = re.compile(r"\b(?:full|half|partial|extra|any|no)\s+(?:marks?|credit)\b", re.I)
_ACCEPTS_RE = re.compile(
    _KEY_OPENS + r"(?:(?:also|other|not)\s+)?(?:un)?accept(?:able|ed)?\b[^.:]{0,40}:", re.I
)
_BOUNDS_RE = re.compile(
    r"(?:\b(?:above|over|below|under|beyond|than|least|most|up\s+to|until|within|for|every|after)|[<>\u2264\u2265])\s*\Z",
    re.I,
)
_BOUNDED_RE = re.compile(
    r"\s*(?:\+|or\s+(?:more|less|above|over|below|higher|lower|older|younger)\b|[-\s]*%s)" % _DOSE,
    re.I,
)
_FIGURE_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)(?:[-\s]?(?=(%s)))?" % _UNIT, re.I
)  # a number, and its unit
# the lines of a sealed file that stand after its last key and are none of it (author.md §3)
_AFTER_KEYS_RE = re.compile(
    r"^[ \t>#*_`.)0-9-]*(?:pre-?flight|novelty|verification\b|(?:guideline[ \t]+)?region[ \t*_`]*:)",
    re.I | re.M,
)
CITATION_SOURCE_LINE_RE = re.compile(r"^[ \t>*_`-]*(?:sources?|references?)[ \t*_`]*:", re.I)
CITATION_LINK_RE = re.compile(r"\]\([^)]*\)|https?://\S+|\bwww\.\S+", re.I)
CITATION_SPLIT_RE = re.compile(
    r"(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bvs\.)(?<!\bal\.)(?<!\bcf\.)(?<!\bca\.)"
    r"[\"')*_]*[ \t]+(?=[^a-z \t])"
)
CITATION_UNCHECKED_KINDS = ("reveal",)


def citation_ids(text):
    """The claim ids a text cites, in order, each once (markers CITATION_MARK_RE)."""
    out = []
    for m in CITATION_MARK_RE.finditer(text or ""):
        for cid in re.split(r"[ \t]*,[ \t]*", m.group(1)):
            if re.search(r"[A-Za-z]", cid) and cid not in out:
                out.append(cid)
    return out


def strip_citations(text):
    """A text without its claim markers, as the examiner and the learner get it."""
    return CITATION_MARK_RE.sub(
        lambda m: m.group(0) if not re.search(r"[A-Za-z]", m.group(1)) else "", text or ""
    )


def _without_own(bare, own):
    """A sentence of a key without the numbers that are its patient's: those that stand in the item's `own` text, but
    for a bound or a dose."""

    def read(m):
        return m.group(1), (m.group(2) or "").lower().rstrip("s")

    theirs = set(map(read, _FIGURE_RE.finditer(own or "")))
    bare_of = {number for number, _ in theirs}

    def gone(m):
        number, unit = read(m)
        known = {(number, unit), (number, "")} & theirs if unit else number in bare_of
        bound = _BOUNDS_RE.search(bare[: m.start()]) or _BOUNDED_RE.match(bare[m.end() :])
        return " " if known and not bound else m.group(0)

    return _FIGURE_RE.sub(gone, bare)


def _is_factual(bare, key, own="", marks=False):
    """Whether a sentence, without its links and markers, states a fact (uncited_said). `marks`: the line it stands
    in says how the item is marked."""
    if not key:
        return bool(re.search(r"[0-9]", bare) or CITATION_WORDS_RE.search(bare))
    marks, accepts = marks or bool(_MARKS_RE.search(bare)), bool(_ACCEPTS_RE.match(bare))
    bare = _KEY_SCORE_RE.sub(" ", _KEY_SCORING_RE.sub(" ", bare))
    bare = _SCORE_ALONE_RE.sub(" ", bare) if marks or accepts else bare
    if re.search(r"[0-9]", _without_own(_KEY_NUMBER_RE.sub(" ", bare), own)):
        return True
    return bool(
        not marks and (CITATION_WORDS_RE.search(bare) or not accepts and KEY_DEMAND_RE.search(bare))
    )


def uncited_sentences(text, key=False, own=""):
    """How many sentences uncited_said finds."""
    return len(uncited_said(text, key, own))


def uncited_said(text, key=False, own=""):
    """The factual sentences of a prepared block that do not end with a claim marker (claims
    first): the lint's simple rule, so that it can be tested. A line is split into sentences at
    '.', '!' or '?' followed by a space and no lower-case letter ("e.g.", "vs." do not split); a
    marker after the full stop counts as before it. A sentence is factual when, without its links
    and markers, it holds a digit or a word of CITATION_WORDS_RE; headings and source lines are
    not checked. A table row is one sentence: its marker may close its last cell. `key`: the text is a
    key's prose (key_says), where a sentence is factual too when it says that something settles or decides, is
    needed or should be done, and where the number of a question, an option or a topic, a score and what stands in
    the item's `own` text are no figures, nor what is accepted a demand."""
    out = []
    for line in (text or "").splitlines():
        if not line.strip() or HEADING_RE.match(line) or CITATION_SOURCE_LINE_RE.match(line):
            continue
        line = re.sub(
            r"([.!?]+)(%s)" % CITATION_MARK_RE.pattern,
            lambda m: m.group(2) + m.group(1),
            CITATION_LIST_MARK_RE.sub("", line),  # a list's number is no fact, nor a sentence
        )
        marks = bool(key and _MARKS_LINE_RE.match(line))
        for sentence in CITATION_SPLIT_RE.split(line):
            bare = strip_citations(CITATION_LINK_RE.sub(" ", sentence))
            if not _is_factual(bare, key, own, marks):
                continue
            tail = sentence.rstrip(" \t.!?:;|*_\"')")
            m = CITATION_END_RE.search(tail)  # the last marker: "a [qc1]; b [qc2]." is cited
            if not (m and citation_ids(m.group(0))):
                out.append(" ".join(sentence.split()))
    return out


def line_sentences(line):
    """A line of a prepared block as the claims-first lint reads it: (the line with each claim
    marker that follows a full stop moved before it, [(start, end)] of its sentences in that
    line, a list's own mark left out, the space after a sentence kept with it)."""
    mark = CITATION_LIST_MARK_RE.match(line)
    head = mark.end() if mark else 0
    line = line[:head] + re.sub(
        r"([.!?]+)(%s)" % CITATION_MARK_RE.pattern,
        lambda m: m.group(2) + m.group(1),
        line[head:],
    )
    spans, at = [], head
    for m in CITATION_SPLIT_RE.finditer(line, head):
        spans.append((at, m.end()))
        at = m.end()
    spans.append((at, len(line)))
    return line, [(a, b) for a, b in spans if line[a:b].strip()]


def block_sentences(text):
    """The sentences of a prepared block or a key's prose, in order, as `line_sentences` splits
    them; headings and source lines left out."""
    out = []
    for line in (text or "").splitlines():
        if not line.strip() or HEADING_RE.match(line) or CITATION_SOURCE_LINE_RE.match(line):
            continue
        line, spans = line_sentences(line)
        out += [line[a:b].strip() for a, b in spans]
    return out


def key_prose(sealed_text):
    """{key id: its prose} in a sealed file: the text after its key header and rubric, before the
    next key, the text to present or the results bank."""
    text = sealed_text or ""
    starts = list(re.finditer(r"<!--[ \t]*key:[ \t]*([A-Za-z0-9_]+)[ \t]*-->", text))
    out = {}
    for i, m in enumerate(starts):
        seg = text[m.start() : starts[i + 1].start() if i + 1 < len(starts) else len(text)]
        stop = re.compile(r"<!--[ \t]*(?:present:|bank\b)").search(seg, m.end() - m.start())
        out[key_id(m.group(1))] = RUBRIC_RE.sub(
            "", KEY_RE.sub("", seg[: stop.start()] if stop else seg)
        )
    return out


def key_says(prose):
    """A key's prose (key_prose) without what stands after the last key of its file: the pre-flight line, the
    novelty line and the verification list, which state no fact and hold no claim ids (author_claims.md §3)."""
    after = _AFTER_KEYS_RE.search(prose or "")
    return prose[: after.start()] if after else prose or ""


# A word of rank or comparison (issue #423): with `claims_first`, a sentence that cites claims
# and holds one of these words when none of its cited claims' statements does says more than its
# claims (author_claims.md §3). "at least" and "at most" are bounds, not ranks: not counted; nor
# "only" before a figure ("only 38% responded"), which bounds a number the claim must hold anyway.
RANK_WORD_RE = re.compile(
    r"(?<!\bat )\b(main(?:ly)?|only(?![ \t]+[0-9])|first[- ]line|second[- ]line|strongest|preferred"
    r"|equal(?:ly)?|best|most|least|always|never)\b",
    re.I,
)


def rank_family(word):
    """A rank word as one family: "mainly" is "main", "first line" "first-line"."""
    w = re.sub(r"[ ]", "-", word.lower())
    return {"mainly": "main", "equally": "equal"}.get(w, w)


def rank_words(text):
    """The families of the rank words a text holds (RANK_WORD_RE), in order, each once."""
    out = []
    for m in RANK_WORD_RE.finditer(text or ""):
        w = rank_family(m.group(1))
        if w not in out:
            out.append(w)
    return out


def rank_beyond(sentence, statements):
    """The rank words of a cited sentence that none of its cited claims' statements holds
    (`statements`: {claim id: statement}); a sentence that cites no known claim: none."""
    ids = [cid for cid in citation_ids(sentence) if cid in statements]
    if not ids:
        return []
    held = set()
    for cid in ids:
        held.update(rank_words(str(statements.get(cid) or "")))
    bare = strip_citations(CITATION_LINK_RE.sub(" ", sentence))
    return [w for w in rank_words(bare) if w not in held]


def key_rank_sentences(sealed_text, statements):
    """[(key id, sentence, [rank words])] of a sealed file: each sentence of a key's prose with a
    word of rank or comparison that none of its cited claims holds (rank_beyond)."""
    out = []
    for kid, prose in key_prose(sealed_text).items():
        for sentence in block_sentences(prose):
            extra = rank_beyond(sentence, statements)
            if extra:
                out.append((kid, sentence, extra))
    return out


def rank_problems(files, plan=None, statements=None, revised=False):
    """Claims first (issue #423): a word of rank or comparison (RANK_WORD_RE) in a sentence whose
    cited claims hold none of it. In a key's prose it is blocking (the key is what the learner is
    graded against, and the author's own `keys` check finds it before handing in), but after the
    one revision (`revised`) a note: the round is never stopped or sent back again for it, and the
    evidence file shows the sentence to the examiner (claims_checks `_findings`). In a prepared
    block a note (a warning: the item check reads the teaching, and a sentence it finds beyond its
    claims is narrowed or taken out, mending.py). Returns (blocking, notes):
    file names, key and block ids, the words and counts only."""
    if not (plan or {}).get("claims_first") or not isinstance(statements, dict):
        return [], []
    blocking, notes = [], []

    def found(text):
        words, n = [], 0
        for sentence in block_sentences(text):
            extra = rank_beyond(sentence, statements)
            if extra:
                n += 1
                words += [w for w in extra if w not in words]
        return n, words

    for sealed in SEALED_FILES:
        per_key = {}
        for kid, _, extra in key_rank_sentences(files.get(sealed) or "", statements):
            n, words = per_key.get(kid, (0, []))
            per_key[kid] = (n + 1, words + [w for w in extra if w not in words])
        for kid, (n, words) in per_key.items():
            line = "%s, key %s: %d sentence%s with a word of rank or comparison (%s) that no " % (
                sealed,
                kid,
                n,
                "" if n == 1 else "s",
                ", ".join(words),
            )
            if revised:
                notes.append(line + "claim it cites holds: shown to the examiner")
            else:
                blocking.append(
                    line + "claim it cites holds: say no more than the claims, or cite the claim "
                    "that holds it (references/standards_lint_claims.md)"
                )
    for kit in KIT_FOR.values():
        text = files.get(kit)
        if not text:
            continue
        for bid, body in parse_blocks(CARD_RE.sub("", text), kit)[0].items():
            if bid.rsplit(" ", 1)[-1] in CITATION_UNCHECKED_KINDS:
                continue
            n, words = found(body)
            if n:
                notes.append(
                    "%s, block %s: %d sentence%s with a word of rank or comparison (%s) that no "
                    "claim it cites holds (references/standards_lint_claims.md)"
                    % (kit, bid, n, "" if n == 1 else "s", ", ".join(words))
                )
    return blocking, notes


# A recommendation's grade in the teaching (issue #668): feedback_guide.md §3 allows it at most as
# a short parenthesis, once a point. A strength mark names one graded recommendation; a sentence
# with none counts once for its quality marks ("level of evidence B", "low-quality evidence").
GRADE_STRENGTH_RE = re.compile(
    r"\(\s*class\s+(?:I{1,3}|II[ab]|[123][ab]?)\s*(?:\)|,\s*(?:%(level)s|(?-i:LOE)))"
    r"|\bclass\s+(?:I{1,3}|II[ab]|[123][ab]?)\b,?\s*(?:recommendation|%(level)s|(?-i:LOE))"
    r"|(?-i:\bCOR)\s*:?\s*(?:[123][ab]?|I{1,3}|II[ab])\b"
    r"|\b(?:strong|weak|conditional|discretionary)\s+recommendation"
    r"|\((?:strong|weak|conditional)\s*[,;]"
    r"|\bgrade\s+(?-i:[12][A-D])\b|(?-i:\(\s*[12][A-D]\s*\)|\(\s*[A-E]-?I{1,3}\s*\))"
    # a class's "level" is one of evidence (level A, level of evidence B), never a level of care
    % {"level": r"level\s+(?:of\s+evidence\b|(?-i:[A-C])\b)"},
    re.I,
)
GRADE_QUALITY_RE = re.compile(
    r"\blevel\s+of\s+evidence\b|(?-i:\bLOE\b)|\bevidence\s+level\b|\blevel\s+(?-i:[ABC])\b"
    r"|\b(?:high|moderate|low|very[- ]low)[- ](?:quality|certainty)\s+(?:of\s+)?evidence\b",
    re.I,
)


def graded_recommendations(text):
    """How many graded recommendations a prepared block states, by the simple rule of #668: per
    sentence (block_sentences: headings and source lines left out), its strength marks
    (GRADE_STRENGTH_RE), or one when it has none but a quality mark (GRADE_QUALITY_RE)."""
    n = 0
    for sentence in block_sentences(text):
        strength = len(GRADE_STRENGTH_RE.findall(sentence))
        n += strength or (1 if GRADE_QUALITY_RE.search(sentence) else 0)
    return n


def graded_paragraphs(text):
    """How many paragraphs of feedback as sent (split at blank lines) state more than one graded
    recommendation (graded_recommendations; issue #668): `save` warns on them."""
    paras = re.split(r"\n[ \t]*\n", text or "")
    return sum(1 for p in paras if graded_recommendations(p) > 1)


def grade_problems(files):
    """Warnings, never a stop (issue #668): a prepared block (every kind but `reveal`) that states
    more than one graded recommendation, where feedback_guide.md §3 allows a grade once a point.
    File names, block ids and counts only."""
    notes = []
    for kit in KIT_FOR.values():
        text = files.get(kit)
        if not text:
            continue
        for bid, body in parse_blocks(CARD_RE.sub("", text), kit)[0].items():
            if bid.rsplit(" ", 1)[-1] in CITATION_UNCHECKED_KINDS:
                continue
            n = graded_recommendations(body)
            if n > 1:
                notes.append(
                    "%s, block %s: %d graded recommendations; teach the point and give a grade at "
                    "most once, where it changes how firmly to hold it (references/feedback_guide.md "
                    "§3; a warning only)" % (kit, bid, n)
                )
    return notes


def citation_problems(files, plan=None, known=None):
    """Claims first (issue #402): with the plan's `claims_first` true, every factual sentence of a
    prepared block (but a reveal) ends with its claim ids (a key's prose: key_citations), every card has a
    `claims:` line, no claim marker stands in the text to present or the results bank, and, with `known` (the
    claim ids of the folder's claims files, `folder_claim_ids`), every id cited is one of them, what supports
    an item's main decision included. Off: nothing. File names, key and block ids, card numbers and
    counts only."""
    if not (plan or {}).get("claims_first"):
        return []
    problems, cited = [], []
    for sealed in SEALED_FILES:
        for _, _, main, ids in support_cited(files.get(sealed)):
            cited += ids if main else []  # another action without its claim becomes optional
        for prose in key_prose(files.get(sealed) or "").values():
            cited += citation_ids(prose)
    for kit in KIT_FOR.values():
        text = files.get(kit)
        if not text:
            continue
        for bid, body in parse_blocks(CARD_RE.sub("", text), kit)[0].items():
            cited += citation_ids(body)
            if bid.rsplit(" ", 1)[-1] in CITATION_UNCHECKED_KINDS:
                continue
            n = uncited_sentences(body)
            if n:
                problems.append(
                    "%s, block %s: %d factual sentence%s without claim ids (end each with "
                    "'[qc1, qc2]'; references/standards_lint_claims.md)"
                    % (kit, bid, n, "" if n == 1 else "s")
                )
        for c in parse_cards(text, kit)[0]:
            ids = citation_ids("[%s]" % (c.get("claims") or ""))
            cited += ids
            if not ids:
                problems.append(
                    "%s, card %d (%s): no 'claims:' line with the ids of the claims it rests on "
                    "(references/author_claims.md)" % (kit, c["n"], c["item"])
                )
    for name, block, text in presented_text(files):
        if citation_ids(text):
            problems.append(
                "%s: claim ids in the %s block, which the learner or the examiner reads as it "
                "stands: take them out" % (name, block)
            )
    if known is not None:
        unknown = [cid for cid in dict.fromkeys(cited) if cid not in known]
        if unknown:
            problems.append(
                "%d claim id%s cited that no claims file in the folder holds (claims_plan.json, "
                "claims_found.json, claims_<part>.jsonl)"
                % (len(unknown), "" if len(unknown) == 1 else "s")
            )
    return problems


def own_text(files, sealed, kid):
    """What the learner reads of item `kid`: its question, or the case with its results bank; the whole part's where
    the question cannot be told."""
    shown = "\n".join(text for name, _, text in presented_text(files) if name == sealed)
    starts = r"[ \t>*_#]*(?:Question|Q)[ \t]*%s\b" % kid[1:]
    return next((q for q in QUESTION_START_RE.split(shown) if re.match(starts, q, re.I)), shown)


def key_citations(files, plan=None):
    """([problems], [{"file", "where", "detail": the sentence}]) of the factual sentences of the keys' prose
    without claim ids, in a round written claims first (#939). Only his own check asks it of the author, who is
    there and can read the sentence in lint.md: a rule on words that errs is not worth a round sent back, and the
    item check reads the keys after him."""
    problems, rows = [], []
    for sealed in SEALED_FILES if (plan or {}).get("claims_first") else ():
        for kid, prose in key_prose(files.get(sealed) or "").items():
            said = uncited_said(key_says(prose), key=True, own=own_text(files, sealed, kid))
            rows += [{"file": sealed, "where": "key %s" % kid, "detail": x} for x in said]
            if said:
                problems.append(
                    "%s, key %s: %d factual sentence%s of the key without claim ids, named in %s (end each with "
                    "'[qc1, qc2]'; references/standards_lint_claims.md)"
                    % (sealed, kid, len(said), "" if len(said) == 1 else "s", LINT_FILE)
                )
    return problems, rows


CLAIMS_PLAN_FILE = "claims_plan.json"  # the item's claims, from the bank (issue #401)
CLAIMS_PLAN_ASIDE = "set_aside_ids"  # its key for the ids set aside that no item names
CLAIMS_DOUBT_FILE = "claims_doubt.json"  # beside it, the engine's alone: claims.bank_doubt (#905)
CLAIMS_FOUND_FILE = "claims_found.json"  # from the whole bank, by a search (issue #801)
CLAIMS_PART_RE = re.compile(r"^claims_[a-z]+\.jsonl$")  # the author's new claims, per part


def plan_set_aside(plan):
    """The ids of the bank's claims that a claims_plan.json's document set aside: those its items
    name, and the rest (CLAIMS_PLAN_ASIDE)."""
    if not isinstance(plan, dict):
        return set()
    out = {x for x in plan.get(CLAIMS_PLAN_ASIDE) or [] if isinstance(x, str)}
    for item in plan.get("items") or []:
        out.update(c.get("id") for c in (item or {}).get("set_aside") or [])
    return out


def folder_claim_ids(folder):
    """The claim ids of a folder's claims files: the bank's claims (CLAIMS_PLAN_FILE and
    CLAIMS_FOUND_FILE, any object with an `id` and a `statement` inside them) and the
    author's (`claims_<part>.jsonl`, one claim per line). None when the folder holds
    none of them. A line that is not JSON is skipped here."""
    found = folder_claim_statements(folder)
    return None if found is None else set(found)


def repeated_claim_ids(folder):
    """The ids under which the author's files (`claims_<part>.jsonl`) hold a claim that is not the
    one already held under it, there or among the bank's (CLAIMS_PLAN_FILE, CLAIMS_FOUND_FILE): a correction added as a
    second line, or an id of the bank's given to another claim. Such an id carries no key and no card
    (claims_checks.py). The same claim written twice is no fault."""
    held, out = {}, set()

    def says(c):
        return [c.get(k) for k in ("statement", "kind", "tier", "source", "url", "locator")]

    names = sorted(os.listdir(folder)) if folder and os.path.isdir(folder) else []
    for name in (CLAIMS_PLAN_FILE, CLAIMS_FOUND_FILE):
        try:
            plan = load_json(os.path.join(folder, name)) if name in names else {}
        except CmeError:
            plan = {}
        for item in (plan.get("items") if isinstance(plan, dict) else None) or []:
            for c in (item.get("claims") if isinstance(item, dict) else None) or []:
                if isinstance(c, dict):
                    held.setdefault(c.get("id"), says(c))
    for name in names:
        if not CLAIMS_PART_RE.match(name):
            continue
        for line in read_text(os.path.join(folder, name)).splitlines():
            try:
                c = json.loads(line)
            except ValueError:
                continue
            if not (isinstance(c, dict) and isinstance(c.get("id"), str)):
                continue
            if held.setdefault(c["id"], says(c)) != says(c):
                out.add(c["id"])
    return out


def repeated_claims_problem(folder, plan):
    """[the line for repeated_claim_ids, a count only], or [] (and with `claims_first` off). `keys`
    refuses the round for it, before any checker has read the claims; `finish-prepare`, which runs
    after them, never stops for it: it sends the round back once (checks_compose), so that a
    claim changed for it is read again."""
    n = len(repeated_claim_ids(folder)) if (plan or {}).get("claims_first") else 0
    if not n:
        return []
    return [
        "%d claim id%s given to two claims (claims_<part>.jsonl, claims_plan.json): to correct a "
        "claim, replace the line; a new claim takes a new id" % (n, "" if n == 1 else "s")
    ]


# what a key numbers of its own, and no figure: an item, an element, an option, a topic (`CARD-02a`)
_KEY_NUMBER_RE = re.compile(
    r"\b(?:Q\d+|case)(?:\.\d+)?\b|\b[A-Z]{2,8}-\d{1,2}[a-z]?\b|\b[GS]\d{4}\b|\b\d\s+(?:of\s+the\s+)?elements?\b"
    r"|\b(?:topic|question|option|part|stage|rule|element)s?\s+\d+\b(?:\s*(?:,|and|or|to|[-\u2013+&])\s*\d+%s)*"
    r"|\A\s*\d\d?[.)]\s+(?=\S)" % _BARE,
    re.I,
)
_NO_FIGURE = re.compile(  # the only numbers of a key that are no figure: the paper's own
    r"\bQ\d+\b|\b(?:topic|question|option|part)\s+\d+(?=\s*(?:[.,;:)](?!\d)|\Z|(?:is|and)\b))"
    r"|\A\s*\d\d?[.)]\s+(?=\S)",
    re.I,
)


def key_beyond(prose, held_to):
    """The first sentence of a key's prose that states a figure or patients that no claim it cites
    holds (#840), or turns round what they say, or None; one that cites none is held to all of the key's."""
    every = citation_ids(prose)
    for sentence in block_sentences(prose) if every else ():
        ids = citation_ids(sentence)
        said = _NO_FIGURE.sub(" ", strip_citations(sentence))
        held = [x for cid in ids or every for x in held_to.get(cid, [])]
        if (ids or text_has_number(said)) and not text_holds(said, held):
            return sentence
    return None


def forms_note(folder, plan):
    """Lines, or [], that `keys` alone says and that stop nothing (readings.py, #840): the ids of the
    author's claims on a figure whose `reading` is missing or is not what the statement says, and the
    cards and keys on his claims that state another figure or other patients than those do."""
    names = sorted(os.listdir(folder)) if (plan or {}).get("claims_first") and folder else []
    ids, held, explained = [], {}, []
    for name in (n for n in names if CLAIMS_PART_RE.match(n)):
        for line in read_text(os.path.join(folder, name)).splitlines():
            try:
                c = json.loads(line)
            except ValueError:
                continue
            if not (isinstance(c, dict) and re.match(r"[qch]c\d+\Z", str(c.get("id")))):
                continue
            if CONCEPT_CLAIM_RE.match(c["id"]):  # the explanation's: no key or card rests on it
                if claim_needs_signature(c) and not reading_digest(c, c.get("reading")):
                    explained.append(c["id"])
                continue
            held[c["id"]] = claim_holds(dict(c, standing="checked"), c.get("reading"))
            if claim_needs_signature(c) and not reading_digest(c, c.get("reading")):
                ids.append(c["id"])
    out = []
    if ids:
        out.append(
            "no key or card can rest on the figure of %s: its `reading` is missing, or is not all that "
            "the statement says of figures and people (figure_form.md)" % ", ".join(ids)
        )
    if explained:
        out.append(
            "the figure of %s is read once only: its `reading` is missing, or is not all that the statement says "
            "of figures and people (figure_form.md)" % ", ".join(explained)
        )
    unlike = _unlike_claims(folder, names, held)
    if unlike:
        out.append(
            "%s: not in the words of one claim cited there, with all its figures, patients and conditions, so it will "
            "wait or be marked unsigned (author_claims.md §3): use the claim's words and "
            "abbreviations, or, where it states "
            "more figures than the card, write a claim of that one" % ", ".join(unlike)
        )
    return out


def _unlike_claims(folder, names, held):
    """The cards and keys (`card <fact>`, `key <id>`) that rest on the author's claims alone (`held`,
    {id: readings.claim_holds}; a bank claim's form is not known here) and say another figure."""
    out = []
    for name in (n for n in names if n in KIT_FOR.values()):
        for card in parse_cards(read_text(os.path.join(folder, name)), name)[0]:
            ids = citation_ids("[%s]" % (card.get("claims") or ""))
            known = ids and all(cid in held for cid in ids)
            if known and not card_holds(card, [x for cid in ids for x in held[cid]]):
                out.append("card %s" % card.get("fact"))
    for name in (n for n in names if n in SEALED_FILES):
        for kid, prose in key_prose(read_text(os.path.join(folder, name))).items():
            if all(cid in held for cid in citation_ids(prose)) and key_beyond(prose, held):
                out.append("key %s" % kid)
    return out


def folder_claim_statements(folder):
    """{claim id: statement} of a folder's claims files (as `folder_claim_ids` reads them); None
    when the folder holds neither file."""
    found, any_file = {}, False

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("id"), str) and "statement" in x:
                found.setdefault(x["id"], str(x.get("statement") or ""))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    if not folder or not os.path.isdir(folder):
        return None
    for name in sorted(os.listdir(folder)):
        if name in (CLAIMS_PLAN_FILE, CLAIMS_FOUND_FILE):
            texts = [read_text(os.path.join(folder, name))]
        elif CLAIMS_PART_RE.match(name):
            texts = read_text(os.path.join(folder, name)).splitlines()
        else:
            continue
        any_file = True
        for text in texts:
            try:
                walk(json.loads(text))
            except ValueError:
                continue
    return found if any_file else None


# Rule 11: words that belong to the skill's own machinery and never reach the learner.
INTERNAL_TERMS_RE = re.compile(
    r"\brule\s+\d+(?:\.\d+)?\b|\b[\w-]+\.(?:md|json|py)\b|\bcme\.py\b|\bkey[ -]headers?\b"
    r"|\bkits?\b|\bkit_(?:questions|case)\b|\bsealed(?:_\w+)?\b|\blint\b|\bresults bank\b"
    r"|\bverification list\b|\bpublish set\b|\bwork folder\b|\bthe (?:author|checker)\b"
    r"|\bbasis[ -]questions?\b",
    re.I,
)


def internal_terms(text):
    """The words of the skill's own machinery in a text meant for the learner (rule 11), in
    order of appearance, each once."""
    seen = []
    for m in INTERNAL_TERMS_RE.finditer(text or ""):
        w = m.group(0)
        if w.lower() not in [x.lower() for x in seen]:
            seen.append(w)
    return seen


# Issue #554 item 2 (rule 11, feedback_guide.md §6.3): a pointer to another place in the message
# ("the four conditions above", "see above", "as noted earlier") where the feedback should restate
# what decides the answer. "above", "below" and "earlier" in clinical use are no pointers: a value
# (above 38.5, above target), a place (above the knee, above-knee), a time (earlier in pregnancy,
# such as earlier failure, given earlier that day) or "above all". So a pointer is
#   - "see" or "as" with a verb of saying, then the pointer word (see above, as noted earlier);
#   - "as above" or "as below" on its own;
#   - a word for a part of the text before it (the criteria listed above, the above criteria);
#   - a count and up to three words before "above" or "below" (the four conditions I gave
#     above), only when a full stop, a verb such as "are" or a conjunction follows it;
#   - "in the previous section" and the like;
# and none followed by a figure, an article, a reference value or "in", "on", "at", "of" (unless
# "in this message").
_POINT_WORD = r"(?:above|below|earlier|previously|before)"
_SAID = (
    r"(?:noted|mentioned|discussed|described|listed|explained|covered|shown|stated|outlined"
    r"|given|set out)"
)
_PART = (
    r"(?:conditions|criteria|steps|points|rules?|options|factors|features|principles|reasons"
    r"|list|table|section|paragraph|explanation)"
)
_COUNT = r"(?:two|three|four|five|six|seven|eight|nine|ten|\d+)"
_THIS_TEXT = r"(?:this|the)\s+(?:message|feedback|section|answer|text)\b"
_NOT_CLINICAL_AFTER = (
    r"(?!\s*(?:\d|[<>≥≤-]|(?:the|a|an|normal|baseline|range|target|goal|threshold|all|that|this)\b"
    r"|(?:in|on|at|during|of)\b(?!\s+%s)))" % _THIS_TEXT
)
_TEXT_ENDS = (
    r"(?=\s*(?:[.,;:!?)\]]|$|(?:is|are|was|were|apply|applies|hold|holds|still|and|or|also|must"
    r"|should|will|would|can|to|for|when|here|again)\b))"
)
POINTER_BACK_RE = re.compile(
    r"\b(?:see\s+(?:%s\s+)?|as\s+%s\s+)%s\b%s" % (_SAID, _SAID, _POINT_WORD, _NOT_CLINICAL_AFTER)
    + r"|\bas\s+(?:above|below)\b%s" % _NOT_CLINICAL_AFTER
    + r"|\b(?:the|these|those)\s+(?:above|aforementioned|preceding|foregoing)(?:[- ]mentioned)?"
    r"\s+(?:[\w-]+\s+)?%s\b"
    % _PART
    + r"|\b(?:the|these|those)\s+(?:%s\s+)?(?:[\w-]+\s+)?%s\s+(?:%s\s+)?(?:above|below|earlier)\b%s"
    % (_COUNT, _PART, _SAID, _NOT_CLINICAL_AFTER)
    + r"|\bthe\s+%s\s+(?:[\w-]+\s+){1,3}?(?:above|below)\b%s%s"
    % (_COUNT, _NOT_CLINICAL_AFTER, _TEXT_ENDS)
    + r"|\b(?:in|see)\s+the\s+(?:previous|preceding|earlier|last)\s+"
    r"(?:section|paragraph|part|message|answer|table|list)\b",
    re.I,
)


def pointers_back(text):
    """The pointers to another place in a feedback message (issue #554, rule 11), in
    order of appearance, each once."""
    seen = []
    for m in POINTER_BACK_RE.finditer(text or ""):
        if m.group(0) not in seen:
            seen.append(m.group(0))
    return seen


# Issue #554 item 4 (rule 13, standards_cards.md): a blank that holds a judgement call ("once
# clinically reasonable", "when appropriate", "consider") rather than a fact one can check. Only
# the blanks are read: a judgement in the statement around them is its setting. A blank with a
# figure in it (stable for 24 hours, positive above 0.5) is a criterion, and so are "as safe as"
# (a comparison) and "indicated by" (a named trigger).
JUDGEMENT_RE = re.compile(
    r"\bclinically\s+(?:appropriate|reasonable|indicated|safe|stable|acceptable|justified)\b"
    r"|\b(?:when|where|if|as|once)\s+(?:appropriate|indicated|reasonable|safe|stable|feasible)\b"
    r"(?!\s+(?:as|by)\b)"
    r"|\bclinical\s+judge?ment\b|\bdiscretion\b|\bcase[- ]by[- ]case\b|\bindividuali[sz](?:ed|e)\b"
    r"|\bconsider(?:ed|ing)?\b|\bon\s+clinical\s+grounds\b",
    re.I,
)
FIGURE_RE = re.compile(r"\d")


def is_judgement(blank):
    """Does a card's blank read as a judgement call, not a fact (rule 13, #554)?"""
    return bool(JUDGEMENT_RE.search(blank)) and not FIGURE_RE.search(blank)


def judgement_cards(files):
    """Rule 13 (issue #554), as a judgement call: the kits' cards with a blank that reads as a
    judgement, not a fact. [{rule: 13, check: "judgement", file, where, detail}]; the detail
    quotes the blank, so it goes to lint.md only."""
    found = []
    for kit in KIT_FOR.values():
        for c in parse_cards(files.get(kit), kit)[0]:
            hits = [a.strip() for _, a in cloze_blanks(c.get("cloze")) if is_judgement(a)]
            if hits:
                found.append(
                    {
                        "rule": 13,
                        "check": "judgement",
                        "file": kit,
                        "where": "card %d (%s)" % (c["n"], c["item"]),
                        "detail": "%s: %s" % (c.get("fact") or "", "; ".join(hits)),
                        "on": _card_text(c),
                    }
                )
    return found


def common_abbreviations(path=None):
    """The abbreviations the rulebook lists as needing no spelling out (rule 5), or None when the
    rulebook or its list cannot be read."""
    try:
        m = ABBREVIATIONS_RE.search(read_text(path or STANDARDS_FILE))
    except OSError:
        return None
    if not m:
        return None
    return {w for w in re.split(r"[\s,;]+", m.group(1).strip()) if w}


def kit_headings(text):
    return [h.strip().strip("*_`").strip().lower() for h in HEADING_RE.findall(text or "")]


def kit_section(text, name):
    """The body of the kit's first section whose heading starts with `name` (to the next
    heading), or None when there is no such heading."""
    heads = list(HEADING_RE.finditer(text or ""))
    for i, m in enumerate(heads):
        if m.group(1).strip().strip("*_`").strip().lower().startswith(name.lower()):
            return text[m.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)]
    return None


def listening_topics(text):
    """The "Listening" section of a kit, read: {topic id: {"names": text or None, "broad": text
    or None}} in the order written ("Q1", …, "case"), or None when the kit has no such section.
    A line that starts with a key id is a topic's: its `names:` field holds the topic's keywords
    and its `broad:` field the broader field's (None for a field it does not have). Any other
    line is passed over (a kit of an older version has candidate episodes under each topic)."""
    body = kit_section(text, KIT_LISTENING)
    if body is None:
        return None
    topics = {}
    for line in body.splitlines():
        line = LISTEN_BULLET_RE.sub("", line, count=1).strip()
        m = LISTEN_TOPIC_RE.match(line) if line else None
        if not m:
            continue
        kid = m.group(1)
        kid = "case" if kid.lower() == "case" else kid.upper()
        current = topics.setdefault(kid, {"names": None, "broad": None})
        for field in line.split("|")[1:]:
            n = LISTEN_NAMES_RE.match(field.strip())
            if n and current[n.group(1).lower()] is None:
                current[n.group(1).lower()] = n.group(2).strip()
    return topics


def listening_names_flaw(names):
    """What is wrong with a topic line's `names:` field (issue #210), as a word that names no
    content: None when it holds at least one name, the names separated by ";" in plain words."""
    if not [n for n in names.split(";") if n.strip(" \t,.")]:
        return "empty"
    if LISTEN_NAMES_NOT_PLAIN_RE.search(names):
        return "not plain text"
    return None


def listening_names(files, plan=None):
    """Rule 8, the author's keywords (issues #210, #238), on each topic line of the kits'
    Listening sections: ([blocking], [notes]). A `names:` or `broad:` field that is empty or not
    plain text blocks (the author who writes it can correct it); a topic line without one of them
    is a note only, so that a kit written before the field existed still goes through (the
    examiner then gives the keywords to `listen-match` itself). Names files and key ids only."""
    blocking, notes = [], []
    if plan is not None and plan.get("listening") is False:
        return blocking, notes
    for kit in KIT_FOR.values():
        topics = listening_topics(files.get(kit)) or {}
        for field, what in (
            ("names", "the topic's keywords: '%s: <disease, organism or drug>; <synonym>'"),
            ("broad", "the broader field's keywords: '%s: <parent condition>; <syndrome>'"),
        ):
            for kid, t in topics.items():
                flaw = t[field] is not None and listening_names_flaw(t[field])
                if flaw:
                    blocking.append(
                        "%s: Listening, %s: the %s field is %s (keywords only, separated by ';'; %s)"
                        % (kit, kid, field, flaw, what % field)
                    )
            missing = [kid for kid, t in topics.items() if t[field] is None]
            if missing:
                notes.append(
                    "%s: Listening, %s: no '%s:' field, %s (references/standards_listening.md, "
                    "rule 8; a warning only)" % (kit, ", ".join(missing), field, what % field)
                )
    return blocking, notes


def figure_section(text):
    """The "Figures" section of a kit, read: {"findings": [{"item", "element", "fields", "figures":
    [[field, …]], "none": bool}], "none": bool, "stray": n}, or None when the kit has no such
    section. A line that starts with a key id and an element (`case.2`, `Q1 decisive`) is one
    finding; under it a line with fields or a link is its figure, and "none found" says the
    checker found none; "none: why" before any finding says no finding qualifies."""
    body = kit_section(text, KIT_FIGURES)
    if body is None:
        return None
    out, current = {"findings": [], "none": False, "stray": 0}, None
    for line in body.splitlines():
        line = LISTEN_BULLET_RE.sub("", line, count=1).strip()
        if not line:
            continue
        m = FIGURE_SLOT_RE.match(line)
        if m:
            current = {
                "item": key_id(m.group(1)),
                "element": int(m.group(2)) if m.group(2) else "decisive",
                "fields": [f.strip() for f in line.split("|")[1:]],
                "figures": [],
                "none": False,
            }
            out["findings"].append(current)
        elif line.strip("*_`").lower().startswith("none"):
            if current is None:
                out["none"] = True
            else:
                current["none"] = True
        elif current is not None and ("|" in line or "://" in line):
            current["figures"].append([f.strip() for f in line.split("|")])
        elif "|" in line or "://" in line:
            out["stray"] += 1
    return out


def visual_cards(files):
    """The kits' cards marked `visual` (#206) as [(kit, card number)], in the order the checker
    takes them: the questions' kit, then the case's, each in card order."""
    return [
        (kit, c["n"])
        for kit in KIT_FOR.values()
        for c in parse_cards(files.get(kit), kit)[0]
        if c.get("visual")
    ]


def card_figure_findings(files, candidates=False, room=None):
    """The figures of the kits' visual cards (#206), in figure_findings' form: a figure on a card
    with no `visual` line (the author's), and once the checker has run (`candidates`) a visual
    card without a figure in form or 'none found' (the checker's). With a figure cap on the round
    (Economy, #232) only the first `room` visual cards (visual_cards' order) get a figure: the
    checker searches for no other, so none is asked of it. Names the file, the card's number and
    its item only."""
    found = []
    beyond = set(visual_cards(files)[room:]) if room is not None else set()
    for kit in KIT_FOR.values():
        for c in parse_cards(files.get(kit), kit)[0]:
            for by, detail in card_figure_flaws(c):
                if by == "checker" and (not candidates or (kit, c["n"]) in beyond):
                    continue
                where = "Cards, card %d (%s)" % (c["n"], c["item"])
                found.append({"file": kit, "where": where, "by": by, "detail": detail})
    return found


def figure_findings(files, plan=None, candidates=False):
    """The Figures sections of the kits (ADR 0016), as warnings that never block: [{"file",
    "where", "detail", "by"}], `by` "author" for the finding lines (a missing section, a line out
    of form, an item or element the round does not have, more findings than the usage mode allows)
    and "checker" for the figures under them, looked at only once the checker has run
    (`candidates`); and the figures of the visual cards (card_figure_findings, #206), which with
    Economy share the round's one figure with the findings (#232: findings first, then the visual
    cards in order; more than the cap in all is the author's warning). Names files, key ids,
    element numbers and counts only."""
    fig = (plan or {}).get("figures")
    if isinstance(fig, dict) and fig.get("on") is False or fig is False:
        return []
    cap = (fig or {}).get("prepared") if isinstance(fig, dict) else None
    found, total = [], 0
    for sealed, kit in KIT_FOR.items():
        if sealed not in files or kit not in files or not present_blocks(files[sealed]):
            continue
        headers = {
            k: h
            for k, h in parse_key_headers(files[sealed], sealed)[0].items()
            if (k == "case") == (kit == "kit_case.md")
        }
        rubrics = parse_rubrics(files[sealed], sealed)[0]
        sec = figure_section(files[kit])
        if sec is None:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "no '## Figures' section (one line per visual finding, or 'none: why')",
                }
            )
            continue
        if not sec["findings"] and not sec["none"]:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "no finding line and no 'none: why' line",
                }
            )
        if sec["stray"]:
            found.append(
                {
                    "file": kit,
                    "where": "Figures",
                    "by": "author",
                    "detail": "%d line%s under no finding"
                    % (sec["stray"], "" if sec["stray"] == 1 else "s"),
                }
            )
        total += len(sec["findings"])
        for f in sec["findings"]:
            el = f["element"]
            where = "Figures, %s" % (
                "%s decisive" % f["item"] if el == "decisive" else "%s.%d" % (f["item"], el)
            )
            said = []
            if f["item"] not in headers:
                said.append("item (a key of this kit: %s)" % ", ".join(headers))
            elif el == "decisive" and headers[f["item"]].get("type") == "case":
                said.append("element (the case's figures go with a rubric element: case.<n>)")
            elif el != "decisive" and not 1 <= el <= len(rubrics.get(f["item"]) or []):
                said.append("element (its rubric has %d)" % len(rubrics.get(f["item"]) or []))
            if (
                len(f["fields"]) != 1
                or not f["fields"][0].lower().startswith("must show:")
                or not f["fields"][0][10:].strip()
            ):
                said.append("fields ('<item>.<n> | must show: …')")
            if said:
                found.append(
                    {"file": kit, "where": where, "by": "author", "detail": "; ".join(said)}
                )
            if not candidates:
                continue
            bad = [x for line in f["figures"] for x in figure_line_flaws(line)]
            said = []
            if bad:
                said.append("figure line malformed (%s)" % ", ".join(sorted(set(bad))))
            if len(f["figures"]) > 1:
                said.append("%d figures, one wanted" % len(f["figures"]))
            if not f["figures"] and not f["none"]:
                said.append("no figure and no 'none found' line")
            if said:
                found.append(
                    {"file": kit, "where": where, "by": "checker", "detail": "; ".join(said)}
                )
    # Economy (a cap on the whole round, #232): the visual cards share the one figure, and a
    # finding the feedback teaches comes before a card
    shared = cap is not None and isinstance(fig, dict) and fig.get("round") is not None
    room = max(0, cap - total) if shared else None
    found.extend(card_figure_findings(files, candidates, room))
    visual = len(visual_cards(files)) if shared else 0
    if cap is not None and total + visual > cap:
        found.append(
            {
                "file": "kit_questions.md" if "kit_questions.md" in files else "kit_case.md",
                "where": "Figures",
                "by": "author",
                "detail": (
                    "%d findings and %d visual cards in the round, at most %d figure%s in all "
                    "with this usage (a finding first, then the first visual card)"
                    % (total, visual, cap, "" if cap == 1 else "s")
                    if visual
                    else "%d findings in the round, at most %d with this usage" % (total, cap)
                ),
            }
        )
    return found


def question_sections(text):
    """{key id: the kit's text for that question}, from its heading to the next question's."""
    heads = list(KIT_QUESTION_HEADING_RE.finditer(text or ""))
    return {
        m.group(1).upper(): text[
            m.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)
        ]
        for i, m in enumerate(heads)
    }


def deep_topics(plan):
    """The topics the plan gives an evidence depth beyond the first."""
    deep = {
        c.get("topic")
        for c in (plan or {}).get("items") or []
        if (c.get("depth") or {}).get("level", 1) > 1
    }
    deep.discard(None)
    return deep


def block_id(kid, n, kind):
    """A prepared block's id as the draft and the log write it: "Q1 model", "Q4.2 missed"."""
    return "%s%s %s" % (kid, ".%d" % n if n else "", kind)


def parse_blocks(text, where="kit"):
    """The prepared blocks of a kit (or a draft): ({block id: text}, [problems]), in the order
    written. The problems name the file and the block id, never its text."""
    blocks, problems = {}, []
    found = BLOCK_RE.findall(text or "")
    if len(BLOCK_OPEN_RE.findall(text or "")) > len(found):
        problems.append(
            "%s: a prepared block is not closed, or its first line is not '<!-- block: Q1 model -->' "
            "(close each with '<!-- /block -->')" % where
        )
    for raw_id, n, kind, body in found:
        bid = block_id(key_id(raw_id), int(n) if n else None, kind.lower())
        if bid in blocks:
            problems.append("%s: two prepared blocks '%s'" % (where, bid))
            continue
        blocks[bid] = body.strip()
    return blocks, problems


# Claims first (issue #452): one teaching block per rubric element (and one for an MCQ) in place of
# a finished block for every mark: the facts the feedback on that element rests on, each sentence
# with its claim ids, which the examiner writes the feedback from once the answer is marked. The
# per-mark prose was most of the author's writing and most of it was never sent as written.
BLOCK_TEACH = "teach"
TEACH_MAX_WORDS = 90
MCQ_TEACH_KINDS = ("reveal", "model", "distractors", BLOCK_TEACH)


def kit_marks(plan):
    """The blocks rule 8 asks per rubric element: one per mark that costs marks (partial, missed;
    issue #749: an element answered well has its step line), or with the plan's `claims_first`
    (issue #452) one `teach` block, which the examiner writes the feedback on a miss from."""
    if (plan or {}).get("claims_first") is True:
        return (BLOCK_TEACH,)
    return ELEMENT_BLOCK_MARKS


def required_blocks(kid, typ, rubric, deep=False, marks=RUBRIC_MARKS):
    """The block ids rule 8 asks of the item `kid`: its own kinds, one per rubric element and mark
    (a focused question and the case; `marks`, kit_marks), but none for an optional element, which nobody
    misses (#939), and `deeper` when the plan gives it a depth.
    With teaching blocks (claims first) an MCQ has one `teach` block in place of `hit` and `missed`.
    With the default `marks`, every block a kit may hold for the item's elements (the `n hit`
    blocks of a kit written before issue #749 too)."""
    kinds = BLOCK_ITEM_KINDS.get(typ, ())
    if typ == "mcq" and BLOCK_TEACH in marks:
        kinds = MCQ_TEACH_KINDS
    want = [block_id(kid, None, k) for k in kinds]
    if typ in RUBRIC_TYPES:
        want += [
            block_id(kid, n, m)
            for n, e in enumerate(rubric or [], 1)
            for m in marks
            if not is_optional(e)
        ]
    if deep:
        want.append(block_id(kid, None, BLOCK_DEEPER))
    return want


def block_problems(sealed, kit, sealed_text, kit_text, plan):
    """Rule 8, the prepared blocks: every block the items of `sealed` need is in `kit`, with text,
    and no block names a key, an element or a kind that is not there. File, key and block ids only."""
    headers = {
        k: h
        for k, h in parse_key_headers(sealed_text, sealed)[0].items()
        if (k == "case") == (kit == "kit_case.md")
    }
    rubrics = parse_rubrics(sealed_text, sealed)[0]
    blocks, problems = parse_blocks(kit_text, kit)
    deep = deep_topics(plan)
    allowed = set()
    for kid, h in headers.items():
        want = required_blocks(
            kid, h.get("type"), rubrics.get(kid), h.get("topic") in deep, kit_marks(plan)
        )
        # a `partial` block written all the same is no stray (claims first, issue #403), nor one of an
        # element that is optional: the engine may have made it so once the block was written (#939)
        every = [None] * len(rubrics.get(kid) or [])
        allowed.update(
            want
            + required_blocks(kid, h.get("type"), every)
            + [block_id(kid, n, m) for n in range(1, len(every) + 1) for m in kit_marks(plan)]
            + [block_id(kid, None, k) for k in BLOCK_ITEM_OPTIONAL.get(h.get("type"), ())]
            + [block_id(kid, None, BLOCK_DEEPER)]
        )
        if BLOCK_TEACH in kit_marks(plan):  # claims first: a teaching block stays short
            for b in want:
                words = len(strip_citations(blocks.get(b)).split())  # its claim ids are no words
                if b.endswith(" " + BLOCK_TEACH) and words > TEACH_MAX_WORDS:
                    problems.append(
                        "%s: block %s is %d words: a teaching block holds the facts in at most %d "
                        "(references/standards_kits.md rule 8)" % (kit, b, words, TEACH_MAX_WORDS)
                    )
        missing = [b for b in want if not blocks.get(b)]
        if missing:
            problems.append(
                "%s, key %s: no prepared block %s (finished text between '<!-- block: %s -->' and "
                "'<!-- /block -->'; references/standards_kits.md rule 8)"
                % (kit, kid, ", ".join(missing), missing[0])
            )
    stray = [
        b for b in blocks if b not in allowed and not is_hood_block(b)
    ]  # an older note: _concept_in_kits
    if stray:
        problems.append(
            "%s: prepared blocks for no item, element or kind of this round: %s"
            % (kit, ", ".join(stray))
        )
    return problems


def is_hood_block(bid):
    return bid.rsplit(" ", 1)[-1] == BLOCK_HOOD


def final_kit(has_case):
    """The kit of the round's last part, which holds the Reading notes and the Under the hood note."""
    return "kit_case.md" if has_case else "kit_questions.md"


def hood_parts(text):
    """An Under the hood block split into (title, body): the title is its first line without its
    markup and the words "Under the hood" before it ("" when the line does not start with them),
    the body the rest, (verify) marks taken out."""
    lines = VERIFY_MARK_RE.sub("", text or "").strip().split("\n", 1)
    head = lines[0].strip(HOOD_MARKUP)
    title = ""
    if head.lower().startswith(KIT_HOOD.lower()):
        title = head[len(KIT_HOOD) :].strip(HOOD_MARKUP + ":-–— ")
    return title, (lines[1].strip() if len(lines) > 1 else "")


def concept_block(text):
    """(the key id of the item an explanation belongs to, its text) of CONCEPT_FILE's text; (None, None) when it
    does not hold one whole block `<key id> concept` and no other."""
    blocks, problems = parse_blocks(text or "", CONCEPT_FILE)
    kid, _, kind = (list(blocks) + [""])[0].partition(" ")
    if problems or len(blocks) != 1 or kind != BLOCK_CONCEPT or "." in kid:
        return None, None
    return kid, blocks["%s %s" % (kid, kind)]


def concept_names(text):
    """(what the concept of CONCEPT_FILE's text is called, [its other names]); None when it does not say so once."""
    found = CONCEPT_NAMES_RE.findall(text or "")
    name = " ".join(found[0][0].split()) if len(found) == 1 else ""
    if not concept_keys(name):
        return None
    others = [" ".join(x.split()) for x in found[0][1].split(";")]
    return name, [x for x in others if concept_keys(x) and x.lower() != "none"]


def concept_keys(*names):
    """Names of concepts as they are compared, {its words in the order of the alphabet}: spelling, hyphens, the
    order of the words, a plural and small words aside. What stands in brackets is a name of its own."""
    out = set()
    for part in (p for name in names for p in re.split(r"[()]", str(name or ""))):
        words = set(re.findall(r"[^\W_]+", fold_text(part))) - {"a", "an", "the", "of", "by", "and"}
        words = {w[:-1] if len(w) > 3 and w[-1] == "s" and w[-2] != "s" else w for w in words}
        out |= {" ".join(sorted(words))} if words else set()
    return out


def concept_met(names, rows):
    """Is the concept of `names` (concept_names) one of `rows` ({"concept", "also"}), by any name of either?"""
    mine = concept_keys(names[0], *names[1])
    return any(mine & concept_keys(r.get("concept"), *(r.get("also") or [])) for r in rows or [])


def concept_words(text):
    """The words of an explanation, without its heading and its claim ids."""
    return sum(1 for w in strip_citations(hood_parts(text)[1]).split() if re.search(r"\w", w))


def _is_head(line):
    """A heading, or a line of bold words that serves as one."""
    return bool(HEADING_RE.match(line) or re.match(r"\s*\*\*[^*]+\*\*[ \t:]*\Z", line))


def _paragraphs(body):
    """A body cut at its blank lines, a heading being one by itself: [[its lines]]."""
    out = [[]]
    for line in (body or "").split("\n"):
        if not line.strip() or _is_head(line):
            out += [[line], []] if line.strip() else [[]]
        else:
            out[-1].append(line)
    return [p for p in out if p]


def concept_flaws(text):
    """{what: how} of all that is wrong with an explanation and can be counted (rule 17), in words that name no
    content: `heading`, `short`, `long`, `opening` (its first paragraph, on the item), `bare` (a paragraph that
    rests on no claim), `uncited`, `wrapped` (a paragraph over several lines, in which no sentence can be found
    again), `link`."""
    body, out = hood_parts(text)[1], {}
    if not hood_parts(text)[0]:
        out["heading"] = (
            "its first line is not its heading, '**Under the hood: <what it explains>**'"
        )
    words, paragraphs = concept_words(text), _paragraphs(body)
    if words < CONCEPT_MIN_WORDS:
        out["short"] = "%d words, at least %d" % (words, CONCEPT_MIN_WORDS)
    elif words > CONCEPT_MAX_WORDS:
        out["long"] = "%d words, at most %d" % (words, CONCEPT_MAX_WORDS)
    first = paragraphs[0] if paragraphs else [""]
    plain = not (_is_head(first[0]) or CITATION_LIST_MARK_RE.match(first[0]))
    n = sum(len(line_sentences(line)[1]) for line in first)
    if not plain or not 1 <= n <= CONCEPT_OPENING_MAX:
        out["opening"] = (
            "its first paragraph is not one or two sentences on what it has to do with the item"
        )
    bare = sum(1 for p in paragraphs[1:] if not _is_head(p[0]) and not citation_ids("\n".join(p)))
    if bare:
        out["bare"] = "%d paragraph%s without a claim" % (bare, "" if bare == 1 else "s")
    uncited = uncited_sentences(body)
    if uncited:
        out["uncited"] = "%d factual sentence%s without claim ids" % (
            uncited,
            "" if uncited == 1 else "s",
        )
    if any(
        not (CITATION_LIST_MARK_RE.match(line) or line.lstrip().startswith("|"))
        for p in paragraphs
        for line in p[1:]
    ):
        out["wrapped"] = "a paragraph broken over several lines: write each on one"
    if CITATION_LINK_RE.search(body) or any(
        CITATION_SOURCE_LINE_RE.match(line) for line in body.split("\n")
    ):
        out["link"] = "a link or a source line: its sources are listed under it from its claims"
    heads = [hood_parts(text)[0]] + [p[0] for p in paragraphs if _is_head(p[0])]
    if any(citation_ids(h) or HEAD_FIGURE_RE.search(h) or RANK_WORD_RE.search(h) for h in heads):
        out["head"] = "a claim id, a figure or a word of rank in its title or a heading"
    return out


def concept_headed(text):
    """CONCEPT_FILE's text without the headings that stand over nothing, as when their paragraph was taken out."""
    body = concept_block(text)[1]
    lines = (body or "").split("\n")

    def level(line):
        return len(line) - len(line.lstrip("# ")) if line.lstrip().startswith("#") else 9

    at = len(lines) - 1
    while at > 0:  # from the last: a heading over an empty one goes with it
        if _is_head(lines[at]):
            under = next((x for x in lines[at + 1 :] if x.strip()), None)
            if (
                under is None
                or _is_head(under)
                and level(under.strip()) <= level(lines[at].strip())
            ):
                del lines[at : at + 1 + (at + 1 < len(lines) and not lines[at + 1].strip())]
        at -= 1
    now = "\n".join(lines)
    return text if not body or now == body else text.replace(body, now, 1)


def _concept_in_kits(files):
    """What of the explanation stands in a kit or a key, where the examiner would read it."""
    problems = []
    for name in SEALED_FILES + tuple(KIT_FOR.values()):
        text = files.get(name) or ""
        kinds = [b.rsplit(" ", 1)[-1] for b in parse_blocks(text, name)[0]]
        there = CONCEPT_NAMES_RE.search(text) or kit_section(text, KIT_HOOD) is not None
        if there or {BLOCK_HOOD, BLOCK_CONCEPT} & set(kinds):
            problems.append(
                "%s: an 'Under the hood' section or block: the explanation is in %s alone, never in a kit "
                "(references/standards_concept.md, rule 17)" % (name, CONCEPT_FILE)
            )
        cited = citation_ids(text)
        for c in parse_cards(text, name)[0]:
            cited += citation_ids("[%s]" % (c.get("claims") or ""))
        if any(CONCEPT_CLAIM_RE.match(cid) for cid in cited):
            problems.append(
                "%s: a claim of the explanation's own cited here (claims_concept.jsonl, hc1 …): write what an "
                "item rests on in its own claims file; the explanation never becomes a card (rule 17)"
                % name
            )
    return problems


def _claims_named(text, name):
    """The claim ids that a file of the round cites, its cards' too."""
    cards = [c.get("claims") or "" for c in parse_cards(text or "", name)[0]]
    return set(citation_ids("%s\n%s" % (text or "", "\n".join("[%s]" % x for x in cards))))


def _claims_of_case(files):
    """The ids of the claims that are the case's: written for it, or cited in it."""
    ids = {
        cid
        for name in (SEALED_FILES[1], KIT_FOR[SEALED_FILES[1]])
        for cid in _claims_named(files.get(name), name)
    }
    for line in (files.get(CONCEPT_NOT_ITS) or "").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        ids |= {row["id"]} if isinstance(row, dict) and isinstance(row.get("id"), str) else set()
    return ids


def concept_files(folder):
    """{name: text} of what the lint reads for the explanation beside the round's own files."""
    paths = {name: os.path.join(folder, name) for name in (CONCEPT_FILE, CONCEPT_NOT_ITS)}
    return {name: read_text(path) for name, path in paths.items() if os.path.isfile(path)}


def concept_problems(files, plan=None, known=None, asked=True, spared=()):
    """Rule 17, what can be counted of the Under the hood explanation: a round that has one (concept_expected)
    holds it in CONCEPT_FILE, in form, for an item of the round that is not its basis question where there is
    another; no other round does, and no kit or key holds any of it. `known`: the ids of the folder's claims.
    `asked`: somebody is to read it, the author by his own check or the checker; without (`--no-evidence`) it
    is left out of the round, so nothing is asked of it. `spared`: the flaws (concept_flaws) that the engine
    made by mending it, which the checks have judged; None: they left it out of the round. Names the file and
    counts only: not even its item."""
    problems, text = _concept_in_kits(files), files.get(CONCEPT_FILE) or ""

    def add(what):
        problems.append("%s%s (references/standards_concept.md, rule 17)" % (CONCEPT_FILE, what))

    if spared is None:
        return problems
    if not concept_expected(plan):
        if text.strip():
            add(": this round has no Under the hood explanation: remove it")
        return problems
    if not asked:
        return problems
    counts = (plan or {}).get("counts") or {}
    wanted = [SEALED_FILES[0]] * bool((counts.get("mcqs") or 0) + (counts.get("focused") or 0))
    wanted += [SEALED_FILES[1]] * bool(counts.get("case"))
    if not text.strip():
        if all(files.get(n) and files.get(KIT_FOR[n]) for n in wanted):  # the round is written
            add(" is missing: the Under the hood explanation, written last")
        return problems
    kid, body = concept_block(text)
    headers = {}
    for name in SEALED_FILES:
        if files.get(name):
            headers.update(parse_key_headers(files[name], name)[0])
    if kid is None:
        add(
            ": not one whole block '<!-- block: <key id> concept -->' … '<!-- /block -->', named by the key id of "
            "the item it belongs to"
        )
        return problems
    others = [k for k, h in headers.items() if not h.get("basis")]
    if headers and kid not in headers:
        add(": its block names no item of this round")
    elif headers and others and kid not in others:
        add(": it belongs to the basis question: another item, and another mechanism than it asks")
    if CARD_OPEN_RE.search(text):
        add(": a card in it: it never becomes one")
    if "concepts" in (plan or {}):  # a plan that counts the concepts (#931)
        names = concept_names(text)
        if names is None:
            add(
                ": nothing names its concept: above the block, once, '<!-- concept: <its usual name> | also: <its "
                "other names; or none> -->'"
            )
        elif concept_met(names, (plan["concepts"] or {}).get("recent")):
            add(
                ": a name of its concept is one of the plan's `concepts.recent`, explained less than four "
                "calendar months ago: take another concept"
            )
    if kid != "case" and set(citation_ids(text)) & _claims_of_case(files):
        add(
            ": it belongs to a question and cites a claim of the case's, which may not be reached: take another"
        )
    flaws = [how for what, how in concept_flaws(body).items() if what not in spared]
    unknown = sum(1 for c in citation_ids(body) if known is not None and c not in known)
    if unknown:
        flaws.append(
            "%d claim id%s that no claims file holds" % (unknown, "" if unknown == 1 else "s")
        )
    if flaws:
        add(": " + "; ".join(flaws))
    return problems


BASIS_ANNOUNCED_RE = re.compile(r"\bbasis[ -]questions?\b", re.I)


def basis_skipped(kit_questions):
    """Does kit_questions.md (its text, or None) skip the round's basis question: a section
    "Basis question" with a line "none: why" (rule 14)?"""
    body = kit_section(kit_questions, KIT_BASIS) if kit_questions is not None else None
    return body is not None and any(
        re.match(r"none[ \t]*:", LISTEN_BULLET_RE.sub("", line, count=1).strip(HOOD_MARKUP), re.I)
        for line in body.splitlines()
    )


def basis_problems(files, plan=None):
    """Rule 14, the basis question: with the plan's `basis_question`, one focused question has
    'basis: yes' in its key header, or kit_questions.md has a section "Basis question" with a line
    "none: why" (the skip, made up by a later round), never both; without it neither. The text
    to present never announces it. Names files, key ids and counts only."""
    sealed = files.get("sealed_questions.md")
    if not sealed:
        return []
    planned = isinstance((plan or {}).get("basis_question"), dict)
    headers = parse_key_headers(sealed, "sealed_questions.md")[0]
    asked = [kid for kid, h in headers.items() if h.get("basis")]
    kit = files.get("kit_questions.md")
    body = kit_section(kit, KIT_BASIS) if kit is not None else None
    skipped = basis_skipped(kit)
    problems = []
    if BASIS_ANNOUNCED_RE.search(present_blocks(sealed).get("questions") or ""):
        problems.append(
            "sealed_questions.md: the text to present names the kind of question; a basis question "
            "is unannounced (references/standards.md rule 14)"
        )
    if not planned:
        if asked:
            problems.append(
                "sealed_questions.md, key %s: this round has no basis question (the plan's "
                "basis_question is null): leave 'basis' out" % ", ".join(asked)
            )
        if body is not None:
            problems.append(
                "kit_questions.md: section 'Basis question' in a round without one: remove it"
            )
        return problems
    if len(asked) > 1:
        problems.append(
            "sealed_questions.md: %d basis questions (keys %s), one per round"
            % (len(asked), ", ".join(asked))
        )
    for kid in asked:
        if headers[kid].get("retests"):
            problems.append(
                "sealed_questions.md, key %s: a basis question does not retest a gap: write it on "
                "an item marked basis_candidate" % kid
            )
    if asked and body is not None:
        problems.append(
            "kit_questions.md: section 'Basis question' skips it, but key %s is one: keep one of "
            "the two" % asked[0]
        )
    elif not asked and kit is not None and not skipped:
        problems.append(
            "the plan asks for a basis question: write 'basis: yes' in the key header of one focused "
            "question marked basis_candidate, or, when none fits, a section '## %s' in "
            "kit_questions.md with the line 'none: why' (references/standards.md rule 14)"
            % KIT_BASIS
        )
    return problems


def kit_problems(files, plan=None, kits_required=True):
    """Rule 8, the mechanical part: every kit is there and has its sections. Names files, key ids
    and section names only."""
    problems = []
    for sealed, kit in KIT_FOR.items():
        if sealed not in files or not present_blocks(files[sealed]):
            continue
        if kit not in files:
            if kits_required:
                problems.append("%s is missing" % kit)
            continue
        heads = kit_headings(files[kit])
        if kit == "kit_case.md":
            want = list(KIT_CASE_SECTIONS)
        else:
            ids = [k for k in parse_key_headers(files[sealed], sealed)[0] if k != "case"]
            missing = [
                k
                for k in ids
                if not any(re.match(r"%s\b" % re.escape(k.lower()), h) for h in heads)
            ]
            if missing:
                problems.append(
                    "%s: no section for %s (one heading per question, '## Q1')"
                    % (kit, ", ".join(missing))
                )
            counts = (plan or {}).get("counts") or {}
            want = [KIT_READING] if plan and not counts.get("case") else []
        listening = (plan or {}).get("listening") is not False
        if listening:
            want.append(KIT_LISTENING)
        missing = [
            name for name in want if not any(h.startswith(name.lower().rstrip("s")) for h in heads)
        ]
        if missing:
            problems.append(
                "%s: section%s %s missing (a heading for each: %s)"
                % (
                    kit,
                    "" if len(missing) == 1 else "s",
                    ", ".join("'%s'" % m for m in missing),
                    ", ".join("'## %s'" % m for m in missing),
                )
            )
        problems.extend(block_problems(sealed, kit, files[sealed], files[kit], plan))
        topics = listening_topics(files[kit]) if listening else None
        if topics is not None:
            ids = (
                ["case"]
                if kit == "kit_case.md"
                else [k for k in parse_key_headers(files[sealed], sealed)[0] if k != "case"]
            )
            missing = [k for k in ids if k not in topics]
            if missing:
                problems.append(
                    "%s: Listening has no line for %s (one line per topic: '%s | points: … | names: … | broad: …')"
                    % (kit, ", ".join(missing), missing[0])
                )
    rewrite = (
        None
        if plan is None
        else [e for e in plan.get("cards_rewrite") or [] if isinstance(e, dict)]
    )
    known = plan_fact_keys(plan)
    if known is not None and rewrite:
        known |= {
            e.get("fact") for e in rewrite
        }  # a suspended card's key is known: its rewrite is an update (#106)
    problems.extend(
        round_cards(
            files, caps=(plan or {}).get("card_caps"), known=known, rewrite=rewrite, plan=plan
        )[1]
    )  # rule 13
    problems.extend(suggestion_problems(files, plan))  # rule 13, Suggestions
    problems.extend(basis_problems(files, plan))  # rule 14
    return problems


def presented_text(files):
    """The text the learner is shown, in the order of a session: [(file, block, text)]. The
    results bank counts: Stage 2 is assembled from it."""
    out = []
    q = present_blocks(files.get("sealed_questions.md")).get("questions")
    if q:
        out.append(("sealed_questions.md", "questions", q))
    case = files.get("sealed_case.md")
    c = present_blocks(case).get("case")
    if c:
        out.append(("sealed_case.md", "case", c))
        bank = "\n".join(v for _, v in BANK_RE.findall(case or "")).strip()
        if bank:
            out.append(("sealed_case.md", "bank", bank))
    return out


def undefined_abbreviations(blocks_in_order, common):
    """Rule 5 as a heuristic: all-caps tokens of two to six letters (a plural s allowed) that are
    not on the rulebook's list and, where the session first shows them, have neither an expansion
    in brackets after them ("ABC (…)") nor stand in brackets after one ("… (ABC)").
    [(file, block, token)], each token once."""
    seen, found = set(), []
    for name, block, text in blocks_in_order:
        for m in ABBREVIATION_RE.finditer(text):
            token = m.group(1)
            if token in seen:
                continue
            seen.add(token)
            if token in common or ROMAN_RE.match(token):
                continue
            if re.match(r"s?[ \t]*\(", text[m.end(1) :]) or re.search(
                r"\([ \t]*$", text[: m.start(1)]
            ):
                continue
            found.append((name, block, token))
    return found


def mixed_time_anchors(blocks_in_order):
    """Rule 6 as a heuristic: one case (or one short question) that counts time both from now
    ("3 hours ago", "since this morning") and from a numbered day ("day 3", "hospital day").
    [(file, where, [phrases from now], [phrases by day])]."""
    units = []
    case = [(n, t) for n, b, t in blocks_in_order if n == "sealed_case.md"]
    for name, block, text in blocks_in_order:
        if block == "questions":
            for i, part in enumerate([p for p in QUESTION_START_RE.split(text) if p.strip()], 1):
                m = re.match(r"[ \t>*_#]*(?:Question|Q)[ \t]*(\d+)", part)
                units.append((name, "question %s" % (m.group(1) if m else i), part))
    if case:
        units.append(
            ("sealed_case.md", "the case (present block and bank)", "\n".join(t for _, t in case))
        )
    found = []
    for name, where, text in units:
        now = sorted({m.group(0).lower() for m in TIME_NOW_RE.finditer(text)})
        day = sorted({m.group(0).lower() for m in TIME_DAY_RE.finditer(text)})
        if now and day:
            found.append((name, where, now, day))
    return found


def assay_unit_problems(files):
    """Rule 3.4, the definite part: a file of the round that names DDU. Names files and counts
    only (the label hints at a topic)."""
    problems = []
    for name in sorted(files):
        n = len(DDU_RE.findall(files[name] or ""))
        if n:
            problems.append(
                "%s: %d assay-unit label%s rule 3.4 bars; give the value in the unit it names "
                "(references/standards.md)" % (name, n, "" if n == 1 else "s")
            )
    return problems


def d_dimer_without_feu(files):
    """Rule 3.4 as a heuristic: a D-dimer value with a mass unit and no "FEU" in the 15
    characters after it. [(file, value as written)]."""
    found = []
    for name in sorted(files):
        for m in D_DIMER_VALUE_RE.finditer(files[name] or ""):
            if "FEU" in m.group(0).upper() or "FEU" in files[name][m.end() : m.end() + 15].upper():
                continue
            found.append((name, " ".join(m.group(0).split())))
    return found


# ---- the text a judgement call is on (its `on`), for lint_judged: no wider than the question, the
# block, the paragraph or the card it was found in, so that a change elsewhere leaves it judged


def _question_parts(text):
    return [p for p in QUESTION_START_RE.split(text) if p.strip()]


def _first_shown(shown, name, block, token):
    """The question, or the case's block, where an abbreviation first stands."""
    text = next(t for n, b, t in shown if (n, b) == (name, block))
    for part in _question_parts(text) if block == "questions" else [text]:
        if any(m.group(1) == token for m in ABBREVIATION_RE.finditer(part)):
            return part
    return text


def _timed_text(shown, name, where):
    """The text whose time anchors look mixed: found again as `mixed_time_anchors` names it."""
    for n, block, text in shown:
        for part in _question_parts(text) if n == name and block == "questions" else ():
            if any(w == where for _, w, _, _ in mixed_time_anchors([(n, block, part)])):
                return part
    return "\n".join(t for n, _, t in shown if n == name)


def _paragraphs_with(text, value):
    """The paragraphs that hold a value as `d_dimer_without_feu` gives it."""
    parts = [" ".join(p.split()) for p in re.split(r"\n[ \t]*\n", text)]
    return "\n".join(p for p in parts if value in p) or text


def _lab_calls(files):
    """The judgement calls on a lab value (d_dimer_without_feu)."""
    return [
        {
            "rule": 3,
            "file": name,
            "where": "a D-dimer value",
            "detail": value,
            "on": _paragraphs_with(files[name], value),
        }
        for name, value in d_dimer_without_feu(files)
    ]


def _lab_value(detail):
    """The number and the unit of a lab value, without the words before it."""
    return re.search(r"\d+(?:[.,]\d+)?\D*\Z", detail).group(0)


def _card_text(card):
    """A card's fields, without its number: a card written before it does not change it."""
    return json.dumps({k: v for k, v in card.items() if k != "n"}, sort_keys=True)


def _finding_digest(r):
    """One judgement call and the text it is on, as a digest: it names no content."""
    said = [r["rule"], r.get("check"), r["file"], r["detail"], r["on"]]
    return hashlib.sha256(json.dumps(said).encode("utf-8")).hexdigest()


def note_lint_seen(folder, lint):
    """The author's check has shown these judgement calls: kept for `finish-prepare`, in place of
    those of the check before."""
    path = os.path.join(folder, LINT_SEEN_FILE)
    if lint["review"]:
        _keep_lint_seen(folder, [_finding_digest(r) for r in lint["review"]])
    elif os.path.exists(path):
        os.remove(path)


def _keep_lint_seen(folder, digests):
    with open(os.path.join(folder, LINT_SEEN_FILE), "w", encoding="utf-8") as fh:
        json.dump({"seen": digests}, fh)


def _lint_seen(folder):
    """The digests of what the author's last check showed; none of a file that cannot be read."""
    try:
        return set(load_json(os.path.join(folder, LINT_SEEN_FILE))["seen"])
    except (CmeError, OSError, ValueError, TypeError, KeyError):
        return set()


def note_lint_mended(folder, kit, before, after):
    """The engine has mended a sentence of a kit (mending.py), and the paragraph of a lab value reads otherwise
    for it. What the author saw there and left alone, he has judged on the text `before`: it is the same call
    on the text `after` (#924). His own change makes it a new one, as ever. A card is never mended."""
    seen, now = _lint_seen(folder), _lab_calls({kit: after})
    judged = {
        _lab_value(r["detail"]) for r in _lab_calls({kit: before}) if _finding_digest(r) in seen
    }
    more = {_finding_digest(r) for r in now if _lab_value(r["detail"]) in judged} - seen
    if more:
        _keep_lint_seen(folder, sorted(seen | more))


def lint_once(lint, quoting, said):
    """A round prepared claims first has its evidence files from the engine (`quoting`, their names), which
    quotes the round's own texts in them: a lab value that those say, or said before a sentence was mended
    (`said`), is judged where it stands, not a second time where it is quoted."""
    theirs = {_lab_value(v) for t in said for _, v in d_dimer_without_feu({"": t})}
    lint["review"] = [
        r
        for r in lint["review"]
        if not (r["rule"] == 3 and r["file"] in quoting and _lab_value(r["detail"]) in theirs)
    ]


def lint_judged(folder, lint):
    """Take out of `lint["review"]`, and return, the judgement calls that the author's last check
    showed on the same text: he saw them and left them alone, so they are accepted (#924). A file
    that cannot be read has shown nothing."""
    seen = _lint_seen(folder)
    judged = [r for r in lint["review"] if _finding_digest(r) in seen]
    lint["review"] = [r for r in lint["review"] if _finding_digest(r) not in seen]
    return judged


def lint_round(
    files,
    plan=None,
    kits_required=True,
    standards=None,
    candidates=False,
    claims=None,
    revised=False,
    spared=(),
):
    """Lint a written round ({file name: text}) against the rulebook: {"blocking": [...],
    "review": [...], "notes": [...]}. Key headers are checked separately (check_key_headers).
    `candidates`: the checker has run, so the figures under the "Figures" sections' finding
    lines are looked at too. `figures`: what the Figures sections'
    check found (ADR 0016), warnings that never block and never send the author back. `claims`:
    the folder's claims files, for the plan's `claims_first`: their ids (folder_claim_ids), or
    {id: statement} (folder_claim_statements), which also lets the rank words be checked.
    `revised`: after the one revision, a key's rank word is a note, never a stop (rank_problems). `spared`: as
    in concept_problems."""
    lint = {
        "blocking": kit_problems(files, plan, kits_required),
        "review": [],
        "notes": [],
        "figures": figure_findings(files, plan, candidates),
    }
    blocking, notes = listening_names(files, plan)
    lint["blocking"] += blocking
    lint["notes"] += notes
    shown = presented_text(files)
    common = common_abbreviations(standards)
    if common is None:
        lint["notes"].append(
            "the abbreviation list of references/standards.md (rule 5) could not be read: "
            "abbreviations were not checked"
        )
    else:
        for name, block, token in undefined_abbreviations(shown, common):
            lint["review"].append(
                {
                    "rule": 5,
                    "file": name,
                    "where": "%s block" % block,
                    "detail": token,
                    "on": _first_shown(shown, name, block, token),
                }
            )
    for name, where, now, day in mixed_time_anchors(shown):
        lint["review"].append(
            {
                "rule": 6,
                "file": name,
                "where": where,
                "detail": "from now: %s; by numbered day: %s"
                % (", ".join('"%s"' % x for x in now), ", ".join('"%s"' % x for x in day)),
                "on": _timed_text(shown, name, where),
            }
        )
    lint["review"] += _concept_abbreviations(files, common)
    lint["blocking"] += assay_unit_problems(files)
    lint["review"] += _lab_calls(files)
    lint["review"] += known_fact_overlaps(files, plan)
    lint["review"] += judgement_cards(files)
    lint["blocking"] += citation_problems(files, plan, claims)  # claims first (issue #402)
    asked = candidates or not kits_required  # by a checker, or by the author's own check
    lint["blocking"] += concept_problems(files, plan, claims, asked, spared)
    blocking, notes = rank_problems(files, plan, claims, revised)  # claims first (#423)
    lint["blocking"] += blocking
    lint["notes"] += notes
    lint["notes"] += _concept_ranks(files, claims) if spared is not None else []
    lint["notes"] += grade_problems(files)  # a grade at most once a point (#668)
    return lint


def _concept_abbreviations(files, common):
    """Rule 5 in the explanation, which is read by itself: an abbreviation is spelled out where it first
    uses it. Judged by the abbreviation alone, since the engine may mend the sentence it stands in."""
    body = concept_block(files.get(CONCEPT_FILE))[1]
    shown = [(CONCEPT_FILE, "explanation", strip_citations(body))] if body and common else []
    return [
        {"rule": 5, "file": name, "where": "the explanation", "detail": token, "on": token}
        for name, _, token in undefined_abbreviations(shown, common)
    ]


def _concept_ranks(files, statements):
    """How many sentences of the explanation hold a figure, or a word of rank or comparison (rank_beyond), that
    none of their claims does. It stops nothing: the checker reads each against its claims."""
    statements = statements if isinstance(statements, dict) else {}

    def beyond(x):
        said = " ".join(str(statements.get(cid) or "") for cid in citation_ids(x))
        figures = set(CONCEPT_FIGURE_RE.findall(strip_citations(x))) - set(
            CONCEPT_FIGURE_RE.findall(said)
        )
        return bool(said) and bool(figures or rank_beyond(x, statements))

    n = sum(1 for x in block_sentences(concept_block(files.get(CONCEPT_FILE))[1]) if beyond(x))
    return [
        "%s: %d sentence%s with a figure or a word of rank that no claim it cites holds "
        "(references/standards_lint_claims.md)" % (CONCEPT_FILE, n, "" if n == 1 else "s")
    ] * bool(n)


def known_fact_overlaps(files, plan):
    """Rule 13, known facts (#202, #664), as a judgement call: a new card does not repeat a fact the
    learner already holds as one blank of an older statement card. Which fact a blank is about is
    not for the engine to tell, so it finds only the cards where that can happen, by key against
    the plan's `card_facts`: a fact key whose statement (`<subject>/<setting>`) the learner already
    has. A key the learner has itself is the blocking repeat (card_repeat), not this; an update and
    a rewrite (which may split a statement into single cards) are not new cards. [{rule: 13, file,
    where, detail}]; the detail names the keys, so it goes to lint.md only."""
    known = plan_fact_keys(plan)
    if not known:
        return []
    found = []
    for kit in KIT_FOR.values():
        for c in parse_cards(files.get(kit), kit)[0]:
            key = c.get("fact") or ""
            near = []
            if (
                FACT_KEY_RE.match(key)
                and (c.get("update") or "").lower() != "yes"
                and c.get("item") != REWRITE_ITEM
            ):
                parent = key.rsplit("/", 1)[0]
                near = [parent] if parent in known else []
            what = (
                "%s: the learner has the statement %s; if one of its blanks holds this fact, write "
                "no card" % (key, near[0] if near else "")
            )
            if near:
                found.append(
                    {
                        "rule": 13,
                        "file": kit,
                        "where": "card %d (%s)" % (c["n"], c["item"]),
                        "detail": what,
                        "on": _card_text(c),
                    }
                )
    return found


def lint_lines(lint):
    """The judgement calls as lines that name no content: file, rule and a count."""
    lines = []
    for name in sorted({r["file"] for r in lint.get("figures") or []}):
        mine = [r for r in lint["figures"] if r["file"] == name]
        for by in ("author", "checker"):
            n = sum(1 for r in mine if r["by"] == by and not r["where"].startswith("Cards"))
            if n:
                lines.append(
                    "%s: %d place%s in the Figures section %s (references/standards_kits_figures.md, rule 8; "
                    "a warning only)"
                    % (
                        name,
                        n,
                        "" if n == 1 else "s",
                        "out of form" if by == "author" else "without one verified figure in form",
                    )
                )
        for by in ("author", "checker"):
            n = sum(1 for r in mine if r["by"] == by and r["where"].startswith("Cards"))
            if n:
                lines.append(
                    "%s: %d card%s %s (references/standards_cards.md, rule 13; a warning only)"
                    % (
                        name,
                        n,
                        "" if n == 1 else "s",
                        "with a figure line but no 'visual' line"
                        if by == "author"
                        else "marked visual without one verified figure in form",
                    )
                )
    for name in sorted({r["file"] for r in lint["review"]}):
        n3 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 3)
        if n3:
            lines.append(
                "%s: %d lab value%s without the unit label rule 3.4 asks for (references/standards.md)"
                % (name, n3, "" if n3 == 1 else "s")
            )
        n5 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 5)
        n6 = sum(1 for r in lint["review"] if r["file"] == name and r["rule"] == 6)
        if n5:
            lines.append(
                "%s: %d abbreviation%s not spelled out at first use (references/standards.md, rule 5)"
                % (name, n5, "" if n5 == 1 else "s")
            )
        if n6:
            lines.append(
                "%s: time anchors look mixed in %d place%s (references/standards.md, rule 6)"
                % (name, n6, "" if n6 == 1 else "s")
            )
        n13 = sum(
            1
            for r in lint["review"]
            if r["file"] == name and r["rule"] == 13 and r.get("check") != "judgement"
        )
        if n13:
            lines.append(
                "%s: %d card%s on a subject and setting the learner already has cards for: blank no "
                "known fact (references/standards_cards_writing.md, rule 13)"
                % (name, n13, "" if n13 == 1 else "s")
            )
        nj = sum(1 for r in lint["review"] if r["file"] == name and r.get("check") == "judgement")
        if nj:
            lines.append(
                "%s: %d card%s whose blank is a judgement, not a fact to check: blank a drug, a "
                "figure or a criterion (references/standards_cards.md, rule 13)"
                % (name, nj, "" if nj == 1 else "s")
            )
    return lines


def lint_summary(lint, details=None):
    out = {
        "abbreviations": sum(1 for r in lint["review"] if r["rule"] == 5),
        "time_anchors": sum(1 for r in lint["review"] if r["rule"] == 6),
    }
    if any(r["rule"] == 3 for r in lint["review"]):
        out["units"] = sum(1 for r in lint["review"] if r["rule"] == 3)
    known = sum(1 for r in lint["review"] if r["rule"] == 13 and r.get("check") != "judgement")
    if known:
        out["known_facts"] = known
    judged = sum(1 for r in lint["review"] if r.get("check") == "judgement")
    if judged:
        out["judgement_cards"] = judged
    if lint.get("figures"):
        out["figures"] = len(lint["figures"])
    if lint["review"] or lint.get("figures"):
        out["where"] = lint_lines(lint)
        if details:
            out["details"] = details
    return out


LINT_TITLES = {  # by rule, or by its check where a rule has two: for the author alone
    3: "Rule 3.4: a D-dimer value without FEU after its unit",
    5: "Rule 5: abbreviations not spelled out at first use in the presented text",
    6: "Rule 6: more than one time anchor in one case or question",
    13: "Rule 13: cards whose key nests with one the learner has (standards_cards_writing.md, known "
    "facts): blank no fact the learner already has a card for",
    "judgement": "Rule 13: cards whose blank is a judgement (standards_cards.md): blank a fact one can "
    "check, a drug, a figure or a criterion",
}


def write_lint_details(folder, lint):
    """Write what the lint found to <folder>/lint.md for the author (it names content, so it is
    never printed), or remove an earlier one when nothing is found. Returns the path or None."""
    path = os.path.join(folder, LINT_FILE)
    uncited = lint.get("uncited") or []  # of the author's own check alone (key_citations)
    if not (lint["review"] or lint.get("figures") or uncited):
        if os.path.exists(path):
            os.remove(path)
        return None
    lines = [
        "# Lint: judgement calls (references/standards.md)",
        "",
        "Sealed like the keys: this file names content. Only the author reads it.",
        "Each line is a heuristic's finding: correct the text where the rule is broken, leave it "
        "where the finding is wrong.",
        "",
    ]
    if uncited:
        lines += [
            "## Claims first: sentences of a key without claim ids (`keys` asks for each)",
            "",
        ]
        lines += ["- %s, %s: %s" % (r["file"], r["where"], r["detail"]) for r in uncited]
        lines.append("")
    for rule in (3, 5, 6, 8, 13, "judgement"):
        rows = [r for r in lint["review"] if (r.get("check") or r["rule"]) == rule]
        if rows:
            lines += ["## %s" % LINT_TITLES[rule], ""]
            lines += ["- %s, %s: %s" % (r["file"], r["where"], r["detail"]) for r in rows]
            lines.append("")
    for by, title in (
        (
            "author",
            "Figures: finding lines and visual cards (the author's; a warning, never a block)",
        ),
        (
            "checker",
            "Figures: the figures under them and on visual cards (for the checker, "
            "evidence_figures.md; the author changes nothing here)",
        ),
    ):
        rows = [r for r in lint.get("figures") or [] if r["by"] == by]
        if rows:
            lines += ["## %s" % title, ""]
            lines += ["- %s, %s: %s" % (r["file"], r["where"], r["detail"]) for r in rows]
            lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return os.path.abspath(path)


def author_check(args):
    """The author's last step (`keys`, demands.py; `finish-prepare` runs the same checks before it stashes, but
    for key_citations): check the key headers of sealed files and, for a folder, the kits' sections and the
    lint's judgement calls. Returns what is printed, which keys each file has, `problems` (what would stop
    `finish-prepare`) and `review` (counts of what the lint would send back; the findings themselves go to lint.md
    in the folder), never a topic or any other value; the folder (None: files alone), and the plan."""
    paths, folder = [], None
    for p in args.paths:
        if os.path.isdir(p):
            folder = folder or p
            paths += [
                os.path.join(p, n) for n in SEALED_FILES if os.path.isfile(os.path.join(p, n))
            ]
        elif os.path.isfile(p):
            paths.append(p)
        else:
            die("not found: %s" % p)
    if not paths:
        die("no sealed files (%s) in %s" % (", ".join(SEALED_FILES), ", ".join(args.paths)))
    plan = load_json(args.plan) if args.plan else None
    by_file, problems = check_key_headers(paths, plan)
    files = {os.path.basename(p): read_text(p) for p in paths}
    if folder:
        files.update(concept_files(folder))
        for kit in KIT_FOR.values():
            if os.path.isfile(os.path.join(folder, kit)):
                files[kit] = read_text(os.path.join(folder, kit))
    # a kit not written yet (Parts: questions) is no problem here; finish-prepare requires it
    claims = folder_claim_statements(folder) if folder else None
    lint = lint_round(files, plan, kits_required=False, claims=claims)
    uncited, lint["uncited"] = key_citations(files, plan)
    problems = problems + repeated_claims_problem(folder, plan)
    problems = problems + lint["blocking"] + uncited
    out = {"ok": not problems, "keys": by_file, "problems": problems, "review": lint_lines(lint)}
    if folder:
        details = write_lint_details(folder, lint)
        if details:
            out["details"] = details
        note_lint_seen(folder, lint)
    notes = lint["notes"] + forms_note(folder, plan)
    if notes:
        out["warnings"] = notes
    return out, folder, plan


VERIFY_MARK_RE = re.compile(r"[ \t]*\(verify\)", re.I)
