# SPDX-License-Identifier: MIT
# ruff: noqa: E501  (sample sentences stand on one line, as the page gets them)
"""A made-up learner for trying Folio in a browser: `sample(variant, day, owner)` gives the files of the
store and the documents of the database. Nothing here is anyone's data. The medicine is that of the design
drawings (three facts) or plainly invented ("examplol", widgets), so no text of it can pass for a source.

Variants: rich (default) | setup (no page file yet) | first (set up, no round played) | nodeck (rounds, no
cards) | own (the cards live on the older deck page) | done (nothing due today) | broke (three days missed)
| legacy (a store from before the page file) | sign (signs claims on this page, for a bank of 1,900)
| list (the same bank in a private repository, listed beside the page; CME_SAMPLE_CLAIMS=50000: with so many more)
| points (the same, with two decision points proposed to the owner)."""

import datetime as dt
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SKILL = os.path.join(ROOT, "plugins", "clinical-cme", "skills", "clinical-cme")
VARIANTS = (
    "rich",
    "setup",
    "first",
    "nodeck",
    "own",
    "done",
    "broke",
    "legacy",
    "sign",
    "list",
    "points",
)
MARK = "[UNSIGNED: no physician has signed this figure] "
SIGNING = "2026-11-01T08:00:00Z"
DOCUMENTS = (  # what a claim comes from (ADR 0046); the last is a claim from before there were types
    {"type": "guideline", "tier": 1},
    {"type": "review", "tier": 3},
    {"type": "trial", "tier": 2},
    {"type": "teaching", "tier": 3},
    {"tier": 1},
)
CLINICAL = [
    (
        "In hyperkalaemia with ECG changes, intravenous {{c1::calcium}} protects the heart. It does not"
        " lower the potassium.",
        "Give it first when the ECG has changed. The effect is quick and short, so lower the potassium by"
        " other means at the same time.",
        "Sample guideline, hyperkalaemia, 2023",
        "RENAL-03",
        "RENAL-03a",
    ),
    (
        "In chronic hyponatraemia, sodium rises by no more than {{c1::10 mmol/L}} in the first 24 hours.",
        "The limit is on the rise, not on the level you reach.",
        "Sample guideline, hyponatraemia, 2014. https://example.org/hyponatraemia",
        "RENAL-02",
        "RENAL-02b",
    ),
    (
        "A low urine sodium says that the {{c1::kidney senses low flow}}, in dehydration and also in heart"
        " failure.",
        "Let the examination decide between them.",
        "Sample textbook, 2022",
        "RENAL-01",
        "RENAL-01a",
    ),
]


def blueprint():
    """data/blueprint.json, made from the skill's own default blueprint."""
    with open(os.path.join(SKILL, "templates", "blueprint.json"), encoding="utf-8") as fh:
        raw = json.load(fh)
    areas = []
    for aid, a in raw.items():
        if not isinstance(a, dict) or "topics" not in a:
            continue
        topics = []
        for tid, t in a["topics"].items():
            subs = (a.get("subtopics") or {}).get(tid) or {}
            topics.append(
                {
                    "id": tid,
                    "label": t if isinstance(t, str) else t["label"],
                    "subtopics": [
                        {"id": sid, "label": u["label"], "points": list(u.get("points") or [])}
                        for sid, u in subs.items()
                    ],
                }
            )
        areas.append({"id": aid, "name": a.get("name", aid), "topics": topics})
    return {"schema": 1, "areas": areas}


def session(i, day, title, score, mix, topics, reflected=True):
    return {
        "id": "S%04d" % i,
        "date": day,
        "title": title,
        "summary": "A made-up round: what matters is the first decision, and the reason for it.",
        "tags": [t for t, _ in topics] + ["premature-closure"],
        "topics": [t for t, _ in topics],
        "score": score,
        "minutes": 48 + i % 30,
        "format": "unfolding",
        "mix": mix,
        "drill": None,
        "reflected": reflected,
    }


EXPLAINED = {  # what a round has under the hood (rule 17), made up
    "title": "How a mainspring gives the same push all day",
    "text": "\n\n".join(
        [
            "The widget in the case ran slow towards evening, although nothing in it was broken. Why it "
            "does so lies in its mainspring.",
            "A mainspring is a strip of steel wound into a barrel. Winding bends every part of the strip a "
            "little more than it lay before, and the steel resists that bend. What the hand gives in a minute "
            "is kept as strain in the metal, and is paid back as a push on the barrel's wall. The push is "
            "largest when the strip lies tightly round the arbor and smallest when it has opened against "
            "the wall. A widget driven straight from the barrel would therefore run fast in the morning and "
            "slow at night.",
            "### Why the push does not simply fall",
            "Between the two ends there is a long stretch in which the push hardly changes. The coils lie "
            "apart there, and each turn of the barrel lets a new piece of the strip go free while the rest "
            "keeps its bend. Makers use that stretch alone: a small cross on the barrel stops the winding "
            "before the coils lock, and stops the running before the strip lies against the wall. "
            "**The first and the last turns are thrown away on purpose.**",
            "An older answer was the fusee, a cone with a chain. The spring pulls on the cone's narrow end "
            "while it is strong, and on its wide end when it is weak, so the longer lever makes up for the "
            "weaker pull. It works well, and it is thick, dear and slow to wind, which is why it was given "
            "up once steel could be made that loses little of its push.",
            "### What the escapement adds",
            "The push still varies a little, and the balance has to be told nothing of it. The escapement "
            "touches the balance only near the middle of its swing, where a stronger or weaker push changes "
            "how far it swings and hardly how long it takes. A swing that is a little wider takes almost the "
            "same time, as long as the hairspring is even. So the train may pull harder in the morning "
            "without the hands running ahead.",
            "That leaves the oil. As it thickens, more of the push is lost on the way to the balance, and "
            "the swing becomes narrow enough for the small differences to show. The widget in the case had "
            "been oiled nine years before: its spring was sound, its stop work was in place, and the swing "
            "at the end of the day was half of what it was after winding.",
        ]
    ),
    "sources": [
        {"title": "Springs and barrels, chapter 4", "by": "Sample guild", "year": 2023, "link": "https://example.org/springs", "expert": True},
        {"title": "How the balance keeps its time: a teaching article with a title that is as long as they come", "by": "Journal of made-up widgets", "year": 2021, "link": "https://example.org/balance", "expert": True},
        {"title": "Guideline on widget oil", "by": "Widget society", "year": 2025, "link": None},
    ],
}  # fmt: skip


def transcript(s):
    """A session document with every heading the log has, a long table, and Markdown that must stay text."""
    return dict(
        s,
        transcript="""### Questions — as presented

**Q1.** A 68-year-old woman has had two weeks of fatigue and nausea. She takes a thiazide. Her sodium is 112 mmol/L. She is drowsy and has had no seizure. You treat her, and 20 hours later the sodium is 123 mmol/L.

What do you do now?

**Q2.** A widget has stopped. Which part do you look at first, and why?

### Your answers — questions (verbatim)

**Q1.** Carry on as planned. We are aiming for 130 and she is only at 123, so there is still some way to go.

**Q2.** The spring, i think. Its <b>always</b> the spring.

### Feedback — questions (as sent)

**Q1 — 2.5 of 5**

① The sodium has risen by 11 mmol/L in 20 hours. That is past the limit of 10 mmol/L for the first 24 hours, so active correction stops now.

② You judged the treatment by the level still to be reached. The danger lies in the speed of the rise, whatever the level.

③ Stop what is raising the sodium, ask for expert advice on bringing it down again, and measure it often.

| Element | Your answer | What was looked for | Weight | Score |
|---|---|---|---|---|
| Recognises the rise | Not mentioned | 11 mmol/L in 20 hours is past the limit | 2 | 0 |
| Stops correction | Carries on | Stop, and say why the speed matters more than the level | 2 | 0.5 |
| Plan | "still some way to go" | Expert advice, frequent samples | 1 | 0.5 |

**Q2 — 4.0 of 5**

① The spring is right. ② You did not say why: a widget without tension cannot turn.

### Case — as presented

A 59-year-old man on haemodialysis has missed a session. Potassium is 7.4 mmol/L and the QRS is wide.

### Your answers — case (verbatim)

calcium first. then insulin and glucose, and call the dialysis nurse

### Feedback (as sent)

Calcium first was right. It protects the heart and leaves the potassium where it is.

- Move potassium into the cells with insulin and glucose.
- Arrange urgent dialysis to remove it.

#### Read more

[Sample guideline, hyperkalaemia](https://example.org/k), section 9. [Not a link](javascript:alert(1))

## Round summary

**Remember**

- Limit the rise in sodium, not the level you reach.
- Calcium protects the heart and leaves the potassium where it is.
- A widget without tension cannot turn.

**Scores:** sodium 2.5 · widgets 4.0 · hyperkalaemia (case) 3.5. Round 3.3.
""",
        closing="""### Reflection (verbatim)

I looked at the target and forgot the clock.

### Coded analysis

DG 2 · PR 1 · DDX 1 · TEST 2 · META 0 · MGMT 1

- Q1: management, conceptual, premature closure.
""",
    )


def cards(day, variant):
    """The database's cards: every state the deck knows, with review logs that make a chain."""
    today = dt.date.fromisoformat(day)

    def ago(n):
        return (today - dt.timedelta(days=n)).isoformat()

    gap = {"broke": (1, 4)}.get(variant, (12, 13))  # days ago without a review: [from, to)
    out = {}
    for n in range(44):
        text = CLINICAL[n] if n < 3 else None
        cid = "cme-sample-%02d" % n
        c = {
            "id": cid,
            "fact": "sample-%d/setting/dose" % n,
            "item": "Q%d" % (n % 4 + 1),
            "type": "mcq",
            "topic": text[3] if text else ("HEME-01", "ID-02", "GI-01", "CARD-02")[n % 4],
            "subtopic": text[4] if text else None,
            "tags": [text[3] if text else ("HEME-01", "ID-02", "GI-01", "CARD-02")[n % 4]],
            "context": text[1] if text else "Examplol is made up, and so is this line about it.",
            "cloze": text[0]
            if text
            else (
                "Examplol for the wobbly widget: {{c1::%d mg}} by mouth, once a day." % (n * 5),
                "The first sign of a widget running dry is {{c1::a high, thin note}}, before it stops.",
                "Do not oil a widget in the first {{c1::%d minutes::how long}} after it has stopped."
                % n,
                "Of three widgets that turn, the one to replace is {{c1::the quiet one}}.",
            )[n % 4],
            "source": text[2]
            if text
            else "Sample guild of widgets, handbook. https://example.org/w%d" % n,
            "date": "2024",
            "guideline": None,
            "status": "verified",
            "from_gap": n % 9 == 0,
            "gap": None,
            "session": "S%04d" % (40 + n % 4),
            "released": ago(50 - n),
            "update": None,
            "backfill": n % 11 == 5,
            "figure": None,
            "replaces": None,
            "unsigned": False,
            "rests_on": [],
            "state": "review",
            "due": ago(n % 5) if n % 2 == 0 and variant != "done" else ago(-1 - n % 17),
            "s": 6.0 + n,
            "d": 5.0,
            "last": ago(7 + n % 9),
            "reps": 4,
            "lapses": 2 if n % 13 == 4 else 0,
            "added": ago(48 - n),
            "log": [[ago(k), 3, 6, 9] for k in range(47 - n if n < 40 else 5, 0, -7)],
            "flag": None,
            "suggestion": None,
            "reply": None,
            "retired": False,
            "suspended": False,
            "n": n,
        }
        out[cid] = c
        c["log"] = [
            r for r in c["log"] if not gap[0] <= (today - dt.date.fromisoformat(r[0])).days < gap[1]
        ]
        c["reps"] = len(c["log"])
        if c["log"]:
            c["last"] = c["log"][-1][0]
        if n % 3 == 0:
            c["signed"] = {"on": ago(9)}
        elif n % 3 == 1:
            c["signed"] = False
    names = list(out)
    out[names[1]].update(
        rests_on=[
            {
                "id": "rnd-0123456789abcdef",
                "point": "WID-01a#2",
                "kind": "threshold",
                "tier": 1,
                "standing": "checked",
                "statement": "In chronic hyponatraemia, sodium rises by no more than 10 mmol/L in the first 24 hours.",
                "source": {"title": "Sample guideline", "body": "Sample guild", "year": 2024},
                "locator": "Section 5",
                "url": "https://example.org/hyponatraemia",
                "anchor": "no more than",
            }
        ]
    )
    for k in names[30:38]:  # new cards
        out[k].update(state="new", due=None, s=None, d=None, last=None, reps=0, lapses=0, log=[])
        if variant == "done":
            out[k].update(released=ago(-1), retired=True)
    out[names[6]].update(cloze=MARK + out[names[6]]["cloze"], unsigned=True, signed=False)
    out[names[8]].update(
        reply={
            "text": "Say it is for adults",
            "reason": "The source gives one dose for all ages.",
            "on": ago(4),
        }
    )
    out[names[10]].update(suggestion={"text": "Add the maximum dose", "on": ago(2)})
    figure = {
        "link": "https://example.org/figure",
        "source": "Sample atlas, plate 4",
        "look": "the bent spring at the lower left",
    }
    for k in (names[12], names[14], names[16]):
        out[k]["figure"] = dict(figure)
    out[names[18]].update(retired=True)
    out[names[20]].update(retired=True)
    out[names[22]].update(suspended="flagged", flag={"on": ago(3)})
    out[names[24]].update(suspended="source_changed")
    out[names[26]].update(gone=ago(5), deleted={"on": ago(5), "old": False})
    text = "An old card: a widget has {{c1::three}} parts, of which {{c2::one}} turns."
    for b in (1, 2):
        out["cme-old.c%d" % b] = dict(
            out[names[40]],
            id="cme-old.c%d" % b,
            statement="cme-old",
            blank=b,
            fact="old-widget/parts",
            cloze=text,
            log=list(out[names[40]]["log"]),
        )
    return out


JPEG = (  # a grey square
    "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8M"
    "CgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k="
)


def database(day, variant, owner):
    db = {}
    if variant in ("setup", "first", "nodeck", "own", "legacy"):
        return db
    deck = cards(day, variant)
    db.update({"cards/" + k: v for k, v in deck.items()})
    today = dt.date.fromisoformat(day)
    live = [
        c
        for c in deck.values()
        if not (c.get("gone") or c["retired"] or c["suspended"] or c["flag"])
    ]
    db["deck/summary"] = {
        "format": 1,
        "version": "1.7.2",
        "updated": day,
        "total": len([c for c in deck.values() if not c.get("gone")]),
        "new": len([c for c in live if c["state"] == "new"]),
        "new_left": 15,
        "new_per_day": 15,
        "retention": 0.9,
        "due_from": day,
        "due_cum": [
            len(
                [
                    c
                    for c in live
                    if c["due"] and c["due"] <= (today + dt.timedelta(days=k)).isoformat()
                ]
            )
            for k in range(30)
        ],
        "merged": ["S0040", "S0041", "S0042", "S0043"],
    }
    db["deck/settings"] = {"new_per_day": 15, "retention": 0.9}
    pic = "cme-sample-14"
    db["figures/" + pic] = {"id": pic, "image": JPEG, "w": 1, "h": 1, "bytes": 160, "added": day}
    db["figure-marks/" + pic] = {"id": pic, "image": True, "skip": None, "on": day}
    db["figure-marks/cme-sample-16"] = {
        "id": "cme-sample-16",
        "image": False,
        "skip": day,
        "on": day,
    }
    if owner:
        db["deck/signing"] = {"since": SIGNING}
    return db


def page(day, variant, owner, areas):
    """data/page.json as references/page_state.md §7 has it, with what Folio adds."""
    today = dt.date.fromisoformat(day)

    def ago(n):
        return (today - dt.timedelta(days=n)).isoformat()

    names = {t["id"]: t["label"] for a in areas for t in a["topics"]}
    subs = {s["id"]: s["label"] for a in areas for t in a["topics"] for s in t["subtopics"]}
    base = {
        "schema": 1,
        "page_version": "6.1.1",
        "gen": 14,
        "updated": day,
        "who": {
            "name": "Dr Example",
            "role": "attending",
            "specialty": "Internal medicine",
            "subspecialty": None,
            "practice": ["ward"],
        },
        "totals": {
            "topics": 0,
            "mean_mastery": None,
            "since": day,
            "sessions": 0,
            "mean_score": None,
        },
        "sessions": [],
        "topics": [],
        "round": {
            "mix": {"mcqs": 0, "focused": 3, "case": True},
            "set_at": "2026-10-08T09:12:00Z",
            "minutes": 55,
            "minutes_per": {"mcq": 5, "focused": 10, "case": 25},
            "limits": {"mcqs": [0, 10], "focused": [0, 6]},
            "timed_rounds": 0,
            "time_hint": None,
        },
        "block": None,
        "reviews": [],
        "next_review": None,
        "deck": None,
        "library": [],
        "positions": [],
        "misconceptions": [],
        "maintainer": None,
        "settings": {
            "session_length": 60,
            "per_week": 3,
            "region": "International",
            "units": {"labs": "SI", "gases": "kPa"},
            "case_style": "unfolding",
            "order": "mcqs_first",
            "feedback": "detailed",
            "coding_line": True,
            "review_every_days": 42,
            "reminders": False,
            "emphasis": {"RENAL": 1.5},
            "self_ratings": {"CARD": 3},
            "level": {"label": "attending", "text": "I have looked after widgets for eight years."},
            "aim": {"tags": ["keep up to date"], "text": "Stay current, and miss fewer springs."},
            "usage": {"value": "full", "set_at": None},
            "spacing": {"value": "balanced", "set_at": None},
            "extras": {
                "flashcards": True,
                "listening": True,
                "under_the_hood": True,
                "basis_questions": False,
                "cards_per_round": 40,
                "set_at": None,
            },
        },
        "tools": None,
        "websites": [],
    }
    if variant == "first":
        return base
    titles = [
        ("Sickle cell crisis, immunotherapy toxicity, transfusion", {"mcqs": 0, "focused": 3, "case": True}),
        ("Sodium, stones and the swollen joint", {"mcqs": 0, "focused": 2, "case": True}),
        ("Upper GI bleeding and anticoagulant restart", {"mcqs": 2, "focused": 0, "case": True}),
        ("Penicillin allergy, seizure, and a case in cardiology", {"mcqs": 1, "focused": 3, "case": True}),
        ("The widget that would not turn, and what a very long title does on a narrow screen", {"mcqs": 3, "focused": 1, "case": False}),
    ]  # fmt: skip
    pairs = [t for t in names.items()]
    rounds = []
    for k in range(26):
        title, mix = titles[k % len(titles)]
        when = ago((1, 2, 2, 3)[k] if k < 4 else k * 3 if k < 25 else 380)
        some = [pairs[(k * 3 + j) % len(pairs)] for j in range(3)]
        rounds.append(
            session(43 - k, when, title, round(2.4 + (k * 7 % 23) / 10, 1), mix, some, k != 2)
        )
    tested = pairs[:9] + [p for p in pairs if p[0].startswith("RENAL")]
    cal = ("overconfident", "aligned", "underconfident", "not_rated")
    topics = [
        {
            "id": tid,
            "label": label,
            "mastery": round(2.2 + (k * 5 % 27) / 10, 1),
            "last": ago(1 + k * 2),
            "calibration": cal[k % 4],
            "subtopics": [
                {"id": s, "label": subs[s], "mastery": 3.0, "last": ago(1 + k * 2)}
                for s in subs
                if s.startswith(tid)
            ][:2],
        }
        for k, (tid, label) in enumerate(tested)
    ]
    kinds = [
        dict(kind="listening", title="Sample podcast on widgets", link="https://pod.link/1", minutes=52, show="Sample show, episode 161", apple="https://podcasts.apple.com/x"),
        dict(kind="reading", title="Sample guideline, red cell widgets", link="https://example.org/read", minutes=8, section="section 9 and its table"),
        dict(kind="figures", title="A bent spring", link="https://example.org/fig", minutes=None, source="Sample atlas (sign-in)", look="the lower left corner"),
        dict(kind="under_the_hood", title="Why a spring misleads", text="A spring **stores** what the hand gave it.\n\nThat is why it can turn after you let go."),
    ]  # fmt: skip
    long = dict(kind="under_the_hood", title=EXPLAINED["title"], text="", minutes=2)
    library = [
        dict(x, session=s["id"], date=s["date"], topic=s["topics"][0], label=names[s["topics"][0]])
        for n, s in enumerate(rounds[:6])
        for x in (kinds if n > 2 else kinds[:-1] + [long])  # the older rounds had a note
    ]
    base.update(
        sessions=rounds,
        topics=topics,
        library=library,
        totals={"topics": len(topics), "mean_mastery": 3.4, "since": ago(12), "sessions": 4, "mean_score": 3.5},
        block={"theme": "RENAL", "name": "Nephrology", "done": 4, "length": 12},
        reviews=[
            {"date": ago(12), "title": "Second review", "headline": "Rounds S0029 to S0039, with the deep analysis"},
            {"date": ago(60), "title": "First review", "headline": "Rounds S0001 to S0028"},
        ],
        next_review=(today + dt.timedelta(days=39)).isoformat(),
        positions=[
            {
                "id": "P0001",
                "topic": "GI-01",
                "label": names.get("GI-01", "GI bleeding"),
                "point": "When to start again",
                "text": "I restart within a week when the bleeding widget is fixed.",
                "set": ago(2),
                "confirmed": ago(2),
            }
        ],
        websites=["www.example-society.org", "*.example-journal.com"],
        bank={
            "repo": None, "claims": 1284, "full": 5, "waiting": 1, "signing": None, "reminder_days": 7,
            "only_signed": False,
        },
        misconceptions=[
            {"id": "M-G0001", "topic": "RENAL-01", "subtopic": "RENAL-01a", "had": "You read a low urine sodium as proof of dehydration.", "right": "It is also low in heart failure and cirrhosis.", "session": "S0042", "item": "Q1", "point": "②"},
            {"id": "M-G0002", "topic": "RENAL-02", "subtopic": "RENAL-02b", "had": "You corrected towards a target sodium.", "right": "The limit is on the rise in 24 hours, not on the level you reach.", "session": "S0043", "item": "Q1", "point": "②"},
            {"id": "M-G0003", "topic": "RENAL-03", "subtopic": "RENAL-03a", "had": "You gave calcium to lower the potassium.", "right": "It protects the heart and leaves the potassium where it is.", "session": "S0043", "item": "case", "point": None},
        ],
    )  # fmt: skip
    if variant != "nodeck":
        base["deck"] = {
            "url": "https://claude.ai/artifact/00000000-0000-4000-8000-000000000001",
            "cards_due": 24,
            "as_of": ago(1),
            "struggling": 2,
            "recall": [
                {
                    "topic": t["id"],
                    "label": t["label"],
                    "reviews": 148 - 9 * k,
                    "recalled": 94 - 2 * k,
                }
                for k, t in enumerate(sorted(topics, key=lambda t: t["id"])[:6])
            ],
            "recall_days": 90,
            "home": "own" if variant == "own" else "page",
        }
    if owner:
        base["maintainer"] = {
            "signing": "https://claude.ai/artifact/00000000-0000-4000-8000-000000000002",
        }
        base["tools"] = {
            "pages": [{"name": "This page", "what": "Your rounds and cards", "link": "https://claude.ai/artifact/x", "where": "claude.ai"}],
            "repos": [{"name": "Sample repository", "what": "Where the skill is made", "link": "https://example.org/repo", "where": "example.org"}],
            "settings": [{"name": "Claims first", "value": "On"}],
            "tasks": [{"name": "Prepare the next round", "when": "Every night", "what": "Writes it ahead", "mac": True}],
            "say": [{"phrase": "quiz me", "what": "Starts a round"}],
        }  # fmt: skip
    return base


def bank(files, database, day):
    """A claims bank of the learner's own on the page (#841): cards that rest on its claims, one that decided an
    answer, and 1,900 others in 64 parts."""
    kinds = ("dose", "threshold", "recommendation", "epidemiology")

    def claim(n, standing="checked"):
        point = "WID-%02d%s#%d" % (n % 90 + 1, "abc"[n % 3], n % 5 + 1)
        text = (
            "Examplol for a wobbly widget is started at %d mg once a day." % (n % 40 * 5 + 5),
            "A widget is taken out of use when its wobble is above %d mm on two readings."
            % (n % 9 + 2),
            "Offer a new spring before a new widget when the case is sound (made-up claim %d)." % n,
            "About one widget in %d stops within a year of being oiled." % (n % 12 + 3),
        )[n % 4]
        out = {
            "id": "rnd-%016x" % n,
            "point": point,
            "statement": text,
            "kind": kinds[n % 4],
            **DOCUMENTS[n % len(DOCUMENTS)],
            "source": {"title": "Handbook of widgets", "body": "Sample guild", "year": 2024},
            "locator": "p. %d, Table %d" % (n % 200 + 1, n % 9 + 1),
            "url": "https://example.org/handbook#%d" % n,
            "anchor": "wobble",
            "standing": standing,
        }
        if n % 7 == 0:
            out["fulltext_url"] = "https://example.org/full/%d.pdf" % n
        return out

    cards = [c for k, c in sorted(database.items()) if k.startswith("cards/")]
    for n, c in enumerate(cards[:24]):
        c["rests_on"] = [
            claim(n // 2, "contested" if n == 6 else ("checked", "corroborated")[n % 2])
        ]
    packed = {}
    for n in range(1900):
        c = claim(
            n,
            "contested"
            if n % 97 == 0
            else "signed"
            if n % 5 == 4
            else ("checked", "corroborated")[n % 2],
        )
        sub = c["point"].split("#")[0]
        part = "%02x" % (int(hashlib.sha256(sub.encode()).hexdigest(), 16) % 64)
        packed.setdefault(part, {}).setdefault("claims/WID/%s.jsonl" % sub, []).append(
            json.dumps(c)
        )
    for part, held in packed.items():
        files["data/bank/%s.json" % part] = {
            "kind": "claims_bank_part", "v": 1, "part": part,
            "files": {rel: "\n".join(lines) + "\n" for rel, lines in held.items()},
        }  # fmt: skip
    files["data/bank/bank.json"] = {
        "kind": "claims_bank_index",
        "v": 1,
        "parts": {p: {} for p in packed},
    }
    files["cards/index.json"]["signing_own"] = {
        "bank": "page", "merged": None, "waits": True,
        "use": True, "answers": [{k: claim(n)[k] for k in ("id", "point")} for n in (40, 41, 45)],
    }  # fmt: skip
    # as the engine lists them: the doses and thresholds on cards, one that decided an answer, and a
    # recommendation that holds a figure
    on_cards = [n for n in range(12) if n % 4 < 2 and n != 3]
    files["cards/to_sign.json"] = {
        "schema": 1,
        "claims": [dict(claim(60), cards=1)],
        "use": [dict(claim(n), cards=2, answer=False) for n in on_cards]
        + [dict(claim(n), cards=0, answer=True) for n in (40, 46)],
    }
    files["data/page.json"].update(signing_view=True, maintainer=None)
    files["data/page.json"]["bank"].update(signing="page", signing_on=True, can_sign=True)
    return files, database


def listed(files, database, day, extra=0, proposed=False):
    """The same bank in a private repository (#775): the page has no part of it, but the list that the
    weekly job made of all of it (signing_list.py), the owner's comment and the edit suggested from it.
    `extra`: so many claims more. `proposed`: two decision points proposed to the owner (#808)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    import signing_list

    claims, readings = [], {}
    for rel in [r for r in files if r.startswith("data/bank/")]:
        for text in (files.pop(rel).get("files") or {}).values():
            claims += [json.loads(x) for x in text.splitlines()]
    shape = {c["kind"]: c for c in claims if c["standing"] == "checked"}
    kinds = sorted(shape)
    for n in range(extra):
        c = shape[kinds[n % len(kinds)]]
        point = "%s-%02d%s" % (
            ["CARD", "RHEUM", "NEURO", "HEME", "WID"][n % 5],
            n % 40 + 1,
            "ab"[n % 2],
        )
        more = {"id": "whl-%012x" % n, "point": point, "locator": "p. %d" % n}
        claims.append(dict(c, statement=c["statement"] + " Made-up claim %d." % n, **more))
    for n, c in enumerate(claims):
        sub = c["point"].split("#")[0]
        rows = [{"date": "2026-12-%02d" % (n % 9 + 1), "verdict": "agree", "exact": "0"}] * (n % 3)
        if c["standing"] == "contested":
            rows = rows + [
                {"date": "2026-12-12", "verdict": "disagree", "says": "The table says 7 mg."}
            ]
        if c["standing"] == "signed":
            c["signed"] = "2026-12-%02d" % (n % 9 + 1)
        readings[sub, c["id"]] = rows
    behind = [c["id"] for c in claims if c["standing"] == "checked"][:4]
    point = {"subtopic": "RENAL-02b", "tag": "Sample guild 2024", "uncited": 1, "claims": behind}
    texts = (
        "Whether a widget with a thin note is taken out of use",
        "When a bent spring is replaced",
    )
    points = [
        dict(point, id="pp-0000000%d" % n, text=text, state="open") for n, text in enumerate(texts)
    ]
    points[1].update(tag="", uncited=4)
    docs = signing_list.build(
        claims,
        readings,
        None,
        "2026-12-13T22:41:00Z",
        "2026-12-20T23:10:00Z",
        points=points if proposed else (),
    )
    files.update(docs)
    index = files["cards/index.json"]
    was = index.pop("signing_own")
    index["signing_list"] = dict({k: was[k] for k in ("use", "waits", "answers")}, bank="github")
    c = next(c for c in claims if c["id"] == "rnd-%016x" % 50)
    note = {"at": "2026-12-15T08:00:00.000Z", "text": "I think this is on another page."}
    database["private/" + c["id"]] = {
        "id": c["id"], "claim": c["id"], "point": c["point"], "passage": None, "comments": [note],
    }  # fmt: skip
    database["suggestions/%s-1" % c["id"]] = {
        "claim": c["id"], "point": c["point"], "from": note["at"], "status": "open", "at": day,
        "old": {"locator": c["locator"]}, "new": {"locator": "p. 77, Table 2"}, "why": "It is in Table 2.",
    }  # fmt: skip
    files["data/page.json"].pop("signing_view")
    files["data/page.json"]["maintainer"] = {
        "signing": "https://claude.ai/artifact/00000000-0000-4000-8000-000000000002",
    }  # fmt: skip
    files["data/page.json"]["bank"].update(repo="made-up/bank", claims=None, signing="own")
    return files, database


def sample(variant="rich", day="2026-12-22", owner=True):
    """({path: document} of the store, {path: document} of the database)."""
    assert variant in VARIANTS, "variant: one of " + ", ".join(VARIANTS)
    day = re.fullmatch(r"\d{4}-\d{2}-\d{2}", day).group(0)
    if variant == "setup":
        return {}, {}
    areas = blueprint()
    doc = page(day, variant, owner, areas["areas"])
    files = {"data/page.json": doc, "data/blueprint.json": areas, "data/state.json": {"schema": 4}}
    for k, s in enumerate(doc["sessions"]):
        if k == 5:  # only its summary was kept, with a link to its transcript elsewhere
            files["data/sessions/%s.json" % s["id"]] = dict(s, url="https://example.org/doc")
        elif k != 6:  # the seventh has no document at all
            more = {"under_the_hood": EXPLAINED} if k < 3 else {}
            files["data/sessions/%s.json" % s["id"]] = dict(transcript(s), **more)
    for r in doc["reviews"]:
        files["data/reviews/%s.json" % r["date"]] = dict(
            r,
            report="## What holds\n\nYou look at the spring first.\n\n## What keeps slipping\n\n| Pattern | Times |\n|---|---|\n| Closing early | 4 |\n| Reading the target, not the clock | 3 |\n\nWatch the clock.",
        )
    if variant == "legacy":
        return {"data/index.json": {"sessions": doc["sessions"], "reviews": []}}, {}
    if doc["deck"] and doc["deck"]["home"] == "page":
        files["cards/index.json"] = {"schema": 1, "sessions": ["S0040", "S0041", "S0042", "S0043"]}
        if owner:
            files["cards/index.json"]["signing"] = SIGNING
    held = database(day, variant, owner)
    if variant in ("list", "points"):
        more = int(os.environ.get("CME_SAMPLE_CLAIMS") or 0)
        return listed(*bank(files, held, day), day, more, variant == "points")
    return bank(files, held, day) if variant == "sign" else (files, held)
