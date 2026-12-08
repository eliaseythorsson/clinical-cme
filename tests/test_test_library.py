# SPDX-License-Identifier: MIT
"""The ten-document test library (sim/test_library.py, issue #261): generated documents, named
after guideline tags, that `evidence_index.py library` indexes and the engine's `evidence-match`
finds by tag, so a simulated round can be run with a library and compared with one without."""

import importlib.util
import os

from examples import cme

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ten_generated_documents_indexed_under_their_tags_and_found_by_tag(tmp_path):
    lib = load("test_library", "sim/test_library.py")
    ei = load("evidence_index", "evidence_index.py")
    paths = lib.write(str(tmp_path / "docs"))
    assert len(paths) == 10
    for path in paths:  # every document says what it is
        with open(path, encoding="utf-8") as f:
            assert f.read().startswith(lib.NOTE)
    out = tmp_path / "library.jsonl.gz"
    assert ei.main(["library", str(tmp_path / "docs"), "--out", str(out), "--no-db"]) == 0
    header, rows = cme.read_evidence(str(out))
    tags = {d["tag"] for d in header["documents"]}
    assert tags == set(lib.DOCUMENTS) and len(rows) > 40
    found, _ = cme.match_passages(
        [cme.Index(header["source"], header, rows=rows)],
        ["colchicine", "twice daily", "3 months", "pericarditis"],
        tag="ESC myocarditis and pericarditis 2025",
    )
    assert found[0]["tag"] == "ESC myocarditis and pericarditis 2025"
