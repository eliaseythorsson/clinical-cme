# SPDX-License-Identifier: MIT
"""Issue #704: the owner's length target for a round's feedback is about 4,500 words over both
messages (feedback_live.md §5). `save` notes a feedback over it, with the words per part, as a
record: never a stop, and nobody shortens the feedback to meet it. Text here is made up."""

from examples import cme


def words(n, word="widget"):
    return " ".join([word] * n)


def test_the_target_is_the_owners_figure():
    assert cme.FEEDBACK_WORDS_TARGET == 4500


def test_save_notes_a_feedback_over_the_target_with_the_words_per_part(tmp_path):
    questions = tmp_path / "fbq.md"
    questions.write_text(
        "%s\n\n### Question 1\n\n%s\n\n### Question 2\n\n%s\n"
        % (words(10), words(2000), words(990)),
        encoding="utf-8",
    )
    final = tmp_path / "fb.md"
    final.write_text(
        "## Case\n\n%s\n\n## Gap summary\n\n%s\n" % (words(1300), words(200)), encoding="utf-8"
    )
    warnings = []
    cme._sent_text_warnings(str(questions), str(final), None, warnings)
    assert warnings == [
        "the feedback as sent is 4,507 words over both messages, beyond the about 4,500 of "
        "feedback_live.md section 5 (a record, not a cut); words per part: questions' feedback: "
        "(opening) 10, Question 1 2,002, Question 2 992; final feedback: Case 1,301, "
        "Gap summary 202"
    ]


def test_a_feedback_within_the_target_gets_no_note(tmp_path):
    final = tmp_path / "fb.md"
    final.write_text("## Case\n\n%s\n" % words(4497), encoding="utf-8")
    questions = tmp_path / "fbq.md"
    questions.write_text("", encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(str(questions), str(final), None, warnings)
    assert warnings == []  # 4,498 words with the heading: within


def test_a_feedback_of_exactly_the_target_gets_no_note_and_one_word_more_does(tmp_path):
    final = tmp_path / "fb.md"
    final.write_text("%s\n" % words(4500), encoding="utf-8")
    warnings = []
    cme._sent_text_warnings(None, str(final), None, warnings)
    assert warnings == []
    final.write_text("%s\n" % words(4501), encoding="utf-8")
    cme._sent_text_warnings(None, str(final), None, warnings)
    assert len(warnings) == 1 and "is 4,501 words" in warnings[0]
