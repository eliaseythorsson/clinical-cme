# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Tables, flowcharts and figures the text lost: transcribed from the page's picture, checked by a
second agent against it, and read as units of their own.

    RUN/pics/list.jsonl         {"doc", "page", "tag", "what", "why", "worth": 1 or 2, "layer"}:
                                the pages; only those worth 1 are transcribed
    RUN/pics/<doc>/p<N>.jpg     the page; `.txt` beside it is the PDF's own text, where it has one
    RUN/pics/<doc>/p<N>.w.md    as transcribed; `p<N>.v.md` as checked: only this one is read
    RUN/pics/leftjudged.jsonl       {"doc", "page", "verdict", "why"}: pages a reader named that were
                                looked at and are not worth a transcription
    RUN/prose/list.jsonl        {"doc", "page"}: pages whose running text the extraction lost;
                                the text recovered is `prose/<doc>/p<N>.md`

`pictures-captions RUN BATCH ...` puts pages on the list that print a caption and not what it
belongs to; `batch` does it for each new batch. A part of a text is not handed out to a reader while
one of its listed pages is unchecked, nor a part of tables to anybody while a picture is missing:
the queue names those pages (`held_back`).

`pictures-next RUN WORKER` hands out up to eight pages to transcribe or to check (never both of one
page to one worker), `pictures-next RUN --status` counts them. `pictures-check RUN DOC/PAGE ...`
tests how a page was written: rows without the contraindications the others have, "as above", and
lines that cannot be right (`units_check.py`).

`pictures-units RUN NAME` makes a batch of the documents whose every listed page is checked and
whose text batch is finished, with a copy of the bank and of all finished claims in its `bank/`, and
puts it in BATCHES. A unit holds each table with the running text of its page and of the pages
before and after; what is printed once for all rows is repeated on each (`every_row`), and a line
that cannot be right is marked.

`pictures-figures` names checked pages with figures that the page's own text does not hold: a hint
of a misread one. `pictures-left` names the pages that readers reported as unreadable
(`LEFTOUT.md`) and nobody has judged."""

import collections
import hashlib
import json
import os
import re
import shutil
import time

from . import context, units_check
from .base import ROOT, RULES, load, pc, read_json
from .doctext import running_text
from .layout import (
    add_batch,
    add_lines,
    bank_for,
    batches,
    index_for,
    is_pictures,
    limits,
    locked,
    put_json,
    rest_words,
    run_of,
    write_lines,
)
from .state import standing

UNIT_WORDS = 5000  # words of a unit of transcriptions at most; a claim to be checked counts 25
FIRST = 61  # the number of a document's first such unit: never one of its text's
STALE = 40 * 60  # seconds after which pages handed out are handed out again
HANDFUL = 8
WRITTEN = "ALREADY WRITTEN FROM THESE PAGES (do not write again; first check each against the"
WRITTEN += " transcription)"
LOST_TEXT = "[running text lost from the first reading]"
NOTHING = "NOTHING CLINICAL"
BESIDE = "---- BESIDE THE TABLES: running text of p. %d (for the conditions; write nothing from it alone)"
FEW = 60  # words after a table's caption below which the table itself is not there

CAPTION = re.compile(
    r"^[ \t]*(?:Supplementary |Online )?(table|box|figure|fig\.|algorithm|flow ?chart)[ \t]*"
    r"(?:[A-Z]{0,2}\d+(?:[.-]\d+)*[a-z]?|[IVX]+)\b[ \t]*[.:|–—-]?[ \t]*(?=(\S))",
    re.I | re.M,
)
IN_A_SENTENCE = re.compile(r"[a-z,;)]")  # "Table 3 lists ...": no caption
# asked of the title alone: a note under a table of doses may well say "Abbreviations: ..."
NOT_FOR_US = re.compile(
    r"evidence profile|(?-i:GRADE) (?:evidence|profile|summary|approach|methodology)|forest plot"
    r"|funnel plot|kaplan|survival curve|PRISMA|search strategy|study selection|risk of bias"
    r"|^(?:list of |common )?abbreviations",
    re.I,
)
TITLE = re.compile(
    r"(?:[^\n.]|\.(?=\S))+(?:\n(?![ \t]*\n)(?:[^\n.]|\.(?=\S))+)?"
)  # two lines at most
ROW = re.compile(r"^\s*(?:[-*•]\s*)?(?P<head>[^=]+?): (?P<cells>.+ = .+)$")
WARNING = re.compile(r"contra-?indicat", re.I)
SHARED_LINE = re.compile(
    r"^\s*(?:[-*•]\s+)?(?:\*\*|__)?FOR EVERY ROW(?:\*\*|__)?\s*:?(?:\*\*|__)?\s*(?P<what>.*?)\s*$",
    re.I,
)
MARKUP = re.compile(r"^[\s#*_•-]+")  # of a caption in a transcription: "**Table 3. ...**"
ENTRY = re.compile(r"^\s*[-*•]\s+\S| = |->|→|^[^:]{1,80}: .*\d")  # a row or branch, however written
A_NOTE = re.compile(r"^(?:abbreviations?|foot ?notes?|notes?|source|key)\b", re.I)
AS_ABOVE = re.compile(r"\b(?:as above|see above|ditto|same as (?:above|before))\b", re.I)


def wanted_pages(run):
    """[row] of the pages worth a transcription, each once."""
    out = {}
    for r in load(os.path.join(run, "pics", "list.jsonl")):
        if r["worth"] == 1:
            out.setdefault((r["doc"], r["page"]), r)
    return list(out.values())


def picture(run, doc, page, end):
    return os.path.join(run, "pics", doc, "p%d.%s" % (page, end))


def open_pages(run):
    """[(doc, page)] of the pages worth a transcription that have no checked one."""
    pages = [(r["doc"], r["page"]) for r in wanted_pages(run)]
    return [(d, p) for d, p in pages if not os.path.isfile(picture(run, d, p, "v.md"))]


def book(folder, given=None):
    """book(...)(doc): the text of each page of a document, one document at a time in memory."""
    kept = {}

    def pages_of(doc):
        if doc not in kept:
            kept.clear()
            lib = pc.Library(index_for(folder, given, doc), from_index=True)
            kept[doc] = lib.pages(int(doc[1:]))
        return kept[doc]

    return pages_of


def missing_pictures(run, pages):
    """[(doc, page)] of the pages whose picture is not in the run folder."""
    return [(d, p) for d, p in pages if not os.path.isfile(picture(run, d, p, "jpg"))]


def missing_content(text):
    """The captions of a page whose table, figure or flowchart is not in its text: a table with
    next to nothing after its caption, and every figure, since its content is a picture."""
    caps, out = list(CAPTION.finditer(text)), []
    for n, m in enumerate(caps):
        end = caps[n + 1].start() if n + 1 < len(caps) else len(text)
        rest = text[m.end() : end]
        title = TITLE.match(rest)
        if IN_A_SENTENCE.match(m.group(2)) or (title and NOT_FOR_US.search(title.group())):
            continue
        if m.group(1).lower() not in ("table", "box") or len(rest.split()) < FEW:
            out.append(m.group(1).lower())
    return out


def list_captions(run, folder, pages_of):
    """Puts such pages of a batch on the list, unless somebody has looked at them before. Returns
    how many. `pages_of(doc)`: the text of each page of a document, from page 1."""
    path = os.path.join(run, "pics", "list.jsonl")
    meta, new = read_json(os.path.join(folder, "meta.json"), {"docs": {}, "units": {}}), []
    seen = looked_at(run)
    for doc, d in sorted(meta["docs"].items()):
        pages = pages_of(doc)
        for page in sorted(p for u in d["units"] for p in meta["units"][u]["pages"]):
            if (doc, page) in seen or not missing_content(pages[page - 1]):
                continue
            row = {"doc": doc, "tag": d["tag"], "page": page, "what": "table or figure"}
            new.append(dict(row, why="a caption without its content", worth=1, layer=False))
    if not new:
        return 0
    with locked(os.path.join(run, "pics", "lock")):  # another may have added pages meanwhile
        seen = looked_at(run)
        new = [r for r in new if (r["doc"], r["page"]) not in seen]
        rows = load(path) + new
        write_lines(path, [json.dumps(r, ensure_ascii=False) for r in rows])
    return len(new)


def looked_at(run):
    """{(doc, page)} of the pages on the list, and of those judged to need no transcription."""
    names = ("list.jsonl", "leftjudged.jsonl")
    return {(r["doc"], r["page"]) for n in names for r in load(os.path.join(run, "pics", n))}


def held_back(run, folder, meta, wanted=None):
    """{unit: [(doc, page, "no picture" or "not transcribed yet")]}: the parts that wait for their
    pages. The reader of a text needs its tables checked first; whoever reads a part of tables
    needs the pictures."""
    if wanted is None:
        wanted = {(r["doc"], r["page"]) for r in wanted_pages(run)}
    out = {}
    for unit, x in meta["units"].items() if wanted else ():
        pages = [(x["doc"], p) for p in x["pages"] if (x["doc"], p) in wanted]
        if not is_pictures(folder, meta):
            pages = [(d, p) for d, p in pages if not os.path.isfile(picture(run, d, p, "v.md"))]
        gone = set(missing_pictures(run, pages))
        if is_pictures(folder, meta):
            pages = sorted(gone)
        if pages:
            out[unit] = [
                (d, p, "no picture" if (d, p) in gone else "not transcribed yet") for d, p in pages
            ]
    return out


def transcribed(run, x):
    """The pages of a unit that have a checked transcription."""
    return [p for p in x["pages"] if os.path.isfile(picture(run, x["doc"], p, "v.md"))]


def words_transcribed(run, x):
    """How many words the checked transcriptions of a unit's pages hold."""
    n = 0
    for page in transcribed(run, x):
        with open(picture(run, x["doc"], page, "v.md"), encoding="utf-8") as fh:
            n += len(fh.read().split())
    return n


# ---------------------------------------------------------------- how a page was written


def cells_of(line):
    """{column heading: value} of a table's row, {} of any other line."""
    m = ROW.match(line)
    if not m:
        return {}
    cells = (c.partition(" = ") for c in m.group("cells").split("; "))
    return {k.strip().lower(): v for k, eq, v in cells if eq}


def tables_of(lines):
    """The numbers of the lines of each table or figure: a caption begins the next."""
    out = [[]]
    for n, line in enumerate(lines):
        if CAPTION.match(MARKUP.sub("", line)) and out[-1]:
            out.append([])
        out[-1].append(n)
    return out


def bare_rows(lines):
    """The numbers of rows without a contraindications column that other rows of their table, with
    the same columns otherwise, have."""
    out = []
    for table in tables_of(lines):
        rows = {n: cells_of(lines[n]) for n in table}
        have = {n for n, cells in rows.items() if any(WARNING.search(k) for k in cells)}
        columns = {k for n in have for k in rows[n] if not WARNING.search(k)}
        out += [n for n in rows if n not in have and columns & set(rows[n])]
    return out


def shared_and_rows(lines, table):
    """([number of a line that speaks of every row], [numbers of the rows and branches])."""
    shared = [n for n in table if SHARED_LINE.match(lines[n])]
    rows = []
    for n in table:
        plain = MARKUP.sub("", lines[n])
        other = n in shared or CAPTION.match(plain) or A_NOTE.match(plain)
        if ENTRY.search(lines[n]) and not other:
            rows.append(n)
    return shared, rows


def every_row(text):
    """The text with what a table prints once for all its rows on each of them, wherever in the
    table it stands, and a word where a row lacks the contraindications that its table has."""
    lines = text.split("\n")
    bare = set(bare_rows(lines))
    for table in tables_of(lines):
        shared, rows = shared_and_rows(lines, table)
        said = [SHARED_LINE.match(lines[n]).group("what").rstrip("*_") for n in shared]
        for n in table:
            if n in rows:
                lines[n] += "".join(" [every row: %s]" % s for s in said if s)
            if n in bare:
                lines[n] += " [contraindications not transcribed for this row: open the picture]"
    return "\n".join(lines)


def written_badly(text):
    """([what the transcriber must mend], [what to look at again])."""
    if not text.strip():
        return ["nothing is written"], []
    lines = text.split("\n")
    bad = [
        "line %d: other rows of this table give contraindications; write them, or `= none printed`"
        % (n + 1)
        for n in bare_rows(lines)
    ]
    for table in tables_of(lines):
        shared, rows = shared_and_rows(lines, table)
        for n in shared:
            if not SHARED_LINE.match(lines[n]).group("what"):
                bad.append("line %d: write what holds for every row on this same line" % (n + 1))
            elif not rows:
                bad.append("line %d: no row of its table is seen; begin each with `- `" % (n + 1))
            elif rows[0] < n < rows[-1]:
                bad.append(
                    "line %d: it stands between rows; put it under the title of its table, and give"
                    " each table its number (`Table 2b. ...`), or write it on the rows it holds for"
                    % (n + 1)
                )
    bad += ["line %d: say it in full" % n for n, x in enumerate(lines, 1) if AS_ABOVE.search(x)]
    look = [(n, units_check.reasons(x)) for n, x in enumerate(lines, 1)]
    return bad, ["line %d: %s" % (n, "; ".join(why)) for n, why in look if why]


# ---------------------------------------------------------------- the queue of pages


def next_pages(run, worker, now=None):
    """("W" or "V", [row]) for a worker, or ("WAIT" or "FINISHED", counts); with no worker, only
    the counts are made."""
    now = now or time.time()
    given_path = os.path.join(run, "pics", "assigned.json")
    given = read_json(given_path, {})
    n, free = collections.Counter(), {"W": [], "V": []}
    only = limited_pages(run)
    for r in wanted_pages(run):
        key = "%s/%s" % (r["doc"], r["page"])
        if only is not None and (r["doc"], r["page"]) not in only:
            continue
        if os.path.isfile(picture(run, r["doc"], r["page"], "v.md")):
            n["done"] += 1
            continue
        role = "V" if os.path.isfile(picture(run, r["doc"], r["page"], "w.md")) else "W"
        n["to check" if role == "V" else "to transcribe"] += 1
        held = given.get(role + " " + key)
        if held and now - held["t"] < STALE:
            n["handed out"] += 1
        elif not os.path.isfile(picture(run, r["doc"], r["page"], "jpg")):
            n["no picture"] += 1
        elif role == "W" or given.get("W " + key, {}).get("w") != worker:
            free[role].append(r)
    if worker is None:
        return "STATUS", dict(n)
    if os.path.exists(os.path.join(run, "STOP")):
        return "FINISHED", dict(n)
    role = "V" if len(free["V"]) >= HANDFUL - 2 or not free["W"] else "W"
    rows = free[role]
    if not rows:
        return ("WAIT" if n["to check"] or n["to transcribe"] else "FINISHED"), dict(n)
    pick = [r for r in rows if r["doc"] == rows[0]["doc"]][:HANDFUL]
    if len(pick) < 5:
        pick += [r for r in rows if r["doc"] != rows[0]["doc"]][: HANDFUL - len(pick)]
    for r in pick:
        given["%s %s/%s" % (role, r["doc"], r["page"])] = {"w": worker, "t": now}
    put_json(given_path, given)
    jobs = [{"batch": "pics", "name": "%s/%s" % (r["doc"], r["page"])} for r in pick]
    more = {"t": int(now), "w": worker, "role": role, "words": 1}
    add_lines(os.path.join(run, "handed.jsonl"), [dict(j, **more) for j in jobs])
    return role, pick


def limited_pages(run):
    """{(doc, page)} of the parts the queue is limited to, or None where there is no limit."""
    limit = limits(run)
    if limit is None:
        return None
    out = set()
    for name, units in limit.items():
        meta = read_json(os.path.join(run, name, "meta.json"), {"units": {}})
        for u in units:
            x = meta["units"].get(u, {"pages": []})
            out |= {(x["doc"], p) for p in x["pages"]}
    return out


# ---------------------------------------------------------------- a batch of transcriptions


def page_part(text, page):
    """The part of a unit's text that is one page's."""
    start = text.index("\n" + context.PAGE % page + "\n")
    end = text.find("\n---- PDF p. ", start + 5)
    return text[start : end if end > 0 else len(text)]


def in_picture_batches(run):
    """({(doc, page, "table" or "prose")} read in such units already, {doc: highest number})."""
    gone, last = set(), collections.Counter()
    for name in batches(run):
        folder = os.path.join(run, name)
        meta = read_json(os.path.join(folder, "meta.json"), {"units": {}})
        if not is_pictures(folder, meta):
            continue
        for unit, x in meta["units"].items():
            last[x["doc"]] = max(last[x["doc"]], int(unit.split("-")[1]))
            with open(os.path.join(folder, "in", unit + ".txt"), encoding="utf-8") as fh:
                text = fh.read()
            for p in x["pages"]:
                gone.add((x["doc"], p, "table"))
                if LOST_TEXT in page_part(text, p):
                    gone.add((x["doc"], p, "prose"))
    return gone, last


def picture_batch(run, name, bank, most=80, index=None):
    """Makes the batch `name`; its counts. `index`: where the running text is read from."""
    out = os.path.join(run, name)
    if os.path.exists(out):
        raise SystemExit("%s exists" % name)
    text = [b for b in batches(run) if not is_pictures(os.path.join(run, b))]
    done = [b for b in text if os.path.isfile(os.path.join(run, b, "DONE"))]
    metas = {b: read_json(os.path.join(run, b, "meta.json"), {}) for b in done}
    home = {d: b for b in done for d in metas[b]["docs"]}
    gone, last = in_picture_batches(run)
    tables, prose = collections.defaultdict(set), collections.defaultdict(set)
    for r in wanted_pages(run):
        if (r["doc"], r["page"], "table") not in gone:
            tables[r["doc"]].add(r["page"])
    for r in load(os.path.join(run, "prose", "list.jsonl")):
        if (r["doc"], r["page"], "prose") not in gone:
            prose[r["doc"]].add(r["page"])
    listed = sorted(d for d in set(tables) | set(prose) if d in home)
    ready = [
        d
        for d in listed
        if all(os.path.isfile(picture(run, d, p, "v.md")) for p in tables[d])
        and all(os.path.isfile(os.path.join(run, "prose", d, "p%d.md" % p)) for p in prose[d])
    ]
    finished = [row for b in done for row in standing(os.path.join(run, b))]
    by_page = collections.defaultdict(list)
    for doc, _, c in finished:
        by_page[(doc, context.page_of(c))].append(c)
    meta = {"rules": RULES, "pictures": True, "docs": {}, "units": {}}
    pages_of = book(out, index)
    texts = {}
    for d in ready:
        if len(texts) >= most:
            break
        pages = {}
        for p in sorted(tables[d] | prose[d]):
            parts = []
            if p in tables[d]:
                with open(picture(run, d, p, "v.md"), encoding="utf-8") as fh:
                    table = fh.read().strip()
                parts += [table] if NOTHING not in table[:200] else []
            if p in prose[d]:
                with open(os.path.join(run, "prose", d, "p%d.md" % p), encoding="utf-8") as fh:
                    parts.append(LOST_TEXT + "\n" + fh.read().strip())
            if parts:
                pages[p] = "\n\n".join(parts)
        if not pages:
            continue
        source = metas[home[d]]["docs"][d]
        first = max(FIRST, last[d] + 1)
        texts_of = pages_of(d)

        def cost(p, d=d, texts_of=texts_of):
            return 25 * len(by_page[(d, p)]) + pc.n_words(texts_of[p - 1])

        cuts = cut_pages(pages, cost)
        names = ["%s-%d" % (d, first + i) for i in range(len(cuts))]
        meta["docs"][d] = dict(source, units=names)
        head = head_of(os.path.join(run, home[d]), source["units"][0])
        said = running_text(run, d)
        said.update((p, said.get(p, "") + "\n" + t) for p, t in pages.items())
        with_tables = [said.get(p, "") for p in range(1, source["pages"] + 1)]
        whole = context.Document(d, source["tag"], with_tables, {}, [], [], room=rest_words(out))
        for unit, nums in zip(names, cuts):
            more = context.whole_document(whole, nums)
            title = "UNIT %s of %d | %s | TABLES AND FIGURES" % (unit, len(cuts), source["tag"])
            body = table_unit(run, d, title, head, nums, pages, by_page, texts_of, more)
            texts[unit] = body
            meta["units"][unit] = {
                "code": hashlib.sha256(body.encode("utf-8")).hexdigest()[:12],
                "doc": d,
                "pages": nums,
                "words": len(body.split()) - len(" ".join(more).split()),
                "context_words": len(" ".join(more).split()),
                "rows": 0,
            }
    counts = {
        "documents": len(meta["docs"]),
        "units": len(texts),
        "waiting": len(listed) - len(ready),
    }
    if not texts:
        return counts
    for folder in ("in", "out", "rev", "work", "chk"):
        os.makedirs(os.path.join(out, folder))
    shutil.copytree(os.path.join(run, done[0], "ref"), os.path.join(out, "ref"))
    for unit, body in texts.items():
        with open(os.path.join(out, "in", unit + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(body)
    held = pc.bank_claims(bank) + [c for _, _, c in finished]
    write_lines(
        os.path.join(out, "bank", "claims", "ALL", "all.jsonl"),
        [
            json.dumps(
                {k: v for k, v in c.items() if k not in ("gate", "about")}, ensure_ascii=False
            )
            for c in held
        ],
    )
    put_json(os.path.join(out, "meta.json"), meta)
    add_batch(run, name)
    return counts


def cut_pages(pages, extra, words=UNIT_WORDS):
    out, now, n = [], [], 0
    for p, text in pages.items():
        w = len(text.split()) + extra(p)
        if now and n + w > words:
            out.append(now)
            now, n = [], 0
        now.append(p)
        n += w
    return out + [now]


def head_of(folder, unit):
    """The list of sub-topics as the document's first unit of text has it."""
    with open(os.path.join(folder, "in", unit + ".txt"), encoding="utf-8") as fh:
        text = fh.read()
    start = text.index(context.SUBTOPICS)
    return text[start : text.index("\n" + context.HELD, start)].rstrip()


def table_unit(run, doc, title, head, nums, pages, by_page, running, more=()):
    """The text of a unit. `pages`: {page: its tables}, `running`: the text of each page of the
    document, from page 1, as the index has it, `more`: what the rest of the document says of
    these pages' subjects (`context.py`)."""
    lines = [title, "", head, ""]
    where = "$RUN/pics/" + doc  # not this machine's path: a run may be taken up on another
    lines.append(
        "This unit holds pages whose tables or figures were lost or scrambled at the first reading:"
        " checked transcriptions. The page itself: %s/p<N>.jpg (open it with Read whenever a row is"
        " unclear). Between them stands the running text of the same pages and of those before and"
        " after, as the index has it: it gives strength, caution and the second group; its own"
        " tables may be scrambled." % where
    )
    lines += ["", WRITTEN]
    old = [
        "- p. %d %s [%s] %s" % (p, c["id"], c["point"], c["statement"])
        for p in nums
        for c in by_page[(doc, p)]
    ]
    lines += (old or ["- none"]) + list(more)
    beside = {q for p in nums for q in (p - 1, p, p + 1) if 1 <= q <= len(running)}
    for p in sorted(beside | set(nums)):
        if p in nums:
            lines += ["", context.PAGE % p, units_check.marked(every_row(pages[p]))]
        if p in beside and running[p - 1].strip():
            lines += ["", BESIDE % p, units_check.marked(running[p - 1].strip())]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- what may be misread or forgotten


def plain_figures(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace("·", ".").replace(",", "")))


def odd_figures(run):
    """({(doc, page): [figure]}, pages compared): figures of two digits or more in a checked
    transcription that the page's own text does not hold."""
    layer = {(r["doc"], r["page"]) for r in wanted_pages(run) if r.get("layer")}
    out, n = {}, 0
    for doc, page in sorted(layer):
        paths = [picture(run, doc, page, "v.md"), picture(run, doc, page, "txt")]
        if not all(os.path.isfile(p) for p in paths):
            continue
        texts = []
        for path in paths:
            with open(path, encoding="utf-8") as fh:
                texts.append(fh.read())
        n += 1
        held = plain_figures(texts[1]) | set(re.sub(r"\D+", " ", texts[1]).split())
        odd = sorted(x for x in plain_figures(texts[0]) - held if len(x) > 1)
        if odd:
            out[(doc, page)] = odd
    return out, n


NAMED = re.compile(
    r"\bD(\d{3,})\b(?:-\d+)?|\b(?:pp?\.?|pages?)\s*(\d[\d\s,/–-]*(?:(?:and|to)\s+\d+)?)"
)


def named_pages(text, known=None):
    """{(doc, page)} that lines such as "D012-03 pp. 4-6, 9: the table is scrambled" name, or
    lines with a guideline's tag in place of its number (`known`: `documents`). A page beyond the
    end of its document is none."""
    out, known = set(), known or {}
    tags = sorted(((tag, d) for d, (tag, _) in known.items()), key=lambda x: -len(x[0]))
    for line in text.splitlines():
        for tag, d in tags:
            line = line.replace(tag, d)
        doc = None
        for m in NAMED.finditer(line):
            if m.group(1):
                doc = "D" + m.group(1)
            elif doc:
                for a, b in re.findall(r"(\d+)(?:\s*(?:[-–]|to)\s*(\d+))?", m.group(2)):
                    first, last = int(a), int(b or a)
                    if not first <= last <= first + 60:
                        last = first
                    out |= {(doc, p) for p in range(first, last + 1)}
    return {(d, p) for d, p in out if d not in known or p <= known[d][1]}


def documents(run):
    """{document: (its tag, its number of pages)} of the run's batches."""
    out = {}
    for name in batches(run):
        meta = read_json(os.path.join(run, name, "meta.json"), {"docs": {}})
        out.update({d: (x["tag"], x["pages"]) for d, x in meta["docs"].items()})
    return out


def left_pages(run):
    """[(doc, page)] that readers named and nobody has judged."""
    path = os.path.join(run, "LEFTOUT.md")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        named = named_pages(fh.read(), documents(run))
    judged = {(r["doc"], r["page"]) for r in wanted_pages(run)}
    judged |= {(r["doc"], r["page"]) for r in load(os.path.join(run, "pics", "leftjudged.jsonl"))}
    return sorted(named - judged)


# ---------------------------------------------------------------- commands


def _next_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("worker", nargs="?")
    p.add_argument("--status", action="store_true")


def _next(a):
    if not a.status and not a.worker:
        raise SystemExit("name the worker, or --status")
    with locked(os.path.join(a.folder, "pics", "lock")):
        role, got = next_pages(a.folder, None if a.status else a.worker)
    if role == "STATUS":
        gone = ["%s p. %d" % x for x in missing_pictures(a.folder, open_pages(a.folder))]
        print(json.dumps(dict(got, **({"pages without a picture": gone} if gone else {}))))
    elif role in ("WAIT", "FINISHED"):
        print(role)
    else:
        print("ROLE: %s" % ("transcriber" if role == "W" else "verifier"))
        for r in got:
            path = os.path.abspath(picture(a.folder, r["doc"], r["page"], "jpg"))
            more = " | the PDF's own text: same name .txt" if r.get("layer") else ""
            what = [r.get("tag") or r["doc"], "page %d" % r["page"], r.get("what"), r.get("why")]
            print(" | ".join(str(x) for x in what + [path] if x) + more)
        names = " ".join("%s/%d" % (r["doc"], r["page"]) for r in got)
        tool = "python3 " + os.path.join(ROOT, "whole_claims.py")
        print(
            "CHECK at the end: %s pictures-check %s %s" % (tool, os.path.abspath(a.folder), names)
        )
    return 0


def _check_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("pages", nargs="+", help="as D012/7")


def _check(a):
    failing = 0
    for name in a.pages:
        doc, _, page = name.partition("/")
        paths = [picture(a.folder, doc, int(page), end) for end in ("v.md", "w.md")]
        path = next((p for p in paths if os.path.isfile(p)), None)
        if not path:
            bad, look = ["not written yet"], []
        else:
            with open(path, encoding="utf-8") as fh:
                bad, look = written_badly(fh.read())
        for b in bad:
            print("%s FAIL: %s" % (name, b))
        for x in look:
            print("%s LOOK AGAIN: %s (leave it when it is printed so)" % (name, x))
        failing += len(bad)
    print("%d failing" % failing)
    return 1 if failing else 0


def _captions_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--from-index")


def _captions(a):
    n = {}
    for name in a.batches:
        folder = os.path.join(a.folder, name)
        n[name] = list_captions(run_of(folder), folder, book(folder, a.from_index))
    print(json.dumps({"put on the list": n}))
    return 0


def _units_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("name", help="the new batch, by habit pic01, pic02 ...")
    p.add_argument("--bank")
    p.add_argument("--from-index")
    p.add_argument("--max", type=int, default=80, help="units at most")


def _units(a):
    bank = bank_for(os.path.join(a.folder, a.name), a.bank)
    print(json.dumps(picture_batch(a.folder, a.name, bank, a.max, a.from_index)))
    return 0


def _figures(a):
    odd, n = odd_figures(a.folder)
    for (doc, page), figures in odd.items():
        print("%s p. %d: %s" % (doc, page, ", ".join(figures[:15])))
    print(json.dumps({"compared": n, "with figures not in the page's text": len(odd)}))
    return 0


def _left(a):
    pages = left_pages(a.folder)
    for doc, page in pages:
        print("%s p. %d" % (doc, page))
    print(json.dumps({"not judged": len(pages)}))
    return 0


def _run_only(p):
    p.add_argument("folder", help="the run folder")


COMMANDS = {
    "pictures-captions": (_captions_args, _captions, "pages with a caption and not its content"),
    "pictures-next": (_next_args, _next, "pages for a transcriber or a verifier"),
    "pictures-check": (_check_args, _check, "how a transcription is written, and what is odd"),
    "pictures-units": (_units_args, _units, "a batch of checked transcriptions"),
    "pictures-figures": (
        _run_only,
        _figures,
        "figures a transcription has and the page's text not",
    ),
    "pictures-left": (_run_only, _left, "pages readers named that nobody has judged"),
}
