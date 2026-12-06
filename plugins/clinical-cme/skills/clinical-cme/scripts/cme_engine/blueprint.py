# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The blueprint: its topics, domains and weights."""

import contextlib
import json
import math
import re

from .constants import FOCUSED_ASPECTS, GENERIC_WORDS, SELF_RATING_FACTOR
from .utilities import die, domain_of, read_text

# ---------------------------------------------------------------- blueprint


def topic_domain(st, tid, bpt=None):
    """The area topic `tid` belongs to: its record's, else the blueprint's, else its id prefix."""
    t = (st.get("topics") or {}).get(tid) or {}
    if t.get("domain"):
        return t["domain"]
    return ((bpt if bpt is not None else bp_topics(st)).get(tid) or {}).get("domain") or domain_of(
        tid
    )


def migrate_domains(st):
    """One area, one code (issue #80). Areas the blueprint lists twice under one name (the
    default blueprint had "Emergencies / Toxicology" as TOX and as EMRG) become the first of
    them: its topics join it with their ids, the higher weight stands, and every place the
    ledger names the other code (ratings and emphasis, the block and the blocks, the sessions'
    blocks and items) names the first. A self-rating or emphasis given for both keeps the one
    asking for more practice (the lower rating, the higher emphasis). Then every topic record
    takes its area from the blueprint. Changes `st` in place; a no-op afterwards."""
    bp = st.get("blueprint")
    if not isinstance(bp, dict):
        return st
    first, into = {}, {}
    for d, info in bp.items():
        name = str((info if isinstance(info, dict) else {}).get("name") or d).strip().lower()
        if name in first:
            into[d] = first[name]
        else:
            first[name] = d
    for d, keep in into.items():
        info, tgt = bp.pop(d), bp[keep]
        tgt.setdefault("topics", {})
        for tid, label in (info.get("topics") or {}).items():
            tgt["topics"].setdefault(tid, label)
        for tid, group in (info.get("subtopics") or {}).items():
            tgt.setdefault("subtopics", {}).setdefault(tid, group)
        with contextlib.suppress(TypeError, ValueError):
            tgt["weight"] = max(float(tgt.get("weight", 0.6)), float(info.get("weight", 0.6)))
    prof = st.get("profile") if isinstance(st.get("profile"), dict) else {}

    def num(v):
        v = v.get("rating") if isinstance(v, dict) else v
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    for key, pick in (("domain_self_ratings", min), ("domain_emphasis", max)):
        vals = prof.get(key)
        if not isinstance(vals, dict):
            continue
        for d, keep in into.items():
            if d not in vals:
                continue
            v = vals.pop(d)
            if keep not in vals or num(vals[keep]) is None:
                vals[keep] = v
            elif num(v) is not None and pick(num(v), num(vals[keep])) == num(v) != num(vals[keep]):
                vals[keep] = v
    if into:
        blocks = [st.get("block")] + list(st.get("blocks") or [])
        for s in (st.get("sessions") or []) + (st.get("previous") or []):
            blocks.append(s.get("block") if isinstance(s, dict) else None)
            for it in (s.get("items") or []) if isinstance(s, dict) else []:
                if isinstance(it, dict) and it.get("domain") in into:
                    it["domain"] = into[it["domain"]]
        for b in blocks:
            if isinstance(b, dict):
                if b.get("theme") in into:
                    b["theme"] = into[b["theme"]]
                if isinstance(b.get("declined"), list):
                    b["declined"] = list(dict.fromkeys(into.get(x, x) for x in b["declined"]))
    bpt = bp_topics(st)
    for tid, t in (st.get("topics") or {}).items():
        d = (bpt.get(tid) or {}).get("domain")
        if isinstance(t, dict) and d and t.get("domain") != d:
            t["domain"] = d
    return st


def weight_from_text(text):
    t = (text or "").strip().lower()
    if t in ("very high", "highest"):
        return 1.3
    if t in ("high", "h"):
        return 1.0
    if t in ("medium", "med", "m"):
        return 0.6
    if t in ("low", "l"):
        return 0.35
    if t in ("very low", "lowest", "minimal"):
        return 0.2
    try:
        return float(t)
    except ValueError:
        return 0.6


BP_ID_RE = r"[A-Z]{2,8}[-.][A-Za-z0-9_\-]+"
ASPECTS_RE = re.compile(r"\s*[(\[]\s*aspects?\s*:\s*([^)\]]*)[)\]]\s*$", re.I)


def parse_aspects(text):
    """The importance of each aspect of a sub-topic, from "management high, testing 0.6":
    {aspect: weight} for the aspects named (FOCUSED_ASPECTS), the weights as in the blueprint's
    areas. Unknown aspects are left out."""
    out = {}
    for part in re.split(r"[,;]", text or ""):
        words = part.strip().split(None, 1)
        if words and words[0].lower() in FOCUSED_ASPECTS:
            out[words[0].lower()] = weight_from_text(words[1] if len(words) > 1 else "medium")
    return out


def blueprint_from_md(text):
    """Parse the markdown blueprint format into {DOMAIN: {name, weight, topics[, subtopics]}}.
    Two levels (issue #81): a bullet indented under a topic that starts with an id is a
    sub-topic of it ("  - CARD-03a  Stroke prevention decision (aspects: management high)"); a
    bullet indented under a sub-topic without an id is one of its decision points. A blueprint
    without indented bullets is the one-level blueprint, as before."""
    bp, cur, topic, sub, sub_indent = {}, None, None, None, None
    for raw in text.splitlines():
        line = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        m = re.match(r"^##\s+(?:[A-Z]\.\s*)?(.+?)\s*\(weight:\s*([^)]+)\)\s*$", line)
        if m:
            cur, topic, sub = (
                {
                    "name": m.group(1).strip(),
                    "weight": weight_from_text(m.group(2)),
                    "code": None,
                    "indent": None,
                },
                None,
                None,
            )
            continue
        if cur is None or not line.startswith(("-", "*", "+")):
            continue
        m = re.match(r"^[-*+]\s+(%s)\s+(.+?)\s*$" % BP_ID_RE, line)
        if m and cur["indent"] is None:
            cur["indent"] = indent  # the area's topics are as indented as its first one
        base = cur["indent"] if cur["indent"] is not None else 0
        if m and indent <= base:
            tid, label = m.group(1), m.group(2)
            # One heading, one area (issue #80): its code is that of its first topic's id; a later
            # topic with another prefix (EMRG-01 under TOX) joins it with its own id.
            d = cur["code"] = cur["code"] or domain_of(tid)
            if d not in bp:
                bp[d] = {"name": cur["name"], "weight": cur["weight"], "topics": {}}
            bp[d]["topics"][tid] = label
            topic, sub = (d, tid), None
            continue
        if indent <= base or topic is None:
            continue
        # a bullet deeper than the sub-topic above is one of its decision points, even when its
        # first word looks like an id ("LDL-cholesterol target …")
        if m and not (sub is not None and sub_indent is not None and indent > sub_indent):
            sub_indent = indent  # a sub-topic of the topic above
            label, aspects = m.group(2), {}
            a = ASPECTS_RE.search(label)
            if a:
                label, aspects = label[: a.start()].rstrip(), parse_aspects(a.group(1))
            sub = {"label": label}
            if aspects:
                sub["aspects"] = aspects
            bp[topic[0]].setdefault("subtopics", {}).setdefault(topic[1], {})[m.group(1)] = sub
        elif sub is not None:  # a decision point of the sub-topic above
            point = re.sub(r"^[-*+]\s+", "", line).strip()
            if point:
                sub.setdefault("points", []).append(point)
    return blueprint_shape(bp)


def blueprint_shape(bp):
    """The blueprint in the shape the ledger keeps (issue #81): per area `topics` ({id: label})
    and, for a two-level blueprint, `subtopics` ({topic id: {sub-topic id: {"label", "points",
    "aspects"}}}). A JSON blueprint may give a topic as {"label", "subtopics": {...}} and a
    sub-topic as its label alone: both are brought to that shape. Dies on a sub-topic id used
    twice, or used as a topic id. A one-level blueprint comes back as it was."""
    if not isinstance(bp, dict):
        die("a blueprint is {area code: {name, weight, topics}}")
    seen, topic_ids = {}, set()
    for info in bp.values():
        if isinstance(info, dict):
            topic_ids |= set(info.get("topics") or {})
    for d, info in bp.items():
        if not isinstance(info, dict):
            continue
        topics = info.get("topics") or {}
        subs = info.get("subtopics") if isinstance(info.get("subtopics"), dict) else {}
        for tid, v in list(topics.items()):
            if isinstance(v, dict):
                topics[tid] = v.get("label") or tid
                if isinstance(v.get("subtopics"), dict) and v["subtopics"]:
                    subs.setdefault(tid, {}).update(v["subtopics"])
        clean = {}
        for tid, group in subs.items():
            if tid not in topics:
                die(
                    "blueprint area %s: sub-topics are listed under %s, which is not one of its topics"
                    % (d, tid)
                )
            out = {}
            for sid, v in (group or {}).items():
                v = {"label": v} if isinstance(v, str) else dict(v or {})
                if sid in seen or sid in topic_ids:
                    die(
                        "blueprint: the id %s is used twice (a sub-topic id must be unique and not a topic id)"
                        % sid
                    )
                seen[sid] = tid
                entry = {"label": str(v.get("label") or sid)}
                points = [str(x).strip() for x in v.get("points") or [] if str(x).strip()]
                if points:
                    entry["points"] = points
                aspects = {
                    a: float(w) for a, w in (v.get("aspects") or {}).items() if a in FOCUSED_ASPECTS
                }
                if aspects:
                    entry["aspects"] = aspects
                out[sid] = entry
            if out:
                clean[tid] = out
        if clean:
            info["subtopics"] = clean
        else:
            info.pop("subtopics", None)
    return bp


def bp_topics(state):
    out = {}
    for d, info in state["blueprint"].items():
        for tid, label in (info.get("topics") or {}).items():
            out[tid] = {"domain": d, "label": label}
    return out


RETIRED_RE = re.compile(r"\(\s*retired\b", re.I)


def is_retired(label):
    """A topic the blueprint keeps only so that old ledgers still resolve its id: its label is
    marked "(retired)" or "(retired: …)". It is never planned (new, due or gap); its record and
    its history stay where they are until a mapping folds it into another (§9)."""
    return bool(RETIRED_RE.search(label or ""))


def bp_live_topics(state):
    """The blueprint's topics that can be planned: bp_topics without the retired ones."""
    return {tid: i for tid, i in bp_topics(state).items() if not is_retired(i.get("label"))}


def bp_subtopics(state):
    """Every sub-topic of the blueprint: {sub-topic id: {"topic", "domain", "label", "points",
    "aspects"}}, in blueprint order. Empty for a one-level blueprint."""
    out = {}
    for d, info in state["blueprint"].items():
        for tid, group in ((info or {}).get("subtopics") or {}).items():
            for sid, v in (group or {}).items():
                out[sid] = dict(v, topic=tid, domain=d)
    return out


def subtopics_of(state, tid):
    """The sub-topic ids of topic `tid`, in blueprint order ([] for a topic without any)."""
    for info in state["blueprint"].values():
        group = ((info or {}).get("subtopics") or {}).get(tid)
        if group:
            return list(group)
    return []


def new_topic_weights(state, eff=None):
    """The pull of each plannable topic (retired ones left out) when new material is drawn: its
    area's effective weight (domain_weights). In a two-level blueprint an area's weight is its
    share of what is tested (issue #82), so it is divided among the area's diseases: the area's
    share of new picks then holds whatever its disease count. A one-level blueprint keeps the
    weight per topic, as before."""
    eff = domain_weights(state) if eff is None else eff
    live = bp_live_topics(state)
    per_area = bool(bp_subtopics(state))
    n = {}
    for i in live.values():
        n[i["domain"]] = n.get(i["domain"], 0) + 1
    return {
        tid: eff.get(i["domain"], 1.0) / (n[i["domain"]] if per_area else 1)
        for tid, i in live.items()
    }


def bp_weights(state):
    return {d: float(info.get("weight", 0.6)) for d, info in state["blueprint"].items()}


def significant_tokens(label):
    label = re.sub(r"\(see[^)]*\)", " ", label or "", flags=re.I)
    out = set()
    for w in re.findall(r"[a-z]+", label.lower()):
        if len(w) < 5 or w in GENERIC_WORDS:
            continue
        out.add(w[:-1] if w.endswith("s") else w)
    return out


def blueprint_refs(topics):
    refs = {}
    for tid, info in topics.items():
        t_ids, doms = set(), set()
        for m in re.finditer(r"\(see(?: also)?\s+([^)]*)\)", info.get("label") or "", flags=re.I):
            for tok in re.split(r"[\s,/;]+", m.group(1)):
                tok = tok.strip().rstrip(".")
                if re.match(r"^[A-Z]{2,8}[.\-][A-Za-z0-9_\-]+$", tok):
                    t_ids.add(tok)
                elif re.match(r"^[A-Z]{2,8}$", tok):
                    doms.add(tok)
        refs[tid] = (t_ids, doms)
    return refs


def domain_weights(state):
    ratings = state["profile"]["domain_self_ratings"]
    emphasis = state["profile"]["domain_emphasis"]
    weights = bp_weights(state)
    # in the order of the sources, not a set's: the order of `eff` reaches weighted picks, and a
    # set of strings would make it depend on Python's hash seed (issue #182)
    domains = dict.fromkeys(
        [*weights, *ratings, *emphasis, *(t.get("domain") for t in state["topics"].values())]
    )
    shown = {}  # domain -> [sum, n] of the current mastery of its tested topics
    for t in state["topics"].values():
        if isinstance(t.get("mastery"), (int, float)):
            x = shown.setdefault(t.get("domain"), [0.0, 0])
            x[0] += float(t["mastery"])
            x[1] += 1
    eff = {}
    for d in domains:
        if not d:
            continue
        w = weights.get(d, min(weights.values()) if weights else 1.0)
        r = ratings.get(d)
        r = r.get("rating") if isinstance(r, dict) else r
        try:
            r = int(round(float(r))) if r is not None else None
        except (TypeError, ValueError):
            r = None
        # Corrected for overconfidence: a rating lowers a domain's share only as far as the
        # answers given in that domain bear it out. A 5/5 over a mean mastery of 3 counts as 3.
        # A low rating always counts: asking for more practice costs nothing.
        if r is not None and d in shown:
            r = min(r, max(1, int(math.floor(shown[d][0] / shown[d][1] + 1e-9))))
        w *= SELF_RATING_FACTOR.get(r, 1.0)
        with contextlib.suppress(TypeError, ValueError):
            w *= float(emphasis.get(d, 1.0))
        eff[d] = max(w, 0.0)
    return eff


def read_blueprint(path):
    try:
        text = read_text(path)
    except OSError:
        die("blueprint not found: %s" % path)
    if path.endswith(".json"):
        try:
            return blueprint_shape(json.loads(text))
        except json.JSONDecodeError as e:
            die("invalid JSON in %s: %s" % (path, e))
    return blueprint_from_md(text)
