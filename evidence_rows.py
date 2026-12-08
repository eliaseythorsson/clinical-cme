#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Recommendation rows by rule (issue #249; plan #245): each recommendation of a guideline as
one row, read from the text `pdftotext` gives of the learner's own copy. Nothing here ships with
the plugin, and no row is ever put into this repository, the plugin or a data branch: rows hold
guideline text, so they stay where the learner's library is (`docs/personal-library.md`).

    python3 evidence_rows.py nice FILE.pdf|FOLDER ...  [--json OUT.json]
        Rows per file as a Markdown table (a folder is read for its `NICE *.pdf`), with the
        files that gave none named; `--json` writes the rows themselves ({file: [row, ...]}).

The row. Every family's parser returns a list of dicts in page order with at least

    page      int, the page (from 1) where the recommendation starts
    text      str, its wording as on the page, whitespace collapsed, page furniture removed
    strength  str or None, in the family's own words (below)

and, where the family has them,

    number    str, the guideline's own number for it ("1.6.4")
    section   str or None, the heading of the section it stands in ("1.6 Treating ...")
    dated     str or None, the date the guideline prints with it ("2019, amended 2025")
    class, level   ESC (issue #265)

Families (each a pure function over the pages' text, `<family>_rows(pages)`, and the same over a
file, `<family>(path)`; `PARSERS` names them, for the library builder, issue #266):

    nice   NICE numbered recommendations. strength: "offer" (NICE's strong wording: offer,
           measure, refer, advise, ...), "consider" (its weaker wording) or "do not".

Python 3.8+, standard library only; PDFs need `pdftotext` (poppler-utils).
"""

import argparse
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


# ---------------------------------------------------------------- the families

PARSERS = {"nice": nice}
# the files of a folder each family reads (by the guideline tag the file is named after)
FAMILY_FILES = {"nice": "NICE *.pdf"}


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
