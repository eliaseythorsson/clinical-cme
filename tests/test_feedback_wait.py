"""Issue #667: the wait between the learner's answers and their feedback. The round's clock runs
the learner's wait from their message even when the first message was never filed with
`turn --sent` (the answer's label files it, at the time it was printed), and what that filing
would have named (the examiner's references, the case's author) comes with the answer instead."""

import os

import pytest

from conftest import SUBPROCESS
from examples import cme as cme_engine
from test_forms import fill
from test_keys import Q_KEYS
from test_turn import ANSWERS, FEEDBACK, REFLECTION, Turns, at, files, fill_reflection, play
from test_turn_case import authored, learner


@pytest.fixture
def t(tmp_path):
    return Turns(tmp_path).setup()


EXAMINER = [
    "grading.md",
    "feedback_guide.md",
    "feedback_live.md",
    "coding_cause.md",
    "publishing.md",
]


def stamps(t):
    return {e["what"]: e for e in t.read_json("times.json")["stamps"]}


def test_the_first_messages_filing_names_the_examiners_references_for_the_answering_window(t):
    o = play(t, until="asked")
    nxt = o["sent_first"]["next"]
    assert files(nxt) == EXAMINER
    assert "while the learner answers" in nxt["read"][0]["why"]
    # read then, so the answer's own `next` does not name them again
    answer = t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    assert not set(files(answer["next"])) & set(EXAMINER)


def test_an_answer_to_a_first_message_never_filed_files_it_at_the_time_it_was_printed(t):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    t.turn("--at", at("08:01"))  # `present`: the questions printed, and sent; no `turn --sent`
    out = t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    s = stamps(t)
    assert s["sent:questions"]["at"] == at("08:01") and s["sent:questions"]["by"] == "sent"
    assert s["answer:questions"]["at"] == at("08:10")
    # what the first message's filing names comes with the answer, first, to read at once
    assert files(out["next"])[: len(EXAMINER)] == EXAMINER
    assert "the answer is in" in out["next"]["read"][0]["why"]
    assert "coding.md" in files(out["next"])
    # filed once: a `turn --sent` for it now is refused, and moves no stamp
    assert t.turn("--sent", input="the questions", ok=False).returncode == 2
    assert stamps(t)["sent:questions"]["at"] == at("08:01")


def test_the_learners_wait_runs_from_their_answer_when_the_first_message_was_filed_late(t):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    t.turn("--at", at("08:01"))
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    t.turn()
    t.turn("--sent", "--at", at("08:14"), input=FEEDBACK)
    t.turn("--at", at("08:15"))
    t.turn("--label", "reflection", "--at", at("08:20"), input=REFLECTION)
    fill_reflection(t)
    t.turn("--at", at("08:21"))
    timing = t.read_json("publish", "data", "state.json")["sessions"][-1]["timing"]
    # 08:00 → 08:01 the questions written, 08:10 → 08:14 the feedback: 5 minutes waiting; the
    # 9 minutes the learner spent answering are theirs
    assert timing["waiting"] == 5.0 and timing["answering"] == 9.0


def test_a_case_still_to_write_is_started_with_the_answer_when_the_first_message_was_not_filed(
    tmp_path,
):
    t = learner(tmp_path, "questions_unfolding")
    t.begin("--at", at("08:00"))
    written = authored(t)
    t.write("sealed_questions.md", written["sealed_questions.md"])
    t.turn("--at", at("08:01"))
    out = t.turn("--label", "answer", "--at", at("08:10"), input="Q1 B\nQ2 refer")
    helpers = out["next"].get("helpers") or []
    sealed_case = os.path.join(os.path.abspath(t.path), "sealed_case.md")
    if t.read_ledger()["config"].get("helpers", True):
        assert [h["role"] for h in helpers][:1] == ["author"]
        assert all("Parts: case" in h["brief"] or sealed_case in h["brief"] for h in helpers)
    # no checker for the questions now answered: their check is the examiner's (`verify`)
    assert not any("sealed_questions.md" in h["brief"] for h in helpers)
    assert "verification list" in out["next"]["verify"]


def to_questions_feedback(t):
    """A round with the short questions and a one-step case, played to the questions' feedback."""
    begun = t.begin("--at", at("08:00"))
    written = authored(t)
    t.write("sealed_questions.md", written["sealed_questions.md"])
    present = t.turn("--at", at("08:01"))
    say = [s["line"] for s in begun["next"]["say"]]
    t.turn("--sent", "--at", at("08:01"), input="\n\n".join(say + [present["next"]["present"]]))
    for name in ("sealed_case.md", "kit_case.md"):
        t.write(name, written[name])
    t.turn("--label", "answer", "--at", at("08:10"), input="Q1 B sure\nQ2: lumbar puncture")
    t.write("round.json", fill(t.read_json("round.json")))
    return t.turn("--at", at("08:11"))


def test_the_questions_feedback_can_go_out_item_by_item_and_the_wait_ends_at_the_first(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    drafted = to_questions_feedback(t)
    assert drafted["phase"] == "questions_feedback"
    case = drafted["next"]["present"]
    q1 = t.turn(
        "--sent", "--piece", "--at", at("08:11"), input="Abbreviations: none.\n\nQ1 — correct."
    )
    # a piece without the case: the phase waits for the rest, and `next` gives the case again
    assert q1["phase"] == "questions_feedback" and q1["next"]["then"] == "turn --sent"
    assert q1["next"]["present"] == case
    last = t.turn(
        "--sent", "--at", at("08:13"), input="Q2 — well reasoned.\n\nThe case follows.\n\n" + case
    )
    assert last["phase"] == "case" and "fix" not in last["next"]
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        log = fh.read()
    assert "Q1 — correct." in log and "The case follows." in log and case.splitlines()[0] not in log
    s = stamps(t)["sent:questions_feedback"]
    # the learner's wait ended with the first piece; when the feedback was complete is kept too
    assert s["at"] == at("08:11") and s["complete_at"] == at("08:13") and s["pieces"] == 2
    assert "open" not in s and s["words"] == len(log.split())
    # and the round's timing reads both (#681): 08:10 the answers, 08:11 first words, 08:13 complete
    timing = cme_engine.round_timing(t.read_json("times.json")["stamps"])["timing"]
    assert timing["delivering"] == 2.0
    assert timing["questions_feedback"] == {
        "first_words": 1.0,
        "complete": 3.0,
        "words": len(log.split()),
        # drafted by `turn --at 08:11` (#706): a minute after the answers, as the first piece
        "marking_seconds": 60,
        "composing_seconds": 0,
        "writing_seconds": 120,
    }


def test_the_questions_feedback_in_one_message_is_filed_as_before(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    drafted = to_questions_feedback(t)
    out = t.turn(
        "--sent",
        "--at",
        at("08:12"),
        input="Q1 — correct.\n\nThe case follows.\n\n" + drafted["next"]["present"],
    )
    assert out["phase"] == "case"
    s = stamps(t)["sent:questions_feedback"]
    assert s["at"] == at("08:12") and "pieces" not in s


def test_the_draft_asks_for_finished_blocks_as_they_stand_with_one_live_slot_around_them(
    tmp_path,
):
    """#553: the draft's first line sends each finished block as it stands, and an item's result,
    credit outside the key and a corrected key share one live slot."""
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    with open(t.p("draft_questions.md"), encoding="utf-8") as fh:
        draft = fh.read()
    first = draft.splitlines()[0]
    assert "as it stands" in first and "drop one whole" in first
    assert "an earlier part of this message" in first  # the fourth test (#749)
    verdicts = [line for line in draft.splitlines() if line.startswith("[live: the result")]
    assert verdicts and all("outside the key" in line for line in verdicts)
    assert draft.count("outside the key") == len(verdicts)  # no slot of its own any more


def test_prepared_feedback_counts_the_teaching_blocks_apart(tmp_path):
    """#553: teaching blocks are written from, never sent as they stand, so the log counts them
    apart from the finished blocks among those offered."""
    from examples import cme

    draft = (
        "<!-- block: Q2 model -->\nThe model answer is made-up text for a test.\n<!-- /block -->\n"
        "<!-- block: Q2.1 teach -->\nA made-up fact the examiner writes from.\n<!-- /block -->\n"
    )
    (tmp_path / "draft.md").write_text(draft, encoding="utf-8")
    (tmp_path / "feedback.md").write_text(
        "The model answer is made-up text for a test.\n", encoding="utf-8"
    )
    out = cme.prepared_feedback(str(tmp_path), [])
    assert out["offered"] == 2 and out["teaching"] == 1
    assert out["as_prepared"] == ["Q2 model"]


def test_without_piece_a_whole_message_with_the_case_edited_is_flagged_not_held(tmp_path):
    """Review of #679: only `--piece` holds the phase. The whole questions' feedback, ending "The case
    follows.", with a word of the case changed, is filed with a fix and the round moves on."""
    t = learner(tmp_path, "questions_one_step")
    case = to_questions_feedback(t)["next"]["present"]
    edited = case.replace(case.split()[1], "Altered", 1)
    assert edited != case
    out = t.turn("--sent", input="Q1 — correct.\n\nQ2 — sound.\n\nThe case follows.\n\n" + edited)
    assert out["phase"] == "case" and "exactly as `present` printed" in out["next"]["fix"][0]
    assert "pieces" not in stamps(t)["sent:questions_feedback"]
    assert t.turn("--label", "answer", input="Refer.")["phase"] != "questions_feedback"


def test_piece_goes_only_with_sent_and_only_for_the_questions_feedback(t):
    play(t, until="asked")
    assert t.turn("--piece", input="x", ok=False).returncode == 2
    assert t.turn("--sent", "--piece", input="x", ok=False).returncode == 2


def test_piece_is_refused_before_the_first_message_is_filed(tmp_path):
    """Review of #679: a misused `--piece` is refused in every phase but the questions' feedback,
    the first message's filing included, never silently ignored."""
    t = Turns(tmp_path).setup()
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    t.turn("--at", at("08:01"))
    r = t.turn("--sent", "--piece", input="the questions", ok=False)
    assert r.returncode == 2 and "--piece" in r.stdout
    assert "by" not in stamps(t)["sent:questions"]  # nothing filed


def test_a_last_piece_with_the_case_edited_is_flagged_not_held(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    case = to_questions_feedback(t)["next"]["present"]
    t.turn("--sent", "--piece", "--at", at("08:11"), input="Q1 — correct.")
    edited = case.replace(case.split()[1], "Altered", 1)
    out = t.turn(
        "--sent",
        "--piece",
        "--at",
        at("08:13"),
        input="Q2 — sound.\n\nThe case follows.\n\n" + edited,
    )
    assert out["phase"] == "case" and "exactly as `present` printed" in out["next"]["fix"][0]
    s = stamps(t)["sent:questions_feedback"]
    assert "open" not in s and s["pieces"] == 2 and s["complete_at"] == at("08:13")
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        assert "Altered" not in fh.read()


# ---------------------------------------------------------------- #714: nothing printed is typed again


def test_the_first_message_is_filed_from_presents_own_text_with_nothing_given(t):
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    present = t.turn("--at", at("08:01"))
    assert present["next"]["then"] == "turn --sent --printed"
    out = t.turn("--sent", "--printed", "--at", at("08:02"), input="")
    assert out["filed"] == "sent:questions" and "fix" not in out["next"]
    assert out["next"]["then"] == "wait" and stamps(t)["sent:questions"]["by"] == "sent"
    load = t.read_json("times.json")["load"]["start"]
    assert load == dict(load, words=len(present["next"]["present"].split()), messages=1)


def test_printed_is_refused_where_the_message_is_not_presents_text_alone(t):
    """#714: `--printed` only for the first message and the short questions after Stage 1; refused,
    naming those, everywhere else, and never with --piece or without --sent, nor to start a round."""
    r = t.turn("--store", t.store(), "--version", "3", "--sent", "--printed", input="", ok=False)
    assert r.returncode == 2 and "--store starts a round" in r.stdout
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    t.turn("--at", at("08:01"))
    for bad in (("--printed",), ("--sent", "--printed", "--piece")):
        r = t.turn(*bad, input="", ok=False)
        assert r.returncode == 2 and "--printed goes with --sent" in r.stdout
    assert "by" not in stamps(t)["sent:questions"]  # nothing filed
    t.turn("--sent", "--printed", input="")
    r = t.turn("--sent", "--printed", input="", ok=False)  # filed already: phase asked, no more
    assert r.returncode == 2 and "phase asked" in r.stdout and "phase questions" in r.stdout
    t.turn("--label", "answer", input=ANSWERS)
    t.write("round.json", fill(t.read_json("round.json")))
    assert t.turn()["phase"] == "feedback"
    r = t.turn("--sent", "--printed", input="", ok=False)
    assert r.returncode == 2 and "not phase feedback" in r.stdout
    assert "sent:feedback" not in stamps(t)


def test_the_questions_feedback_given_without_the_case_is_filed_as_the_whole_message_was(
    tmp_path,
):
    """#714: the copy ends at "The case follows."; no fix, the file as the form before wrote it, and
    the case's words still counted as sent (#669)."""
    t = learner(tmp_path, "questions_one_step")
    case = to_questions_feedback(t)["next"]["present"]
    feedback = "Q1 — correct.\n\nQ2 — sound.\n\nThe case follows."
    out = t.turn("--sent", "--at", at("08:12"), input=feedback + "\n")
    assert out["phase"] == "case" and "fix" not in out["next"]
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        assert fh.read() == feedback + "\n"
    load = t.read_json("times.json")["load"]["questions"]
    assert load["words"] == len(feedback.split()) + len(case.split()) and load["messages"] == 1


def test_the_last_piece_given_without_the_case_closes_the_feedback(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    case = to_questions_feedback(t)["next"]["present"]
    t.turn("--sent", "--piece", "--at", at("08:11"), input="Q1 — correct.")
    out = t.turn("--sent", "--at", at("08:13"), input="Q2 — sound.\n\nThe case follows.")
    assert out["phase"] == "case" and "fix" not in out["next"]
    s = stamps(t)["sent:questions_feedback"]
    assert "open" not in s and s["pieces"] == 2 and s["complete_at"] == at("08:13")
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        log = fh.read()
    assert log == "Q1 — correct.\n\nQ2 — sound.\n\nThe case follows.\n"
    words = t.read_json("times.json")["load"]["questions"]["words"]
    assert words == len(log.split()) + len(case.split())


def feedback_log(t):
    with open(t.p("feedback_questions.md"), encoding="utf-8") as fh:
        return fh.read()


def with_case(t, first_line):
    """The sealed case's block opened with `first_line`; the block as `present` prints it."""
    with open(t.p("sealed_case.md"), encoding="utf-8") as fh:
        text = fh.read()
    mark = "<!-- present: case -->\n"
    with open(t.p("sealed_case.md"), "w", encoding="utf-8") as fh:
        fh.write(text.replace(mark, mark + first_line + "\n\n"))
    return t.turn()["next"]["present"]


LONG = "**Q1** right. Case series support it, weakly.\n\n**Q2** A long lesson on ferritin."


@pytest.mark.parametrize("heading", ["Case", "**Case**", "## Case"])
def test_the_word_case_in_the_feedback_is_not_taken_for_the_cases_heading(tmp_path, heading):
    """The log's copy ended at the first "Case" of the feedback when the case opens with that word."""
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    with_case(t, heading)
    piece = t.turn("--sent", "--piece", input=LONG)
    assert piece["phase"] == "questions_feedback" and feedback_log(t) == LONG + "\n"
    out = t.turn("--sent", input="**Q3** right. Case closed.\n\nThe case follows.")
    assert out["phase"] == "case" and "fix" not in out["next"]
    assert feedback_log(t).endswith("**Q3** right. Case closed.\n\nThe case follows.\n")


@pytest.mark.parametrize("edited", [False, True])
def test_a_case_sent_after_its_heading_is_left_out_of_the_log_and_flagged_only_if_changed(
    tmp_path, edited
):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    case = with_case(t, "Case")
    sent = case.replace("\n\n", "\n\n\n") + (" And then?" if edited else "")
    if edited:
        sent = sent.replace("example patient", "young patient")
    out = t.turn("--sent", input=LONG + "\n\nThe case follows.\n\n" + sent)
    assert out["phase"] == "case"
    assert ("the case as sent differs" in " ".join(out["next"].get("fix", []))) is edited
    assert feedback_log(t) == LONG + "\n\nThe case follows.\n"


def test_a_piece_given_again_is_logged_and_counted_once(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    first = t.turn("--sent", "--piece", input="**Q1** right.")
    again = t.turn("--sent", "--piece", input="**Q1** right.\n")
    assert again["next"] == first["next"]
    t.turn("--sent", "--piece", input="**Q2** right.")
    t.turn("--sent", "--piece", input="**Q2** right.")
    t.turn("--sent", "--piece", input="right.")  # the end of the last piece is not that piece
    assert feedback_log(t) == "**Q1** right.\n\n**Q2** right.\n\nright.\n"
    assert stamps(t)["sent:questions_feedback"]["pieces"] == 3


def cut_short(t, name, *args, text):
    """`turn` with `args`, stopped by a full disk while it writes `name`."""
    if SUBPROCESS:
        pytest.skip("the disk is full only in this process")
    real = os.replace

    def full(src, dst):
        if os.path.basename(dst) == name:
            raise OSError(28, "No space left on device")
        return real(src, dst)

    os.replace = full
    try:
        assert t.turn(*args, input=text, ok=False).returncode != 0
    finally:
        os.replace = real


@pytest.mark.parametrize("name", ["feedback_questions.md", "times.json"])
def test_a_message_whose_filing_was_cut_short_is_filed_whole_when_given_again(tmp_path, name):
    """The feedback's file moves the round on: written half, it could never be filed again; a piece
    in the file and not yet counted was named as never sent."""
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    t.turn("--sent", "--piece", "--at", at("08:12"), input="**Q1** right.")
    cut_short(t, name, "--sent", "--piece", text="**Q2** wrong.")
    assert not [n for n in os.listdir(t.path) if n.startswith(".cme-")]
    for _ in range(2):
        t.turn("--sent", "--piece", input="**Q2** wrong.")
    piece = stamps(t)["sent:questions_feedback"]
    assert feedback_log(t) == "**Q1** right.\n\n**Q2** wrong.\n" and piece["pieces"] == 2


def test_an_answer_cut_short_leaves_the_answers_as_they_were(t):
    play(t, until="asked")
    cut_short(t, "answers.md", "--label", "answer", text="Q1 B")
    assert not os.path.exists(t.p("answers.md")) and t.turn()["phase"] == "asked"
    assert t.turn("--label", "answer", input="Q1 B")["phase"] == "marking"


def test_a_message_given_twice_is_told_it_is_filed_and_what_comes_next(t):
    play(t, until="asked")
    r = t.turn("--sent", input="again", ok=False)
    assert "stays filed" in r.stdout and "turn --label" in r.stdout
    r = (t.turn("--label", "answer", input="Q1 B"), t.turn("--sent", input="x", ok=False))[1]
    assert "`turn`, with nothing given" in r.stdout


def test_the_last_piece_cut_short_before_its_stamp_is_logged_once(tmp_path):
    t = learner(tmp_path, "questions_one_step")
    to_questions_feedback(t)
    t.turn("--sent", "--piece", input="**Q2** right.")
    last = "**Q1** right.\n\nThe case follows."
    cut_short(t, "times.json", "--sent", text=last)
    assert t.turn("--sent", input=last)["phase"] == "case"
    assert feedback_log(t) == "**Q2** right.\n\n%s\n" % last
