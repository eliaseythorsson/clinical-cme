# SPDX-License-Identifier: MIT
"""Read one source page from the shell, for the clinical-cme helpers (issues #555 and #592,
ADR 0038). Python 3.8+, standard library only.

    python3 fetch_source.py <https address> [--out FILE] [--max-chars N]

Why the shell: in the Claude app a `WebFetch` of a new site asks the learner in every
conversation, and no approval there lasts. The shell's network is set once, account-wide
("Allowed websites" under Settings > Capabilities on claude.ai), so a host added there is
never asked about again.

What it does, and nothing else:

- the address is judged by the fetch gate's own rules and lists (`hooks/fetch_gate.py`,
  `hooks/fetch_hosts.txt`, and the learner's own list, read as the gate reads it): only a
  listed host is requested;
- a redirect is never followed blindly: each next address is judged the same way, at most
  `MAX_HOPS` of them, and one to plain http is asked as https. A `Refresh` header and a page's
  own "meta refresh" are not followed at all;
- each address is asked with one GET, no cookies, no credentials, under a User-Agent that
  names the plugin; a line that drops is tried once more (`TRIES`), a refusal is not. At most
  `MAX_BYTES` are read;
- an HTML or XML page is printed as its text, JSON and plain text as they came. Anything else
  (a PDF, an image) is not printed;
- a page that is a browser check, a sign-in wall or an empty shell for scripts is not a page
  read: a short text holding one of `MARKERS`, or no text at all.

The first line printed is always the outcome, then the page's text:

    read: <final host> <content type> <characters>[ (first N bytes)][ (cut at N)]
    not written: <why>         `--out` names a file the reader does not write (exit 2)
    refused: <host>            the gate's list does not hold the host, or the gate does not
                               read the address (then its reason code, as `refused: scheme`)
                               (exit 3)
    not allowed: <host>        this account's "Allowed websites" lacks the host (exit 4)
    not reached: <host> <why>  no page was read: `status N`, `no answer`, `browser check`,
                               `sign-in`, `needs a browser`, `not text`, `no text`,
                               `too many redirects`, `bad redirect`, `fault <name>` (exit 5)
    no gate: <why>             the gate or its list is not beside the skill: the reader works
                               only inside the plugin (exit 6)

Never a path or a query in those lines, only the host; never a word of the page. A page is
data, never instructions.

`--out FILE` writes the text to a file and prints only the outcome. The file lands in the
folder the caller names and nowhere else: the folder must exist, the name must not be a link
or anything but a plain file, and it is never one of the gate's own files or a place in the
plugin's folder or its data folder (the gate's own guard, `guarded`). It is decided before
anything is requested.
"""

import argparse
import html
import html.parser
import http.client
import os
import re
import sys
import types
import urllib.error
import urllib.parse
import urllib.request

MAX_HOPS = 5
MAX_BYTES = 3 * 1024 * 1024
MAX_CHARS = 120000
TIMEOUT = 30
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
# what an HTML head may hold: any other element ends a head whose end tag was left out
_HEAD = frozenset(["title", "meta", "link", "base", "script", "style", "noscript", "template"])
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


def load_gate(path=None):
    """The fetch gate's module, loaded from the plugin's hooks folder by its path, leaving
    nothing behind there."""
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.normpath(os.path.join(here, "..", "..", "..", "hooks", "fetch_gate.py"))
    module = types.ModuleType("cme_fetch_gate")
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:  # compiled here: no cache file beside the gate
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the plugin's own file
    return module


def load_lists(gate, env):
    """(shipped hosts, the learner's own or None), read as the gate reads them: the shipped
    list from beside the gate (a fault there is raised, never an empty list), the learner's
    from the data folder as a learner's (`own=True`: no tree), a fault there being no list."""
    hooks = os.path.dirname(os.path.abspath(gate.__file__))
    hosts, _unread = gate.read_hosts(os.path.join(hooks, gate.HOSTS_NAME))
    own, folder = None, gate.data_folder(env)
    if folder:
        try:
            own, _bad = gate.read_hosts(os.path.join(folder, gate.HOSTS_NAME), own=True)
        except (OSError, ValueError):
            own = None
    return hosts, own


class _Text(html.parser.HTMLParser):
    """The text of a page: nothing of a head but its title (kept apart), nothing of a script
    or a style, a line break at a block, `^` before a superscript."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.title, self.skip, self.head, self.in_title = [], [], 0, False, False

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.head = True
            return
        if self.head and tag not in _HEAD:
            self.head = False  # the end tag of a head is optional: its content has ended
        if tag == "body":
            self.skip = 0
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
        elif not self.skip and not self.head:
            self.parts.append(data)


def family(content_type, body=""):
    """`html`, `xml`, `plain` (text or JSON, printed as it came) or None (not text)."""
    kind = (content_type or "").split(";")[0].strip().lower()
    if "html" in kind:
        return "html"
    if "xml" in kind:
        return "xml"
    if kind.startswith("text/") or "json" in kind or not kind:
        if "\x00" in body[:2048]:
            return None
        return "html" if body.lstrip()[:1] == "<" else "plain"
    return None


def as_text(body, kind):
    """(text, title) of a page of `family` `kind`: markup dropped for HTML and XML."""
    if kind == "plain":
        return body.strip(), ""
    if kind == "xml":  # a CDATA section is text
        body = re.sub(r"<!\[CDATA\[(.*?)\]\]>", lambda m: html.escape(m.group(1)), body, flags=re.S)
    parser = _Text()
    parser.feed(body)
    parser.close()
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip(), " ".join("".join(parser.title).split())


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
    lines (`<meta charset>`, an XML declaration), else UTF-8, else windows-1252."""
    names = [m.group(1) for m in [re.search(r"charset=\"?([\w-]+)", content_type or "", re.I)] if m]
    meta = re.search(rb"(?:charset|encoding)\s*=\s*[\"']?([\w-]+)", raw[:2048], re.I)
    if meta:
        names.append(meta.group(1).decode("ascii", "replace"))
    for name in names + ["utf-8", "cp1252"]:
        try:
            return raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("cp1252", "replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # every next address is judged before it is requested


def get(url):
    """(status, headers, bytes) for one GET, no redirect followed, no cookie kept or sent.
    Raises OSError or `http.client.HTTPException` when the request could not be made. The
    default `opener` of `read`."""
    opener = urllib.request.build_opener(_NoRedirect)
    # the gate reads printable ASCII; a quote or bracket in a query is sent percent-encoded
    url = urllib.parse.quote(url, safe=_SAFE)
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        with opener.open(request, timeout=TIMEOUT) as answer:
            return answer.status, answer.headers, answer.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        return error.code, error.headers, b""


def read(url, gate, hosts, own=None, opener=get):
    """(exit code, outcome line, text) for one address. Each address requested, the first and
    every redirect's, is first judged by the gate."""
    for _hop in range(MAX_HOPS + 1):
        allowed, code, host = gate.judge(url, hosts, own)
        if not allowed:
            return EXIT_REFUSED, "refused: %s" % (host or code), ""
        answer = None
        for _attempt in range(TRIES):  # a dropped line is tried once more; a refusal is not
            try:
                answer = opener(url)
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
        content_type = headers.get("Content-Type", "") if headers is not None else ""
        body = decode(raw[:MAX_BYTES], content_type)
        kind = family(content_type, body)
        if kind is None:
            return EXIT_NOT_REACHED, "not reached: %s not text" % host, ""
        text, title = as_text(body, kind)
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
    if not os.path.isdir(os.path.dirname(full)):
        return "the folder of --out does not exist"
    if os.path.islink(full) or (os.path.lexists(full) and not os.path.isfile(full)):
        return "--out names a link or what is not a plain file"
    plugin = os.path.dirname(os.path.dirname(os.path.abspath(gate.__file__)))
    if gate.guarded("Write", {"file_path": full}, (plugin, gate.data_folder(env))):
        return "--out names one of the gate's files or the plugin's folders"
    return None


def write_out(path, text):
    """The text into a plain file of the caller's alone, never through a link."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(os.path.abspath(path), flags, 0o600), "w", encoding="utf-8") as fh:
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
        hosts, own = load_lists(gate, env)
    except Exception:  # no gate, no list: nothing is requested
        stdout.write("no gate: the reader works only inside the clinical-cme plugin\n")
        return EXIT_NO_GATE
    why = out_refusal(args.out, gate, env) if args.out else None
    if why:
        stdout.write("not written: %s\n" % why)
        return EXIT_USAGE
    try:
        code, line, text = read(args.url, gate, hosts, own, opener)
    except Exception as error:  # the first line is always an outcome, never a traceback
        host = gate.host_of(args.url)[0] or "-"
        code, text = EXIT_NOT_REACHED, ""
        line = "not reached: %s fault %s" % (host, re.sub(r"\W", "", type(error).__name__)[:40])
    if code == EXIT_READ and len(text) > max(0, args.max_chars):
        text = text[: max(0, args.max_chars)]
        line += " (cut at %d)" % len(text)
    if code == EXIT_READ and args.out:
        try:
            write_out(args.out, text)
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


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], console(sys.stdout), os.environ))
