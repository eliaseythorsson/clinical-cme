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
                              [--date YYYY-MM-DD]
        N decision points that have no passage claim in the bank yet (no claim whose id begins
        `pas-`) and at least one named source in the library: the domains of `--prefer` first,
        then the rest, each in an order drawn by the seed. A `nbr-` claim does not count.
        A point with claims that lapsed with their guideline (the passage pass's or the row
        pass's, `lib-`) is taken again, first, once the library holds the new edition and the
        point has no passage claim from it yet (#546). A point the bank's record says a pass
        left empty (`empty/`, below) is left for eight weeks after that pass (`--date`, default
        today), or until a document of its sources changes (#549). A point with a passage claim
        is taken again, after the lapsed ones and before the rest, when a named source the
        library holds gave it no live `pas-` claim (#581: its pass drew on one source only, or
        its one `pas-` claim was added by hand), unless the record holds it.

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
        (`kind_check`: id, point, kind), the points a reader finished with no claim of their
        own (`empty`), and those of them the bank's record already holds (`empty_again`, for
        the owner's list), and the points a reader finished with claims of their own but none
        from a named source it was given (`short`: {point: [tags]}, #581). Exit 1 over the cap.

    python3 passage_claims.py empty LIBRARY FOLDER --bank BANK --write CLONE [--date YYYY-MM-DD]
        The bank's record of points left empty (#549), `empty/<DOMAIN>/<sub-topic>.jsonl`, a
        point a line: {"point", "date", "tries", "sources": {each tag the decision names: the
        hash of the library's file for it, or null}}. Writes into CLONE (a clone of the bank)
        the files of the sub-topics it changes: the batch's `empty` and `short` points recorded
        (today, one more try, their sources' files now), the record's points that now have a
        claim of their own from every named source the library holds taken out (a file left
        with none is removed). Prints `recorded`, `again` (left empty twice or more: the
        owner's list), `removed`, `short` (those recorded short of a source, #581) and `files`.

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

The pass writes guideline claims (tier 1) and nothing else (#794). A document whose record in the
library gives a `type` other than guideline or product text (a review, a trial, or a type that
could not be told) gives no claims: `select` takes no point for it alone, `gather` lists it
(`not_guideline`) and leaves its pages out, and `copytest` faults a claim of it. A document
without a type is taken for a guideline because a decision point cites its tag, unless that tag
only says that there is no guideline (`expert review`).

A decision names its guideline by the blueprint's tag, which is never rewritten. `select` and
`gather` therefore follow the successors on record (#546): the central checks' tags that every
set's edition answer calls superseded (a region's own guideline is left out, #583;
`guideline_checks.json` beside this file, else the repository's), and
over them the owner's rows in the bank's `successors.json` (`--bank`), the same two sources by
the same rule and by the same readers as the bank's `audit.py lapse`, which holds
`passage_editions.py`'s readers word for word (#569): a `successors.json` or checks file it
refuses is refused here too, exit 2. A replaced tag reads the newest
edition's document, or none when the library does not hold it (the successor is then the
missing source: nothing more is written from an edition whose claims lapse). Its claims take
the new document's source; the old edition's card rows are not used; lapsed claims are not listed
among those to avoid, since they are what is written again. `dups` faults a claim that takes a
lapsed claim's id (the same point and words), or an id that another claims file (sub-topic)
holds in the bank or the batch, which the bank's check refuses (#689): reword it.

Each input also lists the point's neighbours: the other points of its sub-topic and those whose
decision shares two words with it (the blueprint's, `--blueprint` or as evidence_index finds it,
and the topic cards'), so that a reader files a claim under the point whose decision it answers.

Modules (#561), each importing only from those above it: `passage_common.py` (the loaders,
words, the decision line), `passage_pages.py` (choosing a document's pages for a point),
`passage_misfiled.py` (a claim more like a neighbour), `passage_editions.py` (successors and
newer editions), and this file (the library, gather, copytest, dups, report, select and the
command line). A run copies all five beside each other.
"""

import argparse
import collections
import datetime
import difflib
import functools
import glob
import hashlib
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package; a test loads this by path
    sys.path.append(HERE)
from passage_common import (  # noqa: E402
    NEIGHBOUR,
    PASSAGE,
    STOP,
    cf,
    decision_parts,
    decision_text,
    doubtful_cutoffs,
    ei,
    eight_words,
    grams,
    n_words,
    named_sources,
    part_terms,
    read_json,
    stem,
    with_linked,
    write_json,
)
from passage_editions import (  # noqa: E402
    batch_empty,
    batch_own,
    batch_short,
    dated_after,
    due_again,
    editions,
    empty_record,
    fingerprint,
    held,
    library_names,
    library_tags,
    newest_editions,
    run_day,
    successor_rows,
    successors,
    uncovered,
    update_record,
    write_record,
)
from passage_misfiled import _cosine, _vector, misfiled, word_weights  # noqa: E402
from passage_pages import (  # noqa: E402
    EMPTY,
    choose_pages,
    covered,
    is_glossary,
    matches,
    number_key,
)

CAP = 12000  # words of passages a point's input holds at most (batch 2 had 6,000)
CLAIMS_CAP = 10  # claims a point holds at most
NEIGHBOUR_CAP = 3  # claims for neighbouring points a point's file holds at most
BODY_WORDS = 120  # words of body text a named source must give
DUP, NEAR = 0.85, 0.70
# below this share of common word stems two statements are not compared letter by letter, unless the
# shorter has fewer than DUP_SHORT words: there one reworded pair of words is a large share
DUP_WORDS, DUP_SHORT = 0.4, 9
AVOID_CAP = 60  # bank claims an input lists as those not to write again, of each of its two lists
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
OPTIONAL = {"fact", "fulltext_url", "type", "rests_on"}
# a statement taken over from an earlier edition, whose reasons the document does not give
CARRIED_RE = re.compile(
    r"\bcarried (?:over|forward)\b|\bunchanged from\b|\bremains? unchanged\b"
    r"|\bno (?:new evidence|changes?) (?:since|from)\b"
    r"|\bsee the (?:19|20)\d\d\b[^.]{0,60}\bfor (?:the )?(?:rationale|evidence)\b"
    r"|\b(?:retained|reaffirmed) from the (?:19|20)\d\d\b",
    re.I,
)
NICE_DATE_RE = re.compile(r"\[\s*((?:19|20)\d\d)\b[^\]]{0,40}\]")


# ---------------------------------------------------------------- the library


class Library:
    """The owner's library folder: its database and topic cards under `_index/`, the documents
    in it. `reader(path)` gives a document's pages (by default `pdftotext`, or a `.txt` file's
    pages split at form feeds); `ocr(path, page)` the text of one page read from its image.
    With `from_index`, `folder` is a folder holding `library.db` and `cards.jsonl` (the private
    index, unpacked) and the pages are rebuilt from the database's passages, not read from files."""

    def __init__(self, folder, reader=None, ocr=None, from_index=False, corrections=()):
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
            self.docs = {
                i: ei().lf.correct_onto(json.loads(j), corrections)
                for i, j in db.execute("select id, json from documents")
            }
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
        self.sources = ei().lf.PointSources(
            [self.docs[n] for n in sorted(self.docs)], lambda tag: self.newest(tag)
        )
        # an index split by document (`whole_claims.py split-index`) holds one, whatever its number
        self._place = {n: k for k, n in enumerate(sorted(self.docs))}
        self.by_tag = {}
        self.other = {}  # the documents that give no guideline claims (is_guideline)
        for n, d in sorted(self.docs.items()):
            for t in [d.get("tag")] + list(d.get("also") or []):
                if t:
                    into = self.by_tag if self.is_guideline(n) else self.other
                    into.setdefault(ei().tag_key(t), n)
        self.cards = []
        if os.path.isfile(self.cards_path):
            with open(self.cards_path, encoding="utf-8") as fh:
                self.cards = [json.loads(x) for x in fh if x.strip()][1:]
        self._pages = {}

    def follow(self, found):
        """Take the successors on record ({tag key: successor tag}, `successors`): a replaced
        tag then answers with the document of the newest edition down the chain."""
        self.replaced = newest_editions(found)

    def newest(self, tag):
        """The tag that replaced `tag` (the newest down the chain), or None."""
        return self.replaced.get(ei().tag_key(tag))

    def doc_of(self, tag):
        return self.by_tag.get(ei().tag_key(self.newest(tag) or tag))

    def is_guideline(self, doc):
        """Whether document `doc` may give guideline claims (tier 1): its record says guideline
        or product text, or, where it has none and waits for none, a decision's tag finds it."""
        return self.sources.gives_guidance(self._place[doc])

    def not_guideline(self, tag):
        """What the library holds under `tag` when that is no guideline or product text: its
        type, "not known" when it has none; None when it holds nothing there, or a guideline."""
        n = self.other.get(ei().tag_key(self.newest(tag) or tag))
        if n is None or self.doc_of(tag) is not None:
            return None
        return str(self.docs[n].get("type") or "not known")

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

    def passages(self, doc):
        """[(locator, text)] of a document's passages, in order (the article pass, #799)."""
        db = sqlite3.connect(self.db_path)
        try:
            return db.execute(
                "select locator, text from passages where doc = ? order by id", (doc,)
            ).fetchall()
        finally:
            db.close()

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
        return {p: self.linked(p, t) for p, t in out.items()}

    def linked(self, point, decision):
        """The decision line naming, besides the guidelines it cites, those the library's records
        link to the point (#797)."""
        tags = named_sources(decision)
        more = [s["tag"] for s in self.sources.of(point, tags) if s["linked"] and s["tier"] == 1]
        return with_linked(decision, tags + more)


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


def url_ok(url):
    """Whether the bank takes `url` for a claim (#509): a source without such a url gives claims
    that the bank would refuse."""
    return not cf().claim_url_problems("url", url)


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


def carried_rows(rows, year):
    """The card rows NICE dates before the document's year ("[2019]"): taken over from an
    earlier edition, their reasons are not in this one."""
    out = []
    for r in rows:
        m = NICE_DATE_RE.search(r.get("text") or "")
        if m and year and int(m.group(1)) < int(year):
            out.append(r.get("id"))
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


def avoid_list(decision, own, others, cap=AVOID_CAP):
    """(claims, note): the bank's claims an input lists as those not to write again: all of `own`
    and `others` while they are at most `cap`, else the `cap` most like the decision, those of
    `own` first; `note` then says how many are not listed. `dups` compares with every one."""
    if len(own) + len(others) <= cap:
        return list(own) + list(others), ""
    text = decision_text(decision)
    weights = word_weights([c.get("statement") or "" for c in list(own) + list(others)] + [text])
    asked = _vector(text, weights)

    def likest(claims):
        return sorted(
            claims,
            key=lambda c: (
                -round(_cosine(_vector(c.get("statement"), weights), asked), 4),
                c["id"],
            ),
        )

    listed = (likest(own) + likest(others))[:cap]
    return listed, ", the %d most like the decision listed" % cap


def gather_point(lib, point, decision, claims=(), cap=CAP, urls=None, ocr=False, decisions=None):
    """(input text, meta, gaps) of one point: see the module's docstring. With `decisions`
    ({point id: decision line}) the input lists the point's neighbours (`neighbours`)."""
    parts = decision_parts(decision)
    tags = named_sources(decision)
    gaps = {
        "point": point,
        "parts": len(parts),
        "missing_sources": [],
        "not_guideline": [],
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
        if doc is None and lib.not_guideline(tag):
            gaps["not_guideline"].append({"tag": tag, "type": lib.not_guideline(tag)})
        elif doc is None:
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
        if not url_ok(url):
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
        if d.get("type"):
            body.append("TYPE FOR CLAIMS: %s" % d["type"])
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
                "type": d.get("type"),
                # the document's tags, by which `report` knows the point's claims from it (#581)
                "names": [t for t in [d.get("tag")] + list(d.get("also") or []) if t],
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
            "not_guideline",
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
        for e in gaps["not_guideline"]:
            head.append(
                "- %s is no guideline or product text in the library (type: %s): this pass writes "
                "no claims from it" % (e["tag"], e["type"])
            )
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
    # the passage claims the point holds already: its own pass's when it is taken again for a
    # source that gave it none (#581), and those written from other points' pages (#514)
    meta["held"] = passage_count(mine_claims)[point]
    if meta["held"]:
        head.append(
            "\nROOM: the bank already holds %d passage claim(s) of this point (below): write at "
            "most %d here." % (meta["held"], max(CLAIMS_CAP - meta["held"], 0))
        )
    # a point taken again for a named source that gave it no claim of its own pass (#581)
    own = any(c.get("point") == point and c["id"].startswith(PASSAGE) for c in mine_claims)
    meta["uncovered"] = uncovered(lib, point, tags, claims) if own else []
    if meta["uncovered"]:
        head.append(
            "\nSOURCES WITHOUT A CLAIM: %s. The point holds passage claims from its other "
            "source(s) (below), none yet from these: read their pages first; from the others "
            "write only what the claims below lack." % "; ".join(meta["uncovered"])
        )
    listed, left = avoid_list(decision, mine_claims, sub_claims)
    head.append(
        "\nEXISTING BANK CLAIMS FOR THIS POINT AND ITS SUB-TOPIC %s (%d%s); do not duplicate:"
        % (sid, len(mine_claims) + len(sub_claims), left)
    )
    for c in listed:
        head.append(
            "- [%s] %s %s (%s, %s)"
            % (c["kind"], c["point"], c["statement"], c["source"].get("title"), c.get("locator"))
        )
    listed, left = avoid_list(decision, (), same)
    head.append(
        "\nOTHER BANK CLAIMS OF THE SAME GUIDELINE(S), other points (%d%s); do not duplicate these either:"
        % (len(same), left)
    )
    for c in listed:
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
    ("not_guideline", "named source that is no guideline or product text (no claims from it)"),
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
    meta = read_json(os.path.join(out, "meta.json"), {})
    gaps = {g["point"]: g for g in read_json(os.path.join(out, "gaps.json"), [])}
    for point in points:
        if point not in decisions:
            gaps[point] = dict(point=point, error="no such point in the topic cards or blueprint")
            continue
        text, m, g = gather_point(lib, point, decisions[point], claims, cap, urls, ocr, decisions)
        with open(os.path.join(out, "in", point + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(text)
        meta[point], gaps[point] = m, g
    write_json(os.path.join(out, "meta.json"), meta)
    ordered = [gaps[p] for p in sorted(gaps) if "error" not in gaps[p]]
    write_json(os.path.join(out, "gaps.json"), ordered)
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
            for sid, n, text, _tags in ei().blueprint_points(json.load(fh), every=True):
                text = lib.linked("%s#%d" % (sid, n), text)
                if named_sources(text):
                    out["%s#%d" % (sid, n)] = text
    out.update(lib.decisions())
    return out


# ---------------------------------------------------------------- copytest


def claim_id(point, statement, neighbour=False):
    """The id of a claim of `point`: `pas-` and a hash for a claim of the point's own pass,
    `nbr-` for one written from a neighbouring point's pages (`point` is then the neighbour the
    claim is filed under, not the point whose file holds it)."""
    digest = hashlib.sha256(
        ("%s|%s" % (point, statement)).encode("utf-8", "surrogatepass")
    ).hexdigest()[:16]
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
        fields = set(c)
        if FIELDS - fields:
            faults.append("missing " + ",".join(sorted(FIELDS - fields)))
        if fields - FIELDS - OPTIONAL:
            faults.append("extra " + ",".join(sorted(fields - FIELDS - OPTIONAL)))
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
        # the bank's own entry check, not a copy of its patterns (a copy drifts: U+2028, U+0085, a
        # lone surrogate and a url with a line end passed here and were refused there); the fields
        # are tested above, this pass's own set being narrower
        faults += [
            "the bank refuses it: " + p
            for p in cf().claim_problems(c, submission=True)
            if not p.startswith(("missing: ", "fields not in the format: "))
        ]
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
        elif not url_ok(docs[0]["url"]):
            faults.append(
                "the source has no https url for claims, so the bank refuses it: the session "
                "gives one in urls.json and gathers the point again"
            )
        elif c.get("url") != docs[0]["url"]:
            faults.append("url must be %s" % docs[0]["url"])
        if docs:
            kept = lib.docs.get(docs[0]["doc"]) or {}  # as the library says now, not at gather
            if docs[0]["doc"] not in lib.docs or not lib.is_guideline(docs[0]["doc"]):
                faults.append(
                    "the source is no guideline or product text (type: %s): this pass writes no "
                    "claims from it" % (kept.get("type") or "not known")
                )
            elif c.get("type") != kept.get("type"):
                faults.append(
                    "type must be %s" % kept["type"]
                    if kept.get("type")
                    else "no type: the library's record of the source gives none"
                )
            elif not kept.get("type") and "rests_on" in c:
                faults.append("no rests_on: the library's record of the source gives no type")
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
            read = lib.pages(docs[0]["doc"])
            for figure in doubtful_cutoffs(st, read[page - 1]) if 1 <= page <= len(read) else ():
                faults.append(
                    "the sign before %s on page %d is lost or doubtful in the text: read it on "
                    "the page itself, or leave the figure out" % (figure, page)
                )
        if hit:
            words = eight_words(st)
            pos = sorted({i + 1 for i in range(len(words) - 7) if tuple(words[i : i + 8]) in hit})
            faults.append("eight-word overlap starting at word(s) %s of the statement" % pos)
        if kind_flag(c):
            notes.append(KIND_NOTE % c["kind"])
        out.append((c.get("id"), faults, notes))
    return out


# ---------------------------------------------------------------- dups


@functools.lru_cache(maxsize=None)
def _norm(s):
    return " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (s or "").lower()))


@functools.lru_cache(maxsize=None)
def _toks(s):
    return frozenset(w for w in _norm(s).split() if w not in STOP)


@functools.lru_cache(maxsize=None)
def _stems(s):
    return frozenset(stem(w) for w in _toks(s))


def dup_score(a, b):
    """Overlap of two statements, scored against the shorter (a short claim wholly inside a
    longer one is a duplicate), or their character sequence ratio, whichever is higher; the ratio,
    far dearer, only for two that share DUP_WORDS of their words' stems, or for a short one."""
    if _norm(a) == _norm(b):
        return 1.0
    ta, tb = _toks(a), _toks(b)
    if not ta or not tb:
        return 0.0
    c = len(ta & tb) / min(len(ta), len(tb))
    sa, sb = _stems(a), _stems(b)
    if min(len(ta), len(tb)) >= DUP_SHORT and len(sa & sb) / min(len(sa), len(sb)) < DUP_WORDS:
        return c
    if min(len(ta), len(tb)) < 5:
        c *= 0.9
    return max(c, difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio())


def _src_keys(c):
    return {
        ("t", ei().tag_key((c.get("source") or {}).get("title"))),
        ("u", (c.get("url") or "").lower()),
    }


def _subtopic(c):
    """The sub-topic whose claims file holds a claim: RHEUM-01b of RHEUM-01b#2."""
    return str(c.get("point") or "").split("#", 1)[0]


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
    # an id is one claim's in the whole bank: the bank's check refuses an id held by two claims
    # files, since its tools find and patch a claim by id alone (#689)
    files = collections.defaultdict(dict)  # {id: {sub-topic: (where, claim)}}
    for where, group in (("bank", bank), ("batch", new)):
        for c in group:
            files[c["id"]].setdefault(_subtopic(c), (where, c))
    told = set()
    for c in new:
        for sub, (where, o) in sorted(files[c["id"]].items()):
            pair = (c["id"], frozenset((sub, _subtopic(c))))
            if sub != _subtopic(c) and pair not in told:
                told.add(pair)
                out.append((1.0, "DUP", c, o, where + ", same id in another claims file: reword"))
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


def report(folder, cap=CLAIMS_CAP, bank=(), record=None):
    """The batch's counts and lists (see the module's docstring). `bank`: the bank's claims, by
    which `misfiled` knows the neighbouring points (without them, only by the batch's claims and
    the decision lines). `record`: the bank's record of points left empty (#549)."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    gaps = read_json(os.path.join(folder, "gaps.json"), [])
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
    weights = word_weights(texts)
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
        # the points a reader finished with no claim of their own (#549: `empty` records them),
        # and those of them the bank's record already holds, for the owner's list
        "empty": batch_empty(folder, meta),
        "empty_again": [p for p in batch_empty(folder, meta) if p in (record or {})],
        # the points a reader finished with claims of their own, but none from a named source
        # the library holds (#581: `empty` records them with the points left empty)
        "short": batch_short(folder, meta, bank),
    }


def select(points, bank, n, prefer=(), only=(), exclude=(), seed=4420, again=(), short=()):
    """N point ids from `points` ({id: decision}) with no passage claim in the bank (`pas-`),
    not excluded: the preferred domains first, each group in the seed's order. A `nbr-` claim
    (written for the point from a neighbour's pages, #514) does not count: the point has not
    had its own pass. The points of `again` (`due_again`) are taken first, whatever they hold,
    then those of `short` (short of a named source, #581), then the rest."""
    again, short = set(again), set(short) - set(again)
    done = {c["point"] for c in bank if str(c.get("id", "")).startswith(PASSAGE)} - again - short
    pool = sorted(
        p
        for p in points
        if p not in done and p not in exclude and (not only or p.split("-")[0] in only)
    )
    rng = random.Random(seed)
    groups = [
        [p for p in pool if p in again],
        [p for p in pool if p in short],
        [p for p in pool if p not in again | short and p.split("-")[0] in prefer],
        [p for p in pool if p not in again | short and p.split("-")[0] not in prefer],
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
    meta = read_json(meta_path, {})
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
                else "%s: %s"
                % (point, "no claims file" if not os.path.isfile(path) else "no claims")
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


DATE = "the day of the run, YYYY-MM-DD (default: today, UTC)"


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def day_arg(value):
    """`--date`: YYYY-MM-DD only (`run_day`); argparse exits 2 with the reason on any other."""
    try:
        return run_day(value).isoformat()
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


# as audit.py lapse refuses the same file: nothing is followed, nothing written (#561)
SUCCESSORS_REFUSED = "the successors on record are refused, as the bank's lapse refuses them: %s"


def open_library(a, ocr=None):
    """The library of a command's arguments: the index folder with `--from-index`, else the
    library folder."""
    bank = getattr(a, "bank", None)  # the owner's corrections of documents (#800)
    path = os.path.join(bank or "", ei().lf.CORRECTIONS_FILE)
    told = load_jsonl([path]) if bank and os.path.isfile(path) else []
    if a.from_index:
        return Library(a.from_index, from_index=True, corrections=told)
    return Library(a.library, ocr=ocr, corrections=told)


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
    s.add_argument("--date", type=day_arg, help=DATE)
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
    c.add_argument(
        "--bank", help="a clone of the bank: the owner's corrections of documents (#800)"
    )
    c.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    d = sub.add_parser("dups")
    d.add_argument("folder")
    d.add_argument("--bank", required=True)
    d.add_argument("--show", action="store_true")
    r = sub.add_parser("report")
    r.add_argument("folder")
    r.add_argument("--cap", type=int, default=CLAIMS_CAP)
    r.add_argument("--bank", help="a checkout of the bank: misfiled compares with its claims")
    m = sub.add_parser("empty")
    m.add_argument("library", nargs="?")
    m.add_argument("folder")
    m.add_argument("--bank", required=True)
    m.add_argument("--date", type=day_arg, help=DATE)
    m.add_argument("--write", required=True, metavar="ROOT", help="a clone of the bank")
    m.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    e = sub.add_parser("editions")
    e.add_argument("library", nargs="?")
    e.add_argument("--bank", required=True)
    e.add_argument("--from-index", metavar="DIR", help=FROM_INDEX)
    a = ap.parse_args(argv)

    if a.cmd in ("select", "gather", "copytest", "editions", "empty") and not (
        a.library or a.from_index
    ):
        print("give the library folder, or --from-index DIR")
        return 2
    if a.cmd == "gather" and a.from_index and a.ocr:
        print("--ocr reads page images, and --from-index has none: use one or the other")
        return 2
    if a.cmd in ("select", "gather", "copytest", "editions", "empty"):
        # sqlite would make an empty library.db there, and fail on it with a traceback
        db = os.path.join(a.from_index or os.path.join(a.library, "_index"), "library.db")
        if not os.path.isfile(db):
            print("no library at %s (the published index is unpacked from library.db.gz)" % db)
            return 2
    if a.cmd == "editions":
        base = a.from_index or os.path.join(a.library, "_index")
        tags = library_tags(os.path.join(base, "library.db"))
        try:
            recorded = [tag for tag, _ in successor_rows(a.bank)]
        except ValueError as e:
            print(SUCCESSORS_REFUSED % e)
            return 2
        claims = bank_claims(a.bank)
        out = editions(tags, claims, recorded)
        out["library_tags"] = len(tags)
        out["bank_claims"] = len(claims)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "select":
        lib = open_library(a)
        try:
            lib.follow(successors(a.bank))
        except ValueError as e:
            print(SUCCESSORS_REFUSED % e)
            return 2
        bank = bank_claims(a.bank)
        # a point whose guideline was replaced may have lost its topic card with the old file:
        # the blueprint still holds it
        points = dict(lib.decisions())
        for p, t in all_decisions(lib).items():
            # ... and so may one that rests on a linked guideline alone (#797)
            linked = any(s["linked"] for s in lib.sources.of(p, []))
            if p not in points and (linked or any(lib.newest(x) for x in named_sources(t))):
                points[p] = t
        decisions = {
            p: t
            for p, t in points.items()
            if any(lib.doc_of(x) is not None for x in named_sources(t))
        }
        left = sorted(
            p
            for p, t in points.items()
            if p not in decisions and any(lib.not_guideline(x) for x in named_sources(t))
        )
        # a point a pass left empty waits, unless a document of its sources changed (#549)
        record = empty_record(a.bank)
        hold = held(lib, decisions, record, a.date or today())
        later = dated_after(decisions, record, a.date or today())
        decisions = {p: t for p, t in decisions.items() if p not in hold}
        again = due_again(lib, bank) & set(decisions)
        # a point with a passage claim, short of a named source the library holds (#581)
        passed = {c.get("point") for c in bank if str(c.get("id", "")).startswith(PASSAGE)}
        of_point = collections.defaultdict(list)
        for c in bank:
            of_point[c.get("point")].append(c)
        short = {p: uncovered(lib, p, named_sources(t), of_point[p]) for p, t in decisions.items()}
        short = {p: u for p, u in short.items() if u and p in passed and p not in again}
        exclude = set()
        for f in a.exclude:
            exclude |= set(read_json(f, []))
        split = lambda x: {y.strip() for y in x.split(",") if y.strip()}  # noqa: E731 - a key
        chosen = select(
            decisions,
            bank,
            a.n,
            split(a.prefer),
            split(a.only),
            exclude,
            a.seed,
            again,
            set(short),
        )
        if a.out:
            write_json(a.out, chosen)
        print(
            "%d points (%s)"
            % (len(chosen), dict(collections.Counter(p.split("-")[0] for p in chosen)))
        )
        if left:
            print(
                "%d not taken, no guideline or product text among their documents: %s"
                % (len(left), " ".join(left))
            )
        if hold:
            print("%d held back, left empty by a pass: %s" % (len(hold), " ".join(sorted(hold))))
        if later:
            print(
                "%d entry of the record dated after %s, not held: %s"
                % (len(later), a.date or today(), " ".join(later))
            )
        if again:
            print(
                "%d written again after a lapse: %s"
                % (len(again & set(chosen)), " ".join(sorted(again & set(chosen))))
            )
        taken = [p for p in chosen if p in short]
        if taken:
            print(
                "%d taken again for a named source with no claim: %s"
                % (len(taken), " ".join("%s (%s)" % (p, "; ".join(short[p])) for p in taken))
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
        try:
            lib.follow(successors(a.bank))
        except ValueError as e:
            print(SUCCESSORS_REFUSED % e)
            return 2
        points = point_ids(a.only) or read_json(a.points, [])
        urls = read_json(a.urls, {}) if a.urls else None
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
                "%s: missing %d, not a guideline %d, no url %d, no body %d, uncovered parts %d, weak parts %d, "
                "empty pages %d, carried %d, cut %d"
                % (
                    gp["point"],
                    len(gp["missing_sources"]),
                    len(gp["not_guideline"]),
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
    if a.cmd == "empty":
        lib = open_library(a)
        try:
            lib.follow(successors(a.bank))
        except ValueError as e:
            print(SUCCESSORS_REFUSED % e)
            return 2
        meta = read_json(os.path.join(a.folder, "meta.json"), {})
        claims = bank_claims(a.bank)
        everything = claims + [c for p in meta for c in batch_own(a.folder, p)]
        record = empty_record(a.bank)

        def tags(p):
            # the sources the decision names now, or, for a point of the record not in this
            # batch, those its entry holds
            return (
                named_sources(meta[p].get("decision"))
                if p in meta
                else list(record[p].get("sources") or {})
            )

        # recorded: the points left empty, and those left short of a named source (#581)
        names = {p: library_names(lib, tags(p)) for p in meta}
        short = batch_short(a.folder, meta, claims, names)
        empty = sorted(set(batch_empty(a.folder, meta)) | set(short))
        # taken out: a point of the record with a claim of its own pass from each named source
        # the library holds (#581: one with claims from one source only stays)
        done = {
            p
            for p in record
            if p not in empty
            and any(
                c.get("point") == p and str(c.get("id")).startswith(PASSAGE) for c in everything
            )
            and not uncovered(lib, p, tags(p), everything)
        }
        prints = {p: fingerprint(lib, meta[p].get("decision")) for p in empty}
        new, said = update_record(record, empty, done, prints, a.date or today())
        said["short"] = sorted(short)
        said["files"] = write_record(a.write, new, said["recorded"] + said["removed"])
        print(json.dumps(said, indent=1))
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
        rep = report(a.folder, a.cap, bank_claims(a.bank), empty_record(a.bank))
        print(json.dumps(rep, indent=1))
        return 1 if rep["over_cap"] else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
