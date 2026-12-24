# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What a rebuilt library index changed, page by page, and the bank's claims that stand on a
changed page (issue #823). A maintainer's check before an index is replaced
(`docs/tasks/library-update.md`); it only reads.

    python3 evidence_changes.py OLD NEW [--bank BANK ...] [--out changed.json]

OLD and NEW each hold a `library.db` (or `library.db.gz`), or are that file. A document is the
same in both by its file's hash, else by its tag. Each page's text is compared without its white
space, and a page that differs is counted under every reason that holds:

    correction  a correction printed elsewhere is now shown with the page
    signs       a comparison or minus sign, a power or another mark reads otherwise
    figures     a figure of the page is new or gone ("75100" that is now "75-100")
    lost        words of the old page stand nowhere on the new one or the pages beside it
    gained      words the old page lacked

`lost` is what must be empty, or be explained page by page, before NEW takes OLD's place. A claim
is listed when its source's document has changed on the page its locator names; `closer` is true
where a figure of the claim stands by the change, so that those are read first. `--bank` may be
given more than once (a public and a private bank). Prints counts on one JSON line, and writes
`--out` with documents, pages and claim ids: never a word of the text or of a claim. Exit 0;
2 when a file is not there."""

import argparse
import collections
import gzip
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from glob import glob

REASONS = ("correction", "signs", "figures", "lost", "gained")
CORRECTION = " \u00b7 Correction printed on p. "
NOTE = " \u00b7 Signs to read on the page itself"
PAGE_RE = re.compile(r"(?:.*?\b)?p\. ?(\d+)")
WORD_RE = re.compile(r"[^\W\d_]{2,}")
FIGURE_RE = re.compile(r"\d+(?:[.,]\d+)*")
MARK_RE = re.compile(r"[^\w\s]|[\u00b2\u00b3\u00b9\u2070-\u209f]")
GONE_TAIL = re.compile(r"[^\W\d_]{2,}")


def open_index(path):
    """(database, folder to remove or None) of an index: a folder, a database, or it packed."""
    for name in ("", "library.db", "library.db.gz"):
        at = os.path.join(path, name) if name else path
        if os.path.isfile(at):
            break
    else:
        raise OSError("no library.db in %s" % path)
    if not at.endswith(".gz"):
        return sqlite3.connect(at), None
    scratch = tempfile.mkdtemp(prefix="evidence-changes-")
    whole = os.path.join(scratch, "library.db")
    with gzip.open(at, "rb") as packed, open(whole, "wb") as out:
        shutil.copyfileobj(packed, out)
    return sqlite3.connect(whole), scratch


def page_number(locator):
    m = PAGE_RE.match(locator or "")
    return int(m.group(1)) if m else None


def read_pages(db):
    """({document number: its entry}, {(number, page): text}, {(number, page): [correction]}) of
    a database; the notes on doubtful signs are left out."""
    docs = {n: json.loads(j) for n, j in db.execute("select id, json from documents")}
    pages, corrections = collections.defaultdict(list), collections.defaultdict(list)
    for doc, locator, text in db.execute("select doc, locator, text from passages order by id"):
        key = (doc, page_number(locator) or 0)
        if CORRECTION in (locator or ""):
            corrections[key].append(text)
        elif not (locator or "").endswith(NOTE):
            pages[key].append(text or "")
    return docs, {k: "\n".join(v) for k, v in pages.items()}, corrections


def pairs(old, new):
    """{old document number: new one}: the same file, else the same tag."""
    by_sha = {d.get("sha"): n for n, d in new.items() if d.get("sha")}
    by_tag = {d.get("tag"): n for n, d in new.items() if d.get("tag")}
    out = {}
    for n, d in old.items():
        same = by_sha.get(d.get("sha"))
        out[n] = same if same is not None else by_tag.get(d.get("tag"))
    return out


def _near(pages, doc, page):
    return " ".join(pages.get((doc, p), "") for p in (page - 1, page, page + 1))


def _counts(rx, text):
    return collections.Counter(x.casefold() for x in rx.findall(text))


def _letters(text):
    return "".join(x.casefold() for x in GONE_TAIL.findall(text))


def lost_words(before, around):
    """The words of an old page that the new page and those beside it do not hold. A word is
    looked for as letters alone too, since a hyphen may now join or part it."""
    have, letters = _counts(WORD_RE, around), None
    gone = collections.Counter()
    was = _counts(WORD_RE, before)
    for word in was - have:
        letters = _letters(around) if letters is None else letters
        if letters.count(word) < was[word]:
            gone[word] = was[word] - letters.count(word)
    return gone


def compare(before, after, around):
    """(reasons, figures by the change) of one page: its old and new text, and the new text of
    the page and those beside it."""
    a, b = "".join(before.split()), "".join(after.split())
    if a == b:
        return [], set()
    why = []
    if _counts(MARK_RE, before) != _counts(MARK_RE, after):
        why.append("signs")
    old, new = _counts(FIGURE_RE, before), _counts(FIGURE_RE, after)
    if old != new:
        why.append("figures")
    if lost_words(before, around):
        why.append("lost")
    if _counts(WORD_RE, after) - _counts(WORD_RE, before):
        why.append("gained")
    near = set((old - new) | (new - old))
    signed = re.compile(r"([^\w\s.,;:()\[\]]?)\s?(\d+(?:[.,]\d+)*)")
    near |= {m[1] for m in set(signed.findall(before)) ^ set(signed.findall(after))}
    return why or ["signs"], near


def changed_pages(old, new):
    """({(old document's entry index, page): (reasons, figures)}, documents of `old` that `new`
    lacks) of two databases read by `read_pages`."""
    docs, pages, was = old
    ndocs, npages, corrections = new
    match, out = pairs(docs, ndocs), {}
    for (doc, page), text in sorted(pages.items()):
        to = match[doc]
        if to is None:
            continue
        why, near = compare(text, npages.get((to, page), ""), _near(npages, to, page))
        if why:
            out[doc, page] = (why, near)
    back = {to: n for n, to in match.items() if to is not None}
    for (to, page), text in sorted(npages.items()):
        if to in back and (back[to], page) not in pages and text.strip():
            out[back[to], page] = (["gained"], set(FIGURE_RE.findall(text)))
    for (to, page), said in sorted(corrections.items()):
        doc = back.get(to)
        if doc is not None and said != was.get((doc, page)):
            why, near = out.get((doc, page), ([], set()))
            out[doc, page] = (
                ["correction"] + list(why),
                near | set(FIGURE_RE.findall(" ".join(said))),
            )
    return out, sorted(docs[n].get("file") or "" for n, to in match.items() if to is None)


def changed_rows(old, new):
    """{(old document number, page)} of the rows, by id, whose wording differs; the ids that are
    gone."""
    try:
        was = {r[0]: r[1:] for r in old.execute("select id, doc, page, text from rows")}
        now = dict(new.execute("select id, text from rows"))
    except sqlite3.Error:
        return set(), []
    changed = {(d, p) for i, (d, p, t) in was.items() if i in now and now[i] != t}
    return changed, sorted(i for i in was if i not in now)


def bank_claims(bank):
    """The claims of a bank's files, those that lapsed left out."""
    for path in sorted(glob(os.path.join(bank, "claims", "**", "*.jsonl"), recursive=True)):
        with open(path, encoding="utf-8") as f:
            for line in f:
                claim = json.loads(line) if line.strip() else {}
                if claim.get("id") and claim.get("standing") != "lapsed":
                    yield claim


def _key(tag):
    return " ".join(re.sub(r"[-_/]", " ", str(tag or "")).casefold().split())


def claims_on(claims, docs, changed):
    """The claims whose source and page are in `changed`: [{id, document, page, why, closer,
    signed}], those with a figure by the change first."""
    by_tag = {}
    for n, d in sorted(docs.items()):
        for tag in [d.get("tag")] + list(d.get("also") or []):
            by_tag.setdefault(_key(tag), n)
    out = []
    for c in claims:
        source = c.get("source") or {}
        doc = by_tag.get(_key(source.get("title") if isinstance(source, dict) else source))
        page = page_number(c.get("locator"))
        if doc is None or page is None or (doc, page) not in changed:
            continue
        why, near = changed[doc, page]
        figures = set(FIGURE_RE.findall(str(c.get("statement") or "")))
        out.append(
            {
                "id": c["id"],
                "point": c.get("point"),
                "document": docs[doc].get("file"),
                "page": page,
                "why": list(why),
                "closer": bool(figures & near),
                "standing": c.get("standing"),
            }
        )
    return sorted(out, key=lambda x: (not x["closer"], x["document"] or "", x["page"], x["id"]))


def report(old_path, new_path, banks=()):
    """(what is printed, what `--out` holds) for two indexes and the banks."""
    scratch = []
    try:
        opened = []
        for path in (old_path, new_path):
            db, folder = open_index(path)
            opened.append(db)
            scratch.append(folder)
        old, new = (read_pages(db) for db in opened)
        changed, gone = changed_pages(old, new)
        rows, rows_gone = changed_rows(*opened)
        for db in opened:
            db.close()
    finally:
        for folder in scratch:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
    for key in rows:
        changed.setdefault(key, (["signs"], set()))
    docs = old[0]
    claims = [c for bank in banks for c in claims_on(bank_claims(bank), docs, changed)]
    claims.sort(key=lambda x: (not x["closer"], x["document"] or "", x["page"], x["id"]))
    why = collections.Counter(w for reasons, _ in changed.values() for w in reasons)
    said = {
        "ok": True,
        "documents": len({d for d, _ in changed}),
        "pages": len(changed),
        "why": {k: why[k] for k in REASONS},
        "documents_gone": len(gone),
        "rows_changed": len(rows),
        "rows_gone": len(rows_gone),
        "claims": len(claims),
        "claims_closer": sum(1 for c in claims if c["closer"]),
    }
    listed = {}
    for (doc, page), (reasons, _) in sorted(changed.items()):
        listed.setdefault(docs[doc].get("file"), []).append([page, list(reasons)])
    whole = dict(said, pages_by_document=listed, gone=gone, rows_gone_ids=rows_gone)
    whole["claims_listed"] = claims
    return said, whole


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--bank", action="append", default=[], help="a clone of a claims bank")
    ap.add_argument("--out", help="the pages and the claims' ids, as JSON")
    args = ap.parse_args(argv)
    for bank in args.bank:
        if not os.path.isdir(os.path.join(bank, "claims")):
            print(json.dumps({"ok": False, "error": "no claims folder in %s" % bank}))
            return 2
    try:
        said, whole = report(args.old, args.new, args.bank)
    except (OSError, EOFError, sqlite3.Error) as e:
        print(json.dumps({"ok": False, "error": str(e)[:200]}))
        return 2
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(whole, f, ensure_ascii=False, indent=1)
            f.write("\n")
    print(json.dumps(said, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
