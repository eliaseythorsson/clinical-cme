"""The round's turns: one engine call per step of a round (issue #138, ADR 0020).

`cme.py turn --work W` works out where the round stands from the work folder alone (its
**phase**), files what it is given (the learner's message, with the **label** the assistant gave
it, or the text the assistant has just sent), runs the engine's own commands as its internal
steps (`start`, `present`, `answer`, `sent`, `draft`, `save`, `close`: each as if run from the
command line, so a rebase finds the steps it needs), and prints one `next`: what to read, what to
send, which form to mark, what to fix, which helpers to start, what to publish, and which call
comes after. What stays the assistant's: marking, the live parts of the feedback, labelling the
learner's messages, starting helpers, publishing.

This first slice runs a round of short questions only (no case). Nothing in a `next` printed
before a part's answers are filed carries that part's content beyond the text presented: before
the answers, `next` names files by path and gives counts, never a key, a topic or a stem.

Standard library, Python 3.8+. cme.py loads this file (`cmd_turn`) and hands `run` the engine's
namespace, so the same code runs as its own process and inside the tests' process.

MIT licence, as cme.py.
"""
import contextlib
import io
import json
import os
import re
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CME = os.path.join(SKILL, "scripts", "cme.py")

# ---------------------------------------------------------------- phases
#
# Read from the work folder (work.json, plan.json, times.json, answers.md and the files written
# as sent), never kept by `turn` itself: whatever started the round, its phase is what its files say.

START = "start"             # no round open in the work folder (or the last one closed: a new one may start)
WRITING = "writing"         # planned; the first part not out yet (being written now, or not presented)
ASKED = "asked"             # the short questions are out; their answers are awaited
MARKING = "marking"         # the answers are filed; the grading form is to be marked, then drafted
FEEDBACK = "feedback"       # the draft is written; the feedback is to be written from it and sent
SAVING = "saving"           # the final feedback is filed as sent; the form to complete, then saved
REFLECTION = "reflection"   # saved; the reflection is awaited
CLOSING = "closing"         # the reflection is filed; its form and part B to fill, then closed
CLOSED = "closed"           # closed: the close message to send, then the next round prepared
PHASES = (START, WRITING, ASKED, MARKING, FEEDBACK, SAVING, REFLECTION, CLOSING, CLOSED)

# what each phase waits for: the engine call that moves it on ("wait": a message from the learner)
AFTER = {START: "turn --store", WRITING: "turn", ASKED: "wait", MARKING: "turn", FEEDBACK: "turn --sent",
         SAVING: "turn", REFLECTION: "wait", CLOSING: "turn", CLOSED: "done"}
# the labels a learner's message may carry in each phase (this slice)
EXPECT = {ASKED: ["answer", "notes"], MARKING: ["answer", "notes"], FEEDBACK: ["notes"], SAVING: ["notes"],
          REFLECTION: ["reflection", "notes"], CLOSING: ["reflection", "notes"]}

KEEP = ("helpers", "prepared", "testing", "speed_settings_new", "pending_errata_count", "listening", "figures",
        "usage", "guideline_region", "specialty", "pitch")
NOISE = ("files", "publish", "out", "bytes")
AT_COMMANDS = ("start", "answer", "sent", "present", "save", "close")


def ref(name, why, section=None):
    """A reference to read now: its path, the trigger that holds, the section where only one is needed."""
    out = {"file": os.path.join(SKILL, "references", name), "why": why}
    if section:
        out["section"] = section
    return out


# ---------------------------------------------------------------- the engine's commands, as steps

def call(E, argv, today=None, at=None):
    """Run one engine command in this process as the command line would: (exit status, its output
    parsed as JSON, or the text it printed). The engine's note of the running command (`_RUN`) is
    the step's own while it runs, so a writing step is noted in the job as itself, and put back."""
    argv = list(argv)
    if at and argv[0] in AT_COMMANDS:
        argv += ["--at", at]
    if today:
        argv = ["--today", today] + argv
    buf, saved = io.StringIO(), dict(E._RUN)
    try:
        with contextlib.redirect_stdout(buf):
            try:
                code = E.main(argv)
            except SystemExit as e:                     # argparse
                code = e.code if isinstance(e.code, int) else 2
    finally:
        E._RUN.clear()
        E._RUN.update(saved)
    text = buf.getvalue()
    try:
        out = json.loads(text)
    except ValueError:
        out = text
    return code or 0, out


def step(E, argv, today=None, at=None):
    """A step that must succeed: its output, or the engine's own error, as `turn`'s."""
    code, out = call(E, argv, today, at)
    if code:
        E.die(error_of(out), code)
    return out


def error_of(out):
    return out.get("error") if isinstance(out, dict) and out.get("error") else str(out).strip()[-400:]


def trimmed(out):
    """What a step printed, without the publish set (given once, under `publish`)."""
    return {k: v for k, v in out.items() if k not in NOISE and k != "ok"} if isinstance(out, dict) else out


# ---------------------------------------------------------------- the phase

def plan_of(E, work):
    path = E.in_work(work, E.PLAN_FILE)
    try:
        return (E.load_json(path) if path else None) or {}
    except E.CmeError:
        return {}


def has_case(E, work):
    counts = plan_of(E, work).get("counts") or {}
    return bool(counts.get("case")) if counts else bool(E.in_work(work, E.SEALED_FILES[1]))


def read_phase(E, work):
    """The round's phase from the work folder: {"phase", "session", "first", "parts", "case"}."""
    info = E.work_info(work) if os.path.isdir(work) else {}
    sid = info.get("session_id")
    times = E.read_times(work) if info else {"stamps": []}
    out = {"session": sid, "first": times.get("first_block"), "parts": [], "case": False}
    if not info or not E.in_work(work, E.PLAN_FILE) or times.get("session") != sid:
        out["phase"] = START
        return out
    out["case"] = has_case(E, work)
    out["parts"] = parts = [name for name, _ in E.answer_blocks(E.in_work(work, E.ANSWERS_FILE))]
    saved = (info.get("saved") or {}).get("session") == sid
    sent = {e.get("what") for e in times["stamps"]}
    if info.get("closed") == sid:
        out["phase"] = CLOSED
    elif saved and "reflection" in parts:
        out["phase"] = CLOSING
    elif saved:
        out["phase"] = REFLECTION
    elif E.in_work(work, E.FEEDBACK_FILE):
        out["phase"] = SAVING
    elif E.in_work(work, E.DRAFT_FILES["final"]):
        out["phase"] = FEEDBACK
    elif "questions" in parts:
        out["phase"] = MARKING
    elif "sent:%s" % out["first"] in sent:
        out["phase"] = ASKED
    else:
        out["phase"] = WRITING
    return out


# ---------------------------------------------------------------- run

def run(E, args):
    """`cme.py turn`: file what was given, take the round's next step, print `next`."""
    work = args.work
    message = None
    if args.label and args.sent:
        E.die("give --label or --sent, not both")
    if args.label or args.sent:
        message = sys.stdin.read()
        if not message.strip():
            E.die("turn %s needs the text on standard input" % ("--label " + args.label if args.label else "--sent"))
    ph = read_phase(E, work)
    if args.store:
        if message is not None:
            E.die("--store starts a round: give the learner's message or the sent text in a later turn")
        if ph["phase"] not in (START, CLOSED):
            E.die("a round is under way in this work folder (phase %s): carry it on with `turn`, or use "
                  "another work folder" % ph["phase"])
        filed, nxt = None, turn_start(E, args)
    elif ph["phase"] == START:
        E.die("no round is open in the work folder %s: start one with `turn --work %s --store DIR`" % (work, work))
    elif ph["case"]:
        E.die("this round has a case: `turn` runs rounds of short questions only so far (#139); carry it on "
              "with the commands of SKILL.md's protocol")
    elif args.label:
        filed, nxt = turn_message(E, args, ph, args.label, message)
    elif args.sent:
        filed, nxt = turn_sent(E, args, ph, message)
    else:
        filed, nxt = None, turn_on(E, args, ph)
    now = read_phase(E, work)
    nxt.setdefault("then", AFTER[now["phase"]])
    if nxt["then"] == "wait" and now["phase"] in EXPECT:
        nxt.setdefault("expect", EXPECT[now["phase"]])
    out = {"ok": True, "phase": now["phase"]}
    if filed:
        out["filed"] = filed
    out["next"] = nxt
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


# ---------------------------------------------------------------- start

def turn_start(E, args):
    """Start the round (`start --store`): what the first message needs, and nothing of its content
    beyond the text to present."""
    argv = ["start", "--work", args.work, "--store", args.store]
    for opt in ("version", "prefs", "utc_offset"):
        if getattr(args, opt, None) is not None:
            argv += ["--" + opt.replace("_", "-"), getattr(args, opt)]
    out = step(E, argv, today=args.today, at=args.at)
    nxt = {"keep": {k: out.get(k) for k in KEEP if k in out}}
    if out.get("onboarding_needed"):
        return {"read": [ref("onboarding.md", "a new learner: setup first")],
                "then": "turn --store, once the learner is set up"}
    say = [{"line": out["opening"], "as": "word for word"}]
    if out.get("round_mix"):
        say.append({"line": out["round_mix"]["say"], "as": "word for word"})
    elif (out.get("page_settings_applied") or {}).get("mix") or (out.get("page_settings_applied") or {}).get("usage"):
        say.append({"line": "Using the mix (or: Economy / Full) you set on your page: …", "as": "in your words"})
    if out.get("review_due"):
        say.append({"line": "A progress review is due: offer it in one line, by default after the round.",
                    "as": "in your words"})
    if (out.get("last_session") or {}).get("unreflected"):
        say.append({"line": "The last round was saved without its reflection, and stays so.", "as": "in your words"})
    for w in out.get("warnings") or []:
        say.append({"line": w, "as": "one line, in your words"})
    nxt["say"] = say
    if out.get("present"):
        nxt["present"] = out["present"]
        nxt["send"] = "the lines in `say`, then `present` exactly as printed"
        nxt["then"] = "turn --sent"
    else:       # a round written now: the first part before anything is sent (unprepared.md)
        nxt.update(writing(E, args.work, out.get("helpers"), (out.get("usage") or {}).get("author")))
        nxt["send"] = "nothing yet: `say` goes out with the questions, once `turn` prints them"
    if (out.get("plan") or {}).get("case"):
        nxt["fix"] = ["this round has a case: `turn` runs rounds of short questions only so far (#139); carry it "
                      "on with SKILL.md's protocol from turn 1, step 3"]
        nxt["then"] = "protocol"
    return nxt


def writing(E, work, helpers, model):
    """The first part is not written yet: who writes it."""
    nxt = {"read": [ref("unprepared.md", "the round was not prepared: the first part is written now")]}
    if helpers:
        nxt["helpers"] = [author(work, "questions", model, wait=True)]
    nxt["fix"] = ["the short questions are not written yet (%s): have them written, then run `turn`"
                  % os.path.join(os.path.abspath(work), E.SEALED_FILES[0])]
    nxt["then"] = "turn"
    return nxt


def author(work, parts, model, wait):
    folder = os.path.abspath(work)
    return {"role": "author", "description": "Prepare the round", "model": model or "most_capable", "background": not wait,
            "wait": wait,
            "brief": "Follow %s. Plan: %s. Write into: %s. Parts: %s. Reply only \"done\"." % (
                os.path.join(SKILL, "references", "author.md"), os.path.join(folder, "plan.json"), folder, parts)}


def checker(E, work, sealed, scope):
    folder = os.path.abspath(work)
    return {"role": "checker", "description": "Check sources", "model": "mid-tier", "background": True,
            "wait": False,
            "brief": "Follow %s. List: %s. Write: %s. Scope: %s. Reply only \"done\"." % (
                os.path.join(SKILL, "references", "evidence_check.md"), os.path.join(folder, sealed),
                os.path.join(folder, E.EVIDENCE_FOR[sealed]), scope)}


# ---------------------------------------------------------------- carrying on: no message

def turn_on(E, args, ph):
    """`turn` with nothing to file: take the step the phase is waiting for."""
    p, work = ph["phase"], args.work
    if p == WRITING:
        if not E.in_work(work, E.SEALED_FILES[0]):
            flags = ledger_flags(E, work)
            return writing(E, work, flags["helpers"], flags["author"])
        code, text = call(E, ["present", "--work", work, "--block", ph["first"] or "questions"], at=args.at)
        if code:
            return {"fix": [error_of(text)], "then": "turn"}
        return presenting(text)
    if p == ASKED:
        if not first_filed(E, work, ph["first"]):      # printed (or started prepared) but not filed as sent:
            code, text = call(E, ["present", "--work", work, "--block", ph["first"] or "questions"])
            if not code:                               # print it again rather than lose it
                return presenting(text)
        return {"then": "wait"}
    if p in (MARKING, FEEDBACK):
        return drafted(E, work)
    if p in (SAVING, REFLECTION):          # run again after a fix: the round is recorded again (save §3.1)
        return saved(E, work, args)
    if p in (CLOSING, CLOSED):             # run again after a correction to B.md or the reflection form
        return closed(E, work, args)
    return {}


def presenting(text):
    """The first part, printed by `present`: the text the learner is to see, and nothing else of it."""
    return {"present": text.strip(), "send": "the lines `say` gave at the start, then `present` exactly as printed",
            "then": "turn --sent"}


def drafted(E, work):
    code, out = call(E, ["draft", "--work", work, "--part", "questions"])
    if code:
        return {"mark": grading_form(work), "fix": [error_of(out)], "then": "turn"}
    nxt = {"draft": os.path.join(os.path.abspath(work), out["file"]), "result": trimmed(out),
           "send": "the final feedback, written from the draft: its [live: …] parts written, any block the "
                   "answers call for rewritten or dropped, without the draft's comment lines; the gap summary "
                   "and the reflection prompt included (feedback_guide.md §2)",
           "then": "turn --sent"}
    if out.get("cards_unverified"):
        nxt["fix"] = ["%d card(s) of these items have no verdict in the evidence file: check them and write "
                      "their lines before the save (evidence_check.md §5 and §8)" % out["cards_unverified"]]
    return nxt


def grading_form(work):
    return {"form": os.path.join(os.path.abspath(work), "round.json"),
            "what": "every MCQ's `correct` and every rubric element hit, partial or missed with the learner's "
                    "words, before any prepared text is used (grading.md §2.1)"}


def saved(E, work, args):
    code, out = call(E, ["save", "--work", work], at=args.at)
    if code:
        nxt = {"mark": completing(work), "fix": [error_of(out)], "then": "turn"}
        if "plugin" in error_of(out):
            nxt["read"] = [ref("store.md", "the save was refused", "§6")]
        return nxt
    nxt = {"result": trimmed(out), "publish": publish(E, work, out)}
    if out.get("warnings"):
        nxt["fix"] = ["%s: fix it in the form and run `turn` again (the round is saved again), or leave it when "
                      "nothing is wrong" % w for w in out["warnings"]]
    nxt["read"] = publishing_reads(out)
    if not nxt["read"]:
        del nxt["read"]
    nxt["end"] = "Saved so far; your reflection completes the record."
    nxt["then"] = "wait"
    return nxt


def closed(E, work, args):
    argv = ["close", "--work", work] + (["--deck", args.deck] if args.deck else [])
    code, out = call(E, argv, at=args.at)
    if code:
        return {"mark": reflection_form(work), "fix": [error_of(out)], "then": "turn"}
    say = []
    if out.get("next_block"):
        say.append({"line": out["next_block"].get("line"), "as": "word for word"})
    if out.get("time_hint"):
        say.append({"line": out["time_hint"], "as": "one line"})
    deliver = (out.get("cards") or {}).get("deliver")      # the Anki file, attached to the close (#132)
    if out.get("deck"):
        say.append({"line": "the new cards are in their deck (deck.md)", "as": "one line, in your words"})
    if deliver:
        say.append({"line": "the Anki file of this round's cards is attached%s: it imports into Anki"
                    % (" as well" if out.get("deck") else ""), "as": "one line, in your words"})
    nxt = {"result": trimmed(out),
           "send": "the close, in one message: what was saved (topics tested, score, session ID, the number of "
                   "items due over the next few days), in one line how the reflection changed the plan, when the "
                   "next session fits; then the lines in `say`",
           "publish": publish(E, work, out), "then": "turn --sent"}
    if say:
        nxt["say"] = say
    if out.get("deck"):
        nxt["publish"]["deck"] = out["deck"].get("files") or []
    if deliver:                                    # goes with the message, not to the store (ADR 0020)
        nxt["attach"] = [deliver["attach"]]
        nxt["send"] += ("; with the file in `attach` attached to this message (it is in the work folder, "
                        "which the learner cannot open: never say it is in their folder)")
    if out.get("testing_cards") or ledger_flags(E, work)["testing"]:
        nxt.setdefault("read", []).append(ref("requests.md", "testing mode: the close's check", "§2"))
    if out.get("warnings"):
        nxt["fix"] = list(out["warnings"])
    if any(e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]):
        for k in ("send", "say", "attach"):        # run again after a correction: publish it, never a second close
            nxt.pop(k, None)                       # (the Anki file went with the close)
        nxt["then"] = "done"
    nxt.setdefault("read", []).extend(publishing_reads(out))
    if not nxt["read"]:
        del nxt["read"]
    return nxt


def publish(E, work, out):
    info = E.work_info(work)
    pub = {"files": out.get("files") or [], "store": E.store_kind(info)}
    if pub["store"] == "folder":
        pub["run"] = "python3 %s publish --work %s" % (CME, os.path.abspath(work))
    return pub


def publishing_reads(out):
    if any(f.get("as") == "index.html" for f in out.get("files") or []):
        return [ref("publishing.md", "index.html is in the publish set: the page is updated once", "§5")]
    return []


def ledger_flags(E, work):
    """What the ledger says of this round's extras and helpers (the job's current ledger)."""
    info = E.work_info(work)
    try:
        st, _ = E.current_ledger(work, info)
    except E.CmeError:
        return {"helpers": False, "testing": False, "listening": False, "evidence": "full", "author": None,
                "deck": False, "labels": None}
    led = E.deck_ledger(st)
    page = E.store_kind(info) == "page"
    return {"helpers": E.speed_settings(st)["helpers"], "testing": E.speed_settings(st)["testing"],
            "listening": E.listening_status(st)["on"], "evidence": E.usage_status(st).get("evidence") or "full",
            "author": E.usage_status(st).get("author"),
            "deck": page and bool(led["owed"] or E.deck_suspend_owed(st)), "labels": E.labels_needed(st)}


# ---------------------------------------------------------------- a message from the learner

def turn_message(E, args, ph, label, message):
    """File the learner's message under its label, if the phase takes it."""
    p, work = ph["phase"], args.work
    if label not in EXPECT.get(p, []):
        E.die("a message labelled %s does not fit the round now (phase %s); this phase takes: %s"
              % (label, p, ", ".join(EXPECT.get(p, [])) or "no message"))
    part = {"answer": "questions", "notes": "notes", "reflection": "reflection"}[label]
    out = step(E, ["answer", "--work", work, "--part", part, "--text", message], at=args.at)
    filed = "%s:%s" % (label, part)
    if label == "notes":
        return filed, {"then": AFTER[p]}
    if label == "reflection":
        return filed, reflecting(E, work, out)
    return filed, answered(E, work, out)


def answered(E, work, out):
    """The short questions' answers are in: what grading them needs. Their seal lifts now."""
    folder, flags = os.path.abspath(work), ledger_flags(E, work)
    sealed = E.SEALED_FILES[0]
    evidence = E.EVIDENCE_FOR[sealed]
    opened = [os.path.join(folder, sealed)]
    if E.in_work(work, evidence):
        opened.append(os.path.join(folder, evidence))
    read = [ref("coding.md", "coding the items; no case follows, so before the final feedback")]
    if flags["listening"]:
        read.append(ref("listening.md", "listening is on: the final feedback's Listening section"))
    if any((d or {}).get("level", 1) > 1 for d in (out.get("depth") or {}).values()):
        read.append(ref("evidence_depth.md", "an item has an evidence depth above 1"))
    if out.get("positions"):
        read.append(ref("disputes.md", "the learner has position notes on these topics"))
    nxt = {"open": opened, "read": read, "mark": grading_form(work), "result": trimmed(out)}
    if not E.in_work(work, evidence):
        nxt["verify"] = ("no evidence file: run the questions' verification list now (grading.md §1)"
                         + ("" if flags["helpers"] else ", as evidence_check.md §5 says"))
        if not flags["helpers"]:
            read.append(ref("evidence_check.md", "no checker ran: you check the evidence yourself", "§5"))
    else:
        nxt["verify"] = "search only for what the answers raise (grading.md §1)"
    if (out.get("form") or {}).get("rubric_missing"):
        nxt["fix"] = ["the key of %s has no rubric block: mark against the key's best answer"
                      % ", ".join(out["form"]["rubric_missing"])]
    nxt["then"] = "turn"
    return nxt


def reflecting(E, work, out):
    folder, flags = os.path.abspath(work), ledger_flags(E, work)
    nxt = {"mark": reflection_form(work),
           "write": [{"file": os.path.join(folder, E.PART_B_FILE),
                      "what": "part B: discussion verbatim, grade changes, coded analysis, errata from the save's "
                              "`errata_to_log` (session_log.md §3)"}],
           "read": [ref("session_log.md", "writing part B", "§3")], "result": trimmed(out)}
    if flags["deck"]:
        nxt["read"].append(ref("deck.md", "the close sends cards (or their suspensions) to the deck", "§2"))
        nxt["then"] = "turn --deck '<{\"url\": …, \"summary\": …}>'"
    else:
        nxt["then"] = "turn"
    return nxt


def reflection_form(work):
    return {"form": os.path.join(os.path.abspath(work), "reflection.json"),
            "what": "comfort and performance 1-5, solid and shaky areas (each shaky area a precise gap on a "
                    "blueprint ID), reading minutes, grade changes, as the form's `_form` says"}


def completing(work):
    return {"form": os.path.join(os.path.abspath(work), "round.json"),
            "what": "complete the grading: mastery, confidence, coding (coding.md), gaps, key_learning, "
                    "reading, listening and figures as given in the feedback; `save` fills in the rest"}


# ---------------------------------------------------------------- the text just sent

def normal(text):
    return re.sub(r"\s+", " ", text or "").strip()


def turn_sent(E, args, ph, message):
    """File what the assistant has just sent: the log's copy where the round keeps one, and the
    round's clock from it."""
    p, work = ph["phase"], args.work
    if p == ASKED and not first_filed(E, work, ph["first"]):
        return "sent:%s" % ph["first"], first_sent(E, work, args, ph, message)
    if p == FEEDBACK:
        with open(os.path.join(work, E.FEEDBACK_FILE), "w", encoding="utf-8", newline="") as fh:
            fh.write(message)
        step(E, ["sent", "--work", work, "--part", "feedback"], at=args.at)
        nxt = {"mark": completing(work), "then": "turn"}
        return "sent:feedback", nxt
    if p == CLOSED and not any(e.get("what") == "sent:close" for e in E.read_times(work)["stamps"]):
        step(E, ["sent", "--work", work, "--part", "close"], at=args.at)
        return "sent:close", {"read": [ref("preparing.md", "after the close: prepare the next round", "§2")],
                              "then": "done"}
    E.die("nothing is waiting to be sent in this phase (%s): `turn --sent` follows a message `next` asked for" % p)


def first_filed(E, work, first):
    """Was the first message filed with `turn --sent` (not only stamped by `start` or `present`)?"""
    return any(e.get("what") == "sent:%s" % first and e.get("filed") for e in E.read_times(work)["stamps"])


def first_sent(E, work, args, ph, message):
    """The first message is out: the round's clock from now, and what goes on behind the scenes."""
    first = ph["first"] or "questions"
    code, text = call(E, ["present", "--work", work, "--block", first])
    nxt = {}
    if not code and normal(text) not in normal(message):
        nxt["fix"] = ["the message as sent does not hold the %s exactly as `present` printed them: send nothing "
                      "again; grade what the learner saw" % ("short questions" if first == "questions" else first)]
    step(E, ["sent", "--work", work, "--part", first], at=args.at)
    times = E.read_times(work)
    for e in times["stamps"]:
        if e.get("what") == "sent:" + first:
            e["filed"] = "turn"         # the message itself was filed: the next --sent is another one
    E.save_json(times, os.path.join(work, E.TIMES_FILE))
    flags = ledger_flags(E, work)
    helpers = []
    if flags["helpers"]:
        for sealed in E.SEALED_FILES:
            if E.in_work(work, sealed) and not E.in_work(work, E.EVIDENCE_FOR[sealed]):
                helpers.append(checker(E, work, sealed, flags["evidence"]))
        if not E.in_work(work, "kit_questions.md"):
            helpers.append(author(work, "case", flags["author"], wait=False))     # the kits, behind the scenes (unprepared.md)
    if helpers:
        nxt["helpers"] = helpers
    read = [ref("grading.md", "the examiner's brief, before grading"),
            ref("feedback_guide.md", "what the feedback says"),
            ref("publishing.md", "publishing the save")]
    if flags["labels"]:
        read.append(ref("requests.md", "display labels to set (`labels_needed`)", "§1, last row"))
    nxt["read"] = read
    nxt["end"] = "Answer when ready."
    nxt["then"] = "wait"
    return nxt
