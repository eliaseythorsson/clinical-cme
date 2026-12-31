# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Themed blocks (ADR 0003)."""

from .blueprint import domain_weights, is_retired, topic_domain
from .constants import (
    CAP_BLOCKS,
    HINT_MIN_ROUNDS,
    IDLE_GAP_MINUTES,
    LEGACY_MINUTES_CAP,
    MINUTES_PER,
    PACE_FULL_ROUNDS,
    PACE_LIMITS,
    READING_WPM,
    THEME_MASTERY_FACTOR,
    THEME_REST_BLOCKS,
    TIMED_MIN_MINUTES,
)
from .spacing import spacing_defaults, spacing_policy
from .usage import other_in_turn, round_mixes
from .utilities import canon_domain, die, iso, parse_stamp

# ---------------------------------------------------------------- themed blocks (ADR 0003)


def domain_name(st, d):
    return (st["blueprint"].get(d) or {}).get("name") or d


def block_line(st, block):
    """The one line the learner sees about the block: the theme and the position, nothing else."""
    return "Block: %s, round %d of %d" % (
        domain_name(st, block["theme"]),
        block["round"],
        block["length"],
    )


def block_open(st):
    """The ledger's block, if it has one with rounds still to come and a theme the blueprint knows."""
    b = st.get("block")
    if not isinstance(b, dict) or b.get("theme") not in st["blueprint"]:
        return None
    length = int(b.get("length") or spacing_policy(st).block_length)
    return b if int(b.get("round") or 0) < length else None


def live_size(st, d):
    """How many topics area `d` has that can be planned (the retired ones left out)."""
    topics = (st["blueprint"].get(d) or {}).get("topics") or {}
    return sum(1 for label in topics.values() if not is_retired(label))


def block_length(st, theme):
    """The rounds in a block on `theme`: the policy's block_length, or for an area with fewer than
    short_block_topics blueprint topics a short block of short_block_rounds per topic (spacing.py)."""
    policy = spacing_policy(st)
    n = live_size(st, theme)
    if 0 < n < policy.short_block_topics:
        return policy.short_block_rounds * n
    return policy.block_length


def mastery_factor(mean):
    """How much an area's measured weakness raises its pull as the next theme (issue #80): the
    mean current mastery of its tested topics read off THEME_MASTERY_FACTOR; None (nothing
    tested) counts 1.0."""
    if mean is None:
        return 1.0
    pts = THEME_MASTERY_FACTOR
    if mean <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if mean <= x1:
            return y0 + (y1 - y0) * (mean - x0) / (x1 - x0)
    return pts[-1][1]


def propose_theme(st, exclude=()):
    """The domain proposed as the next theme, with a one-line reason: the weakest domain, or the
    one longest without a block. Returns {"theme", "reason", "ranking"} or None (no blueprint).

    Each domain with at least one blueprint topic is scored as its weight for new material
    (blueprint weight, self-rating corrected for overconfidence, emphasis: see domain_weights),
    times its measured weakness (mastery_factor of the mean mastery of its tested topics), raised
    by 10% per open gap (to 50%), times how long it has gone without a block: a quarter right
    after its own block, back to full after four other blocks; a domain never yet a theme counts
    in full. No chance involved; ties go to blueprint order. The theme of the block just finished
    is not proposed again straight away. A small domain gets a short block (block_length)."""
    bp = st["blueprint"]
    eff = domain_weights(st)
    sizes = {d: live_size(st, d) for d in bp}
    pool = [d for d in bp if eff.get(d, 0) > 0 and sizes[d]] or [d for d in bp if sizes[d]]
    last = (st.get("block") or {}).get("theme") if isinstance(st.get("block"), dict) else None
    skip = set(exclude) | ({last} if last else set())
    if last and not int(st["block"].get("round") or 0) and st.get("blocks"):
        skip.add(
            st["blocks"][-1].get("theme")
        )  # a block chosen but not begun: the one before it was the last
    pool = [d for d in pool if d not in skip] or [d for d in pool if d not in set(exclude)] or pool
    if not pool:
        return None
    themes = [b.get("theme") for b in st["blocks"]] + ([last] if last else [])
    tested, open_gaps = {}, {}
    for t in st["topics"].values():
        if isinstance(t.get("mastery"), (int, float)):
            tested.setdefault(t.get("domain"), []).append(float(t["mastery"]))
    for g in st["gaps"]:
        d = topic_domain(st, g.get("topic") or "")
        open_gaps[d] = open_gaps.get(d, 0) + 1

    def since(d):  # blocks begun since d's own; None if d was never a theme
        return themes[::-1].index(d) + 1 if d in themes else None

    def score(d):
        rest = min(since(d) or THEME_REST_BLOCKS, THEME_REST_BLOCKS) / float(THEME_REST_BLOCKS)
        mean = sum(tested[d]) / len(tested[d]) if tested.get(d) else None
        return eff.get(d, 0) * mastery_factor(mean) * (1 + 0.1 * min(open_gaps.get(d, 0), 5)) * rest

    order = list(bp)
    ranking = sorted(pool, key=lambda d: (-round(score(d), 6), order.index(d)))
    best = ranking[0]
    why = []
    if tested.get(best):
        m = tested[best]
        why.append(
            "mean %.1f of 5 over %d topic%s tested"
            % (sum(m) / len(m), len(m), "" if len(m) == 1 else "s")
        )
    else:
        why.append("nothing tested yet")
    if open_gaps.get(best):
        why.append("%d open gap%s" % (open_gaps[best], "" if open_gaps[best] == 1 else "s"))
    n = since(best)
    why.append(
        "not yet a theme"
        if n is None
        else "last a theme %d block%s ago" % (n, "" if n == 1 else "s")
    )
    return {
        "theme": best,
        "reason": "%s: %s" % (domain_name(st, best), ", ".join(why)),
        "ranking": ranking,
    }


def next_block(st):
    """(block, starts): the block the next round belongs to, with `round` the rounds already
    recorded in it, and whether that round starts it. A ledger with no block (written before
    blocks, or new) or with a finished one gets a new block on the proposed theme; it is only
    written to the ledger when its first round is recorded (advance_block), so planning reads
    only. (None, False) for a ledger with no blueprint."""
    b = block_open(st)
    if b:
        return dict(
            b,
            round=int(b.get("round") or 0),
            length=int(b.get("length") or spacing_policy(st).block_length),
        ), False
    p = propose_theme(st)
    if not p:
        return None, False
    return {
        "theme": p["theme"],
        "round": 0,
        "length": block_length(st, p["theme"]),
        "started": None,
        "chosen": "auto",
        "reason": p["reason"],
    }, True


def start_block(st, theme, chosen="auto", reason=None, length=None):
    """Make `theme` the ledger's block, at round 0, filing the block it replaces under `blocks`
    if any round was recorded in it. `chosen` says who picked the theme: "auto" or "learner".
    `length` defaults to the theme's block_length."""
    if theme not in st["blueprint"]:
        die("unknown domain %r: the theme must be one of %s" % (theme, ", ".join(st["blueprint"])))
    old = st.get("block")
    if isinstance(old, dict) and old.get("theme") and int(old.get("round") or 0) > 0:
        st["blocks"].append(
            {k: old.get(k) for k in ("theme", "started", "last", "round", "length", "chosen")}
        )
        st["blocks"] = st["blocks"][-CAP_BLOCKS:]
    length = block_length(st, theme) if length is None else length
    st["block"] = {
        "theme": theme,
        "round": 0,
        "length": int(length),
        "started": None,
        "last": None,
        "chosen": chosen,
        "reason": reason,
    }
    return st["block"]


def advance_block(st, rdate):
    """Count a round recorded on `rdate` in the block, starting the next block first when the
    ledger has none open. Call it before the round is applied: the proposed theme then is the one
    the round was planned on. Returns what the session entry keeps: theme, round, length."""
    b, starts = next_block(st)
    if b is None:
        return None
    b = (
        start_block(st, b["theme"], b.get("chosen") or "auto", b.get("reason"), b["length"])
        if starts
        else st["block"]
    )
    b["round"] = int(b.get("round") or 0) + 1
    b["length"] = int(b.get("length") or spacing_policy(st).block_length)
    b["started"] = b.get("started") or iso(rdate)
    b["last"] = iso(rdate)
    return {"theme": b["theme"], "round": b["round"], "length": b["length"]}


def block_status(st):
    """The block as the learner may see it before the next round: theme, position and the line."""
    b, starts = next_block(st)
    if b is None:
        return None
    out = {
        "theme": b["theme"],
        "name": domain_name(st, b["theme"]),
        "round": b["round"] + 1,
        "length": b["length"],
        "starts": starts or b["round"] == 0,
    }  # round 0: chosen, not yet begun
    out["line"] = block_line(st, out)
    return out


# ---- changing the theme (issue #17)


def block_end(st):
    """After the last round of a block: the proposal for the next one, with the one line to tell
    the learner (theme, reason, how to change it). None while the block has rounds to come."""
    b = st.get("block")
    if not isinstance(b, dict) or not b.get("theme") or block_open(st):
        return None
    p = propose_theme(st)
    if not p:
        return None
    return {
        "finished": domain_name(st, b["theme"]),
        "theme": p["theme"],
        "name": domain_name(st, p["theme"]),
        "reason": p["reason"],
        "line": 'Block finished: %s. Next block: %s. To change it, say "pick another" or name an area.'
        % (domain_name(st, b["theme"]), p["reason"]),
    }


def find_domain(st, text):
    """The blueprint domain the learner named: its id, its name, or a part of either that fits
    one domain only."""
    bp = st["blueprint"]
    want = (text or "").strip().lower()
    names = {d: str((info or {}).get("name") or d).lower() for d, info in bp.items()}
    alias = canon_domain(st, want.upper())  # a merged area's old code (EMRG) names its area
    hits = [d for d in bp if want and (d.lower() == want or names[d] == want or d == alias)] or [
        d for d in bp if want and (want in names[d] or d.lower().startswith(want))
    ]
    if len(hits) != 1:
        die(
            "%s domain for %r: the theme must be one of %s"
            % (
                "more than one" if hits else "no",
                text,
                "; ".join("%s (%s)" % (d, domain_name(st, d)) for d in (hits or bp)),
            )
        )
    return hits[0]


def change_theme(st, theme=None, another=False):
    """The learner changes the theme, at the end of a block or in the middle of one: `theme` is
    the domain they named, `another` asks for the next proposal instead. The block the next
    round would have belonged to is replaced by a new one at round 0 (start_block files it if
    any round was recorded in it). Themes turned down with "pick another" are remembered until
    the new block's first round, so asking again moves on down the ranking.
    Returns {"changed", "was", "reason"}. Any area with topics can be named; a small one gets a
    short block (block_length)."""
    cur, _ = next_block(st)
    if cur is None:
        die("the ledger has no blueprint: there is no theme to change")
    old = st.get("block") if isinstance(st.get("block"), dict) else {}
    is_open = block_open(st) is not None
    pending = is_open and int(old.get("round") or 0) == 0
    was = {
        "theme": cur["theme"],
        "name": domain_name(st, cur["theme"]),
        "round": int(cur.get("round") or 0),
        "length": cur["length"],
        "begun": is_open and not pending,
    }
    declined = [d for d in (old.get("declined") or []) if d != cur["theme"]] if pending else []
    if another:
        declined.append(cur["theme"])
        p = propose_theme(st, exclude=declined)
        if p["theme"] in declined:  # every domain turned down: start again from the top
            declined = [cur["theme"]]
            p = propose_theme(st, exclude=declined)
        theme, reason = p["theme"], p["reason"]
    else:
        theme = find_domain(st, theme)
        if not live_size(st, theme):
            die(
                "%s has no topics in the blueprint, so it cannot be a theme"
                % domain_name(st, theme)
            )
        if theme == cur["theme"] and is_open:
            return {"changed": False, "was": was, "reason": old.get("reason")}
        reason = "%s: your choice" % domain_name(st, theme)
    b = start_block(st, theme, "learner", reason)
    if declined:
        b["declined"] = declined
    return {"changed": theme != cur["theme"] or not is_open, "was": was, "reason": reason}


def block_mix(shorts, n, backlog=False, policy=None, before=None):
    """How many of a round's `shorts` short questions go to the theme, to due repeats and to the
    wildcard in round `n` of a block. The shares (60/25/15) are met over the block, not in each
    round: with three short questions a round would otherwise never have a wildcard. Round n gets
    what the first n rounds are owed (largest remainder) less what the first n-1 were given.
    With a large `backlog` (backlog_shares, issue #79) the theme hands the repeats what the
    difference of the two shares owes the first n rounds (rounded up, so the first round of a
    backlog gains at once) less what the first n-1 were owed; the wildcard is untouched, so its
    share over the block holds however often the backlog comes and goes. The shares are the
    ledger's spacing `policy` (spacing.py; None: the base, spacing_defaults). `before`: the short
    questions the block's earlier rounds asked, when they did not all ask `shorts`
    (block_questions; None: they did)."""
    policy = policy or spacing_defaults()
    before = shorts * (max(1, n) - 1) if before is None else before
    block_shares, backlog_shares = policy.block_shares, policy.backlog_shares

    def owed(asked):
        quota = [asked * pct for _, pct in block_shares]
        got = [q // 100 for q in quota]
        for i in sorted(range(len(got)), key=lambda i: (-(quota[i] % 100), i))[: asked - sum(got)]:
            got[i] += 1
        return got

    mix = [max(0, a - b) for a, b in zip(owed(before + shorts), owed(before))]
    while sum(mix) > shorts:
        mix[mix.index(max(mix))] -= 1
    mix[0] += shorts - sum(mix)
    mix = {name: mix[i] for i, (name, _) in enumerate(block_shares)}
    if backlog:
        extra = dict(backlog_shares)["repeat"] - dict(block_shares)["repeat"]

        def ceil_owed(asked):
            return -(-asked * extra // 100)

        # (a backlog share smaller than the block's, possible only in a ledger's own policy, moves
        # slots back from the repeats, never below none)
        shift = max(
            -mix["repeat"],
            min(mix["theme"], ceil_owed(before + shorts) - ceil_owed(before)),
        )
        mix["theme"] -= shift
        mix["repeat"] += shift
    return mix


def block_questions(st, block):
    """The short questions the recorded rounds of the block `block` asked, when two rounds with
    different numbers of them take turns (issue #759): met by the round's number alone, a share
    whose turn falls on the rounds without questions would never be given. None otherwise."""
    first, other = round_mixes(st)
    if not other or all(first[k] == other[k] for k in ("mcqs", "focused")):
        return None
    want, asked = int(block.get("round") or 0) - 1, 0
    for s in reversed(st["previous"] + st["sessions"]):
        b = s.get("block") or {}
        if want < 1 or b.get("theme") != block["theme"] or int(b.get("round") or 0) != want:
            break
        asked += int(s.get("mcqs") or 0) + int(s.get("focused") or 0)
        want -= 1
    return asked


def next_case_format(st):
    """The format the next round's case takes: the setting, alternating when asked to, and one
    step when the session is too short for an unfolding case."""
    cfg = st["config"]
    fmt = cfg["case_format"]
    if fmt == "alternate":
        last_fmt = next(
            (s["format"] for s in reversed(st["previous"] + st["sessions"]) if s.get("format")),
            None,
        )
        fmt = "discriminate" if last_fmt == "unfolding" else "unfolding"
    if int(cfg["session_minutes"]) <= 12 and fmt == "unfolding":
        fmt = "discriminate"
    return fmt


def round_minutes(mcqs, focused, case, fmt="unfolding"):
    """The estimate for a round of this mix, feedback included (MINUTES_PER)."""
    return (
        MINUTES_PER["mcq"] * int(mcqs or 0)
        + MINUTES_PER["focused"] * int(focused or 0)
        + (MINUTES_PER.get(fmt, MINUTES_PER["unfolding"]) if case else 0)
    )


def median(values):
    v = sorted(values)
    return (
        None
        if not v
        else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2.0)
    )


FEEDBACK_MESSAGES = ("questions_feedback", "feedback")  # each with a wait of its own (#706)
FEEDBACK_SENT = tuple("sent:" + m for m in FEEDBACK_MESSAGES)
COMPLETE = "complete:"  # and its message: no stamp, but the stamp's `complete_at` (#681, #928)
TIMING_PARTS = ("answering", "waiting", "reading", "idle_cut")
TIMING_MORE = (  # only in a round that has them; `opening`: opening_wait (clock.py)
    "delivering",
    "questions_feedback",
    "feedback",
    "opening",
    "waits",  # what `waiting` is made of (named_waits, #922)
    "waits_outside",  # the save and the close: no part of `waiting` or the minutes (outside_waits)
)


def round_timing(stamps):
    """The measured time of a round from its stamps, [{"what", "at"}, …] in any order:
    {"started_at", "ended_at", "minutes", "timing": {"answering", "waiting", "reading",
    "idle_cut"}} in minutes, or None with fewer than two usable stamps.

    A feedback message sent in pieces (`complete_at` on its stamp: the questions', #681, and the
    final one, #928): the wait ends at its first piece, and the time until it was complete is
    **delivering**, a part of its own and of `minutes`; the timing then has `delivering`, both
    messages' together. With an answer before it, the timing has `questions_feedback` too:
    {"first_words", "complete"}, the minutes from the answers' arrival to the first piece and to the
    last (the same without pieces), not cut; and the final feedback's own, `feedback`, alike (#706).
    Each also has its words and, with a `draft:` stamp, the seconds of marking, composing and
    writing (feedback_wait).

    A stamp is a message from the learner arriving (`start`, `answer:<part>`, `close`), a
    message going out (`sent:<part>`) or another step (`save`, `answer:notes`). The time
    after a message arrived, until the next one goes out, is the learner **waiting**; the time
    after one went out is the learner's: **reading** after the final feedback, **answering**
    after anything else. The short questions' feedback and the case go out in one message, so
    the time after it is answering, less the time its words take to read (READING_WPM, at most
    half). A stretch between two stamps longer than IDLE_GAP_MINUTES counts for that long; the
    rest is `idle_cut`. The round ends when the reflection arrives.

    `waits` names what `waiting` is made of (named_waits), `waits_outside` the save and the close,
    which are no part of it (outside_waits); each only in a round that had one (#922)."""
    events = []
    for i, e in enumerate(stamps or []):
        t = parse_stamp(e.get("at")) if isinstance(e, dict) else None
        if t and isinstance(e.get("what"), str):
            w = e["what"]  # at the same second: the start, then what arrived, then what went out
            events.append((t, 0 if w == "start" else 2 if w.startswith("sent:") else 1, i, w, e))
            done = parse_stamp(e.get("complete_at")) if w in FEEDBACK_SENT else None
            if done and done > t:  # its last piece: the feedback complete
                events.append((done, 2, i, COMPLETE + w.split(":", 1)[1], e))
    whats = [ev[3] for ev in events]
    # `save` stands for the final feedback only where nothing else says when that went out
    events = sorted(
        (ev[0], ev[1:3], ev[3], ev[4])
        for ev in events
        if not (ev[3] == "save" and "sent:feedback" in whats)
    )
    seen, kept, counts = set(), [], {}  # `counts`: the stamp of each message that counts
    for ev in events:  # the first of each step counts: a command run again changes nothing
        w = ev[2]
        if w in seen and (w.startswith("sent:") or w in ("start", "save", "close")):
            continue
        if w.startswith(COMPLETE) and ev[3] is not counts.get("sent:" + w[len(COMPLETE) :]):
            continue  # of a stamp that does not count
        if w in FEEDBACK_SENT:
            counts[w] = ev[3]
        seen.add(w)
        kept.append(ev)
        if w in ("close", "answer:reflection"):
            break  # the reflection arrived: the round ends here
    if len(kept) < 2:
        return None
    has_case = any(w in ("answer:case", "answer:final", "sent:stage2", "sent:case") for w in whats)
    final = "feedback" if "sent:feedback" in whats or has_case else "questions_feedback"
    cap = IDLE_GAP_MINUTES * 60.0
    secs = {"answering": 0.0, "waiting": 0.0, "reading": 0.0, "idle_cut": 0.0}
    pieces = {"sent:" + ev[2][len(COMPLETE) :] for ev in kept if ev[2].startswith(COMPLETE)}
    if pieces:
        secs["delivering"] = 0.0
    mode, words, waited = "waiting", None, {}
    for i, ((t0, _, w, e), (t1, _, _, _)) in enumerate(zip(kept, kept[1:])):
        if w in pieces:
            mode, words = "delivering", None  # the first piece is out, the rest still to come
        elif w.startswith(("sent:", COMPLETE)):
            part = w.split(":", 1)[1]
            mode = "reading" if part in (final, "close") else "answering"
            words = e.get("words") if part == "questions_feedback" and mode == "answering" else None
        elif w == "save" and "sent:feedback" not in whats and mode == "waiting":
            mode, words = (
                "reading",
                None,
            )  # no stamp for the final feedback: it was out when it was saved
        elif w == "start" or (w.startswith("answer:") and w != "answer:notes") or w == "close":
            mode, words = "waiting", None
        gap = max(0.0, (t1 - t0).total_seconds())
        counted = min(gap, cap)
        secs["idle_cut"] += gap - counted
        if mode == "answering" and isinstance(words, (int, float)) and words > 0:
            read = min(counted / 2.0, words * 60.0 / READING_WPM)
            secs["reading"] += read
            counted -= read
            words = None  # read once
        if mode == "waiting":
            waited[i] = (counted, gap - counted)
        secs[mode] += counted
    active = sum(v for k, v in secs.items() if k != "idle_cut")
    timing = {k: round(v / 60.0, 1) for k, v in secs.items()}
    for message in FEEDBACK_MESSAGES:
        wait = feedback_wait(kept, message)
        if wait:
            timing[message] = wait
    for name, waits in (
        ("waits", named_waits([ev[2] for ev in kept], waited, timing["waiting"])),
        ("waits_outside", outside_waits(stamps)),
    ):
        if waits:
            timing[name] = waits
    return {
        "started_at": kept[0][3]["at"],
        "ended_at": kept[-1][3]["at"],
        "minutes": max(1, int(round(active / 60.0))),
        "timing": timing,
    }


# ---- the waits by name (issue #922; references/round_waits.md)

WAITS = ("opening", "questions_feedback", "stage2", "feedback", "split_answer", "unnamed")
WAITS_OUTSIDE = ("save", "close")


def is_answer(what):
    """A stamp of the learner's answer to a part (not a note, not the reflection)."""
    return what.startswith("answer:") and what not in NOT_AWAITED


def named_waits(whats, waited, total):
    """What `waiting` is made of: {name: {"minutes", "cut"}}, a name of WAITS, only those the round
    had; the minutes add up to `total`, the `waiting` filed. `whats`: the round's steps in time order;
    `waited`: {i: (seconds counted, seconds cut)} of each stretch from step i to the next that the
    learner waited in. A wait runs from what arrived last to the message that ended it. Between two
    answers to the same part lies `split_answer`. What no name fits is `unnamed`: the short questions
    after Stage 1 (case first), a message without a stamp."""
    found, since, arrived = {}, [], None
    for i in sorted(waited):
        what, then = whats[i], whats[i + 1]
        if what == "start" or is_answer(what):
            arrived = what
        since.append(waited[i])
        name = "unnamed"
        if then.startswith("sent:"):
            part = then.split(":", 1)[1]
            if arrived == "start" and part in ("questions", "case"):
                name = "opening"
            elif arrived != "start" and part in FEEDBACK_MESSAGES + ("stage2",):
                name = part
        elif is_answer(then):
            name = "split_answer" if then == arrived else "unnamed"
        elif i + 1 in waited:
            continue  # a draft, a note: the same wait goes on
        found[name] = found.get(name, []) + since
        since = []
    secs = {n: sum(s for s, _ in found[n]) for n in WAITS if n in found}
    secs = {n: s for n, s in secs.items() if s > 0}
    # in tenths of a minute (6 s), as `waiting` is: each rounded down, then the tenths still missing
    # to `total` given to the largest remainders, so that no part is a tenth off and the sum holds
    tenths = {n: int(s // 6) for n, s in secs.items()}
    missing = int(round(total * 10)) - sum(tenths.values())
    for n in sorted(secs, key=lambda n: -(secs[n] % 6))[:missing]:
        tenths[n] += 1
    return {n: wait_entry(tenths[n] / 10.0, sum(c for _, c in found[n])) for n in secs}


def wait_entry(minutes, cut):
    """One wait as filed; `cut`, in seconds, what its stretches of over IDLE_GAP_MINUTES lost."""
    out = {"minutes": minutes}
    if cut > 0:
        out["cut"] = max(0.1, round(cut / 60.0, 1))
    return out


def outside_waits(stamps):
    """The waits that are no part of `waiting`, as in named_waits: `save`, from the reflection's
    arrival to the save, only where it arrived first (else the learner was reading); `close`, from
    its arrival until the closing message was out, once that is stamped. Of a reflection sent in
    several messages the last before the step counts. Stretches are cut as in round_timing."""
    when, steps, came = {}, [], []
    for e in stamps or []:
        t = parse_stamp(e.get("at")) if isinstance(e, dict) else None
        what = e.get("what") if t else None
        if not isinstance(what, str):
            continue
        steps.append(t)
        if what == "answer:reflection":
            came.append(t)
        else:
            when[what] = t
    out = {}
    for name, end, arrived in (
        ("save", when.get("save"), came),
        # `close` run by hand on a reflection never filed: it says when that arrived
        ("close", when.get("sent:close"), came or [when[k] for k in ("close",) if k in when]),
    ):
        arrived = [t for t in arrived if end and t < end]
        if not arrived:
            continue
        marks = sorted({t for t in steps if max(arrived) <= t <= end})
        gaps = [(b - a).total_seconds() for a, b in zip(marks, marks[1:])]
        counted = sum(min(g, IDLE_GAP_MINUTES * 60.0) for g in gaps)
        out[name] = wait_entry(round(counted / 60.0, 1), sum(gaps) - counted)
    return out


def waits_problems(timing, where):
    """What in a session's `waits` and `waits_outside` does not have its shape (validate): plain
    sentences, [] when it fits. Both are optional, and the older fields are not looked at."""
    out = []
    for k, names in (("waits", WAITS), ("waits_outside", WAITS_OUTSIDE)):
        waits = timing.get(k, {}) if isinstance(timing, dict) else {}
        if not isinstance(waits, dict):
            out.append("%s.%s is not an object" % (where, k))
            continue
        for name, wait in waits.items():
            at = "%s.%s.%s" % (where, k, name)
            if name not in names:
                out.append("%s is not a wait (%s)" % (at, ", ".join(names)))
            elif not isinstance(wait, dict) or "minutes" not in wait:
                out.append("%s is not an object with its minutes" % at)
            else:
                for f, v in wait.items():
                    if f not in ("minutes", "cut"):
                        out.append("%s.%s is not minutes or cut" % (at, f))
                    elif not wait_number(v):
                        out.append("%s.%s is not a number of 0 or more" % (at, f))
    return out


def wait_number(v):
    return type(v) in (int, float) and v >= 0


NOT_AWAITED = ("answer:notes", "answer:reflection")  # messages no feedback waits on


def feedback_wait(kept, message):
    """{"first_words", "complete", "whole", "words", "marking_seconds",
    "composing_seconds", "writing_seconds"} of round_timing's events for one feedback message (FEEDBACK_MESSAGES): the
    minutes from the learner's answers (the last answer since the message before it) to its first
    words and to the whole of it, to two places and not cut; its words; and, from its `draft:`
    stamp (#706), the seconds from the answers to the draft (marking), from the draft to the first
    words (composing) and to the whole (writing). None without the message's stamp and an answer
    before it. A message sent whole (`"whole": true`) has no
    "first_words" or "composing_seconds": its stamp is set once it is out, after it was typed
    again for `turn --sent`, so it says only when the message was complete (and that late by the
    typing). No "complete", "words" or "writing_seconds" for pieces that never ended (the stamp
    still `open`): nothing says when the whole was out. No seconds without a draft stamp between
    the answers and the message's stamp (an older round, a draft run by hand at another time)."""
    sent = next((ev for ev in kept if ev[2] == "sent:" + message), None)
    if sent is None:
        return None
    asked = None
    for ev in kept:
        if ev is sent:
            break
        if ev[2].startswith("sent:"):
            asked = None  # an answer before an earlier message is not what this one waited on
        elif ev[2].startswith("answer:") and ev[2] not in NOT_AWAITED:
            asked = ev[0]
    if asked is None:
        return None
    done = next((ev[0] for ev in kept if ev[2] == COMPLETE + message), None)
    pieces = done is not None or bool(sent[3].get("open"))
    out = {}
    if pieces:  # its first piece is its first words
        out["first_words"] = round((sent[0] - asked).total_seconds() / 60.0, 2)
    else:  # one message, stamped once it was out: when its first words went is not known
        done, out["whole"] = sent[0], True
    if done is not None:
        out["complete"] = round((done - asked).total_seconds() / 60.0, 2)
        words = sent[3].get("words")
        if isinstance(words, int) and not isinstance(words, bool) and words >= 0:
            out["words"] = words
    drafted = next(
        (ev[0] for ev in kept if ev[2] == "draft:" + message and asked <= ev[0] <= sent[0]), None
    )
    if drafted is not None:
        out["marking_seconds"] = int((drafted - asked).total_seconds())
        if pieces:
            out["composing_seconds"] = int((sent[0] - drafted).total_seconds())
        if done is not None:
            out["writing_seconds"] = int((done - drafted).total_seconds())
    return out


def is_timed(sess):
    """A session whose minutes were measured from stamps. Sessions of older versions are not:
    they have no `timing`, and their minutes were the time from start to end capped at 180
    (LEGACY_MINUTES_CAP), which a session left open reached."""
    m, t = sess.get("minutes"), sess.get("timing")
    if not isinstance(t, dict) or not isinstance(m, (int, float)) or isinstance(m, bool):
        return False
    return m >= TIMED_MIN_MINUTES and not (m == LEGACY_MINUTES_CAP and t.get("answering") is None)


def session_default_minutes(sess):
    """What MINUTES_PER gives for the items a past session had."""
    fmt = sess.get("format")
    return round_minutes(
        sess.get("mcqs"), sess.get("focused"), fmt in ("unfolding", "discriminate"), fmt
    )


def timed_rounds(st):
    """The last timed rounds (at most PACE_FULL_ROUNDS), oldest first."""
    rounds = [
        s for s in st["previous"] + st["sessions"] if is_timed(s) and session_default_minutes(s) > 0
    ]
    return rounds[-PACE_FULL_ROUNDS:]


def pace(st):
    """How the learner's measured rounds compare with the defaults:
    {"rounds": n, "own": f, "factor": b, "median_minutes": m}.

    Minutes are measured per round, not per item, so they are not shared out among item
    types: each timed round gives one number, its minutes over what MINUTES_PER gives for its
    own mix, and `own` is the median of those over the last timed rounds. `factor` is what
    every estimate is multiplied by: 1 (the defaults) with no timed round, moving a tenth of
    the way to `own` with each timed round, and `own` itself from PACE_FULL_ROUNDS."""
    rounds = timed_rounds(st)
    n = len(rounds)
    if not n:
        return {"rounds": 0, "own": None, "factor": 1.0, "median_minutes": None}
    own = median(
        [
            min(
                PACE_LIMITS[1],
                max(PACE_LIMITS[0], s["minutes"] / float(session_default_minutes(s))),
            )
            for s in rounds
        ]
    )
    w = min(n, PACE_FULL_ROUNDS) / float(PACE_FULL_ROUNDS)
    return {
        "rounds": n,
        "own": round(own, 3),
        "factor": round(1.0 + w * (own - 1.0), 3),
        "median_minutes": int(round(median([s["minutes"] for s in rounds]))),
    }


def paced(minutes, factor):
    """An estimate at the learner's pace, in whole minutes (the default itself at factor 1)."""
    return minutes if factor == 1.0 else int(round(minutes * factor))


def based_on(n):
    """How an estimate that uses the learner's own times says so; None for the defaults."""
    return (
        None
        if not n
        else "based on your last round"
        if n == 1
        else "based on your last %d rounds" % n
    )


def mix_estimate(st, mix=None):
    """(the next round's mix, or `mix`, the minutes a round of it is estimated to take at the
    learner's pace, the number of timed rounds that pace rests on)."""
    mix = dict(mix or plan_counts(st))
    mix["case"] = bool(mix["case"])
    p = pace(st)
    return (
        mix,
        paced(
            round_minutes(mix["mcqs"], mix["focused"], mix["case"], next_case_format(st)),
            p["factor"],
        ),
        p["rounds"],
    )


def time_hint(st):
    """Once HINT_MIN_ROUNDS rounds are timed: {"text", "median", "budget", "rounds", "drop",
    "saves"}, the sentence the close and the page show. Over budget, it names the one change
    to the mix in force (the longer of two that take turns): some MCQs, some focused questions,
    the case, or a one-step case, that brings a round nearest the budget, at the learner's own
    pace; None before that."""
    p = pace(st)
    if p["rounds"] < HINT_MIN_ROUNDS:
        return None
    budget = int(st["config"]["session_minutes"])
    med = p["median_minutes"]
    out = {"median": med, "budget": budget, "rounds": p["rounds"], "drop": None, "saves": None}
    if med <= budget:
        out["text"] = "Your rounds take a median of %d min, within your budget of %d." % (
            med,
            budget,
        )
        return out
    fmt, own = next_case_format(st), p["own"]
    mix = max((m for m in round_mixes(st) if m), key=lambda m: mix_estimate(st, m)[1])
    now = round_minutes(mix["mcqs"], mix["focused"], mix["case"], fmt) * own
    items = mix["mcqs"] + mix["focused"] + (1 if mix["case"] else 0)
    options = []  # (minutes saved, what to say), smallest change first
    for key, one, many in (
        ("mcqs", "MCQ", "MCQs"),
        ("focused", "focused question", "focused questions"),
    ):
        per = MINUTES_PER["mcq" if key == "mcqs" else "focused"] * own
        for k in range(1, mix[key] + 1):
            if items - k >= 1:
                options.append(
                    (k * per, "dropping %s" % ("one %s" % one if k == 1 else "%d %s" % (k, many)))
                )
    if mix["case"]:
        if fmt == "unfolding":
            options.append(
                (
                    (MINUTES_PER["unfolding"] - MINUTES_PER["discriminate"]) * own,
                    "a one-step case instead of an unfolding one",
                )
            )
        if items > 1:
            options.append((MINUTES_PER[fmt] * own, "dropping the case"))
    text = "Your rounds take a median of %d min against your budget of %d" % (med, budget)
    if options:
        saves, what = min(options, key=lambda o: abs(now - o[0] - budget))
        out["drop"], out["saves"] = what, int(round(saves))
        text += "; %s would save about %d min" % (what, out["saves"])
    out["text"] = text + "."
    return out


def all_sessions_for_novelty(state):
    """(cases, stems) from current and previous sessions, oldest first."""
    cases, stems = [], []
    for s in state["previous"] + state["sessions"]:
        if s.get("case"):
            c = dict(s["case"])
            c["id"] = s.get("id")
            c["date"] = s.get("date")
            cases.append(c)
        for it in s.get("items") or []:
            if it.get("type") in ("mcq", "focused") and it.get("stem"):
                x = {
                    "id": s.get("id"),
                    "date": s.get("date"),
                    "topic": it.get("topic"),
                    "kind": it["type"],
                    "stem": it["stem"],
                }
                for k in ("subtopic", "aspect"):
                    if it.get(k):
                        x[k] = it[k]
                stems.append(x)
    return cases, stems


def plan_counts(st, case=None):
    """The next round's mix: {"mcqs", "focused", "case": 1 or 0}; the mix in force, or of two that
    take turns the one whose turn it is (other_in_turn). `case`, a one-off request: True, the one
    of the two that has the case, False the one that has none, where there is one."""
    first, other = round_mixes(st)
    mix, rest = (other, first) if other_in_turn(st) else (first, other)
    if case is not None and rest and mix["case"] != case and rest["case"] == case:
        mix = rest
    return {"mcqs": mix["mcqs"], "focused": mix["focused"], "case": 1 if mix["case"] else 0}
