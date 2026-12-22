# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The podcast episode index (issue #238): episode_index.py, the maintainer's builder. No test
goes to the network: `build` takes the function that fetches."""

import gzip
import json

import pytest

from conftest import load_script
from examples import cme, maintain

ei = load_script("episode_index")

FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>Febrile</title>
<item><title>113: Season finale</title><guid isPermaLink="false">g-113</guid>
<link>https://example.org/113</link><pubDate>Mon, 03 Mar 2025 02:00:00 -0500</pubDate>
<itunes:duration>1800</itunes:duration><description>Short.</description></item>
<item><title>106: StAR: Staph aureus bacteremia</title>
<guid isPermaLink="false">41e7a78f-6d64-4140-8633-42bbef405e32</guid>
<link>https://example.org/106</link><pubDate>Mon, 15 Jul 2024 02:00:00 -0400</pubDate>
<itunes:duration>42:35</itunes:duration><itunes:summary>Staph.</itunes:summary>
<description>&lt;p&gt;The CID review on &lt;b&gt;Staphylococcus aureus&lt;/b&gt; bacteremia.&lt;/p&gt;</description>
<content:encoded>&lt;p&gt;The CID review on Staphylococcus aureus bacteremia, with cefazolin
and the inoculum effect.&lt;/p&gt;</content:encoded></item>
<item><title>139: M. abscessus Obsession</title><guid>g-139</guid>
<pubDate>Mon, 07 Dec 2026 02:00:00 -0500</pubDate></item>
<item><description>no title: left out</description></item>
</channel></rss>"""

SHOWS = [
    {"name": "Febrile", "area": "ID", "feed": "https://feeds.captivate.fm/febrilepodcast/"},
    {"name": "No Feed Show", "area": "ID", "feed": None},
    {"name": "Down Show", "area": "EM", "feed": "https://down.example/feed"},
]
SEARCH = {
    "results": [
        {"collectionId": 1, "collectionName": "Febrile Seizures", "feedUrl": "https://x.example/f"},
        {
            "collectionId": 1544626580,
            "collectionName": "Febrile",
            "feedUrl": "http://www.feeds.captivate.fm/febrilepodcast",
        },
    ]
}
EPISODES = {
    "results": [
        {"wrapperType": "track", "kind": "podcast", "collectionId": 1544626580},
        {
            "wrapperType": "podcastEpisode",
            "episodeGuid": "41e7a78f-6d64-4140-8633-42bbef405e32",
            "trackName": "StAR: Staph aureus bacteremia",
            "trackViewUrl": "https://podcasts.apple.com/us/podcast/x/id1544626580?i=1000662",
        },
        {
            "wrapperType": "podcastEpisode",
            "trackName": "139: M. abscessus obsession",
            "trackViewUrl": "https://podcasts.apple.com/us/podcast/y/id1544626580?i=1000999",
        },
    ]
}


def fake_get(calls):
    def get(url):
        calls.append(url)
        if url == SHOWS[0]["feed"]:
            return FEED
        if "itunes.apple.com/search" in url:
            return json.dumps(SEARCH).encode()
        if "itunes.apple.com/lookup" in url:
            return json.dumps(EPISODES).encode()
        raise OSError("refused")

    return get


def test_feed_episodes_newest_first_with_guid_and_fullest_description():
    eps = ei.feed_episodes(FEED)
    assert [e["title"][:3] for e in eps] == ["139", "113", "106"]
    e = eps[2]
    assert e["guid"] == "41e7a78f-6d64-4140-8633-42bbef405e32"
    assert (e["date"], e["minutes"], e["link"]) == ("2024-07-15", 43, "https://example.org/106")
    assert e["description"].endswith("with cefazolin and the inoculum effect.")
    assert "<" not in e["description"]


def test_feed_with_entities_is_refused():
    bad = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss><channel/></rss>'
    with pytest.raises(ei.FeedError):
        ei.feed_episodes(bad)
    with pytest.raises(ei.FeedError):
        ei.feed_episodes(b"<rss><channel>")


def test_iso_date():
    assert ei.iso_date("2025-05-04T10:00:00Z") == "2025-05-04"
    assert ei.iso_date("Mon, 15 Jul 2024 02:00:00 -0400") == "2024-07-15"
    assert ei.iso_date("yesterday") == "" and ei.iso_date(None) == ""


def test_apple_show_by_feed_then_by_exact_name_then_by_its_beginning():
    found = SEARCH["results"]
    theirs = "http://www.feeds.captivate.fm/febrilepodcast"
    assert ei.apple_show("Febrile", SHOWS[0]["feed"], found) == (1544626580, theirs)
    assert ei.apple_show("Febrile", "https://other.example/f", found) == (1544626580, theirs)
    assert ei.apple_show("Febrile", None, found) == (1544626580, theirs)
    assert ei.apple_show("Febrile Seizures", None, found) == (1, "https://x.example/f")
    assert ei.apple_show("Feb", None, found) == (None, None)
    longer = [
        {"collectionId": 7, "collectionName": "ACCRAC Podcast", "feedUrl": "https://a.example"}
    ]
    assert ei.apple_show("ACCRAC", None, longer) == (7, "https://a.example")
    assert ei.apple_show("ACC", None, longer) == (None, None)  # whole words only


def test_duration_in_minutes():
    assert [ei.duration_minutes(v) for v in ("1800", "42:35", "1:02:03", "", "long")] == [
        30,
        43,
        62,
        None,
        None,
    ]


def test_build_links_episodes_and_lists_failures():
    calls, slept = [], []
    header, rows = ei.build(
        SHOWS, fake_get(calls), "2026-12-07", apple_pause=3.0, sleep=slept.append
    )
    febrile, no_feed, down = header["shows"]
    assert (febrile["apple"], febrile["episodes"], febrile["apple_links"]) == (1544626580, 3, 2)
    assert no_feed["error"] == "no checked feed" and down["error"].startswith("feed not reached")
    assert "feed_from" not in febrile
    assert header["fields"] == ei.FIELDS and header["built"] == "2026-12-07"
    assert [r[0] for r in rows] == [0, 0, 0]
    by_title = {r[3][:3]: r for r in rows}
    assert by_title["106"][6].endswith("?i=1000662")  # matched by the feed identifier
    assert by_title["139"][6].endswith("?i=1000999")  # no identifier at Apple: by its title
    assert by_title["113"][6] is None
    # Apple is asked slowly: for the show and its episodes, and for each show that was not read
    assert slept == [3.0] * 4


def test_apple_max_and_a_known_id_skip_the_search():
    calls = []
    shows = [dict(SHOWS[0], apple=1544626580)]
    header, rows = ei.build(shows, fake_get(calls), "2026-12-07", sleep=lambda s: None)
    assert not any("search" in c for c in calls) and header["shows"][0]["apple_links"] == 2
    calls = []
    header, rows = ei.build(SHOWS, fake_get(calls), "2026-12-07", apple_max=0)
    assert not any("itunes" in c for c in calls)
    assert len(rows) == 3 and all(r[6] is None for r in rows)


def test_a_show_without_a_feed_or_with_one_that_is_down_is_read_from_apple_s(tmp_path):
    def get(url):
        if url in ("https://moved.example/feed", SHOWS[0]["feed"]):
            return FEED
        if "itunes.apple.com/search" in url:
            return json.dumps(
                {
                    "results": [
                        {
                            "collectionId": 9,
                            "collectionName": "Down Show"
                            if "Down" in url
                            else "No Feed Show: weekly",
                            "feedUrl": "https://moved.example/feed",
                        }
                    ]
                }
            ).encode()
        if "itunes.apple.com/lookup" in url:
            return json.dumps(EPISODES).encode()
        raise OSError("gone")

    header, rows = ei.build(SHOWS[1:], get, "2026-12-07", sleep=lambda s: None)
    no_feed, down = header["shows"]
    for entry in (no_feed, down):
        assert entry["feed"] == "https://moved.example/feed" and entry["feed_from"] == "apple"
        assert entry["apple"] == 9 and entry["episodes"] == 3 and "error" not in entry
    assert len(rows) == 6


def test_the_snapshot_is_each_show_s_newest_episodes_without_their_notes():
    header, rows = ei.build(SHOWS, fake_get([]), "2026-12-07", sleep=lambda s: None)
    data, per_show = ei.snapshot(header, rows, per_show=2)
    head, kept = ei.read_snapshot(data)
    assert per_show == 2 and head["snapshot"] is True and head["per_show"] == 2
    assert data.decode("utf-8").count("\n") == 3  # plain text: the plugin ships no binary file
    assert [r[3][:3] for r in kept] == ["139", "113"] and all(r[5] == r[7] == "" for r in kept)
    assert kept[0][:5] == rows[0][:5] and kept[0][6] == "1000999"  # the Apple page as its id
    assert set(head["shows"][0]) == {"name", "area", "apple", "episodes"}
    with pytest.raises(ValueError):
        ei.snapshot(header, rows, per_show=2, limit=10)


def test_pack_is_reproducible_and_reads_back():
    header, rows = ei.build(SHOWS, fake_get([]), "2026-12-07", sleep=lambda s: None)
    data = ei.pack(header, rows)
    assert data == ei.pack(header, rows)
    head, back = ei.read_index(data)
    assert back == rows and head["description_max"] is None and head["v"] == 1


def test_descriptions_are_cut_only_when_the_file_is_too_big():
    header, rows = ei.build(SHOWS, fake_get([]), "2026-12-07", sleep=lambda s: None)
    data, cut = ei.pack_within(header, rows)
    assert cut is None
    data, cut = ei.pack_within(header, rows, limit=10, trim_to=12)
    head, back = ei.read_index(data)
    assert cut == 12 and head["description_max"] == 12
    assert max(len(r[7]) for r in back) == 12 and [r[:7] for r in back] == [r[:7] for r in rows]


def test_command_writes_the_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(maintain.cme, "shipped_shows", lambda: {"shows": SHOWS})
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps({"shows": [{"name": "febrile", "feed": None}]}))  # listed twice
    real = maintain.importlib.util.spec_from_file_location

    def patched(name, path, *a, **k):
        s = real(name, path, *a, **k)
        if name == "episode_index":
            load = s.loader.exec_module

            def exec_module(module):
                load(module)
                module.fetch = lambda url, max_bytes, timeout=30: fake_get([])(url)

            s.loader.exec_module = exec_module
        return s

    monkeypatch.setattr(maintain.importlib.util, "spec_from_file_location", patched)
    out = tmp_path / "episodes.jsonl.gz"
    code = maintain.main(
        [
            "episode-index",
            "--out",
            str(out),
            "--extra",
            str(extra),
            "--apple-pause",
            "0",
            "--today",
            "2026-12-07",
        ]
    )
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 0 and summary["ok"] and summary["episodes"] == 3 and summary["apple_links"] == 2
    assert summary["shows_read"] == 1 and len(summary["shows_failed"]) == 2
    assert summary["shows_failed_unrecorded"] == ["No Feed Show", "Down Show"]
    head, rows = ei.read_index(out.read_bytes())
    assert head["built"] == "2026-12-07" and len(rows) == 3


def test_the_snapshot_command_cuts_an_index_file(tmp_path, capsys):
    header, rows = ei.build(SHOWS, fake_get([]), "2026-12-07", sleep=lambda s: None)
    index = tmp_path / "episodes.jsonl.gz"
    index.write_bytes(ei.pack(header, rows))
    out = tmp_path / "snapshot.jsonl"
    assert maintain.main(["episode-snapshot", "--index", str(index), "--out", str(out)]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["episodes"] == 3 and said["built"] == "2026-12-07"
    head, kept = cme.read_index(str(out))  # the engine reads it, and rebuilds the Apple page
    assert [r[:5] for r in kept] == [r[:5] for r in rows]
    episodes, _ = cme.shortlist(cme.Episodes(head, kept, "snapshot"), {"core": ["abscessus"]})
    assert episodes[0]["apple"] == "https://podcasts.apple.com/podcast/id1544626580?i=1000999"
    assert episodes[0]["link"].startswith("https://pod.link/1544626580/episode/")


def test_the_extra_shows_are_not_on_the_shipped_list():
    with open(ei.EXTRA_SHOWS, encoding="utf-8") as f:
        extra = json.load(f)["shows"]
    shipped = {ei.name_key(s["name"]) for s in cme.shipped_shows()["shows"]}
    names = [ei.name_key(s["name"]) for s in extra]
    assert len(names) == len(set(names)) >= 20 and not set(names) & shipped
    for s in extra:
        assert (
            {"name", "area", "feed"}
            <= set(s)
            <= {
                "name",
                "area",
                "feed",
                "apple",
                "spotify",
                "cannot_read",
                "kind",
            }
        )
        assert isinstance(s.get("apple", 0), int) and s.get("cannot_read", "x").strip()
    # issue #287: the shows taken off the shipped list, each with why the job cannot read it
    cannot = {s["name"] for s in extra if s.get("cannot_read")}
    assert {"Hospital Medicine Unplugged", "Virtual Grand Rounds"} <= cannot


def test_a_show_the_job_cannot_read_is_reported_with_the_recorded_reason():
    shows = [
        dict(SHOWS[1], cannot_read="only on Spotify"),
        dict(SHOWS[2], cannot_read="the host refuses the job"),
        SHOWS[0],
    ]
    header, rows = ei.build(shows, fake_get([]), "2026-12-07", apple_max=0)
    spotify, down, read = header["shows"]
    assert spotify["error"] == "no checked feed; recorded: only on Spotify"
    assert down["error"].startswith("feed not reached: ")
    assert down["error"].endswith("; recorded: the host refuses the job")
    assert "error" not in read and read["episodes"] == 3 and len(rows) == 3


# ---------------------------------------------------------------- issue #751: retries, kinds, earlier builds


class _Busy(Exception):
    pass


def test_a_busy_or_slow_host_is_asked_again_and_any_other_failure_is_final(monkeypatch):
    import urllib.error

    def host(*outcomes):
        left, calls, slept = list(outcomes), [], []

        class Reply:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b"feed"

        def urlopen(req, timeout=30):
            calls.append(req.full_url)
            got = left.pop(0)
            if got is None:
                return Reply()
            raise got

        monkeypatch.setattr(ei.urllib.request, "urlopen", urlopen)
        return calls, slept

    def http(code):
        return urllib.error.HTTPError("https://x.example/f", code, "x", None, None)

    calls, slept = host(http(429), http(503), None)
    assert ei.fetch("https://x.example/f", 100, sleep=slept.append) == b"feed"
    assert len(calls) == 3 and slept == [ei.RETRY_PAUSE, 2 * ei.RETRY_PAUSE]
    calls, slept = host(urllib.error.URLError(TimeoutError("timed out")), None)
    assert ei.fetch("https://x.example/f", 100, sleep=slept.append) == b"feed" and len(calls) == 2
    calls, slept = host(http(429), http(429), http(429))
    with pytest.raises(urllib.error.HTTPError):
        ei.fetch("https://x.example/f", 100, sleep=slept.append)
    assert len(calls) == ei.RETRIES + 1 == 3
    for final in (http(404), http(410), urllib.error.URLError("refused")):
        calls, slept = host(final, None)
        with pytest.raises(OSError):
            ei.fetch("https://x.example/f", 100, sleep=slept.append)
        assert len(calls) == 1 and slept == []  # gone is gone: not asked again


def test_a_show_s_kind_goes_into_the_header():
    shows = [dict(SHOWS[0], kind="digest"), SHOWS[1]]
    header, _ = ei.build(shows, fake_get([]), "2026-12-07", sleep=lambda s: None)
    assert header["shows"][0]["kind"] == "digest" and "kind" not in header["shows"][1]
    # the lists name the shows that go through a journal's issue or a week's papers
    with open(ei.EXTRA_SHOWS, encoding="utf-8") as f:
        listed = json.load(f)["shows"] + cme.shipped_shows()["shows"]
    digests = {s["name"] for s in listed if s.get("kind") == "digest"}
    assert {"JAMA Editors' Summary", "NEJM This Week", "This Week in Cardiology"} <= digests
    assert {s.get("kind") for s in listed} <= {None, "digest"}


def _built(*episodes, shows=("Febrile", "Down Show"), built="2026-12-07"):
    header = {
        "v": 1,
        "kind": "episode_index",
        "built": built,
        "fields": ei.FIELDS,
        "shows": [
            {"name": n, "area": "ID", "feed": None, "apple": None, "episodes": 0, "apple_links": 0}
            for n in shows
        ],
    }
    rows = [
        [at, date, 30, title, guid, "", apple, "notes"] for at, date, title, guid, apple in episodes
    ]
    for r in rows:
        header["shows"][r[0]]["episodes"] += 1
    return header, rows


def test_an_earlier_build_s_episodes_that_the_feeds_no_longer_give_are_kept():
    before = _built(
        (0, "2024-01-01", "Old one", "g-old", "https://podcasts.apple.com/x?i=1"),
        (0, "2026-12-01", "Still listed", "g-still", None),
        (0, "2025-06-01", "Moved host", "g-before-the-move", None),
        (0, "2026-12-02", "Under its first title", "g-retitled", None),
        (1, "2026-11-01", "From the show that is down", "d-1", None),
        (1, "2026-10-01", "And another", "", None),
        built="2026-11-30",
    )
    before[0]["shows"][1]["apple"] = 77
    now = _built(
        (0, "2026-12-07", "New this week", "g-new", None),
        (0, "2026-12-01", "Still listed", "g-still", None),
        (0, "2025-06-01", "Moved host", "g-after-the-move", None),  # a new identifier: the same
        (0, "2026-12-02", "Still listed, retitled", "g-retitled", None),  # the same identifier
    )
    now[0]["shows"][1]["error"] = "feed not reached: HTTP Error 429"
    header, rows = ei.merge_previous(*now, before)
    assert [(r[0], r[3]) for r in rows] == [
        (0, "New this week"),
        (0, "Still listed, retitled"),  # not also under its first title
        (0, "Still listed"),
        (0, "Moved host"),
        (0, "Old one"),  # fell off the feed: kept, with its Apple page
        (1, "From the show that is down"),
        (1, "And another"),
    ]
    assert rows[4][6] == "https://podcasts.apple.com/x?i=1" and rows[3][4] == "g-after-the-move"
    febrile, down = header["shows"]
    assert (febrile["episodes"], febrile["kept"]) == (5, 1)
    assert (down["episodes"], down["kept"], down["apple"]) == (2, 2, 77) and down["error"]
    assert (header["merged_from"], header["kept"]) == ("2026-11-30", 3)
    # a show the earlier build did not have, and one this build no longer lists, change nothing
    other = _built((0, "2026-01-01", "Elsewhere", "x", None), shows=("Another show",))
    header, rows = ei.merge_previous(
        *_built((0, "2026-12-07", "New this week", "g-new", None)), other
    )
    assert [r[3] for r in rows] == ["New this week"] and header["kept"] == 0
    assert "kept" not in header["shows"][0]
    # a show without its Apple id this time keeps the one the earlier build had
    earlier = _built((0, "2026-12-07", "New this week", "g-new", None))
    earlier[0]["shows"][0]["apple"] = 1544626580
    header, _ = ei.merge_previous(
        *_built((0, "2026-12-07", "New this week", "g-new", None)), earlier
    )
    assert header["shows"][0]["apple"] == 1544626580 and header["kept"] == 0
    # merged again with the same earlier build, nothing is kept twice
    once = ei.merge_previous(*_built((0, "2026-12-07", "New this week", "g-new", None)), before)
    twice = ei.merge_previous(*once, before)
    assert [r[3] for r in twice[1]] == [r[3] for r in once[1]]


def test_the_command_keeps_the_earlier_build_and_counts_only_the_feeds_read(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(maintain.cme, "shipped_shows", lambda: {"shows": SHOWS})
    monkeypatch.setattr(ei, "EXTRA_SHOWS", str(tmp_path / "none.json"))
    real = maintain.importlib.util.spec_from_file_location

    def patched(name, path, *a, **k):
        s = real(name, path, *a, **k)
        if name == "episode_index":
            load = s.loader.exec_module

            def exec_module(module):
                load(module)
                module.fetch = lambda url, max_bytes, timeout=30: fake_get([])(url)
                module.EXTRA_SHOWS = str(tmp_path / "none.json")

            s.loader.exec_module = exec_module
        return s

    monkeypatch.setattr(maintain.importlib.util, "spec_from_file_location", patched)
    previous = tmp_path / "previous.jsonl.gz"
    previous.write_bytes(
        ei.pack(
            *_built(
                (0, "2020-01-01", "An episode the feed dropped", "g-dropped", None),
                (1, "2026-11-01", "From the show that is down", "d-1", None),
                built="2026-11-30",
            )
        )
    )
    out = tmp_path / "episodes.jsonl.gz"
    args = ["episode-index", "--out", str(out), "--apple-pause", "0", "--today", "2026-12-07"]
    assert maintain.main(args + ["--previous", str(previous)]) == 0
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert (summary["episodes"], summary["kept"], summary["merged_from"]) == (5, 2, "2026-11-30")
    assert (
        summary["shows_read"] == 1
    )  # the show that is down was not read, though it has an episode
    head, rows = ei.read_index(out.read_bytes())
    assert [r[3] for r in rows][-2:] == [
        "An episode the feed dropped",
        "From the show that is down",
    ]
    assert head["shows"][2]["kept"] == 1 and head["shows"][2]["error"]
    # going on without an earlier build that cannot be read would lose what only it holds
    was = out.read_bytes()
    previous.write_bytes(b"not an index")
    assert maintain.main(args + ["--previous", str(previous)]) == 1
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert summary["ok"] is False and out.read_bytes() == was
    previous.write_bytes(gzip.compress(b'["another form"]\n[1]\n'))
    assert maintain.main(args + ["--previous", str(previous)]) == 1
