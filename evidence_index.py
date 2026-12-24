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
        `evidence_rows.py` when it is beside this file (its `read_guideline` makes each
        document's rows as the library holds them, issue #372: `row_families` says which
        parser reads which document); the summary counts them by family. A model's reading of
        a guideline's recommendations (issue #268, `docs/esc-ai-pass.md`), kept in the folder as
        `_rows/<file's name without .pdf>.ai.jsonl`, is merged with the rule's rows
        (`evidence_rows.merge`); the summary counts the rows by how they were read and lists
        where rule and model disagree. In a document a model read, the rows only the rule
        read are left out (issue #321); `rows_ai` still counts them (`rule_only`). Two rows of
        one guideline that are one recommendation printed twice are listed under `rows_twins`
        by page (issue #348), and where the copies differ both are disputed (`twin`); rows
        that each repeat a recommendation's lead-in with one of its parts, under `rows_parts`
        (issue #424), are disputed (`parts`), the whole statement their context. A
        disputed row read against its page and settled (issue #358, `_rows/_settled.jsonl`,
        `evidence_rows.read_settled`) is confirmed, with the wording and grade the page gives
        (source `page` where they are the other reading's), or left out; the summary's
        `rows_settled` counts what the answers did, and which were stale.
        The build screens what it read (issues #684 to #686, `screen_passages`): a control
        character (what a PDF font without a mapping leaves where a sign stood) becomes the
        mark `LOST`, never a guess at the sign; of a passage with much such text what is
        readable is kept (`readable_part`), and one that is mostly such text is left out; so is a
        passage that repeats another of its document. The summary counts them
        (`screen`) and lists under `check` the documents with lost characters before a
        number, the documents with a tag and no year, and two documents that share a large
        part of their long passages (`shared_passages`).
        `evidence_text.py` beside this file makes a PDF's text whole (issue #823): the signs its
        fonts lost, by the library folder's `_rows/_signs.jsonl` (`sign_survey.py` writes it),
        the corrections printed elsewhere in the document, shown with the page they change, and
        the pages where the PDF has running text that no passage holds (the summary's `text`;
        `docs/personal-library.md`). The summary names its files without
        their folders.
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
        The blueprint is never rewritten (ADR 0011), so a pair whose tag a newer edition has
        replaced takes its rows from that edition's document (issue #548): the successors on
        record, read as the passage pass reads them (`followed_editions`: the central checks'
        tags superseded in every set's edition answer, and with `--bank` a clone of the claims
        bank, the owner's rows in its `successors.json`), down the chain to the newest. Its card
        keeps the blueprint's `tag` and names that edition `edition`; the summary's
        `cards.followed` counts them. A changed list of successors counts as a change for `--if-changed`.

    python3 evidence_index.py card-todo LIBRARY.db [--blueprint B] [--bank BANK] [--chunk N --out-dir DIR]
        The pairs of point and tag the card pass has no current answer for, with their
        candidate rows, as JSON lines; how many and about how many tokens to stderr.
    python3 evidence_index.py cards LIBRARY.db [--blueprint B] [--bank BANK] [--out cards.jsonl]
        The topic cards written again from a built database and the pass's answers, without
        building the library.

    python3 evidence_index.py verify FOLDER
        The files of a built library, checked before they are pushed anywhere (issue #686):
        FOLDER holds `summary.json`, `library.jsonl.gz`, `library.db` or `library.db.gz`, and
        `cards.jsonl` where the summary names cards. Each archive reads to its end, the
        database passes SQLite's integrity check and its full-text indexes theirs, and the
        counts of documents, passages and rows agree between the summary, the lines and the
        database. One JSON line; exit 1 with `problems` when anything fails.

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
line per recommendation row, [document, locator, text, row], which a reader that knows no rows
takes for one more passage. The row's fields, the database's columns, the topic card's row, the
library's file names and the versions are the engine's `cme_engine/library_format.py` (ADR 0029),
which this file loads from beside itself (a library job downloads it there) or else from the
plugin in the copy of the repository it is in (`load_format`). The same documents give the
same file. Python 3.8+, standard library only.
"""

import argparse
import datetime as dt
import fnmatch
import functools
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
import zlib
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
    if line.endswith("-"):  # a word or a range goes on in the next line
        return False
    if numbered_only and not NUMBERED_RE.match(line):
        return False
    return bool(HEADING_RE.match(line)) and len(line.split()) <= 14


# How a sentence opens and what only a sentence has: a numbered recommendation whose first line
# is short ("3. In workshops with a stalled widget" / "ABC cogs are oiled"), not a heading
OPENS_RE = re.compile(
    r"^[\w.]+\s+(?:In|For|If|When|Among|We|During|After|Before|With|Patients|People|Persons|"
    r"Individuals|Adults|Children|Women|Men|All)\s(?:\S+\s+){4}"
)
VERB_RE = re.compile(
    r"\b(?:is|are|was|were|be|has|have|should|may|can|must|recommend(?:s|ed)?|suggest(?:s|ed)?)\b"
)


SECTION_RE = re.compile(r"^\d+\.\d")
TITLE_WORDS = 4  # a numbered line of at most so many words (its number one) is a title alone


def opens_sentence(line):
    """Whether a numbered line that another follows is a sentence's first line, not a heading: one
    of a numbered list ("3."), as a section's number ("4.2") or a table's stands before a title."""
    if LABEL_RE.match(line) or SECTION_RE.match(line):
        return False
    return bool(OPENS_RE.match(line + " ") or VERB_RE.search(line))


GOES_ON_RE = re.compile(
    r"(?:[,;]|\b(?:and|or|a|an|the|of|for|to|in|on|with|by|from|as|that|which))$"
)


def goes_on(line):
    """Whether a numbered line alone in its paragraph is a sentence's first, by how it opens or
    ends: the page set the rest apart."""
    return opens_sentence(line) or bool(not LABEL_RE.match(line) and GOES_ON_RE.search(line))


HYPHEN_RE = re.compile(r"(?<=(\w))- (?!(?:and|or|to)\b)(?=(\w))")


def join_hyphens(text):
    """`text`, its lines joined by a space, with each word broken across a line end whole. A
    hyphen beside a figure is printed, not the line's: it stays ("75-", "100" is "75-100", never
    "75100"), and so does one the next word hangs on to ("pre- and post-", "10- to 20-day")."""
    return HYPHEN_RE.sub(lambda m: "" if (m[1] + m[2]).isalpha() else "-", text)


def paragraphs(text, numbered_only=False):
    """[(heading or None, paragraph)] of plain text: paragraphs are separated by blank lines, a
    word hyphenated across a line end is joined (`join_hyphens`), and a heading line stands for
    what follows."""
    out, heading, lines = [], None, []
    # the headings since the last paragraph; whether the last of them runs on in the next text
    waiting, runs_on = [], False

    def close():
        if lines:
            # a heading with nothing under it, and a longer one whose text goes on in the next
            # line, may be no heading: they stand in the text too
            lines[:0] = waiting if runs_on else waiting[:-1]
            out.append((heading, " ".join(join_hyphens(" ".join(lines)).split())))
            del lines[:], waiting[:]

    raws = text.splitlines()
    for at, raw in enumerate(raws):
        line = raw.strip()
        after = raws[at + 1].strip() if at + 1 < len(raws) else ""
        if not line:
            close()
        elif (
            not lines
            and is_heading(line, numbered_only)
            # a numbered line that runs on in lower case is a sentence ("17. For adults with
            # sepsis" / "we recommend …"), not a heading
            and not after[:1].islower()
            and not (numbered_only and after and opens_sentence(line))
        ):
            heading = " ".join(line.split())
            if numbered_only:
                waiting.append(heading)
                runs_on = goes_on(heading) or (bool(after) and len(heading.split()) > TITLE_WORDS)
        else:
            lines.append(line)
    close()
    if waiting and not opens_sentence(waiting[-1]):
        waiting.pop()  # the heading of what the next page opens with
    out.extend((h, h) for h in waiting)
    return out


REFERENCE_RE = re.compile(r"\bet al\b|doi\.org/|\b(?:19|20)\d{2};\s?\d+", re.I)
REFERENCES_HEAD_RE = re.compile(
    r"^(?:\d+\.?\s+)?(?:references|bibliography|literature cited)$", re.I
)


# What an entry of a reference list has and a citation in running text ("Cogman et al., 2019")
# has not: a year with its volume ("2014;370:", "2019. 38:", "2018. 403(5):"), an identifier or
# address, an author by surname and initials in either order, or a range of pages
ENTRY_RE = re.compile(
    r"\b(?:19|20)\d{2}[a-z]?[.;,]?\s?(?:[A-Z][a-z]{2}[\s;]*)?\d{1,4}\s?(?:\([^()]{1,12}\))?\s?:"
    r"|\bdoi\b|\bPMID\b|https?://|pubmed/"
    r"|\b[A-Z][\w\u2019'-]+,?\s(?:[A-Z]\.?\s?-?){1,3}(?=[,;.]|\set\sal|\sand\b)"
    r"|\b(?:[A-Z]\.[\s-]?){1,3}[A-Z][\w\u2019'-]+,"
    r"|:\s?[A-Z]?\d+\s?[-\u2013\u2014]+\s?\d+"
)
ENTRY_SHARE = 0.03  # of a paragraph's words: a list has 0.05 or more, running text next to none
# The words of a sentence, which a table's column of study names has not ("Cogman et al. (2019)")
SAID_RE = re.compile(r"(?<![\w.-])(?!(?:et|al|and|van|von|de|der)\b)[a-z]{2,}")
SAID_SHARE = 0.35
LIST_STARTS_RE = re.compile(
    r"\b(?:References?|REFERENCES?|Bibliography):?\s+[\[(]?1[\])]?\.?\s+(?=[A-Z])"
)


def is_references(heading, text):
    """Whether a paragraph belongs to a reference list (under such a heading, or dense with
    citations and not running text that cites author and year): it names trials and drugs
    without saying anything of them, and is not indexed."""
    if heading and REFERENCES_HEAD_RE.match(heading.strip()):
        return True
    if len(REFERENCE_RE.findall(text)) < max(4, len(text) // 250):
        return False
    words = len(text.split())
    return (
        len(ENTRY_RE.findall(text)) >= ENTRY_SHARE * words
        or len(SAID_RE.findall(text)) < SAID_SHARE * words
    )


def before_references(heading, text):
    """The part of a paragraph that is indexed: all of it, nothing of a reference list
    (`is_references`), and of a paragraph a list runs on from ("... References 1. Cogman A"),
    what stands before the list."""
    if not is_references(heading, text):
        return text
    m = LIST_STARTS_RE.search(text)
    head = text[: m.start()].strip() if m else ""
    return "" if not head or is_references(heading, head) else head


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
        para = before_references(heading, para)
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


# ---------------------------------------------------------------- screening what was read

SCREEN_VERSION = 3  # in the folder's fingerprint: a changed screen rebuilds
# What a PDF font without a mapping to Unicode leaves in the text: C0 and C1 control characters
# and DEL; U+0009 to U+000D (tab, line feed, vertical tab, form feed, carriage return) are
# white space and page breaks, not these (issue #684).
CONTROL = r"[\x00-\x08\x0e-\x1f\x7f-\x9f]"
CONTROL_RE = re.compile(CONTROL)
# The one visible mark a control character becomes (U+FFFD, which a decoder also writes for a
# byte it cannot read): it says a character was lost at extraction and never which. A reader
# takes no sign or figure from beside it without the page.
LOST = "\ufffd"
LOST_RE = re.compile(CONTROL + "|" + LOST)
LOST_BEFORE_NUMBER_RE = re.compile("(?:" + CONTROL + "|" + LOST + r") ?(?=\d)")
UNREADABLE_COUNT = 10  # a passage with at least this many lost characters ...
UNREADABLE_SHARE = 0.03  # ... that are over this share of it is unmapped text: left out
SHORT_PASSAGE = 40  # characters: shorter passages are counted (issue #686), not left out
CHECK_SIGNS = 3  # signs read as another character that list a document under `check`
CHECK_LOST = 10  # lost characters before a number that list a document under `check`
SHARED_LONG = 300  # characters: a passage longer than this counts for `shared_passages`
SHARED_SHARE = 0.3  # of the long passages of the document with fewer of them
SHARED_MIN = 5  # shared long passages below this are never a pair
SHARED_DOCUMENTS = 4  # a long passage in more documents than this is boilerplate, not counted
SHARED_LISTED = 40  # pairs the summary lists at most
CHECK_LISTED = 60  # entries of one kind `check` lists at most; `check_not_listed` counts the rest
NOT_INDEXED_LISTED = 40  # documents without their text the summary lists at most
BIG_DB = 45 * 1024 * 1024  # bytes: `verify` notes a packed database over this (GitHub: 50 MB)
REFUSED_DB = 100 * 1024 * 1024  # bytes: GitHub refuses a file of this size


LOST_RUN_RE = re.compile("%s(?:[^\\w%s]*%s)+" % (LOST, LOST, LOST))
LOST_LETTER_RE = re.compile(LOST + r"(?!\d)")
UNREADABLE_WORD = 0.2  # of a word's characters: over this, lost, the word is unmapped text
READ_WORD_RE = re.compile(r"[^\W\d_]{3,}")
READ_WORDS = 8  # an unreadable passage with fewer whole words beside its unmapped text is left out


def mark_lost(text):
    """`text` with each control character as LOST. Done to a page before its lines are read:
    several control characters count as white space or a line end there (U+001C to U+001F,
    U+0085), and would vanish without a trace."""
    return CONTROL_RE.sub(LOST, text)


def lost_count(text):
    return len(LOST_RE.findall(text or ""))


def is_unreadable(text):
    """Whether a passage is text from a font with no mapping (issue #684): at least
    UNREADABLE_COUNT lost characters, and over UNREADABLE_SHARE of its characters."""
    n = lost_count(text)
    return n >= UNREADABLE_COUNT and n > UNREADABLE_SHARE * len(text)


def readable_part(text):
    """What stands beside the unmapped text of an unreadable passage (`is_unreadable`), each
    stretch of it as one LOST, or "" where that is next to nothing. Unmapped text is lost characters
    side by side, or a word with several among its letters; one alone, or before a figure, is a
    lost sign or bullet, and stays."""
    text = LOST_RUN_RE.sub(LOST, mark_lost(text))
    words = [
        LOST if len(LOST_LETTER_RE.findall(w)) > max(1, UNREADABLE_WORD * len(w)) else w
        for w in text.split(" ")
    ]
    text = LOST_RUN_RE.sub(LOST, " ".join(words)).strip()
    said = len(READ_WORD_RE.findall(text))
    return text if said >= max(READ_WORDS, lost_count(text)) else ""


def screen_passages(found):
    """(kept, counts) of a document's passages [(locator, text)] (issues #684, #686). A passage
    that is unreadable (`is_unreadable`) keeps what is readable of it (`readable_part`), and is
    left out where that is next to nothing. In any other, each control character
    becomes LOST (`mark_lost`): which sign it stood for is never guessed. A passage that then
    repeats, word for word, one already kept of this document is left out. `counts` holds only
    what is not zero: `lost` (`characters`, the `passages` that hold them and how many stand
    directly `before_number`), `unreadable_dropped`, `unreadable_cut` (kept in part), `repeats_dropped`,
    `short` (kept passages
    under SHORT_PASSAGE characters). Counts only, never wording."""
    kept, seen = [], set()
    lost = {"characters": 0, "passages": 0, "before_number": 0}
    counts = {"unreadable_dropped": 0, "unreadable_cut": 0, "repeats_dropped": 0, "short": 0}
    for locator, text in found:
        if is_unreadable(text):
            text = readable_part(text)
            counts["unreadable_cut" if text else "unreadable_dropped"] += 1
            if not text:
                continue
        locator, text = mark_lost(locator), mark_lost(text)
        if text in seen:
            counts["repeats_dropped"] += 1
            continue
        seen.add(text)
        n = lost_count(text)
        if n:
            lost["characters"] += n
            lost["passages"] += 1
            lost["before_number"] += len(LOST_BEFORE_NUMBER_RE.findall(text))
        if len(text) < SHORT_PASSAGE:
            counts["short"] += 1
        kept.append((locator, text))
    counts = {k: v for k, v in counts.items() if v}
    if lost["characters"]:
        counts["lost"] = lost
    return kept, counts


def shared_passages(docs, lines):
    """Pairs of documents that share a large part of their long passages word for word (issue
    #685): neither the file's hash nor the editions' tags find one document held twice in two
    printings, or two editions whose tags share no stem. `lines`: the index's passages. A
    pair is listed when the long passages (over SHARED_LONG characters) both hold are at least
    SHARED_MIN and at least SHARED_SHARE of the long passages of the one with fewer; a passage
    in more than SHARED_DOCUMENTS documents counts for no pair. [{"documents": [file, file],
    "shared", "long": [n, n]}], the largest share first. Which of the two it is stays the
    person's to say."""
    held, long_of = {}, {}
    for line in lines:
        doc, text = line[0], line[2]
        if len(text) > SHARED_LONG:
            key = hashlib.sha256(text.encode("utf-8")).digest()[:12]
            if doc not in held.setdefault(key, set()):
                held[key].add(doc)
                long_of[doc] = long_of.get(doc, 0) + 1
    pairs = {}
    for where in held.values():
        if 2 <= len(where) <= SHARED_DOCUMENTS:
            for pair in itertools.combinations(sorted(where), 2):
                pairs[pair] = pairs.get(pair, 0) + 1
    out = []
    for (a, b), n in pairs.items():
        fewer = min(long_of[a], long_of[b])
        if n >= SHARED_MIN and n >= SHARED_SHARE * fewer:
            out.append((-n / fewer, a, b, n))
    return [
        {
            "documents": [docs[a].get("file"), docs[b].get("file")],
            "shared": n,
            "long": [long_of[a], long_of[b]],
        }
        for _, a, b, n in sorted(out)
    ]


# ---------------------------------------------------------------- reading a document


def pdf_pages(path, run=subprocess.run, module=None, reading=None):
    """The pages of a PDF as plain text, by `pdftotext`; raises OSError when it is not there
    or fails. With `module` (evidence_rows), its `passage_pages`: the same reading with the
    signs, units and powers of ten put right as the rows' are (issue #340), by `reading` (the
    document's `module.Reading`, which its rows share; by default one of its own by `run`)."""
    if module is not None:
        try:
            return module.passage_pages(path, reading or module.Reading(run))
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


# Signs put among a document's words while it is read and gone from its text (`settled`), as in
# the plugin's shell reader (fetch_source.py): characters Unicode keeps for a program's own use.
# A raised part, a lowered part, the end of either; the edge of a link or of a formula's number;
# the brackets round a part of a formula.
SUP, SUB, END, EDGE, OPEN, SHUT = "\ufdd0\ufdd1\ufdd2\ufdd3\ufdd4\ufdd5"
SIGNS_RE = re.compile("[\ufdd0-\ufdd5]")
RAISED_FRACTION_RE = re.compile(  # 1<sup>1</sup>/<sub>2</sub>
    r"(\d?)%s[\s%s]*(\d{1,3})[\s%s]*%s\s*(?:[/\u2215\u2044]\s*%s|\u2044)\s*(\d{1,3})(?!\d)"
    % (SUP, EDGE, EDGE, END, SUB)
)
ONE_SIGN_RE = re.compile("%s%s*([0-9.]+|\\w)%s*%s" % (OPEN, EDGE, EDGE, SHUT))
FIGURES_TOUCH_RE = re.compile(r"(?<=\d)[%s%s%s]+(?=\.?\d)" % (SUB, END, EDGE))
SETTLED = {ord(c): None for c in SUB + END + EDGE + "\u00ad\u200b\u2060\ufeff"}
SETTLED.update({ord(SUP): "^", ord(OPEN): "(", ord(SHUT): ")"})
STRUCK = ("del", "s", "strike")  # a dose struck out is not the dose
EMPTY, ABOVE, LEFT = "[empty]", "[as above]", "[as left]"  # what stands in a table's empty cell
IMAGE = "[image]"  # a picture in a cell, or in the words of a journal's XML
# an image that stands for a sign: its other text is that sign, or names it
SIGN_ALT_RE = re.compile(
    r"(?:[^\w\s]{1,3}|(?:is )?(?:(?:less|greater|more|fewer) than(?: or equal(?: to)?)?|equals?(?: to)?"
    r"|at least|at most|approximately|plus|minus|plus or minus|times|micro|mu|alpha|beta|gamma))\Z",
    re.I,
)
CELL_LONG, SPANNED = 2000, 20000  # a cell too long for a row; cells spans may add to a table


def settled(text):
    """`text` on one line with the signs above settled: "1 1/2" for a fraction of raised and
    lowered figures, "^" before any other raised part, a space where two figures touch that are
    not one number (a note's number and a dose), and characters that show nothing gone."""
    if SIGNS_RE.search(text):
        text = RAISED_FRACTION_RE.sub(
            lambda m: "%s%s/%s%s" % (m.group(1) and m.group(1) + " ", m.group(2), m.group(3), EDGE),
            text,
        )
        text = FIGURES_TOUCH_RE.sub(" ", ONE_SIGN_RE.sub(EDGE + r"\1" + EDGE, text))
    return " ".join(text.translate(SETTLED).split())


def image_sign(alt):
    """What an image says in place of a sign (its other text), or None when it is a picture."""
    alt = " ".join(str(alt or "").split())
    if not SIGN_ALT_RE.match(alt):
        return None
    return alt if len(alt) < 4 else " %s " % alt


def struck_by_style(style):
    return "line-through" in str(style or "").lower()


def cell_span(value):
    """How many columns or rows a cell takes, as the document writes it."""
    value = str(value or "").strip()
    return min(int(value) or 1000, 1000) if re.match(r"[0-9]{1,5}\Z", value) else 1


def table_lines(rows):
    """The lines of a table, " | " between cells, from its rows [(group, [(text, columns, rows
    it takes)])] (group: its head, a body or its foot, which no cell reaches out of): a cell
    with nothing in it, and one that a cell above or to the left stretches over, say so, so
    that a dose stays under its own heading; "" for a row without a word. None for a table of one
    column, which only lays out the page, one with a cell too long for a row, and one stretched
    past SPANNED."""
    if all(len(cells) < 2 for _, cells in rows):
        return None
    if any(len(text) > CELL_LONG for _, cells in rows for text, _, _ in cells):
        return None
    out, held, group, added = [], {}, None, 0
    for now, cells in rows:
        if now != group:
            group, held = now, {}
        line = []
        # a cell across the whole of a table ("Adults") is said once
        alone = len(cells) == 1 and not held and cells[0][2] == 1
        for text, wide, down in cells:
            while len(line) in held:
                line.append(ABOVE)
            for step in range(1 if alone else wide):
                if down > 1:
                    held[len(line)] = down
                line.append(LEFT if step else text.replace(" | ", " \u00a6 ") or EMPTY)
                added += bool(step)
                if added > SPANNED:
                    return None
        while len(line) in held:
            line.append(ABOVE)
        added += line.count(ABOVE)
        if added > SPANNED:
            return None
        held = {at: left - 1 for at, left in held.items() if left > 1}
        out.append(" | ".join(line) if any(text for text, _, _ in cells) else "")
    return out


class _Html(HTMLParser):
    SKIP = ("script", "style", "nav", "footer", "header", "noscript", "svg", "form")
    NO_WORDS = ("script", "style", "noscript", "svg")  # of these, what is skipped in a cell too
    BLOCK = ("p", "li", "td", "th", "div", "section", "article", "blockquote", "tr", "br", "dd")
    HEAD = ("h1", "h2", "h3", "h4", "h5")
    PARTS = ("table", "thead", "tbody", "tfoot", "caption")
    VOID = ("img", "br", "hr", "input", "wbr", "col", "area", "link", "meta", "source")
    NEXT_ENDS = ("p", "li", "td", "th", "tr", "dd")  # the next of its kind ends one left open
    HEADING = "heading"  # in a block's place for a page: a heading in a table's cell

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.heading, self.text, self.in_head = [], None, [], False
        self.skip = []  # the open elements that are not read
        self.tables = []  # the open ones: {"start", "rows", "cell", "group", "plain"}
        self.formula = []  # the open elements of a formula, read whole when it ends
        self.struck = []  # elements struck out by their style: [name, how many of it are open]

    def in_cell(self):
        return bool(self.tables) and self.tables[-1]["cell"] is not None

    def close_block(self):
        self.end_formula()
        text = settled("".join(self.text))
        self.text = []
        if text == MARKS["del"][0].strip():  # a row or a part struck out: of its first words
            self.text = [MARKS["del"][0]]
        elif text and self.in_head and self.in_cell():
            # the words of the cell, or, where the table only lays out the page, a heading
            self.blocks.append((self.HEADING, self.heading, text))
        elif text and self.in_head:
            self.heading = text[:120]
        elif text:
            self.blocks.append((None, self.heading, text))

    def end_cell(self):
        """The cell that is open ends: its blocks' texts are its text."""
        table = self.tables[-1]
        if table["cell"] is not None:
            at, wide, down = table["cell"]
            text = "; ".join(b[2] for b in self.blocks[at:])
            table["rows"][-1]["cells"].append((text, wide, down))
            table["rows"][-1]["blocks"].append((at, len(self.blocks)))
            table["cell"] = None

    def table(self, tag, attrs):
        """A table, a part of one, a row or a cell begins."""
        if tag == "table":
            if self.tables:
                self.tables[-1]["plain"] = True  # it lays out the page
            self.tables.append(
                {"start": len(self.blocks), "rows": [], "cell": None, "group": 0, "plain": False}
            )
            return
        if not self.tables:
            return
        table = self.tables[-1]
        self.end_cell()
        if tag == "tr" or tag in ("td", "th") and not table["rows"]:
            row = {"group": table["group"], "heading": self.heading, "cells": [], "blocks": []}
            table["rows"].append(row)
        if tag in ("td", "th"):
            told = dict(attrs)
            spans = cell_span(told.get("colspan")), cell_span(told.get("rowspan"))
            table["cell"] = (len(self.blocks),) + spans
        elif tag in self.PARTS:
            table["group"] += 1

    def end_table(self):
        """The table that ends is one block a row, in the place of its cells' blocks; what stands
        in no cell (its caption) stays where it is."""
        self.end_cell()
        table = self.tables.pop()
        rows, at = table["rows"], table["start"]
        lines = None if table["plain"] else table_lines([(r["group"], r["cells"]) for r in rows])
        out = []
        if lines is not None:
            for row, line in zip(rows, lines):
                for start, end in row["blocks"]:
                    out += self.blocks[at:start]
                    at = end
                if line:
                    out.append((None, row["heading"], line))
        elif not self.tables:  # the headings in its cells are the page's
            seen = False
            for page, heading, text in self.blocks[at:]:
                if page == self.HEADING:
                    self.heading, seen = text[:120], True
                else:
                    out.append((page, self.heading if seen else heading, text))
            at = len(self.blocks)
        self.blocks[table["start"] :] = out + self.blocks[at:]

    def end_formula(self):
        if self.formula:
            self.text.append(shown_text(self.formula[0]))
            self.formula = []

    def end_struck(self):
        self.struck[-1][1] -= 1
        if not self.struck[-1][1]:
            self.struck.pop()
            self.text.append("]")

    def image(self, alt):
        """An image: the sign it stands for, and in a cell, where a tick may be the whole of
        it, that there is one. Any other shows nothing."""
        sign = image_sign(alt)
        if sign:
            self.text.append(sign)
        elif self.in_cell():
            alt = re.sub(r"[\[\]]", "", " ".join((alt or "").split())[:60])
            self.text.append(" [image: %s] " % alt if alt else " %s " % IMAGE)

    def handle_starttag(self, tag, attrs):
        tag = tag.rpartition(":")[2]
        if self.struck and tag == self.struck[-1][0]:
            if tag in self.NEXT_ENDS:
                self.end_struck()
            else:
                self.struck[-1][1] += 1
        if tag in self.SKIP:
            if self.skip or tag in self.NO_WORDS or not self.in_cell():
                if tag == "svg" and not self.skip:
                    self.image("")
                self.skip.append(tag)
        elif tag in self.BLOCK or tag in self.HEAD or tag in self.PARTS:
            self.close_block()
            self.in_head = tag in self.HEAD
            if tag in self.PARTS + ("tr", "td", "th"):
                self.table(tag, attrs)
        elif self.skip:
            pass
        elif self.formula or tag == "math":
            el = ET.Element(tag, {k: v or "" for k, v in attrs})
            if self.formula:
                self.formula[-1].append(el)
            self.formula.append(el)
        elif tag == "img":
            self.image(dict(attrs).get("alt"))
        elif tag in MARKS:
            self.text.append(MARKS[tag][0])
        if not self.skip and tag not in self.VOID and struck_by_style(dict(attrs).get("style")):
            self.struck.append([tag, 1])
            self.text.append("[struck out: ")

    def handle_endtag(self, tag):
        tag = tag.rpartition(":")[2]
        if self.struck and tag == self.struck[-1][0]:
            self.end_struck()
        if tag in self.SKIP:
            if tag in self.skip:
                while self.skip.pop() != tag:
                    pass
        elif tag in self.BLOCK or tag in self.HEAD or tag in self.PARTS:
            self.close_block()
            self.in_head = False
            if self.tables and tag == "table":
                self.end_table()
            elif self.tables and tag in ("td", "th", "tr"):
                self.end_cell()
        elif self.skip:
            pass
        elif self.formula:
            if tag == "math":
                self.end_formula()
            elif tag in [el.tag for el in self.formula]:
                while self.formula.pop().tag != tag:
                    pass
        elif tag in MARKS:
            self.text.append(MARKS[tag][1])

    def handle_data(self, data):
        if self.skip:
            return
        if not self.formula:
            self.text.append(data)
        elif len(self.formula[-1]):
            self.formula[-1][-1].tail = (self.formula[-1][-1].tail or "") + data
        else:
            self.formula[-1].text = (self.formula[-1].text or "") + data


def html_blocks(text):
    p = _Html()
    p.feed(text)
    p.close()
    p.close_block()
    while p.tables:  # a table the page never ends
        p.end_table()
    return p.blocks


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# what stands before and after the words of an element
MARKS = {
    "sup": (SUP, END),  # 10^9/L: a raised figure is not the next digit
    "sub": (SUB, END),
    "a": (EDGE, EDGE),  # a reference's number is not the dose before it
    "xref": (EDGE, EDGE),
    "mn": (EDGE, EDGE),
    "msqrt": ("\u221a" + OPEN, SHUT),
    "mroot": ("", ")"),  # the third root of 8 is 8^(1/3)
}
MARKS.update((name, ("[struck out: ", "]")) for name in STRUCK)
# in a formula (MathML), what stands before the second or third part of each of these
FORMULA_SIGNS = {
    "mfrac": {2: "/"},
    "msup": {2: "^"},
    "msubsup": {3: "^"},
    "mroot": {2: "^(1/"},
}
FORMULA_GROUPS = ("mrow", "mstyle", "mpadded", "mfrac")  # may hold several signs: in brackets
FORMULA_AGAIN = ("annotation", "annotation-xml")  # the formula written a second time
# elements of a journal's XML that stand apart from the words beside them
APART = (
    "p",
    "title",
    "list-item",
    "def-item",
    "term",
    "def",
    "break",
    "td",
    "th",
    "tr",
    "row",
    "entry",
)
SHOWN_DEPTH = 100  # elements inside each other whose signs are read; deeper, the bare text


def shown_text(el, depth=0):
    """An element's text with the signs its layout stands for, as the plugin's shell reader
    writes them (fetch_source.py), still to be settled (`settled`): `^` before a raised part,
    `/` in a fraction, a root's sign, brackets round a part of several signs, a space between a
    whole number and its fraction. A formula given in several forms is read once."""
    if depth > SHOWN_DEPTH:
        return "".join(el.itertext())
    name = _local(el.tag)
    signs = FORMULA_SIGNS.get(name)
    before, after = MARKS.get(name, (" ", " ") if name in APART else ("", ""))
    if name == "mfenced":
        before, after = el.get("open", "("), el.get("close", ")")
    if struck_by_style(el.get("style")):
        before, after = before + MARKS["del"][0], MARKS["del"][1] + after
    kinds = {_local(x.tag) for x in el.iter()} if name == "alternatives" else ()
    again = ("tex-math",) if "math" in kinds else ()
    again += ("inline-graphic",) if "math" in kinds or "tex-math" in kinds else ()
    out = [before, el.text or ""]
    for n, child in enumerate(el, 1):  # the parser leaves comments out
        kind = _local(child.tag)
        if kind not in FORMULA_AGAIN and kind not in again:
            if kind == "inline-graphic":
                text = image_sign("".join(child.itertext())) or " %s " % IMAGE
            else:
                text = shown_text(child, depth + 1)
            if signs:
                text = signs.get(n, "") + (OPEN + text + SHUT if kind in FORMULA_GROUPS else text)
            elif name == "mfenced" and n > 1:
                text = "," + text
            out.append(text)
        out.append(child.tail or "")
    return "".join(out + [after])


def jats_cell(cell, text_of):
    """(text, columns, rows it takes) of a cell of a journal's table, HTML's or OASIS's."""
    text = text_of(cell)
    if not text and any(_local(x.tag) == "graphic" for x in cell.iter()):
        text = IMAGE
    more = cell.get("morerows") or ""  # OASIS counts the rows beyond its own
    down = int(more) + 1 if re.match(r"[0-9]{1,3}\Z", more) else cell_span(cell.get("rowspan"))
    return text, cell_span(cell.get("colspan")), down


def jats_table(table, text_of):
    """The rows of a journal's table (`table_lines`), or, where it is not laid out (a table in
    it, cells placed by a column's name), each row's cells as they come."""
    rows, group, plain = [], 0, False
    for part in table.iter():
        name = _local(part.tag)
        group += name in ("thead", "tbody", "tfoot")
        plain = plain or name == "table" and part is not table or part.get("namest") is not None
        if name in ("tr", "row"):
            cells = [c for c in part if _local(c.tag) in ("td", "th", "entry")]
            rows.append((group, [jats_cell(c, text_of) for c in cells]))
    lines = None if plain else table_lines(rows)
    if lines is None:
        lines = [
            " | ".join(text or EMPTY for text, _, _ in cells) if any(c[0] for c in cells) else ""
            for _, cells in rows
        ]
    return lines


def jats_blocks(data):
    """[(None, heading, paragraph)] of a JATS article (the full text Europe PMC gives): its
    abstract and body by section, the section titles joined as the heading; tables and lists of
    terms as one line per row. Raises ValueError on XML that is not read (entities, not well formed)."""
    if re.search(rb"<!ENTITY", data, re.I):
        raise ValueError("the XML declares entities: not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError("not readable XML: %s" % e) from None
    out = []

    def text_of(el):
        return settled(shown_text(el))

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
            elif name in ("table-wrap", "boxed-text", "list", "def-list", "disp-quote"):
                label = next((text_of(c) for c in child if _local(c.tag) in ("label", "title")), "")
                rows, laid = [], set()  # laid: what stands in a table, read with its row
                for r in child.iter():
                    if id(r) in laid:
                        continue
                    if _local(r.tag) == "table":
                        laid.update(id(x) for x in r.iter())
                        rows += jats_table(r, text_of)
                    elif _local(r.tag) in ("list-item", "def-item"):
                        rows.append(text_of(r))
                where = " › ".join((trail + [label] if label else trail)[-2:]) or None
                for row in rows or [text_of(child)]:
                    if row:
                        out.append((None, where, row))
            elif name in ("abstract", "body", "front", "article-meta", "article", "sub-article"):
                walk(child, trail + ["Abstract"] if name == "abstract" else trail)

    walk(root, [])
    return out


def document_blocks(path, run=subprocess.run, module=None, reading=None, as_read=None):
    """[(page or None, heading or None, paragraph)] of one document, by its file type (a PDF's
    pages read by `pdf_pages`, with `module`'s sign fixes where it is given). A control
    character in a page or a text file is read as LOST (`mark_lost`, issue #684). `as_read`, a
    list, gets a PDF's pages as they were read: (whole, without their running lines)."""
    kind = os.path.splitext(path)[1].lower()
    if kind == ".pdf":
        out = []
        pages = [mark_lost(page) for page in pdf_pages(path, run, module, reading)]
        bare = strip_running_lines(pages)
        if as_read is not None:
            as_read[:] = zip(pages, bare)
        for n, page in enumerate(bare, 1):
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
    text = mark_lost(data.decode("utf-8", "replace"))
    if kind in (".html", ".htm"):
        return html_blocks(text)
    if kind == ".md":
        text = re.sub(r"^#{1,6}\s*(.+?)\s*#*$", r"\n\1\n", text, flags=re.M)
    return [(None, h, p) for h, p in paragraphs(text)]


# ---------------------------------------------------------------- recommendation rows (issue #266)

# The library's format is the engine's (ADR 0029): a row's fields and id, the line, the
# database's columns, the topic card's row, the file names and the versions. A library job
# downloads library_format.py beside this file; in a copy of the repository it is the plugin's.
FORMAT_FILE = "library_format.py"
REPO_FORMAT = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", FORMAT_FILE
)
FORMAT_URL = "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme/main/" + "/".join(
    ("plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", FORMAT_FILE)
)
ROWS_FILE = "evidence_rows.py"


def load_format(here=None):
    """library_format.py from beside this file, else from the plugin of the repository this
    file is in; no bytecode is written beside it."""
    here = here or os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, FORMAT_FILE), os.path.join(here, REPO_FORMAT)):
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("library_format", path)
            module = importlib.util.module_from_spec(spec)
            keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(module)
            finally:
                sys.dont_write_bytecode = keep
            return module
    raise ImportError(
        "%s is neither beside %s nor in the plugin. Since 8.13.0 a library build needs it as a "
        "third file beside the two scripts: add to your library's workflow (.github/workflows/"
        "index.yml, step Tools), after the curl for evidence_rows.py:\n"
        "  curl -fsSL -o /tmp/%s %s\n"
        "(docs/personal-library.md, Updating an existing library)"
        % (FORMAT_FILE, os.path.join(here, "evidence_index.py"), FORMAT_FILE, FORMAT_URL)
    )


lf = load_format()


def split_lines(lines):
    """(passages, rows) of an index's lines: a passage is [document, locator, text], a row has
    its fields as a fourth element."""
    passages, rows = [], []
    for line in lines:
        (rows if lf.is_row(line) else passages).append(line)
    return passages, rows


_ROWS = {}


def rows_module():
    """evidence_rows.py from beside this file, or None when it is not there (a library job that
    fetched only this file builds passages alone, without rows or topic cards, and its summary
    says so: `rows_note`, `cards_note`). It makes a guideline's rows as the library holds them
    (`read_guideline`, issue #372) and reads the model's kept answers, the card pass's among
    them (issue #373), so the `cards` and `card-todo` commands need it."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ROWS_FILE)
    if path not in _ROWS:
        module = None
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("evidence_rows", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        _ROWS[path] = module
    return _ROWS[path]


TEXT_FILE = "evidence_text.py"  # signs, corrections and missing text (issue #823)
TEXT_KEPT = ("_signs.jsonl", "_corrections.jsonl")  # what it reads in the library's _rows
_TEXT = {}


def text_module():
    """evidence_text.py from beside this file, or None when it is not there: the build then
    reads a page as it did before (the summary's `text_note` says so)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), TEXT_FILE)
    if path not in _TEXT:
        module = None
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("evidence_text", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        _TEXT[path] = module
    return _TEXT[path]


SUCCESSORS_REFUSED = "the successors on record are refused, as the bank's lapse refuses them: %s"
EDITIONS_FILE = "passage_editions.py"  # the successors on record, as the passage pass reads them
_EDITIONS = {}


def followed_editions(bank=None):
    """({tag key: the newest tag down the chain of the successors on record}, note) for the
    topic cards (issue #548), by `passage_editions.py` beside this file, so that the build and
    the passage pass follow the same editions: the central checks' tags superseded in every set's
    edition answer, and over them, with `bank` (a clone of the claims bank), the owner's rows in
    its `successors.json`. Without `passage_editions.py` beside this file nothing is followed and
    `note` says so. ValueError, with the message to print, when `bank` is not a folder or is
    given without `passage_editions.py`, when that file cannot be loaded (`passage_common.py`
    not beside it), or when the owner's rows are refused."""
    if bank and not os.path.isdir(bank):
        raise ValueError("--bank %s is not a folder (a clone of the claims bank)" % bank)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), EDITIONS_FILE)
    if not os.path.isfile(path):
        if bank:
            raise ValueError("--bank needs %s beside evidence_index.py" % EDITIONS_FILE)
        return {}, "%s is not beside evidence_index.py: no successor followed" % EDITIONS_FILE
    if path not in _EDITIONS:
        spec = importlib.util.spec_from_file_location("passage_editions", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except ImportError as e:  # passage_common.py, which it loads, is not beside it
            raise ValueError(
                "%s cannot be loaded (%s): copy passage_common.py beside it" % (EDITIONS_FILE, e)
            ) from None
        _EDITIONS[path] = module
    module = _EDITIONS[path]
    try:
        return module.newest_editions(module.successors(bank)), None
    except ValueError as e:
        raise ValueError(SUCCESSORS_REFUSED % e) from None


def editions_mark(editions):
    """The part of the fingerprint the followed editions make (empty when there are none, so
    that a library that follows nothing keeps the fingerprint it had)."""
    if not editions:
        return ""
    text = json.dumps(sorted(editions.items()), ensure_ascii=False)
    return " editions:%s" % hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- writing


def pack(header, rows):
    """The index file's bytes: the same header and rows give the same bytes."""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as z:
        for obj in [header] + rows:
            z.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            z.write(b"\n")
    return buf.getvalue()


def has_fts5():
    try:
        db = sqlite3.connect(":memory:")
        db.execute("create virtual table t using fts5(x)")
        db.close()
        return True
    except sqlite3.Error:
        return False


def is_signs_note(locator):
    module = text_module()
    return module is not None and str(locator or "").endswith(" \u00b7 " + module.SIGNS_NOTE)


def write_db(path, header, rows, abbreviations=()):
    """The index as a SQLite database with a full-text index (FTS5) over the folded text: what
    the engine asks first, a lookup in a millisecond with the rarer keyword counting for more.
    Tables: `meta` (key, value), `documents` (id, json), `passages` (id, doc, locator, text) and
    `passages_fts` (the folded text, by the passage's id); `rows` (`library_format.ROW_COLUMNS`: a guideline's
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
            # the engine's reader without FTS5 reads the text as FTS_TOKENIZE does (#379)
            "create virtual table passages_fts using fts5(folded, content='', "
            "tokenize='%s');"
            "create table rows(%s);"
            "create virtual table rows_fts using fts5(folded, content='', "
            "tokenize='%s');"
            "create table abbreviations(doc integer, page integer, source text, short text, "
            "long text);" % (lf.FTS_TOKENIZE, lf.column_defs(), lf.FTS_TOKENIZE)
        )
        meta = {
            "kind": "evidence_db",
            "v": lf.DB_VERSION,
            "fold": lf.FOLD_VERSION,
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
            # a note on a page's signs is read with its page, and is no answer to a search
            [
                (n + 1, "" if is_signs_note(r[1]) else lf.fold_text(r[2]))
                for n, r in enumerate(lines)
            ],
        )
        db.execute("insert into passages_fts(passages_fts) values('optimize')")
        db.executemany(
            "insert into rows(rowid, %s) values(?, %s)"
            % (", ".join(lf.db_columns()), ", ".join("?" * len(lf.db_columns()))),
            [(n + 1,) + lf.row_to_columns(r) for n, r in enumerate(recs)],
        )
        db.executemany(
            "insert into rows_fts(rowid, folded) values(?, ?)",
            [(n + 1, lf.fold_text(r[2])) for n, r in enumerate(recs)],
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


def blueprint_points(blueprint, every=False):
    """[(subtopic, n, point, tags)] of a blueprint in its JSON form ({domain: {"subtopics":
    {topic: {subtopic: {"label", "points"}}}}}), in its order; a sub-topic marked retired is
    left out, and so is a point that cites no guideline (with `every` it is listed, no tags)."""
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
                    if tags or every:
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
        out.setdefault(lf.fold_text(low), low)
    return out


def tag_key(tag):
    """A guideline tag as the engine compares it (evidence.py's `_tag_key`)."""
    return _tag_key(str(tag or ""))


@functools.lru_cache(maxsize=None)  # a few hundred tags, asked of every claim of the bank
def _tag_key(tag):
    return " ".join(re.sub(r"[^\w]+", " ", tag.casefold()).split())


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
            [(n + 1, lf.fold_text(h)) for n, h in enumerate(heads)],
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


def row_columns(db):
    """The columns of a library database's `rows` table, by the version its `meta` says it was
    built in (`library_format.db_columns`)."""
    return lf.db_columns(lf.db_version(dict(db.execute("select key, value from meta"))))


def _card_fields(db, within):
    """[(rowid, body, head)] of the rows `within` selects, folded as the index folds its text:
    `body` the row's text with its `expanded` wording (issue #324), `head` its `context` (a
    table's sub-heading) with its section's heading; a database built before #324 has text and
    section only."""
    have = row_columns(db)
    cols = ["text"] + [c for c in ("expanded",) if c in have]
    heads = [c for c in ("context",) if c in have] + ["section"]
    out = []
    for got in db.execute(
        "select rowid, %s from rows where %s" % (", ".join(cols + heads), within)
    ):
        body = " ".join(x or "" for x in got[1 : 1 + len(cols)])
        head = " ".join(x or "" for x in got[1 + len(cols) :])
        out.append((got[0], lf.fold_text(body), lf.fold_text(head)))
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


def build_cards(
    db_path, blueprint, today, top=CARD_ROWS, candidates=0, answers=None, todo=False, editions=None
):
    """(lines, report) of the topic cards for a blueprint from a library's database: a header
    line, then one card per decision point and tag whose guideline has rows that hold the
    point's words: {"subtopic", "point" (its place in the sub-topic, from 1), "decision" (the
    point's text), "tag", "rows": [the row's fields with "rank", "matched" and "text", as
    `library_format.card_row` makes them]}. `report` counts the points, the pairs of point and
    tag, and why a pair got no card: its guideline is not in the library (`no_document`, with
    the tags most cited), has no rows (`no_rows`), or no row holds the point's words
    (`no_match`).

    With `candidates` (issue #310) each pair is matched to that many rows, the candidates of the
    card pass (`docs/card-pass.md`; `card_candidates`, issue #339), and its card is what the model's answer kept of them
    (`answers`, the kept answers of kind "cards"; `settle_pair`, `choose_card`): the rows an earlier answer
    for the pair kept join its candidates (issue #339), so that asking it again can keep them;
    a pair without a current answer keeps the card its latest earlier answer made
    (`awaiting`), or else the rows the rank alone keeps, as without the pass. A pair whose
    answer found none or part has its candidates widened and is asked again (`widened`,
    issue #364). `report["pass"]` counts them. With `answers` None the cards are the candidates themselves,
    each with its `key`; with `todo`, those of the pairs without a current answer, each with
    the candidates to ask and their `key` (`card-todo`).

    `editions` ({tag key: newest tag}, `followed_editions`; issue #548): a pair whose tag a newer
    edition replaced is matched in that edition's document (none: `no_document`, the newest tag
    counted as missing), its card keeping the blueprint's `tag` and naming the edition
    (`edition`); `report["followed"]` counts those cards."""
    editions = editions or {}
    db = sqlite3.connect(db_path)
    try:
        by_tag, entries = {}, []
        for n, data in db.execute("select id, json from documents order by id"):
            doc = json.loads(data)
            entries.append(doc)
            for t in [doc.get("tag")] + list(doc.get("also") or []):
                if t:
                    by_tag.setdefault(tag_key(t), []).append(n)
        with_rows = {d for (d,) in db.execute("select distinct doc from rows")}
        columns = row_columns(db)
        cards, points, missing = [], set(), {}
        report = {"pairs": 0, "cards": 0, "no_document": 0, "no_rows": 0, "no_match": 0}
        followed = 0
        told = dict.fromkeys(CARD_PASS_COUNTS, 0) if candidates and answers is not None else None
        by_pair = answers_by_pair(answers) if candidates and answers else {}

        def card_lines(found, words):
            """The rows of a card as cards.jsonl writes them (`words` as `point_words`)."""
            rows = []
            for rowid, rank, matched in found:
                got = db.execute(
                    "select %s from rows where rowid = ?" % ", ".join(columns), (rowid,)
                ).fetchone()
                _, text, fields = lf.row_from_columns(columns, got)
                matched = [words[w] for w in matched]
                rows.append(lf.card_row(fields, text, rank=rank, matched=matched))
            return rows

        # a point's guidelines: those it cites and those its records link to it (issue #797)
        sources = lf.PointSources(entries, lambda tag: editions.get(tag_key(tag)))
        listed = [
            (sid, n, point, sources.guidelines("%s#%d" % (sid, n), tags))
            for sid, n, point, tags in blueprint_points(blueprint, every=True)
        ]
        listed = [x for x in listed if x[3]]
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
            ids = [k["row"] for k in answer["keep"]] or [r["id"] for r in rows]
            within = ", ".join(str(int(d)) for d in documents)
            have = {r["id"] for r in rows}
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
            have, seen, more = {r["id"] for r in rows}, set(), []
            for turn in itertools.zip_longest(near, mates, own):
                for x in turn:
                    if x is None or x[0] in seen:
                        continue
                    seen.add(x[0])
                    line = card_lines([x], words)[0]
                    if line["id"] not in have:
                        more.append(line)
                if len(more) >= CARD_WIDEN:
                    break
            if not more:
                return None
            rows = list(rows) + more[:CARD_WIDEN]
            want = [k["row"] for k in (seed or {}).get("keep", ())]
            want = [i for i in want if i not in {r["id"] for r in rows}]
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
                newest = editions.get(tag_key(tag))  # a replaced tag: its newest edition (#548)
                documents = by_tag.get(tag_key(newest or tag))
                if not documents:
                    report["no_document"] += 1
                    missing[newest or tag] = missing.get(newest or tag, 0) + 1
                    continue
                # of the documents under one tag, only those that may stand for it (#797)
                documents = [d for d in documents if d in with_rows and sources.gives_guidance(d)]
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
                if newest:
                    card = {k: v for k, v in card.items() if k != "rows"}
                    card.update(edition=newest, rows=rows)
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
                followed += 1 if newest else 0
                points.add((sid, n))
                cards.append(card)
    finally:
        db.close()
    if told is not None:
        report["pass"] = told
    if editions:
        report["followed"] = followed
    report["points"] = len({(sid, n) for sid, n, _, _ in listed})
    report["points_with_card"] = len(points)
    report["rows"] = sum(len(c["rows"]) for c in cards)
    report["missing_tags"] = dict(sorted(missing.items(), key=lambda x: (-x[1], x[0]))[:40])
    header = lf.cards_header(today)
    return [header] + cards, report


# The card pass (issue #310, `docs/card-pass.md`): a rank by words finds candidates, not
# answers (in #271's sample half the rows did not govern their point), so a model reads each
# point with its candidates and keeps only the rows that govern it, each with a one-line
# paraphrase, or none. Its answers are kept in the library folder (`_rows/_cards.ai.jsonl`,
# never in this repository), one line a pair, keyed by `card_key`: a pair whose point, tag or
# candidates changed is asked again. The file is read, and an answer's staleness judged, by
# evidence_rows.py's kept answers (kind "cards", issue #373: `kept_answers_of`).


def kept_answers_of():
    """evidence_rows.py, whose section of kept model answers reads the card pass's answers
    and holds the hashes its key and kept rows are named by (issue #373). The card pass reads
    rows, which only it makes: without it there is no card pass."""
    module = rows_module()
    if module is None:
        raise ImportError("%s is not beside evidence_index.py: the card pass needs it" % ROWS_FILE)
    return module


def card_answer_fits(answer, rows):
    """Whether a card pass's answer can stand for a pair with these candidate rows: it keeps
    only rows among them (an answer that names another row is `faulty`, and asked again;
    kind "cards" of the kept answers)."""
    if answer is None:
        return False
    return kept_answers_of().KINDS["cards"].why_stale(answer, {"rows": rows}) is None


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


def card_key(point, tag, rows):
    """16 hex that name a pair of the card pass: the point's text (without the tags it cites,
    case and spaces folded), the tag (as `tag_key`) and the candidate rows (their ids and the
    hash of their wording, in any order). A change to any of them asks the pair again."""
    body = " ".join(POINT_TAGS_RE.sub("", point or "").casefold().split())
    wording_hash = kept_answers_of().wording_hash
    rows = sorted("%s %s" % (r["id"], wording_hash(r["text"])) for r in rows)
    told = "\n".join([body, tag_key(tag)] + rows)
    return hashlib.sha256(told.encode("utf-8")).hexdigest()[:16]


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


def _answered_card(card, rows, answer):
    """The card an answer that fits `rows` makes: its kept rows in its order, each with its
    `paraphrase`, and `chosen_by` "model"; None when it kept none."""
    if not answer["keep"]:
        return None
    by_id = {r["id"]: r for r in rows}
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
    have = {r["id"] for r in base[0]}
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
    stands when there is one written after the answer that wanted more (or to them with the
    rows a later answer for the pair kept joined, `widen(..., seed)`, as `standing` does; an
    answer to them older than the one that wanted more does not stand, issue #448); else the
    pair is asked again with them, the latest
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
                # only an answer written after the one that asked to widen: an older one was
                # to an earlier question (a later line for the pair's own candidates, as a
                # correction is written, asks the wider ones again)
                if (
                    card_answer_fits(answer, rows)
                    and order[key] > order[found[2]]
                    and (best is None or order[key] > order[best[2]])
                ):
                    best = (answer, rows, key)
                ids = {r["id"] for r in rows}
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
        ids = {r["id"] for r in rows}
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
        held = {r["id"]: r for r in rows}
        # an answer that names its pair was found by the pair, not by the wording it was given:
        # a kept row read again since (its `row_sha` no longer the one copied) is left out, so
        # no paraphrase stands beside wording it was not written from
        named = answer_pair(seed) is not None
        keep = [
            k
            for k in seed["keep"]
            if k["row"] in held
            and (not named or kept_answers_of().card_row_holds(k, held[k["row"]]))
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


def card_todo(
    db_path, blueprint, answers, candidates=CARD_CANDIDATES, tags=(), limit=None, editions=None
):
    """The pairs of the card pass that have no current answer (`docs/card-pass.md`), the pairs
    of a guideline together: [{"key", "subtopic", "point", "decision", "tag", "candidates":
    [{"row", "row_sha", "page", "section", "context", "strength", "level", "text"}]}] (a field only where
    the row has it; `text` is the row's `expanded` wording where the build wrote one, which
    holds the whole wording with the abbreviations written out beside it)."""
    lines, _ = build_cards(
        db_path,
        blueprint,
        "",
        candidates=candidates,
        answers=answers,
        todo=True,
        editions=editions,
    )
    want = {tag_key(t) for t in tags or ()}
    wording_sha = kept_answers_of().wording_sha
    out = []
    for card in lines[1:]:
        if want and tag_key(card["tag"]) not in want:
            continue
        rows = []
        for r in card["rows"]:
            one = {"row": r["id"], "row_sha": wording_sha(r["text"]), "page": r["page"]}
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
    when this script writes its index or database in another form or screens its passages by
    another rule (SCREEN_VERSION), or `evidence_rows.py` beside it or the library's format
    (`library_format.py`) changes."""
    told = hashlib.sha256()
    told.update(("%d %d %d\n" % (INDEX_VERSION, lf.DB_VERSION, lf.FOLD_VERSION)).encode())
    told.update(("screen %d\n" % SCREEN_VERSION).encode())
    # the row parsers as they are now: a new family, or a parser that reads better, rebuilds
    rows_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ROWS_FILE)
    # and what mends a page's text (issue #823); and the library's format as it is now (ADR
    # 0029): a row that holds more rebuilds
    text_path = os.path.join(os.path.dirname(rows_path), TEXT_FILE)
    for path in (rows_path, text_path, lf.__file__):
        if os.path.isfile(path):
            with open(path, "rb") as f:
                told.update(hashlib.sha256(f.read()).hexdigest().encode() + b"\n")
    # a model's rows kept in the folder (issue #268): a new or changed one rebuilds
    kept = os.path.join(folder, lf.AI_FOLDER)
    for base, dirs, files in os.walk(kept):
        dirs.sort()
        for name in sorted(files):
            # the paraphrases (evidence_export.py) build nothing; the settled rows do (#358)
            # and so do the signs and corrections kept there (#823)
            if not name.endswith(lf.AI_SUFFIX) and name not in (lf.SETTLED_FILE,) + TEXT_KEPT:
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


def whole_text(whole, blocks, found, notes, as_read, doc, kept, told):
    """A PDF's passages `found` with what `whole` (evidence_text.py) adds to them (issue #823):
    each page's note on its doubtful signs and the corrections printed elsewhere for it, after
    the page's own. `told` gets the counts of both and the pages where running text is
    `missing`: in the PDF's own reading and in no passage."""
    printed = whole.raw_blocks([bare for _, bare in as_read], join_hyphens)
    signs = (kept.get("signs") or {}).get(doc.get("sha")) or []
    if signs:
        printed = whole.mend_blocks(printed, signs)[0]
    missing = whole.missing_text(
        printed,
        [(page_of(loc), text) for loc, text in found]
        + [(page, title) for page, title, _ in blocks if title and not opens_sentence(title)],
    )
    if missing:
        told["missing"] = [[page, words] for page, words in sorted(missing.items())]
    mine = (kept.get("corrections") or {}).get(doc.get("sha")) or []
    added, shown = whole.correction_passages(blocks, mine, [page for page, _ in as_read])
    if shown:
        told["corrections"] = shown
    added += [(page, "p. %d \u00b7 %s" % (page, whole.SIGNS_NOTE), text) for page, text in notes]
    if not added:
        return found
    out = [(page_of(loc) or 0, 0, n, loc, text) for n, (loc, text) in enumerate(found)]
    out += [(page, 1, n, loc, text) for n, (page, loc, text) in enumerate(added)]
    return [(loc, text) for _, _, _, loc, text in sorted(out)]


def page_of(locator):
    """The PDF page a passage's locator names ("p. 12 \u00b7 4.2 Oiling"), or None."""
    m = re.match(r"p\. (\d+)", locator or "")
    return int(m.group(1)) if m else None


def index_document(folder, rel, doc, n, module, kept, run=subprocess.run):
    """(doc, passages, rows, abbreviations) of one document of a library folder, the `n`th of
    the header: `doc` (its header entry, with its `sha`) with what its reading found, its
    passages as the index's lines, its rows' lines as the library holds them (`module`'s
    `read_guideline`, with the folder's `kept` answers, issue #372; none without `module`) and
    the database's `abbreviations` entries. The passages are screened (`screen_passages`: the
    document's `screen` holds the counts). The passages and the rows share one reading of the
    file (`module.Reading`, by `run`). What takes the build's time, one document at a time;
    `build_library` runs it for each document, in turn or several at once."""
    path = os.path.join(folder, rel)
    reading = module.Reading(run) if module is not None else None
    whole, as_read = text_module(), []
    lines_kept = (kept.get("text") or {}) if whole is not None else {}
    signs = (lines_kept.get("signs") or {}).get(doc.get("sha")) or []
    try:
        blocks = document_blocks(path, run, module, reading, as_read)
        told, notes, before = {}, [], blocks
        if signs:
            blocks, told["signs"], notes = whole.mend_blocks(blocks, signs)
        found, screen = screen_passages(passages(blocks))
        if as_read and whole is not None:
            found = whole_text(whole, before, found, notes, as_read, doc, lines_kept, told)
    except (OSError, ValueError) as e:
        doc["error"] = (str(e) or type(e).__name__)[:160]
        return doc, [], [], []
    if told:
        doc["text"] = told
    if screen:
        doc["screen"] = screen
    doc["passages"] = len(found)
    pages = max([b[0] for b in blocks if b[0]] or [0])
    if pages:
        doc["pages"] = pages
    if not found and screen.get("unreadable_dropped"):
        doc["error"] = "no readable text (its fonts have no mapping: it needs text recognition)"
    elif not found:
        doc["error"] = "no text found (a scanned PDF has none: it needs text recognition first)"
    flag = looks_wrong(doc, found)
    if flag:
        doc["flag"] = flag
    texts = [[n, locator, text] for locator, text in found]
    if module is None:
        return doc, texts, [], []
    garbled = {
        "flat_powers": sum(module.flat_powers(text) for _, text in found),
        "odd_signs": sum(module.odd_signs(text) for _, text in found),
    }
    lines, report = module.read_guideline(path, doc["tag"], kept, reading, doc["sha"], n)
    entries = report.pop("abbreviations")
    doc.update(report)
    if signs:  # after everything that is kept by a row's wording has been done by it
        mended = whole.mend_rows(lines, signs)
        if mended:
            doc["text"]["signs"]["rows"] = mended
    # a row keeps its wording (its answers are kept by it): one with a lost character is
    # counted, for the person to read on its page (issue #684)
    garbled["rows_lost"] = sum(1 for line in lines if lost_count(line[2]))
    garbled["rows_garbled"] = sum(
        1 for line in lines if module.flat_powers(line[2]) or module.odd_signs(line[2])
    )
    if any(garbled.values()):
        doc.setdefault("screen", {}).update((k, n) for k, n in garbled.items() if n)
    return doc, texts, lines, entries


_JOB = {}  # what every document of a build shares, for `_index_job` in a worker process


def _index_job(task):
    """`index_document` of one (rel, doc, n) in a worker process (`build_library`'s jobs)."""
    rel, doc, n = task
    return index_document(_JOB["folder"], rel, doc, n, _JOB["module"], _JOB["kept"])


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
    guidelines (`read_guideline` of `rows`: the evidence_rows module, by default the one beside
    this file; None: no rows), with the answers kept in the folder (`kept_answers`). A
    document that cannot be read is listed with its `error` and no passages; one that gave rows
    with `rows` (how many) and `rows_family`, and (issue #324)
    `abbrev` (how many legend, list and text entries were read), `rows_abbrev` and
    `rows_context` (counts, pages; no wording). `abbreviations_out`, a list, gets the database's
    `abbreviations` table: (doc, page, source, short, long). `jobs`: documents read at once,
    each in a process of its own (`index_document`); the index is the same as read in turn."""
    module = rows_module() if rows is False else rows
    kept, problems = module.kept_answers(folder) if module is not None else ({}, {})
    whole, text_problems = text_module(), []
    if whole is not None:
        kept = dict(kept)
        kept["text"], text_problems = whole.kept_lines(os.path.join(folder, lf.AI_FOLDER))
    settled, settled_problems = kept.get("settled") or {}, problems.get("settled") or []
    listed, ignore, dated = {}, [], False
    manifest = os.path.join(folder, MANIFEST)
    if os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as f:
            told = json.load(f)
        for d in told.get("documents") or []:
            if isinstance(d, dict) and d.get("file"):
                listed[str(d["file"]).replace(os.sep, "/")] = d
        ignore = [str(p) for p in told.get("ignore") or []]
        dated = bool(told.get(lf.RECORDS_MARK))
    recorded = {d["sha"]: d for d in listed.values() if isinstance(d.get("sha"), str)}
    # the documents in their order, each file once (by its hash): what is to be read, and the
    # second copies of a file, put on the first's entry once it has been read
    documents, tasks, copies, by_sha = [], [], [], {}
    # of two copies of a file, the one its record names comes first (#797)
    files = sorted(library_files(folder, ignore), key=lambda x: not listed.get(x, {}).get("sha"))
    for rel in files:
        told = listed.get(rel, {})
        name = os.path.splitext(os.path.basename(rel))[0]
        # a file named after the guideline tag ("ESC AF 2024.pdf") needs no entry in the list
        year, tag = lf.document_tag(rel, told)
        doc = {
            "tag": tag,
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
        lf.record_onto(doc, recorded.get(doc["sha"], told), dated)  # type and links (#797)
        first = by_sha.get(doc["sha"])
        if first is not None:  # one document under two tags: indexed once, found by either
            copies.append((first, doc["tag"], rel))
            continue
        by_sha[doc["sha"]] = len(documents)
        tasks.append((rel, doc, len(documents)))
        documents.append(doc)
    pool = None
    if jobs > 1 and len(tasks) > 1 and run is subprocess.run and rows is False:
        _JOB.update(folder=folder, module=module, kept=kept)
        pool = _forked_pool(min(jobs, len(tasks)))
    if pool is None:
        done = (index_document(folder, r, d, n, module, kept, run) for r, d, n in tasks)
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
    if whole is None:
        header["text_note"] = "%s is not beside evidence_index.py: no signs mended" % TEXT_FILE
    else:
        header["text"] = {
            "problems": text_problems[:20],
            # PDFs no one has looked at for signs that the text lacks (sign_survey.py)
            "unsurveyed": sorted(
                d["file"]
                for d in documents
                if d["file"].lower().endswith(".pdf")
                and d.get("sha") not in kept["text"]["surveyed"]
            ),
        }
    if module is None:
        header["rows_note"] = "%s is not beside evidence_index.py: no rows" % ROWS_FILE
    else:
        header["rows_abbrev_answers"] = {
            k: {"read": len(kept[k]), "problems": len(problems[k])} for k in ("abbr", "context")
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
    if lf.LIBRARY_TYPES.get(doc.get("type"), 1) > 1:  # an article is short (issue #797)
        return None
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


TITLE_NOTE_RE = re.compile(r"<sup>[^\w<]*</sup>|<sup\s*/>", re.I)  # a title's footnote marks
TITLE_TAG_RE = re.compile(
    r"</?(?:i|b|u|em|strong|sub|sup|sc|italic|bold|underline|span)(?:\s[^<>]*)?/?>", re.I
)


def title_text(title):
    """A title as Europe PMC gives it, without its markup ("<i>Widgetia</i>", "H<sub>2</sub>",
    a footnote's mark raised after it): as it is shown and as `expect` words are looked for."""
    text = TITLE_NOTE_RE.sub("", html.unescape(str(title or "")))
    return " ".join(TITLE_TAG_RE.sub("", text).split())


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
        title = title_text(r.get("title"))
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


def no_answer(error):
    """Whether a source's failure is Europe PMC not answering (a dropped or slow connection, a
    busy server, a page that is not its JSON), not an answer about the source (HTTP 404)."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return isinstance(error, (OSError, json.JSONDecodeError))


def kept_document(source, previous, licences):
    """(document, [[locator, text]]) of the build before (`previous`: its header and rows) for a
    source that gave no answer this time, or None: the same tag and identifiers (a source
    corrected since is another one), a title that holds its `expect` words, and any text under a
    licence this build allows. `kept_from` is the day of the build that read it."""
    header, rows = previous
    for n, doc in enumerate(header["documents"]):
        if doc.get("tag") != source.get("tag"):
            continue
        # no answer then either, and nothing kept from before it: there is nothing to keep
        if doc.get("error") and doc.get("unanswered") and not doc.get("kept_from"):
            continue
        if any(source.get(k) and source[k] != doc.get(k) for k in ("doi", "pmcid")):
            continue
        if any(
            fold(w) not in fold(title_text(doc.get("title"))) for w in source.get("expect") or []
        ):
            continue
        if doc.get("passages") and doc.get("licence") not in licences:
            continue
        return (
            dict(doc, kept_from=doc.get("kept_from") or header.get("built"), unanswered=True),
            [r[1:3] for r in rows if r[0] == n],
        )
    return None


def ask_europe_pmc(source, doc, get, pause, sleep, licences):
    """What Europe PMC says of one source, written into its `doc`; returns its passages. Its
    text is kept only under a licence of `licences`, and only when the record's title holds
    every word of the source's `expect`. Raises OSError or ValueError when it cannot be asked."""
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
        return []
    title = title_text(record.get("title"))
    missing = [w for w in source.get("expect") or [] if fold(w) not in fold(title)]
    if missing:
        doc["error"] = "another paper by its title (%s): %s" % (", ".join(missing), title[:90])
        return []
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
        return []
    if not doc["pmcid"]:
        doc["error"] = "no full text at Europe PMC"
        return []
    found = passages(jats_blocks(get("%s/%s/fullTextXML" % (EUROPE_PMC, doc["pmcid"]))))
    sleep(pause)
    return found


def build_open(
    sources,
    get,
    today,
    pause=0.0,
    sleep=time.sleep,
    licences=OPEN_LICENCES,
    until=None,
    log=None,
    previous=None,
):
    """(header, rows) of the open-text index for `sources`. Each is listed with what Europe PMC
    says of it (`ask_europe_pmc`: whose text is kept, and that a wrong identifier does not put
    another paper under the tag). A source with neither a doi nor a pmcid is looked for by those
    words and its year (`find_record`), and listed as `resolved` by search. A source that gives
    no answer (`no_answer`) is marked `unanswered` and asked once more after the others; one
    still without an answer is listed as the build before had it (`previous`, `kept_document`),
    so that a bad day at Europe PMC takes no text out of the index. A source whose text the
    build before had and this one has not, for whatever reason, is marked `text_lost`."""
    documents = [None] * len(sources)
    texts = [[] for _ in sources]

    def ask(n):
        source = sources[n]
        doc = documents[n] = {
            "tag": source.get("tag"),
            "title": source.get("title"),
            "year": source.get("year"),
            "url": None,
            "licence": None,
            "doi": source.get("doi"),
            "pmcid": source.get("pmcid"),
            "passages": 0,
        }
        if until is not None and time.time() > until:
            doc.update(error="not asked: the build's time ran out", unanswered=True)
            return
        try:
            texts[n] = ask_europe_pmc(source, doc, get, pause, sleep, licences)
        except (OSError, ValueError) as e:
            doc["error"] = (str(e) or type(e).__name__)[:160]
            if no_answer(e):
                doc["unanswered"] = True
        doc["passages"] = len(texts[n])
        if log:
            log("%s: %s" % (doc["tag"] or doc["pmcid"], doc.get("error") or doc["licence"]))

    for n in range(len(sources)):
        ask(n)
    for n in [n for n, doc in enumerate(documents) if doc.get("unanswered")]:
        if until is not None and time.time() > until:
            break
        ask(n)
    for n, doc in enumerate(documents):
        kept = kept_document(sources[n], previous, licences) if previous else None
        if doc.get("unanswered") and kept:
            documents[n], texts[n] = kept
    had = {d.get("tag") for d in previous[0]["documents"] if d.get("passages")} if previous else ()
    for doc in documents:
        if doc["tag"] in had and not doc["passages"]:
            doc["text_lost"] = True
    rows = [[n, locator, text] for n, found in enumerate(texts) for locator, text in found]
    return header_of("open", today, documents), rows


KEPT_DAYS = 60  # days a source may go on with an earlier build's text before someone is told


def publish_check(header, previous=None):
    """What an open build says of its own publishing, for the workflow: {"problems": [why it must
    not replace the build before], "text_before": sources with text in `previous` (None: no
    earlier build was read), "text_lost": [their tags that have none now], "kept_old": [tags
    whose text is from a build over KEPT_DAYS days old]}. Europe PMC giving no answer is no
    problem by itself: the source keeps what it had, or, new on the list, waits. A problem is
    an index without any text; more than a tenth of the sources with text (and more than
    one) without it now, though Europe PMC answered (an empty result on a bad day reads as "not
    found"); or, with no earlier build to keep anything from, half the sources unanswered."""
    docs, problems = header["documents"], []
    before = sum(1 for d in previous[0]["documents"] if d.get("passages")) if previous else None
    lost = [d["tag"] for d in docs if d.get("text_lost")]
    if not any(d["passages"] for d in docs):
        problems.append("no source has its text")
    if before is None and 2 * sum(1 for d in docs if d.get("unanswered")) > len(docs):
        problems.append("Europe PMC did not answer for half the sources, and no earlier build")
    if before is not None and len(lost) > max(1, before // 10):
        problems.append(
            "%d of %d sources lost their text (if it is gone for good, correct the sources list)"
            % (len(lost), before)
        )
    today = dt.date.fromisoformat(header["built"])
    old = []
    for d in docs:
        try:
            since = dt.date.fromisoformat(str(d.get("kept_from") or header["built"]))
        except ValueError:
            continue
        if d["passages"] and (today - since).days > KEPT_DAYS:
            old.append(d["tag"])
    return {"problems": problems, "text_before": before, "text_lost": lost, "kept_old": old}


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


def screen_summary(docs, shared):
    """What the build's screen found in a library (issues #684 to #686), for the summary:
    (`screen`, the entries it adds to `check`, how many it found before the cut to CHECK_LISTED
    of a kind). `screen`: the characters lost at extraction
    (`lost`: documents, passages, characters, how many directly before a number, and the rows
    that hold one), the unreadable passages left out per document, those kept without their
    unreadable part (`unreadable_cut`, where there are any), the repeats left out, the figures that
    read as another (`garbled`), the short passages kept. `check` gets a document
    with CHECK_LOST or more lost characters before a number, unreadable passages, a power of ten
    read flat, CHECK_SIGNS odd signs or a row with any of these; a document with a guideline tag and no
    year; and each pair of `shared` (`shared_passages`). Counts and file names, never wording."""
    told = [(d, d["screen"]) for d in docs if d.get("screen")]
    lost = [(d, s["lost"]) for d, s in told if s.get("lost")]
    screen = {
        "lost": {
            "documents": len(lost),
            "passages": sum(c["passages"] for _, c in lost),
            "characters": sum(c["characters"] for _, c in lost),
            "before_number": sum(c["before_number"] for _, c in lost),
            "rows": sum(s.get("rows_lost", 0) for _, s in told),
        },
        "unreadable_dropped": {
            "passages": sum(s.get("unreadable_dropped", 0) for _, s in told),
            "documents": [
                {"document": d.get("file"), "passages": s["unreadable_dropped"]}
                for d, s in told
                if s.get("unreadable_dropped")
            ],
        },
        "repeats_dropped": sum(s.get("repeats_dropped", 0) for _, s in told),
        # figures that read as another: a power of ten without its exponent raised, a sign as
        # another character (evidence_rows.py's `flat_powers`, `odd_signs`)
        "garbled": {
            "documents": sum(1 for _, s in told if s.get("flat_powers") or s.get("odd_signs")),
            "powers": sum(s.get("flat_powers", 0) for _, s in told),
            "signs": sum(s.get("odd_signs", 0) for _, s in told),
            "rows": sum(s.get("rows_garbled", 0) for _, s in told),
        },
        "short": sum(s.get("short", 0) for _, s in told),
    }
    cut = sum(s.get("unreadable_cut", 0) for _, s in told)
    if cut:
        screen["unreadable_cut"] = cut
    listed = []
    for d, s in told:
        c = s.get("lost") or {}
        why = []
        if c.get("before_number", 0) >= CHECK_LOST:
            why.append(
                "%d characters lost at extraction in %d passages, %d directly before a number "
                "(each reads as the mark U+FFFD: the sign is on the page, not in the passage)"
                % (c["characters"], c["passages"], c["before_number"])
            )
        if s.get("unreadable_dropped"):
            why.append("%d unreadable passages left out" % s["unreadable_dropped"])
        if s.get("unreadable_cut"):
            why.append("%d passages kept without their unreadable part" % s["unreadable_cut"])
        if s.get("flat_powers"):
            why.append(
                "%d powers of ten read without their exponent raised (10 and a small 9 as 109)"
                % s["flat_powers"]
            )
        if s.get("odd_signs", 0) >= CHECK_SIGNS:
            why.append("%d signs read as another character of their font" % s["odd_signs"])
        if s.get("rows_garbled"):
            why.append("%d rows hold such a figure" % s["rows_garbled"])
        if s.get("rows_lost"):
            why.append("%d rows hold a lost character" % s["rows_lost"])
        if why:
            listed.append((-c.get("before_number", 0), d.get("file") or "", "; ".join(why)))
    check = [{"document": name, "why": why} for _, name, why in sorted(listed)]
    years = [
        {
            "document": d.get("file"),
            "why": "a guideline tag and no year: give the year in the file's name or in "
            + MANIFEST,
        }
        for d in docs
        if d.get("tag") and d.get("year") is None
    ]
    pairs = [
        {
            "document": pair["documents"][0],
            "with": pair["documents"][1],
            "why": "they share %d of their long passages (of %d and %d): one document held "
            "twice, or two editions?" % ((pair["shared"],) + tuple(pair["long"])),
        }
        for pair in shared
    ]
    kinds = ((check, CHECK_LISTED), (years, CHECK_LISTED), (pairs, SHARED_LISTED))
    found = sum(len(of) for of, _ in kinds)
    return screen, [entry for of, most in kinds for entry in of[:most]], found


def summary(header, lines, out, data):
    docs = header["documents"]
    rows, recs = split_lines(lines)
    families = {}
    for d in docs:
        if d.get("rows"):
            f = families.setdefault(d["rows_family"], {"documents": 0, "rows": 0})
            f["documents"] += 1
            f["rows"] += d["rows"]
    flagged = [
        {
            "document": d.get("file"),
            "why": "; ".join(d[k] for k in ("flag", "checked_error") if d.get(k)),
        }
        for d in docs
        if d.get("flag") or d.get("checked_error")
    ]
    # those without an answer first: the others are the same every week
    absent = sorted((d for d in docs if d.get("error")), key=lambda d: not d.get("unanswered"))
    said = {
        "ok": True,
        # a library's summary is pushed with its index: the file's name, not the path of the
        # session that built it (issue #686)
        "out": os.path.basename(out) if header["source"] == "personal" else out,
        "source": header["source"],
        "built": header["built"],
        "documents": len(docs),
        "indexed": sum(1 for d in docs if d["passages"]),
        "passages": len(rows),
        "bytes": len(data),
        "not_indexed": [
            {"document": d.get("file") or d.get("tag") or d.get("doi"), "why": d["error"]}
            for d in absent[:NOT_INDEXED_LISTED]
        ],
        # all of them; `not_indexed` lists the first NOT_INDEXED_LISTED, an open build's
        # --report every one
        "not_indexed_count": len(absent),
        # sources Europe PMC gave no answer for (`no_answer`, or the build's time ran out), and
        # those of them listed as an earlier build had them
        "unanswered": sum(1 for d in docs if d.get("unanswered")),
        "kept": sum(1 for d in docs if d.get("kept_from")),
        "check": flagged[:CHECK_LISTED],
        # files the person said are the full document (issue #285), while their hash holds
        "checked": [d.get("file") for d in docs if d.get("checked")][:60],
        "licences": _count(
            d.get("licence") or "none on record" for d in docs if d.get("doi") or d.get("pmcid")
        ),
    }
    if header["source"] == "personal":
        said["shared_passages"] = shared_passages(docs, rows)
        said["screen"], more, found = screen_summary(docs, said["shared_passages"])
        said["check"] += more
        # all that was found; `check` lists at most CHECK_LISTED of a kind, and
        # `check_not_listed` says how many it leaves out
        said["check_count"] = len(flagged) + found
        if said["check_count"] > len(said["check"]):
            said["check_not_listed"] = said["check_count"] - len(said["check"])
        del said["shared_passages"][SHARED_LISTED:]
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
        # one recommendation read as rows that each repeat its lead-in with one part (issue
        # #424): counts and pages, never the wording; the rows are disputed ("parts")
        said["rows_parts"] = [
            dict({"document": d.get("file")}, **d["rows_parts"])
            for d in docs
            if d.get("rows_parts")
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
        said.update(text_summary(header))
        said.update(settled_summary(header))
        said.update(abbrev_summary(header))
    return said


def text_summary(header):
    """Issue #823: `text`, what was done to make the documents' text whole: the signs (`mended`,
    already `right`, `marked` in place or `noted` on their page as doubtful, `left`, `overlapped`,
    `clashed`, `rows` changed), the corrections shown with the page they change (`corrections`: per document the
    pages, [page, printed on]; `unplaced`: pages of a notice that names no page the build could
    find, to read and add to `_rows/_corrections.jsonl`), the pages where running text of the
    PDF is in no passage (`missing`: per document [page, words]), the PDFs not yet looked at for
    signs, and the problems of the two files. File names, pages and counts only."""
    if header.get("text_note"):
        return {"text_note": header["text_note"]}
    if not header.get("text"):
        return {}
    docs = [d for d in header["documents"] if d.get("text")]
    signs = {}
    for d in docs:
        for k, n in (d["text"].get("signs") or {}).items():
            signs[k] = signs.get(k, 0) + n

    def of(key):
        return [
            {"document": d.get("file"), "pages": d["text"][key]} for d in docs if d["text"].get(key)
        ]

    notices = [(d, d["text"]["corrections"]) for d in docs if d["text"].get("corrections")]
    unsurveyed = header["text"]["unsurveyed"]
    return {
        "text": {
            "signs": dict(sorted(signs.items())),
            "corrections": [
                {"document": d.get("file"), "pages": c["shown"]}
                for d, c in notices
                if c.get("shown")
            ],
            "unplaced": [
                {"document": d.get("file"), "pages": c["unplaced"]}
                for d, c in notices
                if c.get("unplaced")
            ],
            "missing": of("missing"),
            "unsurveyed": len(unsurveyed),
            "unsurveyed_first": unsurveyed[:20],
            "problems": header["text"]["problems"],
        }
    }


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
    read for it yet). Counts, pages and names only, never wording."""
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
    year, licence, passages, identifier, title, and why its text is not there (or from which
    build it is kept)."""
    lines = ["tag\tyear\tlicence\tpassages\tidentifier\ttitle\treason"]
    for d in header["documents"]:
        why = [d.get("error"), d.get("kept_from") and "kept from the build of %s" % d["kept_from"]]
        lines.append(
            "\t".join(
                str(x if x is not None else "")
                for x in (
                    d.get("tag"),
                    d.get("year"),
                    d.get("licence"),
                    d.get("passages"),
                    d.get("doi") or d.get("pmcid"),
                    d.get("title"),
                    "; ".join(x for x in why if x),
                )
            )
        )
    return "\n".join(lines) + "\n"


SUMMARY_FILE = "summary.json"


def _gunzip(path):
    """A gzip file's bytes read to its end, as `gzip -t` reads it; ValueError when damaged."""
    try:
        with gzip.open(path, "rb") as f:
            return f.read()
    except (OSError, EOFError, zlib.error) as e:
        raise ValueError("%s: %s" % (type(e).__name__, e)) from e


def _db_counts(path, fts):
    """(problems, counts) of a library database: SQLite's integrity check, each full-text
    index's own (with `fts`), and how many documents, passages and rows it holds."""
    problems, counts = [], {}
    db = sqlite3.connect(path)
    try:
        said = [r[0] for r in db.execute("pragma integrity_check")]
        if said != ["ok"]:
            problems.append("integrity_check: %s" % "; ".join(str(x) for x in said[:3]))
        for table in ("passages_fts", "rows_fts") if fts else ():
            db.execute("insert into %s(%s) values('integrity-check')" % (table, table))
        for table in ("documents", "passages", "rows"):
            counts[table] = db.execute("select count(*) from %s" % table).fetchone()[0]
        meta = dict(db.execute("select key, value from meta"))
        for key in ("passages", "rows"):
            if str(meta.get(key)) != str(counts[key]):
                problems.append(
                    "meta says %s %s, the table holds %d" % (meta.get(key), key, counts[key])
                )
    except sqlite3.Error as e:
        problems.append("%s: %s" % (type(e).__name__, e))
    finally:
        db.close()
    return problems, counts


def verify_files(folder):
    """The files of a built library in `folder`, checked before they are pushed (issue #686):
    {"ok", "problems", "notes", "files": {name: bytes}, "counts"}. `summary.json` is a build's
    (not "unchanged"); the lines file reads to its end, each line JSON; the database (packed as
    `library.db.gz` where it is there, else `library.db`) unpacks, passes SQLite's integrity
    check and its full-text indexes theirs; the cards file reads where the summary names cards;
    and the documents, passages and rows of the summary, the lines and the database agree. A
    packed database over BIG_DB is a note, one of REFUSED_DB a problem. The files are only
    read: the database is checked in a copy."""
    problems, notes, files, counts = [], [], {}, {}

    def at(name):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            files[name] = os.path.getsize(path)
            return path
        return None

    said = {}
    path = at(SUMMARY_FILE)
    if path is None:
        problems.append("%s: not there" % SUMMARY_FILE)
    else:
        try:
            with open(path, encoding="utf-8") as f:
                said = json.load(f)
        except (OSError, ValueError) as e:
            problems.append("%s: %s" % (SUMMARY_FILE, e))
        if not isinstance(said, dict) or not said.get("ok") or said.get("unchanged"):
            problems.append("%s: not the summary of a build" % SUMMARY_FILE)
            said = {}
    for key in ("documents", "passages", "rows"):
        if isinstance(said.get(key), int):
            counts.setdefault("summary", {})[key] = said[key]
    path = at(lf.LINES_FILE)
    if path is None:
        problems.append("%s: not there" % lf.LINES_FILE)
    else:
        try:
            _gunzip(path)
            with open(path, "rb") as f:
                header, lines = read_index(f.read())
            texts, recs = split_lines(lines)
            counts["lines"] = {
                "documents": len(header["documents"]),
                "passages": len(texts),
                "rows": len(recs),
            }
        except (ValueError, KeyError, TypeError) as e:
            problems.append("%s: %s" % (lf.LINES_FILE, str(e)[:160]))
    packed, plain = at(lf.DB_FILE + ".gz"), at(lf.DB_FILE)
    if packed is None and plain is None:
        problems.append("%s: not there, packed or plain" % lf.DB_FILE)
    else:
        scratch = tempfile.mkdtemp(prefix="evidence-verify-")
        try:
            copy = os.path.join(scratch, lf.DB_FILE)
            if packed is not None:
                size = files[lf.DB_FILE + ".gz"]
                if size >= REFUSED_DB:
                    problems.append("%s.gz: %d bytes, GitHub refuses 100 MB" % (lf.DB_FILE, size))
                elif size > BIG_DB:
                    notes.append("%s.gz: %d bytes, GitHub warns at 50 MB" % (lf.DB_FILE, size))
                with open(copy, "wb") as f:
                    f.write(_gunzip(packed))
            else:
                shutil.copyfile(plain, copy)
            fts = has_fts5()
            if not fts:
                notes.append("this Python's sqlite3 has no FTS5: the full-text indexes unchecked")
            found, counts["db"] = _db_counts(copy, fts)
            problems += ["%s: %s" % (lf.DB_FILE, x) for x in found]
        except ValueError as e:
            problems.append("%s.gz: %s" % (lf.DB_FILE, str(e)[:160]))
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
    path = at(lf.CARDS_FILE)
    told = said.get("cards") if isinstance(said.get("cards"), dict) else None
    if told is not None and path is None:
        problems.append("%s: not there, and the summary names cards" % lf.CARDS_FILE)
    elif path is not None:
        try:
            cards = lf.read_cards_file(path)[1]
            counts["cards"] = len(cards)
            if told is not None and told.get("cards") != len(cards):
                problems.append(
                    "%s: %d cards, the summary says %s"
                    % (lf.CARDS_FILE, len(cards), told.get("cards"))
                )
        except (OSError, EOFError, ValueError) as e:
            problems.append("%s: %s" % (lf.CARDS_FILE, str(e)[:160]))
    for where in ("lines", "db"):
        for key, n in sorted((counts.get(where) or {}).items()):
            want = (counts.get("summary") or {}).get(key)
            if want is not None and want != n:
                problems.append(
                    "%s: the summary says %d, the %s holds %d"
                    % (key, want, "database" if where == "db" else "lines file", n)
                )
    return {
        "ok": not problems,
        "problems": problems,
        "notes": notes,
        "files": files,
        "counts": counts,
    }


BANK_HELP = (
    "a clone of the claims bank: the topic cards follow the owner's rows in its successors.json "
    "too (issue #548)"
)


def main_card_pass(args):
    """`cards`: the topic cards written again from a built database with the card pass's
    answers, without building the library (its summary as the build's `cards`). `card-todo`: the
    pairs to ask, as JSON lines to stdout or, with --chunk, files of that many pairs in
    --out-dir; how many pairs and candidate rows, and about how many tokens, to stderr."""
    if not os.path.isfile(args.db):
        print(json.dumps({"ok": False, "error": "%s is not a file" % args.db}))
        return 1
    if rows_module() is None:  # it reads the card pass's answers (issue #373)
        print(json.dumps({"ok": False, "error": "%s is not beside evidence_index.py" % ROWS_FILE}))
        return 1
    if not has_fts5():  # the cards are matched by full-text search, as the build makes them
        print(json.dumps({"ok": False, "error": "this Python's sqlite3 has no FTS5"}))
        return 1
    bp = blueprint_path(args.blueprint)
    if not bp:
        print(json.dumps({"ok": False, "error": "no blueprint: give --blueprint"}))
        return 1
    try:
        editions, editions_note = followed_editions(args.bank)
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    with open(bp, encoding="utf-8") as f:
        blueprint = json.load(f)
    folder = os.path.dirname(os.path.dirname(os.path.abspath(args.db)))
    path = args.answers or os.path.join(folder, lf.AI_FOLDER, lf.CARD_ANSWERS)
    answers = kept_answers_of().answers(folder, "cards", path)
    problems = answers.problems
    if args.command == "cards":
        today = args.today or dt.date.today().isoformat()
        lines, said = build_cards(
            args.db,
            blueprint,
            today,
            args.card_rows,
            args.card_candidates,
            answers,
            False,
            editions,
        )
        if editions_note:
            said["editions_note"] = editions_note
        lines[0]["blueprint"] = file_sha(bp)
        out = args.out or os.path.join(os.path.dirname(args.db) or ".", lf.CARDS_FILE)
        said["out"], said["bytes"] = out, write_cards(out, lines)
        if args.card_candidates:
            said["pass"].update(answers=len(answers), problems=problems[:20])
        print(json.dumps(dict({"ok": True}, **said), ensure_ascii=False))
        return 0
    found = card_todo(
        args.db, blueprint, answers, args.card_candidates, args.tag, args.limit, editions
    )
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
    s.add_argument("--bank", help=BANK_HELP)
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
    s.add_argument("--previous", help="the build before: what a source without an answer keeps")
    s.add_argument("--report")
    for p in sub.choices.values():
        p.add_argument("--out", required=True)
        p.add_argument("--today")
    s = sub.add_parser("verify")  # the built files, before they are pushed (issue #686)
    s.add_argument(
        "folder", help="holds summary.json, library.jsonl.gz, library.db(.gz), cards.jsonl"
    )
    for name in ("cards", "card-todo"):  # the card pass (issue #310), from a built database
        s = sub.add_parser(name)
        s.add_argument("db", help="the library's database (_index/library.db)")
        s.add_argument("--blueprint")
        s.add_argument(
            "--answers", help="default: _rows/%s of the library folder" % lf.CARD_ANSWERS
        )
        s.add_argument("--card-rows", type=int, default=CARD_ROWS)
        s.add_argument("--card-candidates", type=int, default=CARD_CANDIDATES)
        s.add_argument("--bank", help=BANK_HELP)
    s.add_argument("--tag", action="append", default=[], help="only this guideline (repeatable)")
    s.add_argument("--limit", type=int)
    s.add_argument("--chunk", type=int, help="pairs a file, into --out-dir")
    s.add_argument("--out-dir", help="with --chunk: card-todo-01.jsonl, … here")
    sub.choices["cards"].add_argument("--out", help="default: cards.jsonl beside the database")
    sub.choices["cards"].add_argument("--today")
    args = ap.parse_args(argv)
    if args.command in ("cards", "card-todo"):
        return main_card_pass(args)
    if args.command == "verify":
        said = verify_files(args.folder)
        print(json.dumps(said, ensure_ascii=False))
        return 0 if said["ok"] else 1
    today = args.today or dt.date.today().isoformat()
    if args.command == "library":
        if not os.path.isdir(args.folder):
            print(json.dumps({"ok": False, "error": "%s is not a folder" % args.folder}))
            return 1
        mark, now = args.out + ".fingerprint", library_fingerprint(args.folder)
        bp = None if args.no_cards or args.no_db else blueprint_path(args.blueprint)
        editions, editions_note = {}, None
        if bp:  # a changed blueprint makes new cards, so it rebuilds too
            now += " cards:%s" % file_sha(bp)
            try:  # and so does a newly followed edition (#548)
                editions, editions_note = followed_editions(args.bank)
            except ValueError as e:
                print(json.dumps({"ok": False, "error": str(e)}))
                return 1
            now += editions_mark(editions)
        if args.if_changed and os.path.exists(args.out) and os.path.exists(mark):
            with open(mark, encoding="utf-8") as f:
                if f.read().strip() == now:
                    print(
                        json.dumps(
                            {"ok": True, "unchanged": True, "out": os.path.basename(args.out)}
                        )
                    )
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

        previous = None
        if args.previous:
            try:
                with open(args.previous, "rb") as f:
                    previous = read_index(f.read())
                previous[0]["documents"][:0], previous[0]["built"]  # an index has both
            except (
                OSError,
                ValueError,
                EOFError,
                IndexError,
                KeyError,
                TypeError,
                zlib.error,
            ) as e:  # going on without it would drop what only it holds
                error = "the build before was not read (%s): nothing built" % e
                print(json.dumps({"ok": False, "error": error}))
                return 1

        header, rows = build_open(
            sources,
            get,
            today,
            pause=args.pause,
            licences=allowed,
            until=time.time() + 60 * args.minutes,
            log=log,
            previous=previous,
        )
        if args.report:
            with open(args.report, "w", encoding="utf-8") as f:
                f.write(report(header))
    data = pack(header, rows)
    with open(args.out, "wb") as f:
        f.write(data)
    said = summary(header, rows, args.out, data)
    if args.command == "open":
        said["publish"] = publish_check(header, previous)
    if args.command == "library":
        with open(mark, "w", encoding="utf-8") as f:
            f.write(now + "\n")
    if args.command == "library" and not args.no_db:
        db = args.db or re.sub(r"(\.jsonl)?(\.gz)?$", "", args.out) + ".db"
        if has_fts5():
            said["db"], said["db_bytes"] = os.path.basename(db), write_db(db, header, rows, kept)
            if bp and rows_module() is not None:
                with open(bp, encoding="utf-8") as f:
                    blueprint = json.load(f)
                answers = kept_answers_of().answers(args.folder, "cards")
                problems = answers.problems
                lines, said["cards"] = build_cards(
                    db,
                    blueprint,
                    today,
                    args.card_rows,
                    args.card_candidates,
                    answers,
                    editions=editions,
                )
                if editions_note:
                    said["cards"]["editions_note"] = editions_note
                if args.card_candidates:
                    said["cards"]["pass"].update(answers=len(answers), problems=problems[:20])
                lines[0]["blueprint"] = file_sha(bp)
                out = args.cards or os.path.join(os.path.dirname(args.out) or ".", lf.CARDS_FILE)
                said["cards"]["bytes"] = write_cards(out, lines)
                said["cards"]["out"] = os.path.basename(out)
            elif bp:  # passages alone: no rows, so no card to make
                said["cards_note"] = (
                    "%s is not beside evidence_index.py: no rows, no topic cards" % (ROWS_FILE)
                )
            elif not args.no_cards:
                said["cards_note"] = "no blueprint.json beside evidence_index.py: no topic cards"
        else:
            said["db"] = None
            said["db_note"] = "this Python's sqlite3 has no FTS5: only the index file is written"
    print(json.dumps(said, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
