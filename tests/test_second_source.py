# SPDX-License-Identifier: MIT
"""Issue #796 (spec #793, decision 12): two claims that a reader judged to state the same fact, from
independent sources and each confirmed by a reading that did not write it, corroborate each other.
That releases what waits for a second source and nothing else. Walkthroughs on a made-up bank, read
by what each claim may do after every step; widgets, no real article."""

import json

import pytest

from examples import cme
from test_claims_checks import claim as round_claim
from test_claims_checks import folder_with, jsonl, write
from test_claims_format import claim, review

READER, WRITER, OTHER = "ab" * 8, "cd" * 8, "ef" * 8
PAPER_A = {
    "source": {"title": "Widgets reviewed", "body": "Widget Quarterly", "year": 2029},
    "url": "https://example.org/a",
    "authors": ["Dahl CB", "Berg A"],
    "ids": ["doi:10.1000/a"],
    "rests_on": ["doi:10.1000/trial.1"],
}
PAPER_B = {
    "source": {"title": "How widgets work", "body": "Practical Widgets", "year": 2030},
    "url": "https://example.org/b",
    "authors": ["Eklund F"],
    "ids": ["doi:10.1000/b"],
    "rests_on": ["doi:10.1000/trial.2"],
}


def pair(a=None, b=None, **both):
    """A bank of two tier 3 claims of one fact in two sub-topics, written by one round."""
    rows = []
    for cid, point, paper, own in (
        ("A", "RHEUM-01b", PAPER_A, a or {}),
        ("B", "RENAL-02c", PAPER_B, b or {}),
    ):
        fields = {**dict(tier=3, type="review", round=WRITER), **paper, **both, **own}
        rows.append(claim(cid, point, **{k: v for k, v in fields.items() if v is not None}))
    return cme.new_bank([cme.claim_record(c) for c in rows])


def read(cid, who=READER, same_as=None, verdict="agree", date="2026-12-24"):
    point = "RHEUM-01b" if cid == "A" else "RENAL-02c"
    reading = {"claim": cid, "point": point, "round": who, "date": date, "verdict": verdict}
    if same_as:
        reading["same_as"] = same_as
    if verdict == "disagree":
        reading["says"] = "The page says the other way round."
    return {"type": "read", "reading": reading}


def steps(bank, *actions):
    for a in actions:
        bank = cme.claims_reduce(bank, a, clinicians={"elias"})
        assert bank["log"][0]["kind"] == "done", bank["log"][0]
    return bank


def both(bank):
    """Both read by a reader, who judges them one fact."""
    return steps(bank, read("A"), read("B", same_as="A@RHEUM-01b"))


def uses(bank):
    out = []
    for c in bank["claims"]:
        u = cme.claim_uses(bank, c["id"])
        out.append(
            c["id"] + "".join(k[0].upper() if u[k] else "-" for k in ("key", "teach", "card"))
        )
    return " ".join(out)


def files_ok(bank):
    """Every claim as its bank file would hold it passes the entry check."""
    for c in bank["claims"]:
        line = cme.claim_line({k: v for k, v in c.items() if k not in cme.CLAIM_PRIVATE})
        assert cme.read_bank_file(line)[1] == []


def test_two_confirmed_claims_of_one_fact_from_independent_sources_carry_a_key():
    bank = steps(pair(), read("A"))
    assert uses(bank) == "A-TC B-T-"  # as before: a tier 3 claim read once teaches and is carded
    bank = steps(bank, read("B", same_as="A@RHEUM-01b"))
    assert uses(bank) == "AKTC BKTC"  # no signature, and the two lie in different sub-topics
    assert set(bank["changed"]) == {"A", "B"}  # both files are to be written
    held = {c["id"]: c["same_fact"][0] for c in bank["claims"]}
    assert (held["A"]["claim"], held["B"]["claim"]) == ("B", "A")  # which corroborates which
    assert held["A"]["counts"] is held["B"]["counts"] is True
    files_ok(bank)


def test_the_judgement_counts_only_once_both_are_confirmed():
    bank = steps(pair(), read("B", same_as="A@RHEUM-01b"))
    assert uses(bank) == "A-T- B-TC"
    assert uses(steps(bank, read("A", OTHER))) == "AKTC BKTC"


def test_a_shared_label_settles_nothing():
    bank = steps(pair(fact="how widgets are cleared"), read("A"), read("B"))
    assert uses(bank) == "A-TC B-TC"


def test_the_round_that_wrote_a_claim_judges_nothing():
    bank = pair(b={"round": OTHER})
    out = cme.claims_reduce(bank, read("B", OTHER, "A@RHEUM-01b"))
    assert out["log"][0]["kind"] == "refused" and out["claims"] == bank["claims"]
    bank = steps(bank, read("A"), read("B", WRITER, "A@RHEUM-01b"))  # the round that wrote A
    assert uses(bank) == "A-TC B-TC"


@pytest.mark.parametrize(
    "a, b, why",
    [
        ({"authors": ["Berg A"]}, {"authors": ["Eklund F", "Bérg AK"]}, "author"),
        ({"authors": ["Berg, Anna"]}, {"authors": ["Anna Berg"]}, "author"),
        ({"authors": ["WS"]}, {"authors": ["ws"]}, "author"),
        ({}, {"rests_on": ["doi:10.1000/TRIAL.1"]}, "in common"),
        ({"rests_on": ["WS widgets 2031"]}, {"rests_on": ["ws Widgets-2031"]}, "in common"),
        ({}, {"rests_on": ["doi:10.1000/a"]}, "one rests on the other"),
        ({"rests_on": ["doi:10.1000/B"]}, {}, "one rests on the other"),
        (
            {"rests_on": ["Practical widgets 2030"]},
            {
                "tier": 1,
                "type": None,
                "source": {**PAPER_B["source"], "title": "Practical widgets 2030"},
            },
            "one rests on the other",
        ),
        ({"authors": None}, {}, "not known"),
        ({}, {"authors": None}, "not known"),
        ({"rests_on": None}, {}, "not known"),
        ({}, {"rests_on": None}, "not known"),
        ({"ids": None}, {}, "not known"),  # B's paper may rest on it, and nothing shows it
        ({"rests_on": ["pmid:12"]}, {"ids": ["doi:10.1000/b", "pmid:13"]}, "compared"),
        ({"source": PAPER_B["source"]}, {}, "same document"),
        ({"url": "https://doi.org/10.1000/b"}, {}, "same document"),
        ({"ids": ["doi:10.1000/b"]}, {}, "same document"),
        ({"ids": ["doi:10.1000/B%2Ev2"]}, {}, "same document"),  # encoded, and a later version
        ({"url": "https://www.example.org/b/"}, {}, "same document"),
        # two editions of one document, on either side: a Cochrane review, a preprint
        (
            {"ids": ["doi:10.1000/WID1234.pub2"]},
            {"ids": ["doi:10.1000/WID1234.pub3"]},
            "same document",
        ),
        ({"ids": ["doi:10.1000/pre.7v1"]}, {"ids": ["doi:10.1000/pre.7v2"]}, "same document"),
        (
            {"rests_on": ["doi:10.1000/WID1234.pub2"]},
            {"rests_on": ["doi:10.1000/WID1234.pub3"]},
            "in common",
        ),
        # one trial or guideline named in two forms, or one resting on the other
        ({"rests_on": ["NCT01234567"]}, {}, "compared"),
        ({"rests_on": ["WIDGET-1 trial"]}, {}, "compared"),
        ({"rests_on": ["WS widgets 2031"]}, {"rests_on": ["Widget Society 2031"]}, "compared"),
        ({"rests_on": ["WS widgets 2031"]}, {"rests_on": []}, "compared"),
        ({"rests_on": ["doi:10.1000/x%28a%29"]}, {"rests_on": ["doi:10.1000/x(a)"]}, "in common"),
        ({"rests_on": ["doi:10.1000/ws"]}, {"tier": 1, "type": None, "ids": None}, "not known"),
        ({"ids": ["doi:10.1000/a"]}, {"ids": ["pmid:7"], "rests_on": []}, "compared"),
        ({"rests_on": ["doi:10.1000/ws"]}, {"ids": ["pmid:7"], "rests_on": []}, "compared"),
        ({"rests_on": []}, {"ids": ["pmid:7"], "rests_on": []}, "compared"),
        (
            {"ids": ["doi:10.1000/a", "pmid:8"], "rests_on": ["pmid:7"]},
            {"rests_on": []},
            "compared",
        ),
        ({}, {"authors": ["Widget Society"]}, "authors cannot be compared"),  # its panel: unknown
    ],
)
def test_sources_not_shown_to_be_independent_count_as_one(a, b, why):
    bank = both(pair(a, b))
    assert not cme.claim_uses(bank, "A")["key"]
    one, two = bank["claims"]
    assert why in cme.claim_not_independent(one, two)
    assert why in cme.claim_not_independent(two, one)
    assert one["same_fact"][0]["counts"] is False
    files_ok(bank)


@pytest.mark.parametrize(
    "a, b",
    [
        ("Smith AB", "Smith A B"),
        ("Smith AB", "Smith A. B."),
        ("Smith AB", "Smith, AB"),
        ("Smith AB", "Smith AB, MD"),
        ("Smith AB", "Smith MD"),  # a degree, or his initials
        ("Smith AB", "Smith AB Jr"),
        ("Smith AB", "Dr Smith AB"),
        ("Smith AB", "smith ab"),
        ("Smith AB", "A. B. Smith"),
        ("Smith AB", "Smith B"),
        ("Smith JP", "Smith J-P"),
        ("Smith JP", "Smith J.-P."),
        ("Smith J", "Smith John"),
        ("Silva A", "Silva ABCD"),
        ("van der Berg A", "Anna van der Berg"),
        ("van der Berg A", "Berg A"),
        ("van der Berg A", "Vanderberg A"),
        ("Garcia-Lopez M", "Garcia Lopez M"),
        ("Garcia-Lopez M", "Garcia M"),
        ("O'Brien K", "O\u2019Brien K"),
        ("O'Brien K", "O Brien K"),
        ("Sørensen P", "Sorensen P"),
        ("Müller P", "Mueller P"),
        ("Müller P", "Muller P"),
        ("Kowalski Ł", "Kowalski L"),
        ("Þórsson Þ", "Thorsson T"),
        ("Ågård B", "Aagaard B"),
        ("WHO", "World Health Organization"),
        ("Widget Society", "The Widget Society"),
        ("Smith AB", "Widget Society UK"),
        ("Smith AB", "NICE UK"),
        ("Smith AB", "Smith FRCP"),
        ("Djordjevic A", "\u0110or\u0111evi\u0107 A"),
        ("Djordjevic A", "\u0110ordjevic A"),
        ("Smith AB", "Infectious Diseases IDSA"),
        ("Smith AB", "Cochrane Airways UK"),
        ("Smith AB", "Widget Airways UK"),
    ],
)
def test_one_author_in_two_spellings_is_never_two_people(a, b):
    bank = both(pair({"authors": [a]}, {"authors": ["Dahl CB", b]}))
    assert uses(bank) == "A-TC B-TC"
    assert "author" in cme.claim_not_independent(*bank["claims"])


@pytest.mark.parametrize(
    "a, b, same",
    [
        ("Give 5 mg once daily.", "Take 5.0 mg once daily.", True),
        ("Give 5 mg once a day.", "Give 5 mg daily.", True),
        ("Give 5 mg twice a week.", "Give 5 mg twice weekly.", True),
        ("Give 5 mg once a day.", "Give 5 mg once a week.", False),
        ("Give 1,500 \u00b5g.", "Give 1500 mcg.", True),
        ("Give 5\u201310 mg.", "Give 5-10 mg.", True),
        ("Widgets are cleared.", "They clear widgets.", True),
        ("Give 5 mg once daily.", "Give 50 mg once daily.", False),
        ("Give 5 mg once daily.", "Give 5 mg twice daily.", False),
        ("Give 5 mg.", "Give 5 \u00b5g.", False),
        ("Give 0,125 mg.", "Give 125 mg.", False),
        ("Give 5 mg for 7 days.", "Give 7 mg for 5 days.", False),
        ("Give 5 mg/kg.", "Give 5 mg.", False),
        ("Give it below 1.8.", "Give it above 1.8.", False),
        ("Give it below 1.8.", "Give it at 1.8.", False),
        ("Give it q8h.", "Give it q12h.", False),
        ("Above 10\u2075 units.", "Above 105 units.", False),
        ("An excess of \u22125 units.", "An excess of 5 units.", False),
        ("Give 5 mg.", "Give a little.", False),
        ("Give 5 mg.", "Give 5 mg, for up to 48 hours.", False),  # one says more
        ("Halve the amount.", "Double the amount.", False),
        ("Give .5 mg daily.", "Give 5 mg daily.", False),
        ("Give .5 mg daily.", "Give 0.5 mg daily.", True),
        ("Give \u00b75 mg daily.", "Give 5 mg daily.", False),
        ("Give 5 mg b.i.d.", "Give 5 mg t.i.d.", False),
        ("Give 5 mg b.i.d.", "Give 5 mg bid.", True),
        ("Give 5 mg b. i. d.", "Give 5 mg t. i. d.", False),
        ("Give 5 mg a day.", "Give 5 mg an hour.", False),
        ("Give 5 mg a day.", "Give 5 mg/day.", True),
        ("Give 5 mg per day.", "Give 5 mg per hour.", False),
        ("Act when greater than or equal to 5.", "Act when less than or equal to 5.", False),
        ("Act at more than about 5.", "Act at less than about 5.", False),
        ("Act above a level of 5.", "Act below a level of 5.", False),
        ("Act at \u2a7e 5.", "Act at \u2a7d 5.", False),
        ("Act at \u2a7e 5.", "Act at at least 5.", True),
        ("Act at \u226f 5.", "Act at \u226e 5.", False),
        ("Treat those older than 65.", "Treat those younger than 65.", False),
        ("Give 5 mg at least.", "Give 5 mg at most.", False),
        ("Act when not above 5.", "Act when above 5.", False),
        ("Act when it isn't above 5.", "Act when it is above 5.", False),
        ("Give 5 mg.", "Do not give 5 mg.", False),
        (
            "Give 5 mg in the morning and 10 mg in the evening.",
            "Give 5 mg in the evening and 10 mg in the morning.",
            False,
        ),
        ("Cut it by 5 mg.", "Cut it to 5 mg.", False),
        ("Give a bi-weekly amount.", "Give a weekly amount.", False),
        ("Act at a low-grade 5.", "Act at a high-grade 5.", False),
        ("Give 5 mg every other day.", "Give 5 mg every day.", False),
        ("Give 5 mg every second day.", "Give 5 mg every third day.", False),
        ("Give 5 mg within 3 hours.", "Give 5 mg after 3 hours.", False),
        ("Give 5 mg qam.", "Give 5 mg qpm.", False),
    ],
)
def test_figures_that_differ_are_never_one_fact(a, b, same):
    bank = both(pair({"statement": a}, {"statement": b}, kind="mechanism"))
    assert cme.claim_figures_agree(*bank["claims"]) is same
    assert [e["counts"] for c in bank["claims"] for e in c["same_fact"]] == [same, same]
    dose = both(pair({"statement": a}, {"statement": b}, kind="dose"))
    alike = same and a != "Widgets are cleared."  # no figure: not comparable
    for cid in "AB":
        now = cme.claim_uses(dose, cid, signed_only=True)
        assert not now["key"] and not now["card"]  # judged one fact or not, it is no signature
        assert now["teach"] is alike
        # each has been read twice (#840): what it lacked is the second source, with its figures
        now = cme.claim_uses(dose, cid)
        assert [now[k] for k in ("key", "teach", "card")] == [alike] * 3


@pytest.mark.parametrize(
    "a, b",
    [
        ({"rests_on": []}, {"rests_on": []}),
        ({"ids": None, "url": "https://doi.org/10.1000/a"}, {}),
        ({"authors": ["Berg A"]}, {"authors": ["Berg B", "Bergman A"]}),
        ({}, {"tier": 1, "type": "guideline"}),
        ({"authors": ["Smith AB"]}, {"authors": ["Smith CD", "Þórsson Þ"]}),
        ({"ids": ["pmid:7"], "rests_on": ["pmid:12"]}, {"ids": ["pmid:8"], "rests_on": []}),
    ],
)
def test_independent_sources_are_told_from_what_the_claims_say(a, b):
    bank = both(pair(a, b))
    assert cme.claim_not_independent(*bank["claims"]) is None
    assert cme.claim_uses(bank, "A")["key"] is True


@pytest.mark.parametrize(
    "lost, stands",
    [
        (review("B", agree=False), "B---"),
        (read("B", OTHER, verdict="disagree"), "B---"),
        ({"type": "dispute", "who": "x", "id": "B"}, "B-T-"),
    ],
)
def test_losing_one_of_the_two_takes_the_standing_back(lost, stands):
    bank = steps(both(pair()), lost)
    assert uses(bank) == "A-TC " + stands
    assert "A" in bank["changed"] and bank["claims"][0]["same_fact"][0]["counts"] is False
    # settled by a physician, it corroborates again
    assert cme.claim_uses(steps(bank, review("B")), "A")["key"] is True


def test_a_new_edition_that_lapses_one_takes_the_standing_back():
    guideline = dict(tier=1, type="guideline", kind="recommendation")
    bank = both(pair({}, guideline))
    assert cme.claim_uses(bank, "A")["key"]
    bank = steps(bank, {"type": "new_edition", "source": "How widgets work"})
    assert uses(bank) == "A-TC B---"


def test_an_edit_ends_the_judgement_and_what_was_said_of_another_document():
    edit = {"type": "edit", "who": "elias", "id": "B", "at": "2026-12-25", "sign": True}
    bank = steps(both(pair()), dict(edit, fields={"statement": "Widgets are cleared by hand."}))
    assert not cme.claim_uses(bank, "A")["key"]
    assert not any("same_fact" in c for c in bank["claims"])
    assert bank["claims"][1]["authors"] == ["Eklund F"]
    bank["claims"][1]["endorsed"] = True
    bank = steps(bank, dict(edit, fields={"url": "https://example.org/elsewhere"}))
    assert not {"authors", "ids", "rests_on", "endorsed"} & set(bank["claims"][1])


def test_an_edit_ends_the_judgement_whatever_day_it_is_dated():
    # made on the 20th, merged after the reading of the 24th: the reader read the old words
    edit = {"type": "edit", "who": "elias", "id": "B", "at": "2026-12-20", "sign": True}
    edit["fields"] = {"statement": "Widgets are never cleaned."}
    bank = steps(both(pair()), edit)
    assert not any("same_fact" in c for c in bank["claims"]) and uses(bank) == "A-TC B-TC"
    assert set(bank["changed"]) == {"A", "B"} and "A" in bank["alike"]  # both files are written
    # with B's file alone at hand, A keeps its note of the pair, and nothing rests on it
    a, b = both(pair())["claims"]
    alone = steps(cme.new_bank([b]), edit)["claims"][0]
    late = cme.new_bank([a, alone])
    assert uses(late) == "A-TC B-TC"
    assert not any("same_fact" in c for c in cme.claims_same_fact(late)[0]["claims"])


def test_a_judgement_of_words_edited_since_counts_for_nothing():
    edit = {"type": "edit", "who": "elias", "id": "B", "at": "2026-12-24", "sign": True}
    bank = steps(pair(), dict(edit, fields={"locator": "p. 2"}), read("A"))
    bank = steps(bank, read("B", same_as="A@RHEUM-01b", date="2026-12-23"))
    assert uses(bank) == "A-TC B-TC"
    assert uses(steps(bank, read("B", OTHER, "A@RHEUM-01b", date="2026-12-25"))) == "AKTC BKTC"


def test_a_contested_claim_stays_contested():
    bank = steps(pair(), read("A", verdict="disagree"), read("B", same_as="A@RHEUM-01b"))
    bank = steps(bank, read("A", OTHER, "B@RENAL-02c"))
    assert bank["claims"][0]["standing"] == "contested" and uses(bank) == "A--- B-TC"


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "dose"},
        {"kind": "threshold"},
        {"kind": "recommendation", "statement": "Give 5 mg."},
    ],
)
def test_no_second_source_releases_a_figure_from_its_own_readings(fields):
    # what a figure needs of its own (a signature, or two readings that agree: #840) it still needs
    lone = pair(**fields)
    bank = both(lone)
    assert cme.claim_uses(bank, "A")["teach"] is True  # the second source it lacked
    a = dict(bank["claims"][0], standing="checked", corroborated_by=[], readings=[])
    alone = {**bank, "claims": [a, bank["claims"][1]]}
    now = cme.claim_uses(alone, "A")
    assert now["teach"] and not now["key"] and not now["card"]
    signed = steps(bank, review("A"))
    assert cme.claim_uses(signed, "A")["key"] is True


def test_a_second_claim_that_is_not_at_hand_corroborates_nothing():
    bank = both(pair())
    a, b = bank["claims"]
    alone = cme.new_bank([a])
    assert a["same_fact"][0]["counts"] is True and uses(alone) == "A-TC"
    assert cme.claims_same_fact(alone)[1] == []  # the bank's note is left: it decides nothing
    gone = steps(cme.new_bank([b]), review("B", agree=False))  # a job that holds B's file alone
    whole = cme.new_bank([a] + gone["claims"])
    assert not cme.claim_uses(whole, "A")["key"]  # before any tool has worked it out again
    whole, changed = cme.claims_same_fact(whole)
    assert changed == ["A"] and whole["claims"][0]["same_fact"][0]["counts"] is False
    assert cme.claims_same_fact(whole) == (whole, [])
    # nor is a judgement kept of a claim that nobody can look at
    bank = steps(cme.new_bank([b]), read("B", OTHER, "A@RHEUM-01b"))
    assert [e["claim"] for e in bank["claims"][0]["same_fact"]] == ["A"]  # the one it had
    fresh = cme.new_bank([{k: v for k, v in b.items() if k != "same_fact"}])
    assert "same_fact" not in steps(fresh, read("B", OTHER, "A@RHEUM-01b"))["claims"][0]


def test_a_judgement_on_one_claim_alone_counts_for_nothing():
    a, b = both(pair())["claims"]
    b = {k: v for k, v in b.items() if k != "same_fact"}
    assert uses(cme.new_bank([a, b])) == "A-TC B-TC"


def test_this_rounds_own_different_reading_of_the_other_holds_it_back():
    bank = steps(both(pair()), review("B"), read("B", OTHER, verdict="disagree"))
    assert bank["claims"][1]["standing"] == "signed"  # it stays signed, and A stays corroborated
    assert cme.claim_uses(bank, "A")["key"] is True
    assert cme.claim_uses(bank, "A", OTHER)["key"] is False


def test_the_new_fields_are_checked_and_same_fact_is_the_banks_own():
    c = claim("c1", authors=["Berg A"], ids=["doi:10.1000/a", "pmid:12"])
    assert cme.claim_problems(c, submission=True) == []
    entry = {
        "claim": "c2",
        "point": "RHEUM-01b",
        "round": READER,
        "date": "2026-12-24",
        "counts": True,
    }
    assert cme.claim_problems(dict(c, same_fact=[entry])) == []
    assert (
        "never in a submission"
        in cme.claim_problems(dict(c, same_fact=[entry]), submission=True)[0]
    )
    for bad in (
        {"authors": []},
        {"authors": "Berg A"},
        {"authors": ["Berg A", "et al."]},
        {"authors": ["x" * 81]},
        {"ids": []},
        {"ids": ["10.1000/a"]},
        {"ids": ["pmid:1", "pmid:2"]},
        {"same_fact": []},
        {"same_fact": [dict(entry, claim="c1")]},
        {"same_fact": [entry, entry]},
        {"same_fact": [dict(entry, counts="yes")]},
    ):
        assert cme.claim_problems(dict(c, **bad)), bad
    good = {
        "claim": "c1",
        "point": "RHEUM-01b",
        "round": READER,
        "date": "2026-12-24",
        "verdict": "agree",
    }
    assert cme.claim_reading_problems(dict(good, same_as="c2@RHEUM-01b")) == []
    for bad in (dict(same_as="c1@RHEUM-01b"), dict(same_as="c2"), dict(same_as=["c2"])):
        assert cme.claim_reading_problems(dict(good, **bad)), bad
    disagree = dict(good, verdict="disagree", says="Less.", same_as="c2@RHEUM-01b")
    assert cme.claim_reading_problems(disagree)


# ---------------------------------------------------------------- in a round


def played(tmp_path, same_as, plan_claims=(), a=None, b=None):
    """What finish-prepare makes of Q1's key on two tier 3 claims the checker confirmed."""
    papers = [
        dict(tier=3, type="review", **{**p, **(x or {})}) for p, x in ((PAPER_A, a), (PAPER_B, b))
    ]
    rows = [round_claim("qc1", **papers[0]), round_claim("qc2", **papers[1])]
    folder = folder_with(tmp_path, rows + list(plan_claims), plan_claims=plan_claims)
    verdicts = [{"id": "qc1", "verdict": "confirmed"}, {"id": "qc2", "verdict": "confirmed"}]
    if same_as is not None:
        verdicts[1]["same_as"] = same_as
    cme.checks_inputs(folder, "sealed_questions.md")
    write(folder, "claims_verdicts_questions.jsonl", jsonl(verdicts))
    write(folder, "solver_questions.jsonl", jsonl([{"end": True}]))
    write(folder, "item_check_questions.jsonl", jsonl([{"end": True}]))
    return folder, cme.checks_compose(folder, {}, "2026-12-24")


@pytest.mark.parametrize(
    "same_as, b, marked",
    [
        ("qc1", {}, 0),
        (None, {}, 1),  # nobody judged them one fact
        ("qc9", {}, 1),
        (["qc1"], {}, 1),
        ("qc1", {"authors": ["Berg A"]}, 1),
        ("qc1", {"authors": 7}, 1),  # out of form: the claim is kept, its source is not known
    ],
)
def test_a_rounds_key_rests_on_two_independent_reviews(tmp_path, same_as, b, marked):
    _, out = played(tmp_path, same_as, b=b)
    assert out["keys_not_signed"] == marked


def bank_entry(cid, paper, key, standing="corroborated", alike=None, **more):
    may = {"key": key, "teach": True, "card": True, "why": []}
    same = round_claim("x")["statement"]
    c = claim(cid, standing=standing, tier=3, type="review", statement=same, **paper, **more)
    if alike:
        entry = {"claim": alike, "point": "RHEUM-01b", "round": READER, "date": "2026-12-20"}
        c["same_fact"] = [dict(entry, counts=True)]
    return dict(c, uses=dict(may), if_confirmed=dict(may), reread=True)


@pytest.mark.parametrize("verdict", ["changed", "overstated", "confirmed", "unreachable", None])
@pytest.mark.parametrize("standing", ["corroborated", "signed"])
def test_a_claim_this_round_read_differently_corroborates_no_other(verdict, standing):
    signed = {"signed": "2026-01-01"} if standing == "signed" else {}
    said = {"b2": {"id": "b2", "verdict": verdict, "says": "other"}} if verdict else {}
    good = verdict not in ("changed", "overstated")
    # a new claim of the round, judged to state what the bank's claim does
    new = round_claim("qc1", tier=3, type="review", **PAPER_A)
    b2 = bank_entry("b2", PAPER_B, False, standing, **signed)
    now = {"qc1": {"id": "qc1", "verdict": "confirmed", "same_as": "b2"}, **said}
    assert cme.checks_uses({"b2": b2}, [new], now, "2026-12-24")["qc1"]["key"] is good
    # a pair of the bank, whose uses the plan worked out before this round read
    pool = {
        "b1": bank_entry("b1", PAPER_A, True, alike="b2"),
        "b2": bank_entry("b2", PAPER_B, True, standing, alike="b1", **signed),
    }
    for one in ({}, {"b1": {"id": "b1", "verdict": "confirmed"}}):
        out = cme.checks_uses(pool, [], {**said, **one}, "2026-12-24")
        assert out["b1"]["key"] is good and out["b2"]["key"] is good
        assert good or cme.CLAIM_KEY_ONLY_WHY in out["b1"]["why"]


def test_only_a_confirmed_claims_judgement_counts_and_earlier_pairs_stay():
    b1 = bank_entry("b1", PAPER_A, False)
    new = round_claim("qc1", tier=3, type="review", **PAPER_B)
    judged = {"id": "b1", "same_as": "qc1"}
    for verdict, key in (("confirmed", True), ("unreachable", False), ("changed", False)):
        said = {"qc1": {"id": "qc1", "verdict": "confirmed"}, "b1": dict(judged, verdict=verdict)}
        assert cme.checks_uses({"b1": b1}, [new], said, "2026-12-24")["qc1"]["key"] is key
    # a third source, judged later: the pair with the first is still there
    third = {**PAPER_A, "authors": ["Falk G"], "ids": ["doi:10.1000/c"], "rests_on": []}
    third.update(source={**PAPER_A["source"], "title": "Third"}, url="https://example.org/c")
    fields = {"tier": 3, "type": "review", "round": WRITER, **third}
    bank = both(pair())
    bank = cme.new_bank(bank["claims"] + [cme.claim_record(claim("C", "RHEUM-01b", **fields))])
    bank = steps(bank, read("A", OTHER, "C@RHEUM-01b"))
    assert [e["claim"] for e in bank["claims"][0]["same_fact"]] == ["B", "C"]


def test_a_rounds_claims_keep_what_is_sound_and_never_endorse_themselves(tmp_path):
    bad = {"authors": ["Berg A", "et al."], "endorsed": True, "same_fact": [], "point": "RHEUM-01b"}
    folder, _ = played(tmp_path, None, a=bad, b={"point": "RHEUM-01b"})
    parts = {}
    out, counts = cme.checks_submission(folder, cme.parse_date("2026-12-24"), parts)
    assert counts["written"] == 2 and counts["out_of_form"] == 0
    assert "authors" not in out[0] and "endorsed" not in out[0] and "same_fact" not in out[0]
    assert out[0]["rests_on"] == PAPER_A["rests_on"] and out[1]["authors"] == ["Eklund F"]


def test_the_checkers_judgement_goes_to_the_bank_with_its_reading(tmp_path):
    rows = []
    for cid, paper in (("b1", PAPER_A), ("b2", PAPER_B)):
        c = claim(cid, **dict(tier=3, type="review", **paper))
        rows.append(
            dict(c, uses={"key": False, "teach": True, "card": False, "why": []}, reread=True)
        )
    folder = folder_with(tmp_path, [round_claim("qc1")], plan_claims=rows)
    cme.checks_inputs(folder, "sealed_questions.md")
    verdicts = [{"id": i, "verdict": "confirmed"} for i in ("qc1", "b1", "b2")]
    verdicts[1]["same_as"] = "qc1"  # the bank holds no such claim: the reading goes without it
    verdicts[2]["same_as"] = "b1"
    write(folder, "claims_verdicts_questions.jsonl", jsonl(verdicts))
    out, _ = cme.checks_readings(folder, cme.parse_date("2026-12-24"), READER, {})
    assert [(r["claim"], r.get("same_as")) for r in out] == [("b1", None), ("b2", "b1@RHEUM-01b")]
    kept = [{k: v for k, v in c.items() if k not in ("uses", "reread")} for c in rows]
    text = "".join(json.dumps(r) + "\n" for r in out)
    assert cme.read_readings_file(text, claims={c["id"]: c for c in kept})[1] == []
    bank = cme.new_bank([cme.claim_record(c) for c in kept])
    assert uses(steps(bank, *({"type": "read", "reading": r} for r in out))) == "b1KTC b2KTC"


# ---------------------------------------------------------------- in a learner's own bank (#837)


def test_a_rounds_judgement_reaches_both_files_of_a_private_bank():
    files = {}
    for c in pair()["claims"]:
        claim_ = {k: v for k, v in c.items() if k not in cme.CLAIM_PRIVATE}
        files[cme.bank_path(claim_["point"])] = cme.claim_line(claim_) + "\n"
    out = dict.fromkeys(cme.BANK_OUT_LISTS, [])

    def merged(files, *actions):
        doc = dict(out, kind=cme.BANK_OUT_KIND, id="x", readings=[a["reading"] for a in actions])
        doc["checksum"] = cme.bank_out_checksum(doc)
        rels = cme.bank_rels(doc)
        changed, counts = cme.bank_merge({r: files[r] for r in rels if r in files}, doc)
        assert counts["readings"] == len(actions) and counts["refused"] == 0
        return dict(files, **changed), rels

    def counts(files):
        rows = [json.loads(files[p]) for p in sorted(p for p in files if p.startswith("claims/"))]
        return {c["id"]: [e["counts"] for e in c.get("same_fact") or []] for c in rows}

    one, _ = merged(files, read("A"))
    two, rels = merged(one, read("B", same_as="A@RHEUM-01b"))  # A's file is fetched for it
    assert cme.bank_path("RHEUM-01b") in rels and counts(two) == {"A": [True], "B": [True]}
    lost, _ = merged(two, read("A", OTHER, verdict="disagree"))
    assert counts(lost)["A"] == [False]
    again, _ = merged(lost, read("B", OTHER, "A@RHEUM-01b"))  # with both at hand, both are right
    assert counts(again) == {"A": [False], "B": [False]}
    # B's sub-topic read alone, by a round that has not A's file: A's note there is not believed
    rows = [json.loads(lost[cme.bank_path("RENAL-02c")])]
    assert rows[0]["same_fact"][0]["counts"] is True
    assert uses(cme.bank_from_files(rows)) == "B-TC"


def test_a_bank_that_holds_one_id_in_two_files_keeps_both_lines():
    """An id names one claim; where a bank is broken already, a merge never writes one over the other."""
    rows = [{k: v for k, v in c.items() if k not in cme.CLAIM_PRIVATE} for c in pair()["claims"]]
    rows[1]["id"] = "A"
    files = {cme.bank_path(c["point"]): cme.claim_line(c) + "\n" for c in rows}
    doc = dict(dict.fromkeys(cme.BANK_OUT_LISTS, []), kind=cme.BANK_OUT_KIND, id="x")
    doc["readings"] = [
        dict(read("A")["reading"], point=c["point"], round=who)
        for c, who in zip(rows, (READER, OTHER))
    ]
    doc["checksum"] = cme.bank_out_checksum(doc)
    after = dict(files, **cme.bank_merge(files, doc)[0])
    for c in rows:
        assert json.loads(after[cme.bank_path(c["point"])])["statement"] == c["statement"]
        assert json.loads(after[cme.bank_path(c["point"])])["source"] == c["source"]
