# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The work folder: one job's scratch folder, its files and the publish set."""

import contextlib
import hashlib
import json
import os
import re
import shutil

from .constants import CLAIMS_SEARCHES_FILE, CLAIMS_SUBMISSION_FILE, ROUND_CLAIMS_FILE
from .layout import (
    BLUEPRINT_PATH,
    CONCEPTS_PATH,
    GUIDELINES_PATH,
    OLD_INDEX_PATH,
    PAGE_PATH,
    PREPARED_PATH,
    STATE_PATH,
    STORE_DIRS,
    review_path,
    session_path,
)
from .ledger import make_current, newer_engine, newer_line
from .misconceptions import BLUEPRINT_FILE, page_blueprint
from .page import page_doc, page_lists, page_named_again, page_put_review, page_put_session
from .utilities import WORK_FILE, CmeError, die, load_json, save_json

# ---------------------------------------------------------------- the work folder
#
# One job is worked on in one scratch folder: a round, or a settings change, a theme change,
# a review, or preparing the next round. `open` (or `start --store`) notes there where the
# local copy of the learner's store is; from then on every command needs only `--work`.
#
# Every file there has a fixed name: WORK_FILES (with the command tables, above) says which
# command writes each and who reads it.
#
# The current ledger of a job is the one in the publish set, or the one read while nothing
# has been written. Any other store file is looked up in the publish set first, then in the
# store copy.


def refuse_newer(st, work=None):
    """Stop before anything is written when the ledger is of a newer format than this engine's.
    With a round's files in the work folder (answers given), the message says they are kept and how
    the round is saved once the plugin is updated (store.md §6)."""
    if not newer_engine(st):
        return
    msg = newer_line(st) + " Nothing was written; the page and read-only requests still work."
    if work and in_work(work, ANSWERS_FILE):
        msg += (
            " The round is not lost and must not be reported as saved: its files stay in the work folder %s. "
            "Once the plugin is updated, read the store again, run `open --work %s --store DIR --reread` "
            "and this command again; if this conversation ends first, hand the learner the round's files "
            "(references/store.md section 6, a record saved by a newer version)."
            % (os.path.abspath(work), work)
        )
    die(msg)


PREPARED_FILES = (
    "sealed_questions.md",
    "sealed_case.md",
    "kit_questions.md",
    "kit_case.md",
    "evidence_questions.md",
    "evidence_case.md",
)
EVIDENCE_FOR = {
    "sealed_questions.md": "evidence_questions.md",
    "sealed_case.md": "evidence_case.md",
}
NEXT_DIR = "next"  # in the work folder: the next round's plan and drafts
# work.json: {name: digest} of the files `claims --fetched` wrote into NEXT_DIR, where the author
# writes too (#756)
ENGINE_FILES = "engine_files"
RECORD_FILE = "record.json"  # written by save: the round record as it was recorded
PLAN_FILE = "plan.json"
KIT_FOR = {"sealed_questions.md": "kit_questions.md", "sealed_case.md": "kit_case.md"}
ANKI_DIR = "anki"  # written by close: the round's released cards, for Anki
ANKI_FILE = "clinical-cme-cards-%s.txt"  # in ANKI_DIR, per session

REQUEST_FILE = "requested_cards.md"  # the cards the learner asked for in this round
REQUEST_EVIDENCE = "evidence_requests.md"  # the checker's verdicts on them (evidence_check.md §8)
BACKFILL_DIR = "backfill"  # in the work folder: plan, sources, kit, evidence
LATE_KEY = "late_reflection"  # work.json: the last saved round's reflection offered before a round (turn.py)
ANSWERS_FILE = "answers.md"  # written by answer, one block per part
ANSWER_PARTS = ("questions", "case", "final", "notes", "reflection")
SEALED_FILES = ("sealed_questions.md", "sealed_case.md")
# The Under the hood explanation (rule 17, ADR 0017): a sealed file of its own in next/, with the evidence
# file the engine writes for its author, and, once it is checked, packed with the round as the learner gets
# it (CONCEPT_READY). In none of the lists above: what goes over the round's files by part (the draft, what the
# examiner opens, the log) never meets it. CHECKED_FILES is for what the round's checker reads.
CONCEPT_FILE = "sealed_concept.md"
CONCEPT_EVIDENCE = "evidence_concept.md"
CONCEPT_READY = "sealed_concept.json"
CHECKED_FILES = SEALED_FILES + (CONCEPT_FILE,)
CONCEPTS_PAST = (
    "concepts_past.jsonl"  # in next/, written by prepare: every concept explained so far (#931)
)
STAGE2_FILE = "stage2.md"  # Stage 2 exactly as sent
FEEDBACK_QUESTIONS_FILE = "feedback_questions.md"
FEEDBACK_FILE = "feedback.md"
ROUND_FILE = "round.json"
REFLECTION_FILE = "reflection.json"
PART_A_FILE = "A.md"  # written by save: part A as it went into the session document
PART_B_FILE = "B.md"
CLOSE_FROM_FILE = (
    "close_from.json"  # written by close: the round before its reflection (close can rerun)
)
OLD_WORK_FILES = (
    "before_save.json",
    "before_close.json",
)  # what 5.0 kept to run save and close again
VERIFY_FILE = "verify.json"
LEDGER_READ_FILE = "ledger_read.json"  # written by open/start on a folder store: the ledger as read
DRAFT_ITEMS_DIR = "draft_items"  # the questions' feedback drafted item by item (#717)
# written by every step of a round: when it happened (issue #47); with it `points`, the round's
# hidden retests once they are out of the plan (issue #755)
TIMES_FILE = "times.json"
PUBLISH_DIR = "publish"
PUBLISH_FILE = "publish.json"
KEPT_DIR = "kept"  # the log documents this job published, for a rebase (issue #57)
STEPS_DIR = "steps"  # the files a step was given, as it was given them
EARLIER_DIR = "earlier"
# what one round leaves in the work folder, and what a whole job leaves
ROUND_FILES = (
    PREPARED_FILES
    + (
        ANSWERS_FILE,
        STAGE2_FILE,
        FEEDBACK_QUESTIONS_FILE,
        FEEDBACK_FILE,
        ROUND_FILE,
        RECORD_FILE,
        REFLECTION_FILE,
        PART_A_FILE,
        PART_B_FILE,
        CLOSE_FROM_FILE,
        VERIFY_FILE,
        PLAN_FILE,
        TIMES_FILE,
        NEXT_DIR,
        DRAFT_ITEMS_DIR,
        "draft_questions.md",  # written by draft (draft.py's DRAFT_FILES)
        "draft.md",
        ANKI_DIR,
        REQUEST_FILE,
        REQUEST_EVIDENCE,
        ROUND_CLAIMS_FILE,
        CLAIMS_SUBMISSION_FILE,
        CLAIMS_SEARCHES_FILE,
        CONCEPT_READY,
    )
    + OLD_WORK_FILES
)
JOB_FILES = ROUND_FILES + (
    BACKFILL_DIR,
    WORK_FILE,
    PUBLISH_FILE,
    PUBLISH_DIR,
    KEPT_DIR,
    STEPS_DIR,
    LEDGER_READ_FILE,
)
REFLECTION_HEADING_RE = re.compile(r"^###\s+Reflection\b", re.M)
ANSWER_MARK_RE = re.compile(r"<!--\s*/?\s*answers\b")
# The write order of the publish set: log entries before the page file that lists them, the
# ledger last, so an interrupted write never leaves a ledger that points at a missing file.
PUBLISH_FIRST = ("data/sessions/", "data/reviews/", "data/testing/")
PUBLISH_LAST = (
    PAGE_PATH,
    "index.html",
    GUIDELINES_PATH,
    CONCEPTS_PATH,
    PREPARED_PATH,
    STATE_PATH,
)


def text_file(sealed):
    """The file that holds a checked part's prepared text: its kit; the explanation is its own."""
    return KIT_FOR.get(sealed, sealed)


def file_digest(path):
    """The SHA-256 of a file, in hex."""
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def engine_file_changed(info, folder, name):
    """Whether `name` in `folder` is no longer as `claims --fetched` wrote it in this job (`info`:
    work.json). A file this job has no digest of is not known to be changed."""
    said = (info.get(ENGINE_FILES) or {}).get(name)
    path = os.path.join(folder, name)
    return said is not None and (not os.path.isfile(path) or file_digest(path) != said)


def work_info(work):
    """What `open` noted in the work folder ({} when no job was opened there)."""
    path = os.path.join(work, WORK_FILE)
    info = load_json(path) if os.path.isfile(path) else {}
    return info if isinstance(info, dict) else {}


def job(args):
    """(work folder, what `open` noted there) for a command that works on an open job."""
    work = args.work
    info = work_info(work)
    if not info:
        die(
            "no job is open in the work folder %s: read the store into a folder and run `open --work %s "
            "--store DIR` first (`start --work %s --store DIR` for a round)" % (work, work, work)
        )
    return work, info


def in_work(work, name):
    """The path of a file in the work folder, or None when it is not there."""
    path = os.path.join(work, name) if work else None
    return path if path and os.path.isfile(path) else None


def store_kind(info):
    """The job's store: "page" (read with a version: the assistant carries the publish set) or
    "folder" (the engine writes it)."""
    return info.get("kind") or ("page" if info.get("version") else "folder")


def store_signs(store):
    """The paths in the folder `store` that only a learner who is set up has: the ledger, the page
    file, a prepared round, check records, the concepts explained, or a session, review or card file."""
    if not store or not os.path.isdir(store):
        return []
    found = [
        rel
        for rel in (
            STATE_PATH,
            PAGE_PATH,
            OLD_INDEX_PATH,
            PREPARED_PATH,
            GUIDELINES_PATH,
            CONCEPTS_PATH,
        )
        if any(
            os.path.isfile(os.path.join(store, *p.split("/"))) for p in (rel, os.path.basename(rel))
        )
    ]
    for d in ("data/sessions", "data/reviews", "sessions", "reviews", "cards"):
        folder = os.path.join(store, *d.split("/"))
        if os.path.isdir(folder) and any(n.endswith(".json") for n in os.listdir(folder)):
            found.append(d)
    return found


def store_copy_file(store, rel):
    """A store file in a local copy of the store: at its store path, or flat (the data/ folder
    left out, or the bare file name), as a read tool may have saved it."""
    if not store:
        return None
    cands = [os.path.join(store, *rel.split("/"))]
    if rel.startswith("data/"):
        cands.append(os.path.join(store, *rel.split("/")[1:]))
    cands.append(os.path.join(store, os.path.basename(rel)))
    return next((p for p in cands if os.path.isfile(p)), None)


def store_file(work, info, rel):
    """The newest version this job has of a store file: the publish set's, else what a rebase put
    back in <work>/kept/, else the store copy's, else None."""
    mine = in_work(work, os.path.join(PUBLISH_DIR, *rel.split("/"))) or in_work(
        work, os.path.join(KEPT_DIR, *rel.split("/"))
    )
    if mine:
        return mine
    found = (info.get("found") or {}).get(rel)
    path = (found if found and os.path.isfile(found) else None) or store_copy_file(
        info.get("store"), rel
    )
    if path and rel.startswith(STORE_DIRS) and work:
        # a log document as this job first read it (<work>/steps/0/): a rebase starts from it, not from
        # the store's copy, which a write of this job that stopped half-way may already have changed
        first = os.path.join(work, STEPS_DIR, "0", *rel.split("/"))
        if not os.path.isfile(first):
            os.makedirs(os.path.dirname(first), exist_ok=True)
            shutil.copyfile(path, first)
    return path


def current_ledger(work, info):
    """(ledger, its path): the ledger in the publish set, else the ledger as it was read."""
    path = in_work(work, os.path.join(PUBLISH_DIR, *STATE_PATH.split("/"))) or info.get("state")
    if not path or not os.path.isfile(path):
        die(
            "no ledger in the work folder %s: run `open --work %s --store DIR` on a fresh read of the store "
            "(for a new learner: `init --work %s …`)" % (work, work, work)
        )
    return make_current(load_json(path)), path


def has_session(st, sid):
    return any(s.get("id") == sid for s in st["sessions"] + st["previous"])


def publish_path(work, rel):
    path = os.path.abspath(os.path.join(work, PUBLISH_DIR, *rel.split("/")))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def publish_json(work, rel, obj):
    """Put a JSON document into the publish set at its store path; returns the local path."""
    path = publish_path(work, rel)
    save_json(obj, path)
    return path


def publish_text(work, rel, text):
    path = publish_path(work, rel)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def publish_bytes(work, rel, data):
    """Put a file into the publish set byte for byte (a font or a picture too)."""
    path = publish_path(work, rel)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def publish_order(rel):
    if rel in PUBLISH_LAST:
        return (2, PUBLISH_LAST.index(rel), rel)
    return (0 if rel.startswith(PUBLISH_FIRST) else 1, 0, rel)


def publish_set(work, info):
    """Rebuild the manifest (<work>/publish.json) from what the publish set holds and return its
    files, [{"as": store path, "path": local file}], in write order: the ledger last."""
    root = os.path.join(work, PUBLISH_DIR)
    rels = []
    for folder, _, names in os.walk(root):
        for n in names:
            if not n.startswith("."):
                rels.append(os.path.relpath(os.path.join(folder, n), root).replace(os.sep, "/"))
    files = [
        {"as": rel, "path": os.path.abspath(os.path.join(root, *rel.split("/")))}
        for rel in sorted(rels, key=publish_order)
    ]
    save_json({"version": info.get("version"), "files": files}, os.path.join(work, PUBLISH_FILE))
    return files


def publish_page(work, info, st, session=None, review=None, fresh=False):
    """Put the page file for the ledger `st` into the publish set (with a new or changed session
    or review document, which is put there too). The lists of past sessions and reviews are
    carried on from the page file this job has (`fresh`: from nothing but the ledger)."""
    lists = page_lists(
        None if fresh else store_file(work, info, PAGE_PATH),
        None if fresh else store_file(work, info, OLD_INDEX_PATH),
    )
    path = store_file(work, info, CONCEPTS_PATH)
    with contextlib.suppress(CmeError):
        page_named_again(lists, (load_json(path) or {}).get("given") if path else None)
    if session:
        publish_json(work, session_path(session["id"]), session)
        page_put_session(lists, session)
    if review:
        publish_json(work, review_path(review["date"]), review)
        page_put_review(lists, review)
    publish_blueprint(work, info, st)
    return publish_json(work, PAGE_PATH, page_doc(st, lists))


def publish_blueprint(work, info, st, always=False):
    """Put data/blueprint.json into the publish set when it is not as the ledger's `blueprint_file`
    says it was last written, and in a folder store when it is missing there. No page store is read
    for it: the ledger says what it holds. Stamps the ledger, which is written with it."""
    doc = page_blueprint(st)
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True)
    said = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    folder = info.get("store") if info.get("kind") == "folder" else None
    missing = bool(folder) and not store_copy_file(folder, BLUEPRINT_PATH)
    if always or missing or st.get(BLUEPRINT_FILE) != said:
        st[BLUEPRINT_FILE] = said
        publish_json(work, BLUEPRINT_PATH, doc)


def job_round(info, st):
    """This job's own round when the ledger records it (the round started, else the round
    closed, in this job); None when a note would fall back to the ledger's last (#730)."""
    for sid in (info.get("session_id"), info.get("closed")):
        if sid and has_session(st, sid):
            return sid
    return None


def job_session(work, info, st, session=None):
    """The session a job's note or addendum belongs to: the one named, else this job's round
    when it is recorded, else the round closed in this job, else the last one in the ledger."""
    if session:
        return session
    own = job_round(info, st)
    if own:
        return own
    log = st["previous"] + st["sessions"]
    if not log:
        die("the ledger holds no session yet")
    return log[-1].get("id")
