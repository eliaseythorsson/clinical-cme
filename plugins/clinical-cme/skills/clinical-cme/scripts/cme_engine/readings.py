# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Whether a second reading of a dose, threshold or figure says what the claim says (issue #840)."""

import re

from .claims_format import (
    CLAIM_NEEDS_SIGNATURE,
    CLAIM_SPELLED_FIGURE,
    claim_figures,
    claim_needs_signature,
)

# ---------------------------------------------------------------- two readings of a figure (#840)
#
# A dose, a threshold or a figure under another kind (claim_needs_signature) goes on a card or
# decides an answer once two helpers have each read it from its source and agree on the number, its
# sign, its unit and who it applies to (ADR 0033, amended 2026-12-24). The first reading is the
# claim itself, as its writer read it. The second is not taken from the word `confirmed`: the
# checker writes down what it read on the page (figure_readings.md):
#
#   "reading": {"figures": [{"n": "5.5", "sign": ">", "unit": "mmol/L"}], "who": "adults with …"}
#
# and the engine compares the two. **It fails closed.** One parser (figures_in) reads the claim and
# the reading into figures: a number or a range with its minus sign, its comparison and its whole
# unit, and how often (`once daily` is `/day`, FREQUENCY: the one table of equivalents). They agree
# only when both hold the same figures in the same order, so that no two swap places. What the
# parser does not know makes the claim NOT COMPARABLE (NotRead), never equal: a word that turns or
# blurs a figure (`not`, `by`, `about`, `doubled`), a comparison away from its number, a sign or an
# abbreviation outside the tables. A unit outside the table must be the same word on both sides. A
# number the figures leave out must be one of `who`, or no figure by claims_format's screen (a
# year, a grade, a name). `who` names the same groups as the claim (WHO_GROUPS), negated or not, and
# the words of the claim that say who; and no word the claim lacks, since that is a limit it left out.
#
# Being refused too often is accepted: the claim is then taught, on no card and under no key. A reason
# is a word, never the figure: it is printed and logged. READING_DIFFERS are the two readings
# contradicting each other; `form` says that the claim cannot be compared.

READING_FIGURES_MAX = 20
READING_WHO_MAX = 300
READING_DIFFERS = ("number", "sign", "unit")


class NotRead(Exception):
    """A text holds something about a figure that the parser does not know."""


_MINUS = "-−–"
_DASH = "-–—−"
_NUMERAL = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])|\d+[.,]\d+|\d+|\.\d+)"
_NAME_RE = re.compile(r"[A-Za-z]+-?\d\w*")  # HbA1c, SGLT2, IL-6: a name, no figure
_QUANTITY_RE = re.compile(
    r"(?P<a>%s)(?:(?P<rel>\s*(?:\bto\b|[%s])\s*|/)(?P<b>[%s]?%s))?"
    % (_NUMERAL, _DASH, _MINUS, _NUMERAL)
)
_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_FRACTIONS = {"½": ".5", "¼": ".25", "¾": ".75", "⅛": ".125"}
_NUMBER_WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
)
_WORDS = dict(
    {w: str(n) for n, w in enumerate(_NUMBER_WORDS.split())},
    thirty="30",
    forty="40",
    fifty="50",
    sixty="60",
    seventy="70",
    eighty="80",
    ninety="90",
)
_WORD_RE = re.compile(r"\b(?:%s)\b" % "|".join(_WORDS), re.I)

# ---- how often: each replaced by a marker, ⟨times a unit of time⟩ or ⟨every n of it⟩

_TIME = {
    "min": "min mins minute minutes",
    "h": "h hr hrs hour hours",
    "d": "d day days",
    "night": "night nights",
    "wk": "wk wks week weeks",
    "mo": "month months",
    "y": "yr yrs year years",
}
_TIMES = {form: name for name, forms in _TIME.items() for form in forms.split()}
_T = r"(?P<t>%s)\b" % "|".join(sorted(_TIMES, key=len, reverse=True))
_LY = {
    "hourly": "h",
    "daily": "d",
    "nightly": "night",
    "weekly": "wk",
    "monthly": "mo",
    "yearly": "y",
    "annually": "y",
}
_LYS = r"(?P<ly>%s)\b" % "|".join(_LY)
_N = r"(?P<n>\d+)"
_EVERY = r"\b(?:every|each)\s+"
FREQUENCY = (  # (the wording, how many times: None for the number in it, whether an interval)
    (_EVERY + r"(?:other|second)\s+" + _T, 2, True),
    (r"\b(?:on\s+)?alternate\s+" + _T, 2, True),
    (_EVERY + _N + r"[\s-]+" + _T, None, True),
    (r"\b" + _N + r"[\s-]+(?P<ly>hourly)\b", None, True),
    (r"\b" + _N + r"\s+times\s+(?:(?:a|per|each|every)\s+" + _T + "|" + _LYS + ")", None, False),
    (r"\btwice\s+(?:(?:a|per|each|every)\s+" + _T + "|" + _LYS + ")", 2, False),
    (r"\bonce\s+(?:(?:a|an|per|each|every)\s+" + _T + "|" + _LYS + ")", 1, False),
    (_EVERY + _T, 1, False),
    (r"\s*/\s*" + _T, 1, False),
    (r"\bper\s+" + _T, 1, False),
    (r"(?<=[A-Za-z%])\s+an?\s+" + _T, 1, False),
    (r"\b" + _LYS, 1, False),
)
FREQUENCY = [(re.compile(rx, re.I), n, every) for rx, n, every in FREQUENCY]
_MARK_RE = re.compile(r"⟨[^⟩]*⟩")

# ---- units

_UNIT_FORMS = (
    ("ug", "mcg µg μg ug microgram micrograms"),
    ("mg", "mg MG milligram milligrams"),
    ("g", "g gram grams"),
    ("kg", "kg KG kilogram kilograms"),
    ("ng", "ng nanogram nanograms"),
    ("pg", "pg picogram picograms"),
    ("ml", "ml mL ML millilitre millilitres milliliter milliliters"),
    ("dl", "dl dL decilitre deciliter"),
    ("ul", "µl μl uL µL μL microlitre microlitres microliter microliters"),
    ("l", "l L litre litres liter liters"),
    ("mol", "mol"),
    ("mmol", "mmol millimole millimoles"),
    ("umol", "µmol μmol umol micromol micromole micromoles"),
    ("nmol", "nmol nanomole nanomoles"),
    ("pmol", "pmol"),
    ("meq", "mEq meq milliequivalent milliequivalents"),
    ("iu", "IU"),
    ("miu", "mIU"),
    ("unit", "U unit units"),
    ("munit", "mU"),
    ("mmhg", "mmHg"),
    ("kpa", "kPa"),
    ("cmh2o", "cmH2O"),
    ("mosm", "mOsm mosm"),
    ("kcal", "kcal"),
    ("bpm", "bpm"),
    ("cm", "cm"),
    ("mm", "mm"),
    ("m", "m"),
    ("m2", "m2 m²"),
    ("ml/min", "mLperMin"),
    ("ml/min/bsa", "mLperMinBSA"),
    ("celsius", "°C ℃"),
    ("fahrenheit", "°F"),
    ("%", "% percent"),
    ("s", "s sec secs second seconds"),
)
_BSA = re.compile(r"\s*/\s*1[.,]73\s*m\s?(?:²|\^?2)", re.I)  # `mL/min/1.73 m²`, one unit
_UNITS = dict(  # and, after a number, a length of time
    {form: name for name, forms in _UNIT_FORMS for form in forms.split()}, **_TIMES
)
_UNIT_WORD = r"(?:%|°[CF]\b|℃|per\s?cent\b|[A-Za-zµμ]+(?:[²³]|2O|2\b)?)"
_UNIT_RE = re.compile(r"[ \t]*(-(?=[a-z]))?(ᴇ\d+[ \t]*)?(%s)?" % _UNIT_WORD)
_PER_RE = re.compile(r"[ \t]*(?:/[ \t]*|per[ \t]+)(%s|\S+)" % _UNIT_WORD)
# words that go on with the sentence after a number, so that it has no unit; any other word is one
_GOES_ON = (
    "or and to in for of if when on at is are was were the a an then as with who that which should "
    "must may can but while during until unless after before within every each has have needs "
    "from by not than per"
)
_NO_UNIT = frozenset(_GOES_ON.split())

# ---- comparisons

_SIGN_AFTER = (
    (
        ">=",
        r"\s*(?:(?:or|and)\s+(?:more|above|higher|over|greater|older|longer|upwards)\b|\+(?!\w))",
    ),
    ("<=", r"\s*(?:or|and)\s+(?:less|below|lower|under|fewer|younger|shorter)\b"),
)
_MORE = r"(?:more|greater|higher|longer|older|later|larger)"
_LESS = r"(?:less|lower|fewer|shorter|younger|earlier|smaller)"
_NOT = r"\b(?:no|not|never)\s+(?:be\s+|to\s+)?"
_SIGN_BEFORE = (  # the forms that turn a word round stand before the word
    (
        "<=",
        r"≤|<=|\bat\s+most\b|\bup\s+to\b|\b(?:a\s+)?max(?:imum|imal)?\b(?:\s+of\b)?|\bwithin\b|"
        + (_NOT + _MORE + r"\s+than\b|")
        + (_NOT + r"(?:above|over|exceed(?:ing)?)\b"),
    ),
    (
        ">=",
        r"≥|>=|\bat\s+least\b|\b(?:a\s+)?min(?:imum|imal)\b(?:\s+of\b)?|"
        + (_NOT + _LESS + r"\s+than\b|")
        + (_NOT + r"(?:below|under)\b"),
    ),
    (">", r">|\babove\b|\bover\b|\bexceed(?:s|ing|ed)?\b|\b" + _MORE + r"\s+than\b"),
    ("<", r"<|\bbelow\b|\bunder\b|\b" + _LESS + r"\s+than\b"),
)
_SIGN_AFTER = [(s, re.compile(p, re.I)) for s, p in _SIGN_AFTER]
_SIGN_BEFORE = [(s, re.compile(p, re.I)) for s, p in _SIGN_BEFORE]
_SIGN_GAP = re.compile(r"\s*(?:(?:a|an|the|of)\s+)*\Z", re.I)  # between a comparison and its number
# a comparison that no figure took up, near one
_COMPARES = re.compile(
    r"[<>≤≥=]|\b(?:above|below|over|under|exceed\w*|than|least|most|max(?:imum|imal)?|min(?:imum|imal)"
    r"|up\s+to|(?:or|and)\s+(?:more|less|higher|lower|greater|older|younger|longer|shorter|fewer|over"
    r"|upwards))\b",
    re.I,
)
# just before a figure these turn it round, blur it or make it a change
_TURNS = re.compile(
    r"\b(?:not|no|never|without|nor|neither|cannot|unless|except|n't|by|from|until|till|before|after"
    r"|about|around|approximately|approx|roughly|nearly|almost|between|minus|negative|plus|beyond"
    r"|starting|reach\w*|towards?|factor|less|more|times|equal\w*|fall\w*|fell|drop\w*|rise\w*|risen)\b",
    re.I,
)
# and these just after it: a comparison said loosely, a change, a time counted from something, and what
# a unit is of
_TURNS_AFTER = re.compile(
    r"\b(?:up(?!\s+to\s)|onwards?|upwards?|downwards?|before|after|ago"
    r"|(?:lower|higher|longer|shorter|more|less|earlier|later)(?!\s+than\s)|prior|apart|extra|further"
    r"|ideal|actual|lean|adjusted|predicted|elemental|equivalents?|base)\b",
    re.I,
)
# a figure in words that names no number the parser compares, and abbreviations of how often
_CHANGES = re.compile(
    r"\b(?:doubl\w+|halv\w+|half|tripl\w+|quadrupl\w+|thirds?|quarters?|\w*fold|twice|thrice"
    r"|once(?!\s+(?:the|a|an|it|they|he|she|this|these|their|his|her|there)\b)"
    r"|bd|bid|b\.i\.d|tds|tid|qid|qds|od|qd|qod|nocte|mane|fortnight\w*|couple|dozen|hundred|thousand"
    r"|weekends?|weekdays?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|mornings?|evenings?"
    r"|(?:as|if|when)\s+(?:needed|required|necessary)|prn"
    r"|million|at\s+night|at\s+bedtime|every|each|alternate)\b",
    re.I,
)
_NEAR = 45  # characters on either side of a figure in which a comparison must be taken up
_AFTER_WORDS = 3  # words after a figure in which _TURNS_AFTER counts
_TURN_WORDS = 4  # words before a figure, or its comparison, in which _TURNS counts


def _normal(text):
    """`text` with its powers of ten, fractions and spelled numbers in digits, and how often as
    markers."""
    s = " ".join(str(text or "").split())
    s = re.sub(r"(?<=\d)[·•](?=\d)", ".", s)
    s = re.sub(
        r"\bm[lL]\s*(?:/|per)\s*min(?:ute)?\b(%s)?" % _BSA.pattern,
        lambda m: "mLperMin" + ("BSA" if m.group(1) else ""),
        s,
    )
    s = re.sub(
        r"[ \t]*[×x*][ \t]*10[ \t]*(?:\^[ \t]*(\d+)|([⁰¹²³⁴⁵⁶⁷⁸⁹]+))",
        lambda m: " ᴇ%s " % (m.group(1) or m.group(2).translate(_SUPER)),
        s,
    )
    s = re.sub(r"(\d+)?([½¼¾⅛])", lambda m: "%s%s" % (m.group(1) or "0", _FRACTIONS[m.group(2)]), s)
    s = re.sub(r"\bhalf\s+an?\b(?=\s+[a-z])", "0.5", s, flags=re.I)
    s = _WORD_RE.sub(lambda m: _WORDS[m.group(0).lower()], s)
    for rx, times, every in FREQUENCY:

        def mark(m, times=times, every=every):
            got = m.groupdict()
            unit = _TIMES[got["t"].lower()] if got.get("t") else _LY[got["ly"].lower()]
            n = got.get("n") if times is None else times
            return " ⟨%s%s%s⟩" % ("every " if every else "", n, unit)

        s = rx.sub(mark, s)
    return s


def _value(num):
    """A number as compared; one that may be a thousand or a decimal (`1.000`) by its letters."""
    if re.match(r"[1-9]\d{0,2}\.\d{3}\Z", num):
        return num
    if re.match(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?\Z", num):
        num = num.replace(",", "")
    return float(num.replace(",", "."))


def _unit(s, at):
    """(the unit at `at`, where it ends): a tuple of names of the table, or `~word` for a word
    outside it, with each `per`."""
    m = _UNIT_RE.match(s, at)
    power, word = (m.group(2) or "").strip(), m.group(3)
    out = [power] if power else []
    end = m.end(2) if power else at
    if word:
        name = _UNITS.get(" ".join(word.split()).replace("per cent", "percent"))
        if name is None and word.lower() not in _NO_UNIT:
            name = "~" + (word.rstrip("s") or word)
        if name:
            out.append(name)
            end = m.end()
    while True:
        m = _PER_RE.match(s, end)
        if not m:
            break
        word = m.group(1)
        out.append("/" + (_UNITS.get(word) or "~" + word.rstrip(".,;:)")))
        end = m.start(1) + (len(word) if word in _UNITS else len(word.rstrip(".,;:)")))
    after = s[end : end + 2]
    if after and not re.match(r"[\s,;:)\]+⟨-]|\.(?![A-Za-z])", after):
        raise NotRead
    return tuple(out), end


def _comparison(gap, after):
    """(the comparison of a figure, how much of `after` it takes) from the text before it (`gap`,
    since the figure before) and after it."""
    before = None
    for rank, (sign, rx) in enumerate(_SIGN_BEFORE):
        for m in rx.finditer(gap):
            if before is None or (m.end(), -rank) > before[0]:
                before = (m.end(), -rank), sign, m.start()
    if before and not _SIGN_GAP.match(gap[before[0][0] :]):
        before = None  # not beside the number: _COMPARES finds it below
    rest = gap[: before[2]] if before else gap
    if _COMPARES.search(rest[-_NEAR:]):
        raise NotRead
    if _TURNS.search(" ".join(rest.split()[-_TURN_WORDS:])):
        raise NotRead
    for sign, rx in _SIGN_AFTER:
        m = rx.match(after)
        if m:
            if before:
                raise NotRead
            return sign, m.end()
    return (before[1] if before else ""), 0


def figures_in(text):
    """(the figures of `text` in order, the normalised text): each {"key": what is compared, "span",
    "sign", "unit", "words": the text it was read from}. Raises NotRead."""
    s = _normal(text)
    out, at, last = [], 0, 0
    while at < len(s):
        name = _NAME_RE.match(s, at) if not (at and re.match(r"\w", s[at - 1])) else None
        if name:
            word = name.group(0)
            named = re.match(r"[a-z]{4,}-\d+\Z", word)  # covid-19; not above-5
            if not re.search(r"[A-Z]", word) and (
                not named or _COMPARES.search(word) or _TURNS.search(word) or _CHANGES.search(word)
            ):
                raise NotRead  # x2, q8h
            at = name.end()
            continue
        mark = _MARK_RE.match(s, at)
        if mark:
            gap = s[last:at]
            near = " ".join(gap.split()[-2:])
            if _TURNS.search(near) or _COMPARES.search(near):
                raise NotRead
            out.append({"key": mark.group(0), "span": mark.span(), "sign": "", "unit": ("often",)})
            at = last = mark.end()
            continue
        m = _QUANTITY_RE.match(s, at)
        if not m:
            at += 1
            continue
        start, minus = at, ""
        head = s[last:at]
        dash = re.search(r"[%s]\s*\Z" % _DASH, head)
        if dash:
            if not re.search(r"(?:\A|[\s(<>≤≥=])[%s]\Z" % _MINUS, head):
                raise NotRead  # a dash that is no plain minus sign
            minus, start = "-", last + dash.start()
        gap = re.split(r"[;:]|\.\s", s[last:start])[-1]
        if gap.strip() and not re.search(r"[\w,(<>≤≥⟩%]\s*\Z", gap):
            raise NotRead  # ~5, ±5, ⩾5
        b = m.group("b")
        rel = (m.group("rel") or "").strip()
        values = (minus, _value(m.group("a")))
        if b:
            low = "-" if b[0] in _MINUS else ""
            values += ("/" if rel == "/" else "to", low, _value(b.lstrip(_MINUS)))
        if re.match(r":\d", s[m.end() :]):
            raise NotRead  # 1:1000
        unit, end = _unit(s, m.end())
        # `5 mg/kg/day or more`: how often stands between the figure and its comparison
        often = _MARK_RE.match(s[end:].lstrip())
        skip = len(s[end:]) - len(s[end:].lstrip()) + often.end() if often else 0
        sign, used = _comparison(gap, s[end + skip :])
        out.append({"key": (values, sign, unit), "span": (start, end), "sign": sign, "unit": unit})
        if skip:
            a = end + skip - often.end()
            out.append(
                {"key": often.group(0), "span": (a, end + skip), "sign": "", "unit": ("often",)}
            )
        elif used:
            out[-1]["span"] = (start, end + used)
        at = last = end + skip + used
        follows = re.split(r"[;:]|\.\s", s[last:])[0]
        if re.match(r"\s*(?:to|or|[-–—])\s*⟨", follows):
            raise NotRead  # 3 to 4 times a day
        turn = _TURNS_AFTER.search(follows)
        words = follows[: turn.start()] if turn else ""  # up to the next figure
        if turn and not re.search(r"[\d⟨]", words) and len(words.split()) < _AFTER_WORDS:
            raise NotRead
    if out and _COMPARES.search(s[last : last + _NEAR]):
        raise NotRead
    left = _MARK_RE.sub(" ", _blanked(s, out))
    if _CHANGES.search(left) or CLAIM_SPELLED_FIGURE.search(left):
        raise NotRead
    return out, s


def _blanked(s, figures):
    chars = list(s)
    for f in figures:
        a, b = f["span"]
        chars[a:b] = " " * (b - a)
    return "".join(chars)


def text_has_figure(text, year=0):
    """Whether `text` states a dose, a limit or another figure, or what the parser cannot tell from
    one: a number with a comparison or a unit of the table, how often, or claims_format's screen."""
    try:
        found, _ = figures_in(text)
    except NotRead:
        return True
    return claim_figures(text, year) > 0 or any(
        f["sign"] or any(not u.startswith("~") for u in f["unit"]) for f in found
    )


# ---- the reading

_N_RE = re.compile(
    r"[%s]?%s(?:(?:\s*(?:to|[%s])\s*|/)[%s]?%s)?\Z" % (_MINUS, _NUMERAL, _DASH, _MINUS, _NUMERAL)
)
_SIGNS_WRITTEN = ("", "=", ">", "<", "≥", "≤", ">=", "<=")


def _reading_figures(reading):
    """The figures of the reading's `figures`, in order; None when one is not in form."""
    figures, who = reading.get("figures"), reading.get("who")
    if not isinstance(figures, list) or len(figures) > READING_FIGURES_MAX:
        return None
    if not isinstance(who, str) or not re.search(r"\w", who) or len(who) > READING_WHO_MAX:
        return None
    out = []
    for f in figures:
        if not isinstance(f, dict):
            return None
        n, sign, unit = f.get("n"), f.get("sign") or "", f.get("unit") or ""
        n = str(n) if isinstance(n, (int, float)) and not isinstance(n, bool) else n
        if not isinstance(n, str) or not isinstance(sign, str) or not isinstance(unit, str):
            return None
        n, sign = _normal(n).strip(), sign.strip()
        if sign not in _SIGNS_WRITTEN or not (_N_RE.match(n) or (not n and not sign and unit)):
            return None
        try:
            got, s = figures_in(
                "%s %s %s" % (sign.replace("=", "") if sign == "=" else sign, n, unit)
            )
        except NotRead:
            return None
        if not got or re.search(r"\w", _blanked(s, got)) or (n and isinstance(got[0]["key"], str)):
            return None  # a word of the unit that is not read: `mg IV`
        out += got
    return out


def reading_text(reading):
    """A reading as the examiner is shown it, in one line."""
    figures = [f for f in reading.get("figures") or [] if isinstance(f, dict)]
    said = ["%s %s %s" % (f.get("sign") or "", f.get("n"), f.get("unit") or "") for f in figures]
    return " ".join(("%s (%s)" % (", ".join(said) or "no figure", reading.get("who"))).split())


# ---- who it applies to

WHO_GROUPS = {  # the groups whose dose is another's danger
    "adults": r"adults?\b",
    "children": r"child|p(?:a)?ediatric|infant|neonat|newborn|bab(?:y|ies)\b",
    "adolescents": r"adolescen|teenage",
    "older": r"elderly|older\s+(?:people|patients|adults)|frail",
    "pregnant": r"pregnan",
    "breastfeeding": r"breast-?\s?feed|lactat",
    "dialysis": r"dialysis\b|ha?emodialysis\b|ha?emofiltration",
    "kidney": r"renal|kidney|nephr",
    "liver": r"hepatic|liver|cirrho",
    "women": r"wom[ae]n\b|females?\b",
    "men": r"m[ae]n\b|males?\b",
}
WHO_GROUPS = {k: re.compile(r"\b(?:%s)" % p, re.I) for k, p in WHO_GROUPS.items()}
_NEGATES = re.compile(
    r"\b(?:non|not|no|without|never|nor|neither|except|excluding|unless|besides|other\s+than|outside)\b",
    re.I,
)
# a negated instruction, not a negated patient
_NOT_TO_DO = re.compile(
    r"\b(?:do|does|should|must|may|can|is|are)\s+not\s+(?:be\s+)?(?:given?|used?|start(?:ed)?"
    r"|stop(?:ped)?|offer(?:ed)?|prescribed?|recommended|exceed(?:ed)?)\b"
    r"|\bnever\s+(?:give|use|start|stop|exceed)\b",
    re.I,
)
_NOBODY = (  # words of `who` that say nobody in particular
    "people person persons patient patients anyone everyone those them who with on in the a an and or "
    "of to for is are being has have having their any all that whose aged age taking given receiving "
    "treated having be not non no without never nor neither except excluding unless besides other than "
    "outside from at by as it its years year old"
)
_PLAIN = frozenset(_NOBODY.split())
_WHO_NEXT = re.compile(
    r"\b(?:in|with|without|during|on|who|among|for|to)\s+"
    r"(?:(?:a|an|the|any|all|have|has|are|is)\s+)*"
    r"(?!(?:less|more|least|most|up|each|every)\b)([A-Za-z][\w-]*)",
    re.I,
)
_NEGATED_IN = 4  # words after a negation that it reaches


def _stem(word):
    word = word.lower()
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _said(text):
    """{stem of each word: whether each place it stands at is negated}, and the same of each group."""
    s = _NOT_TO_DO.sub(" ", text).replace("non-", "non ")
    words = [(m.group(0), m.start()) for m in re.finditer(r"[^\W\d_][\w-]*", s)]
    out, reach = {}, 0
    negated = {}
    for i, (w, at) in enumerate(words):
        if _NEGATES.match(w) or (w.lower() == "other" and s[at:].lower().startswith("other than")):
            reach = _NEGATED_IN + 1
        elif at and re.search(r"[,;:.]\s*\Z", s[words[i - 1][1] + len(words[i - 1][0]) : at]):
            reach = 0
        negated[at] = reach > 0
        reach -= 1
        if w.lower() not in _PLAIN:
            out.setdefault(_stem(w), set()).add(negated[at])
    groups = {}
    for k, rx in WHO_GROUPS.items():
        for m in rx.finditer(s):
            groups.setdefault(k, set()).add(negated.get(m.start(), True))
    if set(groups) & {"pregnant", "breastfeeding"}:
        groups.pop("women", None)
    return out, groups


def _same_people(statement, who):
    """Whether `who` names the people the claim names: the same groups, each negated or not alike; no
    word that the claim lacks or negates otherwise; and each word that follows `in`, `with`, `without`,
    `during` and the like in the claim, unless it names no one."""
    said, groups = _said(statement)
    mine, my_groups = _said(who)
    if not mine or groups != my_groups:
        return False
    in_groups = {w for w in mine if any(rx.match(w) for rx in WHO_GROUPS.values())}
    if any(said.get(w) != at for w, at in mine.items() if w not in in_groups):
        return False
    must = {_stem(m.group(1)) for m in _WHO_NEXT.finditer(_NOT_TO_DO.sub(" ", _normal(statement)))}
    must = {w for w in must if w in said and not any(rx.match(w) for rx in WHO_GROUPS.values())}
    return must <= set(mine)


# ---- the comparison


def _differs(theirs, mine):
    """The word for two figures that contradict each other, or None when they do not plainly."""
    if isinstance(theirs, str) or isinstance(mine, str):
        return None
    (v1, s1, u1), (v2, s2, u2) = theirs, mine
    if u1 == u2 and v1 != v2:
        return "number"
    if v1 == v2 and u1 == u2 and s1 and s2 and s1 != s2:
        return "sign"
    known = all(not x.lstrip("/").startswith("~") for x in u1 + u2)
    return "unit" if v1 == v2 and u1 and u2 and u1 != u2 and known else None


def reading_problem(claim, reading):
    """Why `reading` (a checker's, the comment above) is not a second reading that agrees with
    `claim`: `reading` (none written), `form` (it is not in form, or the two cannot be compared or
    do not say the same), `number`, `sign`, `unit` (they contradict each other) or `who`; None when the two agree,
    and for a claim that needs no second reading."""
    if not claim_needs_signature(claim):
        return None
    if not isinstance(reading, dict) or not reading:
        return "reading"
    theirs = _reading_figures(reading)
    if theirs is None:
        return "form"
    statement = str(claim.get("statement") or "")
    try:
        stated, s = figures_in(statement)
    except NotRead:
        return "form"
    try:
        of_who = [f["key"] for f in figures_in(reading["who"])[0]]
    except NotRead:
        return "who"
    # the reading's figures, in the claim's order; what the claim states beside them
    left, at = [], 0
    for f in stated:
        if at < len(theirs) and theirs[at]["key"] == f["key"]:
            at += 1
        else:
            left.append(f)
    if at < len(theirs):
        if len(theirs) == len(stated):
            pairs = [(a["key"], b["key"]) for a, b in zip(theirs, stated)]
            return next((w for w in (_differs(a, b) for a, b in pairs if a != b) if w), "form")
        return "form"
    if any(k not in [f["key"] for f in stated] for k in of_who):
        return "who"
    rest = [f for f in left if f["key"] not in of_who]
    if any(f["sign"] or any(not u.startswith("~") for u in f["unit"]) for f in rest):
        return "form"
    if rest and _states_more(claim, s, [f for f in stated if f not in rest]):
        return "form"
    return None if _same_people(statement, reading["who"]) else "who"


def _states_more(claim, s, matched):
    """Whether what the reading left out holds a figure by claims_format's screen: a name, the
    source's year and a label are none."""
    s = _MARK_RE.sub(" ", _blanked(s, matched))
    if claim.get("kind") in CLAIM_NEEDS_SIGNATURE:
        s = re.sub(r"%|\bper ?cent\b", " units ", s)
    source = claim.get("source")
    year = source.get("year") if isinstance(source, dict) else None
    known = isinstance(year, int) and not isinstance(year, bool)
    return claim_figures(s, year if known else 0) > 0
