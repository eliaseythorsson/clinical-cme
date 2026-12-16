# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Logs: addendum, review-doc; rebuild-page, import; the review's reading files."""

import copy
import json
import os
import re

from .layout import OLD_INDEX_PATH, PAGE_PATH, STATE_PATH, review_path, session_path
from .ledger import make_current
from .page import page_doc, page_lists, page_put_review, page_put_session
from .round_text import PART_A_SECTIONS
from .store import commit
from .utilities import die, iso, load_json, read_text, save_json, today_from
from .work import current_ledger, job, job_session, store_copy_file, store_file

# ---------------------------------------------------------------- logs: addendum, review-doc; rebuild-page, import


def cmd_addendum(args):
    """Append a discussion that continued after the close to a session document (default: the
    last session), into the publish set."""
    work, info = job(args)
    st, _ = current_ledger(work, info)
    sid = job_session(work, info, st, args.session)
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    try:
        add = read_text(args.md).strip()
    except OSError:
        die("file not found: %s" % args.md)
    doc["addendum"] = ((doc.get("addendum") or "").rstrip() + "\n\n" + add).strip() + "\n"
    commit(
        work,
        info,
        {"ok": True, "session": sid, "chars": len(doc["addendum"])},
        files=[(session_path(doc.get("id") or sid), doc)],
        ascii=True,
    )


def layout_file(root, rel, obj):
    """Write a store document into a folder in the store's layout (the maintenance tools)."""
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    save_json(obj, path)
    return {"as": rel, "path": os.path.abspath(path)}


def cmd_rebuild_page(args):
    """Maintenance: rebuild data/page.json in a folder holding the store's layout, from the
    session and review files and the ledger (the old name of this command is `reindex`). A page
    file or an old index already there supplies the entries of sessions whose files are missing."""
    root = args.root
    ledger = os.path.join(root, *STATE_PATH.split("/"))
    if not os.path.exists(ledger):
        die(
            "no ledger at %s: the page file is built from the ledger and the session files" % ledger
        )
    st = make_current(load_json(ledger))
    lists = page_lists(store_copy_file(root, PAGE_PATH), store_copy_file(root, OLD_INDEX_PATH))
    sdir = os.path.join(root, "data", "sessions")
    for fn in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
        if fn.endswith(".json"):
            page_put_session(lists, load_json(os.path.join(sdir, fn)))
    rdir = os.path.join(root, "data", "reviews")
    for fn in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if fn.endswith(".json"):
            page_put_review(lists, load_json(os.path.join(rdir, fn)))
    page = page_doc(st, lists)
    f = layout_file(root, PAGE_PATH, page)
    print(
        json.dumps(
            {
                "ok": True,
                "files": [f],
                "sessions": len(page["sessions"]),
                "reviews": len(page["reviews"]),
            }
        )
    )


def cmd_import(args):
    """Split a page export ({state, sessions, reviews}) into the file layout, ready to publish
    or copy: session and review files first, then the page file, the ledger last."""
    src = load_json(args.export)
    state = src.get("state") if isinstance(src, dict) else None
    if not state:
        die("the export has no 'state' (a Clinical CME page export is {state, sessions, reviews})")
    read = make_current(
        copy.deepcopy(state)
    )  # the page is built from the ledger as the engine reads it; the
    os.makedirs(args.out_dir, exist_ok=True)  # ledger itself is written as it came
    files = []
    lists = {"sessions": [], "reviews": [], "library": []}
    for d in src.get("sessions") or []:
        if not d.get("id"):
            continue
        files.append(layout_file(args.out_dir, session_path(d["id"]), d))
        page_put_session(lists, d)
    for r in src.get("reviews") or []:
        date = r.get("date") or r.get("id")
        if not date:
            continue
        r = dict(r, date=date)
        files.append(layout_file(args.out_dir, review_path(date), r))
        page_put_review(lists, r)
    files.append(layout_file(args.out_dir, PAGE_PATH, page_doc(read, lists)))
    files.append(layout_file(args.out_dir, STATE_PATH, state))
    print(
        json.dumps(
            {
                "ok": True,
                "gen": state.get("gen"),
                "next_id": state.get("next_id"),
                "sessions": len(src.get("sessions") or []),
                "reviews": len(src.get("reviews") or []),
                "files": files,
            },
            indent=1,
            ensure_ascii=False,
        )
    )


def cmd_review_doc(args):
    """Wrap a review report (Markdown) as data/reviews/<date>.json and list it in the page file,
    both into the publish set."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    try:
        text = read_text(args.md)
    except OSError:
        die("file not found: %s" % args.md)
    date = args.date or iso(today)
    doc = {
        "date": date,
        "title": args.title or "CME progress review — %s" % date,
        "headline": args.headline,
        "report": text,
    }
    commit(work, info, {"ok": True, "doc": "reviews/%s" % date}, st, review=doc)


# ---------------------------------------------------------------- the review's reading files


# The transcript's own headings (session_log.md §2 and §3), in lower case: Part A's as `save`
# writes them, then the closing's, which an older document may hold in its transcript. Only these
# end a feedback section (#560): the feedback's own `### ` headings ("Case", "Gap summary",
# "Reflection prompt") stay in it. A qualifier after one is fine (startswith). Part A's feedback
# heading is left out: a heading that starts with "Feedback" starts a feedback section first.
TRANSCRIPT_HEADINGS = tuple(
    h[4:].lower() for h in PART_A_SECTIONS.values() if not h[4:].lower().startswith("feedback")
) + (
    "notes",
    "reflection (verbatim)",
    "discussion (verbatim)",
    "grade changes",
    "coded analysis",
    "errata",
)
HEADING_SPACE_RE = re.compile(r"\s*[—–-]\s*|\s+")  # a dash of any kind, or a run of spaces


def heading_name(line):
    """A `### ` heading's name as TRANSCRIPT_HEADINGS spells it: lower case, a dash of any kind
    as " — ", runs of spaces as one; "### Case - as presented" is "case — as presented"."""
    return HEADING_SPACE_RE.sub(
        lambda m: " — " if m.group().strip() else " ", line[4:].strip().lower()
    )


def without_feedback(transcript):
    """(a transcript without its feedback sections, those sections): a feedback section runs from
    a `### ` heading that starts with "Feedback" to the next of the transcript's own headings
    (TRANSCRIPT_HEADINGS); any other `### ` heading stays in the section it is in.
    Text without such headings (an older session, a summary) is kept whole."""
    kept, feedback, to = [], [], None
    for line in str(transcript or "").splitlines():
        if line.startswith("### "):
            name = heading_name(line)
            if name.startswith("feedback"):
                to = feedback
            elif name.startswith(TRANSCRIPT_HEADINGS):
                to = kept
        (kept if to is None else to).append(line)
    return "\n".join(kept).strip(), "\n".join(feedback).strip()


def cmd_review_files(args):
    """The deep review's reading files (#485): each session document in --dir (default
    <work>/period) as read/<id>.md, its transcript without the feedback as sent, then its closing
    and addendum; the feedback goes to feedback/<id>.md, opened only when a point needs it.
    Writes nothing to the store."""
    work, _ = job(args)
    folder = args.dir or os.path.join(work, "period")
    if not os.path.isdir(folder):
        die("folder not found: %s (read the period's session documents into it first)" % folder)
    files, skipped, total = [], [], {"read": 0, "feedback": 0}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        try:
            doc = load_json(path)
        except (ValueError, OSError):
            doc = None
        if not (isinstance(doc, dict) and doc.get("id") and "transcript" in doc):
            skipped.append(name)
            continue
        sid = os.path.basename(str(doc["id"]))
        kept, feedback = without_feedback(doc.get("transcript"))
        parts = [
            "# %s" % " · ".join(str(x) for x in (sid, doc.get("date"), doc.get("title")) if x),
            kept or "None.",
            "## Closing\n\n%s" % (str(doc.get("closing") or "").strip() or "None."),
        ]
        if doc.get("addendum"):
            parts.append("## Addendum\n\n%s" % str(doc["addendum"]).strip())
        entry = {"id": sid, "read": os.path.join("read", "%s.md" % sid), "feedback": None}
        if feedback:
            entry["feedback"] = os.path.join("feedback", "%s.md" % sid)
            parts.append(
                "Feedback as sent: `%s` (%d characters); open it only when a point needs it."
                % (entry["feedback"], len(feedback))
            )
        for rel, text in ((entry["read"], "\n\n".join(parts)), (entry["feedback"], feedback)):
            if rel:
                os.makedirs(os.path.dirname(os.path.join(folder, rel)), exist_ok=True)
                with open(os.path.join(folder, rel), "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
        entry["chars"] = {"read": len("\n\n".join(parts)), "feedback": len(feedback)}
        for k in total:
            total[k] += entry["chars"][k]
        files.append(entry)
    print(
        json.dumps(
            {"ok": True, "dir": folder, "sessions": files, "chars": total, "skipped": skipped},
            indent=1,
            ensure_ascii=False,
        )
    )
