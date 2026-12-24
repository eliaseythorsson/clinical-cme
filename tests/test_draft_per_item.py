"""Issue #717, step 1: the questions' feedback drafted item by item while a case follows, so the
first item's feedback goes out before the last short question is marked. The examiner still marks
every item; only the draft waits less: `draft --part questions --item Q1` is refused only while
that item's marks are blank."""

import json
import os
import re

import pytest

from test_forms import answered, fill, form, item
from test_prepared_feedback import KIT_CASE, draft, kits, marked, read, text_of
from test_turn import at
from test_work_folder import rnd  # noqa: F401  (the fixture)

BLOCK_RE = re.compile(r"<!-- block: ([^>]+?) -->")


def item_draft(rnd, key, ok=True, part="questions", at_=None):
    argv = ["--item", key] + (["--at", at_] if at_ else [])
    r = rnd.run("draft", "--work", rnd.path, "--part", part, *argv, ok=False)
    out = json.loads(r.stdout)
    assert (r.returncode == 0) == ok, r.stdout
    return out


def only_q1_marked(rnd):
    f = marked(rnd)
    for e in item(f, "Q2")["rubric"]:
        e["mark"], e["quote"] = None, ""
    rnd.write("round.json", f)
    return f


def stamps(rnd):
    return [e for e in rnd.read_json("times.json")["stamps"] if e["what"].startswith("draft:")]


def test_the_first_item_is_drafted_while_the_next_is_still_unmarked(rnd):
    answered(rnd, "questions")
    kits(rnd)
    only_q1_marked(rnd)
    assert "Q2: 2 rubric element(s)" in draft(rnd, "questions", ok=False)["error"]
    out = item_draft(rnd, "Q1")
    assert out["file"] == "draft_items/Q1.md" and out["sent_as"] == "feedback_questions.md"
    assert out["first"] is True and out["last"] is False and "whole" not in out
    text = read(rnd, os.path.join("draft_items", "Q1.md"))
    # the first piece opens the message: the glossary line for the part's prepared text, every reveal
    assert "the prepared text uses DOAC" in text.splitlines()[1]
    assert BLOCK_RE.findall(text)[:2] == ["Q1 reveal", "Q2 reveal"]
    assert "<!-- block: Q1 missed -->" in text and text_of("Q1 model") in text
    assert "**Q2 (focused)**" not in text and "Q2 model" not in text
    assert "The case follows." not in text
    assert not os.path.exists(os.path.join(rnd.path, "draft_questions.md"))
    assert [e["what"] for e in stamps(rnd)] == ["draft:questions_feedback"]


def test_an_items_draft_is_refused_only_while_its_own_marks_are_blank(rnd):
    answered(rnd, "questions")
    kits(rnd)
    f = only_q1_marked(rnd)
    item(f, "Q1")["correct"] = None
    rnd.write("round.json", f)
    out = item_draft(rnd, "Q1", ok=False)
    assert "Q1 correct" in out["error"] and "Q2" not in out["error"]
    # the last item's draft writes the whole one too, so it needs every mark
    out = item_draft(rnd, "Q2", ok=False)
    assert "Q1 correct" in out["error"] and "Q2: 2 rubric element(s)" in out["error"]
    assert not os.path.exists(os.path.join(rnd.path, "draft_items", "Q2.md"))


def test_an_items_miss_needs_its_cause_and_a_slips_note_before_its_draft(rnd):
    """#728's rule holds per item: the cause of each miss (and, for a slip or synthesis error, the
    note quoting where the knowledge was shown) is in before that item's draft."""
    answered(rnd, "questions")
    kits(rnd)
    f = only_q1_marked(rnd)
    i1 = item(f, "Q1")
    i1["correct"], i1["cause"] = False, None
    rnd.write("round.json", f)
    out = item_draft(rnd, "Q1", ok=False)
    assert "the `cause` of Q1" in out["error"] and "Q2" not in out["error"]
    i1["cause"] = "slip"
    rnd.write("round.json", f)
    assert "a `note` quoting" in item_draft(rnd, "Q1", ok=False)["error"]
    assert not os.path.exists(os.path.join(rnd.path, "draft_items", "Q1.md"))
    i1["cause"] = "knowledge:missing"
    rnd.write("round.json", f)
    assert item_draft(rnd, "Q1")["first"] is True


def test_the_first_pieces_glossary_names_nothing_of_the_sealed_case(rnd):
    """Blinding: the first piece's glossary covers the questions' prepared text only, never an
    abbreviation that only the case's kit uses."""
    answered(rnd, "questions")
    kits(rnd)
    rnd.write("kit_case.md", KIT_CASE.replace(text_of("case reveal"), "XQZW reveal"))
    only_q1_marked(rnd)
    item_draft(rnd, "Q1")
    text = read(rnd, os.path.join("draft_items", "Q1.md"))
    assert "DOAC" in text and "XQZW" not in text and "case reveal" not in text


def test_the_last_items_draft_closes_the_part_and_writes_the_whole_draft(rnd):
    answered(rnd, "questions")
    kits(rnd)
    only_q1_marked(rnd)
    item_draft(rnd, "Q1", at_=at("08:11"))
    marked(rnd)
    out = item_draft(rnd, "Q2", at_=at("08:13"))
    assert out["first"] is False and out["last"] is True and out["whole"] == "draft_questions.md"
    q2 = read(rnd, os.path.join("draft_items", "Q2.md"))
    assert "no glossary line here" in q2 and "reveal" not in " ".join(BLOCK_RE.findall(q2))
    assert q2.rstrip().endswith("The case follows.")
    # the pieces joined hold the whole draft's blocks in its order: the log reads as before
    q1 = read(rnd, os.path.join("draft_items", "Q1.md"))
    whole = read(rnd, "draft_questions.md")
    assert BLOCK_RE.findall(q1) + BLOCK_RE.findall(q2) == BLOCK_RE.findall(whole)
    # marking ends at the first item's draft: the stamp keeps its first time
    assert [e["at"] for e in stamps(rnd)] == [at("08:11")]


def test_a_per_item_draft_is_only_for_the_questions_with_a_case_to_follow(rnd):
    answered(rnd, "questions", "case", "final")
    kits(rnd)
    rnd.write("round.json", fill(form(rnd)))
    assert "--part questions" in item_draft(rnd, "case", ok=False, part="case")["error"]
    assert "one of Q1, Q2" in item_draft(rnd, "Q9", ok=False)["error"]


def test_a_round_without_a_case_has_no_per_item_draft(rnd):
    answered(rnd, "questions")
    kits(rnd)
    plan = rnd.read_json("plan.json")
    plan["counts"] = dict(plan.get("counts") or {}, case=0, mcq=1)
    rnd.write("plan.json", plan)
    marked(rnd)
    assert "final feedback, one message" in item_draft(rnd, "Q1", ok=False)["error"]


# ---------------------------------------------------------------- `turn`: mark, draft, send, the next


def to_marking(t):
    """A round with the short questions and a one-step case, the answers filed at 08:10."""
    from test_turn_case import authored

    begun = t.begin("--at", at("08:00"))
    written = authored(t)
    t.write("sealed_questions.md", written["sealed_questions.md"])
    present = t.turn("--at", at("08:01"))
    say = [s["line"] for s in begun["next"]["say"]]
    t.turn("--sent", "--at", at("08:01"), input="\n\n".join(say + [present["next"]["present"]]))
    for name in ("sealed_case.md", "kit_case.md"):
        t.write(name, written[name])
    return t.turn("--label", "answer", "--at", at("08:10"), input="Q1 B sure\nQ2: lumbar puncture")


def mark_only(t, *keys):
    f = fill(t.read_json("round.json"))
    for it in f["items"]:
        if it["key"] not in keys:
            for e in it.get("rubric") or []:
                e["mark"] = None
            if it["type"] == "mcq":
                it["correct"] = None
    t.write("round.json", f)


def test_turn_drafts_the_first_item_once_it_is_marked_and_the_next_after_its_piece(tmp_path):
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    answers = to_marking(t)
    assert "item by item" in answers["next"]["mark"]["what"]
    first = t.turn(
        "--at", at("08:11")
    )  # nothing marked: the MCQ's (Q2) marks asked for, nothing drafted
    assert first["phase"] == "marking" and "Q2 correct" in first["next"]["fix"][0]
    mark_only(t, "Q2")
    q1 = t.turn("--at", at("08:11"))
    assert q1["phase"] == "marking" and q1["next"]["draft"] == t.p("draft_items/Q2.md")
    assert q1["next"]["then"] == "turn --sent --piece" and "present" not in q1["next"]
    piece = t.turn("--sent", "--piece", "--at", at("08:12"), input="Abbreviations: none.\n\n**Q2**")
    assert piece["phase"] == "marking" and piece["next"]["then"] == "turn"
    assert piece["next"]["mark"]["what"].startswith("Q1's marks")
    refused = t.turn("--at", at("08:13"))  # Q1 not marked yet
    assert "Q1" in refused["next"]["fix"][0] and refused["phase"] == "marking"
    mark_only(t, "Q1", "Q2")
    q2 = t.turn("--at", at("08:14"))
    assert q2["phase"] == "questions_feedback" and q2["next"]["draft"] == t.p("draft_items/Q1.md")
    case = q2["next"]["present"]
    assert q2["next"]["then"] == "turn --sent" and "The case follows." in q2["next"]["send"]
    last = t.turn("--sent", "--at", at("08:16"), input="**Q1**\n\nThe case follows.\n\n" + case)
    assert last["phase"] == "case" and "fix" not in last["next"]
    timing = t.read_json("times.json")["stamps"]
    from examples import cme as cme_engine

    qf = cme_engine.round_timing(timing)["timing"]["questions_feedback"]
    # the first words waited on the MCQ's marks only: answers 08:10, Q2 drafted 08:11, sent 08:12
    assert qf["first_words"] == 2.0 and qf["complete"] == 6.0
    assert qf["marking_seconds"] == 60 and qf["composing_seconds"] == 60
    assert os.path.exists(t.p("draft_questions.md"))  # the whole draft, for save's comparison


def test_turn_with_every_mark_in_drafts_the_whole_part_as_before(tmp_path):
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q1", "Q2")
    out = t.turn("--at", at("08:11"))
    assert out["phase"] == "questions_feedback" and out["next"]["draft"] == t.p(
        "draft_questions.md"
    )
    assert not os.path.exists(t.p("draft_items"))


def test_a_piece_drafted_and_lost_is_named_until_it_is_sent(tmp_path):
    """A turn lost between an item's draft and `turn --sent --piece` (#717 review): the next `turn`
    names the drafted piece and its draft, the last item's send names it, and the last `turn --sent`
    without it says so in `fix`."""
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q2")
    assert t.turn("--at", at("08:11"))["next"]["draft"] == t.p("draft_items/Q2.md")
    # the turn is lost here: Q2's piece (glossary, reveals) never went out
    again = t.turn("--at", at("08:12"))
    assert "drafted, not sent yet: Q2 (%s)" % t.p("draft_items/Q2.md") in again["next"]["fix"][0]
    mark_only(t, "Q1", "Q2")
    last = t.turn("--at", at("08:13"))
    assert (
        last["phase"] == "questions_feedback" and t.p("draft_items/Q2.md") in last["next"]["send"]
    )
    assert "Q2" in last["next"]["fix"][0]
    case = last["next"]["present"]
    # the reveals of the first piece name every item: the bare id is no sign that Q2's piece went out
    sent = "**Q1** (after Q2, the MCQ)\n\nThe case follows.\n\n" + case
    out = t.turn("--sent", "--at", at("08:14"), input=sent)
    assert out["phase"] == "case" and "feedback on Q2 was drafted" in out["next"]["fix"][0]


def test_a_piece_in_marking_needs_an_items_draft_waiting(tmp_path):
    """--piece while marking follows an item's draft: without one it would start the first words'
    clock on nothing drafted."""
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    r = t.turn("--sent", "--piece", input="Q2.", ok=False)
    assert r.returncode != 0 and "none waits to be sent" in r.stdout + r.stderr
    assert not any(
        e["what"] == "sent:questions_feedback" for e in t.read_json("times.json")["stamps"]
    )


def test_an_answer_after_the_first_piece_is_noted_not_graded(tmp_path):
    """The first piece carries every item's reveal: an answer changed after it was still filed as
    an answer to grade."""
    from test_turn_case import FINAL, learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q2")
    t.turn("--at", at("08:11"))
    # drafted, not sent: the learner has seen no key
    assert t.turn("--label", "answer", input="Q1: C.")["filed"] == "answer:questions"
    t.turn("--sent", "--piece", "--at", at("08:12"), input="Q1 A, Q2 C.\n\n**Q2** right.")
    r = t.turn("--label", "answer", input="Q1: A, then.", ok=False)
    assert r.returncode == 2 and "label it notes" in r.stdout
    assert "answer" not in r.stdout.split("this phase takes:")[1]
    assert t.turn("--label", "notes", input="Q1: A, then.")["filed"] == "notes:notes"
    # the case's own answers are added to as before, once they are the part being marked
    mark_only(t, "Q1", "Q2")
    case = t.turn()["next"]["present"]
    t.turn("--sent", input="**Q1** wrong.\n\nThe case follows.\n\n" + case)
    assert t.turn("--label", "answer", input=FINAL)["phase"] == "marking"
    assert t.turn("--label", "answer", input="And refer.")["filed"] == "answer:case"


def test_by_item_is_only_for_questions_marked_ahead_of_a_case():
    """case_first sends one message for the whole round: no draft per item, whatever the part."""
    from test_turn import load_turn

    T = load_turn()
    ph = {"phase": T.MARKING, "part": "questions"}
    shape = {"case": True, "case_first": False}
    assert T.by_item(None, None, dict(ph, shape=shape))
    assert not T.by_item(None, None, dict(ph, shape=dict(shape, case_first=True)))
    assert not T.by_item(None, None, dict(ph, shape=dict(shape, case=False)))
    assert not T.by_item(None, None, dict(ph, shape=shape, ended=True))


def test_the_glossary_of_a_piece_keeps_to_the_questions_blocks(rnd, monkeypatch):
    """Blinding, at the draft itself: should any case block reach the draft's blocks, the first
    piece's glossary still names only the abbreviations of the short questions' prepared text."""
    from examples import cme

    answered(rnd, "questions")
    kits(rnd)
    only_q1_marked(rnd)
    real = cme._draft_blocks

    def with_case(*a, **k):
        blocks, flags, contradicted = real(*a, **k)
        return dict(blocks, **{"case reveal": "XQZW is the case's"}), flags, contradicted

    monkeypatch.setattr(cme, "_draft_blocks", with_case)
    cme.write_item_draft(rnd.path, "Q1")
    text = read(rnd, os.path.join("draft_items", "Q1.md"))
    assert "DOAC" in text and "XQZW" not in text


def test_one_invitation_across_the_pieces_of_a_message(rnd, monkeypatch):
    """#719's invitation is at most one a message: drafted item by item, two items marked down on
    unsigned keys give one invitation in all, on the first, and the whole draft has the same one."""
    from examples import cme

    answered(rnd, "questions")
    kits(rnd)
    weak = "<!-- check: key: expert opinion, not yet signed (Q1): rests on claim x — correct it -->"
    real = cme._draft_blocks

    def unsigned(*a, **k):
        blocks, flags, contradicted = real(*a, **k)
        flags = dict(flags, **{"Q1 model": [weak], "Q2 model": [weak.replace("Q1", "Q2")]})
        return blocks, flags, contradicted

    monkeypatch.setattr(cme, "_draft_blocks", unsigned)
    marked(rnd, q1=(False, "sure"))  # Q1 wrong, Q2 with a missed element: both marked down
    one = cme.write_item_draft(rnd.path, "Q1")
    two = cme.write_item_draft(rnd.path, "Q2")
    assert one.get("invitation") is True and "invitation" not in two
    pieces = [read(rnd, os.path.join("draft_items", k + ".md")) for k in ("Q1", "Q2")]
    said = [p.count("reasoned disagreement is welcome") for p in pieces]
    assert said == [1, 0]
    assert read(rnd, "draft_questions.md").count("reasoned disagreement is welcome") == 1


def test_a_stop_between_the_pieces_still_gives_the_feedback_not_sent(tmp_path):
    """The learner ends the round after the first piece: the final draft left out the other
    questions' feedback as if it had gone out, and called a case never shown "left ungraded"."""
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q2")
    t.turn("--at", at("08:11"))
    t.turn("--sent", "--piece", "--at", at("08:12"), input="Q1 A, Q2 C.\n\n**Q2** right.")
    stop = t.turn("--label", "end-round", "--at", at("08:13"), input="I have to stop here.")
    assert "set aside unread" in stop["next"]["say"][0]["line"]  # it never went out
    mark_only(t, "Q1", "Q2")
    out = t.turn("--at", at("08:14"))
    assert out["phase"] == "feedback"
    assert "the feedback on Q1, which has not gone out yet" in out["next"]["send"]
    with open(t.p("draft.md"), encoding="utf-8") as fh:
        text = fh.read()
    assert "**Q1 (focused)**" in text and "**Q2**" not in text
    assert "reveal" not in " ".join(BLOCK_RE.findall(text)) and "the reveal of" not in text
    assert "set aside unread" in text


def test_a_stop_once_every_piece_but_the_case_is_out_repeats_no_feedback(tmp_path):
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q2")
    t.turn()
    t.turn("--sent", "--piece", input="**Q2** right.")
    mark_only(t, "Q1", "Q2")
    t.turn()
    t.turn("--sent", "--piece", input="**Q1** right.")  # the case not sent with it
    out = t.turn("--label", "end-round", input="I have to stop here.")
    assert "nothing of it again" in out["next"]["send"]
    assert "set aside unread" in out["next"]["say"][0]["line"]


# ---------------------------------------------------------------- a stop between pieces that are not one item each


def three_questions(tmp_path):
    """Two MCQs, a focused question and a case, the answers filed: the feedback's order is Q2, Q3, Q1."""
    from test_turn_case import learner

    t = learner(tmp_path, "questions_one_step")
    st = t.read_ledger()
    st["config"].update(mcqs=2, session_minutes=90)
    t.write(os.path.join("store", "data", "state.json"), st)
    to_marking(t)
    assert [i["type"] for i in t.read_json("round.json")["items"]].count("mcq") == 2
    return t


def stopped(t):
    t.turn("--label", "end-round", input="I have to stop here.")
    mark_only(t, "Q1", "Q2", "Q3")
    send = t.turn()["next"]["send"]
    return headings(t.p("draft.md")), send


def headings(path):
    with open(path, encoding="utf-8") as fh:
        return re.findall(r"^\*\*(Q\d)", fh.read(), re.M)


def test_a_piece_of_reveals_alone_is_no_items_feedback(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q1", "Q2", "Q3")
    order = headings(t.turn()["next"]["draft"])
    pieces = ["Q1: one. Q2: two. Q3: three."] + ["**%s** right." % k for k in order[:2]]
    for piece in pieces:
        t.turn("--sent", "--piece", input=piece)
    owed, send = stopped(t)
    assert owed == order[2:] and "the feedback on %s," % order[2] in send


def test_the_item_skipped_is_given_and_the_one_sent_is_not_repeated(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q1", "Q2", "Q3")
    order = headings(t.turn()["next"]["draft"])
    t.turn("--sent", "--piece", input="**%s** right." % order[1])
    assert stopped(t)[0] == [order[0], order[2]]


def test_two_items_in_one_piece_are_both_out(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q1", "Q2", "Q3")
    order = headings(t.turn()["next"]["draft"])
    t.turn("--sent", "--piece", input="**%s** right.\n\n**%s** wrong." % tuple(order[:2]))
    assert stopped(t)[0] == order[2:]


def test_the_items_waiting_are_named_by_what_was_sent_not_by_its_count(tmp_path):
    t = three_questions(tmp_path)
    keys = []
    for _ in range(2):  # two items drafted, one after the other; only the second is sent
        refused = next(f for f in t.turn()["next"]["fix"] if "marks before text" in f)
        keys.append(re.search(r"Q\d", refused).group())
        mark_only(t, *keys)
        assert t.turn()["next"]["draft"] == t.p("draft_items/%s.md" % keys[-1])
    t.turn("--sent", "--piece", input="**%s** right." % keys[1])
    fix = t.turn()["next"]["fix"][0]
    assert "not sent yet: %s (" % keys[0] in fix and keys[1] not in fix.split("send it first")[0]


# ---------------------------------------------------------------- a case never shown is not in the log


@pytest.mark.parametrize("sent", [False, True])
def test_a_case_the_learner_never_saw_stays_out_of_the_log(tmp_path, sent):
    """Set aside unread, its stem was in the session document all the same, which the page shows."""
    from test_turn_case import learner
    from test_turn_labels import finish

    t = learner(tmp_path, "questions_one_step")
    to_marking(t)
    mark_only(t, "Q1", "Q2")
    nxt = t.turn()["next"]
    if sent:
        t.turn("--sent", input="**Q2** right.\n\n**Q1** right.\n\nThe case follows.")
    finish(t, t.turn("--label", "end-round", input="I have to stop here."))
    log = json.dumps(t.read_json("publish", "data", "sessions", "S0001.json"))
    assert (nxt["present"] in log) is sent
    assert (json.dumps("### Case \u2014 as presented")[1:-1] in log) is sent


# ---------------------------------------------------------------- reveals whose lines begin in bold


BOLD = "**Q1** NEURO: a gap.\n**Q2** HEME: due.\n**Q3** GEN: new topic."


@pytest.mark.parametrize("whole", [False, True])
@pytest.mark.parametrize("reveals", [BOLD, BOLD.replace("\n", "\n\n"), "- " + BOLD])
def test_a_bold_reveal_is_no_items_feedback(tmp_path, reveals, whole):
    """The first piece's reveals name every item: written in bold, each was taken for the item's
    own heading, and the questions not reached were never given."""
    t = three_questions(tmp_path)
    mark_only(t, *(("Q1", "Q2", "Q3") if whole else ("Q2",)))
    t.turn()
    t.turn("--sent", "--piece", input=reveals + "\n\n**Q2** right.")
    owed, send = stopped(t)
    assert owed == ["Q3", "Q1"] and "the feedback on Q3 and Q1," in send


def test_bold_reveals_alone_leave_every_item_owed(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q1", "Q2", "Q3")
    t.turn()
    t.turn("--sent", "--piece", input=BOLD)
    assert stopped(t)[0] == ["Q2", "Q3", "Q1"]


def test_items_sent_after_bold_reveals_are_not_given_again(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q1", "Q2", "Q3")
    t.turn()
    for piece in (BOLD + "\n\n**Q2** right.", "**Q3** right."):
        t.turn("--sent", "--piece", input=piece)
    assert stopped(t)[0] == ["Q1"]


def test_a_prepared_reveal_in_bold_is_known_by_its_text(tmp_path):
    """Only one of the reveals in bold: the kit has its words."""
    t = three_questions(tmp_path)
    reveal = "**Q3** GEN: new topic."
    t.write("kit_questions.md", "## Q3\n<!-- block: Q3 reveal -->\n%s\n<!-- /block -->\n" % reveal)
    mark_only(t, "Q1", "Q2", "Q3")
    t.turn()
    t.turn("--sent", "--piece", input="Q1: a gap.\n%s\n\n**Q2** right." % reveal)
    assert stopped(t)[0] == ["Q3", "Q1"]


@pytest.mark.parametrize("reveals", ["Q1, Q2, Q3: due.", BOLD])
@pytest.mark.parametrize("missing", [None, "Q3"])
def test_one_message_with_bold_reveals_names_only_the_item_it_lacks(tmp_path, reveals, missing):
    t = three_questions(tmp_path)
    for n in range(3):  # drafted item by item, sent in one message
        mark_only(t, *["Q2", "Q3", "Q1"][: n + 1])
        t.turn()
    given = ["**%s** right." % k for k in ("Q2", "Q3", "Q1") if k != missing]
    text = "\n\n".join([reveals] + given + ["The case follows."])
    lost = [f for f in t.turn("--sent", input=text)["next"].get("fix") or [] if "was drafted" in f]
    assert [f.split(" was drafted")[0] for f in lost] == (["the feedback on Q3"] if missing else [])


def test_an_item_never_drafted_was_never_sent(tmp_path):
    """One reveal in bold, written live: not every item is headed, so its place says nothing."""
    t = three_questions(tmp_path)
    mark_only(t, "Q2")
    t.turn()
    text = "Q2: due.\n**Q3** GEN: new.\nQ1: a gap.\n\n**Q2** right."
    t.turn("--sent", "--piece", input=text)
    assert stopped(t)[0] == ["Q3", "Q1"]


# ---------------------------------------------------------------- a feedback sent under `##` headings


@pytest.mark.parametrize(
    "form",
    ["## %s", "### %s (focused)", "## **%s**", "> ## %s", "**%s**", "## Question %s", "## 1. %s"],
)
def test_a_piece_under_a_heading_of_either_kind_is_known_as_sent(tmp_path, form):
    """In a live round each item's piece opened with `## Q1`, not the draft's `**Q1**`: `turn` said of
    every one of them that it had not gone out, and asked for it again (2026-12-24)."""
    t = three_questions(tmp_path)
    for n, key in enumerate(("Q2", "Q3", "Q1")):
        mark_only(t, *("Q2", "Q3", "Q1")[: n + 1])
        assert "not sent yet" not in json.dumps(t.turn()["next"])
        text = "%s%s\n\nRight." % (
            "Q1, Q2, Q3: due.\n\n" if not n else "",
            form % (key[1:] if "Question" in form else key),
        )
        if key == "Q1":
            text += "\n\nThe case follows."
        out = t.turn("--sent", *([] if key == "Q1" else ["--piece"]), input=text)
    assert out["phase"] == "case" and "was drafted" not in json.dumps(out["next"].get("fix") or [])


def test_a_piece_missing_under_hash_headings_is_still_named(tmp_path):
    t = three_questions(tmp_path)
    for n in range(3):
        mark_only(t, *["Q2", "Q3", "Q1"][: n + 1])
        t.turn()
    text = "Q1, Q2, Q3: due.\n\n## Q2\n\nAs in\n## Questions like Q3 and #Q3.\n\n## Q1\n\nThe case follows."
    fix = [f for f in t.turn("--sent", input=text)["next"]["fix"] if "was drafted" in f]
    assert [f.split(" was drafted")[0] for f in fix] == ["the feedback on Q3"]


def test_reveals_under_hash_headings_are_no_items_feedback(tmp_path):
    t = three_questions(tmp_path)
    mark_only(t, "Q2")
    t.turn()
    t.turn("--sent", "--piece", input=BOLD.replace("**Q", "## **Q") + "\n\n## Q2\n\nRight.")
    assert stopped(t)[0] == ["Q3", "Q1"]
