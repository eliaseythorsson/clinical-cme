# SPDX-License-Identifier: MIT
"""Issue #561: `passage_pages.py`, choosing a document's pages for a decision point (moved
from tests/test_passage_claims.py with the functions).
Every text here is generated in a guideline's shape ("widgets", "sprockets", "gizmos"); none is
a guideline's."""

import collections

from conftest import load_script
from test_passage_claims import pytestmark  # noqa: F401 - the same skip

pp = load_script("passage_pages")


def test_a_recommendation_number_is_inside_a_range_of_the_same_depth():
    assert pp.in_range("1.2.2", "1.2.1", "1.2.3") and pp.in_range("1.2.1", "1.2.1")
    assert not pp.in_range("1.2.4", "1.2.1", "1.2.3") and not pp.in_range("1.2", "1.2.1", "1.2.3")
    assert not pp.in_range("1.12.1", "1.1.1", "1.1.9")


def test_weighed_words_are_the_rare_ones_the_document_holds():
    terms = {"a": "alpha", "b": "beta", "c": "gamma", "d": "delta", "e": "epsilon"}
    df = {"a": 0, "b": 3, "c": 4, "d": 90, "e": 60}
    get = collections.Counter(df)
    assert pp.weighed_terms(terms, get, 100) == (["b", "c"], ["alpha"])
    # one rare word left: the two least common of the document's own words join it
    get = collections.Counter({"a": 0, "b": 3, "c": 70, "d": 90, "e": 60})
    assert pp.weighed_terms(terms, get, 100) == (["b", "e", "c"], ["alpha"])
    get = collections.Counter({"d": 90})
    assert pp.weighed_terms(terms, get, 100) == (["d"], ["alpha", "beta", "epsilon", "gamma"])


def test_a_glossary_or_contents_page_is_known_with_its_lines_joined_as_the_index_holds_it():
    # the index joins a page's lines into passages: a heading without a number runs on into
    # the first entry, and a table of contents is one line of dotted leaders
    glossary = "Glossary Widget: a small part. Sprocket: a toothed wheel of a widget."
    contents = " ".join("%d Widget section %d .......... %d" % (i, i, i + 2) for i in range(1, 9))
    assert pp.is_glossary(glossary) and pp.is_glossary(contents)
    assert pp.is_glossary("Glossary\nWidget: a small part.")  # as the PDF's lines give it
    assert not pp.is_glossary("Glossary terms for widgets are agreed in the widget panel.")
    assert not pp.is_glossary("Widget therapy is dosed by weight. " + "Sprockets turn. " * 20)
