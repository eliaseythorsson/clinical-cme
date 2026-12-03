"""`save` and `close` in the cases no other test reached (issue #165): written before cmd_save
and cmd_close were broken into named steps, so that each step keeps what the whole did."""

import json

from test_deck import DAY, SUMMARY, URL, close, page_round
from test_work_folder import Round


def test_save_refuses_a_round_the_ledger_read_from_the_store_already_holds(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.play_to_feedback()
    rnd.save()
    graded = rnd.read_json("round.json")
    rnd.publish()
    rnd.forget_job()
    rnd.open(today=DAY)
    rnd.play_to_feedback(dict(graded, log_id="S0001"), start=False)
    r = rnd.run("--today", DAY, "save", "--work", rnd.path, ok=False)
    assert r.returncode != 0
    assert (
        "the ledger read from the store already holds round S0001" in json.loads(r.stdout)["error"]
    )


def test_close_refuses_a_session_document_of_another_round(tmp_path):
    rnd = Round(tmp_path).setup()
    rnd.play_to_feedback()
    rnd.save()
    doc = rnd.read_json("publish", "data", "sessions", "S0001.json")
    rnd.write("publish/data/sessions/S0001.json", dict(doc, id="S0007"))
    rnd.write("B.md", "Reflection verbatim")
    r = rnd.run(
        "--today", DAY, "close", "--work", rnd.path, "--reflection", '{"comfort": 4}', ok=False
    )
    assert r.returncode != 0
    assert (
        "session document S0007 does not match the reflected session S0001"
        in json.loads(r.stdout)["error"]
    )


def test_the_deck_s_summary_read_at_save_feeds_back_and_counts_at_the_close(tmp_path):
    """`save --deck` with the deck's summary: it feeds back at the save (the deck's counts in its
    output), and the close, which reads no summary of its own, takes it for testing mode."""
    rnd = page_round(tmp_path)
    rnd.run_json("settings", "--work", rnd.path, "--config", '{"testing": true}')
    deck = json.dumps({"url": URL, "summary": SUMMARY})
    out = rnd.run_json("--today", DAY, "save", "--work", rnd.path, "--deck", deck)
    assert out["deck"]["cards"] == 3 and out["deck"]["url"] == URL
    assert out["deck"]["struggling"] == 0 and out["deck"]["to_rewrite"] == 0
    info = rnd.read_json("work.json")
    assert info["deck_sent"] == "S0001" and info["deck_fed"]["session"] == "S0001"
    closed = close(rnd)
    assert "deck" not in closed  # the save sent the cards: the close sends none again
    assert closed["testing_cards"] == {"released": 3, "flagged_since_last": 0, "ask": True}
