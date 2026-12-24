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

`pictures-next RUN WORKER` hands out up to eight pages to transcribe or to check (never both of one
page to one worker), `pictures-next RUN --status` counts them. `pictures-units RUN NAME` makes a
batch of the documents whose every listed page is checked and whose text batch is finished, with a
copy of the bank and of all finished claims in its `bank/`, and puts it in BATCHES.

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

from . import context
from .base import RULES, load, pc, read_json
from .doctext import running_text
from .layout import add_batch, bank_for, batches, is_pictures, locked, put_json, write_lines
from .state import standing

UNIT_WORDS = 5000  # words of a unit of transcriptions at most; a claim to be checked counts 25
FIRST = 61  # the number of a document's first such unit: never one of its text's
STALE = 40 * 60  # seconds after which pages handed out are handed out again
HANDFUL = 8
WRITTEN = "ALREADY WRITTEN FROM THESE PAGES (do not write again; first check each against the"
WRITTEN += " transcription)"
LOST_TEXT = "[running text lost from the first reading]"
NOTHING = "NOTHING CLINICAL"


def wanted_pages(run):
    """[row] of the pages worth a transcription, each once."""
    out = {}
    for r in load(os.path.join(run, "pics", "list.jsonl")):
        if r["worth"] == 1:
            out.setdefault((r["doc"], r["page"]), r)
    return list(out.values())


def picture(run, doc, page, end):
    return os.path.join(run, "pics", doc, "p%d.%s" % (page, end))


def missing_pictures(run, pages):
    """[(doc, page)] of the pages whose picture is not in the run folder."""
    return [(d, p) for d, p in pages if not os.path.isfile(picture(run, d, p, "jpg"))]


# ---------------------------------------------------------------- the queue of pages


def next_pages(run, worker, now=None):
    """("W" or "V", [row]) for a worker, or ("WAIT" or "FINISHED", counts); with no worker, only
    the counts are made."""
    now = now or time.time()
    given_path = os.path.join(run, "pics", "assigned.json")
    given = read_json(given_path, {})
    n, free = collections.Counter(), {"W": [], "V": []}
    for r in wanted_pages(run):
        key = "%s/%s" % (r["doc"], r["page"])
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
    return role, pick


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


def picture_batch(run, name, bank, most=80):
    """Makes the batch `name`; its counts."""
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
        cuts = cut_pages(pages, lambda p, d=d: 25 * len(by_page[(d, p)]))
        names = ["%s-%d" % (d, first + i) for i in range(len(cuts))]
        meta["docs"][d] = dict(source, units=names)
        head = head_of(os.path.join(run, home[d]), source["units"][0])
        text = running_text(run, d)
        text.update((p, text.get(p, "") + "\n" + t) for p, t in pages.items())
        texts_of = [text.get(p, "") for p in range(1, source["pages"] + 1)]
        whole = context.Document(d, source["tag"], texts_of, {}, [], [])
        for unit, nums in zip(names, cuts):
            more = context.whole_document(whole, nums)
            args = (run, d, source["tag"], unit, len(cuts), head, nums, pages, by_page, more)
            body = table_unit(*args)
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


def table_unit(run, doc, tag, unit, of, head, nums, pages, by_page, more=()):
    """`more`: what the rest of the document says of these pages' subjects (`context.py`)."""
    lines = ["UNIT %s of %d | %s | TABLES AND FIGURES" % (unit, of, tag), "", head, ""]
    where = os.path.join(os.path.abspath(run), "pics", doc)
    lines.append(
        "This unit holds pages whose tables or figures were lost or scrambled at the first reading:"
        " checked transcriptions, not running text. The page itself: %s/p<N>.jpg (open it with Read"
        " whenever a row is unclear)." % where
    )
    lines += ["", WRITTEN]
    old = [
        "- p. %d %s [%s] %s" % (p, c["id"], c["point"], c["statement"])
        for p in nums
        for c in by_page[(doc, p)]
    ]
    lines += (old or ["- none"]) + list(more)
    for p in nums:
        lines += ["", context.PAGE % p, pages[p]]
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
        print(json.dumps(got))
    elif role in ("WAIT", "FINISHED"):
        print(role)
    else:
        print("ROLE: %s" % ("transcriber" if role == "W" else "verifier"))
        for r in got:
            path = os.path.abspath(picture(a.folder, r["doc"], r["page"], "jpg"))
            more = " | the PDF's own text: same name .txt" if r.get("layer") else ""
            what = [r.get("tag") or r["doc"], "page %d" % r["page"], r.get("what"), r.get("why")]
            print(" | ".join(str(x) for x in what + [path] if x) + more)
    return 0


def _units_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("name", help="the new batch, by habit pic01, pic02 ...")
    p.add_argument("--bank")
    p.add_argument("--max", type=int, default=80, help="units at most")


def _units(a):
    bank = bank_for(os.path.join(a.folder, a.name), a.bank)
    print(json.dumps(picture_batch(a.folder, a.name, bank, a.max)))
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
    "pictures-next": (_next_args, _next, "pages for a transcriber or a verifier"),
    "pictures-units": (_units_args, _units, "a batch of checked transcriptions"),
    "pictures-figures": (
        _run_only,
        _figures,
        "figures a transcription has and the page's text not",
    ),
    "pictures-left": (_run_only, _left, "pages readers named that nobody has judged"),
}
