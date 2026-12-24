# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""A library page's text made whole (issue #823): what `evidence_index.py library` does to a
document's paragraphs between reading and indexing them, with what the library folder keeps on
them. Loaded from beside `evidence_index.py`; without it the build does none of this and its
summary says so (`text_note`). Standard library only, and it imports neither script.

Signs (`_rows/_signs.jsonl`). Comparison and minus signs vanish, or read as another character,
where a PDF's font names no character for them or the sign is drawn. `sign_survey.py` finds them
from the PDF's glyphs and drawings and writes one line for each place:

    {"sha": the file's hash (16 characters), "page": 12, "before": "agedover", "reads": "",
     "sign": "\u2265", "after": "65are", "sure": true, "how": "drawn"}

`before`, `reads` and `after` are the page's own text without white space, so that a line cut
elsewhere still matches; `times` (default 1) is how often the three stand together on the page. A
sure line changes the text where they stand so often and no other number of times. A line that is
not sure changes no sign: the place is marked LOST (as a lost character is), or, where the text
around it is not found, the page gets a note (`SIGNS_NOTE`) that marks the figure. A row of the
guideline gets the sure signs too and keeps its id, by which its answers are kept. A line whose
file changed (`sha`) does nothing. {"sha": ..., "surveyed": 1} says that a file was looked at.

Corrections (`_rows/_corrections.jsonl`, and found here). An erratum printed at the end of a PDF
changes an earlier page. `find_corrections` reads the notices it can place (by the page, table,
figure or recommendation they name) and each named page gets a passage of its own,
"p. 14 \u00b7 Correction printed on p. 39". A notice it finds and cannot place is in the summary, for
a person to add as a line:

    {"sha": ..., "from_page": 39, "page": 14, "what": "Table 1: ... , not ..."}

(`page` null: read, and no page's text is changed by it). A document with a line is told by its
lines alone: a person has read its notices.

Missing text. `missing_text` compares each page's paragraphs as the PDF gives them with what was
indexed, and names the pages where running text is gone.

Both files hold guideline text or say what a guideline says: they stay in the library folder."""

import json
import os
import re

LOST = "\ufffd"
SIGNS_FILE = "_signs.jsonl"
CORRECTIONS_FILE = "_corrections.jsonl"
KEPT_FILES = (SIGNS_FILE, CORRECTIONS_FILE)
CORRECTION_NOTE = "Correction printed on p. %d"
SIGNS_NOTE = "Signs to read on the page itself"


# ---------------------------------------------------------------- what the folder keeps


def kept_lines(folder):
    """({"signs": {sha: [line]}, "corrections": {sha: [line]}, "surveyed": {sha}}, [problem]) of
    a library's `_rows` folder. A faulty line is left out and counted among the problems by its
    number, never by its words."""
    out, problems = {"signs": {}, "corrections": {}, "surveyed": set()}, []
    for name, kind in ((SIGNS_FILE, "signs"), (CORRECTIONS_FILE, "corrections")):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            for n, raw in enumerate(f, 1):
                if not raw.strip():
                    continue
                try:
                    line = json.loads(raw)
                    if kind == "signs" and line.get("surveyed"):
                        out["surveyed"].add(str(line["sha"]))
                        continue
                    if not (_good_sign(line) if kind == "signs" else _good_correction(line)):
                        raise ValueError
                except (ValueError, KeyError, TypeError, AttributeError):
                    problems.append("%s line %d is not as evidence_text.py asks" % (name, n))
                    continue
                out[kind].setdefault(line["sha"], []).append(line)
    return out, problems


def _good_sign(r):
    words = all(isinstance(r[k], str) for k in ("sha", "before", "reads", "sign", "after"))
    return words and isinstance(r["page"], int) and isinstance(r["sure"], bool)


def _good_correction(r):
    page = r["page"] is None or isinstance(r["page"], int)
    return page and isinstance(r["from_page"], int) and isinstance(r["what"], str) and r["sha"]


# ---------------------------------------------------------------- signs

# how much of `before` and `after` is looked for, in turn: a page read again may have lost or
# gained a paragraph beside the place
CONTEXTS = ((99, 99), (12, 12), (8, 8), (16, 3), (3, 16), (12, 1), (1, 12))
LEAST = 12  # characters of the page a shortened context holds at least
LEAST_WHOLE = 5  # and a whole one


CONTROL_RE = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f]")


def flat(text):
    """`text` without its white space, and where each character stands in it."""
    at = [i for i, c in enumerate(text) if not c.isspace()]
    return "".join(text[i] for i in at), at


def _all(text, part):
    out, at = [], text.find(part)
    while at >= 0:
        out.append(at)
        at = text.find(part, at + 1)
    return out


def places(text, line, least=LEAST, repeats=False):
    """[(start, end)] in the flat `text` of what `line` says is read there: by its whole context,
    which must stand there `times` times, else by a shorter one that stands there once.
    `repeats`: any number of times (a row prints its page's words again)."""
    before, reads, after = line["before"], line["reads"], line["after"]
    for n, (kb, ka) in enumerate(CONTEXTS):
        b, a = before[-kb:], after[:ka]
        key = b + reads + a
        if len(key) < (LEAST_WHOLE if not n and not repeats else least):
            continue
        found = _all(text, key)
        if found and (repeats or len(found) == (line.get("times", 1) if not n else 1)):
            return [(p + len(b), p + len(b) + len(reads)) for p in found]
        if found and not n:
            return []
    return []


def _reads_right(text, line):
    key = line["before"][-8:] + line["sign"] + line["after"][:8]
    return bool(line["sign"]) and key in text


def _write(text, edits, at=None):
    """`text` with `edits` {(start, end) of its flat text: sign} done; an insertion stands right
    before the character it belongs to, and where nothing takes a character's place no second
    space is left."""
    at = flat(text)[1] if at is None else at
    chars, last = list(text), -1
    for (start, end), sign in sorted(edits.items()):
        if start < last or start == end == last:
            continue
        last = end
        if start == end:
            if start < len(at):
                chars[at[start]] = sign + chars[at[start]]
            else:
                chars.append(sign)
            continue
        chars[at[start]] = sign
        for p in range(start + 1, end):
            chars[at[p]] = ""
        if at[end - 1] + 1 < len(text) and text[at[end - 1] + 1].isspace():
            left = at[start] - 1
            if (not sign or end - start > 1) and (left < 0 or text[left].isspace()):
                chars[at[end - 1] + 1] = "" if not sign else chars[at[end - 1] + 1]
    return re.sub(r"  +", " ", "".join(chars)) if edits else text


def mend_blocks(blocks, lines):
    """(blocks, counts, [(page, note)]) of a document's [(page, heading, paragraph)] with its
    sign lines done. `counts`: `mended`, `right` (the text reads the sign already), `marked` and
    `noted` (not sure: marked in place, or in the page's note), `left` (a sure line whose place
    is not told by its text: noted too)."""
    by_page, counts, notes = {}, {}, {}
    for r in lines:
        by_page.setdefault(r["page"], []).append(r)
    out = list(blocks)

    def count(what, n=1):
        counts[what] = counts.get(what, 0) + n

    for page, mine in sorted(by_page.items()):
        own = [i for i, b in enumerate(out) if b[0] == page]
        # the page as one text; a paragraph ends where the next begins, whatever parts them
        whole = "\n".join(out[i][2] for i in own)
        text, _ = flat(whole)
        edits = {}
        for r in mine:
            found = places(text, r)
            if r["sure"]:
                for where in found:
                    edits[where] = r["sign"]
                if found:
                    count("mended", len(found))
                elif _reads_right(text, r):
                    count("right")
                elif r["sign"]:
                    count("left")
                    notes.setdefault(page, []).append(r)
            elif len(found) == 1:
                start, end = found[0]
                near = text[max(0, start - 1) : end + 1]
                if LOST not in near:
                    edits.setdefault((end, end), LOST)
                count("marked")
            elif not _reads_right(text, r):
                count("noted")
                notes.setdefault(page, []).append(r)
        if edits:
            done = _write(whole, edits).split("\n")
            for i, para in zip(own, done):
                out[i] = (page, out[i][1], para.strip())
    return out, counts, [(p, signs_note(rs)) for p, rs in sorted(notes.items())]


def signs_note(lines):
    said = []
    for r in lines:
        one = "\u201c%s %s%s\u201d (perhaps %s)" % (
            r["before"][-20:],
            LOST,
            r["after"][:16],
            r["sign"],
        )
        if one not in said:
            said.append(one)
    return (
        "The page prints a sign that this library's text may lack, or have elsewhere. Write no "
        "cut-off from these places without reading the page: " + "; ".join(said) + "."
    )


ROW_CONTEXT = 12
ROW_TEXTS = ("expanded", "context", "second_text")


def mend_rows(rows, lines):
    """How many of a document's row lines ([n, locator, text, fields]) the sure sign lines
    changed: a sign of the row's page or one beside it, where the words around it stand in the row.
    The id stays: it names the row its answers were kept for, not its present wording."""
    sure, changed = {}, 0
    for r in lines:
        if r["sure"]:
            sure.setdefault(r["page"], []).append(r)
    every = _told_alike([r for rs in sure.values() for r in rs])
    for row in rows:
        page = row[3].get("page")
        mine = [r for p in (page, (page or 0) + 1, (page or 0) - 1) for r in sure.get(p, ())]
        new = [
            _mend_row_text(t, mine, every) for t in [row[2]] + [row[3].get(k) for k in ROW_TEXTS]
        ]
        if new != [row[2]] + [row[3].get(k) for k in ROW_TEXTS]:
            changed += 1
            row[2] = new[0]
            for k, v in zip(ROW_TEXTS, new[1:]):
                if v is not None:
                    row[3][k] = v
    return changed


def _told_alike(lines):
    """The lines with a whole context of ROW_CONTEXT characters on both sides, where every line
    of the document with that context gives the same sign: they hold on any page of it."""
    signs = {}
    for r in lines:
        b, a = r["before"][-ROW_CONTEXT:], r["after"][:ROW_CONTEXT]
        if len(b) == len(a) == ROW_CONTEXT:
            signs.setdefault((b, r["reads"], a), set()).add(r["sign"])
    return [
        {"before": b, "reads": k, "after": a, "sign": next(iter(s))}
        for (b, k, a), s in signs.items()
        if len(s) == 1
    ]


def _mend_row_text(text, lines, every=()):
    if not isinstance(text, str) or not (lines or every):
        return text
    # a row keeps its lost characters as the font gave them; the page's text has the mark
    bare, at = flat(CONTROL_RE.sub(LOST, text))
    edits = {}
    for r in lines:
        for where in places(bare, r, repeats=True):
            edits.setdefault(where, r["sign"])
    for r in every:
        key = r["before"] + r["reads"] + r["after"]
        for p in _all(bare, key):
            start = p + ROW_CONTEXT
            edits.setdefault((start, start + len(r["reads"])), r["sign"])
    return _write(text, edits, at)


# ---------------------------------------------------------------- corrections

# How a notice opens: the journals' own headings. "Erratum in:" and "[erratum appears in" are a
# reference's, and "correction" alone is any word.
NOTICE_RE = re.compile(
    r"(?:\b(?:Corrigend(?:um|a)|CORRIGENDUM|CORRIGENDA|corrigend(?:um|a)|Erratum|ERRATUM|Errata|ERRATA)"
    r"(?!\s+(?:in|appears|published)\b)"
    r"|\bCorrection notice\b|\bCorrections? (?:added|made) on\b|(?<!: )\bCorrection(?::|\s+to:)"
    r"|\bCorrection \([A-Z][a-z]+ \d{4}\)"
    r"|\b(?:In|We) (?:recommendation [\d.]+ we (?:clarified|corrected)|made a correction))"
)
TARGET_RE = re.compile(
    r"\b(Tables?|Fig(?:ure)?s?\.?|Box(?:es)?|Recommendations?|Practice Points?|Statements?)\s+"
    r"((?:[A-Z]?\d+(?:\.\d+)*[a-z]?)(?:(?:,\s*|\s+and\s+|\s*&\s*)[A-Z]?\d+(?:\.\d+)*(?![\d%]))*)",
    re.I,
)
PAGES_RE = re.compile(r"\b(?:pages?|pp?\.)\s+([A-Z]?\d+(?:(?:,\s*|\s+and\s+)[A-Z]?\d+)*)")
PUBLISHED_RE = re.compile(r"\b(?:article|guidelines?|version|publi\w+|doi|recommendation)\b", re.I)
NOTICE_LONGEST = 6000  # characters of a notice read
SAID_LONGEST = 700  # characters a page's passage gives of it
EXCERPT_BEFORE = 200


def _kind(word):
    word = word.lower().rstrip(".")
    for k in ("table", "fig", "box", "recommendation", "practice point", "statement"):
        if word.startswith(k):
            return k
    return word


def printed_pages(pages):
    """{number printed at a page's edge: the PDF's page} where most pages print one that runs
    with the PDF's pages (a journal's "S86" is the PDF's 14)."""
    seen = {}
    for n, page in enumerate(pages, 1):
        lines = [x.strip() for x in page.splitlines() if x.strip()]
        for line in set(lines[:3] + lines[-3:]):
            for m in re.finditer(r"(?<![\w.-])([A-Z]?)(\d{1,5})(?![\w.-])", line):
                seen.setdefault((m.group(1), int(m.group(2)) - n), set()).add(n)
    if not seen:
        return {}
    (letter, off), on = max(seen.items(), key=lambda x: len(x[1]))
    if len(on) * 2 < len(pages) or len(on) < 3:
        return {}
    return {"%s%d" % (letter, n + off): n for n in range(1, len(pages) + 1)}


def target_pages(kind, number, blocks, before):
    """The pages before page `before` where the table, figure or recommendation named so has its
    caption or its text: a paragraph or heading that opens with it."""
    word = {"fig": r"Fig(?:ure|\.)?", "recommendation": r"(?:Recommendation\s+)?"}.get(kind)
    word = kind if word is None else word
    lead = re.compile(r"(?:^|[.\s])%s\s*%s(?![\w])(?!\.\d)" % (word, re.escape(number)), re.I)
    opens = re.compile(r"^%s\s*%s(?![\w])(?!\.\d)" % (word, re.escape(number)), re.I)
    caption = re.compile(
        r"(?:^|[.\s])%s\s*%s\s*(?:[.:|]|\s[A-Z])" % (word, re.escape(number)), re.I
    )
    first, second = set(), set()
    for page, heading, para in blocks:
        if page is None or page >= before:
            continue
        if opens.match(para) or (heading and opens.match(heading)):
            first.add(page)
        elif kind != "recommendation" and lead.search(para) and caption.search(para):
            second.add(page)
    found = first or second
    # a table that runs over pages has its caption on each; one named on many is only cited
    return sorted(found) if len(found) <= 4 else []


def notices(blocks):
    """[(page, text)] of the correction notices in a document's paragraphs, each to the end of
    its page and over the pages that go on with it (they open with the same word)."""
    by_page = {}
    for page, _, para in blocks:
        if page is not None:
            by_page.setdefault(page, []).append(para)
    out = []
    for page in sorted(by_page):
        text = " ".join(by_page[page])
        m = NOTICE_RE.search(text)
        # "Correction:" heads a column of insulin doses too: a notice names what was published
        if m and PUBLISHED_RE.search(text[m.start() : m.start() + 600]):
            out.append((page, text[m.start() :][:NOTICE_LONGEST]))
    return out


def find_corrections(blocks, pages=()):
    """([(page, from page, what the notice says of it)], [page of a notice that names no page of
    this document]) of a document's paragraphs. `pages`: the pages as read, for the page numbers
    the journal printed."""
    placed, unplaced, numbers = [], [], None
    for at, text in notices(blocks):
        hits = []
        for m in TARGET_RE.finditer(text):
            for number in re.findall(r"[A-Z]?\d+(?:\.\d+)*[a-z]?", m.group(2)):
                for page in target_pages(_kind(m.group(1)), number, blocks, at):
                    hits.append((m.start(), page))
        for m in PAGES_RE.finditer(text):
            numbers = printed_pages(pages) if numbers is None else numbers
            for number in re.findall(r"[A-Z]?\d+", m.group(1)):
                page = numbers.get(number)
                if page and page < at:
                    hits.append((m.start(), page))
        if not hits:
            unplaced.append(at)
            continue
        starts = sorted({s for s, _ in hits})
        for page in sorted({p for _, p in hits}):
            said = []
            for s in sorted({s for s, p in hits if p == page}):
                after = [x for x in starts if x > s + 40]
                said.append(_excerpt(text, s, after[0] if after else len(text)))
            kept = []
            for one in said:
                if not any(one in k or k in one for k in kept):
                    kept.append(one)
            placed.append((page, at, " \u2026 ".join(kept)[: 2 * SAID_LONGEST]))
    return placed, unplaced


def _excerpt(text, at, end):
    """The sentence that holds `at` and what follows, to the sentence that holds `end`."""
    ends = [m.end() for m in re.finditer(r"[.!?:;\ufffd\u2022]\s+(?=[A-Z\u201c\"\u2018'])", text)]
    start = max([e for e in ends if e <= at] or [0])
    if at - start > EXCERPT_BEFORE:  # no sentence ends near: from the next whole word
        start = text.find(" ", at - EXCERPT_BEFORE) + 1
    stop = max([e for e in ends if e <= end and e > at] or [end])
    return text[start : max(stop, min(at + 160, len(text)))][:SAID_LONGEST].strip()


def correction_passages(blocks, lines, pages=()):
    """([(page, locator, text)], told) of a document: a passage for each page a correction
    changes. `lines`: the folder's own on this file; where there are any, a person has read its
    notices and they alone tell. `told`: {"shown": [[page, from page]], "unplaced": [page]} for
    the summary."""
    found, unplaced = ([], []) if lines else find_corrections(blocks, pages)
    found += [(r["page"], r["from_page"], r["what"]) for r in lines if r["page"]]
    out, told = [], {}
    for page, at, what in sorted(found):
        text = "This page's text is changed by a correction printed on p. %d of the document: %s"
        out.append((page, "p. %d \u00b7 %s" % (page, CORRECTION_NOTE % at), text % (at, what)))
    if found:
        told["shown"] = [list(x) for x in sorted({(p, a) for p, a, _ in found})]
    if unplaced:
        told["unplaced"] = unplaced
    return out, told


# ---------------------------------------------------------------- running text that is missing

WORD_RE = re.compile(r"[^\W\d_\u00aa\u00b2-\u00be]{2,}")
RUN = 4  # words side by side that are looked for
MISSING_WORDS = 10  # a paragraph with fewer is not weighed
MISSING_ROW = 5  # so many words in a row, not found: running text is missing
LISTED_ROW = 80  # and in a paragraph with a reference list's marks
ENTRY_SHARE = 0.02  # of its words
PIECE = 40  # words of it judged at once: a reference has its year or its authors in as many
PLAIN_RE = re.compile(r"(?<![\w.-])(?!(?:et|al|and|van|von|de|der)\b)[a-z]{2,}")
PLAIN_SHARE = 0.6  # of its words in lower case: running text, not a table or a list of names
# what an entry of a reference list ends in, and a sentence that cites it does not
ENTRY_RE = re.compile(
    r"\b(?:19|20)\d{2}[a-z]?[.;,]\s?(?:[A-Z][a-z]{2}[\s;]*)?\d{1,4}\s?[(:]|\bdoi\b|\bPMID\b|https?://"
    r"|\b[A-Z][\w\u2019'-]+,?\s[A-Z]{1,3}(?=[,;.])|\b[A-Z][\w\u2019'-]+,\s(?:[A-Z]\.\s?){1,3}"
    r"|:\s?[A-Z]?\d+\s?[-\u2013\u2014]\s?\d+"
)


def _words(text):
    return [w.casefold() for w in WORD_RE.findall(text)]


def _runs(words):
    return {tuple(words[i : i + RUN]) for i in range(len(words) - RUN + 1)}


def raw_blocks(pages, join=lambda x: x):
    """[(page, None, paragraph)] of pages as the PDF's reading parts them, whatever they are."""
    out = []
    for n, page in enumerate(pages, 1):
        for part in re.split(r"\n\s*\n", page):
            text = join(" ".join(x.strip() for x in part.splitlines() if x.strip()))
            if text:
                out.append((n, None, text))
    return out


def missing_text(blocks, kept):
    """{page: words} of the running text among `blocks` (`raw_blocks` of the pages, their running
    heads taken out and their signs mended as the passages' are) that is in no passage of its
    page or of those beside it, nor whole elsewhere in the document (a passage printed twice is
    indexed once). `kept`: [(page, text)] of the passages' text and of the titles over
    them: a sentence that was taken for a title is missing to a reader of the page. Judged by
    itself, not by the rules that left the text out: words in sentences and none of a reference
    list's marks, forty words at a time."""
    have, everywhere, out = {}, set(), {}
    for page, text in kept:
        runs = _runs(_words(text))
        have.setdefault(page, set()).update(runs)
        everywhere |= runs
    for page, _, text in blocks:
        at = [(m.start(), m.end()) for m in WORD_RE.finditer(text)]
        words = [text[a:b].casefold() for a, b in at]
        if len(words) < MISSING_WORDS:
            continue
        near = [have.get(p, set()) for p in (page - 1, page, page + 1)]
        gone = []  # the word each run that is not found begins with
        for i in range(len(words) - RUN + 1):
            run = tuple(words[i : i + RUN])
            if run not in everywhere and not any(run in h for h in near):
                gone.append(i)
        # beside a reference list only a longer stretch tells: a title of its own reads as prose
        least = (
            LISTED_ROW if len(ENTRY_RE.findall(text)) > ENTRY_SHARE * len(words) else MISSING_ROW
        )
        for first, last in _stretches(gone):
            told = 0
            for i in range(first, last + 1, PIECE):
                j = min(i + PIECE, last + 1)
                piece = text[at[i][0] : at[j - 1][1]]
                told = told + j - i if _is_prose(piece, j - i) else 0
                if told >= least:
                    out[page] = out.get(page, 0) + told
                    told, least = 0, 1
    return out


def _stretches(numbers):
    """[(first, last)] of the unbroken rows among rising `numbers`."""
    out = []
    for n in numbers:
        if out and n <= out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def _is_prose(text, words):
    return len(PLAIN_RE.findall(text)) >= PLAIN_SHARE * words and not ENTRY_RE.search(text)
