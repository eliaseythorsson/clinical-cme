# SPDX-License-Identifier: MIT
"""Issue #682: the edges of conditions merged with #672, #674, #676 and #679 that the code review of
2026-12-19 could invert with every test still green. Each test here fails when its condition is
inverted as the issue names it: a value exactly at a limit, a zero, a first value kept, a count
that differs from its complement. Made-up text, hosts and figures only."""

import datetime as dt
import json

from conftest import load_engine, load_script
from examples import cme
from test_keys import Q_KEYS
from test_network import DAY, add, asked, learner, lines, rows
from test_turn import ANSWERS, Turns, at

E = load_engine()
TURN = "plugins/clinical-cme/skills/clinical-cme/scripts/turn.py"

# ---- #672: a card of a round prepared before one fact, one blank (cards.py)

STATEMENT_KEY = "examplomycin/secretitis"
OLD_CARD = {"fact": STATEMENT_KEY, "tags": ["T"], "source": "S", "date": "2024"}


def old_flaws(cloze, context="C."):
    return cme.card_flaws(dict(OLD_CARD, cloze=cloze, context=context), statements=True)


def test_an_old_kits_context_is_not_held_to_the_new_rule():
    """The context rule (#664) came with the new form: a statement's context that breaks it (more
    sentences than CONTEXT_SENTENCES_MAX, or a blank) is released as the old lint passed it."""
    long = " ".join("Sentence %d." % n for n in range(cme.CONTEXT_SENTENCES_MAX + 1))
    assert cme.context_flaws(long) and cme.context_flaws("A {{c1::x}}.")  # the new rule holds them
    assert old_flaws("One {{c1::x}}.", long) == []
    assert old_flaws("One {{c1::x}}.", "A {{c1::x}}.") == []
    # and a card in the new form is held to it
    new = dict(OLD_CARD, fact="a/b/c", cloze="One {{c1::x}}.", context=long)
    assert any("'context'" in f for f in cme.card_flaws(new))


def test_a_statement_at_exactly_its_limits_passes_and_one_over_does_not():
    def blanks(n):
        return " ".join("{{c%d::x}}" % i for i in range(1, n + 1)) + "."

    assert old_flaws(blanks(cme.STATEMENT_BLANKS_MAX)) == []
    assert any("blanks" in f for f in old_flaws(blanks(cme.STATEMENT_BLANKS_MAX + 1)))

    def sentences(n):
        return "A {{c1::x}}. " + " ".join("Sentence %d." % i for i in range(n - 1))

    assert old_flaws(sentences(cme.STATEMENT_SENTENCES_MAX)) == []
    assert any("sentences" in f for f in old_flaws(sentences(cme.STATEMENT_SENTENCES_MAX + 1)))


# ---- #679: the teaching blocks' count, and a first message printed twice


def test_prepared_feedback_counts_the_teaching_blocks_and_only_those(tmp_path):
    """Two teaching blocks and one finished block: the count is the teaching blocks', not the
    others' (with one of each the two cannot be told apart)."""
    block = "<!-- block: %s -->\nMade-up text %d for a test of the count.\n<!-- /block -->\n"
    draft = block % ("Q2 model", 1) + block % ("Q2.1 teach", 2) + block % ("Q2.2 teach", 3)
    (tmp_path / "draft.md").write_text(draft, encoding="utf-8")
    (tmp_path / "feedback.md").write_text("Nothing of the draft.\n", encoding="utf-8")
    out = cme.prepared_feedback(str(tmp_path), [])
    assert out["offered"] == 3 and out["teaching"] == 2


def test_a_first_message_printed_twice_is_filed_at_its_earliest_print_time(tmp_path):
    t = Turns(tmp_path).setup()
    t.begin("--at", at("08:00"))
    t.write("sealed_questions.md", Q_KEYS)
    t.turn("--at", at("08:01"))  # `present`: the questions printed; no `turn --sent`
    times = t.read_json("times.json")
    times["stamps"].append({"what": "sent:questions", "at": at("08:05")})  # printed again
    t.write("times.json", json.dumps(times))
    t.turn("--label", "answer", "--at", at("08:10"), input=ANSWERS)
    sent = [e for e in t.read_json("times.json")["stamps"] if e["what"] == "sent:questions"]
    assert [e["at"] for e in sent] == [at("08:01")] and sent[0]["by"] == "sent"


# ---- #676: a round's usage (clock.py, turn.py)


def test_the_settings_are_those_first_filed_when_a_setting_changes_between_two_filings(tmp_path):
    today = dt.date(2026, 12, 1)
    st = Turns(tmp_path).setup().read_ledger()
    first = E.usage_settings(st)
    sess = {"id": "S0001"}
    E.round_usage(st, sess, {}, today, {"requests": 1})
    assert sess["usage"]["settings"] == first
    st["config"]["helpers"] = not st["config"]["helpers"]
    assert E.usage_settings(st) != first  # the setting did change
    rec = E.round_usage(st, sess, {}, today, {"output": 2})
    assert rec["settings"] == first and rec["host"] == {"requests": 1, "output": 2}


def test_a_zero_is_a_count():
    assert E.usage_host_problems({"requests": 0, "helpers": {"count": 0}}) == []
    assert E.usage_host_problems({"phases": {"case": {"output": 0}}}) == []
    assert E.usage_host_problems({"requests": -1})


def test_a_phase_with_a_zero_count_is_left_out_of_the_engines_part():
    load = {
        "questions": {"words": 5, "messages": 1, "helpers": 0, "reads": {}},
        "case": {"words": 0, "messages": 0, "reads": {"a.md": 0}},
    }
    eng = E.usage_engine({"session": "S0001", "load": load}, "S0001")
    assert eng == {"words_sent": {"questions": 5}, "messages_sent": {"questions": 1}}
    assert E.usage_engine({"session": "S0001", "load": {"case": load["case"]}}, "S0001") is None


def test_a_marking_step_counts_under_the_part_being_marked():
    turn = load_script("turn_682", TURN)
    assert turn.usage_phase({"phase": turn.MARKING, "part": "questions"}) == "questions"
    assert turn.usage_phase({"phase": turn.MARKING, "part": "case"}) == "case"
    assert turn.usage_phase({"phase": turn.MARKING, "part": "final"}) == "case"


def test_a_models_name_at_exactly_the_limit_is_taken_and_one_longer_is_not():
    fits, long = "m" * E.USAGE_MODEL_MAX, "m" * (E.USAGE_MODEL_MAX + 1)
    assert E.usage_host_problems({"model": fits, "helpers": {"model": fits}}) == []
    assert len(E.usage_host_problems({"model": long})) == 1
    assert len(E.usage_host_problems({"helpers": {"model": long}})) == 1


# ---- #674: the network log's limits (network.py)


def padded(length):
    """One line of exactly `length` characters that names a host and an outcome."""
    line = json.dumps(asked("www.alpha-society.org"))
    return line + " " * (length - len(line))


def test_a_line_of_exactly_the_longest_length_is_read_and_one_longer_is_skipped():
    fits, long = padded(cme.NETWORK_LINE_MAX), padded(cme.NETWORK_LINE_MAX + 1)
    assert len(fits) == cme.NETWORK_LINE_MAX
    got, skipped = cme.read_lines([(fits, "round", None)])
    assert sum(got.values()) == 1 and skipped == 0
    assert cme.read_lines([(long, "round", None)]) == ({}, 1)


def test_exactly_as_many_lines_as_the_limit_are_read_and_the_next_is_skipped():
    line = json.dumps(asked("www.alpha-society.org"))
    text = lines(*[line] * cme.NETWORK_LINES_MAX)
    got, skipped = cme.read_lines([(text, "round", None)])
    assert sum(got.values()) == cme.NETWORK_LINES_MAX and skipped == 0
    got, skipped = cme.read_lines([(text + line + "\n", "round", None)])
    assert sum(got.values()) == cme.NETWORK_LINES_MAX and skipped == 1


def test_a_row_exactly_as_old_as_the_limit_is_kept_and_one_a_day_older_goes(tmp_path):
    w = learner(tmp_path, open_=False)
    st = w.read_ledger()
    day = dt.date.fromisoformat(DAY)

    def row(n, days, host):
        when = (day - dt.timedelta(days=days)).isoformat()
        return ["x.%d" % n, when, None, "checker", "round", "web_fetch", host, "ok", 1]

    st["network"] = {
        "log": [
            row(0, cme.NETWORK_DAYS + 1, "older.example.org"),
            row(1, cme.NETWORK_DAYS, "at-the-limit.example.org"),
        ],
        "declined": [],
    }
    w.write_ledger(st)
    w.open(today=DAY)
    w.write("network.jsonl", lines(asked("new.example.org")))
    add(w, "--add")
    hosts = [r["host"] for r in rows(w.read_json("publish", "data", "state.json"))]
    assert hosts == ["at-the-limit.example.org", "new.example.org"]
