# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The Listening section's episodes (issues #238, #751): which items of a graded round get
episodes, the shortlist of episodes for each point that mattered, the examiner's choice among
them, and what the learner said of each episode afterwards."""

import base64
import gzip
import json
import math
import os
import re
import zlib

from .constants import (
    DONE_REST_DAYS,
    LISTEN_ABOUT,
    LISTEN_BAR_MIN,
    LISTEN_CASES_MAX,
    LISTEN_EACH,
    LISTEN_FOCI,
    LISTEN_INDEX_FILE,
    LISTEN_LEAD,
    LISTEN_NEAR,
    LISTEN_NOTES,
    LISTEN_PICKS_FILE,
    LISTEN_REPLAY_MAX,
    LISTEN_SHORTLIST,
    LISTEN_SNAPSHOT,
    LISTEN_URL,
    LISTEN_VERDICTS,
    LISTEN_WIDE,
)
from .layout import PAGE_PATH
from .lint import listening_topics
from .page import page_lists
from .podcasts import show_key
from .round_text import focus_id, key_id
from .rubric import element_marked, elements_counted
from .scheduling import adjusted_item_mastery
from .usage import listening_status
from .utilities import (
    CmeError,
    die,
    iso,
    load_json,
    load_json_arg,
    parse_date,
    read_text,
    save_json,
    today_from,
)
from .work import KIT_FOR, ROUND_FILE, current_ledger, in_work, store_file, work_info

# ---------------------------------------------------------------- the listening picks (issues #238, #751)
#
# The index is built outside the round (the repo's weekly job, episode_index.py) and published as
# one file; the examiner downloads it into the work folder as LISTEN_INDEX_FILE, and the engine
# reads it there: the engine never goes to the network. Without it the snapshot shipped in
# templates/ is read (the newest episodes of each show, titles only, as plain text). Both have
# the same form: JSON lines (the index gzip-compressed), a header {"built", "shows": [{"name",
# "area", "apple", "kind", …}], …} and one list per episode, [show, date, minutes, title, guid,
# link, apple, description].
#
# An episode is looked for per focus: one point of an item that mattered (issue #751), given as
# its `core` (the one entity an episode has to be about: a disease, a drug, a trial; with its
# other names), its `points` (what the episode should cover: the decision the item turns on, what
# the learner missed) and its `broad` field (for when no episode is on the entity). The engine
# lists the best few episodes (shortlist) and the examiner, who knows the item, chooses up to three
# or none (issue #815): the same index and the same keywords give the same list, and no link is typed.
#
# How well an episode fits (0 to 1): where its text holds the entity (the title, the opening
# lines, the notes), times how many of the points it covers, a rarer keyword counting for more.
# An episode that only holds the broad field's words fits little; one that lists many subjects
# (a round-up) fits less; an episode of a show that summarises a journal's issue (a digest) comes
# after every other. Length is no part of it: a short episode on the point is as good as a long
# one.

SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates", LISTEN_SNAPSHOT
)
SHOW, DATE, MINUTES, TITLE, GUID, LINK, APPLE, DESCRIPTION = range(8)
SHORT_WORD = 4  # a keyword this short is a whole word (SAB is not the start of "sabbatical")
FOCUS_PARTS = ("core", "points", "broad")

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
# One medicine under its British or international name and its American one: a keyword that
# holds either finds both (most of the indexed shows are American)
_SAME_NAMES = (
    ("paracetamol", "acetaminophen"),
    ("adrenaline", "epinephrine"),
    ("noradrenaline", "norepinephrine"),
    ("pethidine", "meperidine"),
    ("salbutamol", "albuterol"),
    ("frusemide", "furosemide"),
    ("lignocaine", "lidocaine"),
    ("glyceryl trinitrate", "nitroglycerin"),
    ("rifampicin", "rifampin"),
    ("ciclosporin", "cyclosporine"),
    ("suxamethonium", "succinylcholine"),
    ("aciclovir", "acyclovir"),
    ("hydroxycarbamide", "hydroxyurea"),
    ("isoprenaline", "isoproterenol"),
    ("glibenclamide", "glyburide"),
    ("mesalazine", "mesalamine"),
    ("torasemide", "torsemide"),
    ("chlorphenamine", "chlorpheniramine"),
    ("benzylpenicillin", "penicillin g"),
    ("phenobarbitone", "phenobarbital"),
    ("beclometasone", "beclomethasone"),
    ("colestyramine", "cholestyramine"),
    ("cefalexin", "cephalexin"),
    ("co trimoxazole", "trimethoprim sulfamethoxazole"),
    ("co amoxiclav", "amoxicillin clavulanate"),
)
_HYPHEN = "\x02"  # a hyphen of a keyword: in an episode's text a hyphen, a space or nothing
_GAP = r"[\s\-‐‑–/]"
# fmt: off
_STOP = frozenset((
    "a", "an", "and", "at", "by", "for", "in", "of", "on", "or", "the", "to", "vs", "with", "after",
))
# fmt: on


def _plain(word):
    return " ".join(re.sub(r"[-‐‑–/]", " ", str(word).casefold()).split())


def _marked(word):
    """A keyword in lower case with its hyphens marked (non-invasive is also written
    noninvasive and non invasive) and a slash as a space."""
    w = re.sub(r"\s*[-‐‑–]\s*", _HYPHEN, str(word).casefold().replace("/", " "))
    return " ".join(w.split()).strip(_HYPHEN + " ")


def _end(word):
    """What may not follow a keyword in the text, as the pattern's last part. A keyword is the
    start of a word ("" here: a plural or a longer form counts), but
    - one of up to SHORT_WORD letters is a whole word (SAB, TB);
    - a last digit is not followed by another ("stage 3" finds 3a and not 30);
    - of several words, a last one of one or two letters is not followed by a letter ("group A"
      is not "group and", "vitamin D" finds D3 and not "vitamin deficiency"), and a roman
      numeral of two or more by nothing but one letter a to c ("class II" finds IIa, not III)."""
    w = _plain(word)
    if len(w) <= SHORT_WORD:
        return r"(?![^\W_])"
    words = re.split("[ %s]" % _HYPHEN, w)
    if words[-1][-1:].isdigit():
        return r"(?!\d)"
    if re.fullmatch("[ivx]{2,}", words[-1]):
        return r"(?![a-c]?[^\W_a-c]|[a-c]{2})"
    if len(words) > 1 and len(words[-1]) <= 2:
        return r"(?![^\W\d_])"
    return ""


def begins_word(word):
    """Whether a full-text search may read the keyword's last word as the start of one (its
    prefix search): where the pattern leaves it open, or shuts out only another digit."""
    return _end(word) in ("", r"(?!\d)")


def keyword_pattern(word, joined=False):
    """The regular expression source of one keyword, for text in lower case: at the start of a
    word (so a plural or a longer form counts, but for a short last word or a number: `_end`),
    spaces and hyphens alike, British or American spelling alike. `joined`: a hyphen of
    the keyword may also be nothing in the text (non-invasive finds noninvasive)."""
    w = _marked(word) if joined else _plain(word)
    out, at = [], 0
    for m in _SPELLING_RE.finditer(w):
        out.append(re.escape(w[at : m.start()]))
        out.append(_SPELLING[m.lastindex - 1][1])
        at = m.end()
    out.append(re.escape(w[at:]))
    body = "".join(out).replace(r"\ ", _GAP + "+").replace(re.escape(_HYPHEN), _GAP + "*")
    return r"(?<![^\W_])" + body + _end(word)


def keyword_anchor(word, joined=False):
    """The longest run of letters of a keyword that every spelling of it holds (no space, no
    hyphen, no letter a spelling changes): a text without it cannot hold the keyword, which is
    how most episodes are passed over without running the pattern."""
    w = _marked(word) if joined else _plain(word)
    runs, at = [], 0
    for m in _SPELLING_RE.finditer(w):
        runs.append(w[at : m.start()])
        at = m.end()
    runs.append(w[at:])
    return max((p for r in runs for p in re.split("[ %s]" % _HYPHEN, r)), key=len)


# An inflection the matching looks past (issue #552), the longest first. The database's index
# stems its words, so it finds "widget" for "widgets"; the check after it reads the keyword at the
# start of a word, and would drop the passage. A keyword's last word is read by its forms instead,
# so that the two agree on the forms a checker writes most (a plural, -ing, -ed).
INFLECTIONS = ("ies", "ing", "ed", "es", "s")
NOT_INFLECTED = ("ss", "us", "is")  # "fibrosis", "plexus", "abscess": the word itself
BRITISH_RE = re.compile(r"[^aeiour]r$")  # "centr-es", "titr-ed": the e is the word's own


def keyword_forms(word):
    """The forms a keyword is looked for by (each at the start of a word, as `Rung` reads it):
    its last word without the first INFLECTIONS ending whose removal leaves more than SHORT_WORD
    letters ("widgets" → "widget", "glimmering" → "glimmer"); as written when the word has none,
    ends in NOT_INFLECTED, or would be left short.
    - -ies leaves its i ("studies" → "studi", which finds "studied"), and the -y form counts too
      ("study"; a whole word when short: "bodies" → "body").
    - -es or -ed after a consonant other than r, then r, loses only its s or d ("centres" →
      "centre"), so that the British -re still reads as -er too; a doubled r is no -re
      ("referred" → "referr", which finds "referral").
    - A root that would end in -is- or -iz- ("randomis-ed") stops before its s or z: the
      matching reads either spelling there only before a vowel, which the ending was.
    A form can be broader than the index's own stem (a root shorter than it, the spelling
    fold): in the database it then counts only in a passage another keyword fetched (#379)."""
    head, last = re.match(r"(.*[ %s])?(.*)" % _HYPHEN, _plain(word), re.S).groups()
    forms = [last]
    if not last.endswith(NOT_INFLECTED):
        for end in INFLECTIONS:
            if last.endswith(end):
                root = last[: -len(end)] + ("i" if end == "ies" else "")
                root += "e" if end in ("es", "ed") and BRITISH_RE.search(root) else ""
                root = root[:-1] if root.endswith(("is", "iz")) else root
                if len(root) > SHORT_WORD:
                    forms = [root]
                    break
        if last.endswith("ies") and len(last) > 5:
            forms.append(last[:-3] + "y")
    return [(head or "") + f for f in forms]


def same_names(word):
    """A keyword and what it reads with each medicine's other name in its place."""
    w, out = _plain(word), [word]
    for pair in _SAME_NAMES:
        for mine, other in (pair, pair[::-1]):
            if re.search(r"(?<![^\W_])%s(?![^\W_])" % re.escape(mine), w):
                out.append(re.sub(r"(?<![^\W_])%s(?![^\W_])" % re.escape(mine), other, w))
    return out


def split_words(text):
    """The keywords of one field as written, separated by ';' (or new lines)."""
    return [n for n in (" ".join(x.split()) for x in re.split(r"[;\n]", text or "")) if n]


def _level(at):
    return 1 if at < LISTEN_LEAD else 2


class Rung:
    """A set of keywords, ready to be looked for in lower-case text, any one of them (the
    evidence ladder's reading of a claim's keywords, evidence.py)."""

    def __init__(self, words):
        self.words = [w for w in words or [] if _plain(w)]
        self.anchors = sorted({keyword_anchor(w) for w in self.words})
        self.pattern = re.compile("|".join(keyword_pattern(w) for w in self.words) or "(?!)")

    def __bool__(self):
        return bool(self.words)

    def where(self, title, description):
        """Where the keywords are found in a text: 0 its title, 1 the first LISTEN_LEAD
        characters of its description, 2 further down; None when nowhere."""
        if not any(a in title or a in description for a in self.anchors):
            return None
        if self.pattern.search(title):
            return 0
        m = self.pattern.search(description)
        return None if not m else _level(m.start())


class Keyword:
    """One keyword, ready to be looked for in lower-case text: as written (either spelling, a
    medicine under either name, its last word in its other forms: `keyword_forms`) or, for a
    keyword of several words, all of its words in the title or close together in the
    description."""

    def __init__(self, word, whole=False):
        self.word = word
        names = same_names(word)
        forms = [f for n in names for f in keyword_forms(_marked(n))]
        self.pattern = re.compile("|".join(keyword_pattern(f, True) for f in forms))
        self.anchors = tuple(sorted({keyword_anchor(f, True) for f in forms}))
        parts = [p for p in re.split("[ %s]" % _HYPHEN, _marked(word)) if p and p not in _STOP]
        self.parts = (
            [Keyword(p, True) for p in parts]
            if not whole and len(names) == 1 and len(parts) > 1
            else []
        )

    def where(self, title, description, both=None):
        """Where the keyword is found in an episode: 0 its title, 1 the first LISTEN_LEAD
        characters of its description, 2 further down; None when nowhere."""
        both = title + "\n" + description if both is None else both
        if any(a in both for a in self.anchors):
            if self.pattern.search(title):
                return 0
            m = self.pattern.search(description)
            if m:
                return _level(m.start())
        if not self.parts or not all(any(a in both for a in p.anchors) for p in self.parts):
            return None
        if all(p.pattern.search(title) for p in self.parts):
            return 0
        for m in self.parts[0].pattern.finditer(description):
            near = description[max(0, m.start() - LISTEN_NEAR) : m.end() + LISTEN_NEAR]
            if all(p.pattern.search(near) for p in self.parts[1:]):
                return _level(m.start())
        return None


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
    """The index a round's episodes come from: (header, rows, source). The file the examiner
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


# ---- round-ups and digests

# A title that says the episode goes through several subjects: named so, or a list of them
ROUNDUP_RE = re.compile(
    r",\s*and more\b|\band more\W*$|\bhot ?cakes\b|\bdigest\b|\btop (?:\w+ ){0,4}papers\b"
    r"|\bquick hits\b|\brecap\b|\byear in review\b|\brapid fire\b|\bround-?up\b",
    re.I,
)
# fmt: off
_ISSUE_WORDS = frozenset((
    "episode", "issue", "week", "weekly", "podcast", "part", "number", "the", "for", "and", "vol",
    "volume", "edition", "bonus", "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
    "sept", "oct", "nov", "dec", "january", "february", "march", "april", "june", "july", "august",
    "september", "october", "november", "december",
))
# fmt: on
DIGEST_SHARE = 0.6  # a show this much of whose episodes are round-ups is a digest
DIGEST_MIN = 10  # of at least this many episodes


def roundup_title(title, show=""):
    """Whether an episode's title says it goes through several subjects (a round-up): it says
    so ("…, and more", "Hotcakes", "Recap"), it lists them (two semicolons, four commas), or it
    names no subject at all, only the show, a date or a number ("June 6 2017 Issue")."""
    if ROUNDUP_RE.search(title) or title.count(";") >= 2 or title.count(",") >= 4:
        return True
    own = set(re.findall(r"[^\W\d_]+", show.casefold()))
    words = re.findall(r"[^\W\d_]+", title.casefold())
    return not [w for w in words if len(w) > 2 and w not in own and w not in _ISSUE_WORDS]


def digest_shows(header, rows):
    """The shows (positions in the header) that are digests: summaries of a journal's issue or
    of a week's papers, whose every episode goes through several subjects. A show the list
    gives a `kind` is taken at its word ("digest" or not); any other is one when DIGEST_SHARE
    of its episodes, of at least DIGEST_MIN, are round-ups by their titles."""
    shows = header["shows"]
    out = {i for i, s in enumerate(shows) if s.get("kind") == "digest"}
    said = {i for i, s in enumerate(shows) if s.get("kind")}
    total, listed = {}, {}
    for r in rows:
        at = r[SHOW]
        if at in said or not 0 <= at < len(shows):
            continue
        total[at] = total.get(at, 0) + 1
        if roundup_title(r[TITLE], shows[at].get("name") or ""):
            listed[at] = listed.get(at, 0) + 1
    for at, n in total.items():
        if n >= DIGEST_MIN and listed.get(at, 0) >= DIGEST_SHARE * n:
            out.add(at)
    return out


# ---- the shortlist of a focus


class Episodes:
    """An episode index read for matching: its rows, each episode's text in lower case, the
    shows that are digests, and where each keyword asked for was found (kept, since the foci of
    a round share keywords)."""

    def __init__(self, header, rows, source="index"):
        self.header, self.rows, self.source = header, rows, source
        self.shows = header["shows"]
        self.names = [s.get("name") or "" for s in self.shows]
        self.text = []
        for r in rows:
            title, description = r[TITLE].lower(), (r[DESCRIPTION] or "").lower()
            self.text.append((title, description, title + "\n" + description))
        self.digests = digest_shows(header, rows)
        built = re.match(r"\d{4}", str(header.get("built") or ""))
        self.year = int(built.group(0)) if built else None
        self._found = {}

    def found(self, word):
        """{episode: where the keyword is found in it} (Keyword.where), over the whole index."""
        got = self._found.get(word)
        if got is None:
            k, got = Keyword(word), {}
            for n, (title, description, both) in enumerate(self.text):
                at = k.where(title, description, both)
                if at is not None:
                    got[n] = at
            self._found[word] = got
        return got

    def info(self):
        return {
            "source": self.source,
            "built": self.header.get("built"),
            "episodes": len(self.rows),
        }


CORE_AT = (1.0, 0.6, 0.3)  # the entity in the title, in the opening lines, further down
POINT_AT = (1.0, 0.85, 0.7)  # a point covered, by where it is said
ALONE = 0.55  # of an episode on the entity that covers none of the points
NO_POINTS = 0.5  # the share taken as covered when the focus names no point to cover
BROAD = 0.25  # of an episode that holds only the broad field's words
ROUNDUP = 0.6  # of an episode that goes through several subjects
ON = ("title", "lead", "notes")
OLDER = (0.02, 10)  # an episode loses this much a year of age, up to this many years
UNDATED = 0.9
ABOUT_IT = 0.1  # how much of an episode's place a title that is mostly the entity is worth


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


# fmt: off
_SMALL_WORDS = frozenset((
    "about", "all", "are", "before", "beyond", "can", "does", "every", "from", "how", "into",
    "its", "know", "more", "need", "new", "not", "our", "should", "that", "their", "this",
    "update", "updates", "versus", "what", "when", "which", "who", "why", "with", "without",
    "you", "your", "live", "approach", "management", "review",
))
# fmt: on
_GUEST_RE = re.compile(r"\bwith (?:drs?|prof|professor)\b.*$")


def _title_words(title, show):
    """How many words an episode's title has that say what it is about: not the show's own,
    not a guest's name, not a number, not a small word."""
    own = set(re.findall(r"[^\W\d_]+", show.casefold()))
    words = re.findall(r"[^\W\d_]+", _GUEST_RE.sub("", title.casefold()))
    skip = _ISSUE_WORDS | _SMALL_WORDS | _STOP
    return len([w for w in words if len(w) > 2 and w not in own and w not in skip])


def _same_episode(title):
    """An episode's title without the mark of a repeat ("REBOOT: #471 Iron Deficiency Anemia")."""
    return " ".join(
        re.sub(r"^\W*(?:reboot|rebroadcast|replay|encore)\b\W*", "", title.lower()).split()
    )


def shortlist(
    episodes, focus, avoid=(), trusted=(), taken=(), standing=None, limit=LISTEN_SHORTLIST
):
    """The best episodes for one focus {"core": [words], "points": [words], "broad": [words]}:
    (episodes best first, at most `limit`; {"dead": the keywords no episode holds, "wide": those
    more than LISTEN_WIDE episodes hold}). An episode is listed when it holds one of the core
    words or, failing that, one of the broad field's; the points' words alone list nothing (a
    point's words, "treatment duration", fit any disease). Best first: an episode of a show
    that is no digest, then the fit (see the section's head) times the show's standing with the
    learner (`standing`: {show: factor}, from their verdicts), a little for a newer episode and
    a little for a title that is mostly the entity (the episode on it, not one that brings it
    into another subject); then a show the learner trusts, then the newest. Never an episode of an
    avoided show, one in `taken` ((show, title) pairs: marked as done lately, or judged weak or
    wrong), one without a link, or the same episode twice (a repeat is the episode)."""
    names, rows = episodes.names, episodes.rows
    trusted_at = {i for i, n in enumerate(names) if _listed(n, trusted)}
    avoid_at = {i for i, n in enumerate(names) if _listed(n, avoid)}
    taken = {(show_key(s), t) for s, t in taken}
    found = {part: {w: episodes.found(w) for w in focus.get(part) or []} for part in FOCUS_PARTS}
    counts = {w: len(at) for part in FOCUS_PARTS for w, at in found[part].items()}
    weight = {
        w: math.log(1 + len(rows) / (1.0 + len(at))) for w, at in found["points"].items() if at
    }
    all_points = sum(weight.values())

    def best(part):
        out = {}
        for at in found[part].values():
            for n, level in at.items():
                if level < out.get(n, 3):
                    out[n] = level
        return out

    core, broad = best("core"), best("broad")
    ranked = []
    for n in set(core) | set(broad):
        row = rows[n]
        show = row[SHOW]
        if show in avoid_at or (show_key(names[show]), row[TITLE]) in taken:
            continue
        covers = [(w, found["points"][w][n]) for w in weight if n in found["points"][w]]
        share = (
            sum(weight[w] * POINT_AT[level] for w, level in covers) / all_points
            if all_points
            else NO_POINTS
        )
        base = CORE_AT[core[n]] if n in core else BROAD * CORE_AT[broad[n]]
        roundup = roundup_title(row[TITLE], names[show])
        fit = base * (ALONE + (1 - ALONE) * share) * (ROUNDUP if roundup else 1.0)
        year = re.match(r"\d{4}", row[DATE] or "")
        age = (
            1 - OLDER[0] * min(max(episodes.year - int(year.group(0)), 0), OLDER[1])
            if year and episodes.year
            else UNDATED
        )
        value = fit * (standing or {}).get(show_key(names[show]), 1.0) * age
        if core.get(n) == 0:  # titled on the entity: the more of the title it is, the better
            mine = max(len(_plain(w).split()) for w, at in found["core"].items() if at.get(n) == 0)
            value *= (
                1 - ABOUT_IT + ABOUT_IT * mine / max(mine, _title_words(row[TITLE], names[show]))
            )
        digest = show in episodes.digests
        entry = _episode(episodes.shows[show], row)
        if not entry:
            continue
        entry.update(
            fit=round(fit, 2),
            on=ON[core[n]] if n in core else "broad",
            covers=[w for w, _ in covers],
        )
        if roundup:
            entry["roundup"] = True
        if digest:
            entry["digest"] = True
        if digest or roundup or n not in core or core[n] > 0:
            entry["segment"] = True  # the focus is one part of the episode, or its wider field
        about = " ".join((row[DESCRIPTION] or "").split())
        if about:
            entry["about"] = _opening(about, LISTEN_ABOUT)
            entry["notes"] = _opening(about, LISTEN_NOTES)
        order = (digest, -round(value, 4), show not in trusted_at, _newest(row[DATE]), n)
        ranked.append((order, entry))
    ranked.sort(key=lambda x: x[0])
    out, seen = [], set()
    for _, entry in ranked:
        same = (show_key(entry["show"]), _same_episode(entry["title"]))
        if same in seen:
            continue
        seen.add(same)
        out.append(entry)
        if len(out) >= limit:
            break
    words = {
        "dead": [w for w, n in counts.items() if n == 0],
        "wide": [w for w, n in counts.items() if n > LISTEN_WIDE],
    }
    return out, words


def _opening(text, most):
    return text[:most] + ("…" if len(text) > most else "")


def _episode(show, row):
    """One episode as a shortlist gives it, or None when the index has no link for it. `link`:
    the any-app link (the show's Apple id and the episode's identifier), failing that the
    episode's own page, failing that its Apple Podcasts page; `apple`: that page, when the index
    has it."""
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
        "apple": apple,
        "link": link,
    }


# ---- what the learner marked as done lately (issue #815)


def mark_code(entry):
    """The short name of a library entry's done mark, as the page writes it (library.js `code`):
    32-bit FNV-1a over the UTF-16 units of `<session>|<kind>|<link>`, in hex."""
    text = "|".join(str(entry.get(k)) for k in ("session", "kind", "link"))
    units, h = text.encode("utf-16-le", "surrogatepass"), 0x811C9DC5
    for i in range(0, len(units), 2):
        h = ((h ^ (units[i] | units[i + 1] << 8)) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % h


def done_lately(marks, library, today):
    """The entries of the page's library that the learner marked as done at most DONE_REST_DAYS
    ago, each with `done` (the day): they are not given again yet. `marks`: the page's document
    cme/library-recent, {"done": {"<date>": "<mark_code> <mark_code> …"}}; what is not of that
    shape counts as no mark. A day ahead of `today` (a device's clock) is as today."""
    days = marks.get("done") if isinstance(marks, dict) else None
    when = {}
    for day, codes in (days if isinstance(days, dict) else {}).items():
        try:
            date = parse_date(day)
        except (CmeError, TypeError, ValueError):
            continue
        if date and isinstance(codes, str) and (today - date).days <= DONE_REST_DAYS:
            for code in codes.split():
                when[code] = max(when.get(code, ""), iso(date))
    return [dict(e, done=when[mark_code(e)]) for e in library if mark_code(e) in when]


def round_done(work, value, today):
    """done_lately for a round: `--done` as given, on the page file of the store copy it reads."""
    if value is None:
        return []
    library = page_lists(store_file(work, work_info(work), PAGE_PATH))["library"]
    return done_lately(load_json_arg(value), library, today)


def read_lately(done):
    """The reading among them, as the examiner is shown it: these are not pointed to again."""
    return [
        {k: e.get(k) for k in ("title", "section", "link", "done")}
        for e in done
        if e["kind"] == "reading"
    ]


# ---- which items get episodes


def provisional_mastery(item):
    """An item's score while its `mastery` is still to be written (the examiner writes it with the
    gap summary, and the episodes are matched before that): an MCQ's from `correct`, another
    item's from its rubric marks, 0 to 5, less what was set aside (#938) and what is optional (#939), done or
    not; None when it is not marked either."""
    if item.get("mastery") is not None:
        return item["mastery"]
    if item.get("type") == "mcq":
        return None if item.get("correct") is None else 5.0 if item["correct"] else 0.0
    rubric = [e for e in item.get("rubric") or [] if isinstance(e, dict)]
    if not rubric or not all(element_marked(e) for e in rubric):
        return None
    worth = {"hit": 1.0, "partial": 0.5, "missed": 0.0}
    marks = [e["mark"] for _, e in elements_counted(rubric)]
    return 5.0 * sum(worth[m] for m in marks) / len(marks) if marks else 5.0


def listening_problems(items, limit=None):
    """The marked items of a graded round, the learner's biggest problem first (the owner's
    rule, issue #238): a confident error, then the lowest score, then the case before a
    question, then the round's order; every one of them (issue #751), or the first `limit`.
    Each (key, item). An item that is not marked yet is passed over."""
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


def kit_words(work):
    """The keywords each item's kit line gives: {key: {"core": […], "broad": […]}} ("Q1", …,
    "case"), from the `names:` and `broad:` fields of the kits' Listening sections in the work
    folder."""
    out = {}
    for kit in KIT_FOR.values():
        path = in_work(work, kit)
        topics = listening_topics(read_text(path)) if path else None
        for key, t in (topics or {}).items():
            out[key] = {"core": split_words(t.get("names")), "broad": split_words(t.get("broad"))}
    return out


def read_focus(text):
    """(item key, [core words, point words, broad words]) of one `--focus KEY: core; core |
    point; point | broad; broad`: the item, then up to three fields of keywords separated by
    `|`. A field left empty or out takes the kit line's words (the points have none there)."""
    key, sep, rest = str(text).partition(":")
    fields = [split_words(f) for f in rest.split("|")] if sep else []
    if not key.strip() or len(fields) > len(FOCUS_PARTS):
        die(
            "--focus takes 'KEY: core words | point words | broad words', keywords separated "
            "by ';' (Q2: sickle cell; vaso-occlusive | opioid; analgesia)"
        )
    key = focus_id(key).split(".")[0]  # `case.2` names the item too: the foci number themselves
    return key, fields + [[] for _ in range(len(FOCUS_PARTS) - len(fields))]


def round_ledger(work):
    """The ledger as the work folder has it, or None in a folder without one (a kit tried
    alone)."""
    try:
        return current_ledger(work, work_info(work))[0]
    except CmeError:
        return None


def round_sources(work):
    """The learner's trusted and avoided shows; a folder without a ledger reads as none."""
    st = round_ledger(work)
    return listening_status(st) if st else {"trusted": [], "avoid": []}


def _shown(entry, n):
    """A shortlist's episode as the examiner is shown it: no link (the engine keeps them)."""
    keep = ("show", "title", "minutes", "date", "fit", "on", "covers", "about")
    flags = ("roundup", "digest", "below_bar")
    return dict(
        {"n": n},
        **{k: entry[k] for k in keep if k in entry},
        **{k: True for k in flags if entry.get(k)},
    )


def _given(pick, notes=None):
    """A pick as the examiner is given it for the feedback: what it is, its links and the opening of
    its `notes`, longer than the shortlist's `about`: its line is written from them."""
    keep = ("focus", "key", "topic", "label", "show", "title", "minutes", "date", "fit", "on")
    out = {k: pick.get(k) for k in keep}
    out.update({k: True for k in ("segment", "doubt") if pick.get(k)})
    out.update(apple=pick.get("apple"), link=pick.get("link"))
    if notes:
        out["notes"] = notes
    return out


def cmd_listen_match(args):
    """The Listening section's episodes for a graded round (references/listening.md). Alone:
    the marked items and their kit keywords. With `--focus`: a shortlist for each. With
    `--pick`: the examiner's choices, written to the work folder for `save`."""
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
    if args.focus and (args.pick or args.doubt):
        die(
            "listen-match: first the shortlists (--focus), then the choice (--pick) in a call of its own"
        )
    if args.pick or args.doubt:
        return _choose(work, args)
    done = round_done(work, args.done, today_from(args))
    kit = kit_words(work)
    if not args.focus:
        items = [
            dict(
                {"key": key, "topic": it.get("topic"), "label": it.get("label")},
                **(kit.get(key) or {"core": [], "broad": []}),
            )
            for key, it in problems
        ]
        then = (
            "listen-match --work %s --focus 'KEY: core words | point words' for each point "
            "of an item that mattered (the kit's words where a field is left empty)" % work
        )
        out = {"ok": True, "items": items, "index": LISTEN_URL, "then": then}
        if args.done is not None:
            out["read_lately"] = read_lately(done)
        print(json.dumps(out, ensure_ascii=False))
        return
    by_key = dict(problems)
    foci, per_item = [], {}
    for text in args.focus:
        key, fields = read_focus(text)
        if key not in by_key:
            die("no episode is looked for %s: the marked items are %s" % (key, ", ".join(by_key)))
        per_item[key] = per_item.get(key, 0) + 1
        if per_item[key] > LISTEN_FOCI:
            die("%s: at most %d points an item get an episode" % (key, LISTEN_FOCI))
        words = dict(zip(FOCUS_PARTS, fields))
        words["core"] = words["core"] or (kit.get(key) or {}).get("core") or []
        words["broad"] = words["broad"] or (kit.get(key) or {}).get("broad") or []
        if not words["core"]:
            die(
                "%s: no core words (the entity an episode has to be about); the kit line has "
                "none either: --focus '%s: core words | point words'" % (key, key)
            )
        it = by_key[key]
        foci.append(
            dict(
                {
                    "focus": "%s.%d" % (key, per_item[key]),
                    "key": key,
                    "topic": it.get("topic"),
                    "label": it.get("label"),
                },
                **words,
            )
        )
    header, rows, source = round_index(work)
    episodes = Episodes(header, rows, source)
    st = round_ledger(work)
    sources = listening_status(st) if st else {"trusted": [], "avoid": []}
    cases = listening_cases(st)
    taken = judged_poor(cases) | {(e["show"], e["title"]) for e in done if e.get("show")}
    bar, stand = fit_bar(cases), show_standing(cases)
    kept, shown = [], []
    for focus in foci:
        found, words = shortlist(
            episodes, focus, sources["avoid"], sources["trusted"], taken, stand
        )
        for e in found:
            if bar is not None and e["fit"] < bar:
                e["below_bar"] = True
        kept.append(dict(focus, episodes=found, **words))
        mine = {k: focus[k] for k in ("focus", "key", "topic")}
        mine.update({k: v for k, v in words.items() if v})
        mine["episodes"] = [_shown(e, n) for n, e in enumerate(found, 1)]
        shown.append(mine)
    save_json(
        {"index": episodes.info(), "bar": bar, "shortlists": kept, "picks": []},
        os.path.join(work, LISTEN_PICKS_FILE),
    )
    out = {
        "ok": True,
        "shortlists": shown,
        "index": episodes.info(),
        "bar": bar,
        "then": "listen-match --work %s --pick FOCUS=N for each focus that gets an episode "
        "(the N of its shortlist, best first, up to %d as 1+3+4; a focus left out gets none), "
        "--doubt FOCUS=N for a choice "
        "you are not sure fits" % (work, LISTEN_EACH),
    }
    if args.done is not None:
        out["read_lately"] = read_lately(done)
    if source == "snapshot":
        out["note"] = (
            "the full index was not in the work folder: these come from the list shipped with "
            "the skill (the newest episodes of each show, by title), built %s; say so in the "
            "section" % header.get("built")
        )
    print(json.dumps(out, ensure_ascii=False))


def _keyed(values, flag):
    """[(focus as written, value)] of repeated `FOCUS=value` options (several separated by
    commas)."""
    out = []
    for v in values or []:
        for one in str(v).split(","):
            key, sep, value = one.partition("=")
            if not key.strip() or (flag == "--pick" and not sep):
                die("%s takes FOCUS=N, the focus and the number in its shortlist (case.1=2)" % flag)
            out.append((key.strip(), value.strip()))
    return out


def _choose(work, args):
    """`--pick FOCUS=N` (`FOCUS=N+N+N`: up to LISTEN_EACH, issue #815; and `--doubt FOCUS`, all of
    them, or `FOCUS=N`): the examiner's choice from each shortlist, kept with the shortlists for
    `save`. The first is named as its focus (`case.1`), the next `case.1b` and `case.1c`. A focus
    not picked for gets no episode. A choice the
    examiner doubts, or one whose fit is under the learner's bar, is given only in testing mode,
    where the learner says of each episode whether it was worth giving (issue #751)."""
    path = in_work(work, LISTEN_PICKS_FILE)
    kept = load_json(path) if path else None
    lists = kept.get("shortlists") if isinstance(kept, dict) else None
    if not lists:
        die("listen-match --pick chooses from the shortlists: run it with --focus first")
    by_focus = {s["focus"]: s for s in lists}

    def focus_of(text):
        fid = focus_id(text)
        if fid in by_focus:
            return fid
        own = [f for f in by_focus if f.rsplit(".", 1)[0] == fid]
        if len(own) != 1:
            die("no shortlist for %s: the foci are %s" % (text, ", ".join(by_focus)))
        return own[0]

    def numbers(fid, value):
        size, out = len(by_focus[fid]["episodes"]), []
        for n in value.split("+"):
            n = n.strip()
            if not n.isdigit() or not 1 <= int(n) <= size:
                die("%s: its shortlist has the episodes 1 to %d" % (fid, size))
            out.append(int(n))
        return out

    doubted = set()  # (focus, number), or (focus, None): every choice of the focus
    for text, value in _keyed(args.doubt, "--doubt"):
        fid = focus_of(text)
        doubted |= {(fid, n) for n in (numbers(fid, value) if value else [None])}
    st = round_ledger(work)
    testing = bool(st and st["config"].get("testing"))
    picks, withheld, links, chosen, notes = [], [], {}, set(), []
    for text, value in _keyed(args.pick, "--pick"):
        fid = focus_of(text)
        s = by_focus[fid]
        if value.lower() in ("", "0", "none"):
            continue
        if fid in chosen:
            die("%s: named twice; give its episodes together, as %s=1+3" % (fid, fid))
        chosen.add(fid)
        wanted, given = numbers(fid, value), 0
        if len(wanted) > LISTEN_EACH:
            die("%s: at most %d episodes a focus" % (fid, LISTEN_EACH))
        for n in wanted:
            e = s["episodes"][n - 1]
            if e["link"] in links:
                die(
                    "%s and %s: the same episode twice; give it once, for the point it fits best"
                    % (links[e["link"]], fid)
                )
            links[e["link"]] = fid
            doubt = bool({(fid, n), (fid, None)} & doubted or e.get("below_bar"))
            if doubt and not testing:
                withheld.append({"focus": fid, "show": e["show"], "title": e["title"]})
                continue
            pick = {k: s.get(k) for k in ("focus", "key", "topic", "label") + FOCUS_PARTS}
            pick.update(e, focus=fid + ("", "b", "c")[given])
            pick.pop("about", None)
            notes.append(pick.pop("notes", None))
            if doubt:
                pick["doubt"] = True
            given += 1
            picks.append(pick)
    save_json(dict(kept, picks=picks), os.path.join(work, LISTEN_PICKS_FILE))
    given = {p["focus"].rstrip("bc") for p in picks}
    out = {
        "ok": True,
        "picks": [_given(p, n) for p, n in zip(picks, notes)],
        "none": [f for f in by_focus if f not in given],
        "index": kept.get("index"),
    }
    if withheld:
        out["withheld"] = withheld  # not sure enough of the fit to give it: nothing is said of it
    print(json.dumps(out, ensure_ascii=False))


# ---------------------------------------------------------------- what the learner said of an episode (issue #751)
#
# Every episode a round gives is kept in the ledger's `listening.cases` as a case: the focus it
# was chosen for (its keywords), the episode, how well it fitted and whether the examiner doubted
# it; and, once the learner has said so, their verdict (good, weak, wrong) and a better episode
# they know of. The cases are what the matching learns from, in four ways:
# - an episode they found weak or wrong is not listed again (judged_poor); any other may come
#   again (issue #815), one marked as done on the page after six weeks (done_lately);
# - a show whose episodes the learner found good is ranked up, one they found weak or wrong
#   down (show_standing);
# - once there are enough verdicts, the fit below which the episodes were not worth giving is
#   read off them (fit_bar): an episode under it is marked, and outside testing mode not given;
# - at every testing note the newest judged cases are matched again against the index of the
#   day (replay): whether the episodes found good are still listed first, and those found weak
#   or wrong no longer are. The numbers go into the round's testing note.

VERDICT_WORTH = {"good": 1.0, "weak": 0.3, "wrong": 0.0}
STANDING_PRIOR = (0.7, 3)  # a show without verdicts stands as if three episodes were this good
STANDING_SWING = 0.5  # standing 1 + SWING × (the show's mean worth − the prior's)
BAR_RIGHT = 0.7  # the bar holds only if it sorts this share of the judged episodes rightly
CASE_WORDS = 8  # keywords kept of each field of a case
CASE_TEXT = 200  # characters kept of a case's show, title or better episode


def listening_cases(st):
    """The cases the ledger holds, oldest first; [] for a ledger without any."""
    rec = st.get("listening") if isinstance(st, dict) else None
    cases = rec.get("cases") if isinstance(rec, dict) else None
    return [
        c
        for c in cases or []
        if isinstance(c, dict)
        and isinstance(c.get("show"), str)
        and isinstance(c.get("title"), str)
    ]


def _words(value):
    return [str(w)[:CASE_TEXT] for w in value or [] if isinstance(w, str) and w.strip()][
        :CASE_WORDS
    ]


def note_cases(st, sid, given, picks):
    """The episodes a round gave (`given`: the session document's listening entries) into the
    ledger's cases, each with the focus it was chosen for (`picks`: what `listen-match` kept,
    by focus). A round saved again replaces its own cases and keeps the verdicts already given
    on the episodes it still has. Returns how many cases the round has."""
    rec = st.get("listening") if isinstance(st.get("listening"), dict) else {}
    old = [c for c in listening_cases(st) if c.get("session") == sid]
    said = {(c.get("focus"), c["show"], c["title"]): c for c in old}
    cases = [c for c in listening_cases(st) if c.get("session") != sid]
    count = 0
    for g in given or []:
        p = picks.get(g.get("focus")) or {}
        case = {
            "session": sid,
            "focus": g.get("focus"),
            "topic": g.get("topic"),
            "core": _words(p.get("core")),
            "points": _words(p.get("points")),
            "broad": _words(p.get("broad")),
            "show": g["show"][:CASE_TEXT],
            "title": g["title"][:CASE_TEXT],
            "fit": g.get("fit") if isinstance(g.get("fit"), (int, float)) else None,
            "on": g.get("on"),
            "verdict": None,
            "better": None,
        }
        case.update({k: True for k in ("doubt", "roundup", "digest") if g.get(k) or p.get(k)})
        before = said.get((case["focus"], case["show"], case["title"]))
        if before:
            case.update({k: before.get(k) for k in ("verdict", "better", "judged")})
        cases.append(case)
        count += 1
    if count or old:
        # over the limit the oldest go, those without a verdict first: nothing is learnt from them
        over = max(0, len(cases) - LISTEN_CASES_MAX)
        unsaid = [n for n, c in enumerate(cases) if not c.get("verdict")][:over]
        cases = [c for n, c in enumerate(cases) if n not in set(unsaid)]
        st["listening"] = dict(rec, cases=cases[-LISTEN_CASES_MAX:])
    return count


def session_cases(st, sid):
    return [c for c in listening_cases(st) if c.get("session") == sid]


def read_verdicts(value):
    """{focus: (verdict, better)} of the testing note's `listening`: {focus: "good" | "weak" |
    "wrong"} or {focus: {"verdict": …, "better": "an episode the learner would have wanted"}}
    (better: None where nothing is said of one); stops on any other shape."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        die(
            'testing-note: `listening` is {"case.1": "good", "Q2.1": {"verdict": "wrong", "better": "…"}}'
        )
    out = {}
    for key, v in value.items():
        verdict, better = (v.get("verdict"), v.get("better")) if isinstance(v, dict) else (v, None)
        if verdict not in LISTEN_VERDICTS or not (better is None or isinstance(better, str)):
            die(
                "testing-note: the verdict on %s is one of %s (and `better`, a line of text)"
                % (key, ", ".join(LISTEN_VERDICTS))
            )
        out[focus_id(key)] = (
            verdict,
            None if better is None else " ".join(better.split())[:CASE_TEXT],
        )
    return out


def set_verdicts(st, sid, verdicts, today):
    """The learner's verdicts on a round's episodes into its cases; a focus named without its
    item's number (`case` for `case.1`) is the item's only episode. Returns (the verdicts
    newly set or changed, the foci named that the round has no episode for). A verdict given
    without a `better` episode keeps the one named before; an empty one takes it back."""
    mine = session_cases(st, sid)
    changed, unknown = [], []
    for key, (verdict, better) in verdicts.items():
        hit = [c for c in mine if c.get("focus") == key]
        if not hit:
            hit = [c for c in mine if str(c.get("focus")).rsplit(".", 1)[0] == key]
        if len(hit) != 1:
            unknown.append(key)
            continue
        case = hit[0]
        better = case.get("better") if better is None else better or None
        if (case.get("verdict"), case.get("better")) != (verdict, better):
            case.update(verdict=verdict, better=better, judged=iso(today))
            changed.append(case["focus"])
    return changed, unknown


def judged_poor(cases):
    """The (show, title) pairs of the episodes whose latest verdict is weak or wrong: they do not
    come back (issue #815)."""
    said = {(c["show"], c["title"]): c["verdict"] for c in cases if c.get("verdict")}
    return {episode for episode, verdict in said.items() if verdict != "good"}


def show_standing(cases):
    """{show: factor} for the shows the learner has judged an episode of: over 1 for a show
    whose episodes they found good, under 1 for one they found weak or wrong (between about
    0.65 and 1.15), pulled towards 1 while the verdicts are few (STANDING_PRIOR)."""
    worth = {}
    for c in cases:
        if c.get("verdict") in VERDICT_WORTH:
            worth.setdefault(show_key(c["show"]), []).append(VERDICT_WORTH[c["verdict"]])
    mean, weight = STANDING_PRIOR
    return {
        show: round(1 + STANDING_SWING * ((sum(w) + mean * weight) / (len(w) + weight) - mean), 3)
        for show, w in worth.items()
    }


def fit_bar(cases):
    """The fit under which the learner found the episodes not worth giving, read off their
    verdicts: the cut that sorts the most judged episodes rightly (good at or over it, weak
    and wrong under it; the lowest such cut). None while there are fewer than LISTEN_BAR_MIN
    verdicts or fewer than two of either kind, when no cut sorts BAR_RIGHT of them rightly,
    and when the best cut leaves nothing under it (the fit does not tell them apart)."""
    judged = [
        (float(c["fit"]), c["verdict"] == "good")
        for c in cases
        if c.get("verdict") in VERDICT_WORTH and isinstance(c.get("fit"), (int, float))
    ]
    good = [f for f, ok in judged if ok]
    poor = [f for f, ok in judged if not ok]
    if len(judged) < LISTEN_BAR_MIN or len(good) < 2 or len(poor) < 2:
        return None
    best = (len(good), None)  # no bar: every good one right, every poor one wrong
    for cut in sorted(set(good)):
        right = sum(1 for f in good if f >= cut) + sum(1 for f in poor if f < cut)
        if right > best[0]:
            best = (right, cut)
    right, cut = best
    if cut is None or right < BAR_RIGHT * len(judged):
        return None
    under = [f for f in poor if f < cut]
    return round((cut + max(under)) / 2, 2)


def _names(better, entry):
    """Whether a shortlist's episode is the one the learner named as better: their words in its
    title, or most of them (three in five of the words longer than two letters) in its title
    and show."""
    want = " ".join(re.findall(r"\w+", better.casefold()))
    have = " ".join(re.findall(r"\w+", (entry["title"] + " " + entry["show"]).casefold()))
    if want and want in have:
        return True
    words = [w for w in want.split() if len(w) > 2]
    return bool(words) and sum(1 for w in words if w in have.split()) >= 0.6 * len(words)


def replay(episodes, cases, avoid=()):
    """The newest judged cases matched again against an index as the matching now stands (the
    shows' standing included, the episodes that do not come back not left out): how many of the episodes
    the learner found good are first in their shortlist, or in it at all; how many of those
    found weak or wrong are still first; and how many of the better episodes they named are
    listed. Counts only."""
    judged = [c for c in cases if c.get("verdict") in VERDICT_WORTH and c.get("core")]
    judged = judged[-LISTEN_REPLAY_MAX:]
    stand = show_standing(cases)
    out = {
        "judged": len(judged),
        "good": 0,
        "good_first": 0,
        "good_listed": 0,
        "poor": 0,
        "poor_first": 0,
        "better": 0,
        "better_listed": 0,
    }
    for c in judged:
        found, _ = shortlist(episodes, c, avoid=avoid, standing=stand)
        at = next(
            (n for n, e in enumerate(found) if (e["show"], e["title"]) == (c["show"], c["title"])),
            None,
        )
        kind = "good" if c["verdict"] == "good" else "poor"
        out[kind] += 1
        out[kind + "_first"] += at == 0
        if kind == "good":
            out["good_listed"] += at is not None
        if c.get("better"):
            out["better"] += 1
            out["better_listed"] += any(_names(c["better"], e) for e in found)
    return out
