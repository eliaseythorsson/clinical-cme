# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Lines that cannot be right, marked by script: guidelines are misprinted too, and a reader who
mends a misprint in silence teaches a figure that nobody printed.

A line gets ` [CHECK: why]` at its end when it counts blood cells per mL, gives a concentration per
day that is no rate of change, or prints a percentage that does not fit the counts beside it. The
mark says "look": at the picture, and in the rest of the guideline. No claim is written from a
marked line unless another place gives the figure; `Checker.claim` refuses one whose figure stands
nowhere else (`only_marked`). Nothing here corrects a figure."""

import re

MARK = " [CHECK: "

_CELLS = re.compile(
    r"\b(?:platelets?|thrombocytes?|neutrophils?|leu[ck]ocytes?|white (?:blood )?cells?|WBC|ANC"
    r"|lymphocytes?|CD4|eosinophils?|PMNs?|cell counts?)\b",
    re.I,
)
_PER_ML = re.compile(
    r"\d\s*(?:(?:cells?|PMNs?|neutrophils?|leu[ck]ocytes?|platelets?)\s*)?(?:/|per )\s?m[lL]\b"
    r"(?!\s*(?:of |red |RBC|blood))"
)
_MILLIONS = re.compile(r"10\s?(?:\^|\*\*)?\s?[6⁶]\b|10⁶|million", re.I)
_PER_DAY = re.compile(
    r"\d\s*(?:mg|[µμ]g|mcg|ng|g|mmol|[µμ]mol|mEq|units?|IU)\s?(?:/|per )\s?[dmµμ]?L\s*"
    r"(?:(?:/|per |a |every )\s*(?:day|d|24 ?h(?:ours)?)\b"
    r"|daily\b(?! (?:dos|monitor|measur|check|level|trough)))",
    re.I,
)
# a sodium may rise so many mmol/L a day; a drug is not given so
_CHANGE = re.compile(
    r"correct|ris(?:e|ing)|increas|fall|decreas|drop|reduc|lower|rais|chang|rate|exceed|declin",
    re.I,
)
_FIGURE = r"(\d[\d ,]*?)"
_PLAIN = r"(\d{1,3}(?:[.·]\d+)?)"
_SHARE = _PLAIN + r"\s?%"
_COUNTS = (
    # 39/1889 (2.1%), 39 of 1889 = 2.1%
    re.compile(
        r"(?<![\d.,/])" + _FIGURE + r"\s?(?:/|of|out of)\s?" + _FIGURE + r"\s?[(\[=]\s*" + _SHARE
    ),
    # 2.1% (39/1889)
    re.compile(_SHARE + r"\s?[(\[]\s?" + _FIGURE + r"\s?(?:/|of)\s?" + _FIGURE + r"\s?[)\]]"),
    # group (N = 258) = 28 (10.9): only a column whose N the row repeats
    re.compile(r"[(\[]N ?= ?" + _FIGURE + r"[)\]] = " + _FIGURE + r" \(" + _PLAIN + r"\s?%?\)"),
)
_CHANCE = 1.0  # percentage points by which a column's N may miss, some having no value


def _per_day(line):
    """Whether the line gives a concentration per day that is no rate of change: the word for the
    change stands in the row's heading, or in the same cell or sentence as the figure."""
    for m in _PER_DAY.finditer(line):
        head = line[: line.find(": ") + 1]
        before = re.split(r"[;.] ", line[: m.start()])[-1]
        after = re.split(r"[;,.](?: |$)", line[m.end() :])[0]
        if not _CHANGE.search(" ".join((head, before, after))):
            return True
    return False


def _count(text):
    return int(re.sub(r"[ ,]", "", text))


def _shares(line):
    """[(part, whole, the percentage as printed, how far it may be off)]."""
    for n, pattern in enumerate(_COUNTS):
        for m in pattern.findall(line):
            part, of, share = (m, (m[1], m[2], m[0]), (m[1], m[0], m[2]))[n]
            share = share.replace("·", ".")
            step = 10.0 ** -len(share.partition(".")[2])
            yield _count(part), _count(of), share, step + (_CHANCE if n == 2 else 0)


def reasons(line):
    """Why a line cannot be right as printed; [] where nothing is seen."""
    out = []
    if _CELLS.search(line) and _PER_ML.search(line) and not _MILLIONS.search(line):
        out.append("blood cells counted per mL")
    if _per_day(line):
        out.append("a concentration per day")
    for part, of, share, off in _shares(line):
        if 0 < part <= of and abs(100.0 * part / of - float(share)) > off + 1e-9:
            out.append("%d of %d is %.1f%%, not %s%%" % (part, of, 100.0 * part / of, share))
    return out


def marked(text):
    """The text with a mark on each line that needs one; marking twice changes nothing."""
    out = []
    for line in text.split("\n"):
        why = [] if MARK in line else reasons(line)
        out.append(line + MARK + "; ".join(why) + "]" if why else line)
    return "\n".join(out)


def figures(text):
    text = re.sub(r"(?<=\d)[ ,](?=\d{3}\b)", "", text.replace("·", "."))
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def only_marked(statement, transcription, elsewhere):
    """The figures of a claim that stand in marked lines of its page's transcription and nowhere
    else: neither in its other lines nor in `elsewhere()`, the text of the other pages. The number
    alone is compared: one that stands elsewhere for another thing (a year, another drug's dose) lets
    the claim through, so this is a net under the reader and the reviewer, who see the mark."""
    lines = marked(transcription).split("\n")
    bad = set()
    for line in lines:
        if MARK in line:
            bad |= figures(line.split(MARK)[0])
    bad &= figures(statement)
    if bad:
        bad -= figures("\n".join(x for x in lines if MARK not in x))
    return sorted(bad - figures(elsewhere())) if bad else []
