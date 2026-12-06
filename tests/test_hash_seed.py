# SPDX-License-Identifier: MIT
"""Issue #182: a round plan does not depend on Python's string-hash seed. Each `cme.py` call is
a fresh process with a random seed, so an order taken from a set of strings that reaches a
choice would give two learners with the same ledger (or one learner replaying) different
rounds. A long history is grown, as test_first_message.py grows one, in real processes under
two seeds; every plan and the ledger after each applied round must be the same."""

import copy
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys

UPTO = 110  # sessions: before the fix the seeds 1 and 2 parted at the 84th


def grow(upto):
    """Plan, record and reflect scripted rounds from the example ledger until it has seen `upto`
    sessions: one line per round, its plan and the ledger after it, digested."""
    import examples
    from examples import cme
    from test_first_message import any_topic

    st = examples.load_ledger("mid_curriculum")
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


def run(seed):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    r = subprocess.run(
        [sys.executable, os.path.abspath(__file__), str(UPTO)],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()


def test_plans_do_not_depend_on_the_hash_seed():
    one, two = run(1), run(2)
    assert len(one) > 90
    assert one == two


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    print("\n".join(grow(int(sys.argv[1]))))
