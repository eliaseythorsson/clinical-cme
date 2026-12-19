# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Kept model answers (issue #373): every kind behind one interface, `evidence_rows.answers(folder,
kind)` (`Answers`: the answers by key, `problems`, `for_row`, `done`, `todo`). The files and their
hashes did not change, so each kind's answers as the code before it wrote and named them still
read as current: the hashes as that code computed them are copied here, frozen, and an answer
written with them is read through the new interface. Every text here is generated; none is a
guideline's."""

import hashlib
import json
import os
import re

import pytest

import evidence_index as ei

er = ei.rows_module()


# ---------------------------------------------------------------- the hashes as they were (4093933)


def old_rows_text_sha(text):
    """evidence_rows.text_sha: the abbreviation and context passes' `text_sha`."""
    return hashlib.sha256(" ".join(str(text).split()).encode("utf-8")).hexdigest()[:12]


def old_second_sha(text):
    """evidence_rows.second_sha: a settled answer's `second_sha`."""
    return hashlib.sha256(" ".join(str(text or "").split()).encode("utf-8")).hexdigest()[:12]


def old_card_wording_hash(text):
    """evidence_index._wording_hash: the candidates' wording in `card_key`."""
    return hashlib.sha256(" ".join(str(text).split()).encode()).hexdigest()


def old_card_row_sha(text):
    """evidence_index.row_sha: a kept row's `row_sha` in the card pass."""
    return old_card_wording_hash(text)[:12]


def old_export_text_sha(text):
    """evidence_export.text_sha: a paraphrase line's `text_sha`."""
    words = re.findall(r"[^\W_]+", er.lf.fold_text(text))
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:12]


WORDINGS = [
    "Offer widget therapy to adults with a sprocket score ≥ 3.",
    "  Consider   WDG (widget drive gear)\nin  children < 5 years.  ",
    "Do not use QX7 in  pregnancy; µg/kg dosing — see Table 4.",
    "Ölmotor café naïve résumé.",
    "",
]


@pytest.mark.parametrize("text", WORDINGS)
def test_the_hashes_are_the_ones_the_answers_were_written_with(text):
    assert er.wording_sha(text) == old_rows_text_sha(text) == old_card_row_sha(text)
    assert er.wording_hash(text) == old_card_wording_hash(text)
    assert er.second_sha(text) == old_second_sha(text)
    assert er.second_sha(None) == old_second_sha(None)
    assert er.words_sha(text) == old_export_text_sha(text)


def test_the_two_wording_hashes_have_distinct_names_and_differ():
    """The rows' `text_sha` and the export's were two functions of one name (issue #373): one
    reads every sign, the other the folded words."""
    a, b = "Offer widgets if score < 3.", "offer WIDGETS if score > 3"
    assert er.words_sha(a) == er.words_sha(b)
    assert er.wording_sha(a) != er.wording_sha(b)
    assert not hasattr(er, "text_sha")
    import evidence_export as ex

    assert not hasattr(ex, "text_sha")
    assert not hasattr(ei, "row_sha") and not hasattr(ei, "_wording_hash")


# ---------------------------------------------------------------- one kind at a time


def _write(folder, name, lines):
    path = folder / "_rows" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(
            (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)) + "\n" for x in lines
        ),
        encoding="utf-8",
    )
    return path


def test_every_kind_names_its_file_and_key():
    assert {k: (v.file, v.key) for k, v in er.KINDS.items()} == {
        "rows": (None, "document"),
        "abbr": (er.lf.ABBREV_FILE, "row"),
        "context": (er.lf.CONTEXT_FILE, "row"),
        "settled": (er.lf.SETTLED_FILE, "id"),
        "cards": (er.lf.CARD_ANSWERS, "key"),
        "paraphrases": (er.lf.PARAPHRASES, "row"),
    }


@pytest.mark.parametrize("kind", ["abbr", "context", "settled", "cards", "paraphrases"])
def test_no_file_gives_no_answers_and_no_problems(tmp_path, kind):
    got = er.answers(str(tmp_path), kind)
    assert (dict(got), got.problems) == ({}, [])
    assert got.for_row({"id": "x", "key": "x", "text": "t", "rows": []}) == (er.NONE, None)


def test_model_rows_by_document_esc_and_generic_told_apart_by_content(tmp_path):
    _write(
        tmp_path,
        "ESC widgets 2031.ai.jsonl",
        [{"page": 4, "text": "Widgets are recommended.", "class": "I", "level": "A"}, "not json"],
    )
    _write(
        tmp_path,
        "sub/WGS sprockets 2030.ai.jsonl",
        [{"page": 2, "text": "We suggest sprockets.", "strength": "weak", "certainty": "low"}],
    )
    _write(tmp_path, er.lf.ABBREV_FILE, [])  # a pass's own file is no guideline's
    got = er.answers(str(tmp_path), "rows")
    assert sorted(got) == ["ESC widgets 2031", "sub/WGS sprockets 2030"]
    esc, generic = got["ESC widgets 2031"], got["sub/WGS sprockets 2030"]
    assert (esc.generic, generic.generic) == (False, True)
    assert [r["text"] for r in esc.rows] == ["Widgets are recommended."]
    assert esc.problems == ["line 2: not a JSON object"] and generic.problems == []
    # the file `ai_file` names for a document is the one its answer is found by
    assert er.ai_file(str(tmp_path), "sub/WGS sprockets 2030.pdf") == generic.path
    assert got.for_row("sub/WGS sprockets 2030.pdf")[0] == er.CURRENT
    assert got.for_row("ESC other 2031.pdf") == (er.NONE, None)
    docs = ["ESC widgets 2031.pdf", "ESC other 2031.pdf", "sub/WGS sprockets 2030.pdf"]
    assert got.todo(docs) == ["ESC other 2031.pdf"]


def test_abbreviation_answers_as_written_read_current_and_go_stale_with_the_wording(tmp_path):
    text = "Give WDG and QX7 to  adults."
    _write(
        tmp_path,
        er.lf.ABBREV_FILE,
        [
            {
                "row": "a:1",
                "text_sha": old_rows_text_sha(text),
                "abbr": {"WDG": "widget drive gear"},
            },
            {"row": "a:2", "text_sha": old_rows_text_sha("Other."), "abbr": {"R": "="}},
            "{broken",
            {"row": "a:3", "text_sha": "x", "abbr": {"ZZ": "ZZ"}},
        ],
    )
    got = er.answers(str(tmp_path), "abbr")
    assert got.problems == ["line 3: not JSON", "line 4: long form of ZZ"]
    row = {"id": "a:1", "text": text}
    assert got.for_row(row)[0] == er.CURRENT
    assert got.for_row(dict(row, text="Give WDG and QX7 to children."))[0] == er.STALE
    # done: current and every abbreviation asked given (a regimen's code not as "=")
    asked = dict(row, ask=["WDG"])
    assert got.done(asked) and not got.done(dict(row, ask=["WDG", "QX7"]))
    regimen = {"id": "a:2", "text": "Other.", "ask": ["R"], "regimen": ["R"]}
    assert not got.done(regimen) and got.done(dict(regimen, regimen=[]))
    assert got.todo([asked, regimen, {"id": "a:9", "text": "x", "ask": ["Q"]}]) == [
        regimen,
        {"id": "a:9", "text": "x", "ask": ["Q"]},
    ]


def test_context_answers_as_written_read_current_and_a_null_one_is_asked_again(tmp_path):
    text = "Widgets are recommended."
    _write(
        tmp_path,
        er.lf.CONTEXT_FILE,
        [
            {"row": "c:1", "text_sha": old_rows_text_sha(text), "context": "Widgets in adults"},
            {"row": "c:2", "text_sha": old_rows_text_sha(text), "context": None, "note": "before"},
            {"row": "c:3", "text_sha": old_rows_text_sha(text), "context": 4},
        ],
    )
    got = er.answers(str(tmp_path), "context")
    assert got.problems == ["line 3: context is not text"]
    rows = [{"id": "c:%d" % n, "text": text} for n in (1, 2, 3)]
    assert [got.for_row(r)[0] for r in rows] == [er.CURRENT, er.STALE, er.NONE]
    assert got.todo(rows) == rows[1:]
    assert got.for_row(dict(rows[0], text="Widgets are not recommended."))[0] == er.STALE


def test_settled_answers_as_written_read_current_while_the_dispute_is_the_same(tmp_path):
    second = "Sprockets  should be considered."
    _write(
        tmp_path,
        er.lf.SETTLED_FILE,
        [
            {"id": "s:1", "kinds": ["wording"], "verdict": "text"},
            {
                "id": "s:2",
                "kinds": ["grade", "wording"],
                "verdict": "second",
                "second_sha": old_second_sha(second),
            },
            {"id": "s:3", "kinds": ["grade"], "verdict": "undecided"},
            {"id": "s:4", "verdict": "maybe", "kinds": ["grade"]},
        ],
    )
    got = er.answers(str(tmp_path), "settled")
    assert got.problems == ["line 4: verdict 'maybe'"]
    one = {"id": "s:1", "text": "t", "disputed": ["wording"]}
    two = {"id": "s:2", "text": "t", "disputed": ["wording", "grade"], "second_text": second}
    three = {"id": "s:3", "text": "t", "disputed": ["grade"]}
    assert [got.for_row(r)[0] for r in (one, two, three)] == [er.CURRENT] * 3
    assert got.for_row(dict(one, disputed=["grade"]))[0] == er.STALE
    assert got.for_row(dict(two, second_text="Sprockets are advised."))[0] == er.STALE
    assert er.KINDS["settled"].why_stale(got["s:2"], dict(two, second_text="x")) == "second"
    # to do: the disputed rows without a current answer that decides; a row not disputed is
    # asked nothing
    calm = {"id": "s:9", "text": "t"}
    assert got.todo([one, two, three, calm, dict(one, id="s:8")]) == [three, dict(one, id="s:8")]


def test_card_answers_as_written_read_current_for_their_pair(tmp_path):
    rows = [{"id": "k:1", "text": "Widgets  first."}, {"id": "k:2", "text": "Then sprockets."}]
    key = ei.card_key("Treat widget deficiency [WGS 2031]", "WGS 2031", rows)
    # the key as the code before #373 made it, from its own hash of the wording
    told = "\n".join(
        ["treat widget deficiency", ei.tag_key("WGS 2031")]
        + sorted("%s %s" % (r["id"], old_card_wording_hash(r["text"])) for r in rows)
    )
    assert key == hashlib.sha256(told.encode("utf-8")).hexdigest()[:16]
    keep = {"row": "k:1", "row_sha": old_card_row_sha("Widgets first."), "paraphrase": "Widgets."}
    _write(
        tmp_path,
        er.lf.CARD_ANSWERS,
        [
            {"key": key, "subtopic": "s", "point": 1, "tag": "WGS 2031", "keep": [keep]},
            {"key": "other", "keep": [{"row": "k:3", "paraphrase": "Three."}]},
            {"key": "bad", "keep": [{"row": "k:1", "paraphrase": ""}]},
        ],
    )
    got = er.answers(str(tmp_path), "cards")
    assert got.problems == ["line 3: row k:1: no paraphrase of one line"]
    assert list(got) == [key, "other"]
    pair = {"key": key, "rows": rows}
    assert got.for_row(pair)[0] == er.CURRENT
    assert got.for_row({"key": "other", "rows": rows})[0] == er.STALE  # keeps a row not there
    assert got.for_row({"key": "new", "rows": rows}) == (er.NONE, None)
    assert got.todo([pair, {"key": "new", "rows": rows}]) == [{"key": "new", "rows": rows}]
    assert ei.card_answer_fits(got[key], rows) and not ei.card_answer_fits(got["other"], rows)
    # a carried row holds while its wording is the one its paraphrase was written from
    assert er.card_row_holds(keep, rows[0])
    assert not er.card_row_holds(keep, {"id": "k:1", "text": "Widgets last."})


def test_paraphrases_as_written_read_current_until_the_words_change(tmp_path):
    text = "Offer widgets to adults (score ≥ 3)."
    _write(
        tmp_path,
        er.lf.PARAPHRASES,
        [
            {
                "row": "p:1",
                "text_sha": old_export_text_sha(text),
                "paraphrase": "Adults  get widgets.",
            },
            {"row": "p:2", "text_sha": old_export_text_sha(text), "paraphrase": ""},
            "not json",
            {"row": "p:3", "text_sha": "abc"},
        ],
    )
    got = er.answers(str(tmp_path), "paraphrases")
    assert got.problems == ["line 3: not JSON", "line 4: no row, text_sha or paraphrase"]
    assert got["p:1"] == {
        "text_sha": old_export_text_sha(text),
        "paraphrase": "Adults get widgets.",
    }
    row = {"id": "p:1", "text": text}
    assert got.for_row(row)[0] == er.CURRENT
    assert got.for_row(dict(row, text="OFFER widgets to adults (score ≥ 3)"))[0] == er.CURRENT
    assert got.for_row(dict(row, text="Offer widgets to children."))[0] == er.STALE
    assert got.todo([row, {"id": "p:2", "text": text}, {"id": "p:4", "text": "x"}]) == [
        {"id": "p:4", "text": "x"}
    ]
    import evidence_export as ex

    assert ex.state(row, got) == ("ok", "Adults get widgets.")
    assert ex.state({"id": "p:2", "text": text}, got) == ("not_a_row", None)
    assert ex.state(dict(row, text="Offer widgets to children."), got) == ("stale", None)
    assert ex.state({"id": "p:4", "text": "x"}, got) == ("missing", None)


def test_kept_answers_are_the_kinds_answers(tmp_path):
    _write(tmp_path, er.lf.ABBREV_FILE, [{"row": "a:1", "text_sha": "x", "abbr": {}}])
    (tmp_path / "_rows" / er.lf.CONTEXT_FILE).write_bytes(b"\xff\xfe not utf-8\n")
    kept, problems = er.kept_answers(str(tmp_path))
    assert kept["folder"] == str(tmp_path)
    assert {k: type(kept[k]).__name__ for k in ("abbr", "context", "settled")} == dict.fromkeys(
        ("abbr", "context", "settled"), "Answers"
    )
    assert list(kept["abbr"]) == ["a:1"]
    assert problems == {
        "abbr": [],
        "context": ["the file could not be read"],
        "settled": [],
    }


def test_a_plain_mapping_is_taken_as_a_kinds_answers():
    given = {"r:1": {"row": "r:1", "text_sha": old_rows_text_sha("A."), "context": "Head"}}
    got = er.as_answers(given, "context")
    assert got.for_row({"id": "r:1", "text": "A."})[0] == er.CURRENT
    assert er.as_answers(got, "context") is got
    assert dict(er.as_answers(None, "abbr")) == {}


def test_the_export_hash_is_pinned_to_its_values():
    """A paraphrase's `text_sha` as files already hold it: a change to the folding
    (`library_format.fold_text`) would make every kept paraphrase stale. The values are those
    the export of 4093933 gave."""
    assert er.words_sha("Offer CPAP.") == "72934454aebe"
    assert er.words_sha("Offer  widget therapy to adults (score ≥ 3).") == "78969a54efe7"
    assert er.words_sha("Ölmotor café naïve résumé") == "92bfcb3388d6"


# ---------------------------------------------------------------- without evidence_rows.py


def test_a_library_build_without_evidence_rows_makes_passages_alone_and_says_so(tmp_path):
    """A library job that fetched evidence_index.py and library_format.py only: passages, no
    rows and no topic cards, with a blueprint given, and the summary says why (issue #373: the
    card pass reads its answers through evidence_rows.py)."""
    import os
    import shutil
    import subprocess
    import sys

    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    tools, folder, out = tmp_path / "tools", tmp_path / "lib", tmp_path / "out"
    for d in (tools, folder, out):
        d.mkdir()
    shutil.copy(ei.__file__, str(tools / "evidence_index.py"))
    shutil.copy(ei.lf.__file__, str(tools / "library_format.py"))
    shutil.copy(ei.blueprint_path(), str(tmp_path / "blueprint.json"))
    (folder / "WGS widgets 2031.txt").write_text(
        "Widgets\n\nAdults with widget deficiency should be offered sprocket therapy. " * 5,
        encoding="utf-8",
    )
    _write(folder, er.lf.CARD_ANSWERS, [{"key": "k", "keep": []}])
    run = [sys.executable, "-I", str(tools / "evidence_index.py")]
    done = subprocess.run(
        run
        + ["library", str(folder), "--out", str(out / "library.jsonl.gz")]
        + ["--blueprint", str(tmp_path / "blueprint.json"), "--today", "2026-12-11"],
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
    )
    assert done.returncode == 0, done.stderr
    said = json.loads(done.stdout)
    assert said["documents"] == 1 and "cards" not in said
    assert "evidence_rows.py is not beside" in said["cards_note"]
    db = str(out / said["db"])  # the summary names the file alone (#686)
    assert os.path.isfile(db) and not (out / er.lf.CARDS_FILE).exists()
    todo = subprocess.run(
        run + ["card-todo", db, "--blueprint", str(tmp_path / "blueprint.json")],
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
    )
    assert todo.returncode == 1
    assert "evidence_rows.py is not beside" in json.loads(todo.stdout)["error"]


# ---------------------------------------------------------------- item 8: the context pass's answers


def test_context_answers_are_found_beside_the_pdf_of_the_library(tmp_path):
    library = tmp_path / "library"
    (library / "_rows").mkdir(parents=True)
    (library / "ESC").mkdir()
    pdf = library / "ESC" / "ESC WG 2031.pdf"
    out = tmp_path / "trial" / "out" / "library.db"
    got = er._beside_index(str(out), er.CONTEXT_FILE, str(pdf))
    assert got == os.path.join(str(library), "_rows", er.CONTEXT_FILE)
    # no _rows/ above the PDF: beside the database's _index/, as before
    got = er._beside_index(str(tmp_path / "x" / "_index" / "library.db"), er.CONTEXT_FILE)
    assert got == os.path.join(str(tmp_path / "x"), "_rows", er.CONTEXT_FILE)
