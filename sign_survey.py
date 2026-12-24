#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The comparison and minus signs a PDF prints and its text lacks (issue #823), found from the
glyphs and the drawings of each page and written, one line for each place, to the library
folder's `_rows/_signs.jsonl`, which the library build applies (`evidence_text.py` holds the
form of a line). A maintainer's tool: it needs PyMuPDF and fontTools (`pip install pymupdf
fonttools`), which the build does not.

    python3 sign_survey.py LIBRARY [--again] [--only NAME ...] [--out FILE] [--jobs N]
                                   [--seconds S]

LIBRARY is the folder of PDFs. A file already looked at (its hash is in the lines file) is passed
over; `--again` looks at all and is meant for `--out`, another lines file to compare with. With
`--seconds` it stops after so long and goes on at the next call. Prints counts on one JSON line,
never text.

How a sign is known: its character, where the font gives one; else its glyph's name
("greaterequal", or the number of a publisher's symbol font whose glyphs were read on the page);
"<" or ">" with a bar under it, drawn or set apart, is "at most" or "at least"; or a drawing with
the outline of a sign, or a short rule before an exponent. The place is told by the letters and
figures on both sides on the same line of print, which are looked for in the page's text as the
build reads it. A line is sure only where both sides are found, as often as the page prints the
sign between them, and nothing else stands there; any other is written as not sure, and the build
then marks the place and changes nothing."""

import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import logging
import os
import re
import sys
import time

import evidence_index as ei
import evidence_rows as er
import evidence_text as et

SURVEY_VERSION = 1
SIGNS = {
    "\u2265": "\u2265\u2a7e\u2267\uf0b3",
    "\u2264": "\u2264\u2a7d\u2266\uf0a3",
    ">": ">\uf03e",
    "<": "<\uf03c",
    "\u00b1": "\u00b1\uf0b1",
    "\u2212": "\u2212\uf02d",
}
BY_CHAR = {c: sign for sign, chars in SIGNS.items() for c in chars}
READS_AS = {  # what in the text says the same
    "\u2265": "\u2265\u2a7e\u2267",
    "\u2264": "\u2264\u2a7d\u2266",
    "\u2212": "\u2212-\u2013\u2010\u2011\u2012\u2014\uff0d",
}
BY_NAME = {
    "greaterequal": "\u2265",
    "lessequal": "\u2264",
    "plusminus": "\u00b1",
    "minus": "\u2212",
    "greater": ">",
    "less": "<",
    "greaterorequalslant": "\u2265",
    "lessorequalslant": "\u2264",
    "uni2265": "\u2265",
    "uni2264": "\u2264",
    "uni2A7E": "\u2265",
    "uni2A7D": "\u2264",
    "uni00B1": "\u00b1",
    "uni2212": "\u2212",
    # the names of the Mathematical Pi fonts
    "H11350": "\u2265",
    "H11349": "\u2264",
    "H11006": "\u00b1",
    "H11002": "\u2212",
    "H11022": ">",
    "H11021": "<",
}
# publishers' symbol fonts that name their glyphs by number alone, read on the page (2026-12-23)
NUMBERED_FONTS = re.compile(r"AdvP4C4E74|AdvMT_SY|AdvP4C9543")
BY_NUMBER = {"C0": "\u2212", "C6": "\u00b1", "C20": "\u2264", "C21": "\u2265"}
# and those that set a sign as another character: what the text layer gives, and the sign
_PI = {"$": "\u2265", "#": "\u2264", ".": ">", ",": "<"}
_BARRED = {"\u2021": "\u2265", "\u00a3": "\u2264"}
BY_FONT = {
    "AdvOT8817665d": dict(_PI, **{"2": "\u2212", "6": "\u00b1"}),
    "AdvP4C9543": {"\u00a1": "\u2212"},
    "AdvP7DED": {"2": "\u2212"},
    "AdvP80675": {"6": "\u00b1"},
    "AdvPS3D56D5": {"$": "\u2265", "#": "\u2264"},
    "AdvPS44A44B": {"K": "\u2212", "G": "\u00b1"},
    "AdvPS586B": {"2": "\u2212", "6": "\u00b1", ".": ">", ",": "<", ">": "\u2265", "<": "\u2264"},
    "AdvPS7DA6": {".": ">", ",": "<"},
    "AdvPS_SSYB": _BARRED,
    "AdvPSSym": _BARRED,
    "AdvPi1": {"+": "\u00b1", "4": ">"},
    "MathematicalPi-One": _PI,
}
# the outlines (`l`ines and `c`urves in turn) of signs that a publisher draws
BY_OUTLINE = (("ccclcclcccllcc", "\u2265"), ("cclcccllccclcc", "\u2264"))
SIDE = 12  # letters and figures compared on each side
LEAST = 6  # of them on both sides together, for a place to be told
GAP = 14  # points between characters of one line of print, at most

Char = collections.namedtuple("Char", "text sign x0 y0 x1 y1 base size")
Mark = collections.namedtuple("Mark", "sign how before after text")


# ---------------------------------------------------------------- what a page prints


def sign_of(char, glyph, font):
    """The sign a character prints, by its glyph's name where the font gives no character for
    it; None for any other."""
    if char in BY_FONT.get(font, ()):
        return BY_FONT[font][char]
    if char in BY_CHAR:
        return BY_CHAR[char]
    if char.isalnum() and ord(char) < 0x2000:  # two subsets of one name can share a number
        return None
    if glyph in BY_NAME:
        return BY_NAME[glyph]
    return BY_NUMBER.get(glyph) if NUMBERED_FONTS.search(font or "") else None


def _letters(text):
    return "".join(c for c in er_ligatures(text) if c.isalnum())


def er_ligatures(text):
    return "".join(er.LIGATURES.get(c, c) for c in text)


def _around(chars, x0, x1, base, size, me=None):
    """The letters and figures before and after a place, on its line of print."""
    line = [c for c in chars if c is not me and abs(c.base - base) < 0.45 * size]
    before, edge = "", x0
    for c in sorted((c for c in line if c.x0 < x0 and c.x1 < x1), key=lambda c: -c.x0):
        if edge - c.x1 > GAP or len(before) >= SIDE:
            break
        before, edge = _letters(c.text) + before, c.x0
    after, edge = "", x1
    for c in sorted((c for c in line if c.x0 >= x0 and c.x1 > x1), key=lambda c: c.x0):
        if c.x0 - edge > GAP or len(after) >= SIDE:
            break
        after, edge = after + _letters(c.text), c.x1
    return before[-SIDE:], after[:SIDE]


def page_marks(chars, drawings=()):
    """The signs a page prints ([Mark]), from its characters ([Char]) and drawings ([(outline,
    x0, y0, x1, y1)], the outline its lines and curves in turn, "l" and "c", "r" a rectangle)."""
    rows = collections.defaultdict(list)
    for c in chars:
        rows[int(c.base // 6)].append(c)

    def near(base):
        at = int(base // 6)
        return [c for k in (at - 2, at - 1, at, at + 1, at + 2) for c in rows.get(k, ())]

    out, bars = [], set()
    rules = [d for d in drawings if d[4] - d[2] < 1.1 and 2 <= d[3] - d[1] <= 11]
    for c in chars:
        if c.sign not in ("<", ">"):
            continue
        middle, width = (c.x0 + c.x1) / 2, c.x1 - c.x0
        for d in rules:
            low = d[2] - (c.base - 0.12 * c.size)
            if abs((d[1] + d[3]) / 2 - middle) < 0.35 * width and -1.5 <= low <= 0.35 * c.size:
                bars.add(c)
        for o in near(c.base):
            if abs(o.base - c.base) > 0.45 * c.size:
                continue
            under = abs((o.x0 + o.x1) / 2 - middle) < 0.35 * width
            if o is not c and under and o.text[:1] in ("_", "\u2212", "\u2013", "\u00af", "-"):
                bars.update((c, o))
    for c in chars:
        if not c.sign or (c in bars and c.sign not in ("<", ">")):
            continue
        sign, how = c.sign, "glyph"
        if c in bars:
            sign, how = {"<": "\u2264", ">": "\u2265"}[sign], "composed"
        before, after = _around(near(c.base), c.x0, c.x1, c.base, c.size, c)
        out.append(Mark(sign, how, before, after, c.text))
    for outline, x0, y0, x1, y1 in drawings:
        if not (1.5 <= x1 - x0 <= 10 and y1 - y0 <= 9.5):
            continue
        sign = next((s for shape, s in BY_OUTLINE if outline.startswith(shape)), None)
        rule = y1 - y0 < 1.1 and x1 - x0 <= 6
        if not sign and not rule:
            continue
        middle = (y0 + y1) / 2
        beside = [
            c
            for c in near(y1)
            if c.text.strip()
            and c.y0 <= middle <= c.y1
            and (0 <= x0 - c.x1 < 8 or 0 <= c.x0 - x1 < 8)
        ]
        if not beside:
            continue
        base = collections.Counter(round(c.base, 1) for c in beside).most_common(1)[0][0]
        before, after = _around(near(base), x0, x1, base, beside[0].size)
        if rule:  # "m" and a rule before a small 2: an exponent's minus sign, and no other rule
            if not (re.search(r"[A-Za-z]$", before) and re.match(r"[1-3](?!\d)", after)):
                continue
            if min(abs(x0 - c.x1) for c in beside) > 1.5:
                continue
            sign = "\u2212"
        out.append(Mark(sign, "drawn", before, after, ""))
    return out


# ---------------------------------------------------------------- its place in the text


def lines_of(marks, text, page, sha):
    """The lines of `_signs.jsonl` for a page: `marks`, against its `text` as the build reads it
    (white space or not). A sign the text has gives none."""
    flat = et.flat(text)[0]
    plain, at = "", []
    for i, c in enumerate(flat):
        for x in er.LIGATURES.get(c, c):
            if x.isalnum():
                plain += x
                at.append(i)
    out, groups = [], collections.Counter((m.sign, m.before, m.after) for m in marks)
    how = {(m.sign, m.before, m.after): m for m in marks}

    def line(before, reads, sign, after, sure, mark, times=1):
        told = {"sha": sha, "page": page, "before": before, "reads": reads, "sign": sign}
        told.update(after=after, sure=sure, how=mark.how)
        if times > 1:
            told["times"] = times
        out.append(told)

    for (sign, before, after), n in groups.items():
        mark = how[sign, before, after]
        if len(before) + len(after) < LEAST:
            continue
        found = [p + len(before) for p in et._all(plain, before + after)]
        # a sign set as a letter or figure ("2" for a minus) stands among those compared
        core = mark.text if mark.text.isalnum() else ""
        wide = [p + len(before) for p in et._all(plain, before + core + after)] if core else []
        if core and before and after and not found:
            found = wide
        else:
            core = ""
        if not found or not before or not after:
            if sign in "\u2265\u2264" and not _said(flat, sign):
                line(before, "", sign, after, False, mark)
            continue
        lack, same = [], READS_AS.get(sign, sign)
        for p in found:
            start, end = at[p - 1] + 1, at[p + len(core)]
            if not any(c in same for c in flat[start:end]):
                lack.append((start, end))
        if len(found) - len(lack) >= n or not lack:
            continue
        reads = [_replaced(flat[s:e], mark) for s, e in lack]
        sure = len(lack) == len(found) and len(found) <= n and None not in reads
        for (start, end), what in zip(lack, reads):
            s = start + flat[start:end].find(what) if what else end
            e = s + len(what or "")
            b, a, times = _context(flat, s, e)
            # a minus that belongs to a figure or an exponent: any other is a dash of the text
            told = sure and (sign != "\u2212" or a[:1].isdigit() or bool(what))
            line(b, flat[s:e], sign, a, told, mark, times)
    seen, kept = set(), []
    for told in out:
        key = json.dumps(told, sort_keys=True)
        if key not in seen:
            seen.add(key)
            kept.append(told)
    return kept


def _said(flat, sign):
    return any(c in flat for c in READS_AS.get(sign, sign))


ODD_RE = re.compile("[%s\ue000-\uf8ff]" % et.LOST)
STRONG = set("\u2264\u2265<>\u00b1=\u00d7")


def _replaced(between, mark):
    """What of the characters between a sign's two sides the sign takes the place of: the lost
    or unmapped one, the "<" whose bar stands apart, the character its font gives; "" when the
    sign is simply not there; None when it cannot be told."""
    if mark.how == "composed":
        shape = ">" if mark.sign == "\u2265" else "<"
        m = re.search(shape + r"[_\u2212\u2013\u00af-]?", between)
        if m and not STRONG & (set(between) - set(m.group(0))):
            return m.group(0)
    odd = ODD_RE.findall(between)
    if len(odd) > 1 or STRONG & set(between):
        return None
    if odd:
        return odd[0]
    if mark.text and mark.text in between:
        return mark.text if between.count(mark.text) == 1 else None
    return ""


def _context(flat, start, end):
    """(before, after, times) of a place: as much of the page as tells it from any other."""
    for n in (12, 20, 32, 48, 80):
        before, after = flat[max(0, start - n) : start], flat[end : end + n]
        times = len(et._all(flat, before + flat[start:end] + after))
        if times == 1:
            break
    return before, after, times


# ---------------------------------------------------------------- reading a PDF with PyMuPDF


def _glyph_names(document, page, seen):
    """{(font's name, glyph's number): its name} of the fonts a page uses."""
    from fontTools.cffLib import CFFFontSet
    from fontTools.ttLib import TTFont

    for font in page.get_fonts(full=True):
        if font[0] in seen["read"]:
            continue
        seen["read"].add(font[0])
        name = er._font_family(font[3])
        try:
            data = document.extract_font(font[0])
            if data[1] == "cff":
                whole = CFFFontSet()
                whole.decompile(io.BytesIO(data[3]), None)
                order = whole[0].charset
            else:
                order = TTFont(io.BytesIO(data[3])).getGlyphOrder()
        except Exception:  # noqa: BLE001 - a broken font names nothing; the rest is read
            continue
        for number, glyph in enumerate(order):
            old = seen["names"].setdefault((name, number), glyph)
            if old != glyph:  # two subsets under one name: the glyph is not told
                seen["names"][name, number] = None
    return seen["names"]


def read_page(document, page, seen):
    """([Char], [drawing]) of a PyMuPDF page."""
    names, chars = _glyph_names(document, page, seen), []
    for span in page.get_texttrace():
        if abs(span["dir"][0] - 1) > 0.01:  # turned text is left
            continue
        font = er._font_family(span["font"])
        for code, glyph, origin, box in span["chars"]:
            char = chr(code) if code > 0 else et.LOST
            sign = sign_of(char, names.get((font, glyph)), font)
            chars.append(Char(char, sign, box[0], box[1], box[2], box[3], origin[1], span["size"]))
    drawings = []
    for d in page.get_drawings():
        outline = "".join("r" if i[0] in ("re", "qu") else i[0][0] for i in d["items"][:20])
        r = d["rect"]
        drawings.append((outline, r.x0, r.y0, r.x1, r.y1))
    return chars, drawings


def survey_file(path):
    """(lines, error) of one PDF."""
    import pymupdf

    logging.getLogger("fontTools").setLevel(logging.ERROR)
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        with open(path, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()[:16]
        texts = collections.defaultdict(list)
        for page, _, para in ei.document_blocks(path, module=er, reading=er.Reading()):
            texts[page].append(para)
        out, seen = [], {"read": set(), "names": {}}
        with pymupdf.open(path) as document:
            for n, page in enumerate(document, 1):
                if n in texts:
                    marks = page_marks(*read_page(document, page, seen))
                    out += lines_of(marks, "\n".join(texts[n]), n, sha)
        return [{"sha": sha, "surveyed": SURVEY_VERSION}] + out, None
    except Exception as e:  # noqa: BLE001 - one unreadable file does not end the survey
        return [], "%s: %s" % (type(e).__name__, str(e)[:120])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library")
    ap.add_argument("--again", action="store_true", help="files already looked at too")
    ap.add_argument("--only", action="append", default=[], help="files whose name holds this")
    ap.add_argument("--out", help="default: _rows/%s of the library" % et.SIGNS_FILE)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--seconds", type=float, help="start no file after so long")
    args = ap.parse_args(argv)
    try:
        import fontTools  # noqa: F401 - asked for here so that its absence is one clear line
        import pymupdf  # noqa: F401 - the same
    except ImportError as e:
        print(json.dumps({"ok": False, "error": "%s: pip install pymupdf fonttools" % e}))
        return 1
    rows = os.path.join(args.library, ei.lf.AI_FOLDER)
    out = args.out or os.path.join(rows, et.SIGNS_FILE)
    known = set()
    for folder in {rows, os.path.dirname(os.path.abspath(out))}:
        if not args.again or folder != rows:
            known |= et.kept_lines(folder)[0]["surveyed"]
    began, said = time.time(), collections.Counter()
    failed, tasks = [], []
    for rel in ei.library_files(args.library):
        path = os.path.join(args.library, rel)
        wanted = not args.only or any(x.casefold() in rel.casefold() for x in args.only)
        if rel.lower().endswith(".pdf") and wanted and ei.file_sha(path) not in known:
            tasks.append(path)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    said["to_look_at"] = len(tasks)
    with concurrent.futures.ProcessPoolExecutor(max(1, args.jobs)) as pool:
        waiting, left = {}, iter(tasks)
        while True:
            for path in left:
                if args.seconds and time.time() - began > args.seconds:
                    break
                waiting[pool.submit(survey_file, path)] = path
                if len(waiting) >= 2 * args.jobs:
                    break
            if not waiting:
                break
            done = concurrent.futures.wait(waiting, return_when="FIRST_COMPLETED")[0]
            for job in done:
                path = waiting.pop(job)
                lines, error = job.result()
                if error:
                    failed.append({"document": os.path.basename(path), "why": error})
                    continue
                with open(out, "a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
                said["looked_at"] += 1
                said["sure"] += sum(1 for x in lines if x.get("sure"))
                said["not_sure"] += sum(1 for x in lines if x.get("sure") is False)
    said["left"] = said["to_look_at"] - said["looked_at"] - len(failed)
    print(json.dumps(dict({"ok": True}, **said, failed=failed), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
