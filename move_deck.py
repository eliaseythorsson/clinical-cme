# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""`maintain.py move-deck`: a learner's flashcards moved from the old deck's artifact into the main
page's, with nothing lost. The maintainer's tool: it never ships. Python 3.8+, standard library
only, and node for the deck's own scripts. The procedure is docs/moving-the-deck.md.

It works on files only. The assistant saves what the database tool lists, this tool works out what
is to be stored and checks what was stored, and prints counts, problems and document ids: never a
card's text.

    python3 maintain.py move-deck listed      --lists DIR --ended --count cards=278 --count figures=0 …
    python3 maintain.py move-deck inventory   --old DIR [--database-total N]
    python3 maintain.py move-deck plan        --old DIR --old-files DIR --target DIR --slug SLUG --out DIR
                                              [--signatures-merged] [--accept-problems] [--attempt N]
                                              [--previous PLAN [--keep-new]] [--today YYYY-MM-DD]
    python3 maintain.py move-deck files       --old DIR --old-files DIR --listing FILE
                                              --target-listing FILE --slug SLUG --base-version V --out DIR
    python3 maintain.py move-deck compare     --plan DIR --target DIR [--after-switch] [--save FILE]
    python3 maintain.py move-deck changed     --old DIR --again DIR
    python3 maintain.py move-deck closed-page --url URL --out FILE | --restore
    python3 maintain.py move-deck report      --plan DIR [--compared FILE] --out FILE

Exit codes: 0 done; 1 a difference was found (`compare`, `changed`); 2 refused, nothing written.

**The saved lists** (`--lists`, `--old`, `--target`, `--again`): a folder with every page of `db_list` for
each of the collections COLLECTIONS, as `<collection>.<page>.<ext>` (`cards.1.jsonl`, `cards.2.jsonl`,
`figure-marks.1.jsonl`): one JSON object a line, as `as_file` saves them. That file holds neither the
count nor the next cursor, which stand in the tool's answer alone, so `listed` is told them once for
each folder: `--count <collection>=<documents of all its pages>` for all five (0: empty, no file
needed) and `--ended`, which says that every collection's last answer had an empty nextCursor. It
checks them against the files and keeps them there as counts.json, which every other step asks for. A
list saved with the tool's summary in or beside it (`<collection>.<page>.summary.json`) needs neither.
A document the list gives without its data (`tooLarge`) is read with `db_get` and saved as
`<collection>.get.<id>.jsonl`.

**What is not copied**: `signatures/*` and `deck/signing`. An entry counts only because the database let
nobody but the owner write it (references/deck.md §8); a copy written by the assistant would not be one.

**What is changed in a card, and why** (`settle`): nothing, but where the old deck still owed the
card a change that it works out from an entry: one saved on a card whose other cards could not all be
changed then, one the bank refused, or a card that says what the owner has since rejected. The old page
does this each time it is opened, and the new one cannot once the entries are gone. So such a
card is stored as the old page would leave it at its next opening, by the page's own functions
(DeckSigning.apply, setAside, enforce). A card changed by an entry before keeps its text by itself: the
change stands in the card, and `signs` serves Undo alone.
"""

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(ROOT, "plugins", "clinical-cme", "skills", "clinical-cme", "templates")
SCRIPTS = ("fsrs", "deck-core", "deck-comforts", "deck-figures", "deck-signing")

COLLECTIONS = ("cards", "figures", "figure-marks", "deck", "signatures")
MOVED = ("figures", "figure-marks", "cards", "deck")  # stored in this order, the summary last
SIGNING = "deck/signing"
SUMMARY = "deck/summary"
COUNTS = "counts.json"

# db_write_files: at most 50 files and 960 KiB of documents a call, 256 KiB a document
CALL_FILES, CALL_BYTES, DOC_BYTES = 50, 900 * 1024, 256 * 1024
# publish_files: at most 256 files and 64 MiB a call
PUBLISH_FILES, PUBLISH_BYTES = 250, 60 * 1024 * 1024
DAYS = 60  # how many days' queues are compared
SHOWN = 50  # ids listed of one problem

ID_RE = re.compile(r"^(?!\.\.?$)[A-Za-z0-9_.~:@+-]{1,120}$")  # deck.html DeckCore ID_RE
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{7,63}$")
ROUND_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")  # deck.html mergeRounds
STATES = ("new", "learning", "relearning", "review")


class Refused(Exception):
    """Something is in doubt: nothing was written."""


# ---------------------------------------------------------------- JSON as the database holds it


def _pairs(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a key twice in one object")
    return out


def _constant(name):
    raise ValueError("%s is no JSON number" % name)


DECODER = json.JSONDecoder(object_pairs_hook=_pairs, parse_constant=_constant)


def _plain(x):
    """3.0 is 3 in the database's own language, and may come back so."""
    if isinstance(x, float) and x.is_integer() and abs(x) < 2**53:
        return int(x)
    if isinstance(x, list):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    return x


def canonical(data):
    """One document's data as bytes, the same however its keys were ordered or spaced."""
    text = json.dumps(_plain(data), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text.encode("utf-8", "surrogatepass")


def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def stored_text(data):
    """The document as it is written to a file, keys in their own order."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:  # half of a character pair, as a text cut at 300 can hold
        text = json.dumps(data, separators=(",", ":"))
    return text


def read_text(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return fh.read()


def read_json(path):
    try:
        return DECODER.decode(read_text(path).strip())
    except ValueError as e:
        raise Refused("%s is not JSON: %s" % (path, e)) from None


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=1) + "\n")


# ---------------------------------------------------------------- the saved lists

TAG_OPEN = re.compile(r"^[ \t]*<(untrusted-document-[A-Za-z0-9_-]+)>", re.M)


def json_values(text, name):
    """Every JSON value of `text`, one after the other; anything between them is refused."""
    out, at, n = [], 0, len(text)
    while True:
        while at < n and text[at] in " \t\r\n":
            at += 1
        if at == n:
            return out
        try:
            value, at = DECODER.raw_decode(text, at)
        except ValueError as e:
            raise Refused(
                "%s: not whole JSON at character %d (%s): cut short, or saved in another form"
                % (name, at, getattr(e, "msg", e))
            ) from None
        out.append(value)


def loose_objects(text):
    """The JSON objects in the text around the wrapper; its sentences are left alone."""
    out, at = [], 0
    for m in re.finditer(r"^[ \t]*\{", text, re.M):
        if m.start() < at:
            continue
        try:
            value, at = DECODER.raw_decode(text, m.end() - 1)
        except ValueError:
            continue
        out.append(value)
    return out


def unwrap(text, name):
    """(objects outside, values inside) of one saved answer: JSON lines or an array, with or without
    the tool's `<untrusted-document-…>` tag, or the answer's content blocks."""
    stripped = text.strip()
    if stripped.startswith("["):
        blocks = json_values(stripped, name)
        if len(blocks) == 1 and blocks[0] and all(_is_block(b) for b in blocks[0]):
            text = "\n".join(b["text"] for b in blocks[0])
    opened = list(TAG_OPEN.finditer(text))
    if not opened:
        return [], json_values(text, name)
    if len(opened) > 1:
        raise Refused("%s: more than one wrapped answer in one file" % name)
    tag = opened[0].group(1)
    # the closing tag ends its line; one inside a card's text does not, for the JSON goes on
    closed = [m for m in re.finditer(r"</%s>[ \t]*(?=\r?\n|$)" % re.escape(tag), text)]
    if len(closed) != 1 or closed[0].start() < opened[0].end():
        raise Refused("%s: the wrapper is not closed: cut short" % name)
    outside = text[: opened[0].start()] + "\n" + text[closed[0].end() :]
    return loose_objects(outside), json_values(text[opened[0].end() : closed[0].start()], name)


def _is_block(b):
    return isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)


def _is_doc(x):
    return isinstance(x, dict) and "id" in x and ("data" in x or "tooLarge" in x)


def _held(x):
    """The documents an answer holds in one object, or None: {"docs": [], "nextCursor": ""}."""
    for k in ("docs", "documents", "items"):
        if isinstance(x, dict) and isinstance(x.get(k), list) and all(_is_doc(d) for d in x[k]):
            return x[k]
    return None


def _is_summary(x):
    return isinstance(x, dict) and not _is_doc(x) and ("count" in x or "nextCursor" in x)


def _marks(x):
    """(count or None, next cursor or None) of a summary."""
    held = _held(x)
    count = x.get("count", None if held is None else len(held))
    if count is not None and (not isinstance(count, int) or isinstance(count, bool)):
        raise Refused("a summary's count is no number")
    if x.get("truncated"):
        raise Refused("the tool says that a list is truncated")
    return count, x.get("nextCursor") or None


def read_page(path, beside):
    """(documents, count or None, next cursor or None, whether a summary was there) of one page."""
    name = os.path.basename(path)
    outside, inside = unwrap(read_text(path), name)
    docs, marks = [], [_marks(x) for x in outside if _is_summary(x)]
    flat = []
    for x in inside:
        flat.extend(x if isinstance(x, list) else [x])
    for x in flat:
        if _is_doc(x):
            docs.append(x)
        elif _is_summary(x):
            marks.append(_marks(x))
            docs.extend(_held(x) or [])
        else:
            raise Refused("%s: an entry that is neither a document nor the summary" % name)
    if os.path.isfile(beside):
        out, ins = unwrap(read_text(beside), os.path.basename(beside))
        found = [_marks(x) for x in out + ins if _is_summary(x)]
        if len(found) != 1:
            raise Refused("%s: no summary" % os.path.basename(beside))
        marks += found
    if len(set(marks)) > 1:
        raise Refused("%s: two summaries that disagree" % name)
    count, cursor = marks[0] if marks else (None, None)
    return docs, count, cursor, bool(marks)


PAGE_NAME = re.compile(r"^(%s)\.(\d+)\.(?!summary\.)[A-Za-z0-9]+$" % "|".join(COLLECTIONS))
SIDE_NAME = re.compile(r"^(%s)\.(\d+)\.summary\.json$" % "|".join(COLLECTIONS))
GET_NAME = re.compile(r"^(%s)\.get\.(.+)\.(?:jsonl|json|txt)$" % "|".join(COLLECTIONS))


def read_got(path, doc_id):
    """(data, version, updatedAt) of one document saved from `db_get`."""
    name = os.path.basename(path)
    outside, inside = unwrap(read_text(path), name)
    if len(outside + inside) == 1 and _is_doc(inside[0] if inside else None):  # as a list's line
        d = inside[0]
        if d["id"] != doc_id or not isinstance(d.get("data"), dict):
            raise Refused("%s: another document than its name says" % name)
        return d["data"], d.get("version"), d.get("updatedAt")
    heads = [x for x in outside if isinstance(x, dict) and "exists" in x]
    if not heads and inside and isinstance(inside[0], dict) and "exists" in inside[0]:
        heads, inside = inside[:1], inside[1:]
    if len(heads) != 1 or len(inside) != 1 or not isinstance(inside[0], dict):
        raise Refused("%s: not one document with the tool's summary" % name)
    head, data = heads[0], inside[0]
    if head.get("exists") is not True or head.get("nextCursor"):
        raise Refused("%s: the document is missing or came in parts" % name)
    if data.get("id", doc_id) != doc_id:
        raise Refused("%s: another document than its name says" % name)
    return data, head.get("version"), head.get("updatedAt")


def said_counts(folder):
    """counts.json of `folder`, as `listed` wrote it: {collection: documents}, or {}."""
    path = os.path.join(folder, COUNTS)
    if not os.path.isfile(path):
        return {}
    said = read_json(path)
    if not isinstance(said, dict) or not all(
        k in COLLECTIONS and isinstance(n, int) and n >= 0 for k, n in said.items()
    ):
        raise Refused("%s is not what `listed` writes" % path)
    return said


def read_lists(folder, said=None):
    """{path: {data, version, updatedAt}} of the five collections as saved in `folder`; Refused on any
    doubt that a document is missing. `said`: the counts the tool's answers gave, else counts.json."""
    if not os.path.isdir(folder):
        raise Refused("%s is no folder" % folder)
    said = said_counts(folder) if said is None else said
    pages, sides, got = {c: {} for c in COLLECTIONS}, set(), {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name.startswith(".") or name == COUNTS:
            continue
        m = SIDE_NAME.match(name)
        if m:
            sides.add((m.group(1), int(m.group(2))))
            continue
        m = GET_NAME.match(name)
        if m:
            got[m.group(1) + "/" + m.group(2)] = path
            continue
        m = PAGE_NAME.match(name)
        if not m:
            raise Refused(
                "%s in %s is not named as a page of a collection (cards.1.jsonl)" % (name, folder)
            )
        if int(m.group(2)) in pages[m.group(1)]:
            raise Refused("page %s of %s is there twice" % (m.group(2), m.group(1)))
        pages[m.group(1)][int(m.group(2))] = path
    for c, n in sorted(sides):
        if n not in pages[c]:
            raise Refused("%s page %d has a summary and no list" % (c, n))
    docs = {}
    for c in COLLECTIONS:
        numbers = sorted(pages[c])
        if not numbers and said.get(c) != 0:
            raise Refused(
                "no list of `%s` in %s, and `listed` was not told that it is empty" % (c, folder)
            )
        if numbers != list(range(1, len(numbers) + 1)):
            raise Refused("%s: the pages are numbered %s: one is missing" % (c, numbers))
        sizes, counts, cursors = [], [], set()
        for n in numbers:
            beside = os.path.join(folder, "%s.%d.summary.json" % (c, n))
            found, count, cursor, told = read_page(pages[c][n], beside)
            if not told and c not in said:
                raise Refused(
                    "%s page %d: how many there are and whether it is the last page is not known: "
                    "run `listed` with the tool's counts" % (c, n)
                )
            if told:
                if cursor and n == numbers[-1]:
                    raise Refused("%s: page %d names a next page, which is not here" % (c, n))
                if not cursor and n != numbers[-1]:
                    raise Refused("%s: page %d says that it is the last, and is not" % (c, n))
                if cursor in cursors:
                    raise Refused("%s: two pages name the same next page" % c)
                cursors.add(cursor)
            sizes.append(len(found))
            counts.append(count)
            for d in found:
                if not isinstance(d["id"], str) or not d["id"] or "/" in d["id"]:
                    raise Refused("%s: a document whose id is no name" % c)
                path = "%s/%s" % (c, d["id"])
                if path in docs:
                    raise Refused("%s is listed twice" % path)
                docs[path] = _document(path, d, got)
        # a summary's count is the page's own; or the whole collection's, the same on every page
        for n, size in zip(counts, sizes):
            if n is not None and n != size and n != sum(sizes):
                raise Refused("%s: the summary counts %s and the list holds %s" % (c, n, size))
        if c in said and said[c] != sum(sizes):
            raise Refused("%s: %d documents were told and %d are here" % (c, said[c], sum(sizes)))
        if c not in said and None in counts:
            raise Refused("%s: a summary without its count" % c)
    for path in got:
        if path not in docs:
            raise Refused("%s was read alone and is in no list" % path)
    return docs


def _document(path, d, got):
    data, version, updated = d.get("data"), d.get("version"), d.get("updatedAt")
    if path in got:
        data, v, at = read_got(got[path], d["id"])
        if (version is not None and v is not None and v != version) or (
            updated and at and updated != at
        ):
            raise Refused("%s changed between the list and its own reading: read both again" % path)
        version, updated = version if version is not None else v, updated or at
    elif d.get("tooLarge") or data is None:
        raise Refused(
            "%s came without its data (too large for a list): db_get it, saved as %s"
            % (path, path.replace("/", ".get.") + ".jsonl")
        )
    if not isinstance(data, dict):
        raise Refused("%s: its data is no object" % path)
    return {"data": data, "version": version, "updatedAt": updated}


def cmd_listed(args):
    said = {}
    for x in args.count:
        m = re.match(r"^([a-z-]+)=(\d+)$", x)
        if not m or m.group(1) not in COLLECTIONS or m.group(1) in said:
            raise Refused(
                "--count %s: once for each of %s, as cards=278" % (x, ", ".join(COLLECTIONS))
            )
        said[m.group(1)] = int(m.group(2))
    left = [c for c in COLLECTIONS if c not in said]
    if left:
        raise Refused("--count is needed for %s too (0 when it is empty)" % ", ".join(left))
    if not args.ended:
        raise Refused("--ended is needed: every collection's last answer had an empty nextCursor")
    docs = read_lists(args.lists, said)
    write_json(os.path.join(args.lists, COUNTS), said)
    return 0, {"ok": True, "documents": len(docs), "counts": said}


# ---------------------------------------------------------------- the deck's own scripts, in node

RUNNER = r"""
const fs = require("fs"), vm = require("vm");
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const ctx = vm.createContext({console, URL});
vm.runInContext(job.scripts.join("\n") + "\nthis.D = {FSRS, DeckCore, DeckFigures, DeckSigning};", ctx);
const {FSRS, DeckCore, DeckFigures, DeckSigning} = ctx.D;
const cards = job.cards, at = new Map(cards.map((c, i) => [c.id, i]));
function take(changed){
  for (const c of changed) {
    if (!at.has(c.id)) at.set(c.id, cards.length);
    cards[at.get(c.id)] = c;
  }
  return changed;
}
// loadSigning() of the page: the entries count only while deck/signing says the `since` of the
// deck's own file; then what each still owes the cards
function settle(why){
  const state = job.state, sigs = job.sigs;
  if (!job.signing || !state || state.setting_up || state.since !== job.signing) return false;
  const note = (l, w) => { for (const c of l) if (!why[c.id]) why[c.id] = w; };
  for (const s of sigs.slice().sort((a, b) => a.at < b.at ? -1 : 1))
    if (!s.done) note(take(DeckSigning.apply(cards, s, job.today)), "entry");
  for (const s of sigs) {
    const no = DeckSigning.refusal(s, state);
    if (no && ["changed", "doubt"].includes(no.why) && !s.aside) note(take(DeckSigning.setAside(cards, s)), "refused");
  }
  note(take(DeckSigning.enforce(cards, sigs, state)), "rejected");
  return true;
}
let out;
if (job.what === "accept") {
  out = {pictures: job.figures.filter(f => !DeckFigures.imageOf(f.data, f.id)).map(f => f.id),
         settings: DeckCore.settings(job.settings), total: cards.filter(c => !c.gone).length};
} else if (job.what === "settle") {
  const why = {}, counts = settle(why), state = counts ? job.state : null;
  const sigs = counts ? job.sigs : [], live = cards.filter(c => !c.gone);
  const wrong = new Set(sigs.filter(s => s.action === "dispute" && DeckSigning.latest(sigs, s.claim) === s
                                         && !DeckSigning.refusal(s, state)).map(s => s.claim));
  out = {counts, why, changed: Object.keys(why).map(id => cards[at.get(id)]),
         waiting: job.sigs.filter(s => !["merged", "refused"].includes(DeckSigning.stateOf(s, state))).map(s => s.id),
         signed_here: live.filter(c => DeckSigning.allSigned(c, sigs, state)).map(c => c.id),
         wrong_aside: live.filter(c => c.suspended === DeckSigning.ASIDE
                                       && (c.rests_on || []).some(r => wrong.has(r.id))).map(c => c.id)};
} else {
  // load() of the page: the answers, the rounds not yet read, the cards set aside, the marks taken off,
  // then the owner's entries
  const f = job.files || {};
  take(DeckCore.applyReplies(cards, f.suggestions && f.suggestions.replies));
  const have = new Map(cards.map(c => [c.id, c])), done = new Set(job.merged || []);
  for (const sid of job.sessions || []) {
    if (done.has(sid)) continue;
    done.add(sid);
    const list = f.rounds && f.rounds[sid] && Array.isArray(f.rounds[sid].cards) ? f.rounds[sid].cards : [];
    for (let n = 0; n < list.length; n++)
      for (const c of take(DeckCore.mergeAll(have, list[n], job.today, n))) have.set(c.id, c);
  }
  take(DeckCore.applySuspensions(cards, f.suspended && f.suspended.cards, f.suspended && f.suspended.rewritten));
  take(DeckCore.applySigned(cards, f.signed && f.signed.cards));
  settle({});
  const set = DeckCore.settings(job.settings), queue = {};
  for (let k = 0; k < job.days; k++) {
    const day = FSRS.addDays(job.today, k);
    queue[day] = DeckCore.queue(cards, day, set).map(c => c.id);
  }
  out = {cards, queue};
}
fs.writeFileSync(process.argv[3], JSON.stringify(out));
"""


def deck_scripts(new=False):
    """The deck's five scripts: the main page's own files for the new page where they are there,
    else templates/deck.html's; and the other way round for the old one."""
    folder = os.path.join(TEMPLATES, "folio", "js")
    files = [os.path.join(folder, s + ".js") for s in SCRIPTS]
    page = os.path.join(TEMPLATES, "deck.html")
    if all(os.path.isfile(f) for f in files) and (new or not os.path.isfile(page)):
        return [read_text(f) for f in files]
    if not os.path.isfile(page):
        raise Refused("neither templates/deck.html nor templates/folio/js holds the deck's scripts")
    text, out = read_text(page), []
    for s in SCRIPTS:
        m = re.search(r'<script id="%s">([\s\S]*?)</script>' % s, text)
        if not m:
            raise Refused("templates/deck.html has no script `%s`" % s)
        out.append(m.group(1))
    return out


def run_deck(what, new=False, **job):
    node = shutil.which("node") or shutil.which("nodejs")
    if not node:
        raise Refused("node is needed: the queue is worked out by the deck's own scripts")
    with tempfile.TemporaryDirectory() as tmp:
        script, given, answer = (os.path.join(tmp, n) for n in ("run.js", "in.json", "out.json"))
        write_text(script, RUNNER)
        write_text(given, json.dumps(dict(job, what=what, scripts=deck_scripts(new))))
        r = subprocess.run([node, script, given, answer], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(answer):
            # the kind of the error alone: its text could hold a card's
            said = re.findall(r"^(\w*Error)\b", r.stderr, re.M)
            raise Refused(
                "the deck's scripts fail on these documents (%s): see `inventory`"
                % (said or ["no answer"])[0]
            )
        return DECODER.decode(read_text(answer))


def of(docs, collection):
    """{id: data} of one collection."""
    at = len(collection) + 1
    return {p[at:]: d["data"] for p, d in docs.items() if p.startswith(collection + "/")}


def data_of(docs, path):
    return docs[path]["data"] if path in docs else None


# ---------------------------------------------------------------- inventory


def is_day(x):
    if not (isinstance(x, str) and DAY_RE.match(x)):
        return False
    try:
        dt.date(*map(int, x.split("-")))
    except ValueError:
        return False
    return True


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def card_problems(cid, c):
    """What in a card the page would not take, or take for something else."""
    out = []
    if not ID_RE.match(cid):
        out.append("card_id")
    if c.get("id") != cid:
        out.append("card_id_not_its_own")  # the page lists cards by the `id` in them
    if not isinstance(c.get("cloze"), str) or not c.get("cloze"):
        out.append("card_without_text")
    state = c.get("state") or "new"
    if state not in STATES:
        out.append("card_state")
    log = c.get("log")
    if log is not None and not (
        isinstance(log, list)
        and all(
            isinstance(r, list) and len(r) >= 4 and is_day(r[0]) and r[1] in (1, 2, 3, 4)
            for r in log
        )
    ):
        out.append("card_reviews")
    if state != "new" and not (
        is_day(c.get("due")) and is_day(c.get("last")) and number(c.get("s")) and c["s"] > 0
    ):
        out.append("card_schedule")
    if c.get("tags") is not None and not isinstance(c["tags"], list):
        out.append("card_tags")
    if (c.get("statement") is None) != (c.get("blank") is None):
        out.append("card_blank")
    if not (c.get("suspended") is None or isinstance(c["suspended"], (bool, str))):
        out.append("card_suspended")
    return out


def reviews(c):
    return len(c["log"]) if isinstance(c.get("log"), list) else 0


def count_cards(cards):
    live = [c for c in cards.values() if not c.get("gone")]
    n = {"documents": len(cards), "in_the_deck": len(live)}
    for s in STATES:
        n[s] = sum((c.get("state") or "new") == s for c in live)
    n["retired"] = sum(bool(c.get("retired")) for c in live)
    n["suspended"] = sum(bool(c.get("suspended")) for c in live)
    why = {}
    for c in live:
        if c.get("suspended"):
            w = "flagged" if c["suspended"] is True else str(c["suspended"])
            why[w] = why.get(w, 0) + 1
    n["suspended_why"] = dict(sorted(why.items()))
    n["flagged"] = sum(bool(c.get("flag")) for c in live)
    n["gone"] = sum(bool(c.get("gone")) for c in cards.values())
    n["deleted"] = sum(bool(c.get("deleted")) for c in cards.values())
    n["laid_to_rest"] = sum(bool(c.get("gone")) and not c.get("deleted") for c in cards.values())
    n["statement_siblings"] = sum(bool(c.get("statement")) for c in cards.values())
    n["statements"] = len({c["statement"] for c in cards.values() if c.get("statement")})
    n["unsigned"] = sum(c.get("unsigned") is True for c in cards.values())
    n["suggestions"] = sum(bool(c.get("suggestion")) for c in cards.values())
    n["with_claims"] = sum(bool(c.get("rests_on")) for c in cards.values())
    n["changed_by_an_entry"] = sum(bool(c.get("signs")) for c in cards.values())
    n["reviews"] = sum(reviews(c) for c in cards.values())
    return n


def inventory(docs):
    """(counts, problems {what: [ids]}, notes) of one deck."""
    cards, figures, marks, deck = (
        of(docs, c) for c in ("cards", "figures", "figure-marks", "deck")
    )
    bad, notes = {}, {}

    def add(where, what, x):
        where.setdefault(what, []).append(x)

    for cid, c in cards.items():
        for p in card_problems(cid, c):
            add(bad, p, cid)
    settings, summary = deck.get("settings"), deck.get("summary")
    seen = run_deck(
        "accept",
        cards=list(cards.values()),
        figures=[{"id": k, "data": v} for k, v in figures.items()],
        settings=settings,
    )
    for k in seen["pictures"]:
        add(bad, "picture_not_shown", k)
    keys = {c.get("statement") or cid for cid, c in cards.items()}
    for k, m in marks.items():
        if m.get("id") != k:
            add(bad, "mark_id_not_its_own", k)
        if m.get("image") is True and k not in figures:
            add(bad, "picture_missing", k)
    for k in figures:
        if marks.get(k, {}).get("image") is not True:
            add(notes, "picture_removed_but_kept", k)
        if k not in keys:
            add(notes, "picture_of_no_card", k)
    for k in ("new_per_day", "retention"):
        if settings and k in settings and settings[k] != seen["settings"][k]:
            add(bad, "setting_not_taken", k)
    total = summary.get("total") if summary else None
    if cards and not summary:
        add(bad, "no_summary", SUMMARY)
    elif summary:
        if total != seen["total"]:
            add(bad, "summary_total_differs", SUMMARY)
        if not isinstance(summary.get("merged"), list):
            add(bad, "summary_names_no_rounds", SUMMARY)
    for k in deck:
        if k not in ("summary", "settings", "signing"):
            add(notes, "deck_document_not_known", "deck/" + k)
    counts = {
        "cards": count_cards(cards),
        "pictures": len(figures),
        "picture_marks": len(marks),
        "marked_does_not_fit": sum(bool(m.get("skip")) for m in marks.values()),
        "settings": settings is not None,
        "deck_documents": len(deck),
        "signatures": len(of(docs, "signatures")),
        "summary_total": total,
    }
    return counts, {k: sorted(v) for k, v in bad.items()}, {k: sorted(v) for k, v in notes.items()}


def short(problems):
    return {k: {"n": len(v), "ids": v[:SHOWN]} for k, v in sorted(problems.items())}


def cmd_inventory(args):
    docs = read_lists(args.old)
    if args.database_total is not None and args.database_total != len(docs):
        raise Refused(
            "the database holds %d documents and the lists %d: a collection or a page is missing"
            % (args.database_total, len(docs))
        )
    counts, bad, notes = inventory(docs)
    return 0, {
        "ok": True,
        "documents": len(docs),
        "whole_database": args.database_total is not None,
        "counts": counts,
        "problems": short(bad),
        "notes": short(notes),
    }


# ---------------------------------------------------------------- the old deck's own files


def card_files(folder):
    """{served path: local path} of the files under cards/ in `folder`."""
    root = os.path.join(folder, "cards")
    if not os.path.isdir(root):
        raise Refused("%s holds no cards folder (the old deck's own files)" % folder)
    out = {}
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if name.startswith("."):
            continue
        if not (os.path.isfile(path) and name.endswith(".json")):
            raise Refused("cards/%s is no card file" % name)
        if not isinstance(read_json(path), dict):
            raise Refused("cards/%s: no object" % name)
        out["cards/" + name] = path
    if "cards/index.json" not in out:
        raise Refused("%s holds no cards/index.json" % folder)
    return out


def deck_files(folder, summary):
    """What the page reads of the deck's files: {sessions, signing, merged, files}; Refused when a round
    the deck has not read yet has no file."""
    paths = card_files(folder)
    index = read_json(paths["cards/index.json"])
    sessions = index.get("sessions")
    if not isinstance(sessions, list):
        raise Refused("cards/index.json names no rounds")
    sessions = [str(s) for s in sessions if ROUND_RE.match(str(s))]
    merged = summary.get("merged") if summary else None
    merged = [str(s) for s in merged] if isinstance(merged, list) else []
    rounds, lost = {}, []
    for s in sessions:
        if s in merged:
            continue
        path = paths.get("cards/%s.json" % s)
        got = read_json(path) if path else None
        if not got or not isinstance(got.get("cards"), list):
            lost.append(s)
        else:
            rounds[s] = got
    if lost:
        raise Refused(
            "rounds the deck has not read, and whose file is not here: %s" % ", ".join(lost)
        )

    def extra(name):
        path = paths.get("cards/%s.json" % name)
        return read_json(path) if path else None

    signing = index.get("signing")
    return {
        "paths": paths,
        "index": index,
        "sessions": sessions,
        "merged": merged,
        "signing": signing if isinstance(signing, str) else "",
        "files": dict(
            {n: extra(n) for n in ("suspended", "signed", "suggestions")},
            rounds=rounds,
        ),
    }


# ---------------------------------------------------------------- plan


def new_folder(path):
    path, repo = os.path.realpath(path), os.path.realpath(ROOT)
    if path == repo or path.startswith(repo + os.sep):
        raise Refused("%s is in the repo: a learner's cards never go there" % path)
    if os.path.exists(path) and (not os.path.isdir(path) or os.listdir(path)):
        raise Refused("%s is not empty: give a new folder" % path)
    return path


def moving(path):
    return path != SIGNING and not path.startswith("signatures/")


def ordered(paths):
    """Pictures, marks, cards, then the deck's own documents, its summary last: until it is
    there the copy is not whole."""
    return sorted(paths, key=lambda p: (MOVED.index(p.split("/")[0]), p == SUMMARY, p))


def open_deck(docs, files, today, new=False, sigs=(), state=None):
    """The deck as the page has it after it was opened on `today`: {cards, queue}."""
    return run_deck(
        "open",
        new=new,
        cards=[d for _, d in sorted(of(docs, "cards").items())],
        settings=data_of(docs, "deck/settings"),
        merged=files["merged"] if files else [],
        sessions=files["sessions"] if files else [],
        files=files["files"] if files else {},
        signing=files["signing"] if files and not new else "",
        sigs=list(sigs),
        state=state,
        today=today,
        days=DAYS,
    )


def differ(a, b):
    """The ids of the cards that two openings of the deck hold differently, and the days whose queue is
    another."""
    one, two = ({c["id"]: digest(c) for c in x["cards"]} for x in (a, b))
    ids = sorted(i for i in set(one) | set(two) if one.get(i) != two.get(i))
    days = sorted(d for d in a["queue"] if a["queue"][d] != b["queue"].get(d))
    return ids, days


def load_plan(folder):
    path = os.path.join(folder, "manifest.json")
    if not os.path.isfile(path):
        raise Refused("%s holds no manifest.json: not a plan" % folder)
    m = read_json(path)
    if not isinstance(m, dict) or m.get("schema") != 1 or not isinstance(m.get("documents"), dict):
        raise Refused("%s is no manifest of this tool" % path)
    return m


# ---- what is whose -----------------------------------------------------------------------------------
#
# From the switch on both decks can be written: the old one by a page left open somewhere, the new one by
# the learner. `history` in the manifest keeps, for each document and through any number of plans,
#   old      the digest of what the old deck held when it was last read (null: nothing)
#   ours     every digest this tool ever planned for it: only a document that still holds one of these
#            may be written over or deleted. Anything else in the target is the learner's
#   settled  the digest of the old deck's version known to have arrived, or to have been left behind
#            on --keep-new; one planned and not yet compared is not settled
#   reviews  how many reviews that settled version held
#   theirs   the target held a version of the learner's own when the plan was made
# `compare` writes what it saw arrive beside the plan (ARRIVED), and the next plan reads it there.

ARRIVED = "arrived.json"


def history_of(plan, folder):
    """The history the plan in `folder` passes on; a plan from before there was one, only while it
    left nothing of the learner's in the target."""
    known = plan.get("history")
    if known is None:
        if plan.get("kept_in_target"):
            raise Refused(
                "--previous is an older version's plan and does not say which documents are the learner's: "
                "give the first plan"
            )
        known = {
            p: {"old": d["sha256"], "ours": [d["sha256"]], "settled": None, "reviews": 0}
            for p, d in plan["documents"].items()
        }
    path = os.path.join(folder, ARRIVED)
    for p, n in (read_json(path) if os.path.isfile(path) else {}).items():
        known[p].update(settled=known[p]["old"], reviews=n)
    return known


def log_of(data):
    return data["log"] if isinstance(data.get("log"), list) else []


def builds_on(before, now):
    """Whether card `now` is `before` with the learner's own work on it: every review of `before` is still
    there. A later round's rewrite starts a card's reviews again, and so does an edit signed on the
    card, which keeps them in `signs`."""

    def holds(log):
        mine = _plain(log_of(before))
        return isinstance(log, list) and _plain(log)[: len(mine)] == mine

    if holds(log_of(now)):
        return True
    when = [(str(c.get("released") or ""), str(c.get("session") or "")) for c in (now, before)]
    if now.get("update") is True and when[0] > when[1]:
        return True
    signs = now.get("signs") if isinstance(now.get("signs"), list) else []
    return any(holds((x.get("was") or {}).get("log")) for x in signs if isinstance(x, dict))


def arrived(path, known, want, now):
    """Whether the learner's version `now` can only stand on the old deck's `want`, planned and not yet
    seen in the target: nothing had arrived before it, or `now` holds the reviews that `want` added."""
    if path.startswith("cards/") and not builds_on(want, now):
        return False
    if known["settled"] is None or known["settled"] == known["old"]:
        return True
    return path.startswith("cards/") and len(log_of(want)) > known["reviews"]


def picture_removed(path, target):
    """The learner took the picture away on the new page: its mark there says that there is none."""
    mark = data_of(target, "figure-marks/" + path[8:]) if path.startswith("figures/") else None
    return bool(mark) and mark.get("image") is not True


def merge_targets(want, target, history, keep_new):
    """What the target is to hold, against what it holds: (todo {path: ("set" | "delete", ifVersion |
    None)}, expected {path: data}, kept, how many are there already, the history). `history` None: the
    first copy, and anything there already must be identical."""
    first, history = history is None, history or {}
    todo, expect, kept, same, new = {}, {}, [], 0, {}
    clash, extra, unproved, gone = [], [], [], []
    for p in sorted(set(want) | {p for p in target if moving(p)} | set(history)):
        w = digest(want[p]) if p in want else None
        t = digest(target[p]["data"]) if p in target else None
        h = history.get(p) or {"old": None, "ours": [], "settled": None, "reviews": 0}
        k = new[p] = dict(h, old=w, ours=list(h["ours"]), theirs=False)
        if w and w not in k["ours"]:
            k["ours"].append(w)

        def settle(p=p, w=w, k=k):
            k.update(settled=w, reviews=len(log_of(want[p])) if w else 0)

        if w == t:
            settle()
            if w:
                same += 1
                expect[p] = want[p]
        elif t is None:
            if picture_removed(p, target):
                settle()
                kept.append(p)
            elif h.get("theirs"):
                gone.append(p)
            else:
                todo[p], expect[p] = ("set", None), want[p]
        elif t in h["ours"]:  # as this tool wrote it: nothing of the learner's is in it
            version = target[p].get("version")
            if not isinstance(version, int):
                raise Refused("%s in the target has no version: list it again" % p)
            todo[p] = ("set" if w else "delete", version)
            if w:
                expect[p] = want[p]
        elif first:
            (clash if w else extra).append(p)
        else:  # the learner's, and it stands; the only question is what it would leave behind
            k["theirs"] = True
            kept.append(p)
            expect[p] = target[p]["data"]
            pending = w == h["old"] and w != h["settled"]
            if p == SUMMARY or keep_new or w == h["settled"]:  # the page makes its summary itself
                settle()
            elif pending and arrived(p, h, want[p], target[p]["data"]):
                settle()
            else:
                (unproved if pending else clash).append(p)
    said = [
        "%s: %d: %s" % (what, len(ids), ", ".join(ids[:SHOWN]))
        for what, ids in (
            (
                "already in the target, and different"
                if first
                else "changed in both decks since the copy (--keep-new keeps the new page's)",
                clash,
            ),
            ("in the target and not in the old deck", extra),
            (
                "carried over by the last plan, never seen to arrive, and changed on the new page since "
                "(--keep-new keeps the new page's)",
                unproved,
            ),
            ("changed by the learner on the new page before, and gone from it now", gone),
        )
        if ids
    ]
    if said:
        raise Refused("; ".join(said))
    return todo, expect, kept, same, new


def make_calls(todo, expect, out, slug, attempt):
    """Writes one file per document to store and returns the tool calls, within the tool's limits."""
    batches, size = [[]], 0
    sets = ordered(p for p, (op, _) in todo.items() if op == "set")
    for n, p in enumerate(sets, 1):
        text = stored_text(expect[p])
        length = len(text.encode("utf-8"))
        if length > DOC_BYTES:
            raise Refused("%s is %d bytes: over what one document may hold" % (p, length))
        if batches[-1] and (len(batches[-1]) == CALL_FILES or size + length > CALL_BYTES):
            batches.append([])
            size = 0
        name = os.path.join(out, "docs", "%04d.json" % n)
        write_text(name, text)
        f = {"op": "set", "path": p, "file_path": name}
        if todo[p][1] is not None:
            f["ifVersion"] = todo[p][1]
        batches[-1].append(f)
        size += length
    calls = []
    for files in batches:
        if not files:
            continue
        # the same documents in the same call have the same key, so a call sent twice writes once
        mark = [[f["path"], f.get("ifVersion"), digest(expect[f["path"]])] for f in files]
        key = hashlib.sha256(json.dumps([slug, attempt, mark]).encode()).hexdigest()[:48]
        calls.append(
            {
                "tool": "db_write_files",
                "arguments": {"slug": slug, "files": files, "idempotencyKey": "move-deck-" + key},
            }
        )
    gone = ordered(p for p, (op, _) in todo.items() if op == "delete")
    for i in range(0, len(gone), CALL_FILES):
        ops = [
            {"op": "delete", "path": p, "ifVersion": todo[p][1]} for p in gone[i : i + CALL_FILES]
        ]
        calls.append({"tool": "db_write", "arguments": {"slug": slug, "ops": ops}})
    return calls


def due_table(docs):
    """{card id: [state, due, reviews]}"""
    return {
        k: [c.get("state") or "new", c.get("due"), reviews(c)] for k, c in of(docs, "cards").items()
    }


def cmd_plan(args):
    if not SLUG_RE.match(args.slug):
        raise Refused("--slug is the target artifact's id, not its link")
    out = new_folder(args.out)
    old, target = read_lists(args.old), read_lists(args.target)
    previous = load_plan(args.previous) if args.previous else None
    history = history_of(previous, args.previous) if previous else None
    if previous and previous["target"] != args.slug:
        raise Refused("--previous is the plan of another target")
    # settled on the day of the first plan, so that a second reading differs only where the deck does
    today = previous["today"] if previous else args.today
    counts, bad, notes = inventory(old)
    if bad and not args.accept_problems:
        raise Refused(
            "problems (%s): see `inventory`; put them right, or --accept-problems copies them as they are"
            % ", ".join("%s %d" % (k, len(v)) for k, v in sorted(bad.items()))
        )
    signing_there = sorted(p for p in target if not moving(p))
    if signing_there and not previous:
        raise Refused(
            "the target holds %s: signing is set up there only after the move" % signing_there[0]
        )
    files = deck_files(args.old_files, data_of(old, SUMMARY))

    sigs, state = list(of(old, "signatures").values()), data_of(old, SIGNING)
    settled = run_deck(
        "settle",
        cards=[d for _, d in sorted(of(old, "cards").items())],
        sigs=sigs,
        state=state,
        signing=files["signing"],
        today=today,
    )
    if settled["waiting"] and not args.signatures_merged:
        raise Refused(
            "%d of %d entries on claims are not in the bank yet: run the weekly merge first and read the "
            "deck again; --signatures-merged says that it has been done, or that they may be lost"
            % (len(settled["waiting"]), len(sigs))
        )
    want = {p: d["data"] for p, d in old.items() if moving(p)}
    for c in settled["changed"]:
        want["cards/" + c["id"]] = c

    # the proof: the old page opened on the deck as it is, against the new page opened on what is stored
    planned = {p: {"data": d} for p, d in want.items()}
    was = open_deck(old, files, today, sigs=sigs, state=state)
    now = open_deck(planned, files, today, new=True)
    ids, days = differ(was, now)
    if ids or days:
        raise Refused(
            "after the move %d cards and %d days' queues would not be as before: open the old deck once with a "
            "connection, so that it takes in what waits, and read it again (%s)"
            % (len(ids), len(days), ", ".join(ids[:SHOWN]))
        )

    todo, expect, kept, same, history = merge_targets(want, target, history, args.keep_new)
    os.makedirs(os.path.join(out, "docs"), mode=0o700, exist_ok=True)
    os.makedirs(os.path.join(out, "calls"), mode=0o700)
    calls = make_calls(todo, expect, out, args.slug, args.attempt)
    for n, c in enumerate(calls, 1):
        write_json(os.path.join(out, "calls", "%03d.json" % n), c)
    write_json(os.path.join(out, "batches.json"), calls)
    write_text(os.path.join(out, "expected.json"), stored_text(expect))
    changed = {"cards/" + i: w for i, w in settled["why"].items() if "cards/" + i not in kept}
    documents = {}
    for p, d in sorted(expect.items()):
        documents[p] = {"sha256": digest(d), "bytes": len(canonical(d))}
        if p in changed:
            documents[p]["changed"] = changed[p]
    left = {
        "signatures": len(sigs),
        "deck_signing": state is not None,
        "not_yet_in_the_bank": len(settled["waiting"]),
        "counted_by_the_old_page": settled["counts"],
        "cards_signed_here": len(settled["signed_here"]),
        "cards_aside_as_wrong": len(settled["wrong_aside"]),
    }
    manifest = {
        "schema": 1,
        "target": args.slug,
        "today": today,
        "documents": documents,
        "cards": due_table({p: {"data": d} for p, d in expect.items()}),
        "counts": counts,
        "left_out": left,
        "notes": notes,
        "problems": bad,
        "kept_in_target": kept,
        "history": history,
        "signing_in_use": bool(signing_there),
        "rounds_waiting": sorted(files["files"]["rounds"]),
    }
    write_json(os.path.join(out, "manifest.json"), manifest)
    return 0, {
        "ok": True,
        "documents": len(expect),
        "to_store": sum(op == "set" for op, _ in todo.values()),
        "to_delete": sum(op == "delete" for op, _ in todo.values()),
        "already_there": same,
        "kept_in_target": len(kept),
        "calls": len(calls),
        "cards": len(manifest["cards"]),
        "reviews": sum(c[2] for c in manifest["cards"].values()),
        "pictures": sum(p.startswith("figures/") for p in expect),
        "changed_cards": len(changed),
        "changed_ids": sorted(changed)[:SHOWN],
        "left_out": left,
        "rounds_waiting": len(manifest["rounds_waiting"]),
        "proof": "the same cards, due dates and set-aside cards, and %d days' queues" % DAYS,
        "out": out,
    }


# ---------------------------------------------------------------- files


def listed_files(path):
    """{served path: sha256 or None} from a saved answer of `list_files`."""
    outside, inside = unwrap(read_text(path), os.path.basename(path))
    out, stack = {}, list(outside) + list(inside)
    while stack:
        x = stack.pop()
        if isinstance(x, list):
            stack.extend(x)
        elif isinstance(x, dict):
            if isinstance(x.get("path"), str):
                if x["path"] in out:
                    raise Refused("%s is listed twice" % x["path"])
                out[x["path"]] = x.get("sha256")
            else:
                stack.extend(v for v in x.values() if isinstance(v, (list, dict)))
    if "index.html" not in out:
        raise Refused("%s lists no index.html: not the files of an artifact" % path)
    return out


def file_digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def cmd_files(args):
    if not SLUG_RE.match(args.slug):
        raise Refused("--slug is the target artifact's id, not its link")
    out = new_folder(args.out)
    old = read_lists(args.old)
    files = deck_files(args.old_files, data_of(old, SUMMARY))
    paths = files["paths"]
    there = {p: h for p, h in listed_files(args.listing).items() if p.startswith("cards/")}
    for what, found in (
        ("listed and not saved", sorted(set(there) - set(paths))),
        ("saved and not listed", sorted(set(paths) - set(there))),
        (
            "not what the list names (their sha256)",
            sorted(p for p, h in there.items() if p in paths and h != file_digest(paths[p])),
        ),
    ):
        if found:
            raise Refused("the old deck's files %s: %s" % (what, ", ".join(found[:SHOWN])))
    have = listed_files(args.target_listing)
    # the time from which only the owner could sign in the old deck says nothing of the new one
    index = {k: v for k, v in files["index"].items() if k != "signing"}
    text = json.dumps(index, ensure_ascii=False, indent=1) + "\n"
    new_index = os.path.join(out, "cards", "index.json")
    send, clash, same, size = [], [], 0, 0
    for p in sorted(paths, key=lambda x: (x == "cards/index.json", x)):
        is_index = p == "cards/index.json"
        body = (
            hashlib.sha256(text.encode("utf-8")).hexdigest() if is_index else file_digest(paths[p])
        )
        if p not in have:
            send.append({"as": p, "path": new_index if is_index else os.path.abspath(paths[p])})
            size += os.path.getsize(paths[p])
        elif have[p] == body:
            same += 1
        else:
            clash.append(p)
    if clash:
        raise Refused("already among the target's files, and different: %s" % ", ".join(clash))
    if len(send) > PUBLISH_FILES or size > PUBLISH_BYTES:
        # the index names the files: in two versions of the artifact a round could be missed
        raise Refused(
            "%d files, %d bytes: more than one publish_files call takes" % (len(send), size)
        )
    os.makedirs(os.path.join(out, "cards"), mode=0o700)
    write_text(new_index, text)
    arguments = os.path.join(out, "publish.json")
    write_json(arguments, {"slug": args.slug, "base_version": args.base_version, "files": send})
    return 0, {
        "ok": True,
        "to_publish": len(send),
        "already_there": same,
        "rounds": len(files["sessions"]),
        "rounds_read_already": sum(s in files["merged"] for s in files["sessions"]),
        "rounds_waiting": len(files["files"]["rounds"]),
        "signing_taken_out": "signing" in files["index"],
        "arguments": arguments,
    }


# ---------------------------------------------------------------- compare and changed


def ids_of(lists):
    return {k: {"n": len(v), "ids": v[:SHOWN]} for k, v in lists.items() if v}


def judge(expect, held, history, switched):
    """({what: [paths]} that is not as it should be, the learner's own changes, what is now seen to have
    arrived {path: reviews}). Before the switch (`switched` false) nobody works on the new page, so every
    difference counts. After it a difference is the learner's own only when it takes nothing away."""
    diff = {
        k: [] for k in ("missing", "extra", "different", "old_version_again", "not_seen_to_arrive")
    }
    own, seen = [], {}
    for p in sorted(set(expect) | set(held)):
        h = history.get(p) or {"old": None, "ours": [], "settled": None, "reviews": 0}
        e = digest(expect[p]) if p in expect else None
        t = digest(held[p]["data"]) if p in held else None
        card = p.startswith("cards/")
        if t == e:
            if t == h["old"]:
                seen[p] = len(log_of(expect[p]))
        elif t is None:
            if switched and picture_removed(p, held):
                own.append(p)
            else:
                diff["missing"].append(p)
        elif t in h["ours"]:  # a write not made, or an old version over the learner's
            what = "old_version_again" if h.get("theirs") else "different" if e else "extra"
            diff[what].append(p)
        elif not switched:
            diff["different" if e else "extra"].append(p)
        elif e is None:
            own.append(p)
        elif card and not builds_on(expect[p], held[p]["data"]):
            diff["different"].append(p)
        elif e == h["old"] and not arrived(p, h, expect[p], held[p]["data"]):
            diff["not_seen_to_arrive"].append(p)
        else:
            own.append(p)
            if e == h["old"]:
                seen[p] = len(log_of(expect[p]))
    return diff, own, seen


def cmd_compare(args):
    m = load_plan(args.plan)
    expect = read_json(os.path.join(args.plan, "expected.json"))
    if {p: digest(d) for p, d in expect.items()} != {
        p: d["sha256"] for p, d in m["documents"].items()
    }:
        raise Refused("the plan was changed after it was made: make it again")
    target = read_lists(args.target)
    held = {p: d for p, d in target.items() if moving(p)}
    diff, own, seen = judge(expect, held, history_of(m, args.plan), args.after_switch)
    if not (args.after_switch or m["signing_in_use"]):
        diff["signing"] = sorted(p for p in target if not moving(p))
    mine = {p[6:] for p in own if p.startswith("cards/")}
    was, now = m["cards"], due_table(held)
    both = sorted(i for i in was if i in now and i not in mine)
    diff["due"] = [i for i in both if was[i][1] != now[i][1]]
    diff["reviews"] = [i for i in both if was[i][2] != now[i][2]]
    # the queues, by the deck's own scripts: the old page's on the plan, with the learner's own changes on
    # it, the new page's on the target
    wanted = {p: {"data": d} for p, d in expect.items() if p not in own}
    wanted.update({p: held[p] for p in own if p in held})
    queue = None
    try:
        one = open_deck(wanted, None, args.today)
        two = open_deck(held, None, args.today, new=True)
        diff["queue_days"] = differ(one, two)[1]
        queue = [len(one["queue"][args.today]), len(two["queue"][args.today])]
    except Refused as e:
        diff["queue_days"] = [str(e)]
    ok = not any(diff.values())
    path = os.path.join(args.plan, ARRIVED)
    write_json(path, dict(read_json(path) if os.path.isfile(path) else {}, **seen))
    out = {
        "ok": ok,
        "same": ok and not own,
        "after_the_switch": args.after_switch,
        "day": args.today,
        "documents": [len(expect), len(held)],
        "cards": [len(was), len(now)],
        "reviews": [sum(c[2] for c in was.values()), sum(c[2] for c in now.values())],
        "queue": queue,
        "differences": ids_of(diff),
        "learners_own": {"n": len(own), "ids": own[:SHOWN]},
    }
    if args.save:
        write_json(args.save, out)
    return 0 if ok else 1, out


def cmd_changed(args):
    one, two = read_lists(args.old), read_lists(args.again)
    both = [p for p in sorted(one) if p in two]
    out = {
        "added": sorted(set(two) - set(one)),
        "removed": sorted(set(one) - set(two)),
        "changed": [p for p in both if digest(one[p]["data"]) != digest(two[p]["data"])],
    }
    same = not any(out.values())
    return 0 if same else 1, {
        "ok": same,
        "same": same,
        "documents": [len(one), len(two)],
        "written_again_unchanged": sum(
            p not in out["changed"]
            and any(one[p][k] != two[p][k] for k in ("version", "updatedAt"))
            for p in both
        ),
        "differences": ids_of(out),
    }


# ---------------------------------------------------------------- the old deck's page, closed

CLOSED = """<!DOCTYPE html>
<!-- SPDX-License-Identifier: MIT -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>CME Flashcards</title>
<style>
:root{--bg:#ffffff;--ink:#1d211f;--mut:#5d6461;--acc:#2f5a50;--on:#ffffff;color-scheme:light}
@media (prefers-color-scheme:dark){
:root{--bg:#171b1a;--ink:#e5e6e1;--mut:#a1aaa6;--acc:#9fbab0;--on:#14201c;color-scheme:dark}
}
:root[data-theme="light"]{--bg:#ffffff;--ink:#1d211f;--mut:#5d6461;--acc:#2f5a50;--on:#ffffff;color-scheme:light}
:root[data-theme="dark"]{--bg:#171b1a;--ink:#e5e6e1;--mut:#a1aaa6;--acc:#9fbab0;--on:#14201c;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:400 17px/1.55 "Public Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:36rem;margin:0 auto;padding:56px 20px 40px;
padding:calc(56px + env(safe-area-inset-top)) max(20px,env(safe-area-inset-right))
40px max(20px,env(safe-area-inset-left))}
h1{margin:0 0 12px;font:400 30px/1.2 Newsreader,Georgia,"Times New Roman",serif}
p{margin:0 0 24px;color:var(--mut)}
a{display:inline-flex;align-items:center;min-height:48px;padding:0 22px;border-radius:4px;
background:var(--acc);color:var(--on);font-weight:500;text-decoration:none}
a:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
</style>
</head>
<body>
<main>
<h1>Your cards have moved</h1>
<p>Every card, picture and review is now on your Clinical CME page.
This page is kept as a copy and can no longer review.</p>
<a href="{{URL}}" target="_blank" rel="noopener noreferrer">Go to your cards</a>
</main>
</body>
</html>
"""

RESTORE = """To open the old deck again (docs/moving-the-deck.md, "Going back"):
1. get_artifact on the old deck: note its version; `read` must be owner.
2. publish_files to it: index.html from the backup of the old deck's files, base_version from step 1,
   nothing else named. Every other file and the database are as they were.
3. The move never writes to its database, so the cards and reviews are those of the day of the move.
   Reviews made on the new page since then are only there.
4. After the switch only, before any round is saved: read the main page afresh into J/store at its
   version V, then
     python3 cme.py open --work J --store J/store --version V
     python3 cme.py settings --work J --deck-home own
   and publish the `files` it prints to the main page in one call. The old deck's link is the one the
   ledger kept (`cards_on_page.url`); --deck-url <link> only when it kept none.
"""


def cmd_closed_page(args):
    if args.restore:
        return 0, RESTORE.rstrip("\n")
    if not args.url or not args.out:
        raise Refused("closed-page takes --url and --out, or --restore")
    if not re.match(r"^https://[A-Za-z0-9.-]+/[^\s<>\"'\\#]*#cards$", args.url):
        raise Refused("--url is the main page's https link, opening the cards: it ends in #cards")
    write_text(args.out, CLOSED.replace("{{URL}}", html.escape(args.url, quote=True)))
    return 0, {"ok": True, "out": os.path.abspath(args.out)}


# ---------------------------------------------------------------- report


def many(n, one, more):
    return "%d %s" % (n, one if n == 1 else more)


def report_text(m, compared):
    c, left = m["counts"]["cards"], m["left_out"]
    changed = sum("changed" in d for d in m["documents"].values())
    rows = (
        ("Cards in the deck", c["in_the_deck"]),
        ("  not yet reviewed", c["new"]),
        ("  being learnt", c["learning"] + c["relearning"]),
        ("  in review", c["review"]),
        ("  of these, retired", c["retired"]),
        ("  of these, set aside", c["suspended"]),
        ("Deleted, can be brought back", c["deleted"]),
        ("Replaced by newer cards", c["laid_to_rest"]),
        ("Reviews", c["reviews"]),
        ("Pictures", m["counts"]["pictures"]),
    )
    lines = [
        "Your flashcards: the move to the Clinical CME page",
        "Read on %s. Each blank of an older card with several blanks counts as a card."
        % m["today"],
        "",
        "In the old deck",
    ]
    lines += ["  %-30s %5d" % r for r in rows]
    lines += [
        "",
        "To be stored on the new page: %s." % many(len(m["documents"]), "document", "documents"),
    ]
    if changed:
        lines.append(
            "%s stored as the old deck would have left it at its next opening, because of an entry of "
            "yours on its claim." % many(changed, "card is", "cards are each")
        )
    if m["rounds_waiting"]:
        lines.append(
            "%s of cards had not been taken in by the old deck: the new page takes them in."
            % many(len(m["rounds_waiting"]), "round", "rounds")
        )
    lines += ["", "Left behind on purpose"]
    if left["signatures"]:
        n = left["not_yet_in_the_bank"]
        lines += [
            "  %s made on cards. A signature counts only where you made it."
            % many(left["signatures"], "signature", "signatures"),
            "  The claims bank holds them%s." % (", but for %d" % n if n else " all"),
        ]
    else:
        lines.append("  Nothing.")
    if left["cards_signed_here"]:
        lines.append(
            "  %s signed by you there; the new page does not say so until the bank's word reaches it."
            % many(left["cards_signed_here"], "card was", "cards were")
        )
    lines += ["", "The comparison"]
    if compared is None:
        lines.append("  Not done yet.")
    elif compared.get("same") is True:
        lines += [
            "  Every document was read back from the new page and is the same.",
            "  Cards %d of %d; reviews %d of %d."
            % tuple(compared["cards"][::-1] + compared["reviews"][::-1]),
            "  On %s the same %s, in the same order. So on each of the %d days from then."
            % (compared["day"], many(compared["queue"][0], "card waits", "cards wait"), DAYS),
        ]
    elif compared.get("ok") is True:
        lines += [
            "  Read back from the new page after you began to use it: nothing is missing.",
            "  %s there are your own work since. Reviews then %d, now %d."
            % (
                many(compared["learners_own"]["n"], "difference", "differences"),
                compared["reviews"][0],
                compared["reviews"][1],
            ),
        ]
    else:
        lines.append(
            "  NOT the same: the move is not finished. The old deck still holds everything."
        )
        for k, v in sorted(compared.get("differences", {}).items()):
            lines.append("    %s: %d" % (k.replace("_", " "), v["n"]))
    lines += ["", "The old deck is not deleted. It can be opened again as it was."]
    return "\n".join(lines) + "\n"


def cmd_report(args):
    text = report_text(load_plan(args.plan), read_json(args.compared) if args.compared else None)
    write_text(args.out, text)
    return 0, {"ok": True, "out": os.path.abspath(args.out)}


# ---------------------------------------------------------------- main


def parser(today):
    ap = argparse.ArgumentParser(
        prog="maintain.py move-deck",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="step", required=True)

    def step(name, fn, *needed):
        s = sub.add_parser(name)
        s.set_defaults(step_fn=fn)
        for n in needed:
            s.add_argument(n, required=True)
        s.add_argument("--today", default=today)
        return s

    s = step("listed", cmd_listed, "--lists")
    s.add_argument("--count", action="append", default=[])
    s.add_argument("--ended", action="store_true")
    s = step("inventory", cmd_inventory, "--old")
    s.add_argument("--database-total", type=int)
    s = step("plan", cmd_plan, "--old", "--old-files", "--target", "--slug", "--out")
    s.add_argument("--signatures-merged", action="store_true")
    s.add_argument("--accept-problems", action="store_true")
    s.add_argument("--attempt", type=int, default=1)
    s.add_argument("--previous")
    s.add_argument("--keep-new", action="store_true")
    named = ("--old", "--old-files", "--listing", "--target-listing", "--slug", "--base-version")
    step("files", cmd_files, *named, "--out")
    s = step("compare", cmd_compare, "--plan", "--target")
    s.add_argument("--save")
    s.add_argument("--after-switch", action="store_true")
    step("changed", cmd_changed, "--old", "--again")
    s = step("closed-page", cmd_closed_page)
    s.add_argument("--url")
    s.add_argument("--out")
    s.add_argument("--restore", action="store_true")
    s = step("report", cmd_report, "--plan", "--out")
    s.add_argument("--compared")
    return ap


def run(argv, today=None):
    """(exit code, what to print) of one step; Refused when something is in doubt."""
    args = parser(today or dt.date.today().isoformat()).parse_args(argv)
    if not is_day(args.today):
        raise Refused("--today is a date, YYYY-MM-DD")
    if getattr(args, "keep_new", False) and not args.previous:
        raise Refused("--keep-new goes with --previous")
    return args.step_fn(args)


def cmd_move_deck(argv, today, cme):
    try:
        code, said = run(argv, today)
    except Refused as e:
        cme.die(str(e))
    print(said if isinstance(said, str) else json.dumps(said, ensure_ascii=False))
    return code
