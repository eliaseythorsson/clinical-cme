"""The ledger format (issue #136, ADR 0021): a snapshot of what an older writer would leave wrong
(the declared top-level fields and their types, the upgrade steps' names, the card shape), kept
beside the format number, so a change to any of them cannot ship without a bump of LEDGER_FORMAT.

When this test fails because you changed the ledger's shape, an upgrade step or the card shape:

  1. bump LEDGER_FORMAT in plugins/clinical-cme/skills/clinical-cme/scripts/cme.py by one
     (an engine of the old format then reads the ledger but no longer writes it);
  2. update the snapshot: CME_UPDATE_EXPECTED=1 python3 -m pytest -q tests/test_ledger_format.py
  3. review the diff of tests/fixtures/ledger_format.json, and say in the CHANGELOG entry that the
     ledger format went up (devices on an older plugin must update before they save again).

The snapshot lists only what an older engine could not keep right. A new setting or profile field
needs no bump (an older engine keeps a setting it does not know as it is), unless it comes with an
upgrade step; nor does a top-level record in LEDGER_CARRIED (one an older engine carries through
as it is and need not maintain, ADR 0021). Only the top level is declared: a new key an older
engine would have to maintain inside a record or a top-level dict (a session, a topic, `deck`,
`cards`) is a bump by judgement."""

import copy
import json
import os

from examples import cme

SNAPSHOT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "fixtures", "ledger_format.json"
)
UPDATE = os.environ.get("CME_UPDATE_EXPECTED") == "1"
HOW = (
    "bump LEDGER_FORMAT in cme_engine/ledger.py to %d, then update the snapshot with "
    "`CME_UPDATE_EXPECTED=1 python3 -m pytest -q tests/test_ledger_format.py` and review its diff "
    "(see the docstring of tests/test_ledger_format.py)"
)


def type_names(types):
    types = types if isinstance(types, tuple) else (types,)
    return sorted("null" if t is type(None) else t.__name__ for t in types)


def current():
    """What the snapshot records, read off the engine."""
    return {
        "ledger_format": cme.LEDGER_FORMAT,
        "fields": {k: type_names(t) for k, t, _ in cme.LEDGER_SHAPE},
        "optional_fields": {k: type_names(t) for k, t in cme.LEDGER_OPTIONAL.items()},
        "upgrade_steps": [name for name, _ in cme.UPGRADES],
        "card_shape": list(cme.CARD_SHAPE),
    }


def differences(old, new):
    """The parts of the snapshot that differ, as short lines."""
    out = []
    for part in ("fields", "optional_fields"):
        a, b = old.get(part) or {}, new.get(part) or {}
        out += ["%s: %s added" % (part, k) for k in b if k not in a]
        out += ["%s: %s removed" % (part, k) for k in a if k not in b]
        out += [
            "%s: %s changed type (%s -> %s)" % (part, k, a[k], b[k])
            for k in a
            if k in b and a[k] != b[k]
        ]
    for part in ("upgrade_steps", "card_shape"):
        a, b = old.get(part), new.get(part)
        if part == "upgrade_steps" and a and b is not None and a[len(a) - len(b) :] == b:
            continue  # only the oldest steps dropped (issue #135): nothing an older writer gets wrong
        if a != b:
            out.append("%s: %s -> %s" % (part, a, b))
    return out


def problems(old, new):
    """What is wrong with `new` against the snapshot `old`; [] when it may ship."""
    fmt_old, fmt_new = old["ledger_format"], new["ledger_format"]
    changed = differences(old, new)
    if fmt_new < fmt_old:
        return ["LEDGER_FORMAT went down (%d -> %d): it only ever goes up" % (fmt_old, fmt_new)]
    if changed and fmt_new == fmt_old:
        return [
            "the ledger changed without a bump of LEDGER_FORMAT (still %d), so an engine of format %d "
            "would write it and leave the change wrong: %s. To fix: %s"
            % (fmt_new, fmt_old, "; ".join(changed), HOW % (fmt_old + 1))
        ]
    if fmt_new != fmt_old:
        return [
            "LEDGER_FORMAT is %d but the snapshot records %d%s: update the snapshot with "
            "`CME_UPDATE_EXPECTED=1 python3 -m pytest -q tests/test_ledger_format.py`"
            % (fmt_new, fmt_old, " (changed: %s)" % "; ".join(changed) if changed else "")
        ]
    return []


def test_the_snapshot_matches_the_engine():
    now = current()
    if UPDATE:
        with open(SNAPSHOT, "w", encoding="utf-8") as fh:
            json.dump(now, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    with open(SNAPSHOT, encoding="utf-8") as fh:
        snap = json.load(fh)
    found = problems(snap, now)
    assert not found, "\n".join(found)
    assert snap == now, "the snapshot is out of date: %s" % (HOW % (snap["ledger_format"] + 1))


def test_a_new_ledger_carries_the_format_and_reading_an_older_one_writes_it_as_current():
    assert cme.new_state(cme.parse_date("2026-11-30"))["ledger_format"] == cme.LEDGER_FORMAT
    st = cme.new_state(cme.parse_date("2026-11-30"))
    del st["ledger_format"]
    assert cme.ledger_format(st) == 0
    assert cme.make_current(st)["ledger_format"] == cme.LEDGER_FORMAT


# The check itself: each kind of change fails without a bump, says what to do, and passes with one.


def changed(edit):
    new = copy.deepcopy(current())
    edit(new)
    return new


EDITS = {
    "a new top-level field": lambda s: s["fields"].update(a_new_field=["dict"]),
    "a field's type": lambda s: s["fields"].update(gen=["str"]),
    "a field removed": lambda s: s["fields"].pop("drills"),
    "a new optional field": lambda s: s["optional_fields"].update(a_new_index=["dict"]),
    "a new upgrade step": lambda s: s["upgrade_steps"].append("a_new_step"),
    "a change to the card shape": lambda s: s["card_shape"].append("a_new_card_field"),
}


def test_each_change_without_a_bump_fails_and_says_what_to_do():
    snap = current()
    for what, edit in EDITS.items():
        found = problems(snap, changed(edit))
        assert len(found) == 1, what
        msg = found[0]
        assert "without a bump of LEDGER_FORMAT" in msg, what
        assert (
            "bump LEDGER_FORMAT in cme_engine/ledger.py to %d" % (snap["ledger_format"] + 1) in msg
        ), what
        assert "CME_UPDATE_EXPECTED=1" in msg, what


def test_a_change_with_a_bump_asks_only_for_the_snapshot_and_the_format_never_goes_down():
    snap = current()
    for what, edit in EDITS.items():
        new = changed(edit)
        new["ledger_format"] += 1
        found = problems(snap, new)
        assert (
            len(found) == 1
            and "update the snapshot" in found[0]
            and "without a bump" not in found[0]
        ), what
        assert problems(new, new) == []
    down = dict(snap, ledger_format=snap["ledger_format"] - 1)
    assert "only ever goes up" in problems(snap, down)[0]


def test_dropping_the_oldest_upgrade_steps_needs_no_bump():
    """Issue #135: the steps for ledgers this engine no longer reads go; a ledger an engine of the
    same format writes is no different for it, so only the snapshot is updated."""
    older = changed(lambda s: s["upgrade_steps"].insert(0, "an_old_step"))
    assert problems(older, current()) == []
    # any other step taken away still needs one: an older writer would run it
    later = changed(lambda s: s["upgrade_steps"].append("a_later_step"))
    assert "without a bump of LEDGER_FORMAT" in problems(later, current())[0]


def test_a_carried_record_is_type_checked_but_outside_the_snapshot():
    """LEDGER_CARRIED (ADR 0021, #205): a record an older engine carries as it is; never also
    declared, its type checked like any declared field."""
    carried = set(cme.LEDGER_CARRIED)
    assert not carried & set(cme.LEDGER_OPTIONAL)
    assert not carried & {k for k, _, _ in cme.LEDGER_SHAPE}
    st = cme.new_state(cme.parse_date("2026-11-02"))
    st["fact_gap_pass"] = []
    assert cme.shape_problems(st) == ["fact_gap_pass is list, not dict"]
