# SPDX-License-Identifier: MIT
"""Issue #372 (part of #366): `evidence_rows.read_guideline`, the one place that makes a
guideline's rows as the library holds them, its passes in their order, read through a stand-in
for pdftotext (the `run` of a `Reading`); and the module map of evidence_rows.py, each family's
section reading only from the shared ones. Every text here is generated; none is a guideline's."""

import ast
import json
import os
import re
import subprocess

from test_evidence import ei
from test_evidence_rows_esc import er

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = "KDIGO widgets 2031"

# a graded guideline: a statement and its copy in the summary, which differ in a figure (twins),
# and a table's legend for the abbreviations
PAGE_1 = """Widget disease: a guideline 2031

1 Counting widgets

1.1: We recommend a WDG count in adults with widget disease and a loose gear every 3 months (1B).

WDG, widget drive gear; RX, rotor axle.
"""
PAGE_2 = """Summary of recommendations

1.1: We recommend a WDG count in adults with widget disease and a loose gear every 6 months (1B).

1.2: We suggest oiling the gear every month in children with widget disease and >_3 widgets (2C).
"""
SETTLED = "We recommend a WDG count in adults with widget disease and a loose RX every 6 months."


def pdftotext(*pages):
    """A stand-in for the tools: pdftotext gives `pages` (any reading), the rest fail."""
    asked = []

    def run(cmd, **kw):
        asked.append(cmd[0])
        if cmd[0] == "pdftotext" and not any(a.startswith("-bbox") for a in cmd):
            return subprocess.CompletedProcess(cmd, 0, ("\f".join(pages) + "\f").encode(), b"")
        return subprocess.CompletedProcess(cmd, 1, b"", b"not here")

    run.asked = asked
    return run


def library(tmp_path, name=TAG + ".pdf", **kept):
    """A library folder with one document and the answers kept for it (file name: lines)."""
    folder = tmp_path / "lib"
    (folder / "_rows").mkdir(parents=True)
    (folder / name).write_bytes(b"%PDF " + name.encode())
    for file, lines in kept.items():
        with open(folder / "_rows" / file, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in lines))
    return str(folder), str(folder / name)


def read(path, folder, tag=TAG, pages=(PAGE_1, PAGE_2)):
    kept, problems = er.kept_answers(folder)
    assert not any(problems.values())
    return er.read_guideline(path, tag, kept, er.Reading(pdftotext(*pages)))


def by_page(lines):
    return {(line[3]["page"], line[3]["number"]): line for line in lines}


def test_the_rows_come_out_finished_as_the_librarys_lines(tmp_path):
    folder, path = library(tmp_path)
    lines, report = read(path, folder)
    sha = er.file_sha(path)
    assert [line[3]["id"] for line in lines] == [sha + ":1.1", sha + ":1.1~2", sha + ":1.2"]
    assert all(ei.lf.is_row(line) and line[0] == 0 for line in lines)
    one, two, three = lines
    # 3. tidy: the sign a font garbled put right
    assert "≥3 widgets" in three[2]
    # 5. twins: the copies differ in a figure, both disputed
    assert one[3]["disputed"] == two[3]["disputed"] == ["twin"]
    assert report["rows_twins"] == [{"pages": [1, 2], "kinds": ["figures"]}]
    # 8. abbreviations written out from the legend
    assert one[3]["expanded"].startswith("We recommend a widget drive gear (WDG) count")
    assert (report["rows"], report["rows_family"]) == (3, "graded")
    assert list(report) == [
        "abbreviations",
        "rows_twins",
        "rows",
        "rows_family",
        "abbrev",
        "rows_abbrev",
    ]
    assert report["abbreviations"][0] == (0, 1, "legend", "WDG", "widget drive gear")


def test_twins_are_marked_before_the_disputes_are_settled(tmp_path):
    """A settled answer holds for a row whose disputed kinds are its own: twins are marked
    before it is read, so an answer to a twin is applied, not stale."""
    folder, path = library(tmp_path)
    rid = er.file_sha(path) + ":1.1~2"
    told = {"id": rid, "kinds": ["twin"], "verdict": "text"}
    folder, path = library(tmp_path / "b", **{er.SETTLED_FILE: [told]})
    lines, report = read(path, folder)
    row = by_page(lines)[(2, "1.1")][3]
    assert row["confirmed"] == 1 and "disputed" not in row and "second_text" not in row
    assert report["rows_settled"] == {"applied": [2]}
    # the other copy keeps its dispute, its own answer not given
    assert by_page(lines)[(1, "1.1")][3]["disputed"] == ["twin"]


def test_the_disputes_are_settled_before_the_abbreviations_are_written_out(tmp_path):
    """A row's wording settled on its page is the wording its abbreviations are written out
    for (and the answers to them are kept by)."""
    folder, path = library(tmp_path)
    rid = er.file_sha(path) + ":1.1~2"
    told = {"id": rid, "kinds": ["twin"], "verdict": "neither", "correct": {"text": SETTLED}}
    asked = {"row": rid, "text_sha": er.wording_sha(SETTLED), "abbr": {"RX": "rear axle"}}
    folder, path = library(tmp_path / "b", **{er.SETTLED_FILE: [told], er.ABBREV_FILE: [asked]})
    lines, report = read(path, folder)
    line = by_page(lines)[(2, "1.1")]
    assert line[2] == SETTLED and line[3]["source"] == er.SETTLED_SOURCE
    # RX: the document's long form stands (an answer never overrides a rule source)
    assert line[3]["expanded"] == (
        "We recommend a widget drive gear (WDG) count in adults with widget disease and a loose "
        "rotor axle (RX) every 6 months."
    )
    assert ["RX", "rotor axle", "document"] in line[3]["abbr"]
    assert report["rows_abbrev"]["answers"] == {"used": 0, "stale": 0}


def test_the_models_reading_is_merged_after_tidy_and_before_the_twins(tmp_path):
    """A graded guideline's second reading (a generic answer) is merged with the rule's rows as
    tidied (its "≥" agrees with the rule's "≥", not ">_"), and the twins are then marked on the
    merged rows."""
    ai = [
        {
            "page": 2,
            "text": "We suggest oiling the gear every month in children with widget disease "
            "and ≥3 widgets.",
            "strength": "weak",
            "level": "C",
            "grade": "(2C)",
            "number": "1.2",
        }
    ]
    folder, path = library(tmp_path, **{TAG + er.AI_SUFFIX: ai})
    lines, report = read(path, folder)
    three = by_page(lines)[(2, "1.2")][3]
    assert (three["source"], three["confirmed"]) == ("rule+ai", 0)  # agreed, not confirmed
    assert report["rows_ai"]["agree"] == 1
    # the rule's twins, which the model did not read, are kept and marked
    assert by_page(lines)[(1, "1.1")][3]["disputed"][-1] == "twin"


def test_the_family_the_tag_names_is_tried_first_then_the_next(tmp_path):
    """An ESC guideline's reader finds no table here: the graded reader, tried next, reads it;
    a reader that fails is passed over, and a document no reader reads has no rows."""
    folder, path = library(tmp_path, name="ESC widgets 2031.pdf")
    lines, report = read(path, folder, tag="ESC widgets 2031")
    assert report["rows_family"] == "graded" and len(lines) == 3
    run = pdftotext()  # pdftotext gives nothing
    run_fails = pdftotext()

    def broken(cmd, **kw):
        run_fails(cmd, **kw)
        return subprocess.CompletedProcess(cmd, 1, b"", b"broken")

    kept = er.kept_answers(folder)[0]
    lines, report = er.read_guideline(path, "ESC widgets 2031", kept, er.Reading(broken))
    assert lines == [] and report == {"abbreviations": [], "rows_error": report["rows_error"]}
    assert report["rows_error"].startswith("graded: pdftotext failed")
    lines, report = er.read_guideline(path, "ESC widgets 2031", kept, er.Reading(run))
    assert lines == [] and report == {"abbreviations": []}


def test_the_build_holds_what_read_guideline_gives(tmp_path):
    folder, path = library(tmp_path)
    run = pdftotext(PAGE_1, PAGE_2)
    header, lines = ei.build_library(folder, "2026-12-11", run)
    _, rows = ei.split_lines(lines)
    sha = header["documents"][0]["sha"]
    kept = er.kept_answers(folder)[0]
    alone, report = er.read_guideline(path, TAG, kept, er.Reading(run), sha)
    assert rows == alone
    report.pop("abbreviations")
    doc = header["documents"][0]
    assert {k: doc[k] for k in report} == report


# ---------------------------------------------------------------- the module map


def _sections():
    """{section: (names it defines, names it reads)} of evidence_rows.py by its section heads,
    in order. Names a function binds itself (its arguments, its assignments) are not read."""
    with open(os.path.join(ROOT, "evidence_rows.py"), encoding="utf-8") as f:
        src = f.read()
    heads = [
        (n, m.group(1).strip())
        for n, line in enumerate(src.splitlines(), 1)
        for m in [re.match(r"# -{20,} (.+)$", line)]
        if m
    ]
    out = {}
    for node in ast.parse(src).body:
        section = [h for n, h in heads if n <= node.lineno][-1:] or ["top"]
        defined, read = out.setdefault(section[0], (set(), set()))
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            defined.add(node.name)
        for target in getattr(node, "targets", []):
            defined.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
        bound = {
            n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        } | {a.arg for n in ast.walk(node) if isinstance(n, ast.arguments) for a in n.args}
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            bound = set()
        read.update(
            n.id
            for n in ast.walk(node)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in bound
        )
    return heads, out


def test_the_module_map_names_the_sections_in_order():
    heads, _ = _sections()
    doc = er.__doc__.split("Module map")[1]
    listed = re.findall(r"^\s{4}(\S.*?)\s{2,}", doc, re.M)
    assert listed == [h for _, h in heads]


def test_each_familys_section_reads_only_from_the_shared_sections_above_it():
    """A family's section reads from the shared sections above it (reading a PDF, the
    settings, tidying, abbreviations), never from another family's section, nor from the
    passes, the families' table or the command line below it."""
    heads, sections = _sections()
    order = [h for _, h in heads]
    families = {s: v for s, v in sections.items() if s.startswith("family ")}
    assert {s.split(":")[0] for s in families} == {"family " + f for f in er.PARSERS}

    def family(section):
        return section.split(":")[0]

    for section, (_, read) in families.items():
        for other, (defined, _) in sections.items():
            if other == "top" or family(other) == family(section):
                continue
            if other.startswith("family ") or order.index(other) > order.index(section):
                assert not read & defined, (section, other, sorted(read & defined))


def test_a_files_tag_is_the_same_for_the_build_and_the_command_line(tmp_path):
    folder = tmp_path / "lib"
    (folder / "sub").mkdir(parents=True)
    for name in ("ESC AF 2024.pdf", "notes.pdf", "sub/KDIGO_AKI_2012.pdf", "listed.pdf"):
        (folder / name).write_bytes(b"%PDF " + name.encode())
    told = {"documents": [{"file": "listed.pdf", "tag": "WGS widgets 2031"}]}
    (folder / "library.json").write_text(json.dumps(told), encoding="utf-8")
    header, _ = ei.build_library(str(folder), "2026-12-11", pdftotext(), rows=None)
    for doc in header["documents"]:
        assert er.library_of(str(folder / doc["file"])) == (str(folder), doc["tag"])
    assert {d["file"]: d["tag"] for d in header["documents"]} == {
        "ESC AF 2024.pdf": "ESC AF 2024",
        "notes.pdf": None,
        "sub/KDIGO_AKI_2012.pdf": "KDIGO AKI 2012",
        "listed.pdf": "WGS widgets 2031",
    }
    assert ei.lf.document_tag("x/ESC AF 2024.pdf", {"year": 2023}) == (2023, "ESC AF 2024")


def test_the_command_line_names_a_file_it_could_not_read_and_goes_on(tmp_path, monkeypatch, capsys):
    folder, path = library(tmp_path)
    other = os.path.join(folder, "KDIGO gears 2031.pdf")
    with open(other, "wb") as f:
        f.write(b"%PDF gears")

    def read_guideline(path, tag, kept=None, *a, **k):
        if "gears" in path:
            raise ValueError("a broken file")
        return [], {"abbreviations": []}

    monkeypatch.setattr(er, "read_guideline", read_guideline)
    assert er.main(["graded", folder]) == 0
    out = capsys.readouterr().out
    assert "| KDIGO gears 2031.pdf | error: a broken file |" in out
    assert "| KDIGO widgets 2031.pdf |  | 0 |" in out
