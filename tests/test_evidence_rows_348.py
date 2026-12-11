# SPDX-License-Identifier: MIT
"""Issue #348: row faults the model passes saw. evidence_rows.py does not ship; every text here
is generated, none is a guideline's."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_rows", os.path.join(ROOT, "evidence_rows.py")
)
er = importlib.util.module_from_spec(spec)
spec.loader.exec_module(er)


def row(text, page=1, strength="I", level="B", number=None):
    out = {"text": text, "page": page, "strength": strength, "level": level}
    if number:
        out["number"] = number
    return out


BASE = "Widget alignment is recommended in patients with loose gears for at least %s weeks."


# ------------------------------------------------- item 7: one recommendation printed twice


def test_twin_copies_that_differ_in_a_figure_are_both_disputed():
    rows = [row(BASE % 3, page=4), row("Rods are cut.", page=5), row(BASE % 4, page=30)]
    out, twins = er.mark_twins(rows, "esc")
    assert twins == [{"pages": [4, 30], "kinds": ["figures"]}]
    assert out[0]["disputed"] == ["twin"] and out[2]["disputed"] == ["twin"]
    assert out[0]["second_text"] == rows[2]["text"] and out[2]["second_text"] == rows[0]["text"]
    assert "disputed" not in out[1]
    assert [r["text"] for r in out] == [r["text"] for r in rows]  # nothing lost or changed
    assert "disputed" not in rows[0]  # the rows given are left as they were


def test_twin_copies_that_differ_in_strength_or_an_added_word():
    a = row(BASE % 3, strength="I")
    b = row(BASE % 3, strength="IIa", page=9)
    assert er.twin_kinds(a, b, "esc") == ["strength"]
    c = row(BASE.replace("alignment", "alignment with sprockets") % 3, page=9)
    assert er.twin_kinds(a, c, "esc") == ["words"]


def test_twin_copies_the_same_in_what_matters_are_listed_not_disputed():
    tail = " should be treated with sprockets in all adults with loose rods and slow gears at home."
    a = row("Gear widget disease (GWD)" + tail)
    b = row("GWD" + tail, page=12)
    out, twins = er.mark_twins([a, b], "esc")
    assert twins == [{"pages": [1, 12], "kinds": []}]
    assert all("disputed" not in r for r in out)
    # a genus by its initial
    a = row("Sprockets are recommended where Widgetia rods grow in loose gears of adults.")
    b = row("Sprockets are recommended where W. rods grow in loose gears of adults.", page=3)
    assert er.twin_kinds(a, b, "esc") == []


def test_two_recommendations_alike_in_words_are_not_twins():
    # another subject
    a = row("Widget alignment is recommended in patients with loose gears and blue rods.")
    b = row("Widget alignment is recommended in patients with loose gears and red rods.")
    assert er.twin_kinds(a, b, "esc") is None
    # a threshold and its converse
    a = row("Widget alignment is recommended in patients with gears ≥2 and rods ≥500.")
    b = row("Widget alignment is recommended in patients with gears <2 and rods <500.")
    assert er.twin_kinds(a, b, "esc") is None
    # two kinds at once (a risk's word and a target): two recommendations, as for two risks
    a = row("In patients at very high risk a widget target of <1.4 units is recommended.")
    b = row("In patients at high risk a widget target of <1.8 units is recommended.")
    assert er.twin_kinds(a, b, "esc") is None
    # each has words the other has not
    a = row("Widget alignment is recommended in early immunocompromised patients with gears.")
    b = row("Widget alignment is recommended in post-operative patients with gears.")
    assert er.twin_kinds(a, b, "esc") is None
    # NICE numbers each recommendation once
    a = row(BASE % 3, number="1.2.3", strength=None, level=None)
    b = row(BASE % 4, number="1.4.1", strength=None, level=None)
    assert er.twin_kinds(a, b, "nice") is None
    # words far apart
    assert er.twin_kinds(row(BASE % 3), row("Rods are cut short in all gears."), "esc") is None


def test_a_graded_grade_word_is_soft_but_a_risk_word_is_not_elsewhere():
    a = row("We suggest widgets for loose gears (low certainty of evidence).", strength="weak")
    b = row("We suggest widgets for loose gears (moderate certainty of evidence).", strength="weak")
    assert er.twin_kinds(a, b, "graded") == []  # the grade's words alone: the marker decides
    a = row("Widgets are recommended for loose gears at high risk.")
    b = row("Widgets are recommended for loose gears at low risk.")
    assert er.twin_kinds(a, b, "esc") is None


def test_a_twin_already_disputed_keeps_its_second_reading():
    a = dict(row(BASE % 3), disputed=["words"], second_text="the model's reading")
    out, _ = er.mark_twins([a, row(BASE % 5, page=8)], "esc")
    assert out[0]["disputed"] == ["words", "twin"]
    assert out[0]["second_text"] == "the model's reading"
