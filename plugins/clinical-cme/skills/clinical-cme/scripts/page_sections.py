# SPDX-License-Identifier: MIT
"""The sections of a page that hold the words asked for (issue #927, ADR 0038). The shell reader
(`fetch_source.py`) loads this file from beside it when it is given `--find` or `--section`, and
sets `T` to its own names. Python 3.8+, standard library only; nothing here asks the network.

**What it guards against.** A helper that sees a figure without the limit, the condition or the
footnote printed elsewhere on the page, or a dose that is struck out as one in force. Not every such
case can be told from a page's markup, so what cannot be told is said, whatever the case:

- a section is printed whole, never cut to the lines round the words;
- **every section that is not printed is named by its number**, apart those that surely belong to
  what is;
- **every line not printed that reads like a limit on use** (`Limits`: never, maximum, kidney,
  pregnancy ...) is quoted with its section, those on the words looked for first, up to QUOTED
  characters; past that the sections of the others are named;
- **every raised sign and symbol in what is printed** (`Sections.signs_in`) has its note printed, or
  is named: without a note, with a note that is not certain, or taken for a reference. Only what is
  surely a power, a charge or an ordinal is no sign (`is_power`).

**A page as sections** (`model`): its lines, and which of them belong to which section. A section
runs from one heading to the next, whatever its level. A box in it (an aside, a figure) with a
heading of its own is a section under it, and what follows the box is the section going on, under a
number of its own. A part of a page without a heading, and a section longer than WHOLE, is cut into
passages of about PASSAGE characters, between two lines and never inside a table, unless the table
alone is longer than WHOLE: then each further passage opens with the table's caption, the rows of
its head and the rows its first row refers to. A PDF's sections are its pages, by their numbers. The
sections are numbered through the page, and a page gives the same numbers every time.

**What is struck out** and goes on over a heading, a passage or a line's end is said to be so again
where each printed part begins: `[struck out, goes on:`.

**What is printed** (`look`), the page's order kept, up to a limit that is said:

1. each section that holds all the words of one `--find`: whole, with its tables. Words may stand
   in the headings above it, but one at least in the section itself. Of one in passages, the first
   passage comes too, and every other is named;
2. with every section printed, this one's or another's: the notes it points to from elsewhere on
   the page, by a link or by a sign with which a line begins, each to the end of its paragraph or
   list; those of the headings above it too. Where several lines begin with the sign, all are
   printed and said to be several. The next section headed as notes, and the tables and boxes it
   links to;
3. the rest of the section after a box in it, and the passages beside the one with the words;
4. where it is a short one (SMALL: one numbered recommendation, one line on a dose), the sections
   beside it under the same heading: all, when that heading holds no more than AROUND, else the one
   before and the one after;
5. its subsections, when all of them together are no longer than WHOLE;
6. the lines that stand under the headings above it, before the first subsection.

What of this finds no room, or is too long to come along, is named. A page of at most SHORT
characters is printed whole.
"""

import bisect
import re
import unicodedata

T = None  # fetch_source.py's names: set by it when it loads this file

LIMIT = 24000  # characters printed at most, all told: one answer of a helper's shell holds 30,000
LEAST = 8000  # the least a caller may set it to
WHOLE = 12000  # a section up to this long is printed whole
PASSAGE = 4000  # about how long a passage is
SHORT = 6000  # a page no longer than this is printed whole
HEADINGS = 4000  # characters of the list of headings
NOTE = 2500  # a linked note longer than this is named, not printed (a table: WHOLE)
SMALL, AROUND = 1000, 6000  # a section this short is printed with those beside it, up to this
ABOVE = 2000  # lines under a heading above are printed up to this long
RESERVE = 2500  # kept free for the reader's own closing lines
SPANS = 60  # stretches of numbers in one of them; past that it says how many more
LEAD = 3000  # characters of a table's caption and head, repeated over a passage of it
SIGNED = 5  # lines of notes with one sign that are printed; of more, their sections are named
UNLINKED = 800  # a note told by its sign is printed up to this
TITLE, NAME = 100, 240  # characters of a heading in the list of them, and over a printed section
QUOTED, QUOTE = 2000, 160  # characters of all the lines quoted as limits on use, and of one

_TOKEN = None  # the signs of a page read for its sections, made from T's when first needed
_NUMBER = r"\W*(?:\d[\d.]*\W+)?"
_REFERENCES = re.compile(
    _NUMBER + r"(?:references?|reference list|bibliography|literature(?: cited)?|works cited"
    r"|citations|cited literature)(?:\s*\(\d+\))?\W*\Z",
    re.I,
)
_NOTES = re.compile(
    _NUMBER
    + r"(?:(?:(?:foot|end)|(?:table|general) )?notes?|(?:references|abbreviations) and notes"
    r"|notes and (?:references|abbreviations)|(?:list of )?abbreviations?|legends?|key|definitions"
    r"|symbols|explanatory notes)\W*\Z",
    re.I,
)
_SHOWN = re.compile(r"\W*(?:table|box|figure|panel|supplementary table|(?:foot)?notes?)\b", re.I)
_CITED = re.compile(r"(?:cite[_-]?(?:note|ref)|ref-?CR|CR|bibr?|reference)[-_]?\d", re.I)
# what a reference shows and a footnote hardly does: a year, with a volume or a page, authors or an
# address
_PAPER = re.compile(
    r"(?=.*(?<!\d)(?:1[89]|20)\d\d(?!\d)).*(?:\bet al\b|\bdoi\b|\bPMID|https?:"
    r"|\d\)?\s*[:;,(]\s*[A-Za-z]?\d|[A-Z][\w'-]+,? [A-Z]{1,3}\b[.,])",
    re.S,
)
_DATED = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")

# ---- signs. A text is read for them in one form (`shape`): a raised letter or figure of Unicode is
# `^` and that letter, each kind of star is `*`, two strokes are one sign.
_BARS = "\u2016"
_SAME = {"\u2217": "*", "\u204e": "*", "\uff0a": "*", "\u2731": "*", "\u2225": _BARS, "||": _BARS}
_SAME.update({"\u2206": "\u0394", "\uff03": "#"})
_SAME_ONE = re.compile("|".join(map(re.escape, _SAME)))
_HIGH = {}  # each raised character of Unicode: what it stands for
for _span in ((0xAA, 0xBB), (0x2B0, 0x2E5), (0x1D2C, 0x1DC0), (0x2070, 0x2080), (0xA7F8, 0xA7FA)):
    for _code in range(*_span):
        _parts = unicodedata.decomposition(chr(_code)).split()
        if _parts[:1] == ["<super>"]:
            _HIGH[chr(_code)] = "".join(chr(int(part, 16)) for part in _parts[1:])
_HIGH_RUN = re.compile("[%s]+" % "".join(_HIGH))
_SURE = "*\u2020\u2021\u00a7\u00b6\u203b\u2042\u2051\u25ca" + _BARS  # a sign wherever it stands
_TIED = "#\u0394\u25b2\u25b3\u25a0\u25cf\u2666\u2605\u2606"  # one right after a word or a figure
_SYMBOLS = re.compile(
    r"([%s])\1{0,2}|(?<=[\w%%)\]])([%s])\2{0,2}(?!\w)" % (re.escape(_SURE), re.escape(_TIED))
)
_SYMBOL = "[%s]" % re.escape(_SURE + _TIED)
_ITEM = r"(?:[0-9]{1,3}|[a-zA-Z]{1,2}|%s{1,3})" % _SYMBOL
_ITEMS = r"[(\[]?%s(?:\s*[,;\u2013-]\s*%s){0,9}[)\]]?" % (_ITEM, _ITEM)
_RAISED = re.compile(  # in a text without markup, whose raised parts have no end
    r"\^([-\u2212\u2013]\d{1,2}(?!\d)|\d?[+\u2212\u2013-](?!\w)"
    r"|[(\[]?%s(?:[,;\u2013-]%s){0,9}[)\]]?(?![0-9a-zA-Z])|[^\s^|\0]{1,12})" % (_ITEM, _ITEM)
)
_ORDINAL = re.compile(r"(?:st|nd|rd|th|er|re)\Z", re.I)  # 1st
_TRADE = re.compile(r"\W*(?:tm|sm|\u00ae|\u00a9|\u2122)\W*\Z", re.I)
_CHARGE = re.compile(r"\d?[+\u2212\u2013-]\Z")  # Ca^2+
_CHEMICAL = re.compile(r"(?:(?<![a-z])[A-Z][a-z]?\d?|[)\]])\Z")
# Powers: 2 and 3 after a unit of length, a second or the letter of a statistic, a negative figure,
# and any after a 10 with a count round it. Whatever else is raised is a sign until its note is found.
_SQUARED = re.compile(
    r"(?:^|[^A-Za-z])(?:[cdkmn\u00b5\u03bc]?m|s|sec|[rRIxyz\u03c7\u03b7\u03c9\u03c4\u03c1\u03c3])\s*\Z"
)
_TEN = re.compile(r"(?:^|[^\d.,])10\s*\Z")
_TIMES = re.compile(r"(?:[\u00d7\u00b7\u22c5x*]|times)\s*10\s*\Z")
_COUNTED = re.compile(
    r"\s*(?:/|(?:per|cells?|copies|cfu|iu|pfu|vg|vp|gc)\b|colon|platelet|leu[ck]o|organisms|bacteria"
    r"|(?:to|[\u2013-])\s*10\^)",
    re.I,
)
# how a note begins, when not with a raised sign: a symbol; or, less surely, a sign in brackets, one
# with a point after it, one before a capital, the word itself, a letter alone
_LEAD_SYMBOL = re.compile(r"%s{1,3}(?:\s*,\s*%s{1,3})*" % (_SYMBOL, _SYMBOL))
_LEAD_WORD = re.compile(
    r"[(\[](%s|\w{1,4})[)\]]|(\w{1,4})[.):](?=\s)|([a-z]|\d{1,2})(?=\s(?:\|\s)?[A-Z(<>=])"
    r"|([a-z])(?=\s(?:\|\s)?\d)|(?i:(?:foot)?note)\s+(\w{1,3})\b|([a-zA-Z])\Z" % _ITEMS
)
_NEXT_NOTE = re.compile(r"(?:[.;:)\]]\s+|\|\s)\Z")  # what stands before another note in one line

# ---- lines that read like a limit on use: by their words, or, less surely, by what they are about
_LIMIT = re.compile(
    r"\b(?:never|avoid\w*|contra-? ?indicat\w*|maxim\w+|max|exceed\w*|ceiling|at most|no more than"
    r"|up to|(?:upper|dose|daily) limits?|limited to|cautio\w+|precaution\w*|warnings?|unless"
    r"|except\w*|halv\w+|half (?:the|of|this|that|dose)|withh\w+|discontinu\w+|unsafe|unlicen[sc]ed"
    r"|restrict\w*|prohibit\w*|hypersensitiv\w*|(?:lower|reduc)\w* (?:\w+ ){0,3}dos\w+"
    r"|dos\w+ (?:\w+ ){0,3}(?:reduc|adjust|lower)\w*|(?:do|does|must|should|shall|may|can) ?not"
    r"|(?:don|mustn|shouldn|can)['\u2019]?t|not (?:(?:be|to be|for|in|with|if|when|as|at|on|by)\b"
    r"|(?:giv|us|tak|more|less|exceed|recommend|suitable|licen[sc]|start|after|before|during|above"
    r"|below|under|over|until|studied|indicated|appropriate|advis|safe|combin|prescri|repeat|continu"
    r"|establish|approv|offer|tolerat)\w*)|stop(?:ped|ping)? (?:if|when|the|it|at|after|before)"
    r"|only (?:if|in|for|when|with|after|before|by|to|under|on|once|at|as|until|us|giv|while|adult|\d)"
    r")|\b(?:only|not)\W*(?:\Z|[.;,)])"
)
_PLAINLY = re.compile(  # those quoted first
    r"\b(?:never|avoid|contra-? ?indicat|maxim|max\b|exceed|no more than|at most|halv|withh|discontinu"
    r"|unsafe|(?:do|must|should|may|can) ?not\b|not (?:be|to be|for|in|with|if|recommend|us)"
    r"|only (?:if|in|for|when|with)|(?:lower|reduc)\w* (?:\w+ ){0,3}dos)"
)
_ABOUT = re.compile(
    r"\b(?:renal|kidney|nephro|egfr|gfr|crcl|creatinine|dialysis|hepat|liver|cirrho|child-pugh"
    r"|pregnan|breast-? ?fe|lactati|teratogen|childbearing|contracepti|child\b|children|paediatric"
    r"|pediatric|neonat|infant|elderly|frail|older|under \d|over \d+ ?(?:year|kg)|years or"
    r"|(?:less|more|greater|fewer|lower|higher) than \d|at least \d|allerg|interact|overdos|toxic"
    r"|adjust|minimum|qtc?\b|g6pd|porphyri|myastheni)|(?<!p)(?<!p )[<>\u2264\u2265]\s*\d"
)
_DASH = "\\-\u2010\u2011\u2012\u2013\u2014\u2212"


class Unit:
    """A section: its heading, its level (99 without one) and its lines, `first` to `last`.
    `under`: the section that the box stands in whose heading this is; `on`: the section that
    goes on here after a box; `rest`: sections that may hold lines of this one (their places)."""

    def __init__(self, title, level, first, last=None, headed=True, under=None, on=None, rest=()):
        self.title, self.level, self.first, self.last = title, level, first, last
        self.headed, self.under, self.on, self.rest = headed, under, on, list(rest)


class Piece:
    """What is printed under one number: a section, or a passage of one."""

    def __init__(self, unit, first, last, part, parts):
        self.unit, self.first, self.last = unit, first, last
        self.part, self.parts = part, parts


class Points:
    """What a stretch of lines points to elsewhere on the page: `notes` [first, last line, how many
    lines share its sign], `shown` (pieces with a table or a box), `others` (pieces it links to),
    `cites` (pieces of a list of references), and the signs that are not settled, each with the
    piece it stands in: `unsigned` (no note found), `doubt` (which line is its note is not sure);
    `maybe`, raised numbers taken for references."""

    def __init__(self):
        self.notes, self.shown, self.others, self.cites = {}, {}, {}, {}
        self.unsigned, self.doubt, self.maybe = {}, {}, {}

    def join(self, other):
        for name, found in vars(other).items():
            for key, value in found.items():
                getattr(self, name).setdefault(key, value)


# ---------------------------------------------------------------- a page as lines and sections


def model(page, end=None):
    """The page as {"lines", "units": [title, level, first, last, headed, under, on, rest] (`Unit`),
    "tables": [first, last, last of its head], "refs": [[line, place]], "signs": [[line, sign,
    places it links to, what of the line it is]], "cites": lines that cite a list of references,
    "struck": [first, last], "places": {name: [first, last, whether in a list]}, "parts": [first,
    last, T.LIST, T.ITEM or T.BREAK], "pdf", "wrapped": whether a paragraph is several lines}. Every
    line of the page is in one section. Whatever goes wrong with the markup, the page's text is
    still read, as passages."""
    kind = getattr(page, "kind", "plain")
    if kind in ("html", "xml"):
        try:
            found = from_marks(*T.marked(page, end))
            if found["lines"]:
                return found
        except T.TooSlow:
            raise
        except Exception:  # noqa: BLE001 - a fault in the markup costs the headings, not the page
            pass
    return from_text(str(page), kind == "pdf")


def folded_lines(text):
    """The lines of a text, white space folded, none longer than a passage."""
    out = []
    for line in text.split("\n"):
        line = " ".join(line.split())
        while len(line) > PASSAGE:
            at = line.rfind(" ", PASSAGE // 2, PASSAGE)
            at = at if at > 0 else PASSAGE
            out.append(line[:at].strip())
            line = line[at:].strip()
        if line:
            out.append(line)
    return out


def from_text(text, pdf=False):
    """The model of a page without markup: a PDF by its pages, any other as one part."""
    lines, units = [], []
    for number, part in enumerate(text.split("\f") if pdf else [text], 1):
        first = len(lines)
        lines += folded_lines(part) or ["[page %d shows no text]" % number]
        title = "page %d" % number if pdf else ""
        units.append([title, 99, first, len(lines) - 1, False, None, None, []])
    empty = {name: [] for name in ("tables", "refs", "cites", "struck", "signs", "parts")}
    return dict(empty, lines=lines, units=units, places={}, pdf=pdf, wrapped=True)


def token():
    """The pattern of the signs: (sign with a number, its number) or (a sign alone)."""
    global _TOKEN
    if _TOKEN is None:
        numbered = "".join((T.HEAD, T.REF, T.PLACE, T.PLACE_END, T.STRUCK, T.STRUCK_END))
        _TOKEN = re.compile(
            "([%s])([%s]{4})|([%s])"
            % (numbered, T.DIGITS, "".join((T.HEAD_END, T.TABLE, T.TABLE_END)))
        )
    return _TOKEN


class _Lines:
    """The lines of a page read with its signs, as they are met."""

    def __init__(self, heads, refs, places):
        self.heads, self.ref_values, self.place_names = heads, refs, places
        self.lines, self.tables, self.refs, self.struck = [], [], [], {}
        self.places = {}  # by the number of its sign: [first line, last line]
        self.units, self.unit_of = [Unit("", 99, 0, headed=False)], {}
        self.held, self.length, self.waiting = [], 0, []  # the line being read; its signs
        self.table, self.loose, self.before = None, [], {}

    def hold(self, text):
        self.held.append(text)
        self.length += len(text)

    def shown(self):
        return " ".join("".join(self.held).split())

    def flush(self):
        """The line that is being read ends: kept when it shows anything, and each sign in it gets
        its line. A long line is several, and a sign belongs to the one it stands in."""
        raw = "".join(self.held)
        line, waiting = " ".join(raw.split()), self.waiting
        self.held, self.length, self.waiting = [], 0, []
        row = self.table is not None and len(line) <= WHOLE  # a row of a table stays one line
        parts = ([line] if row else folded_lines(line)) if line else []
        base = len(self.lines)
        self.lines += parts
        if not waiting:
            return
        starts, at = [], 0  # where each part begins in the line
        for part in parts:
            at = line.index(part, at)
            starts.append(at)
            at += len(part)
        words = re.finditer(r"\S+", raw) if len(parts) > 1 else ()
        first = len(raw) - len(raw.lstrip())
        last = len(raw.rstrip())
        folded, end = 0, 0  # of the text before the sign: its length in the line
        word = next(iter(words), None) if len(parts) > 1 else None
        for sign, number, offset in waiting:
            if len(parts) > 1:
                while word and word.end() <= offset:
                    end += len(word[0]) + (1 if end else 0)
                    word = next(words, None)
                inside = offset - word.start() if word and word.start() < offset else 0
                folded = end + (1 if end and inside else 0) + inside
            before, after = offset > first and bool(line), offset < last and bool(line)
            self.place(sign, number, base, starts, folded, before, after)

    def place(self, sign, number, base, starts, folded, before, after):
        """The line of one sign: for a start the line its words begin in, for an end the one that
        holds the last word before it."""
        if sign == T.PLACE_END or sign == T.STRUCK_END:
            at = base - 1 if not before else base + max(0, bisect.bisect_left(starts, folded) - 1)
            kept = self.places if sign == T.PLACE_END else self.struck
            if number in kept:
                kept[number][1] = max(at, kept[number][0]) if sign == T.PLACE_END else at
            return
        raised = sign == T.REF and self.ref_values[number][0] == "sup"
        if not starts or not (before or after):
            at = base
        elif before and (raised or sign == T.STRUCK):  # it stands after its own words
            at = base + max(0, bisect.bisect_left(starts, folded) - 1)
        else:
            at = base + max(0, bisect.bisect_right(starts, folded + (1 if before else 0)) - 1)
        if sign == T.REF:
            self.refs.append((at, self.ref_values[number]))
        else:
            (self.places if sign == T.PLACE else self.struck)[number] = [at, None]

    def settle_loose(self):
        """Boxes that may have ended before the lines read since: the section before each box may
        go on in the one that holds them."""
        for outer, inner, line in self.loose:
            if len(self.lines) > line and outer is not inner and inner not in outer.rest:
                outer.rest.append(inner)
        self.loose = []

    def head(self, number):
        self.flush()
        value = self.heads[number]
        if value[0] == "back":
            self.back(self.unit_of.get(value[1], self.units[0]), value[2])
            return
        self.settle_loose()
        level, title, under = value
        unit = Unit(title, level, len(self.lines))
        unit.under = self.unit_of.get(under)
        self.units.append(unit)
        self.unit_of[number] = unit

    def before_it(self, unit):
        """A section and those that may go on after it, as frames ended one after another."""
        out = [unit]
        while len(out) < 20 and self.before.get(id(out[-1])) not in [None] + out:
            out.append(self.before[id(out[-1])])
        return out

    def back(self, outer, sure):
        """A box with a heading in it has ended: what follows goes on with the section before it.
        Not where the box holds headings alone: then the text after it is theirs. After a frame
        that may be a box or a column, it may be any of the sections before it."""
        now = self.units[-1]
        inner = now.on or now
        if inner is outer:
            return
        if not sure or len(self.lines) - now.first < 2:
            self.before[id(now)] = outer
            self.loose += [(unit, now, len(self.lines)) for unit in self.before_it(outer)]
            return
        self.settle_loose()
        on = Unit(outer.title, outer.level, len(self.lines), headed=outer.headed, on=outer)
        now.rest.append(on)
        for unit in self.before_it(outer)[1:]:
            unit.rest.append(on)
        self.units.append(on)

    def head_end(self):
        """The heading's words are read: one without any (a picture) begins no section."""
        unit = self.units[-1]
        if unit.title is None:
            unit.title = " ".join(self.lines[unit.first :] + [self.shown()]).strip()
            if not unit.title:
                self.units.pop()
                for number in [n for n, made in list(self.unit_of.items())[-1:] if made is unit]:
                    self.unit_of[number] = self.units[-1].on or self.units[-1]

    def sign(self, sign, number):
        if sign == T.HEAD:
            self.head(number)
        elif sign == T.HEAD_END:
            self.head_end()
        elif sign == T.TABLE:
            self.flush()
            if self.table is None:
                self.table = [len(self.lines), None]
            else:  # its head ends
                self.table[1] = len(self.lines) - 1
        elif sign == T.TABLE_END:
            self.flush()
            if self.table is not None and len(self.lines) > self.table[0]:
                first, head = self.table
                self.tables.append(
                    [first, len(self.lines) - 1, first - 1 if head is None else head]
                )
            self.table = None
        else:
            self.waiting.append((sign, number, self.length))


def from_marks(text, heads, refs, places):
    """The model of a page read with its signs (`_Marked` in fetch_source.py)."""
    page = _Lines(heads, refs, places)
    for line in text.split("\n"):
        at = 0
        for found in token().finditer(line):
            page.hold(line[at : found.start()])
            at = found.end()
            number = 0
            for digit in found[2] or "":
                number = number * 16 + T.DIGITS.index(digit)
            page.sign(found[1] or found[3], number)
        page.hold(line[at:])
        page.flush()
    page.settle_loose()
    lines, units = page.lines, page.units
    for unit, after in zip(units, units[1:] + [None]):
        unit.last = (after.first if after else len(lines)) - 1
        if unit.title is None:  # its end was never marked: its first line
            unit.title = lines[unit.first] if unit.first <= unit.last else ""
    for unit in units:
        if unit.on:
            unit.title = unit.on.title
    kept = [u for u in units if u.first <= u.last]
    place = {id(unit): number for number, unit in enumerate(kept)}
    at = lambda unit: place.get(id(unit)) if unit else None  # noqa: E731 (a short local helper)
    named, parts = {}, []
    for number, (first, last) in sorted(page.places.items()):
        if first < len(lines):
            span = [first, min(max(first, last if last is not None else first), len(lines) - 1)]
            if isinstance(places[number], int):
                parts.append(span + [places[number]])
            else:
                named.setdefault(places[number][0], span + [places[number][1]])
    links = [[line, value] for line, value in page.refs if isinstance(value, str)]
    return {
        "lines": lines,
        "units": [
            [u.title, u.level, u.first, u.last, u.headed, at(u.under), at(u.on)]
            + [[at(unit) for unit in u.rest if at(unit) is not None]]
            for u in kept
        ],
        "tables": page.tables,
        "refs": [ref for ref in links if ref[1] in named],
        "signs": [
            [line, value[1], [name for name in value[2] if name in named], value[3]]
            for line, value in page.refs
            if value[0] == "sup" and not isinstance(value, str)
        ],
        "cites": [
            [line, value[1]]
            for line, value in page.refs
            if value[0] == "cite" and not isinstance(value, str)
        ],
        "struck": [
            [first, len(lines) - 1 if last is None else last]
            for first, last in page.struck.values()
            if last is None or last > first
        ],
        "places": named,
        "parts": parts,
        "pdf": False,
        "wrapped": False,
    }


# ---------------------------------------------------------------- the numbered pieces


def shape(text):
    """A text in the one form in which signs are looked for."""
    text = _SAME_ONE.sub(lambda found: _SAME[found[0]], text)

    def high(found):
        before, after = text[: found.start()].rstrip()[-1:], text[found.end() : found.end() + 1]
        if found[0] in "\u00aa\u00ba" and before and before in "0123456789Nn":  # 2nd, a degree
            return found[0]
        return "^%s%s" % ("".join(map(_HIGH.get, found[0])), " " if after.isalnum() else "")

    return text if text.isascii() else _HIGH_RUN.sub(high, text)


def is_power(text, before, after):
    """True for a raised figure that is a power, a charge or an ordinal, and no sign for a note."""
    if _TRADE.match(text):
        return True
    if _ORDINAL.match(text):
        return before.rstrip()[-1:].isdigit()
    if _CHARGE.match(text):
        return bool(_CHEMICAL.search(before))
    if re.match(r"[-\u2212\u2013]\d{1,2}\Z", text):
        return bool(re.search(r"\w\Z", before))
    if text in ("2", "3") and _SQUARED.search(before):
        return True
    if text == "o" and re.match(r"\s?[CF]\b", after):
        return True
    if not re.match(r"\d{1,2}\Z", text) or not _TEN.search(before):
        return False
    return bool(_TIMES.search(before) or _COUNTED.match(after))


def items_of(text):
    """The signs of a raised part or of a note's beginning: `a,b`, `(1)`, `1-3`, `*\u2020`, `note 1`.
    Words that can be no signs are one."""
    text = shape(text).strip("()[]{}.,;: ^")
    text = re.sub(r"(?i)\A(?:foot)?notes?\.?\s*(?=\w)", "", text)
    parts = [part.strip("()[]") for part in re.split(r"[,;\s]+", text)]
    if any(len(part) > 7 for part in parts) or len([part for part in parts if len(part) > 2]) > 3:
        return [text[:20]]
    out = []
    for part in parts:
        ends = re.match(r"(\d{1,3}|[a-zA-Z])[\u2013-](\d{1,3}|[a-zA-Z])\Z", part)
        if ends and ends[1].isdecimal() == ends[2].isdecimal():
            first, last = [int(e) if e.isdecimal() else ord(e) for e in ends.groups()]
            if 0 < last - first < 20:
                out += [str(n) if ends[1].isdecimal() else chr(n) for n in range(first, last + 1)]
                continue
        out += [found[0] for found in re.finditer(r"\w+|([^\w\s])\1*", part)]
    return out


class Lead:
    """The sign or signs with which a line begins. `sure`: it is written as a note's; `row`: a row
    of several cells begins with it, so it is no note; `style`: how it is written."""

    def __init__(self, items, end, style, sure, row):
        self.items, self.end, self.style, self.sure, self.row = items, end, style, sure, row


class Sections:
    """A page's sections, numbered from 1, and what belongs to each."""

    def __init__(self, page):
        self.lines, self.pdf, self.wrapped = page["lines"], page["pdf"], page["wrapped"]
        self.tables, self.places = page["tables"], page["places"]
        self.table_starts = [table[0] for table in self.tables]
        by_line = lambda kept: sorted(kept, key=lambda entry: entry[0])  # noqa: E731
        self.refs, self.raised = by_line(page["refs"]), by_line(page["signs"])
        self.cites = by_line(page["cites"])
        self.breaks, self.list_end, self.item_end = set(), {}, {}
        for first, last, kind in page["parts"]:
            if kind == T.BREAK:
                self.breaks.add(first)
            elif kind == T.LIST:
                self.list_end[first] = max(last, self.list_end.get(first, last))
            else:  # of one in another that begin in one line, the inner
                self.item_end[first] = min(last, self.item_end.get(first, last))
        self.units = [Unit(*unit) for unit in page["units"]]
        self.headed = any(unit.headed for unit in self.units)
        headed = [at for at, unit in enumerate(self.units) if unit.headed]
        self.noted = [at for at in headed if _NOTES.match(self.units[at].title)]
        self.open_at = self.struck_lines(page["struck"])
        self.lay_under()
        self.pieces, self.of = [], []  # the pieces, and the places of each section's own
        for at in range(len(self.units)):
            made = self.cut(at)
            self.of.append(range(len(self.pieces), len(self.pieces) + len(made)))
            self.pieces += made
        self.at = []  # of each line, its piece
        for number, piece in enumerate(self.pieces):
            self.at += [number] * (piece.last - piece.first + 1)
        self.find_notes()
        self.references = [at for at in headed if _REFERENCES.match(self.units[at].title)]

    def find_notes(self):
        """The lines that begin with a sign (`leads`), and of each sign the lines that may be its
        note: [line, whether it is surely written as one]."""
        self.leads, self.notes, self.cut_notes = {}, {}, {}
        for number in range(len(self.lines)):
            lead = self.lead_of(number)
            if lead:
                self.leads[number] = lead
        for number, lead in self.leads.items():
            if lead.row or self.is_references(number):
                continue
            near = [self.leads.get(line) for line in (number - 1, number + 1)]
            near = [other.items for other in near if other and other.style == "* "]
            if lead.style == "* " and lead.items in near:
                lead.sure = False  # one of a list with this sign before each line
            if self.pieces[self.at[number]].unit in self.noted:
                lead.sure = True
            items = list(lead.items)
            if lead.style in ("^", "*"):  # `^a Not at night. ^b Halve it.`: several notes in one
                for at, sign, before, _after in self.signs_in(number):
                    if at >= lead.end and _NEXT_NOTE.search(before):
                        items += items_of(sign)
            for item in dict.fromkeys(items):
                self.notes.setdefault(item, []).append([number, lead.sure])

    def lead_of(self, number):
        """The sign with which a line begins (`Lead`), or None."""
        at = self.at[number]
        unit = self.units[self.pieces[at].unit]
        if unit.headed and unit.first == number:
            return None
        text = shape(self.lines[number])
        if text[:1] == "^":
            shown = [shape(entry[3]) for entry in self.within(self.raised, number, number)]
            shown = [sign[1:] for sign in shown if sign[:1] == "^" and text.startswith(sign)]
            sign = shown[0] if shown else (_RAISED.match(text) or ["", ""])[1]
            end, style, sure = 1 + len(sign), "^", True
        else:
            found = _LEAD_SYMBOL.match(text)
            if found and not (found[0][0] == "\u00a7" and re.match(r"\s*\d", text[found.end() :])):
                sign, end, sure = found[0], found.end(), True
                style = "* " if text[end : end + 1] == " " and len(sign) == 1 else "*"
            else:
                found = _LEAD_WORD.match(text)
                if not found:
                    return None
                sign, end, sure = next(filter(None, found.groups())), found.end(), False
                style = "(" if found[1] else "." if found[2] else "a"
        items, rest = items_of(sign), text[end:].lstrip(" :.)]")
        row = " | " in (rest[2:] if rest[:2] == "| " else rest)
        return Lead(items, end, style, sure, row) if items else None

    def signs_in(self, number):
        """The raised parts and the symbols of a line that no link settles: [place in the line, what
        it says, the text before it, the text after it]. What is a power is none of them."""
        text, out, unsettled = shape(self.lines[number]), [], []
        for _line, sign, targets, shown in self.within(self.raised, number, number):
            unsettled += [sign] if sign and not targets else []
            if not shown:  # a link in a raised part: that part is the next
                continue
            shown, sign, unsettled = shape(shown), " ".join(unsettled), []
            before, after, at = "", "", text.find(shown)
            if at >= 0:
                before, after = text[:at], text[at + len(shown) :]
                text = before + "\0" * len(shown) + after
            elif re.search(r"(?<!\d)%s/\d" % re.escape(shown[1:]), text):
                continue  # 1<sup>1</sup>/<sub>2</sub>: a fraction
            if sign:
                out.append((at if at >= 0 else len(text), sign, before, after))
        for pattern in (_RAISED, _SYMBOLS):
            for found in pattern.finditer(text):
                before, after = text[: found.start()], text[found.end() :]
                if found[0] == "*" and re.search(r"\d(\s?)\*\1(?=\d)", before[-2:] + "*" + after):
                    continue  # 5 * 3
                if found[0][0] == "\u00a7" and after.lstrip()[:1].isdigit():  # of a law
                    continue
                sign = found[1] if pattern is _RAISED else found[0]
                out.append((found.start(), sign, before, after))
            text = re.sub(pattern, lambda found: "\0" * len(found[0]), text)
        return sorted(sign for sign in out if not is_power(shape(sign[1]), *sign[2:]))

    def struck_lines(self, struck):
        """Of each line, and of the end: how many stretches that are struck out go on into it."""
        change = [0] * (len(self.lines) + 2)
        for first, last in struck:
            change[first + 1] += 1
            change[last + 1] -= 1
        out, now = [], 0
        for step in change:
            now += step
            out.append(now)
        return out

    def lay_under(self):
        """Of each section: those it lies in (`above`), those that lie in it (`under`), and all of
        the same section, which goes on after a box in it (`same`)."""
        self.above, self.under, self.same, paths, path = [], [], [], [], []
        for at, unit in enumerate(self.units):
            if unit.on is not None:
                self.above.append(self.above[unit.on])
                path = list(paths[unit.on])
                self.same.append(self.same[unit.on])
            else:
                if unit.under is not None:
                    around = paths[unit.under]
                    path = path if path[: len(around)] == around else list(around)
                    least = len(around)
                else:
                    least = 0 if unit.headed else len(path) and 0
                while len(path) > least and (
                    self.units[path[-1]].level >= unit.level or not unit.headed
                ):
                    path.pop()
                self.above.append(list(path[-20:]))
                self.same.append([])
                if unit.headed:
                    path = path + [at]
            self.under.append([])
            self.same[at].append(at)
            for up in self.above[at]:
                self.under[up].append(at)
            paths.append(path)

    def size(self, first, last):
        return sum(len(line) + 1 for line in self.lines[first : last + 1])

    def unit_at(self, line):
        return self.units[self.pieces[self.at[line]].unit]

    def is_references(self, line):
        return bool(_REFERENCES.match(self.unit_at(line).title))

    def cut(self, at):
        """The pieces of one section: itself, or its passages."""
        unit = self.units[at]
        whole = WHOLE if unit.headed or self.pdf else PASSAGE
        if self.size(unit.first, unit.last) <= whole:
            return [Piece(at, unit.first, unit.last, 1, 1)]
        spans, first, size = [], unit.first, 0
        for start, end in self.atoms(unit):
            long = self.size(start, end)
            if size > PASSAGE // 8 and size + long > PASSAGE:  # never a heading by itself
                spans.append((first, start - 1))
                first, size = start, 0
            size += long
        spans.append((first, unit.last))
        return [Piece(at, *span, part, len(spans)) for part, span in enumerate(spans, 1)]

    def atoms(self, unit):
        """The stretches of a section that a passage does not cut: a table, else a line."""
        near = bisect.bisect_left(self.table_starts, unit.first)
        line = unit.first
        while line <= unit.last:
            first, last, _head = (
                self.tables[near] if near < len(self.tables) else (unit.last + 1, unit.last, 0)
            )
            for alone in range(line, min(first, unit.last + 1)):
                yield alone, alone
            if first > unit.last:
                return
            last = min(last, unit.last)
            if self.size(first, last) <= WHOLE:
                yield first, last
            else:
                for alone in range(first, last + 1):
                    yield alone, alone
            line, near = max(line, last + 1), near + 1

    # ------------------------------------------------------------ what a piece is called

    def title(self, at, most=TITLE):
        """A section's heading as it is shown; one that is struck out, or cut, is said to be."""
        title = self.units[at].title
        struck = "(struck out) " if title and self.open_at[self.units[at].first] else ""
        return struck + (title[:most].rstrip() + "..." if len(title) > most else title)

    def head_of(self, at):
        """The lines of a section's heading, [first, last], or None: no line of the page is one."""
        unit, text = self.units[at], ""
        for line in range(unit.first, unit.last + 1) if unit.headed and unit.on is None else ():
            text = (text + " " + self.lines[line]).strip()
            if text == unit.title:
                return unit.first, line
            if not unit.title.startswith(text):
                break
        return None

    def name(self, number):
        """`Dosing > Renal impairment, part 2 of 3`, of the piece at `number`."""
        piece = self.pieces[number]
        unit, path = self.units[piece.unit], self.above[piece.unit] + [piece.unit]
        titles = [title for title in (self.title(at, NAME) for at in path[-5:]) if title]
        path = " > ".join(["..."] * (len(path) > 5) + titles)
        if not titles:
            path = ""
            if self.headed:
                path = "under no heading" if piece.unit else "before the first heading"
        if unit.on is not None:
            before = [at for at in self.same[piece.unit] if at < piece.unit][-1]
            path += ", going on from section %d" % (self.of[before][-1] + 1)
        if piece.parts == 1:
            return path
        return "%s, part %d of %d" % (path or "the page", piece.part, piece.parts)

    def text_of(self, first, last):
        """Lines as they are printed: what is struck out from before them on is said to be."""
        text = "\n".join(self.lines[first : last + 1])
        if self.open_at[first]:
            text = "[struck out, goes on:\n" + text
        if self.open_at[last + 1]:
            text += "\n[what is struck out goes on after this]"
        return text

    def table_rows(self, piece):
        """For a passage that begins inside a table: the lines before the table, its caption, the
        rows of its head, the row that names the group, and the rows that the first row refers to
        (`[as above]`)."""
        near = bisect.bisect_left(self.table_starts, piece.first) - 1
        if near < 0 or self.tables[near][1] < piece.first:
            return []
        first, _last, head = self.tables[near]
        unit = self.units[piece.unit]
        rows = [row for row in range(first, piece.first) if " | " in self.lines[row]]
        if head < first:  # no row says that it is a head: the first two
            head = rows[:2][-1] if rows else first
        kept = [row for row in range(first - 3, first) if row >= unit.first]
        kept = [row for row in kept if len(self.lines[row]) <= 600]
        kept += range(first, min(head + 1, piece.first))
        groups = [row for row in range(head + 1, piece.first) if " | " not in self.lines[row]]
        kept += groups[-1:]
        cells = self.lines[piece.first].split(" | ")
        for column, cell in enumerate(cells):
            for row in reversed(rows) if cell == T.ABOVE else ():
                up = self.lines[row].split(" | ")
                if column < len(up) and up[column] != T.ABOVE:
                    kept.append(row)
                    break
        return sorted(set(kept))

    def rows_over(self, piece):
        """Those rows as they are printed over the passage."""
        rows = self.table_rows(piece)
        text = "\n".join(self.text_of(row, row) for row in rows)
        if len(text) > LEAD:
            text = text[:LEAD] + " [cut: the rest is in section %d]" % (self.at[rows[0]] + 1)
        lead = "[the table goes on; its caption and first rows:]\n%s\n[and further down:]\n"
        return lead % text if rows else ""

    def print_piece(self, number):
        piece, name = self.pieces[number], self.name(number)
        head = "[section %d%s]" % (number + 1, ": " + name if name else "")
        near = bisect.bisect_right(self.table_starts, piece.last) - 1
        on = near >= 0 and self.tables[near][1] > piece.last
        tail = "\n[the table goes on in section %d]" % (number + 2) if on else ""
        return "%s\n%s%s%s" % (
            head,
            self.rows_over(piece),
            self.text_of(piece.first, piece.last),
            tail,
        )

    # ------------------------------------------------------------ what belongs to a piece

    @staticmethod
    def within(kept, first, last):
        """The entries of a list sorted by line that stand in these lines."""
        at = bisect.bisect_left(kept, [first])
        while at < len(kept) and kept[at][0] <= last:
            yield kept[at]
            at += 1

    def points(self, spans, note=False):
        """What these stretches of lines point to elsewhere on the page (`Points`). `note`: they
        are a note, whose own signs stand before it."""
        out, linked, at, starts = Points(), {}, {}, {}

        def inside(line):
            return any(first <= line <= last for first, last in spans)

        for first, last in spans:
            linked.update((place, True) for _line, place in self.within(self.refs, first, last))
            for _line, place in self.within(self.cites, first, last):
                if place in self.places:
                    out.cites[self.at[self.places[place][0]]] = True
                for reference in self.references[-1:]:
                    out.cites[self.of[reference][0]] = True
            for line in range(first, last + 1):
                lead = self.leads.get(line)
                for place, sign, before, _after in self.signs_in(line):
                    begins = lead and lead.style in "^* " and not lead.row
                    if begins and place >= lead.end and _NEXT_NOTE.search(before):
                        continue  # another note in the same line
                    for item in items_of(sign):
                        kept = starts if begins and place < lead.end else at
                        kept.setdefault(item, []).append(line)
        for place in linked:
            signs = [
                item
                for first, last in spans
                for _line, sign, targets, _shown in self.within(self.raised, first, last)
                for item in (items_of(sign) if place in targets else ())
            ]
            self.linked(place, signs, inside, out)
        for sign, lines in at.items():
            self.signed(sign, lines, starts.get(sign, []), inside, out)
        for sign, lines in starts.items() if not note else ():
            lines = [line for line in lines if self.leads[line].sure]
            lines = [line for line in lines if self.pieces[self.at[line]].unit not in self.noted]
            if sign not in at and lines:
                self.signed(sign, [], lines, inside, out)
        return out

    def linked(self, place, signs, inside, out):
        """What a link in lines that are printed leads to; `signs`: what the link says."""
        start, end, item = self.places[place]
        if inside(start):
            return
        unit = self.unit_at(start)
        heading = unit.headed and start == unit.first
        listed = _CITED.match(place) or self.is_references(start)
        text = "\n".join(self.lines[start : end + 1])
        if listed and (heading or _PAPER.search(text)):
            out.cites[self.at[start]] = True
            return
        dated = len(text) > 300 or _DATED.search(text)
        if listed and item and dated and not _LIMIT.search(plain(text)):  # one of them, it seems
            out.cites[self.at[start]] = True
            out.maybe.update((sign, True) for sign in signs)
            return
        near = bisect.bisect_left(self.table_starts, start)
        table = near < len(self.tables) and self.table_starts[near] <= end
        most = WHOLE if table else NOTE
        if heading and _SHOWN.match(unit.title):
            out.shown[self.at[start]] = True
        elif not heading and self.size(start, end) <= most:
            out.notes[(start, end) if table or listed else self.whole_note(start, end, most)] = 1
        else:
            out.others[self.at[start]] = True

    def whole_note(self, start, end, most):
        """The lines of a note that begins at `start`, to the end of its paragraph and of the list
        after it, up to `most` characters (`cut_notes`: where one that is longer ends)."""
        last, lead = self.unit_at(start).last, self.leads.get(start)
        while end < last and end - start < 3:
            if re.search(r"[^\W\d_]{2}", " ".join(self.lines[start : end + 1])):
                break
            end += 1  # its sign stands alone: the words come after it
        end = max(end, min(self.item_end.get(start, end), last))
        while end < last:
            new = self.leads.get(end + 1)
            if new and lead and self.follows(lead, new):
                break  # the next note
            if end + 1 in self.list_end:
                end = min(self.list_end[end + 1], last)
            elif end + 1 in self.breaks or self.wrapped and end - start < 4:
                end += 1
            else:
                break
        whole = end
        while end > start and self.size(start, end) > most:
            end -= 1
        if end < whole:
            self.cut_notes[(start, end)] = whole
        return start, end

    @staticmethod
    def follows(lead, new):
        """True when the line that begins with `new` is the next note after that of `lead`, and
        no line of a list inside it (`(i)`)."""
        if lead.style[0] in "^*" or new.style[0] in "^*":
            return lead.style[0] == new.style[0]
        one, two = lead.items[-1], new.items[0]
        if one.isdecimal() and two.isdecimal():
            return int(two) == int(one) + 1
        return len(one) == len(two) == 1 and ord(two) == ord(one) + 1

    def signed(self, sign, at, starts, inside, out):
        """The notes of a sign that stands in the lines `at`, or only before the lines `starts`: the
        lines elsewhere that begin with it. Which of several is meant cannot be told, so all are
        given. A line of the same section is taken for its note only when it is surely written as
        one and comes after the sign; whatever is not sure is said (`doubt`, `unsigned`, `maybe`)."""
        notes = self.notes.get(sign, [])
        apart = not notes and 1 < len(sign) < 5 and sign.isalnum() and not sign.isdecimal()
        if apart and any(letter in self.notes for letter in sign) and sign[0] != sign[1]:
            for letter in dict.fromkeys(sign):  # `ab`: a and b
                self.signed(letter, at, starts, inside, out)
            return
        first, where = min(at or starts), self.at[min(at or starts)]
        own = [note for note in notes if inside(note[0]) and note[0] not in at]
        if at and any(sure and line > max(at) for line, sure in own):
            return
        away = [note for note in notes if not inside(note[0])]
        if not at:  # it stands before a line, which may be a note itself
            away = [note for note in away if note[1]]
            if not away or sign.isdecimal() and self.references:
                return
        elif sign.isdecimal() and self.references:  # a citation, as far as can be told
            away = [note for note in away if note[1] and note[0] > first]
            if not away:
                out.cites[self.of[self.references[-1]][0]] = True
                out.maybe[sign] = True
                return
        if not away:
            (out.doubt if own else out.unsigned)[sign] = where
            return
        several = len(away) + len(own)
        if several > 1 or not away[0][1]:
            out.doubt[sign] = where
        if len(away) > SIGNED:
            out.others.update((self.at[line], True) for line, _sure in away)
            return
        for line, sure in away:
            span = self.whole_note(line, line, UNLINKED)
            out.notes.setdefault(span, several if several > 1 or sure else 0)

    def notes_after(self, number):
        """The sections headed as notes (`Footnotes`, `Abbreviations`) that are not another
        section's own: (the pieces of the next one, those of the others)."""
        own = self.same[self.pieces[number].unit][0]
        around = set(self.above[own] + [own])
        found = [at for at in self.noted if around.issuperset(self.above[at])]
        found = [at for at in found if at != self.pieces[number].unit]
        after = [at for at in found if at > self.pieces[number].unit][:1]
        others = [n for at in found if at not in after for n in self.of[at]]
        return [n for at in after for n in self.of[at]], others

    def beside(self, number):
        """The passages before and after a piece, where a text was cut and no heading stands."""
        piece = self.pieces[number]
        if piece.parts == 1 and self.headed:
            return []
        near = [n for n in (number + 1, number - 1) if 0 <= n < len(self.pieces)]
        return [n for n in near if not self.headed or self.pieces[n].unit == piece.unit]

    def siblings(self, number):
        """For a short section, (the pieces to print, those to name) of the sections under the same
        heading: a recommendation's exception is often the next recommendation."""
        piece = self.pieces[number]
        unit = self.units[piece.unit]
        if not unit.headed or piece.parts > 1 or self.size(piece.first, piece.last) > SMALL:
            return [], []
        up = self.above[piece.unit][-1:]
        family = self.under[up[0]] if up else range(len(self.units))
        near = [n for at in family for n in self.of[at] if n != number]
        size = 0
        for n in near:
            size += self.size(self.pieces[n].first, self.pieces[n].last)
            if size > AROUND:
                break
        else:
            return near, []
        level = [at for at in family if self.above[at][-1:] == up]
        here = level.index(piece.unit)
        shown = []
        for at in level[max(0, here - 1) : here] + level[here + 1 : here + 2]:
            if self.size(self.units[at].first, self.units[at].last) <= AROUND:
                shown += self.of[at]
        return shown, [n for n in near if n not in shown]

    def below(self, number):
        """(the pieces of the subsections of the section a piece belongs to, whether they are
        short enough to come along)."""
        low = [n for at in self.under[self.same[self.pieces[number].unit][0]] for n in self.of[at]]
        size = 0
        for n in low:
            size += self.size(self.pieces[n].first, self.pieces[n].last)
            if size > WHOLE:
                return low, False
        return low, True

    def over(self, number):
        """The pieces with the lines that stand right under the headings above."""
        ups = [at for up in reversed(self.above[self.pieces[number].unit]) for at in self.same[up]]
        ups = [up for up in ups if self.units[up].on or self.units[up].last > self.units[up].first]
        return [n for up in ups for n in self.of[up]]


# ---------------------------------------------------------------- finding words


def plain(text):
    """A text for comparing: no case, no accents, one form of each sign."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text).casefold())
    return "".join(c for c in text if not unicodedata.combining(c)) if not text.isascii() else text


def two_forms(text):
    """A text for finding words in: with each dash as a space, and with none (`hypo-` at the end of
    a line and `tension` on the next are one word, `beta-blocker` and `betablocker` the same)."""
    text = plain(text)
    apart = re.sub(r"[\s%s]+" % _DASH, " ", text)
    return apart, re.sub(r"\s+", " ", re.sub(r"[%s]+\s*" % _DASH, "", text))


def stem(word):
    """A word without the ending of a plural: words are found by how they begin."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3]
    if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def begins(word):
    """The pattern of a word, or of a number: a number is found whole (`30` is not in `300` nor in
    `30.5`), a word by its beginning."""
    before = r"(?<![^\W_])" if word[0].isalnum() else ""
    if word[0].isdigit():
        before += r"(?<!\d[.,])"
    after = r"(?!\d)(?![.,]\d)" if word[-1].isdigit() else ""
    return re.compile(before + re.escape(stem(word)) + after)


class Word:
    """One word asked for, in both forms."""

    def __init__(self, written):
        self.written = written
        apart, joined = two_forms(written)
        self.parts = [begins(part) for part in apart.split()]
        joined = joined.strip()
        self.joined = begins(joined) if re.search(r"[^\W\d_]", joined) else None

    def within(self, forms):
        apart, joined = forms
        if self.parts and all(part.search(apart) for part in self.parts):
            return True
        return bool(self.joined and self.joined.search(joined))


def words_of(find):
    """The words of one `--find`, without the points and quotes round them."""
    stripped = [word.strip(".,;:!?()[]{}'\"\u201c\u201d\u2018\u2019") for word in find.split()]
    return [Word(word) for word in stripped if re.search(r"\w", word)]


class Find:
    """One `--find`: the pieces that hold all its words, best first, and where each word is."""

    def __init__(self, written, sections, forms):
        self.written = " ".join(written.split())
        self.words = words = words_of(written)
        phrase = " ".join(two_forms(written)[0].split())
        self.apart = [(word.written, []) for word in words]
        scored = []
        for number, own in enumerate(forms):
            here = [word.within(own) for word in words]
            for (_word, held), is_here in zip(self.apart, here):
                if is_here:
                    held.append(number)
            if not any(here):
                continue
            missing = [word for word, is_here in zip(words, here) if not is_here]
            if missing:
                at = sections.pieces[number].unit
                titles = [sections.units[up].title for up in sections.above[at] + [at]]
                over = two_forms(" \n ".join(titles))
                if not all(word.within(over) for word in missing):
                    continue
            scored.append((bool(missing), phrase not in own[0], number))
        self.held = [number for *_score, number in sorted(scored)]

    def rare(self, most):
        """The words that stand in no more than `most` pieces, each with how many."""
        held = [(word, len(there)) for word, (_text, there) in zip(self.words, self.apart)]
        return [(word, count) for word, count in held if 0 < count <= most]


def numbers(found, most=SPANS):
    """`3, 7, 9-12`, of places counted from 0."""
    spans = []
    for number in sorted(set(found)):
        if spans and spans[-1][1] == number - 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    text = ["%d" % (a + 1) if a == b else "%d-%d" % (a + 1, b + 1) for a, b in spans]
    more = " and %d more" % (len(text) - most) if len(text) > most else ""
    return ", ".join(text[:most]) + more


def headings(sections, room):
    """The page's headings with their numbers and lengths, one a line; where they are more than
    `room` characters, the deepest are left out first, and that is said."""
    if not sections.headed:
        what = "pages" if sections.pdf else "passages"
        return (
            "[The page has no headings that can be told: it is read as %d %s, 1-%d. What belongs "
            "together cannot be told either: a limit may stand in any of them.]"
        ) % (
            len(sections.units) if sections.pdf else len(sections.pieces),
            what,
            len(sections.pieces),
        )
    rows = []
    for at, unit in enumerate(sections.units):
        own = sections.of[at]
        size = sections.size(unit.first, unit.last)
        title = sections.title(at) if unit.headed else "(under no heading)"
        if unit.on is not None:
            title += ", going on"
        deep = len(sections.above[at])
        row = "%s[%s] %s (%d)" % ("  " * min(deep, 6), numbers(own), title, size)
        rows.append((deep, row, own))
    deepest = max(deep for deep, _row, _own in rows)
    kept = rows
    while deepest and sum(len(row) + 1 for _deep, row, _own in kept) > room:
        deepest -= 1
        kept = [r for r in rows if r[0] <= deepest]
    out, size, left = [], 0, {n for _deep, _row, own in rows for n in own}
    for _deep, row, own in kept:
        size += len(row) + 1
        if size > room:
            break
        out.append(row)
        left.difference_update(own)
    head = "[Headings: section number, heading, characters]"
    tail = "\n[%d more headings are not listed here: section %s]"
    tail = tail % (len(rows) - len(out), numbers(left, 20)) if left else ""
    return "%s\n%s%s" % (head, "\n".join(out), tail)


# ---------------------------------------------------------------- limits that stand elsewhere


def quoted(text):
    """A line as it is quoted: whole when it is short, else its sentences on limits, as many as there
    is room for, with `...` where it is cut and how many more it holds."""
    if len(text) <= QUOTE * 3 // 4:
        return text
    parts = re.split(r"(?<=[.;!?\])])\s+(?=[^\Wa-z]|[(<>\u2264\u2265])", text)
    marks = [_LIMIT.search(part) or _ABOUT.search(part) for part in map(plain, parts)]
    out, last, more = "", -1, 0
    for number, (part, mark) in enumerate(zip(parts, marks)):
        if not mark and any(marks) or not any(marks) and number:
            continue
        if out and len(out) + len(part) > QUOTE:
            more += 1
            continue
        start = 0
        if len(part) > QUOTE:  # the words round the limit
            start = max(0, (mark.start() if mark else 0) - QUOTE // 3)
            start = part.find(" ", start) + 1 if start else 0
            end = part.rfind(" ", start, start + QUOTE)
            cut = end if end > start else start + QUOTE
            part = part[start:cut] + " ..." * (cut < len(part))
        gap = number > last + 1 or start
        out += " " * bool(out) + "... " * bool(gap and not out.endswith("...")) + part
        last = number
    out += " ..." * (last < len(parts) - 1 and not out.endswith("..."))
    return out + (" (%d more in this line)" % more if more else "")


class Limits:
    """The lines of a page that read like a limit on use and are not printed: a figure is never
    given without a word of them. Told by their words, or by the heading they stand under."""

    def __init__(self, sections, printed, finds, hits):
        self.sections, self.printed = sections, printed
        half = max(3, len(sections.pieces) // 2)  # a word of half the page tells no line apart
        self.words = [pair for find in finds for pair in find.rare(half)]
        self.titles, self.found, self.given, seen, counts = {}, [], set(), set(), {}
        self.roots = sum(unit.headed and not up for unit, up in zip(sections.units, sections.above))
        for line in range(len(sections.lines)):
            if line in printed or line in self.given:
                continue
            at = sections.at[line]
            said = self.read(line, sections.pieces[at].unit)
            if said is None:
                continue
            text, weak = said
            title = self.title(sections.pieces[at].unit)
            if (title, text) in seen:  # the head of each page of a PDF
                continue
            seen.add((title, text))
            counts[at] = counts.get(at, 0) + 1
            near = min([abs(at - hit) for hit in hits] or [0])
            order = (-self.shared(line), weak, counts[at] // 3, near, line)
            self.found.append((order, at, line, title, text))

    @staticmethod
    def reads(text):
        low = plain(text)
        return bool(_LIMIT.search(low) or _ABOUT.search(low))

    def title(self, at):
        """What a section is called before its quoted lines: its heading and the one above it, since
        a limit under `Dose` is another drug's when `Betadrug` stands above."""
        sections = self.sections
        path = (sections.above[at] + [at])[-2:]
        if len(path) == 2 and self.roots == 1 and not sections.above[path[0]]:
            path = path[1:]  # the title of the whole page
        path = [up for up in path if sections.units[up].headed]
        topic = self.under(at)[0]
        path = path if topic is None or topic in path else [topic] + path[-1:]
        return " > ".join(sections.title(up, 80 if up == topic else 40) for up in path)

    def under(self, at):
        """The nearest heading over a section, or its own, that reads like a limit (`Renal
        impairment`), and whether it does by its words alone. Not one that holds most of the page."""
        if at not in self.titles:
            sections, self.titles[at] = self.sections, (None, False)
            for up in reversed(sections.above[at] + [at]):
                title = plain(sections.units[up].title)
                if not _LIMIT.search(title) and not _ABOUT.search(title):
                    continue
                held = [sections.units[n] for n in {up, *sections.under[up], *sections.same[up]}]
                size = sum(sections.size(unit.first, unit.last) for unit in held)
                if size <= max(AROUND, sections.size(0, len(sections.lines)) // 5):
                    self.titles[at] = (up, bool(_LIMIT.search(title)))
                    break
        return self.titles[at]

    def read(self, line, at):
        """(the line, 0 to 2 as it is less plainly a limit), or None."""
        sections = self.sections
        unit, text = sections.units[at], sections.lines[line]
        topic, sure = self.under(at)
        own = sections.head_of(at)
        if own and line <= own[1]:  # a heading: given with the lines under it, if there are any
            if line > unit.first or topic == at and own[1] < unit.last:
                return None
            text, topic = unit.title, None
        elif sections.wrapped:  # a sentence goes on in the next lines, which are given with it
            for after in range(line + 1, min(line + 4, len(sections.lines))):
                if re.search(r"[.:;]\Z", text) or after in self.printed:
                    break
                if len(text) > QUOTE:
                    text += " ..."
                    break
                more = sections.lines[after]
                if after == line + 1 and not self.reads(text + " " + more[:30]):
                    break  # a limit that begins in the next line is read there
                text += " " + more
                self.given.add(after)
        low = plain(text)
        limit, about = _LIMIT.search(low), _ABOUT.search(low)
        if sections.is_references(line) and (
            _PAPER.search(text) or not limit and _DATED.search(text)
        ):
            return None
        if not (limit or about) and topic is None or not re.search(r"\w", text):
            return None
        weak = 1 if limit or sure or about and re.search(r"\d", text) else 2
        return text, 0 if _PLAINLY.search(low) else weak

    def shared(self, line):
        """How much of the words looked for stands in a line or in the headings over it: the fewer
        sections hold a word, the more it counts."""
        if not self.words:
            return 0
        sections = self.sections
        at = sections.pieces[sections.at[line]].unit
        titles = [sections.units[up].title for up in sections.above[at] + [at]]
        forms = two_forms(" \n ".join(titles + [sections.lines[line]]))
        return sum(1 / count for word, count in self.words if word.within(forms))

    def text(self, room):
        """The quoted lines, in the page's order, within `room`, and the sections of the others."""
        if not self.found:
            return "[No line that is not printed reads like a limit on use, as far as words tell]"
        head = (
            "[Elsewhere on the page, lines that read like a limit on use, by section. Open the section "
            "of each that may bear on your figure, and use none as it stands here. Told by English "
            'words, so there may be others; "..." is a cut:]'
        )
        kept, rest, full, named = [], [], False, set()
        room -= len(head) + 300  # for the last line
        for _order, at, line, title, text in sorted(self.found):
            struck = "(struck out) " if self.sections.open_at[line] else ""
            row = struck + ("" if full else quoted(text))
            full = full or len(row) + 12 + len(title) * (at not in named) > room
            if full:
                rest.append(at)
            else:
                room -= len(row) + 12 + len(title) * (at not in named)
                named.add(at)
                kept.append((line, at, title, row))
        out = [head] * bool(kept)
        for _line, at, title, row in sorted(kept):
            out.append("[%d%s] %s" % (at + 1, " " + title if title and at in named else "", row))
            named.discard(at)
        if rest:
            out.append(
                "[The room for such lines is full: %d %s NOT quoted, in section %s]"
                % (len(rest), "more are" if kept else "are", numbers(rest, 20))
            )
        return "\n".join(out)


# ---------------------------------------------------------------- what is printed


class Printed:
    """What is chosen for printing within the room there is, and what is left out: `left`, what
    belongs to it or holds the words; `others`, what it links to and what stands beside it or over
    it; `cited`, lists of references; `unsigned`, `doubt` and `maybe` as in `Points`."""

    def __init__(self, sections, room):
        self.sections, self.room = sections, room
        self.chosen, self.noted, self.queue = {}, {}, []
        self.left, self.others, self.cited = {}, {}, {}
        self.unsigned, self.doubt, self.maybe = {}, {}, {}

    def fits(self, text):
        if len(text) + 2 > self.room:
            return False
        self.room -= len(text) + 2
        return True

    def add(self, number, over=False):
        """A piece, if it fits, with the notes it points to; what else belongs to it waits for
        `follow`. `over`: it is printed for the lines under a heading above, not for itself."""
        if number in self.chosen:
            return True
        text = self.sections.print_piece(number)
        if not self.fits(text):
            self.left[number] = True
            return False
        self.chosen[number] = [(text, None)]
        spans, heads = self.shown_with(number)
        points = self.sections.points(spans)
        for head in heads:  # a sign there has another note than the same sign in the section
            points.join(self.sections.points([head]))
        for (first, last), several in points.notes.items():
            self.note(number, first, last, several)
        self.name_all(points)
        self.queue.append((number, points, over))
        return True

    def shown_with(self, number):
        """The lines printed with a piece, [first, last] each: (its own and the rows over a table
        that goes on; the headings over it that stand in its name, whose signs hold for it too)."""
        sections = self.sections
        piece = sections.pieces[number]
        spans = [(piece.first, piece.last)]
        spans += [(row, row) for row in sections.table_rows(piece)]
        heads = []
        for up in sections.above[piece.unit] + sections.same[piece.unit][:1]:
            head = sections.head_of(up)
            heads += [head] if head and head[0] < piece.first else []
            if len(sections.units[up].title) > NAME:  # shown cut
                self.others[sections.of[up][0]] = True
        return spans, heads

    def name_all(self, points):
        self.others.update(points.others)
        self.cited.update(points.cites)
        self.maybe.update(points.maybe)
        for kept, new in ((self.unsigned, points.unsigned), (self.doubt, points.doubt)):
            for sign, at in new.items():
                kept.setdefault(sign, set()).add(at)

    def note(self, number, first, last, several):
        """A note that a piece points to, if it fits. `several`: how many lines begin with its sign;
        0 for a line that is not surely written as a note."""
        sections = self.sections
        at = sections.at[first]
        if at in self.chosen or any(a <= first and last <= b for a, b in self.noted):
            return
        which = ", one of %d lines with its sign: which is meant is not told" % several
        title = sections.title(sections.pieces[at].unit)
        text = "[%s to section %d, from section %d%s%s]\n%s" % (
            "a note" if several else "perhaps a note",
            number + 1,
            at + 1,
            " (%s)" % title if title else "",
            which if several > 1 else "",
            sections.text_of(first, last),
        )
        if (first, last) in sections.cut_notes:
            end = sections.at[sections.cut_notes[(first, last)]]
            text += "\n[the note goes on, not printed, in section %s]" % numbers(range(at, end + 1))
        if not self.fits(text):
            self.left[at] = True
            return
        self.others[at] = True  # what else its section says
        self.noted[(first, last)] = True
        self.chosen[number].append((text, at))
        points = sections.points([(first, last)], note=True)  # it may point on: that is named
        for start, _end in points.notes:
            self.others[sections.at[start]] = True
        self.others.update(points.shown)
        self.name_all(points)

    def follow(self):
        """What belongs to each piece printed so far, printed or named, and so on."""
        sections = self.sections
        while self.queue:
            number, points, over = self.queue.pop(0)
            here = sections.pieces[number].unit
            unit = sections.units[here]
            notes, more = sections.notes_after(number)
            size = sum(
                sections.size(sections.pieces[n].first, sections.pieces[n].last) for n in notes
            )
            for at in points.shown:
                self.add(at)
            for at in notes:
                if size <= AROUND:
                    self.add(at)
                else:
                    self.left[at] = True
            self.others.update((at, True) for at in more)
            for at in () if over else sections.under[sections.same[here][0]]:
                self.others.update((n, True) for n in sections.of[at])
            for at in unit.rest:
                self.others.update((n, True) for n in sections.of[at])
            for at in sections.same[here]:
                rest = self.left if unit.headed else self.others
                rest.update((n, True) for n in sections.of[at])
            if sections.pdf:
                self.others.update((n, True) for n in range(len(sections.pieces)))

    def belonging(self, hits):
        """What belongs to the sections that hold the words (the module's own words, 2 to 6)."""
        sections = self.sections
        self.follow()
        for hit in hits:
            for at in sections.same[sections.pieces[hit].unit]:
                if len(sections.of[at]) == 1:
                    self.add(sections.of[at][0])
        for hit in hits:
            for number in sections.beside(hit):
                self.add(number)
        self.follow()
        for hit in hits:
            near, rest = sections.siblings(hit)
            for number in near:
                self.add(number)
            self.others.update((number, True) for number in rest)
        self.follow()
        for hit in hits:
            low, along = sections.below(hit)
            for number in low:
                if along:
                    self.add(number)
                else:
                    self.left[number] = True
        self.follow()
        for hit in hits:
            for number in sections.over(hit):
                piece = sections.pieces[number]
                if sections.size(piece.first, piece.last) <= ABOVE:
                    self.add(number, over=True)
                else:
                    self.others[number] = True
        self.follow()

    def text(self):
        """What was chosen, in the page's order; a note whose own section is printed as well is
        not printed twice."""
        out = []
        for number in sorted(self.chosen):
            out.append("\n".join(t for t, at in self.chosen[number] if at not in self.chosen))
        return "\n\n".join(out)

    def lines(self):
        """The lines of the page that are printed, or stand in the name of what is."""
        spans = [span for n in self.chosen for kept in self.shown_with(n) for span in kept]
        return {line for a, b in spans + list(self.noted) for line in range(a, b + 1)}

    def said(self, limit):
        """The lines that name what is not printed: every section, and each sign not settled."""
        most, out = SPANS if limit >= 16000 else 20, []
        left = [number for number in self.left if number not in self.chosen]
        if left:
            out.append(
                "[Belongs to what is printed or holds the words, and is NOT printed: section %s. "
                "Read on with --section N]" % numbers(left, most)
            )
        others = [n for n in self.others if n not in self.chosen and n not in self.left]
        if others:
            out.append(
                "[Linked from what is printed, or beside it or above it, and not printed: section "
                "%s]" % numbers(others, most)
            )
        cited = [number for number in self.cited if number not in self.chosen]
        if cited:
            out.append("[Its references are not printed: section %s]" % numbers(cited, 20))
        if self.maybe:
            named = [numbers([int(sign) - 1 for sign in self.maybe if sign.isdecimal()], 20)]
            named += [sign for sign in self.maybe if not sign.isdecimal()][:12]
            out.append(
                "[Raised signs taken for references, though one may be a footnote: %s]"
                % ", ".join(filter(None, named))
            )
        if self.unsigned:
            out.append(
                "[NO NOTE FOUND on this page for the sign %s: what it says of the figure beside it "
                "is not known]" % self.signs(self.unsigned)
            )
        if self.doubt:
            out.append(
                "[NOTE NOT CERTAIN for the sign %s: several lines begin with it, or one that may be "
                "of a list]" % self.signs(self.doubt)
            )
        count = len(self.sections.pieces)
        if len(self.chosen) == count:
            return out + ["[All of the page is printed]"]
        rest = set(range(count)).difference(self.chosen, left, others, cited)
        named = "; the rest is section " + numbers(rest, most) if rest else ""
        out.append(
            "[Not the whole page: %d of its %d sections, at most %d characters at a time%s. A limit, "
            "a maximum, an exception or a condition of a figure may stand in another section: see "
            "the headings, then --section N or other words]"
            % (len(self.chosen), count, limit, named)
        )
        return out

    @staticmethod
    def signs(kept):
        """`* (section 1, 4), a (section 2)`."""
        named = ["%s (section %s)" % (sign, numbers(at, 5)) for sign, at in kept.items()]
        more = " and %d more" % (len(named) - 12) if len(named) > 12 else ""
        return ", ".join(named[:12]) + more


def said_of(find, printed, short):
    """What the reader says of one `--find`: where its words stand, or that they were not found."""
    if find.held:
        there = [number for number in find.held if number in printed.chosen]
        gone = [number for number in find.held if number not in printed.chosen]
        text = '"%s": in section %s' % (find.written, numbers(find.held, 30))
        if gone and there:
            text += "; NOT printed, for want of room: %s" % numbers(gone, 30)
        elif gone:
            text += "; none printed, for want of room"
        return "[%s]" % text
    text = '[NOT FOUND: "%s". No section holds all of these words' % find.written
    if len(find.apart) > 1:
        apart = ["%s: %s" % (word, numbers(at, 8) or "nowhere") for word, at in find.apart[:8]]
        text += "; each alone, by section: %s" % "; ".join(apart)
    if short:
        return text + ".]"
    return text + (
        ". This does not show that the page lacks the fact: it may use other words, another "
        "spelling or a table's own terms. Search again with other words, or read the whole page, "
        "before you say that the place could not be found.]"
    )


def look(page, finds, asked, limit, part=False):
    """The text printed for a page (its `model`): the headings, and the sections that hold the
    words of `finds` or have the numbers `asked`. `part`: the page itself was read only in part."""
    sections = Sections(page)
    size = sections.size(0, len(sections.lines))
    short = bool(finds) and size <= SHORT
    forms = [
        two_forms("\n".join(sections.lines[piece.first : piece.last + 1]))
        for piece in (sections.pieces if finds else [])
    ]
    found = [Find(find, sections, forms) for find in finds]
    wrong = [number for number in asked if not 0 <= number < len(sections.pieces)]
    hits = [number for number in asked if number not in wrong]
    for step in range(max([len(find.held) for find in found] or [0])):
        hits += [find.held[step] for find in found if step < len(find.held)]
    hits = list(dict.fromkeys(hits))
    top = []
    if finds and not short:
        top.append(headings(sections, min(HEADINGS, limit // 4)))
    if wrong:
        top.append("[No section %s: the page has 1-%d]" % (numbers(wrong), len(sections.pieces)))
    printed = Printed(sections, 0)
    told = sum(len(text) + 1 for text in top + [said_of(find, printed, short) for find in found])
    quotes = min(QUOTED, limit // 8)
    # 350: what is not printed of one search, by number
    printed.room = limit - told - 350 * len(found) - RESERVE - quotes
    if short:
        for number in range(len(sections.pieces)):
            printed.chosen[number] = [(sections.print_piece(number), None)]
        printed.unsigned = {
            sign: {at}
            for sign, at in sections.points([(0, len(sections.lines) - 1)]).unsigned.items()
        }
    else:
        taken = []
        for number in hits:
            if printed.add(number):
                taken.append(number)
                piece = sections.pieces[number]
                if piece.parts > 1:  # what holds for all of a section is said where it begins
                    printed.add(sections.of[piece.unit][0])
        printed.belonging(taken)
    top += [said_of(find, printed, short) for find in found]
    if part:
        top.append(
            "[Only a part of this page could be read: what is not found here may stand in the rest]"
        )
    if short:
        end = printed.said(limit)[:-1] + ["[The page is short: all of it is printed]"]
        return "\n".join(top + end) + "\n\n" + printed.text()
    end = printed.said(limit)
    body = [printed.text()] if printed.chosen else []
    if body and len(printed.chosen) < len(sections.pieces):
        used = sum(len(text) + 2 for text in top + body + end) + 2
        limits = Limits(sections, printed.lines(), found, list(printed.chosen))
        end.insert(0, limits.text(min(quotes, limit - used)))
    return "\n\n".join(["\n".join(top)] * bool(top) + body + ["\n".join(end)])
