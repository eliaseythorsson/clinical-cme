# SPDX-License-Identifier: MIT
"""Every test of the old deck page (templates/deck.html), run once more against Folio's cards.

While the old deck still ships, its tests stay where they are and are the one copy: this file collects
those of them that open the page or run its scripts, and hands them a `page()` and a `core()` that run
Folio instead. `folio_page` translates what the old tests tap and read: Folio's ids are the old ones with
"c-" before them, the options and lists are a view of their own (#deck), and a review in a log has a fifth
part, its mark. CHANGED names each test that Folio answers differently, and where its new answer is
tested. Nothing else is left out: `test_nothing_is_left_out` counts."""

import copy
import inspect
import re
import types

import pytest

import folio
import test_backfill
import test_card_edges
import test_card_facts
import test_card_figures
import test_changed_sources
import test_deck
import test_deck_anki_media
import test_deck_comforts
import test_deck_delete
import test_deck_edges
import test_deck_feedback
import test_deck_figures
import test_deck_signing
import test_deck_statements
import test_deck_suggest
import test_one_fact_one_blank
import test_requested_cards
import test_two_devices
import test_unsigned_cards

MODULES = [
    test_deck,
    test_deck_anki_media,
    test_deck_comforts,
    test_deck_delete,
    test_deck_edges,
    test_deck_feedback,
    test_deck_figures,
    test_deck_signing,
    test_deck_statements,
    test_deck_suggest,
    test_card_edges,
    test_card_facts,
    test_card_figures,
    test_changed_sources,
    test_one_fact_one_blank,
    test_unsigned_cards,
    test_backfill,
    test_requested_cards,
    test_two_devices,
]
OWN = re.compile(r"deck/days$|deck-ids\b")  # what the old page did not have
NAMES = [m.__name__ for m in MODULES]
# test → why Folio answers differently, and the test of its answer
CHANGED = {
    "test_the_tag_filter_keeps_one_tags_cards": "a topic is practised without being filtered on first, and"
    " a card's topics stand on its back (test_folio_cards.py: test_one_topic_alone_or_practised)",
    "test_no_key_rates_a_card_that_left_the_screen": "back without a connection the card stays, and a rating"
    " on it waits (test_back_without_a_connection_the_card_stays)",
    "test_the_focus_goes_on_with_the_review": "there is no More button (test_the_focus_goes_on)",
    "test_a_copy_kept_on_the_device_is_no_reading": "a rating that is not saved waits, and the next card"
    " comes (test_a_copy_kept_on_the_device_is_no_reading)",
    "test_a_call_never_answered_is_given_up": "the same (test_a_call_never_answered_is_tried_again)",
    "test_a_view_that_answers_from_its_copy_alone_still_saves": "a copy may be older than another device's"
    " review: ratings wait (test_a_view_that_answers_from_its_copy_alone_saves_nothing_and_says_so)",
    "test_an_old_copy_never_replaces_what_the_page_read_itself": "the same",
    "test_a_new_card_is_not_read_before_it_is_added": "it is: another device may have added it a moment"
    " before (test_a_card_another_device_adds_at_the_same_time_keeps_its_review)",
    "test_a_card_asked_for_after_the_save_sent_the_cards_goes_to_the_deck_at_the_close": "it leaves the"
    " cards out of the database, which is no deck to add to (test_a_later_file_of_a_round_is_added)",
}
# what Folio says in other words: (element, Folio's, the old page's)
WORDS = [
    ("empty-h", r"Your cards come from your rounds\.", "No cards yet"),
    ("empty-h", r"That’s all for today\.", "All done for today"),
    ("empty-h", r"You have been through every card on (.*)\.", r"Cram of \1 done"),
    ("empty-p", r"^One card is due tomorrow", "1 card tomorrow"),
    ("suggest", r"^Edit your suggestion$", "Edit suggestion"),
    ("ivl-.", r"^(\d+) days?$", r"\1d"),
    ("n-total", ",", ""),
]
PAGE = {"schema": 1, "sessions": [], "deck": {"url": "https://claude.ai/x", "home": "page"}}


def translated(action, more):
    """One action of an old test as Folio's. `more`: is Deck options, which stands for More, open?"""
    if action == "more-open":
        more.append(1)
        return (
            [{"go": "#deck"}] + (["c-old-open"] if len(more) == 1 else [])
            if len(more) % 2
            else [{"go": "#cards"}]
        )
    if action == "figs-open":
        return [{"go": "#deck"}, "c-figs-open"]
    if isinstance(action, str):
        return ["c-" + action]
    out = dict(action)
    if out.get("set") == "tag-filter":  # chosen and applied are two steps
        if not out["value"]:
            return ["c-only-all"]
        return [{"set": "c-tag-filter", "value": out["value"]}, "c-filter"]
    for k in ("set", "type", "tick", "click", "file"):
        if isinstance(out.get(k), str):
            out[k] = "c-" + out[k]
    if out.get("put") == "deck/signing" and "setting_up" not in out["data"]:
        out["data"] = dict(
            {"since": test_deck_signing.SINCE}, **out["data"]
        )  # as every writer leaves it
    if out.get("key"):  # a key reaches the cards only where they are shown
        return [{"go": "#cards"}, out]
    return [out]


def unmarked(card):
    """A card without the marks of its reviews, each of which must be there once."""
    log = card.get("log") or []
    marks = [r[4] for r in log if len(r) > 4]
    assert len(set(marks)) == len(marks) and all(isinstance(m, str) and m for m in marks)
    if set(card.get("signed") or {}) == {"on"}:  # the day alone, before the field had a shape
        card = dict(card, signed=card["signed"]["on"])
    return dict(card, log=[r[:4] for r in log]) if marks else card


class Ids(dict):
    """What the old harness made on first use is there only once it has been shown."""

    def __contains__(self, k):
        return dict.__contains__(self, k) and not (
            k in ("undo-bar", "sign-panel") and self[k]["hidden"]
        )


def folio_page(tmp_path, db, files=None, today="2026-11-28", actions=(), deck=None, **more):
    if deck == test_deck.DECK:  # the template as it lies in the skill, no Anki header filled in
        more["replace"] = {}
    opened = []
    out = folio.run(
        tmp_path,
        page=copy.deepcopy(PAGE),
        db=db,
        files=str(files) if files else None,
        today=today,
        hash="#cards",
        actions=[b for a in actions for b in translated(a, opened)],
        strict=False,
        force=True,
        **more,
    )
    ids = Ids((k[2:], v) for k, v in out["ids"].items() if k.startswith("c-"))
    for name, new, old in WORDS:
        for k in ids:
            if re.fullmatch(name, k):
                ids[k]["text"] = re.sub(new, old, ids[k]["text"])
    if "figs-row" in ids:
        ids["figs-open"]["hidden"] = ids["figs-row"]["hidden"]
        for k in ("figs-todo", "figs-added", "figs-skipped"):
            ids[k]["html"] = ids[k]["html"].replace('<li class="kept', '<div class="fig-item')
    ids["more"] = {"hidden": len(opened) % 2 == 0}
    if (
        "empty-h" not in ids
    ):  # what cannot be reached is said by the view's own error, not in a card
        ids["empty-h"] = {"text": " ".join(out["h1"]).rstrip(".")}
    docs = {
        k: unmarked(v) if k.startswith("cards/") else v
        for k, v in (out["db"] or {}).items()
        if not OWN.match(k)
    }
    return dict(
        out,
        ids=ids,
        db=docs if out["db"] is not None else None,
        writes=[w for w in out["writes"] if not OWN.match(w)],
        reads=[r for r in out["reads"] if not OWN.match(r)],
        fetched=[f for f in out["fetched"] if not f.startswith("data/")],
        focus=out["focus"][2:] if out["focus"].startswith("c-") else out["focus"],
    )


def with_downloads(tmp_path, db, actions, downloads=True, deck=None):
    today = test_deck_comforts.TODAY
    return folio_page(tmp_path, db, today=today, actions=actions, downloads=downloads, deck=deck)


def with_pictures(tmp_path, db, actions=(), jpeg=None, files=None, downloads=None):
    jpeg = jpeg or {"default": test_deck_figures.SMALL}
    return folio_page(tmp_path, db, files, actions=actions, jpeg=jpeg, downloads=downloads)


REPLACED = {
    "page": folio_page,
    "deck_page": folio_page,
    "core": lambda tmp_path, snippet, deck=None: folio.core(tmp_path, snippet),
    "page_with_downloads": with_downloads,
    "run": with_pictures,
}
# `run` is a name of other helpers too
HAVE_RUN = (test_deck_figures, test_deck_anki_media)


def reaches(fn, seen=None):
    """Does this function open the page or run its scripts, itself or through a helper of a test file?"""
    seen = set() if seen is None else seen
    if fn in seen:
        return False
    seen.add(fn)
    codes = [fn.__code__]
    for code in codes:
        codes += [c for c in code.co_consts if isinstance(c, types.CodeType)]
    for name in {n for c in codes for n in c.co_names}:
        if name in REPLACED and name in fn.__globals__ and fn.__globals__[name] in ORIGINAL:
            return True
        other = fn.__globals__.get(name)
        if inspect.isfunction(other) and other.__module__ in NAMES and reaches(other, seen):
            return True
    return False


ORIGINAL = {
    test_deck.page,
    test_deck.core,
    test_deck_comforts.page_with_downloads,
    test_deck_figures.run,
}
FOUND = {}
for _m in MODULES:
    for _name, _fn in list(vars(_m).items()):
        if (
            _name.startswith("test_")
            and inspect.isfunction(_fn)
            and _fn.__module__ == _m.__name__
            and reaches(_fn)
        ):
            FOUND["%s__%s" % (_name, _m.__name__[5:])] = _fn
globals().update({k: v for k, v in FOUND.items() if v.__name__ not in CHANGED})


from test_deck_edges import deck  # noqa: E402, F401  (fixtures the collected tests ask for)
from test_deck_signing import owner  # noqa: E402, F401


def test_nothing_is_left_out():
    """The tests collected here are those that reach the page, and every reason names one of them."""
    assert len(FOUND) > 200 and set(CHANGED) <= {f.__name__ for f in FOUND.values()}
    for m in NAMES:
        assert any(k.endswith("__" + m[5:]) for k in FOUND), m


@pytest.fixture(autouse=True)
def on_folio(monkeypatch):
    for m in MODULES:
        for name, fn in REPLACED.items():
            if hasattr(m, name) and (name != "run" or m in HAVE_RUN):
                monkeypatch.setattr(m, name, fn)
