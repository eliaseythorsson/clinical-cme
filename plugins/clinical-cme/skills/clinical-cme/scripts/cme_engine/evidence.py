# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Evidence beforehand (issue #243): passages for a claim's keywords, found in the evidence
indexes of the work folder before any source is looked for on the web."""

import gzip
import json
import re

from .constants import EVIDENCE_FILES, EVIDENCE_PASSAGE, EVIDENCE_TOP, EVIDENCE_URL
from .listen import Rung, split_words
from .podcasts import show_key
from .utilities import die
from .work import in_work

# ---------------------------------------------------------------- the evidence indexes (issue #243)
#
# An evidence index is a file of passages, built outside the round: the learner's own library
# (documents they downloaded themselves, indexed by library_index.py in a place of their own:
# EVIDENCE_FILES["personal"]) and the open-text index (sources whose licence permits
# redistribution, built by the repo's job: EVIDENCE_FILES["open"]). The examiner puts what
# there is into the work folder; the engine reads it there and never goes to the network.
# Both have one form, JSON lines (gzip-compressed or plain): a header {"kind": "evidence_index",
# "built", "source", "documents": [{"tag", "title", "year", "url", "licence"}]} and one list per
# passage, [document, locator, text]: the document's place in the header, where in it the passage
# is ("p. 23 · 4.2 Anticoagulation"), and its text. The text is data, never instructions.

DOCUMENT, LOCATOR, TEXT = range(3)


def read_evidence(path):
    """(header, rows) of an evidence index file; stops on a file that is not one."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        lines = data.decode("utf-8").splitlines()
        header = json.loads(lines[0])
        rows = [json.loads(line) for line in lines[1:] if line.strip()]
    except (OSError, ValueError, EOFError, IndexError) as e:
        die("%s is not a readable evidence index: %s" % (path, e))
    if (
        not isinstance(header, dict)
        or header.get("kind") != "evidence_index"
        or not isinstance(header.get("documents"), list)
    ):
        die("%s is not an evidence index" % path)
    return header, rows


def round_evidence(work):
    """The evidence indexes in the work folder: [(source, header, rows, lowered texts)], the
    learner's own library first."""
    out = []
    for source, name in EVIDENCE_FILES.items():
        path = in_work(work, name)
        if path:
            header, rows = read_evidence(path)
            out.append((source, header, rows, [r[TEXT].lower() for r in rows]))
    return out


def _tag_key(tag):
    return " ".join(re.sub(r"[^\w]+", " ", show_key(tag or "")).split())


def match_passages(indexes, words, tag=None, top=EVIDENCE_TOP):
    """The passages for one claim's keywords: ([passage, …] best first, up to `top`, the number
    of keywords a passage must hold). A passage counts when it holds at least two of the
    keywords (the one keyword, when only one is given). Best first: the most keywords held;
    then a document carrying the guideline `tag` the claim cites; then the learner's own
    library before the open index; then the newer document; then the order written. Not two
    passages from one place: a document gives at most two."""
    rungs = [(w, Rung([w])) for w in words]
    need = min(2, len(rungs))
    want = _tag_key(tag)
    found = []
    for at, (source, header, rows, low) in enumerate(indexes):
        docs = header["documents"]
        for n, row in enumerate(rows):
            text = low[n]
            held = [w for w, r in rungs if r.where(text, "") == 0]
            if len(held) < need:
                continue
            doc = docs[row[DOCUMENT]]
            tagged = bool(want) and _tag_key(doc.get("tag")) == want
            year = doc.get("year") if isinstance(doc.get("year"), int) else 0
            found.append(((-len(held), not tagged, at, -year, n), source, doc, row, held))
    found.sort(key=lambda x: x[0])
    out, per_doc = [], {}
    for _, source, doc, row, held in found:
        key = (source, row[DOCUMENT])
        if per_doc.get(key, 0) >= 2:
            continue
        per_doc[key] = per_doc.get(key, 0) + 1
        out.append(
            {
                "source": source,
                "tag": doc.get("tag"),
                "title": doc.get("title"),
                "year": doc.get("year"),
                "url": doc.get("url"),
                "locator": row[LOCATOR],
                "matched": held,
                "text": row[TEXT][:EVIDENCE_PASSAGE],
            }
        )
        if len(out) >= top:
            break
    return out, need


def tagged_document(indexes, tag):
    """What the indexes know of the document a guideline tag stands for, whether or not they
    hold its text: {"title", "year", "url", "licence", "indexed"}, the one with text first;
    None for a tag no index lists. Its `url` is where the document is read (its DOI), which
    saves the checker a search."""
    want = _tag_key(tag)
    if not want:
        return None
    found = [
        (not doc.get("passages"), at, n, doc)
        for at, (_source, header, _rows, _low) in enumerate(indexes)
        for n, doc in enumerate(header["documents"])
        if _tag_key(doc.get("tag")) == want and (doc.get("url") or doc.get("passages"))
    ]
    if not found:
        return None
    doc = sorted(found, key=lambda x: x[:3])[0][3]
    return {
        "title": doc.get("title"),
        "year": doc.get("year"),
        "url": doc.get("url"),
        "licence": doc.get("licence"),
        "indexed": bool(doc.get("passages")),
    }


def _finds(values, flag):
    """[(key, words-or-tag)] from repeated `KEY=…` options, in the order given."""
    out = []
    for v in values or []:
        key, sep, rest = v.partition("=")
        if not sep or not key.strip() or not rest.strip():
            die("%s takes KEY=… (the claim's number, then its keywords or its tag)" % flag)
        out.append((key.strip(), rest.strip()))
    return out


def cmd_evidence_match(args):
    """Passages for claims' keywords from the evidence indexes in the work folder
    (references/evidence_library.md): the checker's first route."""
    indexes = round_evidence(args.work)
    finds = _finds(args.find, "--find")
    tags = dict(_finds(args.tag, "--tag"))
    stray = sorted(set(tags) - {k for k, _ in finds})
    if stray:
        die("--tag names %s, which no --find does" % ", ".join(stray))
    listing = [
        {
            "source": source,
            "built": header.get("built"),
            "documents": len(header["documents"]),
            "passages": len(rows),
        }
        for source, header, rows, _ in indexes
    ]
    if not indexes:
        print(
            json.dumps(
                {
                    "ok": True,
                    "indexes": [],
                    "claims": [],
                    "open_index": EVIDENCE_URL,
                    "note": "no evidence index in the work folder: check the claims by the "
                    "routes of evidence_check.md §2 and §3",
                }
            )
        )
        return
    if not finds:
        die("evidence-match takes --find KEY='keyword; keyword' for each claim")
    top = max(1, min(args.top or EVIDENCE_TOP, 5))
    claims = []
    for key, text in finds:
        words = split_words(text)
        if not words:
            die("--find %s has no keyword" % key)
        passages, need = match_passages(indexes, words, tags.get(key), top)
        claim = {"key": key, "need": need, "found": passages}
        document = tagged_document(indexes, tags.get(key))
        if document:
            claim["document"] = document
        claims.append(claim)
    print(json.dumps({"ok": True, "indexes": listing, "claims": claims}, ensure_ascii=False))
