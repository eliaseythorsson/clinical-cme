#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""What every part of the passage-claims pass shares (#561; the pass is `passage_claims.py`,
`docs/passage-claims-pass.md`): the two modules it loads (`evidence_index.py` beside this
file; `claims_format.py` beside it or from the plugin of the repository), the words a page and
a decision are matched by, the decision line and its parts, the prefixes of a passage claim's
id, the json files of a batch, and whether a clone is a private one. Nothing here reads a
guideline's wording into what it prints."""

import functools
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata

# A claim a reader writes for a neighbouring point, from the pages of the point it was reading
# for (#514). Its id begins `nbr-`, not `pas-`, so `select` still takes the neighbour for its
# own pass: the claim is kept the day it is found and no list of flags has to outlive the batch.
PASSAGE, NEIGHBOUR = "pas-", "nbr-"
PART_SPLIT_RE = re.compile(
    r"\s*;\s*|,\s*and\s+|,\s*or\s+|\s+and\s+(?=whether\b|when\b|how\b)|\s+and\s+", re.I
)
STOP = frozenset(
    """a an the of in on at to for and or with without by is are be been was were as from that
    this than then it its their who which when where if not no may can should after before
    during per into over under within between about also only all any each other such these
    those""".split()  # noqa: SIM905 - a word list reads best as text
)

_MODULES = {}


def ei():
    """evidence_index.py from beside this file (which loads the library format beside it, or
    from the plugin of the repository it is in)."""
    if "ei" not in _MODULES:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence_index.py")
        spec = importlib.util.spec_from_file_location("evidence_index", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULES["ei"] = module
    return _MODULES["ei"]


# ---------------------------------------------------------------- a cut-off beside a lost sign

# what the text layer leaves of a sign it has no character for: the library's mark, or a control
# character where a page is read from the PDF itself
LOST_SIGN = r"[\ufffd\x01-\x08\x0e-\x1f\x7f-\x9f]"
CUT_OFF_RE = re.compile(
    r"(?:[<>\u2264\u2265]|\b(?:at least|at most|more than|less than|fewer than|greater than|higher "
    r"than|lower than|over|under|above|below|exceed(?:s|ing)?|up to|from|reach(?:es|ing)?))\s*"
    r"(\d+(?:[.,]\d+)*)|(\d+(?:[.,]\d+)*)[^\s.,;]*(?:\s\S+){0,2}?\s(?:or|and) "
    r"(?:more|less|fewer|above|below|over|under|older|younger|higher|lower)\b",
    re.I,
)


CUT_OFF_NEAR = 80  # characters on each side of a figure that tell which place a statement is on


def _shared_words(statement, page, at):
    near = page[max(0, at.start() - CUT_OFF_NEAR) : at.end() + CUT_OFF_NEAR]
    words = [set(re.findall(r"[^\W\d_]{3,}", x.casefold())) for x in (statement, near)]
    return len(words[0] & words[1])


def doubtful_cutoffs(statement, page):
    """The figures `statement` gives as a cut-off that stand on `page` beside a sign its text
    lost or that is doubtful (issue #823). A figure that stands there as a cut-off that can be read
    too, by a sign or in words, is told by the place with more of the statement's words around it:
    a lost mark before it elsewhere may be a bullet, and a sign elsewhere another limit's."""
    out = []
    for m in CUT_OFF_RE.finditer(statement or ""):
        figure = m.group(1) or m.group(2)
        number = re.escape(figure) + r"(?![\d]|[.,]\d)"
        lost = [
            _shared_words(statement, page, at)
            for at in re.finditer(LOST_SIGN + r"\s?" + number, page)
        ]
        read = [
            _shared_words(statement, page, at)
            for at in CUT_OFF_RE.finditer(page)
            if figure in at.groups()
        ]
        if lost and max(lost) > max(read or [-1]) and figure not in out:
            out.append(figure)
    return out


# ---------------------------------------------------------------- words


def eight_words(text):
    """The words the eight-word test compares (batch 2's fixed tokenizer): NFKC, dashes as
    hyphens, line-end hyphens joined, and a word followed by a reference number
    ("considered.174") split from it; decimals stay whole."""
    s = unicodedata.normalize("NFKC", text or "").lower()
    for dash in "‐‑‒–—":
        s = s.replace(dash, "-")
    s = re.sub(r"-\s*\n\s*", "", s)
    out = []
    for t in re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", s):
        m = re.fullmatch(r"([a-z][a-z0-9]*?[a-z])[.,]([0-9][0-9.,]*)", t)
        out += [m.group(1), m.group(2)] if m else [t]
    return out


def grams(words, n=8):
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


@functools.lru_cache(maxsize=None)
def stem(word):
    """A word as the page and the decision are matched by: its plural ending taken off, folded
    once as the library folds text (British and American spelling alike), then cut to its first
    six letters ("cultures", "culture" alike). The plural goes first and the fold only once:
    folding turns "culture" into "cultuer" but leaves "cultures", and folds "care" to "caer" and
    that again to "cer"."""
    w = word.casefold().strip()
    if len(w) > 4:
        w = w[:-3] + "y" if w.endswith("ies") else w[:-1] if re.search(r"[^s]s$", w) else w
    return ei().lf.fold_text(w).strip()[:6]


def page_stems(text):
    return {stem(w) for w in re.findall(r"[^\W_]+", text or "") if len(w) > 2}


def page_terms(text):
    """The stems a part of a decision is looked for on a page by: the page's stems and its short
    words in capitals ("CT", "PE"), which a decision's words keep and `page_stems` leaves out
    (#512)."""
    short = {w.casefold() for w in re.findall(r"[^\W_]+", text or "") if len(w) < 3 and w.isupper()}
    return page_stems(text) | short


def n_words(text):
    return len((text or "").split())


# ---------------------------------------------------------------- the decision


def decision_text(decision):
    """The decision without the bracket of the sources it names."""
    return ei().POINT_TAGS_RE.sub("", decision or "").strip()


def named_sources(decision):
    """The guideline tags the decision line names, in its order."""
    m = ei().POINT_TAGS_RE.search(decision or "")
    return [t.strip() for t in m.group(1).split(";") if t.strip()] if m else []


def with_linked(decision, tags):
    """The decision line with its bracket naming `tags`, the guidelines the point rests on (those
    it cites and those the library's records link to it, `library_format.PointSources`, #797):
    the blueprint itself is never rewritten (ADR 0011). A line whose bracket names them already is
    given back as it stands."""
    if not tags or tags == named_sources(decision):
        return decision
    return "%s [%s]" % (decision_text(decision), "; ".join(tags))


def part_terms(part):
    """{stem: word} of a part of a decision: its own words, without the question's frame."""
    return {stem(w): w for w in ei().point_words(part).values()}


def decision_parts(decision):
    """The parts of a decision that asks two things or more ("Whether repeat cultures and a
    consultation are needed"): split at `;`, `, and`, `, or` and `and`; a part with fewer than
    two words of its own is joined to the one before it (or after it), so that "Timing and need
    of imaging" stays one part."""
    text = decision_text(decision)
    pieces = [p.strip(" ,.") for p in PART_SPLIT_RE.split(text) if p and p.strip(" ,.")]
    parts = []
    for p in pieces:
        if parts and len(part_terms(parts[-1])) < 2:
            parts[-1] = parts[-1] + " and " + p
        elif parts and len(part_terms(p)) < 2:
            parts[-1] = parts[-1] + " and " + p
        else:
            parts.append(p)
    return parts or [text]


def read_json(path, default):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


CLAIMS_FORMAT = "claims_format.py"
REPO_CLAIMS_FORMAT = os.path.join(
    "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine", CLAIMS_FORMAT
)


def cf():
    """claims_format.py from beside this file (the claims-weekly run copies it into its tools
    folder), else from the plugin of the repository this file is in."""
    if "cf" not in _MODULES:
        here = os.path.dirname(os.path.abspath(__file__))
        for path in (os.path.join(here, CLAIMS_FORMAT), os.path.join(here, REPO_CLAIMS_FORMAT)):
            if os.path.isfile(path):
                spec = importlib.util.spec_from_file_location("claims_format", path)
                module = importlib.util.module_from_spec(spec)
                keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
                try:
                    spec.loader.exec_module(module)
                finally:
                    sys.dont_write_bytecode = keep
                _MODULES["cf"] = module
                break
        else:
            raise SystemExit("claims_format.py is neither beside passage_claims.py nor in its repo")
    return _MODULES["cf"]


# ---------------------------------------------------------------- a private clone

ON_GITHUB = re.compile(
    r"^(?:https://(?:[^/@]*@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
    r"([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$"
)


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
    """Why nothing private may be written into this folder, or None: it is a clone of its own, and
    GitHub itself says of every address it is fetched from or pushed to that the repository is
    private. No answer (no `gh`, no network, no access) is a reason too. The one place that
    decides it for every tool that writes claims (#799)."""
    top = _said("git", "-C", bank, "rev-parse", "--show-toplevel")
    if not top or os.path.realpath(top) != os.path.realpath(bank):
        return "it is no clone of a repository"
    for part in ("claims", "readings", "passes"):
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
