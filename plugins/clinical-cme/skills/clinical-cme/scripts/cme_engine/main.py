# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The command line: the parser, main, the round's turns, and open and publish, which run a
job's steps again through main."""

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import sys

from . import (
    advice,
    asides,
    backfill,
    bank_merge,
    bank_move,
    bank_own,
    bank_place,
    bank_start,
    blueprint,
    card_readings,
    cards,
    claims,
    claims_bundle,
    claims_checks,
    claims_cues,
    claims_disputes,
    claims_format,
    claims_index,
    claims_limits,
    claims_links,
    claims_offer,
    claims_search,
    claims_signing,
    claims_used,
    claims_wanted,
    clock,
    concept,
    constants,
    demands,
    draft,
    evidence,
    feedback_text,
    forms,
    guidelines,
    hidden_retests,
    init,
    keys,
    layout,
    ledger,
    library_format,
    lint,
    listen,
    logs,
    mending,
    misconceptions,
    network,
    old_gaps,
    page,
    plan,
    podcasts,
    prepared,
    readings,
    record,
    round_commands,
    round_items,
    round_text,
    rubric,
    rulings,
    scheduling,
    send_back,
    settings,
    signatures,
    spacing,
    start,
    stats,
    store,
    subjects,
    tables,
    testing,
    themed_blocks,
    usage,
    utilities,
    websites,
    work,
)
from .backfill import cmd_backfill, cmd_finish_backfill
from .bank_move import cmd_bank
from .cards import cmd_request_card, cmd_tag_checks
from .claims import cmd_claims
from .claims_search import cmd_claims_search, own_repositories
from .claims_signing import claims_signing_status
from .claims_wanted import cmd_claims_wanted
from .clock import SENT_PARTS, cmd_sent, cmd_usage_note, read_times
from .demands import cmd_keys
from .draft import DRAFT_PARTS, cmd_draft
from .evidence import cmd_evidence_confirm, cmd_evidence_match, cmd_topic_cards
from .guidelines import round_tag_results
from .init import cmd_blueprint_export, cmd_init, cmd_validate
from .layout import DECK_HOMES, STATE_PATH, deck_home
from .listen import cmd_listen_match
from .logs import cmd_addendum, cmd_import, cmd_rebuild_page, cmd_review_doc, cmd_review_files
from .network import cmd_network
from .old_gaps import cmd_misconceptions
from .plan import PLAN_OPTIONS
from .prepared import cmd_finish_prepare, cmd_prepare, cmd_present
from .record import cmd_override
from .round_commands import cmd_answer, cmd_close, cmd_save
from .settings import cmd_position, cmd_review, cmd_settings, cmd_snooze, cmd_theme
from .start import cmd_start, status_dict
from .stats import cmd_stats
from .store import (
    _RUN,
    files_back,
    open_work,
    rebase_line,
    renumber_round,
    write_folder,
)
from .testing import cmd_testing_note, cmd_verify
from .utilities import (
    WORK_FILE,
    CmeError,
    die,
    given_offset,
    given_today,
    load_json,
    load_json_arg,
    parse_date,
    save_json,
    split_asked,
)
from .websites import cmd_websites
from .work import (
    ANSWER_PARTS,
    KEPT_DIR,
    NEXT_DIR,
    PLAN_FILE,
    PUBLISH_FILE,
    STEPS_DIR,
    current_ledger,
    job,
    publish_set,
    store_kind,
    store_signs,
    work_info,
)

# ---------------------------------------------------------------- open and publish, which run steps again (issue #57)


def cmd_open(args):
    """Set up the work folder for one job from the local copy of the learner's store. Prints
    neutral status and counts only (never topics)."""
    if args.reread:  # a publish was refused: the job, applied again on the fresh read
        info, st, extra = rebase_job(
            args.work,
            args.store,
            args.version,
            load_json_arg(args.prefs),
            given_today(args),
            given_offset(args),
        )
    else:
        info, st, extra = open_work(
            args.work,
            args.store,
            args.version,
            load_json_arg(args.prefs),
            given_today(args),
            offset=given_offset(args),
        )
    status = status_dict(st, info["state"], parse_date(info["started"]))
    status.update(extra)
    signing = claims_signing_status(st)
    if signing:  # the owner's signing page: "process my comments" (issue #436)
        status["claims_signing"] = signing
    own = own_repositories(args.work)
    if own:  # attached at the start of any job, not when the first of them is missing
        status["repositories"] = own
    if store_kind(info) == "page":  # which file holds the steps for the cards: deck.md, deck_own.md
        status["deck_home"] = deck_home(st)
    if args.reread:
        status["files"] = publish_set(args.work, info)
        status["publish"] = os.path.abspath(os.path.join(args.work, PUBLISH_FILE))
    print(json.dumps(status, ensure_ascii=False))


def run_step(step):
    """Run one noted step again, in this process; returns (exit status, what it printed, parsed)."""
    buf = io.StringIO()
    saved, cwd = dict(_RUN), os.getcwd()
    try:
        if step.get("cwd") and os.path.isdir(step["cwd"]):
            os.chdir(step["cwd"])
        _RUN["replaying"], _RUN["step"] = True, step
        with contextlib.redirect_stdout(buf):
            try:
                code = main(list(step["argv"]))
            except SystemExit as e:  # argparse
                code = e.code if isinstance(e.code, int) else 2
    finally:
        os.chdir(cwd)
        _RUN.clear()
        _RUN.update(saved)
    text = buf.getvalue()
    try:
        out = json.loads(text)
    except ValueError:
        out = {"ok": code == 0, "printed": text.strip()[-400:]}
    return code, out


def rebase_job(work, store, version, prefs=None, today=None, offset=None):
    """The job of the work folder, applied again on a fresh read of the store (`store`), after a
    publish was refused because another device saved first. The work folder is opened again on
    it (open_work with `reread`: the publish set goes, the job's own files stay). Which of the
    job's steps the store holds already is read off the fresh ledger: every step up to the last
    whose token it lists (a publish carries all the steps before it). The log documents as that
    publish carried them go to <work>/kept/ (the page's rebase reads only the top-level files
    again); the steps after it are run again in order. This job's round: in the store already →
    not recorded twice; its id taken by a round another device recorded from the same ledger →
    both are kept, this one renumbered to the next id and applied after it. A round prepared
    ahead for the ledger as it was is dropped (the next round is written then). Returns (work.json,
    the ledger, what to print: `rebased` with `say`)."""
    old = work_info(work)
    if not old:
        die("--reread continues a job after a refused publish, and no job is open in %s" % work)
    steps = [s for s in old.get("steps") or [] if isinstance(s, dict) and s.get("argv")]
    base, saved = old.get("read"), old.get("saved") or {}
    info, st, extra = open_work(
        work,
        store,
        version,
        prefs,
        today,
        reread=True,
        offset=offset if offset is not None else old.get("offset"),
    )
    result = {"steps": [], "say": None}
    extra["rebased"] = result
    tokens = set(st.get("applied_steps") or [])
    landed = max([k for k, s in enumerate(steps) if s.get("token") in tokens], default=-1)
    # the job's own log documents as the store holds them: as the job first read them, then as the
    # last publish that landed carried them; never a copy a write that stopped half-way left
    kept = os.path.join(work, KEPT_DIR)
    if os.path.isdir(kept):
        shutil.rmtree(kept)
    for snap in [os.path.join(work, STEPS_DIR, "0")] + (
        [os.path.join(work, STEPS_DIR, str(steps[landed]["n"]))] if landed >= 0 else []
    ):
        for folder, _, names in os.walk(snap):
            for n in names:
                src = os.path.join(folder, n)
                dst = os.path.join(kept, os.path.relpath(src, snap))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
    pending = steps[landed + 1 :]
    if extra.get("newer_version") or not pending:
        if not extra.get("newer_version"):
            if saved:  # all of the job is in the store: its round is as it was
                info["saved"] = dict(saved, gen=None)
            if old.get("closed"):
                info["closed"] = old["closed"]
            keep_round(work, info, old, st)
        for s in steps:
            result["steps"].append({"cmd": s.get("cmd"), "applied": "already in the store"})
        return info, st, extra
    skip, renumbered = set(), None
    sid = saved.get("session")
    log = st["previous"] + st["sessions"]  # another device may have done the review since
    entry = next((s for s in log if s.get("id") == sid), None) if sid else None
    in_store = {s.get("cmd") for s in steps[: landed + 1] if not s.get("aside")}
    if entry is not None and "save" in in_store:
        skip.add("save")  # this job's round is in the store: never recorded twice
        info["saved"] = dict(saved, gen=None)
        if "close" in in_store:
            skip.add("close")
            info["closed"] = sid
    elif entry is not None and (base or {}).get("next_id") == sid:
        new = st.get("next_id")
        # its files are in the work folder, or set aside when the job's next round began
        for folder in [work] + sorted({s["aside"] for s in pending if s.get("aside")}):
            renumber_round(folder, sid, new)
        info["session_id"] = new
        renumbered = {"from": sid, "to": new}
    save_json(info, os.path.join(work, WORK_FILE))
    replayed = []
    for k, step in enumerate(steps):
        cmd = step.get("cmd")
        if k <= landed:
            result["steps"].append({"cmd": cmd, "applied": "already in the store"})
            continue
        put_back = (
            files_back(work, step["aside"])
            if step.get("aside") and os.path.isdir(step["aside"])
            else None
        )
        try:
            code, out = run_step(step)
        finally:
            if put_back:
                put_back()
        if code != 0 or out.get("ok") is False:
            why = out.get("error") or out.get("printed") or "exit status %s" % code
            if (
                cmd == "finish-prepare"
            ):  # planned on the ledger as it was: the next round is written then
                dropped = {
                    "cmd": cmd,
                    "applied": "dropped: the round prepared ahead was planned on the ledger as it was",
                }
                plan_path = os.path.join(work, NEXT_DIR, PLAN_FILE)
                asked = (
                    (load_json(plan_path).get("tag_checks") or {})
                    if os.path.isfile(plan_path)
                    else {}
                )
                checked = [
                    f
                    for f in round_tag_results(os.path.join(work, NEXT_DIR), asked)
                    if os.path.isfile(f)
                ]
                if checked:
                    # the guideline tags it checked do not depend on the ledger: filed all the same
                    argv = ["tag-checks", "--work", os.path.abspath(work)]
                    for f in checked:
                        argv += ["--results", os.path.abspath(f)]
                    code, out = run_step(dict(step, argv=argv))
                    if code == 0 and out.get("ok") is not False:
                        dropped["tag_checks"] = "filed"
                        replayed.append("tag-checks")
                result["steps"].append(dropped)
                continue
            die(
                "this job could not be applied again on the store as read now: `%s` stopped: %s. Nothing of the "
                "job is lost: its files are in %s (store.md section 6)"
                % (cmd, why, os.path.abspath(work))
            )
        result["steps"].append({"cmd": cmd, "applied": True})
        replayed.append(cmd)
    info = work_info(work)
    info["steps"] = steps
    save_json(info, os.path.join(work, WORK_FILE))
    if renumbered:
        result["renumbered"] = renumbered
    done = current_ledger(work, info)[0]
    keep_round(work, info, old, done)
    result["say"] = rebase_line(base, st, done, renumbered, replayed)
    return info, done, extra


def keep_round(work, info, old, st):
    """After a reread, the round open in the work folder is this job's still: `session_id`, which
    `open` sets to the ledger's next id, is the round's own again (the phase of `turn` is read by
    it). Saved, it keeps its id; not saved yet, it takes the next id of the ledger `st`, which
    another device may have moved on."""
    mine = read_times(work).get("session")
    if not mine:
        return
    if (info.get("saved") or {}).get("session") != mine:
        if old.get("session_id") != mine:
            return
        renumber_round(work, mine, st.get("next_id"))
        mine = st.get("next_id")
    info["session_id"] = mine
    save_json(info, os.path.join(work, WORK_FILE))


def publish_job(work, info, folder=None):
    """The one seam to the store. The page: the publish set as it is to be carried, the version
    it is pinned to (nothing is written). A folder: the publish set written into it (write_folder);
    when another device saved first, the job is applied again on the folder as it is now
    (rebase_job) and written then; refused a second time, it stops with nothing more written."""
    if folder:
        info["store"], info["kind"] = os.path.abspath(folder), "folder"
        os.makedirs(info["store"], exist_ok=True)
        save_json(info, os.path.join(work, WORK_FILE))
    if store_kind(info) == "page":
        return {
            "ok": True,
            "store": "page",
            "version": info.get("version"),
            "files": publish_set(work, info),
            "publish": os.path.abspath(os.path.join(work, PUBLISH_FILE)),
        }
    folder = info.get("store")
    if not folder:
        die(
            "publish: this job has no store folder (a new learner: `publish --work %s --to <folder>`)"
            % work
        )
    ledger = os.path.isfile(os.path.join(folder, *STATE_PATH.split("/")))
    if not (ledger or info.get("read") or info.get("wrote") or info.get("start_over")) and (
        signs := store_signs(folder)
    ):
        die(
            "the folder %s was set up before (it holds %s) and this job did not read it: open the job on it "
            "(`open --work %s --store %s`), or set up elsewhere. Nothing was written"
            % (folder, ", ".join(sorted(signs)[:3]), work, folder)
        )
    out = {"ok": True, "store": "folder", "folder": folder}
    written = write_folder(work, info, folder)
    if written is None:
        if not info.get("read"):
            die(
                "the folder %s already holds a ledger, and this job did not read it: open the job on it "
                "(`open --work %s --store %s`), or set up elsewhere" % (folder, work, folder)
            )
        info, _, extra = rebase_job(work, folder, None)
        if extra.get("newer_version"):
            die(
                "the ledger in %s was saved by a newer version of the skill: %s Nothing was written; the "
                "job's files are in %s (store.md section 6)"
                % (folder, extra["newer_version"]["say"], work)
            )
        out["rebased"] = extra["rebased"]
        written = write_folder(work, info, folder)
        if written is None:
            die(
                "the folder %s changed again while this job was applied to it: nothing more was written; "
                "run `publish --work %s` again (store.md section 6)" % (folder, work)
            )
    led = os.path.join(folder, *STATE_PATH.split("/"))
    out.update(
        {
            "written": written,
            "gen": (load_json(led) or {}).get("gen") if os.path.isfile(led) else None,
        }
    )
    return out


def cmd_publish(args):
    """Publish the job's publish set through the store's adapter: a folder is written by the
    engine (with the check, and the rebase when another device saved first); for the page it
    prints what to carry."""
    work, info = job(args)
    print(json.dumps(publish_job(work, info, args.to), indent=1, ensure_ascii=False))


# ---------------------------------------------------------------- the round's turns (scripts/turn.py)

TURN_LABELS = (
    "answer",
    "notes",
    "reflection",
    "end-round",
    "dispute",
    "set-score",
    "topic-stop",
    "card-request",
)  # a learner's message (ADR 0020)


MODULES = (
    library_format,
    claims_format,
    readings,
    claims_offer,
    constants,
    spacing,
    layout,
    utilities,
    subjects,
    usage,
    bank_place,
    claims_links,
    bank_start,
    signatures,
    podcasts,
    blueprint,
    scheduling,
    hidden_retests,
    misconceptions,
    ledger,
    themed_blocks,
    page,
    work,
    round_text,
    rubric,
    keys,
    tables,
    store,
    websites,
    network,
    record,
    old_gaps,
    guidelines,
    card_readings,
    cards,
    lint,
    mending,
    rulings,
    round_items,
    feedback_text,
    listen,
    evidence,
    bank_merge,
    claims_signing,
    claims_bundle,
    bank_own,
    bank_move,
    claims,
    claims_cues,
    claims_index,
    claims_limits,
    claims_search,
    advice,
    claims_checks,
    asides,
    concept,
    claims_used,
    claims_wanted,
    clock,
    send_back,
    plan,
    prepared,
    claims_disputes,
    start,
    stats,
    settings,
    init,
    backfill,
    forms,
    demands,
    draft,
    testing,
    round_commands,
    logs,
)  # in import order


def namespace():
    """Every top-level name of the engine in one namespace, as the single file's globals() held
    them before the split (ADR 0024): `E` in turn.py, and what the simulator and the maintainer's
    tools read."""
    names = {}
    for module in MODULES:
        names.update(vars(module))
    names.update(globals())
    return names


def cmd_turn(args):
    """One step of a round from the learner's message or the text just sent: the round logic lives
    in turn.py beside this file (ADR 0020), compiled and run here with this engine's namespace, so
    it works as a process and in the tests' process alike, and writes nothing into the skill."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "turn.py")
    module = {"__name__": "cme_turn", "__file__": path, "__builtins__": __builtins__}
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec", dont_inherit=True), module)
    import types

    return module["run"](types.SimpleNamespace(**namespace()), args)


# ---------------------------------------------------------------- main


def round_options(s):
    """The round's one-off options, then --no-prepared, then the flags: `start`'s, and `turn --store`'s."""
    for name, _, kind in PLAN_OPTIONS:
        if kind is not bool:
            s.add_argument("--" + name.replace("_", "-"), **({"type": int} if kind is int else {}))
    s.add_argument("--no-prepared", action="store_true")
    for name, _, kind in PLAN_OPTIONS:
        if kind is bool:
            s.add_argument("--" + name.replace("_", "-"), action="store_true")


COMMAND_HELP = "What it reads, writes and prints: references/commands/%s.md in the skill's folder."


def whole_number(text):
    """An argument that is a whole number of 0 or more (argparse type)."""
    try:
        n = int(text)
    except ValueError:
        n = -1
    if n < 0:
        raise argparse.ArgumentTypeError("%r is not a whole number of 0 or more" % text)
    return n


HELPER_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}\Z")


def helper_figure(text):
    """`--helper-tokens ID=N[,MS]` (argparse type): a finished helper's id, as `next.helpers` gave it
    (a helper started anew: its id with `.2`), and its tokens, (id, n, None); the id keeps a call run
    again from adding the same figure twice (#730). `,MS`: the milliseconds the app says it took
    (#921); its time without its tokens is `ID=,MS`, n then None."""
    name, sep, n = text.partition("=")
    if not sep or not HELPER_NAME_RE.match(name.strip()):
        raise argparse.ArgumentTypeError("%r is not ID=N (the helper's id, then its tokens)" % text)
    n, given, ms = n.partition(",")
    if given and not n.strip():
        return name.strip(), None, whole_number(ms.strip())
    return name.strip(), whole_number(n.strip()), whole_number(ms.strip()) if given else None


def build_parser():
    """The command line: every command with its options (the table of them: COMMANDS)."""
    ap = argparse.ArgumentParser(
        prog="cme.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--today")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name, fn, work=True):
        # --help names the command's own reference file (issue #477): where a reader who does
        # not know a command looks first
        doc = "rebuild-page" if name == "reindex" else name
        s = sub.add_parser(name, description=COMMAND_HELP % doc)
        if work:
            s.add_argument("--work", required=True)
        s.set_defaults(fn=fn)
        return s

    s = command("open", cmd_open)
    s.add_argument("--store", required=True)
    s.add_argument("--version")
    s.add_argument("--utc-offset")
    s.add_argument("--prefs")
    s.add_argument("--reread", action="store_true")
    s = command("start", cmd_start)
    s.add_argument("--store")
    s.add_argument("--version")
    s.add_argument("--prefs")
    s.add_argument("--utc-offset")
    round_options(s)
    s = command("answer", cmd_answer)
    s.add_argument("--part", required=True, choices=ANSWER_PARTS)
    s.add_argument("--file")
    s.add_argument("--text")
    s = command("sent", cmd_sent)
    s.add_argument("--part", required=True, choices=SENT_PARTS)
    s = command("present", cmd_present, work=False)
    s.add_argument("files", nargs="*")
    s.add_argument("--work")
    s.add_argument("--block", required=True)
    s = command("draft", cmd_draft)
    s.add_argument("--part", required=True, choices=DRAFT_PARTS)
    s.add_argument("--item")  # one short question's draft, while a case follows (#717)
    s = command("turn", cmd_turn)
    s.add_argument("--label", choices=TURN_LABELS)
    s.add_argument("--sent", action="store_true")
    # with --sent: one item's feedback ahead (#667); of the final feedback, which pieces (#928)
    s.add_argument("--piece", nargs="?", const=True, default=False)
    # the examiner's word, no text: a piece has nothing left to send, or text N in doubt is that piece
    s.add_argument("--sure", nargs="?", const=True, default=False, type=int)
    s.add_argument("--reply", type=int)  # with --sent: text N in doubt was a reply to the learner
    # with --sent: the message is `present`'s text, filed without being typed again (#714)
    s.add_argument("--printed", action="store_true")
    # with --label or --sent: from the app's own copy, nothing typed (#705)
    s.add_argument("--as-sent", action="store_true")
    s.add_argument("--store")
    s.add_argument("--version")
    s.add_argument("--prefs")
    s.add_argument("--utc-offset")
    s.add_argument("--deck")
    s.add_argument("--resume", action="store_true")
    s.add_argument("--prepare", action="store_true")  # the next round, prepared ahead (#143)
    s.add_argument("--no-evidence", action="store_true")  # with --prepare: no checker runs here
    s.add_argument("--replace", action="store_true")  # with --prepare --store: a new round (#390)
    # a finished helper's name and tokens, as its result gave them, one a helper (#712, #730)
    s.add_argument("--helper-tokens", type=helper_figure, action="append")
    round_options(s)  # `turn --store`: the same one-off options as `start` (#141)
    s = command("request-card", cmd_request_card)
    s = command("save", cmd_save)
    s.add_argument("--deck")
    s = command("close", cmd_close)
    s.add_argument("--reflection")
    s.add_argument("--session")
    s.add_argument("--deck")
    s = command("addendum", cmd_addendum)
    s.add_argument("--md", required=True)
    s.add_argument("--session")
    s = command("override", cmd_override)
    s.add_argument("--scores")
    s.add_argument("--close-gaps")
    s.add_argument("--stops")
    s.add_argument("--session")
    s = command("prepare", cmd_prepare)
    s.add_argument("--if-needed", action="store_true")
    s.add_argument("--allow-unreflected", action="store_true")
    s = command("finish-prepare", cmd_finish_prepare)
    s.add_argument("--revised", action="store_true")
    s.add_argument("--no-evidence", action="store_true")
    s.add_argument("--deck")
    s = command("backfill", cmd_backfill)
    s.add_argument("--read", action="store_true")
    s.add_argument("--lint", action="store_true")
    s.add_argument("--gaps", action="store_true")
    s = command("finish-backfill", cmd_finish_backfill)
    s.add_argument("--revised", action="store_true")
    s.add_argument("--deck")
    s = command("tag-checks", cmd_tag_checks)
    s.add_argument("--list")
    s.add_argument("--results", action="append")
    s.add_argument("--due", choices=("review", "rolling"), default="review")
    s.add_argument("--sweep", type=int)
    s = command("evidence-match", cmd_evidence_match)
    s.add_argument("--find", action="append")
    s.add_argument("--tag", action="append")
    s.add_argument("--top", type=int)
    s.add_argument("--full", action="store_true")
    s.add_argument("--row", action="append")
    s = command("evidence-confirm", cmd_evidence_confirm)
    s.add_argument("--row", nargs="+", action="append")
    s.add_argument("--merge", action="append")
    s.add_argument("--merge-papers", action="append")
    s = command("topic-cards", cmd_topic_cards)
    s.add_argument("--plan")
    s.add_argument("--subtopic", action="append")
    s = command("claims", cmd_claims)
    s.add_argument("--plan")
    s.add_argument("--fetched", action="store_true")
    s = command("claims-search", cmd_claims_search)
    s.add_argument("--find", action="append")
    s.add_argument("--fact", action="append")
    s.add_argument("--demand", action="append")
    s.add_argument("--item", type=int)
    s.add_argument("--plan")
    s.add_argument("--subjects")
    s.add_argument("--subtopic")
    s.add_argument("--index", action="store_true")
    s.add_argument("--used", action="append", nargs=2, metavar=("ID", "WHY"))
    s = command("claims-wanted", cmd_claims_wanted)
    s.add_argument("--dismiss", action="append", metavar="SUBJECT")
    s = command("listen-match", cmd_listen_match)
    s.add_argument("--focus", action="append")
    s.add_argument("--pick", action="append")
    s.add_argument("--doubt", action="append")
    s.add_argument("--done")  # the page's cme/library-recent (#815)
    s = command("keys", cmd_keys, work=False)
    s.add_argument("paths", nargs="+")
    s.add_argument("--plan")
    s = command("verify", cmd_verify)
    s.add_argument("--store", required=True)
    s = command("publish", cmd_publish)
    s.add_argument("--to")
    s = command("testing-note", cmd_testing_note)
    s.add_argument("--feedback", required=True)
    s.add_argument("--session")
    s = command("usage-note", cmd_usage_note)
    s.add_argument("--usage")
    s.add_argument("--session")
    s = command("stats", cmd_stats)
    s.add_argument("--all", action="store_true")
    s = command("review", cmd_review)
    s.add_argument("--review", required=True)
    s = command("review-doc", cmd_review_doc)
    s.add_argument("--md", required=True)
    s.add_argument("--date")
    s.add_argument("--title")
    s.add_argument("--headline")
    s = command("review-files", cmd_review_files)
    s.add_argument("--dir")
    s = command("position", cmd_position)
    s.add_argument("--drop")
    s.add_argument("--reopened")
    s = command("bank", cmd_bank)
    what = s.add_mutually_exclusive_group()
    what.add_argument("--bring", action="store_true")
    what.add_argument("--export", metavar="FILE")
    what.add_argument("--copy-to", metavar="OWNER/NAME")
    what.add_argument("--switch", metavar="OWNER/NAME")
    what.add_argument("--drop-page", action="store_true")
    what.add_argument("--links", action="store_true")
    what.add_argument("--unlink", metavar="LINK")
    s = command("websites", cmd_websites)
    s.add_argument("--result")
    s = command("network", cmd_network)
    s.add_argument("--add", nargs="?", const="")
    s.add_argument("--decline")
    s = command("snooze", cmd_snooze)
    s.add_argument("--days", type=int, default=7)
    s = command("misconceptions", cmd_misconceptions)
    s.add_argument("--list")
    s.add_argument("--notes")
    s = command("settings", cmd_settings)
    s.add_argument("--deck-home", choices=DECK_HOMES)
    s.add_argument("--deck-url")
    s.add_argument("--signing")
    s.add_argument("--republish-page", action="store_true")
    s.add_argument("--link")
    s.add_argument("--config")
    s.add_argument("--profile")
    s.add_argument("--blueprint")
    s = command("blueprint-export", cmd_blueprint_export)
    s.add_argument("--out", required=True)
    s = command("theme", cmd_theme)
    s.add_argument("--set")
    s.add_argument("--another", action="store_true")
    s = command("init", cmd_init)
    s.add_argument("--profile", default="{}")
    s.add_argument("--config", default="{}")
    s.add_argument("--blueprint", required=True)
    s.add_argument("--start-over", action="store_true")
    s.add_argument("--page-first", action="store_true")
    s.add_argument("--signing")
    s.add_argument("--link")
    # maintenance tools, outside the protocol: they take their own files and folders
    s = command("validate", cmd_validate, work=False)
    s.add_argument("state", nargs="?")
    s.add_argument("--work")
    for name in (
        "rebuild-page",
        "reindex",
    ):  # reindex: the name it had while the page read an index
        s = command(name, cmd_rebuild_page, work=False)
        s.add_argument("root")
    s = command("import", cmd_import, work=False)
    s.add_argument("export")
    s.add_argument("--out-dir", required=True)

    for p in sub.choices.values():
        p.add_argument("--today", dest="today_sub")
    for name in (
        "start",
        "answer",
        "sent",
        "present",
        "save",
        "close",
        "draft",
        "turn",
    ):  # the round's clock: another time than now
        sub.choices[name].add_argument("--at")
    return ap


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    _RUN.update(argv=argv, cmd=args.cmd)
    if getattr(args, "today_sub", None):
        args.today = args.today_sub
    split_asked(args)
    try:
        return args.fn(args) or 0
    except CmeError as e:
        print(json.dumps({"ok": False, "error": e.msg}, ensure_ascii=False))
        return e.code
