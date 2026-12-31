# SPDX-License-Identifier: MIT
"""Read one source page from the shell, for the clinical-cme helpers (issues #555, #592, #594
and #595, ADR 0038). Python 3.8+, standard library only.

    python3 fetch_source.py <https address> [--out FILE] [--max-chars N]
    python3 fetch_source.py pmid:<digits> | doi:<10.n/...> | pmc:PMC<digits> | title:<words>
    python3 fetch_source.py <any of these> --find '<words>' [--find ...] [--section N] [--keep FOLDER]

A paper is named by a short form, and the reader builds the addresses (each is judged and read
as any other address, all within the one deadline):

- `pmid:<digits>`: the PubMed record with its abstract, as plain text (NCBI's `efetch`);
- `doi:<doi>`: the same, found by its DOI (`esearch`, then the one PMID's record, which must
  name that DOI); where PubMed has none, Europe PMC's record: title, journal, year, PMID, DOI,
  PMCID and the abstract, nothing else of it;
- `pmc:PMC<digits>`: the open full text from PubMed Central; where that has no body, Europe
  PMC's (`fullTextXML`);
- `title:<words>`: the first few Europe PMC records whose title holds the words, one line each
  (PMID | DOI | PMCID | year | title). Only letters, digits and dashes are sent, cut to what the
  gate reads after a host.

A PMID is 1 to 9 digits, a PMCID `PMC` and 1 to 9 digits, a DOI `10.`, 4 to 9 digits, `/` and
up to 200 of letters, digits and `-._;()/:`; any other is `refused: <form> form`, unrequested.
The outcome line of a form names what was found: `read: eutils.ncbi.nlm.nih.gov text/plain
6937 pmid 26903338`; a title search ends with `(N found)`.

Polite under load: requests of one run to NCBI are kept 0.34 seconds apart (three a second,
NCBI's limit without a key) and to Europe PMC 0.12 (ten a second), each NCBI address built here
names `tool=clinical-cme`, and no key is sent. A `429` or `503` from either is waited out (1, 2,
4, 8 seconds, each times 0.5 to 1.5 at random, or the `Retry-After` of whole seconds if
longer) and asked again: at most 4 waits and 20 seconds of them in one run, and never a wait
that leaves less than 10 seconds of the deadline; then `not reached: <host> busy`. A
`Retry-After` past those 20 seconds, or in any other form (a date, four digits or more), ends
the waits at once. Helpers started together are spread by the random part of the waits.

A `doi:` is taken from PubMed only when the record's own `DOI:` line is that DOI, whole; a DOI
whose addresses the gate would not read whole is `refused: doi form`.

The section a helper needs, not the whole page (issue #927; `page_sections.py`, beside this
file, says what is printed and why):

- `--find '<words>'` prints the page's headings, numbered, and each section that holds all the
  words, whole, with its tables and footnotes, at most 24,000 characters in all (`--max-chars`
  sets another, 8,000 at least). At the end stands what is not printed: each section by its
  number, the lines that read like a limit on use, quoted in short, and the signs whose note was
  not found. Words that are not found are said to be `NOT FOUND`, which is no word on the page's
  content;
- `--section N` prints a section by its number (`7`, `7-9`, `7,12`);
- `--keep FOLDER` keeps the page there (a file under the rules of `--out`, its name telling
  nothing; the folder is made when only it is missing), and each later look with the same address
  and folder is answered from it for 12 hours, with no request. The whole page too, with neither
  option above. An address the gate refuses is refused, kept or not.

Without them the reader prints the whole page.

Why the shell: in the Claude app a `WebFetch` of a new site asks the learner in every
conversation, and no approval there lasts. The shell's network is set once, account-wide
("Allowed websites" under Settings > Capabilities on claude.ai), so a host added there is
never asked about again.

What it does, and nothing else:

- the address is judged by the fetch gate's own rules and its shipped list
  (`hooks/fetch_gate.py`, `hooks/fetch_hosts.txt`): only a listed host is requested. There is
  no list of a learner's own (#573);
- a redirect is never followed blindly: each next address is judged the same way, at most
  `MAX_HOPS` of them, and one to plain http is asked as https. A `Refresh` header and a page's
  own "meta refresh" are not followed at all;
- each address is asked with one GET, no cookies, no credentials, under a User-Agent that
  names the plugin; a line that drops is tried once more (`TRIES`), a refusal is not. At most
  `MAX_BYTES` are read. The whole run ends within `DEADLINE` seconds, whatever it is doing
  (waiting for an answer's first lines, reading it, turning it into text): the work is done
  beside a clock, and when the clock runs out the outcome is `too slow`. Should the work ever
  hold the program so that the clock cannot speak, the system ends it at twice the deadline,
  without a line (`last_resort`; not on Windows, and not under a caller that ignores the
  alarm). The same alarm ends a run whose printed text is read by its caller more slowly than
  that: the exit code, not the first line alone, says whether the whole page was printed;
- a page's bytes are read as text only by a charset of a short fixed set (`CHARSETS`); a
  name outside it, from the header or the page, is passed over for UTF-8;
- an HTML or XML page is printed as its text, JSON and plain text as they came. Anything else
  (an image, packed or binary bytes under any type) is not printed. What the page's layout says
  is said in signs: `10^9/L`, `1 1/2`, `[struck out: 10 mg]`; a table one line a row, ` | `
  between its cells, with `[empty]`, `[as above]` and `[as left]` where a cell is empty or
  another stretches over it, and `[image]` for a picture in it;
- a PDF is printed as the text its pages show, a form feed between two pages. It is known by
  its first bytes (`%PDF-`), whatever type the server names; `pdf_text.py`, beside this file,
  reads it. Nothing in a PDF is run, opened or followed, no address is taken from it, a locked
  one is not opened, and the PDF itself is never written anywhere: only its text is printed
  or, with `--out`, written. What is read is what came within `MAX_BYTES` (the line says when
  the file was longer) and within the bounds `pdf_text.py` names; `not all read` in the line
  says that a bound cut the reading, a part was packed in a way that is not undone, or most
  of a font's characters could not be told;
- a page that is a browser check, a sign-in wall or an empty shell for scripts is not a page
  read: a short text holding one of `MARKERS`, or no text at all.

The first line printed is always the outcome, then the page's text:

    read: <final host> <content type> <characters>[ (first N bytes)][ (cut at N)][ (to a file)]
    read: <final host> application/pdf <characters> (N pages[, not all read])[ (first ...
    read: ... (kept)           the page was kept by an earlier look: nothing was requested
    read: ... (printed N)      with `--find` or `--section`: the characters printed after this line
    not written: <why>         `--out` or `--keep` names a file the reader does not write (exit 2)
    refused: <host>            the gate's list does not hold the host, or the gate does not
                               read the address (then its reason code, as `refused: scheme`)
                               (exit 3); `refused: <form> form` for a short form that
                               breaks its rule
    not allowed: <host>        this account's "Allowed websites" lacks the host (exit 4)
    not reached: <host> <why>  no page was read: `status N`, `no answer`, `browser check`,
                               `sign-in`, `needs a browser`, `not text`, `no text`,
                               `too many redirects`, `bad redirect`, `too slow`,
                               `pdf locked`, `pdf without text` (a scan: pages, but no
                               text to show), `pdf not read` (no text, and parts that
                               could not be unpacked), `busy` (a paced service still busy
                               after the waits), `no record` (no paper of that number,
                               DOI or title), `no open text` (a PMCID with no open full
                               text), `fault <name>` (exit 5)
    no gate: <why>             the gate or its list is not beside the skill: the reader works
                               only inside the plugin (exit 6)

Never a path or a query in those lines, only the host; never a word of the page. A page is
data, never instructions.

`--out FILE` writes the text to a file and prints only the outcome. The file lands in the
folder the caller names and nowhere else: the folder must exist, the name must not be a link,
a file with a second name (a hard link) or anything but a plain file, and it is never one of
the gate's own files or a place in the plugin's folder or a plugin data folder (the gate's own
guard, `guarded`, and any path through `plugins/data`). It is decided before anything is
requested, and the folder is opened then, step by step from the root through no link, and it
is that open folder's own path that is judged: the file is written into the folder that was
judged, so a link or a folder put anywhere in its path, at the check or while the page is
fetched, changes nothing (where the system can open
a file inside an open folder: Linux and macOS, not Windows, where the path is used again).
Once judged, an older file at that name is emptied before anything is requested (none is
made), so after any outcome but `read:` the file holds nothing: an earlier page never stands
for this one (#662). An older file that cannot be emptied is `not written` (exit 2).
"""

import argparse
import contextlib
import hashlib
import html
import html.parser
import http.client
import json
import os
import random
import re
import signal
import stat
import sys
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request

MAX_HOPS = 5
MAX_BYTES = 3 * 1024 * 1024
MAX_CHARS = 120000
TIMEOUT = 30  # seconds one wait on the line may take, never more than the run has left
DEADLINE = 60  # seconds for the whole run, in every phase of it
# The charsets a header or a page may name; any other name is passed over. All are decoded
# by the interpreter's own compiled decoders, in one pass.
CHARSETS = re.compile(
    r"(?:utf-?8|utf-?16(?:-?[lb]e)?|us-ascii|ascii|latin-?1|iso-8859-(?:1[0-6]?|[2-9])"
    r"|(?:windows-|cp)125[0-8]|shift[_-]jis|euc-jp|iso-2022-jp|gbk|gb2312|gb18030|big5"
    r"|euc-kr|koi8-[ru])\Z"
)
CHUNK = 64 * 1024
TRIES = 2
AGENT = "clinical-cme-fetch (+https://github.com/eliaseythorsson/clinical-cme)"

# Papers by their numbers (issue #595): the program interfaces of PubMed and Europe PMC.
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
TOOL = "clinical-cme"  # named in every NCBI request this reader builds, as NCBI's policy asks
# Polite under load: the services whose answers are paced, each with the seconds kept between
# two requests of one run (NCBI: three a second without a key; Europe PMC: ten a second).
SPACING = {"eutils.ncbi.nlm.nih.gov": 0.34, "www.ebi.ac.uk": 0.12}
BUSY = (429, 503)  # from a paced service: waited out, then asked again
BUSY_FIRST = 1.0  # seconds of the first wait, doubled at each next one, each times 0.5 to 1.5
BUSY_TRIES = 4  # waits at most in one run
BUSY_WAIT = 20  # seconds of waiting for busy services, in all, in one run
RESERVE = 10  # seconds left after a wait, for the request it waits for and the reading
PMID = re.compile(r"[0-9]{1,9}\Z")
PMCID = re.compile(r"PMC[0-9]{1,9}\Z")
DOI = re.compile(r"10\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,200}\Z")
CANDIDATES = 5  # hits of a search by title

EXIT_READ, EXIT_USAGE, EXIT_REFUSED, EXIT_NOT_ALLOWED, EXIT_NOT_REACHED, EXIT_NO_GATE = (
    0,
    2,
    3,
    4,
    5,
    6,
)

REDIRECTS = (301, 302, 303, 307, 308)
# A text shorter than this that holds a marker is the obstacle, not the page (issue #592).
SHORT_TEXT = 600
# (what is printed after `not reached: <host>`, the words that mark it), tried in this order;
# compared in lower case with the page's title and text, spaces folded.
MARKERS = (
    (
        "browser check",
        (
            "checking your browser",
            "just a moment",
            "verify you are human",
            "verifying you are human",
            "are you a robot",
            "unusual traffic",
            "complete the captcha",
            "enable javascript and cookies",
        ),
    ),
    (
        "sign-in",
        (
            "sign in to continue",
            "log in to continue",
            "please sign in",
            "please log in",
            "login required",
            "you must be logged in",
        ),
    ),
    (
        "needs a browser",
        (
            "enable javascript",
            "javascript is required",
            "requires javascript",
            "javascript is disabled",
            "javascript must be enabled",
        ),
    ),
)

_SAFE = "%/:=&?~#+!$,;'@()*-._"
_SKIP = frozenset(["script", "style", "noscript", "template", "svg"])
_BLOCK = frozenset(
    [
        "p",
        "div",
        "br",
        "li",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "title",
        "sec",
        "abstract",
        "table",
        "ul",
        "ol",
        "td",
        "th",
        "dl",
        "dt",
        "dd",
        "caption",
        "figcaption",
        "blockquote",
        "pre",
        "option",
        "article-title",
    ]
    + ["hr", "header", "footer", "main", "nav", "aside", "figure", "form", "fieldset", "legend"]
    + ["address", "details", "summary", "center", "thead", "tbody", "tfoot"]
    # the XML of journals (JATS), its line break and the rows and cells of its other tables too
    + ["break", "list", "list-item", "disp-formula", "disp-quote", "boxed-text", "def-item", "fn"]
    + ["table-wrap", "table-wrap-foot", "fig", "ref", "aff", "subtitle", "row", "entry"]
)
# parts of a reference or a name, written with nothing between them in some XML: a space
_APART = frozenset(
    ["label", "source", "year", "month", "day", "volume", "issue", "fpage", "lpage"]
    + ["surname", "given-names", "button"]
)
_STRUCK = frozenset(["del", "s", "strike"])
_VOID = frozenset(["img", "br", "hr", "input", "wbr", "col", "area", "link", "meta", "source"])
# What ends an element that has no end tag of its own, as HTML allows: the start of one of these,
# unless one of the others was opened inside it.
_ROWS = ["tr", "thead", "tbody", "tfoot"]
_NEXT_ENDS = {
    "p": (
        ["p", "div", "ul", "ol", "dl", "li", "dt", "dd", "table", "pre", "blockquote", "hr", "form"]
        + ["h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header", "footer", "main"]
        + ["nav", "aside", "figure", "figcaption", "fieldset", "address", "details", "center"],
        (),
    ),
    "li": (["li"], ("ul", "ol", "menu")),
    "dt": (["dt", "dd"], ("dl",)),
    "dd": (["dt", "dd"], ("dl",)),
    "td": (["td", "th"] + _ROWS, ("table",)),
    "th": (["td", "th"] + _ROWS, ("table",)),
    "tr": (_ROWS, ("table",)),
    "option": (["option"], ()),
}
# These go on past the end of the paragraph they were opened in, though never out of a cell.
_GO_ON = frozenset(["a", "b", "big", "code", "em", "font", "i", "small", "strong", "tt", "u"])
_CELL_ENDS = frozenset(["td", "th", "tr", "table", "caption"])
# Signs put among a page's words while it is read and gone from its text (`settled`): characters
# Unicode keeps for a program's own use. A raised part, a lowered part, the end of either; the
# edge of a link or a part of a formula; the brackets round a part of a formula; a link's start.
_SUP, _SUB, _END, _EDGE, _OPEN, _SHUT, _LINK = "\ufdd0\ufdd1\ufdd2\ufdd3\ufdd4\ufdd5\ufdd6"
# Signs of a page read for its sections (`_Marked`), never in the text of any other reading: where
# a heading begins (its number after it) and ends, a link to a place of the page or a raised sign,
# where a named place begins and ends, a table laid out in rows (its start, then the end of its
# head), and what is struck out; then the sixteen digits of their numbers.
MARKS = "".join(chr(code) for code in range(0xFDD7, 0xFDF0))
HEAD, HEAD_END, REF, PLACE, PLACE_END, TABLE, TABLE_END, STRUCK, STRUCK_END = MARKS[:9]
DIGITS = MARKS[9:]
_SIGNS = re.compile("[\ufdd0-\ufdef]")
_EDGES = _EDGE + _LINK
_FRACTION = re.compile(  # 1<sup>1</sup>/<sub>2</sub>, never after a letter or a bracket: a power
    r"(\d|(?<![\w)\]%s]))[%s]*%s[\s%s]*(\d{1,3})[\s%s]*%s"
    r"\s*(?:[/\u2215\u2044]\s*%s|\u2044)\s*(\d{1,3})(?!\d|%s?/)"
    % (_END + _EDGES, _EDGES, _SUP, _EDGES, _EDGES, _END, _SUB, _END)
)
_ONE_SIGN = re.compile("%s%s*([0-9.]+|\\w)%s*%s" % (_OPEN, _EDGE, _EDGE, _SHUT))
_BETWEEN = re.compile(r"(?<=\d)[%s%s%s]+(?=\.?\d)" % (_SUB, _END, _EDGES))
_PLAIN = {ord(c): None for c in _SUB + _END + _EDGES + "\u00ad\u200b\u2060\ufeff"}
_PLAIN.update({ord(_SUP): "^", ord(_OPEN): "(", ord(_SHUT): ")"})
# an image that stands for a sign: its other text is that sign, or names it; one that may be a
# sign or an arrow of the page's menu is said to be an image, for the reader to judge
_MAYBE_SIGN = frozenset(["<", ">", "+", "=", "\u2212"])
_SIGN_ALT = re.compile(
    r"(?:[\u2264\u2265\u2266\u2267\u2a7d\u2a7e\u00b1\u00d7\u00f7\u2260\u2248\u223c\u00b0\u00b5\u03bc]|[<>]="
    r"|(?:is )?(?:(?:less|greater|more|fewer) than(?: or equal(?: to)?)?|equals?(?: to)?"
    r"|at least|at most|approximately|plus|minus|plus or minus|times|micro|mu|alpha|beta|gamma))\Z",
    re.I,
)
# a table: how many inside one another are laid out, a cell too long for a row, the cells a
# whole page may be given for those that others stretch over, and what stands in such a cell
TABLE_DEPTH, CELL_LONG, SPANNED = 6, 2000, 20000
EMPTY, ABOVE, LEFT = "[empty]", "[as above]", "[as left]"
_NO_WORDS = re.compile(r"\[(?:image|empty|as above|as left)[^\]\n]*\]|[|\s]")
# a formula (MathML): what stands before the second or third part of each of these
FORMULA_DEPTH = 64
_FORMULA = {
    "mfrac": {2: "/"},
    "msup": {2: "^"},
    "msub": {2: _EDGE},
    "msubsup": {2: _EDGE, 3: "^"},
    "munder": {2: _EDGE},
    "mover": {2: _EDGE},
    "munderover": {2: _EDGE, 3: _EDGE},
    "mroot": {2: "^(1/"},  # the third root of 8 is 8^(1/3)
}
_GROUPS = frozenset(["mrow", "mstyle", "mpadded", "mfrac"])  # may hold several signs
# what a figure beside it is no part of: 1 before 1/2 is not 11/2, 5 after log10 is not log105
_APART_IN_MATH = frozenset(["mfrac", "msub", "msup", "msubsup", "munder", "mover", "munderover"])
_AGAIN = frozenset(["annotation", "annotation-xml"])  # a formula written a second time


def load_file(path, name):
    """A module of the plugin loaded by its path, leaving nothing behind beside it."""
    module = types.ModuleType(name)
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:  # compiled here: no cache file beside it
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin's own file
    return module


def load_gate(path=None):
    """The fetch gate's module, loaded from the plugin's hooks folder by its path, leaving
    nothing behind there."""
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.normpath(os.path.join(here, "..", "..", "..", "hooks", "fetch_gate.py"))
    return load_file(path, "cme_fetch_gate")


def load_sections():
    """The finder of a page's sections from beside this file (`page_sections.py`), loaded only
    when sections are asked for or a page is kept."""
    here = os.path.dirname(os.path.abspath(__file__))
    module = load_file(os.path.join(here, "page_sections.py"), "cme_page_sections")
    module.T = types.SimpleNamespace(**globals())
    return module


def load_pdf():
    """The PDF reader from beside this file (`pdf_text.py`), loaded only when a PDF came."""
    here = os.path.dirname(os.path.abspath(__file__))
    return load_file(os.path.join(here, "pdf_text.py"), "cme_pdf_text")


def is_pdf(raw):
    """True for bytes that begin as a PDF does, whatever type their server names."""
    return raw[:5] == b"%PDF-"


def read_pdf(raw, host, end, reader=None):
    """(exit code, outcome line, text) for an answer that is a PDF: the text its pages show.
    Only the bytes within the cap are looked at, and only within the deadline."""
    reader = reader or load_pdf()
    try:
        text, pages, whole = reader.text_of(raw[:MAX_BYTES], lambda: in_time(end))
    except reader.Locked:
        return EXIT_NOT_REACHED, "not reached: %s pdf locked" % host, ""
    if not text:
        why = "pdf without text" if whole else "pdf not read"
        return EXIT_NOT_REACHED, "not reached: %s %s" % (host, why), ""
    count = "%d page%s%s" % (pages, "" if pages == 1 else "s", "" if whole else ", not all read")
    line = "read: %s application/pdf %d (%s)" % (host, len(text), count)
    if len(raw) > MAX_BYTES:
        line += " (first %d bytes)" % MAX_BYTES
    return EXIT_READ, line, text


def load_hosts(gate):
    """The shipped hosts, read as the gate reads them from beside it (a fault there is raised,
    never an empty list). No other list is read (#573)."""
    hooks = os.path.dirname(os.path.abspath(gate.__file__))
    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))
    return hosts


class TooSlow(Exception):
    """The run's deadline has passed."""


def in_time(end):
    """Seconds left before `end` (a `time.monotonic()` value; None: no deadline). Raises
    TooSlow when none is left."""
    if end is None:
        return TIMEOUT
    left = end - time.monotonic()
    if left <= 0:
        raise TooSlow()
    return left


def nap(seconds):
    """A wait (the tests put a clock of their own in its place)."""
    time.sleep(seconds)


def jitter():
    """A number from 0 to 1 that spreads the waits of helpers that started together."""
    return random.random()  # noqa: S311 - a wait's spread, not a secret


class Pace:
    """The requests of one run to a paced service (`SPACING`): spaced apart, and a busy answer
    (`BUSY`) waited out with a growing, spread wait before the same address is asked again;
    never more than `BUSY_TRIES` waits, `BUSY_WAIT` seconds of them, nor a wait that leaves
    less than `RESERVE` of the run. Any other host is asked once, as it was."""

    def __init__(self):
        self.last, self.waited, self.waits = {}, 0.0, 0

    def ask(self, opener, url, host, end):
        """The answer of `opener` for `url`: the last busy one when the waits are spent."""
        while True:
            if host in SPACING:
                gap = self.last.get(host, -SPACING[host]) + SPACING[host] - time.monotonic()
                if gap > 0:
                    nap(min(gap, in_time(end)))
                self.last[host] = time.monotonic()
            in_time(end)
            answer = opener(url, end)
            if host not in SPACING or answer[0] not in BUSY:
                return answer
            wait = self.backoff(answer[1])
            if wait is None or in_time(end) - wait < RESERVE:
                return answer
            self.waits, self.waited = self.waits + 1, self.waited + wait
            nap(wait)

    def backoff(self, headers):
        """Seconds to wait before the next try, or None when no more waiting is allowed. A
        `Retry-After` of whole seconds is kept to, as a floor; one in any other form (a date,
        four digits or more) asks for more than a run waits, and ends the waiting."""
        if self.waits >= BUSY_TRIES:
            return None
        wait = BUSY_FIRST * 2**self.waits * (0.5 + jitter())
        after = str((headers or {}).get("Retry-After") or "").strip()
        if after and not re.match(r"[0-9]+\Z", after):  # a date: none is waited for
            return None
        if after:
            wait = max(wait, float(after))
        return wait if self.waited + wait <= BUSY_WAIT else None


def settled(text):
    """A page's text with the signs of `_Text` settled: `1 1/2` for a fraction of raised and
    lowered figures, `^` before any other raised part, a space where two figures touch that are
    not one number (a note's number and a dose, a base and what stands lower), and characters
    that show nothing (a soft hyphen) gone."""
    if _SIGNS.search(text):
        for pattern, change in _SETTLED:
            text = pattern.sub(change, text)
    return text.translate(_PLAIN)


_SETTLED = (
    (_FRACTION, lambda m: "%s%s/%s%s" % (m[1] and m[1] + " ", m[2], m[3], _EDGE)),
    (_ONE_SIGN, lambda m: _EDGE + m[1] + _EDGE),
    (_BETWEEN, lambda m: " "),
)
_PLAIN_ONE = re.compile("[%s]" % re.escape("".join(chr(code) for code in _PLAIN)))


def settled_round_marks(text):
    """`settled`, for a text that holds the signs of `_Marked`: they are taken out, the text is
    settled as it would be without them, and each is put back in its place (one that stood inside
    what was changed, after it). So no sign can come between two figures, nor part one number."""
    parts = re.split("([%s]+)" % MARKS, text)
    text, at, places = "".join(parts[::2]), 0, []
    for words, signs in zip(parts[::2], parts[1::2]):
        at += len(words)
        places.append([at, signs])
    steps = _SETTLED if _SIGNS.search(text) else ()
    for pattern, change in steps + ((_PLAIN_ONE, lambda m: _PLAIN[ord(m[0])] or ""),):
        out, last, size, place = [], 0, 0, 0
        for found in pattern.finditer(text):
            while place < len(places) and places[place][0] <= found.start():
                places[place][0] += size - last
                place += 1
            new = change(found)
            out += [text[last : found.start()], new]
            size += found.start() - last + len(new)
            last = found.end()
            while place < len(places) and places[place][0] < last:
                places[place][0] = size
                place += 1
        for later in places[place:]:
            later[0] += size - last
        out.append(text[last:])
        text = "".join(out)
    out, last = [], 0
    for at, signs in places:
        out += [text[last:at], signs]
        last = at
    return "".join(out) + text[last:]


def spans(attrs, name):
    """How many columns or rows a cell takes, as the page writes it (0: one column, but all the
    rows that are left)."""
    value = (attrs.get(name) or "").strip()
    least = 1000 if name == "rowspan" else 1
    return min(int(value) or least, 1000) if re.match(r"[0-9]{1,5}\Z", value) else 1


class _Struck:
    """An element struck out by its style, and what is open inside it: so that the mark ends
    where the element does, its end tag written or not."""

    def __init__(self, tag, in_cell, goes_on=False):
        self.tag, self.inner, self.count = tag, [], {}
        self.goes_on = goes_on or tag in _GO_ON
        self.in_cell = in_cell and tag not in ("table", "tr", "thead", "tbody", "tfoot")

    def begins(self, tag):
        """An element begins. True when that ends this one."""
        ends, kept_by = _NEXT_ENDS.get(self.tag, ((), ()))
        if self.in_cell and tag in _NEXT_ENDS["td"][0]:  # the next cell or row ends all in one
            return not self.count.get("table")
        return tag in ends and not any(self.count.get(name) for name in kept_by)

    def open(self, tag):
        self.inner.append(tag)
        self.count[tag] = self.count.get(tag, 0) + 1

    def ends(self, tag):
        """An end tag is met: `own` when it is this element's, `around` when it ends one that
        this lies in, else None."""
        if self.count.get(tag):
            while True:
                last = self.inner.pop()
                self.count[last] -= 1
                if last == tag:
                    return None
        if tag == self.tag:
            return "own"
        if self.goes_on:
            around = tag in _CELL_ENDS
        elif tag == "p":  # a stray one ends no block
            around = self.tag not in _BLOCK
        else:
            around = tag in _BLOCK and tag not in ("br", "hr", "break") or tag == "body"
        return "around" if around else None


class _Table:
    """The rows of one open table, as places in the parts of the page around it."""

    def __init__(self, start):
        self.start, self.rows, self.cell, self.group = start, [], None, 0
        self.plain = False  # not to be laid out: it holds a table, or a cell of no known column
        self.heads, self.data = set(), set()  # the groups of a head; the rows with a cell of data
        self.names = {}  # the columns that the other tables of journals name: name -> place

    def row(self):
        self.rows.append((self.group, []))

    def begin(self, at, attrs):
        if not self.rows:
            self.row()
        place, wide = None, spans(attrs, "colspan")
        first = attrs.get("namest") or attrs.get("colname")
        if first or "spanname" in attrs:
            place = self.names.get(first)
            if place is None:
                self.plain = True
            elif attrs.get("nameend"):
                wide = self.names.get(attrs["nameend"], -1) - place + 1
                self.plain = self.plain or wide < 1
        more = attrs.get("morerows") or ""  # the other tables of journals count from 0
        down = int(more) + 1 if re.match(r"[0-9]{1,3}\Z", more) else spans(attrs, "rowspan")
        self.cell = [at, None, wide, down, place]
        self.rows[-1][1].append(self.cell)

    def column(self, attrs):
        """A column is named (`colspec`), in its order or by its number."""
        number = attrs.get("colnum") or ""
        place = int(number) - 1 if re.match(r"[1-9][0-9]{0,2}\Z", number) else len(self.names)
        self.names[attrs.get("colname") or "column %d" % place] = place

    def end(self, at):
        if self.cell is not None:
            self.cell[1] = at
            self.cell = None


class _Text(html.parser.HTMLParser):
    """The text of a page: the title of its head kept apart, nothing of a script or a style,
    a line break at a block, a table's row on one line with every cell in its column, `^`
    before a superscript or a power, `/` in a fraction, and what is struck out said to be."""

    def __init__(self, kind="html"):
        super().__init__(convert_charrefs=True)
        if kind == "xml":  # a title of XML holds markup; newer Pythons read it as bare text
            self.RCDATA_CONTENT_ELEMENTS = ()
        self.math = []  # the open elements of a formula: [name, parts so far, what ends it]
        self.mute = None  # how many of them were open where one that repeats the formula began
        self.either = None  # one formula in several forms: [TeX's place in the parts, MathML seen]
        self.tables, self.spanned = [], 0
        self.struck, self.links = [], []  # open elements struck out by their style; open links
        self.parts, self.title, self.skip, self.head, self.in_title = [], [], 0, False, False

    def handle_starttag(self, tag, attrs):
        tag = tag.rpartition(":")[2]
        if tag == "head":
            self.head = True
            return
        if tag == "body":  # the end tag of a head is optional: a body ends what came before
            self.skip, self.head = 0, False
        self.in_title = self.head and tag == "title"
        while self.struck and self.struck[-1].begins(tag):
            self.end_struck()
        style = next((v.lower() for k, v in attrs if k == "style" and v), "")
        struck = "line-through" in style and tag not in _VOID
        if self.struck and not struck and tag not in _VOID:
            self.struck[-1].open(tag)
        if tag in _SKIP:
            self.skip += 1
            if tag == "svg":
                self.image("")
        elif tag in _BLOCK:
            self.parts.append("\n")
            self.table(tag, attrs)
        elif tag in _APART:
            self.parts.append(" ")
        elif tag == "sup":
            self.parts.append(_SUP)  # 10^9/L, m^2: a raised figure is not the next digit
        elif tag == "sub":
            self.parts.append(_SUB)
        elif tag == "a" or tag == "xref":  # a place that only has a name is no link
            keys = {key for key, _value in attrs}
            link = tag == "xref" or "href" in keys or not keys & {"name", "id"}
            self.links.append(link)
            if link:
                self.parts.append(_LINK)
        elif tag in _STRUCK:
            self.strike()
        elif tag == "img":
            self.image(" ".join((dict(attrs).get("alt") or "").split()))
        elif tag == "inline-graphic":
            self.parts.append(" [image] ")
        elif tag == "alternatives":
            self.either = [None, False]
        elif tag == "tex-math":
            if self.either:
                self.either[0] = [len(self.parts), None]
        elif tag == "colspec" or tag == "tgroup":
            if self.tables and tag == "colspec":
                self.tables[-1].column(dict(attrs))
            elif self.tables:  # a part of the table with columns of its own
                self.tables[-1].names, self.tables[-1].group = {}, self.tables[-1].group + 1
        elif self.math or tag == "math":
            self.formula(tag, attrs)
        if struck:
            self.struck.append(_Struck(tag, bool(self.tables)))
            self.strike()

    def image(self, alt):
        """An image: the sign it stands for; in a table, where a tick may be the whole of a
        cell, that there is one. Any other image shows nothing."""
        if _SIGN_ALT.match(alt):
            self.parts.append(alt if len(alt) < 3 else " %s " % alt)
        elif alt in _MAYBE_SIGN:
            self.parts.append(" [image: %s] " % alt)
        elif self.tables and self.tables[-1].cell:
            self.parts.append(" [image%s] " % (alt and ": " + re.sub(r"[\[\]]", "", alt[:60])))

    def table(self, tag, attrs):
        """A table, a row or a cell begins; what is nested deeper than TABLE_DEPTH is left as
        its cells' lines."""
        if tag == "table":
            self.tables.append(_Table(len(self.parts)))
            return
        if not self.tables:
            return
        table = self.tables[-1]
        if tag in ("tr", "row"):
            table.end(len(self.parts))
            table.row()
        elif tag in ("td", "th", "entry"):
            table.end(len(self.parts))
            table.begin(len(self.parts), dict(attrs))
        elif tag in ("thead", "tbody", "tfoot"):  # no cell reaches from one into the next
            table.group += 1

    def end_table(self):
        """The table that ends is written row by row in the place of its cells' lines."""
        table = self.tables.pop()
        table.end(len(self.parts))
        if self.tables:
            self.tables[-1].plain = True
        if len(self.tables) < TABLE_DEPTH and not table.plain:
            laid = self.laid_out(table)
            if laid is not None:
                self.parts[table.start :] = laid

    def laid_out(self, table):
        """The parts of a table with ` | ` between two cells and one line for each row; a cell
        with nothing in it, and one that a cell above or to the left stretches over, say so, so
        that a dose stays under its own heading. None for a table that only lays out the page
        (one column, or a cell too long for a row) and for one stretched past SPANNED."""
        texts, out, at, held, group = [], [], table.start, {}, 0
        for _group, cells in table.rows:
            row = []
            for start, end, *_rest in cells:
                lines = "".join(self.parts[start:end]).split("\n")
                lines = [line for line in (" ".join(line.split()) for line in lines) if line]
                text = self.in_cell(lines)
                if self.shown_length(text) > CELL_LONG:
                    return None
                text = text.replace(" | ", " \u00a6 ")
                row.append(text if _SIGNS.sub("", text).strip() else EMPTY)
            texts.append(row)
        if all(len(row) < 2 for row in texts):
            return None
        for (now, cells), row in zip(table.rows, texts):
            if now != group:
                group, held = now, {}
            line, column = [], 0
            for (start, end, wide, down, place), text in zip(cells, row):
                out += self.parts[at:start]  # a caption, or words between two rows
                at = end
                column = self.fill(line, column, held)
                while place is not None and column < place and self.room():  # columns passed over
                    line.append(ABOVE if column in held else EMPTY)
                    column += 1
                if place is not None and (column != place or place in held):
                    return None
                alone = len(cells) == 1 and not held and down == 1 and not place
                for step in range(1 if alone else wide):
                    if step and not self.room():
                        return None
                    line.append(LEFT if step else text)
                    if down > 1:
                        held[column] = down
                    column += 1
            self.fill(line, column, held)
            if self.spanned > SPANNED:
                return None
            held = {place: left - 1 for place, left in held.items() if left > 1}
            if any(text != EMPTY for text in row):
                out.append("\n" + " | ".join(line) + "\n")
        return out + self.parts[at:]

    in_cell = staticmethod("; ".join)  # the lines of a cell as one
    shown_length = staticmethod(len)

    def room(self):
        """True while the page may still be given a cell for one that another stretches over."""
        self.spanned += 1
        return self.spanned <= SPANNED

    def fill(self, line, column, held):
        """The next free column of a row, those a cell above reaches into filled up to it."""
        while column in held and self.room():
            line.append(ABOVE)
            column += 1
        return column

    def formula(self, tag, attrs):
        """An element of a formula begins: the sign its place in the one around it calls for,
        and brackets round a part of several signs, so that (a+b)/c is not a+b/c."""
        end = ""
        if len(self.math) >= FORMULA_DEPTH:  # no formula nests so deep: its signs are left out
            return
        if tag == "math" and self.either:
            place, self.either[1] = self.either[0], True
            if place and place[1]:  # the same formula in TeX before it
                self.parts[place[0] : place[1]] = [""] * (place[1] - place[0])
                self.either[0] = None  # once: a formula may come in many parts
        if self.math:
            around = self.math[-1]
            around[1] += 1
            if around[0] in _FORMULA:
                self.parts.append(_FORMULA[around[0]].get(around[1], ""))
                if tag in _GROUPS:
                    self.parts.append(_OPEN)
                    end = _SHUT
            elif around[0] == "mfenced" and around[1] > 1:
                self.parts.append(",")
        if tag in _APART_IN_MATH:
            if tag == "mfrac":
                self.parts.append(_EDGE)
            end = _EDGE + end
        elif tag == "math":  # the text beside a formula is no part of its figures
            self.parts.append(_EDGE)
            end = _EDGE + end
        elif tag == "msqrt":
            self.parts.append("\u221a" + _OPEN)
            end += _SHUT
        elif tag == "mroot":
            end = ")" + end
        elif tag == "mfenced":
            named = dict(attrs)
            self.parts.append(named.get("open", "(") or "")
            end = (named.get("close", ")") or "") + end
        elif tag in ("mtr", "mlabeledtr"):
            self.parts.append("\n")
        elif tag in ("mtd", "mspace"):
            self.parts.append(" ")
        elif tag in _AGAIN and self.mute is None:
            self.mute = len(self.math)
        self.math.append([tag, 0, end])

    def end_struck(self):
        self.struck.pop()
        self.unstrike()

    def strike(self):
        self.parts.append("[struck out: ")

    def unstrike(self):
        self.parts.append("]")

    def handle_endtag(self, tag):
        tag = tag.rpartition(":")[2]
        while self.struck:
            ended = self.struck[-1].ends(tag)
            if ended:
                self.end_struck()
            if ended != "around":
                break
        if tag == "head":
            self.head = False
        elif tag == "title":
            self.in_title = False
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            if tag == "table":
                if self.tables:
                    self.end_table()
            elif self.tables and tag in ("td", "th", "entry", "tr", "row"):
                self.tables[-1].end(len(self.parts))
            elif self.tables and tag in ("thead", "tbody", "tfoot"):
                self.tables[-1].group += 1
            self.parts.append("\n")
        elif tag in _APART:
            self.parts.append(" ")
        elif tag == "sup" or tag == "sub":
            self.edge(_SUP if tag == "sup" else _SUB, _END)
        elif tag == "a" or tag == "xref":
            if self.links and self.links.pop():
                self.edge(_LINK, _EDGE)
        elif tag in _STRUCK:
            self.unstrike()
        elif tag == "alternatives":
            self.either = None
        elif tag == "tex-math":
            if self.either and self.either[0]:
                place = self.either[0]
                place[1] = len(self.parts)
                if self.either[1]:  # the formula was read already
                    del self.parts[place[0] :]
        elif self.math:
            while tag in [m[0] for m in self.math]:
                last = self.math.pop()
                if self.mute is not None and len(self.math) <= self.mute:
                    self.mute = None
                self.parts.append(last[2])
                if last[0] == tag:
                    break

    def edge(self, start, end):
        """The sign for an element's end; none at all for one that holds nothing."""
        if self.parts and self.parts[-1] == start:
            self.parts.pop()
        else:
            self.parts.append(end)

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.skip and self.mute is None:  # a line of the file is no line of a cell
            self.parts.append(data.replace("\n", " ") if self.tables else data)


class Page(str):
    """A page's text, with what it was made from (`body` and its `kind`), so that its sections can
    be told apart when they are asked for (`page_sections.py`)."""

    body, kind = "", "plain"


def page_text(text, body, kind):
    page = Page(text)
    page.body, page.kind = body, kind
    return page


# The parts of a journal's XML that hold sections, and those that are sections with a name of
# their own where the page gives none.
_SECTIONS = frozenset(["sec", "section", "app", "abstract", "trans-abstract", "ref-list"])
_SECTIONS |= frozenset(["fn-group", "glossary", "ack", "floats-group"])
_NAMED = {
    "abstract": "Abstract",
    "trans-abstract": "Abstract",
    "body": "Article text",
    "ref-list": "References",
    "fn-group": "Notes",
    "glossary": "Abbreviations",
    "ack": "Acknowledgements",
    "floats-group": "Tables and figures",
}
_FLOATS = frozenset(["table-wrap", "fig", "boxed-text"])
_NESTED = _SECTIONS | _FLOATS | frozenset(["front", "body", "caption", "list", "def-list", "ref"])
_NESTED |= frozenset(["disp-quote", "verse-group"])
_HEADING = re.compile(r"h([1-6])\Z")
# What holds a heading and its text: the page goes on after it where it was before. The second list
# is only named, since a page's columns and frames are written with them too.
_HOLDS = frozenset(["aside", "section", "article", "figure", "details", "dialog", "nav"])
_HOLDS |= frozenset(["blockquote"])
_MAY_HOLD = frozenset(["div", "li", "td", "dd", "ul", "ol", "table", "main", "header", "form"])
_MAY_HOLD |= frozenset(["fieldset", "center"])
_BESIDE = _HOLDS - frozenset(["section", "article"])  # no part of the page's order of headings
# A named place without a name: a list, an item of one, a new line in the same paragraph.
LIST, ITEM, BREAK = 1, 2, 3
_PARTS = {"ul": LIST, "ol": LIST, "dl": LIST, "list": LIST, "def-list": LIST, "br": BREAK}
_PARTS.update({"break": BREAK, "li": ITEM, "dd": ITEM, "list-item": ITEM, "fn": ITEM})
_SIGN = (
    r"(?:\d{1,3}|[A-Za-z]|[ivx]{2,4}|[*\u2020\u2021\u00a7\u00b6#|\u2016\u2217\u0394\u25ca]{1,3})"
)
_LINK_SIGN = re.compile(
    r"[(\[]?%s(?:[,;]%s){0,5}[)\]]?\Z" % (_SIGN, _SIGN)
)  # a link that is no more
RAISED = 60  # characters of a raised part that are kept to look for its note
_HEAD_MARK = re.compile("%s[%s]{4}|%s" % (HEAD, DIGITS, HEAD_END))


class _Marked(_Text):
    """`_Text` with signs that say where a heading, a table and a named place stand and what a
    link points to. Without them its text is `_Text`'s own: that reading is not changed."""

    def __init__(self, kind="html"):
        super().__init__(kind)
        self.xml = kind == "xml"
        self.heads, self.refs, self.places = [], [], []  # what the signs' numbers stand for
        self.open_places, self.inside, self.heading = [], [], None
        self.strikes, self.open_strikes, self.deleted = [], [], []  # what is struck out
        self.holders, self.held, self.now = [], {}, None  # open boxes; the heading in force
        # open raised parts [where it begins, places, the links in it] and links [where it begins,
        # places, whether to a reference, whether within the page, whether a raised part in it was given]
        self.raised, self.around = [], []

    def put(self, sign, kept, value):
        """The sign with the number of `value` in `kept`; False where nothing is shown."""
        number = len(kept)
        if self.skip or self.head or number > 0xFFFF:
            return False
        kept.append(value)
        self.parts.append(sign + self.digits(number))
        return True

    @staticmethod
    def digits(number):
        return "".join(DIGITS[number >> step & 15] for step in (12, 8, 4, 0))

    def handle_starttag(self, tag, attrs):
        name, given = tag.rpartition(":")[2], dict(attrs)
        while self.open_places and self.open_places[-1][0].begins(name):
            self.end_place()
        while self.deleted and self.deleted[-1][0].begins(name):
            self.end_deleted()
        if name == "a" or name == "xref":
            self.link(name, given)
        super().handle_starttag(tag, attrs)
        if name in _STRUCK:
            strike = self.open_strikes[-1]
            element = _Struck(name, bool(self.tables), goes_on=name != "del")
            self.deleted.append((element, strike))
        elif self.deleted and name not in _VOID:
            self.deleted[-1][0].open(name)
        if name == "sup":
            targets = list(self.around[-1][1]) if self.around else []
            self.raised.append([len(self.parts), targets, []])
        elif self.tables and name in ("td", "entry", "thead"):
            table = self.tables[-1]
            if name == "thead":
                table.heads.add(table.group)
            else:
                table.data.add(len(table.rows) - 1)
        if name in (_SECTIONS if self.xml else _HOLDS | _MAY_HOLD):
            self.holders.append([name, len(self.heads), self.now])
            self.held[name] = self.held.get(name, 0) + 1
        level = self.level_in_xml(name) if self.xml else self.level(name, given)
        if level and self.put(HEAD, self.heads, level + [self.beside()]):
            self.now = len(self.heads) - 1
            self.heading = name if level[1] is None and name not in _FLOATS else None
        place, first = given.get("id") or (name == "a" and given.get("name")), len(self.places)
        item = bool(self.held.get("li")) or "ref" in self.inside
        for value in ([place, item] if place else None, _PARTS.get(name)):
            if value:
                self.put(PLACE, self.places, value)
        begun = range(first, len(self.places))
        if name in _VOID or name == "break":
            self.parts += [PLACE_END + self.digits(number) for number in begun]
        elif begun:
            self.open_places.append((_Struck(name, bool(self.tables)), begun))
        elif self.open_places:
            self.open_places[-1][0].open(name)

    def beside(self):
        """The heading that a box (an aside, a figure) stands under, for a heading inside it."""
        for name, _heads, now in reversed(self.holders[-50:]):
            if name in _BESIDE:
                return now
        return None

    def link(self, name, given):
        """A link begins: a sign for each place it names. One to a list of references is told
        apart."""
        cited = name == "xref" and given.get("ref-type") == "bibr"
        targets = self.targets(name, given)
        for target in targets:
            self.put(REF, self.refs, ["cite", target] if cited else target)
        here = "#" in (given.get("href") or "#")  # a sign when nothing else says so
        self.around.append([len(self.parts), targets, cited, here, False])

    def end_link(self):
        """A link ends: one that is a sign alone (`*`) has its note where it leads."""
        start, targets, cited, here, given = self.around.pop()
        text = " ".join(self.bare(self.parts[start:]).split())
        sign = "" if cited else text
        if self.raised and self.raised[-1][0] <= start:
            self.raised[-1][2].append((start, len(self.parts), sign, targets))
        elif _LINK_SIGN.match(text) and not given:
            self.put(REF, self.refs, ["sup", sign if here else "", targets, text])

    def end_raised(self):
        """A raised part ends, for the notes it may point to: what it says (`a`, `a,b`, `(1)`), but
        for the links in it, which are given each for itself; the places it links to; and all it
        shows, by which it is found in its line."""
        start, targets, links = self.raised.pop()
        shown, rest, at = " ".join(self.bare(self.parts[start:]).split()), "", start
        for first, last, text, places in links:
            rest += self.bare(self.parts[at:first]) + " "
            at = last
            if text:
                self.put(REF, self.refs, ["sup", text[:RAISED], places, ""])
        rest = " ".join((rest + self.bare(self.parts[at:])).split())
        if self.around and self.around[-1][0] < start:
            self.around[-1][4] = True
        if shown:
            self.put(REF, self.refs, ["sup", rest[:RAISED], targets, "^" + shown[:RAISED]])

    @staticmethod
    def bare(parts):
        return _SIGNS.sub("", re.sub("[%s][%s]{4}" % (MARKS[:9], DIGITS), "", "".join(parts)))

    def strike(self):
        super().strike()
        held = self.put(STRUCK, self.strikes, True)
        self.open_strikes.append(len(self.strikes) - 1 if held else None)

    def unstrike(self):
        super().unstrike()
        if self.open_strikes:
            self.end_strike(self.open_strikes.pop())

    def end_strike(self, number):
        if number is not None:
            self.parts.append(STRUCK_END + self.digits(number))

    def end_deleted(self):
        """What a `<del>` stood in has ended, without its end tag: it ends here, unless that tag
        still comes, since the text says `]` only then."""
        self.end_strike(self.deleted.pop()[1])

    def end_holder(self, name):
        """A box ends: where a heading began in it, what follows is no part of that heading's
        section but goes on with the one before the box."""
        if not self.held.get(name):
            return
        while True:
            last, heads, now = self.holders.pop()
            self.held[last] -= 1
            if last == name:
                break
        sure = self.xml or name in _HOLDS
        if len(self.heads) > heads and self.put(HEAD, self.heads, ["back", now, sure]) and sure:
            self.now = now

    @staticmethod
    def targets(name, given):
        """The places of the page that a link names."""
        if name == "xref":
            return (given.get("rid") or "").split()
        target = (given.get("href") or "").partition("#")[2]
        return [urllib.parse.unquote(target)] if target else []

    @staticmethod
    def level(name, given):
        """[level, None] of an HTML element that is a heading, else None."""
        found = _HEADING.match(name)
        if found:
            return [int(found[1]), None]
        if (given.get("role") or "").strip().lower() == "heading":
            value = (given.get("aria-level") or "").strip()
            return [int(value) if re.match(r"[1-9]\Z", value) else 2, None]
        return None

    def level_in_xml(self, name):
        """[level, the name of a part that has none of its own] where a section of XML begins."""
        around = self.inside[-1] if self.inside else ""
        floats = "floats-group" in self.inside
        if name in _NESTED and len(self.inside) < 200:
            self.inside.append(name)
        depth = sum(1 for part in self.inside if part in _SECTIONS)
        if name == "title":
            return [1 + max(1, depth), None] if around in _SECTIONS else None
        if name == "article-title":
            return [1, None] if around == "front" else None
        if name in _NAMED:
            return [1 + max(1, depth), _NAMED[name]]
        return [2 + depth, None] if floats and name in _FLOATS else None

    def end_place(self):
        self.parts += [PLACE_END + self.digits(n) for n in self.open_places.pop()[1]]

    def handle_endtag(self, tag):
        name = tag.rpartition(":")[2]
        if name == self.heading:
            self.parts.append(HEAD_END)
            self.heading = None
        if self.xml and name in self.inside:
            while self.inside.pop() != name:
                pass
        if name == "sup" and self.raised:
            self.end_raised()
        elif (name == "a" or name == "xref") and self.around:
            self.end_link()
        while self.deleted:
            ended = self.deleted[-1][0].ends(name)
            if ended == "own":
                self.deleted.pop()  # its `]` and its sign come from `unstrike`
            elif ended:
                self.end_deleted()
            if ended != "around":
                break
        if name == "table":  # its rows are written at its end: a place in it ends after them
            super().handle_endtag(tag)
        while self.open_places:
            ended = self.open_places[-1][0].ends(name)
            if ended:
                self.end_place()
            if ended != "around":
                break
        if name != "table":
            super().handle_endtag(tag)
        self.end_holder(name)

    def laid_out(self, table):
        """A table in rows is one thing: a heading in a cell of it begins no section. A sign
        stands after the last row of its head: those of a `thead`, or the first with `th` alone."""
        laid = super().laid_out(table)
        if laid is None:
            return None
        head = 0
        for number, (group, cells) in enumerate(table.rows):
            if group not in table.heads and number in table.data:
                break
            shown = [self.bare(self.parts[start:end]).strip() for start, end, *_rest in cells]
            head += any(shown)
        out, rows = ["\n" + TABLE], 0
        for part in laid:
            out.append(_HEAD_MARK.sub("", part))
            if (
                part[:1] == "\n" and part.strip()
            ):  # a row: no other part holds a line's end and words
                rows += 1
                if rows == head:
                    out.append(TABLE)
        return out + [TABLE_END + "\n"]

    @staticmethod
    def shown_length(text):
        return len(text.translate(_UNMARKED))

    def in_cell(self, lines):
        """The lines of a cell as one; a line that is signs alone is no line of it."""
        text, any_shown = "", False
        for line in lines:
            shown = bool(line.translate(_UNMARKED).strip())
            text += "; " + line if shown and any_shown else line
            any_shown = any_shown or shown
        return text

    def edge(self, start, end):
        at = len(self.parts)
        while at and self.parts[at - 1] and self.parts[at - 1][0] in MARKS:
            at -= 1
        if at and self.parts[at - 1] == start:
            del self.parts[at - 1]
        else:
            self.parts.append(end)

    def image(self, alt):
        super().image(alt.translate(_UNMARKED))

    def handle_data(self, data):
        super().handle_data(data.translate(_UNMARKED))


_UNMARKED = {ord(c): None for c in MARKS}


def marked(page, end=None):
    """(text with its signs, headings, links and raised signs, named places) of an HTML or XML
    page."""
    parser = _Marked(page.kind)
    body = cdata_as_text(page.body) if page.kind == "xml" else page.body
    for at in range(0, len(body), CHUNK):
        in_time(end)
        parser.feed(body[at : at + CHUNK])
    parser.close()
    return settled_round_marks("".join(parser.parts)), parser.heads, parser.refs, parser.places


def family(content_type, body=""):
    """`html`, `xml`, `plain` (text or JSON, printed as it came) or None (not text)."""
    kind = (content_type or "").split(";")[0].strip().lower()
    if "html" in kind:
        return "html"
    if "xml" in kind:
        return "xml"
    if kind.startswith("text/") or "json" in kind or not kind:
        return "html" if body.lstrip()[:1] == "<" else "plain"
    return None


def binary(raw, body):
    """True for bytes that are no text whatever their type says: packed (gzip), holding a NUL,
    or one character in ten of the first 2048 a control character or one that did not decode."""
    start = body[:2048]
    odd = sum(1 for c in start if c == "\ufffd" or (c < " " and c not in "\t\n\r\f\v"))
    return raw[:2] == b"\x1f\x8b" or "\x00" in start or odd * 10 > len(start)


def cdata_as_text(body):
    """An XML body with each CDATA section written as escaped text; one pass, and a section
    that never ends is left as it stands."""
    parts, at = [], 0
    while True:
        start = body.find("<![CDATA[", at)
        end = body.find("]]>", start + 9) if start >= 0 else -1
        if end < 0:
            parts.append(body[at:])
            return "".join(parts)
        parts += [body[at:start], html.escape(body[start + 9 : end])]
        at = end + 3


def as_text(body, kind, end=None):
    """(text, title) of a page of `family` `kind`: markup dropped for HTML and XML, each line
    with its white space folded, empty lines dropped. One pass over the page; the markup is
    read a piece at a time, and TooSlow is raised once `end` has passed."""
    if kind == "plain":
        return body.strip(), ""
    if kind == "xml":  # a CDATA section is text
        body = cdata_as_text(body)
    parser = _Text(kind)
    for at in range(0, len(body), CHUNK):
        in_time(end)
        parser.feed(body[at : at + CHUNK])
    parser.close()
    lines = (" ".join(line.split()) for line in settled("".join(parser.parts)).split("\n"))
    text = "\n".join(line for line in lines if line)
    if not _NO_WORDS.sub("", text):  # images and empty cells alone are no page
        text = ""
    return text, " ".join("".join(parser.title).split())


def obstacle(text, title="", kind="html"):
    """What stands where the page should be (`browser check`, `sign-in`, `needs a browser`,
    `no text`), or None for a page that was read. Only an HTML page is looked at for markers,
    and only a short one: a long page that speaks of a sign-in is a page."""
    if not text:
        return "needs a browser" if kind == "html" else "no text"
    if kind != "html" or len(text) >= SHORT_TEXT:
        return None
    seen = " ".join((title + " " + text).lower().split())
    for name, words in MARKERS:
        if any(word in seen for word in words):
            return name
    return None


# Bytes 0x80 to 0x9f are controls in ISO 8859 and signs (a dash, a quote) in windows-1252: a
# page that names the first and holds them means the second, and every browser reads it so.
_C1 = {code: bytes([code]).decode("cp1252", "replace") for code in range(0x80, 0xA0)}


def decode(raw, content_type):
    """The bytes as text: by the mark of UTF-8 at their start, else the header's charset, else
    the one the page names in its first lines (`<meta charset>`, an XML declaration), else
    UTF-8, else windows-1252. A name is taken only from `CHARSETS`: a page does not choose its
    decoder among all the interpreter has (one of them, punycode, takes minutes over a large
    page). A page of UTF-8 with a few bytes that are not is still one: only those are lost."""
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", "replace")
    names = [m.group(1) for m in [re.search(r"charset=\"?([\w-]+)", content_type or "", re.I)] if m]
    meta = re.search(rb"(?:charset|encoding)\s*=\s*[\"']?([\w-]+)", raw[:2048], re.I)
    if meta and not re.match(rb"utf-?16", meta.group(1), re.I):  # it was read as single bytes
        names.append(meta.group(1).decode("ascii", "replace"))
    for name in [name for name in names if CHARSETS.match(name.lower())] + ["utf-8"]:
        try:
            text = raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            if name.lower() in ("utf-8", "utf8"):
                text = raw.decode("utf-8", "replace")
                lost = text.count("\ufffd")
                if sum(1 for c in text if c > "\x7f") >= 2 * lost:  # no fewer read than lost
                    return text
            continue
        return text.translate(_C1) if re.match(r"iso-8859|latin", name, re.I) else text
    return raw.decode("cp1252", "replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # every next address is judged before it is requested


def get(url, end=None):
    """(status, headers, bytes) for one GET, no redirect followed, no cookie kept or sent.
    Raises OSError or `http.client.HTTPException` when the request could not be made, TooSlow
    when `end` passes before the answer is whole. The default `opener` of `read`."""
    opener = urllib.request.build_opener(_NoRedirect)
    # the gate reads printable ASCII; a quote or bracket in a query is sent percent-encoded
    url = urllib.parse.quote(url, safe=_SAFE)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        with opener.open(request, timeout=max(1, min(TIMEOUT, in_time(end)))) as answer:
            parts, size = [], 0
            while size <= MAX_BYTES:  # a piece at a time: a line that drips is not waited out
                in_time(end)
                part = answer.read1(min(CHUNK, MAX_BYTES + 1 - size))
                if not part:
                    break
                parts.append(part)
                size += len(part)
            return answer.status, answer.headers, b"".join(parts)
    except urllib.error.HTTPError as error:
        return error.code, error.headers, b""


def read(url, gate, hosts, opener=get):
    """(exit code, outcome line, text) for one address. Each address requested, the first and
    every redirect's, is first judged by the gate, against the shipped list alone. The whole
    of it ends within DEADLINE."""
    host = gate.host_of(url)[0] or "-"
    return beside_clock(lambda end: _read(url, gate, hosts, opener, end, Pace()), host)


def beside_clock(job, host):
    """What `job(end)` returns, or `too slow` for `host` once DEADLINE has passed, whatever
    the job is doing then: the job is done beside a clock."""
    end, done = time.monotonic() + DEADLINE, []

    def work():
        try:
            done.append(job(end))
        except BaseException as error:  # handed to the caller below
            done.append(error)

    # The work is done beside a clock: no step of it, an answer's first lines dripped or a
    # page slow to turn into text, can hold the run past the deadline.
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(DEADLINE)
    if done and not isinstance(done[0], BaseException):
        return done[0]
    if done and not isinstance(done[0], TooSlow):
        raise done[0]
    return EXIT_NOT_REACHED, "not reached: %s too slow" % host, ""


def _read(url, gate, hosts, opener, end, pace, seen=None):
    """`read` within the time `end` leaves, requests paced by `pace`; the bytes of a page
    answered with status 200 are added to the list `seen`, when there is one."""
    for _hop in range(MAX_HOPS + 1):
        allowed, code, host = gate.judge(url, hosts)
        if not allowed:
            return EXIT_REFUSED, "refused: %s" % (host or code), ""
        answer = None
        for _attempt in range(TRIES):  # a dropped line is tried once more; a refusal is not
            try:
                answer = pace.ask(opener, url, host, end)
                break
            except (OSError, http.client.HTTPException) as error:
                if re.search(r"\b(403|407)\b", str(error)) and "unnel" in str(error):
                    return EXIT_NOT_ALLOWED, "not allowed: %s" % host, ""
        if answer is None:
            return EXIT_NOT_REACHED, "not reached: %s no answer" % host, ""
        status, headers, raw = answer
        if status in REDIRECTS:
            target = headers.get("Location") if headers is not None else None
            if not target:
                return EXIT_NOT_REACHED, "not reached: %s redirect without an address" % host, ""
            try:
                url = urllib.parse.urljoin(url, target.strip())
            except ValueError:
                return EXIT_NOT_REACHED, "not reached: %s bad redirect" % host, ""
            if url[:7].lower() == "http://":  # resolvers still hand out plain http: asked as https
                url = "https://" + url[7:]
            continue
        if status in BUSY and host in SPACING:  # still busy after the waits `pace` allows
            return EXIT_NOT_REACHED, "not reached: %s busy" % host, ""
        if status != 200:  # also 202 (a wait page) and 203 (a browser check)
            return EXIT_NOT_REACHED, "not reached: %s status %d" % (host, status), ""
        if seen is not None:
            seen.append(raw)
        if is_pdf(raw):
            code, line, text = read_pdf(raw, host, end)
            return code, line, page_text(text, "", "pdf")
        content_type = headers.get("Content-Type", "") if headers is not None else ""
        body = decode(raw[:MAX_BYTES], content_type)
        kind = None if binary(raw, body) else family(content_type, body)
        if kind is None:
            return EXIT_NOT_REACHED, "not reached: %s not text" % host, ""
        text, title = as_text(body, kind, end)
        why = obstacle(text, title, kind)
        if why:
            return EXIT_NOT_REACHED, "not reached: %s %s" % (host, why), ""
        # the server's own words: only the characters of a media type, and few of them
        label = re.sub(r"[^a-z0-9/+.-]", "", content_type.split(";")[0].strip().lower())[:40]
        line = "read: %s %s %d" % (host, label or "unknown", len(text))
        if len(raw) > MAX_BYTES:
            line += " (first %d bytes)" % MAX_BYTES
        return EXIT_READ, line, page_text(text, body, kind)
    return EXIT_NOT_REACHED, "not reached: %s too many redirects" % host, ""


def short_form(arg):
    """(form, value) for a paper named by its number or title (`pmid:<digits>`,
    `doi:<10.n/...>`, `pmc:PMC<digits>`, `title:<words>`), with None as the value when it
    breaks its form's rule; None for anything else (an address)."""
    name, colon, value = arg.partition(":")
    name = name.strip().lower()
    if not colon or name not in FORMS:
        return None
    value = value.strip()
    if name == "pmc":
        value = value.upper()
    if name == "title":  # words alone: a letter, a digit or a dash; all else is a space
        value = " ".join(re.sub(r"[^\w-]", " ", value).split())[:512] or None
        return name, value
    rule = {"pmid": PMID, "pmc": PMCID, "doi": DOI}[name]
    return name, value if rule.match(value) else None


def json_of(text):
    """The value of a JSON text, or None. No number is worked out (each stays its digits: a
    long one would hold the program), and a value nested too deep is None."""
    try:
        return json.loads(text, parse_int=str, parse_float=str, parse_constant=str)
    except (ValueError, RecursionError):
        return None


def dig(value, *keys):
    """`value[k1][k2]...` through dictionaries, or None."""
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def words(value, end, cap=1000):
    """A value of a record as one line of text (markup dropped), or "" when it is no text."""
    if not isinstance(value, str):
        return ""
    return " ".join(as_text(value, "html", end)[0].split())[:cap]


def record_text(hit, end):
    """A Europe PMC record as the few lines a helper needs: title, journal, year, the three
    numbers and the abstract. Nothing else of the record is printed."""
    journal = dig(hit, "journalInfo", "journal", "title") or hit.get("journalTitle")
    rows = [
        ("Title", hit.get("title")),
        ("Journal", journal),
        ("Year", hit.get("pubYear")),
        ("PMID", hit.get("pmid")),
        ("DOI", hit.get("doi")),
        ("PMCID", hit.get("pmcid")),
    ]
    shown = [(label, words(value, end)) for label, value in rows]
    lines = ["%s: %s" % (label, value) for label, value in shown if value]
    summary = hit.get("abstractText")
    if isinstance(summary, str):
        lines += ["", as_text(summary, "html", end)[0]]
    return "\n".join(lines).strip()


def numbers(hit, doi):
    """The record's numbers for the outcome line, each only in its strict form."""
    found = [
        "%s %s" % (name, hit.get(key))
        for name, key, rule in (("pmid", "pmid", PMID), ("pmcid", "pmcid", PMCID))
        if isinstance(hit.get(key), str) and rule.match(hit.get(key))
    ]
    return " " + " ".join(found or ["doi " + doi])


class Steps:
    """The requests of one run for a paper: each by `_read`, under one deadline and one pace."""

    def __init__(self, gate, hosts, opener, end):
        self.gate, self.hosts, self.opener, self.end, self.pace = gate, hosts, opener, end, Pace()

    def __call__(self, url, seen=None):
        return _read(url, self.gate, self.hosts, self.opener, self.end, self.pace, seen)


def host_in(line):
    """The host an outcome line names (the word after its colon)."""
    return line.split(": ", 1)[1].split()[0]


def no_record(line, why="no record"):
    """`not reached: <host of that line> no record`."""
    return EXIT_NOT_REACHED, "not reached: %s %s" % (host_in(line), why), ""


def by_pmid(pmid, step):
    """The PubMed record of a PMID, with its abstract, as plain text."""
    url = EUTILS + "efetch.fcgi?db=pubmed&id=%s&rettype=abstract&retmode=text&tool=%s"
    code, line, text = step(url % (pmid, TOOL))
    if code != EXIT_READ:
        return code, line, text
    if not re.search(r"^PMID: %s\b" % pmid, text, re.M):  # an unknown number: "1." and no more
        return no_record(line)
    return code, line + " pmid " + pmid, text


def fits(url, gate):
    """True when the gate reads all of `url` after its host (`MAX_AFTER_HOST`)."""
    path = url.split("://", 1)[1]
    return len(path) - len(path.split("/", 1)[0]) <= gate.MAX_AFTER_HOST


def by_doi(doi, step):
    """The PubMed record of a DOI (the record's own DOI line must be that DOI, in any case);
    where PubMed has none, Europe PMC's. A DOI whose addresses the gate would not read whole
    is refused as a form, unrequested; a refusal of the PubMed step is the run's outcome."""
    term = urllib.parse.quote(doi + "[doi]", safe="")
    search = EUTILS + "esearch.fcgi?db=pubmed&retmode=json&tool=%s&term=%s" % (TOOL, term)
    query = urllib.parse.quote('DOI:"%s"' % doi, safe="")
    europe = EPMC + "search?query=%s&resultType=core&format=json&pageSize=1" % query
    if not fits(europe, step.gate):  # the longer of the two addresses
        return EXIT_REFUSED, "refused: doi form", ""
    code, line, text = step(search)
    if code == EXIT_REFUSED:
        return code, line, text
    ids = dig(json_of(text), "esearchresult", "idlist")  # no page read: no text, no ids
    if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and PMID.match(ids[0]):
        found = by_pmid(ids[0], step)
        if re.search(r"^DOI: %s[ \t]*$" % re.escape(doi), found[2], re.M | re.I):
            return found  # a record not read has no text
    code, line, text = step(europe)
    if code != EXIT_READ:
        return code, line, text
    hits = dig(json_of(text), "resultList", "result")
    hit = hits[0] if isinstance(hits, list) and hits and isinstance(hits[0], dict) else {}
    if not isinstance(hit.get("doi"), str) or hit["doi"].lower() != doi.lower():
        return no_record(line)
    text = record_text(hit, step.end)
    return (
        EXIT_READ,
        "read: %s text/plain %d%s" % (host_in(line), len(text), numbers(hit, doi)),
        text,
    )


def by_pmc(pmcid, step):
    """The open full text of a PubMed Central article; where PMC gives no body, Europe PMC's."""
    seen = []
    code, line, text = step(EUTILS + "efetch.fcgi?db=pmc&id=%s&tool=%s" % (pmcid[3:], TOOL), seen)
    if code == EXIT_READ and b"<body" in seen[0]:
        return code, line + " pmcid " + pmcid, text
    code, line, text = step(EPMC + "%s/fullTextXML" % pmcid)
    if code == EXIT_READ:
        return code, line + " pmcid " + pmcid, text
    if line.endswith(" status 404"):
        return no_record(line, "no open text")
    return code, line, text


def by_title(title, step):
    """The first few records whose title holds these words, one line each: PMID, DOI, PMCID,
    year, title. The words are cut to what the gate reads after a host."""
    base = EPMC + "search?resultType=lite&format=json&pageSize=%d&query=" % CANDIDATES
    room = step.gate.MAX_AFTER_HOST - (len(base) - len("https://www.ebi.ac.uk"))
    kept = title.split()  # once all are gone, "TITLE:()" fits
    while len(urllib.parse.quote("TITLE:(%s)" % " ".join(kept), safe="")) > room:
        kept.pop()
    if not kept:
        return EXIT_REFUSED, "refused: title form", ""
    code, line, text = step(base + urllib.parse.quote("TITLE:(%s)" % " ".join(kept), safe=""))
    if code != EXIT_READ:
        return code, line, text
    hits = dig(json_of(text), "resultList", "result")
    rows = []
    for hit in (hits if isinstance(hits, list) else [])[:CANDIDATES]:
        if isinstance(hit, dict):
            keys = ("pmid", "doi", "pmcid", "pubYear", "title")
            rows.append(" | ".join(words(hit.get(key), step.end) or "-" for key in keys))
    if not rows:
        return no_record(line)
    text = "PMID | DOI | PMCID | year | title\n" + "\n".join(rows)
    return (
        EXIT_READ,
        "read: %s text/plain %d (%d found)" % (host_in(line), len(text), len(rows)),
        text,
    )


FORMS = {"pmid": by_pmid, "doi": by_doi, "pmc": by_pmc, "title": by_title}


def find(arg, gate, hosts, opener=get):
    """(exit code, outcome line, text) for an address, or for a paper by a short form (each
    address it builds is read as any other: judged, paced, within the one deadline)."""
    form = short_form(arg)
    if form is None:
        return read(arg, gate, hosts, opener)
    name, value = form
    if value is None:
        return EXIT_REFUSED, "refused: %s form" % name, ""
    first = "www.ebi.ac.uk" if name == "title" else "eutils.ncbi.nlm.nih.gov"
    return beside_clock(lambda end: FORMS[name](value, Steps(gate, hosts, opener, end)), first)


def out_refusal(path, gate, env):
    """Why `--out` is not written, or None. The file lands in the folder the caller names and
    nowhere else: an existing folder, no link, a plain file, none of the gate's own."""
    full = os.path.abspath(path)
    if os.path.islink(full) or (os.path.lexists(full) and not os.path.isfile(full)):
        return "--out names a link or what is not a plain file"
    if os.path.lexists(full) and os.stat(full).st_nlink > 1:  # a second name of another file
        return "--out names a link or what is not a plain file"
    plugin = os.path.dirname(os.path.dirname(os.path.abspath(gate.__file__)))
    if gate.guarded("Write", {"file_path": full}, (plugin, gate.data_folder(env))):
        return "--out names one of the gate's files or the plugin's folders"
    # a plugin's data folder is known by its place too: the shell may not carry the variable
    real = os.path.realpath(full).replace("\\", "/").lower()
    if "/plugins/data/" in real or "/plugins/data/" in full.replace("\\", "/").lower():
        return "--out names one of the gate's files or the plugin's folders"
    return None


def open_folder(real):
    """A folder opened (a file descriptor) by an absolute path, one name at a time from the
    root and never through a link: the folder opened is the one that path names with no link
    in it, whatever is being changed meanwhile. Raises OSError."""
    flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
    drive, rest = os.path.splitdrive(real)
    fd = os.open(drive + os.sep, flags)
    try:
        for name in [name for name in rest.split(os.sep) if name]:
            if name in (".", ".."):
                raise OSError("not a real path")
            step = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = step
        return fd
    except BaseException:
        os.close(fd)
        raise


def out_check(path, gate, env):
    """(why `--out` is not written or None, its folder opened or None). The path is judged
    (`out_refusal`); then the folder is opened by its real path through no link, and it is
    the path of the folder that was opened, with the file's name, that is judged again: a
    link flipped between the two changes nothing, since what is judged last is what is
    written into. Where the system cannot open a file inside an open folder there is no
    opened folder, and the first judgement stands."""
    try:
        why = out_refusal(path, gate, env)
        if why or os.open not in os.supports_dir_fd or not hasattr(os, "O_DIRECTORY"):
            return why, None
        real = os.path.realpath(os.path.dirname(os.path.abspath(path)))
        folder = open_folder(real)
    except OSError:  # also a name that went between two looks at it
        return "the folder of --out does not exist or was changed meanwhile", None
    try:
        same = os.path.realpath(real) == real and os.path.samestat(os.stat(real), os.fstat(folder))
        why = out_refusal(os.path.join(real, os.path.basename(path)), gate, env) if same else None
        if same and not why:
            return None, folder
    except OSError:
        why = None
    os.close(folder)
    return why or "the folder of --out does not exist or was changed meanwhile", None


def write_out(path, text, folder=None):
    """The text into a plain file of the caller's alone, inside the open `folder` when there is
    one, never through a link, never into a file that has a second name or is no plain file
    (a pipe put at the name is not waited for). Nothing of an older file is cut before that is
    known. With `text` None an older file is only emptied, and none is made (#662)."""
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if text is None:
        flags &= ~os.O_CREAT
    try:
        if folder is None:
            fd = os.open(os.path.abspath(path), flags, 0o600)
        else:
            fd = os.open(os.path.basename(path), flags, 0o600, dir_fd=folder)
    except FileNotFoundError:
        if text is None:  # no older file: nothing to empty
            return
        raise
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            raise OSError("--out is not a plain file of one name")
        fh.truncate(0)
        if text is not None:
            fh.write(text + "\n")


# A page kept (`--keep`) is asked for again after this many hours: a check reads today's page.
KEPT_HOURS = 12
KEPT_FORM = 3  # the form of the kept file: another one is not read
KEPT_BYTES = 64 * 1024 * 1024
KEPT_LINE = re.compile(r"read: [a-z0-9.-]+ [ -~]{1,200}\Z")
FINDS, FIND_CHARS = 6, 120  # how many `--find` one run takes, and how long each


def kept_name(asked):
    """The name of the file that keeps a page: made of what was asked for, telling nothing of it."""
    return "page-%s.json" % hashlib.sha256(asked.encode("utf-8", "replace")).hexdigest()[:32]


def keep_check(folder, asked, gate, env):
    """(why pages are not kept in `folder` or None, the page's path, the folder opened or None):
    the rules of `--out`, and the folder is made when only it is missing."""
    path = os.path.join(folder, kept_name(asked))
    try:
        why = out_refusal(path, gate, env)
        if not why and not os.path.lexists(folder):
            os.mkdir(folder, 0o700)
    except OSError:
        why = "the folder of --out does not exist or was changed meanwhile"
    opened = None
    if not why:
        why, opened = out_check(path, gate, env)
    return why and why.replace("--out", "--keep"), path, opened


def kept_sum(kept):
    """What tells a kept page as it was written from a damaged one."""
    parts = json.dumps([kept[key] for key in ("line", "text", "page")], sort_keys=True)
    return hashlib.sha256(parts.encode("ascii")).hexdigest()


def read_kept(asked, path, folder, now):
    """The page kept at `path`, {"line", "text", "page"}, or None: none there, not as it was
    written, of another form or address, or older than KEPT_HOURS."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        if folder is None:
            fd = os.open(os.path.abspath(path), flags)
        else:
            fd = os.open(os.path.basename(path), flags, dir_fd=folder)
        with os.fdopen(fd, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                return None
            kept = json.loads(fh.read(KEPT_BYTES).decode("utf-8"))
        if kept["form"] != KEPT_FORM or kept["asked"] != asked:
            return None
        if not 0 <= now - kept["at"] < KEPT_HOURS * 3600 or not KEPT_LINE.match(kept["line"]):
            return None
        return kept if kept["sum"] == kept_sum(kept) else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def may_be_asked(asked, gate, hosts):
    """True for what this reader would request: a kept page is shown only for such an address."""
    form = short_form(asked)
    return gate.judge(asked, hosts)[0] if form is None else form[1] is not None


def find_words(value):
    """The words of one `--find`."""
    if len(value) > FIND_CHARS or not re.search(r"\w", value):
        raise argparse.ArgumentTypeError("words, at most %d characters" % FIND_CHARS)
    return value


def section_numbers(value):
    """The sections of one `--section`, from 0: `7`, `7-9` or `7,12`."""
    out = []
    for part in value.split(","):
        found = re.match(r"\s*([1-9][0-9]{0,4})(?:-([1-9][0-9]{0,4}))?\s*\Z", part)
        if not found or int(found[2] or found[1]) - int(found[1]) not in range(100):
            raise argparse.ArgumentTypeError("section numbers, as 7 or 7-9 or 7,12")
        out += range(int(found[1]) - 1, int(found[2] or found[1]))
    return out


def main(argv, stdout, env, opener=get):
    forms = __doc__[__doc__.index("A paper is named") : __doc__.index("Why the shell")]
    parser = argparse.ArgumentParser(
        prog="fetch_source.py",
        description=__doc__.split("\n")[0],
        epilog=forms,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "url", help="an https address, or pmid:, doi:, pmc: or title: and its value"
    )
    parser.add_argument("--out", help="write the text to this file; print only the outcome")
    parser.add_argument("--max-chars", type=int, help="print at most this many characters")
    parser.add_argument(
        "--find",
        action="append",
        type=find_words,
        default=[],
        metavar="WORDS",
        help="print the page's headings and each section that holds all these words, whole; may "
        "be given up to %d times" % FINDS,
    )
    parser.add_argument(
        "--section",
        action="append",
        type=section_numbers,
        default=[],
        metavar="N",
        help="print the section of this number in the headings (7, 7-9 or 7,12)",
    )
    parser.add_argument(
        "--keep",
        metavar="FOLDER",
        help="keep the page there for %d hours: another look at it asks no website" % KEPT_HOURS,
    )
    try:
        args = parser.parse_args(argv)
        if len(args.find) > FINDS:
            parser.error("--find at most %d times" % FINDS)
        if args.out and (args.find or args.section):
            parser.error("--out writes the whole page: give it without --find and --section")
    except SystemExit:
        return EXIT_USAGE
    try:
        gate = load_gate()
        hosts = load_hosts(gate)
    except Exception:  # no gate, no list: nothing is requested
        stdout.write("no gate: the reader works only inside the clinical-cme plugin\n")
        return EXIT_NO_GATE
    why, folder = out_check(args.out, gate, env) if args.out else (None, None)
    shelf = None
    if args.keep and not why:
        why, path, opened = keep_check(args.keep, args.url, gate, env)
        shelf = (path, opened)
    if why:
        stdout.write("not written: %s\n" % why)
        for fd in (folder, shelf and shelf[1]):
            if fd is not None:
                os.close(fd)
        return EXIT_USAGE
    try:
        if args.out:  # an older page never stands for this one, whatever the outcome (#662)
            try:
                write_out(args.out, None, folder)
            except OSError:
                stdout.write("not written: --out could not be emptied\n")
                return EXIT_USAGE
        return _main(args, stdout, gate, hosts, opener, folder, shelf)
    finally:
        for fd in (folder, shelf and shelf[1]):
            if fd is not None:
                os.close(fd)


def page_of(args, gate, hosts, opener, shelf):
    """(exit code, outcome line, text, the page's sections or None): from the kept page when there
    is one, else asked for, and then kept."""
    if shelf and may_be_asked(args.url, gate, hosts):
        kept = read_kept(args.url, shelf[0], shelf[1], time.time())
        # the host the page came from in the end is judged again, as it was when it was asked
        if kept and gate.judge("https://%s/" % host_in(kept["line"]), hosts)[0]:
            return EXIT_READ, kept["line"] + " (kept)", kept["text"], kept["page"]
    code, line, text = find(args.url, gate, hosts, opener)
    if code != EXIT_READ or not (shelf or args.find or args.section):
        return code, line, text, None
    sections = load_sections()
    done = beside_clock(lambda end: (EXIT_READ, line, sections.model(text, end)), host_in(line))
    page = done[2] or sections.from_text(str(text))  # too slow to tell apart: passages
    if shelf:
        kept = {"form": KEPT_FORM, "asked": args.url, "at": int(time.time()), "line": line}
        kept = dict(kept, text=text, page=page)
        with contextlib.suppress(OSError):  # not kept: the next look asks for it again
            write_out(shelf[0], json.dumps(dict(kept, sum=kept_sum(kept))), shelf[1])
    return code, line, text, page


def _main(args, stdout, gate, hosts, opener, folder, shelf=None):
    try:
        code, line, text, page = page_of(args, gate, hosts, opener, shelf)
        if code == EXIT_READ and (args.find or args.section):
            sections = load_sections()
            limit = sections.LIMIT if args.max_chars is None else args.max_chars
            part = " bytes)" in line or "not all read" in line
            asked = [number for numbers in args.section for number in numbers]
            text = sections.look(page, args.find, asked, max(limit, sections.LEAST), part)
            stdout.write("%s (printed %d)\n%s\n" % (line, len(text), text))
            return code
    except Exception as error:  # the first line is always an outcome, never a traceback
        host = gate.host_of(args.url)[0] or "-"
        code, text = EXIT_NOT_REACHED, ""
        line = "not reached: %s fault %s" % (host, re.sub(r"\W", "", type(error).__name__)[:40])
    most = MAX_CHARS if args.max_chars is None else max(0, args.max_chars)
    if code == EXIT_READ and len(text) > most:
        text = text[:most]
        line += " (cut at %d)" % len(text)
    if code == EXIT_READ and args.out:
        line += " (to a file)"  # the network log: nothing of the page was printed (#921)
        try:
            write_out(args.out, text, folder)
        except OSError:
            stdout.write("not written: --out could not be written\n")
            return EXIT_USAGE
    stdout.write(line + "\n")
    if code == EXIT_READ and not args.out:
        stdout.write(text + "\n")
    return code


def console(stream):
    """The stream, set to print any character: a page's micro sign must not end the run on a
    console that is not UTF-8."""
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")
    return stream


def last_resort(seconds):
    """Where the system has an alarm: the program is ended by it after `seconds`, without a
    line, should the clock of `read` ever be kept from speaking."""
    if hasattr(signal, "alarm"):
        signal.alarm(seconds)


if __name__ == "__main__":
    last_resort(2 * DEADLINE)
    sys.exit(main(sys.argv[1:], console(sys.stdout), os.environ))
