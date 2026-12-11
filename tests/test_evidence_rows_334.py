# SPDX-License-Identifier: MIT
"""Issue #334 (part of #249): the fixes after the third independent gate. NICE's strength from
the main clause's wording, EASL's panel agreement kept out of the strength, and a power of ten
whose exponent is printed raised read as such. evidence_rows.py does not ship; every text here
is generated, none is a guideline's."""

import importlib.util
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


@pytest.mark.parametrize(
    "text, strength",
    [
        # a leading clause with commas of its own, then the verb
        ("If widgets are ongoing, prolonged, or recurrent, consider a gadget review.", "consider"),
        (
            "For people whose widgets failed before, only consider a repeat widget trial.",
            "consider",
        ),
        # a comma inside brackets is not the end of the leading clause
        ("For some people (for example, those who have widgets), offer a gadget.", "offer"),
        ("For people with widgets consider a gadget.", "consider"),
        ("Taking into account the widget count, consider a gadget.", "consider"),
        # a subject's modal
        ("Healthcare professionals should consider widgets for gadget users.", "consider"),
        ("Widget support should be considered in people who are malnourished.", "consider"),
        ("Consideration should be given to offering widgets.", "consider"),
        ("If a widget fails, the team should still consider a gadget.", "consider"),
        ("Widget therapy should be considered an individual trial. Record it.", "offer"),
        ("Screening should record the widget count and should also consider gadgets.", "offer"),
        # against
        ("Widget feeding should not be given to people unless they meet the criteria.", "do not"),
        ("If widgets are present, do not offer high-intensity gadgets.", "do not"),
        ("Gadget teams should not use widget restraint.", "do not"),
        ("Do not offer widgets unless gadgets have failed.", "do not"),
        ("Only stop widgets in specialist services.", "offer"),
        ("Stop widgets after 6 months. Consider restarting later.", "do not"),
        # against in the passive, as a technology appraisal words it
        ("Gadgets are not recommended for widget pain.", "do not"),
        ("In people with widgets, gadgets are not routinely recommended.", "do not"),
        ("Widget therapy is recommended as an option for gadget pain.", "offer"),
        ("Give widgets only if gadgets fail. Sprockets are not recommended.", "offer"),
        # strong verbs, a "consider" later in the sentence or inside a clause
        ("Evaluate people with widgets, and consider the need for gadgets.", "offer"),
        ("When considering widgets, take into account the gadget count.", "offer"),
        ("If a person with widgets is considered at risk, first use gadgets.", "offer"),
        ("Advise people to consider stopping widgets 4 weeks before surgery.", "offer"),
    ],
)
def test_nice_strength_is_the_main_clauses_wording(text, strength):
    assert er.nice_strength(text) == strength


@pytest.mark.parametrize(
    "text, strength",
    [
        ("If a widget breaks: • consider a gadget • consider a sprocket.", "consider"),
        ("If a widget breaks: • do not repeat it • do not stop gadgets.", "do not"),
        ("If a widget breaks: • follow the plan or • consider a gadget.", "offer"),
        ("Gadget staff should: • consider widgets.", "consider"),
        ("Gadget staff should: • record widgets • explain gadgets.", "offer"),
    ],
)
def test_a_stem_that_leads_into_bullets_takes_their_shared_wording(text, strength):
    assert er.nice_strength(text) == strength


@pytest.mark.parametrize(
    "marker, strength",
    [
        ("(LoE 2, strong consensus)", None),
        ("(LoE 3, consensus)", None),
        ("(LoE 2; new; 100% agreement)", None),
        ("(LoE 1, strong recommendation, strong consensus)", "strong"),
        ("(LoE 3, weak recommendation, strong consensus)", "weak"),
        ("(LoE 4, open recommendation, strong consensus)", "open"),
        ("(LoE 2; strong recommendation; modified; 95% agreement)", "strong"),
        ("(LoE 3; strong; new; 100% agreement)", "strong"),
        ("(LoE 4, weak consensus)", None),
    ],
)
def test_easl_panel_agreement_is_not_the_strength(marker, strength):
    rows = er.graded_rows(
        ["Widget pumps should be checked yearly in gadget disease %s." % marker, "", ""]
    )
    assert len(rows) == 1
    assert rows[0]["strength"] == strength
    assert rows[0]["certainty"].startswith("LoE")


def bbox(*words):
    """`pdftotext -bbox` output of one page: words as (x0, y0, x1, y1, text)."""
    out = ['<doc><page width="595" height="842">']
    out += ['<word xMin="%s" yMin="%s" xMax="%s" yMax="%s">%s</word>' % w for w in words]
    return "\n".join(out + ["</page></doc>"])


RAISED = bbox(
    (100, 100, 130, 112, "30×10"),
    (130.1, 98, 133.5, 105, "9"),
    (136, 100, 150, 112, "per"),
    (60, 200, 70, 212, "(10"),
    (70.1, 198, 73.5, 205, "7"),
    (300, 300, 312, 312, "106"),  # a plain number: not raised
)


def test_raised_powers_finds_a_small_raised_digit_after_ten():
    assert er.raised_powers(RAISED) == [{"9", "7"}]
    # its top hardly above the word's, its foot well above the line: raised
    near = bbox((355.6, 73.7, 391.7, 88.3, "30×10"), (391.7, 72.6, 396.2, 81.3, "9"))
    assert er.raised_powers(near) == [{"9"}]
    # set below the line (a subscript): no exponent
    low = bbox((100, 100, 130, 112, "30×10"), (130.1, 106, 133.5, 114, "9"))
    assert er.raised_powers(low) == [set()]
    # the same digit on the line, as large as the word before it: no exponent
    assert er.raised_powers(bbox((100, 100, 130, 112, "30×10"), (130.1, 100, 137, 112, "9"))) == [
        set()
    ]


def test_raise_powers_writes_the_exponent_raised_where_the_page_printed_it():
    rows = [
        {"page": 1, "text": "Widgets below 30×109 per litre and 0.5 × 109/l count."},
        {"page": 1, "text": "Gadgets over 10 000 copies/mL (107 copies/L) are fine."},
        {"page": 1, "text": "Widgets in 109 people at 106 cells/L and x 100 per litre."},
        {"page": 3, "text": "Widgets below 30×109 per litre."},  # its page printed none
    ]
    rows, changed = er.raise_powers(rows, [{"9", "7"}, set(), set()])
    assert changed == 2
    assert rows[0]["text"] == "Widgets below 30×10⁹ per litre and 0.5 × 10⁹/l count."
    assert rows[1]["text"] == "Gadgets over 10 000 copies/mL (10⁷ copies/L) are fine."
    assert rows[2]["text"] == "Widgets in 109 people at 106 cells/L and x 100 per litre."
    assert rows[3]["text"] == "Widgets below 30×109 per litre."


def test_tidy_reads_the_pages_of_rows_with_a_flattened_power_only(tmp_path):
    path = tmp_path / "Widget 2031.pdf"
    path.write_bytes(b"%PDF")
    asked = []

    def run(args, **kw):
        asked.append(args)
        return subprocess.CompletedProcess(args, 0, RAISED.encode(), b"")

    rows = [
        {"page": 2, "text": "Offer widgets below 30×109 per litre."},
        {"page": 5, "text": "Offer gadgets."},
    ]
    er.tidy(rows, str(path), er.Reading(run))
    assert rows[0]["text"] == "Offer widgets below 30×10⁹ per litre."
    assert sorted(a[a.index("-f") + 1] for a in asked) == ["2", "3"]
    assert er.tidy([{"page": 1, "text": "Offer gadgets."}], str(path), er.Reading(run))
    assert len(asked) == 2


def test_two_nice_numbers_one_under_the_other_take_the_texts_in_turn():
    page = "\n".join(
        [
            "1.4.6",
            "Offer widgets to people with gadget disease every year. [2031]",
            "1.4.7",
            "",
            "1.4.8",
            "",
            "Services should ensure widget accreditation for all gadget units.",
            "[2031]",
            "Stop widget treatment when the gadget count is normal again. [2031]",
            "1.4.9",
            "Consider gadgets for people whose widgets have failed twice. [2031]",
        ]
    )
    rows = er.nice_rows(["Widget guideline", page, "Widget guideline"])
    got = {r["number"]: r["text"] for r in rows}
    assert got["1.4.7"].startswith("Services should ensure")
    assert got["1.4.8"].startswith("Stop widget treatment")
    assert got["1.4.9"].startswith("Consider gadgets")
    assert [r["strength"] for r in rows] == ["offer", "offer", "do not", "consider"]


def test_context_todo_also_lists_the_pages_of_rows_the_model_alone_read(tmp_path, monkeypatch):
    import json
    import sqlite3

    views = (["p1"] * 6, ["w1", "w2", "w3", "w4", "w5", "w6"], ["l"] * 6, ["r"] * 6)
    monkeypatch.setattr(er, "esc_views", lambda pdf, reading=None: views)
    monkeypatch.setattr(
        er, "esc_rows", lambda *a: [{"page": 2, "text": "A widget.", "heading": "Widgets"}]
    )
    db = tmp_path / "library.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        "create table documents(id integer primary key, json text);"
        "create table rows(id text, doc integer, page integer, text text, source text);"
    )
    con.execute("insert into documents values(0, ?)", (json.dumps({"file": "ESC WG 2031.pdf"}),))
    con.executemany(
        "insert into rows values(?, 0, ?, ?, ?)",
        [
            ("a:1", 2, "A widget is counted.", "rule+ai"),
            ("a:2", 5, "Gadgets are kept.", "ai"),
            ("a:3", 6, "Sprockets are oiled.", "rule"),
        ],
    )
    con.commit()
    con.close()
    text, listed = er.context_todo(str(db), "/x/ESC WG 2031.pdf")
    assert [r["row"] for r in listed] == ["a:1", "a:2"]
    assert "=== page 5 · whole page ===" in text and "page 6" not in text


def test_an_esc_row_with_the_next_row_read_on_is_cut_where_that_row_starts():
    rows = [
        {
            "page": 3,
            "text": "Widget counts should be checked to reduce gadget recurrences.795-797 "
            "Advice to avoid widget excess should be considered in all gadget users.",
        },
        {"page": 3, "text": "Advice to avoid widget excess should be considered in all users."},
        {"page": 3, "text": "Widgets are recommended.12,13 However, gadgets may also be used."},
    ]
    out = er.esc_run_on(rows)
    assert out[0]["text"] == "Widget counts should be checked to reduce gadget recurrences."
    assert out[2]["text"].endswith("may also be used.")  # no row of its own: left whole


def test_esc_reference_numbers_set_on_a_unit_are_taken_out():
    rows = er.esc_whole(
        [
            {
                "page": 1,
                "text": "Widget surgery when WDi >22 mm/m2,226,228 or (BSA <1.6 m2)],235–241 "
                "or gadget >45 mL/m2 is recommended.",
            }
        ]
    )
    assert rows[0]["text"] == (
        "Widget surgery when WDi >22 mm/m2 or (BSA <1.6 m2)] or gadget >45 mL/m2 is recommended."
    )


def test_a_closing_summarys_partial_copies_are_left_out():
    body = [
        {
            "page": p,
            "text": "Widget statement %d says gadgets. It goes on with sprockets %d." % (p, p),
        }
        for p in (3, 5, 7, 9)
    ]
    copies = [{"page": 12, "text": "It goes on with sprockets %d." % p} for p in (3, 5, 7, 9)]
    whole = {"page": 12, "text": "A closing statement of its own about widgets."}
    assert er.graded_summary_copies(body + copies + [whole]) == body + [whole]
    # a summary at the start that holds the body's statements: the body is kept
    front = [{"page": 1, "text": " ".join(r["text"] for r in body)}]
    assert er.graded_summary_copies(front + copies) == front + copies
    assert er.graded_summary_copies(body + copies[:3]) == body + copies[:3]
    # a row inside another's letters but not its words is no copy
    parts = [{"page": 12, "text": "goes on with sprockets %d" % p} for p in (3, 5, 7, 9)]
    near = [
        dict(r, text=r["text"].replace("sprockets %d" % p, "sprockets %d0" % p))
        for r, p in zip(body, (3, 5, 7, 9))
    ]
    assert er.graded_summary_copies(near + parts) == near + parts


def test_a_supplement_footer_inside_a_word_is_taken_out_and_the_word_joined():
    page = (
        "21.5: In widget users, we suggest measurWidget Journal of Gadgets 2031; 9 (Suppl 3): "
        "S93–S96\n\ning gadgets in the first 3 months (2D)\n"
        "Widget Journal of Gadgets 2031; 9 (Suppl 3): S93–S96\nNext"
    )
    assert er.supplement_footer(page) == (
        "21.5: In widget users, we suggest measuring gadgets in the first 3 months (2D)\nNext"
    )


def test_a_bts_figure_caption_inside_a_statement_is_taken_out():
    rows = er.bts_captions(
        [
            {
                "text": "Offer widgets when there has ii4 Figure 4 Widget treatment algorithm. "
                "WA, widget arm; GB, gadget box. been no gadget."
            },
            {"text": "See figure 2 for widgets."},
        ]
    )
    assert [r["text"] for r in rows] == [
        "Offer widgets when there has been no gadget.",
        "See figure 2 for widgets.",
    ]


def test_a_long_form_that_holds_its_short_form_is_none():
    assert er._in_row("Patients with severe WDF (WDF-2 or -3) are many.", 21, "WDF") is None
    assert er._in_row("Absence of non-GB-related gadgets (GB) is rare.", 0, "GB") is None
    assert er._in_row("Widget drive failure (WDF) is rare.", 0, "WDF") == "Widget drive failure"


@pytest.mark.parametrize(
    "text, strength",
    [
        (
            "Specifically, discuss the widget risks: • widget A • gadget B. These should not be "
            "used unless needed.",
            "offer",
        ),
        (
            "For people who do not want widgets, or people who improve: • discuss gadgets "
            "• arrange a review.",
            "offer",
        ),
        ("For people who do not want widgets, consider gadgets.", "consider"),
    ],
)
def test_nice_strength_is_not_taken_from_a_relative_clause_or_a_later_sentence(text, strength):
    assert er.nice_strength(text) == strength


def test_stacked_nice_numbers_without_dates_split_at_the_first_sentences_end():
    page = "\n".join(
        [
            "1.2.10",
            "",
            "1.2.11",
            "",
            "If widgets are suspected, include a test of gadget memory in",
            "the assessment.",
            "Consider sprocket testing if it is unclear:",
            "• whether the person has widgets or",
            "• what the gadget is.",
            "1.2.12",
            "Use validated criteria to guide widget judgement in all people.",
        ]
    )
    got = {r["number"]: r for r in er.nice_rows(["Widget guideline", page, "Widget guideline"])}
    assert got["1.2.10"]["text"].endswith("in the assessment.")
    assert got["1.2.11"]["text"].startswith("Consider sprocket testing")
    assert got["1.2.11"]["strength"] == "consider"
    assert got["1.2.12"]["text"].startswith("Use validated")
