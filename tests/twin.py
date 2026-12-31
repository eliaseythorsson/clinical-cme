# SPDX-License-Identifier: MIT
"""The made-up twin of round S0057 (issue #936, "Testing Decisions"): a demand that costs marks and
has no support for the patient in front of the learner.

A patient whose velkaritis is evident from the stem, and torvin, a blood test. Neither exists. A
made-up guideline has three claims on the two, each filed where nobody looks for all of them: one
lists torvin in the work-up of a suspected velkaritis, which is true and supports nothing here; one
says that it is not needed when the disease is evident; one that following it over time helps nobody.
The demand to measure torvin, or to repeat it, has the last two against it.

One twin runs through every ticket of #936 (#937 to #942), so that each shows the same demand stopped
where it works."""

import json
import os

from conftest import NO_BANK
from test_claims_plan import claim
from test_finish_prepare import DAY
from test_guideline_tags import Learner

DISEASE, TEST = "velkaritis", "torvin"
TOPIC, OWN, SIBLING, LAST = "CARD-01", "CARD-01a", "CARD-01b", "CARD-01c"
LISTED = "lib-1-00000000000000d1"  # lists the test: no support for this patient
NOT_NEEDED = "lib-1-00000000000000d2"
NOT_FOLLOWED = "lib-1-00000000000000d3"
STEM = "A 63-year-old man has the rash, the fever and the swollen wrists of a plain velkaritis."
DEMANDS = ("Measure torvin to confirm the velkaritis", "Repeat torvin before discharge")

# as the shipped list has such a pair: the test stands under the disease
SUBJECTS = {
    "velkaritis": {"also": ["velkar disease"], "broader": ["joint disease"]},
    "torvin": {"also": ["TRV", "serum torvin"], "broader": ["velkaritis"]},
    "joint disease": {},
}
GUIDELINE = {"title": "Velkaritis in adults", "body": "Velkar society", "year": 2025}


def twin_claims():
    """The three claims, the one that lists the test first."""
    rows = (
        (LISTED, OWN, "The work-up of a suspected velkaritis has an ECG, a urine test and torvin."),
        (NOT_NEEDED, SIBLING, "When velkaritis is evident, torvin is not needed to confirm it."),
        (NOT_FOLLOWED, LAST, "Following torvin over time does not improve any outcome."),
    )
    return [
        claim(cid, point, "corroborated", statement=text, kind="recommendation", source=GUIDELINE)
        for cid, point, text in rows
    ]


def twin_blueprint():
    """A blueprint whose first topic is the twin's disease."""
    topics, subs = {TOPIC: "Velkaritis"}, {TOPIC: {}}
    for sid, label in ((OWN, "Diagnosis"), (SIBLING, "First treatment"), (LAST, "Follow-up")):
        points = ["%s of velkaritis, decision %d" % (label, i) for i in range(3)]
        subs[TOPIC][sid] = {"label": label, "points": points}
    for n in (2, 3, 4):
        tid = "CARD-%02d" % n
        topics[tid], points = "Topic %d" % n, ["Decision %d.%d" % (n, i) for i in range(3)]
        subs[tid] = {tid + x: {"label": "Angle " + x, "points": points} for x in "ab"}
    return {"CARD": {"name": "Cardiology", "weight": 1.0, "topics": topics, "subtopics": subs}}


class Twin(Learner):
    """A learner whose next round has its case on the twin's disease (sub-topic OWN)."""

    def setup(self, tmp_path, config=None):
        path = os.path.join(str(tmp_path), "twin_blueprint.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(twin_blueprint(), fh)
        chosen = dict(NO_BANK, mcqs=1, focused=1, case=True, claims_first=True, **(config or {}))
        argv = ["--work", self.path, "--blueprint", path, "--config", json.dumps(chosen)]
        self.run("--today", DAY, "init", *argv)
        self.publish()
        self.forget_job()
        self.open(today=DAY)
        self.run_json("--today", DAY, "prepare", "--work", self.path)
        self._case_on_the_disease()
        return self

    def _case_on_the_disease(self):
        """The plan's case put on OWN, whichever topic the day gave it; an item that had the disease
        takes the case's."""
        plan = self.read_json("next", "plan.json")
        case = plan["items"][self.case_item() - 1]
        if case["subtopic"]["id"] == OWN:
            return
        keys = ("topic", "label", "subtopic")
        was = {k: case[k] for k in keys}
        points = twin_blueprint()["CARD"]["subtopics"][TOPIC][OWN]["points"]
        how = was["subtopic"]["how"].replace(was["subtopic"]["id"], OWN)
        sub = dict(was["subtopic"], id=OWN, label="Diagnosis", points=points, how=how)
        for item in plan["items"]:
            if item is not case and item.get("topic") == TOPIC:
                item.update(was)
        case.update(topic=TOPIC, label="Velkaritis", subtopic=sub)
        self.write(os.path.join("next", "plan.json"), plan)

    def case_item(self):
        """The number of the case in the plan, for `--item`."""
        return [i["slot"] for i in self.read_json("next", "plan.json")["items"]].index("case") + 1

    def finish(self, *extra, ok=True):
        r = self.run("finish-prepare", "--work", self.path, *extra, ok=ok)
        return r, json.loads(r.stdout)


def twin(tmp_path, **config):
    return Twin(tmp_path / "w").setup(tmp_path, config)
