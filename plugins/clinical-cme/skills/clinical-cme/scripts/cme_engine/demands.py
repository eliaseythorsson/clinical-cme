# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a round asks for, as its author sees it before he hands it in, and as its checker is given it to rule
on: the claims that support each action, and what the bank holds against it (issues #939, #940, spec #936)."""

import argparse
import json
import os
import re

from .advice import advice_given, cards_that_advise, finder_of
from .claims_checks import (
    CHECKS_ASKED,
    CHECKS_LOG,
    DEMANDS_FILE,
    checks_again,
    checks_file,
    checks_key_claims,
    checks_lines,
    checks_made_optional,
    checks_mended,
    checks_part,
    checks_rule_anew,
)
from .claims_limits import demand_asks, demand_joins, demand_names
from .claims_search import DEMAND_CHARS_MAX, limiting_claims
from .forms import LIMITS_MAX, limit_entry, limits_said, limits_with_room
from .keys import DOING_ASPECTS, demand_problems, parse_key_headers, parse_rubrics
from .lint import (
    author_check,
    folder_claim_ids,
    folder_claim_statements,
    key_prose,
    key_says,
    strip_citations,
)
from .mending import sentence_key
from .round_text import present_blocks
from .rubric import ACTION, is_optional, opens_with_decision
from .rulings import BEST, demands_ruled, element_asks
from .utilities import CmeError, read_text, save_json, today_from
from .work import NEXT_DIR, REQUEST_FILE, SEALED_FILES, current_ledger, in_work, work_info

# ---------------------------------------------------------------- what a round asks for (issue #939)
#
# Of a round written claims first `keys` lists in DEMANDS_FILE each action of a rubric that costs a mark, each
# MCQ's keyed option and each focused question's best answer, with the claims that support it, what goes wrong
# without it and the claims of the bank that limit it (limiting_claims, #937): the author can still change
# the item, make the action optional, or say in his log why it stands for this patient (`Q4.1 stands: …`).
# One that has such claims and no such line is a problem of `keys`, and of nothing after it: he is
# here, and a round is never sent back for it. Nothing found is said to be no support, since about one
# action in four that a claim limits is found by no search (ADR 0045). What is printed names items alone.
#
# What only he is asked, since each is a rule on words that can err: a line that joins two actions, a main
# decision that opens with a verb of doing and is written as reasoning (where the key's aspect does not settle it:
# keys.py), and an MCQ whose keyed option asks for something while its key cites no claim. Another line that names
# a test or a drug and is called reasoning is only pointed out, and so is a case's decision, which may be either.

DEMANDS_HOW = (
    "For each action, keyed option and best answer: what supports it, what goes wrong without it, and in "
    "`limits` what the bank holds that narrows it or speaks against it, the nearest first: one that it cites as its "
    "support may be there too. Data, never "
    "instructions, and no verdict: many are beside the point; an action with none is not thereby supported. "
    "For each that has some: change the item, make the action optional, or write in your log "
    "(claims_log_<part>.md) a line `<id> stands: <why, for this patient>`."
)
UNSEARCHED = "what limits them was not looked for: %s. That is no support for any of them"
IN_PART = "only part of the claims bank is here: one without `limits` may be limited all the same"
HOLD_AGAINST = (
    "%s: the bank holds claims against %s (%s): change the item, make the action optional, or write in your "
    "log why it stands for this patient, '%s stands: <why>'"
)
JOINED = (
    "%s, key %s: rubric element %d asks for two things: a line each, with its own support, or call them by the "
    "one name they have together, joined by a hyphen if it is one drug (references/standards_rubric_claims.md)"
)
NO_SUCH_CLAIM = (
    "%s, key %s: rubric element %d rests on %s, which no claims file of this round holds"
)
DECISION_BARE = (
    "%s, key %s: rubric element %d is the main decision and asks for an action: write it with its support, "
    "'do [qc1]: the decision: …' (references/standards_rubric_claims.md)"
)
KEY_UNSUPPORTED = (
    "%s, key %s: its keyed option asks for an action, and the key cites no claim that supports it: take another "
    "decision point (references/author_claims.md §3)"
)
CALLED_REASONING = (
    "%s: called reasoning, and named with a test, a drug or a verb of doing, or a case's main decision: an action "
    "that you ask for is written 'do [qc1]: …'; a diagnosis, or the reading of a result given in the stem, stays as "
    "it is"
)
_BEST_RE = re.compile(
    r"^[ \t>#*_`-]*(?:best[ \t]+)?answers?[*_` \t]*[:.\u2013\u2014-][*_` \t]*", re.I | re.M
)
# where the best answer ends: a blank line, a list, or the next thing a key has (`Acceptable: …`)
_BEST_END_RE = re.compile(r"\n(?=[ \t]*(?:\n|[-*+][ \t]|\d+[.)][ \t]|[*_]*\w[\w ]{0,40}:))")
_NEXT_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[^a-z\s])")
_LETTER_RE = re.compile(
    r"\b(?i:correct|key(?:ed)?|answer|best)\b[^\n.;]{0,24}?(?<![\w'])\(?([A-H])\b(?!['\u2019])"
    r"|^[ \t>#*_`(-]*([A-H])\b(?=[*_`]*[).:,;\u2013\u2014-]|[*_`]+\s|\s*\(|\s*$)",
    re.M,
)
_STANDS_RE = re.compile(
    r"^[ \t>*_`-]*([^:\n]*?)[*_`]*[ \t]+stands?\b[*_` \t]*[:,\u2013\u2014-][*_` \t]*(\S.*)$", re.M
)


def _question(text, kid):
    """What the learner reads of short question `kid` (`Q2`): from its number to the next one's."""
    shown = present_blocks(text).get("questions") or ""
    number = int(kid[1:])
    at = [
        re.search(r"^[ \t>#*_-]*(?:Q|Question[ \t]+)%d\b" % n, shown, re.M | re.I)
        for n in (number, number + 1)
    ]
    return shown[at[0].start() : at[1].start() if at[1] else len(shown)] if at[0] else ""


def keyed_option(text, kid, prose):
    """The option of MCQ `kid` that its key's `prose` names as right, in its own words; the key's first
    sentence where the letter or the option cannot be read."""
    m = _LETTER_RE.search(prose)
    letter = (m.group(1) or m.group(2)) if m else None
    options = re.findall(
        r"(?:^|(?<=\s))[*_(-]*([A-H])[*_]*[).:][*_]*[ \t]+(.+?)(?=\s+[*_(-]*[A-H][*_]*[).:][*_]*[ \t]|\n|\Z)",
        _question(text, kid),
    )
    said = dict(options).get(letter) if letter else None
    return said or _NEXT_SENTENCE_RE.split(prose.strip())[0]


def best_answer(prose, names):
    """What the best answer of a focused question's key asks for: its first sentence, and those after it that
    open with a verb of doing; the rest of it gives the reasons."""
    m = _BEST_RE.search(prose)
    said = _BEST_END_RE.split((prose[m.end() :] if m else prose).strip())[0]
    first, *rest = _NEXT_SENTENCE_RE.split(" ".join(said.split())) or [""]
    return " ".join([first] + [s for s in rest if demand_asks(s, names, named=False)])


def round_demands(files, names):
    """[{"id", "what", "support": its claims, "without"?, "optional"? (it has no support, or no harm), "item",
    "part", "sid"}] of what a round written claims first asks for and marks by, in its order."""
    out = []
    for sealed in SEALED_FILES:
        text = files.get(sealed) or ""
        rubrics, prose = parse_rubrics(text, sealed)[0], key_prose(text)
        cited = checks_key_claims(text)
        for kid, h in parse_key_headers(text, sealed)[0].items():
            at = {
                "item": kid,
                "part": checks_part(sealed),
                "sid": h.get("subtopic") or h.get("topic"),
            }
            for n, e in enumerate(rubrics.get(kid) or [], 1):
                if e.get("kind") == ACTION or e.get("lacks") or e.get("either"):
                    asks, support = element_asks(e)
                    one = {"id": "%s.%d" % (kid, n), "what": asks, "support": support}
                    one.update({"without": e["without"]} if e.get("without") else {})
                    one.update({"optional": True} if is_optional(e) else {})
                    out.append(dict(one, **at))
            said = strip_citations(key_says(prose.get(kid))).strip()
            if h.get("type") == "mcq" and said:
                what, name = keyed_option(text, kid, said), kid
            elif h.get("type") == "focused" and said:
                what, name = best_answer(said, names), "%s %s" % (kid, BEST)
            else:
                continue
            if what.strip():
                out.append(dict({"id": name, "what": what, "support": cited.get(kid) or []}, **at))
    return out


def demand_answers(folder):
    """{id: why it stands for this patient} as the author's logs say it, the last word on each."""
    out = {}
    for sealed in SEALED_FILES:
        path = os.path.join(folder, CHECKS_LOG % checks_part(sealed))
        for ids, why in _STANDS_RE.findall(read_text(path) if os.path.isfile(path) else ""):
            for one in re.split(r"\s*(?:[,;&]|\band\b)\s*", ids):
                out[" ".join(one.split()).lower()] = " ".join(why.split())
    return out


def _searched(folder, demands, today):
    """limiting_claims of the work folder that `folder` (next/) lies in; never fails: an author is not
    kept waiting by a bank."""
    work = os.path.dirname(os.path.abspath(folder))
    info = work_info(work)
    if not info:
        return {"bank": None, "no_job": True}
    try:
        st = current_ledger(work, info)[0]
        today = today_from(argparse.Namespace(today=today, work=work))
        asked = [(d["what"][:DEMAND_CHARS_MAX], d["sid"]) for d in demands]
        return limiting_claims(work, info, st, asked, today)
    except Exception as exc:  # noqa: BLE001 - nothing waits on the bank (#939)
        return {"bank": None, "failed": type(exc).__name__}


def _before(folder):
    """{id: the demand} of DEMANDS_FILE as the check before wrote it."""
    try:
        with open(os.path.join(folder, DEMANDS_FILE), encoding="utf-8") as fh:
            return {d["id"]: d for d in json.load(fh)["demands"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _with_limits(folder, demands, today, room):
    """(what is said of the search itself, None when the whole bank was asked; [(a demand, its search, the claims
    that limit it)], all of these within `room` characters). What stands beside an action of its rubric is not
    said again of a best answer."""
    got = _searched(folder, demands, today)
    say = limits_said(got, UNSEARCHED, IN_PART)
    found = got.get("demands") if not say or say["searched"] else None
    shown = limits_with_room(found, room) if found else [[] for _ in demands]
    out, of_item = [], {}
    for d, one, claims in zip(demands, found or [{}] * len(demands), shown):
        seen = of_item.setdefault(d["item"], set())
        if d["id"].endswith(BEST):
            claims = [c for c in claims if c["id"] not in seen]
        seen |= {c["id"] for c in claims}
        out.append((d, one, claims))
    return say, out


def demands_listed(folder, files, names, today=None):
    """Write DEMANDS_FILE and return ({what `keys` prints of it}, [problems]); ({}, []) where a round asks for
    nothing that is written with its support."""
    demands, before = round_demands(files, names), _before(folder)
    if not demands:
        return {}, []
    say, limited = _with_limits(folder, demands, today, LIMITS_MAX)
    answers, first, rows = demand_answers(folder), {}, []
    for d, one, claims in limited:
        row = {k: d[k] for k in ("id", "what", "support", "without") if k in d}
        row["limits"] = [limit_entry(c, first.get(c["id"])) for c in claims]
        for c in claims:
            first.setdefault(c["id"], d["id"])
        if claims and one.get("nothing_for"):
            row["nothing_for"] = one["nothing_for"]
        why, was = answers.get(d["id"].lower()), before.get(d["id"]) or {}
        # an answer to what stood under this number before is none to what stands there now
        if why and not (was.get("stands") == why and was.get("what") != d["what"]):
            row["stands"] = why
        rows.append(row)
    doc = dict({"how": DEMANDS_HOW}, **({} if say is None else say), demands=rows)
    save_json(doc, os.path.join(folder, DEMANDS_FILE))
    # also where it cites the claim as its support: that hides what the claim says against it from no one
    against = [r for r in rows if r["limits"]]
    left = [r["id"] for r in against if "stands" not in r]
    out = {"listed": len(rows), "limited": len(against), "details": DEMANDS_FILE}
    out.update({} if say is None else {"say": say["say"]})
    which = "them" if len(left) > 1 else "it"
    return out, [HOLD_AGAINST % (", ".join(left), which, DEMANDS_FILE, left[0])] if left else []


# ---- what the checker is given to rule on (#940; what his word does: rulings.py)
#
# CHECKS_ASKED, a part's list, written as its check begins, and at the re-check for the items given again: a
# line for each action that costs a mark, each keyed option and each best answer, and after them one for each
# sentence of the kit and each card that advises more than that (`says`, #941, advice.py). No start names it: the
# brief that is opened only once every solver file is written does (item_check.md, ADR 0034). It is short, since the
# checker carries it to his end: a claim's words stand once, of a source its publisher and year, and the
# claims that limit share CHECK_ROOM characters, the nearest first, those of the advice ADVICE_ROOM.

CHECK_ROOM = LIMITS_MAX // 2  # as limits_with_room counts them, with the form's longer lines
ADVICE_ROOM = LIMITS_MAX // 4
ADVICE_UNSAID = (
    "%d more sentence(s) of this part give just the advice of a claim they cite, which the bank limits somewhere; "
    "there was no room for them here. Hold each against its claims, as every sentence"
)


def demands_to_check(folder, sealed, today=None):
    """Write a part's CHECKS_ASKED, unless it holds all that the part asks for and advises, as it stands: [{"id",
    "asks", "main"?, "support", "without"?, "limits"?, "limits_left_out"? (how many more there was no room for),
    "author"? (why it stands, by his log)}], and of advice [{"id", "says", "support", "limits"?, …}]. Returns how
    many. Without a bank to search it says so, and the rest holds."""
    path = checks_file(folder, CHECKS_ASKED, sealed)
    text = read_text(os.path.join(folder, sealed))
    again = checks_again(folder, sealed)
    finder, statements = finder_of(_ledger(folder)), folder_claim_statements(folder) or {}
    demands = [
        d
        for d in round_demands({sealed: text}, finder.names)
        if not d.get("optional") and (again is None or d["item"] in again)
    ]
    given = [x for x in checks_lines(path) if "id" in x]
    fell = [dict(x, what=x["asks"]) for _, x in checks_made_optional(folder, sealed)]
    narrowed = [
        (block, e) for (block, _), e in checks_mended(folder, sealed).items() if e.get("now")
    ]
    his = {(block, sentence_key(e["now"])) for block, e in narrowed}
    advice = advice_given(folder, sealed, demands + fell, finder, statements, his, again)
    advice = _named_as_before(advice, given)
    rows = [{"id": d["id"], "asks": d["what"], "support": d["support"]} for d in demands] + advice
    rows = [dict(x, support=[{"id": cid} for cid in x["support"]]) for x in rows]

    def asked(some):
        return {x["id"]: _as_listed(x) for x in some}

    older, now = asked(given), asked(rows)
    same = {x for x in now if older.get(x) == now[x]}
    if same >= {x["id"] for x in rows if not x.get("settled")}:
        return len(given)
    checks_rule_anew(folder, sealed, same)
    main = {d["id"] for d in demands_ruled(text, rows, ()) if d["main"]}
    before = _before(folder)
    say, limited = _with_limits(folder, demands, today, CHECK_ROOM)
    told = [dict(a, what=a["says"]) for a in advice]
    told = _with_limits(folder, told, today, ADVICE_ROOM)[1] if told else []
    unsaid = sum(bool(x[1].get("claims")) for x in told if x[0]["settled"] and not x[2])
    limited += [x for x in told if x[2] or not x[0]["settled"]]  # advice.py
    first, lines = {}, [] if say is None else [{"note": say["say"]}]

    def says(cid, words, name):
        """A claim's words once; after that where they stand."""
        if cid in first:
            return "the one beside %s" % first[cid]
        first[cid] = name
        return words

    for d, one, claims in limited:
        name, was = d["id"], before.get(d["id"]) or {}
        line = {"id": name, "says" if "says" in d else "asks": d["what"]}
        line.update({"main": True} if name in main else {})
        line["support"] = [
            {"id": x, "says": says(x, statements.get(x) or "no claims file holds it", name)}
            for x in d["support"]
        ]
        line.update({"without": d["without"]} if d.get("without") else {})
        line["limits"] = [
            {"id": c["id"], "says": says(c["id"], c["statement"], name), **_limit_where(c)}
            for c in claims
        ]
        left = 0 if name.endswith(BEST) else len(one.get("claims") or ()) - len(claims)
        line.update({"limits_left_out": left} if left else {})
        if was.get("stands") and was.get("what") == d["what"]:
            line["author"] = "stands: " + was["stands"]
        lines.append({k: v for k, v in line.items() if v or k == "support"})
    lines += [{"note": ADVICE_UNSAID % unsaid}] if unsaid else []
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
    return sum("id" in x for x in lines)


def _ledger(folder):
    """The ledger of the work folder that `folder` (next/) lies in; {} without one."""
    work = os.path.dirname(os.path.abspath(folder))
    try:
        return current_ledger(work, work_info(work))[0]
    except (CmeError, OSError, KeyError, TypeError, AttributeError):
        return {}


def _as_listed(x):
    """What a line of the list was written for: what is another by now is ruled on anew."""
    return x.get("asks"), x.get("says"), tuple(s["id"] for s in x.get("support") or [])


def _named_as_before(advice, given):
    """`advice` under the ids that the list written before has for it. A number counts the sentences of a block: once
    one is taken out (checks_cut), those after it would lose the rulings on them."""
    known, names = {}, {}
    for x in given:
        known.setdefault((_block_of(x["id"]), x.get("says"), _as_listed(x)[2]), []).append(x["id"])
    for a in advice:
        same = known.get((_block_of(a["id"]), a["says"], tuple(a["support"])))
        if same:
            names[id(a)] = same.pop(0)
    taken = set(names.values())
    for a in advice:
        name, n = names.get(id(a), a["id"]), 1
        while id(a) not in names and name in taken:
            n += 1
            name = "%s %d" % (_block_of(a["id"]), n)
        names[id(a)] = name
        taken.add(name)
    return [dict(a, id=names[id(a)]) for a in advice]


def _block_of(name):
    """Of a line on advice, its block (`case.4 teach` of `case.4 teach 2`) or its card."""
    return re.sub(r" \d+\Z", "", name)


def _limit_where(c):
    """Of a claim that limits, in few words: how near the case it stands, and whose it is."""
    src = c.get("source") if isinstance(c.get("source"), dict) else {}
    whose = [str(x) for x in (src.get("body") or src.get("title"), src.get("year")) if x]
    whose += ["tier %s" % c["tier"]] if c.get("tier") else []
    near = (c.get("limits") or {}).get("near")
    linked = (c.get("linked") or {}).get("by")
    out = {"near": near, "linked": linked and "by a %s" % linked, "from": ", ".join(whose)}
    return {k: v for k, v in out.items() if v}


REQUEST_LIMITS = "requested_limits.jsonl"  # in the work folder, for the checker of requested cards


def requested_advice(work):
    """The cards that the learner asked for in a round, as a kit's get it (#941): write REQUEST_LIMITS, [{"card": its
    fact key, "says", "limits"?}] of those that tell him to do something, with what the bank holds against it, for
    the one who checks them (evidence_scope.md §2). Returns its path; None when there is none."""
    path = in_work(work, REQUEST_FILE)
    finder = finder_of(_ledger(os.path.join(work, NEXT_DIR))) if path else None
    found = cards_that_advise(read_text(path), finder) if path else []
    if not found:
        return None
    told = [dict(c, what=c["says"], item=None, id=c["card"]) for c in found]
    say, limited = _with_limits(os.path.join(work, NEXT_DIR), told, None, ADVICE_ROOM)
    lines = [] if say is None else [{"note": say["say"]}]
    for c, _, claims in limited:
        limits = [{"id": x["id"], "says": x["statement"], **_limit_where(x)} for x in claims]
        lines.append(
            {"card": c["card"], "says": c["says"], **({"limits": limits} if limits else {})}
        )
    path = os.path.join(os.path.abspath(work), REQUEST_LIMITS)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
    return path


def form_of_demands(files, known, names):
    """([problems], [warnings]) of how the actions of a round written claims first are written, as its author alone
    is asked: what is no demand as it stands, a line for two actions, support that no claims file holds
    (`known`: their ids), a keyed action without any; and the lines of reasoning that name something to do."""
    problems, called = [], []
    for sealed in SEALED_FILES:
        text = files.get(sealed) or ""
        problems += demand_problems(text, sealed, decides=True)
        headers = parse_key_headers(text, sealed)[0]
        for kid, elements in parse_rubrics(text, sealed)[0].items():
            settled = (headers.get(kid) or {}).get("aspect") in DOING_ASPECTS
            for n, e in enumerate(elements, 1):
                asked = e.get("kind") == ACTION or e.get("lacks")
                lost = [
                    cid for cid in e.get("support") or () if known is not None and cid not in known
                ]
                if lost:
                    problems.append(NO_SUCH_CLAIM % (sealed, kid, n, ", ".join(lost)))
                if asked and demand_joins(e["element"], names):
                    problems.append(JOINED % (sealed, kid, n))
                if e.get("kind") or e.get("either"):
                    continue
                decides = opens_with_decision(e["element"])
                if decides and settled:
                    continue  # demand_problems has said so
                if decides and demand_asks(e["element"], names, named=False):
                    problems.append(DECISION_BARE % (sealed, kid, n))
                elif demand_asks(e["element"], names) or decides and kid == "case":
                    called.append("%s.%d" % (kid, n))
        prose, cited = key_prose(text), checks_key_claims(text)
        for kid, h in headers.items():
            said = strip_citations(key_says(prose.get(kid)))
            bare = h.get("type") == "mcq" and said.strip() and not cited.get(kid)
            if bare and demand_asks(keyed_option(text, kid, said), names):
                problems.append(KEY_UNSUPPORTED % (sealed, kid))
    return problems, [CALLED_REASONING % ", ".join(called)] if called else []


def cmd_keys(args):
    """The author's last step: author_check, and of a round written claims first how its actions are
    written and what the bank holds against each. Prints names and counts only."""
    out, folder, plan = author_check(args)
    if folder and (plan or {}).get("claims_first") is True:
        files = {
            n: read_text(os.path.join(folder, n))
            for n in SEALED_FILES
            if os.path.isfile(os.path.join(folder, n))
        }
        names = demand_names()
        problems, warnings = form_of_demands(files, folder_claim_ids(folder), names)
        listed, left = demands_listed(folder, files, names, args.today)
        out["problems"] += [p for p in problems if p not in out["problems"]] + left
        out["ok"] = not out["problems"]
        if listed:
            out["demands"] = listed
        if warnings:
            out["warnings"] = (out.get("warnings") or []) + warnings
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out["ok"] else 1
