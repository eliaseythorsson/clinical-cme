# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Open and start: the neutral status and the first message."""

import datetime as dt
import json
import os

from .clock import start_times
from .constants import EXTRAS, PARAGRAPHS
from .layout import PREPARED_PATH
from .ledger import note_utc_offset
from .plan import plan_round, plan_summary
from .podcasts import thin_coverage
from .prepared import drop_round_claims, not_allowed_line, take_prepared
from .scheduling import review_status, topics_due
from .spacing import spacing_notice, spacing_status
from .store import NEUTRAL, ROUND, open_work, set_aside_round, write_ledger
from .themed_blocks import based_on, block_status, next_block, plan_counts
from .usage import (
    MIX_KEYS,
    OTHER_ROUND,
    apply_prefs,
    figures_status,
    guideline_context,
    listening_status,
    mix_in_force,
    round_mixes,
    spacing_preset_new,
    speed_settings,
    speed_settings_new,
    usage_mode,
    usage_status,
)
from .utilities import (
    WORK_FILE,
    given_at,
    given_offset,
    given_today,
    iso,
    job_date,
    labels_needed,
    learner_today,
    load_json,
    load_json_arg,
    mix_text,
    page_rewrites,
    paragraphs_changed,
    parse_date,
    save_json,
    start_page_changes,
)
from .websites import websites_said, websites_to_say
from .work import (
    EVIDENCE_FOR,
    PLAN_FILE,
    SEALED_FILES,
    current_ledger,
    job,
    publish_set,
    refuse_newer,
    store_file,
)

# ---------------------------------------------------------------- open and start: neutral status and first message


def status_dict(st, path, today):
    cfg = st["config"]
    due = topics_due(st, today)
    all_sessions = st["previous"] + st["sessions"]  # a review files the period's under `previous`
    last = all_sessions[-1] if all_sessions else None
    week_ago = today - dt.timedelta(days=7)
    this_week = sum(
        1 for s in all_sessions if parse_date(s.get("date")) and parse_date(s["date"]) > week_ago
    )
    rdue, rdate = review_status(st, today)
    sites = websites_to_say(st)
    return {
        "ok": True,
        "date": iso(today),
        "gen": st.get("gen"),
        "next_id": st.get("next_id"),
        "onboarding_needed": not st["profile"]["onboarded_at"],
        "last_session": {
            "id": last.get("id"),
            "date": last.get("date"),
            "items": len(last.get("items") or []),
            "unreflected": last.get("id") == st.get("unreflected"),
        }
        if last
        else None,
        "days_since_last_session": (today - parse_date(last["date"])).days
        if last and parse_date(last.get("date"))
        else None,
        "sessions_this_week": this_week,
        "target_sessions_per_week": cfg["target_sessions_per_week"],
        "due_count": len(due),
        "overdue_7d_count": sum(1 for t in due if (today - parse_date(t["due"])).days >= 7),
        "open_gaps": len(st["gaps"]),
        "review_due": rdue,
        "review_due_date": rdate,
        "pending_errata_count": len(st["pending_errata"]),
        "drills_active": len(st["drills"]),
        # the block the next round belongs to; `line` is what the opening line says about it
        "block": status_block(st),
        "round": dict(
            {k: v for k, v in mix_in_force(st).items() if k != "case_every"},
            minutes=cfg["session_minutes"],
            item_order=cfg["item_order"],
            # two rounds that take turns (issue #759): the second; the next one's is the plan's
            **({"other_round": round_mixes(st)[1]} if round_mixes(st)[1] else {}),
        ),
        # usage: full or economy (issue #93): who writes the items, how far the evidence check goes,
        # and the settings the preset decides as they take effect
        # (`kept` without the basis questions: nothing `start` prints names them, rule 14)
        "usage": dict(
            usage_status(st), kept=[k for k in usage_status(st)["kept"] if k != "basis_questions"]
        ),
        # display labels the assistant still has to derive from the learner's paragraphs (None: none)
        "labels_needed": labels_needed(st),
        **speed_settings(st),
        **guideline_context(st),  # what the examiner grades against
        # the learner's own paragraphs: the examiner pitches the feedback to them (standards.md rule 4)
        "pitch": {k: (st["profile"][k] or None) for k, _, _ in PARAGRAPHS},
        # podcast episodes in the final feedback (listening.md): on or off, the shows to prefer and
        # to avoid, `ask_sources` while the learner has not been asked for them yet, and
        # `thin_coverage` when a block starts in a field the show list hardly covers (issue #238)
        "listening": start_listening(st),
        # where the learner keeps the index of their own library, or None (evidence_library.md:
        # the examiner brings it into the work folder before the evidence is checked)
        "library": st["profile"].get("library"),
        # links to figures of the visual findings the feedback teaches: on or off, and the caps
        # of the usage mode (feedback_live.md section 2, Figures)
        "figures": figures_status(st),
        "prepare_task": bool(cfg["prepare_task"]),
        "reminders": cfg["reminders"],
        "bytes": os.path.getsize(path),
        # true until the first save with version 4.3: tell the learner once about the speed settings
        "speed_settings_new": speed_settings_new(path),
        # the spacing preset in force (issue #200), and `spacing_new`, the line that tells a learner
        # from before the presets once what their spacing now is (null for everyone else)
        "spacing": spacing_status(st),
        "spacing_new": spacing_notice(cfg) if spacing_preset_new(path) else None,
        # the websites the shell reads (issue #597): only when there is something to do, and never
        # before the learner's first round is closed (#599)
        **({"websites": sites} if sites else {}),
    }


def start_listening(st):
    """listening_status and, in the first round of a block whose field fewer than two of the
    listed shows cover, `thin_coverage`: {"area", "shows", "field"}, for one line to the learner."""
    out = listening_status(st)
    block = block_status(st)
    thin = thin_coverage(st, block["name"]) if block and block["starts"] else None
    if thin:
        out["thin_coverage"] = dict(thin, field=block["name"])
    return out


def status_block(st):
    """block_status, with the reason for the theme while the block has not begun (the opening
    line of its first round gives it)."""
    out = block_status(st)
    if out and out["starts"]:
        out["reason"] = next_block(st)[0].get("reason")
    return out


def cmd_start(args):
    """Start a round in the work folder: neutral status and plan counts (never topics) and, with
    a prepared round that still fits, the first part to present. With --store the work folder
    is opened first (what `open` does); without, the round continues the job that is open. Either
    way the round's date is set now (--today, else the learner's date at --at or now) and is the
    job's date from here on."""
    today = given_today(args)
    at = given_at(args)
    offset = given_offset(args)
    work = args.work
    extra = {}
    if args.store:
        info, _, extra = open_work(
            work, args.store, args.version, load_json_arg(args.prefs), today, at=at, offset=offset
        )
        today = parse_date(info["started"])
    else:
        info = job(args)[1]
        if args.prefs:
            info["prefs"] = load_json_arg(args.prefs)
        if args.version:
            info["version"] = args.version
        refuse_newer(current_ledger(work, info)[0])  # before the earlier round's files are moved
        set_aside = set_aside_round(work)  # a round after another job here: its files must not mix
        if set_aside:
            extra["earlier_set_aside"] = set_aside
            for step in info.get("steps") or []:  # a rebase runs them with their round's files
                step.setdefault("aside", set_aside)
    st, path = current_ledger(work, info)
    today = today or learner_today(st["profile"], at, offset) or job_date(work) or dt.date.today()
    refuse_newer(st)  # a round this engine could not save is not begun
    spacing_new = spacing_preset_new(path)  # read before a write below stores the preset
    if not args.store and note_utc_offset(st, offset):
        path, _ = write_ledger(work, info, st, today, NEUTRAL, extra)
        extra["utc_offset_recorded"] = offset
    prefs_warn = []
    prefs_changes = apply_prefs(st, info.get("prefs"), prefs_warn)
    rewritten = page_rewrites(prefs_changes)
    kept = {}
    if rewritten:
        # a paragraph written on the page changes what the author pitches to, and the usage who
        # writes the items and how far they are checked: either is kept in the ledger at once (the
        # labels the assistant derives next are set on a paragraph), and the round prepared before
        # it is set aside
        path, _ = write_ledger(work, info, st, today, ROUND, kept)
    status = status_dict(st, path, today)
    status["spacing_new"] = spacing_notice(st["config"]) if spacing_new else None
    status.update(extra)
    status.update(kept)
    status["work"] = os.path.abspath(work)
    info.update({"session_id": st.get("next_id"), "started": iso(today)})
    info.pop("closed", None)
    save_json(info, os.path.join(work, WORK_FILE))
    publish_set(work, info)
    if prefs_changes:
        status["page_settings_applied"] = start_page_changes(prefs_changes)
    if prefs_warn:
        status["warnings"] = list(status.get("warnings") or []) + prefs_warn
    if status["onboarding_needed"]:
        status["plan"] = None
        print(json.dumps(status, ensure_ascii=False))
        return
    plan_path = os.path.join(work, PLAN_FILE)
    plan_out = None
    drop_round_claims(work)  # an earlier round's claims are never this round's (issue #498)
    if args.no_prepared:
        prepared = {"used": False, "why": "--no-prepared was given for this round"}
    elif rewritten:
        named = [r for r in rewritten if r not in EXTRAS.values()]  # the extras unnamed (rule 14)
        named += ["the extras"] if len(named) < len(rewritten) else []
        prepared = {"used": False, "why": "%s changed on the page" % " and ".join(named)}
    else:
        prepared = take_prepared(
            args, st, today, store_file(work, info, PREPARED_PATH), work, plan_path
        )
    status["prepared"] = {
        k: v for k, v in prepared.items() if k in ("used", "why", "made", "ready", "present_block")
    }
    if prepared.get("mix") is not None:
        # the prepared round was written for another mix than the one in force: the learner's
        # latest choice wins, the prepared round is set aside, and the round says so
        used, source = (
            plan_counts(st),
            ("page" if prefs_changes and "unchanged" not in prefs_changes else "settings"),
        )
        status["round_mix"] = {
            "used": used,
            "prepared": prepared["mix"],
            "source": source,
            "say": "Using the mix %s: %s. The round prepared ahead was written for %s and is set aside, "
            "so this round is written now."
            % (
                "you set on your page"
                if source == "page" and any(k in prefs_changes for k in MIX_KEYS + (OTHER_ROUND,))
                else "of the usage you set on your page (%s)"
                % usage_mode(st["config"]).capitalize()
                if source == "page" and "usage" in prefs_changes
                else "in your settings",
                mix_text(used),
                mix_text(prepared["mix"]),
            ),
        }
    if prepared["used"]:
        plan_out = prepared["summary"]
        status["present"] = prepared["present"]
        # the sites its checkers found the account does not allow (issue #598), said once, here;
        # not before the learner's first round is closed, nor once they declined the setup (#599)
        kept = (load_json(plan_path).get("prepared") or {}).get("fetch_not_allowed")
        line = not_allowed_line(kept) if websites_said(st) else None
        if line:
            status["fetch_not_allowed"] = line
    else:
        plan = plan_round(st, args, today)
        save_json(plan, plan_path)
        plan_out = plan_summary(plan, plan_path)
    status["plan"] = plan_out
    # everything the first message needs, so that nothing else is run or read before it (issue #43)
    # the round's clock starts; with a prepared round the first part goes out with this output
    first = prepared.get("present_block") or (
        "questions"
        if (plan_out.get("mcqs") or plan_out.get("focused"))
        and plan_out.get("item_order") != "case_first"
        else "case"
    )
    status["started_at"] = start_times(
        work, st.get("next_id"), first, bool(prepared["used"]), args.at
    )
    status["opening"] = opening_line(status, plan_out, today)
    paragraphs = paragraphs_changed(prefs_changes)
    if paragraphs:
        status["opening"] += (
            " This round is written now, for what you wrote on your page about %s."
            % " and ".join(paragraphs)
        )
    if "usage" in rewritten:
        status["opening"] += (
            " This round is written now, for the usage you set on your page: %s."
            % usage_mode(st["config"]).capitalize()
        )
    if "spacing" in rewritten:
        status["opening"] += (
            " This round is written now, for the spacing you set on your page: %s."
            % status["spacing"]["name"]
        )
    if any(r in EXTRAS.values() for r in rewritten):
        status["opening"] += " This round is written now, for the extras you switched on your page."
    if prepared["used"]:
        ready = prepared["ready"]
        status["prepared"]["unchecked"] = [
            n for n in SEALED_FILES if n in ready and EVIDENCE_FOR[n] not in ready
        ]
    print(json.dumps(status, ensure_ascii=False))


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def opening_line(status, plan, today):
    """The opening line of a round, from neutral facts only: the mix, the time, the block's
    theme and position, the last saved session. Never a topic."""
    line = "Today's round: %s, about %s minutes%s." % (
        mix_text(plan),
        plan.get("estimated_minutes"),
        " (%s)" % based_on(plan.get("estimate_rounds")) if plan.get("estimate_rounds") else "",
    )
    block = status.get("block")
    if block:
        line += " %s." % block["line"]
        if block.get("starts") and block.get("reason"):
            line += " New block: %s." % block["reason"].rstrip(".")
    last = parse_date((status.get("last_session") or {}).get("date"))
    if last:
        line += " Last saved session: %d %s%s." % (
            last.day,
            MONTHS[last.month - 1],
            "" if last.year == today.year else " %d" % last.year,
        )
    return line
