# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Finished claims written into a clone of the owner's private claims bank.

`file` writes the final claims of finished documents, each in its sub-topic's file; a document with
a unit unsettled or a pair unjudged is refused whole. With `--useful-first`, only the claims a
physician acts on: every recommendation, dose, threshold and test accuracy, and of the rest those
an agent sorted as "bank"; the others go to `filed/<doc>.held.jsonl`, checked and ready.
`amend.jsonl` (made by `fixes`) holds the corrections: {"id": "...", "to": {...}},
{"id": "...", "drop": true}, {"id": "...", "keep": true} (not left out for its twin) or
{"doc": "...", "new": {a whole claim}}.

**`--judged-on`**: the pairs of a document answer to the bank as it was when they were judged; the
bank filed into may have changed since. Default: the batch's own `bank/`, else `judged_on` of the
run's run.json, else the bank filed into.

`file-all` files the batches of a run in turn, the text batches before the picture batches: a claim
of a table is left out for its twin only when that twin is in the bank."""

import collections
import json
import os

from .alike import dedupe
from .base import names_of, pc, read_json, save, strict
from .corrections import not_applied
from .layout import bank_for, is_pictures, run_of, setting
from .sorting import USEFUL_KINDS, sorted_out
from .state import amended, amendments, finals, of_document, settled
from .twins import same_pairs, set_aside_for, twins, verdicts_of, votes


def judged_bank(folder, bank, given=None):
    """The folder of the bank a batch's pairs were judged against."""
    own = os.path.join(folder, "bank")
    if given:
        return given
    return own if os.path.isdir(own) else setting(run_of(folder), "judged_on") or bank


def left_out(out, same, in_bank):
    """(ids left out, ids that stay after all). `same`: [(the claim that gives way, the one that
    says it, "b" or "bank")]. A claim is left out only while the one that says it stands: one of
    the bank that is really in the bank filed into, or one of the batch that is not left out, or
    that gives way in turn to one that stands. A twin that was held back or not filed yet must not
    take the fact with it. Of a chain with nothing left at its end, its last claim comes back."""
    to = collections.defaultdict(list)
    for gone, says, kind in same:
        to[gone["id"]].append((says["id"], kind))
    stay = set(out)

    def said(cid, seen):
        for other, kind in to[cid]:
            if other in in_bank if kind == "bank" else other not in stay:
                return True
            if kind != "bank" and other not in seen and said(other, seen | {other}):
                return True
        return False

    while True:
        bare = {cid for cid in stay if not said(cid, {cid})}
        if not bare:
            return stay, out - stay
        ends = {cid for cid in bare if not any(o in bare for o, k in to[cid] if k != "bank")}
        stay -= ends or {min(bare)}


def write_into(bank, by_sub):
    """Adds {sub-topic: [claim]} to the bank's files."""
    for sub, claims in sorted(by_sub.items()):
        path = os.path.join(bank, "claims", sub.split("-")[0], sub + ".jsonl")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text if not text or text.endswith("\n") else text + "\n")
            for c in sorted(claims, key=lambda c: (c["point"], c["source"]["title"], c["id"])):
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")


def file_claims(folder, bank, names, date, useful_first=False, judged_on=None):
    """Writes the final claims of `names` into a clone of the bank. Returns (counts, refused).
    `filed/<doc>.jsonl` lists the claims not written because the bank or the batch says the
    same; `"nowhere": true`: set aside before the review for a claim of the bank that the bank
    filed into does not hold."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    held = pc.bank_claims(bank)
    in_bank = {c["id"] for c in held}
    ids = set(in_bank)
    judged_on = judged_bank(folder, bank, judged_on)
    then = held if judged_on == bank else pc.bank_claims(judged_on)
    by_sub, refused, n = collections.defaultdict(list), {}, collections.Counter()
    # corrections, read by a second reader: applied as the claims are written, since the judged
    # pairs answer to the statements as they were
    amend, more = amendments(folder)
    late = strict(meta) and not_applied(folder)
    for doc in names:
        d = meta["docs"][doc]
        if late:
            refused[d["tag"]] = ["corrections that `fixes --write` has not applied"]
            continue
        open_units = [u for u in d["units"] if not settled(folder, u, meta["units"][u]["code"])]
        if open_units:
            refused[d["tag"]] = open_units
            continue
        claims = [c for u in d["units"] for c in finals(folder, u)]
        pairs = twins(folder, doc, meta, then)
        out, bad = votes(verdicts_of(folder, doc), pairs, strict(meta))
        if bad:
            refused[d["tag"]] = ["pairs: " + b for b in bad]
            continue
        hold = set()
        if useful_first:
            hold, bad = sorted_out(os.path.join(folder, "rev", doc + ".S.jsonl"), claims)
            if bad:
                refused[d["tag"]] = ["sorting: " + b for b in bad]
                continue
        out, lost = left_out(out, same_pairs(verdicts_of(folder, doc), pairs), in_bank)
        out -= {i for i in out if amend.get(i, {}).get("keep")}
        n["twin not in the bank"] += len(lost)
        n["twins"] += len(out)
        kept, twice = dedupe([c for c in claims if c["id"] not in out], of_document(held, d))
        kept = amended(kept, amend) + [r["new"] for r in more if r["doc"] == doc]
        if useful_first:
            hold |= {r["new"]["id"] for r in more if r["new"]["kind"] not in USEFUL_KINDS}
        n["twice"] += len(twice)
        # a claim that stands in for one a physician acts on is not held back
        stands = [(c, o) if o["id"] in out else (o, c) for c, o, _ in pairs]
        stands = [(k["id"], g) for k, g in stands if g["id"] in out]
        stands += [(k["id"], g) for g, k in twice]
        hold -= {k for k, g in stands if g["id"] not in hold}
        save(
            os.path.join(folder, "filed", doc + ".held.jsonl"),
            [c for c in kept if c["id"] in hold],
        )
        nowhere = set_aside_for(folder, doc, in_bank)
        if nowhere:
            n["set aside for a claim not in the bank"] += len(nowhere)
        said = [{"id": c["id"], "twin": k["id"]} for c, k in twice]
        said += [dict(r, nowhere=True) for r in nowhere]
        save(os.path.join(folder, "filed", doc + ".jsonl"), said)
        for c in kept:
            if c["id"] in ids:
                n["held"] += 1
                continue
            if c["id"] in hold:
                n["for_later"] += 1
                continue
            ids.add(c["id"])
            c = dict(c, checked=date)
            c.pop("gate", None)
            c.pop("about", None)
            by_sub[c["point"].split("#")[0]].append(c)
            n["claims"] += 1
        n["documents"] += 1
    write_into(bank, by_sub)
    n["files"] = len(by_sub)
    return dict(n), refused


# ---------------------------------------------------------------- commands


def _filing_args(p):
    p.add_argument("--bank")
    p.add_argument("--date", type=pc.day_arg, default=pc.today())
    p.add_argument("--useful-first", action="store_true")
    p.add_argument("--judged-on", help="the bank as it was when the pairs were judged")


def _file_args(p):
    p.add_argument("folder")
    p.add_argument("--docs", nargs="*", default=[])
    _filing_args(p)


def clone_for(run_or_batch, given):
    """The clone filed into: never a batch's own copy of a bank."""
    return given or bank_for(os.path.join(run_or_batch, "x"))


def _file(a):
    names = names_of(a.folder, a.docs)
    bank = clone_for(run_of(a.folder), a.bank)
    done, refused = file_claims(a.folder, bank, names, a.date, a.useful_first, a.judged_on)
    print(json.dumps({"filed": done, "refused": refused}, indent=1, ensure_ascii=False))
    return 1 if refused else 0


def _file_all_args(p):
    p.add_argument("folder", help="the run folder")
    p.add_argument("batches", nargs="+")
    _filing_args(p)


def _file_all(a):
    folders = [os.path.join(a.folder, b) for b in a.batches]
    code = 0
    for folder in sorted(folders, key=is_pictures):
        bank = clone_for(a.folder, a.bank)
        names = names_of(folder, [])
        # a batch with a bank of its own was judged against that one, whatever the others were
        judged = None if os.path.isdir(os.path.join(folder, "bank")) else a.judged_on
        done, refused = file_claims(folder, bank, names, a.date, a.useful_first, judged)
        code = 1 if refused else code
        got = {"batch": os.path.basename(folder), "filed": done, "refused": refused}
        print(json.dumps(got, ensure_ascii=False))
    return code


COMMANDS = {
    "file": (_file_args, _file, "finished claims written into a clone of the bank"),
    "file-all": (_file_all_args, _file_all, "`file` for batches in turn, text before pictures"),
}
