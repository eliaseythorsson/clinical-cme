# SPDX-License-Identifier: MIT
"""Issue #243: evidence beforehand. `evidence-match` finds a claim's passages in the evidence
indexes of the work folder (the learner's own library, the open-text index) before anything is
looked for on the web; evidence_index.py, which does not ship, builds those indexes."""

import gzip
import importlib.util
import json
import os
import shutil
import subprocess

import pytest

from conftest import SKILL
from examples import cme
from test_work_folder import Round

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "evidence_index", os.path.join(ROOT, "evidence_index.py")
)
ei = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ei)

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
    return [(h["source"], h, rows, [r[2].lower() for r in rows]) for h, rows in indexes]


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
    found, _ = cme.match_passages(loaded(long), ["anticoagulation", "atrial fibrillation"])
    assert len(found[0]["text"]) == cme.EVIDENCE_PASSAGE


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
        {"source": "personal", "built": "2026-12-08", "documents": 2, "passages": 5},
        {"source": "open", "built": "2026-12-07", "documents": 1, "passages": 2},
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
        (None, "Duration › Table 2", "Uncomplicated 14 days"),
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
    (tmp_path / "scan.pdf").write_bytes(b"%PDF")
    (tmp_path / ".hidden.txt").write_text("not read")
    (tmp_path / "library.json").write_text(
        json.dumps(
            {
                "documents": [
                    {
                        "file": "cardio/esc-af-2024.pdf",
                        "tag": "ESC AF 2024",
                        "title": "AF",
                        "url": "https://x.example",
                    }
                ]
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
    import urllib.error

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
