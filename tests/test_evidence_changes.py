# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""Issue #823: what a rebuilt index changed, page by page, and the bank claims that stand on a
changed page. Two made-up libraries and a made-up bank."""

import gzip
import json

from conftest import load_script
from test_evidence import ei

ec = load_script("evidence_changes")

OLD = {
    1: "Widgets aged 65 are oiled at night.",
    2: "Give 75100 drops of oil.",
    3: "Gears are weighed twice in winter.",
    4: "Cogs are cleaned.",
    5: "Axles are painted.",
}
NEW = {
    1: "Widgets aged \u226565 are oiled at night.",
    2: "Give 75-100 drops of oil.",
    3: "Gears are weighed.",
    4: "Cogs are cleaned. Then they are counted.",
    5: OLD[5],
}


def index(folder, pages, sha="s1", more=(), rows=()):
    folder.mkdir()
    docs = [{"tag": "WIDGET 2031", "file": "WIDGET 2031.pdf", "sha": sha}]
    lines = [[0, "p. %d" % n, t] for n, t in sorted(pages.items())] + [list(m) for m in more]
    ei.write_db(
        str(folder / "library.db"), ei.header_of("personal", "2031-01-01", docs), lines + list(rows)
    )
    return str(folder)


def claim(cid, page, statement="Widgets are oiled.", **more):
    source = {"title": "WIDGET 2031", "body": "WIDGET", "year": 2031}
    return dict(
        {"id": cid, "point": "X-01a#1", "statement": statement, "source": source},
        locator="p. %d \u00b7 4.2" % page,
        standing="checked",
        **more,
    )


def bank(folder, *claims):
    (folder / "claims" / "X").mkdir(parents=True)
    with open(str(folder / "claims" / "X" / "X-01a.jsonl"), "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(c) + "\n" for c in claims))
    return str(folder)


def test_each_page_is_told_with_its_reasons_and_nothing_of_its_text(tmp_path, capsys):
    note = (0, "p. 5 \u00b7 Correction printed on p. 9", "Axles are not painted.")
    old, new = index(tmp_path / "a", OLD), index(tmp_path / "b", NEW, more=[note])
    out = tmp_path / "changed.json"
    assert ec.main([old, new, "--out", str(out)]) == 0
    said = json.loads(capsys.readouterr().out)
    whole = json.loads(out.read_text(encoding="utf-8"))
    pages = {p: set(why) for p, why in whole["pages_by_document"]["WIDGET 2031.pdf"]}
    assert pages == {
        1: {"signs"},
        2: {"signs", "figures"},
        3: {"lost"},
        4: {"gained", "signs"},
        5: {"correction"},
    }
    assert said["why"]["lost"] == 1 and said["documents_gone"] == 0
    assert "oiled" not in out.read_text(encoding="utf-8")


def test_the_claims_on_changed_pages_are_listed_the_closest_first(tmp_path, capsys):
    old, new = index(tmp_path / "a", OLD), index(tmp_path / "b", NEW)
    clone = bank(
        tmp_path / "bank",
        claim("c-far", 1),
        claim("c-near", 2, "Give 100 drops."),
        claim("c-same", 5),
        dict(claim("c-lapsed", 1), standing="lapsed"),
        dict(claim("c-other", 1), source={"title": "GEAR 2030"}),
    )
    out = tmp_path / "changed.json"
    assert ec.main([old, new, "--bank", clone, "--out", str(out)]) == 0
    said = json.loads(capsys.readouterr().out)
    listed = json.loads(out.read_text(encoding="utf-8"))["claims_listed"]
    assert [(c["id"], c["closer"]) for c in listed] == [("c-near", True), ("c-far", False)]
    assert (said["claims"], said["claims_closer"]) == (2, 1)
    assert "statement" not in listed[0]


def test_a_word_that_a_hyphen_joins_or_parts_is_not_lost(tmp_path):
    assert ec.lost_words("pre and postoiling", "pre- and post-oiling") == {}
    assert ec.lost_words("oiled twice twice", "oiled twice") == {"twice": 1}


def test_a_row_reworded_changes_its_page_and_a_missing_one_is_named(tmp_path, capsys):
    row = [0, "p. 5", "Paint axles over 5.", {"id": "s1:t1", "page": 5}]
    gone = [0, "p. 5", "Paint hubs.", {"id": "s1:t2", "page": 5}]
    old = index(tmp_path / "a", OLD, rows=[row, gone])
    new = index(tmp_path / "b", OLD, rows=[[0, "p. 5", "Paint axles \u22655.", row[3]]])
    said, whole = ec.report(old, new)
    assert (said["rows_changed"], whole["rows_gone_ids"], said["pages"]) == (1, ["s1:t2"], 1)


def test_a_packed_index_is_read_and_a_missing_one_said(tmp_path, capsys):
    old = index(tmp_path / "a", OLD)
    (tmp_path / "p").mkdir()
    with open(old + "/library.db", "rb") as f, gzip.open(
        str(tmp_path / "p" / "library.db.gz"), "wb"
    ) as g:
        g.write(f.read())
    assert ec.report(old, str(tmp_path / "p"))[0]["pages"] == 0
    assert ec.main([old, str(tmp_path / "none")]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
