"""The review's statistics in the cases the example ledgers do not reach (issue #165): written
before coding_analytics and cmd_stats were broken into named steps, so that each keeps what the
whole did."""

import examples
from conftest import Work
from examples import cme


def item(**fields):
    return dict({"type": "mcq", "topic": "GEN-01", "mastery": 4}, **fields)


LOG = [
    {
        "id": "S0001",
        "date": "2026-10-01",
        "score": 3.5,
        "items": [
            item(
                type="focused",
                confidence="sure",
                mastery=1,
                coding={
                    "art": {"DDX": 1, "NOPE": 2, "DG": "two"},
                    "idea": {"I": 3, "D": 2, "E": 1, "A": 2},
                    "errors": [
                        {
                            "category": "synthesis",
                            "severity": "critical",
                            "bias": ["anchoring", "premature_closure"],
                            "bias_evidence": "stayed with the first finding",
                            "element": "Q1.2",
                        },
                        {"category": "knowledge", "knowledge_type": "missing", "bias": []},
                    ],
                },
            ),
            item(confidence="unsure", correct=True, coding={"art": {"DG": 2}}),
            item(confidence="sure"),  # no outcome to calibrate (not marked)
            item(type="case", confidence="guess", mastery=3, coding={"idea": {"I": 1}}),
        ],
    },
    {"id": "S0002", "date": "2026-10-08", "items": [], "reflection": {"skipped": True}},
]


def test_coding_analytics_counts_every_kind_of_coding():
    a = cme.coding_analytics(LOG)
    assert (a["sessions"], a["items"], a["items_coded"], a["mean_score"]) == (2, 4, 3, 3.5)
    assert a["art_domains"]["DG"]["n"] == 1 and a["art_domains"]["DG"]["score_counts"] == {"2": 1}
    assert a["art_domains_focused"] == {"DDX": {"n": 1, "mean_fraction_of_max": 0.5}}
    assert a["revised_idea"] == {
        "n": 1,
        "mean_total": 8.0,
        "share_high_quality": 1.0,
        "domain_means": {"I": 3.0, "D": 2.0, "E": 1.0, "A": 2.0},
    }
    e = a["errors"]
    assert e["total"] == 2 and e["per_session"] == 1.0
    assert e["by_bias"] == {
        "anchoring": {"n": 1, "sessions": ["S0001"]},
        "premature_closure": {"n": 1, "sessions": ["S0001"]},
    }
    assert e["by_category"] == {
        "synthesis": {"n": 1, "sessions": ["S0001"]},
        "knowledge": {"n": 1, "sessions": ["S0001"]},
    }
    assert e["critical"] == [{"id": "S0001", "topic": "GEN-01", "element": "Q1.2"}]
    assert e["with_bias_evidence"][0]["evidence"] == "stayed with the first finding"
    cal = a["confidence_calibration"]
    assert sorted(cal["table"]) == ["guess", "sure", "unsure"]
    assert cal["items_with_confidence"] == 3
    assert a["reflection_skipped_share"] == 0.5


def test_coding_analytics_of_no_sessions_is_empty():
    a = cme.coding_analytics([])
    assert (a["sessions"], a["mean_score"], a["errors"]["per_session"]) == (0, None, None)
    assert a["reflection_skipped_share"] is None and a["revised_idea"]["mean_total"] is None


def test_stats_lists_topics_improved_and_declined_and_gaps_named_in_the_reflection(tmp_path):
    w = Work(tmp_path)
    st = examples.load_ledger("mid_curriculum")
    up, down = list(st["topics"])[:2]
    st["topics"][up]["history"] = [["2026-09-01", 1, None, None], ["2026-10-01", 4, None, None]]
    st["topics"][down]["history"] = [["2026-09-01", 5, None, None], ["2026-10-01", 2, None, None]]
    gap = st["gaps"][0]
    label = st["topics"][gap["topic"]]["label"]
    st["sessions"][-1]["reflection"] = {"gaps": "unsure about %s" % label}
    w.init()
    w.write_ledger(st)
    w.open(today="2026-10-28")
    out = w.run_json("--today", "2026-10-28", "stats", "--work", w.path)
    assert {"topic": up, "from": 1, "to": 4} in out["topics_improved"]
    assert {"topic": down, "from": 5, "to": 2} in out["topics_declined"]
    assert gap["topic"] not in [g["topic"] for g in out["graded_gaps_never_self_reported"]]
