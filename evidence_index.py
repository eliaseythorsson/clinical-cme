#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Evidence indexes (issue #243): documents cut into passages, in the one form the engine's
`evidence-match` reads, so that a round's checker finds a claim's source text locally before it
looks for anything on the web. Nothing here ships with the plugin. Two builders:

    python3 evidence_index.py library FOLDER --out library.jsonl.gz
        A learner's own library: the documents they downloaded themselves (PDF, HTML, text,
        Markdown, JATS XML) in FOLDER and its subfolders. For their own use, in a place of
        their own (a private repository, a folder on their computer): the index holds the
        documents' text, so it is never put into this repository, the plugin or a data branch.
        FOLDER/library.json may describe the documents:
            {"documents": [{"file": "esc-af-2024.pdf", "tag": "ESC AF 2024",
                            "title": "…", "year": 2024, "url": "https://…"}]}
        A file it does not list is indexed under its file name, and a file name that ends in
        a year ("ESC AF 2024.pdf") is taken as the guideline tag. PDFs need `pdftotext`
        (poppler-utils).

    python3 evidence_index.py open --sources evidence_sources.json --out evidence_open.jsonl.gz
        The open-text index: for each source of the list ({"sources": [{"tag", "doi" or
        "pmcid", or neither with a "year"; "expect": [words of its title]}]}), Europe PMC is asked
        for the article (by its identifier, or by those title words) and its
        licence and, only under a licence that permits redistribution (OPEN_LICENCES), for its
        full text. A source under any other licence is listed with its identifiers and no text.
        Run by the repo's `evidence-index` workflow, which publishes the file on the
        `evidence-index` branch.

The file: gzip-compressed JSON lines. Line 1, the header:

    {"v": 1, "kind": "evidence_index", "built": "YYYY-MM-DD", "source": "personal" | "open",
     "documents": [{"tag", "title", "year", "url", "licence", "passages", …}]}

then one line per passage, [document, locator, text]: the document's place in the header, where
the passage is ("p. 23 · 4.2 Anticoagulation"), and its text. The same documents give the same
file. Python 3.8+, standard library only.
"""

import argparse
import datetime as dt
import gzip
import html
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

INDEX_VERSION = 1
PASSAGE = 1500  # characters a passage aims at: a paragraph or a few short ones under one heading
READ = (".pdf", ".html", ".htm", ".txt", ".md", ".xml")
MANIFEST = "library.json"
USER_AGENT = (
    "Mozilla/5.0 (compatible; clinical-cme-evidence-index/1; "
    "+https://github.com/eliaseythorsson/clinical-cme)"
)
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
# licences under which a source's text may be redistributed with attribution (issue #243);
# anything else, and a source without a licence on record, is listed without its text. The
# non-commercial ones are kept only when asked for (`--licences nc`): whether this index is a
# non-commercial use is the owner's call, not the script's
OPEN_LICENCES = ("cc0", "cc by", "cc by-sa")
NC_LICENCES = ("cc by-nc", "cc by-nc-sa")
NOT_THE_DOCUMENT_RE = re.compile(
    r"^\[|^(?:corrigendum|erratum|correction|comment|reply|response|re:|editorial|letter|"
    r"author'?s'? reply|in reply|retraction)\b|\b(?:corrigendum|erratum) (?:to|for)\b|"
    r"\binforming the\b|\baccording to\b|\badherence to\b|\bdeviations? from\b|"
    r"\bcompliance with\b|\bimplementation of\b",
    re.I,
)
KIND_RE = re.compile(
    r"guideline|recommendation|consensus|criteria|statement|definition|classification|"
    r"standards|guidance|position paper|report",
    re.I,
)
MAX_BYTES = 40 * 1024 * 1024

# ---------------------------------------------------------------- text into passages

HEADING_RE = re.compile(
    r"^(?:(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?|[A-Z]\.|Appendix [A-Z0-9]+|Table \d+[.:]?|"
    r"Recommendations?(?: \d+(?:\.\d+)*)?[.:]?)\s+)?[A-Z][^.!?]{2,88}$"
)
NUMBERED_RE = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?|Table \d+[.:]?|Appendix [A-Z0-9]+)\s")


def is_heading(line, numbered_only=False):
    """Whether a line of plain text reads as a heading: short, starting with a capital, without
    a sentence's end; with `numbered_only`, only one that starts with a section or table number
    (a PDF's running text has many short capitalised lines)."""
    line = line.strip()
    if not line or len(line) > 90 or line.endswith((",", ";", ":")) and not NUMBERED_RE.match(line):
        return False
    if numbered_only and not NUMBERED_RE.match(line):
        return False
    return bool(HEADING_RE.match(line)) and len(line.split()) <= 14


def paragraphs(text, numbered_only=False):
    """[(heading or None, paragraph)] of plain text: paragraphs are separated by blank lines, a
    word hyphenated across a line end is joined, and a heading line stands for what follows."""
    out, heading, lines = [], None, []

    def close():
        if lines:
            para = " ".join(lines)
            para = re.sub(r"(\w)- (\w)", r"\1\2", para) if "- " in para else para
            out.append((heading, " ".join(para.split())))
            del lines[:]

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            close()
        elif not lines and is_heading(line, numbered_only):
            heading = " ".join(line.split())
        else:
            lines.append(line)
    close()
    return out


def passages(blocks, size=PASSAGE):
    """[(locator, text)] from [(page or None, heading or None, paragraph)]: consecutive
    paragraphs under one heading and on one page are joined up to about `size` characters; a
    longer paragraph is cut at sentence ends."""
    out, where, parts, length = [], None, [], 0

    def close():
        if parts:
            page, heading = where
            locator = " · ".join(x for x in ("p. %s" % page if page else "", heading or "") if x)
            out.append((locator, " ".join(parts)))
            del parts[:]

    for page, heading, para in blocks:
        for piece in _pieces(para, size):
            if parts and ((page, heading) != where or length + len(piece) > size):
                close()
                length = 0
            where = (page, heading)
            parts.append(piece)
            length += len(piece) + 1
    close()
    return out


def _pieces(para, size):
    if len(para) <= size:
        return [para] if para else []
    out, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])", para):
        while len(sentence) > size:  # no sentence end to cut at: cut at a space
            cut = sentence.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            out.append((current + " " + sentence[:cut]).strip() if current else sentence[:cut])
            current, sentence = "", sentence[cut:].strip()
        if current and len(current) + len(sentence) + 1 > size:
            out.append(current)
            current = sentence
        else:
            current = (current + " " + sentence).strip()
    return out + ([current] if current else [])


# ---------------------------------------------------------------- reading a document


def pdf_pages(path, run=subprocess.run):
    """The pages of a PDF as plain text, by `pdftotext`; raises OSError when it is not there
    or fails."""
    done = run(
        ["pdftotext", "-enc", "UTF-8", "-q", path, "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if done.returncode != 0:
        raise OSError("pdftotext failed: %s" % done.stderr.decode("utf-8", "replace")[:200])
    return done.stdout.decode("utf-8", "replace").split("\f")


PAGE_NUMBER_RE = re.compile(r"^(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.I)
LABEL_RE = re.compile(
    r"^(?:table|figure|fig\.|box|recommendation|section|chapter|appendix)\b", re.I
)
EDGE_NUMBER_RE = re.compile(r"^(?:\d+\s+(\D+)|(\D+?)\s+\d+)$")


def _running_key(line):
    """What a line is compared by, to tell a running head or foot: a page number is one thing
    whatever its number, and so is a short line with a number at one end ("3314 ESC
    Guidelines"); any other line is itself."""
    line = " ".join(line.split())
    if PAGE_NUMBER_RE.match(line):
        return "#"
    m = None if LABEL_RE.match(line) else EDGE_NUMBER_RE.match(line)
    return "# " + (m.group(1) or m.group(2)) if m and len(line.split()) <= 8 else line


def strip_running_lines(pages):
    """The pages without the lines that repeat on most of them (running heads and feet, page
    numbers): a line that, by `_running_key`, is on more than half of the pages."""
    if len(pages) < 4:
        return pages
    seen = {}
    for page in pages:
        for key in {_running_key(x) for x in page.splitlines() if x.strip()}:
            seen[key] = seen.get(key, 0) + 1
    running = {k for k, n in seen.items() if n > len(pages) / 2 and len(k) < 120}
    return [
        "\n".join(x for x in page.splitlines() if _running_key(x) not in running) for page in pages
    ]


class _Html(HTMLParser):
    SKIP = ("script", "style", "nav", "footer", "header", "noscript", "svg", "form")
    BLOCK = ("p", "li", "td", "th", "div", "section", "article", "blockquote", "tr", "br", "dd")
    HEAD = ("h1", "h2", "h3", "h4", "h5")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.heading, self.text, self.skip, self.in_head = [], None, [], 0, False

    def close_block(self):
        text = " ".join("".join(self.text).split())
        self.text = []
        if text and self.in_head:
            self.heading = text[:120]
        elif text:
            self.blocks.append((None, self.heading, text))

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK or tag in self.HEAD:
            self.close_block()
            self.in_head = tag in self.HEAD

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK or tag in self.HEAD:
            self.close_block()
            self.in_head = False

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)


def html_blocks(text):
    p = _Html()
    p.feed(text)
    p.close_block()
    return p.blocks


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def jats_blocks(data):
    """[(None, heading, paragraph)] of a JATS article (the full text Europe PMC gives): its
    abstract and body by section, the section titles joined as the heading; tables as one line
    per row. Raises ValueError on XML that is not read (entities, not well formed)."""
    if re.search(rb"<!ENTITY", data, re.I):
        raise ValueError("the XML declares entities: not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError("not readable XML: %s" % e) from None
    out = []

    def text_of(el):
        return " ".join("".join(el.itertext()).split())

    def walk(el, trail):
        for child in el:
            name = _local(child.tag)
            if name == "sec":
                title = next((text_of(c) for c in child if _local(c.tag) == "title"), "")
                walk(child, trail + [title] if title else trail)
            elif name == "p":
                text = text_of(child)
                if text:
                    out.append((None, " › ".join(trail[-2:]) or None, text))
            elif name in ("table-wrap", "boxed-text", "list", "disp-quote"):
                label = next((text_of(c) for c in child if _local(c.tag) in ("label", "title")), "")
                rows = [
                    " ".join(t for t in (text_of(c) for c in r) if t) or text_of(r)
                    for r in child.iter()
                    if _local(r.tag) in ("tr", "list-item")
                ]
                where = " › ".join((trail + [label] if label else trail)[-2:]) or None
                for row in rows or [text_of(child)]:
                    if row:
                        out.append((None, where, row))
            elif name in ("abstract", "body", "front", "article-meta", "article", "sub-article"):
                walk(child, trail + ["Abstract"] if name == "abstract" else trail)

    walk(root, [])
    return out


def document_blocks(path, run=subprocess.run):
    """[(page or None, heading or None, paragraph)] of one document, by its file type."""
    kind = os.path.splitext(path)[1].lower()
    if kind == ".pdf":
        out = []
        for n, page in enumerate(strip_running_lines(pdf_pages(path, run)), 1):
            heading = out[-1][1] if out else None
            for h, para in paragraphs(page, numbered_only=True):
                heading = h or heading
                out.append((n, heading, para))
        return out
    with open(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("larger than %d MB" % (MAX_BYTES // 2**20))
    if kind == ".xml":
        return jats_blocks(data)
    text = data.decode("utf-8", "replace")
    if kind in (".html", ".htm"):
        return html_blocks(text)
    if kind == ".md":
        text = re.sub(r"^#{1,6}\s*(.+?)\s*#*$", r"\n\1\n", text, flags=re.M)
    return [(None, h, p) for h, p in paragraphs(text)]


# ---------------------------------------------------------------- writing


def pack(header, rows):
    """The index file's bytes: the same header and rows give the same bytes."""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as z:
        for obj in [header] + rows:
            z.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            z.write(b"\n")
    return buf.getvalue()


def read_index(data):
    lines = gzip.decompress(data).decode("utf-8").splitlines()
    return json.loads(lines[0]), [json.loads(x) for x in lines[1:]]


def header_of(source, today, documents):
    return {
        "v": INDEX_VERSION,
        "kind": "evidence_index",
        "built": today,
        "source": source,
        "documents": documents,
    }


# ---------------------------------------------------------------- a learner's own library


def library_files(folder):
    """The documents of a library folder, by path relative to it, in a fixed order."""
    out = []
    for base, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith(READ) and not name.startswith("."):
                out.append(os.path.relpath(os.path.join(base, name), folder).replace(os.sep, "/"))
    return sorted(out)


def build_library(folder, today, run=subprocess.run):
    """(header, rows) of the index of a library folder. A document that cannot be read is
    listed with its `error` and no passages."""
    listed = {}
    manifest = os.path.join(folder, MANIFEST)
    if os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as f:
            for d in json.load(f).get("documents") or []:
                if isinstance(d, dict) and d.get("file"):
                    listed[str(d["file"]).replace(os.sep, "/")] = d
    documents, rows = [], []
    for rel in library_files(folder):
        told = listed.get(rel, {})
        name = os.path.splitext(os.path.basename(rel))[0]
        year = told.get("year")
        if not isinstance(year, int):
            m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", name)
            year = int(m.group(0)) if m else None
        doc = {
            # a file named after the guideline tag ("ESC AF 2024.pdf") needs no entry in the list
            "tag": told.get("tag") or (" ".join(name.replace("_", " ").split()) if year else None),
            "title": told.get("title") or " ".join(re.split(r"[-_]+", name)),
            "year": year,
            "url": told.get("url") or None,
            "licence": None,
            "file": rel,
            "passages": 0,
        }
        documents.append(doc)
        try:
            found = passages(document_blocks(os.path.join(folder, rel), run))
        except (OSError, ValueError) as e:
            doc["error"] = (str(e) or type(e).__name__)[:160]
            continue
        doc["passages"] = len(found)
        if not found:
            doc["error"] = "no text found (a scanned PDF has none: it needs text recognition first)"
        rows += [[len(documents) - 1, locator, text] for locator, text in found]
    return header_of("personal", today, documents), rows


# ---------------------------------------------------------------- the open-text index


def fetch(url, timeout=60, tries=3, wait=5.0, sleep=time.sleep, opener=urllib.request.urlopen):
    """The bytes at an https address. A server that is busy (HTTP 429, 5xx) or a connection
    that drops is tried again, up to `tries` times, `wait` seconds apart and then twice that."""
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("not an https address")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, tries + 1):
        try:
            with opener(req, timeout=timeout) as r:  # the scheme is checked above
                data = r.read(MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as e:
            if attempt == tries or (e.code != 429 and e.code < 500):
                raise
        except OSError:  # a dropped connection or a read that timed out (URLError is one)
            if attempt == tries:
                raise
        sleep(wait * attempt)
    if len(data) > MAX_BYTES:
        raise ValueError("larger than %d MB" % (MAX_BYTES // 2**20))
    return data


def europe_pmc_record(source, get):
    """Europe PMC's record of a source ({"doi"} or {"pmcid"}), or None when it has none."""
    if source.get("pmcid"):
        query = "PMCID:%s" % source["pmcid"]
    elif source.get("doi"):
        query = 'DOI:"%s"' % source["doi"]
    else:
        raise ValueError("a source needs a doi or a pmcid")
    url = "%s/search?query=%s&resultType=core&format=json&pageSize=5" % (
        EUROPE_PMC,
        urllib.parse.quote(query),
    )
    found = json.loads(get(url).decode("utf-8", "replace"))
    results = (found.get("resultList") or {}).get("result") or []
    return results[0] if results else None


def fold(text):
    """Text as titles are compared: lower case, hyphens and dashes as spaces, British and
    American spelling alike."""
    t = " ".join(re.sub(r"[-‐‑–—/]", " ", html.unescape(str(text or "")).lower()).split())
    for a, b in (("ae", "e"), ("oe", "e"), ("our", "or"), ("isation", "ization"), ("ise", "ize")):
        t = t.replace(a, b)
    return t


def find_record(source, get):
    """(record, candidates) for a source given by the words its title holds (`expect`) and its
    year: Europe PMC is searched by title within a year of it, and the record taken is one whose
    title holds every word, is not a correction or a comment, and comes first by: the year
    nearest, a title that names a guideline, the most cited. (None, n) when none fits."""
    words = [w for w in source.get("expect") or [] if str(w).strip()]
    year = source.get("year")
    if not words or not isinstance(year, int):
        raise ValueError("a source without an identifier needs `expect` words and a `year`")
    span = " AND PUB_YEAR:[%d TO %d]" % (year - 1, year + 1)
    longest = max(words, key=len)
    seen, results = set(), []
    for query in (
        " AND ".join('TITLE:"%s"' % w.replace('"', "") for w in words),
        'TITLE:"%s"' % longest.replace('"', ""),
    ):
        # the light result: the full one, fifty at a time, is slow enough to time out
        url = "%s/search?query=%s&resultType=lite&format=json&pageSize=50" % (
            EUROPE_PMC,
            urllib.parse.quote(query + span),
        )
        found = json.loads(get(url).decode("utf-8", "replace"))
        for r in (found.get("resultList") or {}).get("result") or []:
            if r.get("id") not in seen:
                seen.add(r.get("id"))
                results.append(r)
        if results:
            break
    fits = []
    for r in results:
        title = " ".join(html.unescape(str(r.get("title") or "")).split())
        if NOT_THE_DOCUMENT_RE.search(title) or not all(fold(w) in fold(title) for w in words):
            continue
        y = str(r.get("pubYear") or "")
        fits.append(
            (
                (
                    abs(int(y) - year) if y.isdigit() else 9,
                    not KIND_RE.search(title),
                    -int(r.get("citedByCount") or 0),
                    len(title),
                ),
                r,
            )
        )
    fits.sort(key=lambda x: x[0])
    return (fits[0][1] if fits else None), len(fits)


def licence_of(record):
    return " ".join(str(record.get("license") or "").lower().replace("_", " ").split())


def build_open(
    sources, get, today, pause=0.0, sleep=time.sleep, licences=OPEN_LICENCES, until=None, log=None
):
    """(header, rows) of the open-text index for `sources`. Each is listed with what Europe PMC
    says of it; its text is kept only under a licence of `licences`, and only when the record's
    title holds every word of the source's `expect` (so that a wrong identifier does not put
    another paper under the tag). A source with neither a doi nor a pmcid is looked for by those
    words and its year (`find_record`), and listed as `resolved` by search."""
    documents, rows = [], []
    for source in sources:
        doc = {
            "tag": source.get("tag"),
            "title": source.get("title"),
            "year": source.get("year"),
            "url": None,
            "licence": None,
            "doi": source.get("doi"),
            "pmcid": source.get("pmcid"),
            "passages": 0,
        }
        documents.append(doc)
        if until is not None and time.time() > until:
            doc["error"] = "not asked: the build's time ran out"
            continue
        try:
            if source.get("doi") or source.get("pmcid"):
                record = europe_pmc_record(source, get)
            else:
                record, doc["candidates"] = find_record(source, get)
                doc["resolved"] = "search"
                found = {k: record[k] for k in ("doi", "pmcid") if record and record.get(k)}
                if found:  # the search's light record names no licence: ask for the full one
                    record = europe_pmc_record(found, get) or record
            sleep(pause)
            if not record:
                doc["error"] = "not found at Europe PMC"
                continue
            title = " ".join(html.unescape(str(record.get("title") or "")).split())
            missing = [w for w in source.get("expect") or [] if fold(w) not in fold(title)]
            if missing:
                doc["error"] = "another paper by its title (%s): %s" % (
                    ", ".join(missing),
                    title[:90],
                )
                continue
            doc["title"] = title or doc["title"]
            year = str(record.get("pubYear") or "")
            doc["year"] = int(year) if year.isdigit() else doc["year"]
            doc["doi"] = record.get("doi") or doc["doi"]
            doc["pmcid"] = record.get("pmcid") or doc["pmcid"]
            doc["licence"] = licence_of(record) or None
            doc["pmid"] = record.get("pmid")
            doc["journal"] = ((record.get("journalInfo") or {}).get("journal") or {}).get("title")
            if doc["doi"]:
                doc["url"] = "https://doi.org/%s" % doc["doi"]
            elif doc["pmcid"]:
                doc["url"] = "https://europepmc.org/article/PMC/%s" % doc["pmcid"]
            if doc["licence"] not in licences:
                doc["error"] = "licence %s: listed without its text" % (doc["licence"] or "unknown")
                continue
            if not doc["pmcid"]:
                doc["error"] = "no full text at Europe PMC"
                continue
            found = passages(jats_blocks(get("%s/%s/fullTextXML" % (EUROPE_PMC, doc["pmcid"]))))
            sleep(pause)
        except (OSError, ValueError) as e:
            doc["error"] = (str(e) or type(e).__name__)[:160]
            continue
        finally:
            if log:
                log("%s: %s" % (doc["tag"] or doc["pmcid"], doc.get("error") or doc["licence"]))
        doc["passages"] = len(found)
        rows += [[len(documents) - 1, locator, text] for locator, text in found]
    return header_of("open", today, documents), rows


def smoke_sources(get, count=4):
    """A few articles Europe PMC lists now as open access under CC BY with "guideline" in
    their title: for the workflow's check on a pull request that the
    search, the licence field and the full text still come as this file reads them (one of
    them may be without full text that day). What it builds is not published."""
    query = 'TITLE:guideline AND OPEN_ACCESS:y AND LICENSE:"cc by" AND HAS_FT:y'
    url = "%s/search?query=%s&resultType=core&format=json&pageSize=25" % (
        EUROPE_PMC,
        urllib.parse.quote(query),
    )
    found = json.loads(get(url).decode("utf-8", "replace"))
    results = (found.get("resultList") or {}).get("result") or []
    out = [
        {"tag": None, "pmcid": r["pmcid"]}
        for r in results
        if r.get("pmcid") and licence_of(r) == "cc by"
    ]
    if not out:
        raise ValueError(
            "Europe PMC returned no open guideline under CC BY: the query or the fields changed"
        )
    return out[:count]


# ---------------------------------------------------------------- the command line


def summary(header, rows, out, data):
    docs = header["documents"]
    return {
        "ok": True,
        "out": out,
        "source": header["source"],
        "built": header["built"],
        "documents": len(docs),
        "indexed": sum(1 for d in docs if d["passages"]),
        "passages": len(rows),
        "bytes": len(data),
        "not_indexed": [
            {"document": d.get("file") or d.get("tag") or d.get("doi"), "why": d["error"]}
            for d in docs
            if d.get("error")
        ][:40],
        "not_indexed_count": sum(1 for d in docs if d.get("error")),
        # sources Europe PMC gave no answer for (timed out, or the build's time ran out)
        "unanswered": sum(
            1 for d in docs if re.search(r"timed out|not asked", d.get("error") or "")
        ),
        "licences": _count(
            d.get("licence") or "none on record" for d in docs if d.get("doi") or d.get("pmcid")
        ),
    }


def _count(values):
    out = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items(), key=lambda x: (-x[1], x[0])))


def report(header):
    """The documents of an index as tab-separated lines, for a person to read through: tag,
    year, licence, passages, identifier, title or why it is not there."""
    lines = ["tag\tyear\tlicence\tpassages\tidentifier\ttitle or reason"]
    for d in header["documents"]:
        found = d.get("doi") or d.get("pmcid")
        lines.append(
            "\t".join(
                str(x if x is not None else "")
                for x in (
                    d.get("tag"),
                    d.get("year"),
                    d.get("licence"),
                    d.get("passages"),
                    found,
                    (d.get("title") if found else d.get("error")) or "",
                )
            )
        )
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("library")
    s.add_argument("folder")
    s = sub.add_parser("open")
    s.add_argument("--sources", required=True)
    s.add_argument("--pause", type=float, default=0.5)
    s.add_argument("--smoke", action="store_true")
    s.add_argument("--licences", choices=("open", "nc"), default="open")
    s.add_argument("--minutes", type=float, default=100.0)
    s.add_argument("--report")
    for p in sub.choices.values():
        p.add_argument("--out", required=True)
        p.add_argument("--today")
    args = ap.parse_args(argv)
    today = args.today or dt.date.today().isoformat()
    if args.command == "library":
        if not os.path.isdir(args.folder):
            print(json.dumps({"ok": False, "error": "%s is not a folder" % args.folder}))
            return 1
        header, rows = build_library(args.folder, today)
    else:
        with open(args.sources, encoding="utf-8") as f:
            sources = json.load(f)["sources"]
        if args.smoke:  # a check that the route still works: one open guideline, found now
            try:
                sources = smoke_sources(fetch) + sources
            except (OSError, ValueError) as e:  # Europe PMC does not answer today
                print("smoke: %s" % e, file=sys.stderr, flush=True)
        allowed = OPEN_LICENCES + (NC_LICENCES if args.licences == "nc" else ())

        def get(url):  # a search answers in a second or two: a slow one is not waited out
            return fetch(url, timeout=25, tries=2, wait=3.0)

        def log(text):
            print(text, file=sys.stderr, flush=True)

        header, rows = build_open(
            sources,
            get,
            today,
            pause=args.pause,
            licences=allowed,
            until=time.time() + 60 * args.minutes,
            log=log,
        )
        if args.report:
            with open(args.report, "w", encoding="utf-8") as f:
                f.write(report(header))
    data = pack(header, rows)
    with open(args.out, "wb") as f:
        f.write(data)
    print(json.dumps(summary(header, rows, args.out, data), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
