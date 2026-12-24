# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole text of a document as a run holds it, page by page: the pages of its units in every
batch and the transcriptions of its tables and figures (a checked one before an unchecked). And
what kind of sentence or page it is, told from its words: a warning, a recommendation, an abstract,
a list of references."""

import collections
import glob
import os
import re

HEAD = re.compile(r"-+ PDF p\. (\d+)")
# lines of a unit that are not the page's own: a machine's reading of it, and what stands after
NOT_PAGE = re.compile(r"-- recommendations of p\. |---- NOTICES ON THESE PAGES")

# what a guideline warns with, the gravest first: a warning names one of these as its strength
WARNS = collections.OrderedDict(
    (name, re.compile(words, re.I))
    for name, words in (
        (
            "withdrawn",
            r"withdrawn|no longer (?:available|licen[sc]ed|marketed|recommended|used|advised)"
            r"|off the market|suspended",
        ),
        ("contraindicated", r"contra-?indicat"),
        (
            "not recommended",
            r"\bnot (?:be )?(?:\w+ly )?(?:recommended|advised|indicated|appropriate|suitable"
            r"|licen[sc]ed|approved|used|given|started|combined|offered)|against"
            r"|\b(?:should|must|do|can|shall|may) ?not\b|\bnever\b|avoid|refrain|harmful|unsafe"
            r"|ineligible",
        ),
        (
            "only if",
            r"\bonly (?:if|when|after|in|with|for|by|once|under)\b|unless|provided that"
            r"|(?:restricted|limited) to|reserved for",
        ),
        (
            "caution",
            r"caution|careful|warning|toxic|fatal|life-threatening|serious adverse|risk of"
            r"|increased risk",
        ),
        (
            "group",
            r"pregnan|breast-?feed|lactat|teratogen|\b(?:renal|kidney|hepatic|liver) "
            r"(?:impairment|failure|insufficiency|dysfunction|disease)|\begfr\b"
            r"|creatinine clearance|\bcrcl\b|cirrhosis|child-pugh|g6pd|allerg|hypersensitiv",
        ),
        (
            "interaction",
            r"interact|concomitant|co-?administ|combin(?:ed|ation|ing) with|concurrent"
            r"|together with",
        ),
        (
            "stop or test first",
            r"\b(?:stop|discontinu|withh[eo]ld|interrupt)|\bbefore (?:starting|initiati|treat"
            r"|giving|use)|prior to|\bbaseline\b|screen(?:ed|ing)? for|\bexclude",
        ),
    )
)
GRAVE = ("withdrawn", "contraindicated", "not recommended")
SUMMARY = re.compile(
    r"\b(?:abstract|executive summary|key (?:points|messages|recommendations)|at a glance"
    r"|summary of (?:the )?recommendations)\b",
    re.I,
)
# a sentence that recommends, where the index read no rows from the page
ADVISES = re.compile(
    r"\b(?:we|is|are) (?:\w+ly )?(?:not )?(?:recommend|suggest)|\b(?:is|are) (?:not |\w+ly )?"
    r"(?:indicated|advised|preferred)|\b(?:should|must) (?:not |\w+ )?(?:be|have|receive|undergo)\b"
    r"|\bmay be considered\b",
    re.I,
)
CITED = re.compile(
    r"\bdoi\b|\bet al\b|\bPMID\b|\b(?:19|20)\d\d ?; ?\d+"
    r"|\b(?:19|20)\d\d\b[^\n]{0,25}\d+ ?(?:\(\d+\))? ?: ?[eES]?\d+",
    re.I,
)
# citations a word, at least, on every page of a part that holds references only. Of 1,005 finished
# parts with claims none has all its pages over 0.008; of 65 without, 10 have them over 0.02
REFERENCES = 0.015
SHORT = 30  # words of a page, at most, that say nothing of what it holds


def only_references(pages):
    """Whether a part's pages, their texts, are lists of references and nothing else."""
    long = [t for t in pages if len(t.split()) > SHORT]
    return bool(long) and all(len(CITED.findall(t)) >= REFERENCES * len(t.split()) for t in long)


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
