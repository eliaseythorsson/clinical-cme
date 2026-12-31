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
bank filed into may have changed since. A batch with a `bank/` of its own answers to that one.
Default for the others: `judged/` (what `close` kept of that bank), else `judged_on` of the run's
run.json, else the run's `bank`, else the bank filed into.

**Where it files**: only into a clone all of whose remotes GitHub calls private; no answer is a
refusal. And only a batch that `close` (`trial.py`) has filed on trial with no problem, unchanged
since. The tables of a document whose text is still to be filed are refused; `file-all` takes the
text batches first: a claim of a table is left out for its twin only when that twin is in the bank.

**Readings**: for each filed claim that needs a signature, each reviewer who called its final
wording right becomes one agreeing reading in the bank, under an anonymous hash, so that the bank
counts them as it counts any. A claim whose words, kind or page are no longer those they read has
no reading of theirs: only those its correction names in `agreed` count, and with none it stays
`checked`.

**The mark** (`claims_format.CLAIM_READING_MARK`, #840): where both reviewers of one part and round
called the claim right as it is filed, their two readings are marked, and the engine then takes a
dose or threshold as read twice, as if two rounds had filled in its form. Nothing else writes the
mark, and every other way into a bank refuses it. The readings of `agreed` never have it."""

import collections
import hashlib
import json
import os
import re
import subprocess

from . import lint
from .alike import dedupe
from .base import (
    ROUNDS,
    cf,
    ei,
    gated,
    load,
    names_of,
    path_of,
    pc,
    read_json,
    rpath,
    save,
    strict,
)
from .corrections import not_applied
from .layout import bank_for, batches, is_pictures, run_of, setting
from .sorting import USEFUL_KINDS, sorted_out
from .state import amended, amendments, finals, of_document, settled, standing
from .twins import same_pairs, set_aside_for, twins, verdicts_of, votes

CLOSED = "CLOSED.json"  # what `close` writes when a trial filing found nothing
ON_GITHUB = re.compile(
    r"^(?:https://(?:[^/@]*@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
    r"([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$"
)


# ---------------------------------------------------------------- where it may be filed


def _said(*argv):
    """The output of a command, or None when it failed or is not here."""
    # git must answer for the folder it is asked about, whatever the session has set
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        done = subprocess.run(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    return None if done.returncode else done.stdout.decode("utf-8", "replace").strip()


def why_not_private(bank):
    """Why nothing may be filed into this folder, or None: it is a clone of its own, and GitHub
    says of every address it is fetched from or pushed to that the repository is private."""
    top = _said("git", "-C", bank, "rev-parse", "--show-toplevel")
    if not top or os.path.realpath(top) != os.path.realpath(bank):
        return "it is no clone of a repository"
    for part in ("claims", "readings"):
        inner = os.path.join(bank, part)
        if os.path.lexists(inner) and (
            os.path.realpath(inner) != os.path.join(os.path.realpath(bank), part)
            or os.path.exists(os.path.join(inner, ".git"))
        ):
            return "its folder %s belongs to another place" % part
    remotes = (_said("git", "-C", bank, "remote") or "").split()
    # a push may be sent to an address that is no named remote
    aims = r"^(remote\.pushdefault|branch\..*\.(remote|pushremote))$"
    for line in (_said("git", "-C", bank, "config", "--get-regexp", aims) or "").splitlines():
        if line.partition(" ")[2] not in remotes:
            return "it is set to push to an address that is none of its remotes"
    urls = set()
    for remote in remotes:
        for way in ([], ["--push"]):
            got = _said("git", "-C", bank, "remote", "get-url", "--all", *way, remote)
            urls |= set((got or "unknown").split())
    if not urls:
        return "it has no remote, so nobody can say that it is private"
    for url in sorted(urls):
        name = ON_GITHUB.match(url)
        answer = name and _said("gh", "api", "repos/" + name.group(1), "--jq", ".private")
        if answer != "true":
            return "GitHub does not say that every remote of it is private"
    return None


def private_clone(bank):
    why = why_not_private(bank)
    if why:
        raise SystemExit("not filed: claims go to a private bank only, and %s" % why)
    return bank


# ---------------------------------------------------------------- what was tried


def code_of_batch(folder):
    """A hash of what filing takes from a batch: its claims as they stand, the corrections, and
    every verdict (on the claims, whose readers are filed too, on the pairs, on the sorting)."""
    h = hashlib.sha256(json.dumps(standing(folder), sort_keys=True).encode("utf-8"))
    rev = os.path.join(folder, "rev")
    names = sorted(os.listdir(rev)) if os.path.isdir(rev) else []
    for path in [os.path.join(rev, x) for x in names] + [os.path.join(folder, "amend.jsonl")]:
        if path.endswith(".jsonl") and os.path.isfile(path):
            with open(path, "rb") as fh:
                h.update(os.path.basename(path).encode("utf-8") + b"\0" + fh.read())
    return h.hexdigest()[:16]


def not_closed(folder, useful_first):
    """Why a batch may not be filed yet, or None."""
    got = read_json(os.path.join(folder, CLOSED), {})
    if not got:
        return "it has not been filed on trial: `close` it first"
    if got.get("useful_first") != bool(useful_first):
        return "its trial was with the other choice of --useful-first: `close` it again"
    if got.get("of") != code_of_batch(folder):
        return "it has changed since its trial: `close` it again"
    return None


def judged_bank(folder, bank, given=None):
    """The folder of the bank a batch's pairs were judged against. One with a `bank/` of its own
    was judged against that, whatever is given for the others of its run."""
    run, own = run_of(folder), [os.path.join(folder, x) for x in ("bank", "judged")]
    if os.path.isdir(own[0]):
        return own[0]
    if given or os.path.isdir(own[1]):
        return given or own[1]
    return setting(run, "judged_on") or setting(run, "bank") or bank


# ---------------------------------------------------------------- the reviewers' readings


def readers(folder, unit):
    """[(the claim as it was read, a hash for the reviewer)] of the verdicts `ok` that settled a
    claim of a unit."""
    out, batch = [], os.path.basename(os.path.abspath(folder))
    for n in range(1, ROUNDS + 1):
        log = load(path_of(folder, "log", unit, n))
        right = {e["id"] for e in log if e.get("what") == "ok"}
        claims = load(rpath(folder, n, unit)) if right else []
        for which in "AB" if right else "":
            path = os.path.join(folder, "rev", "%s.%d.%s.jsonl" % (unit, n, which))
            ok = {r.get("n") for r in load(path) if r.get("v") == "ok"}
            for at, c in enumerate(claims, 1):
                if at in ok and c["id"] in right and (which == "A" or gated(c)):
                    out.append((c, hashed(batch, unit, n, which)))
    return out


def hashed(*what):
    """Who read, as the bank takes it: 32 hex digits, never a name."""
    return hashlib.sha256("|".join(map(str, what)).encode("utf-8")).hexdigest()[:32]


READ = ("statement", "kind", "locator")  # what a reviewer called right; not the decision point


def readings_of(folder, units, kept, amend, more):
    """{claim id: {who agreed with it as it is filed: whether the other reviewer of the same part
    did too}} of the claims that need a signature. Only the claim's own text says so: a reading
    counts when it was of the same words, kind and page."""
    read = collections.defaultdict(list)
    for unit in units:
        for c, who in readers(folder, unit):
            read[c["id"]].append((c, who, unit))
    batch = os.path.basename(os.path.abspath(folder))
    rows = dict(amend, **{r["new"]["id"]: r for r in more})
    out = {}
    for c in kept:
        if not cf().claim_needs_signature(c):
            continue
        same = [(w, u) for was, w, u in read[c["id"]] if all(was[k] == c[k] for k in READ)]
        of = collections.Counter(u for _, u in dict.fromkeys(same))
        who = {w: of[u] > 1 for w, u in same}
        row = rows.get(c["id"], {})
        if not who and ("new" in row or row.get("to")):
            said = sorted(set(row.get("agreed") or []))
            who = {hashed(batch, c["id"], *[c[k] for k in READ], w): False for w in said}
        out[c["id"]] = who
    return out


def as_read(claim, who, date):
    """(the claim as the bank's own rules leave it after these readings, the readings)."""
    bank = cf().new_bank([cf().claim_record(claim)])
    readings = []
    exact = cf().claim_exact(claim)
    for w, both in who.items():
        row = {"claim": claim["id"], "point": claim["point"], "round": w, "date": date}
        row["verdict"] = "agree"
        bank = cf().claims_reduce(bank, {"type": "read", "reading": row})
        if claim["id"] in bank["changed"]:  # what was read: the mark says it, or the plain digest
            key = cf().CLAIM_READING_MARK if both else cf().CLAIM_READING_DIGEST
            readings.append(dict(row, **{key: exact}))
    return dict(claim, standing=bank["claims"][0]["standing"]), readings


# ---------------------------------------------------------------- filing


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


def write_into(bank, by_sub, what="claims"):
    """Adds {sub-topic: [claim]}, or with `what` "readings" its readings, to the bank's files."""
    for sub, rows in sorted(by_sub.items()):
        path = os.path.join(bank, what, sub.split("-")[0], sub + ".jsonl")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text if not text or text.endswith("\n") else text + "\n")
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def plan(folder, doc, meta, held, then, useful_first):
    """({"kept", "hold", "twice", "out", "lost"}, None) of a document: the claims that remain with
    their corrections, the ids of those kept for later, and what is left out; or (None, [what is
    still to be judged]). `held`: the claims of the bank filed into, `then`: those of the bank the
    pairs were judged against."""
    d = meta["docs"][doc]
    if strict(meta) and not_applied(folder):
        return None, ["corrections that `fixes --write` has not applied"]
    open_units = [u for u in d["units"] if not settled(folder, u, meta["units"][u]["code"])]
    if open_units:
        return None, open_units
    claims = [c for u in d["units"] for c in finals(folder, u)]
    pairs = twins(folder, doc, meta, then)
    out, bad = votes(verdicts_of(folder, doc), pairs, strict(meta))
    if bad:
        return None, ["pairs: " + b for b in bad]
    hold = set()
    if useful_first:
        hold, bad = sorted_out(os.path.join(folder, "rev", doc + ".S.jsonl"), claims)
        if bad:
            return None, ["sorting: " + b for b in bad]
    amend, more = amendments(folder)
    same = same_pairs(verdicts_of(folder, doc), pairs)
    out, lost = left_out(out, same, {c["id"] for c in held})
    out -= {i for i in out if amend.get(i, {}).get("keep")}
    kept, twice = dedupe([c for c in claims if c["id"] not in out], of_document(held, d))
    # corrections, read by a second reader: applied only now, since the judged pairs answer to the
    # statements as they were
    more = [r["new"] for r in more if r["doc"] == doc]
    before = {c["id"]: c for c in kept}
    kept = amended(kept, amend)
    corrected = {
        "changed": sum(c != before[c["id"]] for c in kept),
        "dropped": len(before) - len(kept),
        "added": len(more),
    }
    kept += more
    if useful_first:
        hold |= {c["id"] for c in more if c["kind"] not in USEFUL_KINDS}
    # a claim that stands in for one a physician acts on is not held back
    stands = [(c, o) if o["id"] in out else (o, c) for c, o, _ in pairs]
    stands = [(k["id"], g) for k, g in stands if g["id"] in out]
    stands += [(k["id"], g) for g, k in twice]
    hold -= {k for k, g in stands if g["id"] not in hold}
    got = {"kept": kept, "hold": hold, "twice": twice, "out": out, "lost": lost}
    return dict(got, corrected=corrected), None


def text_batches(folder, tags):
    """[(text batch, [its documents of these tags])] of the run a picture batch is in."""
    run, keys, out = run_of(folder), {ei().tag_key(t) for t in tags}, []
    for name in batches(run) if is_pictures(folder) else []:
        other = os.path.join(run, name)
        meta = read_json(os.path.join(other, "meta.json"), {"docs": {}})
        docs = [n for n, d in meta["docs"].items() if ei().tag_key(d["tag"]) in keys]
        if docs and not is_pictures(other, meta):
            out.append((other, sorted(docs)))
    return out


def text_waits(folder, tags, bank, held, judged_on, useful_first):
    """{tag_key: a text batch} of the documents whose text still has claims to file here."""
    ids, out, banks = {c["id"] for c in held}, {}, {}
    for other, docs in text_batches(folder, tags):
        meta = read_json(os.path.join(other, "meta.json"), {})
        where = judged_bank(other, bank, judged_on)
        if where not in banks:
            banks[where] = pc.bank_claims(where)
        for doc in docs:
            got, bad = plan(other, doc, meta, held, banks[where], useful_first)
            if bad or {c["id"] for c in got["kept"]} - got["hold"] - ids:
                out[ei().tag_key(meta["docs"][doc]["tag"])] = os.path.basename(other)
    return out


def file_claims(folder, bank, names, date, useful_first=False, judged_on=None, copy_of=None):
    """Writes the final claims of `names` into a clone of the bank. Returns (counts, refused).
    `filed/<doc>.jsonl` lists the claims not written because the bank or the batch says the
    same; `"nowhere": true`: set aside before the review for a claim of the bank that the bank
    filed into does not hold. `copy_of`: `bank` is a throwaway copy of this one, and the batch is
    left as it is."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    held = pc.bank_claims(bank)
    in_bank = {c["id"] for c in held}
    ids = set(in_bank)
    tags = [meta["docs"][d]["tag"] for d in names]
    text = text_waits(folder, tags, copy_of or bank, held, judged_on, useful_first)
    judged_on = judged_bank(folder, copy_of or bank, judged_on)
    then = held if judged_on == bank else pc.bank_claims(judged_on)
    pages = lint.Pages(run_of(folder))
    by_sub, readings = collections.defaultdict(list), collections.defaultdict(list)
    refused, n = {}, collections.Counter()
    amend, more = amendments(folder)
    for doc in names:
        d = meta["docs"][doc]
        first = text.get(ei().tag_key(d["tag"]))
        if first:
            refused[d["tag"]] = ["its text is not in the bank yet: file %s first" % first]
            continue
        got, bad = plan(folder, doc, meta, held, then, useful_first)
        if bad:
            refused[d["tag"]] = bad
            continue
        n.update(got["corrected"])
        n["twin not in the bank"] += len(got["lost"])
        n["twins"] += len(got["out"])
        n["twice"] += len(got["twice"])
        nowhere = set_aside_for(folder, doc, in_bank)
        if nowhere:
            n["set aside for a claim not in the bank"] += len(nowhere)
        if not copy_of:
            later = [c for c in got["kept"] if c["id"] in got["hold"]]
            save(os.path.join(folder, "filed", doc + ".held.jsonl"), later)
            said = [{"id": c["id"], "twin": k["id"]} for c, k in got["twice"]]
            said += [dict(r, nowhere=True) for r in nowhere]
            save(os.path.join(folder, "filed", doc + ".jsonl"), said)
            # the checks by script once more, on the wording that is filed: notes, for a reader
            odd = [c for c in got["kept"] if c["id"] not in ids | got["hold"]]
            odd = [(c, lint.notes(doc, c, pages)) for c in odd]
            odd = [{"id": c["id"], "notes": [x[2] for x in found]} for c, found in odd if found]
            save(os.path.join(folder, "filed", doc + ".notes.jsonl"), odd)
            n["with a note"] += len(odd)
        who = readings_of(folder, d["units"], got["kept"], amend, more)
        for c in got["kept"]:
            if c["id"] in ids:
                n["held"] += 1
                continue
            if c["id"] in got["hold"]:
                n["for_later"] += 1
                continue
            ids.add(c["id"])
            c = dict(c, checked=date)
            c.pop("gate", None)
            c.pop("about", None)
            c, read = as_read(c, who.get(c["id"], {}), date)
            sub = c["point"].split("#")[0]
            by_sub[sub].append(c)
            readings[sub] += read
            n["claims"] += 1
            n["readings"] += len(read)
            n["read by both"] += sum(cf().CLAIM_READING_MARK in r for r in read) > 1
        n["documents"] += 1
    for sub in by_sub:
        by_sub[sub].sort(key=lambda c: (c["point"], c["source"]["title"], c["id"]))
    write_into(bank, by_sub)
    write_into(bank, {s: rows for s, rows in readings.items() if rows}, "readings")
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
    """The clone filed into: private, and never a batch's own copy of a bank."""
    bank = private_clone(given or bank_for(os.path.join(run_or_batch, "x")))
    if not os.path.isfile(os.path.join(bank, "check.py")):
        raise SystemExit("not filed: %s is private, but no claims bank: it has no check.py" % bank)
    return bank


def closed_first(folders, useful_first):
    for folder in folders:
        why = not_closed(folder, useful_first)
        if why:
            raise SystemExit("not filed: %s: %s" % (os.path.basename(folder), why))


def _file(a):
    names = names_of(a.folder, a.docs)
    closed_first([os.path.abspath(a.folder)], a.useful_first)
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
    closed_first(folders, a.useful_first)
    bank, code = clone_for(a.folder, a.bank), 0
    for folder in sorted(folders, key=is_pictures):
        names = names_of(folder, [])
        done, refused = file_claims(folder, bank, names, a.date, a.useful_first, a.judged_on)
        code = 1 if refused else code
        got = {"batch": os.path.basename(folder), "filed": done, "refused": refused}
        print(json.dumps(got, ensure_ascii=False))
    return code


COMMANDS = {
    "file": (_file_args, _file, "finished claims written into a clone of the bank"),
    "file-all": (_file_all_args, _file_all, "`file` for batches in turn, text before pictures"),
}
