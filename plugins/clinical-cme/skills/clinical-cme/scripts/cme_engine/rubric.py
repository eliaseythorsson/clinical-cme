# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A rubric element as the examiner marked it: what it asks for, what leaving it out would have
changed, and whether it counts (issue #938, spec #936)."""

import re

# ---------------------------------------------------------------- what an element asks for, and whether it counts
#
# An element is marked down (partial, missed) only by saying what it asks for, `asks`: an action, or
# reasoning; and for an action what leaving it out would have changed for this patient, `without`. One
# that the bank holds something against (`limits`, forms.py) is asked the same, whatever it is called.
# `nothing: <why>` there **sets it aside**: it costs no score, has no cause, error, gap, point or step, and
# nothing in the feedback advises it. The words are the examiner's; what they do is decided here alone,
# and the draft, the save and the choice of episodes ask `element_costs`. Of two actions joined in one
# element the supported one is marked, and the other stands in `aside`: `<the action>: <why>`.
#
# A statement that says in other words that nothing would have changed is neither: the draft asks again
# (`would not have changed treatment` stood beside a mark that was kept, in the round of #936).

ASKS = ("action", "reasoning")
SHORT_MARKS = ("partial", "missed")  # the marks that cost
_SEP = r"[\s:;,.(\u2013\u2014-]*"
# `nothing`, alone or as a whole sentence, then the reason
_NOTHING_RE = re.compile(
    r"^\W*nothing(?:\s+(?:here|would\s+(?:have\s+)?(?:change[ds]?|been\s+different|differ(?:ed)?|"
    r"gone\s+differently)|change[ds]?|lost|is\s+lost|was\s+lost))?"
    r"(?:\s*$|\s*[:;,.(\u2013\u2014-]|(?=\s+(?:because|as|since)\b))"
    + _SEP
    + r"(?:(?:because|as|since)\b\s*)?(.*)$",
    re.I | re.S,
)
_NO_CHANGE_RE = re.compile(
    r"\bnothing\b(?!\s+by\s+mouth)|\bunchanged\b|\bno\s+(?:\w+\s+){0,2}?(?:change|difference)\b"
    r"|\b(?:would|will|could|did|does|do)(?:\s+not|n['\u2019]t)\s+(?:have\s+)?(?:\w+ly\s+|much\s+)?"
    r"(?:chang|alter|affect|influenc|matter|differ)\w*"
    r"|\bsame\s+(?:treatment|management|plan|outcome|course|decision|diagnosis)\b"
    r"|^\W*(?:no|none|nil|n/?a|not\s+applicable)?\W*$",
    re.I,
)
_YET_RE = re.compile(r";|\b(?:but|however|although|though|yet|except|only|while|whereas)\b", re.I)
_PART_RE = re.compile(r"^\s*([^:]*[^\s:])\s*:\s*(\S.*)$", re.S)


def _said_in(e, key):
    return " ".join(str(e.get(key) or "").split())


def _short(e):
    return isinstance(e, dict) and e.get("mark") in SHORT_MARKS


def element_limited(e):
    """Whether the bank holds claims against what an element asks for: those beside it, or those that
    the form had no room for."""
    return bool(e.get("limits") or e.get("limits_left_out"))


def _nothing(text):
    """(whether a statement says that nothing would have changed, the reason it gives). None: it reads
    so, and is neither that nor a change."""
    m = _NOTHING_RE.match(text)
    if m:
        return True, m.group(1).strip(" .)")
    if _NO_CHANGE_RE.search(text) and not _YET_RE.search(text):
        return None, ""
    return False, ""


def element_aside(e):
    """Why an element marked down is set aside, or None when it counts (or is no miss)."""
    if not _short(e) or (e.get("asks") == "reasoning" and not element_limited(e)):
        return None
    nothing, why = _nothing(_said_in(e, "without"))
    return why if nothing else None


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
    asks, without, unclear, reasoning, part = [], [], [], [], []
    for n, e in enumerate(it.get("rubric") or [], 1):
        if not isinstance(e, dict):
            continue
        name = "%s.%d" % (it.get("key"), n)
        if _said_in(e, "aside") and not _PART_RE.match(_said_in(e, "aside")):
            part.append(name)
        if not _short(e):
            continue
        nothing, _ = _nothing(_said_in(e, "without")) if _said_in(e, "without") else (False, "")
        if e.get("asks") not in ASKS:
            asks.append(name)
        elif e["asks"] == "reasoning" and not element_limited(e):
            reasoning += [name] if nothing else []
            continue
        elif not _said_in(e, "without") or (nothing and not element_aside(e)):
            without.append(name)
        unclear += [name] if nothing is None else []
    lines = (
        (
            "what %s asks for (`asks`: action or reasoning), and for an action what leaving it out would "
            "have changed for this patient (`without`: a few words, or `nothing: <why>`, which sets it "
            "aside)",
            asks,
        ),
        (
            "what leaving out %s would have changed for this patient (`without`: a few words, or "
            "`nothing: <why>`, which sets it aside)",
            without,
        ),
        (
            "`without` of %s, which reads as if nothing would have changed: `nothing: <why>` sets it "
            "aside; else say what would have gone differently",
            unclear,
        ),
        (
            "%s, set aside though it asks for reasoning and no claim limits it: leave `without` blank, "
            "or call it an action",
            reasoning,
        ),
        ("`aside` of %s as `<the action>: <why nothing would have changed>`", part),
    )
    return [line % ", ".join(names) for line, names in lines if names]
