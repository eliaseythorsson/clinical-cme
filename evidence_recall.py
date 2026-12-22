# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""How often `evidence-match` finds the page a claims-bank claim cites (issue #552). A maintainer's
measurement, run against a library of one's own; it does not ship. It prints counts, and its
`--out` file holds bank claim ids (public) with, for each item that came back, only whether it
was a row or a passage, of the cited document, on the cited page: no claim's statement, no
passage, no row, no keyword.

`run`: for each claim of the bank written from a library (`origin` `library`, a locator
"p. N…") whose tag the library holds, the keywords a checker might pass are derived from the
claim's own statement (its KEYWORDS words rarest among the bank's statements, ties by order,
kept in the statement's order), passed as `evidence-match` reads a `--find` (the engine's own
`claim_words`, or `split_words` before #552) with the claim's tag, and the answer is searched
for a row or passage of the cited document's cited page (`match_claim` where the engine has it,
#586): recall, its rank, and what else came
back. `--style semi` passes "a; b; c; d" (as the briefs say), `space` "a b c d" (one `--find`
without `;`). `--tags several` gives the claim's tag between two that no index holds, as one
`--tag` (issue #750: a list line that names several sources): a claim is then to come back as it
does with its tag alone. `--engine` is the scripts folder of the engine to measure, so that two
commits can be compared on the same library and bank (each engine is loaded under a name of its own). A
hit counts anywhere in the answer at `--top N`: up to N rows and then N passages, so a rank can
exceed N. The counts name what was measured (`library`: the index's build dates and documents;
`bank_claims`). The keywords are single words, so a phrase's forms are not measured here. No
index, no claim or no engine: a message and exit 2, never counts of zero.

`compare BEFORE AFTER`: two `--out` files, claim by claim: gained, lost, ranked better or worse,
and for those ranked worse or lost, what now stands before the cited page.

    git archive <commit> plugins/clinical-cme/skills/clinical-cme/scripts | tar -x -C /tmp/before
    python3 evidence_recall.py run --engine /tmp/before/plugins/clinical-cme/skills/clinical-cme/scripts \\
        --work <folder with library.db> --bank <clinical-cme-claims> --out /tmp/before.json
    python3 evidence_recall.py run --engine plugins/clinical-cme/skills/clinical-cme/scripts \\
        --work <folder with library.db> --bank <clinical-cme-claims> --out /tmp/after.json
    python3 evidence_recall.py compare /tmp/before.json /tmp/after.json
"""

import argparse
import collections
import glob
import importlib.util
import itertools
import json
import os
import re
import sys

KEYWORDS = 4
STOP = frozenset(  # words no keyword is made of
    re.findall(
        r"\S+",
        """a an and are as at be been but by can do does for from has have if in into is it its
        may more most not of on or other should than that the their then there these this those
        to was were when where which while who with within without after before over under all
        any each also both only such same some per whom whose what how use used using given give
        would could patients patient people adults adult children person""",
    )
)


class RecallError(Exception):
    """A measurement that cannot be made (no index, no claim, no engine): `main` says why and
    exits 2, never with counts of zero."""


def words_of(text):
    """A statement's words a keyword may be: four letters or more, or letters with a digit."""
    out = []
    for w in re.findall(r"[^\W_]+", text.casefold()):
        if w in STOP:
            continue
        if len(w) >= 4 or (re.search(r"\d", w) and re.search(r"[^\W\d_]", w)):
            out.append(w)
    return out


def keywords(statement, df):
    """The KEYWORDS words of a statement rarest in the bank (`df`), in the statement's order."""
    ws = list(dict.fromkeys(words_of(statement)))
    best = sorted(range(len(ws)), key=lambda i: (df[ws[i]], i))[:KEYWORDS]
    return [ws[i] for i in sorted(best)]


def page_of(locator):
    m = re.match(r"p\. (\d+)", locator or "")
    return int(m.group(1)) if m else None


def bank_claims(bank):
    out = []
    for path in sorted(glob.glob(os.path.join(bank, "claims", "*", "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            out += [json.loads(line) for line in fh if line.strip()]
    return out


# sources a list line names beside its guideline that no library holds
BESIDE = ("Unheld formulary 1900", "Unheld product text 1901")

_loaded = itertools.count(1)


def load_evidence(engine):
    """The `evidence` module of the engine in a scripts folder, loaded under a package name of
    its own: two engines can be measured in one process, and an engine imported before (by
    name, or by the tests) is never the one measured."""
    init = os.path.join(engine, "cme_engine", "__init__.py")
    if not os.path.isfile(init):
        raise RecallError("no cme_engine package in %s" % engine)
    name = "_recall_engine_%d" % next(_loaded)
    spec = importlib.util.spec_from_file_location(
        name, init, submodule_search_locations=[os.path.dirname(init)]
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules[name] = package
    spec.loader.exec_module(package)
    return importlib.import_module(name + ".evidence")


def run(engine, work, bank, style="semi", top=3, limit=0, tags="one"):
    """(counts, per-claim {"rank": {id: rank or None}, "items": {id: [[kind, doc, page]]}}).
    Raises RecallError when no index is read or no claim of the bank can be measured."""
    evidence = load_evidence(engine)
    parse = getattr(evidence, "claim_words", None) or evidence.split_words
    indexes = evidence.round_evidence(work)
    if not indexes:
        raise RecallError("no evidence index in %s (library.db or its JSON lines)" % work)
    claims = bank_claims(bank)
    if not claims:
        raise RecallError("no claim under %s" % os.path.join(bank, "claims"))
    df = collections.Counter(w for c in claims for w in set(words_of(c["statement"])))
    held = {evidence._tag_key(d.get("tag")) for ix in indexes for d in ix.header["documents"]}
    todo = sorted(
        (
            c
            for c in claims
            if c.get("origin") == "library"
            and page_of(c.get("locator"))
            and evidence._tag_key(c["source"]["title"]) in held
        ),
        key=lambda c: c["id"],
    )
    if not todo:
        raise RecallError(
            "no claim of the bank cites a page (origin library) of a document the index holds"
        )
    todo = todo[:limit] if limit else todo
    n, ranks, per = collections.Counter(), collections.Counter(), {"rank": {}, "items": {}}
    for c in todo:
        ws = keywords(c["statement"], df)
        words = parse("; ".join(ws) if style == "semi" else " ".join(ws))
        tag, page = c["source"]["title"], page_of(c["locator"])
        want = evidence._tag_key(tag)
        if tags == "several":
            tag = "; ".join((BESIDE[0], tag, BESIDE[1]))
        if hasattr(evidence, "match_claim"):  # rows and passages as the command gives them (#586)
            rows, found, _ = evidence.match_claim(indexes, words, tag, top)
        else:
            rows = evidence.match_rows(indexes, words, tag, top)
            found, _ = evidence.match_passages(indexes, words, tag, top)
        rows = rows or []
        items = [("row", evidence._tag_key(r.get("tag")), r.get("page")) for r in rows]
        items += [
            ("passage", evidence._tag_key(p.get("tag")), page_of(p.get("locator"))) for p in found
        ]
        marks = [[kind, t == want, p == page] for kind, t, p in items]
        hit = [i for i, (_, doc, on) in enumerate(marks) if doc and on]
        per["rank"][c["id"]] = hit[0] + 1 if hit else None
        per["items"][c["id"]] = marks
        n["claims"] += 1
        n["items"] += len(items)
        n["empty"] += not items
        n["other_document_items"] += sum(1 for _, doc, _ in marks if not doc)
        if hit:
            n["found"] += 1
            ranks[hit[0] + 1] += 1
            n["found_by_row"] += any(marks[i][0] == "row" for i in hit)
            n["found_by_passage"] += any(marks[i][0] == "passage" for i in hit)
    claims_n = max(1, n["claims"])
    counts = {
        "style": style,
        "tags": tags,
        "top": top,
        "claims": n["claims"],
        "found": n["found"],
        "recall": round(n["found"] / claims_n, 4),
        "by_rank": dict(sorted(ranks.items())),
        "top_1": ranks[1],
        "mrr": round(sum(v / k for k, v in ranks.items()) / claims_n, 4),
        "found_by_row": n["found_by_row"],
        "found_by_passage": n["found_by_passage"],
        "empty": n["empty"],
        "items_per_claim": round(n["items"] / claims_n, 3),
        "other_document_items": n["other_document_items"],
        # what was measured: the index's build dates and documents, the bank's claims
        "library": {
            "built": [ix.header.get("built") for ix in indexes],
            "documents": sum(len(ix.header["documents"]) for ix in indexes),
        },
        "bank_claims": len(claims),
    }
    return counts, per


def compare(before, after):
    """Claim by claim, two `run` results: the moves, and what now stands before a claim's page
    where it ranks worse or is lost (by kind, document and page, never by text)."""
    if not (before.get("rank") and after.get("rank")):
        raise RecallError("a result without claims: two --out files of `run` are compared")
    moves, ahead = collections.Counter(), collections.Counter()
    for cid, was in before["rank"].items():
        now = after["rank"].get(cid)
        if was is None and now is None:
            moves["missed both"] += 1
        elif was is None:
            moves["gained"] += 1
        elif now is None:
            moves["lost"] += 1
        else:
            moves["ranked better" if now < was else "ranked worse" if now > was else "same"] += 1
        if was is None or (now is not None and now <= was):
            continue
        old = collections.Counter(tuple(i) for i in before["items"][cid][: was - 1])
        new_items = after["items"][cid]
        new = collections.Counter(tuple(i) for i in new_items[: (now or len(new_items) + 1) - 1])
        for kind, doc, on in (new - old).elements():
            ahead[
                "%s: %s of %s, %s"
                % (
                    "lost" if now is None else "worse",
                    kind,
                    "the cited document" if doc else "another document",
                    "the cited page" if on else "another page",
                )
            ] += 1
    return {"moves": dict(sorted(moves.items())), "now_ahead": dict(sorted(ahead.items()))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--engine", required=True, help="the engine's scripts folder")
    r.add_argument("--work", required=True, help="a folder holding library.db")
    r.add_argument("--bank", required=True, help="a clinical-cme-claims checkout")
    r.add_argument("--style", choices=("semi", "space"), default="semi")
    r.add_argument("--tags", choices=("one", "several"), default="one")
    r.add_argument("--top", type=int, default=3)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--out", help="write the per-claim ranks and items here, for compare")
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    a = ap.parse_args(argv)
    try:
        if a.command == "run":
            counts, per = run(a.engine, a.work, a.bank, a.style, a.top, a.limit, a.tags)
            if a.out:
                with open(a.out, "w", encoding="utf-8") as fh:
                    json.dump(per, fh)
            print(json.dumps(counts))
        else:
            print(json.dumps(compare(read_result(a.before), read_result(a.after))))
    except RecallError as e:
        sys.stderr.write("evidence_recall: %s\n" % e)
        sys.exit(2)


def read_result(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        raise RecallError("%s cannot be read as a result of `run`: %s" % (path, e)) from e


if __name__ == "__main__":
    main()
