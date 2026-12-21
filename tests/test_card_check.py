"""Every card source-checked at preparation (issue #103, ADR 0017, rule 13): the checker is the
only route by which a card becomes `verified`. It writes one verdict line per card in its
evidence file (evidence_check.md §8); an author-written `status` is refused; `finish-prepare`
sends the checker back once for a card it did not settle (in either usage mode); `save` releases
only a verified card, with the checker's source and date, and never a dropped one."""

import json
import os
from pathlib import Path

import pytest

from examples import cme
from test_cards import CHECKED_SOURCE, Q_CARDS, card, kit_q, verdicts, with_cards
from test_finish_prepare import Next, evidence
from test_keys import Q_KEYS
from test_work_folder import rnd  # noqa: F401  (the fixture)

FERRITIN, LP, CASE_FACT = (
    "ferritin/iron-deficiency/threshold",
    "lumbar-puncture/thunderclap-headache/timing",
    "secretitis/excision/margin",
)


def no_content(text):
    return not any(
        s in text
        for s in (
            "CARD-SECRET",
            "CARD-CONTEXT",
            "erritin",
            "secretitis",
            "lumbar",
            "BSG",
            "SECRET-REASON",
        )
    )


# ---- reading a verdict line --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line, want",
    [
        (
            "- a/b/c | verified | ESC 2023, section 4 — https://x.org | 2023-08",
            {
                "verdict": "verified",
                "source": "ESC 2023, section 4 — https://x.org",
                "date": "2023-08",
            },
        ),
        (
            "* `a/b/c` | **verified** | SmPC, section 4.2 | 2024",
            {"verdict": "verified", "source": "SmPC, section 4.2", "date": "2024"},
        ),
        (
            "- a/b/c | dropped | contradicted: says 40 | tried: SmPC (reached)",
            {"verdict": "dropped", "reason": "contradicted: says 40", "contradicted": True},
        ),
        (
            "- a/b/c | dropped | not reached | tried: eMC (error); EMA (no text)",
            {"verdict": "dropped", "reason": "not reached", "contradicted": False},
        ),
        ("- a/b/c | dropped | not reached", {"verdict": None, "problem": "untried"}),
        ("- a/b/c | verified | ESC 2023", {"verdict": None, "problem": "out of form"}),  # no date
        (
            "- a/b/c | verified | ESC 2023 | 2023-08 | tried: ESC page (reached)",  # a note after it
            {"verdict": "verified", "source": "ESC 2023", "date": "2023-08"},
        ),
        ("- a/b/c | verified | ESC 2023 | recently", {"verdict": None, "problem": "out of form"}),
        ("- a/b/c | verified |  | 2023", {"verdict": None, "problem": "out of form"}),  # no source
        ("- a/b/c | confirmed | ESC | 2023", {"verdict": None, "problem": "out of form"}),
        (
            "- a/b/c | dropped | | tried: x",
            {"verdict": None, "problem": "out of form"},
        ),  # no reason
        ("- a/b/other | verified | ESC | 2023", {"verdict": None, "problem": "missing"}),
    ],
)
def test_reading_a_card_verdict(line, want):
    assert cme.card_verdict("## Cards\n\n%s\n" % line, "a/b/c") == want


def test_the_last_verdict_for_a_card_counts():
    text = "- a/b/c | dropped | not reached | tried: x\n\n- a/b/c | verified | ESC | 2023\n"
    assert cme.card_verdict(text, "a/b/c")["verdict"] == "verified"
    assert cme.card_verdict(None, "a/b/c") == {"verdict": None, "problem": "missing"}


# ---- only the checker makes a card verified ----------------------------------------------------------


def test_an_author_written_status_is_refused_by_the_lint(rnd):
    _, found = cme.round_cards(
        {"sealed_questions.md": Q_KEYS, "kit_questions.md": kit_q(card("Q1", status="verified"))}
    )
    assert (
        len(found) == 1 and "'status' is the checker's verdict" in found[0] and no_content(found[0])
    )
    rnd.write("sealed_questions.md", Q_KEYS)
    rnd.write("kit_questions.md", kit_q(card("Q1", status="verified")))
    r = rnd.run("keys", rnd.path, ok=False)
    assert r.returncode == 1 and any("'status'" in p for p in json.loads(r.stdout)["problems"])


def test_an_author_written_status_never_releases_a_card_at_save(rnd):
    with_cards(rnd)
    rnd.write("kit_questions.md", kit_q(card("Q1", status="verified"), Q_CARDS[1]))
    rnd.write("evidence_questions.md", "## Cards\n\n")  # and no checker said so
    out = rnd.save()
    assert out["cards"] == {
        "released": 1,
        "sealed": 0,
        "dropped": 0,
        "unchecked": 1,
    }  # the case's only
    assert [
        c["item"] for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]
    ] == ["case"]


def test_without_a_verdict_no_card_is_released(rnd):
    with_cards(rnd)
    os.remove(rnd.p("evidence_questions.md"))
    os.remove(rnd.p("evidence_case.md"))
    out = rnd.save()
    assert out["cards"] == {"released": 0, "sealed": 0, "dropped": 0, "unchecked": 3}
    assert any(
        "3 card(s) of the items graded were not released: no source check verified them" in w
        for w in out["warnings"]
    )
    assert rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"] == []
    assert no_content(json.dumps(out))


def test_a_dropped_card_is_never_released_and_a_verified_one_carries_the_checkers_source(rnd):
    with_cards(rnd)
    rnd.write(
        "evidence_questions.md",
        verdicts(LP) + "- %s | dropped | contradicted: SECRET-REASON | tried: BSG "
        "(reached)\n" % FERRITIN,
    )
    rnd.write(
        "evidence_case.md", "## Cards\n\n- %s | verified | Society X, 2024 | 2024\n" % CASE_FACT
    )
    out = rnd.save()
    assert out["cards"] == {"released": 2, "sealed": 0, "dropped": 1, "unchecked": 0}
    cards = {
        c["fact"]: c for c in rnd.read_json("publish", "data", "sessions", "S0001.json")["cards"]
    }
    assert set(cards) == {LP, CASE_FACT}
    assert (cards[LP]["source"], cards[LP]["date"], cards[LP]["status"]) == (
        CHECKED_SOURCE,
        "2021-05",
        "verified",
    )
    assert (cards[CASE_FACT]["source"], cards[CASE_FACT]["date"]) == ("Society X, 2024", "2024")
    assert no_content(json.dumps(out))
    rnd.write("B.md", "Reflection verbatim")
    anki = Path(rnd.close()["cards"]["anki"]).read_text(encoding="utf-8")
    assert (
        "CARD-SECRET-%s" % FERRITIN.replace("/", "-") not in anki
        and "Society X, 2024 (2024)" in anki
    )


def test_a_verdict_out_of_form_or_given_up_untried_is_not_a_verification(rnd):
    with_cards(rnd)
    rnd.write(
        "evidence_questions.md",
        "## Cards\n\n- %s | verified | %s\n- %s | dropped | not reached\n"
        % (FERRITIN, CHECKED_SOURCE, LP),
    )
    out = rnd.save()
    assert out["cards"] == {"released": 1, "sealed": 0, "dropped": 0, "unchecked": 2}


def test_draft_tells_the_examiner_how_many_cards_of_the_part_still_need_a_verdict(rnd):
    """A round without a checker (`--no-evidence`, a live round with no helper): the examiner checks
    the graded items' cards and writes their lines before `save` (evidence_self_check.md, evidence_check.md §8)."""
    from test_forms import answered
    from test_prepared_feedback import KIT_QUESTIONS, draft, marked

    answered(rnd, "questions")
    rnd.write(
        "kit_questions.md",
        KIT_QUESTIONS.replace(
            "## Listening", "## Cards\n\n%s\n## Listening" % "\n".join(Q_CARDS), 1
        ),
    )
    marked(rnd)
    out = draft(rnd, "questions")
    assert out["cards_unverified"] == 2 and no_content(json.dumps(out))
    rnd.write(
        "evidence_questions.md",
        verdicts(LP) + "- %s | dropped | contradicted: x | tried: y\n" % FERRITIN,
    )
    assert "cards_unverified" not in draft(rnd, "questions")


# ---- finish-prepare: the check is complete before the round is kept ---------------------------------


def carded(nxt, checked=None, extra=""):
    """Give each kit drafted in next/ one card per item, and each evidence file the verdicts
    `checked` returns for its part's fact keys (all verified when None)."""
    facts = {}
    for sealed, kit in cme.KIT_FOR.items():
        path = os.path.join("next", sealed)
        if not os.path.exists(nxt.p(path)):
            continue
        heads = cme.parse_key_headers(Path(nxt.p(path)).read_text(encoding="utf-8"), sealed)[0]
        cards = [
            card(kid, "drug/setting-%s/dose" % kid.lower(), topic=h["topic"])
            for kid, h in heads.items()
        ]
        text = Path(nxt.p(os.path.join("next", kit))).read_text(encoding="utf-8")
        block = "## Cards\n\n%s\n" % "\n".join(cards)
        text = (
            text.replace("## Listening", block + "## Listening", 1)
            if "## Listening" in text
            else text + block
        )
        nxt.write(os.path.join("next", kit), text)
        facts[sealed] = ["drug/setting-%s/dose" % kid.lower() for kid in heads]
    for sealed, ev in cme.EVIDENCE_FOR.items():
        if sealed in facts:
            lines = checked(facts[sealed]) if checked else verdicts(*facts[sealed])
            nxt.write(os.path.join("next", ev), lines + "\n" + evidence(0) + extra)
    return facts


@pytest.fixture
def nxt(tmp_path):
    return Next(tmp_path).setup()


def test_a_round_whose_cards_are_all_verified_is_stashed_with_their_counts(nxt):
    facts = carded(nxt)
    _, out = nxt.finish()
    assert out["stashed"] is True and out["recheck"] == []
    n = len(facts["sealed_questions.md"])
    assert out["cards"]["evidence_questions.md"] == {
        "cards": n,
        "verified": n,
        "dropped": 0,
        "waiting": 0,
        "missing": 0,
        "out_of_form": 0,
        "untried": 0,
        "unreached": 0,
    }
    assert out["cards"]["evidence_case.md"]["verified"] == 1


def test_a_card_without_a_verdict_sends_the_checker_back_once_then_is_held_back(nxt):
    carded(nxt, checked=lambda facts: verdicts(*facts[1:]))  # the first card has no line
    _, out = nxt.finish()
    assert out["stashed"] is False and out["revise"] is False
    assert out["recheck"] == ["evidence_questions.md", "evidence_case.md"]
    assert out["cards"]["evidence_questions.md"]["missing"] == 1 and "§8" in out["next"]
    assert "author" not in out["next"]
    _, out = nxt.finish("--revised")
    assert out["stashed"] is True
    assert any(
        w.startswith("evidence_questions.md: 1 of")
        and "will not be released (1 without a verdict)" in w
        for w in out["warnings"]
    )


def test_a_drop_without_another_route_tried_goes_back(nxt):
    carded(
        nxt,
        checked=lambda facts: verdicts(*facts[1:]) + "- %s | dropped | not reached\n" % facts[0],
    )
    _, out = nxt.finish()
    assert (
        "evidence_questions.md" in out["recheck"]
        and out["cards"]["evidence_questions.md"]["untried"] == 1
    )


def test_more_than_a_third_dropped_unreached_goes_back(nxt):
    def unreached(facts):
        return "".join("- %s | dropped | not reached | tried: eMC (error)\n" % f for f in facts)

    carded(nxt, checked=unreached)
    _, out = nxt.finish()
    assert set(out["recheck"]) == {"evidence_questions.md", "evidence_case.md"}


def test_contradicted_cards_are_final_and_the_round_is_kept(tmp_path):
    nxt = Next(tmp_path).setup()

    def contradicted(facts):
        return "".join(
            "- %s | dropped | contradicted: SECRET-REASON | tried: SmPC (reached)\n" % f
            for f in facts
        )

    carded(nxt, checked=contradicted)
    r, out = nxt.finish()
    assert out["stashed"] is True and out["recheck"] == []
    assert any(
        "will not be released" in w and "dropped by the source check" in w for w in out["warnings"]
    )
    assert "SECRET-REASON" not in r.stdout and "drug/setting" not in r.stdout


def test_economy_keeps_the_card_check(tmp_path):
    nxt = Next(tmp_path).setup(config={"usage": "economy"})
    assert nxt.read_json("next", "plan.json")["usage"]["evidence"] == "keys"
    carded(nxt, checked=lambda facts: verdicts(*facts[1:]))
    _, out = nxt.finish()
    assert out["stashed"] is False and "evidence_questions.md" in out["recheck"]
    assert out["cards"]["evidence_questions.md"]["missing"] == 1


def test_nothing_of_the_cards_is_printed(nxt):
    carded(nxt, checked=lambda facts: "- %s | dropped | SECRET-REASON\n" % facts[0])
    r, _ = nxt.finish()
    assert (
        "SECRET-REASON" not in r.stdout
        and "drug/setting" not in r.stdout
        and "CARD-SECRET" not in r.stdout
    )


# ---- the brief ------------------------------------------------------------------------------------------


def test_the_checker_brief_covers_cards_in_both_scopes():
    from conftest import SKILL

    text = Path(os.path.join(SKILL, "references", "evidence_check.md")).read_text(encoding="utf-8")
    section = text.split("## 8. Cards")[1]
    for words in (
        "| verified |",
        "| dropped |",
        "tried:",
        "guideline region",
        "never released",
        "only one who can make a card `verified`",
    ):
        assert words in section, words
    scope = text.split("### 1.1 Scope")[1].split("## 2.")[0]
    assert "`evidence_scope.md`" in scope  # the `keys` scope is a file of its own (issue #483)
    keys = Path(os.path.join(SKILL, "references", "evidence_scope.md")).read_text(encoding="utf-8")
    assert "Cards stay too" in keys.split("## 2.")[0]
    assert "`standards_cards.md`" in text
