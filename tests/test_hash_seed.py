# SPDX-License-Identifier: MIT
"""Issue #182: a round plan does not depend on Python's string-hash seed. Each `cme.py` call is
a fresh process with a random seed, so an order taken from a set of strings that reaches a
choice would give two learners with the same ledger (or one learner replaying) different
rounds. A long history is grown, as test_first_message.py grows one, in real processes under
two seeds; every plan and the ledger after each applied round must be the same. A second run
turns the spacing switches on (nearness #198, fact misses to cards #196, card pull-back #197) under
a third seed, so their paths are compared too."""

import copy
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys

import pytest

UPTO = 110  # sessions: before the fix the seeds 1 and 2 parted at the 84th
SPACING_ON = {
    "nearness_subtopic": 0.9,
    "nearness_disease": 0.6,
    "nearness_domain": 0.3,
    "nearness_delay_days": 5,
    "fact_misses_to_cards": True,
    "card_pullback_days": 3,
}


def grow(upto, spacing=None):
    """Plan, record and reflect scripted rounds from the example ledger (with config.spacing
    `spacing`, if given) until it has seen `upto` sessions: one line per round, its plan and the
    ledger after it, digested."""
    import examples
    from examples import cme
    from test_first_message import any_topic

    st = examples.load_ledger("mid_curriculum")
    if spacing:
        st["config"]["spacing"] = spacing
    last, out = dt.date.fromisoformat(st["sessions"][-1]["date"]), []
    while cme.id_num(st["next_id"]) <= upto:
        last += dt.timedelta(days=2)
        plan = any_topic(st, cme.plan_round(st, examples.plan_options(), last))
        rnd = examples.round_for(st, plan)
        cme.record_round(st, copy.deepcopy(rnd), last)
        cme.reflect_round(st, examples.reflection_for(rnd), last)
        text = json.dumps([plan, st], sort_keys=True, default=str)
        out.append("%s %s" % (st["sessions"][-1]["id"], hashlib.sha256(text.encode()).hexdigest()))
    return out


def start(seed, spacing):
    """The growth under hash seed `seed`, started as its own process (both seeds run at once)."""
    return subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), str(UPTO), json.dumps(spacing)],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env=dict(os.environ, PYTHONHASHSEED=str(seed)),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def lines(proc):
    out, err = proc.communicate()
    assert proc.returncode == 0, err
    return out.splitlines()


@pytest.mark.parametrize(
    "seeds, spacing", [((1, 2), None), ((2, 3), SPACING_ON)], ids=["default", "spacing_on"]
)
def test_plans_do_not_depend_on_the_hash_seed(seeds, spacing):
    one, two = [lines(p) for p in [start(s, spacing) for s in seeds]]
    assert len(one) > 90
    assert one == two


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    print("\n".join(grow(int(sys.argv[1]), json.loads(sys.argv[2]))))
