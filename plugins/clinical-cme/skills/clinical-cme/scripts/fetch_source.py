# SPDX-License-Identifier: MIT
"""Read one source page from the shell, for the clinical-cme helpers (issues #555, #592 and
#594, ADR 0038). Python 3.8+, standard library only.

    python3 fetch_source.py <https address> [--out FILE] [--max-chars N]

Why the shell: in the Claude app a `WebFetch` of a new site asks the learner in every
conversation, and no approval there lasts. The shell's network is set once, account-wide
("Allowed websites" under Settings > Capabilities on claude.ai), so a host added there is
never asked about again.

What it does, and nothing else:

- the address is judged by the fetch gate's own rules and its shipped list
  (`hooks/fetch_gate.py`, `hooks/fetch_hosts.txt`): only a listed host is requested. A
  learner's own list is not read here: a shell's caller could name its folder (ADR 0038;
  #573 decides how it is found);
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
  (an image, packed or binary bytes under any type) is not printed;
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

    read: <final host> <content type> <characters>[ (first N bytes)][ (cut at N)]
    read: <final host> application/pdf <characters> (N pages[, not all read])[ (first ...
    not written: <why>         `--out` names a file the reader does not write (exit 2)
    refused: <host>            the gate's list does not hold the host, or the gate does not
                               read the address (then its reason code, as `refused: scheme`)
                               (exit 3)
    not allowed: <host>        this account's "Allowed websites" lacks the host (exit 4)
    not reached: <host> <why>  no page was read: `status N`, `no answer`, `browser check`,
                               `sign-in`, `needs a browser`, `not text`, `no text`,
                               `too many redirects`, `bad redirect`, `too slow`,
                               `pdf locked`, `pdf without text` (a scan: pages, but no
                               text to show), `pdf not read` (no text, and parts that
                               could not be unpacked), `fault <name>` (exit 5)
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
"""

import argparse
import html
import html.parser
import http.client
import os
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
    ]
)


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
    never an empty list). The learner's own list is not read: in a shell the caller's
    environment could name its folder, and the plugin's list is the guard (ADR 0038)."""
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


class _Text(html.parser.HTMLParser):
    """The text of a page: the title of its head kept apart, nothing of a script or a style,
    a line break at a block, `^` before a superscript."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.skip, self.head, self.in_title = [], [], 0, False, False

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.head = True
            return
        if tag == "body":  # the end tag of a head is optional: a body ends what came before
            self.skip, self.head = 0, False
        self.in_title = self.head and tag == "title"
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")
        elif tag == "sup":
            self.parts.append("^")  # 10^9/L, m^2: a raised figure is not the next digit

    def handle_endtag(self, tag):
        if tag == "head":
            self.head = False
        elif tag == "title":
            self.in_title = False
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.skip:
            self.parts.append(data)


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
    parser = _Text()
    for at in range(0, len(body), CHUNK):
        in_time(end)
        parser.feed(body[at : at + CHUNK])
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).split("\n"))
    return "\n".join(line for line in lines if line), " ".join("".join(parser.title).split())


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


def decode(raw, content_type):
    """The bytes as text: by the header's charset, else the one the page names in its first
    lines (`<meta charset>`, an XML declaration), else UTF-8, else windows-1252. A name is
    taken only from `CHARSETS`: a page does not choose its decoder among all the interpreter
    has (one of them, punycode, takes minutes over a large page)."""
    names = [m.group(1) for m in [re.search(r"charset=\"?([\w-]+)", content_type or "", re.I)] if m]
    meta = re.search(rb"(?:charset|encoding)\s*=\s*[\"']?([\w-]+)", raw[:2048], re.I)
    if meta:
        names.append(meta.group(1).decode("ascii", "replace"))
    for name in [name for name in names if CHARSETS.match(name.lower())] + ["utf-8"]:
        try:
            return raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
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
    end, done = time.monotonic() + DEADLINE, []

    def work():
        try:
            done.append(_read(url, gate, hosts, opener, end))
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
    return EXIT_NOT_REACHED, "not reached: %s too slow" % (gate.host_of(url)[0] or "-"), ""


def _read(url, gate, hosts, opener, end):
    for _hop in range(MAX_HOPS + 1):
        allowed, code, host = gate.judge(url, hosts)
        if not allowed:
            return EXIT_REFUSED, "refused: %s" % (host or code), ""
        answer = None
        for _attempt in range(TRIES):  # a dropped line is tried once more; a refusal is not
            try:
                in_time(end)
                answer = opener(url, end)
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
        if status != 200:  # also 202 (a wait page) and 203 (a browser check)
            return EXIT_NOT_REACHED, "not reached: %s status %d" % (host, status), ""
        if is_pdf(raw):
            return read_pdf(raw, host, end)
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
        return EXIT_READ, line, text
    return EXIT_NOT_REACHED, "not reached: %s too many redirects" % host, ""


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
    known."""
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if folder is None:
        fd = os.open(os.path.abspath(path), flags, 0o600)
    else:
        fd = os.open(os.path.basename(path), flags, 0o600, dir_fd=folder)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            raise OSError("--out is not a plain file of one name")
        fh.truncate(0)
        fh.write(text + "\n")


def main(argv, stdout, env, opener=get):
    parser = argparse.ArgumentParser(prog="fetch_source.py", description=__doc__.split("\n")[0])
    parser.add_argument("url")
    parser.add_argument("--out", help="write the text to this file; print only the outcome")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return EXIT_USAGE
    try:
        gate = load_gate()
        hosts = load_hosts(gate)
    except Exception:  # no gate, no list: nothing is requested
        stdout.write("no gate: the reader works only inside the clinical-cme plugin\n")
        return EXIT_NO_GATE
    why, folder = out_check(args.out, gate, env) if args.out else (None, None)
    if why:
        stdout.write("not written: %s\n" % why)
        return EXIT_USAGE
    try:
        return _main(args, stdout, gate, hosts, opener, folder)
    finally:
        if folder is not None:
            os.close(folder)


def _main(args, stdout, gate, hosts, opener, folder):
    try:
        code, line, text = read(args.url, gate, hosts, opener)
    except Exception as error:  # the first line is always an outcome, never a traceback
        host = gate.host_of(args.url)[0] or "-"
        code, text = EXIT_NOT_REACHED, ""
        line = "not reached: %s fault %s" % (host, re.sub(r"\W", "", type(error).__name__)[:40])
    if code == EXIT_READ and len(text) > max(0, args.max_chars):
        text = text[: max(0, args.max_chars)]
        line += " (cut at %d)" % len(text)
    if code == EXIT_READ and args.out:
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
