# SPDX-License-Identifier: MIT
"""No rating is lost, doubled or put on the wrong card: Folio's cards open on two devices at once, on a
database whose calls fail, hang, land without an answer or land long after they were given up
(folio_devices.js). At the end every rating given is in its card's log exactly once, or was taken back, or
the learner was told that it could not be used; and nothing else of any card has changed."""

import json
import subprocess

import pytest

import folio
from test_deck import stored_card

HERE = folio.HARNESS.replace("folio_harness.js", "folio_devices.js")
PAGE = {"schema": 1, "sessions": [], "deck": {"url": "https://claude.ai/x", "home": "page"}}
SCHEDULE = ("state", "s", "d", "last", "due", "reps", "lapses", "log")
# the page says which rating it could not use, and which undo it could not make
TELLS = {
    "js/cards.js": [
        [
            "    drop(e); dropCopy(e);\n    read.set(e.id, now);",
            "    drop(e); dropCopy(e); _lost(e.k);\n    read.set(e.id, now);",
        ],
        [
            "          drop(e); dropCopy(e); takenBack.delete(e.of);",
            "          drop(e); dropCopy(e); _stands(e.of); takenBack.delete(e.of);",
        ],
    ]
}


def deck(n=8):
    cards = {}
    for i in range(n):
        c = dict(stored_card(i), rests_on=[], figure=None)
        if i % 2:  # reviewed before, due today
            c.update(state="review", s=6.0, d=5.0, last="2026-12-10", due="2026-12-22", reps=1)
            c["log"] = [["2026-12-10", 3, 0, 6]]
        cards["cards/" + c["id"]] = c
    return cards


def play(tmp_path, db=None, extra=(), **spec):
    path = tmp_path / "devices.json"
    db = db or deck()
    replace = {
        k: v + list(dict(extra).get(k, [])) for k, v in dict(folio.filled(), **TELLS).items()
    }
    doc = dict({"db": db, "page": PAGE, "today": "2026-12-22", "replace": replace}, **spec)
    path.write_text(json.dumps(doc), encoding="utf-8")
    r = subprocess.run(
        [folio.node(), HERE, folio.FOLDER, str(path)],
        capture_output=True,
        encoding="utf-8",
        timeout=300,
    )
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert not out["errors"], "\n".join(out["errors"])
    return db, out


def wrong(tmp_path, before, out):
    """What does not add up, as sentences."""
    bad, where = [], {}
    for k, was in before.items():
        now = out["db"][k]
        if {f: v for f, v in now.items() if f not in SCHEDULE} != {
            f: v for f, v in was.items() if f not in SCHEDULE
        }:
            bad.append("something else of %s changed" % k)
        if now["log"][: len(was["log"])] != was["log"]:
            bad.append("reviews of %s from before are gone" % k)
        for r in now["log"][len(was["log"]) :]:
            where.setdefault(r[4], []).append((k, r))
    for e in out["given"]:
        at = where.pop(e["k"], [])
        if len(at) > 1:
            bad.append("%s is there %d times" % (e["k"], len(at)))
        if e.get("lost"):
            continue  # told; it may be there all the same when a late write brought it
        gone = e.get("undone") and not e.get("stands")
        if gone and at:
            bad.append("%s was taken back and is there" % e["k"])
        if not gone and not at:
            bad.append("%s is lost" % e["k"])
        if at and (at[0][0], at[0][1][:2]) != ("cards/" + e["id"], [e["day"], e["g"]]):
            bad.append("%s is %s" % (e, at[0]))
    bad += ["%s was given by nobody" % k for k in where]
    bad += ["%s still waits" % k for k in out["left"]]
    # the schedule is what the log's ratings make of the card
    want = folio.core(
        tmp_path,
        "%s.map(([c, log]) => log.reduce((x, r) => DeckCore.review(x, r[1], r[0], {retention: 0.9}), c))"
        % json.dumps([[c, out["db"][k]["log"][len(c["log"]) :]] for k, c in before.items()]),
    )
    for k, w in zip(before, want):
        now = dict(out["db"][k], log=[r[:4] for r in out["db"][k]["log"]])
        if {f: now[f] for f in SCHEDULE} != {f: w[f] for f in SCHEDULE}:
            bad.append("the schedule of %s is not that of its log" % k)
    return bad


@pytest.mark.parametrize("tabs", [False, True])
@pytest.mark.parametrize("seed", range(1, 121))
def test_every_rating_is_kept_once_whatever_the_connection_does(tmp_path, seed, tabs):
    before, out = play(tmp_path, seed=seed, steps=90, faults=0.35, tabs=tabs)
    assert len(out["given"]) >= 2
    assert wrong(tmp_path, before, out) == []


def test_a_write_that_lands_long_after_it_was_given_up_is_put_right_at_once(tmp_path):
    """Again is given up after ten seconds and tried anew; the card comes back and is rated Good; only
    then does the first write land, with a card that knows nothing of Good."""
    late = [["A", "faults", ["late:40000"]], ["A", "rate", 1], ["A", "wait", 20000]]
    db = dict(list(deck(1).items()))
    before, out = play(tmp_path, db, script=[*late, ["A", "rate", 3]], reopen=False)
    (now,) = [v for k, v in out["db"].items() if k.startswith("cards/")]
    assert [r[1] for r in now["log"]] == [1, 3] and wrong(tmp_path, before, out) == []


def test_two_ratings_of_one_card_on_two_devices(tmp_path):
    """The later one is not used, and is told; the page says so."""
    db = deck(1)
    acts = [["B", "offline", None], ["B", "rate", 4], ["A", "rate", 3]]
    acts += [["A", "wait", 2000], ["B", "online", None]]
    before, out = play(tmp_path, db, script=acts, reopen=False)
    assert [e.get("lost", False) for e in out["given"]] == [True, False]
    (now,) = [v for k, v in out["db"].items() if k.startswith("cards/")]
    assert [r[1] for r in now["log"]] == [3] and wrong(tmp_path, before, out) == []
    assert "was not used" in out["seen"][1] or "changed meanwhile" in out["seen"][1]


def test_the_right_rating_after_an_undo_whose_first_write_lands_late(tmp_path):
    acts = [
        ["A", "faults", ["late:25000"]],
        ["A", "rate", 1],
        ["A", "wait", 3000],
        ["A", "undo", None],
    ]
    acts += [["A", "wait", 23000], ["A", "rate", 3]]
    for more in ({"reopen": False}, {}):
        before, out = play(tmp_path, deck(1), script=acts, **more)
        (now,) = [v for k, v in out["db"].items() if k.startswith("cards/")]
        assert [r[1] for r in now["log"]] == [3] and wrong(tmp_path, before, out) == []
        assert not any(e.get("lost") for e in out["given"])


def test_a_rating_taken_back_in_one_window_is_not_saved_by_another(tmp_path):
    fails = [
        ["A", "faults", ["fail"] * 3],
        ["A", "rate", 4],
        ["A", "wait", 500],
        ["B", "close", None],
    ]
    acts = [*fails, ["B", "wait", 2000], ["A", "undo", None]]
    before, out = play(tmp_path, deck(1), script=acts, tabs=True)
    assert wrong(tmp_path, before, out) == [] and out["given"][0]["undone"]
    (now,) = [v for k, v in out["db"].items() if k.startswith("cards/")]
    assert now["log"] == []
