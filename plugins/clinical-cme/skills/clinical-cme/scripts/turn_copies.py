# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's turns, the app's copies: a message filed for the log without being typed a second
time (issue #705, ADR 0047).

The plugin's hook (`hooks/round_copy.py`) keeps each message of an open round as it was sent, one
small file each. This part of turn.py reads them:

- `turn --sent --as-sent` and `turn --label <label> --as-sent`, nothing on standard input: the copy
  is filed, with its own time (`take`);
- a message that went out and was never filed (a chat that ended between the reply and the filing)
  is filed at the next `turn`, at the time it went out (`mend`). A piece of the final feedback is not
  (#928): the copies are named with their times, and the examiner says which piece one is
  (`--piece <name> --as-sent --at <time>`).

**Typing stays the way whenever a copy is missing or unclear**, and the engine chooses. `next`
offers `--as-sent` only once a text of this round given the usual way was found word for word in
the hook's copy (`compare`, for what is sent and for what the learner writes each on its own), and
`take` refuses, filing nothing, unless exactly one copy is waiting, from this turn, and it reads as
the message the step waits for: the refusal says to give the text on standard input. A copy is
never cut, joined or guessed at but for the app's own
note before a prompt (`written`).

Nothing here may stop a round: without the hook's file (the skill without its plugin), the shell's
session id or the folder, every function does nothing and the round goes on as before.

turn.py loads this file from beside it and sets `T`, its own names, as for turn_sent.py. Standard
library, Python 3.8+. MIT licence, as cme.py.
"""

import contextlib
import json
import os
import re

T = None  # turn.py's names, set by turn.py when it loads this file

STALE = 2 * 24 * 3600  # seconds: another round's folder left standing longer is removed
READ_MAX = 2 * 1024 * 1024  # bytes of one copy read (the hook keeps far less)

# The note the app puts before a prompt (the time zone, when it was sent): one closed block at the
# very start, short, plain, with a clock time in it, and its line break. Nothing else is taken off.
NOTE_RE = re.compile(r"\A<system-reminder(?: [^<>]*)?>([^<]{1,400})</system-reminder>\n?")
CLOCK_RE = re.compile(r"\b\d{1,2}[:.]\d{2}\b")
TAG_RE = re.compile(r"</?[A-Za-z][\w-]{2,}(?: [^<>]*)?>")

NAME_RE = re.compile(r"[a-z]+(?:[-_][a-z]+)*\Z")  # a tag's name that is kept (`shape`)
SHAPES = 20  # blocks of one prompt described; the rest are only counted

AT_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")

GRAM = 4  # words in a row
KNOWN_MIN = 12  # runs of GRAM words a piece of prepared text needs to know a message by
KNOWN_SHARE = 0.3  # of them found in it; unrelated text shares next to none


# ---------------------------------------------------------------- the hook's folder


def hook():
    """The hook's own names (`root_of`, `folder_of`, `own`, `MARKER`), from its file; None when the
    skill runs without its plugin."""
    path = os.path.join(T.plugin_root(), "hooks", "round_copy.py")
    if T.plugin_root() == T.SKILL or not os.path.isfile(path):
        return None
    names = {"__name__": "cme_round_copy", "__file__": path}
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec", dont_inherit=True), names)
    return T.Names(names)


def quiet(fn):
    """`fn`, but any fault ends in None: the round then goes on by typing."""

    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:  # noqa: BLE001 - no fault of the copies may stop a round
            return None

    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def clear(folder, only=None):
    """Remove the files of a round's folder (`only`: these names), and with all of them the folder."""
    for name in os.listdir(folder) if only is None else only:
        os.unlink(os.path.join(folder, name))
    if only is None:
        os.rmdir(folder)


def folders(E, H, work):
    """The folders of this user's whose marker names `work` (one per chat that carried it on)."""
    root, out = H.root_of(os.environ), []
    for name in sorted(os.listdir(root)) if H.own(root) else []:
        folder = os.path.join(root, name)
        if H.own(folder) and marked(E, H, folder) == os.path.realpath(work):
            out.append(folder)
    return out


def marked(E, H, folder):
    """The work folder that a round's marker names, or None."""
    try:
        return E.read_text(os.path.join(folder, H.MARKER)).strip()
    except (OSError, ValueError, E.CmeError):
        return None


@quiet
def begin(E, work, start=False):
    """The round is open in this chat: its folder made, or its marker's time set to now (the hook
    keeps nothing once that is old). `start`: a new round, so what an older one left is removed."""
    H = hook()
    folder = H and H.folder_of(H.root_of(os.environ), os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if not folder:
        return
    root = os.path.dirname(folder)
    if not os.path.lexists(root):
        os.mkdir(root, 0o700)
    if not H.own(root):
        return
    if start:
        sweep(E, H, root)
    marker, here = os.path.join(folder, H.MARKER), os.path.realpath(work)
    if os.path.lexists(folder) and not H.own(folder):
        return
    if os.path.isdir(folder) and (start or marked(E, H, folder) != here):
        clear(folder)
    if not os.path.isdir(folder):
        os.mkdir(folder, 0o700)
        with open(marker, "x", encoding="utf-8") as fh:
            fh.write(here + "\n")
    os.utime(marker)


def sweep(E, H, root):
    """Remove the folders of rounds left standing (a chat closed before its round was)."""
    now = E.parse_stamp(E.now_ts()).timestamp()
    for name in os.listdir(root):
        folder = os.path.join(root, name)
        info = H.own(folder)
        if not info:
            continue
        path = os.path.join(folder, H.MARKER)
        last = os.lstat(path).st_mtime if os.path.lexists(path) else info.st_mtime
        if now - last > STALE:
            clear(folder)


@quiet
def end(E, work):
    """The round is closed, or was ended with nothing to record: nothing more is kept."""
    H = hook()
    for folder in folders(E, H, work) if H else []:
        clear(folder)


# ---------------------------------------------------------------- reading the copies


def held(E, work):
    """The copies kept and not filed, in the order they were sent: {"path", "kind", "at", "text"},
    `text` None when the hook could not keep it or the file cannot be read."""
    return _held(E, work) or []


@quiet
def _held(E, work):
    H, out = hook(), []
    for folder in folders(E, H, work) if H else []:
        for name in os.listdir(folder):
            m = re.match(r"\d{20}-\d+-(\w+)\.json\Z", name)
            path = os.path.join(folder, name)
            if m and m.group(1) in H.KINDS:
                out.append(dict(one(path), path=path, kind=m.group(1), name=name))
    return sorted(out, key=lambda e: e["name"])


def one(path):
    """A copy's {"at", "text"}, or both None: a link, a pipe or a file that is not the hook's."""
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > READ_MAX:
            raise ValueError
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        at, text = doc["at"], doc["text"]
        if isinstance(at, str) and AT_RE.match(at) and isinstance(text, str):
            text.encode("utf-8")  # half a character cannot be filed
            return {"at": at, "text": text}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"at": None, "text": None}


def written(prompt):
    """What the learner wrote, from the prompt as the app gave it: the app's own note before it taken
    off (NOTE_RE), not a character more. None in any doubt, so that it is typed instead: a note
    not known as one, or anything else in the prompt that looks like the app's."""
    m = NOTE_RE.match(prompt or "")
    if m and CLOCK_RE.search(m.group(1)):
        prompt = prompt[m.end() :]
    return None if not prompt or not prompt.strip() or TAG_RE.search(prompt) else prompt


@quiet
def shape(prompt):
    """The form of the app's notes in a prompt that `written` refused, and never a word of it (#705):
    {"blocks": how many, "each": [{"tag", "length", "place", "clock"}]}; None without any. `tag` is
    None unless it is a plain word that opens and closes the block, so that a lone tag, which the
    learner may have typed, is counted and not named. `length`: the characters between its tags."""
    opened, spans = {}, []  # (start, end, tag, where its content starts and ends)
    for m in TAG_RE.finditer(prompt):
        name = re.match(r"</?([\w-]+)", m.group()).group(1)
        if not m.group().startswith("</"):
            opened.setdefault(name, []).append(m)
        elif opened.get(name):
            first = opened[name].pop()
            tag = name if len(name) <= 40 and NAME_RE.match(name) else None
            spans.append((first.start(), m.end(), tag, first.end(), m.start()))
        else:
            spans.append((m.start(), m.end(), None, m.end(), m.end()))
    spans += [(m.start(), m.end(), None, m.end(), m.end()) for ms in opened.values() for m in ms]
    blocks, words, end = [], [], 0  # words[i]: is there text of the learner's just before block i
    for span in sorted(spans):
        if span[0] >= end:  # one inside another is a part of it
            words.append(bool(prompt[end : span[0]].strip()))
            blocks.append(span)
            end = span[1]
    if not blocks:
        return None
    words.append(bool(prompt[end:].strip()))
    first, last = (
        (words.index(True), len(words) - words[::-1].index(True)) if any(words) else (0, 0)
    )
    each = []
    for i, (_, _, tag, a, b) in enumerate(blocks[:SHAPES]):
        place = "before" if i < first else "after" if i >= last - 1 else "inside"
        each.append(
            {
                "tag": tag,
                "length": b - a,
                "place": place if any(words) else "alone",
                "clock": bool(CLOCK_RE.search(prompt, a, b)),
            }
        )
    return {"blocks": len(blocks), "each": each}


@quiet
def notes_line(E, work):
    """One line for the close: the form of the notes for which a copy was refused; None without any."""
    told = []
    for s in noted(E, work).get("notes") or ():
        each = [
            "%s, %d characters, %s, %s clock time"
            % (b["tag"] or "unnamed", b["length"], b["place"], "a" if b["clock"] else "no")
            for b in s["each"]
        ]
        told.append("%d (%s)" % (s["blocks"], "; ".join(each)))
    if told:
        return "tagged blocks in a message that was typed for them, form only: " + ", then ".join(
            told
        )


def this_turn(entries, kind):
    """The copies of `kind` since the last turn ended (a `reply` marks its end)."""
    ends = [i for i, e in enumerate(entries) if e["kind"] == "reply"]
    return [e for e in entries[ends[-1] + 1 if ends else 0 :] if e["kind"] == kind]


def grams(text):
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + GRAM]) for i in range(len(words) - GRAM + 1)}


def prepared_text(E, work, phase):
    """The pieces of the text the awaited message is written from: the blocks of the part's draft, or
    the results bank for Stage 2; without what the draft leaves to be written live."""
    if phase == T.STAGE2:
        code, text = T.call(E, ["present", "--work", work, "--block", "bank"])
        return [] if code else [text]
    names = [E.DRAFT_FILES["final" if phase == T.FEEDBACK else "questions"]]
    items = os.path.join(work, E.DRAFT_ITEMS_DIR)
    if phase != T.FEEDBACK and os.path.isdir(items):
        names += [os.path.join(E.DRAFT_ITEMS_DIR, n) for n in sorted(os.listdir(items))]
    out = []
    for name in names:
        path = E.in_work(work, name)
        for block in re.split(r"<!-- /?block\b.*?-->", E.read_text(path)) if path else []:
            out.append(re.sub(r"<!--.*?-->|\[live:.*?\]", " ", block, flags=re.S))
    return out


@quiet
def known(E, work, phase, claim=None):
    """A test of a text: is it the message `phase` waits for? True when it holds a good part of any
    piece it was to be written from. None when no piece is long enough to tell by: then no copy is
    taken for it. A final feedback that goes out in pieces is known by those the text is given as
    (`claim`; else the one due): it shows one at least, and none is missed in it (#928)."""
    cut = dict(E.final_pieces(work)) if phase == T.FEEDBACK else {}
    if cut:
        claim = claim or T.SENT.final_left(E, work)[1][:1]
        if all(T.SENT.shows(E, n, cut[n], cut[n]) is None for n in claim):
            return None

        def shown(text):
            seen = [T.SENT.shows(E, n, cut[n], text) for n in claim]
            return True in seen and False not in seen

        return shown
    pieces = [g for g in map(grams, prepared_text(E, work, phase)) if len(g) >= KNOWN_MIN]
    if not pieces:
        return None

    def test(text):
        have = grams(text)
        return len(have) >= KNOWN_MIN and any(
            len(have & g) >= KNOWN_SHARE * min(len(have), len(g)) for g in pieces
        )

    return test


# ---------------------------------------------------------------- how this round files


def awaits(E, work, ph):
    """Does the phase wait for a text that the examiner writes, so that only a copy can give it?"""
    if ph["phase"] in (T.STAGE2, T.QFEEDBACK, T.FEEDBACK):
        return True
    return ph["phase"] == T.MARKING and T.by_item(E, work, ph) and bool(T.unsent_items(E, work))


def noted(E, work):
    """times.json's `copies`: `same`, the kinds whose copies were found word for word this round, and
    how many messages were filed `as_sent`, `typed` and `mended`; `notes`, the `shape` of each prompt
    refused for the app's notes. That one stays in times.json: an older engine would not take it in a
    session's usage."""
    doc = E.read_times(work).get("copies")
    doc = doc if isinstance(doc, dict) else {}
    out = {k: v for k, v in doc.items() if type(v) is int and k != "same"}
    if isinstance(doc.get("same"), list):
        out["same"] = [k for k in ("learner", "sent") if k in doc["same"]]
    if not out.get("same"):
        out.pop("same", None)
    out.pop("notes", None)
    if isinstance(doc.get("notes"), list) and doc["notes"]:
        out["notes"] = doc["notes"]
    return out


@quiet
def note(E, work, count=None, same=None, lost=None, notes=None):
    doc = E.read_times(work)
    if not doc.get("session") or not (count or same or lost):
        return
    here = doc["copies"] = noted(E, work)
    if count:
        here[count] = here.get(count, 0) + 1
    if same or lost:
        kinds = set(here.get("same") or ()) - {lost}
        here["same"] = sorted(kinds | ({same} if same else set()))
    if notes:
        here["notes"] = (here.get("notes") or []) + [notes]
    E.save_json(doc, os.path.join(work, E.TIMES_FILE))


def forget(entries):
    """These copies are filed, or are of no use any more: removed."""
    for e in entries:
        with contextlib.suppress(OSError):
            os.unlink(e["path"])


def text_of(entry):
    return written(entry["text"]) if entry["kind"] == "learner" else entry["text"]


def ask_typed(E, work, phase):
    """Is what this step waits for always typed, as no copy can be known for it? The reply to a
    dispute, and a text whose draft holds nothing long enough to tell by."""
    if T.dispute_pending(E, work):
        return True
    written_live = (T.STAGE2, T.QFEEDBACK, T.FEEDBACK, T.MARKING)
    return phase in written_live and known(E, work, phase) is None


def take(E, args, ph, entries):
    """The message of `--as-sent`, from its copy: the only one of its kind not filed yet, of this turn,
    whole; or, of the final feedback in pieces, the one sent at the time that `--at` names, as `unfiled`
    prints it. Otherwise refused with nothing filed, and `next` offers typing until a copy is found
    right again. Returns (the text, what to `note` once it is filed)."""
    kind = "learner" if args.label else "sent"
    cut = kind == "sent" and ph["phase"] == T.FEEDBACK and bool(E.final_pieces(args.work))
    named, piece = at_time(E, args, ph, entries), getattr(args, "piece", False)
    # an earlier turn's too: none is left out
    pool = named or [e for e in entries if e["kind"] == kind]
    text = text_of(pool[0]) if len(pool) == 1 else None
    why = notes = None
    if not named and kind not in (noted(E, args.work).get("same") or ()):
        why = "no copy has been compared with a typed text yet in this round"
    elif not named and not this_turn(entries, kind):
        why = "there is no copy of it"
    elif len(pool) > 1:
        why = "%d messages were kept that are not filed, and which is meant is not sure" % len(pool)
    elif not text or not text.strip():
        why = "the copy is not whole, or holds more than the message"
        notes = shape(pool[0]["text"]) if kind == "learner" else None
    elif cut and not T.dispute_pending(E, args.work):
        pass  # `final_sent` reads it, and keeps apart one that is in doubt
    elif kind == "sent" and ph["phase"] in (T.STAGE2, T.QFEEDBACK, T.FEEDBACK, T.MARKING):
        test = known(E, args.work, ph["phase"])
        if ask_typed(E, args.work, ph["phase"]) or not test or not test(text):
            why = "the copy does not read as the message this step waits for"
    elif kind == "sent" and ask_typed(E, args.work, ph["phase"]):
        why = "the reply to a dispute is always typed"
    if why:
        why += " (%s)" % unfiled(pool) if cut and len(pool) > 1 else ""
        note(E, args.work, lost=kind, notes=notes)
        E.die(
            "--as-sent: %s. Nothing was filed: give the message on standard input, exactly as %s, to "
            "`turn %s`"
            % (
                why,
                "written" if args.label else "sent",
                "--label " + args.label
                if args.label
                else "--sent"
                + (" --piece" if piece else "")
                + (" " + piece if isinstance(piece, str) else ""),
            )
        )
    args.at = args.at or pool[0]["at"]
    return text, {"count": "as_sent"}


def compare(E, args, entries, message, printed=False):
    """A text given the usual way, beside this turn's copy: the same words, and the copy is filed (its
    line breaks and its time) and copies of its kind are trusted from now on in this round.
    `printed`: `present`'s text, which the message holds among the opening lines (it may have gone
    out in two): only its time is taken. Returns (the text, what to `note` once it is filed)."""
    kind = "learner" if args.label else "sent"
    pool = this_turn(entries, kind)
    texts = [text_of(e) for e in pool]
    normal = T.SENT.normal
    if not pool or not all(texts):
        same = False
    elif printed:
        same = normal(message) in normal("\n\n".join(texts))
    else:
        same = len(pool) == 1 and normal(message) == normal(texts[0])
    count = None if printed else "typed"
    if not same:
        return message, {"count": count}
    args.at = args.at or pool[-1]["at"]
    return message if printed else texts[0], {"count": count, "same": kind}


def mend(E, args, ph, entries):
    """The message this phase waits for went out and was never filed: filed now from its copy, at the
    time it went out. Returns (what `turn_sent` gave, a line for `next`, whether that message was
    found), or None when there is nothing to say. Only a copy that reads as that message; any other
    is named, never filed or dropped. One that cannot be filed is set aside and named, and the step
    goes on. Of the final feedback in pieces only the whole is filed: which piece a copy is, or whether
    it is a reply that quotes one, the examiner says (`unfiled`, #928)."""
    if not awaits(E, args.work, ph) or T.dispute_pending(E, args.work):
        return None
    out = [e for e in entries if e["kind"] != "learner"]
    names, left = T.SENT.final_left(E, args.work) if ph["phase"] == T.FEEDBACK else ([], [])
    if ph["phase"] == T.FEEDBACK and T.SENT.lines_lost(E, args.work):
        return None  # `turn` drafts it again first
    test = known(E, args.work, ph["phase"], names) if left or not names else None
    found = [e for e in out if test and e["text"] and test(e["text"])]
    if names and not found:
        line = unfiled(out)
        return (None, line, False) if line else None
    if not found:
        return None
    once, again = told_once(found)
    if ph["phase"] in (T.STAGE2, T.FEEDBACK):  # one message, whatever number it went out in
        parts = [(once, "\n\n".join(e["text"] for e in once))]
    else:
        parts = [([e], e["text"]) for e in once]
    nxt, filed, failed = None, [], []
    for used, text in parts:
        if not awaits(E, args.work, ph):
            break
        a = type(args)(**vars(args))
        a.sent, a.label, a.at = True, None, used[-1]["at"]
        a.piece = ph["phase"] == T.MARKING or (
            ph["phase"] == T.QFEEDBACK and T.SENT.CASE_FOLLOWS not in text
        )
        try:
            nxt = T.turn_sent(E, a, ph, text)[1]
        except (Exception, SystemExit):  # noqa: BLE001 - a copy that cannot be filed stops no step
            aside(used)
            failed += used
            break
        words = len(text.split()) + len((getattr(a, "also_sent", None) or "").split())
        E.note_turn_load(args.work, T.usage_phase(ph), None, words)
        note(E, args.work, count="mended")
        forget(used + again)
        filed += used + again
        again = []
        ph = T.read_phase(E, args.work)
    lines = []
    if filed:
        lines.append(
            "sent at %s and never filed: filed now from the app's copy, at that time; send nothing "
            "of it again, but a part of it that had not gone out yet is still to be sent, and added as "
            "sent to the end of its file in the work folder" % filed[0]["at"]
        )
    if failed:
        lines.append(
            "sent at %s, never filed, and its copy could not be filed: give it as sent, on standard "
            "input, to `turn --sent` (`--piece` for one item's feedback)" % failed[0]["at"]
        )
    more = [e for e in out if e["kind"] == "sent" and e not in filed + failed]
    if more:
        lines.append(
            "%d other message(s) went out since the last step and are not in the log: one that "
            "belongs to it is added, as sent, to the end of its file in the work folder" % len(more)
        )
    return nxt, "; ".join(lines), True


def at_time(E, args, ph, entries):
    """The copy that `--sent --as-sent --at` names while the final feedback goes out in pieces, once."""
    if args.label or not args.at or ph["phase"] != T.FEEDBACK or not E.final_pieces(args.work):
        return []
    return told_once([e for e in entries if e["at"] == args.at and e["kind"] != "learner"])[0]


def unfiled(entries):
    """The line that names messages kept and not filed while the final feedback goes out in pieces, or
    nothing: which of them was a piece, and which a reply to the learner, only the examiner knows."""
    whole = told_once([e for e in entries if e["text"]])[0]
    named = ['%s ("%s …")' % (e["at"], " ".join(e["text"].split()[:12])) for e in whole]
    lost = [e for e in entries if not e["text"] and e["kind"] == "sent"]
    named += ["one whose copy is not whole (typed, if it was a piece)"] * len(lost)
    return named and (
        "%d message(s) went out since the last step and are not filed: %s. One that was a piece of the "
        "final feedback: `turn --sent --piece <its name> --as-sent --at <its time>`, and do not send it "
        "again; a reply to the learner is none, and stays out" % (len(named), "; ".join(named))
    )


def told_once(entries):
    """(the copies whose text no other of them holds, the others): one text can be kept twice, as
    what the send tool was given and as the turn's last message, and is filed once."""
    once, again, texts = [], [], [T.SENT.normal(e["text"]) for e in entries]
    for i, e in enumerate(entries):
        held_by = [k for k, x in enumerate(texts) if k != i and texts[i] in x]
        twin = any(texts[k] != texts[i] or k < i for k in held_by)
        (again if twin else once).append(e)
    return once, again


def aside(entries):
    """These copies could not be filed: kept until the round ends under a name no step reads."""
    for e in entries:
        with contextlib.suppress(OSError):
            os.rename(e["path"], e["path"] + ".aside")


def mended_first(E, args, ph, entries):
    """`mend`, whatever happens in it: {"next", "line", "found"}, or None."""
    try:
        done = mend(E, args, ph, entries)
    except (Exception, SystemExit):  # noqa: BLE001 - no fault of the copies may stop a round
        return None
    return done and {"next": done[0], "line": done[1], "found": done[2]}


def left_out(E, args, entries, message):
    """A line when more of the learner's messages were kept than the one text now filed holds: an
    earlier one, or one sent while the examiner worked, is never left out without a word."""
    pool = [e for e in entries if e["kind"] == "learner"]
    text = T.SENT.normal(message)
    if len(pool) < 2 or all(text_of(e) and T.SENT.normal(text_of(e)) in text for e in pool):
        return None
    return (
        "%d messages of the learner's were kept since the last one filed (sent at %s): make sure each "
        "is in the log, and file any left out, typed, under its label"
        % (len(pool), ", ".join(e["at"] or "an unknown time" for e in pool))
    )


def before(E, args, ph, message):
    """A step of a round under way, before anything is filed: a message never filed is mended, and the
    step's own text taken from its copy or compared with it. Returns (the phase, the text, what
    `after` needs)."""
    work = args.work
    if ph["phase"] not in (T.CLOSED, T.ENDED):  # one that is over is never opened again
        begin(E, work)
    entries = held(E, work)
    mended = None if args.sent else mended_first(E, args, ph, entries)
    if mended:
        ph, entries = T.read_phase(E, work), held(E, work)
        if mended["next"] is not None:
            mended["next"]["fix"] = [mended["line"]] + (mended["next"].get("fix") or [])
        if mended["found"] and args.label and args.label not in T.takes(E, work, ph):
            E.die(
                "a message %s. The learner's message is not filed: phase %s does not take the label "
                "%s (%s). Run `turn` for the round's next step, then file it"
                % (mended["line"], ph["phase"], args.label, T.why_not(ph, args.label))
            )
    count, apart = {}, message == ""  # `--sure` alone uses no copy
    if getattr(args, "as_sent", False):
        apart = bool(at_time(E, args, ph, entries))  # one of several, by its time
        message, count = take(E, args, ph, entries)
    elif getattr(args, "printed", False):
        message, count = compare(E, args, entries, T.SENT.printed(E, args, ph), printed=True)
    elif message:
        message, count = compare(E, args, entries, message)
    # the copies not used stay, and are named
    others = [e for e in entries if apart and e["kind"] != "learner" and e["text"] != message]
    entries = [e for e in entries if e not in others]
    kept = {"mended": mended, "entries": entries, "waited": awaits(E, work, ph), "note": count}
    if count.get("count") == "as_sent":  # shown, so that a text left out is seen
        words = message.split()
        kept["copied"] = {
            "words": len(words),
            "starts": " ".join(words[:6]),
            "ends": " ".join(words[-6:]),
        }
    kept["left_out"] = left_out(E, args, entries, message) if args.label else unfiled(others)
    return ph, message, kept


@quiet
def after(E, args, now, nxt, kept):
    """The step is taken: the copies it used are removed, `next` says how the next message is filed,
    and a round that is over keeps nothing more."""
    if kept is None:  # a round started: nothing is kept of it yet
        return
    lines = [kept["left_out"]] if kept["left_out"] else []
    if kept["mended"] and (args.label or kept["mended"]["next"] is None):
        lines.append(kept["mended"]["line"])
    if lines:
        nxt["fix"] = lines + (nxt.get("fix") or [])
    if kept.get("copied"):
        nxt["copied"] = kept["copied"]
    note(E, args.work, **kept["note"])  # only now: a message refused leaves no mark
    settle(args, kept["waited"], kept["entries"])
    if now["phase"] == T.ENDED or (now["phase"] == T.CLOSED and args.sent):
        end(E, args.work)
    offer(E, args.work, now, nxt)


def settle(args, waited, entries):
    """After a step: the copies of no more use removed. The learner's, once one is filed (`left_out`
    names the others); what was sent, but where the phase waited for a text (`waited`) and none was filed:
    one of them may be it."""
    drop = [e for e in entries if e["kind"] == "learner" and args.label]
    if args.sent or not waited:
        drop += [e for e in entries if e["kind"] != "learner"]
    forget(drop)


def offer(E, work, now, nxt):
    """`next` asks for `--as-sent` where this round's copies were found right and can be known."""
    same = noted(E, work).get("same") or ()
    if "sent" in same and re.match(r"turn --sent(?: --piece.*)?\Z", nxt.get("then") or ""):
        if ask_typed(E, work, now["phase"]):
            return
        nxt["then"] += " --as-sent"
    if "learner" in same and nxt.get("then") == "wait":
        nxt["file"] = (
            "turn --label <label> --as-sent, for one message on its own; typed on standard input when "
            "the learner sent two or more, or anything besides words"
        )
