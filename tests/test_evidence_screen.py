# SPDX-License-Identifier: MIT
"""Issues #684 to #686: the library build screens what it read. A control character (what a PDF
font without a mapping leaves where a sign stood) becomes one visible mark and is never read as
a sign; a passage that is mostly such text, and a passage that repeats another of its document,
are left out; the summary counts them, lists under `check` the documents to look at (lost
characters before a number, a tag without a year, two documents sharing most long passages) and
names its files without their folders; `verify` checks the built files before a push. Every
text here is generated; none is a guideline's."""

import gzip
import json
import shutil
import sqlite3

import pytest

from conftest import load_script
from test_evidence import ei

er = load_script("evidence_rows")

LOST = "\ufffd"
SIGNS = "≥≤<>×±"


def sentence(n, words=60):
    """A generated sentence of its own for each `n`, over 300 characters."""
    return " ".join("widget%dpart%d" % (n, w) for w in range(words)) + "."


def unmapped_pdf(path, lines):
    """A one-page PDF whose font names glyphs no table knows and has no ToUnicode map: codes 2
    and 31 come out of pdftotext as the control characters themselves."""
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        "/Encoding << /Type /Encoding /Differences [2 /widgetsign 31 /gadgetsign] >> >>",
    ]
    body = "BT /F1 10 Tf 14 TL 50 800 Td " + " ".join("(%s) '" % ln for ln in lines) + " ET"
    objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body))
    objs.append(
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 3 0 R >> >> >>"
    )
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += "%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(out)
    out += "xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += "".join("%010d 00000 n \n" % o for o in offsets)
    out += "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(out.encode("latin-1"))


# ---------------------------------------------------------------- lost characters (#684)


def test_a_control_character_becomes_the_mark_and_never_a_sign():
    found = [
        ("p. 1", "Widgets aged \x0265 units are counted, and gadgets within \x03 7 days."),
        ("p. 2", "A widget\x04gadget pair has no number after it, tab\tand line\nkept."),
        ("p. 3", "A clean passage about widgets counted on Mondays, with 12 of them."),
    ]
    kept, counts = ei.screen_passages(found)
    texts = [t for _, t in kept]
    assert texts[0] == "Widgets aged %s65 units are counted, and gadgets within %s 7 days." % (
        LOST,
        LOST,
    )
    assert texts[1].count(LOST) == 1 and "\t" in texts[1] and "\n" in texts[1]
    assert texts[2] == found[2][1]
    assert not any(ei.CONTROL_RE.search(t) for t in texts)
    assert not any(sign in t for sign in SIGNS for t in texts)  # no guess at the sign
    assert counts == {"lost": {"characters": 3, "passages": 2, "before_number": 2}}


def test_a_clean_document_has_no_counts():
    assert ei.screen_passages([("p. 1", sentence(1)), ("p. 2", sentence(2))])[1] == {}


def test_a_passage_of_unmapped_text_is_left_out():
    shifted = "".join(chr(1 + n % 8) + "ab" for n in range(10))  # 10 of 30 characters
    nine = "".join(chr(1 + n % 8) + "ab" for n in range(9))
    long_with_ten = shifted + " " + sentence(3)  # 10 lost, under 3% of it
    assert len(long_with_ten) > 10 / ei.UNREADABLE_SHARE
    kept, counts = ei.screen_passages([("p. 1", shifted), ("p. 2", nine), ("p. 3", long_with_ten)])
    assert [where for where, _ in kept] == ["p. 2", "p. 3"]
    assert counts["unreadable_dropped"] == 1
    assert counts["lost"]["passages"] == 2 and counts["lost"]["characters"] == 19
    assert ei.is_unreadable(shifted) and not ei.is_unreadable(nine)
    assert not ei.is_unreadable(long_with_ten)


def test_a_character_that_reads_as_white_space_is_marked_before_the_lines_are_read(tmp_path):
    """U+001F and U+0085 count as white space or a line end: without the mark at the page they
    would vanish from the passage without a trace."""
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "WIDGET guide 2031.pdf").write_bytes(b"%PDF-1.4 generated")
    page = "1 Counting\n\nWidgets aged \x1f65 units are counted, and gadgets of \x8580 too.\n"

    def run(cmd, **kw):
        return ei.subprocess.CompletedProcess(cmd, 0, page.encode("utf-8"), b"")

    header, lines = ei.build_library(str(folder), "2026-12-19", run, rows=None)
    assert [line[2] for line in lines] == [
        "Widgets aged %s65 units are counted, and gadgets of %s80 too." % (LOST, LOST)
    ]
    assert header["documents"][0]["screen"] == {
        "lost": {"characters": 2, "passages": 1, "before_number": 2}
    }


def test_a_text_file_keeps_its_page_breaks_and_marks_what_would_vanish(tmp_path):
    """U+0009 to U+000D are white space: a form feed or a vertical tab in a text file is a page
    or line break, never a lost character. U+001F is one, and is marked in the file's text
    before its lines are read (it reads as white space there too)."""
    folder = tmp_path / "lib"
    folder.mkdir()
    (folder / "pages 2031.txt").write_text(
        "Widgets are counted on Mondays.\f12 gadgets follow on the next page,\x0b34 after a "
        "vertical tab,\t56 after a tab,\r\n78 after a line end.\n"
    )
    (folder / "lost 2032.txt").write_text("Widgets aged \x1f65 units are counted.\n")
    header, lines = ei.build_library(str(folder), "2026-12-19", rows=None)
    by = {d["file"]: d for d in header["documents"]}
    text = {by_n: t for by_n, _, t in lines}
    assert "screen" not in by["pages 2031.txt"]
    assert LOST not in text[1] and "12 gadgets" in text[1] and "78 after" in text[1]
    assert text[0] == "Widgets aged %s65 units are counted." % LOST
    assert by["lost 2032.txt"]["screen"]["lost"] == {
        "characters": 1,
        "passages": 1,
        "before_number": 1,
    }
    for white in "\t\n\x0b\x0c\r":
        assert not ei.CONTROL_RE.search(white) and ei.mark_lost(white) == white
    for control in "\x00\x08\x0e\x1f\x7f\x9f":
        assert ei.mark_lost(control) == LOST


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="needs pdftotext")
def test_a_pdf_font_without_a_mapping_is_read_with_the_mark(tmp_path):
    folder = tmp_path / "lib"
    folder.mkdir()
    unmapped_pdf(
        folder / "WIDGET guide 2031.pdf",
        ["Widgets aged \\00265 units are counted on Mondays.", "Gadgets of \\03780 are not."],
    )
    raw = ei.pdf_pages(str(folder / "WIDGET guide 2031.pdf"))
    assert "\x02" in raw[0] and "\x1f" in raw[0]  # what the font gives: the fixture holds
    header, lines = ei.build_library(str(folder), "2026-12-19", rows=None)
    text = " ".join(line[2] for line in lines)
    assert "aged %s65 units" % LOST in text and "of %s80 are" % LOST in text
    assert not ei.CONTROL_RE.search(text) and not any(sign in text for sign in SIGNS)
    assert header["documents"][0]["screen"]["lost"]["before_number"] == 2


def test_a_document_of_unmapped_text_alone_says_why_it_is_not_indexed(tmp_path):
    folder = tmp_path / "lib"
    folder.mkdir()
    shifted = "".join(chr(1 + n % 8) + "ab" for n in range(20))
    (folder / "shifted 2031.txt").write_text("%s\n" % shifted)
    (folder / "empty 2031.txt").write_text("\n")
    header, lines = ei.build_library(str(folder), "2026-12-19", rows=None)
    by = {d["file"]: d for d in header["documents"]}
    assert lines == [] and "no readable text" in by["shifted 2031.txt"]["error"]
    assert "no text found" in by["empty 2031.txt"]["error"]


# ---------------------------------------------------------------- repeats and short passages (#686)


def test_a_repeat_within_a_document_is_left_out_and_a_short_passage_counted():
    found = [
        ("p. 1", sentence(1)),
        ("p. 2", "Class Level"),
        ("p. 3", sentence(1)),
        ("p. 4", "Class Level"),
        ("p. 5", "x" * (ei.SHORT_PASSAGE - 1)),
        ("p. 6", "y" * ei.SHORT_PASSAGE),
    ]
    kept, counts = ei.screen_passages(found)
    assert [where for where, _ in kept] == ["p. 1", "p. 2", "p. 5", "p. 6"]
    assert counts == {"repeats_dropped": 2, "short": 2}


def test_a_passage_two_documents_share_is_kept_in_both(tmp_path):
    folder = tmp_path / "lib"
    folder.mkdir()
    for n, name in enumerate(("one 2031.txt", "two 2032.txt")):
        (folder / name).write_text("%s\n\n%s\n" % (sentence(1), sentence(50 + n)))
    header, lines = ei.build_library(str(folder), "2026-12-19", rows=None)
    assert [line[2] for line in lines].count(sentence(1)) == 2
    assert all(
        "screen" not in d or "repeats_dropped" not in d["screen"] for d in header["documents"]
    )


# ---------------------------------------------------------------- two documents sharing passages (#685)


def lines_of(*documents):
    return [[n, "p. 1", text] for n, texts in enumerate(documents) for text in texts]


def docs_of(count):
    return [{"file": "doc%d 2031.txt" % n} for n in range(count)]


def test_two_documents_sharing_most_long_passages_are_a_pair():
    shared = [sentence(n) for n in range(6)]
    one = shared + [sentence(n) for n in range(100, 104)]
    two = shared + [sentence(n) for n in range(200, 214)]
    other = [sentence(n) for n in range(300, 310)]
    assert ei.shared_passages(docs_of(3), lines_of(one, two, other)) == [
        {"documents": ["doc0 2031.txt", "doc1 2031.txt"], "shared": 6, "long": [10, 20]}
    ]


def test_a_pair_needs_the_share_the_number_and_long_passages():
    def pairs(shared, own, length=60):
        texts = [sentence(n, length) for n in range(shared)]
        one = texts + [sentence(n) for n in range(100, 100 + own)]
        two = texts + [sentence(n) for n in range(500, 500 + own)]
        return ei.shared_passages(docs_of(2), lines_of(one, two))

    assert pairs(6, 14)  # 6 of 20: 30%
    assert not pairs(6, 15)  # 6 of 21: under SHARED_SHARE
    assert pairs(ei.SHARED_MIN, 0) and not pairs(ei.SHARED_MIN - 1, 0)
    assert len(sentence(1, 10)) < ei.SHARED_LONG and not pairs(8, 0, length=10)  # short ones


def test_a_passage_many_documents_hold_is_no_pair():
    notice = [sentence(n) for n in range(8)]
    held = [notice + [sentence(1000 + n)] for n in range(ei.SHARED_DOCUMENTS + 1)]
    assert ei.shared_passages(docs_of(len(held)), lines_of(*held)) == []
    assert len(ei.shared_passages(docs_of(len(held) - 1), lines_of(*held[:-1]))) == 6


def test_a_repeat_inside_one_document_counts_once():
    """Read from lines not screened (an older index): a document's own repeat is one passage."""
    texts = [sentence(n) for n in range(5)]
    got = ei.shared_passages(docs_of(2), lines_of(texts + texts, texts))
    assert got[0]["shared"] == 5 and got[0]["long"] == [5, 5]


# ---------------------------------------------------------------- the summary


def library(tmp_path):
    """Paragraphs long enough that each is a passage of its own."""
    folder = tmp_path / "lib"
    folder.mkdir()
    shared = "\n\n".join(sentence(n) for n in range(6))
    lost = "\n\n".join(
        "Widget group %d is aged \x02%d units at the count. %s" % (n, 60 + n, sentence(1000 + n))
        for n in range(ei.CHECK_LOST)
    )
    few = "\n\n".join(
        "Gadget group %d is aged \x02%d units at the count. %s" % (n, 60 + n, sentence(2000 + n))
        for n in range(ei.CHECK_LOST - 1)
    )
    shifted = "".join(chr(1 + n % 8) + "ab" for n in range(400))  # a passage of its own
    (folder / "ALPHA widgets 2031.txt").write_text("%s\n\n%s\n\n%s\n" % (shared, lost, shifted))
    (folder / "BETA gadgets 2032.txt").write_text("%s\n\n%s\n" % (shared, few))
    (folder / "GAMMA NG1.txt").write_text("Gamma text of its own, about counting widgets.\n")
    (folder / "notes.txt").write_text("Local notes of the owner about counting gadgets.\n")
    (folder / "library.json").write_text(
        json.dumps({"documents": [{"file": "GAMMA NG1.txt", "tag": "GAMMA NG1"}]})
    )
    return folder


def build(tmp_path, capsys, *more):
    folder = library(tmp_path)
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    args = ["library", str(folder), "--out", str(out / "library.jsonl.gz"), "--no-cards"]
    assert ei.main(args + list(more)) == 0
    return folder, out, json.loads(capsys.readouterr().out)


def test_the_summary_lists_what_to_look_at_and_counts_the_screen(tmp_path, capsys):
    folder, out, said = build(tmp_path, capsys)
    why = {(c["document"], c.get("with")): c["why"] for c in said["check"]}
    assert said["check_count"] == len(said["check"]) == 3
    alpha = why[("ALPHA widgets 2031.txt", None)]
    assert "%d directly before a number" % ei.CHECK_LOST in alpha
    assert "1 unreadable passages left out" in alpha
    assert "no year" in why[("GAMMA NG1.txt", None)]
    assert "share 6" in why[("ALPHA widgets 2031.txt", "BETA gadgets 2032.txt")]
    # under the threshold, with a year, or without a tag: not listed
    assert not any(c["document"] in ("BETA gadgets 2032.txt", "notes.txt") for c in said["check"])
    assert said["shared_passages"] == [
        {
            "documents": ["ALPHA widgets 2031.txt", "BETA gadgets 2032.txt"],
            "shared": 6,
            "long": [16, 15],
        }
    ]
    assert said["screen"] == {
        "lost": {
            "documents": 2,
            "passages": 2 * ei.CHECK_LOST - 1,
            "characters": 2 * ei.CHECK_LOST - 1,
            "before_number": 2 * ei.CHECK_LOST - 1,
            "rows": 0,
        },
        "unreadable_dropped": {
            "passages": 1,
            "documents": [{"document": "ALPHA widgets 2031.txt", "passages": 1}],
        },
        "repeats_dropped": 0,
        "garbled": {"documents": 0, "powers": 0, "signs": 0, "rows": 0},
        "short": 0,
    }
    with gzip.open(out / "library.jsonl.gz", "rt", encoding="utf-8") as f:
        text = f.read()
    assert not ei.CONTROL_RE.search(text.replace("\n", "")) and text.count(LOST) == 19


def test_the_summary_names_its_files_without_their_folders(tmp_path, capsys):
    folder, out, said = build(tmp_path, capsys)
    assert said["out"] == "library.jsonl.gz" and said["db"] == "library.db"
    assert str(tmp_path) not in json.dumps(said)
    assert (out / said["db"]).is_file()
    assert (
        ei.main(
            ["library", str(folder), "--out", str(out / "library.jsonl.gz"), "--no-cards"]
            + ["--if-changed"]
        )
        == 0
    )
    again = json.loads(capsys.readouterr().out)
    assert again == {"ok": True, "unchanged": True, "out": "library.jsonl.gz"}


def test_a_changed_screen_rebuilds(tmp_path, monkeypatch):
    folder = library(tmp_path)
    before = ei.library_fingerprint(str(folder))
    assert ei.library_fingerprint(str(folder)) == before
    monkeypatch.setattr(ei, "SCREEN_VERSION", ei.SCREEN_VERSION + 1)
    assert ei.library_fingerprint(str(folder)) != before


class Rows:
    """A rows module that reads two rows of any file, the first with a control character."""

    TEXTS = ("Count widgets aged \x0265 units.", "Count gadgets on Mondays.")

    def __init__(self, texts=TEXTS):
        self.texts = texts

    def Reading(self, run):  # noqa: N802 - evidence_rows' name
        return None

    flat_powers = staticmethod(er.flat_powers)
    odd_signs = staticmethod(er.odd_signs)

    def read_guideline(self, path, tag, kept, reading, sha, n):
        return [[n, "p. 1", t, {"id": "r%d" % i}] for i, t in enumerate(self.texts)], {
            "abbreviations": [],
            "rows": len(self.texts),
        }


def test_the_build_counts_a_row_with_a_control_character_and_leaves_its_wording(tmp_path):
    (tmp_path / "WIDGET guide 2031.txt").write_text(sentence(1) + "\n")
    doc = {"tag": "WIDGET guide 2031", "sha": "0" * 16, "file": "WIDGET guide 2031.txt"}
    got, _, lines, _ = ei.index_document(str(tmp_path), doc["file"], dict(doc), 0, Rows(), {})
    assert got["screen"] == {"rows_lost": 1} and got["rows"] == 2
    assert [line[2] for line in lines] == list(Rows.TEXTS)  # as read: its answers go by it
    clean = Rows(Rows.TEXTS[1:])
    got, _, _, _ = ei.index_document(str(tmp_path), doc["file"], dict(doc), 0, clean, {})
    assert "screen" not in got


def test_a_row_with_a_control_character_is_counted_and_keeps_its_wording():
    docs = [{"file": "a 2031.pdf", "tag": "A 2031", "year": 2031, "screen": {"rows_lost": 2}}]
    screen, check, found = ei.screen_summary(docs, [])
    assert screen["lost"]["rows"] == 2 and found == 1
    assert check == [{"document": "a 2031.pdf", "why": "2 rows hold a lost character"}]


def test_a_long_check_list_says_how_many_it_leaves_out():
    most = ei.CHECK_LISTED
    docs = [{"file": "n%03d.txt" % n, "tag": "N %d" % n, "year": None} for n in range(most + 2)]
    docs += [
        {"file": "l%03d 2031.txt" % n, "tag": "L", "year": 2031, "screen": {"rows_lost": 1}}
        for n in range(most + 3)
    ]
    pairs = [
        {"documents": ["a%d" % n, "b%d" % n], "shared": 9, "long": [9, 9]}
        for n in range(ei.SHARED_LISTED + 4)
    ]
    _, check, found = ei.screen_summary(docs, pairs)
    assert len(check) == 2 * most + ei.SHARED_LISTED
    assert found == len(check) + 2 + 3 + 4
    _, check, found = ei.screen_summary(docs[:most], pairs[: ei.SHARED_LISTED])
    assert found == len(check) == most + ei.SHARED_LISTED  # at the cut: nothing left out


def test_the_summary_counts_what_its_check_list_leaves_out():
    def said(flagged, no_year):
        docs = [
            {"file": "f%03d 2031.txt" % n, "tag": "F", "year": 2031, "passages": 1, "flag": "x"}
            for n in range(flagged)
        ] + [
            {"file": "n%03d.txt" % n, "tag": "N %d" % n, "year": None, "passages": 1}
            for n in range(no_year)
        ]
        header = ei.header_of("personal", "2026-12-19", docs)
        return ei.summary(header, [], "out/library.jsonl.gz", b"")

    most = ei.CHECK_LISTED
    cut = said(most + 5, most + 1)
    assert len(cut["check"]) == 2 * most and cut["check_count"] == 2 * most + 6
    assert cut["check_not_listed"] == 6
    whole = said(most, 1)
    assert whole["check_count"] == len(whole["check"]) == most + 1
    assert "check_not_listed" not in whole


# ---------------------------------------------------------------- verify (#686)


def built(tmp_path, capsys):
    """A built library staged as the library update stages it: the four files in one folder."""
    folder, out, said = build(tmp_path, capsys)
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "summary.json").write_text(json.dumps(said))
    shutil.copy(out / "library.jsonl.gz", stage)
    with open(out / "library.db", "rb") as f:
        (stage / "library.db.gz").write_bytes(gzip.compress(f.read()))
    return stage, said


def verify(stage, capsys):
    code = ei.main(["verify", str(stage)])
    said = json.loads(capsys.readouterr().out)
    assert said["ok"] is (code == 0)
    return said


def repack(stage, change):
    plain = stage / "plain.db"
    plain.write_bytes(gzip.decompress((stage / "library.db.gz").read_bytes()))
    db = sqlite3.connect(str(plain))
    change(db)
    db.commit()
    db.close()
    (stage / "library.db.gz").write_bytes(gzip.compress(plain.read_bytes()))
    plain.unlink()


def test_verify_passes_a_build_and_reads_only(tmp_path, capsys):
    stage, summary = built(tmp_path, capsys)
    before = {p.name: p.read_bytes() for p in stage.iterdir()}
    said = verify(stage, capsys)
    assert said["ok"] and said["problems"] == [] and said["notes"] == []
    want = {k: summary[k] for k in ("documents", "passages", "rows")}
    assert said["counts"]["summary"] == said["counts"]["lines"] == said["counts"]["db"] == want
    assert want["passages"] > 0
    assert sorted(said["files"]) == ["library.db.gz", "library.jsonl.gz", "summary.json"]
    assert {p.name: p.read_bytes() for p in stage.iterdir()} == before


def test_verify_reads_a_database_that_is_not_packed(tmp_path, capsys):
    stage, _ = built(tmp_path, capsys)
    (stage / "library.db").write_bytes(gzip.decompress((stage / "library.db.gz").read_bytes()))
    (stage / "library.db.gz").unlink()
    assert verify(stage, capsys)["ok"]


@pytest.mark.parametrize("name", ["library.jsonl.gz", "library.db.gz"])
def test_verify_refuses_an_archive_cut_short(tmp_path, capsys, name):
    stage, _ = built(tmp_path, capsys)
    data = (stage / name).read_bytes()
    (stage / name).write_bytes(data[: len(data) // 2])
    said = verify(stage, capsys)
    assert not said["ok"] and any(p.startswith(name) for p in said["problems"])


@pytest.mark.parametrize("name", ["summary.json", "library.jsonl.gz", "library.db.gz"])
def test_verify_refuses_a_missing_file(tmp_path, capsys, name):
    stage, _ = built(tmp_path, capsys)
    (stage / name).unlink()
    said = verify(stage, capsys)
    assert not said["ok"] and any("not there" in p for p in said["problems"])


def test_verify_refuses_a_summary_that_is_not_a_build(tmp_path, capsys):
    stage, _ = built(tmp_path, capsys)
    (stage / "summary.json").write_text(json.dumps({"ok": True, "unchanged": True}))
    assert "not the summary of a build" in " ".join(verify(stage, capsys)["problems"])


def test_verify_refuses_counts_that_disagree(tmp_path, capsys):
    stage, summary = built(tmp_path, capsys)
    (stage / "summary.json").write_text(json.dumps(dict(summary, passages=summary["passages"] + 1)))
    said = verify(stage, capsys)
    assert not said["ok"] and len(said["problems"]) == 2  # the lines and the database
    assert all(p.startswith("passages: the summary says") for p in said["problems"])


def test_verify_refuses_a_database_that_lost_passages(tmp_path, capsys):
    stage, _ = built(tmp_path, capsys)
    repack(stage, lambda db: db.execute("delete from passages where id = 1"))
    problems = verify(stage, capsys)["problems"]
    assert any("meta says" in p for p in problems)
    assert any("the database holds" in p for p in problems)


def test_verify_refuses_what_the_integrity_check_reports(tmp_path, capsys):
    """A database that opens, counts right and raises nothing, and that SQLite's integrity check
    still faults: a column declared not null that holds a null."""
    stage, _ = built(tmp_path, capsys)

    def change(db):
        db.execute("update passages set locator = null where id = 1")
        db.execute("pragma writable_schema = on")
        db.execute(
            "update sqlite_master set sql = replace(sql, 'locator text', 'locator text not null') "
            "where name = 'passages'"
        )

    repack(stage, change)
    said = verify(stage, capsys)
    assert not said["ok"] and len(said["problems"]) == 1
    assert said["problems"][0].startswith("library.db: integrity_check: ")
    assert said["counts"]["db"] == said["counts"]["lines"]  # nothing else is wrong with it


def test_verify_refuses_a_damaged_database(tmp_path, capsys):
    stage, _ = built(tmp_path, capsys)
    data = bytearray(gzip.decompress((stage / "library.db.gz").read_bytes()))
    data[4096 : 4096 + 2048] = b"\xff" * 2048  # pages after the first, overwritten
    (stage / "library.db.gz").write_bytes(gzip.compress(bytes(data)))
    said = verify(stage, capsys)
    assert not said["ok"] and any(p.startswith("library.db: ") for p in said["problems"])


def test_verify_refuses_a_damaged_full_text_index(tmp_path, capsys):
    if not ei.has_fts5():
        pytest.skip("needs FTS5")
    stage, _ = built(tmp_path, capsys)
    repack(stage, lambda db: db.execute("delete from passages_fts_data where id > 10"))
    said = verify(stage, capsys)
    assert not said["ok"] and any(p.startswith("library.db: ") for p in said["problems"])


def test_verify_asks_each_full_text_index_for_its_own_check(tmp_path, capsys, monkeypatch):
    """A newer SQLite's integrity check reads the full-text indexes too; an older one does not,
    so each index is asked itself."""
    if not ei.has_fts5():
        pytest.skip("needs FTS5")
    stage, _ = built(tmp_path, capsys)
    asked, connect = [], sqlite3.connect

    def traced(*args, **kw):
        db = connect(*args, **kw)
        db.set_trace_callback(asked.append)
        return db

    monkeypatch.setattr(ei.sqlite3, "connect", traced)
    assert verify(stage, capsys)["ok"]
    for table in ("passages_fts", "rows_fts"):
        assert "insert into %s(%s) values('integrity-check')" % (table, table) in asked


def test_verify_notes_a_big_database_and_refuses_one_too_big(tmp_path, capsys, monkeypatch):
    stage, _ = built(tmp_path, capsys)
    size = (stage / "library.db.gz").stat().st_size
    monkeypatch.setattr(ei, "BIG_DB", size)
    assert verify(stage, capsys)["notes"] == []  # at the mark, not over it
    monkeypatch.setattr(ei, "BIG_DB", size - 1)
    said = verify(stage, capsys)
    assert said["ok"] and len(said["notes"]) == 1 and "warns at 50 MB" in said["notes"][0]
    monkeypatch.setattr(ei, "REFUSED_DB", size)
    said = verify(stage, capsys)
    assert not said["ok"] and "refuses 100 MB" in said["problems"][0]


def test_verify_checks_the_cards_file_the_summary_names(tmp_path, capsys):
    stage, summary = built(tmp_path, capsys)
    (stage / "summary.json").write_text(json.dumps(dict(summary, cards={"cards": 1})))
    assert "cards.jsonl: not there" in " ".join(verify(stage, capsys)["problems"])
    card = {"point": "a/b/c", "tag": "A 2031", "rows": []}
    lines = [ei.lf.cards_header("2026-12-19"), card]
    (stage / "cards.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    said = verify(stage, capsys)
    assert said["ok"] and said["counts"]["cards"] == 1
    (stage / "cards.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines + [card]))
    assert "2 cards, the summary says 1" in " ".join(verify(stage, capsys)["problems"])
    (stage / "cards.jsonl").write_text('{"kind": "something else"}\n')
    assert "cards.jsonl: " in " ".join(verify(stage, capsys)["problems"])


def test_the_build_counts_the_figures_that_read_as_another(tmp_path):
    """A power of ten read flat, or a sign read as another character, that the fixes left: the
    document is listed with how many, and a row that holds one is counted."""
    text = sentence(1) + " Give under 104 colony forming units, and 107-109 IU/mL of gadget."
    text += " Widgets aged , 65 years, wide .20 mm and $3 days old."
    (tmp_path / "WIDGET guide 2031.txt").write_text(text + "\n")
    doc = {"tag": "WIDGET guide 2031", "year": 2031, "file": "WIDGET guide 2031.txt", "sha": "0"}
    rows = Rows(("Give under 104 cells/L of widgets.", "Count gadgets on Mondays."))
    got, _, _, _ = ei.index_document(str(tmp_path), doc["file"], dict(doc), 0, rows, {})
    assert got["screen"] == {"flat_powers": 2, "odd_signs": 3, "rows_garbled": 1}
    screen, check, _ = ei.screen_summary([got], [])
    assert screen["garbled"] == {"documents": 1, "powers": 2, "signs": 3, "rows": 1}
    (why,) = [c["why"] for c in check]
    assert "2 powers of ten" in why and "3 signs" in why and "1 rows hold" in why
    got["screen"] = {"odd_signs": ei.CHECK_SIGNS - 1}
    assert ei.screen_summary([got], [])[1] == []  # one or two may be what they look like
