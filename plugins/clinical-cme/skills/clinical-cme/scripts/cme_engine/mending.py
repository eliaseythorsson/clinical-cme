# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Who mends a fault of a round prepared claims first, and how a sentence is mended (ADR 0051)."""

import re

from .claims_format import CLAIM_STATEMENT_MAX, claim_needs_signature
from .library_format import fold_text, fts_words
from .lint import (
    BLOCK_CONCEPT,
    BLOCK_RE,
    BLOCK_TEACH,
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
from .readings import text_doses, text_figures, text_forbids, text_limits, text_treats
from .round_text import key_id
from .subjects import SEARCH_STOP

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
#                narrowed as the checker says, or taken out, where that is shown to be safe (`mend`); else left in
#                for the examiner. Such a card is held back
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
    # issue #943: an MCQ that tests little, by what the solver said of it before he knew the key
    "weak_options": (True, "fewer than two wrong options that would tempt a competent doctor"),
    "unreal_datum": (True, "the answer depends on a datum nobody would have at that point"),
    "teach_only_key": (False, "key: expert opinion, not yet signed"),
    "give_away": (False, "the stem gives the answer away"),
    "too_narrow": (False, "the key may be too narrow"),
}
# those on a question as a whole: found again after the revision, the examiner scores it as a flawed one
# (grading.md §2.4)
FLAWED_ITEM = ("weak_options", "unreal_datum")
# what only the engine finds, never the checker's to write as a finding: an `either` in a rubric (#795) whose two
# claims do not allow it, or with one side left out; and what follows from his rulings (#940, rulings.py)
ENGINE_FINDINGS = {
    "either": (True, "the two positions of a key do not stand"),
    "main_decision": (True, "the main decision does not stand for this patient"),
    "unruled": (False, "the checker did not say whether the main decision stands for this patient"),
    "best_answer": (False, "the best answer asks for more than stands for this patient"),
    "advice": (False, "advice that does not stand for this patient"),
}
ADVICE = "advice"  # of a sentence in any prepared block, or of a card (#941): never the author's
# and of the Under the hood explanation: the mending left it too short or broken, or its checker found a fault
# that has no kind here; it goes back as this (rule 17, claims_checks.py)
CONCEPT_FAULT = "explanation"
# the kinds that can send a round back (SENTENCE_FAULTS among them: not from a teaching block or a card)
ITEM_SEND_BACK = tuple(k for k, (back, _) in ITEM_FINDINGS.items() if back)
ENGINE_SEND_BACK = tuple(kind for kind, what in ENGINE_FINDINGS.items() if what[0])


def teaches(block):
    """Is this the id of a teaching block (`Q1 teach`, `Q4.2 missed`, `case differential`)?"""
    return str(block or "").strip().rsplit(" ", 1)[-1].lower() in TEACH_KINDS


def is_card(block):
    """Is this how a finding names a card (`card <fact key>`)?"""
    return str(block or "").strip().lower().startswith("card ")


SUPPORT = "support"  # the last word of such a place


def is_support(block):
    """Is this how the checks name what supports an action of a rubric that is not its item's main decision
    (`Q4.2 support`)? The engine makes an action optional that has none left (#939)."""
    return str(block or "").strip().lower().endswith(" " + SUPPORT)


def mended_by(kind, block):
    """Who mends a finding of `kind` in `block`. A kind the engine does not know is shown."""
    if kind == ADVICE:
        return BY_ENGINE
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
    engines = all(teaches(p) or is_card(p) or is_support(p) for p in places)
    return BY_ENGINE if engines else BY_AUTHOR


# ---------------------------------------------------------------- a sentence narrowed or taken out
#
# `mend` puts the checker's narrower sentence in place of one that says more than its claims, or takes it
# out. Nobody but the examiner reads that sentence after him, or what is left of the block. So **the default
# is no**: a change is made only where it is shown to be safe. Everything else stays as it was, and the
# examiner is shown it with what its claims say (claims_checks.py). Nothing here looks for what is dangerous
# in a wording: what the closed lists below do not know is refused.
#
# **Narrowed** (narrowing_refused) is the sentence itself, word for word, but for one of these changes:
#
#   in any sentence      a word or a phrase of praise or certainty is gone, where its place shows that it is
#                        nothing else (_PRAISE): `is always given`, never `if it always fails`
#   in one on facts      (on_facts: its claims show that it gives no advice) that has no figure, also: its verb is
#                        weaker (_weaker: `always causes`, `can cause`), or it is now what one of its claims says, whole
#
# Each figure left in it is one that a claim it cites gives, of the same thing (figures_not_held).
#
# **Taken out** (hangs_on) is a sentence only from a block on facts, where no dose or advice is left whose limit
# it may be, and only when the claims of what follows show that none of it leans on the sentence.
#
# **Advice that was ruled out** (ADVICE, #941) is no fact, and the rule on a block on facts would keep it where it
# does the harm: in the teaching beside a treatment. It goes when it is that advice and nothing more: it has no
# figure and no word of a limit, and nothing in its item that stands advises on, or treats with, what it names
# (`alone`). Nothing may lean on it, as on any other.
#
# Works on any prepared text: a kit's blocks (`mend`), or one body of sentences (`narrow`, `take_out`).

NARROWED_MAX = CLAIM_STATEMENT_MAX  # characters, or as long as the one it replaces
# the kinds of a claim that say what was found or how a thing works: no advice, no dose, no threshold
FACT_KINDS = ("test_accuracy", "trial_result", "mechanism", "epidemiology")

# words that turn round or limit what stands with them; and those that open a clause in a sentence, which may be
# a condition
_TURN = (
    r"(?:\b(?:not|no|never|nor|neither|none|nobody|nothing|cannot|without|few|little|hardly|rarely|seldom|except|only"
    r"|unless|until|instead|rather|but|than|den(?:y|ies|ied)|doubts?|myths?|mistakes?|errors?|wrong|pitfalls?"
    r"|traps?)\b|n't\b)"
)
_TURNED = re.compile(
    r"%s|\bwh(?:ile|ether|o|om|ose|ich|en|ere|at)(?:ever)?\b|\b(?:if|once|that|because|as|since|although|though"
    r"|before|after|provided|in case)\b|\A(?:should|were|had)\b" % _TURN,
    re.I,
)
_SAYS_NO = re.compile(r"%s|\bavoid\w*" % _TURN, re.I)  # of a lead-in: `Do not:`, `Myths`
_MAY_LIMIT = re.compile(r"%s|\bdos(?:e|es|age|ing)\b" % _TURN, re.I)
_FRONTED = re.compile(  # `In shock, `
    r"\A(?:in|for|after|before|during|at|on|with|among|under|from|within|by|despite) [^,;:]*, ",
    re.I,
)
_ORDER = (
    "(?:give|start|use|treat|take|check|measure|test|stop|avoid|add|ask|begin|hold|withhold|halve|reduce|lower|raise"
    "|increase|keep|look|think|consider|confirm|exclude|correct|replace|monitor|repeat|review|refer|call|offer"
    "|continue|order|obtain|screen|assess|remember|suspect|seek|load|infuse|inject|dilute)"
)
_GOES_ON = re.compile(  # what stands before it may then be a condition: `it is loud: give it`
    r"[:;(?]| - |, (?:(?:and|then|so) )?%s\b" % _ORDER, re.I
)
_ORDERED = re.compile(  # somewhere in a text
    r"(?m)(?:^\W*|[.,;:(]\s+|\b(?:and|then|or|always|never|not)\s+)%s\b" % _ORDER, re.I
)
_ALWAYS = "(?:always|invariably|universally)"
_SURELY = "(?:%s|clearly|certainly|definitely|undoubtedly|obviously|surely|truly)" % _ALWAYS
_MUCH = (
    "(?:very|highly|extremely|far|much|absolutely|strictly|reliably|dramatically|markedly|greatly|substantially"
    "|significantly|strongly|powerfully|profoundly|completely|totally)"
)
_BEST = (
    "(?:best|main|leading|key|chief|principal|first[- ]line|first[- ]choice|preferred|optimal|ideal|perfect"
    "|excellent|undisputed|powerful|strongest|commonest|most|important|effective|common|frequent|useful|reliable)"
)
_WELL_STUDIED = (
    "(?:by|far|the|a|and|its|well|better|widely|studied|proven|tested|established|%s)" % _BEST
)
_IT_IS = r"\b(?:is|are|was|were|be|been|remains?) "
_EFFECTS = (  # what a thing does, and no rule on giving it: the verbs that may be weakened
    "(?:act|affect|appear|benefit|cause|delay|detect|develop|ease|explain|find|help|improve|increase|last|lead|lower"
    "|occur|predict|prevent|produce|protect|raise|reduce|relieve|shorten|show|spread|stop|suggest|trigger|work|worsen)"
)
_DOES = r"[\w-]*[^us\W]s"  # a verb, right after its subject: a word with an `s`
_DO = (
    "(?:need|have|get|respond|(?!lower|last|spread)%s)" % _EFFECTS
)  # and one of more than one thing
_WITH_IT = (  # `patients with it`
    r"(?=(?:(?!%s)[\w-]+ ){0,2}?(?:patients|people|adults|children|women|men|cases)\b)" % _TURN
)
# What may go from a sentence, as `x`; and whether it may wherever it stands, or only right after the subject of
# the main clause (_after_the_subject). `The best drug` leaves `a drug`: `the drug` would say that there is no other
_PRAISE = (
    (r"(?:\A|[,;] )(?P<x>%s )(?=%s\b)" % (_ALWAYS, _ORDER), True),  # `If it fails, always give it`
    (  # `is always given`, but not `the mistake is always giving it`
        r"\b(?:is|are|was|were|be|been|has|have|had|must|should|can|will) (?P<x>%s )(?!to\b|[\w-]+ing\b)"
        % _SURELY,
        False,
    ),
    (r"\b(?P<x>%s )(?=(?:%s|%s)\b)" % (_SURELY, _DOES, _DO), False),  # `clearly helps`
    # `greatly helps`, but not `greatly increase the dose`, which is an amount
    (r"\b(?P<x>%s )(?=%s\b)" % (_MUCH, _DOES), False),
    (  # `is highly effective`, but not `is much lower`
        _IT_IS
        + r"(?P<x>%s )(?=(?:effective|ineffective|useful|helpful|beneficial|sensitive|specific|accurate"
        r"|reliable|unreliable|important|common|recommended|advised|indicated|contraindicated|better|superior"
        r"|safer|necessary|needed|required)\b)" % _MUCH,
        False,
    ),
    (  # `is the best drug`, but not `is the best tolerated dose`
        _IT_IS
        + r"(?P<x>(?:by far )?(?:the|a) (?:%s )+)(?=(?:[\w-]+ )?(?:treatment|therapy|drug|agent|option|choice"
        r"|test|step|measure|approach|antibiotic|anticoagulant|diuretic|antidote|vaccine|fluid|cause|reason|risk"
        r"|sign|marker|indication|contraindication)s?\b)(?!.*%s)" % (_BEST, _TURN),
        False,
    ),
    (r"\b(?P<x>(?:pivotal|landmark) )(?=(?:trial|study)\b)", True),
    (
        r"(?P<x> (?:in|for|to) (?:(?:all|every|any) (?:patients?|people|persons?|cases?)|everyone|everybody))\Z",
        False,
    ),
    (r"\A(?:in|for|to) (?P<x>all )" + _WITH_IT, True),
    (r"\b(?:in|for|to) (?P<x>all )" + _WITH_IT, False),
    (r"\A(?P<x>all )%s(?!.*%s)" % (_WITH_IT, _TURN), True),  # `all do not` may be `not all do`
    (  # `, which is the best studied course`
        r"(?P<x>, which (?:is|was) (?:%s )*(?:%s|course|treatment|therapy|drug|option|choice|regimen|approach"
        r"|test|dose|duration))\Z" % (_WELL_STUDIED, _WELL_STUDIED),
        True,
    ),
)
_PRAISE_OF_A_FACT = (  # and only from a sentence on facts
    (  # `The most common cause of it is`
        r"\A(?P<x>(?:the|a) (?:%s )+)(?=(?:cause|reason|source|sign|symptom|feature|finding|complication|mechanism)\b)"
        r"(?!.*%s)" % (_BEST, _TURN),
        True,
    ),
    (  # `is the only sign`, `is the most severe form`
        _IT_IS
        + r"(?P<x>(?:by far )?(?:the|a) (?:(?:%s|only|sole) )+)(?=[\w-]+ ?)(?!(?:and|or|in|for|of|as|at|on|to"
        r"|with)\b)(?!.*%s)" % (_BEST, _TURN),
        False,
    ),
)
_PRAISE, _PRAISE_OF_A_FACT = (
    tuple((re.compile(rx, re.I), anywhere) for rx, anywhere in some)
    for some in (_PRAISE, _PRAISE_OF_A_FACT)
)
_VERB = re.compile(  # the first that may be weakened, with what stands before and after it
    r"(.+? )((?:is|are)\b(?! (?:for|to|out|off)\b)|never(?= %ss?\b)"
    r"|%ss?\b(?! (?:is|are|was|were|has|have|can|may)\b))(.*)\Z" % (_EFFECTS, _EFFECTS)
)
_MAY = ("may", "might", "can", "could")
_NOT_ALWAYS = ("often", "usually", "generally", "typically", "commonly", "frequently", "sometimes")
# words that say nothing of what a sentence is about, beside those a search passes over
_NO_NAME = frozenset(
    fts_words(
        fold_text(" ".join(SEARCH_STOP))
        + fold_text(
            " is are was were be been has have had do does did can could may might must should will would"
        )
        + " always often usually very well first once at least most more than less above below over under up"
        " these those such both same other another latter former each every also however only"
        " then give given giving use start treat take taken check stop add begin hold halve load infuse continue"
        " repeat dose dosage daily weekly drug treatment therapy mg mcg ug g kg ng ml l dl mmol mol iu unit mmhg"
        " second minute hour day night week month year tablet percent per"
    )
) - {"adult", "older", "young", "elderly", "men", "women"}


def _bare(text):
    """A sentence without its claim ids, list mark and emphasis, in one spelling of dashes, quotes and spaces."""
    text = strip_citations(CITATION_LIST_MARK_RE.sub("", text or ""))
    text = re.sub(r"[‐-―−]", "-", re.sub(r"[‘’]", "'", re.sub(r"[“”]", '"', text)))
    return " ".join(re.sub(r"[*_`]+", "", text).split())


def sentence_key(text):
    """A sentence as two are told to be one: _bare, without the marks at its ends and its capitals."""
    return _bare(text).strip(" \t.!?:;|\"'()").lower()


def _word_for_word(text):
    """A sentence as two are held against each other word for word: _bare, without the full stop and the capital
    it begins with; `an` and `one of the …s` as `a`, and `the drug of choice` as `the preferred drug`."""
    text = re.sub(r"\b([Aa])n ", r"\1 ", _bare(text).rstrip(" .!?:"))
    text = re.sub(r"\b(is|was) one of the ((?:%s )*)([\w-]+?)s\b" % _BEST, r"\1 a \2\3", text)
    text = re.sub(r"\b([\w-]+) of (?:first )?choice\b", r"preferred \1", text)
    return text[:1].lower() + text[1:]


def _about(text):
    """The words of a text that say what it is about, in order, as a search reads them."""
    return [w for w in fts_words(fold_text(_bare(text))) if w not in _NO_NAME and not w.isdigit()]


def _claim_says(claims, cid):
    return str((claims.get(cid) or {}).get("statement") or "")


def on_facts(text, claims):
    """Do its claims show that a text gives no advice: each one it cites is known, of FACT_KINDS, and advises
    against nothing? One that cites none shows nothing. Nor, as a claim can be filed wrongly, one that gives or
    orders a treatment, or has a figure that may be a dose, a limit or a time (text_doses)."""
    ids, said = citation_ids(text), strip_citations(text)
    kinds = {(claims.get(c) or {}).get("kind") for c in ids}
    return (
        bool(ids)
        and kinds <= {*FACT_KINDS}
        and not any(text_forbids(_claim_says(claims, c)) for c in ids)
        and not (text_treats(said) or _ORDERED.search(said) or text_doses(said))
    )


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


def _placed(body, sentence):
    """For each place of a sentence: (the body's units but the lines that name a source, its number among them,
    the one before it, or before its list or table, or None)."""
    lines, out = body.split("\n"), []
    units = [u for u in _units(lines) if u[2] != "source"]
    for i, _, a, _ in _stands_at(lines, sentence):
        n = first = next((n for n, u in enumerate(units) if u[0] == i and u[1] >= a), None)
        if n is None:
            continue
        while first and units[n][2] in ("item", "row") and units[first - 1][2] == units[n][2]:
            first -= 1
        out.append((units, n, units[first - 1] if first else None))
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


# ---- a narrower sentence


def _after_the_subject(before):
    """Is what stands before a word the subject of the main clause, after one fronted phrase at most, and no more?
    Then nothing turns the word round, and it is no part of a condition."""
    before = _FRONTED.sub("", before)
    open_ = r"[,;:()]|\b(?:and|or|a|the|in|at|of|to|for|by|with|on|from)\s*\Z"
    return not _TURNED.search(before) and not re.search(open_, before, re.I)


def _without_praise(text, facts=False):
    """A sentence (_word_for_word) without the praise that may go from it. `facts`: on_facts."""

    def goes(m, anywhere):
        front = _FRONTED.match(text)  # `In case it is always loud, `
        alone = _after_the_subject(text[: m.start()]) and not (front and m.end("x") <= front.end())
        return anywhere or (alone and not _GOES_ON.search(text, m.end("x")))

    while True:
        found = (
            (m, x)
            for rx, x in _PRAISE + (_PRAISE_OF_A_FACT if facts else ())
            for m in rx.finditer(text)
        )
        m = next((m for m, anywhere in found if goes(m, anywhere)), None)
        if not m:
            return re.sub(r"\b(are|were) a ", r"\1 ", text)
        one = "a " if re.match("(?:by far )?(?:the|a) ", m.group("x")) else ""
        text = text[: m.start("x")] + one + text[m.end("x") :]


def _adds_nothing(was, now):
    """Are the words of `now` words of `was`, in their order, but for its articles?"""
    words = iter(re.findall(r"[\w'-]+", was))
    return all(w in words for w in re.findall(r"[\w'-]+", now) if w not in ("a", "the"))


def _weaker(text):
    """A sentence (_without_praise) with its verb weakened, in each way that is known: `causes`, `can cause`;
    `is raised`, `is often raised`; `never helps`, `rarely helps`."""
    m = _VERB.match(text)
    if not m or not _after_the_subject(m.group(1)):
        return []
    before, verb, after = m.groups()
    if verb == "never":
        ways = ["rarely", "seldom"]
    elif verb in ("is", "are"):
        ways = ["%s %s" % (verb, w) for w in _NOT_ALWAYS] + ["%s be" % w for w in _MAY]
    else:
        ways = ["%s %s" % (w, verb) for w in _NOT_ALWAYS]
        ways += ["%s %s" % (w, re.sub(r"s\Z", "", verb)) for w in _MAY]
    return [before + w + after for w in ways]


def figures_not_held(sentence, claims, wrong=()):
    """The figures of a sentence, as it writes them, that no claim it cites gives: whole, with sign, unit and how
    often, and of the same thing, so that no two drugs, and no two conditions, change doses. So the name nearest
    before it in the claim is one the sentence has too; and of the names that both have, the nearest before it (else
    after it) is the same, and where the claim has more figures, the nearest after it, up to the next. An amount in
    words (`half`, `weekly`) stands when these names and all such amounts come in the same order in both. A claim of
    `wrong` gives none, whatever the checker says of its page: he also says what the page does not."""
    said, out = strip_citations(sentence), []
    ours = {*_about(said)}
    held = [_claim_says(claims, c) for c in citation_ids(sentence) if c not in (wrong or ())]

    def given(statement, figure, *beside):
        theirs, both = text_figures(statement), ours & {*_about(statement)}
        several = len([f for f, *_ in theirs if not isinstance(f, str)]) > 1

        def of(before, after):
            first = [w for w in _about(before) if w in both][-1:]
            then = [w for w in _about(after) if w in both][:1]
            near = [w for w in _about(re.split(r"\d", after)[0]) if w in both][:1]
            return first or then, near if first and several else []

        alike = [near for other, _, *near in theirs if other == figure and both]
        if beside[0] is None:
            amounts = {w for f, x, *_ in theirs if isinstance(f, str) for w in fts_words(x)}
            some = (both | amounts & {*fts_words(said)}) - {"a"}
            order = [[w for w in fts_words(fold_text(x)) if w in some] for x in (said, statement)]
            return bool(alike) and order[0] == order[1]
        alike = [x for x in alike if set(_about(x[0])[-1:]) <= ours]
        return of(*beside) in [of(*x) for x in alike]

    for figure, written, *beside in text_figures(said):
        if not any(given(statement, figure, *beside) for statement in held):
            out.append(written)
    return out


def _says_less(said, says, facts):
    """Is the second sentence (each _word_for_word) the first with praise gone or, on facts, its verb weaker?"""
    rest = _without_praise(said, facts)
    no_more = rest == _without_praise(says, facts) and _adds_nothing(said, says)
    return no_more or (facts and says in _weaker(rest))


def narrowing_refused(was, now, claims, wrong=None, kind=None, leaned=False, limits=False):
    """Why `now` may not take the place of the sentence `was` (a finding of `kind`), in a word, or None when it is
    shown to be safe:

    form      not one sentence, too long, or emphasis that `was` has not
    claims    a claim id the sentence has not, none at all, or a fact without one
    same      it says what the sentence says, which was found to say too much. On a claim found WRONG it may: the
              checker then says that the page bears the sentence out, if not the claim. And an `unsupported`
              one may, without the claim that does not hold it
    words     another change than those of the closed lists (the comment above), or any to a table's row, of which
              one cell may be the condition for the next
    figure    a figure the sentence has not, or one that no claim it cites gives (figures_not_held)
    rank      a word of rank or comparison that no claim it cites holds; one found WRONG holds none

    `claims`: {id: claim}, those that stand and those found WRONG, `wrong`: {id: the checker's line on it}.
    `leaned`: what follows may lean on the sentence; `limits`: it may limit a treatment (hangs_on). In both
    cases it is not replaced by what its claim says."""
    wrong, ids, theirs = wrong or {}, citation_ids(now), citation_ids(was)
    marks = [re.sub(r"[^*_`]", "", x) for x in (was, now)]
    one = len(_line_parts(now)[1]) == 1 and len(now) <= max(len(was), NARROWED_MAX)
    if marks[1] not in ("", marks[0]) or not one:
        return "form"
    if not ids or not set(ids) <= set(theirs) or uncited_sentences(now):
        return "claims"
    facts = on_facts(was, claims) and not text_figures(strip_citations(was))
    sound = [_claim_says(claims, c) for c in ids if c not in wrong]
    # a lead-in, or `Is it always loud?`, may be a condition
    end = re.sub(r".*[^:?]", "", _bare(was))
    said, says = (_word_for_word(x) + end for x in (was, now))
    if said == says:
        if not (set(theirs) & set(wrong) or (kind == "unsupported" and set(ids) < set(theirs))):
            return "same"
    elif _is_row(was) or _is_row(now):
        return "words"
    elif not _says_less(said, says, facts):
        claimed = _word_for_word(now) in map(_word_for_word, sound)
        if leaned or limits or not (claimed and facts) or set(_about(was)[:1]) - set(_about(now)):
            return "words"
    had, has = ({f[0] for f in text_figures(strip_citations(x))} for x in (was, now))
    if has - had or figures_not_held(now, claims, wrong):
        return "figure"
    rank = set(rank_words(_bare(now))) - {w for s in sound for w in rank_words(s)}
    return "rank" if rank else None


# ---- a sentence taken out


def _stands_without(units, n, claims):
    """Do the claims show that nothing after the sentence at `n` leans on it? The next one begins with a word of
    its claim, and it or the text before says what that claim is about; and no claim of any that follow
    speaks of what only the sentence names: `Load with 300 mg`, on a claim that says of what."""
    only, said = set(_about(units[n][3])), {w for u in units[:n] for w in _about(u[3])}
    small = ["a", "an", "the", "in", "for", "after", "with", "on", "at", "of", "to"]
    for k, (_, _, kind, text) in enumerate(units[n + 1 :]):
        if kind == "heading":
            break
        about = [_about(_claim_says(claims, c)) for c in citation_ids(text)]
        first = [w for w in _bare(text).split() if w.lower() not in small][:1]
        said.update(_about(text))
        begins = {*_about(" ".join(first))} & {w for a in about for w in a}
        if not k and not (begins and all(a and a[0] in said for a in about)):
            return False
        if any(set(a) & only - said for a in about):
            return False
    return True


def _brings_in(text):
    """Is it a lead-in: `Signs of rust:`, `Why?`, `Two things decide it.`"""
    lead = r"(?i)[:?]\Z|\b(?:two|three|four|five|six|both|these|following)\b"
    return bool(re.search(lead, _bare(text)))


def hangs_on(body, sentence, claims=None, beside="", alone=None):
    """Why a sentence may not be taken out of its body, in a word, or None when it is shown that it may:

    all      the body would say nothing without it
    limit    it may limit a treatment: its body is not shown to be on facts alone (on_facts), what stands `beside`
             it, the rest of the kit, treats with something that it or its claim names, or it has a word of a limit
    more     of advice that was ruled out (`alone` is given): it says more than that, by a figure, a word of a limit
             or a name that what stands has too (not `alone`)
    list     a heading, a lead-in or a table's head brings it in, or it brings in what follows
    leans    what follows is not shown to stand without it (_stands_without)

    `claims`: as in narrowing_refused. Without them nothing is shown."""
    left, claims = _without(body, sentence), claims or {}
    if left is not None and not _still_says(left):
        return "all"

    def named(texts):
        said = texts + [_claim_says(claims, c) for x in texts for c in citation_ids(x)]
        return {w for x in said for w in _about(x)}

    limits = _MAY_LIMIT.search(_bare(sentence))
    if alone is not None:
        if limits or not alone or text_figures(strip_citations(sentence)):
            return "more"
    else:
        cited = [x for _, _, _, x in _units(beside.split("\n")) if citation_ids(x)]
        treated = named([x for x in cited if not on_facts(x, claims)])
        if limits or not on_facts(body, claims):
            return "limit"
        if named([said_in(body, sentence) or sentence]) & treated:
            return "limit"
    for units, n, before in _placed(body, sentence):
        (_, _, kind, said), then = units[n], [u[2] for u in units[n + 1 : n + 2]]
        brought = before and (before[2] in ("heading", "head") or _brings_in(before[3]))
        brings = _brings_in(said) or (kind == "sentence" and then in (["item"], ["head"]))
        if kind not in ("sentence", "item") or brought or brings:
            return "list"
        if not _stands_without(units, n, claims):
            return "leans"
    return None


def kit_sentences(text):
    """[(block id, what brings it in, or None, the sentence as it stands)] of a kit's prepared blocks, in order: what
    `mend` finds again. A line of a list or a table is brought in by the heading, the lead-in or the head before it, a
    sentence by the heading over it alone. Not the headings themselves, nor a line that names a source."""
    out = []
    for bid, body, _, _ in _blocks(text):
        over = None
        for _, _, kind, said in _units(body.split("\n")):
            if kind in ("heading", "head"):
                over = said
            elif kind != "source":
                out.append((bid, over, said))
                if kind == "sentence":
                    over = said if _brings_in(said) else None
    return out


def without_element(text, name):
    """A kit without the blocks written for one element of a rubric (`Q4.2`), which asks for nothing that counts
    any more (#940), and those blocks: (text, {block id: what it said}). No draft would have called for them."""
    taken = {}

    def gone(m):
        n, kind = int(m.group(2)) if m.group(2) else None, m.group(3).lower()
        bid = block_id(key_id(m.group(1)), n, kind)
        if bid.split(" ")[0] != name:
            return m.group(0)
        taken[bid] = m.group(4)
        return ""

    return re.sub(BLOCK_RE.pattern + r"[ \t]*\n?", gone, text, flags=BLOCK_RE.flags), taken


def take_out(body, sentence, claims=None, beside=""):
    """`body` without the sentence, wherever it stands in it, and without the line that names its source
    when nothing left rests on that; None when the sentence is not there, or may not go (hangs_on)."""
    return None if hangs_on(body, sentence, claims, beside) else _without(body, sentence)


def narrow(body, sentence, now):
    """`body` with `now` in place of the sentence, wherever it stands. A lead-in keeps its colon, and a sentence
    its full stop. None when it is not there, or where what brings it in says no: `Do not:`, `Myths`."""
    for units, n, before in _placed(body, sentence):
        led = units[n][2] != "sentence" or (before and before[2] == "heading")
        if before and (led or _bare(before[3])[-1:] in (":", "?")) and _SAYS_NO.search(before[3]):
            return None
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
    neither list, nor is the second on one sentence. One of ADVICE has `alone` too (hangs_on). `claims`, `wrong`: as
    in narrowing_refused."""
    ready, done, left = {}, {}, {}
    for f in faults:
        _, body, start, _ = _block(text, f["block"]) or (None, "", 0, 0)
        at = _stands_at(body.split("\n"), f["sentence"])
        if at:
            i, line, a, b = at[0]
            entry = (f, line[a:b].strip(), narrowed_text(f.get("narrowed")))
            ready.setdefault((start, i, a), entry)

    def judged(place):
        """(its block, why the sentence may not be taken out, why it may not be narrowed, the block with it
        narrowed), as the text now is."""
        f, was, now = ready[place]
        _, body, start, end = found = _block(text, f["block"])
        alone = bool(f.get("alone")) if f.get("kind") == ADVICE else None
        hangs, why, new = hangs_on(body, was, claims, text[:start] + text[end:], alone), None, None
        if now:
            on = hangs in ("leans", "list"), hangs in ("limit", "more")
            why = narrowing_refused(was, now, claims, wrong, f.get("kind"), *on)
            new = None if why else narrow(body, was, now)
            why = why or (None if new else "place")
        if new and _too_long(f["block"], body, new):
            why, new = "long", None
        return found, hangs, why, new

    def narrows(place):
        return bool(ready[place][2]) and judged(place)[2] in (None, "long")

    # what is taken out goes first, so that a narrowed sentence has room; and from the end, so that a sentence
    # goes before the one it leans on. Each is judged again at its turn, on what is left
    for place in sorted(sorted(ready, reverse=True), key=narrows):
        (_, body, start, end), hangs, why, new = judged(place)
        f, was, now = ready[place]
        if new is None and hangs:
            left[place] = (f, was, hangs)
            continue
        text = text[:start] + (new or _without(body, was)) + text[end:]
        done[place] = (f, was, now if new else None, why)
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
