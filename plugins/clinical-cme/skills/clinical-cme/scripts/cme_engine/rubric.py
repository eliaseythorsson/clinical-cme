# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A rubric element as the examiner marked it: what it asks for, what leaving it out would have
changed, and whether it counts (issue #938, spec #936)."""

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

ASKS = ("action", "reasoning")
NOTHING = "nothing"
CHANGES = ("something", NOTHING)
SHORT_MARKS = ("partial", "missed")  # the marks that cost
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


def _said_in(e, key):
    return " ".join(str(e.get(key) or "").split())


def _short(e):
    return isinstance(e, dict) and e.get("mark") in SHORT_MARKS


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
    if not _short(e) or (e.get("asks") == "reasoning" and not element_limited(e)):
        return None
    return _said_in(e, "without") if e.get("changes") == NOTHING else None


def element_costs(e):
    """Whether an element costs the learner a mark: marked partial or missed, and not set aside."""
    return _short(e) and element_aside(e) is None


def elements_counted(rubric):
    """[(number, element)] of the elements that count, in the rubric's order."""
    some = [(n, e) for n, e in enumerate(rubric or [], 1) if isinstance(e, dict)]
    return [(n, e) for n, e in some if element_aside(e) is None]


def element_part_aside(e):
    """(the action, why) of the one of two joined actions that is set aside; None without one."""
    m = _PART_RE.match(_said_in(e, "aside"))
    return m.groups() if m and element_aside(e) is None else None


def elements_aside(it):
    """What the examiner set aside in an item of the grading form, in its order: [{"id": `Q2.1`, "n",
    "what": the action, "why", "part": whether it is one of two joined in the element}]."""
    out = []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not isinstance(e, dict):
            continue
        why, part = element_aside(e), element_part_aside(e)
        if why is None and not part:
            continue
        what, why = part or (_said_in(e, "element"), why)
        entry = {"id": "%s.%d" % (it.get("key"), n), "n": n, "what": what, "why": why}
        out.append(dict(entry, part=bool(part)))
    return out


def demand_counts(items):
    """What the marks of a round's items say of its elements (#938), None without a rubric: how many
    `elements` they have, how many the bank held claims against (`limited`), how many of those were
    marked down all the same (`kept`), how many actions were `set_aside`, and `which`: [{"id", "what",
    "why", "limits": the ids of the claims shown beside it}]."""
    rubrics = [it.get("rubric") for it in items or [] if isinstance(it, dict)]
    every = [e for some in rubrics if isinstance(some, list) for e in some if isinstance(e, dict)]
    if not every:
        return None
    which = []
    for it in items:
        for a in elements_aside(it) if isinstance(it, dict) else ():
            ids = it["rubric"][a["n"] - 1].get("limits")
            which.append(dict({k: a[k] for k in ("id", "what", "why")}, limits=list(ids or ())))
    limited = [e for e in every if element_limited(e)]
    return {
        "elements": len(every),
        "limited": len(limited),
        "kept": sum(1 for e in limited if element_costs(e)),
        "set_aside": len(which),
        "which": which,
    }


def unsaid(it):
    """What the marks of an item still have to say, as the draft asks for it: [] when nothing."""
    asks, without, same, other, reasoning, part = [], [], [], [], [], []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not isinstance(e, dict):
            continue
        name = "%s.%d" % (it.get("key"), n)
        if _said_in(e, "aside") and not _PART_RE.match(_said_in(e, "aside")):
            part.append(name)
        if not _short(e):
            continue
        changes, said = e.get("changes"), _said_in(e, "without")
        if e.get("asks") not in ASKS:
            asks.append(name)
        elif e["asks"] == "reasoning" and not element_limited(e):
            reasoning += [name] if changes == NOTHING else []
        elif changes not in CHANGES or not said:
            without.append(name)
        else:
            none, change = _told_apart(said)
            same += [name] if changes != NOTHING and none and not change else []
            other += [name] if changes == NOTHING and change else []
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
    )
    return [line % ", ".join(names) for line, names in lines if names]
