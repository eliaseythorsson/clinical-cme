# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A claim that limits another is given with it, and first (issue #942, ADR 0044)."""

from .bank_place import bank_part
from .claims_format import (
    bank_text_known,
    claim_link_counts,
    claim_link_known,
    claim_link_limited,
    claim_same_as,
    claim_subtopic,
    read_links_file,
)

# ---------------------------------------------------------------- linked claims
#
# What a link is, and when it counts: claims_format.py, "links". Here is what follows from one where claims
# are offered to an author (claims.py) or found by a search (claims_search.py): what limits a claim is given
# with it and stands before the others, within the number and the length that the list had before. An author's
# list, which is long, has **a claim with everything that limits it, or not at all**; a search, which gives
# few, never leaves out what it found, and says how much more limits it. A link on an action that rested on no
# claim gives its limiting claim wherever that action is met: to an item on its sub-topic, to a search for
# its subject there.
#
# Two claims of a link mostly lie in one sub-topic, and not always: what is read of the bank for a plan
# therefore takes in the files that its links point to (links_elsewhere). On a page those are parts, which
# have to be asked for before the links are read, so the page's index says which stand beside which
# (links_beside), by the parts' own names, which tell a learner nothing.


def links_of(text):
    """The links that a bank's file (BANK_LINKS) holds, cut to what this version knows; one out of form
    left out."""
    return read_links_file(bank_text_known(text or "", claim_link_known))[0]


def link_met(link):
    """The sub-topics in which a round may meet what `link` limits: where the action was asked for, and
    where the claim that it limits lies."""
    pair = claim_same_as(link.get("limits"))
    return {link["on"]} | ({claim_subtopic(pair[1])} if pair else set())


def links_about(links, sids):
    """Those of `links` that a round on the sub-topics `sids` may meet, but for one taken back."""
    return [x for x in links if not x.get("undone") and link_met(x) & set(sids)]


def links_elsewhere(links, sids):
    """The sub-topics beside `sids` whose files hold a claim of a link that `sids` may meet."""
    lie = set()
    for x in links_about(links, sids):
        lie |= {claim_subtopic(x["point"])} | link_met(x)
    return sorted(lie - set(sids))


def links_beside(text):
    """{part of a page bank: the parts that hold the claims of the links met in it}, for its index."""
    out = {}
    for x in links_of(text):
        if x.get("undone"):
            continue
        parts = {bank_part(sid) for sid in link_met(x) | {claim_subtopic(x["point"])}}
        for sid in link_met(x):
            out.setdefault(bank_part(sid), set()).update(parts - {bank_part(sid)})
    return {part: sorted(others) for part, others in sorted(out.items()) if others}


def links_in_force(links, claims):
    """Those of `links` that count now, by `claims`, {id: the claim as the bank has it}."""
    return [
        x
        for x in links
        if claim_link_counts(x, claims.get(x["claim"]), claims.get(claim_link_limited(x)))
    ]


def links_newest(links):
    """`links` in the order in which what they say is given: the newest first, then by name."""
    return sorted(sorted(links, key=lambda x: x["id"]), key=lambda x: x["date"], reverse=True)


def limits_all(cid, linked):
    """The ids of all that limits claim `cid`, and of what limits that in turn, each once. `linked`:
    {id: the ids of what limits it}."""
    out, todo = [], list(linked.get(cid, ()))
    for x in todo:  # grows as it is read
        if x != cid and x not in out:
            out.append(x)
            todo += linked.get(x, ())
    return out


def limits_first(ranked, linked, most, cap, first=()):
    """The ids that are given of `ranked`, the best first, at most `most` together: what limits before the
    others. **A claim that was found is never left out for its links**: what limits takes at most `cap` of
    the places while claims wait for them, one for each claim before a second for any, and then whatever is left.
    `first`: what limits the thing asked for itself. What is not given is said (`limited_by_more`)."""
    first, ahead, rest = list(dict.fromkeys(first)), [], []

    def put(cid, limits):
        if cid in ahead or cid in rest and not limits:
            return
        if cid in rest:  # found as well: it moves to the front, and takes no other place
            rest.remove(cid)
        elif len(ahead) + len(rest) >= most:
            return
        (ahead if limits else rest).append(cid)

    def links(cid, room):
        for x in limits_all(cid, linked)[:room]:
            if len(ahead) < cap or x in rest:
                put(x, True)

    for x in first[:cap]:
        put(x, True)
    for cid in ranked:
        if len(ahead) + len(rest) >= most:
            break
        put(cid, False)
        links(cid, 1)
    cap = most
    for x in first:
        put(x, True)
    for cid in list(rest):
        links(cid, None)
    return ahead + rest


def linked_note(links, given):
    """What is printed of a claim that limits, by its `links` in force: which of the claims `given` it
    limits, the action it was asked against, and how and when that was found."""
    links = links_newest(links)
    limits = [x for x in dict.fromkeys(map(claim_link_limited, links)) if x in given]
    action = sorted({"stop " * ("stop" in x) + s for x in links for s in x.get("subjects") or []})
    out = dict({"limits": limits} if limits else {}, **({"action": action} if action else {}))
    return dict(out, by=links[0]["by"], date=links[0]["date"])
