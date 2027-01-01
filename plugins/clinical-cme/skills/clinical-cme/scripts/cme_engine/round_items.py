# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A written round, item by item: what is each one's, and what a revision may not touch (ADR 0052)."""

import hashlib
import json
import os
import re

from .cards import CARD_OPEN_RE, CARD_RE, REWRITE_ITEM, SUGGESTION_RE
from .keys import KEY_ID_RE, RUBRIC_RE
from .lint import (
    BLOCK_OPEN_RE,
    BLOCK_RE,
    FIGURE_SLOT_RE,
    HEADING_RE,
    KIT_FIGURES,
    KIT_HOOD,
    KIT_LISTENING,
    KIT_QUESTION_HEADING_RE,
    KIT_READING,
    LISTEN_BULLET_RE,
    LISTEN_TOPIC_RE,
    QUESTION_START_RE,
    block_id,
    citation_ids,
)
from .round_text import BANK_RE, PRESENT_RE, key_id, present_blocks
from .utilities import CmeError, load_json, read_text, save_json
from .work import CHECKED_FILES, CONCEPT_FILE, KIT_FOR, SEALED_FILES

# ---------------------------------------------------------------- what belongs to an item (#926)
#
# A round that goes back is mended and checked again only where it is faulty, so the engine has to tell
# one item's text from another's, from the files alone. A part's two files are cut into **pieces**, each
# owned by one item, or by none:
#
#   sealed_questions.md  an item's key, from its header to the next one (the last one's goes on to the text to
#                        present, as key_prose reads it), and its question in the text to present
#   sealed_case.md       all of it is the case's
#   sealed_concept.md    all of it is the Under the hood explanation's, an item by itself (rule 17)
#   a kit                each block, card, listening line and figure line by the id it names, wherever it
#                        stands; what else stands under a question's heading is that question's, and in the
#                        case's kit the case's. Headings, `Sources |` and the questions' reading pointers
#                        are nobody's. The cards that rewrite one the learner has, and his suggestions
#                        declined, name no item: they are one by themselves (cards.REWRITE_ITEM)
#
# What is nobody's goes into no item check, so no revision changes it (`hold`).
#
# A doubt makes no guess: a file that cannot be cut so (a question's number that no key has, a marker not
# closed, a line that is nobody's and cites a claim) is not cut at all. Each item of that part then owns all
# of it, so a change anywhere in it is a change of each.

THE_CASE = "case"
THE_CONCEPT = (
    "concept"  # the Under the hood explanation (rule 17), a part that is one item: all of its file
)
WHOLE = "whole"  # the name of the one piece of a file that could not be cut
STEM = "stem"
_KEY_AT = re.compile(r"<!--[ \t]*key:[ \t]*([A-Za-z0-9_]+)[ \t]*-->")
_NUMBER = re.compile(r"[ \t>*_#]*(?:Question|Q)[ \t]*(\d+)")
_SECTIONS = ("cards",) + tuple(
    x.lower() for x in (KIT_LISTENING, KIT_FIGURES, KIT_READING, KIT_HOOD)
)
# the line of the results bank that names the decisive test: no solver is shown it
ADD_IF_RE = re.compile(r"^[ \t]*(?:[-*][ \t]*)?\**add if not ordered\b.*\n?", re.I | re.M)
_ID_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")


def part_files(sealed):
    """The files of a part: what is sealed, and its kit; the explanation has one alone."""
    return (sealed, KIT_FOR[sealed]) if sealed in KIT_FOR else (sealed,)


def part_of(name):
    """The sealed file of the part that a file of the round belongs to, by its name."""
    if THE_CONCEPT in os.path.basename(name):
        return CONCEPT_FILE
    return SEALED_FILES[1] if THE_CASE in os.path.basename(name) else SEALED_FILES[0]


def _cut(text, cuts):
    """[(owner, name, text)] from [(where it starts, owner, name)]; the pieces joined are the text."""
    cuts = sorted(cuts, key=lambda c: c[0])
    if not cuts or cuts[0][0] > 0:
        cuts = [(0, None, "head")] + cuts
    ends = [c[0] for c in cuts[1:]] + [len(text)]
    return [(owner, name, text[a:b]) for (a, owner, name), b in zip(cuts, ends)]


def _named_apart(pieces):
    """The pieces with each name given once: a second one of a name is `<name>#2`. A block and a card have
    names of their own, and what is nobody's that of its section; any other piece is named with its owner."""
    seen, out = {}, []
    for owner, name, text in pieces:
        name = name if " " in name or not owner else "%s %s" % (name, owner)
        seen[name] = seen.get(name, 0) + 1
        out.append((owner, name if seen[name] == 1 else "%s#%d" % (name, seen[name]), text))
    return out


def _questions_pieces(text):
    """The sealed questions in pieces, or None when they cannot be cut by item."""
    shown = list(PRESENT_RE.finditer(text))
    if len(shown) != 1 or key_id(shown[0].group(1)) != "QUESTIONS" or BANK_RE.search(text):
        return None
    a, b = shown[0].span(2)
    starts = [m.start() for m in QUESTION_START_RE.finditer(text, a, b)]
    asked = ["Q%s" % _NUMBER.match(text, at).group(1) for at in starts]
    keys = [(m.start(), key_id(m.group(1))) for m in _KEY_AT.finditer(text)]
    if not asked or sorted(asked) != sorted(kid for _, kid in keys) or len(set(asked)) < len(asked):
        return None
    if any(a <= at < b for at, _ in keys):
        return None
    cuts = [(at, kid, "key") for at, kid in keys] + [(shown[0].start(), None, "present")]
    # what stands before the first question is shown with it
    cuts += [(a if n == 0 else at, asked[n], STEM) for n, at in enumerate(starts)]
    pieces = _cut(text, cuts + [(b, None, "after")])
    if any(key_id(m.group(1)) != owner for owner, _, t in pieces for m in RUBRIC_RE.finditer(t)):
        return None
    return _named_apart(pieces)


def _list_lines(text, start, end, rx, goes_on):
    """[(start, end, owner)] of the lines in text[start:end] that `rx` says are an item's; with
    `goes_on` the lines under one are its too, up to the next."""
    out, at, owner = [], start, None
    for line in text[start:end].splitlines(True):
        m = rx.match(LISTEN_BULLET_RE.sub("", line, count=1).strip())
        owner = key_id(m.group(1)) if m else owner if goes_on and line.strip() else None
        if owner:
            out.append((at, at + len(line), owner))
        at += len(line)
    return out


def _kit_pieces(name, text):
    """A kit in pieces, or None when it cannot be cut by item."""
    blocks, cards = list(BLOCK_RE.finditer(text)), list(CARD_RE.finditer(text))
    if len(BLOCK_OPEN_RE.findall(text)) != len(blocks):
        return None
    if len(CARD_OPEN_RE.findall(text)) != len(cards):
        return None
    default = THE_CASE if part_of(name) == SEALED_FILES[1] else None
    spans = []
    for m in blocks:
        n = int(m.group(2)) if m.group(2) else None
        spans.append(
            (m.start(), m.end(), key_id(m.group(1)), block_id(key_id(m.group(1)), n, m.group(3)))
        )
    for m in cards:
        fact = re.search(r"^[-* \t]*fact[ \t]*:[ \t]*(.*)$", m.group(2), re.M | re.I)
        spans.append(
            (
                m.start(),
                m.end(),
                key_id(m.group(1)),
                "card %s" % (fact.group(1).strip() if fact else ""),
            )
        )
    for m in SUGGESTION_RE.finditer(text):
        spans.append((m.start(), m.end(), REWRITE_ITEM, "suggestion declined"))
    heads, turns = list(HEADING_RE.finditer(text)), []  # where another section begins: whose
    for i, m in enumerate(heads):
        said, q = m.group(1).strip("*_` \t").lower(), KIT_QUESTION_HEADING_RE.match(text, m.start())
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        section = next((x for x in _SECTIONS if said.startswith(x)), None)
        if q and default is None:
            turns.append((m.start(), key_id(q.group(1)), "text"))
        elif section:
            turns.append((m.start(), default, "text" if default else section))
        for title, rx, on in (
            (KIT_LISTENING, LISTEN_TOPIC_RE, False),
            (KIT_FIGURES, FIGURE_SLOT_RE, True),
        ):
            if said.startswith(title.lower()):
                spans += [
                    (a, b, owner, title.lower())
                    for a, b, owner in _list_lines(text, m.end(), end, rx, on)
                ]
    spans.sort()
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        return None  # one inside another
    pieces, at, owner, title = [], 0, default, "text"
    for a, b, whose, what in spans + [(len(text), len(text), None, None)]:
        for start, next_owner, next_title in [t for t in turns if at <= t[0] < a] + [
            (a, None, None)
        ]:
            if start > at:
                pieces.append((owner, title, text[at:start]))
            at = start
            owner, title = (next_owner, next_title) if start < a else (owner, title)
        if what is not None:
            pieces.append((whose, what, text[a:b]))
            at = b
    out = []
    for piece in pieces:  # blank lines go with what stands before them
        if out and not piece[2].strip():
            out[-1] = out[-1][:2] + (out[-1][2] + piece[2],)
        else:
            out.append(piece)
    return _named_apart(out)


def file_pieces(name, text):
    """[(owner: an item's key id, or None, the piece's name, its text)] of one file of a round, whose texts
    joined are the file's; None when it cannot be cut by item."""
    if name in (SEALED_FILES[1], CONCEPT_FILE):
        return [(THE_CASE if name == SEALED_FILES[1] else THE_CONCEPT, "sealed", text)]
    pieces = _questions_pieces(text) if name == SEALED_FILES[0] else _kit_pieces(name, text)
    for owner, _, said in pieces or ():
        if owner is None and not all(KEY_ID_RE.match(key_id(x)) for x in citation_ids(said)):
            return None
    return pieces


def part_items(texts, sealed):
    """({item: [(file, the piece's name, its text)]}, could it be cut) of a part, in the order written.
    `texts`: {file name: text}. Where it could not be, each item its keys name owns the whole of it."""
    files = [(name, texts.get(name) or "") for name in part_files(sealed)]
    cut = [(name, file_pieces(name, text)) for name, text in files]
    if all(pieces is not None for _, pieces in cut):
        out = {}
        for name, pieces in cut:
            for owner, piece, text in pieces:
                if owner:
                    out.setdefault(owner, []).append((name, piece, text))
        return out, True
    ids = [THE_CASE] if sealed == SEALED_FILES[1] else []
    ids += [key_id(m.group(1)) for m in _KEY_AT.finditer(files[0][1])]
    ids = list(dict.fromkeys(ids)) or ["Q1"]
    return {kid: [(name, WHOLE, text) for name, text in files] for kid in ids}, False


def item_stems(text, sealed):
    """{item: what the solver is given of it} of a sealed file: a question with its own text, the case with its
    text and the results bank. Where the questions cannot be told apart, each has all of them."""
    if sealed == CONCEPT_FILE:
        return {}
    if sealed == SEALED_FILES[1]:
        shown = [body for _, body in sorted(present_blocks(text).items())]
        bank = [ADD_IF_RE.sub("", b).strip() for _, b in BANK_RE.findall(text)]
        return {THE_CASE: "\n\n".join(shown + bank)}
    pieces = _questions_pieces(text)
    if pieces is None:
        shown = "\n\n".join(body for _, body in sorted(present_blocks(text).items()))
        return {kid: shown for kid in part_items({sealed: text}, sealed)[0]}
    return {owner: t.strip() for owner, name, t in pieces if owner and name.startswith(STEM)}


def _compared(text):
    """A piece as two are compared: without trailing spaces and the number of blank lines."""
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def mentions(text, ids):
    """Those of `ids` that a text names, wherever it does: in a citation, a card's `claims:`, a rubric."""
    return [x for x in dict.fromkeys(_ID_RE.findall(text or "")) if x in ids]


def item_claims(pieces, claims):
    """The ids of `claims` that an item's pieces name."""
    return mentions("\n".join(text for _, _, text in pieces), claims)


def text_digest(text):
    return hashlib.sha256(_compared(text).encode("utf-8")).hexdigest()


def item_digest(pieces, claims):
    """What an item is, as the item check read it: its text, and every claim it names as that stands
    ({id: what the files hold under it}): a claim that changed changes each item that rests on it."""
    said = [[name, _compared(text)] for _, name, text in pieces]
    rests = [[cid, claims[cid]] for cid in sorted(item_claims(pieces, claims))]
    return hashlib.sha256(json.dumps([said, rests], sort_keys=True).encode("utf-8")).hexdigest()


def holds_card(pieces, fact):
    """Does an item own the card of this fact key?"""
    want = "card %s" % str(fact or "").strip()
    return any(name == want or name.startswith(want + "#") for _, name, _ in pieces)


def finding_items(row, parts):
    """The items a finding is about: of the block it names, or of its card, or else its `item`; [] when that
    cannot be told. The Under the hood explanation, of which a round has one, is found by its kind alone: its
    block names the item it belongs to. `parts`: part_items' dicts, the older ones last (a card may have
    left the kit since)."""
    block, item = (
        x.strip() if isinstance(x, str) else "" for x in (row.get("block"), row.get("item"))
    )
    if block.lower().split(" ")[-1] == THE_CONCEPT:
        return [THE_CONCEPT] if any(THE_CONCEPT in items for items in parts) else []
    if block.lower().startswith("card "):
        for items in parts:
            own = [kid for kid, pieces in items.items() if holds_card(pieces, block[5:])]
            if own:
                return own
    known = {kid for items in parts for kid in items}
    named = [key_id(re.split(r"[. ]", x)[0]) for x in (block, item) if x]
    return [kid for kid in named if kid in known][:1]


# ---------------------------------------------------------------- what a revision leaves as it was
#
# `finish-prepare` writes SENT_BACK when it sends a round prepared claims first back (send_back.py): the items
# it names, and the round as it then stood. `hold` compares the author's files with that and **puts back** what
# he changed in an item that is not named, and the line of any sound claim that such an item rests on: that item
# was checked as it stood, and nobody reads it again. What he needs in place of a shared claim is a new claim,
# which the named item cites.
#
# **A claim found wrong is never put back.** One that an answer or a dose rests on comes back itself, and every
# item on it is named. One that only teaching or a card cites is settled without the author (mending.py) and
# names no item; but he is told of it where an item of his rests on it, and may correct it. What he makes of it
# is read again, and so is every item that names it, though its words are put back as they were.
#
# What is nobody's (a reading pointer, the podcasts) is put back always: no item check would read it. Its headings
# and a `none:` line say nothing, and are the author's to add or leave.
#
# Once the lint stops the revised round (a key header, a kit), the author may have to change any item or claim, and
# the hold on those is lifted: what then changes is checked again (claims_checks.checks_recheck).

SENT_BACK = "send_back.json"  # in next/: the engine's
SENT_BACK_TEXT = "send_back.md"  # in next/: the same for the author, in words


def sent_back(folder):
    """What `finish-prepare` noted of the round it sent back, or {}: none, or one that cannot be read."""
    path = os.path.join(folder, SENT_BACK)
    try:
        doc = load_json(path) if os.path.isfile(path) else {}
    except (CmeError, OSError, UnicodeDecodeError):
        return {}
    ok = isinstance(doc, dict) and isinstance(doc.get("items"), list)
    return doc if ok and isinstance(doc.get("files"), dict) else {}


def clear_sent_back(folder):
    for name in (SENT_BACK, SENT_BACK_TEXT):
        if os.path.isfile(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))


def _tells(text):
    """What a piece that is nobody's says: its lines but for blank ones, headings and `none:`, in order."""
    lines = [line.strip() for line in text.split("\n")]
    return [x for x in lines if x and not HEADING_RE.match(x) and not x.lower().startswith("none:")]


def _put_back(now, was, mine):
    """(the text, the owners touched): `now` (pieces) with every piece whose owner `mine` says is to stay as it
    is in `was`: changed ones as they were, ones added taken out, ones taken out back where they stood. Of
    what is nobody's only what it says counts (_tells)."""

    def same(owner, a, b):
        return _tells(a) == _tells(b) if owner is None else _compared(a) == _compared(b)

    old = {(owner, name): text for owner, name, text in was if mine(owner)}
    out, touched = [], []
    for owner, name, text in now:
        if mine(owner):
            before = old.get((owner, name), "")
            if (owner, name) not in old and owner is not None:
                touched.append(owner)
                continue
            if not same(owner, before, text):
                touched.append(owner)
                text = before or "".join(
                    line + "\n" for line in text.split("\n") if HEADING_RE.match(line)
                )
        out.append(((owner, name), text))
    last = None
    for owner, name, text in was:
        there = [k for k, _ in out]
        if mine(owner) and (owner, name) not in there and (owner is not None or _tells(text)):
            touched.append(owner)
            at = there.index(last) + 1 if last else 0
            if at and not out[at - 1][1].endswith("\n"):
                out[at - 1] = (out[at - 1][0], out[at - 1][1] + "\n")
            out.insert(at, ((owner, name), text if text.endswith("\n") else text + "\n"))
            there.insert(at, (owner, name))
        if (owner, name) in there:
            last = (owner, name)
    return "".join(text for _, text in out), touched


def _rows(text):
    """[(the line, the claim in it, or None)] of a claims file."""
    out = []
    for line in (text or "").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        out.append((line, row if isinstance(row, dict) else None))
    return out


def _claims_back(now, was, kept):
    """(the text, the ids touched): a claims file with the lines of the claims `kept` as `was` has them."""
    rows, touched = _rows(now), []
    for cid in kept:
        mine = [i for i, (_, row) in enumerate(rows) if row and row.get("id") == cid]
        old = [(line, row) for line, row in _rows(was) if row and row.get("id") == cid]
        if [rows[i][1] for i in mine] == [row for _, row in old]:
            continue
        touched.append(cid)
        at = mine[0] if mine else len(rows)
        rows = [r for i, r in enumerate(rows) if i not in mine]
        rows[at:at] = old
    return "".join(line + "\n" for line, _ in rows), touched


def _write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
        fh.write(text)


def hold(folder):
    """Put back what the revision changed outside the items that came back (the comment above). Counts each
    item, claim and file once in the record (`put_back`: names, the engine's alone). Returns how many so far."""
    doc = sent_back(folder)
    if not doc:
        return 0
    free = doc.get("lifted") is True  # every item and claim is the author's
    named, touched = set(doc["items"]), []

    def stays(owner):
        return owner is None or not (free or owner in named)

    for sealed in CHECKED_FILES:
        files = {
            n: doc["files"][n] for n in part_files(sealed) if isinstance(doc["files"].get(n), str)
        }
        own = set(part_items(files, sealed)[0]) if files else set()
        for name, was in files.items():
            path = os.path.join(folder, name)
            now = read_text(path) if os.path.isfile(path) else ""
            if now == was:
                continue
            a, b = file_pieces(name, now), file_pieces(name, was)
            if a is None or b is None:  # nothing can be told apart: all of it, or none
                if free or own & named:
                    continue
                text, got = was, sorted(own)
            else:
                text, got = _put_back(a, b, stays)
            if got:
                _write(folder, name, text)
                touched += [name if owner is None else owner for owner in got]
    kept = [] if free else [cid for cid in doc.get("claims") or [] if isinstance(cid, str)]
    for name, was in (doc.get("claim_files") or {}).items() if kept else ():
        path = os.path.join(folder, os.path.basename(name))
        text, got = _claims_back(read_text(path) if os.path.isfile(path) else "", was, kept)
        if got:
            _write(folder, os.path.basename(name), text)
            touched += got
    if touched:
        doc["put_back"] = sorted(set(doc.get("put_back") or []) | set(touched))
        save_json(doc, os.path.join(folder, SENT_BACK))
    return len(doc.get("put_back") or [])


def lift_hold(folder):
    """The lint stopped the revised round, so its author may have to change any item or claim: each that he
    changes is checked again, and none is put back any more."""
    doc = sent_back(folder)
    if doc and doc.get("lifted") is not True:
        save_json(dict(doc, lifted=True), os.path.join(folder, SENT_BACK))


def note_engine_change(folder, name, before, after):
    """The engine itself changed a kit after the round went back (a sentence mended, mending.py): the record takes
    each piece that stood as `before` had it, so that `hold` does not undo it."""
    doc = sent_back(folder)
    was = doc.get("files", {}).get(name) if doc else None
    if not isinstance(was, str):
        return
    held, old, new = (file_pieces(name, x) for x in (was, before, after))
    if held is None or old is None or new is None:
        return
    old, new = ({n: t for _, n, t in x} for x in (old, new))
    text = "".join(
        new.get(n, t) if n in old and _compared(old[n]) == _compared(t) else t for _, n, t in held
    )
    if text != was:
        doc["files"][name] = text
        save_json(doc, os.path.join(folder, SENT_BACK))
