#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The passage-claims pass (issue #442): claims for the public claims bank written from the
explanatory text of the owner's guideline library, one batch of decision points at a time. The
procedure, the reader and checker briefs and the faults this tool prevents are in
`docs/passage-claims-pass.md`. Nothing here ships with the plugin, and nothing it reads or writes
is ever committed to this repository: the inputs it builds hold guideline text. Guideline wording
and PDFs live only on the owner's Mac and in the private `cme-library`; never in a public
repository, an issue, a PR, a comment or a doc. The inputs are built in a work folder
outside any repository, and the claims stay there until a domain's pull request to the bank.
What it prints holds ids, pages and counts, never a guideline's wording.

    python3 passage_claims.py select LIBRARY --bank BANK -n 100 [--prefer ID,PULM] [--only ...]
                              [--exclude points.json ...] [--seed 4420] [--out points.json]
        N decision points that have no passage claim in the bank yet (no claim whose id begins
        `pas-`) and at least one named source in the library: the domains of `--prefer` first,
        then the rest, each in an order drawn by the seed. A `nbr-` claim does not count.
        A point with claims that lapsed with their guideline (the passage pass's or the row
        pass's, `lib-`) is taken again, first, once the library holds the new edition and the
        point has no passage claim from it yet (#546).

    python3 passage_claims.py gather LIBRARY POINTS.json --out FOLDER [--bank BANK]
                              [--cap 12000] [--ocr] [--urls urls.json] [--points ID ...]
        For each point, `FOLDER/in/<point>.txt`: the decision, the bank's claims to avoid, and for
        EVERY source the decision line names the pages a reader needs (card-row pages, the
        recommendation's own rationale where the guideline keeps it apart, the pages that match
        each part of the decision, the card row's whole section, the neighbouring pages), whole
        PDF pages under `---- PDF p. N` headers. Beside them `meta.json` (pages, sources, urls;
        no wording), `gaps.json` and `gaps.md`: the named sources not in the library, the sources
        with no https url for claims (the bank refuses a claim without one; give it in `--urls`
        and gather again), the sources that give no body text, the parts of a decision no page
        matches (looked for by the words the source itself uses; a part matched by one such
        word only is listed apart, with the words the source lacks), the pages with no text
        layer (OCRed with `--ocr` where `pdftoppm` and `tesseract` are), the statements carried
        over from an earlier edition, and the pages the
        word cap cut. LIBRARY is the library folder (its `_index/library.db` and
        `_index/cards.jsonl`; the PDFs in it).

    `select`, `gather`, `copytest` and `editions` take `--from-index DIR` in place of LIBRARY (left out). DIR
    holds `library.db` (unpacked from `library.db.gz`) and `cards.jsonl`, as published on the
    `index` branch of the private `cme-library`. A page is the page's passages in order; a page
    with no passage is an empty page, flagged as one with no text layer. `--ocr` is refused with
    it. The index was built from pages whose running heads and feet were already taken out, so
    `strip_running_lines` does not run again.

    python3 passage_claims.py copytest LIBRARY FOLDER [--points ID ...] [--checked YYYY-MM-DD]
        Each claim of `FOLDER/out/<point>.jsonl`: its fields as the bank wants them, its id, its
        source one of the point's, its page inside that source, and no run of eight words shared
        with the point's input or with ANY page of the point's named sources. A claim whose
        `point` is a neighbour the input lists is a neighbour claim (#514: a fact for that point,
        written from this point's pages instead of being flagged and lost): its id begins `nbr-`,
        the neighbour's decision must name its guideline, and a file holds three at most. Exit 1
        on a fault, on a named point with no claims, and when no claim was read at all; exit 2
        on a folder with no `meta.json` or an id not in it. `--points` (here and in `gather`) takes ids
        separated by spaces or commas, and may be repeated. A `note: kind` (never a fault) names a
        recommendation or mechanism with a figure, or epidemiology with a compared figure: a dose
        or cut-off there escapes signing, which is gated on `dose` and `threshold` (#513).

    python3 passage_claims.py dups FOLDER --bank BANK [--show]
        Every claim of the batch (`FOLDER/out/*.jsonl`) against every other claim of the batch
        and every claim of the bank (a fresh checkout of its main) of the same source, scored
        against the shorter statement. Exit 1 on a DUP. `--show` prints the statements (claims
        are our own words, but keep them in the work folder).

    python3 passage_claims.py report FOLDER [--bank BANK] [--cap 10]
        Counts per point, kind and domain, the points over the cap or under two claims, the gaps
        report's totals, the points with no claims file, the neighbour claims (`neighbour`: id,
        the file's point, the point it is filed under; each counted under that point, with the
        passage claims the bank holds for it), the logs' third lines that are more than a count
        (`log_notes`), the claims more like a neighbouring
        point than like their own (`misfiled`: compared with each point's decision and its other
        claims, the batch's and, with `--bank`, the bank's), and the claims the kind screen flags
        (`kind_check`: id, point, kind). Exit 1 over the cap.

    python3 passage_claims.py editions LIBRARY --bank BANK
        The bank's sources that the library holds a newer edition of (#517), for the owner to
        confirm: `to_confirm`, one entry a source of the bank that still has claims an edition
        lapses (recommendation, threshold): `tag`, `successor` (the library's tag of the same
        family with the latest later year), `claims`, and `held` (whether the library still
        holds the old one). A family is the tag without its years and the words "update(d)",
        "focused", "expedited". `not_in_library` lists such sources the library no longer holds
        under any later tag (renamed, or removed). A source already in the bank's
        `successors.json` is left out. It only lists: a pair lapses nothing until the owner
        confirms it (the bank's FORMAT.md, "The weekly audit"). Takes `--from-index DIR` too.

A decision names its guideline by the blueprint's tag, which is never rewritten. `select` and
`gather` therefore follow the successors on record (#546): the central checks' tags that every
set calls superseded (`guideline_checks.json` beside this file, else the repository's), and
over them the owner's rows in the bank's `successors.json` (`--bank`), the same two sources by
the same rule as the bank's `audit.py lapse`. A replaced tag reads the newest edition's
document, or none when the library does not hold it (the successor is then the missing source:
nothing more is written from an edition whose claims lapse). Its claims take the new
document's source; the old edition's card rows are not used; lapsed claims are not listed
among those to avoid, since they are what is written again. `dups` faults a claim that takes a
lapsed claim's id (the same point and words): reword it.

Each input also lists the point's neighbours: the other points of its sub-topic and those whose
decision shares two words with it (the blueprint's, `--blueprint` or as evidence_index finds it,
and the topic cards'), so that a reader files a claim under the point whose decision it answers.
"""

import argparse
import collections
import difflib
import glob
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata

CAP = 12000  # words of passages a point's input holds at most (batch 2 had 6,000)
CLAIMS_CAP = 10  # claims a point holds at most
# A claim a reader writes for a neighbouring point, from the pages of the point it was reading
# for (#514). Its id begins `nbr-`, not `pas-`, so `select` still takes the neighbour for its
# own pass: the claim is kept the day it is found and no list of flags has to outlive the batch.
PASSAGE, NEIGHBOUR = "pas-", "nbr-"
NEIGHBOUR_CAP = 3  # claims for neighbouring points a point's file holds at most
EMPTY = 25  # a page with fewer words than this has, in effect, no text layer
SECTION_SPAN = 6  # pages either side of a card row its section is taken from, at most
TOP_PER_PART = 3  # pages per part of the decision, by its words
HEADING_PER_PART = 4  # pages per part whose section heading holds its words
BODY_WORDS = 120  # words of body text a named source must give
# the url a claim needs, as the bank's `check.py` takes it (#509): a source without one gives
# claims that copytest would pass and the bank would refuse
URL_RE = re.compile(r"^https://[^\s<>\"]+$")
DUP, NEAR = 0.85, 0.70
KINDS = {
    "recommendation",
    "dose",
    "threshold",
    "test_accuracy",
    "trial_result",
    "mechanism",
    "epidemiology",
}
FIELDS = {
    "id",
    "point",
    "statement",
    "kind",
    "tier",
    "source",
    "url",
    "locator",
    "standing",
    "origin",
    "checked",
}
OPTIONAL = {"fact", "fulltext_url"}
# the bank's own plain-text rules (clinical-cme-claims check.py)
MARKUP_RE = re.compile(
    r"<\s*/?\s*[A-Za-z!?][^<>]*>|&(?:[A-Za-z]+|#[0-9]+);|\]\(|\*\*|__|`|[\x00-\x1f\x7f]"
)
LINK_RE = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*://|\bwww\.|\bmailto:"
    r"|\b[A-Za-z0-9-]+\.(?:com|org|net|gov|edu|io|info|ly|me)\b",
    re.I,
)
INSTRUCTION_RE = re.compile(
    r"\b(?:ignore|disregard|instructions?|you must|you should|system prompt|assistant"
    r"|language model)\b",
    re.I,
)
# where a guideline keeps the reasons for its recommendations apart from them (NICE's
# "Rationale and impact", "Why the committee made the recommendations")
RATIONALE_HEAD_RE = re.compile(
    r"^\s*(?:rationale(?: and impact)?|why the (?:committee|panel|guideline group) made the "
    r"recommendations?)\b",
    re.I | re.M,
)
REC_NUMBER = r"\d+(?:\.\d+)+"
REC_MENTION_RE = re.compile(
    r"\brecommendations?\s+(%s)(?:\s*(?:to|and|-|–)\s*(%s))?" % (REC_NUMBER, REC_NUMBER),
    re.I,
)
# a statement taken over from an earlier edition, whose reasons the document does not give
CARRIED_RE = re.compile(
    r"\bcarried (?:over|forward)\b|\bunchanged from\b|\bremains? unchanged\b"
    r"|\bno (?:new evidence|changes?) (?:since|from)\b"
    r"|\bsee the (?:19|20)\d\d\b[^.]{0,60}\bfor (?:the )?(?:rationale|evidence)\b"
    r"|\b(?:retained|reaffirmed) from the (?:19|20)\d\d\b",
    re.I,
)
NICE_DATE_RE = re.compile(r"\[\s*((?:19|20)\d\d)\b[^\]]{0,40}\]")
GLOSSARY_RE = re.compile(
    r"^\s*(?:terms used in this guideline|glossary|abbreviations(?: and acronyms)?|definitions"
    r"|references|bibliography)\s*$",
    re.I | re.M,
)
# the same heading opening the page and run on into its first entry: a page rebuilt from the
# index's passages, where a heading line without a number is joined to the text after it
GLOSSARY_START_RE = re.compile(
    r"\s*(?:terms used in this guideline|glossary|abbreviations(?: and acronyms)?|definitions"
    r"|references|bibliography)\s+(?=(?-i:[A-Z0-9(]))",
    re.I,
)
PART_SPLIT_RE = re.compile(
    r"\s*;\s*|,\s*and\s+|,\s*or\s+|\s+and\s+(?=whether\b|when\b|how\b)|\s+and\s+", re.I
)
STOP = frozenset(
    """a an the of in on at to for and or with without by is are be been was were as from that
    this than then it its their who which when where if not no may can should after before
    during per into over under within between about also only all any each other such these
    those""".split()  # noqa: SIM905 - a word list reads best as text
)

_MODULES = {}


def ei():
    """evidence_index.py from beside this file (which loads the library format beside it, or
    from the plugin of the repository it is in)."""
    if "ei" not in _MODULES:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence_index.py")
        spec = importlib.util.spec_from_file_location("evidence_index", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULES["ei"] = module
    return _MODULES["ei"]


# ---------------------------------------------------------------- words


def eight_words(text):
    """The words the eight-word test compares (batch 2's fixed tokenizer): NFKC, dashes as
    hyphens, line-end hyphens joined, and a word followed by a reference number
    ("considered.174") split from it; decimals stay whole."""
    s = unicodedata.normalize("NFKC", text or "").lower()
    for dash in "‐‑‒–—":
        s = s.replace(dash, "-")
    s = re.sub(r"-\s*\n\s*", "", s)
    out = []
    for t in re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", s):
        m = re.fullmatch(r"([a-z][a-z0-9]*?[a-z])[.,]([0-9][0-9.,]*)", t)
        out += [m.group(1), m.group(2)] if m else [t]
    return out


def grams(words, n=8):
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def stem(word):
    """A word as the page and the decision are matched by: its plural ending taken off, folded
    once as the library folds text (British and American spelling alike), then cut to its first
    six letters ("cultures", "culture" alike). The plural goes first and the fold only once:
    folding turns "culture" into "cultuer" but leaves "cultures", and folds "care" to "caer" and
    that again to "cer"."""
    w = word.casefold().strip()
    if len(w) > 4:
        w = w[:-3] + "y" if w.endswith("ies") else w[:-1] if re.search(r"[^s]s$", w) else w
    return ei().lf.fold_text(w).strip()[:6]


def page_stems(text):
    return {stem(w) for w in re.findall(r"[^\W_]+", text or "") if len(w) > 2}


def page_terms(text):
    """The stems a part of a decision is looked for on a page by: the page's stems and its short
    words in capitals ("CT", "PE"), which a decision's words keep and `page_stems` leaves out
    (#512)."""
    short = {w.casefold() for w in re.findall(r"[^\W_]+", text or "") if len(w) < 3 and w.isupper()}
    return page_stems(text) | short


def n_words(text):
    return len((text or "").split())


# ---------------------------------------------------------------- the decision


def decision_text(decision):
    """The decision without the bracket of the sources it names."""
    return ei().POINT_TAGS_RE.sub("", decision or "").strip()


def named_sources(decision):
    """The guideline tags the decision line names, in its order."""
    m = ei().POINT_TAGS_RE.search(decision or "")
    return [t.strip() for t in m.group(1).split(";") if t.strip()] if m else []


def part_terms(part):
    """{stem: word} of a part of a decision: its own words, without the question's frame."""
    return {stem(w): w for w in ei().point_words(part).values()}


def weighed_terms(terms, df, total):
    """(the stems a part is looked for by in one document, its words the document does not
    hold). Only a word the document holds can tell its pages apart, so a word on no page is not
    asked for (#512: a decision's "counsel", a word its guideline never uses, left the part
    unmatchable whatever page was gathered). A word on more than half the pages is the document's subject
    and tells little: the two least common of those are used only when fewer than two rarer
    words are left (a guideline on a part's own subject otherwise leaves it nothing, or one
    chance word)."""
    held = sorted((s for s in terms if df[s]), key=lambda s: (df[s], s))
    limit = max(2, total * 0.5)
    rare = [s for s in held if df[s] <= limit]
    common = [s for s in held if df[s] > limit]
    weighed = rare if len(rare) >= 2 else rare + common[:2]
    return weighed, sorted(terms[s] for s in terms if not df[s])


def decision_parts(decision):
    """The parts of a decision that asks two things or more ("Whether repeat cultures and a
    consultation are needed"): split at `;`, `, and`, `, or` and `and`; a part with fewer than
    two words of its own is joined to the one before it (or after it), so that "Timing and need
    of imaging" stays one part."""
    text = decision_text(decision)
    pieces = [p.strip(" ,.") for p in PART_SPLIT_RE.split(text) if p and p.strip(" ,.")]
    parts = []
    for p in pieces:
        if parts and len(part_terms(parts[-1])) < 2:
            parts[-1] = parts[-1] + " and " + p
        elif parts and len(part_terms(p)) < 2:
            parts[-1] = parts[-1] + " and " + p
        else:
            parts.append(p)
    return parts or [text]


# ---------------------------------------------------------------- the library


class Library:
    """The owner's library folder: its database and topic cards under `_index/`, the documents
    in it. `reader(path)` gives a document's pages (by default `pdftotext`, or a `.txt` file's
    pages split at form feeds); `ocr(path, page)` the text of one page read from its image.
    With `from_index`, `folder` is a folder holding `library.db` and `cards.jsonl` (the private
    index, unpacked) and the pages are rebuilt from the database's passages, not read from files."""

    def __init__(self, folder, reader=None, ocr=None, from_index=False):
        self.folder = folder
        self.from_index = from_index
        if from_index and ocr:
            raise ValueError("OCR reads page images, and a library read from the index has none")
        base = folder if from_index else os.path.join(folder, "_index")
        self.db_path = os.path.join(base, "library.db")
        self.cards_path = os.path.join(base, "cards.jsonl")
        self.reader = reader or read_pages
        self.ocr = ocr
        db = sqlite3.connect(self.db_path)
        try:
            self.docs = {i: json.loads(j) for i, j in db.execute("select id, json from documents")}
            self._headings = collections.defaultdict(lambda: collections.defaultdict(set))
            self._passages = collections.defaultdict(lambda: collections.defaultdict(list))
            for doc, loc, text in db.execute("select doc, locator, text from passages order by id"):
                m = re.match(r"p\. (\d+)(?: · (.*))?$", loc or "")
                if m and m.group(2):
                    self._headings[doc][int(m.group(1))].add(m.group(2).strip())
                if m and from_index:
                    self._passages[doc][int(m.group(1))].append(text or "")
            cols = [r[1] for r in db.execute("pragma table_info(rows)")]
            self.replaced = {}
            self.rows = {}
            if "id" in cols:
                for rid, doc, page, number in db.execute("select id, doc, page, number from rows"):
                    self.rows[rid] = (doc, page, number)
        finally:
            db.close()
        self.by_tag = {}
        for n, d in sorted(self.docs.items()):
            for t in [d.get("tag")] + list(d.get("also") or []):
                if t:
                    self.by_tag.setdefault(ei().tag_key(t), n)
        self.cards = []
        if os.path.isfile(self.cards_path):
            with open(self.cards_path, encoding="utf-8") as fh:
                self.cards = [json.loads(x) for x in fh if x.strip()][1:]
        self._pages = {}

    def follow(self, found):
        """Take the successors on record ({tag key: successor tag}, `successors`): a replaced
        tag then answers with the document of the newest edition down the chain."""
        self.replaced = {}
        for key in found:
            new, seen = found[key], {key}
            while ei().tag_key(new) in found and ei().tag_key(new) not in seen:
                seen.add(ei().tag_key(new))
                new = found[ei().tag_key(new)]
            if ei().tag_key(new) not in seen:  # a chain that loops back replaces nothing
                self.replaced[key] = new

    def newest(self, tag):
        """The tag that replaced `tag` (the newest down the chain), or None."""
        return self.replaced.get(ei().tag_key(tag))

    def doc_of(self, tag):
        return self.by_tag.get(ei().tag_key(self.newest(tag) or tag))

    def path(self, doc):
        return os.path.join(self.folder, self.docs[doc]["file"])

    def pages(self, doc):
        """[page text] of a document, from page 1, running heads and feet taken out. From the
        index: the page's passages in order, joined by a blank line; a page with no passage is
        an empty text, so the page numbers stay right. The index was built from pages whose
        running lines were already taken out (`document_blocks`), and its passages hold
        paragraphs, not lines, so `strip_running_lines` does not run on them again."""
        if doc not in self._pages:
            if self.from_index:
                found = self._passages.get(doc) or {}
                last = max(list(found) + [self.docs[doc].get("pages") or 0])
                self._pages[doc] = ["\n\n".join(found.get(n, [])) for n in range(1, last + 1)]
            else:
                self._pages[doc] = ei().strip_running_lines(self.reader(self.path(doc)))
        return self._pages[doc]

    def headings(self, doc):
        """{page: {the section headings the library's passages of that page stand under}}."""
        return self._headings[doc]

    def card_rows(self, point, tag):
        """The rows of the topic card for a point (`WID-01a#2`) and a tag."""
        sid, _, n = point.partition("#")
        key = ei().tag_key(tag)
        for card in self.cards:
            if (
                card.get("subtopic") == sid
                and str(card.get("point")) == n
                and ei().tag_key(card.get("tag")) == key
            ):
                rows = list(card.get("rows") or [])
                if key in self.replaced:
                    # a card made for the old edition: its rows are that document's, not this
                    doc = self.doc_of(tag)
                    rows = [r for r in rows if self.rows.get(r.get("id"), (None,))[0] == doc]
                return rows
        return []

    def decisions(self):
        """{point id: decision line} of the points the topic cards hold."""
        out = {}
        for card in self.cards:
            out.setdefault("%s#%s" % (card["subtopic"], card["point"]), card["decision"])
        return out


def read_pages(path, run=subprocess.run):
    """[page text] of a PDF by pdftotext (evidence_index.pdf_pages), or of a text file whose
    pages are split by form feeds."""
    if path.lower().endswith(".txt"):
        with open(path, encoding="utf-8") as fh:
            pages = fh.read().split("\f")
    else:
        pages = ei().pdf_pages(path, run=run)
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def ocr_available():
    return bool(shutil.which("pdftoppm") and shutil.which("tesseract"))


def ocr_page(path, page, run=subprocess.run):
    """The text of one PDF page read from its image (pdftoppm, then tesseract); '' when it
    cannot be read."""
    with tempfile.TemporaryDirectory() as tmp:
        stem_ = os.path.join(tmp, "p")
        run(
            [
                "pdftoppm",
                "-f",
                str(page),
                "-l",
                str(page),
                "-r",
                "300",
                "-gray",
                "-png",
                path,
                stem_,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        images = sorted(glob.glob(stem_ + "*.png"))
        if not images:
            return ""
        done = run(
            ["tesseract", images[0], "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


# ---------------------------------------------------------------- the bank


def load_jsonl(paths):
    out = []
    for f in paths:
        with open(f, encoding="utf-8") as fh:
            out += [json.loads(x) for x in fh if x.strip()]
    return out


def bank_claims(bank):
    """Every claim of a checkout of the claims bank (`claims/<domain>/*.jsonl`)."""
    if not bank:
        return []
    return load_jsonl(sorted(glob.glob(os.path.join(bank, "claims", "*", "*.jsonl"))))


def source_for(tags, doc, claims, urls=None, first_pages=""):
    """(source, url, derived) a claim of this document is filed under: the bank's, where the
    bank holds a claim of one of `tags`, or one with the url this document gets (the most used
    source and url); else derived from the library (title the decision's tag, body the issuers
    before the first space, the year). The url: from `urls` ({tag: url, or {"url", and any of
    "title", "body", "year" to set}}), the library's record, a NICE number or a DOI on the
    document's first pages."""
    keys = {ei().tag_key(t) for t in tags if t}

    def most_used(found):
        seen = collections.Counter(
            (json.dumps(c["source"], sort_keys=True), c.get("url")) for c in found
        )
        if not seen:
            return None
        (src, url), _ = seen.most_common(1)[0]
        return json.loads(src), url, False

    got = most_used(
        [c for c in claims if ei().tag_key((c.get("source") or {}).get("title")) in keys]
    )
    if got:
        return got
    tag = tags[0]
    body = (
        "NICE"
        if tag.upper().startswith("NICE")
        else ", ".join(x for x in re.split(r"[-/ ]", tag.split(" ")[0]) if x)
    )
    src = {"title": tag, "body": body, "year": doc.get("year")}
    url = None
    for t in tags:
        given = (urls or {}).get(t)
        if isinstance(given, dict):
            src.update({k: v for k, v in given.items() if k in ("title", "body", "year")})
            given = given.get("url")
        url = url or given
    url = url or doc.get("url")
    nice = re.search(r"\bNICE (NG|CG|QS)\s?(\d+)", " ".join(tags))
    if not url and nice:
        url = "https://www.nice.org.uk/guidance/%s%s" % (nice.group(1).lower(), nice.group(2))
    if not url:
        m = re.search(r"\b(10\.\d{4,9}/[^\s\"<>,;]+)", first_pages or "")
        url = "https://doi.org/" + m.group(1).rstrip(".)]") if m else None
    if url:
        key = url.rstrip("/").lower()
        got = most_used([c for c in claims if (c.get("url") or "").rstrip("/").lower() == key])
        if got:
            return got
    return src, url, True


# ---------------------------------------------------------------- choosing the pages


def is_glossary(text):
    """A page of terms, abbreviations, references or contents: it matches the decision's words
    without discussing it."""
    head = "\n".join((text or "").splitlines()[:6])
    if GLOSSARY_RE.search(head) or GLOSSARY_START_RE.match(text or ""):
        return True
    if len(re.findall(r"\bdoi\b|\bet al\b", text or "", re.I)) >= 8:
        return True
    # a table of contents: dotted leaders (counted, not lines: a page rebuilt from the index's
    # passages has its lines joined), or most lines ending in a page number
    lines = [x for x in (text or "").splitlines() if x.strip()]
    ends = sum(1 for x in lines if re.search(r"\d\s*$", x))
    dots = len(re.findall(r"\.{4,}|(?:\. ){3,}", text or ""))
    return dots >= 8 or (ends >= 10 and ends >= 0.4 * len(lines))


def number_key(number):
    return tuple(int(x) for x in re.findall(r"\d+", number or ""))


def in_range(number, first, last=None):
    n, a = number_key(number), number_key(first)
    if not n or not a:
        return False
    if not last:
        return n == a
    b = number_key(last)
    return len(n) == len(a) == len(b) and a <= n <= b


def rationale_pages(pages, numbers, after=0):
    """{page: numbers} of the pages, after page `after`, of the part of a guideline that gives
    the reasons for its recommendations (from its first rationale heading on) which name one of
    `numbers` ("Recommendations 1.12.1 to 1.12.3"), with the page after each (the reasons run on);
    issue #442 fault 3: NICE keeps them at the end, far from the recommendation."""
    start = next(
        (i for i, t in enumerate(pages, 1) if i > after and RATIONALE_HEAD_RE.search(t or "")), None
    )
    out = {}
    if not start or not numbers:
        return out
    for i in range(start, len(pages) + 1):
        for m in REC_MENTION_RE.finditer(pages[i - 1] or ""):
            hit = [n for n in numbers if in_range(n, m.group(1), m.group(2))]
            if hit:
                out.setdefault(i, set()).update(hit)
                if i + 1 <= len(pages):
                    out.setdefault(i + 1, set()).update(hit)
    return out


def carried_rows(rows, year):
    """The card rows NICE dates before the document's year ("[2019]"): taken over from an
    earlier edition, their reasons are not in this one."""
    out = []
    for r in rows:
        m = NICE_DATE_RE.search(r.get("text") or "")
        if m and year and int(m.group(1)) < int(year):
            out.append(r.get("id"))
    return out


def choose_pages(pages, headings, rows, parts, numbers=()):
    """{page: (priority, reasons, score)} of one document for a point: the card rows' pages
    (0), the rationale linked to their numbers (1), the pages that best match each part of the
    decision (2), the rest of the card rows' sections (3), the pages whose section headings hold
    a part's words (4), and the pages next to a card row (5); with
    {"parts": [the weighed words of each part], "absent": [each part's words the document does
    not hold], "idf", "stems"}."""
    total = len(pages)
    stems = [page_terms(t) for t in pages]
    head_stems = [page_stems(" ".join(sorted(headings.get(i + 1, ())))) for i in range(total)]
    df = collections.Counter(s for st in stems for s in st)
    idf = {s: math.log((total + 1) / (df[s] + 0.5)) for s in df}
    out = {}

    def add(page, prio, why, score=0.0):
        if 1 <= page <= total:
            old = out.get(page)
            if old is None or prio < old[0]:
                out[page] = (
                    prio,
                    [why] + (old[1] if old else []),
                    max(score, old[2] if old else 0),
                )
            elif why not in old[1]:
                old[1].append(why)

    row_pages = sorted({int(r["page"]) for r in rows if r.get("page")})
    for p in row_pages:
        add(p, 0, "card row")
    for p, nums in sorted(
        rationale_pages(pages, list(numbers), after=max(row_pages or [0])).items()
    ):
        add(p, 1, "rationale for " + ", ".join(sorted(nums)))
    weighed, absent = [], []
    for n, part in enumerate(parts, 1):
        found, lacking = weighed_terms(part_terms(part), df, total)
        terms = set(found)
        weighed.append(sorted(terms))
        absent.append(lacking)
        need = min(2, len(terms))
        if not need:
            continue
        scored = []
        for i in range(total):
            if is_glossary(pages[i]) or n_words(pages[i]) < EMPTY:
                continue
            hits = terms & stems[i]
            if len(hits) >= need:
                score = sum(idf[s] for s in hits) + 0.5 * sum(
                    idf.get(s, 0) for s in terms & head_stems[i]
                )
                scored.append((score, -i, i + 1))
        best = sorted(scored, reverse=True)[:TOP_PER_PART]
        for score, _, p in best:
            add(p, 2, "part %d words" % n, score)
        # a figure or a recommendation panel runs on to the next page (fault 4)
        for _, _, p in best:
            if p < total and not is_glossary(pages[p]):
                add(p + 1, 5, "after a part %d page" % n)
        heads = [
            (len(terms & head_stems[i - 1]), -i, i)
            for i in range(1, total + 1)
            if len(terms & head_stems[i - 1]) >= need and not is_glossary(pages[i - 1])
        ]
        for _, _, p in sorted(heads, reverse=True)[:HEADING_PER_PART]:
            add(p, 4, "part %d heading" % n)
    for p in row_pages:
        own = {h for h in headings.get(p, ())}
        for q in range(p - SECTION_SPAN, p + SECTION_SPAN + 1):
            if q != p and own & set(headings.get(q, ())):
                add(q, 3, "card row's section")
        for q in (p - 1, p + 1):
            if 1 <= q <= total and not is_glossary(pages[q - 1]):
                add(q, 5, "next to card row")
    return out, {"parts": weighed, "absent": absent, "idf": idf, "stems": stems}


def matches(parts_terms, stems):
    """Whether a page's words match a part of the decision: two of its weighed words (its one,
    when it has only one)."""
    return any(terms and len(set(terms) & stems) >= min(2, len(terms)) for terms in parts_terms)


def covered(parts_terms, stems_by_page, kept, absent=()):
    """How the kept pages of one document match each part of the decision, {place from 1:
    "no", "one" or "yes"}: a page matches a part when it holds two of its weighed words. A part
    with one weighed word is matched by it: "yes" when that is its only word, "one" when the
    document lacks its others (`absent`: each part's words the document does not hold), since
    one word is thin ground. A part none of whose words the document holds is "no"; a part with
    no word of its own is left out."""
    out = {}
    for n, terms in enumerate(parts_terms, 1):
        lacking = absent[n - 1] if n <= len(absent) else []
        need = min(2, len(terms))
        if not need:
            if lacking:
                out[n] = "no"
        elif not any(len(set(terms) & stems_by_page[doc][p - 1]) >= need for doc, p in kept):
            out[n] = "no"
        else:
            out[n] = "one" if need == 1 and lacking else "yes"
    return out


# ---------------------------------------------------------------- gather


NEIGHBOURS = 8  # points of other sub-topics whose decision matches, at most


def neighbours(point, decision, decisions, top=NEIGHBOURS):
    """{point id: decision} of the points a reader may find the answers of in this point's pages
    (batch 2's reviewer: claims filed under the point whose input held the page): every other
    point of its sub-topic, and the points of other sub-topics whose decision shares two words or
    more with it, the most shared first."""
    sid = point.split("#")[0]
    mine = set(part_terms(decision_text(decision)))
    out, scored = {}, []
    for other, text in decisions.items():
        if other == point:
            continue
        if other.split("#")[0] == sid:
            out[other] = text
            continue
        shared = len(mine & set(part_terms(decision_text(text))))
        if shared >= 2:
            scored.append((-shared, other))
    for _, other in sorted(scored)[:top]:
        out[other] = decisions[other]
    return out


MISFILED_TOP = 3  # a point's statements most like the claim, averaged
MISFILED_MARGIN = 0.10  # how much better than its own point a neighbour must match


def _weights(texts):
    """{stem: weight} of a body of statements: a stem in fewer of them weighs more."""
    df = collections.Counter(w for t in texts for w in page_stems(t) - STOP)
    n = len(texts)
    return collections.defaultdict(
        lambda: math.log(n + 1), {w: math.log((n + 1) / (k + 1)) for w, k in df.items()}
    )


def _vector(text, weights):
    v = {w: weights[w] for w in page_stems(text) - STOP}
    return v, math.sqrt(sum(x * x for x in v.values())) or 1.0


def _cosine(a, b):
    (va, na), (vb, nb) = a, b
    if len(va) > len(vb):
        va, vb = vb, va
    return sum(x * vb[w] for w, x in va.items() if w in vb) / (na * nb)


def misfiled(claims, decisions, docs=(), others=None, weights=None):
    """[(claim id, its point, the point it fits better)]: a claim more like another point (of the
    decisions given: the point's own and its neighbours') than like its own, by
    MISFILED_MARGIN or more. A point is known by its decision line and by its other claims
    (`others`: {point: [claim]}, the bank's and the batch's; the claim itself never counts):
    the mean of the MISFILED_TOP closest, each word weighed by how rare it is among the
    statements (`weights`, from `_weights`). A decision line alone is a handful of words, and a
    claim of the sub-topic names its condition, which only one sibling's decision may hold: so
    95% of the flags by decision words alone were false (#511). With `docs` (the point's meta
    "docs"), only the points whose decision names the guideline the claim is from: a claim can
    be filed only under a point that names its source (the copy test's rule), so a claim of one
    guideline is not sent to a point of another that shares its words."""
    others = others or {}
    if weights is None:
        texts = [decision_text(t) for t in decisions.values()]
        texts += [c.get("statement") or "" for p in decisions for c in others.get(p, ())]
        texts += [c.get("statement") or "" for c in claims]
        weights = _weights(texts)
    profile = {
        p: [(None, _vector(decision_text(t), weights))]
        + [(o.get("id"), _vector(o.get("statement"), weights)) for o in others.get(p, ())]
        for p, t in decisions.items()
    }
    named = {p: {ei().tag_key(x) for x in named_sources(t)} for p, t in decisions.items()}
    out = []
    for c in claims:
        own = c.get("point")
        if own not in profile:
            continue
        v = _vector(c.get("statement"), weights)
        score = {}
        for p, vs in profile.items():
            near = sorted((_cosine(v, x) for i, x in vs if i is None or i != c.get("id")))
            near = near[-MISFILED_TOP:]
            score[p] = sum(near) / len(near)
        src = [d for d in docs if d.get("source") == c.get("source")]
        if src:
            keys = {ei().tag_key(src[0].get(k)) for k in ("tag", "named") if src[0].get(k)}
            score = {p: n for p, n in score.items() if p == own or named[p] & keys}
        best = max((p for p in score if p != own), key=lambda p: (score[p], p), default=None)
        if best and score[best] - score[own] >= MISFILED_MARGIN:
            out.append((c.get("id"), own, best))
    return out


def gather_point(lib, point, decision, claims=(), cap=CAP, urls=None, ocr=False, decisions=None):
    """(input text, meta, gaps) of one point: see the module's docstring. With `decisions`
    ({point id: decision line}) the input lists the point's neighbours (`neighbours`)."""
    parts = decision_parts(decision)
    tags = named_sources(decision)
    gaps = {
        "point": point,
        "parts": len(parts),
        "missing_sources": [],
        "no_card_rows": [],
        "no_body": [],
        "uncovered_parts": [],
        "weak_parts": [],
        "lacking_words": [],
        "empty_pages": [],
        "carried_over": [],
        "cut_pages": [],
        "derived_sources": [],
        "no_url": [],
    }
    meta = {"point": point, "docs": []}
    found = []
    for tag in tags:
        doc = lib.doc_of(tag)
        if doc is None:
            # fault 1: named, not in the library; of a replaced tag, its newest edition (#546)
            gaps["missing_sources"].append(lib.newest(tag) or tag)
        elif doc not in [d for _, d in found]:
            found.append((tag, doc))
    chosen, stems_by_page, weighed_all, absent_all, rows_of = {}, {}, {}, {}, {}
    for tag, doc in found:
        pages = lib.pages(doc)
        rows = lib.card_rows(point, tag)
        rows_of[doc] = rows
        if not rows:
            gaps["no_card_rows"].append(tag)
        numbers = sorted({r.get("number") for r in rows if r.get("number")}, key=number_key)
        picked, info = choose_pages(pages, lib.headings(doc), rows, parts, numbers)
        chosen[doc], stems_by_page[doc], weighed_all[doc] = picked, info["stems"], info["parts"]
        absent_all[doc] = info["absent"]
    # the word cap: card rows and their rationale are always kept; the rest by priority, the
    # documents taking turns, and every page left out is reported (fault 4)
    kept, used = set(), 0
    queue = []
    for k, (_tag, doc) in enumerate(found):
        ranked = sorted(chosen[doc].items(), key=lambda x: (x[1][0], -x[1][2], x[0]))
        for rank, (p, (prio, _why, _score)) in enumerate(ranked):
            queue.append((prio if prio <= 1 else 2 + prio, rank, k, doc, p))
    texts = {}
    for _prio, _rank, _k, doc, p in sorted(queue):
        text = lib.pages(doc)[p - 1]
        if n_words(text) < EMPTY:
            entry = {"tag": lib.docs[doc].get("tag"), "page": p, "words": n_words(text)}
            if ocr and lib.ocr:
                read = lib.ocr(lib.path(doc), p) or ""
                entry["ocr"] = "done" if n_words(read) >= EMPTY else "failed"
                if entry["ocr"] == "done":
                    text = "[text read by OCR from the page image]\n" + read
            else:
                entry["ocr"] = "not run"
            gaps["empty_pages"].append(entry)  # fault 5
        w = n_words(text)
        prio = chosen[doc][p][0]
        if prio > 1 and used + w > cap:
            gaps["cut_pages"].append(
                {"tag": lib.docs[doc].get("tag"), "page": p, "words": w, "why": chosen[doc][p][1]}
            )
            continue
        kept.add((doc, p))
        texts[(doc, p)] = text
        used += w
    # fault 6: every part of the decision matched by a kept page (a reference list or glossary
    # that names a part's words does not cover it); the best match of any source counts
    cover = [
        covered(
            weighed_all[d],
            stems_by_page,
            [x for x in kept if x[0] == d and not is_glossary(texts[x])],
            absent_all[d],
        )
        for _, d in found
    ]
    for n, part in enumerate(parts, 1):
        got = {c[n] for c in cover if n in c}
        lacking = sorted(
            set.intersection(*[set(absent_all[d][n - 1]) for _, d in found] or [set()])
        )
        if not found or (got and got == {"no"}):
            gaps["uncovered_parts"].append(part)
            if lacking:
                gaps["lacking_words"].append({"part": part, "words": lacking})
        elif got and "yes" not in got:
            gaps["weak_parts"].append({"part": part, "source lacks": lacking})
    head = [
        "POINT %s" % point,
        "DECISION: %s" % decision,
        "PARTS OF THE DECISION: " + " | ".join("%d. %s" % (n, p) for n, p in enumerate(parts, 1)),
    ]
    body = []
    for tag, doc in found:
        d = lib.docs[doc]
        pages = lib.pages(doc)
        mine = sorted(p for x, p in kept if x == doc)
        firsts = "\n".join(pages[:2])
        # a replaced tag is not this document's: its claims take the new edition's source
        src, url, derived = source_for(
            ([] if lib.newest(tag) else [tag]) + [d.get("tag")] + list(d.get("also") or []),
            d,
            # nor is a replaced edition's source taken by its url, which an amended guideline keeps
            [c for c in claims if not lib.newest((c.get("source") or {}).get("title"))],
            urls,
            firsts,
        )
        if derived:
            gaps["derived_sources"].append(tag)
        if not URL_RE.match(url or ""):
            gaps["no_url"].append(tag)
        carried = sorted(p for p in mine if CARRIED_RE.search(texts[(doc, p)]))
        crow = carried_rows(rows_of[doc], d.get("year"))
        for p in carried:
            gaps["carried_over"].append({"tag": d.get("tag"), "page": p})  # fault 7
        for r in crow:
            gaps["carried_over"].append({"tag": d.get("tag"), "row": r})
        # fault 2: a named source must give body text, not only its card rows and glossary
        row_pages = {int(r["page"]) for r in rows_of[doc] if r.get("page")}
        body_words = sum(
            n_words(texts[(doc, p)])
            for p in mine
            if p not in row_pages
            and not is_glossary(texts[(doc, p)])
            and (matches(weighed_all[doc], stems_by_page[doc][p - 1]) or not any(weighed_all[doc]))
        )
        if body_words < BODY_WORDS:
            gaps["no_body"].append(tag)
        body.append(
            "\n==== GUIDELINE %s (library doc %s, %d PDF pages, file %s)"
            % (d.get("tag"), doc, len(pages), d.get("file"))
        )
        body.append(
            "SOURCE FOR CLAIMS%s: %s\nURL FOR CLAIMS: %s"
            % (
                " (derived: no bank claim of this guideline yet)" if derived else "",
                json.dumps(src),
                url,
            )
        )
        if carried or crow:
            body.append(
                "NOTE: carried over from an earlier edition (pages %s%s): this document does not "
                "give their reasons; do not look for them."
                % (carried, "; rows %s" % crow if crow else "")
            )
        body.append("CARD ROWS (recommendations already on the topic card):")
        for r in rows_of[doc]:
            body.append(
                "- row %s | PDF p. %s | %s | %s"
                % (r.get("id"), r.get("page"), r.get("number") or "-", r.get("text"))
            )
        if not rows_of[doc]:
            body.append(
                "- none: the decision names this guideline; its pages were found by the decision's words"
            )
        body.append(
            "\nPAGES (%d pages, %d words):"
            % (len(mine), sum(n_words(texts[(doc, p)]) for p in mine))
        )
        for p in mine:
            body.append("\n---- PDF p. %d | why: %s" % (p, "; ".join(chosen[doc][p][1])))
            body.append(texts[(doc, p)].strip())
        meta["docs"].append(
            {
                "tag": d.get("tag"),
                "named": tag,
                "doc": doc,
                "file": d.get("file"),
                "pdf_pages": len(pages),
                "rows": [r.get("id") for r in rows_of[doc]],
                "row_pages": sorted(row_pages),
                "pages": mine,
                "words": sum(n_words(texts[(doc, p)]) for p in mine),
                "source": src,
                "url": url,
                "derived": derived,
            }
        )
    if any(
        gaps[k]
        for k in (
            "missing_sources",
            "no_url",
            "no_body",
            "uncovered_parts",
            "empty_pages",
            "cut_pages",
        )
    ):
        head.append("GAPS (read before writing; the gaps report has them too):")
        for tag in gaps["missing_sources"]:
            head.append("- named source not in the library: %s (no claims from it)" % tag)
        for tag in gaps["no_url"]:
            head.append(
                "- %s: no https url for claims, so the bank refuses its claims: write none from "
                "it (the session gives the url in urls.json and gathers the point again)" % tag
            )
        for tag in gaps["no_body"]:
            head.append("- %s: no body text found beyond its card rows" % tag)
        for part in gaps["uncovered_parts"]:
            head.append("- no page found for this part of the decision: %s" % part)
        for e in gaps["empty_pages"]:
            head.append("- %s p. %d has no text layer (OCR: %s)" % (e["tag"], e["page"], e["ocr"]))
        if gaps["cut_pages"]:
            head.append(
                "- pages left out by the word cap: %s"
                % ", ".join("%s p. %d" % (e["tag"], e["page"]) for e in gaps["cut_pages"])
            )
    sid = point.split("#")[0]

    # a lapsed claim is not one to avoid: its fact is what the new edition's pages give again
    # (nor is one about to lapse: the lapse runs after the pass in the weekly session)
    def gone(c):
        return c.get("standing") == "lapsed" or (
            cf().CLAIM_LAPSES.get(c.get("kind")) == "edition"
            and c.get("standing") != "withdrawn"
            and bool(lib.newest((c.get("source") or {}).get("title")))
        )

    lapsed = sum(1 for c in claims if c.get("point") == point and gone(c))
    claims = [c for c in claims if not gone(c)]
    again = [(t, lib.docs[d].get("tag")) for t, d in found if lib.newest(t)]
    if again:
        meta["replaced"] = [{"named": t, "tag": new} for t, new in again]
        head.append(
            "\nNEW EDITION: %s. %d claim(s) of this point lapse with the old edition and are "
            "not listed below: write the point's claims from these pages as for a point with "
            "none; a claim in a lapsed claim's exact words is refused, so word each afresh."
            % ("; ".join("%s is now read from %s" % x for x in again), lapsed)
        )
    mine_claims = [c for c in claims if c.get("point") == point]
    sub_claims = [
        c for c in claims if c.get("point", "").split("#")[0] == sid and c.get("point") != point
    ]
    seen = {c["id"] for c in mine_claims + sub_claims}
    keys = {ei().tag_key(x["source"].get("title")) for x in meta["docs"]} | {
        x["url"] for x in meta["docs"]
    }
    same = [
        c
        for c in claims
        if c["id"] not in seen
        and (ei().tag_key((c.get("source") or {}).get("title")) in keys or c.get("url") in keys)
    ]
    near = neighbours(point, decision, decisions or {})
    meta["decision"] = decision
    meta["neighbours"] = near
    if near:
        head.append(
            "\nOTHER DECISION POINTS NEAR THIS ONE (a fact that answers one of these and not "
            "this point is written as a claim of that point, at most %d such claims; one that "
            "answers none is not written):" % NEIGHBOUR_CAP
        )
        for other, text in sorted(near.items()):
            head.append("- %s: %s" % (other, text))
    meta["held"] = sum(1 for c in mine_claims if is_neighbour(c))
    if meta["held"]:
        head.append(
            "\nROOM: the bank already holds %d passage claim(s) of this point, written from "
            "other points' pages (below): write at most %d here."
            % (meta["held"], max(CLAIMS_CAP - meta["held"], 0))
        )
    head.append(
        "\nEXISTING BANK CLAIMS FOR THIS POINT AND ITS SUB-TOPIC %s (%d); do not duplicate:"
        % (sid, len(mine_claims) + len(sub_claims))
    )
    for c in mine_claims + sub_claims:
        head.append(
            "- [%s] %s %s (%s, %s)"
            % (c["kind"], c["point"], c["statement"], c["source"].get("title"), c.get("locator"))
        )
    head.append(
        "\nOTHER BANK CLAIMS OF THE SAME GUIDELINE(S), other points (%d); do not duplicate these either:"
        % len(same)
    )
    for c in same:
        head.append(
            "- [%s] %s %s (%s, %s)"
            % (c["kind"], c["point"], c["statement"], c["source"].get("title"), c.get("locator"))
        )
    meta["words"] = sum(x["words"] for x in meta["docs"])
    meta["bank_claims"] = len(mine_claims) + len(sub_claims) + len(same)
    meta["parts"] = parts
    return "\n".join(head + body) + "\n", meta, gaps


GAP_KINDS = (
    ("missing_sources", "named source not in the library"),
    ("no_body", "source gives no body text beyond card rows"),
    ("uncovered_parts", "part of the decision no page matches"),
    ("lacking_words", "words of an unmatched part the source does not use"),
    ("weak_parts", "part matched by one word only (its other words are not in the source)"),
    ("empty_pages", "page with no text layer"),
    ("carried_over", "statement carried over from an earlier edition"),
    ("cut_pages", "page cut by the word cap"),
    ("no_card_rows", "named source without card rows (gathered by the decision's words)"),
    ("no_url", "source with no https url for claims (give it in urls.json, gather again)"),
    ("derived_sources", "source with no bank claim yet (check title, body, year, url)"),
)


def gaps_markdown(all_gaps):
    """The gaps report: ids, tags, pages and counts, never wording (a part of a decision is the
    blueprint's own text)."""
    out = ["# Gaps report", ""]
    out.append("| Gap | Points | Items |")
    out.append("|---|---|---|")
    for key, label in GAP_KINDS:
        pts = [g for g in all_gaps if g.get(key)]
        out.append("| %s | %d | %d |" % (label, len(pts), sum(len(g[key]) for g in pts)))
    out.append("")
    for g in all_gaps:
        lines = []
        for key, label in GAP_KINDS:
            for item in g.get(key, []):  # a gaps.json from before a kind was added
                if isinstance(item, dict):
                    item = ", ".join("%s %s" % (k, v) for k, v in item.items())
                lines.append("- %s: %s" % (label, item))
        if lines:
            out += ["## %s" % g["point"], ""] + lines + [""]
    return "\n".join(out) + "\n"


def gather(lib, points, out, claims=(), cap=CAP, urls=None, ocr=False, decisions=None):
    """Writes `out/in/<point>.txt`, `out/meta.json`, `out/gaps.json` and `out/gaps.md`; a point
    already in meta.json is kept unless it is gathered again. Also makes the readers' `out/`,
    `log/` and `work/` folders, so a scratch file has its place in the batch folder (#515).
    Returns the gaps."""
    for sub in ("in", "out", "log", "work"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    decisions = decisions or lib.decisions()
    meta = _read_json(os.path.join(out, "meta.json"), {})
    gaps = {g["point"]: g for g in _read_json(os.path.join(out, "gaps.json"), [])}
    for point in points:
        if point not in decisions:
            gaps[point] = dict(point=point, error="no such point in the topic cards or blueprint")
            continue
        text, m, g = gather_point(lib, point, decisions[point], claims, cap, urls, ocr, decisions)
        with open(os.path.join(out, "in", point + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
        meta[point], gaps[point] = m, g
    _write_json(os.path.join(out, "meta.json"), meta)
    ordered = [gaps[p] for p in sorted(gaps) if "error" not in gaps[p]]
    _write_json(os.path.join(out, "gaps.json"), ordered)
    with open(os.path.join(out, "gaps.md"), "w", encoding="utf-8") as fh:
        fh.write(gaps_markdown(ordered))
    return [gaps[p] for p in points if p in gaps]


def all_decisions(lib, blueprint=None):
    """{point id: decision} of the blueprint (given, or as evidence_index finds it) and of the
    library's topic cards."""
    out = {}
    path = ei().blueprint_path(blueprint)
    if path:
        with open(path, encoding="utf-8") as fh:
            for sid, n, text, _tags in ei().blueprint_points(json.load(fh)):
                out["%s#%d" % (sid, n)] = text
    out.update(lib.decisions())
    return out


def _read_json(path, default):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


# ---------------------------------------------------------------- copytest


def claim_id(point, statement, neighbour=False):
    """The id of a claim of `point`: `pas-` and a hash for a claim of the point's own pass,
    `nbr-` for one written from a neighbouring point's pages (`point` is then the neighbour the
    claim is filed under, not the point whose file holds it)."""
    digest = hashlib.sha256(("%s|%s" % (point, statement)).encode()).hexdigest()[:16]
    return (NEIGHBOUR if neighbour else PASSAGE) + digest


def is_neighbour(claim):
    return str(claim.get("id", "")).startswith(NEIGHBOUR)


def passage_count(claims):
    """{point: how many claims of the passage pass (`pas-` or `nbr-`) it holds}; a lapsed or
    withdrawn claim holds no room (#546)."""
    return collections.Counter(
        c.get("point")
        for c in claims
        if str(c.get("id", "")).startswith((PASSAGE, NEIGHBOUR))
        and c.get("standing") not in ("withdrawn", "lapsed")
    )


# ---------------------------------------------------------------- the kind screen (#513)
#
# Signing is gated on `dose` and `threshold`, and on a figure under another kind (the engine's
# `claim_needs_signature` in claims_format.py, the one copy of the screen; the bank's check.py
# holds it word for word). The pass flags such claims for the reader (a copytest note) and the
# checker (`report`'s `kind_check`), so the label is right where it is written: a dose lapses
# on its product text and a threshold with its edition, and the signing page orders by kind.

CLAIMS_FORMAT = "claims_format.py"
REPO_CLAIMS_FORMAT = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", CLAIMS_FORMAT
)


def cf():
    """claims_format.py from beside this file (the claims-weekly run copies it into its tools
    folder), else from the plugin of the repository this file is in."""
    if "cf" not in _MODULES:
        here = os.path.dirname(os.path.abspath(__file__))
        for path in (os.path.join(here, CLAIMS_FORMAT), os.path.join(here, REPO_CLAIMS_FORMAT)):
            if os.path.isfile(path):
                spec = importlib.util.spec_from_file_location("claims_format", path)
                module = importlib.util.module_from_spec(spec)
                keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
                try:
                    spec.loader.exec_module(module)
                finally:
                    sys.dont_write_bytecode = keep
                _MODULES["cf"] = module
                break
        else:
            raise SystemExit("claims_format.py is neither beside passage_claims.py nor in its repo")
    return _MODULES["cf"]


def kind_flag(claim):
    """True when a claim of a kind signing does not gate holds what may be a dose or a cut-off
    (a recommendation or mechanism with a figure, epidemiology with a compared figure)."""
    return cf().claim_figure_flag(claim)


KIND_NOTE = (
    "kind: a %s with a figure: by the kind tests in order, a dose (any amount, frequency or "
    "duration of a drug) is `dose` and a cut-off, target, time window or interval that changes "
    "what is done is `threshold`; otherwise it stays (signing is gated on those two kinds)"
)


def copytest_point(lib, point, meta, input_text, claims, checked=None):
    """[(claim id, [faults], [notes])] of the claims in a point's file. The eight-word test
    compares a statement with the point's input and with EVERY page of the point's named sources
    (fault 8: a fact may be filed under the point it belongs to, whatever input held its page).
    A claim whose `point` is a neighbour the input lists is a neighbour claim (#514): its id is
    `nbr-` over that point, its source is still one of this point's (the pages it was read on),
    the neighbour's decision must name that guideline, and a file holds NEIGHBOUR_CAP at most."""
    near = meta.get("neighbours") or {}
    others = 0
    cut = input_text.find("\n==== GUIDELINE")
    base = grams(eight_words(input_text[cut:] if cut >= 0 else ""))
    whole = {}
    for d in meta["docs"]:
        whole[d["doc"]] = grams(eight_words("\n".join(lib.pages(d["doc"]))))
    out, seen = [], set()
    for c in claims:
        faults, notes = [], []
        keys = set(c)
        if FIELDS - keys:
            faults.append("missing " + ",".join(sorted(FIELDS - keys)))
        if keys - FIELDS - OPTIONAL:
            faults.append("extra " + ",".join(sorted(keys - FIELDS - OPTIONAL)))
        st = c.get("statement") or ""
        home = c.get("point")
        other = home != point and home in near
        want = claim_id(home if other else point, st, neighbour=other)
        if c.get("id") != want:
            faults.append("id should be " + want)
        if c.get("id") in seen:
            faults.append("duplicate id")
        seen.add(c.get("id"))
        if home != point and not other:
            faults.append("point must be %s, or a neighbouring point its input lists" % point)
        if other:
            others += 1
            if others > NEIGHBOUR_CAP:
                faults.append(
                    "more than %d claims for neighbouring points: keep the %d they need most"
                    % (NEIGHBOUR_CAP, NEIGHBOUR_CAP)
                )
        if not st or len(st) > 500:
            faults.append("statement length %d" % len(st))
        if MARKUP_RE.search(st) or LINK_RE.search(st):
            faults.append("markup, link or line break in statement")
        if INSTRUCTION_RE.search(st):
            faults.append("a word the bank reads as an instruction to a model: reword")
        if c.get("kind") not in KINDS:
            faults.append("kind")
        if c.get("tier") != 1 or c.get("standing") != "checked" or c.get("origin") != "library":
            faults.append("tier/standing/origin")
        if checked and c.get("checked") != checked:
            faults.append("checked must be " + checked)
        if "anchor" in c:
            faults.append("no anchor")
        s = c.get("source") or {}

        def same(d, s=s):
            if d["source"] == s:
                return True
            strip = lambda x: {k: v for k, v in x.items() if k != "body"}  # noqa: E731 - a key
            return d.get("derived") and strip(d["source"]) == strip(s) and bool(s.get("body"))

        docs = [d for d in meta["docs"] if same(d)]
        if not docs:
            faults.append("source must be one of the point's SOURCE FOR CLAIMS lines")
        elif not URL_RE.match(docs[0]["url"] or ""):
            faults.append(
                "the source has no https url for claims, so the bank refuses it: the session "
                "gives one in urls.json and gathers the point again"
            )
        elif c.get("url") != docs[0]["url"]:
            faults.append("url must be %s" % docs[0]["url"])
        if other and docs:
            keys = {ei().tag_key(docs[0].get(k)) for k in ("tag", "named") if docs[0].get(k)}
            if not keys & {ei().tag_key(tag) for tag in named_sources(near[home])}:
                faults.append(
                    "%s does not name this guideline: a claim is filed only under a point that "
                    "names its source" % home
                )
        m = re.fullmatch(r"p\. (\d+)", c.get("locator") or "")
        if not m:
            faults.append("locator must be 'p. N'")
        g = grams(eight_words(st))
        hit = g & base
        for d in meta["docs"]:
            hit |= g & whole[d["doc"]]
        if m and docs:
            page = int(m.group(1))
            if not 1 <= page <= docs[0]["pdf_pages"]:
                faults.append(
                    "page %d is not a page of the source (1-%d)" % (page, docs[0]["pdf_pages"])
                )
            elif page not in docs[0]["pages"]:
                notes.append("page %d is outside the input: the checker reads it" % page)
        if hit:
            words = eight_words(st)
            pos = sorted({i + 1 for i in range(len(words) - 7) if tuple(words[i : i + 8]) in hit})
            faults.append("eight-word overlap starting at word(s) %s of the statement" % pos)
        if kind_flag(c):
            notes.append(KIND_NOTE % c["kind"])
        out.append((c.get("id"), faults, notes))
    return out


# ---------------------------------------------------------------- dups


def _norm(s):
    return " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (s or "").lower()))


def _toks(s):
    return {w for w in _norm(s).split() if w not in STOP}


def dup_score(a, b):
    """Overlap of two statements, scored against the shorter (a short claim wholly inside a
    longer one is a duplicate), or their character sequence ratio, whichever is higher."""
    if _norm(a) == _norm(b):
        return 1.0
    ta, tb = _toks(a), _toks(b)
    if not ta or not tb:
        return 0.0
    c = len(ta & tb) / min(len(ta), len(tb))
    if min(len(ta), len(tb)) < 5:
        c *= 0.9
    return max(c, difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio())


def _src_keys(c):
    return {
        ("t", ei().tag_key((c.get("source") or {}).get("title"))),
        ("u", (c.get("url") or "").lower()),
    }


def find_dups(new, bank):
    """[(score, "DUP"|"NEAR", claim, other, where)] over the whole batch at once: every new
    claim against every bank claim and every other new claim of the same source (fault 9:
    readers of different points write the same fact)."""
    out = []
    by_src = collections.defaultdict(list)
    for c in bank:
        for k in _src_keys(c):
            by_src[k].append(("bank", c))
    for c in new:
        for k in _src_keys(c):
            by_src[k].append(("batch", c))
    done = set()
    # a claim written again in a lapsed claim's words takes its id, which one file cannot hold
    # twice (#546); a batch claim already merged meets itself here and is no fault
    gone = {(c.get("point"), c["id"]): c for c in bank if c.get("standing") == "lapsed"}
    for c in new:
        o = gone.get((c.get("point"), c["id"]))
        if o is not None:
            out.append((1.0, "DUP", c, o, "bank, lapsed, same id: reword"))
    for c in new:
        for k in _src_keys(c):
            for where, o in by_src[k]:
                if o["id"] == c["id"]:
                    continue
                pair = tuple(sorted((c["id"], o["id"])))
                if pair in done:
                    continue
                done.add(pair)
                s = dup_score(c["statement"], o["statement"])
                if s >= NEAR:
                    if where == "batch":
                        where = "same point" if o["point"] == c["point"] else "other point"
                    out.append((round(s, 2), "DUP" if s >= DUP else "NEAR", c, o, where))
    return sorted(out, key=lambda x: (-x[0], x[2]["id"]))


# ---------------------------------------------------------------- report, select


def log_notes(folder):
    """{point: the third line of its log and what follows}, where that is more than a bare claim
    count: a reader's words on a point that went wrong, or on a page that answers no point
    listed. The batch folder is removed at the end of a run, so `report` carries them out."""
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "log", "*.txt"))):
        with open(f, encoding="utf-8", errors="replace") as fh:
            rest = " ".join(" ".join(fh.read().splitlines()[2:]).split())
        if rest and not rest.isdigit():
            out[os.path.basename(f)[: -len(".txt")]] = rest[:300]
    return out


def report(folder, cap=CLAIMS_CAP, bank=()):
    """The batch's counts and lists (see the module's docstring). `bank`: the bank's claims, by
    which `misfiled` knows the neighbouring points (without them, only by the batch's claims and
    the decision lines)."""
    meta = _read_json(os.path.join(folder, "meta.json"), {})
    gaps = _read_json(os.path.join(folder, "gaps.json"), [])
    per, wrong, kind_check = {}, [], []
    kinds, domains = collections.Counter(), collections.Counter()
    batch = {}
    for f in sorted(glob.glob(os.path.join(folder, "out", "*.jsonl"))):
        batch[os.path.basename(f)[: -len(".jsonl")]] = load_jsonl([f])
    ids = {c.get("id") for cs in batch.values() for c in cs}
    others = collections.defaultdict(list)
    kept = [c for c in bank if c.get("id") not in ids]  # a batch claim in the bank counts once
    for c in kept:
        others[c.get("point")].append(c)
    held = passage_count(kept)  # the passage claims each point already holds in the bank
    # a neighbour claim (#514) belongs to the point it names, not to the file it is in
    batch = {
        point: [c if is_neighbour(c) and c.get("point") else dict(c, point=point) for c in claims]
        for point, claims in batch.items()
    }
    total, neighbour = collections.Counter(), []
    for point, claims in batch.items():
        for c in claims:
            others[c["point"]].append(c)
            total[c["point"]] += 1
            if is_neighbour(c):
                neighbour.append({"id": c.get("id"), "from": point, "point": c["point"]})
    texts = [c.get("statement") or "" for cs in others.values() for c in cs]
    texts += [decision_text(m.get("decision")) for m in meta.values() if m.get("decision")]
    weights = _weights(texts)
    for point, claims in batch.items():
        per[point] = sum(1 for c in claims if not is_neighbour(c))
        if point in meta and meta[point].get("decision"):
            near = dict(meta[point].get("neighbours") or {})
            near[point] = meta[point]["decision"]
            wrong += misfiled(claims, near, meta[point].get("docs") or (), others, weights)
        for c in claims:
            kinds[c.get("kind")] += 1
            domains[c["point"].split("-")[0]] += 1
            if kind_flag(c):
                kind_check.append({"id": c.get("id"), "point": c["point"], "kind": c.get("kind")})
    return {
        "points": len(meta),
        "claims": sum(total.values()),
        "per_point": per,
        # fault 10; with the neighbour claims filed under the point, the batch's and the bank's
        "over_cap": sorted(p for p, n in total.items() if n + held[p] > cap),
        "under_two": sorted(p for p, n in per.items() if n < 2),
        "no_claims_file": sorted(p for p in meta if p not in per),
        # claims written for a neighbouring point from this point's pages (#514)
        "neighbour": neighbour,
        # what the readers wrote on their logs' third lines beyond a count
        "log_notes": log_notes(folder),
        # claims more like a neighbouring point (its decision and claims) than like their own
        "misfiled": [{"id": i, "point": p, "better": b} for i, p, b in wrong],
        # claims of a kind signing does not gate that may hold a dose or a cut-off (#513)
        "kind_check": kind_check,
        "kinds": dict(kinds),
        "domains": dict(domains),
        "gaps": {k: sum(len(g.get(k, [])) for g in gaps) for k, _ in GAP_KINDS},
    }


CHECKS_FILE = "guideline_checks.json"
REPO_CHECKS = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "templates", CHECKS_FILE
)
SUCCESSORS_FILE = "successors.json"  # at the bank's root: the editions the owner confirmed


def successors(bank=None, checks=None):
    """{tag key: successor tag}, the successors on record, from the two sources of the bank's
    `audit.py lapse` by its rule: a tag the central checks call `superseded` in every set that
    holds it (`checks`, else `guideline_checks.json` beside this file, else the repository's),
    and over them the owner's rows in the bank's `successors.json`."""
    here = os.path.dirname(os.path.abspath(__file__))
    found = {}
    for path in (checks, os.path.join(here, CHECKS_FILE), os.path.join(here, REPO_CHECKS)):
        if path and os.path.isfile(path):
            seen = collections.defaultdict(list)
            for group in (_read_json(path, {}).get("sets") or {}).values():
                for r in group.get("records") or []:
                    new = r.get("superseded_by") if r.get("status") == "superseded" else None
                    seen[ei().tag_key(r.get("tag"))].append(new if isinstance(new, str) else None)
            found = {k: v[0] for k, v in seen.items() if all(v) and ei().tag_key(v[0]) != k}
            break
    rows = _read_json(os.path.join(bank, SUCCESSORS_FILE), []) if bank else []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get("tag") and r.get("successor"):
            found[ei().tag_key(r["tag"])] = r["successor"]
    return found


def due_again(lib, bank):
    """The points to write again (#546): each holds a lapsed claim of a guideline whose newest
    edition the library holds, and no passage claim (`pas-`) from that edition yet. The lapsed
    claim may be the row pass's (`lib-`), which no task writes any more: the passage pass is
    what writes its point again. A point the new edition gave no claim comes back each time:
    the report names it (`no_claims_file`)."""
    title = lambda c: ei().tag_key((c.get("source") or {}).get("title"))  # noqa: E731 - a key
    have = collections.defaultdict(set)
    for c in bank:
        if str(c.get("id", "")).startswith(PASSAGE):
            have[c.get("point")].add(title(c))
    out = set()
    for c in bank:
        old = (c.get("source") or {}).get("title") if c.get("standing") == "lapsed" else None
        doc = lib.doc_of(old) if old and lib.newest(old) else None
        if doc is not None:
            names = [lib.docs[doc].get("tag")] + list(lib.docs[doc].get("also") or [])
            if not have[c.get("point")] & {ei().tag_key(t) for t in names if t}:
                out.add(c.get("point"))
    return out


def select(points, bank, n, prefer=(), only=(), exclude=(), seed=4420, again=()):
    """N point ids from `points` ({id: decision}) with no passage claim in the bank (`pas-`),
    not excluded: the preferred domains first, each group in the seed's order. A `nbr-` claim
    (written for the point from a neighbour's pages, #514) does not count: the point has not
    had its own pass. The points of `again` (`due_again`) are taken first, whatever they hold."""
    done = {c["point"] for c in bank if str(c.get("id", "")).startswith(PASSAGE)} - set(again)
    pool = sorted(
        p
        for p in points
        if p not in done and p not in exclude and (not only or p.split("-")[0] in only)
    )
    rng = random.Random(seed)
    groups = [
        [p for p in pool if p in again],
        [p for p in pool if p not in again and p.split("-")[0] in prefer],
        [p for p in pool if p not in again and p.split("-")[0] not in prefer],
    ]
    for g in groups:
        rng.shuffle(g)
    return sorted(sum(groups, [])[:n])


# ---------------------------------------------------------------- command line


FROM_INDEX = (
    "read the pages from DIR/library.db and DIR/cards.jsonl (the private index, unpacked) "
    "instead of the PDFs of a library folder; leave the `library` argument out"
)
POINTS = "point ids, separated by spaces or commas; the option may be repeated"


def point_ids(values):
    """The point ids of a `--points` option, given once or repeated, each value one id or
    several separated by commas or spaces (#510: a comma list was read as one id)."""
    return [p for v in values or [] for p in re.split(r"[,\s]+", v) if p]


def run_copytest(lib, folder, named, checked):
    """`copytest` of the command line: its exit code. A named point that is not in the batch is
    a usage error (2); a named point with no claims, or a run that read no claim at all (a wrong
    folder, files not written yet), fails (1), so that no empty run can read as a pass (#510).
    With no point named, a point with no claims file is only listed: `report` names those."""
    meta_path = os.path.join(folder, "meta.json")
    if not os.path.isfile(meta_path):
        print("%s: no meta.json, so not a gathered batch folder: nothing was tested" % folder)
        return 2
    meta = _read_json(meta_path, {})
    unknown = [p for p in named if p not in meta]
    if unknown:
        print("not points of this batch (meta.json): %s: nothing was tested" % ", ".join(unknown))
        return 2
    bad = total = 0
    empty = []
    for point in named or sorted(meta):
        path = os.path.join(folder, "out", point + ".jsonl")
        claims = load_jsonl([path]) if os.path.isfile(path) else []
        if not claims:
            empty.append(point)
            print(
                "%s %s"
                % (point, "FAIL: no claims file" if not os.path.isfile(path) else "FAIL: no claims")
                if named
                else "%s: no claims file" % point
            )
            continue
        with open(os.path.join(folder, "in", point + ".txt"), encoding="utf-8") as fh:
            text = fh.read()
        for cid, faults, notes in copytest_point(lib, point, meta[point], text, claims, checked):
            total += 1
            bad += bool(faults)
            print("%s %s %s" % (point, cid, "OK" if not faults else "FAIL: " + "; ".join(faults)))
            for note in notes:
                print("    note: " + note)
    if not total:
        print("no claims read in %s: nothing was tested" % ", ".join(empty or ["the batch"]))
        return 1
    if named:
        bad += len(empty)  # a point asked for and not tested is a failing point, not a pass
    tail = "; %d points with no claims: %s" % (len(empty), ", ".join(empty)) if empty else ""
    print("%d claims, %d failing%s" % (total, bad, tail))
    return 1 if bad else 0


# ---------------------------------------------------------------- newer editions (#517)

YEAR_RE = re.compile(r"\b(?:19|20)\d\d\b")
EDITION_WORDS = frozenset(("update", "updated", "focused", "expedited", "and"))


def tag_family(tag):
    """(family, year) of a guideline tag: the tag folded as the bank compares titles, without
    its years and the words an update adds; the latest year in it, or None."""
    years = [int(y) for y in YEAR_RE.findall(str(tag or ""))]
    words = cf()._claim_title({"source": YEAR_RE.sub(" ", str(tag or ""))}).split()
    family = " ".join(w for w in words if w not in EDITION_WORDS)
    return family, (max(years) if years else None)


def library_tags(db_path):
    """The tags of the library's documents, from its database alone (no passage is read)."""
    db = sqlite3.connect(db_path)
    try:
        docs = [json.loads(j) for (j,) in db.execute("select json from documents")]
    finally:
        db.close()
    return sorted({d["tag"] for d in docs if d.get("tag")})


def editions(tags, claims, recorded=()):
    """{"to_confirm": [...], "not_in_library": [...]}: the bank's sources with claims that lapse
    with an edition, set against the library's tags. `recorded` holds the tags that already
    have a successor on record. Tags and counts only."""
    key = lambda t: cf()._claim_title({"source": t})  # noqa: E731 - a key
    held = {key(t) for t in tags}
    families = collections.defaultdict(list)
    for t in tags:
        family, year = tag_family(t)
        if year:
            families[family].append((year, t))
    done = {key(t) for t in recorded}
    live, name = collections.Counter(), {}
    for c in claims:
        source = c.get("source")
        title = source.get("title") if isinstance(source, dict) else source
        if (
            title
            and cf().CLAIM_LAPSES.get(c.get("kind")) == "edition"
            and c.get("standing") not in ("withdrawn", "lapsed")
        ):
            live[key(title)] += 1
            name.setdefault(key(title), str(title))
    to_confirm, gone = [], []
    for k in sorted(live):
        if k in done:
            continue
        family, year = tag_family(name[k])
        # a tag with no year can only be told from its family's dated tag once it is gone
        later = [(y, t) for y, t in families[family] if key(t) != k and y > (year or 0)]
        if later and (year or k not in held):
            to_confirm.append(
                {"tag": name[k], "successor": max(later)[1], "claims": live[k], "held": k in held}
            )
        elif k not in held:
            gone.append({"tag": name[k], "claims": live[k]})
    return {"to_confirm": to_confirm, "not_in_library": gone}


def open_library(a, ocr=None):
    """The library of a command's arguments: the index folder with `--from-index`, else the
    library folder."""
    if a.from_index:
        return Library(a.from_index, from_index=True)
    return Library(a.library, ocr=ocr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("library", nargs="?")
    s.add_argument("--bank", required=True)
    s.add_argument("-n", type=int, default=100)
    s.add_argument("--prefer", default="")
    s.add_argument("--only", default="")
    s.add_argument("--exclude", nargs="*", default=[])
    s.add_argument("--seed", type=int, default=4420)
    s.add_argument("--out")
    s.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    g = sub.add_parser("gather")
    g.add_argument("library", nargs="?")
    g.add_argument("points")
    g.add_argument("--out", required=True)
    g.add_argument("--bank")
    g.add_argument("--cap", type=int, default=CAP)
    g.add_argument("--ocr", action="store_true")
    g.add_argument("--urls")
    g.add_argument("--points", dest="only", nargs="*", action="extend", help=POINTS)
    g.add_argument("--blueprint", help="blueprint.json, for the neighbours of points without cards")
    g.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    c = sub.add_parser("copytest")
    c.add_argument("library", nargs="?")
    c.add_argument("folder")
    c.add_argument("--points", nargs="*", action="extend", help=POINTS)
    c.add_argument("--checked")
    c.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    d = sub.add_parser("dups")
    d.add_argument("folder")
    d.add_argument("--bank", required=True)
    d.add_argument("--show", action="store_true")
    r = sub.add_parser("report")
    r.add_argument("folder")
    r.add_argument("--cap", type=int, default=CLAIMS_CAP)
    r.add_argument("--bank", help="a checkout of the bank: misfiled compares with its claims")
    e = sub.add_parser("editions")
    e.add_argument("library", nargs="?")
    e.add_argument("--bank", required=True)
    e.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    a = ap.parse_args(argv)

    if a.cmd in ("select", "gather", "copytest", "editions") and not (a.library or a.from_index):
        print("give the library folder, or --from-index DIR")
        return 2
    if a.cmd == "gather" and a.from_index and a.ocr:
        print("--ocr reads page images, and --from-index has none: use one or the other")
        return 2
    if a.cmd == "editions":
        base = a.from_index or os.path.join(a.library, "_index")
        tags = library_tags(os.path.join(base, "library.db"))
        recorded = [
            r.get("tag")
            for r in _read_json(os.path.join(a.bank, "successors.json"), [])
            if isinstance(r, dict)
        ]
        claims = bank_claims(a.bank)
        out = editions(tags, claims, recorded)
        out["library_tags"] = len(tags)
        out["bank_claims"] = len(claims)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "select":
        lib = open_library(a)
        lib.follow(successors(a.bank))
        bank = bank_claims(a.bank)
        # a point whose guideline was replaced may have lost its topic card with the old file:
        # the blueprint still holds it
        points = dict(lib.decisions())
        for p, t in all_decisions(lib).items():
            if p not in points and any(lib.newest(x) for x in named_sources(t)):
                points[p] = t
        decisions = {
            p: t
            for p, t in points.items()
            if any(lib.doc_of(x) is not None for x in named_sources(t))
        }
        again = due_again(lib, bank) & set(decisions)
        exclude = set()
        for f in a.exclude:
            exclude |= set(_read_json(f, []))
        split = lambda x: {y.strip() for y in x.split(",") if y.strip()}  # noqa: E731 - a key
        chosen = select(
            decisions, bank, a.n, split(a.prefer), split(a.only), exclude, a.seed, again
        )
        if a.out:
            _write_json(a.out, chosen)
        print(
            "%d points (%s)"
            % (len(chosen), dict(collections.Counter(p.split("-")[0] for p in chosen)))
        )
        if again:
            print(
                "%d written again after a lapse: %s"
                % (len(again & set(chosen)), " ".join(sorted(again & set(chosen))))
            )
        return 0
    if a.cmd == "gather":
        here = os.path.dirname(os.path.realpath(__file__))
        if os.path.realpath(a.out).startswith(here + os.sep) or os.path.realpath(a.out) == here:
            # the inputs hold guideline text: never inside this repository
            print("--out must be outside the repository (the inputs hold guideline text)")
            return 2
        lib = open_library(a, ocr_page if a.ocr and ocr_available() else None)
        if a.ocr and not lib.ocr:
            print(
                "OCR asked for, but pdftoppm or tesseract is missing: empty pages are only flagged"
            )
        lib.follow(successors(a.bank))
        points = point_ids(a.only) or _read_json(a.points, [])
        urls = _read_json(a.urls, {}) if a.urls else None
        got = gather(
            lib,
            points,
            a.out,
            bank_claims(a.bank),
            a.cap,
            urls,
            a.ocr,
            all_decisions(lib, a.blueprint),
        )
        for gp in got:
            if "error" in gp:
                print("%s: %s" % (gp["point"], gp["error"]))
                continue
            print(
                "%s: missing %d, no url %d, no body %d, uncovered parts %d, weak parts %d, "
                "empty pages %d, carried %d, cut %d"
                % (
                    gp["point"],
                    len(gp["missing_sources"]),
                    len(gp["no_url"]),
                    len(gp["no_body"]),
                    len(gp["uncovered_parts"]),
                    len(gp["weak_parts"]),
                    len(gp["empty_pages"]),
                    len(gp["carried_over"]),
                    len(gp["cut_pages"]),
                )
            )
        print("gaps report: %s" % os.path.join(a.out, "gaps.md"))
        return 0
    if a.cmd == "copytest":
        return run_copytest(open_library(a), a.folder, point_ids(a.points), a.checked)
    if a.cmd == "dups":
        new = load_jsonl(sorted(glob.glob(os.path.join(a.folder, "out", "*.jsonl"))))
        bank = bank_claims(a.bank)
        found = find_dups(new, bank)
        for score, tag, x, o, where in found:
            print(
                "%s %.2f %s (%s) vs %s %s (%s)"
                % (tag, score, x["id"], x["point"], where, o["id"], o["point"])
            )
            if a.show:
                print("    new:   " + x["statement"])
                print("    other: " + o["statement"])
        n_dup = sum(1 for f in found if f[1] == "DUP")
        print(
            "%d batch claims against each other and %d bank claims: %d DUP, %d NEAR"
            % (len(new), len(bank), n_dup, len(found) - n_dup)
        )
        return 1 if n_dup else 0
    if a.cmd == "report":
        rep = report(a.folder, a.cap, bank_claims(a.bank))
        print(json.dumps(rep, indent=1))
        return 1 if rep["over_cap"] else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
