# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The plan of a round (issue #85: in three parts)."""

import datetime as dt
import random

from .blueprint import (
    blueprint_refs,
    bp_live_topics,
    bp_subtopics,
    bp_topics,
    bp_weights,
    domain_weights,
    new_topic_weights,
    significant_tokens,
    topic_domain,
)
from .cards import card_facts_for_author, cards_rewrite, deck_pulls_held
from .constants import (
    CLIP_GAP,
    FOCUSED_ASPECTS,
    FOCUSED_DRILLS_EXCLUDED,
    ROUND_LIMITS,
)
from .hidden_retests import HiddenDraw, point_for_author
from .record import position_for_round, standing_positions
from .scheduling import (
    answered_well,
    block_rounds_on,
    blueprint_paths,
    choose_subtopic,
    evidence_depth,
    gap_awaits_retest,
    gap_ref,
    nearness_delay,
    nearness_on,
    nearness_pull,
    topics_due,
)
from .spacing import spacing_policy
from .themed_blocks import (
    all_sessions_for_novelty,
    block_mix,
    block_questions,
    block_status,
    next_case_format,
    pace,
    paced,
    plan_counts,
    round_minutes,
)
from .usage import (
    basis_candidates,
    basis_question_this_round,
    caps_off,
    card_caps,
    cards_per_round,
    effective_config,
    figures_status,
    guideline_context,
    listening_on,
    podcast_sources,
    speed_settings,
    under_the_hood_this_round,
    usage_mode,
    usage_status,
)
from .utilities import canon_domain, clip, die, iso, parse_date

# ---------------------------------------------------------------- the plan of a round (issue #85: in three parts)
#
# plan_round = eligibility (Eligible: which topics may come in, and in what order of urgency) +
# slotting (slotted: each slot of the round filled, by the block's shares) + the author's brief
# (briefed: what each item is to be written on, and the plan around it). One random generator
# runs through slotting and the brief, in that order, so a seed gives the same plan.

# The one-off options of a round's plan (`start`, and none for `prepare`): (name, default, type).
# The command line takes them as --mcqs N, --focused N, --domain D, --topic ID, --seed N and the flags.
PLAN_OPTIONS = (
    ("focused", None, int),
    ("mcqs", None, int),
    ("domain", None, str),
    ("topic", None, str),  # a topic or a sub-topic the learner named
    ("seed", None, int),
    ("allow_repeat", False, bool),
    ("no_drill", False, bool),
    ("force_drill", False, bool),
    ("no_new", False, bool),
    ("no_case", False, bool),
    ("case", False, bool),
)  # the case this round, also on an Economy round without it (#93)


def plan_options(given=None):
    """The plan options as a plain dict, each at its default unless `given` (a dict, or anything
    with the options as attributes, such as parsed command-line arguments) sets it."""
    get = given.get if isinstance(given, dict) else (lambda k, d: getattr(given, k, d))
    return {name: get(name, default) for name, default, _ in PLAN_OPTIONS}


def plan_options_given(given):
    """Was any one-off plan option given (then a prepared round, written without them, does not fit)?"""
    opts = plan_options(given)  # a number counts when given, a domain or a flag when set
    return any(
        opts[name] is not None if kind is int else bool(opts[name])
        for name, _, kind in PLAN_OPTIONS
    )


def round_size(st, opts):
    """(case, mcqs, focused): the round's counts, the mix in force unless an option changes it."""
    if opts["case"] and opts["no_case"]:
        die("--case and --no-case cannot both be given")
    mix = plan_counts(st, True if opts["case"] else False if opts["no_case"] else None)
    n_case = 0 if opts["no_case"] else 1 if opts["case"] else mix["case"]
    n_mcqs = opts["mcqs"] if opts["mcqs"] is not None else mix["mcqs"]
    n_focused = opts["focused"] if opts["focused"] is not None else mix["focused"]
    for name, v in (("--mcqs", n_mcqs), ("--focused", n_focused)):
        lo, hi = ROUND_LIMITS[name[2:]]
        if not lo <= v <= hi:
            die("%s must be between %d and %d" % (name, lo, hi))
    if n_case + n_mcqs + n_focused == 0:
        die("the round would be empty: ask for at least one MCQ, focused question or the case")
    return n_case, n_mcqs, n_focused


def pick_weighted(rng, pool):
    """One entry of `pool` ([(weight, …)]) drawn by weight, or None when nothing weighs."""
    total = sum(w for w, _, _ in pool)
    if total <= 0:
        return None
    x, acc = rng.uniform(0, total), 0.0
    for item in pool:
        acc += item[0]
        if x <= acc:
            return item
    return pool[-1]


def named_topic(st, given):
    """(topic id, sub-topic id or None) of the id the learner named (--topic): a topic of the
    blueprint in force, or one of its sub-topics."""
    want = str(given).strip().lower()
    live = bp_live_topics(st)
    tid = next((t for t in live if t.lower() == want), None)
    if tid:
        return tid, None
    for sid, info in bp_subtopics(st).items():
        if sid.lower() == want and info["topic"] in live:
            return info["topic"], sid
    die("--topic %s: no such topic or sub-topic in the blueprint in force" % given)


def named_item(st, el, size, opts, tid, sid):
    """The round on a topic the learner named (requests.md §3): one item, so that no question gives
    the next away: the case when they asked for it or the round is the case alone, else a focused
    question (an MCQ in a round of MCQs alone). They asked for it, so neither rest, stop nor pause
    holds it back, and no hidden retest is drawn."""
    n_case, n_mcqs, n_focused = size
    case = n_case and (opts["case"] or not n_mcqs + n_focused)
    s = _Slots(st, el, None)
    code = "revisit" if (el.topics.get(tid) or {}).get("last") else "new"
    slot = "case" if case else "focused" if n_focused or not n_mcqs else "mcq"
    item = s.entry(slot, tid, el.dom(tid), code, None)
    del item["share"]
    if sid:
        item["asked_subtopic"] = sid
    return [item]


class Eligible:
    """Eligibility, the first part of a plan of ledger `st` as of `today`: the block and its
    theme (none in a one-off --domain round), the topics held back (rest: tested in the last few
    days; the drill-down limit: in each of the last rounds; the pause of a theme topic missed in
    two rounds of its block; retired; outside a one-off domain), then what waits: the due topics
    by urgency (`due_ids`) and the gaps ready for their retest (`gap_ids`). Also what new material
    there is (by domain weight) and the reasons the author is given."""

    def __init__(self, st, opts, today):
        self.st, self.today = st, today
        # every spacing number of this ledger (spacing.py, issue #194)
        self.policy = policy = spacing_policy(st)
        self.topics = topics = st["topics"]
        self.bpt = bpt = bp_topics(st)
        self.live = bp_live_topics(st)
        self.eff = domain_weights(st)
        self.pull = new_topic_weights(st, self.eff)
        # every round on record: a progress review files the period's rounds under `previous`, and
        # the first plan after it still has to know them
        self.log = log = st["previous"] + st["sessions"]
        self.allow_repeat = opts["allow_repeat"]
        self.restrict = restrict = (
            canon_domain(st, opts["domain"].upper()) if opts["domain"] else None
        )
        # The block this round belongs to. Its theme steers the round unless the learner asked for a
        # one-off domain round (--domain), which still counts as a round of the block.
        self.block = block = block_status(st)
        self.theme = theme = block["theme"] if block and not restrict else None
        # A large backlog (issue #79): topics whose date has come, counted as `status` counts them.
        self.overdue = len(topics_due(st, today))
        self.backlog = bool(theme) and self.overdue >= policy.backlog_overdue

        # Tested in the last few days: left to rest, whatever its due date says (a ledger written by
        # an older version can hold a topic due the day after a miss).
        self.resting = {
            tid
            for tid, t in topics.items()
            if parse_date(t.get("last"))
            and (today - parse_date(t["last"])).days < policy.min_return_days
        }
        # In each of the last two rounds: left out of this one, due or not (the drill-down limit).
        self.history = history = log
        last_rounds = [set(s.get("topics") or []) for s in history[-policy.drilldown_max_rounds :]]
        self.drilled = (
            set.intersection(*last_rounds)
            if len(last_rounds) == policy.drilldown_max_rounds
            else set()
        )
        # A theme topic missed when it was seen in two rounds of the block waits for its date (the
        # pause, issue #79): no gap retest or revisit brings it back sooner, as with the learner's
        # stop (issue #75); in a one-off --domain round of the block too.
        self.paused = {
            tid
            for tid, t in topics.items()
            if block
            and topic_domain(st, tid, bpt) == block["theme"]
            and (parse_date(t.get("due")) or today) > today
            and t.get("history")
            and not answered_well(t["history"][-1][1], t["history"][-1][3])
            and block_rounds_on(st, tid, block) >= policy.drilldown_block_rounds
        }
        self.recent = set()
        for s in log[-3:]:
            self.recent.update(s.get("topics") or [])
        self.recent_domains = [
            topic_domain(st, t, bpt) for s in log[-10:] for t in (s.get("topics") or [])
        ]

        # Nearness (issue #198): a topic whose near neighbours in the blueprint were tested lately
        # is held back, its due date pushed back and its pull as new material lowered; with every
        # weight at zero (the default) nothing is.
        self.near = nearness_on(policy)
        if self.near:
            # a topic a struggling card pulled back (#197) keeps its pulled date until tested again
            self.pulled = deck_pulls_held(st)
            self.paths = blueprint_paths(st)
            self.tested = {
                tid: parse_date(t.get("last"))
                for tid, t in topics.items()
                if parse_date(t.get("last"))
            }

        self.gaps_by_topic = gaps_by_topic = {g["topic"]: g for g in st["gaps"] if g.get("topic")}
        gap_rank = self.gap_rank
        due = []
        for tid, t in topics.items():
            nd = parse_date(t.get("due"))
            if nd and self.near and tid not in self.pulled:
                nd += dt.timedelta(days=nearness_delay(self.pull_of(tid), policy))
            if nd and nd <= today and self.allowed(tid):
                urgency = 0 if t.get("calibration") in ("overconfident", "confident_error") else 1
                g = gaps_by_topic.get(tid)
                due.append(
                    (
                        (
                            urgency,
                            gap_rank(g) if g else 9,
                            -(today - nd).days,
                            t.get("mastery") if t.get("mastery") is not None else 0,
                        ),
                        tid,
                    )
                )
        due.sort()
        self.due_ids = due_ids = [tid for _, tid in due]

        self.gap_ids = gap_ids = []
        for tid, g in sorted(
            gaps_by_topic.items(), key=lambda kv: (gap_rank(kv[1]), kv[1].get("date") or "")
        ):
            if tid in due_ids or not self.allowed(tid):
                continue
            # One targeted re-test of a gap that no item has tested since it was written, once the
            # gap is a few days old; after that the gap comes back with its topic's spacing.
            gd = parse_date(g.get("date"))
            if gap_awaits_retest(g) and (
                gd is None or (today - gd).days >= policy.min_return_days or self.allow_repeat
            ):
                gap_ids.append(tid)
            # A gap of the theme whose topic was last tested under another theme: the pause it was
            # given outside the theme ends with its domain's block (also after a change of theme).
            elif (
                theme
                and topics.get(tid, {}).get("domain") == theme
                and theme
                != next(
                    (
                        (s.get("block") or {}).get("theme")
                        for s in reversed(history)
                        if tid in (s.get("topics") or [])
                    ),
                    theme,
                )
            ):
                gap_ids.append(tid)

    def pull_of(self, tid):
        """How strongly near neighbours tested lately hold `tid` back (0 to 1; scheduling.py)."""
        if not self.near:
            return 0.0
        return nearness_pull(tid, self.tested, self.today, self.policy, self.paths)

    def allowed(self, tid):
        if tid in self.bpt and tid not in self.live:  # retired from the blueprint: never planned
            return False
        if (
            tid in self.resting or tid in self.drilled or tid in self.paused
        ) and not self.allow_repeat:
            return False
        return not (self.restrict and topic_domain(self.st, tid, self.bpt) != self.restrict)

    @staticmethod
    def gap_rank(g):
        src = g.get("source") or []
        src = [src] if isinstance(src, str) else src
        if "misconception" in src:
            return 0
        if "self" in src:
            return 1
        if "transfer" in src:
            return 2
        return 3

    def dom(self, tid):
        return topic_domain(self.st, tid, self.bpt)

    def new_candidates(self):
        pool = []
        for tid, info in self.bpt.items():
            d = info["domain"]
            if tid in self.topics or tid in self.recent or not self.allowed(tid):
                continue
            w = self.pull.get(tid, 0.0) / (1.0 + self.recent_domains.count(d))
            if self.near:
                w *= 1.0 - self.pull_of(tid)
            if w > 0:
                pool.append((w, tid, d))
        return pool

    def domain_only_candidates(self, exclude):
        pool = []
        for d, w in self.eff.items():
            if d in exclude or (self.restrict and d != self.restrict):
                continue
            w = w / (1.0 + self.recent_domains.count(d))
            if w > 0:
                pool.append((w, None, d))
        return pool

    def label_of(self, tid):
        return (self.topics.get(tid) or {}).get("label") or (self.bpt.get(tid) or {}).get("label")

    def tested_before(self, tid):
        """Why a topic that was tested before is asked, in the same words for all of them: never
        whether its date had come, which a hidden retest (issue #755) would stand out by."""
        t = self.topics.get(tid) or {}
        text = "tested before"
        if t.get("mastery") is not None:
            text += "; last %s/5 on %s" % (t.get("mastery"), t.get("last"))
        if t.get("calibration") in ("overconfident", "confident_error"):
            text += "; flagged %s last time" % t["calibration"].replace("_", " ")
        g = self.gaps_by_topic.get(tid)
        if g:  # true of the topic, whether or not this item asks the gap's point
            text += "; open gap: %s" % clip(g.get("gap"), 240)
        return text

    def reason_for(self, tid, code):
        if code == "due":
            return self.tested_before(tid)
        if code == "gap":
            g = self.gaps_by_topic.get(tid) or {}
            src = g.get("source") or []
            return "open gap (%s) from %s: %s" % (
                ", ".join([src] if isinstance(src, str) else src),
                g.get("date"),
                clip(g.get("gap"), 240),
            )
        if code == "new":
            if self.theme and self.dom(tid) == self.theme:
                return "not yet tested; in the block's theme"
            return (
                "not yet tested; chosen by domain weight (blueprint, your self-ratings, emphasis)"
            )
        if code == "revisit":
            return self.tested_before(tid)
        return code


class _Slots:
    """Slotting, the second part of a plan of ledger `st`, on the eligibility `el`: what the
    round's items have taken so far (`chosen`, with their topics and domains, the case's apart)
    and the ways a slot is filled. `slotted` fills the slots in their order."""

    def __init__(self, st, el, rng):
        self.st, self.rng = st, rng
        self.topics, self.bpt, self.live, self.eff = el.topics, el.bpt, el.live, el.eff
        self.log, self.today = el.log, el.today
        self.restrict, self.block, self.theme = el.restrict, el.block, el.theme
        self.due_ids, self.gap_ids = el.due_ids, el.gap_ids
        self.allowed, self.dom, self.label_of = el.allowed, el.dom, el.label_of
        self.reason_for = el.reason_for
        self.drilled, self.paused, self.allow_repeat = el.drilled, el.paused, el.allow_repeat
        self.new_candidates = el.new_candidates
        self.domain_only_candidates = el.domain_only_candidates
        self.labels = {
            tid: {"label": self.label_of(tid) or ""} for tid in set(self.bpt) | set(self.topics)
        }
        self.refs = blueprint_refs(self.labels)
        self.chosen, self.used_topics, self.used_domains = [], set(), []
        self.case_topics, self.case_domains = [], []
        self.last_case = (self.log[-1].get("case") or {}).get("topic") if self.log else None

    def weighted_pick(self, pool):
        return pick_weighted(self.rng, pool)

    def add(self, item):
        """Take `item` into the round."""
        self.chosen.append(item)
        self.used_topics.add(item.get("topic"))
        self.used_domains.append(item["domain"])
        if item["slot"] == "case":
            self.case_topics.append(item["topic"])
            self.case_domains.append(item["domain"])

    def related(self, a, b):
        if not a or not b:
            return False
        if a == b:
            return True
        ra_t, ra_d = self.refs.get(a, (set(), set()))
        rb_t, rb_d = self.refs.get(b, (set(), set()))
        da, db = topic_domain(self.st, a, self.bpt), topic_domain(self.st, b, self.bpt)
        if b in ra_t or a in rb_t or (ra_t & rb_t) or db in ra_d or da in rb_d:
            return True
        return bool(
            significant_tokens(self.labels[a]["label"])
            & significant_tokens(self.labels[b]["label"])
        )

    def mcq_ok(self, tid, domain, level):
        if tid in self.used_topics:
            return False
        if tid and any(self.related(tid, c) for c in self.case_topics):
            return False
        # a domain several items of the round may share
        shared = bool(self.restrict) or domain == self.theme
        if level <= 1 and not shared and domain in self.case_domains:
            return False
        if level == 0 and not shared and domain in self.used_domains:
            return False
        return not (
            level <= 1
            and tid
            and any(
                self.related(tid, c["topic"])
                for c in self.chosen
                if c["slot"] != "case" and c.get("topic")
            )
        )

    # ---- a decision point tested before, asked again (issue #755)

    def take_point(self, slot, again):
        """The item of a hidden retest when `again` (HiddenDraw) draws one for `slot`: it takes the
        slot whatever share that has. The limits on a topic hold (rest, two rounds in a row, a
        stop), the case stays on the theme, and a point the learner disputes is not asked."""

        def fits(p):
            tid = p["topic"]
            t, d = self.topics.get(tid) or {}, self.dom(tid)
            stopped = t.get("stopped") and (parse_date(t.get("due")) or self.today) > self.today
            if not self.allowed(tid) or stopped or standing_positions(self.st, self.today, tid):
                return False
            if slot == "case":
                return tid != self.last_case and (not self.theme or d == self.theme)
            return self.mcq_ok(tid, d, 1)

        p = again.point(slot, fits)
        if not p:
            return None
        tid, d = p["topic"], self.dom(p["topic"])
        item = self.entry(slot, tid, d, "revisit", "theme" if d == self.theme else "repeat")
        item["decision_point"] = point_for_author(p)
        if not self.theme:
            del item["share"]
        if slot != "case":
            item["separation"] = self.separation(item, 1)
        return item

    # ---- outside a block (a one-off domain round): what is due, then the gaps, then new

    def take(self, slot, level=0, new_only=False):
        sources = () if new_only else ((self.due_ids, "due"), (self.gap_ids, "gap"))
        for source, code in sources:
            for tid in source:
                if tid in self.used_topics:
                    continue
                d = topic_domain(self.st, tid, self.bpt)
                if slot != "case" and not self.mcq_ok(tid, d, level):
                    continue
                return {
                    "slot": slot,
                    "topic": tid,
                    "label": self.label_of(tid),
                    "domain": d,
                    "reason_code": code,
                    "reason": self.reason_for(tid, code),
                }
        pool = self.new_candidates()
        if slot != "case":
            pool = [x for x in pool if self.mcq_ok(x[1], x[2], level)]
        pick = self.weighted_pick(pool)
        if pick:
            return {
                "slot": slot,
                "topic": pick[1],
                "label": self.label_of(pick[1]),
                "domain": pick[2],
                "reason_code": "new",
                "reason": self.reason_for(pick[1], "new"),
            }
        excl = set(self.case_domains if slot != "case" and not self.restrict else [])
        if slot != "case" and level == 0:
            excl |= set(self.used_domains)
        pick = self.weighted_pick(self.domain_only_candidates(excl))
        if pick:
            return {
                "slot": slot,
                "topic": None,
                "domain": pick[2],
                "reason_code": "new_in_domain",
                "reason": "under-sampled domain; choose a specific untested topic in it"
                + ("" if slot == "case" else ", unrelated to the case"),
            }
        return None

    def separation(self, item, level):
        return (
            "no case this round; unrelated to the other questions"
            if not self.case_topics
            else "same domain as the case (the block's theme), unrelated topic"
            if item["domain"] in self.case_domains and item["domain"] == self.theme
            else "same domain as the case (domain round), unrelated topic"
            if item["domain"] in self.case_domains
            else "other domain"
            if level == 0
            else "other domain than the case"
        )

    def take_short(self, slot, new_only=False):
        for level in (0, 1, 2):
            if (
                level == 2
                and not self.restrict
                and [d for d in self.eff if d not in self.case_domains]
            ):
                break
            item = self.take(slot, level, new_only)
            if item:
                item["separation"] = self.separation(item, level)
                return item
        return None

    # ---- a round of a themed block: each slot draws on one share (theme, repeat, wildcard)

    def fits(self, slot, tid, d, level):
        return tid not in self.used_topics and (slot == "case" or self.mcq_ok(tid, d, level))

    def entry(self, slot, tid, d, code, share):
        return {
            "slot": slot,
            "topic": tid,
            "label": self.label_of(tid),
            "domain": d,
            "share": share,
            "reason_code": code,
            "reason": self.reason_for(tid, code),
        }

    def take_waiting(self, slot, level, share, where=None):
        """The most urgent due topic, then a gap ready for its retest. `where`: True for the
        theme only, False for the other domains only. The case is not on the topic of the last
        round's case while the theme has anything else to give (level 0)."""
        for source, code in ((self.due_ids, "due"), (self.gap_ids, "gap")):
            for tid in source:
                if where is not None and (self.dom(tid) == self.theme) != where:
                    continue
                if slot == "case" and level == 0 and tid == self.last_case:
                    continue
                if self.fits(slot, tid, self.dom(tid), level):
                    return self.entry(slot, tid, self.dom(tid), code, share)
        return None

    def take_new(self, slot, level, share, in_theme):
        pick = self.weighted_pick(
            [
                x
                for x in self.new_candidates()
                if (x[2] == self.theme) == in_theme and self.fits(slot, x[1], x[2], level)
            ]
        )
        return self.entry(slot, pick[1], pick[2], "new", share) if pick else None

    def take_theme(self, slot, level, new_first=False):
        """Theme material: what is due or awaits a retest in the theme, then an untested topic,
        then the theme topic tested longest ago (another decision point of it)."""
        item = None
        if not new_first:
            item = self.take_waiting(slot, level, "theme", True)
        item = item or self.take_new(slot, level, "theme", True)
        if not item and new_first:
            item = self.take_waiting(slot, level, "theme", True)
        if item:
            return item
        return self.revisit_theme(slot, level) or self.theme_to_author(slot)

    def revisit_theme(self, slot, level):
        """The theme topic tested longest ago that fits the slot. A topic the learner stopped is
        not revisited before its date comes (issue #75)."""
        theme, today = self.theme, self.today
        seen = sorted(
            (t.get("last") or "", t.get("mastery") if t.get("mastery") is not None else 0, tid)
            for tid, t in self.topics.items()
            if self.dom(tid) == theme
            and self.allowed(tid)
            and not (t.get("stopped") and (parse_date(t.get("due")) or today) > today)
        )
        for _, _, tid in seen:
            if slot == "case" and level == 0 and tid == self.last_case:
                continue
            if self.fits(slot, tid, theme, level):
                return self.entry(slot, tid, theme, "revisit", "theme")
        return None

    def revisit_rested_theme(self, slot):
        """The case's last resort on a theme whose every topic is tested and resting (none may
        come back yet, the rest of min_return_days: likelier with a wide spacing preset, issue
        #200): the theme topic tested longest ago, the rest set aside for it, rather than an
        untested topic the theme no longer has. Not a topic drilled, paused, stopped before its
        date or retired; the last round's case only when nothing else is left."""
        theme, today = self.theme, self.today
        held = (self.drilled | self.paused) if not self.allow_repeat else set()
        seen = sorted(
            (t.get("last") or "", t.get("mastery") if t.get("mastery") is not None else 0, tid)
            for tid, t in self.topics.items()
            if self.dom(tid) == theme
            and not (tid in self.bpt and tid not in self.live)
            and tid not in held
            and tid not in self.used_topics
            and not (self.restrict and self.dom(tid) != self.restrict)
            and not (t.get("stopped") and (parse_date(t.get("due")) or today) > today)
        )
        ids = sorted((tid == self.last_case, i) for i, (_, _, tid) in enumerate(seen))
        return self.entry(slot, seen[ids[0][1]][2], theme, "revisit", "theme") if ids else None

    def theme_to_author(self, slot):
        """A slot on the theme with the topic left to the author, unless no untested topic of
        the theme is left for the author to choose (the others resting, drilled or paused, or
        taken by this round's items left to the author): a short question then goes elsewhere
        rather than to a topic the limits hold back; the case stays on the theme, on the topic
        tested longest ago when no untested one is left (revisit_rested_theme)."""
        theme = self.theme
        untested = [
            tid
            for tid, i in self.live.items()
            if i["domain"] == theme and tid not in self.topics and tid not in self.used_topics
        ]
        if slot == "case" and not untested:
            item = self.revisit_rested_theme(slot)
            if item:
                return item
        tested_out = (
            slot != "case"
            and any(i["domain"] == theme for i in self.live.values())
            and len(untested)
            <= sum(1 for c in self.chosen if c.get("topic") is None and c.get("domain") == theme)
        )
        if (self.eff.get(theme, 0) > 0 or theme in bp_weights(self.st)) and not tested_out:
            return {
                "slot": slot,
                "topic": None,
                "domain": theme,
                "share": "theme",
                "reason_code": "new_in_domain",
                "reason": "the block's theme; choose a specific untested topic in it"
                + ("" if slot == "case" else ", unrelated to the case"),
            }
        return None

    def take_wildcard(self, slot, level):
        """Something new from outside the theme, by domain weight."""
        item = self.take_new(slot, level, "wildcard", False)
        if item:
            return item
        excl = (
            set(self.case_domains)
            | {self.theme}
            | (set(self.used_domains) if level == 0 else set())
        )
        pick = self.weighted_pick(self.domain_only_candidates(excl))
        if pick:
            return {
                "slot": slot,
                "topic": None,
                "domain": pick[2],
                "share": "wildcard",
                "reason_code": "new_in_domain",
                "reason": "under-sampled domain; choose a specific untested topic in it, unrelated to the case",
            }
        return None

    def take_share(self, slot, share, new_first=False):
        """A short question for one share. A share with nothing to give passes its slot on: a
        repeat or wildcard slot to the theme, and the theme to whatever the ledger has."""
        # a repeat slot goes first to what waits outside the theme: the theme's own slots take the rest
        for level, where in ((0, False), (1, False), (1, None)):
            item = (
                self.take_waiting(slot, level, "repeat", where)
                if share == "repeat"
                else self.take_wildcard(slot, level)
                if share == "wildcard" and where is False
                else None
            )
            if item:
                item["separation"] = self.separation(item, level)
                return item
        for level in (1, 2):
            item = self.take_theme(slot, level, new_first)
            if item:
                item["separation"] = self.separation(item, level)
                return item
        item = self.take_short(slot)
        if item:
            item["share"] = "repeat" if item["reason_code"] in ("due", "gap") else "wildcard"
        return item

    def has_new(self):
        """Whether an item taken so far is on new material."""
        return any(c["reason_code"].startswith("new") for c in self.chosen)

    def last_session_had_new(self):
        return bool(self.log) and any(v == "new" for v in (self.log[-1].get("why") or {}).values())


def slotted(st, el, size, opts, rng, again):
    """Slotting, the second part of a plan: the case first (a block's case on its theme), then the
    short questions, focused before MCQs. In a block each short slot draws on one share (repeat,
    theme, wildcard: block_mix) and a share with nothing to give passes its slot on; outside a
    block (a one-off domain round) they take what is due, then the gaps, then something new.
    Before either, `again` (HiddenDraw, issue #755) may give a slot to a hidden retest.
    Items of the round stay apart (unrelated topics, other domains where they can). Returns
    (the items chosen, the block's mix or None)."""
    n_case, n_mcqs, n_focused = size
    s = _Slots(st, el, rng)
    theme = el.theme
    for _ in range(n_case):
        # the case of a block is always on its theme
        item = s.take_point("case", again)
        if not item and theme:
            item = s.take_theme("case", 0) or s.take_theme("case", 1)
        item = item or s.take("case")
        if item:
            s.add(item)

    # Short items: focused questions take the due and gap topics before the MCQs (free text shows
    # the reasoning on a re-tested decision point); the last short slot may be kept for a new topic.
    shorts = ["focused"] * n_focused + ["mcq"] * n_mcqs
    total = n_case + len(shorts)
    wants_new = int(st["config"]["new_topics_per_round"]) > 0 and not opts["no_new"]
    reserve_new = (
        wants_new
        and len(shorts) >= 1
        and total >= 2
        and (total >= 4 or not s.last_session_had_new())
    )
    mix = (
        block_mix(
            len(shorts), el.block["round"], el.backlog, el.policy, block_questions(st, el.block)
        )
        if theme
        else None
    )
    # Due repeats take the first slots (the focused questions, when the round has them), then the
    # theme, then the wildcard.
    shares = (
        [
            name
            for name, _ in sorted(el.policy.block_shares, key=lambda x: x[0] != "repeat")
            for _ in range(mix[name])
        ]
        if theme
        else [None] * len(shorts)
    )
    for i, (slot, share) in enumerate(zip(shorts, shares)):
        item = s.take_point(slot, again)
        if item:
            pass
        elif share:
            # the last theme slot is kept for new theme material when the round has nothing new yet
            last_theme = share == "theme" and "theme" not in shares[i + 1 :]
            item = s.take_share(
                slot,
                share,
                new_first=reserve_new and last_theme and not mix["wildcard"] and not s.has_new(),
            )
        else:
            if reserve_new and i == len(shorts) - 1 and not s.has_new():
                item = s.take_short(slot, new_only=True)
            item = item or s.take_short(slot)
        if item:
            s.add(item)
    return s.chosen, mix


def briefed(st, el, chosen, mix, opts, rng):
    """The author's brief, the last part of a plan: the drill, the gap to retest, the sub-topic,
    the learner's position notes, what was already used, the aspect and the evidence depth of
    each item, and the plan around them (format, order, estimate, the settings the author writes
    to, the block). Returns the plan."""
    today, gaps_by_topic = el.today, el.gaps_by_topic
    fmt = next_case_format(st)
    _brief_drill(st, today, chosen, opts, rng)
    _brief_retests(chosen, gaps_by_topic)
    _brief_subtopics(st, today, chosen, gaps_by_topic)
    _brief_positions(st, today, chosen)
    used_cases, used_stems = all_sessions_for_novelty(st)
    _brief_already_used(chosen, used_cases, used_stems)
    _brief_aspects(chosen, used_stems)
    _brief_depths(st, chosen)
    # the basis question (rule 14): drawn last, after the drill, so the rest of the plan is the
    # same with or without it; the candidates are marked for the author, never for the learner
    basis = basis_question_this_round(st, chosen, rng)
    if basis:
        for c in basis_candidates(chosen):
            c["basis_candidate"] = True
    # one word for every topic tested before (due, revisited or a hidden retest): the code goes
    # into the key header, and from there into what the learner is told of why it was chosen
    for c in chosen:
        if c["reason_code"] in ("due", "revisit"):
            c["reason_code"] = "repeat"
    return _plan_doc(st, el, chosen, mix, fmt, basis, used_cases)


def _brief_drill(st, today, chosen, opts, rng):
    """The drill of the round, if one is drawn: on the case, else on the first focused question."""
    active = [
        d for d in st["drills"] if not parse_date(d.get("until")) or parse_date(d["until"]) >= today
    ]
    cases = [c for c in chosen if c["slot"] == "case"]
    target = cases[0] if cases else next((c for c in chosen if c["slot"] == "focused"), None)
    if target is not None and target["slot"] == "focused":
        active = [d for d in active if d.get("code") not in FOCUSED_DRILLS_EXCLUDED]
    if target is not None and target.get("decision_point"):
        target = None  # scored against its first time: never made harder than that was (#755)
    if active and target is not None and not opts["no_drill"]:
        d = active[rng.randrange(len(active))]
        if opts["force_drill"] or rng.random() < float(
            0.33 if d.get("rate") is None else d["rate"]
        ):
            target["drill"] = {
                "code": d.get("code"),
                "pattern": d.get("description") or d.get("code"),
                "how": (
                    "Build the case so this pattern is tempting but avoidable from the data "
                    "(case_design.md section 9). Keep it blind; reveal it in the feedback."
                    if target["slot"] == "case"
                    else "Build this focused question so the pattern is tempting but avoidable from "
                    "the vignette (case_design.md section 9, question_design.md section 11). "
                    "Keep it blind; reveal it in the feedback."
                ),
            }


def _brief_retests(chosen, gaps_by_topic):
    """The open gap each item retests, with how to write the item on it."""
    for c in chosen:
        g = gaps_by_topic.get(c.get("topic"))
        asked = c.get("asked_subtopic")
        if g and asked and g.get("subtopic") != asked:
            continue  # the learner named another sub-topic: its gap waits for its own retest
        if g and not c.get("decision_point"):  # which has its own point to ask, the gap's or not
            c["retest_gap"] = {
                "id": gap_ref(g),
                "gap": clip(g.get("gap"), CLIP_GAP),
                "how": "Write this item on the gap's decision point, in a new clinical context, and "
                "write the line 'retests: %s' in the item's key header (references/standards.md, "
                "rule 9). Only an item that says so, answered well, closes the gap." % gap_ref(g),
            }


def _brief_subtopics(st, today, chosen, gaps_by_topic):
    """Two levels (issue #81): the topic (the disease) came by its schedule; the sub-topic rotates
    within it, the gap's own sub-topic first, so a missed point comes back exactly."""
    sub_info = bp_subtopics(st)
    for c in chosen:
        point, asked = c.get("decision_point"), c.pop("asked_subtopic", None)
        sid, why = (
            (point.get("subtopic"), "decision_point")
            if point
            else (asked, "gap" if c.get("retest_gap") else "asked")
            if asked
            else choose_subtopic(st, c.get("topic"), gaps_by_topic.get(c.get("topic")), today)
            if c.get("topic")
            else (None, None)
        )
        if sid:
            info = sub_info[sid]
            c["subtopic"] = dict(
                {"id": sid, "label": info["label"], "why": why},
                **{k: info[k] for k in ("points", "aspects") if info.get(k)},
            )
            c["subtopic"]["how"] = (
                "Write this item on the sub-topic, on %s, and write the line 'subtopic: %s' in the "
                "item's key header (references/standards.md, rule 9)."
                % (
                    "the item's own decision_point"
                    if point
                    else "one of its decision points (or another of the same sub-topic)",
                    sid,
                )
                + (" It retests the gap: ask about the gap's own point." if why == "gap" else "")
            )


def _brief_positions(st, today, chosen):
    """The learner's standing position notes on each item's topic (rule 12)."""
    for c in chosen:
        notes = standing_positions(st, today, c.get("topic")) if c.get("topic") else []
        if notes:
            c["positions"] = {
                "notes": [position_for_round(p) for p in notes],
                "how": "The learner holds this position on that decision point (their words). Key no item "
                "on the disputed point, and write the kit so the learner is not marked down for it "
                "(references/standards.md, rule 12). Any other decision point of the topic is open.",
            }


def _brief_already_used(chosen, used_cases, used_stems):
    """The cases and stems already used on each item's topic, the latest twelve."""
    for c in chosen:
        same = [x for x in used_cases if x.get("topic") == c.get("topic")]
        same += [x for x in used_stems if x.get("topic") == c.get("topic")]
        if same:
            c["already_used"] = same[-12:]


def _brief_aspects(chosen, used_stems):
    """Focused questions: suggest the aspect tested least recently, so rounds vary what is asked."""
    last_seen = {a: -1 for a in FOCUSED_ASPECTS}
    for n, x in enumerate(used_stems):
        if x.get("kind") == "focused" and x.get("aspect") in last_seen:
            last_seen[x["aspect"]] = n
    taken = []
    for c in chosen:
        if c["slot"] != "focused":
            continue
        if c.get("decision_point"):
            c["aspect_hint"] = c["decision_point"]["asked"]["aspect"]
            taken.append(c["aspect_hint"])
            continue
        pref = (
            "diagnosis",
            "testing",
            "management",
            "interpretation",
            "disposition",
            "prevention",
            "prognosis",
        )
        options = [a for a in pref if a not in taken] or list(pref)
        weights = (c.get("subtopic") or {}).get("aspects") or {}
        if any(a in weights for a in options):
            # the sub-topic says which aspects matter most: each is asked in proportion to its
            # importance (the one furthest behind its share first)
            sid = c["subtopic"]["id"]
            asked = {
                a: sum(1 for x in used_stems if x.get("subtopic") == sid and x.get("aspect") == a)
                for a in weights
            }
            options = [a for a in options if a in weights]
            aspect = min(
                options,
                key=lambda a: ((asked[a] + 1) / max(weights[a], 0.01), last_seen[a], pref.index(a)),
            )
        else:
            aspect = min(options, key=lambda a: (last_seen[a], pref.index(a)))
        taken.append(aspect)
        c["aspect_hint"] = aspect
        c["aspect_note"] = (
            "Suggested aspect (least recently tested). If this item re-tests an open "
            "gap, ask about the gap's decision point instead, whatever its aspect."
        )


def _brief_depths(st, chosen):
    """The evidence depth each item earns if it is answered well (the first depth is not
    written): the author prepares the notes for it; `answer` gives the examiner the figure."""
    for c in chosen:
        d = evidence_depth(
            st,
            c.get("topic"),
            c.get("aspect_hint"),
            bool(c.get("retest_gap")),
            (c.get("subtopic") or {}).get("id"),
        )
        if d and d["level"] > 1:
            c["depth"] = dict(
                d,
                how="If this item is answered well its feedback goes to this depth: write "
                "the notes for it under 'Deeper' in the item's kit section and put its "
                "studies on the verification list (references/standards.md, rule 8).",
            )


def _plan_doc(st, el, chosen, mix, fmt, basis, used_cases):
    """The plan around the briefed items: format, order, estimate, the settings the author
    writes to, the block."""
    cfg, today, block, backlog, overdue = st["config"], el.today, el.block, el.backlog, el.overdue
    order = cfg["item_order"]
    by_slot = {k: [c for c in chosen if c["slot"] == k] for k in ("case", "mcq", "focused")}
    present = (
        by_slot["mcq"] + by_slot["focused"] + by_slot["case"]
        if order != "case_first"
        else by_slot["case"] + by_slot["mcq"] + by_slot["focused"]
    )
    own_pace = pace(st)
    est = paced(
        round_minutes(len(by_slot["mcq"]), len(by_slot["focused"]), len(by_slot["case"]), fmt),
        own_pace["factor"],
    )
    plan = {
        "ok": True,
        "date": iso(today),
        "session_id": st.get("next_id"),
        "case_format": fmt if by_slot["case"] else None,
        "item_order": order,
        "presentation_order": [
            "%s %s" % (c["slot"], c.get("topic") or c.get("domain")) for c in present
        ],
        "counts": {
            "mcqs": len(by_slot["mcq"]),
            "focused": len(by_slot["focused"]),
            "case": len(by_slot["case"]),
        },
        "estimated_minutes": est,
        "lab_units": cfg["lab_units"],
        "blood_gas_units": cfg["blood_gas_units"],
        "session_minutes": cfg["session_minutes"],
        **guideline_context(st),
        "feedback_depth": cfg["feedback_depth"],
        "show_coding": cfg["show_coding"],
        "evidence_ladder": bool(effective_config(cfg)["evidence_ladder"]),
        **speed_settings(st),
        # with a usage preset other than full (issue #93): who writes the items and how far the
        # evidence check goes (author.md; absent: full, Opus and the whole list; ADR 0035)
        **(
            {
                "usage": {
                    k: v for k, v in usage_status(st).items() if k in ("mode", "author", "evidence")
                }
            }
            if usage_mode(cfg) != "full"
            else {}
        ),
        # listening (rule 8): whether the kits get a "## Listening" section, and whose shows
        "listening": listening_on(st),
        "podcast_sources": podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        ),
        # figures (ADR 0016): whether the kits get a "## Figures" section, and the caps of the usage mode
        "figures": figures_status(st),
        # the cards the author may write for the round in all, gap items first, and per item, by
        # type (rule 13, standards_cards.md; issue #203)
        "cards_per_round": cards_per_round(st),
        "card_caps": card_caps(st),
        # the fact keys the learner already has cards for (#105): write only new facts, or mark
        # a card `update: yes` when the checked source now says something different; {} with
        # flashcards off (#113: no card is written)
        "card_facts": {} if caps_off(card_caps(st)) else card_facts_for_author(st),
        # the suspended cards to rewrite (#106, deck.md §5), each an update of its fact key: only
        # when there are any, and never with flashcards off
        **(
            {"cards_rewrite": rewrites}
            if (rewrites := cards_rewrite(st, gated=False)) and not caps_off(card_caps(st))
            else {}
        ),
        # the Under the hood note (rule 8): whether the last kit of the round holds one
        "under_the_hood": under_the_hood_this_round(st, chosen, basis),
        # the basis question (rule 14): None, or {why, how} for one of the items marked basis_candidate
        "basis_question": basis,
        # what the author pitches to (standards.md rule 4): the learner's own paragraphs, never
        # the labels derived from them
        "profile": dict(
            {k: st["profile"][k] for k in ("journey", "aim", "subspecialty", "practice_setting")},
            specialty=guideline_context(st)["specialty"],
        ),
        "recent_cases_any_topic": used_cases[-15:],
        # the block: `line` is what the learner is told (theme and position); `mix` is how this
        # round's short questions were shared out (None in a one-off domain round)
        "block": dict(
            block,
            mix=mix,
            **(
                {"backlog": {"overdue": overdue, "shares": dict(spacing_policy(st).backlog_shares)}}
                if backlog
                else {}
            ),
        )
        if block
        else None,
        "items": chosen,
        "pending_errata": st["pending_errata"],
        **(
            {"estimate_rounds": own_pace["rounds"]} if own_pace["rounds"] else {}
        ),  # the estimate is at the learner's pace
        "note": "Blind: do not reveal topics, reasons or the drill before all answers are in. The "
        "learner is told the block's theme and position (block.line) and nothing more "
        "specific: never which items are on the theme, nor the domain of any other item. "
        "Make every vignette and stem clearly different from already_used and "
        "recent_cases_any_topic (patient, setting, presentation, twist). MCQs and focused "
        "questions are presented together and get their feedback before the case is shown; "
        "neither they nor their feedback may cue the case.",
    }
    return plan


def plan_round(st, options, today):
    """The plan for the next round of ledger `st` as of `today`, as a dict. `options`: the one-off
    options of the round (PLAN_OPTIONS; a dict, or parsed command-line arguments; None: none).
    Reads only; writes and prints nothing."""
    opts = plan_options(options)
    size = round_size(st, opts)
    seed = opts["seed"]
    if seed is None:
        seed = int(today.strftime("%Y%m%d")) * 100 + len(st["sessions"])
    rng = random.Random(seed)
    if opts["topic"]:
        tid, sid = named_topic(st, opts["topic"])
        opts = dict(opts, domain=topic_domain(st, tid, bp_topics(st)))
        el = Eligible(st, opts, today)
        return briefed(st, el, named_item(st, el, size, opts, tid, sid), None, opts, rng)
    el = Eligible(st, opts, today)
    chosen, mix = slotted(st, el, size, opts, rng, HiddenDraw(st, today, seed))
    return briefed(st, el, chosen, mix, opts, rng)


def plan_summary(plan, out):
    """What plan, start and prepare print about a plan: counts only, never topics."""
    counts = plan["counts"]
    return {
        "ok": True,
        "out": out,
        "items": len(plan["items"]),
        "mcqs": counts["mcqs"],
        "focused": counts["focused"],
        "case": counts["case"],
        "case_format": plan["case_format"],
        "estimated_minutes": plan["estimated_minutes"],
        **({"estimate_rounds": plan["estimate_rounds"]} if plan.get("estimate_rounds") else {}),
        "item_order": plan["item_order"],
        "session_id": plan["session_id"],
        "block": (plan.get("block") or {}).get("line"),
    }
