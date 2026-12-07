# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The podcast episode index (issue #238): episode_index.py, the maintainer's builder. No test
goes to the network: `build` takes the function that fetches."""

import importlib.util
import json
import os

import pytest

from examples import cme, maintain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "episode_index", os.path.join(ROOT, "episode_index.py")
)
ei = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ei)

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
    eps = ei.feed_episodes(FEED, cme)
    assert [e["title"][:3] for e in eps] == ["139", "113", "106"]
    e = eps[2]
    assert e["guid"] == "41e7a78f-6d64-4140-8633-42bbef405e32"
    assert (e["date"], e["minutes"], e["link"]) == ("2024-07-15", 43, "https://example.org/106")
    assert e["description"].endswith("with cefazolin and the inoculum effect.")
    assert "<" not in e["description"]


def test_feed_with_entities_is_refused():
    bad = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "b">]><rss><channel/></rss>'
    with pytest.raises(cme.CmeError):
        ei.feed_episodes(bad, cme)


def test_iso_date():
    assert ei.iso_date("2025-05-04T10:00:00Z") == "2025-05-04"
    assert ei.iso_date("Mon, 15 Jul 2024 02:00:00 -0400") == "2024-07-15"
    assert ei.iso_date("yesterday") == "" and ei.iso_date(None) == ""


def test_apple_show_by_feed_then_by_exact_name():
    assert ei.apple_show_id("Febrile", SHOWS[0]["feed"], SEARCH["results"]) == 1544626580
    assert ei.apple_show_id("Febrile", "https://other.example/f", SEARCH["results"]) == 1544626580
    assert ei.apple_show_id("Feb", "https://other.example/f", SEARCH["results"]) is None


def test_build_links_episodes_and_lists_failures():
    calls, slept = [], []
    header, rows = ei.build(
        SHOWS, cme, fake_get(calls), "2026-12-07", apple_pause=3.0, sleep=slept.append
    )
    febrile, no_feed, down = header["shows"]
    assert (febrile["apple"], febrile["episodes"], febrile["apple_links"]) == (1544626580, 3, 2)
    assert no_feed["error"] == "no checked feed" and down["error"].startswith("feed not reached")
    assert header["fields"] == ei.FIELDS and header["built"] == "2026-12-07"
    assert [r[0] for r in rows] == [0, 0, 0]
    by_title = {r[3][:3]: r for r in rows}
    assert by_title["106"][6].endswith("?i=1000662")  # matched by the feed identifier
    assert by_title["139"][6].endswith("?i=1000999")  # no identifier at Apple: by its title
    assert by_title["113"][6] is None
    assert slept == [3.0, 3.0]  # Apple is asked slowly: once for the show, once for its episodes


def test_apple_max_and_a_known_id_skip_the_search():
    calls = []
    shows = [dict(SHOWS[0], apple=1544626580)]
    header, rows = ei.build(shows, cme, fake_get(calls), "2026-12-07", sleep=lambda s: None)
    assert not any("search" in c for c in calls) and header["shows"][0]["apple_links"] == 2
    calls = []
    header, rows = ei.build(SHOWS, cme, fake_get(calls), "2026-12-07", apple_max=0)
    assert not any("itunes" in c for c in calls)
    assert len(rows) == 3 and all(r[6] is None for r in rows)


def test_pack_is_reproducible_and_reads_back():
    header, rows = ei.build(SHOWS, cme, fake_get([]), "2026-12-07", sleep=lambda s: None)
    data = ei.pack(header, rows)
    assert data == ei.pack(header, rows)
    head, back = ei.read_index(data)
    assert back == rows and head["description_max"] is None and head["v"] == 1


def test_descriptions_are_cut_only_when_the_file_is_too_big():
    header, rows = ei.build(SHOWS, cme, fake_get([]), "2026-12-07", sleep=lambda s: None)
    data, cut = ei.pack_within(header, rows)
    assert cut is None
    data, cut = ei.pack_within(header, rows, limit=10, trim_to=12)
    head, back = ei.read_index(data)
    assert cut == 12 and head["description_max"] == 12
    assert max(len(r[7]) for r in back) == 12 and [r[:7] for r in back] == [r[:7] for r in rows]


def test_command_writes_the_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(maintain.cme, "shipped_shows", lambda: {"shows": SHOWS})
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
        ["episode-index", "--out", str(out), "--apple-pause", "0", "--today", "2026-12-07"]
    )
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 0 and summary["ok"] and summary["episodes"] == 3 and summary["apple_links"] == 2
    assert summary["shows_read"] == 1 and len(summary["shows_failed"]) == 2
    head, rows = ei.read_index(out.read_bytes())
    assert head["built"] == "2026-12-07" and len(rows) == 3
