# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The episode index (issue #238): every episode of the listed podcast shows in one compressed
file, built outside a round so that a round only matches keywords against it.

`maintain.py episode-index --out FILE` reads each show's feed (templates/podcast_shows.json, plus
any `--extra` list of the same shape), asks Apple's directory for the show's id and its episodes'
own pages, and writes FILE. Nothing here ships: the weekly job (.github/workflows/
episode-index.yml) runs it and publishes the file on the `episode-index` branch.

The file is gzip-compressed JSON lines. Line 1, the header:

    {"v": 1, "kind": "episode_index", "built": "YYYY-MM-DD", "description_max": null | N,
     "fields": [...], "shows": [{"name", "area", "feed", "apple", "episodes", "apple_links"}]}

then one line per episode, a list in the order of `fields`:

    [show, date, minutes, title, guid, link, apple, description]

`show` is the position in the header's `shows`; `date` YYYY-MM-DD or ""; `minutes` a number or
null; `guid` the feed item's identifier (with the show's Apple id it makes the any-app link);
`link` the episode's own page; `apple` the episode's Apple Podcasts page or null; `description`
plain text. Episodes are ordered by show, then newest first, so the same feeds give the same file.

Python 3.8+, standard library only. Apple's two endpoints are public and keyless; they are asked
slowly (`--apple-pause` seconds apart) because the directory refuses bursts.
"""

import datetime as dt
import email.utils
import gzip
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

INDEX_VERSION = 1
FIELDS = ["show", "date", "minutes", "title", "guid", "link", "apple", "description"]
USER_AGENT = "clinical-cme-episode-index/1 (+https://github.com/eliaseythorsson/clinical-cme)"
APPLE_SEARCH = "https://itunes.apple.com/search?media=podcast&entity=podcast&limit=10&term=%s"
APPLE_EPISODES = (
    "https://itunes.apple.com/lookup?id=%s&media=podcast&entity=podcastEpisode&limit=200"
)
TRIM_OVER_BYTES = 50 * 1024 * 1024  # past this size compressed, descriptions are cut (issue #238)
TRIM_TO = 2000


# ---------------------------------------------------------------- reading a feed


def iso_date(value):
    """YYYY-MM-DD of a feed's date (RFC 822 as in RSS, or ISO 8601 as in Atom); "" if unreadable."""
    v = (value or "").strip()
    if not v:
        return ""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", v)
    if m:
        return m.group(0)
    try:
        return email.utils.parsedate_to_datetime(v).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ""


def feed_episodes(data, cme):
    """The episodes of a feed's bytes: [{"title", "date", "minutes", "guid", "link",
    "description"}], newest first, titled items only. The engine's own guards apply (size, no XML
    entities); raises cme.CmeError on a feed it would not read."""
    if len(data) > cme.FEED_MAX_BYTES:
        cme.die("the feed is larger than %d MB: not read" % (cme.FEED_MAX_BYTES // (1024 * 1024)))
    if re.search(rb"<!ENTITY", data, re.I) or cme._declares_entities(data):
        cme.die("the feed declares XML entities: not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        cme.die("not a readable feed (XML): %s" % e)
    out = []
    for el in root.iter():
        if cme._local(el.tag) not in ("item", "entry"):
            continue
        f = {"title": "", "date": "", "minutes": None, "guid": "", "link": "", "description": ""}
        for c in el:
            name = cme._local(c.tag)
            if name == "title" and not f["title"]:
                f["title"] = cme._plain(cme._text(c))
            elif name in ("description", "summary", "encoded", "content", "subtitle"):
                # a feed repeats its show notes in several of these: keep the fullest one
                text = cme._plain(cme._text(c))
                if len(text) > len(f["description"]):
                    f["description"] = text
            elif name == "duration":
                f["minutes"] = cme.duration_minutes(cme._text(c))
            elif name in ("pubdate", "published") or (name == "updated" and not f["date"]):
                f["date"] = iso_date(cme._text(c)) or f["date"]
            elif name in ("guid", "id") and not f["guid"]:
                f["guid"] = cme._text(c)
            elif name == "link" and not f["link"]:
                f["link"] = c.get("href") or cme._text(c)
        if f["title"]:
            out.append(f)
    out.sort(key=lambda f: f["date"], reverse=True)  # stable: undated items keep the feed's order
    return out


# ---------------------------------------------------------------- Apple's directory


def feed_key(url):
    """A feed address as compared with Apple's copy of it: no scheme, no `www.`, no trailing
    slash, host in lower case."""
    p = urllib.parse.urlsplit((url or "").strip())
    host = p.netloc.casefold()
    host = host[4:] if host.startswith("www.") else host
    return host + p.path.rstrip("/") + ("?" + p.query if p.query else "")


def name_key(name):
    return " ".join(re.sub(r"[^\w]+", " ", str(name).casefold()).split())


def apple_show_id(name, feed, results):
    """The Apple id of a show among the directory's search results: the one with the show's feed;
    failing that, the only one with exactly the show's name. None when neither is there."""
    by_feed = [r for r in results if feed_key(r.get("feedUrl")) == feed_key(feed)]
    if by_feed:
        return by_feed[0].get("collectionId")
    by_name = [r for r in results if name_key(r.get("collectionName", "")) == name_key(name)]
    return by_name[0].get("collectionId") if len(by_name) == 1 else None


def apple_links(episodes, results):
    """Each episode's Apple Podcasts page from the directory's episode results, in the episodes'
    order: matched by the feed identifier, failing that by a title no other episode shares."""
    rows = [r for r in results if r.get("wrapperType") == "podcastEpisode" or r.get("episodeGuid")]
    by_guid = {r["episodeGuid"]: r.get("trackViewUrl") for r in rows if r.get("episodeGuid")}
    titles = {}
    for r in rows:
        titles.setdefault(name_key(r.get("trackName", "")), []).append(r.get("trackViewUrl"))
    ours = {}
    for e in episodes:
        ours[name_key(e["title"])] = ours.get(name_key(e["title"]), 0) + 1
    out = []
    for e in episodes:
        url = by_guid.get(e["guid"]) if e["guid"] else None
        if not url:
            same = titles.get(name_key(e["title"])) or []
            url = same[0] if len(same) == 1 and ours[name_key(e["title"])] == 1 else None
        out.append(url or None)
    return out


# ---------------------------------------------------------------- the network


def fetch(url, max_bytes, timeout=30):
    """The bytes at an http(s) address, or raise OSError / ValueError."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("not an http(s) address")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # the scheme is checked above
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("larger than %d MB" % (max_bytes // (1024 * 1024)))
    return data


def fetch_json(url, get):
    return json.loads(get(url).decode("utf-8", "replace"))


# ---------------------------------------------------------------- building and writing


def build(shows, cme, get, today, apple_max=None, apple_pause=0.0, sleep=time.sleep, log=None):
    """(header, rows) of the index for `shows` ([{"name", "area", "feed", …}]): `get(url)` returns
    bytes or raises. A show whose feed cannot be read is listed with its `error` and no episodes;
    Apple is asked for the first `apple_max` readable shows (all when None)."""
    head, rows, asked = [], [], 0
    for show in shows:
        entry = {
            "name": show["name"],
            "area": show.get("area"),
            "feed": show.get("feed"),
            "apple": show.get("apple"),
            "episodes": 0,
            "apple_links": 0,
        }
        head.append(entry)
        if not cme.readable(show):
            entry["error"] = "no checked feed"
            continue
        try:
            episodes = feed_episodes(get(show["feed"]), cme)
        except cme.CmeError as e:
            entry["error"] = e.msg
            continue
        except (OSError, ValueError) as e:
            entry["error"] = "feed not reached: %s" % (str(e) or type(e).__name__)[:120]
            continue
        links = [None] * len(episodes)
        if apple_max is None or asked < apple_max:
            asked += 1
            try:
                if not entry["apple"]:
                    term = urllib.parse.quote_plus(show["name"])
                    found = fetch_json(APPLE_SEARCH % term, get).get("results") or []
                    entry["apple"] = apple_show_id(show["name"], show["feed"], found)
                    sleep(apple_pause)
                if entry["apple"]:
                    found = fetch_json(APPLE_EPISODES % entry["apple"], get).get("results") or []
                    links = apple_links(episodes, found)
                    sleep(apple_pause)
            except (OSError, ValueError) as e:
                entry["apple_error"] = (str(e) or type(e).__name__)[:120]
        entry["episodes"] = len(episodes)
        entry["apple_links"] = sum(1 for u in links if u)
        at = len(head) - 1
        for e, url in zip(episodes, links):
            rows.append(
                [
                    at,
                    e["date"],
                    e["minutes"],
                    e["title"],
                    e["guid"],
                    e["link"],
                    url,
                    e["description"],
                ]
            )
        if log:
            log(
                "%s: %d episodes, %d Apple links"
                % (show["name"], len(episodes), entry["apple_links"])
            )
    header = {
        "v": INDEX_VERSION,
        "kind": "episode_index",
        "built": today,
        "description_max": None,
        "fields": FIELDS,
        "shows": head,
    }
    return header, rows


def pack(header, rows, description_max=None):
    """The index file's bytes; with `description_max`, descriptions cut to that many characters.
    The same header and rows give the same bytes (no timestamp in the gzip header)."""
    header = dict(header, description_max=description_max)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as z:

        def line(obj):
            z.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            z.write(b"\n")

        line(header)
        for r in rows:
            line(r[:-1] + [r[-1][:description_max]] if description_max else r)
    return buf.getvalue()


def pack_within(header, rows, limit=TRIM_OVER_BYTES, trim_to=TRIM_TO):
    """`pack` with full descriptions, or cut to `trim_to` when that is over `limit` bytes."""
    data = pack(header, rows)
    return (data, None) if len(data) <= limit else (pack(header, rows, trim_to), trim_to)


def read_index(data):
    """(header, rows) of an index file's bytes."""
    lines = gzip.decompress(data).decode("utf-8").splitlines()
    return json.loads(lines[0]), [json.loads(x) for x in lines[1:]]


def cmd_episode_index(args, cme):
    """`maintain.py episode-index`: build the index and write it; one JSON line of what was built."""
    shows = list(cme.shipped_shows()["shows"])
    for path in args.extra or []:
        with open(path, encoding="utf-8") as f:
            shows += json.load(f)["shows"]
    seen, unique = set(), []
    for s in shows:
        if name_key(s["name"]) not in seen:
            seen.add(name_key(s["name"]))
            unique.append(s)
    if args.shows:
        unique = unique[: args.shows]
    today = args.today or dt.date.today().isoformat()
    started = time.time()

    def get(url):
        return fetch(url, cme.FEED_MAX_BYTES)

    def log(text):
        if args.verbose:
            print(text, flush=True)

    header, rows = build(
        unique, cme, get, today, apple_max=args.apple_max, apple_pause=args.apple_pause, log=log
    )
    data, cut = pack_within(header, rows)
    with open(args.out, "wb") as f:
        f.write(data)
    built = time.time() - started
    t = time.time()
    read_index(data)
    head = header["shows"]
    with_apple = [s for s in head if s["episodes"] and "apple_error" not in s and s["apple"]]
    print(
        json.dumps(
            {
                "ok": True,
                "out": args.out,
                "built": today,
                "shows": len(head),
                "shows_read": sum(1 for s in head if s["episodes"]),
                "shows_failed": [
                    {"name": s["name"], "error": s["error"]} for s in head if s.get("error")
                ],
                "episodes": len(rows),
                "apple_shows_found": len(with_apple),
                "apple_shows_missing": [
                    s["name"] for s in head if s["episodes"] and not s["apple"]
                ][:40],
                "apple_errors": sorted({s["apple_error"] for s in head if s.get("apple_error")})[
                    :5
                ],
                "apple_links": sum(s["apple_links"] for s in head),
                "bytes": len(data),
                "bytes_plain": sum(len(json.dumps(r, ensure_ascii=False)) for r in rows),
                "description_max": cut,
                "seconds_build": round(built, 1),
                "seconds_read_whole": round(time.time() - t, 2),
            },
            ensure_ascii=False,
        )
    )
    return 0
