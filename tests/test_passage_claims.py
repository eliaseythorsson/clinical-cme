# SPDX-License-Identifier: MIT
"""Issue #442: the passage-claims pass (`passage_claims.py`), the tool that builds each decision
point's input from the owner's library and checks the claims written from it. One test (or more)
per fault the pilot (#435) and batch 2 (#440) found in the inputs. Every text here is generated
in a guideline's shape ("widgets", "sprockets", "gizmos"); none is a guideline's."""

import json
import os
import re

import pytest

from conftest import load_script
from test_evidence import ei

pc = load_script("passage_claims")

pytestmark = pytest.mark.skipif(not ei.has_fts5(), reason="this Python's sqlite3 has no FTS5")

FILLERS = [
    "Ratchet maintenance follows the yearly audit of lever stock and pulley wear.",
    "Pulley wear is graded by the depth of grooves along the outer rim.",
    "Lever stock is ordered in spring after the inventory of the store room.",
    "Spanner storage needs dry shelving away from the boiler and its pipes.",
    "Boiler pipes are lagged with felt before the first frost of the season.",
    "Felt lagging is replaced whenever it shows damp patches or mould.",
    "Store room keys are held by the duty officer and signed out daily.",
    "Duty officers rotate every quarter and hand over a written log.",
]


def filler(n, words=60):
    """A page of generated text on nothing the points ask about, about `words` words."""
    out, k = [], n
    while len(" ".join(out).split()) < words:
        out.append(FILLERS[k % len(FILLERS)])
        k += 3
    return " ".join(out)


def make_library(tmp_path, docs, cards):
    """A library folder as the owner keeps it: each document a text file whose pages are split
    by form feeds (`docs`: [(tag, year, [page text], {page: heading}[, url])]),
    `_index/library.db` with a passage per page under its heading, `_index/cards.jsonl` with
    `cards` ([(point id, decision, tag, [rows])]). A document's record has an https url unless
    a fifth item gives another (None: the library knows none, #509)."""
    folder = tmp_path / "library"
    (folder / "_index").mkdir(parents=True)
    header_docs, lines = [], []
    for n, (tag, year, pages, heads, *url) in enumerate(docs):
        name = tag + ".txt"
        (folder / name).write_text("\f".join(pages) + "\f", encoding="utf-8")
        record = {"tag": tag, "file": name, "year": year, "pages": len(pages)}
        record["url"] = url[0] if url else "https://library.example/" + re.sub(r"\W+", "-", tag)
        header_docs.append(record)
        for p, text in enumerate(pages, 1):
            loc = "p. %d" % p + (" · " + heads[p] if p in heads else "")
            if text.strip():  # a page with no text has no passage, as in the real index
                lines.append([n, loc, text])
    ei.write_db(
        str(folder / "_index" / "library.db"),
        ei.header_of("personal", "2031-01-01", header_docs),
        lines,
    )
    with open(folder / "_index" / "cards.jsonl", "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"v": 2, "kind": "topic_cards"}) + "\n")
        for point, decision, tag, rows in cards:
            sid, n = point.split("#")
            card = {
                "subtopic": sid,
                "point": int(n),
                "decision": decision,
                "tag": tag,
                "rows": rows,
            }
            fh.write(json.dumps(card) + "\n")
    return str(folder)


def row(rid, page, text, number=None):
    return {"id": rid, "page": page, "text": text, "number": number}


def run(tmp_path, docs, cards, point, **kw):
    lib = pc.Library(make_library(tmp_path, docs, cards), ocr=kw.pop("ocr_fn", None))
    out = str(tmp_path / "batch")
    (gaps,) = pc.gather(lib, [point], out, **kw)
    with open(tmp_path / "batch" / "in" / (point + ".txt"), encoding="utf-8") as fh:
        text = fh.read()
    with open(tmp_path / "batch" / "meta.json", encoding="utf-8") as fh:
        meta = json.load(fh)[point]
    return lib, gaps, text, meta


def pages_of(meta, tag):
    return next(d["pages"] for d in meta["docs"] if d["tag"] == tag)


SPROCKET_ROW = "Offer sprocket therapy to adults with widget deficiency."
SPROCKET_BODY = (
    "Sprocket therapy in widget deficiency is given as 5 mg daily for adults, and the dose of "
    "sprocket therapy is halved when kidney function is reduced. "
)


def test_gather_makes_the_readers_folders_inside_the_batch_folder(tmp_path):
    # #515: scripts and temporary files have their place under the batch folder from the start,
    # so no reader reaches for a scratchpad or /tmp outside it.
    ws = ["Title page.", SPROCKET_ROW + " " + filler(1), SPROCKET_BODY + filler(2)]
    run(
        tmp_path,
        [("WS widgets 2031", 2031, ws, {})],
        [
            (
                "WID-01a#1",
                "Sprocket therapy in widget deficiency",
                "WS widgets 2031",
                [row("r1", 2, SPROCKET_ROW)],
            )
        ],
        "WID-01a#1",
    )
    for sub in ("in", "out", "log", "work"):
        assert (tmp_path / "batch" / sub).is_dir(), sub


# ---------------------------------------------------------------- fault 1


def test_every_named_source_is_gathered_and_one_not_in_the_library_is_listed(tmp_path):
    decision = (
        "Sprocket therapy dose in widget deficiency [WS widgets 2031; XY gizmos 2030; Missing 2020]"
    )
    ws = ["Title page."] + [filler(i) for i in range(1, 6)]
    ws[2] = SPROCKET_ROW + " " + filler(2)
    ws[3] = SPROCKET_BODY + filler(3)
    xy = ["Gizmo guideline."] + [filler(i) for i in range(1, 8)]
    xy[5] = (
        "In widget deficiency the sprocket therapy dose is titrated weekly. "
        + SPROCKET_BODY
        + filler(5)
    )
    lib, gaps, text, meta = run(
        tmp_path,
        [("WS widgets 2031", 2031, ws, {}), ("XY gizmos 2030", 2030, xy, {})],
        [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 3, SPROCKET_ROW)])],
        "WID-01a#1",
    )
    # the guideline with no card rows on the point is gathered by the decision's words
    assert [d["tag"] for d in meta["docs"]] == ["WS widgets 2031", "XY gizmos 2030"]
    assert 6 in pages_of(meta, "XY gizmos 2030")
    assert "==== GUIDELINE XY gizmos 2030" in text
    assert gaps["no_card_rows"] == ["XY gizmos 2030"]
    # the named source the library lacks is listed by name, never dropped in silence
    assert gaps["missing_sources"] == ["Missing 2020"]
    assert "named source not in the library: Missing 2020" in text


# ---------------------------------------------------------------- fault 2


def test_a_source_that_gives_only_its_card_rows_and_glossary_is_flagged(tmp_path):
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031]"
    ws = ["Title page."] + [filler(i) for i in range(1, 7)]
    ws[2] = SPROCKET_ROW + " " + filler(2)
    ws[4] = (
        "Terms used in this guideline\nSprocket therapy: a widget treatment. Widget deficiency: a lack. "
        + filler(4)
    )
    cards = [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 3, SPROCKET_ROW)])]
    _, gaps, _, _ = run(tmp_path, [("WS widgets 2031", 2031, ws, {})], cards, "WID-01a#1")
    assert gaps["no_body"] == ["WS widgets 2031"]
    # with a page of body text on the decision, it is not
    ws[6] = SPROCKET_BODY * 4 + filler(6)
    _, gaps, _, meta = run(
        tmp_path / "again", [("WS widgets 2031", 2031, ws, {})], cards, "WID-01a#1"
    )
    assert gaps["no_body"] == [] and 7 in pages_of(meta, "WS widgets 2031")


# ---------------------------------------------------------------- fault 3


def nice_pages():
    pages = ["Title page."] + [filler(i, 120) for i in range(1, 30)]
    pages[4] = "1.2.1 " + SPROCKET_ROW + " [2031]\n" + filler(4)
    pages[19] = "Rationale and impact\nWhy the committee made the recommendations\n" + filler(19)
    pages[22] = "Recommendations 1.1.1 to 1.1.4\n" + filler(22)
    pages[25] = (
        "Gizmo checks\nRecommendations 1.2.1 to 1.2.3\nWhy the committee made the recommendations\n"
        + filler(25)
    )
    return pages


def test_the_rationale_a_nice_guideline_keeps_at_its_end_is_gathered_by_the_number(tmp_path):
    decision = "Whether sprocket therapy suits widget deficiency [NICE NG999 2031]"
    cards = [("WID-01a#1", decision, "NICE NG999 2031", [row("r1", 5, SPROCKET_ROW, "1.2.1")])]
    _, gaps, text, meta = run(
        tmp_path, [("NICE NG999 2031", 2031, nice_pages(), {})], cards, "WID-01a#1"
    )
    pages = pages_of(meta, "NICE NG999 2031")
    assert 26 in pages and 27 in pages  # the linked rationale and the page it runs on to
    assert 23 not in pages  # another recommendation's rationale
    assert "---- PDF p. 26 | why: rationale for 1.2.1" in text
    assert gaps["cut_pages"] == []


def test_a_recommendation_number_is_inside_a_range_of_the_same_depth():
    assert pc.in_range("1.2.2", "1.2.1", "1.2.3") and pc.in_range("1.2.1", "1.2.1")
    assert not pc.in_range("1.2.4", "1.2.1", "1.2.3") and not pc.in_range("1.2", "1.2.1", "1.2.3")
    assert not pc.in_range("1.12.1", "1.1.1", "1.1.9")


# ---------------------------------------------------------------- fault 4


def step_down_doc():
    pages = ["Title page."] + [filler(i, 150) for i in range(1, 40)]
    heads = {p: "5 Widget imaging" for p in range(8, 13)}
    pages[9] = "Widget echo imaging should be repeated before discharge. " + filler(9, 150)
    # the oral step-down criteria stand in a figure, far from the card row
    pages[33] = (
        "Figure 7 Criteria for oral step-down: stable widget counts, no abscess, oral route. "
        + filler(33, 40)
    )
    pages[34] = "Figure 7 (continued): widget counts stable for 10 days. " + filler(34, 40)
    # a table of contents names the same words, and is no discussion of them
    pages[2] = "\n".join(
        "%d Oral step-down and widget part %d ........ %d" % (k, k, 3 * k) for k in range(1, 14)
    )
    return pages, heads


def test_the_card_rows_whole_section_and_a_far_page_that_matches_the_decision_are_gathered(
    tmp_path,
):
    pages, heads = step_down_doc()
    decision = "Criteria for oral step-down [ESC widgets 2031]"
    cards = [
        (
            "WID-02a#1",
            decision,
            "ESC widgets 2031",
            [row("r1", 10, "Widget echo imaging is recommended.")],
        )
    ]
    _, gaps, _, meta = run(tmp_path, [("ESC widgets 2031", 2031, pages, heads)], cards, "WID-02a#1")
    got = pages_of(meta, "ESC widgets 2031")
    assert set(range(8, 13)) <= set(got)  # the whole section, not a window ranked by words
    assert 34 in got and 35 in got  # the figure's page and the page it runs on to
    assert 3 not in got  # the contents
    assert gaps["uncovered_parts"] == [] and gaps["cut_pages"] == []


def test_the_pages_the_word_cap_cuts_are_reported_and_the_card_row_is_never_cut(tmp_path):
    pages, heads = step_down_doc()
    decision = "Criteria for oral step-down [ESC widgets 2031]"
    cards = [
        (
            "WID-02a#1",
            decision,
            "ESC widgets 2031",
            [row("r1", 10, "Widget echo imaging is recommended.")],
        )
    ]
    _, gaps, text, meta = run(
        tmp_path, [("ESC widgets 2031", 2031, pages, heads)], cards, "WID-02a#1", cap=200
    )
    got = pages_of(meta, "ESC widgets 2031")
    assert 10 in got
    cut = {e["page"] for e in gaps["cut_pages"]}
    assert cut and not cut & set(got) and 10 not in cut
    assert "pages left out by the word cap" in text


# ---------------------------------------------------------------- fault 5


def test_a_page_with_no_text_layer_is_flagged_and_read_by_ocr_when_asked(tmp_path):
    decision = "Who gets primary sprocket prophylaxis [AB widgets 2031]"
    pages = ["Title page."] + [filler(i) for i in range(1, 8)]
    pages[4] = "  \n 19 \n"  # a scanned page: pdftotext gives nothing but its number
    cards = [
        ("WID-03a#4", decision, "AB widgets 2031", [row("r1", 5, "Give sprocket prophylaxis.")])
    ]
    docs = [("AB widgets 2031", 2031, pages, {})]
    _, gaps, _, _ = run(tmp_path, docs, cards, "WID-03a#4")
    assert [(e["page"], e["ocr"]) for e in gaps["empty_pages"]] == [(5, "not run")]
    read = "Primary sprocket prophylaxis is given to widget carriers with low counts. " * 4
    _, gaps, text, _ = run(
        tmp_path / "ocr", docs, cards, "WID-03a#4", ocr=True, ocr_fn=lambda path, page: read
    )
    assert [(e["page"], e["ocr"]) for e in gaps["empty_pages"]] == [(5, "done")]
    assert "[text read by OCR from the page image]" in text and read.strip() in text


# ---------------------------------------------------------------- fault 6


def test_a_two_part_decision_is_split_and_a_short_lead_stays_with_its_part():
    two = pc.decision_parts(
        "Whether repeat widget cultures and a gizmo consultation are required [X 2031]"
    )
    assert two == ["Whether repeat widget cultures", "a gizmo consultation are required"]
    assert (
        len(
            pc.decision_parts("Timing and need of follow-up flange imaging after recovery [X 2031]")
        )
        == 1
    )
    assert (
        len(
            pc.decision_parts(
                "Whether the widget count means sprocket failure, and the gizmo dose [X]"
            )
        )
        == 2
    )


def test_each_part_of_the_decision_is_gathered_and_a_part_no_page_holds_is_flagged(tmp_path):
    decision = (
        "Whether repeat widget cultures and a gizmo consultation are required [AB widgets 2031]"
    )
    pages = ["Title page."] + [filler(i, 120) for i in range(1, 30)]
    pages[9] = "Repeat widget cultures are drawn every two days until clear. " + filler(9)
    pages[24] = "A gizmo consultation within 48 hours lowers widget mortality. " + filler(24)
    cards = [("WID-05a#4", decision, "AB widgets 2031", [row("r1", 10, "Repeat widget cultures.")])]
    _, gaps, _, meta = run(tmp_path, [("AB widgets 2031", 2031, pages, {})], cards, "WID-05a#4")
    assert 25 in pages_of(meta, "AB widgets 2031") and gaps["uncovered_parts"] == []
    pages[24] = filler(24, 120)
    _, gaps, text, _ = run(
        tmp_path / "b", [("AB widgets 2031", 2031, pages, {})], cards, "WID-05a#4"
    )
    assert gaps["uncovered_parts"] == ["a gizmo consultation are required"]
    assert "no page found for this part of the decision" in text
    # a reference list in the card row's section that names the part's words does not cover it
    pages[10] = "References\n" + "Widget A, et al. Gizmo consultation and widgets. doi 10.1/x\n" * 9
    heads = {10: "4 Widget cultures", 11: "4 Widget cultures"}
    _, gaps, _, meta = run(
        tmp_path / "c", [("AB widgets 2031", 2031, pages, heads)], cards, "WID-05a#4"
    )
    assert 11 in pages_of(meta, "AB widgets 2031")
    assert gaps["uncovered_parts"] == ["a gizmo consultation are required"]


def part_doc(line, every="", n=30):
    """A document of `n` pages, `every` at the head of each, `line` on page 16; and its card."""
    pages = ["Title page."] + [every + filler(i, 120) for i in range(1, n)]
    pages[15] = every + line + " " + filler(15)
    return [("AB widgets 2031", 2031, pages, {})]


def part_cards(decision):
    return [("WID-06a#1", decision, "AB widgets 2031", [row("r1", 3, "Lever stock.")])]


def test_a_word_the_source_does_not_use_is_not_asked_of_its_pages(tmp_path):
    # #512: the decision says "counsel", the document never does; "widget" is on every page, so
    # it was not weighed, and the part needed two words of which one was on no page at all.
    decision = "How to counsel on widget hazard, and the gizmo dose [AB widgets 2031]"
    docs = part_doc(
        "Discuss the widget hazard with each carrier. The gizmo dose is 5 mg.", "Widget care. "
    )
    _, gaps, text, meta = run(tmp_path, docs, part_cards(decision), "WID-06a#1")
    assert gaps["uncovered_parts"] == [] and gaps["weak_parts"] == []
    assert 16 in pages_of(meta, "AB widgets 2031")
    assert "PDF p. 16 | why: part 1 words" in text and "no page found" not in text


def test_a_part_on_the_documents_own_subject_is_matched_by_its_common_words(tmp_path):
    # #512: "widget" and "dose" are on most pages (the guideline is about them) and "ceiling"
    # on none: the part was left with the one word no page holds.
    decision = "Widget dose ceiling, and the sprocket target [AB widgets 2031]"
    docs = part_doc("The sprocket target is 10 units.", "Widget dose notes. ")
    _, gaps, _, _ = run(tmp_path, docs, part_cards(decision), "WID-06a#1")
    assert gaps["uncovered_parts"] == [] and gaps["weak_parts"] == []


def test_a_part_matched_by_its_one_word_in_the_source_is_listed_apart(tmp_path):
    decision = "Flange cover beforehand, and the gizmo dose [AB widgets 2031]"
    docs = part_doc("A flange is fitted on day two. The gizmo dose is 5 mg.")
    _, gaps, text, _ = run(tmp_path, docs, part_cards(decision), "WID-06a#1")
    assert gaps["uncovered_parts"] == []
    assert gaps["weak_parts"] == [
        {"part": "Flange cover beforehand", "source lacks": ["beforehand", "cover"]}
    ]
    # for the reviewer of the gaps report, not for the reader
    assert "no page found" not in text and "one word" not in text
    assert "part matched by one word only" in pc.gaps_markdown([gaps])
    # none of its words in the source: no page can match it, and the report says which words
    docs = part_doc("The gizmo dose is 5 mg.")
    _, gaps, text, _ = run(tmp_path / "b", docs, part_cards(decision), "WID-06a#1")
    assert gaps["uncovered_parts"] == ["Flange cover beforehand"] and gaps["weak_parts"] == []
    assert gaps["lacking_words"] == [
        {"part": "Flange cover beforehand", "words": ["beforehand", "cover", "flange"]}
    ]
    assert "no page found for this part of the decision: Flange cover beforehand" in text


def test_a_short_word_in_capitals_is_found_on_the_page(tmp_path):
    # #512: the decision's words keep "CT"; the page's stems dropped every word under three
    # letters, so a part that asks about CT could never match
    decision = "Whether a CT scan, and the gizmo dose [AB widgets 2031]"
    docs = part_doc("A CT scan of the widget is taken on day two. The gizmo dose is 5 mg.")
    _, gaps, _, _ = run(tmp_path, docs, part_cards(decision), "WID-06a#1")
    assert gaps["uncovered_parts"] == [] and gaps["weak_parts"] == []
    assert "ct" in pc.page_terms("A CT scan") and "ct" not in pc.page_terms("the octet")
    assert "of" not in pc.page_terms("depth of grooves")


def test_weighed_words_are_the_rare_ones_the_document_holds():
    terms = {"a": "alpha", "b": "beta", "c": "gamma", "d": "delta", "e": "epsilon"}
    df = {"a": 0, "b": 3, "c": 4, "d": 90, "e": 60}
    get = pc.collections.Counter(df)
    assert pc.weighed_terms(terms, get, 100) == (["b", "c"], ["alpha"])
    # one rare word left: the two least common of the document's own words join it
    get = pc.collections.Counter({"a": 0, "b": 3, "c": 70, "d": 90, "e": 60})
    assert pc.weighed_terms(terms, get, 100) == (["b", "e", "c"], ["alpha"])
    get = pc.collections.Counter({"d": 90})
    assert pc.weighed_terms(terms, get, 100) == (["d"], ["alpha", "beta", "epsilon", "gamma"])


def test_a_gaps_json_from_before_the_weak_parts_kind_still_makes_a_report():
    old = {k: [] for k, _ in pc.GAP_KINDS if k not in ("weak_parts", "lacking_words")}
    old.update(point="WID-01a#1", parts=2, uncovered_parts=["the gizmo dose"])
    md = pc.gaps_markdown([old])
    assert "part of the decision no page matches: the gizmo dose" in md
    assert "| part matched by one word only (its other words are not in the source) | 0 | 0 |" in md


# ---------------------------------------------------------------- fault 7


def test_statements_carried_over_from_an_earlier_edition_are_flagged(tmp_path):
    decision = "Whether sprocket therapy suits widget deficiency [NICE NG999 2031]"
    pages = nice_pages()
    pages[5] = (
        "This statement on sprocket therapy was carried over, see the 2019 widget guideline for rationale. "
        + filler(5)
    )
    rows = [
        row("r1", 5, SPROCKET_ROW, "1.2.1"),
        row("r2", 5, "Offer widget sprocket review yearly [2019].", "1.2.2"),
    ]
    cards = [("WID-01a#1", decision, "NICE NG999 2031", rows)]
    _, gaps, text, _ = run(tmp_path, [("NICE NG999 2031", 2031, pages, {})], cards, "WID-01a#1")
    assert {"tag": "NICE NG999 2031", "page": 6} in gaps["carried_over"]
    assert {"tag": "NICE NG999 2031", "row": "r2"} in gaps["carried_over"]
    assert "NOTE: carried over from an earlier edition" in text


# ---------------------------------------------------------------- fault 8


def claim(point, statement, page, src, url, kind="dose"):
    return {
        "id": pc.claim_id(point, statement),
        "point": point,
        "statement": statement,
        "kind": kind,
        "tier": 1,
        "source": src,
        "url": url,
        "locator": "p. %d" % page,
        "standing": "checked",
        "origin": "library",
        "checked": "2031-01-02",
    }


def test_the_copy_test_reads_every_page_of_the_source_not_only_the_points_input(tmp_path):
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031]"
    ws = ["Title page."] + [filler(i, 120) for i in range(1, 30)]
    ws[2] = SPROCKET_ROW + " " + filler(2)
    ws[3] = SPROCKET_BODY + filler(3)
    far = "Gizmo levels in the store are counted twice a year by the warden on duty."
    ws[27] = far + " " + filler(27)
    cards = [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 3, SPROCKET_ROW)])]
    lib, _, text, meta = run(tmp_path, [("WS widgets 2031", 2031, ws, {})], cards, "WID-01a#1")
    assert 28 not in pages_of(meta, "WS widgets 2031")
    src, url = meta["docs"][0]["source"], meta["docs"][0]["url"]
    p = "WID-01a#1"
    claims = [
        claim(p, "Adults lacking widgets take 5 mg of sprocket therapy each day.", 4, src, url),
        claim(
            p, "The warden counts store gizmo levels twice a year.", 28, src, url, "epidemiology"
        ),
        claim(p, far, 28, src, url, "epidemiology"),  # copied from a page outside the input
        claim(
            p, "A made-up figure on a page the source does not have.", 99, src, url, "epidemiology"
        ),
    ]
    got = {cid: (f, n) for cid, f, n in pc.copytest_point(lib, p, meta, text, claims, "2031-01-02")}
    ok, outside, copied, beyond = (got[c["id"]] for c in claims)
    assert ok == ([], [])
    assert outside[0] == [] and "outside the input" in outside[1][0]  # filed where it belongs
    assert any("eight-word overlap" in f for f in copied[0])
    assert any("not a page of the source" in f for f in beyond[0])


def test_the_copy_test_checks_the_fields_and_the_id(tmp_path):
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031]"
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    cards = [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])]
    lib, _, text, meta = run(tmp_path, [("WS widgets 2031", 2031, ws, {})], cards, "WID-01a#1")
    c = claim(
        "WID-01a#1",
        "Sprockets are halved in poor kidneys.",
        3,
        meta["docs"][0]["source"],
        "https://x.example",
    )
    c["id"] = "pas-0000"
    ((_, faults, _),) = pc.copytest_point(lib, "WID-01a#1", meta, text, [c])
    assert any(f.startswith("id should be") for f in faults) and any(
        f.startswith("url must be") for f in faults
    )


def two_point_batch(tmp_path):
    """A library of one guideline with two points gathered, and one good claim for the first."""
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    cards = [
        ("WID-01a#1", "Sprocket therapy dose in widget deficiency [WS widgets 2031]",
         "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)]),
        ("WID-01a#2", "Sprocket therapy in poor kidney function [WS widgets 2031]",
         "WS widgets 2031", [row("r2", 2, SPROCKET_ROW)]),
    ]  # fmt: skip
    folder = make_library(tmp_path, [("WS widgets 2031", 2031, ws, {})], cards)
    batch = tmp_path / "batch"
    pc.gather(pc.Library(folder), ["WID-01a#1", "WID-01a#2"], str(batch))
    meta = json.loads((batch / "meta.json").read_text(encoding="utf-8"))["WID-01a#1"]
    c = claim(
        "WID-01a#1",
        "Adults lacking widgets take 5 mg of sprocket therapy each day.",
        3,
        meta["docs"][0]["source"],
        meta["docs"][0]["url"],
    )
    (batch / "out").mkdir(exist_ok=True)
    (batch / "out" / "WID-01a#1.jsonl").write_text(json.dumps(c) + "\n", encoding="utf-8")
    return folder, batch


def test_copytest_takes_a_comma_list_and_never_passes_a_run_that_tested_nothing(tmp_path, capsys):
    # #510: `--points A,B` was read as one id with no claims file, and the run printed
    # "0 claims, 0 failing" with exit 0, which reads as a pass.
    folder, batch = two_point_batch(tmp_path)
    ct = ["copytest", folder, str(batch)]

    def last_line(args):
        code = pc.main(ct + args)
        return code, capsys.readouterr().out.strip().splitlines()[-1]

    assert last_line(["--points", "WID-01a#1"]) == (0, "1 claims, 0 failing")
    # a named point with no claims fails, whether the ids come as a comma list, spaced or repeated
    for args in (
        ["--points", "WID-01a#1,WID-01a#2"],
        ["--points", "WID-01a#1", "WID-01a#2"],
        ["--points", "WID-01a#1", "--points", "WID-01a#2"],
    ):
        code, line = last_line(args)
        assert code == 1 and line == "1 claims, 1 failing; 1 points with no claims: WID-01a#2"
    # an empty claims file is no claims either
    (batch / "out" / "WID-01a#2.jsonl").write_text("", encoding="utf-8")
    code, line = last_line(["--points", "WID-01a#2"])
    assert code == 1 and "nothing was tested" in line and "0 failing" not in line
    # the whole batch: a point without claims is only listed (report names it); 1 claim passes
    assert last_line([]) == (0, "1 claims, 0 failing; 1 points with no claims: WID-01a#2")
    # an id that is not in the batch, and a folder that is not a batch, are refused
    code, line = last_line(["--points", "WID-01a#1,WID-01a#9"])
    assert code == 2 and "WID-01a#9" in line and "nothing was tested" in line
    assert pc.main(["copytest", folder, str(tmp_path)]) == 2
    assert "nothing was tested" in capsys.readouterr().out
    # no claim in the whole batch: a fail, never "0 claims, 0 failing"
    os.remove(batch / "out" / "WID-01a#1.jsonl")
    code, line = last_line([])
    assert code == 1 and "nothing was tested" in line


def test_point_ids_split_on_commas_and_spaces(tmp_path):
    assert pc.point_ids(None) == []
    assert pc.point_ids(["A#1,B#2", " C#3 ", "D#4, E#5,"]) == ["A#1", "B#2", "C#3", "D#4", "E#5"]
    # gather reads the same lists
    folder, _ = two_point_batch(tmp_path)
    out = tmp_path / "again"
    args = ["gather", folder, "unused.json", "--out", str(out), "--points", "WID-01a#1,WID-01a#2"]
    assert pc.main(args) == 0
    assert sorted(os.listdir(out / "in")) == ["WID-01a#1.txt", "WID-01a#2.txt"]


# ---------------------------------------------------------------- fault 9


def test_duplicates_are_found_across_the_whole_batch_and_against_the_bank():
    src = {"title": "WS widgets 2031", "body": "WS", "year": 2031}
    other = {"title": "XY gizmos 2030", "body": "XY", "year": 2030}
    a = claim(
        "WID-01a#1", "Adults lacking widgets take 5 mg of sprocket therapy daily.", 4, src, "u1"
    )
    b = claim(
        "WID-02b#3", "Adults lacking widgets take 5 mg of sprocket therapy each day.", 9, src, "u1"
    )
    c = claim("WID-03a#1", "Gizmo levels are counted twice a year by the warden.", 2, other, "u2")
    bank = [claim("WID-09a#1", "Twice a year the warden has gizmo levels counted.", 2, other, "u2")]
    bank[0]["id"] = "bank-1"
    d = claim(
        "WID-04a#1", "Adults lacking widgets take 5 mg of sprocket therapy daily.", 4, other, "u2"
    )
    found = pc.find_dups([a, b, c, d], bank)
    pairs = {(x[2]["id"], x[3]["id"]): (x[1], x[4]) for x in found}
    assert pairs[(a["id"], b["id"])] == ("DUP", "other point")  # two readers, one fact
    assert pairs[(c["id"], "bank-1")][0] == "DUP"
    # the same words from another guideline are another claim
    assert (a["id"], d["id"]) not in pairs and (d["id"], a["id"]) not in pairs


# ---------------------------------------------------------------- fault 10 and select


def test_the_report_names_the_points_over_the_cap(tmp_path):
    folder = tmp_path / "batch"
    (folder / "out").mkdir(parents=True)
    src = {"title": "WS widgets 2031", "body": "WS", "year": 2031}
    for point, n in (("WID-01a#1", 11), ("WID-01a#2", 1), ("WID-01a#3", 4)):
        with open(folder / "out" / (point + ".jsonl"), "w", encoding="utf-8") as fh:
            for k in range(n):
                fh.write(json.dumps(claim(point, "Widget fact number %d." % k, 2, src, "u")) + "\n")
    meta = {p: {"docs": []} for p in ("WID-01a#1", "WID-01a#2", "WID-01a#3", "WID-01a#4")}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    rep = pc.report(str(folder))
    assert rep["over_cap"] == ["WID-01a#1"] and rep["under_two"] == ["WID-01a#2"]
    assert rep["no_claims_file"] == ["WID-01a#4"] and rep["claims"] == 16
    assert pc.main(["report", str(folder)]) == 1


def test_select_skips_points_with_passage_claims_and_takes_the_preferred_domains_first():
    points = {
        p: "x"
        for p in ("ID-01a#1", "ID-01a#2", "PULM-01a#1", "CARD-01a#1", "CARD-01a#2", "GI-01a#1")
    }
    bank = [{"id": "pas-1", "point": "ID-01a#1"}, {"id": "lib-1", "point": "ID-01a#2"}]
    got = pc.select(points, bank, 3, prefer={"ID", "PULM"}, exclude={"GI-01a#1"})
    assert "ID-01a#1" not in got and {"ID-01a#2", "PULM-01a#1"} <= set(got) and len(got) == 3
    assert "GI-01a#1" not in pc.select(points, bank, 9, exclude={"GI-01a#1"})


def test_nothing_the_tool_prints_for_gather_holds_the_pages_wording(tmp_path, capsys):
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031]"
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    folder = make_library(
        tmp_path,
        [("WS widgets 2031", 2031, ws, {})],
        [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])],
    )
    points = tmp_path / "points.json"
    points.write_text(json.dumps(["WID-01a#1"]), encoding="utf-8")
    assert pc.main(["gather", folder, str(points), "--out", str(tmp_path / "b")]) == 0
    printed = capsys.readouterr().out
    # the inputs hold guideline text: gather refuses a folder inside the repository
    inside = os.path.join(os.path.dirname(pc.__file__), "_passage_test_never_written")
    assert pc.main(["gather", folder, str(points), "--out", inside]) == 2
    assert not os.path.exists(inside)
    capsys.readouterr()
    md = (tmp_path / "b" / "gaps.md").read_text(encoding="utf-8")
    for text in (SPROCKET_ROW, SPROCKET_BODY.strip(), FILLERS[0]):
        assert text not in printed and text not in md


def test_the_source_is_the_banks_by_tag_or_by_url_and_else_derived_with_the_owners_url():
    bank_src = {"title": "2031 WS Guidelines on widgets", "body": "WS", "year": 2031}
    bank = [claim("WID-09a#1", "A widget fact.", 2, bank_src, "https://doi.org/10.9999/ws.1")]
    doc = {"year": 2031}
    first = "Widget guideline. doi: 10.9999/ws.1 Published 2031."
    # the bank files this guideline under another title, by the same DOI
    assert pc.source_for(["WS widgets 2031"], doc, bank, None, first) == (
        bank_src,
        "https://doi.org/10.9999/ws.1",
        False,
    )
    src, url, derived = pc.source_for(
        ["AB/CD widgets 2031"],
        doc,
        bank,
        {"AB/CD widgets 2031": {"url": "https://ab.example/w", "body": "AB"}},
    )
    assert derived and url == "https://ab.example/w"
    assert src == {"title": "AB/CD widgets 2031", "body": "AB", "year": 2031}


def test_a_source_with_no_https_url_is_a_gap_before_any_reader_and_a_copytest_fault(tmp_path):
    # #509: a derived source with no url gave claims that copytest passed and the bank's
    # check.py refused, found only after the readers had written them
    p = "WID-01a#1"
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031]"
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    cards = [(p, decision, "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])]
    for url in (None, "http://ws.example/widgets"):  # none, or one the bank refuses
        folder = make_library(
            tmp_path / str(bool(url)), [("WS widgets 2031", 2031, ws, {}, url)], cards
        )
        batch = tmp_path / str(bool(url)) / "batch"
        lib = pc.Library(folder)
        (gaps,) = pc.gather(lib, [p], str(batch))
        assert gaps["no_url"] == ["WS widgets 2031"]
        text = (batch / "in" / (p + ".txt")).read_text(encoding="utf-8")
        assert "WS widgets 2031: no https url for claims" in text.split("==== GUIDELINE")[0]
        assert "source with no https url for claims" in (batch / "gaps.md").read_text("utf-8")
        meta = json.loads((batch / "meta.json").read_text(encoding="utf-8"))[p]
        good = "Adults lacking widgets take 5 mg of sprocket therapy each day."
        c = claim(p, good, 3, meta["docs"][0]["source"], meta["docs"][0]["url"])
        ((_, faults, _),) = pc.copytest_point(lib, p, meta, text, [c])
        assert any("no https url for claims" in f for f in faults)
    # the session gives the url and gathers the point again: input, meta and copytest agree
    urls = tmp_path / "urls.json"
    urls.write_text(json.dumps({"WS widgets 2031": "https://ws.example/widgets"}), "utf-8")
    assert (
        pc.main(["gather", folder, "[]", "--out", str(batch), "--points", p, "--urls", str(urls)])
        == 0
    )
    (gaps,) = json.loads((batch / "gaps.json").read_text(encoding="utf-8"))
    assert gaps["no_url"] == []
    text = (batch / "in" / (p + ".txt")).read_text(encoding="utf-8")
    assert "URL FOR CLAIMS: https://ws.example/widgets" in text
    meta = json.loads((batch / "meta.json").read_text(encoding="utf-8"))[p]
    c = claim(p, good, 3, meta["docs"][0]["source"], "https://ws.example/widgets")
    assert pc.copytest_point(lib, p, meta, text, [c]) == [(c["id"], [], [])]
    # once that claim is in the bank, a later week finds the url there with no urls.json
    (gaps,) = pc.gather(lib, [p], str(tmp_path / "later"), [c])
    assert gaps["no_url"] == [] and gaps["derived_sources"] == []


def test_a_gaps_json_from_before_the_no_url_kind_still_makes_a_report(tmp_path):
    old = {k: [] for k, _ in pc.GAP_KINDS if k != "no_url"}
    old.update(point="WID-01a#1", parts=1, missing_sources=["XY gizmos 2030"])
    md = pc.gaps_markdown([old])
    assert (
        "| source with no https url for claims (give it in urls.json, gather again) | 0 | 0 |" in md
    )
    assert "named source not in the library: XY gizmos 2030" in md


# ---------------------------------------------------------------- claims filed under a sibling


def neighbour(point, statement, page, src, url, kind="dose"):
    """A claim for `point` written from another point's pages (#514)."""
    return dict(
        claim(point, statement, page, src, url, kind),
        id=pc.claim_id(point, statement, neighbour=True),
    )


def test_a_fact_for_a_neighbouring_point_is_written_as_its_claim_and_not_lost(tmp_path):
    # #514: the reader left such a fact out and named its page in a log that the run removed.
    # Now it is a claim of the neighbour, written from the pages it was found on.
    decisions = {
        "WID-01a#1": "Sprocket therapy dose in widget deficiency [WS widgets 2031]",
        "WID-01a#2": "Whether flange imaging is repeated after gizmo surgery [WS widgets 2031]",
        "WID-01a#3": "Zebra stripes in the paddock [AB zebras 2031]",
        "WID-09z#1": "Lighthouse lamps on the northern rocks [WS widgets 2031]",
    }
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    folder = make_library(
        tmp_path,
        [("WS widgets 2031", 2031, ws, {})],
        [("WID-01a#1", decisions["WID-01a#1"], "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])],
    )
    out = tmp_path / "batch"
    lib = pc.Library(folder)
    pc.gather(lib, ["WID-01a#1"], str(out), decisions=decisions)
    text = (out / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))["WID-01a#1"]
    assert "is written as a claim of that point, at most 3" in text and "ROOM:" not in text
    src, url = meta["docs"][0]["source"], meta["docs"][0]["url"]
    p, q = "WID-01a#1", "WID-01a#2"
    flange = "Flange imaging is done again two days after gizmo surgery."
    good = neighbour(q, flange, 3, src, url, "recommendation")
    assert good["id"].startswith("nbr-") and good["id"][4:] == pc.claim_id(q, flange)[4:]
    claims = [
        claim(p, "Adults lacking widgets take 5 mg of sprocket therapy each day.", 3, src, url),
        good,
        claim(q, "Flanges are imaged with the gizmo in place.", 3, src, url),  # a `pas-` id
        neighbour("WID-01a#3", "Zebras keep their stripes all year.", 3, src, url, "mechanism"),
        neighbour("WID-09z#1", "The lamps are lit at dusk.", 3, src, url, "mechanism"),
    ]
    got = [f for _, f, _ in pc.copytest_point(lib, p, meta, text, claims, "2031-01-02")]
    assert got[0] == [] and got[1] == []
    assert got[2] == ["id should be " + pc.claim_id(q, claims[2]["statement"], neighbour=True)]
    # a claim is filed only under a point that names its guideline
    assert any("WID-01a#3 does not name this guideline" in f for f in got[3])
    # not a point the input lists: the id of an own claim is asked for, and the point refused
    assert any(f.startswith("point must be WID-01a#1, or a neighbouring point") for f in got[4])
    many = [neighbour(q, "Flange fact number %d." % k, 3, src, url, "mechanism") for k in range(4)]
    faults = [f for _, f, _ in pc.copytest_point(lib, p, meta, text, many)]
    assert faults[:3] == [[], [], []] and "more than 3 claims" in faults[3][0]

    # the report counts it under the point it names, and it never passes for a claim of its file
    (out / "out").mkdir(exist_ok=True)
    (out / "log").mkdir(exist_ok=True)
    (out / "out" / (p + ".jsonl")).write_text(
        "".join(json.dumps(c) + "\n" for c in claims[:2]), encoding="utf-8"
    )
    (out / "log" / (p + ".txt")).write_text("t0\nt1\n2 (1 for WID-01a#2)\n", encoding="utf-8")
    (out / "log" / "WID-01a#2.txt").write_text("t0\nt1\n4\n", encoding="utf-8")
    rep = pc.report(str(out))
    assert rep["claims"] == 2 and rep["per_point"] == {p: 1} and rep["under_two"] == [p]
    assert rep["neighbour"] == [{"id": good["id"], "from": p, "point": q}]
    assert rep["misfiled"] == [] and rep["over_cap"] == []
    assert rep["log_notes"] == {p: "2 (1 for WID-01a#2)"}  # a bare count is no note
    # the neighbour already holds ten passage claims in the bank: one more is over the cap
    bank = [claim(q, "Flange fact number %d." % k, 3, src, url) for k in range(10)]
    assert pc.report(str(out), bank=bank)["over_cap"] == [q]
    assert pc.report(str(out), bank=bank[:9] + [dict(good)])["over_cap"] == []

    # in the bank, it does not pass for the neighbour's own pass, and that pass is told the room
    assert pc.select(decisions, [good], 9) == sorted(decisions)
    assert q not in pc.select(decisions, [bank[0]], 9)
    pc.gather(lib, [q], str(out), claims=[good], decisions=decisions)
    text = (out / "in" / (q + ".txt")).read_text(encoding="utf-8")
    assert "ROOM: the bank already holds 1 passage claim(s)" in text and "at most 9 here" in text
    assert flange in text  # among the bank's claims of the point, not to be written again


def test_the_input_lists_the_neighbouring_points_and_the_report_flags_a_misfiled_claim(tmp_path):
    decisions = {
        "WID-01a#1": "Sprocket therapy dose in widget deficiency [WS widgets 2031]",
        "WID-01a#2": "Whether flange imaging is repeated after gizmo surgery [WS widgets 2031]",
        "WID-07c#1": "How long sprocket therapy runs in widget deficiency [AB widgets 2031]",
        "WID-08a#1": "Zebra stripes in the paddock [WS widgets 2031]",
    }
    ws = ["Title page.", SPROCKET_ROW + " " + filler(2), SPROCKET_BODY + filler(3), filler(4)]
    folder = make_library(
        tmp_path,
        [("WS widgets 2031", 2031, ws, {})],
        [("WID-01a#1", decisions["WID-01a#1"], "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])],
    )
    out = tmp_path / "batch"
    pc.gather(pc.Library(folder), ["WID-01a#1"], str(out), decisions=decisions)
    text = (out / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))["WID-01a#1"]
    # its sub-topic's other point, and a point elsewhere that asks about the same thing
    assert sorted(meta["neighbours"]) == ["WID-01a#2", "WID-07c#1"]
    assert "OTHER DECISION POINTS NEAR THIS ONE" in text and "- WID-01a#2: Whether flange" in text
    src, url = meta["docs"][0]["source"], meta["docs"][0]["url"]
    (out / "out").mkdir(exist_ok=True)
    claims = [
        claim(
            "WID-01a#1", "Adults lacking widgets take 5 mg of sprocket therapy daily.", 3, src, url
        ),
        claim(
            "WID-01a#1", "Flange imaging is done again two days after gizmo surgery.", 3, src, url
        ),
        # closer in words to WID-07c#1, but that point does not name this claim's guideline
        claim("WID-01a#1", "Sprocket therapy runs six weeks in widget deficiency.", 3, src, url),
    ]
    with open(out / "out" / "WID-01a#1.jsonl", "w", encoding="utf-8") as fh:
        fh.write("\n".join(json.dumps(c) for c in claims) + "\n")
    rep = pc.report(str(out))
    assert rep["misfiled"] == [{"id": claims[1]["id"], "point": "WID-01a#1", "better": "WID-01a#2"}]


def misfiled_batch(tmp_path, decisions, claims):
    """A batch folder with the given decisions' points (each the others' neighbour) and claims."""
    out = tmp_path / "batch"
    (out / "out").mkdir(parents=True)
    meta = {
        p: {
            "point": p,
            "decision": d,
            "docs": [],
            "neighbours": {q: e for q, e in decisions.items() if q != p},
        }
        for p, d in decisions.items()
    }
    (out / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    for p in decisions:
        mine = [c for c in claims if c["point"] == p]
        if mine:
            (out / "out" / (p + ".jsonl")).write_text(
                "".join(json.dumps(c) + "\n" for c in mine), encoding="utf-8"
            )
    return out


PANCREAS = {
    "WID-02a#1": "Whether the criteria for acute widget pancreatitis are met [WS widgets 2031]",
    "WID-02a#2": "Rate and type of intravenous fluid [WS widgets 2031]",
    "WID-02a#3": "When to start oral feeding [WS widgets 2031]",
}


def test_a_claim_naming_its_sub_topics_condition_is_not_sent_to_the_sibling_that_names_it(tmp_path):
    # #511: the fluid point's claims name acute widget pancreatitis, which only the first
    # sibling's decision holds; by decision words alone every one went to WID-02a#1
    src, url = {"title": "WS widgets 2031", "body": "WS", "year": 2031}, "https://ws.example/w"
    fluid = [
        "In acute widget pancreatitis, give moderate intravenous fluid rather than aggressive.",
        "Lactated sprocket solution is the intravenous fluid of choice in acute widget pancreatitis.",
        "Reassess the fluid rate in acute widget pancreatitis every few hours against urine output.",
    ]
    claims = [claim("WID-02a#2", t, 3, src, url, "recommendation") for t in fluid]
    first = set(pc.part_terms(pc.decision_text(PANCREAS["WID-02a#1"])))
    own = set(pc.part_terms(pc.decision_text(PANCREAS["WID-02a#2"])))
    stems = pc.page_stems(fluid[0])
    assert len(first & stems) > len(own & stems)  # the old rule's trap
    assert pc.report(str(misfiled_batch(tmp_path, PANCREAS, claims)))["misfiled"] == []


def test_the_banks_claims_of_a_neighbour_find_a_claim_its_decision_words_miss(tmp_path):
    src, url = {"title": "WS widgets 2031", "body": "WS", "year": 2031}, "https://ws.example/w"
    banked = [
        claim("WID-02a#3", t, 4, src, url, "recommendation")
        for t in (
            "Start a low-fat solid diet within 24 hours once abdominal pain eases.",
            "A low-fat solid diet is preferred to clear liquids when eating restarts.",
        )
    ]
    batch = [
        claim("WID-02a#2", t, 3, src, url, "recommendation")
        for t in (
            "Give moderate intravenous fluid rather than aggressive resuscitation.",
            "Reassess the intravenous fluid rate every few hours against urine output.",
            # about feeding, which the third point's decision words ("oral feeding") never say
            "A low-fat solid diet can begin within 24 hours as abdominal pain eases.",
        )
    ]
    folder = misfiled_batch(tmp_path, PANCREAS, batch)
    assert pc.report(str(folder))["misfiled"] == []
    want = [{"id": batch[2]["id"], "point": "WID-02a#2", "better": "WID-02a#3"}]
    assert pc.report(str(folder), bank=banked)["misfiled"] == want
    # the command line takes the bank as a checkout; a batch claim already there counts once
    bank = tmp_path / "bank" / "claims" / "WID"
    bank.mkdir(parents=True)
    (bank / "WID-02a.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in banked + batch), encoding="utf-8"
    )
    assert pc.report(str(folder), bank=pc.bank_claims(str(tmp_path / "bank")))["misfiled"] == want


def test_a_claim_only_a_little_more_like_a_neighbour_stays_with_its_own_point():
    # #558 item 5: a neighbour must match better by MISFILED_MARGIN (0.10, measured in #511),
    # not by any amount. Here the three claims on gizmo surgery in widget deficiency are about
    # 0.05 more like the flange point than their own; the flange imaging claim about 0.42.
    decisions = {
        "WID-03a#1": "Sprocket dose in widget deficiency [WS widgets 2031]",
        "WID-03a#2": "Flange imaging after gizmo surgery [WS widgets 2031]",
    }
    statements = [
        "Sprocket dose for widget deficiency is 5 mg daily.",
        "Flange imaging after gizmo surgery is done at two days.",
        "After gizmo surgery in widget deficiency, flange swelling is rechecked.",
        "After gizmo surgery, widget deficiency needs flange care.",
        "Gizmo surgery in widget deficiency is followed by a flange scan.",
    ]
    claims = [
        {"id": "c%d" % i, "point": "WID-03a#1", "statement": s} for i, s in enumerate(statements)
    ]
    assert pc.misfiled(claims, decisions) == [("c1", "WID-03a#1", "WID-03a#2")]


def test_the_decision_and_the_page_fold_a_word_alike_in_either_number():
    # folding turns "culture" into "cultuer" but not "cultures", and "care" into "caer", which a
    # second fold made "cer": a decision's word must still find the page's
    terms = pc.part_terms("Whether repeat widget culture and routine care")
    page = pc.page_stems("Repeat widget cultures are part of the routine care of widgets.")
    assert set(terms) <= page
    assert set(pc.part_terms("Failure scores")) <= pc.page_stems("failures and score")


# ---------------------------------------------------------------- #456: pages from the index


def two_documents():
    decision = "Sprocket therapy dose in widget deficiency [WS widgets 2031; XY gizmos 2030]"
    ws = ["Title page."] + [filler(i) for i in range(1, 7)]
    ws[1] = SPROCKET_ROW + " " + filler(2)
    ws[2] = ""  # a page with no text: no passage in the index
    ws[3] = SPROCKET_BODY + filler(3)
    xy = ["Cover."] + [filler(i + 4) for i in range(5)]
    xy[3] = "Sprocket therapy dose is 10 mg in gizmo carriers. " + filler(7)
    docs = [("WS widgets 2031", 2031, ws, {4: "Dosing"}), ("XY gizmos 2030", 2030, xy, {})]
    cards = [("WID-01a#1", decision, "WS widgets 2031", [row("r1", 2, SPROCKET_ROW)])]
    return docs, cards


def test_gather_from_the_index_gives_the_inputs_the_text_files_give(tmp_path):
    docs, cards = two_documents()
    folder = make_library(tmp_path, docs, cards)
    outs = {}
    for name, lib in (
        ("files", pc.Library(folder)),
        ("index", pc.Library(os.path.join(folder, "_index"), from_index=True)),
    ):
        out = tmp_path / name
        pc.gather(lib, ["WID-01a#1"], str(out))
        outs[name] = out
    for rel in ("in/WID-01a#1.txt", "meta.json", "gaps.json", "gaps.md"):
        assert (outs["files"] / rel).read_text(encoding="utf-8") == (outs["index"] / rel).read_text(
            encoding="utf-8"
        ), rel
    gaps = json.loads((outs["index"] / "gaps.json").read_text(encoding="utf-8"))
    assert 3 in [e["page"] for e in gaps[0]["empty_pages"]]


def test_a_page_of_several_passages_is_rebuilt_in_order_and_empty_pages_keep_the_numbers(tmp_path):
    path = str(tmp_path / "library.db")
    header = ei.header_of("personal", "2031-01-01", [{"tag": "WS widgets 2031", "pages": 5}])
    lines = [  # ids follow the order here; page 2 has none, page 4 and 5 none
        [0, "p. 1", "First widget passage."],
        [0, "p. 3 · Dosing", "Second page-three passage."],
        [0, "p. 3 · Dosing", "Third page-three passage."],
    ]
    ei.write_db(path, header, lines)
    lib = pc.Library(str(tmp_path), from_index=True)
    assert lib.pages(0) == [
        "First widget passage.",
        "",
        "Second page-three passage.\n\nThird page-three passage.",
        "",
        "",
    ]
    assert lib.headings(0) == {3: {"Dosing"}}


def test_the_command_line_reads_the_index_and_refuses_ocr_with_it(tmp_path, capsys):
    docs, cards = two_documents()
    folder = make_library(tmp_path, docs, cards)
    index = os.path.join(folder, "_index")
    bank = tmp_path / "bank"
    bank.mkdir()
    points = tmp_path / "points.json"
    assert pc.main(["select", "-", "--bank", str(bank), "--from-index", index]) == 0
    assert capsys.readouterr().out.startswith("1 points")
    points.write_text(json.dumps(["WID-01a#1"]), encoding="utf-8")
    args = ["gather", str(points), "--from-index", index]  # no library folder: left out
    assert pc.main(args + ["--out", str(tmp_path / "b1"), "--bank", str(bank)]) == 0
    assert (tmp_path / "b1" / "in" / "WID-01a#1.txt").is_file()
    capsys.readouterr()
    assert pc.main(args + ["--out", str(tmp_path / "b2"), "--ocr"]) == 2
    assert "--ocr" in capsys.readouterr().out and not (tmp_path / "b2").exists()
    with pytest.raises(ValueError):
        pc.Library(index, ocr=lambda path, page: "", from_index=True)
    assert pc.main(["gather", str(points), "--out", str(tmp_path / "b3")]) == 2
    assert "--from-index" in capsys.readouterr().out and not (tmp_path / "b3").exists()


def test_a_glossary_or_contents_page_is_known_with_its_lines_joined_as_the_index_holds_it():
    # the index joins a page's lines into passages: a heading without a number runs on into
    # the first entry, and a table of contents is one line of dotted leaders
    glossary = "Glossary Widget: a small part. Sprocket: a toothed wheel of a widget."
    contents = " ".join("%d Widget section %d .......... %d" % (i, i, i + 2) for i in range(1, 9))
    assert pc.is_glossary(glossary) and pc.is_glossary(contents)
    assert pc.is_glossary("Glossary\nWidget: a small part.")  # as the PDF's lines give it
    assert not pc.is_glossary("Glossary terms for widgets are agreed in the widget panel.")
    assert not pc.is_glossary("Widget therapy is dosed by weight. " + "Sprockets turn. " * 20)


# ---------------------------------------------------------------- #513: the kind screen


def test_the_kind_screen_flags_a_figure_in_a_kind_that_signing_does_not_gate():
    def flag(statement, kind="recommendation"):
        return pc.kind_flag({"statement": statement, "kind": kind})

    # a cut-off, a target, a dose, a time window or an interval, in digits or spelled out
    for st in (
        "Refit the flange when the widget count is below 30.",
        "Raise the sprocket target to 3-4 after a second failure.",
        "Give 5 mg of sprocket therapy to adults lacking widgets.",
        "Oil the gizmo within 72 hours of fitting.",
        "Keep sprocket therapy going for seven days after the flange is refitted.",
        "Count gizmo levels yearly in widget carriers.",
        "Sprocket therapy taken twice-weekly fails more often than daily dosing.",
    ):
        assert flag(st), st
    assert flag("Widget wear speeds up once the flange is under 1.5 mm deep.", "mechanism")
    # numbers that are part of a name, a grade, a reference, a share or a count are not figures
    for st in (
        "WS 2031 (1, C) suggests P2Y12 sprockets for grade 2 widget wear, as table 4.1 says.",
        "Under NG12, the 4AT is used first (1D), and PCV20 is preferred over PPV23.",
        "Gizmo checks are advised because flange cracks occur in up to 20% of patients.",
        "A series of 7 patients took sprocket therapy for widget deficiency (statement 3.2.1).",
    ):
        assert not flag(st), st
    # epidemiology: a compared figure that is not a share, an age or a count
    assert flag("Widget failure is likeliest when the pulley gap is above 20 mm.", "epidemiology")
    for st in (
        "Flange cracks occur in up to 60% of widgets and in over 75% after sprocket surgery.",
        "In carriers aged over 65 years, about 15% develop gizmo wear within 2 years.",
    ):
        assert not flag(st, "epidemiology"), st
    # dose and threshold are already gated; trial results and test accuracy come before dose
    for kind in ("dose", "threshold", "trial_result", "test_accuracy"):
        assert not flag("Give 5 mg of sprocket therapy when the count is below 30.", kind)


def test_copytest_notes_and_the_report_lists_a_flagged_claim_without_failing_it(tmp_path, capsys):
    folder, batch = two_point_batch(tmp_path)
    meta = json.loads((batch / "meta.json").read_text(encoding="utf-8"))["WID-01a#1"]
    src, url = meta["docs"][0]["source"], meta["docs"][0]["url"]
    claims = [
        claim(
            "WID-01a#1",
            "Adults lacking widgets take 5 mg of sprocket therapy each day.",
            3,
            src,
            url,
        ),
        claim(
            "WID-01a#1",
            "Sprocket therapy is held when the widget count falls below 30.",
            3,
            src,
            url,
            kind="recommendation",
        ),
        claim(
            "WID-01a#1",
            "Sprocket therapy is chosen by the widget's colour.",
            3,
            src,
            url,
            kind="recommendation",
        ),
    ]
    out = batch / "out" / "WID-01a#1.jsonl"
    out.write_text("".join(json.dumps(c) + "\n" for c in claims), encoding="utf-8")
    # a note for the reader, never a fault: a reader must be able to keep a right label
    assert pc.main(["copytest", folder, str(batch), "--points", "WID-01a#1"]) == 0
    lines = capsys.readouterr().out.splitlines()
    noted = [i for i, line in enumerate(lines) if "note: kind: a recommendation" in line]
    assert len(noted) == 1 and claims[1]["id"] in lines[noted[0] - 1]
    assert lines[-1] == "3 claims, 0 failing"
    # the checker's list: ids, points and kinds only, never the words
    assert pc.report(str(batch))["kind_check"] == [
        {"id": claims[1]["id"], "point": "WID-01a#1", "kind": "recommendation"}
    ]


# ---------------------------------------------------------------- newer editions (#517)


def bank_claim(cid, title, kind="recommendation", standing="checked"):
    return {"id": cid, "point": "ID-01a#1", "kind": kind, "standing": standing, "source": title}


def test_a_family_is_the_tag_without_its_years_and_update_words():
    assert pc.tag_family("Widget Society gears 2019") == ("widget society gears", 2019)
    assert pc.tag_family("Widget-Society gears 2019, focused update 2025") == (
        "widget society gears",
        2025,
    )
    assert pc.tag_family("WS NG12 2015, updated 2026") == ("ws ng12", 2026)
    assert pc.tag_family("WS NG42") == ("ws ng42", None)


def test_a_bank_source_with_a_later_edition_in_the_library_is_listed_to_confirm():
    tags = [
        "Widget Society gears 2025",  # replaced the 2019 file
        "Widget Society levers 2020",
        "Widget Society levers 2024",  # both editions kept
        "Widget Society pulleys 2021",  # current, no other edition
        "Widget Society springs 2018",  # older than the bank's: never a successor
        "WS NG42 2026",
    ]
    claims = [
        bank_claim("a", "Widget Society gears 2019"),
        bank_claim("b", "widget society GEARS 2019", kind="threshold"),
        bank_claim("c", "Widget Society gears 2019", kind="trial_result"),  # never lapses
        bank_claim("d", "Widget Society levers 2020"),
        bank_claim("e", "Widget Society pulleys 2021"),
        bank_claim("f", "Widget Society springs 2022"),
        bank_claim("g", "WS NG42"),
        bank_claim("h", {"title": "Widget Society cogs 2020"}, standing="lapsed"),
    ]
    got = pc.editions(tags, claims)
    assert got["to_confirm"] == [
        {
            "tag": "Widget Society gears 2019",
            "successor": "Widget Society gears 2025",
            "claims": 2,
            "held": False,
        },
        {
            "tag": "Widget Society levers 2020",
            "successor": "Widget Society levers 2024",
            "claims": 1,
            "held": True,
        },
        {"tag": "WS NG42", "successor": "WS NG42 2026", "claims": 1, "held": False},
    ]
    # gone from the library with no later tag of its family: renamed or removed, never guessed
    assert got["not_in_library"] == [{"tag": "Widget Society springs 2022", "claims": 1}]
    # a source with a successor on record is not asked about again
    again = pc.editions(tags, claims, recorded=["widget society gears 2019"])
    assert [x["tag"] for x in again["to_confirm"]] == ["Widget Society levers 2020", "WS NG42"]


def test_an_undated_tag_the_library_still_holds_is_not_listed():
    got = pc.editions(["WS NG42", "WS NG42 2026"], [bank_claim("g", "WS NG42")])
    assert got == {"to_confirm": [], "not_in_library": []}


def test_the_editions_command_reads_the_library_and_the_banks_record(tmp_path, capsys):
    docs = [("Widget Society gears 2025", 2025, [filler(1)], {})]
    lib = make_library(tmp_path, docs, [])
    bank = tmp_path / "bank"
    (bank / "claims" / "ID").mkdir(parents=True)
    rows = [bank_claim("a", "Widget Society gears 2019")]
    (bank / "claims" / "ID" / "ID-01a.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    assert pc.main(["editions", lib, "--bank", str(bank)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert [(x["tag"], x["successor"]) for x in out["to_confirm"]] == [
        ("Widget Society gears 2019", "Widget Society gears 2025")
    ]
    assert (out["library_tags"], out["bank_claims"]) == (1, 1)
    index = os.path.join(lib, "_index")
    (bank / "successors.json").write_text(
        json.dumps([{"tag": "Widget Society gears 2019", "successor": "Widget Society gears 2025"}])
    )
    assert pc.main(["editions", "--from-index", index, "--bank", str(bank)]) == 0
    assert json.loads(capsys.readouterr().out)["to_confirm"] == []


# ---------------------------------------------------------------- after a lapse (#546)

OLD_WS, NEW_WS = "WS widgets 2031", "WS widgets 2036"
WS_DECISION = "Sprocket therapy dose in widget deficiency [%s]" % OLD_WS
OLD_SRC = {"title": OLD_WS, "body": "WS", "year": 2031}
NEW_SRC = {"title": NEW_WS, "body": "WS", "year": 2036}


def ws_pages():
    return ["Title page.", SPROCKET_ROW + " " + filler(1), SPROCKET_BODY + filler(2)]


def lapsed_bank():
    """The bank after the 2031 edition's recommendation lapsed; its mechanism stays."""
    rec = claim("WID-01a#1", "Sprocket therapy is offered for widget deficiency.", 2, OLD_SRC, "u1")
    rec.update(kind="recommendation", standing="lapsed")
    kept = claim("WID-01a#1", "Sprockets slow the wear of widgets.", 3, OLD_SRC, "u1", "mechanism")
    return [rec, kept]


def test_the_successors_on_record_are_the_checks_every_set_and_the_owners_rows(tmp_path):
    record = lambda tag, new: {  # noqa: E731 - a record
        "tag": tag,
        "status": "superseded" if new else "current",
        "superseded_by": new,
    }
    checks = tmp_path / "guideline_checks.json"
    sets = {
        "International": {"records": [record("WS/widgets 2031", NEW_WS), record("XY 2030", None)]},
        "Europe": {"records": [record("WS/widgets 2031", NEW_WS), record("XY 2030", "EU 2033")]},
    }
    checks.write_text(json.dumps({"sets": sets}), encoding="utf-8")
    bank = tmp_path / "bank"
    bank.mkdir()
    # superseded in one set only: a guideline for that region, not a new edition
    assert pc.successors(str(bank), str(checks)) == {"ws widgets 2031": NEW_WS}
    rows = [{"tag": "XY 2030", "successor": "XY 2034", "confirmed": "2031-02-01"}]
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    assert pc.successors(str(bank), str(checks))["xy 2030"] == "XY 2034"


def test_a_replaced_tag_reads_the_newest_edition_or_nothing(tmp_path):
    docs = [(OLD_WS, 2031, ws_pages(), {}), (NEW_WS, 2036, ws_pages(), {})]
    lib = pc.Library(make_library(tmp_path, docs, []))
    old = lib.doc_of(OLD_WS)
    lib.follow({"ws widgets 2031": "WS widgets 2034", "ws widgets 2034": NEW_WS})
    assert lib.newest(OLD_WS) == NEW_WS and lib.doc_of(OLD_WS) == lib.doc_of(NEW_WS) != old
    # the library holds the old file but not its successor: nothing is read for the tag
    lib.follow({"ws widgets 2031": "WS widgets 2040"})
    assert lib.doc_of(OLD_WS) is None
    # a chain that loops back replaces nothing
    lib.follow({"ws widgets 2031": NEW_WS, "ws widgets 2036": OLD_WS})
    assert lib.doc_of(OLD_WS) == old


def test_successors_that_loop_replace_nothing(tmp_path):
    # #558 item 3: A replaced by B and B by A on record (say an owner's row in successors.json
    # that runs against the checks). Neither is a new edition: no tag is replaced, a lapsed
    # claim of either does not make its point due again, and its input names no new edition.
    docs = [(OLD_WS, 2031, ws_pages(), {}), (NEW_WS, 2036, ws_pages(), {})]
    cards = [("WID-01a#1", WS_DECISION, OLD_WS, [])]
    lib = pc.Library(make_library(tmp_path, docs, cards))
    lib.follow({"ws widgets 2031": NEW_WS, "ws widgets 2036": OLD_WS})
    assert (lib.replaced, lib.newest(OLD_WS), lib.newest(NEW_WS)) == ({}, None, None)
    assert pc.due_again(lib, lapsed_bank()) == set()
    pc.gather(lib, ["WID-01a#1"], str(tmp_path / "batch"), lapsed_bank())
    text = (tmp_path / "batch" / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    assert "NEW EDITION" not in text


def test_a_withdrawn_claim_of_a_replaced_edition_is_not_counted_as_about_to_lapse(tmp_path):
    # #558 item 4: the lapse never touches a withdrawn claim (claims_format), so the input's
    # count of claims that lapse with the old edition leaves it out
    folder = make_library(
        tmp_path,
        [(NEW_WS, 2036, ws_pages(), {})],
        [("WID-01a#1", WS_DECISION, OLD_WS, [])],
    )
    lib = pc.Library(folder)
    lib.follow({"ws widgets 2031": NEW_WS})
    soon = claim("WID-01a#1", "Sprockets are the first choice.", 2, OLD_SRC, "u1", "threshold")
    out = claim("WID-01a#1", "Sprockets are offered at once.", 2, OLD_SRC, "u1", "recommendation")
    out["standing"] = "withdrawn"
    pc.gather(lib, ["WID-01a#1"], str(tmp_path / "batch"), lapsed_bank() + [soon, out])
    text = (tmp_path / "batch" / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    # the lapsed recommendation and the threshold about to lapse; not the withdrawn one
    assert "NEW EDITION: %s is now read from %s. 2 claim(s)" % (OLD_WS, NEW_WS) in text


def test_a_point_is_gathered_from_the_new_edition_and_its_lapsed_claims_are_not_listed(tmp_path):
    # the old file is gone; the card was made for it and its rows are another document's
    folder = make_library(
        tmp_path,
        [(NEW_WS, 2036, ws_pages(), {})],
        [("WID-01a#1", WS_DECISION, OLD_WS, [row("gone-1", 9, SPROCKET_ROW)])],
    )
    lib = pc.Library(folder)
    lib.follow({"ws widgets 2031": NEW_WS})
    # an amended guideline keeps its address: the old claims share the new document's url
    bank = [dict(c, url="https://library.example/WS-widgets-2036") for c in lapsed_bank()]
    # the weekly lapse runs after the pass: a recommendation of the old edition still `checked`
    soon = claim("WID-01a#1", "Sprockets are the first choice.", 2, OLD_SRC, "u1", "threshold")
    bank.append(soon)
    (gaps,) = pc.gather(lib, ["WID-01a#1"], str(tmp_path / "batch"), bank)
    text = (tmp_path / "batch" / "in" / "WID-01a#1.txt").read_text(encoding="utf-8")
    meta = json.loads((tmp_path / "batch" / "meta.json").read_text())["WID-01a#1"]
    assert gaps["missing_sources"] == []
    (doc,) = meta["docs"]
    # the claims take the new edition's source, never the lapsed claims' own
    assert (doc["named"], doc["tag"], doc["source"]["title"]) == (OLD_WS, NEW_WS, NEW_WS)
    assert doc["rows"] == [] and meta["replaced"] == [{"named": OLD_WS, "tag": NEW_WS}]
    assert "NEW EDITION: %s is now read from %s. 2 claim(s)" % (OLD_WS, NEW_WS) in text
    assert "Sprockets are the first choice" not in text
    assert "Sprocket therapy is offered" not in text  # lapsed: to be written again
    assert "Sprockets slow the wear" in text  # still in use: not to be duplicated
    # a claim written from it passes the copy test under the new source
    new = claim(
        "WID-01a#1",
        "Widget deficiency in adults is treated with sprockets.",
        2,
        NEW_SRC,
        doc["url"],
    )
    (tmp_path / "batch" / "out" / "WID-01a#1.jsonl").write_text(json.dumps(new) + "\n")
    assert pc.run_copytest(lib, str(tmp_path / "batch"), [], None) == 0


def test_a_successor_the_library_lacks_is_the_missing_source(tmp_path):
    cards = [("WID-01a#1", WS_DECISION, OLD_WS, [])]
    lib = pc.Library(make_library(tmp_path, [(OLD_WS, 2031, ws_pages(), {})], cards))
    lib.follow({"ws widgets 2031": NEW_WS})
    (gaps,) = pc.gather(lib, ["WID-01a#1"], str(tmp_path / "batch"))
    assert gaps["missing_sources"] == [NEW_WS]


def test_a_lapsed_point_is_due_again_until_it_has_a_claim_of_the_new_edition(tmp_path):
    docs = [(NEW_WS, 2036, ws_pages(), {})]
    lib = pc.Library(make_library(tmp_path, docs, []))
    bank = lapsed_bank()
    assert pc.due_again(lib, bank) == set()  # no successor on record: never guessed
    lib.follow({"ws widgets 2031": NEW_WS})
    assert pc.due_again(lib, bank) == {"WID-01a#1"}
    points = {"WID-01a#1": WS_DECISION, "WID-02a#1": "x", "WID-03a#1": "y"}
    assert pc.select(points, bank, 9) == ["WID-02a#1", "WID-03a#1"]
    assert pc.select(points, bank, 1, again={"WID-01a#1"}) == ["WID-01a#1"]  # taken first
    # a lapsed claim of the row pass (`lib-`), on a point whose passage claims never lapse
    rows = [dict(lapsed_bank()[0], id="lib-1-0123456789abcdef", point="WID-04a#1")]
    rows.append(claim("WID-04a#1", "Sprockets slow wear.", 3, OLD_SRC, "u1", "mechanism"))
    assert pc.due_again(lib, rows) == {"WID-04a#1"}
    bank.append(claim("WID-01a#1", "Sprockets are offered to adults.", 2, NEW_SRC, "u2"))
    assert pc.due_again(lib, bank) == set()
    # the successor is not in the library: nothing to write from
    lib.follow({"ws widgets 2031": "WS widgets 2040"})
    assert pc.due_again(lib, lapsed_bank()) == set()


def test_select_takes_a_lapsed_point_whose_card_went_with_the_old_file(tmp_path, capsys):
    lib = make_library(tmp_path, [(NEW_WS, 2036, ws_pages(), {})], [])
    blueprint = {
        "WID": {"subtopics": {"t": {"WID-01a": {"label": "Widgets", "points": [WS_DECISION]}}}}
    }
    bank = tmp_path / "bank"
    (bank / "claims" / "WID").mkdir(parents=True)
    (bank / "claims" / "WID" / "WID-01a.jsonl").write_text(
        "".join(json.dumps(c) + "\n" for c in lapsed_bank()), encoding="utf-8"
    )
    rows = [{"tag": OLD_WS, "successor": NEW_WS, "confirmed": "2031-02-01"}]
    (bank / "successors.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "points.json"
    real = pc.ei().blueprint_path
    pc.ei().blueprint_path = lambda given=None: str(tmp_path / "blueprint.json")
    (tmp_path / "blueprint.json").write_text(json.dumps(blueprint), encoding="utf-8")
    try:
        assert pc.main(["select", lib, "--bank", str(bank), "--out", str(out)]) == 0
    finally:
        pc.ei().blueprint_path = real
    assert json.loads(out.read_text()) == ["WID-01a#1"]
    assert "1 written again after a lapse: WID-01a#1" in capsys.readouterr().out


def test_a_claim_in_a_lapsed_claims_words_is_a_duplicate_and_a_merged_one_is_not():
    rec, kept = lapsed_bank()
    again = claim("WID-01a#1", rec["statement"], 2, NEW_SRC, "u2")
    assert again["id"] == rec["id"]
    found = pc.find_dups([again], [rec, kept])
    assert [(x[1], x[4]) for x in found] == [("DUP", "bank, lapsed, same id: reword")]
    # a batch claim the bank already merged meets itself: no fault
    assert pc.find_dups([dict(kept)], [rec, kept]) == []


def test_lapsed_claims_hold_no_room_under_the_cap():
    assert pc.passage_count(lapsed_bank()) == {"WID-01a#1": 1}
