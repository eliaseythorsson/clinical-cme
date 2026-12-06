# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Podcast shows and their feeds (issue #211): the feeds a round's checker reads, and the
matcher it runs on a feed it fetched."""

import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from xml.parsers import expat

from .constants import (
    LISTEN_FEEDS_MAX,
    LISTEN_FEEDS_MINE,
    LISTEN_FEEDS_PER_TOPIC,
    LISTEN_MINUTES,
)
from .usage import listening_on, podcast_sources
from .utilities import canon_domain, die, domain_of, load_json, save_json

# ---------------------------------------------------------------- podcast shows and feeds (issue #211)
#
# Two layers of shows: the learner's own ("my shows", `profile.podcast_sources.trusted`, with a
# feed from `podcast_sources.feeds` or, for a show also on the shipped list, the list's), read
# first; then the shipped list (templates/podcast_shows.json), the shows of each topic's area. The
# engine writes the feeds of a round into `feeds.json` beside `plan.json`, one list per kit; the
# checker reads each feed once and matches every topic's names in it (references/evidence_check.md
# §6). Nothing is fetched here: the engine never goes to the network.

SHOWS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    os.pardir,
    os.pardir,
    "templates",
    "podcast_shows.json",
)
FEEDS_FILE = "feeds.json"
FEED_MAX_BYTES = 30 * 1024 * 1024


def shipped_shows():
    """The shipped list as {"areas", "general_area", "shows"}."""
    return load_json(SHOWS_PATH)


def _key(name):
    return " ".join(str(name).split()).casefold()


def shipped_show(name, shows):
    """The shipped show the learner's name stands for: the same name, or the one show whose name
    begins with it as a whole word ("Core IM" for "Core IM | Internal Medicine Podcast"); None
    when there is none or more than one."""
    k = _key(name)
    same = [s for s in shows if _key(s["name"]) == k]
    if same:
        return same[0]
    starts = [
        s
        for s in shows
        if _key(s["name"]).startswith(k) and not _key(s["name"])[len(k) : len(k) + 1].isalnum()
    ]
    return starts[0] if len(starts) == 1 else None


def readable(show):
    return bool(show.get("feed")) and show.get("feed_checked", True) is not False


def _area_words(data):
    return {
        a: re.compile(r"(?<![^\W_])(?:%s)" % "|".join(re.escape(w.casefold()) for w in words))
        for a, words in data["areas"].items()
    }


def topic_areas(st, item, data):
    """The shipped list's areas of a planned item, most specific first: those whose words begin a
    word of its sub-topic's or topic's label (febrile neutropenia, invasive fungal infection: ID,
    whatever the domain), then of its blueprint domain's name; none: the general area."""
    code = canon_domain(st, item.get("domain") or domain_of(item.get("topic") or ""))
    dom = (st.get("blueprint") or {}).get(code) or {}
    texts = [
        ((item.get("subtopic") or {}).get("label") or "")
        + " "
        + ((dom.get("topics") or {}).get(item.get("topic")) or ""),
        dom.get("name") or code or "",
    ]
    words = _area_words(data)
    found = []
    for text in texts:
        found += [a for a, w in words.items() if a not in found and w.search(text.casefold())]
    return found or [data["general_area"]]


def topic_pool(st, item, data, avoid):
    """The shipped shows a topic's feeds come from, in reading order: its areas' shows taking
    turns (each area in the list's order), then the general area's; readable and not avoided."""
    shows = [s for s in data["shows"] if readable(s) and _key(s["name"]) not in avoid]
    lanes = [[s for s in shows if s["area"] == a] for a in topic_areas(st, item, data)]
    pool = []
    for rank in range(max([len(x) for x in lanes] or [0])):
        pool += [lane[rank] for lane in lanes if rank < len(lane)]
    pool += [s for s in shows if s["area"] == data["general_area"] and s not in pool]
    return pool[:LISTEN_FEEDS_PER_TOPIC]


def podcast_feeds(st, plan):
    """The feeds each kit's checker reads: {"questions": [...], "case": [...], "no_feed": [...]},
    each feed {"show", "feed", "mine"} (+ "area" for a shipped show). The learner's shows with a
    feed come first (up to LISTEN_FEEDS_MINE), then the shipped shows of each topic of the kit
    (`topic_pool`, up to LISTEN_FEEDS_PER_TOPIC a topic), the topics taking turns so that each
    gets its first shows before any gets its later ones; LISTEN_FEEDS_MAX in all. `no_feed`: the
    learner's trusted shows without a known feed (searched by their Spotify page, as before).
    None with listening off."""
    if not listening_on(st):
        return None
    data = shipped_shows()
    shows = data["shows"]
    src = podcast_sources(st["profile"].get("podcast_sources"), "profile.podcast_sources")
    avoided = [s for s in (shipped_show(n, shows) for n in src["avoid"]) if s]
    avoid = {_key(n) for n in src["avoid"]} | {_key(s["name"]) for s in avoided}
    mine, no_feed = [], []
    for name in src["trusted"]:
        feed = (src.get("feeds") or {}).get(name)
        if not feed:
            hit = shipped_show(name, shows)
            feed = hit["feed"] if hit and readable(hit) else None
        if feed and len(mine) < LISTEN_FEEDS_MINE:
            mine.append({"show": name, "feed": feed, "mine": True})
        elif not feed:
            no_feed.append(name)
    out = {}
    for part in ("questions", "case"):
        feeds = list(mine)
        seen = {f["feed"] for f in feeds}
        items = [
            it for it in plan.get("items") or [] if (it.get("slot") == "case") == (part == "case")
        ]
        pools = [topic_pool(st, it, data, avoid) for it in items]
        for rank in range(LISTEN_FEEDS_PER_TOPIC):
            for pool in pools:
                if rank < len(pool) and len(feeds) < LISTEN_FEEDS_MAX:
                    s = pool[rank]
                    if s["feed"] not in seen:
                        seen.add(s["feed"])
                        feeds.append(
                            {"show": s["name"], "feed": s["feed"], "mine": False, "area": s["area"]}
                        )
        out[part] = feeds if items else []
    out["no_feed"] = no_feed
    return out


def write_feeds(st, plan, folder):
    """Write `feeds.json` beside the plan (listening on), or take away one left from before."""
    path = os.path.join(folder, FEEDS_FILE)
    feeds = podcast_feeds(st, plan)
    if feeds is None:
        if os.path.isfile(path):
            os.remove(path)
        return None
    save_json(feeds, path)
    return path


# ---------------------------------------------------------------- the feed matcher


def _local(tag):
    return tag.rsplit("}", 1)[-1].casefold() if isinstance(tag, str) else ""


def _text(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def _plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def duration_minutes(value):
    """Minutes of an `itunes:duration` (seconds, MM:SS or HH:MM:SS), rounded; None if unreadable."""
    v = (value or "").strip()
    if not v:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", v):
        secs = float(v)
    elif re.fullmatch(r"\d+(:\d{1,2}){1,2}", v):
        secs = 0
        for part in v.split(":"):
            secs = secs * 60 + int(part)
    else:
        return None
    return int(round(secs / 60.0))


class _Entities(Exception):
    pass


def _refuse(*_args):
    raise _Entities()


def _declares_entities(data):
    """Whether the XML declares an entity, in whatever encoding it is written (a UTF-16 feed hides
    `<!ENTITY` from a byte search): expat reads the declarations and stops at the first one, before
    any is expanded."""
    p = expat.ParserCreate()
    p.EntityDeclHandler = _refuse
    p.UnparsedEntityDeclHandler = _refuse
    try:
        p.Parse(data, True)
    except _Entities:
        return True
    except expat.ExpatError:
        return False  # not well formed: ElementTree says so next
    return False


def feed_entries(data):
    """The episodes of an RSS (or Atom) feed: [{"title", "description", "minutes", "date",
    "link"}]. Refuses a feed that declares entities (stdlib XML is not read with them)."""
    if len(data) > FEED_MAX_BYTES:
        die("the feed is larger than %d MB: not read" % (FEED_MAX_BYTES // (1024 * 1024)))
    if re.search(rb"<!ENTITY", data, re.I) or _declares_entities(data):
        die("the feed declares XML entities: not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        die("not a readable feed (XML): %s" % e)
    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        f = {"title": "", "description": "", "minutes": None, "date": "", "link": ""}
        desc = []
        for c in el:
            name = _local(c.tag)
            if name == "title":
                f["title"] = _plain(_text(c))
            elif name in ("description", "summary", "encoded", "content", "subtitle"):
                desc.append(_plain(_text(c)))
            elif name == "duration":
                f["minutes"] = duration_minutes(_text(c))
            elif name in ("pubdate", "published") or (name == "updated" and not f["date"]):
                f["date"] = _text(c)
            elif name == "link" and not f["link"]:
                f["link"] = c.get("href") or _text(c)
        f["description"] = " ".join(d for d in desc if d)
        out.append(f)
    return out


def split_names(names):
    return [n for n in (" ".join(x.split()) for x in re.split(r"[;\n]", names or "")) if n]


def match_feed(data, names):
    """The episodes of a feed whose title or description carries one of `names` (case-blind, at
    the start of a word, so a plural or a longer form counts), 5 to 120 minutes long (an episode
    whose length the feed does not give is kept with minutes null: its Spotify page says)."""
    terms = split_names(names)
    if not terms:
        die("--names: give the names to search by, separated by ';'")
    pats = [(t, re.compile(r"(?<![^\W_])" + re.escape(t.casefold()))) for t in terms]
    entries = feed_entries(data)
    matched, out_of_range = [], 0
    for e in entries:
        hits = [t for t, p in pats if p.search(e["title"].casefold())]
        where = "title"
        if not hits:
            hits = [t for t, p in pats if p.search(e["description"].casefold())]
            where = "description"
        if not hits:
            continue
        m = e["minutes"]
        if m is not None and not LISTEN_MINUTES[0] <= m <= LISTEN_MINUTES[1]:
            out_of_range += 1
            continue
        matched.append(
            {
                "title": e["title"],
                "minutes": m,
                "date": e["date"],
                "link": e["link"],
                "names": hits,
                "in": where,
            }
        )
    return {"entries": len(entries), "matched": matched, "out_of_range": out_of_range}


def cmd_feed_match(args):
    """Match a fetched feed against a topic's names: the episodes to look up on Spotify."""
    if args.file:
        try:
            with open(args.file, "rb") as fh:
                data = fh.read(FEED_MAX_BYTES + 1)
        except OSError as e:
            die("cannot read %s: %s" % (args.file, e))
    else:
        stream = getattr(sys.stdin, "buffer", None)
        data = stream.read(FEED_MAX_BYTES + 1) if stream else sys.stdin.read().encode("utf-8")
    res = match_feed(data, args.names)
    print(json.dumps(dict({"ok": True}, **res), ensure_ascii=False))
