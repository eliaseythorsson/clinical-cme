# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The page file, data/page.json: exactly what the learner's page may show."""

import datetime as dt
import json
import os
import re

from .bank_place import BANK_LARGE_BYTES, BANK_PAGE, bank_status, own_bank
from .bank_start import SIGNING_OWED, bank_started
from .blueprint import bp_subtopics, subtopics_of
from .constants import (
    ARTIFACT_LINK_RE,
    EXTRAS,
    MINUTES_PER,
    PAGE_VERSION,
    POSITION_LAPSE_DAYS,
    READING_WPM,
    ROUND_LIMITS,
    SIGNING_REMINDER_DAYS,
    SKILL_REPO,
)
from .layout import CARDS_ON_PAGE, PAGE_LINK, PAGE_SCHEMA, deck_home
from .misconceptions import page_misconceptions
from .scheduling import subtopic_status
from .signatures import own_signing, signing_blocked
from .spacing import spacing_policy, spacing_preset
from .themed_blocks import (
    domain_name,
    mix_estimate,
    next_case_format,
    pace,
    time_hint,
)
from .usage import (
    cards_per_round_setting,
    claims_first,
    claims_reread,
    effective_config,
    extras_status,
    guideline_context,
    other_in_turn,
    round_mixes,
    usage_mode,
)
from .utilities import LIBRARY_REPO_RE, die, id_num, is_case, parse_date

# ---------------------------------------------------------------- the page file
#
# data/page.json is all the page reads of the store, apart from the session and review
# documents it opens when asked. It is rebuilt from the ledger on every write, so the blinding
# of the page is decided here and tested in Python: past sessions, topics already tested, the
# round mix, the block's theme, reviews and settings, and what the learner once held wrong
# (misconceptions.py). Never that a gap is open, a topic's due date, a topic not yet tested, an
# active drill, the reason for a theme or the prepared round.


PAGE_SITE_RE = re.compile(r"^(\*\.)?[a-z0-9.-]{1,253}$")  # a site the page lists (#733)


def position_lapses(p):
    d = parse_date(p.get("confirmed") or p.get("set"))
    return d + dt.timedelta(days=POSITION_LAPSE_DAYS) if d else None


PAGE_SESSION_KEYS = (
    "id",
    "date",
    "title",
    "summary",
    "tags",
    "topics",
    "score",
    "minutes",
    "format",
    "drill",
    "reflected",
    "mix",
)  # `minutes`: the active time of the round (idle time cut); `mix`: round_mix_played


def round_mix_played(s):
    """{"mcqs", "focused", "case"} of a round of the ledger as it was played, or None when its entry
    does not say."""
    counts = [s.get(k) for k in ("mcqs", "focused")]
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in counts):
        return None
    case = any(is_case(it) for it in s.get("items") or [])
    return {"mcqs": counts[0], "focused": counts[1], "case": case}


def page_session(doc):
    """What the page lists of one past session (from its session document or the ledger)."""
    e = {k: doc.get(k) for k in PAGE_SESSION_KEYS}
    e["tags"], e["topics"] = list(e["tags"] or []), list(e["topics"] or [])
    if isinstance(e["drill"], dict):
        e["drill"] = e["drill"].get("code")
    if doc.get("url"):
        e["url"] = doc["url"]
    return e


# The library (issue #51): the reading pointers, listening picks and figure links (ADR 0016) of
# past sessions, and their Under the hood explanations (#111, #930), as the page's "Reading, listening &
# figures" view lists them. Only what a saved session document holds goes in, so nothing of it
# can be about a coming round; the reasons (`why`) stay in the session document, since they are
# written about what the learner missed. What is under the hood has no link: its own text is shown on the
# page, as safe Markdown. That of an older round's note (at most 150 words) is here (`text`); an explanation's
# is not, or years of them would be read at every visit: `text` is empty, and the page takes it, with its
# sources, from the session document when the learner opens it.
PAGE_LIBRARY_MAX = 400  # more than six weeks of rounds: done_lately finds the marks here (#815)
PAGE_LIBRARY_KINDS = {
    "reading": ("section",),
    "listening": ("show", "apple"),
    "figures": ("source", "look"),
    "under_the_hood": ("text",),
}  # kind: its own fields
PAGE_LIBRARY_BASE = ("session", "date", "kind", "topic", "label", "title", "link", "minutes")
PAGE_LIBRARY_UNLINKED = ("under_the_hood",)


def page_library_entry(e):
    """One library entry in its fixed form, or None for anything that is not one."""
    if not isinstance(e, dict) or e.get("kind") not in PAGE_LIBRARY_KINDS or not e.get("session"):
        return None
    linked = e["kind"] not in PAGE_LIBRARY_UNLINKED
    if not (
        isinstance(e.get("title"), str) and isinstance(e.get("link" if linked else "text"), str)
    ):
        return None
    base = [k for k in PAGE_LIBRARY_BASE if linked or k not in ("link", "minutes")]
    out = {k: e.get(k) for k in base + list(PAGE_LIBRARY_KINDS[e["kind"]])}
    # an explanation, whose text is elsewhere, says how long it is, and by what names its concept is known: the
    # next preparation counts it by them (concept.py, #931); the page shows neither
    more = () if linked else ("minutes", "concept", "also")
    return dict(out, **{k: e[k] for k in more if e.get(k) is not None})


def page_library_of(doc):
    """The library entries of one session document: its `reading` list, then its `listening`,
    then its `figures` (a figure's title is the finding it shows), then what it has under the hood: an
    explanation, which lists its sources, or an older round's note."""
    out = []
    for kind in PAGE_LIBRARY_KINDS:
        items = doc.get(kind)
        items = [items] if isinstance(items, dict) else items
        for it in items if isinstance(items, list) else []:
            if isinstance(it, dict):
                it = dict(it, title=it.get("finding")) if kind == "figures" else it
                if kind in PAGE_LIBRARY_UNLINKED and isinstance(it.get("sources"), list):
                    words = len(str(it.get("text") or "").split())
                    it = dict(it, text="", minutes=max(1, round(words / READING_WPM)))
                out.append(
                    page_library_entry(
                        dict(it, session=doc.get("id"), date=doc.get("date"), kind=kind, label=None)
                    )
                )
    return [e for e in out if e]


def page_lists(path, old_index=None):
    """The lists a page file carries from one write to the next, {"sessions", "reviews",
    "library"}: from the page file at `path`, else from the index older versions kept
    (`old_index`), else empty. The ledger drops old sessions (§5 of the schema), so these lists
    are the only place their entries stay; a missing or damaged file loses nothing the ledger
    or `rebuild-page` cannot put back."""
    for p in (path, old_index):
        if not p or not os.path.exists(p):
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(doc, dict) and isinstance(doc.get("sessions"), list):
            reviews, library = doc.get("reviews"), doc.get("library")
            return {
                "library": [
                    e
                    for e in map(page_library_entry, library if isinstance(library, list) else [])
                    if e
                ],
                "sessions": [
                    page_session(e) for e in doc["sessions"] if isinstance(e, dict) and e.get("id")
                ],
                "reviews": [
                    {k: r.get(k) for k in ("date", "title", "headline")}
                    for r in (reviews if isinstance(reviews, list) else [])
                    if isinstance(r, dict) and r.get("date")
                ],
            }
    return {"sessions": [], "reviews": [], "library": []}


def page_named_again(lists, given):
    """An install of before #931 that writes the page file leaves out of its library how long an explanation is and the
    names of its concept: put back from `given`, the rows of the store's file of concepts, where this job has it."""
    rows = {r.get("session"): r for r in given or [] if isinstance(r, dict)}
    for e in lists["library"]:
        r = rows.get(e["session"])
        if r and e["kind"] in PAGE_LIBRARY_UNLINKED and not e.get("text") and not e.get("concept"):
            e.update({k: r[k] for k in ("minutes", "concept", "also") if r.get(k)})
    return lists


def page_put_session(lists, doc):
    e = page_session(doc)
    old = next((x for x in lists["sessions"] if x.get("id") == e["id"]), None)
    if old and e.get("minutes") is None:
        e["minutes"] = old.get("minutes")
    lists["sessions"] = [x for x in lists["sessions"] if x.get("id") != e["id"]] + [e]
    # the session's reading and listening, as its document has them now
    lists["library"] = [
        x for x in lists.get("library") or [] if x.get("session") != e["id"]
    ] + page_library_of(doc)


def page_put_review(lists, doc):
    e = {"date": doc.get("date"), "title": doc.get("title"), "headline": doc.get("headline")}
    lists["reviews"] = [x for x in lists["reviews"] if x.get("date") != e["date"]] + [e]


def page_deck(st):
    """The page file's `deck`: {home, url (of a deck page of its own), cards_due, as_of}, or null
    while the learner has no cards."""
    d = st.get("deck") if isinstance(st.get("deck"), dict) else {}
    own = deck_home(st) == "own"
    if not (d.get("url") if own else d.get("sessions") or st.get(CARDS_ON_PAGE)):
        return None
    out = {
        "home": "own" if own else "page",
        "url": d["url"] if own else None,
        "cards_due": d.get("due"),
        "as_of": d.get("as_of"),
    }
    out.update(page_deck_review(st, d.get("review")))
    return out


def page_deck_review(st, rev):
    """#106: what the page shows of the deck's reviews as of the last close that read them: how
    many cards are struggling, and recall by topic, only for topics already tested, in the order
    of their ids (never by recall, never marking the topics a struggling card will bring back)."""
    if not isinstance(rev, dict):
        return {"struggling": None, "recall": [], "recall_days": None}
    rows = []
    for tid, (n, ok) in sorted((rev.get("recall") or {}).items()):
        t = st["topics"].get(tid)
        if n and t and (t.get("last") or t.get("mastery") is not None):
            rows.append(
                {
                    "topic": tid,
                    "label": t.get("label"),
                    "reviews": n,
                    "recalled": round(100.0 * ok / n),
                }
            )
    return {
        "struggling": rev.get("struggling"),
        "recall": rows,
        "recall_days": rev.get("recall_days"),
    }


def page_doc(st, lists=None):
    """The page file for ledger `st`: what the page may show and nothing else. `lists` are the
    session and review entries carried on (page_lists); the ledger adds the sessions and reviews
    they lack and is the authority on scores, minutes and whether a round was reflected on."""
    prof = st["profile"]
    lists = lists or {"sessions": [], "reviews": [], "library": []}
    sessions = _page_sessions(st, lists["sessions"])
    reviews = _page_reviews(st, lists["reviews"])
    topics = _page_topics(st)
    # reading and listening of past sessions, newest session first and in the order the feedback
    # gave them; a topic is named by the ledger's label once it has been tested (it always has)
    labels = {t["id"]: t["label"] for t in topics}
    library = [
        dict(e, label=labels.get(e.get("topic")) or e.get("label"))
        for e in lists.get("library") or []
    ]
    order = {id(e): n for n, e in enumerate(library)}
    library.sort(
        key=lambda e: (e.get("date") or "", id_num(e.get("session")), -order[id(e)]), reverse=True
    )
    mastery = [t["mastery"] for t in topics if isinstance(t["mastery"], (int, float))]
    period = [s.get("score") for s in st["sessions"]]
    scores = [x for x in period if isinstance(x, (int, float))]
    review = st["review"]
    context = guideline_context(st)
    return {
        "schema": PAGE_SCHEMA,
        "page_version": PAGE_VERSION,
        "gen": st.get("gen"),
        "updated": st.get("updated"),
        "who": {
            "name": prof["display_name"],
            "role": prof["journey_label"] or prof.get("role"),
            "specialty": context["specialty"],
            "subspecialty": prof["subspecialty"],
            "practice": list(prof["practice_setting"]),
        },
        "totals": {
            "topics": len(topics),
            "mean_mastery": round(sum(mastery) / len(mastery), 1) if mastery else None,
            "since": review.get("period_start"),
            "sessions": len(period),
            "mean_score": round(sum(scores) / len(scores), 1) if scores else None,
        },
        "sessions": sessions,
        "topics": topics,
        "round": _page_round(st),
        "block": _page_block(st),
        "reviews": sorted(reviews.values(), key=lambda r: r.get("date") or "", reverse=True),
        "next_review": review.get("next_due"),
        # the flashcard deck (#104): its link and the due count as of the last close that read it
        # (cards are released facts: the count names no coming topic)
        "deck": page_deck(st),
        "library": library[:PAGE_LIBRARY_MAX],
        # the learner's own position notes, in their words (issue #75): what they hold, never what
        # a coming round tests; listed without the dates on which they lapse
        "positions": [
            {
                "id": p.get("id"),
                "topic": p.get("topic"),
                "label": labels.get(p.get("topic")),
                "point": p.get("point"),
                "text": p.get("text"),
                "set": p.get("set"),
                "confirmed": p.get("confirmed"),
            }
            for p in st["positions"]
            if not position_lapses(p)
            or position_lapses(p) >= (parse_date(st.get("updated")) or position_lapses(p))
        ],
        "settings": _page_settings(st, context),
        # the learner's pages, repositories, settings that bear on them, scheduled tasks and what
        # to say in chat (issue #439); null for a learner who has set none of them up
        "tools": page_tools(st),
        # the sites to add to the account's Allowed websites (issue #733), as the ledger last
        # noted them (network.note_wanted): host names only, [] when there are none
        "websites": page_websites(st),
        # what the learner once held wrong, each with its original to open (ADR 0042)
        "misconceptions": page_misconceptions(
            st, {e["id"] for e in sessions if e.get("id") and not e.get("url")}
        ),
        "maintainer": page_maintainer(st),
        **({"bank": page_bank(st)} if own_bank(st) else {}),  # #842
        **({"signing_view": True} if own_signing(st) else {}),  # #841
        "link": _artifact_link(st.get(PAGE_LINK)),  # this page's own address, when it was given
    }


def page_websites(st):
    """The ledger's `network.wanted`: host names (or `*.name`), each once, in its order."""
    net = st.get("network") if isinstance(st.get("network"), dict) else {}
    wanted = net.get("wanted") if isinstance(net.get("wanted"), list) else []
    out = []
    for site in wanted:
        if isinstance(site, str) and PAGE_SITE_RE.match(site) and site not in out:
            out.append(site)
    return out


# ---- page_doc's parts


def _page_sessions(st, carried):
    """The sessions, newest first: those carried on, and the ledger's, whose scores, minutes and
    reflection it has the last word on."""
    sessions = {e["id"]: dict(e) for e in carried}
    for s in st["previous"] + st["sessions"]:
        if not s.get("id"):
            continue
        e = sessions.setdefault(s["id"], page_session(s))
        if isinstance(s.get("minutes"), (int, float)):
            e["minutes"] = s["minutes"]
        if isinstance(s.get("score"), (int, float)):
            e["score"] = s["score"]
        e["reflected"] = s["id"] != st.get("unreflected")
        e["mix"] = round_mix_played(s) or e.get("mix")
    return sorted(
        sessions.values(), key=lambda x: (x.get("date") or "", id_num(x.get("id"))), reverse=True
    )


def _page_reviews(st, carried):
    """The reviews by date: those carried on, and the ledger's written ones they lack."""
    reviews = {r["date"]: dict(r) for r in carried}
    for r in st["reviews"]:
        if r.get("date") and r.get("doc") and r["date"] not in reviews:
            reviews[r["date"]] = {
                "date": r["date"],
                "title": "CME progress review — %s" % r["date"],
                "headline": r.get("headline"),
            }
    return reviews


def _page_topics(st):
    """The topics already tested, most recently tested first: never the due date, never an order
    by it; under each disease, its sub-topics already tested, as recorded (two levels, issue
    #81)."""
    topics = [
        {
            "id": tid,
            "label": t.get("label"),
            "mastery": t.get("mastery"),
            "last": t.get("last"),
            "calibration": t.get("calibration"),
            "times": t.get("attempts") or None,  # rounds that tested it
        }
        for tid, t in st["topics"].items()
        if t.get("last") or t.get("mastery") is not None
    ]
    sub_labels = bp_subtopics(st)
    for t in topics:
        subs = subtopic_status(st, t["id"])
        if subs:
            order = subtopics_of(st, t["id"])
            t["subtopics"] = [
                {
                    "id": sid,
                    "label": (sub_labels.get(sid) or {}).get("label"),
                    "mastery": v["mastery"],
                    "last": v["last"],
                    "times": v["rounds"],
                }
                for sid, v in sorted(
                    subs.items(),
                    key=lambda kv: (order.index(kv[0]) if kv[0] in order else len(order), kv[0]),
                )
            ]
    topics.sort(key=lambda t: t["id"])
    topics.sort(key=lambda t: t["last"] or "", reverse=True)
    return topics


def _page_round(st):
    """The mix in force and what it costs: the page shows `minutes`, and prices a mix the learner
    is choosing with `minutes_per` (the case already at the next round's format). Both are at the
    learner's own pace once rounds are timed (`timed_rounds` of them: the page then says "based on
    your last N rounds"); `time_hint` is the sentence on how their rounds compare with their
    budget, from HINT_MIN_ROUNDS timed rounds."""
    cfg = st["config"]
    first, other = round_mixes(st)
    _, minutes, timed = mix_estimate(st, first)
    factor, hint = pace(st)["factor"], time_hint(st)

    def per(k):
        return MINUTES_PER[k] if factor == 1.0 else round(MINUTES_PER[k] * factor, 2)

    return {
        "mix": first,
        # two rounds that take turns (issue #759): the second, and which of them is next
        **({"other": other, "next": "other" if other_in_turn(st) else "mix"} if other else {}),
        "set_at": cfg["round_set_at"],
        "minutes": minutes,
        "minutes_per": {
            "mcq": per("mcq"),
            "focused": per("focused"),
            "case": per(next_case_format(st)),
        },
        "limits": {k: list(v) for k, v in ROUND_LIMITS.items()},
        "timed_rounds": timed,
        "time_hint": hint["text"] if hint else None,
    }


def _page_block(st):
    """The block under way: its theme and how far it has come, or None."""
    block = st.get("block")
    if not (isinstance(block, dict) and block.get("theme")):
        return None
    length = int(block.get("length") or spacing_policy(st).block_length)
    return {
        "theme": block["theme"],
        "name": domain_name(st, block["theme"]),
        "done": min(int(block.get("round") or 0), length),
        "length": length,
    }


def _page_settings(st, context):
    """The settings as the page shows them, with the learner's own paragraphs."""
    cfg, prof = st["config"], st["profile"]
    ratings = {}
    for d, r in prof["domain_self_ratings"].items():
        ratings[d] = r.get("rating") if isinstance(r, dict) else r

    def paragraph(key):
        text = prof[key].strip() if isinstance(prof[key], str) else ""
        return text or None

    # where you are / where you're aiming: the learner's own words with the labels derived for
    # display (null until the learner has written the paragraph)
    level = (
        {"label": prof["journey_label"], "text": paragraph("journey")}
        if paragraph("journey")
        else None
    )
    aim = (
        {"tags": list(prof["aim_tags"] or []), "text": paragraph("aim")}
        if paragraph("aim")
        else None
    )
    return {
        "session_length": cfg["session_minutes"],
        "per_week": cfg["target_sessions_per_week"],
        "region": context["guideline_region"],
        "units": {"labs": cfg["lab_units"], "gases": cfg["blood_gas_units"]},
        "case_style": cfg["case_format"],
        "order": cfg["item_order"],
        "feedback": cfg["feedback_depth"],
        "coding_line": bool(cfg["show_coding"]),
        "review_every_days": cfg["review_interval_days"],
        "reminders": bool(cfg["reminders"]),
        # full or economy (issue #93), and when it was last set: the page's `usage` setting goes by it
        "usage": {"value": usage_mode(cfg), "set_at": cfg["usage_set_at"]},
        # the spacing preset (issue #200), and when it was last set: the page's `spacing` goes by it
        "spacing": {"value": spacing_preset(cfg), "set_at": cfg["spacing_preset_set_at"]},
        # the extras as they take effect, and when one was last set: the page's `extras` goes by it
        "extras": dict(
            {k: v for k, v in extras_status(st).items() if k in EXTRAS},
            # the cards per round set (issue #203), shown whatever the flashcards switch
            cards_per_round=cards_per_round_setting(st),
            set_at=cfg["extras_set_at"],
        ),
        "emphasis": dict(prof["domain_emphasis"]),
        "self_ratings": ratings,
        "level": level,
        "aim": aim,  # {"label", "text"} and {"tags", "text"}
    }


# ---- your tools (issue #439)
#
# The page's "Your tools" tab, shown only to a learner who has set up something beyond rounds: a
# signing page, claims first, a library of their own, or scheduled tasks listed in
# the profile (profile.tools.tasks: the page cannot see tasks). Rows written here, in the page's
# words, so the page names no setting of the ledger. Links are https only.

ARTIFACT_LINK = "https://claude.ai/artifact/%s"

TOOLS_SAY = (
    ("quiz me", "a round"),
    ("prepare my next round", "the next round written now, ready when you are"),
    ("prepare my rounds overnight", "a scheduled task keeps a round ready (and off again)"),
    ("how am I doing?", "your progress review"),
    ("find my cases on sepsis", "past sessions on a topic or a word"),
    ("give me my data", "everything exported, as a backup"),
    ("make sessions 30 minutes", "any setting, in your own words"),
    ("helpers off", "or \u201cdon\u2019t prepare ahead\u201d, and back on"),
)
TOOLS_SAY_CLAIMS = (
    ("no re-reading", "each preparation stops reading bank claims again (and back on)"),
    ("claims first off", "rounds written as before; your claims bank is kept"),
)
TOOLS_SAY_LIBRARY = (("forget my library", "rounds stop looking in your library first"),)
TOOLS_SAY_SIGNING = (
    ("process my comments", "your private comments on the signing page become suggested edits"),
)


def _artifact_link(v):
    """A claude.ai page's link: the link as set, or the link made of its slug; None for neither."""
    if not isinstance(v, str) or not v.strip():
        return None
    v = v.strip()
    if not ARTIFACT_LINK_RE.match(v):  # a slug or a claude.ai link
        return None
    return v if v.startswith("https://") else ARTIFACT_LINK % v


def _page_tasks(prof):
    """profile.tools.tasks as the page shows them; a hand-edited entry out of form is left out."""
    tools = prof.get("tools")
    tasks = tools.get("tasks") if isinstance(tools, dict) else None
    out = []
    for t in tasks if isinstance(tasks, list) else []:
        if isinstance(t, dict) and isinstance(t.get("name"), str) and t["name"].strip():
            out.append(
                {
                    "name": t["name"],
                    "when": t.get("when") if isinstance(t.get("when"), str) else "",
                    "what": t.get("what") if isinstance(t.get("what"), str) else "",
                    "mac": t.get("needs_mac") is True,
                }
            )
    return out


def set_page_link(st, link):
    """`init` and `settings --link`: the address of the learner's page, kept in the ledger."""
    known = _artifact_link(link)
    if not known:
        die("--link must be the Clinical CME page's claude.ai link or its slug")
    st[PAGE_LINK] = known


def page_maintainer(st):
    """The link to a learner's signing page, or None for one who has none."""
    signing = _artifact_link(st["config"].get("claims_signing"))
    if not signing:
        return None
    return {"signing": signing}


def page_bank(st):
    """What Settings show of the learner's own claims bank (#842): counts, the place and what they
    chose on signing, never a claim or a topic. `claims` and `full` (percent of the size at which the
    learner is told that it is large for a page) only for a bank on the page: nobody counts a
    repository's here."""
    cfg, bank = st["config"], bank_status(st)
    here, signing = bank["place"] == BANK_PAGE, cfg.get("claims_signing")
    days = cfg.get("signing_reminder_days")
    mark, deck = bank_started(st) or {}, st.get("deck") if isinstance(st.get("deck"), dict) else {}
    return {
        "repo": None if here else bank["place"],
        "claims": bank.get("claims"),
        "full": bank["bytes"] * 100 // BANK_LARGE_BYTES if here else None,
        "waiting": bank["waiting"],
        "signing": "page" if signing == BANK_PAGE else "own" if signing else None,
        # set up on the page itself, and whether there is a page to sign on at all (#842)
        "signing_on": bool(signing and deck.get("signing")),
        "signing_old": signing_blocked(st),  # entries of an earlier set-up stand on the page
        "can_sign": mark.get("signing") != SIGNING_OWED,
        "reminder_days": SIGNING_REMINDER_DAYS if days is None else days,
        "only_signed": cfg.get("signed_only") is True,
    }


def page_tools(st):
    """What the page's "Your tools" tab shows, or None when the learner has none of them."""
    cfg, prof = st["config"], st["profile"]
    eff = effective_config(cfg)
    first = claims_first(st)
    signing = _artifact_link(cfg.get("claims_signing"))
    place = own_bank(st)
    library = prof.get("library") if isinstance(prof.get("library"), str) else None
    tasks = _page_tasks(prof)
    known = (
        first and place and place.kind == BANK_PAGE
    )  # every learner's: Settings show it by itself
    if not (first and not known or signing or library or tasks):
        return None
    pages = [
        {
            "name": "This page",
            "what": "Your store: the ledger, every session and review, and this page. Rounds read "
            "and save it; Export gives a full backup.",
            "link": _artifact_link(st.get(PAGE_LINK)),
        }
    ]
    if signing:
        pages.append(
            {
                "name": "Signing page",
                "what": "Sign, edit or comment on the claims bank\u2019s claims; your next "
                "preparation reads what you signed there, and \u201cprocess my comments\u201d "
                "turns your comments into suggested edits.",
                "link": signing,
            }
        )
    repos = []
    if library:
        repo = LIBRARY_REPO_RE.match(library)
        repos.append(
            {
                "name": "Your library",
                "what": "Your own guidelines and papers, looked up first when claims are checked. "
                "Private: keep it so.",
                "where": library,
                "link": "https://github.com/" + library if repo else None,
            }
        )
    if place:
        repos.append(
            {
                "name": "Claims bank",
                "what": "Your own bank of checked claims: rounds read from it and add to it. "
                "Private: keep it so.",
                "where": place.repo or "This page",
                "link": "https://github.com/" + place.repo
                if place.repo
                else _artifact_link(st.get(PAGE_LINK)),
            }
        )
    repos.append(
        {
            "name": "The skill\u2019s source",
            "what": "The code, the rulebook and the changelog of these rounds.",
            "where": SKILL_REPO.replace("https://github.com/", ""),
            "link": SKILL_REPO,
        }
    )

    def on(v):
        return "On" if v else "Off"

    settings = [
        {"name": "Claims first", "value": on(first)},
        {"name": "Reading bank claims again", "value": on(claims_reread(st))},
        {"name": "Signing page", "value": "Set" if signing else "Not set"},
        {"name": "Preparing ahead", "value": on(eff.get("prepare_ahead"))},
        {"name": "Helpers", "value": on(eff.get("helpers"))},
        {"name": "Evidence depth", "value": on(eff.get("evidence_ladder"))},
        {"name": "Library", "value": library or "None"},
    ]
    say = list(TOOLS_SAY)
    if first:
        say += TOOLS_SAY_CLAIMS
    if signing:
        say += TOOLS_SAY_SIGNING
    if library:
        say += TOOLS_SAY_LIBRARY
    return {
        "pages": pages,
        "repos": repos,
        "settings": settings,
        "tasks": tasks,
        "say": [{"phrase": p, "what": w} for p, w in say],
    }
