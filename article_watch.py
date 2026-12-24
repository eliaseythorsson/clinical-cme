#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Corrections, retractions and old reviews (issue #807; spec #793, decision 14): part of the
monthly watch (`docs/article-watch.md`). PubMed's program interface is asked, no web search is
used. Nothing here ships with the plugin.

    python3 article_watch.py check [--index DIR] [--bank BANK] --out results.json
                                   [--today YYYY-MM-DD] [--pubmed answers.json]
        Asks PubMed about every library document with a PubMed id or DOI (DIR: `library.db` of the
        private index) and every paper a claim of the bank was read from (its address holds
        one). Prints what was found; `no_answer` is what PubMed did not answer for, never "nothing
        found", and `not_read` what this run could not reach.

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
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools folder of a run is no package
    sys.path.append(HERE)
import passage_claims as pc  # noqa: E402
from library_articles import private_bank  # noqa: E402
from library_records import EUTILS, PAUSE, SILENT, pubmed_type, title_words  # noqa: E402
from passage_common import STOP, cf, ei, read_json, write_json  # noqa: E402

NOTICES = os.path.join("passes", "notices.jsonl")
REREAD = os.path.join("passes", "reread.jsonl")
LOOKS = os.path.join("passes", "looks.jsonl")
OLD_YEARS, LOOK_AGAIN_DAYS = 5, 365
AT_ONCE = 100  # articles of one request
DOIS_AT_ONCE = 20
FOUND = 8  # newer papers a look offers
DOI_IN_URL_RE = re.compile(r"\b(10\.\d{4,9}/[^\s?#\"<>]+)")
PMID_IN_URL_RE = re.compile(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{1,9})|/pubmed/(\d{1,9})")
KINDS = {  # PubMed's names of what refers to an article, folded
    "retractionin": "retraction",
    "partialretractionin": "correction",
    "retractedandrepublishedin": "retraction",
    "erratumin": "correction",
    "correctedandrepublishedin": "correction",
    "expressionofconcernin": "concern",
}


# ---------------------------------------------------------------- what is asked about


def keys_of_url(url):
    url = urllib.parse.unquote(str(url or ""))
    m = PMID_IN_URL_RE.search(url)
    if m:
        return ["pmid:" + (m.group(1) or m.group(2))]
    m = DOI_IN_URL_RE.search(url)
    if not m:
        return []
    # a publisher's page adds its own ending to the DOI
    doi = re.sub(r"(?:/(?:full|abstract|pdf|fulltext|epdf)|\.pdf)$", "", m.group(1).rstrip("/.,;)"))
    return ["doi:" + doi.lower()]


def keys_of_claim(c):
    return set(keys_of_url(c.get("url")) + keys_of_url(c.get("fulltext_url")))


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


def keys_of_document(d):
    out = ["pmid:" + str(d["pmid"])] if d.get("pmid") else []
    return out + (["doi:" + str(d["doi"]).lower()] if d.get("doi") else keys_of_url(d.get("url")))


def live(c):
    return c.get("standing") not in ("withdrawn", "lapsed")


def lines_of(bank, name):
    path = os.path.join(bank, name)
    return pc.load_jsonl([path]) if os.path.isfile(path) else []


# ---------------------------------------------------------------- PubMed


def article_of(el):
    """{"pmid", "doi", "types", "notices"} of a PubmedArticle element."""
    cite = el.find("MedlineCitation")
    pmid = (cite.findtext("PMID") or "").strip()
    ids = el.findall("PubmedData/ArticleIdList/ArticleId")
    doi = next((i.text for i in ids if i.get("IdType") == "doi" and i.text), None)
    doi = doi or next(
        (i.text for i in cite.findall("Article/ELocationID") if i.get("EIdType") == "doi"), None
    )
    notices = []
    for ref in cite.findall("CommentsCorrectionsList/CommentsCorrections"):
        kind = KINDS.get(str(ref.get("RefType")).casefold())
        if kind:
            notices.append({"kind": kind, "notice": (ref.findtext("PMID") or "").strip() or None})
    types = [t.text for t in cite.findall("Article/PublicationTypeList/PublicationType") if t.text]
    return {"pmid": pmid, "doi": (doi or "").strip().lower(), "types": types, "notices": notices}


class Asked:
    """PubMed's answers for a set of keys: `answers` {key: article, or None where PubMed has no
    such paper}; a key not in it had no answer."""

    def __init__(self, given=None, get=None):
        self.given, self.silent, self.answers = given, 0, {}
        self.get = get or (lambda url: ei().fetch(url, timeout=60, tries=3, wait=3.0))

    def call(self, tool, **params):
        if self.silent >= SILENT:
            return None
        time.sleep(PAUSE)
        params.update(db="pubmed", tool="clinical-cme")
        try:
            got = self.get(EUTILS + tool + "?" + urllib.parse.urlencode(params))
            self.silent = 0
            return got
        except (OSError, ValueError):
            self.silent += 1
            return None

    def ask(self, keys):
        keys = sorted(set(keys))
        if self.given is not None:
            self.answers.update({k: self.given[k] for k in keys if k in self.given})
            return self.answers
        self.by_id([k for k in keys if k.startswith("pmid:")])
        dois = [k for k in keys if k.startswith("doi:")]
        for i in range(0, len(dois), DOIS_AT_ONCE):
            some = dois[i : i + DOIS_AT_ONCE]
            term = " OR ".join('"%s"[doi]' % k[4:] for k in some)
            raw = self.call("esearch.fcgi", term=term, retmode="json", retmax=5 * len(some))
            try:
                ids = json.loads(raw)["esearchresult"]["idlist"] if raw is not None else None
            except (ValueError, KeyError, TypeError):
                ids = None
            if ids is None:
                continue
            found = self.articles(ids) if ids else []
            if found is None:
                continue
            by_doi = {a["doi"]: a for a in found}
            self.answers.update({k: by_doi.get(k[4:]) for k in some})
        return self.answers

    def by_id(self, keys):
        for i in range(0, len(keys), AT_ONCE):
            some = keys[i : i + AT_ONCE]
            found = self.articles([k[5:] for k in some])
            if found is not None:
                by_id = {a["pmid"]: a for a in found}
                self.answers.update({k: by_id.get(k[5:]) for k in some})

    def articles(self, ids):
        """The articles of these ids, or None without a whole answer."""
        raw = self.call("efetch.fcgi", id=",".join(ids), retmode="xml")
        try:
            root = ET.fromstring(raw) if raw is not None else None
        except ET.ParseError:
            return None
        if root is None or root.tag != "PubmedArticleSet":
            return None
        return [article_of(el) for el in root.findall("PubmedArticle")]


# ---------------------------------------------------------------- check


def check(index, bank, today, given=None, get=None):
    papers, not_read, unnamed, nameless = {}, [], 0, 0

    def paper(keys, **more):
        """The paper of these keys, joined to one that shares a key."""
        have = next((papers[k] for k in keys if k in papers), None)
        have = have or {"keys": [], "documents": [], "claims": []}
        have["keys"] = sorted(set(have["keys"]) | set(keys))
        for k in have["keys"]:
            papers[k] = have
        for k, v in more.items():
            have[k].append(v)

    if index:
        for d in documents(index):
            keys = keys_of_document(d)
            if keys:
                paper(keys, documents={k: d.get(k) for k in ("file", "tag", "url", "sha")})
            elif not d.get("error"):
                unnamed += 1
    else:
        not_read.append("the library's index")
    if bank:
        for c in pc.bank_claims(bank):
            keys = keys_of_claim(c)
            if keys and live(c):
                paper(sorted(keys), claims=c["id"])
            elif live(c) and c.get("origin") == "round":
                nameless += 1
    else:
        not_read.append("the private bank")
    asked = Asked(given, get).ask(papers)
    out, silent = [], 0
    for one in {id(p): p for p in papers.values()}.values():
        got = [asked[k] for k in one["keys"] if k in asked]
        found = [a for a in got if a]
        # each identifier has to be answered, unless one of them has found the paper
        if not found and len(got) < len(one["keys"]):
            silent += 1
            out.append(dict(one, state="no answer"))
            continue
        if not found:
            out.append(dict(one, state="not in PubMed"))
            continue
        notices = [n for a in found for n in a.get("notices") or []]
        if any("Retracted Publication" in (a.get("types") or []) for a in found) and not any(
            n["kind"] == "retraction" for n in notices
        ):
            notices.append({"kind": "retraction", "notice": None})
        notices = [json.loads(x) for x in sorted({json.dumps(n, sort_keys=True) for n in notices})]
        keys = set(one["keys"])
        for a in found:  # the paper's other identifier, by which a claim may name it
            keys |= {"pmid:" + a["pmid"]} if a.get("pmid") else set()
            keys |= {"doi:" + a["doi"].lower()} if a.get("doi") else set()
        state = "noticed" if notices else "clean"
        out.append(dict(one, keys=sorted(keys), state=state, notices=notices))
    out.sort(key=lambda p: p["keys"])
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
        "answered": len(out) - silent,
        "no_answer": silent,
        "not_in_pubmed": states["not in PubMed"],
        "no_identifier": {"documents": unnamed, "claims_from_the_web": nameless},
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
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(new) + "\n")


def rests_on(c):
    return {str(x).casefold() for x in c.get("rests_on") or []}


def file_results(results, bank, date):
    before = {(n["kind"], n.get("notice"), k) for n in lines_of(bank, NOTICES) for k in n["keys"]}
    # by the paper itself, and by the document's tag or address where the claim has no identifier
    papers = [p for p in results["papers"] if p.get("notices")]
    lapse, reread, lines, lapsed, why = {}, {}, [], [], {}
    claims = [c for c in pc.bank_claims(bank) if live(c)]
    key = ei().tag_key

    def of(p):
        keys = set(p["keys"])
        tags = {key(d["tag"]) for d in p["documents"] if d.get("tag")}
        urls = {d["url"] for d in p["documents"] if d.get("url")}
        return [
            c
            for c in claims
            if keys & keys_of_claim(c)
            or c.get("url") in urls
            or key((c.get("source") or {}).get("title")) in tags
        ]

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

    rewrite(bank, change)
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
    append(bank, NOTICES, lines)
    append(bank, REREAD, due_now)
    return {
        "ok": True,
        "lapsed": sorted(lapsed),
        "to_read_again": [x["claim"] for x in due_now],
        "new_notices": len(lines),
    }


def due(bank):
    """The claims of `passes/reread.jsonl` with no reading of that day or later."""
    read = collections.defaultdict(str)
    for path in glob.glob(os.path.join(glob.escape(bank), "readings", "*", "*.jsonl")):
        for r in pc.load_jsonl([path]):
            read[r.get("claim")] = max(read[r.get("claim")], str(r.get("date")))
    claims = {c["id"]: c for c in pc.bank_claims(bank) if live(c)}
    out = {}
    for x in lines_of(bank, REREAD):
        if x["claim"] in claims and read[x["claim"]] < x["since"]:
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
    raw = asked.call("esearch.fcgi", term=term, retmode="json", retmax=FOUND, sort="relevance")
    try:
        ids = json.loads(raw)["esearchresult"]["idlist"] if raw is not None else None
        if not ids:
            return ids  # none, or no answer
        raw = asked.call("esummary.fcgi", id=",".join(ids), retmode="json")
        got = json.loads(raw)["result"] if raw is not None else None
    except (ValueError, KeyError, TypeError):
        return None
    if got is None:
        return None
    return [
        {
            "pmid": i,
            "title": ei().title_text(got[i].get("title")),
            "year": str(got[i].get("pubdate"))[:4],
            "type": pubmed_type(got[i].get("pubtype")),
        }
        for i in ids
        if i in got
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
