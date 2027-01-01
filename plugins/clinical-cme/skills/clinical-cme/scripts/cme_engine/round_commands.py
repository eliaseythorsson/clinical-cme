# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The round's commands: answer, save, close."""

import contextlib
import copy
import json
import os
import re
import sys

from .asides import Asides
from .backfill import fact_gap_pass_waiting, fact_gaps_to_show
from .bank_own import bank_leave, bank_send, bank_settle
from .bank_place import BANK_OUT, own_bank
from .bank_start import bank_move_learner, bank_moved_say, bank_new, signing_start
from .blueprint import bp_topics, topic_domain
from .cards import (
    CARD_RE,
    anki_text,
    card_files,
    cards_limited,
    cards_lost,
    cards_lost_say,
    cards_second_reading,
    cards_without_claims,
    deck_feedback,
    deck_hold_pulls,
    deck_input,
    deck_ledger,
    deck_nothing_sent,
    deck_owe,
    deck_owed,
    deck_parts,
    deck_parts_cards,
    deck_rewritten,
    deck_suspend_owed,
    not_held_at_close,
    note_card_facts,
    note_card_sources,
    note_cards_to_sign,
    note_deck_deleted,
    note_not_held,
    note_reworded,
    refresh_signing,
    release_cards,
    requested_at_close,
    signing_lacks,
    waiting_at_save,
    write_deck,
)
from .claims_checks import checks_key_claims
from .claims_disputes import claims_misused, faults_said, links_at_close
from .claims_signing import (
    SIGNING_SETUP,
    cards_unsigned_at_close,
    cards_waiting_at_close,
    cards_wording_at_close,
    signing_reminded,
    signing_reminder_due,
    to_sign_at_close,
    unsigned_cards,
)
from .claims_used import form_search_ms, live_claims, unnamed_sources
from .claims_wanted import count_wanted, vain_subjects
from .clock import (
    answer_blocks,
    answer_depth,
    answer_siblings,
    measured_time,
    part_keys,
    read_times,
    round_prep_cost,
    round_usage,
    stamp,
    stamp_time,
    stamped,
)
from .concept import concept_given
from .constants import (
    CLAIMS_SUBMISSION_FILE,
    DISPUTE_FAULTS,
    DISPUTE_OUTCOMES,
    EVIDENCE_PAPERS,
    LISTEN_PICKS_FILE,
    PAPER_KINDS_LEADING,
    STOP_SCORE,
)
from .draft import (
    ASIDE_BLOCK_START,
    DRAFT_FILES,
    DRAFT_SENT,
    LEFTOVER_RE,
    case_seen,
    pieces_sent,
)
from .evidence import (
    PAPER_FIELDS,
    leading_journal,
    merge_papers,
    paper_criterion,
    paper_file_name,
    paper_link,
    paper_ref,
    papers_line,
    papers_to_show,
    read_papers,
    write_papers,
)
from .feedback_text import (
    REPEATS_WARNED,
    feedback_parts,
    feedback_words,
    repeated_sentences,
    unresolved_points,
)
from .forms import FORM_KEY, round_from_form, write_grading_form
from .hidden_retests import brought_back, put_away
from .keys import fill_round_from_keys, key_headers
from .layout import deck_home, session_path
from .lint import (
    KIT_HOOD,
    VERIFY_MARK_RE,
    graded_paragraphs,
    hood_parts,
    internal_terms,
    is_hood_block,
    parse_blocks,
    pointers_back,
)
from .listen import note_cases
from .network import suggest_network, take_network
from .prepared import (
    claim_names,
    claims_held,
    claims_lost,
    close_submission,
    names_held,
    round_claims,
    round_claims_used,
    round_paper_notes,
    round_submission,
    settled_by,
    settled_web,
)
from .record import (
    dispute_fault,
    dispute_won,
    keep_gaps_of_held,
    learner_changes_md,
    record_round,
    reflect_round,
    report,
    round_from_entry,
)
from .round_text import (
    assemble_part_a,
    figure_links,
    key_id,
    listening_picks,
    reading_pointers,
    session_doc_a,
)
from .rubric import demand_counts, elements_aside
from .scheduling import subtopic_problems
from .signatures import (
    SIGNING_SETTLED,
    own_signing,
    signing_answers,
    signing_blocked,
    signing_here,
    signing_keep,
    signing_settled,
    signing_state,
)
from .spacing import spacing_policy
from .store import ROUND, commit
from .testing import testing_cards, testing_listening
from .themed_blocks import block_end, time_hint
from .usage import (
    apply_prefs,
    claims_first,
    figures_status,
    listening_status,
    podcast_sources,
    signed_only,
)
from .utilities import (
    WORK_FILE,
    CmeError,
    die,
    is_case,
    iso,
    load_json,
    load_json_arg,
    parse_date,
    read_text,
    repeat_write,
    save_json,
    save_text,
    today_from,
)
from .websites import websites_offer
from .work import (
    ANKI_DIR,
    ANKI_FILE,
    ANSWER_MARK_RE,
    ANSWERS_FILE,
    CLOSE_FROM_FILE,
    EVIDENCE_FOR,
    FEEDBACK_FILE,
    FEEDBACK_QUESTIONS_FILE,
    KIT_FOR,
    PART_A_FILE,
    PART_B_FILE,
    PLAN_FILE,
    RECORD_FILE,
    REFLECTION_FILE,
    REFLECTION_HEADING_RE,
    ROUND_FILE,
    SEALED_FILES,
    STAGE2_FILE,
    TIMES_FILE,
    current_ledger,
    has_session,
    in_work,
    job,
    refuse_newer,
    store_file,
    store_kind,
    work_info,
)

# ---------------------------------------------------------------- the round's commands: answer, save, close


def shingles(text, n=3):
    words = re.findall(r"[a-z0-9\u00c0-\u024f]+(?:[.,/-][a-z0-9]+)*", (text or "").lower())
    return {tuple(words[i : i + n]) for i in range(max(1, len(words) - n + 1))} if words else set()


def block_share(block, sent):
    """The share of a prepared block's three-word runs that are in the feedback as sent, to two
    places (1.0 for a block with none: nothing to compare)."""
    mine = shingles(VERIFY_MARK_RE.sub("", block))
    if not mine:
        return 1.0
    return round(len(mine & sent) / float(len(mine)), 2)


def block_use(block, sent):
    """How a prepared block reached the feedback as sent: "as_prepared", "changed" or "discarded",
    by its share (block_share)."""
    share = block_share(block, sent)
    return "as_prepared" if share >= 0.9 else "changed" if share >= 0.2 else "discarded"


def prepared_feedback(work, warnings):
    """What `save` records in the session document of the prepared text: the blocks each draft
    offered, sorted by how they reached the feedback as sent, and `teaching`, how many of those
    offered are teaching blocks (claims first), so that the finished blocks used as prepared can be
    read apart, and `shares`, each block's share as a number (block_share, #706). None when no draft
    was made."""
    out = {"offered": 0, "as_prepared": [], "changed": [], "discarded": [], "shares": {}}
    any_draft = False
    for name, sent_name in DRAFT_SENT.items():
        dp = in_work(work, name)
        if not dp:
            continue
        any_draft = True
        sp = in_work(work, sent_name)
        if name == DRAFT_FILES["questions"] and not sp:
            sp = in_work(work, FEEDBACK_FILE)
        sent = shingles(read_text(sp)) if sp else set()
        for bid, text in parse_blocks(read_text(dp), name)[0].items():
            out["offered"] += 1
            out["shares"][bid] = block_share(text, sent)
            out[block_use(text, sent)].append(bid)
            if bid.endswith(" teach"):  # written from, never sent as it stands (#553)
                out["teaching"] = out.get("teaching", 0) + 1
    if not any_draft:
        if any(
            parse_blocks(read_text(p))[0] for p in (in_work(work, k) for k in KIT_FOR.values()) if p
        ):
            warnings.append(
                "the kits hold prepared blocks but no draft was made: mark the grading form, run "
                "`draft`, and write the feedback from it (grading.md section 2)"
            )
        return None
    return out


def prepared_words(work, adapted):
    """How much of the text prepared for the feedback was sent (issue #718): {kind of block:
    {"blocks", "words", "offered", "sent"}} over the kits, a card apart. `offered`: blocks a draft
    held; `sent`: the words of those, each by its share in the feedback as sent (block_share), so
    an estimate. None without a draft (`adapted`) or without blocks."""
    out = {}
    for path in (in_work(work, k) for k in KIT_FOR.values()) if adapted else ():
        for bid, text in parse_blocks(CARD_RE.sub("", read_text(path)))[0].items() if path else ():
            words, share = len(text.split()), adapted["shares"].get(bid)
            row = out.setdefault(
                bid.split()[-1], {"blocks": 0, "words": 0, "offered": 0, "sent": 0}
            )
            row["blocks"] += 1
            row["words"] += words
            if share is not None:
                row["offered"] += 1
                row["sent"] += int(round(words * share))
    return out or None


def flagged_blocks(draft):
    """The ids of the blocks of a draft that stand under a `check` line, and of those the ones that name
    what was set aside (#938)."""
    flagged, aside, above = set(), set(), []
    for line in (draft or "").splitlines():
        if line.startswith("<!-- block: "):
            bid = line[len("<!-- block: ") :].split(" -->")[0]
            flagged |= {bid} if any(x.startswith("<!-- check:") for x in above) else set()
            aside |= {bid} if any(x.startswith(ASIDE_BLOCK_START) for x in above) else set()
        if not line.startswith(("<!-- check", "<!-- repeat", "[live:")) and line.strip():
            above = []
        else:
            above.append(line)
    return flagged, aside


def sent_whole(block, sent):
    """Whether a prepared block is in the feedback as sent word for word."""
    return " ".join(VERIFY_MARK_RE.sub("", block).split()) in " ".join((sent or "").split())


def _flagged_sent(work, warnings):
    """Warn of a block that names what was set aside and went out as prepared (#938)."""
    for name, sent_name in DRAFT_SENT.items():
        dp, sp = in_work(work, name), in_work(work, sent_name)
        if not dp or not sp:
            continue
        draft, sent = read_text(dp), read_text(sp)
        aside = flagged_blocks(draft)[1]
        out = [
            b for b, t in parse_blocks(draft, name)[0].items() if b in aside and sent_whole(t, sent)
        ]
        if out:
            warnings.append(
                "%s: sent as prepared though it names what was set aside (%s): if it asks for that, say so "
                "to the learner in a line of correction" % (sent_name, ", ".join(out))
            )


def under_the_hood_note(work, rnd, warnings=None):
    """What `save` keeps in the session document of the Under the hood note of a round prepared before the
    explanations (#930; theirs: concept.concept_given): {"item", "topic", "title", "text"}, the prepared and
    source-checked text, when the final draft offered it and the final feedback as sent carries it (not left
    out). None otherwise: no note this round, no final draft, or the round ended before its last part."""
    dp, sp = in_work(work, DRAFT_FILES["final"]), in_work(work, FEEDBACK_FILE)
    if not dp or not sp:
        return None
    answered = {
        key_id(it.get("key") or ""): it for it in rnd.get("items") or [] if isinstance(it, dict)
    }
    hood = [
        (b, t)
        for b, t in parse_blocks(read_text(dp), DRAFT_FILES["final"])[0].items()
        if is_hood_block(b) and b.split(" ")[0] in answered
    ]
    if not hood or block_use(hood[0][1], shingles(read_text(sp))) == "discarded":
        return None
    bid, text = hood[0]
    kid = bid.split(" ")[0]
    # the page shows the text that was prepared: one that the examiner changed because of a `check` line, or
    # where something of its item was set aside, may hold what the learner was not to be told (#938)
    changed = not sent_whole(text, read_text(sp))
    if changed and (bid in flagged_blocks(read_text(dp))[0] or elements_aside(answered[kid])):
        if warnings is not None:
            warnings.append(
                "the Under the hood note was changed before it was sent, and is left out of the page's list: "
                "the feedback as sent has it"
            )
        return None
    topic = next(
        (
            it.get("topic")
            for it in rnd.get("items") or []
            if isinstance(it, dict) and key_id(it.get("key") or "") == kid
        ),
        None,
    )
    title, body = hood_parts(text)
    return {"item": kid, "topic": topic, "title": title or KIT_HOOD, "text": body}


def reflection_guide(items, ask_sources, late=False):
    """`_form` of the reflection form. `late`: the round was saved in another conversation, and the learner
    has a claims bank: none of the round's files is here to say what a dispute rests on (#905)."""
    how = [
        "Fill this file in place from the learner's reflection; `close` reads it. Skipped → set "
        "`skipped` true and leave the rest.",
        "`topic_comfort` 1-5 per topic as the learner rated it, `performance` 1-5, `solid` and `gaps` "
        "in the learner's words.",
        "`self_gaps`: each shaky area as a precise gap on a blueprint ID (source self); an ID the "
        "blueprint lacks gets `domain` and `label` too.",
        "`grade_changes`: every dispute settled now, one entry each, also when the grade stands "
        "(`upheld`, `from` = `to`) and when the learner challenged a teaching point rather than a mark "
        "(the item's score as `from` and `to`, the outcome saying who was right), with `fault` unless `upheld`: "
        "was the claim wrong, or the demand made on it (disputes.md); `items` (the item's "
        "new score and coding, matched by `item`, type and topic) only when a score changed. Not for a score "
        "the learner sets: that is `learner_scores`.",
        '`learner_scores` ("record it as 4"), `learner_closed_gaps` ("close that gap") and '
        '`learner_stops` ("I know this, stop bringing it back", with the position note when the '
        "learner gave one): only what the learner said, matched by topic, and by type where the round "
        "has two items on it (disputes.md).",
    ]
    if late:
        how.append(
            "A dispute's `claim`: the round's evidence file is not in this conversation. The session file "
            "(`data/sessions/<id>.json`) holds `claims_held`: the ids of the claims, with the items each is "
            "behind (disputes.md)."
        )
    if ask_sources:
        how.append(
            "`podcast_sources`: the shows the learner named to trust or to avoid, if asked this "
            "round; leave null when none were named."
        )
    how.append(
        'With it, write B.md (session_log.md section 3): "### Discussion (verbatim)", "### Grade '
        'changes" (each dispute, from → to, the reason and the outcome; "None." otherwise), '
        '"### Coded analysis" (from the `coding` of each item in record.json), "### Errata" only '
        "when there are any; `close` adds the reflection above them."
    )
    shapes = {
        "self_gap": {
            "topic": "<blueprint ID>",
            "gap": "…",
            "source": "self",
            "domain": "only for a new ID",
            "label": "only for a new ID",
        },
        "grade_change": {
            "item": "Q2",
            "topic": "<blueprint ID>",
            "from": 3,
            "to": 3.5,
            "outcome": list(DISPUTE_OUTCOMES),
            "fault": list(DISPUTE_FAULTS),
            "claim": "the claim it rests on, if any",
            "demand": "with the demand at fault: the action asked for",
            "limited_by": "and what limits it: a claim's id, or the address of the page read",
        },
        "item": {"item": "case", "type": "case", "topic": "<blueprint ID>", "mastery": 3.5},
        "learner_score": {
            "item": "Q2",
            "type": "mcq",
            "topic": "<blueprint ID>",
            "score": 4,
            "note": "the learner's words",
        },
        "learner_closed_gap": {
            "gap": "<gap ID>, or topic: <blueprint ID>",
            "note": "the learner's words",
        },
        "learner_stop": {
            "item": "Q3",
            "type": "focused",
            "topic": "<blueprint ID>",
            "score": "%d unless the learner named one" % STOP_SCORE,
            "position": {"point": "the one decision point", "text": "the learner's words"},
        },
    }
    if ask_sources:
        shapes["podcast_sources"] = {"trusted": ["show"], "avoid": ["show"]}
    return {"how": how, "round": items, "shapes": shapes}


def reflection_items(work, st):
    """The items the reflection is about: [{"item"?, "type", "topic", "label"}], from the round
    record of this job, otherwise from the unreflected session of the ledger."""
    rec = in_work(work, RECORD_FILE)
    try:
        rnd = load_json(rec) if rec else None
    except CmeError:
        rnd = None
    labels = bp_topics(st)
    out = []
    if rnd and rnd.get("log_id") == st.get("unreflected"):
        for it in rnd.get("items") or []:
            out.append(
                dict(
                    ({"item": it["key"]} if it.get("key") else {}),
                    type=it.get("type"),
                    topic=it.get("topic"),
                    label=it.get("label"),
                )
            )
        return out
    sess = next((s for s in st["sessions"] if s.get("id") == st.get("unreflected")), None)
    for it in (sess or {}).get("items") or []:
        out.append(
            {
                "type": it.get("type"),
                "topic": it.get("topic"),
                "label": (
                    (labels.get(it.get("topic")) or {}).get("label")
                    or (st.get("topics", {}).get(it.get("topic")) or {}).get("label")
                ),
            }
        )
    return out


def write_reflection_form(work):
    """Write the reflection form, W/reflection.json, when the reflection arrives and there is none
    yet. Returns what `answer` prints about it, or None."""
    info = work_info(work)
    path = os.path.join(work, REFLECTION_FILE)
    if not info:
        return None
    if os.path.isfile(path):
        return {
            "file": REFLECTION_FILE,
            "kept": "reflection.json is already there: it was left as it is",
        }
    try:
        st, _ = current_ledger(work, info)
    except CmeError:
        return None
    if not st.get("unreflected"):
        return None
    items = reflection_items(work, st)
    ask = listening_status(st).get("ask_sources")
    here = (info.get("saved") or {}).get("session") == st["unreflected"]
    form = {
        FORM_KEY: reflection_guide(items, ask, late=not here and own_bank(st) is not None),
        "topic_comfort": {it["topic"]: None for it in items if it.get("topic")},
        "performance": None,
        "solid": "",
        "gaps": "",
        "skipped": False,
        "self_gaps": [],
        "grade_changes": [],
        "items": [],
        "learner_scores": [],
        "learner_closed_gaps": [],
        "learner_stops": [],
    }
    if ask:
        form["podcast_sources"] = None
    save_json(form, path)
    return {
        "file": REFLECTION_FILE,
        "session": st["unreflected"],
        "topics": len(form["topic_comfort"]),
    }


def reflection_from_form(refl):
    """The reflection form as filled, as `close` applies it: the scaffolding and blanks taken off."""
    if not isinstance(refl, dict):
        return refl
    refl = dict(refl)
    refl.pop(FORM_KEY, None)
    if isinstance(refl.get("topic_comfort"), dict):
        refl["topic_comfort"] = {k: v for k, v in refl["topic_comfort"].items() if v is not None}
    for k in ("performance", "reading_minutes", "podcast_sources"):
        if k in refl and refl[k] is None:
            del refl[k]
    for k in ("solid", "gaps"):
        if refl.get(k) == "":
            del refl[k]
    stops = []
    for req in refl.get("learner_stops") or []:
        if isinstance(req, dict):
            req = {k: v for k, v in req.items() if v is not None}
            pos = req.get("position")
            if isinstance(pos, dict) and not any(
                (pos.get(k) or "").strip() for k in ("point", "text")
            ):
                del req["position"]
        stops.append(req)
    if "learner_stops" in refl:
        refl["learner_stops"] = stops
    return refl


def cmd_answer(args):
    """Append what the learner answered for one part to the work folder's answers.md, as it was
    written. Earlier parts are never rewritten; the same text for the same part is added once (for
    the notes, once in a row: a second dispute, or its reply, may use the words of the first)."""
    if not os.path.isdir(args.work):
        die("work folder not found: %s" % args.work)
    if args.file:
        try:
            text = read_text(args.file)
        except OSError:
            die("file not found: %s" % args.file)
    elif args.text is not None:
        text = args.text
    else:
        text = sys.stdin.read()
    text = text.strip("\n")
    if not text.strip():
        die("no answer text: give --file, --text, or the text on standard input")
    stamp_time(args.at)  # a bad --at stops here, before anything is written
    if ANSWER_MARK_RE.search(text):
        die(
            "the text holds an answers marker (<!-- answers … -->); remove that line and add it again"
        )
    path = os.path.join(args.work, ANSWERS_FILE)
    have = answer_blocks(path)
    out = {"ok": True, "part": args.part, "chars": len(text)}
    if (args.part, text.strip()) in (have[-1:] if args.part == "notes" else have):
        out["already_added"] = True
    else:
        before = read_text(path) if os.path.isfile(path) else ""
        save_text(
            before
            + ("\n" if before and not before.endswith("\n") else "")
            + "<!-- answers: %s -->\n%s\n<!-- /answers -->\n" % (args.part, text),
            path,
        )
        have.append((args.part, text.strip()))
        out["at"] = stamp(
            args.work, "answer:" + args.part, args.at
        )  # when the learner's message arrived
    out["parts"] = [name for name, _ in have]
    keys = part_keys(args.work, args.part)
    depth, positions = answer_depth(args.work, args.part, today_from(args), keys)
    if depth:
        out["depth"] = depth
    if positions:
        out["positions"] = positions
    siblings = answer_siblings(keys)
    if siblings:
        out["siblings"] = siblings
    # the form the examiner fills: the grading form once a part's answers are in, the
    # reflection form when the reflection arrives
    form = (
        write_reflection_form(args.work)
        if args.part == "reflection"
        else write_grading_form(args.work, args.part, today_from(args), keys)
    )
    if form:
        out["form"] = form
    if keys:
        _put_points_away(args.work, {h.get("type") for h in keys[0].values()})
    print(json.dumps(out, ensure_ascii=False))


def _put_points_away(work, kinds):
    """The hidden retests of the items just answered (issue #755) leave the plan, which the
    examiner may open from now on, for the round's times.json, where `save` reads them. A
    times.json that names no round (lost or damaged since the start) could not say whose they
    are: the plan then keeps them."""
    path = in_work(work, PLAN_FILE)
    plan = load_json(path) if path else None
    marks = put_away(plan, kinds) if isinstance(plan, dict) else None
    if marks is None:
        return
    if marks:
        times = read_times(work)
        if not times.get("session"):
            return
        times["points"] = dict(times.get("points") or {}, **marks)
        save_json(times, os.path.join(work, TIMES_FILE))  # before the plan loses them
    save_json(plan, path)


def cmd_save(args):
    """First save after the feedback: record the round, the session document (part A) and the
    page file, in one go, into the publish set. Everything is found in the work folder by its fixed
    name. It starts from the current ledger (so a settings change made earlier in the same job is
    kept). Run again in the same job, it undoes the round it recorded and records it again
    (record_round with `again`), so it gives the same result."""
    work, info = job(args)
    today = today_from(args)
    round_src = in_work(work, ROUND_FILE)
    if not round_src:
        die("save needs %s in the work folder" % ROUND_FILE)
    rnd = load_json(round_src) or {}
    cur, _ = current_ledger(work, info)
    refuse_newer(cur, work)  # before anything is written: the round's files stay as they are
    if pieces_sent(read_times(work), "feedback") is not None:  # #928: the save waits for the last
        die(
            "the final feedback is still going out in pieces: `turn` names those not sent yet; the "
            "round is saved once the last, with the reflection prompt, is out. Nothing was recorded."
        )
    sid, again = _save_target(work, info, cur, rnd)
    sealed = [p for p in (in_work(work, n) for n in SEALED_FILES) if p]
    answers = [p for p in (in_work(work, ANSWERS_FILE),) if p]
    feedback = in_work(work, FEEDBACK_FILE)
    feedback_questions = in_work(work, FEEDBACK_QUESTIONS_FILE)
    stage2 = in_work(work, STAGE2_FILE)
    rnd["log_id"] = sid
    if not rnd.get("date"):
        rnd["date"] = iso(today)
    warnings = []
    # the time so far, from the stamps (the reflection is still to come: `close` completes it)
    times = stamped(work, "save", args.at, once=True)
    measured = measured_time(times, sid)
    if measured:
        rnd.update(measured)
    # the grading form as filled (answer wrote it), without its scaffolding
    warnings.extend(round_from_form(rnd))
    # the round record: what the author wrote in the key headers + what the examiner graded
    plan_path = in_work(work, PLAN_FILE)
    keys = fill_round_from_keys(
        rnd, sealed, brought_back(load_json(plan_path) if plan_path else None, times, sid)
    )
    if keys:
        warnings.extend(keys.pop("warnings"))
    wrong = subtopic_problems(cur, rnd.get("items"))
    if wrong:
        die(
            "the round names a sub-topic the blueprint does not have under its topic: "
            + "; ".join(wrong)
            + ". Correct 'subtopic' in the key header (references/standards.md, rule 9), or in round.json, "
            "and run save again. Nothing was recorded."
        )
    reading = reading_pointers(rnd, warnings)  # after the keys: the items have their topics
    matched = in_work(work, LISTEN_PICKS_FILE)  # what listen-match found, by item (issue #238)
    matched = (load_json(matched).get("picks") or []) if matched else []
    matched = {p.get("focus") or p.get("key"): p for p in matched if isinstance(p, dict)}
    listening = listening_picks(rnd, warnings, matched)
    figures = figure_links(rnd, warnings, figures_status(cur))
    sent = read_text(feedback) if feedback else ""
    for pick in (listening or []) if sent else []:  # a link retyped wrong opens nothing
        for which in ("link", "apple"):
            if pick.get(which) and pick[which] not in sent:
                warnings.append(
                    "listening: the %s of the pick for %s is not in the feedback as sent; give "
                    "the learner the link as listen-match printed it" % (which, pick["topic"])
                )
    if not feedback and not feedback_questions:
        die("save needs the feedback as sent: %s in the work folder" % FEEDBACK_FILE)
    st = cur
    gen_before = st.get("gen")
    if again is not None:
        repeat_write(st, info["saved"]["gen"])
    # the round mix set on the page is kept in the ledger from now on
    prefs_changes = apply_prefs(st, info.get("prefs"), warnings)
    # the cards of the items graded leave the kit (rule 13); an item never reached keeps its own
    # sealed, and so does every card with flashcards off, a page setting included (issue #113)
    waiting = []  # the cards that wait for a signature (#711)
    deck = deck_input(getattr(args, "deck", None)) if store_kind(info) == "page" else None
    if deck is None and store_kind(info) == "page" and deck_home(st) == "page":
        deck = deck_input("{}")  # the cards go with this publish, whether or not a summary was read
    note_deck_deleted(st, (deck or {}).get("summary"))  # #758: before any card is released
    held_topics = set()  # of the cards that tell to do what was set aside (#938)
    cards = release_cards(
        work,
        rnd,
        set((keys or {}).get("filled") or []),
        sid,
        today,
        warnings,
        st,
        len(figures or []),
        waiting,
        _asides_of(rnd, st).told_by,
        held_topics,
    )
    keep_gaps_of_held(rnd, held_topics, spacing_policy(st), warnings)
    plan = load_json(plan_path) if plan_path else None
    cards = cards_second_reading(work, st, sid, today, cards, plan, warnings)  # #773
    # the round's waiting cards into the ledger, and earlier ones signed since released with it
    made = (plan or {}).get("prepared") or {}
    marked = unsigned_cards(st)  # UNSIGNED in the card's text (#756), or on its source line (#840)
    cards = waiting_at_save(
        st,
        sid,
        today,
        cards,
        waiting,
        parse_date(made.get("made")),
        marked,
        not marked and not signed_only(st),
    )
    # a case the learner never saw stays out of the log, which the page shows: it comes back
    seen = case_seen(work) or any(is_case(it) for it in rnd.get("items") or [])
    md = assemble_part_a(
        [p for p in sealed if seen or os.path.basename(p) != SEALED_FILES[1]],
        answers,
        feedback,
        rnd.get("item_order") or st["config"]["item_order"],
        warnings,
        feedback_questions,
        read_text(stage2) if stage2 else None,
    )
    _sent_text_warnings(feedback_questions, feedback, stage2, warnings)
    sent_words = sent_feedback_words(feedback_questions, feedback)
    adapted = prepared_feedback(work, warnings)
    _flagged_sent(work, warnings)
    kept_off = []
    hood = concept_given(work, st, rnd, kept_off) or under_the_hood_note(work, rnd, warnings)
    res = record_round(st, copy.deepcopy(rnd), today, again)
    res.update({"under_the_hood": kept_off[0]} if kept_off else {})
    # the episodes given, each with its focus, for the learner's verdicts to come (#751)
    note_cases(st, sid, listening, matched)
    if (
        again is None
    ):  # before any file is written: a save interrupted after the ledger can run again
        info["saved"] = {"session": sid, "gen": [gen_before, st["gen"]]}
        save_json(info, os.path.join(work, WORK_FILE))
    doc = session_doc_a(rnd, sid, md, today)
    if measured:
        doc["minutes"], doc["timing"] = measured["minutes"], measured["timing"]
        res["minutes"], res["timing"] = measured["minutes"], measured["timing"]
    _session_doc_parts(doc, reading, listening, figures, hood, adapted, cards)
    _note_claims_used(doc, work, rnd, warnings, st, sid)
    _note_demands(doc, work, rnd)
    if sent_words:
        doc["feedback_words"] = sent_words  # the log only, like prepared_feedback (issue #749)
    _measured_parts(doc, work, adapted, warnings)
    _note_saved_cards(work, info, st, sid, cards, plan_path, today)
    sent_deck, fed = _save_deck(deck, work, info, st, sid, cards, today)
    owed = deck_owed(st, sid) if store_kind(info) == "page" else []
    suspend = deck_suspend_owed(st) if store_kind(info) == "page" else 0

    def then(rec, path):
        page_warnings = list(rec.get("warnings") or [])
        rec = report(path, os.path.getsize(path), dict(res, **rec))
        rec["warnings"] = (
            list(res.get("warnings") or []) + page_warnings
        )  # the round's own and the page's
        with open(os.path.join(work, PART_A_FILE), "w", encoding="utf-8") as fh:
            fh.write(md)
        if prefs_changes:
            rec["page_settings_applied"] = prefs_changes
        if keys:
            rec["keys"] = keys
        _saved_counts(rec, info, st, sid, reading, listening, figures, cards)
        if owed:  # earlier rounds whose close never ran: their cards go with this close
            rec["deck_owed"] = owed
        if (
            suspend
        ):  # cards to set aside in the deck, or to bring back: the close sends the list (#108)
            rec["deck_suspend"] = suspend
        if sent_deck is not None:  # sent now (`--deck`): files to publish to the deck
            rec["deck"] = sent_deck
        _note_deck_in_job(info, st, sid, deck, fed, cards[0] if cards else [])
        save_json(info, os.path.join(work, WORK_FILE))
        if hood is not None:
            rec["under_the_hood"] = True
        if sent_words:  # counts only: the parts stay in the session document (issue #749)
            rec["feedback_words"] = {
                name: {
                    "words": sum(p["words"] for p in parts),
                    "repeated": sum(p["repeated"] for p in parts),
                }
                for name, parts in sent_words.items()
            }
        if adapted is not None:
            rec["prepared_feedback"] = {  # counts only: the shares stay in the session document
                k: (v if isinstance(v, int) else len(v))
                for k, v in adapted.items()
                if k != "shares"
            }
        save_json(
            rnd, os.path.join(work, RECORD_FILE)
        )  # the round record as recorded, beside round.json
        if times.get("session") == sid:
            save_json(times, os.path.join(work, TIMES_FILE))
        if block_end(st):
            rec["next_block"] = block_end(st)  # tell the learner its `line` in the closing message
        if left:  # counts only
            doc = left[0][1]
            rec["for_bank"] = {k: len(doc[k]) for k in ("claims", "readings")}
        bank = bank_send(work, info, st)  # a bank of the learner's own, in a repository
        if bank:
            rec["bank"] = bank
        rec["warnings"] = list(rec.get("warnings") or []) + warnings
        rec["transcript_chars"] = len(md)
        return rec

    take_network(work, info, st, today, "round", sid)  # the round's fetches (#670)
    saved_at = next(e["at"] for e in times["stamps"] if e.get("what") == "save")
    if claims_first(st):  # before what the round adds is filed (#842)
        bank_move_learner(st)
    settled, new = signing_state(st).get(SIGNING_SETTLED), bank_new(st)
    left = _save_bank(work, st, rnd, saved_at, warnings)
    if (
        new
    ):  # what the round adds is all it holds: a card on a claim of the shared bank waits in vain
        note_not_held(
            st, cards_without_claims(st, {c["id"] for _, d in left for c in d["claims"]}), today
        )
    _save_answers(work, st)
    if store_kind(info) == "page" and signing_state(st).get(SIGNING_SETTLED) != settled:
        refresh_signing(work, st)  # what this round read differently is not in use any more (#842)
    commit(
        work,
        info,
        {},
        st,
        today,
        ROUND,
        counted=True,
        session=doc,
        files=left,
        then=then,
        indent=1,
    )


# ---- cmd_save's steps


def _save_bank(work, st, rnd, created, warnings):
    """What the round adds to the learner's own claims bank (ADR 0044), as the files to publish
    with the ledger, which lists it: [(store path, document)], [] without such a bank or with
    nothing to add. The round is saved whatever happens here."""
    if not own_bank(st):
        return []
    listed = st.get(BANK_OUT)
    try:
        doc = round_submission(work, st, rnd, created, warnings)
        if not doc:
            return []
        rel, doc = bank_leave(st, _for_bank(doc))
        save_json(doc, os.path.join(work, CLAIMS_SUBMISSION_FILE))  # the close reads it
    except Exception as exc:  # noqa: BLE001 - nothing waits on the bank (#612)
        if st.get(BANK_OUT) is not listed:  # nothing is listed that is not there
            st[BANK_OUT] = listed or []
        warnings.append(
            "the round's claims were not kept for the claims bank (%s): the round is saved; "
            "nothing else depends on it" % type(exc).__name__
        )
        return []
    return [(rel, doc)]


def _save_answers(work, st):
    """The claims the round's keys rest on, for a signing page of the learner's own, which shows
    them after those behind a card (#841): into the ledger (in place), by id and point."""
    if not signing_here(st):
        return
    parts, cited, figures = round_claims(work) or {}, {}, {}
    for name in SEALED_FILES:
        path, part = in_work(work, name), parts.get(name)
        ids = (part.get("ids") if isinstance(part, dict) else None) or {}  # a key cites by its own
        keys = (
            [cid for x in checks_key_claims(read_text(path)).values() for cid in x] if path else []
        )
        cited.update(dict.fromkeys(ids.get(cid, cid) for cid in keys))
        if path and isinstance(part, dict):
            figures.update((c["id"], c) for c in part.get("figures") or [])
    points = {c["id"]: c["point"] for c in (_round_points(work) if cited else ())}
    rows = []
    for cid in cited:
        if cid in points:
            rows.append({"id": cid, "point": points[cid]})
            if cid in figures:
                rows[-1]["figure"] = True
    signing_answers(st, rows)
    signing_keep(st, [figures[x["id"]] for x in rows if x.get("figure")])


def _round_points(work):
    """The round's own claims, and the bank's that it read again or only cited, as {"id", "point"}."""
    parts = round_claims(work) or {}
    for part in parts.values():
        for kind, key in (("claims", "id"), ("readings", "claim")):
            for line in (part.get(kind) if isinstance(part, dict) else None) or []:
                if isinstance(line, dict) and all(
                    isinstance(line.get(k), str) for k in (key, "point")
                ):
                    yield {"id": line[key], "point": line["point"]}
        held = part.get("held") if isinstance(part, dict) else None
        for cid, point in (held if isinstance(held, dict) else {}).items():
            if isinstance(point, str):
                yield {"id": cid, "point": point}


def _for_bank(doc):
    return {k: v for k, v in doc.items() if k != "checksum"}  # bank_leave sums it its own way


def _save_target(work, info, cur, rnd):
    """The id of the round saved, and its session entry when this job saved it before (it is
    recorded again); stops on a round closed in this job or one the store already holds."""
    sid = rnd.get("log_id") or info.get("session_id") or cur.get("next_id")
    if info.get("closed") == sid:
        die(
            "round %s is already closed in this work folder: saving it again would undo its reflection"
            % sid
        )
    again = None
    if has_session(cur, sid):
        again = next((s for s in cur["sessions"] if s.get("id") == sid), None)
        if (info.get("saved") or {}).get("session") != sid or again is not cur["sessions"][-1]:
            die(
                "the ledger read from the store already holds round %s: start the round again on a fresh "
                "read of the store (`start --work %s --store DIR`)" % (sid, work)
            )
    return sid, again


def sent_feedback_words(feedback_questions, feedback):
    """The words of the feedback as sent, message by message and part by part, with the words of
    each part that an earlier part of the same message already said (issue #749; the measure #704
    asked for): {"questions_feedback": [{"part", "words", "repeated"}], "feedback": […]}, a
    message that was not sent left out. The session document keeps it; nothing is cut by it."""
    return {
        name: feedback_words(read_text(path))
        for name, path in (("questions_feedback", feedback_questions), ("feedback", feedback))
        if path
    }


def _repeat_warning(label, text, warnings):
    """One home per point (issue #749): a message that says the same thing in more than one of its
    parts, from REPEATS_WARNED sentences, with where the first few sit; and a step that sends the
    learner to a numbered point the message does not hold. Logged as sent."""
    repeats = repeated_sentences(text)
    if len(repeats) >= REPEATS_WARNED:
        parts = [h for h, _ in feedback_parts(text)]
        warnings.append(
            "the %s as sent says the same thing in more than one part: %d sentences, %d words (%s): "
            "each rule is explained once, in its point, and elsewhere named by the point's number "
            "(feedback_guide.md section 2)"
            % (
                label,
                len(repeats),
                sum(r["words"] for r in repeats),
                "; ".join(
                    '"%s…" in %s after %s' % (r["text"], parts[r["part"]], parts[r["of"]])
                    for r in repeats[:REPEATS_SHOWN]
                ),
            )
        )
    lost = unresolved_points(text)
    if lost:
        warnings.append(
            "the %s as sent sends the learner to a point it does not hold (%s): a step's arrow "
            "names the number its point opens with (feedback_guide.md section 2)"
            % (label, ", ".join(lost))
        )


REPEATS_SHOWN = 3  # how many repeated sentences a warning quotes


def _sent_text_warnings(feedback_questions, feedback, stage2, warnings):
    """Warnings on the feedback as sent: the same thing said in more than one part of a message,
    or a point's number that leads nowhere (#749), the skill's own machinery named, a pointer
    back where the feedback should name the point (#554), a paragraph with more than one graded
    recommendation (#668), or the draft's comment lines left in. Logged as sent; next time,
    written for the learner."""
    for label, path in (
        ("questions' feedback", feedback_questions),
        ("final feedback", feedback),
        ("Stage 2", stage2),
    ):
        found = internal_terms(read_text(path)) if path else []
        if found:  # plain language: logged as sent; next time, write it for the learner
            warnings.append(
                "the %s as sent names the skill's own machinery (%s): feedback_guide.md "
                "section 6.3" % (label, ", ".join(found))
            )
        if path and label != "Stage 2":  # the results bank's Stage 2 is no feedback
            _repeat_warning(label, read_text(path), warnings)
        back = pointers_back(read_text(path)) if path and label != "Stage 2" else []
        if back:
            warnings.append(
                "the %s as sent points back instead of naming the point (%s): feedback_guide.md "
                "section 6.3 (rule 11)" % (label, ", ".join(back))
            )
        graded = graded_paragraphs(read_text(path)) if path and label != "Stage 2" else 0
        if graded:  # a grade at most once a point (#668)
            warnings.append(
                "the %s as sent has %d paragraph%s with more than one graded recommendation: "
                "teach the point, a grade at most once (feedback_guide.md section 3)"
                % (label, graded, "" if graded == 1 else "s")
            )
        if path and LEFTOVER_RE.search(read_text(path)):
            warnings.append(
                "the %s as sent still holds the draft's comment lines or a [live: …] part: "
                "logged as sent (grading.md section 2)" % label
            )


def _measured_parts(doc, work, adapted, warnings):
    """Two counts for the choice of how rounds are prepared (issues #718, #551), in the session
    document only: `prepared_words`, `settled_by` and `settled_web`. A fault in them never stops a save, and is
    said: a missing count would look like a round without a draft."""
    try:
        words = prepared_words(work, adapted)
        if words:
            doc["prepared_words"] = words
        paths = [in_work(work, name) for name in EVIDENCE_FOR.values()]
        texts = [read_text(p) for p in paths if p]
        steps = settled_by(texts)
        if steps:
            doc["settled_by"] = steps
        web = settled_web(texts)
        if web and (web["new"] or "bank" in steps):  # claims first alone: others have no such ids
            doc["settled_web"] = web
    except Exception as exc:  # noqa: BLE001 - a damaged file stops no save (#612)
        warnings.append(
            "how much of the prepared text was sent, or what settled the claims, was not counted "
            "for the log (%s): the round is saved" % type(exc).__name__
        )


def _session_doc_parts(doc, reading, listening, figures, hood, adapted, cards):
    """The parts of the session document beside the transcript, each when the round has it."""
    if reading is not None:
        doc["reading"] = reading
    if listening is not None:
        doc["listening"] = listening
    if figures is not None:
        doc["figures"] = figures
    if hood is not None:
        doc["under_the_hood"] = hood  # the round's explanation (rule 17), or an older round's note
    if adapted is not None:
        doc["prepared_feedback"] = (
            adapted  # the log only: never in the feedback, never in the ledger
        )
    if cards is not None:
        doc["cards"] = cards[0]  # the session document only: `close` writes the Anki file


def _note_claims_used(doc, work, rnd, warnings, st, sid):
    """What the round took from the whole claims bank, in the session document alone (#803), and the ids
    of the claims behind its items (#905); of the searches that found nothing, the subjects are
    counted in the ledger (#805)."""
    try:
        used, held = round_claims_used(work, rnd), claims_held(work, rnd)
        if held:
            doc["claims_held"] = held
    except Exception as exc:  # noqa: BLE001 - a damaged file stops no save (#612)
        used = None
        warnings.append(
            "what the round took from the claims bank was not noted (%s)" % type(exc).__name__
        )
    if not used:
        return
    doc["claims_used"] = used
    with contextlib.suppress(Exception):  # a damaged file stops no save (#612)
        count_wanted(st, sid, vain_subjects(used))
    sent = [os.path.join(work, name) for name in (FEEDBACK_QUESTIONS_FILE, FEEDBACK_FILE)]
    text = "\n".join(read_text(p) for p in sent if os.path.isfile(p))
    lost = unnamed_sources(used.get("live"), text)
    if lost:
        warnings.append(
            "%d claim(s) used while grading without their source, or its expert-opinion mark, in "
            "the feedback as sent (claims_search.md): name it to the learner in the next message"
            % lost
        )


def _note_demands(doc, work, rnd):
    """What was asked of the learner and what the examiner set aside, with why, in the session document
    alone (#938); and how long the bank was searched for what limits it."""
    with contextlib.suppress(Exception):  # a damaged file stops no save (#612)
        demands, ms = demand_counts(rnd.get("items")), form_search_ms(work)
        if demands:
            doc["demands"] = dict(demands, **({} if ms is None else {"search_ms": ms}))


def _note_live_claims(doc, work, info, st, sid):
    """The searches for a dispute, after the save, join the session document at the close."""
    if (info.get("saved") or {}).get("session") != sid:
        return
    with contextlib.suppress(Exception):  # a damaged file stops no close (#612)
        live = live_claims(work)
        if live:
            doc["claims_used"] = dict(doc.get("claims_used") or {}, live=live)
            count_wanted(st, sid, vain_subjects({"live": live}))


def _note_saved_cards(work, info, st, sid, cards, plan_path, today):
    """What the ledger keeps of the round's released cards: their fact keys, the deck's debts and
    rewrites (a page store), and what each card cites."""
    note_card_facts(st, sid, cards[0] if cards else [])  # the fact-key index for the author (#105)
    plan = load_json(plan_path) if plan_path else None
    note_cards_to_sign(st, sid, cards[0] if cards else [], plan, today)  # signed later (ADR 0042)
    note_reworded(st, sid, plan)
    if cards and cards[0] and store_kind(info) == "page":
        deck_owe(st, sid)  # owed to the deck until a close sends it (#104)
    if (
        store_kind(info) == "page"
    ):  # rewrites sent and suggestions handed: not asked for again (#106)
        deck_rewritten(
            st,
            sid,
            cards[0] if cards else [],
            load_json(plan_path) if plan_path else None,
            card_files(work),
        )
    if cards:  # what each card cites, for a changed source (#108)
        note_card_sources(st, cards[0], load_json(plan_path) if plan_path else None, today)


def _save_deck(deck, work, info, st, sid, cards, today):
    """`--deck` (a page store; `deck` as read, or None): the cards go to the deck now, not at the close, so that a round
    whose reflection never comes still reaches it; its summary feeds back as at the close.
    Returns (what is sent to it, what its summary fed back)."""
    sent_deck = fed = None
    if deck is not None:
        cards = cards[0] if cards else []
        mine, late = deck_parts_cards(deck_parts(info, sid, cards, "save"), sid, cards, "save")
        sent_deck = write_deck(work, info, st, sid, mine, deck, today, late)
        fed = deck_feedback(st, deck.get("summary"), today, sid)
        if fed is not None:
            sent_deck = dict(sent_deck or deck_nothing_sent(st), **fed)
    return sent_deck, fed


def _saved_counts(rec, info, st, sid, reading, listening, figures, cards):
    """What `save` prints of the reading, listening, figures and cards the round recorded."""
    if reading is not None:
        rec["reading"] = len(reading)
    if listening is not None:
        rec["listening"] = len(listening)
    if figures is not None:
        rec["figures"] = len(figures)
    if cards is not None:
        rec["cards"] = dict(cards[1])
        # `deck`: a page store, whose close sends the cards to the flashcard deck (references/deck.md)
        if cards[0] and store_kind(info) == "page" and sid in deck_ledger(st)["owed"]:
            rec["cards"]["deck"] = True


def _note_deck_in_job(info, st, sid, deck, fed, cards):
    """What the job keeps for the close of a round whose cards went to the deck at the save: not
    to send them again, and the deck's summary as read (for testing mode, #114). A save of the round
    run again without the deck keeps what the one before it sent and read (#767)."""
    if deck is not None and sid not in deck_ledger(st)["owed"]:
        info["deck_sent"] = sid  # the close does not send this round's cards again
        info["deck_files"] = deck_parts(info, sid, cards, "save")  # one added later it does send
    elif info.get("deck_sent") == sid:  # saved again without the deck: the close sends them again
        info["deck_files"] = [dict(p, by="close") for p in info.get("deck_files") or []]
    else:
        info.pop("deck_sent", None)
        info.pop("deck_files", None)
    if fed is not None:  # for the close's testing-mode check (#114)
        info["deck_fed"] = dict(fed, session=sid)
    elif (info.get("deck_fed") or {}).get("session") != sid:
        info.pop("deck_fed", None)


def anki_delivery(anki, deck):
    """The close's delivery step for the round's Anki file (#132): the work folder is the
    assistant's, never the learner's, so the file reaches them only attached to the close
    message. A page store's deck comes first; the file goes with it, for those who use Anki."""
    where = (
        "%s (in the work folder, which the learner cannot open: never say the file is in their "
        "folder or store)" % anki
    )
    if deck:
        step = (
            "the cards go to the deck first (deck.md §2): one line on them in their deck; attach the "
            "Anki file to the close message as well, for Anki: %s" % where
        )
    else:
        step = (
            "attach the Anki file to the close message, with one line that it imports into Anki: %s"
            % where
        )
    return {"attach": anki, "to": "the close message", "deck": bool(deck), "step": step}


def cmd_close(args):
    """Second save after the reflection: apply the reflection, add part B to the session
    document, update the page file, all into the publish set. It continues from the current ledger
    (what `save` wrote in this job, or the ledger as read when the reflection is given at a
    later session) and reads reflection.json, B.md and the reflection added with `answer` from
    the work folder; the session document comes from the publish set or the store copy."""
    work, info = job(args)
    today = today_from(args)
    reflection = args.reflection or in_work(work, REFLECTION_FILE)
    if not reflection:
        die(
            "close needs the reflection: %s in the work folder, or --reflection '<json>'"
            % REFLECTION_FILE
        )
    st, _ = current_ledger(work, info)
    refuse_newer(st, work)  # before anything is written: the round's files stay as they are
    sid, base = _close_target(args, work, info, st)
    gen_before = st.get("gen")
    times = stamped(
        work, "close", args.at, once=True
    )  # the reflection arrived: the round's clock stops
    measured = measured_time(times, sid)
    deck = deck_input(args.deck)  # the deck as read at the close (#104), before anything is written
    form = load_json_arg(reflection) or {}
    refl = reflection_from_form(form)  # the reflection form, without its scaffolding
    if isinstance(form, dict) and FORM_KEY in form and not any(refl.values()):
        die(
            "the reflection form in %s is not filled in: fill it from the learner's reflection "
            "(their words go in `solid` or `gaps`, also when nothing was shaky), or set `skipped` "
            "true when they skipped it, and run close again. Nothing was recorded."
            % REFLECTION_FILE
        )
    faults_said(refl)  # what each dispute taught, before anything is recorded (#942)
    filed = next((s.get("usage") for s in st["sessions"] if s.get("id") == sid), None)
    res = reflect_round(st, refl, today, sid, measured, base, _item_keys(work, sid))
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if sess is not None:  # the round's usage as it stands at the close (issue #669)
        if isinstance(filed, dict):
            sess["usage"] = filed
        round_usage(st, sess, times, today, prepared=round_prep_cost(work, sid))
    md_b = _part_b(work)
    doc = _reflected_session_doc(work, info, sid)
    # the podcast sources are asked for once, in the first Listening section: what the learner
    # answered is in the reflection; no answer is kept as "none named", so it is not asked again
    if refl.get("podcast_sources") is not None:
        st["profile"]["podcast_sources"] = podcast_sources(
            refl["podcast_sources"], "reflection podcast_sources"
        )
        res["podcast_sources"] = st["profile"]["podcast_sources"]
    elif st["profile"]["podcast_sources"] is None and "listening" in doc:
        st["profile"]["podcast_sources"] = podcast_sources(None)
    _close_doc(doc, md_b, st, sid, res)
    _note_live_claims(doc, work, info, st, sid)
    hint = time_hint(st)
    if hint:
        res["time_hint"] = hint["text"]  # one line of the closing message
    shown = fact_gaps_to_show(st, sid)  # the gaps the fact-gap pass closed: listed once (#205)
    if shown:
        res["fact_gaps_closed"] = shown
    waiting = fact_gap_pass_waiting(st)  # the fact-gap pass may run after this round (#205)
    if waiting:
        res["fact_gap_pass"] = waiting
    papers = _papers_at_close(work, info, st, sid, today)  # papers worth adding (#277)
    if papers:
        res["papers"] = papers
    # before the reminder counts and the deck's files are written: a dispute won takes its claim out of
    # use at once (#842)
    # a round saved in another conversation: of its files only the session document is here (#905)
    late = (info.get("saved") or {}).get("session") != sid
    names = dict(names_held(doc), **({} if late else _names_here(work)))
    gone = claims_lost(refl, names)
    left = _close_submit(work, st, info, sid, gone, times, today, res, late, (sess, refl, names))
    if own_bank(st):
        _disputes_unnamed(refl, gone, doc, res, late)
    signing_settled(st, [cid for cid, _, _ in gone])  # one on the round's own claim, too
    lost = {cid for cid, point, _ in gone if point}
    aside = cards_lost(st, sid, doc, lost, today, claims_misused(refl, names) - lost)
    if aside:  # not handed over with this very close (#905)
        res["cards_lost"] = cards_lost_say(len(aside), cards_limited(st, aside))
    lost = not_held_at_close(st, sid)  # cards on a claim of the shared bank (#839): said once
    if lost:
        res["cards_not_held"] = lost
    if signing_reminder_due(st, today):  # no oftener than the learner wants to hear it (#841)
        # signing on their own page: one line for what is in use and what waits (#842)
        set_up = (deck or {}).get("signing") or deck_ledger(st).get("signing")
        to_sign = to_sign_at_close(st) if own_signing(st) and set_up else None
        if to_sign:
            res["to_sign"] = to_sign
        # cards waiting for a signature (#711)
        waiting_cards = cards_waiting_at_close(st, sid, store_kind(info))
        if waiting_cards:
            if to_sign:
                waiting_cards.pop("line", None)
            res["cards_waiting"] = waiting_cards
        # cards marked UNSIGNED in the deck (#756)
        marked_cards = None if to_sign else cards_unsigned_at_close(st, sid)
        if marked_cards:
            res["cards_unsigned"] = marked_cards
        wording = cards_wording_at_close(st)  # cards no signature releases as they are worded
        if wording:
            res["cards_wording"] = wording
        if to_sign or waiting_cards or marked_cards or wording:
            signing_reminded(st, today)
    if store_kind(info) == "page":  # #758: before any card is released
        note_deck_deleted(st, (deck or {}).get("summary"))
    asked = requested_at_close(
        work, doc, sid, today, res.setdefault("warnings", []), st, _told_at_close(work, sid, st)
    )
    if not res["warnings"]:
        res.pop("warnings")
    given = [c for c in doc.get("cards") or [] if c.get("fact") not in aside]
    if given:  # the round's released cards, for Anki (rule 13)
        res["cards"] = _anki_file(work, given, sid, asked)
    fed = _close_deck(work, info, st, sid, doc, deck, today, res)
    if res.get("cards"):  # the file reaches the learner only attached (#132)
        res["cards"]["deliver"] = anki_delivery(res["cards"]["anki"], "deck" in res)
    if (
        fed is None
        and isinstance(info.get("deck_fed"), dict)
        and info["deck_fed"].get("session") == sid
    ):
        fed = info["deck_fed"]  # the save read the deck's summary (`save --deck`)
    take_network(work, info, st, today, "round", sid)  # the round's fetches (#670)
    cards_check = testing_cards(st, doc, fed)  # testing mode (#114): the cards question, the flags
    if cards_check is not None:
        res["testing_cards"] = cards_check
    episodes_check = testing_listening(st, sid)  # testing mode (#751): a verdict on each episode
    if episodes_check is not None:
        res["testing_listening"] = episodes_check
    bank_move_learner(st)  # last, so that the round in hand closes as it began (#842)
    signing_start(st, store_kind(info))
    moved = bank_moved_say(st, store_kind(info))
    if moved:  # said by a close run again as well
        info["bank_moved"] = {"session": sid, "line": moved}
    said = info.get("bank_moved") or {}
    moved = said.get("line") if said.get("session") == sid else None
    if moved:
        res["bank_moved"] = moved
    # the websites' setup, offered once (#599): at the next close when this one tells of the bank (#842)
    offer = None if moved else websites_offer(st, today, sid)
    if offer:
        res["websites_offer"] = offer
    # sites to add to Allowed websites, at most once a week, never beside that offer
    net = None if offer else suggest_network(st, today, info)
    if net:
        res["network"] = net
    if (
        signing_lacks(st) and store_kind(info) == "page" and not signing_blocked(st)
    ):  # tried after every round until it is (#842)
        res["signing_setup"] = SIGNING_SETUP

    def then(ref, path):
        page_warn = ref.pop("warnings", [])
        ref = report(path, os.path.getsize(path), dict(res, **ref))
        ref["warnings"] = list(ref.get("warnings") or []) + page_warn
        bank = bank_send(work, info, st)  # a bank of the learner's own, in a repository
        if bank:
            ref["bank"] = bank
        save_json(
            {
                "session": sid,
                "round": base,
                "gen": [gen_before, st["gen"]],
                "entry": next(s for s in st["sessions"] if s.get("id") == sid),
            },
            os.path.join(work, CLOSE_FROM_FILE),
        )
        info["closed"] = sid
        if cards_check is not None:
            info["testing_cards"] = dict(cards_check, session=sid)  # for `testing-note`
        else:
            info.pop("testing_cards", None)
        save_json(info, os.path.join(work, WORK_FILE))
        if times.get("session") == sid:
            save_json(times, os.path.join(work, TIMES_FILE))
        if block_end(st):
            ref["next_block"] = block_end(st)  # tell the learner its `line` in the closing message
        return ref

    # the prepared round is left as it is: the reflection moves content_gen, so a round prepared
    # before it no longer fits (prepared_fits), and the next one is prepared after this close
    commit(
        work,
        info,
        {},
        st,
        today,
        ROUND,
        counted=True,
        session=doc,
        keep_prepared=True,
        files=left,
        then=then,
        indent=1,
    )


# ---- cmd_close's steps


def _item_keys(work, sid):
    """The key ids (Q1, case) of round `sid`'s items in the order recorded, when this job saved
    it (record.json): the ledger keeps none. Empty for a reflection given in a later job."""
    path = in_work(work, RECORD_FILE)
    try:
        rnd = load_json(path) if path else None
    except CmeError:
        rnd = None
    if not isinstance(rnd, dict) or rnd.get("log_id") != sid:
        return []
    return [key_id(it.get("key")) for it in rnd.get("items") or []]


def _asides_of(rnd, st):
    return Asides([it for it in rnd.get("items") or [] if isinstance(it, dict)], st)


def _told_at_close(work, sid, st):
    """What tells a card on an action set aside (`told` of release_cards), from this job's round record;
    None without it."""
    path = in_work(work, RECORD_FILE)
    try:
        rnd = load_json(path) if path else None
    except CmeError:
        rnd = None
    here = isinstance(rnd, dict) and rnd.get("log_id") == sid
    return _asides_of(rnd, st).told_by if here else None


def _names_here(work):
    """claim_names of the round in this work folder; none from a damaged file, which stops no close."""
    try:
        return claim_names(round_claims(work))
    except Exception:  # noqa: BLE001 - as _close_submit (#612)
        return {}


def _disputes_unnamed(refl, gone, doc, res, late):
    """The disputes with a claim at fault that reach no bank are said (#905): in a later conversation nobody
    has the round's evidence file, so one that names no claim may only not have known it; and in the round's own
    a claim said to be at fault has a name (#942)."""
    held = doc.get("claims_held")
    won = [
        g
        for g in (refl or {}).get("grade_changes") or []
        if dispute_won(g) and dispute_fault(g) in (None, "claim")
    ]
    if not late:
        gone = []  # one named and not known is counted in `for_bank`
    n = sum(1 for g in won if not g.get("claim")) + sum(1 for _, point, _ in gone if point is None)
    if not n:
        return
    say = (
        "%d dispute(s) settled for the learner, or with both views standing, not filed with the claims "
        % n
    )
    if held:
        say += (
            "bank: no claim of that round is named. `claims_held` in the session document says which claims "
            "each item rests on: add its id as `claim` and run close again; where it rests on none, go on"
        )
    else:
        say += (
            "bank: the round was saved without the ids of its claims. If one rests on a dose or a threshold, "
            "tell the learner in one line that the bank still holds it as before"
        )
    res.setdefault("warnings", []).append(say)


def _close_submit(work, st, info, sid, gone, times, today, res, late, dispute):
    """What the close adds to the learner's claims bank (issues #713, #719, ADR 0044): the live
    findings and the disputed claims (`gone`: claims_lost), and the links of a demand at fault (#942;
    `dispute`: the session's entry, the reflection and the claims' names), made before the ledger is written (it may
    add the claims secret), returned as the files to publish with it. `late`: as in close_submission."""
    files = []
    bank_settle(work, st, today)  # what the save's document added to a repository by now
    first = next((e["at"] for e in times["stamps"] if e.get("what") == "close"), None)
    warnings = res.setdefault("warnings", [])
    try:
        submit = close_submission(work, st, info, sid, gone, first, today, warnings, late)
    except Exception as exc:  # noqa: BLE001 - nothing waits on the submission (#612)
        submit = None
        warnings.append(
            "what the close adds to the claims bank was not written (%s): the round is closed; "
            "nothing else depends on it" % type(exc).__name__
        )
    if not warnings:
        res.pop("warnings")
    doc, left = submit or ({}, None)
    if submit:
        files.append(bank_leave(st, _for_bank(doc)))
        res["for_bank"] = {k: len(doc.get(k) or []) for k in ("readings", "findings", "disputed")}
        if left:
            res["for_bank"]["left_out"] = left
    try:
        links, counts, said = links_at_close(
            work, st, info, *dispute, doc.get("findings") or [], first, today, late
        )
    except Exception as exc:  # noqa: BLE001 - as above
        links, counts = [], {}
        said = ["what the disputes link in the claims bank was not written: " + type(exc).__name__]
    files += links
    if counts:
        res["for_bank"] = dict(
            res.get("for_bank") or {"readings": 0, "findings": 0, "disputed": 0}, **counts
        )
    if said:
        res.setdefault("warnings", []).extend(said)
    return files


def _papers_at_close(work, info, st, sid, today):
    """Papers worth adding (issue #277; evidence_library.md): when the learner keeps a library,
    the papers this round's evidence files name on a `Paper:` line (claims settled on the web) go
    into the work folder's list (EVIDENCE_PAPERS, brought in beside the library's index before the
    close, or begun here), each with the criteria it meets; then the close names those not named
    before (or by this round's close, when it runs again), at most PAPERS_PER_MONTH a calendar
    month. Returns what `close` prints as `papers`, or
    None (no library; nothing noted and no list)."""
    if not (st.get("profile") or {}).get("library"):
        return None
    # only this job's round has its evidence files here (not a late reflection's)
    notes = round_paper_notes(work) if (info.get("saved") or {}).get("session") == sid else []
    path = os.path.join(work, EVIDENCE_PAPERS)
    if not notes and not os.path.isfile(path):
        return None
    headers = key_headers([p for p in (in_work(work, n) for n in SEALED_FILES) if p])[0]
    topics, date = bp_topics(st), today.isoformat()
    new = []
    for note in notes:
        heads = [headers.get(b) or {} for b in note["blocks"]]
        on = [h.get("topic") for h in heads if h.get("topic") in topics]
        criteria = []
        if note["kind"] in PAPER_KINDS_LEADING and any(
            leading_journal(note["journal"], topic_domain(st, t, topics)) for t in on
        ):
            criteria.append(1)
        if note["contradicts"]:
            criteria.append(2)
        new.append(
            dict(
                {f: note[f] for f in PAPER_FIELDS},
                first_seen=date,
                last_seen=date,
                sessions=[sid],
                topics=[h.get("subtopic") or h.get("topic") for h in heads if h.get("topic")],
                contradicts=[note["contradicts"]] if note["contradicts"] else [],
                criteria=criteria,
                cited_by=[],
            )
        )
    before = read_papers(path)
    records = merge_papers(before, new)
    noted = {r["paper"] for r in records if sid in r["sessions"]} if new else set()
    chosen = papers_to_show(records, date[:7], noted, sid)
    changed = records != before
    if changed:
        write_papers(path, records)
    return {
        "noted": len(new),
        "records": len(records),
        "changed": changed,
        "file": path,
        "shown": [
            {
                "ref": paper_ref(r),
                "criterion": paper_criterion(r)[1],
                "link": paper_link(r),
                "save_as": paper_file_name(r),
            }
            for r in chosen
        ],
        "line": papers_line(chosen),
    }


def _close_target(args, work, info, st):
    """The round the reflection is for, and that round as it stood before its reflection
    (`base`): the round this job closed, when close runs again after a correction; else the
    unreflected round (or the one --session names), or this job's own round finalised without its
    reflection by a rebase. Returns (its id, base)."""
    frm = in_work(work, CLOSE_FROM_FILE)
    again = load_json(frm) if not st.get("unreflected") and info.get("closed") and frm else None
    if again:  # run again after a correction: the round as it stood before its reflection
        sid = again["session"]
        sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
        if sess != again["entry"]:
            die(
                "round %s was changed after its close (override): close cannot run again; a further change "
                "goes in with override" % sid
            )
        base = again["round"]
        repeat_write(st, again["gen"])
        return sid, base
    sid = args.session or st.get("unreflected")
    own = (info.get("saved") or {}).get("session")
    mine = (
        next((s for s in st["sessions"] if s.get("id") == own), None)
        if own and not args.session
        else None
    )
    if mine is not None and own != sid and (mine.get("reflection") or {}).get("skipped"):
        # this job's round, finalised without its reflection by a round another device saved
        # meanwhile (a rebase): its reflection is applied to it all the same, never dropped
        sid = own
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if sess is not None and sess is mine and sid != st.get("unreflected"):
        base = round_from_entry(st, sess)
        base.pop("reflection", None)
    elif not sess or sid != st.get("unreflected"):
        die(
            "no unreflected session to update (last: %s)"
            % (st["sessions"][-1].get("id") if st["sessions"] else None)
        )
    else:
        base = round_from_entry(st, sess)
    return sid, base


def _part_b(work):
    """Part B of the session document, with the reflection the learner gave (`answer --part
    reflection`) at its head; stops without one."""
    md_path = in_work(work, PART_B_FILE)
    md_b = read_text(md_path) if md_path else ""
    said = "\n\n".join(
        body for name, body in answer_blocks(in_work(work, ANSWERS_FILE)) if name == "reflection"
    )
    if said and not REFLECTION_HEADING_RE.search(md_b):
        md_b = "### Reflection (verbatim)\n\n%s\n\n%s" % (said, md_b.lstrip("\n"))
    if not md_b.strip():
        die(
            "close needs part B: %s in the work folder, or the reflection added with "
            "`answer --part reflection`" % PART_B_FILE
        )
    return md_b


def _reflected_session_doc(work, info, sid):
    """The session document of round `sid`, from the publish set or the store copy; stops when
    it is not there or is another round's."""
    doc_path = store_file(work, info, session_path(sid))
    if not doc_path:
        die(
            "the session file of %s was not found: read %s from the store into the store copy "
            "(%s) first" % (sid, session_path(sid), info.get("store"))
        )
    doc = load_json(doc_path)
    if doc.get("id") and doc["id"] != sid:
        die("session document %s does not match the reflected session %s" % (doc.get("id"), sid))
    return doc


def _close_doc(doc, md_b, st, sid, res):
    """Part B into the session document, with the learner's own changes, and the round's score
    and time as the ledger now has them."""
    doc["closing"] = md_b
    doc["reflected"] = True
    doc.pop("learner_changes", None)  # close can run again: only this run's count
    if res.get(
        "learner_changes"
    ):  # in the log whoever wrote part B: both scores, who closed the gap
        doc["learner_changes"] = res["learner_changes"]
        doc["closing"] = (
            md_b.rstrip()
            + "\n\n"
            + learner_changes_md(res["learner_changes"], "### Set by the learner")
        )
    sess = next((s for s in st["sessions"] if s.get("id") == sid), None)
    if sess and isinstance(sess.get("score"), (int, float)):
        doc["score"] = sess["score"]
    if sess and isinstance(sess.get("timing"), dict):
        doc["minutes"], doc["timing"] = sess.get("minutes"), sess["timing"]
        res["minutes"], res["timing"] = sess.get("minutes"), sess["timing"]


def _anki_file(work, cards, sid, asked):
    """Write `cards`, the round's released ones, as an Anki file in the work folder. Returns what
    close prints of them."""
    os.makedirs(os.path.join(work, ANKI_DIR), exist_ok=True)
    anki = os.path.abspath(os.path.join(work, ANKI_DIR, ANKI_FILE % sid))
    with open(anki, "w", encoding="utf-8", newline="") as fh:
        fh.write(anki_text(cards))
    out = {
        "count": len(cards),
        "from_gap": sum(1 for c in cards if c.get("from_gap")),
        "anki": anki,
    }
    if (
        asked is not None
    ):  # the learner's requested cards in the round's (#109), those added now among them
        out["requested"] = sum(1 for c in cards if c.get("requested"))
        out["requested_now"] = asked
    return out


def _close_deck(work, info, st, sid, doc, deck, today, res):
    """A page store's deck (#104): its files and the due snapshot, into `res["deck"]`; the
    reviews feed back (#106). Returns what the deck's summary fed back, or None."""
    if store_kind(info) != "page":
        return None
    # what the save sent (`save --deck`) goes again only beside something new; a card released
    # since goes in a file of its own (deck_parts), kept in the job for a close run again
    cards = doc.get("cards") or []
    info["deck_files"] = deck_parts(info, sid, cards, "close")
    mine, late = deck_parts_cards(info["deck_files"], sid, cards, "close")
    own, later = deck_parts_cards(info["deck_files"], sid, cards, "save")
    again = ([(sid, own)] if own else []) + later
    sent = write_deck(work, info, st, sid, mine, deck, today, late, again)
    if sent is not None:
        res["deck"] = sent
    fed = deck_feedback(st, (deck or {}).get("summary"), today, sid)  # reviews feed back (#106)
    if fed is None:  # no summary read: a card's pull holds all the same over the reflection (#197)
        deck_hold_pulls(st)
    if fed is not None:
        res.setdefault("deck", deck_nothing_sent(st)).update(fed)
    return fed
