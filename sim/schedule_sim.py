#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Scheduler simulation (issue #195): spacing strategies played over many rounds, no LLM anywhere.

The LLM harness beside this file (simulate.py) plays one round with an examiner agent and a
learner persona. This tool instead drives the engine's own planning (plan_round) and recording
(record_round, with the reflection, then deck_feedback as a close does) for a year of rounds, with
a scripted learner whose answers depend on the topic and on the time since it was last seen. It
is a developer tool: it lives here, never in the plugin, and writes only into its output folder.

    python3 sim/schedule_sim.py                               # S0, synthetic learner, 5 seeds
    python3 sim/schedule_sim.py --strategy sim/strategies/S0.json --seeds 1-9
    python3 sim/schedule_sim.py --strategy S0 --strategy S4 --seeds 1-10 --weeks 52,104
    python3 sim/schedule_sim.py --learner replay --ledger ~/private/state.json   # never commit it

A **strategy** is a JSON file (sim/strategies/): {"name", "label", "note", "config"}. `config` is
laid over the ledger's settings before the first round: `intervals_days`, `spacing` (the spacing
policy's fields, cme_engine/spacing.py, spacing_policy.md §4.3) or any other setting. A strategy names
what differs from the engine's base spacing (the constants, every ledger's spacing until the presets
of #200), which `apply_strategy` lays down first as the learner's own; S0, the base, has an empty
config. The learner's presets are three of them: Focused is S7, Balanced S4, Wide S6
(tests/test_spacing_presets.py holds them equal). A later switch (fact-miss routing #196, card pull-forward #197,
nearness weights #198) is one more key under config.spacing: the strategy format does not change.
S0-S8 (sim/strategies/) are the nine strategies of #191; their results are in
sim/reports/spacing-strategies-2026-12/ (#199). The scripted examiner writes a gap for every score
of 2 or less; with fact_misses_to_cards on, the engine drops it for a fact-only miss, the main
decision right or wrong (#228), as it does for a real examiner.

**Learners**: `synthetic` (iv), a new learner on the default blueprint and default settings doing
one round a week; `replay` (i), the ledger at --ledger, continued from the day after its last
round with the learner's latent knowledge started from its record. Learner data is the
learner's: run a replay privately and never commit the ledger or the run folder.

**The scripted learner.** Each sub-topic (a topic in a one-level blueprint) has a baseline the
learner knows from practice, a level and a stability: knowledge = baseline + (level - baseline) *
exp(-days since last seen / stability). A round's feedback raises the level and the stability. A
share of each sub-topic is facts; while it has cards, the facts are held at the topic's card
retention. Scores, MCQ answers, confidence, comfort and error coding (`knowledge` with a
knowledge_type for a fact miss) are sampled from the knowledge. Cards are released per item
(capped by the plan's card_caps) and reviewed on a simple doubling schedule with the topic's
retention; a card that lapses STRUGGLING_LAPSES times is struggling and reaches the engine in the
deck summary at the next close, as the deck page would send it.

**Measures** (one record per strategy x learner; medians over the seeds):
1. `same_subtopic_8w`: tested sub-topics that came back within 8 weeks of an earlier test (count,
   share of sub-topics tested, and the returns counted one by one); beside it `same_disease_8w`,
   the same for the blueprint topic (the disease), since near-identical scenarios can sit on
   different sub-topics of one disease;
2. `blueprint_touched`: share of the blueprint's topics (the diseases) tested by 3 and 12 months;
3. `cards_per_week`: cards released per week (each round held to the plan's cards_per_round,
   gap items first, as save holds it), beside the deck's new-cards-per-day setting;
4. `card_pullbacks`: topics whose due date the close's deck step moved earlier (struggling cards
   pulling their topic back, #197, config.spacing.card_pullback_days; 0 under today's rules), and
   beside it `deck_gap_retests`, the items that retested a gap a struggling card opened;
5. `retention`, so that a wider spread is not bought with forgetting: the learner's mean knowledge
   of the sub-topics tested a week after the last round, its rise over what practice gave, and
   that rise summed per sub-topic of the blueprint (`blueprint_gain`: breadth and retention).

`--weeks` takes one run length or several (52,104): one record per strategy x learner x length.
Output: <out>/results.json and <out>/summary.md (default out: sim/runs/schedule-<strategies>/,
never committed).
"""

import argparse
import copy
import datetime as dt
import importlib.util
import json
import math
import os
import random
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STRATEGIES_DIR = os.path.join(HERE, "strategies")
DEFAULT_BLUEPRINT = os.path.join(
    ROOT, "plugins", "clinical-cme", "skills", "clinical-cme", "templates", "blueprint.json"
)
SYNTHETIC_START = dt.date(2027, 1, 4)  # a Monday; the date does not matter, only the spacing
RETURN_WINDOW_DAYS = 56  # measure 1: back within 8 weeks
TOUCHED_AT_DAYS = {"3_months": 91, "12_months": 364, "24_months": 728}  # measure 2
LEARNERS = ("synthetic", "replay")


def load_engine():
    """The engine's names as one namespace, loaded by path as the maintainer's tools load it."""
    spec = importlib.util.spec_from_file_location(
        "maintain_for_schedule_sim", os.path.join(ROOT, "maintain.py")
    )
    maintain = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maintain)
    return maintain.cme


cme = load_engine()

# ---------------------------------------------------------------- strategies


def load_strategy(path):
    """A strategy file: {"name", "label", "note", "config"}; a bare name is looked up in
    sim/strategies/. Its config.spacing is checked as `settings --config` checks it."""
    if not os.path.isfile(path):
        path = os.path.join(STRATEGIES_DIR, path + ".json")
    with open(path, encoding="utf-8") as fh:
        s = json.load(fh)
    if not isinstance(s, dict) or not s.get("name") or not isinstance(s.get("config", {}), dict):
        raise SystemExit("%s: a strategy is {name, label, note, config: {…}}" % path)
    spacing = s.get("config", {}).get("spacing")
    if spacing is not None:
        problems = cme.spacing_problems(spacing)
        if problems:
            raise SystemExit("%s: %s" % (path, "; ".join(problems)))
    s.setdefault("label", s["name"])
    s.setdefault("note", "")
    s.setdefault("config", {})
    return s


def base_spacing():
    """The engine's base spacing named in full, as a learner's own settings (which any preset
    leaves alone): what a strategy's config is laid over."""
    policy = cme.spacing_defaults()
    spacing = {}
    for name in cme.SPACING_SETTINGS:
        v = getattr(policy, name)
        spacing[name] = (
            list(v) if name == "intervals_days" else dict(v) if isinstance(v, tuple) else v
        )
    return {"spacing": spacing}


def apply_strategy(st, strategy):
    """Lay the base spacing, then the strategy's config, over the ledger's settings (spacing
    merged field by field)."""
    cfg = st["config"]
    cfg.update(base_spacing())
    for k, v in strategy["config"].items():
        if k == "spacing" and isinstance(v, dict):
            cfg["spacing"] = dict(cfg.get("spacing") or {}, **v)
        else:
            cfg[k] = copy.deepcopy(v)


# ---------------------------------------------------------------- the scripted learner

# What the learner model takes as given (not a strategy: the same learner meets every strategy)
LEARNER_MODEL = {
    "baseline": (0.30, 0.80),  # what the learner knows of a sub-topic from practice
    "fact_share": (0.25, 0.60),  # the share of a sub-topic that is facts (cards can hold them)
    "card_retention": (0.82, 0.96),  # per topic: how often a card on it is recalled
    "stability_days": 30.0,  # how fast a level learnt from feedback fades, at first
    "gain": 0.5,  # the share of what was missing that a round's feedback teaches
    "stability_growth": (1.4, 2.2),  # stability after a weak / a good answer
    "score_noise": 0.6,
    "comfort_noise": 0.8,
    "cards_per_item": {"mcq": 1, "focused": 2, "case": 4},  # plus one for a fact miss; capped
    "card_first_interval": 1,
    "card_ease": 2.5,
}
KNOWLEDGE_TYPE_WEIGHTS = (("missing", 5), ("numeric", 2), ("outdated", 1), ("misapplied", 2))
OTHER_CATEGORIES = ("data_gathering", "synthesis", "slip")


def clip(x, lo, hi):
    return max(lo, min(hi, x))


class Learner:
    """The scripted learner's latent knowledge, by sub-topic (a topic where it has none)."""

    def __init__(self, seed):
        self.seed = seed
        self.units = {}  # unit id -> {base, level, stab, last, facts}
        self.retention = {}  # topic -> card retention
        self.cards = []  # {fact, topic, subtopic, unit, next, interval, lapses}

    def _rng(self, *parts):
        return random.Random("%s:%s" % (self.seed, ":".join(str(p) for p in parts)))

    def unit(self, uid):
        u = self.units.get(uid)
        if u is None:
            r = self._rng("unit", uid)
            base = r.uniform(*LEARNER_MODEL["baseline"])
            u = self.units[uid] = {
                "base": base,
                "level": base,
                "stab": LEARNER_MODEL["stability_days"],
                "last": None,
                "facts": r.uniform(*LEARNER_MODEL["fact_share"]),
            }
        return u

    def card_retention(self, tid):
        if tid not in self.retention:
            self.retention[tid] = self._rng("retention", tid).uniform(
                *LEARNER_MODEL["card_retention"]
            )
        return self.retention[tid]

    def knowledge(self, uid, tid, today):
        """What the learner knows of the unit today, 0-1."""
        u = self.unit(uid)
        p = u["base"]
        if u["last"] is not None:
            days = (today - u["last"]).days
            p = u["base"] + (u["level"] - u["base"]) * math.exp(-days / u["stab"])
        if any(c["unit"] == uid for c in self.cards):
            p = (1 - u["facts"]) * p + u["facts"] * max(p, self.card_retention(tid))
        return p

    def seen(self, uid, today, mastery, known):
        """The round's feedback on the unit: the level rises, the stability grows."""
        u = self.unit(uid)
        u["level"] = clip(known + LEARNER_MODEL["gain"] * (1 - known), 0.0, 0.97)
        weak, good = LEARNER_MODEL["stability_growth"]
        u["stab"] *= good if mastery >= 4 else weak
        u["last"] = today

    def start_from(self, st):
        """Replay: levels and last-seen dates from the ledger's record of each topic and item."""
        for tid, t in st["topics"].items():
            last = cme.parse_date(t.get("last"))
            if last is None or not isinstance(t.get("mastery"), (int, float)):
                continue
            u = self.unit(tid)
            u.update(last=last, level=clip(t["mastery"] / 5.0, 0.0, 0.97))
        for s in st["previous"] + st["sessions"]:
            day = cme.parse_date(s.get("date"))
            for it in s.get("items") or []:
                sub = it.get("subtopic")
                if not sub or day is None:
                    continue
                u = self.unit(sub)
                if u["last"] is None or day >= u["last"]:
                    score = it.get("mastery") or it.get("score")
                    lvl = score / 5.0 if isinstance(score, (int, float)) else u["level"]
                    u.update(last=day, level=clip(lvl, 0.0, 0.97))

    # ---- cards

    def release(self, tid, uid, n, today):
        made = []
        have = sum(1 for c in self.cards if c["unit"] == uid)
        for k in range(n):
            fact = "%s/sim/c%d" % (uid.lower(), have + k + 1)
            card = {
                "fact": fact,
                "topic": tid,
                "subtopic": uid if uid != tid else None,
                "unit": uid,
                "next": today + dt.timedelta(days=LEARNER_MODEL["card_first_interval"]),
                "interval": LEARNER_MODEL["card_first_interval"],
                "lapses": 0,
            }
            self.cards.append(card)
            made.append(card)
        return made

    def review_until(self, day, week):
        """Every card review due up to `day`: recalled with its topic's retention, the interval
        growing by the ease; a lapse restarts it."""
        r = self._rng("reviews", week)
        for c in self.cards:
            while c["next"] <= day:
                if r.random() < self.card_retention(c["topic"]):
                    c["interval"] = max(1, round(c["interval"] * LEARNER_MODEL["card_ease"]))
                else:
                    c["lapses"] += 1
                    c["interval"] = LEARNER_MODEL["card_first_interval"]
                c["next"] = c["next"] + dt.timedelta(days=c["interval"])

    def deck_summary(self):
        """The deck page's summary as a close reads it: the lapsed cards (no card text)."""
        return {
            "lapsed": [
                {
                    "fact": c["fact"],
                    "topic": c["topic"],
                    "subtopic": c["subtopic"],
                    "lapses": c["lapses"],
                }
                for c in self.cards
                if c["lapses"]
            ]
        }


def weighted(r, pairs):
    total = sum(w for _, w in pairs)
    x = r.uniform(0, total)
    for name, w in pairs:
        x -= w
        if x <= 0:
            return name
    return pairs[-1][0]


def topic_for(st, planned, taken):
    """The plan names a topic, or only a domain: then the author picks an untested one in it."""
    if planned.get("topic"):
        return planned["topic"]
    for tid, info in sorted(cme.bp_topics(st).items()):
        if info["domain"] == planned["domain"] and tid not in st["topics"] and tid not in taken:
            return tid
    for tid, info in sorted(cme.bp_topics(st).items()):
        if info["domain"] == planned["domain"] and tid not in taken:
            return tid
    raise SystemExit("no topic left in %s" % planned["domain"])


def within_budget(played, budget):
    """The round's cards held to the plan's cards_per_round (#203) as save holds them: the gap
    items (a fact miss, or a mastery of 2 or less) take theirs first, then the rest in order."""
    if budget is None:
        return played
    left = int(budget)
    order = sorted(range(len(played)), key=lambda i: not (played[i][4] or played[i][2] <= 2))
    n = {}
    for i in order:
        n[i] = min(played[i][5], left)
        left -= n[i]
    return [p[:5] + (n[i],) for i, p in enumerate(played)]


def play_round(st, plan, learner, today, rng):
    """The graded round, with its reflection, that the scripted learner gives for `plan`; and
    for each item (topic, unit, knowledge type of a fact miss or None, cards to release)."""
    labels = cme.bp_topics(st)
    n = cme.id_num(plan["session_id"])
    rnd = {
        "log_id": plan["session_id"],
        "case_format": plan["case_format"],
        "title": "Simulated round %s" % plan["session_id"],
        "summary": "Scheduler simulation, round %d." % n,
        "tags": ["simulation"],
        "minutes": plan["estimated_minutes"],
        "items": [],
        "gaps": [],
        "selection_reasons": {},
    }
    basis = None
    if plan.get("basis_question"):
        basis = next((c for c in plan["items"] if c.get("basis_candidate")), None)
        if basis is not None:
            rnd["basis"] = {"why": plan["basis_question"]["why"]}
    caps = plan.get("card_caps") or {}
    comfort, played, taken = {}, [], set()
    for planned in plan["items"]:
        tid = topic_for(st, planned, taken)
        taken.add(tid)
        sub = (planned.get("subtopic") or {}).get("id")
        uid = sub or tid
        known = learner.knowledge(uid, tid, today)
        mastery = int(clip(round(1 + 4 * known + rng.gauss(0, LEARNER_MODEL["score_noise"])), 1, 5))
        correct = rng.random() < known
        confidence = "sure" if known > 0.7 else "unsure" if known > 0.4 else "guess"
        errors, fact_miss = [], None
        if mastery <= 3:
            severity = "important" if mastery <= 2 else "minor"
            if rng.random() < learner.unit(uid)["facts"]:
                fact_miss = weighted(rng, KNOWLEDGE_TYPE_WEIGHTS)
                errors.append(
                    {"category": "knowledge", "knowledge_type": fact_miss, "severity": severity}
                )
            else:
                errors.append({"category": rng.choice(OTHER_CATEGORIES), "severity": severity})
        item = {
            "type": planned["slot"],
            "topic": tid,
            "mastery": mastery,
            "confidence": confidence,
            "coding": {"errors": errors},
        }
        good = mastery >= 4
        if planned["slot"] == "mcq":
            item["correct"] = correct
            item["stem_summary"] = "Simulated MCQ %d" % n
        elif planned["slot"] == "focused":
            item["aspect"] = planned.get("aspect_hint") or "diagnosis"
            item["stem_summary"] = "Simulated focused question %d" % n
            item["coding"]["art"] = {"DDX": 2 if good else 1}
        else:
            item["coding"]["art"] = {
                k: 2 if good else 1 for k in ("DG", "PR", "DDX", "TEST", "META", "MGMT")
            }
            item["coding"]["idea"] = {
                "I": 4 if good else 2,
                "D": 2 if good else 1,
                "E": 2 if good else 1,
                "A": 2 if good else 0,
            }
            label = (labels.get(tid) or {}).get("label") or tid
            rnd["case"] = {
                "patient": "Simulated patient %d" % n,
                "setting": "ward",
                "presentation": "Simulated presentation %d" % n,
                "diagnosis": "Simulated diagnosis: %s" % label,
            }
        if sub:
            item["subtopic"] = sub
        if planned.get("retest_gap"):
            item["retests"] = planned["retest_gap"]["id"]
        if planned is basis:
            item["basis"] = True
        if mastery <= 2:
            rnd["gaps"].append(
                {
                    "topic": tid,
                    "gap": "Simulated gap in %s" % plan["session_id"],
                    "source": "graded",
                }
            )
        rnd["items"].append(item)
        rnd["selection_reasons"][tid] = planned["reason_code"]
        known_now = learner.knowledge(uid, tid, today)
        comfort[tid] = int(
            clip(round(1 + 4 * known_now + rng.gauss(0, LEARNER_MODEL["comfort_noise"])), 1, 5)
        )
        n_cards = min(
            int(caps.get(planned["slot"], 0)),
            LEARNER_MODEL["cards_per_item"].get(planned["slot"], 0) + (1 if fact_miss else 0),
        )
        played.append((tid, uid, mastery, known, fact_miss, n_cards))
    played = within_budget(played, plan.get("cards_per_round"))
    rnd["reflection"] = {
        "topic_comfort": comfort,
        "performance": 3,
        "solid": "Simulated reflection",
        "gaps": "Simulated reflection",
    }
    return rnd, played


# ---------------------------------------------------------------- one run


def synthetic_ledger(blueprint=DEFAULT_BLUEPRINT, start=SYNTHETIC_START):
    """A new learner's ledger on `blueprint` with the default settings, as setup leaves it."""
    st = cme.new_state(start)
    st["blueprint"] = cme.read_blueprint(blueprint)
    cme.migrate_domains(st)
    cme.make_current(st)
    return st, start


def replay_ledger(path):
    """The ledger at `path` as the engine reads it, and the day after its last round."""
    with open(path, encoding="utf-8") as fh:
        st = cme.make_current(json.load(fh))
    days = [cme.parse_date(s.get("date")) for s in st["previous"] + st["sessions"]]
    days = [d for d in days if d]
    start = (max(days) + dt.timedelta(days=1)) if days else dt.date.today()
    return st, start


def plan_options(seed):
    return argparse.Namespace(
        focused=None,
        mcqs=None,
        no_case=False,
        domain=None,
        no_new=False,
        allow_repeat=False,
        no_drill=False,
        force_drill=False,
        seed=seed,
    )


def run_one(strategy, learner_kind, seed, weeks, ledger=None, blueprint=DEFAULT_BLUEPRINT):
    """One learner under one strategy with one seed: the four measures and what they rest on."""
    if learner_kind == "replay":
        st, start = replay_ledger(ledger)
    else:
        st, start = synthetic_ledger(blueprint)
    apply_strategy(st, strategy)
    learner = Learner(seed)
    if learner_kind == "replay":
        learner.start_from(st)
    rng = random.Random("%s:%s:rounds" % (seed, learner_kind))
    blueprint_topics = set(cme.bp_live_topics(st))
    seen_units = {}  # unit -> last date tested (before the run too, for a replay)
    for s in st["previous"] + st["sessions"]:
        day = cme.parse_date(s.get("date"))
        for it in s.get("items") or []:
            uid = it.get("subtopic") or it.get("topic")
            if day and uid:
                seen_units[uid] = max(day, seen_units.get(uid, day))
    units_tested, units_back, returns = set(), set(), 0
    topics_tested, topics_back, topic_returns = set(), set(), 0
    seen_topics = {}  # topic (disease) -> last date tested
    for s in st["previous"] + st["sessions"]:
        day = cme.parse_date(s.get("date"))
        for it in s.get("items") or []:
            if day and it.get("topic"):
                seen_topics[it["topic"]] = max(day, seen_topics.get(it["topic"], day))
    touched = {}  # topic -> first day tested in the run
    unit_topic = {}  # unit -> its topic, for the retention measure
    cards_released, card_pullbacks, deck_gap_retests, items_n = 0, 0, 0, 0
    for week in range(weeks):
        today = start + dt.timedelta(days=7 * week)
        # the deck's reviews since the last close, and its summary at this round's close
        learner.review_until(today, week)
        plan = cme.plan_round(st, plan_options(rng.randrange(1 << 30)), today)
        deck_gaps = {
            g.get("id") for g in st["gaps"] if "deck" in (g.get("source") or []) and g.get("id")
        }
        rnd, played = play_round(st, plan, learner, today, rng)
        deck_gap_retests += sum(1 for it in rnd["items"] if it.get("retests") in deck_gaps)
        cme.record_round(st, rnd, today)
        for tid, uid, mastery, known, _fact_miss, n_cards in played:
            items_n += 1
            units_tested.add(uid)
            last = seen_units.get(uid)
            if last is not None and (today - last).days <= RETURN_WINDOW_DAYS:
                returns += 1
                units_back.add(uid)
            seen_units[uid] = today
            topics_tested.add(tid)
            last = seen_topics.get(tid)
            if last is not None and (today - last).days <= RETURN_WINDOW_DAYS:
                topic_returns += 1
                topics_back.add(tid)
            seen_topics[tid] = today
            touched.setdefault(tid, today)
            unit_topic[uid] = tid
            learner.seen(uid, today, mastery, known)
            cards_released += len(learner.release(tid, uid, n_cards, today))
        # the close: the deck's summary reaches the engine (cme.py close --deck)
        due_before = {tid: t.get("due") for tid, t in st["topics"].items()}
        st.setdefault("deck", {})
        cme.deck_feedback(st, learner.deck_summary(), today)
        card_pullbacks += sum(
            1
            for tid, t in st["topics"].items()
            if due_before.get(tid) and t.get("due") and t["due"] < due_before[tid]
        )
    days_run = 7 * weeks
    end = start + dt.timedelta(days=days_run)
    out = {
        "seed": seed,
        "start": cme.iso(start),
        "weeks": weeks,
        "rounds": weeks,
        "items": items_n,
        "same_subtopic_8w": {
            "subtopics_tested": len(units_tested),
            "subtopics_back": len(units_back),
            "share": round(len(units_back) / len(units_tested), 4) if units_tested else 0.0,
            "returns": returns,
        },
        "same_disease_8w": {
            "diseases_tested": len(topics_tested),
            "diseases_back": len(topics_back),
            "share": round(len(topics_back) / len(topics_tested), 4) if topics_tested else 0.0,
            "returns": topic_returns,
        },
        "blueprint_touched": {},
        "cards_per_week": round(cards_released / weeks, 2) if weeks else 0.0,
        "cards_released": cards_released,
        "cards_per_round": cme.cards_per_round(st),
        "card_pullbacks": card_pullbacks,
        "deck_gap_retests": deck_gap_retests,
        "struggling_cards": sum(1 for c in learner.cards if c["lapses"] >= cme.STRUGGLING_LAPSES),
        "retention": retention(st, learner, unit_topic, end),
    }
    for name, days in TOUCHED_AT_DAYS.items():
        if days > days_run:
            out["blueprint_touched"][name] = None
            continue
        n = sum(
            1 for tid, d in touched.items() if tid in blueprint_topics and (d - start).days < days
        )
        out["blueprint_touched"][name] = (
            round(n / len(blueprint_topics), 4) if blueprint_topics else 0.0
        )
    return out


def retention(st, learner, unit_topic, end):
    """Measure 5, so that a wider spread is not bought with forgetting: what the learner knows a
    week after the last round. `known_tested`: the mean knowledge (0-1) of the sub-topics tested
    in the run; `gain_tested`: its mean rise over what the learner knew of them from practice;
    `blueprint_gain`: the rise summed over the sub-topics tested, per sub-topic of the blueprint
    (a topic without sub-topics counts as one), so it grows both with what is kept and with
    how much of the blueprint was reached."""
    units = sum(max(1, len(cme.subtopics_of(st, tid))) for tid in cme.bp_live_topics(st))
    known = {uid: learner.knowledge(uid, tid, end) for uid, tid in unit_topic.items()}
    gains = [known[uid] - learner.unit(uid)["base"] for uid in known]
    return {
        "known_tested": round(statistics.mean(known.values()), 4) if known else None,
        "gain_tested": round(statistics.mean(gains), 4) if gains else None,
        "blueprint_gain": round(sum(gains) / units, 4) if units else None,
        "blueprint_units": units,
    }


# ---------------------------------------------------------------- many runs, medians, report


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def summarise(strategy, learner_kind, runs):
    """One record: the strategy x learner, the medians over the seeds, and every seed's run."""
    measures = {
        "same_subtopic_8w_share": median([r["same_subtopic_8w"]["share"] for r in runs]),
        "same_subtopic_8w_subtopics": median(
            [r["same_subtopic_8w"]["subtopics_back"] for r in runs]
        ),
        "same_subtopic_8w_returns": median([r["same_subtopic_8w"]["returns"] for r in runs]),
        "subtopics_tested": median([r["same_subtopic_8w"]["subtopics_tested"] for r in runs]),
        "blueprint_touched_3_months": median([r["blueprint_touched"]["3_months"] for r in runs]),
        "blueprint_touched_12_months": median([r["blueprint_touched"]["12_months"] for r in runs]),
        "blueprint_touched_24_months": median([r["blueprint_touched"]["24_months"] for r in runs]),
        "cards_per_week": median([r["cards_per_week"] for r in runs]),
        "same_disease_8w_share": median([r["same_disease_8w"]["share"] for r in runs]),
        "same_disease_8w_diseases": median([r["same_disease_8w"]["diseases_back"] for r in runs]),
        "same_disease_8w_returns": median([r["same_disease_8w"]["returns"] for r in runs]),
        "diseases_tested": median([r["same_disease_8w"]["diseases_tested"] for r in runs]),
        "cards_per_round": median([r["cards_per_round"] for r in runs]),
        "deck_new_per_day": cme.DECK_NEW_PER_DAY,
        "card_pullbacks": median([r["card_pullbacks"] for r in runs]),
        "deck_gap_retests": median([r["deck_gap_retests"] for r in runs]),
        "known_tested": median([r["retention"]["known_tested"] for r in runs]),
        "gain_tested": median([r["retention"]["gain_tested"] for r in runs]),
        "blueprint_gain": median([r["retention"]["blueprint_gain"] for r in runs]),
    }
    return {
        "strategy": strategy["name"],
        "label": strategy["label"],
        "note": strategy["note"],
        "config": strategy["config"],
        "learner": learner_kind,
        "seeds": [r["seed"] for r in runs],
        "weeks": runs[0]["weeks"] if runs else 0,
        "measures": measures,
        "runs": runs,
    }


def simulate(strategies, learners, seeds, weeks, ledger=None, blueprint=DEFAULT_BLUEPRINT):
    """Every strategy x learner x run length (`weeks`: a number or a list of them)."""
    horizons = [weeks] if isinstance(weeks, int) else list(weeks)
    records = []
    for strategy in strategies:
        for kind in learners:
            for n in horizons:
                runs = [run_one(strategy, kind, seed, n, ledger, blueprint) for seed in seeds]
                records.append(summarise(strategy, kind, runs))
    return {
        "tool": "sim/schedule_sim.py",
        "skill_version": cme.SKILL_VERSION,
        "seeds": list(seeds),
        "weeks": horizons,
        "learner_model": LEARNER_MODEL,
        "records": records,
    }


def fmt(v, pct=False):
    if v is None:
        return "–"
    if pct:
        return "%.0f%%" % (100 * v)
    return ("%.1f" % v) if isinstance(v, float) and v != int(v) else "%d" % v


def markdown(result):
    lines = [
        "# Scheduler simulation",
        "",
        "%s weeks, one round a week; seeds %s; medians over the seeds (skill %s)."
        % (
            " and ".join(str(w) for w in result["weeks"]),
            ", ".join(str(s) for s in result["seeds"]),
            result["skill_version"],
        ),
        "",
        "| Strategy | Learner | Weeks | Same disease back within 8 wk | Same sub-topic back within"
        " 8 wk | Diseases touched 3 / 12 / 24 mo | Cards / week (deck: %d new/day) | Card"
        " pull-backs | Known at the end (tested; gain) | Blueprint gain |" % cme.DECK_NEW_PER_DAY,
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in result["records"]:
        m = r["measures"]
        lines.append(
            "| %s | %s | %d | %s (%s of %s; %s returns) | %s (%s of %s; %s returns) "
            "| %s / %s / %s | %s (round budget %s) | %s | %s (+%s) | %s |"
            % (
                r["strategy"],
                r["learner"],
                r["weeks"],
                fmt(m["same_disease_8w_share"], pct=True),
                fmt(m["same_disease_8w_diseases"]),
                fmt(m["diseases_tested"]),
                fmt(m["same_disease_8w_returns"]),
                fmt(m["same_subtopic_8w_share"], pct=True),
                fmt(m["same_subtopic_8w_subtopics"]),
                fmt(m["subtopics_tested"]),
                fmt(m["same_subtopic_8w_returns"]),
                fmt(m["blueprint_touched_3_months"], pct=True),
                fmt(m["blueprint_touched_12_months"], pct=True),
                fmt(m["blueprint_touched_24_months"], pct=True),
                fmt(m["cards_per_week"]),
                fmt(m["cards_per_round"]),
                fmt(m["card_pullbacks"]),
                "%.2f" % m["known_tested"] if m["known_tested"] is not None else "–",
                "%.2f" % m["gain_tested"] if m["gain_tested"] is not None else "–",
                "%.3f" % m["blueprint_gain"] if m["blueprint_gain"] is not None else "–",
            )
        )
    lines.append("")
    noted = set()
    for r in result["records"]:
        if r["note"] and r["strategy"] not in noted:
            noted.add(r["strategy"])
            lines.append("- **%s** (%s): %s" % (r["strategy"], r["label"], r["note"]))
    lines += [
        "",
        "Same disease / sub-topic back: the share of the diseases (sub-topics) tested that came "
        "back within 8 weeks of an earlier test, with the counts and the returns one by one. "
        "Card pull-backs: topics whose due date a close moved earlier because of struggling "
        "cards (#197). Known at the end: the scripted learner's mean knowledge (0-1) of the "
        "sub-topics tested, a week after the last round, and its rise over what practice alone "
        "gave; blueprint gain: that rise summed over the sub-topics tested, per sub-topic of the "
        "blueprint (breadth and retention together). The JSON beside this file has every seed's "
        "run and the learner model.",
        "",
    ]
    return "\n".join(lines)


def parse_seeds(text):
    seeds = []
    for part in str(text).split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            seeds += list(range(int(a), int(b) + 1))
        elif part.strip():
            seeds.append(int(part))
    return seeds


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--strategy",
        action="append",
        help="a strategy file, or a name in sim/strategies/ (repeatable; default S0)",
    )
    ap.add_argument("--learner", action="append", choices=LEARNERS, help="default synthetic")
    ap.add_argument("--ledger", help="replay: the learner's ledger (state.json); never commit it")
    ap.add_argument("--blueprint", default=DEFAULT_BLUEPRINT, help="synthetic: the blueprint")
    ap.add_argument("--seeds", default="1-5", help="e.g. 1-5 or 1,2,7 (default 1-5)")
    ap.add_argument("--weeks", default="52", help="e.g. 52 or 52,104 (default 52)")
    ap.add_argument("--out", help="output folder (default sim/runs/schedule-<strategies>)")
    args = ap.parse_args(argv)
    learners = args.learner or ["synthetic"]
    if "replay" in learners and not args.ledger:
        ap.error("--learner replay needs --ledger")
    strategies = [load_strategy(s) for s in (args.strategy or ["S0"])]
    result = simulate(
        strategies,
        learners,
        parse_seeds(args.seeds),
        parse_seeds(args.weeks),
        args.ledger,
        args.blueprint,
    )
    out = args.out or os.path.join(
        HERE, "runs", "schedule-" + "-".join(s["name"] for s in strategies)
    )
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, sort_keys=True)
        fh.write("\n")
    md = markdown(result)
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md)
    print("written: %s" % out)
    return result


if __name__ == "__main__":
    main()
