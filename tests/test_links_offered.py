# SPDX-License-Identifier: MIT
"""Issue #942 (spec #936, ADR 0044, ADR 0045): wherever a claim is offered to an author or found by a search, what
a link says limits it comes with it, and first, within the number and the length that the list had before.

The bank is that of the twin of S0057 (tests/twin.py): the claim that lists a test in a work-up, and the two, in
other sub-topics, that limit asking for it. How a link is made and how it reaches a bank: test_links.py."""

import gzip
import json
import os

import pytest

from examples import cme
from test_claims_limits import ask, given
from test_claims_offer import ITEM, USES, ids, made, plan_of
from test_claims_plan import bank_file, claims
from test_claims_search import OWN as REPOSITORY
from test_claims_search import in_a_repository, search
from twin import (
    DEMANDS,
    LAST,
    LISTED,
    NOT_FOLLOWED,
    NOT_NEEDED,
    OWN,
    SIBLING,
    SUBJECTS,
    twin,
    twin_claims,
)

DAY = "2026-11-03"
CLAIMS = {c["id"]: c for c in twin_claims()}


def link(limiting, limited=LISTED, rows=CLAIMS, **fields):
    """`limiting` limits `limited` (None: the action of asking for the test), asked for in OWN."""
    out = {"claim": limiting, "point": rows[limiting]["point"], "on": OWN, "date": DAY}
    out.update(by="dispute", subjects=["torvin"], words={"claim": cme.claim_exact(rows[limiting])})
    if limited:
        out["limits"] = "%s@%s" % (limited, rows[limited]["point"])
        out["words"]["limits"] = cme.claim_exact(rows[limited])
    out.update(fields)
    out = {k: v for k, v in out.items() if v is not None}
    return dict(out, id=cme.claim_link_id(out))


def lines(links):
    return "".join(cme.claim_link_line(x) + "\n" for x in links)


def files_of(rows, links=()):
    """A bank's files, as a repository has them."""
    files = {}
    for c in rows:
        rel = cme.bank_path(cme.claim_subtopic(c["point"]))
        files[rel] = files.get(rel, "") + json.dumps(c) + "\n"
    return dict(files, **({cme.BANK_LINKS: lines(links)} if links else {}))


def reworded(c, **fields):
    was = dict({"at": DAY}, **{k: c[k] for k in cme.CLAIM_EDITABLE if k in c})
    return dict(c, history=[was], **fields)


# ---------------------------------------------------------------- the offer to an author


def offer(rows, linked=None, asked=()):
    every = {c["id"]: c for c in rows}
    every.update((c["id"], c) for some in (linked or {}).values() for c in some)
    return cme.claims_offer(ITEM, rows, {cid: USES for cid in every}, linked, asked)


def test_what_limits_a_claim_stands_before_it_and_comes_from_another_sub_topic():
    rows = [made(n) for n in range(5)]
    beside = made(9, "CARD-02b")
    got, more = offer(rows, {"c0003": [beside], "c0001": [rows[4]]})
    assert ids(got) == ["c0004", "c0009", "c0000", "c0001", "c0002", "c0003"] and more is None
    assert offer(rows)[0] == rows  # and without a link the list is as it was


def test_a_claim_is_offered_with_all_that_limits_it_or_not_at_all_within_the_same_limits():
    rows = [made(n) for n in range(300)]
    whole, _ = offer(rows)
    # everything the list would have offered is limited, each by one of another sub-topic
    linked = {c["id"]: [made(1000 + n, "CARD-02b")] for n, c in enumerate(whole)}
    got, more = offer(rows, linked)
    have = ids(got)
    assert len(got) <= cme.CLAIMS_OFFER_MAX and more["claims"]
    assert sum(len(c["statement"]) for c in got) <= cme.CLAIMS_OFFER_CHARS
    limited = [cid for cid in have if cid in linked]
    assert limited and all(linked[cid][0]["id"] in have for cid in limited)
    first = [have.index(linked[cid][0]["id"]) for cid in limited]
    assert max(first) < min(have.index(cid) for cid in limited)
    # one so long that the pair does not fit: neither comes, and the next do
    long = dict(made(2000, "CARD-02b"), statement="Hums. " * (cme.CLAIMS_OFFER_CHARS // 6))
    got, _ = offer(rows, {c["id"]: [long] for c in whole[:3]})
    assert "c2000" not in ids(got) and not set(ids(whole[:3])) & set(ids(got)) and len(got) > 5


def test_what_limits_an_action_asked_for_here_comes_whatever_else_does():
    rows = [made(n) for n in range(300)]
    asked = [made(1000 + n, "CARD-02b") for n in range(9)]
    got, _ = offer(rows, {}, asked)
    assert ids(got)[: cme.CLAIMS_OFFER_LINKED] == ids(asked)[: cme.CLAIMS_OFFER_LINKED]
    assert sum(c["id"] in ids(asked) for c in got) == cme.CLAIMS_OFFER_LINKED
    assert len(got) <= cme.CLAIMS_OFFER_MAX


# ---------------------------------------------------------------- the plan's claims file


def on_the_page(w, rows, links):
    for sid in (OWN, SIBLING, LAST):
        bank_file(w, sid, [c for c in rows if cme.claim_subtopic(c["point"]) == sid])
    folder = w.store("data", "bank")
    files = {cme.BANK_LINKS: lines(links)}
    part = cme.BANK_LINKS_PART
    cme.save_json(cme.bank_part_doc(part, files), os.path.join(folder, part + ".json"))
    index = cme.bank_json(os.path.join(folder, "bank.json"))
    index["parts"][part] = cme.bank_part_size(files)
    cme.save_json(index, os.path.join(folder, "bank.json"))


def planned(tmp_path, links, rows=None):
    w = twin(tmp_path)
    on_the_page(w, rows or twin_claims(), links)
    claims(w)
    out = claims(w, "--fetched")
    doc, item = plan_of(w, OWN)
    return out, doc, item["claims"]


def test_the_plans_item_has_the_limiting_claims_of_other_sub_topics_first(tmp_path):
    out, doc, got = planned(tmp_path, [link(NOT_NEEDED), link(NOT_FOLLOWED, None)])
    assert ids(got) == [NOT_FOLLOWED, NOT_NEEDED, LISTED] and out["linked"] == 2
    by = {c["id"]: c for c in got}
    said = {"action": ["torvin"], "by": "dispute", "date": DAY}
    assert by[NOT_NEEDED]["linked"] == dict(said, limits=[LISTED])
    assert by[NOT_FOLLOWED]["linked"] == said and "limited_by" not in by[NOT_FOLLOWED]
    assert by[LISTED]["limited_by"] == [NOT_NEEDED] and "linked" not in by[LISTED]
    assert "another sub-topic" in by[NOT_NEEDED]["applies"]
    assert by[NOT_NEEDED]["uses"]["teach"] == by[LISTED]["uses"]["teach"]
    assert "`linked`" in doc["note"]


def test_without_a_link_that_counts_the_plan_is_as_it_was(tmp_path):
    rows = twin_claims()
    cases = {
        "none": ([], rows),
        "undone": ([link(NOT_NEEDED, undone=DAY)], rows),
        "withdrawn": ([link(NOT_NEEDED)], [rows[0], dict(rows[1], standing="withdrawn"), rows[2]]),
        "edited": ([link(NOT_NEEDED)], [rows[0], reworded(rows[1], statement="Other."), rows[2]]),
        "limited edited": ([link(NOT_NEEDED)], [reworded(rows[0], statement="Other.")] + rows[1:]),
    }
    for name, (links, held) in cases.items():
        (tmp_path / name).mkdir()
        out, doc, got = planned(tmp_path / name, links, held)
        assert ids(got) == [LISTED] and "linked" not in out, name
        assert "linked" not in got[0] and "limited_by" not in got[0]
        assert "`linked`" not in doc["note"]


def test_the_pages_index_names_the_parts_that_stand_beside(tmp_path):
    w = twin(tmp_path)
    away = dict(CLAIMS[NOT_NEEDED], id="lib-1-00000000000000e1", point="CARD-02a")
    rows = dict(CLAIMS, **{away["id"]: away})
    text = lines([link(away["id"], rows=rows)])
    a, b = cme.bank_part(OWN), cme.bank_part("CARD-02a")
    size = cme.bank_part_size({cme.BANK_LINKS: text})
    assert size["links"] == 1 and size["beside"] == ({a: [b]} if a != b else {})
    assert w  # the index holds parts' names alone: no id, no label
    assert "torvin" not in json.dumps(size) and "lib-1" not in json.dumps(size)


# ---------------------------------------------------------------- a search


def bank_of(w, links, rows=None):
    """The bundle in the work folder as `bank_repo.py` writes it, and the test's subjects."""
    path = cme.claims_bundle_path(w.path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cme.write_claims_bundle(path, files_of(rows or twin_claims(), links), REPOSITORY)
    w.write("subjects.json", json.dumps({"v": 1, "subjects": SUBJECTS}))
    return path


@pytest.fixture
def w(tmp_path):
    return twin(tmp_path)


def test_a_search_that_finds_a_claim_gives_what_limits_it_first(w):
    find = "work-up of a suspected velkaritis"
    bank_of(w, [])
    before = search(w, find)["searches"][0]
    assert ids(before["claims"])[0] == LISTED
    bank_of(w, [link(NOT_FOLLOWED)])
    out = search(w, find)
    got = {c["id"]: c for c in out["searches"][0]["claims"]}
    assert list(got)[0] == NOT_FOLLOWED and "how_linked" in out
    assert got[NOT_FOLLOWED]["linked"]["limits"] == [LISTED]
    assert got[LISTED]["limited_by"] == [NOT_FOLLOWED]
    assert len(got) <= cme.SEARCH_TOP


def test_the_same_holds_for_a_fact_and_keeps_its_number(w):
    rows = twin_claims()
    more = [
        dict(
            c, id="lib-1-%016x" % n, statement=c["statement"][:-1] + ", %d." % n, standing="checked"
        )
        for n, c in enumerate([rows[0]] * 8, 1)
    ]
    bank_of(w, [link(NOT_FOLLOWED)], rows + more)
    with in_a_repository(w):
        argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
        argv += ["--fact", rows[0]["statement"]]
        out = json.loads(w.run(*argv).stdout)
    got = ids(out["searches"][0]["claims"])
    assert len(got) <= cme.FACT_TOP and got[0] == NOT_FOLLOWED and LISTED in got


def crowd(n, limiting=NOT_FOLLOWED):
    """`n` more claims as the limiting one, each with a link to LISTED."""
    c = CLAIMS[limiting]
    return [
        dict(c, id="lib-1-%016x" % k, statement=c["statement"][:-1] + ", %d." % k)
        for k in range(1, n + 1)
    ]


@pytest.mark.parametrize("how, top", [("--fact", cme.FACT_TOP), ("--find", cme.SEARCH_TOP)])
@pytest.mark.parametrize("links", [3, 4, 9])
def test_a_claim_found_is_never_left_out_for_what_limits_it(w, how, top, links):
    rows = twin_claims() + crowd(links)
    known = {c["id"]: c for c in rows}
    bank_of(w, [link(c["id"], rows=known) for c in rows[3:]], rows)
    with in_a_repository(w):
        argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
        out = json.loads(w.run(*argv, how, rows[0]["statement"]).stdout)
    got = {c["id"]: c for c in out["searches"][0]["claims"]}
    assert LISTED in got and len(got) <= top
    shown = [x for x in got[LISTED]["limited_by"]]
    assert shown and list(got)[: len(shown)] == shown
    assert got[LISTED].get("limited_by_more", 0) == links - len(shown)


def test_links_take_at_most_their_places_while_claims_wait_for_them():
    linked = {c: [c + str(k) for k in range(3)] for c in "abcdefgh"}
    assert cme.limits_first("abcdefgh", linked, 8, 4) == ["a0", "b0", "c0", "d0"] + list("abcd")
    assert cme.limits_first("a", linked, 8, 4) == ["a0", "a1", "a2", "a"]
    assert cme.limits_first("ab", {}, 8, 4, "vwxyz") == list("vwxyzab")
    assert cme.limits_first("abcdefgh", {}, 8, 4, "vwxyz") == list("vwxyabcd")
    assert cme.limits_first("ab", {"a": ["b"]}, 8, 4) == ["b", "a"]
    # those on the thing itself have taken the places already
    assert cme.limits_first("abcdefgh", linked, 8, 4, "vwxyz") == list("vwxyabcd")


def test_a_demand_that_five_links_answer_still_gives_the_best_claim_that_its_words_found(w):
    rows = twin_claims() + [
        dict(c, statement="Velkaritis is blue, %d." % k) for k, c in enumerate(crowd(6))
    ]
    known = {c["id"]: c for c in rows}
    bank_of(w, [link(c["id"], None, known) for c in rows[3:]], rows)
    got = given(ask(w, DEMANDS[0]))
    assert len(got) == 5 and NOT_NEEDED in got


def test_what_was_to_be_stopped_is_told_from_what_was_to_be_given(w):
    rows = twin_claims()
    rows[1] = dict(rows[1], statement="Velkaritis is plain from its rash and the wrists.")
    one = link(NOT_NEEDED, None, {c["id"]: c for c in rows}, stop=True)
    assert cme.claim_link_problems(one) == [] and one["id"] != link(NOT_NEEDED, None)["id"]
    assert cme.claim_link_problems(dict(one, stop=False))
    bank_of(w, [one], rows)
    assert NOT_NEEDED not in given(ask(w, "Give torvin"))
    out = ask(w, "Stop torvin")
    assert given(out)[0] == NOT_NEEDED
    assert out["searches"][0]["claims"][0]["linked"]["action"] == ["stop torvin"]


def test_a_demand_is_given_what_a_link_says_limits_it_first_also_where_no_word_does(w):
    rows = twin_claims()
    rows[1] = dict(rows[1], statement="Velkaritis is plain from its rash and the wrists.")
    said = {c["id"]: c for c in rows}
    bank_of(w, [], rows)
    assert given(ask(w, DEMANDS[0])) == [NOT_FOLLOWED]
    bank_of(w, [link(NOT_NEEDED, None, said)], rows)
    out = ask(w, DEMANDS[0])
    assert given(out) == [NOT_NEEDED, NOT_FOLLOWED]
    first = out["searches"][0]["claims"][0]
    assert first["linked"]["action"] == ["torvin"] and first["limits"]["says"] == ""
    assert "torvin" in first["limits"]["on"] and out["searches"][0]["found"] == 2


def test_a_link_on_an_action_is_met_in_its_topic_and_in_no_other(w):
    rows = twin_claims()
    rows[1] = dict(rows[1], statement="Velkaritis is plain from its rash and the wrists.")
    said = {c["id"]: c for c in rows}
    bank_of(w, [link(NOT_NEEDED, None, said)], rows)
    assert NOT_NEEDED in given(ask(w, DEMANDS[0], sub=LAST))
    assert NOT_NEEDED not in given(ask(w, DEMANDS[0], sub="CARD-02a"))
    assert NOT_NEEDED not in given(ask(w, "give a warm bath"))


def test_a_search_for_the_thing_itself_gives_what_limits_it_in_its_topic_first(w):
    rows = twin_claims()
    rows[1] = dict(rows[1], statement="Velkaritis is plain from its rash and the wrists.")
    bank_of(w, [link(NOT_NEEDED, None, {c["id"]: c for c in rows})], rows)

    def found(sub):
        with in_a_repository(w):
            argv = ["claims-search", "--work", w.path, "--subjects", w.p("subjects.json")]
            out = json.loads(w.run(*argv, "--find", "torvin", "--subtopic", sub).stdout)
        return ids(out["searches"][0]["claims"])

    assert found(OWN)[0] == NOT_NEEDED and NOT_NEEDED not in found("CARD-02a")


@pytest.mark.parametrize("limiting", ["withdrawn", "lapsed", "edited", "gone", "undone"])
def test_a_link_that_no_longer_counts_changes_no_search(w, limiting):
    rows, one = twin_claims(), link(NOT_FOLLOWED)
    if limiting == "undone":
        one = link(NOT_FOLLOWED, undone=DAY)
    elif limiting == "gone":
        rows = rows[:2]
    elif limiting == "edited":
        rows[2] = reworded(rows[2], statement="Torvin over time is blue.")
    else:
        rows[2] = dict(rows[2], standing=limiting)
    bank_of(w, [one], rows)
    out = search(w, "work-up of a suspected velkaritis")
    assert "how_linked" not in out
    assert not [c for c in out["searches"][0]["claims"] if "linked" in c or "limited_by" in c]


def test_the_bundle_is_read_by_an_engine_from_before_links(w):
    path = bank_of(w, [link(NOT_NEEDED)])
    with gzip.open(path) as fh:
        rows = [json.loads(x) for x in fh.read().decode("utf-8").splitlines()[1:]]
    row = next(c for c in rows if c["id"] == NOT_NEEDED)
    assert row.pop("links")[0]["claim"] == NOT_NEEDED
    # what it does with a field it does not know: cut, and the claim is one of its own as before
    assert cme.claim_known(dict(row, links=[])) == row and cme.claim_problems(row) == []
