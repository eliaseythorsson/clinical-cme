# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Whether two readings of a dose, threshold or figure in its source agree (issue #840); and what figures and
limits a teaching sentence or a claim states (ADR 0051)."""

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
    """`text` with one spelling of its spaces, minus signs, micro sign, exponents and `×`. A dash before
    a number is its minus, with a space between or in a word too, unless a number stands before it."""
    s = " ".join(str(text or "").split())
    s = re.sub(r"[‐-―−⁻﹘﹣－➖]", "-", s).replace("μ", "µ").replace("m²", "m2")
    s = re.sub(r"\b10([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "10^" + m.group(1).translate(_SUPER), s)
    s = re.sub(r"(?<!\d)(?<!\d )-\s+(?=\d)|\b(?i:minus|negative)\s+(?=\d)", "-", s)
    return re.sub(r"[×x*]\s*(?=10\^)", "×", s)


def _signs_of_number(s):
    """The characters of `s` that are a number and no plain digit: `½`, `²`, `Ⅳ`."""
    return [c for c in s if ord(c) > 127 and c.isnumeric()]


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
    r"|above|below|not|in|during|while|taking|receiving|using|needing|having|than|after|before"
    r"|(?!need\b)\w+(?:ed|ing))\b)",
    re.I,
)
_PEOPLE = (
    r"\w*adults?\b|child\w*|p(?:a)?ediatric\w*|infan\w*|neonat\w*|newborn\w*|bab(?:y|ies)|toddlers?"
    r"|adolescen\w*|teenage\w*|elderly|frail\w*|patients?|people|persons?|\w*wom[ae]n|females?|m[ae]n"
    r"|males?|boys?|girls?|\w*pregnan\w*|breast-?\s?fe\w*|lactat\w*|\w*dialysis\w*|ha?emofiltration"
    r"|(?:renal|kidney|hepatic|liver)\s+(?:impair\w*|fail\w*|disease|insuff\w*)|cirrho\w*"
    r"|\w*smok\w*|hospitali[sz]\w*|(?:in|out)patients?|ventilated|intubated|obes\w*"
    r"|immuno(?:suppress|compromis)\w*|sever(?:e|ely|ity)|preterm|premature"
)
_TIME = (
    r"\w*(?:hour|dai|day|night|week|month|year|annual|minute)\w*|seconds|quarterly|mornings?|evenings?"
    r"|noon|bedtime|meals?|breakfasts?|lunch\w*|dinners?|suppers?|teatime|bd|bid|tds|tid|qid|qds|od|qd|qod|qhs|qw|biw|tiw|om|prn|nocte|mane|per|each"
    r"|needed|required|necessary|food|every|alternate|times|intervals?|apart|prior|ago"
)
_COMPARES = (
    r"above|below|over|under|exceed\w*|than|least|most|max\w*|min(?:imum|imal)?|more|less|higher|lower"
    r"|greater|fewer|older|younger|longer|shorter|up|upwards?|onwards?|downwards?|beyond|beneath|about"
    r"|around|approx\w*|roughly|nearly|almost|circa|ca|between|within|plus|minus|equal\w*|ceiling|cap"
    r"|highest|lowest|upper|largest|smallest|greatest|biggest|top|bottom|tenths?|fifths?|sixths?"
    r"|sevenths?|eighths?|ninths?|hundredths?|thousandths?|fractions?"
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
    r"\d|(?<!\S)-\s*(?=[\d\x01])|[<>≤≥⩽⩾=~≈±%%‰°℃℉×/^·]|\b(?i:%s)\b|\b(?:%s)\b|(?:\b[A-Za-z]\.){2}"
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
    if re.search(r"\d,\s?\d", s) or _MARK in s or _signs_of_number(s):  # 0,125 or 1,125: which?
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
# id, and `<round>:writer`, "reading": the form itself, only once two agree, for the cards that rest
# on it}}. Two readers with one digest: the claim's figures are read twice. A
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


def kept_reading(st, claim):
    """The form two readers gave of `claim` as it now stands, or None."""
    e = figure_forms(st).get(claim.get("id")) if figures_agreed(st, claim) else None
    reading = e and e.get("reading")
    return reading if e and reading_digest(claim, reading) == e["form"] else None


def kept_readings(st):
    """{claim id: the form two readers gave of a bank claim}: whoever uses one has the claim itself
    (claim_holds: a form that is not all its statement says holds nothing)."""
    return {
        cid: e["reading"]
        for cid, e in figure_forms(st).items()
        if len(set(e["by"])) > 1 and isinstance(e.get("reading"), dict)
    }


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
    digest, the readers, the form). Written again, the round's own are written anew. Returns whether any was."""
    kept = figure_forms(st)
    for cid, claim, digest, readers, reading in rows:
        e = kept.pop(cid, None) or {}
        by = [b for b in e.get("by") or [] if str(b).split(":")[0] != sid]
        by = by if e.get("form") == digest else []
        kept[cid] = {
            "form": digest,
            "said": said_digest(claim),
            "by": (by + ["%s%s" % (sid, r) for r in readers])[-4:],
            "date": iso(today),
        }
        if len(set(kept[cid]["by"])) > 1:  # agreed: no later reader is the second of it any more
            kept[cid]["reading"] = reading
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
_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand"
_NUMBER_WORD = "(?:%s|%s)" % ("|".join(_NUMBER_WORDS), _TENS)
_LIMIT_WORDS = re.compile(  # `aged sixty or over`, `at least three`, `below seven`
    r"\b(?:above|below|over|under|than|least|most|exceed\w*|up to|within|maximum(?: of)?|aged|score of"
    r"|dose of|between)\s+%s\b|\b%s\s+or\s+(?:more|less|fewer|above|below|higher|lower|over|under|older"
    r"|younger|greater|longer|shorter)\b" % (_NUMBER_WORD, _NUMBER_WORD),
    re.I,
)


def text_measures(text):
    """Whether `text` states a figure with a unit, a comparison or how often: a bare number is none."""
    s = re.sub(r"\b[eE]\.g\.|\b[iI]\.e\.", " ", _one_spelling(text))
    return any(rx.search(s) for rx in (_FIGURE_WORDS, _LIMIT, _LIMIT_WORDS)) or bool(
        _signs_of_number(s)
    )


def text_has_figure(text, year=0):
    """Whether `text` states a dose, a limit, how often or another figure: by the screen of
    claims_format, a number with a comparison or a unit, or a figure in words."""
    return claim_figures(text, year) > 0 or text_measures(text)


# ---- a card and a key's sentence against the claims they cite
#
# A card and a key are the learner's: what two readers agreed on is worth nothing if the card says it
# otherwise. So a text that states a figure is held to **one** claim it cites (text_holds):
#
# - a claim that needs two readings or a signature: to the form both readers gave, by `explains`, all
#   its figures and its patients, and no other;
# - signed, with no form kept: to the statement the physician signed. Every figure of the text, read
#   by the closed lists above with its sign, unit and how often, is one of the statement's, and what
#   is left of the two (people, comparisons, negations, times) is the same;
# - one the rule asks no second reading of: to its statement likewise, save that the text may leave
#   out some of it.
#
# Before any of these, by a closed rule and no list of dangers (_brings): the text has no word that is
# neither in the claim's statement nor in the short list _FREE, and it negates what the statement
# negates. Where the statement has several figures, the text is one unbroken part of it, so that no
# figure changes its owner; with one figure its words keep their order, but for a clause moved or left
# out whole (_in_order), so that no two drugs or verbs change partners.
#
# That is asked of what states the figure: a card's front, a key's sentence, and a sentence of a card's
# `context` that itself states one. A context sentence without a figure explains in its own words, and
# the checker reads it against the source; here it only may not turn the claim round (_adds): another
# dose in words, `never give` the claim's own drug, or `the same in` patients the claim has not. On a
# claim a physician signed the front alone is held, never the context.
#
# A claim with neither a form nor a signature holds no text that states a figure.


def claim_holds(claim, reading, exact=False):
    """What a text on `claim` is held to: [(`form`, (a form, its statement)) or (`signed`, `read` or
    `said`, its statement)].
    `reading`: the form two readers gave of it as it stands, or None; `exact`: two reviewers of the
    whole-library run called exactly this statement right (claim_read_in_run). It is held as a
    signed one, but for a card's context, which only a physician's signature frees (`read`)."""
    statement, form = str(claim.get("statement") or ""), read_form(reading)
    if not claim_needs_signature(claim):
        return [("said", statement)]
    out = [("form", (form, statement))] if form and explains(form, statement) is None else []
    if claim.get("standing") == "signed":
        return out + [("signed", statement)]
    return out + ([("read", statement)] if exact else [])


_EDITION = re.compile(  # the year of a text, not a number of the patient's
    r"\b(?:in|the|a|an|of|since|from)\s+(?:19|20)\d\d(?=[\s,;:.)]+(?!%s)(?:text|guid\w+|edition|update"
    r"|statement|consensus|recommendation\w*|trial|review|handbook)\b)" % "\\d",
    re.I,
)
_ANY_PATIENT = re.compile(r"\b(?:(?:an?|the|your|this)\s+)?(?:patients?|people|persons?)\b", re.I)


def _no_edition(text):
    return _EDITION.sub(" ", _one_spelling(text))


def text_holds(text, held, year=0, context="", card=False):
    """Whether one of `held` (claim_holds of each claim it cites) holds what a text says of figures and
    people. `context`: a card's own, held sentence by sentence (the comment above). A text that states no
    figure is held only to what claims on a figure negate: it may not turn them all round. `card`: the text
    is a card's front, which keeps its claim's conditions too (_keeps); a key's sentence is of a patient
    whose conditions the question has given."""
    said = [s for s in re.split(r"(?<=[.!?])\s+", " ".join(str(context or "").split())) if s]
    figures = [s for s in said if text_has_number(_SENTENCE_ONLY.sub(" ", s), year)]
    plain = [s for s in said if s not in figures]
    stated = text_has_number(text, year)
    if card and not stated and _unlimited(text, held):
        return False
    if not stated:
        ours = [_statement(x) for x in held if x[0] != "said"]
        turns = _words_said(_no_edition(text))[1]
        if held and len(ours) == len(held) and not any(turns <= _words_said(x)[1] for x in ours):
            return False
        if not figures and not ours:
            return True  # nothing here is on a figure
    fronts = held  # those that may hold a card's front: it keeps what they tie to the figure
    if card and stated:
        fronts = [x for x in held if _keeps(x, text)]
    signed = {_statement(x) for x in held if x[0] == "signed"}
    free = signed and all(x[0] == "said" or _statement(x) in signed for x in held)
    if free and (not stated or any(_holds(x, text) for x in fronts if _statement(x) in signed)):
        return True
    for one in fronts:
        front = not stated or _holds(one, text)
        if figures and not _holds_all(one, text, figures):
            front = front and all(
                (stated and _holds_part(one, s)) or any(_holds(x, s) for x in held) for s in figures
            )
        elif figures:
            front = True
        if front and not any(_adds(_statement(one), s) and not _warns(s, held) for s in plain):
            return True
    return False


# What a claim ties to its figure, a card's front keeps: a front without `in suspected gout`, `with folic
# acid` or `by slow infusion` states another dose, though every word of it is the claim's. Every clause
# that one of _OPENS begins, what is joined on (`and`, `plus`, `alongside`), and each word for a route, a
# rate or a doubt. So of a claim with one figure, and of any that is held by its form: a card on that
# says all its figures as it is. One with several figures that is signed may be quoted in part: its
# opening clause and those words.
_KEPT_WORDS = re.compile(
    r"(?i)\b(?:oral(?:ly)?|mouth|iv|intravenous\w*|im|intramuscular\w*|sc|subcutaneous\w*|intrathecal\w*"
    r"|inhal\w*|nebuli\w*|topical\w*|rectal\w*|infus\w*|bolus\w*|slow\w*|rapid\w*|alongside|plus"
    r"|consider\w*)\b"
)


def _keeps(held, text):
    """Whether a card's front says every condition of a claim it cites (`held`, an entry of claim_holds;
    the comment above)."""
    statement = _no_edition(_statement(held))
    whole, said = _clauses(statement), set(_words_said(_no_edition(text))[0])
    one = sum(isinstance(w[0], tuple) for w in whole) + _loose(statement) == 1
    every, inside, joined_on = one or held[0] == "form", False, False
    for n, (word, opens, ends, joined) in enumerate(whole):
        inside = (opens and (every or not n)) or (inside and not ends and not joined)
        joined_on = every and (joined or joined_on)
        if (inside or joined_on) and isinstance(word, str) and word not in said:
            return False
    if not all(_base(w) in said for w in _KEPT_WORDS.findall(statement)):
        return False
    theirs, mine = _strengths(statement), _strengths(text)
    return all(theirs[w] == strength for w, strength in mine.items() if w in theirs)


def _unlimited(text, held):
    """Whether a front without a figure makes a limited `never` an absolute one: `contraindicated in adults`,
    cut from a claim that says so of adults below a figure, and no other claim it cites says it."""
    said, turns = _words_said(_no_edition(text))
    of = [
        (_words_said(_no_edition(_statement(x)))[0], text_has_number(_statement(x)))
        for x in held
        if turns and turns <= _words_said(_no_edition(_statement(x)))[1]
    ]
    whole = [limited for words, limited in of if set(said) <= set(words)]
    return bool(whole) and all(whole)


def _strengths(text):
    """{a word: the `may`, `can` or `must` said of it}: `may be given` is weaker advice than `is given`, and
    `must be given` stronger. `should` is neither: a card may say `is given` for it."""
    out, now = {}, set()
    text = re.sub(r"(?i)\b(?:has|have)\s+to(?=\s+be\b)", "must", _no_edition(text))
    for m in _TOKEN.finditer(_in_digits(text)):
        word = (m.group("word") or "").lower()
        if word in ("may", "can", "must"):
            now.add(word)
        elif word and word not in _FREE:
            out.setdefault(_base(word), set()).update(now)
        if word not in _FREE:
            now = set()
    return out


def _warns(sentence, held):
    """Whether a claim the card cites says a context sentence that the front's claim does not: `reduce the
    widgetol dose in kidney impairment`. A card with its warning is safer than the same card without. The
    sentence says every word of that claim, in its order and turns, the drug's name too: `the dose` or `it`
    would be read as the front's drug, and a word both claims have may be a second drug or a condition."""
    said, turns = _words_said(_no_edition(sentence))
    return any(
        _words_said(x)[1] == turns
        and set(_words_said(x)[0]) <= set(said)
        and not _brings(x, _no_edition(sentence))
        for x in (_no_edition(_statement(h)) for h in held)
    )


def _statement(one):
    return one[1][1] if one[0] == "form" else one[1]


def _holds(one, text, parts=()):
    """Whether one entry of claim_holds holds a text that states a figure (`parts`: _brings)."""
    (how, what), text = one, _no_edition(text)
    if _brings(_statement(one), text, [_no_edition(p) for p in parts]):
        return False
    if how != "form":
        return _says_as(what, text, how != "said")
    form = what[0]
    return explains(form, text) is None or (
        not _ANY_PATIENT.search(form[2]) and explains(form, _ANY_PATIENT.sub(" ", text)) is None
    )


def _holds_part(one, sentence):
    """The same of a further sentence, once the front has said it all: it may say a part of it."""
    sentence, statement = _no_edition(sentence), _statement(one)
    return not _brings(statement, sentence) and _says_as(statement, sentence, False)


def _holds_all(one, text, figures):
    """The same of a front and the sentences of its context that state a figure, as one text."""
    text = text if not text or text[-1] in ".!?:" else text + "."
    parts = tuple(x for x in [text] + figures if x)
    figures = " ".join(x if x[-1] in ".!?" else x + "." for x in figures)
    return any(_holds(one, "%s %s" % x, parts) for x in ((text, figures), (figures, text)))


_NUMBERS = re.compile(  # `one` is a number too, save in `one of`, `the right one`
    r"\d|\b(?!one\b)%s\b|(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\bright )(?<!\bno )\bone\b(?! of\b)"
    % _NUMBER_WORD,
    re.I,
)


_PARTS = re.compile(  # `by a fifth`, `half of it`, `once`
    r"\b(?:(?!(?:%s)\b)(?:%s)|(?:fif|six|seven|eigh|nin|ten|hundred|thousand)ths?|fractions?)\b"
    % ("|".join(_NUMBER_WORDS), _COUNTS),
    re.I,
)


def text_has_number(text, year=0):
    """Whether a card or a key states a figure: any number in it is one."""
    s = _no_edition(text)
    s = _KNOWN_NAME.sub(" ", s)
    return text_has_figure(s, year) or any(rx.search(s) for rx in (_NUMBERS, _PARTS))


def _any_of(words):
    said = sorted(words, key=len, reverse=True)
    return "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in said)


_SIGN_OF = {w.strip(): sign for sign, words in _SIGN_BEFORE.items() for w in words}
_ONE_UNIT = "(?:%s)" % "|".join(
    re.escape(f).replace(r"1\.73m2", r"1\.73\s?m2") for f in sorted(_UNIT_OF, key=len, reverse=True)
)
_NO_WORDS = (  # words that say nothing of what the number counts
    _BESIDE["before"]
    | _BESIDE["after"]
    | {"then", "when", "while", "plus", "after", "before", "if", "not", "no", "than", "per", "each"}
    | {"every", "once", "twice"}
)
_FIGURE_SAID = re.compile(
    r"(?:(?<![\w])(?P<sign>(?i:%s))\s*)?"
    r"(?:(?<![\w.,/^])|(?<=[^\W\d_])(?=-))(?P<n>-?\d+(?:\.\d+)*(?:(?:\s+to\s+|\s?[-/]\s?)-?\d+(?:\.\d+)*)?)"
    r"(?:\s?-?(?P<unit>%s(?:(?:\s?/\s?|\s+per\s+)%s)*)(?![\w^]))?"
    r"(?:\s+(?P<often>(?i:%s|every\s+\d+(?:(?:\s+to\s+|-)\d+)?\s+(?:hour|day|week|month)s))\b)?"
    r"(?:\s+(?:(?P<more>(?i:%s))|(?P<less>(?i:%s)))\b)?"
    r"(?:\s+(?P<late>(?i:%s))\b)?"
    % (
        _any_of(_SIGN_OF),
        _ONE_UNIT,
        _ONE_UNIT,
        _any_of(_OFTEN_OF),
        _SIGN_AFTER["≥"],
        _SIGN_AFTER["≤"],
        _any_of(_OFTEN_OF),
    )
)


_TOKEN = re.compile(  # a figure, or a word: `covid-19` and `SGLT2` are one
    _FIGURE_SAID.pattern + r"|(?P<word>[^\W\d_]\w*(?:-\d\w*)?(?:['’]\w+)?)"
)


def _in_digits(text):
    s = re.sub(
        r"(?i)\b(%s)\b(?!\s+of\b)" % "|".join(_NUMBER_WORDS),
        lambda m: str(_NUMBER_WORDS.index(m.group(1).lower())),
        _one_spelling(text),
    )
    return re.sub(r"(\d),(?=\d{3}\b)", r"\1", s)


def _figure(m):
    """A match of _FIGURE_SAID as it is compared; a number no list knows keeps the word after it."""
    sign = _SIGN_OF.get(" ".join((m.group("sign") or "").lower().split()), "")
    after = "≥" if m.group("more") else "≤" if m.group("less") else ""
    unit = _unit(m.group("unit") or "") or (m.group("unit"), None)
    often = _often(m.group("often") or m.group("late") or "")
    n = re.sub(
        r"(?<=\d)\s*(-|/|\bto\b)\s*(?=-?\d)",
        lambda r: "/" if r.group(1) == "/" else " to ",
        m.group("n"),
    )
    word = None
    if not (unit[0] or often):
        word = re.match(r"\s?-?\s?([^\W\d_]+)", m.string[m.end() :])
    word = word.group(1).lower() if word else ""
    return (n, sign + after, unit[0], unit[1] or often, "" if word in _NO_WORDS else word)


def _says(text):
    """(the figures a text states, the people it names, the other words of the screen _LEFT), read by
    the same lists as a form."""
    s = _in_digits(text)
    figures = set(_signs_of_number(s))

    def take(m):
        figures.add(_figure(m))
        return " " + _MARK + " "

    rest = _KNOWN_NAME.sub(lambda m: m.group(0) if m.group(0)[0].islower() else " ", s)
    rest = _FIGURE_SAID.sub(take, rest)
    rest = rest.lower()
    people, other = set(), set()
    for m in _LEFT.finditer(rest):
        word = m.group(0)
        if re.fullmatch(_PEOPLE, word):
            if _ANY_PATIENT.fullmatch(word):
                word = ""  # `patients` alone names nobody; `patients with asthma` does
            limit = _WHO_AFTER.match(rest[m.end() :])
            more = (
                re.match(r"\W*\w+(?:\W+(?:an?|the|for))*\W*\w*", rest[m.end() :]) if limit else None
            )
            people.add(" ".join((word + (more.group(0) if more else "")).split()))
        else:
            other.add(" ".join(word.split()))
    return figures, people - {""}, other


def _says_as(statement, text, whole):
    """Whether `text` says no other figure, no other people and no other comparison, negation or time
    than `statement`; `whole`: and leaves out none of its people and other words."""
    theirs, mine = _says(statement), _says(text)
    if not mine[0] <= theirs[0]:
        return False
    if whole:
        return mine[1:] == theirs[1:]
    left_out = theirs[2] - mine[2]  # `after`, with its figure, but never `twice` or `daily`
    return (
        mine[1] <= theirs[1]
        and mine[2] <= theirs[2]
        and all(re.fullmatch(_NOT, w) for w in left_out)
    )


# ---- what a text brings that its claim's statement has not

_FREE_WORDS = (  # the only words a text may have that its claim's statement has not
    "a an the this that these those it its of in to for with at on as and or also then when who which "
    "is are was were be been has have had should must may can so patient patients person persons people "
    "dose text guideline guidelines guidance edition update recommendation answer correct"
)
_TURN_WORDS = "not no never without except unless neither nor non cannot than if but"
_HALT_WORDS = "avoid stop withhold discontinu contraindicat against off"
_FREE, _TURNS, _STOPS = (frozenset(w.split()) for w in (_FREE_WORDS, _TURN_WORDS, _HALT_WORDS))


def _base(word):
    """A word without its ending: `given`, `gives` and `give` are one."""
    word = re.sub(r"['’]s\Z", "", word.lower())
    word = re.sub(r"(?<=\w{3})(?:ing|ed|en|es|s)\Z", "", word)
    return re.sub(r"(?<=\w\w)e\Z|(?<=([^\W\d]))\1\Z", "", word)


def _words_said(text):
    """(the figures and words of a text in order, without those of _FREE; what it turns round: each
    negation with what follows it, `by` and `from` before a figure, the words that stop)."""
    all_ = []
    for m in _TOKEN.finditer(_in_digits(text)):
        word = m.group("word")
        all_.append(word.lower() if word else _figure(m))
    kept, turns = [], set()
    for i, w in enumerate(all_):
        after = next((x for x in all_[i + 1 :] if x not in _FREE), "")
        if w in _TURNS or (w in ("by", "from") and isinstance(after, tuple)):
            turns.add((w, after if isinstance(after, tuple) else _base(after)))
        if isinstance(w, tuple):
            kept.append(w)
        elif w not in _FREE:
            kept.append(_base(w))
            if kept[-1] in _STOPS or w.endswith(("n't", "n’t")):
                turns.add(kept[-1])
    return kept, turns


def _loose(text):
    """How many times a text says how often with no number before it: `once daily in gout, twice in AF`."""
    rest = _FIGURE_SAID.sub(" ", _in_digits(text))
    often = r"(?:once|twice|thrice|daily|nightly|weekly|monthly|yearly)"
    return len(re.findall(r"(?i)\b%s(?:[\s-]+%s)*\b" % (often, often), rest))


# With one figure no other can take its place, but two drugs or two verbs can change partners: `stop A
# and start B when K is above 5.5`, turned round, has the same words. So the words keep their order,
# save that a clause may move whole to the other end, or be left out whole. A clause opens at one of
# these words and runs to the next one or to a comma. What _BREAKS (`and`, a semicolon) begins may have
# an owner of its own: `A for stroke and B for bleeding` never gives `A for bleeding`. So no clause is
# left out or moved across a join, and a text that goes on over one says it.
_OPEN_WORDS = (
    "in for if when with to at on among during while after before until unless by via under"
)
_OPENS = frozenset(_OPEN_WORDS.split())
_BREAKS = re.compile(
    r"(?i)\b(?:and|or|then|also|plus|whereas|versus|vs|followed|instead)\b|[;&+/–—]|\.(?!\d)|\s-\s"
)


def _clauses(text):
    """[(a word of _words_said, whether one of _OPENS opens a clause at it, whether a clause can end
    before it, whether one of _BREAKS stands before it)]."""
    s, out = _in_digits(text), []
    s = re.sub(  # `a score of-2`
        r"\b[^\W\d_]+(?=-\d)", lambda m: m.group(0) + " " * (m.group(0).lower() in _FREE), s
    )
    opens, ends, joined, at = False, True, False, 0
    for m in _TOKEN.finditer(s):
        ends = ends or bool(re.search(r"[,;:.()](?!\d)", s[at : m.start()]))
        joined = joined or bool(_BREAKS.search(s[at : m.start()] + " " + (m.group("word") or "")))
        at, word = m.end(), (m.group("word") or "").lower()
        opens = opens or word in _OPENS
        if word in _FREE:
            continue
        out.append(
            (_base(word) if word else _figure(m), opens, ends or opens, joined and bool(out))
        )
        opens = ends = joined = False
    return out


def _is_people(word):
    return isinstance(word, str) and bool(re.match(_PEOPLE, word))


def _after_clause(whole, at):
    """Where the words go on when the clause at `at` is left out whole; None: it may not be."""
    if not whole[at][1]:
        return None  # only a clause that one of _OPENS opens
    end = next((i for i in range(at + 1, len(whole)) if whole[i][2] or whole[i][3]), len(whole))
    return None if end < len(whole) and whole[end][3] else end


def _runs(part, whole):
    """{(start, end)} of `whole` where the words of `part` stand in their order, with nothing between
    them but clauses left out whole."""
    found = {(i, i) for i in range(len(whole))}
    for n, w in enumerate(part):
        after = set()
        for start, at in found:
            while at is not None and at < len(whole):
                if whole[at][0] == w[0] and (not n or w[3] or not whole[at][3]):
                    after.add((start, at + 1))
                at = _after_clause(whole, at) if n else None
        found = after
    return {  # where a clause was left out, the last one is said whole: `A, in stroke B`
        (start, end) for start, end in found if end - start == len(part) or _can_end(whole, end)
    }


def _can_end(whole, at):
    return at == len(whole) or whole[at][2] or whole[at][3]


def _beside(whole, end, later):
    """Whether nothing but clauses that may be left out stands between `end` and `later`."""
    while end is not None and end < later:
        end = _after_clause(whole, end)
    return end == later and not whole[later][3]


def _in_order(statement, text):
    """Whether `text` keeps the order of the words of `statement`, but for one clause moved whole."""
    theirs, mine = _clauses(statement), _clauses(text)
    if not mine or _runs(mine, theirs):
        return True
    # `give adults widgetol`: the only people a statement names may stand anywhere, but where it has a
    # join only in front of all that stood before them: `stop A and start B in adults`
    who = [i for i, w in enumerate(theirs) if _is_people(w[0])]
    if len(who) == 1 and theirs[who[0]][1] and [_is_people(w[0]) for w in mine].count(True) == 1:
        at, joined = who[0], any(w[3] for w in theirs)
        rest = [
            w if i != at + 1 else (w[0], w[1], True, w[3]) for i, w in enumerate(theirs) if i != at
        ]
        front = _is_people(mine[0][0]) and not any(w[3] for w in theirs[at:])
        for first, end in _runs([w for w in mine if not _is_people(w[0])], rest):
            if not joined or (front and first <= at <= end):
                return True
    ends = {i for i, w in enumerate(theirs) if w[2]} | {len(theirs)}

    def opened(i):  # the same clause in the text: opened too, or by the people it is for
        return mine[i][1] or _is_people(mine[i][0])

    for cut in range(1, len(mine)):
        for later, last in _runs(mine[:cut], theirs):
            if later not in ends or not _can_end(theirs, last):
                continue
            for first, end in _runs(mine[cut:], theirs):
                if _beside(theirs, end, later) and (
                    (theirs[later][1] and opened(0))
                    or (theirs[first][1] and opened(cut) and end in ends)
                ):
                    return True
    return False


def _brings(statement, text, parts=()):
    """Whether `text` has a word that `statement` has not, turns round what it does not (or leaves out a
    turn of it), or puts its words in another order: no unbroken part of one that states several figures,
    and of any other not _in_order (each of `parts`, when the text is more than one)."""
    (theirs, turned), (mine, turns) = _words_said(statement), _words_said(text)
    if turned != turns or not {w for w in mine if isinstance(w, str)} <= set(theirs):
        return True
    if sum(isinstance(w, tuple) for w in theirs) + _loose(statement) < 2:
        return not all(_in_order(statement, p) for p in parts or [text])
    return not any(theirs[i : i + len(mine)] == mine for i in range(len(theirs)))


# ---- a sentence of a card's context that states no figure

_SENTENCE_ONLY = re.compile(  # `Once stable, ...` and `third-line` count nothing
    r"\A\W*once\b(?!\s+(?:only|every|each|an?|per|\w+ly)\b)|\bthird[- ](?:line|generation)\b", re.I
)
_AMOUNT = r"(?:dos(?:e|es|age|ing)|limit|threshold|cut-?off|target|ceiling)s?"
_MORE_LESS = (
    "higher|lower|larger|smaller|greater|bigger|increased|reduced|adjusted|raised|lowered|cut"
)
_OTHER_AMOUNT = re.compile(  # `a lower dose`, `reduce the dose`, `the dose is higher`
    r"\b(?:%s|maxim(?:um|al)|minim(?:um|al)|highest|lowest)\s+(?:[\w-]+\s+)?%s\b"
    r"|\b(?:increas|reduc|lower|rais|adjust|cut|titrat)\w*\s+(?:(?:the|this|that|its|each|your|daily"
    r"|total|starting|initial|maintenance)\s+){0,3}(?:(?!(?:at|in|with|by|on|for|of|and|or)\b)[\w-]+\s+){0,4}"
    r"%s\b(?!-)"
    r"|\b%s\s+(?:(?:in|for|with|of)\s+(?:[\w-]+\s+){1,3})?(?:is|are|be|(?:should|must|may|can|needs? to)"
    r"\s+be)\s+(?:\w+ly\s+)?(?:%s)\b" % (_MORE_LESS, _AMOUNT, _AMOUNT, _AMOUNT, _MORE_LESS),
    re.I,
)
_GIVE = (
    r"(?:giv(?:e|en|ing)|us(?:e|ed|ing)|start(?:ed|ing)?|tak(?:e|en|ing)|prescrib(?:e|ed|ing)"
    r"|offer(?:ed|ing)?|recommend(?:ed)?|administer(?:ed|ing)?)"
)
_HOW = r"(?!\s+(?:with|alone|instead|together|undiluted)\b)"  # how it is given, not whether
_NEVER = (  # `never give X`, `avoid X`; `X must not be given`, `X is contraindicated`: X is the group
    re.compile(
        r"\b(?:(?:not|never|no longer|cannot|\w+n['’]t)\s+(?:be\s+|to\s+)?%s|avoid(?:ing)?|withh[eo]ld(?:ing)?"
        r"|stop(?:ping)?|discontinu(?:e|ing))\b%s\s+(?P<x>[^,;:]*?)(?=\s+(?:in|for|to|if|when|during"
        r"|while|before|after|until|unless|on|at|because|as)\b|[,;:.!?]|\Z)" % (_GIVE, _HOW),
        re.I,
    ),
    re.compile(
        r"(?:\A|[,;:]|\b(?:and|but|so|because|that)\b)(?P<x>[^,;:]*?)\s+(?:(?:(?:is|are|was|were|should|must|may|can|do"
        r"|does|to|has|have)\s+)*(?:not|never|no longer)|cannot|\w+n['’]t)\s+(?:be\s+|been\s+)?%s\b%s"
        % (_GIVE, _HOW),
        re.I,
    ),
    re.compile(
        r"(?:\A|[,;:]|\b(?:and|but|so|because|that)\b)(?P<x>[^,;:]*?)\s+(?:is|are|should be|must be)\s+(?:\w+ly\s+)?"
        r"(?:contraindicated|avoided|stopped|withheld|discontinued)\b%s" % _HOW,
        re.I,
    ),
)
_IT_WORDS = "it this that these those them they drug drugs medicine treatment"
_JOIN_WORDS = (  # what may stand between `also` or `the same` and `in`
    "the a an dose dosage figure limit threshold target amount regimen rule advice this that it they is "
    "are be was apply applies applied hold holds true go goes given give used use works valid right fine "
    "good suitable safe recommended indicated effective can may should must and"
)
_ALSO_WORDS = "also same likewise similarly equally too"
_IT, _JOINS, _ALSO = (frozenset(w.split()) for w in (_IT_WORDS, _JOIN_WORDS, _ALSO_WORDS))


def _adds(statement, sentence):
    """Whether a context sentence without a figure turns its claim round: another dose in words, a
    negation of giving the claim's own drug, or patients of its own joined to the claim's by `also`,
    `the same`, `too`, `as well`, `likewise`. Words the statement has itself are none of these."""
    sentence, statement = _no_edition(sentence), _no_edition(statement)
    known, turned = _words_said(statement)
    known = {w for w in known if isinstance(w, str)}

    def amounts(text):  # `a lower dose` stands only where the statement speaks of a lower dose
        found = " ".join(m.group(0) for m in _OTHER_AMOUNT.finditer(text))
        return {_base(w) for w in re.findall(r"[\w-]+", found) if w.lower() not in _FREE}

    if not amounts(sentence) <= amounts(statement):
        return True
    if not turned or not _words_said(sentence)[1] <= turned:
        for rx in _NEVER:
            for m in rx.finditer(sentence):
                x = [w.lower() for w in re.findall(r"[^\W\d_][\w-]*", m.group("x") or "")]
                if {"with", "alone", "together", "undiluted"} & set(x):
                    continue  # how it is given, not whether
                named = {_base(w) for w in x if w not in _FREE and not re.fullmatch(_PEOPLE, w)}
                if not named or named & known or (len(x) < 3 and _IT & set(x)):
                    return True
    words = re.findall(r"[^\W\d_][\w-]*", re.sub(r"(?i)\bas well\b(?!\s+as\b)", "too", sentence))
    words = [w.lower() for w in words]

    def new(some):
        return any(w not in _FREE and w not in _ALSO and _base(w) not in known for w in some)

    for i, w in enumerate(words):
        if w not in _ALSO:
            continue
        j = i + 1
        while j < len(words) and (words[j] in _JOINS or _base(words[j]) in known):
            j += 1
        if j < len(words) and words[j] in ("in", "for", "to", "with", "among") and new(words[j:]):
            return True
        at = [k for k in range(max(i - 5, 0), i) if words[k] in ("in", "for", "to", "among")]
        if w != "same" and i == len(words) - 1 and at and new(words[at[0] : i]):
            return True
        if w != "same" and i == len(words) - 1 < 3 and words[0] not in _FREE and new(words):
            return True  # `Seniors as well.`
        if any(re.fullmatch(_PEOPLE, x) and new([x]) for x in words):
            return True
    return False


# ---------------------------------------------------------------- what a teaching sentence states (ADR 0051)
#
# mending.py narrows a sentence of the teaching, or takes it out, and says which wrong claim is its author's to
# mend. What it asks of the words of a text is here: its figures, and whether it limits a treatment.

_CLAUSE_ONCE = re.compile(  # `once stable`, `once the infection is controlled`: no number of times
    r"\bonce\b(?=\s+(?:stable\b|(?:[\w-]+\s+){1,5}(?:is|are|has|have|was|were)\b))", re.I
)
_SPANS = re.compile(  # a length of time, or a number above twenty in words
    r"\b(?:\w*(?:hour|day|night|week|month|year)s?|minutes?|seconds|decades?|%s)\b" % _TENS, re.I
)

_IS_GIVEN = re.compile(  # `2 g is given every 12 hours`: how often is the figure's
    r"\s+(?:is|are|was|were)\s+(?:given|taken|used)(?=\s+(?:every|once|twice|daily|weekly|\w+\s+times)\b)",
    re.I,
)


def text_figures(text):
    """[(figure, as it is written, the text before it, the text after it)]: each figure of a text whole, as two
    are compared, with its sign, its unit and how often; then its amounts and times in words, which are
    strings and have no text beside them. Not a number of a name (`HbA1c`)."""
    s = re.sub(r"\b[eE]\.g\.|\b[iI]\.e\.", " ", _KNOWN_NAME.sub(" ", _one_spelling(text)))
    s = _in_digits(_IS_GIVEN.sub("", _SENTENCE_ONLY.sub(" ", _CLAUSE_ONCE.sub(" ", s))))
    out = [(c, c, None, None) for c in _signs_of_number(s)]
    for m in _FIGURE_SAID.finditer(s):
        out.append((_figure(m), m.group(0).strip(), s[: m.start()], s[m.end() :]))
    rest = _FIGURE_SAID.sub(" ", s)  # without the `daily` that a figure has with it
    for rx in (_FIGURE_WORDS, _PARTS, _SPANS, _OTHER_AMOUNT):
        for m in rx.finditer(rest):
            said = " ".join(m.group(0).lower().split())
            often = _often(said)
            word = re.sub(r"\Ahal[fv]\w*", "half", _base(said))
            out.append((" ".join(map(str, often)) if often else word, said, None, None))
    return out


def text_doses(text):
    """The figures of a text that may be a dose, a limit or a time: with a unit, a sign (`above 4`) or how often, or
    an amount in words; not a count, a ratio or a share (`12 of 100`, `20%`)."""
    return [
        f
        for f, *_ in text_figures(text)
        if isinstance(f, str) or f[3] or ((f[1] or f[2]) and "%" not in f[2])
    ]


_FORBIDS = re.compile(
    r"\b(?:contra-?indicat\w*|avoid(?:s|ed|ing)?|withh[eo]ld\w*|discontinued?|unsafe|(?:is|are|be)\s+(?:\w+ly\s+)?stopped"
    r"|(?:must|should|shall)\s+(?:not|never)|not\s+(?:be\s+)?(?:recommended|advised)|(?:recommend|advis)\w*\s+against)\b",
    re.I,
)
_LESS = (
    r"(?:halv|reduc|lower|cut|decreas|doubl|increas|rais|adjust|titrat|taper|limit|stop|paus|delay)"
)
_LIMITS = re.compile(
    r"\b(?:cautio\w+|interacts?\s+with|reserved\s+for|max(?:imum|imal)?|do\s+not"
    r"|(?:need|get|take|give)s?\s+(?:half|less|fewer))\b"
    # `halve it`, `is halved`; `frost halves the dose`
    r"|(?:\A|[,;:]|\b(?:and|then|or|so|is|are|be|must|should)\b)\W*(?:\w+ly\s+)?%s(?:e|ed|t|ped)?\b"
    r"|\b%s\w*\s+(?:the|its|their)\s+(?:[\w-]+\s+)?dos(?:e|age)\b" % (_LESS, _LESS),
    re.I,
)
_ONLY_IF = re.compile(r"\b(?:only|unless|except\w*|until)\b", re.I)
_TREATS = re.compile(
    r"\b(?:%s|gives|uses|continu\w+|treat(?:s|ed|ing)?|allowed|suitable|safe)\b" % _GIVE, re.I
)


def text_forbids(text):
    """Whether what a checker says of a page speaks of a treatment not to be given: in his own prose, so not
    `the page does not give it`, which is no advice."""
    return bool(_FORBIDS.search(str(text or "")))


def text_treats(text):
    """Whether a text speaks of giving a treatment, or of not giving it."""
    return bool(_TREATS.search(str(text or ""))) or text_forbids(text)


def text_limits(text):
    """Whether a claim's statement limits a treatment: it advises against it, changes or caps an amount, or says
    only when. By closed lists of words, for who mends a wrong one (mending.on_a_dose): what they miss is
    shown to the examiner."""
    s = _no_edition(text)
    if text_forbids(s) or any(rx.search(s) for rx in (_LIMITS, _OTHER_AMOUNT) + _NEVER):
        return True
    capped = any(isinstance(f, tuple) and f[1] and (f[2] or f[3]) for f in text_doses(s))
    return capped or bool(_ONLY_IF.search(s) and _TREATS.search(s))
