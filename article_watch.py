#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Corrections, retractions and old reviews (issue #807; spec #793, decision 14): part of the
monthly watch (`docs/article-watch.md`). PubMed's program interface is asked, no web search is
used. Nothing here ships with the plugin.

    python3 article_watch.py check [--index DIR] [--bank BANK] --out results.json
                                   [--today YYYY-MM-DD] [--pubmed answers.json]
        Asks PubMed about every library document with a PubMed id, a DOI or an address at PubMed
        Central (DIR: `library.db` of the private index) and every paper a claim of the bank was
        read from (its address holds one of them). Prints what was found; `no_answer` is what
        PubMed did not answer for, never "nothing found", and `not_read` what this run could not
        reach.

    python3 article_watch.py file results.json --bank CLONE --date YYYY-MM-DD
        Into a clone of the private bank. A retracted paper: every live claim of it lapses, of
        whatever kind. A new correction or expression of concern: its claims are due to be read
        again, and so are claims that rest on a retracted paper. What was acted on is kept in
        `passes/notices.jsonl`, so a notice acts once; a retraction acts on later claims too.

    python3 article_watch.py due BANK
        The claims to be read again (`passes/reread.jsonl`) that no reading has settled since.

    python3 article_watch.py looks --index DIR --bank BANK --out looks.json [--today ...]
        The tier 3 documents older than five years not looked at for a year, each with PubMed's
        newer guidelines and reviews under the words of its title.
    python3 article_watch.py file-looks looks.json --bank CLONE --date YYYY-MM-DD
        Keeps the answers (`passes/looks.jsonl`): each entry of looks.json with an `answer`, "none"
        or "newer", and for "newer" `chosen`, PubMed ids among its `found`.

Printed: file names, titles of sources, ids and counts, never a document's wording. Python 3.8+,
standard library only; the files `library_articles.py` loads beside it."""

import argparse
import collections
import datetime as dt
import glob
import http.client
import json
import os
import sqlite3
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
from library_articles import (  # noqa: E402
    is_of,
    keys_of_claim,
    keys_of_document,
    keys_of_url,
    private_bank,
)
from library_records import (  # noqa: E402
    EUTILS,
    PAUSE,
    SILENT,
    pubmed_type,
    put,
    title_words,
)
from passage_common import STOP, cf, ei, read_json, write_json  # noqa: E402

NOTICES = os.path.join("passes", "notices.jsonl")
REREAD = os.path.join("passes", "reread.jsonl")
LOOKS = os.path.join("passes", "looks.jsonl")
OLD_YEARS, LOOK_AGAIN_DAYS = 5, 365
AT_ONCE = 100  # articles of one request
DOIS_AT_ONCE = 20
FOUND = 8  # newer papers a look offers
KINDS = {  # PubMed's names of what refers to an article, folded
    "retractionin": "retraction",
    "partialretractionin": "correction",
    "retractedandrepublishedin": "retraction",
    "erratumin": "correction",
    "correctedandrepublishedin": "correction",
    "expressionofconcernin": "concern",
}


# ---------------------------------------------------------------- what is asked about


def documents(folder):
    """The library's documents, from the private index."""
    path = os.path.join(folder, "library.db")
    if not os.path.isfile(path):
        raise ValueError("no library.db in %s (unpacked from library.db.gz)" % folder)
    db = sqlite3.connect(path)
    try:
        return [json.loads(j) for (j,) in db.execute("select json from documents order by id")]
    finally:
        db.close()


def live(c):
    return c.get("standing") not in ("withdrawn", "lapsed")


def lines_of(bank, name):
    path = os.path.join(bank, name)
    return pc.load_jsonl([path]) if os.path.isfile(path) else []


# ---------------------------------------------------------------- PubMed


def article_of(el):
    """{"pmid", "doi", "pmc", "types", "notices"} of a PubmedArticle or PubmedBookArticle."""
    book = el.tag == "PubmedBookArticle"
    cite = el.find("BookDocument" if book else "MedlineCitation")
    if cite is None:
        return {"pmid": ""}
    ids = list(cite.findall("ArticleIdList/ArticleId")) if book else []
    ids += el.findall("PubmedData/ArticleIdList/ArticleId")
    ids += el.findall("PubmedBookData/ArticleIdList/ArticleId")

    def one(kind):
        return next((i.text.strip() for i in ids if i.get("IdType") == kind and i.text), "")

    doi = one("doi") or next(
        (i.text for i in cite.findall("Article/ELocationID") if i.get("EIdType") == "doi"), None
    )
    notices = []
    for ref in cite.findall("CommentsCorrectionsList/CommentsCorrections"):
        kind = KINDS.get(str(ref.get("RefType")).casefold())
        if kind:
            notices.append({"kind": kind, "notice": (ref.findtext("PMID") or "").strip() or None})
    types = cite.findall("Article/PublicationTypeList/PublicationType")
    return {
        "pmid": (cite.findtext("PMID") or "").strip(),
        "doi": (doi or "").strip().lower(),
        "pmc": one("pmc").lower(),
        "types": [t.text for t in types + cite.findall("PublicationType") if t.text],
        "notices": notices,
    }


class Asked:
    """PubMed's answers for a set of keys: `answers` {key: article, or None where PubMed has no
    such paper}; a key not in it had no answer. An answer that may be cut short is none: what is
    missing from it is asked for once more, beside a paper PubMed is known to have."""

    def __init__(self, given=None, get=None):
        self.given, self.silent, self.answers = given, 0, {}
        self.known = None  # the id of a paper PubMed gave in this run
        self.get = get or (lambda url: ei().fetch(url, timeout=60, tries=3, wait=3.0))

    def call(self, tool, **params):
        if self.silent >= SILENT:
            return None
        time.sleep(PAUSE)
        params = dict({"db": "pubmed", "tool": "clinical-cme"}, **params)
        try:
            got = self.get(EUTILS + tool + "?" + urllib.parse.urlencode(params))
            self.silent = 0
            return got
        except (OSError, ValueError, http.client.HTTPException):
            self.silent += 1
            return None

    def told(self, tool, part, **params):
        """The part `part` of a JSON answer, or None where it is missing or says ERROR."""
        raw = self.call(tool, retmode="json", **params)
        try:
            got = json.loads(raw)[part] if raw is not None else None
        except (ValueError, KeyError, TypeError):
            return None
        return got if isinstance(got, dict) and not {"ERROR", "error"} & set(got) else None

    def ask(self, keys):
        keys = sorted(set(keys))
        if self.given is not None:
            self.answers.update({k: self.given[k] for k in keys if k in self.given})
            return self.answers
        self.by_pmc([k for k in keys if k.startswith("pmc:")])
        dois = [k for k in keys if k.startswith("doi:")]
        for i in range(0, len(dois), DOIS_AT_ONCE):
            some = dois[i : i + DOIS_AT_ONCE]
            self.by_doi(some)
            left = [k for k in some if k not in self.answers]
            for k in left if len(some) > 1 else []:  # one PubMed cannot read silences no other
                self.by_doi([k])
        got = self.by_id([k[5:] for k in keys if k.startswith("pmid:")])
        self.answers.update({"pmid:" + i: a for i, a in got.items()})
        return self.answers

    def by_doi(self, some):
        term = " OR ".join('"%s"[doi]' % k[4:] for k in some)
        got = self.told("esearch.fcgi", "esearchresult", term=term, retmax=5 * len(some))
        ids = (got or {}).get("idlist")
        if not isinstance(ids, list):
            return
        found = self.by_id(ids) if ids else {}
        whole = str(got.get("count", len(ids))) == str(len(ids)) and all(map(found.get, ids))
        by_doi = {a["doi"]: a for a in found.values() if a}
        self.answers.update({k: by_doi.get(k[4:]) for k in some if whole or k[4:] in by_doi})

    def by_pmc(self, keys):
        """Papers known by their number at PubMed Central, which says their PubMed ids."""
        for i in range(0, len(keys), AT_ONCE):
            numbers = {k: k[len("pmc:pmc") :] for k in keys[i : i + AT_ONCE]}
            ids = ",".join(numbers.values())
            got = self.told("esummary.fcgi", "result", db="pmc", id=ids) or {}
            pmids = {}
            for k, n in numbers.items():
                if not isinstance(got.get(n), dict) or not got[n].get("articleids"):
                    continue
                here = {x.get("idtype"): str(x.get("value")) for x in got[n]["articleids"]}
                pmids[k] = here.get("pmid") if here.get("pmid") not in (None, "", "0") else None
            articles = self.by_id(sorted({p for p in pmids.values() if p}))
            for k, p in pmids.items():
                if p is None or p in articles:
                    self.answers[k] = articles[p] if p else None

    def by_id(self, ids):
        """{id: its article, or None where PubMed has none}, without the ids it did not answer."""
        out = {}
        for i in range(0, len(ids), AT_ONCE):
            some = ids[i : i + AT_ONCE]
            got = self.articles(some)
            missing = [x for x in some if x not in got]
            self.known = next(iter(got), self.known)
            if missing and self.known:
                # the known one last: an answer cut short would lack it
                again = self.articles([*missing, self.known])
                got.update(again)
                if self.known in again:
                    out.update({x: None for x in missing})
            out.update({x: got[x] for x in some if x in got})
        return out

    def articles(self, ids):
        """{id: article} of what PubMed gave for these ids; {} without an answer."""
        raw = self.call("efetch.fcgi", id=",".join(ids), retmode="xml")
        try:
            root = ET.fromstring(raw) if raw is not None else None
        except ET.ParseError:
            root = None
        if root is None:
            return {}
        found = [article_of(el) for el in root if el.tag in ("PubmedArticle", "PubmedBookArticle")]
        return {a["pmid"]: a for a in found if a["pmid"]}


# ---------------------------------------------------------------- check

DOCUMENT = ("file", "tag", "also", "url", "sha", "type", "title", "journal", "year", "doi", "pmid")


def keys_of_article(a):
    """Every identifier of a paper by which a claim or a document may name it."""
    pairs = (("pmid", a.get("pmid")), ("doi", a.get("doi")), ("pmc", a.get("pmc")))
    return {"%s:%s" % (k, str(v).lower()) for k, v in pairs if v}


def joined(entries):
    """Entries that share a key made one."""
    by_key = {}
    for e in entries:
        same = list({id(by_key[k]): by_key[k] for k in e["keys"] if k in by_key}.values())
        one = {k: [x for s in [*same, e] for x in s[k]] for k in ("documents", "claims")}
        one["keys"] = set(e["keys"]).union(*(s["keys"] for s in same))
        by_key.update((k, one) for k in one["keys"])
    return list({id(p): p for p in by_key.values()}.values())


class Documents:
    """The library's documents, looked up by what a claim says of its source (`is_of`)."""

    def __init__(self, docs):
        self.by = collections.defaultdict(list)
        for d in docs:
            names = [d.get("tag"), d.get("title"), *(d.get("also") or [])]
            for k in {d.get("url")} | {ei().tag_key(t) for t in names if t} - {None}:
                self.by[k].append(d)

    def of(self, c):
        names = (c.get("url"), ei().tag_key((c.get("source") or {}).get("title")))
        found = {id(d): d for k in names if k for d in self.by.get(k, [])}
        return [d for d in found.values() if is_of(c, d)]


def check(index, bank, today, given=None, get=None):
    entries, not_read, unnamed = [], [], 0
    nameless, docs = collections.Counter(), []

    def entry(keys, **more):
        entries.append(dict({"keys": set(keys), "documents": [], "claims": []}, **more))

    if index:
        docs = documents(index)
        for d in docs:
            keys = keys_of_document(d) + keys_of_url(d.get("url"))
            if keys:
                entry(keys, documents=[{k: d[k] for k in DOCUMENT if d.get(k)}])
            elif not d.get("error"):
                unnamed += 1
    else:
        not_read.append("the library's index")
    if bank:
        shelf = Documents(docs)
        for c in filter(live, pc.bank_claims(bank)):
            keys = keys_of_claim(c)
            mine = shelf.of(c) if not keys and c.get("origin") == "library" else []
            for d in mine:  # its address holds no identifier: the document's do for it
                keys |= set(keys_of_document(d))
            if keys:
                entry(keys, claims=[c["id"]])
            elif not mine:
                nameless[c.get("origin")] += 1
    else:
        not_read.append("the private bank")
    asked = Asked(given, get).ask({k for e in entries for k in e["keys"]})
    # by the paper PubMed says each identifier is of: one with two papers belongs to both
    papers, rest = {}, []
    for e in entries:
        found = {a.get("pmid") or a.get("doi"): a for a in map(asked.get, sorted(e["keys"])) if a}
        for name, a in found.items():
            one = papers.setdefault(name, {"keys": set(), "documents": [], "claims": [], "of": a})
            one["keys"] |= keys_of_article(a) | {k for k in e["keys"] if asked.get(k) == a}
            one["documents"] += e["documents"]
            one["claims"] += e["claims"]
        if not found:
            rest.append(e)
    out = []
    for one in papers.values():
        a = one.pop("of")
        notices = list(a.get("notices") or [])
        if "Retracted Publication" in (a.get("types") or []) and not any(
            n["kind"] == "retraction" for n in notices
        ):
            notices.append({"kind": "retraction", "notice": None})
        notices = [json.loads(x) for x in sorted({json.dumps(n, sort_keys=True) for n in notices})]
        out.append(dict(one, state="noticed" if notices else "clean", notices=notices))
    for one in joined(rest):  # each of its identifiers has to be answered
        silent = any(k not in asked for k in one["keys"])
        out.append(dict(one, state="no answer" if silent else "not in PubMed"))
    out = sorted((dict(p, keys=sorted(p["keys"])) for p in out), key=lambda p: p["keys"])
    states = collections.Counter(p["state"] for p in out)

    def named(kind):
        return [
            {
                "source": [d["file"] for d in p["documents"]] or p["keys"],
                "claims": len(p["claims"]),
            }
            for p in out
            if any(n["kind"] == kind for n in p.get("notices") or [])
        ]

    said = {
        "ok": True,
        "papers": len(out),
        "answered": len(out) - states["no answer"],
        "no_answer": states["no answer"],
        "not_in_pubmed": states["not in PubMed"],
        "no_identifier": {
            "documents": unnamed,
            "claims_from_the_web": nameless["round"],
            "claims_of_the_library": nameless["library"],
        },
        "not_read": not_read,
        "retracted": named("retraction"),
        "corrected": named("correction"),
        "concern": named("concern"),
    }
    return {"checked": today, "papers": out, "not_read": not_read}, said


# ---------------------------------------------------------------- filing


def append(bank, name, lines):
    if not lines:
        return
    path = os.path.join(bank, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in lines)


def rewrite(bank, change):
    """Each claim of the bank through `change` (the claim, or another in its place); the files it
    altered are written again. A line that is not changed keeps its bytes."""
    for path in sorted(glob.glob(os.path.join(glob.escape(bank), "claims", "*", "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            old = fh.read().splitlines()
        new = []
        for line in old:
            c = json.loads(line) if line.strip() else None
            d = change(c) if c else c
            new.append(line if d == c else cf().claim_line(d).rstrip("\n"))
        if new != old:
            put(path, "\n".join(new) + "\n")


def rests_on(c):
    return {str(x).casefold() for x in c.get("rests_on") or []}


def file_results(results, bank, date):
    before = {(n["kind"], n.get("notice"), k) for n in lines_of(bank, NOTICES) for k in n["keys"]}
    papers = [p for p in results["papers"] if p.get("notices")]
    lapse, reread, lines, lapsed, why = {}, {}, [], [], {}
    claims = [c for c in pc.bank_claims(bank) if live(c)]
    named = {c["id"]: keys_of_claim(c) for c in claims}

    def of(p):
        """The claims of a paper: by its identifiers, else as claims of its document."""
        keys, docs = set(p["keys"]), p["documents"]
        return [c for c in claims if keys & named[c["id"]] or any(is_of(c, d) for d in docs)]

    for p in papers:
        mine = of(p)
        kinds = {n["kind"] for n in p["notices"]}
        fresh = [
            n
            for n in p["notices"]
            if not any((n["kind"], n.get("notice"), k) in before for k in p["keys"])
        ]
        if "retraction" in kinds:  # also on claims written since it was first seen
            lapse.update((c["id"], p) for c in mine)
        for n in fresh:
            lines.append(dict(n, keys=p["keys"], date=date, claims=len(mine)))
            if n["kind"] == "retraction":
                resting = [c for c in claims if rests_on(c) & {k.casefold() for k in p["keys"]}]
                why.update((c["id"], ("rests on a retracted paper", n)) for c in resting)
                reread.update((c["id"], c) for c in resting)
            else:
                why.update((c["id"], (n["kind"], n)) for c in mine)
                reread.update((c["id"], c) for c in mine)

    def change(c):
        if c["id"] not in lapse or not live(c):
            return c
        lapsed.append(c["id"])
        # as the format's own lapse leaves a claim: its signature's date goes
        return dict({k: v for k, v in c.items() if k != "signed"}, standing="lapsed")

    due_now = [
        {
            "claim": i,
            "point": c["point"],
            "since": date,
            "why": why[i][0],
            "notice": why[i][1].get("notice"),
        }
        for i, c in sorted(reread.items())
        if i not in lapse
    ]
    # the notices last: a run cut off before them does all of it again
    append(bank, REREAD, due_now)
    rewrite(bank, change)
    append(bank, NOTICES, lines)
    return {
        "ok": True,
        "lapsed": sorted(lapsed),
        "to_read_again": [x["claim"] for x in due_now],
        "new_notices": len(lines),
    }


def due(bank):
    """The claims of `passes/reread.jsonl` with no later reading. One of the same day may
    have been made before the notice or the correction came, so it settles nothing."""
    read = collections.defaultdict(str)
    for path in glob.glob(os.path.join(glob.escape(bank), "readings", "*", "*.jsonl")):
        for r in pc.load_jsonl([path]):
            read[r.get("claim")] = max(read[r.get("claim")], str(r.get("date")))
    claims = {c["id"]: c for c in pc.bank_claims(bank) if live(c)}
    out = {}
    for x in lines_of(bank, REREAD):
        if x["claim"] in claims and read[x["claim"]] <= x["since"]:
            c = claims[x["claim"]]
            keep = {k: c.get(k) for k in ("id", "point", "kind", "source", "url", "locator")}
            out[x["claim"]] = dict(keep, why=x["why"], notice=x.get("notice"))
    return [out[i] for i in sorted(out)]


# ---------------------------------------------------------------- old reviews


def looks(index, bank, today, given=None, get=None):
    day = dt.date.fromisoformat(today)
    last = {}
    for x in lines_of(bank, LOOKS):
        last[x["sha"]] = max(last.get(x["sha"], ""), x["date"])
    old, no_answer = [], []
    asked = Asked(None, get)
    for d in documents(index):
        if ei().lf.LIBRARY_TYPES.get(d.get("type")) != 3 or d.get("duplicate_of"):
            continue
        if not d.get("year") or day.year - d["year"] <= OLD_YEARS:
            continue
        seen = last.get(d["sha"])
        if seen and (day - dt.date.fromisoformat(seen)).days < LOOK_AGAIN_DAYS:
            continue
        found = given.get(d["sha"]) if given is not None else newer(asked, d, day.year)
        entry = {k: d.get(k) for k in ("sha", "file", "title", "year", "points", "subtopics")}
        if found is None:
            no_answer.append(d["file"])
        else:
            old.append(dict(entry, found=found, answer=None))
    said = {"ok": True, "to_look_at": [x["file"] for x in old], "no_answer": no_answer}
    return old, said


def newer(asked, d, year):
    """PubMed's guidelines and reviews since the document, under the rarest words of its title."""
    words = [w for w in title_words(d.get("title")) if w not in STOP and len(w) > 3]
    words = sorted(words, key=lambda w: (-len(w), w))[:4]
    if not words:
        return []
    kinds = '("practice guideline"[pt] OR guideline[pt] OR review[pt] OR "systematic review"[pt])'
    term = "%s AND %s AND %d:%d[dp]" % (
        " AND ".join(w + "[title]" for w in words[:3]),
        kinds,
        d["year"] + 1,
        year,
    )
    got = asked.told("esearch.fcgi", "esearchresult", term=term, retmax=FOUND, sort="relevance")
    ids = (got or {}).get("idlist")
    if not ids:
        return ids  # none, or no answer
    got = asked.told("esummary.fcgi", "result", id=",".join(ids)) or {}
    if not all(isinstance(got.get(i), dict) for i in ids):
        return None
    return [
        {
            "pmid": i,
            "title": ei().title_text(got[i].get("title")),
            "year": str(got[i].get("pubdate"))[:4],
            "type": pubmed_type(got[i].get("pubtype")),
        }
        for i in ids
    ]


def file_looks(entries, bank, date):
    lines, open_ = [], []
    for e in entries:
        known = {f["pmid"] for f in e.get("found") or []}
        chosen = [str(x) for x in e.get("chosen") or []]
        if e.get("answer") not in ("none", "newer") or not set(chosen) <= known:
            open_.append(e["file"])
        elif e["answer"] == "newer" and not chosen:
            open_.append(e["file"])
        else:
            line = {"sha": e["sha"], "date": date, "answer": e["answer"]}
            lines.append(dict(line, newer=["pmid:" + x for x in chosen]))
    append(bank, LOOKS, lines)
    newer_ = sum(1 for x in lines if x["answer"] == "newer")
    return {"ok": True, "looked_at": len(lines), "newer": newer_, "not_answered": open_}


# ---------------------------------------------------------------- command line


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c, k = sub.add_parser("check"), sub.add_parser("looks")
    f, g = sub.add_parser("file"), sub.add_parser("file-looks")
    d = sub.add_parser("due")
    d.add_argument("bank")
    for p in (c, k):
        p.add_argument("--index", required=p is k)
        p.add_argument("--bank", required=p is k)
        p.add_argument("--out", required=True)
        p.add_argument("--today", type=pc.day_arg, default=pc.today())
        p.add_argument("--pubmed", help="answers from a file, in place of the network")
    for p in (f, g):
        p.add_argument("results")
        p.add_argument("--bank", required=True)
        p.add_argument("--date", type=pc.day_arg, default=pc.today())
    a = ap.parse_args(argv)
    try:
        if a.cmd == "due":
            said = {"ok": True, "claims": due(a.bank)}
        elif a.cmd in ("file", "file-looks"):
            run = file_results if a.cmd == "file" else file_looks
            said = run(read_json(a.results, None), private_bank(a.bank), a.date)
        else:
            given = read_json(a.pubmed, {}) if a.pubmed else None
            run = check if a.cmd == "check" else looks
            result, said = run(a.index, a.bank, a.today, given)
            write_json(a.out, result)
    except ValueError as e:
        said = {"ok": False, "error": str(e)}
    print(json.dumps(said, ensure_ascii=False, indent=1))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
