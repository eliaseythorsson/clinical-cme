# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What a correction must pass before it counts; `fixes.py` applies those that do. For batches made
with the rules of #830 (`STRICT` in `base.py`); the batches finished before are read as they were.

- It names the claim by its id and by its text as it stands (`"old"`), never by a line's number.
- Two that change the same thing in one claim stop the step. A reader merges them: one more line
  with the whole result and `"merges": [the files]`.
- A claim given anew is refused where a claim of the run, the bank or a waiting correction says
  the same.
- A signed claim is never changed: `todo/owner_signed.jsonl` keeps what was proposed, for the owner.
- Whoever did not write it compares the new text with the old (`sheets/fixes.C.txt`, answers in
  `rev/fixes.C.jsonl`), unless the line says who has (`"compared"`). A move to another decision
  point leaves the text alone and needs no comparison.

`lost BATCH` lists the claims that three rounds left unsettled, each with its reviewers' last texts
and with what the run's claims, the bank and the waiting corrections say already."""

import collections
import glob
import hashlib
import json
import os

from .alike import FILLER, dropped, same_fact, words_of
from .base import ROUNDS, load, pc, read_json, rpath
from .context import page_of
from .layout import bank_for, batches, run_of, write_lines
from .state import of_document, standing

OLD_AT_LEAST = 25  # characters that must be given to find a line by its text
READ = ("statement", "kind", "locator")  # a change of these is compared with the old
CLOSE = 0.75  # the share of the shorter text's words that makes two claims close
SHOWN = 6  # claims shown beside a lost one at most


def squeezed(text):
    return " ".join(str(text or "").split())


def changes_of(row):
    """The fields a correction gives, as a claim holds them."""
    to = dict(row.get("to") or {})
    if "page" in to:
        to["locator"] = "p. %d" % int(to.pop("page"))
    if "statement" in to:
        to["statement"] = squeezed(to["statement"])
    return to


def waiting(run):
    """[(file, row)] of the run's corrections that a second reader did not refuse."""
    out = []
    for path in sorted(glob.glob(os.path.join(run, "fixes", "*.jsonl"))):
        out += [(os.path.basename(path), r) for r in load(path) if r.get("v") != "no"]
    return out


def is_signed(claim):
    return claim.get("standing") == "signed" or bool(claim.get("signed"))


# ---------------------------------------------------------------- one correction out of several


def clash(rows):
    """What the corrections of one claim disagree in: [field]. A mere move to another point says
    nothing against a drop."""
    given = collections.defaultdict(set)
    for _, r in rows:
        for k, v in changes_of(r).items():
            given[k].add(json.dumps(v, sort_keys=True))
    out = sorted(k for k, v in given.items() if len(v) > 1)
    if any(r.get("drop") for _, r in rows) and set(given) - {"point"}:
        out.append("drop")
    return out


def one_of(rows):
    """(the correction that several on one claim make, None), or (None, why they do not)."""
    merging = [(name, r) for name, r in rows if r.get("merges")]
    if len(merging) > 1:
        return None, "two lines merge the corrections of it"
    if merging:
        (name, last), files = merging[0], {n for n, _ in rows}
        missed = files - {name} - set(last["merges"])
        if missed:
            return None, "the merged line does not name " + ", ".join(sorted(missed))
        if last.get("drop"):
            return last, None
        to = {}
        for _, r in rows:
            to.update(changes_of(r))
        return dict(last, to=dict(to, **changes_of(last))), None
    bad = clash(rows)
    if bad:
        files = sorted({n for n, _ in rows})
        return None, 'corrected twice, differently (%s) in %s: merge them in one line, "merges"' % (
            ", ".join(bad),
            ", ".join(files),
        )
    out = {}
    for _, r in rows:
        to = dict(out.get("to") or {}, **changes_of(r))
        # who wrote the words, and who compared them, comes from the line that gives them
        told = {k: v for k, v in r.items() if k not in ("by", "compared") or touches(r)}
        out.update(told, to=to)
    return out, None


def touches(row):
    """Whether a correction changes what a reader of the old text must compare."""
    return bool(row.get("drop") or "new" in row or set(changes_of(row)) & set(READ))


def old_text_fits(row, texts):
    """None, or why the row does not name its claim by one of `texts`."""
    old = squeezed(row.get("old"))
    if len(old) < OLD_AT_LEAST:
        return '"old" must give the first %d or more characters of the claim' % OLD_AT_LEAST
    if not any(t.startswith(old) for t in texts):
        return "the claim's text is another than the one given as old"
    return None


# ---------------------------------------------------------------- said already


def said_in(folder, bank, meta_doc, doc):
    """[(where, id, statement)] of what is said of a document: the run's claims, the bank's, and
    the claims that waiting corrections add. `folder`: the batch that asks."""
    run = run_of(folder)
    out, rows = [], [x for x in waiting(run) if (x[1].get("unit") or "").split("-")[0] == doc]
    # a claim that is being dropped or reworded counts as its correction has it
    other = {r.get("id") for _, r in rows if r.get("drop") or "statement" in (r.get("to") or {})}
    own = os.path.basename(os.path.abspath(folder))
    for b in dict.fromkeys([own] + batches(run)):
        if doc in read_json(os.path.join(run, b, "meta.json"), {"docs": {}})["docs"]:
            mine = [c for d, _, c in standing(os.path.join(run, b)) if d == doc]
            out += [(b, c["id"], c["statement"]) for c in mine if c["id"] not in other]
    out += [("bank", c["id"], c["statement"]) for c in of_document(bank, meta_doc)]
    for name, r in rows:
        text = squeezed((r.get("new") or r.get("to") or {}).get("statement"))
        if text:
            out.append((name, r.get("id") or "", text))
    return out


def alike_in(statement, said):
    """[(share of words, where, id, statement)] of what comes near a statement, nearest first."""
    mine, out = set(words_of(statement)) - FILLER, {}
    for where, cid, text in said:
        words = set(words_of(text)) - FILLER
        small = min(len(mine), len(words))
        share = len(mine & words) / float(small) if small else 0
        if share >= 0.5:
            out.setdefault(text, (round(share, 2), where, cid, text))
    return sorted(out.values(), key=lambda x: -x[0])


def said_already(statement, said):
    """Where the same is said already, or None."""
    return next((w + " " + i for w, i, text in said if same_fact(statement, text)), None)


# ---------------------------------------------------------------- the old text beside the new


class Comparison:
    """The corrected claims of a batch that somebody else has to compare with their old text."""

    def __init__(self, folder):
        self.folder, self.items = folder, []
        self.answers = {}
        for r in load(os.path.join(folder, "rev", "fixes.C.jsonl")):
            self.answers[(r.get("id"), r.get("text"))] = r

    def add(self, cid, unit, old, new, by, compared=None, why=None):
        """`old`, `new`: a claim or None (added, dropped); [why it is refused]."""
        text = json.dumps([[c and c.get(k) for k in READ] for c in (old, new)], ensure_ascii=False)
        code = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        if not by:
            return ['"by" must say who wrote it']
        if compared:
            return ["compared by its own writer"] if compared == by else []
        said = self.answers.get((cid, code))
        if said is None:
            self.items.append((cid, unit, code, old, new, by, why))
            return []
        if said.get("by") in (None, "", by):
            return ["compared by its own writer, or by nobody named"]
        if said.get("v") != "ok":
            return ["the reader who compared it says no: %s" % (said.get("why") or "no reason")]
        return []

    def write(self):
        lines = ["CORRECTIONS TO COMPARE: %d" % len(self.items)]
        for cid, unit, code, old, new, by, why in self.items:
            lines += ["", "=== %s | %s | text %s | written by %s" % (cid, unit, code, by)]
            for name, c in (("old", old), ("new", new)):
                said = "[%s | p. %s] %s" % (c["kind"], page_of(c), c["statement"]) if c else "none"
                lines.append("%s: %s" % (name, said))
            if old and new:
                exact, turns, words = dropped(old["statement"], new["statement"])
                lines.append("gone from the old: %s" % (", ".join(exact + turns + words) or "-"))
            if why:
                lines.append("why: " + squeezed(why))
        write_lines(os.path.join(self.folder, "sheets", "fixes.C.txt"), lines)


# ---------------------------------------------------------------- what three rounds left


def lost_claims(folder):
    """[{"unit", "page", "statement", "why", "last": [the reviewers' last texts]}]."""
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "left", "*.jsonl"))):
        unit, n = os.path.basename(path)[: -len(".jsonl")].rsplit(".", 1)
        rows = [r for r in load(path) if str(r.get("why")).startswith("not settled")]
        if not rows or int(n) != ROUNDS:
            continue
        number = {c["statement"]: i for i, c in enumerate(load(rpath(folder, ROUNDS, unit)), 1)}
        texts = collections.defaultdict(list)
        for which in "AB":
            for v in load(os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, ROUNDS, which))):
                text = squeezed((v.get("to") or {}).get("statement"))
                if text:
                    texts[v.get("n")].append(text)
        for r in rows:
            row = {k: r.get(k) for k in ("point", "kind", "page", "statement", "why")}
            out.append(dict(row, unit=unit, last=texts[number.get(r["statement"])]))
    return out


def lost(folder, bank):
    """Writes `todo/lost_<batch>.txt`; counts."""
    run, meta = run_of(folder), read_json(os.path.join(folder, "meta.json"), {})
    said, lines, n = {}, [], collections.Counter()
    for r in lost_claims(folder):
        doc = meta["units"][r["unit"]]["doc"]
        if doc not in said:
            said[doc] = said_in(folder, bank, meta["docs"][doc], doc)
        texts = [r["statement"]] + r["last"]
        near = {}
        for t in texts:
            for x in alike_in(t, said[doc]):
                near.setdefault(x[3], x)
        near = sorted(near.values(), key=lambda x: -x[0])[:SHOWN]
        same = next((w for w in (said_already(t, said[doc]) for t in texts) if w), None)
        n["lost"] += 1
        n["said already"] += bool(same)
        n["something close"] += bool(near) and near[0][0] >= CLOSE and not same
        lines += ["", "=== %s p. %s | %s | %s" % (r["unit"], r["page"], r["point"], r["kind"])]
        lines += ["left: " + r["statement"], r["why"]] + ["last text: " + t for t in r["last"]]
        lines += ["SAID ALREADY: " + same] if same else []
        lines += ["near (%s %s): %s" % (where, cid, t) for _, where, cid, t in near]
        lines += [] if near else ["nothing near it in the run, the bank or the corrections"]
    name = "lost_%s.txt" % os.path.basename(os.path.abspath(folder))
    write_lines(os.path.join(run, "todo", name), lines)
    return dict(n)


# ---------------------------------------------------------------- commands


def _lost_args(p):
    p.add_argument("folder")
    p.add_argument("--bank")


def _lost(a):
    bank = pc.bank_claims(a.bank or bank_for(os.path.join(run_of(a.folder), "x")))
    print(json.dumps(lost(a.folder, bank)))
    return 0


COMMANDS = {"lost": (_lost_args, _lost, "what was left unsettled, beside what is said already")}
