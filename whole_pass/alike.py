# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The same thing said twice. A guideline says a thing in its summary, its table and its text: of
claims of one document that surely say the same (same figures, signs and units, same words that
turn a fact, no word of the shorter that the longer lacks) the fullest stays.

`dedupe` sets the rest, and those the bank holds already, aside in `dups/<doc>.jsonl`, before the
first sheets. The document's units must all have been read. Pairs that are close but not surely one
are `twins.py`'s."""

import collections
import functools
import json
import os
import re

from .base import UNITS, load, names_of, pc, read_json, rpath, save
from .layout import bank_for
from .state import of_document

# words a repeated fact may add or lack; every other word must match (`same_fact`)
FILLER = frozenset(["a", "an", "the", "of", "in", "is", "are", "be", "been", "to", "for", "and"])
FILLER |= {"that", "this", "it", "its", "by", "as", "on"}
# words that turn a fact: strength, direction, condition, negation, time, who. Of two statements
# that say the same, both hold the same ones
TURNS = frozenset(
    re.findall(
        r"\w+",
        """not no never without avoid against neither nor cannot unless except only if when while
        until before after during within above below over under more less higher lower greater
        fewer least most up down increase decrease increased decreased raise lower raises lowers
        reduce reduces should may might can could must recommended suggested considered offer
        offered advised contraindicated insufficient first second men women pregnant children
        older younger""",
    )
)


STRENGTH = re.compile(
    r"\s*\((class (?:I{1,3}|IV|IIa|IIb|1|2a|2b|3)(?:[ :,][^()]{0,40})?|grade [^()]{1,30}"
    r"|(?:strong|weak|conditional|good practice)[^()]{0,40})\)",
    re.I,
)
ANY_STRENGTH = re.compile(
    r"\bclass (I|1|2|3)|grade \w|strong|weak|conditional|good practice|\([12][A-D]\)", re.I
)
# the strength of a recommendation by the way it is graded, for `lacks`: a class of patients, of
# obesity or of drugs is none
GRADED = {
    "class": re.compile(
        r"(?<!nyha )(?<!functional )(?<!killip )(?<!who )\bclass (iib|iia|iii|iv|ii|i|[123][ab]?)\b"
        r"(?![ -](?:obes|heart|hf|angina|symptom|anti-?arr|drug|agent|device|patient))",
        re.I,
    ),
    "grade": re.compile(r"\bgrade (\w[+-]?)|\(([12][A-D])\)", re.I),
    "word": re.compile(r"\b(strong|weak|conditional|good practice)", re.I),
}
SAME_GRADE = {"1": "i", "2": "ii", "2a": "iia", "2b": "iib", "3": "iii", "conditional": "weak"}
# words for who is meant: of two that say the same, the one that stays must hold them
PATIENTS = {
    "adult": "adult",
    "child": "child",
    "children": "child",
    "adolescent": "adolescent",
    "man": "man",
    "men": "man",
    "woman": "woman",
    "women": "woman",
    "pregnant": "pregnant",
    "pregnancy": "pregnant",
    "postpartum": "postpartum",
    "breastfeeding": "breastfeeding",
    "older": "older",
    "elderly": "older",
    "young": "young",
    "frail": "frail",
    "aged": "aged",
}


def words_of(text):
    """The words of a statement as `same_fact` compares them: a figure and its unit are one word,
    a sign is a word, a plural is its singular."""
    t = (text or "").lower().replace("μ", "µ")
    t = re.sub(r"(\d)\s?(" + UNITS + r")\b", r"\1\2", t)
    out = re.findall(r">=|<=|[≥≤<>±=~×/%]|[^\W_]+(?:[.,]\d+[^\W\d_]*)*", t)
    return [w[:-1] if len(w) > 4 and re.search(r"[^su\d]s$", w) else w for w in out]


@functools.lru_cache(maxsize=20000)
def compared(statement):
    """(figures, signs and units in order; the words that turn a fact; every other word)."""
    words = words_of(statement)
    exact = tuple(w for w in words if re.search(r"[\d≥≤<>±=~×/%]", w))
    return exact, frozenset(TURNS & set(words)), frozenset(words) - FILLER


def same_fact(a, b):
    """Whether two statements of one document so surely say the same that one may go: the same
    figures, signs and units in the same order, the same words that turn a fact, and every other
    word of the shorter in the longer. Where in doubt they are two facts."""
    a, b = compared(a), compared(b)
    return a[:2] == b[:2] and bool(a[2] and b[2]) and (a[2] <= b[2] or b[2] <= a[2])


def dropped(old, new):
    """What a corrected statement no longer holds of the old one: (figures with their units and
    signs, words that turn a fact, other words), each in the order they stood."""
    was, now = words_of(old), set(words_of(new))
    gone = [w for w in dict.fromkeys(was) if w not in now and w not in FILLER]
    exact = [w for w in gone if re.search(r"[\d≥≤<>±=~×/%]", w)]
    turns = [w for w in gone if w in TURNS]
    return exact, turns, [w for w in gone if w not in exact and w not in turns]


def same_words(a, b):
    """Whether two statements say the same in the same words in the same order, fillers and plurals
    aside. One that adds "with a raised potassium" is another fact, not a fuller one."""
    return telling(a) == telling(b) != ()


def telling(text):
    """The words of a statement in their order, fillers left out."""
    return tuple(w for w in words_of(text) if w not in FILLER)


def near(statement, others, most=3, share=0.6):
    """The claims of `others` that hold most of a statement's words, or it most of theirs."""
    mine, found = set(words_of(statement)) - FILLER, []
    for c in others:
        words = set(words_of(c["statement"])) - FILLER
        small = min(len(mine), len(words))
        if small and len(mine & words) >= share * small:
            found.append((-len(mine & words) / small, c["id"], c))
    return [c for _, _, c in sorted(found, key=lambda x: x[:2])[:most]]


def strengths(text):
    """{way of grading: {strengths}} that a statement names."""
    out = {}
    for way, pattern in GRADED.items():
        found = {next(x for x in m.groups() if x).lower() for m in pattern.finditer(text)}
        if found:
            out[way] = {SAME_GRADE.get(x, x) if way != "grade" else x for x in found}
    return out


def lacks(kept, gone):
    """What the claim that stays lacks of its twin's: ["strength", patients]. Another strength,
    graded in the same way, is a missing one."""
    who = [{PATIENTS[w] for w in words_of(t) if w in PATIENTS} for t in (kept, gone)]
    has, had = strengths(kept), strengths(gone)
    weak = had and (not has or any(had[way] - has[way] for way in had if way in has))
    return (["strength"] if weak else []) + sorted(who[1] - who[0])


def dedupe(claims, bank):
    """(kept, [(claim, the one that stays)]): `claims` of one document, in page order."""
    order = sorted(claims, key=lambda c: (-len(c["statement"]), c["id"]))
    kept, out = [], []
    for c in order:
        twin = next((k for k in bank if same_fact(c["statement"], k["statement"])), None)
        twin = twin or next((k for k in kept if same_fact(c["statement"], k["statement"])), None)
        if twin:
            out.append((c, twin))
        else:
            kept.append(c)
    keep = {c["id"] for c in kept}
    return [c for c in claims if c["id"] in keep], out


# ---------------------------------------------------------------- commands


def _dedupe_args(p):
    p.add_argument("folder")
    p.add_argument("--bank")
    p.add_argument("--docs", nargs="*", default=[])


def dedupe_documents(folder, bank, docs=()):
    """Sets aside what each read document says twice or the bank holds; counts."""
    meta = read_json(os.path.join(folder, "meta.json"), {})
    n = collections.Counter()
    for name in names_of(folder, docs):
        d = meta["docs"][name]
        done = os.path.join(folder, "dups", name + ".jsonl")
        if os.path.isfile(done) or not all(os.path.isfile(rpath(folder, 1, u)) for u in d["units"]):
            n["not ready or done"] += 1
            continue
        where = {u: load(rpath(folder, 1, u)) for u in d["units"]}
        old = of_document(bank, d)
        there = {c["id"] for c in old}
        kept, twice = dedupe([c for u in d["units"] for c in where[u]], old)
        keep = {c["id"] for c in kept}
        seen = set()
        for u in d["units"]:
            rows = [c for c in where[u] if c["id"] in keep and c["id"] not in seen]
            seen |= {c["id"] for c in rows}
            save(rpath(folder, 1, u), rows)
        save(
            done,
            [
                {
                    "id": c["id"],
                    "statement": c["statement"],
                    "twin": k["statement"],
                    "page": int(c["locator"][3:]),
                    "for": k["id"],
                    "bank": k["id"] in there,
                }
                for c, k in twice
            ],
        )
        n["documents"] += 1
        n["set aside"] += len(twice)
        n["kept"] += len(kept)
    return dict(n)


def _dedupe(a):
    bank = pc.bank_claims(bank_for(a.folder, a.bank))
    print(json.dumps(dedupe_documents(a.folder, bank, a.docs)))
    return 0


COMMANDS = {"dedupe": (_dedupe_args, _dedupe, "what a document says twice is set aside")}
