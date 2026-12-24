# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Cards from past rounds (#110)."""

import json
import os
import shutil

from .blueprint import bp_live_topics, bp_topics
from .card_readings import hold_unread
from .cards import (
    CARD_SHAPE,
    anki_text,
    card_checks,
    card_fact_index,
    card_fact_keys,
    card_facts_for_author,
    card_flaws,
    card_verdict,
    cards_need_recheck,
    deck_input,
    note_card_facts,
    note_card_sources,
    parse_cards,
    plan_fact_keys,
    write_deck,
)
from .layout import session_path
from .misconceptions import closed_gap
from .network import take_network
from .round_text import TRANSCRIPT_HEADINGS, heading_name
from .scheduling import fact_miss_kind, number_gaps
from .spacing import spacing_policy
from .store import NEUTRAL, commit
from .usage import backfill_card_caps, caps_off, guideline_context, usage_mode
from .utilities import die, is_case, iso, load_json, read_text, save_json, today_from
from .work import (
    ANKI_DIR,
    ANKI_FILE,
    ANSWERS_FILE,
    BACKFILL_DIR,
    PLAN_FILE,
    RECORD_FILE,
    SEALED_FILES,
    current_ledger,
    in_work,
    job,
    refuse_newer,
    store_file,
    store_kind,
)

# ---------------------------------------------------------------- cards from past rounds (#110)
#
# A learner whose rounds were played before cards existed can have cards written once for the
# past items that matter most: those on an OPEN GAP, and those of a RECURRING DECISION (the same
# sub-topic, or the same topic where the items name none, tested in BACKFILL_RECURRING_ROUNDS
# rounds or more). An item qualifies only when its round's session document holds its stem and
# its key as revealed (the part as presented and the feedback as sent); a basis question, an item
# of a round that released cards already, of a topic the learner stopped or that left the
# blueprint, does not. `backfill` selects them from the ledger and the session documents alone:
# never the prepared round, never the next round's plan, so it reveals nothing of what is to come
# (the cards carry no gap mark either). The author writes the cards (references/author_backfill.md),
# the checker gives each its verdict as for a round (evidence_check.md §8), `finish-backfill`
# releases the verified ones under the fact-key rules of #105 and the caps of #113, and sends them
# to the deck (page store) behind the rounds' new cards, or as an Anki file. Once only: the ledger
# keeps `card_backfill`; a second run adds nothing.

BACKFILL_ID = "backfill"  # its "round" in card_facts and in the deck's index
BACKFILL_ITEM = "BACKFILL"  # a released backfill card's `item`
BACKFILL_KIT = "kit_backfill.md"
BACKFILL_EVIDENCE = "evidence_backfill.md"
BACKFILL_RECURRING_ROUNDS = 3  # a decision tested in this many rounds or more recurs
BACKFILL_PER_DECISION = 2  # the most recent items taken per gap or recurring decision
BACKFILL_ITEMS_MAX = 20  # items one backfill writes cards for
BACKFILL_CARDS_MAX = {"full": 40, "economy": 20}  # cards in all, by usage mode


def backfill_path(work, *parts):
    return os.path.join(work, BACKFILL_DIR, *parts)


def past_items(st):
    """Every recorded item, oldest round first: {session, date, n, type, topic, subtopic, stem,
    basis, mastery}."""
    out = []
    for s in st["previous"] + st["sessions"]:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        for n, it in enumerate(s.get("items") or []):
            if not isinstance(it, dict):
                continue
            out.append(
                {
                    "session": s["id"],
                    "date": str(s.get("date") or ""),
                    "n": n,
                    "type": "case" if is_case(it) else it.get("type"),
                    "topic": it.get("topic"),
                    "subtopic": it.get("subtopic"),
                    "stem": it.get("stem") or it.get("stem_summary"),
                    "basis": it.get("basis") is True,
                    "mastery": it.get("mastery"),
                }
            )
    return out


def backfill_candidates(st):
    """The past items a backfill may write cards for, in order (open gaps first, oldest gap first;
    then recurring decisions, most often tested first), each {item, why: "gap" | "recurring",
    gap: the gap's description or None}, and the counts of the items left out by the ledger alone
    (`basis`, `carded`: its round released cards, `topic`: stopped or no longer in the blueprint).
    Reads the ledger only: never the prepared round or a plan."""
    carded = {x for sids in card_fact_index(st).values() for x in sids}
    live, bpt = bp_live_topics(st), bp_topics(st)
    skipped, items = {"basis": 0, "carded": 0, "topic": 0}, []
    for it in past_items(st):
        tid = it["topic"]
        t = st["topics"].get(tid) if isinstance(tid, str) else None
        if it["basis"]:
            skipped["basis"] += 1
        elif it["session"] in carded:
            skipped["carded"] += 1
        elif not tid or (tid in bpt and tid not in live) or (t or {}).get("stopped"):
            skipped["topic"] += 1
        else:
            items.append(it)
    picked, seen = [], set()

    def take(group, why, gap=None):
        for it in sorted(group, key=lambda x: (x["date"], x["session"], x["n"]), reverse=True)[
            :BACKFILL_PER_DECISION
        ]:
            k = (it["session"], it["n"])
            if k not in seen:
                seen.add(k)
                picked.append({"item": it, "why": why, "gap": gap})

    for g in sorted(
        (g for g in st["gaps"] if isinstance(g, dict)),
        key=lambda g: (str(g.get("opened") or g.get("date") or ""), str(g.get("id") or "")),
    ):
        since = str(g.get("opened") or g.get("date") or "")
        take(
            [
                it
                for it in items
                if it["topic"] == g.get("topic")
                and it["date"] >= since
                and (not g.get("subtopic") or not it["subtopic"] or it["subtopic"] == g["subtopic"])
            ],
            "gap",
            g.get("gap"),
        )
    groups = {}
    for it in items:
        groups.setdefault((it["topic"], it["subtopic"] or ""), []).append(it)

    def mean(v):
        ms = [x["mastery"] for x in v if isinstance(x["mastery"], (int, float))]
        return sum(ms) / len(ms) if ms else 0

    recurring = [
        (k, v)
        for k, v in groups.items()
        if len({x["session"] for x in v}) >= BACKFILL_RECURRING_ROUNDS
    ]
    for _k, v in sorted(
        recurring, key=lambda kv: (-len({x["session"] for x in kv[1]}), mean(kv[1]), kv[0])
    ):
        take(v, "recurring")
    return picked, skipped


def transcript_parts(text):
    """{heading as heading_name spells it: its text} of a session document's transcript, by the
    transcript's own `### ` headings (TRANSCRIPT_HEADINGS and the two feedback sections'): any
    other `### ` heading is the text's own and stays in its section (the feedback's "### Case")."""
    out, key = {}, None
    for line in str(text or "").splitlines():
        name = heading_name(line) if line.startswith("### ") else ""
        if name.startswith(TRANSCRIPT_HEADINGS + ("feedback (as sent)", "feedback — questions")):
            key = name
            out.setdefault(key, [])
        elif key is not None:
            out[key].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def stored_key_and_stem(doc, typ):
    """Does session document `doc` hold an item of type `typ` with its stem and its key? Yes when
    its transcript has the part as presented ("Questions — as presented", or "Case — as presented"
    for the case) and the feedback as sent ("Feedback (as sent)", or for a short question also
    "Feedback — questions (as sent)"), neither empty, "None." nor a summary in place of the text."""
    parts = transcript_parts((doc or {}).get("transcript"))

    def has(*starts):
        return any(
            k.startswith(s) and v and v != "None." and not v.startswith("[Not reproduced verbatim")
            for k, v in parts.items()
            for s in starts
        )

    if typ == "case":
        return has("case — as presented") and has("feedback (as sent)")
    return has("questions — as presented") and has("feedback (as sent)", "feedback — questions")


def backfill_lint(text, plan, known):
    """The cards of a backfill kit, checked as a round's are (rule 13): ([card], [problems]), the
    problems naming the card's number and item id only. A card must name an item of the plan, hold
    its topic among its tags, keep to its item's cap and the plan's total, carry a fact key no card
    of the learner has (`known`) and that no other card of the kit repeats; a backfill writes new
    facts only, never an update."""
    items = {i["id"]: i for i in (plan or {}).get("items") or [] if isinstance(i, dict)}
    caps = (plan or {}).get("card_caps") or backfill_card_caps()
    cards, problems = parse_cards(text, BACKFILL_KIT)
    per, facts = {}, {}
    for c in cards:
        flaws = card_flaws(c)
        it = items.get(c["item"])
        if it is None:
            flaws.append("it names %s, which is not an item of the backfill plan" % c["item"])
        else:
            c.update(
                type=it.get("type"),
                topic=it.get("topic"),
                subtopic=it.get("subtopic"),
                session=it.get("session"),
                round_date=it.get("date"),
            )
            if it.get("topic") not in (c.get("tags") or []):
                flaws.append("'tags' does not hold its item's topic id")
        if c.get("update") is not None:
            flaws.append("a card from past rounds writes a new fact: leave 'update' out")
        c["_flaws"] = flaws
        if flaws:
            problems.append(
                "%s, card %d (%s): %s" % (BACKFILL_KIT, c["n"], c["item"], "; ".join(flaws))
            )
        elif c["fact"] in known:
            c["_repeat"] = True
            problems.append(
                "%s, card %d (%s): the learner already has a card with this fact key (the plan's "
                "`card_facts`): write only new facts (rule 13)" % (BACKFILL_KIT, c["n"], c["item"])
            )
        if it is not None:
            per.setdefault(c["item"], []).append(c)
        if c.get("fact"):
            facts.setdefault(c["fact"], []).append("card %d" % c["n"])
    for kid, mine in per.items():
        cap = caps.get(items[kid].get("type"))
        if cap is not None and len(mine) > cap:
            problems.append(
                "%s, item %s: %d cards, at most %d for its type (rule 13)"
                % (BACKFILL_KIT, kid, len(mine), cap)
            )
    for where in facts.values():
        if len(where) > 1:
            problems.append(
                "one fact key on %d cards (%s): one fact key, one card (rule 13)"
                % (len(where), ", ".join(where))
            )
    most = (plan or {}).get("max_cards")
    if isinstance(most, int) and len(cards) > most:
        problems.append("%s: %d cards, at most %d in all" % (BACKFILL_KIT, len(cards), most))
    return cards, problems


def backfill_release(cards, evidence, plan, today, caps=None, most=None):
    """The verified cards of a backfill, in CARD_SHAPE with `backfill` true, ordered by the round
    they come from (never by why the item was chosen), the counts: released, dropped, unchecked,
    repeated, left_out (malformed or over a cap), and how many of `repeated` were a second card on
    a fact key already released in this backfill (the first kept, as `release_cards` does, #114).
    `caps` (per item, by type) and `most` (in all) default to the plan's."""
    caps = caps or (plan or {}).get("card_caps") or backfill_card_caps()
    most = (plan or {}).get("max_cards") or 0 if most is None else most
    counts = dict.fromkeys(("released", "dropped", "unchecked", "repeated", "left_out"), 0)
    taken, out, facts_out, twice = {}, [], set(), 0
    gap_of = {
        i["id"]: i.get("gap_id")
        for i in (plan or {}).get("items") or []
        if isinstance(i, dict) and i.get("id")
    }
    for c in cards:
        if c["_flaws"]:
            counts["left_out"] += 1
            continue
        if c.get("_repeat"):
            counts["repeated"] += 1
            continue
        if c["fact"] in facts_out:  # one fact key, one card: the first released is kept
            counts["repeated"] += 1
            twice += 1
            continue
        taken[c["item"]] = taken.get(c["item"], 0) + 1
        if taken[c["item"]] > caps.get(c.get("type"), taken[c["item"]]) or len(out) >= most:
            counts["left_out"] += 1
            continue
        v = card_verdict(evidence, c["fact"], c)
        if v["verdict"] != "verified":
            counts["dropped" if v["verdict"] == "dropped" else "unchecked"] += 1
            continue
        tags = list(c["tags"])
        if c.get("subtopic") and c["subtopic"] not in tags:
            tags.append(c["subtopic"])
        card = {
            "fact": c["fact"],
            "item": BACKFILL_ITEM,
            "type": c.get("type"),
            "topic": c.get("topic"),
            "subtopic": c.get("subtopic"),
            "tags": tags,
            "context": c["context"],
            "cloze": c["cloze"],
            "source": v["source"],
            "date": v["date"],
            "guideline": c.get("guideline"),
            "status": "verified",
            # a card of the fact-gap pass (#205) carries the gap it takes over, and is queued first
            "from_gap": bool(gap_of.get(c["item"])),
            "gap": gap_of.get(c["item"]),
            "session": c.get("session"),
            "released": iso(today),
            "update": False,
            "requested": False,
        }
        facts_out.add(c["fact"])
        out.append(
            dict(
                {k: card[k] for k in CARD_SHAPE},
                backfill=True,
                _order=(str(c.get("round_date") or ""), str(c.get("session") or ""), c["n"]),
            )
        )
    out.sort(key=lambda x: x["_order"])
    for c in out:
        c.pop("_order")
    counts["released"] = len(out)
    return out, counts, twice


def backfill_under_way(work):
    """A round is under way in this work folder (its plan or sealed files, no record yet)."""
    return any(in_work(work, n) for n in SEALED_FILES + (PLAN_FILE, ANSWERS_FILE)) and not in_work(
        work, RECORD_FILE
    )


def cmd_backfill(args):
    """Cards from past rounds (#110): select the past items, write the author's plan and the
    rounds' transcripts into W/backfill/; `--lint`: the author's check of the kit it wrote;
    `--gaps`: the fact-gap pass instead (#205, _fact_gaps_select)."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    if args.lint:
        plan_path = backfill_path(work, PLAN_FILE)
        if not os.path.isfile(plan_path):
            die(
                "no backfill plan in %s: run `backfill --work %s` first"
                % (backfill_path(work), work)
            )
        plan = load_json(plan_path)
        cards, problems = backfill_lint(
            read_text(backfill_path(work, BACKFILL_KIT))
            if os.path.isfile(backfill_path(work, BACKFILL_KIT))
            else "",
            plan,
            plan_fact_keys(plan) or set(),
        )
        print(json.dumps({"ok": not problems, "cards": len(cards), "problems": problems}, indent=1))
        return 1 if problems else 0
    refuse_newer(st, work)
    if getattr(args, "gaps", False):
        return _fact_gaps_select(args, today, work, info, st)

    def nothing(why, **more):
        print(json.dumps(dict({"ok": True, "backfill": False, "why": why}, **more), indent=1))

    if caps_off(backfill_card_caps(st)):
        return nothing("flashcards_off")
    if isinstance(st.get("card_backfill"), dict):
        return nothing("done", date=st["card_backfill"].get("date"))
    if backfill_under_way(work):
        die(
            "a round is under way in this work folder: run the backfill in a job of its own (`open`)"
        )
    picked, skipped = backfill_candidates(st)
    picked = picked[: BACKFILL_ITEMS_MAX * 2]
    sids = []
    for p in picked:
        if p["item"]["session"] not in sids:
            sids.append(p["item"]["session"])
    missing = [s for s in sids if not store_file(work, info, session_path(s))]
    if missing and not args.read:
        print(
            json.dumps(
                {
                    "ok": True,
                    "backfill": True,
                    "ready": False,
                    "read": [session_path(s) for s in missing],
                    "next": "read these session documents from the store into the store copy, then run "
                    "`backfill --work W --read` (a document the store does not hold is skipped)",
                },
                indent=1,
            )
        )
        return 0
    skipped.update(no_document=0, no_key=0)
    chosen, docs = [], {}
    for p in picked:
        if len(chosen) >= BACKFILL_ITEMS_MAX:
            break
        it = p["item"]
        if it["session"] not in docs:
            path = store_file(work, info, session_path(it["session"]))
            docs[it["session"]] = load_json(path) if path else None
        doc = docs[it["session"]]
        if doc is None:
            skipped["no_document"] += 1
        elif doc.get("cards"):
            skipped["carded"] += 1
        elif not stored_key_and_stem(doc, it["type"]):
            skipped["no_key"] += 1
        else:
            chosen.append(p)
    if not chosen:
        return nothing("nothing_eligible", skipped=skipped)
    folder = backfill_path(work)
    if os.path.isdir(folder):
        shutil.rmtree(folder)  # a new selection: nothing of an earlier one is kept
    os.makedirs(os.path.join(folder, "sources"))
    bpt = bp_topics(st)
    items = []
    for k, p in enumerate(chosen, 1):
        it = p["item"]
        src = os.path.join("sources", "%s.md" % it["session"])
        if not os.path.isfile(os.path.join(folder, src)):
            with open(os.path.join(folder, src), "w", encoding="utf-8") as fh:
                fh.write(str(docs[it["session"]].get("transcript") or ""))
        tid = it["topic"]
        items.append(
            {
                "id": "B%02d" % k,
                "session": it["session"],
                "date": it["date"],
                "type": it["type"],
                "topic": tid,
                "label": (bpt.get(tid) or st["topics"].get(tid) or {}).get("label"),
                "subtopic": it["subtopic"],
                "stem": it["stem"],
                "why": p["why"],
                "gap": p["gap"],
                "source": src,
            }
        )
    caps = backfill_card_caps(st)
    cfg = st["config"]
    plan = {
        "kind": "card_backfill",
        "made": iso(today),
        **guideline_context(st),
        "lab_units": cfg["lab_units"],
        "blood_gas_units": cfg["blood_gas_units"],
        "card_caps": caps,
        "max_cards": BACKFILL_CARDS_MAX[usage_mode(cfg)],
        "card_facts": card_facts_for_author(st, past=True),
        "items": items,
        "work": os.path.abspath(work),  # for the author's check: `backfill --work <work> --lint`
        "write": os.path.abspath(os.path.join(folder, BACKFILL_KIT)),
        "evidence": os.path.abspath(os.path.join(folder, BACKFILL_EVIDENCE)),
    }
    save_json(plan, os.path.join(folder, PLAN_FILE))
    print(
        json.dumps(
            {
                "ok": True,
                "backfill": True,
                "ready": True,
                "items": len(items),
                "rounds": len({i["session"] for i in items}),
                "max_cards": plan["max_cards"],
                "skipped": skipped,
                "plan": os.path.abspath(os.path.join(folder, PLAN_FILE)),
                "kit": plan["write"],
                "evidence": plan["evidence"],
            },
            indent=1,
        )
    )
    return 0


def _kit_and_evidence(work, need=True):
    """The backfill's kit and the checker's evidence, as written; stops when either is missing or
    empty (`need` false: an empty kit is no kit, and needs no evidence)."""

    def text(name):
        path = backfill_path(work, name)
        return read_text(path) if os.path.isfile(path) else ""

    kit = text(BACKFILL_KIT)
    if not kit.strip():
        if not need:
            return "", ""
        die(
            "%s is missing or empty: start the author (references/author_backfill.md) first"
            % BACKFILL_KIT
        )
    evidence = text(BACKFILL_EVIDENCE)
    if not evidence.strip():
        die(
            "%s is missing or empty: start the checker on %s first"
            % (BACKFILL_EVIDENCE, BACKFILL_KIT)
        )
    return kit, evidence


def _recheck(cards, evidence, revised):
    """Prints `recheck` and returns True when the verdicts of the cards that can be released (a
    card left out by the lint, or on a fact the learner has, needs none) send the checker back."""
    checks = card_checks([c for c in cards if not c["_flaws"] and not c.get("_repeat")], evidence)
    if not cards_need_recheck(checks) or revised:
        return False
    print(
        json.dumps(
            {
                "ok": True,
                "released": False,
                "recheck": [BACKFILL_EVIDENCE],
                "cards": {
                    k: checks[k]
                    for k in (
                        "cards",
                        "verified",
                        "dropped",
                        "missing",
                        "out_of_form",
                        "untried",
                        "unreached",
                    )
                },
                "next": "start the checker once more with the same prompt, then run finish-backfill "
                "again with --revised",
            },
            indent=1,
        )
    )
    return True


def _release_warnings(problems, counts, twice):
    warnings = []
    if problems:
        warnings.append(
            "%d problem(s) in %s (rule 13): those cards were left out"
            % (len(problems), BACKFILL_KIT)
        )
    if counts["dropped"] or counts["unchecked"]:
        warnings.append(
            "%d card(s) not released: dropped by the source check or without a verdict"
            % (counts["dropped"] + counts["unchecked"])
        )
    if counts.get("second_reading"):
        warnings.append(
            "%d card(s) on a dose, a threshold or another figure wait for a second helper to read it "
            "in its source, with the next round" % counts["second_reading"]
        )
    if twice:
        warnings.append(
            "%d card(s) were not released: their fact key is on a card released earlier in this "
            "backfill; the first was kept (one fact key, one card: references/standards_cards.md, "
            "rule 13)" % twice
        )
    return warnings


def _read_twice(st, sid, released, counts, today):
    """(the cards that may go, the counts): one on a figure waits for a second reader (#773)."""
    released, held = hold_unread(st, sid, released, lambda c: False, today, again=False)
    return released, dict(counts, second_reading=held, released=len(released)) if held else counts


def _send_cards(work, info, st, sid, released, deck, today, out):
    """The released cards into `card_facts`, the Anki file and, for a page store, the deck."""
    note_card_facts(st, sid, released)
    note_card_sources(
        st, released, None, today
    )  # a card resting on a guideline is suspended if it changes (#108)
    if released:
        os.makedirs(os.path.join(work, ANKI_DIR), exist_ok=True)
        anki = os.path.abspath(os.path.join(work, ANKI_DIR, ANKI_FILE % sid))
        with open(anki, "w", encoding="utf-8", newline="") as fh:
            fh.write(anki_text(released))
        out["anki"] = anki
        if store_kind(info) == "page":
            sent = write_deck(work, info, st, sid, released, deck, today)
            if sent is not None:
                out["deck"] = sent


def cmd_finish_backfill(args):
    """Release the backfill's verified cards: the fact-key index, the ledger's `card_backfill`,
    the Anki file and, for a page store, the deck's files (`--deck` as at the close). A plan of
    the fact-gap pass (`backfill --gaps`, #205) is finished by finish_fact_gaps."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    refuse_newer(st, work)
    if caps_off(backfill_card_caps(st)):
        die("flashcards are off in the learner's settings: no cards from past rounds")
    plan_path = backfill_path(work, PLAN_FILE)
    plan = load_json(plan_path) if os.path.isfile(plan_path) else None
    if (plan or {}).get("kind") == FACT_GAPS_KIND:
        return finish_fact_gaps(args, today, work, info, st, plan)
    made = st.get("card_backfill")
    # once per learner: only this job may run it again (the same result); another job, one that
    # ran on an older read of the store and is applied again on the new one, adds nothing
    if isinstance(made, dict) and made.get("job") != info.get("job"):
        die(
            "cards from past rounds were made on %s already: running it again adds nothing"
            % made.get("date")
        )
    if plan is None:
        die("no backfill plan in %s: run `backfill --work %s` first" % (backfill_path(work), work))
    kit, evidence = _kit_and_evidence(work)
    deck = deck_input(args.deck)
    cards, problems = backfill_lint(kit, plan, card_fact_keys(st, exclude=BACKFILL_ID))
    if _recheck(cards, evidence, args.revised):
        return 0
    # the caps of the usage mode in force now (the settings may have changed since `backfill`)
    most = BACKFILL_CARDS_MAX[usage_mode(st["config"])]
    if isinstance(plan.get("max_cards"), int):
        most = min(most, plan["max_cards"])
    released, counts, twice = backfill_release(
        cards, evidence, plan, today, caps=backfill_card_caps(st), most=most
    )
    if store_kind(info) == "page" and released and deck is None:
        die(
            "a page store sends the cards to the deck: pass --deck as at the close (references/deck.md §2)"
        )
    released, counts = _read_twice(st, BACKFILL_ID, released, counts, today)
    warnings = _release_warnings(problems, counts, twice)
    st["card_backfill"] = {
        "date": iso(today),
        "items": len(plan.get("items") or []),
        "cards": len(released),
        "job": info.get("job"),
    }
    out = {"ok": True, "released": True, "cards": counts}
    _send_cards(work, info, st, BACKFILL_ID, released, deck, today, out)
    if warnings:
        out["warnings"] = warnings
    # the prepared round stays: a card it holds on a fact now carded is not released at its save
    take_network(work, info, st, today, "backfill")  # the helpers' fetches (#670)
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL, indent=1)


# ---- the fact-gap pass (#205): open gaps that are fact-only become cards, once per ledger
#
# With facts going to cards (config.spacing.fact_misses_to_cards, #196) a miss that is only about
# a fact no longer opens a gap's retest; a ledger kept before it still holds such gaps. Once, with
# flashcards on and that switch on, `backfill --gaps` takes the open gaps that are fact-only by
# their coding (fact_only_gaps: strict, an uncoded or mixed gap stays open), and the items behind
# them go through the backfill's route: the author writes statement cards (author_backfill.md),
# the checker checks them, and `finish-backfill` releases the verified ones (marked with the gap
# they take over, queued first) and closes each gap whose every missed item is now carried by a
# card (`resolved`, `closed_by` "cards"); a gap whose round released a card from it already is
# carried as it is. The ledger keeps `fact_gap_pass` (the gaps closed), never run again; the
# next `close` prints the list once (fact_gaps_to_show), so no gap disappears unseen.

FACT_GAPS_ID = "backfill-gaps"  # its "round" in card_facts, the deck's index and the Anki file
FACT_GAPS_KIND = "fact_gaps"  # the plan's `kind`
FACT_GAPS_REASON = "carried by cards"


def fact_gap_items(st, g):
    """The recorded items behind open gap `g`, oldest round first, each (session entry, index,
    item): on its topic (and its sub-topic where both name one), in the rounds from the day the
    gap opened to the day it was last written."""
    since = str(g.get("opened") or g.get("date") or "")
    until = str(g.get("date") or since)
    out = []
    if not since:
        return out
    for s in st["previous"] + st["sessions"]:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        if not since <= str(s.get("date") or "") <= until:
            continue
        for n, it in enumerate(s.get("items") or []):
            if (
                isinstance(it, dict)
                and it.get("topic") == g.get("topic")
                and (
                    not g.get("subtopic")
                    or not it.get("subtopic")
                    or it["subtopic"] == g["subtopic"]
                )
            ):
                out.append((s, n, it))
    return out


def fact_only_gaps(st):
    """The open gaps that are fact-only by their coding, oldest first, each (gap, [(session entry,
    index, item) of the items behind it with a miss]). Strict: the examiner wrote it from graded
    items alone (source `graded` only: no confident error, transfer, deck card or the learner's
    own report), on a topic still in play; every item behind it (fact_gap_items) is coded, none a
    basis question, every error a fact miss (knowledge: missing, numeric, outdated; fact_miss_kind,
    #196), the main decision right or wrong, as a round's fact-only miss opens no gap (#228). An
    uncoded or mixed gap is not one."""
    live, bpt = bp_live_topics(st), bp_topics(st)
    out = []
    for g in st["gaps"]:
        if not isinstance(g, dict) or not g.get("id") or not isinstance(g.get("topic"), str):
            continue
        if g.get("source") != ["graded"] or g.get("self") or g.get("fact"):
            continue
        tid = g["topic"]
        t = st["topics"].get(tid)
        if t is None or t.get("stopped") or (tid in bpt and tid not in live):
            continue
        behind = fact_gap_items(st, g)
        items = [it for _, _, it in behind]
        if not items or any(it.get("basis") is True for it in items):
            continue
        if fact_miss_kind(items) is None:
            continue
        out.append((g, [x for x in behind if ((x[2].get("coding") or {}).get("errors"))]))
    return sorted(out, key=lambda x: (str(x[0].get("opened") or x[0].get("date")), x[0]["id"]))


def fact_gap_pass_off(st):
    """Why the fact-gap pass does not run for ledger `st`: "flashcards_off", "fact_misses_off"
    (the switch of #196), "done" (it ran); None when it may."""
    if caps_off(backfill_card_caps(st)):
        return "flashcards_off"
    if not spacing_policy(st).fact_misses_to_cards:
        return "fact_misses_off"
    if isinstance(st.get("fact_gap_pass"), dict):
        return "done"
    return None


def fact_gap_pass_waiting(st):
    """How many open gaps the fact-gap pass would take, when it may run and has any (`close`
    prints it, so the assistant runs the pass after the round); else 0."""
    if fact_gap_pass_off(st):
        return 0
    probe = {
        "gaps": [dict(g) for g in st["gaps"] if isinstance(g, dict)],
        "resolved": st["resolved"],
    }
    number_gaps(probe)  # a gap without an id yet counts; the ledger is not changed here
    return len(fact_only_gaps(dict(st, gaps=probe["gaps"])))


def fact_gaps_to_show(st, sid):
    """The gaps the fact-gap pass closed, for round `sid`'s close: once, at the first close after
    the pass (the same close run again shows them again); None otherwise. Marks them shown."""
    m = st.get("fact_gap_pass")
    if not isinstance(m, dict) or not m.get("closed") or m.get("shown") not in (None, sid):
        return None
    m["shown"] = sid
    gaps = [
        {k: g.get(k) for k in ("id", "topic", "label", "gap")}
        for g in m["closed"]
        if isinstance(g, dict)
    ]
    if len(gaps) == 1:
        say = (
            "1 open gap about a fact alone was closed: it is now carried by flashcards in your "
            "deck and no longer comes back as a retest"
        )
    else:
        say = (
            "%d open gaps about facts alone were closed: they are now carried by flashcards in "
            "your deck and no longer come back as retests" % len(gaps)
        )
    return {"gaps": gaps, "say": say}


def _fact_gaps_select(args, today, work, info, st):
    """`backfill --gaps`: the plan of the fact-gap pass."""

    def nothing(why, **more):
        print(json.dumps(dict({"ok": True, "backfill": False, "why": why}, **more), indent=1))

    off = fact_gap_pass_off(st)
    if off:
        return nothing(off, **({"date": st["fact_gap_pass"].get("date")} if off == "done" else {}))
    if backfill_under_way(work):
        die(
            "a round is under way in this work folder: run the backfill in a job of its own (`open`)"
        )
    number_gaps(st)
    found = fact_only_gaps(st)
    if not found:
        return nothing("nothing_eligible")
    sids = []
    for _, missed in found:
        for s, _, _ in missed:
            if s["id"] not in sids:
                sids.append(s["id"])
    missing = [s for s in sids if not store_file(work, info, session_path(s))]
    if missing and not args.read:
        print(
            json.dumps(
                {
                    "ok": True,
                    "backfill": True,
                    "ready": False,
                    "read": [session_path(s) for s in missing],
                    "next": "read these session documents from the store into the store copy, then run "
                    "`backfill --work W --gaps --read` (a document the store does not hold is skipped)",
                },
                indent=1,
            )
        )
        return 0
    docs = {}
    for sid in sids:
        path = store_file(work, info, session_path(sid))
        docs[sid] = load_json(path) if path else None
    skipped = dict.fromkeys(("no_document", "no_key", "over_cap"), 0)
    gaps, chosen = [], []
    for g, missed in found:
        mine, ok = [], True
        for s, n, it in missed:
            doc = docs.get(s["id"])
            typ = "case" if is_case(it) else it.get("type")
            if doc is None:
                skipped["no_document"] += 1
                ok = False
            elif any(
                isinstance(c, dict) and c.get("from_gap") and c.get("topic") == g["topic"]
                for c in doc.get("cards") or []
            ):
                continue  # its round released a card from this miss: carried already
            elif not stored_key_and_stem(doc, typ):
                skipped["no_key"] += 1
                ok = False
            else:
                mine.append((s, n, it, typ))
        if not ok:
            continue
        if len(chosen) + len(mine) > BACKFILL_ITEMS_MAX:
            skipped["over_cap"] += 1
            continue
        gaps.append((g, mine))
        chosen += [(g, x) for x in mine]
    if not gaps:  # fact-only gaps, none of which can be carried: the pass is over all the same
        st["fact_gap_pass"] = {
            "date": iso(today),
            "job": info.get("job"),
            "cards": 0,
            "closed": [],
            "kept": len(found),
            "shown": None,
        }
        out = {"ok": True, "backfill": False, "why": "nothing_eligible", "skipped": skipped}
        take_network(work, info, st, today, "backfill")  # the helpers' fetches (#670)
        commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL, indent=1)
        return 0
    folder = backfill_path(work)
    if os.path.isdir(folder):
        shutil.rmtree(folder)  # a new selection: nothing of an earlier one is kept
    os.makedirs(os.path.join(folder, "sources"))
    bpt = bp_topics(st)
    items, ids = [], {}
    for k, (g, (s, _n, it, typ)) in enumerate(chosen, 1):
        src = os.path.join("sources", "%s.md" % s["id"])
        if not os.path.isfile(os.path.join(folder, src)):
            with open(os.path.join(folder, src), "w", encoding="utf-8") as fh:
                fh.write(str(docs[s["id"]].get("transcript") or ""))
        tid = it.get("topic")
        iid = "B%02d" % k
        ids.setdefault(g["id"], []).append(iid)
        items.append(
            {
                "id": iid,
                "session": s["id"],
                "date": str(s.get("date") or ""),
                "type": typ,
                "topic": tid,
                "label": (bpt.get(tid) or st["topics"].get(tid) or {}).get("label"),
                "subtopic": it.get("subtopic"),
                "stem": it.get("stem") or it.get("stem_summary"),
                "why": "gap",
                "gap": g.get("gap"),
                "gap_id": g["id"],
                "source": src,
            }
        )
    cfg = st["config"]
    plan = {
        "kind": FACT_GAPS_KIND,
        "made": iso(today),
        **guideline_context(st),
        "lab_units": cfg["lab_units"],
        "blood_gas_units": cfg["blood_gas_units"],
        "card_caps": backfill_card_caps(st),
        "max_cards": BACKFILL_CARDS_MAX[usage_mode(cfg)],
        "card_facts": card_facts_for_author(st, past=True),
        "items": items,
        # the gaps the pass may close, as they stood: one is closed only while it is still so
        "gaps": [
            {
                "id": g["id"],
                "topic": g["topic"],
                "date": g.get("date"),
                "items": ids.get(g["id"], []),
            }
            for g, _ in gaps
        ],
        "found": len(found),
        "work": os.path.abspath(work),  # for the author's check: `backfill --work <work> --lint`
        "write": os.path.abspath(os.path.join(folder, BACKFILL_KIT)),
        "evidence": os.path.abspath(os.path.join(folder, BACKFILL_EVIDENCE)),
    }
    save_json(plan, os.path.join(folder, PLAN_FILE))
    print(
        json.dumps(
            {
                "ok": True,
                "backfill": True,
                "ready": True,
                "gaps": len(gaps),
                "items": len(items),
                "rounds": len({i["session"] for i in items}),
                "max_cards": plan["max_cards"],
                "skipped": skipped,
                "author": bool(items),
                "plan": os.path.abspath(os.path.join(folder, PLAN_FILE)),
                "kit": plan["write"],
                "evidence": plan["evidence"],
            },
            indent=1,
        )
    )
    return 0


def _reopen_own(st, made):
    """Run again in the job that made it: the gaps this job's pass closed are open again, as
    they were, so that the pass gives the same result."""
    back = {g["id"]: g for g in made.get("closed") or [] if isinstance(g, dict) and g.get("id")}
    st["resolved"] = [
        r for r in st["resolved"] if not (r.get("closed_by") == "cards" and r.get("id") in back)
    ]
    for gid, g in back.items():
        if not any(x.get("id") == gid for x in st["gaps"]):
            st["gaps"].append({k: v for k, v in g.items() if k != "label"})


def finish_fact_gaps(args, today, work, info, st, plan):
    """`finish-backfill` on a plan of the fact-gap pass: release the verified cards (marked with
    the gap each takes over), close the gaps they carry, keep `fact_gap_pass`."""
    off = fact_gap_pass_off(st)
    made = st.get("fact_gap_pass")
    if off == "done" and made.get("job") == info.get("job"):
        _reopen_own(st, made)
    elif off == "done":
        die("the fact-gap pass ran on %s already: running it again adds nothing" % made.get("date"))
    elif off:
        die(
            "the fact-gap pass needs flashcards on and fact misses going to cards "
            "(config.spacing.fact_misses_to_cards)"
        )
    number_gaps(st)
    kit, evidence = _kit_and_evidence(work, need=bool(plan.get("items")))
    deck = deck_input(args.deck)
    cards, problems = backfill_lint(kit, plan, card_fact_keys(st, exclude=FACT_GAPS_ID))
    if _recheck(cards, evidence, args.revised):
        return 0
    most = BACKFILL_CARDS_MAX[usage_mode(st["config"])]
    if isinstance(plan.get("max_cards"), int):
        most = min(most, plan["max_cards"])
    released, counts, twice = backfill_release(
        cards, evidence, plan, today, caps=backfill_card_caps(st), most=most
    )
    if store_kind(info) == "page" and released and deck is None:
        die(
            "a page store sends the cards to the deck: pass --deck as at the close (references/deck.md §2)"
        )
    released, counts = _read_twice(st, FACT_GAPS_ID, released, counts, today)
    # a gap closes when it is still open as the plan saw it, still fact-only, and every item the
    # plan gave for it has a card released now
    carded = {}
    by_fact = {c["fact"]: c["item"] for c in cards if c.get("fact")}
    for c in released:
        carded[by_fact.get(c["fact"])] = True
    still = {g["id"]: g for g, _ in fact_only_gaps(st)}
    bpt = bp_topics(st)
    closed = []
    for pg in plan.get("gaps") or []:
        g = still.get(pg.get("id"))
        if g is None or g.get("date") != pg.get("date"):
            continue
        if not all(carded.get(i) for i in pg.get("items") or []):
            continue
        st["gaps"].remove(g)
        st["resolved"].append(closed_gap(g, iso(today), closed_by="cards", reason=FACT_GAPS_REASON))
        label = (bpt.get(g["topic"]) or st["topics"].get(g["topic"]) or {}).get("label")
        closed.append(dict(g, label=label))
    st["fact_gap_pass"] = {
        "date": iso(today),
        "job": info.get("job"),
        "cards": len(released),
        "closed": closed,
        "kept": int(plan.get("found") or len(plan.get("gaps") or [])) - len(closed),
        "shown": None,
    }
    warnings = _release_warnings(problems, counts, twice)
    kept = len(plan.get("gaps") or []) - len(closed)
    if kept:
        warnings.append(
            "%d gap(s) stay open: not every item behind them has a card released now" % kept
        )
    out = {"ok": True, "released": True, "cards": counts, "gaps_closed": len(closed)}
    _send_cards(work, info, st, FACT_GAPS_ID, released, deck, today, out)
    if warnings:
        out["warnings"] = warnings
    take_network(work, info, st, today, "backfill")  # the helpers' fetches (#670)
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL, indent=1)
