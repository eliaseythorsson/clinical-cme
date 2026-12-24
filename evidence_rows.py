#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Recommendation rows by rule (issue #249; plan #245): each recommendation of a guideline as
one row, read from the text `pdftotext` gives of the learner's own copy. Nothing here ships with
the plugin, and no row is ever put into this repository, the plugin or a data branch: rows hold
guideline text, so they stay where the learner's library is (`docs/personal-library.md`).

    python3 evidence_rows.py nice|graded|esc|bts FILE.pdf|FOLDER ...  [--raw] [--json OUT.json]
        Rows per file as a Markdown table (a folder is read for the family's files: `NICE *.pdf`,
        every PDF for `graded`, `ESC *.pdf`, `BTS *.pdf`), with the files that gave none named:
        what the library would hold (`read_guideline`: the family its tag names, the model's
        reading, twins, settled disputes, context and abbreviations, with the answers kept in
        the library folder the file is in, when it is in one; the family that read it, how
        many were read by whom, how many are disputed), or with `--raw` the family's rule
        alone (`rule_rows`). `--json` writes the rows themselves ({file: [row, ...]}; by default
        each row's fields with its text, as the library holds them).

    python3 evidence_rows.py read FILE.pdf [--pages 3,7-9] [--no-halves]
        The pages of an ESC guideline the AI pass reads (issue #268; the brief is
        `docs/esc-ai-pass.md`): each page with a recommendation table, whole and by half, as
        -layout gives it. Its size (and about how many tokens) goes to stderr. `--generic`: of a
        guideline no rule reads (issue #282; the brief is `docs/guideline-ai-pass.md`), the
        pages that hold a strength or grade marker, each in reading order (`--layout`: as
        -layout gives it too, for a table; `--window N`: only the lines near a marker).

    python3 evidence_rows.py abbrev-todo LIBRARY.db [--answers FILE] [--tag TAG ...] [--limit N]
        The rows whose abbreviations no rule source explained, or explained in unlike ways, and
        that have no current answer in `_rows/_abbrev.ai.jsonl` (issue #324; the brief is
        `docs/abbreviation-pass.md`), as JSON lines, a guideline's rows together.

    python3 evidence_rows.py context-todo LIBRARY.db FILE.pdf [--pages 3,7-9] [--all] [--halves]
        The pages of an ESC guideline on which the rule saw a table's sub-heading, and the page
        after each, then the library's rows of those pages, for the context pass (issue #324;
        answers in `_rows/_context.ai.jsonl`).

    python3 evidence_rows.py merge FILE.pdf AI.jsonl [--json OUT.json]
        The rule's rows of an ESC guideline merged with the model's (`merge`): counts, each
        disagreement on class or level, and each line of the model's file that is not a row.
        `--pages` takes only the rule's rows of those pages, for a model that read only them.
        With an answer under the generic brief: a graded or BTS guideline's second reading
        (issue #344, `docs/graded-ai-pass.md`), each disagreement with its kinds.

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

Written by the library's build (issue #324), where they apply:

    expanded     str, `text` with each abbreviation written out at its first use, "long form
                 (SHORT)" (`expand`); `text` and the row's id are not touched
    abbr         [[short, long or None, source or None]], every abbreviation of the row in
                 order; source: row, legend, list, document, model, knowledge, name
    unexplained  [short], those no source explained
    context      str, ESC: the sub-heading(s) of the table the row stands under (`apply_context`);
                 graded: for a separately graded part of a statement, the statement, and for a
                 statement that refers back ("This ..."), the sentence before it (issue #336);
                 a row read in parts (`mark_parts`, issue #424): the whole statement as
                 printed, after any sub-heading

Families (each a pure function over the pages' text, `<family>_rows(pages)`; its reader over a
file, `<family>_reader(path, reading)`, which PARSERS names, issue #266; and its rule's reading
whole, `<family>(path)`, `rule_rows`: every family's rows have the comparison signs a PDF's font
garbled put right, `clean_signs` in `tidy`, issue #321, and every reading a symbol font's glyphs
and a file's control characters read as the signs they stand for, `font_signs` and
`control_signs`, issue #330; what is particular to one guideline's file is in DOCUMENTS):

    nice   NICE numbered recommendations. strength: "offer" (NICE's strong wording: offer,
           measure, refer, advise, ...), "consider" (its weaker wording) or "do not".
    graded A statement that ends in a strength marker (issue #264): KDIGO's "(1B)" and "(Not
           Graded)" (also BSH, ESE, EXTRIP; "(GRADE 2C, ...)" in UEG, BSH), GRADE in words
           ("(strong recommendation, moderate certainty evidence)", either order: ERS, ESGE,
           ECCO, SSC, ACCP, IAP, EASL 2016), EASL and Baveno "(LoE 2; weak recommendation; ...)"
           and EASL 2018 "(II-2;1)", ESMO "[I, A]". strength: "strong", "weak",
           "conditional", "open" (EASL's "open recommendation") or "not graded" (KDIGO and
           EASL 1 = strong, 2 = weak), ESMO's letter (A to E), None for an EASL/Baveno
           statement graded by LoE alone (its "strong consensus" is the panel's agreement). number: its label's
           ("3.6.1", "24", "4-1.2c"), None for a bullet. A sentence that reports another
           guideline's graded recommendation is not a row, nor a statement whose words a
           sign's bar read apart from the sign put out of order (`graded_scrambled`, in the
           files whose settings say `bar_signs` only; issue #321). ESGE's two-column pages are
           read by column (`columns`, `column_pages`): "1 ESGE recommends", "MR10 a ESGE ..." are
           labels, the headings and box labels before a statement are left out, and so is a
           statement of an earlier edition beside the current one (issue #330).
    esc    ESC class-and-level recommendation tables (`esc_rows(plain, whole, left, right)`: the
           pages read without -layout, with it, and by each half), the summary tables (new,
           revised, what to do) left out. strength: the class. Text is kept only as it stands
           whole on the page, so a table the rules cannot read gives no row rather than a wrong
           one; what they miss is for the AI pass (issue #268), which `merge` sets beside them
           (each row then also has `source`, "rule", "ai" or "rule+ai": an agreed reading, and
           `confirmed`; one class and level with other figures is no agreement but a disputed
           row, `dispute_figures`).
           A row that starts inside a sentence is left out, and the abbreviations read on
           after a table's last row are cut (`esc_whole`, issue #321).
    bts    BTS marked statements (issue #263), read by column from pdftotext -layout. strength:
           "strong" or "conditional", each perhaps ", by consensus" (GRADE, 2023 on); "grade A"
           to "grade D" (older guidelines; several as printed); or "good practice point".
           `number` where the guideline labels them ("A1", oxygen 2017).

A guideline no family reads (issue #282) has its rows from a model's answer alone
(`generic_rows`, `with_ai`; the brief is `docs/guideline-ai-pass.md`): page, text, strength and
level (the certainty) in the publisher's own words as printed, number, section, context, grade;
`source` "ai", unconfirmed.

A graded or BTS guideline is read a second time by a model under the same brief, and
`second_merge` sets the two readings side by side as `merge` does for ESC (issue #344;
`docs/graded-ai-pass.md`): "rule+ai" where grade and wording agree, each disagreement listed.

A disputed row read against its page image (issue #358) is settled by an answer kept in the
library folder as `_rows/_settled.jsonl` (SETTLED_FILE; the line's form is at `read_settled`),
which the library's build applies (`apply_settled`) while the row and its disputed kinds are as
they were: the row as it stands, the other reading (source "page"), what the page prints, or no
row; confirmed.

A guideline as the library holds it (issue #372): `read_guideline(path, tag, kept)` gives its
rows finished, with their ids, as the index's lines, its passes in their order (family, reader,
tidy, the model's reading, twins, settled disputes, context, abbreviations); the library's
build (`evidence_index.py library`) only calls it and packs.

Module map, the sections in their order. A family's section reads only from the shared ones
(a test checks), never from another family's:

    the library's format                      library_format.py, loaded by its path
    reading a PDF                             Reading (one PDF's readings), `pdf_pages`
    per-document settings                     DOCUMENTS, `settings`
    a symbol font's glyphs (issue #330)       `font_signs`, `control_signs`, `furniture`
    tidying a row's text (issue #321)         `clean_signs`, powers of ten, hyphens, `tidy`
    abbreviations (issue #324)                `expand`, `apply_context`, the passes' to-do lists
    family nice: numbered recommendations     `nice_rows`, `nice_reader`
    family graded: a statement and its strength marker   `graded_rows`, `graded_reader`
    family esc: class and level tables        `esc_rows`, `esc_reader`
    family esc: raised marks (issue #348)     `drop_marks`, `esc_marks`
    family bts: marked statements             `bts_rows`, `bts_reader`
    ESC: the AI pass (issue #268)             `merge`, `with_ai`
    a guideline no rule reads                 `generic_rows`, `with_generic`
    graded and BTS: the second reading        `second_merge`
    twins (issue #348)                        `mark_twins`
    parts (issue #424)                        `mark_parts`
    settled from the page (issue #358)        `apply_settled`
    the families                              PARSERS, FAMILY_FILES, FALLBACK, `rule_rows`, `nice`, ...
    kept model answers (issue #373)           KINDS, `answers`, `Answers`, `kept_answers`, the hashes
    a guideline as the library holds it       `read_guideline`, `row_pairs`
    the command line                          `main`

Python 3.8+, standard library only; PDFs need `pdftotext` and `pdfinfo` (poppler-utils).
"""

import argparse
import bisect
import collections
import collections.abc
import contextlib
import difflib
import fnmatch
import glob
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
import zlib

# ---------------------------------------------------------------- the library's format

# The library's file names are the engine's library_format.py (ADR 0029), loaded from beside
# this file (a library job downloads it there), else from the plugin of this repository.
FORMAT_FILE = "library_format.py"
REPO_FORMAT = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", FORMAT_FILE
)
FORMAT_URL = "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme/main/" + "/".join(
    ("plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", FORMAT_FILE)
)


def load_format(here=None):
    """library_format.py from beside this file, else from the plugin of the repository this
    file is in; no bytecode is written beside it."""
    import importlib.util

    here = here or os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, FORMAT_FILE), os.path.join(here, REPO_FORMAT)):
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("library_format", path)
            module = importlib.util.module_from_spec(spec)
            keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(module)
            finally:
                sys.dont_write_bytecode = keep
            return module
    raise ImportError(
        "%s is neither beside %s nor in the plugin. Since 8.13.0 a library build needs it as a "
        "third file beside the two scripts: add to your library's workflow (.github/workflows/"
        "index.yml, step Tools), after the curl for evidence_rows.py:\n"
        "  curl -fsSL -o /tmp/%s %s\n"
        "(docs/personal-library.md, Updating an existing library)"
        % (FORMAT_FILE, os.path.join(here, "evidence_rows.py"), FORMAT_FILE, FORMAT_URL)
    )


lf = load_format()

# ---------------------------------------------------------------- reading a PDF


class Reading:
    """What has been read of one PDF (issue #372): its pdftotext readings (by -layout and crop),
    its symbol fonts' runs (`font_runs`), the pdftohtml started for them while pdftotext reads
    (`font_start`) and its raised marks (`raised_marks`), so that the passes of one document
    (its family's reader, tidy, the model's merge, the abbreviations, and the library's
    passages) read the file once. `run` runs pdftotext, pdftohtml and pdfinfo: subprocess.run,
    or a test's stand-in, with which no font is read and (unless `keep`) no reading is kept.
    One is made for each document and passed through the passes; a reading of another file
    clears what is kept (the last file's only)."""

    def __init__(self, run=subprocess.run, keep=None):
        self.run = run
        self.keep = self.real if keep is None else keep  # pdftotext's readings kept
        self.pages = {}  # (path, size, mtime, layout, crop): pages
        self.fonts = {}  # (path, size, mtime): (runs, keys)
        self.pending = {}  # (path, size, mtime): pdftohtml started beside pdftotext
        self.raised = {}  # (path, size, mtime): raised marks

    @property
    def real(self):
        """Whether the tools run as themselves (not a test's stand-in)."""
        return self.run is subprocess.run


def _reading(reading):
    """`reading`, or a new Reading of its own for a caller that gives none."""
    return Reading() if reading is None else reading


def pdf_pages(path, layout=False, crop=None, reading=None):
    """The pages of a PDF as text by `pdftotext` (`layout`: its -layout reading; `crop`: (x, w)
    in points, one column); raises OSError when pdftotext is not there or fails. The readings
    are kept in `reading` (by the file's size and time of change), so that reading it again for
    another pass (issue #324) costs nothing."""
    reading = _reading(reading)
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns, layout, crop)
    except OSError:
        key = None
    if reading.keep and key in reading.pages:
        return list(reading.pages[key])
    if reading.real:
        font_start(path, reading)
    pages = as_read = _pdftotext(path, layout, crop, reading.run)
    if reading.real:  # a symbol font's glyphs put right (issue #330)
        pages = font_signs(pages, *font_runs(path, reading))
    pages = struck_signs(pages, as_read, os.path.basename(path))
    pages = control_signs(pages, os.path.basename(path))
    if reading.keep and key is not None:
        if any(k[:3] != key[:3] for k in reading.pages):
            reading.pages.clear()
        reading.pages[key] = list(pages)
    return pages


def _pdftotext(path, layout, crop, run):
    args = ["pdftotext", "-enc", "UTF-8", "-q"] + (["-layout"] if layout else [])
    if crop:  # (x, w), or (x, w, y, h)
        y, h = crop[2:] if len(crop) == 4 else (0, 3000)
        args += ["-x", str(crop[0]), "-y", str(y), "-W", str(crop[1]), "-H", str(h)]
    done = run(args + [path, "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if done.returncode != 0:
        raise OSError("pdftotext failed: %s" % done.stderr.decode("utf-8", "replace")[:200])
    pages = done.stdout.decode("utf-8", "replace").split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def _unescape(text):
    """Text of pdftotext's or pdftohtml's XML with its entities as the characters they stand for."""
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&amp;", "&")):
        text = text.replace(a, b)
    return text


TERMINAL = re.compile(r"[.:;!?)\]]$")  # a line that ends a sentence, a clause or a bracket
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u200b": ""}


# ---------------------------------------------------------------- per-document settings
#
# What is particular to one guideline's file, held here only (issue #372): the shared code and
# the families ask `settings(name)` and never name a file. A key is a pattern (`fnmatchcase`) of
# the file's name, which is named after its guideline tag: "<tag>*" any name that starts with
# the tag, "<tag>[ .]*" one where the tag stands whole. Each was set where pages were compared
# with their images (the issue named). A file may match several keys: what they set is taken
# together, the first key's where two set the same (`signs` and `font_signs`: all of them).
#
#   columns        read by column (`column_pages`): ESGE's two-column pages (#330)
#   status         a statement box's status column taken out (`status_pages`): SSC 2026 (#348)
#   summary_pages  (first, last): a summary table at the start, giving the body's statements in
#                  wording of its own, left unread (`without_summary`; owner's decision on #344)
#   bar_signs      "> −" read as "≥" (SIGN_GROUPS "bar"), and a statement whose words the sign's
#                  bar put out of order left out (`graded_scrambled`; #321)
#   signs          more of SIGN_GROUPS: "dash_e", "comma_dot" (#321), and those of 2026-12-22:
#                  "pi_font", "dollar", "dollar_point", "dot_space", "backslash", "dot_over",
#                  "l_micro", "nine_times", "jhep_2017"
#   struck_signs   the file's own ">" and "<" are printed with a second slanted stroke: "at least"
#                  and "at most", its strict signs other glyphs (`struck_signs`; the ATS journal)
#   control        {character: sign}: the control characters pdftotext gives for a glyph with
#                  no Unicode name (`control_signs`, #330)
#   font_signs     FONT_SIGNS entries that hold for this file only, where the font's subset sets
#                  other glyphs elsewhere (`font_keys`; #338, #340)

DOCUMENTS = {
    "ESGE *": {"columns": True},
    "SSC *": {"status": True},
    "IAP 2025*": {"summary_pages": (4, 7), "signs": ("dash_e", "dollar_point")},
    "Baveno VIII 2026*": {"bar_signs": True},
    "EASL-EASD-EASO MASLD 2024*": {"bar_signs": True},
    "EASL ACLF 2023*": {"bar_signs": True},
    "EASL AIH 2025*": {"bar_signs": True},
    "EASL HBV 2025*": {"bar_signs": True},
    "EASL HCC 2024*": {"bar_signs": True},
    "EASL TIPS 2025*": {"bar_signs": True},
    "EASL haemochromatosis 2022*": {"bar_signs": True},
    "EASL hepatic encephalopathy 2022*": {"bar_signs": True},
    "EASL liver transplantation 2024*": {"bar_signs": True},
    "EASL-ERN Wilson 2025*": {"bar_signs": True},
    "EASL HCV 2020*": {"bar_signs": True},
    "EASL vascular liver 2025*": {"bar_signs": True},
    "EASL PBC 2017*": {"signs": ("backslash", "jhep_2017")},
    "EASL gallstones 2016*": {"signs": ("jhep_2017",)},
    "ACG UGIB 2021*": {"signs": ("comma_dot", "dot_space", "dollar", "pi_font")},
    "ACG HE 2026*": {"signs": ("comma_dot", "dot_space", "dollar", "pi_font")},
    "ACG cirrhosis preventive care 2026*": {
        "signs": ("comma_dot", "dot_space", "dollar", "pi_font")
    },
    "ASH VTE treatment 2020*": {"signs": ("comma_dot", "dot_space", "dollar", "pi_font")},
    "ELN AML 2022*": {"signs": ("pi_font",)},
    "EASL ALD 2018*": {"signs": ("l_micro",)},
    "ATS IDSA CAP 2019*": {"struck_signs": True, "signs": ("comma_dot",)},
    "Fleischner 2017*": {"signs": ("comma_dot",)},
    "Fifth UDMI 2026*": {"signs": ("dollar", "pi_font")},
    "AAO-HNS epistaxis 2020*": {"signs": ("backslash", "dot_over")},
    "AAO-HNS sudden hearing loss 2019*": {"signs": ("backslash", "dot_over")},
    "ATA hypothyroidism 2014*": {"signs": ("l_micro",)},
    "KDIGO transplant recipient 2009*": {"signs": ("l_micro",)},
    "ISTH DIC 2013*": {"signs": ("nine_times",)},
    "BSH acute chest syndrome 2015*": {"signs": ("nine_times",)},
    "ESMO CIPN 2020*": {"signs": ("dash_e",)},
    "ESMO bone health in cancer 2020*": {"signs": ("dash_e",)},
    "ESC VA 2022*": {"signs": ("comma_dot",)},
    "ESC cardio-oncology 2022*": {"signs": ("comma_dot",)},
    "ESC NCS 2022*": {"signs": ("comma_dot",)},
    "ESC ERS PH 2022*": {"signs": ("comma_dot",)},
    "ATS OHS 2019*": {"struck_signs": True, "signs": ("comma_dot", "dot_space")},
    "ATS CAP 2025*": {"struck_signs": True, "signs": ("comma_dot", "dot_space")},
    "ATS ERS JRS ALAT IPF PPF 2022*": {
        "struck_signs": True,
        "signs": ("comma_dot", "dot_space"),
    },
    "ESMO CIPN 2020[ .]*": {"control": {"\x02": "≥"}},
    "ESMO CUP 2023[ .]*": {"control": {"\x06": "±", "\x15": "≥"}},
    "ESMO MDS 2021[ .]*": {
        "control": {"\x02": "≥", "\x04": "≤", "\x05": "×", "\x06": "−", "\x07": "±"}
    },
    "ESMO VTE 2023[ .]*": {"control": {"\x03": "≥", "\x04": "≤"}},
    "ESMO cancer-associated thrombosis 2023[ .]*": {"control": {"\x03": "≥", "\x04": "≤"}},
    "ESMO bone health in cancer 2020[ .]*": {"control": {"\x02": "≤", "\x04": "≥", "\x05": "−"}},
    "ESMO cancer pain 2018[ .]*": {"control": {"\x02": "~", "\x03": "≥", "\x04": "≤", "\x05": "×"}},
    "ESMO irAE 2022[ .]*": {"control": {"\x02": "≥", "\x04": "≤", "\x05": "±", "\x06": "×"}},
    "EANO-ESMO brain metastases 2021[ .]*": {"control": {"\x03": "≥"}},
    "MASCC ESMO antiemesis 2023[ .]*": {
        "control": {"\x03": "≥", "\x04": "≤", "\x05": "−", "\x06": "×"}
    },
    "EASL decompensated cirrhosis 2018[ .]*": {"control": {"\x03": "~", "\x04": "−"}},
    "ESE ESICM ERA hyponatraemia 2014*": {
        "font_signs": (
            (("AdvPS4731B1",), {"!": "<", "%": "≤", "O": ">", "R": "≥", "[": "≫"}, None),
        )
    },
    # KDIGO AKI 2012 sets its comparison signs before a figure in other glyphs: "greater than"
    # as a "4" of its Pi font (">0.3" read "40.3"), "at least" as an "X", "less than" as an "o",
    # "at most" as a "p" and "about" as a "B" of its Elsevier entity fonts (in no other file of
    # the library)
    "KDIGO AKI 2012*": {
        "signs": ("l_micro",),
        "font_signs": (
            (("AdvPi1",), {"4": ">"}, re.compile(r"\d")),
            (("AdvEls-ent5",), {"X": "≥"}, re.compile(r"\d")),
            (("AdvEls-ent4",), {"o": "<", "p": "≤"}, re.compile(r"\d")),
            (("AdvEls-ent7",), {"B": "~"}, re.compile(r"\d")),
        ),
    },
}
SETTINGS_ALL = ("signs", "font_signs")  # taken from every key that matches, in order


def settings(name):
    """The settings of DOCUMENTS for the file `name` (its base name): {} for most."""
    out = {}
    for pattern, told in DOCUMENTS.items():
        if not fnmatch.fnmatchcase(name, pattern):
            continue
        for k, v in told.items():
            if k in SETTINGS_ALL:
                out[k] = tuple(out.get(k, ())) + tuple(v)
            else:
                out.setdefault(k, v)
    return out


# ---------------------------------------------------------------- a symbol font's glyphs (issue #330)
#
# Some publishers' fonts set a sign as a letter of a symbol font: Elsevier's set the micro sign as
# an "m" of a Greek font, an en dash as an "e", a tilde as a "w"; the ESC's 2022 fonts "<" and ">"
# as "," and "."; other Elsevier fonts "≥" and "≤" as "$" and "#", or "‡" and "£". pdftotext
# gives the letter, so "µg" reads "mg". `pdftohtml -xml` names each run of text's font: a run
# that is that glyph alone, in a font named below, is put right in the pdftotext reading at the
# place whose text around it is the same (`font_signs`). Each font and glyph was compared with
# page images in several guidelines (issue #330); a glyph of these fonts not named here is left
# as it is read.
MICRO_FONTS = (
    "AdvPi1",
    "AdvPS3F4C13",
    "AdvP3F4C13",
    "AdvP4BCB5F",
    "AdvPS4BD310",
    "AdvPS4721B4",
    "AdvGreekM",
    "AdvOT8817665d",
)
# (fonts, {glyph: sign}, what must follow the glyph, or None)
FONT_SIGNS = (
    (MICRO_FONTS, {"m": "µ"}, re.compile(r"(?:g|mol|l|L|m|U|M)")),  # µg, µmol, µl, µm, µU, µM
    # the Journal of Hepatology's Greek font sets the micro sign as "l" (EASL, ERC, ESC; issue #338)
    (("AdvPSMP13",), {"l": "µ"}, re.compile(r"(?:g|mol|Mol|l|L|m)")),
    # a font whose subset sets other glyphs in other files holds for its file only: DOCUMENTS'
    # `font_signs` (issue #338)
    (("AdvPS44A44B",), {"e": "–", "d": "—"}, None),
    (("AdvPS3FDD77",), {"w": "~"}, None),
    (("AdvPS7DA6",), {".": ">", ",": "<"}, None),
    # Elsevier's comparison signs in another font of theirs (ACCP, ATS, ELN, KDIGO)
    (("AdvOT8817665d",), {"$": "≥", "#": "≤", ".": ">", ",": "<"}, None),
    # and in their bold symbol font as "‡" and "£" (ACCP, ESVS, KDIGO)
    (("AdvPS_SSYB",), {"‡": "≥", "£": "≤"}, None),
)
# characters compared before and after the glyph, in turn: both sides, then one side alone (a
# -layout reading sets a table's next column beside the glyph)
FONT_CONTEXT = ((12, 12), (8, 8), (5, 5), (10, 0), (0, 10))
_XML_TEXT = re.compile(r'<text [^>]*font="(\d+)"[^>]*>(.*?)</text>')
_XML_FONT = re.compile(r'<fontspec id="(\d+)"[^>]*family="([^"]*)"')


def _font_family(name):
    """A font's name without its subset prefix and suffix: "ABCDEF+AdvPi1+fb" is "AdvPi1"."""
    parts = name.split("+")
    return parts[1] if len(parts) > 1 and len(parts[0]) == 6 else parts[0]


def font_runs_of(xml):
    """[[(font, text)]] per page of `pdftohtml -xml` output: each run of text with its font's
    name (`_font_family`), its markup taken out."""
    fonts, pages = {}, []
    for chunk in re.split(r"<page ", xml)[1:]:
        fonts.update({i: _font_family(f) for i, f in _XML_FONT.findall(chunk)})
        runs = []
        for font, body in _XML_TEXT.findall(chunk):
            text = re.sub(r"<[^>]+>", "", body)
            for a, b in (
                ("&lt;", "<"),
                ("&gt;", ">"),
                ("&quot;", '"'),
                ("&#39;", "'"),
                ("&amp;", "&"),
            ):
                text = text.replace(a, b)
            runs.append((fonts.get(font, ""), text))
        pages.append(runs)
    return pages


_OBJSTM = re.compile(rb"/ObjStm.{0,400}?stream\r?\n", re.S)


def _has_font(path):
    """Whether a PDF has one of FONT_SIGNS's fonts: its name in the file's bytes, or in its
    compressed object streams (where a newer PDF keeps its fonts' descriptions)."""
    entries = FONT_SIGNS + tuple(e for _, d in DOCUMENTS.items() for e in d.get("font_signs", ()))
    wanted = [f.encode() for entry in entries for f in entry[0]]
    with open(path, "rb") as f:
        data = f.read()
    if any(name in data for name in wanted):
        return True
    for m in _OBJSTM.finditer(data):
        end = data.find(b"endstream", m.end())
        try:
            inner = zlib.decompress(data[m.end() : end if end > 0 else None])
        except zlib.error:
            continue
        if any(name in inner for name in wanted):
            return True
    return False


def _font_key(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (path, st.st_size, st.st_mtime_ns)


def font_start(path, reading=None):
    """Start pdftohtml on a PDF that has one of FONT_SIGNS's fonts (`_has_font`), so that it
    runs beside pdftotext; `font_runs` takes its output (both by `reading`)."""
    reading = _reading(reading)
    key = _font_key(path)
    if key is None or key in reading.fonts or key in reading.pending:
        return
    try:
        if not _has_font(path):
            reading.fonts.clear()
            reading.fonts[key] = ([], [])
        else:
            reading.pending.clear()
            reading.pending[key] = subprocess.Popen(
                ["pdftohtml", "-xml", "-i", "-q", "-stdout", "-enc", "UTF-8", path],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
    except OSError:
        pass


def font_runs(path, reading=None):
    """(runs, keys) of a PDF, kept in `reading`: its `font_runs_of` and their `font_keys`;
    none when it has none of FONT_SIGNS's fonts (`_has_font`: pdftohtml is slower), or when
    pdftohtml is not there or fails. With a reading whose `run` is a test's, pdftohtml is run by
    it for a file that has such a font."""
    reading = _reading(reading)
    key = _font_key(path)
    if key is None:
        return [], []
    if key not in reading.fonts:
        got, out, code = [], b"", 1
        try:
            if key in reading.pending:
                proc = reading.pending.pop(key)
                out, code = proc.communicate()[0], proc.returncode
            elif _has_font(path):
                done = reading.run(
                    ["pdftohtml", "-xml", "-i", "-q", "-stdout", "-enc", "UTF-8", path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                out, code = done.stdout, done.returncode
        except OSError:
            pass
        if not code:
            got = font_runs_of(out.decode("utf-8", "replace"))
        reading.fonts.clear()
        reading.fonts[key] = (got, font_keys(got, os.path.basename(path)))
    return reading.fonts[key]


_VISIBLE = re.compile(r"[^\s\x00-\x1f]")


def _flat(text):
    """`text` without its whitespace and control characters, and where each character stands."""
    keep = [m.start() for m in _VISIBLE.finditer(text)]
    return "".join(text[i] for i in keep), keep


def _find_all(text, part):
    out, at = [], text.find(part)
    while at >= 0:
        out.append(at)
        at = text.find(part, at + 1)
    return out


def font_keys(runs, name=""):
    """Per page of `font_runs_of`, [(sign, [(text, before)])] for each glyph of FONT_SIGNS: a run
    of the font that is the glyph alone, followed by what the font's entry asks; the texts
    around it, without whitespace (FONT_CONTEXT, `before` characters of them before the glyph),
    that stand nowhere in pdftohtml's reading but at such a glyph. `name`: the file's name, for
    the entries that hold only for some files (DOCUMENTS' `font_signs`)."""
    entries = FONT_SIGNS + tuple(settings(name).get("font_signs", ()))
    out = []
    for page_runs in runs:
        xml, marks = "", {}  # marks: position in xml -> sign
        for font, text in page_runs:
            bare = "".join(text.split())
            for fonts, glyphs, then in entries:
                if font in fonts and bare in glyphs:
                    marks[len(xml)] = (glyphs[bare], then)
            xml += bare
        keys = []
        for at, (sign, then) in marks.items():
            if then is not None and not then.match(xml, at + 1):
                continue
            texts = []
            for kb, ka in FONT_CONTEXT:
                before, after = xml[max(0, at - kb) : at], xml[at + 1 : at + 1 + ka]
                text = before + xml[at] + after
                if len(text) > 5 and all(p + len(before) in marks for p in _find_all(xml, text)):
                    texts.append((text, len(before)))
            if texts:
                keys.append((sign, texts))
        out.append(keys)
    return out


def font_signs(pages, runs, keys=None):
    """`pages` (pdftotext's reading) with each glyph of FONT_SIGNS put right where the text
    around it (`font_keys`, the longest first) stands in the page; a glyph whose place cannot be
    told so is left as it is read. `keys`: `font_keys(runs)`, when they were made before."""
    keys = font_keys(runs) if keys is None else keys
    out = []
    for n, page in enumerate(pages):
        if n >= len(keys) or not keys[n]:
            out.append(page)
            continue
        flat, where = _flat(page)
        chars = list(page)
        for sign, texts in keys[n]:
            for text, before in texts:
                found = _find_all(flat, text)
                if found:
                    for p in found:
                        chars[where[p + before]] = sign
                    break
        out.append("".join(chars))
    return out


STRUCK_SIGNS = {">": "≥", "<": "≤"}


def struck_signs(pages, as_read, name):
    """`pages` of a file whose settings say `struck_signs` with each ">" and "<" that pdftotext
    itself gave (`as_read`, the same pages before a font's glyphs were put right, a character for
    a character) as the sign the page prints: "≥" and "≤". Done here and once, not in
    `clean_signs`, which reads a row twice and writes the file's strict signs as ">" and "<"."""
    if not settings(name).get("struck_signs"):
        return pages
    return [
        "".join(STRUCK_SIGNS.get(c, c) if c == was else c for c, was in zip(page, before))
        for page, before in zip(pages, as_read)
    ]


def control_signs(pages, name):
    """`pages` of the file `name` with its control characters put right (DOCUMENTS' `control`:
    characters pdftotext gives for a glyph with no Unicode name, which stand for a different
    sign in each file; a character not named is read as a bullet at a line's start and as a
    space elsewhere, as before)."""
    signs = settings(name).get("control")
    if signs:
        table = {ord(k): v for k, v in signs.items()}
        return [page.translate(table) for page in pages]
    return pages


def furniture(pages, share=0.5, least=3, alternate=False):
    """Lines that stand on more than `share` of the pages (and on `least` pages at least): the
    running title, the copyright notice, a page total on its own line. With `alternate`, also
    those of three words or more, with no grade, on more than `share` of the odd or of the even
    pages: a running title printed on every other page (issue #338)."""
    seen = collections.Counter()
    for page in pages:
        seen.update({line.strip() for line in page.splitlines() if line.strip()})
    floor = max(least, int(len(pages) * share) + 1)
    out = {line for line, n in seen.items() if n >= floor}
    if alternate:
        for half in (pages[0::2], pages[1::2]):
            out |= {
                x
                for x in furniture(half, share, least)
                if len(x.split()) >= 3 and not GRADED_MARK.search(x)
            }
    return out


# ---------------------------------------------------------------- tidying a row's text (issue #321)

# Comparison signs a PDF's font gives as other characters. Everywhere: ">_" and "<_" (the sign
# and its bar apart), a double dagger before a figure (at least), "≏" (about). The double
# dagger only after a space or an opening bracket and not after a sentence's full stop: a
# footnote's dagger stands after a word or figure ("syndrome‡11", "16‡ 21"), in a list of marks
# ("†,‡ 1") or opens a footnote ("records. ‡6"), as a whole page shows (issue #340)
SIGNS = (
    (re.compile(r">_\s?(?=\d)"), "≥"),
    (re.compile(r"<_\s?(?=\d)"), "≤"),
    (re.compile(r"(?:^|(?<=[\s(\[])(?<!\w\w\.\s))‡\s?(?=\d)"), "≥"),
    (re.compile(r"≏\s?(?=\d)"), "~"),
    # Elsevier's equals sign as "¼" ("n ¼ 12"), between a word or a bracket and a figure. Left
    # as read where it may be a quarter: before a word or a dash, after a figure, after a word
    # that leads to an amount ("reduce by ¼ 2 weekly") and before a dose (review of 2026-12-22)
    (
        re.compile(
            r"(?:(?<=[^\W\d_])|(?<=[A-Za-z]\d)|(?<=[)\]%²]))(?<!\bby)(?<!\bover)(?<!\bof)(?<!\bto)(?<!\btake)"
            r"[ ]?¼[ ]?(?=[<>≤≥−]?\s?\.?\d)(?!\s?[\d.,]+\s?(?:mg|g|µg|mcg|mL|ml|tablets?)\b)"
        ),
        " = ",
    ),
)
# HighWire's symbol font comes out as characters no guideline prints ("⬍3 ␮g" is "<3 µg"):
# each stands for one sign, wherever it is read (review of 2026-12-22)
SIGN_LETTERS = str.maketrans(
    {
        "\u242e": "µ",
        "\u2b0d": "<",
        "\u2b0e": ">",
        "\u2c55": "≤",
        "\u2c56": "≥",
        "\u2afb": "×",
        "\u2afa": "−",
        "\u2afe": "±",
        "\u2af9": "+",
        "\u2afd": "=",
        "\u2b03": "~",
        "\u2423": "α",
        "\u2424": "β",
    }
)
# Only in the files whose settings name them (DOCUMENTS: `bar_signs` for "bar", `signs` for the
# others), where the page was seen to mean the sign: elsewhere the same characters can be what
# they look like ("> −2.5"). Applied in this order.
SIGN_GROUPS = {
    # The Journal of Hepatology's font sets the at-least sign as ">" with a bar under it, which
    # pdftotext reads as "> −" (each EASL file named was compared with its page images, #321):
    # before a figure, a fibrosis stage ("F3") or a grade in Roman figures ("II")
    "bar": (
        (re.compile(r">\s?−\s?(?=\d|F\d|[IV]+\b)"), "≥"),
        (re.compile(r"<\s?−\s?(?=\d|F\d|[IV]+\b)"), "≤"),
    ),
    # these journals' fonts give an en dash between figures as "e" ("3e6 months"); the ESMO
    # files' three places were seen on the page (issue #321)
    "dash_e": ((re.compile(r"(?<=\d)e(?=\d)"), "–"),),
    # ESC's 2022 fonts (and ATS OHS 2019): each place in their rows seen on the page (#321)
    "comma_dot": (
        (re.compile(r"(?<=[\s(]),\s?(?=\d)"), "<"),  # also "LVEF , 50%"
        (re.compile(r"(?<=[\s(])\.(?=\d)"), ">"),
        # as the font's sign is put right (FONT_SIGNS), with no space before its figure
        (re.compile(r"(?<=[\s(])([<>]) (?=\d)"), r"\1"),
    ),
    # The groups below were found in the built library's text, where every place each one changes
    # was read, and compared with page images of each file on the owner's computer (2026-12-22),
    # but for EASL ALD 2018's "lg" and Fifth UDMI 2026's "5", which were not seen there.
    #
    # ACG's and ASH's sign font beside "comma_dot": ">" also with a space after it ("dot_space",
    # ATS OHS 2019 too), "≤" as "#", "=" as "5" and "×" as "3". A "5" only after what a figure
    # is given of; a minus, which this font gives as "2" ("difference 5 233%"), cannot be told,
    # so a difference is left as read
    "dot_space": ((re.compile(r"(?<=[\w)] )\.\s(?=\d)"), ">"),),
    "pi_font": (
        (re.compile(r"(?<!\w)#\s?(?=\d+(?:\.\d+)?(?:\)|\s?[a-z%]|\sL\b))"), "≤"),
        (re.compile(r"\b(n|N|P|RR|OR|HR\]?|NNT|I2|R2|GBS|score|population) 5 (?=\d)"), r"\1 = "),
        (re.compile(r"(?<=\d) 3 (?=10[9⁹])"), " × "),
    ),
    # "≥" as "$" (ACG, ASH, JACC's 2026 font); not a sum of money ("$200.", "$36.00", "$18,457")
    "dollar": (
        (
            re.compile(
                r"(?<![A-Za-z])\$\s?(?!\d+\.00|[\d.]+\s(?:per|for|each|a|to\s\$\d+\sper)\b)(?=\d{1,3}(?:\.\d+)?(?:\)|\s?[a-z%]|\s\(\d))"
            ),
            "≥",
        ),
    ),
    "dollar_point": ((re.compile(r"(?<=\d)\$(?=\d)"), "."),),  # a decimal point as "$"
    "backslash": ((re.compile(r"\\\s?(?=\.?\d)"), "<"),),  # "<" as "\"
    # ">" as "." in files that also print a P value as ".04": only before a figure with a unit, a
    # range's first figure or a figure with a point of its own (".4.5")
    "dot_over": (
        (
            re.compile(
                r"(?<=[\s(])\.(?!\d+\s?%\s(?:\w+\s){0,2}(?:solution|spray|saline|cream|gel)\b)(?=[1-9]\d{0,2}(?:\.\d|[\s-]?(?:%|dB|cm|mm|days|months|years|recent"
                r"|atmospheres?)|\sto\s\d+\sdB))"
            ),
            ">",
        ),
    ),
    "l_micro": ((re.compile(r"(?<![A-Za-z])l(?=(?:g|mol)\b)"), "µ"),),  # "µg" as "lg"
    "nine_times": ((re.compile(r"(?<=\d) 9 (?=10[9⁹])"), " × "),),  # "×" as "9"
    # the Journal of Hepatology's signs of 2016 and 2017: "≥" as "P", ">" as "[" (a reference
    # closes its bracket), and "≤" as "6", which only the word before it tells ("ALP 640%")
    "jhep_2017": (
        (re.compile(r"(?<![\w/-])P(?!450\b)(?=\d)"), "≥"),
        (re.compile(r"\[(?=\d)(?![\d,;\s–-]*\])(?![^\[\]]{0,40}\])"), ">"),
        (
            re.compile(
                r"(?:(?<=\bALP )|(?<=\bGGT )|(?<=\bLSM )|(?<=\bpolyps ))"
                r"6(?=\d[\d.]*\s?(?:%|mm\b|kPa\b))"
            ),
            "≤",
        ),
    ),
}


def clean_signs(text, name=""):
    """`text` with the comparison signs a font garbled put right (SIGNS, and the SIGN_GROUPS the
    settings of the file `name` give)."""
    text = text.translate(SIGN_LETTERS)
    for pattern, sign in SIGNS:
        text = pattern.sub(sign, text)
    told = settings(name)
    groups = set(told.get("signs", ())) | ({"bar"} if told.get("bar_signs") else set())
    for group, pairs in SIGN_GROUPS.items():
        if group in groups:
            for pattern, sign in pairs:
                text = pattern.sub(sign, text)
    return text


# Signs a font still garbles in a finished text, as the groups above put them right in the files
# named: before or in a quantity with its unit, where the character read can be no part of it.
# Counted by the library's screen (`odd_signs`), so that a guideline whose font is new here is
# seen and named in DOCUMENTS once its pages are looked at (review of 2026-12-22)
_UNIT = (
    r"(?:%|(?:mg|kg|cm|mm|mL|ml|kPa|mmol|mmHg|mm Hg|dB|years?|months?|weeks?|days?|hours?"
    r"|breaths)\b)"
)
ODD_SIGN = re.compile(
    r"[<>]\s?−\s?\d[\d.,]*\s?"
    + _UNIT  # the sign and its bar apart
    + r"|(?<=[a-z)] ),\s?\d[\d.]*\s?"
    + _UNIT  # "," for "<"
    + r"|(?<=[a-z)] )\.[1-9]\d{1,2}\s?"
    + _UNIT  # "." for ">"
    + r"|(?<![A-Za-z])[$#\\]\s?\d[\d.]*\s?"
    + _UNIT  # "$", "#" and "\\" for a comparison
    + r"|(?<![\w/-])P\d[\d.]*\s?"
    + _UNIT  # "P" for "at least"
    + r"|\b(?:n|N|P|RR|OR|HR) 5 \.?\d"  # "5" for "="
    + r"|(?<=\d) [39] 10[9⁹]"  # "3" or "9" for "×"
    + r"|(?<=\d)\s?l(?:g/(?:kg|d|m|L|l)|mol/)"  # "l" for "µ"
)


def odd_signs(text):
    """How many signs of a finished text read as a character its font set for another
    (ODD_SIGN): a comparison, a times or a micro sign to read on its page."""
    return len(ODD_SIGN.findall(text or ""))


# A power of ten printed with its exponent raised ("10" and a small "9" above the line) reads
# "109" in pdftotext's text: a figure as wrong as a wrong dose (issue #334). A "10" and one or
# two digits after it, after a multiplication sign or before a count's unit, is written with the
# exponent raised ("10⁹") when `pdftotext -bbox` shows on the row's page (or the next) that
# digit in a smaller box, raised, right after a word that ends in "10". Where the page does not
# show it (a font whose raised figure is as large, or a PDF whose text is flat), only a figure
# that can be nothing else is raised (POWER_SURE): one multiplied by a "10" and an exponent, per
# litre or millilitre ("0.5 × 109/L" is no 109 of anything). Any other is left as it is read,
# and the library's screen counts it (`flat_powers`; review of 2026-12-22).
_POWER_EXP = r"10\s?(?P<exp>[3-9]|1[0-8])(?![\d,.]\d|\d|\s?%)"
POWER_FLAT = re.compile(
    r"(?<![A-Za-z])[×xX]\s?"
    + _POWER_EXP
    + r"|(?<![\d.,])"
    + _POWER_EXP.replace("exp", "exp2")
    + r"(?=\s?(?:/\s?[mµμ]?[lL]\b|cells?/[lL]\b|cells? per|copies|CFU|cfu|per litre"
    r"|colon(?:y|ies)\b|white blood cells\b))"
)
# "/L", "cells/L", "L−1" (its minus lost or not)
_PER_VOLUME = r"(?:\s?(?:cells?|platelets)?\s?/\s?[mµμ]?[lL]\b|\s?[lL]\s?[\ufffd−–-]?\s?1\b)"
POWER_SURE = re.compile(
    r"(?<=\d)(?P<times>\s?[×xX]\s?)10(?P<exp>[3-9]|1[0-2])(?=" + _PER_VOLUME + ")"
)
# what is left of them in a finished text: with the multiplication sign or the unit that makes a
# power of ten of it, or with the exponent gone ("× 10 /L", LOST_POWER)
FLAT_POWER = re.compile(
    r"(?:(?<=\d)\s?(?:[×xX\ufffd]\s?)10(?:[3-9]|1[0-2])|(?<![\d.,/])10(?:[3-9]|1[0-2]))(?="
    + _PER_VOLUME
    + r"|\s?(?:CFU|cfu|colon(?:y|ies)|white blood cells|platelets)\b)"
    r"|(?<![\d.,/])10[3-9]\s?[-–]\s?10[3-9](?=\s?(?:IU|copies)/)"
    r"|(?<=\d)\s?[×xX\ufffd]\s?10(?=\s?/\s?[mµμ]?[lL]\b)"
)
SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_BBOX_WORDS = re.compile(
    r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>'
)


def raised_powers(xml):
    """[{exponent}] per page of `pdftotext -bbox` output: the digits printed raised and smaller
    right after a word that ends in "10" (a power of ten's exponent)."""
    pages = []
    for chunk in xml.split("<page ")[1:]:
        words = [
            (float(a), float(b), float(c), float(d), _unescape(t))
            for a, b, c, d, t in _BBOX_WORDS.findall(chunk)
        ]
        tens = [w for w in words if re.search(r"(?:^|\D)10$", w[4])]
        found = set()
        for x0, y0, _x1, y1, text in words:
            if not re.fullmatch(r"\d{1,2}", text):
                continue
            for t in tens:
                h, mine = t[3] - t[1], y1 - y0
                if (  # right after it, smaller, its foot above the word's (raised), touching it
                    -1.0 <= x0 - t[2] <= 2.5
                    and mine < 0.85 * h
                    and y1 < t[3] - 0.15 * h
                    and y1 > t[1]
                ):
                    found.add(text)
                    break
        pages.append(found)
    return pages


def _raise(m, near):
    """A POWER_FLAT match with its exponent raised, when the page printed it raised (`near`)."""
    exp = m.group("exp") or m.group("exp2")
    if exp not in near:
        return m.group(0)
    at = m.start("exp" if m.group("exp") else "exp2") - m.start()
    return m.group(0)[:at].rstrip() + exp.translate(SUPERSCRIPT)


def sure_powers(text):
    """`text` with each power of ten that can be nothing else (POWER_SURE) written as one."""
    return POWER_SURE.sub(
        lambda m: m.group("times") + "10" + m.group("exp").translate(SUPERSCRIPT), text
    )


def flat_powers(text):
    """How many powers of ten a finished text still holds without their raised exponent
    (FLAT_POWER): a figure to read on its page."""
    return len(FLAT_POWER.findall(text or ""))


def raise_powers(rows, raised):
    """`rows` with each power of ten whose exponent the page printed raised (`raised`, as
    `raised_powers` gives it, pages from 1) written so ("×10⁹/L"), and the count of changes."""

    changed = 0
    for r in rows:
        page = r.get("page") or 0
        near = set().union(*(raised[p - 1] for p in (page, page + 1) if 0 < p <= len(raised)))
        text = POWER_FLAT.sub(lambda m, near=near: _raise(m, near), r["text"])
        text = sure_powers(lost_powers(text, near))
        if text != r["text"]:
            r["text"], changed = text, changed + 1
    return rows, changed


# A power of ten whose exponent pdftotext set apart from it: the exponent printed above the line
# is read as a line of its own before ("9" ... "150x 10 /ll"), so the text has a bare "×10"
# before a unit (issue #340). Written with the exponent raised only where the page (or the
# row's pages) printed exactly one exponent raised after a "10" (`raised_powers`): with two,
# which one was lost cannot be told.
LOST_POWER = re.compile(r"(?<![A-Za-z])[×xX]\s?10(?=\s?/)")
LOST_LINES = 4  # lines before the power the exponent's own line may stand on (a page's text)


def lost_powers(text, near, lone=False):
    """`text` with each bare "×10" before a unit (LOST_POWER) given the one exponent of `near`
    (`raised_powers` of its page) raised, when `near` holds one only. With `lone` (a page's
    text), only where that exponent stands on a line of its own among the LOST_LINES lines
    before, and that line is taken out."""
    if len(near) != 1:
        return text
    exp = next(iter(near))
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    edits, used = [], set()
    for m in LOST_POWER.finditer(text):
        if lone:
            line = bisect.bisect_right(starts, m.start()) - 1
            own = [
                k
                for k in range(line - 1, max(-1, line - 1 - LOST_LINES), -1)
                if k not in used
                and text[starts[k] : (starts[k + 1] if k + 1 < len(starts) else len(text))].strip()
                == exp
            ]
            if not own:
                continue
            used.add(own[0])
            end = starts[own[0] + 1] if own[0] + 1 < len(starts) else len(text)
            edits.append((starts[own[0]], end, ""))
        edits.append((m.end(), m.end(), exp.translate(SUPERSCRIPT)))
    for start, end, put in sorted(edits, reverse=True):
        text = text[:start] + put + text[end:]
    return text


def powers_of(path, pages, reading=None):
    """`raised_powers` of the given pages of a PDF (pages from 1; the others empty)."""
    run, raised = _reading(reading).run, {}
    for p in sorted(pages):
        done = run(
            ["pdftotext", "-bbox", "-q", "-f", str(p), "-l", str(p), path, "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if done.returncode == 0:
            got = raised_powers(done.stdout.decode("utf-8", "replace"))
            raised[p] = got[0] if got else set()
    last = max(raised) if raised else 0
    return [raised.get(p, set()) for p in range(1, last + 1)]


# A word printed with a hyphen ("widget-based", "Gear-Wheel") that a line's end broke at its
# hyphen: pdftotext's reading, and a model reading that, give it joined ("widgetbased"), as for
# a word that only the line's end broke. It is given its hyphen back where the document prints
# it with the hyphen inside a line and never without (issue #348): a hyphen the document does
# not print is never put in.
_HYPHEN_TOKEN = re.compile(r"[^\s]+")
_HYPHEN_EDGE = "()[]{},.;:!?\"'“”‘’*†‡"
_HYPHEN_WORD = re.compile(r"(?<![\w-])\w[\w-]*\w(?![\w-])")


def hyphen_forms(pages):
    """{joined: printed} of a document's pages read with -layout (no word joined across a line):
    each word printed with a hyphen inside a line, under its form with one of its hyphens left
    out; none where that form is printed too, or two printed words have it."""
    printed, whole = {}, set()
    for page in pages:
        for line in page.splitlines():
            for token in _HYPHEN_TOKEN.findall(line):
                word = token.strip(_HYPHEN_EDGE)
                if not word or word.endswith("-") or word.startswith("-"):
                    continue
                whole.add(word)
                parts = word.split("-")
                if len(parts) < 2 or not all(re.fullmatch(r"\w+", p) for p in parts):
                    continue
                for i in range(1, len(parts)):
                    if not (parts[i - 1][-1].isalpha() and parts[i][0].isalpha()):
                        continue  # "1-2", "type-2": not a word a line's end broke
                    joined = (
                        "-".join(parts[:i]) + parts[i] + "".join("-" + p for p in parts[i + 1 :])
                    )
                    printed.setdefault(joined, set()).add(word)
    return {k: next(iter(v)) for k, v in printed.items() if len(v) == 1 and k not in whole}


def rehyphenate(rows, forms):
    """The rows with each word that `hyphen_forms` knows joined given its printed hyphen, in
    `text` and in the other reading's `second_text`; the rows themselves changed."""
    if not forms:
        return rows
    for r in rows:
        for key in ("text", "second_text"):
            if r.get(key):
                r[key] = _HYPHEN_WORD.sub(lambda m: forms.get(m.group(0), m.group(0)), r[key])
    return rows


def pdf_of(path):
    """The library's PDF whose model rows `path` holds (`ai_file`'s inverse), when it is there;
    else `path` itself (a PDF)."""
    folder, sep, rel = path.replace("\\", "/").rpartition("/%s/" % AI_FOLDER)
    if sep and rel.endswith(AI_SUFFIX):
        for ext in (".pdf", ".PDF"):
            pdf = os.path.join(folder, *(rel[: -len(AI_SUFFIX)] + ext).split("/"))
            if os.path.isfile(pdf):
                return pdf
    return path


def tidy(rows, path, reading=None):
    """The rows of the file at `path` with their signs put right (`clean_signs`), the hyphens a
    line's end took out of the words the document prints with them put back (`rehyphenate`), and
    their powers of ten's exponents raised as printed (`raise_powers`). `path` may be the
    model's rows' file (`pdf_of` finds its PDF for the hyphens)."""
    reading = _reading(reading)
    name = os.path.basename(path)
    for r in rows:
        r["text"] = clean_signs(r["text"], name)
    if rows and reading.real:
        with contextlib.suppress(OSError):  # no pdftotext: the words as read
            rehyphenate(rows, hyphen_forms(pdf_pages(pdf_of(path), layout=True, reading=reading)))
    pages = {
        p
        for r in rows
        if POWER_FLAT.search(r["text"]) or LOST_POWER.search(r["text"])
        for p in (r.get("page") or 0, (r.get("page") or 0) + 1)
        if p > 0
    }
    if pages:
        try:
            raise_powers(rows, powers_of(path, pages, reading))
        except OSError:  # no pdftotext: the rows as read, but for what needs no page
            for r in rows:
                r["text"] = sure_powers(r["text"])
    return rows


def passage_pages(path, reading=None):
    """The pages of a PDF as the library's passages read them (issue #340): pdftotext's reading
    put right as the rows' is, page by page: a symbol font's glyphs and the file's control
    characters (`pdf_pages`), the signs a font garbled (`clean_signs`), and the powers of ten
    whose exponent the page printed raised (`raise_powers`, `lost_powers`; by the page's own
    `pdftotext -bbox`, read only for a page that has one; `sure_powers`). Ends with an empty page, as
    pdftotext's output split at its form feeds does."""
    reading = _reading(reading)
    pages = pdf_pages(path, reading=reading) + [""]
    name = os.path.basename(path)
    pages = [clean_signs(page, name) for page in pages]
    want = {
        n for n, page in enumerate(pages, 1) if POWER_FLAT.search(page) or LOST_POWER.search(page)
    }
    if not want:
        return pages
    try:
        raised = powers_of(path, want, reading)
    except OSError:  # no pdftotext -bbox: the powers as read, but for what needs no page
        return [sure_powers(page) for page in pages]
    out = []
    for n, page in enumerate(pages, 1):
        if n in want and n <= len(raised) and raised[n - 1]:
            near = raised[n - 1]
            page = POWER_FLAT.sub(lambda m, near=near: _raise(m, near), page)
            page = lost_powers(page, near, lone=True)
        out.append(sure_powers(page))
    return out


# ---------------------------------------------------------------- abbreviations (issue #324)
#
# A row's abbreviations are written out beside its wording (`expanded`; `text` and the row's id
# are not touched), each from the first source that explains it: the row itself ("widget drive
# gear (WDG)"), the legend of the row's table, the guideline's own list of abbreviations, any
# other legend or definition at first use in the same document when all of them agree, then a
# model's answer kept in the library folder (`docs/abbreviation-pass.md`). What none explains is
# named in `unexplained`. Like the rows, the sources and the answers are guideline text: they
# stay in the library folder.

ABBREV_FILE = lf.ABBREV_FILE  # in AI_FOLDER; no library file can be named so ("_" first)
CONTEXT_FILE = lf.CONTEXT_FILE
ABBREV_SOURCES = ("row", "legend", "list", "document", "model", "knowledge", "name")
# a Roman numeral, ESC's classes ("IIa"), and a level of evidence with its grade ("II-2")
ABBREV_ROMAN = re.compile(r"^(?:[IVX]+|I{1,3}[ab]?|IV[ab]?|[IV]{1,3}-\d)$")
# words set in capitals, the grade markers of a graded row, the guidelines' own names, and the
# Latin shorthands that are not abbreviations to write out
ABBREV_STOP = frozenset(
    [
        "LoE",
        "GRADE",
        "IU",
        "NOT",
        "AND",
        "OR",
        "NO",
        "ALL",
        "IN",
        "IF",
        "OF",
        "THE",
        "WITH",
        "FOR",
        "TO",
        "BE",
        "IS",
        "AS",
        "AT",
        "BY",
        "ON",
        "DO",
        "ANY",
        "ONLY",
        "NICE",
        "ESC",
        "EASL",
        "KDIGO",
        "BTS",
        "OK",
        "UK",
        "EU",
        "USA",
        "US",
        "e.g.",
        "i.e.",
        "et.al.",
        "vs.",
        "cf.",
    ]
)
# English words of ABBREV_STOP: a short form where a legend of the document defines it, set in
# capitals ("AS", aortic stenosis; issue #338); the names and markers stay stop words
ABBREV_STOP_WORDS = frozenset(
    [
        "NOT",
        "AND",
        "OR",
        "NO",
        "ALL",
        "IN",
        "IF",
        "OF",
        "THE",
        "WITH",
        "FOR",
        "TO",
        "BE",
        "IS",
        "AS",
        "AT",
        "BY",
        "ON",
        "DO",
        "ANY",
        "ONLY",
        "US",
    ]
)
ABBREV_LONGEST = 14
ABBREV_TOKEN = re.compile(
    r"(?<![\w.-])(?:(?:[a-z]\.){2,}(?![a-z])|(?:[a-z]\.){2,}[a-z]\b\.?"
    r"|[A-Za-z0-9α-ωµ]+(?:(?:[-/]|[:&](?=[A-Z]))[A-Za-z0-9α-ω]+)*(?!\w))"
)
# a dotted form, its last letter with or without its dot ("i.v.", "b.i.d"; issue #348)
ABBREV_DOTTED = re.compile(r"^(?:[a-z]\.){2,}(?:[a-z]\.?)?$")
# a capital with a subscript set on the line ("Vmax", "Cmin")
ABBREV_SUBSCRIPTED = re.compile(r"^[A-Z](?:max|min|ss)$")
ABBREV_WORD = re.compile(r"^[A-Z][a-z]{2,}$")  # a capitalised ordinary word
# a short form in a legend: "WDG", "HDb-WX", "i.v.", "NYHA I" (with a capital or a digit)
ABBREV_SHORT = r"[A-Za-zα-ωµ0-9](?:[\w.+/\-]|\([a-z0-9]{1,3}\)){0,15}(?: [A-Z0-9][\w+/\-]{0,6})?"
ABBREV_ENTRY = re.compile(
    r"^\s*(%s)(?:, | = |: |=)\s*([A-Za-zα-ω0-9(][^;=]{1,110})$" % ABBREV_SHORT
)
ABBREV_FIRST = re.compile(
    r"(?:^|[.:)\]\d]\s+|\n)(%s)(?:, | = |: |=)\s*([A-Za-zα-ω0-9(][^;=.]{1,110})$" % ABBREV_SHORT
)
ABBREV_LAST = re.compile(
    r"^\s*(%s)(?:, | = |: |=)\s*([A-Za-zα-ω0-9(][^;=]{1,110}?)(?:\.(?:\s|$)|$)" % ABBREV_SHORT
)
ABBREV_LINE = re.compile(r"^(%s)(?:: |\t| = )\s*([A-Za-z(][^;=\t]{1,110})$" % ABBREV_SHORT)
ABBREV_NOT_LONG = re.compile(r"doi|\b(?:19|20)\d\d\b|et al|Figure|Table|Chapter")
ABBREV_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:list of )?(?:abbreviations?(?: and acronyms)?|"
    r"acronyms and abbreviations)\s*:?\s*$",
    re.I,
)
ABBREV_LEAD = re.compile(r"^\s*(?:Abbreviations?|ABBREVIATIONS?):", re.M)
ABBREV_CELL = re.compile(
    r"^[A-Za-zα-ωµ0-9](?:[\w.+/\-]|\([a-z0-9]{1,3}\)){0,17}(?: [A-Z0-9][\w+/\-]{0,8})?$"
)
ABBREV_PAREN = re.compile(r"\(([A-Za-zα-ωµ0-9][\w+/\-]{1,13})(?:[;,][^)]{0,40})?\)")
ABBREV_REFERENCES = re.compile(r"^\s*(?:\d+\.?\s+)?References\s*$")
ABBREV_LIST_PAGES = 5  # pages after the list's heading read for it
ABBREV_LIST_LEAST = 8  # entries a page of the list gives
ABBREV_LEGEND_PAGES = 3  # pages on a table continued to find its legend
ABBREV_LONG_WORDS = 12
# a full stop that ends a sentence: not after "vs", "e.g", "i.e", "et al", "St" or an initial
# ("S. aureus", "J. D. D.")
# a short form set before its long form, which lists one word or phrase per letter: "SNAPP
# (symptoms, nutrition, antibiotics, pain, pancreas)" (issue #336)
ABBREV_SPELLED = re.compile(r"(?<![\w-])([A-Z]{3,8})\s?\(([^()]{5,250})\)")
# a drug's letters in a regimen's code, as a guideline gives them: "lenalidomide (abbreviated as
# 'R' in combinations)" (issue #336)
ABBREV_REGIMEN_CODE = re.compile(
    r"((?:[A-Za-z][\w-]{1,30}mab\s+)?[A-Za-z][\w-]{3,40})\s*"
    r"\(abbreviated as [‘'\"]([A-Za-z]{1,6})[’'\"] in combinations?\)"
)  # an antibody's conjugate by both its words ("widgetumab vedotin")
ABBREV_STOP_DOT = r"(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\bal)(?<!\bSt)(?<!\b[A-Za-z])\."


def bare(text):
    """The lower-case letters and digits of a text, joined: a place in a page that pdftotext's
    line breaks and spacing do not move."""
    return "".join(re.findall(r"[a-z0-9]+", text.lower()))


def flat(text):
    """A page's text with the ligatures put right and a word hyphenated at a line's end joined."""
    for a, b in LIGATURES.items():
        text = text.replace(a, b)
    text = re.sub(r"\xad\s*", "", text.replace("\x02", "-"))  # a soft hyphen; a hyphen's glyph
    return re.sub(r"([a-z])-\n(?!(?:or|and|to)\b)([a-z])", r"\1\2", text)


def _short_ok(short):
    """A legend's short form: with a capital or a digit, or dotted; not only digits, not a
    reference's number ("A12."), not a capitalised ordinary word."""
    return (
        bool(re.search(r"[A-Za-zα-ω]", short))
        and (bool(re.search(r"[A-Z0-9]", short)) or bool(ABBREV_DOTTED.match(short)))
        and not re.match(r"^[A-Z]?\d+\.?$", short)
        and (not ABBREV_WORD.match(short.split(" ")[0]) or bool(ABBREV_SUBSCRIPTED.match(short)))
    )


def _entry(short, long):
    """(short, long) of a legend's entry fit to keep, or None."""
    long = " ".join(long.split())
    # the next entry of a legend that sets some apart by commas: "WDG, widget gear, GTWx, ...";
    # what follows a legend's last entry without a full stop: the heading of the next block
    # ("AFFILIATIONS: ...") or a table's footnote ("aClass of recommendation")
    nxt = re.search(
        r", [\w-]*[A-Z][\w-]*[A-Z][\w-]*, |\s[A-Z]{4,}:|\s[a-h] ?(?:Class of recommendation"
        r"|Level of evidence)",
        long,
    )
    if nxt:
        long = long[: nxt.start()]
    long = long.rstrip(" .,")
    if not long or len(long.split()) > ABBREV_LONG_WORDS or ABBREV_NOT_LONG.search(long):
        return None
    if not _short_ok(short) or long == short:
        return None
    return short, long


def candidate(token, known=(), defined=()):
    """Whether a token of a row is an abbreviation: two capitals or more (not a Roman numeral,
    not a word set in capitals, unless the document's legends define it, `defined`: "AS"; issue
    #338), a dotted form ("i.v."), or a short form the document's own legends or list hold."""
    if (token in ABBREV_STOP and token not in defined) or len(token) > ABBREV_LONGEST:
        return False
    if ABBREV_DOTTED.match(token) or ABBREV_SUBSCRIPTED.match(token):
        return True
    if ABBREV_ROMAN.match(token):
        return False
    if sum(1 for c in token if c.isupper()) >= 2:
        return True
    return (
        token in known
        and len(token) >= 2
        and bool(re.search(r"[A-Z0-9]", token))
        and not ABBREV_WORD.match(token)
    )


def lookup(token, table):
    """(key, long) of a token in a map of short forms: as printed, then without a plural "s",
    then without a footnote letter after it ("WDGc"); None."""
    if token in table:
        return token, table[token]
    if token.endswith("s") and token[:-1] in table:
        return token[:-1], table[token[:-1]]
    if re.search(r"[a-h]$", token) and token[:-1] in table and candidate(token[:-1]):
        return token[:-1], table[token[:-1]]
    return None


def abbreviations_in(text, known=(), defined=()):
    """[(start, end, printed, key)] of the abbreviations of a row in order: a token looked up
    whole first (a compound the guideline lists whole, "HDb-WX"), else by its parts between "-"
    and "/" ("GTW-related"), the longest listed run of parts first; a short form of `known`
    that tokens do not reach ("Lp(a)") as printed."""
    known = dict.fromkeys(known)
    out, taken = [], []
    odd = [k for k in known if len(k) >= 2 and not ABBREV_TOKEN.fullmatch(k)]
    for k in sorted(odd, key=len, reverse=True):
        for m in re.finditer(r"(?<![\w.])%s(?!\w)" % re.escape(k), text):
            if not any(a < m.end() and m.start() < b for a, b in taken):
                taken.append((m.start(), m.end()))
                out.append((m.start(), m.end(), k, k))
    for m in ABBREV_TOKEN.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        token, at = m.group(0), m.start()
        whole = candidate(token, known, defined)
        segs = [(at + x.start(), at + x.end()) for x in re.finditer(r"[^-/]+", token)]
        if len(segs) == 1 or lookup(token, known):
            if whole:
                out.append((m.start(), m.end(), token, token))
            continue
        pieces, listed, i = [], False, 0
        while i < len(segs):
            for j in range(len(segs) - 1, i, -1):
                run = text[segs[i][0] : segs[j][1]]
                if lookup(run, known):
                    pieces.append((segs[i][0], segs[j][1], run, run))
                    listed, i = True, j + 1
                    break
            else:
                part = text[segs[i][0] : segs[i][1]]
                if candidate(part, known, defined):
                    pieces.append((segs[i][0], segs[i][1], part, part))
                    listed = listed or bool(lookup(part, known))
                i += 1
        if pieces and (len(pieces) == 1 or listed or not whole):
            out += pieces
        elif whole and pieces:  # not a unit with one abbreviation-like part ("IU/litre")
            out.append((m.start(), m.end(), token, token))
    return sorted(out)


def legends(page_text):
    """[(offset, {short: long})] of the legends of a page: a run of two or more pieces between
    semicolons that each read "SHORT, long", "SHORT = long" or "SHORT: long" (the first entry the
    end of the piece before the run's second, the last cut at its full stop), and a run of three
    or more lines "SHORT: long" or "SHORT<tab>long". `offset` is where the legend starts in
    `flat(page_text)`."""
    text = flat(page_text)
    pieces, pos = [], 0
    for piece in text.split(";"):
        pieces.append((pos, piece))
        pos += len(piece) + 1
    out, run = [], None

    def close():
        if run is not None and len(run[1]) >= 2:
            out.append(run)

    for i, (at, piece) in enumerate(pieces):
        one = " ".join(piece.split())
        m = ABBREV_ENTRY.match(one)
        if (
            m
            and run is not None
            and "\n\n" not in piece.strip()
            and not re.search(r"(?<!e\.g)(?<!i\.e)\.\s+[A-Za-z(]", one)
        ):
            got = _entry(m.group(1), m.group(2))
            if got:
                run[1].setdefault(*got)
                continue
        if run is not None:
            head = piece.split("\n\n")[0] if "\n\n" in piece else piece
            m = ABBREV_LAST.match(" ".join(head.split()))
            got = m and _entry(m.group(1), m.group(2))
            if got:
                run[1].setdefault(*got)
            close()
            run = None
        if i + 1 < len(pieces):
            tail = piece.split("\n\n")[-1]
            one, got, at_ = re.sub(r"[ \t]+", " ", tail.strip(" \t")), None, 0
            while not got:  # the leftmost that is an entry ("Abbreviations: WDG, ...")
                m = ABBREV_FIRST.search(one, at_)
                if not m:
                    break
                got, at_ = _entry(m.group(1), m.group(2)), m.start(1) + 1
            if got:
                start = at + max(0, len(piece) - len(tail)) + tail.find(m.group(1)[:3])
                run = (start, dict([got]))
    close()
    # runs of lines
    lines, pos, block = text.split("\n"), 0, []
    for line in lines + [""]:
        m = ABBREV_LINE.match(line.strip())
        got = m and len(m.group(1)) <= 12 and _entry(m.group(1), m.group(2))
        bare_line = line.strip()
        if got:
            block.append((pos, got))
        elif (
            block
            and re.match(r"[a-z(]", bare_line)
            and len(bare_line.split()) <= 4
            and not re.match(r"\S+:\s", bare_line)  # an entry whose capital was read small
        ):
            # the long form of the entry above, wrapped onto this line
            short, long = block[-1][1]
            block[-1] = (block[-1][0], (short, long + " " + bare_line.rstrip(" .")))
        else:
            if len(block) >= 3:
                out.append((block[0][0], dict(g for _, g in block)))
            block = []
        pos += len(line) + 1
    return sorted(out, key=lambda x: x[0])


def _cells(line):
    """[(column, text)] of a -layout line's cells: text between runs of two spaces or a tab."""
    return [(m.start(), m.group(0)) for m in re.finditer(r"[^\s](?:[^\t ]| (?! ))*", line)]


def _list_page(text):
    """{short: long} of one -layout page of a guideline's list, read cell by cell: a short form
    followed by a cell of words is an entry (two on a line where the list has two columns), and
    a line without one continues the long forms above it in their columns."""
    got, open_cols, short_cols = {}, {}, {}  # short_cols: an open long form's short's column
    for line in text.splitlines():
        cells = _cells(line)
        used, here, k = set(), {}, 0
        shorts = {}
        while k + 1 < len(cells):
            (at, a), (col, b) = cells[k], cells[k + 1]
            if (
                not any(abs(c - at) <= 2 for c in open_cols)  # a long form going on (#348)
                and ABBREV_CELL.match(a)
                and _short_ok(a)
                and re.match(r"[A-Za-z(0-9]", b)
                and (len(b) > len(a) or " " in b)
                and not (ABBREV_CELL.match(b) and b.isupper())
            ):
                got.setdefault(a, b)
                here[col], shorts[col] = a, at
                used.update((k, k + 1))
                k += 2
            else:
                k += 1
        starts = [c for n, (c, _) in enumerate(cells) if n not in used]
        for n, (col, cell) in enumerate(cells):
            if n in used:
                continue
            near = [c for c in open_cols if abs(c - col) <= 2]
            heading = re.match(r"[A-Z]{3,}\b", cell)  # "AFFILIATIONS:", the next block's heading
            # a cell in the short forms' column on the line: an entry not read as one (a short
            # form in small letters, "e-widgets"), which ends the long form beside it (#348)
            new_entry = near and any(abs(c - short_cols.get(near[0], -9)) <= 2 for c in starts)
            if near and open_cols[near[0]] in got and not heading and not new_entry:
                short = open_cols[near[0]]
                got[short] = got[short] + " " + cell
                here[near[0]] = short
                shorts[near[0]] = short_cols.get(near[0], -9)
        open_cols, short_cols = here, shorts
    return {k: v for k, v in (_entry(a, b) or (None, None) for a, b in got.items()) if k}


def abbreviation_list(plain, layout):
    """({short: long}, [pages]) of the guideline's own list of abbreviations: read from -layout
    on the page whose line is its heading ("Abbreviations and acronyms", in the plain reading or
    -layout) and the pages after it while each gives ABBREV_LIST_LEAST entries; also a legend of
    six entries or more on a page with the heading or a line "Abbreviations:", and a run of six
    lines or more."""
    found, pages = {}, []
    starts = sorted(
        {
            n
            for view in (plain, layout)
            for n, page in enumerate(view)
            if any(ABBREV_HEADING.match(x) for x in page.splitlines())
        }
    )
    for s in starts:
        for n in range(s, min(s + ABBREV_LIST_PAGES + 1, len(layout))):
            got = _list_page(layout[n])
            if len(got) >= ABBREV_LIST_LEAST:
                for k, v in got.items():
                    found.setdefault(k, v)
                if n + 1 not in pages:
                    pages.append(n + 1)
            elif n > s:
                break
    for n, page in enumerate(plain):
        headed = n in starts or ABBREV_LEAD.search(page)
        for _, entries in legends(page):
            if len(entries) >= 6 and (headed or _line_run(page, entries)):
                for k, v in entries.items():
                    found.setdefault(k, v)
                if n + 1 not in pages:
                    pages.append(n + 1)
    return found, sorted(pages)


def _line_run(page, entries):
    """Whether a legend of a page was a run of lines (each entry a line of its own)."""
    lines = {x.strip().split(":")[0].split("\t")[0].split(" =")[0] for x in page.splitlines()}
    return all(k in lines for k in entries)


def sh_long(short, before):
    """The long form a short form stands for at the end of `before` (Schwartz and Hearst): its
    letters and digits, right to left, each found in order in the words before, the first at a
    word's start; None when they are not, or when it is not longer than the short form or has
    more than 2·len+3 words."""
    words = before.split()[-min(len(short) + 5, 2 * len(short)) :]
    long = " ".join(words)
    s, n = len(short) - 1, len(long) - 1
    while s >= 0:
        c = short[s].lower()
        if not c.isalnum():
            s -= 1
            continue
        while n >= 0 and (long[n].lower() != c or (s == 0 and n > 0 and long[n - 1].isalnum())):
            n -= 1
        if n < 0:
            return None
        n, s = n - 1, s - 1
    out = long[long.rfind(" ", 0, n + 2) + 1 :]
    out = out.lstrip("(\"'“")
    if len(out) <= len(short) or len(out.split()) > 2 * len(short) + 3:
        return None
    if out.count(")") > out.count("("):  # the end of another bracket: "QRX) and widget gear"
        return None
    if re.match(r"(?:and|or|and/or|of|in|the|with|for|to|by|at|on|as)\b", out, re.I):
        return None  # a small word does not open a long form: "and/or widget gears" (#348)
    return out


def _plain_long(long):
    """Whether a long form read from the running text is one phrase: no comma, semicolon or
    sentence's end, at most ABBREV_LONG_WORDS words, and no capitalised word after a
    small-lettered first one (words of a box or a heading the reading set beside it)."""
    words = long.split()
    if re.search(r"[,;]|%s\s" % ABBREV_STOP_DOT, long) or len(words) > ABBREV_LONG_WORDS:
        return False
    return words[0][:1].isupper() or not any(w[:1].isupper() for w in words[1:])


def first_uses(plain):
    """{short: [(page, long)]} of the definitions at first use in a document's text, "long form
    (SHORT)", up to three each (`sh_long`); the reference list, from its heading in the second
    half of the document on, is not read (issue #348)."""
    starts, parts, at = [], [], 0
    for n, page in enumerate(plain):
        refs = n >= len(plain) // 2 and any(ABBREV_REFERENCES.match(x) for x in page.splitlines())
        if refs:  # the reference list: the long forms of other documents' titles (issue #348)
            page = re.split(r"(?m)^\s*(?:\d+\.?\s+)?References\s*$", page, maxsplit=1)[0]
        text = " ".join(flat(page).split())
        starts.append(at)
        parts.append(text)
        at += len(text) + 1
        if refs:
            break
    text = " ".join(parts)
    out = {}
    for m in ABBREV_PAREN.finditer(text):
        short = m.group(1)
        if short.endswith("s") and candidate(short[:-1]):
            short = short[:-1]
        if not candidate(short):
            continue
        long = sh_long(short, text[max(0, m.start() - 200) : m.start()])
        if not long or long == short or not _plain_long(long):
            continue
        got = out.setdefault(short, [])
        if len(got) < 3 and long not in [x for _, x in got]:
            got.append((bisect.bisect_right(starts, m.start()), long))
    for m in ABBREV_SPELLED.finditer(text):
        for short, long in spelled_out(m.group(0)).items():
            got = out.setdefault(short, [])
            if len(got) < 3 and long not in [x for _, x in got]:
                got.append((bisect.bisect_right(starts, m.start()), long))
    return out


def spelled_out(text):
    """{short: long} of the short forms a text spells out after them, one word or phrase per
    letter between commas, "SNAPP (symptoms, nutrition, ...)" (ABBREV_SPELLED; issue #336)."""
    out = {}
    for m in ABBREV_SPELLED.finditer(text):
        short, parts = m.group(1), [x.strip() for x in m.group(2).split(",")]
        parts[-1:] = [x.strip() for x in re.split(r"\band\b", parts[-1]) if x.strip()]
        if len(parts) == len(short) and all(
            x[:1].lower() == c.lower() for x, c in zip(parts, short)
        ):
            out.setdefault(short, " ".join(m.group(2).split()))
    return out


def regimen_codes(plain):
    """{letters: drug} of the codes a guideline says it sets for drugs in regimens' names
    (ABBREV_REGIMEN_CODE; issue #336)."""
    text = " ".join(" ".join(flat(page).split()) for page in plain)
    return {m.group(2): m.group(1) for m in ABBREV_REGIMEN_CODE.finditer(text)}


def regimen_drugs(token, codes):
    """The drugs of a regimen's code ("WidRd": widgetumab, rodamide and dexwidget) when every
    part of it is a code of `codes`, else None; [] when it is a regimen's code with parts the
    guideline does not give (capitalised parts, at least one of them a code of `codes`, and
    small letters in it), else None. Issue #336."""
    if not codes or not re.fullmatch(r"(?:[A-Z][a-z]{0,3}|d)+", token or ""):
        return None
    if re.fullmatch(r"[A-Z]{2,}s", token):  # a short form's plural ("WDGs")
        return None
    parts = re.findall(r"[A-Z][a-z]{0,3}|d", token)
    if token.isupper():
        return None
    if "MP" in token:  # melphalan and prednisone, whatever "P" stands for elsewhere
        return []
    # the longest code at each place: "Dara" before "D"
    got, i, known = [], 0, sorted(codes, key=len, reverse=True)
    while i < len(token):
        for code in known:
            if token.startswith(code, i):
                got.append(codes[code])
                i += len(code)
                break
        else:
            break
    if i == len(token):  # two codes at least: "Rd" too (issue #338)
        return got if len(got) >= 2 else None
    if len(parts) < 2:
        return None
    coded = any(
        re.search(r"%s(?=[A-Z]|d?$)" % re.escape(c), token) for c in codes if c[:1].isupper()
    )
    return [] if coded else None


def _drugs(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def abbreviation_sources(path, plain=None, layout=None, reading=None):
    """What a document says its abbreviations stand for, for `expand`: {"legends": per page
    [(place, {short: long})] (the place in `bare` of the page), "list": the guideline's own
    list, "list_pages", "text": `first_uses`, "bare": per page the bare text}. Reads the PDF
    as plain text (as the family's parser read it: `reading` keeps that), and with -layout
    when the plain text has a list's heading, unless given the pages."""
    reading = _reading(reading)
    plain = pdf_pages(path, reading=reading) if plain is None else plain
    if layout is None:  # read with -layout only for a guideline's own list
        headed = any(ABBREV_HEADING.match(x) for page in plain for x in page.splitlines())
        layout = pdf_pages(path, layout=True, reading=reading) if headed else [""] * len(plain)
    legs, bares = [], []
    for page in plain:
        text = flat(page)
        legs.append([(len(bare(text[:at])), m) for at, m in legends(page)])
        bares.append(bare(text))
    found, pages = abbreviation_list(plain, layout)
    return {
        "legends": legs,
        "list": found,
        "list_pages": pages,
        "text": first_uses(plain),
        "bare": bares,
        "regimens": regimen_codes(plain),
    }


def source_entries(sources):
    """[(page, source, short, long)] of what the build read, in reading order: each legend
    (`legend`, its page), the guideline's list (`list`, its first page) and each definition at
    first use (`text`, its page): the database's `abbreviations` table."""
    out = []
    for n, legs in enumerate(sources.get("legends") or []):
        for _, entries in legs:
            out += [(n + 1, "legend", k, v) for k, v in entries.items()]
    first = (sources.get("list_pages") or [None])[0]
    out += [(first, "list", k, v) for k, v in (sources.get("list") or {}).items()]
    for k, got in sorted((sources.get("text") or {}).items()):
        out += [(page, "text", k, v) for page, v in got]
    return out


def _fold(text):
    return {
        w[:-1] if w.endswith("s") else w for w in re.sub(r"[^\w]+|_", " ", text.casefold()).split()
    }


def same_long(a, b):
    """Whether two long forms are one meaning: the same letters and digits ("post-traumatic",
    "posttraumatic"), or folded (case, everything but letters and digits, a final "s"), one's
    words hold the other's, or Dice's coefficient is 0.6 or more."""
    x, y = _fold(a), _fold(b)
    if not x or not y:
        return x == y
    if bare(a).rstrip("s") == bare(b).rstrip("s"):  # "post-traumatic", "posttraumatic"
        return True
    return x <= y or y <= x or 2 * len(x & y) / (len(x) + len(y)) >= 0.6


def cased(long, first):
    """A long form as it is set in the row: its first letter made small unless another of its
    words is capitalised (a proper name) or its second letter is a capital; capitalised at the
    row's start (`first`)."""
    words = long.split()
    keep = len(long) > 1 and long[1].isupper()
    keep = keep or any(w[:1].isupper() for w in words[1:])
    if first:
        return long[:1].upper() + long[1:]
    return long if keep else long[:1].lower() + long[1:]


def _own_legend(sources, page, text):
    """The legend of a row's table: the first on its page after the row, else the first of the
    next pages (a table continued), else the last before it on its page."""
    legs, bares = sources.get("legends") or [], sources.get("bare") or []
    p = (page or 1) - 1
    if p >= len(legs):
        return {}
    at = bares[p].find(bare(text)[:50]) if p < len(bares) else -1
    after = [m for o, m in legs[p] if o > at]
    if after:
        return after[0]
    for q in range(p + 1, min(p + 1 + ABBREV_LEGEND_PAGES, len(legs))):
        if legs[q]:
            return legs[q][0][1]
    return legs[p][-1][1] if legs[p] else {}


def _document_longs(sources, key):
    """Every long form the document gives a short form outside the row's legend and the list."""
    out = []
    for legs in sources.get("legends") or []:
        for _, entries in legs:
            got = lookup(key, entries)
            if got:
                out.append(got[1])
    # the key without a plural "s" or a footnote letter, not without its last capital: "HDM"
    # is no "HD" (issue #348)
    for k in (key, key[:-1]) if re.search(r"[a-hs]$", key) else (key,):
        for _, long in (sources.get("text") or {}).get(k, []):
            out.append(long)
        if out:
            break
    return list(dict.fromkeys(out)), collections.Counter(out)


def _known(sources):
    known = set(sources.get("list") or {}) | set(sources.get("text") or {})
    for legs in sources.get("legends") or []:
        for _, entries in legs:
            known.update(entries)
    return known


def _holds_short(long, short):
    """Whether a long form holds its short form as a word of its own ("WDG-2 or -3",
    "non-WDG-related"): it is then no long form of it (issue #334)."""
    return bool(re.search(r"(?<![A-Za-z0-9])%s(?![a-z])" % re.escape(short), long))


def _in_row(text, start, printed):
    """The long form the row itself gives an abbreviation: "long form (SHORT)" or "SHORT (long
    form)"; None. A long form that holds the short form is none."""
    for m in re.finditer(r"\(\s*%s\s*[;,)]" % re.escape(printed), text):
        long = sh_long(printed, text[: m.start()])
        if long and not _holds_short(long, printed):
            return long
    m = re.compile(r"%s\s*\(([^()]{3,90})\)" % re.escape(printed)).match(text, start)
    if m:
        long = sh_long(printed, m.group(1))
        if long and not _holds_short(long, printed):
            return long
    return None


def _written_before(text, start, long):
    """Whether the row already gives `long` right before the abbreviation at `start`, in
    brackets after it or not ("widget gear (WG-2)"): it is not written out again (issue #348)."""
    before = re.sub(r"[^a-z0-9]", "", text[:start].lower())
    return bool(before) and before.endswith(re.sub(r"[^a-z0-9]", "", long.lower()))


def expand(rows, sources, answers=None):
    """(rows, report): each row (a dict with `text`, `page` and `id`) with `expanded`, `abbr` and
    `unexplained` set where it has abbreviations (a row without any is returned as it was). `answers`
    ({row id: record}, `read_answers`) are a model's for what the rules left; a rule source is
    never overridden by one unless its line says `"override": true`. An entry of `abbr` is
    [short, long or None, source or None], with a fourth element, the document's unlike long
    forms, where it is in conflict.

    report: {rows_with, rows_whole, rows_unexplained, uses, by_source, todo, answers: {used,
    stale}}."""
    answers = answers or {}
    known = _known(sources)
    defined = {
        k
        for legs in sources.get("legends") or []
        for _, entries in legs
        for k in entries
        if k in ABBREV_STOP_WORDS
    }
    regimens = sources.get("regimens") or {}
    out = []
    report = {
        "rows_with": 0,
        "rows_whole": 0,
        "rows_unexplained": 0,
        "uses": 0,
        "by_source": collections.Counter(),
        "todo": 0,
        "answers": {"used": 0, "stale": 0},
    }
    for row in rows:
        text = row.get("text") or ""
        # a regimen's code of one capital ("Rd") is a short form too (issue #338)
        coded = {
            t
            for t in ABBREV_TOKEN.findall(text)
            if t not in known and regimen_drugs(t, regimens) is not None
        }
        found = abbreviations_in(text, known | coded if coded else known, defined)
        if not found:
            out.append(row)
            continue
        answer = answers.get(row.get("id"))
        if answer and KINDS["abbr"].why_stale(answer, row):
            report["answers"]["stale"] += 1
            answer = None
        given = (answer or {}).get("abbr") or {}
        said = (answer or {}).get("from") or {}
        override = bool((answer or {}).get("override"))
        own = _own_legend(sources, row.get("page"), text)
        abbr, firsts, done, used = [], [], {}, False
        for start, end, printed, key in found:
            plural = printed.endswith("s") and candidate(printed[:-1], known)
            name = printed[:-1] if plural else printed
            if name in done:
                continue
            long, origin, longs = None, None, []
            if override and printed in given:
                pass
            elif _in_row(text, start, printed):
                long, origin = _in_row(text, start, printed), "row"
            elif lookup(key, own):
                long, origin = lookup(key, own)[1], "legend"
            elif lookup(key, sources.get("list") or {}):
                long, origin = lookup(key, sources["list"])[1], "list"
            else:
                longs, seen = _document_longs(sources, key)
                if longs and all(same_long(longs[0], x) for x in longs[1:]):
                    # one meaning: the form the document gives most often, else the shortest
                    long = min(longs, key=lambda x: (-seen[x], len(x)))
                    origin = "document"
                elif not longs and regimen_drugs(printed, regimens):  # issue #336
                    long, origin = _drugs(regimen_drugs(printed, regimens)), "document"
            regimen = origin is None and regimen_drugs(printed, regimens) == []
            if origin is None and (printed in given or name in given):
                value = given.get(printed, given.get(name))
                used = True
                if value == "=":
                    origin = None if regimen else "name"  # a regimen is written out
                elif isinstance(value, str) and value.strip():
                    long = value.strip()
                    origin = said.get(printed) or ("model" if len(longs) > 1 else "knowledge")
                    if origin not in ("model", "knowledge"):
                        origin = "model"
                else:
                    origin = "answered"
            done[name] = origin
            abbr.append([printed, long, origin if origin != "answered" else None])
            if origin is None and len(longs) > 1:
                abbr[-1].append(longs[:4])  # in conflict: the long forms the model chooses from
            if origin is None and regimen:  # marked for the model: a regimen's drugs
                abbr[-1] += [[]] * (4 - len(abbr[-1])) + ["regimen"]
            if long and origin not in ("row", "name") and not _written_before(text, start, long):
                firsts.append((start, end, printed, long))
        new = dict(row)
        new["abbr"] = abbr
        report["rows_with"] += 1
        report["uses"] += len(abbr)
        if used:
            report["answers"]["used"] += 1
        left = [a[0] for a in abbr if a[2] is None]
        for a in abbr:
            report["by_source"][a[2] or "unexplained"] += 1
        if left:
            new["unexplained"] = left
            report["rows_unexplained"] += 1
            if any(done[n] is None for n in done):
                report["todo"] += 1
        else:
            report["rows_whole"] += 1
        if firsts:
            parts, at = [], 0
            for start, end, printed, long in firsts:
                parts.append(text[at:start])
                parts.append("%s (%s)" % (cased(long, start == 0), printed))
                at = end
            parts.append(text[at:])
            new["expanded"] = " ".join("".join(parts).split())
        out.append(new)
    report["by_source"] = dict(sorted(report["by_source"].items()))
    return out, report


def abbrev_todo(db_path, answers=None, tags=None, limit=None):
    """The rows a model is asked about (`docs/abbreviation-pass.md`): those with an abbreviation
    no rule source explained or that the document explains in unlike ways, and no current
    answer, from the database's `rows` table; the rows of a document together, in the
    database's order: [{row, text_sha, tag, page, section, context, text, ask, seen,
    regimen}]; `regimen`, the abbreviations that are a drug regimen's code, which a model
    writes out drug by drug (an earlier "=" for one is no answer; issue #336)."""
    answers = as_answers(answers, "abbr")
    db = sqlite3.connect(db_path)
    try:
        columns = {r[1] for r in db.execute("pragma table_info(rows)")}
        if "abbr" not in columns:
            return []
        docs = {n: json.loads(j) for n, j in db.execute("select id, json from documents")}
        found = db.execute(
            "select id, doc, page, section, context, text, abbr from rows "
            "where abbr is not null order by doc, rowid"
        ).fetchall()
    finally:
        db.close()
    out = []
    want = {" ".join(t.split()).lower() for t in tags or ()}
    for rid, doc, page, section, context, text, abbr in found:
        tag = docs.get(doc, {}).get("tag")
        if want and " ".join(str(tag or "").split()).lower() not in want:
            continue
        try:
            entries = json.loads(abbr)
        except ValueError:
            continue
        ask = [e[0] for e in entries if e[2] is None]
        seen = {e[0]: e[3] for e in entries if len(e) > 3 and e[3]}
        regimen = [e[0] for e in entries if e[2] is None and e[4:5] == ["regimen"]]
        if not ask:
            continue
        if answers.done({"id": rid, "text": text, "ask": ask, "regimen": regimen}):
            continue
        sha = wording_sha(text)
        item = {"row": rid, "text_sha": sha, "tag": tag, "page": page, "section": section}
        if context:
            item["context"] = context
        item.update(text=text, ask=ask)
        if seen:
            item["seen"] = seen
        if regimen:
            item["regimen"] = regimen
        out.append(item)
        if limit and len(out) >= limit:
            break
    return out


def apply_context(rows, answers=None):
    """(rows, report): each row (a dict with `id`, `text`, `page`, and where the reading gave
    them `heading`, the sub-heading the rule took off, and `context`, the model's) with
    `context` set from the context pass's answer (`read_answers` of CONTEXT_FILE; "" read, no
    sub-heading), else the model's row, else nothing; `heading` taken off. A rule heading the
    context does not have (empty or unlike) puts the row's page in `differ`, to be read on the
    page. Where nothing of the document was read for its context (no model row with one, no
    answer), the rule's heading is the row's context (`rule`: the first row of a group only,
    nothing carried) and `without_pass` is set. A row read in parts (`whole`, from `mark_parts`)
    has the whole statement after that context, or as its context where it has none (`parts`);
    it is no reading of the document's sub-headings.

    report: {rows, by: {pass, ai, rule, parts}, differ: [pages], without_pass}."""
    answers = as_answers(answers, "context")
    current = {}
    for row in rows:
        status, got = answers.for_row(row)
        if status == CURRENT:
            current[row.get("id")] = " ".join(got["context"].split())
    read = bool(current) or any("context" in r for r in rows)
    out, by, differ = [], collections.Counter(), []
    for row in rows:
        new = {k: v for k, v in row.items() if k not in ("heading", "context", "whole")}
        heading = row.get("heading") or ""
        if row.get("id") in current:
            context, origin = current[row["id"]], "pass"
        elif "context" in row:
            context, origin = row["context"] or "", "ai"
        elif not read and heading:
            context, origin = heading, "rule"
        else:
            context, origin = "", None
        unlike = heading and read and (not context or not same_long(heading, context))
        if unlike and row.get("page") not in differ:
            differ.append(row.get("page"))
        # the whole statement of a row read in parts (`mark_parts`, issue #424): after the
        # sub-heading, which it does not take the place of
        whole = row.get("whole") or ""
        if whole and not (context and bare(context) in bare(whole)):
            joint = ": " if context and not re.search(r"[.:;]$", context) else " "
            context, origin = (context + joint + whole).strip(), origin or "parts"
        elif whole:
            context = whole
        if context:
            new["context"] = context
            by[origin] += 1
        out.append(new)
    return out, {
        "rows": sum(by.values()),
        "by": dict(sorted(by.items())),
        "differ": differ,
        "without_pass": not read,
    }


def context_todo(db_path, pdf, pages=None, every=False, halves=False, answers=None):
    """(text, rows) for the context pass (`docs/abbreviation-pass.md`): the pages of an ESC
    guideline (as `read` gives them) on which the rule saw a sub-heading, and the page after
    each, and the pages with a row the model alone read (the rule saw no heading there; issue
    #334) (`pages` given: those; `every`: every table page), then its rows of those pages in
    the library's database: [{row, text_sha, page, start}] (`start`: its first eight words). A
    row with a current answer is left out."""
    plain, whole, left, right = esc_views(pdf, Reading())
    db = sqlite3.connect(db_path)
    try:
        name = os.path.basename(pdf)
        docs = [
            n
            for n, j in db.execute("select id, json from documents")
            if os.path.basename(json.loads(j).get("file") or "") == name
        ]
        columns = {c[1] for c in db.execute("pragma table_info(rows)")}
        found = db.execute(
            "select id, page, text, %s from rows where doc in (%s) order by rowid"
            % (
                "source" if "source" in columns else "null",
                ", ".join(str(int(d)) for d in docs or [-1]),
            )
        ).fetchall()
    finally:
        db.close()
    if pages is None:
        if every:
            pages = esc_pass_pages(whole)
        else:  # the rule reads every view for its rows, whether the halves are printed or not
            seen = {r["page"] for r in esc_rows(plain, whole, left, right) if r.get("heading")}
            seen |= {p + 1 for p in seen} | {p for _, p, _, src in found if src == "ai"}
            pages = sorted(p for p in seen if p <= len(whole))
    if not halves:
        left = right = ()
    answers = as_answers(answers, "context")
    rows = []
    for rid, page, text, _src in found:
        if page not in pages or answers.done({"id": rid, "text": text}):
            continue
        rows.append(
            {
                "row": rid,
                "text_sha": wording_sha(text),
                "page": page,
                "start": " ".join(text.split()[:8]),
            }
        )
    return esc_pass_text(whole, left, right, pages), rows


# ---------------------------------------------------------------- family nice: numbered recommendations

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
# a table's, a box's or a diagram's caption ("Table 1 Widgets for adults", "Box 2 Signs of
# gear wear", "Diagram of rod losses"): what follows is the table's, not the recommendation's
# (issue #348; the passages keep it)
NICE_CAPTION = re.compile(
    r"^(?:Table|Box|Figure|Diagram|Algorithm|Flowchart)\s+(?:\d{1,2}[A-Za-z]?\.?\s+[A-Z(]|of\s)"
    r"(?!.*[.;:]$)"
)
# a list item's opening mark
NICE_ITEM = re.compile(r"^[•\uff0d\u2013\u2212-]\s")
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
# the heading of the recommendations themselves, which leads into nothing either
NICE_RECS_HEADING = re.compile(r"^(?:\d\s+)?Recommendations?$")
# a chapter's heading ("3 Widget services"), for a guideline numbered by chapter (issue #336)
NICE_CHAPTER = re.compile(r"^(\d{1,2})\s+([A-Z][^.:;]{2,80})$")
# a section title's second printed line ("1.4 Using widgets in", then "settings")
NICE_TITLE_GOES_ON = re.compile(r"^[a-z][^.:;]{0,60}$")
# a title's first line that cannot end it ("4 Information for people with WDG,")
NICE_TITLE_OPEN = re.compile(r"(?:[,\u2013-]|\b(?:and|or|to|in|of|for|with|by|from|the|a|an))$")
NICE_TRAILING = 120  # characters of the sub-headings after a recommendation's last sentence
NICE_WAITING = 4  # numbers set one under the other before their texts, at most, read so
NICE_DATED = re.compile(
    r"\[((?:19|20)\d{2}(?:,\s*(?:amended|updated|partially updated)\s+(?:19|20)\d{2}"
    r"(?:\s+and\s+(?:19|20)\d{2})?)?)\]"
)
NICE_DATED_END = re.compile(NICE_DATED.pattern + r"$")


# The strength of a NICE recommendation is the wording of its main clause (issue #334): the
# imperative after a leading clause ("If ..., consider ..."), a subject's modal ("Healthcare
# professionals should consider ...", "X should not be given ... unless ..."), or, for a stem
# that only leads into bullets, the bullets' own.
NICE_VERBS = (
    "offer|give|use|refer|measure|ensure|discuss|advise|assess|explain|take|provide|review|"
    "monitor|carry|continue|inform|seek|encourage|reassess|identify|recogni[sz]e|make|manage|"
    "start|follow|address|develop|record|treat|diagnose|stop|involve|explore|observe|perform|"
    "include|support|establish|tailor|exclude|evaluate|suspect|tell|arrange|put|promote|"
    "undertake|reassure|admit|help|repeat|deliver|focus|intubate|have|balance|add|share|"
    "schedule|operate|adjust|write|warn|prescribe|check|audit|communicate|aim|set|collaborate|"
    "report|pay|administer|return|maintain|screen|agree|begin|conduct|match|determine|work|"
    "train|base|describe|transport|revert|discharge|document|send|avoid|decide|find|apply|"
    "lower|reduce|notify|remove|obtain|ask|investigate|confirm|test|be|do|don't|never|consider|"
    "think|increase|switch|withhold|re-?(?:start|assess|evaluate|check)|act|allow|calculate|"
    "plan|prioriti[sz]e|keep|let|look|note|request|respond|teach|titrate|transfer|insert|"
    "image|watch|wean|weigh|withdraw|try|cover|extend|limit|stratify|invite|interpret|"
    "consult|repeat|escalate|liaise|signpost|ventilate|resuscitate|reverse|correct|optimi[sz]e"
)
NICE_ADVERB = (
    r"(?:(?:only|also|then|always|routinely|first|initially|urgently|immediately|still)\s+)?"
)
NICE_IMPERATIVE = re.compile(r"^%s(?:%s)\b" % (NICE_ADVERB, NICE_VERBS), re.I)
NICE_AGAINST = re.compile(
    r"^(?:%s(?:do not|don't|never|must not|should not)|avoid|stop)\b" % NICE_ADVERB, re.I
)
NICE_CONSIDER = re.compile(
    r"^(?:%s(?:consider|think about)|consideration should(?:\s+\w+)? be given)\b" % NICE_ADVERB,
    re.I,
)
# a subject's modal, first in its clause: against ("should not"), weaker ("should consider",
# "may be considered"; not "should be considered to be"), or neither ("should offer")
NICE_MODAL = re.compile(
    r"\b(?:should|must|may|can|could|need to|needs to)\b\s*"
    r"(?:(?:also|still|only|always|routinely|usually|normally|then|first)\s+)?"
    r"(?:(not\b)|(be\s+considered\b(?!\s+(?:to\s+be|as|an?|the)\b)|consider\b))?",
    re.I,
)
# what opens a leading clause
NICE_LEADS = re.compile(
    r"^(?:if|for|when|whenever|in|at|before|after|during|unless|once|while|where|as|on|from|"
    r"although|though|regardless|following|because|until|throughout|within|with|without|by|"
    r"prior|to|whether|given|having|since|depending|instead|except|taking|bearing|using|based)\b",
    re.I,
)
# where a main clause can start after a leading clause without a comma ("For X consider Y")
NICE_BARE_MAIN = re.compile(
    r"(?<!\bwho)(?<!\bthat)(?<!\bwhich)(?<!\bthey)(?<!\bwe)(?<!\byou)\s"
    r"(?=%s(?:consider|think about)\b)" % NICE_ADVERB,
    re.I,
)
# an adverb that opens the sentence before its verb ("Specifically, discuss ...")
NICE_OPENING_ADVERB = re.compile(r"^[A-Z][a-z]+ly,\s+")
# a recommendation against in the passive ("Widgets are not recommended for ..."), as a
# technology appraisal's is worded: "do not" (issue #334 review)
NICE_NOT_RECOMMENDED = re.compile(
    r"\b(?:is|are)\s+not\s+(?:routinely\s+|usually\s+)?recommended\b", re.I
)
# a recommendation that only points to other guidance ("For widgets, see NICE's guideline on
# gears."): its main clause, after any leading clause, opens so; its strength is "see" (#348)
NICE_POINTER = re.compile(
    r"^(?:see\b(?=[^.;]*\b(?:guidelines?|recommendations?|sections?|guidance|BNF|standards?"
    r"|appraisals?|advice|information)\b)"
    r"|follow (?:the )?(?:recommendations?|guidance|advice|section)"
    r"|refer to (?:the )?(?:NICE|recommendations?|guidance|section))\b",
    re.I,
)
# what a pointer asks besides ("..., but involve widgets", "..., and check gears"): it is a
# recommendation of its own (review of #348)
NICE_POINTER_MORE = re.compile(r",\s+(?:but|and(?:\s+also)?)\s+(?!the\b|in\b|on\b|for\b)[a-z]")
NICE_ENDS_IN_MODAL = re.compile(r"\b(?:should|must|may|can|could)(?:\s+\w+ly)?$", re.I)
NICE_FIRST_SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z])")


def _nice_main_start(sentence):
    """Where the main clause of a sentence that opens with a leading clause starts: after the
    first comma outside brackets followed by an instruction or a subject's modal, or before a
    "consider" or "do not" that follows the clause without one, before any colon or bullet;
    None if neither is there."""
    depth, at = 0, []
    for i, ch in enumerate(sentence):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(depth - 1, 0)
        elif ch == "," and depth == 0:
            at.append(i + 1)
    at += [m.end() for m in NICE_BARE_MAIN.finditer(sentence)]
    head = len(re.split(r"[:•]", sentence, maxsplit=1)[0])
    for start in sorted(a for a in at if a < head):
        rest = sentence[start:].lstrip()
        clause = re.split(r"[,:•]", rest, maxsplit=1)[0]
        if (
            NICE_IMPERATIVE.match(rest)
            or NICE_MODAL.search(clause)
            or NICE_NOT_RECOMMENDED.search(clause)
        ):
            return len(sentence) - len(rest)
    return None


def _nice_bullet_strength(bullet):
    """ "do not", "consider" or "offer" of a bullet that opens with an instruction; None."""
    if NICE_AGAINST.match(bullet):
        return "do not"
    if NICE_CONSIDER.match(bullet):
        return "consider"
    return "offer" if NICE_IMPERATIVE.match(bullet) else None


def _nice_clause_strength(main):
    """ "do not", "consider" or "offer" of a main clause; None when it holds no instruction."""
    if NICE_AGAINST.match(main):
        return "do not"
    if NICE_CONSIDER.match(main):
        return "consider"
    if NICE_IMPERATIVE.match(main):
        return "offer"
    if NICE_NOT_RECOMMENDED.search(main):
        return "do not"
    m = NICE_MODAL.search(main)
    if m:
        return "do not" if m.group(1) else "consider" if m.group(2) else "offer"
    return None


def _nice_pointer(text, first):
    """Whether a recommendation only points to other guidance: one sentence (its date aside),
    no list, whose main clause (the whole, or what follows a top-level comma) opens with
    NICE_POINTER, and that asks nothing more after it ("..., but involve widgets", "..., and
    check gears": NICE_POINTER_MORE; review of #348)."""
    if "•" in text or NICE_DATED.sub("", text).strip() != NICE_DATED.sub("", first).strip():
        return False
    if NICE_POINTER.match(first):
        return not NICE_POINTER_MORE.search(first)
    depth = 0
    for i, ch in enumerate(first):
        depth += ch in "([" and 1 or (-1 if ch in ")]" and depth else 0)
        if ch == "," and depth == 0 and NICE_POINTER.match(first[i + 1 :].lstrip()):
            return not NICE_POINTER_MORE.search(first[i + 1 :])
    return False


def nice_strength(text):
    """NICE's wording of the recommendation's main clause: "do not", "consider" or "offer";
    "see" for one that only points to other guidance (`_nice_pointer`, issue #348).

    The main clause is the first sentence's, after a leading clause ("If ..., consider ...")
    and up to a colon or bullet. A stem that only leads into bullets ("If ...: • consider ...")
    takes the bullets' wording when they share it, else "offer"."""
    text = NICE_OPENING_ADVERB.sub("", text)
    first = NICE_FIRST_SENTENCE.split(text, maxsplit=1)[0]
    if _nice_pointer(text, first):
        return "see"
    main, led = first, bool(NICE_LEADS.match(first))
    if led:
        start = _nice_main_start(first)
        if start is not None:
            main, led = first[start:], False
    lead = re.search(r"[:•]", main)
    stem = (main[: lead.start()] if lead else main).strip()
    stem_only = led or bool(NICE_ENDS_IN_MODAL.search(stem))
    if stem_only and lead:  # the stem leads into bullets: theirs, when they share it
        rest = text[len(first) - len(main) + lead.start() :]
        each = {_nice_bullet_strength(b.strip()) for b in rest.split("•")[1:]} - {None}
        return each.pop() if len(each) == 1 else "offer"
    return (None if stem_only else _nice_clause_strength(stem)) or "offer"


def _leads_on(prev):
    return (
        bool(NICE_LEADS_ON.search(prev))
        and not NICE_ANY_HEADING.match(prev)
        and not NICE_RECS_HEADING.match(prev)
    )


def _section_of(number, section, titles):
    """The section a recommendation stands in: `section` when its number starts the
    recommendation's, else the longest such of the headings read (`titles`, {number: title}),
    else None (issue #336)."""
    if section and number.startswith(section.split(" ", 1)[0] + "."):
        return section
    parts = number.split(".")
    for k in range(len(parts) - 1, 0, -1):
        got = titles.get(".".join(parts[:k]))
        if got:
            return got
    return None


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
    """A short unpunctuated line after the last sentence is the next section's sub-heading;
    so are two or three such lines ("Widgets", then "Gear training"; or a heading printed on
    two lines, the second going on in lower case), at most NICE_TRAILING characters in all
    (issue #348)."""
    for k in range(min(3, len(lines) - 1), 1, -1):
        tail = lines[-k:]
        if (
            TERMINAL.search(lines[-k - 1])
            and not any(TERMINAL.search(x) or NICE_ITEM.match(x) for x in tail)
            and tail[0][:1].isupper()
            and len(" ".join(tail)) <= NICE_TRAILING
            and all(len(x) <= 80 for x in tail)
        ):
            del lines[-k:]
            break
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
    last = None  # a recommendation a date closed, with its lines: a list item may still follow
    waiting = []  # numbers set one under the other before their texts (issue #334)
    titles, title_open = {}, None  # every heading read, {number: title}; one that may go on
    title_lines = 0  # the printed lines of the title that may go on

    def close(keep=False):
        """End the text read: it is the first waiting number's, else the current one's; with
        `keep` (a date ended it), the current number stays open for the text that follows."""
        nonlocal cur, lines, last
        last = None
        if cur is not None:
            row = waiting.pop(0) if waiting and lines else cur
            text = " ".join(" ".join(_drop_trailing_heading(lines)).split())
            if len(text) > 25:
                dated = NICE_DATED.search(text)
                row.update(
                    text=text,
                    strength=nice_strength(text),
                    dated=" ".join(dated.group(1).split()) if dated else None,
                )
                rows.pop(row["number"], None)
                rows[row["number"]] = row
            if keep and row is not cur:  # the later number's text is still to come
                lines = []
                return
            if keep and lines and NICE_ITEM.match(lines[-1]):
                last = (cur, list(lines))  # dated after a list item: the list may go on
        waiting.clear()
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
            # the footer's "Page 12 of" may end the copyright line, its total ("76") a line
            # or two below, after the footer's last line (issue #348)
            total_next = bool(re.search(r"(?:^|\s)Page \d+(?: of)?$", s)) or (
                total_next and (not s or bool(NICE_FOOTER.search(s)))
            )
            if not s or s in skip or NICE_FOOTER.search(s) or ended:
                continue
            if last is not None:
                if cur is None and NICE_ITEM.match(s):  # the list goes on after a date (#348)
                    cur, lines = last[0], last[1]
                last = None
            if NICE_CAPTION.match(s):
                close()  # a caption: what follows is a table's or a box's (issue #348)
                title_open = None
                prev = s
                continue
            if (
                title_open
                and cur is None
                and (
                    NICE_TITLE_GOES_ON.match(s)
                    or (
                        NICE_TITLE_OPEN.search(titles[title_open])
                        and re.match(r"^[^.:;]{2,60}$", s)
                    )
                )
            ):
                titles[title_open] += " " + s  # a title printed on two or three lines (#336)
                if section and section.split(" ", 1)[0] == title_open:
                    section = titles[title_open]
                title_lines += 1
                if title_lines >= 3:
                    title_open = None
                prev = s
                continue
            title_open = None
            if NICE_END.match(s):
                close()
                ended = True
                continue
            m = NICE_NUMBER.match(s)
            if m and _depth(m.group(1)) == depth and not _leads_on(prev):
                if cur is not None and not lines and len(waiting) < NICE_WAITING:
                    # a number with no text yet: the next text is its own; three or more set
                    # one under the other each take theirs in turn (issue #348)
                    waiting.append(cur)
                else:
                    close()
                cur, lines = {"page": n, "number": m.group(1), "section": section}, []
                if m.group(2):
                    lines.append(m.group(2))
            else:
                h = NICE_HEADING.match(s)
                chapter = None
                if cur is None and depth >= 3 and not NICE_RECS_HEADING.match(s):
                    chapter = NICE_CHAPTER.match(s)
                if h and _depth(h.group(1)) < depth and not _leads_on(prev):
                    close()
                    title = "%s %s" % (h.group(1), h.group(2).rstrip(" .0123456789"))
                    titles[h.group(1)], title_open, title_lines = title, h.group(1), 1
                    if _depth(h.group(1)) == depth - 1:
                        section = title
                elif chapter and not _leads_on(prev):  # "3 Widget services" (issue #336)
                    section = "%s %s" % (chapter.group(1), chapter.group(2).rstrip(" .0123456789"))
                    titles[chapter.group(1)], title_open = section, chapter.group(1)
                    title_lines = 1
                elif NICE_STOP.match(s):
                    close()
                elif cur is not None:
                    if waiting and lines and lines[-1].endswith(".") and s[:1].isupper():
                        close(keep=True)  # undated: the first number's sentence has ended
                    lines.append(s)
                    if s.endswith("]") and NICE_DATED_END.search(" ".join(lines[-3:])):
                        close(keep=True)  # the date is a recommendation's last word
            prev = s
    close()
    for row in rows.values():
        row["section"] = _section_of(row["number"], row.get("section"), titles)
    return sorted(rows.values(), key=lambda r: tuple(int(x) for x in r["number"].split(".")))


def nice_reader(path, reading):
    """`nice_rows` of a NICE PDF."""
    return nice_rows(pdf_pages(path, reading=reading))


# ---------------------------------------------------------------- family graded: a statement and its strength marker

# The markers, each at the end of the statement it grades. KDIGO's grade, also used by BSH, ESE
# and EXTRIP: "(1B)", "(2D)", "(Not Graded)"; with the word: "(Grade 1B)", "(GRADE 2C, strong
# agreement)".
GRADED_KDIGO = (
    r"\((?:Grade\s+|GRADE\s+)?(?P<k_strength>[12])(?P<k_certainty>[A-D])\s*(?:,[^()]{0,60})?\)"
)
GRADED_NOT = r"\((?P<not_graded>Not\s+Graded)\)"
# EASL and Baveno: "(LoE 2; weak recommendation; modified; 100% agreement)", a statement without a
# strength "(LoE 3; new; 100% agreement)"; EASL 2018: "(II-2;1)"
GRADED_LOE = r"\(LoE\s*(?P<l_certainty>[1-5](?:\s?[-\u2013]\s?[1-5])?)(?P<l_rest>(?:\s*[;,]\s*[^();]{1,40}){0,4})\)"
GRADED_EASL18 = r"\((?P<e_certainty>I|II-[123]|III)\s*;\s*(?P<e_strength>[12])\)"
# GRADE in words: "(strong recommendation, moderate certainty evidence)", "[weak
# recommendation, low certainty of evidence]", "Strong recommendation, high quality evidence."
# and the other way round, "(moderate quality evidence; weak recommendation)"
_CERTAINTY = r"(?:very\s+low|low|moderate|high)"
# a level printed as a range, "low to very low" (issue #338), "low- or very-low" (issue #360)
_CERTAINTY = r"%s(?:\s+to\s+%s|-\s*or\s+%s)?" % (
    _CERTAINTY,
    _CERTAINTY,
    _CERTAINTY.replace(r"very\s+low", r"very[\s-]+low"),
)
_EVIDENCE = r"(?:[\s-]+(?:certainty|quality|level))?(?:\s+(?:of\s+)?evidence)?"
GRADED_WORDS = (
    r"[(\[]?(?P<g_strength>strong|conditional|weak)\s+recommendation\s*[,;]\s*"
    r"(?P<g_certainty>" + _CERTAINTY + r")" + _EVIDENCE + r"(?:[^()\[\]\n]{0,60}[)\]])?"
)
GRADED_WORDS_REV = (
    r"[(\[]?(?P<r_certainty>" + _CERTAINTY + r")" + _EVIDENCE + r"\s*[,;]\s*"
    r"(?P<r_strength>strong|conditional|weak)\s+recommendation(?:[^()\[\]\n]{0,60}[)\]])?"
)
# ESMO: level and grade, "[I, A]", "[II, B]"; EHA-EMN also "[panel consensus; IV, C]" and
# "[panel consensus, IV, C]" (issue #336)
GRADED_ESMO = r"\[(?:panel\s+consensus\s*[;,]\s*)?(?P<s_certainty>I|II|III|IV|V)\s*,\s*(?P<s_strength>[A-E])\]"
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
    # ESGE: "1 ESGE recommends", "MR10 a ESGE suggests", "b ESGE recommends" (issue #330)
    r"|(?:MR)?(?P<enum>\d{1,3})(?:\s?(?P<esub>[a-h]))?(?=\s+ESGE\b)|[a-h](?=\s+ESGE\b)"
    # "3.8.", "24.", "c.", and "29b." or "32:" (ACCP; issue #336)
    r"|(?:(?P<num>\d{1,3}(?:\.\d{1,3})+[a-z]?)\s*[:.]?|(?P<one>\d{1,3}[a-h]?|[a-h])[.)]"
    r"|(?P<colon>\d{1,3}):)"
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
GRADED_STATUS = r"(?:Carryover|Revised|Revisited|New)\.?"
GRADED_STATUS_LINE = re.compile(r"^%s$" % GRADED_STATUS)
GRADED_STATUS_END = re.compile(r"(?<=\S)\s+%s$" % GRADED_STATUS)
GRADED_NUMBERED = re.compile(r"^\d{1,3}\.\s")  # the first line of a numbered statement
# a statement's number with its first letter set large (a drop capital, "38. F"), and the rest of
# its first word on the next line behind a bullet the reading put there ("• or adults ...")
GRADED_DROP_CAP = re.compile(r"^\d{1,3}\.\s+[A-Z]$")
GRADED_DROP_REST = re.compile(r"^[•-]\s+([a-z].*)$")
# a line that ends on a word the sentence goes on from: a blank after it is a column break
GRADED_GOES_ON = re.compile(
    r"\b(?:with|in|of|for|to|and|or|the|a|an|by|from|that|than|as|on|at)$", re.I
)
# a word that names the statement before its text, after its number ("22. Recommendation: ...")
GRADED_LEAD = re.compile(r"^(?:Recommendations?|Statements?)\s*:\s*")
# the full stop the marker before left, at the start of the next statement (issue #330)
GRADED_STRAY = re.compile(r"^[.:]\s+")  # and the colon a list's stem left (issue #338)
# a heading that names the edition a statement is of ("2013 statement", beside "2020 statement")
GRADED_YEAR_HEAD = re.compile(r"^((?:19|20)\d\d) (?:statements?|recommendations?)$", re.M | re.I)
# the label of a box that holds a statement, letter-spaced or not ("RECO MMENDATION", "2020
# statement"), on a line of its own
GRADED_BOX_HEAD = re.compile(
    r"^(?:R ?E ?C ?O ?M ?M ?E ?N ?D ?A ?T ?I ?O ?N ?S?(?:[ \t]+\d{1,3}[a-z]?)?"
    r"|(?:19|20)\d\d statements?)[ \t]*$",
    re.M,
)
GRADED_BOX_PREFIX = re.compile(
    r"^(?:[^.:;]{0,60}? )?R ?E ?C ?O ?M ?M ?E ?N ?D ?A ?T ?I ?O ?N ?S? (?=[A-Z])"
)
GRADED_HEADING_LONGEST = 45
GRADED_SAYS = re.compile(
    r"\b(?:recommends?|suggests?|should|must|we|ESGE|EGSE)\b", re.I
)  # characters: a heading read before an unlabelled statement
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
        # "strong consensus" is the panel's agreement, which a statement graded by LoE alone
        # prints too (issue #334): the strength is a strength word not before it
        found = re.search(
            r"\b(strong|weak|conditional|open)\b(?!\s+(?:consensus|agreement))",
            g["l_rest"] or "",
            re.I,
        )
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
    """The document as one string with its page furniture left out, and where each page starts.
    A line that closes a bracket it does not open is no furniture, however often it stands: the
    end of a marker printed on most pages ("agreement)."), whose loss runs the marker into the
    next statement (issue #338)."""
    skip = {
        line
        for line in furniture(lines, alternate=True)
        if line.count(")") + line.count("]") <= line.count("(") + line.count("[")
    }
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
        for i in range(len(kept) - 1):  # "38. F", then "• or adults ...": a drop capital (#336)
            if (
                kept[i] is not None
                and GRADED_DROP_CAP.match(kept[i])
                and GRADED_DROP_REST.match(kept[i + 1])
            ):
                kept[i] += GRADED_DROP_REST.match(kept[i + 1]).group(1)
                kept[i + 1] = None
        kept = [s for s in kept if s is not None]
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
            # not at the start of the segment when that is inside a line: the rest of the line
            # after a marker the parser cut short ("low", then "- or ...") is not a bullet
            if m.start() or lo == 0 or text[lo - 1] == "\n":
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
            if label.group("enum"):
                num = label.group("enum") + (label.group("esub") or "")
            return lo + label.end(), num or label.group("one") or label.group("colon"), None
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
        if kind == "bullet":
            return _graded_bullets_before(text, lo, bullet, after)
        return after, None, None
    start, number, _ = _graded_start(text, lo, colon + 1)
    return after, number, " ".join(text[start : colon + 1].split())


def _graded_bullets_before(text, lo, bullet, after):
    """A list whose bullets go on one sentence without a colon, the marker after the last
    ("... namely those who", "• are widgets,", "• do not have gears and", "• do not have rods
    [I, A]"; issue #336): the start of the last item, no number, and as the lead the sentence
    before the list with the items before the last; (after, None, None) when it is not one."""
    lines = text[lo:bullet].split("\n")[:-1]
    items = []
    while lines:
        s = lines[-1].strip()
        label = GRADED_LABEL.match(s)
        if not s:
            lines.pop()
        elif label and label.group("bullet") and s[label.end() :].strip()[:1].islower():
            items.insert(0, s[label.end() :].strip())
            lines.pop()
        else:
            break
    if not items or not lines:
        return after, None, None
    last = lines[-1].strip()
    if TERMINAL.search(last) or GRADED_LABEL.match(last) or len(last.split()) < 3:
        return after, None, None
    end = lo + len("\n".join(lines))
    if GRADED_MARK.search(text[end:bullet]):  # items graded each on their own
        return after, None, None
    start, _, _ = _graded_start(text, lo, end)
    start = _graded_cut(text, start, end, False)  # past the headings before the list
    return after, None, " ".join((text[start:end] + " " + " ".join(items)).split())


# a list item's next line that goes on with it: a small letter, or a sign's bar or a sign the
# line before was cut at ("... levels >", then "−200 units", the Journal of Hepatology's "≥")
GRADED_ITEM_GOES_ON = re.compile(r"\s*(?:[a-z]|[\u2212\u2264\u2265<>=\u00b1])")


def _graded_list_span(text, at):
    """The list a statement's marker leads into ("... for the following (1A):" and its bullets),
    as text to add to the row, and where it ends in `text`; ("", at) when the marker is not
    followed by a colon. A list whose bullets stand on lines of their own, each item after a
    blank line, is read to the first line after a blank that is not its bullet (issue #323)."""
    colon = re.match(r"[ \t]*:[ \t]*\n", text[at:])
    if not colon:
        return "", at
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
        elif line.strip() and len(out) > 1 and not label and GRADED_ITEM_GOES_ON.match(line):
            out[-1] += " " + line.strip()  # an item that runs over a line
        elif not line.strip() and (waiting or _bullet_alone_next(lines, i, alone)):
            pass  # a blank line inside a list whose bullets stand on lines of their own
        else:
            break
        i += 1
    out = [x for x in out if x]
    if len(out) < 2:
        return "", at
    return " ".join(" ".join(out).split()), at + colon.end() + len("\n".join(lines[:i]))


def _bullet_alone_next(lines, i, bullet):
    """Whether the next line after the blank lines from lines[i] is `bullet` alone."""
    if bullet is None:
        return False
    for line in lines[i:]:
        if line.strip():
            return line.strip() == bullet
    return False


def _past_headings(text, start, end):
    """(start, headings): `start` moved past the headings at the start of text[start:end], short
    lines without a sentence's end ("Direct widgets", "MAIN RECO MMENDAT IONS") before a line
    that starts with a capital, and those headings (issue #330)."""
    heads = []
    for box in GRADED_BOX_HEAD.finditer(text, start, end):  # a box's label: the statement follows
        heads.append(" ".join(box.group(0).split()))
        start = box.end()
    while True:
        while start < end and text[start].isspace():
            start += 1
        nl = text.find("\n", start, end)
        if nl < 0:
            return start, heads
        line, rest = text[start:nl].strip(), text[nl + 1 : end].lstrip()
        if (
            line
            and len(line) <= GRADED_HEADING_LONGEST
            and len(line.split()) <= 6
            and not GRADED_SAYS.search(line)
            and not re.search(r"[.:;,?!)\]]$|,", line)
            and not GRADED_GOES_ON.search(line)
            and rest[:1].isupper()
        ):
            heads.append(line)
            start = nl + 1
            continue
        return start, heads


def _graded_box(text, lo, start, hi):
    """Where a statement set in a box starts (ESGE, `headings`): the line of the box's label
    ("RECOMMENDATION 17", "RECO MMENDATION", "2020 statement") that stands right before the
    statement's paragraph, when the statement was read from a later sentence of it (issue #338):
    a box holds one statement, whose sentences share its grade; else `start`."""
    box = None
    for found in GRADED_BOX_HEAD.finditer(text, lo, start):
        box = found
    if box is None or "\n\n" in text[box.end() : hi].strip("\n"):
        return start
    first = box.end() + len(text[box.end() : hi]) - len(text[box.end() : hi].lstrip())
    label = GRADED_LABEL.search(text, first, hi)  # "a ESGE ...": read from its label
    if first >= start or (label and label.start() < start):
        return start
    return _line_at(text, box.start())[0]


def _graded_from_line(text, prev_end, start, hi):
    """Where a statement of statements set one after another starts (a summary table: each on
    the line after the marker before, which ends its line): the line after that marker, when the
    statement was read from a later sentence and each sentence before ends inside a line, not
    at its end, which may end a statement of its own without a grade (issue #338); else
    `start`."""
    after = re.match(r"[ \t]*\.?\*?[ \t]*\n", text[prev_end:hi])
    if not after:
        return start
    first = prev_end + after.end()
    if first >= start or "\n\n" in text[first:hi] or not text[first : first + 1].isupper():
        return start
    label = GRADED_LABEL.search(text, first, hi)
    if (label and label.start() < start) or any(
        len(line) < GRADED_WIDE_LINE for line in text[first:hi].split("\n")[:-1]
    ):
        return start
    for end in GRADED_SENTENCE.finditer(text, first, start + 1):
        if "\n" in end.group(0):
            return start
    return first


# a sentence that refers back to the one before it ("This applies also to ...", "It may be ...")
GRADED_BACK = re.compile(r"^(?:This|These|They|Such|It(?!(?:\s+\w+){1,3}?\s+(?:that|to)\b))\b")
# what a marker can leave after it before the next statement: the end of its own words ("...
# level of evidence against."), its references ("[29, 30].")
GRADED_ITEM_END = re.compile(r"[.;](?:\d{1,3}(?:[,\u2013-]\d{1,3})*)?[ \t]*\n(?=[A-Z][a-z])")
GRADED_MARK_TAIL = re.compile(r"^(?:[a-z][^.\n]{0,60}|\[[\d,\s\u2013-]+\])?\.?$")
# a row that starts inside a sentence: a small-lettered word (not "i.v.", "e-widgets", "mTOR")
GRADED_OWN_NUMBER = re.compile(r"(\d{1,3})[ \t]+(?=[A-Z][a-z])")  # ESGE's "4 If ..."
GRADED_MID = re.compile(r"^[a-z]{2,}(?![\w.-])")
GRADED_WIDE_LINE = 90  # characters: a line of a table across the page, not of a column
# the words after a statement's last marker that end its sentence, on the marker's line
GRADED_TAIL = re.compile(r"[ \t]*([a-z][^.\n()\[\]]{0,100}\.)(?=[ \t]*\n)")
# a statement's first word that the reading set apart, on a line of its own behind a bullet
GRADED_STRAY_WORD = re.compile(r"^[\u2022\uf000-\uf0ff]\s+([A-Z][a-z]+)$")
GRADED_STRAY_LINES = 8  # lines after a marker looked at for it
GRADED_SHORT_LINE = 0.6  # a line shorter than this share of the widest near it ends its paragraph
GRADED_CAPITAL_WORD = re.compile(r"[A-Z](?:[a-z]|\s[a-z])")  # "In", "A widget"


# what joins an exception or an alternative to the clause before it, where a list's label
# follows (issue #424): ", except", ", unless", "; or" (a colon after it perhaps, and a blank
# line where the list is set apart), then the item's label: "1.", "2)", "(a)", "(ii)"
GRADED_JOINS = re.compile(
    r"\s*[,;]?\s*(?:except|unless|or)\b(?:\s+(?:for|in|if|when|where))?[ \t]*:?\s*"
)
GRADED_ITEM_LABEL = re.compile(r"(?:\(?\d{1,2}[.)]|\(?[a-h][.)]|\(?[ivx]{1,4}\))(?=\s)")


def _graded_joined_item(between):
    """Where `between` (from a marker to the next one) is a word that makes what follows an
    exception or an alternative of the statement before ("except", "unless", "or"), then a
    list's label (GRADED_ITEM_LABEL) and that item's words, with no other label: where the
    item starts (past its label), so that it extends the statement as a second marker does
    (issue #424); else 0."""
    m = GRADED_JOINS.match(between)
    label = m and GRADED_ITEM_LABEL.match(between, m.end())
    if not label:
        return 0
    if any(x.start() != m.end() for x in GRADED_LABEL.finditer(between)):
        return 0
    return label.end()


def _goes_on_across(between):
    """Whether each blank line in `between` (from a marker to the clause that goes on from it)
    is a column or page break inside the sentence: the line before goes on ("... in"), or
    the text after starts with a small letter (issue #336)."""
    for b in re.finditer(r"\n[ \t]*\n\s*", between):
        before = between[: b.start()].rstrip().rsplit("\n", 1)[-1]
        if not (GRADED_GOES_ON.search(before) or between[b.end() :][:1].islower()):
            return False
    return True


def _graded_mend(text, start, hi, after):
    """(start, word) for a statement read from text[start:hi] that starts inside a sentence
    (GRADED_MID; issue #336): past a heading line set in small letters ("widget gears", then
    "If ..."), else past the end of the sentence it starts in ("with widgets. If ..."), else
    `start` with the statement's first word, when the reading set it apart behind a bullet on
    a line of its own in the lines after the marker (`after`) ("• Observation"); else as it was."""
    body = text[start:hi]
    first = re.sub(r"^\.?\s+", "", body)  # the full stop the marker before left (GRADED_STRAY)
    if not GRADED_MID.match(first):
        return start, ""
    at = start + len(body) - len(first)
    nl = text.find("\n", at, hi)
    if nl > 0:
        line, rest = text[at:nl].strip(), text[nl + 1 : hi].lstrip()
        if (
            len(line.split()) <= 6
            and not re.search(r"[.:;,?!)\]]$", line)
            and not GRADED_GOES_ON.search(line)
            and rest[:1].isupper()
        ):
            return nl + 1, ""
    end = GRADED_SENTENCE.search(text, at, hi)
    if end and end.end() < hi - 1:
        return end.end(), ""
    for line in text[after:].split("\n", GRADED_STRAY_LINES + 1)[:GRADED_STRAY_LINES]:
        stray = GRADED_STRAY_WORD.match(line.strip())
        if stray:
            return start, stray.group(1)
    return start, ""


def _line_at(text, pos):
    """(start, end) of the line of text that holds `pos`."""
    return text.rfind("\n", 0, pos) + 1, (text.find("\n", pos) + 1 or len(text) + 1) - 1


def _graded_cut(text, start, hi, listed):
    """Where an unnumbered statement starts when what was read before it is not its own (a
    summary table's; issue #336), else `start`: past a line that ends its paragraph short of the
    column's width (most lines' width)
    and without a sentence's end ("• Prevention of widgets", then "Patients with ..."); past
    the end of a footnote ("*Although ..."), the first line after it that starts a sentence
    when the line before does not go on; and, when the statement starts at an item of the
    list the statement before leads into (`listed`), past the list's last item."""
    a, _ = _line_at(text, start)
    lines, pos = [], a
    for line in text[a:hi].split("\n"):
        lines.append((pos, line))
        pos += len(line) + 1
    if len(lines) < 2:
        return start
    # the column's width: what most of the statement's lines but its last are as wide as
    near = sorted(len(x.strip()) for _, x in lines[:-1] if x.strip())
    width = near[len(near) // 2] if near else 0
    # the lines before the statement's first (text[:a] ends with that line's newline)
    back, footnote = text[max(0, a - 1500) : a].rstrip("\n").split("\n"), False
    for line in reversed(back + [lines[0][1]]):
        if line.startswith("*"):
            footnote = True
            break
        if TERMINAL.search(line.strip()) or not line.strip():
            break
    cut, whole = start, None
    for (_, prev), (at, line) in zip(lines, lines[1:]):
        p, s = prev.strip(), line.strip()
        if not p or not GRADED_CAPITAL_WORD.match(s) or GRADED_LABEL.match(s):
            continue
        open_end = not re.search(r"[,;:(\u2013-]$", p) and not GRADED_GOES_ON.search(p)
        if open_end and not TERMINAL.search(p) and len(p) < GRADED_SHORT_LINE * width:
            cut = at
        elif open_end and not TERMINAL.search(p) and footnote:
            cut, footnote = at, False
        elif listed and TERMINAL.search(p):
            cut, listed = at, False
            whole = cut  # the line after a list starts the statement
    if cut == start or len(text[cut:hi].strip()) < 25:
        return start
    if cut == whole:
        return cut
    # from there, as an unlabelled statement: its last sentence
    body = text[cut:hi].rstrip()
    ends = [x.end() for x in GRADED_SENTENCE.finditer(body) if x.start() < len(body) - 1]
    return cut + (ends[-1] if ends else 0)


def graded_rows(pages, bar_signs=False, headings=False, repeats=None):
    """Statements that carry a strength marker, from a guideline's pages' text (pdftotext without
    -layout, one string per page): rows {page, number, text, strength, certainty, grade}.

    A statement ends at its marker (GRADED_MARK) and starts at its label, number or bullet at the
    start of a line, or else at the start of its sentence (after a blank line or the previous
    marker); a second marker straight after the first's clause ("... (2C) or in septic shock
    (2C)"; across a column break too) extends the same row. A statement that says what a grade
    means is left out, and one that comes again (a summary before the body) keeps its first
    place. A statement read where a sign's bar came apart from its sign (`graded_scrambled`) is
    left out: its words may be out of order. Only with `bar_signs`, for a file whose font sets
    such a sign (`bar_signs`, DOCUMENTS): elsewhere a line can start with a negative figure ("−2.5").

    Issue #336: a separately graded sentence straight after a statement's marker is a part of
    that statement: it keeps the statement's number, and has the statement before its marker as
    `heading` (the row's context; its text is its own); so has a statement that refers back
    ("This ...", GRADED_BACK) the sentence before it. A statement read from inside a sentence
    is mended (`_graded_mend`), and one of a summary table read with what stands before it is
    cut where it starts (`_graded_cut`)."""
    text, starts = _graded_text(pages)
    scrambled = graded_scrambled(text) if bar_signs else []
    newest = max(map(int, GRADED_YEAR_HEAD.findall(text)), default=0) if headings else 0
    # prev: the row the last marker closed, None when it was left out, False before the first
    rows, seen, prev_end, prev = [], {}, 0, False
    # the statement the last marker closed, kept or not ({number, head}: the statement its
    # parts belong to); whether statements are set as bullets
    last, bulleted = None, False
    # the list the last kept statement's marker leads into: (its end, the statement, strength)
    stem = None
    for m in GRADED_MARK.finditer(text):
        if stem is not None and stem[0] is not None and m.start() >= stem[0]:
            stem = None
        lo = max(prev_end, m.start() - GRADED_WINDOW)
        # a list the statement before leads into, when statements are not set as bullets
        listed = prev_end > 0 and bool(re.match(r"[ \t]*:", text[prev_end:])) and not bulleted
        between = text[prev_end : m.start()]
        grade = graded_grade(m)
        # an exception or an alternative labelled as a list's item ("... (1B), except\n1) In
        # ... (2C), or\n2) ..."): its label is no statement's start (issue #424)
        joined = _graded_joined_item(between)
        if (
            prev is not False
            and lo == prev_end
            and len(between) < 400
            and _goes_on_across(between[joined:])
            and (joined or not GRADED_LABEL.search(between))
            and re.match(r"\s*(?:[a-z,;]|or\b|and\b)", between)
            and not GRADED_SENTENCE.search(between[joined:])
        ):
            tail = m.group(0).endswith((")", "]")) and GRADED_TAIL.match(text, m.end())
            if prev:  # not when that row was left out (a statement that came again)
                prev["text"] = " ".join((prev["text"] + " " + text[prev_end : m.end()]).split())
                prev["grade"] += "; " + grade["grade"]
                if tail:  # the sentence's verb after its items' markers (issue #338)
                    prev["text"] += " " + tail.group(1)
            prev_end = tail.end() if tail else m.end()
            continue
        start, number, lead = _graded_start(text, lo, m.start(), m.start() - GRADED_WINDOW)
        # an item of a list that ends, then a statement of its own on the next line ("• widgets.",
        # then "In addition, ..."): the statement starts there (issue #336)
        ended = GRADED_ITEM_END.search(text, start, m.start())
        if lead is not None and ended:
            start, number, lead = ended.end(), None, None
        boxed = False
        if lead is None and number is None:  # read from its last sentence
            if headings:
                boxed = _graded_box(text, lo, start, m.start())
                start, boxed = boxed, boxed != start
            elif prev is not False:
                start = _graded_from_line(text, prev_end, start, m.start())
        if headings and lead is None and (number is None or "." in number):
            start, heads = _past_headings(text, start, m.start())
            if heads:
                number = None  # a section's number before its heading, not the statement's
            if any(y < newest for h in heads for y in map(int, GRADED_YEAR_HEAD.findall(h))):
                prev_end, prev, last = m.end(), None, None  # a statement of an earlier edition
                continue
        word = ""
        if lead is None and number is None and not boxed:
            start = _graded_cut(text, start, m.start(), listed)
        if lead is None:
            start, word = _graded_mend(text, start, m.start(), m.end())
            if word:  # the full stop the marker before left goes before the word
                start += re.match(r"\s*(?:\.\s+)?", text[start:]).end()
        if headings and lead is None and number is None and not word:
            # a statement's number before a sentence of its own, not "ESGE ..." ("4 If no
            # widgets ..."), at the start of its line (issue #348)
            own = GRADED_OWN_NUMBER.match(text, start)
            if own and not text[_line_at(text, start)[0] : start].strip():
                number, start = own.group(1), own.end()
        back = bool(GRADED_BACK.match(text[start : m.start()]))
        part = (
            last is not None
            and lead is None
            and number is None
            and not word
            and "\n\n" not in text[prev_end:start]
            and GRADED_MARK_TAIL.match(text[prev_end:start].strip())
            # a number or a list's numeral the labels do not read ("3.4. a)", "ii."), after the
            # full stop the marker before may leave
            and not re.match(r"\.?\s*(?:\d|[ivx]{1,4}\.\s)", text[start:])
            and not re.fullmatch(
                r"\d{1,3}(?:\.\d{1,3})*\.?|[ivx]{1,4}\.",
                text[_line_at(text, start)[0] : start].strip(),
            )
            and (back or last["number"] is not None)
        )
        context = None
        if part:  # a part of the statement before (issue #336)
            number, context = last["number"], last["head"]
        elif lead is None and number is None and back:  # the sentence it refers back to
            before = text[lo:start].rsplit("\n\n", 1)[-1]
            ends = [x.end() for x in GRADED_SENTENCE.finditer(before) if x.end() < len(before)]
            said = " ".join(before[ends[-1] if ends else 0 :].split())
            if (
                len(said.split()) >= 3
                and re.search(r"[.!?][\d,\u2013-]*$", said)
                and not GRADED_MARK.search(said)
            ):
                context = said
        prev_end = m.end()
        prev, was = None, last
        last = None
        statement = GRADED_LEAD.sub(
            "", " ".join(((lead or "") + " " + word + " " + text[start : m.start()]).split())
        )
        statement = GRADED_STRAY.sub("", statement)
        if headings:  # a heading and a box's label before a list's lead-in
            statement = GRADED_BOX_PREFIX.sub("", statement)
        # an item with its own marker of the list a statement's marker leads into: of the list
        # read (`_graded_list_span`), or, where it was not, each item that goes on the statement
        # in small letters (issue #338)
        item = stem is not None and context is None and lead is None
        if item and stem[0] is None and not statement[:1].islower():
            item, stem = False, None
        if item:
            context = stem[1]
        if (
            len(statement) < 25
            or GRADED_DESCRIBES.search(statement)
            or GRADED_QUOTES.search(statement)
            or any(a < m.end() and start < b for a, b in scrambled)
        ):
            continue
        last = {"number": number, "head": was["head"] if part else statement}
        page = bisect.bisect_right(starts, start)
        # a statement that came again is left out, unless with another grade on the same page (a
        # table's rows, the page printing both grades; issue #336): on another page it is a copy,
        # or the same words of another statement whose first sentence was not read, which with
        # two grades would mislead; a part that refers back is told apart by the statement it
        # belongs to
        listed_after, list_end = _graded_list_span(text, m.end())  # a copy with it is no repeat
        said = (context if part and back else "") + statement + listed_after
        key = re.sub(r"[^a-z0-9]+", "", said.lower())
        marked = (grade["strength"], grade["certainty"])
        if any(g == marked or p != page for p, g in seen.get(key, ())):
            if repeats is not None and seen[key][0][0] < page:  # for graded_summary_copies
                repeats.append((page, seen[key][0][0]))
            continue
        seen.setdefault(key, []).append((page, marked))
        whole = " ".join(((lead or "") + " " + word + " " + text[start : m.end()]).split())
        whole = GRADED_STRAY.sub("", GRADED_LEAD.sub("", whole))
        if headings:
            whole = GRADED_BOX_PREFIX.sub("", whole)
        whole += listed_after
        prev = dict(page=page, number=number, text=whole, **grade)
        first = text[_line_at(text, start)[0] : start].strip()
        bulleted = bool(first) and bool(GRADED_LABEL.match(first)) and lead is None
        if context:
            prev["heading"] = context
        if item and prev["strength"] is None:
            prev["strength"] = stem[2]
        if listed_after or re.match(r"[ \t]*:", text[m.end() :]):
            stem = (list_end if listed_after else None, statement, grade["strength"])
        elif not item:
            stem = None
        rows.append(prev)
    return rows


# Files whose two columns pdftotext reads line by line across both (Thieme's ESGE layout;
# DOCUMENTS' `columns`): read by column, each page split where the fewest words cross (#330)
# the head of a table's column that gives a guideline's statements of one year ("ESGE Guideline
# 2015"): where a page's two columns have such heads, the older year's column is left out
COLUMN_YEAR = re.compile(r"^[A-Z]{2,8} Guidelines? ((?:19|20)\d\d)\b", re.M)


COLUMN_FOOT = 45  # points at the foot of a page left out of a column: the running footer
COLUMN_GAP = 6  # points between a line and the next, at most, for one paragraph
COLUMN_CROSSING = 3  # words above the footer that may cross the split; a page with more is whole
_BOX = r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)"'
_BBOX_BLOCK = re.compile(r"<block " + _BOX + r">(.*?)</block>", re.S)
_BBOX_LINE = re.compile(r"<line " + _BOX + r">(.*?)</line>", re.S)
_BBOX_WORD = re.compile(r"<word " + _BOX + r">(.*?)</word>", re.S)


def bbox_pages(xml):
    """The pages of `pdftotext -bbox-layout` output: {width, height, lines: [(x0, y0, x1, y1,
    block, text)], words: [(x0, y0, x1)]}, `block` the line's block's number on the page."""
    pages = []
    for chunk in xml.split("<page ")[1:]:
        m = re.match(r'width="([\d.]+)" height="([\d.]+)"', chunk)
        page = {
            "width": float(m.group(1)) if m else 595.0,
            "height": float(m.group(2)) if m else 842.0,
            "lines": [],
            "words": [],
        }
        for n, block in enumerate(_BBOX_BLOCK.finditer(chunk)):
            for line in _BBOX_LINE.finditer(block.group(5)):
                words = _BBOX_WORD.findall(line.group(5))
                page["words"] += [(float(w[0]), float(w[1]), float(w[2])) for w in words]
                text = " ".join(_unescape(w[4]) for w in words)
                page["lines"].append(tuple(float(x) for x in line.groups()[:4]) + (n, text))
        pages.append(page)
    return pages


def column_split(page):
    """The x, within a tenth of the page's width of its middle, that the fewest words above the
    footer cross (the nearest the middle among equals); None where more than COLUMN_CROSSING
    words cross it (a table or a figure across the page: the page is read whole)."""
    width, height = page["width"], page["height"]
    words = [(a, b) for a, y, b in page["words"] if y < height - COLUMN_FOOT]
    mid = width / 2
    crossing = {
        x: sum(1 for a, b in words if a < x < b)
        for x in range(int(mid - width / 10), int(mid + width / 10) + 1)
    }
    best = min(crossing, key=lambda x: (crossing[x], abs(x - mid)))
    return best if crossing[best] <= COLUMN_CROSSING else None


def column_text(page, split):
    """(left, right): the text of each column of a page, as pdftotext gives it without -layout:
    each block's lines in their order down the column, a blank line between blocks (but not
    where a block goes on with no gap from a line that ends no sentence: a statement's label
    set apart), a word broken at a line's end by a hyphen joined; the footer left out. A line
    across the split goes with the side its middle is on."""
    sides = ([], [])
    for x0, y0, x1, y1, block, text in page["lines"]:
        if y0 >= page["height"] - COLUMN_FOOT:
            continue
        sides[(x0 + x1) / 2 >= split].append((block, y0, x0, y1, text))
    out = []
    for lines in sides:
        first = {}
        for block, y0, x0, _, _ in lines:
            first[block] = min(first.get(block, (y0, x0)), (y0, x0))
        lines.sort(key=lambda t: (first[t[0]], t[1], t[2]))
        text, last, bottom = "", None, 0.0
        for block, y0, _, y1, line in lines:
            if last is not None and (
                block == last or (y0 - bottom < COLUMN_GAP and not TERMINAL.search(text))
            ):
                if re.search(r"[A-Za-z]-$", text) and line[:1].islower():
                    text = text[:-1]  # pdftotext's way with a hyphen at a line's end
                else:
                    text += "\n"
            elif last is not None:
                text += "\n\n"
            text += line
            last, bottom = block, y1
        out.append(text + "\n")
    return tuple(out)


def newer_column(left, right):
    """The text of a page read by column: left then right, but only the newer column where both
    have a head naming a year (COLUMN_YEAR), as a table of a guideline's old and new statements."""
    a, b = COLUMN_YEAR.search(left), COLUMN_YEAR.search(right)
    if a and b and a.group(1) != b.group(1):
        return right if b.group(1) > a.group(1) else left
    return left + "\n\n" + right


def column_pages(path, reading=None):
    """The pages of a PDF read by column (`bbox_pages`, `column_split`, `column_text`,
    `newer_column`), with their signs put right as `pdf_pages` puts them; a page with no split
    read whole, and every page when pdftotext cannot give the words' places."""
    reading = _reading(reading)
    whole = pdf_pages(path, reading=reading)
    try:
        done = reading.run(
            ["pdftotext", "-bbox-layout", "-enc", "UTF-8", "-q", path, "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError:
        return whole
    pages = bbox_pages(done.stdout.decode("utf-8", "replace")) if not done.returncode else []
    if len(pages) != len(whole):
        return whole
    out = []
    for n, page in enumerate(pages):
        split = column_split(page)
        out.append(whole[n] if split is None else newer_column(*column_text(page, split)))
    if reading.real:
        out = font_signs(out, *font_runs(path, reading))
    return control_signs(out, os.path.basename(path))


# a journal supplement's running footer ("Widget Journal 2031; 9 (Suppl 3): S93–S96"), which
# pdftotext can set inside the line it crosses, even inside a word (issue #334)
_SUPPLEMENT = (
    r"[A-Z][A-Za-z ]{0,40}Journal[A-Za-z ]{0,40} (?:19|20)\d\d; \d+ \(Suppl \d+\): S\d+[–-]S\d+"
)
SUPPLEMENT_FOOTER = re.compile(
    r"(?<=[a-z])%s\s*\n\s*(?=[a-z])|^%s[ \t]*$\n?" % (_SUPPLEMENT, _SUPPLEMENT), re.M
)


def supplement_footer(page):
    """A page's text without a journal supplement's running footer; a word it split joined."""
    return SUPPLEMENT_FOOTER.sub("", page)


# Files whose statement boxes have a column of their own at the right for what became of each
# statement since the last edition ("New", "Carryover with new remark", "Revisit", and longer
# notes), which pdftotext reads into the statement line by line, even into a word broken at a
# line's end (SSC 2026, DOCUMENTS' `status`; issue #348): those lines are found by their places
# and taken out
STATUS_WORD = re.compile(
    r"^(?:New|Carryover|Carried over|Revis(?:it|ited|ed)|Updated|Upgraded|Downgraded|Unchanged)\b"
)
STATUS_GAP = 6  # points at least between a statement's line and the status beside it
STATUS_INDENT = (2, 14)  # points a status's next line may stand left, right of its first
STATUS_NEXT = 16  # points at most from a status's line to its next


def status_lines(page):
    """The lines of a page (`bbox_pages`) that are a statement box's status column, in reading
    order (column by column, down each): a line opening with a STATUS_WORD that stands beside
    another line of its column (on its height, that line ending STATUS_GAP left of it), and the
    lines under it that go on with it (STATUS_INDENT, STATUS_NEXT)."""
    mid = page["width"] / 2
    lines = sorted(page["lines"], key=lambda t: (t[0] >= mid, t[1], t[0]))
    found, taken = [], set()
    for i, (x0, y0, _, _, _, text) in enumerate(lines):
        if i in taken or not STATUS_WORD.match(text):
            continue
        side = x0 >= mid
        if not any(
            (a >= mid) == side and abs(b - y0) < 2 and c < x0 - STATUS_GAP and a < x0
            for a, b, c, _, _, _ in lines
        ):
            continue
        run, last = [i], y0
        for j in range(i + 1, len(lines)):
            a, b, _, _, _, t = lines[j]
            if (a >= mid) != side or b - last > STATUS_NEXT:
                break
            if x0 - STATUS_INDENT[0] <= a <= x0 + STATUS_INDENT[1] and b > last:
                run.append(j)
                last = b
        taken.update(run)
        found += [lines[j][5] for j in run]
    return found


def without_status(text, lines):
    """A page's text without the status lines (`status_lines`), each taken out where pdftotext
    put it after the one before: a line of its own, the end of a statement's line, or glued to
    the half of a word that a line's end broke and pdftotext joined (the word joined again)."""
    pos = 0
    for s in lines:
        s = re.escape(s)
        best = None
        for p in (
            r"(?m)^[ \t]*%s[ \t]*\n" % s,
            r"(?m)[ \t]+%s[ \t]*$" % s,
            r"(?<=[A-Za-z])%s\n(?=[a-z])" % s,
        ):
            m = re.compile(p).search(text, pos)
            if m and (best is None or m.start() < best.start()):
                best = m
        if best is not None:
            text, pos = text[: best.start()] + text[best.end() :], best.start()
    return text


def status_pages(path, pages, reading=None):
    """`pages` (pdftotext's reading of a PDF) without their statement boxes' status lines
    (`without_status`); as they are when pdftotext cannot give the lines' places."""
    try:
        done = _reading(reading).run(
            ["pdftotext", "-bbox-layout", "-enc", "UTF-8", "-q", path, "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError:
        return pages
    boxes = bbox_pages(done.stdout.decode("utf-8", "replace")) if not done.returncode else []
    if len(boxes) != len(pages):
        return pages
    return [without_status(page, status_lines(box)) for page, box in zip(pages, boxes)]


GRADED_COPIES_LEAST = 4  # a summary at the end gives at least so many partial copies


def _bare_words(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def graded_summary_copies(rows, repeats=()):
    """`rows` without the partial copies a summary of the statements at the end of a guideline
    gives (issue #334): rows whose whole wording stands inside a longer row of an earlier
    page, when there are at least GRADED_COPIES_LEAST of them, all after every page of the
    rows that hold them, and those rows stand on at least three pages (the body). A summary
    at the start, or statements of one page, are left as they are. The summary's statements
    that came again whole (`repeats`, (page, page of the first) of those `graded_rows` left
    out) count towards the least and their first pages towards the body's, those on its pages
    from before them (issue #338)."""
    bare = [_bare_words(r["text"]) for r in rows]
    copies = {}
    for i, r in enumerate(rows):
        for j, o in enumerate(rows):
            if (  # word for word: whole words only
                o["page"] < r["page"]
                and len(bare[j]) > len(bare[i]) + 10
                and " %s " % bare[i] in " %s " % bare[j]
            ):
                copies[i] = j
                break
    if not copies:
        return rows
    first = min(rows[i]["page"] for i in copies)
    marked = {rows[i]["page"] for i in copies} | {p for p, was in repeats if was < first}
    last = first
    while last + 1 in marked:  # the summary's pages: a run from its first copy on
        last += 1
    again = []
    if all(rows[i]["page"] <= last for i in copies):
        again = [was for page, was in repeats if first <= page <= last and was < first]
    if len(copies) + len(again) < GRADED_COPIES_LEAST:
        return rows
    holders = {rows[j]["page"] for j in copies.values()} | set(again)
    if len(holders) < 3 or first <= max(holders):
        return rows
    return [r for i, r in enumerate(rows) if i not in copies]


# A summary table at the start that gives the body's numbered statements again, each with its
# grade, in wording of its own: read with the body, the body's copies came again and were left
# out, so the rows held the summary's wording, and the two readings of the file disagreed. The
# summary's pages (DOCUMENTS' `summary_pages`) are left unread; the body holds each of their
# statements (owner's decision on #344, checked page by page).


def without_summary(pages, name):
    """`pages` with the summary's pages of the file `name` (its `summary_pages`) left blank
    (their numbers kept)."""
    told = settings(name).get("summary_pages")
    if told:
        first, last = told
        pages = ["" if first <= n <= last else page for n, page in enumerate(pages, 1)]
    return pages


def graded_reader(path, reading):
    """`graded_rows` of a PDF (by column where its settings say `columns`, its status column
    taken out where they say `status`), without a closing summary's partial copies
    (`graded_summary_copies`) or an opening summary's pages (`summary_pages`), nor an
    abbreviation list read into a statement (`without_legends`)."""
    name = os.path.basename(path)
    told = settings(name)
    bar_signs = bool(told.get("bar_signs"))
    columns = bool(told.get("columns"))
    pages = column_pages(path, reading) if columns else pdf_pages(path, reading=reading)
    if told.get("status"):
        pages = status_pages(path, pages, reading)
    pages = without_summary([supplement_footer(page) for page in pages], name)
    repeats = []
    rows = graded_rows(pages, bar_signs, headings=columns, repeats=repeats)
    rows = graded_summary_copies(rows, repeats)
    return without_legends(rows)


# A figure's or a table's abbreviation list ("WDG, widget gear; GT, gear tension; ...") and the
# caption before it, read into a statement (issue #348): four entries or more, each "short,
# long" (or "short = long") up to a semicolon, the last up to a full stop or the next entry's end
LEGEND_ENTRY = r"[A-Za-z0-9(\[][\w()\[\]./+\u2013-]{0,16}(?:,| =) [^;.]{2,90}"
LEGEND = re.compile(
    r"(?:(?:Figure|Table|Box)\s+\d+[A-Za-z]?\.\s.{0,400}?)?(?<![\w-])"
    r"(?:%s; ){3,}%s(?:\.|;|(?=\s))" % (LEGEND_ENTRY, LEGEND_ENTRY)
)


def without_legends(rows):
    """Rows with an abbreviation list read into them taken out of their text (LEGEND, with the
    figure's caption before it); a row that is nothing else is left as it was, for the second
    reading to settle. A row with none is left as it was."""
    for r in rows:
        m = LEGEND.search(r["text"])
        if not m:
            continue
        text = " ".join((r["text"][: m.start()] + " " + r["text"][m.end() :]).split())
        if len(re.findall(r"[A-Za-z]{3,}", GRADED_MARK.sub(" ", text))) >= 6:
            r["text"] = text
    return rows


# ---------------------------------------------------------------- family esc: class and level tables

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
        self.heading = None  # a heading over the rows that follow (read by sentence)

    def _may_end(self, buf):
        """Read by sentence, a row may end without a full stop, but not on a word that leads on."""
        return self.split and bool(buf) and not ESC_LEADS_ON.search(buf[-1][1])

    def page(self, text):
        """[(section, text, lines, class, level, heading)] of one page of the stream: `heading`
        the sub-heading the rule read before the row and took off ("" when none)."""
        out, buf, cells = [], [], []  # buf: [(indent, line)]
        ended = False
        celled = False  # a class and level cell read since the buffer's last line

        def close(emit=True):
            nonlocal ended
            if emit and buf and len(set(cells)) == 1 and not self.summary:
                lines, dropped = _esc_drop_heading([s for _, s in buf])
                heading = _esc_join(dropped) if dropped else (self.heading or "")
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
                    out.append((self.section, rec, lines, cells[0][0], cells[0][1], heading))
                    self.heading = None
            buf[:], cells[:] = [], []
            ended = False

        for raw in text.splitlines():
            line = ESC_DOTS.sub(lambda m: " " * len(m.group(0)), ESC_FURNITURE.sub("", raw))
            line = line.rstrip()
            only = ESC_CELL_ONLY.match(line)
            if only:
                if buf:
                    cells.append(only.groups())
                    celled = True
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
                # an abbreviation opens a sentence too where the row's cell came after a
                # recommendation's verb ("... may be considered", its cell, then "WDG may be
                # ..."), not where the cell stands beside the middle of a row (issue #348)
                and (
                    re.match(r"[A-Z][a-z]", s)
                    or (
                        celled
                        and re.match(r"[A-Z]", s)
                        and REC_VERB.search(" ".join(t for _, t in buf))
                    )
                )
                and not ESC_LEADS_ON.search(buf[-1][1])
            ):
                if cells:
                    close()
                else:  # a heading over the rows that follow
                    self.heading = _esc_join([t for _, t in buf])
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
                self.caption, self.heading = None, None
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
            celled = False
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
    """(lines, dropped): the lines before the text that head a group of recommendations
    ("Suspected PE without haemodynamic instability"), each shorter than a wrapped line, or
    followed by a capitalised word and holding no verb of a recommendation, taken off (issue
    #324 keeps them as the row's `heading`)."""
    lines, dropped = list(lines), []
    while len(lines) > 1:
        width = max(len(x) for x in lines)
        first, nxt = lines[0], lines[1]
        if re.search(r"[-,;:(]$", first) or not nxt[:1].isupper():
            break
        if len(first) < 0.6 * width or (
            re.match(r"[A-Z][a-z]", nxt) and not REC_VERB.search(first)
        ):
            dropped.append(lines.pop(0))
        else:
            break
    return lines, dropped


def _esc_read(plain, whole, left, right, split):
    clean = [ESC_FURNITURE.sub("", p) for p in plain]
    clean = [(_norm(p), _words(p)) for p in clean]
    found, seen = [], set()
    whole_reader, column_reader = _EscReader(True, split), _EscReader(False, split)
    for n in range(len(whole)):
        views = [(column_reader, v[n]) for v in (left, right) if n < len(v)]
        views += [(whole_reader, whole[n])]
        for reader, text in views:
            for section, rec, lines, cls, level, heading in reader.page(text):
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
                if heading:  # internal: compared with the model's context, never written
                    found[-1]["heading"] = heading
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


def pdf_halves(path, reading=None):
    """The crops (x, w) of the left and right half of a PDF's first page, in the points
    `pdftotext -x -W` takes: from the left of the media box, split at the middle of the crop
    box (a page whose crop box sits inside a larger media box, ESC CVD prevention 2021, has its
    columns off the media box's middle). A4 when `pdfinfo` cannot say."""
    x0, x1, c0, c1 = 0.0, 595.0, 0.0, 595.0
    try:
        done = _reading(reading).run(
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


def esc_views(path, reading=None):
    """(plain, whole, left, right) of an ESC PDF: the four readings `esc_rows` takes."""
    reading = _reading(reading)
    left, right = pdf_halves(path, reading)
    return (
        pdf_pages(path, reading=reading),
        pdf_pages(path, layout=True, reading=reading),
        pdf_pages(path, layout=True, crop=left, reading=reading),
        pdf_pages(path, layout=True, crop=right, reading=reading),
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


# where a table row ends and the next one's text was read on into it: a sentence's end, its
# reference numbers, then a capital (issue #334)
ESC_RUN_ON = re.compile(r"(?<=[a-z)\]%][.)\]])\d{1,4}(?:[,–-]\d{1,4})*\s+(?=[A-Z])")


# reference numbers set right after a unit's square or a closing bracket, no space between
# ("22 mm/m2,226,228 or", "m2)],235–241 or"): not part of the figure (issue #334)
ESC_UNIT_REFS = re.compile(r"(?:(?<=m2)|(?<=\]))(?:,\d{2,4}(?:[,–-]\d{1,4})*)(?=[\s.;]|$)")


def _opening(text, n=6):
    return re.findall(r"[a-z]{3,}", text.lower())[:n]


def esc_run_on(rows):
    """Rows with the next table row read on into them cut where it starts (ESC_RUN_ON): only
    where that next row is a row of its own on the same page or the next, so nothing is lost.
    Where instead the row before is a row of its own (the model's, after `merge`) and the rest
    reads as a whole sentence, the rest is this row's text (issue #336)."""

    def own(r, words):
        return len(words) == 6 and any(
            o is not r and abs(o["page"] - r["page"]) <= 1 and _opening(o["text"]) == words
            for o in rows
        )

    for r in rows:
        for m in ESC_RUN_ON.finditer(r["text"]):
            if own(r, _opening(r["text"][m.end() :])):
                r["text"] = r["text"][: m.start()].rstrip()
                break
            rest = r["text"][m.end() :]
            if own(r, _opening(r["text"][: m.start()])) and ESC_ENDS.search(rest):
                r["text"] = rest
                break
    return rows


def esc_whole(rows):
    """ESC rows fit to keep: the abbreviations read on after a table's last row cut off
    (ESC_LEGEND), a row that starts inside a sentence left out (issue #321), the next row read
    on into one cut off (`esc_run_on`) and reference numbers set on a unit taken out
    (ESC_UNIT_REFS; issue #334)."""
    out = []
    for r in rows:
        text = ESC_UNIT_REFS.sub("", ESC_LEGEND.sub("", r["text"]))
        if starts_mid_sentence(text):
            continue
        out.append(dict(r, text=text))
    return esc_run_on(out)


# ---------------------------------------------------------------- family esc: raised marks (issue #348)
#
# A footnote's letter ("mmHg" with a raised "c") or reference numbers ("considered" with a raised
# "504,505") are printed smaller and raised after a word; pdftotext sets them on the word
# ("mmHgc"). `pdftohtml -xml` gives each such run apart, with its place and height: a run of
# RAISED_MARK smaller than the run before it on its line (by RAISED_HEIGHT) and with its foot
# above that run's is a mark, and is taken out of a row where the text around it (RAISED_CONTEXT
# characters before, without whitespace) stands in the row and nowhere on the page but at marks.
# An exponent is left: a single digit after "10" or after a unit's "m" ("m2").
RAISED_MARK = re.compile(
    r"^(?:[a-z]{1,2}|[a-z](?:,[a-z])+|[\d,\u2013-]{1,24}|[*\u2020\u2021\u00a7]+)$"
)
RAISED_HEIGHT = 0.8
RAISED_CONTEXT = (14, 10, 7)
RAISED_EXPONENT = re.compile(r"(?:10|[^A-Za-z]m|^m|cm|mm|km|dL|mL)$")
_XML_RUN = re.compile(
    r'<text top="(-?\d+)" left="(-?\d+)" width="(\d+)" height="(\d+)" font="\d+">(.*?)</text>',
    re.S,
)


def raised_marks_of(xml):
    """Per page of `pdftohtml -xml` output, (flat, marks): the page's text without whitespace,
    and the (start, end) of each raised mark in it (RAISED_MARK)."""
    out = []
    for chunk in re.split(r"<page ", xml)[1:]:
        flat, marks, ref, open_at = "", [], None, None
        for top, left, width, height, body in _XML_RUN.findall(chunk):
            text = "".join(_unescape(re.sub(r"<[^>]+>", "", body)).split())
            if not text:  # a glyph without text ("375", a dash not mapped, "377"): one mark goes on
                continue
            top, left, width, height = int(top), int(left), int(width), int(height)
            raised = (
                ref is not None
                and text
                and RAISED_MARK.match(text)
                and height <= RAISED_HEIGHT * ref[3]
                and top + height <= ref[0] + RAISED_HEIGHT * ref[3]
                and top >= ref[0] - ref[3]
                and -2 <= left - (ref[1] + ref[2]) <= 40
            )
            if raised and not (
                open_at is None and re.fullmatch(r"\d", text) and RAISED_EXPONENT.search(flat[-3:])
            ):
                if open_at is None:
                    open_at = len(flat)
                flat += text
                ref = (ref[0], ref[1], left + width - ref[1], ref[3])  # the mark goes on
                continue
            if open_at is not None:
                marks.append((open_at, len(flat)))
                open_at = None
            flat += text
            if text:
                ref = (top, left, width, height)
        if open_at is not None:
            marks.append((open_at, len(flat)))
        out.append((flat, [(a, b) for a, b in marks if flat[a:b].strip(",\u2013-")]))
    return out


def raised_keys(page):
    """[(text, before, length)] of a page's raised marks (`raised_marks_of`): the mark with the
    text before it (RAISED_CONTEXT, the longest that stands on the page only at marks), and where
    the mark starts in it and how long it is."""
    flat, marks = page
    at_marks = {a for a, _ in marks}
    keys = []
    for a, b in marks:
        for k in RAISED_CONTEXT:
            if a < k:
                continue
            text = flat[a - k : b]
            if all(p + k in at_marks for p in _find_all(flat, text)):
                keys.append((text, k, b - a))
                break
    return keys


def raised_marks(path, reading=None):
    """`raised_marks_of` a PDF (pdftohtml), kept in `reading`; [] when pdftohtml is not there or
    fails."""
    reading = _reading(reading)
    key = _font_key(path)
    if key not in reading.raised:
        got = []
        try:
            done = reading.run(
                ["pdftohtml", "-xml", "-i", "-q", "-stdout", "-enc", "UTF-8", path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            if not done.returncode:
                got = raised_marks_of(done.stdout.decode("utf-8", "replace"))
        except OSError:
            pass
        reading.raised.clear()
        reading.raised[key] = got
    return reading.raised[key]


def _mark_alone(text, where, span):
    """Whether a mark found in a row's text (`span`, in its text without whitespace, `where`
    the places) stands as a mark there: set on the word before it, not on a word of its own,
    and not followed by more of its kind (a letter, a figure) that would make it part of a word
    or a number ("treatment according": an "a" is no mark there)."""
    first, last = where[span[0]], where[span[-1]]
    if first == 0 or text[first - 1].isspace() and text[first].isalpha():
        return False
    after = text[last + 1 : last + 2]
    return not (after.isalpha() if text[last].isalpha() else after.isdigit())


def drop_marks(rows, pages):
    """(rows, changed) with the raised marks of their page and the next (`pages`, as
    `raised_marks_of` gives them, from page 1) taken out of their text where `raised_keys` finds
    them; the spaces around a mark taken out made one. A row with none is left as it was.
    Reference numbers between a sentence's end and the next row read on (ESC_RUN_ON) are left:
    `esc_run_on` cuts the row there after the model's rows are merged (review of #348)."""
    keys = [raised_keys(p) for p in pages]
    changed = 0
    for r in rows:
        page = r.get("page") or 0
        mine = [k for p in (page, page + 1) if 0 < p <= len(keys) for k in keys[p - 1]]
        if not mine:
            continue
        text = r["text"]
        flat, where = _flat(text)
        cut = set()
        run_on = {i for m in ESC_RUN_ON.finditer(text) for i in range(m.start(), m.end())}
        for key, before, length in sorted(mine, key=lambda k: -len(k[0])):
            for p in _find_all(flat, key):
                span = range(p + before, p + before + length)
                if any(where[i] in run_on for i in span):
                    continue
                if not cut.intersection(span) and _mark_alone(text, where, span):
                    cut.update(span)
        if not cut:
            continue
        drop = {where[i] for i in cut}
        new, gap = "", False  # gap: a mark was taken out just before
        for i, ch in enumerate(text):
            if i in drop:
                gap = True
                continue
            if gap and ch == " " and (not new or new[-1] == " " or text[i + 1 : i + 2] in ",.;:)"):
                continue  # the space left beside the mark
            new, gap = new + ch, False
        if new != text:
            r["text"], changed = new, changed + 1
    return rows, changed


def esc_reader(path, reading):
    """`esc_rows` of an ESC PDF, read whole and by column, kept as `esc_whole` keeps them."""
    return esc_whole(esc_rows(*esc_views(path, reading)))


def esc_marks(rows, path, reading):
    """ESC's rows once tidied, their raised footnote letters and reference numbers taken out
    (`drop_marks`, issue #348)."""
    if rows:
        drop_marks(rows, raised_marks(path, reading))
    return rows


# ---------------------------------------------------------------- family bts: marked statements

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
BTS_TABLE = re.compile(r"^Table \d+\s+[A-Z]")  # a table's caption
BTS_LONGEST = 1500  # characters: a marked line with no grade by then was not a recommendation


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

    table, blanks = False, 0  # inside a table set within a recommendation's text, blank lines
    for n, page in enumerate(pages, 1):
        for raw in page.splitlines():
            s = raw.strip()
            indent = len(raw) - len(raw.lstrip())
            for k, v in LIGATURES.items():
                s = s.replace(k, v)
            blanks = 0 if s else blanks + 1
            if table:  # to the first two blank lines in a row: its caption, rows and legend
                table = blanks < 2
                continue
            if not s:
                if gpp_done():
                    close()
                continue
            if cur is not None and cur["kind"] == "rec" and cur["lines"] and BTS_TABLE.match(s):
                table = True  # a table set inside the recommendation's sentence (issue #338)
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
                cur.update(indent=indent, hangs=False, hang=0)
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
                if (
                    cur["kind"] == "gpp"
                    and cur["hangs"]
                    and cur["indent"] < indent < cur["hang"]
                    and gpp_done()
                ):
                    close()  # less indented than its hanging lines: the text after (#338)
                    continue
                if indent > cur["indent"]:
                    cur["hang"] = cur["hang"] if cur["hangs"] else indent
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


BTS_GAP = re.compile(r"(?<=\S)\s{3,}(?=\S)")


def column_cuts(lines, share=0.4):
    """Where a page set in columns (pdftotext -layout) divides: the positions that fall in a gap
    (three spaces or more between text) of a `share` of the lines with a gap or more; in each run
    of them, the position in the most gaps (the leftmost of equals). A table over the page's
    width, or a mark's space before its text, is in too few lines' gaps to divide it."""
    gaps = [[m.span() for m in BTS_GAP.finditer(line)] for line in lines]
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
        if sum(1 for line in band if BTS_GAP.search(line)) >= BAND // 4:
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


# a figure's caption, with the legend of its abbreviations, read into a statement where it
# crosses a column or page ("... when there has Figure 4 Widget algorithm. WA, widget arm. been
# no ..."), with the journal's page number before it ("ii3"); issue #334
BTS_CAPTION = re.compile(
    r"\s(?:[ivx]{1,3}\d{1,3}\s)?Figure \d{1,2} [A-Z][^.]{0,150}\."
    r"(?:\s[A-Za-z][\w-]{0,12}, [^;.]{1,80}(?:; [A-Za-z][\w-]{0,12}, [^;.]{1,80})*\.)?"
    r"(?=\s[a-z])"
)


def bts_captions(rows):
    """`rows` with a figure's caption read into their wording taken out (BTS_CAPTION)."""
    for r in rows:
        r["text"] = BTS_CAPTION.sub("", r["text"])
    return rows


def bts_reader(path, reading):
    """`bts_rows` of a BTS PDF, read by column (`layout_columns`), figure captions taken out."""
    pages = pdf_pages(path, layout=True, reading=reading)
    rows = bts_rows([layout_columns(page, side=n == 0) for n, page in enumerate(pages)])
    return bts_captions(rows)


# ---------------------------------------------------------------- ESC: the AI pass (issue #268)

# A model reads the pages of an ESC guideline that hold its recommendation tables
# (`esc_pass_pages`, printed by the `read` command) under the brief `docs/esc-ai-pass.md`, and
# returns one JSON object per recommendation, as AI_FIELDS. `merge` then sets its rows beside the
# rule's: where both read a recommendation with the same class and level, the rule's wording is
# kept (it stands whole on the page) with source "rule+ai", an agreed reading; a recommendation only
# the model read is kept with source "ai", unconfirmed; where the two read a different class or
# level, the rule's row is kept as it was (source "rule", unconfirmed) and the disagreement is
# listed for the owner to settle, never guessed. The model's rows are guideline text: they are
# kept in the library folder (AI_FOLDER), never in this repository.
ESC_CLASSES = ("I", "IIa", "IIb", "III")
ESC_LEVELS = ("A", "B", "C", "B1", "B2")
AI_FIELDS = ("page", "section", "context", "text", "class", "level", "unsure", "note")
# where the model's rows for a library file are kept: `_rows/<file's name without .pdf>.ai.jsonl`
# in the library folder (a folder whose name starts with "_" is not read as documents)
AI_FOLDER = lf.AI_FOLDER
AI_SUFFIX = lf.AI_SUFFIX
# how alike a rule row's words and a model row's must be for the two to be one recommendation
# (Dice's coefficient of their sets of words), and how far apart their pages may be
AI_MATCH = 0.7
AI_PAGES = 1
# a run of spaces cut to four in the pages printed for the pass: three or more between text.
# This is BTS's rule, not the one first written here. The ESC section defined GAP = " {5,}"
# (five or more, leading indentation too), but BTS's later GAP, three or more between text,
# replaced it when the module loaded, so every ESC model reading was made from text tidied
# this way. Kept on purpose (issue #372; owner, 2026-12-12): the readings made so far
# passed the quality gates with it, and " {5,}" would only save a few tokens a page while
# giving new readings slightly different text from the earlier ones. Change it only together
# with a fresh check of the ESC pass.
PASS_GAP = re.compile(r"(?<=\S)\s{3,}(?=\S)")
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
            PASS_GAP.sub("    ", ESC_DOTS.sub("", ESC_FURNITURE.sub("", line)).rstrip())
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
    is {page, section, text, class, level, strength, unsure} (strength is the class), and
    `context` where the line has it (issue #324: the table's sub-heading, "" for none); one that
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
            if "context" in x:  # a pass from before issue #324 has none ("": read, none)
                rows[-1]["context"] = " ".join(str(x.get("context") or "").split())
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


def ai_heading(rule_text, ai_text):
    """The table's sub-heading the rule read before the model's wording of a row and that
    `ai_wording` cuts off ("heading"), or None."""
    return _ai_why(rule_text, ai_text)[1]


def ai_wording(rule_text, ai_text):
    """Why the model's wording is a row's in place of the rule's, or None: "start" where the
    rule's is the end of the model's (the rule cut the row's start off); "end" where it is the
    start of the model's, which goes on (the rule cut the row's end, at a page or a list's first
    item); "heading" where the model's is the end of the rule's and what the rule has before it
    is a sub-heading of the table (no verb of a recommendation, no sentence's end) read into the
    row (issues #321, #323)."""
    return _ai_why(rule_text, ai_text)[0]


def _ai_why(rule_text, ai_text):
    """(why, heading) for `ai_wording` and `ai_heading`."""
    mine, theirs = _norm(rule_text), _norm(ai_text)
    if len(theirs) > len(mine) and theirs.endswith(mine):
        return "start", None
    words, its = _tokens(rule_text), _tokens(ai_text)
    i, j = _aligned(words, its)
    if i == len(words) and len(words) >= 6 and j < len(its):
        return "end", None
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
            return "heading", " ".join(heading.split())
    return None, None


ESC_TABLE_NUMBER = re.compile(r"\bTable\s+(\d+[A-Z]?)\b")
ESC_BARE_CAPTION = re.compile(r"^(?:Recommendation\s+)?Table\s+\w+\.?$")


def better_section(rule, model):
    """The section of a row both read (issue #348): the model's where the rule's is another
    table's (another table number; or, without numbers, words unlike by more than half), as
    when the rule missed a table's caption and kept the one before; else the rule's. A model's
    bare "Table 22A" or one word is not taken."""
    rule, model = rule or "", " ".join(str(model or "").split())
    if len(model.split()) < 2 or ESC_BARE_CAPTION.match(model):
        return rule or None
    if not rule:
        return model
    mine, theirs = ESC_TABLE_NUMBER.search(rule), ESC_TABLE_NUMBER.search(model)
    if mine and theirs:
        return model if mine.group(1) != theirs.group(1) else rule
    return model if _alike(rule, model) < 0.5 else rule


def context_cut(text, context):
    """`text` without the table's sub-heading (`context`) read into its start ("Widget care
    Widgets are recommended ..."): where its words open the row, two or more of them, and what
    follows them starts as a sentence does and holds four words or more; else `text`."""
    if not context:
        return text
    head, words = _tokens(context), list(re.finditer(r"[A-Za-z0-9]+", text))
    if len(head) < 2 or len(words) < len(head) + 4:
        return text
    if [w.group().lower() for w in words[: len(head)]] != head:
        return text
    rest = text[words[len(head) - 1].end() :].lstrip(" :\u2013-")
    if not rest or re.match(r"[a-z(]", rest):
        return text
    return rest


def merge(rule, ai, plain=None, rule_only=True, agreed=None):
    """(rows, report) of one guideline's rule rows and the model's rows (`ai_rows`).

    A model row and a rule row are one recommendation when their pages are at most AI_PAGES
    apart and their words alike by AI_MATCH or more, each paired once, the most alike first.
    Rows, in page order: a pair that agrees on class and level is the rule's row with source
    "rule+ai" (an agreed reading, unconfirmed: ADR 0030); a pair that does not is the rule's
    row as it was (source "rule", confirmed 0) and is listed under `disagree`; a rule row the
    model did not read is "rule", and a model row the rule did not read is "ai", both
    unconfirmed. `plain` (the pages read without -layout, as `esc` reads them) lets the report
    say how many of the model-only rows stand whole on their page (`ai_whole`): their wording
    is then the page's.

    Where the rule's wording of an agreeing pair is the end of the model's (the rule cut the
    row's start off), its start (the rule cut its end), or the model's with a table's
    sub-heading before it (`ai_wording`), the model's is kept (the report's `ai_wording` counts
    them); such a pair with one class and level is one recommendation however unlike their
    words are. `rule_only` False leaves
    out the rule rows the model did not read: where a model read every table, they were found
    to be the rule's misreadings (issues #269, #321); the report counts them all the same.

    `agreed`, a list, is given each agreed row with the model's row it was read alike with. The
    figures of the two are compared only when both wordings are as the library has them (signs
    put right, a row read on into another cut): `with_ai` does it with `dispute_figures`.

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
            if "context" in a:  # the table's sub-heading as the model read it (issue #324)
                row["context"] = a["context"]
            row["section"] = better_section(r.get("section"), a.get("section"))
            if (a["class"], a["level"]) == (r.get("class"), r.get("level")):
                row.update(source="rule+ai")  # an agreed reading, not confirmed (#370)
                why, heading = _ai_why(r["text"], a["text"])
                if why:
                    row["text"] = a["text"]
                    wording += 1
                if heading:
                    row["heading"] = heading
            else:
                disagree.append(
                    {
                        "page": r["page"],
                        "text": r["text"],
                        "rule": [r.get("class"), r.get("level")],
                        "ai": [a["class"], a["level"]],
                    }
                )
        cut = context_cut(row["text"], row.get("context"))
        if cut != row["text"]:  # the sub-heading read into the row's start (issue #348)
            row["heading"], row["text"] = row.get("heading") or row["context"], cut
        if agreed is not None and row["source"] == "rule+ai":
            its = context_cut(a["text"], row.get("context"))
            agreed.append((row, dict(a, text=its)))
        out.append((r["page"], 0, j, row))
    for i, a in enumerate(ai):
        if i in of_ai:
            continue
        row = {k: a[k] for k in ("page", "section", "text", "class", "level", "strength")}
        row.update(source="ai", confirmed=0)
        if "context" in a:
            row["context"] = a["context"]
            row["text"] = context_cut(row["text"], a["context"])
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


def with_ai(rows, path, family=None, reading=None):
    """(rows, report) of a document's rule rows and the model's rows in the file `path` (a
    missing file: the rows as they are, report None), without the rule rows the model did not
    read (`merge`, `rule_only` False). Problems with the file's lines are in the
    report (`problems`, how many)."""
    got = model_answer(path)
    if got is None:
        return rows, None
    if got.generic:  # issue #282: an answer in the publisher's own grades, not ESC's
        return with_generic(rows, got.text, path, family, reading)
    ai, problems = got.rows, got.problems
    # an answer that gives no row (empty, or not ESC's lines) has read nothing: the rule's rows
    # stand rather than being left out as unread
    agreed = []
    merged, report = merge(rows, ai, rule_only=not ai, agreed=agreed)
    report["problems"] = len(problems)
    # the model's rows too; the file is named after the PDF. A rule row with the next one read
    # on is cut where that row starts, now that the model may have read it (issue #334)
    merged = tidy(esc_run_on(merged), path, reading)
    tidy([model for _, model in agreed], path, reading)
    dispute_figures(agreed, report)
    return merged, report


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
        if d.get("kinds"):  # one class and level, other figures (`dispute_figures`)
            said = (d["page"], ", ".join(d["kinds"]), d["rule"][0], d["rule"][1], d["text"][:70])
            out.append("  disagree p. %d: %s (%s %s): %s" % said)
            continue
        out.append(
            "  disagree p. %d: rule %s %s, model %s %s: %s"
            % (d["page"], d["rule"][0], d["rule"][1], d["ai"][0], d["ai"][1], d["text"][:70])
        )
    for p in problems:
        out.append("  problem: %s" % p)
    return "\n".join(out)


# ---------------------------------------------------------------- a guideline no rule reads
#
# Issue #282 (the brief is `docs/guideline-ai-pass.md`): where no family's parser reads a
# document, a model reads its recommendations under the generic brief and its answer, kept as
# the ESC answers are (AI_FOLDER), gives the document's rows: source "ai", unconfirmed. Its
# lines name the strength and the certainty in the publisher's own words as printed
# (GENERIC_FIELDS) and have no `class`, which is how they are told from an ESC answer. A
# document a rule does read keeps the rule's rows: such an answer is held, not merged (two
# readings in unlike grades are not compared here).
GENERIC_FIELDS = (
    "page",
    "number",
    "section",
    "context",
    "text",
    "strength",
    "certainty",
    "grade",
    "unsure",
    "note",
)
# what marks a page as one that holds recommendations: a panel's verb, a heading of a block of
# statements, a strength or a certainty in words, a grade's letters, a column's name
GENERIC_MARK = re.compile(
    r"\b[Ww]e (?:strongly |conditionally )?(?:recommend|suggest)\b"
    r"|(?m:^\s*(?:Recommendations?|Statements?|Good practice (?:statement|point)s?"
    r"|Expert consensus statements?|Key (?:points|recommendations))\b)"
    r"|(?i:\b(?:strong|weak|conditional)\s+recommendation\b)"
    r"|(?i:\b(?:quality|certainty|level|strength|grade) of (?:the )?(?:evidence|recommendation)s?\b)"
    r"|(?i:\b(?:very low|low|moderate|high)[- ](?:quality|certainty)\b)"
    r"|\b(?:Grade|GRADE):? ?[A-D1-2][A-D1-2]?\b|\((?:[12][A-D]|[A-D]-?I{1,3}|[A-D][12])\)"
    r"|\bEvidence (?:level )?[A-D]\b|\b(?:LoE|LOE|GoR|SoR|QoE|LoA)\b|⊕"
    r"|\bClass\s+(?:I|IIa|IIb|III)\b"
    r"|(?i:\bstrength rating\b|\bungraded\b|\bgood practice statement\b)"
    r"|(?i:\b(?:strong|weak|conditional),? (?:very low|low|moderate|high)\b)"
)
GENERIC_LEAST = 2  # marks a page has at least, to be read
# a strength's arrows and its words (GRADE's "strong against ↓↓"): a PDF's text layer can give
# one arrow's glyph for the other, so where they disagree the row is marked unsure
GENERIC_UP, GENERIC_DOWN = re.compile("[↑⇑⬆]"), re.compile("[↓⇓⬇]")
GENERIC_AGAINST, GENERIC_FOR = re.compile(r"(?i)\bagainst\b"), re.compile(r"(?i)\bfor\b")


def arrows_disagree(said):
    """Whether a strength or grade as printed has an arrow that points against its words: up
    with "against", or down with "for" and no "against"."""
    said = str(said or "")
    if GENERIC_AGAINST.search(said):
        return bool(GENERIC_UP.search(said))
    return bool(GENERIC_FOR.search(said) and GENERIC_DOWN.search(said))


GENERIC_GAP = re.compile(r" {5,}")


def _generic_marks(text):
    """The marks of a recommendation in a text: GENERIC_MARK's, and those of the families a
    rule reads, for their second reading (issue #344): a graded statement's marker ("[IV, A]",
    "(1B)", "(LoE 2; ...)") and a BTS statement's mark or grade at a line's end or start."""
    return (
        GENERIC_MARK.findall(text)
        + GRADED_MARK.findall(text)
        + [x for x in text.splitlines() if BTS_MARK.match(x.strip()) or BTS_GRADE.search(x)]
    )


def generic_pass_pages(plain, least=GENERIC_LEAST):
    """The pages (from 1) the generic AI pass reads: those with `least` marks of a
    recommendation or more (GENERIC_MARK). It errs on the side of more pages; the owner narrows
    it with `--pages` where the guideline prints all its recommendations in one table."""
    return [n + 1 for n, text in enumerate(plain) if len(_generic_marks(text)) >= least]


GENERIC_CUT = "[…]"  # where lines of a page were left out (`read --generic --window`)
GENERIC_AFTER = 3  # lines kept after a marked line: a grade set under its statement


def generic_pass_text(plain, whole=(), pages=None, window=None):
    """What the generic AI pass reads: each page of `pages` (by default `generic_pass_pages`)
    in reading order (pdftotext without -layout: a column after the other), then, when `whole`
    is given, as -layout gives it (a table's cells beside each other; a run of five spaces or
    more cut to four), under a line that names the page and the view. `window`: of the reading
    order only the lines with a mark, that many lines before each and GENERIC_AFTER after it,
    a GENERIC_CUT line where others were left out (a page of prose with one block of
    statements costs a fifth of itself); None: the whole page."""

    def lines(text, gap=False):
        out = [GENERIC_GAP.sub("    ", x.rstrip()) if gap else x.strip() for x in text.splitlines()]
        return [x for x in out if x.strip()]

    def near(rows):
        marked = [i for i, x in enumerate(rows) if _generic_marks(x)]
        keep = set()
        for m in marked:
            keep.update(range(m - window, m + GENERIC_AFTER + 1))
        out = []
        for i, x in enumerate(rows):
            if i in keep:
                out.append(x)
            elif not out or out[-1] != GENERIC_CUT:
                out.append(GENERIC_CUT)
        return out

    out = []
    for p in pages if pages is not None else generic_pass_pages(plain):
        if not 1 <= p <= len(plain):
            continue
        rows = lines(plain[p - 1])
        rows = rows if window is None else near(rows)
        out.append("=== page %d · reading order ===\n%s" % (p, "\n".join(rows)))
        if p <= len(whole) and whole[p - 1].strip():
            out.append(
                "=== page %d · whole page ===\n%s" % (p, "\n".join(lines(whole[p - 1], True)))
            )
    return "\n\n".join(out) + "\n"


def _page_spans(pages):
    """Pages as "3-5,8"."""
    out = []
    for p in pages:
        if out and out[-1][1] == p - 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return ",".join("%d" % a if a == b else "%d-%d" % (a, b) for a, b in out)


def _answer_items(text):
    """[(line number, object or None)] of a model's answer: JSON lines, a code fence's marks
    passed over, or one JSON list (as `ai_rows` takes it)."""
    if text.strip().startswith("["):
        try:
            found = json.loads(text)
        except ValueError:
            found = None
        if isinstance(found, list):
            return [(n + 1, x) for n, x in enumerate(found)]
    items = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("```"):
            continue
        try:
            items.append((n, json.loads(line)))
        except ValueError:
            items.append((n, None))
    return items


def is_generic(text):
    """Whether a model's answer is one under the generic brief: its first JSON object that names
    a grade at all (`class`, `strength`, `certainty` or `grade`), or says that the document
    sets out no recommendations ({"none": why}), names no `class` (ESC's)."""
    for _, x in _answer_items(text):
        if isinstance(x, dict) and any(
            k in x for k in ("none", "class", "strength", "certainty", "grade")
        ):
            return "class" not in x
    return False


def generic_rows(text):
    """(rows, problems) of a model's answer under the generic brief: JSON lines of
    GENERIC_FIELDS. A row is {page, section, text, strength, level, source "ai", confirmed 0,
    unsure} and, where the line has them, `number`, `certainty` and `grade` as printed and
    `context` ("" read, none); `level` is the certainty (the library's column for it), and a
    strength or certainty not printed is None. A compound mark the model could not part (a
    `grade` and neither a strength nor a certainty) is the row's `strength` as printed, so that
    the library keeps it. A line that lacks a page or a text, or that has a `class` (an ESC
    answer's line), is not a row but a problem ("line 4: no text"); the line {"none": why} of a
    document that sets out no recommendations is neither. A row whose strength's arrow points
    against its words (`arrows_disagree`) is marked unsure and `arrows`."""

    def said(x, key):
        return " ".join(str(x.get(key) or "").split())

    rows, problems = [], []
    for n, x in _answer_items(text):
        if not isinstance(x, dict):
            problems.append("line %d: not a JSON object" % n)
            continue
        if "none" in x:  # the document sets out no recommendations: no row, and no fault
            continue
        page, words = x.get("page"), said(x, "text")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            problems.append("line %d: page %r" % (n, page))
        elif not words:
            problems.append("line %d: no text" % n)
        elif "class" in x or "strength" not in x:
            problems.append("line %d: not a line of the generic brief" % n)
        else:
            row = {
                "page": page,
                "section": said(x, "section") or None,
                "text": words,
                "strength": said(x, "strength") or None,
                "level": said(x, "certainty") or None,
                "source": "ai",
                "confirmed": 0,
                "unsure": bool(x.get("unsure")),
            }
            for key in ("number", "certainty", "grade"):
                if said(x, key):
                    row[key] = said(x, key)
            if not row["strength"] and not row["level"] and row.get("grade"):
                row["strength"] = row["grade"]  # the marker stands for a strength it gives no other
            if arrows_disagree(row["strength"]) or arrows_disagree(row.get("grade")):
                row["unsure"] = row["arrows"] = True  # read the arrow on the page image
            if "context" in x:
                row["context"] = said(x, "context")
            rows.append(row)
    return rows, problems


def with_generic(rows, text, path, family=None, reading=None):
    """(rows, report) of a document's rule rows and a generic answer's text: with no rule rows
    the answer's rows are the document's (in page order, a row said twice kept once); with
    rule rows they stand as they were and the answer is held (`held` in the report). The
    report has `merge`'s counts, `ai_unsure` and `problems`, and `arrows` (pages) where a
    strength's arrow and its words disagree."""
    ai, problems = generic_rows(text)
    seen, kept = set(), []
    for row in sorted(ai, key=lambda r: r["page"]):  # stable: the answer's order within a page
        key = (row.get("number"), row.get("context"), bare(row["text"]))
        if key not in seen:
            seen.add(key)
            kept.append(row)
    report = {
        "rule": len(rows),
        "ai": len(ai),
        "agree": 0,
        "disagree": [],
        "rule_only": len(rows),
        "ai_only": 0 if rows else len(kept),
        "ai_unsure": sum(1 for r in ai if r["unsure"]),
        "problems": len(problems),
    }
    arrows = sorted({r["page"] for r in ai if r.get("arrows")})
    if arrows:  # pages where a strength's arrow and its words disagree
        report["arrows"] = arrows
    if rows and kept and family in SECOND_FAMILIES:  # issue #344: the two readings merged
        merged, found = second_merge(rows, tidy(kept, path, reading), family, SECOND_RULE_ONLY)
        return merged, dict(report, **found)
    if rows:
        report["held"] = True
        return rows, report
    return tidy(kept, path, reading), report


# ---------------------------------------------------------------- graded and BTS: the second reading
#
# Issue #344: a graded or BTS guideline is read a second time by a model under the generic brief
# (strength and certainty as printed; `docs/graded-ai-pass.md` says what is particular to these
# families), and `second_merge` sets its rows beside the rule's as `merge` does for ESC. Two
# rows are one recommendation by their wording, wherever each reading found it (a summary or
# the body). They agree when strength and certainty agree as printed, normalised
# (`second_grade`), and their wording is one (`wording_differs`): the row is then "rule+ai",
# an agreed reading. Where the rule cut the row and the model read it whole (`ai_wording`), the model's
# wording is the row's. Anything else is listed by page and kind and the rule's row stays as it
# was, unconfirmed: never guessed.
SECOND_FAMILIES = ("graded", "bts")
SECOND_KINDS = ("strength", "certainty", "figures", "words")
# a row only the rule read, on a page the model read, with nothing like it among the model's
SECOND_ALONE = "rule only"
# the least run of a rule row's letters and figures that a model's row must hold whole for the
# rule row to be that row cut up (`_covered`)
SECOND_PIECE = 20
# a rule row the model did not read is left out where its wording is the model's of kept rows,
# cut up (`_covered`): in the pilot such rows were the rule's misreadings (docs/graded-ai-pass.md)
SECOND_RULE_ONLY = False
_GRADE_WORD = re.compile(r"\b(strong|weak|conditional|open)\b(?!\s+(?:consensus|agreement))")
_AGREEMENT = re.compile(r"(?:\b\w+|\d+\s?%)\s+(?:consensus|agreement)\b")
_CERTAINTY_NOISE = re.compile(
    r"\b(?:loe|qoe|level|quality|certainty|grade|of|the|evidence)\b|[⊕⊝○◯●]", re.I
)
_SQUEEZE_KEEP = re.compile(r"[a-z0-9<>≤≥=±×%μ+]")
_DASHES = "\u2010-\u2015\u2212-"
_MINUS = tuple("\u2010\u2011\u2012\u2013\u2014\u2015\u2212-")
# a wording's figures and signs as `_squeezed` keeps them: a range's dash between two figures
# ("="), a decimal point ("2.5" is not "25"; "2·5" and "2,5" are "2.5"), a minus before a
# figure ("-2.5" is not "2.5"); any other character alone, kept or not by _SQUEEZE_KEEP
_SQUEEZE_TOKEN = re.compile(
    r"(?P<range>(?<=\d)\s*[%s]\s*(?=\d))|(?P<point>(?<=\d)[.,·](?=\d))"
    r"|(?P<minus>(?<![\w.,·])[%s]\s?(?=\d))|(?P<one>.)" % (_DASHES, _DASHES),
    re.S,
)
# where a reference or a footnote may stand in a rule's wording, so that the model may leave it
# out: reference numbers set close after a word or a sign ("gear,12", "axle.3,5-7") or in
# brackets ("[12]"), and a footnote letter set close after a word ("ita") or after a comma
_SQUEEZE_REF = re.compile(
    r"(?<=[^\W\d_]|[).,;:\]])\d{1,3}(?:\s?[,%s]\s?\d{1,3})*(?=[\s.,;:)\]]|$)"
    r"|[\[(]\d{1,3}(?:\s?[,%s]\s?\d{1,3})*[\])]"
    r"|(?<=[^\W_])[a-h](?=[\s.,;:)]|$)|(?<=,\s)[a-h](?=[\s.,;:]|$)" % (_DASHES, _DASHES)
)


def _nfkc(text):
    """A ligature, a superscript, the two micro signs: each in one form."""
    return unicodedata.normalize("NFKC", str(text or ""))


def grade_strength(said):
    """A strength as either reading has it, in one form: "strong", "weak", "conditional",
    "open" (", by consensus" kept: BTS), "not graded", "good practice point", a grade's letter
    ("a" for "A", "Grade A", "(A)"), GRADE's digit as its word ("1": "strong"); the panel's
    agreement ("strong consensus") is no strength; "" for none."""
    s = " ".join(_nfkc(said).lower().split()).strip(" .;,")
    if not s or s in ("-", "–", "none"):
        return ""
    if re.search(r"\bnot graded\b|\bungraded\b", s):
        return "not graded"
    if re.search(r"\bgood practice\b|\bgpp\b|^[✓√]+$", s):
        return "good practice point"
    found = _GRADE_WORD.search(s)
    if found:
        return found.group(1) + (", by consensus" if "by consensus" in s else "")
    s = " ".join(_AGREEMENT.sub(" ", s).split()).strip(" .;,")
    letter = re.fullmatch(r"(?:grade\s*)?[(\[]?([a-e])[)\]]?", s)
    if letter:
        return letter.group(1)
    digit = re.fullmatch(r"(?:grade\s*)?([12])", s)
    if digit:
        return ("strong", "weak")[int(digit.group(1)) - 1]
    return s


def grade_certainty(said):
    """A certainty (level, quality of evidence) in one form: its words or letters alone,
    lower case ("LoE 2": "2", "Moderate quality evidence": "moderate", "II-2": "ii-2",
    "low to very low" whole, a range's dash as "-"); "" for none."""
    s = re.sub(r"\s*[‐-―−-]\s*", "-", _nfkc(said).lower())
    return " ".join(_CERTAINTY_NOISE.sub(" ", s).split()).strip(" .;,:-()[]")


def _marker_grade(said, family):
    """(strength, certainty) of a whole marker as printed, read as the family's rule reads it,
    or None where it is not one of its markers."""
    said = " ".join(str(said or "").split())
    if not said:
        return None
    if family == "bts":
        for form in (said, "(%s)" % said, "Grade %s" % said):
            m = BTS_GRADE.search(" " + form)
            if m:
                return bts_strength(m), None
        return None
    for form in (said, "(%s)" % said, "[%s]" % said):
        found = list(GRADED_MARK.finditer(form))
        if len(found) == 1:
            got = graded_grade(found[0])
            return got["strength"], got["certainty"]
    return None


def second_grade(row, family):
    """(strength, certainty) of a row of either reading, normalised (`grade_strength`,
    `grade_certainty`). A model's row is read from its whole marker (`grade`) where that is one
    of the family's markers, else from its `strength` and `certainty`; BTS prints no certainty."""
    got = _marker_grade(row.get("grade"), family) if row.get("source") == "ai" else None
    if got is None:
        got = (row.get("strength"), row.get("certainty") or row.get("level"))
        if not got[0] and not got[1] and row.get("source") == "ai":
            got = (row.get("grade"), None)
    return grade_strength(got[0]), "" if family == "bts" else grade_certainty(got[1])


def reading_grade(row, family):
    """(strength, level) of a reading of a row as the library's row has them (issue #358): a
    model's row by its whole marker where that is one of the family's markers (as `second_grade`
    reads it), else its strength and certainty as printed; a rule's row its strength (ESC: "class
    I") and level or certainty. What a settled `second` takes (`apply_settled`)."""
    if row.get("source") == "ai":
        got = _marker_grade(row.get("grade"), family)
        if got:
            return got[0], got[1]
    strength = row.get("strength")
    if not strength and row.get("class"):
        strength = "class %s" % row["class"]
    return strength or None, row.get("level") or row.get("certainty") or None


def second_body(text, family):
    """(wording, marker) of a rule's row: a graded row ends in its marker as printed, which a
    model's row leaves out; a BTS row has none."""
    if family == "graded":
        found = [m for m in GRADED_MARK.finditer(text) if len(text) - m.end() <= 3]
        if found:
            return text[: found[0].start()].rstrip(), text[found[0].start() :]
    return text, ""


def _squeezed(text, family=None):
    """(squeezed, refs) of a wording: its letters, figures and signs alone (`_SQUEEZE_TOKEN`:
    "500-1000" is not "5001000", "2.5" is not "25", "-2" is not "2"), a graded statement's
    markers left out; and the places in the squeezed text where a reference number or a
    footnote letter may stand (`_SQUEEZE_REF`), which alone the model may leave out."""
    text = _nfkc(text)
    if family == "graded":
        text = GRADED_MARK.sub(" ", text)
    refs = set()
    for m in _SQUEEZE_REF.finditer(text):
        refs.update(range(m.start(), m.end()))
    out, at = [], []
    for m in _SQUEEZE_TOKEN.finditer(text):
        kind = m.lastgroup
        said = {"range": "=", "point": ".", "minus": "-"}.get(kind)
        if said is None:
            said = "".join(c for c in m.group().lower() if _SQUEEZE_KEEP.match(c))
        for c in said:
            out.append(c)
            at.append(m.start() in refs)
    return "".join(out), {i for i, ref in enumerate(at) if ref}


def _squeeze(text, family=None):
    """A wording's letters, figures and signs alone (`_squeezed`)."""
    return _squeezed(text, family)[0]


def second_marks(row, family):
    """Every grade a graded row holds, in order, normalised: the markers in its text and, for
    a model's row with none there, those in its `grade`."""
    if family != "graded":
        return ()
    found = list(GRADED_MARK.finditer(row["text"]))
    if not found and row.get("source") == "ai":
        found = list(GRADED_MARK.finditer(str(row.get("grade") or "")))
    return tuple(
        (grade_strength(g["strength"]), grade_certainty(g["certainty"]))
        for g in map(graded_grade, found)
    )


def wording_differs(rule_text, ai_text, family=None):
    """How two readings of one recommendation differ in wording: None (the same letters,
    figures and signs in the same order, spaces, hyphens and punctuation aside; a reference
    number or a footnote letter that only the rule's has, set where one stands (`_squeezed`),
    passed over), "figures" (a digit, a decimal point, a minus or plus, a comparison sign, a
    per cent or a micro sign stands in one and not in the other: a dose or a threshold may be
    wrong) or "words"."""
    (mine, refs), theirs = _squeezed(rule_text, family), _squeeze(ai_text, family)
    if mine == theirs:
        return None
    kind = None
    for op, a, b, c, d in difflib.SequenceMatcher(None, mine, theirs, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        was, now = mine[a:b], theirs[c:d]
        ref = not now and all(i in refs for i in range(a, b))
        if ref and (
            re.fullmatch(r"[a-h]", was)
            or (
                re.fullmatch(r"[\d=.]+", was)
                and not re.search(r"[\d=.]", mine[max(a - 1, 0) : a] + mine[b : b + 1])
            )
        ):
            continue  # reference numbers or a footnote letter the model left out
        if re.search(r"[0-9<>≤≥=±×%μ+.-]", was + now):  # "=": also a range's dash
            return "figures"
        kind = "words"
    return kind


# the figures of an ESC recommendation, and the signs that go with them; a minus only before a
# figure and after no figure (a range's dash is none)
_FIGURE = re.compile(r"[<>≤≥=±×%%μ+]|(?<![\w.,·%%])[%s]\s?(?=\d)|\d+(?:[.,·]\d+)*" % _DASHES)
_REF_LIST = r"\d{1,4}[a-z]?(?:\s?[,.%s]\s?\d{1,4}[a-z]?)*" % _DASHES
# Reference numbers in the rule's wording of an ESC row: in brackets ("[178, 206, 317-319]");
# set on a word or a sentence's end ("axles419a", "axles.401,402"); or after their footnote
# letter ("and c 314-318 loose", "gearsc,12,22"), an "a" only with its comma. A number with a
# unit after it is a dose or a measure, never a reference; one that stands alone among the words
# may be either, and is not taken for one.
ESC_REFS = re.compile(
    r"\[\s?%(refs)s\s?\]"
    r"|(?:(?<=[^\W\d_]),?|(?<=[^\W\d_][.,;:)\]])|(?<=\.\.)|(?<=[%%)\]][.,;:])"
    r"|(?<=[\s.,;)\]])(?:[a-h],|[b-h]\s))%(refs)s(?=[\s.,;:)]|$)"
    r"(?!\s?(?:%%|°|/|[µμmkn]?(?:g|mol|m|L|l|U|s)\b|IU\b|mm|cm|mEq|bpm|beats|units?\b"
    r"|(?:min|hour|day|week|month|year)))" % {"refs": _REF_LIST}
)


def _figures(text, refs=None):
    """[(figure, ref)] of a wording in order: its numbers ("2·5" as "2.5", "10,000" as "10000")
    and signs, each with whether it stands inside a match of `refs`."""
    text = _nfkc(text)
    spans = [m.span() for m in refs.finditer(text)] if refs else []
    out = []
    for m in _FIGURE.finditer(text):
        said = m.group().strip()
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", said):
            said = said.replace(",", "")
        said = "-" if said in _MINUS else re.sub(r"[,·]", ".", said)
        out.append((said, any(a <= m.start() and m.end() <= b for a, b in spans)))
    return out


def figures_differ(rule_text, ai_text):
    """Whether two readings of one ESC recommendation differ in a figure: a number, a comparison
    sign, a plus, a minus or a per cent that stands in one and not in the other, or in another
    order. Reference numbers in the rule's wording (ESC_REFS) are passed over where the model's
    has none, as its brief tells it to leave them out; a figure only the model has never is."""
    theirs = [f for f, _ in _figures(ai_text)]
    at = {0}  # how many of the model's figures the rule's so far may have used up
    for figure, ref in _figures(rule_text, ESC_REFS):
        at = {i + 1 for i in at if theirs[i : i + 1] == [figure]} | (at if ref else set())
    return len(theirs) not in at


def dispute_figures(agreed, report):
    """The agreed rows of `merge` (`agreed`: [(row, the model's row)], both as the library has
    them) whose figures differ (`figures_differ`) made what they are: two readings that disagree.
    Such a row keeps the rule's wording ("rule", unconfirmed) and is **disputed**, its kind
    "figures" and the model's wording its `second_text`, as `second_merge` disputes one; the
    report counts it under `disagree`, no longer under `agree`."""
    for row, model in agreed:
        if not figures_differ(row["text"], model["text"]):
            continue
        grade = [model["class"], model["level"]]
        row.update(source="rule", confirmed=0, disputed=["figures"], second_text=model["text"])
        row["second_strength"], row["second_level"] = reading_grade(row, "esc")
        report["agree"] -= 1
        report["disagree"].append(
            {
                "page": row["page"],
                "kinds": ["figures"],
                "text": row["text"],
                "rule": list(grade),
                "ai": grade,
            }
        )
    report["disagree"].sort(key=lambda d: d["page"])


def _covered(text, others, family, least=SECOND_PIECE):
    """Whether a rule row's wording is the model's wording of one or more of `others` cut up:
    its letters and figures (`bare`, a graded statement's markers left out) runs of `least`
    characters or more, each standing whole in one of them (a list's stem cut inside an item,
    one statement in two overlapping rows, a list's items as rows of their own). A word that
    no reading of the model has ("not", a dose, a population) or a run shorter than `least`
    leaves it uncovered."""
    if family == "graded":
        text = GRADED_MARK.sub(" ", text)
        others = [GRADED_MARK.sub(" ", x) for x in others]
    mine, theirs = bare(text), [bare(x) for x in others]
    at = 0
    while at < len(mine):
        lo, hi = 0, len(mine) - at  # the longest run from `at` that one of them holds
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if any(mine[at : at + mid] in t for t in theirs):
                lo = mid
            else:
                hi = mid - 1
        if lo < least:
            return False
        at += lo
    return bool(mine)


# what makes the words after a statement's marker an exception or an alternative of it
SECOND_EXCEPTION = re.compile(
    r"^\W*(?:except|unless|or|other\s+than|apart\s+from|excluding|but\s+not)\b", re.I
)


def _goes_on_with_exception(rule_text, ai_text):
    """Whether the model's wording goes on past the rule's (`ai_wording` "end") with an
    exception or an alternative ("..., except ...", "..., or ...", "unless ..."; issue #424):
    a part of the statement the rule closed at its marker and did not read, not the rest of a
    statement the rule cut (a lead-in's list after its colon)."""
    i, j = _aligned(_tokens(rule_text), _tokens(ai_text))
    ends = [m.end() for m in re.finditer(r"[a-z0-9]+", ai_text.lower())]
    if not j or j > len(ends):
        return False
    return bool(SECOND_EXCEPTION.match(ai_text[ends[j - 1] :]))


def second_merge(rule, ai, family, rule_only=True):
    """(rows, report) of a graded or BTS guideline's rule rows and a model's rows under the
    generic brief (`generic_rows`), as `merge` gives them for ESC.

    A model row and a rule row are one recommendation when their words are alike by AI_MATCH
    or more (the rule's marker aside), or the one is the other cut short with the same grade
    (`ai_wording`); each paired once, the most alike first, then the nearer page: the two
    readings may have found it in different places (a summary, the body). A pair with one
    grade (`second_grade`) and one wording (`wording_differs`) is the rule's row, "rule+ai"
    (an agreed reading), and so is a statement of several grades whose markers both readings give alike,
    in order (`second_marks`); with one grade and the rule's wording cut, the model's wording
    with the rule's marker ("rule+ai"; `ai_wording` counts them), unless what the model reads
    on past that marker is an exception or an alternative of the statement the marker closed
    (`_goes_on_with_exception`: a part the rule did not read; disputed, `ai_past_marker`
    counts them; issue #424). Any other pair is
    the rule's row as it was ("rule", unconfirmed) and **disputed**: `disputed` holds its kinds
    (SECOND_KINDS) and `second_text` the model's wording (its grade as SECOND_GRADE, for
    `apply_settled`), so that a checker reads the page
    before using either; it is listed under `disagree`. A paired row has the model's `context`
    where it read one. A row only the model read is "ai", unconfirmed, its strength in the
    family's words where its marker is one of the family's; one it gave twice is kept once
    (`ai_repeats`).

    A row only the rule read is never dropped unseen. With `rule_only` False it is left out
    (`rule_only_out`) only where its wording is the model's of rows kept here, cut up
    (`_covered`): nothing of it is lost. Else it stays "rule", unconfirmed, and is disputed and
    listed where a reading of the model is like it by AI_MATCH (a second copy of a statement,
    worded otherwise: its kinds against that reading, which is its `second_text`) or where the
    model read its page (a row of the model's starts there) and has nothing like it (SECOND_ALONE:
    the model may have missed it, or the rule misread it).

    report: {family, rule, ai, agree, disagree: [{page, kinds, text, rule: [strength,
    certainty], ai: [...]}], rule_only, rule_only_out, ai_only, ai_repeats, ai_unsure,
    ai_wording, ai_past_marker}."""
    bodies = [second_body(r["text"], family) for r in rule]
    grades = [second_grade(r, family) for r in rule]
    theirs = [second_grade(a, family) for a in ai]
    pairs = []
    for i, a in enumerate(ai):
        for j, r in enumerate(rule):
            score = _alike(a["text"], bodies[j][0])
            if score < AI_MATCH and theirs[i] == grades[j] and ai_wording(bodies[j][0], a["text"]):
                score = AI_MATCH
            if score >= AI_MATCH:
                pairs.append((-score, abs(a["page"] - r["page"]), i, j))
    pairs.sort()
    of_ai, of_rule = {}, {}
    for _, _, i, j in pairs:
        if i not in of_ai and j not in of_rule:
            of_ai[i], of_rule[j] = j, i
    read = {a["page"] for a in ai}
    out, disagree, wording, past_marker = [], [], 0, 0

    def dispute(row, j, kinds, other, grade, said=None):
        row["disputed"] = kinds
        if other:
            row["second_text"] = other
            row["second_strength"], row["second_level"] = said or (None, None)
        disagree.append(
            {
                "page": row["page"],
                "kinds": kinds,
                "text": rule[j]["text"],
                "rule": list(grades[j]),
                "ai": list(grade),
            }
        )

    alone = []
    for j, r in enumerate(rule):
        row = dict(r, source="rule", confirmed=0)
        if j not in of_rule:
            alone.append((j, row))
            continue
        a = ai[of_rule[j]]
        if a.get("context"):
            row["context"] = a["context"]
        body, marker = bodies[j]
        kinds = [
            k for k, mine, its in zip(SECOND_KINDS, grades[j], theirs[of_rule[j]]) if mine != its
        ]
        marks = second_marks(r, family)
        if kinds and len(marks) > 1 and marks == second_marks(a, family):
            kinds = []  # several grades in one statement, each read alike
        if not kinds:
            why = ai_wording(body, a["text"])
            differs = wording_differs(body, a["text"], family)
            if differs and why == "end" and marker and _goes_on_with_exception(body, a["text"]):
                # what the model reads on lies past the rule's marker, which closed the
                # statement: an exception or a part the rule did not read is no agreement
                # (issue #424); the page decides
                kinds.append(differs)
                past_marker += 1
            elif differs and why:
                row["text"] = (a["text"] + " " + marker).strip()
                wording += 1
            elif differs:
                kinds.append(differs)
        if kinds:
            dispute(row, j, kinds, a["text"], theirs[of_rule[j]], reading_grade(a, family))
        else:
            row.update(source="rule+ai")  # an agreed reading, not confirmed (#370)
        out.append((r["page"], 0, j, row))
    seen, repeats = {bare(ai[i]["text"]) for i in of_ai}, 0
    for i, a in enumerate(ai):
        if i in of_ai:
            continue
        if bare(a["text"]) in seen:
            repeats += 1
            continue
        seen.add(bare(a["text"]))
        row = {k: v for k, v in a.items() if k not in ("unsure", "arrows", "certainty")}
        got = _marker_grade(a.get("grade"), family)
        if got:
            row["strength"] = got[0]
        out.append((a["page"], 1, i, row))
    # the model's readings kept here, with their grades: what a row only the rule read is
    # held against
    readings = [
        (x[3]["text"], theirs[x[2]] if x[1] else grades[x[2]], reading_grade(x[3], family))
        for x in out
    ]
    readings = [(t, g, s) for t, g, s in readings if t]
    kept_by_model = [x[3]["text"] for x in out if x[3].get("source") in ("rule+ai", "ai")]
    left_out = 0
    for j, row in alone:
        body = bodies[j][0]
        if not rule_only and _covered(body, kept_by_model, family):
            left_out += 1
            continue
        near = [
            (_alike(t, body), t, g, said)
            for t, g, said in readings
            if t in kept_by_model and _alike(t, body) >= AI_MATCH
        ]
        if near:
            _, other, grade, said = max(near, key=lambda x: x[0])
            kinds = [k for k, mine, its in zip(SECOND_KINDS, grades[j], grade) if mine != its]
            differs = wording_differs(body, other, family)
            if differs and not kinds:
                kinds.append(differs)
            dispute(row, j, kinds or [SECOND_ALONE], other, grade, said)
        elif row["page"] in read:
            dispute(row, j, [SECOND_ALONE], None, ("", ""))
        out.append((row["page"], 0, j, row))
    out.sort(key=lambda x: x[:3])
    disagree.sort(key=lambda d: d["page"])
    rows = [x[3] for x in out]
    count = collections.Counter(r["source"] for r in rows)
    return rows, {
        "family": family,
        "rule": len(rule),
        "ai": len(ai),
        "agree": count["rule+ai"],
        "disagree": disagree,
        "rule_only": len(rule) - len(of_rule),
        "rule_only_out": left_out,
        "ai_wording": wording,
        "ai_past_marker": past_marker,
        "ai_only": count["ai"],
        "ai_repeats": repeats,
        "ai_unsure": sum(1 for a in ai if a.get("unsure")),
    }


# ---------------------------------------------------------------- twins (issue #348)

# One recommendation printed twice in a guideline (a summary table and the body, two tables)
# gives two rows; where the copies differ in a figure, a grade or a word that matters, one of
# them is wrong, or the page says something the row does not: both are disputed as TWIN_KIND.
TWIN_KIND = "twin"
TWIN_MATCH = 0.85  # words alike (`_alike`) at least
TWIN_LENGTHS = 0.7  # and the one's words at least this share of the other's
# words alike at least, where the copies differ in one run of words only one of them has (a drug
# added to a regimen; issue #348): the words it adds make the two less alike than TWIN_MATCH
TWIN_MATCH_ADDED = 0.8
# words that may stand in one copy where the other has others, with the two still one
# recommendation: figures and signs, units of time, a grade's and a modal's words, small words
TWIN_SOFT = re.compile(
    r"^(?:[\d.,%<>≤≥=±–/-]+|weeks?|days?|months?|hours?|years?|wks?|mo|hrs?|yrs?|should|must|may|might|can|could"
    r"|be|is|are|remains?|recommended|suggested|considered|preferred|strong|weak|conditional|high"
    r"|moderate|low|very|quality|certainty|evidence|recommendation|level|grade|consensus"
    r"|[a-e]|i{1,3}|iv|v|iia|iib|and|or|the|a|an|of|in|to|with|for)$",
    re.I,
)
# a grade's words that elsewhere name a risk or a severity ("high risk"), a type or a class
# ("type I" and "type III" widgets, "type B"): soft only in a graded or BTS statement, whose
# grade stands in its wording (review of #348)
TWIN_GRADED_ONLY = re.compile(r"^(?:high|moderate|low|very|[b-e]|i{1,3}|iv|v|iia|iib)$", re.I)
_TWIN_WORD = re.compile(r"\w[\w.%-]*|[<>≤≥=]")
_TWIN_SIGN = re.compile(r"[<>≤≥]")


def _twin_grade(row, family):
    strength = grade_strength(row.get("strength"))
    level = grade_certainty(row.get("level") or row.get("certainty"))
    return strength, level, second_marks(row, family)


def twin_kinds(mine, theirs, family=None):
    """How two rows of one guideline that may be one recommendation printed twice differ: None
    where they are not that (their words alike by less than TWIN_MATCH, or by less than
    TWIN_MATCH_ADDED where they differ in one run of words that only one copy has, as a drug
    added, and are not two numbered statements; a word of the one
    stands where the other has another that is not TWIN_SOFT, so the two are about other
    things: another drug, another population; or a comparison sign of the one is not the
    other's, as in a threshold and its converse), [] where they are the same in what matters
    (wording aside: an abbreviation spelled out, a small word), else the one kind of
    SECOND_KINDS by which they differ ("words": a word of substance only one of them has); None
    too where they differ in two kinds, or are two NICE recommendations by their numbers."""
    a, b = mine["text"], theirs["text"]
    if family == "nice" and mine.get("number") and mine.get("number") != theirs.get("number"):
        return None  # NICE numbers each recommendation once: two numbers are two of them
    wa, wb = _word_set(a), _word_set(b)
    if not wa or not wb or min(len(wa), len(wb)) < TWIN_LENGTHS * max(len(wa), len(wb)):
        return None
    alike = _alike(a, b)
    if alike < TWIN_MATCH_ADDED:
        return None
    if sorted(_TWIN_SIGN.findall(_nfkc(a))) != sorted(_TWIN_SIGN.findall(_nfkc(b))):
        return None
    ta, tb = _TWIN_WORD.findall(_nfkc(a)), _TWIN_WORD.findall(_nfkc(b))
    ops = difflib.SequenceMatcher(
        None, [w.lower() for w in ta], [w.lower() for w in tb], autojunk=False
    ).get_opcodes()
    graded = family in SECOND_FAMILIES

    def soft(words):
        return all(TWIN_SOFT.match(w) and (graded or not TWIN_GRADED_ONLY.match(w)) for w in words)

    only = set()  # which copy has words of substance the other has not
    runs = 0  # runs of words of substance that differ
    relaxed = alike < TWIN_MATCH  # read as twins only by the rules for an added run
    for op, i1, i2, j1, j2 in ops:
        mine_, theirs_ = ta[i1:i2], tb[j1:j2]
        if op == "equal" or soft(mine_ + theirs_):
            continue
        runs += 1
        if op == "replace" and (soft(mine_) or soft(theirs_)):
            # a small word where the other adds words
            op, relaxed = ("insert" if soft(mine_) else "delete"), True
        if op == "replace":
            if not _spelled(mine_, theirs_):
                return None
        elif op == "delete" and not _long_form(mine_, ta, i1, i2):
            only.add("mine")
        elif op == "insert" and not _long_form(theirs_, tb, j1, j2):
            only.add("theirs")
    if len(only) > 1:  # each has words the other has not: about other things
        return None
    if relaxed and (
        runs != 1
        or not only
        # two numbered statements: the words one adds make it another (a population)
        or (mine.get("number") and theirs.get("number") and mine["number"] != theirs["number"])
    ):
        return None
    added = bool(only)
    kinds = []
    (sa, la, ma), (sb, lb, mb) = _twin_grade(mine, family), _twin_grade(theirs, family)
    if sa != sb or (ma and mb and [m[0] for m in ma] != [m[0] for m in mb]):
        kinds.append("strength")
    if la != lb or (ma and mb and [m[1] for m in ma] != [m[1] for m in mb]):
        kinds.append("certainty")
    if wording_differs(a, b, family) == "figures":
        kinds.append("figures")
    if added:
        kinds.append("words")
    # two copies of one recommendation that differ in two things (a figure and a word, a grade
    # and a population) were in the library's guidelines two recommendations, as for two risks
    return kinds if len(kinds) < 2 else None


def _spelled(one, other):
    """Whether two runs of words, one in each copy, differ only by an abbreviation that the
    shorter gives and the longer spells out (its own long form's words first, the abbreviation
    in brackets after them or not), or by a word and its initial with a full stop."""
    longer, shorter = (one, other) if len(one) > len(other) else (other, one)
    if len(one) == len(other) == 1 and min(one[0], other[0], key=len).endswith("."):
        cut = min(one[0], other[0], key=len)[:-1]  # a genus by its initial ("W." for "Widgetia")
        return len(cut) >= 1 and max(one[0], other[0], key=len).startswith(cut)
    shorts = [w for w in shorter if sum(c.isupper() for c in w) >= 2]
    if not shorter or not shorts or not all(w in longer or TWIN_SOFT.match(w) for w in shorter):
        return False
    extra = [w for w in longer if w not in shorter and not TWIN_SOFT.match(w)]
    return not extra or any(extra[0][:1].lower() == w[:1].lower() for w in shorts)


def _long_form(run, words, lo, hi):
    """Whether `run`, words[lo:hi] of a copy, is the long form of the abbreviation beside it
    (before or after, in brackets or not), which the other copy gives alone."""
    initials = "".join(w[0] for w in run if w[:1].isalpha()).lower()
    for w in words[hi : hi + 1] + words[max(lo - 1, 0) : lo]:
        letters = re.sub(r"[^A-Za-z]", "", w)
        if (
            len(letters) >= 2
            and sum(c.isupper() for c in letters) >= 2
            and initials[:1] == letters[0].lower()
        ):
            return True
    return False


def mark_twins(rows, family=None):
    """(rows, twins) of a guideline's rows, each pair that is one recommendation printed twice
    with copies that differ (`twin_kinds`) marked: TWIN_KIND added to `disputed` of both, the
    other copy's wording as `second_text` (and its grade as SECOND_GRADE, issue #358) where the
    row has none, so that a checker reads both pages before using either. Nothing else of a
    row changes, and no row is left out. twins: [{"pages": [a, b], "kinds": [...]}] for every
    pair found, those whose copies are the same in what matters (kinds []) too, in page order;
    no wording."""
    rows, found = list(rows), []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            kinds = twin_kinds(rows[i], rows[j], family)
            if kinds is None:
                continue
            found.append({"pages": [rows[i].get("page"), rows[j].get("page")], "kinds": kinds})
            if not kinds:
                continue
            for mine, other in ((i, j), (j, i)):
                row = rows[mine] = dict(rows[mine])
                row["disputed"] = list(row.get("disputed") or []) + (
                    [] if TWIN_KIND in (row.get("disputed") or []) else [TWIN_KIND]
                )
                if "second_text" not in row:  # the other copy, with its grade (issue #358)
                    row["second_text"] = rows[other]["text"]
                    said = reading_grade(rows[other], family)
                    row["second_strength"], row["second_level"] = said
    found.sort(key=lambda t: (t["pages"][0] or 0, t["pages"][1] or 0))
    return rows, found


# ---------------------------------------------------------------- parts (issue #424)
#
# One recommendation the page prints once, read as two or more rows that each repeat its
# lead-in with one of its parts ("... except 1) ..." and "... except 2) ..."): each such row
# reads as the whole recommendation, with one exception or one alternative only. What the
# brief, the rule and the merge still leave so is found here: rows of one document on the
# same or the next page whose wording opens alike (PARTS_OPENING characters at least, a share
# PARTS_SHARE of the shorter one, the tails unlike by PARTS_TAIL), where the pages print that
# opening fewer times than the rows hold it (a guideline that repeats its own opening prints
# it each time). Each is disputed PARTS_KIND, so that a checker reads the page, with the
# whole statement as printed as its `whole` (after its sub-heading in its `context`,
# `apply_context`), where the opening and every part's end are
# found on the pages; nothing else of a row changes, and no row is left out.
PARTS_KIND = "parts"
PARTS_OPENING = 60
PARTS_SHARE = 0.4
PARTS_TAIL = 15
PARTS_KEY = 30  # the least of an opening's letters and figures that a page is searched for
PARTS_END = 25  # the letters of a part's end searched for after the opening
PARTS_END_SHORT = 15  # and, where those are not found, its last letters
PARTS_REACH = 4000  # how far after the opening (letters) a part's end may be
PARTS_FIT = 0.9  # a part's end is this share of its row's letters after the opening, at least
PARTS_FIT_ALL = 1.2  # and the whole statement no more than this share of all the rows' letters


def _parts_text(text):
    return " ".join(_nfkc(text).lower().split())


def _shared_opening(a, b):
    """How many characters two rows' wordings (`_parts_text`) share from the start, back to the
    start of the word they part in."""
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    while n and n < min(len(a), len(b)) and a[n - 1].isalnum():
        n -= 1
    return n


def _parts_groups(rows):
    """[(row indices, opening)] of the rows that open alike (PARTS_OPENING, PARTS_SHARE,
    PARTS_TAIL), on the same or the next page, linked into groups; opening: the shortest
    opening shared within the group."""
    texts = [_parts_text(r.get("text")) for r in rows]
    parent, opening = {}, {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = texts[i], texts[j]
            if abs((rows[i].get("page") or 0) - (rows[j].get("page") or 0)) > 1:
                continue
            if not a or not b or a == b:
                continue
            n, short = _shared_opening(a, b), min(len(a), len(b))
            if n >= PARTS_OPENING and n >= PARTS_SHARE * short and n < short - PARTS_TAIL:
                parent[find(i)] = find(j)
                for k in (i, j):
                    opening[k] = min(opening.get(k, n), n)
    groups = collections.defaultdict(list)
    for k in opening:
        groups[find(k)].append(k)
    return [(sorted(ids), min(opening[k] for k in ids)) for ids in sorted(groups.values(), key=min)]


def _letters(text, figures=True):
    """(letters, places, text): the lower-case letters (and figures, with `figures`) of a
    page's text (`flat`, NFKC), joined, where each stands in that text, and the text."""
    text = flat(_nfkc(text))
    out, at = [], []
    for i, c in enumerate(text):
        c = c.lower()
        if len(c) == 1 and ("a" <= c <= "z" or (figures and "0" <= c <= "9")):
            out.append(c)
            at.append(i)
    return "".join(out), at, text


def _parts_statement(rows, ids, key, text):
    """The whole statement as printed in `text` (the group's pages), from the opening's place
    to the end of the part that ends last, with a marker straight after it; None where the
    opening or a part's end is not found where it can stand (PARTS_FIT), or where the
    statement would hold far more than its parts (PARTS_FIT_ALL). Letters alone are matched (a reference number or a
    footnote's figure among the page's words is passed over), and a part's end by its last
    PARTS_END letters, else its last PARTS_END_SHORT (a word the reading put right at its
    end)."""
    letters, at, text = _letters(text, figures=False)
    key = re.sub(r"[^a-z]+", "", key)
    ends = [
        re.sub(r"[^a-z]+", "", bare(GRADED_MARK.sub(" ", _nfkc(rows[i].get("text"))))) for i in ids
    ]
    best = None
    for start in [m.start() for m in re.finditer(re.escape(key), letters)]:
        end = start + len(key)
        for mine in ends:
            for n in (PARTS_END, PARTS_END_SHORT):
                tail = mine[-n:]
                # a part's end stands at least about as far from the opening as its row is long
                at_least = start + max(len(key), int(PARTS_FIT * len(mine)) - len(tail))
                found = letters.find(tail, at_least, start + PARTS_REACH)
                if found >= 0:
                    end = max(end, found + len(tail))
                    break
            else:
                break
        else:
            best = (start, end)
            break
    if best is None or not key or best[1] - best[0] > PARTS_FIT_ALL * sum(map(len, ends)):
        return None  # not found, or the span holds far more than the parts
    lo, hi = at[best[0]], at[best[1] - 1] + 1
    after = re.match(r"[\s.,;]*", text[hi:])
    marker = GRADED_MARK.match(text, hi + after.end())
    if marker and after.end() <= 3:
        hi = marker.end()
    return " ".join(text[lo:hi].split())


def mark_parts(rows, pages):
    """(rows, report) of a guideline's rows and its pages' text (pdftotext without -layout, one
    string per page): each group of rows that is one recommendation read in parts (see above)
    disputed PARTS_KIND, with the whole statement as its `whole` where it is found (put into its
    `context` after any sub-heading by `apply_context`). report:
    {groups, rows, context, pages: [the groups' first pages]}, counts and pages only; {} when
    there is none."""
    rows, pages = list(rows), list(pages or [])
    flats = {}
    marked = {"groups": 0, "rows": 0, "context": 0, "pages": []}
    for ids, n in _parts_groups(rows):
        key = bare(_parts_text(rows[ids[0]].get("text"))[:n])[:PARTS_OPENING]
        if len(key) < PARTS_KEY:
            continue
        on = sorted({rows[i].get("page") or 0 for i in ids})
        span = [q for q in range(max(1, on[0] - 1), on[-1] + 2) if q <= len(pages)]
        for q in span:
            if q not in flats:
                flats[q] = _letters(pages[q - 1])
        if sum(flats[q][0].count(key) for q in span) >= len(ids):
            continue  # the guideline prints the opening each time: rows of their own
        whole = _parts_statement(rows, ids, key, "\n".join(flats[q][2] for q in span))
        for i in ids:
            row = rows[i] = dict(rows[i])
            kinds = list(row.get("disputed") or [])
            row["disputed"] = kinds + ([] if PARTS_KIND in kinds else [PARTS_KIND])
            if whole:
                row["whole"] = whole
        marked["groups"] += 1
        marked["rows"] += len(ids)
        marked["context"] += len(ids) if whole else 0
        marked["pages"].append(on[0])
    return rows, (marked if marked["groups"] else {})


# ---------------------------------------------------------------- settled from the page (issue #358)
#
# A disputed row (two readings that disagree, `second_merge`; two copies that differ,
# `mark_twins`) read against its page image by a person or a model: the answer is kept in the
# library folder as `_rows/_settled.jsonl` (guideline text: never in this repository), one JSON
# line per row, a later line for a row winning. The line is the page reader's line as it is,
# with the kinds it settles (`docs/graded-ai-pass.md`, step 5):
#
#     {"id": "<row id>", "kinds": ["<the row's disputed kinds>"],
#      "verdict": "text|second|both|neither|not_a_row|undecided",
#      "fields": {"wording": "text|second|both|neither", "strength": "...", "level": "..."},
#      "correct": {"text": "...", "strength": "...", "level": "..."},
#      "reader": "...", "page_seen": [4, 30], "this_on_page": "yes|no|not_found",
#      "other_on_page": "...", "twin_printed": "same|differ|unknown", "note": "...",
#      "date": "YYYY-MM-DD", "second_sha": "<second_sha of the row's second_text>"}
#
# `verdict` says which reading is what the page prints: `text`, the row as it stands; `second`,
# the other reading (its `second_text`: the model's, or the other copy's of a twin, with that
# reading's grade); `both`, the two as read (a twin the guideline prints twice, each copy as
# read); `neither`, what `correct` gives; `not_a_row`, no recommendation as printed;
# `undecided`, not settled (the line may be kept, and settles nothing). With `second` or
# `neither`, `fields` says it field by field (a field it leaves out: `second` under `second`, the
# row's own under `neither`), and a field `correct` gives is taken from it whatever `fields` says.
# Only `id`, `kinds`, `verdict`, `fields`, `correct` and `second_sha` are read; the rest is the
# reader's record. An answer holds while the row has that id and is disputed by those kinds,
# and, where it gives `second_sha` (optional), while the row's other reading is the one it was
# read against (`second_sha` of its `second_text`: a model's answer file done again with the
# same kinds changes it); else it is stale and the row stays disputed, to be read again. The id
# is made before the answer is applied (from the file's hash and the guideline's number or the
# rule's wording): a new edition, or a rule that now reads the row otherwise, makes the answer
# stale by itself.
SETTLED_FILE = lf.SETTLED_FILE  # in AI_FOLDER
SETTLED_VERDICTS = ("text", "second", "both", "neither", "not_a_row", "undecided")
SETTLED_CHOICES = ("text", "second", "both", "neither")
SETTLED_FIELDS = (("wording", "text"), ("strength", "strength"), ("level", "level"))
SETTLED_SOURCE = "page"  # a row's `source` where the page gave it another reading's text or grade
SECOND_GRADE = ("second_strength", "second_level")  # the other reading's grade, beside second_text


def _settled_row(row, answer, family):
    """(row, fault) of a disputed row and an answer that holds for it, its verdict `second` or
    `neither`: the row with each field as `answer` says, or None and why not."""
    fields, correct = answer.get("fields") or {}, answer.get("correct") or {}
    default = "second" if answer["verdict"] == "second" else "text"
    new, changed = dict(row), []
    for field, key in SETTLED_FIELDS:
        given = " ".join(str(correct.get(key) or "").split())
        choice = fields.get(field, default)
        if given:
            value = given
        elif choice in ("text", "both"):
            continue
        elif choice == "neither":
            return None, "%s: neither, and no correct %s" % (field, key)
        elif not row.get("second_text"):
            return None, "%s: second, and no second reading" % field
        elif field == "wording":
            value = " ".join(row["second_text"].split())
        else:
            value = row.get(SECOND_GRADE[0] if field == "strength" else SECOND_GRADE[1])
        if value != row.get(key):
            new[key] = value
            changed.append(field)
    if not new.get("text"):
        return None, "no wording"
    if changed and "wording" not in changed and family == "graded":
        new["text"] = second_body(new["text"], family)[0]  # the marker it ends in was the other
    if changed:
        new["source"] = SETTLED_SOURCE
    return new, None


def apply_settled(rows, answers, family=None):
    """(rows, report) of a document's rows (dicts as the index has them: id, page, text,
    strength, level, source, confirmed, and disputed, second_text and SECOND_GRADE where a row
    has them) and the settled answers for that document (`read_settled`; those of other
    documents are not looked at). Where an answer holds (the row's id, and its disputed kinds
    the answer's, in any order): `text` or `both`, the row as it is; `second` or `neither`, the
    row with each field as the answer says (`_settled_row`; its source then SETTLED_SOURCE
    where a field changed); either way confirmed, its `disputed` and `second_text` gone. A
    `not_a_row` leaves the row out. An `undecided` changes nothing; nor does a stale answer (the
    row's kinds now other, its other reading not the one of the answer's `second_sha`, or the
    row no longer there) or a faulty one (a field it asks for that
    neither it nor the row gives). SECOND_GRADE is taken off every row. Nothing else of a row
    changes, and the rows given are left as they were.

    report: {applied: [pages], dropped: [pages], undecided: [pages], stale: [{id, page, why}],
    faulty: [{id, page, why}]}, each in the rows' order (a row no longer there: no page, after
    the others); no wording."""
    report = {"applied": [], "dropped": [], "undecided": [], "stale": [], "faulty": []}
    out, seen = [], set()
    for given in rows:
        row = {k: v for k, v in given.items() if k not in SECOND_GRADE}
        answer = answers.get(row.get("id"))
        if answer is None:
            out.append(row)
            continue
        seen.add(row["id"])
        page, verdict = row.get("page"), answer.get("verdict")
        why = KINDS["settled"].why_stale(answer, row)
        if verdict == "undecided":
            report["undecided"].append(page)
        elif why:  # the row's kinds now other, or its other reading
            report["stale"].append({"id": row["id"], "page": page, "why": why})
        elif verdict == "not_a_row":
            report["dropped"].append(page)
            continue
        else:
            new, fault = row, None
            if verdict in ("second", "neither"):
                new, fault = _settled_row(given, answer, family)
            if fault:
                report["faulty"].append({"id": row["id"], "page": page, "why": fault})
            else:
                drop = ("disputed", "second_text") + SECOND_GRADE
                row = {k: v for k, v in new.items() if k not in drop}
                row["confirmed"] = 1
                report["applied"].append(page)
        out.append(row)
    for rid, answer in answers.items():
        if rid in seen:
            continue
        if answer.get("verdict") == "undecided":
            report["undecided"].append(None)
        else:
            report["stale"].append({"id": rid, "page": None, "why": "gone"})
    return out, report


# ---------------------------------------------------------------- the families

# Each family's reader: (path, reading) to its rows as the pages give them (the row's form
# above), before `tidy`. `<family>(path)` is the rule's reading whole (`rule_rows`).
PARSERS = {"nice": nice_reader, "graded": graded_reader, "esc": esc_reader, "bts": bts_reader}
# what a family does to its rows once they are tidied: ESC's raised marks are found in the text
# as tidied
AFTER_TIDY = {"esc": esc_marks}
# the files of a family by their names (named after the guideline tag): a pattern or a list
FAMILY_FILES = {"nice": "NICE *.pdf", "esc": "ESC *.pdf", "bts": "BTS *.pdf"}
# the families tried for every PDF, in their place in PARSERS among those its name points to:
# graded, before ESC and BTS for a file whose tag names neither (as since #266, when graded's
# files were "*.pdf")
FALLBACK = ("graded",)


def _patterns(value):
    if not value:
        return []
    return [value] if isinstance(value, str) else list(value)


def row_families(name, tag, parsers=None, family_files=None, fallback=None):
    """The families whose readers read the PDF `name`, in the order they are tried (the first
    that gives rows is kept): a family the guideline tag's first word names ("NICE NG250 2025":
    `nice`), then, in the order of `parsers`, one whose files (`family_files`) match the file's
    name or that is of `fallback`. A family is in `parsers` or it is not tried. By default
    PARSERS, FAMILY_FILES and FALLBACK."""
    parsers = PARSERS if parsers is None else parsers
    family_files = FAMILY_FILES if family_files is None else family_files
    fallback = FALLBACK if fallback is None else fallback
    words = re.findall(r"[a-z0-9]+", str(tag or "").lower())
    first = words[0] if words else None
    low = name.lower()
    named = [f for f in parsers if f == first]
    return named + [
        f
        for f in parsers
        if f not in named
        and (
            f in fallback
            or any(fnmatch.fnmatch(low, p.lower()) for p in _patterns(family_files.get(f)))
        )
    ]


def rule_rows(family, path, reading=None):
    """The rows of a PDF as the rule of `family` reads them alone: its reader's (PARSERS),
    tidied (`tidy`), and what the family does after that (AFTER_TIDY)."""
    reading = _reading(reading)
    rows = tidy(PARSERS[family](path, reading), path, reading)
    after = AFTER_TIDY.get(family)
    return after(rows, path, reading) if after else rows


def nice(path, reading=None):
    """The NICE family's rows of a PDF by rule alone (`rule_rows`)."""
    return rule_rows("nice", path, reading)


def graded(path, reading=None):
    """The graded family's rows of a PDF by rule alone (`rule_rows`)."""
    return rule_rows("graded", path, reading)


def esc(path, reading=None):
    """The ESC family's rows of a PDF by rule alone (`rule_rows`)."""
    return rule_rows("esc", path, reading)


def bts(path, reading=None):
    """The BTS family's rows of a PDF by rule alone (`rule_rows`)."""
    return rule_rows("bts", path, reading)


# ---------------------------------------------------------------- kept model answers (issue #373)
#
# Every answer a model gave that the library folder keeps (AI_FOLDER; guideline text, never in
# this repository) is read here, by its kind. A kind names its file (`library_format`), the
# key a line is found by, the rule by which an answer still holds for what it answered (else it
# is stale and asked again), the problems of its lines and its to-do list:
#
#   kind         file                     key          holds while
#   rows         <file>.ai.jsonl          the document  always: its rows are matched to the
#                (ESC's tables, a generic             rule's by page and wording at each
#                answer or a second reading,           build (`with_ai`); told apart by
#                told apart by their lines)            content (`is_generic`)
#   abbr         _abbrev.ai.jsonl         row          its `text_sha` is `wording_sha` of the
#                                                      row's wording
#   context      _context.ai.jsonl        row          as abbr, and its context is text
#   settled      _settled.jsonl           id           the row is disputed by its `kinds`, and
#                                                      its other reading is the `second_sha`
#                                                      named, where one is
#   cards        _cards.ai.jsonl          key          every row it keeps is among the pair's
#                                                      candidates (the key, `card_key` of
#                                                      evidence_index.py, names the point, the
#                                                      tag and the candidates' wording); a
#                                                      carried row while its `row_sha` is
#                                                      `wording_sha` of the row's wording
#   paraphrases  paraphrases.jsonl        row          its `text_sha` is `words_sha` of the
#                                                      row's wording
#
# The hashes are those the answers were written with, and never change: `wording_sha` (the
# wording with its runs of white space one space, every sign kept) and `words_sha` (the folded
# words alone, as the index compares text; the tester export's). `answers(folder, kind)` gives a
# kind's answers (`Answers`): a mapping of key to answer, with `problems`, `for_row(item)`
# (current, stale or none, with the answer), `done(item)` and `todo(items)`.

CURRENT, STALE, NONE = "current", "stale", "none"


def wording_hash(text):
    """The SHA-256 (hex) of a wording with every run of white space one space, the ends trimmed:
    the card pass's key reads its candidates' wording by it (`card_key`)."""
    return hashlib.sha256(" ".join(str(text).split()).encode("utf-8")).hexdigest()


def wording_sha(text):
    """12 hex that name a row's wording, every sign as read (`wording_hash`): the abbreviation
    and context passes' `text_sha`, the card pass's `row_sha` (a "<" read again as ">" changes
    it), and a settled answer's `second_sha`: an answer holds for the wording it was given."""
    return wording_hash(text)[:12]


def second_sha(text):
    """The short hash of a row's other reading (its `second_text`, "" where it has none) that a
    settled answer may give as `second_sha` (issue #358): `wording_sha` of its wording."""
    return wording_sha(text or "")


def folded_words(text):
    """A text's words as the index compares them: folded (`library_format.fold_text`), letters
    and digits only."""
    return re.findall(r"[^\W_]+", lf.fold_text(text))


def words_sha(text):
    """What a paraphrase line names its row's wording by (`text_sha` of `paraphrases.jsonl`):
    12 hex of the hash of its folded words (`folded_words`), which a sign's or a case's change
    alone does not move."""
    return hashlib.sha256(" ".join(folded_words(text)).encode("utf-8")).hexdigest()[:12]


def _json_lines(path):
    """(number, the line read as JSON, or None where it is not JSON) of each line of a kept
    answer file that is not blank and not a Markdown fence."""
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("```"):
                continue
            try:
                yield n, json.loads(line)
            except ValueError:
                yield n, None


def read_answers(path, key="abbr"):
    """({row id: record}, problems) of a model's answers kept in `path` (a missing file: none):
    JSON lines {"row", "text_sha", key: ...}, a later line for a row winning. A line that is not
    a JSON object, has no row or text_sha, or whose `key` is not what it should be is a problem;
    for the abbreviations, so is a long form of more than 12 words or equal to its short form.
    The abbreviation and context passes' reader (kinds abbr and context)."""
    if not os.path.isfile(path):
        return {}, []
    got, problems = {}, []
    for n, x in _json_lines(path):
        if x is None:
            problems.append("line %d: not JSON" % n)
            continue
        if not isinstance(x, dict) or not x.get("row") or not x.get("text_sha"):
            problems.append("line %d: no row or text_sha" % n)
            continue
        value = x.get(key)
        if key == "abbr":
            if not isinstance(value, dict):
                problems.append("line %d: abbr is not an object" % n)
                continue
            bad = [
                k
                for k, v in value.items()
                if isinstance(v, str)
                and v != "="
                and (len(v.split()) > ABBREV_LONG_WORDS or v.strip() == k)
            ]
            if bad:
                problems.append("line %d: long form of %s" % (n, ", ".join(bad)))
                continue
        elif key == "context" and value is not None and not isinstance(value, str):
            problems.append("line %d: context is not text" % n)
            continue
        got[str(x["row"])] = x
    return got, problems


def read_settled(path):
    """({row id: answer}, problems) of the settled answers kept in `path` (a missing file: none;
    the line's form at `apply_settled`'s section), a later line for a row winning. A line that is
    not a JSON object, has no id, a verdict not of SETTLED_VERDICTS, no kinds (a list of words), a
    `fields` value not of SETTLED_CHOICES, a `correct` that is not an object of text or a
    `second_sha` that is not text is a problem, by its number; never its wording. A faulty line
    for a row also takes back an earlier line for it, which it was written to replace."""
    if not os.path.isfile(path):
        return {}, []
    got, problems = {}, []
    for n, x in _json_lines(path):
        if x is None:
            problems.append("line %d: not JSON" % n)
            continue
        if not isinstance(x, dict) or not x.get("id") or not isinstance(x["id"], str):
            problems.append("line %d: no id" % n)
            continue
        kinds, fields, correct = x.get("kinds"), x.get("fields"), x.get("correct")
        if x.get("verdict") not in SETTLED_VERDICTS:
            why = "verdict %r" % (x.get("verdict"),)
        elif not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) for k in kinds):
            why = "no kinds"
        elif fields is not None and (
            not isinstance(fields, dict)
            or any(fields.get(f) not in SETTLED_CHOICES for f, _ in SETTLED_FIELDS if f in fields)
        ):
            why = "fields"
        elif correct is not None and (
            not isinstance(correct, dict)
            or any(not isinstance(v, (str, type(None))) for v in correct.values())
        ):
            why = "correct"
        elif "second_sha" in x and not isinstance(x["second_sha"], str):
            why = "second_sha"
        else:
            got[x["id"]] = x
            continue
        got.pop(x["id"], None)
        problems.append("line %d: %s" % (n, why))
    return got, problems


CARD_PARAPHRASE_WORDS = 40  # a card pass's paraphrase of more words is not one line


def read_card_answers(path):
    """({key: answer}, problems) of the card pass's answers kept in `path` (a missing file:
    none; issue #310, `docs/card-pass.md`): JSON lines {"key", "subtopic", "point", "tag",
    "keep": [{"row", "row_sha", "paraphrase"}], "note"} (the first pass's lines without the
    pair and `row_sha`), `keep` in the model's order and empty when no candidate governs the
    point; a later line for a key wins, and stands last in the order (evidence_index.py's
    `answers_by_pair` and `settle_pair` read it). A line that is not a JSON object, has no key,
    or whose `keep` is not a list of distinct rows each with a paraphrase of one line (at most
    CARD_PARAPHRASE_WORDS words) is a problem, and its pair is asked again."""
    if not path or not os.path.isfile(path):
        return {}, []
    got, problems = {}, []
    for n, x in _json_lines(path):
        if x is None:
            problems.append("line %d: not JSON" % n)
            continue
        if not isinstance(x, dict) or not x.get("key"):
            problems.append("line %d: no key" % n)
            continue
        keep = x.get("keep")
        why = None
        if not isinstance(keep, list):
            why = "keep is not a list"
        else:
            seen = set()
            for k in keep:
                para = k.get("paraphrase") if isinstance(k, dict) else None
                if not isinstance(k, dict) or not isinstance(k.get("row"), str):
                    why = "a kept row with no id"
                elif not k["row"] or k["row"] in seen:
                    why = "a kept row with no id, or twice"
                elif not isinstance(para, str) or not para.strip() or "\n" in para.strip():
                    why = "row %s: no paraphrase of one line" % k["row"]
                elif len(para.split()) > CARD_PARAPHRASE_WORDS:
                    why = "row %s: paraphrase of more than %d words" % (
                        k["row"],
                        CARD_PARAPHRASE_WORDS,
                    )
                if why:
                    break
                seen.add(k["row"])
        if why:
            problems.append("line %d: %s" % (n, why))
            continue
        got.pop(str(x["key"]), None)  # the latest line last
        got[str(x["key"])] = x
    return got, problems


def read_paraphrases(path):
    """({row id: {"text_sha", "paraphrase"}}, problems) of the tester export's paraphrases kept
    in `path` (a missing file: none; issue #275, `docs/tester-export.md`): JSON lines {"row",
    "text_sha", "paraphrase"}, the paraphrase with its runs of white space one space ("": the
    model found the row is not a recommendation), a later line for a row winning. A line that is
    not a JSON object with a row, a text_sha and a paraphrase that is text is a problem, and
    passed over."""
    if not path or not os.path.isfile(path):
        return {}, []
    out, problems = {}, []
    for n, rec in _json_lines(path):
        if rec is None:
            problems.append("line %d: not JSON" % n)
            continue
        if not isinstance(rec, dict):
            problems.append("line %d: not an object" % n)
            continue
        rid, para = rec.get("row"), " ".join(str(rec.get("paraphrase") or "").split())
        if rid and rec.get("text_sha") and isinstance(rec.get("paraphrase"), str):
            out[str(rid)] = {"text_sha": str(rec["text_sha"]), "paraphrase": para}
        else:
            problems.append("line %d: no row, text_sha or paraphrase" % n)
    return out, problems


class ModelAnswer:
    """A model's rows of one guideline (`<file>.ai.jsonl`, kind rows) as kept: `path`, `text`,
    `generic` (an answer under the generic brief, `is_generic`: a guideline no rule reads, or a
    graded or BTS guideline's second reading; else ESC's tables), and its `rows` and `problems`
    as its form reads them (`generic_rows`, `ai_rows`)."""

    def __init__(self, path):
        self.path = path
        with open(path, encoding="utf-8") as f:
            self.text = f.read()
        self.generic = is_generic(self.text)
        self._read = None

    def _rows(self):
        if self._read is None:
            self._read = (generic_rows if self.generic else ai_rows)(self.text)
        return self._read

    @property
    def rows(self):
        return self._rows()[0]

    @property
    def problems(self):
        return self._rows()[1]


def model_answer(path):
    """The model's rows of a guideline kept in `path` (`ModelAnswer`), None where there is no
    such file."""
    return ModelAnswer(path) if os.path.isfile(path) else None


def read_model_rows(folder):
    """({document: ModelAnswer}, problems) of every guideline's model rows kept in `folder`
    (its AI_FOLDER, sub-folders too), the document named as `ai_file` names it: its path in the
    library folder without its extension ("sub/ESC AF 2024"). The passes' own files ("_" first:
    no library file is named so) are not a guideline's. A file that cannot be read is a problem
    by its name."""
    out, problems = {}, []
    root = os.path.join(folder, AI_FOLDER)
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(AI_SUFFIX) or name.startswith("_"):
                continue
            rel = os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/")
            try:
                out[rel[: -len(AI_SUFFIX)]] = ModelAnswer(os.path.join(base, name))
            except (OSError, ValueError):
                problems.append("%s: the file could not be read" % rel)
    return out, problems


def _stale_rows(answer, document):
    return None  # matched to the rule's rows at each build, never by a hash


def _stale_abbr(answer, row):
    return None if answer.get("text_sha") == wording_sha(row.get("text") or "") else "wording"


def _stale_context(answer, row):
    if answer.get("text_sha") != wording_sha(row.get("text") or ""):
        return "wording"
    return None if isinstance(answer.get("context"), str) else "no context"


def _stale_settled(answer, row):
    now = row.get("disputed") or []
    if not now or sorted(set(now)) != sorted(set(answer.get("kinds") or [])):
        return "kinds"
    if "second_sha" in answer and answer["second_sha"] != second_sha(row.get("second_text")):
        return "second"
    return None


def _stale_card(answer, pair):
    ids = {r["id"] for r in pair["rows"]}
    return None if all(k["row"] in ids for k in answer["keep"]) else "rows"


def _stale_paraphrase(answer, row):
    return None if answer["text_sha"] == words_sha(row["text"]) else "wording"


def _done_abbr(answer, row):
    """An abbreviation answer is done for a row when it holds and gives every abbreviation
    the row asks (`ask`), a regimen's code (`regimen`) not as "=" (issue #336)."""
    given = answer.get("abbr") or {}
    regimen = row.get("regimen") or ()
    return all(a in given and (a not in regimen or given[a] != "=") for a in row.get("ask") or ())


def _done_settled(answer, row):
    return answer.get("verdict") != "undecided"


class Kind:
    """One kind of kept answer: `name`, `file` (in AI_FOLDER; None for the rows, one file a
    guideline), `key` (the field a line is found by), `read(path)` ((answers, problems)),
    `key_of(item)` (the key of what is asked about), `why_stale(answer, item)` (None while the
    answer holds, else why not), `done(answer, item)` (what more than holding a current answer
    needs before it leaves the to-do list) and `asked(item)` (whether an item is asked about
    at all)."""

    def __init__(self, name, file, key, read, key_of, why_stale, done=None, asked=None):
        self.name, self.file, self.key, self.read = name, file, key, read
        self.key_of, self.why_stale = key_of, why_stale
        self.done = done or (lambda answer, item: True)
        self.asked = asked or (lambda item: True)

    def __repr__(self):
        return "Kind(%s)" % self.name


def _row_id(row):
    return row.get("id")


def _document_of(rel):
    return os.path.splitext(str(rel).replace("\\", "/"))[0]


KINDS = {
    k.name: k
    for k in (
        Kind("rows", None, "document", read_model_rows, _document_of, _stale_rows),
        Kind(
            "abbr",
            lf.ABBREV_FILE,
            "row",
            lambda path: read_answers(path, "abbr"),
            _row_id,
            _stale_abbr,
            _done_abbr,
        ),
        Kind(
            "context",
            lf.CONTEXT_FILE,
            "row",
            lambda path: read_answers(path, "context"),
            _row_id,
            _stale_context,
        ),
        Kind(
            "settled",
            lf.SETTLED_FILE,
            "id",
            read_settled,
            _row_id,
            _stale_settled,
            _done_settled,
            lambda row: bool(row.get("disputed")),
        ),
        Kind("cards", lf.CARD_ANSWERS, "key", read_card_answers, lambda p: p["key"], _stale_card),
        Kind(
            "paraphrases",
            lf.PARAPHRASES,
            "row",
            read_paraphrases,
            _row_id,
            _stale_paraphrase,
        ),
    )
}


class Answers(collections.abc.Mapping):
    """A kind's kept answers (`answers`): a mapping of key to answer in the file's order (a
    later line for a key wins), with `kind`, `path` and `problems` (the lines that are not
    answers, by number; never their wording).

    `for_row(item)`: (CURRENT, answer) while the answer for `item` holds, (STALE, answer) when
    it no longer does, (NONE, None) without one. The item is what was asked about: a row (a
    dict with `id` and `text`; for settled also `disputed` and `second_text`), a pair of the
    card pass ({"key", "rows"}: its key and candidates), or a guideline's file (its path in the
    library folder) for the model's rows. `done(item)`: it has a current answer that answers
    all that is asked (the abbreviations a row asks, a settled answer that decides); `todo(items)`:
    the items asked about that are not done, in their order."""

    def __init__(self, kind, by_key=None, problems=(), path=None):
        self.kind = KINDS[kind] if isinstance(kind, str) else kind
        self.by_key = by_key if isinstance(by_key, dict) else dict(by_key or {})
        self.problems = list(problems)
        self.path = path

    def __getitem__(self, key):
        return self.by_key[key]

    def __iter__(self):
        return iter(self.by_key)

    def __len__(self):
        return len(self.by_key)

    def __repr__(self):
        return "Answers(%s, %d, %d problems)" % (self.kind.name, len(self), len(self.problems))

    def for_row(self, item):
        answer = self.by_key.get(self.kind.key_of(item))
        if answer is None:
            return NONE, None
        return (STALE if self.kind.why_stale(answer, item) else CURRENT), answer

    def done(self, item):
        status, answer = self.for_row(item)
        return status == CURRENT and self.kind.done(answer, item)

    def todo(self, items):
        return [x for x in items if self.kind.asked(x) and not self.done(x)]


def as_answers(given, kind):
    """`given` as a kind's `Answers`: as it is when it is one, else a mapping of key to answer
    (as a test or an older caller passes them), None for none."""
    if isinstance(given, Answers):
        return given
    return Answers(kind, given or {})


def answers(folder, kind, path=None):
    """A kind's answers (KINDS) kept in a library folder (`folder`'s AI_FOLDER, the kind's file;
    `path`: that file instead), as `Answers`. A missing file gives none; a file that cannot be
    read gives none and one problem."""
    spec = KINDS[kind]
    if spec.file is None:  # the model's rows: one file a guideline, under the folder
        got, problems = spec.read(folder)
        return Answers(spec, got, problems, os.path.join(folder, AI_FOLDER))
    path = path or os.path.join(folder, AI_FOLDER, spec.file)
    try:
        got, problems = spec.read(path)
    except (OSError, ValueError):
        got, problems = {}, ["the file could not be read"]
    return Answers(spec, got, problems, path)


def card_row_holds(keep, row):
    """Whether a row a card pass's answer kept (`keep`, {"row", "row_sha", "paraphrase"}) is
    still the wording its paraphrase was written from: its `row_sha` is `wording_sha` of the
    row's text (issue #339)."""
    return keep.get("row_sha") == wording_sha(row["text"])


def kept_answers(folder):
    """(kept, problems) of a library folder: the model's answers kept in its AI_FOLDER that a
    guideline's reading takes (`read_guideline`): {"folder", "abbr", "context", "settled"}
    (each the kind's `Answers`, a mapping of row id to answer; the model's rows of each
    document are found by `ai_file` in the folder), and {"abbr", "context", "settled":
    [problem]}; a file that cannot be read gives none and one problem."""
    kept, problems = {"folder": folder}, {}
    for kind in ("abbr", "context", "settled"):
        kept[kind] = answers(folder, kind)
        problems[kind] = kept[kind].problems
    return kept, problems


# ---------------------------------------------------------------- a guideline as the library holds it
#
# Issue #372: `read_guideline` is the one place that makes a guideline's rows as the library
# holds them, its passes in this order: the family (`row_families`), its reader, tidy, the
# model's reading merged (`with_ai`: ESC's, a generic answer alone, or graded and BTS's second
# reading), twins (`mark_twins`), the rows as lines with their ids (`row_pairs`), the disputes
# settled on their page (`settle`), context (`apply_context`) and abbreviations (`expand`).
# The library's build (evidence_index.py) only calls it and packs; the command line shows what
# it gives.

LIBRARY_LIST = "library.json"  # a library folder's list of its documents (evidence_index.py)


def file_sha(path):
    """A document's hash, as the library's header and the rows' ids have it."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def row_pairs(document, sha, rows, family):
    """[(row, line)] of a document's rows (as the parsers and merges give them): each row with
    a text, and its line of the index (`library_format.make_line`: `document`, its place in the
    header, the locator, the text and the row's fields as `library_format.row_fields` makes
    them, with its id from the document's hash `sha`)."""
    out, seen = [], {}
    for row in rows:
        text = " ".join(str(row.get("text") or "").split())
        if not text:
            continue
        number = row.get("number")
        key = lf.row_key(number, text)
        seen[key] = seen.get(key, 0) + 1
        fields = lf.row_fields(row, lf.make_row_id(sha, key, seen[key]), family)
        page = fields["page"]
        locator = " · ".join(
            x
            for x in (
                "p. %s" % page if page else "",
                fields["section"] or "",
                key if number else "",
            )
            if x
        )
        out.append((row, lf.make_line(document, locator, text, fields)))
    return out


def row_lines(document, sha, rows, family):
    """The index's lines of a document's rows (`row_pairs`)."""
    return [line for _, line in row_pairs(document, sha, rows, family)]


def settle(pairs, family, answers, sha):
    """(pairs, report) of a document's rows (`row_pairs`) with the answers settled on the page
    for the document whose hash is `sha` applied (`apply_settled`): a row left out leaves the
    pairs, a settled row's line takes its wording, grade and status; the other reading's grade
    comes from the row. report None where no answer is the document's."""
    mine = {k: v for k, v in answers.items() if k.split(":", 1)[0] == sha}
    if not mine:
        return pairs, None
    rows, by_id = [], {}
    for r, line in pairs:
        one = dict(line[3], text=line[2])
        for k in SECOND_GRADE:
            if k in r:
                one[k] = r[k]
        rows.append(one)
        by_id[line[3]["id"]] = (r, line)
    out, report = apply_settled(rows, mine, family)
    settled = []
    for row in out:
        r, line = by_id[row["id"]]
        text = row.pop("text")
        settled.append((r, [line[0], line[1], text, row]))
    return settled, {k: v for k, v in report.items() if v}


def _abbreviated(path, pairs, kept, reading):
    """Issue #324, for one document's rows (`row_pairs`): its table's sub-heading as `context`
    (`apply_context`) and then its abbreviations written out (`expanded`, `abbr`,
    `unexplained`; `abbreviation_sources`, `expand`), set in each line's fields. Returns
    (sources' entries [(page, source, short, long)], counts {legends, list, text}, abbreviation
    report, context report); a failure raises."""
    rows = []
    for r, line in pairs:
        one = {"id": line[3]["id"], "page": line[3]["page"], "text": line[2]}
        for k in ("heading", "context", "whole"):
            if k in r:
                one[k] = r[k]
        rows.append(one)
    rows, context = apply_context(rows, kept.get("context") or {})
    sources = abbreviation_sources(path, reading=reading)
    rows, report = expand(rows, sources, kept.get("abbr") or {})
    written = {row["id"]: row for row in rows}
    for _, line in pairs:
        row = written[line[3]["id"]]
        for k in lf.ROW_ABBREV:
            if row.get(k):
                line[3][k] = row[k]
    entries = source_entries(sources)
    counts = {
        "legends": sum(1 for _, s, _, _ in entries if s == "legend"),
        "list": sum(1 for _, s, _, _ in entries if s == "list"),
        "text": sum(1 for _, s, _, _ in entries if s == "text"),
    }
    return entries, counts, report, context


def read_guideline(path, tag, kept=None, reading=None, sha=None, document=0):
    """(rows, report) of one document as the library holds it: its rows as the index's lines
    (`library_format.make_line`, [document, locator, text, fields], the fields with their ids),
    after every pass, in this order:

    1. the family: the first of `row_families` (by `tag`, the guideline tag, and the file's
       name) whose reader gives rows; a PDF only. A reader that fails is passed over
       (`rows_error` says which and why).
    2. the family's reader (PARSERS), pages to rows,
    3. tidy (`tidy`, and the family's AFTER_TIDY),
    4. the model's reading merged (`with_ai`, from the document's `ai_file` in the library
       folder): ESC's tables, a generic answer alone (family "ai"), or a graded or BTS
       guideline's second reading, then the rows read in parts disputed (`mark_parts`,
       issue #424),
    5. twins (`mark_twins`),
    6. the disputes settled on their page (`settle`, the answers of `_settled.jsonl`; before the
       abbreviations, which are written for the settled wording),
    7. context (`apply_context`), and
    8. abbreviations (`expand`); a fault in 7 or 8 costs their fields only (`abbrev_error`).

    `kept`: the library folder's kept answers (`kept_answers`; None: none). `reading`: the
    document's Reading (the library's passages share it). `sha`: the document's hash (by
    default the file's, `file_sha`); `document`: its place in the index's header.

    report: what the library's header says of the document's rows, in its order (`rows_error`,
    `rows_ai`, `rows_parts`, `rows_twins`, `rows_settled`, `rows`, `rows_family`, `abbrev`,
    `abbrev_error`, `rows_abbrev`, `rows_context`, each where it applies), and `abbreviations`: the
    database's entries of what the document says its abbreviations stand for, [(document,
    page, source, short, long)]."""
    kept = kept or {}
    reading = _reading(reading)
    name = os.path.basename(path)
    report = {"abbreviations": []}
    # 1-3. the family, its reader, tidy
    family, rows, failed = None, [], None
    if name.lower().endswith(".pdf"):
        for each in row_families(name, tag):
            try:
                found = rule_rows(each, path, reading)
            except Exception as e:  # noqa: BLE001 - a reader's fault costs its rows, not the build
                failed = "%s: %s" % (each, (str(e) or type(e).__name__)[:120])
                continue
            if found:
                family, rows, failed = each, found, None
                break
    if failed:
        report["rows_error"] = failed
    # 4. the model's reading merged
    merged = None
    if kept.get("folder"):
        try:
            ai = ai_file(kept["folder"], os.path.relpath(path, kept["folder"]))
            rows, merged = with_ai(rows, ai, family, reading)
        except (OSError, ValueError, KeyError, TypeError):
            merged = None
    if merged:
        family = family or "ai"
        said = {k: merged[k] for k in ("ai", "agree", "rule_only", "ai_only", "problems")}
        # issue #282: a generic answer held, arrows to check; issue #344: the second reading
        for k in ("held", "arrows", "ai_wording", "ai_past_marker", "rule_only_out", "ai_repeats"):
            if merged.get(k):
                said[k] = merged[k]
        # where rule and model read a different class or level (the second reading: a
        # different grade or wording, by `kinds`): no wording, only the page
        said["disagree"] = [
            {k: d[k] for k in ("page", "kinds", "rule", "ai") if k in d} for d in merged["disagree"]
        ]
        report["rows_ai"] = said
    # 4b. parts (issue #424): one recommendation printed once and read as rows that each repeat
    # its lead-in with one part: disputed, the whole statement their context
    if rows and name.lower().endswith(".pdf"):
        try:
            rows, parts = mark_parts(rows, pdf_pages(path, reading=reading))
        except OSError:
            parts = {}
        if parts:
            report["rows_parts"] = parts
    # 5. twins (issue #348): one recommendation printed twice, its copies different: disputed
    if rows:
        rows, twins = mark_twins(rows, family)
        if twins:
            report["rows_twins"] = twins
    if not rows:
        return [], report
    sha = file_sha(path) if sha is None else sha
    pairs = row_pairs(document, sha, rows, family)
    # 6. the disputes settled on their page (issue #358)
    if kept.get("settled"):
        pairs, done = settle(pairs, family, kept["settled"], sha)
        if done:
            report["rows_settled"] = done
    report["rows"], report["rows_family"] = len(pairs), family
    # 7-8. context and abbreviations (issue #324)
    try:
        entries, report["abbrev"], done, context = _abbreviated(path, pairs, kept, reading)
    except Exception as e:  # noqa: BLE001 - a fault costs the new fields, not the rows
        report["abbrev_error"] = (str(e) or type(e).__name__)[:160]
        for _, line in pairs:
            for k in lf.ROW_ABBREV:
                line[3].pop(k, None)
    else:
        report["rows_abbrev"] = {
            k: done[k] for k in ("rows_with", "rows_whole", "rows_unexplained", "uses", "todo")
        }
        report["rows_abbrev"]["by_source"] = done["by_source"]
        report["rows_abbrev"]["answers"] = done["answers"]
        if context["rows"] or context["differ"] or family in ("esc", "ai"):
            report["rows_context"] = context
        report["abbreviations"] = [(document,) + tuple(e) for e in entries]
    return [line for _, line in pairs], report


# ---------------------------------------------------------------- the command line


def files_of(family, paths):
    """The files named, and the family's files in each folder named, in name order (every PDF
    for a family of FALLBACK)."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            pattern = "*.pdf" if family in FALLBACK else FAMILY_FILES[family]
            out += sorted(glob.glob(os.path.join(p, pattern)))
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


def library_of(path):
    """(folder, tag) of a PDF: the library folder it is in (the nearest folder above it that
    holds AI_FOLDER or LIBRARY_LIST; None when none does) and its guideline tag as the library's
    build gives it (the list's entry for it, else its name where that holds a year)."""
    path = os.path.abspath(path)
    folder, here = None, os.path.dirname(path)
    while True:
        if any(os.path.exists(os.path.join(here, x)) for x in (AI_FOLDER, LIBRARY_LIST)):
            folder = here
            break
        up = os.path.dirname(here)
        if up == here:
            break
        here = up
    told = {}
    if folder and os.path.isfile(os.path.join(folder, LIBRARY_LIST)):
        rel = os.path.relpath(path, folder).replace(os.sep, "/")
        try:
            with open(os.path.join(folder, LIBRARY_LIST), encoding="utf-8") as f:
                for d in json.load(f).get("documents") or []:
                    if isinstance(d, dict) and str(d.get("file") or "").replace(os.sep, "/") == rel:
                        told = d
        except (OSError, ValueError, AttributeError):
            told = {}
    return folder, lf.document_tag(path, told)[1]


def library_table(results):
    """What the library would hold per file as Markdown: results [(file, family, rows or the
    error of the family that last failed)], each row a line's fields with its text."""
    out = [
        "| File | Family | Rows | Pages | Strength | Read by | Disputed |",
        "|---|---|---|---|---|---|---|",
    ]
    none = []
    for f, family, rows in results:
        name = os.path.basename(f)
        if isinstance(rows, str):
            out.append("| %s | error: %s | | | | | |" % (name, rows))
            none.append(name)
            continue
        if not rows:
            none.append(name)
        strengths = collections.Counter(r.get("strength") for r in rows)
        sources = collections.Counter(r.get("source") for r in rows)
        out.append(
            "| %s | %s | %d | %d | %s | %s | %d |"
            % (
                name,
                family or "",
                len(rows),
                len({r["page"] for r in rows}),
                ", ".join("%s %d" % (k, v) for k, v in sorted(strengths.items(), key=str)),
                ", ".join("%s %d" % (k, v) for k, v in sorted(sources.items(), key=str)),
                sum(1 for r in rows if r.get("disputed")),
            )
        )
    out.append("")
    out.append(
        "%d rows from %d files; none from %d%s"
        % (
            sum(len(r[2]) for r in results if not isinstance(r[2], str)),
            len(results),
            len(none),
            (": " + ", ".join(none)) if none else "",
        )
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
    ap.add_argument(
        "--generic",
        action="store_true",
        help="a guideline no rule reads (docs/guideline-ai-pass.md): the pages with a strength "
        "or grade marker, in reading order",
    )
    ap.add_argument("--layout", action="store_true", help="--generic: each page by -layout too")
    ap.add_argument(
        "--window",
        type=int,
        help="--generic: only the lines with a marker, this many lines before each and a few after",
    )
    args = ap.parse_args(argv)
    if args.generic:
        return _read_generic(args)
    _, whole, left, right = esc_views(args.pdf, Reading())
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


def _read_generic(args):
    reading = Reading()
    plain = pdf_pages(args.pdf, reading=reading)
    whole = pdf_pages(args.pdf, layout=True, reading=reading) if args.layout else ()
    pages = _page_list(args.pages, len(plain))
    pages = generic_pass_pages(plain) if pages is None else pages
    text = generic_pass_text(plain, whole, pages, args.window)
    sys.stdout.write(text)
    sys.stderr.write(
        "%d of %d pages (%s), %d characters (about %d tokens)\n"
        % (len(pages), len(plain), _page_spans(pages), len(text), len(text) // 4)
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
    with open(args.ai, encoding="utf-8") as f:
        answer = f.read()
    if is_generic(answer):  # issue #344: a graded or BTS guideline's second reading
        return _merge_second(args, answer)
    reading = Reading()
    plain, whole, left, right = esc_views(args.pdf, reading)
    rule = tidy(esc_rows(plain, whole, left, right), args.pdf, reading)  # as the library has them
    pages = _page_list(args.pages, len(whole))
    if pages is not None:
        rule = [r for r in rule if r["page"] in pages]
    ai, problems = ai_rows(answer)
    agreed = []
    rows, report = merge(rule, tidy(ai, args.pdf, reading), plain, agreed=agreed)
    esc_run_on(rows)  # as `with_ai` does before the figures are compared
    dispute_figures(agreed, report)
    report["problems"] = len(problems)
    print(merge_report(os.path.basename(args.pdf), report, problems))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump({"rows": rows, "report": report}, out, ensure_ascii=False, indent=1)
    return 0


def second_family(name):
    """The family whose rule reads a file for its second reading: `bts` by its name, None for a
    NICE or ESC file (a generic answer for it is held, #331), else `graded`."""
    low = name.lower()
    if any(fnmatch.fnmatch(low, FAMILY_FILES[f].lower()) for f in ("nice", "esc")):
        return None
    return "bts" if fnmatch.fnmatch(low, FAMILY_FILES["bts"].lower()) else "graded"


def second_report(name, report, problems=()):
    """The second reading's merge of one file as Markdown: the counts, then each disagreement
    (page, its kinds, the two grades, the row's first words) and each problem of the answer."""
    out = [
        "%s (%s): %d rule rows, %d read by the model; %d agree (rule+ai; %d in the model's "
        "wording), %d disagree, %d rule only (%d left out), %d model only (%d said twice, %d "
        "marked unsure)"
        % (
            name,
            report["family"],
            report["rule"],
            report["ai"],
            report["agree"],
            report["ai_wording"],
            len(report["disagree"]),
            report["rule_only"],
            report["rule_only_out"],
            report["ai_only"],
            report["ai_repeats"],
            report["ai_unsure"],
        )
    ]
    for d in report["disagree"]:
        out.append(
            "  disputed p. %d (%s): rule %s, model %s: %s"
            % (
                d["page"],
                ", ".join(d["kinds"]),
                " / ".join(x or "-" for x in d["rule"]),
                " / ".join(x or "-" for x in d["ai"]),
                d["text"][:70],
            )
        )
    for p in problems:
        out.append("  problem: %s" % p)
    return "\n".join(out)


def _merge_second(args, answer):
    name = os.path.basename(args.pdf)
    family = second_family(name)
    if family is None:
        print("%s: a NICE or ESC guideline: an answer under the generic brief is held" % name)
        return 1
    reading = Reading()
    rule = rule_rows(family, args.pdf, reading)
    pages = _page_list(args.pages, 10**4)
    if pages is not None:
        rule = [r for r in rule if r["page"] in pages]
    ai, problems = generic_rows(answer)
    rows, report = second_merge(rule, tidy(ai, args.pdf, reading), family, SECOND_RULE_ONLY)
    report["problems"] = len(problems)
    print(second_report(name, report, problems))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump({"rows": rows, "report": report}, out, ensure_ascii=False, indent=1)
    return 0


def main_abbrev_todo(argv):
    ap = argparse.ArgumentParser(
        prog="evidence_rows.py abbrev-todo",
        description="The rows whose abbreviations a model is asked about "
        "(docs/abbreviation-pass.md), as JSON lines.",
    )
    ap.add_argument("db", help="the library's database (_index/library.db)")
    ap.add_argument("--answers", help="the answers so far (default: _rows/%s)" % ABBREV_FILE)
    ap.add_argument("--tag", action="append", help="only this guideline (repeatable)")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    path = args.answers or _beside_index(args.db, ABBREV_FILE)
    for item in abbrev_todo(args.db, answers(None, "abbr", path), args.tag, args.limit):
        sys.stdout.write(json.dumps(item, ensure_ascii=False) + "\n")
    return 0


def _beside_index(db, name, pdf=None):
    """`_rows/<name>` of the library folder: the nearest folder above the guideline's PDF that
    holds `_rows/` (a database built elsewhere with `--out`; issue #336), else the folder whose
    `_index/` holds the database."""
    if pdf:
        here = os.path.dirname(os.path.abspath(pdf))
        while True:
            if os.path.isdir(os.path.join(here, AI_FOLDER)):
                return os.path.join(here, AI_FOLDER, name)
            up = os.path.dirname(here)
            if up == here:
                break
            here = up
    folder = os.path.dirname(os.path.dirname(os.path.abspath(db)))
    return os.path.join(folder, AI_FOLDER, name)


def main_context_todo(argv):
    ap = argparse.ArgumentParser(
        prog="evidence_rows.py context-todo",
        description="The pages and rows of an ESC guideline for the context pass "
        "(docs/abbreviation-pass.md).",
    )
    ap.add_argument("db", help="the library's database (_index/library.db)")
    ap.add_argument("pdf")
    ap.add_argument("--pages", help='only these pages ("3,7-9")')
    ap.add_argument("--all", action="store_true", help="every table page")
    ap.add_argument("--halves", action="store_true", help="each half of a page too")
    ap.add_argument(
        "--answers",
        help="the answers so far (default: _rows/%s of the library folder that holds the PDF)"
        % CONTEXT_FILE,
    )
    args = ap.parse_args(argv)
    path = args.answers or _beside_index(args.db, CONTEXT_FILE, args.pdf)
    pages = _page_list(args.pages, 10**6) if args.pages else None
    got = answers(None, "context", path)
    text, rows = context_todo(args.db, args.pdf, pages, args.all, args.halves, got)
    sys.stdout.write(text + "\n=== rows ===\n")
    for item in rows:
        sys.stdout.write(json.dumps(item, ensure_ascii=False) + "\n")
    sys.stderr.write("%d rows, %d characters\n" % (len(rows), len(text)))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["abbrev-todo"]:
        return main_abbrev_todo(argv[1:])
    if argv[:1] == ["context-todo"]:
        return main_context_todo(argv[1:])
    if argv[:1] == ["read"]:
        return main_read(argv[1:])
    if argv[:1] == ["merge"]:
        return main_merge(argv[1:])
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog="By default a file is read by the family its guideline tag names, as the "
        "library's build reads it (`read_guideline`); `family` only picks the files of a "
        "folder, and the rule --raw reads them by.",
    )
    ap.add_argument("family", choices=sorted(PARSERS))
    ap.add_argument("paths", nargs="+", help="PDF files, or folders read for the family's files")
    ap.add_argument("--json", help="write the rows themselves here ({file: [row, ...]})")
    ap.add_argument(
        "--raw",
        action="store_true",
        help="the family's rule alone (`rule_rows`), not what the library would hold",
    )
    args = ap.parse_args(argv)
    results = []
    for f in files_of(args.family, args.paths):
        if args.raw:
            try:
                results.append((f, rule_rows(args.family, f)))
            except OSError as e:
                results.append((f, str(e)))
            continue
        folder, tag = library_of(f)
        kept = kept_answers(folder)[0] if folder else None
        try:
            lines, report = read_guideline(f, tag, kept)
        except Exception as e:  # noqa: BLE001 - one file's fault is its row of the table
            results.append((f, None, (str(e) or type(e).__name__)[:160]))
            continue
        rows = [dict(x[3], text=x[2]) for x in lines]
        results.append((f, report.get("rows_family"), rows or report.get("rows_error") or []))
    print(table(args.family, results) if args.raw else library_table(results))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(
                {os.path.basename(r[0]): r[-1] for r in results if not isinstance(r[-1], str)},
                out,
                ensure_ascii=False,
                indent=1,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
