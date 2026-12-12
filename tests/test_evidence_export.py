# SPDX-License-Identifier: MIT
"""Issue #275 (part of #252): the tester export, a library's rows and topic cards with each
recommendation in a paraphrase and no guideline wording. Every text here is generated in a
guideline's shape; none is a guideline's. The point of the export is what it leaves out, so the
tests look for every generated wording, passage, heading and file name in every file it
writes."""

import gzip
import importlib.util
import json
import os
import shutil
import sqlite3

import pytest

from test_evidence import ei, work  # noqa: F401 - `work` is the fixture the command tests use
from test_evidence_cards import BLUEPRINT, GADGETS, WIDGETS, index

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_export", os.path.join(ROOT, "evidence_export.py")
)
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

# a paraphrase per generated row: the same recommendation, its own words
PARA = {
    WIDGETS[0][0]: "Check the widget level again once a gizmo drip has run.",
    WIDGETS[1][0]: "Grown-ups lacking widgets are given sprocket treatment.",
    WIDGETS[2][0]: "Sprocket treatment is avoided in pregnant people carrying widgets.",
    WIDGETS[3][0]: "A flange image is an option if widget levels are under range.",
    WIDGETS[4][0]: "Review widget services yearly.",
    GADGETS[0][0]: "Include a cog assay when assessing gadgets.",
    GADGETS[1][0]: "Measure gadget concentration on two occasions.",
}


@pytest.fixture
def library(tmp_path_factory):
    """A library folder as the owner keeps it: _index/ with the database and the cards, _rows/
    with the paraphrases (apart from the round's folder, which `work` makes in tmp_path)."""
    header, lines = index()
    folder = tmp_path_factory.mktemp("lib")
    (folder / "_index").mkdir()
    (folder / "_rows").mkdir()
    db = str(folder / "_index" / "library.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    cards[0]["blueprint"] = "f" * 16
    ei.write_cards(str(folder / "_index" / "cards.jsonl"), cards)
    return folder, header, lines


def row_ids(lines):
    return {line[2]: line[3]["id"] for line in lines if len(line) > 3}


def write_paraphrases(folder, lines, para=PARA, extra=()):
    ids = row_ids(lines)
    recs = [
        {"row": ids[text], "text_sha": ex.er().words_sha(text), "paraphrase": p}
        for text, p in para.items()
    ] + list(extra)
    path = folder / "_rows" / ex.lf().PARAPHRASES
    path.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    return str(path)


def everything(out):
    """Every file the export wrote, as text: the gzip files unpacked, the database dumped."""
    text = []
    for name in sorted(os.listdir(out)):
        path = os.path.join(out, name)
        with open(path, "rb") as f:
            data = f.read()
        if name.endswith(".gz"):
            data = gzip.decompress(data)
        if name.startswith("library.db"):
            db_path = path[:-3] + ".dump"
            with open(db_path, "wb") as f:
                f.write(data)
            db = sqlite3.connect(db_path)
            text += ["\n".join(db.iterdump())]
            db.close()
            os.remove(db_path)
            continue
        text.append(data.decode("utf-8"))
    return "\n".join(text)


def run_export(folder, out, *more):
    code = ex.main(
        [
            "export",
            str(folder / "_index" / "library.db"),
            "--out",
            str(out),
            "--today",
            "2031-02-01",
        ]
        + list(more)
    )
    assert code == 0
    with open(os.path.join(str(out), "export.json"), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- what counts as a copy


def test_a_paraphrase_that_keeps_a_run_of_the_wording_is_a_copy():
    text = "Offer sprocket therapy to adults with widget deficiency and gadget failure."
    assert ex.longest_run(ex.words(text), ex.words("adults with widget deficiency")) == 4
    assert ex.too_close(text, text)
    assert ex.too_close("In short: offer sprocket therapy to adults with widget deficiency.", text)
    assert not ex.too_close("Grown-ups lacking widgets are given sprocket treatment.", text)
    # a row shorter than the run is a copy when all of it is there, in its order
    assert ex.too_close("Yes: Offer CPAP!", "Offer CPAP.")
    assert not ex.too_close("CPAP is offered.", "Offer CPAP.")
    # the hash a paraphrase names its row by does not care for case, spaces or stops
    assert ex.er().words_sha("Offer  CPAP.") == ex.er().words_sha("offer cpap")


# ---------------------------------------------------------------- todo


def test_todo_lists_the_rows_without_a_current_paraphrase_the_cards_rows_first(library, capsys):
    folder, _, lines = library
    ids = row_ids(lines)
    stale = {"row": ids[GADGETS[2][0]], "text_sha": "0" * 12, "paraphrase": "Old reading."}
    # the model said this one is not a recommendation: not asked again
    heading = {
        "row": ids[GADGETS[3][0]],
        "text_sha": ex.er().words_sha(GADGETS[3][0]),
        "paraphrase": "",
    }
    write_paraphrases(folder, lines, {WIDGETS[1][0]: PARA[WIDGETS[1][0]]}, [stale, heading])
    db = str(folder / "_index" / "library.db")
    assert ex.main(["todo", db]) == 0
    out, err = capsys.readouterr()
    found = [json.loads(x) for x in out.splitlines()]
    texts = [r["text"] for r in found]
    assert WIDGETS[1][0] not in texts  # paraphrased
    assert GADGETS[2][0] in texts  # stale: its wording changed since
    assert GADGETS[3][0] not in texts
    assert len(found) == len(WIDGETS) + len(GADGETS) - 2
    in_cards = {
        r["id"]
        for c in ex.lf().read_cards_file(str(folder / "_index" / "cards.jsonl"))[1]
        for r in c["rows"]
    }
    first = [r["row"] in in_cards for r in found]
    assert first == sorted(first, reverse=True)  # the cards' rows come first
    one = found[0]
    assert set(one) == {"row", "text_sha", "tag", "page", "strength", "level", "text"}
    assert one["text_sha"] == ex.er().words_sha(one["text"])
    assert json.loads(err)["rows"] == len(found)
    assert ex.main(["todo", db, "--cards-only", "--tag", "ESC/EACTS Gadget 2030"]) == 0
    only = [json.loads(x) for x in capsys.readouterr()[0].splitlines()]
    assert only and all(r["tag"] == "ESC EACTS Gadget 2030" and r["row"] in in_cards for r in only)


# ---------------------------------------------------------------- export


def test_the_export_holds_no_wording_passage_heading_or_file_name(library, tmp_path):
    folder, header, lines = library
    copy = {"row": row_ids(lines)[GADGETS[3][0]], "text_sha": ex.er().words_sha(GADGETS[3][0])}
    copy["paraphrase"] = "Note: " + GADGETS[3][0]  # the wording, with a word before it
    # a sentence of the guideline's text, not of the row it stands for
    lifted = {"row": row_ids(lines)[WIDGETS[4][0]], "text_sha": ex.er().words_sha(WIDGETS[4][0])}
    lifted["paraphrase"] = "So: offer sprocket therapy to adults with widget deficiency, yearly."
    write_paraphrases(folder, lines, extra=[copy, lifted])
    out = tmp_path / "export"
    said = run_export(folder, out)
    assert sorted(os.listdir(str(out))) == [
        "cards.jsonl",
        "checklist.tsv",
        "export.json",
        "library.db.gz",
        "library.jsonl.gz",
    ]
    text = everything(str(out))
    passages, rows = ei.split_lines(lines)
    for _, _, wording in passages:
        assert wording not in text
    for line in rows:
        assert line[2] not in text
    for _, section in WIDGETS + GADGETS:
        if section:
            assert section not in text
    # the owner's own file name ("g.pdf"); a file named after its tag is the checklist's name
    assert '"g.pdf"' not in text and "\tg.pdf" not in text
    assert all('"file"' not in line for line in text.splitlines() if line.startswith("{"))
    for row, para in PARA.items():
        assert (para in text) is (row != WIDGETS[4][0])
    assert (said["rows"], said["exported"], said["missing"], said["too_close"]) == (10, 6, 2, 2)
    assert sorted(said["too_close_rows"]) == sorted([copy["row"], lifted["row"]])
    assert said["stale"] == 0
    assert said["wording"] == "paraphrase" and said["library_built"] == "2031-01-01"
    # the checklist lists every guideline of the library, with the name to save it under
    listed = (out / "checklist.tsv").read_text().splitlines()
    assert listed[0].startswith("tag\tyear")
    assert [x.split("\t")[0] for x in listed[1:]] == [
        "ESC EACTS Gadget 2030",
        "WS widgets 2031",
        "XY none 2029",
    ]
    assert listed[1].endswith("\tESC EACTS Gadget 2030.pdf")


def test_the_exported_index_and_cards_carry_the_paraphrase_and_the_citation(library, tmp_path):
    folder, header, lines = library
    write_paraphrases(folder, lines)
    out = tmp_path / "export"
    said = run_export(folder, out)
    with open(str(out / "library.jsonl.gz"), "rb") as f:
        head, got = ei.read_index(f.read())
    assert head["source"] == "derived" and head["wording"] == "paraphrase"
    docs = head["documents"]
    assert [d["tag"] for d in docs] == ["WS widgets 2031", "ESC EACTS Gadget 2030"]
    assert all(d["passages"] == 0 and d["wording"] == "paraphrase" for d in docs)
    assert docs[1]["also"] == ["Gadget alias 2030"] and docs[1]["sha"] == "b" * 16
    assert (docs[0]["rows"], docs[1]["rows"]) == (5, 2)
    assert "file" not in docs[0]
    passages, rows = ei.split_lines(got)
    assert passages == []
    by_text = {r[2]: r for r in rows}
    sprockets = by_text[PARA[WIDGETS[1][0]]]
    assert sprockets[1] == "p. 3"
    assert sprockets[3]["id"] == row_ids(lines)[WIDGETS[1][0]]
    assert (sprockets[3]["strength"], sprockets[3]["level"], sprockets[3]["section"]) == (
        "strong",
        "B",
        None,
    )
    cards = [json.loads(x) for x in (out / "cards.jsonl").read_text().splitlines()]
    assert cards[0]["wording"] == "paraphrase" and cards[0]["blueprint"] == "f" * 16
    for card in cards[1:]:
        for r in card["rows"]:
            assert r["text"] in PARA.values() and "section" not in r
            assert r["wording"] == "paraphrase"
    pregnancy = next(c for c in cards[1:] if c["decision"].startswith("Whether sprocket"))
    assert pregnancy["rows"][0]["text"] == PARA[WIDGETS[2][0]]
    assert said["cards"]["kept"] == len(cards) - 1


def test_a_card_left_without_rows_is_dropped(library, tmp_path):
    folder, _, lines = library
    write_paraphrases(folder, lines, {WIDGETS[3][0]: PARA[WIDGETS[3][0]]})
    said = run_export(folder, tmp_path / "export")
    cards = [json.loads(x) for x in (tmp_path / "export" / "cards.jsonl").read_text().splitlines()][
        1:
    ]
    assert [c["decision"].split()[0] for c in cards] == ["Which"]
    assert said["cards"]["dropped"] == said["cards"]["cards"] - 1


def test_a_row_the_owner_confirmed_stays_confirmed(library, tmp_path):
    folder, _, lines = library
    write_paraphrases(folder, lines)
    ids = row_ids(lines)
    confirmed = tmp_path / "confirmed.jsonl"
    confirmed.write_text(
        json.dumps({"row": ids[GADGETS[0][0]], "sha": "b" * 16, "tag": "x", "date": "2031-01-01"})
        + "\n"
        # confirmed in a file since replaced: not this one
        + json.dumps({"row": ids[GADGETS[1][0]], "sha": "e" * 16, "tag": "x", "date": "2031-01-01"})
        + "\n"
    )
    out = tmp_path / "export"
    run_export(folder, out, "--confirmed", str(confirmed))
    with open(str(out / "library.jsonl.gz"), "rb") as f:
        _, got = ei.read_index(f.read())
    sure = {r[3]["id"]: r[3]["confirmed"] for r in got}
    assert sure[ids[GADGETS[0][0]]] == 1 and sure[ids[GADGETS[1][0]]] == 0


def test_the_paraphrases_kept_in_the_library_folder_rebuild_nothing(library):
    folder, _, _ = library
    (folder / "_rows" / ex.lf().PARAPHRASES).unlink(missing_ok=True)
    before = ei.library_fingerprint(str(folder))
    (folder / "_rows" / ex.lf().PARAPHRASES).write_text('{"row": "x"}\n')
    assert ei.library_fingerprint(str(folder)) == before


# ---------------------------------------------------------------- a work folder with the export only


@pytest.mark.parametrize("form", ["library.db.gz", "library.jsonl.gz"])
def test_a_work_folder_holding_only_the_export_settles_a_claim_from_a_row(
    library, tmp_path, work, form
):
    folder, _, lines = library
    write_paraphrases(folder, lines)
    out = tmp_path / "export"
    run_export(folder, out)
    shutil.copy(str(out / form), work.p(form))
    got = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=sprocket; pregnant", "--tag", "1=WS widgets 2031",
    )  # fmt: skip
    claim = got["claims"][0]
    assert claim["found"] == []  # no passages
    row = claim["rows"][0]
    assert row["text"] == PARA[WIDGETS[2][0]] and row["wording"] == "paraphrase"
    assert (row["tag"], row["page"], row["strength"], row["level"]) == (
        "WS widgets 2031",
        4,
        "strong",
        "B",
    )
    assert got["indexes"][0]["form"] == ("database" if form.startswith("library.db") else "lines")


def test_the_export_holds_no_abbreviation_or_context_of_a_row(tmp_path_factory, tmp_path):
    """Issue #324: `expanded`, `context`, `abbr` and `unexplained` are the guideline's wording;
    the database and the cards carry them, the export none of them."""
    header, lines = index()
    for line in lines:
        if len(line) > 3:
            line[3].update(
                context="Ctxmarker widgets in children",
                expanded="Expmarker " + line[2],
                abbr=[["QXZ", "abbrmarker gear", "legend"]],
                unexplained=["UNXMARK"],
                disputed=["figures"],
                second_text="Sectmarker " + line[2],  # issue #344: the other reading's wording
            )
    folder = tmp_path_factory.mktemp("lib324")
    (folder / "_index").mkdir()
    (folder / "_rows").mkdir()
    db = str(folder / "_index" / "library.db")
    ei.write_db(db, header, lines)
    cards, _ = ei.build_cards(db, BLUEPRINT, "2031-01-02")
    rows = [r for c in cards[1:] for r in c["rows"]]
    assert rows and all(r["context"].startswith("Ctxmarker") for r in rows)
    assert all(
        r["expanded"].startswith("Expmarker") and r["unexplained"] == ["UNXMARK"] for r in rows
    )
    assert all(r["second_text"].startswith("Sectmarker") for r in rows)
    ei.write_cards(str(folder / "_index" / "cards.jsonl"), cards)
    write_paraphrases(folder, lines)
    out = tmp_path / "export"
    run_export(folder, out)
    text = everything(str(out))
    for word in ("Ctxmarker", "Expmarker", "abbrmarker", "UNXMARK", "QXZ", "Sectmarker"):
        assert word not in text, word
    for key in ('"context"', '"expanded"', '"abbr"', '"unexplained"', '"second_text"'):
        assert key not in text, key
