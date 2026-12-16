# SPDX-License-Identifier: MIT
"""Issue #552: evidence_recall.py, the maintainer's measurement of how often `evidence-match`
finds the page a bank claim cites. Run here on a made-up library and a made-up bank; every text
is made up, none is a guideline's."""

import collections
import json
import os

import pytest

from conftest import SKILL, load_script
from test_evidence import ei

rec = load_script("evidence_recall")

LIBRARY = (
    {
        "kind": "evidence_index",
        "built": "2031-01-02",
        "source": "personal",
        "documents": [{"tag": "ZZ zorbulance 2031", "title": "Zorbulance", "year": 2031}],
    },
    [
        [0, "p. 3", "A zorbulant deficit is looked for when the quillotine count stays low."],
        [0, "p. 4", "Glimmer the flange before the sprocket test."],
    ],
)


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
    ]
    with open(str(bank / "claims" / "ZZ" / "ZZ-01.jsonl"), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(c) + "\n" for c in claims))
    return str(work), str(bank)


def test_it_counts_the_claims_whose_cited_page_comes_back_and_keeps_no_text(folders, tmp_path):
    work, bank = folders
    engine = os.path.join(SKILL, "scripts")
    counts, per = rec.run(engine, work, bank, "semi", 3)
    assert counts["claims"] == 3 and counts["found"] == 2 and counts["by_rank"] == {1: 2}
    assert per["rank"] == {"c1": 1, "c2": 1, "c3": None}
    assert per["items"]["c1"][0] == ["passage", True, True]
    # what is written holds ids, kinds and booleans only
    out = tmp_path / "per.json"
    rec.main(["run", "--engine", engine, "--work", work, "--bank", bank, "--out", str(out)])
    text = out.read_text()
    assert "zorbulant" not in text.lower() and "glimmer" not in text.lower()
    assert rec.run(engine, work, bank, "space", 3)[0]["found"] == 2  # #552: words, not a phrase


def test_compare_says_what_moved_and_what_stands_before_a_page_that_fell():
    before = {
        "rank": {"a": 1, "b": None, "c": 1, "d": 2},
        "items": {"a": [["passage", True, True]], "b": [], "c": [["row", True, True]], "d": []},
    }
    after = {
        "rank": {"a": 2, "b": 1, "c": None, "d": 1},
        "items": {
            "a": [["row", True, False], ["passage", True, True]],
            "b": [["passage", True, True]],
            "c": [["passage", False, False]],
            "d": [],
        },
    }
    got = rec.compare(before, after)
    assert got["moves"] == {"gained": 1, "lost": 1, "ranked better": 1, "ranked worse": 1}
    assert got["now_ahead"] == {
        "worse: row of the cited document, another page": 1,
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
