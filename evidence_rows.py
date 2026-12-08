#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Recommendation rows by rule (issue #249; plan #245): each recommendation of a guideline as
one row, read from the text `pdftotext` gives of the learner's own copy. Nothing here ships with
the plugin, and no row is ever put into this repository, the plugin or a data branch: rows hold
guideline text, so they stay where the learner's library is (`docs/personal-library.md`).

    python3 evidence_rows.py nice|graded FILE.pdf|FOLDER ...  [--json OUT.json]
        Rows per file as a Markdown table (a folder is read for the family's files: `NICE *.pdf`,
        every PDF for `graded`), with the files that gave none named; `--json` writes the rows
        themselves ({file: [row, ...]}).

The row. Every family's parser returns a list of dicts in page order with at least

    page      int, the page (from 1) where the recommendation starts
    text      str, its wording as on the page, whitespace collapsed, page furniture removed
    strength  str or None, in the family's own words (below)

and, where the family has them,

    number    str, the guideline's own number for it ("1.6.4")
    section   str or None, the heading of the section it stands in ("1.6 Treating ...")
    dated     str or None, the date the guideline prints with it ("2019, amended 2025")
    class, level   ESC (issue #265)
    certainty str or None, the grade's certainty part ("B", "moderate", "LoE 2", "II-2")
    grade     str, the marker as printed ("1B", "LoE 2; weak recommendation; 100% agreement")

Families (each a pure function over the pages' text, `<family>_rows(pages)`, and the same over a
file, `<family>(path)`; `PARSERS` names them, for the library builder, issue #266):

    nice   NICE numbered recommendations. strength: "offer" (NICE's strong wording: offer,
           measure, refer, advise, ...), "consider" (its weaker wording) or "do not".
    graded A statement that ends in a strength marker (issue #264): KDIGO's "(1B)" and "(Not
           Graded)" (also BSH, ESE, EXTRIP; "(GRADE 2C, ...)" in UEG, BSH), GRADE in words
           ("(strong recommendation, moderate certainty evidence)", either order: ERS, ESGE,
           ECCO, SSC, ACCP, IAP, EASL 2016), EASL and Baveno "(LoE 2; weak recommendation; ...)"
           and EASL 2018 "(II-2;1)", ESMO "[I, A]". strength: "strong", "weak",
           "conditional" or "not graded" (KDIGO and EASL 1 = strong, 2 = weak), ESMO's letter
           (A to E), None for an EASL/Baveno statement graded by LoE alone. number: its label's
           ("3.6.1", "24", "4-1.2c"), None for a bullet.

Python 3.8+, standard library only; PDFs need `pdftotext` (poppler-utils).
"""

import argparse
import bisect
import collections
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


# ---------------------------------------------------------------- NICE: numbered recommendations

# a recommendation's number, alone on its line or with the start of its text; not a reference
# to a run of them ("1.10.2 to 1.10.4", "1.2.3 and 1.2.4")
NICE_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){2,3})(?:\s+(?!(?:to|and|or)\b)([A-Za-z].*))?$")
# a section heading: a shorter number and a capitalised title ("1.6 Treating iron deficiency")
NICE_HEADING = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,2})\.?\s+([A-Z].*)$")
NICE_FOOTER = re.compile(
    r"©\s*NICE|^Page \d+ of(?: \d+)?$|^\((?:NG|CG|QS|PH|SG)\d+\)$|notice-of-rights|^conditions#"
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
            total_next = bool(re.match(r"^Page \d+ of$", s)) or (total_next and not s)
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
    return nice_rows(pdf_pages(path))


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
# a word that names the statement before its text, after its number ("22. Recommendation: ...")
GRADED_LEAD = re.compile(r"^(?:Recommendations?|Statements?)\s*:\s*")
GRADED_WINDOW = 1500  # the most text a statement takes before its marker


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
    out, starts, pos = [], [], 0
    for page in lines:
        starts.append(pos)
        kept = []
        for raw in page.replace("­", "").splitlines():
            s = raw.strip()
            if s in skip or re.match(r"^(?:Page )?\d{1,4}(?: of \d+)?$", s):
                continue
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
    as text to add to the row; "" when the marker is not followed by a colon."""
    colon = re.match(r"[ \t]*:[ \t]*\n", text[at:])
    if not colon:
        return ""
    out = [":"]
    for line in text[at + colon.end() :].split("\n"):
        label = GRADED_LABEL.match(line)
        if label and label.group("bullet"):
            out.append(line[label.end() :].strip())
        elif line.strip() and len(out) > 1 and not label and line.strip()[:1].islower():
            out[-1] += " " + line.strip()  # an item that runs over a line
        else:
            break
    return " ".join(" ".join(out).split()) if len(out) > 1 else ""


def graded_rows(pages):
    """Statements that carry a strength marker, from a guideline's pages' text (pdftotext without
    -layout, one string per page): rows {page, number, text, strength, certainty, grade}.

    A statement ends at its marker (GRADED_MARK) and starts at its label, number or bullet at the
    start of a line, or else at the start of its sentence (after a blank line or the previous
    marker); a second marker straight after the first's clause ("... (2C) or in septic shock
    (2C)") extends the same row. A statement that says what a grade means is left out, and one
    that comes again (a summary before the body) keeps its first place."""
    text, starts = _graded_text(pages)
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
        if len(statement) < 25 or GRADED_DESCRIBES.search(statement):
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
    return graded_rows(pdf_pages(path))


# ---------------------------------------------------------------- the families

PARSERS = {"nice": nice, "graded": graded}
# the files of a folder each family reads (by the guideline tag the file is named after)
FAMILY_FILES = {"nice": "NICE *.pdf", "graded": "*.pdf"}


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


def main(argv=None):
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
