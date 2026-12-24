# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The parts of the whole-guideline pass; `whole_claims.py` beside this folder is the way in. Each
part says at its top what it does, and names its commands in `COMMANDS`, {name: (its arguments, its
handler, a line of help)}. A part imports only from those above it (`tests/test_whole_modules.py`),
so that two of them can be changed at once. A new part goes into the map; nothing else has to know
of it. None of it ships."""

# Module map, in import order:
#   base.py      ids, kinds, which claims two reviewers read, the names of a unit's files
#   layout.py    where the files of a run lie, run.json, locks -> split-index
#   state.py     which units are settled, which claims came out right, with their corrections
#   subjects.py  the drugs, classes, tests, devices and procedures a text names
#   doctext.py   the whole text of a document, page by page, from every batch
#   alike.py     the same thing said twice -> dedupe
#   context.py   what stands before and after a unit's own pages, the rest of the document too
#   units_check.py   lines that cannot be right, marked
#   units.py     documents cut into units -> units, unread
#   lint.py      cheap checks of claims by script, notes only -> lint
#   checker.py   a light line made into the bank's claim, or refused -> check
#   search.py    every place of a document that holds given words, claims too -> search
#   review.py    sheets, verdicts, what becomes of each claim -> sheets, verdicts, settle
#   twins.py     close pairs, judged by an agent -> twins
#   sorting.py   what waits instead of going to the bank -> sort
#   corrections.py  what a correction must pass before it counts -> lost
#   filing.py    finished claims into the owner's private bank -> file, file-all
#   trial.py     a batch filed into a throwaway copy of the bank, checked -> close
#   fixes.py     corrections, and lines found by their old text -> mend, fixes, late
#   readings.py  sheets of the readings after a batch -> place-sheets, place-apply, audit-sample
#   safety.py    all claims on one drug beside every warning on it, no sister left out
#                -> safety-drugs, safety-check, safety-sheets, sisters
#   conflicts.py one limit given with two signs, values or units -> conflicts, conflicts-check
#   pictures.py  tables and figures from the page's picture -> pictures-captions, pictures-next,
#                pictures-check, pictures-units, pictures-figures, pictures-left
#   saving.py    the run on a private branch, and back -> save, restore
#   watch.py     what the lead watches -> tokens, problems, strays
#   jobs.py      the queue of a run -> batch, next, advance, status, limit, stop, keep
#   report.py    counts by document -> report
MODULES = (
    "base",
    "layout",
    "state",
    "subjects",
    "doctext",
    "alike",
    "context",
    "units_check",
    "units",
    "lint",
    "checker",
    "search",
    "review",
    "twins",
    "sorting",
    "corrections",
    "filing",
    "trial",
    "fixes",
    "readings",
    "safety",
    "conflicts",
    "pictures",
    "saving",
    "watch",
    "jobs",
    "report",
)
