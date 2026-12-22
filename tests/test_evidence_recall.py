# SPDX-License-Identifier: MIT
"""Issue #552: evidence_recall.py, the maintainer's measurement of how often `evidence-match`
finds the page a bank claim cites. Run here on a made-up library and a made-up bank; every text
is made up, none is a guideline's."""

import collections
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT, SKILL, load_script
from test_evidence import ei

rec = load_script("evidence_recall")

LIBRARY = (
    {
        "kind": "evidence_index",
        "built": "2031-01-02",
        "source": "personal",
        "documents": [
            {"tag": "ZZ zorbulance 2031", "title": "Zorbulance", "year": 2031},
            {"tag": "QQ quill 2030", "title": "Quills", "year": 2030},
        ],
    },
    [
        [0, "p. 3", "A zorbulant deficit is looked for when the quillotine count stays low."],
        [0, "p. 4", "Glimmer the flange before the sprocket test."],
        [1, "p. 3", "Blinker marks are filed weekly."],
    ],
)
ENGINE = os.path.join(SKILL, "scripts")


def claim(cid, statement, page, origin="library", tag="ZZ zorbulance 2031"):
    return {
        "id": cid,
        "statement": statement,
        "origin": origin,
        "source": {"title": tag, "body": "ZZ", "year": 2031},
        "locator": "p. %d" % page,
    }


@pytest.fixture
def folders(tmp_path):
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    work, bank = tmp_path / "work", tmp_path / "bank"
    (bank / "claims" / "ZZ").mkdir(parents=True)
    work.mkdir()
    ei.write_db(str(work / "library.db"), *LIBRARY)
    claims = [
        claim("c1", "Zorbulants deficits are sought when quillotines stay low.", 3),
        claim("c2", "Glimmering flanges come before sprockets.", 4),
        claim("c3", "Nothing here matches anything.", 3),
        claim("c4", "Zorbulants and quillotines.", 3, origin="round"),  # not from a library
        claim("c5", "Zorbulants and quillotines.", 3, tag="QQ none 2030"),  # not held
        claim("c6", "Blinker marks get filed weekly.", 3),  # another document's page 3 only
        claim("c7", "Glimmer flanges.", 3),  # the cited document, but its page 4
        dict(claim("c8", "Zorbulants and quillotines.", 3), locator="Table 2"),  # no page
    ]
    with open(str(bank / "claims" / "ZZ" / "ZZ-01.jsonl"), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(c) + "\n" for c in claims))
    return str(work), str(bank)


def test_it_counts_the_claims_whose_cited_page_comes_back_and_keeps_no_text(folders, tmp_path):
    work, bank = folders
    counts, per = rec.run(ENGINE, work, bank, "semi")
    assert counts["top"] == 3  # as the command line's default
    assert counts["claims"] == 5 and counts["found"] == 2 and counts["by_rank"] == {1: 2}
    assert per["rank"] == {"c1": 1, "c2": 1, "c3": None, "c6": None, "c7": None}
    assert per["items"]["c1"][0] == ["passage", True, True]
    # a hit is the cited document on the cited page: neither alone
    assert per["items"]["c6"] == [["passage", False, True]]
    assert per["items"]["c7"] == [["passage", True, False]]
    assert counts["empty"] == 1 and counts["other_document_items"] == 1
    # what the counts were measured on: the index's date and size, the bank's claims
    assert counts["library"] == {"built": ["2031-01-02"], "documents": 2}
    assert counts["bank_claims"] == 8
    assert rec.run(ENGINE, work, bank, "semi", limit=2)[0]["claims"] == 2
    # what is written holds ids, kinds and booleans only
    out = tmp_path / "per.json"
    rec.main(["run", "--engine", ENGINE, "--work", work, "--bank", bank, "--out", str(out)])
    text = out.read_text()
    assert "zorbulant" not in text.lower() and "glimmer" not in text.lower()
    assert rec.run(ENGINE, work, bank, "space")[0]["found"] == 2  # #552: words, not a phrase


def test_a_claims_tag_among_several_comes_back_as_it_does_alone(folders):
    """#750: a list line that names sources no index holds beside the claim's guideline."""
    work, bank = folders
    _, alone = rec.run(ENGINE, work, bank)
    counts, per = rec.run(ENGINE, work, bank, tags="several")
    assert per == alone and counts["tags"] == "several"
    assert not {b.casefold() for b in rec.BESIDE} & {
        d["tag"].casefold() for d in LIBRARY[0]["documents"]
    }


def test_each_engine_is_its_own_whatever_was_imported_before(tmp_path):
    """Two engines measured in one process are two: an engine imported before (the tests')
    is never the one measured."""
    other = tmp_path / "scripts"
    shutil.copytree(ENGINE, str(other), ignore=shutil.ignore_patterns("__pycache__"))
    mine, theirs = rec.load_evidence(ENGINE), rec.load_evidence(str(other))
    assert mine is not theirs
    assert os.path.realpath(theirs.__file__).startswith(os.path.realpath(str(other)))
    assert os.path.realpath(mine.__file__).startswith(os.path.realpath(ENGINE))


def recall(*args):
    return subprocess.run(
        [sys.executable, os.path.join(ROOT, "evidence_recall.py")] + list(args),
        capture_output=True,
        text=True,
    )


def test_a_wrong_folder_or_no_claim_stops_with_a_message(folders, tmp_path):
    """A measurement that read no index or no claim says so and fails, never zeros."""
    work, bank = folders
    empty = tmp_path / "empty"
    (empty / "claims").mkdir(parents=True)
    unheld = tmp_path / "unheld"
    (unheld / "claims" / "QQ").mkdir(parents=True)
    with open(str(unheld / "claims" / "QQ" / "QQ-01.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(claim("q1", "Zorbulants here.", 3, tag="QQ none 2030")) + "\n")
    cases = [
        (["--work", str(tmp_path / "nowhere"), "--bank", bank], "no evidence index"),
        (["--work", str(tmp_path), "--bank", bank], "no evidence index"),
        (["--work", work, "--bank", str(tmp_path / "nowhere")], "no claim"),
        (["--work", work, "--bank", str(empty)], "no claim"),
        (["--work", work, "--bank", str(unheld)], "no claim of the bank"),
        (["--engine", str(tmp_path), "--work", work, "--bank", bank], "no cme_engine"),
    ]
    for args, said in cases:
        args = args if "--engine" in args else ["--engine", ENGINE] + args
        got = recall("run", *args)
        assert got.returncode == 2 and said in got.stderr and not got.stdout, (args, got.stderr)
        assert "Traceback" not in got.stderr
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    for before in (str(bad), str(tmp_path / "nowhere.json")):
        got = recall("compare", before, before)
        assert got.returncode == 2 and "evidence_recall:" in got.stderr, got.stderr


def test_compare_says_what_moved_and_what_stands_before_a_page_that_fell():
    before = {
        "rank": {"a": 1, "b": None, "c": 1, "d": 3, "e": 1, "f": None},
        "items": {
            "a": [["passage", True, True]],
            "b": [],
            "c": [["row", True, True]],
            "d": [["row", True, False], ["row", True, False], ["passage", True, True]],
            "e": [["passage", True, True]],
            "f": [],
        },
    }
    after = {
        "rank": {"a": 2, "b": 1, "c": None, "d": 2, "e": 3, "f": None},
        "items": {
            "a": [["row", True, False], ["passage", True, True]],
            "b": [["passage", True, True]],
            "c": [["passage", False, False]],
            "d": [["passage", False, False], ["passage", True, True]],  # better: not counted
            "e": [["row", True, False], ["row", True, False], ["passage", True, True]],
            "f": [],
        },
    }
    got = rec.compare(before, after)
    assert got["moves"] == {
        "gained": 1,
        "lost": 1,
        "missed both": 1,
        "ranked better": 1,
        "ranked worse": 2,
    }
    assert got["now_ahead"] == {
        "worse: row of the cited document, another page": 3,
        "lost: passage of another document, another page": 1,
    }


def test_the_keywords_are_a_statements_rarest_words_in_its_order():
    df = collections.Counter(
        {"zorbulants": 1, "deficits": 5, "sought": 9, "quillotines": 1, "stay": 9, "low": 1}
    )
    assert rec.keywords("Zorbulants deficits are sought when quillotines stay low.", df) == [
        "zorbulants",
        "deficits",
        "sought",
        "quillotines",
    ]
    assert rec.words_of("The Q12 and a ZK4 of the gadget") == ["q12", "zk4", "gadget"]
    assert rec.words_of("a flan and its low cog") == ["flan"]  # four letters: a word


def test_it_measures_the_answer_as_the_command_gives_it_a_rows_page_last(tmp_path):
    """#586: the measurement goes through the engine's `match_claim`, so a page a row already
    gives holds its passage back, as `evidence-match` does; the rows and passages asked apart
    would put the cited page out of the answer."""
    if not ei.has_fts5():
        pytest.skip("this Python's sqlite3 has no FTS5")
    work, bank = tmp_path / "work", tmp_path / "bank"
    (bank / "claims" / "ZZ").mkdir(parents=True)
    work.mkdir()
    same = "The flange is glimmered before the sprocket."
    header = dict(LIBRARY[0], documents=[dict(LIBRARY[0]["documents"][0], rows=1)])
    lines = [
        [0, "p. 2", same],
        [0, "p. 3", same],
        [0, "p. 5", same],  # the cited page
        [0, "p. 2", "Flanges: glimmer them first.", {"id": "zz:2:1", "page": 2, "number": "1"}],
    ]
    ei.write_db(str(work / "library.db"), header, lines)
    with open(str(bank / "claims" / "ZZ" / "ZZ-01.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(claim("c1", "Glimmered flanges before sprockets.", 5)) + "\n")
    counts, per = rec.run(ENGINE, str(work), str(bank), "semi", top=2)
    assert per["rank"] == {"c1": 3}  # the row (p. 2), the passage of p. 3, then p. 5
    assert per["items"]["c1"] == [
        ["row", True, False],
        ["passage", True, False],
        ["passage", True, True],
    ]
