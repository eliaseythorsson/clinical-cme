# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The words by which a claim limits an action (issue #937, ADR 0045)."""

import collections
import hashlib
import re

# ---------------------------------------------------------------- the words that limit an action
#
# A **limiting claim** narrows an action or speaks against it (CONTEXT.md). Its statement says so in
# words: a **cue**. CUES holds them, a row each:
#
#   name      what is said, for whoever reads the table
#   strength  3: not recommended, not needed, no evidence, did not help, not to be waited for, optional
#             2: only in some, to be avoided, contraindicated, another is preferred, not clear
#             1: allowed and no more (`may be considered`), an alternative, a weak recommendation
#   side      where the thing it limits stands: BEFORE it (`X is not needed`), AFTER it (`avoid X`), EITHER
#   reach     how many words may stand between the two
#   words     the first words of the cue
#   then      what has to follow the first word (a regular expression), if anything; with a group
#             `at`, the cue is only from there (`suggests X over Y`: Y is limited, not X)
#   given     what stands before the first word, if that decides: one of these words, or, after a `!`,
#             none of them (`did not lower` tells a result, `do not lower` an instruction)
#
# A statement is read once, word by word; at a word that opens a cue the first row that fits decides.
# The rows that turn the sense round therefore stand above the plain ones: `should not be delayed`,
# `no contraindication`, `no reason to withhold` say nothing against an action. They limit **stopping**
# it (`turned`), which counts for a demand to stop, hold or wait. A row without a strength only keeps
# the rows below it from reading its words (`with no signs of`).
#
# Left out by `cues_of`: a cue that only sets a condition (`if X has not helped`, `in whom X cannot be
# done`).
#
# The table was widened on random samples of a real bank, read claim by claim; docs/adr/0045 has the
# counts and how to take a new sample. Case is ignored (`plain_text`), and both spellings are read.

BEFORE, AFTER, EITHER = "before", "after", "either"

Cue = collections.namedtuple("Cue", "name strength side reach turned start end")


def _between(n):
    """Up to `n` words between two others, as a regular expression."""
    return r"(?:[ -][\w'/-]+){0,%d}?[ -]" % n


_CUE_NOT = "not never cannot can't nor don't doesn't didn't isn't aren't wasn't shouldn't mustn't"
_SUPPORTED = (
    r"(?:recommended|advised|advisable|indicated|supported|endorsed|warranted|justified|appropriate"
    r"|encouraged|licensed|approved|suggested|acceptable|favou?red|preferred|authori[sz]ed|reimbursed)"
)
_NEEDED = (
    r"(?:needed|required|necessary|essential|mandatory|obligatory|compulsory|imperative"
    r"|indispensable|a prerequisite|decisive)"
)
_CALLS_FOR = (
    r"(?:need|require|call for|necessitate|warrant|justify|support|recommend|advise|suggest|endorse"
    r"|favou?r|encourage|propose|mandate)"
)
_USED = (
    r"(?:used|given|offered|done|ordered|measured|started|performed|repeated|prescribed|administered"
    r"|taken|added|combined|initiated|undertaken|carried out|considered|routine|routinely"
    r"|automatic(?:ally)?|relied|attempted|continued|placed|inserted|sent|treated|screened|tested for"
    r"|monitored|managed|closed|operated|admitted|transfused|chosen|applied|requested|obtained"
    r"|exceeded|extended|extrapolated|checked|assumed|part of|pursued|exposed|based|judged|switched"
    r"|escalated|lowered|raised|increased)"
)
_USE = (
    r"(?:use|give|offer|do|order|measure|start|perform|repeat|prescribe|administer|take|add|combine"
    r"|initiate|treat|screen|test|monitor|rely|attempt|continue|place|insert|send|consider|request"
    r"|obtain|switch|operate|admit|transfuse|apply|choose|increase|exceed|check|drain|lower|have"
    r"|receive|get|undergo|base|judge|expect|assume|make)"
)
_SHOWN = (
    r"(?:shown|proven|proved|established|validated|tested|studied|demonstrated|evaluated|assessed"
    r"|investigated|examined|compared|known|defined|clear|confirmed|certain|settled|agreed|answered)"
)
_HELPED = (
    r"(?:reduce[ds]?|improve[ds]?|lower(?:ed|s)?|prevent(?:ed|s)?|help(?:ed|s)?|affect(?:ed|s)?"
    r"|alter(?:ed|s)?|change[ds]?|add(?:ed|s)?|benefit(?:ed|s)?|prolong(?:ed|s)?|shorten(?:ed|s)?"
    r"|protect(?:ed|s)?|differ(?:ed|s)?|different|decrease[ds]?|influence[ds]?|modif(?:y|ies|ied)"
    r"|save[ds]?|spare[ds]?|prove[ds]?|work(?:ed|s)?|lead|translate|confer(?:red|s)?|bring|speed"
    r"|hasten)"
)
_GOOD = (
    r"(?:useful|helpful|reliabl[ey]|effective|efficacious|beneficial|better|superior|sufficient"
    r"|enough|accurate|specific|sensitive|diagnostic|safe|suitable|feasible|cost-effective"
    r"|worthwhile|valid|robust|as good|as effective|significant(?:ly)?)"
)
_TELLS = (
    r"(?:exclude|excluded|rule out|ruled out|confirm|diagnose|distinguish|discriminate|predict"
    r"|replace|substitute|suffice|mean|settle|decide|determine|reflect|mirror|correlate|guide|tell)"
)
_WAITED = (
    r"(?:wait|waited|waiting|await|awaited|delay|delayed|delays|postpone|postponed|hold up|held up"
    r"|hold back|depend|conditional on|dependent on)"
)
_STOPPED = (
    r"(?:withhold|withheld|stop|stopped|interrupt|interrupted|discontinue|discontinued|deny|denied"
    r"|ignored?|overlook(?:ed)?|disregard(?:ed)?|omit(?:ted)?|refused?|miss(?:ed)?|forget|forgotten"
    r"|neglect(?:ed)?|deter|preclude|prohibit(?:ed)?|contra-?indicat\w*|excluded from|barrier|bar"
    r"|barred|deferred?|discourage[ds]?|restrict\w*|harm\w*|inferior|withdraw|withdrawn"
    r"|held(?! up| as| in)|paused?|tapered|suspend(?:ed)?)"
)
# an instruction, not a result (`did not reduce deaths`), and no lower limit (`not reduced below 120`)
_CUT_BACK = (
    r"(?:(?<=should not)|(?<=must not)|(?<=need not)|(?<=shouldn't)|(?<=mustn't))"
    r"(?: be)?(?: \w+ly)? (?:reduced?|cut|halved)\b(?! (?:below|under|to|by|too|more|faster)\b)"
)
_STOPPING = r"(?:withh|stop|delay|avoid|interrupt|refus|den[yi]|discontinu|postpon|exclud|omit)\w*"
_PROOF = r"(?:evidence|data|studies|study|trials?|proof|support|experience|information|research)"
_WORTH = (
    r"(?:benefits?|advantages?|roles?|effects?|place|gains?|value|use|improvement|differences?"
    r"|reductions?|indications?|justification|consensus|recommendations?|efficacy|yield|impact"
    r"|rationale|agreement|associations?|relevance|need)"
)
_THIN = (
    r"(?:insufficient|lacking|limited|weak|absent|uncertain|scarce|sparse|poor|conflict\w*|mixed"
    r"|inconsistent|inconclusive|thin|low|few|missing|scant|inadequate|unclear|indirect"
    r"|disappointing|contradict\w*|extrapolated|not from"
    r"|not (?:support|show|established|enough|sufficient)\w*)(?!-)"
)
_OF_BENEFIT = (
    r" of (?:(?:any|clinical|added|a|net|overall) )?(?:benefit|effect|efficacy|advantage"
    r"|superiority|improvement|usefulness)"
)
# `no role for X`, `no benefit from X`: X is limited; `X had no benefit for mortality`: what stands before
_ROLE = (
    r"(?:roles?|place|indications?|justification|recommendations?|rationale|consensus|agreement|need"
    r"|use)(?= (?:for|to|that|of|on|in favour of)\b)"
)
_FROM = r"(?= (?:from|of|with|to)\b)"
# `optional tests`: said of the word that follows; `the test is optional`: of the one before
_NEXT = (
    r"(?= (?!(?:in|for|when|if|to|and|or|as|because|unless|after|before|with|but|at|on|by|until"
    r"|than|while|since|even|beyond)\b)[a-z])"
)
_UNNEEDED = (
    "unnecessary unnecessarily needless needlessly superfluous redundant unproven untested unstudied"
    " unvalidated unestablished ineffective futile useless pointless unhelpful unwarranted"
    " unjustified inadvisable inappropriate inappropriately unsuitable optional dispensable"
    " discouraged obsolete outdated abandoned overused overuse overtreatment overdiagnosis"
    " disappointing discredited"
)

_OPEN = (
    "unclear uncertain uncertainty unknown controversial debated disputed equivocal questionable"
    " doubtful questioned unresolved"
)

_RESULT = "did does has have had didn't doesn't"
# `the test is unproven beyond a day`, not `an unproven test`
_SAID_OF_IT = (
    "!is are was were be been being remains remain seems seem appears appear considered deemed as"
    " still often usually largely generally mostly also therefore thus probably clinically now"
)
_PATIENTS = (
    "!patients people women men adults children persons individuals those anyone someone recipients"
    " survivors inpatients outpatients cases group"
)

# `within days of stopping X` tells a time, not that X is stopped
_AFTER_IT = "!of after on before since following upon when while until despite without by"

# (name, strength, side, reach, first words, then, given); a name in capitals is `turned`
CUES = (
    ("", 0, EITHER, 0, _CUE_NOT, r" (?:only|just|uncommon\w*|infrequent\w*|rare\b|surprising\w*)"),
    (
        "NO REASON TO STOP",
        3,
        AFTER,
        8,
        _CUE_NOT + " no",
        _between(6) + r"(?:reasons?|indications?|grounds) (?:for|to|not to) (?:\w+ )?" + _STOPPING,
    ),
    (
        "not a reason for",
        3,
        AFTER,
        8,
        _CUE_NOT + " no",
        _between(6) + r"(?:reasons?|indications?|grounds|justification|excuse) (?:for|to)\b",
    ),
    (
        "not eligible for",
        3,
        AFTER,
        8,
        _CUE_NOT,
        _between(4) + r"(?:eligible|candidates?|qualif(?:y|ies)|suited) for\b",
    ),
    ("NOT STOPPED", 3, EITHER, 12, _CUE_NOT, _between(3) + _STOPPED + r"\b"),
    ("NOT CUT BACK", 3, BEFORE, 12, _CUE_NOT, _CUT_BACK),
    (
        "must not delay",
        3,
        BEFORE,
        12,
        _CUE_NOT,
        _between(2) + r"(?<!be )(?:delay|hold up|postpone|hold back|defer)\b",
    ),
    ("not waited for", 3, AFTER, 8, _CUE_NOT, _between(4) + _WAITED + r"\b"),
    ("not recommended", 3, EITHER, 12, _CUE_NOT, _between(3) + _SUPPORTED + r"\b"),
    ("not needed", 3, EITHER, 12, _CUE_NOT + " seldom rarely", _between(3) + _NEEDED + r"\b"),
    ("does not call for", 3, AFTER, 10, _CUE_NOT, _between(3) + _CALLS_FOR + r"\b"),
    ("not used", 3, BEFORE, 12, _CUE_NOT, _between(4) + _USED + r"\b", _PATIENTS),
    ("does not help", 3, BEFORE, 14, _CUE_NOT, _between(3) + _HELPED + r"\b", _RESULT),
    ("do not use", 3, AFTER, 8, _CUE_NOT, _between(2) + _USE + r"\b"),
    ("not shown", 3, EITHER, 12, _CUE_NOT, _between(3) + _SHOWN + r"\b"),
    ("does not help", 3, BEFORE, 14, _CUE_NOT, _between(3) + _HELPED + r"\b"),
    (
        "does not help",
        3,
        BEFORE,
        14,
        _CUE_NOT,
        r" (?:\w+ly )?associated with (?:better|improved|lower|fewer|less|reduced|longer)\b",
    ),
    ("not useful", 3, BEFORE, 12, _CUE_NOT, _between(3) + _GOOD + r"\b"),
    ("does not tell", 2, BEFORE, 10, _CUE_NOT, _between(3) + _TELLS + r"\b"),
    ("not", 1, EITHER, 4, _CUE_NOT, ""),
    (
        "neither",
        3,
        AFTER,
        10,
        "neither",
        r"\b[^.;]{0,160}?\bnor\b[^.;]{0,90}?\b(?:"
        + "|".join((_SUPPORTED, _NEEDED, _SHOWN, _HELPED, _GOOD, _USED, r"has\b|have\b|refute"))
        + r")",
    ),
    ("neither", 1, AFTER, 10, "neither", r"\b[^.;]{0,160}?\bnor\b"),
    (
        "nothing",
        3,
        AFTER,
        8,
        "nothing none",
        r"\b[^.;]{0,60}?\b(?:prevents?|proven|proved|shown|effective|recommended|works?|helps?"
        r"|approved|supports?|justif\w+)\b",
    ),
    # no and without
    (
        "NO BAR TO",
        3,
        AFTER,
        8,
        "no without",
        _between(3)
        + r"(?:contra-?indicat\w*|bar|barrier|restriction|obstacle|need to "
        + _STOPPING
        + r")\b",
    ),
    (
        "no evidence of benefit",
        3,
        BEFORE,
        12,
        "no without little",
        _between(4) + _PROOF + _OF_BENEFIT,
    ),
    (
        "",
        0,
        EITHER,
        0,
        "no without",
        _between(3)
        + r"(?:harm|excess|increase[sd]?|higher|added risk|extra risk|responses?|signs?|symptoms?"
        r"|history|features?|safety (?:signal|concern)s?|exceptions?|doubt|matter|one"
        r"|complications?|evidence of)\b",
    ),
    (
        "",
        0,
        EITHER,
        0,
        "no",
        r" (?:more|less|longer|later|fewer|sooner|earlier|greater|higher|lower) than\b",
    ),
    ("no longer", 3, BEFORE, 12, "no", r" longer\b"),
    ("no better", 3, BEFORE, 12, "no", _between(1) + r"(?:better|more|different|worse|superior)\b"),
    ("no evidence", 3, EITHER, 12, "no", _between(4) + _PROOF + r"\b"),
    ("no benefit from", 3, AFTER, 12, "no", _between(4) + _ROLE),
    ("no benefit from", 3, AFTER, 12, "no", _between(4) + _WORTH + r"\b" + _FROM),
    ("no benefit", 3, BEFORE, 12, "no", _between(4) + _WORTH + r"\b"),
    # how a test is read, not whether it is needed
    ("no threshold", 1, AFTER, 8, "no", r"\b[^.;,()]{0,60}?\b(?:thresholds?|cut-?offs?)\b"),
    (
        "no such",
        3,
        AFTER,
        8,
        "no",
        r"\b[^.;,()]{0,70}?\b(?:tested|studied|shown|proven|proved|approved|licensed|established"
        r"|recommended|needed|required|necessary|supported|effective|superior|better|validated"
        r"|compared|suggested|indicated|warranted)\b",
    ),
    (
        "",
        0,
        EITHER,
        0,
        "no",
        r"\b[^.;,()]{0,40}?\b(?:available|at hand|present|found|seen)\b",
    ),
    ("no", 1, AFTER, 3, "no", ""),
    ("not waited for", 3, AFTER, 8, "without", r" (?:wait\w*|await\w*|delay\w*) (?:for|by)\b"),
    ("", 0, EITHER, 0, "without", r" delay\b"),
    (
        "WITHOUT STOPPING",
        3,
        AFTER,
        8,
        "without",
        r" (?:stopping|interrupting|changing|withholding|discontinuing|omitting)\b",
    ),
    ("no evidence", 3, EITHER, 12, "without", _between(2) + r"(?:" + _PROOF + r"|benefits?)\b"),
    ("with or without", 1, AFTER, 3, "without", "", "or"),
    ("without", 1, AFTER, 2, "without", ""),
    # how good the evidence and the effect are
    (
        "weak grade",
        1,
        EITHER,
        60,
        "weak weakly conditional conditionally",
        r" (?:recommend|suggest)\w*",
    ),
    ("weak grade", 1, EITHER, 60, "weak conditional", r"\b[^()]*\)"),
    ("weak grade", 1, EITHER, 60, "low", r"[ -](?:quality|certainty|evidence)\b[^()]*\)"),
    ("weak grade", 1, EITHER, 60, "class", r" (?:iib|2b)\b"),
    (
        "weak grade",
        1,
        EITHER,
        60,
        "certainty quality",
        r"(?: of (?:the )?evidence)? (?:is|was|are|were|being) (?:very |mostly )?low\b",
    ),
    (
        "no evidence",
        3,
        EITHER,
        12,
        "little lack lacks lacked lacking insufficient scarce sparse scant inadequate few conflicting",
        _between(4) + _PROOF + r"\b(?! of (?:harm|risk|toxicity|danger))",
    ),
    (
        "little benefit",
        3,
        BEFORE,
        12,
        "little lack lacks lacked lacking insufficient few inadequate",
        _between(4) + _WORTH + r"\b",
    ),
    (
        "limited evidence",
        2,
        EITHER,
        12,
        "limited modest marginal minimal negligible poor weak uncertain unclear doubtful"
        " questionable low",
        _between(2)
        + r"(?:"
        + _PROOF
        + r"|benefits?|effects?|efficacy|value|relevance|roles?|gains?|improvements?|yield"
        r"|advantage|use)\b",
    ),
    (
        "little benefit",
        2,
        EITHER,
        12,
        "small",
        r" (?:[\w-]+ )?(?:benefits?|effects?|gains?|improvements?|advantage)\b",
    ),
    ("small studies", 1, EITHER, 12, "small", r" (?:[\w-]+ )?(?:trials?|study|studies|numbers)\b"),
    (
        "evidence is thin",
        3,
        EITHER,
        12,
        "evidence data studies trials trial proof experience research",
        r"\b[^.;()]{0,45}?\b" + _THIN + r"\b",
    ),
    (
        "class III",
        3,
        BEFORE,
        60,
        "class",
        r" (?:iii|3)(?=[),;]| (?:recommendation|harm|no benefit))",
    ),
    # it speaks against it
    (
        "harm outweighs",
        3,
        EITHER,
        12,
        "risk risks harm harms",
        r"\b(?:(?!benefit)[^.;,()]){0,40}?\boutweigh(?:s|ed)? (?:[\w-]+ ){0,2}?(?:benefit|gain|advantage)s?\b",
    ),
    (
        "no benefit from",
        3,
        AFTER,
        8,
        "gain gains gained benefit benefits benefited get gets got",
        r" (?:nothing|little|no more|less) (?:[\w-]+ )?(?:from|by)\b",
    ),
    (
        "advised against",
        3,
        BEFORE,
        12,
        "recommended advised suggested cautioned warned argued decided",
        r" against\b",
        "is are was were be been being not all both also generally strongly conditionally therefore",
    ),
    (
        "against",
        3,
        AFTER,
        10,
        "recommend recommends recommended recommendation recommendations advise advises advised advice"
        " suggest suggests suggested argue argues caution cautions warn warns speak speaks decided"
        " evidence",
        r"(?: [\w'(),-]+){0,3}? against\b",
    ),
    (
        "against",
        3,
        AFTER,
        8,
        "against",
        r" (?:the |a |any )?(?:routine(?:ly)?|use|using|giving|adding|offering|starting|regular"
        r"|prophylactic|empirical)\b",
    ),
    ("against", 3, AFTER, 8, "oppose opposes opposed discourage discourages", ""),
    ("unnecessary", 3, AFTER, 4, _UNNEEDED, _NEXT, _SAID_OF_IT),
    ("unnecessary", 3, BEFORE, 12, _UNNEEDED, ""),
    ("failed to", 3, BEFORE, 12, "fail fails failed", r" to\b"),
    (
        "of little value",
        3,
        BEFORE,
        12,
        "of",
        r" (?:no|little|limited|doubtful|uncertain|questionable|unproven|unclear) (?:[\w-]+ )?"
        r"(?:use|value|benefit|help|significance)\b",
    ),
    (
        "says little",
        3,
        BEFORE,
        10,
        "say says said tell tells told help helps helped",
        r" (?:very )?little\b",
    ),
    (
        "adds little",
        3,
        BEFORE,
        12,
        "add adds added give gives gave bring brings offer offers offered provide provides provided",
        r" (?:very )?(?:little|nothing|no)\b(?! (?:[\w-]+ )?(?:contra|absolute|response|harm|risk|restriction))",
    ),
    (
        "needs no check",
        3,
        BEFORE,
        6,
        "need needs require requires",
        r" no (?:[\w-]+ )?(?:monitoring|measur\w+|check\w*|test\w*|follow-up|repeat\w*|control\w*)\b",
    ),
    ("needs no", 3, AFTER, 8, "need needs needed require requires", r" (?:no|not)\b"),
    ("left out", 3, EITHER, 8, "leave leaves leaving left", r"(?: [\w-]+){0,4}? out\b"),
    (
        "left out",
        3,
        EITHER,
        8,
        "omit omitted omitting skipped forgo forgone foregone dispensed deferring",
        "",
    ),
    ("research only", 3, BEFORE, 12, "research experimental", r" (?:only|purposes|setting|use)\b"),
    ("research only", 3, BEFORE, 12, "experimental investigational", ""),
    # only in some, or another first
    (
        "only if",
        2,
        BEFORE,
        14,
        "only solely exclusively",
        r" (?:if|when|once|after|in|for|from|with|where|until|as|by|on|under|within|at|during|to"
        r"|those|patients|people|selected|through|above|below)\b[^.;,]*",
    ),
    (
        "only limited",
        2,
        EITHER,
        10,
        "only",
        r" (?:limited|modest\w*|small|weak\w*|slight\w*|few|moderate\w*|marginal\w*|one|two|low"
        r"|partial\w*|partly)\b",
    ),
    (
        "reserved for",
        2,
        BEFORE,
        10,
        "reserved limited restricted confined kept",
        r"(?: mainly| only| mostly)? (?:for|to)\b",
    ),
    (
        "held back",
        2,
        BEFORE,
        10,
        "be",
        r" (?:limited|restricted|delayed|postponed|deferred|minimi[sz]ed|kept to a minimum)\b",
    ),
    ("held back", 2, BEFORE, 10, "delayed postponed deferred", r"(?: [\w-]+){0,8}? until\b"),
    ("held back", 2, BEFORE, 10, "limited", r" by\b"),
    (
        "KEPT GOING",
        3,
        BEFORE,
        8,
        "be is are",
        r" (?:\w+ )?(?:continued|kept|maintained|lifelong)\b(?! (?:for|to|at|above|below|between|within)\b)",
        "!not never nor",
    ),
    ("KEPT GOING", 3, AFTER, 5, "continue maintain", r"(?! to\b)"),
    (
        "NOT AT ONCE",
        2,
        EITHER,
        8,
        "stepwise gradual gradually slow slowly",
        r"(?: [\w-]+){0,2}? (?:withdraw|reduc|taper|stop|discontinu|wean)\w*",
    ),
    ("NOT AT ONCE", 2, BEFORE, 8, "tapered weaned", ""),
    (
        "KEPT GOING",
        3,
        EITHER,
        4,
        "abrupt abruptly sudden suddenly",
        r" (?:withdraw|cessation|discontinu|stop|interrupt)\w*",
    ),
    ("reserve", 2, AFTER, 5, "reserve restrict limit confine defer", ""),
    ("rather than", 2, AFTER, 4, "rather instead", r" (?:than|of)\b"),
    (
        "preferred over",
        2,
        AFTER,
        5,
        "preferred preferable preference favoured favored",
        r"(?: [\w-]+){0,1}? (?:over|to|than)\b",
    ),
    ("preferred over", 2, AFTER, 5, "superior", r" to\b"),
    (
        "preferred over",
        2,
        AFTER,
        5,
        "suggest suggests recommend recommends prefer prefers favour favours favor favors advise"
        " advises",
        r"(?: [\w'/-]+){1,7}? (?P<at>over|rather than|instead of)\b"
        r"(?! (?:the )?(?:\d|a |time|course|weeks?|days?))",
    ),
    ("preferred over", 2, AFTER, 5, "prefer prefers", r"(?: [\w'/-]+){1,6}? (?P<at>to)\b"),
    ("preferred over", 1, AFTER, 5, "advantage advantages", r" over\b"),
    # `one other than X is advised`, not `causes other than X`
    (
        "other than",
        1,
        AFTER,
        3,
        "other",
        r" than\b(?= (?:[\w-]+ ){1,3}(?:is|are|should|may|can|must) )",
    ),
    (
        "preferred over",
        2,
        AFTER,
        5,
        "recommended suggested advised chosen used",
        r"(?: [\w-]+){0,2}? (?:over|in preference to)\b(?! (?:the )?(?:\d|a |time|course|weeks?|days?))",
    ),
    (
        "preferred over",
        2,
        AFTER,
        5,
        "more",
        r" (?:effective|accurate|sensitive|specific|reliable|useful|suitable|efficacious)(?:ly)?"
        r"(?: [\w-]+){0,3}? than\b",
    ),
    (
        "replaced",
        2,
        BEFORE,
        10,
        "changed switched replaced exchanged",
        r" (?:to|by|with|for)\b",
        "be",
    ),
    ("replaced", 2, AFTER, 5, "replaced superseded", "", "has have largely now mostly"),
    (
        "preferred over",
        2,
        AFTER,
        5,
        "better superior safer",
        r"(?: [\w-]+){0,1}? than\b",
    ),
    ("inferior", 2, BEFORE, 8, "inferior worse", r" (?:to|than|outcomes?|survival)\b"),
    (
        "less effective",
        2,
        BEFORE,
        8,
        "less",
        r" (?:effective|accurate|sensitive|useful|reliable|suitable|well|preferred|specific"
        r"|favou?rable|benefit|likely to (?:help|work|succeed|benefit|respond|be effective))\b",
    ),
    ("avoid", 2, AFTER, 8, "avoid avoiding avoids", ""),
    ("avoid", 2, AFTER, 8, "avoidance", r" of\b"),
    ("avoided", 2, BEFORE, 14, "avoided", ""),
    ("contraindicated", 2, BEFORE, 14, "contraindicated contra-indicated", ""),
    (
        "contraindication to",
        2,
        AFTER,
        6,
        "contraindication contraindications contraindicate contraindicates contraindicating",
        r"(?: [\w-]+){0,1}?(?: (?:to|for|against))?\b",
    ),
    (
        "harmful",
        2,
        BEFORE,
        12,
        "harmful unsafe dangerous hazardous detrimental deleterious",
        "",
    ),
    (
        "harmful",
        2,
        BEFORE,
        12,
        "cause causes caused causing do does may can more net potential",
        r" (?:\w+ )?harm\b",
    ),
    ("unclear", 2, AFTER, 10, _OPEN, r"(?= (?:whether|if|how|which|what|for|about|of|that)\b)"),
    ("unclear", 2, AFTER, 3, _OPEN, _NEXT, _SAID_OF_IT),
    ("unclear", 2, BEFORE, 10, _OPEN, ""),
    ("unclear", 2, BEFORE, 12, "remain remains", r" (?:to be|an open|open|unproven|under)\b"),
    (
        "unclear",
        2,
        BEFORE,
        12,
        "further more",
        r" (?:[\w-]+ )?(?:study|studies|research|trials|evidence|data|investigation)\b",
    ),
    (
        "unreliable",
        2,
        BEFORE,
        10,
        "unreliable unreliably misleading insensitive nonspecific non-specific inaccurate",
        "",
    ),
    (
        "misleads",
        2,
        BEFORE,
        10,
        "mislead misleads overestimate overestimates underestimate underestimates overdiagnose",
        "",
    ),
    (
        "can miss",
        2,
        BEFORE,
        8,
        "miss misses",
        "",
        "can may could might often sometimes easily both",
    ),
    (
        "can miss",
        2,
        BEFORE,
        8,
        "may can could might",
        r" (?:still |also |initially )?be (?:falsely |misleadingly )?(?:negative|normal|absent)\b",
    ),
    (
        "poor test",
        2,
        BEFORE,
        10,
        "low lower",
        r" (?:[\w-]+ )?(?:yield|sensitivity|specificity|accuracy|diagnostic value)\b",
    ),
    (
        "poor test",
        2,
        BEFORE,
        10,
        "poor poorly",
        r" (?:[\w-]+ )?(?:predict\w*|sensitivity|specificity|accuracy|marker|guide|test|threshold"
        r"|measure|correlat\w*|agreement|yield|understood|defined|studied|characteri[sz]ed)\b",
    ),
    ("stopped", 2, AFTER, 5, "stop withhold discontinue", ""),
    ("stopped", 2, AFTER, 5, "stopping withholding discontinuing", "", _AFTER_IT),
    ("stopped", 2, BEFORE, 8, "stopped withheld discontinued withdrawn", ""),
    ("stopped", 2, BEFORE, 8, "paused interrupted", "", "be is are was were being temporarily"),
    # allowed, and no more
    (
        "second line",
        1,
        BEFORE,
        12,
        "after",
        r" (?:at least )?(?:one|two|three|four|several|other|first-line|second-line|third-line"
        r"|standard|conventional|\d+)\b[^.;]{0,40}?\b(?:lines?|therap(?:y|ies)|treatments?|drugs?)\b",
    ),
    (
        "second line",
        1,
        BEFORE,
        10,
        "second second-line third third-line last last-line last-resort",
        r"(?:[ -]line|[ -]resort|\b)(?=[ ,.;)])",
    ),
    (
        "if others fail",
        1,
        BEFORE,
        12,
        "if when once after where unless",
        r"\b[^.;]{0,70}?\b(?:fail(?:s|ed|ure)?|not (?:tolerated|possible|suffice|enough|available"
        r"|respond\w*|controlled|improve\w*)|unavailable|contraindicated|insufficient|inadequate"
        r"|refractory|cannot|persists?)\b",
    ),
    (
        "may be used",
        1,
        BEFORE,
        8,
        "may might could can",
        _between(2)
        + r"be"
        + _between(1)
        + r"(?:considered|used|offered|tried|added|given|done|measured|reasonable|useful|helpful"
        r"|beneficial|appropriate|attempted|enough|sufficient|justified|discussed|performed"
        r"|weighed)\b",
    ),
    (
        "may help",
        1,
        BEFORE,
        8,
        "may might could",
        r" (?:help|work|benefit|improve|reduce|lower|prevent|be of|suit)\b",
    ),
    ("either", 1, AFTER, 8, "either", r"\b[^.;]{0,90}? or\b"),
    ("an option", 1, BEFORE, 10, "option options alternative alternatives", ""),
    (
        "weighed",
        1,
        EITHER,
        12,
        "case-by-case individualised individualized selected discretion caution cautious cautiously"
        " cautioned",
        "",
    ),
    ("off-label", 1, EITHER, 12, "off-label unlicensed unregistered", ""),
    (
        "raises the risk",
        1,
        BEFORE,
        8,
        "increase increases increased raise raises raised higher greater excess more",
        _between(4)
        + r"(?:risks?|mortality|bleeding|deaths?|infections?|adverse|complications?|toxicity"
        r"|events|harm)\b",
    ),
    ("raises the risk", 1, BEFORE, 8, "add adds added", r" to the (?:[\w-]+ )?(?:risk|harm)\b"),
    (
        "worsens",
        1,
        BEFORE,
        8,
        "worsen worsens worsened aggravate aggravates precipitate precipitates exacerbate"
        " exacerbates",
        "",
    ),
)

_CUE_WORD_RE = re.compile(r"[a-z]+(?:['-][a-z]+)*")
_CUE_BREAK_RE = re.compile(
    r"[.;:](?=\s|$)|\(|, (?:and|so) |\b(?:but|whereas|although|though|while|however|yet)\b"
)
_CONDITION_RE = re.compile(r"\b(?:if|when|once|unless|where|whenever)\b")
_OF_WHOM_RE = re.compile(
    r"(?<=\w )(?:who|whom|whose|(?:in|for|of|with|on) which|case that)(?: [\w'-]+){0,3} $"
)
_CLASS_OF_PATIENT_RE = re.compile(r"\b(?:nyha|functional|who|killip|mwho|nephritis) $")
_PLAIN = {0x2019: "'", 0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2212: "-", 0xA0: " "}


def _cue_rows():
    """{first word: [the rows it may open, their expressions compiled]}."""
    rows = {}
    for name, strength, side, reach, firsts, then, *given in CUES:
        turned = bool(name) and name.isupper()
        given = given[0] if given else ""
        before = frozenset(given.lstrip("!").split())
        then = re.compile(then) if then else None
        row = (name.lower(), strength, side, reach, turned, then, before, given[:1] != "!")
        for word in firsts.split():
            rows.setdefault(word, []).append(row)
    return rows


_CUE_ROWS = {}
# no other cue is looked for among the words of these: `not be delayed` holds `be delayed`
_READ_WHOLE = ("only if", "if others fail", "neither", "not waited for", "must not delay")


def plain_text(text):
    """A statement in lower case, with one kind of apostrophe, hyphen and space: each character in
    its place, so that a cue found here is at the same place in the statement as written."""
    text = text.translate(_PLAIN)
    low = text.lower()
    return (
        low
        if len(low) == len(text)
        else "".join(x if len(x.lower()) > 1 else x.lower() for x in text)
    )


def _only_a_condition(text, at):
    """Whether what is said at `at` only sets a condition: `if X has not helped, …`, `…, unless X has
    had no effect`, `patients in whom X cannot be done`."""
    if _OF_WHOM_RE.search(text, max(0, at - 80), at):
        return True
    start = 0
    for m in _CUE_BREAK_RE.finditer(text, 0, at):
        start = m.end()
    said = list(_CONDITION_RE.finditer(text, start, at))
    if not said:
        return False
    return bool(text[start : said[-1].start()].strip()) or "," not in text[said[-1].end() : at]


def cues_of(text):
    """The cues of a statement (`plain_text`), in the order of its words: [Cue]."""
    if not _CUE_ROWS:
        _CUE_ROWS.update(_cue_rows())
    out, free, before = [], 0, ""
    for m in _CUE_WORD_RE.finditer(text):
        at, end, word = m.start(), m.end(), m.group(0)
        said_before, before = before, word
        if at < free:
            continue
        rows = _CUE_ROWS.get(word)
        if rows is None and "-" in word:  # not-recommended
            word = word.split("-", 1)[0]
            rows, end = _CUE_ROWS.get(word), at + len(word)
        if rows is None:
            continue
        for name, strength, side, reach, turned, then, given, wanted in rows:
            if given and (said_before in given) != wanted:
                continue
            stop = end
            if then is not None:
                follows = then.match(text, end)
                if not follows:
                    continue
                stop = follows.end()
                if "at" in then.groupindex:
                    at = follows.start("at")
            if not strength or turned or name in _READ_WHOLE:
                free = stop
            if (
                not strength
                or (word == "not" and said_before == "or")  # whether or not
                or (word in ("no", "neither") and said_before == "with")
                or (name == "class iii" and _CLASS_OF_PATIENT_RE.search(text, 0, at))
                or (name != "if others fail" and _only_a_condition(text, at))
            ):
                break
            out.append(Cue(name, strength, side, reach, turned, at, stop))
            if name == "not waited for":  # the test is not waited for: the treatment is not delayed
                out.append(Cue("not delayed", 3, BEFORE, 12, True, at, stop))
            elif (
                name == "must not delay"
            ):  # `imaging must not delay it`, `do not delay it for imaging`
                out.append(Cue("not waited for", 3, AFTER, 8, False, at, stop))
                out.append(Cue("not delayed", 3, AFTER, 8, True, at, stop))
            break
    return out


# what the index keeps of a claim (claims_index.py): the strongest of its cues, 0 to 3, and CUE_TURNED
# more when one limits stopping
CUE_TURNED = 4


def cue_mark(text):
    """How much a statement limits any action at all, as one number: 0 for not at all."""
    cues = cues_of(plain_text(text))
    use = max([c.strength for c in cues if not c.turned] or [0])
    return use + (CUE_TURNED if any(c.turned for c in cues) else 0)


def cues_digest():
    """A short hash of the table, so that an index made with another is built anew."""
    said = repr((CUES, _CUE_BREAK_RE.pattern, _CONDITION_RE.pattern, _OF_WHOM_RE.pattern))
    return hashlib.sha256(said.encode("utf-8")).hexdigest()[:12]
