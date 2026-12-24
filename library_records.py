#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""One record for each document of a library folder (issue #797, ADR 0046): what kind of document
it is, what it is called, and which sub-topics and decision points it answers. Part of "update
the library" (`docs/tasks/library-update.md`). Nothing here ships with the plugin. No file is
renamed or moved here.

    python3 library_records.py update FOLDER [--blueprint blueprint.json] [--seconds 120]
                                      [--pubmed answers.json] [--today YYYY-MM-DD] [--bank BANK]
        Run it, answer what it asks, run it again, until `to_read` is 0. Each run goes on from
        where the last one stopped, and one with nothing new changes no file. It stops by itself
        after --seconds (`left` says how many documents wait) so that a shell with a time limit
        can run it.
        - The first run in a folder: a document the last built index (`_index/library.db`) holds
          under a tag the blueprint cites is a guideline or product text, with no re-typing.
          Every other document, and every file added later whatever its name, is recognised.
        - Recognising takes two witnesses: PubMed's publication type, and a reader (the session)
          of the first pages. `FOLDER/_records/ask.jsonl` holds a line for each document to read
          (its first pages, what PubMed says, the sub-topics whose words it shares);
          `FOLDER/_records/blueprint.txt` every sub-topic and the cited tags with no document.
          The reader appends a line for each to `FOLDER/_records/answers.jsonl`:
            {"sha": "...", "type": "review", "title": "...", "authors": ["Smith J"],
             "year": 2024, "journal": "...", "journal_short": "AJKD", "short": "Potassium
             disorders", "tag": null, "specialty": "RENAL", "subtopics": ["RENAL-01a"],
             "points": ["RENAL-01a#2"]}
          `type` is one of the six or null (cannot be told); `title` the document's own, whole, with
          its subtitle: PubMed's record of an identifier on the page counts only under it; `tag`,
          for a guideline or product text, its tag as the blueprint writes tags.
        - Where the two disagree, or neither says, the document gets the type of lower trust and
          is `unclear`; so is a guideline whose first pages hold no word of one, and a document
          PubMed could not be asked about (asked again at the next run).
        - `--pubmed` gives PubMed's answers from a file instead of the network: {"doi:...",
          "pmid:..." or "title:...": the document's esummary record, or null for no such record}.
          `FOLDER/_records/pubmed_todo.json` lists the keys that still wait.

    python3 library_records.py set FOLDER --file FILE [--type TYPE] [--specialty CARD] [--tag TAG]
                                   [--link ID ...] [--unlink ID ...]
        The owner's word on one document. It stands above both witnesses.

    python3 library_records.py list FOLDER [--unclear]
        The records again, as `update` prints them.

What is printed holds file names, types, ids and counts, never a document's wording. The records
are entries of `FOLDER/library.json`; `_records/` holds documents' text and stays on the
computer. The build copies type and links into the index (`library_format.record_onto`).
Python 3.8+, standard library only; `evidence_index.py` and `library_format.py` beside it."""

import argparse
import contextlib
import datetime as dt
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
from passage_common import STOP, ei, page_stems, read_json, stem  # noqa: E402

RECORDS_VERSION = 1
PRIVATE = "_records"  # in the library folder: a name with "_" first is no document
LOWEST = "review"  # the type of a document whose type cannot be told
FIRST_PAGES = 4
FEW_WORDS = 40  # first pages with fewer words than this have, in effect, no text
TOP = 1500  # characters of the first page a title must stand in where no reader has looked
SHOWN = 6000  # characters of the first pages the reader gets
CANDIDATES = 12  # sub-topics the reader is offered
SAVE_EVERY = 10
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
PAUSE = 0.4  # seconds between two requests: NCBI allows three a second
SILENT = 3  # requests in a row with no answer after which this run asks no more

DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
PMID_RE = re.compile(r"\bPMID:?\s*(\d{5,9})\b")
# a word of a guideline or product text, without which first pages are not taken for one
GUIDELINE_SIGN_RE = re.compile(
    r"\b(guidelines?|guidance|recommendations?|consensus|scientific statement|"
    r"position (?:paper|statement)|practice (?:parameter|advice)|standards of care|"
    r"summary of product characteristics|prescribing information|product information)\b",
    re.I,
)
ARTICLE_SIGN_RE = re.compile(
    r"^\W*(?:(?:narrative|state[- ]of[- ]the[- ]art|clinical|invited|mini)?[- ]?review(?: article)?|"
    r"core curriculum(?: \d{4})?|continuing (?:medical )?education.{0,40}|seminar|"
    r"original (?:article|investigation|research)|editorial|perspective)\W*$",
    re.I | re.M,
)
OTHER = "other"
OTHER_TYPES = (
    "editorial",
    "comment",
    "letter",
    "news",
    "case reports",
    "published erratum",
    "retraction of publication",
    "biography",
    "interview",
)
PUBMED_TYPES = (  # the most telling first: a guideline is often also a "Review"
    ("guideline", ("practice guideline", "guideline", "consensus development conference")),
    ("systematic review", ("systematic review", "meta-analysis", "network meta-analysis")),
    (
        "trial",
        (
            "randomized controlled trial",
            "clinical trial",
            "controlled clinical trial",
            "pragmatic clinical trial",
            "equivalence trial",
            "adaptive clinical trial",
            "clinical trial, phase i",
            "clinical trial, phase ii",
            "clinical trial, phase iii",
            "clinical trial, phase iv",
        ),
    ),
    ("review", ("review", "scoping review")),
)


def tiers():
    return ei().lf.LIBRARY_TYPES


# ---------------------------------------------------------------- the blueprint


class Blueprint:
    """The sub-topics and decision points of a blueprint in its JSON form."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            told = json.load(f)
        self.domains = {k: v.get("name") or k for k, v in told.items() if isinstance(v, dict)}
        self.points = {}  # {"WID-01a#1": decision}
        self.cited = {}  # {key of a tag: (the tag, [points that cite it])}
        self.labels, self.domain_of = {}, {}
        for domain in self.domains:
            for topic in (told[domain].get("subtopics") or {}).values():
                for sid, sub in (topic or {}).items():
                    label = sub.get("label") if isinstance(sub, dict) else None
                    if label is None or re.search(r"\(\s*retired\b", label, re.I):
                        continue
                    self.labels[sid], self.domain_of[sid] = label, domain
        lf = ei().lf
        for sid, n, text, tags in ei().blueprint_points(told, every=True):
            pid = "%s#%d" % (sid, n)
            self.points[pid] = text
            for tag in tags:
                if lf.source_key(tag) not in lf.NO_SOURCE:
                    self.cited.setdefault(lf.source_key(tag), (tag, []))[1].append(pid)
        self._stems = {
            sid: {stem(w) for w in ei().point_words(label).values()}
            for sid, label in self.labels.items()
        }
        for pid, text in self.points.items():
            words = {stem(w) for w in ei().point_words(text).values()}
            self._stems.setdefault(pid.split("#")[0], set()).update(words)
        self._df = {}
        for words in self._stems.values():
            for w in words:
                self._df[w] = self._df.get(w, 0) + 1

    def specialty(self, points):
        """The domain most of `points` lie in, the blueprint's order settling a tie."""
        count = {}
        for p in points:
            d = self.domain_of.get(p.split("#")[0])
            count[d] = count.get(d, 0) + 1
        found = [d for d in self.domains if count.get(d)]
        return max(found, key=lambda d: count[d]) if found else None

    def candidates(self, text):
        """The sub-topics whose words the text holds, a rare word counting for more."""
        have = page_stems(text)
        scored = []
        for sid, words in self._stems.items():
            score = sum(1.0 / self._df[w] for w in words & have)
            if score:
                scored.append((-score, sid))
        return [
            {
                "subtopic": sid,
                "label": self.labels[sid],
                "points": {p: t for p, t in self.points.items() if p.split("#")[0] == sid},
            }
            for _, sid in sorted(scored)[:CANDIDATES]
            if sid in self.labels
        ]


# ---------------------------------------------------------------- the folder's own files


class Folder:
    """A library folder: its list (`library.json`) and its private work files. The list's other
    keys, and an entry's fields this file does not know, are kept as they are."""

    def __init__(self, path):
        self.path = path
        self.manifest = os.path.join(path, ei().MANIFEST)
        self.told = {}
        if os.path.exists(self.manifest):
            self.told = read_whole(self.manifest, {})
        if not isinstance(self.told, dict) or not isinstance(self.told.get("documents", []), list):
            raise ValueError("%s is not a list of documents: put it right first" % ei().MANIFEST)
        self.entries = self.told.setdefault("documents", [])
        self.had = self._text() if whole(self.manifest) else None  # None: written at `save`

    def _text(self):
        return json.dumps(self.told, indent=1, ensure_ascii=False) + "\n"

    def private(self, name):
        return os.path.join(self.path, PRIVATE, name)

    def records(self):
        return [e for e in self.entries if isinstance(e, dict) and e.get("sha")]

    def files(self):
        return ei().library_files(self.path, [str(p) for p in self.told.get("ignore") or []])

    def save(self):
        """Writes the list when it changed; True when it did."""
        text = self._text()
        if text == self.had:
            return False
        put(self.manifest, text)
        self.had = text
        return True


def whole(path):
    """Whether the file is there and its JSON is not cut off."""
    try:
        return read_json(path, None) is not None
    except ValueError:
        return False


def read_whole(path, default):
    """The JSON of a file `put` writes. Where the folder lets no file be renamed over another, a
    write cut off leaves the file broken and the whole text beside it: that is read then."""
    try:
        return read_json(path, default)
    except ValueError:
        if not os.path.isfile(path + ".new"):
            raise
        return read_json(path + ".new", default)


def placeholders(root):
    """The documents a Mac holds in iCloud only (`.X.pdf.icloud` for `X.pdf`), by their paths."""
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_"))]
        for name in files:
            if name.startswith(".") and name.endswith(".icloud"):
                rel = os.path.relpath(os.path.join(base, name[1 : -len(".icloud")]), root)
                if rel.lower().endswith(ei().READ):
                    out.append(rel.replace(os.sep, "/"))
    return sorted(out)


def put(path, text):
    """`text` into the file `path`, whole or not at all where the folder allows a rename over a
    file; else (a mounted folder may not) written in place, the old text kept beside it until
    the new one is there."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = path + ".new"
    with open(new, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        os.replace(new, path)
    except OSError:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        with contextlib.suppress(OSError):  # such a folder may not let a file be deleted
            os.remove(new)


def put_json(path, value):
    text = json.dumps(value, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if not os.path.exists(path) or open_text(path) != text:
        put(path, text)


def open_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def first_pages(path, run=subprocess.run):
    """The text of a document's first pages, "" when it has none. A PDF whose first pages are
    pictures is read to its end before it is called a scan."""
    if path.lower().endswith(".pdf"):
        done = run(
            ["pdftotext", "-enc", "UTF-8", "-q", "-l", str(FIRST_PAGES), path, "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        text = done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""
        if len(text.split()) >= FEW_WORDS:
            return text
        pages = [p for p in ei().pdf_pages(path, run) if len(p.split()) >= FEW_WORDS]
        return "\n\n".join(pages[:FIRST_PAGES])
    # read plainly: the build's blocks keep one heading of two in a row, and an article's kind
    # often stands alone above its title
    with open(path, "rb") as f:
        text = ei().mark_lost(f.read(ei().MAX_BYTES).decode("utf-8", "replace"))
    if not path.lower().endswith((".txt", ".md")):
        text = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>|<!--.*?-->", " ", text)
        text = html.unescape(re.sub(r"<[^<>]*>", "\n", text))
        text = re.sub(r"\s*\n\s*", "\n", text).strip()
    return text[: 3 * SHOWN]


# ---------------------------------------------------------------- PubMed


def title_words(title):
    return set(re.findall(r"[a-z0-9]{3,}", ei().fold(ei().title_text(title or ""))))


def same_title(a, b):
    a, b = title_words(a), title_words(b)
    return bool(a and b) and len(a & b) >= 0.8 * max(len(a), len(b))


def summary_of(record):
    """What a record keeps of PubMed's esummary of an article."""
    ids = {
        str(i.get("idtype")): str(i.get("value"))
        for i in record.get("articleids") or []
        if isinstance(i, dict)
    }
    year = re.search(r"\b(?:19|20)\d\d\b", str(record.get("pubdate") or ""))
    return {
        "pmid": str(record.get("uid") or ids.get("pubmed") or "") or None,
        "doi": ids.get("doi"),
        "title": ei().title_text(str(record.get("title") or "")).strip().rstrip(".") or None,
        "authors": [
            str(a["name"])
            for a in record.get("authors") or []
            if isinstance(a, dict) and a.get("name")
        ],
        "journal": record.get("fulljournalname") or record.get("source") or None,
        "journal_short": record.get("source") or None,
        "year": int(year.group(0)) if year else None,
        "types": [str(t) for t in record.get("pubtype") or []],
    }


def pubmed_type(types):
    """The kind of document PubMed's publication types name; OTHER for one that is none of the
    six; None where they do not say ("Journal Article")."""
    have = {t.casefold() for t in types or []}
    for kind, names in PUBMED_TYPES:
        if have & set(names):
            return kind
    return OTHER if have & set(OTHER_TYPES) else None


class PubMed:
    """PubMed's answers, each asked once and kept in the folder's private files. `ask(key)`
    gives (answered, summary or None). Without an answer nothing is kept: the next run asks
    again."""

    def __init__(self, folder, given=None, get=None):
        self.path, self.given = folder.private("pubmed.json"), given
        self.kept = read_json(self.path, {})
        self.get = get or (lambda url: ei().fetch(url, timeout=20, tries=2, wait=3.0))
        self.silent, self.waiting = 0, set()

    def ask(self, key):
        if key in self.kept:
            return True, self.kept[key]
        if self.given is not None:
            if key not in self.given:
                self.waiting.add(key)
                return False, None
            answer = self.given[key]
        else:
            if self.silent >= SILENT:
                self.waiting.add(key)
                return False, None
            try:
                answer = self._network(key)
                self.silent = 0
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.silent += 1
                self.waiting.add(key)
                return False, None
        self.kept[key] = summary_of(answer) if answer else None
        return True, self.kept[key]

    def _call(self, tool, **params):
        time.sleep(PAUSE)
        params.update(db="pubmed", retmode="json", tool="clinical-cme")
        return json.loads(self.get(EUTILS + tool + "?" + urllib.parse.urlencode(params)))

    def _network(self, key):
        kind, _, value = key.partition(":")
        if kind == "pmid":
            ids = [value]
        else:
            # by its words, not as a phrase: PubMed finds only the phrases it has listed
            words = [w for w in re.findall(r"\w{3,}", value) if w.lower() not in STOP][:20]
            term = (
                "%s[doi]" % value if kind == "doi" else " AND ".join(w + "[title]" for w in words)
            )
            ids = self._call("esearch.fcgi", term=term, retmax=10, sort="relevance")[
                "esearchresult"
            ]["idlist"]
        if not ids:
            return None
        found = self._call("esummary.fcgi", id=",".join(ids))["result"]
        for i in ids:
            hit = found[i]
            if hit.get("error"):
                continue
            if kind != "title" or same_title(value, hit.get("title")):
                return hit
        return None

    def save(self):
        if self.kept or os.path.exists(self.path):
            put_json(self.path, self.kept)


def page_keys(text):
    """What PubMed can be asked by from the first pages: the PubMed id and the first DOIs."""
    keys = ["pmid:" + m.group(1) for m in PMID_RE.finditer(text[:8000])][:1]
    for m in DOI_RE.finditer(text):
        key = "doi:" + m.group(0).rstrip(".,;:)").lower()
        if key not in keys:
            keys.append(key)
        if len(keys) >= 3:
            break
    return keys


def at_the_top(title, text):
    """Whether a title stands by itself near the start of the first pages: on one line or on
    whole lines that follow each other, as a title is printed, not within a sentence."""
    words = re.findall(r"[a-z0-9]+", ei().fold(ei().title_text(title or "")))
    lines = [re.findall(r"[a-z0-9]+", ei().fold(x)) for x in text[:TOP].splitlines()]
    lines = [x for x in lines if x]
    for i in range(len(lines)):
        run = []
        for line in lines[i : i + 8]:
            run += line
            if words and run == words:
                return True
    return False


def look_up(pubmed, text, title=None, reader=True):
    """(state, summary): the article of PubMed a document is, by an identifier on its first
    pages, else by the reader's `title`. An identifier there may be another article's, one it
    cites or is about: it counts only when the title PubMed gives is the reader's, and where no
    reader has looked (`reader` false), only when that title stands at the top of the first page.
    state: "found"; "none" (PubMed answered, and it is not there); "waiting" (no answer, whatever
    a later identifier gave); "unasked" (no title and no identifier to ask by)."""
    keys = page_keys(text)
    for key in keys:
        answered, hit = pubmed.ask(key)
        if not answered:
            return "waiting", None
        if hit and (
            same_title(title, hit.get("title")) if reader else at_the_top(hit.get("title"), text)
        ):
            return "found", hit
    if title:
        answered, hit = pubmed.ask("title:" + " ".join(title.split()))
        if not answered:
            return "waiting", None
        if hit and same_title(title, hit.get("title")):
            return "found", hit
    # identifiers that all are other articles' ask nothing about this one
    return ("none" if title else "unasked"), None


# ---------------------------------------------------------------- the type


def decide(said, pages, state, types):
    """(type, unclear or None, how) of a document: `said`, the reader's type or None; `pages`,
    the first pages; `state` and `types`, PubMed's answer. Where the witnesses disagree or
    neither says, the lower trust holds."""
    tier, theirs = tiers(), pubmed_type(types)
    how = {"pages": said, "pubmed": theirs}
    if state in ("waiting", "unasked"):
        kind = said if said and tier[said] == tier[LOWEST] else LOWEST
        if state == "waiting":
            return kind, "PubMed did not answer", how
        if kind == said:
            return said, None, dict(how, by="first pages")
        why = "no title and no identifier to ask PubMed by: nothing bears the first pages out"
        return kind, why, dict(how, by="the lowest trust")
    if theirs == OTHER:  # an editorial, a letter, a correction: opinion at most
        if said and tier[said] == tier[LOWEST]:
            return said, None, dict(how, by="first pages")
        why = "PubMed says it is none of the six types"
        return LOWEST, why, dict(how, by="the lowest trust")
    if said and theirs:
        if said == theirs or (theirs == "review" and said == "teaching"):
            return said, None, dict(how, by="first pages and PubMed")
        kind = said if tier[said] > tier[theirs] else theirs
        why = "the first pages read as %s, PubMed says %s" % (said, theirs)
        return kind, why, dict(how, by="the lower trust of the two")
    if theirs and tier[theirs] == tier[LOWEST]:
        return theirs, None, dict(how, by="PubMed")
    if theirs:  # one witness never lifts a document over the lowest trust
        why = "PubMed says %s, the first pages could not be told" % theirs
        return LOWEST, why, dict(how, by="the lowest trust")
    if not said:
        return LOWEST, "neither the first pages nor PubMed say", dict(how, by="the lowest trust")
    if tier[said] == 1:
        if not GUIDELINE_SIGN_RE.search(pages):
            why = "read as %s, but its first pages hold no word of one" % said
            return LOWEST, why, dict(how, by="the lowest trust")
        if ARTICLE_SIGN_RE.search(pages[:4000]):
            why = "read as %s, but its first page is headed as an article" % said
            return LOWEST, why, dict(how, by="the lowest trust")
    return said, None, dict(how, by="first pages")


# ---------------------------------------------------------------- the reader's answers


def is_text(value, most=300):
    return isinstance(value, str) and 0 < len(value.strip()) <= most


def tidy(text):
    """A name's text on one line, without what a bracket of tags or a file name cannot hold."""
    text = unicodedata.normalize("NFC", str(text or ""))
    text = re.sub(r'[\[\];:*?"<>|\\]+|[\x00-\x1f\x7f]+', " ", text)
    return " ".join(text.replace("/", "-").split()).strip(" .-_")


def tag_text(text):
    """As `tidy`, but a guideline tag keeps its slash ("ESC/EACTS VHD 2025")."""
    return " ".join(re.sub(r"[\[\];\x00-\x1f\x7f]+", " ", str(text or "")).split())


def answer_problem(a, bp):
    """What is wrong with a reader's answer, or None."""
    if a.get("type") is not None and a.get("type") not in tiers():
        return "type must be one of %s, or null" % ", ".join(tiers())
    for k in ("title", "journal", "journal_short", "short", "tag"):
        if a.get(k) is not None and not is_text(a[k]):
            return "%s must be a short text or null" % k
    if a.get("year") is not None and not (isinstance(a["year"], int) and 1900 < a["year"] < 2100):
        return "year must be a year or null"
    if not isinstance(a.get("authors") or [], list) or not all(
        map(is_text, a.get("authors") or [])
    ):
        return "authors must be a list of names"
    if a.get("specialty") is not None and a["specialty"] not in bp.domains:
        return "specialty must be one of %s" % ", ".join(bp.domains)
    return link_problem(a.get("subtopics"), a.get("points"), bp)


def link_problem(subtopics, points, bp):
    for name, ids, known in (("sub-topic", subtopics, bp.labels), ("point", points, bp.points)):
        if not isinstance(ids or [], list):
            return "%ss must be a list" % name
        for i in ids or []:
            if i not in known:
                return "no %s %s in the blueprint" % (name, i)
    return None


def read_answers(path, bp):
    """({sha: answer}, [problem]) of the reader's lines; the last line for a document holds."""
    out, problems = {}, []
    if not os.path.isfile(path):
        return out, problems
    for n, line in enumerate(open_text(path).splitlines(), 1):
        if not line.strip():
            continue
        try:
            a = json.loads(line)
        except ValueError:
            problems.append("answers.jsonl line %d is not JSON" % n)
            continue
        if not isinstance(a, dict) or not is_text(a.get("sha")):
            problems.append("answers.jsonl line %d names no sha" % n)
            continue
        wrong = answer_problem(a, bp)
        if wrong:
            problems.append("answers.jsonl line %d: %s" % (n, wrong))
            out.pop(a["sha"], None)
        else:
            out[a["sha"]] = a
    return out, problems


# ---------------------------------------------------------------- the update


TOOL_FIELDS = (  # of a record: never the owner's, so they go with the file they were about
    "type",
    "unclear",
    "specialty",
    "subtopics",
    "points",
    "cited_points",
    "authors",
    "doi",
    "pmid",
    "added",
    "pubmed",
    "decided",
    "no_text",
    "retracted",
    "duplicate_of",
    "filled",
    "corrected",
    "sha",
)


def fill(rec, key, value):
    """A field an owner may give too, filled in by this tool and noted as such."""
    rec[key] = value
    rec["filled"] = sorted(set(rec.get("filled") or []) | {key})


def put_links(rec, subtopics, points):
    """The links of a record: a point's sub-topic is linked with it."""
    points = sorted(set(points))
    subtopics = sorted(set(subtopics) | {p.split("#")[0] for p in points})
    for k, v in (("subtopics", subtopics), ("points", points)):
        if v:
            rec[k] = v
        else:
            rec.pop(k, None)


def cited_points(rec, bp):
    """The decision points whose bracket names the record's document."""
    if tiers().get(rec.get("type")) != 1:
        return []
    return bp.cited.get(ei().lf.source_key(rec.get("tag")), (None, []))[1]


def short_title(title):
    """The first words of a title, its subtitle left out."""
    return " ".join(re.split(r"[:.?!]\s", str(title or ""))[0].split()[:8])


def name_of(rec, answer, hit):
    """The tag of a new document, which is also its clear name (#798): a guideline's as the
    blueprint writes tags; an article's "<journal or series> <short title> <year>"."""
    if tiers()[rec["type"]] == 1 and answer.get("tag"):
        return tag_text(answer["tag"])
    journal = answer.get("journal_short") or (hit or {}).get("journal_short") or rec.get("journal")
    title = answer.get("short") or short_title(rec.get("title"))
    if tiers()[rec["type"]] == 1 or not title:
        stem_ = os.path.splitext(os.path.basename(rec["file"]))[0].replace("_", " ")
        given = tidy(stem_) if not title or tiers()[rec["type"]] == 1 else tidy(title)
        year = str(rec.get("year") or "")
        return given if not year or year in given else "%s %s" % (given, year)
    return " ".join(x for x in (tidy(journal), tidy(title), str(rec.get("year") or "")) if x)


def free_tag(tag, taken):
    """`tag`, or with a number where another document has it."""
    key, n, out = ei().lf.source_key, 2, tag
    while key(out) in taken:
        out, n = "%s (%d)" % (tag, n), n + 1
    return out


def taken_tags(folder, rec, bp):
    """The keys of the tags `rec` may not have: other documents', and for an article every tag
    the blueprint cites, so that none stands where a guideline is named."""
    taken = {ei().lf.source_key(r.get("tag")) for r in folder.records() if r is not rec}
    return taken | set(bp.cited) if tiers()[rec["type"]] > 1 else taken


class Update:
    def __init__(self, folder, bp, today, given=None, seconds=120.0, get=None, bank=None):
        self.f, self.bp, self.today = Folder(folder), bp, today
        self.pubmed = PubMed(self.f, given, get)
        self.until = time.time() + seconds
        self.answers, self.problems = read_answers(self.f.private("answers.jsonl"), bp)
        path = os.path.join(bank or "", ei().lf.CORRECTIONS_FILE)
        lines = open_text(path).splitlines() if bank and os.path.isfile(path) else []
        self.corrections = [json.loads(x) for x in lines if x.strip()]
        self.wrote, self.ask, self.left, self.duplicates = [], [], 0, []
        self.before = {}

    def run(self):
        first = ei().lf.RECORDS_MARK not in self.f.told
        new = self.match()
        if first:
            new = self.baseline(new)
            mark = {"v": RECORDS_VERSION, "since": self.today}
            if self.before:
                mark["before"] = self.before
            self.f.told[ei().lf.RECORDS_MARK] = mark
            self.f.save()
        since = 0
        jobs = [(self.look_again, r) for r in self.f.records() if r.get("pubmed") == "waiting"]
        jobs += [(self.recognise, x) for x in new]
        jobs += [(self.look_again, r) for r in self.f.records() if not r.get("pubmed")]
        for n, (job, what) in enumerate(jobs):
            if time.time() > self.until:
                self.left = len(jobs) - n
                break
            job(what)
            since += 1
            if since >= SAVE_EVERY:
                self.save()
                since = 0
        for rec in self.f.records():
            self.take_corrections(rec)
        self.same_articles()
        for rec in self.f.records():
            cited = cited_points(rec, self.bp)
            if cited:
                rec["cited_points"] = cited
            else:
                rec.pop("cited_points", None)
        self.save()
        self.write_ask()
        return self.told()

    def save(self):
        self.f.save()
        self.pubmed.save()

    def match(self):
        """Ties each file to its record by its hash (a file moved or renamed by hand keeps its
        record), and gives the files that have none: [(file, sha, the entry or None)]."""
        shas, new = {}, []
        by_sha = {r["sha"]: r for r in self.f.records()}
        by_file = {str(e.get("file")): e for e in self.f.entries if isinstance(e, dict)}
        files = self.f.files()
        for rel in files:
            sha = ei().file_sha(os.path.join(self.f.path, rel))
            shas.setdefault(sha, []).append(rel)
        for sha, rels in shas.items():
            rec = by_sha.get(sha)
            home = rec["file"] if rec and rec["file"] in rels else rels[0]
            self.duplicates += [{"file": r, "same_as": home} for r in rels if r != home]
            if rec is not None:
                if rec["file"] != home:
                    old = by_file.get(home)
                    if old is not None and old is not rec and not old.get("sha"):
                        self.f.entries.remove(old)  # its fields are the document's: kept
                        for k, v in old.items():
                            rec.setdefault(k, v)
                    rec["file"] = home
                continue
            entry = by_file.get(home)
            if entry is not None and entry.get("sha") in shas:
                entry = None  # that record's file is elsewhere now
            new.append((home, sha, entry))
        self.here = shas
        return sorted(new, key=lambda x: x[0])

    def baseline(self, new):
        """The first run: a document the last built index holds under a tag the blueprint cites
        is a guideline or product text. Gives the files still to recognise."""
        held = set()
        db = os.path.join(self.f.path, "_index", ei().lf.DB_FILE)
        if os.path.isfile(db):
            con = sqlite3.connect(db)
            try:
                held = {
                    json.loads(j).get("sha") for (j,) in con.execute("select json from documents")
                }
            finally:
                con.close()
        rest = []
        # every file here now is the owner's from before: it moves for the first time only by a
        # plan he saw, and keeps its name (true) unless it came in after the last build (#798)
        self.before = {sha: not held or sha in held for _, sha, _ in new}
        for rel, sha, entry in new:
            year, tag = ei().lf.document_tag(rel, entry)
            typed = (entry or {}).get("type")  # by the owner's hand: his word, not this rule's
            if typed or sha not in held or ei().lf.source_key(tag) not in self.bp.cited:
                rest.append((rel, sha, entry))
                continue
            product = re.search(r"\b(?:SmPC|label|prescribing information)\b", tag, re.I)
            rec = self.entry(rel, sha, entry)
            rec["type"] = "product text" if product else "guideline"
            rec["decided"] = {"by": "the blueprint's tag"}
            for k, value in (("tag", tag), ("year", year)):
                if value and rec.get(k) != value:
                    fill(rec, k, value)
            rec["specialty"] = self.bp.specialty(cited_points(rec, self.bp))
            self.wrote.append(rec)
        return rest

    def entry(self, rel, sha, entry):
        """The entry of library.json a new record goes into: the owner's own for the file, with
        what he gave kept, or a new one. A file replaced since its record loses what the record
        said of the old one."""
        if entry is None:
            entry = {"file": rel}
            self.f.entries.append(entry)
        elif entry.get("sha"):
            # what this tool wrote was about the old file; what the owner wrote stays
            old, ours = entry["sha"], set(entry.get("filled") or []) | set(TOOL_FIELDS)
            for k in ours & set(entry):
                del entry[k]
            entry["replaced"] = old
        entry["sha"], entry["added"] = sha, self.today
        before = (self.f.told.get(ei().lf.RECORDS_MARK) or {}).get("before", self.before)
        if sha in before:  # a plain list, in a folder #797 alone has recorded: all to keep
            entry["keeps_name"] = before[sha] if isinstance(before, dict) else True
        return entry

    def metadata(self, rec, hit, answer):
        """The title and the rest, PubMed's before the reader's, never over what is there."""
        hit = hit or {}
        doi = hit.get("doi")
        link = "https://doi.org/" + doi if doi else None
        if "Retracted Publication" in (hit.get("types") or []):
            rec["retracted"] = True
        if not link and hit.get("pmid"):
            link = "https://pubmed.ncbi.nlm.nih.gov/%s/" % hit["pmid"]
        for k in ("title", "authors", "year", "journal", "doi", "pmid"):
            value = hit.get(k) or answer.get(k)
            if value and not rec.get(k):
                fill(rec, k, value)
        if link and not rec.get("url"):
            fill(rec, "url", link)

    def recognise(self, what):
        rel, sha, entry = what
        try:
            text = first_pages(os.path.join(self.f.path, rel))
        except (OSError, ValueError) as e:
            self.problems.append("%s could not be read (%s)" % (rel, type(e).__name__))
            text = ""
        if len(text.split()) < FEW_WORDS:
            rec = self.entry(rel, sha, entry)
            rec.update(type=LOWEST, unclear="no text: a scan, or a file that does not open")
            rec.update(no_text=True, pubmed="none", decided={"by": "the lowest trust"})
            self.wrote.append(rec)
            return
        answer = self.answers.get(sha)
        state, hit = look_up(self.pubmed, text, (answer or {}).get("title"))
        if answer is None:
            self.ask.append(
                {
                    "sha": sha,
                    "file": rel,
                    "pubmed": hit or ("did not answer" if state == "waiting" else None),
                    "candidates": self.bp.candidates(text),
                    "first_pages": text[:SHOWN],
                }
            )
            return
        hand = (entry or {}).get("type") if not (entry or {}).get("sha") else None
        rec = self.entry(rel, sha, entry)
        put_links(rec, answer.get("subtopics") or [], answer.get("points") or [])
        self.settle(rec, answer.get("type"), text, state, hit, answer)
        if hand in tiers():  # the owner wrote it in library.json himself
            rec.update(type=hand, decided={"by": "owner", "before": rec["type"]})
            rec.pop("unclear", None)
            if "tag" in (rec.get("filled") or []):
                rec["tag"] = tag_text(name_of(rec, answer, hit))
            rec["tag"] = free_tag(rec["tag"], taken_tags(self.f, rec, self.bp))
        links = rec.get("points") or cited_points(rec, self.bp) or rec.get("subtopics") or []
        rec["specialty"] = answer.get("specialty") or self.bp.specialty(links)
        if not rec["specialty"]:
            del rec["specialty"]
        self.wrote.append(rec)

    def settle(self, rec, said, text, state, hit, answer):
        """The type, the rest PubMed and the reader know, and the tag of a record."""
        kind, unclear, how = decide(said, text, state, (hit or {}).get("types"))
        rec.update(type=kind, pubmed=state, decided=how)
        rec.pop("unclear", None)
        if unclear:
            rec["unclear"] = unclear
        self.metadata(rec, hit, answer)
        if "tag" in (rec.get("filled") or []) or not rec.get("tag"):  # else the owner gave it
            fill(rec, "tag", tag_text(name_of(rec, answer, hit)))
        rec["tag"] = free_tag(rec["tag"], taken_tags(self.f, rec, self.bp))

    def take_corrections(self, rec):
        """What the owner said of the document in a chat without this folder, each once."""
        for x in sorted(self.corrections, key=lambda x: x["at"]):
            word = ei().lf.later_words(rec, x) if x.get("sha") == rec["sha"] else None
            if not word:
                continue
            # the blueprint may have changed since he said it: what it has no more is named
            link = [i for i in word.get("link") or [] if i in self.bp.labels or i in self.bp.points]
            kinds = [word.get("type"), word.get("specialty")]
            gone = [i for i in word.get("link") or [] if i not in link]
            if kinds[1] is not None and kinds[1] not in self.bp.domains:
                gone, kinds[1] = [*gone, kinds[1]], None
            if gone:
                told = (rec["file"], ", ".join(gone))
                self.problems.append("%s: corrected to %s, which the blueprint has not" % told)
            unlink = word.get("unlink") or []
            correct_record(self.f, rec, self.bp, *kinds, link, unlink, None, x["at"][:10])
            rec["corrected"] = ei().lf.said_at(rec, x, x["at"])
            if rec not in self.wrote:
                self.wrote.append(rec)

    def look_again(self, rec):
        """PubMed asked for a record that waits for it, or that the first run made: what it
        says is added; the type changes only where it was waiting."""
        path = os.path.join(self.f.path, rec["file"])
        if not os.path.isfile(path):
            return
        try:
            text = first_pages(path)
        except (OSError, ValueError):
            text = ""
        if len(text.split()) < FEW_WORDS:
            rec["no_text"] = True
        waiting = rec.get("pubmed") == "waiting"
        how = rec.get("decided") or {}
        read = waiting and how.get("by") != "the blueprint's tag"  # a reader gave its title
        state, hit = look_up(self.pubmed, text, rec.get("title") if read else None, reader=read)
        if state == "waiting":
            rec["pubmed"] = state
            return
        if waiting and how.get("by") is None:
            answer = self.answers.get(rec["sha"]) or {}
            self.settle(rec, how.get("pages"), text, state, hit, answer)
            self.wrote.append(rec)
            return
        rec["pubmed"] = state
        self.metadata(rec, hit, {})

    def same_articles(self):
        """Marks a document that is another's article in a second file (the same DOI or PubMed
        id); the one recorded first stands. The mark goes when the other file does."""
        first = {}
        for rec in self.f.records():
            rec.pop("duplicate_of", None)
            if rec["sha"] not in self.here:
                continue
            keys = [(k, str(rec[k]).lower()) for k in ("doi", "pmid") if rec.get(k)]
            other = next((first[k] for k in keys if k in first), None)
            if other:
                rec["duplicate_of"] = other
            for k in keys:
                first.setdefault(k, rec["sha"])

    def write_ask(self):
        path = self.f.private("ask.jsonl")
        text = "".join(json.dumps(a, ensure_ascii=False) + "\n" for a in self.ask)
        if text != (open_text(path) if os.path.exists(path) else ""):
            put(path, text)
        todo = self.f.private("pubmed_todo.json")
        if self.pubmed.waiting or os.path.exists(todo):
            put_json(todo, sorted(self.pubmed.waiting))
        if self.ask:
            have = {ei().lf.source_key(r.get("tag")) for r in self.f.records()}
            lines = ["%s %s" % x for x in self.bp.labels.items()]
            lines += ["", "TAGS THE BLUEPRINT CITES AND THE LIBRARY HAS NOT:"]
            lines += sorted(t for k, (t, _) in self.bp.cited.items() if k not in have)
            put(self.f.private("blueprint.txt"), "\n".join(lines) + "\n")

    def told(self):
        out = {
            "ok": True,
            "documents": len(self.here),
            "recorded": sum(1 for r in self.f.records() if r["sha"] in self.here),
            "to_read": len(self.ask),
            "left": self.left,
            "new": [line_of(r, self.f) for r in self.wrote],
            "duplicates": sorted(self.duplicates, key=lambda d: d["file"]),
            "not_downloaded": placeholders(self.f.path),
            "pubmed_waiting": len(self.pubmed.waiting),
            "problems": self.problems,
        }
        out.update(counts(self.f, self.here))
        return out


def line_of(rec, folder):
    """One document in the list: names, type, places and counts; never its wording."""
    out = {"file": rec["file"], "type": rec.get("type"), "tier": tiers().get(rec.get("type"))}
    for k in ("specialty", "subtopics", "points", "unclear", "no_text", "retracted"):
        if rec.get(k):
            out[k] = rec[k]
    if rec.get("cited_points"):
        out["cited_by"] = len(rec["cited_points"])
    if rec.get("duplicate_of"):
        same = [r["file"] for r in folder.records() if r["sha"] == rec["duplicate_of"]]
        out["same_article_as"] = same[0] if same else rec["duplicate_of"]
    return out


def counts(folder, here=None):
    recs = [r for r in folder.records() if here is None or r["sha"] in here]
    by_type = {}
    for r in recs:
        by_type[r.get("type")] = by_type.get(r.get("type"), 0) + 1
    return {
        "by_type": {k: by_type[k] for k in tiers() if k in by_type},
        "unclear": sum(1 for r in recs if r.get("unclear")),
        "no_text": [r["file"] for r in recs if r.get("no_text")],
        # the type cannot be told: one question each; a scan is replaced, not asked about
        "ask_owner": [
            r["file"]
            for r in recs
            if r.get("unclear") and not r.get("no_text") and r.get("pubmed") != "waiting"
        ],
    }


def correct(folder, bp, file, kind=None, specialty=None, link=(), unlink=(), tag=None, today=None):
    """The owner's word on one document: its line of the list."""
    f = Folder(folder)
    name = file.replace(os.sep, "/")
    found = [r for r in f.records() if r["file"] == name]
    found = found or [r for r in f.records() if os.path.basename(r["file"]) == name]
    if len(found) != 1:
        raise ValueError("%d records for %s: give its path in the folder" % (len(found), file))
    rec = found[0]
    correct_record(f, rec, bp, kind, specialty, link, unlink, tag, today)
    # so that a correction the bank holds from before does not undo it (#800)
    said = {"type": kind, "specialty": specialty, "link": link, "unlink": unlink}
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec["corrected"] = ei().lf.said_at(rec, said, now)
    if not rec["corrected"]:
        del rec["corrected"]
    f.save()
    return line_of(rec, f)


def correct_record(f, rec, bp, kind, specialty, link, unlink, tag, today):
    """The owner's word put into a record of the folder `f`."""
    link, unlink = link or [], unlink or []
    subs = [i for i in link if "#" not in i]
    wrong = link_problem(subs, [i for i in link if "#" in i], bp)
    if wrong:
        raise ValueError(wrong)
    if specialty is not None and specialty not in bp.domains:
        raise ValueError("specialty must be one of %s" % ", ".join(bp.domains))
    if kind:
        rec["decided"] = {"by": "owner", "on": today, "before": rec.get("type")}
        rec["type"] = kind
        rec.pop("unclear", None)
    if tag:
        rec["tag"] = tag_text(tag)
        rec["filled"] = [k for k in rec.get("filled") or [] if k != "tag"]
    if tag or kind:
        rec["tag"] = free_tag(rec.get("tag") or "document", taken_tags(f, rec, bp))
    if specialty:
        rec["specialty"] = specialty
    if (tag or kind or specialty) and "placed" in rec:
        rec["placed"] = rec["file"]  # its place is worked out again (library_names.py)
    if link or unlink:
        ei().lf.link_onto(rec, link, unlink)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update")
    u.add_argument("--seconds", type=float, default=120.0)
    u.add_argument("--bank", help="a clone of the private bank: the owner's corrections (#800)")
    u.add_argument("--pubmed", help="PubMed's answers from a file, in place of the network")
    s = sub.add_parser("set")
    s.add_argument("--file", required=True)
    s.add_argument("--type", choices=list(tiers()))
    s.add_argument("--specialty")
    s.add_argument("--tag", help="a guideline's tag, as the blueprint writes tags")
    s.add_argument("--link", nargs="*", default=[])
    s.add_argument("--unlink", nargs="*", default=[])
    ls = sub.add_parser("list")
    ls.add_argument("--unclear", action="store_true")
    for p in sub.choices.values():
        p.add_argument("folder")
        p.add_argument("--blueprint")
        p.add_argument("--today", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    try:
        if not os.path.isdir(a.folder):
            raise ValueError("%s is not a folder" % a.folder)
        if a.cmd == "list":
            f = Folder(a.folder)
            recs = [r for r in f.records() if r.get("unclear") or not a.unclear]
            said = dict({"ok": True, "records": [line_of(r, f) for r in recs]}, **counts(f))
        else:
            path = ei().blueprint_path(a.blueprint)
            if not path:
                raise ValueError("no blueprint.json beside this file: give --blueprint")
            bp = Blueprint(path)
            if a.cmd == "set":
                got = correct(
                    a.folder, bp, a.file, a.type, a.specialty, a.link, a.unlink, a.tag, a.today
                )
                said = {"ok": True, "record": got}
            else:
                given = read_json(a.pubmed, {}) if a.pubmed else None
                said = Update(a.folder, bp, a.today, given, a.seconds, bank=a.bank).run()
    except ValueError as e:
        said = {"ok": False, "error": str(e)}
    print(json.dumps(said, ensure_ascii=False, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
