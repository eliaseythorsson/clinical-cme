# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A rubric element, as its author wrote it and as the examiner marked it: what it asks for, what leaving it
out would have changed, and whether it counts (issues #938 and #939, spec #936)."""

import re

# ---------------------------------------------------------------- what an element asks for, and whether it counts
#
# An element is marked down (partial, missed) only by saying what it asks for, `asks`: an action, or
# reasoning; and for an action whether leaving it out would have changed `something` or `nothing` for this
# patient, `changes`, with what, or why nothing, in `without`. One that the bank holds something against
# (`limits`, forms.py) is asked the same, whatever it is called. `nothing` **sets it aside**: it costs no
# score, has no cause, error, gap, point or step, and nothing in the feedback advises it. What the words do
# is decided here alone: the draft, the save and the choice of episodes ask `element_costs`. Of two actions
# joined in one element the supported one is marked, and the other stands in `aside`: `<the action>: <why>`.
#
# The choice is closed, so no wording decides it. The words beside it are only held against it: the draft
# asks again where they say the opposite (`would not have changed treatment` stood beside a mark that was
# kept, in the round of #936; a stroke named after a `but` belongs to no `nothing`).
#
# What the author of a round written claims first said of an action (#939, keys.py) is in the form when the
# examiner opens it: `asks`, and in `without` what goes wrong without it, opened by AUTHOR_SAYS: kept or
# changed. Of any other line `asks` is left blank: a mark down has less to say of reasoning, and a rule on words
# took one action in six for it. `changes` is never filled in, whatever the bank holds against the action or does
# not hold: about one in four that a claim limits is found by no search (ADR 0045), so that none was found says
# nothing.
#
# An **optional** element earns credit and never costs a mark, whoever made it one: marked `hit`, or NOT_DONE.
# It is in no count but its own, no point and no step says that it is missing, and it is advised no more than
# what was set aside. One with `wrong` (why) the round's checker found wrong for this patient (#940): it earns
# nothing either, and is no step where it was done. The **main decision** of an item, which opens with `the
# decision:`, is never optional, and what optional elements earn lifts no item over it.

ACTION, REASONING = "action", "reasoning"
ASKS = (ACTION, REASONING)
OPTIONAL = "optional"
NOT_DONE = "not done"
OPTIONAL_MARKS = ("hit", NOT_DONE)
AUTHOR_SAYS = "author: "
NOTHING = "nothing"
CHANGES = ("something", NOTHING)
SHORT_MARKS = ("partial", "missed")  # the marks that cost
MARKS = ("hit",) + SHORT_MARKS
_NO_CHANGE_RE = re.compile(
    r"\bnothing\b(?!\s+by\s+mouth)|\bunchanged\b"
    r"|\bno\s+(?:\w+\s+){0,2}?(?:changes?|difference|effect|impact|influence|consequences?|bearing"
    r"|benefit|gain|harm|need|reason|indication|role|value)\b"
    r"|\b(?:would|will|could|did|does|do)(?:\s+not|n['\u2019]t)\s+(?:have\s+)?(?:\w+ly\s+|much\s+)?"
    r"(?:chang|alter|affect|influenc|matter|differ|help|benefit|add)\w*"
    r"|\b(?:not|never)\s+(?:\w+\s+){0,2}?(?:needed|necessary|required|indicated|useful|helpful|warranted"
    r"|affected|altered|changed|different|relevant)\b"
    r"|\b(?:unnecessary|irrelevant|redundant|superfluous|pointless|needless|optional)\b"
    r"|\b(?:the\s+)?same\s+(?:treatment|management|plan|outcome|course|decision|diagnosis|result)\b"
    r"|\b(?:stay|stays|stayed|remain|remains|remained|is|was|be|been)\s+(?:exactly\s+|just\s+)?the\s+same\b"
    r"|^\W*(?:no|none|nil|n/?a|not\s+applicable)?\W*$",
    re.I,
)
_YET_RE = re.compile(r";|\b(?:but|however|although|though|yet|except|only|while|whereas)\b", re.I)
_WOULD_RE = re.compile(r"\b(?:would|could|might)\b", re.I)
_PART_RE = re.compile(r"^\s*([^:]*[^\s:])\s*:\s*(\S.*)$", re.S)
_DECISION_RE = re.compile(r"^\W*(?:the\s+)?(?:main\s+)?decision\W*?:", re.I)
# what an author says goes wrong, when it is that nothing does: only where the whole says so, since `nothing
# protects the stomach` and `a drug of no benefit for a week` name a harm
_NOTHING_RE = re.compile(
    r"^\W*(?:nothing(?:\s+(?:much|really|at\s+all|would|will|changes|changed|is\s+lost|goes\s+wrong|happens"
    r"|known)\b.*)?|none|nil|n/?a|unknown|unclear|not\s+applicable"
    r"|(?:it\s+)?(?:makes\s+)?no\s+(?:real\s+|clinical\s+)?(?:change|difference|harm|effect|consequence|loss)"
    r"s?\b.*)?\W*$",
    re.I | re.S,
)
OPTIONAL_WHY = "optional: no source asks for it in this patient"
# written by the engine alone, beside OPTIONAL, of an action whose support did not stand the checks: its author
# named a source, so nobody is told that there is none
UNCONFIRMED = "unconfirmed"
UNCONFIRMED_WHY = "optional: its support could not be confirmed"
MAIN_MISSED_MAX = 2  # the score of an item whose main decision was wrong (feedback_live.md §2 B2)


def _said_in(e, key):
    return " ".join(str(e.get(key) or "").split())


def _short(e):
    return isinstance(e, dict) and e.get("mark") in SHORT_MARKS


def opens_with_decision(text):
    """Whether the text of an element says that it is its item's main decision."""
    return bool(_DECISION_RE.match(str(text or "")))


def is_optional(e):
    """Whether an element, as written (`kind`) or in the grading form, earns credit and never costs a mark."""
    return isinstance(e, dict) and (e.get("kind") == OPTIONAL or e.get("optional") is True)


def _credited(e):
    """Whether an element is an optional one that the learner did, and that is not wrong for the patient."""
    return is_optional(e) and e.get("mark") == "hit" and not e.get("wrong")


def main_elements(elements):
    """The numbers of the elements that hold an item's main decision: those that open with `the decision:`;
    where none does, those that accept either of two positions (#795), or else the first that is not optional."""
    some = [(n, e) for n, e in enumerate(elements or [], 1) if isinstance(e, dict)]
    named = [n for n, e in some if opens_with_decision(e.get("element"))]
    named = named or [n for n, e in some if e.get("either")]
    return named or [n for n, e in some if not is_optional(e)][:1]


def nothing_lost(without):
    """Whether what an author says goes wrong without an action is that nothing does."""
    return bool(_NOTHING_RE.match(str(without or "")))


def element_marked(e):
    """Whether an element has a mark that it can have."""
    return isinstance(e, dict) and e.get("mark") in (OPTIONAL_MARKS if is_optional(e) else MARKS)


def element_limited(e):
    """Whether the bank holds claims against what an element asks for: those beside it, or those that
    the form had no room for."""
    return bool(e.get("limits") or e.get("limits_left_out"))


def _told_apart(text):
    """(whether a statement says that nothing would have changed, whether after a `but` it says what
    would have)."""
    first, *rest = _YET_RE.split(text)
    change = any(_WOULD_RE.search(x) and not _NO_CHANGE_RE.search(x) for x in rest)
    return bool(_NO_CHANGE_RE.search(first)), change


def element_aside(e):
    """Why an element marked down is set aside, or None when it counts (or is no miss)."""
    if not _short(e) or is_optional(e) or (e.get("asks") == REASONING and not element_limited(e)):
        return None
    return _said_in(e, "without") if e.get("changes") == NOTHING else None


def element_costs(e):
    """Whether an element costs the learner a mark: marked partial or missed, not set aside, and never one
    that is optional, whatever its mark."""
    return _short(e) and not is_optional(e) and element_aside(e) is None


def elements_counted(rubric):
    """[(number, element)] of the elements that count, in the rubric's order."""
    some = [(n, e) for n, e in enumerate(rubric or [], 1) if isinstance(e, dict)]
    return [(n, e) for n, e in some if not is_optional(e) and element_aside(e) is None]


def elements_shown(rubric):
    """The same of those the learner is shown as his answer's steps: what counts, and the optional ones that
    he did and is credited for."""
    some = [(n, e) for n, e in enumerate(rubric or [], 1) if _credited(e)]
    return sorted(elements_counted(rubric) + some, key=lambda x: x[0])


def main_missed(it):
    """Whether an item's main decision was marked missed, and counts."""
    rubric = it.get("rubric") if isinstance(it.get("rubric"), list) else []
    main = [rubric[n - 1] for n in main_elements(rubric)]
    return any(e.get("mark") == "missed" and element_costs(e) for e in main)


def credit_lifts(it):
    """Whether an item whose main decision was missed has an optional element that the learner did: credit that
    may not lift its score over MAIN_MISSED_MAX."""
    return any(map(_credited, it.get("rubric") or [])) and main_missed(it)


def element_part_aside(e):
    """(the action, why) of the one of two joined actions that is set aside; None without one."""
    m = _PART_RE.match(_said_in(e, "aside"))
    return m.groups() if m and element_aside(e) is None else None


def elements_aside(it):
    """What the feedback on an item of the grading form advises nobody to do, in its order: what the examiner
    set aside, and the optional elements (`optional`, `wrong` where it is that for the patient, and `done` where
    the learner did it): [{"id": `Q2.1`, "n", "what": the action, "why", "part": whether it is one of two
    joined in the element}]."""
    out = []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not isinstance(e, dict):
            continue
        entry = {"id": "%s.%d" % (it.get("key"), n), "n": n, "what": _said_in(e, "element")}
        why, part = element_aside(e), element_part_aside(e)
        if is_optional(e):
            done, wrong = e.get("mark") == "hit", _said_in(e, "wrong")
            why = wrong or (UNCONFIRMED_WHY if e.get(UNCONFIRMED) else OPTIONAL_WHY)
            entry.update(why=why, part=False, optional=True, done=done)
            out.append(dict(entry, wrong=True) if wrong else entry)
        elif part:
            out.append(dict(entry, what=part[0], why=part[1], part=True))
        elif why is not None:
            out.append(dict(entry, why=why, part=False))
    return out


def demand_counts(items):
    """What the marks of a round's items say of its elements (#938), None without a rubric: how many
    `elements` they have, how many the bank held claims against (`limited`), how many of those were
    marked down all the same (`kept`), how many actions were `set_aside`, and `which`: [{"id", "what",
    "why", "limits": the ids of the claims shown beside it}]; and where any is `optional`, how many are, and
    how many of them the learner did (`credited`)."""
    rubrics = [it.get("rubric") for it in items or [] if isinstance(it, dict)]
    every = [e for some in rubrics if isinstance(some, list) for e in some if isinstance(e, dict)]
    if not every:
        return None
    which = []
    for it in items:
        for a in elements_aside(it) if isinstance(it, dict) else ():
            if a.get("optional"):
                continue
            ids = it["rubric"][a["n"] - 1].get("limits")
            which.append(dict({k: a[k] for k in ("id", "what", "why")}, limits=list(ids or ())))
    limited = [e for e in every if element_limited(e)]
    out = {
        "elements": len(every),
        "limited": len(limited),
        "kept": sum(1 for e in limited if element_costs(e)),
        "set_aside": len(which),
        "which": which,
    }
    optional = [e for e in every if is_optional(e)]
    if optional:
        out.update(optional=len(optional), credited=sum(map(_credited, optional)))
    return out


def unsaid(it):
    """What the marks of an item still have to say, as the draft asks for it: [] when nothing."""
    asks, without, same, other, reasoning, part, optional = [], [], [], [], [], [], []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not isinstance(e, dict):
            continue
        name = "%s.%d" % (it.get("key"), n)
        if is_optional(e):
            optional += [] if element_marked(e) else [name]
            continue
        if _said_in(e, "aside") and not _PART_RE.match(_said_in(e, "aside")):
            part.append(name)
        if not _short(e):
            continue
        changes, said = e.get("changes"), _said_in(e, "without")
        if e.get("asks") not in ASKS:
            asks.append(name)
        elif e["asks"] == REASONING and not element_limited(e):
            reasoning += [name] if changes == NOTHING else []
        elif changes not in CHANGES or not said:
            without.append(name)
        else:
            none, change = _told_apart(said)
            theirs = said.startswith(AUTHOR_SAYS)  # what goes wrong is no reason for `nothing`
            same += [name] if changes != NOTHING and none and not change else []
            other += [name] if changes == NOTHING and (change or theirs) else []
    lines = (
        (
            "what %s asks for (`asks`: action or reasoning), and for an action whether leaving it out would "
            "have changed something for this patient (`changes`: something or nothing, which sets it aside; "
            "`without`: what, or why nothing)",
            asks,
        ),
        (
            "what leaving out %s would have changed for this patient (`changes`: something or nothing, which "
            "sets it aside; `without`: what, or why nothing)",
            without,
        ),
        (
            "`changes` of %s is something, and `without` reads as if nothing would have changed: choose "
            "nothing, or say what would have gone differently",
            same,
        ),
        (
            "`changes` of %s is nothing, and `without` names what would have gone differently: choose "
            "something, or leave it out of the reason",
            other,
        ),
        (
            "%s, set aside though it asks for reasoning and no claim limits it: leave `changes` blank, "
            "or call it an action",
            reasoning,
        ),
        ("`aside` of %s as `<the action>: <why nothing would have changed>`", part),
        ("%s, which is optional: hit or `not done`, never partial or missed", optional),
    )
    return [line % ", ".join(names) for line, names in lines if names]
