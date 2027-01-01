# SPDX-License-Identifier: MIT
# ruff: noqa: E501 - each inversion holds source text exactly as it stands, on one line
"""The inversion check for the round's copies (issue #705, ADR 0047), as
`fetch_gate_inversions.py` does it for the fetch gate and with its runner: every condition the hook
(`hooks/round_copy.py`) and the engine's reading of the copies (`scripts/turn_copies.py`) rest on
is inverted or removed, one at a time on a temporary copy, and `tests/test_round_copy.py` must
then fail.

    python3 tests/round_copy_inversions.py            (about half an hour)
    python3 tests/round_copy_inversions.py "hook:"    (only the hook's, about ten minutes)
    python3 tests/round_copy_inversions.py "engine:"  (only the engine's)

Not a test module. One line per inversion; exits 1 if any "SURVIVED" or was "NOT APPLIED"."""

import pathlib
import shutil
import sys
import tempfile

from fetch_gate_inversions import ROOT, run

HOOK = "plugins/clinical-cme/hooks/round_copy.py"
COPIES = "plugins/clinical-cme/skills/clinical-cme/scripts/turn_copies.py"
TESTS = ["tests/test_round_copy.py"]

HOOK_INVERSIONS = [
    (
        "hook: a helper's call kept",
        '    if "agent_id" in event:\n        return None\n',
        "",
    ),
    (
        "hook: any tool's message kept",
        ' and event.get("tool_name") == SEND_TOOL:',
        ":",
    ),
    (
        "hook: every other event kept as a reply",
        '    elif name == "Stop":\n',
        "    elif True:\n",
    ),
    (
        "hook: a long text kept",
        " and len(text) <= MAX_TEXT else None",
        " else None",
    ),
    (
        "hook: a session id that is a path taken",
        "    if not isinstance(session, str) or not _SESSION.match(session):",
        "    if not isinstance(session, str):",
    ),
    (
        "hook: a linked folder followed",
        "        info = os.lstat(path)",
        "        info = os.stat(path)",
    ),
    (
        "hook: another user's folder used",
        " and info.st_uid == mine else None",
        " else None",
    ),
    (
        "hook: the root not looked at",
        "folder is None or not own(root) or not own(folder)",
        "folder is None or not own(folder)",
    ),
    (
        "hook: the chat's folder not looked at",
        "folder is None or not own(root) or not own(folder)",
        "folder is None or not own(root)",
    ),
    (
        "hook: no marker needed",
        "    if not marker or now_ns / 1e9 - marker.st_mtime > IDLE:",
        "    if marker and now_ns / 1e9 - marker.st_mtime > IDLE:",
    ),
    (
        "hook: a round left standing goes on keeping",
        "    if not marker or now_ns / 1e9 - marker.st_mtime > IDLE:",
        "    if not marker:",
    ),
    (
        "hook: files without end",
        "    if len(os.listdir(folder)) > MAX_FILES:\n        return\n",
        "",
    ),
    ("hook: a file others can read", "os.O_EXCL, 0o600)", "os.O_EXCL, 0o644)"),
    (
        "hook: the chat's folder made by the hook",
        "    if message is None or folder is None",
        "    os.makedirs(folder or root, exist_ok=True)\n    if message is None or folder is None",
    ),
    (
        "hook: a fault let out",
        "    except BaseException:\n        return\n",
        "    except ZeroDivisionError:\n        return\n",
    ),
    (
        "hook: something printed",
        "            keep(event, root, time.time_ns())\n",
        "            keep(event, root, time.time_ns())\n            os.write(1, b'kept')\n",
    ),
    ("hook: another exit than 0", "    os._exit(0)", "    os._exit(2)"),
]

ENGINE_INVERSIONS = [
    (
        "engine: a text that nothing can know offered from its copy",
        '        if ask_typed(E, work, now["phase"]):',
        "        if False:",
    ),
    (
        "engine: a text that nothing can know filed from its copy",
        '        if ask_typed(E, args.work, ph["phase"]) or not test or not test(text):',
        "        if test and not test(text):",
    ),
    (
        "engine: a dispute's reply filed from its copy",
        "    if T.dispute_pending(E, work):\n        return True\n    written_live",
        "    written_live",
    ),
    (
        "engine: an earlier message of the learner's left out",
        '    pool = named or [e for e in entries if e["kind"] == kind]\n',
        "    pool = named or this_turn(entries, kind)\n",
    ),
    (
        "engine: a message left out not named",
        "    if len(pool) < 2 or all(",
        "    if True or all(",
    ),
    (
        "engine: a mend that fails stops the step",
        "            nxt = T.turn_sent(E, a, ph, text)[1]\n        except (Exception, SystemExit):",
        "            nxt = T.turn_sent(E, a, ph, text)[1]\n        except ZeroDivisionError:",
    ),
    ("engine: a copy that could not be filed tried for ever", "            aside(used)\n", ""),
    (
        "engine: a prompt's note left on",
        "    if m and CLOCK_RE.search(m.group(1)):",
        "    if False:",
    ),
    (
        "engine: any first block taken for the app's note",
        "    if m and CLOCK_RE.search(m.group(1)):",
        "    if m:",
    ),
    ("engine: a note of any length", "([^<]{1,400})</system", "([^<]+)</system"),
    (
        "engine: all the blank lines after the note taken off",
        "</system-reminder>\\n?",
        "</system-reminder>\\s*",
    ),
    (
        "engine: a prompt with the app's tags in it filed",
        " or TAG_RE.search(prompt) else prompt",
        " else prompt",
    ),
    (
        "engine: an earlier turn's copy taken",
        "entries[ends[-1] + 1 if ends else 0 :]",
        "entries[:]",
    ),
    (
        "engine: copies trusted without proof",
        '    if not named and kind not in (noted(E, args.work).get("same") or ()):\n',
        "    if False:\n",
    ),
    (
        "engine: one of several taken",
        "    text = text_of(pool[0]) if len(pool) == 1 else None\n",
        "    text = text_of(pool[0]) if pool else None\n    pool = pool[:1]\n",
    ),
    (
        "engine: another message filed as the feedback",
        "or not test or not test(text):",
        "or not test:",
    ),
    (
        "engine: a refusal keeps the trust",
        "        note(E, args.work, lost=kind, notes=notes)\n",
        "",
    ),
    (
        "engine: the form of the notes not kept",
        "lost=kind, notes=notes)",
        "lost=kind)",
    ),
    (
        "engine: the form of the notes lost at the next count",
        '        out["notes"] = doc["notes"]\n',
        "        pass\n",
    ),
    (
        "engine: a tag without its pair named",
        "spans += [(m.start(), m.end(), None,",
        "spans += [(m.start(), m.end(), m.group(),",
    ),
    ("engine: any tag's name kept", " and NAME_RE.match(name) else None", " else None"),
    ("engine: a block inside another counted", "        if span[0] >= end:", "        if True:"),
    ("engine: any number of blocks described", "blocks[:SHAPES]", "blocks"),
    (
        "engine: a typed text that differs proves the copies",
        "        same = len(pool) == 1 and normal(message) == normal(texts[0])",
        "        same = len(pool) == 1",
    ),
    (
        "engine: a changed first message proves the copies",
        '        same = normal(message) in normal("\\n\\n".join(texts))',
        "        same = True",
    ),
    (
        "engine: the copy's time not used for an --as-sent message",
        '    args.at = args.at or pool[0]["at"]\n',
        "",
    ),
    (
        "engine: the copy's time not used for a typed message",
        '    args.at = args.at or pool[-1]["at"]\n',
        "",
    ),
    (
        "engine: nothing mended",
        "    if not found:\n        return None\n",
        "    return None\n",
    ),
    (
        "engine: any message mended as the one awaited",
        'found = [e for e in out if test and e["text"] and test(e["text"])]',
        'found = [e for e in out if e["text"]]',
    ),
    (
        "engine: a mended message filed at the time of the filing",
        'a.sent, a.label, a.at = True, None, used[-1]["at"]',
        "a.sent, a.label, a.at = True, None, None",
    ),
    (
        "engine: a piece mended as the whole feedback",
        'a.piece = ph["phase"] == T.MARKING or (',
        "a.piece = False and (",
    ),
    ("engine: a mended copy left to be filed again", "        forget(used + again)\n", ""),
    (
        "engine: a text kept twice filed twice",
        "(again if twin else once)",
        "(again if False else once)",
    ),
    (
        "engine: a round that is over opened again",
        '    if ph["phase"] not in (T.CLOSED, T.ENDED):',
        '    if ph["phase"] not in (T.CLOSED, T.ENDED) or args.sent:',
    ),
    (
        "engine: a message that may be the feedback thrown away",
        "    if args.sent or not waited:",
        "    if True:",
    ),
    (
        "engine: the learner's copy left after it is filed",
        'e["kind"] == "learner" and args.label]',
        'e["kind"] == "learner" and False]',
    ),
    (
        "engine: the copies kept after the close",
        '(now["phase"] == T.CLOSED and args.sent)',
        "False",
    ),
    (
        "engine: the copies kept after a round ended with nothing",
        'if now["phase"] == T.ENDED or ',
        "if ",
    ),
    (
        "engine: an older round's copies left at a start",
        "(start or marked(E, H, folder) != here)",
        "False",
    ),
    (
        "engine: another round's folder removed at once",
        "        if now - last > STALE:",
        "        if True:",
    ),
    (
        "engine: rounds left standing never removed",
        "        if now - last > STALE:",
        "        if False:",
    ),
    (
        "engine: a linked root used",
        "    if not H.own(root):\n        return\n    if start:",
        "    if start:",
    ),
    (
        "engine: a folder others can read",
        "        os.mkdir(folder, 0o700)",
        "        os.mkdir(folder, 0o755)",
    ),
]


def main():
    skip = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "runs", ".venv")
    with tempfile.TemporaryDirectory(prefix="round-copy-inversions-") as tmp:
        copy = pathlib.Path(tmp) / "repo"
        shutil.copytree(str(ROOT), str(copy), ignore=skip)
        open_ = run(copy, HOOK, HOOK_INVERSIONS, TESTS)
        open_ += run(copy, COPIES, ENGINE_INVERSIONS, TESTS)
    print("%d not caught" % len(open_))
    return 1 if open_ else 0


if __name__ == "__main__":
    sys.exit(main())
