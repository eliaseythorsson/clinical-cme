# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Podcast shows (issues #211, #238): the shipped list of shows and the fields they cover."""

import os
import re

from .usage import listening_on, podcast_sources
from .utilities import load_json

# ---------------------------------------------------------------- podcast shows (issues #211, #238)
#
# templates/podcast_shows.json lists the shows whose episodes the episode index holds (the repo's
# weekly job reads their feeds; listen.py matches a round's keywords against the index), each in
# an area. The engine reads the list for one thing: whether a block's field has shows at all.

SHOWS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    os.pardir,
    os.pardir,
    "templates",
    "podcast_shows.json",
)
THIN_COVERAGE = 2  # fewer shows than this in a block's field: the learner is told, once a block


def shipped_shows():
    """The shipped list as {"areas", "general_area", "shows"}."""
    return load_json(SHOWS_PATH)


def show_key(name):
    return " ".join(str(name).split()).casefold()


def shipped_show(name, shows):
    """The shipped show the learner's name stands for: the same name, or the one show whose name
    begins with it as a whole word ("Core IM" for "Core IM | Internal Medicine Podcast"); None
    when there is none or more than one."""
    k = show_key(name)
    same = [s for s in shows if show_key(s["name"]) == k]
    if same:
        return same[0]
    starts = [
        s
        for s in shows
        if show_key(s["name"]).startswith(k)
        and not show_key(s["name"])[len(k) : len(k) + 1].isalnum()
    ]
    return starts[0] if len(starts) == 1 else None


def readable(show):
    return bool(show.get("feed")) and show.get("feed_checked", True) is not False


def name_areas(text, data):
    """The shipped list's areas whose words begin a word of `text` (a domain's name, a topic's
    label), in the list's order."""
    return [
        a
        for a, words in data["areas"].items()
        if re.search(
            r"(?<![^\W_])(?:%s)" % "|".join(re.escape(w.casefold()) for w in words),
            text.casefold(),
        )
    ]


def thin_coverage(st, name, data=None):
    """For a block that starts on the domain called `name`: {"area", "shows"} when fewer than
    THIN_COVERAGE shows of the list cover its field (the shows of its area with a feed, less the
    ones the learner avoids); None otherwise, with listening off, and for a domain in no area of
    its own (the general area is well covered)."""
    if not listening_on(st) or not name:
        return None
    data = data or shipped_shows()
    areas = [a for a in name_areas(name, data) if a != data["general_area"]]
    if not areas:
        return None
    src = podcast_sources(st["profile"].get("podcast_sources"), "profile.podcast_sources")
    avoided = {show_key(n) for n in src["avoid"]}
    avoided |= {
        show_key(s["name"]) for s in (shipped_show(n, data["shows"]) for n in src["avoid"]) if s
    }
    count = sum(
        1
        for s in data["shows"]
        if s["area"] in areas and readable(s) and show_key(s["name"]) not in avoided
    )
    return {"area": areas[0], "shows": count} if count < THIN_COVERAGE else None
