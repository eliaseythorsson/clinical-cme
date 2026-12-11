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
        (poppler-utils). Beside the index it writes the same passages as a SQLite database
        with a full-text index (`library.db`; `--no-db` leaves it out), which the engine asks
        first; a file that is on disk twice under two tags is indexed once and found by
        either, and a file that reads as an erratum or a summary is listed under `check`,
        unless its entry in library.json says `"checked": "<the file's sha256>"` (issue #285,
        `checked_mark`): the person's word that it is the full document, kept while the file
        is unchanged.
        A guideline's recommendations are also read as rows (issue #266), by the parsers of
        `evidence_rows.py` when it is beside this file (`row_families` says which parser reads
        which document); the summary counts them by family. A model's reading of a guideline's
        recommendations (issue #268, `docs/esc-ai-pass.md`), kept in the folder as
        `_rows/<file's name without .pdf>.ai.jsonl`, is merged with the rule's rows
        (`evidence_rows.merge`); the summary counts the rows by how they were read and lists
        where rule and model disagree. In a document a model read, the rows only the rule
        read are left out (issue #321); `rows_ai` still counts them (`rule_only`). Two rows of
        one guideline that are one recommendation printed twice are listed under `rows_twins`
        by page (issue #348), and where the copies differ both are disputed (`twin`). A
        disputed row read against its page and settled (issue #358, `_rows/_settled.jsonl`,
        `evidence_rows.read_settled`) is confirmed, with the wording and grade the page gives
        (source `page` where they are the other reading's), or left out; the summary's
        `rows_settled` counts what the answers did, and which were stale.
        With `--if-changed` nothing is built when the folder is as it was at the last build
        (which a scheduled rebuild asks first). `--jobs` documents are read at once, each in a
        process of its own (by default as many as the computer has CPUs); the index is the same.
        With the database it writes the topic cards (issue #271), `cards.jsonl` beside the
        index (`--cards`; `--no-cards` leaves them out): for each decision point of the
        blueprint (`--blueprint`; by default blueprint.json beside this file, else the
        repository's default blueprint) and each guideline tag it cites, the few rows of that
        guideline its words rank first (`build_cards`). Cards hold the rows' text: they stay
        where the index is. A changed blueprint counts as a change for `--if-changed`.
        The card pass (issue #310, `docs/card-pass.md`): each pair is matched to up to
        `--card-candidates` rows (8), and a model's answer kept in the folder as
        `_rows/_cards.ai.jsonl` says which of them govern the point, each with a one-line
        paraphrase, or that none does (no card); a pair it has not answered keeps the rows the
        rank keeps (`--card-rows`). The summary's `cards.pass` counts them.

    python3 evidence_index.py card-todo LIBRARY.db [--blueprint B] [--chunk N --out-dir DIR]
        The pairs of point and tag the card pass has no current answer for, with their
        candidate rows, as JSON lines; how many and about how many tokens to stderr.
    python3 evidence_index.py cards LIBRARY.db [--blueprint B] [--out cards.jsonl]
        The topic cards written again from a built database and the pass's answers, without
        building the library.

    python3 evidence_index.py open --sources evidence_sources.json --out evidence_open.jsonl.gz
        The open-text index: for each source of the list ({"sources": [{"tag", "doi" or
        "pmcid", or neither with a "year"; "expect": [words of its title]}]}), Europe PMC is asked
        for the article (by its identifier, or by those title words) and its
        licence and, only under a licence that permits redistribution (OPEN_LICENCES), for its
        full text. A source under any other licence is listed with its identifiers and no text,
        and one pinned to a DOI that Europe PMC does not hold, with its DOI's address.
        Run by the repo's `evidence-index` workflow, which publishes the file on the
        `evidence-index` branch.

The file: gzip-compressed JSON lines. Line 1, the header:

    {"v": 1, "kind": "evidence_index", "built": "YYYY-MM-DD", "source": "personal" | "open",
     "documents": [{"tag", "title", "year", "url", "licence", "passages", …}]}

then one line per passage, [document, locator, text]: the document's place in the header, where
the passage is ("p. 23 · 4.2 Anticoagulation"), and its text; then, in a library's index, one
line per recommendation row, [document, locator, text, row] (`ROW_FIELDS`), which a reader that
knows no rows takes for one more passage. The same documents give the same file. Python 3.8+, standard library only.
"""

import argparse
import datetime as dt
import fnmatch
import gzip
import hashlib
import html
import importlib.util
import io
import itertools
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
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

    raws = text.splitlines()
    for at, raw in enumerate(raws):
        line = raw.strip()
        after = raws[at + 1].strip() if at + 1 < len(raws) else ""
        if not line:
            close()
        elif not lines and is_heading(line, numbered_only) and not after[:1].islower():
            # a numbered line that runs on in lower case is a sentence ("17. For adults with
            # sepsis" / "we recommend …"), not a heading
            heading = " ".join(line.split())
        else:
            lines.append(line)
    close()
    return out


REFERENCE_RE = re.compile(r"\bet al\b|doi\.org/|\b(?:19|20)\d{2};\s?\d+", re.I)
REFERENCES_HEAD_RE = re.compile(
    r"^(?:\d+\.?\s+)?(?:references|bibliography|literature cited)$", re.I
)


def is_references(heading, text):
    """Whether a paragraph belongs to a reference list (under such a heading, or dense with
    citations): it names trials and drugs without saying anything of them, and is not indexed."""
    if heading and REFERENCES_HEAD_RE.match(heading.strip()):
        return True
    return len(REFERENCE_RE.findall(text)) >= max(4, len(text) // 250)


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
        if is_references(heading, para):
            continue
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


def pdf_pages(path, run=subprocess.run, module=None):
    """The pages of a PDF as plain text, by `pdftotext`; raises OSError when it is not there
    or fails. With `module` (evidence_rows), its `passage_pages`: the same reading with the
    signs, units and powers of ten put right as the rows' are (issue #340)."""
    if module is not None and hasattr(module, "passage_pages"):
        try:
            return module.passage_pages(path, run=run)
        except OSError:
            raise
        except Exception:  # noqa: BLE001 - a fault in the fixes costs them, not the passages
            pass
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


def document_blocks(path, run=subprocess.run, module=None):
    """[(page or None, heading or None, paragraph)] of one document, by its file type (a PDF's
    pages read by `pdf_pages`, with `module`'s sign fixes where it is given)."""
    kind = os.path.splitext(path)[1].lower()
    if kind == ".pdf":
        out = []
        for n, page in enumerate(strip_running_lines(pdf_pages(path, run, module)), 1):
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


# ---------------------------------------------------------------- recommendation rows (issue #266)

# A row's line in the index: [document, locator, text, row], where row holds ROW_FIELDS; the
# database's `rows` table holds the same, as ROW_COLUMNS. `id` is the same at every rebuild of
# the same file: the document's hash and the guideline's own number for the row, or a hash of
# its text where it has none. `source` says how it was read (`rule`: by a parser of
# evidence_rows.py; `ai`: by a model, issue #268; `rule+ai`: by both, with the same class and
# level, in the rule's wording) and `confirmed` whether it has been read against its page by a
# second, independent reader (a model agreeing with the rule, or a checker; 0 until then).
# ROW_EXTRA (issue #324), written only where set: `context` (the sub-heading of the table the
# row stands under), `expanded` (`text` with its abbreviations written out), `abbr` (each
# abbreviation, its long form and where that came from) and `unexplained` (those no source
# explained); neither `text` nor `id` depends on them. ROW_DISPUTE (issue #344), written only
# where set: `disputed` (a row two readings disagree on, by kind: a checker reads its page
# before using it) and `second_text` (the other reading's wording, beside the row's own).
ROW_FIELDS = (
    "id",
    "page",
    "number",
    "section",
    "strength",
    "level",
    "family",
    "source",
    "confirmed",
)
ROW_EXTRA = ("context", "expanded", "abbr", "unexplained")
ROW_DISPUTE = ("disputed", "second_text")
ROW_COLUMNS = (
    "id text primary key",
    "doc integer",
    "page integer",
    "number text",
    "section text",
    "text text",
    "strength text",
    "level text",
    "family text",
    "source text",
    "confirmed integer",
    "context text",
    "expanded text",
    "unexplained text",
    "abbr text",
    "disputed text",
    "second_text text",
)
ROWS_FILE = "evidence_rows.py"
AI_FOLDER = "_rows"  # where a model's rows are kept in a library folder (evidence_rows.AI_FOLDER)
SETTLED_FILE = "_settled.jsonl"  # disputed rows read on their page (evidence_rows.SETTLED_FILE)


def split_lines(lines):
    """(passages, rows) of an index's lines: a passage is [document, locator, text], a row has
    its fields as a fourth element."""
    passages, rows = [], []
    for line in lines:
        (rows if len(line) > 3 and isinstance(line[3], dict) else passages).append(line)
    return passages, rows


def row_record(line):
    """A row's line as the values of the database's `rows` table, in ROW_COLUMNS' order."""
    doc, _, text, row = line[:4]
    return (
        row["id"],
        doc,
        row.get("page"),
        row.get("number"),
        row.get("section"),
        text,
        row.get("strength"),
        row.get("level"),
        row.get("family"),
        row.get("source") or "rule",
        int(row.get("confirmed") or 0),
        row.get("context") or None,
        row.get("expanded") or None,
        "; ".join(row["unexplained"]) if row.get("unexplained") else None,
        json.dumps(row["abbr"], ensure_ascii=False) if row.get("abbr") else None,
        "; ".join(row["disputed"]) if row.get("disputed") else None,
        row.get("second_text") or None,
    )


_ROWS = {}


def rows_module():
    """evidence_rows.py from beside this file, or None when it is not there (a library job that
    fetched only this file builds passages alone, and its summary says so)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ROWS_FILE)
    if path not in _ROWS:
        module = None
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("evidence_rows", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        _ROWS[path] = module
    return _ROWS[path]


def _patterns(value):
    if not value:
        return []
    return [value] if isinstance(value, str) else list(value)


def row_families(parsers, name, tag, family_files=None, fallback=()):
    """The families whose parsers read a document, in the order they are tried (the first that
    gives rows is kept): a family the guideline tag's first word names ("NICE NG250 2025":
    `nice`), then one whose files (`family_files`, evidence_rows.FAMILY_FILES: a pattern or a
    list of them) match the file's name, in the order of `parsers`; then the families of
    `fallback` (evidence_rows.FALLBACK, when it has one), for a document no family names or
    whose own parser found nothing. A family is in `parsers` or it is not tried."""
    words = re.findall(r"[a-z0-9]+", str(tag or "").lower())
    first = words[0] if words else None
    low = name.lower()
    named = [f for f in parsers if f == first]
    named += [
        f
        for f in parsers
        if f not in named
        and any(fnmatch.fnmatch(low, p.lower()) for p in _patterns((family_files or {}).get(f)))
    ]
    return named + [f for f in fallback or () if f in parsers and f not in named]


def row_lines(doc_index, sha, rows, family):
    """The index's lines for a document's rows as a parser gave them ({page, text, strength}
    and what else the family has: number, section, dated, class, level or (graded) certainty; source and confirmed
    when the rows were merged with a model's, issue #268)."""
    out, seen = [], {}
    for row in rows:
        text = " ".join(str(row.get("text") or "").split())
        if not text:
            continue
        number = row.get("number")
        key = str(number) if number else "t" + hashlib.sha256(text.encode()).hexdigest()[:10]
        seen[key] = seen.get(key, 0) + 1
        rid = "%s:%s" % (sha, key) + ("~%d" % seen[key] if seen[key] > 1 else "")
        strength = row.get("strength")
        if not strength and row.get("class"):
            strength = "class %s" % row["class"]
        page = row.get("page") if isinstance(row.get("page"), int) else None
        fields = {
            "id": rid,
            "page": page,
            "number": str(number) if number else None,
            "section": row.get("section"),
            "strength": strength,
            # the evidence's own grade: ESC's level, the certainty part of a graded marker
            # ("B" of KDIGO's "1B", "LoE 2" of EASL's), which the graded family calls `certainty`
            "level": row.get("level") or row.get("certainty"),
            "family": family,
            "source": row.get("source") or "rule",
            "confirmed": 1 if row.get("confirmed") else 0,
        }
        for k in ROW_DISPUTE:  # issue #344: two readings that disagree, and the other's wording
            if row.get(k):
                fields[k] = list(row[k]) if k == "disputed" else str(row[k])
        locator = " · ".join(
            x
            for x in (
                "p. %s" % page if page else "",
                fields["section"] or "",
                key if number else "",
            )
            if x
        )
        out.append([doc_index, locator, text, fields])
    return out


def document_rows(path, name, tag, module):
    """(family, rows, failure) of one PDF by the parsers of `module` (evidence_rows): the first
    family of `row_families` that gives rows, or None and no rows. A parser that fails is
    passed over (`failure` says which and why), so that a document's passages never depend on
    it."""
    if module is None or not name.lower().endswith(".pdf"):
        return None, [], None
    families = row_families(
        module.PARSERS,
        name,
        tag,
        getattr(module, "FAMILY_FILES", {}),
        getattr(module, "FALLBACK", ()),
    )
    failed = None
    for family in families:
        try:
            found = module.PARSERS[family](path)
        except Exception as e:  # noqa: BLE001 - a parser's fault costs its rows, not the build
            failed = "%s: %s" % (family, (str(e) or type(e).__name__)[:120])
            continue
        if found:
            return family, found, None
    return None, [], failed


def with_ai(module, folder, rel, rows, family=None):
    """(rows, report) of a document's rule rows merged with the model's rows kept for it in the
    library folder (evidence_rows.ai_file, issue #268); report None when there are none, or
    when `module` has no merge (an evidence_rows.py from before #268)."""
    if module is None or not hasattr(module, "with_ai"):
        return rows, None
    try:
        if family in getattr(module, "SECOND_FAMILIES", ()):  # issue #344: merged, not held
            return module.with_ai(rows, module.ai_file(folder, rel), family)
        return module.with_ai(rows, module.ai_file(folder, rel))
    except (OSError, ValueError, KeyError, TypeError):
        return rows, None


def read_kept(module, folder, name, key):
    """({row id: record}, problems) of a model's answers kept as `_rows/<name>` in the library
    folder (issue #324), none when `module` cannot read them."""
    if module is None or not hasattr(module, "read_answers"):
        return {}, []
    try:
        return module.read_answers(os.path.join(folder, AI_FOLDER, name), key)
    except (OSError, ValueError):
        return {}, ["the file could not be read"]


def read_settled(module, folder):
    """({row id: answer}, problems) of the disputed rows settled on their page, kept as
    `_rows/_settled.jsonl` in the library folder (issue #358), none when `module` cannot read
    them."""
    if module is None or not hasattr(module, "read_settled"):
        return {}, []
    try:
        return module.read_settled(os.path.join(folder, AI_FOLDER, SETTLED_FILE))
    except (OSError, ValueError):
        return {}, ["the file could not be read"]


def settle(module, parsed, lines, family, answers, sha):
    """(parsed, lines, report) of a document's rows (`parsed` as the parsers and merges gave
    them, `lines` as `row_lines` made them, in order) with the answers settled on the page for
    the document whose hash is `sha` applied (`evidence_rows.apply_settled`): a row left out
    leaves both lists, a settled row's line takes its wording, grade and status; the other
    reading's grade comes from `parsed`. report None where no answer is the document's."""
    mine = {k: v for k, v in answers.items() if k.split(":", 1)[0] == sha}
    if not mine or not hasattr(module, "apply_settled"):
        return parsed, lines, None
    kept = [r for r in parsed if " ".join(str(r.get("text") or "").split())]
    rows, by_id = [], {}
    for r, line in zip(kept, lines):
        one = dict(line[3], text=line[2])
        for k in ("second_strength", "second_level"):
            if k in r:
                one[k] = r[k]
        rows.append(one)
        by_id[line[3]["id"]] = (r, line)
    out, report = module.apply_settled(rows, mine, family)
    parsed, lines = [], []
    for row in out:
        r, line = by_id[row["id"]]
        text = row.pop("text")
        parsed.append(r)
        lines.append([line[0], line[1], text, row])
    return parsed, lines, {k: v for k, v in report.items() if v}


def abbreviations(module, path, parsed, lines, answers):
    """Issue #324, for one document's rows: its table's sub-heading as `context` and its
    abbreviations written out (`expanded`, `abbr`, `unexplained`), set in the row's dict of
    each of `lines` (the lines `row_lines` made of `parsed`, in order). Returns (sources'
    entries [(page, source, short, long)], counts {legends, list, text}, abbreviation report,
    context report); a failure raises, and costs these fields only."""
    kept = [r for r in parsed if " ".join(str(r.get("text") or "").split())]
    rows = []
    for r, line in zip(kept, lines):
        one = {"id": line[3]["id"], "page": line[3]["page"], "text": line[2]}
        for k in ("heading", "context"):
            if k in r:
                one[k] = r[k]
        rows.append(one)
    rows, context = module.apply_context(rows, answers["context"])
    sources = module.abbreviation_sources(path)
    rows, report = module.expand(rows, sources, answers["abbr"])
    for line, row in zip(lines, rows):
        for k in ROW_EXTRA:
            if row.get(k):
                line[3][k] = row[k]
    entries = module.source_entries(sources)
    counts = {
        "legends": sum(1 for _, s, _, _ in entries if s == "legend"),
        "list": sum(1 for _, s, _, _ in entries if s == "list"),
        "text": sum(1 for _, s, _, _ in entries if s == "text"),
    }
    return entries, counts, report, context


# ---------------------------------------------------------------- writing


def pack(header, rows):
    """The index file's bytes: the same header and rows give the same bytes."""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as z:
        for obj in [header] + rows:
            z.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            z.write(b"\n")
    return buf.getvalue()


DB_VERSION = 4  # 2: the `rows` table beside the passages (issue #266); 3: ROW_EXTRA (#324);
# 4: ROW_DISPUTE (#344)
FOLD_VERSION = 1  # the engine folds a claim's keywords the same way (cme_engine/evidence.py)


def fold_text(text):
    """Text as the database's full-text index holds it: lower case, hyphens and slashes as
    spaces, British and American spelling alike. The engine folds keywords by the same rule
    (`FOLD_VERSION` says which), so that either spelling finds the other."""
    t = re.sub(r"[-‐‑–—/]", " ", str(text or "").casefold())
    t = t.replace("sulph", "sulf")
    t = re.sub(r"ae|oe", "e", t)
    t = re.sub(r"is(?=[aei])", "iz", t)
    t = re.sub(r"our\b", "or", t)
    return re.sub(r"re\b", "er", t)


def has_fts5():
    try:
        db = sqlite3.connect(":memory:")
        db.execute("create virtual table t using fts5(x)")
        db.close()
        return True
    except sqlite3.Error:
        return False


def write_db(path, header, rows, abbreviations=()):
    """The index as a SQLite database with a full-text index (FTS5) over the folded text: what
    the engine asks first, a lookup in a millisecond with the rarer keyword counting for more.
    Tables: `meta` (key, value), `documents` (id, json), `passages` (id, doc, locator, text) and
    `passages_fts` (the folded text, by the passage's id); `rows` (ROW_COLUMNS: a guideline's
    recommendations, issue #266) and `rows_fts` (the folded text, by the row's rowid; `text`
    alone); `abbreviations` (doc, page, source, short, long: each legend, list and definition
    at first use the build read, issue #324). `rows` are the index's lines of passages and of
    rows as `pack` writes them."""
    lines, recs = split_lines(rows)
    # built in a temporary folder and copied into place: a synced or mounted folder may not
    # let SQLite delete its journal there
    scratch = tempfile.mkdtemp(prefix="evidence-db-")
    built = os.path.join(scratch, "library.db")
    db = sqlite3.connect(built)
    try:
        db.executescript(
            "create table meta(key text primary key, value text);"
            "create table documents(id integer primary key, json text);"
            "create table passages(id integer primary key, doc integer, locator text, text text);"
            "create virtual table passages_fts using fts5(folded, content='', "
            "tokenize='porter unicode61');"
            "create table rows(%s);"
            "create virtual table rows_fts using fts5(folded, content='', "
            "tokenize='porter unicode61');"
            "create table abbreviations(doc integer, page integer, source text, short text, "
            "long text);" % ", ".join(ROW_COLUMNS)
        )
        meta = {
            "kind": "evidence_db",
            "v": DB_VERSION,
            "fold": FOLD_VERSION,
            "built": header["built"],
            "source": header["source"],
            "passages": len(lines),
            "rows": len(recs),
        }
        db.executemany("insert into meta values(?, ?)", [(k, str(v)) for k, v in meta.items()])
        db.executemany(
            "insert into documents values(?, ?)",
            [(n, json.dumps(d, ensure_ascii=False)) for n, d in enumerate(header["documents"])],
        )
        db.executemany(
            "insert into passages values(?, ?, ?, ?)",
            [(n + 1, r[0], r[1], r[2]) for n, r in enumerate(lines)],
        )
        db.executemany(
            "insert into passages_fts(rowid, folded) values(?, ?)",
            [(n + 1, fold_text(r[2])) for n, r in enumerate(lines)],
        )
        db.execute("insert into passages_fts(passages_fts) values('optimize')")
        db.executemany(
            "insert into rows(rowid, %s) values(?, %s)"
            % (", ".join(c.split()[0] for c in ROW_COLUMNS), ", ".join("?" * len(ROW_COLUMNS))),
            [(n + 1,) + row_record(r) for n, r in enumerate(recs)],
        )
        db.executemany(
            "insert into rows_fts(rowid, folded) values(?, ?)",
            [(n + 1, fold_text(r[2])) for n, r in enumerate(recs)],
        )
        db.executemany("insert into abbreviations values(?, ?, ?, ?, ?)", list(abbreviations))
        db.commit()
        db.execute("vacuum")
    finally:
        db.close()
    try:
        shutil.copyfile(built, path)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return os.path.getsize(path)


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


# ---------------------------------------------------------------- topic cards (issue #271)
#
# A topic card is, for one decision point of the blueprint and one guideline tag it cites, the
# few rows of that guideline that govern it, found ahead by the full-text rank of the point's
# words, so that a round does not search. Cards hold the rows' text: like the index, they stay
# where the index is (`cards.jsonl` beside it) and never enter the repository.

CARDS_VERSION = 1
CARDS_FILE = "cards.jsonl"
CARD_ROWS = 3  # rows a card keeps at most
CARD_SHARE = 0.6  # a row is kept when its rank is at least this share of the card's best
CARD_SECTION = 0.5  # what a word counts for when only the row's section heading holds it
CARD_CANDIDATES = 8  # rows a pair is matched to for the card pass (docs/card-pass.md)
CARD_WIDEN = 10  # rows a pair's candidates grow by when its answer found none or part (#364)
BLUEPRINT_FILE = "blueprint.json"
# the default blueprint in a copy of the repository, when no blueprint.json is beside this file
REPO_BLUEPRINT = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "templates", BLUEPRINT_FILE
)
POINT_TAGS_RE = re.compile(r"\[([^\[\]]+)\][ \t]*$")  # as the engine's TAG_BRACKET_RE
# words of a decision point that say nothing of its subject: the question's frame
CARD_STOP = frozenset(
    """a about after against all also an and another any are as at be been before being
    between both but by call calls can choice choosing could do does done during
    each every first for from further has have how if in into is it its less may might more
    most must need needs no nor not of often on once only or other own part per place
    reason role same second should some such than that the them then these this those time
    to under up upon versus via vs what when where whether which while who whom why will
    with within without would""".split()  # noqa: SIM905 - a word list reads best as text
)


def blueprint_path(given=None):
    """The blueprint the cards are made for: `given`; else blueprint.json beside this file;
    else the default blueprint of the repository this file is in; None when there is none."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (given, os.path.join(here, BLUEPRINT_FILE), os.path.join(here, REPO_BLUEPRINT)):
        if path and os.path.isfile(path):
            return path
    return None


def blueprint_points(blueprint):
    """[(subtopic, n, point, tags)] of a blueprint in its JSON form ({domain: {"subtopics":
    {topic: {subtopic: {"label", "points"}}}}}), in its order; a sub-topic marked retired is
    left out, and so is a point that cites no guideline."""
    out = []
    for domain in blueprint.values():
        if not isinstance(domain, dict):
            continue
        for topic in (domain.get("subtopics") or {}).values():
            for sid, sub in (topic or {}).items():
                if not isinstance(sub, dict) or re.search(
                    r"\(\s*retired\b", sub.get("label") or "", re.I
                ):
                    continue
                for n, point in enumerate(sub.get("points") or [], 1):
                    m = POINT_TAGS_RE.search(point or "")
                    tags = [t.strip() for t in m.group(1).split(";") if t.strip()] if m else []
                    if tags:
                        out.append((sid, n, point, tags))
    return out


def point_words(point):
    """The words a decision point is matched by, {word folded as the index folds its text: the
    word as the point writes it}: its own, without the tag it cites and the words of the
    question's frame (CARD_STOP), each once."""
    out = {}
    for raw in re.findall(r"\w+", POINT_TAGS_RE.sub("", point or "")):
        low = raw.casefold()
        if low in CARD_STOP or low.isdigit() or (len(low) < 3 and not raw.isupper()):
            continue
        out.setdefault(fold_text(low), low)
    return out


def tag_key(tag):
    """A guideline tag as the engine compares it (evidence.py's `_tag_key`)."""
    return " ".join(re.sub(r"[^\w]+", " ", str(tag or "").casefold()).split())


def _sections_holding(db, within, words):
    """{word: rowids whose section heading holds it}, by an FTS5 table of the guideline's
    headings made for the purpose, read as the rows' text is (folded, porter)."""
    sections = {}
    for rowid, section in db.execute("select rowid, section from rows where " + within):
        if section:
            sections.setdefault(section, []).append(rowid)
    out = {w: set() for w in words}
    if not sections:
        return out
    mem = sqlite3.connect(":memory:")
    try:
        mem.execute("create virtual table s using fts5(folded, tokenize='porter unicode61')")
        heads = list(sections)
        mem.executemany(
            "insert into s(rowid, folded) values(?, ?)",
            [(n + 1, fold_text(h)) for n, h in enumerate(heads)],
        )
        for w in words:
            for (n,) in mem.execute("select rowid from s where s match ?", ('"%s"' % w,)):
                out[w].update(sections[heads[n - 1]])
    finally:
        mem.close()
    return out


def card_rows(db, documents, words, top=CARD_ROWS, share=CARD_SHARE):
    """The rows of `documents` (their ids in the database) that govern a point with these
    words, [(rowid, rank, words held)] best first. A row holds a word when its text does, or
    (counting CARD_SECTION as much) its section's heading ("Recommendations for antithrombotic
    therapy in …"). A word weighs by how rare it is among the guideline's own rows (bm25's idf
    over them): the guideline's subject ("endocarditis" in the endocarditis guideline), in
    half its rows or more, weighs nothing. A row counts when it holds at least two words that
    weigh (the one, when only one does); its rank is the weight of the words it holds, the
    full-text index's bm25 breaking a tie; a row is kept when its rank is at least `share` of
    the best (0: every row that counts, the candidates of the card pass), up to `top`."""
    if not words or not documents:
        return []
    within = "rowid in (select rowid from rows where doc in (%s))" % ", ".join(
        str(int(d)) for d in documents
    )
    (total,) = db.execute("select count(*) from rows where " + within).fetchone()
    headed = _sections_holding(db, within, words)
    held, weight = {}, {}
    for w in words:
        texts = {
            r
            for (r,) in db.execute(
                "select rowid from rows_fts where rows_fts match ? and " + within, ('"%s"' % w,)
            )
        }
        either = texts | headed[w]
        weight[w] = max(0.0, math.log((total - len(either) + 0.5) / (len(either) + 0.5)))
        if weight[w] > 0:
            for r in either:
                held.setdefault(r, []).append((w, 1.0 if r in texts else CARD_SECTION))
    need = min(2, sum(1 for w in words if weight[w] > 0))
    if not need:
        return []
    tie = dict(
        db.execute(
            "select rowid, bm25(rows_fts) from rows_fts where rows_fts match ? and " + within,
            (" OR ".join('"%s"' % w for w in words if weight[w] > 0),),
        ).fetchall()
    )
    found = sorted(
        (
            (round(sum(weight[w] * share for w, share in got), 3), -tie.get(r, 0.0), r, got)
            for r, got in held.items()
            if len(got) >= need
        ),
        key=lambda x: (-x[0], -x[1], x[2]),
    )
    if not found:
        return []
    best = found[0][0]
    return [(r, rank, [w for w, _ in got]) for rank, _, r, got in found if rank >= share * best][
        :top
    ]


def _card_fields(db, within):
    """[(rowid, body, head)] of the rows `within` selects, folded as the index folds its text:
    `body` the row's text with its `expanded` wording (issue #324), `head` its `context` (a
    table's sub-heading) with its section's heading; a database built before #324 has text and
    section only."""
    have = {r[1] for r in db.execute("pragma table_info(rows)")}
    cols = ["text"] + [c for c in ("expanded",) if c in have]
    heads = [c for c in ("context",) if c in have] + ["section"]
    out = []
    for got in db.execute(
        "select rowid, %s from rows where %s" % (", ".join(cols + heads), within)
    ):
        body = " ".join(x or "" for x in got[1 : 1 + len(cols)])
        head = " ".join(x or "" for x in got[1 + len(cols) :])
        out.append((got[0], fold_text(body), fold_text(head)))
    return out


def card_candidates(db, documents, words, top=CARD_CANDIDATES):
    """The candidate rows of the card pass for a point with these words (issue #339),
    [(rowid, rank, words held)] best first, up to `top`. As in `card_rows` a word weighs by how
    rare it is among the guideline's rows (its subject weighs nothing), but more of each row is
    read: a word counts in full when the row's text or its `expanded` wording (its
    abbreviations written out) holds it, CARD_SECTION when only its `context` (the table's
    sub-heading) or its section's heading does. The rows holding two of the point's words
    that weigh come first, by rank (the weight of the words held), then bm25; the rows holding
    one fill the pool after them, when fewer than `top` hold two (in #310's pass a governing
    row often held one word of its point: the other was a synonym, or the point's frame)."""
    if not words or not documents:
        return []
    rows = _card_fields(db, "doc in (%s)" % ", ".join(str(int(d)) for d in documents))
    if not rows:
        return []
    mem = sqlite3.connect(":memory:")
    try:
        mem.execute("create virtual table s using fts5(body, head, tokenize='porter unicode61')")
        mem.executemany("insert into s(rowid, body, head) values(?, ?, ?)", rows)

        def holding(w, column):
            query = '%s : "%s"' % (column, w)
            return {r for (r,) in mem.execute("select rowid from s where s match ?", (query,))}

        held, weight = {}, {}
        for w in words:
            body, head = holding(w, "body"), holding(w, "head")
            either = body | head
            weight[w] = max(0.0, math.log((len(rows) - len(either) + 0.5) / (len(either) + 0.5)))
            if weight[w] > 0:
                for r in either:
                    held.setdefault(r, []).append((w, 1.0 if r in body else CARD_SECTION))
        weighing = [w for w in words if weight[w] > 0]
        if not weighing:
            return []
        tie = dict(
            mem.execute(
                "select rowid, bm25(s) from s where s match ?",
                (" OR ".join('"%s"' % w for w in weighing),),
            ).fetchall()
        )
    finally:
        mem.close()
    need = min(2, len(weighing))
    found = sorted(
        (
            (min(len(got), need), round(sum(weight[w] * share for w, share in got), 3))
            + (-tie.get(r, 0.0), r, got)
            for r, got in held.items()
        ),
        key=lambda x: (-x[0], -x[1], -x[2], x[3]),
    )
    return [(r, rank, [w for w, _ in got]) for _, rank, _, r, got in found[:top]]


def build_cards(db_path, blueprint, today, top=CARD_ROWS, candidates=0, answers=None, todo=False):
    """(lines, report) of the topic cards for a blueprint from a library's database: a header
    line, then one card per decision point and tag whose guideline has rows that hold the
    point's words: {"subtopic", "point" (its place in the sub-topic, from 1), "decision" (the
    point's text), "tag", "rows": [{"row", "page", "number", "section", "strength", "level",
    "read_by", "confirmed", "rank", "matched", "text", and where set "context", "expanded",
    "unexplained" (issue #324)}]}. `report` counts the points, the pairs of point and
    tag, and why a pair got no card: its guideline is not in the library (`no_document`, with
    the tags most cited), has no rows (`no_rows`), or no row holds the point's words
    (`no_match`).

    With `candidates` (issue #310) each pair is matched to that many rows, the candidates of the
    card pass (`docs/card-pass.md`; `card_candidates`, issue #339), and its card is what the model's answer kept of them
    (`answers`, `read_card_answers`; `settle_pair`, `choose_card`): the rows an earlier answer
    for the pair kept join its candidates (issue #339), so that asking it again can keep them;
    a pair without a current answer keeps the card its latest earlier answer made
    (`awaiting`), or else the rows the rank alone keeps, as without the pass. A pair whose
    answer found none or part has its candidates widened and is asked again (`widened`,
    issue #364). `report["pass"]` counts them. With `answers` None the cards are the candidates themselves,
    each with its `key`; with `todo`, those of the pairs without a current answer, each with
    the candidates to ask and their `key` (`card-todo`)."""
    db = sqlite3.connect(db_path)
    try:
        by_tag = {}
        for n, data in db.execute("select id, json from documents order by id"):
            doc = json.loads(data)
            for t in [doc.get("tag")] + list(doc.get("also") or []):
                if t:
                    by_tag.setdefault(tag_key(t), []).append(n)
        with_rows = {d for (d,) in db.execute("select distinct doc from rows")}
        columns = {r[1] for r in db.execute("pragma table_info(rows)")}
        extra = [
            c
            for c in ("context", "expanded", "unexplained", "disputed", "second_text")
            if c in columns
        ]
        cards, points, missing = [], set(), {}
        report = {"pairs": 0, "cards": 0, "no_document": 0, "no_rows": 0, "no_match": 0}
        told = dict.fromkeys(CARD_PASS_COUNTS, 0) if candidates and answers is not None else None
        by_pair = answers_by_pair(answers) if candidates and answers else {}

        def card_lines(found, words):
            """The rows of a card as cards.jsonl writes them (`words` as `point_words`)."""
            rows = []
            for rowid, rank, matched in found:
                got = db.execute(
                    "select id, page, number, section, text, strength, level, source, "
                    "confirmed%s from rows where rowid = ?" % "".join(", " + c for c in extra),
                    (rowid,),
                ).fetchone()
                rid, page, number, section, text, strength, level, source, done = got[:9]
                more = dict(zip(extra, got[9:]))
                rows.append(
                    {
                        "row": rid,
                        "page": page,
                        "number": number,
                        "section": section,
                        "strength": strength,
                        "level": level,
                        "read_by": source,
                        "confirmed": bool(done),
                        "rank": rank,
                        "matched": [words[w] for w in matched],
                        "text": text,
                    }
                )
                # issue #324: the table's sub-heading, the wording with its abbreviations
                # written out, those left unexplained (a list), where the build wrote them
                if more.get("context"):
                    rows[-1]["context"] = more["context"]
                if more.get("expanded"):
                    rows[-1]["expanded"] = more["expanded"]
                if more.get("unexplained"):
                    rows[-1]["unexplained"] = more["unexplained"].split("; ")
                # issue #344: two readings disagree on it, and the other's wording
                if more.get("disputed"):
                    rows[-1]["disputed"] = more["disputed"].split("; ")
                if more.get("second_text"):
                    rows[-1]["second_text"] = more["second_text"]
            return rows

        listed = blueprint_points(blueprint)
        # issue #364: the points of a sub-topic that cite a guideline, and the candidates each
        # is offered (made when a neighbour's answer wants them), for widening
        neighbours, offered = {}, {}
        for sid, n, point, tags in listed:
            for tag in tags:
                neighbours.setdefault((sid, tag_key(tag)), []).append((n, point))

        def offered_to(sid, n, point, tag, documents):
            if (sid, n, tag) not in offered:
                offered[(sid, n, tag)] = card_candidates(
                    db, documents, point_words(point), candidates
                )
            return offered[(sid, n, tag)]

        def beside(rows, answer, documents, ranked):
            """The rows that stand beside the ones an answer kept (where it kept none, beside
            its candidates): under the same section heading (a recommendation table's other
            rows are often the part the answer missed), or for a row without one on its page or
            the next or the one before. The rows of the heading that holds most of them come
            first, and within it those nearest to one of them in the guideline's order."""
            ids = [k["row"] for k in answer["keep"]] or [r["row"] for r in rows]
            within = ", ".join(str(int(d)) for d in documents)
            have = {r["row"] for r in rows}
            groups, near = {}, {}
            for rid in ids:
                got = db.execute(
                    "select rowid, doc, section, page from rows where id = ? and doc in (%s)"
                    % within,
                    (rid,),
                ).fetchone()
                if got is None:
                    continue
                at, doc, section, page = got
                group = (doc, section) if section else (doc, None, page)
                groups[group] = groups.get(group, 0) + 1
                if section:
                    found = db.execute(
                        "select rowid, id from rows where doc = ? and section = ?", (doc, section)
                    )
                else:
                    found = db.execute(
                        "select rowid, id from rows where doc = ? and page between ? and ?",
                        (doc, (page or 0) - 1, (page or 0) + 1),
                    )
                for r, other in found:
                    if other not in have:
                        far = near.get(r, (None, abs(r - at)))[1]
                        near[r] = (group, min(far, abs(r - at)))
            order = sorted(near, key=lambda r: (-groups[near[r][0]], near[r][1], r))
            return [ranked.get(r, (r, 0.0, [])) for r in order]

        def widened(rows, answer, sid, n, point, tag, documents, found, every, words, seed=None):
            """(rows, key) of a pair's candidates `rows` widened (issue #364) after `answer`
            found none or part, or None when nothing is left to add: up to CARD_WIDEN rows not
            already among them, taken in turn from the candidates offered to the other points
            of its sub-topic that cite the same guideline (each one's best first, the nearest
            point first), from the rows beside the ones the answer kept (`beside`), and from
            the rest of the point's own match over the whole guideline (`every` after the
            first `found`). With `seed`, a later answer for the pair (one to wider candidates
            that have changed since), the rows it kept that are still in the guideline and not
            among them join after them, so that asking again can keep them (as #339's)."""
            own = list(every[len(found) :])
            ranked = {x[0]: x for x in every}
            near = []
            for m, other in neighbours.get((sid, tag_key(tag)), []):
                if m != n:
                    near += [
                        (i, abs(m - n), m, ranked.get(x[0], (x[0], 0.0, [])))
                        for i, x in enumerate(offered_to(sid, m, other, tag_key(tag), documents))
                    ]
            # each neighbour's best candidates first, then its next ones; the nearest point first
            near = [x[-1] for x in sorted(near, key=lambda x: x[:3])]
            mates = beside(rows, answer, documents, ranked)
            have, seen, more = {r["row"] for r in rows}, set(), []
            for turn in itertools.zip_longest(near, mates, own):
                for x in turn:
                    if x is None or x[0] in seen:
                        continue
                    seen.add(x[0])
                    line = card_lines([x], words)[0]
                    if line["row"] not in have:
                        more.append(line)
                if len(more) >= CARD_WIDEN:
                    break
            if not more:
                return None
            rows = list(rows) + more[:CARD_WIDEN]
            want = [k["row"] for k in (seed or {}).get("keep", ())]
            want = [i for i in want if i not in {r["row"] for r in rows}]
            if want:
                got = dict(
                    db.execute(
                        "select id, rowid from rows where doc in (%s) and id in (%s)"
                        % (", ".join(str(int(d)) for d in documents), ", ".join("?" * len(want))),
                        want,
                    ).fetchall()
                )
                extra = [ranked.get(got[i], (got[i], 0.0, [])) for i in want if i in got]
                rows += card_lines(extra, words)
            return rows, card_key(point, tag, rows)

        for sid, n, point, tags in listed:
            for tag in tags:
                report["pairs"] += 1
                documents = by_tag.get(tag_key(tag))
                if not documents:
                    report["no_document"] += 1
                    missing[tag] = missing.get(tag, 0) + 1
                    continue
                documents = [d for d in documents if d in with_rows]
                if not documents:
                    report["no_rows"] += 1
                    continue
                words = point_words(point)
                if candidates:  # the wider match of the pass's candidates (#339): it chooses
                    every = card_candidates(db, documents, words, None)
                    found = every[:candidates]
                else:
                    found = card_rows(db, documents, list(words), top)
                if not found:
                    report["no_match"] += 1
                    continue
                rows = card_lines(found, words)
                card = {"subtopic": sid, "point": n, "decision": point, "tag": tag, "rows": rows}
                if candidates:
                    card["key"] = card_key(point, tag, rows)
                    if answers is not None:
                        base = (rows, card["key"])
                        settled = settle_pair(
                            base,
                            answers,
                            by_pair.get((sid, n, tag_key(tag)), []),
                            lambda seed, b=base, f=found, e=every, d=documents, w=words, p=point, t=tag: (
                                joined_candidates(db, b, f, e, d, w, p, t, seed, card_lines)
                            ),
                            lambda d=documents, w=words, p=point, t=tag: first_pass(
                                card_lines(card_rows(db, d, list(w), max(top, candidates), 0), w),
                                p,
                                t,
                            ),
                            lambda rows, a, seed=None, at=(sid, n, point, tag, documents, found, every, words): (
                                widened(rows, a, *at, seed=seed)
                            ),
                        )
                        if settled[4]:
                            told[settled[4]] += 1
                        if todo:
                            if settled[0] is None:
                                cards.append(dict(card, rows=settled[2], key=settled[3]))
                            continue
                        faulty = answers.get(card.pop("key")) is not None
                        card = choose_card(  # unanswered: the earlier answer's, or the rank's
                            card,
                            settled,
                            top,
                            told,
                            faulty,
                            lambda d=documents, w=words: card_lines(
                                card_rows(db, d, list(w), top), w
                            ),
                        )
                        if card is None:
                            continue
                report["cards"] += 1
                points.add((sid, n))
                cards.append(card)
    finally:
        db.close()
    if told is not None:
        report["pass"] = told
    report["points"] = len({(sid, n) for sid, n, _, _ in listed})
    report["points_with_card"] = len(points)
    report["rows"] = sum(len(c["rows"]) for c in cards)
    report["missing_tags"] = dict(sorted(missing.items(), key=lambda x: (-x[1], x[0]))[:40])
    header = {"v": CARDS_VERSION, "kind": "topic_cards", "built": today}
    return [header] + cards, report


# The card pass (issue #310, `docs/card-pass.md`): a rank by words finds candidates, not
# answers (in #271's sample half the rows did not govern their point), so a model reads each
# point with its candidates and keeps only the rows that govern it, each with a one-line
# paraphrase, or none. Its answers are kept in the library folder (`_rows/_cards.ai.jsonl`,
# never in this repository), one line a pair, keyed by `card_key`: a pair whose point, tag or
# candidates changed is asked again.

CARD_ANSWERS = "_cards.ai.jsonl"  # in AI_FOLDER; no library file can be named so ("_" first)
CARD_PARAPHRASE_WORDS = 40  # a paraphrase of more words is not one line
CARD_PASS_COUNTS = (
    "kept",
    "rows_kept",
    "pruned",
    "emptied",
    "carried",
    "waiting",
    "faulty",
    "widened",  # issue #364: the answer standing is the one to the widened candidates
    "reopened",  # issue #364: asked again with candidates widened after none or part was found
)


def _wording_hash(text):
    """The hash of a row's wording (spaces folded) as `card_key` and `row_sha` read it."""
    return hashlib.sha256(" ".join(str(text).split()).encode()).hexdigest()


def row_sha(text):
    """12 hex that name a candidate row's wording in the card pass (`card-todo`), which an
    answer copies beside each row it keeps (issue #339): a carried card (`choose_card`) holds a
    kept row of an answer that names its pair only while its wording is still the one the
    paraphrase was written from. Unlike the tester export's `text_sha` it reads every sign
    (a "<" read again as ">" changes it)."""
    return _wording_hash(text)[:12]


def card_key(point, tag, rows):
    """16 hex that name a pair of the card pass: the point's text (without the tags it cites,
    case and spaces folded), the tag (as `tag_key`) and the candidate rows (their ids and the
    hash of their wording, in any order). A change to any of them asks the pair again."""
    body = " ".join(POINT_TAGS_RE.sub("", point or "").casefold().split())
    rows = sorted("%s %s" % (r["row"], _wording_hash(r["text"])) for r in rows)
    told = "\n".join([body, tag_key(tag)] + rows)
    return hashlib.sha256(told.encode("utf-8")).hexdigest()[:16]


def read_card_answers(path):
    """({key: answer}, problems) of the card pass's answers kept in `path` (a missing file:
    none): JSON lines {"key", "subtopic", "point", "tag", "keep": [{"row", "row_sha",
    "paraphrase"}], "note"} (the first pass's lines without the pair and `row_sha`), `keep` in
    the model's order and empty when no candidate governs the point; a later line for a key
    wins. A line
    that is not a JSON object, has no key, or whose `keep` is not a list of distinct rows each
    with a paraphrase of one line (at most CARD_PARAPHRASE_WORDS words) is a problem, and its
    pair is asked again."""
    if not path or not os.path.isfile(path):
        return {}, []
    got, problems = {}, []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("```"):
                continue
            try:
                x = json.loads(line)
            except ValueError:
                problems.append("line %d: not JSON" % n)
                continue
            if not isinstance(x, dict) or not x.get("key"):
                problems.append("line %d: no key" % n)
                continue
            keep = x.get("keep")
            why = None
            if not isinstance(keep, list):
                why = "keep is not a list"
            else:
                seen = set()
                for k in keep:
                    para = k.get("paraphrase") if isinstance(k, dict) else None
                    if not isinstance(k, dict) or not isinstance(k.get("row"), str):
                        why = "a kept row with no id"
                    elif not k["row"] or k["row"] in seen:
                        why = "a kept row with no id, or twice"
                    elif not isinstance(para, str) or not para.strip() or "\n" in para.strip():
                        why = "row %s: no paraphrase of one line" % k["row"]
                    elif len(para.split()) > CARD_PARAPHRASE_WORDS:
                        why = "row %s: paraphrase of more than %d words" % (
                            k["row"],
                            CARD_PARAPHRASE_WORDS,
                        )
                    if why:
                        break
                    seen.add(k["row"])
            if why:
                problems.append("line %d: %s" % (n, why))
                continue
            got.pop(str(x["key"]), None)  # the latest line last: `answers_by_pair`'s order
            got[str(x["key"])] = x
    return got, problems


def answer_pair(answer):
    """(subtopic, point, tag as `tag_key`) of the pair an answer line names, from the fields
    it copies from `card-todo` (issue #339), or None for a line without them (the first pass's
    lines carry only their key)."""
    sid, n, tag = answer.get("subtopic"), answer.get("point"), answer.get("tag")
    if not isinstance(sid, str) or not isinstance(tag, str) or not tag_key(tag):
        return None
    if isinstance(n, bool) or not isinstance(n, int):
        return None
    return sid, n, tag_key(tag)


def answers_by_pair(answers):
    """{(subtopic, point, tag): [answers]} of the answers that name their pair (`answer_pair`),
    oldest line first."""
    out = {}
    for answer in answers.values():
        pair = answer_pair(answer)
        if pair:
            out.setdefault(pair, []).append(answer)
    return out


def card_answer_fits(answer, rows):
    """Whether a card pass's answer can stand for a pair with these candidate rows: it keeps
    only rows among them (an answer that names another row is `faulty`, and asked again)."""
    if answer is None:
        return False
    ids = {r["row"] for r in rows}
    return all(k["row"] in ids for k in answer["keep"])


def _answered_card(card, rows, answer):
    """The card an answer that fits `rows` makes: its kept rows in its order, each with its
    `paraphrase`, and `chosen_by` "model"; None when it kept none."""
    if not answer["keep"]:
        return None
    by_id = {r["row"]: r for r in rows}
    kept = [
        dict(by_id[k["row"]], paraphrase=" ".join(k["paraphrase"].split())) for k in answer["keep"]
    ]
    return dict(card, rows=kept, chosen_by="model")


def first_pass(rows, point, tag):
    """(rows, key) of a pair's candidates in #310's pass, by which its answer is found."""
    return rows, card_key(point, tag, rows)


def joined_candidates(db, base, found, every, documents, words, point, tag, seed, card_lines):
    """(rows, key) of a pair's candidates (`base`, the first `found` of all it ranks, `every`)
    with the rows an earlier answer (`seed`) kept joined (issue #339): those still among the
    guideline's rows and not already candidates, after them, as `every` ranks them, then in the
    answer's order those that hold none of the point's words. `base` when none is joined."""
    have = {r["row"] for r in base[0]}
    want = [k["row"] for k in seed["keep"] if k["row"] not in have]
    if not want:
        return base
    got = dict(
        db.execute(
            "select id, rowid from rows where doc in (%s) and id in (%s)"
            % (", ".join(str(int(d)) for d in documents), ", ".join("?" * len(want))),
            want,
        ).fetchall()
    )
    if not got:
        return base
    extra = set(got.values())
    more = [x for x in every[len(found) :] if x[0] in extra]
    ranked = {x[0] for x in more}
    more += [(got[i], 0.0, []) for i in want if i in got and got[i] not in ranked]
    rows = card_lines(list(found) + more, words)
    return rows, card_key(point, tag, rows)


# issue #364: an answer's note that says the governing row, or part of the answer, is not
# among the candidates (the brief's own examples: "probably elsewhere", "only the first")
CARD_WANTING_RE = re.compile(
    r"\bnot among\b|\bno (?:candidate|row)s?\b|\bno\b[^;.]*\bamong\b|\belsewhere\b|"
    r"\bnothing\b|\bneither\b|\bnone (?:names|gives|says)\b|\bnot in these rows\b|"
    r"\bfirst part\b|\bpart only\b|\bonly (?:the )?(?:first|one|part)\b|"
    r"\bonly\b[^;.]*\b(?:covered|part|here)\b|\bcovers?\b[^;.]*\bonly\b|"
    r"\b(?:next|other|another|neighbouring) point|\bmissing\b|\bnot (?:here|offered)\b|"
    r"\bnot (?:fully |all )?present\b",
    re.I,
)


def card_answer_wants(answer):
    """Whether a card pass's answer found no governing row, or says in its note that part of
    the answer is not among its candidates (`CARD_WANTING_RE`): its pair's candidates are
    widened and it is asked again (issue #364)."""
    return not answer["keep"] or bool(CARD_WANTING_RE.search(str(answer.get("note") or "")))


def settle_pair(base, answers, earlier, joined, previous=None, widen=None):
    """How the card pass stands for one pair (issue #339): (current, seed, rows, key). `base` is
    (rows, key) of the pair's own candidates; `earlier` the answers whose lines name the pair
    (`answers_by_pair`); `joined(answer)` the (rows, key) of the candidates with the rows that
    answer kept joined, those still in the guideline (a kept row stays a candidate, so a pair
    asked again can keep it); `previous()` the (rows, key) of its candidates in #310's pass (the
    rows `card_rows` ranks, every one that counts), by which an answer of the first pass, whose
    line names no pair, is found. `current` is the answer that stands for the candidates the
    pair has now (its own, or its own with an earlier answer's kept rows joined; the latest
    line where more than one does), with those candidates' (rows, key); else None, `seed` the
    latest earlier answer that still has a kept row in the guideline (or kept none), and (rows,
    key) the candidates to ask: the pair's own with the rows `seed` kept joined.

    With `widen(rows, answer, seed=None)` (issue #364), an answer that stands but found no
    governing row or only part (`card_answer_wants`) has its candidates widened (`widen` gives
    the (rows, key), or None when there is nothing to add): the answer to the wider candidates
    stands when there is one (or to them with the rows a later answer for the pair kept joined,
    `widen(..., seed)`, as `standing` does); else the pair is asked again with them, the latest
    later answer whose kept rows are still in the guideline the `seed` meanwhile (an answer to
    wider candidates that have changed since, as when a point beside it changed: its card
    stands and its rows join), or else the answer that wanted more. The fifth item says so:
    "widened", "reopened", or None."""
    order = {k: n for n, k in enumerate(answers)}

    def standing(seeds):
        best = None
        for seed in [None] + seeds:
            rows, key = base if seed is None else joined(seed)
            answer = answers.get(key)
            if card_answer_fits(answer, rows) and (best is None or order[key] > order[best[2]]):
                best = (answer, rows, key)
        return best

    seeds = [a for a in earlier if a["key"] != base[1]]  # one there that does not fit: faulty
    found = standing(seeds)
    if found is None and previous is not None:
        before = previous()
        first = answers.get(before[1]) if before and before[0] else None
        if card_answer_fits(first, before[0] if first else None) and first not in seeds:
            seeds.append(first)
            found = standing([first])
    if found is not None:
        wider = widen(found[1], found[0]) if widen and card_answer_wants(found[0]) else None
        if wider is not None:
            later = [a for a in seeds if order[a["key"]] > order[found[2]]]
            best, usable = None, []
            for seed in [None] + later:
                rows, key = wider if seed is None else widen(found[1], found[0], seed)
                answer = answers.get(key)
                if card_answer_fits(answer, rows) and (best is None or order[key] > order[best[2]]):
                    best = (answer, rows, key)
                ids = {r["row"] for r in rows}
                if seed is not None and (
                    not seed["keep"] or any(k["row"] in ids for k in seed["keep"])
                ):
                    usable.append((seed, rows, key))
            if best is not None:
                return best[0], None, best[1], best[2], "widened"
            if usable:
                seed, rows, key = max(usable, key=lambda x: order[x[0]["key"]])
                return None, seed, rows, key, "reopened"
            return None, found[0], wider[0], wider[1], "reopened"
        return found[0], None, found[1], found[2], None
    usable = []
    for seed in seeds:
        rows, _ = joined(seed)
        ids = {r["row"] for r in rows}
        if not seed["keep"] or any(k["row"] in ids for k in seed["keep"]):
            usable.append(seed)
    if not usable:
        return (None, None) + tuple(base) + (None,)
    seed = max(usable, key=lambda x: order[x["key"]])
    return (None, seed) + tuple(joined(seed)) + (None,)


def choose_card(card, settled, top, told, faulty=False, ranked=None):
    """The card a pair of the card pass gets (`build_cards`), or None, from how its pass stands
    (`settle_pair`): with a current answer, its kept rows in its order, each with its
    `paraphrase`, and `chosen_by` "model"; None when the answer kept none (`emptied`). Without
    one, the card the latest earlier answer made of the rows it kept that are still in the
    guideline (`carried`, marked `awaiting` until the pair is asked again; none where it kept
    none), from an answer that names its pair only the rows whose wording is still the one its
    `row_sha` names (the first pass's answers were found by their candidates' wording); where
    no kept row is left, as without it. Without either, or with an answer that keeps a row not among the candidates
    (`faulty`), the rows the rank alone keeps (`waiting`): `ranked()`, the card as without the
    pass (None when it has none), or else the best of the candidates. `told` counts."""
    current, seed, rows = settled[:3]
    if current is not None:
        made = _answered_card(card, rows, current)
        if made is None:
            told["emptied"] += 1
            return None
        told["kept"] += 1
        told["rows_kept"] += len(made["rows"])
        told["pruned"] += len(rows) - len(made["rows"])
        return made
    if seed is not None:
        held = {r["row"]: r for r in rows}
        # an answer that names its pair was found by the pair, not by the wording it was given:
        # a kept row read again since (its `row_sha` no longer the one copied) is left out, so
        # no paraphrase stands beside wording it was not written from
        named = answer_pair(seed) is not None
        keep = [
            k
            for k in seed["keep"]
            if k["row"] in held
            and (not named or k.get("row_sha") == row_sha(held[k["row"]]["text"]))
        ]
        if keep or not seed["keep"]:
            told["carried"] += 1
            made = _answered_card(card, rows, dict(seed, keep=keep))
            return dict(made, awaiting=True) if made else None
    told["faulty" if faulty else "waiting"] += 1
    if ranked is not None:
        got = ranked()
        return dict(card, rows=got) if got else None
    rows = card["rows"]
    best = rows[0]["rank"]
    return dict(card, rows=[r for r in rows if r["rank"] >= CARD_SHARE * best][:top])


def card_todo(db_path, blueprint, answers, candidates=CARD_CANDIDATES, tags=(), limit=None):
    """The pairs of the card pass that have no current answer (`docs/card-pass.md`), the pairs
    of a guideline together: [{"key", "subtopic", "point", "decision", "tag", "candidates":
    [{"row", "row_sha", "page", "section", "context", "strength", "level", "text"}]}] (a field only where
    the row has it; `text` is the row's `expanded` wording where the build wrote one, which
    holds the whole wording with the abbreviations written out beside it)."""
    lines, _ = build_cards(
        db_path, blueprint, "", candidates=candidates, answers=answers, todo=True
    )
    want = {tag_key(t) for t in tags or ()}
    out = []
    for card in lines[1:]:
        if want and tag_key(card["tag"]) not in want:
            continue
        rows = []
        for r in card["rows"]:
            one = {"row": r["row"], "row_sha": row_sha(r["text"]), "page": r["page"]}
            for k in ("section", "context", "strength", "level"):
                if r.get(k) not in (None, ""):
                    one[k] = r[k]
            # the wording with its abbreviations written out holds all of it: sent once
            one["text"] = r.get("expanded") or r["text"]
            rows.append(one)
        out.append(
            {
                "key": card["key"],
                "subtopic": card["subtopic"],
                "point": card["point"],
                "decision": " ".join(POINT_TAGS_RE.sub("", card["decision"]).split()),
                "tag": card["tag"],
                "candidates": rows,
            }
        )
    out.sort(key=lambda x: tag_key(x["tag"]))  # stable: the blueprint's order within a guideline
    return out[:limit] if limit else out


def write_cards(path, lines):
    """cards.jsonl: one JSON object a line; the same cards give the same bytes."""
    with open(path, "w", encoding="utf-8") as f:
        for obj in lines:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    return os.path.getsize(path)


def file_sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


# ---------------------------------------------------------------- a learner's own library


def library_files(folder, ignore=()):
    """The documents of a library folder, by path relative to it, in a fixed order. Not read:
    a file or folder whose name starts with a dot or an underscore (where the index itself may
    be kept), and a file whose name or path matches one of the `ignore` patterns
    (`library.json`'s "ignore": ["notes-*.md"])."""
    out = []
    for base, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")))
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(base, name), folder).replace(os.sep, "/")
            if not name.lower().endswith(READ) or name.startswith((".", "_")):
                continue
            if any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(rel, p) for p in ignore):
                continue
            out.append(rel)
    return sorted(out)


def library_fingerprint(folder):
    """What a library folder holds, as one short string: it changes when a document is added,
    taken away or replaced (by path, size and time of change), when `library.json` changes, and
    when this script writes its index or database in another form, or `evidence_rows.py`
    beside it changes."""
    told = hashlib.sha256()
    told.update(("%d %d %d\n" % (INDEX_VERSION, DB_VERSION, FOLD_VERSION)).encode())
    # the row parsers as they are now: a new family, or a parser that reads better, rebuilds
    rows_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ROWS_FILE)
    if os.path.isfile(rows_path):
        with open(rows_path, "rb") as f:
            told.update(hashlib.sha256(f.read()).hexdigest().encode() + b"\n")
    # a model's rows kept in the folder (issue #268): a new or changed one rebuilds
    kept = os.path.join(folder, AI_FOLDER)
    for base, dirs, files in os.walk(kept):
        dirs.sort()
        for name in sorted(files):
            # the paraphrases (evidence_export.py) build nothing; the settled rows do (#358)
            if not name.endswith(".ai.jsonl") and name != SETTLED_FILE:
                continue
            st = os.stat(os.path.join(base, name))
            rel = os.path.relpath(os.path.join(base, name), folder).replace(os.sep, "/")
            told.update(("%s\t%d\t%d\n" % (rel, st.st_size, int(st.st_mtime))).encode())
    names = [MANIFEST] if os.path.exists(os.path.join(folder, MANIFEST)) else []
    ignore = []
    if names:
        try:
            with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
                ignore = [str(p) for p in json.load(f).get("ignore") or []]
        except (OSError, ValueError):
            pass
    for rel in names + library_files(folder, ignore):
        st = os.stat(os.path.join(folder, rel))
        told.update(("%s\t%d\t%d\n" % (rel, st.st_size, int(st.st_mtime))).encode())
    return told.hexdigest()[:24]


def index_document(folder, rel, doc, n, module, held, run=subprocess.run, settled=None):
    """(doc, passages, rows, abbreviations) of one document of a library folder, the `n`th of
    the header: `doc` (its header entry, with its `sha`) with what its reading found, its
    passages as the index's lines, its rows' lines (`document_rows`, merged with a model's,
    `with_ai`, twins marked, the disputed rows `settled` on their page applied, issue #358,
    and with #324's fields when `held` holds the kept answers) and the database's
    `abbreviations` entries. What takes the build's time, one document at a time; `build_library`
    runs it for each document, in turn or several at once."""
    path = os.path.join(folder, rel)
    try:
        blocks = document_blocks(path, run, module)
        found = passages(blocks)
    except (OSError, ValueError) as e:
        doc["error"] = (str(e) or type(e).__name__)[:160]
        return doc, [], [], []
    doc["passages"] = len(found)
    pages = max([b[0] for b in blocks if b[0]] or [0])
    if pages:
        doc["pages"] = pages
    if not found:
        doc["error"] = "no text found (a scanned PDF has none: it needs text recognition first)"
    flag = looks_wrong(doc, found)
    if flag:
        doc["flag"] = flag
    texts = [[n, locator, text] for locator, text in found]
    family, parsed, failed = document_rows(path, os.path.basename(rel), doc["tag"], module)
    if failed:
        doc["rows_error"] = failed
    parsed, merged = with_ai(module, folder, rel, parsed, family)
    if merged:
        family = family or "ai"
        doc["rows_ai"] = {k: merged[k] for k in ("ai", "agree", "rule_only", "ai_only", "problems")}
        # issue #282: a generic answer held, arrows to check; issue #344: the second reading
        for k in ("held", "arrows", "ai_wording", "rule_only_out", "ai_repeats"):
            if merged.get(k):
                doc["rows_ai"][k] = merged[k]
        # where rule and model read a different class or level (the second reading: a
        # different grade or wording, by `kinds`): no wording, only the page
        doc["rows_ai"]["disagree"] = [
            {k: d[k] for k in ("page", "kinds", "rule", "ai") if k in d} for d in merged["disagree"]
        ]
    if parsed and hasattr(module, "mark_twins"):
        # issue #348: one recommendation printed twice, its copies different: both disputed
        parsed, twins = module.mark_twins(parsed, family)
        if twins:
            doc["rows_twins"] = twins
    if not parsed:
        return doc, texts, [], []
    lines = row_lines(n, doc["sha"], parsed, family)
    if settled:
        # issue #358: before the abbreviations, which are written for the settled wording
        parsed, lines, done = settle(module, parsed, lines, family, settled, doc["sha"])
        if done:
            doc["rows_settled"] = done
    doc["rows"], doc["rows_family"] = len(lines), family
    out = []
    if held is not None:
        try:
            entries, doc["abbrev"], done, context = abbreviations(module, path, parsed, lines, held)
        except Exception as e:  # noqa: BLE001 - a fault costs the new fields, not the rows
            doc["abbrev_error"] = (str(e) or type(e).__name__)[:160]
            for line in lines:
                for k in ROW_EXTRA:
                    line[3].pop(k, None)
        else:
            doc["rows_abbrev"] = {
                k: done[k] for k in ("rows_with", "rows_whole", "rows_unexplained", "uses", "todo")
            }
            doc["rows_abbrev"]["by_source"] = done["by_source"]
            doc["rows_abbrev"]["answers"] = done["answers"]
            if context["rows"] or context["differ"] or family in ("esc", "ai"):
                doc["rows_context"] = context
            out = [(n,) + tuple(e) for e in entries]
    return doc, texts, lines, out


_JOB = {}  # what every document of a build shares, for `_index_job` in a worker process


def _index_job(task):
    """`index_document` of one (rel, doc, n) in a worker process (`build_library`'s jobs)."""
    rel, doc, n = task
    return index_document(
        _JOB["folder"], rel, doc, n, _JOB["module"], _JOB["held"], settled=_JOB["settled"]
    )


def _forked_pool(jobs):
    """A pool of `jobs` worker processes made by fork (each starts with this process's modules
    and `_JOB`), or None where there is no fork or no worker could find `_index_job`."""
    import concurrent.futures
    import multiprocessing

    if "fork" not in multiprocessing.get_all_start_methods():
        return None
    # a worker is sent the job's function by its module's name: this file loaded under no name
    # (a test's importlib) reads in turn
    if getattr(sys.modules.get(_index_job.__module__), "_index_job", None) is not _index_job:
        return None
    return concurrent.futures.ProcessPoolExecutor(
        jobs, mp_context=multiprocessing.get_context("fork")
    )


def build_library(folder, today, run=subprocess.run, rows=False, abbreviations_out=None, jobs=1):
    """(header, lines) of the index of a library folder: its passages, then the rows of its
    guidelines (`document_rows`, by `rows`: the evidence_rows module, by default the one beside
    this file; None: no rows). A document that cannot be read is listed with its `error` and no
    passages; one that gave rows with `rows` (how many) and `rows_family`, and (issue #324)
    `abbrev` (how many legend, list and text entries were read), `rows_abbrev` and
    `rows_context` (counts, pages; no wording). `abbreviations_out`, a list, gets the database's
    `abbreviations` table: (doc, page, source, short, long). `jobs`: documents read at once,
    each in a process of its own (`index_document`); the index is the same as read in turn."""
    module = rows_module() if rows is False else rows
    abbrev = module is not None and all(
        hasattr(module, f) for f in ("abbreviation_sources", "expand", "apply_context")
    )
    answers = {
        "abbr": read_kept(module, folder, getattr(module, "ABBREV_FILE", ""), "abbr"),
        "context": read_kept(module, folder, getattr(module, "CONTEXT_FILE", ""), "context"),
    }
    held = {k: v[0] for k, v in answers.items()} if abbrev else None
    settled, settled_problems = read_settled(module, folder)
    listed, ignore = {}, []
    manifest = os.path.join(folder, MANIFEST)
    if os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as f:
            told = json.load(f)
        for d in told.get("documents") or []:
            if isinstance(d, dict) and d.get("file"):
                listed[str(d["file"]).replace(os.sep, "/")] = d
        ignore = [str(p) for p in told.get("ignore") or []]
    # the documents in their order, each file once (by its hash): what is to be read, and the
    # second copies of a file, put on the first's entry once it has been read
    documents, tasks, copies, by_sha = [], [], [], {}
    for rel in library_files(folder, ignore):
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
        try:
            with open(os.path.join(folder, rel), "rb") as f:
                doc["sha"] = hashlib.sha256(f.read()).hexdigest()[:16]
        except OSError as e:
            documents.append(doc)
            doc["error"] = (str(e) or type(e).__name__)[:160]
            continue
        first = by_sha.get(doc["sha"])
        if first is not None:  # one document under two tags: indexed once, found by either
            copies.append((first, doc["tag"], rel))
            continue
        by_sha[doc["sha"]] = len(documents)
        tasks.append((rel, doc, len(documents)))
        documents.append(doc)
    pool = None
    if jobs > 1 and len(tasks) > 1 and run is subprocess.run and rows is False:
        _JOB.update(folder=folder, module=module, held=held, settled=settled)
        pool = _forked_pool(min(jobs, len(tasks)))
    if pool is None:
        done = (index_document(folder, r, d, n, module, held, run, settled) for r, d, n in tasks)
    else:
        done = pool.map(_index_job, tasks)
    texts, recs = [], []
    try:
        for (_, _, n), (doc, found, lines, entries) in zip(tasks, done):
            documents[n] = doc
            texts += found
            recs += lines
            if abbreviations_out is not None:
                abbreviations_out += entries
    finally:
        if pool is not None:
            pool.shutdown()
            _JOB.clear()
    for n, tag, rel in copies:
        first = documents[n]
        if tag and tag != first["tag"]:
            first.setdefault("also", []).append(tag)
        first.setdefault("same_file", []).append(rel)
    for doc in documents:
        checked_mark(doc, listed.get(doc["file"], {}).get("checked"))
    header = header_of("personal", today, documents)
    if settled or settled_problems:
        shas = {d.get("sha") for d in documents}
        header["rows_settled"] = {
            "read": len(settled),
            "problems": settled_problems[:20],
            # answers for a file no longer in the folder (a new edition): stale
            "no_document": sorted(k for k in settled if k.split(":", 1)[0] not in shas),
        }
    if module is None:
        header["rows_note"] = "%s is not beside evidence_index.py: no rows" % ROWS_FILE
    elif not abbrev:
        header["rows_abbrev_note"] = "%s has no abbreviation_sources: nothing expanded" % ROWS_FILE
    else:
        header["rows_abbrev_answers"] = {
            k: {"read": len(v[0]), "problems": len(v[1])} for k, v in answers.items()
        }
    return header, texts + recs


SHORT_GUIDELINE = 8  # pages: a guideline tag on a PDF shorter than this is likely a summary
NOT_THE_GUIDELINE_RE = re.compile(
    r"\b(?:erratum|corrigendum|correction to|executive summary|pocket guide|"
    r"summary of recommendations|at a glance|letter to the editor)\b",
    re.I,
)


def looks_wrong(doc, found):
    """Why an indexed file may not be the document its name says, for the person to check, or
    None: an erratum or a summary by its first lines, or a guideline tag on a few pages."""
    start = " ".join("%s %s" % (where, text) for where, text in found[:2])[:600]
    m = NOT_THE_GUIDELINE_RE.search(start)
    if m:
        return "its first page reads as %s: is it the full document?" % m.group(0).lower()
    if doc.get("tag") and doc.get("pages") and doc["pages"] < SHORT_GUIDELINE:
        return "%d pages under a guideline tag: is it the full document?" % doc["pages"]
    return None


def checked_mark(doc, mark):
    """The person's word that a flagged file is the full document (issue #285): `library.json`'s
    entry for the file says `"checked": "<its sha256>"` (the whole hash, as `shasum -a 256`
    gives it, or its first 16 characters, the header's `sha`). While the file's hash is that, its
    flag is left out of the summary's `check` and the document is marked `checked`; a file
    replaced since (another hash) keeps its flag, with a note that the mark was for another
    file. A mark that is not a hash (`true`) marks nothing."""
    if not mark or not doc.get("sha"):
        return
    if not isinstance(mark, str) or not re.fullmatch(r"[0-9a-fA-F]{16}([0-9a-fA-F]{48})?", mark):
        doc["checked_error"] = 'the "checked" mark is not a file hash: run shasum -a 256 on it'
        return
    if mark.lower()[:16] == doc["sha"]:
        doc.pop("flag", None)
        doc["checked"] = True
    elif doc.get("flag"):
        doc["flag"] += " (the checked mark is for another file: look again)"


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
                if doc["doi"]:  # pinned by hand (a supplement Europe PMC lacks): its address
                    doc["url"] = "https://doi.org/%s" % doc["doi"]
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


def summary(header, lines, out, data):
    docs = header["documents"]
    rows, recs = split_lines(lines)
    families = {}
    for d in docs:
        if d.get("rows"):
            f = families.setdefault(d["rows_family"], {"documents": 0, "rows": 0})
            f["documents"] += 1
            f["rows"] += d["rows"]
    said = {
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
        "check": [
            {
                "document": d.get("file"),
                "why": "; ".join(d[k] for k in ("flag", "checked_error") if d.get(k)),
            }
            for d in docs
            if d.get("flag") or d.get("checked_error")
        ][:60],
        # files the person said are the full document (issue #285), while their hash holds
        "checked": [d.get("file") for d in docs if d.get("checked")][:60],
        "licences": _count(
            d.get("licence") or "none on record" for d in docs if d.get("doi") or d.get("pmcid")
        ),
    }
    if header["source"] == "personal":
        # recommendation rows (issue #266): by family, and the parsers that failed on a file
        said["rows"] = len(recs)
        said["rows_by_family"] = dict(sorted(families.items()))
        said["rows_by_source"] = _count(r[3].get("source") or "rule" for r in recs)
        # the merge with a model's rows (issue #268), per document that has them
        said["rows_ai"] = [
            dict({"document": d.get("file")}, **d["rows_ai"]) for d in docs if d.get("rows_ai")
        ]
        # one recommendation printed twice (issue #348): pages and kinds, never the wording;
        # copies with a kind are both disputed ("twin")
        said["rows_twins"] = [
            {"document": d.get("file"), "pairs": d["rows_twins"]}
            for d in docs
            if d.get("rows_twins")
        ]
        # rows that stop at a colon: a recommendation whose list or dose table was not read
        # with it (issue #323); the documents and how many, never the wording
        open_ended = _count(
            docs[r[0]].get("file") for r in recs if str(r[2]).rstrip().endswith(":")
        )
        said["rows_open_ended"] = [
            {"document": name, "rows": n} for name, n in sorted(open_ended.items())
        ]
        said["rows_failed"] = [
            {"document": d.get("file"), "why": d["rows_error"]} for d in docs if d.get("rows_error")
        ][:40]
        if header.get("rows_note"):
            said["rows_note"] = header["rows_note"]
        said.update(settled_summary(header))
        said.update(abbrev_summary(header))
    return said


def settled_summary(header):
    """Issue #358: `rows_settled`, what the answers of `_rows/_settled.jsonl` did: how many were
    read, the file's problems, how many rows each answer kind settled (applied), left out
    (dropped), left undecided, found stale (the row's kinds now other, its other reading not the
    one the answer's `second_sha` names, the row or the whole file gone) or faulty, and per
    document the pages (and for a stale or faulty answer the row's id and why). Counts, pages
    and ids only, never wording; {} when there are no answers."""
    told = header.get("rows_settled")
    if not told:
        return {}
    docs = [d for d in header["documents"] if d.get("rows_settled")]
    out = {"read": told["read"], "problems": told["problems"]}
    for k in ("applied", "dropped", "undecided", "stale", "faulty"):
        out[k] = sum(len(d["rows_settled"].get(k) or ()) for d in docs)
    out["stale"] += len(told["no_document"])
    out["documents"] = [dict({"document": d.get("file")}, **d["rows_settled"]) for d in docs]
    if told["no_document"]:
        out["no_document"] = told["no_document"]
    return {"rows_settled": out}


def abbrev_summary(header):
    """Issue #324: `rows_abbrev` (rows that hold an abbreviation, explained whole, left with one
    unexplained; uses by source; rows waiting for the model, `todo`; by family; the answers
    read, used, stale and faulty) and `rows_context` (rows with a context by who read it, the
    pages where the rule read a heading the context does not have, the documents no one has
    read for it yet); or `rows_abbrev_note`. Counts, pages and names only, never wording."""
    if header.get("rows_abbrev_note"):
        return {"rows_abbrev_note": header["rows_abbrev_note"]}
    docs = [d for d in header["documents"] if d.get("rows_abbrev")]
    if not docs and not header.get("rows_abbrev_answers"):
        return {}
    keys = ("rows_with", "rows_whole", "rows_unexplained", "uses", "todo")
    out = {k: sum(d["rows_abbrev"][k] for d in docs) for k in keys}
    by_source = {}
    for d in docs:
        for k, v in d["rows_abbrev"]["by_source"].items():
            by_source[k] = by_source.get(k, 0) + v
    out["by_source"] = dict(sorted(by_source.items()))
    by_family = {}
    for d in docs:
        f = by_family.setdefault(d.get("rows_family"), {"rows_with": 0, "rows_whole": 0, "todo": 0})
        for k in f:
            f[k] += d["rows_abbrev"][k]
    out["by_family"] = dict(sorted(by_family.items(), key=lambda x: str(x[0])))
    told = (header.get("rows_abbrev_answers") or {}).get("abbr") or {}
    out["answers"] = {
        "read": told.get("read", 0),
        "used": sum(d["rows_abbrev"]["answers"]["used"] for d in docs),
        "stale": sum(d["rows_abbrev"]["answers"]["stale"] for d in docs),
        "problems": told.get("problems", 0),
    }
    ctx = [d for d in header["documents"] if d.get("rows_context")]
    by = {}
    for d in ctx:
        for k, v in d["rows_context"]["by"].items():
            by[k] = by.get(k, 0) + v
    told = (header.get("rows_abbrev_answers") or {}).get("context") or {}
    context = {
        "rows": sum(d["rows_context"]["rows"] for d in ctx),
        "by": dict(sorted(by.items())),
        "differ": [
            {"document": d.get("file"), "page": p} for d in ctx for p in d["rows_context"]["differ"]
        ],
        "documents_without_pass": [
            d.get("file")
            for d in ctx
            if d["rows_context"]["without_pass"] and d.get("rows_family") in ("esc", "ai")
        ],
        "answers": {"read": told.get("read", 0), "problems": told.get("problems", 0)},
    }
    return {"rows_abbrev": out, "rows_context": context}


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
                    (d.get("title") if found else None) or d.get("error") or "",
                )
            )
        )
    return "\n".join(lines) + "\n"


def main_card_pass(args):
    """`cards`: the topic cards written again from a built database with the card pass's
    answers, without building the library (its summary as the build's `cards`). `card-todo`: the
    pairs to ask, as JSON lines to stdout or, with --chunk, files of that many pairs in
    --out-dir; how many pairs and candidate rows, and about how many tokens, to stderr."""
    if not os.path.isfile(args.db):
        print(json.dumps({"ok": False, "error": "%s is not a file" % args.db}))
        return 1
    if not has_fts5():  # the cards are matched by full-text search, as the build makes them
        print(json.dumps({"ok": False, "error": "this Python's sqlite3 has no FTS5"}))
        return 1
    bp = blueprint_path(args.blueprint)
    if not bp:
        print(json.dumps({"ok": False, "error": "no blueprint: give --blueprint"}))
        return 1
    with open(bp, encoding="utf-8") as f:
        blueprint = json.load(f)
    folder = os.path.dirname(os.path.dirname(os.path.abspath(args.db)))
    path = args.answers or os.path.join(folder, AI_FOLDER, CARD_ANSWERS)
    answers, problems = read_card_answers(path)
    if args.command == "cards":
        today = args.today or dt.date.today().isoformat()
        lines, said = build_cards(
            args.db, blueprint, today, args.card_rows, args.card_candidates, answers
        )
        lines[0]["blueprint"] = file_sha(bp)
        out = args.out or os.path.join(os.path.dirname(args.db) or ".", CARDS_FILE)
        said["out"], said["bytes"] = out, write_cards(out, lines)
        if args.card_candidates:
            said["pass"].update(answers=len(answers), problems=problems[:20])
        print(json.dumps(dict({"ok": True}, **said), ensure_ascii=False))
        return 0
    found = card_todo(args.db, blueprint, answers, args.card_candidates, args.tag, args.limit)
    texts = [json.dumps(x, ensure_ascii=False) + "\n" for x in found]
    files = []
    if args.chunk:
        if not args.out_dir:
            print(json.dumps({"ok": False, "error": "--chunk needs --out-dir"}))
            return 1
        os.makedirs(args.out_dir, exist_ok=True)
        for n in range(0, len(texts), args.chunk):
            name = os.path.join(args.out_dir, "card-todo-%02d.jsonl" % (n // args.chunk + 1))
            with open(name, "w", encoding="utf-8") as f:
                f.writelines(texts[n : n + args.chunk])
            files.append(name)
    else:
        sys.stdout.writelines(texts)
    chars = sum(len(t) for t in texts)
    said = {
        "pairs": len(found),
        "candidates": sum(len(x["candidates"]) for x in found),
        "answers": len(answers),
        "problems": problems[:20],
        "characters": chars,
        "tokens_about": chars // 4,
    }
    if files:
        said["files"] = files
    print(json.dumps(said), file=sys.stderr)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("library")
    s.add_argument("folder")
    s.add_argument("--db", help="the database beside the index (default: OUT's name with .db)")
    s.add_argument("--no-db", action="store_true")
    s.add_argument(
        "--if-changed",
        action="store_true",
        help="do nothing when the folder is as it was at the last build (OUT.fingerprint)",
    )
    s.add_argument(
        "--blueprint",
        help="the blueprint (JSON) the topic cards are made for (default: blueprint.json "
        "beside this file, else the repository's default blueprint)",
    )
    s.add_argument("--cards", help="where the topic cards go (default: cards.jsonl beside OUT)")
    s.add_argument("--no-cards", action="store_true")
    s.add_argument(
        "--card-rows", type=int, default=CARD_ROWS, help="rows a topic card keeps at most"
    )
    s.add_argument(
        "--jobs",
        type=int,
        default=os.cpu_count() or 1,
        help="documents read at once, each in a process of its own (default: the CPUs); the "
        "index is the same as with 1",
    )
    s.add_argument(
        "--card-candidates",
        type=int,
        default=CARD_CANDIDATES,
        help="rows a pair is matched to for the card pass (0: no pass; docs/card-pass.md)",
    )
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
    for name in ("cards", "card-todo"):  # the card pass (issue #310), from a built database
        s = sub.add_parser(name)
        s.add_argument("db", help="the library's database (_index/library.db)")
        s.add_argument("--blueprint")
        s.add_argument("--answers", help="default: _rows/%s of the library folder" % CARD_ANSWERS)
        s.add_argument("--card-rows", type=int, default=CARD_ROWS)
        s.add_argument("--card-candidates", type=int, default=CARD_CANDIDATES)
    s.add_argument("--tag", action="append", default=[], help="only this guideline (repeatable)")
    s.add_argument("--limit", type=int)
    s.add_argument("--chunk", type=int, help="pairs a file, into --out-dir")
    s.add_argument("--out-dir", help="with --chunk: card-todo-01.jsonl, … here")
    sub.choices["cards"].add_argument("--out", help="default: cards.jsonl beside the database")
    sub.choices["cards"].add_argument("--today")
    args = ap.parse_args(argv)
    if args.command in ("cards", "card-todo"):
        return main_card_pass(args)
    today = args.today or dt.date.today().isoformat()
    if args.command == "library":
        if not os.path.isdir(args.folder):
            print(json.dumps({"ok": False, "error": "%s is not a folder" % args.folder}))
            return 1
        mark, now = args.out + ".fingerprint", library_fingerprint(args.folder)
        bp = None if args.no_cards or args.no_db else blueprint_path(args.blueprint)
        if bp:  # a changed blueprint makes new cards, so it rebuilds too
            now += " cards:%s" % file_sha(bp)
        if args.if_changed and os.path.exists(args.out) and os.path.exists(mark):
            with open(mark, encoding="utf-8") as f:
                if f.read().strip() == now:
                    print(json.dumps({"ok": True, "unchanged": True, "out": args.out}))
                    return 0
        kept = []
        header, rows = build_library(
            args.folder, today, abbreviations_out=kept, jobs=max(1, args.jobs)
        )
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
    said = summary(header, rows, args.out, data)
    if args.command == "library":
        with open(mark, "w", encoding="utf-8") as f:
            f.write(now + "\n")
    if args.command == "library" and not args.no_db:
        db = args.db or re.sub(r"(\.jsonl)?(\.gz)?$", "", args.out) + ".db"
        if has_fts5():
            said["db"], said["db_bytes"] = db, write_db(db, header, rows, kept)
            if bp:
                with open(bp, encoding="utf-8") as f:
                    blueprint = json.load(f)
                answers, problems = read_card_answers(
                    os.path.join(args.folder, AI_FOLDER, CARD_ANSWERS)
                )
                lines, said["cards"] = build_cards(
                    db, blueprint, today, args.card_rows, args.card_candidates, answers
                )
                if args.card_candidates:
                    said["cards"]["pass"].update(answers=len(answers), problems=problems[:20])
                lines[0]["blueprint"] = file_sha(bp)
                out = args.cards or os.path.join(os.path.dirname(args.out) or ".", CARDS_FILE)
                said["cards"]["out"], said["cards"]["bytes"] = out, write_cards(out, lines)
            elif not args.no_cards:
                said["cards_note"] = "no blueprint.json beside evidence_index.py: no topic cards"
        else:
            said["db"] = None
            said["db_note"] = "this Python's sqlite3 has no FTS5: only the index file is written"
    print(json.dumps(said, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
