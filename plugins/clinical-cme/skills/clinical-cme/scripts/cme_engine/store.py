# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The commit step (issue #85) and the store: recognise, publish (issue #57)."""

import base64
import contextlib
import copy
import datetime as dt
import hashlib
import json
import os
import re
import shutil

from .layout import (
    CONCEPTS_KIND,
    CONCEPTS_PATH,
    GUIDELINES_KIND,
    GUIDELINES_PATH,
    OLD_INDEX_PATH,
    PAGE_FILE_ENDS,
    PAGE_FOLDERS,
    PAGE_PATH,
    PREPARED_PATH,
    STATE_PATH,
    STORE_DIRS,
    review_path,
    session_path,
)
from .ledger import (
    compact,
    make_current,
    newer_engine,
    newer_version,
    note_utc_offset,
    stamp_ledger,
)
from .misconceptions import drop_overruled
from .round_text import PAGE_VERSION_RE, page_upgrade
from .usage import guideline_context
from .utilities import (
    WORK_FILE,
    CmeError,
    bump_gen,
    die,
    iso,
    learner_today,
    load_json,
    parse_date,
    save_json,
)
from .work import (
    ANSWERS_FILE,
    CLOSE_FROM_FILE,
    EARLIER_DIR,
    ENGINE_FILES,
    JOB_FILES,
    KEPT_DIR,
    LATE_KEY,
    LEDGER_READ_FILE,
    NEXT_DIR,
    OLD_WORK_FILES,
    PUBLISH_DIR,
    PUBLISH_FILE,
    RECORD_FILE,
    ROUND_FILE,
    ROUND_FILES,
    STEPS_DIR,
    TIMES_FILE,
    VERIFY_FILE,
    in_work,
    publish_json,
    publish_page,
    publish_set,
    refuse_newer,
    store_copy_file,
    store_file,
    work_info,
)

# ---------------------------------------------------------------- the commit step (issue #85)
#
# A command that writes the ledger changes it in memory and says what kind of change it was: one
# that can alter what a round contains (ROUND) or one that cannot (NEUTRAL: CONTENT_NEUTRAL_*, the
# review's date, a position note, the guideline records). From that alone the commit step counts
# the generation (content_gen moves only with ROUND), dates the ledger, compacts it (`log`: the
# change touched the log), puts it into the publish set with its page file and, for ROUND, an
# emptied prepared round; then the step's token and journal entry, the publish set and the output.


def published(work, info, out):
    """Add the whole publish set to what a writing command prints: `files` in write order and
    `publish`, the manifest's path. Whoever carries files to the store publishes all of it."""
    note_step(work, info)
    out["files"] = publish_set(work, info)
    out["publish"] = os.path.abspath(os.path.join(work, PUBLISH_FILE))
    return out


def publish_ledger(
    work, info, st, out, session=None, review=None, empty_prepared=False, fresh_page=False
):
    """Put the ledger `st` into the publish set with what goes with it: the page file (with a new
    session or review document, which is put there too), an emptied prepared round when the
    change makes the prepared one unusable, and the page if the learner's is out of date.
    The ledger is stamped with this engine's version and format; one of a newer format is refused
    (refuse_newer), with nothing written. Notes `page_upgraded` and warnings in `out`; returns
    the ledger's local path."""
    refuse_newer(st, work)  # before any file goes into the publish set
    stamp_ledger(st)
    add_token(st, info)
    drop_overruled(st)  # a note the learner's version stands against leaves its gap
    publish_page(work, info, st, session=session, review=review, fresh=fresh_page)
    path = publish_json(work, STATE_PATH, st)  # after the page: it notes which blueprint file went
    if empty_prepared:
        publish_json(work, PREPARED_PATH, emptied_prepared(work, info))
    warnings = []
    up = page_upgrade(work, info, warnings, again=info.pop("republish_page", False))
    if up:
        out["page_upgraded"] = up
    if warnings:
        out["warnings"] = list(out.get("warnings") or []) + warnings
    return path


NEUTRAL, ROUND = "neutral", "round"


def emptied_prepared(work, info):
    """The empty prepared round, `{"v": 1, "empty": true}`, keeping the packed `claims` of the one
    it replaces (issue #522): the claims and readings of a round's preparation set aside, which a
    later preparation of the same round id merges into its own (prepared.carried_claims)."""
    doc = {"v": 1, "empty": True}
    path = store_file(work, info, PREPARED_PATH)
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (TypeError, ValueError, OSError):  # none, or not JSON: nothing to keep
        old = None
    if isinstance(old, dict) and isinstance(old.get("claims"), str):
        doc["claims"] = old["claims"]
    return doc


def count_write(st, today, alters, log=False):
    """The ledger's side of a write: compacted when the change touched the log (`log`), one
    generation on (the generation a prepared round is tied to only for a ROUND change), dated
    `today`. Returns the new generation."""
    if log:
        compact(st)
    bump_gen(st, content=alters != NEUTRAL)
    st["updated"] = iso(today)
    return st["gen"]


def write_ledger(
    work,
    info,
    st,
    today,
    alters,
    out=None,
    log=False,
    session=None,
    review=None,
    keep_prepared=False,
    fresh_page=False,
    counted=False,
):
    """Count the write (count_write) and put the ledger into the publish set with what goes with it
    (publish_ledger): the page file, a new or changed session or review document, an emptied
    prepared round for a ROUND change (`keep_prepared`: `close` only, see cmd_close). `out`: what
    the command reports, or a function making it once the generation is counted (called before
    any file goes into the publish set); publish_ledger notes the page's state in it. `counted`:
    the write was counted already (record_round and reflect_round count it, since what they report
    carries the generation). Returns (the ledger's local path, out)."""
    if not counted:
        count_write(st, today, alters, log)
    out = out() if callable(out) else ({} if out is None else out)
    path = publish_ledger(
        work,
        info,
        st,
        out,
        session=session,
        review=review,
        empty_prepared=alters == ROUND and not keep_prepared,
        fresh_page=fresh_page,
    )
    return path, out


def put_guidelines(work, st, doc, today):
    """The guideline check records into the publish set, a generation on, the ledger noting that
    generation (`guidelines_gen`); the ledger is written with them, as a NEUTRAL change."""
    refuse_newer(st, work)  # before any file goes into the publish set
    doc["gen"] = max(int(doc.get("gen") or 0), int(st.get("guidelines_gen") or 0)) + 1
    doc["updated"] = iso(today)
    doc["region"] = guideline_context(st)["guideline_region"]
    publish_json(work, GUIDELINES_PATH, doc)
    st["guidelines_gen"] = doc["gen"]


def written(out, path):
    """A `then` for commit: the ledger's local path and size added to what the command reports."""
    out.update({"out": path, "bytes": os.path.getsize(path)})
    return out


def commit(
    work,
    info,
    out,
    st=None,
    today=None,
    alters=None,
    log=False,
    session=None,
    review=None,
    keep_prepared=False,
    counted=False,
    fresh_page=False,
    guidelines=None,
    files=(),
    then=None,
    indent=None,
    ascii=False,
):
    """The one commit step of a command that writes the publish set, and its output: the guideline
    records (`guidelines`), the ledger `st` changed in the way `alters` says (write_ledger; None: the
    ledger is not changed, and a `review` document goes in with the page file alone), the documents
    in `files` ((store path, object)), then `then(out, ledger path)` for what the command reports
    about the written files, then the step's token and journal entry and the publish set
    (published), printed (`indent`, `ascii`: as each command has always printed)."""
    path = None
    if guidelines is not None:
        put_guidelines(work, st, guidelines, today)
    if alters is not None:
        path, out = write_ledger(
            work,
            info,
            st,
            today,
            alters,
            out,
            log=log,
            session=session,
            review=review,
            keep_prepared=keep_prepared,
            fresh_page=fresh_page,
            counted=counted,
        )
    elif review is not None:
        publish_page(work, info, st, review=review)
    for rel, obj in files:
        publish_json(work, rel, obj)
    if then is not None:
        out = then(out, path)
    print(json.dumps(published(work, info, out), indent=indent, ensure_ascii=ascii))


def set_aside(work, names):
    """Move the named files and folders of the work folder into earlier/<n>/; returns that
    folder, or None when none of them is there."""
    there = [n for n in names if os.path.exists(os.path.join(work, n))]
    if not there:
        return None
    earlier = os.path.join(work, EARLIER_DIR)
    n = 1
    while os.path.exists(os.path.join(earlier, str(n))):
        n += 1
    dest = os.path.join(earlier, str(n))
    os.makedirs(dest)
    for name in there:
        os.replace(os.path.join(work, name), os.path.join(dest, name))
    return os.path.abspath(dest)


def set_aside_earlier_job(work):
    """A new job in a work folder that holds an earlier one: move everything of the earlier job
    (its answers and feedback, its publish set, its next round) into earlier/<n>/, so nothing
    of it can end up in the new job's log or publish set. Nothing happens in a folder where no
    job has got as far as an answer, a draft of the next round or a written file."""
    if not any(
        os.path.exists(os.path.join(work, n))
        for n in (ANSWERS_FILE, RECORD_FILE, PUBLISH_DIR, NEXT_DIR)
    ):
        return None
    return set_aside(work, JOB_FILES)


def set_aside_round(work):
    """A round started in a job that already holds a round's files (a late reflection closed
    first, or a second round): move the earlier round's files aside. The publish set stays:
    it is the job's, and the new round continues from its ledger."""
    if not any(os.path.exists(os.path.join(work, n)) for n in (ANSWERS_FILE, RECORD_FILE)):
        return None
    return set_aside(work, ROUND_FILES)


# ---------------------------------------------------------------- the store: recognise, publish, rebase (issue #57)
#
# The engine handles the store; the assistant only carries files.
#
# - Recognise. `open` (and `start --store`) finds every store document in the store copy by its
#   place, its bare name or, whatever name the read tool saved it under, its content
#   (store_documents). It also says which of two files holding the same document counts.
# - Publish. One seam, two adapters (publish_job). The page: the publish set is emitted
#   (`files`, publish.json) and the assistant carries it to the artifact in one publish call,
#   which the artifact refuses when another device saved first. A folder: `publish` writes the
#   publish set into the folder itself, in write order, after checking that the folder's ledger
#   is still the one this job read or last wrote there (write_folder).
# - Rebase. Every command that writes notes itself in work.json as a step of the job
#   (note_step). When a publish is refused because the store moved on, the job is opened again
#   on a fresh read and its steps are applied again on top of it (rebase_job): a round is applied
#   again to the fresh ledger as recorded; a round another device recorded from the same ledger
#   is kept, and this job's round is renumbered and applied after it. A clean rebase says
#   nothing; when something of the learner's changed meanwhile, one line says what (`say`).

STORE_DOCS = (
    STATE_PATH,
    PAGE_PATH,
    OLD_INDEX_PATH,
    PREPARED_PATH,
    "index.html",
    GUIDELINES_PATH,
    CONCEPTS_PATH,
)
SESSION_ID_RE = re.compile(r"^S\d{3,}$")
RECOGNISE_MAX_BYTES = 8 * 1024 * 1024  # larger files are not store documents
# the commands that write the publish set, as steps of a job: a rebase applies them again in order
# (`prepare` writes only what the next `start` or `save` writes again: it is not a step)
STEP_COMMANDS = (
    "init",
    "settings",
    "theme",
    "review",
    "review-doc",
    "position",
    "snooze",
    "override",
    "save",
    "close",
    "addendum",
    "testing-note",
    "usage-note",
    "finish-prepare",
    "tag-checks",
    "finish-backfill",
    "network",
    "misconceptions",
    "bank",
)
_RUN = {"argv": None, "cmd": None, "replaying": False}


def store_name(rel):
    """The store path a file of a store copy stands for by its place or bare name, or None."""
    if rel in STORE_DOCS or (
        rel.startswith(STORE_DIRS) and rel.endswith(".json") and rel.count("/") == 2
    ):
        return rel
    if ("data/" + rel) in STORE_DOCS or (
        ("data/" + rel).startswith(STORE_DIRS) and rel.count("/") == 1 and rel.endswith(".json")
    ):
        return "data/" + rel
    base = rel.rsplit("/", 1)[-1]
    if base == "index.html":
        return base
    if "data/" + base in STORE_DOCS:
        return "data/" + base
    if base.endswith(".json") and SESSION_ID_RE.match(base[:-5]):
        return session_path(base[:-5])
    return None


def store_role(path):
    """The store path of the document a file holds, read from its content, or None: the ledger,
    the page file, the old index, the prepared round, the page, a session, review or testing
    document."""
    try:
        if os.path.getsize(path) > RECOGNISE_MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            text = fh.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    head = text.lstrip()[:1]
    if head not in ("{", "["):
        return "index.html" if PAGE_VERSION_RE.search(text) else None
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    if (
        "next_id" in doc
        and isinstance(doc.get("topics"), dict)
        and ("gen" in doc or "schema" in doc)
    ):
        return STATE_PATH
    if "page_version" in doc and isinstance(doc.get("sessions"), list):
        return PAGE_PATH
    if doc.get("kind") == GUIDELINES_KIND and isinstance(doc.get("records"), list):
        return GUIDELINES_PATH
    if doc.get("kind") == CONCEPTS_KIND and isinstance(doc.get("given"), list):
        return CONCEPTS_PATH
    if "v" in doc and ("payload" in doc or doc.get("empty") is True):
        return PREPARED_PATH
    sid = doc.get("id")
    if isinstance(sid, str) and SESSION_ID_RE.match(sid) and "transcript" in doc:
        return session_path(sid)
    if isinstance(doc.get("date"), str) and "report" in doc:
        return review_path(doc["date"])
    if isinstance(doc.get("session"), str) and "store_check" in doc:
        return "data/testing/%s.json" % doc["session"]
    if isinstance(doc.get("sessions"), list) and "topics" not in doc and "state" not in doc:
        return OLD_INDEX_PATH
    return None


def store_documents(store, by_gen=False):
    """{store path: local file} for every store document in the store copy `store`: a file at its
    store path or under its bare name, else, whatever its name, by its content (store_role). Where
    two files hold the same document (a fresh read copied in beside an earlier one under other
    names, a sync tool's "conflicted copy"), the file at its store path wins, then one under its bare
    name, then one found by content; between files of the same kind, the higher `gen` (never the
    time a file was written). `by_gen` (a page store, whose copy is a read into a folder and never
    holds a sync tool's copies): the higher `gen` wins wherever the files lie, so that a fresh read
    laid beside an earlier one is the one that counts. The log's
    folders (sessions/, reviews/, testing/) are not walked: their documents are found by path. Returns
    (documents, {store path: file name} of those found by content alone)."""
    found, by_content = {}, {}
    if not store or not os.path.isdir(store):
        return found, by_content
    best = {}
    for folder, dirs, names in os.walk(store):
        # the log's folders hold documents at their store paths, found there by path when asked
        # for (store_file): never walked, so a job opens as fast whatever the history
        here = os.path.relpath(folder, store).replace(os.sep, "/")
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and not (here in (".", "data") and d in ("sessions", "reviews", "testing"))
            # nor the page's own files: cards/S0042.json is no session document
            and not (here == "." and d in PAGE_FOLDERS)
        )
        for n in sorted(names):
            if n.startswith(".") or n.endswith((".cme-tmp",) + PAGE_FILE_ENDS):
                continue
            path = os.path.join(folder, n)
            rel = os.path.relpath(path, store).replace(os.sep, "/")
            role = store_name(rel)
            how = 2 if role == rel else 1
            if role is None:
                role, how = store_role(path), 0
            if role is None:
                continue
            gen = doc_gen(path) if by_gen or how < 2 else 0
            key = (gen, how) if by_gen else (how, gen)
            if role not in best or key > best[role][0]:
                best[role] = (key, os.path.abspath(path), how)
    for role, (_, path, how) in best.items():
        found[role] = path
        if how == 0:
            by_content[role] = os.path.relpath(path, store).replace(os.sep, "/")
    return found, by_content


def doc_copies(work, info, rel):
    """(as this job wrote it, or None; [the copies it read]) of a store document that only some jobs read
    (the guideline records, the concepts explained). The store's copy is looked for at its place, under its bare
    name or by its content, and kept as first read (<work>/steps/0/), so a rebase that does not read it again still
    builds on it. A copy that cannot be read is left out."""
    own = in_work(work, os.path.join(PUBLISH_DIR, *rel.split("/")))
    if own:
        return load_json(own), []
    store, found = info.get("store"), (info.get("found") or {}).get(rel)
    path = found if found and os.path.isfile(found) else store_copy_file(store, rel)
    if not path and store and os.path.isdir(store):
        path = store_documents(store)[0].get(rel)
    first = os.path.join(work, STEPS_DIR, "0", *rel.split("/"))
    if path and not os.path.isfile(first):
        os.makedirs(os.path.dirname(first), exist_ok=True)
        shutil.copyfile(path, first)
    docs = []
    for p in dict.fromkeys(x for x in (path, first) if x and os.path.isfile(x)):
        with contextlib.suppress(CmeError):
            docs.append(load_json(p))
    return None, docs


def doc_gen(path):
    """The `gen` a store document carries (the ledger, the page file, the prepared round), else -1."""
    try:
        doc = load_json(path)
        return int(doc.get("gen")) if isinstance(doc, dict) and doc.get("gen") is not None else -1
    except (CmeError, OSError, TypeError, ValueError, AttributeError):
        return -1


def file_sha(path):
    if not path or not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read_summary(st, path):
    """What a job keeps of the ledger it read: enough to tell the folder's ledger moved (`sha`) and
    what of the learner's another device changed meanwhile (the settings and the profile)."""
    return {
        "gen": st.get("gen"),
        "next_id": st.get("next_id"),
        "sha": file_sha(path),
        "config": copy.deepcopy(st.get("config")),
        "profile": copy.deepcopy(st.get("profile")),
    }


STEP_FILE_ARGS = (
    "--md",
    "--usage",
    "--feedback",
    "--review",
    "--reflection",
    "--scores",
    "--close-gaps",
    "--stops",
    "--config",
    "--profile",
    "--blueprint",
    "--results",
    "--notes",
)


APPLIED_STEPS_MAX = 64  # the step tokens a ledger keeps: the latest jobs' writes


def note_step(work, info):
    """The command now running is a step of the job: noted in work.json (`steps`, each its own
    entry) so a rebase can apply it again, and its **token** (the job's id and the step's number)
    added to the ledger it publishes (`applied_steps`, the latest APPLIED_STEPS_MAX), so that a
    rebase can tell from the fresh ledger alone which steps the store already holds: no step is
    applied twice, whether or not anyone said the publish landed. A step that wrote no ledger
    (an addendum, a review document) publishes the ledger with only its token added. A file
    named in its options is kept as it was given (<work>/steps/<n>-<name>), and the log
    documents of the publish set as the step left it (<work>/steps/<n>/), which is what the store
    holds once a publish of that set landed. While a rebase applies a step again, the step keeps
    its token and its entry."""
    step = step_now(info)
    if step is None:
        return
    steps = info.setdefault("steps", [])
    if step.get("new"):
        step.pop("new")
        n = step["n"]
        argv = list(_RUN["argv"] or [])
        for i, a in enumerate(argv[:-1]):
            if a in STEP_FILE_ARGS and os.path.isfile(argv[i + 1]):
                keep = os.path.join(
                    os.path.abspath(work), STEPS_DIR, "%d-%s" % (n, os.path.basename(argv[i + 1]))
                )
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copyfile(argv[i + 1], keep)
                argv[i + 1] = keep
        step.update(argv=argv, cwd=os.getcwd())
        steps.append(step)
    stamp_token(work, info, step["token"])
    snap = os.path.join(work, STEPS_DIR, str(step["n"]))
    if os.path.isdir(snap):
        shutil.rmtree(snap)
    for d in ("sessions", "reviews", "testing"):
        src = os.path.join(work, PUBLISH_DIR, "data", d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(snap, "data", d))
    save_json(info, os.path.join(work, WORK_FILE))


def step_now(info):
    """The step the command now running is, or None when it is no step: while a rebase runs a step
    again, that step; a `save` or `close` run again as it stands, the step it repeats (it is applied
    again in place); else a new step ({"new": True}, noted by note_step)."""
    if _RUN["cmd"] not in STEP_COMMANDS:
        return None
    if _RUN["replaying"]:
        return _RUN.get("step")
    steps = info.setdefault("steps", [])
    last = steps[-1] if steps else None
    if (
        last
        and last["cmd"] in ("save", "close")
        and last["cmd"] == _RUN["cmd"]
        and not last.get("aside")
        and last.get("given") == _RUN["argv"]
    ):
        return last
    if not info.get("job"):
        info["job"] = new_job_id()
    n = len(steps) + 1
    return {
        "n": n,
        "token": "%s.%d" % (info["job"], n),
        "cmd": _RUN["cmd"],
        "given": list(_RUN["argv"] or []),
        "new": True,
    }


def add_token(st, info):
    """The running step's token added to the ledger `st` it writes (see note_step)."""
    step = step_now(info)
    if step is None:
        return
    tokens = [t for t in st.get("applied_steps") or [] if t != step["token"]] + [step["token"]]
    st["applied_steps"] = tokens[-APPLIED_STEPS_MAX:]


def new_job_id():
    return base64.b32encode(os.urandom(5)).decode("ascii").lower()


def stamp_token(work, info, token):
    """Add a step's token to the ledger of the publish set (the current ledger, when the step wrote
    none). Not to a ledger of a newer format, which this one never writes."""
    path = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/"))) or info.get("state")
    if not path or not os.path.isfile(path):
        return
    st = make_current(load_json(path))
    if newer_engine(st) or (st.get("applied_steps") or [])[-1:] == [token]:
        return
    tokens = [t for t in st.get("applied_steps") or [] if t != token] + [token]
    st["applied_steps"] = tokens[-APPLIED_STEPS_MAX:]
    stamp_ledger(st)
    publish_json(work, STATE_PATH, st)


def files_back(work, aside):
    """For a step of an earlier round of this job (set aside when the next round began): the earlier
    round's files back into the work folder and the current round's out of the way; returns what
    puts everything back."""
    current = set_aside(work, ROUND_FILES)
    for n in os.listdir(aside):
        os.replace(os.path.join(aside, n), os.path.join(work, n))

    def put_back():
        for n in ROUND_FILES:
            src = os.path.join(work, n)
            if os.path.exists(src):
                dst = os.path.join(aside, n)
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                os.replace(src, dst)
        if current:
            for n in os.listdir(current):
                os.replace(os.path.join(current, n), os.path.join(work, n))
            os.rmdir(current)

    return put_back


def renumber_round(work, old, new):
    """This job's round gets the id `new` in place of `old` (another device recorded `old`).
    `work`: the folder its files are in, the work folder or the one they were set aside in."""
    for name, key in ((ROUND_FILE, "log_id"), (TIMES_FILE, "session")):
        path = in_work(work, name)
        if path:
            doc = load_json(path)
            if isinstance(doc, dict) and doc.get(key) == old:
                doc[key] = new
                save_json(doc, path)


SETTING_NAMES = (
    ("the round mix", ("mcqs", "focused", "case", "other_round")),
    ("the session length", ("session_minutes",)),
)
PROFILE_IGNORED = (
    "utc_offset",
    "domain_self_ratings",
    "journey_set_at",
    "aim_set_at",
    "journey_label",
    "aim_tags",
    "onboarded_at",
    "podcast_sources",
    "library",
)


def settings_diff(a, b):
    """The learner's own settings that differ between two ledgers (or what read_summary keeps of
    one): config keys, and profile keys as "profile.<key>"."""
    if not a or not b:
        return set()
    ca, cb, pa, pb = (
        a.get("config") or {},
        b.get("config") or {},
        a.get("profile") or {},
        b.get("profile") or {},
    )
    return {k for k in set(ca) | set(cb) if k != "round_set_at" and ca.get(k) != cb.get(k)} | {
        "profile." + k
        for k in set(pa) | set(pb)
        if k not in PROFILE_IGNORED and pa.get(k) != pb.get(k)
    }


def settings_words(keys):
    """Changed settings in words: "the round mix", "the session length", "your settings", "your profile"."""
    keys, out = set(keys), []
    for name, ks in SETTING_NAMES:
        if keys & set(ks):
            out.append(name)
            keys -= set(ks)
    if any(not k.startswith("profile.") for k in keys):
        out.append("your settings")
    if any(k.startswith("profile.") for k in keys):
        out.append("your profile")
    return " and ".join(out)


def rebase_line(base, fresh, result, renumbered, cmds):
    """The one line a rebase says, or None for a clean one: when this job's round was renumbered
    after another device's; when another device changed the round mix of a round played here (the
    round keeps the mix it was played with); when this job changed a setting another device had
    changed meanwhile (this job's change replaces it). Anything else the other device did stays as
    it did it, and is not mentioned."""
    theirs = settings_diff(base, fresh)
    parts = []
    if renumbered:
        parts.append(
            "Another device saved a round (%s) while this one was open; both are kept, this one after it "
            "as %s." % (renumbered["from"], renumbered["to"])
        )
    if ("save" in cmds or "close" in cmds) and theirs & {"mcqs", "focused", "case", "other_round"}:
        parts.append(
            "Your other device changed the round mix meanwhile; this round kept the mix it was played with."
        )
    both = theirs & settings_diff(fresh, result)
    if both:
        parts.append(
            "Your other device changed %s meanwhile; the change made here replaces it."
            % settings_words(both)
        )
    return " ".join(parts) or None


def write_folder(work, info, folder):
    """The folder adapter: write the publish set into `folder`, in write order (the ledger last),
    each file whole (written beside, then moved into place). Only while the folder's ledger is
    the one this job read there, or the one its last write left: otherwise nothing is written and
    None is returned (another device saved first)."""
    files = publish_set(work, info)
    # a folder kept with its files side by side (state.json, page.json, sessions/…) stays so: one
    # place for each document, never a second ledger under data/
    flat = os.path.isfile(os.path.join(folder, "state.json")) and not os.path.isfile(
        os.path.join(folder, *STATE_PATH.split("/"))
    )

    def place(rel):
        return os.path.join(
            folder, *(rel[5:] if flat and rel.startswith("data/") else rel).split("/")
        )

    ledger = place(STATE_PATH)
    expected = info.get("wrote") or (info.get("read") or {}).get("sha")
    if file_sha(ledger) != expected:
        return None
    for f in files:
        dst = place(f["as"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".cme-tmp"
        shutil.copyfile(f["path"], tmp)
        os.replace(tmp, dst)
    if os.path.isfile(ledger):
        info["wrote"] = file_sha(ledger)
    save_json(info, os.path.join(work, WORK_FILE))
    return [f["as"] for f in files]


def open_work(work, store, version, prefs, today=None, reread=False, at=None, offset=None):
    """Set up the work folder for one job from `store`, the local copy of the learner's store
    as it was just read (the store's layout, or its files side by side). Returns (what was
    noted in work.json, the ledger, what to add to the printed status).
    `reread`: the same job on a fresh read of the store, after a publish was refused because
    the store had moved on. The job's own files stay (answers, feedback, round.json, the next
    round's drafts); what was computed from the old read goes, and the commands are run again.
    `today`: the date given with --today; without it the job's date is the learner's date now
    (learner_today, at the time `at` and the UTC offset `offset` when given), or on a reread the
    date the job already has. An `offset` that differs from the profile's is recorded in the
    ledger, into the publish set (note_utc_offset; `utc_offset_recorded`). The job's date is noted in
    work.json (`started`)."""
    store = os.path.abspath(store)
    if not os.path.isdir(store):
        die("the store copy %s is not a folder: read the store's files into a folder first" % store)
    found, by_content = store_documents(store, by_gen=bool(version))
    ledger = found.get(STATE_PATH)
    if not ledger:
        die(
            "no ledger (%s, or state.json) in the store copy %s. A new learner has none yet: "
            "set up with `init --work %s …`" % (STATE_PATH, store, work)
        )
    st = make_current(load_json(ledger))
    os.makedirs(work, exist_ok=True)
    inside = os.path.relpath(store, os.path.abspath(work)).split(os.sep)[0]
    if inside in JOB_FILES + (EARLIER_DIR,):
        die(
            "the store copy cannot be %s inside the work folder: that name is the engine's. "
            "Read the store into another folder, for example <work>/store" % inside
        )
    extra = {
        "work": os.path.abspath(work),
        "store": store,
        "store_version": version,
        "store_layout": "data" if ledger.endswith(os.path.join("data", "state.json")) else "flat",
        "store_files": [rel for rel in STORE_DOCS if rel in found],
        "store_kind": "page" if version else "folder",
    }
    if by_content:  # saved by the read tool under other names: found by what they hold
        extra["recognised"] = by_content
    if newer_engine(st):  # read-only requests go on; a command that writes is refused
        extra["newer_version"] = newer_version(st)
    earlier = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/")))
    earlier_gen = None
    if earlier:
        try:
            earlier_gen = int(load_json(earlier).get("gen") or 0)
        except (CmeError, AttributeError, TypeError, ValueError):
            earlier_gen = None
    old = work_info(work) if reread else {}
    if reread:
        if not old:
            die("--reread continues a job after a refused publish, and no job is open in %s" % work)
        for name in (PUBLISH_DIR, CLOSE_FROM_FILE, VERIFY_FILE) + OLD_WORK_FILES:
            path = os.path.join(work, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.remove(path)
        prefs = prefs if prefs is not None else work_info(work).get("prefs")
        today = today or parse_date(work_info(work).get("started"))
        extra["reread"] = True
    today = today or learner_today(st["profile"], at, offset) or dt.date.today()
    aside = None if reread else set_aside_earlier_job(work)
    if not reread:  # what a job that wrote nothing left of its reads is not this job's
        for name in (STEPS_DIR, KEPT_DIR):
            if os.path.isdir(os.path.join(work, name)):
                shutil.rmtree(os.path.join(work, name))
    if aside:
        extra["earlier_set_aside"] = aside
        if earlier_gen is not None and earlier_gen > int(st.get("gen") or 0):
            extra["warnings"] = [
                "the store copy (gen %s) is older than the ledger the earlier job in this work "
                "folder wrote (gen %s): read the store again if that job was published; if its "
                "publish failed, its files are in %s"
                % (st.get("gen"), earlier_gen, os.path.join(aside, PUBLISH_DIR))
            ]
    if not version:
        # a folder store is its own store copy, which another device may write to while this job
        # runs: the job works on the ledger as read until it publishes (write_folder checks the folder)
        shutil.copyfile(ledger, os.path.join(work, LEDGER_READ_FILE))
        ledger = os.path.join(work, LEDGER_READ_FILE)
    info = {
        "store": store,
        "state": os.path.abspath(ledger),
        "session_id": st.get("next_id"),
        "version": version,
        "prefs": prefs,
        "started": iso(today),
        "kind": "page" if version else "folder",
        "found": found,
        "read": read_summary(st, found[STATE_PATH]),
        "offset": offset,
        "steps": old.get("steps") or [],
        "job": old.get("job") or new_job_id(),
    }
    if old.get(ENGINE_FILES):  # the job's files under next/ stay, so what is known of them does
        info[ENGINE_FILES] = old[ENGINE_FILES]
    if old.get(LATE_KEY):  # a reflection offered before the round (turn.py): the same job goes on
        info[LATE_KEY] = old[LATE_KEY]
    save_json(info, os.path.join(work, WORK_FILE))
    if note_utc_offset(st, offset):
        write_ledger(work, info, st, today, NEUTRAL, extra)
        extra["utc_offset_recorded"] = offset
    publish_set(work, info)
    return info, st, extra
