# SPDX-License-Identifier: MIT
"""Issue #243: evidence beforehand. `evidence-match` finds a claim's passages in the evidence
indexes of the work folder (the learner's own library, the open-text index) before anything is
looked for on the web; evidence_index.py, which does not ship, builds those indexes."""

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import urllib.error

import pytest

from conftest import SKILL, load_script
from examples import cme
from test_work_folder import Round

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ei = load_script("evidence_index")

AF = (
    "Oral anticoagulation is recommended in patients with atrial fibrillation and a CHA2DS2-VA "
    "score of 2 or more to prevent ischaemic stroke. A direct oral anticoagulant is preferred "
    "over a vitamin K antagonist, except with a mechanical heart valve."
)
PERSONAL = (
    {
        "kind": "evidence_index",
        "built": "2026-12-08",
        "source": "personal",
        "documents": [
            {
                "tag": "ESC AF 2024",
                "title": "Atrial fibrillation",
                "year": 2024,
                "url": "https://x.example/af",
            },
            {"tag": None, "title": "Old AF text", "year": 2016, "url": None},
        ],
    },
    [
        [0, "p. 1 · 1. Introduction", "This guideline covers atrial fibrillation in adults."],
        [0, "p. 23 · 4.2 Anticoagulation", AF],
        [
            0,
            "p. 24 · 4.2 Anticoagulation",
            "Antiplatelet therapy is not an alternative to anticoagulation in atrial fibrillation.",
        ],
        [
            0,
            "p. 25 · 4.2 Anticoagulation",
            "Anticoagulation in atrial fibrillation after ablation continues for two months.",
        ],
        [
            1,
            "p. 9",
            "Anticoagulation for atrial fibrillation: a vitamin K antagonist with a target INR of 2 to 3.",
        ],
    ],
)
OPEN = (
    {
        "kind": "evidence_index",
        "built": "2026-12-07",
        "source": "open",
        "documents": [
            {
                "tag": "SSC 2026",
                "title": "Sepsis",
                "year": 2026,
                "url": "https://doi.org/10.1/x",
                "licence": "cc by",
            }
        ],
    },
    [
        [
            0,
            "Fluids",
            "For sepsis-induced hypoperfusion at least 30 mL/kg of crystalloid is suggested within 3 hours.",
        ],
        [
            0,
            "Anticoagulation",
            "Atrial fibrillation in sepsis: anticoagulation is decided case by case.",
        ],
    ],
)


def write(path, index, plain=False):
    header, rows = index
    text = "\n".join(json.dumps(x) for x in [header] + rows) + "\n"
    with open(path, "wb") as f:
        f.write(text.encode() if plain else gzip.compress(text.encode()))


def loaded(*indexes):
    return [cme.LinesIndex(h["source"], h, rows) for h, rows in indexes]


# ---------------------------------------------------------------- matching


def test_a_passage_needs_two_of_the_keywords_and_the_most_keywords_come_first():
    found, need = cme.match_passages(
        loaded(PERSONAL), ["atrial fibrillation", "anticoagulation", "vitamin K antagonist"]
    )
    assert need == 2 and [p["locator"] for p in found] == [
        "p. 23 · 4.2 Anticoagulation",  # all three, in the newer document
        "p. 9",  # all three, older
        "p. 24 · 4.2 Anticoagulation",  # two: a document gives at most two passages
    ]
    assert found[0]["matched"] == ["atrial fibrillation", "anticoagulation", "vitamin K antagonist"]
    assert found[0]["text"] == AF and found[0]["url"] == "https://x.example/af"
    assert cme.match_passages(loaded(PERSONAL), ["warfarin", "anticoagulation"])[0] == []
    one, need = cme.match_passages(loaded(PERSONAL), ["ablation"])
    assert need == 1 and [p["locator"] for p in one] == ["p. 25 · 4.2 Anticoagulation"]


def test_the_tagged_document_first_then_the_learners_library_then_the_newer_document():
    both = loaded(PERSONAL, OPEN)
    words = ["atrial fibrillation", "anticoagulation"]
    found, _ = cme.match_passages(both, words, top=5)
    # a document gives at most two passages: two of 2024, one of 2016, then the open index
    assert [p["source"] for p in found] == ["personal"] * 3 + ["open"]
    assert found[0]["year"] == 2024 and found[2]["year"] == 2016
    tagged, _ = cme.match_passages(both, words, tag="ssc 2026")
    assert tagged[0]["source"] == "open" and tagged[0]["tag"] == "SSC 2026"
    # British and American spelling alike, as for the podcast keywords
    assert cme.match_passages(both, ["ischemic stroke", "anticoagulant"])[0][0][
        "locator"
    ].startswith("p. 23")


def test_a_passage_is_cut_to_the_length_a_claim_needs():
    long = (dict(PERSONAL[0]), [[0, "p. 1", "anticoagulation atrial fibrillation " + "x" * 5000]])
    words = ["anticoagulation", "atrial fibrillation"]
    found, _ = cme.match_passages(loaded(long), words)
    assert found[0]["text"].startswith("anticoagulation atrial fibrillation")
    assert len(found[0]["text"]) <= cme.EVIDENCE_WINDOW + 2 and found[0]["text"].endswith(" …")
    found, _ = cme.match_passages(loaded(long), words, full=True)
    assert len(found[0]["text"]) == cme.EVIDENCE_PASSAGE


def test_the_window_is_where_the_keywords_stand_together_and_a_recommendation_is_worded():
    filler = "The committee reviewed the trials and their limits at length. " * 14
    text = (
        "Albumin has been studied in many settings. "
        + filler
        + "Albumin is given in spontaneous bacterial peritonitis in some centres. "
        + filler
        + "In spontaneous bacterial peritonitis, albumin (1.5 g/kg at diagnosis) is recommended. "
        + filler
    )
    index = (dict(PERSONAL[0]), [[0, "p. 21", text]])
    found, _ = cme.match_passages(
        loaded(index), ["albumin", "spontaneous bacterial peritonitis", "1.5 g/kg"]
    )
    cut = found[0]["text"]
    assert "1.5 g/kg at diagnosis) is recommended" in cut and cut.startswith("… ")
    assert len(cut) <= cme.EVIDENCE_WINDOW + 4
    assert cme.window("short text", [], 700) == "short text"


# ---------------------------------------------------------------- the database (issue #247)

LEGEND = (
    "HFmrEF, heart failure with mildly reduced ejection fraction; HFpEF, heart failure with "
    "preserved ejection fraction; LVEF, left ventricular ejection fraction."
)
HF = (
    {
        "kind": "evidence_index",
        "built": "2026-12-08",
        "source": "personal",
        "documents": [
            {"tag": "ESC HF 2026", "title": "Heart failure", "year": 2026, "passages": 6},
            {
                "tag": "ESC AF 2024",
                "also": ["ESC atrial fibrillation 2024"],
                "title": "AF",
                "year": 2024,
                "passages": 1,
            },
        ],
    },
    [[0, "p. %d" % n, "Recommendations, page %d. %s" % (n, LEGEND)] for n in range(11, 16)]
    + [
        [
            0,
            "p. 32 · 6.1.2.2. MRA",
            "Finerenone was studied in patients with LVEF above 40% (HFmrEF and HFpEF) and "
            "lowered heart failure hospitalisation; oedema was uncommon.",
        ],
        [1, "p. 27", "For HFpEF with mildly reduced tolerance, SGLT2 inhibitors are used. " + AF],
    ],
)


@pytest.fixture(params=["lines", "database"])
def hf(request, tmp_path):
    """The same index as JSON lines and as the database evidence_index.py writes."""
    header, rows = HF
    if request.param == "lines":
        return [cme.LinesIndex("personal", header, rows)]
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    ei.write_db(str(tmp_path / "library.db"), header, rows)
    db, read = cme.open_db(str(tmp_path))
    assert read["documents"] == header["documents"] and read["passages"] == len(rows)
    return [cme.DbIndex("personal", read, db)]


def test_the_rarer_keyword_counts_for_more_than_a_word_of_every_abbreviation_list(hf):
    found, need = cme.match_passages(hf, ["finerenone", "HFpEF", "mildly reduced"])
    assert need == 2 and found[0]["locator"] == "p. 32 · 6.1.2.2. MRA"
    assert found[0]["matched"] == ["finerenone", "HFpEF"]


def test_when_the_tagged_document_answers_only_it_does(hf):
    words = ["HFpEF", "mildly reduced"]
    untagged = [p["tag"] for p in cme.match_passages(hf, words)[0]]
    assert untagged == ["ESC HF 2026"] * 2 + ["ESC AF 2024"]  # a document gives at most two
    tagged, _ = cme.match_passages(hf, words, tag="ESC HF 2026")
    assert [p["tag"] for p in tagged] == ["ESC HF 2026"] * 3  # alone, it fills `top` (#586)
    # a file kept under two tags answers to either
    also, _ = cme.match_passages(hf, words, tag="ESC atrial fibrillation 2024")
    assert [p["locator"] for p in also] == ["p. 27"]
    assert cme.tagged_document(hf, "ESC atrial fibrillation 2024")["title"] == "AF"
    # a tag whose document does not answer leaves the others
    assert len(cme.match_passages(hf, ["finerenone", "HFpEF"], tag="ESC AF 2024")[0]) == 1


def test_either_spelling_finds_the_other_and_a_keyword_is_the_start_of_a_word(hf):
    found, _ = cme.match_passages(hf, ["edema", "hospitalization"])
    assert [p["locator"] for p in found] == ["p. 32 · 6.1.2.2. MRA"]
    assert cme.match_passages(hf, ["finereno", "hospitalis"])[0][0]["locator"].startswith("p. 32")
    assert cme.match_passages(hf, ["LVE", "finerenone"])[0] == []  # a short keyword: whole word
    assert cme.fold_text("Anaemia, sulphonylurea, randomised") == "anemia, sulfonylurea, randomized"


def test_the_engine_reads_the_database_first_and_the_lines_when_it_cannot(work):
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, rows = HF
    write(work.p("library.jsonl.gz"), HF)
    ei.write_db(work.p("library.db"), header, rows)
    args = ("evidence-match", "--work", work.path, "--find", "1=finerenone; HFpEF")
    out = work.run_json(*args)
    assert out["indexes"][0]["form"] == "database" and out["indexes"][0]["passages"] == 7
    assert out["claims"][0]["found"][0]["locator"] == "p. 32 · 6.1.2.2. MRA"
    # compressed, as it is kept in a repository: unpacked beside itself once
    with open(work.p("library.db"), "rb") as f:
        packed = gzip.compress(f.read())
    os.remove(work.p("library.db"))
    with open(work.p("library.db.gz"), "wb") as f:
        f.write(packed)
    assert work.run_json(*args)["indexes"][0]["form"] == "database"
    assert os.path.isfile(work.p("library.db"))
    # a file that is not such a database: the JSON lines answer, the same
    os.remove(work.p("library.db.gz"))
    with open(work.p("library.db"), "wb") as f:
        f.write(b"not a database")
    again = work.run_json(*args)
    assert again["indexes"][0]["form"] == "lines"
    assert again["claims"] == out["claims"]


@pytest.mark.parametrize("damage", ["cut off", "corrupt"])
def test_a_database_that_fails_to_unpack_leaves_nothing_behind_and_fails_again(work, damage):
    """Issue #384: a library.db.gz cut off half-way, or with bytes changed inside its stream
    (zlib's own error, not an OSError), stops the call with its message, and leaves no
    half-written library.db that the next call would take for a database and quietly not read."""
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    header, rows = HF
    write(work.p("library.jsonl.gz"), HF)
    ei.write_db(work.p("library.db"), header, rows)
    with open(work.p("library.db"), "rb") as f:
        packed = gzip.compress(f.read())
    os.remove(work.p("library.db"))
    if damage == "cut off":
        packed = packed[: len(packed) // 2]
    else:  # the whole length, 64 bytes in the middle of the stream flipped
        middle = len(packed) // 2
        flipped = bytes(b ^ 0xFF for b in packed[middle : middle + 64])
        packed = packed[:middle] + flipped + packed[middle + 64 :]
    with open(work.p("library.db.gz"), "wb") as f:
        f.write(packed)
    args = ("evidence-match", "--work", work.path, "--find", "1=finerenone; HFpEF")
    for _ in range(2):
        r = work.run(*args, ok=False)
        assert r.returncode != 0 and "could not be unpacked" in r.stderr + r.stdout
        assert sorted(f for f in os.listdir(work.path) if f.startswith("library.db")) == [
            "library.db.gz"
        ]


# ---------------------------------------------------------------- the command


@pytest.fixture
def work(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.start()
    return rnd


def test_without_an_index_it_says_so_and_where_the_open_one_is(work):
    out = work.run_json("evidence-match", "--work", work.path, "--find", "1=sepsis; fluids")
    assert out["indexes"] == [] and out["claims"] == []
    assert out["open_index"] == cme.EVIDENCE_URL and "evidence_check.md" in out["note"]
    assert "read" not in out  # no library: the checker opens no file about rows (issue #483)


def test_it_finds_each_claims_passages_in_the_indexes_of_the_work_folder(work):
    write(work.p("library.jsonl.gz"), PERSONAL)
    write(work.p("evidence_open.jsonl.gz"), OPEN, plain=True)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=atrial fibrillation; anticoagulation; CHA2DS2-VA", "--tag", "1=ESC AF 2024",
        "--find", "2=sepsis; crystalloid; 30 mL/kg",
        "--find", "3=gout; allopurinol",
        "--top", "1",
    )  # fmt: skip
    assert out["indexes"] == [
        {
            "source": "personal",
            "built": "2026-12-08",
            "documents": 2,
            "passages": 5,
            "form": "lines",
        },
        {"source": "open", "built": "2026-12-07", "documents": 1, "passages": 2, "form": "lines"},
    ]
    one, two, three = out["claims"]
    assert one["key"] == "1" and one["found"][0]["locator"] == "p. 23 · 4.2 Anticoagulation"
    assert one["found"][0]["tag"] == "ESC AF 2024" and len(one["found"]) == 1
    assert two["found"][0]["source"] == "open" and two["found"][0]["title"] == "Sepsis"
    assert three == {"key": "3", "need": 2, "found": []}


def test_it_refuses_what_is_not_an_index_and_options_out_of_form(work):
    write(work.p("library.jsonl.gz"), PERSONAL)
    for args, said in (
        (["--find", "anticoagulation"], "KEY="),
        (["--find", "1= ; "], "has no keyword"),
        (["--find", "1=a; b", "--tag", "2=ESC"], "--tag names 2"),
        ([], "--find KEY="),
    ):
        r = work.run("evidence-match", "--work", work.path, *args, ok=False)
        assert said in json.loads(r.stdout)["error"], args
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(b'{"kind": "episode_index", "shows": []}\n')
    r = work.run("evidence-match", "--work", work.path, "--find", "1=a; b", ok=False)
    assert "is not an evidence index" in json.loads(r.stdout)["error"]


def test_a_lines_index_damaged_inside_its_stream_is_refused_with_a_message(work):
    """Issue #384: bytes changed inside library.jsonl.gz's compressed stream raise zlib's own
    error, not an OSError: the call still says the file is not readable, never a traceback."""
    write(work.p("library.jsonl.gz"), PERSONAL)
    with open(work.p("library.jsonl.gz"), "rb") as f:
        packed = f.read()
    middle = len(packed) // 2
    flipped = bytes(b ^ 0xFF for b in packed[middle : middle + 32])
    with open(work.p("library.jsonl.gz"), "wb") as f:
        f.write(packed[:middle] + flipped + packed[middle + 32 :])
    r = work.run("evidence-match", "--work", work.path, "--find", "1=a; b", ok=False)
    assert "is not a readable evidence index" in json.loads(r.stdout)["error"]


def test_the_learners_library_never_leaves_the_work_folder(work):
    # what a round publishes is the `publish` folder: the index is beside it, not in it
    write(work.p("library.jsonl.gz"), PERSONAL)
    work.run_json("evidence-match", "--work", work.path, "--find", "1=sepsis; fluids")
    kept = [n for _, _, names in os.walk(work.p("publish")) for n in names]
    assert not [n for n in kept if "library" in n or "evidence" in n]


# ---------------------------------------------------------------- the builder: text into passages


def test_paragraphs_headings_and_words_broken_across_lines():
    text = (
        "4.2 Anticoagulation\n\nOral anti-\ncoagulation is recommended\nin atrial fibrillation.\n\n"
        "Table 3. Doses\n\nApixaban 5 mg twice daily.\n\nThis line is running text that ends here.\n"
    )
    assert ei.paragraphs(text, numbered_only=True) == [
        ("4.2 Anticoagulation", "Oral anticoagulation is recommended in atrial fibrillation."),
        ("Table 3. Doses", "Apixaban 5 mg twice daily."),
        ("Table 3. Doses", "This line is running text that ends here."),
    ]
    assert ei.is_heading("Rate control") and not ei.is_heading("Rate control", numbered_only=True)
    assert not ei.is_heading("It was given for five days.") and not ei.is_heading("x" * 100)


def test_passages_keep_page_and_heading_and_cut_a_long_paragraph_at_sentence_ends():
    blocks = [
        (1, "A", "One."),
        (1, "A", "Two."),
        (2, "A", "Three."),
        (2, "B", "Four. " * 400),
        (None, None, "Five."),
    ]
    got = ei.passages(blocks, size=200)
    assert got[0] == ("p. 1 · A", "One. Two.") and got[1] == ("p. 2 · A", "Three.")
    long = [g for g in got if g[0] == "p. 2 · B"]
    assert len(long) > 5 and all(len(t) <= 200 and t.endswith("Four.") for _, t in long)
    assert got[-1] == ("", "Five.")
    assert all(len(t) <= 60 for _, t in ei.passages([(None, None, "word " * 100)], size=60))


def test_html_markdown_and_jats_are_read_by_their_headings(tmp_path):
    (tmp_path / "a.html").write_text(
        "<html><style>p{}</style><nav>Menu</nav><h1>Sepsis</h1><h2>Fluids</h2><p>Give 30 mL/kg "
        "of crystalloid.</p><script>x()</script><ul><li>Lactate</li></ul></html>"
    )
    assert ei.document_blocks(str(tmp_path / "a.html")) == [
        (None, "Fluids", "Give 30 mL/kg of crystalloid."),
        (None, "Fluids", "Lactate"),
    ]
    (tmp_path / "b.md").write_text("# Protocol\n\n## Tuberculosis\n\nRifampicin induces CYP3A4.\n")
    assert ei.document_blocks(str(tmp_path / "b.md")) == [
        (None, "Tuberculosis", "Rifampicin induces CYP3A4.")
    ]
    jats = (
        b"<article><front><article-meta><abstract><p>Short summary.</p></abstract></article-meta>"
        b"</front><body><sec><title>Treatment</title><sec><title>Duration</title><p>Give 14 "
        b"<italic>days</italic>.</p><table-wrap><label>Table 2</label><table><tr><td>Uncomplicated"
        b"</td><td>14 days</td></tr></table></table-wrap></sec></sec></body></article>"
    )
    assert ei.jats_blocks(jats) == [
        (None, "Abstract", "Short summary."),
        (None, "Treatment › Duration", "Give 14 days."),
        (None, "Duration › Table 2", "Uncomplicated | 14 days"),
    ]
    with pytest.raises(ValueError):
        ei.jats_blocks(b'<!DOCTYPE a [<!ENTITY x "y">]><article/>')


def test_running_heads_and_page_numbers_are_taken_out():
    pages = [
        "Society Guidelines 2024\n%d ESC Guidelines\nText %d.\nTable %d\nPage %d"
        % (3310 + n, n, n, n)
        for n in range(1, 7)
    ]
    # a line that differs only by a number inside a sentence, or a table's label, stays
    assert ei.strip_running_lines(pages) == ["Text %d.\nTable %d" % (n, n) for n in range(1, 7)]
    assert ei.strip_running_lines(pages[:2]) == pages[:2]  # too few pages to tell


# ---------------------------------------------------------------- the builder: a library


def fake_pdftotext(pages):
    def run(cmd, **kw):
        assert cmd[0] == "pdftotext" and cmd[-1] == "-"
        text = "\f".join(pages).encode()
        return subprocess.CompletedProcess(cmd, 0 if pages else 1, text, b"no such file")

    return run


def library(tmp_path):
    (tmp_path / "cardio").mkdir()
    (tmp_path / "cardio" / "esc-af-2024.pdf").write_bytes(b"%PDF")
    (tmp_path / "notes_2023.txt").write_text("Local notes\n\nVancomycin trough 15 to 20 mg/L.\n")
    (tmp_path / "scan.pdf").write_bytes(b"%PDF scanned")
    (tmp_path / ".hidden.txt").write_text("not read")
    (tmp_path / "_index").mkdir()
    (tmp_path / "_index" / "summary 2026.txt").write_text("The index's own folder is not read.")
    (tmp_path / "checklist-2026.md").write_text("A list of what to download, not a document.")
    (tmp_path / "library.json").write_text(
        json.dumps(
            {
                "ignore": ["checklist-*.md"],
                "documents": [
                    {
                        "file": "cardio/esc-af-2024.pdf",
                        "tag": "ESC AF 2024",
                        "title": "AF",
                        "url": "https://x.example",
                    }
                ],
            }
        )
    )
    return str(tmp_path)


def test_a_library_is_indexed_by_document_with_what_its_list_says_of_each(tmp_path):
    folder = library(tmp_path)
    pages = ["4.2 Anticoagulation\n\n" + AF, "5. Cardioversion\n\nShock when unstable."]

    def run(cmd, **kw):
        return fake_pdftotext(pages if "esc-af" in cmd[-2] else [" "])(cmd, **kw)

    header, rows = ei.build_library(folder, "2026-12-08", run)
    af, notes, scan = header["documents"]
    assert header["source"] == "personal" and header["kind"] == "evidence_index"
    assert (af["tag"], af["title"], af["year"], af["url"], af["passages"]) == (
        "ESC AF 2024",
        "AF",
        2024,
        "https://x.example",
        2,
    )
    # a file named after its tag ("notes_2023.txt") needs no entry in the list
    assert (notes["tag"], notes["title"], notes["year"], notes["passages"]) == (
        "notes 2023",
        "notes 2023",
        2023,
        1,
    )
    assert scan["tag"] is None
    assert scan["passages"] == 0 and scan["error"].startswith("no text found")
    assert rows[0] == [0, "p. 1 · 4.2 Anticoagulation", AF]
    assert rows[1] == [0, "p. 2 · 5. Cardioversion", "Shock when unstable."]
    assert rows[2] == [1, "Local notes", "Vancomycin trough 15 to 20 mg/L."]
    data = ei.pack(header, rows)
    assert data == ei.pack(header, rows) and ei.read_index(data) == (header, rows)


def test_the_library_command_writes_a_file_the_engine_reads(tmp_path, capsys):
    folder = library(tmp_path / "lib" if (tmp_path / "lib").mkdir() is None else tmp_path)
    out = tmp_path / "library.jsonl.gz"
    assert ei.main(["library", folder, "--out", str(out), "--today", "2026-12-08"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert said["source"] == "personal" and said["documents"] == 3 and said["indexed"] >= 1
    assert {d["document"] for d in said["not_indexed"]} >= {"scan.pdf"}  # not a real PDF
    header, rows = cme.read_evidence(str(out))
    found, _ = cme.match_passages(loaded((header, rows)), ["vancomycin", "trough"])
    assert found[0]["title"] == "notes 2023" and found[0]["source"] == "personal"
    assert ei.main(["library", str(tmp_path / "nowhere"), "--out", str(out)]) == 1


def test_a_file_kept_twice_is_indexed_once_and_a_file_that_is_not_the_document_is_flagged(
    tmp_path, capsys
):
    body = "\n\n".join("Section %d text on fluids and sodium in adults." % n for n in range(3))
    (tmp_path / "ESC PH 2022.txt").write_text(body)
    (tmp_path / "ESC pulmonary hypertension 2022.txt").write_text(body)  # the same file
    (tmp_path / "EAN CIDP 2021.txt").write_text(
        "ERRATUM\n\nIn the guideline, table 2 was wrong. It is corrected here."
    )
    (tmp_path / "KDIGO AKI 2012.pdf").write_bytes(b"%PDF summary")
    run = fake_pdftotext(
        [
            "KDIGO guideline for acute kidney injury, part %d: staging by creatinine." % n
            for n in range(6)
        ]
    )
    header, rows = ei.build_library(str(tmp_path), "2026-12-08", run)
    by = {d["file"]: d for d in header["documents"]}
    assert sorted(by) == ["EAN CIDP 2021.txt", "ESC PH 2022.txt", "KDIGO AKI 2012.pdf"]
    ph = by["ESC PH 2022.txt"]
    assert ph["also"] == ["ESC pulmonary hypertension 2022"] and len(ph["sha"]) == 16
    assert ph["same_file"] == ["ESC pulmonary hypertension 2022.txt"] and "flag" not in ph
    assert "erratum" in by["EAN CIDP 2021.txt"]["flag"]
    assert by["KDIGO AKI 2012.pdf"]["pages"] == 6
    assert by["KDIGO AKI 2012.pdf"]["flag"].startswith("6 pages under a guideline tag")
    out = tmp_path / "out" / "library.jsonl.gz"
    out.parent.mkdir()
    (tmp_path / "KDIGO AKI 2012.pdf").unlink()
    assert ei.main(["library", str(tmp_path), "--out", str(out), "--today", "2026-12-08"]) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert [c["document"] for c in said["check"]] == ["EAN CIDP 2021.txt"]
    if ei.has_fts5():
        assert said["db"] == "library.db" and said["db_bytes"] > 0  # the name alone (#686)
        db, read = cme.open_db(str(tmp_path / "out"))
        found, _ = cme.match_passages(
            [cme.DbIndex("personal", read, db)], ["fluids", "sodium"], tag="ESC PH 2022"
        )
        assert found and found[0]["tag"] == "ESC PH 2022"
    assert ei.main(["library", str(tmp_path), "--out", str(out), "--no-db"]) == 0
    assert "db" not in json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    # a scheduled rebuild: nothing is built while the folder is as it was
    again = ["library", str(tmp_path), "--out", str(out), "--no-db", "--if-changed"]
    assert ei.main(again) == 0
    assert json.loads(capsys.readouterr().out.strip())["unchanged"] is True
    (tmp_path / "ESC AF 2024.txt").write_text("Anticoagulation\n\n" + AF)
    assert ei.main(again) == 0
    said = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "unchanged" not in said and said["documents"] == 3
    assert ei.main(again) == 0 and json.loads(capsys.readouterr().out.strip())["unchanged"]


def test_a_reference_list_is_not_indexed_and_a_numbered_sentence_is_not_a_heading():
    refs = (
        "255. Pitt B, et al. Spironolactone for heart failure. N Engl J Med 2014;370:1383. "
        "256. Zannad F, et al. Eplerenone in systolic heart failure. N Engl J Med 2011;364:11. "
        "257. Solomon SD, et al. Finerenone in heart failure. N Engl J Med 2024;391:1475. "
        "258. Bakris G, et al. Finerenone in kidney disease. N Engl J Med 2020;383:2219."
    )
    blocks = [
        (31, "6.1 Therapy", "An MRA is recommended in HFrEF to reduce death (Pitt et al.)."),
        (88, "19. References", "Short entry."),
        (89, None, refs),
    ]
    assert [where for where, _ in ei.passages(blocks)] == ["p. 31 · 6.1 Therapy"]
    text = (
        "4.2 Vasopressors\n\nNorepinephrine is the first choice.\n\n"
        "53. For adults with septic shock\nwe recommend norepinephrine first.\n"
    )
    assert ei.paragraphs(text, numbered_only=True) == [
        ("4.2 Vasopressors", "Norepinephrine is the first choice."),
        ("4.2 Vasopressors", "53. For adults with septic shock we recommend norepinephrine first."),
    ]


@pytest.mark.skipif(
    not shutil.which("pdftotext"), reason="pdftotext (poppler-utils) is not installed"
)
def test_a_real_pdf_is_read_page_by_page(tmp_path):
    reportlab = pytest.importorskip("reportlab.pdfgen.canvas")
    c = reportlab.Canvas(str(tmp_path / "g-2024.pdf"))
    for n, line in enumerate(
        ["4.2 Anticoagulation", "Apixaban is preferred in atrial fibrillation."]
    ):
        c.drawString(72, 760 - 40 * n, line)
    c.showPage()
    c.drawString(72, 760, "Digoxin is an option for rate control.")
    c.save()
    header, rows = ei.build_library(str(tmp_path), "2026-12-08")
    assert [r[1] for r in rows] == ["p. 1 · 4.2 Anticoagulation", "p. 2 · 4.2 Anticoagulation"]
    assert rows[0][2] == "Apixaban is preferred in atrial fibrillation."


# ---------------------------------------------------------------- the builder: the open-text index


JATS = b"<article><body><sec><title>Fluids</title><p>Give 30 mL/kg of crystalloid.</p></sec></body></article>"


def europe_pmc(records, calls):
    def get(url):
        calls.append(url)
        if "/search?" in url:
            key = next(k for k in records if k in url.replace("%3A", ":").replace("%22", '"'))
            return json.dumps({"resultList": {"result": records[key]}}).encode()
        if url.endswith("/fullTextXML"):
            return JATS
        raise OSError("refused")

    return get


def test_text_is_kept_only_under_a_licence_that_permits_redistribution():
    records = {
        "10.1/open": [
            {
                "title": "Surviving sepsis guideline",
                "pubYear": "2026",
                "doi": "10.1/open",
                "pmcid": "PMC1",
                "license": "CC BY",
            }
        ],
        "10.1/nc": [
            {
                "title": "Another guideline",
                "pubYear": "2024",
                "doi": "10.1/nc",
                "pmcid": "PMC2",
                "license": "cc by-nc-nd",
            }
        ],
        "10.1/none": [{"title": "Closed guideline", "pubYear": "2023", "doi": "10.1/none"}],
        "10.1/wrong": [
            {"title": "A paper on moths", "doi": "10.1/wrong", "pmcid": "PMC4", "license": "cc by"}
        ],
        "10.1/gone": [],
    }
    sources = [
        {"tag": "SSC 2026", "doi": "10.1/open", "expect": ["sepsis"]},
        {"tag": "X 2024", "doi": "10.1/nc"},
        {"tag": "Y 2023", "doi": "10.1/none"},
        {"tag": "Z 2025", "doi": "10.1/wrong", "expect": ["Sepsis"]},
        {"tag": "W 2022", "doi": "10.1/gone"},
        {"tag": "V 2021"},
    ]
    calls = []
    header, rows = ei.build_open(sources, europe_pmc(records, calls), "2026-12-08")
    docs = header["documents"]
    assert header["source"] == "open" and rows == [[0, "Fluids", "Give 30 mL/kg of crystalloid."]]
    assert (docs[0]["licence"], docs[0]["year"], docs[0]["url"], docs[0]["passages"]) == (
        "cc by",
        2026,
        "https://doi.org/10.1/open",
        1,
    )
    assert docs[1]["error"] == "licence cc by-nc-nd: listed without its text" and docs[1]["url"]
    assert docs[2]["error"] == "licence unknown: listed without its text"
    assert docs[3]["error"].startswith("another paper by its title (Sepsis)")
    assert docs[4]["error"] == "not found at Europe PMC" and "`expect` words" in docs[5]["error"]
    # a DOI pinned by hand that Europe PMC lacks still gives the checker its address
    assert docs[4]["url"] == "https://doi.org/10.1/gone" and docs[5]["url"] is None
    assert ei.report(header).splitlines()[5].endswith("10.1/gone\t\tnot found at Europe PMC")
    assert sum(1 for c in calls if c.endswith("/fullTextXML")) == 1  # only the open one is fetched
    assert ei.OPEN_LICENCES == ("cc0", "cc by", "cc by-sa")


def test_the_sources_list_ships_no_identifier_that_was_not_resolved():
    with open(os.path.join(ROOT, "evidence_sources.json"), encoding="utf-8") as f:
        listed = json.load(f)
    assert listed["kind"] == "evidence_sources" and isinstance(listed["sources"], list)
    assert len(listed["sources"]) > 250
    tags = [s["tag"] for s in listed["sources"]]
    assert len(tags) == len(set(tags))
    for s in listed["sources"]:
        assert s.get("expect"), "each source names words its title must hold"
        assert s.get("doi") or s.get("pmcid") or isinstance(s.get("year"), int)
        assert set(s) <= {"tag", "year", "expect", "doi", "pmcid"}


def test_a_source_without_an_identifier_is_found_by_its_title_words_and_year():
    results = [
        {
            "id": "1",
            "title": "Corrigendum to: 2024 ESC Guidelines for the management of atrial fibrillation",
            "pubYear": "2024",
            "citedByCount": 3,
        },
        {
            "id": "2",
            "title": "Atrial fibrillation: what the 2024 ESC guidelines mean for practice",
            "pubYear": "2025",
            "citedByCount": 900,
        },
        {
            "id": "3",
            "title": "2024 ESC Guidelines for the management of atrial fibrillation developed with EACTS",
            "pubYear": "2024",
            "citedByCount": 500,
            "doi": "10.1/af",
            "pmcid": "PMC9",
            "license": "cc by",
        },
        {
            "id": "4",
            "title": "A comment on atrial fibrillation",
            "pubYear": "2024",
            "citedByCount": 5,
        },
        {
            "id": "5",
            "title": "[2024 ESC Guidelines for the management of atrial fibrillation]",
            "pubYear": "2024",
        },
    ]
    asked = []

    def get(url):
        asked.append(url)
        if "resultType=core" in url:  # the full record, asked by the identifier the search gave
            return json.dumps({"resultList": {"result": [results[2]]}}).encode()
        if "/search?" in url:
            light = [{k: v for k, v in r.items() if k != "license"} for r in results]
            return json.dumps({"resultList": {"result": light}}).encode()
        return JATS

    source = {"tag": "ESC AF 2024", "year": 2024, "expect": ["ESC", "Atrial Fibrillation"]}
    record, n = ei.find_record(source, get)
    assert record["id"] == "3" and n == 2  # the year nearest, not the most cited
    assert "PUB_YEAR%3A%5B2023%20TO%202025%5D" in asked[0] and "TITLE%3A%22ESC%22" in asked[0]
    header, rows = ei.build_open([source], get, "2026-12-08")
    doc = header["documents"][0]
    assert (doc["resolved"], doc["candidates"], doc["doi"], doc["passages"]) == (
        "search",
        2,
        "10.1/af",
        1,
    )
    assert ei.find_record(dict(source, expect=["ESC", "syncope"]), get) == (None, 0)
    assert (
        ei.fold("Haemorrhage in Non-Cardiac Surgery: Randomised")
        == "hemorrhage in non cardiac surgery: randomized"
    )
    nc = dict(results[2], license="CC BY-NC")
    results[2] = nc
    assert ei.build_open([source], get, "2026-12-08")[0]["documents"][0]["passages"] == 0
    allowed = ei.OPEN_LICENCES + ei.NC_LICENCES
    assert (
        ei.build_open([source], get, "2026-12-08", licences=allowed)[0]["documents"][0]["passages"]
        == 1
    )
    assert "ESC AF 2024\t2024\tcc by-nc\t1\t10.1/af\t2024 ESC Guidelines" in ei.report(
        ei.build_open([source], get, "2026-12-08", licences=allowed)[0]
    )


# ---------------------------------------------------------------- the references


def test_the_checker_asks_the_indexes_before_the_web_and_the_library_stays_the_learners():
    def flat(name):
        with open(os.path.join(SKILL, "references", name), encoding="utf-8") as f:
            return " ".join(f.read().split())

    check = flat("evidence_check.md")
    assert check.index("## 0. Before the web: the evidence indexes") < check.index(
        "## 1. What to check"
    )
    assert (
        "evidence-match --work <work> --find" in check
        and "0. The evidence indexes first (§0)" in check
    )
    assert "an older edition than the one cited" in check
    lib = flat("evidence_library.md")
    assert "never published" in lib.lower() and "paraphrase and cite" in lib
    with open(
        os.path.join(ROOT, "docs", "library-template", ".github", "workflows", "index.yml"),
        encoding="utf-8",
    ) as f:
        job = f.read()
    # the private repository's job pushes to its own repository only
    assert "github.com/${{ github.repository }}" in job and job.count("git push") == 1


def test_a_busy_server_is_tried_again_and_a_refusal_is_not():
    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return b"ok"

    def opener(codes, calls):
        def open_(req, timeout):
            calls.append(req.full_url)
            code = codes.pop(0)
            if code == "drop":
                raise urllib.error.URLError("reset")
            if code != 200:
                raise urllib.error.HTTPError(req.full_url, code, "x", None, None)
            return Reply()

        return open_

    waits, calls = [], []
    got = ei.fetch(
        "https://x.example/a", sleep=waits.append, opener=opener([503, "drop", 200], calls)
    )
    assert got == b"ok" and waits == [5.0, 10.0] and len(calls) == 3
    with pytest.raises(urllib.error.HTTPError):
        ei.fetch("https://x.example/a", sleep=waits.append, opener=opener([404, 200], []))
    with pytest.raises(urllib.error.HTTPError):
        ei.fetch("https://x.example/a", sleep=lambda s: None, opener=opener([503, 503, 503], []))
    with pytest.raises(ValueError):
        ei.fetch("http://x.example/a")


def test_the_pull_request_check_takes_a_few_open_guidelines_found_there_and_then():
    listed = {"resultList": {"result": [
        {"pmcid": "PMC1", "license": "cc by"},
        {"pmcid": "PMC2", "license": "cc by-nc"},
        {"license": "cc by"},
        {"pmcid": "PMC3", "license": "CC BY"},
    ]}}  # fmt: skip
    assert ei.smoke_sources(lambda url: json.dumps(listed).encode()) == [
        {"tag": None, "pmcid": "PMC1"},
        {"tag": None, "pmcid": "PMC3"},
    ]
    with pytest.raises(ValueError):
        ei.smoke_sources(lambda url: b'{"resultList": {"result": []}}')


def test_a_build_that_runs_out_of_time_lists_the_rest_as_not_asked():
    calls, said = [], []
    sources = [{"tag": "A 2024", "doi": "10.1/gone"}, {"tag": "B 2024", "doi": "10.1/gone"}]
    header, rows = ei.build_open(
        sources, europe_pmc({"10.1/gone": []}, calls), "2026-12-08", until=0, log=said.append
    )
    assert [d["error"] for d in header["documents"]] == ["not asked: the build's time ran out"] * 2
    assert calls == [] and said == []
    ei.build_open(sources[:1], europe_pmc({"10.1/gone": []}, calls), "2026-12-08", log=said.append)
    assert said == ["A 2024: not found at Europe PMC"]


OPEN_AF = {"title": "AF guideline", "pubYear": "2024", "doi": "10.1/af", "pmcid": "PMC1"}
AF_SOURCE = {"tag": "ESC AF 2024", "doi": "10.1/af", "expect": ["AF"]}


def test_a_source_that_gives_no_answer_is_asked_once_more_at_the_end():
    records, calls = {"10.1/af": [dict(OPEN_AF, license="cc by")], "10.1/gone": []}, []
    answer, order = europe_pmc(records, calls), []

    def get(url):
        if "af" in url and "/search?" in url:
            order.append("af")
            if len(order) == 1:
                raise urllib.error.HTTPError(url, 503, "Busy", {}, io.BytesIO())
        elif "gone" in url:
            order.append("gone")
        return answer(url)

    sources = [AF_SOURCE, {"tag": "W 2022", "doi": "10.1/gone"}]
    header, rows = ei.build_open(sources, get, "2026-12-08")
    assert order == ["af", "gone", "af"]  # a refusal is an answer: asked once
    doc = header["documents"][0]
    assert doc["passages"] == 1 and "error" not in doc and "unanswered" not in doc
    assert rows == [[0, "Fluids", "Give 30 mL/kg of crystalloid."]]


@pytest.mark.parametrize(
    "fault, unanswered",
    [
        (TimeoutError("The read operation timed out"), True),
        (
            urllib.error.HTTPError("u", 503, "Service Temporarily Unavailable", {}, io.BytesIO()),
            True,
        ),
        (urllib.error.HTTPError("u", 429, "Too many", {}, io.BytesIO()), True),
        (urllib.error.URLError("connection reset"), True),
        (b"<html>busy</html>", True),
        (urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO()), False),
    ],
)
def test_no_answer_is_told_from_a_refusal_and_keeps_what_the_build_before_had(fault, unanswered):
    good = europe_pmc({"10.1/af": [dict(OPEN_AF, license="cc by")]}, [])
    before = ei.build_open([AF_SOURCE], good, "2026-12-01")

    def get(url):
        if isinstance(fault, bytes):
            return fault
        raise fault

    header, rows = ei.build_open([AF_SOURCE], get, "2026-12-08")
    said = ei.summary(header, rows, "out", b"")
    assert (said["unanswered"], said["kept"], rows) == (int(unanswered), 0, [])
    header, rows = ei.build_open([AF_SOURCE], get, "2026-12-08", previous=before)
    said, doc = ei.summary(header, rows, "out", b""), header["documents"][0]
    assert (said["unanswered"], said["kept"]) == (int(unanswered), int(unanswered))
    assert len(rows) == int(unanswered) == doc["passages"]
    if unanswered:
        assert doc["kept_from"] == "2026-12-01" and doc["url"] == "https://doi.org/10.1/af"
        assert "error" not in doc
        again = ei.build_open([AF_SOURCE], get, "2026-12-15", previous=(header, rows))
        assert again[0]["documents"][0]["kept_from"] == "2026-12-01" and again[1] == rows


def test_only_the_same_source_under_an_allowed_licence_is_kept():
    records = {
        "10.1/af": [dict(OPEN_AF, license="cc by")],
        "10.1/nc": [dict(OPEN_AF, doi="10.1/nc", license="cc by-nc")],
    }
    nc = {"tag": "NC 2024", "doi": "10.1/nc"}
    allowed = ei.OPEN_LICENCES + ei.NC_LICENCES
    before = ei.build_open([nc, AF_SOURCE], europe_pmc(records, []), "2026-12-01", licences=allowed)

    def silent(url):
        raise TimeoutError("timed out")

    def kept(source):
        header, rows = ei.build_open([source], silent, "2026-12-08", previous=before)
        return header["documents"][0].get("kept_from"), rows

    assert kept(AF_SOURCE)[1] == [[0, "Fluids", "Give 30 mL/kg of crystalloid."]]  # its new place
    assert kept(dict(AF_SOURCE, doi="10.1/other")) == (None, [])  # the source was corrected
    assert kept(dict(AF_SOURCE, expect=["Stroke"])) == (None, [])
    assert kept(dict(AF_SOURCE, tag="ESC AF 2028")) == (None, [])
    assert kept(nc) == (None, [])  # its text was not under a licence of this build


def test_the_open_command_takes_the_build_before_and_stops_at_a_damaged_one(
    tmp_path, monkeypatch, capsys
):
    (tmp_path / "s.json").write_text(json.dumps({"sources": [AF_SOURCE]}))
    good = europe_pmc({"10.1/af": [dict(OPEN_AF, license="cc by")]}, [])
    (tmp_path / "old.gz").write_bytes(ei.pack(*ei.build_open([AF_SOURCE], good, "2026-12-01")))
    (tmp_path / "bad.gz").write_bytes(b"no index")

    def silent(url, **_):
        raise TimeoutError("timed out")

    monkeypatch.setattr(ei, "fetch", silent)
    args = ["open", "--sources", str(tmp_path / "s.json"), "--pause", "0", "--out"]
    assert ei.main(args + [str(tmp_path / "o.gz"), "--previous", str(tmp_path / "old.gz")]) == 0
    said = json.loads(capsys.readouterr().out)
    assert (said["unanswered"], said["kept"], said["indexed"]) == (1, 1, 1)
    # what only the damaged build holds would be lost for good
    assert ei.main(args + [str(tmp_path / "p.gz"), "--previous", str(tmp_path / "bad.gz")]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False and not (tmp_path / "p.gz").exists()


def test_a_power_a_fraction_and_a_list_of_terms_keep_their_meaning_in_the_index():
    jats = (
        b'<article xmlns:m="http://www.w3.org/1998/Math/MathML"><body><sec><title>Under 10<sup>9'
        b"</sup>/L</title><p>50 x 10<sup>9</sup>/L, <m:math><m:msup><m:mn>10</m:mn><m:mn>12</m:mn>"
        b"</m:msup></m:math>/L; <m:math><m:mfrac><m:mrow><m:mi>a</m:mi><m:mo>+</m:mo><m:mi>b"
        b"</m:mi></m:mrow><m:mn>2</m:mn></m:mfrac></m:math> of it.</p><def-list><def-item><term>"
        b"CrCl under 30</term><def><p>15 mg</p></def></def-item></def-list></sec></body></article>"
    )
    assert ei.jats_blocks(jats) == [
        (None, "Under 10^9/L", "50 x 10^9/L, 10^12/L; (a+b)/2 of it."),
        (None, "Under 10^9/L", "CrCl under 30 15 mg"),
    ]
    assert ei.html_blocks("<h2>Dose</h2><p>50 x 10<sup>9</sup>/L</p>") == [
        (None, "Dose", "50 x 10^9/L")
    ]
    deep = b"<article><body><p>" + b"<b>" * 5000 + b"x" + b"</b>" * 5000 + b"</p></body></article>"
    assert ei.jats_blocks(deep) == [(None, None, "x")]


@pytest.mark.parametrize(
    "markup, shown",
    [
        ("Give 1<sup>1</sup>/<sub>2</sub> widgets", "Give 1 1/2 widgets"),
        ("Give 1 <sup>1</sup>\u2044<sub>2</sub> widgets", "Give 1 1/2 widgets"),
        ("Give <sup>3</sup>/<sub>4</sub> of a widget", "Give 3/4 of a widget"),
        ("CO<sub>2</sub> of 5 x 10<sup>9</sup>/L", "CO2 of 5 x 10^9/L"),
        ("10<sup>9</sup>/2 widgets", "10^9/2 widgets"),  # no lowered part: a power
    ],
)
def test_a_raised_and_a_lowered_figure_are_a_fraction_beside_its_whole_number(markup, shown):
    """Read as "1^1/2", or as "11/2", one and a half is another dose."""
    jats = "<article><body><p>%s</p></body></article>" % markup
    assert ei.jats_blocks(jats.encode()) == [(None, None, shown)]
    assert ei.html_blocks("<p>%s</p>" % markup) == [(None, None, shown)]


def test_a_formulas_fraction_is_set_apart_from_the_whole_number_before_it():
    half = "<mfrac><mn>1</mn><mn>2</mn></mfrac>"

    def shown(inner):
        return ei.jats_blocks(("<article><body><p>%s</p></body></article>" % inner).encode())[0][2]

    assert shown("Give <math><mn>1</mn>%s</math> widgets" % half) == "Give 1 1/2 widgets"
    assert shown("Give 1<x><math><mrow>%s</mrow></math></x> of it" % half) == "Give 1 1/2 of it"
    assert shown("Give <math>%s</math> of it" % half) == "Give 1/2 of it"
    assert shown("Give 1<x>0</x>") == "Give 10"
    assert shown("x<math>%s</math>" % half) == "x1/2"  # no whole number before it
    assert shown("Give 1<x>st %s</x>" % half) == "Give 1st 1/2"


MATH = [
    ("<math><mroot><mn>8</mn><mn>3</mn></mroot></math>", "8^(1/3)"),
    ("<math><msqrt><mn>16</mn></msqrt></math>", "√16"),
    ("<math><msqrt><mi>a</mi><mo>+</mo><mi>b</mi></msqrt></math>", "√(a+b)"),
    ("<math><msup><mn>10</mn><mrow><mn>9</mn></mrow></msup></math>", "10^9"),
    ('<math><mfenced open="["><mi>a</mi><mi>b</mi></mfenced></math>', "[a,b)"),
    ("<math><mn>1</mn><mfrac><mn>1</mn><mn>2</mn></mfrac></math>", "1 1/2"),
    ("<math><mi>a</mi><annotation>\\a</annotation></math>", "a"),
    ("30<sup>1</sup>50 mg", "30^1 50 mg"),
    ("H<sub>2</sub>5 gear", "H2 5 gear"),
    ("take <del>10 mg</del> 5 mg", "take [struck out: 10 mg] 5 mg"),
]
STYLED = 'style="Text-Decoration: line-through"'


@pytest.mark.parametrize(
    "markup, shown",
    MATH
    + [
        ('30<a href="#r1">1</a>', "30 1"),
        ("take <span %s>10 <span>mg</span></span> 5 mg" % STYLED, "take [struck out: 10 mg] 5 mg"),
        ('aged <img alt="≥"> 5 and <img alt="less than">9', "aged ≥ 5 and less than 9"),
        ('a <img alt="our building"> b<img>', "a b"),
        ("a <img %s>b" % STYLED, "a b"),
        ("a <svg><title>logo</title></svg>b<form>login</form>", "a b"),
    ],
)
def test_an_html_page_keeps_its_figures_apart_and_its_formulas_signs(markup, shown):
    assert ei.html_blocks("<p>%s</p><p>next</p>" % markup) == [
        (None, None, shown),
        (None, None, "next"),
    ]


@pytest.mark.parametrize(
    "markup, shown",
    MATH
    + [
        ("30<xref>1</xref>", "30 1"),
        (
            "<alternatives><tex-math>\\frac12</tex-math><math><mn>5</mn></math></alternatives>",
            "5",
        ),
        ("<alternatives><tex-math>x^2</tex-math><graphic/></alternatives>", "x^2"),
        ("<alternatives><inline-graphic/><tex-math>x^2</tex-math></alternatives>", "x^2"),
        ("aged <inline-graphic/>5 mg", "aged [image] 5 mg"),
        ("aged <inline-graphic><alt-text>≥</alt-text></inline-graphic>5", "aged ≥5"),
        ("take <x %s>10 mg</x> 5 mg" % STYLED, "take [struck out: 10 mg] 5 mg"),
        ("one<break/>two", "one two"),
    ],
)
def test_a_journals_xml_keeps_its_figures_apart_and_its_formulas_signs(markup, shown):
    jats = "<article><body><p>%s</p></body></article>" % markup
    assert ei.jats_blocks(jats.encode()) == [(None, None, shown)]


TABLE = (
    "<table><thead><tr><th>Gear</th><th>Low</th><th>High</th></tr></thead><tbody>"
    "<tr><td>Widget</td><td></td><td>5 mg</td></tr>"
    '<tr><td rowspan="2">Rod</td><td colspan="2">2 mg</td></tr>'
    "<tr><td>1 mg</td><td><p>3 mg</p><p>4 mg</p></td></tr>"
    '<tr><td colspan="3">Children</td></tr><tr><td></td><td></td><td></td></tr></tbody>'
    "<tfoot><tr><td>a</td><td>b | c</td></tr></tfoot></table>"
)
LAID = ["Gear | Low | High", "Widget | [empty] | 5 mg", "Rod | 2 mg | [as left]"]


def test_a_table_keeps_every_figure_under_its_own_heading():
    """An empty cell was dropped, so a dose read under the heading before its own."""
    rows = LAID + ["[as above] | 1 mg | 3 mg; 4 mg", "Children", "a | b ¦ c"]
    assert [b[2] for b in ei.html_blocks("<h2>Dose</h2>" + TABLE + "<p>after</p>")] == (
        rows + ["after"]
    )
    jats = "<article><body><table-wrap><label>T1</label>%s</table-wrap></body></article>" % TABLE
    rows[3] = "[as above] | 1 mg | 3 mg 4 mg"
    assert ei.jats_blocks(jats.encode()) == [(None, "T1", row) for row in rows]


def html_texts(page):
    return [(b[1], b[2]) for b in ei.html_blocks(page)]


def test_what_stands_in_no_cell_of_a_table_stays_and_so_does_its_place():
    page = (
        "<h2>D</h2><p>before</p><table><caption>Doses in mg/kg</caption><tr><td>Drug</td><td>Dose"
    )
    page += (
        "</td></tr>loose<tr><td>A</td><td>5</td></tr><tr><td></td><td></td></tr></table><p>after"
    )
    said = ["before", "Doses in mg/kg", "Drug | Dose", "loose", "A | 5", "after"]
    assert html_texts(page) == [("D", x) for x in said]


@pytest.mark.parametrize(
    "cell, text",
    [
        ("<h4>5 mg</h4>", "5 mg"),
        ("<h4>5 mg</h4><p>daily</p>", "5 mg; daily"),
        ("<form>5 mg <nav>x</nav></form>", "5 mg x"),
        ('<img alt="tick">', "[image: tick]"),
        ("<img>", "[image]"),
        ("<svg><text>x</text></svg>", "[image]"),
        ("<p %s>5 mg</p><p>4 mg</p>" % STYLED, "[struck out: 5 mg]; 4 mg"),
        ("<script>x</script>", "[empty]"),
    ],
)
def test_a_cell_is_said_to_be_empty_only_when_it_is(cell, text):
    page = "<h2>D</h2><table><tr><td>A</td><td>%s</td></tr></table><p>after</p>" % cell
    assert html_texts(page) == [("D", "A | " + text), ("D", "after")]


def test_a_row_struck_out_or_of_headings_and_a_page_laid_out_by_a_table():
    page = "<table><tr><th><h4>Gear</h4><th><h4>Dose</h4><tr %s><td>A<td>5<tr><td>B<td>6" % STYLED
    # a table that is never ended, its rows and cells left open
    assert [x for _, x in html_texts(page)] == ["Gear | Dose", "[struck out: A | 5]", "B | 6"]
    outer = "<h1>T</h1><table><tr><td><h2>One</h2><p>a</p>%s<h2>Two</h2>b</td></tr></table><p>c</p>"
    inner = "<table><tr><td>x</td><td><h4>y</h4></td></tr></table>"
    assert html_texts(outer % inner) == [
        ("One", "a"),
        ("One", "x | y"),
        ("Two", "b"),
        ("Two", "c"),
    ]


def test_a_heading_among_rows_or_in_a_layout_within_a_layout_is_of_what_follows():
    row = "<tr><td>A</td><td>5</td></tr>"
    page = "<h2>D</h2><table>%s<h3>Later</h3>%s</table>" % (row, row)
    assert html_texts(page) == [("D", "A | 5"), ("Later", "A | 5")]
    inner = "<table><tr><td><h3>In</h3><p>x</p></td></tr></table>"
    page = "<table><tr><td><h2>One</h2></td><td>%s</td></tr></table>" % inner
    assert html_texts(page) == [("In", "x")]


def test_a_journals_other_table_keeps_its_columns():
    def rows(table):
        jats = '<article xmlns:o="u"><body><table-wrap><o:table>%s</o:table></table-wrap></body>'
        return [b[2] for b in ei.jats_blocks((jats % table + "</article>").encode())]

    row = "<o:row>%s</o:row>"
    assert rows(
        row % '<o:entry morerows="1">A</o:entry><o:entry>5</o:entry><o:entry/>'
        + row % "<o:entry>6</o:entry><o:entry><graphic/></o:entry>"
    ) == ["A | 5 | [empty]", "[as above] | 6 | [image]"]
    # placed by a column's name, which is not read: no cell is said to stand under another
    placed = (
        '<o:entry namest="a" nameend="b" morerows="1">A</o:entry><o:entry/><o:entry>5</o:entry>'
    )
    rest = row % "<o:entry>B</o:entry><o:entry>6</o:entry>" + row % "<o:entry/><o:entry/>"
    assert rows(row % placed + rest) == ["A | [empty] | 5", "B | 6"]


def test_a_list_inside_a_table_is_read_with_its_row_only():
    items = "<list><list-item><p>x</p></list-item><list-item><p>y</p></list-item></list>"
    jats = "<article><body><boxed-text><table><tr><td>a</td><td>%s</td></tr></table>%s"
    jats += "</boxed-text></body></article>"
    assert [b[2] for b in ei.jats_blocks((jats % (items, items)).encode())] == ["a | x y", "x", "y"]


def test_a_table_that_only_lays_out_a_page_is_left_as_its_cells():
    one = "<table><tr><td>first</td></tr><tr><td>second</td></tr></table>"
    outer = "<table><tr><td>menu</td><td>%s</td></tr></table>" % one
    assert [b[2] for b in ei.html_blocks(outer)] == ["menu", "first", "second"]
    long = "x" * (ei.CELL_LONG + 1)
    page = "<table><tr><td>menu</td><td>%s</td></tr></table>" % long
    assert [b[2] for b in ei.html_blocks(page)] == ["menu", long]
    wide = '<tr><td rowspan="2" colspan="900">a</td><td>b</td></tr>' * 40
    assert len(ei.html_blocks("<table>%s</table>" % wide)) == 80  # not blown up
    # a cell reaches no further than its own part of the table
    parts = '<tr><td rowspan="0">a</td><td>b</td></tr></tbody><tbody><tr><td>c</td><td>d</td></tr>'
    page = "<table><tbody>%s</tbody></table>" % parts
    assert [b[2] for b in ei.html_blocks(page)] == ["a | b", "c | d"]


def test_a_title_is_read_without_its_markup():
    title = "Care of <i>Widgetia</i> in H<sub>2</sub> gear when P < 0.05 &amp; on<sup>†☆</sup>."
    record = dict(OPEN_AF, title=title, license="cc by")
    source = dict(AF_SOURCE, expect=["Widgetia in H2"])
    header, _ = ei.build_open([source], europe_pmc({"10.1/af": [record]}, []), "2026-12-08")
    doc = header["documents"][0]
    assert doc["title"] == "Care of Widgetia in H2 gear when P < 0.05 & on."
    assert doc["passages"] == 1
    # and a title an earlier build kept with its markup still holds the words it is known by
    header["documents"][0]["title"] = title

    def silent(url):
        raise TimeoutError("timed out")

    again, rows = ei.build_open([source], silent, "2026-12-15", previous=(header, [[0, "x", "y"]]))
    assert again["documents"][0]["kept_from"] == "2026-12-08" and len(rows) == 1


def test_the_report_gives_the_title_and_why_the_text_is_not_there():
    records = {"10.1/af": [dict(OPEN_AF, license="cc by-nc")]}
    header, _ = ei.build_open([AF_SOURCE], europe_pmc(records, []), "2026-12-08")
    head, line = ei.report(header).splitlines()
    assert head.split("\t")[5:] == ["title", "reason"]
    assert line.split("\t")[5:] == [
        "AF guideline",
        "licence cc by-nc: listed without its text",
    ]
    header["documents"][0].update(error=None, kept_from="2026-12-01")
    assert ei.report(header).endswith("\tAF guideline\tkept from the build of 2026-12-01\n")


def test_the_summary_lists_the_sources_without_an_answer_first():
    docs = [
        {"tag": "W%d 2031" % n, "passages": 0, "error": "licence unknown", "doi": "10.1/%d" % n}
        for n in range(ei.NOT_INDEXED_LISTED + 5)
    ]
    docs.append({"tag": "LAST 2031", "passages": 0, "error": "HTTP 503", "unanswered": True})
    said = ei.summary(ei.header_of("open", "2026-12-08", docs), [], "out", b"")
    assert said["not_indexed"][0] == {"document": "LAST 2031", "why": "HTTP 503"}
    assert len(said["not_indexed"]) == ei.NOT_INDEXED_LISTED
    assert said["not_indexed_count"] == ei.NOT_INDEXED_LISTED + 6


def open_build(n, silent=(), gone=(), previous=None, today="2026-12-08", licence="cc by"):
    """A build of `n` made-up sources, those in `silent` unanswered, those in `gone` not found."""
    sources = [{"tag": "W%d 2031" % i, "doi": "10.1/w%d." % i} for i in range(n)]

    def get(url):
        i = int(re.search(r"w(\d+)\.|PMC(\d+)", url).group(1) or url.split("PMC")[1].split("/")[0])
        if i in silent:
            raise TimeoutError("timed out")
        if url.endswith("/fullTextXML"):
            return JATS
        found = {"title": "Widgets", "pmcid": "PMC%d" % i, "license": licence}
        return json.dumps({"resultList": {"result": [] if i in gone else [found]}}).encode()

    return ei.build_open(sources, get, today, previous=previous)


def test_a_source_listed_without_its_text_is_kept_through_a_second_week_without_an_answer():
    """Its licence's "error" is what Europe PMC said of it, not that it said nothing."""
    first = open_build(1, licence="cc by-nc-nd", today="2026-12-01")
    second = open_build(1, silent=[0], previous=first, today="2026-12-08")
    third = open_build(1, silent=[0], previous=second, today="2026-12-15")
    for header, _ in (second, third):
        doc = header["documents"][0]
        assert doc["kept_from"] == "2026-12-01" and doc["error"].startswith("licence")
    never = open_build(1, silent=[0], today="2026-12-01")
    again = open_build(1, silent=[0], previous=never, today="2026-12-08")
    assert "kept_from" not in again[0]["documents"][0]  # nothing was ever said of it


def test_a_silent_europe_pmc_does_not_stop_publishing_and_lost_text_does():
    before = open_build(30, today="2026-12-01")

    def check(previous=before, **how):
        return ei.publish_check(open_build(30, previous=previous, **how)[0], previous)

    good = check()
    assert good == {"problems": [], "text_before": 30, "text_lost": [], "kept_old": []}
    assert check(silent=range(29))["problems"] == []  # each keeps the text it had
    # answered, but with nothing: up to a tenth of those with text may go
    assert check(gone=range(3))["text_lost"] == ["W0 2031", "W1 2031", "W2 2031"]
    assert check(gone=range(3))["problems"] == []
    assert check(gone=range(4))["problems"] == [
        "4 of 30 sources lost their text (if it is gone for good, correct the sources list)"
    ]
    assert "no source has its text" in check(gone=range(30))["problems"]
    # new sources on the list that never answer lose nothing
    few = open_build(5, today="2026-12-01")
    assert check(previous=few, silent=range(5, 30))["problems"] == []
    # a small index may lose one, not two
    small = open_build(5, today="2026-12-01")
    assert ei.publish_check(open_build(5, gone=[0], previous=small)[0], small)["problems"] == []
    assert ei.publish_check(open_build(5, gone=[0, 1], previous=small)[0], small)["problems"]
    # no earlier build: nothing is lost, but half the answers is no index to start from
    assert check(previous=None, silent=range(15))["problems"] == []
    assert len(check(previous=None, silent=range(16))["problems"]) == 1


def test_text_kept_for_too_long_is_said():
    before = open_build(2, today="2026-10-01")
    for today, old in (("2026-11-30", []), ("2026-12-01", ["W0 2031"])):  # 60 and 61 days
        header, _ = open_build(2, silent=[0], previous=before, today=today)
        assert ei.publish_check(header, before)["kept_old"] == old
    never = open_build(2, today="2026-10-01", licence="cc by-nc")  # listed, without its text
    header, _ = open_build(2, silent=[0], previous=never, today="2026-12-20")
    assert ei.publish_check(header, never)["kept_old"] == []


def test_the_open_command_says_whether_it_may_be_published(tmp_path, monkeypatch, capsys):
    (tmp_path / "s.json").write_text(json.dumps({"sources": [AF_SOURCE]}))

    def silent(url, **_):
        raise TimeoutError("timed out")

    monkeypatch.setattr(ei, "fetch", silent)
    args = ["open", "--sources", str(tmp_path / "s.json"), "--out", str(tmp_path / "o.gz")]
    assert ei.main(args + ["--pause", "0"]) == 0
    said = json.loads(capsys.readouterr().out)["publish"]
    assert said["text_before"] is None and len(said["problems"]) == 2


@pytest.mark.parametrize("name", ["evidence-index.yml", "episode-index.yml"])
@pytest.mark.parametrize(
    "code, event, goes_on, kept",
    [
        ("200", "schedule", True, True),
        ("404", "schedule", True, False),  # the first build: no such branch
        ("404 branch", "schedule", False, False),  # the branch is there: a fault, not a first build
        ("404 silent", "schedule", False, False),  # and where that cannot be asked
        ("503", "schedule", False, False),
        ("fails", "schedule", False, False),
        ("503", "pull_request", True, False),
    ],
)
def test_a_build_without_the_one_before_it_is_not_published(
    tmp_path, name, code, event, goes_on, kept
):
    """The step that fetches the build before, run with a stand-in for curl."""
    with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as f:
        text = f.read()
    step = text[
        text.index("          code=$(curl") : text.index(
            "          python e" if "evidence" in name else "          python m"
        )
    ]
    step = step.replace("${{ github.repository }}", "owner/widgets")
    curl = tmp_path / "curl"
    curl.write_text(
        "#!/bin/sh\necho body > previous.jsonl.gz\n"
        + ("exit 6\n" if code == "fails" else "printf %s\n" % code.split()[0])
    )
    curl.chmod(0o755)
    git = tmp_path / "git"
    answer = {"404 branch": 0, "404 silent": 128}.get(code, 2)
    git.write_text('#!/bin/sh\n[ "$1" = ls-remote ] && exit %d\n' % answer)
    git.chmod(0o755)
    env = dict(os.environ, PATH="%s:%s" % (tmp_path, os.environ["PATH"]), GITHUB_EVENT_NAME=event)
    done = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", step + "\necho on"],
        cwd=str(tmp_path),
        env=env,
        stdout=subprocess.PIPE,
        check=False,
    )
    assert (b"\non\n" in b"\n" + done.stdout) == goes_on == (done.returncode == 0)
    assert (tmp_path / "previous.jsonl.gz").exists() == kept


WORKFLOWS = [
    os.path.join(ROOT, folder, name)
    for folder in (
        os.path.join(".github", "workflows"),
        os.path.join("docs", "library-template", ".github", "workflows"),
    )
    for name in sorted(os.listdir(os.path.join(ROOT, folder)))
]


@pytest.mark.parametrize("path", WORKFLOWS, ids=os.path.basename)
def test_a_failure_before_a_pipe_fails_the_job(path):
    """GitHub's default shell is `bash -e`: a command whose output goes to `tee` could fail
    and the job go on, so that the listening benchmark's bar never held. A shell named
    `bash` runs with pipefail."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "\npermissions:\n  contents: " in text  # never the repository's default
    if "| tee " in text:
        assert "\ndefaults:\n  run:\n    shell: bash\n" in text


@pytest.mark.parametrize("path", WORKFLOWS, ids=os.path.basename)
def test_an_action_of_someone_elses_is_pinned_to_a_commit(path):
    """A tag can be moved to other code; GitHub's own actions are taken at their major version."""
    with open(path, encoding="utf-8") as f:
        used = re.findall(r"uses: (\S+)@(\S+)", f.read())
    assert used
    for action, ref in used:
        assert re.fullmatch(r"v\d+" if action.startswith("actions/") else r"[0-9a-f]{40}", ref), (
            action
        )


def test_the_compile_step_and_the_episode_job_name_no_list_that_can_fall_behind():
    folder = os.path.join(ROOT, ".github", "workflows")
    with open(os.path.join(folder, "tests.yml"), encoding="utf-8") as f:
        assert "git ls-files -z '*.py' | xargs -0 python -m py_compile" in f.read()
    with open(os.path.join(folder, "episode-index.yml"), encoding="utf-8") as f:
        text = f.read()
    paths = text[text.index("    paths:") : text.index("permissions:")]
    for ran in ("maintain.py", "maintain_engine.py", "episode_index.py", "listen_eval.py"):
        assert "      - %s\n" % ran in paths


def test_a_tag_the_indexes_list_comes_back_as_the_document_to_read(work):
    vhd = {
        "tag": "ESC/EACTS VHD 2025",
        "title": "2025 ESC/EACTS Guidelines",
        "year": 2025,
        "url": "https://doi.org/10.1/vhd",
        "licence": None,
        "passages": 0,
    }
    bare = {"tag": "No address 2020", "title": "T", "year": 2020, "url": None, "passages": 0}
    listed = (dict(OPEN[0], documents=OPEN[0]["documents"] + [vhd, bare]), OPEN[1])
    write(work.p("evidence_open.jsonl.gz"), listed)
    out = work.run_json(
        "evidence-match", "--work", work.path,
        "--find", "1=aortic stenosis; valve replacement", "--tag", "1=ESC EACTS VHD 2025",
        "--find", "2=sepsis; crystalloid", "--tag", "2=No address 2020",
        "--find", "3=sepsis; crystalloid",
    )  # fmt: skip
    one, two, three = out["claims"]
    assert one["found"] == [] and one["document"] == {
        "title": "2025 ESC/EACTS Guidelines",
        "year": 2025,
        "url": "https://doi.org/10.1/vhd",
        "licence": None,
        "indexed": False,
    }
    assert "document" not in two and "document" not in three and two["found"]
    assert cme.tagged_document(loaded(PERSONAL), "esc af 2024")["url"] == "https://x.example/af"
    assert cme.tagged_document(loaded(PERSONAL), "ESC HF 2026") is None


def test_the_place_of_a_library_is_a_setting_that_start_gives_the_examiner(tmp_path):
    rnd = Round(tmp_path).setup()
    assert rnd.start()["library"] is None
    out = rnd.run_json(
        "settings", "--work", rnd.path,
        "--profile", json.dumps({"library": "https://github.com/learner/cme-library/"}),
    )  # fmt: skip
    assert out["ok"]
    st = rnd.read_json("publish", "data", "state.json")
    assert st["profile"]["library"] == "learner/cme-library"
    for place in ("learner/cme-library", "/Users/learner/library", "~/library", None):
        assert cme.library_place(place) == place
    for bad in ("my library", "", 7, "http://example.com/x/y/z", ["a/b"]):
        with pytest.raises(cme.CmeError):
            cme.library_place(bad)


def test_a_checked_mark_keeps_a_flagged_file_off_the_check_list_while_its_hash_holds(
    tmp_path,
):
    """Issue #285: the person's word that a short file is the full document, by its hash."""
    short = tmp_path / "WID widgets 2020.pdf"
    short.write_bytes(b"%PDF widgets one")
    run = fake_pdftotext(["Widget guideline, part %d: widgets in adults." % n for n in range(3)])

    def flagged(mark):
        if mark is not None:
            told = {"documents": [{"file": short.name, "checked": mark}]}
            (tmp_path / "library.json").write_text(json.dumps(told))
        header, _ = ei.build_library(str(tmp_path), "2026-12-11", run)
        return header["documents"][0]

    doc = flagged(None)
    assert doc["flag"].startswith("3 pages under a guideline tag") and "checked" not in doc
    whole = hashlib.sha256(short.read_bytes()).hexdigest()
    for mark in (whole, whole[:16].upper()):
        doc = flagged(mark)
        assert "flag" not in doc and doc["checked"] is True
    short.write_bytes(b"%PDF widgets two")  # replaced: the mark was for the old file
    doc = flagged(whole)
    assert "checked" not in doc and doc["flag"].endswith("is for another file: look again)")
    for bad in (True, whole[:20]):  # not a hash (or a part of one): marks nothing, says so
        doc = flagged(bad)
        assert doc["flag"] and "not a file hash" in doc["checked_error"]
    header, lines = ei.build_library(str(tmp_path), "2026-12-11", run)
    said = ei.summary(header, lines, "library.jsonl.gz", b"")
    assert "not a file hash" in said["check"][0]["why"] and said["checked"] == []
    short.write_bytes(b"%PDF widgets one")
    flagged(whole)
    header, lines = ei.build_library(str(tmp_path), "2026-12-11", run)
    said = ei.summary(header, lines, "library.jsonl.gz", b"")
    assert said["check"] == [] and said["checked"] == [short.name]
