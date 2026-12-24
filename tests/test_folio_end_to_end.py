# SPDX-License-Identifier: MIT
"""The engine and Folio together, without a browser: a learner is set up with the engine's own
commands, plays a round that was prepared ahead, and every publish is laid into a folder, which stands
for the artifact; Folio's harness opens that folder as the learner would. What Folio writes into its
database goes back to the engine as the assistant passes it on (`--prefs`, `--deck`).

Then the same for a learner whose cards lived on a deck page of their own: moved with
`maintain.py move-deck`, switched with `settings --deck-home page`, and back."""

import copy
import json
import os
import shutil

import pytest

import examples
import folio
from conftest import DEFAULT_BLUEPRINT, MIX, NO_BANK, Work
from test_cards import card, verdicts
from test_deck import page as deck_page
from test_finish_prepare import evidence
from test_move_deck import (  # noqa: F401  (a fixture)
    SLUG,
    Database,
    Move,
    files_args,
    listing,
    read,
    run,
)

DAY, NEXT = "2026-11-02", "2026-11-05"
OWN = "https://claude.ai/artifact/%s" % SLUG
LINK = "https://claude.ai/artifact/22222222-2222-4333-8444-555555555555"
NOTE = {"had": "You waited for a second test.", "right": "The first is enough.", "point": "②"}
CARDS = {"Q1": "widget/humming/first-test", "Q2": "widget/silence/dose", "case": "widget/case/step"}
SENT = {
    "questions": "**Q1 — 5 of 5**\n\n① FEEDBACK-ONE.\n\n---\n\n**Q2 — 2 of 5**\n\n① FEEDBACK-TWO.\n\n"
    "② THE-POINT: the first test is enough.\n",
    "case": "**Case**\n\n① FEEDBACK-CASE.\n",
}


class Learner(Work):
    """One learner over several sessions: `artifact` is what the page is served from, `db` its database."""

    def __init__(self, path):
        super().__init__(path / "work")
        self.tmp, self.artifact, self.db, self.version = path, path / "artifact", {}, 0
        os.makedirs(self.path)
        self.artifact.mkdir()

    def carry(self, out, more=()):
        """One publish call: every file at its path, the rest kept."""
        paths = [f["as"] for f in [*more, *out["files"]]]
        assert paths and len(paths) == len(set(paths))
        for f in [*more, *out["files"]]:
            to = self.artifact / f["as"]
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f["path"], to)
        self.version += 1
        return paths

    def job(self, day, sessions=False):
        """A new session: the files a job reads, fresh from the artifact, and `open`."""
        shutil.rmtree(self.path)
        names = ["data/state.json", "data/page.json", "data/prepared.json", "index.html"]
        if sessions:
            names += ["data/sessions/" + n for n in os.listdir(self.artifact / "data" / "sessions")]
        for n in names:
            os.makedirs(os.path.dirname(self.store(n)), exist_ok=True)
            shutil.copy(self.artifact / n, self.store(n))
        self.at = day
        prefs = self.db.get("cme/prefs")
        more = ["--prefs", json.dumps(prefs)] if prefs else []
        return self.open("--version", str(self.version), *more, today=day)

    def cmd(self, name, *args):
        return self.run_json("--today", self.at, name, "--work", self.path, *args)

    def folio(self, *actions, hash="", today=DAY, **more):
        out = folio.run(
            self.tmp,
            actions,
            store=self.artifact,
            db=copy.deepcopy(self.db),
            hash=hash,
            today=today,
            replace={},  # as published: the engine has filled in the Anki header
            **more,
        )
        self.db = out["db"]
        return out

    # ---- the engine's side

    def set_up(self):
        at = ["--today", DAY, "init", "--work", self.path, "--blueprint", DEFAULT_BLUEPRINT]
        yield self.carry(self.run_json(*at, "--page-first"))
        config = json.dumps(dict(MIX, mcqs=1, focused=1, **NO_BANK))
        yield self.carry(self.run_json(*at, "--config", config))

    def prepare(self):
        """The next round, planned by the engine, written by the example author with cards, checked."""
        self.job(DAY)
        self.cmd("prepare")
        plan = self.read_json("next", "plan.json")
        shorts = [i for i in plan["items"] if i["slot"] != "case"]
        self.items = {"Q%d" % (n + 1): i for n, i in enumerate(shorts)}
        self.items["case"] = next(i for i in plan["items"] if i["slot"] == "case")
        self.topics = {k: i["topic"] for k, i in self.items.items()}
        files = examples.sealed_files(self.read_ledger(), plan)
        for part, keys in (("questions", ("Q1", "Q2")), ("case", ("case",))):
            cards = [card(k, CARDS[k], topic=self.topics[k], guideline="none") for k in keys]
            files["kit_%s.md" % part] += "\n## Cards\n\n" + "\n".join(cards)
            facts = verdicts(*[CARDS[k] for k in keys])
            files["evidence_%s.md" % part] = evidence() + "\n" + facts
        for it in plan["items"]:  # the author of the examples writes for a one-level blueprint
            for name in ("sealed_questions.md", "sealed_case.md"):
                line = "\ntopic: %s\n" % it["topic"]
                files[name] = files[name].replace(
                    line, line + "subtopic: %s\n" % it["subtopic"]["id"]
                )
        for name, text in files.items():
            self.write(os.path.join("next", name), text)
        out = self.cmd("finish-prepare")
        assert out["ok"] and not out.get("revise"), out
        self.carry(out)

    def play(self, deck=None):
        """The round as the protocol has it, up to the save."""
        self.job(DAY)
        assert self.cmd("start")["prepared"]["used"] is True
        self.cmd("answer", "--part", "questions", "--text", "Q1: B, sure\n\nQ2: MY-ANSWER, unsure")
        self.write("feedback_questions.md", SENT["questions"])
        self.cmd("answer", "--part", "case", "--text", "CASE-ANSWER")
        self.write("stage2.md", "Stage 2: what now?")
        self.cmd("answer", "--part", "final", "--text", "FINAL-ANSWER")
        self.write("feedback.md", SENT["case"])
        form = self.read_json("round.json")
        marks = {"Q1": 5, "Q2": 2, "case": 4}
        for it in form["items"]:
            for e in it.get("rubric") or []:
                e.update(mark="hit", quote="q", note="n")
            it.update(mastery=marks[it["key"]], confidence="unsure")
            if it["type"] == "mcq":
                it["correct"] = True
        form.update(title="ROUND-TITLE", summary="ROUND-SUMMARY", key_learning=["One.", "Two."])
        form["gaps"] = [
            {"topic": self.topics["Q2"], "gap": "SECRET-GAP", "source": "graded", "note": NOTE}
        ]
        self.write("round.json", form)
        more = ["--deck", json.dumps(deck)] if deck else []
        return self.cmd("save", *more)

    def close(self, deck):
        self.write("B.md", "REFLECTION")
        said = {"comfort": 4, "performance": 3, "solid": "a", "gaps": "b"}
        return self.cmd("close", "--reflection", json.dumps(said), "--deck", json.dumps(deck))


@pytest.fixture
def learner(tmp_path):
    return Learner(tmp_path)


def test_a_new_learner_from_the_first_page_to_a_changed_setting(learner):
    w = learner
    setup = w.set_up()

    # ---- the page is there before the questions
    assert "data/page.json" not in next(setup)
    out = w.folio()
    assert out["h1"] == ["Welcome. It starts with a short talk in Claude."]
    assert "Nephrology" in w.folio(hash="#blueprint").seen()  # what is covered can be read already
    for view in ("cards", "progress", "library", "reviews", "preferences"):
        assert w.folio(hash="#" + view)["h1"], view

    # ---- set up, no round yet
    next(setup)
    out = w.folio()
    assert out["h1"] == ["You are set up. Your first round is waiting."]
    assert "One multiple-choice question, one focused question and a case" in out.seen()
    w.prepare()
    sealed = ("SECRET", "SEALED", "CARD-", "widget", "Example stem")
    for view in ("", "#cards", "#blueprint", "#progress"):
        assert not [s for s in sealed if s in w.folio(hash=view)["text"]], view

    # ---- the round, its cards in the same publish as the ledger
    paths = w.carry(w.play({"summary": None}))
    assert {"cards/index.json", "cards/S0001.json", "data/sessions/S0001.json"} < set(paths)
    out = w.folio()
    assert "One round so far." in out["h1"][0] and "ROUND-TITLE" in out.seen("s-list")
    out = w.folio("s-row-S0001")
    assert out["h1"] == ["ROUND-TITLE"]
    for text in ("MY-ANSWER", "FINAL-ANSWER", "THE-POINT", "FEEDBACK-CASE", "Example stem 2"):
        assert text in out["text"], text

    # ---- its three cards, each reviewed once
    out = w.folio(hash="#cards")
    assert out["h1"] == ["Cards: 3 left"]
    rate = ["c-show-answer", "c-rate-3"]
    out = w.folio(*rate, *rate, *rate, {"wait": 6000}, hash="#cards")
    assert out["h1"] == ["That’s all for today."] and "BSG guideline" in out["text"]
    held = [d for p, d in w.db.items() if p.startswith("cards/")]
    assert sorted(c["fact"] for c in held) == sorted(CARDS.values())
    assert all(len(c["log"]) == 1 and c["log"][0][0] == DAY for c in held)
    assert w.db["deck/days"]["days"] == {DAY: "r"}
    assert "No cards are due today." in w.folio()["h1"][0]

    # ---- the engine takes the deck's own summary at the close
    done = w.close({"summary": w.db["deck/summary"]})
    w.carry(done)
    deck = json.loads((w.artifact / "data" / "page.json").read_text())["deck"]
    assert (deck["home"], deck["cards_due"], deck["as_of"]) == ("page", 0, DAY)
    assert len([p for p in w.folio(hash="#cards")["db"] if p.startswith("cards/")]) == 3

    # ---- the blueprint: the dot, the note and the original it opens
    note = "Something here you once had wrong"
    topic = w.topics["Q2"]
    area = topic.split("-")[0]
    assert note in w.folio(hash="#blueprint")["text"]
    sub = w.items["Q2"]["subtopic"]["id"]
    out = w.folio("#bp-" + topic, "#bp-%s-%s" % (topic, sub), hash="#area-" + area)
    assert NOTE["had"] in out.seen() and NOTE["right"] in out.seen()
    gap = json.loads((w.artifact / "data" / "page.json").read_text())["misconceptions"][0]
    out = w.folio(hash="#origin-" + gap["id"])
    seen = out.seen()
    assert "MY-ANSWER" in seen and "THE-POINT" in seen and "Example stem 2" in seen
    assert "FEEDBACK-ONE" not in seen and "FEEDBACK-CASE" not in seen
    assert "SECRET-GAP" not in out["text"]

    # ---- settings changed on the page are the engine's at the next start, and then the page's own
    out = w.folio(
        {"type": "n-mcq", "value": "3"}, "sp-focused", "save", {"wait": 100}, hash="#preferences"
    )
    assert set(w.db["cme/prefs"]) >= {"round", "spacing"}
    w.job(NEXT)
    start = w.cmd("start")
    assert start["page_settings_applied"]["spacing_preset"] == "focused", start
    assert len([i for i in w.read_json("plan.json")["items"] if i["slot"] != "case"]) == 4
    w.carry(w.cmd("settings", "--config", '{"reminders": true}'))
    out = w.folio(hash="#preferences", today=NEXT)
    assert out["ids"]["sp-focused"]["checked"] and out["ids"]["n-mcq"]["value"] == "3"


def test_a_learner_with_a_deck_page_of_their_own_moves_its_cards_and_back(learner, tmp_path, run):  # noqa: F811
    w = learner
    for _ in w.set_up():
        pass
    w.job(DAY)
    w.carry(w.cmd("settings", "--deck-home", "own", "--deck-url", OWN))
    w.prepare()

    # ---- a round, its cards sent to the deck page, reviewed there
    old = tmp_path / "old-deck"
    old.mkdir()
    saved = w.play({"url": OWN, "summary": None})
    assert not [p for p in w.carry(saved) if p.startswith("cards/")]
    for f in saved["deck"]["files"]:
        (old / f["as"]).parent.mkdir(exist_ok=True)
        shutil.copy(f["path"], old / f["as"])
    rate = ["show-answer", "rate-3"]
    deck = deck_page(tmp_path, {}, old, DAY, rate * 3, str(old / "index.html"))["db"]
    w.carry(w.close({"url": OWN, "summary": deck["deck/summary"]}))
    out = w.folio(hash="#cards")
    assert out["h1"] == ["Your cards are on your older deck page."]
    assert 'href="%s"' % OWN in out.html("cards-root")
    assert not [p for p in out["reads"] if p.startswith("cards/")]

    # ---- moved, as docs/moving-the-deck.md has it
    m = Move(tmp_path, run, deck, old)
    m.target = Database(w.db)
    m.plan()
    m.copy()
    m.compare()
    there = listing(tmp_path, w.artifact, "there.txt")
    sent = json.loads(read(run("files", *files_args(m, there))["arguments"]))
    w.db = {p: d["data"] for p, d in m.target.docs.items()}
    w.job(NEXT, sessions=True)
    out = w.cmd("settings", "--deck-home", "page", "--link", LINK)
    assert (out["deck"]["was"], out["deck"]["home"]) == ("own", "page")
    assert w.read_json("publish", "data", "state.json")["cards_on_page"]["url"] == OWN
    w.carry(out, sent["files"])

    # ---- the same cards and reviews on the page, none twice; the next review goes on from there
    cards = {p: d for p, d in deck.items() if p.startswith("cards/")}
    out = w.folio(hash="#cards", today=NEXT)
    assert {p: d for p, d in w.db.items() if p.startswith("cards/")} == cards and len(cards) == 3
    due = min(c["due"] for c in cards.values())
    w.folio("c-show-answer", "c-rate-3", {"wait": 6000}, hash="#cards", today=due)
    logs = [c["log"] for p, c in w.db.items() if p.startswith("cards/")]
    assert sorted(map(len, logs)) == [1, 1, 2]
    assert w.db["deck/days"]["days"][DAY] == "r" and w.db["deck/days"]["days"][due] == "r"
    assert w.folio(today=due)["h1"][0].startswith("Two cards are due today.")
    assert LINK + "#cards" in w.folio(hash="#preferences")["text"]

    # ---- and back: the ledger kept the deck page's link
    w.job(NEXT)
    w.carry(w.cmd("settings", "--deck-home", "own"))
    out = w.folio(hash="#cards", today=NEXT)
    assert out["h1"] == ["Your cards are on your older deck page."]
    assert 'href="%s"' % OWN in out.html("cards-root")
