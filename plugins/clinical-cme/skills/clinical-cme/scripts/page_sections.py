# SPDX-License-Identifier: MIT
"""The sections of a page that hold the words asked for (issue #927, ADR 0038). The shell reader
(`fetch_source.py`) loads this file from beside it when it is given `--find` or `--section`, and
sets `T` to its own names. Python 3.8+, standard library only; nothing here asks the network.

**What it guards against.** A helper that sees a figure without the limit, the condition or the
footnote printed elsewhere on the page. So a section is never cut to the lines round the words, and
what belongs to a section and is not printed is named by its number.

**A page as sections** (`model`): its lines, and which of them belong to which section. A section
runs from one heading to the next, whatever its level. A part of a page without a heading, and a
section longer than WHOLE, is cut into passages of about PASSAGE characters, between two lines and
never inside a table, unless the table alone is longer than WHOLE: then each further passage opens
with the table's first two rows. A PDF's sections are its pages, by their numbers. The sections are
numbered through the page, and a page gives the same numbers every time.

**What is printed** (`look`), the page's order kept, up to a limit that is said:

1. each section that holds all the words of one `--find`: whole, with its tables. Words may stand
   in the headings above it, but one at least in the section itself. With each go the notes it
   points to from elsewhere on the page: by a link, or by a sign (`*`, `^a`) with which a later
   line begins;
2. the next section that is headed as notes, and the tables and boxes it links to;
3. the passages before and after it, where a section, a PDF or a page without headings is in
   passages;
4. where it is a short one (SMALL: one numbered recommendation, one line on a dose), the sections
   beside it under the same heading, when that heading holds no more than AROUND;
5. its subsections, when all of them together are no longer than WHOLE;
6. the lines that stand under the headings above it, before the first subsection.

What of this finds no room is named. A page of at most SHORT characters is printed whole.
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
HEADINGS = 5000  # characters of the list of headings
NOTE = 2500  # a linked note longer than this is named, not printed (a table: WHOLE)
SMALL, AROUND = 1000, 6000  # a section this short is printed with those beside it, up to this
ABOVE = 2000  # lines under a heading above are printed up to this long
RESERVE = 1500  # kept free for the reader's own closing lines
TITLE = 100  # characters of a heading shown

_TOKEN = None  # the signs of a page read for its sections, made from T's when first needed
_REFERENCES = re.compile(
    r"\W*(?:\d+\W+)?(?:references?|bibliography|literature|works cited)\b", re.I
)
_NOTES = re.compile(
    r"\W*(?:\d+\W+)?(?:(?:foot|end|table )?notes?|abbreviations?|legends?|key|explanatory notes)\W*\Z",
    re.I,
)
_SHOWN = re.compile(r"\W*(?:table|box|figure|panel|supplementary table|(?:foot)?notes?)\b", re.I)
_CITED = re.compile(r"(?:cite[_-]?(?:note|ref)|ref-?CR|CR|bibr?|reference)[-_]?\d", re.I)
_SIGN = r"\*{1,3}|\u2020{1,3}|\u2021{1,3}|\u00a7{1,2}|\u00b6{1,2}|\^[0-9a-zA-Z]{1,2}(?![0-9a-zA-Z])"
_NOTE_SIGN = re.compile(_SIGN)
_NOTE_LINE = re.compile(r"(%s)[\s:.)]*(?=\S)" % _SIGN)
_DASH = "\\-\u2010\u2011\u2012\u2013\u2014\u2212"


class Unit:
    """A section: its heading, its level (99 without one) and its lines, `first` to `last`."""

    def __init__(self, title, level, first, last=None, headed=True):
        self.title, self.level, self.first, self.last = title, level, first, last
        self.headed = headed


class Piece:
    """What is printed under one number: a section, or a passage of one."""

    def __init__(self, unit, first, last, part, parts, lead=""):
        self.unit, self.first, self.last = unit, first, last
        self.part, self.parts, self.lead = part, parts, lead


# ---------------------------------------------------------------- a page as lines and sections


def model(page, end=None):
    """The page as {"lines", "units": [title, level, first, last, headed], "tables": [first, last],
    "refs": [[line, place]], "places": {name: [first, last]}, "pdf"}. Every line of the page is in
    one section. Whatever goes wrong with the markup, the page's text is still read, as passages."""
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
        units.append(["page %d" % number if pdf else "", 99, first, len(lines) - 1, False])
    return {"lines": lines, "units": units, "tables": [], "refs": [], "places": {}, "pdf": pdf}


def token():
    """The pattern of the signs: (sign with a number, its number) or (a sign alone)."""
    global _TOKEN
    if _TOKEN is None:
        numbered = "".join((T.HEAD, T.REF, T.PLACE, T.PLACE_END))
        _TOKEN = re.compile(
            "([%s])([%s]{4})|([%s])"
            % (numbered, T.DIGITS, "".join((T.HEAD_END, T.TABLE, T.TABLE_END)))
        )
    return _TOKEN


class _Lines:
    """The lines of a page read with its signs, as they are met."""

    def __init__(self, heads, refs, places):
        self.heads, self.ref_names, self.place_names = heads, refs, places
        self.lines, self.tables, self.refs, self.places = [], [], [], {}
        self.units, self.held, self.table, self.fixed = [Unit("", 99, 0, headed=False)], [], None, 0

    def shown(self):
        return " ".join("".join(self.held).split())

    def flush(self):
        """The line that is being read ends: kept when it shows anything."""
        line, self.held = self.shown(), []
        row = self.table is not None and len(line) <= WHOLE  # a row of a table stays one line
        parts = [line] if row else folded_lines(line)
        self.lines += [part for part in parts if part]

    def head(self, number):
        self.flush()
        level, title = self.heads[number]
        self.units.append(Unit(title, level, len(self.lines)))

    def head_end(self):
        """The heading's words are read: one without any (a picture) begins no section."""
        unit = self.units[-1]
        if unit.title is None:
            unit.title = " ".join(self.lines[unit.first :] + [self.shown()]).strip()
            if not unit.title:
                self.units.pop()

    def sign(self, sign, number):
        if sign == T.HEAD:
            self.head(number)
        elif sign == T.HEAD_END:
            self.head_end()
        elif sign == T.REF:
            self.refs.append([len(self.lines), self.ref_names[number]])
        elif sign == T.PLACE:
            self.places.setdefault(self.place_names[number], [len(self.lines), None, number])
        elif sign == T.PLACE_END:
            place = self.places.get(self.place_names[number])
            if place and place[2] == number:
                place[1] = len(self.lines) - (0 if self.shown() else 1)
        elif sign == T.TABLE:
            self.flush()
            self.table = len(self.lines)
        elif self.table is not None:
            self.flush()
            if len(self.lines) > self.table:
                self.tables.append([self.table, len(self.lines) - 1])
            self.table = None


def from_marks(text, heads, refs, places):
    """The model of a page read with its signs (`_Marked` in fetch_source.py)."""
    page = _Lines(heads, refs, places)
    for line in text.split("\n"):
        at = 0
        for found in token().finditer(line):
            page.held.append(line[at : found.start()])
            at = found.end()
            number = 0
            for digit in found[2] or "":
                number = number * 16 + T.DIGITS.index(digit)
            page.sign(found[1] or found[3], number)
        page.held.append(line[at:])
        page.flush()
    lines, units = page.lines, page.units
    for unit, after in zip(units, units[1:] + [None]):
        unit.last = (after.first if after else len(lines)) - 1
        if unit.title is None:  # its end was never marked: its first line
            unit.title = lines[unit.first] if unit.first <= unit.last else ""
    kept = [u for u in units if u.first <= u.last]
    return {
        "lines": lines,
        "units": [[u.title, u.level, u.first, u.last, u.headed] for u in kept],
        "tables": page.tables,
        "refs": [ref for ref in page.refs if ref[1] in page.places],
        "places": {
            name: [first, max(first, last if last is not None else first)]
            for name, (first, last, _number) in page.places.items()
            if first < len(lines)
        },
        "pdf": False,
    }


# ---------------------------------------------------------------- the numbered pieces


class Sections:
    """A page's sections, numbered from 1, and what belongs to each."""

    def __init__(self, page):
        self.lines, self.pdf = page["lines"], page["pdf"]
        self.tables, self.refs, self.places = page["tables"], page["refs"], page["places"]
        self.table_starts = [first for first, _last in self.tables]
        self.units = [Unit(*unit) for unit in page["units"]]
        self.headed = any(unit.headed for unit in self.units)
        headed = [at for at, unit in enumerate(self.units) if unit.headed]
        self.noted = [at for at in headed if _NOTES.match(self.units[at].title)]
        self.above, self.under = [], []  # of each section: those it lies in, those that lie in it
        path = []
        for at, unit in enumerate(self.units):
            while path and (self.units[path[-1]].level >= unit.level or not unit.headed):
                path.pop()
            self.above.append(list(path[-20:]))
            self.under.append([])
            for up in path[-20:]:
                self.under[up].append(at)
            if unit.headed:
                path.append(at)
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
                self.signs.setdefault(found[1], []).append(number)

    def size(self, first, last):
        return sum(len(line) + 1 for line in self.lines[first : last + 1])

    def is_references(self, line):
        unit = self.units[self.pieces[self.at[line]].unit]
        return bool(_REFERENCES.match(unit.title))

    def cut(self, at):
        """The pieces of one section: itself, or its passages."""
        unit = self.units[at]
        whole = WHOLE if unit.headed or self.pdf else PASSAGE
        if self.size(unit.first, unit.last) <= whole:
            return [Piece(at, unit.first, unit.last, 1, 1)]
        spans, first, size = [], unit.first, 0
        for start, end in self.atoms(unit):
            long = self.size(start, end)
            if start > first and size + long > PASSAGE:
                spans.append((first, start - 1, self.lead_of(first)))
                first, size = start, 0
            size += long
        spans.append((first, unit.last, self.lead_of(first)))
        return [
            Piece(at, start, end, part, len(spans), lead)
            for part, (start, end, lead) in enumerate(spans, 1)
        ]

    def atoms(self, unit):
        """The stretches of a section that a passage does not cut: a table, else a line."""
        line, tables = unit.first, [t for t in self.tables if unit.first <= t[0] <= unit.last]
        for first, last in tables + [[unit.last + 1, unit.last]]:
            for alone in range(line, first):
                yield alone, alone
            last = min(last, unit.last)
            if self.size(first, last) <= WHOLE:
                if first <= last:
                    yield first, last
            else:
                for alone in range(first, last + 1):
                    yield alone, alone
            line = max(line, last + 1)

    def lead_of(self, line):
        """For a passage that begins inside a table: the table's first two rows."""
        for first, last in self.tables:
            if first < line <= last:
                rows = [row for row in range(first, last + 1) if " | " in self.lines[row]][:2]
                return "\n".join(self.lines[row][:1000] for row in rows if row < line)
        return ""

    # ------------------------------------------------------------ what a piece is called

    def name(self, number):
        """`Dosing > Renal impairment, part 2 of 3`, of the piece at `number`."""
        piece = self.pieces[number]
        path = [self.units[up].title for up in self.above[piece.unit][-3:]]
        path = " > ".join(title[:TITLE] for title in path + [self.units[piece.unit].title] if title)
        if piece.parts == 1 or not (path or self.headed):
            return path
        return "%s, part %d of %d" % (path or "before the first heading", piece.part, piece.parts)

    def print_piece(self, number):
        piece, name = self.pieces[number], self.name(number)
        head = "[section %d%s]" % (number + 1, ": " + name if name else "")
        lead = "[the table goes on; its first rows:]\n%s\n[and further down:]\n" % piece.lead
        body = "\n".join(self.lines[piece.first : piece.last + 1])
        return "%s\n%s%s" % (head, lead if piece.lead else "", body)

    # ------------------------------------------------------------ what belongs to a piece

    def notes(self, number):
        """([(first, last line)] of the notes that the piece points to, which stand elsewhere;
        the pieces it links to that hold a table or a box; the other sections it links to)."""
        piece = self.pieces[number]
        notes, shown, others = [], [], []
        linked = [place for line, place in self.refs if piece.first <= line <= piece.last]
        for place in dict.fromkeys(linked):
            if place not in self.places:
                continue
            first, last = self.places[place]
            if piece.first <= first <= piece.last or _CITED.match(place):
                continue
            if self.is_references(first):
                continue
            unit = self.units[self.pieces[self.at[first]].unit]
            heading = unit.headed and first == unit.first
            near = bisect.bisect_left(self.table_starts, first)
            table = near < len(self.tables) and self.table_starts[near] <= last
            words = lambda: re.search(r"[^\W\d_]{2}", " ".join(self.lines[first : last + 1]))  # noqa: E731, B023
            while not heading and last < unit.last and last - first < 3 and not words():
                last += 1  # the place holds the note's sign alone: the words come after it
            if heading and _SHOWN.match(unit.title):
                shown.append(self.at[first])
            elif not heading and self.size(first, last) <= (WHOLE if table else NOTE):
                notes.append((first, last))
            else:
                others.append(self.at[first])
        text = "\n".join(self.lines[piece.first : piece.last + 1])
        for sign in dict.fromkeys(_NOTE_SIGN.findall(text)):
            lines = self.signs.get(sign, [])
            if any(piece.first <= line <= piece.last for line in lines):
                continue
            notes += [(line, line) for line in lines if line > piece.last][:1]
        unique = lambda found: list(dict.fromkeys(found))  # noqa: E731 (a short local helper)
        return unique(notes), unique(shown), unique(others)

    def next_notes(self, number):
        """The pieces of the next section headed as notes (`Footnotes`, `Abbreviations`) that is
        not another section's own."""
        own = self.pieces[number].unit
        around = set(self.above[own] + [own])
        for at in self.noted[bisect.bisect_right(self.noted, own) :]:
            if around.issuperset(self.above[at]):
                return list(self.of[at])
        return []

    def beside(self, number):
        """The passages before and after a piece, where a text was cut and no heading stands."""
        piece = self.pieces[number]
        if piece.parts == 1 and self.headed:
            return []
        near = [n for n in (number + 1, number - 1) if 0 <= n < len(self.pieces)]
        return [n for n in near if not self.headed or self.pieces[n].unit == piece.unit]

    def siblings(self, number):
        """The pieces of the sections under the same heading as a short one: a recommendation's
        exception is often the next recommendation."""
        piece = self.pieces[number]
        up = self.above[piece.unit][-1:]
        if not up or piece.parts > 1 or self.size(piece.first, piece.last) > SMALL:
            return []
        near = [n for at in self.under[up[0]] for n in self.of[at]]
        if self.whole_page(up[0]) or sum(len(self.print_piece(n)) for n in near) > AROUND:
            return []
        return near

    def whole_page(self, at):
        """True for a heading that most of the page lies under: its title, not a section."""
        return len(self.under[at]) * 2 > len(self.units)

    def below(self, number):
        """The pieces of the subsections of the section a piece belongs to; none for the page's
        title when they are too long to be printed."""
        at = self.pieces[number].unit
        low = [n for low in self.under[at] for n in self.of[low]]
        fits = sum(len(self.print_piece(n)) for n in low) <= WHOLE
        return ([] if self.whole_page(at) and not fits else low), fits

    def over(self, number):
        """The pieces with the lines that stand right under the headings above."""
        ups = [up for up in self.above[self.pieces[number].unit]]
        ups = [up for up in ups if self.units[up].last > self.units[up].first]
        return [n for up in reversed(ups) for n in self.of[up]]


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


def numbers(found, most=30):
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
        return "[The page has no headings that can be told: it is read as %d %s, 1-%d.]" % (
            len(sections.units) if sections.pdf else len(sections.pieces),
            what,
            len(sections.pieces),
        )
    rows = []
    for at, unit in enumerate(sections.units):
        own = sections.of[at]
        size = sections.size(unit.first, unit.last)
        title = unit.title[:TITLE] if unit.headed else "(before the first heading)"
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
    """What is chosen for printing within the room there is."""

    def __init__(self, sections, room):
        self.sections, self.room = sections, room
        self.chosen, self.no_room, self.noted, self.others = {}, {}, set(), []

    def fits(self, text):
        if len(text) + 2 > self.room:
            return False
        self.room -= len(text) + 2
        return True

    def add(self, number, notes=False):
        """A piece, if it fits; with `notes`, those it points to as well."""
        if number in self.chosen:
            return True
        text = self.sections.print_piece(number)
        if not self.fits(text):
            self.no_room[number] = True
            return False
        self.chosen[number] = [(text, None)]
        if notes:
            for first, last in self.sections.notes(number)[0]:
                self.note(number, first, last)
        return True

    def note(self, number, first, last):
        at = self.sections.at[first]
        if at in self.chosen or (first, last) in self.noted:
            return
        lines = "\n".join(self.sections.lines[first : last + 1])
        text = "[a note to section %d, from section %d]\n%s" % (number + 1, at + 1, lines)
        if self.fits(text):
            self.noted.add((first, last))
            self.chosen[number].append((text, at))
        else:
            self.no_room[at] = True

    def belonging(self, hits):
        """What belongs to the sections printed (the module's own words, 2 to 6)."""
        sections = self.sections
        for hit in hits:
            _notes, shown, others = sections.notes(hit)
            self.others += others
            for number in shown + sections.next_notes(hit):
                self.add(number)
        for hit in hits:
            for number in sections.beside(hit):
                self.add(number)
        for hit in hits:
            for number in sections.siblings(hit):
                self.add(number, notes=True)
        for hit in hits:
            low, fits = sections.below(hit)
            for number in low:
                if not fits:
                    self.no_room[number] = True
                else:
                    self.add(number, notes=True)
        for hit in hits:
            for number in sections.over(hit):
                piece = sections.pieces[number]
                if sections.size(piece.first, piece.last) <= ABOVE:
                    self.add(number)
                else:
                    self.others.append(number)

    def text(self):
        """What was chosen, in the page's order; a note whose own section is printed as well is
        not printed twice."""
        out = []
        for number in sorted(self.chosen):
            out.append("\n".join(t for t, at in self.chosen[number] if at not in self.chosen))
        return "\n\n".join(out)


def said_of(find, printed, short):
    """What the reader says of one `--find`: where its words stand, or that they were not found."""
    if find.held:
        there = [number for number in find.held if number in printed.chosen]
        gone = [number for number in find.held if number not in printed.chosen]
        text = '"%s": in section %s' % (find.written, numbers(find.held))
        if gone and there:
            text += "; NOT printed, for want of room: %s" % numbers(gone)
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
        taken = [number for number in hits if printed.add(number, notes=True)]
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
    end = []
    missing = [number for number in printed.no_room if number not in printed.chosen]
    if missing:
        end.append(
            "[Belongs to what is printed or holds the words, and is NOT printed: section %s. "
            "Read on with --section N]" % numbers(missing)
        )
    others = [number for number in printed.others if number not in printed.chosen]
    if others:
        end.append(
            "[What is printed links to section %s, or lies under its heading]" % numbers(others)
        )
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
