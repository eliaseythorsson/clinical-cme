# SPDX-License-Identifier: MIT
"""The round's copies (issue #705, ADR 0047). The hook runs on every message of every chat of every
learner, so what keeps it harmless is pinned first: outside an open round it writes nothing, it
never prints, it always exits 0. Then the engine's side: a message is filed from its copy, exactly
as sent and at its own time, only where the copies proved right in this round; anything missing or
unclear is typed as before; and a message that went out and was never filed is found and filed.
`tests/round_copy_inversions.py` inverts each condition."""

import calendar
import json
import os
import re
import stat
import subprocess
import sys
import time
import types

import pytest

from conftest import ROOT
from test_draft_per_item import mark_only, to_marking
from test_forms import fill
from test_keys import Q_KEYS
from test_turn import ANSWERS, PROMPT, REFLECTION, Turns, at, fill_reflection, load_turn
from test_turn_case import STAGE1, authored, learner

HOOKS = os.path.join(ROOT, "plugins", "clinical-cme", "hooks")
HOOK = os.path.join(HOOKS, "round_copy.py")
SESSION = "0f8e7d6c-1111-2222-3333-444455556666"
NOTE = "<system-reminder>The user's time zone is Atlantic/Reykjavik. Sent 2026-11-01 08:10.</system-reminder>\n"
TYPED = "turn --sent"
FIRST_PIECE = "turn --sent --piece Q1"  # `then` where the final feedback is drafted (#929)
LONG = (
    "Lumbar puncture remains necessary after a normal scan once six hours have passed since the "
    "headache began, because the sensitivity of the scan falls with every hour that goes by."
)
# a final feedback that shows its pieces (#928): each question's heading with what its draft says, and
# the reflection prompt
SENT = (
    "Abbreviations: none.\n\n**Q1** Right.\n\n%s\n\n**Q2** Well reasoned.\n\n%s\n\n  kept: ≥ ⁹\n"
    % (
        LONG,
        PROMPT,
    )
)
FEEDBACK = "**Q1** Correct.\n\n%s\n\n**Q2** Well argued.\n\n%s\n" % (LONG, PROMPT)

hook = types.ModuleType("round_copy_hook")  # run from its source: no bytecode beside it
with open(HOOK, encoding="utf-8") as source:
    exec(compile(source.read(), HOOK, "exec"), hook.__dict__)


def ns(hhmm, second=0):
    t = time.strptime(at(hhmm), "%Y-%m-%dT%H:%M:%SZ")
    return (calendar.timegm(t) + second) * 10**9


def prompt(text, **more):
    return dict({"hook_event_name": "UserPromptSubmit", "prompt": text}, **more)


def sent(text, **more):
    event = {"hook_event_name": "PostToolUse", "tool_name": "SendUserMessage"}
    return dict(event, tool_input={"message": text}, **more)


def stop(text, **more):
    return dict({"hook_event_name": "Stop", "last_assistant_message": text}, **more)


# ---------------------------------------------------------------- the hook


@pytest.fixture
def chat(tmp_path):
    """A chat with a round open: the folder the engine makes, and the hook run in it."""
    root = tmp_path / "clinical-cme-round"
    folder = root / SESSION
    folder.mkdir(parents=True, mode=0o700)
    (folder / "round").write_text("/work\n")
    return root, folder


def keep(root, event, now_ns=None, session=SESSION):
    hook.keep(dict({"session_id": session}, **event), str(root), now_ns or time.time_ns())


def kept(folder):
    return [
        (p.name.split("-")[-1][:-5], json.loads(p.read_text())["text"])
        for p in sorted(folder.iterdir())
        if p.name != "round"
    ]


def program(tmp_path, data):
    env = dict(os.environ, TMPDIR=str(tmp_path))
    data = data if isinstance(data, bytes) else json.dumps(data).encode()
    argv = [sys.executable, "-I", "-B", HOOK]
    return subprocess.run(argv, input=data, capture_output=True, env=env, timeout=30)


def test_in_an_open_round_each_message_is_kept_as_it_was_sent(chat, tmp_path):
    root, folder = chat
    text = 'Two lines:\r\n  “≥ 5 mmol/L” \\n {"a": 1} ⁹ þæö \U0001f600\n\n'
    for event in (prompt(text), sent(text), stop(text)):
        r = program(tmp_path, dict(event, session_id=SESSION))
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")
    assert kept(folder) == [("learner", text), ("sent", text), ("reply", text)]
    for p in folder.iterdir():
        if p.name != "round":
            assert stat.S_IMODE(p.stat().st_mode) == 0o600
            assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", json.loads(p.read_text())["at"])


def test_outside_a_round_nothing_is_written_and_nothing_printed(tmp_path):
    for event in (prompt("private"), sent("private"), stop("private")):
        r = program(tmp_path, dict(event, session_id=SESSION))
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")
    assert list(tmp_path.iterdir()) == []


def test_another_chat_than_the_rounds_is_not_kept(chat):
    root, folder = chat
    keep(root, prompt("private"), session="another-session-1")
    beside = (
        root.parent / "beside-the-root"
    )  # a path in place of an id leads nowhere, even to a round
    beside.mkdir(mode=0o700)
    (beside / "round").write_text("/work\n")
    keep(root, prompt("private"), session="../beside-the-root")
    assert kept(beside) == []
    keep(root, prompt("private"), session=None)
    assert kept(folder) == [] and os.listdir(str(root)) == [SESSION]


def test_a_folder_without_its_marker_or_a_round_left_standing_keeps_nothing(chat):
    root, folder = chat
    old = time.time() - hook.IDLE - 60
    os.utime(str(folder / "round"), (old, old))
    keep(root, prompt("private"))
    assert kept(folder) == []
    recent = time.time() - hook.IDLE + 60
    os.utime(str(folder / "round"), (recent, recent))
    keep(root, prompt("in the round"))
    assert len(kept(folder)) == 1
    (folder / "round").unlink()
    keep(root, prompt("private"))
    assert len(kept(folder)) == 1


@pytest.mark.parametrize("which", ["root", "folder", "marker"])
def test_a_link_in_the_place_of_the_folder_or_marker_keeps_nothing(tmp_path, which):
    real = tmp_path / "real"
    (real / SESSION).mkdir(parents=True)
    (real / SESSION / "round").write_text("/work\n")
    root = tmp_path / "clinical-cme-round"
    if which == "root":
        root.symlink_to(real)
    else:
        root.mkdir()
        if which == "folder":
            (root / SESSION).symlink_to(real / SESSION)
        else:
            (root / SESSION).mkdir()
            (root / SESSION / "round").symlink_to(real / SESSION / "round")
    keep(root, prompt("private"))
    assert [p.name for p in tmp_path.rglob("*.json")] == []


def test_another_users_folder_keeps_nothing(chat, monkeypatch):
    root, folder = chat
    monkeypatch.setattr(hook.os, "getuid", lambda: os.stat(str(root)).st_uid + 1)
    keep(root, prompt("private"))
    assert kept(folder) == []


def test_a_helpers_call_another_tool_and_another_event_are_not_kept(chat):
    root, folder = chat
    keep(root, sent("to a helper", agent_id="a1"))
    keep(root, stop("a helper's end", agent_id="a1"))
    keep(root, sent("to another agent", tool_name="SendMessage"))
    keep(root, dict(prompt("x"), hook_event_name="SessionStart"))
    assert kept(folder) == []


def test_a_text_that_cannot_be_kept_is_marked_missing_and_the_number_of_files_is_bounded(chat):
    root, folder = chat
    keep(root, sent("x" * (hook.MAX_TEXT + 1)))
    keep(root, dict(sent("x"), tool_input="odd"))
    keep(root, {"hook_event_name": "UserPromptSubmit"})
    assert kept(folder) == [("sent", None), ("sent", None), ("learner", None)]
    for _ in range(hook.MAX_FILES + 5):
        keep(root, sent("again"))
    assert len(os.listdir(str(folder))) == hook.MAX_FILES + 1


@pytest.mark.parametrize("data", [b"", b"not json", b"[1]", b"null", b'{"a": "\xff"}', b"{}"])
def test_bad_input_ends_in_silence(chat, tmp_path, data):
    r = program(tmp_path, data)
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")


def test_a_fault_while_writing_ends_in_silence(chat, tmp_path):
    root, folder = chat
    folder.chmod(0o500)
    try:
        r = program(tmp_path, dict(prompt("x"), session_id=SESSION))
    finally:
        folder.chmod(0o700)
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")


def test_hooks_json_registers_it_for_the_three_events_and_only_the_send_tool():
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as fh:
        config = json.load(fh)["hooks"]
    for event in ("UserPromptSubmit", "PostToolUse", "Stop"):
        (entry,) = config[event]
        (h,) = entry["hooks"]
        assert h["command"] == 'python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/round_copy.py" || true'
        assert h["type"] == "command" and h["timeout"] <= 10
        assert entry.get("matcher") == (hook.SEND_TOOL if event == "PostToolUse" else None)


def test_it_is_standard_library_and_has_one_exit():
    with open(HOOK, encoding="utf-8") as fh:
        source = fh.read()
    imports = set(re.findall(r"^(?:import|from) ([a-z_]+)", source, re.M))
    assert imports <= {"json", "os", "re", "stat", "sys", "time"}
    assert not re.search(r"exit\(\s*[1-9]", source) and "print(" not in source


# ---------------------------------------------------------------- the app's note


COPIES = load_turn().COPIES


@pytest.mark.parametrize(
    "text",
    [
        "1. B sure\n2. lumbar puncture",
        "\n  indented, with a blank line first\n\n",
        "eGFR < 60 and K > 5.5, at 08:10",
        "<3 thanks",
    ],
)
def test_the_apps_note_is_taken_off_and_not_a_character_the_learner_wrote(text):
    assert COPIES.written(NOTE + text) == text
    assert COPIES.written(NOTE.replace("reminder>The", 'reminder id="a1">The') + text) == text
    assert COPIES.written(text) == text  # an app that puts no note before it


@pytest.mark.parametrize(
    "raw",
    [
        NOTE,  # nothing written
        NOTE + NOTE + "twice",
        "B sure\n" + NOTE,  # not at the start
        NOTE.replace("08:10", "today") + "a note without a clock time",
        NOTE.replace("Sent", "x" * 400) + "a long note",
        NOTE.replace("</system-reminder>", "") + "never closed",
        NOTE + "<uploaded_files>a.pdf</uploaded_files>\nsee the file",
        "<task-notification>done</task-notification>",
        "",
        None,
    ],
)
def test_a_prompt_that_is_not_plainly_note_and_words_is_typed(raw):
    assert COPIES.written(raw) is None


def block(tag, length, place, clock=False):
    return {"tag": tag, "length": length, "place": place, "clock": clock}


INNER = len(NOTE) - len("<system-reminder></system-reminder>\n")


@pytest.mark.parametrize(
    "raw, each",
    [
        (
            NOTE + "<note>x</note>\nB <file-list>a.pdf</file-list> sure\n" + NOTE,
            [
                block("system-reminder", INNER, "before", True),
                block("note", 1, "before"),
                block("file-list", 5, "inside"),
                block("system-reminder", INNER, "after", True),
            ],
        ),
        (NOTE, [block("system-reminder", INNER, "alone", True)]),
        ("B sure <jonsson> yes", [block(None, 0, "inside")]),  # typed, perhaps: never named
        ("B sure </jonsson>", [block(None, 0, "after")]),
        (
            "<Anna id='08:10'>12</Anna>B <anna1>3</anna1>",
            [block(None, 2, "before"), block(None, 1, "after")],
        ),
        ("<outer>a<inner>bc</inner></outer> B", [block("outer", 25 - 7, "before")]),
    ],
)
def test_the_form_of_the_apps_notes_is_told_without_a_word_of_them(raw, each):
    assert COPIES.written(raw) is None
    assert COPIES.shape(raw) == {"blocks": len(each), "each": each}


def test_the_form_of_very_many_blocks_is_bounded_and_none_without_a_block():
    told = COPIES.shape("<note>x</note>" * 5000)
    assert told["blocks"] == 5000 and len(told["each"]) == 20
    assert COPIES.shape("words") is None and COPIES.shape(None) is None


# ---------------------------------------------------------------- the round


class Chat:
    """The hook's side of a round played through `turn`: what the app hands it, at a given time."""

    def __init__(self, temp):
        self.root = str(temp / "clinical-cme-round")
        self.folder = os.path.join(self.root, SESSION)
        self.n = 0

    def give(self, event, hhmm):
        self.n += 1
        hook.keep(dict(event, session_id=SESSION), self.root, ns(hhmm, self.n % 50))

    def learner(self, text, hhmm, note=NOTE):
        self.give(prompt(note + text), hhmm)

    def sent(self, text, hhmm):
        self.give(sent(text), hhmm)

    def stop(self, hhmm, text="Answer when ready."):
        self.give(stop(text), hhmm)

    def names(self):
        return sorted(n for n in os.listdir(self.folder) if n != "round")


@pytest.fixture
def chatting(tmp_path_factory, monkeypatch):
    temp = tmp_path_factory.mktemp("temp")  # not in tmp_path, which a learner's setup empties
    monkeypatch.setenv("TMPDIR", str(temp))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    return Chat(temp)


@pytest.fixture
def t(tmp_path, chatting):
    return Turns(tmp_path).setup()


def stamps(t):
    return {e["what"]: e["at"] for e in t.read_json("times.json")["stamps"]}


def copies(t):
    return t.read_json("times.json").get("copies") or {}


def log(t, name):
    with open(t.p(name), encoding="utf-8", newline="") as fh:
        return fh.read()


def first(t, chat, copy=True):
    """The first message out and filed (`--printed`), the hook's copy with the opening lines."""
    begun = t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    out = t.turn("--at", at("08:01"))
    if copy:
        opening = "\n\n".join(s["line"] for s in begun["next"]["say"])
        chat.sent(opening + "\n\n" + out["next"]["present"], "08:02")
    filed = t.turn("--sent", "--printed", input="")
    chat.stop("08:03")
    return filed


def to_feedback(t, chat, copy=True, kit=True):
    """Played on to the final feedback's draft, the first answer typed. `kit`: the draft holds a
    finished block, by which the feedback is known."""
    first(t, chat, copy)
    if kit:
        t.write("kit_questions.md", "<!-- block: Q1 model -->\n%s\n<!-- /block -->\n" % LONG)
    if copy:
        chat.learner(ANSWERS, "08:10")
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    return t.turn()


def test_a_round_proves_its_copies_and_then_types_nothing_more(t, chatting):
    filed = first(t, chatting)
    assert stamps(t)["sent:questions"].startswith("2026-11-01T08:02:")
    assert copies(t) == {"same": ["sent"]}
    assert "file" not in filed["next"]  # the learner's copies are not proved yet
    chatting.learner(ANSWERS, "08:10")
    t.turn("--label", "answer", input=ANSWERS)
    assert stamps(t)["answer:questions"].startswith("2026-11-01T08:10:")
    assert copies(t) == {"same": ["learner", "sent"], "typed": 1}
    t.write("round.json", fill(t.read_json("round.json")))
    t.write("kit_questions.md", "<!-- block: Q1 model -->\n%s\n<!-- /block -->\n" % LONG)
    assert t.turn()["next"]["then"] == FIRST_PIECE + " --as-sent"
    chatting.sent(SENT, "08:14")
    out = t.turn("--sent", "--as-sent")
    copied = out["next"]["copied"]  # shown, so that the examiner sees what was filed
    assert copied["words"] == len(SENT.split()) and copied["ends"].endswith("kept: ≥ ⁹")
    assert out["phase"] == "saving"
    assert log(t, "feedback.md") == SENT
    assert stamps(t)["sent:feedback"].startswith("2026-11-01T08:14:")
    chatting.stop("08:15")
    saved = t.turn("--at", at("08:16"))
    assert saved["next"]["file"].startswith("turn --label <label> --as-sent, for one message")
    chatting.learner(REFLECTION, "08:20")
    assert t.turn("--label", "reflection", "--as-sent")["filed"] == "reflection:reflection"
    assert REFLECTION in log(t, "answers.md") and "system-reminder" not in log(t, "answers.md")
    assert stamps(t)["answer:reflection"].startswith("2026-11-01T08:20:")
    fill_reflection(t)
    t.turn("--at", at("08:21"))
    chatting.sent("Saved: S0001, score 5.", "08:22")
    assert t.turn("--sent", "--as-sent")["filed"] == "sent:close"
    assert copies(t)["as_sent"] == 3
    assert os.listdir(chatting.root) == []  # the round is closed: nothing more is kept
    chatting.learner("something private", "08:30")
    assert os.listdir(chatting.root) == []
    timing = t.read_json("publish", "data", "state.json")["sessions"][-1]["timing"]
    assert 3.5 <= timing["waiting"] <= 7  # 08:10 to 08:14, and the start


def test_without_the_hook_or_a_session_id_the_round_is_typed_as_before(t, chatting, monkeypatch):
    drafted = to_feedback(t, chatting, copy=False)
    assert drafted["next"]["then"] == FIRST_PIECE and copies(t) == {"typed": 1}
    r = t.turn("--sent", "--as-sent", ok=False)
    assert (
        r.returncode == 2
        and "standard input" in r.stdout
        and not os.path.exists(t.p("feedback.md"))
    )
    assert t.turn("--sent", input=FEEDBACK)["phase"] == "saving"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    assert t.turn()["ok"]


def test_a_copy_is_not_filed_before_one_was_proved_in_this_round(t, chatting):
    to_feedback(t, chatting, copy=False)
    chatting.sent(FEEDBACK, "08:14")
    r = t.turn("--sent", "--as-sent", ok=False)
    assert "compared" in r.stdout and not os.path.exists(t.p("feedback.md"))
    t.turn("--sent", input=FEEDBACK)  # typed: the same words, so the copies are trusted from here
    assert copies(t)["same"] == ["sent"]


def test_a_missing_copy_is_refused_and_the_round_goes_back_to_typing(t, chatting):
    to_feedback(t, chatting)
    r = t.turn("--sent", "--as-sent", ok=False)
    assert r.returncode == 2 and "no copy" in r.stdout and "`turn --sent`" in r.stdout
    assert not os.path.exists(t.p("feedback.md")) and copies(t)["same"] == ["learner"]
    assert t.turn()["next"]["then"] == FIRST_PIECE
    t.turn("--sent", input=FEEDBACK)
    assert log(t, "feedback.md") == FEEDBACK


def test_two_messages_in_one_turn_a_damaged_copy_and_one_too_long_are_refused(t, chatting):
    to_feedback(t, chatting)
    chatting.sent("One moment.", "08:13")
    chatting.sent(FEEDBACK, "08:14")
    assert "2 messages" in t.turn("--sent", "--as-sent", ok=False).stdout
    assert len(chatting.names()) >= 2  # refused: nothing is thrown away
    t.turn("--sent", input=FEEDBACK)
    chatting.learner(REFLECTION, "08:20")
    with open(os.path.join(chatting.folder, chatting.names()[-1]), "w") as fh:
        fh.write('{"at": "2026-11-01T08:20:')
    t.turn()
    r = t.turn("--label", "reflection", "--as-sent", ok=False)
    assert "not whole" in r.stdout
    assert t.turn("--label", "reflection", input=REFLECTION)["phase"] == "closing"


def test_a_copy_of_an_earlier_turn_is_never_taken_for_this_turns(t, chatting):
    to_feedback(t, chatting)
    t.turn("--sent", input=FEEDBACK)
    t.turn()
    chatting.learner("thanks, one moment", "08:16")  # answered, never labelled
    chatting.stop("08:17", "Take your time.")
    r = t.turn("--label", "reflection", "--as-sent", ok=False)  # its own copy did not come
    assert "no copy" in r.stdout and "one moment" not in log(t, "answers.md")


def test_a_typed_text_that_differs_is_filed_as_typed_and_proves_nothing(t, chatting):
    first(t, chatting)
    chatting.learner(ANSWERS + "\nmy kennitala is 010101-2389", "08:10")
    typed = ANSWERS + "\n[removed: identifiable information]"
    t.turn("--label", "answer", input=typed)
    assert typed in log(t, "answers.md") and "010101" not in log(t, "answers.md")
    assert copies(t)["same"] == ["sent"]
    assert not any("learner" in n for n in chatting.names())  # the copy is gone with the filing


def test_a_draft_with_nothing_to_know_the_feedback_by_is_typed(t, chatting):
    out = to_feedback(t, chatting, kit=False)
    assert out["next"]["then"] == FIRST_PIECE
    chatting.sent("One moment, I am checking.", "08:14")
    r = t.turn("--sent", "--as-sent", ok=False)
    assert "does not read as" in r.stdout and not os.path.exists(t.p("feedback.md"))


def test_the_only_copy_waiting_is_not_filed_when_it_is_another_message(t, chatting):
    assert to_feedback(t, chatting)["next"]["then"] == FIRST_PIECE + " --as-sent"
    chatting.sent(
        "One moment, I am checking one more source before I write this up for you.", "08:14"
    )
    r = t.turn("--sent", "--as-sent", ok=False)
    assert "does not read as" in r.stdout and not os.path.exists(t.p("feedback.md"))


def test_a_second_message_of_the_learners_is_never_left_out_without_a_word(t, chatting):
    to_feedback(t, chatting)
    t.turn("--sent", input=FEEDBACK)
    t.turn()
    chatting.learner("And one thing on Q2.", "08:16")  # while the examiner works
    chatting.stop("08:17")
    chatting.learner(REFLECTION, "08:20")
    r = t.turn("--label", "reflection", "--as-sent", ok=False)
    assert "2 messages" in r.stdout and REFLECTION not in log(t, "answers.md")
    out = t.turn("--label", "reflection", input=REFLECTION)
    assert "2 messages of the learner's were kept" in out["next"]["fix"][0]
    assert not any("learner" in n for n in chatting.names())


def test_a_message_refused_for_the_apps_notes_leaves_their_form_and_the_close_prints_it(
    t, chatting
):
    to_feedback(t, chatting)
    t.turn("--sent", input=FEEDBACK)
    t.turn()
    chatting.learner(REFLECTION, "08:20", note=NOTE + "<attached>secret.pdf</attached>\n")
    r = t.turn("--label", "reflection", "--as-sent", ok=False)
    assert "the copy is not whole, or holds more than the message. Nothing was filed" in r.stdout
    assert "attached" not in r.stdout
    form = {
        "blocks": 2,
        "each": [
            block("system-reminder", INNER, "before", True),
            block("attached", 10, "before"),
        ],
    }
    assert copies(t)["notes"] == [form]
    t.turn("--label", "reflection", input=REFLECTION)
    assert copies(t)["notes"] == [form]  # kept when the next message is counted
    fill_reflection(t)
    closed = t.turn("--at", at("08:21"))
    assert closed["next"]["result"]["app_notes"] == (
        "tagged blocks in a message that was typed for them, form only: 2 (system-reminder, %d "
        "characters, before, a clock time; attached, 10 characters, before, no clock time)" % INNER
    )
    assert "app_notes" not in json.dumps(closed["next"].get("say") or [])
    assert "secret" not in log(t, "times.json")
    usage = t.read_json("publish", "data", "state.json")["sessions"][-1]["usage"]
    assert set(usage["engine"]["copies"]) <= {"as_sent", "typed", "mended"}  # an older engine's


def test_a_copy_refused_for_another_reason_leaves_no_form(t, chatting):
    to_feedback(t, chatting)
    t.turn("--sent", "--as-sent", ok=False)
    assert "notes" not in copies(t)
    t.turn("--sent", input=FEEDBACK)
    closing = t.turn()
    assert "app_notes" not in json.dumps(closing)


def test_two_messages_typed_together_are_filed_without_a_warning(t, chatting):
    to_feedback(t, chatting)
    t.turn("--sent", input=FEEDBACK)
    t.turn()
    chatting.learner("One more thing.", "08:19")
    chatting.learner(REFLECTION, "08:20")
    out = t.turn("--label", "reflection", input="One more thing.\n\n" + REFLECTION)
    assert not any("were kept" in x for x in out["next"].get("fix") or [])


@pytest.mark.parametrize(
    "bad", [5, [], {"same": 7, "typed": "x"}, {"same": [1], "typed": None}, {"notes": 3}]
)
def test_damaged_counts_in_the_rounds_times_stop_nothing(t, chatting, bad):
    to_feedback(t, chatting)
    doc = t.read_json("times.json")
    doc["copies"] = bad
    t.write("times.json", doc)
    assert t.turn("--sent", input=FEEDBACK)["phase"] == "saving"
    assert copies(t) == {"typed": 1}


@pytest.mark.parametrize("store", ["missing", "empty"])
def test_a_start_that_fails_opens_nothing(t, chatting, tmp_path, store):
    folder = tmp_path / store
    if store == "empty":
        folder.mkdir()
    assert t.turn("--store", str(folder), ok=False).returncode == 2
    chatting.learner("something private", "08:30")
    assert not os.path.exists(chatting.root)


def test_the_first_message_in_two_is_known_and_a_changed_one_proves_nothing(t, chatting):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    text = t.turn("--at", at("08:01"))["next"]["present"]
    half = text.rindex("\n")
    chatting.sent("Welcome.\n\n" + text[:half], "08:02")
    chatting.sent(text[half:], "08:03")
    t.turn("--sent", "--printed", input="")
    assert copies(t) == {"same": ["sent"]}
    assert stamps(t)["sent:questions"].startswith("2026-11-01T08:03:")


def test_a_first_message_changed_from_what_was_printed_proves_nothing(t, chatting):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    text = t.turn("--at", at("08:01"))["next"]["present"]
    chatting.sent(text[:-20], "08:02")
    t.turn("--sent", "--printed", input="")
    assert copies(t) == {}


def test_as_sent_goes_with_a_label_or_sent_only(t, chatting):
    to_feedback(t, chatting)
    for argv in (["--as-sent"], ["--sent", "--printed", "--as-sent"]):
        assert t.turn(*argv, input="", ok=False).returncode == 2


def test_a_new_round_begins_with_no_copy_of_the_chat_before_and_old_rounds_are_removed(
    tmp_path, chatting
):
    os.makedirs(chatting.folder)
    for name in ("round", "%020d-1-learner.json" % 5):
        with open(os.path.join(chatting.folder, name), "w") as fh:
            fh.write("/elsewhere\n")
    old, recent = (os.path.join(chatting.root, "session-" + n) for n in ("older", "recent"))
    for folder, age in ((old, 3 * 24 * 3600), (recent, 3600)):
        os.mkdir(folder)
        with open(os.path.join(folder, "round"), "w") as fh:
            fh.write("/another\n")
        when = time.time() - age
        os.utime(os.path.join(folder, "round"), (when, when))
    t = Turns(tmp_path).setup()
    t.begin("--at", at("08:00"))
    assert chatting.names() == [] and not os.path.exists(old) and os.path.exists(recent)
    assert stat.S_IMODE(os.stat(chatting.folder).st_mode) == 0o700
    with open(os.path.join(chatting.folder, "round")) as fh:
        assert fh.read().strip() == os.path.realpath(t.path)


def test_a_folder_that_is_a_link_stops_the_copies_and_never_the_round(tmp_path, chatting):
    elsewhere = chatting.root + "-elsewhere"
    os.mkdir(elsewhere)
    os.symlink(elsewhere, chatting.root)
    t = Turns(tmp_path).setup()
    assert t.begin("--at", at("08:00"))["ok"]
    assert os.listdir(elsewhere) == []


def test_a_round_ended_with_nothing_to_record_keeps_nothing_more(t, chatting):
    first(t, chatting)
    chatting.learner("I have to stop here", "08:05")
    assert t.turn("--label", "end-round", input="I have to stop here")["phase"] == "ended"
    assert os.listdir(chatting.root) == []


@pytest.mark.parametrize("over", ["closed", "ended"])
def test_a_sent_too_many_does_not_open_a_round_that_is_over(t, chatting, over):
    if over == "ended":
        first(t, chatting)
        t.turn("--label", "end-round", input="I have to stop here")
    else:
        to_feedback(t, chatting)
        t.turn("--sent", input=SENT)
        t.turn("--at", at("08:16"))
        t.turn("--label", "reflection", input=REFLECTION)
        fill_reflection(t)
        t.turn("--at", at("08:21"))
        t.turn("--sent", input="Saved: S0001, score 5.")
    assert os.listdir(chatting.root) == []
    r = t.turn("--sent", input="Goodbye.", ok=False)
    assert r.returncode == 2 and "nothing is waiting to be sent" in r.stdout
    chatting.learner("something private", "08:30")
    assert os.listdir(chatting.root) == []


# ---------------------------------------------------------------- sent, and never filed


def written_feedback(t, name="draft.md"):
    """A feedback as the examiner sends it: the draft's finished blocks, its live parts written."""
    text = re.sub(r"<!--.*?-->\n?", "", log(t, name), flags=re.S)
    return re.sub(r"\[live:.*?\]", "Written live for this answer.", text, flags=re.S).strip()


@pytest.fixture
def cased(tmp_path, chatting):
    return learner(tmp_path, "questions_one_step")


def to_case_draft(t, chat):
    """A round with a case, its first item's draft written: (the draft's own text, as sent)."""
    to_marking(t)
    mark_only(t, "Q2")
    t.turn("--at", at("08:11"))
    return written_feedback(t, os.path.join("draft_items", "Q2.md"))


def drafted_with_text(t, chat, name="draft.md"):
    """The draft given a finished block, as a kit gives it (the made-up author here writes none)."""
    text = log(t, name) + "\n<!-- block: Q2 missed -->\n%s\n<!-- /block -->\n" % LONG
    with open(t.p(name), "w", encoding="utf-8") as fh:
        fh.write(text)
    text = "**Q2** Well argued, with one point left.\n\n" + LONG + "\n\nHow comfortable are you?"
    return "**Q1** Right.\n\n" + text if name == "draft.md" else text


def test_a_round_that_ended_between_the_reply_and_the_filing_is_mended(t, chatting):
    """The issue's own test: the final feedback went out, the chat ended before it was filed, and the
    learner comes back with the reflection."""
    to_feedback(t, chatting)
    feedback = drafted_with_text(t, chatting)
    chatting.sent(feedback, "08:14")
    chatting.stop("08:15")
    chatting.learner(REFLECTION, "09:30")
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)
    assert r.returncode == 2 and "never filed" in r.stdout and "Run `turn`" in r.stdout
    assert log(t, "feedback.md") == feedback  # whole, as sent, though the label had to wait
    assert stamps(t)["sent:feedback"].startswith("2026-11-01T08:14:")
    assert copies(t)["mended"] == 1
    assert REFLECTION not in log(t, "answers.md")
    assert not any("sent" in n for n in chatting.names())  # filed: gone, the refusal or not
    t.turn("--at", at("09:31"))
    assert t.turn("--label", "reflection", "--as-sent")["phase"] == "closing"


def test_a_feedback_sent_as_the_turns_last_message_is_mended_by_turn_alone(t, chatting):
    to_feedback(t, chatting)
    feedback = drafted_with_text(t, chatting)
    chatting.stop("08:14", feedback)
    out = t.turn()
    assert out["phase"] == "saving" and "never filed" in out["next"]["fix"][0]
    assert out["next"]["mark"] and out["next"]["then"] == "turn"  # the form first, then the save
    assert log(t, "feedback.md") == feedback
    assert not (t.read_json("work.json").get("saved") or {}).get("session")


def test_a_text_kept_twice_is_filed_once(t, chatting):
    """The same feedback as the send tool was given it and as the turn's last message."""
    to_feedback(t, chatting)
    feedback = drafted_with_text(t, chatting)
    chatting.sent(feedback, "08:14")
    chatting.stop("08:15", feedback + "\n")
    out = t.turn()
    assert out["phase"] == "saving" and log(t, "feedback.md") == feedback
    assert stamps(t)["sent:feedback"].startswith("2026-11-01T08:14:")
    assert "other message" not in out["next"]["fix"][0]
    assert not any("sent" in n or "reply" in n for n in chatting.names())


def test_a_message_that_is_not_the_feedback_is_not_filed_as_it_and_the_gap_is_named(t, chatting):
    to_feedback(t, chatting)
    drafted_with_text(t, chatting)
    chatting.sent("I am checking one source; " * 12, "08:14")
    chatting.stop("08:15")
    chatting.learner("take your time", "08:16")
    out = t.turn("--label", "notes", input="take your time")
    assert out["phase"] == "feedback" and not os.path.exists(t.p("feedback.md"))
    fix = out["next"]["fix"]
    assert "are not filed: 2026-11-01T08:14:" in fix[0] and "not filed as sent" in fix[1]
    assert any("sent" in n for n in chatting.names())  # it may be part of it: kept
    # and `--as-sent` does not take it either
    chatting.sent(
        "Still checking, with yet another line of many quite ordinary words here.", "08:17"
    )
    assert "2 messages" in t.turn("--sent", "--as-sent", ok=False).stdout


def test_without_a_copy_the_step_says_that_the_feedback_is_not_filed(t, chatting):
    to_feedback(t, chatting, copy=False)
    r = t.turn("--label", "reflection", input=REFLECTION, ok=False)
    assert "the final feedback is not filed as sent" in r.stdout and "`turn --sent`" in r.stdout


def test_a_piece_sent_and_not_filed_is_mended_and_the_next_item_follows(cased, chatting):
    t = cased
    to_case_draft(t, chatting)
    name = os.path.join("draft_items", "Q2.md")
    piece = drafted_with_text(t, chatting, name)
    chatting.sent(piece, "08:12")
    chatting.stop("08:13")
    out = t.turn()
    assert out["phase"] == "marking" and "never filed" in out["next"]["fix"][0]
    assert out["next"]["mark"]["what"].startswith("Q1's marks")
    assert log(t, "feedback_questions.md").strip() == piece.strip()
    stamp = next(
        e for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:questions_feedback"
    )
    assert stamp["at"].startswith("2026-11-01T08:12:") and stamp["open"] and stamp["pieces"] == 1
    assert t.turn()["next"].get("fix") != out["next"]["fix"]  # once


def test_the_whole_feedback_sent_too_early_stops_no_step(cased, chatting):
    """The review's case: one item drafted, the examiner sends both and "The case follows."."""
    t = cased
    to_case_draft(t, chatting)
    piece = drafted_with_text(t, chatting, os.path.join("draft_items", "Q2.md"))
    chatting.sent(piece + "\n\nThe case follows.", "08:12")
    chatting.stop("08:13")
    out = t.turn()
    assert out["phase"] == "marking" and "never filed" in out["next"]["fix"][0]
    assert piece in log(t, "feedback_questions.md")
    assert t.turn("--label", "notes", input="a remark")["filed"] == "notes:notes"


@pytest.mark.parametrize("fault", ["die", "raise"])
def test_a_mend_that_fails_stops_neither_turn_nor_a_label(t, chatting, fault):
    """A copy that `turn --sent` refuses is set aside and named, and the learner's message is filed."""
    turn = load_turn()

    class Refused(Exception):
        pass

    def refuse(*_):
        raise Refused if fault == "die" else SystemExit(2)

    to_feedback(t, chatting)
    chatting.sent(SENT, "08:14")
    from examples import cme as E

    args = types.SimpleNamespace(work=t.path, sent=False, label="notes", at=None, piece=False)
    ph = turn.read_phase(E, t.path)
    turn.COPIES.T.__dict__["turn_sent"] = refuse
    ph, message, state = turn.COPIES.before(E, args, ph, "a remark")
    assert message == "a remark" and ph["phase"] == "feedback"
    nxt = {}
    turn.COPIES.after(E, args, ph, nxt, state)
    assert "could not be filed" in nxt["fix"][0]
    assert any(n.endswith(".aside") for n in chatting.names())
    assert t.turn("--label", "notes", input="a remark")["filed"] == "notes:notes"  # not again
    assert "could not be filed" not in json.dumps(t.turn())


def test_the_questions_feedback_and_the_case_in_one_message_are_mended_without_the_case(
    cased, chatting
):
    t = cased
    to_marking(t)
    mark_only(t, "Q1", "Q2")
    case = t.turn("--at", at("08:11"))["next"]["present"]
    feedback = drafted_with_text(t, chatting, "draft_questions.md") + "\n\nThe case follows."
    chatting.stop("08:14", feedback + "\n\n" + case)
    chatting.learner("Final answer: refer.", "08:30")
    out = t.turn("--label", "answer", input="Final answer: refer.")
    assert out["filed"] == "answer:case" and "never filed" in out["next"]["fix"][0]
    assert log(t, "feedback_questions.md") == feedback + "\n"
    assert stamps(t)["sent:questions_feedback"].startswith("2026-11-01T08:14:")


def test_stage_2_sent_and_not_filed_is_mended_from_the_bank(tmp_path, chatting):
    t = learner(tmp_path, "case_only")
    t.begin("--at", at("08:00"))
    for name, text in authored(t).items():
        t.write(name, text)
    t.turn("--at", at("08:01"))
    t.turn("--sent", "--printed", "--at", at("08:02"), input="")
    out = t.turn("--label", "answer", "--at", at("08:10"), input=STAGE1)
    assert out["phase"] == "stage2"
    bank = out["next"]["bank"]
    chatting.sent(bank, "08:12")
    chatting.stop("08:13")
    chatting.learner("Diagnosis: the leading one.", "08:20")
    out = t.turn("--label", "answer", input="Diagnosis: the leading one.")
    assert out["filed"] == "answer:final" and log(t, "stage2.md") == bank
    assert stamps(t)["sent:stage2"].startswith("2026-11-01T08:12:")


def test_a_dispute_is_filed_from_its_copy_and_the_reply_is_typed(t, chatting):
    to_feedback(t, chatting)
    chatting.sent(SENT, "08:14")
    t.turn("--sent", "--as-sent")
    chatting.stop("08:15")
    t.turn()
    chatting.learner("I disagree on Q2.", "08:16")
    out = t.turn("--label", "dispute", "--as-sent")
    assert out["next"]["then"] == TYPED  # nothing tells a reply from another message
    chatting.sent("You are right on Q2: corrected.", "08:17")
    assert "always typed" in t.turn("--sent", "--as-sent", ok=False).stdout
    reply = t.turn("--sent", input="You are right on Q2: corrected.")
    assert reply["filed"] == "sent:dispute"
    text = log(t, "answers.md")
    assert "I disagree on Q2." in text and "You are right on Q2: corrected." in text
