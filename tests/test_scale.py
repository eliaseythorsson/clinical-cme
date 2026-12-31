# SPDX-License-Identifier: MIT
"""Issue #844: a round's preparation and the search over a bank of 50,000 made-up claims, each within
a limit of processor time (a machine that other jobs keep busy counts no more), and what a helper
reads of it no larger than from a small bank. The limits are several times what was measured, so that
only a step that began to grow with the square of the bank, or to read it once a claim, breaks them.

The measurements themselves, at any size: `python3 tests/test_scale.py 150000`."""

import json
import os
import resource
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from big_bank import made_up
from examples import cme
from test_claims_plan import bank_file, claims, learner
from test_claims_search import in_a_repository, pack

FINDS = (
    "potassium repletion",
    "apixaban dialysis",
    "stop metformin",
    "sepsis",
    "vancomycin pregnancy",
    "hyponatraemia correction",
    "warfarin stroke",
    "gout prednisolone",
)
# actions a round may ask for (issue #937): each is looked for in the bank for what limits it
DEMANDS = (
    "Give potassium by mouth and repeat the potassium in the evening",
    "Start apixaban before discharge",
    "Stop metformin while the kidneys recover",
    "Broad-spectrum antibiotics within the hour",
    "Vancomycin for ten days",
    "Imaging of the chest to look for another cause",
    "Warfarin instead of aspirin to prevent stroke",
    "Prednisolone 30 mg daily for five days, not an NSAID",
)
# seconds of processor time at 50,000 claims
LIMITS = {"prepare": 20, "index": 20, "search": 5, "demands": 5}


def used():
    """Processor time so far, of this process (which runs the engine, as conftest does) and of any
    it started."""
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time() + r.ru_utime + r.ru_stime


def measured(tmp_path, n):
    """{step: seconds of processor time}, and the sizes of what the steps gave, for a plan of seven
    items on the seven largest sub-topics of a bank of `n`."""
    points = cme.bank_points(json.loads(cme.read_text(cme.DEFAULT_BLUEPRINT_PATH)))
    bank, readings = made_up(n, points)
    w = learner(tmp_path)
    plan = w.read_json("next", "plan.json")
    largest = sorted(bank, key=lambda s: -len(bank[s]))[:7]
    plan["items"] = [
        {
            "slot": "case" if i == 0 else "focused",
            "topic": sub[:-1],
            "subtopic": {
                "id": sub,
                "points": ["Whether to replace %s in %s" % (x, sub) for x in ("potassium", "gout")],
            },
        }
        for i, sub in enumerate(largest)
    ]
    w.write(os.path.join("next", "plan.json"), json.dumps(plan))
    claims(w)
    for sub in largest:
        bank_file(w, sub, bank[sub], readings[sub])
    seconds, sizes = {}, {"largest": len(bank[largest[0]])}

    def step(name, run):
        before, clock = used(), time.time()
        out = run()
        seconds[name] = round(used() - before, 2)
        sizes[name + "_clock"] = round(time.time() - clock, 2)
        return out

    out = step("prepare", lambda: claims(w, "--fetched"))
    sizes["offered"], sizes["more"] = out["claims"], out["more"]
    sizes["plan_file"] = os.path.getsize(w.p("next", "claims_plan.json"))
    every = [c for sub in sorted(bank) for c in bank[sub]]
    with open(cme.claims_bundle_path(w.path), "wb") as fh:
        fh.write(pack(every, [r for sub in sorted(bank) for r in readings[sub]]))
    sizes["bundle"] = os.path.getsize(cme.claims_bundle_path(w.path))
    base = ("claims-search", "--work", w.path)
    with in_a_repository(w):
        out = step("index", lambda: json.loads(w.run(*base, "--index").stdout))
    assert out["bank"]["claims"] == n, out
    finds = [x for f in FINDS for x in ("--find", f)]
    with in_a_repository(w):
        out = step("search", lambda: json.loads(w.run(*base, *finds).stdout))
    sizes["found"] = [len(s["claims"]) for s in out["searches"]]
    asked = [x for d in DEMANDS for x in ("--demand", d)] + ["--subtopic", largest[0]]
    with in_a_repository(w):
        out = step("demands", lambda: json.loads(w.run(*base, *asked).stdout))
    sizes["limited"] = [len(s["claims"]) for s in out["searches"]]
    return seconds, sizes


def test_a_bank_of_fifty_thousand_claims_is_prepared_from_and_searched_within_the_limits(tmp_path):
    seconds, sizes = measured(tmp_path, 50000)
    assert {k: v for k, v in seconds.items() if v > LIMITS[k]} == {}, (seconds, sizes)
    assert sizes["offered"] <= 7 * cme.CLAIMS_OFFER_MAX and sizes["more"] > 5000
    assert sizes["plan_file"] < 7 * 32000  # what the author reads does not grow with the bank
    assert all(sizes["found"]) and any(sizes["limited"]) and max(sizes["limited"]) <= 5


if __name__ == "__main__":
    import pathlib
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(measured(pathlib.Path(folder), int(sys.argv[1]))))
