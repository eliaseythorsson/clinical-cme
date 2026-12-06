# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Cards from past rounds (#110)."""

import json
import os
import shutil

from .blueprint import bp_live_topics, bp_topics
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
from .store import NEUTRAL, commit, store_kind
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
    """{heading in lower case: its text} of a session document's transcript (`### ` headings)."""
    out, key = {}, None
    for line in str(text or "").splitlines():
        if line.startswith("### "):
            key = line[4:].strip().lower()
            out[key] = []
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
        v = card_verdict(evidence, c["fact"])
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
            "from_gap": False,
            "gap": None,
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
    rounds' transcripts into W/backfill/; `--lint`: the author's check of the kit it wrote."""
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
        "card_facts": card_facts_for_author(st),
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


def cmd_finish_backfill(args):
    """Release the backfill's verified cards: the fact-key index, the ledger's `card_backfill`,
    the Anki file and, for a page store, the deck's files (`--deck` as at the close)."""
    today = today_from(args)
    work, info = job(args)
    st, _ = current_ledger(work, info)
    refuse_newer(st, work)
    if caps_off(backfill_card_caps(st)):
        die("flashcards are off in the learner's settings: no cards from past rounds")
    made = st.get("card_backfill")
    # once per learner: only this job may run it again (the same result); another job, one that
    # ran on an older read of the store and is applied again on the new one, adds nothing
    if isinstance(made, dict) and made.get("job") != info.get("job"):
        die(
            "cards from past rounds were made on %s already: running it again adds nothing"
            % made.get("date")
        )
    plan_path = backfill_path(work, PLAN_FILE)
    if not os.path.isfile(plan_path):
        die("no backfill plan in %s: run `backfill --work %s` first" % (backfill_path(work), work))
    plan = load_json(plan_path)
    kit = (
        read_text(backfill_path(work, BACKFILL_KIT))
        if os.path.isfile(backfill_path(work, BACKFILL_KIT))
        else ""
    )
    if not kit.strip():
        die(
            "%s is missing or empty: start the author (references/author_backfill.md) first"
            % BACKFILL_KIT
        )
    evidence = (
        read_text(backfill_path(work, BACKFILL_EVIDENCE))
        if os.path.isfile(backfill_path(work, BACKFILL_EVIDENCE))
        else ""
    )
    if not evidence.strip():
        die(
            "%s is missing or empty: start the checker on %s first"
            % (BACKFILL_EVIDENCE, BACKFILL_KIT)
        )
    deck = deck_input(args.deck)
    cards, problems = backfill_lint(kit, plan, card_fact_keys(st, exclude=BACKFILL_ID))
    # the verdicts that matter: those of the cards that can be released (a card left out by the
    # lint, or on a fact the learner has, needs none)
    checks = card_checks([c for c in cards if not c["_flaws"] and not c.get("_repeat")], evidence)
    if cards_need_recheck(checks) and not args.revised:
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
        return 0
    # the caps of the usage mode in force now (the settings may have changed since `backfill`)
    most = BACKFILL_CARDS_MAX[usage_mode(st["config"])]
    if isinstance(plan.get("max_cards"), int):
        most = min(most, plan["max_cards"])
    released, counts, twice = backfill_release(
        cards, evidence, plan, today, caps=backfill_card_caps(st), most=most
    )
    page = store_kind(info) == "page"
    if page and released and deck is None:
        die(
            "a page store sends the cards to the deck: pass --deck as at the close (references/deck.md §2)"
        )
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
    if twice:
        warnings.append(
            "%d card(s) were not released: their fact key is on a card released earlier in this "
            "backfill; the first was kept (one fact key, one card: references/standards_cards.md, "
            "rule 13)" % twice
        )
    note_card_facts(st, BACKFILL_ID, released)
    note_card_sources(
        st, released, None, today
    )  # a card resting on a guideline is suspended if it changes (#108)
    st["card_backfill"] = {
        "date": iso(today),
        "items": len(plan.get("items") or []),
        "cards": len(released),
        "job": info.get("job"),
    }
    out = {"ok": True, "released": True, "cards": counts}
    if released:
        os.makedirs(os.path.join(work, ANKI_DIR), exist_ok=True)
        anki = os.path.abspath(os.path.join(work, ANKI_DIR, ANKI_FILE % BACKFILL_ID))
        with open(anki, "w", encoding="utf-8", newline="") as fh:
            fh.write(anki_text(released))
        out["anki"] = anki
        if page:
            sent = write_deck(work, info, st, BACKFILL_ID, released, deck, today)
            if sent is not None:
                out["deck"] = sent
    if warnings:
        out["warnings"] = warnings
    # the prepared round stays: a card it holds on a fact now carded is not released at its save
    commit(work, info, lambda: dict(out, gen=st["gen"]), st, today, NEUTRAL, indent=1)
