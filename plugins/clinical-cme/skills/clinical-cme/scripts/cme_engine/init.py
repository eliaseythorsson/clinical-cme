# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Init, blueprint export and validate."""

import copy
import datetime as dt
import json
import os
import re

from .bank_own import bank_place_asked
from .bank_place import bank_status, own_bank
from .bank_start import bank_at_setup, bank_told, signing_start
from .blueprint import bp_live_topics, migrate_domains, read_blueprint
from .cards import set_signing, signing_lacks, signing_time
from .claims_signing import signing_not_yet
from .clock import usage_problems
from .constants import (
    DEFAULT_CONFIG,
    EXTRAS,
    NEW_LEARNER_ROUNDS,
    PARAGRAPHS,
    SKILL_REPO,
    SKILL_VERSION,
)
from .layout import BLUEPRINT_PATH, PAGE_LINK, PAGE_PATH, STATE_PATH
from .ledger import (
    blank,
    check_schema,
    make_current,
    new_state,
    newer_engine,
    newer_version,
    shape_problems,
    upgrades_needed,
)
from .misconceptions import page_blueprint
from .page import set_page_link
from .round_text import publish_page_files
from .settings import check_setting_changes, round_estimate
from .signatures import own_signing
from .spacing import spacing_status
from .store import ROUND, commit, written
from .themed_blocks import waits_problems
from .usage import (
    MIX_KEYS,
    OTHER_ROUND,
    extras_status,
    note_set_by_learner,
    podcast_sources,
    usage_status,
)
from .utilities import (
    WORK_FILE,
    check_other_round,
    check_paragraphs,
    check_round_mix,
    deep_merge,
    die,
    given_today,
    iso,
    labels_needed,
    learner_today,
    load_json,
    load_json_arg,
    now_ts,
    parse_date,
    save_json,
    today_from,
    tools_profile,
    utc_offset,
)
from .work import (
    PUBLISH_DIR,
    PUBLISH_FILE,
    current_ledger,
    in_work,
    job,
    publish_json,
    publish_set,
    refuse_newer,
    store_file,
    store_kind,
    store_signs,
    work_info,
)

# ---------------------------------------------------------------- init, blueprint export, validate


def cmd_init(args):
    """Setup: the first ledger of a new learner, written into the publish set of the work folder
    with its page file, no prepared round and the page. The work folder needs no store yet; if
    one was read into it with `open` and already holds a ledger, --start-over is needed. The
    date: --today, else the learner's date at the UTC offset given in the profile, else UTC
    (never the date of an earlier job in the folder)."""
    work = args.work
    if args.signing:
        signing_time(args.signing)
    if args.page_first:
        return _page_first(args)
    profile = load_json_arg(args.profile) or {}
    if isinstance(profile, dict) and "utc_offset" in profile:
        utc_offset(profile["utc_offset"])
    today = (
        given_today(args)
        or learner_today(profile if isinstance(profile, dict) else {})
        or dt.date.today()
    )
    os.makedirs(work, exist_ok=True)
    info, old = work_info(work), {}
    if not args.start_over:
        refuse_unread_store(work, info)
    if info.get("state") and os.path.isfile(info["state"]) and not args.start_over:
        die(
            "the store read into this work folder already holds a ledger: change it with `settings`, "
            "or pass --start-over if the learner asked to start again from nothing"
        )
    if info.get("state") and os.path.isfile(info["state"]):
        old = current_ledger(work, info)[0]
        refuse_newer(old)  # never a way around the refusal
    st = new_state(today)
    if args.link or old.get(PAGE_LINK):  # started over in the same page
        set_page_link(st, args.link or old[PAGE_LINK])
    deep_merge(st["profile"], profile)
    st["profile"]["tools"] = tools_profile(st["profile"]["tools"])
    cfg_changes = load_json_arg(args.config) or {}
    check_setting_changes(cfg_changes)
    bank_place_asked(work, None, cfg_changes.get("claims_bank"))
    if not any(k in cfg_changes for k in MIX_KEYS):  # no mix named: the rounds of a new learner
        st["config"].update(copy.deepcopy(NEW_LEARNER_ROUNDS))
    if OTHER_ROUND in cfg_changes:  # the learner's own is whole, never laid over the default
        st["config"].pop(OTHER_ROUND, None)
    deep_merge(st["config"], cfg_changes)
    bank_at_setup(st, cfg_changes)
    note_set_by_learner(
        st["config"], cfg_changes
    )  # what setup was told counts as the learner's own
    if "usage" in cfg_changes:
        st["config"]["usage_set_at"] = st["config"]["usage_set_at"] or now_ts()
    if any(k in EXTRAS or k == "cards_per_round" for k in cfg_changes):
        st["config"]["extras_set_at"] = st["config"]["extras_set_at"] or now_ts()
    if "spacing_preset" in cfg_changes:
        st["config"]["spacing_preset_set_at"] = st["config"]["spacing_preset_set_at"] or now_ts()
    if blank(
        st["config"].get("guideline_region")
    ):  # a skipped answer: today's default, never an older one
        st["config"]["guideline_region"] = DEFAULT_CONFIG["guideline_region"]
    make_current(st)  # a null reads as always
    check_paragraphs(st["profile"])
    for key, _, _ in PARAGRAPHS:
        if st["profile"][key].strip() and not st["profile"][key + "_set_at"]:
            st["profile"][key + "_set_at"] = now_ts()
    if st["profile"]["podcast_sources"] is not None:
        st["profile"]["podcast_sources"] = podcast_sources(
            st["profile"]["podcast_sources"], "profile.podcast_sources"
        )
    st["profile"]["onboarded_at"] = iso(today)
    check_round_mix(st["config"])
    check_other_round(st["config"])
    st["config"]["round_set_at"] = st["config"]["round_set_at"] or now_ts()
    st["blueprint"] = read_blueprint(args.blueprint)
    migrate_domains(st)
    iv = int(st["config"]["review_interval_days"])
    st["review"] = {
        "last": None,
        "next_due": iso(today + dt.timedelta(days=iv)),
        "period_start": iso(today),
    }
    st["gen"] = 0  # no write yet: the commit step counts this first one as generation 1
    if not info:
        info = {"store": None, "state": None, "version": None, "prefs": None}
    info.update({"session_id": st["next_id"], "started": iso(today)})
    if (
        args.start_over
    ):  # nothing of the old ledger is carried on: not its page file, not this job's files
        info["state"], info["start_over"] = None, True
        for rel in (STATE_PATH, PAGE_PATH):
            if in_work(work, os.path.join(PUBLISH_DIR, rel)):
                os.remove(os.path.join(work, PUBLISH_DIR, rel))
    save_json(info, os.path.join(work, WORK_FILE))

    # a page: made before the questions, or named by its link
    kind = "page" if store_kind(info) == "page" or args.link or old.get(PAGE_LINK) else "folder"
    signing_start(st, kind)
    bank_told(st)
    signs = None
    if own_signing(st) and kind == "page":  # the view opens before there is a card (#842)
        signs = {"on": set_signing(work, st, args.signing)}
        if signing_lacks(st):
            signs["say"] = signing_not_yet(st, today)
    elif own_bank(st) and kind != "page":
        signs = {"on": False, "folder": True}

    def report():
        out = {
            "ok": True,
            "gen": st["gen"],
            "domains": list(st["blueprint"]),
            "topics": len(bp_live_topics(st)),
        }
        out["round"] = round_estimate(st)
        out["usage"] = usage_status(st)
        out["extras"] = extras_status(st)
        out["spacing"] = spacing_status(st)
        if bank_status(st):
            out["claims_bank"] = bank_status(st)
        if signs:
            out["signing"] = signs
        if labels_needed(st):
            out["labels_needed"] = labels_needed(st)
        return out

    def then(out, path):
        if not store_file(work, info, "index.html"):  # no page yet: it goes with the first ledger
            publish_page_files(work)
        out = written(out, path)
        out["work"] = os.path.abspath(work)
        if not args.start_over:
            out["before_publish"] = BEFORE_PUBLISH
        return out

    # the first write of the ledger: generation 1, no prepared round
    commit(work, info, report, st, today, ROUND, fresh_page=bool(args.start_over), then=then)


def refuse_unread_store(work, info):
    """Setup never lays a fresh ledger over a learner's own: when the store copy (the job's, or
    `<work>/store`) holds anything a round or a finished setup left, but no job read a ledger there, the
    ledger was not read, or not found. A page made before the questions has none of it."""
    if info.get("state") and os.path.isfile(info["state"]):
        return
    signs = [
        s
        for folder in dict.fromkeys([info.get("store"), os.path.join(work, "store")])
        for s in store_signs(folder)
    ]
    if signs:
        die(
            "this store was set up before: its copy holds %s, but no ledger was opened. Nothing was "
            "written. Read data/state.json again and run `open`; if it cannot be read, store.md "
            "section 6. Only when the learner asks to start again from nothing: --start-over"
            % ", ".join(sorted(signs)[:3])
        )


BEFORE_PUBLISH = (
    "into an artifact that exists already: only when its file list shows neither data/state.json nor "
    "data/page.json; else the learner is set up, and the ledger must be read (store.md section 6)"
)


def _page_first(args):
    """`init --page-first`: the page before the questions of setup, so that one stopped half-way
    leaves a page that says how to go on (ADR 0042): the page's files and the blueprint to browse, no
    ledger and no page file. The `init` that follows in the same work folder puts the ledger beside
    them, for the same artifact."""
    work = args.work
    info = work_info(work)
    if info.get("state") and os.path.isfile(info["state"]):
        die(
            "the store read into this work folder already holds a ledger: there is nothing to set up"
        )
    refuse_unread_store(work, info)
    os.makedirs(work, exist_ok=True)
    info = dict(info or {"store": None, "state": None, "version": None, "prefs": None}, kind="page")
    save_json(info, os.path.join(work, WORK_FILE))
    publish_page_files(work)
    publish_json(
        work, BLUEPRINT_PATH, page_blueprint({"blueprint": read_blueprint(args.blueprint)})
    )
    print(
        json.dumps(
            {
                "ok": True,
                "page_first": True,
                "before_publish": BEFORE_PUBLISH,
                "work": os.path.abspath(work),
                "files": publish_set(work, info),
                "publish": os.path.abspath(os.path.join(work, PUBLISH_FILE)),
            }
        )
    )


BLUEPRINT_REPO = SKILL_REPO


def blueprint_slug(text):
    """'Paediatrics / neonatology' -> 'paediatrics-neonatology': a file name for a shared blueprint."""
    out = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return out[:60].strip("-") or "specialty"


def cmd_blueprint_export(args):
    """A blueprint drafted at setup, as files the learner can send back to the repo (issue #56;
    blueprints/README.md): the blueprint as the ledger holds it, and a note of what it is for. Nothing
    of the learner goes into either (no paragraphs, history, scores or name); the ledger is not
    written."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    prof, bp = st["profile"], st["blueprint"]
    if not bp:
        die("the ledger holds no blueprint to export")
    specialty = " / ".join(
        x
        for x in (prof.get("specialty"), prof.get("subspecialty"))
        if isinstance(x, str) and x.strip()
    )
    slug = blueprint_slug(specialty)
    os.makedirs(args.out, exist_ok=True)
    jpath, mpath = os.path.join(args.out, slug + ".json"), os.path.join(args.out, slug + ".md")
    save_json(bp, jpath)
    topics = {d: [t for t in (info_ or {}).get("topics") or {}] for d, info_ in bp.items()}
    subs = sum(
        len(g or {})
        for info_ in bp.values()
        for g in ((info_ or {}).get("subtopics") or {}).values()
    )
    lines = [
        "# Blueprint: %s" % (specialty or "specialty"),
        "",
        'Drafted at setup on %s with the clinical-cme skill %s, for the guideline region "%s".'
        % (iso(today), SKILL_VERSION, st["config"]["guideline_region"]),
        "Practice setting: %s." % (", ".join(prof.get("practice_setting") or []) or "not given"),
        "",
        "To contribute it: open an issue or a pull request at %s that adds `%s` to `blueprints/` "
        "(blueprints/README.md says how it is checked). Licence of contributed blueprints: CC BY-NC 4.0."
        % (BLUEPRINT_REPO, slug + ".json"),
        "",
        "| Area | Name | Weight | Topics |",
        "|---|---|---|---|",
    ]
    for d, info_ in bp.items():
        lines.append(
            "| %s | %s | %s | %d |"
            % (d, (info_ or {}).get("name") or d, (info_ or {}).get("weight", ""), len(topics[d]))
        )
    lines += [
        "",
        "%d areas, %d topics, %d sub-topics." % (len(bp), sum(map(len, topics.values())), subs),
        "",
    ]
    with open(mpath, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(
        json.dumps(
            {
                "ok": True,
                "specialty": specialty,
                "files": [jpath, mpath],
                "areas": len(bp),
                "topics": sum(map(len, topics.values())),
                "subtopics": subs,
                "send_to": BLUEPRINT_REPO + "/issues/new",
            },
            ensure_ascii=False,
        )
    )


def cmd_validate(args):
    """Check a ledger against its declared shape (LEDGER_SHAPE, the settings and the profile, as
    the load step leaves it) and its own references. `upgrades` names the upgrade steps the stored
    ledger still needs (they run on every read; the next write stores them)."""
    if args.work:
        work, info = job(args)
        path = current_ledger(work, info)[1]
    elif args.state:
        path = args.state
    else:
        die("validate needs --work WORK_FOLDER (or a ledger file)")
    raw = load_json(path)
    check_schema(raw)
    upgrades = [] if newer_engine(raw) else upgrades_needed(raw)
    newer = newer_version(raw)
    st = make_current(raw)
    problems = shape_problems(st)
    seen = set()
    for s in st["sessions"] + st["previous"]:
        if not isinstance(s, dict):
            problems.append("a session that is not an object")
            continue
        if s.get("id") in seen:
            problems.append("duplicate session id %s" % s.get("id"))
        if "usage" in s:  # optional (#669): a ledger without it is as valid as ever
            problems += usage_problems(s["usage"], "session %s usage" % s.get("id"))
        problems += waits_problems(s.get("timing"), "session %s timing" % s.get("id"))  # #922
        seen.add(s.get("id"))
    if st["next_id"] in seen:
        problems.append("next_id %s already used" % st["next_id"])
    if st["unreflected"] and st["unreflected"] not in seen:
        problems.append(
            "unreflected names session %s, which is not in the ledger" % st["unreflected"]
        )
    for tid, t in st["topics"].items():
        if not isinstance(t, dict):
            problems.append("topic %s is not an object" % tid)
        elif t.get("due") and not parse_date(t["due"]):
            problems.append("topic %s has a bad due date" % tid)
    gap_ids = set()
    for g in st["gaps"]:
        if not isinstance(g, dict):
            problems.append("a gap that is not an object")
            continue
        if g.get("topic") not in st["topics"]:
            problems.append("gap for unknown topic %s" % g.get("topic"))
        if g.get("id") and g["id"] in gap_ids:
            problems.append("duplicate gap id %s" % g["id"])
        gap_ids.add(g.get("id"))
    if isinstance(st["block"], dict) and st["block"].get("theme") not in st["blueprint"]:
        problems.append(
            "the block's theme %s is not an area of the blueprint" % st["block"].get("theme")
        )
    size = os.path.getsize(path)
    out = {
        "ok": not problems,
        "bytes": size,
        "sessions": len(st["sessions"]),
        "previous": len(st["previous"]),
        "topics": len(st["topics"]),
        "upgrades": upgrades,
        "problems": problems,
    }
    if newer:
        out["newer_version"] = newer
    print(json.dumps(out))
    return 0 if not problems else 1
