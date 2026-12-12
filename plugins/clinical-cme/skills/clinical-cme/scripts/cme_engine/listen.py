# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The Listening section's episodes (issue #238): which items of a graded round get an episode,
and the episode of each, matched by keywords against the episode index."""

import base64
import gzip
import json
import os
import re
import zlib

from .constants import (
    LISTEN_INDEX_FILE,
    LISTEN_LEAD,
    LISTEN_MINUTES,
    LISTEN_PICKS,
    LISTEN_PICKS_FILE,
    LISTEN_RUNGS,
    LISTEN_SNAPSHOT,
    LISTEN_URL,
)
from .lint import listening_topics
from .podcasts import show_key
from .round_text import key_id
from .scheduling import adjusted_item_mastery
from .usage import listening_status
from .utilities import CmeError, die, load_json, read_text, save_json
from .work import KIT_FOR, ROUND_FILE, current_ledger, in_work, work_info

# ---------------------------------------------------------------- the listening picks (issue #238)
#
# The index is built outside the round (the repo's weekly job, episode_index.py) and published as
# one file; the examiner downloads it into the work folder as LISTEN_INDEX_FILE, and the engine
# reads it there: the engine never goes to the network. Without it the snapshot shipped in
# templates/ is read (the newest episodes of each show, titles only, as plain text). Both have
# the same form: JSON lines (the index gzip-compressed), a header {"built", "shows": [{"name",
# "area", "apple", …}], …} and one list per episode, [show, date, minutes, title, guid, link,
# apple, description].
#
# A pick is found by a ladder of keywords, most specific first (the owner's rule): the gap the
# learner showed (`specific`, written after grading), the topic (`topic`, the kit's `names:`) and
# the broad field (`broad`, the kit's `broad:`). The first rung with an episode gives the pick.

SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates", LISTEN_SNAPSHOT
)
RUNGS = LISTEN_RUNGS
SHOW, DATE, MINUTES, TITLE, GUID, LINK, APPLE, DESCRIPTION = range(8)
SHORT_WORD = 4  # a keyword this short is a whole word (SAB is not the start of "sabbatical")

# British and American spelling, folded in the keyword's pattern so that the index is searched
# as written: each side of a pair finds the other
_SPELLING = (
    (r"(?:re|er)\b", r"(?:re|er)"),  # litre, fibre, titre
    (r"ou?r\b", r"ou?r"),  # tumour, colour
    (r"sul(?:ph|f)", r"sul(?:ph|f)"),  # sulphonylurea
    (r"i[sz](?=[aei])", r"i[sz]"),  # randomised, catheterisation
    (r"ae|oe|e", r"(?:ae|oe|e)"),  # anaemia, oedema, haem-, paed-
)
_SPELLING_RE = re.compile("|".join("(%s)" % a for a, _ in _SPELLING))


def _plain(word):
    return " ".join(re.sub(r"[-‐‑–/]", " ", str(word).casefold()).split())


def keyword_pattern(word):
    """The regular expression source of one keyword, for text in lower case: at the start of a
    word (so a plural or a longer form counts; a keyword of up to SHORT_WORD letters is a whole
    word), spaces and hyphens alike, British or American spelling alike."""
    w = _plain(word)
    out, at = [], 0
    for m in _SPELLING_RE.finditer(w):
        out.append(re.escape(w[at : m.start()]))
        out.append(_SPELLING[m.lastindex - 1][1])
        at = m.end()
    out.append(re.escape(w[at:]))
    body = "".join(out).replace(r"\ ", r"[\s\-‐‑–/]+")
    return r"(?<![^\W_])" + body + (r"(?![^\W_])" if len(w) <= SHORT_WORD else "")


def keyword_anchor(word):
    """The longest run of letters of a keyword that every spelling of it holds (no space, no
    letter a spelling changes): a text without it cannot hold the keyword, which is how most
    episodes are passed over without running the pattern."""
    w = _plain(word)
    runs, at = [], 0
    for m in _SPELLING_RE.finditer(w):
        runs.append(w[at : m.start()])
        at = m.end()
    runs.append(w[at:])
    return max((p for r in runs for p in r.split(" ")), key=len)


def split_words(text):
    """The keywords of one rung as written, separated by ';' (or new lines)."""
    return [n for n in (" ".join(x.split()) for x in re.split(r"[;\n]", text or "")) if n]


class Rung:
    """One rung's keywords, ready to be looked for in lower-case text."""

    def __init__(self, words):
        self.words = [w for w in words or [] if _plain(w)]
        self.anchors = sorted({keyword_anchor(w) for w in self.words})
        self.pattern = re.compile("|".join(keyword_pattern(w) for w in self.words) or "(?!)")

    def __bool__(self):
        return bool(self.words)

    def where(self, title, description):
        """Where the keywords are found in an episode: 0 its title, 1 the first LISTEN_LEAD
        characters of its description, 2 further down; None when nowhere."""
        if not any(a in title or a in description for a in self.anchors):
            return None
        if self.pattern.search(title):
            return 0
        m = self.pattern.search(description)
        return None if not m else 1 if m.start() < LISTEN_LEAD else 2


def read_index(path):
    """(header, rows) of an index file (gzip-compressed, or plain text as the shipped snapshot
    is); stops on a file that is not one."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        lines = data.decode("utf-8").splitlines()
        header = json.loads(lines[0])
        rows = [json.loads(line) for line in lines[1:] if line.strip()]
    except (OSError, ValueError, EOFError, IndexError, zlib.error) as e:
        die("%s is not a readable episode index: %s" % (path, e))
    if (
        not isinstance(header, dict)
        or header.get("kind") != "episode_index"
        or not isinstance(header.get("shows"), list)
    ):
        die("%s is not an episode index" % path)
    return header, rows


def round_index(work):
    """The index a round's picks come from: (header, rows, source). The file the examiner
    downloaded into the work folder; failing that (not there, or not readable) the snapshot
    shipped with the skill."""
    path = in_work(work, LISTEN_INDEX_FILE)
    if path:
        try:
            return read_index(path) + ("index",)
        except CmeError:
            pass  # a download that did not arrive whole is no reason to give no episode
    return read_index(SNAPSHOT_PATH) + ("snapshot",)


def any_app_link(apple_show, guid):
    """The link that opens an episode in whichever podcast app the listener has (pod.link): the
    show's Apple id and the feed's identifier of the episode, base64url without padding."""
    code = base64.urlsafe_b64encode(guid.encode("utf-8")).decode("ascii").rstrip("=")
    return "https://pod.link/%s/episode/%s" % (apple_show, code)


# How good a match is, best first (issue #238): the rung, then where its keywords were found. An
# episode titled on the topic comes before one that only mentions the gap far down its notes.
MATCH_ORDER = (
    ("specific", 0),
    ("specific", 1),
    ("topic", 0),
    ("specific", 2),
    ("topic", 1),
    ("topic", 2),
    ("broad", 0),
    ("broad", 1),
    ("broad", 2),
)
FOCUSED_TITLE = 4  # a title of up to this many words more than twice the keyword's is about it


def lowered(rows):
    """Each episode's title and description in lower case, once for all of a round's ladders."""
    return [(r[TITLE].lower(), (r[DESCRIPTION] or "").lower()) for r in rows]


def match_episodes(header, rows, ladder, trusted=(), avoid=(), taken=(), low=None):
    """The episodes for one ladder {"specific": [words], "topic": [words], "broad": [words]}:
    (rung, [episode, …] best first, tried). An episode is on the specific rung with one of its
    words and one of the topic's (a gap's words alone, "treatment duration", fit any disease),
    on the topic rung with one of the topic's words, on the broad rung with one of the broad
    field's. Best first by MATCH_ORDER; among specific matches, the topic in the title before the
    topic in the notes; then the learner's trusted shows; then a title that is
    about the keyword rather than a list of an episode's parts; then an episode whose length is
    known; then the newest. Episodes of 5 to 120 minutes (or of unknown length), not of an
    avoided show, not in `taken` ((show, title) pairs already given this round), and with a
    link to give. `rung`: the best episode's (None with no episode); `tried`: the rungs that had
    words, in order."""
    shows = header["shows"]
    names = [s.get("name") or "" for s in shows]
    trusted_at = {i for i, n in enumerate(names) if _listed(n, trusted)}
    avoid_at = {i for i, n in enumerate(names) if _listed(n, avoid)}
    rung = {r: Rung(ladder.get(r)) for r in RUNGS}
    words = max([len(_plain(w).split()) for r in RUNGS for w in rung[r].words] or [1])
    low = low or lowered(rows)
    found = []
    for n, row in enumerate(rows):
        at, minutes = row[SHOW], row[MINUTES]
        if at in avoid_at or (names[at], row[TITLE]) in taken:
            continue
        if minutes is not None and not LISTEN_MINUTES[0] <= minutes <= LISTEN_MINUTES[1]:
            continue
        title, description = low[n]
        topic = rung["topic"].where(title, description) if rung["topic"] else None
        hit = None
        if rung["specific"] and (topic is not None or not rung["topic"]):
            level = rung["specific"].where(title, description)
            if level is not None:
                hit = ("specific", level)
        if topic is not None and (
            hit is None or MATCH_ORDER.index(("topic", topic)) < MATCH_ORDER.index(hit)
        ):
            hit = ("topic", topic)
        if hit is None and rung["broad"]:
            level = rung["broad"].where(title, description)
            if level is not None:
                hit = ("broad", level)
        if hit is None:
            continue
        episode = _episode(shows[at], row, *hit)
        if episode:
            listed = hit[1] == 0 and len(title.split()) > 2 * words + FOCUSED_TITLE
            order = (
                MATCH_ORDER.index(hit),
                # the gap's words found equally well: the episode titled on the topic first (a
                # literature round-up names many topics in its notes)
                topic if hit[0] == "specific" and topic is not None else 0,
                at not in trusted_at,
                listed,
                minutes is None,
                _newest(row[DATE]),
                n,
            )
            found.append((order, episode))
    found.sort(key=lambda x: x[0])
    tried = [r for r in RUNGS if rung[r]]
    return (found[0][1]["rung"] if found else None), [e for _, e in found], tried


def _listed(name, listed):
    """Whether an index show is one the learner named: the same name, or the shipped show their
    name stands for ("Core IM" for "Core IM | Internal Medicine Podcast")."""
    k = show_key(name)
    for n in listed:
        nk = show_key(n)
        if nk == k or (k.startswith(nk) and not k[len(nk) : len(nk) + 1].isalnum()):
            return True
    return False


def _newest(date):
    digits = re.sub(r"\D", "", date or "")
    return -int(digits) if digits else 0


def _episode(show, row, rung, level):
    """One episode as a pick gives it, or None when the index has no link for it. `link`: the
    any-app link (the show's Apple id and the episode's identifier), failing that the episode's
    own page, failing that its Apple Podcasts page; `apple`: that page, when the index has it."""
    apple = str(row[APPLE] or "").split("&uo=")[0] or None
    if apple and apple.isdigit():  # the snapshot keeps the episode's Apple id only
        apple = (
            "https://podcasts.apple.com/podcast/id%s?i=%s" % (show["apple"], apple)
            if show.get("apple")
            else None
        )
    if show.get("apple") and row[GUID]:
        link = any_app_link(show["apple"], row[GUID])
    else:
        link = row[LINK] if re.match(r"https?://", row[LINK] or "") else apple
    if not link:
        return None
    return {
        "show": show.get("name"),
        "title": row[TITLE],
        "minutes": row[MINUTES],
        "date": row[DATE],
        "rung": rung,
        "segment": level > 0,
        "apple": apple,
        "link": link,
    }


# ---- which items get an episode


def provisional_mastery(item):
    """An item's score while its `mastery` is still to be written (the examiner writes it with the
    gap summary, and the episodes are matched before that): an MCQ's from `correct`, another
    item's from its rubric marks, 0 to 5; None when it is not marked either."""
    if item.get("mastery") is not None:
        return item["mastery"]
    if item.get("type") == "mcq":
        return None if item.get("correct") is None else 5.0 if item["correct"] else 0.0
    marks = [e.get("mark") for e in item.get("rubric") or [] if isinstance(e, dict)]
    worth = {"hit": 1.0, "partial": 0.5, "missed": 0.0}
    if not marks or any(m not in worth for m in marks):
        return None
    return 5.0 * sum(worth[m] for m in marks) / len(marks)


def listening_problems(items, limit=LISTEN_PICKS):
    """The items of a graded round that get an episode, the learner's biggest problem first
    (the owner's rule, issue #238): a confident error, then the lowest score, then the case
    before a question, then the round's order; up to `limit`. Each (key, item). An item that
    is not marked yet is passed over."""
    ranked = []
    for n, it in enumerate(items or []):
        if not isinstance(it, dict) or not it.get("key"):
            continue
        try:
            score = provisional_mastery(it)
            if score is None:
                continue
            mastery, confident_error = adjusted_item_mastery(dict(it, mastery=score))
        except (TypeError, ValueError):
            continue
        ranked.append(((not confident_error, mastery, it.get("type") != "case", n), it))
    return [(key_id(it["key"]), it) for _, it in sorted(ranked, key=lambda x: x[0])[:limit]]


def kit_ladders(work):
    """The topic and broad keywords each item's kit line gives: {key: {"topic": […], "broad":
    […]}} ("Q1", …, "case"), from the kits' Listening sections in the work folder."""
    out = {}
    for kit in KIT_FOR.values():
        path = in_work(work, kit)
        topics = listening_topics(read_text(path)) if path else None
        for key, t in (topics or {}).items():
            out[key] = {"topic": split_words(t.get("names")), "broad": split_words(t.get("broad"))}
    return out


def _keyed(values, flag):
    """{key: [words]} from repeated `KEY=words; words` options."""
    out = {}
    for v in values or []:
        key, sep, words = v.partition("=")
        key = key_id(key)
        if not sep or not key or not split_words(words):
            die("%s takes KEY=words separated by ';' (Q2=inoculum effect; cefazolin)" % flag)
        out[key] = split_words(words)
    return out


def cmd_listen_match(args):
    """The Listening section's episodes for a graded round (references/listening.md). Without
    `--specific`: the items that get an episode and their kit keywords. With it: the picks,
    also written to the work folder for `save`."""
    work = args.work
    path = in_work(work, ROUND_FILE)
    rnd = load_json(path) if path else None
    if not isinstance(rnd, dict) or not rnd.get("items"):
        die("listen-match reads the graded items of %s: grade the round first" % ROUND_FILE)
    problems = listening_problems(rnd["items"])
    if not problems:
        die(
            "no marked item in %s (each needs its key and its marks: mark the round first)"
            % ROUND_FILE
        )
    ladders = kit_ladders(work)
    given = {
        "specific": _keyed(args.specific, "--specific"),
        "topic": _keyed(args.topic, "--topic"),
        "broad": _keyed(args.broad, "--broad"),
    }
    keys = [k for k, _ in problems]
    stray = sorted({k for words in given.values() for k in words} - set(keys))
    if stray:
        die("no episode is picked for %s: the items are %s" % (", ".join(stray), ", ".join(keys)))
    todo = []
    for key, it in problems:
        ladder = dict(ladders.get(key) or {"topic": [], "broad": []})
        for rung in RUNGS:
            if key in given[rung]:
                ladder[rung] = given[rung][key]
        todo.append(
            {
                "key": key,
                "topic": it.get("topic"),
                "label": it.get("label"),
                "words": {r: ladder.get(r) or [] for r in RUNGS},
            }
        )
    if not args.specific:
        print(
            json.dumps(
                {
                    "ok": True,
                    "items": todo,
                    "index": LISTEN_URL,
                    "then": "listen-match --work %s --specific 'KEY=the gap in keywords; …' for "
                    "each item (and --topic or --broad 'KEY=…' where an item has none)" % work,
                },
                ensure_ascii=False,
            )
        )
        return
    header, rows, source = round_index(work)
    low = lowered(rows)
    sources = round_sources(work)
    picks, none, taken = [], [], set()
    for t in todo:
        rung, episodes, tried = match_episodes(
            header, rows, t["words"], sources["trusted"], sources["avoid"], taken, low
        )
        if not episodes:
            none.append({"key": t["key"], "tried": tried})
            continue
        best = episodes[0]
        taken.add((best["show"], best["title"]))
        picks.append(dict({"key": t["key"], "topic": t["topic"], "label": t["label"]}, **best))
    save_json({"picks": picks}, os.path.join(work, LISTEN_PICKS_FILE))
    out = {
        "ok": True,
        "picks": picks,
        "none": none,
        "index": {"source": source, "built": header.get("built"), "episodes": len(rows)},
    }
    if source == "snapshot":
        out["note"] = (
            "the full index was not in the work folder: these come from the list shipped with "
            "the skill (the newest episodes of each show, by title), built %s; say so in the "
            "section" % header.get("built")
        )
    print(json.dumps(out, ensure_ascii=False))


def round_sources(work):
    """The learner's trusted and avoided shows, from the ledger as the work folder has it; a
    folder without one (a kit tried alone) reads as no sources."""
    try:
        st, _ = current_ledger(work, work_info(work))
    except CmeError:
        return {"trusted": [], "avoid": []}
    return listening_status(st)
