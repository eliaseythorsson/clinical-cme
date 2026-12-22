# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The episode index (issue #238): every episode of the listed podcast shows in one compressed
file, built outside a round so that a round only matches keywords against it.

`maintain.py episode-index --out FILE` reads each show's feed (templates/podcast_shows.json, plus
any `--extra` list of the same shape: episode_shows_extra.json beside this file holds the shows
that are indexed without being on the shipped list), asks Apple's directory for the show's id
and its episodes' own pages, and writes FILE. A show without a feed, or whose feed is not
reached, is looked up in Apple's directory by its name and read from the feed found there.
With `--previous FILE`, the build before this one, the episodes it held that the feeds no
longer give are kept (issue #751): many feeds list only their newest hundred or so, and a feed
that fails one week would otherwise take its show out of the index until the next.
Nothing here ships: the weekly job (.github/workflows/episode-index.yml) runs it and publishes
the file on the `episode-index` branch.

`maintain.py episode-snapshot --index FILE --out SNAPSHOT` cuts an index down to the snapshot the
plugin ships (templates/episode_snapshot.jsonl, plain text, read when a round cannot download the
index): the newest episodes of each show without their descriptions, as many per show as fit
under the plugin's limit for one file. It goes to the network for nothing.

The file is gzip-compressed JSON lines. Line 1, the header:

    {"v": 1, "kind": "episode_index", "built": "YYYY-MM-DD", "description_max": null | N,
     "fields": [...], "shows": [{"name", "area", "feed", "apple", "episodes", "apple_links"}]}

A show's entry also has `kind` where the list gives one ("digest": a show that goes through a
journal's issue or a week's papers; the round's matching lists its episodes after every other),
`kept` (how many of its episodes come from earlier builds) and `error` when it was not read.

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
import html
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from xml.parsers import expat

INDEX_VERSION = 1
FIELDS = ["show", "date", "minutes", "title", "guid", "link", "apple", "description"]
# a podcast app's kind of request: some hosts refuse a client they do not know
USER_AGENT = (
    "Mozilla/5.0 (compatible; clinical-cme-episode-index/1; "
    "+https://github.com/eliaseythorsson/clinical-cme) Podcasts/1"
)
FEED_MAX_BYTES = 30 * 1024 * 1024
SNAPSHOT_MAX_BYTES = 240 * 1024  # the plugin holds a file of over 256 KiB for review
SNAPSHOT_PER_SHOW = 60
APPLE_SEARCH = "https://itunes.apple.com/search?media=podcast&entity=podcast&limit=10&term=%s"
APPLE_EPISODES = (
    "https://itunes.apple.com/lookup?id=%s&media=podcast&entity=podcastEpisode&limit=200"
)
RETRIES = 2  # a feed or Apple's directory is asked again this often when it is busy or slow
RETRY_PAUSE = 5.0  # seconds before the first retry; twice as long before the second
RETRY_STATUS = (429, 500, 502, 503, 504)
TRIM_OVER_BYTES = 50 * 1024 * 1024  # past this size compressed, descriptions are cut (issue #238)
TRIM_TO = 2000
EXTRA_SHOWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "episode_shows_extra.json")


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


class FeedError(ValueError):
    """A feed that is not read: what is wrong with it, in a few words."""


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


def feed_episodes(data):
    """The episodes of a feed's bytes: [{"title", "date", "minutes", "guid", "link",
    "description"}], newest first, titled items only. Raises FeedError on a feed that is too
    large, declares XML entities (stdlib XML is not read with them) or is not XML."""
    if len(data) > FEED_MAX_BYTES:
        raise FeedError("the feed is larger than %d MB: not read" % (FEED_MAX_BYTES // 2**20))
    if re.search(rb"<!ENTITY", data, re.I) or _declares_entities(data):
        raise FeedError("the feed declares XML entities: not read")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise FeedError("not a readable feed (XML): %s" % e) from None
    out = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        f = {"title": "", "date": "", "minutes": None, "guid": "", "link": "", "description": ""}
        for c in el:
            name = _local(c.tag)
            if name == "title" and not f["title"]:
                f["title"] = _plain(_text(c))
            elif name in ("description", "summary", "encoded", "content", "subtitle"):
                # a feed repeats its show notes in several of these: keep the fullest one
                text = _plain(_text(c))
                if len(text) > len(f["description"]):
                    f["description"] = text
            elif name == "duration":
                f["minutes"] = duration_minutes(_text(c))
            elif name in ("pubdate", "published") or (name == "updated" and not f["date"]):
                f["date"] = iso_date(_text(c)) or f["date"]
            elif name in ("guid", "id") and not f["guid"]:
                f["guid"] = _text(c)
            elif name == "link" and not f["link"]:
                f["link"] = c.get("href") or _text(c)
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


def apple_show(name, feed, results):
    """A show among the directory's search results, as (Apple id, its feed there): the one with
    the show's feed; failing that the only one with exactly the show's name; failing that the
    only one whose name begins with it as whole words. (None, None) when none is."""
    hit = [r for r in results if feed and feed_key(r.get("feedUrl")) == feed_key(feed)][:1]
    if not hit:
        hit = [r for r in results if name_key(r.get("collectionName", "")) == name_key(name)]
    if not hit:
        hit = [
            r
            for r in results
            if (name_key(r.get("collectionName", "")) + " ").startswith(name_key(name) + " ")
        ]
    return (hit[0].get("collectionId"), hit[0].get("feedUrl")) if len(hit) == 1 else (None, None)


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


def fetch(url, max_bytes, timeout=30, retries=RETRIES, pause=RETRY_PAUSE, sleep=time.sleep):
    """The bytes at an http(s) address, or raise OSError / ValueError. A host that is busy (HTTP
    429 or a 5xx) or does not answer in time is asked again, `retries` times, after a pause that
    doubles; any other failure (not found, gone, refused) is final at once."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("not an http(s) address")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # the scheme is checked above
                data = r.read(max_bytes + 1)
            break
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_STATUS or attempt == retries:
                raise
        except (TimeoutError, urllib.error.URLError) as e:
            slow = isinstance(e, TimeoutError) or isinstance(
                getattr(e, "reason", None), TimeoutError
            )
            if not slow or attempt == retries:
                raise
        sleep(pause * 2**attempt)
    if len(data) > max_bytes:
        raise ValueError("larger than %d MB" % (max_bytes // (1024 * 1024)))
    return data


def fetch_json(url, get):
    return json.loads(get(url).decode("utf-8", "replace"))


# ---------------------------------------------------------------- building and writing


def build(shows, get, today, apple_max=None, apple_pause=0.0, sleep=time.sleep, log=None):
    """(header, rows) of the index for `shows` ([{"name", "area", "feed", …}]): `get(url)` returns
    bytes or raises. Apple is asked for the first `apple_max` shows (all when None): for the
    show's id and each episode's page, and for the feed of a show that has none on the list or
    whose feed is not reached. A show that still cannot be read is listed with its `error` and
    no episodes; where the list records why the job cannot read it (`cannot_read`), the error
    says so."""
    head, rows, asked = [], [], 0
    for show in shows:
        feed = show.get("feed") if show.get("feed_checked", True) is not False else None
        entry = {
            "name": show["name"],
            "area": show.get("area"),
            "feed": feed,
            "apple": show.get("apple"),
            "episodes": 0,
            "apple_links": 0,
        }
        if show.get("kind"):
            entry["kind"] = show["kind"]
        head.append(entry)
        ask = apple_max is None or asked < apple_max
        asked += ask
        episodes, error = _read(feed, get) if feed else (None, "no checked feed")
        try:
            if ask and (episodes is None or not entry["apple"]):
                term = urllib.parse.quote_plus(show["name"])
                found = fetch_json(APPLE_SEARCH % term, get).get("results") or []
                sleep(apple_pause)
                apple, theirs = apple_show(show["name"], feed, found)
                entry["apple"] = entry["apple"] or apple
                if episodes is None and theirs and feed_key(theirs) != feed_key(feed):
                    episodes, again = _read(theirs, get)
                    if episodes is not None:
                        entry["feed"], entry["feed_from"], error = theirs, "apple", None
                    else:
                        error = "%s; Apple's feed: %s" % (error, again)
            if episodes is None:
                entry["error"] = _known(error, show)
                continue
            links = [None] * len(episodes)
            if ask and entry["apple"]:
                found = fetch_json(APPLE_EPISODES % entry["apple"], get).get("results") or []
                links = apple_links(episodes, found)
                sleep(apple_pause)
        except (OSError, ValueError) as e:
            entry["apple_error"] = (str(e) or type(e).__name__)[:120]
            if episodes is None:
                entry["error"] = _known(error, show)
                continue
            links = [None] * len(episodes)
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


def _episode_keys(row):
    """What tells one episode of a show from another across builds: its feed identifier, and
    its title with its date (a show that moves to another host gets new identifiers)."""
    keys = [("title", name_key(row[3]), row[1])]
    if row[4]:
        keys.append(("guid", row[4]))
    return keys


def merge_previous(header, rows, previous):
    """(header, rows) with the episodes of an earlier build that this one does not have (issue
    #751): for each show, by its name, the earlier rows whose identifier and whose title with
    its date are both absent now, each kept as it was (its Apple page included) and put in with
    the new ones, newest first. A show that was not read this time keeps all it had; a show
    without its Apple id this time (the directory not asked, or not answering) keeps the one it
    had, so that its episodes still have their any-app links. Each show's entry says how many
    of its episodes are kept ones (`kept`), and the header from which build they come
    (`merged_from`). `previous`: (header, rows) of that build; a show it does not have, or a
    show this build no longer lists, changes nothing."""
    old_header, old_rows = previous
    old_at = {name_key(s.get("name") or ""): i for i, s in enumerate(old_header.get("shows") or [])}
    old_by_show, new_by_show = {}, {}
    for r in old_rows:
        old_by_show.setdefault(r[0], []).append(r)
    for r in rows:
        new_by_show.setdefault(r[0], []).append(r)
    out, total = [], 0
    for at, entry in enumerate(header["shows"]):
        mine = new_by_show.get(at, [])
        was = old_at.get(name_key(entry["name"]))
        have = {k for r in mine for k in _episode_keys(r)}
        kept = []
        for r in old_by_show.get(was, []) if was is not None else []:
            keys = _episode_keys(r)
            if not any(k in have for k in keys):
                have.update(keys)
                kept.append([at] + list(r[1:]))
        if was is not None:  # Apple's directory not asked or not answering this time
            entry["apple"] = entry.get("apple") or old_header["shows"][was].get("apple")
        if kept:
            entry["kept"] = len(kept)
            entry["episodes"] = len(mine) + len(kept)
            total += len(kept)
        # newest first; the sort is stable, so undated ones keep their order, new before kept
        out.extend(sorted(mine + kept, key=lambda r: r[1] or "", reverse=True))
    header = dict(header, merged_from=old_header.get("built"), kept=total)
    return header, out


def _known(error, show):
    """A show's error, with why the job cannot read it where the list records that
    (`cannot_read`, issue #287)."""
    return "%s; recorded: %s" % (error, show["cannot_read"]) if show.get("cannot_read") else error


def _read(feed, get):
    """(episodes, None) of a feed, or (None, why it was not read)."""
    try:
        return feed_episodes(get(feed)), None
    except FeedError as e:
        return None, str(e)
    except (OSError, ValueError) as e:
        return None, "feed not reached: %s" % (str(e) or type(e).__name__)[:120]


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


def apple_episode_id(url):
    """The episode's id in its Apple Podcasts address (`?i=<digits>`), or None."""
    m = re.search(r"[?&]i=(\d+)", url or "")
    return m.group(1) if m else None


def snapshot(header, rows, per_show=SNAPSHOT_PER_SHOW, limit=SNAPSHOT_MAX_BYTES):
    """(bytes, episodes per show) of the snapshot of an index: plain JSON lines (the plugin
    ships text), each show's newest episodes without their descriptions and pages, the Apple
    page as its episode id only (the engine rebuilds the address), and as many episodes per
    show (up to `per_show`) as keep the file within `limit` bytes."""
    shows = [
        dict(
            {k: s.get(k) for k in ("name", "area", "apple", "episodes")},
            **({"kind": s["kind"]} if s.get("kind") else {}),
        )
        for s in header["shows"]
    ]
    while per_show > 0:
        head = dict(header, shows=shows, snapshot=True, per_show=per_show, description_max=0)
        seen, lines = {}, [head]
        for r in rows:  # by show, newest first
            seen[r[0]] = seen.get(r[0], 0) + 1
            if seen[r[0]] <= per_show:
                lines.append(r[:5] + ["", apple_episode_id(r[6]), ""])
        data = "".join(
            json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in lines
        ).encode("utf-8")
        if len(data) <= limit:
            return data, per_show
        per_show -= 1
    raise ValueError("no snapshot fits in %d bytes" % limit)


def read_snapshot(data):
    lines = data.decode("utf-8").splitlines()
    return json.loads(lines[0]), [json.loads(x) for x in lines[1:]]


def cmd_episode_snapshot(args, cme):
    """`maintain.py episode-snapshot`: the plugin's snapshot from an index file."""
    with open(args.index, "rb") as f:
        header, rows = read_index(f.read())
    data, per_show = snapshot(header, rows)
    with open(args.out, "wb") as f:
        f.write(data)
    print(
        json.dumps(
            {
                "ok": True,
                "out": args.out,
                "built": header.get("built"),
                "per_show": per_show,
                "episodes": len(read_snapshot(data)[1]),
                "bytes": len(data),
            }
        )
    )
    return 0


def cmd_episode_index(args, cme):
    """`maintain.py episode-index`: build the index and write it; one JSON line of what was built."""
    shows = list(cme.shipped_shows()["shows"])
    extra = args.extra
    if extra is None and os.path.exists(EXTRA_SHOWS):
        extra = [EXTRA_SHOWS]
    for path in extra or []:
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
        return fetch(url, FEED_MAX_BYTES)

    def log(text):
        if args.verbose:
            print(text, flush=True)

    previous, before = getattr(args, "previous", None), None
    if previous:
        try:
            with open(previous, "rb") as f:
                before = read_index(f.read())
            merge_previous({"shows": []}, [], before)  # an index's shows and episodes
        except (
            OSError,
            ValueError,
            EOFError,
            IndexError,
            KeyError,
            TypeError,
            AttributeError,
            zlib.error,
        ) as e:  # going on without it would drop the episodes only it holds
            error = "the previous build was not read (%s): nothing built" % (e,)
            print(json.dumps({"ok": False, "error": error}))
            return 1
    header, rows = build(
        unique, get, today, apple_max=args.apple_max, apple_pause=args.apple_pause, log=log
    )
    fresh = {s["name"] for s in header["shows"] if s["episodes"]}
    if before:
        header, rows = merge_previous(header, rows, before)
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
                # the feeds read in this run: a show that only has kept episodes was not read
                "shows_read": len(fresh),
                "kept": header.get("kept", 0),
                "merged_from": header.get("merged_from"),
                "shows_failed": [
                    {"name": s["name"], "error": s["error"]} for s in head if s.get("error")
                ],
                "shows_failed_unrecorded": [
                    s["name"] for s in head if s.get("error") and "; recorded: " not in s["error"]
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
