# SPDX-License-Identifier: MIT
"""The round's copies (issue #705, ADR 0047): while a round is open in this chat, each message is
kept as it was sent, so that the log's copy need not be typed a second time. Python 3.8+, standard
library only, importing nothing from the engine.

A `UserPromptSubmit`, `PostToolUse` and `Stop` hook. It runs on every message of every chat of
every learner with the plugin, so what it does is little and bounded:

- **Outside an open round it keeps nothing.** Only the engine opens a round: `turn` makes the
  chat's own folder, `<temp>/clinical-cme-round/<session id>/`, with the marker `round` in it, sets
  the marker's time at every step and removes the folder when the round is closed. No folder, no
  marker, a folder or marker that is a link or another user's, or a marker `IDLE` seconds old (a
  round left standing): nothing is written.
- **In one it writes one small file per message**, readable by the learner alone, whole or not at
  all: `learner` (what they sent, with whatever the app put round it: the engine takes that off),
  `sent` (a message sent in the middle of a turn) or `reply` (the turn's last message, which also
  marks where a turn ended). A text over `MAX_TEXT`, or none, is kept as `null`: the engine then
  knows that a message is missing. At most `MAX_FILES` files.
- A call made by a helper is never kept (`agent_id`).
- **It never prints and always exits 0**: what a `UserPromptSubmit` hook prints reaches the model,
  and no fault here may block a prompt, a call or the end of a turn.

The engine (`scripts/turn_copies.py`) loads this file for the names below, so that the two agree
on the place, and falls back to typing whenever a copy is missing or unclear.
"""

import json
import os
import re
import stat
import sys
import time

NAME = "clinical-cme-round"
MARKER = "round"
SEND_TOOL = "SendUserMessage"  # the app's tool that sends a message in the middle of a turn
IDLE = 6 * 3600  # seconds since the round's last step after which nothing is kept
MAX_INPUT = 4 * 1024 * 1024
MAX_TEXT = 256 * 1024  # characters
MAX_FILES = 200
KINDS = ("learner", "sent", "reply")

_SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,79}\Z")


def root_of(env):
    """The folder that holds each open round's folder, the same for the hook and the engine."""
    for name in ("TMPDIR", "TEMP", "TMP"):
        folder = env.get(name)
        if folder and os.path.isabs(folder) and os.path.isdir(folder):
            return os.path.join(folder, NAME)
    return os.path.join("/tmp", NAME)


def folder_of(root, session):
    """The folder of one chat's round; None for an id that is not a plain one (never a path)."""
    if not isinstance(session, str) or not _SESSION.match(session):
        return None
    return os.path.join(root, session)


def own(path, kind=stat.S_ISDIR):
    """What `os.lstat` says of a path that is a folder (or `kind`), no link, and this user's, else
    None: in a shared folder for temporary files another could have made it."""
    try:
        info = os.lstat(path)
    except OSError:
        return None
    mine = getattr(os, "getuid", lambda: info.st_uid)()
    return info if kind(info.st_mode) and info.st_uid == mine else None


def message_of(event):
    """(kind, text) of an event that carries a message of the chat itself, else None. The text is
    None when the event does not hold it, or it is too long to keep."""
    if "agent_id" in event:
        return None
    name = event.get("hook_event_name")
    if name == "UserPromptSubmit":
        kind, text = "learner", event.get("prompt")
    elif name == "PostToolUse" and event.get("tool_name") == SEND_TOOL:
        given = event.get("tool_input")
        kind, text = "sent", given.get("message") if isinstance(given, dict) else None
    elif name == "Stop":
        kind, text = "reply", event.get("last_assistant_message")
    else:
        return None
    return kind, text if isinstance(text, str) and len(text) <= MAX_TEXT else None


def keep(event, root, now_ns):
    """Write the one file for one event, if a round is open in its chat."""
    message = message_of(event)
    folder = folder_of(root, event.get("session_id"))
    if message is None or folder is None or not own(root) or not own(folder):
        return
    marker = own(os.path.join(folder, MARKER), stat.S_ISREG)
    if not marker or now_ns / 1e9 - marker.st_mtime > IDLE:
        return
    if len(os.listdir(folder)) > MAX_FILES:
        return
    kind, text = message
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ns // 10**9))
    name = "%020d-%d-%s.json" % (now_ns, os.getpid(), kind)
    part = os.path.join(folder, "." + name)
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(fd, "w", encoding="utf-8") as fh:
        json.dump({"at": at, "text": text}, fh)
    os.rename(part, os.path.join(folder, name))


def main(stdin, env):
    """Always silent: any fault ends as if there were no hook."""
    try:
        data = stdin.read(MAX_INPUT + 1)
        root = root_of(env)
        if len(data) > MAX_INPUT or not os.path.isdir(root):
            return
        event = json.loads(data.decode("utf-8"))
        if isinstance(event, dict):
            keep(event, root, time.time_ns())
    except BaseException:
        return


if __name__ == "__main__":
    main(sys.stdin.buffer, os.environ)
    os._exit(0)
