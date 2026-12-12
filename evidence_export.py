#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The tester export (issue #275, part of #252; plan #245): a library's recommendation rows and
topic cards without the guidelines' wording, for testers who get the derived layer only. Nothing
here ships with the plugin, and nothing it reads or writes is committed to this repository: the
rows, their paraphrases and the export all come from the owner's own documents.

Each row of the library keeps the guideline's own wording (evidence_index.py, issue #266). A
model writes a paraphrase of each (one pass over the rows, the brief in docs/tester-export.md),
kept in the library folder as `_rows/paraphrases.jsonl`, one line a row:

    {"row": "<row id>", "text_sha": "<12 hex: words_sha() of the row's text>", "paraphrase": "…"}

(an empty paraphrase: the model found the row is not a recommendation, and it is left out)

A later line for the same row wins; a line whose `text_sha` is not that of the row's text as
the library holds it now (the row was read again, differently) is stale and asked again. The
file is read, and a paraphrase's staleness judged, by evidence_rows.py's kept answers (kind
"paraphrases", issue #373; `words_sha` there is the hash).

    python3 evidence_export.py todo LIBRARY.db [--paraphrases FILE] [--cards cards.jsonl]
                                    [--cards-only] [--tag TAG …] [--limit N]
        The rows that have no current paraphrase, as JSON lines for the model's pass: {"row",
        "text_sha", "tag", "page", "strength", "level", "text"}; the rows of the topic cards
        first. How many, and about how many tokens, go to stderr.

    python3 evidence_export.py export LIBRARY.db --paraphrases FILE [--cards cards.jsonl]
                                      [--confirmed confirmed.jsonl] --out DIR
        The export, in DIR: `library.jsonl.gz` and `library.db.gz` (the index in the form the
        engine's `evidence-match` reads, holding the rows with their paraphrase in place of their
        text, and no passages), `cards.jsonl` (the topic cards, each row's text its paraphrase)
        `checklist.tsv` (every guideline of the library: tag, year, title, address, rows, and
        the file name to save it under: what a tester downloads to build the full version) and
        `export.json` (what was exported and what was left out, and why). Left out: every
        passage; every row's wording, its section heading and its file name; a row without a
        current paraphrase; a paraphrase too close to the guideline's wording (`too_close`: a
        run of COPY_RUN words of the row or of any passage or row of its document, or all of a
        shorter row, in the same order); a card with no row left. A row confirmed in the library
        (or in `--confirmed`, the owner's confirmed.jsonl) stays confirmed: its wording was read
        against its page. A card's row that the card pass (issue #310, docs/card-pass.md) gave a
        paraphrase of its own takes that one, under the same tests, before the file's.

Python 3.8+, standard library only.
"""

import argparse
import datetime as dt
import gzip
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys

EXPORT_VERSION = 1
COPY_RUN = 8  # words of a row's wording, in its order, that make a paraphrase a copy
WORDING = "paraphrase"  # what a row's text is in the export (a document's `wording`)
HOWTO = "https://github.com/eliaseythorsson/clinical-cme/blob/main/docs/tester-export.md"
# a document's fields the export keeps: what a citation and the engine need, not where the
# owner keeps the file or what his build found wrong with it
DOC_FIELDS = ("tag", "also", "title", "year", "url", "pages", "sha", "rows_family")

_EI = {}


def ei():
    """evidence_index.py from beside this file."""
    if "m" not in _EI:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence_index.py")
        spec = importlib.util.spec_from_file_location("evidence_index", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _EI["m"] = module
    return _EI["m"]


def lf():
    """The library's format (the engine's library_format.py, ADR 0029), as evidence_index.py
    beside this file loaded it."""
    return ei().lf


def er():
    """evidence_rows.py beside this file (as evidence_index.py loads it), whose kept answers
    read the paraphrases (issue #373)."""
    module = ei().rows_module()
    if module is None:
        raise ImportError("evidence_rows.py is not beside evidence_export.py")
    return module


def words(text):
    """A text's words as compared for copying: folded as the index folds text, letters and
    digits only (`evidence_rows.folded_words`, which the paraphrases' hash reads too)."""
    return er().folded_words(text)


def longest_run(a, b):
    """The most words of `a` that stand in `b` one after another in the same order."""
    best, prev = 0, [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def too_close(paraphrase, text, run=COPY_RUN):
    """Whether a paraphrase copies its row: `run` words of the row in its order, or the whole
    of a row shorter than that."""
    p, t = words(paraphrase), words(text)
    if not p or not t:
        return False
    return longest_run(t, p) >= min(run, len(t))


def read_confirmed(path):
    """{row id: the hash of the file it was confirmed in} of a confirmed.jsonl (none without
    one), read as the engine reads it (`library_format.read_confirmed_file`)."""
    return {r["row"]: r["sha"] for r in lf().read_confirmed_file(path)} if path else {}


def card_wording():
    """What a card's row holds of the guideline's wording, which the export leaves out: its
    text and section heading, the fields of the abbreviation pass (`library_format.ROW_ABBREV`,
    issue #324: the table's sub-heading, the wording written out, the abbreviations and those
    left unexplained), the card pass's paraphrase (tested on its own, `card_paraphrase`) and the
    other reading's wording of a disputed row (issue #344)."""
    return ("text", "section") + lf().ROW_ABBREV + ("paraphrase", "second_text")


def library_rows(db):
    """[(rowid, the row's fields with its `doc` and `text`)] of a library's database, in its
    order, read as the engine reads them (`library_format.row_from_columns`)."""
    names = ei().row_columns(db)
    out = []
    for r in db.execute("select rowid, %s from rows" % ", ".join(names)):
        document, text, fields = lf().row_from_columns(names, r[1:])
        out.append((r[0], dict(fields, doc=document, text=text)))
    return out


def library_documents(db):
    return [json.loads(j) for _, j in db.execute("select id, json from documents order by id")]


def runs(text, run=COPY_RUN):
    """The runs of `run` words of a text, as a set."""
    w = words(text)
    return {tuple(w[i : i + run]) for i in range(len(w) - run + 1)}


def document_runs(db, rows, documents, run=COPY_RUN):
    """{document: the runs of `run` words of its passages and rows}: what a paraphrase of one of
    its rows must not hold, so that no sentence of the guideline comes back through it."""
    out = {d: set() for d in documents}
    if not documents:
        return out
    marks = ", ".join(str(int(d)) for d in documents)
    for doc, text in db.execute("select doc, text from passages where doc in (%s)" % marks):
        out[doc] |= runs(text, run)
    for _, row in rows:
        if row["doc"] in out:
            out[row["doc"]] |= runs(row["text"], run)
    return out


def copies_text(paraphrase, held, run=COPY_RUN):
    """Whether a paraphrase holds one of a document's runs of words (`document_runs`)."""
    return bool(held) and not runs(paraphrase, run).isdisjoint(held)


def read_paraphrases(path):
    """The paraphrases kept in `path` (kind "paraphrases" of evidence_rows.py's kept answers: a
    mapping of row id to {"text_sha", "paraphrase"}, with its `problems`). No file: none."""
    if not path:
        return er().Answers("paraphrases")
    return er().answers(None, "paraphrases", path)


def state(row, paraphrases):
    """(`ok`, the paraphrase) of a row, or (`missing` | `stale` | `not_a_row` | `too_close`,
    None): `not_a_row` when the model returned an empty paraphrase (a heading or a footnote read
    as a row). Whether one is current is the kept answers' rule (`Answers.for_row`); whether it
    copies its row is the export's (`too_close`)."""
    rows = er()
    status, got = rows.as_answers(paraphrases, "paraphrases").for_row(row)
    if status == rows.NONE:
        return "missing", None
    if status == rows.STALE:
        return "stale", None
    if not got["paraphrase"]:
        return "not_a_row", None
    if too_close(got["paraphrase"], row["text"]):
        return "too_close", None
    return "ok", got["paraphrase"]


def card_paraphrase(row, held):
    """The paraphrase the card pass (issue #310) wrote for a card's row, when it has one that
    is not too close to the row's wording or to its document's (`held`, `document_runs`): the
    export's text for that row in that card, before the row's own in the paraphrase file."""
    para = " ".join(str(row.get("paraphrase") or "").split())
    if not para or too_close(para, row.get("text") or "") or copies_text(para, held):
        return None
    return para


def card_row_confirmed(row, confirmed):
    """Whether a card's row stands confirmed: in the library, or in the owner's confirmed.jsonl."""
    rid = str(row.get("id") or "")
    return bool(row.get("confirmed")) or confirmed.get(rid) == lf().split_row_id(rid)[0]


# ---------------------------------------------------------------- todo


def todo(db_path, paraphrases, cards=(), cards_only=False, tags=(), limit=None):
    """The rows without a current paraphrase, for the model's pass: [{"row", "text_sha", "tag",
    "page", "strength", "level", "text"}], the rows of the cards first (a card's row that the card
    pass gave a paraphrase the export can use is not asked for the card), then in the database's order; with
    `tags`, only rows of documents carrying one of them."""
    paraphrases = er().as_answers(paraphrases, "paraphrases")  # once, not a row at a time
    words_sha = er().words_sha
    db = sqlite3.connect(db_path)
    try:
        docs = library_documents(db)
        rows = library_rows(db)
        doc_of = {row["id"]: row["doc"] for _, row in rows}
        # the documents of card rows with the card pass's paraphrase (issue #310), to test it
        texts = document_runs(
            db,
            rows,
            {
                doc_of[r["id"]]
                for card in cards or ()
                for r in card.get("rows") or ()
                if r.get("paraphrase") and r.get("id") in doc_of
            },
        )
    finally:
        db.close()
    keys = {ei().tag_key(t) for t in tags or ()}
    in_cards = {}
    for n, card in enumerate(cards or ()):
        for r in card.get("rows") or ():
            # the card pass wrote one for the card (issue #310) that the export can use
            if not card_paraphrase(r, texts.get(doc_of.get(r.get("id")), ())):
                in_cards.setdefault(r.get("id"), n)
    out = []
    for rowid, row in rows:
        doc = docs[row["doc"]]
        if keys and not keys & {
            ei().tag_key(t) for t in [doc.get("tag")] + (doc.get("also") or [])
        }:
            continue
        if cards_only and row["id"] not in in_cards:
            continue
        if state(row, paraphrases)[0] in ("ok", "not_a_row"):
            continue
        out.append(
            (
                (in_cards.get(row["id"], len(in_cards) + 1), rowid),
                {
                    "row": row["id"],
                    "text_sha": words_sha(row["text"]),
                    "tag": doc.get("tag"),
                    "page": row["page"],
                    "strength": row["strength"],
                    "level": row["level"],
                    "text": row["text"],
                },
            )
        )
    out = [x for _, x in sorted(out, key=lambda x: x[0])]
    return out[:limit] if limit else out


# ---------------------------------------------------------------- export


def export(db_path, paraphrases, cards_header, cards, confirmed, today):
    """(header, lines, cards lines, report) of the export: the index's header and row lines in
    evidence_index's form, every row's text its paraphrase; the cards with the same; and what
    was left out and why."""
    paraphrases = er().as_answers(paraphrases, "paraphrases")  # once, not a row at a time
    db = sqlite3.connect(db_path)
    try:
        docs = library_documents(db)
        rows = library_rows(db)
        meta = dict(db.execute("select key, value from meta"))
        doc_of = {row["id"]: row["doc"] for _, row in rows}
        wanted = {row["doc"] for _, row in rows if state(row, paraphrases)[0] == "ok"}
        wanted |= {  # the documents of card rows with the card pass's paraphrase (issue #310)
            doc_of[r["id"]]
            for card in cards or ()
            for r in card.get("rows") or ()
            if r.get("paraphrase") and r.get("id") in doc_of
        }
        texts = document_runs(db, rows, wanted)
    finally:
        db.close()
    kept_docs, where, lines = [], {}, []
    report = {"rows": len(rows), "exported": 0, "missing": 0, "stale": 0, "too_close": 0}
    report["not_a_row"] = 0
    copies, paraphrased = [], {}
    for _, row in rows:
        said, para = state(row, paraphrases)
        if said == "ok" and copies_text(para, texts.get(row["doc"], ())):
            said, para = "too_close", None
        report["exported" if said == "ok" else said] += 1
        if said == "too_close":
            copies.append(row["id"])
        if said != "ok":
            continue
        doc = docs[row["doc"]]
        if row["doc"] not in where:
            where[row["doc"]] = len(kept_docs)
            kept = {k: doc[k] for k in DOC_FIELDS if doc.get(k) not in (None, [], "")}
            kept.update({"passages": 0, "rows": 0, "wording": WORDING})
            kept_docs.append(kept)
        at = where[row["doc"]]
        kept_docs[at]["rows"] += 1
        sure = bool(row["confirmed"]) or confirmed.get(row["id"]) == (
            doc.get("sha") or lf().split_row_id(row["id"])[0]
        )
        fields = {
            "id": row["id"],
            "page": row["page"],
            "number": row["number"],
            "section": None,  # a heading is the guideline's wording too
            "strength": row["strength"],
            "level": row["level"],
            "family": row["family"],
            "source": row["source"] or "rule",
            "confirmed": 1 if sure else 0,
        }
        if row.get("grade"):  # the marker as printed (issue #369): not the wording
            fields["grade"] = row["grade"]
        locator = " · ".join(
            x for x in ("p. %s" % row["page"] if row["page"] else "", row["number"] or "") if x
        )
        lines.append([at, locator, para, fields])
        paraphrased[row["id"]] = (para, fields["confirmed"])
    report["too_close_rows"] = copies[:40]
    header = ei().header_of("derived", today, kept_docs)
    header.update({"wording": WORDING, "library_built": meta.get("built"), "howto": HOWTO})
    out_cards, card_report = [], {"cards": len(cards), "kept": 0, "dropped": 0, "rows_dropped": 0}
    card_report["card_paraphrases"] = 0
    for card in cards:
        kept_rows = []
        for r in card.get("rows") or ():
            got = paraphrased.get(r.get("id"))
            own = card_paraphrase(r, texts.get(doc_of.get(r.get("id")), ()))
            if own:  # the card pass's paraphrase of the row for this point (issue #310)
                card_report["card_paraphrases"] += 1
                got = (own, got[1] if got else card_row_confirmed(r, confirmed))
            if not got:
                card_report["rows_dropped"] += 1
                continue
            r = {k: v for k, v in r.items() if k not in card_wording()}
            r.update({"text": got[0], "wording": WORDING, "confirmed": 1 if got[1] else 0})
            kept_rows.append(r)
        if not kept_rows:
            card_report["dropped"] += 1
            continue
        card_report["kept"] += 1
        out_cards.append(dict(card, rows=kept_rows))
    head = lf().cards_header(today)  # the cards as read, in this version's shape
    head.update({"wording": WORDING, "library_built": meta.get("built")})
    if (cards_header or {}).get("blueprint"):
        head["blueprint"] = cards_header["blueprint"]
    report["documents"] = len(kept_docs)
    report["cards"] = card_report
    return header, lines, [head] + out_cards, report, checklist(docs)


def checklist(docs):
    """The download checklist: every document of the library with a guideline tag, as
    (tag, year, title, url, rows), by tag; what a tester downloads to build the full version,
    each file named after its tag."""
    out = {}
    for d in docs:
        if d.get("tag") and d["tag"] not in out:
            out[d["tag"]] = (
                d["tag"],
                d.get("year"),
                d.get("title"),
                d.get("url"),
                d.get("rows") or 0,
            )
    return [out[k] for k in sorted(out, key=lambda t: t.casefold())]


def checklist_tsv(rows):
    lines = ["tag\tyear\ttitle\turl\trows\tfile name"]
    for tag, year, title, url, n in rows:
        name = " ".join(re.sub(r"[/\\:]+", " ", tag).split()) + ".pdf"
        lines.append(
            "\t".join(
                " ".join(str(x).split()) if x is not None else ""
                for x in (tag, year, title, url, n, name)
            )
        )
    return "\n".join(lines) + "\n"


def write_export(out, header, lines, cards, report, listed=()):
    """The export's files in `out`; their names and sizes."""
    os.makedirs(out, exist_ok=True)
    m = ei()
    files = {}
    lines_file, db_file, cards_file = lf().LINES_FILE, lf().DB_FILE, lf().CARDS_FILE
    data = m.pack(header, lines)
    with open(os.path.join(out, lines_file), "wb") as f:
        f.write(data)
    files[lines_file] = len(data)
    if m.has_fts5():
        db = os.path.join(out, db_file)
        m.write_db(db, header, lines)
        with open(db, "rb") as src, gzip.GzipFile(
            os.path.join(out, db_file + ".gz"), "wb", mtime=0
        ) as z:
            shutil.copyfileobj(src, z)
        os.remove(db)
        files[db_file + ".gz"] = os.path.getsize(os.path.join(out, db_file + ".gz"))
    files[cards_file] = m.write_cards(os.path.join(out, cards_file), cards)
    with open(os.path.join(out, "checklist.tsv"), "w", encoding="utf-8") as f:
        f.write(checklist_tsv(listed))
    files["checklist.tsv"] = os.path.getsize(os.path.join(out, "checklist.tsv"))
    said = {
        "v": EXPORT_VERSION,
        "kind": "tester_export",
        "built": header["built"],
        "library_built": header.get("library_built"),
        "wording": WORDING,
        "about": "Recommendation rows and topic cards of a guideline library, each "
        "recommendation in a model's paraphrase with its citation (guideline, page, number, "
        "strength, level); no passage and no wording of a guideline. Paraphrases are not "
        "quotations: cite the guideline, not the paraphrase. How it was made, and how to build "
        "the full version from your own downloads: " + HOWTO,
        "files": files,
    }
    said.update(report)
    with open(os.path.join(out, "export.json"), "w", encoding="utf-8") as f:
        json.dump(said, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return said


# ---------------------------------------------------------------- the command line


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("todo")
    s.add_argument("--cards-only", action="store_true")
    s.add_argument("--tag", action="append", default=[])
    s.add_argument("--limit", type=int)
    s = sub.add_parser("export")
    s.add_argument("--confirmed")
    s.add_argument("--out", required=True)
    s.add_argument("--today")
    for p in sub.choices.values():
        p.add_argument("db", help="the library's database (library.db, or library.db.gz)")
        p.add_argument(
            "--paraphrases", help="default: _rows/%s beside the index" % lf().PARAPHRASES
        )
        p.add_argument("--cards", help="the topic cards (default: cards.jsonl beside the db)")
    args = ap.parse_args(argv)
    db = args.db
    if not os.path.isfile(db):
        print(json.dumps({"ok": False, "error": "%s is not a file" % db}))
        return 1
    scratch = None
    if db.endswith(".gz"):
        import tempfile

        scratch = tempfile.mkdtemp(prefix="evidence-export-")
        with gzip.open(db, "rb") as src, open(os.path.join(scratch, lf().DB_FILE), "wb") as f:
            shutil.copyfileobj(src, f)
        db = os.path.join(scratch, lf().DB_FILE)
    try:
        here = os.path.dirname(os.path.abspath(args.db))
        para_path = args.paraphrases or os.path.join(
            os.path.dirname(here), lf().AI_FOLDER, lf().PARAPHRASES
        )
        paraphrases = read_paraphrases(para_path)
        cards_header, cards = lf().read_cards_file(
            args.cards or os.path.join(here, lf().CARDS_FILE)
        )
        if args.command == "todo":
            found = todo(db, paraphrases, cards, args.cards_only, args.tag, args.limit)
            for rec in found:
                print(json.dumps(rec, ensure_ascii=False))
            chars = sum(len(r["text"]) + 120 for r in found)
            print(
                json.dumps({"rows": len(found), "tokens_about": chars // 4}),
                file=sys.stderr,
            )
            return 0
        today = args.today or dt.date.today().isoformat()
        header, lines, card_lines, report, listed = export(
            db, paraphrases, cards_header, cards, read_confirmed(args.confirmed), today
        )
        said = write_export(args.out, header, lines, card_lines, report, listed)
        said.update({"ok": True, "out": args.out, "paraphrases": para_path})
        print(json.dumps(said, ensure_ascii=False))
        return 0
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
