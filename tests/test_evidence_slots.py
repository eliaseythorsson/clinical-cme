# SPDX-License-Identifier: MIT
"""Issue #586: within the tagged guideline, other pages took the passage places of the page a
claim cites. When the tagged document answers, only it does, and a document gave at most two
passages, so `--top 3` showed two; two passages of one page, or a passage of a page a row had
already given, could take both. Now the tagged document alone fills the `top` places, and a page
already given gives a passage only after the pages not yet given. Neither can put a page later
than it stood (the property test). Every text here is made up; none is a guideline's."""

import json
import random

from examples import cme
from test_evidence import ei

TAG = "ZZ zorbulance 2031"
DOC = {"tag": TAG, "title": "Zorbulance", "year": 2031}
OTHER = {"tag": "QQ quill 2030", "title": "Quills", "year": 2030}
SAME = "The flange is glimmered before the sprocket is set."  # both keywords, the same weight


def lines_of(*passages):
    return [[d, loc, text] for d, loc, text in passages]


def readers(tmp_path, header, lines):
    """The same library as JSON lines and, where this sqlite3 has FTS5, as a database."""
    out = [[cme.LinesIndex("personal", header, lines)]]
    if ei.has_fts5():
        ei.write_db(str(tmp_path / "library.db"), header, lines)
        db, read = cme.open_db(str(tmp_path))
        out.append([cme.DbIndex("personal", read, db)])
    return out


def header(*docs):
    return {
        "kind": "evidence_index",
        "built": "2031-01-02",
        "source": "personal",
        "documents": list(docs),
    }


def pages(found):
    return [(p["tag"], p["locator"]) for p in found]


WORDS = ["flange", "sprocket"]


def test_the_tagged_document_alone_fills_the_top_places(tmp_path):
    lines = lines_of(
        (0, "p. 2", SAME),
        (0, "p. 3", SAME),
        (0, "p. 5", SAME),  # the cited page, written last: before #586 it never came back
        (1, "p. 1", SAME),
    )
    for indexes in readers(tmp_path, header(DOC, OTHER), lines):
        found, _ = cme.match_passages(indexes, WORDS, tag=TAG, top=3)
        assert [loc for _, loc in pages(found)] == ["p. 2", "p. 3", "p. 5"]
        found, _ = cme.match_passages(indexes, WORDS, tag=TAG, top=2)
        assert [loc for _, loc in pages(found)] == ["p. 2", "p. 3"]  # never more than `top`


def test_without_the_tag_a_document_still_gives_at_most_two(tmp_path):
    lines = lines_of((0, "p. 2", SAME), (0, "p. 3", SAME), (0, "p. 5", SAME), (1, "p. 1", SAME))
    for indexes in readers(tmp_path, header(DOC, OTHER), lines):
        found, _ = cme.match_passages(indexes, WORDS, top=3)
        assert pages(found) == [(TAG, "p. 2"), (TAG, "p. 3"), ("QQ quill 2030", "p. 1")]


def test_a_second_passage_of_a_page_comes_after_the_pages_not_yet_given(tmp_path):
    lines = lines_of(
        (0, "p. 2", SAME),
        (0, "p. 2 · Widgets", SAME),  # the same page under a heading
        (0, "p. 2", SAME),
        (0, "p. 5", SAME),
    )
    for indexes in readers(tmp_path, header(DOC), lines):
        found, _ = cme.match_passages(indexes, WORDS, tag=TAG, top=3)
        assert [loc for _, loc in pages(found)] == ["p. 2", "p. 5", "p. 2 · Widgets"]
        found, _ = cme.match_passages(indexes, WORDS, tag=TAG, top=2)
        assert [loc for _, loc in pages(found)] == ["p. 2", "p. 5"]


def test_a_page_a_row_gives_gives_its_passages_last(tmp_path):
    lines = lines_of((0, "p. 2", SAME), (0, "p. 3", SAME), (0, "p. 5", SAME))
    for indexes in readers(tmp_path, header(DOC), lines):
        found, _ = cme.match_passages(indexes, WORDS, TAG, 2, shown={(cme._tag_key(TAG), 2)})
        assert [loc for _, loc in pages(found)] == ["p. 3", "p. 5"]
        # a row of another document's page 2 is not this page
        found, _ = cme.match_passages(indexes, WORDS, TAG, 2, shown={("qq quill 2030", 2)})
        assert [loc for _, loc in pages(found)] == ["p. 2", "p. 3"]


def test_a_better_passage_of_a_given_page_still_fills_a_place_left_over(tmp_path):
    lines = lines_of((0, "p. 2", SAME + " Zorbulants too."), (0, "p. 3", SAME))
    for indexes in readers(tmp_path, header(DOC), lines):
        found, _ = cme.match_passages(
            indexes, WORDS + ["zorbulants"], TAG, 3, shown={(cme._tag_key(TAG), 2)}
        )
        assert [loc for _, loc in pages(found)] == ["p. 3", "p. 2"]


def test_a_locator_without_a_page_is_never_held_back(tmp_path):
    lines = lines_of((0, "§ 4", SAME), (0, "§ 4", SAME), (0, "p. 5", SAME))
    assert cme.locator_page("p. 12 · Doses") == 12 and cme.locator_page("p. 12") == 12
    assert cme.locator_page("§ 4") is None and cme.locator_page("p. 12a") is None
    for indexes in readers(tmp_path, header(DOC), lines):
        found, _ = cme.match_passages(indexes, WORDS, tag=TAG, top=3)
        assert [loc for _, loc in pages(found)] == ["§ 4", "§ 4", "p. 5"]


ROW_DOC = dict(DOC, rows=2)


def row_lines():
    """The tagged document's rows on pages 2 and 3, and passages on pages 2, 3 and 5."""
    return [
        [0, "p. 2", SAME],
        [0, "p. 3", SAME],
        [0, "p. 5", SAME],
        [0, "p. 2", "Flanges: sprockets first.", {"id": "zz:2:1", "page": 2, "number": "1"}],
        [0, "p. 3", "Flanges: sprockets later.", {"id": "zz:3:1", "page": 3, "number": "2"}],
    ]


def test_evidence_match_gives_the_pages_its_rows_left(tmp_path, capsys):
    folder = tmp_path / "work"
    folder.mkdir()
    with open(str(folder / "library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header(ROW_DOC), row_lines()))
    cme.main(
        [
            "evidence-match",
            "--work",
            str(folder),
            "--find",
            "1=flange; sprocket",
            "--tag",
            "1=" + TAG,
            "--top",
            "2",
        ]
    )
    (claim,) = json.loads(capsys.readouterr().out)["claims"]
    assert [r["page"] for r in claim["rows"]] == [2, 3]
    assert [p["locator"] for p in claim["found"]] == ["p. 5", "p. 2"]
    assert list(claim) == ["key", "need", "rows", "found", "searched"]


def test_a_cited_rows_page_gives_its_passages_last(tmp_path, capsys):
    folder = tmp_path / "work"
    folder.mkdir()
    with open(str(folder / "library.jsonl.gz"), "wb") as f:
        f.write(ei.pack(header(ROW_DOC), row_lines()))
    cme.main(
        [
            "evidence-match",
            "--work",
            str(folder),
            "--find",
            "1=glimmered; set",
            "--tag",
            "1=" + TAG,
            "--row",
            "1=zz:2:1",
        ]
    )
    (claim,) = json.loads(capsys.readouterr().out)["claims"]
    assert list(claim)[:3] == ["key", "need", "cited"] and claim["cited"][0]["found"]
    assert [p["locator"] for p in claim["found"]] == ["p. 3", "p. 5", "p. 2"]


# ---------------------------------------------------------------- never later than it stood


def page_of(locator):
    return int(locator.split(" ")[1])


SOURCES = (("personal", (DOC, OTHER)), ("open", (DOC,)))  # the tagged guideline in both


def indexes_of(libraries, locate=lambda loc: loc):
    return [
        cme.LinesIndex(source, header(*docs), [[d, locate(loc), t] for d, loc, t in lines])
        for (source, docs), lines in zip(SOURCES, libraries)
    ]


def before_586(libraries, words, tag, top, rows):
    """The answer's (tag, page) as `evidence-match` gave it before #586: the rows, then at most
    two passages a document of an index, best first. The best-first order is the engine's own,
    read from twin indexes whose locators name no page ("q. N"), so that no page is held back."""
    twins = indexes_of(libraries, lambda loc: "q" + loc[1:])
    found, _ = cme.match_passages(twins, words, tag, top=sum(len(x) for x in libraries))
    out, per_doc = [], {}
    for p in found:
        key = (p["source"], p["tag"])
        if per_doc.get(key, 0) >= 2:
            continue
        per_doc[key] = per_doc.get(key, 0) + 1
        out.append((p["tag"], page_of(p["locator"])))
    return rows + out[:top]


def later_than_before(seed):
    """One random library, the tagged guideline in two indexes: the pages that came back before
    #586 and now come back later or not at all."""
    rng = random.Random(seed)
    vocab = ["flange", "sprocket", "gadget", "quillotine", "zorbulant"]
    libraries = []
    for _, docs in SOURCES:
        lines = []
        for doc in range(len(docs)):
            for _ in range(rng.randint(3, 8)):
                held = rng.sample(vocab, rng.randint(2, 5))
                lines.append([doc, "p. %d" % rng.randint(1, 5), "Of " + " and ".join(held) + "."])
        libraries.append(lines)
    words = rng.sample(vocab, 3)
    tag = rng.choice([TAG, None])
    rows = [(TAG, p) for p in rng.sample(range(1, 6), rng.randint(0, 2))] if tag else []
    top = rng.choice([2, 3])
    old = before_586(libraries, words, tag, top, rows)
    shown = {(cme._tag_key(t), p) for t, p in rows}
    found, _ = cme.match_passages(indexes_of(libraries), words, tag, top, shown=shown)
    new = rows + [(p["tag"], cme.locator_page(p["locator"])) for p in found]
    assert len(new) >= len(old)
    return [w for w in set(old) if w not in new or new.index(w) > old.index(w)]


def test_no_page_comes_back_later_than_before():
    """2,000 random libraries (a page lost to the cap across two indexes shows in a few)."""
    worse = {seed: later_than_before(seed) for seed in range(2000)}
    assert not {seed: pages for seed, pages in worse.items() if pages}


def test_a_page_the_cap_leaves_out_is_not_counted_as_given():
    """The reviewer's case: the guideline in both indexes, no tag. Personal p. 1, p. 2 and p. 5
    hold three keywords, open p. 5 and p. 9 two: personal p. 5 is left out by the cap of two,
    so open p. 5 is the page's passage, not held back behind open p. 9."""
    three, two = "Of flange, sprocket and gadget.", "Of flange and sprocket."
    libraries = [
        [[0, "p. 1", three], [0, "p. 2", three], [0, "p. 5", three]],
        [[0, "p. 5", two], [0, "p. 9", two]],
    ]
    found, _ = cme.match_passages(indexes_of(libraries), ["flange", "sprocket", "gadget"], top=3)
    assert [(p["source"], p["locator"]) for p in found] == [
        ("personal", "p. 1"),
        ("personal", "p. 2"),
        ("open", "p. 5"),
    ]
