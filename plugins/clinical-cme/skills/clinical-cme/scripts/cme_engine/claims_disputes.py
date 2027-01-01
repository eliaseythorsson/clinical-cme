# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""What a dispute that the learner wins teaches their claims bank (issue #942, ADR 0044)."""

import re

from .bank_merge import BANK_OUT_LINKS
from .bank_own import BANK_LINKS_DOC, links_leave
from .bank_place import bank_listed, own_bank
from .claims import claims_round, claims_secret
from .claims_checks import checks_bank_points
from .claims_cues import cue_mark
from .claims_format import (
    CLAIM_SUBJECTS_MAX,
    claim_exact,
    claim_link_id,
    claim_link_problems,
    claim_subtopic,
)
from .claims_limits import demand_subjects
from .claims_search import live_searches
from .constants import DISPUTE_FAULTS, SKILL_VERSION
from .prepared import round_claims
from .record import dispute_fault, dispute_won
from .round_text import key_id
from .subjects import SubjectIndex, subject_list
from .utilities import die, iso

# ---------------------------------------------------------------- what a dispute teaches the bank (issue #942)
#
# A settled dispute says what was at fault (`fault` of its `grade_changes` entry; disputes.md): the
# **claim**, which is then contested (prepared.claims_lost); the **demand** made on it, when the claim is
# accurate and the round asked for more than it supports in this patient; or neither. A demand at fault
# leaves the claim's standing as it was, and makes a link: the claim that the reply rested on (`limited_by`)
# limits the one that the demand rested on (`claim`), or, where that was none, the action itself (`demand`) in the
# item's sub-topic. An upheld mark makes none, and the author of a round never does.
#
# The engine writes the link, not the examiner: where a claim lies and what it says are taken from what the
# round held and from what a search while grading gave, and the subjects of the action from its words, by the
# subject list. A page that the examiner read for the dispute is named by its address: the finding on it goes to the
# bank as every other does, and the link with it, under the id that the finding has as a claim. It counts once
# that claim is there.


def faults_said(refl):
    """Stops a close whose reflection has a dispute that was won and does not say what was at fault: the
    bank would doubt a claim for a demand that went beyond it, or keep nothing of it."""
    for g in (refl or {}).get("grade_changes") or []:
        if isinstance(g, dict) and g.get("fault") and g["fault"] not in DISPUTE_FAULTS:
            die(
                "a dispute's `fault` is one of %s, not %r (disputes.md). Nothing was recorded"
                % (", ".join(DISPUTE_FAULTS), g["fault"])
            )
        if dispute_won(g) and dispute_fault(g) is None:
            die(
                "the dispute on %s was settled %s without saying what was at fault: give its `grade_changes` "
                "entry a `fault`: `claim` (the fact it rests on is wrong or outdated, or says more than its source), "
                "`demand` (that fact holds, and the round asked for more than it supports in this patient) or "
                "`neither` (disputes.md), and run close again. Nothing was recorded"
                % (g.get("item") or g.get("topic") or "an item", g["outcome"])
            )


def demands_at_fault(refl):
    """The disputes of a reflection in which the demand was at fault."""
    return [
        g
        for g in (refl or {}).get("grade_changes") or []
        if dispute_won(g) and dispute_fault(g) == "demand"
    ]


def claims_misused(refl, names):
    """The ids in the bank of the claims that a demand at fault rested on: accurate, and as they were. `names`
    as in prepared.claims_lost."""
    named = [g.get("claim") for g in demands_at_fault(refl)]
    return {names[x][0] for x in named if isinstance(x, str) and x in names}


def _known(work, names, late):
    """({id: (point, the digest of what it said)} of the claims that the round held, the same of those that a
    search in this session gave). `late`: the round's own files are not here."""
    held, found = {cid: (point, None) for cid, point in names.values()}, {}
    for part in (round_claims(work) or {}).values() if not late else ():
        part = part if isinstance(part, dict) else {}
        words = part.get("held_words") if isinstance(part.get("held_words"), dict) else {}
        held.update({c: (held[c][0], d) for c, d in words.items() if c in held})
        for c in part.get("claims") or []:
            if isinstance(c, dict) and c.get("id") in held:
                held[c["id"]] = (held[c["id"]][0], claim_exact(c))
    for x in live_searches(work):
        for cid, row in (x.get("claims") or {}).items():
            if row.get("point"):  # one noted by an engine from before links says neither
                found[cid] = (row["point"], row.get("words"))
    return held, found


def _findings_on(url, findings):
    """The findings of this close on the page `url`: of several, those whose words limit something."""
    mine = [f for f in findings if str(f.get("url")).rstrip("/") == url.rstrip("/")]
    limiting = [f for f in mine if cue_mark(f["statement"])]
    return limiting if len(mine) > 1 and limiting else mine


def _asked_in(items, g):
    """The sub-topic of the item that a dispute is about, else its topic; None when it names no item."""
    want = str(g.get("item") or "").strip()
    want = "case" if re.match(r"case\b", want, re.I) else key_id(want)
    on_topic = [it for it in items if it.get("topic") == g.get("topic")]
    for some in (on_topic, items):
        for it in some:
            if want and want in (key_id(it.get("key")), it.get("type")):
                return it.get("subtopic") or it.get("topic")
    return next((it.get("subtopic") or it.get("topic") for it in on_topic), None)


LINK_NAMES_NONE = (
    "it names nothing that limits the demand (`limited_by`): the id of the claim your reply rested on, as a "
    "search gave it, or the address of the page in `live_findings.json`. Your reply rested on neither: go on"
)
LINK_NOT_KNOWN = (
    "%s is no claim that this round held or that a search in this session gave, and no page of its live "
    "findings: search for it (`claims-search --demand`) and close again"
)
LINK_NO_SUBJECT = (
    "it names no claim that the demand rested on, and `demand` names no test, drug or step that the subject "
    "list has: name it there as a clinician does, and close again"
)


def _links_of(g, items, names, known, findings, index, points, date):
    """([the links that one dispute makes], [why one could not be made]). `known`: _known's two."""
    held, found = known
    limited = names.get(g["claim"]) if isinstance(g.get("claim"), str) else None
    subjects, stop = demand_subjects(str(g.get("demand") or ""), index)
    subjects = subjects[:CLAIM_SUBJECTS_MAX]
    named = g.get("limited_by") or []
    named = [named] if isinstance(named, str) else named if isinstance(named, list) else []
    if not named:
        return [], [LINK_NAMES_NONE]
    if not limited and not subjects:
        return [], [LINK_NO_SUBJECT]
    out, why = [], []
    for name in map(str, named):
        cid = names[name][0] if name in names else name
        if cid in found or cid in held:
            limiting = [(cid,) + (found.get(cid) or held[cid])]
        else:
            limiting = [(f["id"], f["point"], claim_exact(f)) for f in _findings_on(name, findings)]
        if not limiting:
            why.append(LINK_NOT_KNOWN % name)
        for cid, point, digest in limiting:
            link = {"claim": cid, "point": point, "date": date, "by": "dispute"}
            words = {"claim": digest} if digest else {}
            if limited:
                link["limits"] = "%s@%s" % limited
                said = held.get(limited[0], (None, None))[1] or found.get(limited[0], (None,))[-1]
                words.update({"limits": said} if said else {})
            if subjects:
                link.update({"subjects": subjects}, **({"stop": True} if stop else {}))
            if words:
                link["words"] = words
            near = [
                _asked_in(items, g),
                limited and claim_subtopic(limited[1]),
                claim_subtopic(point),
            ]
            link["on"] = next((x for x in near if x in points), near[-1])
            link["id"] = claim_link_id(link)
            if claim_link_problems(link, points=points):
                why.append("a link that is not in the bank's form")  # as a claim that limits itself
            elif link["id"] not in [x["id"] for x in out]:
                out.append(link)
    return out, why


LINKS_KEPT = "claims_links"  # in the ledger: {session: [its links]}
LINKS_ROUNDS = 30  # of so many rounds: a dispute is corrected soon, or `bank --unlink` is there
LINK_UNDONE = (
    "a link that an earlier run of this close took back is made again, and the bank keeps it as taken back: tell "
    "the learner that it does not count"
)


def _links_taken_back(st, sid, links, doc_id, date):
    """(what a close run again adds to its `links`, as `undone`: those its earlier run made that the disputes do
    not make any longer, once the bank may have them, their document being off the ledger's list; the ids of those
    it makes that were taken back). Keeps in the ledger what this close made (in place)."""
    kept = st.get(LINKS_KEPT) if isinstance(st.get(LINKS_KEPT), dict) else {}
    was = kept.get(sid) if isinstance(kept.get(sid), list) else []
    was = {x["id"]: x for x in was if isinstance(x, dict) and not claim_link_problems(x)}
    now = {x["id"] for x in links}
    waits = doc_id in [x["id"] for x in bank_listed(st)]
    back = [dict({"undone": date}, **x) for k, x in was.items() if k not in now]
    # of a document that no bank has taken yet, only what an earlier one had is to be taken back
    back = [x for x in back if not waits or "undone" in was[x["id"]]]
    blocked = {k: was[k]["undone"] for k in now if "undone" in was.get(k, {}) and not waits}
    rows = [dict(x, undone=blocked[x["id"]]) if x["id"] in blocked else x for x in links] + back
    rest = {k: v for k, v in kept.items() if k != sid}
    rest = dict(list(rest.items())[1 - LINKS_ROUNDS :], **({sid: rows} if rows else {}))
    if rest:
        st[LINKS_KEPT] = rest
    else:
        st.pop(LINKS_KEPT, None)
    return back, list(blocked)


def links_at_close(work, st, info, sess, refl, names, findings, created, today, late):
    """What the disputes of a round add to the learner's bank beside what the close leaves for it (in place):
    ([(store path, document)] to publish, {"links": how many, "links_undone": how many are taken back}, [a line for
    each dispute that made none])."""
    if not own_bank(st):
        return [], {}, []
    sid, date = sess["id"], iso(today)
    items = [it for it in sess.get("items") or [] if isinstance(it, dict)]
    links, said = [], []
    todo = demands_at_fault(refl)
    if todo:
        index, points = SubjectIndex(subject_list()), checks_bank_points()
        known = _known(work, names, late)
        for g in todo:
            made, why = _links_of(g, items, names, known, findings, index, points, date)
            links += [x for x in made if x["id"] not in [y["id"] for y in links]]
            head = "the dispute on %s: no link is kept for later rounds: " % (g.get("item") or sid)
            said += [head + x for x in why]
    secret = claims_secret(st, info)
    doc = {
        "id": "%s%s-%s"
        % (BANK_LINKS_DOC, claims_round(secret, sid)[:16], re.sub(r"[^0-9TZ]", "", created)),
        "created": created,
        "engine": SKILL_VERSION,
        BANK_OUT_LINKS: links,
    }
    back, blocked = _links_taken_back(st, sid, links, doc["id"], date)
    doc[BANK_OUT_LINKS] = links + back
    said += [LINK_UNDONE] if blocked else []
    left = links_leave(st, doc)
    if left:
        st["claims_secret"] = secret
    counts = {"links": len(links), "links_undone": len(back)}
    return ([left] if left else []), {k: n for k, n in counts.items() if n}, said
