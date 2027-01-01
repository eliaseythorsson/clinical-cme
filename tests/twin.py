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
import re

from conftest import NO_BANK
from examples import cme
from test_claims_checks import checks, cited_round
from test_claims_checks import claim as round_claim
from test_claims_plan import bank_file, claim, claims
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


# The case as its author wrote it, claims first, before anything of #936: the test is asked for twice,
# alone and beside a week's rest at discharge. Besides its own teaching block three texts of the kit name
# it: the answer, the teaching on the discharge (in S0057 too the advice stood in another element's
# block) and the note on the mechanism. The diagnosis, the drug and the rest are asked for with reason.
NAMED, MEASURED, TREATED, DISCHARGED = 1, 2, 3, 4  # the numbers of the elements
RUBRIC = """<!-- rubric: case -->
Stage 1
- names velkaritis from the rash, the fever and the wrists :: Call it velkaritis from the rash and the wrists
- measure torvin to confirm the velkaritis :: Measure torvin
Stage 2
- start dranol 5 mg twice a day :: Start dranol, 5 mg twice a day
- discharge plan: a week of rest, and repeat torvin before discharge :: Rest for a week; repeat torvin before discharge
<!-- /rubric -->"""
KIT = {
    "case reveal": "Velkaritis, a new topic.",
    "case model": "A plain velkaritis: torvin confirms it, and dranol treats it.",
    "case differential": "The rash and the wrists part it from other rashes.",
    "case.1 teach": "The rash, the fever and the wrists together make it velkaritis.",
    "case.2 teach": "Torvin rises in velkaritis and is part of the work-up.",
    "case.3 teach": "Dranol 5 mg twice a day ends the fever.",
    "case.4 teach": "He rests for a week. A TORVIN level before discharge shows that it falls.",
    "case hood": "**Under the hood: how torvin is measured**\n\nBy a ring that swells.\n\n"
    "**How this changes what you do:** a level drawn late reads low.",
}
OLDER = "case hood"  # a note, which only a round prepared before #930 has: put into it once it is stashed
NAMING = ("case model", "case.4 teach", "case hood")

# The same case written under the rule of #939: each action alone on its line, with the claims that support it
# and what goes wrong without it. The test is there once as a supported action, on the strength of the claim
# that only lists it, and once as an optional one; the discharge's two actions are two lines.
AS_DEMAND = (
    "do [%s]: measure torvin to confirm the velkaritis || the velkaritis is missed :: Measure torvin"
    % LISTED
)
AS_OPTIONAL = "do [optional]: measure torvin to confirm the velkaritis :: Measure torvin"
RESTED, REPEATED = 4, 5
WRITTEN = """<!-- rubric: case -->
Stage 1
- names velkaritis from the rash, the fever and the wrists :: Call it velkaritis from the rash and the wrists
- %s
Stage 2
- do [cc1]: the decision: start dranol 5 mg twice a day || the fever goes on for weeks :: Start dranol, 5 mg twice a day
- do [cc2]: a week of rest || up too early, he falls ill again :: Rest for a week
- do [optional]: repeat torvin before discharge :: Repeat torvin before discharge
<!-- /rubric -->"""
SUPPORTS = {
    "cc1": "Dranol 5 mg twice a day ends the fever of velkaritis weeks sooner.",
    "cc2": "A week of rest after velkaritis halves the relapses.",
}


def author_case(folder, rubric=RUBRIC):
    """The case drafted in `folder` made the twin's: its rubric, and the text of its prepared blocks (none for
    an optional element)."""
    path = os.path.join(folder, "sealed_case.md")
    with open(path, encoding="utf-8") as fh:
        sealed = fh.read()
    sealed = re.sub(
        r"<!-- rubric: case -->.*?<!-- /rubric -->", lambda _: rubric, sealed, flags=re.S
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(sealed.replace("An example patient presents.", STEM))
    path = os.path.join(folder, "kit_case.md")
    with open(path, encoding="utf-8") as fh:
        kit = re.sub(r"<!-- block: .*?<!-- /block -->\n", "", fh.read(), flags=re.S)
    texts = {
        k: v
        for k, v in KIT.items()
        if k != OLDER and (k != "case.2 teach" or AS_OPTIONAL not in rubric)
    }
    blocks = "".join("<!-- block: %s -->\n%s\n<!-- /block -->\n" % x for x in texts.items())
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(kit.replace("## Blocks\n", "## Blocks\n" + blocks, 1))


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


def prepared_twin(tmp_path, **config):
    """The twin's round prepared claims first with the case above, checked without a finding and stashed:
    what reaches a learner while nothing in the preparation asks what speaks against a demand."""
    w = twin(tmp_path, **dict({"basis_questions": False, "under_the_hood": False}, **config))
    claims(w)
    claims(w, "--fetched")
    w.draft()
    author_case(w.p("next"))
    cited_round(w.p("next"))
    checks(w.p("next"))
    _, out = w.finish()
    assert out["stashed"] is True, out
    with_its_note(w)
    return w


BARE = (
    "- SEALED element: the decision\n- SEALED element: the decisive reason"  # of the example round
)
QUESTION = BARE.replace("SEALED element: the decision\n", "the decision: SEALED element\n")


def with_its_note(w):
    """The stashed round as an engine before #930 left it: the note in the kit of its last part."""
    path = os.path.join("publish", "data", "prepared.json")
    doc = w.read_json(path)
    inner = cme.unpack(doc["payload"])
    inner["files"]["kit_case.md"] += (
        "## Under the hood\n<!-- block: %s -->\n%s\n<!-- /block -->\n" % (OLDER, KIT[OLDER])
    )
    inner["plan"]["under_the_hood"] = True
    w.write(path, dict(doc, payload=cme.pack(inner)))


def written_twin(tmp_path, measured=AS_DEMAND, rubric=None, **config):
    """The twin's round drafted under the rule of #939, its bank in the learner's store, not yet checked. Its
    question is on a diagnosis, and its rubric says which line is the main decision (QUESTION); with a `rubric`
    of the form before, the example round's own."""
    w = twin(tmp_path, **dict({"basis_questions": False}, **config))
    for c in twin_claims():
        bank_file(w, c["point"], [c])
    claims(w)
    claims(w, "--fetched")
    w.draft()
    author_case(w.p("next"), rubric or WRITTEN % measured)
    cited_round(w.p("next"))
    if not rubric:
        with open(w.p("next", "sealed_questions.md"), encoding="utf-8") as fh:
            sealed = fh.read()
        assert "aspect: diagnosis\n" in sealed and sealed.count(BARE) == 1
        w.write(os.path.join("next", "sealed_questions.md"), sealed.replace(BARE, QUESTION))
    rows = [round_claim(cid, statement=text, point=OWN) for cid, text in SUPPORTS.items()]
    w.write(os.path.join("next", "claims_case.jsonl"), "".join(json.dumps(r) + "\n" for r in rows))
    return w


def checked(w, rulings=None, **verdicts):
    """The checks of `written_twin` without a finding: every claim they read is confirmed, but for `verdicts`, and
    each action that `turn` listed stands, but for `rulings` ({its id: another ruling}, #940)."""
    checks(w.p("next"), rulings=rulings)
    for part in ("questions", "case"):
        with open(w.p("next", "claims_to_check_%s.jsonl" % part), encoding="utf-8") as fh:
            ids = [json.loads(line)["id"] for line in fh if line.strip()]
        rows = [
            {"id": i, "verdict": verdicts.get(i, "confirmed"), "says": "another text"} for i in ids
        ]
        for r in rows:
            r.update({} if r["verdict"] != "confirmed" else {"says": None})
        text = "".join(json.dumps({k: v for k, v in r.items() if v}) + "\n" for r in rows)
        w.write(os.path.join("next", "claims_verdicts_%s.jsonl" % part), text)
    return w
