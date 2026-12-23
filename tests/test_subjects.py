# SPDX-License-Identifier: MIT
"""Issues #801 and #802 (ADR 0042): the subject list, its check, and a claim's `subjects`. The
lists here are made up; the shipped one is held to its own check."""

import json
import os

import pytest

from conftest import MAINTAIN, run_script
from examples import cme
from test_claims_plan import claim


def checked(tmp_path, *docs):
    paths = []
    for n, doc in enumerate(docs, 1):
        path = tmp_path / ("subjects%s.json" % ("" if n == 1 else "_%d" % n))
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        paths.append(str(path))
    r = run_script(MAINTAIN, ["subjects-check"] + paths)
    return r.returncode, json.loads(r.stdout)


def doc(**subjects):
    return {"v": 1, "subjects": {k.replace("_", " "): v for k, v in subjects.items()}}


def test_the_shipped_list_passes_its_own_check():
    r = run_script(MAINTAIN, ["subjects-check"])
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["problems"] == [] and out["labels"] > 0
    assert cme.subject_list() and len(out["files"]) == len(cme.subject_files())


def test_a_sound_list_in_two_files_is_read_as_one(tmp_path):
    code, out = checked(
        tmp_path,
        doc(widget={"also": ["WGT", "HLA-B*57:01"]}, sprocket={}),
        doc(widget_jam={"also": ["WGT jam"], "broader": ["widget"]}, **{"5-ht3": {}}),
    )
    assert code == 0 and out["labels"] == 4 and out["shared"] == {}


@pytest.mark.parametrize(
    "bad,says",
    [
        (doc(widget={"broader": ["gadget"]}), "not on the list"),
        (doc(widget={"also": ["Sprocket"]}, sprocket={}), "a label of its own"),
        (doc(widget={"also": ["widget"]}), "its own"),
        (doc(widget={"also": ["WGT", "wgt"]}), "there twice"),
        (doc(a={"broader": ["b"]}, b={"broader": ["c"]}, c={"broader": ["a"]}), "a cycle"),
        (doc(widget={"broader": ["widget"]}), "a cycle"),
        (doc(Widget={}), "lower case"),
        (doc(widget={"also": ["<b>x</b>"]}), "characters"),
        (doc(**{"widget  x": {}}), "one space"),
        (doc(haemosprocket={}, hemosprocket={}), "two spellings"),
        (doc(widget={"synonyms": []}), "`also` and `broader`"),
        (doc(widget={"also": "WGT"}), "`also` and `broader`"),
        ({"v": 2, "subjects": {}}, "nothing else"),
        ('{"v": 1, "subjects": {"widget": {}, "widget": {}}}', "there twice"),
        ("not json", "not readable"),
    ],
)
def test_what_the_check_refuses(tmp_path, bad, says):
    code, out = checked(tmp_path, bad)
    assert code == 1 and any(says in p for p in out["problems"]), out


def test_a_label_in_two_files_is_refused_and_a_shared_synonym_only_named(tmp_path):
    code, out = checked(tmp_path, doc(widget={}), doc(widget={}))
    assert code == 1 and "earlier file" in out["problems"][0]
    code, out = checked(tmp_path, doc(widget={"also": ["WS"]}, sprocket={"also": ["ws"]}))
    assert code == 0 and out["shared"] == {"ws": ["widget", "sprocket"]}


def test_no_file_of_the_list_is_over_the_plugins_limit():
    assert all(os.path.getsize(p) <= 256 * 1024 for p in cme.subject_files())


# ---------------------------------------------------------------- a claim's subjects (#802)


def test_a_claim_takes_one_to_six_labels_of_the_list():
    plain = claim("c0", "CARD-01a", "checked")
    assert cme.claim_problems(plain, subjects={"widget"}) == []  # without the field: as before
    c = claim("c1", "CARD-01a", "checked", subjects=["widget", "sprocket"])
    assert cme.claim_problems(c, subjects={"widget", "sprocket"}) == []
    assert cme.claim_problems(c) == []  # no list at hand: its form alone
    unknown = cme.claim_problems(c, subjects={"widget"})
    assert unknown == ["subjects not on the subject list: sprocket"]


@pytest.mark.parametrize(
    "bad",
    [[], "widget", None, ["widget"] * 2, ["Widget"], [1], ["wid\nget"], ["<b>"], [""], [" a"]]
    + [["w%d" % i for i in range(7)], ["w" * 81]],
)
def test_subjects_out_of_form_are_refused_with_or_without_a_list(bad):
    c = claim("c1", "CARD-01a", "checked", subjects=bad)
    for labels in (None, {"widget"}):
        assert any(p.startswith("subjects") for p in cme.claim_problems(c, subjects=labels)), bad


def test_a_bank_file_and_a_submission_hold_the_labels_to_the_list():
    line = cme.claim_line(claim("c1", "CARD-01a", "checked", subjects=["widget"]))
    assert json.loads(line)["subjects"] == ["widget"]
    for labels, n in (({"widget"}, 1), ({"sprocket"}, 0), (None, 1)):
        found, wrong = cme.read_bank_file(line, point="CARD-01a", subjects=labels)
        assert len(found) == n and len(wrong) == 1 - n


def test_an_edit_and_a_reading_keep_a_claims_subjects():
    c = claim("c1", "CARD-01a", "checked", subjects=["widget"])
    bank = cme.bank_from_files([c])
    edit = {"type": "edit", "id": "c1", "who": "dr", "at": "2026-12-20", "sign": True}
    after = cme.claims_reduce(
        bank, dict(edit, fields={"statement": "Widgets hum."}), clinicians=("dr",)
    )
    assert after["claims"][0]["subjects"] == ["widget"]
    assert "subjects" not in after["claims"][0]["history"][0]
