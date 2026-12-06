# SPDX-License-Identifier: MIT
"""The learner's pictures go with the deck's Anki export (issue #208, parent #192; ADR 0025).

Anki's text import carries no media and a browser cannot write an .apkg without a library, so a
deck with pictures exports a ZIP: the notes file as HTML (`#html:true`), each card with a picture
showing it on Back Extra (<img>), the pictures in `collection.media/`, and a READ ME saying where
they go. Without a picture the export stays the plain text file. A card's suggested figure (#206)
goes on Back Extra, and its link into the CSV's `figure` column. Run under node like the rest of
the deck (tests/deck_harness.js)."""

import base64
import csv
import io
import json
import os
import zipfile

import pytest

from test_deck import core
from test_deck_figures import FIGURE, card, db_of, image_marked, run

DAY = "2026-11-28"


def jpeg(n=3000, seed=1):
    """A JPEG data URL with varied bytes (the decoder must give them back exactly)."""
    raw = bytes((i * 7 + seed * 13 + (i >> 3)) % 256 for i in range(n))
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode(), raw


def package(tmp_path, cards, pictures):
    out = core(
        tmp_path,
        """
      const p = DeckFigures.ankiPackage(%s, new Map(%s), "%s");
      p && {filename: p.filename, pictures: p.pictures, bytes: Array.from(p.data)}
    """
        % (json.dumps(cards), json.dumps(list(pictures.items())), DAY),
    )
    if out is None:
        return None, None
    return out, zipfile.ZipFile(io.BytesIO(bytes(out["bytes"])))


def notes(text):
    body = "".join(line for line in text.splitlines(True) if not line.startswith("#"))
    return list(csv.reader(io.StringIO(body, newline=""), delimiter="\t"))


@pytest.mark.parametrize("n", [3000, 3001, 3002, 1])
def test_a_pictures_bytes_come_back_exactly_from_its_data_url(tmp_path, n):
    url, raw = jpeg(n)
    out = core(tmp_path, "Array.from(DeckFigures.jpegBytes(%s))" % json.dumps(url))
    assert bytes(out) == raw


def test_the_zip_holds_the_notes_the_pictures_and_where_they_go(tmp_path):
    a, b = card(1), card(2, figure=None)
    plain = card(3, cloze="Give <5 mg & {{c1::wait}}")
    gone = card(4, gone="2026-11-01")
    url_a, raw_a = jpeg(3000, 1)
    url_b, raw_b = jpeg(2000, 2)
    url_g, _ = jpeg(100, 3)
    out, z = package(
        tmp_path,
        [a, b, plain, gone],
        {a["id"]: url_a, b["id"]: url_b, gone["id"]: url_g, "cme-nowhere": url_a},
    )
    assert out["filename"] == "clinical-cme-deck-%s-anki.zip" % DAY and out["pictures"] == 2
    assert z.testzip() is None  # every entry's CRC is right
    names = z.namelist()
    media_a, media_b = ("collection.media/clinical-cme-%s.jpg" % c["id"] for c in (a, b))
    assert names == ["clinical-cme-deck-%s-anki.txt" % DAY, "READ ME.txt", media_a, media_b]
    assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())
    assert z.read(media_a) == raw_a and z.read(media_b) == raw_b
    readme = z.read("READ ME.txt").decode("utf-8")
    assert "collection.media" in readme and "File > Import" in readme
    assert "Allow HTML in fields" in readme
    text = z.read(names[0]).decode("utf-8")
    assert (
        "#html:true\n" in text and "#html:false" not in text and text.startswith("#separator:tab")
    )
    rows = {r[3]: r for r in notes(text)}
    assert set(rows) == {a["id"], b["id"], plain["id"]}  # a card gone is not exported
    back_a = rows[a["id"]][1]
    assert back_a.endswith('<br><img src="clinical-cme-%s.jpg">' % a["id"])
    assert '<a href="%s"' % FIGURE["link"] in back_a and "Look at the ring" in back_a
    assert rows[b["id"]][1].endswith('<img src="clinical-cme-%s.jpg">' % b["id"])
    assert "Figure:" not in rows[b["id"]][1]
    # HTML now: the text is escaped, so a '<' in a card stays text
    assert rows[plain["id"]][0] == "Give &lt;5 mg &amp; {{c1::wait}}"
    assert "<img" not in rows[plain["id"]][1]


def test_a_statement_is_one_note_with_one_picture(tmp_path):
    sib = [
        dict(card(4), id="cme-s.c1", statement="cme-s", blank=1),
        dict(card(4), id="cme-s.c2", statement="cme-s", blank=2),
    ]
    url, _ = jpeg()
    _, z = package(tmp_path, sib, {"cme-s": url})
    assert [n for n in z.namelist() if n.endswith(".jpg")] == [
        "collection.media/clinical-cme-cme-s.jpg"
    ]
    (row,) = notes(z.read(z.namelist()[0]).decode())
    assert row[3] == "cme-s" and row[1].count("<img") == 1


def test_without_a_picture_there_is_no_zip(tmp_path):
    a = card(1)
    bad = "data:image/png;base64,AAAA"  # not one the deck keeps
    assert package(tmp_path, [a], {})[0] is None
    assert package(tmp_path, [a], {a["id"]: bad})[0] is None


def test_a_media_file_name_is_safe(tmp_path):
    out = core(tmp_path, 'DeckFigures.mediaName("cme-a/../b c")')
    assert out == "clinical-cme-cme-a____b_c.jpg"


def test_two_ids_made_the_same_file_name_keep_both_pictures(tmp_path):
    a, b = dict(card(1), id="cme-a.b"), dict(card(2), id="cme-a_b")
    url_a, raw_a = jpeg(500, 1)
    url_b, raw_b = jpeg(600, 2)
    _, z = package(tmp_path, [a, b], {a["id"]: url_a, b["id"]: url_b})
    pics = [n for n in z.namelist() if n.endswith(".jpg")]
    assert pics == [
        "collection.media/clinical-cme-cme-a_b.jpg",
        "collection.media/clinical-cme-cme-a_b-2.jpg",
    ]
    assert [z.read(n) for n in pics] == [raw_a, raw_b]
    rows = {r[3]: r for r in notes(z.read(z.namelist()[0]).decode())}
    assert rows["cme-a.b"][1].endswith('<img src="clinical-cme-cme-a_b.jpg">')
    assert rows["cme-a_b"][1].endswith('<img src="clinical-cme-cme-a_b-2.jpg">')


def test_the_plain_anki_file_and_the_csv_carry_the_suggested_figure(tmp_path):
    a, b = card(1), card(2, figure=None)
    text = core(tmp_path, "DeckComforts.anki(%s)" % json.dumps([a, b]))
    assert "#html:false" in text
    rows = {r[3]: r for r in notes(text)}
    assert rows[a["id"]][1].endswith(" — Figure: Radiopaedia %s Look at the ring" % FIGURE["link"])
    assert "Figure" not in rows[b["id"]][1]
    sheet = core(tmp_path, "DeckComforts.csv(%s)" % json.dumps([a, b]))
    by = {r["id"]: r for r in csv.DictReader(io.StringIO(sheet, newline=""))}
    assert by[a["id"]]["figure"] == FIGURE["link"] and by[b["id"]]["figure"] == ""


# ---- the page ----------------------------------------------------------------------------------


def test_the_page_exports_a_zip_when_a_card_has_a_picture(tmp_path):
    a, b = card(1), card(2)
    url, raw = jpeg()
    db = db_of(a, b, **image_marked(a, url=url))
    out = run(tmp_path, db, actions=["more-open", "export-anki"], downloads=True)
    (f,) = out["saved"]
    assert f["filename"] == "clinical-cme-deck-%s-anki.zip" % DAY
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(f["data"]["base64"])))
    assert z.read("collection.media/clinical-cme-%s.jpg" % a["id"]) == raw
    assert "READ ME.txt" in out["ids"]["status"]["text"]
    assert not [w for w in out["writes"] if not w.startswith("deck/")]
    # no picture: the plain text file, as before
    plain = run(tmp_path, db_of(a, b), actions=["more-open", "export-anki"], downloads=True)
    assert plain["saved"][0]["filename"] == "clinical-cme-deck-%s-anki.txt" % DAY


@pytest.mark.parametrize("code", ["rejected_extension", "extension_not_enabled"])
def test_a_view_that_cannot_save_a_zip_says_so(tmp_path, code):
    a = card(1)
    url, _ = jpeg()
    out = run(
        tmp_path,
        db_of(a, **image_marked(a, url=url)),
        actions=["more-open", "export-anki"],
        downloads=code,
    )
    assert out["saved"] == [] and not out["ids"]["export-box"]["hidden"]
    assert out["ids"]["status"]["text"].startswith("This app cannot save a .zip")


def test_the_engine_never_sees_a_picture():
    # the engine's own Anki file (close, folder stores) has no pictures: nothing in it knows them
    from conftest import SKILL

    folder = os.path.join(SKILL, "scripts", "cme_engine")
    for name in os.listdir(folder):
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                assert "collection.media" not in f.read()
