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
#   context.py   what stands before and after a unit's own pages
#   units_check.py   lines that cannot be right, marked
#   units.py     documents cut into units -> units, unread
#   state.py     which units are settled, which claims came out right, with their corrections
#   alike.py     the same thing said twice -> dedupe
#   checker.py   a light line made into the bank's claim, or refused -> check
#   review.py    sheets, verdicts, what becomes of each claim -> sheets, verdicts, settle
#   twins.py     close pairs, judged by an agent -> twins
#   sorting.py   what waits instead of going to the bank -> sort
#   filing.py    finished claims into the owner's private bank -> file, file-all
#   trial.py     a batch filed into a throwaway copy of the bank, checked -> close
#   fixes.py     corrections, and lines found by their old text -> mend, fixes, late
#   lint.py      cheap checks of finished claims, notes only -> lint
#   readings.py  sheets of the readings after a batch -> place-sheets, place-apply, audit-sample
#   safety.py    all claims of a document, read once for warnings -> safety-sheets
#   pictures.py  tables and figures from the page's picture -> pictures-captions, pictures-next,
#                pictures-check, pictures-units, pictures-figures, pictures-left
#   saving.py    the run on a private branch, and back -> save, restore
#   watch.py     what the lead watches -> tokens, problems, strays
#   jobs.py      the queue of a run -> batch, next, advance, status, limit, stop, keep
#   report.py    counts by document -> report
MODULES = (
    "base",
    "layout",
    "context",
    "units_check",
    "units",
    "state",
    "alike",
    "checker",
    "review",
    "twins",
    "sorting",
    "filing",
    "trial",
    "fixes",
    "lint",
    "readings",
    "safety",
    "pictures",
    "saving",
    "watch",
    "jobs",
    "report",
)
