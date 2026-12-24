# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Review, position, snooze, settings and theme."""

import copy
import datetime as dt
import json
import os

from .bank_own import bank_place_asked
from .bank_place import bank_place_value, bank_status
from .bank_start import bank_chosen
from .blueprint import migrate_domains, read_blueprint
from .cards import seed_cards_to_sign, set_deck_home, set_signing, signing_time
from .claims_signing import (
    CLAIMS_SIGNING_RE,
    SIGNING_ENTRIES,
    SIGNING_ENTRIES_SAY,
    SIGNING_REFUSED,
    SIGNING_SETUP,
    signing_blocked,
    signing_not_yet,
)
from .constants import (
    CARDS_PER_ROUND_LIMITS,
    CLAIMS_INBOX_RE,
    CONTENT_NEUTRAL_CONFIG,
    CONTENT_NEUTRAL_PROFILE,
    EXTRAS,
)
from .ledger import fill_defaults, to_previous
from .network import suggest_network, take_network
from .page import position_lapses, set_page_link
from .record import lapse_positions, position_for_round, standing_positions
from .signatures import SIGNING_OWN, own_signing
from .spacing import SPACING_PRESETS, spacing_problems, spacing_status
from .start import status_block
from .store import NEUTRAL, ROUND, commit, written
from .themed_blocks import (
    based_on,
    block_end,
    change_theme,
    domain_name,
    mix_estimate,
    plan_counts,
    propose_theme,
    time_hint,
)
from .usage import (
    GUIDELINE_SWEEPS,
    MIX_KEYS,
    OTHER_ROUND,
    PRESET_KEYS,
    USAGE_MODES,
    effective_config,
    extras_status,
    figures_status,
    guideline_context,
    listening_status,
    note_set_by_learner,
    podcast_sources,
    round_mixes,
    start_from_preset_mix,
    usage_status,
)
from .utilities import (
    canon_domain,
    check_other_round,
    check_paragraphs,
    check_round_mix,
    clip,
    deep_merge,
    die,
    id_num,
    iso,
    labels_needed,
    library_place,
    load_json,
    load_json_arg,
    mix_text,
    now_ts,
    parse_date,
    rounds_text,
    set_paragraphs,
    today_from,
    tools_profile,
    utc_offset,
)
from .work import current_ledger, job, store_kind

# ---------------------------------------------------------------- review, position, snooze, settings, theme


def cmd_review(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    rv = load_json_arg(args.review) or {}
    if not isinstance(rv, dict):
        die("the review must be a JSON object")
    prof, cfg = st["profile"], st["config"]
    # as `settings` does it: a change the engine cannot plan with is refused, not stored
    change_settings(st, rv.get("config_changes"), rv.get("profile_changes"))
    for d, r in (rv.get("domain_self_ratings") or {}).items():
        prof["domain_self_ratings"][canon_domain(st, d.upper())] = r
    for d, e in (rv.get("domain_emphasis") or {}).items():
        prof["domain_emphasis"][canon_domain(st, d.upper())] = e
    warnings = []
    iv = int(cfg["review_interval_days"])
    if not 30 <= iv <= 90:
        warnings.append("review_interval_days %d is outside the recommended 30–90" % iv)
    next_due = today + dt.timedelta(days=iv)
    entry = {
        "date": iso(today),
        "doc": rv.get("doc") or rv.get("report_file"),
        "period_start": st["review"]["period_start"],
        "sessions": len(st["sessions"]),
        "headline": clip(rv.get("headline") or (rv.get("analysis") or {}).get("headline"), 400),
        "summary": clip(rv.get("summary"), 400),
        "goals": rv.get("goals"),
        "change_plan": rv.get("change_plan"),
        "deep_analysis": bool(rv.get("deep_analysis")),
        "learner_feedback": rv.get("learner_feedback"),
        "config_changes": rv.get("config_changes"),
        "key_figures": rv.get("key_figures") or rv.get("stats"),
    }
    # recorded again by the job that recorded it, on the same day and with no round since: the same
    # review, corrected. Another job's (another device's, met on a reread) is never touched.
    entry["job"] = info.get("job")
    last = st["reviews"][-1] if st["reviews"] else {}
    again = (
        bool(entry["job"])
        and last.get("job") == entry["job"]
        and last.get("date") == entry["date"]
        and entry["doc"] in (None, last.get("doc"))
        and not st["sessions"]
    )
    if again:
        st["reviews"].pop()
        given = {k: v for k, v in entry.items() if v not in (None, "")}  # the rest stays
        if rv.get("deep_analysis") is None:
            del given["deep_analysis"]
        if entry["config_changes"]:  # both are in force
            given["config_changes"] = copy.deepcopy(last.get("config_changes") or {})
            deep_merge(given["config_changes"], entry["config_changes"])
        entry = {
            **last,
            **given,
            "period_start": last["period_start"],
            "sessions": last["sessions"],
        }
    if "drill_targets" in rv:
        drills = []
        for d in rv["drill_targets"] or []:
            if not d.get("code"):
                die("each drill target needs a 'code' such as bias:premature_closure")
            drills.append(
                {
                    "code": d["code"],
                    "description": d.get("description"),
                    "rate": max(0.0, min(1.0, float(0.33 if d.get("rate") is None else d["rate"]))),
                    "set": iso(today),
                    "until": d.get("until") or iso(next_due),
                }
            )
        st["drills"] = drills
        entry["drill_targets"] = drills
    checks = st["teaching_point_checks"]
    n = max([id_num(e.get("id")) for e in st["errata"] + st["pending_errata"]] + [0]) + 1
    new_errata = list(last.get("errata_found") or []) if again else []
    for c in rv.get("teaching_point_checks") or []:
        if not c.get("id") or c.get("status") not in (
            "current",
            "changed",
            "superseded",
            "uncertain",
        ):
            die("teaching_point_checks need 'id' and status current|changed|superseded|uncertain")
        checks[c["id"]] = {
            "checked": iso(today),
            "status": c["status"],
            "note": clip(c.get("note"), 300),
            "source": clip(c.get("source"), 200),
        }
        found = next(
            (
                x
                for x in st["pending_errata"]
                if x.get("id") in new_errata and x.get("point_id") == c["id"]
            ),
            None,
        )
        if found and c["status"] in ("current", "uncertain"):  # the correction taken back
            st["pending_errata"].remove(found)
            new_errata.remove(found["id"])
        if c["status"] in ("changed", "superseded"):
            e = {
                "id": "E%04d" % n,
                "corrects": c["id"].split(".")[0],
                "point_id": c["id"],
                "point": clip(c.get("point"), 300),
                "correction": clip(c.get("note"), 400),
                "source": clip(c.get("source"), 200),
                "found": iso(today),
                "found_at": "review",
            }
            if found:  # the review recorded again: the correction it made, not a second one
                found.update(e, id=found["id"])
                checks[c["id"]]["erratum"] = found["id"]
                continue
            n += 1
            st["pending_errata"].append(e)
            checks[c["id"]]["erratum"] = e["id"]
            new_errata.append(e["id"])
    entry["errata_found"] = new_errata
    pos = rv.get("positions") or {}
    gone = (last.get("positions") or {}).get("dropped") or [] if again else []
    if pos:
        held = {p.get("id"): p for p in st["positions"]}
        for pid in list(pos.get("keep") or []) + list(pos.get("drop") or []):
            if pid not in held and pid not in gone:
                die("no position note %s (notes: %s)" % (pid, ", ".join(held) or "none"))
        for pid in pos.get("keep") or []:
            if pid in gone:
                die("position note %s was dropped when this review was first recorded" % pid)
            held[pid]["confirmed"] = iso(today)
        st["positions"] = [
            p for p in st["positions"] if p.get("id") not in set(pos.get("drop") or [])
        ]
        entry["positions"] = {
            "kept": list(pos.get("keep") or []),
            "dropped": list(dict.fromkeys(gone + list(pos.get("drop") or []))),
        }
    lapsed = lapse_positions(st, today)
    if lapsed:
        entry.setdefault("positions", {})["lapsed"] = [p["id"] for p in lapsed]
    st["reviews"].append(entry)
    # close the period: its sessions become the previous period, those the cap moved there while it
    # ran included; a period without one (a review recorded twice) leaves the one before it there
    if st["sessions"]:
        start = parse_date(st["review"]["period_start"]) or today
        st["previous"] = [
            s for s in st["previous"] if (parse_date(s.get("date")) or dt.date.min) >= start
        ] + [to_previous(s) for s in st["sessions"]]
        st["sessions"] = []
    st["unreflected"] = None
    st["review"] = {
        "last": iso(today),
        "next_due": iso(next_due),
        "period_start": iso(today + dt.timedelta(days=1)),
    }

    take_network(work, info, st, today, "review")  # the review's fetches (#670)
    net = suggest_network(st, today, info, review=True)

    def report():
        return {
            "ok": True,
            "gen": st["gen"],
            "network": net,
            "reviews": len(st["reviews"]),
            "next_review_due": iso(next_due),
            "drills": st["drills"],
            "positions": entry.get("positions"),
            "pending_errata": [e["id"] for e in st["pending_errata"]],
            "warnings": warnings,
        }

    commit(work, info, report, st, today, ROUND, log=True, then=written, indent=1)


def cmd_position(args):
    """The learner's position notes (issue #75). Alone: the notes in force, writing nothing.
    `--drop ID`: the learner takes a note back (at any time). `--reopened ID`: the checker found
    that guidance on that point changed since the note was written and the examiner raised it
    once more; it is not raised again. The ledger and the page file go into the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    held = {p.get("id"): p for p in standing_positions(st, today)}

    def listed():
        return [
            dict(position_for_round(p), topic=p.get("topic"), lapses=iso(position_lapses(p)))
            for p in standing_positions(st, today)
        ]

    if not args.drop and not args.reopened:
        print(json.dumps({"ok": True, "positions": listed()}, indent=1, ensure_ascii=False))
        return
    for pid in [x for x in (args.drop, args.reopened) if x]:
        if pid not in held:
            die("no position note %s in force (notes: %s)" % (pid, ", ".join(held) or "none"))
    if args.reopened:
        if held[args.reopened].get("reopened"):
            die(
                "position note %s was raised once more already, on %s: it is not raised again"
                % (args.reopened, held[args.reopened]["reopened"])
            )
        held[args.reopened]["reopened"] = iso(today)
    if args.drop:
        st["positions"] = [p for p in st["positions"] if p.get("id") != args.drop]
    lapse_positions(st, today)
    # a round prepared ahead stays usable: it was written to respect the note, and the examiner
    # reads the notes from the ledger when grading
    commit(
        work,
        info,
        lambda: {
            "ok": True,
            "gen": st["gen"],
            "dropped": args.drop,
            "reopened": args.reopened,
            "positions": listed(),
        },
        st,
        today,
        NEUTRAL,
        indent=1,
    )


def cmd_snooze(args):
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    st["review"]["next_due"] = iso(today + dt.timedelta(days=args.days))
    # when the review is due does not change a round: the prepared one stays
    commit(
        work,
        info,
        lambda: {"ok": True, "gen": st["gen"], "next_review_due": st["review"]["next_due"]},
        st,
        today,
        NEUTRAL,
    )


def changed_keys(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def round_estimate(st):
    """What settings and init print about the round: the mix, its estimate and, once rounds
    are timed, what the estimate rests on (`basis`) and the hint."""
    mix, minutes, n = mix_estimate(st)
    first, other = round_mixes(st)
    out = {"mix": rounds_text(first, other), "estimated_minutes": minutes}
    if other:  # two rounds that take turns: the estimate is the next one's, and each has its own
        out["next_round"] = mix_text(mix)
        out["each"] = [
            {"mix": mix_text(m), "estimated_minutes": mix_estimate(st, m)[1]}
            for m in (first, other)
        ]
    if n:
        out["basis"] = based_on(n)
    hint = time_hint(st)
    if hint:
        out["time_hint"] = hint["text"]
    return out


def settings_in_effect(st, section):
    """The config or the profile of a ledger with listening and the podcast sources in the
    form they take effect in, for comparing two versions of the settings."""
    out = dict(st[section])
    if section == "config":
        out = effective_config(out)  # the usage preset's settings as they take effect
        out["listening"] = out["listening"] is not False
        for k in ("figures", "flashcards", "under_the_hood", "basis_questions"):
            out[k] = out.get(k) is not False
        out["evidence_ladder"] = bool(out["evidence_ladder"])
        out["claims_first"] = out.get("claims_first") is True
        out["claims_reread"] = out.get("claims_reread") is not False
        out["signed_only"] = out.get("signed_only") is True
        out["unsigned_cards"] = out.get("unsigned_cards") is True
    else:
        out["podcast_sources"] = podcast_sources(out["podcast_sources"], "profile.podcast_sources")
    return out


def check_setting_changes(changes):
    """Refuse a settings change the engine would not store as given: an on/off setting that is
    not true or false (null included), and a session length that is not a positive number of
    minutes (null leaves the length to the default, 20, as in a stored ledger), and a
    config.spacing that names a field it has not or a value that does not fit (spacing.py)."""
    if not isinstance(changes, dict):
        die("config changes must be a JSON object")
    for k in (
        "listening",
        "evidence_ladder",
        "claims_first",
        "claims_reread",
        "signed_only",
        "unsigned_cards",
        "figures",
        "flashcards",
        "under_the_hood",
        "basis_questions",
        "websites_reminder",
    ):
        if k in changes and not isinstance(changes[k], bool):
            die("config.%s must be true or false" % k)
    if "websites" in changes:  # only the site check's record, through `websites --result`
        die("config.websites is written by `websites --result` alone")
    inbox = changes.get("claims_inbox")
    if inbox is not None and not (isinstance(inbox, str) and CLAIMS_INBOX_RE.match(inbox)):
        die("config.claims_inbox must be the inbox page's slug or claude.ai link, or null")
    if "claims_bank" in changes:
        changes["claims_bank"] = bank_place_value(changes["claims_bank"])
    v = changes.get("claims_signing")
    if v not in (None, SIGNING_OWN) and not (isinstance(v, str) and CLAIMS_SIGNING_RE.match(v)):
        die(
            "config.claims_signing must be \"page\" (the learner's own page), a signing page's slug "
            "(a UUID) or null"
        )
    v = changes.get("signing_reminder_days")
    if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 365):
        die("config.signing_reminder_days must be whole days from 0 (never) to 365, or null")
    if "guideline_sweeps" in changes and changes["guideline_sweeps"] not in GUIDELINE_SWEEPS:
        die("config.guideline_sweeps must be one of %s" % ", ".join(GUIDELINE_SWEEPS))
    if "usage" in changes and changes["usage"] not in USAGE_MODES:
        die("config.usage must be one of %s" % ", ".join(USAGE_MODES))
    if "spacing_preset" in changes and changes["spacing_preset"] not in tuple(SPACING_PRESETS):
        die("config.spacing_preset must be one of %s" % ", ".join(SPACING_PRESETS))
    v = changes.get("intervals_days")
    if v is not None and (
        not isinstance(v, list)
        or not v
        or any(isinstance(x, bool) or not isinstance(x, int) or x < 1 for x in v)
    ):
        die(
            "config.intervals_days must be a list of whole days of at least 1 (null: the spacing"
            " preset's ladder)"
        )
    mine = changes.get("set_by_learner", [])
    if not isinstance(mine, list) or any(k not in PRESET_KEYS for k in mine):
        die("config.set_by_learner must be a list of settings among %s" % ", ".join(PRESET_KEYS))
    v = changes.get("cards_per_round")
    lo, hi = CARDS_PER_ROUND_LIMITS
    if "cards_per_round" in changes and (
        isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi
    ):
        die(
            "config.cards_per_round must be a whole number from %d to %d (no cards: flashcards false)"
            % (lo, hi)
        )
    v = changes.get("session_minutes")
    if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
        die("config.session_minutes must be a positive number of minutes")
    v = changes.get("review_interval_days")
    if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 365):
        die("config.review_interval_days must be a whole number of days from 1 to 365")
    if changes.get("spacing") is not None:
        problems = spacing_problems(changes["spacing"])
        if problems:
            die("; ".join(problems))


def change_settings(st, cfg_changes, prof_changes):
    """Lay changes of the settings and the profile over ledger `st` (`settings`, and a progress
    review's `config_changes` and `profile_changes`): each checked, a mix or an extra marked as the
    learner's own (set_by_learner), and the settings the page can change too dated now."""
    cfg_changes = {} if cfg_changes is None else cfg_changes
    prof_changes = {} if prof_changes is None else prof_changes
    if not isinstance(prof_changes, dict):
        die("profile changes must be a JSON object")
    was = copy.deepcopy(st["profile"])
    check_setting_changes(cfg_changes)
    start_from_preset_mix(st["config"], cfg_changes)
    deep_merge(st["config"], cfg_changes)
    bank_chosen(st, cfg_changes)
    note_set_by_learner(st["config"], cfg_changes)
    if "usage" in cfg_changes and "usage_set_at" not in cfg_changes:
        st["config"]["usage_set_at"] = (
            now_ts()
        )  # a later page setting of the usage is judged against it
    if (
        any(k in EXTRAS or k == "cards_per_round" for k in cfg_changes)
        and "extras_set_at" not in cfg_changes
    ):
        st["config"]["extras_set_at"] = now_ts()  # and one of the extras against this
    if "spacing_preset" in cfg_changes and "spacing_preset_set_at" not in cfg_changes:
        st["config"]["spacing_preset_set_at"] = now_ts()  # and the spacing preset against this
    if "utc_offset" in prof_changes:
        utc_offset(prof_changes["utc_offset"])
    if "library" in prof_changes:
        prof_changes["library"] = library_place(prof_changes["library"])
    if "tools" in prof_changes:  # a whole value: it replaces the one before (#439)
        st["profile"]["tools"] = tools_profile(prof_changes.pop("tools"))
    deep_merge(st["profile"], prof_changes)
    fill_defaults(st)  # a null given reads as it does in a stored ledger
    if prof_changes:  # an odd value stored before stops only a change of the profile
        set_paragraphs(st["profile"], was, prof_changes)
        check_paragraphs(st["profile"])
    if "podcast_sources" in prof_changes:
        st["profile"]["podcast_sources"] = podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        )
    if any(k in cfg_changes for k in MIX_KEYS + (OTHER_ROUND,)):
        check_round_mix(st["config"])
        check_other_round(st["config"])
        if "round_set_at" not in cfg_changes:
            st["config"]["round_set_at"] = (
                now_ts()
            )  # a new value: any earlier page setting is now superseded


def _session_documents(info):
    """The session documents in the store copy, as many as were read."""
    out = []
    for top in ("data", ""):
        folder = os.path.join(info.get("store") or "", top, "sessions")
        for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            doc = load_json(os.path.join(folder, n)) if n.endswith(".json") else None
            if isinstance(doc, dict) and doc.get("id"):
                out.append(doc)
    return out


def _change_signing(work, info, st, was, changes, since, today):
    """`settings`, signing on the learner's own page (#842): `since`, the page has been set up for it
    (or SIGNING_REFUSED: it would not be); `claims_signing` turned on or off, so that the view opens or
    shuts with this very publish. What the command prints as `signing`, or None."""
    page = store_kind(info) == "page"
    named = (changes or {}).get("claims_signing") == SIGNING_OWN
    if (since or named) and not page:
        die(
            "signing needs the learner's Clinical CME page: their record is kept in a folder, which has "
            "no page to sign on. Say so in one line"
        )
    if since and not own_signing(st):
        die(
            '--signing goes with config.claims_signing "page" and a claims bank of the learner\'s own'
        )
    if since == SIGNING_ENTRIES:
        signing_blocked(st, True)
        return {"on": False, "say": SIGNING_ENTRIES_SAY}
    if since == SIGNING_REFUSED:
        say = signing_not_yet(st, today)
        return dict({"on": False}, **({"say": say} if say else {}))
    if since or named:
        signing_blocked(st, False)
    changed = was.get("claims_signing") != st["config"].get("claims_signing")
    if not since and not (
        changed and SIGNING_OWN in (was.get("claims_signing"), st["config"].get("claims_signing"))
    ):
        return None
    on = set_signing(work, st, signing_time(since) if since else None)
    return dict({"on": on}, **({"setup": SIGNING_SETUP} if own_signing(st) and not on else {}))


def cmd_settings(args):
    """Change settings: the changed ledger goes into the publish set, with the page file and the
    page if it is out of date, so a settings change is one command. A change that can alter
    what a round contains also empties the prepared round; one that cannot (CONTENT_NEUTRAL_*)
    keeps it. `prepared` in the output says which, and why."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    was = copy.deepcopy({k: st.get(k) for k in ("config", "profile", "blueprint")})
    cfg_changes = load_json_arg(args.config) if args.config else {}
    prof_changes = load_json_arg(args.profile) if args.profile else {}
    change_settings(st, cfg_changes, prof_changes)
    if "claims_bank" in (cfg_changes or {}):
        bank_place_asked(work, was["config"].get("claims_bank"), st["config"]["claims_bank"])
    if "review_interval_days" in (cfg_changes or {}):
        anchor = (
            parse_date(st["review"]["last"]) or parse_date(st["review"]["period_start"]) or today
        )
        st["review"]["next_due"] = iso(
            anchor + dt.timedelta(days=int(st["config"]["review_interval_days"]))
        )
    if args.blueprint:
        st["blueprint"] = read_blueprint(args.blueprint)
        migrate_domains(st)
    if args.republish_page:  # read by the publish step (round_text.page_upgrade)
        info["republish_page"] = True
    if args.link:
        set_page_link(st, args.link)
    if args.deck_url and not args.deck_home:
        die("--deck-url goes with --deck-home own")
    deck = set_deck_home(st, args.deck_home, args.deck_url, today) if args.deck_home else None
    if deck and deck["home"] == "page" and deck["was"] == "own":
        deck["cards_to_sign"] = seed_cards_to_sign(st, _session_documents(info), today)
    signs = _change_signing(work, info, st, was["config"], cfg_changes, args.signing, today)
    # what changed decides whether the round prepared ahead still stands: the values, not the
    # keys that were sent (setting a value it already has changes nothing). Listening and the
    # podcast sources are compared as they take effect: a ledger without them has listening on
    # and no sources, so saying so again changes nothing.
    affects = [
        k
        for k in changed_keys(settings_in_effect(was, "config"), settings_in_effect(st, "config"))
        if k not in CONTENT_NEUTRAL_CONFIG
    ]
    mix_named = any(k in affects for k in MIX_KEYS + (OTHER_ROUND,))
    # of two rounds that take turns, a change to the one that is not next leaves the next as it was
    mix_kept = plan_counts(dict(st, config=was["config"])) == plan_counts(st)
    if mix_kept:
        affects = [k for k in affects if k not in MIX_KEYS + (OTHER_ROUND, "case_every")]
    affects += [
        "profile." + k
        for k in changed_keys(settings_in_effect(was, "profile"), settings_in_effect(st, "profile"))
        if k not in CONTENT_NEUTRAL_PROFILE
    ]
    if args.blueprint and st["blueprint"] != was["blueprint"]:
        affects.append("blueprint")

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "config": st["config"],
            "review": st["review"],
            **guideline_context(st),
            "listening": listening_status(st),
            "figures": figures_status(st),
            "extras": extras_status(st),
            "usage": usage_status(st),
            "spacing": spacing_status(st),
        }
        out["round"] = round_estimate(st)  # what to confirm a new mix with
        if any(k in (prof_changes or {}) for k in ("journey", "aim", "journey_label", "aim_tags")):
            out["profile"] = {
                k: st["profile"][k] for k in ("journey", "journey_label", "aim", "aim_tags")
            }
        if labels_needed(st):
            out["labels_needed"] = labels_needed(st)
        if deck:
            out["deck"] = deck
        if bank_status(st):
            out["claims_bank"] = bank_status(st)
        if signs:
            out["signing"] = signs
        out["prepared"] = (
            {
                "kept": False,
                "changed": affects,
                "why": "set aside: %s can change what a round contains, so the next round is "
                "planned and written at its start" % ", ".join(affects),
            }
            if affects
            else {
                "kept": True,
                "why": "kept: the next round's mix is as it was"
                if mix_kept and mix_named
                else "kept: nothing that changes what a round contains was changed",
            }
        )
        return out

    commit(work, info, report, st, today, ROUND if affects else NEUTRAL)


def cmd_theme(args):
    """The learner changes the theme of the block: `--set DOMAIN` (an id, a name or part of one)
    or `--another` (the next proposal). With neither, prints the block, the proposal and the
    domains to choose from, and writes nothing. Like `settings`, the changed ledger goes into
    the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    if not args.set and not args.another:
        p = propose_theme(st) or {"ranking": []}
        bp = st["blueprint"]
        order = p["ranking"] + [d for d in bp if d not in p["ranking"]]
        print(
            json.dumps(
                {
                    "ok": True,
                    "changed": False,
                    "block": status_block(st),
                    "next_block": block_end(st),
                    "choices": [
                        {
                            "id": d,
                            "name": domain_name(st, d),
                            "topics": len((bp[d] or {}).get("topics") or {}),
                        }
                        for d in order
                    ],
                },
                ensure_ascii=False,
            )
        )
        return
    if args.set and args.another:
        die("theme takes --set DOMAIN or --another, not both")
    res = change_theme(st, theme=args.set, another=args.another)
    block = status_block(st)
    out = {
        "ok": True,
        "changed": res["changed"],
        "block": block,
        "was": res["was"],
        "say": ("New block: %s. Round 1 of %d." % (res["reason"], block["length"]))
        if res["changed"]
        else "%s is already the theme. %s." % (block["name"], block["line"]),
    }
    if not res["changed"]:
        print(json.dumps(out, ensure_ascii=False))
        return
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, ROUND)
