# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Usage: full or economy (issue #93, ADR 0015), and the settings that follow from it."""

import json
import math
import re

from .constants import (
    ART_MAX,
    CARDS_PER_ROUND_LIMITS,
    CONF_PROB,
    DEFAULT_CONFIG,
    DISPUTE_OUTCOMES,
    DRILL_RESULTS,
    EXTRAS,
    FEED_URL_RE,
    FIGURE_CAPS,
    PARAGRAPHS,
    ROUND_LIMITS,
)
from .spacing import SPACING_PRESETS, spacing_preset
from .utilities import CmeError, apply_paragraphs, die, load_json, parse_stamp

# ---------------------------------------------------------------- usage: full or economy (issue #93, ADR 0015)
#
# `config.usage` says how much of the learner's Claude usage rounds take. `full` is the engine as it
# always was. A preset (USAGE_PRESETS) decides some settings for the learner: it is resolved when the
# settings are read (effective_config), never written into the config, so the config keeps what the
# learner (or the default) set, and leaving the preset gives the settings back as they were. A setting
# the learner set themselves (`config.set_by_learner`) keeps their value whatever the preset; the round
# mix counts as one setting (MIX_KEYS: set one of them and the whole mix is theirs). What a preset
# changes beyond the settings (the author's model, how far the evidence check goes) is printed as
# `usage` by `start`, `open`, `settings` and `init`, and in the plan, for SKILL.md and the briefs.


def apply_prefs(state, prefs, warnings=None):
    """Apply what the learner set on their page (database document cme/prefs): the round mix
    and the two paragraphs, where you are and where you're aiming.

    prefs = {"round": {"mcqs": 2, "focused": 1, "case": true, "other": null or a second mix that
    takes turns with it (#759)}, "base": <config.round_set_at the page saw>,
    "updated": "<ISO time of the change>",
    "journey": {"text": "…", "updated": "<ISO time>"}, "aim": {"text": "…", "updated": "<ISO time>"}};
    every part is optional. The learner's latest explicit choice wins. The mix:
    - `base` equals the ledger's round_set_at: nothing changed the mix since the page saw it, so
      the page's mix is applied;
    - `updated` equals round_set_at: this document was applied before, nothing to do;
    - otherwise the mix was set elsewhere (in a chat, or by an earlier page document) after the
      page loaded: the document is applied only if its `updated` is later than round_set_at,
      and an older one is ignored.
    Applying sets round_set_at to `updated`, so a document is applied once. A paragraph
    (apply_paragraphs) goes by its own `updated` in the same way. An invalid page setting is
    ignored with a warning, never fatal. Returns the changes applied: the mix settings that
    changed, and "journey" / "aim": "updated" for a new paragraph."""
    if not prefs:
        return {}
    warnings = warnings if warnings is not None else []
    if not isinstance(prefs, dict):
        warnings.append("page settings ignored: expected {round: {...}, base, updated}")
        return {}
    paragraphs = apply_paragraphs(state, prefs, warnings)
    paragraphs.update(apply_usage_pref(state, prefs, warnings))
    paragraphs.update(apply_extras_pref(state, prefs, warnings))
    paragraphs.update(apply_spacing_pref(state, prefs, warnings))
    if "round" not in prefs and any(
        k in prefs for k in [p for p, _, _ in PARAGRAPHS] + ["usage", "extras", "spacing"]
    ):
        return paragraphs  # a document that holds paragraphs, the usage, extras or spacing only
    if not isinstance(prefs.get("round"), dict) or not prefs.get("updated"):
        warnings.append("page settings ignored: expected {round: {...}, base, updated}")
        return paragraphs
    cfg = state["config"]
    set_at = cfg["round_set_at"]
    given = prefs["round"]
    if prefs.get("base") != set_at:
        if str(prefs["updated"]) == set_at:
            return paragraphs  # applied before
        mine, theirs = parse_stamp(str(prefs["updated"])), parse_stamp(set_at)
        if set_at is not None and not (mine and theirs and mine > theirs):
            return paragraphs  # overtaken by a later change in a chat
    # the mix the page showed: the usage preset's, where the learner has none
    shown, shown_other = round_mixes(state)
    trial = read_mix(dict(shown, **{k: given[k] for k in MIX_KEYS if k in given}))
    # a page from before the two rounds names no `other`: its mix is for every round
    other = read_mix(given["other"]) if given.get("other") is not None else None
    if trial is None or (other is None and given.get("other") is not None):
        warnings.append("page settings ignored: invalid round mix %s" % json.dumps(given))
        return paragraphs
    other = None if other == trial else other
    changes = {k: v for k, v in trial.items() if shown[k] != v}
    if other != shown_other:
        changes[OTHER_ROUND] = other
    cfg.update(trial)
    cfg.pop(OTHER_ROUND, None)
    if other:
        cfg[OTHER_ROUND] = other
    note_set_by_learner(cfg, trial)  # a mix saved on the page is the learner's own (issue #93)
    cfg["round_set_at"] = str(prefs["updated"])
    changes.update(paragraphs)
    return changes or {"unchanged": True}


def apply_usage_pref(state, prefs, warnings):
    """The usage the learner chose on their page (issue #93): prefs["usage"] = {"value": "full" or
    "economy", "updated": "<ISO time>"}. Applied when its `updated` is later than
    config.usage_set_at (or that was never set), so it is applied once and a later change made in
    a chat wins. Returns {"usage": <value>} when it changed the setting."""
    doc = prefs.get("usage")
    if doc is None:
        return {}
    value = doc.get("value") if isinstance(doc, dict) else None
    stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
    if value not in USAGE_MODES or not stamp:
        warnings.append(
            "page settings ignored: usage needs {value: %s, updated}" % " or ".join(USAGE_MODES)
        )
        return {}
    cfg = state["config"]
    set_at = cfg.get("usage_set_at")
    theirs = parse_stamp(set_at)
    if set_at is not None and not (theirs and stamp > theirs):
        return {}  # applied before, or overtaken by a later change in a chat
    cfg["usage_set_at"] = str(doc["updated"])
    if usage_mode(cfg) == value:
        return {}
    cfg["usage"] = value
    return {"usage": value}


def apply_spacing_pref(state, prefs, warnings):
    """The spacing preset the learner chose on their page (issue #200): prefs["spacing"] =
    {"value": "focused", "balanced" or "wide", "updated": "<ISO time>"}. Applied once, like the
    usage: when its `updated` is later than config.spacing_preset_set_at (or that was never set),
    so a later change made in a chat wins. Returns {"spacing_preset": <value>} when it changed."""
    doc = prefs.get("spacing")
    if doc is None:
        return {}
    value = doc.get("value") if isinstance(doc, dict) else None
    stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
    if value not in SPACING_PRESETS or not stamp:
        warnings.append(
            "page settings ignored: spacing needs {value: %s, updated}"
            % " or ".join(SPACING_PRESETS)
        )
        return {}
    cfg = state["config"]
    set_at = cfg.get("spacing_preset_set_at")
    theirs = parse_stamp(set_at)
    if set_at is not None and not (theirs and stamp > theirs):
        return {}  # applied before, or overtaken by a later change in a chat
    cfg["spacing_preset_set_at"] = str(doc["updated"])
    if spacing_preset(cfg) == value:
        return {}
    cfg["spacing_preset"] = value
    return {"spacing_preset": value}


def apply_extras_pref(state, prefs, warnings):
    """The extras the learner switched on their page (issue #113): prefs["extras"] = {"flashcards":
    true/false, "listening": …, "under_the_hood": …, "basis_questions": …, "cards_per_round": <n>
    (issue #203), "updated": "<ISO time>"}, any of the five (none: the page was set back to the
    settings as they stand, which overrides an earlier page document). Applied once, like the
    usage: when its `updated` is later than config.extras_set_at (or that was never set), so a
    later change made in a chat wins. Only an extra whose value differs from the one in effect (the
    usage preset's, where the learner set none) is applied, and it becomes the learner's own
    (set_by_learner): saving the page as it showed takes nothing away from the preset. Returns
    {extra: value} for those it changed."""
    doc = prefs.get("extras")
    if doc is None:
        return {}
    stamp = parse_stamp(doc.get("updated")) if isinstance(doc, dict) else None
    given = {k: v for k, v in doc.items() if k in EXTRAS} if isinstance(doc, dict) else {}
    budget = doc.get("cards_per_round") if isinstance(doc, dict) else None
    lo, hi = CARDS_PER_ROUND_LIMITS
    if (
        not stamp
        or any(not isinstance(v, bool) for v in given.values())
        or budget is not None
        and (isinstance(budget, bool) or not isinstance(budget, int) or not lo <= budget <= hi)
    ):
        warnings.append(
            "page settings ignored: extras needs {%s: true or false, cards_per_round: %d to %d, "
            "updated}" % (", ".join(EXTRAS), lo, hi)
        )
        return {}
    if budget is not None:
        given["cards_per_round"] = budget
    cfg = state["config"]
    set_at = cfg.get("extras_set_at")
    theirs = parse_stamp(set_at)
    if set_at is not None and not (theirs and stamp > theirs):
        return {}  # applied before, or overtaken by a later change in a chat
    cfg["extras_set_at"] = str(doc["updated"])
    shown = extras_status(state)
    changes = {k: v for k, v in given.items() if shown[k] != v}
    cfg.update(changes)
    note_set_by_learner(cfg, changes)
    return changes


USAGE_MODES = ("full", "economy")
MIX_KEYS = ("mcqs", "focused", "case")
OTHER_ROUND = "other_round"  # the second of two rounds that take turns (#759); part of the mix
USAGE_PRESETS = {
    "full": {},
    # economy: no evidence deepening, no guideline sweeps of the learner's own, and a smaller round:
    # 2 MCQs and 1 focused question, the case every other round (CASE_EVERY). The podcast picks
    # stay on since 8.5.1: they come from the episode index and cost no search (issue #238)
    "economy": {
        "evidence_ladder": False,
        "guideline_sweeps": "off",
        "mcqs": 2,
        "focused": 1,
        "case": True,
        # the extras it keeps (issue #113): flashcards with a smaller budget (cards_per_round,
        # issue #203), Under the hood and the basis questions as in Full
        "flashcards": True,
        "cards_per_round": 20,  # one fact, one blank (#664): was 8 statements
        "under_the_hood": True,
        "basis_questions": True,
    },
}
# `figures` is decided by no preset (Economy keeps them on and caps them, FIGURE_CAPS), but it is a
# usage setting all the same: what the learner sets is recorded and wins over any preset (ADR 0016).
PRESET_KEYS = (
    "mcqs",
    "focused",
    "case",
    "evidence_ladder",
    "listening",
    "guideline_sweeps",
    "figures",
    "flashcards",
    "cards_per_round",
    "under_the_hood",
    "basis_questions",
)
# per preset (ADR 0023; Full's author issue #452; ADR 0035: Opus for every helper in both
# presets, issue #468): who writes the items (a tier; `examiner`, the examiner's own model, is no
# longer used by a preset), which model checks the sources (`checker`), the lowest model tier the
# preset is meant for (`min_model`, tier and version: a round started below it is warned about
# first, SKILL.md; `checker` names a tier, the session starts its newest model of it) and
# what the evidence check covers (`full`: the whole verification list, evidence_check.md; `keys`:
# only the claims the keys rest on, capped, §1.1)
USAGE_WORK = {
    "full": {
        # Opus, not the examiner's own model: Full's floor is Opus, so this never costs more, and a
        # conversation on a higher tier (Fable) no longer makes the author its most costly helper
        # (issue #452)
        "author": "opus",
        "checker": "opus",
        "min_model": "Claude Opus 5.5",
        "evidence": "full",
    },
    "economy": {
        # Opus too (ADR 0035): below Opus the checks miss what Opus catches; Economy saves on
        # what is checked and how much a round holds, never on the model
        "author": "opus",
        "checker": "opus",
        "min_model": "Claude Opus 5.5",
        "evidence": "keys",
    },
}
CASE_EVERY = {"economy": 2}  # the preset's mix has the case every other round (round_mixes)
# Flashcards (issue #102, ADR 0017; issue #203): a round's cards are budgeted, not capped per item.
# The learner sets `cards_per_round` (default 40, Economy's preset 20; CARDS_PER_ROUND_LIMITS); the
# plan carries it to the author, who spreads it over the items, gap items first (rule 13), and the
# lint and `save` enforce it. The per-item caps (`card_caps`, by item type) follow from it: an item
# may take up to CARD_SPREAD times its share of the budget, its share weighted by CARD_WEIGHTS over
# the round mix in effect, so a gap item can take more than its share and no item takes it all
# alone unless the budget is that small. With flashcards off the budget and every cap are 0.
CARD_WEIGHTS = {"mcq": 3, "focused": 6, "case": 10}
CARD_SPREAD = 2
# The most cards per past item in a backfill (#110, issue #113), by usage mode: a backfill is not a
# round, and keeps the fixed caps rounds had before issue #203.
CARD_CAPS = {  # one fact, one blank (#664): two and a half times the statements' caps
    "full": {"mcq": 8, "focused": 15, "case": 25},
    "economy": {"mcq": 5, "focused": 8, "case": 13},
}


OLD_CARDS_PER_ROUND = 16  # the default before one fact, one blank (#664): a statement was one card


def cards_per_round(st=None):
    """The most cards a round's items may get in all, for ledger `st`: the learner's setting (or
    the usage preset's), 0 with flashcards off. Without a ledger, the default."""
    if st is None:
        return DEFAULT_CONFIG["cards_per_round"]
    return cards_per_round_setting(st) if flashcards_on(st) else 0


def cards_per_round_setting(st):
    """The cards per round set for ledger `st` (the learner's, else the usage preset's), as it
    would take effect with flashcards on: what the page shows, whatever the switch. A value the
    learner did not set (not in `set_by_learner`) and that is the old default (OLD_CARDS_PER_ROUND,
    16 before one fact, one blank, #664) reads as the default or the preset in force, so a ledger
    that stored it takes the new one, while a number the learner chose stays theirs."""
    cfg = st["config"]
    v = effective_config(cfg).get("cards_per_round")
    if v == OLD_CARDS_PER_ROUND and "cards_per_round" not in (cfg.get("set_by_learner") or []):
        v = USAGE_PRESETS[usage_mode(cfg)].get("cards_per_round", DEFAULT_CONFIG["cards_per_round"])
    lo, hi = CARDS_PER_ROUND_LIMITS
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        v = USAGE_PRESETS[usage_mode(st["config"])].get(
            "cards_per_round", DEFAULT_CONFIG["cards_per_round"]
        )
    return v


def card_caps(st=None):
    """The cards allowed per item of a round, by item type, for ledger `st` (issue #203): each
    type's share of `cards_per_round` over the round mix in effect (CARD_WEIGHTS), times
    CARD_SPREAD, rounded up, at least 1 and at most the budget; 0 for each type with flashcards
    off. With two rounds that take turns, the larger of the two: a round's cards are released
    after its turn has passed. Without a ledger, the default budget over the default mix."""
    budget = cards_per_round(st)
    if not budget:
        return dict.fromkeys(CARD_WEIGHTS, 0)
    eff = effective_config(st["config"]) if st is not None else DEFAULT_CONFIG
    # the smaller of two weights gives the larger caps (Economy's other round is its own less the
    # case: its caps stay those of the round with it)
    weight = min(
        (
            CARD_WEIGHTS["mcq"] * int(m.get("mcqs") or 0)
            + CARD_WEIGHTS["focused"] * int(m.get("focused") or 0)
            + (CARD_WEIGHTS["case"] if m.get("case") else 0)
        )
        or sum(CARD_WEIGHTS.values())
        for m in (eff, read_mix(eff.get(OTHER_ROUND)))
        if m
    )
    return {
        t: min(budget, max(1, math.ceil(CARD_SPREAD * budget * w / weight)))
        for t, w in CARD_WEIGHTS.items()
    }


def backfill_card_caps(st=None):
    """The cards allowed per past item in a backfill, by item type, for ledger `st`: its usage
    mode's CARD_CAPS, or 0 for each type with flashcards off. Without a ledger, Full's."""
    if st is None:
        return dict(CARD_CAPS["full"])
    if not flashcards_on(st):
        return dict.fromkeys(CARD_CAPS["full"], 0)
    return dict(CARD_CAPS[usage_mode(st["config"])])


def caps_off(caps):
    """Do these caps say flashcards are off (every one 0)?"""
    return bool(caps) and not any(caps.values())


def usage_mode(cfg):
    """The usage mode of a config: `full` unless it names another known mode."""
    v = str(cfg.get("usage") or USAGE_MODES[0]).strip().lower()
    return v if v in USAGE_MODES else USAGE_MODES[0]


def mix_set_by_learner(cfg):
    return any(k in (cfg.get("set_by_learner") or []) for k in MIX_KEYS)


def effective_config(cfg):
    """The settings as they take effect: the config with the usage preset in place of every
    setting it decides that the learner did not set themselves, and `case_every` (1: the case in
    every round the mix has one; 2: every other round, the preset's own mix; the learner's own
    `other_round` is then not in force). Reads only."""
    out = dict(cfg)
    mode = usage_mode(cfg)
    mine = set(cfg.get("set_by_learner") or [])
    own_mix = mix_set_by_learner(cfg)
    preset = USAGE_PRESETS[mode]
    for k, v in preset.items():
        if own_mix if k in MIX_KEYS else k in mine:
            continue
        out[k] = v
    theirs = any(k in preset for k in MIX_KEYS) and not own_mix  # the mix is the preset's
    out["case_every"] = CASE_EVERY.get(mode, 1) if theirs else 1
    if theirs:
        out.pop(OTHER_ROUND, None)
    return out


def claims_first(st):
    """Whether rounds are written claims first (spec #394): `config.claims_first`, as it takes
    effect, true only when set to true; missing, null or false read as off (the default). The one
    reader of the setting: everything that acts on it asks here."""
    return effective_config(st["config"]).get("claims_first") is True


def claims_inbox(st):
    """The claims inbox the round's claims and findings are posted to (issue #426, ADR 0033), or
    None: `config.claims_inbox`, only while rounds are written claims first. A learner who turns
    claims first off has said no to sending, whatever the inbox setting still holds. The one
    reader of the setting for what is sent."""
    inbox = (st.get("config") or {}).get("claims_inbox")
    return inbox if isinstance(inbox, str) and inbox and claims_first(st) else None


def helpers_on(st):
    """Whether helper agents are on (`config.helpers`, on by default). Off, one assistant writes, checks
    and grades, and nothing it reads twice is two readings (#840)."""
    return bool(((st or {}).get("config") or {}).get("helpers", True))


def signed_only(st):
    """Whether the learner requires a physician's signature on a dose, a threshold or another gated
    figure before it is a card or decides an answer (#840): `config.signed_only`, only when set to
    true. Off, two separate readings that agree are enough. The one reader of the setting."""
    return ((st or {}).get("config") or {}).get("signed_only") is True


def claims_reread(st):
    """Whether a preparation written claims first reads due bank claims again beyond those drawn
    (issue #422, ADR 0033): `config.claims_reread`, on unless set to false (missing or null read
    as on, the default). The one reader of the setting."""
    return effective_config(st["config"]).get("claims_reread") is not False


def usage_status(st):
    """What `start`, `open`, `settings` and `init` print as `usage`: the mode, who writes the items
    and how far the evidence check goes (SKILL.md reads both), the settings the preset decides as
    they take effect, and which of them the learner set themselves (`kept`)."""
    cfg = st["config"]
    mode = usage_mode(cfg)
    eff = effective_config(cfg)
    preset = USAGE_PRESETS[mode]
    mine = set(cfg.get("set_by_learner") or [])
    kept = sorted(
        {
            "mix" if k in MIX_KEYS else k
            for k in preset
            if (mix_set_by_learner(cfg) if k in MIX_KEYS else k in mine)
        }
    )
    return dict(
        USAGE_WORK[mode],
        mode=mode,
        evidence_ladder=bool(eff["evidence_ladder"]),
        listening=eff["listening"] is not False,
        guideline_sweeps=guideline_sweeps(st),
        figures=eff.get("figures") is not False,
        case_every=eff["case_every"],
        kept=kept,
    )


def note_set_by_learner(cfg, changes):
    """Record which settings a usage preset decides were set by the learner in `changes` (a
    settings change, setup, a page setting). `set_by_learner` given in the change replaces the
    list first (`[]`: let the preset decide them all again)."""
    if "set_by_learner" in changes:
        cfg["set_by_learner"] = [k for k in PRESET_KEYS if k in (changes["set_by_learner"] or [])]
    mine = list(cfg.get("set_by_learner") or [])
    for k in PRESET_KEYS:
        if (k in changes or (k in MIX_KEYS and OTHER_ROUND in changes)) and k not in mine:
            mine.append(k)
    cfg["set_by_learner"] = [k for k in PRESET_KEYS if k in mine]


def read_mix(doc):
    """A round mix as {"mcqs", "focused", "case"}, what it leaves out read as none; None when it
    is not one: outside ROUND_LIMITS, or a round with nothing in it."""
    if not isinstance(doc, dict):
        return None
    try:
        out = {k: int(doc.get(k) or 0) for k in ROUND_LIMITS}
    except (TypeError, ValueError, OverflowError):
        return None
    case = doc.get("case")
    if case not in (None, True, False) or any(
        not lo <= out[k] <= hi for k, (lo, hi) in ROUND_LIMITS.items()
    ):
        return None
    out["case"] = bool(case)
    return out if any(out.values()) else None


def round_mixes(st):
    """(first, other): the round mix in force and, when two rounds take turns, the second one, else
    None (issue #759): the learner's `config.other_round`, or, with the usage preset's own mix and
    its case every other round, the same round without the case. An `other_round` that is not a
    mix (a hand edit), or is the same as the first, reads as none."""
    cfg = effective_config(st["config"])
    first = {"mcqs": int(cfg["mcqs"]), "focused": int(cfg["focused"]), "case": bool(cfg["case"])}
    other = dict(first, case=False) if cfg["case_every"] > 1 else read_mix(cfg.get(OTHER_ROUND))
    return first, None if other == first else other


def start_from_preset_mix(cfg, changes):
    """Before `changes` that name a part of the round mix are laid over `cfg`: where the mix in
    force is the usage preset's, what they do not name starts from that mix, not from the
    learner's stored one, which is not in force. Its other round, without the case, takes the
    named numbers too, unless they name the case or a second round of their own."""
    if not any(k in changes for k in MIX_KEYS + (OTHER_ROUND,)):
        return
    now = dict(cfg, **{k: changes[k] for k in ("usage", "set_by_learner") if k in changes})
    if effective_config(now)["case_every"] <= 1:
        return
    first, other = round_mixes({"config": now})
    cfg.update(first)
    cfg.pop(OTHER_ROUND, None)
    if other and "case" not in changes and OTHER_ROUND not in changes:
        # nothing left in it: none (check_other_round drops a null)
        named = {k: changes[k] for k in ROUND_LIMITS if k in changes}
        cfg[OTHER_ROUND] = read_mix(dict(other, **named))


def other_in_turn(st):
    """With two rounds that take turns: whether the next round is the other one. It goes by what
    was played, not by a count: the last recorded round that was one of the two hands the turn to
    the other, and the first starts. A round is told by what the two differ in alone. So

    - a round stopped part-way was not that round yet, and it comes again (stopped before what
      makes the difference, it was the other one: the same answer);
    - a one-off request counts as a turn when it was one of the two ("just the case today"), and
      otherwise leaves the turn where it was;
    - two rounds running that fell short of the one due (a small blueprint can have fewer topics
      to give than the mix asks for) pass the turn on, so that neither is asked for ever."""
    first, other = round_mixes(st)
    if not other:
        return False
    keys = [k for k in MIX_KEYS if first[k] != other[k]]
    due_other, short = False, 0
    for s in reversed(st["previous"] + st["sessions"]):
        played = {k: int(s.get(k) or 0) for k in ROUND_LIMITS}
        played["case"] = bool(s.get("case"))
        if all(played[k] == first[k] for k in keys):
            due_other = True
            break
        if all(played[k] == other[k] for k in keys):
            break
        short += any(all(played[k] <= m[k] for k in MIX_KEYS) for m in (first, other))
    return due_other != bool(short // 2 % 2)


def listening_on(st):
    """Listening is on unless the learner turned it off (or their usage preset does)."""
    return effective_config(st["config"])["listening"] is not False


def figures_on(st):
    """Figures are on unless the learner turned them off (no preset turns them off)."""
    return effective_config(st["config"]).get("figures") is not False


def flashcards_on(st):
    """Flashcards are on unless the learner turned them off (no preset turns them off)."""
    return effective_config(st["config"]).get("flashcards") is not False


def under_the_hood_on(st):
    return effective_config(st["config"]).get("under_the_hood") is not False


def basis_questions_on(st):
    return effective_config(st["config"]).get("basis_questions") is not False


def extras_status(st):
    """What `settings` and `init` print as `extras` (issue #113): each extra on or off as it takes
    effect, the cards a round may get in all (`cards_per_round`, issue #203) and per item
    (`card_caps`), all 0 with flashcards off. Not printed by `start`: the round's own output never
    names the basis questions (rule 14)."""
    return {
        "flashcards": flashcards_on(st),
        "cards_per_round": cards_per_round(st),
        "card_caps": card_caps(st),
        "listening": listening_on(st),
        "under_the_hood": under_the_hood_on(st),
        "basis_questions": basis_questions_on(st),
    }


def figures_status(st):
    """What `start`, `settings` and the plan say about figures (ADR 0016): whether they are on, how
    many findings the author may name for a round (`prepared`) and how many figures the round's
    feedback may give in all (`round`; None: the prepared ones plus those the examiner finds for a
    gap the answer showed). The caps are the usage mode's (FIGURE_CAPS)."""
    return dict(FIGURE_CAPS[usage_mode(st["config"])], on=figures_on(st))


def card_figure_room(st, given):
    """How many released cards may keep their figure (#206) once the feedback gave `given`
    figures: None with no cap on the round (Full: card figures come on top), otherwise what the
    round's cap leaves (Economy, #232: one figure in all, card and feedback together; the
    feedback's comes first). None too with figures off, where nothing changes."""
    caps = figures_status(st) if isinstance(st, dict) and st.get("config") else None
    if not caps or not caps["on"] or caps.get("round") is None:
        return None
    return max(0, caps["round"] - (given or 0))


def under_the_hood_this_round(st, items, basis=None):
    """Is an Under the hood note expected in the round being planned (ADR 0017; rule 8,
    standards_kits_hood.md)? The one place that decides it: the plan carries the answer as
    `under_the_hood`, and the lint and the draft go by the plan. `items` are the round's chosen
    items, `basis` the round's basis question (basis_question_this_round). Every round expects
    one (the author may still skip it with a `none:` line when no mechanism changes a decision)
    except a round with a basis question (#112); one whose author skips it has the note after all
    (under_the_hood_expected reads the skip). The learner's setting `under_the_hood`, resolved
    through the usage presets (ADR 0015, issue #113), turns it off."""
    return basis is None and under_the_hood_on(st)


# The basis question (ADR 0017, rule 14, issue #112): about one round in five, one focused question
# of the round asks the basis of its decision. The plan draws it with the plan's own random
# generator (so a seed gives the same plan): never in the round after one that asked one, and
# unannounced (the plan says so to the author only). A round the author could not fit one into
# (`none:` under "## Basis question") owes one: the next eligible round has one for certain,
# until it is made up. At most BASIS_OWED_MAX are owed, so skips never crowd later rounds.
BASIS_CHANCE = 0.2
BASIS_OWED_MAX = 2
BASIS_WHY = ("chance", "make_up")
KIT_BASIS = "Basis question"


def basis_candidates(items):
    """The items of a round that may become its basis question: its focused questions, except the
    one that carries the drill and those given a point to ask (a gap's, a decision point's)."""
    return [
        c
        for c in items or []
        if c.get("slot") == "focused"
        and not (c.get("drill") or c.get("retest_gap") or c.get("decision_point"))
    ]


def basis_asked(session):
    """Did this recorded round ask a basis question?"""
    b = (session or {}).get("basis")
    return isinstance(b, dict) and b.get("asked") is True


def basis_question_eligible(st, items):
    """May the round being planned have a basis question? The one place that decides it (the
    learner's setting `basis_questions`, issue #113, is checked here too): the setting is on, it
    needs a focused question to turn into one (basis_candidates), and the last round recorded did
    not ask one. With the setting off nothing is drawn and what is owed stays owed, for when the
    learner turns them on again."""
    if not basis_questions_on(st) or not basis_candidates(items):
        return False
    done = st["previous"] + st["sessions"]
    return not (done and basis_asked(done[-1]))


def basis_owed(st):
    """How many basis questions the recorded rounds owe, from their `basis` records in order: a
    drawn one the author skipped owes one (at most BASIS_OWED_MAX owed); a make-up asked pays one
    back; a make-up skipped still owes it."""
    owed = 0
    for s in st["previous"] + st["sessions"]:
        b = s.get("basis")
        if not isinstance(b, dict):
            continue
        if b.get("asked") is True:
            if b.get("why") == "make_up":
                owed = max(0, owed - 1)
        elif b.get("why") == "chance":
            owed = min(BASIS_OWED_MAX, owed + 1)
    return owed


def basis_question_this_round(st, items, rng):
    """The round's basis question, as the plan gives it to the author, or None. An eligible round
    has one for certain while one is owed (`why` make_up), otherwise with chance BASIS_CHANCE
    (`why` chance), drawn from `rng`, the plan's generator; an ineligible round draws nothing."""
    if not basis_question_eligible(st, items):
        return None
    if basis_owed(st):
        why = "make_up"
    elif rng.random() < BASIS_CHANCE:
        why = "chance"
    else:
        return None
    out = {
        "why": why,
        "how": (
            "Turn one of the focused questions marked basis_candidate into a basis question "
            "(references/standards.md, rule 14): the one whose decision rests most on how something works "
            "(how a test is measured, how a dose was derived, how an analyser classifies cells). Ask the "
            "basis and the decision inside its clinical setting, and write 'basis: yes' in its key header "
            "(rule 9). Unannounced: nothing the learner reads says what kind of question it is. When no "
            "candidate fits, write '## %s' in kit_questions.md with the one line 'none: <why>'; a later "
            "round makes it up. This round has no Under the hood note, unless you skip the basis question: "
            "then it has one as any round does (rule 8)." % (KIT_BASIS,)
        ),
    }
    if not under_the_hood_on(st):  # the learner turned the notes off: none, even on a skip
        out["how"] = out["how"].rsplit(" This round has no", 1)[0] + (
            " This round has no Under the hood note, even if you skip the basis question (the learner "
            "turned the notes off)."
        )
        out["note_if_skipped"] = False
    return out


def podcast_sources(value, where="podcast_sources"):
    """The learner's podcast sources in their one form: {"trusted": [shows], "avoid": [shows]},
    each a list of names without blanks or repeats, and, when any trusted show has its RSS feed
    (issue #211: "my shows"), "feeds": {show: feed URL}, keyed by the name as on `trusted`. None
    (never asked) reads as two empty lists. Stops on anything else, so a mistyped setting is never
    stored."""
    if value is None:
        return {"trusted": [], "avoid": []}
    if not isinstance(value, dict) or set(value) - {"trusted", "avoid", "feeds"}:
        die(
            '%s must be {"trusted": [shows], "avoid": [shows]}, with "feeds": {show: RSS feed '
            "URL} for trusted shows" % where
        )
    out = {}
    for k in ("trusted", "avoid"):
        v = value.get(k)
        v = [] if v is None else [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            die("%s.%s must be a list of show names" % (where, k))
        names = []
        for x in v:
            x = " ".join(x.split())
            if x and x.casefold() not in [n.casefold() for n in names]:
                names.append(x)
        out[k] = names
    feeds = value.get("feeds") or {}
    if not isinstance(feeds, dict):
        die("%s.feeds must be {show: RSS feed URL}" % where)
    trusted = {n.casefold(): n for n in out["trusted"]}
    kept = {}
    for show, url in feeds.items():
        name = trusted.get(" ".join(str(show).split()).casefold())
        if name is None:
            die(
                "%s.feeds: %r is not on the trusted list (a feed is for a trusted show)"
                % (where, show)
            )
        if not isinstance(url, str) or not re.match(FEED_URL_RE, url.strip()):
            die(
                "%s.feeds: the feed of %r must be an http(s) URL without quotes, spaces or $"
                % (where, name)
            )
        kept[name] = url.strip()
    if kept:
        out["feeds"] = {n: kept[n] for n in out["trusted"] if n in kept}
    return out


def listening_status(st):
    """What `start` and the plan say about listening: whether it is on, the shows to prefer and
    to avoid, and whether the learner is still to be asked for them (once)."""
    on = listening_on(st)
    sources = st["profile"]["podcast_sources"]
    return dict(
        podcast_sources(sources, "profile.podcast_sources"),
        on=on,
        ask_sources=on and sources is None,
    )


def guideline_context(st):
    """Region and specialty the author and the examiner work to (the load step puts the default
    where a ledger has none, or a blank one)."""
    return {
        "guideline_region": st["config"]["guideline_region"],
        "specialty": st["profile"]["specialty"],
    }


def speed_settings(st):
    """The speed settings and testing mode, as `start` and the plan print them."""
    cfg = st["config"]
    return {
        "helpers": bool(cfg["helpers"]),
        "prepare_ahead": bool(cfg["prepare_ahead"]),
        "testing": bool(cfg["testing"]),
    }


def speed_settings_new(path):
    """True while the ledger as stored at `path` was last written before 4.3 (it has no speed
    settings yet): the learner is told once about them (preparing.md section 5). A fact about the
    stored ledger, which the load step has already filled in memory."""
    try:
        cfg = load_json(path).get("config")
    except (CmeError, AttributeError, OSError):
        return False
    return isinstance(cfg, dict) and ("helpers" not in cfg or "prepare_ahead" not in cfg)


def spacing_preset_new(path):
    """True while the ledger as stored at `path` holds settings but no spacing preset: it was last
    written before the presets (issue #200, ADR 0026), and the learner is told once what their
    spacing now is (`start`'s `spacing_new`). A fact about the stored ledger, which the load step
    has already filled in memory; the first save writes the preset, so it is said once."""
    try:
        cfg = load_json(path).get("config")
    except (CmeError, AttributeError, OSError):
        return False
    return isinstance(cfg, dict) and "spacing_preset" not in cfg


def empty_agg():
    return {
        "sessions": 0,
        "items": 0,
        "minutes": 0,
        "reading_minutes": 0,
        "mcqs": 0,
        "mcq_correct": 0,
        "focused": 0,
        "focused_mastery_sum": 0.0,
        "score_sum": 0.0,
        "score_n": 0,
        "art": {k: [0.0, 0] for k in ART_MAX},
        "art_focused": {k: [0.0, 0] for k in ART_MAX},
        "idea": [0, 0, 0],
        "errors": {
            "category": {},
            "knowledge_type": {},
            "art_domain": {},
            "severity": {},
            "bias": {},
        },
        "calibration": {k: [0, 0.0] for k in CONF_PROB},
        "brier": [0.0, 0],
        "drills": {k: 0 for k in DRILL_RESULTS},
        "disputes": {k: 0 for k in DISPUTE_OUTCOMES},
        "overrides": {"scores": 0, "gaps": 0},
        "reflection_skipped": 0,
    }


def agg_overrides(agg):
    """The all-time counters of what the learner set themselves."""
    return agg["overrides"]


GUIDELINE_SWEEPS = (
    "custom",
    "all",
    "off",
)  # config.guideline_sweeps: which tags a learner's install sweeps


def guideline_sweeps(st):
    v = (
        str(effective_config(st["config"]).get("guideline_sweeps") or GUIDELINE_SWEEPS[0])
        .strip()
        .lower()
    )
    return v if v in GUIDELINE_SWEEPS else GUIDELINE_SWEEPS[0]


def mix_in_force(st):
    """The round mix in force, with the usage preset's where the learner has not set one:
    {"mcqs", "focused", "case": bool, "case_every"}."""
    cfg = effective_config(st["config"])
    return {
        "mcqs": int(cfg["mcqs"]),
        "focused": int(cfg["focused"]),
        "case": bool(cfg["case"]),
        "case_every": cfg["case_every"],
    }
