# SPDX-License-Identifier: MIT
"""Issue #942 (spec #936, ADR 0044): what a dispute that the learner wins about a **demand** teaches their
claims bank. The claim that the demand misused stays as it is; a **link** says which claim limits it, and every
later round that meets the one is given the other, and first.

What a link is and when it counts, how it reaches a bank wherever that lies, also past an install that does not
know links, what a settled dispute files, and how a link is taken back. What a round is then offered and what
a search gives: test_links_offered.py; the whole path:
test_links_rounds.py. Everything is made up: widgets, and the twin of S0057 (tests/twin.py)."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ENGINE
from examples import cme
from test_claims_format import claim
from test_claims_submit import BANK_C, BANK_Q2, PLAYED_DAY
from test_live_findings import close, finding, played
from test_own_bank import REPO, SCRIPT, GitHub, out_doc
from test_own_bank import hub as hub  # a fixture

DAY = "2026-11-03"
POINT = "RHEUM-01b#1"
SID = "RHEUM-01b"
LISTS = dict(
    claim("c1", point=POINT), statement="The work-up has a widget count.", standing="signed"
)
LISTS["signed"] = "2026-10-01"
LIMITS = dict(
    claim("c2", point="RHEUM-01a"), statement="A widget count is not needed when it shows."
)


def link(limiting=LIMITS, limited=LISTS, **fields):
    out = {
        "claim": limiting["id"],
        "point": limiting["point"],
        "on": SID,
        "date": DAY,
        "by": "dispute",
    }
    words = {"claim": cme.claim_exact(limiting)}
    if limited:
        out["limits"] = "%s@%s" % (limited["id"], limited["point"])
        words["limits"] = cme.claim_exact(limited)
    else:
        out["subjects"] = ["electrocardiogram"]
    out = dict(dict(out, words=words), **fields)
    out = {k: v for k, v in out.items() if v is not None}
    return dict(out, id=cme.claim_link_id(out))


# ---------------------------------------------------------------- what a link holds


def test_a_link_holds_ids_labels_a_day_and_digests_and_nothing_else():
    for good in (link(), link(limited=None), link(words=None), link(by="check"), link(undone=DAY)):
        assert cme.claim_link_problems(good) == [], good
        assert json.loads(cme.claim_link_line(good)) == good
        assert cme.read_links_file(cme.claim_link_line(good) + "\n") == ([good], [])
    good = link(subjects=["electrocardiogram", "chest pain"])
    text = cme.claim_link_line(good)
    assert LISTS["statement"] not in text and LIMITS["statement"] not in text
    for more in ("says", "note", "round", "learner", "outcome"):
        found = cme.claim_link_problems(dict(good, **{more: "the debate"}))
        assert found == ["fields not in the format: %s" % more]


@pytest.mark.parametrize(
    "fields, says",
    [
        ({"claim": 5}, "claim, point"),
        ({"point": "widgets"}, "claim, point"),
        ({"limits": "c2@RHEUM-01a"}, "limits: another claim"),  # itself
        ({"limits": "c1"}, "limits: another claim"),
        ({"on": POINT}, "on: the sub-topic"),
        ({"on": None}, "missing: on"),
        ({"subjects": []}, "subjects: a list"),
        ({"subjects": ["Widget Count"]}, "subjects: each a label"),
        ({"limits": None, "words": None}, "subjects: what was asked for"),
        ({"date": "yesterday"}, "date"),
        ({"undone": "soon"}, "undone"),
        ({"by": "author"}, "by: one of dispute, check"),
        ({"words": {"claim": "blue"}}, "words"),
        ({"words": {"other": "a" * 32}}, "words"),
    ],
)
def test_a_link_out_of_form_is_refused(fields, says):
    found = cme.claim_link_problems(link(**fields))
    assert found and says in found[0], found


def test_a_link_is_named_by_what_it_links_so_the_same_one_is_made_once():
    assert link()["id"] == link(date="2026-12-01", words=None, by="check")["id"]
    assert len({link()["id"], link(on="RHEUM-01a")["id"], link(limited=None)["id"]}) == 3
    assert link(subjects=["b", "a"])["id"] == link(subjects=["a", "b"])["id"] != link()["id"]
    assert "id: " in cme.claim_link_problems(dict(link(), id="lnk-" + "0" * 16))[0]
    twice = "%s\n%s\n" % (cme.claim_link_line(link()), cme.claim_link_line(link()))
    links, problems = cme.read_links_file(twice)
    assert links == [link()] and problems == ["line 2: link %s twice" % link()["id"]]
    known = {"RHEUM-01b": 3}
    assert cme.claim_link_problems(link(), points=known) == [
        "RHEUM-01a is not a sub-topic of the blueprint"
    ]


# ---------------------------------------------------------------- when it counts


def reworded(c, at=DAY, **fields):
    was = dict({"at": at}, **{k: c[k] for k in cme.CLAIM_EDITABLE if k in c})
    return dict(c, history=[was], **fields)


def test_a_link_counts_while_both_claims_stand_as_they_were():
    assert cme.claim_link_counts(link(), LIMITS, LISTS)
    for standing in ("checked", "corroborated", "contested"):
        assert cme.claim_link_counts(link(), dict(LIMITS, standing=standing), LISTS)
    assert not cme.claim_link_counts(link(undone=DAY), LIMITS, LISTS)
    for gone in ("withdrawn", "lapsed"):
        assert not cme.claim_link_counts(link(), dict(LIMITS, standing=gone), LISTS)
        assert not cme.claim_link_counts(link(), LIMITS, dict(LISTS, standing=gone))
    # a claim that is not there: set aside, or a finding that nobody has read against its page yet
    assert not cme.claim_link_counts(link(), None, LISTS)
    assert not cme.claim_link_counts(link(), LIMITS, None)
    assert cme.claim_link_counts(link(limited=None), LIMITS)


@pytest.mark.parametrize("day", ["2026-11-01", DAY, "2026-11-05"])
def test_an_edit_of_either_ends_it_whatever_its_day(day):
    for side in (LIMITS, LISTS):
        now = reworded(side, day, statement="A widget count is made twice.")
        pair = (now, LISTS) if side is LIMITS else (LIMITS, now)
        assert not cme.claim_link_counts(link(), *pair)
        # made on what it says now, that very day or later
        assert cme.claim_link_counts(link(*pair), *pair)


def test_without_a_digest_the_day_tells():
    """As of a reading (#906): a late reflection may know a claim by its id alone."""
    bare = link(words=None)
    assert cme.claim_link_counts(bare, LIMITS, LISTS)
    for day, counts in (("2026-11-02", True), (DAY, False), ("2026-11-05", False)):
        now = reworded(LISTS, day, locator="Table 2")
        assert cme.claim_link_counts(bare, LIMITS, now) is counts


# ---------------------------------------------------------------- merged into the bank


def merged(text, *links):
    files = {cme.BANK_LINKS: text}
    out, counts = cme.bank_merge(files, out_doc(links=list(links)))
    assert set(out) <= {cme.BANK_LINKS}  # no claim, no reading, no standing is touched
    rows = [json.loads(x) for x in out.get(cme.BANK_LINKS, text).splitlines()]
    return rows, out.get(cme.BANK_LINKS), counts


def test_a_documents_links_are_filed_once_and_change_no_claim():
    rows, text, counts = merged("", link(), link(limited=None))
    assert rows == [link(), link(limited=None)] and counts["links"] == 2
    again, same, counts = merged(text, link(date="2026-12-01"))
    assert again == rows and same is None and (counts["links"], counts["passed_over"]) == (0, 1)
    _, _, counts = merged(text, dict(link(), id="lnk-0"))
    assert counts["refused"] == 1
    assert "links" not in cme.bank_merge({}, out_doc())[1]


def test_a_link_made_again_on_what_a_claim_says_now_takes_the_place_of_the_old():
    old = cme.claim_link_line(link()) + "\n"
    now = reworded(LISTS, statement="A widget count is made twice.")
    new = link(limited=now, date="2026-11-09")
    assert merged(old, new)[0] == [new]
    assert merged(cme.claim_link_line(new) + "\n", link())[0] == [new]  # an older one, merged late


def test_one_taken_back_stays_so_also_when_it_comes_after():
    undone = link(undone="2026-11-20")
    for text in (cme.claim_link_line(link()) + "\n", ""):  # still on its way from another device
        rows, text, _ = merged(text, undone)
        assert rows == [undone]
        now = reworded(LISTS, statement="A widget count is made twice.")
        for later in (
            link(),
            link(date="2026-12-24"),
            link(limited=now, date="2026-12-24"),
            undone,
        ):
            assert merged(text, later)[0] == [undone]


def test_every_other_line_keeps_its_bytes_a_newer_versions_and_a_damaged_one_too():
    newer = json.dumps(dict(link(limited=None), widget="blue"), sort_keys=True)
    held = "{broken\n" + newer + "\n"
    rows = merged_text(held, link())
    assert rows == held + cme.claim_link_line(link()) + "\n"
    undone = json.loads(merged_text(newer + "\n", link(limited=None, undone=DAY)))
    assert undone == dict(json.loads(newer), undone=DAY)  # its own field stays


def merged_text(text, *links):
    return cme.bank_merge({cme.BANK_LINKS: text}, out_doc(links=list(links)))[0][cme.BANK_LINKS]


def test_links_are_under_the_documents_sum_and_a_newer_links_field_makes_it_wait():
    doc = out_doc(links=[link()])
    assert cme.bank_out_problem(doc) is None and cme.bank_rels(doc) == [cme.BANK_LINKS]
    assert "changed since" in cme.bank_out_problem(dict(doc, links=[link(limited=None)]))
    assert "changed since" in cme.bank_out_problem({k: v for k, v in doc.items() if k != "links"})
    newer = out_doc(links=[dict(link(), widget="blue")])
    assert "update the plugin" in cme.bank_out_problem(newer)
    assert cme.bank_out_problem(out_doc(links={})) == "not in form"


# ---------------------------------------------------------------- an install one version behind

# An engine from before links, as far as it meets what a newer one wrote: this one's files with the places put back
# that decide it. Run against the plugin of the commit before, too, by hand (the pull request says so).
BEFORE = {
    "bank_merge.py": [
        (
            "BANK_OUT_IF_HELD = (BANK_OUT_SIGNATURES, BANK_OUT_WORDS, BANK_OUT_LINKS)",
            "BANK_OUT_IF_HELD = (BANK_OUT_SIGNATURES, BANK_OUT_WORDS)",
        ),
    ],
}


@pytest.fixture
def two_versions(tmp_path):
    """`add(who, *docs)`: what bank_repo.py `add` of the "old" or the "new" engine prints for a work folder
    with these documents in it, and the ids it calls done; and the repository."""
    hub, work = GitHub(tmp_path), tmp_path / "w"
    out = work / "claims_bank" / "out"
    out.mkdir(parents=True)
    old = tmp_path / "old"
    shutil.copytree(os.path.dirname(SCRIPT), str(old), ignore=shutil.ignore_patterns("__pycache__"))
    for name, changes in BEFORE.items():
        path = old / "cme_engine" / name
        text = path.read_text(encoding="utf-8")
        for now, then in changes:
            assert text.count(now) == 1, now
            text = text.replace(now, then)
        path.write_text(text, encoding="utf-8")

    def add(who, *docs):
        for doc in docs:
            (out / (doc["id"] + ".json")).write_text(json.dumps(doc))
        script = {"old": str(old / "bank_repo.py"), "new": SCRIPT}[who]
        done = subprocess.run(
            [sys.executable, script, "add", "--repo", REPO, "--work", str(work)],
            env=hub.env,
            capture_output=True,
            text=True,
        )
        assert "Traceback" not in done.stderr, done.stderr
        sent = json.loads((work / "claims_bank" / "sent.json").read_text())
        return json.loads(done.stdout), list(sent["done"])

    return hub, add


def files_of(*claims):
    out = {}
    for c in claims:
        out.setdefault(cme.bank_path(c["point"]), []).append(cme.claim_line(c) + "\n")
    return {rel: "".join(rows) for rel, rows in out.items()}


def test_an_older_install_files_all_else_at_once_and_leaves_the_links_waiting(two_versions):
    """The lesson of #949: what an older install does not know is never left out and called done. And
    nothing waits with it: the links are in a document of their own."""
    hub, add = two_versions
    hub.push(files_of(LISTS, LIMITS))
    rnd = "0123456789abcdef"
    row = {
        "claim": "c2",
        "point": "RHEUM-01a",
        "round": rnd,
        "date": DAY,
        "outcome": "learner_right",
    }
    rest = out_doc(disputed=[row])
    mine = dict(out_doc(), id="link-0123456789abcdef-20261103T084000Z")
    mine = cme.bank_leave(
        {}, {k: v for k, v in dict(mine, links=[link()]).items() if k != "checksum"}
    )
    mine = mine[1]
    said, done = add("old", rest, mine)
    assert (said["ok"], said["merged"], said["left"]) == (False, 1, 1) and done == [rest["id"]]
    assert hub.rows(cme.bank_path("RHEUM-01a"))[0]["standing"] == "contested"
    assert hub.show(cme.BANK_LINKS) is None
    said, done = add("new", mine)  # the plugin is updated: it was there all the time
    assert (said["ok"], said["merged"], said["links"]) == (True, 1, 1) and mine["id"] in done
    assert hub.rows(cme.BANK_LINKS) == [link()]
    # and with links in the bank it reads and adds as before
    more = dict(out_doc(readings=[]), id="later")
    more["readings"] = [
        {"claim": "c1", "point": POINT, "round": rnd, "date": DAY, "verdict": "agree"}
    ]
    more = cme.bank_leave({}, {k: v for k, v in more.items() if k != "checksum"})[1]
    os.remove(str(hub.root / "w" / "claims_bank" / "out" / (mine["id"] + ".json")))
    said, done = add("old", more)
    assert said["ok"] and said["readings"] == 1 and "later" in done
    assert hub.rows(cme.BANK_LINKS) == [link()]


def test_links_wait_until_the_banks_own_check_knows_them(two_versions):
    """A bank with a check of its own is told first (#942): the engine is merged before that check, which
    copies its rules, and nothing may come in between."""
    hub, add = two_versions
    hub.push(dict(files_of(LISTS, LIMITS), **{"check.py": "def claim_reading_counts(x): ...\n"}))
    doc = out_doc(links=[link()])
    said, done = add("new", doc)
    assert (said["ok"], said["left"], done) == (False, 1, []) and hub.show(cme.BANK_LINKS) is None
    rules = cme.read_text(os.path.join(ENGINE, "claims_format.py"))  # which such a check copies
    hub.push({"check.py": rules}, "the bank's own pull request")
    said, done = add("new", doc)
    assert (said["ok"], said["links"], done) == (True, 1, [doc["id"]])
    assert hub.rows(cme.BANK_LINKS) == [link()]


def test_a_fetch_brings_the_files_of_the_claims_that_the_links_point_to(tmp_path):
    hub, work = GitHub(tmp_path), tmp_path / "w"
    hub.push(dict(files_of(LISTS, LIMITS), **{cme.BANK_LINKS: cme.claim_link_line(link()) + "\n"}))
    (work / "claims_bank").mkdir(parents=True)

    def fetched(*rels):
        shutil.rmtree(str(work / "claims_bank"))
        (work / "claims_bank").mkdir()
        (work / "claims_bank" / "wanted.json").write_text(json.dumps({"files": list(rels)}))
        argv = [sys.executable, SCRIPT, "fetch", "--repo", REPO, "--work", str(work)]
        done = subprocess.run(argv, env=hub.env, capture_output=True, text=True)
        assert done.returncode == 0, done.stdout + done.stderr
        return os.path.isfile(cme.claims_bank_file(str(work), LIMITS["point"]))

    assert fetched(cme.bank_path(SID), cme.BANK_LINKS)
    assert not fetched(
        cme.bank_path(SID)
    )  # an engine from before links asks for no more than its own


# ---------------------------------------------------------------- what a settled dispute files

ACTION = "Repeat the electrocardiogram before discharge"  # as the shipped subject list has it


def dispute(fault="demand", outcome="learner_right", **fields):
    out = {"item": "Q2", "topic": "RHEUM-01", "from": 2, "to": 4, "outcome": outcome}
    out = dict(out, fault=fault, **fields)
    return {k: v for k, v in out.items() if v is not None}


def links_doc(nxt):
    """The document of links as the store is given it, and its text."""
    folder = nxt.pub("data", "claims")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.startswith("link-"):
            text = cme.read_text(os.path.join(folder, name))
            return json.loads(text), text
    return None, ""


def words(nxt, cid):
    for part in nxt.read_json(cme.ROUND_CLAIMS_FILE)["parts"].values():
        if cid in (part.get("held_words") or {}):
            return part["held_words"][cid]


def test_a_demand_at_fault_leaves_its_claim_alone_and_links_what_limits_it(tmp_path):
    nxt = played(tmp_path)
    change = dispute(claim=BANK_Q2, demand=ACTION, limited_by=BANK_C, note="my registrar said so")
    out, _ = close(nxt, grade_changes=[change])
    doc, text = links_doc(nxt)
    (made,) = doc["links"]
    assert made == {
        "id": made["id"],
        "claim": BANK_C,
        "point": POINT,
        "limits": "%s@%s" % (BANK_Q2, POINT),
        "on": made["on"],
        "subjects": ["electrocardiogram"],
        "date": PLAYED_DAY,
        "by": "dispute",
        "words": {"claim": words(nxt, BANK_C), "limits": words(nxt, BANK_Q2)},
    }
    assert cme.claim_link_problems(made, points=cme.checks_bank_points()) == []
    assert out["for_bank"] == {"readings": 0, "findings": 0, "disputed": 0, "links": 1}
    # not a word of the debate, nothing of the learner, and no name of the round on the link
    assert "registrar" not in text and "discharge" not in text and doc["round"] is None
    assert not [k for k in ("claims", "readings", "findings", "disputed") if doc[k]]
    st = nxt.read_json("publish", "data", "state.json")
    assert [x["id"] for x in st["claims_out"]][-1] == doc["id"]
    close(nxt, grade_changes=[change])  # run again: the same document, listed once
    assert links_doc(nxt)[0] == doc
    assert nxt.read_json("publish", "data", "state.json")["claims_out"] == st["claims_out"]


def test_a_demand_to_stop_says_so(tmp_path):
    nxt = played(tmp_path)
    for demand, stop in (("Stop metformin", True), ("Give metformin", None)):
        close(nxt, grade_changes=[dispute(claim=BANK_Q2, demand=demand, limited_by=BANK_C)])
        (made,) = links_doc(nxt)[0]["links"]
        assert made["subjects"] == ["metformin"] and made.get("stop") is stop


def test_what_was_at_fault_decides_what_becomes_of_the_claim(tmp_path):
    nxt = played(tmp_path)
    more = {"claim": BANK_Q2, "demand": ACTION, "limited_by": BANK_C}
    for fault, outcome, disputed, links in (
        ("claim", "learner_right", 1, 0),
        ("claim", "both_defensible", 1, 0),
        ("demand", "learner_right", 0, 1),
        ("demand", "both_defensible", 0, 1),
        ("neither", "learner_right", 0, 0),
        ("demand", "upheld", 0, 0),
        (None, "upheld", 0, 0),
    ):
        shutil.rmtree(nxt.pub("data", "claims"), ignore_errors=True)
        out, _ = close(nxt, grade_changes=[dispute(fault, outcome, **more)])
        got = out.get("for_bank") or {}
        assert (got.get("disputed", 0), got.get("links", 0)) == (disputed, links), (fault, outcome)


def test_a_dispute_that_was_won_says_what_was_at_fault_or_nothing_is_recorded(tmp_path):
    nxt = played(tmp_path)
    before = nxt.read_json("publish", "data", "state.json")
    for change, says in (
        (dispute(None), "`fault`"),
        (dispute("the key"), "claim, demand, neither"),
    ):
        out, _ = close(nxt, grade_changes=[change], ok=False)
        assert (
            out["ok"] is False and says in out["error"] and "Nothing was recorded" in out["error"]
        )
    assert nxt.read_json("publish", "data", "state.json") == before


def test_where_the_demand_rested_on_no_claim_the_link_is_on_the_action_in_its_sub_topic(tmp_path):
    nxt = played(tmp_path)
    out, _ = close(nxt, grade_changes=[dispute(demand=ACTION, limited_by=[BANK_C, BANK_C])])
    (made,) = links_doc(nxt)[0]["links"]
    assert "limits" not in made and made["subjects"] == ["electrocardiogram"]
    items = nxt.read_json("publish", "data", "state.json")["sessions"][-1]["items"]
    (item,) = [it for it in items if it.get("key") == "Q2"] or [None]
    asked = item and (item.get("subtopic") or item["topic"])
    assert made["on"] in (asked, SID)  # the item's, where the bank's blueprint has it


def test_a_page_read_for_the_dispute_is_linked_under_the_id_its_finding_has_as_a_claim(tmp_path):
    nxt = played(tmp_path)
    page = finding(1, statement="A second widget count is not needed before discharge.")
    beside = finding(2, url=page["url"], statement="Widgets are blue.")  # on the same page
    change = dispute(claim=BANK_Q2, demand=ACTION, limited_by=page["url"])
    out, _ = close(nxt, [page, beside, finding(3)], grade_changes=[change])
    assert (out["for_bank"]["findings"], out["for_bank"]["links"]) == (3, 1)
    rows = [
        json.loads(cme.read_text(nxt.pub("data", "claims", n)))
        for n in os.listdir(nxt.pub("data", "claims"))
        if n.endswith(".out.json")
    ]
    (found,) = [f for d in rows for f in d["findings"] if f["statement"] == page["statement"]]
    (made,) = links_doc(nxt)[0]["links"]
    assert made["claim"] == found["id"] and made["point"] == found["point"]
    # it limits nothing until somebody has read it against its page and it is a claim of the bank
    alone = {k: v for k, v in made.items() if k != "limits"}
    assert not cme.claim_link_counts(alone, None)
    filed = cme.claim_from_finding(found, checked="2026-11-08", anchor="count the widgets")
    assert cme.claim_link_counts(alone, filed)


def test_a_demand_at_fault_with_nothing_to_link_says_so_and_the_close_goes_on(tmp_path):
    nxt = played(tmp_path)
    for more, says in (
        ({"claim": BANK_Q2}, "names nothing that limits"),
        (
            {"claim": BANK_Q2, "limited_by": "lib-1-00000000000000ff"},
            "no claim that this round held",
        ),
        ({"claim": BANK_Q2, "limited_by": "https://widgets.example.org/x"}, "live findings"),
        ({"demand": "Do the right thing", "limited_by": BANK_C}, "names no test, drug or step"),
        ({"claim": BANK_C, "limited_by": BANK_C}, "not in the bank's form"),  # limits itself
    ):
        out, _ = close(nxt, grade_changes=[dispute(**more)])
        (line,) = [x for x in out["warnings"] if "no link is kept" in x]
        assert says in line and line.startswith("the dispute on Q2"), more
        assert "for_bank" not in out and links_doc(nxt)[0] is None


def test_a_close_run_again_without_the_link_takes_back_what_its_first_run_left(tmp_path):
    nxt = played(tmp_path)
    more = {"claim": BANK_Q2, "demand": ACTION, "limited_by": BANK_C}
    close(nxt, grade_changes=[dispute(**more)])
    first = links_doc(nxt)[0]
    out, _ = close(nxt, grade_changes=[dispute("claim", **more)])
    doc = links_doc(nxt)[0]
    assert doc["id"] == first["id"] and doc["links"] == [] and "links" not in out["for_bank"]
    assert cme.bank_out_problem(doc) is None and cme.bank_merge({}, doc)[0] == {}


def test_the_rounds_own_claims_are_linked_by_the_ids_the_bank_knows_them_by(tmp_path):
    nxt = played(tmp_path)
    saved = {c["id"]: c for c in nxt.read_json(cme.CLAIMS_SUBMISSION_FILE)["claims"]}
    close(nxt, grade_changes=[dispute(claim="qc1", demand=ACTION, limited_by="qc2")])
    (made,) = links_doc(nxt)[0]["links"]
    limited = cme.claim_link_limited(made)
    assert {made["claim"], limited} <= set(saved) and made["claim"] != limited
    assert made["words"]["claim"] == cme.claim_exact(saved[made["claim"]])
    assert cme.claim_link_counts(made, saved[made["claim"]], saved[limited])


def test_nothing_is_linked_without_a_bank_of_ones_own(tmp_path):
    nxt = played(tmp_path)
    nxt.run("settings", "--work", nxt.path, "--config", json.dumps({"claims_first": False}))
    out, _ = close(nxt, grade_changes=[dispute(claim=BANK_Q2, demand=ACTION, limited_by=BANK_C)])
    assert "for_bank" not in out and links_doc(nxt)[0] is None
    assert not [x for x in out.get("warnings") or [] if "link" in x]


def test_the_review_counts_what_was_at_fault_in_the_disputes_that_were_won():
    changes = [dispute(f) for f in ("claim", "demand", "demand", "neither")]
    changes += [
        dispute(None, "both_defensible"),
        dispute(None, "upheld"),
        dispute(None, "learner_set"),
    ]
    counted = cme.coding_analytics([{"grade_changes": changes}])["grade_disputes"]
    assert counted["at_fault"] == {"claim": 1, "demand": 2, "neither": 1, "not_said": 1}
    assert counted["n"] == 6
