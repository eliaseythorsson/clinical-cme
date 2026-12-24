# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole text of a document as a run holds it, page by page: the pages of its units in every
batch and the transcriptions of its tables and figures (a checked one before an unchecked)."""

import glob
import os
import re

HEAD = re.compile(r"-+ PDF p\. (\d+)")
# lines of a unit that are not the page's own: a machine's reading of it, and what stands after
NOT_PAGE = re.compile(r"-- recommendations of p\. |---- NOTICES ON THESE PAGES")


def transcriptions(run, doc):
    """{page: the transcription of its tables and figures}."""
    out = {}
    for path in sorted(glob.glob(os.path.join(run, "pics", doc, "p*.[vw].md"))):
        page, kind = re.search(r"p(\d+)\.([vw])\.md$", path).groups()
        if kind == "v" or int(page) not in out:  # .v.md sorts before .w.md
            with open(path, encoding="utf-8") as fh:
                out[int(page)] = fh.read()
    return out


def running_text(run, doc):
    """{page: its text} from the units of every batch; what two batches both hold comes once."""
    out, seen = {}, set()
    for path in sorted(glob.glob(os.path.join(run, "*", "in", doc + "-*.txt"))):
        page = None
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = HEAD.match(line)
                if m:
                    page = int(m.group(1))
                elif NOT_PAGE.match(line):
                    page = None
                elif page and (page, line) not in seen:
                    seen.add((page, line))
                    out.setdefault(page, []).append(line)
    return {p: "".join(lines) for p, lines in out.items()}


def sentences(text, line_by_line=False):
    """The sentences of a page; with `line_by_line` (a transcription) each line is one."""
    end = r"\n" if line_by_line else r"(?<=[.;!?])\s+(?=[A-Z\[(•*-])|\s*[•■▪●]\s*|\n\s*\n"
    parts = re.split(end, text)
    return [x for x in (" ".join(p.split()) for p in parts) if x]
