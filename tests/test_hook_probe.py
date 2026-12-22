# SPDX-License-Identifier: MIT
"""The hook probe (issue #705, step 0). It fires in every chat of every learner with the plugin,
so the rules that keep it harmless are pinned here: off, it writes and prints nothing; on, it
keeps names and byte counts and never a word of text, an id or a path; it never prints from a
hook and always exits 0."""

import json
import os
import re
import subprocess
import sys

import pytest

from conftest import ROOT

HOOKS = os.path.join(ROOT, "plugins", "clinical-cme", "hooks")
PROBE = os.path.join(HOOKS, "hook_probe.py")
SECRET = "Patient Jon Jonsson, kennitala 010101-2389, said the chest pain began at noon"


def run(tmp_path, stdin, *args, env_id=None):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
    env["TMPDIR"] = str(tmp_path)
    if env_id:
        env["CLAUDE_CODE_SESSION_ID"] = env_id
    data = stdin if isinstance(stdin, bytes) else json.dumps(stdin).encode()
    return subprocess.run(
        [sys.executable, "-I", "-B", PROBE, *args],
        input=data,
        capture_output=True,
        env=env,
        timeout=30,
    )


def place(tmp_path):
    return tmp_path / "clinical-cme-hook-probe"


def events():
    return [
        {
            "hook_event_name": "UserPromptSubmit",
            "session_id": "sess-1",
            "transcript_path": "/home/someone/.claude/x.jsonl",
            "cwd": "/home/someone/work",
            "prompt": SECRET,
        },
        {
            "hook_event_name": "PostToolUse",
            "session_id": "sess-1",
            "tool_name": "SendUserMessage",
            "tool_input": {"message": SECRET},
            "tool_response": {"ok": True},
            "tool_use_id": "toolu_123",
        },
        {"hook_event_name": "Stop", "session_id": "sess-1", "last_assistant_message": SECRET},
        {
            "hook_event_name": "PostToolUse",
            "session_id": "sess-1",
            "agent_id": "agent-9",
            "agent_type": "clinical-cme:cme-checker",
            "tool_name": "SendMessage",
            "tool_input": {"message": SECRET, SECRET: 1},
        },
    ]


def test_off_by_default_writes_and_prints_nothing(tmp_path):
    for event in events():
        result = run(tmp_path, event)
        assert result.returncode == 0
        assert result.stdout == b"" and result.stderr == b""
    assert not place(tmp_path).exists()


def test_on_it_keeps_names_and_byte_counts_never_text(tmp_path):
    assert run(tmp_path, b"", "--on").returncode == 0
    for event in events():
        result = run(tmp_path, event, env_id="sess-1")
        assert result.returncode == 0
        assert result.stdout == b"" and result.stderr == b"", "a hook must never print"
    log = (place(tmp_path) / "log.jsonl").read_text(encoding="utf-8")
    for forbidden in (
        SECRET,
        "Jonsson",
        "010101",
        "sess-1",
        "toolu_123",
        "agent-9",
        "/home/someone",
    ):
        assert forbidden not in log
    lines = [json.loads(line) for line in log.splitlines()]
    assert [line["event"] for line in lines] == [
        "UserPromptSubmit",
        "PostToolUse",
        "Stop",
        "PostToolUse",
    ]
    secret_bytes = len(SECRET.encode())
    assert lines[0]["keys"]["prompt"] == {"bytes": secret_bytes}
    assert lines[1]["tool_name"] == "SendUserMessage"
    assert lines[1]["tool_input_keys"] == {"message": {"bytes": secret_bytes}}
    assert lines[2]["keys"]["last_assistant_message"] == {"bytes": secret_bytes}
    assert [line["session_id_is_env"] for line in lines] == [True] * 4
    assert lines[0]["from_helper"] is False
    assert lines[3]["from_helper"] is True and lines[3]["agent_type"] == "clinical-cme:cme-checker"
    # a key that is itself text is counted, never named
    assert lines[3]["tool_input_keys"]["(odd keys)"] == {"count": 1}
    report = run(tmp_path, b"", "--report")
    assert SECRET.encode() not in report.stdout and b"UserPromptSubmit" in report.stdout


def test_off_deletes_marker_and_log(tmp_path):
    run(tmp_path, b"", "--on")
    run(tmp_path, events()[0])
    assert (place(tmp_path) / "log.jsonl").exists()
    run(tmp_path, b"", "--off")
    assert not (place(tmp_path) / "on").exists() and not (place(tmp_path) / "log.jsonl").exists()
    run(tmp_path, events()[0])
    assert not (place(tmp_path) / "log.jsonl").exists()


def test_bad_input_is_silent_and_exits_zero(tmp_path):
    run(tmp_path, b"", "--on")
    for bad in (b"", b"not json", b"[1,2]", b"\xff\xfe", b"null", b'{"hook_event_name": 7}'):
        result = run(tmp_path, bad)
        assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""


def test_the_log_stops_growing(tmp_path):
    run(tmp_path, b"", "--on")
    log = place(tmp_path) / "log.jsonl"
    log.write_text("{}\n" * 500, encoding="utf-8")
    run(tmp_path, events()[0])
    assert log.read_text(encoding="utf-8").count("\n") == 500


@pytest.mark.skipif(os.name == "nt", reason="needs links and pipes")
def test_the_log_is_never_a_link_or_a_pipe_another_put_there(tmp_path):
    run(tmp_path, b"", "--on")
    log, other = place(tmp_path) / "log.jsonl", tmp_path / "other.txt"
    other.write_text("theirs\n", encoding="utf-8")
    os.symlink(str(other), str(log))
    assert run(tmp_path, events()[0]).returncode == 0
    assert other.read_text(encoding="utf-8") == "theirs\n"
    log.unlink()
    os.mkfifo(str(log))
    # a pipe is not waited for (the test's own time limit ends a run that waits)
    assert run(tmp_path, events()[0]).returncode == 0


@pytest.mark.skipif(os.name == "nt", reason="needs links")
def test_a_folder_that_is_a_link_switches_nothing_on(tmp_path):
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    (theirs / "on").write_text("", encoding="utf-8")
    os.symlink(str(theirs), str(place(tmp_path)))
    result = run(tmp_path, events()[0])
    assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""
    assert sorted(os.listdir(str(theirs))) == ["on"]
    (theirs / "on").unlink()
    assert b"not a folder of your own" in run(tmp_path, b"", "--on").stdout
    assert os.listdir(str(theirs)) == []


def test_registered_for_the_three_events_and_nothing_else():
    with open(os.path.join(HOOKS, "hooks.json"), encoding="utf-8") as fh:
        config = json.load(fh)["hooks"]
    command = 'python3 -I "${CLAUDE_PLUGIN_ROOT}/hooks/hook_probe.py"'
    for event in ("UserPromptSubmit", "Stop", "PostToolUse"):
        (entry,) = config[event]
        (hook,) = entry["hooks"]
        assert hook == {"type": "command", "command": command, "timeout": 5}
    assert "matcher" not in config["UserPromptSubmit"][0] and "matcher" not in config["Stop"][0]
    # PostToolUse only for a tool that sends a message, not every tool call
    matcher = config["PostToolUse"][0]["matcher"]
    assert re.fullmatch(matcher, "SendUserMessage") and not re.fullmatch(matcher, "Bash")
    assert all("hook_probe" not in h["command"] for e in config["PreToolUse"] for h in e["hooks"])


def test_standard_library_and_one_exit():
    with open(PROBE, encoding="utf-8") as fh:
        source = fh.read()
    assert source.startswith("# SPDX-License-Identifier: MIT\n")
    imports = set(re.findall(r"^(?:import|from) ([a-z_]+)", source, re.M))
    assert imports <= {"contextlib", "json", "os", "stat", "sys", "tempfile", "time"}
    assert not re.search(r"exit\(\s*[1-9]", source)
