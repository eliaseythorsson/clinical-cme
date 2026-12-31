# SPDX-License-Identifier: MIT
"""The sections of a page that hold the words asked for (issue #927, ADR 0038). The shell reader
(`fetch_source.py`) loads this file from beside it when it is given `--find` or `--section`, and
sets `T` to its own names. Python 3.8+, standard library only; nothing here asks the network.

**What it guards against.** A helper that sees a figure without the limit, the condition or the
footnote printed elsewhere on the page, or a dose that is struck out as one in force. So a section
is never cut to the lines round the words, and **whatever belongs to what is printed and is left
out is named by its number**.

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
   the page, by a link or by a sign (`*`, `^a`, `^a,b`, `^(a)`) with which a line begins. Where
   several lines begin with the sign, all are printed and said to be several; a sign without a note
   is said to have none. The next section headed as notes, and the tables and boxes it links to;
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
LEAST = 4000  # the least a caller may set it to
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
TITLE = 100  # characters of a heading shown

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
_SYMBOL = "*\u2020\u2021\u00a7\u00b6"
_SYMBOLS = re.compile(r"\*{1,3}|\u2020{1,3}|\u2021{1,3}|\u00a7{1,2}(?!\s*\d)|\u00b6{1,2}")
_ITEM = (
    r"(?:[0-9]{1,3}|[a-zA-Z]{1,2}|\*{1,3}|\u2020{1,3}|\u2021{1,3}|\u00a7{1,2}|\u00b6{1,2}|#{1,2})"
)
_ITEMS = r"[(\[]?%s(?:\s*[,;\u2013-]\s*%s|[ ]%s(?![\w])){0,9}[)\]]?" % (_ITEM, _ITEM, _ITEM)
_RAISED = re.compile(_ITEMS + r"\Z")  # what stands raised, when it can be a sign or several
_NO_SIGN = frozenset(["st", "nd", "rd", "th", "tm", "sm", "er", "re"])  # 1st, a trade mark
_IN_TEXT = re.compile(r"\^([(\[]?%s(?:[,;]%s){0,9}[)\]]?)(?![0-9a-zA-Z])" % (_ITEM, _ITEM))
# how a note begins: with a raised sign, a sign in brackets, a letter and a point, a symbol
_NOTE_LINE = re.compile(
    r"(?:\^(%s)(?![0-9a-zA-Z])|([(\[]%s[)\]])|([a-zA-Z])[.):](?=\s)|([a-z])(?=\s(?:\|\s)?[A-Z(<>=0-9])"
    r"|((?:[%s]{1,3}\s*,?\s*)+))[\s:.)|\]]*(?=\S|\Z)" % (_ITEMS, _ITEMS, re.escape(_SYMBOL))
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
    `cites` (pieces of a list of references) and `unsigned` (signs without a note)."""

    def __init__(self):
        self.notes, self.shown, self.others, self.cites, self.unsigned = {}, {}, {}, {}, {}


# ---------------------------------------------------------------- a page as lines and sections


def model(page, end=None):
    """The page as {"lines", "units": [title, level, first, last, headed, under, on, rest] (`Unit`),
    "tables": [first, last, last of its head], "refs": [[line, place]], "signs": [[line, raised
    text, places it links to, whether it may be a power]], "cites": lines that cite a list of
    references, "struck": [first, last], "places": {name: [first, last]}, "pdf"}. Every line of the
    page is in one section. Whatever goes wrong with the markup, the page's text is still read, as passages."""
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
    signs = [
        [number, found[1], [], bool(re.search(r"(?:10|[a-z])\Z", line[: found.start()]))]
        for number, line in enumerate(lines)
        for found in _IN_TEXT.finditer(line)
        if found.start()
    ]
    empty = {name: [] for name in ("tables", "refs", "cites", "struck")}
    return dict(empty, lines=lines, units=units, signs=signs, places={}, pdf=pdf)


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
        self.table, self.loose, self.boxed = None, [], {}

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

    def back(self, outer, sure):
        """A box with a heading in it has ended: what follows goes on with the section before it.
        Not where the box holds headings alone: then the text after it is theirs."""
        now = self.units[-1]
        inner = now.on or now
        if inner is outer:
            return
        if not sure or len(self.lines) - now.first < 2:
            self.loose.append((outer, now, len(self.lines)))
            return
        self.settle_loose()
        on = Unit(outer.title, outer.level, len(self.lines), headed=outer.headed, on=outer)
        now.rest.append(on)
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
    named = {}
    for number, (first, last) in sorted(page.places.items()):
        if first < len(lines):
            span = [first, min(max(first, last if last is not None else first), len(lines) - 1)]
            named.setdefault(places[number], span)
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
        "pdf": False,
    }


# ---------------------------------------------------------------- the numbered pieces


def items_of(text):
    """The signs of a raised part or of a note's beginning: `a,b`, `(1)`, `1-3`, `*\u2020`."""
    out = []
    for part in re.split(r"[,;\s]+", text.strip("()[] ")):
        ends = re.match(r"(\d{1,3}|[a-zA-Z])[\u2013-](\d{1,3}|[a-zA-Z])\Z", part)
        if ends and ends[1].isdigit() == ends[2].isdigit():
            first, last = [int(e) if e.isdigit() else ord(e) for e in ends.groups()]
            if 0 < last - first < 20:
                out += [str(n) if ends[1].isdigit() else chr(n) for n in range(first, last + 1)]
                continue
        found = re.findall(_ITEM, part)
        out += [item for item in found if item.lower() not in _NO_SIGN]
    return out


class Sections:
    """A page's sections, numbered from 1, and what belongs to each."""

    def __init__(self, page):
        self.lines, self.pdf = page["lines"], page["pdf"]
        self.tables, self.places = page["tables"], page["places"]
        self.table_starts = [table[0] for table in self.tables]
        by_line = lambda kept: sorted(kept, key=lambda entry: entry[0])  # noqa: E731
        self.refs, self.raised = by_line(page["refs"]), by_line(page["signs"])
        self.cites = by_line(page["cites"])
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
        self.signs = {}  # a note's sign: the lines that begin with it
        for number, line in enumerate(self.lines):
            found = _NOTE_LINE.match(line)
            if found and not self.is_references(number):
                items = items_of(next(group for group in found.groups() if group))
                if found[1] or found[5]:  # `^a Not at night. ^b Halve it.`: several notes in one
                    for _line, text, _targets, power in self.within(self.raised, number, number):
                        items += items_of(text) if _RAISED.match(text) and not power else []
                    items += _SYMBOLS.findall(line)
                for item in dict.fromkeys(items):
                    self.signs.setdefault(item, []).append(number)
        self.references = [at for at in headed if _REFERENCES.match(self.units[at].title)]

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

    def title(self, at):
        """A section's heading as it is shown; one that is struck out is said to be."""
        unit = self.units[at]
        struck = "(struck out) " if unit.title and self.open_at[unit.first] else ""
        return struck + unit.title[:TITLE]

    def name(self, number):
        """`Dosing > Renal impairment, part 2 of 3`, of the piece at `number`."""
        piece = self.pieces[number]
        unit, path = self.units[piece.unit], self.above[piece.unit][-3:] + [piece.unit]
        path = " > ".join(title for title in map(self.title, path) if title)
        if not path and self.headed:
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

    def lead_of(self, piece):
        """For a passage that begins inside a table: the lines before the table, its caption, the
        rows of its head, the row that names the group, and the rows that the first row refers to
        (`[as above]`)."""
        near = bisect.bisect_left(self.table_starts, piece.first) - 1
        if near < 0 or self.tables[near][1] < piece.first:
            return ""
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
        text = "\n".join(self.text_of(row, row) for row in sorted(set(kept)))
        if len(text) > LEAD:
            text = text[:LEAD] + " [cut: the rest is in section %d]" % (self.at[first] + 1)
        return "[the table goes on; its caption and first rows:]\n%s\n[and further down:]\n" % text

    def print_piece(self, number):
        piece, name = self.pieces[number], self.name(number)
        head = "[section %d%s]" % (number + 1, ": " + name if name else "")
        near = bisect.bisect_right(self.table_starts, piece.last) - 1
        on = near >= 0 and self.tables[near][1] > piece.last
        tail = "\n[the table goes on in section %d]" % (number + 2) if on else ""
        return "%s\n%s%s%s" % (
            head,
            self.lead_of(piece),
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

    def points(self, first, last):
        """What these lines point to elsewhere on the page (`Points`)."""
        out = Points()
        linked = [place for _line, place in self.within(self.refs, first, last)]
        for place in dict.fromkeys(linked):
            self.linked(place, first, last, out)
        for _line, place in self.within(self.cites, first, last):
            if place in self.places:
                out.cites[self.at[self.places[place][0]]] = True
            for at in self.references[-1:]:
                out.cites[self.of[at][0]] = True
        settled, signs = set(), {}
        for _line, text, targets, power in self.within(self.raised, first, last):
            if targets:
                settled.update(items_of(text))
            elif _RAISED.match(text):
                for item in items_of(text):
                    signs[item] = signs.get(item, True) and power
        for sign in _SYMBOLS.findall("\n".join(self.lines[first : last + 1])):
            signs[sign] = False
        for sign, power in signs.items():
            if sign not in settled:
                self.signed(sign, power, first, last, out)
        return out

    def linked(self, place, first, last, out):
        """What a link in the lines `first` to `last` leads to."""
        start, end = self.places[place]
        if first <= start <= last:
            return
        if _CITED.match(place) or self.is_references(start):
            out.cites[self.at[start]] = True
            return
        unit = self.unit_at(start)
        heading = unit.headed and start == unit.first
        near = bisect.bisect_left(self.table_starts, start)
        table = near < len(self.tables) and self.table_starts[near] <= end
        while not heading and end < unit.last and end - start < 3:
            if re.search(r"[^\W\d_]{2}", " ".join(self.lines[start : end + 1])):
                break
            end += 1  # the place holds the note's sign alone: the words come after it
        if heading and _SHOWN.match(unit.title):
            out.shown[self.at[start]] = True
        elif not heading and self.size(start, end) <= (WHOLE if table else NOTE):
            out.notes[(start, end)] = 1
        else:
            out.others[self.at[start]] = True

    def signed(self, sign, power, first, last, out):
        """The notes of a sign: the lines elsewhere that begin with it. Which of several is meant
        cannot be told, so all are given; those of the same section stand for the rest."""
        lines = self.signs.get(sign, [])
        if not lines and len(sign) == 2 and sign.isalpha():  # `ab`: a and b
            for letter in sign:
                self.signed(letter, power, first, last, out)
            return
        if any(first <= line <= last for line in lines):
            return
        if not lines:
            if sign.isdigit() and self.references:  # a citation, as far as can be told
                out.cites[self.of[self.references[-1]][0]] = True
            elif not power:
                out.unsigned[sign] = True
            return
        if len(lines) > SIGNED:
            out.others.update((self.at[line], True) for line in lines)
            return
        for line in lines:
            alone = not re.search(
                r"[^\W\d_]{2}", self.lines[line]
            )  # its words are on the next line
            end = line + 1 if alone and line < self.unit_at(line).last else line
            out.notes.setdefault((line, end), len(lines))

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
        words = words_of(written)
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
        rows.append((deep, row))
    deepest = max(deep for deep, _row in rows)
    kept = rows
    while deepest and sum(len(row) + 1 for _deep, row in kept) > room:
        deepest -= 1
        kept = [r for r in rows if r[0] <= deepest]
    out, size = [], 0
    for _deep, row in kept:
        size += len(row) + 1
        if size > room:
            break
        out.append(row)
    left = len(rows) - len(out)
    head = "[Headings: section number, heading, characters]"
    tail = "\n[%d more headings are not listed here]" % left if left else ""
    return "%s\n%s%s" % (head, "\n".join(out), tail)


# ---------------------------------------------------------------- what is printed


class Printed:
    """What is chosen for printing within the room there is, and what is left out: `left`, what
    belongs to it or holds the words; `others`, what it links to and what stands beside it or over
    it; `cited`, lists of references; `unsigned`, signs whose note was not found."""

    def __init__(self, sections, room):
        self.sections, self.room = sections, room
        self.chosen, self.noted, self.queue = {}, {}, []
        self.left, self.others, self.cited, self.unsigned = {}, {}, {}, {}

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
        piece = self.sections.pieces[number]
        points = self.sections.points(piece.first, piece.last)
        for (first, last), several in points.notes.items():
            self.note(number, first, last, several)
        self.name_all(number, points)
        self.queue.append((number, points, over))
        return True

    def name_all(self, number, points):
        self.others.update(points.others)
        self.cited.update(points.cites)
        for sign in points.unsigned:
            self.unsigned.setdefault(sign, number)

    def note(self, number, first, last, several):
        sections = self.sections
        at = sections.at[first]
        if at in self.chosen or (first, last) in self.noted:
            return
        which = ", one of %d lines with its sign: which is meant is not told" % several
        text = "[a note to section %d, from section %d%s]\n%s" % (
            number + 1,
            at + 1,
            which if several > 1 else "",
            sections.text_of(first, last),
        )
        if not self.fits(text):
            self.left[at] = True
            return
        self.noted[(first, last)] = True
        self.chosen[number].append((text, at))
        points = sections.points(first, last)  # a note may point on: that is named
        for start, _end in points.notes:
            self.others[sections.at[start]] = True
        self.others.update(points.shown)
        self.name_all(number, points)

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

    def said(self):
        """The lines that name what is not printed."""
        out = []
        left = [number for number in self.left if number not in self.chosen]
        if left:
            out.append(
                "[Belongs to what is printed or holds the words, and is NOT printed: section %s. "
                "Read on with --section N]" % numbers(left)
            )
        others = [n for n in self.others if n not in self.chosen and n not in self.left]
        if others:
            out.append(
                "[Linked from what is printed, or beside it or above it, and not printed: section "
                "%s]" % numbers(others)
            )
        cited = [number for number in self.cited if number not in self.chosen]
        if cited:
            out.append("[Its references are not printed: section %s]" % numbers(cited))
        if self.unsigned:
            signs = ["%s (section %d)" % (sign, at + 1) for sign, at in self.unsigned.items()]
            more = " and %d more" % (len(signs) - 12) if len(signs) > 12 else ""
            out.append(
                "[NO NOTE FOUND on this page for the sign %s%s: what it says of the figure beside it "
                "is not known]" % (", ".join(signs[:12]), more)
            )
        return out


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
    printed.room = limit - told - 350 * len(found) - RESERVE  # 350: what is not printed, by number
    if short:
        for number in range(len(sections.pieces)):
            printed.chosen[number] = [(sections.print_piece(number), None)]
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
        top.append("[The page is short: all of it is printed]")
        return "\n".join(top) + "\n\n" + printed.text()
    whole = len(printed.chosen) == len(sections.pieces)
    end = printed.said()
    if whole:
        end.append("[All of the page is printed]")
    else:
        end.append(
            "[Not the whole page: %d of its %d sections, at most %d characters at a time. A limit, "
            "a maximum, an exception or a condition of a figure may stand in another section: see "
            "the headings, then --section N or other words]"
            % (len(printed.chosen), len(sections.pieces), limit)
        )
    body = [printed.text()] if printed.chosen else []
    return "\n\n".join(["\n".join(top)] * bool(top) + body + ["\n".join(end)])
