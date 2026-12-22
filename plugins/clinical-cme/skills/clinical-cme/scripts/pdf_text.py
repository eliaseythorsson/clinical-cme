# SPDX-License-Identifier: MIT
"""The text of a PDF, for `fetch_source.py` (issue #594, ADR 0038). Python 3.8+, standard
library only. Not a program of its own: the reader loads it when an answer is a PDF.

    text, pages, whole = text_of(raw, tick)

What it reads, and nothing else: the page tree (`/Pages`, `/Kids`, `/Contents`, `/Resources`),
the fonts a page names (`/ToUnicode`, `/Encoding`, the widths) and the drawings a page places
(`Do` of a form). From these it takes the characters each page shows, in the order the page
draws them, however the page or its text is turned: a new line where the text moves down or up,
a space where it moves on along the line, a form feed between two pages. Two figures that touch
but are not one number are told apart: `^` before a raised one (10^9/L), `1 1/2` for a fraction
of small figures, a space between any other two that differ in size or height (a note's number
and the dose after it). A character the file does not name is shown as `LOST` (U+FFFD), one for
a run of them, never left out in silence: `5\ufffd10` is not 510.

What it never does:

- nothing in the file is run, opened or asked for. A PDF's scripts, its actions, its links, its
  attachments, its forms' values and its comments are never looked at; a part the file says
  lies in another file (`/F` on a stream) is not read; no address is ever taken from it;
- a locked file is not opened (`Locked`): there is no key here and none is asked for;
- only two ways of packing are undone: none, and `FlateDecode` without a predictor. A part
  packed another way is passed over, and the outcome says that not all was read.

Bounds. The bytes come under the reader's own cap. From them at most `MAX_STREAM` bytes are
unpacked for one part, and `MAX_INFLATED` are read for all parts together, packed or not,
each use of a part counted again, and with them the bytes of every object read (an object
whose bytes run on, or many objects that share their bytes, spend the same budget); a part
that would unpack to more is cut there, and once it is spent no object is read. The values of
all objects read count too, at most `MAX_VALUES` for the run (a value of one byte, `/` or
`[]`, is held in about a hundred), so what the run keeps, the page dicts included, stays
within them; past it, the budget is spent the same way. An object that cannot be read spends
what was read of it before the fault, and its place is never read again; each entry of a
page's list of parts counts as a value, for each page that names the list. One object
holds at most `MAX_ITEMS` values, nested `MAX_DEPTH` deep; one drawing step at most
`MAX_OPERANDS` values before it; a form inside a form at most `MAX_FORMS` deep; at most
`MAX_PAGES` pages, `MAX_OBJECTS` objects (and names waiting in, and nodes visited by, the
walk of the page tree), `MAX_CODES` kept entries of fonts (codes, widths, named characters
and the table each list of them makes), `MAX_FONTS` kept fonts, `MAX_CACHED` kept values of
objects and `MAX_TEXT` characters, a shown string and a `TJ` step read no further than the
text has room. Every pattern is matched in one pass, and a number longer than `MAX_DIGITS` is
not worked out (a count written as a string is not taken), and an object stream's index
ends at its first entry that is not two whole numbers. Time is the caller's: `tick` is called
at every part and every `TICK` values of a drawing, entries of an index or entries of a list
of parts, and what it raises
ends the work (the reader's deadline).

A file that breaks its own rules costs the page or the font where it does (`FAULTS`), never
the run. `whole` is False when a bound cut the work, a part could not be unpacked, or more of
the shown codes had no character than had one (fonts without a table to Unicode).
"""

import contextlib
import math
import re
import unicodedata
import zlib
from bisect import bisect_right

MAX_STREAM = 8 * 1024 * 1024
MAX_INFLATED = 32 * 1024 * 1024
MAX_ITEMS = 50000
MAX_DEPTH = 32
MAX_OPERANDS = 20000
MAX_FORMS = 8
MAX_PAGES = 5000
MAX_OBJECTS = 200000
MAX_CODES = 400000
MAX_CACHED = 1000000
MAX_VALUES = 1500000
MAX_FONTS = 4096
MAX_TEXT = 2000000
MAX_DIGITS = 32
TICK = 2048

_WS = b"\x00\t\n\x0c\r "
_TOKEN = re.compile(
    rb"[\x00\t\n\x0c\r ]*(?:"
    rb"(?P<name>/[^\x00\t\n\x0c\r ()<>\[\]{}/%]*)"
    rb"|(?P<number>[+-]?(?:\d+\.?\d*|\.\d+))"
    rb"|(?P<open><<|\[)"
    rb"|(?P<close>>>|\])"
    rb"|(?P<hex><[0-9A-Fa-f\x00\t\n\x0c\r ]*>)"
    rb"|(?P<string>\()"
    rb"|(?P<word>[^\x00\t\n\x0c\r ()<>\[\]{}/%]+)"
    rb"|(?P<comment>%[^\r\n]*)"
    rb"|(?P<other>[<>{})])"
    rb")"
)
_IN_STRING = re.compile(rb"[()\\]")
_OBJECT = re.compile(
    rb"(?<![0-9])(\d{1,10})[\x00\t\n\x0c\r ]{1,8}\d{1,5}[\x00\t\n\x0c\r ]{1,8}obj(?![A-Za-z])"
)
_STREAM = re.compile(rb"[\x00\t\n\x0c\r ]{0,8}stream(?:\r\n|\n|\r)")
_END = re.compile(rb"[\x00\t\n\x0c\r ]{0,8}endstream")
_ROOT = re.compile(rb"/Root[\x00\t\n\x0c\r ]{0,8}(\d{1,10})[\x00\t\n\x0c\r ]{1,8}\d{1,5}")
_LOCKED = re.compile(rb"/Encrypt(?![A-Za-z])")
_PAGE = re.compile(rb"/Type[\x00\t\n\x0c\r ]{0,8}/Page(?![A-Za-z])")
_PACKED = re.compile(rb"/ObjStm(?![A-Za-z])")
_IMAGE_END = re.compile(rb"[\x00\t\n\x0c\r ]EI(?![^\x00\t\n\x0c\r ])")
_HASH = re.compile(rb"#([0-9A-Fa-f]{2})")
_ESCAPES = {
    0x6E: b"\n",
    0x72: b"\r",
    0x74: b"\t",
    0x62: b"\b",
    0x66: b"\f",
    0x28: b"(",
    0x29: b")",
    0x5C: b"\\",
}
_BLANK = {0: "", 9: " ", 10: " ", 13: " "}  # codes that show nothing where a font names none
LOST = "\ufffd"  # a character that could not be told, as `evidence_index.py` marks one too
# What a font gives that is no character to print: white space is a space, a soft hyphen the
# hyphen it shows on a page, any other control a character lost.
_CLEANED = dict.fromkeys(list(range(32)) + list(range(127, 160)) + [0xFFFE, 0xFFFF], LOST)
_CLEANED.update({0: None, 0xFEFF: None, 9: " ", 11: " ", 12: " ", 13: " ", 0xAD: "-"})
del _CLEANED[10]


class Locked(Exception):
    """The file is locked (encrypted): nothing of it is read."""


class Malformed(Exception):
    """The file does not hold what a PDF holds at this place."""

    at, values = None, 0  # no `__init__` of its own: a raise stays as cheap as Exception's


class Unparsed(Malformed):
    """An object `parse` could not read: where it stopped (`at`) and how many values it had
    counted by then (`values`)."""

    def __init__(self, why, at, values):
        super().__init__(why)
        self.at, self.values = at, values


# What a file that breaks its own rules can raise: it costs the page or the font, never more.
FAULTS = (
    Malformed,
    ValueError,
    TypeError,
    IndexError,
    KeyError,
    AttributeError,
    OverflowError,
    ZeroDivisionError,
    zlib.error,
)


class Name(str):
    """A PDF name (`/Font`), without its slash."""


class Ref:
    """A reference to an object by its number (`12 0 R`)."""

    __slots__ = ("num",)

    def __init__(self, num):
        self.num = num


def number(token):
    """The number a token writes; 0 for one too long to be worth working out."""
    if len(token) > MAX_DIGITS:
        return 0
    try:
        return int(token)
    except ValueError:
        return float(token)


def name(token):
    """The name of a token `/Name`, with `#41` read as the byte it writes."""
    raw = token[1:]
    if b"#" in raw:
        raw = _HASH.sub(lambda m: bytes([int(m.group(1), 16)]), raw)
    return Name(raw.decode("latin-1"))


def unhex(token):
    """The bytes of a token `<48656C6C6F>`; a last digit alone counts as followed by 0."""
    digits = token[1:-1].translate(None, _WS)
    return bytes.fromhex((digits + b"0" if len(digits) % 2 else digits).decode("ascii"))


def literal(data, pos):
    """(bytes, next position) of a string `(...)` whose opening bracket ends just before
    `pos`: brackets inside it in pairs, a backslash before what it escapes. One pass."""
    found = _IN_STRING.search(data, pos)
    if found is not None and data[found.start()] == 0x29:  # no bracket and no escape inside
        return data[pos : found.start()], found.end()
    out, depth, at, size, view = bytearray(), 1, pos, len(data), memoryview(data)
    while True:  # one buffer, not a part for each bracket: a part costs far more than a byte
        found = _IN_STRING.search(data, at)
        if found is None:  # never closed: the rest is the string
            out += view[at:]
            return bytes(out), size
        here = found.start()
        out += view[at:here]
        mark = data[here]
        at = here + 1
        if mark == 0x28:
            depth += 1
            out += b"("
        elif mark == 0x29:
            depth -= 1
            if not depth:
                return bytes(out), at
            out += b")"
        elif at < size:
            after = data[at]
            if after in _ESCAPES:
                out += _ESCAPES[after]
                at += 1
            elif 0x30 <= after <= 0x37:
                stop = at + 1
                while stop < min(at + 3, size) and 0x30 <= data[stop] <= 0x37:
                    stop += 1
                out.append(int(data[at:stop], 8) & 255)
                at = stop
            elif after == 0x0D:  # a line of the file broken inside the string
                at += 2 if data[at + 1 : at + 2] == b"\n" else 1
            elif after == 0x0A:
                at += 1


def parse(data, pos):
    """(value, next position, values counted) of the one object written at `pos`: a number, a
    name, a string (bytes), a list, a dict, a `Ref`, True, False or None. Not recursive; at
    most MAX_DEPTH deep and MAX_ITEMS values. Raises Malformed."""
    open_, kinds, count = [], [], 0
    while True:
        found = _TOKEN.match(data, pos)
        if found is None:
            raise Unparsed("no object", pos, count)
        kind = found.lastgroup
        token = found.group(kind)
        pos = found.end()
        if kind == "comment":
            continue
        if kind == "open":
            if len(open_) >= MAX_DEPTH:
                raise Unparsed("too deep", pos, count)
            open_.append([])
            kinds.append(token)
            continue
        if kind == "close":
            if not open_ or (token == b">>") != (kinds[-1] == b"<<"):
                raise Unparsed("closed what was not open", pos, count)
            items = open_.pop()
            if kinds.pop() == b"<<":
                keys = items[0::2]
                value = {k: v for k, v in zip(keys, items[1::2]) if isinstance(k, Name)}
            else:
                value = items
        elif kind == "name":
            value = name(token)
        elif kind == "number":
            value = number(token)
        elif kind == "hex":
            value = unhex(token)
        elif kind == "string":
            value, pos = literal(data, pos)
        elif kind == "word" and open_:
            top = open_[-1]
            if token == b"R" and len(top) > 1 and type(top[-2]) is int and type(top[-1]) is int:
                top[-2:] = [Ref(top[-2])]
                continue
            value = {b"true": True, b"false": False}.get(token)
        elif kind == "word" and token in (b"true", b"false", b"null"):
            value = {b"true": True, b"false": False}.get(token)
        else:
            raise Unparsed("not an object", pos, count)
        if not open_:
            return value, pos, count + 1
        count += 1
        if count > MAX_ITEMS:
            raise Unparsed("too many values", pos, count)
        open_[-1].append(value)


# ---- glyph names, for a font that names its characters instead of giving a table to Unicode

_GLYPHS = {
    "space": " ",
    "nbspace": " ",
    "exclam": "!",
    "quotedbl": '"',
    "numbersign": "#",
    "dollar": "$",
    "percent": "%",
    "ampersand": "&",
    "quotesingle": "'",
    "parenleft": "(",
    "parenright": ")",
    "asterisk": "*",
    "plus": "+",
    "comma": ",",
    "hyphen": "-",
    "period": ".",
    "slash": "/",
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "colon": ":",
    "semicolon": ";",
    "less": "<",
    "equal": "=",
    "greater": ">",
    "question": "?",
    "at": "@",
    "bracketleft": "[",
    "backslash": "\\",
    "bracketright": "]",
    "asciicircum": "^",
    "underscore": "_",
    "grave": "`",
    "braceleft": "{",
    "bar": "|",
    "braceright": "}",
    "asciitilde": "~",
    "quoteleft": "\u2018",
    "quoteright": "\u2019",
    "quotedblleft": "\u201c",
    "quotedblright": "\u201d",
    "quotesinglbase": "\u201a",
    "quotedblbase": "\u201e",
    "guillemotleft": "\u00ab",
    "guillemotright": "\u00bb",
    "endash": "\u2013",
    "emdash": "\u2014",
    "bullet": "\u2022",
    "periodcentered": "\u00b7",
    "ellipsis": "\u2026",
    "dagger": "\u2020",
    "daggerdbl": "\u2021",
    "section": "\u00a7",
    "paragraph": "\u00b6",
    "copyright": "\u00a9",
    "registered": "\u00ae",
    "trademark": "\u2122",
    "degree": "\u00b0",
    "plusminus": "\u00b1",
    "multiply": "\u00d7",
    "divide": "\u00f7",
    "minus": "\u2212",
    "mu": "\u00b5",
    "lessequal": "\u2264",
    "greaterequal": "\u2265",
    "notequal": "\u2260",
    "approxequal": "\u2248",
    "infinity": "\u221e",
    "arrowright": "\u2192",
    "arrowleft": "\u2190",
    "arrowup": "\u2191",
    "arrowdown": "\u2193",
    "sterling": "\u00a3",
    "Euro": "\u20ac",
    "yen": "\u00a5",
    "cent": "\u00a2",
    "fi": "fi",
    "fl": "fl",
    "ff": "ff",
    "ffi": "ffi",
    "ffl": "ffl",
    "germandbls": "\u00df",
    "ae": "\u00e6",
    "AE": "\u00c6",
    "oe": "\u0153",
    "OE": "\u0152",
    "oslash": "\u00f8",
    "Oslash": "\u00d8",
    "thorn": "\u00fe",
    "Thorn": "\u00de",
    "eth": "\u00f0",
    "Eth": "\u00d0",
    "dotlessi": "\u0131",
    "onehalf": "\u00bd",
    "onequarter": "\u00bc",
    "threequarters": "\u00be",
    "onesuperior": "\u00b9",
    "twosuperior": "\u00b2",
    "threesuperior": "\u00b3",
    "ordfeminine": "\u00aa",
    "ordmasculine": "\u00ba",
    "sfthyphen": "-",
    "softhyphen": "-",
    "fraction": "\u2044",
    "onethird": "\u2153",
    "twothirds": "\u2154",
    "oneeighth": "\u215b",
    "threeeighths": "\u215c",
    "fiveeighths": "\u215d",
    "seveneighths": "\u215e",
    "perthousand": "\u2030",
    "lessorequalslant": "\u2264",
    "greaterorequalslant": "\u2265",
    "lessorapproxeql": "\u2272",
    "greaterorapproxeql": "\u2273",
    "similar": "\u223c",
    "equivalence": "\u2261",
    "arrowboth": "\u2194",
    "arrowdblright": "\u21d2",
    "radical": "\u221a",
    "summation": "\u2211",
    "increment": "\u2206",
    "minute": "\u2032",
    "second": "\u2033",
    "guilsinglleft": "\u2039",
    "guilsinglright": "\u203a",
    "florin": "\u0192",
    "lslash": "\u0142",
    "Lslash": "\u0141",
    "exclamdown": "\u00a1",
    "questiondown": "\u00bf",
}
_ACCENTS = {
    "acute": "ACUTE",
    "grave": "GRAVE",
    "circumflex": "CIRCUMFLEX",
    "dieresis": "DIAERESIS",
    "tilde": "TILDE",
    "cedilla": "CEDILLA",
    "caron": "CARON",
    "ring": "RING ABOVE",
    "macron": "MACRON",
    "breve": "BREVE",
    "ogonek": "OGONEK",
    "dotaccent": "DOT ABOVE",
    "hungarumlaut": "DOUBLE ACUTE",
}
_GREEK = frozenset(
    [
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "zeta",
        "eta",
        "theta",
        "iota",
        "kappa",
        "lambda",
        "nu",
        "xi",
        "omicron",
        "pi",
        "rho",
        "sigma",
        "tau",
        "upsilon",
        "phi",
        "chi",
        "psi",
        "omega",
    ]
)
_DIGITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
_RAISED_DIGITS = "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
for _at, _digit in enumerate(_DIGITS):
    _GLYPHS[_digit + "superior"] = _RAISED_DIGITS[_at]
    _GLYPHS[_digit + "inferior"] = chr(0x2080 + _at)
# the forms of a figure that are not the figure on its line: `nine.sups`, `two.dnom`
_FORMS = {"sup": "superior", "num": "superior", "inf": "inferior", "sin": "inferior"}
_FORMS.update({"sub": "inferior", "dno": "inferior", "den": "inferior"})

# The two encodings a font may have without naming one. Symbol's: its `m` is a Greek mu and its
# byte 0xb3 is \u2265, so that read as Windows' a dose in micrograms was one in milligrams.
_SYMBOL = {code: chr(code) for code in range(32, 127)}
_SYMBOL.update(
    zip(
        b"\"$'*-@\\^`~",
        "\u2200\u2203\u220b\u2217\u2212\u2245\u2234\u22a5\u203e\u223c",
    )
)
_SYMBOL.update(
    zip(
        range(65, 91),
        "\u0391\u0392\u03a7\u0394\u0395\u03a6\u0393\u0397\u0399\u03d1\u039a\u039b\u039c"
        "\u039d\u039f\u03a0\u0398\u03a1\u03a3\u03a4\u03a5\u03c2\u03a9\u039e\u03a8\u0396",
    )
)
_SYMBOL.update(
    zip(
        range(97, 123),
        "\u03b1\u03b2\u03c7\u03b4\u03b5\u03c6\u03b3\u03b7\u03b9\u03d5\u03ba\u03bb\u03bc"
        "\u03bd\u03bf\u03c0\u03b8\u03c1\u03c3\u03c4\u03c5\u03d6\u03c9\u03be\u03c8\u03b6",
    )
)
_SYMBOL.update(
    zip(
        range(160, 224),
        "\u20ac\u03d2\u2032\u2264\u2044\u221e\u0192\u2663\u2666\u2665\u2660\u2194\u2190\u2191\u2192\u2193"
        "\u00b0\u00b1\u2033\u2265\u00d7\u221d\u2202\u2022\u00f7\u2260\u2261\u2248\u2026\u23d0\u23af\u21b5"
        "\u2135\u2111\u211c\u2118\u2297\u2295\u2205\u2229\u222a\u2283\u2287\u2284\u2282\u2286\u2208\u2209"
        "\u2220\u2207\u00ae\u00a9\u2122\u220f\u221a\u22c5\u00ac\u2227\u2228\u21d4\u21d0\u21d1\u21d2\u21d3",
    )
)
_SYMBOL.update({224: "\u25ca", 229: "\u2211", 242: "\u222b"})
_STANDARD = {  # where Adobe's standard encoding differs from Windows': its 0xb1 is a dash, not \u00b1
    0x27: "\u2019",
    0x60: "\u2018",
    0xA4: "\u2044",
    0xA6: "\u0192",
    0xA8: "\u00a4",
    0xA9: "'",
    0xAA: "\u201c",
    0xAC: "\u2039",
    0xAD: "\u203a",
    0xAE: "fi",
    0xAF: "fl",
    0xB1: "\u2013",
    0xB2: "\u2020",
    0xB3: "\u2021",
    0xB4: "\u00b7",
    0xB7: "\u2022",
    0xB8: "\u201a",
    0xB9: "\u201e",
    0xBA: "\u201d",
    0xBC: "\u2026",
    0xBD: "\u2030",
    0xD0: "\u2014",
}
_PICTURES = re.compile(r"(?:.*\+)?(?:ZapfDingbats|Wingdings|Webdings)", re.I)
_SYMBOLS = re.compile(r"(?:.*\+)?Symbol(?!a)", re.I)
_UNI = re.compile(r"(?:uni([0-9A-F]{4})|u([0-9A-F]{4,6}))\Z")


def glyph(label):
    """The characters a glyph's name stands for, or "": the common names, `uni00E9`, a letter
    with its accent (`eacute`), a Greek letter."""
    label, _dot, form = label.partition(".")  # `a.sc`, `one.oldstyle`
    if form[:3] in _FORMS and label in _DIGITS:
        label += _FORMS[form[:3]]
    if label in _GLYPHS:
        return _GLYPHS[label]
    if len(label) == 1 and label.isascii() and label.isalpha():
        return label
    coded = _UNI.match(label)
    if coded:
        code = int(coded.group(1) or coded.group(2), 16)
        return chr(code) if code < 0x110000 and not 0xD800 <= code < 0xE000 else ""
    letter, accent = label[:1], _ACCENTS.get(label[1:])
    case = "SMALL" if letter.islower() else "CAPITAL"
    try:
        if accent:
            return unicodedata.lookup("LATIN %s LETTER %s WITH %s" % (case, letter, accent))
        if label.lower() in _GREEK and label[1:].islower():
            named = "LAMDA" if label.lower() == "lambda" else label  # as Unicode spells it
            return unicodedata.lookup("GREEK %s LETTER %s" % (case, named))
    except KeyError:
        pass
    return ""


def _base(codec):
    table = {}
    for code in range(32, 256):
        table[code] = bytes([code]).decode(codec, "ignore")
    return table


_BASES = {"MacRomanEncoding": _base("mac_roman")}
_WINDOWS = _base("cp1252")
_BASES["WinAnsiEncoding"] = _WINDOWS
_STANDARD = {**_WINDOWS, **_STANDARD}


class Font:
    """How one font's codes are read: `size` bytes to a code; a code's characters by the
    font's own table to Unicode (`chars`, then the ranges), else by its encoding (`table`;
    None for a font of two-byte codes, which has none); a code's width."""

    def __init__(self):
        self.size, self.chars, self.table = 1, {}, _WINDOWS
        self.los, self.ranges, self.symbol = [], [], False
        self.widths, self.width, self.first = {}, 500, 0

    def ranged(self, code):
        at = bisect_right(self.los, code) - 1
        if at < 0:
            return None
        low, high, base = self.ranges[at]
        if code > high or not base:
            return None
        last = ord(base[-1]) + code - low
        return base[:-1] + chr(last) if last < 0x110000 and not 0xD800 <= last < 0xE000 else ""

    def read(self, data, room):
        """(characters, width in thousandths, codes, spaces, codes without a character) of a
        shown string; it is read no further once more than `room` characters came of it."""
        pairs = range(0, len(data) - 1, 2)
        codes = data if self.size == 1 else ((data[at] << 8) | data[at + 1] for at in pairs)
        out, width, missed, made = [], 0, 0, 0
        chars, table, widths, usual = self.chars, self.table, self.widths, self.width
        for code in codes:
            shown = chars.get(code)
            if shown is None and self.los:
                shown = self.ranged(code)
            if shown is None:
                shown = table.get(code) if table is not None else None
                if shown is None:
                    missed += 1
                    shown = LOST if table is None else _BLANK.get(code, LOST)
            elif self.symbol and "\uf020" <= shown <= "\uf0ff":  # its own codes, as Word names them
                shown = _SYMBOL.get(ord(shown) - 0xF000, LOST)
            out.append(shown)
            width += widths.get(code, usual)
            made += len(shown)
            if made > room:  # a table may give a code many characters
                break
        spaces = data.count(b" ") if self.size == 1 else 0
        count = len(data) if self.size == 1 else len(pairs)  # the codes were never all held
        return "".join(out), width, count, spaces, missed


def _utf16(data):
    if len(data) == 1:
        return chr(data[0])
    return data.decode("utf-16-be", "ignore")


class _Document:
    """The objects of one file and the budgets of one run."""

    def __init__(self, raw, tick):
        self.raw, self.tick = raw, tick
        self.whole = True
        self.inflated = self.codes = self.cached = self.values = 0
        self.cache, self.fonts = {}, {}
        self.where, self.packed, self.packs = {}, {}, {}
        self.broken = set()  # the places of objects that could not be read: never read again
        for found in _OBJECT.finditer(raw):
            if len(self.where) >= MAX_OBJECTS:
                self.whole = False
                break
            self.where[int(found.group(1))] = found.end()
        self.starts = sorted(set(self.where.values()))
        self.owner = {start: num for num, start in self.where.items()}
        for found in _PACKED.finditer(raw):
            num = self.enclosing(found.start())
            if num is not None and num not in self.packs:
                self.unpack(num)

    def enclosing(self, offset):
        """The number of the object in whose bytes `offset` lies, or None."""
        at = bisect_right(self.starts, offset) - 1
        return self.owner.get(self.starts[at]) if at >= 0 else None

    def unpack(self, num):
        """The objects kept packed inside object `num` (an object stream) become known."""
        self.packs[num] = b""
        try:
            entry, data = self.stream(Ref(num))
            if entry.get("Type") != "ObjStm":
                return
            self.packs[num] = data
            first, pos, count = entry["First"] + 0, 0, entry.get("N")
            if type(count) is not int:  # a number as the file writes it, never worked out here
                return
            for at in range(count):  # as many as its bytes hold, whatever it says
                if len(self.where) + len(self.packed) >= MAX_OBJECTS:
                    self.whole = False
                    break
                if not at % TICK:
                    self.tick()
                inner, pos, _count = parse(data, pos)
                offset, pos, _count = parse(data, pos)
                if type(inner) is not int or type(offset) is not int:  # the index ends here
                    self.whole = False
                    break
                self.packed[inner] = (num, first + offset)
                if self.where.get(inner, self.where[num]) < self.where[num]:
                    del self.where[inner]  # a later save of the file packed its newer form
        except FAULTS:
            return

    def get(self, value):
        """The value itself, or the object a reference names (an object is never itself a
        reference here); None for one the file does not hold or that cannot be read."""
        return self.one(value.num) if isinstance(value, Ref) else value

    def spend(self, size, values=0):
        """True, and `size` bytes and `values` parsed values counted in the run's budgets,
        while both are within them; else False, and the budget is spent (what did not fit is
        never read again, nor anything after it)."""
        if self.inflated + size > MAX_INFLATED or self.values + values > MAX_VALUES:
            self.whole = False
            self.inflated = MAX_INFLATED
            return False
        self.inflated += size
        self.values += values
        return True

    def read(self, place, data, start):
        """(value, next position, values counted) of the object written at `start` of `data`,
        its bytes and its values spent; None for one that does not fit, or that cannot be read.
        A place that could not be read is remembered and never read again (many objects may
        share it), and what was read of it before the fault is spent like any object."""
        if place in self.broken:
            return None
        try:
            value, pos, count = parse(data, start)
        except FAULTS as fault:
            self.broken.add(place)
            stop = getattr(fault, "at", None)
            self.spend(stop - start if stop is not None else 0, getattr(fault, "values", 0) + 1)
            return None
        if not self.spend(pos - start, count):  # by its bytes and its values: both are held
            return None
        return value, pos, count

    def one(self, num):
        if num in self.cache:
            return self.cache[num]
        self.tick()
        if self.inflated >= MAX_INFLATED:  # the budget spent: no object is read
            self.whole = False
            return None
        if num in self.where:
            found = self.read((None, self.where[num]), self.raw, self.where[num])
        elif num in self.packed:
            pack, start = self.packed[num]
            found = self.read((pack, start), self.packs[pack], start)
        else:
            return None
        if found is None:
            return None
        value, _pos, count = found
        self.cached += count
        if self.cached > MAX_CACHED:  # a bound on what is kept, not on what is read
            self.cache.clear()
            self.cached = count
        self.cache[num] = value
        return value

    def stream(self, ref):
        """(dict, unpacked bytes) of the stream object `ref` names. Raises Malformed for
        anything else, and for a stream whose bytes lie in another file or are packed in a
        way that is not undone here."""
        if not isinstance(ref, Ref) or ref.num not in self.where:
            raise Malformed("no stream")
        self.tick()
        raw = self.raw
        if self.inflated >= MAX_INFLATED:
            self.whole = False
            raise Malformed("the run's budget is spent")
        start = self.where[ref.num]
        found = self.read((None, start), raw, start)
        if found is None:
            raise Malformed("no stream, or the run's budget is spent")
        entry, pos, _count = found
        begin = _STREAM.match(raw, pos)
        if not isinstance(entry, dict) or begin is None:
            raise Malformed("no stream")
        if "F" in entry:  # the bytes lie in another file: never opened
            raise Malformed("a stream kept outside the file")
        start, length, stop = begin.end(), entry.get("Length"), -1
        if type(length) is int and 0 <= length <= len(raw) and _END.match(raw, start + length):
            stop = start + length
        if stop < 0:
            stop = raw.find(b"endstream", start)
        data = raw[start:stop] if stop >= 0 else raw[start:]
        filters = self.get(entry.get("Filter"))
        filters = filters if isinstance(filters, list) else [filters]
        parms, packed = self.get(entry.get("DecodeParms")), False
        for at, kind in enumerate(f for f in filters if f is not None):
            how = self.get(parms[at]) if isinstance(parms, list) and at < len(parms) else parms
            plain = not isinstance(how, dict) or self.get(how.get("Predictor", 1)) in (1, None)
            if kind not in ("FlateDecode", "Fl") or not plain:
                self.whole = False
                raise Malformed("packed in a way that is not undone here")
            data = self.inflate(data)
            packed = True
        if not packed and not self.spend(len(data)):  # bytes as they lie count in it too
            raise Malformed("the run's budget is spent")
        return entry, data  # never longer than MAX_STREAM: the file's own bytes are fewer

    def inflate(self, data):
        """The bytes unpacked, cut where one part's or the run's budget ends."""
        room = min(MAX_STREAM, MAX_INFLATED - self.inflated)
        if room <= 0:
            self.whole = False
            return b""
        packer = zlib.decompressobj()
        try:
            out = packer.decompress(data, room)
        except zlib.error:
            self.whole = False
            raise
        if packer.unconsumed_tail or not packer.eof:  # cut here, or by the file's own end
            self.whole = False
        self.inflated += len(out)
        return out

    # ---- fonts

    def font(self, resources, label):
        fonts = self.get(resources.get("Font")) if isinstance(resources, dict) else None
        ref = fonts.get(label) if isinstance(fonts, dict) else None
        # a font is kept by its object's number; one written in place, by that dict itself
        key = (True, ref.num) if isinstance(ref, Ref) else (False, id(ref))
        if key in self.fonts:
            return self.fonts[key][0]
        font = Font()
        with contextlib.suppress(FAULTS):  # a broken font is read as far as it was built
            self.build(font, self.get(ref))
        if len(self.fonts) >= MAX_FONTS:
            self.fonts.clear()
        self.fonts[key] = (font, ref)  # the dict is held, so that its place names no other
        return font

    def keep(self, count=1):
        """True, and `count` more entries kept for fonts counted, while that is within their
        budget."""
        if self.codes + count > MAX_CODES:
            self.whole = False
            return False
        self.codes += count
        return True

    def build(self, font, entry):
        wide = entry.get("Subtype") == "Type0"
        named = self.get(entry.get("BaseFont"))
        named = named if isinstance(named, Name) else ""
        font.symbol = _SYMBOLS.match(named) is not None
        if wide:
            font.size, font.table, font.width = 2, None, 1000
        else:
            kind = self.get(entry.get("Subtype"))
            base = _STANDARD if kind in ("Type1", "MMType1") else _WINDOWS
            if font.symbol:
                base = _SYMBOL
            elif _PICTURES.match(named):  # a tick is its `4`: never a figure
                base = {32: " "}
            with contextlib.suppress(FAULTS):
                self.encoding(font, self.get(entry.get("Encoding")), base)
        with contextlib.suppress(FAULTS):  # a broken width costs places, never characters
            self.measure(font, entry, wide)
        if isinstance(entry.get("ToUnicode"), Ref):
            _entry, data = self.stream(entry["ToUnicode"])
            sizes = self.cmap(font, data)
            if wide and sizes == {1}:
                font.size = 1

    def measure(self, font, entry, wide):
        """The widths of a font's characters."""
        if wide:
            below = self.get(self.get(entry.get("DescendantFonts"))[0])
            font.width = self.get(below.get("DW", 1000)) + 0
            self.wide_widths(font, self.get(below.get("W")))
            return
        scale = 1
        if self.get(entry.get("Subtype")) == "Type3":  # its own scale, others have 0.001
            scale = (self.get(entry.get("FontMatrix"))[0] + 0) * 1000
        font.first = self.get(entry.get("FirstChar", 0))
        widths = self.get(entry.get("Widths"))
        if isinstance(widths, list) and self.keep(len(widths)):
            for at, width in enumerate(widths):
                font.widths[font.first + at] = self.get(width) * scale

    def encoding(self, font, entry, base):
        """A font's own names for its codes, over `base`: what they are where it names none (a
        font of signs keeps its own, whatever encoding the file claims for it)."""
        font.table = base
        named = entry if isinstance(entry, Name) else None
        if isinstance(entry, dict):
            named = self.get(entry.get("BaseEncoding"))
        if base in (_STANDARD, _WINDOWS):
            font.table = base = _BASES.get(named, base)
        if isinstance(entry, dict):
            changes = self.get(entry.get("Differences"))
            if isinstance(changes, list) and self.keep(256 + len(changes)):
                font.table, code = dict(base), 0
                for item in changes:
                    if isinstance(item, Name):
                        font.table[code] = glyph(item) or ("" if item[:1] == "." else None)
                        code += 1
                    elif type(item) is int:
                        code = item

    def wide_widths(self, font, listed):
        """`/W` of a font of two-byte codes: `first [w w w]` and `first last w`."""
        if not isinstance(listed, list):
            return
        at = 0
        while at + 1 < len(listed):
            first, second = listed[at], self.get(listed[at + 1])
            if isinstance(second, list):
                if not self.keep(len(second)):
                    return
                for step, width in enumerate(second):
                    font.widths[first + step] = width + 0
                at += 2
            else:
                last = min(second, first + 255)  # a long run of one width: its first codes
                if not self.keep(max(0, last - first + 1)):
                    return
                for code in range(first, last + 1):
                    font.widths[code] = listed[at + 2] + 0
                at += 3

    def cmap(self, font, data):
        """A font's table to Unicode read into `font`; the byte sizes its codes have."""
        mode, held, listed, sizes, pos = None, [], None, set(), 0
        while True:
            found = _TOKEN.match(data, pos)
            if found is None:
                break
            kind = found.lastgroup
            token = found.group(kind)
            pos = found.end()
            if kind == "word":
                mode = token[5:] if token[:5] == b"begin" else None
                held, listed = [], None
            elif kind == "string":
                _text, pos = literal(data, pos)
            elif kind == "open" and mode == b"bfrange" and len(held) == 2:
                listed = []
            elif kind == "hex":
                value = unhex(token)
                if listed is not None:
                    listed.append(value)
                    continue
                held.append(value)
                if mode == b"codespacerange":
                    sizes.add(len(value))
                elif mode == b"bfchar" and len(held) == 2:
                    if not self.keep():
                        break
                    font.chars[int.from_bytes(held[0], "big")] = _utf16(held[1])
                    held = []
                elif mode == b"bfrange" and len(held) == 3:
                    if not self.keep():
                        break
                    low, high = int.from_bytes(held[0], "big"), int.from_bytes(held[1], "big")
                    font.ranges.append((low, high, _utf16(held[2])))
                    held = []
            elif kind == "close" and listed is not None and len(held) == 2:
                low, high = int.from_bytes(held[0], "big"), int.from_bytes(held[1], "big")
                listed = listed[: max(0, high - low + 1)]
                if not self.keep(len(listed)):
                    break
                for step, value in enumerate(listed):
                    font.chars[low + step] = _utf16(value)
                held, listed = [], None
        font.ranges.sort(key=lambda entry: entry[0])
        font.los = [entry[0] for entry in font.ranges]
        return sizes

    # ---- pages

    def resources(self, node):
        """A page's resources: its own, else those of the nearest node above it."""
        for _hop in range(MAX_DEPTH):
            if not isinstance(node, dict):
                break
            found = self.get(node.get("Resources"))
            if isinstance(found, dict):
                return found
            node = self.get(node.get("Parent"))
        return {}

    def pages(self):
        """The page objects in reading order: by the page tree; where the tree is not there
        (a file cut short), every page object in the order the file holds them."""
        pages, seen = [], set()
        root = _ROOT.findall(self.raw)
        top = self.one(int(root[-1])) if root else None
        todo = [top.get("Pages")] if isinstance(top, dict) else []
        visited = 0
        while todo:
            ref = todo.pop()
            if isinstance(ref, Ref):
                if ref.num in seen:
                    continue
                seen.add(ref.num)
            visited += 1
            if visited > MAX_OBJECTS:  # inline nodes are not in `seen`: they may name themselves
                self.whole = False
                break
            node = self.get(ref)
            if not isinstance(node, dict):
                continue
            kids = self.get(node.get("Kids"))
            if isinstance(kids, list):
                todo.extend(reversed(kids))
            else:
                pages.append(node)
            if len(pages) >= MAX_PAGES or len(todo) > MAX_OBJECTS:
                self.whole = self.whole and not todo
                break
        if pages:
            return pages
        self.whole = False
        for num in self.page_numbers():
            node = self.one(num) if num not in seen else None
            seen.add(num)
            if isinstance(node, dict) and node.get("Type") == "Page":
                pages.append(node)
                if len(pages) >= MAX_PAGES:
                    break
        return pages

    def page_numbers(self):
        """The numbers of the objects that may be pages, in the file's order: those in whose
        bytes the type of a page is named, written whole and then kept packed (a name before
        the first object gives None or another object, and neither is a page)."""
        for found in _PAGE.finditer(self.raw):
            yield self.enclosing(found.start())
        inside = {}
        for inner, (pack, offset) in self.packed.items():
            inside.setdefault(pack, []).append((offset, inner))
        for pack in sorted(inside):
            starts = sorted(inside[pack])
            offsets = [entry[0] for entry in starts]
            for found in _PAGE.finditer(self.packs[pack]):
                yield starts[bisect_right(offsets, found.start()) - 1][1]

    def contents(self, page):
        """The drawing steps of a page: its content streams, joined."""
        listed = self.get(page.get("Contents"))
        if not isinstance(listed, list):
            listed = [page.get("Contents")]
        parts, size = [], 0
        for at, ref in enumerate(listed):
            if not at % TICK:
                self.tick()
            if not self.spend(0, 1):  # each entry walked counts: a list shared by many pages
                break  # is walked again for each of them
            try:
                _entry, data = self.stream(ref)
            except FAULTS:
                self.whole = self.whole and ref is None  # a page may have no steps at all
                continue
            size += len(data)
            if size > MAX_STREAM:
                self.whole = False
                break
            parts.append(data)
        return b"\n".join(parts)


_RAISED = re.compile(r"[-+\u2212\u2013]?\d|[-+\u2212\u2013]\Z")  # a power, or the sign before it
# Signs put among a page's words while it is read: a raised figure, a small one under a stroke
_SUP, _SUB = "\ufdd0\ufdd1"
_FRACTION = re.compile(
    r"(\d|(?<![\w)\]]))%s ?(\d{1,2}) ?(?:%s[/\u2044] ?%s?|[/\u2044] ?%s)(\d{1,2})(?!\d|%s?/)"
    % (_SUP, _SUB, _SUB, _SUB, _SUB)
)
_LOST_RUN = re.compile(LOST + "{2,}")


def _turned(m, n):
    """The matrix that does `m` and then `n`, each (a, b, c, d, x, y)."""
    a, b, c, d, x, y = m
    p, q, r, s, u, v = n
    return (
        a * p + b * r,
        a * q + b * s,
        c * p + d * r,
        c * q + d * s,
        x * p + y * r + u,
        x * q + y * s + v,
    )


class _Page:
    """The text of one page as its drawing steps show it."""

    def __init__(self, document):
        self.doc = document
        self.out, self.length = [], 0
        self.shown = self.missed = 0
        self.end = None  # (x, y) where the last text shown ended
        self.way = (1.0, 0.0)  # its direction on the page
        self.high = self.base = 0.0  # its height; that of the text before a small raised figure
        self.lift = self.sunk = 0.0  # how far that figure was raised; how far down it went since
        self.last = None  # (its characters, x, y) where it began
        self.ctm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        self.saved, self.unsaved = [], 0

    def run(self, data, resources, depth=0, state=None):
        doc, stack, marks, operands, steps, pos = self.doc, [], [], 0, 0, 0
        # the text's state, which `q` keeps and `Q` puts back, and a form takes over:
        # font, size, spacing of characters and words, scale across, leading, rise
        font, size, tc, tw, th, lead, rise = state or (None, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        a, b, c, d = turn = (1.0, 0.0, 0.0, 1.0)  # the text's own matrix, without its place
        lx = ly = x = 0.0  # where the line starts; how far along it the next character goes
        floor = len(self.saved) if depth else 0
        match = _TOKEN.match
        while True:
            found = match(data, pos)
            if found is None:
                break
            kind = found.lastgroup
            pos = found.end()
            steps += 1
            if not steps % TICK:  # at every TICK values too: one step may hold many
                doc.tick()
            if kind != "word":
                operands += 1
                if operands > MAX_OPERANDS:  # no drawing step takes so many: dropped
                    del stack[:], marks[:]
                    continue
                if kind == "number":
                    stack.append(number(found.group(kind)))
                elif kind == "string":
                    value, pos = literal(data, pos)
                    stack.append(value)
                elif kind == "hex":
                    stack.append(unhex(found.group(kind)))
                elif kind == "name":
                    stack.append(name(found.group(kind)))
                elif kind == "open":
                    marks.append(len(stack))
                elif kind == "close" and marks:
                    at = marks.pop()
                    stack[at:] = [stack[at:]]
                continue
            op = found.group(kind)
            try:
                if op == b"TJ" or op == b"Tj" or op == b"'" or op == b'"':
                    if op == b"'" or op == b'"':
                        lx, ly, x = lx - lead * c, ly - lead * d, 0.0
                    if font is None:
                        font = Font()
                    for item in stack[-1] if op == b"TJ" else stack[-1:]:
                        if self.length > MAX_TEXT:  # within one step too
                            break
                        if isinstance(item, bytes):
                            place = lx + x * a + rise * c, ly + x * b + rise * d
                            x += self.show(font, item, place, turn, size, tc, tw, th)
                        else:
                            x -= item / 1000.0 * size * th
                elif op == b"Td" or op == b"TD":
                    along, up = stack[-2], stack[-1]
                    lx, ly, x = lx + along * a + up * c, ly + along * b + up * d, 0.0
                    if op == b"TD":
                        lead = -up
                elif op == b"Tm":
                    a, b, c, d, lx, ly = (value + 0.0 for value in stack[-6:])
                    turn, x = (a, b, c, d), 0.0
                elif op == b"T*":
                    lx, ly, x = lx - lead * c, ly - lead * d, 0.0
                elif op == b"Tf":
                    font, size = doc.font(resources, stack[-2]), stack[-1] + 0.0
                elif op == b"BT":
                    a, b, c, d = turn = (1.0, 0.0, 0.0, 1.0)
                    lx = ly = x = 0.0
                elif op == b"Tc":
                    tc = stack[-1] + 0.0
                elif op == b"Tw":
                    tw = stack[-1] + 0.0
                elif op == b"Tz":
                    th = stack[-1] / 100.0
                elif op == b"Ts":
                    rise = stack[-1] + 0.0
                elif op == b"TL":
                    lead = stack[-1] + 0.0
                elif op == b"cm":
                    self.ctm = _turned([value + 0.0 for value in stack[-6:]], self.ctm)
                elif op == b"q":
                    if len(self.saved) < 64:
                        self.saved.append((self.ctm, font, size, tc, tw, th, lead, rise))
                    else:
                        self.unsaved += 1
                elif op == b"Q":
                    if self.unsaved:
                        self.unsaved -= 1
                    elif len(self.saved) > floor:  # a form puts back only what it kept itself
                        self.ctm, font, size, tc, tw, th, lead, rise = self.saved.pop()
                elif op == b"Do":
                    self.form(resources, stack[-1], depth, (font, size, tc, tw, th, lead, rise))
                elif op == b"ID":  # an image written among the steps: its bytes are passed over
                    after = _IMAGE_END.search(data, pos)
                    pos = after.end() if after else len(data)
            except FAULTS:
                pass
            del stack[:], marks[:]
            operands = 0
            if self.length > MAX_TEXT:  # `text_of` says that the text was cut
                break
        if depth:
            del self.saved[floor:]

    def show(self, font, data, place, turn, size, tc, tw, th):
        """The characters of one shown string are added, after a line break, a space or a sign
        where the text has moved; returns how far, along its own line, the string moves the
        place of the next one."""
        if data:
            text, width, count, spaces, missed = font.read(data, MAX_TEXT - self.length)
            self.shown += count
            self.missed += missed
        else:  # what reading nothing gives, without the reading
            text, width, count, spaces = "", 0, 0, 0
        # the way the text runs on the page, and the way that is up for it
        p, q, r, s, u, v = self.ctm
        a, b, c, d = turn
        ax, ay = a * p + b * r, a * q + b * s
        cx, cy = c * p + d * r, c * q + d * s
        x, y = place[0] * p + place[1] * r + u, place[0] * q + place[1] * s + v
        long, tall = math.hypot(ax, ay), math.hypot(cx, cy)
        move = ((width / 1000.0 * size) + count * tc + spaces * tw) * th
        if text:
            wide, high = abs(size) * long or 1.0, abs(size) * tall or 1.0
            sign = -1.0 if size < 0 else 1.0
            way = (sign * ax / long, sign * ay / long) if long else (1.0, 0.0)
            if self.last is not None:  # an empty string shown first is no text yet
                dx, dy = x - self.end[0], y - self.end[1]
                up = dy * way[0] - dx * way[1]
                if ax * cy - ay * cx < 0:  # the page is turned over
                    up = -up
                if self.again(text, x, y, high):  # drawn twice, to look bold
                    self.length += len(text) + 1  # shown or not, it counts in the bound
                    text = ""
                elif way[0] * self.way[0] + way[1] * self.way[1] < 0.9:  # turned another way
                    self.out.append("\n")
                else:
                    said, begun_x, begun_y = self.last
                    over = math.hypot(x - begun_x, y - begun_y) < 0.2 * wide * len(said)
                    self.apart(text, dx * way[0] + dy * way[1], up, wide, high, over)
            if text:
                self.out.append(text)
                self.length += len(text) + 1
                self.last = (text, x, y)
            self.high, self.way = high, way
        self.end = (x + move * ax, y + move * ay)
        return move

    def again(self, text, x, y, high):
        """Whether a string is the last one drawn once more in its place, as a file does to make
        it look bold: 5 is not 55."""
        return (
            self.last is not None
            and text == self.last[0]
            and math.hypot(x - self.last[1], y - self.last[2]) <= 0.12 * high
        )

    def apart(self, text, along, up, wide, high, over):
        """What stands between the last text and this one, which lies `along` and `up` from its
        end (`over` it, when it begins where the last one does): a break, a space, the sign of a
        raised figure, or nothing."""
        last = self.out[-1][-1:]
        small, larger = high <= 0.85 * self.high, self.high <= 0.85 * high
        if self.raised(text, last, along, up, wide, high, small):
            self.base = self.high if small else 0.0
            self.lift, self.sunk = up, 0.0
            self.out.append(_SUP)
            return
        self.sunk -= up
        left = self.base > 0
        under = self.base > 0 and high <= 0.85 * self.base  # still as small as the raised one
        stroke = text[:1] in "/\u2044" or last in "/\u2044"
        if not under and text.strip() not in ("/", "\u2044"):  # a stroke may be of any size
            self.base = 0.0
        left = left and not self.base
        figures = last.isdigit() and text[:1].isdigit()
        if abs(up) > 0.6 * high and not (stroke and abs(up) < 0.8 * self.base):
            self.out.append("\n")
        elif along > 0.2 * wide or along < -high:
            self.out.append(" ")
        elif figures and (abs(up) > (0.1 if small or larger else 0.17) * high or over or left):
            # they touch, but no number changes its height, nor goes on from under a stroke
            self.out.append(" ")
        # under the stroke of a fraction: back at the line, not still in the power (70^3/4)
        if under and self.sunk > 0.1 * self.base and self.lift - self.sunk < 0.2 * self.base:
            self.out.append(_SUB)

    def raised(self, text, last, along, up, wide, high, small):
        """Whether a shown string is a power or a note's number: a figure straight after other
        text, raised, and smaller than it or, after a figure, of any size. The measure is wide
        only where the two would else read as one number: text set a little high in a cell, or the
        dash of a range (5\u201310), is no power."""
        before = "".join(part[-2:] for part in self.out[-2:])[-2:-1]
        if last == "," and not before.isdigit():  # no figure for the next one to join
            return False
        if not _RAISED.match(text) or not (last.isalnum() or (last and last in ")]%.,")):
            return False
        joins = text[0].isdigit() and (last.isdigit() or last in ".,")  # else read apart anyway
        if small and joins:
            return 0.1 * self.high < up < self.high and abs(along) <= 0.6 * wide
        if small:
            return 0.15 * self.high < up < 0.7 * self.high and abs(along) <= 0.3 * wide
        level = high <= 1.05 * self.high and 0.17 * self.high < up < 0.6 * self.high
        return last.isdigit() and text[0].isdigit() and level and abs(along) <= 0.2 * wide

    def form(self, resources, label, depth, state=None):
        """A drawing placed on the page (`Do`): its own steps are read, if it is a form, in the
        place and with the text's state it is drawn with."""
        doc = self.doc
        if doc.inflated >= MAX_INFLATED:  # the budget spent: no form is read, nor looked up
            doc.whole = False
            return
        placed = doc.get(resources.get("XObject"))
        ref = placed.get(label) if isinstance(placed, dict) else None
        if not isinstance(doc.get(ref), dict) or doc.get(ref).get("Subtype") != "Form":
            return
        if depth >= MAX_FORMS:
            doc.whole = False
            return
        entry, data = doc.stream(ref)
        own = doc.get(entry.get("Resources"))
        saved, unsaved = self.ctm, self.unsaved
        matrix = doc.get(entry.get("Matrix"))
        if isinstance(matrix, list) and len(matrix) == 6:
            with contextlib.suppress(FAULTS):
                self.ctm = _turned([doc.get(value) + 0.0 for value in matrix], saved)
        self.unsaved = 0
        self.run(data, own if isinstance(own, dict) else resources, depth + 1, state)
        self.ctm, self.unsaved = saved, unsaved


def _settled(text):
    """The text of a page with the signs of `_Page` settled and each run of lost characters
    shown as one."""
    text = _LOST_RUN.sub(LOST, text.translate(_CLEANED))
    text = _FRACTION.sub(lambda m: "%s%s/%s" % (m[1] and m[1] + " ", m[2], m[3]), text)
    return text.replace(_SUP, "^").replace(_SUB, "")


def text_of(raw, tick=lambda: None):
    """(text, pages, whole) of a PDF's bytes: the text its pages show, a form feed between
    two pages, each line with its white space folded and empty lines dropped; how many pages
    were read; and whether all of the file could be read (see the module's own words on
    bounds). `tick` is called often and may raise to end the work. Raises Locked for a locked
    file. A file with no text to show (a scan) gives ""."""
    if _LOCKED.search(raw):
        raise Locked()
    doc = _Document(raw, tick)
    pages, texts, shown, missed, length = doc.pages(), [], 0, 0, 0
    for node in pages:
        page = _Page(doc)
        try:
            page.run(doc.contents(node), doc.resources(node))
        except FAULTS:
            doc.whole = False
        joined = _settled("".join(page.out))
        lines = (" ".join(line.split()) for line in joined.split("\n"))
        texts.append("\n".join(line for line in lines if line))
        shown, missed, length = shown + page.shown, missed + page.missed, length + page.length
        if length > MAX_TEXT:
            doc.whole = False
            break
    if missed * 2 > shown:
        doc.whole = False
    while texts and not texts[-1]:
        texts.pop()
    shows = any(line.strip(LOST + " \n") for line in texts)  # lost characters alone show nothing
    text = "\n\f\n".join(texts) if shows else ""
    return text[:MAX_TEXT], len(pages), doc.whole
