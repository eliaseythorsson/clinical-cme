# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The joint reading for warnings: a dose true to its page can be dangerous alone, when the
guideline says elsewhere who must not have the drug.

`safety-sheets` prints all finished claims of a document together, corrections applied, in page
order, with `*` before a dose, recommendation or threshold: `safe/<set>/<NN>.txt`, whole documents
to a sheet, and `where.json` with the batch and unit of each claim. One agent reads a sheet
(docs/whole-pass/safety.md) and proposes; a second (docs/whole-pass/second-reader.md) decides."""

import collections
import json
import os

from .base import read_json
from .context import page_of
from .layout import put_json, write_lines
from .readings import in_sheets
from .state import standing

SHEET = 1700  # claims of a sheet at most, unless one document holds more
ACTED_ON = ("dose", "recommendation", "threshold")


def safety_sheets(run, name, batches, size=SHEET):
    """Writes the sheets of a set; [claims a sheet]."""
    claims, tags, where = collections.defaultdict(list), {}, {}
    for b in batches:
        folder = os.path.join(run, b)
        docs = read_json(os.path.join(folder, "meta.json"), {})["docs"]
        for doc, unit, c in standing(folder):
            tags[doc] = docs[doc]["tag"]
            claims[doc].append(c)
            where[c["id"]] = [b, unit or doc]
    sheets = in_sheets([(d, len(claims[d])) for d in sorted(claims)], size) if claims else []
    for i, docs in enumerate(sheets, 1):
        lines = []
        for d in docs:
            lines += ["", "=== %s %s (%d claims)" % (d, tags[d], len(claims[d]))]
            for c in sorted(claims[d], key=lambda c: page_of(c) or 0):
                mark = "*" if c["kind"] in ACTED_ON else "-"
                lines.append("%s p%s %s %s" % (c["id"], page_of(c), mark, c["statement"]))
        write_lines(os.path.join(run, "safe", name, "%02d.txt" % i), lines)
    if sheets:
        put_json(os.path.join(run, "safe", name, "where.json"), where)
    return [sum(len(claims[d]) for d in docs) for docs in sheets]


# ---------------------------------------------------------------- commands


def _args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    p.add_argument("--set", required=True)


def _sheets(a):
    n = safety_sheets(a.folder, a.set, a.batches)
    print(json.dumps({"sheets": len(n), "claims": sum(n), "each": n}))
    return 0


COMMANDS = {"safety-sheets": (_args, _sheets, "all claims of a document, for one joint reading")}
