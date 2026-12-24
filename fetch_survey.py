# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""`maintain.py fetch-survey`: which of the fetch gate's hosts answer the shell reader with
content (issue #593, ADR 0038). The maintainer's tool: it never ships. Python 3.8+, standard
library only.

    python3 maintain.py fetch-survey --out docs/fetch-survey.md [--bank DIR] [--websites FILE]
        [--note "where it ran"]

`--note` says where the survey ran: a host the account's "Allowed websites" lacks is `not
allowed:` whatever the site would answer, so the table is that account's on that day.

A learner adds the plugin's sites to "Allowed websites" by hand, one at a time, so every entry
must earn its place: it must answer the shell reader (`scripts/fetch_source.py`) with a page.
This command asks, and writes down what came back.

What is asked, each address through the reader itself (its gate, its list, its User-Agent; one
GET an address, every redirect judged), one at a time, `PAUSE` seconds apart:

- for each entry of `hooks/fetch_hosts.txt`, each form a learner could enter (the name, and
  `www.` + the name; for a tree, the hosts under it that the data names and its `check:` host):
  an address of that host from the plugin's own data (`templates/guideline_checks.json`,
  `templates/resource_library.md`) or, with `--bank`, from the claims bank's sources; a second
  one, then the host's front page, while none gave content;
- the program interfaces, by the reader's own forms: one `pmid:` and one `pmc:` taken from the
  data's PubMed addresses, and Europe PMC's search for one of the data's DOIs;
- the DOIs of the data, one for each prefix and journal (`10.1016/j.jhep.`), at most `DOIS`:
  where `doi.org` sends the reader shows which publishers' hosts read.

No address is made up: each is in the data, is a host's front page, or is built by the reader.

A host **earns its place** when a request to it was part of a run that ended `read:` with a
page of content, at least the reader's `SHORT_TEXT` characters (the host that answered, and
every host that passed the reader on to it). Where the data names addresses of an entry, they
decide: its front pages count only once one of them gave content. The `www.` form of a name is asked only when the
data names it, the gate's list does (`asked: www.name`), or the reader was sent there. `--websites FILE` writes those
hosts as the list a learner enters, in the order of the gate's list, a tree as `*.name` with
the host it was read through (`# check: <host>`, for `scripts/check_sites.py`).

The report holds host names, the reader's outcome lines (a host and fixed words), counts of
characters and whether a marker was found: never a path, a query, a DOI or a word of a page.
The marker of a page is the longest word of its address's path (`ascites` of
`/practice-guidelines/…-ascites-…`); of a DOI's landing page, the DOI itself.

Printed: one JSON line, `{"ok": true, "asked": n, "read": n, "entries": n, "earned": n}`.
"""

import collections
import datetime as dt
import json
import os
import re
import time
import types
import urllib.parse

PAUSE = 1.0  # seconds between two requests of the survey
DOIS = 90  # DOIs followed, at most
MANY = 4  # outcome lines of one host written out in the table of hosts left out
PER_HOST = 2  # addresses of the data tried for one host: the second when the first is not read
DATA_FILES = (
    ("checks", os.path.join("templates", "guideline_checks.json")),
    ("resources", os.path.join("templates", "resource_library.md")),
)
URL_RE = re.compile(r"https://[A-Za-z0-9.-]+(?:/[^\s\"'<>\\\]]*)?")
DOI_URL_RE = re.compile(r"https://doi\.org/(10\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]+)\Z")
CHECK_RE = re.compile(r"(?<![\w-])check:\s*([A-Za-z0-9.-]+)")
ASKED_RE = re.compile(r"(?<![\w-])asked:\s*([A-Za-z0-9.-]+)")  # a host only the list names (#606)
GROUP_RE = re.compile(r"#\s*--\s*(.+)")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{3,}")
Entry = collections.namedtuple("Entry", "written name tree check group asked")
Ask = collections.namedtuple("Ask", "address host kind marker entry label")


def load_file(path, name):
    """A file of the plugin loaded by its path, compiled in memory: nothing written beside it."""
    module = types.ModuleType(name)
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the repo's own file
    return module


def entries_of(lines):
    """[Entry] of the gate's list in its order: the name as written, a tree (`.name`) with the
    host its comment names, the heading (`# -- …`) it stands under, and the host its comment
    says to ask (`asked: www.name`) where no data names it."""
    found, group = [], ""
    for line in lines:
        body, _hash, comment = line.partition("#")
        written = body.strip().lower()
        if not written:
            heading = GROUP_RE.match(line.strip())
            group = heading.group(1).strip() if heading else group
            continue
        tree = written.startswith(".")
        mark = CHECK_RE.search(comment)
        check = mark.group(1).lower() if tree and mark else None
        named = ASKED_RE.search(comment)
        asked = named.group(1).lower() if named else None
        found.append(Entry(written, written[1:] if tree else written, tree, check, group, asked))
    return found


def clean(url):
    """An address as the data means it: the punctuation of the sentence around it taken off,
    and a closing bracket that opens outside it (a DOI may hold a pair of its own)."""
    url = url.rstrip(".,;:")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1].rstrip(".,;:")
    return url


def addresses_of(skill, bank=None):
    """[(address, kind)] of the data, each once, in a fixed order: the guideline checks, the
    resource library, then the bank's claims."""
    found, seen = [], set()

    def take(text, kind):
        for url in sorted(set(clean(u) for u in URL_RE.findall(text))):
            if url not in seen:
                seen.add(url)
                found.append((url, kind))

    for kind, name in DATA_FILES:
        with open(os.path.join(skill, name), encoding="utf-8") as fh:
            take(fh.read(), kind)
    if bank:
        text = []
        for folder, _dirs, files in sorted(os.walk(os.path.join(bank, "claims"))):
            for name in sorted(files):
                if name.endswith(".jsonl"):
                    with open(os.path.join(folder, name), encoding="utf-8") as fh:
                        text.append(fh.read())
        take("\n".join(text), "bank")
    return found


def host_of(url):
    return urllib.parse.urlsplit(url).netloc.lower()


def marker_of(url):
    """The longest word of the address's path, its last part first; None when it has none."""
    parts = [p for p in urllib.parse.urlsplit(url).path.split("/") if p]
    for part in reversed(parts):
        words = WORD_RE.findall(part.rsplit(".", 1)[0] if "." in part else part)
        if words:
            return max(words, key=len).lower()
    return None


def doi_group(doi):
    """`10.1016/j.jhep.` of a DOI: its prefix and the letters its suffix begins with."""
    prefix, _slash, suffix = doi.partition("/")
    return "%s/%s" % (prefix, re.match(r"[A-Za-z.]*", suffix).group(0).lower())


def covers(entry, host):
    """True when the gate's entry covers the host, as the gate reads its list."""
    if entry.tree:
        return host == entry.name or host.endswith("." + entry.name)
    return host in (entry.name, "www." + entry.name)


def forms_of(entry, hosts_in_data):
    """The hosts of one entry to ask: for a plain entry both forms a learner could enter; for
    a tree the hosts under it that the data names, then its `check:` host."""
    if not entry.tree:
        return [entry.name, "www." + entry.name]
    under = [h for h in hosts_in_data if h.endswith("." + entry.name)]
    if entry.check and entry.check not in under:
        under.append(entry.check)
    return under


def plan(entries, addresses, reader, dois=DOIS):
    """[Ask] in the order asked: the listed hosts, the reader's paper forms, the DOIs."""
    by_host = collections.OrderedDict()
    doi_list = []
    for url, kind in addresses:
        doi = DOI_URL_RE.match(url)
        if doi:
            doi_list.append((doi.group(1), kind))
        else:
            by_host.setdefault(host_of(url), []).append((url, kind))
    asks = []
    for entry in entries:
        if entry.name == "doi.org":  # the resolver: asked by the DOIs below
            continue
        for host in forms_of(entry, list(by_host)):
            for url, kind in by_host.get(host, [])[:PER_HOST]:
                asks.append(Ask(url, host, kind, marker_of(url), entry, host))
            asks.append(Ask("https://%s/" % host, host, "front page", None, entry, host))
    asks.extend(paper_forms(by_host, doi_list, reader))
    taken = set()
    for doi, kind in sorted(doi_list):
        group = doi_group(doi)
        if group not in taken and len(taken) < dois:
            taken.add(group)
            url = "https://doi.org/" + doi
            asks.append(Ask(url, "doi.org", "doi, " + kind, doi.lower(), None, group))
    return asks


def paper_forms(by_host, doi_list, reader):
    """The reader's own forms, from numbers the data holds: a PubMed record, a PubMed Central
    text, and Europe PMC's search for a DOI (the address the reader builds for one)."""
    asks = []
    for host, pattern, form in (
        ("pubmed.ncbi.nlm.nih.gov", r"/([0-9]{1,9})/?\Z", "pmid:%s"),
        ("pmc.ncbi.nlm.nih.gov", r"/(PMC[0-9]{1,9})/?\Z", "pmc:%s"),
    ):
        for url, _kind in by_host.get(host, []):
            found = re.search(pattern, urllib.parse.urlsplit(url).path)
            if found:
                arg = form % found.group(1)
                first = "eutils.ncbi.nlm.nih.gov"
                asks.append(Ask(arg, first, "reader's form", None, None, arg.split(":")[0] + ":"))
                break
    if doi_list:
        doi = sorted(doi_list)[0][0]
        query = urllib.parse.quote('DOI:"%s"' % doi, safe="")
        url = reader.EPMC + "search?query=%s&resultType=core&format=json&pageSize=1" % query
        asks.append(Ask(url, host_of(url), "reader's form", doi.lower(), None, "doi search"))
    return asks


def content(reader, code, text):
    """True for a page read that is more than a short one (the reader's own `SHORT_TEXT`): a
    front door of a few lines, or a shell that waits for scripts, is not a page of content."""
    return code == reader.EXIT_READ and len(text) >= reader.SHORT_TEXT


def survey(asks, reader, gate, hosts, pause=PAUSE, opener=None, sleep=time.sleep):
    """[row] for the asks, in order: what was asked, the hosts requested on the way, the
    reader's outcome line, the characters read and whether the marker was in them. The next
    address of a host is asked only while none of it gave content, and the `www.` form of a
    name only when the data or the gate's list (`asked:`) names it or the reader was sent
    there: nobody else is."""
    rows, done = [], set()
    # every host requested so far: the data's, and where the reader was sent; and the list's own
    met = {a.entry.asked for a in asks if a.entry is not None and a.entry.asked}
    opener = opener or reader.get
    for ask in asks:
        if ask.entry is not None and ask.host in done:
            continue
        if ask.kind == "front page" and ask.host == "www." + ask.entry.name and ask.host not in met:
            continue
        passed = []

        def watch(url, end=None, passed=passed):
            host = gate.host_of(url)[0]
            if host and (not passed or passed[-1] != host):
                passed.append(host)
            return opener(url, end)

        if rows:
            sleep(pause)
        try:
            code, line, text = reader.find(ask.address, gate, hosts, watch)
        except Exception as error:  # a row, never a traceback
            name = re.sub(r"\W", "", type(error).__name__)[:40]
            code, line, text = reader.EXIT_NOT_REACHED, "not reached: - fault %s" % name, ""
        ok = code == reader.EXIT_READ
        met.update(passed)
        word, _colon, rest = line.partition(": ")
        if word == "refused" and rest:
            met.add(rest.split()[0])
        if content(reader, code, text) and ask.entry is not None:
            done.add(ask.host)
        rows.append(
            {
                "ask": ask,
                "passed": passed,
                "line": line,
                "read": ok,
                "content": content(reader, code, text),
                "chars": len(text) if ok else 0,
                "marker": None if ask.marker is None or not ok else ask.marker in text.lower(),
            }
        )
    return rows


def earned(rows):
    """{host: the row that earned it} for every host requested in a run that ended `read:` with
    a page of content."""
    found = collections.OrderedDict()
    for row in rows:
        if row["content"] and (row["ask"].kind != "front page" or front_page_counts(row, rows)):
            for host in row["passed"]:
                found.setdefault(host, row)
    return found


def front_page_counts(row, rows):
    """Where the data names addresses of an entry, they decide: its front pages count only once
    one of them gave content (PubMed's front page reads; its records do not)."""
    named = [
        r for r in rows if r["ask"].entry == row["ask"].entry and r["ask"].kind != "front page"
    ]
    return not named or any(r["content"] for r in named)


def learner_entries(entries, rows):
    """[(entry, what a learner writes, check host or None)] in the gate's order: the earned
    hosts each entry covers; a tree once, as `*.name`, with one host it was read through."""
    won = earned(rows)
    out = []
    for entry in entries:
        mine = [h for h in won if covers(entry, h)]
        if entry.tree:
            under = sorted(h for h in mine if h != entry.name)
            if under:
                out.append((entry, "*." + entry.name, under[0]))
            if entry.name in mine:
                out.append((entry, entry.name, None))
            continue
        for host in (entry.name, "www." + entry.name):
            if host in mine:
                out.append((entry, host, None))
    return out


def unlisted(rows):
    """{host the gate refused: [hosts that sent the reader there]}: redirect targets."""
    found = collections.OrderedDict()
    for row in rows:
        word, _colon, rest = row["line"].partition(": ")
        if word == "refused" and rest and row["passed"]:
            found.setdefault(rest.split()[0], [])
            if row["passed"][-1] not in found[rest.split()[0]]:
                found[rest.split()[0]].append(row["passed"][-1])
    return found


def cell(value):
    return str(value).replace("|", "/")


def marker_cell(row):
    return {None: "", True: "yes", False: "no"}[row["marker"]]


def report(entries, rows, today, bank=False, short=600, note=None):
    """The survey as Markdown: hosts, outcome lines and counts only."""
    won = earned(rows)
    listed = [r for r in rows if r["ask"].entry is not None]
    others = [r for r in rows if r["ask"].entry is None]
    learner = learner_entries(entries, rows)
    out = [
        "# Fetch survey: which listed hosts answer the shell reader",
        "",
        "Made by `python3 maintain.py fetch-survey` on %s (issue #593, ADR 0038). Every address"
        % today,
        "was read through `scripts/fetch_source.py`, one request at a time. Host names, the",
        "reader's outcome lines and counts only: no path, no DOI and no word of a page.",
        "",
        "- Where: %s." % cell(note.strip().rstrip(".")) if note else None,
        "- Addresses asked: %d (%d read)." % (len(rows), sum(1 for r in rows if r["read"])),
        "- Entries of `hooks/fetch_hosts.txt`: %d; hosts that earned a place: %d; entries a"
        % (len(entries), len(won)),
        "  learner adds: %d." % len(learner),
        "- Addresses came from the plugin's data%s; `front page`: the host's own."
        % (" and the claims bank's sources" if bank else ""),
        "- A host earns its place when a request to it was part of a run that ended `read:`",
        "  with at least %d characters (a shorter page is a front door, not content). Where"
        % short,
        "  the data names addresses of an entry, they decide: its front pages count only once",
        "  one of them gave content.",
        "- Marker: the longest word of the address's path, looked for in the page's text; for",
        "  a DOI's landing page, the DOI.",
        "",
        "## Listed hosts",
        "",
        "| Entry | Host asked | Address from | Hosts requested | Outcome | Characters | Marker |",
        "|---|---|---|---|---|---|---|",
    ]
    out = [line for line in out if line is not None]
    for row in listed:
        ask = row["ask"]
        out.append(
            "| `%s` | `%s` | %s | %s | `%s` | %s | %s |"
            % (
                cell(ask.entry.written),
                cell(ask.host),
                ask.kind,
                cell(" → ".join(row["passed"]) or "none"),
                cell(row["line"]),
                row["chars"] or "",
                marker_cell(row),
            )
        )
    out += [
        "",
        "## The reader's forms and the DOIs",
        "",
        "One DOI for each prefix and journal of the data. `doi.org` passes the reader on; the",
        "last host requested is the publisher's.",
        "",
        "| Asked | Address from | Hosts requested | Outcome | Characters | Marker |",
        "|---|---|---|---|---|---|",
    ]
    for row in others:
        ask = row["ask"]
        out.append(
            "| `%s` | %s | %s | `%s` | %s | %s |"
            % (
                cell(ask.label),
                ask.kind,
                cell(" → ".join(row["passed"]) or "none"),
                cell(row["line"]),
                row["chars"] or "",
                marker_cell(row),
            )
        )
    out += ["", "## What a learner enters", ""]
    out.append("The hosts that earned a place, as `--websites` writes them (%d):" % len(learner))
    out.append("")
    out.append(", ".join("`%s`" % written for _entry, written, _check in learner) or "none")
    out += ["", "## Left out, with the reason", ""]
    out.append("| Entry | Host | Why |")
    out.append("|---|---|---|")
    for entry in entries:
        asked = []
        for row in rows:
            for host in [row["ask"].host] + row["passed"]:
                if covers(entry, host) and host not in asked:
                    asked.append(host)
        for host in asked or [entry.name]:
            if host in won:
                continue
            mine = [r for r in rows if host in r["passed"] or r["ask"].host == host]
            lines = sorted(set(r["line"] for r in mine))
            why = "; ".join(lines) or "not asked"
            if len(lines) > MANY:
                why = "%d runs through it, none with content" % len(mine)
            out.append("| `%s` | `%s` | `%s` |" % (cell(entry.written), host, cell(why)))
    strays = unlisted(rows)
    out += ["", "## Hosts the reader was sent to that the gate does not list", ""]
    if strays:
        out += ["| Host | Sent there by |", "|---|---|"]
        for host, senders in strays.items():
            out.append("| `%s` | %s |" % (cell(host), ", ".join("`%s`" % s for s in senders)))
    else:
        out.append("None.")
    return "\n".join(out) + "\n"


WEBSITES_HEAD = """\
# The websites a learner adds to "Allowed websites" (issue #593, ADR 0038), exactly as written
# here: one entry per line; `#` starts a comment. Settings > Capabilities on claude.ai.
#
# Read by scripts/check_sites.py (which names an entry the account lacks) and by the engine
# (`cme.py websites`). An entry covers exactly the host written; `*.name` covers the hosts under
# the name, and is checked through the host beside it (`check: <host>`).
#
# Every entry answered the shell reader with a page in the survey of %s
# (docs/fetch-survey.md; `python3 maintain.py fetch-survey --websites` writes this file). A host
# of hooks/fetch_hosts.txt that did not is left out, and named there with its reason.
"""


def websites_text(entries, rows, today):
    """The learner's list, in the gate's order and under its headings."""
    out, group = [WEBSITES_HEAD % today], None
    for entry, written, check in learner_entries(entries, rows):
        if entry.group != group:
            group = entry.group
            out.append("\n# -- %s\n" % group)
        out.append("%s  # check: %s\n" % (written, check) if check else written + "\n")
    return "".join(out)


def cmd_fetch_survey(args, root):
    """Ask every listed host through the reader; write the report, and the learner's list."""
    plugin = os.path.join(root, "plugins", "clinical-cme")
    skill = os.path.join(plugin, "skills", "clinical-cme")
    reader = load_file(os.path.join(skill, "scripts", "fetch_source.py"), "cme_fetch_source")
    gate = reader.load_gate()
    hosts = reader.load_hosts(gate)
    with open(os.path.join(plugin, "hooks", gate.HOSTS_NAME), encoding="utf-8") as fh:
        entries = entries_of(fh.read().splitlines())
    asks = plan(entries, addresses_of(skill, args.bank), reader, args.dois)
    rows = survey(asks, reader, gate, hosts, args.pause)
    today = args.today or dt.date.today().isoformat()
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(report(entries, rows, today, bool(args.bank), reader.SHORT_TEXT, args.note))
    if args.websites:
        with open(args.websites, "w", encoding="utf-8") as fh:
            fh.write(websites_text(entries, rows, today))
    print(
        json.dumps(
            {
                "ok": True,
                "asked": len(rows),
                "read": sum(1 for r in rows if r["read"]),
                "entries": len(entries),
                "earned": len(earned(rows)),
            }
        )
    )
    return 0
