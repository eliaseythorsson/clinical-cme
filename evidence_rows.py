#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Recommendation rows by rule (issue #249; plan #245): each recommendation of a guideline as
one row, read from the text `pdftotext` gives of the learner's own copy. Nothing here ships with
the plugin, and no row is ever put into this repository, the plugin or a data branch: rows hold
guideline text, so they stay where the learner's library is (`docs/personal-library.md`).

    python3 evidence_rows.py nice|graded|esc|bts FILE.pdf|FOLDER ...  [--json OUT.json]
        Rows per file as a Markdown table (a folder is read for the family's files: `NICE *.pdf`,
        every PDF for `graded`, `ESC *.pdf`, `BTS *.pdf`), with the files that gave none named;
        `--json` writes the rows themselves ({file: [row, ...]}).

    python3 evidence_rows.py read FILE.pdf [--pages 3,7-9] [--no-halves]
        The pages of an ESC guideline the AI pass reads (issue #268; the brief is
        `docs/esc-ai-pass.md`): each page with a recommendation table, whole and by half, as
        -layout gives it. Its size (and about how many tokens) goes to stderr.

    python3 evidence_rows.py merge FILE.pdf AI.jsonl [--json OUT.json]
        The rule's rows of an ESC guideline merged with the model's (`merge`): counts, each
        disagreement on class or level, and each line of the model's file that is not a row.
        `--pages` takes only the rule's rows of those pages, for a model that read only them.

The row. Every family's parser returns a list of dicts in page order with at least

    page      int, the page (from 1) where the recommendation starts
    text      str, its wording as on the page, whitespace collapsed, page furniture removed
    strength  str or None, in the family's own words (below)

and, where the family has them,

    number    str, the guideline's own number for it ("1.6.4")
    section   str or None, the heading of the section it stands in ("1.6 Treating ...")
    dated     str or None, the date the guideline prints with it ("2019, amended 2025")
    class, level   ESC (issue #265): "I", "IIa", "IIb", "III"; "A", "B", "C" (2026 on also
                   "B1", "B2")
    certainty str or None, the grade's certainty part ("B", "moderate", "LoE 2", "II-2")
    grade     str, the marker as printed ("1B", "LoE 2; weak recommendation; 100% agreement")

Families (each a pure function over the pages' text, `<family>_rows(pages)`, and the same over a
file, `<family>(path)`; `PARSERS` names them, for the library builder, issue #266; every
family's rows have the comparison signs a PDF's font garbled put right, `clean_signs`,
issue #321):

    nice   NICE numbered recommendations. strength: "offer" (NICE's strong wording: offer,
           measure, refer, advise, ...), "consider" (its weaker wording) or "do not".
    graded A statement that ends in a strength marker (issue #264): KDIGO's "(1B)" and "(Not
           Graded)" (also BSH, ESE, EXTRIP; "(GRADE 2C, ...)" in UEG, BSH), GRADE in words
           ("(strong recommendation, moderate certainty evidence)", either order: ERS, ESGE,
           ECCO, SSC, ACCP, IAP, EASL 2016), EASL and Baveno "(LoE 2; weak recommendation; ...)"
           and EASL 2018 "(II-2;1)", ESMO "[I, A]". strength: "strong", "weak",
           "conditional" or "not graded" (KDIGO and EASL 1 = strong, 2 = weak), ESMO's letter
           (A to E), None for an EASL/Baveno statement graded by LoE alone. number: its label's
           ("3.6.1", "24", "4-1.2c"), None for a bullet. A sentence that reports another
           guideline's graded recommendation is not a row, nor a statement whose words a
           sign's bar read apart from the sign put out of order (`graded_scrambled`, in the
           files of BAR_SIGN_FILES only; issue #321).
    esc    ESC class-and-level recommendation tables (`esc_rows(plain, whole, left, right)`: the
           pages read without -layout, with it, and by each half), the summary tables (new,
           revised, what to do) left out. strength: the class. Text is kept only as it stands
           whole on the page, so a table the rules cannot read gives no row rather than a wrong
           one; what they miss is for the AI pass (issue #268), which `merge` sets beside them
           (each row then also has `source`, "rule", "ai" or "rule+ai", and `confirmed`).
           A row that starts inside a sentence is left out, and the abbreviations read on
           after a table's last row are cut (`esc_whole`, issue #321).
    bts    BTS marked statements (issue #263), read by column from pdftotext -layout. strength:
           "strong" or "conditional", each perhaps ", by consensus" (GRADE, 2023 on); "grade A"
           to "grade D" (older guidelines; several as printed); or "good practice point".
           `number` where the guideline labels them ("A1", oxygen 2017).

Python 3.8+, standard library only; PDFs need `pdftotext` and `pdfinfo` (poppler-utils).
"""

import argparse
import bisect
import collections
import difflib
import glob
import json
import os
import re
import subprocess
import sys

# ---------------------------------------------------------------- reading a PDF


def pdf_pages(path, layout=False, crop=None, run=subprocess.run):
    """The pages of a PDF as text by `pdftotext` (`layout`: its -layout reading; `crop`: (x, w)
    in points, one column); raises OSError when pdftotext is not there or fails."""
    args = ["pdftotext", "-enc", "UTF-8", "-q"] + (["-layout"] if layout else [])
    if crop:
        args += ["-x", str(crop[0]), "-y", "0", "-W", str(crop[1]), "-H", "3000"]
    done = run(args + [path, "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if done.returncode != 0:
        raise OSError("pdftotext failed: %s" % done.stderr.decode("utf-8", "replace")[:200])
    pages = done.stdout.decode("utf-8", "replace").split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def furniture(pages, share=0.5, least=3):
    """Lines that stand on more than `share` of the pages (and on `least` pages at least): the
    running title, the copyright notice, a page total on its own line."""
    seen = collections.Counter()
    for page in pages:
        seen.update({line.strip() for line in page.splitlines() if line.strip()})
    floor = max(least, int(len(pages) * share) + 1)
    return {line for line, n in seen.items() if n >= floor}


# ---------------------------------------------------------------- tidying a row's text (issue #321)

# Comparison signs a PDF's font gives as other characters. Everywhere: ">_" and "<_" (the sign
# and its bar apart), a double dagger before a figure (at least), "≏" (about).
SIGNS = (
    (re.compile(r">_\s?(?=\d)"), "≥"),
    (re.compile(r"<_\s?(?=\d)"), "≤"),
    (re.compile(r"‡\s?(?=\d)"), "≥"),
    (re.compile(r"≏\s?(?=\d)"), "~"),
)
# Only in the files named (by the start of the file's name, the guideline tag), where the page
# was seen to mean the sign: elsewhere the same characters can be what they look like ("> −2.5").
# The Journal of Hepatology's font sets the at-least sign as ">" with a bar under it, which
# pdftotext reads as "> −" (each EASL file named was compared with its page images, issue #321).
BAR_SIGN_FILES = (
    "Baveno VIII 2026",
    "EASL-EASD-EASO MASLD 2024",
    "EASL ACLF 2023",
    "EASL AIH 2025",
    "EASL HBV 2025",
    "EASL HCC 2024",
    "EASL TIPS 2025",
    "EASL haemochromatosis 2022",
    "EASL hepatic encephalopathy 2022",
    "EASL liver transplantation 2024",
    "EASL-ERN Wilson 2025",
)
SIGNS_OF = (
    (
        BAR_SIGN_FILES,
        (
            # before a figure, a fibrosis stage ("F3") or a grade in Roman figures ("II")
            (re.compile(r">\s?−\s?(?=\d|F\d|[IV]+\b)"), "≥"),
            (re.compile(r"<\s?−\s?(?=\d|F\d|[IV]+\b)"), "≤"),
        ),
    ),
    # these journals' fonts give an en dash between figures as "e" ("3e6 months"); the ESMO
    # files' three places were seen on the page (issue #321)
    (
        ("IAP 2025", "ESMO CIPN 2020", "ESMO bone health in cancer 2020"),
        ((re.compile(r"(?<=\d)e(?=\d)"), "–"),),
    ),
    (
        # ESC ERS PH 2022 and ATS OHS 2019: each place in their rows seen on the page (#321)
        (
            "ESC VA 2022",
            "ESC cardio-oncology 2022",
            "ESC NCS 2022",
            "ESC ERS PH 2022",
            "ATS OHS 2019",
        ),
        (
            (re.compile(r"(?<=[\s(]),\s?(?=\d)"), "<"),  # also "LVEF , 50%"
            (re.compile(r"(?<=[\s(])\.(?=\d)"), ">"),
        ),
    ),
)


def clean_signs(text, name=""):
    """`text` with the comparison signs a font garbled put right (SIGNS, and SIGNS_OF for the
    file `name`)."""
    for pattern, sign in SIGNS:
        text = pattern.sub(sign, text)
    for names, pairs in SIGNS_OF:
        if name.startswith(names):
            for pattern, sign in pairs:
                text = pattern.sub(sign, text)
    return text


def tidy(rows, path):
    """The rows of the file at `path` with their signs put right (`clean_signs`)."""
    name = os.path.basename(path)
    for r in rows:
        r["text"] = clean_signs(r["text"], name)
    return rows


# ---------------------------------------------------------------- NICE: numbered recommendations

# a recommendation's number, alone on its line or with the start of its text; not a reference
# to a run of them ("1.10.2 to 1.10.4", "1.2.3 and 1.2.4")
NICE_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){2,3})(?:\s+(?!(?:to|and|or)\b)([A-Za-z].*))?$")
# a section heading: a shorter number and a capitalised title ("1.6 Treating iron deficiency")
NICE_HEADING = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,2})\.?\s+([A-Z].*)$")
NICE_FOOTER = re.compile(
    r"©\s*NICE|^Page \d+(?: of(?: \d+)?)?$|^\((?:NG|CG|QS|PH|SG)\d+\)$|notice-of-rights|^conditions#"
)
# what ends a recommendation that is not followed by another: the text NICE puts between them
NICE_STOP = re.compile(
    r"^(?:For a short explanation|For more information|Terms used in|"
    r"Rationale and impact|Why the committee made|Context$|Putting this guideline into practice)"
)
# what ends the recommendations themselves: numbers after it are references, old numbers or
# research recommendations
NICE_END = re.compile(
    r"^(?:\d\s+)?(?:Recommendations for research|Research recommendations|"
    r"Rationale and impact|Finding more information|Update information|"
    r"Implementation: getting started)\s*$"
)
# a line that ends this way leads into what follows: a number at the start of the next line is
# a reference ("see recommendation\n1.2.3"), not a new recommendation
NICE_LEADS_ON = re.compile(
    r"(?:\b(?:recommendations?|see|and|or|to|in|of|under|with|from|by)|[,(–-])$", re.I
)
# a heading line ("1 Recommendations", "1.2 Treatment"), which leads into nothing
NICE_ANY_HEADING = re.compile(r"^\d{1,2}(?:\.\d{1,2})?\.?\s+[A-Z][^.]{0,80}$")
NICE_DATED = re.compile(
    r"\[((?:19|20)\d{2}(?:,\s*(?:amended|updated|partially updated)\s+(?:19|20)\d{2}"
    r"(?:\s+and\s+(?:19|20)\d{2})?)?)\]"
)
NICE_LEADING_CLAUSE = re.compile(
    r"^(?:if|for|when|in|at|before|after|during|unless|once|while|where|as|on|from)\b[^,]{0,200},\s*",
    re.I,
)
NICE_DATED_END = re.compile(NICE_DATED.pattern + r"$")
TERMINAL = re.compile(r"[.:;!?)\]]$")


def nice_strength(text):
    """NICE's wording of the recommendation's main clause: "do not", "consider" or "offer"."""
    first = re.split(r"(?<=[.;])\s", text, maxsplit=1)[0]
    main = NICE_LEADING_CLAUSE.sub("", first).lower()
    if re.match(r"(?:do not|don't|never|avoid|stop|must not|should not)\b", main):
        return "do not"
    if re.match(r"(?:consider|think about)\b", main):
        return "consider"
    return "offer"


def _leads_on(prev):
    return bool(NICE_LEADS_ON.search(prev)) and not NICE_ANY_HEADING.match(prev)


def _depth(number):
    return number.count(".") + 1


def _rec_depth(pages, skip):
    """3, or 4 for an older guideline numbered 1.1.1.1 (where 1.1.1 is a heading)."""
    depths = collections.Counter()
    for page in pages:
        for line in page.splitlines():
            m = NICE_NUMBER.match(line.strip())
            if m and line.strip() not in skip:
                depths[_depth(m.group(1))] += 1
    return 4 if depths[4] > depths[3] else 3


def _drop_trailing_heading(lines):
    """A short unpunctuated line after the last sentence is the next section's sub-heading."""
    while (
        len(lines) > 1
        and TERMINAL.search(lines[-2])
        and not TERMINAL.search(lines[-1])
        and len(lines[-1]) <= 80
        and lines[-1][:1].isupper()
    ):
        lines.pop()
    return lines


def nice_rows(pages):
    """The numbered recommendations of a NICE guideline from its pages' text (pdftotext without
    -layout, one string per page): rows {page, number, section, text, strength, dated}.

    Running titles, copyright lines and page numbers are left out wherever they fall, so a
    recommendation that runs over a page, or whose date the footer splits ("[2019," at the foot
    of one page, "amended 2025]" at the top of the next), reads whole. A number is a new
    recommendation when it stands at the start of a line (alone or with its text) at the
    guideline's depth, the line before does not lead into it, and it does not start a run of
    references; a number that comes again (a summary before the body) keeps its later text."""
    skip = furniture(pages)
    depth = _rec_depth(pages, skip)
    rows, cur, lines, section, prev = {}, None, [], None, ""

    def close():
        nonlocal cur, lines
        if cur is not None:
            text = " ".join(" ".join(_drop_trailing_heading(lines)).split())
            if len(text) > 25:
                dated = NICE_DATED.search(text)
                cur.update(
                    text=text,
                    strength=nice_strength(text),
                    dated=" ".join(dated.group(1).split()) if dated else None,
                )
                rows.pop(cur["number"], None)
                rows[cur["number"]] = cur
        cur, lines = None, []

    ended, total_next = False, False
    for n, page in enumerate(pages, 1):
        for raw in page.splitlines():
            s = raw.strip()
            if total_next and s.isdigit():  # "Page 18 of" with its total on the next line
                total_next = False
                continue
            if total_next and re.match(r"^of \d+$", s):  # "Page 15", then "of 61" (issue #321)
                total_next = False
                continue
            total_next = bool(re.match(r"^Page \d+(?: of)?$", s)) or (total_next and not s)
            if not s or s in skip or NICE_FOOTER.search(s) or ended:
                continue
            if NICE_END.match(s):
                close()
                ended = True
                continue
            m = NICE_NUMBER.match(s)
            if m and _depth(m.group(1)) == depth and not _leads_on(prev):
                close()
                cur, lines = {"page": n, "number": m.group(1), "section": section}, []
                if m.group(2):
                    lines.append(m.group(2))
            else:
                h = NICE_HEADING.match(s)
                if h and _depth(h.group(1)) < depth and not _leads_on(prev):
                    close()
                    if _depth(h.group(1)) == depth - 1:
                        section = "%s %s" % (h.group(1), h.group(2).rstrip(" .0123456789"))
                elif NICE_STOP.match(s):
                    close()
                elif cur is not None:
                    lines.append(s)
                    if s.endswith("]") and NICE_DATED_END.search(" ".join(lines[-3:])):
                        close()  # the date is a recommendation's last word
            prev = s
    close()
    return sorted(rows.values(), key=lambda r: tuple(int(x) for x in r["number"].split(".")))


def nice(path):
    """`nice_rows` of a NICE PDF."""
    return tidy(nice_rows(pdf_pages(path)), path)


# ---------------------------------------------------------------- graded: a statement and its strength marker

# The markers, each at the end of the statement it grades. KDIGO's grade, also used by BSH, ESE
# and EXTRIP: "(1B)", "(2D)", "(Not Graded)"; with the word: "(Grade 1B)", "(GRADE 2C, strong
# agreement)".
GRADED_KDIGO = (
    r"\((?:Grade\s+|GRADE\s+)?(?P<k_strength>[12])(?P<k_certainty>[A-D])\s*(?:,[^()]{0,60})?\)"
)
GRADED_NOT = r"\((?P<not_graded>Not\s+Graded)\)"
# EASL and Baveno: "(LoE 2; weak recommendation; modified; 100% agreement)", a statement without a
# strength "(LoE 3; new; 100% agreement)"; EASL 2018: "(II-2;1)"
GRADED_LOE = r"\(LoE\s*(?P<l_certainty>[1-5])(?P<l_rest>(?:\s*[;,]\s*[^();]{1,40}){0,4})\)"
GRADED_EASL18 = r"\((?P<e_certainty>I|II-[123]|III)\s*;\s*(?P<e_strength>[12])\)"
# GRADE in words: "(strong recommendation, moderate certainty evidence)", "[weak
# recommendation, low certainty of evidence]", "Strong recommendation, high quality evidence."
# and the other way round, "(moderate quality evidence; weak recommendation)"
_CERTAINTY = r"(?:very\s+low|low|moderate|high)"
_EVIDENCE = r"(?:[\s-]+(?:certainty|quality|level))?(?:\s+(?:of\s+)?evidence)?"
GRADED_WORDS = (
    r"[(\[]?(?P<g_strength>strong|conditional|weak)\s+recommendation\s*[,;]\s*"
    r"(?P<g_certainty>" + _CERTAINTY + r")" + _EVIDENCE + r"(?:[^()\[\]\n]{0,60}[)\]])?"
)
GRADED_WORDS_REV = (
    r"[(\[]?(?P<r_certainty>" + _CERTAINTY + r")" + _EVIDENCE + r"\s*[,;]\s*"
    r"(?P<r_strength>strong|conditional|weak)\s+recommendation(?:[^()\[\]\n]{0,60}[)\]])?"
)
# ESMO: level and grade, "[I, A]", "[II, B]"
GRADED_ESMO = r"\[(?P<s_certainty>I|II|III|IV|V)\s*,\s*(?P<s_strength>[A-E])\]"
GRADED_MARK = re.compile(
    "|".join(
        [
            GRADED_KDIGO,
            GRADED_NOT,
            GRADED_LOE,
            GRADED_EASL18,
            GRADED_ESMO,
            "(?i:%s)" % GRADED_WORDS,
            "(?i:%s)" % GRADED_WORDS_REV,
        ]
    )
)
# where a statement starts, at the start of a line: a label ("Recommendation 3.6.1:", "Statement
# 4-1.2c.", "R12"), its number ("3.8.", "24.", "2.2.1:", "c."), or a bullet (a symbol
# font's private-use one too)
GRADED_LABEL = re.compile(
    r"^(?:(?:Recommendations?|Statements?)\s*(?:(?P<lnum>\d+(?:[-.]\d+)*[a-z]?)\s*[:.]?|[:.])(?=\s|$)"
    r"|R(?P<rnum>\d+(?:\.\d+)*)\s*[:.]?(?=\s|$)"
    r"|(?:(?P<num>\d{1,3}(?:\.\d{1,3})+[a-z]?)\s*[:.]?|(?P<one>\d{1,3}|[a-h])[.)])"
    r"(?=\s+[A-Z\u201c\"(]|\s*$)"
    r"|(?P<bullet>[\u2022\u25cf\u25aa\u25a0\u25e6\u25cb\u25ba\uf000-\uf0ff\x02-])(?=\s|$))",
    re.M,
)
# a sentence's end, with the reference numbers after its full stop: the next one starts after it
GRADED_SENTENCE = re.compile(r"[.!?](?:\d{1,3}(?:[,\u2013-]\d{1,3})*)?\s+(?=[A-Z\u201c\"(])")
# a sentence that says what the grading system means, not what to do
GRADED_DESCRIBES = re.compile(
    r"\b(?:recommendations?|grades?|grading|levels?|evidence|quality|certainty|strength|LoE)\b"
    r"[^.]{0,40}?\b(?:indicates?|implies|means|denotes|is defined as|refers to|"
    r"(?:was|were|is|are) (?:graded|rated|classified|downgraded|upgraded))\b"
    r"|\bGRADE (?:system|approach|methodology|framework)\b",
    re.I,
)
# a sentence that reports what another guideline recommends: its grade is that guideline's
GRADED_QUOTES = re.compile(
    r"(?<!this )(?<!present )(?<!our )\bguidelines?\s+(?:\w+\s+){0,2}?"
    r"(?:recommend(?:s|ed)?|suggest(?:s|ed)?|advised?|advises|reported)\b",
    re.I,
)
# a status label a table of statements prints beside each one (SSC): page furniture when the
# document has it on lines of its own
GRADED_STATUS = r"(?:Carryover|Revised|New)\.?"
GRADED_STATUS_LINE = re.compile(r"^%s$" % GRADED_STATUS)
GRADED_STATUS_END = re.compile(r"(?<=\S)\s+%s$" % GRADED_STATUS)
GRADED_NUMBERED = re.compile(r"^\d{1,3}\.\s")  # the first line of a numbered statement
# a line that ends on a word the sentence goes on from: a blank after it is a column break
GRADED_GOES_ON = re.compile(
    r"\b(?:with|in|of|for|to|and|or|the|a|an|by|from|that|than|as|on|at)$", re.I
)
# a word that names the statement before its text, after its number ("22. Recommendation: ...")
GRADED_LEAD = re.compile(r"^(?:Recommendations?|Statements?)\s*:\s*")
GRADED_WINDOW = 1500  # the most text a statement takes before its marker
# A sign set with a bar under it (the Journal of Hepatology's at-least sign) can come out of
# pdftotext on two lines, the bar left behind and the words around it read out of order: a line
# that ends with the bar alone ("with a level −"), or one that starts with the bar and a figure
# where the line before does not end with the sign (issue #321)
GRADED_BAR_LEFT = re.compile(r"(?:^|\s)−$")
GRADED_BAR_FIRST = re.compile(r"^−\s?\d")
GRADED_SIGN_END = re.compile(r"[<>]$")


def graded_scrambled(text):
    """[(start, end)] of `text` around each place where pdftotext read a sign's bar apart from
    its sign (GRADED_BAR_LEFT, GRADED_BAR_FIRST): the line with the bar and the lines on either
    side, where the words around it may be out of order."""
    spans, lines, pos = [], [], 0
    for line in text.split("\n"):
        lines.append((pos, pos + len(line), line.strip()))
        pos += len(line) + 1
    for i, (_, _, s) in enumerate(lines):
        before = lines[i - 1][2] if i else ""
        if GRADED_BAR_LEFT.search(s) or (
            GRADED_BAR_FIRST.match(s) and not GRADED_SIGN_END.search(before)
        ):
            spans.append((lines[max(0, i - 1)][0], lines[min(len(lines) - 1, i + 1)][1]))
    return spans


def graded_grade(m):
    """The strength, certainty and the marker as printed, of a GRADED_MARK match."""
    g = m.groupdict()
    raw = " ".join(m.group(0).split()).strip("()[] ")
    if g["k_strength"]:
        strength, certainty = ("strong", "weak")[int(g["k_strength"]) - 1], g["k_certainty"]
    elif g["not_graded"]:
        strength, certainty = "not graded", None
    elif g["l_certainty"]:
        found = re.search(r"\b(strong|weak|conditional)\b", g["l_rest"] or "", re.I)
        strength, certainty = (found.group(1).lower() if found else None), "LoE " + g["l_certainty"]
    elif g["e_strength"]:
        strength, certainty = ("strong", "weak")[int(g["e_strength"]) - 1], g["e_certainty"]
    elif g["s_strength"]:
        strength, certainty = g["s_strength"], g["s_certainty"]
    else:
        strength = (g["g_strength"] or g["r_strength"]).lower()
        certainty = " ".join((g["g_certainty"] or g["r_certainty"]).lower().split())
    return {"strength": strength, "certainty": certainty, "grade": raw}


def _graded_text(lines):
    """The document as one string with its page furniture left out, and where each page starts."""
    skip = furniture(lines)
    labelled = (
        sum(
            1
            for page in lines
            for raw in page.splitlines()
            if GRADED_STATUS_LINE.match(raw.strip())
        )
        >= 3
    )
    out, starts, pos = [], [], 0
    for page in lines:
        starts.append(pos)
        kept = []
        for raw in page.replace("­", "").splitlines():
            s = raw.strip()
            if s in skip or re.match(r"^(?:Page )?\d{1,4}(?: of \d+)?$", s):
                continue
            if labelled:  # the status labels of a table of statements (issue #321)
                if GRADED_STATUS_LINE.match(s):
                    continue
                if GRADED_NUMBERED.match(s):  # beside the statement's first line
                    s = GRADED_STATUS_END.sub("", s)
            # a bullet some PDFs give as a control character; elsewhere such a character is a space
            s = re.sub(r"[\x00-\x08\x0e-\x1f]", " ", re.sub(r"^[\x00-\x08\x0e-\x1f]", "\u2022", s))
            kept.append(s)
        chunk = "\n".join(kept) + "\n\n"
        out.append(chunk)
        pos += len(chunk)
    return "".join(out), starts


def _graded_start(text, lo, hi, reach=None):
    """Where the statement before text[hi] starts, at or after lo; and its number, if labelled.
    A blank line followed by a small letter is a page or column break inside the statement, not
    its start. A bullet's lead-in is looked for back to `reach` (before lo, the previous marker,
    which may close the bullet before it)."""
    end = hi
    while True:
        seg = text[lo:end]
        label = None
        for m in GRADED_LABEL.finditer(seg):
            label = m
        blank = seg.rfind("\n\n")
        if label is not None and label.start() > blank:
            letter = (label.group("one") or "").isalpha()
            if letter or (
                label.group("bullet") and text[lo + label.end() : hi].lstrip()[:1].islower()
            ):
                lead_lo = lo if reach is None else max(0, min(lo, reach))
                found = _graded_lead_in(text, lead_lo, lo + label.start(), lo + label.end())
                if found[2] is not None or not letter:
                    if letter:  # "7.5." then "a." is 7.5a
                        found = (found[0], (found[1] or "") + label.group("one"), found[2])
                    return found
            num = label.group("lnum") or label.group("rnum") or label.group("num")
            return lo + label.end(), num or label.group("one"), None
        before = text[lo : lo + blank].rstrip("\n").rsplit("\n", 1)[-1] if blank >= 0 else ""
        if blank >= 0 and (
            text[lo + blank : hi].lstrip()[:1].islower()
            # a labelled line cut off by the blank: a column break inside the statement
            or (GRADED_LABEL.match(before) and not TERMINAL.search(before))
            # a line that goes on ("in patients with", then the next column; issue #321)
            or GRADED_GOES_ON.search(before)
        ):
            end = lo + blank
            continue
        start = lo + blank + 2 if blank >= 0 else lo
        break
    # unlabelled: its last sentence only (a sentence ending right before the marker is that one)
    body = text[start:hi].rstrip()
    ends = [m.end() for m in GRADED_SENTENCE.finditer(body) if m.start() < len(body) - 1]
    return start + (ends[-1] if ends else 0), None, None


def _graded_lead_in(text, lo, bullet, after):
    """A bullet or lettered item that goes on a sentence ("We suggest strategies that include:"
    then "- using X (2D);"): the start of the item, its number, and the sentence that leads into
    it (None if none), if a line before it ends with a colon with only such items between."""
    colon = max(text.rfind(":\n", lo, bullet), text.rfind(": \n", lo, bullet))
    between = text[colon + 1 : bullet] if colon >= 0 else ""
    kind = "bullet" if GRADED_LABEL.match(text, bullet).group("bullet") else "one"
    if colon < 0 or any(not m.group(kind) for m in GRADED_LABEL.finditer(between)):
        return after, None, None
    start, number, _ = _graded_start(text, lo, colon + 1)
    return after, number, " ".join(text[start : colon + 1].split())


def _graded_list_after(text, at):
    """The list a statement's marker leads into ("... for the following (1A):" and its bullets),
    as text to add to the row; "" when the marker is not followed by a colon. A list whose
    bullets stand on lines of their own, each item after a blank line, is read to the first
    line after a blank that is not its bullet (issue #323)."""
    colon = re.match(r"[ \t]*:[ \t]*\n", text[at:])
    if not colon:
        return ""
    out = [":"]
    lines = text[at + colon.end() :].split("\n")
    i, alone, waiting = 0, None, False  # alone: the bullet of a list set on lines of its own
    while i < len(lines):
        line = lines[i]
        label = GRADED_LABEL.match(line)
        if waiting and line.strip():  # the item after a bullet on a line of its own
            out[-1] = line.strip()
            waiting = False
        elif label and label.group("bullet"):
            item = line[label.end() :].strip()
            if not item and alone in (None, label.group("bullet")):
                alone, waiting = label.group("bullet"), True  # its text after a blank line
            out.append(item)
        elif line.strip() and len(out) > 1 and not label and line.strip()[:1].islower():
            out[-1] += " " + line.strip()  # an item that runs over a line
        elif not line.strip() and (waiting or _bullet_alone_next(lines, i, alone)):
            pass  # a blank line inside a list whose bullets stand on lines of their own
        else:
            break
        i += 1
    out = [x for x in out if x]
    return " ".join(" ".join(out).split()) if len(out) > 1 else ""


def _bullet_alone_next(lines, i, bullet):
    """Whether the next line after the blank lines from lines[i] is `bullet` alone."""
    if bullet is None:
        return False
    for line in lines[i:]:
        if line.strip():
            return line.strip() == bullet
    return False


def graded_rows(pages, bar_signs=False):
    """Statements that carry a strength marker, from a guideline's pages' text (pdftotext without
    -layout, one string per page): rows {page, number, text, strength, certainty, grade}.

    A statement ends at its marker (GRADED_MARK) and starts at its label, number or bullet at the
    start of a line, or else at the start of its sentence (after a blank line or the previous
    marker); a second marker straight after the first's clause ("... (2C) or in septic shock
    (2C)") extends the same row. A statement that says what a grade means is left out, and one
    that comes again (a summary before the body) keeps its first place. A statement read
    where a sign's bar came apart from its sign (`graded_scrambled`) is left out: its words may
    be out of order. Only with `bar_signs`, for a file whose font sets such a sign
    (BAR_SIGN_FILES): elsewhere a line can start with a negative figure ("−2.5")."""
    text, starts = _graded_text(pages)
    scrambled = graded_scrambled(text) if bar_signs else []
    # prev: the row the last marker closed, None when it was left out, False before the first
    rows, seen, prev_end, prev = [], set(), 0, False
    for m in GRADED_MARK.finditer(text):
        lo = max(prev_end, m.start() - GRADED_WINDOW)
        between = text[prev_end : m.start()]
        grade = graded_grade(m)
        if (
            prev is not False
            and lo == prev_end
            and len(between) < 400
            and "\n\n" not in between
            and not GRADED_LABEL.search(between)
            and re.match(r"\s*(?:[a-z,;]|or\b|and\b)", between)
            and not GRADED_SENTENCE.search(between)
        ):
            if prev:  # not when that row was left out (a statement that came again)
                prev["text"] = " ".join((prev["text"] + " " + text[prev_end : m.end()]).split())
                prev["grade"] += "; " + grade["grade"]
            prev_end = m.end()
            continue
        start, number, lead = _graded_start(text, lo, m.start(), m.start() - GRADED_WINDOW)
        prev_end = m.end()
        prev = None
        statement = GRADED_LEAD.sub(
            "", " ".join(((lead or "") + " " + text[start : m.start()]).split())
        )
        if (
            len(statement) < 25
            or GRADED_DESCRIBES.search(statement)
            or GRADED_QUOTES.search(statement)
            or any(a < m.end() and start < b for a, b in scrambled)
        ):
            continue
        key = re.sub(r"[^a-z0-9]+", "", statement.lower())
        if key in seen:
            continue
        seen.add(key)
        page = bisect.bisect_right(starts, start)
        whole = GRADED_LEAD.sub("", " ".join(((lead or "") + " " + text[start : m.end()]).split()))
        whole += _graded_list_after(text, m.end())
        prev = dict(page=page, number=number, text=whole, **grade)
        rows.append(prev)
    return rows


def graded(path):
    """`graded_rows` of a PDF."""
    bar_signs = os.path.basename(path).startswith(BAR_SIGN_FILES)
    return tidy(graded_rows(pdf_pages(path), bar_signs), path)


# ---------------------------------------------------------------- ESC: class and level tables

# a class and level cell: "I  A", "IIa  B", and the 2026 levels "B1", "B2"
ESC_CELL = r"(I|IIa|IIb|III)\s{1,14}([ABC][12]?)"
ESC_CELL_END = re.compile(r"\s{2,}" + ESC_CELL + r"\s*$")
ESC_CELL_ONLY = re.compile(r"^\s*" + ESC_CELL + r"\s*$")
# what the publisher prints over the page: the copyright mark beside a table, the download line
ESC_FURNITURE = re.compile(
    r"(?:©\s*(?:The )?|(?<![\w/]))ESC(?:/[A-Z]+)*\s*20\d\d(?![\w/-]| (?:ESC|Guidelines|guidelines))"
    r"|Downloaded from \S+.*?by guest on \d{1,2} \w+ \d{4}"
)
# the dotted rule between the columns (2018 to 2021), which pdftotext gives as ".." on each line
ESC_DOTS = re.compile(r"(?<!\S)\.{2,3}(?!\S)")
ESC_SKIP = re.compile(r"^(?:Continued|(?:\d{1,5}\s+)?ESC Guidelines(?:\s+\d{1,5})?|\d{1,5})$")
# the table's header row: "Recommendations    Classa    Levelb"
ESC_HEADER = re.compile(r"\bClass\W{0,2}a?\W{0,2}\s+Level\W{0,2}b?\b")
ESC_HEADER_ALONE = re.compile(r"^Recommendations?$")
# a table's caption: "Recommendation Table 12 — Recommendations for ..." (2023 on), or
# "Recommendations for ..." above the header row (before), numbered or not
ESC_CAPTION = re.compile(
    r"Recommendation Table \d+\b.*|"
    r"^(?:\d+(?:\.\d+)*\.?\s+)?Recommendations? (?:for|on|in|regarding|about|to)\b.*"
)
# the summary tables, which repeat the body's recommendations: new, revised, what to do
ESC_SUMMARY = re.compile(
    r"^(?:Table \d+\.?\s+)?(?:\d+(?:\.\d+)*\.?\s+)?(?:Selected\s+)?"
    r"(?:(?:New|Revised|Changed)(?:\s+major)?\s+recommendations|What is new|"
    r"[‘'\"]?What to do[’'\"]? and [‘'\"]?what not to do|Changes in recommendations)",
    re.I,
)
# a line that ends a recommendation: a full stop or closing bracket, then reference numbers or a
# footnote letter; not an abbreviation that only looks like the end
ESC_ENDS = re.compile(r"[.)\]][a-z]{0,2}(?:\s?[\d,–-]+)?$")
ESC_NOT_END = re.compile(r"\b(?:e\.g|i\.e|vs|cf|incl|approx|al|Fig|No)\.$")
ESC_CITATIONS = re.compile(r"^[\d,–\-\s]+$")
ESC_TRAILING_CITATIONS = re.compile(r"(?<=\D[.)\]])\s?(?:[a-z]{1,2}\s?)?[\d,–-]+$")
# rotated text in the margin leaves one or two characters at the start of a column's line
ESC_MARGIN = re.compile(r"^\s?[^\s•]{1,2}\s{3,}(?=\S)")


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _words(text):
    return " %s " % " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _stands_whole(lines, page):
    """Whether a row's text stands whole in the page's plain reading (`_norm` of it and
    `_words` of it): as one run, or else line by line, each line whole words in one run. Some
    PDFs (ESC HF 2026) give a table's cells in a scrambled order without -layout, so the row
    is not one run; a line mixed with the other column's text, or cut off mid-word where a
    table spans the half of the page read, is still not on it."""
    norm, words = page
    if _norm(" ".join(lines)) in norm:
        return True
    for line in lines:
        tokens = _words(ESC_TRAILING_CITATIONS.sub("", line)).split()
        # a footnote letter pdftotext put on a line of its own sits on its word in `plain`
        if tokens and not re.search(
            " " + " ".join(re.escape(t) + "[a-z]?" for t in tokens) + " ", words
        ):
            return False
    return True


def _esc_join(lines):
    """The lines of a cell as one text: hyphenated words rejoined, whitespace collapsed (and
    the control character some PDFs give for a hyphen made a hyphen)."""
    text = " ".join(" ".join(lines).replace("\x02", "-").split())
    text = re.sub(r"([a-z])- (?!(?:or|and|to)\b)([a-z])", r"\1\2", text)
    return re.sub(r"(\w)- (?!(?:or|and|to)\b)(\w)", r"\1-\2", text)


class _EscReader:
    """One stream of layout pages (the whole page, or its columns in reading order), read for
    rows; its section carries over the page break of a table marked Continued."""

    def __init__(self, whole, split=False):
        self.whole = whole  # the whole page, whose lines may hold both columns
        self.split = split  # rows end where a new sentence starts, full stop or not
        self.section, self.summary, self.caption = None, False, None

    def _may_end(self, buf):
        """Read by sentence, a row may end without a full stop, but not on a word that leads on."""
        return self.split and bool(buf) and not ESC_LEADS_ON.search(buf[-1][1])

    def page(self, text):
        """[(section, text, lines, class, level)] of one page of the stream."""
        out, buf, cells = [], [], []  # buf: [(indent, line)]
        ended = False

        def close(emit=True):
            nonlocal ended
            if emit and buf and len(set(cells)) == 1 and not self.summary:
                lines = _esc_drop_heading([s for _, s in buf])
                indents = [i for i, s in buf[len(buf) - len(lines) :]]
                rec = ESC_TRAILING_CITATIONS.sub("", _esc_join(lines))
                if not TERMINAL.search(rec):  # "... treatment decisions25,26"
                    rec = ESC_GLUED_TAIL.sub("", rec)
                if (
                    40 <= len(rec) <= 900
                    and re.match(r"[A-Z0-9(]", rec)
                    # one cell, not lines of the two columns in turn
                    and (not self.whole or max(indents) - min(indents) <= 3)
                ):
                    out.append((self.section, rec, lines, cells[0][0], cells[0][1]))
            buf[:], cells[:] = [], []
            ended = False

        for raw in text.splitlines():
            line = ESC_DOTS.sub(lambda m: " " * len(m.group(0)), ESC_FURNITURE.sub("", raw))
            line = line.rstrip()
            only = ESC_CELL_ONLY.match(line)
            if only:
                if buf:
                    cells.append(only.groups())
                continue
            line = ESC_MARGIN.sub(lambda m: " " * len(m.group(0)), line)
            if not line.strip():
                continue
            end = ESC_CELL_END.search(line)
            s = (line[: end.start()] if end else line).strip()
            indent = len(line) - len(line.lstrip())
            if ESC_SKIP.match(s):
                continue
            # a margin mark, a footnote mark or reference numbers on a line of their own
            if len(s) <= 2 or ESC_CITATIONS.match(s):
                if end and buf:
                    cells.append(end.groups())
                continue
            if ESC_TABLE_END.match(s):  # the abbreviations and footnotes under a table
                close(ended or self._may_end(buf))
                continue
            if ended:  # the row ended on the line before unless this line carries on its sentence
                ended = False
                if not re.match(r"[a-z]", s):
                    close()
            elif self.split and buf and re.match(r"[A-Z]", s) and ESC_GLUED.search(buf[-1][1]):
                close()  # "... CTEPH105" then "CT pulmonary angiography is ..."
            elif (
                self.split
                and buf
                and re.match(r"[A-Z][a-z]", s)
                and not ESC_LEADS_ON.search(buf[-1][1])
            ):
                if cells:
                    close()
                else:  # a heading over the rows that follow
                    buf[:] = []
            if ESC_HEADER.search(s) or (ESC_HEADER_ALONE.match(s) and not end):
                if self.caption:
                    cap = re.sub(
                        r"\s*\(see (?:also )?Evidence Tables?[^)]*\)?\s*$",
                        "",
                        _esc_join(self.caption),
                    )
                    self.section, self.summary = cap, False
                else:  # a title of another wording just above the header row
                    title = []
                    for _, t in reversed(buf):
                        if TERMINAL.search(t):
                            break
                        title.insert(0, t)
                    # not the list of abbreviations under the table before, nor a recommendation
                    if (
                        0 < len(title) <= 3
                        and len(_esc_join(title)) <= 200
                        and ";" not in title[-1]
                        and not REC_VERB.search(_esc_join(title))
                    ):
                        self.section = _esc_join(title)
                        self.summary = bool(ESC_SUMMARY.match(self.section))
                self.caption = None
                buf[:], cells[:] = [], []
                continue
            if ESC_SUMMARY.match(s) and not end:
                self.section, self.summary, self.caption = s, True, None
                buf[:], cells[:] = [], []
                continue
            cap = ESC_CAPTION.search(s)
            if cap and not end and not s.endswith("."):
                self.caption = [cap.group(0)]
                buf[:], cells[:] = [], []
                continue
            if self.caption is not None:
                if len(self.caption) < 5:
                    self.caption.append(s)
                    continue
                self.caption = None  # no header row followed: it was a sentence
            if end:
                cells.append(end.groups())
            if not self.whole and re.search(r"\S\s{4,}\S", s):
                # a table with a column of labels before the recommendations ("CKD", "Cancer")
                s = re.split(r"\s{4,}", s)[-1]
            buf.append((indent, s))
            if ESC_ENDS.search(s) and not ESC_NOT_END.search(s):
                ended = True
        close(ended or self._may_end(buf))  # a row the page cuts off is not whole
        return out


# the lines under a table: its abbreviations ("CCB, calcium channel blocker; CO, ..."; "AVB =
# atrioventricular block;") and the footnotes on class and level
ESC_TABLE_END = re.compile(
    r"^(?:(?:[A-Z][\w/+-]*|[a-z]+(?:\.[a-z]+)+\.?)(?: [\w/+-]+)?"
    r"(?:, (?!(?:and|or|the|in|with|which|who|as|but)\b)[a-z][^;]*;| = [a-z])|"
    r"[a-z]?\s?(?:Class of recommendation|Level of evidence)\.?$)"
)
# reference numbers set against the last word, which end a recommendation without a full stop
ESC_GLUED = re.compile(r"[A-Za-z)](?:\d{2,}|\d+(?:[,–-]\d+)+)$")
ESC_GLUED_TAIL = re.compile(r"(?<=[A-Za-z)])(?:\d{2,}|\d+(?:[,–-]\d+)+)$")
# a line that leads into the next: a new sentence does not start after it
ESC_LEADS_ON = re.compile(
    r"(?:[-,;:(–/]|\b(?:a|an|the|of|to|in|on|at|by|for|from|with|and|or|as|than|that|is|are|be|"
    r"if|who|whom|which|when|where|after|before|during|without|within|into|per|vs|e\.g\.|i\.e\.))$",
    re.I,
)
REC_VERB = re.compile(r"\b(?:recommended|indicated|considered|should|must|may)\b", re.I)


def _esc_drop_heading(lines):
    """A line before the text that heads a group of recommendations ("Suspected PE without
    haemodynamic instability"): shorter than a wrapped line, or followed by a capitalised word
    and holding no verb of a recommendation."""
    lines = list(lines)
    while len(lines) > 1:
        width = max(len(x) for x in lines)
        first, nxt = lines[0], lines[1]
        if re.search(r"[-,;:(]$", first) or not nxt[:1].isupper():
            break
        if len(first) < 0.6 * width or (
            re.match(r"[A-Z][a-z]", nxt) and not REC_VERB.search(first)
        ):
            lines.pop(0)
        else:
            break
    return lines


def _esc_read(plain, whole, left, right, split):
    clean = [ESC_FURNITURE.sub("", p) for p in plain]
    clean = [(_norm(p), _words(p)) for p in clean]
    found, seen = [], set()
    whole_reader, column_reader = _EscReader(True, split), _EscReader(False, split)
    for n in range(len(whole)):
        views = [(column_reader, v[n]) for v in (left, right) if n < len(v)]
        views += [(whole_reader, whole[n])]
        for reader, text in views:
            for section, rec, lines, cls, level in reader.page(text):
                key = _norm(rec)
                if (n, key) in seen or n >= len(clean) or not _stands_whole(lines, clean[n]):
                    continue
                seen.add((n, key))
                found.append(
                    {
                        "page": n + 1,
                        "section": section,
                        "text": rec,
                        "class": cls,
                        "level": level,
                        "strength": cls,
                    }
                )
    return _drop_cut(found)


def _drop_cut(rows):
    """Of two rows on a page where one's text is the start of the other's, the longer: the same
    recommendation read in two views, one of which cut it short."""
    keys = [(r["page"], _norm(r["text"])) for r in rows]
    return [
        r
        for r, (page, key) in zip(rows, keys)
        if not any(p == page and k != key and k.startswith(key) for p, k in keys)
    ]


def esc_rows(plain, whole, left=(), right=()):
    """The recommendations of an ESC guideline's class-and-level tables: rows {page, section,
    text, class, level, strength} (strength is the class).

    `plain` is pdftotext's reading of each page without -layout; `whole` with -layout, and `left`
    and `right` the same of each half of the page, so that a table in one column of a two-column
    page reads without the other column's text. A row is a recommendation's lines up to the one
    that ends it (a full stop, then reference numbers), holding one class and level cell, whether
    the cell stands at the end of a line or on a line of its own; it is kept only when its text
    stands whole in `plain` of its page (`_stands_whole`), which a row mixed with the other
    column's text, or cut where a table spans the half read, does not.
    Rows of the summary tables (new, revised, what to do and what not to do) are left out;
    a section is the caption of the table the row stands in.

    Some guidelines (ESC/ERS PH 2022) end their recommendations without a full stop. The
    document is therefore read twice, once with rows ending at a full stop and once also where a
    line starts a new sentence (a capitalised word after a line that does not lead on), and the
    reading with more rows is kept: the second would cut a row of a document with full stops at
    a capitalised name ("Heart Team"), so it is not mixed into the first."""
    by_stop = _esc_read(plain, whole, left, right, split=False)
    by_sentence = _esc_read(plain, whole, left, right, split=True)
    return by_sentence if len(by_sentence) > 1.5 * len(by_stop) else by_stop


def pdf_halves(path, run=subprocess.run):
    """The crops (x, w) of the left and right half of a PDF's first page, in the points
    `pdftotext -x -W` takes: from the left of the media box, split at the middle of the crop
    box (a page whose crop box sits inside a larger media box, ESC CVD prevention 2021, has its
    columns off the media box's middle). A4 when `pdfinfo` cannot say."""
    x0, x1, c0, c1 = 0.0, 595.0, 0.0, 595.0
    try:
        done = run(
            ["pdfinfo", "-box", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False
        )
        info = done.stdout.decode("utf-8", "replace")
    except OSError:
        info = ""
    box = r"%s:\s+([\d.]+)\s+[\d.]+\s+([\d.]+)"
    m, c = re.search(box % "MediaBox", info), re.search(box % "CropBox", info)
    if m:
        x0, x1 = float(m.group(1)), float(m.group(2))
        c0, c1 = (float(c.group(1)), float(c.group(2))) if c else (x0, x1)
    mid = int((c0 + c1) / 2)
    return (0, mid + 6), (mid - 6, int(x1) - mid + 12)


def esc_views(path):
    """(plain, whole, left, right) of an ESC PDF: the four readings `esc_rows` takes."""
    left, right = pdf_halves(path)
    return (
        pdf_pages(path),
        pdf_pages(path, layout=True),
        pdf_pages(path, layout=True, crop=left),
        pdf_pages(path, layout=True, crop=right),
    )


# the abbreviations under a table, read on after its last row: "AF, atrial fibrillation; BP, ..."
ESC_LEGEND = re.compile(
    r"(?<=[.)\]])(?:[a-z]{1,2}(?=[,\d\s]))?(?:,?\d[\d,\u2013-]*)?\s+"
    r"(?:[A-Za-z][\w./+-]{0,14}, [^;.]{2,90}; )+[A-Za-z][\w./+-]{0,14}, [^;]{2,90}\.?$"
)


def starts_mid_sentence(text):
    """Whether a row's text starts inside a sentence: with an opening bracket's content, or a
    plain small-lettered word (not "i.v.", "e-cigarettes", "mTOR" or "β-blockers")."""
    first = text.split(" ", 1)[0]
    return text[:1] == "(" or bool(re.match(r"^[a-z]{2,}[,;:]?$", first))


def esc_whole(rows):
    """ESC rows fit to keep: the abbreviations read on after a table's last row cut off
    (ESC_LEGEND), and a row that starts inside a sentence left out (issue #321)."""
    out = []
    for r in rows:
        text = ESC_LEGEND.sub("", r["text"])
        if starts_mid_sentence(text):
            continue
        out.append(dict(r, text=text))
    return out


def esc(path):
    """`esc_rows` of an ESC PDF, read whole and by column, kept as `esc_whole` keeps them."""
    return tidy(esc_whole(esc_rows(*esc_views(path))), path)


# ---------------------------------------------------------------- ESC: the AI pass (issue #268)

# A model reads the pages of an ESC guideline that hold its recommendation tables
# (`esc_pass_pages`, printed by the `read` command) under the brief `docs/esc-ai-pass.md`, and
# returns one JSON object per recommendation, as AI_FIELDS. `merge` then sets its rows beside the
# rule's: where both read a recommendation with the same class and level, the rule's wording is
# kept (it stands whole on the page) with source "rule+ai" and confirmed 1; a recommendation only
# the model read is kept with source "ai", unconfirmed; where the two read a different class or
# level, the rule's row is kept as it was (source "rule", unconfirmed) and the disagreement is
# listed for the owner to settle, never guessed. The model's rows are guideline text: they are
# kept in the library folder (AI_FOLDER), never in this repository.
ESC_CLASSES = ("I", "IIa", "IIb", "III")
ESC_LEVELS = ("A", "B", "C", "B1", "B2")
AI_FIELDS = ("page", "section", "text", "class", "level", "unsure", "note")
# where the model's rows for a library file are kept: `_rows/<file's name without .pdf>.ai.jsonl`
# in the library folder (a folder whose name starts with "_" is not read as documents)
AI_FOLDER = "_rows"
AI_SUFFIX = ".ai.jsonl"
# how alike a rule row's words and a model row's must be for the two to be one recommendation
# (Dice's coefficient of their sets of words), and how far apart their pages may be
AI_MATCH = 0.7
AI_PAGES = 1
GAP = re.compile(r" {5,}")
ESC_CELL_ANY = re.compile(r"(?:^|\s{2,})" + ESC_CELL + r"\s*$", re.M)


# a class or a level standing alone between gaps (or a line's ends): a cell beside the other
# column's text, a class and its level on lines of their own, or set wider apart than ESC_CELL
ESC_CLASS_LOOSE = re.compile(r"(?:^|(?<=\s\s))(?:I|IIa|IIb|III)(?=\s\s|\s*$)", re.M)
ESC_LEVEL_LOOSE = re.compile(r"(?:^|(?<=\s\s))[ABC][12]?(?=\s\s|\s*$)", re.M)


def esc_pass_pages(whole):
    """The pages (from 1) the AI pass reads: those whose -layout reading has a table's header
    row or a class and level cell, so that a table continued over a page break is read whole;
    and a page after one read that has a class and a level standing alone (ESC_CLASS_LOOSE,
    ESC_LEVEL_LOOSE): a table continued without its header row, whose cells stand beside the
    other column's text or on lines of their own (issue #307)."""
    pages = []
    for n, text in enumerate(whole):
        if (
            ESC_HEADER.search(text)
            or ESC_CELL_ANY.search(text)
            or (
                pages
                and pages[-1] == n
                and ESC_CLASS_LOOSE.search(text)
                and ESC_LEVEL_LOOSE.search(text)
            )
        ):
            pages.append(n + 1)
    return pages


def esc_pass_text(whole, left=(), right=(), pages=None):
    """What the AI pass reads: each page of `pages` (by default `esc_pass_pages`) as -layout
    gives the whole page, then (when given) each half, under a line that names the page and the
    view; a run of five spaces or more is cut to four. Page furniture (the download line, the
    copyright mark) and the dotted rule between the columns (2018 to 2021) are left out."""

    def clean(text):
        # a run of spaces is kept as a gap of four: the columns and the cells stay apart, and
        # the page costs a third of the tokens its -layout spacing would
        lines = [
            GAP.sub("    ", ESC_DOTS.sub("", ESC_FURNITURE.sub("", line)).rstrip())
            for line in text.splitlines()
        ]
        return "\n".join(line for line in lines if line.strip())

    out = []
    for p in pages if pages is not None else esc_pass_pages(whole):
        if not 1 <= p <= len(whole):
            continue
        out.append("=== page %d · whole page ===\n%s" % (p, clean(whole[p - 1])))
        for name, view in (("left half", left), ("right half", right)):
            if p <= len(view) and view[p - 1].strip():
                out.append("=== page %d · %s ===\n%s" % (p, name, clean(view[p - 1])))
    return "\n\n".join(out) + "\n"


def ai_rows(text):
    """(rows, problems) of the model's answer: JSON lines (or one JSON list) of AI_FIELDS. A row
    is {page, section, text, class, level, strength, unsure} (strength is the class); one that
    lacks a page or a text, or whose class or level is not ESC's, is not a row but a problem
    ("line 4: class 'IIc'")."""
    text = text.strip()
    items = []
    if text.startswith("["):
        try:
            items = [(n + 1, x) for n, x in enumerate(json.loads(text))]
        except ValueError as e:
            return [], ["not JSON: %s" % e]
    else:
        for n, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("```"):
                continue
            try:
                items.append((n, json.loads(line)))
            except ValueError:
                items.append((n, None))
    rows, problems = [], []
    for n, x in items:
        if not isinstance(x, dict):
            problems.append("line %d: not a JSON object" % n)
            continue
        page, words = x.get("page"), " ".join(str(x.get("text") or "").split())
        cls, level = str(x.get("class") or "").strip(), str(x.get("level") or "").strip()
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            problems.append("line %d: page %r" % (n, page))
        elif not words:
            problems.append("line %d: no text" % n)
        elif cls not in ESC_CLASSES:
            problems.append("line %d: class %r" % (n, cls))
        elif level not in ESC_LEVELS:
            problems.append("line %d: level %r" % (n, level))
        else:
            section = " ".join(str(x.get("section") or "").split()) or None
            rows.append(
                {
                    "page": page,
                    "section": section,
                    "text": words,
                    "class": cls,
                    "level": level,
                    "strength": cls,
                    "unsure": bool(x.get("unsure")),
                }
            )
    return rows, problems


def _word_set(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _alike(a, b):
    a, b = _word_set(a), _word_set(b)
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


# what may stand between a row's words in a page's plain reading: its class and level cell, a
# footnote letter, reference numbers (left out of the page and the row alike)
_CELL_WORDS = {"i", "iia", "iib", "iii", "a", "b", "c", "b1", "b2", "d", "e"}


def _bare(text):
    words = re.findall(r"[a-z0-9]+", ESC_FURNITURE.sub("", text).replace("\x02", "").lower())
    return "".join(w for w in words if w not in _CELL_WORDS and not w.isdigit())


def on_page(text, page):
    """Whether a row's text stands on its page (the plain reading) word for word, in order: its
    words one run of the page's, the class and level cell, footnote letters and reference
    numbers that pdftotext may set among them left out of both, and the spaces between words
    too (so that a word hyphenated at a line's end, with the cell between its halves, reads
    whole)."""
    bare = _bare(text)
    return bare != "" and bare in _bare(page)


def _tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _aligned(mine, theirs):
    """How many of `mine` (a rule row's words) and `theirs` (the model's) stand word for word
    from the start, a footnote letter of the rule's ("mmHgc", "mmHg, c") passed over."""
    i = j = 0
    while i < len(mine) and j < len(theirs):
        if mine[i] == theirs[j] or (
            len(mine[i]) > 1 and mine[i][-1] in "abcdefgh" and mine[i][:-1] == theirs[j]
        ):
            i, j = i + 1, j + 1
        elif len(mine[i]) == 1 and mine[i] in "abcdefgh":
            i += 1
        else:
            break
    return i, j


def ai_wording(rule_text, ai_text):
    """Why the model's wording is a row's in place of the rule's, or None: "start" where the
    rule's is the end of the model's (the rule cut the row's start off); "end" where it is the
    start of the model's, which goes on (the rule cut the row's end, at a page or a list's first
    item); "heading" where the model's is the end of the rule's and what the rule has before it
    is a sub-heading of the table (no verb of a recommendation, no sentence's end) read into the
    row (issues #321, #323)."""
    mine, theirs = _norm(rule_text), _norm(ai_text)
    if len(theirs) > len(mine) and theirs.endswith(mine):
        return "start"
    words, its = _tokens(rule_text), _tokens(ai_text)
    i, j = _aligned(words, its)
    if i == len(words) and len(words) >= 6 and j < len(its):
        return "end"
    i, j = _aligned(words[::-1], its[::-1])
    lead = len(words) - i
    if j == len(its) and len(its) >= 4 and 0 < lead <= 20:
        # the rule's text up to the start of the model's first word
        cut = [m.end() for m in re.finditer(r"[A-Za-z0-9]+", rule_text)][lead - 1]
        heading, rest = rule_text[:cut], rule_text[cut:].lstrip()
        if (
            not REC_VERB.search(heading)
            and not re.search(r"[.;:!?]\W*$", heading)
            and re.match(r"[A-Z0-9]", rest)
        ):
            return "heading"
    return None


def merge(rule, ai, plain=None, rule_only=True):
    """(rows, report) of one guideline's rule rows and the model's rows (`ai_rows`).

    A model row and a rule row are one recommendation when their pages are at most AI_PAGES
    apart and their words alike by AI_MATCH or more, each paired once, the most alike first.
    Rows, in page order: a pair that agrees on class and level is the rule's row with source
    "rule+ai" and confirmed 1; a pair that does not is the rule's row as it was (source "rule",
    confirmed 0) and is listed under `disagree`; a rule row the model did not read is "rule",
    and a model row the rule did not read is "ai", both unconfirmed. `plain` (the pages read
    without -layout, as `esc` reads them) lets the report say how many of the model-only rows
    stand whole on their page (`ai_whole`): their wording is then the page's.

    Where the rule's wording of an agreeing pair is the end of the model's (the rule cut the
    row's start off), its start (the rule cut its end), or the model's with a table's
    sub-heading before it (`ai_wording`), the model's is kept (the report's `ai_wording` counts
    them); such a pair with one class and level is one recommendation however unlike their
    words are. `rule_only` False leaves
    out the rule rows the model did not read: where a model read every table, they were found
    to be the rule's misreadings (issues #269, #321); the report counts them all the same.

    report: {rule, ai, agree, disagree: [{page, id_text, rule: [class, level], ai: [...]}],
    rule_only, ai_only, ai_unsure, ai_wording, ai_whole}."""
    pairs = []
    for i, a in enumerate(ai):
        for j, r in enumerate(rule):
            if abs(a["page"] - r["page"]) <= AI_PAGES:
                score = _alike(a["text"], r["text"])
                if (
                    score < AI_MATCH
                    and (a["class"], a["level"]) == (r.get("class"), r.get("level"))
                    and ai_wording(r["text"], a["text"])
                ):
                    score = AI_MATCH  # one row cut short or headed, read whole by the other
                if score >= AI_MATCH:
                    pairs.append((-score, abs(a["page"] - r["page"]), i, j))
    pairs.sort()
    of_ai, of_rule = {}, {}
    for _, _, i, j in pairs:
        if i not in of_ai and j not in of_rule:
            of_ai[i], of_rule[j] = j, i
    out, disagree, whole, wording = [], [], 0, 0
    for j, r in enumerate(rule):
        row = dict(r, source="rule", confirmed=0)
        if j not in of_rule and not rule_only:
            continue
        if j in of_rule:
            a = ai[of_rule[j]]
            if (a["class"], a["level"]) == (r.get("class"), r.get("level")):
                row.update(source="rule+ai", confirmed=1)
                if ai_wording(r["text"], a["text"]):
                    row["text"] = a["text"]
                    wording += 1
            else:
                disagree.append(
                    {
                        "page": r["page"],
                        "text": r["text"],
                        "rule": [r.get("class"), r.get("level")],
                        "ai": [a["class"], a["level"]],
                    }
                )
        out.append((r["page"], 0, j, row))
    for i, a in enumerate(ai):
        if i in of_ai:
            continue
        row = {k: a[k] for k in ("page", "section", "text", "class", "level", "strength")}
        row.update(source="ai", confirmed=0)
        out.append((a["page"], 1, i, row))
        if (
            plain is not None
            and a["page"] <= len(plain)
            and on_page(a["text"], plain[a["page"] - 1])
        ):
            whole += 1
    out.sort(key=lambda x: x[:3])
    rows = [x[3] for x in out]
    count = collections.Counter(r["source"] for r in rows)
    report = {
        "rule": len(rule),
        "ai": len(ai),
        "agree": count["rule+ai"],
        "disagree": disagree,
        "rule_only": len(rule) - len(of_rule),
        "ai_wording": wording,
        "ai_only": count["ai"],
        "ai_unsure": sum(1 for a in ai if a.get("unsure")),
    }
    if plain is not None:
        report["ai_whole"] = whole
    return rows, report


def ai_file(folder, rel):
    """Where the model's rows for the library file `rel` are kept in `folder`."""
    stem = os.path.splitext(rel.replace("\\", "/"))[0]
    return os.path.join(folder, AI_FOLDER, *(stem + AI_SUFFIX).split("/"))


def with_ai(rows, path):
    """(rows, report) of a document's rule rows and the model's rows in the file `path` (a
    missing file: the rows as they are, report None), without the rule rows the model did not
    read (`merge`, `rule_only` False). Problems with the file's lines are in the
    report (`problems`, how many)."""
    if not os.path.isfile(path):
        return rows, None
    with open(path, encoding="utf-8") as f:
        ai, problems = ai_rows(f.read())
    merged, report = merge(rows, ai, rule_only=False)
    report["problems"] = len(problems)
    return tidy(merged, path), report  # the model's rows too; the file is named after the PDF


def merge_report(name, report, problems=()):
    """The merge of one file as Markdown: the counts, then each disagreement (page, the rule's
    class and level, the model's, the row's first words) and each problem of the model's file."""
    out = [
        "%s: %d rule rows, %d read by the model; %d agree (rule+ai), %d disagree, %d rule only, "
        "%d model only (%s%d marked unsure)"
        % (
            name,
            report["rule"],
            report["ai"],
            report["agree"],
            len(report["disagree"]),
            report["rule_only"],
            report["ai_only"],
            "%d stand whole on their page; " % report["ai_whole"] if "ai_whole" in report else "",
            report["ai_unsure"],
        )
    ]
    for d in report["disagree"]:
        out.append(
            "  disagree p. %d: rule %s %s, model %s %s: %s"
            % (d["page"], d["rule"][0], d["rule"][1], d["ai"][0], d["ai"][1], d["text"][:70])
        )
    for p in problems:
        out.append("  problem: %s" % p)
    return "\n".join(out)


# ---------------------------------------------------------------- BTS: marked statements

# a statement's mark at the start of its line: the recommendation's arrow or bullet (BMJ's
# text doubles it: "►►"), the good practice point's tick; or a label ("A1: ...", oxygen 2017)
BTS_MARK = re.compile(r"^(►►?|➢➢?|▸|✓✓?)(?:\s+(.*))?$")
BTS_LABEL = re.compile(r"^([A-Z]\d{1,2}):\s+(\S.*)$")
# the grade printed at a recommendation's end: GRADE's strength (2023 on), or an older
# guideline's grade A to D ("(D)", "Grade D", "(grade A for COPD, grade D for other conditions)")
BTS_GRADE = re.compile(
    r"\s*(?:\((?P<grade>Strong|Conditional)(?P<consensus>\s*[—–-]\s*by\s+consensus)?\)"
    r"|\((?P<letter>[A-D])\)|\bGrade (?P<word>[A-D])|\((?P<words>grade [A-D][^()]{0,80})\))\.?$"
)
BTS_FOOTER = re.compile(
    r"\bet al\. Thorax \d{4}|^Thorax: first published|^Protected by copyright|^i?\d{1,3}$"
)
BTS_TERMINAL = re.compile(r"[.:;!?)\]][\d,–-]*$")  # a sentence's end, with its references
# a heading that ends whatever statement runs before it
BTS_HEADING = re.compile(r"^(?:Recommendations?|Good practice points?)\b")
# where the summary of recommendations starts, and where the body after it starts
BTS_SUMMARY = re.compile(r"^(?:\d+\s+)?summary of (?:the )?(?:guideline|recommendations)", re.I)
BTS_BODY = re.compile(
    r"^(?:\d+(?:\.\d+)?\s+)?(?:introduction|methodology|scope of the guideline)", re.I
)
# a recommendation in parts: a stem ending in a colon, then dashed or bulleted parts, each
# graded (the first part ends the stem's row; each next part is a row of its own, the stem first)
BTS_STEM = re.compile(r"^(.{10,400}?:)\s*(?:–|•)\s")
BTS_PART = re.compile(r"^(?:–+|•)\s*(\S.*)$")
# the legend of the tick in the methods, not a point
BTS_LEGEND = re.compile(r"^(?:Advised|Recommended) best practice based on the clinical experience")
BTS_LONGEST = 1500  # characters: a marked line with no grade by then was not a recommendation
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u200b": ""}


def bts_strength(m):
    """The strength in BTS's words from a `BTS_GRADE` match: "strong" or "conditional" (with
    ", by consensus"), or "grade A" to "grade D" (the grades as printed, where there are several)."""
    if m.group("grade"):
        return m.group("grade").lower() + (", by consensus" if m.group("consensus") else "")
    if m.group("words"):
        return " ".join(m.group("words").split())
    return "grade " + (m.group("letter") or m.group("word"))


def bts_join(lines):
    """Lines as one text: a hyphen the line break made (`cytolog-` / `ical`) goes; a word's own
    hyphen, which BMJ marks with a soft hyphen (`high-\\u00ad` / `risk`), stays."""
    text = ""
    for line in lines:
        if text.endswith("-\u00ad"):
            text = text[:-1] + line
        elif text.endswith("-") and line[:1].islower() and text[-2:-1].isalpha():
            text = text[:-1] + line
        else:
            text = (text + " " + line) if text else line
    return " ".join(text.replace("\u00ad", "").split())


def _bts_words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def _bts_likeness(words, theirs):
    """How much a body row's words (`theirs`) repeat a summary row's (`words`): the share of the
    words in order (`difflib`'s ratio), of the body's cut to the summary's count and a few (a body
    row may run on into the text after it), or the share of the body's own words that the summary
    has in order (a body row may stop short), whichever is most."""
    ratios = [
        difflib.SequenceMatcher(None, words, w, autojunk=False).ratio()
        for w in (theirs, theirs[: len(words) + 3])
    ]
    if len(theirs) >= 6:
        blocks = difflib.SequenceMatcher(None, words, theirs, autojunk=False).get_matching_blocks()
        ratios.append(sum(b.size for b in blocks) / len(theirs))
    return max(ratios)


def _bts_twins(summary, body, same):
    """The body's rows that repeat one of the summary's (same strength, `_bts_likeness` `same` or
    more), each summary row taken once, the closest pairs first."""
    pairs = []
    for i, s in enumerate(summary):
        words = _bts_words(s["text"])
        for j, b in enumerate(body):
            if s["strength"] == b["strength"]:
                ratio = _bts_likeness(words, _bts_words(b["text"]))
                if ratio >= same:
                    pairs.append((-ratio, i, j))
    taken, twins = set(), set()
    for _, i, j in sorted(pairs):
        if i not in taken and j not in twins:
            taken.add(i)
            twins.add(j)
    return twins


def bts_rows(pages, same=0.6):
    """The marked statements of a BTS guideline from its pages' text (pdftotext -layout, read one
    column after the other): rows {page, text, strength}, and `number` where the guideline
    labels them ("A1").

    A recommendation starts at its mark (or label) and ends at its grade, which is left out of
    the text; a mark that reaches no grade (the front matter's arrows) gives no row, and a tick
    whose text ends in a grade is a recommendation. A good practice point starts at its tick
    and ends at the next mark or heading, at a blank line (or the page's end) after a sentence's
    end (not a colon, which leads into its list), or at a line back at the tick's indent (after a
    sentence's end, or once its text has hung indented under the tick, as BMJ sets it); its
    strength is "good practice point". Running titles, the citation footer and page numbers are
    left out wherever they fall. A recommendation in parts (a stem ending in a colon, then dashed
    or bulleted parts, each with its grade) is a row per part, each with the stem before it.

    BTS prints its statements twice, in a summary at the front and again in the body, where the
    wording is often shortened ("PSP"): a body row that repeats a summary row (`_bts_twins`) is
    left out, so each statement is one row with the summary's page and wording; a body row with
    no twin in the summary stays."""
    skip = furniture(pages)
    rows = []
    region = "body"  # until a summary heading is seen
    cur = None  # {"page", "lines", "kind": "rec" | "gpp", "number"?}
    stem = None  # the stem of a recommendation in parts, while its parts go on

    def close(strength=None):
        nonlocal cur, stem
        stem = None
        if cur is not None:
            text = bts_join(cur["lines"])
            if cur["kind"] == "gpp" and len(text) > 25 and not BTS_LEGEND.match(text):
                strength = "good practice point"
            if strength and text and not text.endswith("?"):  # a question is a heading
                row = {"page": cur["page"], "text": text, "strength": strength}
                if cur.get("number"):
                    row["number"] = cur["number"]
                rows.append((cur["region"], row))
                parts = BTS_STEM.match(text) if cur["kind"] == "rec" else None
                stem = parts and (parts.group(1), cur)
        cur = None

    def gpp_done():
        # not at a colon: a point that leads into its list goes on with it (issue #323)
        return (
            cur
            and cur["kind"] == "gpp"
            and cur["lines"]
            and BTS_TERMINAL.search(cur["lines"][-1])
            and not cur["lines"][-1].endswith(":")
        )

    for n, page in enumerate(pages, 1):
        for raw in page.splitlines():
            s = raw.strip()
            indent = len(raw) - len(raw.lstrip())
            for k, v in LIGATURES.items():
                s = s.replace(k, v)
            if not s:
                if gpp_done():
                    close()
                continue
            if s in skip or BTS_FOOTER.search(s):
                continue
            if BTS_SUMMARY.match(s):
                close()
                region = "summary"
                continue
            if region == "summary" and BTS_BODY.match(s):
                close()
                region = "body"
                continue
            m, lab = BTS_MARK.match(s), BTS_LABEL.match(s)
            if m or lab:
                close()
                gpp = bool(m) and m.group(1).startswith("✓")
                cur = {"page": n, "lines": [], "kind": "gpp" if gpp else "rec", "region": region}
                cur.update(indent=indent, hangs=False)
                if lab:
                    cur["number"] = lab.group(1)
                body = m.group(2) if m else lab.group(2)
                if body:
                    cur["lines"].append(body)
            elif BTS_HEADING.match(s):
                close()
            elif cur is None and stem and BTS_PART.match(s):
                (text, was), part = stem, BTS_PART.match(s).group(1)
                cur = dict(was, page=n, lines=[text, "– " + part])
            elif cur is not None:
                if indent > cur["indent"]:
                    cur["hangs"] = True
                elif cur["kind"] == "gpp" and (cur["hangs"] or gpp_done()):
                    close()  # back at the tick's indent: the text after the point
                    continue
                cur["lines"].append(s)
            if cur is not None and cur["lines"]:
                joined = bts_join(cur["lines"])
                g = BTS_GRADE.search(joined)
                if g:  # the grade is the recommendation's last word (a tick's too, if graded)
                    cur.update(lines=[joined[: g.start()].rstrip()], kind="rec")
                    close(bts_strength(g))
                elif len(joined) > BTS_LONGEST:
                    cur = None
        if gpp_done():  # the page's end is a blank line too
            close()
    close()
    summary = [r for where, r in rows if where == "summary"]
    body = [r for where, r in rows if where == "body"]
    twins = _bts_twins(summary, body, same)
    kept = summary + [r for j, r in enumerate(body) if j not in twins]
    return sorted(kept, key=lambda r: r["page"])


GAP = re.compile(r"(?<=\S)\s{3,}(?=\S)")


def column_cuts(lines, share=0.4):
    """Where a page set in columns (pdftotext -layout) divides: the positions that fall in a gap
    (three spaces or more between text) of a `share` of the lines with a gap or more; in each run
    of them, the position in the most gaps (the leftmost of equals). A table over the page's
    width, or a mark's space before its text, is in too few lines' gaps to divide it."""
    gaps = [[m.span() for m in GAP.finditer(line)] for line in lines]
    gaps = [g for g in gaps if g]
    if not gaps:
        return []
    cover = [0] * max(e for g in gaps for _, e in g)
    for g in gaps:
        for a, e in g:
            for i in range(a, e):
                cover[i] += 1
    floor = max(2, share * len(gaps))
    cuts, i = [], 0
    while i < len(cover):
        if cover[i] < floor:
            i += 1
            continue
        j = i
        while j < len(cover) and cover[j] >= floor:
            j += 1
        run = cover[i:j]
        cuts.append(i + run.index(max(run)))
        i = j
    return cuts


BAND = 30


def layout_columns(page, side=False):
    """A page of pdftotext -layout as text read one column after the other, each line with its
    indent within its column. The divisions are the page's (`column_cuts`), and with `side` one
    left of them that a band of `BAND` lines has (a first page's side column, beside part of the
    page). A line is divided only where it has two spaces at the division: one that runs across
    it (a heading over two columns, a footer) stands whole in the column it starts in."""
    lines = page.splitlines()
    cuts = column_cuts(lines)
    for top in range(0, len(lines) if side else 0, BAND // 2):  # beside part of the page
        band = lines[top : top + BAND]
        if sum(1 for line in band if GAP.search(line)) >= BAND // 4:
            side = [c for c in column_cuts(band, share=0.6) if c < min(cuts or [0]) - 10]
            cuts = sorted(set(cuts) | set(side[:1]))
    columns = [[] for _ in range(len(cuts) + 1)]
    for line in lines:
        at = [c for c in cuts if c < len(line) and "  " in line[max(0, c - 2) : c + 2]]
        row = [""] * len(columns)
        for a, b in zip([0] + at, at + [len(line)]):
            piece = line[a:b]
            if piece.strip():
                lead = a + len(piece) - len(piece.lstrip())
                k = sum(1 for c in cuts if c <= lead)
                if row[k]:
                    row[k] += " " + piece.strip()
                else:  # its indent within the column kept: a mark's text hangs
                    row[k] = " " * (lead - (cuts[k - 1] if k else 0)) + piece.strip()
        for column, text in zip(columns, row):
            column.append(text)
    return "\n\n".join("\n".join(column) for column in columns)


def bts(path):
    """`bts_rows` of a BTS PDF, read by column (`layout_columns`)."""
    pages = pdf_pages(path, layout=True)
    return tidy(bts_rows([layout_columns(page, side=n == 0) for n, page in enumerate(pages)]), path)


# ---------------------------------------------------------------- the families

PARSERS = {"nice": nice, "graded": graded, "esc": esc, "bts": bts}
# the files of a folder each family reads (by the guideline tag the file is named after)
FAMILY_FILES = {"nice": "NICE *.pdf", "graded": "*.pdf", "esc": "ESC *.pdf", "bts": "BTS *.pdf"}


def files_of(family, paths):
    """The files named, and the family's files in each folder named, in name order."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(glob.glob(os.path.join(p, FAMILY_FILES[family])))
        else:
            out.append(p)
    return out


def table(family, results):
    """Rows per file as Markdown: results [(file, rows or an error string)]."""
    out = ["| File | Rows | Pages | Strength | Dated |", "|---|---|---|---|---|"]
    none = []
    for f, rows in results:
        name = os.path.basename(f)
        if isinstance(rows, str):
            out.append("| %s | error: %s | | | |" % (name, rows))
            none.append(name)
            continue
        if not rows:
            none.append(name)
        strengths = collections.Counter(r.get("strength") for r in rows)
        out.append(
            "| %s | %d | %d | %s | %d |"
            % (
                name,
                len(rows),
                len({r["page"] for r in rows}),
                ", ".join("%s %d" % (k, v) for k, v in sorted(strengths.items(), key=str)),
                sum(1 for r in rows if r.get("dated")),
            )
        )
    total = sum(len(r) for _, r in results if not isinstance(r, str))
    out.append("")
    out.append(
        "%d rows from %d files; none from %d%s"
        % (total, len(results), len(none), (": " + ", ".join(none)) if none else "")
    )
    return "\n".join(out)


def _page_list(spec, last):
    """Pages from "3,7-9" (None: all of them)."""
    if not spec:
        return None
    out = []
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        out += range(int(a), int(b or a) + 1)
    return [p for p in out if 1 <= p <= last]


def main_read(argv):
    ap = argparse.ArgumentParser(
        prog="evidence_rows.py read",
        description="The pages of an ESC guideline the AI pass reads (docs/esc-ai-pass.md).",
    )
    ap.add_argument("pdf")
    ap.add_argument("--pages", help='only these pages ("3,7-9"); default: the table pages')
    ap.add_argument("--no-halves", action="store_true", help="the whole page only")
    args = ap.parse_args(argv)
    _, whole, left, right = esc_views(args.pdf)
    if args.no_halves:
        left = right = ()
    pages = _page_list(args.pages, len(whole))
    pages = esc_pass_pages(whole) if pages is None else pages
    text = esc_pass_text(whole, left, right, pages)
    sys.stdout.write(text)
    sys.stderr.write(
        "%d of %d pages, %d characters (about %d tokens)\n"
        % (len(pages), len(whole), len(text), len(text) // 4)
    )
    return 0


def main_merge(argv):
    ap = argparse.ArgumentParser(
        prog="evidence_rows.py merge",
        description="An ESC guideline's rule rows merged with the model's (issue #268).",
    )
    ap.add_argument("pdf")
    ap.add_argument("ai", help="the model's rows, JSON lines (docs/esc-ai-pass.md)")
    ap.add_argument("--json", help="write the merged rows and the report here")
    ap.add_argument("--pages", help='only the rule rows of these pages ("3,7-9"): a part read')
    args = ap.parse_args(argv)
    plain, whole, left, right = esc_views(args.pdf)
    rule = tidy(esc_rows(plain, whole, left, right), args.pdf)  # as the library has them
    pages = _page_list(args.pages, len(whole))
    if pages is not None:
        rule = [r for r in rule if r["page"] in pages]
    with open(args.ai, encoding="utf-8") as f:
        ai, problems = ai_rows(f.read())
    rows, report = merge(rule, tidy(ai, args.pdf), plain)
    report["problems"] = len(problems)
    print(merge_report(os.path.basename(args.pdf), report, problems))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump({"rows": rows, "report": report}, out, ensure_ascii=False, indent=1)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["read"]:
        return main_read(argv[1:])
    if argv[:1] == ["merge"]:
        return main_merge(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("family", choices=sorted(PARSERS))
    ap.add_argument("paths", nargs="+", help="PDF files, or folders read for the family's files")
    ap.add_argument("--json", help="write the rows themselves here ({file: [row, ...]})")
    args = ap.parse_args(argv)
    results = []
    for f in files_of(args.family, args.paths):
        try:
            results.append((f, PARSERS[args.family](f)))
        except OSError as e:
            results.append((f, str(e)))
    print(table(args.family, results))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(
                {os.path.basename(f): r for f, r in results if not isinstance(r, str)},
                out,
                ensure_ascii=False,
                indent=1,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
