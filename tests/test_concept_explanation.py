# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The Under the hood explanation (#930; ADR 0017, rule 17): in each round prepared ahead one explanation of 500
to 1,000 words of how something behind its items works. It is a sealed file of its own; the round's checker reads
it as a part of its own; the engine mends it or sends it back once; and `save` puts it in the session document,
from which the page lists it in the Library. The tests run the real commands on made-up data: an escapement
(CONCEPT_WORD), which nothing else in the round names, so a leak is that word where it must not be."""

import json
import os
import re

import pytest

import examples
import folio
from examples import (
    CONCEPT_PLACES,
    CONCEPT_WORD,
    cme,
    concept_checked,
    concept_claim,
    concept_sentence,
    concept_text,
)
from test_author_claims import decided
from test_claims_checks import bank, checks, cited_round, claim, jsonl, read, rechecked, write
from test_claims_out import POINT
from test_finish_prepare import DAY, Next
from test_turn import DAY as TURN_DAY
from test_turn import Turns
from test_turn_case import SHAPES
from test_turn_labels import STOP, advance, finish
from test_turn_prepare import roles

ON = {"claims_first": True}
FILE = cme.CONCEPT_FILE
PLAYED = "2026-11-03"


def explain(folder, text=None, claims=None):
    """The author's explanation in `folder`, and its claims, which the bank would take."""
    write(folder, FILE, text or concept_text("case"))
    write(folder, "claims_concept.jsonl", jsonl(claims or [concept_claim(point=POINT)]))
    given_before = os.path.join(folder, "claims_to_check_concept.jsonl")
    if os.path.exists(given_before):  # a list once given is kept as it was given
        os.remove(given_before)


@pytest.fixture
def on(tmp_path):
    """A round prepared claims first, written and cited: its explanation belongs to the case."""
    nxt = Next(tmp_path).setup(config=ON)
    cited_round(nxt.p("next"))
    explain(nxt.p("next"))
    return nxt


def at(p, n):
    """How that sentence of the example explanation begins: what tells it from the others."""
    return "At the %s the" % CONCEPT_PLACES[4 * (p - 1) + n - 1]


def overstated(quoted, **more):
    return dict(
        {"kind": "overstated", "item": "case", "block": "case concept", "sentence": quoted}, **more
    )


def given(nxt):
    """The explanation packed in the prepared round, or None."""
    return nxt.payload().get("concept")


# ---------------------------------------------------------------- every round prepared ahead has one


@pytest.mark.parametrize("case, mcqs, focused", [(True, 1, 1), (False, 1, 1), (True, 0, 0)])
def test_every_round_prepared_ahead_has_one(tmp_path, case, mcqs, focused):
    nxt = Next(tmp_path).setup(config=dict(ON, case=case, mcqs=mcqs, focused=focused))
    folder = nxt.p("next")
    assert nxt.read_json("next", "plan.json")["under_the_hood"] is True
    (kid,) = re.findall(r"block: (\w+) concept", read(folder, FILE))
    assert kid == ("case" if case else "Q1")
    os.remove(os.path.join(folder, FILE))  # the lint asks for it, once the round is written
    r = nxt.run("keys", folder, "--plan", nxt.p("next", "plan.json"), ok=False)
    (line,) = [p for p in json.loads(r.stdout)["problems"] if FILE in p]
    assert "is missing" in line


def test_a_round_with_a_basis_question_has_one_too_on_another_item(tmp_path):
    nxt = Next(tmp_path).setup(config=dict(ON, focused=2))
    plan = nxt.read_json("next", "plan.json")
    plan["basis_question"] = {"why": "chance", "how": "turn one"}
    next(it for it in plan["items"] if it["slot"] == "focused")["basis_candidate"] = True
    nxt.write(os.path.join("next", "plan.json"), plan)
    files = examples.sealed_files(nxt.read_ledger(), plan)
    (basis,) = [
        k
        for k, h in cme.parse_key_headers(files["sealed_questions.md"], "x")[0].items()
        if h.get("basis")
    ]
    known = {"hc1"}
    assert cme.concept_expected(plan) and cme.concept_problems(files, plan, known) == []
    files[FILE] = concept_text(basis)
    (line,) = cme.concept_problems(files, plan, known)
    assert "it belongs to the basis question: another item, and another mechanism" in line
    assert basis not in line


@pytest.mark.parametrize(
    "config",
    [{"under_the_hood": False}, {"helpers": False}, {"claims_first": False}],
)
def test_a_round_has_none_with_the_setting_off_or_where_nobody_would_have_read_it(tmp_path, config):
    nxt = Next(tmp_path).setup(config=dict(ON, **config))
    plan = nxt.read_json("next", "plan.json")
    assert plan["under_the_hood"] is False
    assert not os.path.exists(nxt.p("next", FILE))
    if "under_the_hood" not in config:
        return
    folder = nxt.p("next")
    cited_round(folder)
    checks(folder)
    _, out = nxt.finish()
    assert out["stashed"] is True and "under_the_hood" not in out and given(nxt) is None
    # one written all the same is refused by the author's check, and would go nowhere
    explain(folder)
    r = nxt.run("keys", folder, "--plan", nxt.p("next", "plan.json"), ok=False)
    assert "this round has no Under the hood explanation: remove it" in r.stdout
    r = nxt.run("finish-prepare", "--work", nxt.path, ok=False)
    assert "remove it" in r.stdout and "not whole" not in r.stdout  # and no checker is asked for it


def test_a_round_written_at_the_session_has_none(tmp_path):
    t = Turns(tmp_path).setup(config=ON)
    t.begin()
    assert t.read_json("plan.json")["under_the_hood"] is False


# ---------------------------------------------------------------- sealed, from the author to the save


def learner(tmp_path, shape="questions_one_step", **config):
    t = Turns(tmp_path)
    shape = dict(SHAPES[shape], case=shape != "questions", session_minutes=60)
    t.init(today=TURN_DAY, config=dict(shape, **dict(ON, **config)))
    return t


def prepare(t, belongs="case", kept=None, until="prepared"):
    """The next round through `turn --prepare`, every helper played, up to the phase `until`; `kept`, a list,
    gets what each call printed."""
    kept = kept if kept is not None else []

    def call(*extra):
        r = t.turn("--prepare", *extra, ok=True, today=TURN_DAY if extra else None)
        kept.append(json.dumps(r, ensure_ascii=False))
        return r

    out = call("--store", t.store(), "--version", "3")
    for _ in range(10):
        nxt, folder = out["next"], t.p("next")
        if out["phase"] == until:
            break
        if nxt.get("fetch"):  # no bank yet: nothing comes
            out = call()
            continue
        said = [h["brief"] for h in nxt.get("helpers") or []]
        if out["phase"] == "prepare_writing":
            assert "Parts: all" in said[0]
            plan = examples_plan(t)
            for name, text in examples.sealed_files(t.read_ledger(), plan).items():
                write(folder, name, text)
            cited_round(folder)
            explain(folder, concept_text(belongs))
        elif out["phase"] == "prepare_checking":
            (brief,) = [b for b in said if "Part " in b]
            assert "Part concept: claims %s" % os.path.join(folder, "claims_to_check_") in brief
            assert "solve %s" % os.path.join(folder, "stems_concept") not in brief
            checks(folder)
        out = call()
    assert out["phase"] == until, out
    return out


def examples_plan(t):
    from test_first_message import any_topic

    plan = any_topic(t.read_ledger(), t.read_json("next", "plan.json"))
    t.write(os.path.join("next", "plan.json"), plan)
    return plan


def top_files(t):
    """{name: text} of the work folder's own files: all that the examiner is given to read, draft or send from.
    Left out: the two that `start` writes for `save` alone and nobody opens."""
    out = {}
    for name in sorted(os.listdir(t.path)):
        path = t.p(name)
        if os.path.isfile(path) and name not in (cme.CONCEPT_READY, cme.ROUND_CLAIMS_FILE):
            with open(path, encoding="utf-8") as fh:
                out[name] = fh.read()
    return out


def published(t):
    out = {}
    for folder, _, names in os.walk(t.p("publish")):
        for name in names:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = fh.read()
            if (
                name == "prepared.json"
            ):  # what is packed is letters by chance, three of which may be an id
                doc = json.loads(text)
                text = json.dumps({k: v for k, v in doc.items() if k not in ("payload", "claims")})
            out[os.path.relpath(os.path.join(folder, name), t.p("publish"))] = text
    return out


SAID = (CONCEPT_WORD, "How clocks work", "Clock school", "hc1")


def leaks(texts):
    return [(name, w) for name, text in texts.items() for w in SAID if w.lower() in text.lower()]


def new_session(t):
    t.publish()
    t.forget_job()


def test_nothing_of_it_reaches_the_examiner_before_the_save_and_the_library_has_it_after(tmp_path):
    t, printed = learner(tmp_path), []
    out = prepare(t, kept=printed)
    assert out["next"]["result"]["under_the_hood"] is True
    # the round's own claims are published for the learner's store, as the questions' are: nobody reads them
    texts = {k: v for k, v in published(t).items() if "claims" not in k}
    assert "data/prepared.json" in texts and leaks(texts) == []
    assert leaks({str(n): p for n, p in enumerate(printed)}) == []
    new_session(t)
    assert leaks(top_files(t)) == []
    shown = folio.run(tmp_path, store=t.store(), hash="library", today=TURN_DAY)
    assert leaks({"page": shown["text"]}) == [] and "kept here" in shown["seen"]

    out = t.begin()
    assert out["next"]["keep"]["prepared"]["used"] is True
    assert cme.CONCEPT_READY not in json.dumps(out) and "under_the_hood" not in json.dumps(out)
    seen = [out["phase"]]
    for _ in range(20):
        assert leaks({out["phase"]: json.dumps(out)}) == [], out["phase"]
        if out["phase"] == "reflection":
            break
        assert leaks(top_files(t)) == [], out["phase"]
        # not even in what is published before the save
        assert leaks(published(t)) == []
        out = advance(t, out, {})
        seen.append(out["phase"])
    assert {"asked", "case", "marking", "feedback", "saving", "reflection"} <= set(seen)

    doc = t.read_json("publish", "data", "sessions", "S0001.json")
    kept = doc["under_the_hood"]
    assert kept["item"] == "case" and kept["topic"] == next(
        it["topic"] for it in t.read_json("record.json")["items"] if it["type"] == "case"
    )
    assert kept["title"] == "how an escapement keeps time"
    assert kept["text"].startswith("An escapement is what this round's item turns on")
    assert kept["text"].count("\n\n") == 7 and "[" not in kept["text"]
    assert kept["sources"] == [
        {
            "title": "How clocks work",
            "by": "Clock school",
            "year": 2024,
            "link": "https://example.org/clocks",
            "expert": True,
        }
    ]
    assert CONCEPT_WORD not in doc["md"] if "md" in doc else True  # never in the chat's log
    (entry,) = t.read_json("publish", "data", "page.json")["library"]
    assert (entry["kind"], entry["title"], entry["text"]) == (
        "under_the_hood",
        "how an escapement keeps time",
        "",
    )
    assert entry["minutes"] == 3 and entry["topic"] == kept["topic"]
    page = t.read_json("publish", "data", "page.json")
    assert "lets a tooth" not in json.dumps(page)  # the page opens the session document for it
    state = json.dumps(t.read_json("publish", "data", "state.json"))
    assert CONCEPT_WORD not in state and "How clocks work" not in state

    t.publish()  # the learner's page on what the engine published
    fold = {"click": "#lib-note-0 summary", "wait": 500}
    shown = folio.run(tmp_path, [fold], store=t.store(), hash="library", today=TURN_DAY)
    assert "how an escapement keeps time" in shown["seen"] and "Mark as read" in shown["seen"]
    assert "At the pallet the escapement lets a tooth go by" in shown["seen"]
    assert 'href="https://example.org/clocks"' in shown.html("library-root")
    assert not re.search(r"\bhc\d|\[", shown.seen("library-root"))  # no claim ids
    finish(t, out)  # the reflection keeps it
    assert t.read_json("publish", "data", "sessions", "S0001.json")["under_the_hood"] == kept


def test_the_evidence_files_do_not_list_a_claim_that_only_the_explanation_cites(on):
    """The author filed it with the questions' claims: what it says is the explanation's all the same."""
    folder = on.p("next")
    wheel = claim("qc7", statement="A wheel with a bent tooth skips.", kind="mechanism")
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1"), claim("qc2"), wheel]))
    write(folder, FILE, concept_text("case").replace("[hc1]", "[hc1, qc7]", 3))
    checks(folder)
    verdicts = [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2", "qc7")]
    write(folder, "claims_verdicts_questions.jsonl", jsonl(verdicts))
    _, out = on.finish()
    assert out["stashed"] is True and out["checks"]["claims"]["confirmed"] == 3
    for name in cme.EVIDENCE_FOR.values():
        assert "bent tooth" not in on.payload()["files"][name]
    # once an item names it, it is that item's too
    kit = read(folder, "kit_questions.md")
    write(folder, "kit_questions.md", kit.replace("[qc2]", "[qc2, qc7]", 1))
    _, out = on.finish()
    assert "bent tooth" in on.payload()["files"]["evidence_questions.md"]


def test_a_finding_on_words_the_explanation_shares_with_a_kit_brings_no_word_of_it(on):
    """The checker names one place; the kit that says the same has the same fault. The examiner reads the
    sentence, which is in the kit, and nothing that the checker wrote of the explanation."""
    folder = on.p("next")
    said = "Oil the pivot of every widget twice [qc1]."
    write(folder, FILE, concept_text("case").replace(concept_sentence(3, 2), said))
    kit = read(folder, "kit_questions.md")
    block = "<!-- block: Q1 teach -->\n"
    write(folder, "kit_questions.md", kit.replace(block, block + said + "\n"))
    note = "the escapement paragraph says twice, the claim does not"
    checks(folder, findings={"concept": [overstated(said, note=note)]})
    back(
        on
    )  # it speaks of a treatment: nothing of the kind is taken out, and here it is the author's
    evidence = read(folder, "evidence_questions.md")
    assert "Oil the pivot of every widget twice" in evidence and CONCEPT_WORD not in evidence


# ---------------------------------------------------------------- the rule, as far as it can be counted


SEALED = {
    "sealed_questions.md": "<!-- key: Q1 -->\ntype: mcq\n<!-- /key -->\n"
    "<!-- key: Q2 -->\ntype: focused\n<!-- /key -->\n",
    "kit_questions.md": "## Q1\n",
    "sealed_case.md": "<!-- key: case -->\ntype: case\n<!-- /key -->\n",
    "kit_case.md": "## Reveal\n",
}


def flawed(text, known=("hc1",), **files):
    """What the lint says of an explanation in an otherwise written round."""
    written = dict(SEALED, **{FILE: text})
    plan = {
        "claims_first": True,
        "under_the_hood": True,
        "counts": {"mcqs": 1, "focused": 1, "case": 1},
    }
    found = cme.concept_problems(dict(written, **files), plan, set(known))
    for line in found:  # it names the file and counts: never its item, nor a word of it
        assert CONCEPT_WORD not in line and not re.search(r"\bcase\b|\bQ\d", line), line
    return found


GOOD = concept_text("case")
PARAGRAPHS = GOOD.split("\n\n")


@pytest.mark.parametrize(
    "text, says",
    [
        (concept_text("case", paragraphs=5), "words, at least 500"),
        (concept_text("case", paragraphs=14), "words, at most 1000"),
        (GOOD.replace("**Under the hood: ", "**Inside: "), "its first line is not its heading"),
        (GOOD.replace(PARAGRAPHS[1] + "\n\n", ""), "its first paragraph is not one or two"),
        (GOOD.replace(PARAGRAPHS[1], "### The item\n\n" + PARAGRAPHS[1]), "its first paragraph is"),
        (GOOD.replace(PARAGRAPHS[2], "A wheel is round."), "1 paragraph without a claim"),
        (
            GOOD.replace(at(1, 2), "It turns 5 times. " + at(1, 2)),
            "1 factual sentence without claim",
        ),
        (GOOD.replace(", so the", ",\nso the", 1), "a paragraph broken over several lines"),
        (GOOD.replace("tooth", "[tooth](https://x.org/a)", 1), "a link or a source line"),
        (GOOD.replace("\n<!-- /block", "\n\nSource: a book [hc1]\n<!-- /block"), "a source line"),
        (GOOD.replace("[hc1]", "[hc9]", 1), "1 claim id that no claims file holds"),
        (GOOD.replace("case concept", "Q7 concept"), "its block names no item of this round"),
        (GOOD.replace("case concept", "case.1 concept"), "not one whole block"),
        (GOOD.replace("case concept", "case hood"), "not one whole block"),
        (GOOD + GOOD.replace("case concept", "Q1 concept"), "not one whole block"),
        (GOOD.replace("<!-- /block -->", ""), "not one whole block"),
        (GOOD + "<!-- card: Q1 -->\nfact: a/b/c\n<!-- /card -->\n", "a card in it"),
    ],
)
def test_what_can_be_counted_is_refused(text, says):
    (line,) = flawed(text)
    assert says in line and FILE in line and "rule 17" in line


def test_a_round_half_written_is_not_asked_for_it_yet():
    plan = {"claims_first": True, "under_the_hood": True, "counts": {"mcqs": 1, "case": 1}}
    for name in SEALED:
        files = {k: v for k, v in SEALED.items() if k != name}
        assert cme.concept_problems(files, plan, {"hc1"}) == [], name
    (line,) = cme.concept_problems(SEALED, plan, {"hc1"})
    assert "is missing" in line
    # only the questions, and no case in the plan
    short = {k: v for k, v in SEALED.items() if "questions" in k}
    (line,) = cme.concept_problems(short, dict(plan, counts={"mcqs": 1}), {"hc1"})
    assert "is missing" in line


def test_an_explanation_in_form_passes_and_headings_are_allowed():
    assert flawed(GOOD) == [] and 500 <= cme.concept_words(cme.concept_block(GOOD)[1]) <= 1000
    parts = GOOD.split("\n\n")
    parts[4] = "### What the wheel does\n\n" + parts[4]
    assert flawed("\n\n".join(parts)) == []
    # its heading and its claim ids are no words of it
    words = cme.concept_words(cme.concept_block(GOOD)[1])
    more = GOOD.replace("keeps time", "keeps time " * 30).replace("[hc1]", "[hc1, hc2, hc3]")
    assert cme.concept_words(cme.concept_block(more)[1]) == words


@pytest.mark.parametrize("name", ["kit_questions.md", "kit_case.md", "sealed_case.md"])
def test_nothing_of_it_stands_in_a_kit_or_a_key(name):
    for text, says in (
        ("## Under the hood\nA note.\n", "an 'Under the hood' section or block"),
        ("<!-- block: Q1 hood -->\nA note.\n<!-- /block -->\n", "section or block"),
        (GOOD, "section or block"),
        ("A tooth goes by [hc1].\n", "a claim of the explanation's own"),
    ):
        found = flawed(GOOD, **{name: SEALED[name] + text})
        assert found and says in found[0] and name in found[0], text
    card = "<!-- card: Q1 -->\nfact: a/b/c\nclaims: hc1\n<!-- /card -->\n"
    (line,) = flawed(GOOD, **{name: SEALED[name] + card})
    assert "the explanation never becomes a card" in line


def test_the_authors_own_check_enforces_it_and_names_nothing(on):
    folder = on.p("next")
    decided(on)
    lint = ("keys", folder, "--plan", os.path.join(folder, "plan.json"))
    ok = json.loads(on.run(*lint).stdout)
    assert ok["ok"] is True
    write(folder, FILE, concept_text("case", paragraphs=3))
    r = on.run(*lint, ok=False)
    (line,) = json.loads(r.stdout)["problems"]
    assert "at least 500" in line and CONCEPT_WORD not in r.stdout
    # an abbreviation is a judgement call here too: it is read by itself
    write(folder, FILE, GOOD.replace("the wheel turns", "the QZX turns", 1))
    out = json.loads(on.run(*lint, ok=False).stdout)
    assert "abbreviation" in json.dumps(out["review"]) and "QZX" in read(folder, "lint.md")


# ---------------------------------------------------------------- what its check finds


def test_it_is_checked_as_a_part_of_its_own_without_a_solver(on):
    folder = on.p("next")
    checks(folder)
    assert not os.path.exists(os.path.join(folder, "stems_concept.md"))
    assert [
        c["id"] for c in cme.checks_lines(os.path.join(folder, "claims_to_check_concept.jsonl"))
    ] == ["hc1"]
    assert cme.checks_missing(folder, FILE) == []
    os.remove(os.path.join(folder, "item_check_concept.jsonl"))
    r = on.run("finish-prepare", "--work", on.path, ok=False)
    assert "item_check_concept.jsonl in" in r.stdout or "not whole" in r.stdout
    assert not on.stashed()


def test_a_bank_claim_that_a_search_found_is_read_again_by_the_first_part_that_cites_it(tmp_path):
    from test_claims_search import bundle, claims, say, search

    nxt = Next(tmp_path).setup(config=ON)
    folder, cid = nxt.p("next"), "lib-1-aaaa"
    claims(nxt)
    claims(nxt, "--fetched")
    bundle(nxt, [say(cid, "Sprockets are oiled.", "contested", point=POINT)])
    search(nxt, "sprocket", item=1)
    cited_round(folder)
    explain(folder, GOOD.replace(concept_sentence(6, 1), "A sprocket is oiled [%s]." % cid))

    def reads():
        return [[c["id"] for c in cme.checks_rereads(folder, s)] for s in cme.CHECKED_FILES]

    assert reads() == [[], [], [cid]]
    checks(folder)
    _, out = nxt.finish()
    assert out["stashed"] is True and "A sprocket is oiled." in given(nxt)["text"]
    assert (
        out["claims_out"]["readings"]["agree"] == 1
    )  # a reading of the bank's claim, as any part's
    assert cid not in nxt.payload()["files"]["evidence_questions.md"]
    kit = read(folder, "kit_case.md")
    write(folder, "kit_case.md", kit.replace("[cc1]", "[cc1, %s]" % cid, 1))
    os.remove(os.path.join(folder, "claims_to_check_concept.jsonl"))
    assert reads() == [[], [cid], []]


def test_an_overstated_sentence_is_narrowed_and_nothing_is_printed_of_it(on):
    folder, was = on.p("next"), "Here the escapement always lets a tooth of its wheel go by [hc1]."
    now = was.replace("always ", "")
    write(folder, FILE, GOOD.replace(concept_sentence(2, 3), was))
    checks(folder, findings={"concept": [overstated(was, narrowed=now, note="always is mine")]})
    r, out = on.finish()
    assert out["stashed"] is True and out["under_the_hood"] is True
    assert (out["checks"]["narrowed"], out["checks"]["cut"]) == (0, 0) and "warnings" not in out
    assert out["checks"]["findings"] == {}
    text = given(on)["text"]
    assert now.replace(" [hc1]", "") in text and "always" not in text
    assert CONCEPT_WORD not in r.stdout


@pytest.mark.parametrize("named", [{}, {"item": "Q1", "block": "the explanation"}, {"block": None}])
def test_one_without_a_narrower_sentence_is_taken_out_whatever_its_checker_calls_it(on, named):
    folder, was = on.p("next"), concept_sentence(7, 4)
    checks(folder, findings={"concept": [overstated(was, **named)]})
    _, out = on.finish()
    assert out["stashed"] is True and at(7, 4) not in given(on)["text"]
    assert at(7, 3) in given(on)["text"]


@pytest.mark.parametrize("verdict", ["unreachable", "changed", "overstated"])
def test_a_sentence_on_a_claim_not_confirmed_is_taken_out(on, verdict):
    """An `unreachable` claim is shown to the examiner elsewhere, who qualifies what rests on it. Here nobody does."""
    folder = on.p("next")
    explain(
        folder,
        GOOD.replace(concept_sentence(7, 4), concept_sentence(7, 4).replace("[hc1]", "[hc2]")),
        [concept_claim(), concept_claim("hc2", statement="The wheel turns evenly.")],
    )
    checks(folder)
    concept_checked(folder, verdicts={"hc2": {"verdict": verdict, "says": "x", "tried": "x"}})
    _, out = on.finish()
    assert out["stashed"] is True and out["under_the_hood"] is True
    assert at(7, 4) not in given(on)["text"] and at(7, 3) in given(on)["text"]


def test_a_sentence_keeps_its_place_on_the_claims_that_hold_it(on):
    """The checker leaves out the id of the claim whose page he could not read."""
    folder, was = on.p("next"), concept_sentence(7, 4).replace("[hc1]", "[hc1, hc2]")
    explain(
        folder,
        GOOD.replace(concept_sentence(7, 4), was),
        [concept_claim(), concept_claim("hc2", statement="The wheel turns evenly.")],
    )
    found = dict(overstated(was, narrowed=was.replace(", hc2", "")), kind="unsupported")
    checks(folder, findings={"concept": [found]})
    concept_checked(folder, [found], {"hc2": {"verdict": "unreachable", "tried": "x"}})
    _, out = on.finish()
    assert out["stashed"] is True and at(7, 4) in given(on)["text"]
    # without his line it rests on that claim too, and goes
    write(folder, FILE, GOOD.replace(concept_sentence(7, 4), was))
    concept_checked(folder, (), {"hc2": {"verdict": "unreachable", "tried": "x"}})
    _, out = on.finish()
    assert out["stashed"] is True and at(7, 4) not in given(on)["text"]


def test_a_textbook_is_enough_for_a_mechanism_and_not_for_a_figure(on):
    folder = on.p("next")
    figure = concept_claim("hc2", statement="Give a widget 5 mg of oil a day.", kind="dose", tier=3)
    explain(
        folder,
        GOOD.replace(concept_sentence(7, 4), "A widget gets 5 mg of oil a day [hc2]."),
        [concept_claim(), figure],
    )
    checks(folder)
    back(on)  # a sentence on a dose is never taken out: here it is the author's
    assert "5 mg of oil" in read(folder, cme.CONCEPT_EVIDENCE)
    write(folder, FILE, GOOD)
    rechecked(folder)
    _, out = on.finish("--revised")
    assert out["under_the_hood"] is True and "5 mg of oil" not in given(on)["text"]


def test_a_dose_its_page_gives_otherwise_goes_back_as_anywhere_and_is_never_given(on):
    folder, wrong = on.p("next"), {"hc2": {"verdict": "changed", "says": "50 mg"}}
    figure = concept_claim("hc2", statement="Give a widget 5 mg of oil a day.", kind="dose", tier=1)
    explain(
        folder,
        GOOD.replace(concept_sentence(4, 1), "A widget gets 5 mg of oil a day [hc2]."),
        [concept_claim(), figure],
    )
    checks(folder)
    concept_checked(folder, verdicts=wrong)
    _, out = on.finish()
    assert out["stashed"] is False and out["revise"] is True
    assert "5 mg of oil" in read(folder, FILE) and "50 mg" in read(folder, cme.CONCEPT_EVIDENCE)
    # the author leaves it, and its page still says otherwise: now it is taken out
    runs = concept_checked(folder, again=True)
    assert runs == {
        "claims": 0,
        "solver": False,
        "item": False,
    }  # as it was, and nothing in it to solve
    rechecked(folder)
    write(folder, "claims_to_check_concept.jsonl", jsonl([figure]))
    write(folder, "claims_verdicts_concept.jsonl", jsonl([dict(wrong["hc2"], id="hc2")]))
    _, out = on.finish("--revised")
    assert out["stashed"] is True and "5 mg" not in json.dumps(given(on))


@pytest.mark.parametrize("leaned", [False, True])
def test_a_bank_claim_whose_page_could_not_be_read_is_no_ground_for_a_sentence_of_it(on, leaned):
    """The bank lets it teach, and an examiner would qualify what rests on it: here nobody would."""
    folder = on.p("next")
    held = bank("b1", "checked", statement="A wheel has a rim.", reread=True, kind="mechanism")
    held["uses"] = {"key": False, "teach": True, "card": False, "why": []}
    doc = {"kind": "claims_plan", "items": [{"item": 1, "slot": "mcq", "claims": [held]}]}
    write(folder, "claims_plan.json", json.dumps(doc))
    text = GOOD.replace(concept_sentence(7, 3 if leaned else 4), "A wheel has a rim [b1].")
    if leaned:  # and then it cannot go by itself
        text = text.replace(concept_sentence(7, 4), "It is what the next tooth is held by [hc1].")
    explain(folder, text)
    checks(folder)
    rows = [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2")]
    rows.append({"id": "b1", "verdict": "unreachable", "tried": "refused: example.org"})
    write(folder, "claims_verdicts_questions.jsonl", jsonl(rows))
    if not leaned:
        _, out = on.finish()
        assert out["stashed"] is True and "has a rim" not in given(on)["text"]
        return
    back(on)
    evidence = read(folder, cme.CONCEPT_EVIDENCE)
    assert "a sentence on a claim that was not confirmed on its page" in evidence
    assert "what follows may lean on it" in evidence and "A wheel has a rim" in evidence
    rechecked(folder)  # it is still there after the revision: the round goes without
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["under_the_hood"] is False and given(on) is None


# ---------------------------------------------------------------- back to the author, once


def back(nxt):
    r, out = nxt.finish()
    assert out["stashed"] is False and out["revise"] is True and not nxt.stashed()
    assert CONCEPT_WORD not in r.stdout and "xplanation" not in r.stdout
    return out


def five_cut():
    """Findings that leave the example explanation under 500 words: its last sentences, on which nothing leans."""
    return [overstated(concept_sentence(*at)) for at in ((6, 4), (7, 1), (7, 2), (7, 3), (7, 4))]


def test_one_left_too_short_goes_back_and_is_written_out_again(on):
    folder = on.p("next")
    checks(folder, findings={"concept": five_cut()})
    back(on)
    evidence = read(folder, cme.CONCEPT_EVIDENCE)
    assert "What the mending left: " in evidence and "words, at least 500" in evidence
    assert evidence.count("### Mended: ") == 5
    for name in cme.EVIDENCE_FOR.values():
        assert CONCEPT_WORD not in read(folder, name)
    write(folder, FILE, GOOD)  # the author writes it out again
    rechecked(folder)
    _, out = on.finish("--revised")
    assert out["stashed"] is True and out["under_the_hood"] is True
    assert at(7, 4) in given(on)["text"]


def test_what_follows_a_sentence_keeps_it_in_and_it_goes_back(on):
    """Without the sentence before it, `It` would speak of something else."""
    folder = on.p("next")
    leans = "It is then held by the next tooth [hc1]."
    write(folder, FILE, GOOD.replace(concept_sentence(5, 3), leans))
    checks(folder, findings={"concept": [overstated(concept_sentence(5, 2))]})
    back(on)
    evidence = read(folder, cme.CONCEPT_EVIDENCE)
    assert "what follows may lean on it" in evidence and at(5, 2) in evidence


def test_a_concept_just_had_goes_back(on):
    folder = on.p("next")
    checks(folder, findings={"concept": [{"kind": "repeated_concept", "note": "as Q2 asks"}]})
    back(on)
    assert "a concept the learner has just had" in read(folder, cme.CONCEPT_EVIDENCE)


@pytest.mark.parametrize("kind", ["undefined_term", "made_up_kind", None])
def test_any_other_finding_on_it_is_its_authors_since_no_examiner_reads_it(on, kind):
    checks(on.p("next"), findings={"concept": [{"kind": kind, "note": "a thought"}]})
    out = back(on)
    assert "unknown_kinds" not in out["checks"] and out["checks"]["findings"] == {}


def after_the_revision(nxt, findings, text=None):
    """The round goes back for its key, and the re-check finds `findings` in the explanation."""
    folder = nxt.p("next")
    checks(folder, verdicts={"qc1": "changed"})
    back(nxt)
    if text:
        write(folder, FILE, text)
    rechecked(folder, {"concept": findings})
    r, out = nxt.finish("--revised")
    assert out["stashed"] is True and CONCEPT_WORD not in r.stdout
    return out


def test_after_the_one_revision_a_short_one_is_kept_and_a_faulty_one_left_out(on):
    out = after_the_revision(on, five_cut())
    assert out["under_the_hood"] is True and len(given(on)["text"].split()) < 500
    assert not any("goes without" in w for w in out["warnings"])


@pytest.mark.parametrize("why", ["a fault nobody settled", "less than half is left"])
def test_what_is_still_wrong_then_leaves_the_round_without_one(on, why):
    found = [{"kind": "repeated_concept", "note": "x"}]
    if why == "less than half is left":
        found = [overstated(concept_sentence(p, n)) for p in range(3, 8) for n in range(1, 5)]
    out = after_the_revision(on, found)
    assert out["under_the_hood"] is False and given(on) is None
    (line,) = [w for w in out["warnings"] if "goes without its Under the hood explanation" in w]
    assert "was not settled in the one revision" in line
    # and the plan packed with it holds no sign of an explanation to come
    assert on.payload()["files"].keys() == set(cme.PREPARED_FILES)


def test_a_round_nobody_checked_goes_without_one(on):
    write(on.p("next"), FILE, concept_text("case", paragraphs=2))  # nothing is asked of it then
    for name in cme.EVIDENCE_FOR.values():
        write(on.p("next"), name, "")
    _, out = on.finish("--no-evidence")
    assert out["stashed"] is True and out["under_the_hood"] is False and given(on) is None
    assert any("no checker has read it" in w for w in out["warnings"])


def test_the_usage_record_counts_it_by_kind(tmp_path):
    t = learner(tmp_path)
    prepare(t, until="prepare_checking")
    checks(t.p("next"), findings={"concept": five_cut()})
    out = t.turn("--prepare")
    assert roles(out["next"]) == [("author", True, None)]
    cost = t.read_json("next", cme.PREP_COST_FILE)
    assert cost["sent_back"] == {"explanation": 1} and cost["settled"] == 5
    assert "explanation" in cme.SENT_BACK_KINDS and "repeated_concept" in cme.SENT_BACK_KINDS


# ---------------------------------------------------------------- what its checker did not read


def test_an_explanation_changed_after_its_check_is_read_again(tmp_path):
    """The lint stops the round for a kit after the checks, and the author mends more than that."""
    t = learner(tmp_path)
    folder = t.p("next")
    prepare(t, until="prepare_checking")
    checks(folder, findings={"concept": [overstated(concept_sentence(7, 4))]})
    whole = read(folder, "kit_case.md")
    write(folder, "kit_case.md", whole.replace("## Reading", "## Pointers"))
    out = t.turn("--prepare")
    assert "Parts: headers" in out["next"]["helpers"][0]["brief"]
    assert at(7, 4) not in read(folder, FILE)  # mended already: still what the checker read
    write(folder, "kit_case.md", whole)
    assert cme.checks_missing(folder, FILE) == []
    write(folder, FILE, read(folder, FILE).replace("turns evenly", "turns very evenly", 1))
    assert cme.checks_missing(folder, FILE) == ["item"]
    out = t.turn("--prepare")
    assert out["phase"] == "prepare_checking"
    (brief,) = [h["brief"] for h in out["next"]["helpers"]]
    assert "Part concept: item" in brief and "Part case" not in brief and "Part q" not in brief
    concept_checked(folder)
    out = t.turn("--prepare")
    assert out["phase"] == "prepared" and out["next"]["result"]["under_the_hood"] is True


def test_it_is_read_again_after_the_revision_too_and_each_stop_is_counted(tmp_path):
    """The lint stops the round for the explanation itself, twice: two texts, two stops. After the revision it
    stops no round, and a text changed since it was read is read again."""
    t = learner(tmp_path)
    folder = t.p("next")
    prepare(t, until="prepare_checking")
    checks(folder, verdicts={"qc1": "changed"})
    for n in (3, 4):
        write(folder, FILE, concept_text("case", paragraphs=n))
        concept_checked(folder)  # whatever he says of it, it is under 500 words
        out = t.turn("--prepare")
        assert "Parts: headers" in out["next"]["helpers"][0]["brief"]
    write(folder, FILE, GOOD)
    concept_checked(folder, [{"kind": "repeated_concept", "note": "x"}])
    assert roles(t.turn("--prepare")["next"]) == [("author", True, None)]
    write(folder, FILE, GOOD.replace("turns evenly", "turns on evenly", 1))
    t.turn("--prepare")  # he is done: the re-check
    rechecked(folder)
    cost = t.read_json("next", cme.PREP_COST_FILE)
    assert cost["sent_back"] == {"claim_changed": 1, "kit": 2, "repeated_concept": 1}
    write(folder, FILE, GOOD.replace("turns evenly", "turns very evenly", 1))
    assert cme.checks_missing(folder, FILE, revised=True) == ["item"]
    out = t.turn("--prepare")
    (brief,) = [h["brief"] for h in out["next"]["helpers"]]
    assert "Part concept: item" in brief and "Part case" not in brief and "Part q" not in brief
    assert cme.checks_missing(folder, FILE, revised=True) == ["item"]
    concept_checked(folder)
    out = t.turn("--prepare")
    assert out["phase"] == "prepared" and out["next"]["result"]["under_the_hood"] is True


def test_the_explanation_is_cleared_with_the_drafts_of_an_earlier_plan(tmp_path):
    t = learner(tmp_path)
    prepare(t, until="prepare_checking")
    checks(t.p("next"))
    past = cme.CONCEPTS_PAST  # the plan's own: written anew with each
    assert len([n for n in os.listdir(t.p("next")) if "concept" in n and n != past]) == 7
    os.remove(t.p("next", "plan.json"))
    t.turn("--prepare")
    left = os.listdir(t.p("next"))
    assert "plan.json" in left
    assert not [n for n in left if "concept" in n and n != past], left


# ---------------------------------------------------------------- at the save


def test_its_sources_are_named_once_each_and_linked_only_where_that_is_a_web_address(tmp_path):
    folder = str(tmp_path)
    guide = {"title": "Guide", "body": "Society", "year": 2025}
    rows = [
        concept_claim("hc1", url="https://x.org/a#one"),
        concept_claim("hc2", url="https://x.org/a#two"),  # another place on the same page
        concept_claim("hc3", url="https://x.org/b"),  # another page of the same book
        concept_claim("hc4", tier=1, source=guide, url="file:///home/me/guide.pdf"),
        concept_claim("hc5", tier=1, source={"body": "Agency"}, url=" http://y.org "),
        concept_claim("hc6", source={}),
        concept_claim("hc7", source=dict(guide, title="Not cited")),
    ]
    text = GOOD.replace("[hc1]", "[hc4, hc1]", 1)
    for n, c in enumerate(("hc2", "hc3", "hc5", "hc6", "hc9"), 2):
        text = text.replace(concept_sentence(n, 1), concept_sentence(n, 1, c))
    explain(folder, text, rows)
    doc = cme.concept_ready(folder)
    clocks = {"title": "How clocks work", "by": "Clock school", "year": 2024, "expert": True}
    assert doc["sources"] == [
        {"title": "Guide", "by": "Society", "year": 2025, "link": None},
        dict(clocks, link="https://x.org/a#one"),
        dict(clocks, link="https://x.org/b"),
        {"title": "Agency", "by": None, "year": None, "link": "http://y.org"},
    ]
    assert (doc["v"], doc["item"]) == (1, "case") and "hc" not in doc["text"]


def stop_before_the_case(t):
    out = t.begin()
    out = advance(t, out, {})
    assert out["phase"] == "asked"
    while out["phase"] != "case":
        out = advance(t, out, {})
    out = t.turn("--label", "end-round", input=STOP)
    return finish(t, out)


@pytest.mark.parametrize("belongs, has", [("case", False), ("Q1", True)])
def test_a_round_stopped_before_its_item_keeps_it_sealed(tmp_path, belongs, has):
    t = learner(tmp_path)
    prepare(t, belongs)
    new_session(t)
    seen = stop_before_the_case(t)
    doc = t.read_json("publish", "data", "sessions", "S0001.json")
    library = t.read_json("publish", "data", "page.json")["library"]
    assert ("under_the_hood" in doc) is has and len(library) == has
    if not has:
        assert leaks({str(n): json.dumps(o) for n, (_, o) in enumerate(seen)}) == []
        assert leaks({k: v for k, v in published(t).items() if "claims" not in k}) == []
        assert leaks(top_files(t)) == []


def played(nxt, *parts):
    """The prepared round started and saved with the items of `parts`, each graded by its key."""
    nxt.publish()
    nxt.forget_job()
    nxt.start(PLAYED)
    keys = {"questions": ("Q1", "Q2", "Q3"), "case": ("case",)}
    kinds = [it["slot"] for it in nxt.read_json("plan.json")["items"]]
    asked = [k for p in parts or ("questions", "case") for k in keys[p]]
    asked = [k for k in asked if k == "case" or int(k[1:]) <= len(kinds) - kinds.count("case")]
    marks = [dict({"key": k, "mastery": 4, "confidence": "sure"}) for k in asked]
    for m, it in zip(
        marks, [x for x in nxt.read_json("plan.json")["items"] if x["slot"] != "case"]
    ):
        if it["slot"] == "mcq" and m["key"] != "case":
            m["correct"] = True
    nxt.write("round.json", {"title": "A round", "items": marks, "gaps": []})
    nxt.write("answers.md", "<!-- answers: questions -->\nQ1 B\n<!-- /answers -->\n")
    nxt.write("feedback.md", "Feedback text")
    return save_again(nxt)


def save_again(nxt):
    r = nxt.run("--today", PLAYED, "save", "--work", nxt.path, "--at", "2026-11-03T08:15:00Z")
    assert CONCEPT_WORD not in r.stdout
    return r, json.loads(r.stdout)


@pytest.mark.parametrize("parts, n", [((), 4), (("questions",), 2)])
def test_its_claims_go_to_the_learners_bank_only_with_it(tmp_path, parts, n):
    from test_claims_submit import submission, write_round

    nxt = Next(tmp_path).setup(config=dict(ON, claims_bank="page"))
    write_round(nxt, "ALPHA")
    explain(nxt.p("next"))
    concept_checked(nxt.p("next"))
    _, out = nxt.finish()
    assert out["claims_out"]["written"] == 4
    _, out = played(nxt, *parts)
    doc, text = submission(nxt)
    assert len(doc["claims"]) == n and ("a tooth of its wheel" in text) is (n == 4)
    assert ("under_the_hood" in out) is (n == 4)


def test_the_save_run_again_gives_the_same_and_another_rounds_is_never_taken(on):
    checks(on.p("next"))
    on.finish()
    _, out = played(on)
    assert out["under_the_hood"] is True
    first = on.read_json("publish", "data", "sessions", "S0001.json")["under_the_hood"]
    assert save_again(on)[1]["under_the_hood"] is True
    assert on.read_json("publish", "data", "sessions", "S0001.json")["under_the_hood"] == first
    held = on.read_json(cme.CONCEPT_READY)
    on.write(cme.CONCEPT_READY, dict(held, key="0" * 64))  # left by another round
    assert "under_the_hood" not in save_again(on)[1]


def test_a_round_started_again_without_the_prepared_round_drops_it(on):
    checks(on.p("next"))
    on.finish()
    on.publish()
    on.forget_job()
    on.start(PLAYED)
    assert os.path.isfile(on.p(cme.CONCEPT_READY))
    on.run("--today", PLAYED, "start", "--work", on.path, "--no-prepared")
    assert not os.path.exists(on.p(cme.CONCEPT_READY))


def test_turned_off_before_the_save_it_stays_sealed(on):
    checks(on.p("next"))
    on.finish()
    _, out = played(on)
    assert out["under_the_hood"] is True
    info = on.read_json("work.json")
    info["prefs"] = {"extras": {"under_the_hood": False, "updated": "2026-11-03T07:00:00Z"}}
    on.write("work.json", info)
    _, out = save_again(on)
    assert "under_the_hood" not in out
    assert "under_the_hood" not in on.read_json("publish", "data", "sessions", "S0001.json")
    assert on.read_json("publish", "data", "page.json")["library"] == []


def test_it_never_becomes_a_card(on):
    """Nothing of it is in a kit, where alone a card can be, and the lint refuses one in its own file."""
    folder = on.p("next")
    card = "<!-- card: case -->\nfact: clock/escapement/tooth\ncloze: {{c1::one}} tooth\n<!-- /card -->\n"
    write(folder, FILE, GOOD + card)
    r = on.run("keys", folder, "--plan", os.path.join(folder, "plan.json"), ok=False)
    assert "a card in it: it never becomes one" in r.stdout
    write(folder, FILE, GOOD)
    checks(folder)
    on.finish()
    _, out = played(on)
    assert "cards" not in out and DAY < PLAYED


# ---------------------------------------------------------------- what the review of #930 found


def tied_to_a_question(nxt, text=None):
    folder = nxt.p("next")
    explain(folder, text or concept_text("Q1"))
    return folder


@pytest.mark.parametrize("where", ["its claims file", "its kit", "its card", "nowhere"])
def test_an_explanation_on_a_question_cites_no_claim_of_the_case(on, where):
    """A round stopped before the case gives it: a source of the case's would tell of the case."""
    cid = {"its claims file": "cc9", "nowhere": "qc1"}.get(where, "qc2")
    folder = tied_to_a_question(on, concept_text("Q1").replace("[hc1]", "[hc1, %s]" % cid, 1))
    write(
        folder, "claims_case.jsonl", jsonl([claim("cc1"), claim("cc9")])
    )  # that one is cited nowhere
    kit = read(folder, "kit_case.md")
    if where == "its kit":
        write(folder, "kit_case.md", kit.replace("[cc1]", "[cc1, qc2]", 1))
    if where == "its card":
        card = "\n<!-- card: case -->\nfact: a/b/c\nclaims: qc2\n<!-- /card -->\n"
        write(folder, "kit_case.md", kit + card)
    r = on.run("keys", folder, "--plan", on.p("next", "plan.json"), ok=False)
    said = [p for p in json.loads(r.stdout).get("problems") or [] if FILE in p]
    assert ["a claim of the case's" in p for p in said] == [True] * (where != "nowhere")


@pytest.mark.parametrize(
    "was, now, refused",
    [
        ("keeps time**", "keeps time [hc1]**", True),
        ("keeps time**", "keeps 90 beats**", True),
        ("keeps time**", "always keeps time**", True),
        ("keeps time**", "reads B12 and COVID-19**", False),
        ("\n\nAt the", "\n\n### 3 wheels\n\nAt the", True),
        ("\n\nAt the", "\n\n**The main wheel**\n\nAt the", True),
        ("\n\nAt the", "\n\n### The wheel\n\nAt the", False),
    ],
)
def test_the_title_and_the_headings_hold_no_id_figure_or_word_of_rank(was, now, refused):
    found = flawed(GOOD.replace(was, now, 1))
    assert ["in its title or a heading" in line for line in found] == [True] * refused


def test_a_heading_goes_with_the_paragraph_that_was_under_it(on):
    """The engine never takes out the last sentence under a heading: that goes back. The author may."""
    folder, parts = on.p("next"), concept_text("case", paragraphs=9).split("\n\n")
    lone = "The strike is a wheel too [hc1]."
    under = ["### Striking", "#### Inside it", lone, "### Going"]
    write(folder, FILE, "\n\n".join(parts[:4] + under + parts[4:]))
    checks(folder, findings={"concept": [overstated(lone)]})
    back(on)
    under.remove(lone)
    write(folder, FILE, "\n\n".join(parts[:4] + under + parts[4:]))
    rechecked(folder)
    _, out = on.finish("--revised")
    text = given(on)["text"]
    assert out["stashed"] is True and "### Going\n\nAt the" in text
    assert "Striking" not in text and "Inside it" not in text and "\n\n\n" not in text


@pytest.mark.parametrize("flaw", ["short", "gone", "no block"])
def test_after_the_revision_a_flaw_of_form_costs_the_explanation_and_never_the_round(on, flaw):
    folder = on.p("next")
    checks(folder, findings={"concept": five_cut()})
    back(on)
    text = {"short": concept_text("case", paragraphs=3), "gone": "", "no block": "A text."}[flaw]
    write(folder, FILE, text)
    rechecked(folder)
    r, out = on.finish("--revised")
    assert out["stashed"] is True and out["under_the_hood"] is False and given(on) is None
    assert any("goes without its Under the hood explanation" in w for w in out["warnings"])


def test_a_claim_cut_from_the_explanation_is_in_no_evidence_file_wherever_it_was_filed(on):
    folder = on.p("next")
    wheel = claim("qc7", statement="A bent tooth rattles.", kind="mechanism")
    write(folder, "claims_questions.jsonl", jsonl([claim("qc1"), claim("qc2"), wheel]))
    said = "A bent tooth rattles [qc7]."
    write(folder, FILE, GOOD.replace(concept_sentence(7, 4), said))
    checks(folder, findings={"concept": [overstated(said)]})
    verdicts = [{"id": i, "verdict": "confirmed"} for i in ("qc1", "qc2", "qc7")]
    write(folder, "claims_verdicts_questions.jsonl", jsonl(verdicts))
    for _ in range(2):  # run again, it is cited nowhere at all
        _, out = on.finish()
        assert out["stashed"] is True, read(folder, cme.CONCEPT_EVIDENCE)
        assert "bent tooth" not in json.dumps(given(on))
        for name in cme.EVIDENCE_FOR.values():
            assert "bent tooth" not in on.payload()["files"][name]


def test_a_figure_no_claim_of_it_holds_is_counted_in_a_warning(on):
    folder = on.p("next")
    said = "The wheel turns 7 times an hour [hc1]."
    write(folder, FILE, concept_text("case", paragraphs=8).replace(concept_sentence(3, 2), said))
    checks(folder)
    r, out = on.finish()
    (line,) = [w for w in out["warnings"] if "a figure or a word of rank" in w]
    assert "1 sentence" in line and "turns 7" not in r.stdout
    dose = concept_claim("hc2", statement="Give a widget 5 mg of oil a day.", kind="dose", tier=1)
    explain(folder, GOOD, [concept_claim(), dose])
    decided(on)
    keys = on.run("keys", folder, "--plan", on.p("next", "plan.json"))
    assert "the figure of hc2 is read once only" in keys.stdout


def test_an_item_with_something_set_aside_keeps_its_explanation_off_the_page(tmp_path):
    """Nobody reads the text for what the learner was not to be told (#938)."""
    work, held = str(tmp_path), {"v": 1, "item": "Q1", "title": "T", "text": "X", "sources": []}
    write(work, cme.CONCEPT_READY, json.dumps(dict(held, key="k")))
    write(work, "plan.json", json.dumps({"prepared": {"used": True, "concept": "k"}}))
    st = {"config": dict(cme.DEFAULT_CONFIG), "profile": {}}
    element = {"element": "Oil the pivot", "mark": "missed"}
    rnd = {"items": [{"key": "Q1", "topic": "WID-01", "rubric": [element]}]}
    assert cme.concept_given(work, st, rnd)["title"] == "T"
    warnings = []
    element.update(changes=cme.NOTHING, without="Nothing would have changed.")
    assert cme.elements_aside(rnd["items"][0])
    assert cme.concept_given(work, st, rnd, warnings) is None and len(warnings) == 1


@pytest.mark.parametrize("text, given_", [("Torvin is a ring.", False), ("A ring swells.", True)])
def test_one_that_names_an_optional_action_stays_off_the_page(tmp_path, text, given_):
    """The feedback advises nobody to do it (#939). An optional action alone keeps nothing off: most items have one."""
    work = str(tmp_path)
    held = {"v": 1, "item": "Q1", "title": "T", "text": text, "sources": [], "key": "k"}
    write(work, cme.CONCEPT_READY, json.dumps(held))
    write(work, "plan.json", json.dumps({"prepared": {"used": True, "concept": "k"}}))
    st = {"config": dict(cme.DEFAULT_CONFIG), "profile": {}}
    element = {"element": "measure torvin", "optional": True, "mark": "not done"}
    rnd = {"items": [{"key": "Q1", "topic": "WID-01", "rubric": [element]}]}
    assert cme.elements_aside(rnd["items"][0])[0]["optional"] is True
    assert bool(cme.concept_given(work, st, rnd)) is given_


# ---------------------------------------------------------------- beside the checks of the items (#939, #943)


def with_an_action(folder, *more):
    """The case's rubric asks for one thing more, on a claim of its own, and then for `more`, each on cc1."""
    text = read(folder, "sealed_case.md")
    line = "- do [cc9]: oil the hinge || it sticks :: Oil it\n"
    line += "".join("- do [cc1]: %s || it stops :: %s\n" % (x, x.capitalize()) for x in more)
    text = re.sub(r"(<!-- rubric: case -->\n(?:Stage 1\n)?- )", r"\1the decision: ", text)
    write(folder, "sealed_case.md", text.replace("<!-- /rubric -->", line + "<!-- /rubric -->", 1))
    teach = "<!-- block: case.%d teach -->\nA dry hinge is heard [cc1].\n<!-- /block -->\n"
    block = "".join(teach % n for n in range(4, 5 + len(more)))
    kit = read(folder, "kit_case.md").replace("<!-- block: ", block + "<!-- block: ", 1)
    write(folder, "kit_case.md", kit)
    rows = [claim("cc1"), claim("cc9", statement="A dry hinge sticks.", kind="mechanism")]
    write(folder, "claims_case.jsonl", jsonl(rows))


def test_what_it_says_to_do_is_no_demand_of_the_round(on):
    folder = on.p("next")
    with_an_action(folder)
    lint = ("keys", folder, "--plan", on.p("next", "plan.json"))
    before = json.loads(on.run(*lint).stdout)
    asked = on.read_json("next", "demands.json")["demands"]
    assert [d["what"] for d in asked if "hinge" in d["what"]] == ["oil the hinge"]
    said = "Measure the swing of every escapement and oil it [hc1]."
    write(folder, FILE, GOOD.replace(concept_sentence(3, 2), said))
    assert json.loads(on.run(*lint).stdout)["demands"] == before["demands"]
    assert on.read_json("next", "demands.json")["demands"] == asked


def test_what_supported_an_action_ruled_optional_stays_in_the_evidence(on):
    """Its teaching has left the kit and its line names no claim (#940): the claim is the case's all the same."""
    folder = on.p("next")
    with_an_action(folder, "wind the clock")
    cme.demands_to_check(folder, "sealed_case.md")
    checks(folder, rulings={"case.4": "optional"})
    rows = [{"id": cid, "verdict": "confirmed"} for cid in ("cc1", "cc9")]
    write(folder, "claims_verdicts_case.jsonl", jsonl(rows))
    on.finish()
    assert "do [optional]: oil the hinge" in read(folder, "sealed_case.md")
    assert "A dry hinge sticks." in on.payload()["files"]["evidence_case.md"]


def test_support_that_fell_stays_in_the_evidence_when_the_checks_are_read_again(on):
    """The action is optional by then and names no claim; what its page said is the examiner's all the same."""
    folder = on.p("next")
    with_an_action(folder, "wind the clock")  # an item left without an action goes back (#940)
    checks(folder)
    rows = [{"id": "cc1", "verdict": "confirmed"}]
    rows.append({"id": "cc9", "verdict": "changed", "says": "it does not"})
    write(folder, "claims_verdicts_case.jsonl", jsonl(rows))
    for _ in range(2):
        _, out = on.finish()
        assert "do [optional, unconfirmed]: oil the hinge" in read(folder, "sealed_case.md")
        assert "A dry hinge sticks." in on.payload()["files"]["evidence_case.md"]
        assert "A dry hinge" not in json.dumps(given(on))
