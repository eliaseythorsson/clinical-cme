# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Helpers every part of the engine uses: dates, files, JSON, errors."""

import datetime as dt
import json
import math
import os
import re
import tempfile

from .constants import (
    AIM_TAGS,
    CONTENT_NEUTRAL_CONFIG,
    EXTRAS,
    PARAGRAPH_MAX,
    PARAGRAPHS,
    ROUND_LIMITS,
    STAGE_LABELS,
    TOOLS_TASKS_MAX,
    TOOLS_TEXT_MAX,
)

# ---------------------------------------------------------------- utilities


class CmeError(Exception):
    """An error the learner or assistant can act on. Raised anywhere in the engine; only main()
    turns it into the printed {"ok": false, "error": …} line and the exit code."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.msg = msg
        self.code = code


def die(msg, code=2):
    raise CmeError(msg, code)


def parse_date(s):
    if not s:
        return None
    if isinstance(s, dt.date):
        return s
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def iso(d):
    return d.isoformat() if d else None


# The learner's date (issue #84). A job's date is fixed once, when the job is opened (`open`,
# `start`, `init`), and noted in work.json (`started`); every later command of the job reads it,
# so a job that crosses midnight dates its start and its save the same. When the job is opened
# the date is the learner's local date the assistant passes (`--today`), else the date at the
# learner's UTC offset (`--utc-offset`, else profile.utc_offset, hours; Python 3.8 has no time
# zones) at `--at` or now, else (`start` in an open job) the job's date, else the sandbox's date
# (UTC), as before. `open` and `start` record a `--utc-offset` that differs from the profile's
# (a content-free change), so unattended jobs later (overnight preparation) date by it. A
# `--today` given to a later command still wins (tests, a step filed late).
UTC_OFFSET_RANGE = (-12, 14)


ASKED_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[T ]((?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)")


def split_asked(args):
    """`--today` may carry the time of the learner's message as the app shows it, their local time
    (`2026-12-23T10:37`): the date stays in `today`, the time goes to `asked`, which only the start
    of a round reads (`note_opening`)."""
    m = ASKED_RE.fullmatch((getattr(args, "today", None) or "").strip())
    args.asked = m.group(2) if m else None
    if m:
        args.today = m.group(1)


def given_today(args):
    """The date given with --today, else None."""
    t = getattr(args, "today", None)
    if not t:
        return None
    d = parse_date(t)
    if not d:
        die("--today must be YYYY-MM-DD")
    return d


def utc_offset(value, where="profile.utc_offset"):
    """A UTC offset in hours (a finite whole or decimal number, -12 to 14; a whole number is kept
    as an int), or None. Dies on anything else."""
    if value is None:
        return None
    lo, hi = UTC_OFFSET_RANGE
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not lo <= value <= hi
    ):
        die(
            "%s must be the learner's offset from UTC in hours, a number from %d to %d (London 0, "
            "Los Angeles -8, New York -5, Berlin 1, Delhi 5.5), or null" % (where, lo, hi)
        )
    return int(value) if value == int(value) else value


LIBRARY_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")


def library_place(value, where="profile.library"):
    """Where a learner keeps the index of their own library: a repository of theirs as
    "owner/name" (a GitHub address is cut to that), or a folder as an absolute path; None for
    none. Dies on anything else."""
    if value is None:
        return None
    if isinstance(value, str):
        v = re.sub(r"^https?://github\.com/", "", value.strip()).rstrip("/")
        v = re.sub(r"\.git$", "", v)
        if LIBRARY_REPO_RE.match(v) or (
            len(v) <= 300
            and "\n" not in v
            and (v.startswith(("/", "~/")) or re.match(r"^[A-Za-z]:\\", v))
        ):
            return v
    die(
        '%s must be a repository of the learner\'s as "owner/name", a folder as an absolute path, '
        "or null" % where
    )


# a control character or a line break of any kind: a task's text is one line (issue #439)
TOOLS_CONTROL_RE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def tools_profile(value, where="profile.tools"):
    """The learner's tools as the profile keeps them (issue #439): None, or {"tasks": [...]}, each
    task {"name", "when", "what", "needs_mac"}: name and when a line of text, what a line or
    empty, needs_mac true or false (false when left out); at most TOOLS_TASKS_MAX. Dies on
    anything else, an unknown key included."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {"tasks"}:
        die('%s must be {"tasks": [...]} or null' % where)
    tasks = value.get("tasks", [])
    if not isinstance(tasks, list) or len(tasks) > TOOLS_TASKS_MAX:
        die("%s.tasks must be a list of at most %d tasks" % (where, TOOLS_TASKS_MAX))
    out = []
    for n, t in enumerate(tasks):
        at = "%s.tasks[%d]" % (where, n)
        if not isinstance(t, dict) or set(t) - set(TOOLS_TEXT_MAX) - {"needs_mac"}:
            die("%s must be an object with name, when, what and needs_mac" % at)
        task = {}
        for k, most in TOOLS_TEXT_MAX.items():
            v = t.get(k, "" if k == "what" else None)
            if not isinstance(v, str) or TOOLS_CONTROL_RE.search(v) or len(v.strip()) > most:
                die("%s.%s must be one line of text of at most %d characters" % (at, k, most))
            if k != "what" and not v.strip():
                die("%s.%s must not be empty" % (at, k))
            task[k] = v.strip()
        mac = t.get("needs_mac", False)
        if not isinstance(mac, bool):
            die("%s.needs_mac must be true or false" % at)
        task["needs_mac"] = mac
        out.append(task)
    return {"tasks": out}


def given_offset(args):
    """The UTC offset given with --utc-offset (hours), else None."""
    v = getattr(args, "utc_offset", None)
    if v is None:
        return None
    try:
        v = float(v)
    except ValueError:
        v = None
    return utc_offset(v, "--utc-offset") if v is not None else utc_offset("x", "--utc-offset")


def given_at(args):
    """The time given with --at, checked before anything is written; None when not given."""
    v = getattr(args, "at", None)
    if v is None:
        return None
    t = parse_stamp(v)
    if not t:
        die("--at must be an ISO time such as 2026-11-26T08:15:00Z, not %r" % v)
    return t


def learner_today(profile, at=None, offset=None):
    """The learner's date at the time `at` (an aware datetime; now when None), at the UTC offset
    `offset`, else the profile's. None when there is neither an offset nor a time: the caller
    falls back to the job's date or the sandbox's date, as the engine has always read it."""
    off = offset if offset is not None else (profile or {}).get("utc_offset")
    if isinstance(off, bool) or not isinstance(off, (int, float)) or not math.isfinite(off):
        off = None
    if off is None and at is None:
        return None
    t = at or dt.datetime.now(dt.timezone.utc)
    return (t.astimezone(dt.timezone.utc) + dt.timedelta(hours=off or 0)).date()


def job_date(work):
    """The date of the job open in the work folder `work`, or None."""
    if not work or not os.path.isfile(os.path.join(work, WORK_FILE)):
        return None
    try:
        info = load_json(os.path.join(work, WORK_FILE))
    except CmeError:
        return None
    return parse_date(info.get("started")) if isinstance(info, dict) else None


def today_from(args):
    """The date a command works with: --today, else the date of the job open in its work folder,
    else the sandbox's date."""
    return given_today(args) or job_date(getattr(args, "work", None)) or dt.date.today()


def load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        die("file not found: %s" % path)
    except json.JSONDecodeError as e:
        die("invalid JSON in %s: %s" % (path, e))


def load_json_arg(value):
    if value is None:
        return None
    v = value.strip()
    if v.startswith("{") or v.startswith("["):
        try:
            return json.loads(v)
        except json.JSONDecodeError as e:
            die("invalid inline JSON: %s" % e)
    return load_json(value)


def save_json(obj, path):
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".cme-", dir=d)
    try:  # written beside the file, then moved over it: an interrupted write leaves `path` as it was
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return os.path.getsize(path)


def save_text(text, path):
    """Write `text` as given (no newline translated), beside the file and then moved over it: an
    interrupted write leaves `path` as it was."""
    fd, tmp = tempfile.mkstemp(prefix=".cme-", dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def clip(text, n):
    text = str(text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def round_half(x):
    return round(float(x) * 2) / 2.0


def id_num(v):
    m = re.search(r"(\d+)", str(v or ""))
    return int(m.group(1)) if m else 0


def domain_of(tid):
    return re.split(r"[-.]", str(tid), maxsplit=1)[0].upper()


def is_case(it):
    return (it or {}).get("type") in ("case", "essay")


def now_ts():
    return (
        dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )


def check_round_mix(cfg):
    """Validate mcqs / focused / case in a config (after a change). Dies with a plain message."""
    for k, (lo, hi) in ROUND_LIMITS.items():
        try:
            v = int(cfg[k] or 0)  # a change may give null
        except (TypeError, ValueError, OverflowError):
            die("%s must be a whole number" % k)
        if not lo <= v <= hi:
            die("%s must be between %d and %d" % (k, lo, hi))
        cfg[k] = v
    if not isinstance(cfg["case"], bool):
        die("case must be true or false")
    if not cfg["mcqs"] and not cfg["focused"] and not cfg["case"]:
        die("a round needs at least one item: MCQs, focused questions or the case")


def check_other_round(cfg):
    """Validate config.other_round (issue #759), the second of two rounds that take turns, after a
    change; null, or the same mix as the first, is no second round."""
    other = cfg.get("other_round")
    if other is not None:
        if not isinstance(other, dict) or set(other) - {"mcqs", "focused", "case"}:
            die('other_round must be {"mcqs": …, "focused": …, "case": …}, or null for one mix')
        other = dict({"mcqs": 0, "focused": 0, "case": False}, **other)
        check_round_mix(other)
    if other is None or all(other[k] == cfg[k] for k in other):
        cfg.pop("other_round", None)
    else:
        cfg["other_round"] = other


def parse_stamp(v):
    """An ISO time as written by the page (`...Z`, with milliseconds) or by now_ts(), as an aware
    datetime; None when it is not one."""
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        t = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def mix_text(counts):
    """A round mix in words: "3 MCQs + 1 focused question + the case"."""
    c = counts or {}
    m, f = int(c.get("mcqs") or 0), int(c.get("focused") or 0)
    parts = []
    if m:
        parts.append("%d MCQ%s" % (m, "" if m == 1 else "s"))
    if f:
        parts.append("%d focused question%s" % (f, "" if f == 1 else "s"))
    if c.get("case"):
        parts.append(
            "the case"
            + (
                " every other round"
                if c.get("case_every") == 2
                else " every %d rounds" % c["case_every"]
                if (c.get("case_every") or 1) > 2
                else ""
            )
        )
    return " + ".join(parts) or "no items"


def rounds_text(first, other=None):
    """The rounds in words: one mix, or the two that take turns."""
    if not other:
        return mix_text(first)
    if all(first[k] == other[k] for k in ("mcqs", "focused")):
        return mix_text(dict(first, case=True, case_every=2))
    return "%s, then %s, taking turns" % (mix_text(first), mix_text(other))


def apply_paragraphs(state, prefs, warnings):
    """The paragraphs the learner wrote on their page ("Update" under where you are / where
    you're aiming): prefs["journey"] / prefs["aim"] = {"text": "…", "updated": "<ISO time>"}.
    One is applied when its `updated` is later than the time the ledger's paragraph was last
    written (profile.journey_set_at / aim_set_at; none: never dated), so it is applied once and
    a later change made in a chat wins. Applying keeps the learner's words as they are, dates
    the paragraph and clears its label for the assistant to derive again. Returns
    {"journey": "updated", …} for those applied."""
    prof = state.setdefault("profile", {})
    done = {}
    for key, label, name in PARAGRAPHS:
        doc = prefs.get(key)
        if doc is None:
            continue
        text = doc.get("text") if isinstance(doc, dict) else None
        stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
        if not isinstance(text, str) or not text.strip() or not stamp:
            warnings.append("page settings ignored: %s needs {text, updated} (%s)" % (key, name))
            continue
        set_at = prof.get(key + "_set_at")
        theirs = parse_stamp(set_at)
        if set_at is not None and not (theirs and stamp > theirs):
            continue  # applied before, or overtaken by a later change in a chat
        text = text.strip()[:PARAGRAPH_MAX]
        prof[key + "_set_at"] = str(doc["updated"])
        if text != (prof.get(key) or "").strip():
            prof[key] = text
            prof[label] = None
            done[key] = "updated"
    return done


def paragraphs_changed(changes):
    """The paragraphs among the changes apply_prefs returned, in the learner's terms."""
    return [name for key, _, name in PARAGRAPHS if key in (changes or {})]


def page_rewrites(changes):
    """What a page setting changed that a round prepared before it was not written for: the
    paragraphs (what the author pitches to), the usage (who writes the items and how far they
    are checked, issue #93), the spacing preset (which topics the plan takes, issue #200) and an
    extra that changes what the kits hold (issue #113; not the flashcards, CONTENT_NEUTRAL_CONFIG),
    by its name on the page. Kept in the ledger at once; the prepared round is set aside."""
    return (
        paragraphs_changed(changes)
        + (["usage"] if "usage" in (changes or {}) else [])
        + (["spacing"] if "spacing_preset" in (changes or {}) else [])
        + [EXTRAS[k] for k in EXTRAS if k in (changes or {}) and k not in CONTENT_NEUTRAL_CONFIG]
    )


def start_page_changes(changes):
    """What `start` prints of the page settings it applied: the extras as one `"extras":
    "updated"`, never by name, so that nothing `start` prints names the basis questions (rule 14;
    the switches themselves are in `settings` and `init`)."""
    out = {k: v for k, v in (changes or {}).items() if k not in EXTRAS}
    if len(out) < len(changes or {}):
        out["extras"] = "updated"
    return out


def canon_domain(st, d):
    """The blueprint area code `d` stands for: `d` itself, or the area that holds topics whose
    id starts with it (EMRG, merged into TOX by issue #80), else `d` unchanged."""
    bp = st.get("blueprint") or {}
    if not d or d in bp:
        return d
    return next(
        (
            a
            for a, info in bp.items()
            if any(domain_of(t) == d for t in (info or {}).get("topics") or {})
        ),
        d,
    )


def check_paragraphs(prof):
    """Validate the paragraphs and their labels in a profile (after a change). Dies with a plain
    message."""
    for key, _, name in PARAGRAPHS:
        v = prof.get(key)
        if v is not None and not isinstance(v, str):
            die("%s (%s) must be text: the learner's own paragraph" % (key, name))
        if isinstance(v, str) and len(v) > PARAGRAPH_MAX:
            die("%s (%s) is longer than %d characters" % (key, name, PARAGRAPH_MAX))
    label = prof.get("journey_label")
    if label is not None and label not in STAGE_LABELS:
        die("journey_label must be one of: %s (or null)" % ", ".join(STAGE_LABELS))
    tags = prof.get("aim_tags")
    if tags is not None and (not isinstance(tags, list) or any(t not in AIM_TAGS for t in tags)):
        die(
            "aim_tags must be a list of: %s (an empty list when none fits, or null)"
            % "; ".join(AIM_TAGS)
        )


def set_paragraphs(prof, was, changes):
    """After `changes` were merged into profile `prof` (which was `was`): a paragraph that got new
    words is dated now, so an older page setting no longer applies, and loses its label unless
    the same change gives one."""
    for key, label, _ in PARAGRAPHS:
        if key in changes and (prof.get(key) or "") != (was.get(key) or ""):
            if key + "_set_at" not in changes:
                prof[key + "_set_at"] = now_ts()
            if label not in changes:
                prof[label] = None


def labels_needed(st):
    """What the assistant still has to derive for display: for each paragraph that has words and
    no label yet, the paragraph and the labels to choose from. None when nothing is needed."""
    prof = st["profile"]
    out = {}
    for key, label, name in PARAGRAPHS:
        if isinstance(prof[key], str) and prof[key].strip() and prof[label] is None:
            out[label] = {
                "from": prof[key],
                "paragraph": name,
                "choose": ("one of" if key == "journey" else "any of"),
                "labels": list(STAGE_LABELS if key == "journey" else AIM_TAGS),
            }
    return out or None


def content_gen(st):
    """The ledger generation a prepared round is tied to: that of the last change that could
    alter what a round contains. `gen` itself counts every write; `content_gen` is kept in the
    ledger only while the two differ (after a content-neutral change), so a ledger without it
    needs no migration."""
    g = st.get("content_gen")
    return int(g) if g is not None else st.get("gen")


def bump_gen(st, content=True):
    """Count one more write of the ledger. `content=False`: a change that cannot alter what a
    round contains (CONTENT_NEUTRAL_*, postponing a review); the generation a prepared round
    is tied to stays where it was."""
    was = content_gen(st)
    st["gen"] = int(st.get("gen") or 0) + 1
    if content:
        st.pop("content_gen", None)
    else:
        st["content_gen"] = int(was or 0)
    return st["gen"]


def repeat_write(st, gens):
    """A step run again in the same job (`save`, `close`) counts as the write it repeats: when
    nothing was written since its first run (`gens`: the generation before and after that run),
    the generation goes back to where the first run found it, and the bump_gen that follows gives
    the same generation again."""
    if gens and st.get("gen") == gens[1]:
        st["gen"] = gens[0]


def deep_merge(target, changes):
    for k, v in (changes or {}).items():
        if isinstance(v, dict) and isinstance(target.get(k), dict):
            deep_merge(target[k], v)
        else:
            target[k] = v


WORK_FILE = "work.json"  # written by open/start: the store copy, the ledger read, the page settings


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()
