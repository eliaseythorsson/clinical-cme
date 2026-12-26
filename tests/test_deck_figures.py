# SPDX-License-Identifier: MIT
"""Figures to add (issue #207, parent #192; ADR 0025, after ADR 0016): the deck lists every card
with a suggested figure and no picture yet; the learner adds a screenshot (pasted, or chosen with
the file picker), which the page shrinks to at most 1000 px, keeps as a JPEG under a size cap in
the deck's own database (`figures/<card id>`, one document a picture, with a small mark in
`figure-marks/<card id>`) and shows on the card's back only, for every blank of a statement; or
marks it "doesn't fit", which can be undone. Nothing of a picture reaches the summary Claude
reads. Run under node like the rest of the deck (tests/deck_harness.js)."""

import json
import subprocess

from folio import node
from test_deck import HARNESS, core, published, round_card, round_files, stored_card

FIGURE = {"link": "https://radiopaedia.org/cases/ring", "source": "Radiopaedia", "look": "the ring"}
SMALL = "data:image/jpeg;base64," + "A" * 4000  # a picture well under the cap
BIG = "data:image/jpeg;base64," + "A" * 250000  # over the cap at every quality
PNG = {"w": 3000, "h": 1500, "type": "image/png", "size": 2000000}


def card(n, figure=FIGURE, **extra):
    c = dict(stored_card(n), figure=figure)
    c.update(extra)
    return c


def db_of(*cards, **docs):
    out = {"cards/" + c["id"]: c for c in cards}
    out.update({k.replace("__", "/"): v for k, v in docs.items()})
    return out


def run(tmp_path, db, actions=(), jpeg=None, files=None, downloads=None):
    spec = tmp_path / ("spec-%d.json" % len(list(tmp_path.glob("spec-*.json"))))
    spec.write_text(
        json.dumps(
            {
                "db": db,
                "files": str(files) if files else None,
                "today": "2026-11-28",
                "actions": list(actions),
                "jpeg": jpeg or {"default": SMALL},
                "downloads": downloads,
            }
        ),
        encoding="utf-8",
    )
    r = subprocess.run(
        [node(), HARNESS, published(tmp_path), "page", str(spec)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def paste_into(key, picture=PNG):
    return [
        "figs-open",
        {"click": "figs", "data_id": key, "data_act": "paste"},
        {"paste": picture},
    ]


def image_marked(c, url=SMALL):
    k = c["id"]
    return {
        "figures__" + k: {"id": k, "image": url, "w": 1000, "h": 500, "bytes": 3000},
        "figure-marks__" + k: {"id": k, "image": True, "skip": None, "on": "2026-11-27"},
    }


# ---- the logic alone ---------------------------------------------------------------------------


def test_the_queue_lists_cards_with_a_figure_and_no_picture_a_statement_once(tmp_path):
    a, b, plain = card(1), card(2), card(3, figure=None)
    sib = [
        dict(card(4), id="cme-s.c1", statement="cme-s", blank=1),
        dict(card(4), id="cme-s.c2", statement="cme-s", blank=2),
    ]
    gone = card(5, gone="2026-11-01")
    out = core(
        tmp_path,
        """
      const cards = %s;
      const marks = new Map([["%s", DeckFigures.mark("%s", "image", "2026-11-28")],
                             ["%s", DeckFigures.mark("%s", "skip", "2026-11-28")]]);
      const l = DeckFigures.lists(cards, new Map()), m = DeckFigures.lists(cards, marks);
      ({todo: l.todo.map(r => r.id), added: m.added.map(r => r.id), skipped: m.skipped.map(r => r.id),
        left: m.todo.map(r => r.id), fig: l.todo[0].figure})
    """
        % (json.dumps([a, b, plain, gone] + sib), a["id"], a["id"], b["id"], b["id"]),
    )
    assert out["todo"] == [a["id"], b["id"], "cme-s"]  # no figure, or laid to rest: not listed
    assert out["added"] == [a["id"]] and out["skipped"] == [b["id"]] and out["left"] == ["cme-s"]
    assert out["fig"] == FIGURE


def test_a_picture_is_shrunk_to_1000_px_and_kept_only_under_the_cap(tmp_path):
    out = core(
        tmp_path,
        """
      ({big: DeckFigures.fit(3000, 1500), tall: DeckFigures.fit(800, 2400), small: DeckFigures.fit(400, 300),
        ok: DeckFigures.check(%s), big_url: DeckFigures.check(%s), png: DeckFigures.check("data:image/png;base64,AAAA"),
        script: DeckFigures.check("javascript:alert(1)"), max: DeckFigures.MAX_CHARS,
        doc: DeckFigures.imageDoc("cme-a", %s, 1000, 500, "2026-11-28"), none: DeckFigures.imageDoc("cme-a", %s, 1, 1),
        shown: DeckFigures.imageOf({id: "cme-a", image: %s}, "cme-a"),
        other: DeckFigures.imageOf({id: "cme-b", image: %s}, "cme-a"),
        bad: DeckFigures.imageOf({id: "cme-a", image: "https://x.org/a.jpg"}, "cme-a")})
    """
        % tuple(json.dumps(x) for x in (SMALL, BIG, SMALL, BIG, SMALL, SMALL)),
    )
    assert out["big"] == {"w": 1000, "h": 500} and out["tall"] == {"w": 333, "h": 1000}
    assert out["small"] == {"w": 400, "h": 300}  # never enlarged
    assert out["ok"] == {"ok": True, "bytes": 3000}
    assert out["big_url"]["ok"] is False and out["big_url"]["why"] == "too_large"
    assert out["png"]["why"] == out["script"]["why"] == "not_jpeg"
    # one picture a document, well inside the database's 256 KiB a document
    assert out["max"] + 1024 < 256 * 1024
    assert out["doc"]["image"] == SMALL and out["doc"]["bytes"] == 3000 and out["none"] is None
    assert out["shown"] == SMALL and out["other"] is None and out["bad"] is None


# ---- the page ----------------------------------------------------------------------------------


def test_the_figures_view_lists_the_cards_waiting_with_their_link(tmp_path):
    a, plain = card(1), card(2, figure=None)
    closed = run(tmp_path, db_of(a, plain))
    assert not closed["ids"]["figs-open"]["hidden"] and closed["ids"]["n-figs"]["text"] == "1"
    assert closed["ids"]["figs"]["hidden"]
    out = run(
        tmp_path,
        db_of(a, plain),
        actions=["figs-open", {"click": "figs", "data_id": a["id"], "data_act": "reveal"}],
    )
    html = out["ids"]["figs-todo"]["html"]
    assert not out["ids"]["figs"]["hidden"]
    assert '<a href="https://radiopaedia.org/cases/ring"' in html and 'data-act="skip"' in html
    assert 'data-id="%s"' % a["id"] in html and 'data-id="%s"' % plain["id"] not in html
    # no card with a figure: no button
    none = run(tmp_path, db_of(plain))
    assert none["ids"]["figs-open"]["hidden"]


def test_a_pasted_screenshot_is_shrunk_and_stored_under_the_card(tmp_path):
    a = card(1)
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"]))
    k = a["id"]
    assert out["drawn"] == [[1000, 500]]
    assert out["db"]["figures/" + k]["image"] == SMALL and out["db"]["figures/" + k]["id"] == k
    assert out["db"]["figure-marks/" + k]["image"] is True
    assert "figures/" + k in out["writes"] and out["ids"]["n-figs"]["text"] == "0"
    assert 'data-act="remove"' in out["ids"]["figs-added"]["html"]
    assert not out["ids"]["status"]["text"].startswith("Could not")
    # the card itself and the summary Claude reads carry nothing of it
    assert out["db"]["cards/" + k] == a
    assert "data:image" not in json.dumps(out["db"]["deck/summary"])


def test_the_file_picker_does_the_same_where_paste_is_not_offered(tmp_path):
    a = card(1)
    acts = [
        "figs-open",
        {"click": "figs", "data_id": a["id"], "data_act": "choose"},
        {"file": "fig-file", "picture": dict(PNG, type="image/jpeg")},
    ]
    out = run(tmp_path, db_of(a), actions=acts)
    assert out["db"]["figures/" + a["id"]]["image"] == SMALL


def test_a_paste_without_a_card_chosen_or_without_a_picture_keeps_nothing(tmp_path):
    a = card(1)
    out = run(tmp_path, db_of(a), actions=["figs-open", {"paste": PNG}])
    assert not any(w.startswith("figure") for w in out["writes"])
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"], None))
    assert not any(w.startswith("figure") for w in out["writes"])
    assert "No picture on the clipboard" in out["ids"]["status"]["text"]


def test_a_picture_too_large_after_shrinking_is_refused(tmp_path):
    a = card(1)
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"]), jpeg={"default": BIG})
    assert not any(w.startswith("figure") for w in out["writes"])
    assert "too large" in out["ids"]["status"]["text"] and out["ids"]["n-figs"]["text"] == "1"
    # a lower quality that fits is kept
    lower = {"0.8": BIG, "0.7": BIG, "0.6": SMALL}
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"]), jpeg=lower)
    assert out["db"]["figures/" + a["id"]]["image"] == SMALL


def test_a_browser_that_makes_no_jpeg_is_refused(tmp_path):
    a = card(1)
    out = run(
        tmp_path,
        db_of(a),
        actions=paste_into(a["id"]),
        jpeg={"default": "data:image/png;base64,AAAA"},
    )
    assert not any(w.startswith("figure") for w in out["writes"])
    assert "could not shrink" in out["ids"]["status"]["text"]


def test_a_picture_that_cannot_be_read_says_so(tmp_path):
    # the stub decodes a picture only when it has a size; a file that is no image is refused first
    a = card(1)
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"], {"type": "image/png", "size": 10}))
    assert not any(w.startswith("figure") for w in out["writes"])
    assert "not a picture this deck can keep" in out["ids"]["status"]["text"]
    acts = [
        "figs-open",
        {"click": "figs", "data_id": a["id"], "data_act": "choose"},
        {"file": "fig-file", "picture": {"w": 10, "h": 10, "type": "application/pdf", "size": 10}},
    ]
    out = run(tmp_path, db_of(a), actions=acts)
    assert "not a picture this deck can keep" in out["ids"]["status"]["text"]
    huge = dict(PNG, size=30 * 1024 * 1024)
    out = run(tmp_path, db_of(a), actions=paste_into(a["id"], huge))
    assert "over 25 MB" in out["ids"]["status"]["text"]
    assert not any(w.startswith("figure") for w in out["writes"])


def test_the_list_does_not_spoil_a_card_not_yet_reviewed(tmp_path):
    # a new card: statement with its blank hidden, no figure (its look line names the finding),
    # until Show answer; a reviewed card shows both
    new = card(1, cloze="A {{c1::ring}} enhancing lesion")
    seen = card(2, cloze="A {{c1::target}} sign", state="review", reps=1, due="2026-12-01")
    out = run(tmp_path, db_of(new, seen), actions=["figs-open"])
    html = out["ids"]["figs-todo"]["html"]
    row_new, row_seen = (html.split('<div class="fig-item')[i] for i in (1, 2))
    assert "ring" not in row_new and "radiopaedia" not in row_new
    assert 'class="blank"' in row_new and 'data-act="reveal"' in row_new
    assert "target" in row_seen and "radiopaedia" in row_seen and "reveal" not in row_seen
    shown = run(
        tmp_path,
        db_of(new, seen),
        actions=["figs-open", {"click": "figs", "data_id": new["id"], "data_act": "reveal"}],
    )
    row = shown["ids"]["figs-todo"]["html"].split('<div class="fig-item')[1]
    assert "ring" in row and "radiopaedia" in row and "reveal" not in row
    assert not any(w.startswith("figure") for w in shown["writes"])  # revealing writes nothing


def test_the_picture_shows_on_the_back_only(tmp_path):
    a = card(1)
    front = run(tmp_path, db_of(a, **image_marked(a)))
    assert front["ids"]["figure-img"]["hidden"] and front["ids"]["back"]["hidden"]
    back = run(tmp_path, db_of(a, **image_marked(a)), actions=["show-answer"])
    assert not back["ids"]["figure-img"]["hidden"] and back["ids"]["figure-img"]["src"] == SMALL
    # after rating, the next card's front hides it again
    b = card(2, figure=None)
    nxt = run(tmp_path, db_of(a, b, **image_marked(a)), actions=["show-answer", "rate-3"])
    assert nxt["ids"]["figure-img"]["hidden"] and nxt["ids"]["back"]["hidden"]


def test_a_picture_added_this_visit_shows_on_the_back_at_once(tmp_path):
    # #192: a picture already read this visit (just added, or shown before) is put on the back
    # without waiting for the database; it must still show, and only once the back is open
    a = card(1)
    acts = paste_into(a["id"]) + ["figs-open", "show-answer"]
    out = run(tmp_path, db_of(a), actions=acts)
    assert not out["ids"]["back"]["hidden"]
    assert not out["ids"]["figure-img"]["hidden"] and out["ids"]["figure-img"]["src"] == SMALL
    # the second time a card's picture is shown in a visit (read from the cache) it shows too
    b = card(2, figure=None, state="review", reps=1, due="2026-11-27")
    again = run(
        tmp_path,
        db_of(a, b, **image_marked(a)),
        actions=["show-answer", "rate-3", "show-answer", "rate-1", "show-answer"],  # b, a, a
    )
    assert not again["ids"]["back"]["hidden"]
    assert not again["ids"]["figure-img"]["hidden"] and again["ids"]["figure-img"]["src"] == SMALL


def test_a_picture_not_a_kept_jpeg_is_never_shown(tmp_path):
    a = card(1)
    db = db_of(a, **image_marked(a, url="https://tracker.example/x.jpg"))
    back = run(tmp_path, db, actions=["show-answer"])
    assert back["ids"]["figure-img"]["hidden"] and back["ids"]["figure-img"]["src"] == ""


def test_every_blank_of_a_statement_shows_the_statements_picture(tmp_path):
    st = round_card(1, fact="ring/sign/statement")
    st["cloze"] = "The {{c1::ring}} sign means {{c2::abscess}}."
    st["figure"] = FIGURE
    files = round_files(tmp_path, {"S0001": [st]})
    k = st["id"]
    marks = {
        "figures/" + k: {"id": k, "image": SMALL},
        "figure-marks/" + k: {"id": k, "image": True, "skip": None},
    }
    out = run(tmp_path, marks, files=files, actions=["show-answer"])
    assert out["db"]["cards/%s.c1" % k]["statement"] == k
    assert out["ids"]["figure-img"]["src"] == SMALL and not out["ids"]["figure-img"]["hidden"]
    # the statement is one entry of the view, under its id
    view = run(tmp_path, out["db"], files=files, actions=["figs-open"])
    assert 'data-id="%s"' % k in view["ids"]["figs-added"]["html"]
    assert view["ids"]["figs-added"]["html"].count('data-act="remove"') == 1


def test_doesnt_fit_hides_the_card_from_the_queue_and_put_back_returns_it(tmp_path):
    a = card(1)
    k = a["id"]
    out = run(
        tmp_path,
        db_of(a),
        actions=["figs-open", {"click": "figs", "data_id": k, "data_act": "skip"}],
    )
    assert out["db"]["figure-marks/" + k]["skip"] == "2026-11-28"
    assert (
        out["ids"]["n-figs"]["text"] == "0"
        and 'data-act="unskip"' in out["ids"]["figs-skipped"]["html"]
    )
    assert 'data-id="%s"' % k not in out["ids"]["figs-todo"]["html"]
    back = run(
        tmp_path,
        out["db"],
        actions=["figs-open", {"click": "figs", "data_id": k, "data_act": "unskip"}],
    )
    assert back["db"]["figure-marks/" + k]["skip"] is None and back["ids"]["n-figs"]["text"] == "1"


def test_remove_deletes_the_picture_and_replace_overwrites_it(tmp_path):
    a = card(1)
    k = a["id"]
    db = db_of(a, **image_marked(a, url="data:image/jpeg;base64,BBBB"))
    out = run(
        tmp_path, db, actions=["figs-open", {"click": "figs", "data_id": k, "data_act": "remove"}]
    )
    assert "figures/" + k not in out["db"] and out["db"]["figure-marks/" + k]["image"] is False
    assert out["ids"]["n-figs"]["text"] == "1"  # waiting again
    shown = run(tmp_path, out["db"], actions=["show-answer"])
    assert shown["ids"]["figure-img"]["hidden"]
    rep = run(tmp_path, db, actions=paste_into(k))
    assert rep["db"]["figures/" + k]["image"] == SMALL
