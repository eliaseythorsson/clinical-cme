# SPDX-License-Identifier: MIT
"""The hook probe (issue #705, step 0): a live test of whether a plugin's `UserPromptSubmit`,
`PostToolUse` and `Stop` hooks fire in a chat, and what they carry. Python 3.8+, standard
library only, importing nothing from the engine. Temporary: it is removed once #705 is decided.

#705 proposes that hooks file what the learner wrote and what was sent, so that no message is
typed a second time for the log. That rests on facts no document settles for an app chat, so
this probe records them, and nothing else:

- the event's name, the names of the keys it carried (top level, and under `tool_input`), and
  for each key that holds text **only its length in bytes**;
- the tool's name on `PostToolUse` (which tool sends a message in the middle of a turn);
- whether the call came from a helper (`agent_id` present) and its `agent_type`;
- whether the hook's `session_id` equals the `CLAUDE_CODE_SESSION_ID` of its own environment
  (true or false, never either id);
- the time the hook took, in milliseconds.

**It never keeps a word of any message or prompt**, and never an id or a path. It is off unless
switched on, and when off it reads nothing beyond the marker's existence and writes nothing.

- **Off (the default, every learner's chat):** the marker `<temp>/clinical-cme-hook-probe/on`
  does not exist: exit 0, nothing printed, nothing written.
- **On:** one line is appended to `<temp>/clinical-cme-hook-probe/log.jsonl` per event.
- **Never prints, always exits 0:** plain output of a `UserPromptSubmit` hook would reach the
  model, and a hook that fails must never block a prompt or a tool call. Any fault ends in
  silence.

Commands, for the one who runs the test (`docs/hook-probe.md`):

    python3 hook_probe.py --on       # create the marker; the probe records from now
    python3 hook_probe.py --report   # print the recorded lines (names and counts only)
    python3 hook_probe.py --off      # delete the marker and the log
"""

import contextlib
import json
import os
import stat
import sys
import tempfile
import time

PLACE = os.path.join(tempfile.gettempdir(), "clinical-cme-hook-probe")
MARKER = os.path.join(PLACE, "on")
LOG = os.path.join(PLACE, "log.jsonl")
MAX_LINES = 500  # a forgotten probe stops growing
MAX_KEYS = 40


def own_place():
    """Whether the probe's folder is a folder, no link to one, and this user's: in a shared
    folder for temporary files another could have made it."""
    try:
        info = os.lstat(PLACE)
    except OSError:
        return False
    return (
        stat.S_ISDIR(info.st_mode) and getattr(os, "getuid", lambda: info.st_uid)() == info.st_uid
    )


def shape(value):
    """What may be kept of one value: its type, and for text only its length in bytes."""
    if isinstance(value, str):
        return {"bytes": len(value.encode("utf-8", "replace"))}
    if isinstance(value, bool) or value is None:
        return {"type": type(value).__name__}
    if isinstance(value, (int, float)):
        return {"type": "number"}
    if isinstance(value, dict):
        return {"type": "object", "keys": len(value)}
    if isinstance(value, list):
        return {"type": "list", "items": len(value)}
    return {"type": "other"}


def keys_of(mapping):
    """Each key name with the shape of its value. Key names are the schema's, never content;
    a key that is not a short plain name is counted, not named."""
    out = {}
    odd = 0
    for key in list(mapping)[:MAX_KEYS]:
        if isinstance(key, str) and 0 < len(key) <= 40 and key.replace("_", "").isalnum():
            out[key] = shape(mapping[key])
        else:
            odd += 1
    if odd:
        out["(odd keys)"] = {"count": odd}
    return out


def record(event, started):
    """The one line kept for one event: names and counts only."""
    line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    name = event.get("hook_event_name")
    line["event"] = name if isinstance(name, str) and name.isalnum() else "?"
    line["keys"] = keys_of(event)
    tool_input = event.get("tool_input")
    if isinstance(tool_input, dict):
        line["tool_input_keys"] = keys_of(tool_input)
    tool = event.get("tool_name")
    if isinstance(tool, str) and len(tool) <= 80:
        line["tool_name"] = tool
    line["from_helper"] = "agent_id" in event
    agent_type = event.get("agent_type")
    if isinstance(agent_type, str) and len(agent_type) <= 80:
        line["agent_type"] = agent_type
    env_id = os.environ.get("CLAUDE_CODE_SESSION_ID")
    line["session_id_is_env"] = None if not env_id else event.get("session_id") == env_id
    line["ms"] = round((time.monotonic() - started) * 1000, 1)
    return line


def hook():
    started = time.monotonic()
    if not own_place() or not os.path.exists(MARKER):
        return
    # the folder for temporary files may be shared: never through a link another put there, nor
    # into a pipe, which would hold up the prompt
    flags = os.O_RDWR | os.O_APPEND | os.O_CREAT
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with open(os.open(LOG, flags, 0o600), "a+", encoding="utf-8") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            return
        fh.seek(0)
        if sum(1 for _ in fh) >= MAX_LINES:
            return
        event = json.loads(sys.stdin.read() or "null")
        if not isinstance(event, dict):
            return
        fh.write(json.dumps(record(event, started), sort_keys=True) + "\n")


def command(arg):
    if arg == "--on":
        if not os.path.lexists(PLACE):
            os.makedirs(PLACE, mode=0o700)
        if not own_place():
            print("hook probe not switched on:", PLACE, "is not a folder of your own")
            return
        open(MARKER, "w").close()
        print("hook probe on: recording event names, key names and byte counts to", LOG)
    elif arg == "--off":
        for path in (MARKER, LOG):
            if os.path.exists(path):
                os.remove(path)
        print("hook probe off; its log is deleted")
    elif arg == "--report":
        if not os.path.exists(LOG):
            print("no events recorded (probe on: %s)" % os.path.exists(MARKER))
            return
        with open(LOG, encoding="utf-8") as fh:
            sys.stdout.write(fh.read())
    else:
        print("usage: hook_probe.py --on | --report | --off")


def main(argv):
    if len(argv) > 1:
        command(argv[1])
        return
    with contextlib.suppress(Exception):  # a probe's fault must never block a prompt or a call
        hook()


if __name__ == "__main__":
    main(sys.argv)
    sys.exit(0)
