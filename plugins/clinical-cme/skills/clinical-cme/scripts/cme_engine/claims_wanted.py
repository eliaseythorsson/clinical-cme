# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Subjects looked for in the claims bank and not found (issue #805, ADR 0045).

Imports only from modules above it in the module map (`__init__.py`)."""

import json

from .bank_place import BANK_PAGE, own_bank
from .claims_bundle import claims_bundle_path
from .claims_index import NoSearch
from .claims_search import SubjectIndex, bundle_of, search_claims, search_parts, with_bank
from .store import NEUTRAL, commit
from .subjects import subject_list
from .utilities import die, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- subjects the bank lacks (issue #805)
#
# The searches of a round that found nothing (claims_used.py: the author's, sealed until the save,
# and the examiner's) say which article the bank lacks. The save counts them by subject in the
# ledger, CLAIMS_WANTED: {"subjects": {label: {"n": rounds that looked for it in vain, "last": the
# newest of them}}, "dismissed": [labels the learner wants no article on]}. `last` is there so that
# a save run again counts nothing twice.
#
# Only labels of the shipped subject list are kept, never the words of the search: an examiner's
# words come from an answer, and might hold something of the learner's. A search that names no
# subject of the list is therefore not counted. Nothing of this leaves the learner's store.
#
# `claims-wanted` asks the bank again: a subject it now has a claim on is not listed. Its count
# stays, so that it returns should the bank lose that claim.

CLAIMS_WANTED = "claims_wanted"
WANTED_LISTED = 5
WANTED_HOW = (
    "the subjects rounds looked for most often in the claims bank and it still has nothing on: an "
    "article or guideline on one of them is the most useful to add next"
)
WANTED_PARTS = (
    "only %d of the bank's %d files were at hand: a subject may stand in one of the others"
)
WANTED_UNASKED = (
    "the bank could not be asked (%s), so some of these may be answered by now: run `run`, when it "
    "is there, once in the shell, then this command again"
)


def _vain_counts(st):
    """({label: {"n", "last"}}, [dismissed labels]) of a ledger, what is out of form left out."""
    held = st.get(CLAIMS_WANTED)
    held = held if isinstance(held, dict) else {}
    subjects, gone = held.get("subjects"), held.get("dismissed")
    counts = {
        label: x
        for label, x in (subjects if isinstance(subjects, dict) else {}).items()
        if isinstance(x, dict) and type(x.get("n")) is int and x["n"] > 0
    }
    return counts, [x for x in (gone if isinstance(gone, list) else []) if isinstance(x, str)]


def vain_subjects(used):
    """The subjects of the searches in `used` (a session document's `claims_used`) that found
    nothing."""
    used = used or {}
    finds = [s["find"] for s in used.get("side_searches") or [] if not s["found"]]
    finds += [s["find"] for s in (used.get("live") or {}).get("searches") or [] if not s["ids"]]
    if not finds:
        return set()
    index = SubjectIndex(subject_list())
    return {label for f in finds for p in search_parts(f, index) for label in p["labels"]}


def count_wanted(st, sid, labels):
    """Count the subjects `labels`, looked for in vain in round `sid`, in the ledger: once a round."""
    counts, gone = _vain_counts(st)
    fresh = [
        x for x in sorted(labels) if x not in gone and (counts.get(x) or {}).get("last") != sid
    ]
    for label in fresh:
        counts[label] = {"n": (counts.get(label) or {}).get("n", 0) + 1, "last": sid}
    if fresh:
        st[CLAIMS_WANTED] = {"subjects": counts, "dismissed": gone}


def _still_empty(work, info, st, ranked):
    """(the first WANTED_LISTED of the labels `ranked` that the bank has nothing on, how many it
    has claims on by now, what else the command prints)."""
    path, place = claims_bundle_path(work), own_bank(st)
    why, run = bundle_of(work, info, st, path)

    def ask(bank):
        index, empty, answered = SubjectIndex(subject_list()), [], 0
        for label in ranked:
            if search_claims(bank, search_parts(label, index))[0]:
                answered += 1
            else:
                empty.append(label)
        return bank.header, empty, answered

    if not why:
        try:
            header, empty, answered = with_bank(path, ask)
            said = {"asked": True, "answered": answered}
            if place and place.kind == BANK_PAGE and header.get("parts"):
                said["parts"] = WANTED_PARTS % tuple(header["parts"])
            return empty[:WANTED_LISTED], said
        except NoSearch as e:
            why, run = str(e), None
        except ValueError as e:
            why = str(e)
    said = {"asked": False, "say": WANTED_UNASKED % why}
    return ranked[:WANTED_LISTED], dict(said, run=run) if run else said


def cmd_claims_wanted(args):
    """The subjects most often looked for in the bank in vain; `--dismiss` one for good (#805)."""
    work, info = job(args)
    st, _ = current_ledger(work, info)
    counts, gone = _vain_counts(st)
    if args.dismiss:
        labels = [" ".join(x.split()).lower() for x in args.dismiss]
        for label in labels:
            if label not in counts and label not in gone:
                die("claims-wanted --dismiss: %r is not on the list; give it as printed" % label)
        st[CLAIMS_WANTED] = {
            "subjects": {k: v for k, v in counts.items() if k not in labels},
            "dismissed": sorted(set(gone) | set(labels)),
        }
        said = {"ok": True, "dismissed": labels}
        commit(work, info, lambda: dict(said, gen=st["gen"]), st, today_from(args), NEUTRAL)
        return
    known = subject_list()
    ranked = sorted((x for x in counts if x in known), key=lambda x: (-counts[x]["n"], x))
    out = {"ok": True, "subjects": []}
    if ranked:
        empty, said = _still_empty(work, info, st, ranked)
        out["subjects"] = [{"subject": x, "rounds": counts[x]["n"]} for x in empty]
        out.update(said, how=WANTED_HOW)
    if gone:
        out["dismissed"] = gone
    print(json.dumps(out, ensure_ascii=False))
