# SPDX-License-Identifier: MIT
"""A sub-topic of the claims bank may hold hundreds of claims (the whole-guideline reading of
2026-12-23), and a plan item is offered only the best of them (ADR 0032's amendment): its numbered
points' first, then the sub-topic's own that are most like it, under a cap in number and in
characters, always the same ones, with what is left out counted and contested claims never hidden.
Invented material throughout."""

import json
import os
import random

from conftest import SKILL
from examples import cme
from test_claims_plan import bank_file, claim, claims, learner, two_subtopics

POINTS = ["Whether sprockets need grease", "Zebra stripes at dusk", "Lighthouse lamps in fog"]
ITEM = {"slot": "case", "topic": "CARD-01", "subtopic": {"id": "CARD-01a", "points": POINTS}}
USES = {"key": False, "teach": True, "card": False, "why": []}


def made(n, point="CARD-01a", text="A gizmo of make %d hums in the shed.", **fields):
    cid = "c%04d" % n
    return claim(cid, point, fields.pop("standing", "checked"), statement=text % n, **fields)


def offer(rows, item=ITEM, **uses):
    return cme.claims_offer(item, rows, {c["id"]: uses.get(c["id"], USES) for c in rows})


def ids(rows):
    return [c["id"] for c in rows]


def test_a_small_subtopic_is_offered_whole_in_the_files_order():
    rows = [made(n) for n in range(cme.CLAIMS_OFFER_MAX, 0, -1)]
    assert offer(rows) == (rows, None)


def test_a_large_one_is_cut_in_number_and_in_characters_and_counted():
    rows = [made(n) for n in range(600)]
    got, more = offer(rows)
    assert len(got) == cme.CLAIMS_OFFER_MAX and more == {"claims": 600 - len(got)}
    long = [made(n, text="Gizmo %d " + "hums and " * 50) for n in range(600)]
    got, more = offer(long)
    assert sum(len(c["statement"]) for c in got) <= cme.CLAIMS_OFFER_CHARS
    assert 5 <= len(got) < cme.CLAIMS_OFFER_MAX and more["claims"] == 600 - len(got)
    # few claims, but long ones: cut by their characters alone
    assert offer(long[:12])[1]["claims"] > 0


def test_the_points_own_come_first_then_the_subtopics_likest():
    rows = [made(n) for n in range(300)]
    rows += [made(400 + n, "CARD-01a#%d" % (n % 3 + 1)) for n in range(60)]
    rows += [made(500, text="In fog the lighthouse lamps are lit early, on day %d.")]
    rows += [made(501, text="Grease keeps sprockets quiet for %d days.")]
    got, _ = offer(rows)
    own = [c for c in got if "#" in c["point"]]
    assert got[: len(own)] == own
    # the points take turns, so none crowds out another
    counts = [sum(c["point"].endswith("#%d" % k) for c in own) for k in (1, 2, 3)]
    assert max(counts) - min(counts) <= 1
    # the sub-topic's own are not crowded out either: those like the item are there
    assert {"c0500", "c0501"} <= set(ids(got))
    assert not [c for c in got if c["point"] == "CARD-01a" and int(c["id"][1:]) < 300]


def test_with_few_of_the_points_the_likest_of_the_subtopic_fill_the_list():
    rows = [made(n) for n in range(300)] + [made(400, "CARD-01a#2")]
    rows += [made(500 + n, text="Zebra number %d shows its stripes at dusk.") for n in range(5)]
    got, _ = offer(rows)
    assert ids(got)[:6] == ["c0400"] + ["c%04d" % (500 + n) for n in range(5)]
    assert len(got) == cme.CLAIMS_OFFER_MAX


def test_of_two_alike_the_one_that_may_carry_a_key_comes_first():
    rows = [made(n, "CARD-01a#1") for n in range(300)]
    got, _ = offer(rows, c0250=dict(USES, key=True, card=True))
    assert ids(got)[0] == "c0250"


def test_an_item_that_asks_one_decision_again_is_matched_to_that_decision():
    item = dict(ITEM, decision_point={"of": "S1.1", "asked": {"decision": "Lighthouse lamps"}})
    rows = [made(n, "CARD-01a#1") for n in range(300)]
    rows += [made(500, "CARD-01a#3", text="Lighthouse lamps burn for %d hours.")]
    assert ids(offer(rows, item)[0])[0] == "c0500"


def test_the_offer_is_the_same_whatever_the_order_of_the_file():
    rows = [
        made(n, "CARD-01a" + ("#%d" % (n % 3 + 1) if n % 2 else ""), tier=1 + n % 3)
        for n in range(500)
    ]
    first = offer(rows)
    random.Random(4).shuffle(rows)
    assert offer(rows) == first


def test_contested_claims_are_offered_or_named_never_hidden():
    rows = [made(n) for n in range(300)]
    rows += [made(400 + n, "CARD-01a#1", standing="contested") for n in range(15)]
    rows += [made(500, standing="contested", text="Sprockets need no grease before day %d.")]
    got, more = offer(rows)
    shown = [c["id"] for c in got if c["standing"] == "contested"]
    assert ids(got)[: len(shown)] == shown and len(shown) == cme.CLAIMS_OFFER_CONTESTED
    left = more["contested"]
    assert left["count"] == 16 - len(shown) and len(left["likest"]) == cme.CLAIMS_OFFER_NAMED
    assert not set(shown) & {c["id"] for c in left["likest"]}
    # what it is about, but not as a claim's `statement`: the lint would let the author cite it
    text = {c["id"]: c["statement"] for c in rows}
    assert all(set(c) == {"id", "point", "about"} for c in left["likest"])
    assert all(c["about"] == text[c["id"]] for c in left["likest"])
    # one that has nothing to do with the item is named, not offered
    rows = [made(n) for n in range(300)] + [made(500, standing="contested", text="Kettles %d.")]
    got, more = offer(rows)
    assert "c0500" not in ids(got) and more["contested"]["likest"][0]["id"] == "c0500"


def signed(n, point="CARD-01a", text="A gizmo is oiled with %d ml.", **fields):
    fields = dict({"kind": "dose", "standing": "signed"}, **fields)
    return made(n, point, text, **fields)


def named(more, key):
    left = more.get(key) or {"count": 0, "likest": []}
    out = [c["id"] for c in left["likest"]] + left.get("others", [])
    assert len(out) == left["count"] and "statement" not in json.dumps(left)
    return out


def test_signed_doses_are_offered_first_and_those_left_out_are_all_named():
    # claims like the item crowd the list; the signed doses, less like it, still come
    rows = [
        made(n, "CARD-01a#%d" % (n % 3 + 1), "Sprockets need grease, lamps in fog, day %d.")
        for n in range(200)
    ]
    rows += [signed(300 + n, "CARD-01a#%d" % (n % 3 + 1)) for n in range(4)]
    got, more = offer(rows)
    assert {"c0300", "c0301", "c0302", "c0303"} <= set(ids(got)) and "signed" not in more
    rows += [signed(304 + n, "CARD-01a#1") for n in range(20)]
    got, more = offer(rows)
    shown = [c["id"] for c in got if c["standing"] == "signed"]
    assert len(shown) == cme.CLAIMS_OFFER_FIRM  # they leave room for the rest
    assert sorted(shown + named(more, "signed")) == ["c%04d" % (300 + n) for n in range(24)]
    assert len(more["signed"]["likest"]) == cme.CLAIMS_OFFER_NAMED


def test_a_signed_dose_of_the_subtopic_alone_that_is_nothing_like_the_item_is_named():
    rows = [made(n, text="Gizmo %d hums.") for n in range(300)]
    rows += [signed(400, text="Kettles take %d ml.")]
    got, more = offer(rows)
    assert "c0400" not in ids(got) and named(more, "signed") == ["c0400"]
    assert more["signed"]["likest"][0]["about"] == "Kettles take 400 ml."


def test_a_dose_that_may_carry_a_key_without_a_signature_comes_as_a_signed_one_does():
    text = "Whether sprockets need grease on day %d."
    rows = [made(n, "CARD-01a#1", text) for n in range(40)] + [made(100 + n) for n in range(300)]
    rows += [signed(50, "CARD-01a#1", standing="corroborated")]
    key = dict(USES, key=True)
    assert "c0050" in ids(offer(rows, c0050=key)[0]) and "c0050" not in ids(offer(rows)[0])
    # a claim that is no dose or figure has no such place
    rows[-1] = dict(made(50, "CARD-01a#1"), statement="Gizmos hum.")
    assert "c0050" not in ids(offer(rows, c0050=key)[0])


def test_a_claim_under_open_dispute_is_offered_or_named_every_one():
    rows = [made(n, "CARD-01a#1", "Sprockets need grease on day %d.") for n in range(300)]
    doubt = {"by": "dr", "note": "Not so."}
    rows += [made(400 + n, dispute=doubt, text="Kettle %d boils.") for n in range(15)]
    got, more = offer(rows)
    assert not [c for c in got if c.get("dispute")]
    assert named(more, "disputed") == ["c%04d" % (400 + n) for n in range(15)]
    rows += [made(500, "CARD-01a#3", dispute=doubt, text="Lighthouse lamps in fog, %d.")]
    got, more = offer(rows)
    assert "c0500" in ids(got) and "c0500" not in named(more, "disputed")


def test_a_claim_both_contested_and_under_dispute_is_named_past_the_likest_contested_too():
    rows = [made(n) for n in range(300)]
    rows += [made(400 + n, "CARD-01a#1", standing="contested") for n in range(20)]
    doubt = {"by": "dr", "note": "Not so."}
    rows += [made(500, standing="contested", dispute=doubt, text="Kettles %d.")]
    got, more = offer(rows)
    assert "c0500" not in ids(got) + [c["id"] for c in more["contested"]["likest"]]
    assert named(more, "disputed") == ["c0500"]


def test_a_signed_statement_without_a_dose_or_figure_is_named_too():
    text = "Whether sprockets need grease on day %d."
    rows = [made(n, "CARD-01a#1", text) for n in range(40)] + [made(100 + n) for n in range(300)]
    rows += [dict(made(500, "CARD-01a#1", standing="signed"), statement="Kettles sing.")]
    got, more = offer(rows)
    assert "c0500" not in ids(got) and named(more, "signed") == ["c0500"]


def test_the_doses_thresholds_and_contraindications_left_out_are_counted():
    rows = [made(n, "CARD-01a#1", "Sprockets need grease on day %d.") for n in range(30)]
    rows += [made(100 + n, kind="dose", text="Kettles take %d ml.") for n in range(4)]
    rows += [made(200 + n, kind="threshold", text="Kettles boil: %d.") for n in range(3)]
    rows += [made(300 + n, text="Kettle %d is contraindicated.") for n in range(2)]
    rows += [made(310, text="Night is a contra-indication to kettle %d.")]
    more = offer(rows)[1]
    assert more["of_them"] == {"dose": 4, "threshold": 3, "contraindication": 3}
    assert "of_them" not in offer(rows[:30])[1]


def test_a_long_claim_is_passed_over_and_the_shorter_ones_after_it_still_come():
    rows = [
        made(n, "CARD-01a#1", "Whether sprockets need grease: %d " + "x" * 440) for n in range(10)
    ]
    rows += [made(100 + n, "CARD-01a#2", "Zebra %d.") for n in range(8)]
    got, _ = offer(rows)
    assert sum(len(c["statement"]) for c in rows) > cme.CLAIMS_OFFER_CHARS
    assert set(ids(rows[10:])) <= set(ids(got))
    big = made(200, "CARD-01a#1", "Whether sprockets need grease %d " + "x" * 4600)
    got, _ = offer([big] + rows[10:] + [made(n) for n in range(300, 330)])
    assert "c0200" not in ids(got) and len(got) == cme.CLAIMS_OFFER_MAX


def test_a_claim_of_a_numbered_point_is_matched_to_its_own_point_not_to_the_likest():
    # filed under point 1 and worded like point 3: the two of point 3 are not crowded out by them
    rows = [made(n, "CARD-01a#1", "Lighthouse lamps in fog, %d.") for n in range(100)]
    rows += [made(200 + n, "CARD-01a#3", "Lighthouse lamps in fog, %d.") for n in range(2)]
    rows += [made(300 + n, "CARD-01a#2", "Lighthouse lamps in fog, %d.") for n in range(2)]
    got = ids(offer(rows)[0])
    assert {"c0200", "c0201", "c0300", "c0301"} <= set(got[:6])


def test_likeness_then_tier_decide_between_claims_of_one_point():
    rows = [made(n, "CARD-01a#1", tier=2) for n in range(300)]
    rows += [made(400, "CARD-01a#1", "Whether sprockets need grease on day %d.", tier=3)]
    rows += [made(401, "CARD-01a#1", tier=1)]
    assert ids(offer(rows)[0])[:2] == ["c0400", "c0401"]


def test_a_claim_is_like_its_point_by_its_sources_title_too():
    title = {"title": "Lighthouse lamps in fog", "body": "Widget Society", "year": 2031}
    rows = [made(n) for n in range(300)] + [made(400, source=title)]
    assert "c0400" in ids(offer(rows)[0])


def test_the_command_cuts_reads_again_only_what_it_offers_and_keeps_the_plan_small(tmp_path):
    w = learner(tmp_path)
    first, _, plan = two_subtopics(w)
    standings = ["checked"] * 12 + ["corroborated", "signed", "contested", "lapsed"]
    rows = []
    for n in range(800):
        s = standings[n % len(standings)]
        point = first + ("#%d" % (n % 3 + 1) if n % 5 == 0 else "")
        kind = "recommendation" if s == "lapsed" else "mechanism"
        rows.append(made(n, point, "Gizmo %d " + "hums in the shed " * 12, standing=s, kind=kind))
    bank_file(w, first, rows)
    claims(w)
    out = claims(w, "--fetched")
    with open(w.p("next", "claims_plan.json"), encoding="utf-8") as fh:
        text = fh.read()
    doc = json.loads(text)
    item = next(i for i in doc["items"] if i["subtopic"] == first)
    got = item["claims"]
    assert out["claims"] == len(got) <= cme.CLAIMS_OFFER_MAX
    assert out["more"] == item["more"]["claims"] == 750 - len(got)
    assert sum(out["standing"].values()) == 800 and out["set_aside"] == 50  # still counted whole
    assert len(item["set_aside"]) == 10 and item["more"]["set_aside"] == 40
    assert sum(out["reread"].values()) == sum(c["reread"] for c in got)
    # only claims offered are due, so the setting is not spent on one the author never sees
    assert out["reread"]["due"] == 3
    named = {i for p in item["points"] for i in p["claims"]}
    assert named <= {c["id"] for c in got} == cme.folder_claim_ids(w.p("next"))
    assert "more" in doc["note"]
    # an item of a large sub-topic costs the author no more than an average one did (#452)
    assert len(json.dumps(item, ensure_ascii=False)) < 24000
    assert max(map(len, text.splitlines())) < 2000  # no line a reading tool cuts
    assert claims(w, "--fetched") == out
    with open(w.p("next", "claims_plan.json"), encoding="utf-8") as fh:
        assert fh.read() == text


def plan_of(w, sub):
    with open(w.p("next", "claims_plan.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    return doc, next(i for i in doc["items"] if i["subtopic"] == sub)


def test_a_second_source_that_is_not_offered_still_counts_for_the_one_that_is(tmp_path):
    # a dose from a review may be taught only beside a second, independent source of the fact
    # (#796: a reader's judgement on both, the same figures, other authors and studies): that source
    # is in the sub-topic, whether or not the item is offered it
    w = learner(tmp_path)
    first, _, _ = two_subtopics(w)

    def review(n, point, text, others, standing="corroborated", **fields):
        judged = [
            {
                "claim": "c%04d" % x,
                "point": p,
                "round": "ab" * 8,
                "date": "2026-12-20",
                "counts": False,
            }
            for x, p in others
        ]
        own = dict(
            authors=["Kettle%s A" % chr(96 + n % 26)], ids=["doi:10.1000/%d" % n], rests_on=[]
        )
        row = made(
            n, point, text + " (make %d).", kind="dose", tier=3, standing=standing, type="review"
        )
        row["statement"] = text
        return dict(row, same_fact=judged, **own, **fields)

    twin_at = [(900, first)]
    dose = review(1, first + "#1", "A gizmo takes 5 ml.", twin_at)
    doubted = review(2, first + "#2", "Gizmos take 5 ml.", twin_at)
    doubted["standing"] = "contested"  # read again in the round: what it may do once confirmed
    twin = review(
        900,
        first,
        "Kettles take 5 ml.",
        [(1, first + "#1"), (2, first + "#2")],
        source={"title": "Kettle handbook", "body": "Kettle Society", "year": 2030},
        url="https://www.nejm.org/kettles",
    )
    crowd = [made(10 + n, first, "Gizmo %d hums.") for n in range(60)]
    seen = []
    for rows in ([dose, doubted, twin] + crowd, [dose, doubted] + crowd):
        bank_file(w, first, rows)
        claims(w)
        claims(w, "--fetched")
        got = {c["id"]: c for c in plan_of(w, first)[1]["claims"]}
        assert "c0900" not in got
        seen.append((got["c0001"]["uses"]["teach"], got["c0002"]["if_confirmed"]["teach"]))
    assert seen == [(True, True), (False, False)]


def test_a_claim_this_round_read_differently_is_never_offered(tmp_path):
    w = learner(tmp_path)
    first, _, _ = two_subtopics(w)
    claims(w)
    claims(w, "--fetched")  # the job holds the learner's secret from here on
    rnd = cme.claims_round(
        w.read_json("work.json").get("claims_secret"), w.read_ledger()["next_id"]
    )
    bank_file(w, first, [made(1, first), made(2, first)])
    reading = {"claim": "c0001", "point": first, "round": rnd, "date": "2026-12-02"}
    for other, want in ((rnd, ["c0002"]), ("cd" * 16, ["c0001", "c0002"])):
        row = dict(reading, round=other, verdict="disagree", says="It is silent.")
        path = cme.claims_readings_file(w.path, first)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        claims(w, "--fetched")
        item = plan_of(w, first)[1]
        assert ids(item["claims"]) == want
        assert [c["id"] for c in item["set_aside"]] == [x for x in ("c0001",) if x not in want]


def test_every_claim_set_aside_is_kept_for_the_search_and_the_checks(tmp_path):
    w = learner(tmp_path)
    first, _, _ = two_subtopics(w)
    rows = [made(n, first, standing="lapsed", kind="recommendation") for n in range(700)]
    bank_file(w, first, rows + [made(900, first)])
    claims(w)
    out = claims(w, "--fetched")
    doc, item = plan_of(w, first)
    assert out["set_aside"] == 700 and len(item["set_aside"]) == cme.CLAIMS_OFFER_NAMED
    assert cme.plan_set_aside(doc) == {c["id"] for c in rows}
    assert not cme.plan_set_aside(doc) & cme.folder_claim_ids(w.p("next"))
    with open(w.p("next", "claims_plan.json"), encoding="utf-8") as fh:
        assert max(map(len, fh.read().splitlines())) < 2000


def test_the_plan_file_reads_as_it_was_written(tmp_path):
    entry = {"item": 1, "claims": [{"id": "a", "statement": "Gears ≥ 3 “hum”"}], "set_aside": []}
    doc = {"kind": "claims_plan", "note": 'a "note"', "items": [entry, {"item": 2, "claims": []}]}
    many = [{"id": "c%d" % n, "about": "Gears “hum” " * 9} for n in range(40)]
    more = {"claims": 3, "signed": {"count": 40, "likest": many, "others": ["x"] * 900}}
    long = dict(doc, items=[dict(entry, more=more)], set_aside_ids=["c%d" % n for n in range(999)])
    for d in (doc, dict(doc, items=[]), dict(doc, deck_read=None), long):
        text = cme.claims_plan_text(d)
        assert json.loads(text) == d and max(map(len, text.splitlines())) < 2000


def test_the_author_is_told_of_the_cut():
    with open(os.path.join(SKILL, "references", "author_claims.md"), encoding="utf-8") as fh:
        assert "`more`" in fh.read()
