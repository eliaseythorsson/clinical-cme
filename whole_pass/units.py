# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A document cut into units, the parts that are read one at a time.

`units` writes `in/<unit>.txt` (what `context.py` puts round the pages, the pages, the
recommendation rows read from them), `ref/outline.txt` (every sub-topic), `ref/points.txt` (every
decision point) and `meta.json`. `skip.json` holds {tag: {"why"}} for a document left out and
{tag: {"why", "pages": [[first, last]]}} for chapters left out. `notices.jsonl` of the run
({"doc", "page", "text"}: a correction printed elsewhere in the document, a sign that may be lost)
puts its lines at the end of the unit that holds the page; without `"page"`, at the end of every
unit of the document. Units may be cut again: one nobody has read takes its new text, one already
read whose text would change stops the command, and nothing is then written.

`unread` names the library's documents that no live claim of the bank comes from."""

import collections
import hashlib
import json
import os
import re

from passage_common import named_sources

from . import context
from .base import RULES, WORDS, ei, load, pc, read_json, rpath, save, write_json
from .doctext import only_references
from .layout import bank_for, batches, blueprint_for, index_for, rest_words, run_of
from .state import standing


def cut(pages, words=WORDS):
    """[[page numbers]] of a document's pages (from 1) in units of at most `words` words; a page
    with no text is left out; a page alone over the limit is a unit of its own."""
    out, now, n = [], [], 0
    for i, text in enumerate(pages, 1):
        w = pc.n_words(text)
        if not w:
            continue
        if now and n + w > words:
            out.append(now)
            now, n = [], 0
        now.append(i)
        n += w
    if now:
        # a short tail joins the unit before it
        if out and n < words * 0.2:
            out[-1] += now
        else:
            out.append(now)
    return out


def doc_rows(db_path, doc, every=False):
    """{page: ["number | strength | level | the recommendation"]} of a document; with `every`,
    each wording of a row on a line of its own (for the copy test)."""
    import sqlite3

    out = collections.defaultdict(list)
    db = sqlite3.connect(db_path)
    try:
        for page, number, strength, level, context, text, full in db.execute(
            "select page, number, strength, level, context, text, expanded from rows where doc=?"
            " order by page, rowid",
            (doc,),
        ):
            if every:
                out[page] += [x for x in (text, full, context) if x]
                continue
            bits = [number, strength, level and "level " + level, context]
            head = " | ".join(str(b) for b in bits if b)
            out[page].append(("[%s] " % head if head else "") + (full or text or ""))
    finally:
        db.close()
    return out


def subtopics(blueprint=None):
    """{sub-topic: (label, [decision])} of the blueprint, retired ones left out."""
    with open(ei().blueprint_path(blueprint), encoding="utf-8") as fh:
        data = json.load(fh)
    out = {}

    def walk(o):
        for k, v in o.items():
            if isinstance(v, dict):
                if isinstance(v.get("label"), str) and re.fullmatch(r"[A-Z]+-\d+[a-z]*", k):
                    kids = [x for x in v if re.fullmatch(r"[A-Z]+-\d+[a-z]+", x)]
                    if not kids and not v.get("retired"):
                        out[k] = (v["label"], [str(p) for p in v.get("points") or []])
                walk(v)

    walk(data)
    return out


def page_url(doc, page):
    """The address a claim from `page` cites: a file that holds several papers (`parts`, a list
    of {"from_page", "url"}) has one for each."""
    url = doc["url"]
    for part in sorted(doc.get("parts") or [], key=lambda p: p["from_page"]):
        if part["from_page"] <= page:
            url = part["url"]
    return url


def write_references(folder, subs):
    """`ref/outline.txt` and `ref/points.txt`: what a claim can be filed under."""
    os.makedirs(os.path.join(folder, "ref"), exist_ok=True)
    with open(os.path.join(folder, "ref", "outline.txt"), "w", encoding="utf-8") as fh:
        for s, (label, points) in sorted(subs.items()):
            fh.write("%s %s (%d points)\n" % (s, label, len(points)))
    with open(os.path.join(folder, "ref", "points.txt"), "w", encoding="utf-8") as fh:
        for s, (_, points) in sorted(subs.items()):
            for i, p in enumerate(points, 1):
                fh.write("%s#%d %s\n" % (s, i, pc.decision_text(p)))


def linked_subtopics(subs):
    """{tag key: {sub-topics with a decision point that names it}}."""
    linked = collections.defaultdict(set)
    for s, (_, points) in subs.items():
        for p in points:
            for t in named_sources(p):
                linked[ei().tag_key(t)].add(s)
    return linked


def of_the_run(folder, keys):
    """The claims of a document (its tag's keys) that the run's other batches have finished."""
    run, out = run_of(folder), []
    for name in batches(run):
        other = os.path.join(run, name)
        if os.path.abspath(other) == os.path.abspath(folder):
            continue
        docs = read_json(os.path.join(other, "meta.json"), {"docs": {}})["docs"]
        mine = {d for d, x in docs.items() if ei().tag_key(x["tag"]) in keys}
        out += [c for _, _, c in standing(other, mine)] if mine else []
    return out


def own_code(doc, nums):
    """A code of what a unit is read for: its pages, their rows, the notices on them."""
    lines = [str(nums)] + context.own_pages(doc, nums) + context.notices(doc, nums)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:12]


def make_units(
    lib, folder, bank, sources, skip=(), tags=(), words=WORDS, blueprint=None, notices=()
):
    subs = subtopics(blueprint)
    os.makedirs(os.path.join(folder, "in"), exist_ok=True)
    write_references(folder, subs)
    linked = linked_subtopics(subs)
    held = collections.defaultdict(list)
    for c in bank:
        if c.get("standing") not in ("withdrawn", "lapsed"):
            held[ei().tag_key((c.get("source") or {}).get("title"))].append(c)
    meta = read_json(os.path.join(folder, "meta.json"), {"rules": RULES, "docs": {}, "units": {}})
    wanted = {ei().tag_key(t) for t in tags}
    refused, changed, texts = [], [], {}

    def was_read(unit):
        return os.path.isfile(rpath(folder, 1, unit))

    if not any(was_read(u) for u in meta["units"]):
        meta["rules"] = RULES  # an older batch that nobody has begun, cut again

    for doc, d in sorted(lib.docs.items()):
        tag = d["tag"]
        key = ei().tag_key(tag)
        if (wanted and key not in wanted) or (tag in skip and not skip[tag].get("pages")):
            continue
        src = sources.get(tag) or {}
        urls = [src.get("url")] + [p["url"] for p in src.get("parts") or []]
        if not all(pc.url_ok(u) for u in urls):
            refused.append(tag)
            continue
        source = {k: src.get(k) for k in ("title", "body", "year")}
        keys = {key, ei().tag_key(source["title"])}
        name = "D%03d" % doc
        claims = {c["id"]: c for k in sorted(keys) for c in held.get(k, [])}
        claims.update((c["id"], c) for c in of_the_run(folder, keys) if c["id"] not in claims)
        near = sorted(set().union(*(linked[k] for k in keys)))
        whole = context.Document(
            name,
            tag,
            lib.pages(doc),
            doc_rows(lib.db_path, doc),
            list(claims.values()),
            [(s,) + subs[s] for s in near],
            [n for n in notices if n["doc"] == name],
            rest_words(folder),
        )
        out = set()
        for first, last in (skip.get(tag) or {}).get("pages") or []:
            out |= set(range(first, last + 1))
        parts = cut(["" if i in out else p for i, p in enumerate(whole.pages, 1)], words)
        names = ["%s-%02d" % (name, i) for i in range(1, len(parts) + 1)]
        # units of an earlier cutting that this one no longer has
        gone = [u for u, x in meta["units"].items() if x["doc"] == name and u not in names]
        changed += [u for u in gone if was_read(u)]
        for u in gone:
            del meta["units"][u]
        meta["docs"][name] = {
            "tag": tag,
            "source": source,
            "url": src["url"],
            "parts": src.get("parts") or [],
            "pages": len(whole.pages),
            "points": sum(len(points) for _, _, points in whole.near),
            "bank": len(whole.held),
            "units": names,
        }
        save(
            os.path.join(folder, "ref", "held", name + ".jsonl"),
            [{k: c.get(k) for k in ("id", "point", "locator", "statement")} for c in whole.held],
        )
        for unit, nums in zip(names, parts):
            body, more = context.unit_text(whole, unit, len(parts), nums)
            code = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
            own, was = own_code(whole, nums), meta["units"].get(unit) or {}
            if was.get("code") and was["code"] != code and was_read(unit):
                if was.get("own") != own:
                    changed.append(unit)
                continue
            texts[unit] = body
            meta["units"][unit] = {
                "code": code,
                "doc": name,
                "pages": nums,
                "words": sum(pc.n_words(whole.pages[p - 1]) for p in nums),
                "rows": sum(len(whole.rows.get(p, ())) for p in nums),
                "context_words": more,
                "own": own,
                "repeats": {str(p): o for p, o in whole.repeated().items() if p in nums},
            }
            if only_references([whole.pages[p - 1] for p in nums]):
                meta["units"][unit]["references"] = True
    if changed:
        raise SystemExit(
            "already read, and its text is now another: %s. Use a new folder." % ", ".join(changed)
        )
    for unit, body in texts.items():
        with open(os.path.join(folder, "in", unit + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(body)
    write_json(os.path.join(folder, "meta.json"), meta)
    return meta, refused


def unread(lib, bank, sources):
    """The library's documents that no live claim of the bank comes from."""
    held = {
        ei().tag_key((c.get("source") or {}).get("title"))
        for c in bank
        if c.get("standing") not in ("withdrawn", "lapsed")
    }
    out = []
    for d in lib.docs.values():
        names = {d["tag"], (sources.get(d["tag"]) or {}).get("title") or d["tag"]}
        if not held & {ei().tag_key(t) for t in names}:
            out.append(d["tag"])
    return sorted(out)


# ---------------------------------------------------------------- commands


def _units_args(p):
    p.add_argument("folder")
    p.add_argument("--from-index")
    p.add_argument("--blueprint")
    p.add_argument("--bank")
    p.add_argument("--sources", required=True)
    p.add_argument("--skip")
    p.add_argument("--notices", help="default: notices.jsonl of the run folder")
    p.add_argument("--words", type=int, default=WORDS)
    p.add_argument("--docs", nargs="*", default=[])


def _units(a):
    meta, refused = make_units(
        pc.Library(index_for(a.folder, a.from_index), from_index=True),
        a.folder,
        pc.bank_claims(bank_for(a.folder, a.bank)),
        read_json(a.sources, {}),
        read_json(a.skip, {}) if a.skip else {},
        a.docs,
        a.words,
        blueprint_for(a.folder, a.blueprint),
        load(a.notices or os.path.join(run_of(a.folder), "notices.jsonl")),
    )
    print(
        json.dumps(
            {
                "documents": len(meta["docs"]),
                "units": len(meta["units"]),
                "words": sum(u["words"] for u in meta["units"].values()),
                "no_address": refused,
            },
            ensure_ascii=False,
        )
    )
    return 0


def _unread_args(p):
    p.add_argument("folder")
    p.add_argument("--from-index")
    p.add_argument("--blueprint")
    p.add_argument("--bank")
    p.add_argument("--sources")


def _unread(a):
    found = unread(
        pc.Library(index_for(a.folder, a.from_index), from_index=True),
        pc.bank_claims(bank_for(a.folder, a.bank)),
        read_json(a.sources, {}) if a.sources else {},
    )
    print(json.dumps({"count": len(found), "documents": found}, ensure_ascii=False, indent=1))
    return 0


COMMANDS = {
    "units": (_units_args, _units, "cut documents into units"),
    "unread": (_unread_args, _unread, "the documents no live claim of the bank comes from"),
}
