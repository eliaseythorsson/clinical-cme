# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Corrections to claims, before and after they are finished.

`mend FILE` rephrases lines of a reader's or reviewer's own file. It reads JSON lines on stdin,
{"old": "<the first 25 or more characters of the statement as it stands>", "new": "<the new
statement>"} or {"old": "...", "to": {field: value}}, and changes a line only when exactly one
begins so: a line number once put good claims under other claims' text. All or nothing.

`fixes BATCH` turns the corrections of finished claims, read by a second reader and kept in the
run's `fixes/*.jsonl`, into the batch's `amend.jsonl`, which `file` applies. A correction is
{"batch", "unit", "id", "to": {"statement"|"point"|"page"|"kind"}, "why"}, or with `"drop": true`,
or with `"new": {a reader's line}` in place of `id`. The files are taken in the order of their
names, so a later one wins, but a claim once dropped stays dropped. A `TWIN GONE` line names a
dropped claim for which another was left out: nothing then says the fact. If it is true, bring the
other back with {"batch", "unit", "id", "keep": true}; if it was wrong too, drop it. Each changed or
new claim goes through the reader's full check, and a changed page changes the address with it. The
claim that stays of two judged the same takes over the strength that only the other names (batches
made before #829; since then the one that stays has it). Printed:
ids, pages, figures and counts, never a guideline's words: a claim refused goes with its reasons,
and the words it copied, to `todo/refused_<batch>.jsonl`, and nothing is written while one is
refused. An `OVERWRITTEN` line names a claim that two files give a new wording: read both. Without
`--write` it only looks.

A batch made since #830 is held to more (`corrections.py`): each line names the claim's old text and
its writer, two that differ stop the step, and what nobody else has compared goes on a sheet.

`late` names verdicts changed after their round had closed, which the settled result does not
hold."""

import collections
import glob
import json
import os
import sys

from .alike import ANY_STRENGTH, STRENGTH
from .base import (
    ROUNDS,
    as_line,
    claim_id,
    load,
    pc,
    read_json,
    rpath,
    save,
    strict,
    write_json,
)
from .checker import checkers, checking_args, unquoted
from .context import page_of
from .corrections import (
    APPLIED,
    OLD_AT_LEAST,
    READ,
    Comparison,
    changes_of,
    is_signed,
    not_changed_so,
    one_of,
    said_already,
    said_in,
    set_aside,
    squeezed,
    state_of,
    touches,
    waiting,
    wrong_claim,
)
from .filing import clone_for, judged_bank
from .layout import bank_for, batches, run_of
from .state import finals
from .twins import code_of, twins, verdicts_of
from .units import page_url

ROOM = 440  # a claim longer than this takes no bracket over


# ---------------------------------------------------------------- one's own lines


def slot(row):
    """The part of a line that holds a statement: a verdict's `to`, an added fact's `new`."""
    for k in ("to", "new"):
        if isinstance(row.get(k), dict):
            return row[k]
    return row


def mend(rows, edits):
    """Applies `edits` to `rows` in place. [problems]; with one, nothing is to be saved."""
    bad = []
    for e in edits:
        old = str(e.get("old") or "")
        hit = [r for r in rows if str(slot(r).get("statement", "")).startswith(old)]
        if len(old) < OLD_AT_LEAST:
            bad.append("%r is too short to find a line by" % old)
        elif len(hit) != 1:
            bad.append("%d lines begin with %r" % (len(hit), old[:50]))
        else:
            to = dict(e.get("to") or {})
            if "new" in e:
                to["statement"] = e["new"]
            slot(hit[0]).update(to)
    return bad


# ---------------------------------------------------------------- finished claims


class Fixes:
    """The corrections of one batch, gathered into the rows of its `amend.jsonl`."""

    def __init__(self, folder, of):
        self.folder, self.of = folder, of
        self.meta = read_json(os.path.join(folder, "meta.json"), {})
        self.where = {
            c["id"]: (unit, dict(c)) for unit in self.meta["units"] for c in finals(folder, unit)
        }
        self.amend, self.n = {}, collections.Counter()
        self.said, self.refused = [], []
        self.owner = []  # corrections of signed claims, which nobody but the owner changes
        self.comparison = Comparison(folder)
        self._worded = {}

    def to(self, cid):
        row = self.amend.setdefault(cid, {"id": cid, "to": {}})
        return row.setdefault("to", {})

    def add(self, row, path):
        """One correction of the file `path`."""
        name = os.path.basename(path)
        if "new" in row:
            doc = self.meta["units"][row["unit"]]["doc"]
            claim, bad = self.of(doc).claim(row["unit"], row["new"])
            if bad:
                new = row["new"]
                self.refuse(row["unit"], None, new.get("statement"), bad, new.get("page"))
                return None
            claim.pop("gate", None)
            self.note(row["unit"], claim["id"], claim)
            self.amend[claim["id"]] = {"doc": doc, "new": claim}
            self.n["new"] += 1
            return claim
        cid = row["id"]
        if cid not in self.where:
            self.n["not final"] += 1
            self.said.append("NOT FINAL %s (%s)" % (cid, name))
            return
        if "drop" in self.amend.get(cid, {}):
            # dropped as wrong or as said already: a later file, a moved place above all, must not
            # bring it back
            self.n["already dropped"] += 1
            self.said.append("DROPPED BEFORE %s: %s changes nothing" % (cid, name))
            return
        if row.get("drop"):
            self.amend[cid] = {"id": cid, "drop": True}
            self.n["dropped"] += 1
            return
        if row.get("keep"):
            self.amend.setdefault(cid, {"id": cid})["keep"] = True
            self.n["kept"] += 1
        to = dict(row.get("to") or {})
        if "page" in to:
            to["locator"] = "p. %d" % int(to.pop("page"))
        claim = self.where[cid][1]
        change = {k: v for k, v in to.items() if claim.get(k) != v}
        if "statement" in change:
            if self._worded.get(cid, name) != name:
                self.n["overwritten"] += 1
                self.said.append("OVERWRITTEN %s: %s by %s" % (cid, self._worded[cid], name))
            self._worded[cid] = name
        if change:
            claim.update(change)
            self.to(cid).update(change)
            self.n["mended"] += 1

    def copy_strength(self, bank):
        """Of two claims judged one fact, the one that stays names the strength that only the
        other named. `bank`: the claims the pairs were judged against; a document whose verdicts
        answer to other pairs gives nothing."""
        for doc in self.meta["docs"]:
            rows = load(verdicts_of(self.folder, doc))
            pairs = twins(self.folder, doc, self.meta, bank) if rows else []
            if not pairs or rows[0] != {"sheet": code_of(pairs)}:
                self.n["pairs not judged"] += bool(pairs)
                continue
            for r in rows[1:]:
                a, b, kind = pairs[r["p"] - 1]
                if r["v"] != "same" or kind == "bank":
                    continue
                keep, gone = (a, b) if r["keep"] == "a" else (b, a)
                mine = self.amend.get(gone["id"], {})
                if "drop" in self.amend.get(keep["id"], {}) and not set(mine) & {"drop", "keep"}:
                    self.n["twin gone"] += 1
                    self.said.append(
                        "TWIN GONE %s: dropped, and %s was left out for it"
                        % (keep["id"], gone["id"])
                    )
                claim = self.where[keep["id"]][1]
                found = STRENGTH.findall(gone["statement"])
                st = claim["statement"].rstrip()
                if (
                    not strict(self.meta)  # there the one that stays has it already: `votes`
                    and len(found) == 1
                    and not ANY_STRENGTH.search(st)
                    and claim["kind"] == gone["kind"]
                    and len(st) < ROOM
                    and ";" not in st
                    and "drop" not in self.amend.get(keep["id"], {})
                ):
                    claim["statement"] = "%s (%s)." % (st[:-1] if st[-1:] == "." else st, found[0])
                    self.to(keep["id"])["statement"] = claim["statement"]
                    self.n["strength copied"] += 1

    def set_aside(self):
        """Names a dropped claim for which another was set aside before anybody judged it."""
        for doc, d in self.meta["docs"].items():
            for name in [doc] + ["%s.2" % u for u in d["units"]]:
                for r in load(os.path.join(self.folder, "dups", name + ".jsonl")):
                    if "drop" in self.amend.get(r.get("for"), {}):
                        self.n["twin gone"] += 1
                        self.said.append(
                            "TWIN GONE %s: dropped, and one that said the same was set aside for it"
                            " unjudged (dups/%s.jsonl): if true, give it anew" % (r["for"], name)
                        )

    def check(self):
        """The reader's full check of every claim that was changed, and its page's address."""
        for cid, row in self.amend.items():
            to = row.get("to")
            if not to:
                continue
            unit, claim = self.where[cid]
            doc = self.meta["units"][unit]["doc"]
            if "locator" in to:
                to["url"] = claim["url"] = page_url(self.meta["docs"][doc], page_of(claim))
                self.n["page moved"] += 1
            bad = self.of(doc).claim(unit, as_line(claim))[1]
            # a correction may cite the page of another unit, where the fact really stands
            bad = [b for b in bad if "is not in this unit" not in b]
            if bad:
                self.refuse(unit, cid, claim["statement"], bad, page_of(claim))
            else:
                self.note(unit, cid, claim)

    def compare(self, first, wrote):
        """What nobody but its writer has compared with the old text goes on a sheet. `first`:
        the claims before their corrections, `wrote`: {id: [the corrections that touch it]}."""
        for cid, row in self.amend.items():
            new, lines = row.get("new"), []
            unit, claim = self.where[new["id"] if new else cid]
            old, now = None if new else first[cid], None if row.get("drop") else claim
            if old and now and all(old.get(k) == now.get(k) for k in READ):
                continue
            for r in wrote.get(cid, ()):
                gives = None if r.get("drop") else dict(first[cid], **changes_of(r))
                lines.append((r, gives))
            why = "; ".join(dict.fromkeys(squeezed(r["why"]) for r, _ in lines if r.get("why")))
            agreed, bad = self.comparison.add(cid, unit, old, now, lines, why)
            if agreed and now:
                row["agreed"] = agreed
            if bad:
                self.refuse(unit, cid, claim["statement"], bad)
        if self.comparison.items:
            self.n["to compare"] = len(self.comparison.items)

    def note(self, unit, cid, claim):
        doc = self.meta["units"][unit]["doc"]
        for x in self.of(doc).notes(unit, claim):
            self.n["notes"] += 1
            self.said.append("NOTE %s: %s" % (cid, x))

    def refuse(self, unit, cid, statement, why, page=None):
        self.n["refused"] += 1
        name = cid or "a new claim of " + unit
        at = " p. %s" % page if page else ""
        self.said.append("REFUSED %s%s: %s" % (name, at, "; ".join(unquoted(why))))
        row = {"batch": os.path.basename(os.path.abspath(self.folder)), "unit": unit, "id": cid}
        self.refused.append(dict(row, statement=statement, why=why))


def gather(folder, of, bank, filed=()):
    """`Fixes` of a batch, complete and checked. `bank`: the claims its pairs were judged against;
    `filed`: those of the bank filed into."""
    out = Fixes(folder, of)
    name = os.path.basename(os.path.abspath(folder))
    run = run_of(folder)
    all_of_run = waiting(run)
    lines = collections.Counter((str(r.get("batch")), f) for f, r in all_of_run)
    for other in sorted({b for b, _ in lines} - {name}):
        if not os.path.isfile(os.path.join(run, other, "meta.json")):
            files = ["%s, %d lines" % (f, n) for (b, f), n in sorted(lines.items()) if b == other]
            out.n["no such batch"] += 1
            out.said.append(
                "NO SUCH BATCH %s (%s): they change nothing" % (other, "; ".join(files[:5]))
            )
    rows = [(f, r) for f, r in all_of_run if r.get("batch") == name]
    signed = {c["id"] for c in filed if is_signed(c)}
    for f, r in rows:
        if r.get("id") in signed:
            out.owner.append(dict(r, file=f))
            out.n["signed, for the owner"] += 1
    rows = [(f, r) for f, r in rows if r.get("id") not in signed]
    if strict(out.meta):
        return gather_strictly(out, rows, bank, filed)
    for f, r in rows:
        out.add(r, f)
    out.copy_strength(bank)
    out.set_aside()
    out.check()
    return out


def gather_strictly(out, rows, bank, filed):
    """The corrections of a batch made under #830: each passes what `corrections.py` asks."""
    wrote, said = {}, {}
    # claims given anew first: another correction may speak of one of them
    for f, r in rows:
        if "new" not in r:
            continue
        doc = out.meta["units"][r["unit"]]["doc"]
        if doc not in said:
            said[doc] = said_in(out.folder, filed, out.meta["docs"][doc], doc)
        text = squeezed(r["new"].get("statement"))
        # the line itself is among the waiting ones, and once written among the batch's claims
        mine, others = (f, "", text), list(said[doc])
        if mine in others:
            others.remove(mine)
        cid = claim_id(r["new"].get("point"), text)
        others = [x for x in others if x[1] != cid]
        there = said_already(text, others)
        if there:
            if there.split()[0] in {x for x, _ in rows}:
                there += "; one of the two lines must go"
            out.refuse(r["unit"], None, text, ["said already: " + there])
            continue
        claim = out.add(r, f)
        if claim:
            out.where[claim["id"]] = (r["unit"], claim)
            wrote[claim["id"]] = [r]
    by_id = collections.defaultdict(list)
    for f, r in rows:
        if "new" not in r:
            by_id[r.get("id")].append((f, r))
    first = {cid: dict(c) for cid, (_, c) in out.where.items()}
    for cid, mine in by_id.items():
        unit = mine[0][1].get("unit")
        if cid not in out.where:
            out.refuse(unit, cid, None, ["no finished claim of this batch"])
            continue
        why = next((x for x in (not_changed_so(r) for _, r in mine) if x), None)
        asks = [r for _, r in mine if r.get("to") or r.get("drop")]
        why = why or wrong_claim(first[cid]["statement"], asks)
        row, why = (None, why) if why else one_of(mine)
        if why:
            out.refuse(unit, cid, first[cid]["statement"], [why])
            continue
        if row.get("merges"):
            for f, gone in set_aside(mine, row):
                out.said.append("MERGED %s: %s of %s set aside" % (cid, ", ".join(gone), f))
        out.add(row, ", ".join(sorted({f for f, _ in mine})))
        moved = [f for f, r in mine if row.get("drop") and not r.get("drop")]
        if moved and not row.get("merges"):
            out.said.append("DROPPED BEFORE %s: %s changes nothing" % (cid, ", ".join(moved)))
        wrote[cid] = wrote.get(cid, []) + [r for _, r in mine if touches(r)]
    out.copy_strength(bank)
    out.set_aside()
    out.check()
    out.compare(first, wrote)
    return out


# ---------------------------------------------------------------- verdicts that came late


def late_verdicts(folder):
    """[{"unit", "round", "reviewer", "n", "v", "id"}] of verdict files changed after their round
    was settled, for the lines whose change the settled result does not hold."""
    out = []
    for log_path in sorted(glob.glob(os.path.join(folder, "log", "*.jsonl"))):
        unit, n = os.path.basename(log_path)[: -len(".jsonl")].rsplit(".", 1)
        n, closed = int(n), os.path.getmtime(log_path)
        paths = [os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, x)) for x in "AB"]
        paths = [p for p in paths if os.path.isfile(p) and os.path.getmtime(p) > closed]
        if not paths:
            continue
        claims = load(rpath(folder, n, unit))
        what = {r["id"]: r["what"] for r in load(log_path) if "id" in r}
        later = {
            c["statement"] for k in range(n + 1, ROUNDS + 2) for c in load(rpath(folder, k, unit))
        }
        final = {c["statement"] for c in finals(folder, unit)}
        for path in paths:
            for r in load(path):
                if "n" not in r or r.get("v") == "ok" or not 1 <= r["n"] <= len(claims):
                    continue
                c = claims[r["n"] - 1]
                new = " ".join(str((r.get("to") or {}).get("statement") or "").split())
                stands = what.get(c["id"]) in ("ok", None) and c["statement"] in final
                if stands or (new and new not in later | final):
                    row = {"unit": unit, "round": n, "reviewer": path[-7], "n": r["n"]}
                    out.append(dict(row, v=r["v"], id=c["id"]))
    return out


# ---------------------------------------------------------------- commands


def _mend(a):
    try:
        rows = load(a.file)
        edits = [json.loads(x) for x in sys.stdin if x.strip()]
    except ValueError as e:
        print("NOTHING CHANGED: not JSON lines: %s" % e)
        return 1
    bad = mend(rows, edits)
    if bad:
        print("NOTHING CHANGED: " + " | ".join(bad))
        return 1
    save(os.path.abspath(a.file), rows)
    print("%d changed" % len(edits))
    return 0


def _fixes_args(p):
    p.add_argument("folder")
    p.add_argument("--write", action="store_true")
    p.add_argument("--judged-on")
    p.add_argument("--bank")
    checking_args(p)


def _fixes(a):
    of = checkers(a.folder, a.from_index, a.date, a.blueprint)
    judged = judged_bank(a.folder, bank_for(a.folder, a.bank), a.judged_on)
    into = clone_for(run_of(a.folder), a.bank)
    bank = pc.bank_claims(judged)
    got = gather(a.folder, of, bank, bank if into == judged else pc.bank_claims(into))
    for line in got.said:
        print(line)
    if got.refused:
        batch = os.path.basename(os.path.abspath(a.folder))
        save(os.path.join(run_of(a.folder), "todo", "refused_%s.jsonl" % batch), got.refused)
    if got.owner:
        path = os.path.join(run_of(a.folder), "todo", "owner_signed.jsonl")
        name = got.owner[0]["batch"]
        save(path, [r for r in load(path) if r["batch"] != name] + got.owner)
    if strict(got.meta):
        got.comparison.write()
    write = a.write and not got.refused and not got.comparison.items
    if write:
        save(os.path.join(a.folder, "amend.jsonl"), list(got.amend.values()))
        write_json(os.path.join(a.folder, APPLIED), {"of": state_of(a.folder)})
    print(json.dumps(dict(got.n, written=write)))
    return 1 if got.refused or (a.write and not write) else 0


def _late_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="*", help="default: all")


def _late(a):
    found = 0
    for name in a.batches or batches(a.folder):
        for r in late_verdicts(os.path.join(a.folder, name)):
            print(json.dumps(dict(r, batch=name)))
            found += 1
    return 1 if found else 0


COMMANDS = {
    "mend": (lambda p: p.add_argument("file"), _mend, "rephrase lines found by their old text"),
    "fixes": (_fixes_args, _fixes, "second-read corrections into a batch's amend.jsonl"),
    "late": (_late_args, _late, "verdicts changed after their round had closed"),
}
