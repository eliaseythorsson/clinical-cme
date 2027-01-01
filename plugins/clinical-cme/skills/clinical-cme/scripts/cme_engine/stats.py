# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The learner's statistics."""

import datetime as dt
import json
import re
from collections import Counter

from .blueprint import bp_weights, significant_tokens
from .clock import HELPER_REASONS, PREP_DEMANDS, USAGE_COUNTS, USAGE_ENGINE
from .constants import (
    ART_LABELS,
    ART_MAX,
    CONF_PROB,
    DISPUTE_FAULTS,
    DISPUTE_OUTCOMES,
    DRILL_RESULTS,
    IDEA_MAX,
    LEARNER_SET_OUTCOMES,
)
from .guidelines import stats_guidelines
from .hidden_retests import hidden_retest_stats
from .page import position_lapses
from .record import dispute_fault, dispute_won, standing_positions
from .scheduling import item_outcome
from .themed_blocks import (
    WAITS,
    WAITS_OUTSIDE,
    median,
    pace,
    time_hint,
    timed_rounds,
    wait_number,
)
from .usage import agg_overrides
from .utilities import domain_of, id_num, is_case, iso, parse_date, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- stats


def coding_analytics(log):
    """The analysis of the coded rounds in `log`: reasoning (ART) and note quality (revised IDEA)
    scores, errors, confidence calibration, drills, grade disputes and what the learner set
    themselves."""
    items = [(s, it) for s in log for it in (s.get("items") or [])]
    coded = [(s, it, it.get("coding")) for s, it in items if it.get("coding")]
    art, art_f, idea_tot, idea_dom, errs = _coding_tallies(coded)
    drills = [s.get("drill") for s in log if isinstance(s.get("drill"), dict)]
    gch = [g for s in log for g in (s.get("grade_changes") or [])]
    own = [g for g in gch if g.get("outcome") in LEARNER_SET_OUTCOMES]
    disputes = [g for g in gch if g.get("outcome") not in LEARNER_SET_OUTCOMES]
    faults = Counter(dispute_fault(g) for g in disputes if dispute_won(g))  # None: not said
    shifts = [g for g in own if all(isinstance(g.get(k), (int, float)) for k in ("from", "to"))]
    scores = [s.get("score") for s in log if isinstance(s.get("score"), (int, float))]
    return {
        "sessions": len(log),
        "items": len(items),
        "items_coded": len(coded),
        "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        "art_domains": {
            k: {
                "label": ART_LABELS[k],
                "n": v["n"],
                "mean_fraction_of_max": round(v["sum"] / v["n"], 2) if v["n"] else None,
                "score_counts": v["scores"],
            }
            for k, v in art.items()
        },
        "art_domains_focused": {
            k: {
                "n": v["n"],
                "mean_fraction_of_max": round(v["sum"] / v["n"], 2) if v["n"] else None,
            }
            for k, v in art_f.items()
            if v["n"]
        },
        "items_by_type": {
            t: sum(1 for _, i in items if (i.get("type") == t or (t == "case" and is_case(i))))
            for t in ("case", "focused", "mcq")
        },
        "revised_idea": {
            "n": len(idea_tot),
            "mean_total": round(sum(idea_tot) / len(idea_tot), 2) if idea_tot else None,
            "share_high_quality": round(sum(1 for t in idea_tot if t >= 6) / len(idea_tot), 2)
            if idea_tot
            else None,
            "domain_means": {
                k: round(sum(v) / len(v), 2) if v else None for k, v in idea_dom.items()
            },
        },
        "errors": _error_analytics(errs, log),
        "confidence_calibration": _confidence_calibration(items),
        "reflection_skipped_share": round(
            sum(1 for s in log if (s.get("reflection") or {}).get("skipped")) / len(log), 2
        )
        if log
        else None,
        "drills": {
            "n": len(drills),
            "results": {r: sum(1 for d in drills if d.get("result") == r) for r in DRILL_RESULTS},
            "by_code": {
                c: [d.get("result") for d in drills if d.get("code") == c]
                for c in sorted({d.get("code") for d in drills if d.get("code")})
            },
        },
        "grade_disputes": {
            "n": len(disputes),
            "outcomes": {
                o: sum(1 for g in disputes if g.get("outcome") == o) for o in DISPUTE_OUTCOMES
            },
            # of those the learner won, or that left both views standing (#942)
            "at_fault": dict({f: faults[f] for f in DISPUTE_FAULTS}, not_said=faults[None]),
        },
        # what the learner set themselves: not disputes, the examiner's grading did not change
        "learner_overrides": {
            "scores": len(own),
            "mean_change": round(sum(g["to"] - g["from"] for g in shifts) / len(shifts), 2)
            if shifts
            else None,
            "gaps_closed": sum(len(s.get("learner_closed_gaps") or []) for s in log),
            # "I know this, stop bringing it back": counted apart (its score is among `scores`)
            "stops": sum(len(s.get("stops") or []) for s in log),
        },
    }


def _coding_tallies(coded):
    """The coded items' scores and errors: ART per domain (cases and MCQs apart from focused
    questions), revised IDEA totals and per domain, and every error with its session and item.
    Returns (art, art_focused, idea_totals, idea_by_domain, errors)."""
    art = {k: {"n": 0, "sum": 0.0, "scores": {}} for k in ART_MAX}
    art_f = {k: {"n": 0, "sum": 0.0, "scores": {}} for k in ART_MAX}
    idea_tot, idea_dom, errs = [], {k: [] for k in IDEA_MAX}, []
    for s, it, c in coded:
        bucket = art_f if it.get("type") == "focused" else art
        for k, v in (c.get("art") or {}).items():
            if k in bucket and isinstance(v, (int, float)):
                bucket[k]["n"] += 1
                bucket[k]["sum"] += float(v) / ART_MAX[k]
                bucket[k]["scores"][str(v)] = bucket[k]["scores"].get(str(v), 0) + 1
        idea = c.get("idea") or {}
        if idea and all(isinstance(idea.get(k), (int, float)) for k in IDEA_MAX):
            idea_tot.append(sum(idea[k] for k in IDEA_MAX))
            for k in IDEA_MAX:
                idea_dom[k].append(idea[k])
        for e in c.get("errors") or []:
            errs.append(
                dict(
                    e,
                    id=s.get("id"),
                    date=s.get("date"),
                    topic=it.get("topic"),
                    item_type=it.get("type"),
                )
            )
    return art, art_f, idea_tot, idea_dom, errs


def _error_counts(errs, key, multi=False):
    """The errors by the value of `key` (each of its values with `multi`), most frequent first,
    each with the sessions it came up in."""
    out = {}
    for e in errs:
        vals = e.get(key) or []
        for v in vals if multi else [vals]:
            if v:
                out.setdefault(v, []).append(e.get("id"))
    return {
        k: {"n": len(v), "sessions": sorted(set(x for x in v if x), key=id_num)}
        for k, v in sorted(out.items(), key=lambda kv: -len(kv[1]))
    }


def _error_analytics(errs, log):
    """The errors: how many, by kind, the critical ones and those with a bias named."""
    return {
        "total": len(errs),
        "per_session": round(len(errs) / len(log), 2) if log else None,
        "by_category": _error_counts(errs, "category"),
        "by_knowledge_type": _error_counts(errs, "knowledge_type"),
        "by_reasoning_step": _error_counts(errs, "art_domain"),
        "by_severity": _error_counts(errs, "severity"),
        "by_bias": _error_counts(errs, "bias", multi=True),
        "critical": [
            {"id": e["id"], "topic": e["topic"], "element": e.get("element")}
            for e in errs
            if e.get("severity") == "critical"
        ],
        "with_bias_evidence": [
            {
                "id": e["id"],
                "topic": e["topic"],
                "bias": e.get("bias"),
                "evidence": e.get("bias_evidence"),
            }
            for e in errs
            if e.get("bias")
        ],
    }


def _confidence_calibration(items):
    """Confidence against outcome: per confidence level, the expected and observed share right,
    the Brier score and the overconfidence index."""
    table, brier, exp_all, obs_all = {}, [], [], []
    for _s, it in items:
        conf = (it.get("confidence") or "").lower()
        out = item_outcome(it)
        if conf in CONF_PROB and out is not None:
            row = table.setdefault(conf, {"n": 0, "expected": CONF_PROB[conf], "obs_sum": 0.0})
            row["n"] += 1
            row["obs_sum"] += out
            brier.append((CONF_PROB[conf] - out) ** 2)
            exp_all.append(CONF_PROB[conf])
            obs_all.append(out)
    for row in table.values():
        row["observed"] = round(row.pop("obs_sum") / row["n"], 2)
        row["gap"] = round(row["expected"] - row["observed"], 2)
    return {
        "table": table,
        "brier_score": round(sum(brier) / len(brier), 3) if brier else None,
        "overconfidence_index": round(sum(exp_all) / len(exp_all) - sum(obs_all) / len(obs_all), 2)
        if obs_all
        else None,
        "items_with_confidence": len(brier),
    }


def agg_analytics(agg):
    cal = {
        k: {
            "n": v[0],
            "expected": CONF_PROB[k],
            "observed": round(v[1] / v[0], 2) if v[0] else None,
        }
        for k, v in agg["calibration"].items()
        if v[0]
    }
    return {
        "sessions": agg["sessions"],
        "items": agg["items"],
        "mean_score": round(agg["score_sum"] / agg["score_n"], 2) if agg["score_n"] else None,
        "minutes": agg["minutes"],
        "reading_minutes": agg["reading_minutes"],
        "mcq_accuracy": round(agg["mcq_correct"] / agg["mcqs"], 2) if agg["mcqs"] else None,
        "focused": agg.get("focused", 0),
        "focused_mean_mastery": round(agg.get("focused_mastery_sum", 0.0) / agg["focused"], 2)
        if agg.get("focused")
        else None,
        "art_domains_focused": {
            k: {"n": v[1], "mean_fraction_of_max": round(v[0] / v[1], 2)}
            for k, v in (agg.get("art_focused") or {}).items()
            if v[1]
        },
        "art_domains": {
            k: {
                "label": ART_LABELS[k],
                "n": v[1],
                "mean_fraction_of_max": round(v[0] / v[1], 2) if v[1] else None,
            }
            for k, v in agg["art"].items()
        },
        "revised_idea": {
            "n": agg["idea"][1],
            "mean_total": round(agg["idea"][0] / agg["idea"][1], 2) if agg["idea"][1] else None,
            "share_high_quality": round(agg["idea"][2] / agg["idea"][1], 2)
            if agg["idea"][1]
            else None,
        },
        "errors": agg["errors"],
        "confidence_calibration": {
            "table": cal,
            "brier_score": round(agg["brier"][0] / agg["brier"][1], 3) if agg["brier"][1] else None,
            "items_with_confidence": agg["brier"][1],
        },
        "drills": agg["drills"],
        "grade_disputes": agg["disputes"],
        "learner_overrides": {
            "scores": agg_overrides(agg)["scores"],
            "gaps_closed": agg_overrides(agg)["gaps"],
            "stops": agg_overrides(agg).get("stops", 0),
        },
        "reflection_skipped": agg["reflection_skipped"],
    }


WAITS_NOTE = (
    "`waits` names what a round's `waiting` is made of: in `by_round` its minutes add up to it. "
    "`split_answer` is the learner's own time between the messages of one answer; `unnamed` is what "
    "no name fits. `waits_outside`, the save and the close, are no part of `waiting` or of the "
    "round's minutes: never add them. `cut`: minutes left out of a stretch of over 15. A round from "
    "before the waits were named has none, and each median is over the `rounds` that had that wait."
)


def _waits_of(s, field):
    """A session's waits by name, less what is not one (a hand-edited ledger)."""
    waits = s["timing"].get(field)
    return {
        k: w
        for k, w in (waits.items() if isinstance(waits, dict) else ())
        if isinstance(w, dict) and wait_number(w.get("minutes"))
    }


def _waits_row(s):
    row = {"session": s.get("id"), "date": s.get("date"), "waiting": s["timing"].get("waiting")}
    for field in ("waits", "waits_outside"):
        if _waits_of(s, field):
            row[field] = _waits_of(s, field)
    return row


def timing_stats(st):
    """Measured time over the last timed rounds, for the review: medians per round, the pace
    against the defaults and the hint. Sessions without stamps (older versions) are left out."""
    rounds = timed_rounds(st)
    p = pace(st)
    hint = time_hint(st)

    def med(k):
        return median([float((s["timing"].get(k)) or 0) for s in rounds])

    def numbers(k, message):  # only the rounds that timed it (#681, #706)
        got = [s["timing"].get(message) for s in rounds]
        got = [w.get(k) for w in got if isinstance(w, dict)]
        return [float(v) for v in got if type(v) in (int, float)]

    def waits(message):  # each median with the number of rounds behind it
        first, done = numbers("first_words", message), numbers("complete", message)
        return {
            "median_first_words": median(first),
            "median_complete": median(done),
            "rounds_first_words": len(first),
            "rounds_complete": len(done),
        }

    def opening(part):
        got = [(s["timing"].get("opening") or {}).get(part) for s in rounds]
        return median([float(v) for v in got if v is not None])

    def named(field, names):  # each wait over the rounds that had it (#922)
        out = {}
        for name in names:
            got = [_waits_of(s, field).get(name) for s in rounds]
            got = [w for w in got if w]
            if got:
                out[name] = {
                    "median_minutes": median([float(w["minutes"]) for w in got]),
                    "rounds": len(got),
                }
                cut = sum(1 for w in got if "cut" in w)
                if cut:
                    out[name]["rounds_cut"] = cut
        return out

    return {
        "timed_rounds": len(rounds),
        "session_ids": [s.get("id") for s in rounds],
        "median_minutes": p["median_minutes"],
        "budget_minutes": st["config"]["session_minutes"],
        "median_answering": med("answering"),
        "median_waiting": med("waiting"),
        "median_reading": med("reading"),
        "median_delivering": median(  # only the rounds sent in pieces
            [float(s["timing"]["delivering"]) for s in rounds if "delivering" in s["timing"]]
        ),
        "opening": {k: opening(k) for k in ("asked_seconds", "typed_seconds")},
        "questions_feedback": waits("questions_feedback"),
        "feedback": waits("feedback"),
        "waits": named("waits", WAITS),
        "waits_outside": named("waits_outside", WAITS_OUTSIDE),
        "by_round": [_waits_row(s) for s in rounds],
        "waits_note": WAITS_NOTE,
        "idle_cut_total": round(sum(float(s["timing"].get("idle_cut") or 0) for s in rounds), 1),
        "pace": p["own"],
        "estimate_factor": p["factor"],
        "hint": hint["text"] if hint else None,
    }


USAGE_SHOWN = 12  # the last rounds `stats` lists one by one
USAGE_NOTE = (
    "Two kinds of figure, never added together. Host figures (requests, tokens, model, helpers) "
    "are what the app reported for the conversation and were filed by hand: a round without them "
    "had none to file, and a helper's own use counts only where it was given. Engine counts are "
    "proxies the engine noted itself: the words of the messages filed as sent, the bytes of the "
    "reference files it named to read (each once a phase; SKILL.md, the app's instructions and "
    "the round's own files not at all) and the helpers it asked for. Counts filed at the close "
    "stop there: the close message and the preparation count only when filed again after them."
)


def _usage_row(s):
    u = s["usage"]
    eng = u.get("engine") or {}
    row = {
        "session": s.get("id"),
        "date": s.get("date"),
        "items": len(s.get("items") or []),
        "settings": u.get("settings"),
        "engine": {k: sum(v.values()) for k, v in eng.items() if k in USAGE_ENGINE},
    }
    row.update({k: eng[k] for k in ("copies", "bank") if k in eng})
    if u.get("prepared"):
        row["prepared"] = u["prepared"]
    host = u.get("host") or {}
    if host:
        row["host"] = {k: host[k] for k in USAGE_COUNTS + ("model",) if k in host}
        if host.get("helpers"):
            row["host"]["helpers"] = host["helpers"]
    return row


def _prepared_medians(costs):
    """What each reason to start a helper cost a round, why rounds went back, what became of what they ask for
    (#940) and the page text their helpers were given (#921), as medians over the rounds whose record has it. A
    round's helpers of one reason are summed first, and a round where one of them has no figure is in no median
    of it."""
    out = {}
    each = [c["by_helper"] for c in costs if c.get("by_helper")]
    reasons = {}
    for why in HELPER_REASONS:
        groups = [[e for e in es if e.get("reason") == why] for es in each]
        groups = [g for g in groups if g]
        if not groups:
            continue
        reasons[why] = {"rounds": len(groups), "helpers": median([len(g) for g in groups])}
        for k in ("minutes", "tokens"):
            v = [round(sum(e[k] for e in g), 1) for g in groups if all(k in e for e in g)]
            if v:
                reasons[why][k] = median(v)
    if reasons:
        out["prepared_by_reason"] = reasons
    noted = [c for c in costs if "sent_back" in c]
    if noted:
        back = [c["sent_back"] for c in noted if c["sent_back"]]
        out["prepared_sent_back"] = {"rounds": "%d of %d" % (len(back), len(noted))}
        out["prepared_sent_back"]["findings"] = median(
            [sum(c["sent_back"].values()) for c in noted]
        )
        kinds = {}
        for b in back:
            for k, n in b.items():
                kinds[k] = kinds.get(k, 0) + n
        if kinds:
            out["prepared_sent_back"]["kinds"] = kinds
        settled = [c["settled"] for c in noted if "settled" in c]
        if settled:
            out["prepared_sent_back"]["settled"] = median(settled)
        accepted = sum(c.get("accepted", 0) for c in noted)
        if accepted:  # in all, as the kinds are
            out["prepared_sent_back"]["accepted"] = accepted
    asked = [c["demands"] for c in costs if isinstance(c.get("demands"), dict)]
    if asked:  # what the checker ruled on, and what became of it (#940)
        out["prepared_demands"] = {"rounds": len(asked)}
        out["prepared_demands"].update(
            {k: median([d.get(k, 0) for d in asked]) for k in PREP_DEMANDS}
        )
    pages = [c["page_text"] for c in costs if "printed" in (c.get("page_text") or {})]
    if pages:
        out["prepared_page_text"] = {"rounds": len(pages)}
        for k in ("held", "printed"):
            out["prepared_page_text"][k] = median([p[k] for p in pages])
    return out


def usage_stats(st):
    """The rounds' usage records on record (#669), this period's and earlier ones: the last
    USAGE_SHOWN one by one, medians per round by the settings in force, and what is and is not
    counted. None when no round has one."""
    rows = [
        _usage_row(s)
        for s in st["previous"] + st["sessions"]
        if isinstance(s, dict) and isinstance(s.get("usage"), dict)
    ]
    if not rows:
        return None
    groups = {}
    for r in rows:
        cfg = r.get("settings") or {}
        name = "%s%s%s" % (
            cfg.get("usage") or "full",
            ", claims first" if cfg.get("claims_first") else "",
            ", helpers" if cfg.get("helpers") else ", no helpers",
        )
        groups.setdefault(name, []).append(r)
    by = {}
    for name, rs in groups.items():
        med = {"rounds": len(rs)}
        for k in USAGE_ENGINE:
            v = [r["engine"][k] for r in rs if k in r["engine"]]
            if v:
                med[k] = median(v)
        for k in ("requests", "output", "cache_read"):
            v = [r["host"][k] for r in rs if k in (r.get("host") or {})]
            if v:
                med["host_" + k] = median(v)
        med.update(_prepared_medians([r["prepared"] for r in rs if r.get("prepared")]))
        for k in ("minutes", "tokens"):  # what the rounds themselves cost to prepare (#913)
            v = [r["prepared"][k] for r in rs if k in (r.get("prepared") or {})]
            if v:
                med["prepared_" + k] = median(v)
        v = [r["copies"].get("as_sent", 0) for r in rs if r.get("copies")]
        if v:
            med["messages_copied"] = median(v)
        v = [r["bank"] == "came" for r in rs if r.get("bank")]
        if v:
            med["bank_came"] = "%d of %d" % (sum(v), len(v))
        by[name] = med
    return {
        "rounds": len(rows),
        "with_host_figures": sum(1 for r in rows if r.get("host")),
        "last": rows[-USAGE_SHOWN:],
        "by_settings": by,
        "note": USAGE_NOTE,
    }


def cmd_stats(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    cfg, prof, rv = st["config"], st["profile"], st["review"]
    log = st["sessions"]
    start = parse_date(rv["period_start"])
    days = max(1, (today - start).days + 1) if start else None
    weeks = days / 7.0 if days else None
    minutes = [s.get("minutes") for s in log if isinstance(s.get("minutes"), (int, float))]
    reading = [
        s.get("reading_minutes") for s in log if isinstance(s.get("reading_minutes"), (int, float))
    ]
    mcq_total = sum(int(s.get("mcqs") or 0) for s in log)
    mcq_correct = sum(int(s.get("mcq_correct") or 0) for s in log)
    focused_m = [
        float(it.get("mastery") or 0)
        for s in log
        for it in s.get("items") or []
        if it.get("type") == "focused"
    ]
    period_ids = {s.get("id") for s in log}
    per_domain, calib, improved, declined = _topic_trends(st, start)
    perf = [
        s.get("self_performance")
        for s in log
        if isinstance(s.get("self_performance"), (int, float))
    ]
    scores = [s.get("score") for s in log if isinstance(s.get("score"), (int, float))]
    long_open = [
        g
        for g in st["gaps"]
        if parse_date(g.get("opened") or g.get("date"))
        and (today - parse_date(g.get("opened") or g.get("date"))).days >= 60
    ]
    conf_err = {
        tid: n
        for tid, t in st["topics"].items()
        for n in [sum(1 for h in t.get("history") or [] if h[3] == "confident_error")]
        if n >= 2
    }
    learning = [
        {"id": s.get("id"), "n": i + 1, "date": s.get("date"), "point": k}
        for s in log
        for i, k in enumerate(s.get("key_learning") or [])
    ]
    checks = st["teaching_point_checks"]
    unchecked = [p for p in learning if "%s.%s" % (p["id"], p["n"]) not in checks]
    blind = _never_self_reported(st, log)
    in_period = _resolved_in_period(st, start)
    out = {
        "ok": True,
        "period_start": iso(start),
        "period_end": iso(today),
        "sessions": len(log),
        "sessions_per_week": round(len(log) / weeks, 2) if weeks else None,
        "target_sessions_per_week": cfg["target_sessions_per_week"],
        "minutes_recorded": sum(minutes),
        "sessions_without_timing": len(log) - len(minutes),
        "estimated_total_minutes": sum(minutes)
        + (len(log) - len(minutes)) * int(cfg["session_minutes"]),
        "reading_minutes_reported": sum(reading),
        "timing": timing_stats(st),
        "usage": usage_stats(st),
        "items": {
            "cases": sum(1 for s in log for it in s.get("items") or [] if is_case(it)),
            "focused": len(focused_m),
            "focused_mean_mastery": round(sum(focused_m) / len(focused_m), 2)
            if focused_m
            else None,
            "mcqs": mcq_total,
            "mcq_correct": mcq_correct,
            "mcq_accuracy": round(mcq_correct / mcq_total, 2) if mcq_total else None,
        },
        "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        "mean_self_performance": round(sum(perf) / len(perf), 2) if perf else None,
        "per_domain": per_domain,
        "domains_not_covered": sorted(d for d in bp_weights(st) if d not in per_domain),
        "calibration_counts": calib,
        "topics_improved": improved,
        "topics_declined": declined,
        "gaps_resolved": [g for g in in_period if g.get("closed_by") not in ("learner", "cards")],
        "gaps_closed_by_learner": [g for g in in_period if g.get("closed_by") == "learner"],
        # closed by the fact-gap pass (#205): carried by cards, not learned by a retest
        "gaps_closed_by_cards": [g for g in in_period if g.get("closed_by") == "cards"],
        "open_gaps": st["gaps"],
        "gaps_open_60_days_or_more": long_open,
        "topics_with_repeated_confident_errors": conf_err,
        "graded_gaps_never_self_reported": blind,
        "key_learning": learning,
        "teaching_points_unchecked": unchecked,
        "domain_self_ratings": prof["domain_self_ratings"],
        "domain_emphasis": prof["domain_emphasis"],
        "journey": prof["journey"],
        "aim": prof["aim"],
        "goals": prof["goals"],
        "analysis": {
            "period": coding_analytics(log),
            "previous_period": coding_analytics(st["previous"]) if st["previous"] else None,
            "all_time": agg_analytics(st["agg"]),
        },
        # the hidden retests (#755), all time and as totals only
        "hidden_retests": hidden_retest_stats(st["agg"]),
        "period_session_ids": sorted(period_ids, key=id_num),
        "previous_reviews": [
            {
                "date": r.get("date"),
                "doc": r.get("doc"),
                "headline": r.get("headline"),
                "change_plan": r.get("change_plan"),
            }
            for r in st["reviews"]
        ],
        "active_drills": st["drills"],
        "pending_errata": st["pending_errata"],
        "errata": st["errata"],
        # the learner's position notes in force, each listed at the review to keep or drop
        "positions": [
            dict(
                p,
                label=(st["topics"].get(p.get("topic")) or {}).get("label"),
                lapses=iso(position_lapses(p)),
            )
            for p in standing_positions(st, today)
        ],
        # the blueprint's guideline tags (issue #90): what their check records say, for the review
        "guidelines": stats_guidelines(work, info, st, today),
    }
    print(json.dumps(out, indent=1, ensure_ascii=False))


# ---- cmd_stats' steps


def _period_rounds(st, start):
    """The rounds of the period: those in `sessions`, whatever their date (one played on the day of
    the review, after it, or another device's of an earlier day, published after it, is dated
    before `start`), and those the cap moved to `previous` while the period ran."""
    moved = [
        s for s in st["previous"] if start and (parse_date(s.get("date")) or dt.date.min) >= start
    ]
    return moved + st["sessions"]


def _resolved_in_period(st, start):
    """The gaps resolved since `start`, and those a round of the period dated before it resolved:
    by the round a closing names, else by its day and topic, unless a reviewed round shares both."""
    rounds = _period_rounds(st, start)
    ids = {s.get("id") for s in rounds}

    def tested(log):
        return {(s.get("date"), t) for s in log for t in s.get("topics") or []}

    ours = tested(rounds) - tested(s for s in st["previous"] if s.get("id") not in ids)

    def counts(g):
        day = parse_date(g.get("resolved"))
        if not day or not start:
            return False
        if day >= start or g.get("session") in ids:
            return True
        return not g.get("closed_by") and (g["resolved"], g.get("topic")) in ours

    return [g for g in st["resolved"] if counts(g)]


def _topic_trends(st, start):
    """Per domain, the topics tested in the period opened on `start` (attempts, mean latest mastery), the
    calibration of those attempts, and the topics whose mastery rose or fell by 1.5 or more over
    their whole history. Returns (per_domain, calibration counts, improved, declined)."""
    per_domain, calib = {}, {}
    improved, declined = [], []
    # each round adds one row to a topic it tests, so the period's are the last ones
    rows = Counter(t for s in _period_rounds(st, start) for t in s.get("topics") or [])
    for tid, t in st["topics"].items():
        hist = (t.get("history") or [])[-rows[tid] :] if rows[tid] else []
        if hist:
            d = t.get("domain") or domain_of(tid)
            dd = per_domain.setdefault(d, {"topics": 0, "attempts": 0, "mastery_sum": 0.0})
            dd["topics"] += 1
            dd["attempts"] += len(hist)
            dd["mastery_sum"] += float(hist[-1][1] or 0)
            for h in hist:
                calib[h[3] or "not_rated"] = calib.get(h[3] or "not_rated", 0) + 1
        full = t.get("history") or []
        if len(full) >= 2 and full[0][1] is not None and full[-1][1] is not None:
            if full[-1][1] - full[0][1] >= 1.5:
                improved.append({"topic": tid, "from": full[0][1], "to": full[-1][1]})
            elif full[0][1] - full[-1][1] >= 1.5:
                declined.append({"topic": tid, "from": full[0][1], "to": full[-1][1]})
    for v in per_domain.values():
        v["mean_latest_mastery"] = round(v.pop("mastery_sum") / v["topics"], 2)
    return per_domain, calib, improved, declined


def _never_self_reported(st, log):
    """The open gaps the grading found that the learner never named in a reflection (by the
    significant words of the topic's label)."""
    blind = []
    named = " ".join(((s.get("reflection") or {}).get("gaps") or "") for s in log).lower()
    for g in st["gaps"]:
        lbl = (st["topics"].get(g["topic"]) or {}).get("label") or ""
        if "self" not in (g.get("source") or []) and not (
            significant_tokens(lbl) & set(re.findall(r"[a-z]{5,}", named))
        ):
            blind.append({"topic": g["topic"], "label": lbl, "gap": g.get("gap")})
    return blind
