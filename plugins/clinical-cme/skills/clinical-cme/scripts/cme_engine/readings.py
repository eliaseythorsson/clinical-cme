# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Whether two readings of a dose, threshold or figure in its source agree (issue #840)."""

import hashlib
import json
import re

from .claims_format import claim_figures, claim_needs_signature, claim_read_in_run
from .usage import signed_only
from .utilities import iso

# ---------------------------------------------------------------- two readings of a figure (#840)
#
# A dose, a threshold or a figure under another kind (claim_needs_signature) goes on a card or
# decides an answer once two helpers have each read it in its source and agree on the number, its
# sign, its unit and who it applies to (ADR 0033, amended 2026-12-24). Each fills in the same form
# (figure_form.md), the second without seeing the first:
#
#   {"figures": [{"n": "5", "sign": "≤", "unit": "mg/kg", "often": "twice daily"}],
#    "names": ["HbA1c"], "who": "adults on dialysis"}
#
# **Form is compared with form** (same_reading), never a form with prose: equal after the closed
# lists below (units, how often, signs), or not agreed. What is in no list is no form (read_form).
# `who` is equal text; `anyone` where nobody is named.
#
# Then the words that go on the card must be the form's (explains): each figure of the form stands
# in the text, in order, in one of the wordings the lists give it; `who` stands there word for word;
# and what is left holds nothing that looks like a figure, a unit, a comparison, how often, a
# negation or people. That screen is the second lock, not the comparison: it can refuse a pair of
# equal forms, never make two unlike forms agree.
#
# Being refused too often is accepted: the claim is then taught, on no card and under no key. A
# reason is a word, never the figure: it is printed and logged.

READING_FIGURES_MAX = 20
READING_NAMES_MAX = 20
READING_WHO_MAX = 300
READING_DIFFERS = ("number", "sign", "unit")
WHO_ANYONE = "anyone"

_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _one_spelling(text):
    """`text` with one spelling of its spaces, minus signs, micro sign, exponents and `×`."""
    s = " ".join(str(text or "").split())
    s = re.sub(r"[−–‐‑]", "-", s).replace("μ", "µ").replace("m²", "m2")
    s = re.sub(r"\b10([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "10^" + m.group(1).translate(_SUPER), s)
    return re.sub(r"[×x*]\s*(?=10\^)", "×", s)


# ---- numbers

_N = r"(?:0|[1-9]\d*)(?:\.\d+)?"
_N_RE = re.compile(r"(-?%s)(?:(\s+to\s+|\s*-\s*|\s*/\s*)(-?%s))?\Z" % (_N, _N))
_THOUSAND_RE = re.compile(r"-?[1-9]\d{0,2}\.\d{3}\Z")  # `1.125`: a thousand to one reader in Europe
_COUNTED = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
)
_NUMBER_WORDS = _COUNTED.split()


def _number(n):
    """(first, `to` or `/` or None, second) of the form's `n`, or None when it is no plain number."""
    n = str(n) if isinstance(n, (int, float)) and not isinstance(n, bool) else n
    m = _N_RE.match(_one_spelling(n)) if isinstance(n, str) else None
    if not m or any(x and _THOUSAND_RE.match(x) for x in m.group(1, 3)):
        return None
    rel = m.group(2) and ("/" if "/" in m.group(2) else "to")
    return m.group(1), rel, m.group(3)


_NO_NUMBER = ("", None, None)


def _number_said(n):
    a, rel, b = n

    def one(x):
        word = _NUMBER_WORDS[int(x)] if re.match(r"\d{1,2}\Z", x) and int(x) <= 20 else None
        return "(?:%s|(?i:%s))" % (re.escape(x), word) if word else re.escape(x)

    if rel is None:
        return one(a)
    if rel == "/":
        return one(a) + r"\s?/\s?" + one(b)
    return one(a) + (r"\s+to\s+" if "-" in (a[0], b[0]) else r"(?:\s+to\s+|\s?-\s?)") + one(b)


# ---- units: (name, spellings). A unit in no row is no form.

_UNITS = (
    ("µg", "µg ug mcg microgram micrograms"),
    ("mg", "mg milligram milligrams"),
    ("g", "g gram grams"),
    ("kg", "kg kilogram kilograms"),
    ("ng", "ng nanogram nanograms"),
    ("pg", "pg"),
    ("ml", "ml mL millilitre millilitres milliliter milliliters"),
    ("dl", "dl dL"),
    ("ul", "µl µL"),
    ("l", "l L litre litres liter liters"),
    ("mol", "mol"),
    ("mmol", "mmol"),
    ("umol", "µmol umol"),
    ("nmol", "nmol"),
    ("pmol", "pmol"),
    ("meq", "mEq"),
    ("iu", "IU"),
    ("miu", "mIU"),
    ("unit", "U unit units"),
    ("munit", "mU"),
    ("mmhg", "mmHg"),
    ("kpa", "kPa"),
    ("cmh2o", "cmH2O"),
    ("mosm", "mOsm"),
    ("kcal", "kcal"),
    ("bpm", "bpm"),
    ("beats", "beats"),
    ("breaths", "breaths"),
    ("cm", "cm"),
    ("mm", "mm"),
    ("m2", "m2"),
    ("bsa", "1.73m2"),
    ("celsius", "°C"),
    ("fahrenheit", "°F"),
    ("%", "% percent"),
    ("e6", "×10^6"),
    ("e9", "×10^9"),
    ("e12", "×10^12"),
    ("tablet", "tablet tablets"),
    ("capsule", "capsule capsules"),
    ("puff", "puff puffs"),
    ("drop", "drop drops"),
    ("point", "point points"),
    ("s", "s sec seconds"),
    ("min", "min minute minutes"),
    ("h", "h hour hours"),
    ("day", "day days"),
    ("week", "week weeks"),
    ("month", "month months"),
    ("year", "year years"),
)
_UNIT_SAID = {name: forms.split() for name, forms in _UNITS}
_UNIT_OF = {form: name for name, forms in _UNIT_SAID.items() for form in forms}
_PER_OFTEN = {"day": ("times", "1", "day"), "week": ("times", "1", "week")}  # mg/day is mg, daily


def _unit(text):
    """(the unit's names, the first and each `per`, how often when the unit says it), or None."""
    s = re.sub(r"1\.73\s+m2\b", "1.73m2", _one_spelling(text))
    if not s:
        return (), None
    names = [_UNIT_OF.get(p.strip()) for p in re.split(r"\s*/\s*|\s+per\s+", s)]
    if None in names:
        return None
    often = None
    if len(names) > 1 and names[-1] in _PER_OFTEN:
        often = _PER_OFTEN[names.pop()]
    return (tuple(names), often) if not any(n in _PER_OFTEN for n in names[1:]) else None


def _unit_said(names):
    def one(name):
        forms = [re.escape(f).replace(r"1\.73m2", r"1\.73\s?m2") for f in _UNIT_SAID[name]]
        return "(?:%s)" % "|".join(sorted(forms, key=len, reverse=True))

    if not names:
        return ""
    return r"\s?-?" + one(names[0]) + "".join(r"(?:\s?/\s?|\s+per\s+)" + one(n) for n in names[1:])


# ---- how often: ("times", how many, a unit of time), ("every", n, a unit of time)

_EACH = {"day": "daily", "week": "weekly", "month": "monthly", "year": "yearly"}


def _times_said(n, unit):
    per = [_EACH[unit]] + ["%s %s" % (w, unit) for w in ("a", "per", "every", "each")]
    if n == "1":
        return per + ["once " + p for p in per[:3]]
    said = ["%s times" % n, "%s times" % _NUMBER_WORDS[int(n)]] + (["twice"] if n == "2" else [])
    return ["%s %s" % (s, p) for s in said for p in per[:3]]


_OFTEN = {("times", str(n), u): _times_said(str(n), u) for n in range(1, 7) for u in _EACH}
_OFTEN[("every", "other", "day")] = ["every other day", "on alternate days", "every second day"]
_OFTEN[("every", "other", "week")] = ["every other week", "on alternate weeks"]
_OFTEN[("times", "1", "night")] = ["nightly", "once nightly", "every night"]
_OFTEN[("once",)] = ["once", "as a single dose"]
_OFTEN_OF = {said: key for key, saids in _OFTEN.items() for said in saids}
_EVERY_RE = re.compile(r"every (\d+)(?: to (\d+)|-(\d+))? (hour|day|week|month)s\Z")


def _often(text):
    """How often, as compared: None for a wording that is in no list; () for none."""
    s = _one_spelling(text).lower()
    if not s:
        return ()
    m = _EVERY_RE.match(s)
    return ("every", m.group(1), m.group(2) or m.group(3), m.group(4)) if m else _OFTEN_OF.get(s)


def _often_said(often):
    if not often:
        return ""
    if len(often) == 4:
        n, to = often[1], often[2]
        return r"\s+(?i:every\s+%s\s+%ss)" % (_number_said((n, to and "to", to)), often[3])
    said = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in _OFTEN[often])
    slash = r"|\s?/\s?" + often[2] if often[:2] == ("times", "1") else ""
    return r"(?:\s+(?i:%s)%s)" % (said, slash)


# ---- signs: as written before the number, and after it

_SIGNS = {"": "", ">": ">", "<": "<", "≥": "≥", "≤": "≤", ">=": "≥", "<=": "≤"}
_SIGN_BEFORE = {
    ">": ("> ", "above", "over", "more than", "greater than", "higher than", "longer than"),
    "<": ("< ", "below", "under", "less than", "lower than", "fewer than", "shorter than"),
    "≥": ("≥ ", ">= ", "at least", "no less than", "not less than"),
    "≤": (
        "≤ ",
        "<= ",
        "at most",
        "up to",
        "maximum",
        "a maximum of",
        "within",
        "no more than",
        "not more than",
        "do not exceed",
        "must not exceed",
    ),
}
_SIGN_AFTER = {
    "≥": "or (?:more|above|higher|over|greater|older|longer)",
    "≤": "or (?:less|below|lower|under|fewer|younger|shorter)",
}


# ---- the form


def read_form(reading):
    """(figures, names, who) of a reader's form as it is compared, or None when it is not in form:
    each figure (number, sign, unit, how often); a word in none of the lists is no form."""
    if not isinstance(reading, dict):
        return None
    figures, names, who = (reading.get(k) for k in ("figures", "names", "who"))
    names = [] if names is None else names
    if not isinstance(figures, list) or len(figures) > READING_FIGURES_MAX:
        return None
    if not isinstance(names, list) or len(names) > READING_NAMES_MAX:
        return None
    if not isinstance(who, str) or not re.search(r"\w", who) or len(who) > READING_WHO_MAX:
        return None
    if any(not isinstance(x, str) or not _name_ok(_one_spelling(x)) for x in names):
        return None
    out = []
    for f in figures:
        if not isinstance(f, dict) or set(f) - {"n", "sign", "unit", "often"}:
            return None
        n, sign = _number(f.get("n")), f.get("sign") or ""
        unit, often = f.get("unit") or "", f.get("often") or ""
        if f.get("n") in (None, "") and often and not sign and not unit:
            n = _NO_NUMBER  # `weekly`, of nothing counted
        if n is None or not all(isinstance(x, str) for x in (sign, unit, often)):
            return None
        sign, unit, often = _SIGNS.get(sign.strip()), _unit(unit), _often(often)
        if sign is None or unit is None or often is None or (unit[1] and often):
            return None
        out.append((n, sign, unit[0], unit[1] or often))
    return (
        tuple(out),
        tuple(_one_spelling(x) for x in names),
        _one_spelling(who).strip(" .,;:").lower(),
    )


def _name_ok(name):
    """A name that explains a digit in a text (`HbA1c`, `type 2 diabetes`) or stands before a figure
    (`widgetol 5 mg`): it begins with a letter and holds nothing of a figure's own words."""
    if not re.match(r"[^\W\d_][\w .+-]{1,59}\Z", name) or re.match(r"(?i)[qx]\W*\d", name):
        return False
    return not _LEFT.search(re.sub(r"\d", " ", name)) and not re.search(r"\d\s*[.,]\s*\d", name)


def same_reading(first, second):
    """Why two forms (read_form) do not agree: `number`, `sign` or `unit` where one figure plainly
    contradicts the other, `who`, or `form`; None when they are equal."""
    a, b = first[0], second[0]
    if a != b:
        if len(a) == len(b):
            for (n1, s1, u1, o1), (n2, s2, u2, o2) in zip(a, b):
                if n1 != n2:
                    return "number" if u1 == u2 else "form"
                if s1 != s2:
                    return "sign" if s1 and s2 else "form"
                if u1 != u2:
                    return "unit" if u1 and u2 else "form"
                if o1 != o2:
                    return "form"
        return "form"
    return None if first[2] == second[2] else "who"


def reading_text(reading):
    """A form as the examiner is shown it, in one line."""
    figures = [f for f in reading.get("figures") or [] if isinstance(f, dict)]
    said = [" ".join(str(f.get(k) or "") for k in ("sign", "n", "unit", "often")) for f in figures]
    return " ".join(("%s (%s)" % (", ".join(said) or "no figure", reading.get("who"))).split())


# ---- whether a text says what the form says, and no more

# what may stand beside a figure, and before the people, with nothing between them
_BESIDE = {
    "before": "a an the of is are was at to in for with and or give take use dose aged",
    "after": "of or and to in for when on at is are was were should must may can with as by the then",
    "people": "a an the to in for of give among all treat offer start stop",
}
_BESIDE = {k: frozenset(v.split()) for k, v in _BESIDE.items()}
_WHO_AFTER = re.compile(  # the people go on: the form has only a part of them
    r"\s*(?:[-/]|(?:,\s*)?(?:or|and|with|without|who|whose|on|off|if|unless|except|but|aged|over|under"
    r"|above|below|not|in|during|while|taking|receiving|using|needing|having|than|after|before)\b)",
    re.I,
)
_PEOPLE = (
    r"\w*adults?\b|child\w*|p(?:a)?ediatric\w*|infan\w*|neonat\w*|newborn\w*|bab(?:y|ies)|toddlers?"
    r"|adolescen\w*|teenage\w*|elderly|frail\w*|patients?|people|persons?|\w*wom[ae]n|females?|m[ae]n"
    r"|males?|boys?|girls?|\w*pregnan\w*|breast-?\s?fe\w*|lactat\w*|\w*dialysis\w*|ha?emofiltration"
    r"|(?:renal|kidney|hepatic|liver)\s+(?:impair\w*|fail\w*|disease|insuff\w*)|cirrho\w*"
    r"|immuno(?:suppress|compromis)\w*|sever(?:e|ely|ity)|preterm|premature"
)
_TIME = (
    r"\w*(?:hour|dai|day|night|week|month|year|annual|minute)\w*|seconds|quarterly|mornings?|evenings?"
    r"|noon|bedtime|meals?|bd|bid|tds|tid|qid|qds|od|qd|qod|qhs|qw|biw|tiw|om|prn|nocte|mane|per|each"
    r"|needed|required|necessary|food|every|alternate|times|intervals?|apart|prior|ago"
)
_COMPARES = (
    r"above|below|over|under|exceed\w*|than|least|most|max\w*|min(?:imum|imal)?|more|less|higher|lower"
    r"|greater|fewer|older|younger|longer|shorter|up|upwards?|onwards?|downwards?|beyond|beneath|about"
    r"|around|approx\w*|roughly|nearly|almost|circa|ca|between|within|plus|minus|equal\w*|ceiling|cap"
    r"|limit\w*|surpass\w*|short|past|tops|outside|inside|north|delta|reach\w*|cross\w*|excess|much"
    r"|weight|bodyweight|surface|total|little|some|close|near|extra|further|additional"
)
_COUNTS = (
    "|".join(_NUMBER_WORDS)
    + r"|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|thousands?"
    r"|millions?|half|halv\w*|thirds?|quarters?|doubl\w*|tripl\w*|quadrupl\w*|twice|thrice|once|\w*fold"
    r"|dozen|couple|divided"
)
_NOT = (
    r"not|no|never|without|except\w*|excluding|unless|unlike|nor|neither|non|cannot|instead|rather"
    r"|other|omit\w*|off|if|but|\w+n't|until|before|after|during|while"
)
_UNIT_WORDS = "|".join(
    re.escape(f) for forms in _UNIT_SAID.values() for f in forms if f[0].isalpha() and len(f) > 1
)
_LEFT = re.compile(
    r"\d|[<>≤≥⩽⩾=~≈±%%‰°℃℉×/^·]|\b(?i:%s)\b|\b(?:%s)\b|(?:\b[A-Za-z]\.){2}"
    % ("|".join((_PEOPLE, _TIME, _COMPARES, _COUNTS, _NOT)), _UNIT_WORDS)
)
_INSTRUCTS = (
    re.compile(  # says what to do with the figure: the verdict `confirmed` is what covers it
        r"\b(?:must|should|do|is|are)\s+not\s+(?:be\s+)?(?:given|give|used|use|recommended)\b"
        r"|\bnever\s+(?:give|use)\b",
        re.I,
    )
)
_MARK = "\x01"  # stands for the letters of a part of the text that is accounted for
_KNOWN_NAME = re.compile(r"\btype [12] diabetes\b|\b[A-Z][A-Za-z]+-?\d\w*")  # HbA1c, IL-6


def _figure_re(figure):
    n, sign, unit, often = figure
    before, after = "", ""
    if sign:
        words = [
            re.escape(w.strip()) + (r"\s*" if w.endswith(" ") else r"\s+")
            for w in _SIGN_BEFORE[sign]
        ]
        before = "(?i:%s)" % "|".join(w.replace(r"\ ", r"\s+") for w in words)
        after = _SIGN_AFTER.get(sign, "")
    often = _often_said(often)
    if n == _NO_NUMBER:
        return re.compile(r"(?<=[\w,)])%s(?![\w^/-])" % often)
    core = _number_said(n) + _unit_said(unit)
    forms = [before + core + often]
    if after:
        said = r"\s+(?i:%s)" % after.replace(" ", r"\s+")
        forms += [core + said + often, core + often + said]
    return re.compile(r"(?<![\w.,:/^·⁻-])(?:%s)(?![\w^%%‰°·⁻/-]|[.,:]\d)" % "|".join(forms))


def explains(form, text):
    """Why the form (read_form) is not all that `text` says of figures and people (the module's
    comment): `number` (the text does not hold one of its numbers), `who` or `form`; None when it
    is."""
    figures, names, who = form
    s = _one_spelling(text)
    if re.search(r"\d,\s?\d", s) or _MARK in s:  # 0,125 or 1,125: which is it?
        return "form"
    numerals = set(re.findall(r"\d+(?:\.\d+)*", s))
    numerals |= {str(i) for i, w in enumerate(_NUMBER_WORDS) if re.search(r"(?i)\b%s\b" % w, s)}
    if any(x and x.lstrip("-") not in numerals for n in figures for x in (n[0][0], n[0][2])):
        return "number"
    people = [] if who == WHO_ANYONE else _people(s, who)
    if people is None:
        return "who"
    known = [m.group(0) for m in _KNOWN_NAME.finditer(s) if _name_ok(m.group(0))]
    for name in sorted(set(names) | set(known), key=len, reverse=True):
        s = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(name), lambda m: _MARK * len(m.group(0)), s)
    found, at = [], 0
    for f in figures:
        found.append(_figure_re(f).search(s, at))
        if not found[-1]:
            return "form"
        at = found[-1].end()
    spans = [m.span() for m in found]
    if not all(
        _stands_alone(s, m, f[1] or f[0] == _NO_NUMBER, people + spans)
        for m, f in zip(found, figures)
    ):
        return "form"
    left = _accounted(s, spans)
    # a figure within the words for the people is a figure like any other
    if any(re.search(r"\d", left[a:b]) for a, b in people):
        return "form"
    return "form" if _LEFT.search(_INSTRUCTS.sub(" ", _accounted(left, people))) else None


def _accounted(s, spans):
    for a, b in spans:
        s = s[:a] + _MARK * (b - a) + s[b:]
    return s


def _people(s, who):
    """Where the people of the form stand in `s`, or None: they do not stand there word for word, or
    the words beside them say more of who they are."""
    found = []
    for m in re.finditer(r"(?i)(?<![\w-])%s(?![\w-])" % re.escape(who), s):
        before = re.search(r"(\S+)\s*\Z", s[: m.start()])
        word = before.group(1).lower() if before else ""
        if word and word[-1] not in ".,;:(" and word not in _BESIDE["people"]:
            return None
        if _WHO_AFTER.match(s[m.end() :]):
            return None
        found.append(m.span())
    return found or None


def _stands_alone(s, m, free, spans):
    """Whether the words that touch the figure `m` in `s` leave it as it is; `free`: any word may stand
    before it, since a sign does, or it has no number; `spans`: the people and the figures."""
    before = re.search(r"(\S+)\s*\Z", s[: m.start()])
    word = before.group(1).lower() if before else ""
    known = word and (word[-1] in ",;:(" + _MARK or before.end(1) in [b for _, b in spans])
    if word and not free and not known and word not in _BESIDE["before"]:
        return False
    after = s[m.end() :]
    if not after.strip() or re.match(r"\s*(?:[,;:)(%s]|\.(?:\s|\Z))" % _MARK, after):
        return True
    word = re.match(r"\s+([A-Za-z]+)\b", after)
    starts = [a for a, _ in spans]
    return bool(word) and (
        word.group(1).lower() in _BESIDE["after"] or m.end() + word.start(1) in starts
    )


# ---- the two readings of a claim


def form_digest(statement, form):
    """A form as the ledger and the checker's list keep it: of the statement it was read for, so
    that an edited one has none, and unreadable, so that the second reader stays blind."""
    said = json.dumps([_one_spelling(statement), form[0], form[2]], ensure_ascii=False)
    return hashlib.sha256(said.encode("utf-8")).hexdigest()[:16]


def reading_digest(claim, reading):
    """form_digest of a reader's form that explains the claim's statement; None for any other."""
    form, statement = read_form(reading), str((claim or {}).get("statement") or "")
    return form_digest(statement, form) if form and explains(form, statement) is None else None


def reading_problem(claim, first, second):
    """Why two readings do not agree on `claim`. `second` is the checker's form; `first` its writer's,
    or the digest of an earlier reader's (reading_digest), or None. `reading`: the second is not
    there; `first`: it is sound and there is no first one to compare it with; `number`, `sign`,
    `unit`: they contradict each other; `who`; `form`: not in form, not equal, or not what the
    statement says. None when they agree, and for a claim that needs no second reading."""
    if not claim_needs_signature(claim):
        return None
    if not second:
        return "reading"
    mine, statement = read_form(second), str(claim.get("statement") or "")
    if mine is None:
        return "form"
    theirs = read_form(first)
    if theirs is not None:
        why = same_reading(theirs, mine)
        if why:
            return why
        # the names explain the text and are no part of the comparison: either reader's will do
        mine = (mine[0], mine[1] + theirs[1], mine[2])
    why = explains(mine, statement)
    if why or theirs is not None:
        return why
    if not isinstance(first, str):
        return "first"
    return None if first == form_digest(statement, mine) else "form"


# ---- the forms of earlier rounds
#
# The bank's lines hold no form (its format is shared with older engines, which refuse a field they
# do not know), so what this learner's rounds have read is kept in the ledger, `figure_forms`:
# {the claim's id in the bank: {"form": the digest both readers gave, "by": who read it: a round's
# id, and `<round>:writer`}}. Two readers with one digest: the claim's figures are read twice. A
# reader who gives another form starts it anew. A claim nobody's form is kept of, as every claim
# from before this, needs two readers; one that two reviewers of the whole-library run called right
# as it stands has had them (claims_format.claim_read_in_run).

FIGURE_FORMS_KEY = "figure_forms"
FIGURE_FORMS_MAX = 600  # beyond it the oldest go, and are read again


def figure_forms(st):
    got = st.get(FIGURE_FORMS_KEY) if isinstance(st, dict) else None
    return {
        k: v
        for k, v in (got if isinstance(got, dict) else {}).items()
        if isinstance(v, dict) and isinstance(v.get("form"), str) and isinstance(v.get("by"), list)
    }


def forms_before(st, sid):
    """{claim id: the digest an earlier reader than round `sid` gave}."""
    return {
        cid: e["form"]
        for cid, e in figure_forms(st).items()
        if any(str(b).split(":")[0] != sid for b in e["by"])
    }


def figures_agreed(st, claim):
    """Whether two readers agree on the figures of `claim` as it now stands (a record of the bank, with
    its readings): two equal forms are kept, or two reviewers of the whole-library run read it."""
    if claim_read_in_run(claim):
        return True
    e = figure_forms(st).get(claim.get("id"))
    return bool(e) and len(set(e["by"])) > 1 and e.get("said") == said_digest(claim)


def waits_to_be_signed(st, claim):
    """Whether claim_uses is to ask a signature of a figure in `claim`: the learner requires one, or no
    two readers agree on it yet."""
    return signed_only(st) or not figures_agreed(st, claim)


def once_more_waits(st, claim, forms):
    """The same once this round's checker confirms the bank's `claim`: one form kept (`forms`:
    forms_before) is then two."""
    return signed_only(st) or not (claim.get("id") in forms or claim_read_in_run(claim))


def said_digest(claim):
    return hashlib.sha256(_one_spelling(claim.get("statement")).encode("utf-8")).hexdigest()[:16]


def note_figure_forms(st, sid, rows, today):
    """`finish-prepare` of round `sid`: the forms its readers gave, `rows` of (claim id, claim,
    digest, the readers). Written again, the round's own are written anew. Returns whether any was."""
    kept = figure_forms(st)
    for cid, claim, digest, readers in rows:
        e = kept.pop(cid, None) or {}
        by = [b for b in e.get("by") or [] if str(b).split(":")[0] != sid]
        by = by if e.get("form") == digest else []
        kept[cid] = {
            "form": digest,
            "said": said_digest(claim),
            "by": (by + ["%s%s" % (sid, r) for r in readers])[-4:],
            "date": iso(today),
        }
    if rows:
        st[FIGURE_FORMS_KEY] = dict(list(kept.items())[-FIGURE_FORMS_MAX:])
    return bool(rows)


# ---- the screen for a card


_FIGURE_WORDS = re.compile(
    r"\b(?:\w*(?:hourly|daily|nightly|weekly|monthly|yearly|annually)|quarterly|bd|bid|tds|tid|qid|qds"
    r"|od|qd|qod|qhs|qw|biw|tiw|nocte|doubl(?:e|ed|ing)|halv\w+|half|tripl\w+|quadrupl\w+|twice|thrice"
    r"|\w+fold|(?:every|each|per|a)\s+(?:other\s+|second\s+)?(?:hour|day|night|week|month|year)"
    r"|alternate\s+\w+|(?:%s)\s+(?:or\s+(?:more|less|fewer|above|below|higher|lower)|\w+\s+(?:a|per)\s"
    r"|times|tablets?|puffs?|drops?|hours?|days?|weeks?|months?|years?))\b|(?:\b[a-z]\.){2,}|\b[qx]\W?\d"
    % "|".join(_NUMBER_WORDS),
    re.I,
)
_LIMIT = re.compile(
    r"(?:[<>≤≥~]|\b(?:above|below|over|under|than|least|most|exceeds?|up to|score of|dose of))\s*-?\d"
    r"|\d\s?(?:%%|%s)(?!\w)|\d\s+or\s+(?:more|less|fewer|above|below|higher|lower)\b" % _UNIT_WORDS,
    re.I,
)


def text_has_figure(text, year=0):
    """Whether `text` states a dose, a limit, how often or another figure: by the screen of
    claims_format, a number with a comparison or a unit, or a figure in words."""
    s = re.sub(r"\b[eE]\.g\.|\b[iI]\.e\.", " ", _one_spelling(text))
    return claim_figures(text, year) > 0 or bool(_FIGURE_WORDS.search(s) or _LIMIT.search(s))


_YEAR = re.compile(r"(?<![\d.])(?:19|20)\d\d(?![\d.]*\s?(?:%s|%%)(?!\w))(?!\.\d)" % _UNIT_WORDS)
_STATED = re.compile(
    r"(?:(?:above|below|over|under|than|least|most|exceeds?|up to|maximum|within|[<>≤≥])\s*)?"
    r"-?\d[\d.,]*(?:\s?[^\s\d]\S*)?(?:\s+or\s+(?:more|less|fewer|above|below|higher|lower|older))?",
    re.I,
)


def figures_stated(text, statements):
    """Whether each figure of a card's `text`, with the comparison and the unit beside it, and each word
    of how often, stands so in one of the `statements` of its claims: a card may not say another
    figure than the one two have read."""
    s = _YEAR.sub(" ", _KNOWN_NAME.sub(" ", _one_spelling(text)))
    said = [m.group(0) for rx in (_STATED, _FIGURE_WORDS) for m in rx.finditer(s)]
    held = " | ".join(_one_spelling(x) for x in statements).lower()
    return all(
        re.search(r"(?<![\w.])%s(?![\w/^]|\.\d)" % re.escape(x.lower().rstrip(".,;:)")), held)
        for x in said
    )
