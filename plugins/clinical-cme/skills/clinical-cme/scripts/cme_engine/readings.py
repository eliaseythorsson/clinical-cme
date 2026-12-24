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
# checker writes down what it read on the page (claims_check.md):
#
#   "reading": {"figures": [{"n": "5.5", "sign": ">", "unit": "mmol/L"}], "who": "adults with …"}
#
# and the engine compares the two. Every figure of the claim must be in the reading, and every
# figure of the reading in the claim, with the same sign (≥ is not >) and the same unit (mg is not
# mg/kg); a figure of `who` counts as one of the reading's. Of who it applies to, the engine sees
# only that it is given and that both name the same groups of WHO_GROUPS: the rest is the checker's
# word. The comparison reads by form, so it errs one way: what it cannot match is not agreed.
# A reason is a word, never the figure: it is printed and logged.

READING_FIGURES_MAX = 20
READING_WHO_MAX = 300
READING_DIFFERS = ("number", "sign", "unit")  # the two readings contradict each other

_NUMBER = r"\d{1,3}(?:[,\u202f\u00a0 ]\d{3})+(?![\d])(?:\.\d+)?|\d+(?:[.,]\d+)?"
_NUMBER_RE = re.compile(r"(?<![\w.,])(?:%s)|(?<=[A-Za-z(])(?:%s)" % (_NUMBER, _NUMBER))
_FRACTIONS = {"½": ".5", "¼": ".25", "¾": ".75", "⅓": ".333", "⅔": ".667", "⅛": ".125"}
_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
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
    once="1",
    twice="2",
    thrice="3",
    half="0.5",
    quarter="0.25",
)
_WORD_RE = re.compile(r"\b(?:%s)\b" % "|".join(_WORDS), re.I)

_UNIT_FORMS = (
    ("ug", "mcg µg μg ug microgram micrograms"),
    ("mg", "mg milligram milligrams"),
    ("g", "g gram grams"),
    ("kg", "kg kilogram kilograms"),
    ("ng", "ng nanogram nanograms"),
    ("pg", "pg picogram picograms"),
    ("ml", "ml millilitre millilitres milliliter milliliters"),
    ("dl", "dl decilitre deciliter"),
    ("ul", "µl μl ul microlitre microlitres microliter microliters"),
    ("l", "l litre litres liter liters"),
    ("mmol", "mmol millimole millimoles"),
    ("umol", "µmol μmol umol micromole micromoles"),
    ("nmol", "nmol nanomole nanomoles"),
    ("meq", "meq milliequivalent milliequivalents"),
    ("iu", "iu"),
    ("unit", "u unit units"),
    ("mmhg", "mmhg"),
    ("bpm", "bpm"),
    ("cm", "cm"),
    ("mm", "mm"),
    ("m", "m"),
    ("m2", "m2 m²"),
    ("%", "% percent"),
    ("s", "s sec secs second seconds"),
    ("min", "min mins minute minutes"),
    ("h", "h hr hrs hour hours hourly"),
    ("d", "d day days daily"),
    ("wk", "wk wks week weeks weekly"),
    ("mo", "mo month months monthly"),
    ("y", "y yr yrs year years yearly annually"),
)
_UNITS = {form: name for name, forms in _UNIT_FORMS for form in forms.split()}
_UNIT_TOKEN = re.compile(r"[ \t]*(?:/|\bper\b|\ba\b|\ban\b)?[ \t]*(ᴇ\d+|%|[A-Za-zµμ]+[²2]?)")
_RANGE = re.compile(r"[ \t]*(?:to|and|or|[-–—/])[ \t]*$", re.I)

# tried in this order; the forms that turn a word round come before the word
_SIGN_AFTER = (
    (">=", r"(?:or|and)\s+(?:more|above|higher|over|greater|older|longer|upwards)\b|\+"),
    ("<=", r"(?:or|and)\s+(?:less|below|lower|under|fewer|younger|shorter)\b"),
)
_SIGN_BEFORE = (
    (
        "<=",
        r"≤|<=|=<|\bat most\b|\bup to\b|\bmax(?:imum|imal)?\b|\bwithin\b"
        r"|\b(?:no|not|never)\s+(?:be\s+)?(?:more|greater|higher|longer|older|later)\s+than\b"
        r"|\b(?:not|never)\s+(?:to\s+|be\s+)?(?:above|over|exceed(?:ing)?)\b",
    ),
    (
        ">=",
        r"≥|>=|=>|\bat least\b|\bmin(?:imum|imal)?\b"
        r"|\b(?:no|not|never)\s+(?:be\s+)?(?:less|lower|fewer|shorter|younger|earlier)\s+than\b"
        r"|\b(?:not|never)\s+(?:be\s+)?(?:below|under)\b",
    ),
    (
        ">",
        r">|\babove\b|\bover\b|\bexceed(?:s|ing|ed)?\b|\bbeyond\b"
        r"|\b(?:more|greater|higher|longer|older|later|larger)\s+than\b",
    ),
    (
        "<",
        r"<|\bbelow\b|\bunder\b|\b(?:less|lower|fewer|shorter|younger|earlier|smaller)\s+than\b",
    ),
)
_SIGN_AFTER = [(s, re.compile(r"\s*(?:%s)" % p, re.I)) for s, p in _SIGN_AFTER]
_SIGN_BEFORE = [(s, re.compile(p, re.I)) for s, p in _SIGN_BEFORE]

# the groups whose dose is another's danger: named by one reading and not by the other, the two do
# not agree on who it applies to
WHO_GROUPS = {
    "not pregnant": r"\b(?:non-?\s?|not\s+|except\s+(?:in\s+)?|excluding\s+)pregnan",
    "pregnant": r"\bpregnan",
    "breastfeeding": r"\bbreast-?\s?feed|\blactat",
    "children": r"\bchild|\bp(?:a)?ediatric|\binfant|\bneonat|\bnewborn|\bbab(?:y|ies)\b",
    "dialysis": r"\bdialysis\b|\bha?emodialysis\b",
    "women": r"\bwom[ae]n\b|\bfemales?\b",
    "men": r"\bm[ae]n\b|\bmales?\b",
}
WHO_GROUPS = {k: re.compile(p, re.I) for k, p in WHO_GROUPS.items()}


def _in_digits(text):
    """`text` with its fractions, powers of ten and spelled numbers in digits."""
    s = str(text or "")
    s = re.sub(
        r"[ \t]*[×x*][ \t]*10[ \t]*(?:\^[ \t]*(\d+)|([⁰¹²³⁴⁵⁶⁷⁸⁹]+))",
        lambda m: " ᴇ%s" % (m.group(1) or m.group(2).translate(_SUPER)),
        s,
    )
    s = re.sub(
        r"(\d+)?([½¼¾⅓⅔⅛])",
        lambda m: "%s%s" % (m.group(1) or "0", _FRACTIONS[m.group(2)]),
        s,
    )
    return _WORD_RE.sub(lambda m: _WORDS[m.group(0).lower()], s)


def _value(num):
    if re.match(r"\d{1,3}(?:[,\u202f\u00a0 ]\d{3})+(?:\.\d+)?\Z", num):
        num = re.sub(r"[,\u202f\u00a0 ]", "", num)
    return float(num.replace(",", "."))


def _unit(text):
    """The unit `text` opens with, as a tuple (`mg/kg per day`: mg, kg, d); () for none."""
    out, at = [], 0
    while len(out) < 5:
        m = _UNIT_TOKEN.match(text, at)
        if not m:
            break
        word = m.group(1)
        got = "M" if word == "M" else _UNITS.get(word.lower())
        got = word if re.match(r"ᴇ\d+\Z", word) else got
        if got is None:
            break
        out.append(got)
        at = m.end()
    return tuple(out), at


def _sign(before, after):
    for sign, rx in _SIGN_AFTER:
        if rx.match(after):
            return sign
    best = None  # the word nearest the number; at one place, the form that turns it round
    for rank, (sign, rx) in enumerate(_SIGN_BEFORE):
        for m in rx.finditer(before):
            if best is None or (m.end(), -rank) > best[0]:
                best = (m.end(), -rank), sign
    return best[1] if best else ""


def reading_numbers(text):
    """The numbers in `text` (as _in_digits gives it), each {"v", "sign", "unit", "span", "end"}
    (where its unit ends). A number that a range joins to the next (`5 to 10 mg`, `140/90 mmHg`)
    takes the next one's unit."""
    found = [m for m in _NUMBER_RE.finditer(text)]
    out = []
    for i, m in enumerate(found):
        start = found[i - 1].end() if i else 0
        unit, used = _unit(text[m.end() :])
        out.append(
            {
                "v": _value(m.group(0)),
                "sign": _sign(
                    re.split(r"[;:]", text[max(start, m.start() - 60) : m.start()])[-1],
                    text[m.end() + used : m.end() + used + 20],
                ),
                "unit": unit,
                "span": m.span(),
                "end": m.end() + used,
            }
        )
    for i in range(len(out) - 2, -1, -1):
        between = text[found[i].end() : found[i + 1].start()]
        if not out[i]["unit"] and _RANGE.match(between):
            out[i]["unit"] = out[i + 1]["unit"]
    return out


def _reading_entries(reading):
    """The reading's figures, those of `who` too; None when it is not in form."""
    figures, who = reading.get("figures"), reading.get("who")
    if not isinstance(figures, list) or len(figures) > READING_FIGURES_MAX:
        return None
    if not isinstance(who, str) or not re.search(r"\w", who) or len(who) > READING_WHO_MAX:
        return None
    out = []
    for f in figures:
        if not isinstance(f, dict) or not isinstance(f.get("n"), (str, int, float)):
            return None
        sign, unit = f.get("sign") or "", f.get("unit") or ""
        if isinstance(f["n"], bool) or not isinstance(sign, str) or not isinstance(unit, str):
            return None
        got = reading_numbers(_in_digits("%s %s %s" % (sign, f["n"], unit)))
        if not got:
            return None
        if not got[0]["unit"] and re.search(r"[A-Za-z]{2}", unit):  # `tablets`: read as a word
            got[0]["word"] = re.search(r"[A-Za-z]{2,}", unit).group(0).lower().rstrip("s")
        out += got
    return out + [dict(x, who=True) for x in reading_numbers(_in_digits(who))]


def reading_text(reading):
    """A reading as the examiner is shown it, in one line."""
    figures = [f for f in reading.get("figures") or [] if isinstance(f, dict)]
    said = ["%s %s %s" % (f.get("sign") or "", f.get("n"), f.get("unit") or "") for f in figures]
    return " ".join(("%s (%s)" % (", ".join(said) or "no figure", reading.get("who"))).split())


def _figures_left(claim, text, matched):
    """Whether the claim states a figure that no figure of the reading matched. A share counts in a
    dose or a threshold (`below 40%`), a name, an edition's year and a label never."""
    s = list(text)
    for a, b in matched:
        s[a:b] = " " * (b - a)
    s = "".join(s)
    s = CLAIM_SPELLED_FIGURE.sub(" ; ", s)
    if claim.get("kind") in CLAIM_NEEDS_SIGNATURE:
        s = re.sub(r"%|\bper ?cent\b", " units ", s)
    source = claim.get("source")
    year = source.get("year") if isinstance(source, dict) else None
    known = isinstance(year, int) and not isinstance(year, bool)
    return claim_figures(s, year if known else 0) > 0


def reading_problem(claim, reading):
    """Why `reading` (a checker's, the comment above) is not a second reading that agrees with
    `claim`: `reading` (none, or not in form), `number`, `sign`, `unit` or `who`; None when the two
    agree, and for a claim that needs no second reading."""
    if not claim_needs_signature(claim):
        return None
    entries = _reading_entries(reading) if isinstance(reading, dict) else None
    if entries is None:
        return "reading"
    text = _in_digits(claim.get("statement"))
    stated = reading_numbers(text)
    matched, worst = set(), None
    for e in entries:
        same = [x for x in stated if abs(x["v"] - e["v"]) < 1e-9]
        if not same:
            return "who" if e.get("who") else "number"
        agree = [x for x in same if x["unit"] == e["unit"]]
        if e.get("word") and not re.search(r"\b%s" % re.escape(e["word"]), text, re.I):
            agree = []
        if not agree:
            worst = worst or "unit"
            continue
        agree = [x for x in agree if x["sign"] == e["sign"]]
        if not agree:
            worst = worst or "sign"
            continue
        matched.update((x["span"][0], x["end"]) for x in agree)
    if worst:
        return worst
    if _figures_left(claim, text, matched):
        return "number"
    spelled = CLAIM_SPELLED_FIGURE.finditer(str(claim.get("statement") or ""))
    values = {e["v"] for e in entries}
    for m in spelled:  # `twice daily`, `half a tablet`: its number too, when it names one
        if any(x["v"] not in values for x in reading_numbers(_in_digits(m.group(0)))):
            return "number"

    def groups(s):
        got = {k for k, rx in WHO_GROUPS.items() if rx.search(s)}
        if "not pregnant" in got:
            got.discard("pregnant")
        if got & {"pregnant", "breastfeeding"}:
            got.discard("women")
        return got

    if groups(str(claim.get("statement") or "")) != groups(reading["who"]):
        return "who"
    return None
