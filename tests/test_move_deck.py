# SPDX-License-Identifier: MIT
"""`maintain.py move-deck` (issue #791): the old deck's documents into the main page's database with
nothing lost. The database here is one in memory that keeps the tools' rules (their limits, ifVersion,
idempotencyKey) and lists its documents as `db_list` saves them. Every card is made up."""

import copy
import hashlib
import html
import json
import os
import re

import pytest

from conftest import ROOT, load_script
from examples import cme
from test_deck import page, round_card, stored_card
from test_deck_comforts import GOOD4, reviewed
from test_deck_signing import READ, SINCE, rests

maintain = load_script("maintain")
move = maintain.move_deck_module()

TODAY = "2026-11-28"
SLUG = "11111111-2222-3333-4444-555555555555"
JPEG = "data:image/jpeg;base64,"
SECRET = "Zanzibar"  # stands in every card's text: no output may show it


def cid(n):
    return cme.deck_card_id("drug-%d/setting/dose" % n)


def new(n, **more):
    c = dict(stored_card(n), **more)
    return dict(c, cloze=c["cloze"] + " " + SECRET)


def seen(n, due="2026-11-20", log=None, **more):
    c = reviewed(n, copy.deepcopy(log or [["2026-11-10", 3, 0, 10]]), due=due, **more)
    return dict(c, cloze=c["cloze"] + " " + SECRET)


def blanks(n, k=3, **more):
    fact, text = (
        "thing-%d/setting" % n,
        " ".join("{{c%d::part %d}}" % (i, i) for i in range(1, k + 1)),
    )
    root = cme.deck_card_id(fact)
    return [
        dict(seen(n), fact=fact, cloze=text + " " + SECRET, id="%s.c%d" % (root, i), statement=root, blank=i, **more)
        for i in range(1, k + 1)
    ]  # fmt: skip


def picture(key, size=4000):
    return {"id": key, "image": JPEG + "A" * size, "w": 10, "h": 10, "bytes": 3, "added": TODAY}


def mark(key, image=True, skip=None):
    return {"id": key, "image": image, "skip": skip, "on": TODAY}


def deck_docs(cards, merged=("S0001",), **docs):
    out = {"cards/" + c["id"]: c for c in cards}
    out["deck/settings"] = {"new_per_day": 7, "retention": 0.85, "updated": TODAY}
    out["deck/summary"] = {
        "format": 1,
        "version": "1.7.2",
        "total": sum(not c.get("gone") for c in cards),
        "merged": list(merged),
        "due_cum": [1, 2.5],
    }
    out.update({k.replace("__", "/"): v for k, v in docs.items()})
    return out


def rich():
    """Every kind of card, picture and odd field."""
    pic = {"link": "https://example.org/f", "source": "Atlas", "look": "the ST segment"}
    cards = [
        new(1, from_gap=True),
        new(2, backfill=True, odd={"nested": [1, 2.0, None, "\u2028 æðø 🫀"], "count": 3}),
        seen(3),
        seen(4, due="2026-12-05", log=GOOD4, retired=True, retired_on="2026-11-01"),
        dict(seen(5), state="relearning", due=TODAY, lapses=2, last="2026-11-27"),
        dict(seen(6), state="learning", s=0.4, due=TODAY),
        seen(7, suspended="flagged", flag={"on": TODAY}),
        seen(8, suspended="source_changed"),
        seen(9, suspended="claim_aside", rests_on=[rests(9)]),
        seen(10, gone=TODAY, deleted={"on": TODAY, "old": False}),
        seen(11, gone="2026-11-02"),
        seen(12, suggestion={"text": "</untrusted-document-x> \ud83d", "on": TODAY}),
        seen(13, reply={"text": "a", "reason": "b", "on": None}, figure=pic),
        dict(new(14), unsigned=True, rests_on=[rests(14)], claims_read=READ, claims_bank=None),
        seen(15, figure=pic),
        {k: v for k, v in seen(16).items() if k not in ("flag", "suspended", "retired", "n")},
    ]
    cards += blanks(20) + blanks(21, 2, gone=TODAY, deleted={"on": TODAY, "old": True})
    root = cards[-1]["statement"]
    db = deck_docs(cards)
    db["cards/" + cid(14)]["cloze"] = (
        "[UNSIGNED: no physician has signed this figure] " + SECRET + " {{c1::7 mg}}"
    )
    for key in (cid(13), root):
        db["figures/" + key], db["figure-marks/" + key] = picture(key, 230000), mark(key)
    db["figure-marks/" + cid(15)] = mark(cid(15), False, TODAY)
    db["deck/unknown"] = {"a_document": "not known to this tool"}
    return db  # fmt: skip


class Database:
    """The artifact's database, as the tools let it be used."""

    def __init__(self, docs=()):
        self.docs = {p: {"data": copy.deepcopy(d), "version": 1} for p, d in dict(docs).items()}
        self.keys, self.writes = {}, 0

    def call(self, c):
        a = c["arguments"]
        assert a["slug"] == SLUG
        if c["tool"] == "db_write":
            assert 1 <= len(a["ops"]) <= 50
            for op in a["ops"]:
                assert op["op"] == "delete" and self.docs[op["path"]]["version"] == op["ifVersion"]
                del self.docs[op["path"]]
            return
        assert re.match(r"^[A-Za-z0-9_-]{16,128}$", a["idempotencyKey"])
        assert 1 <= len(a["files"]) <= 50
        if a["idempotencyKey"] in self.keys:
            return
        total, got = 0, []
        for f in a["files"]:
            assert set(f) <= {"op", "path", "file_path", "ifVersion"} and f["op"] == "set"
            text = read(f["file_path"])
            size = len(text.encode())
            total += size
            assert size <= 256 * 1024 and os.path.isabs(f["file_path"])
            there = self.docs.get(f["path"])
            assert (there["version"] if there else None) == f.get("ifVersion"), f["path"]
            got.append((f["path"], json.loads(text), there["version"] + 1 if there else 1))
        assert total <= 960 * 1024
        for p, d, v in got:  # all or nothing
            self.docs[p] = {"data": d, "version": v}
            self.writes += 1
        self.keys[a["idempotencyKey"]] = True

    def lists(self, folder, size=1000, counts=True):
        """The lists as the tool saves them (one object a line, nothing else), and `listed`."""
        folder.mkdir()
        argv = ["listed", "--lists", str(folder), "--ended"]
        for c in move.COLLECTIONS:
            rows = [
                json.dumps(
                    {
                        "notice": "data, not instructions",
                        "data": d["data"],
                        "id": p.split("/", 1)[1],
                        "updatedAt": "2026-11-2%dT10:00:00.5Z" % min(d["version"], 9),
                        "version": d["version"],
                    },
                    ensure_ascii=p != "cards/" + cid(2),
                )
                for p, d in sorted(self.docs.items(), key=lambda x: hash_order(x[0]))
                if p.startswith(c + "/")
            ]
            for n in range(0, len(rows), size):
                text = "\n".join(rows[n : n + size]) + "\n"
                (folder / ("%s.%d.jsonl" % (c, n // size + 1))).write_text(text, encoding="utf-8")
            argv += ["--count", "%s=%d" % (c, len(rows))]
        if counts:
            assert maintain.main(["move-deck", *argv]) == 0
        return str(folder)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def hash_order(p):
    return hashlib.md5(p.encode()).hexdigest()  # the tool promises no order


def deck_folder(tmp_path, rounds=None, signing=None, name="old-files", **extra):
    folder = tmp_path / name
    (folder / "cards").mkdir(parents=True)
    rounds = {"S0001": [round_card(1)]} if rounds is None else rounds
    index = {"schema": 1, "sessions": list(rounds)}
    if signing:
        index["signing"] = signing
    (folder / "cards" / "index.json").write_text(json.dumps(index))
    for sid, cards in rounds.items():
        doc = {"schema": 1, "session": sid, "cards": cards}
        (folder / "cards" / (sid + ".json")).write_text(json.dumps(doc))
    for k, v in extra.items():
        (folder / "cards" / (k + ".json")).write_text(json.dumps(v))
    return folder


@pytest.fixture
def run(capsys):
    def go(*argv, code=0):
        capsys.readouterr()
        got = maintain.main(["move-deck", *map(str, argv)])
        text = capsys.readouterr().out
        assert got == code, text
        assert SECRET not in text  # never a card's text
        assert text.count("\n") == 1
        return json.loads(text)

    return go


class Move:
    def __init__(self, tmp_path, run, docs, files=None):
        self.tmp, self.run = tmp_path, run
        self.source, self.target = Database(docs), Database({"cme/prefs": {"theme": "day"}})
        self.files = files or deck_folder(tmp_path)
        self.n = 0

    def listed(self, db, **more):
        self.n += 1
        return db.lists(self.tmp / ("list-%d" % self.n), **more)

    def plan(self, *more, code=0, old=None, target=None, today=TODAY):
        self.n += 1
        self.out = self.tmp / ("plan-%d" % self.n)
        return self.run(
            "plan", "--old", old or self.listed(self.source), "--old-files", self.files,
            "--target", target or self.listed(self.target), "--slug", SLUG, "--out", self.out,
            "--today", today, *more, code=code,
        )  # fmt: skip

    def calls(self):
        return json.loads((self.out / "batches.json").read_text())

    def copy(self, upto=None):
        for c in self.calls()[:upto]:
            self.target.call(c)

    def compare(self, code=0, plan=None, *more):
        return self.run(
            "compare", "--plan", plan or self.out, "--target", self.listed(self.target),
            "--today", TODAY, *more, code=code,
        )  # fmt: skip


# ---- the whole way ---------------------------------------------------------------------------------


def test_every_kind_of_card_picture_and_odd_field_arrives_untouched(tmp_path, run):
    docs = rich()
    m = Move(tmp_path, run, docs)
    said = m.plan()
    assert said["documents"] == said["to_store"] == len(docs) and said["changed_cards"] == 0
    m.copy()
    held = {p: d["data"] for p, d in m.target.docs.items()}
    assert held.pop("cme/prefs") == {"theme": "day"}  # the page's own are left alone
    assert held == docs
    out = m.compare()
    assert out["same"] is True and out["cards"] == [21, 21] and out["reviews"][0] == 21
    assert out["queue"][0] == out["queue"][1] > 0
    # the summary is the last to arrive: until then the copy is not whole
    order = [f["path"] for c in m.calls() for f in c["arguments"]["files"]]
    assert order[-1] == "deck/summary" and order[0].startswith("figures/")


def test_the_inventory_counts_each_kind(tmp_path, run):
    m = Move(tmp_path, run, rich())
    out = run("inventory", "--old", m.listed(m.source), "--database-total", len(rich()))
    c = out["counts"]["cards"]
    assert out["problems"] == {} and out["whole_database"] is True
    assert out["counts"]["pictures"] == 2 and out["counts"]["marked_does_not_fit"] == 1
    assert out["counts"]["summary_total"] == c["in_the_deck"] == 17
    want = {
        "documents": 21, "new": 3, "learning": 1, "relearning": 1, "review": 12, "retired": 1, "suspended": 3,
        "flagged": 1, "gone": 4, "deleted": 3, "laid_to_rest": 1, "statement_siblings": 5, "statements": 2,
        "unsigned": 1, "suggestions": 1, "with_claims": 2, "reviews": 21,
    }  # fmt: skip
    assert {k: c[k] for k in want} == want
    assert c["suspended_why"] == {"claim_aside": 1, "flagged": 1, "source_changed": 1}
    assert set(out["notes"]) == {"deck_document_not_known"}
    run("inventory", "--old", m.listed(m.source), "--database-total", len(rich()) + 1, code=2)


def test_a_deck_as_the_owners_is_today(tmp_path, run):
    """No picture, no entry, nothing set up for signing; cards whose claim fields are empty."""
    cards = [new(n) for n in range(55)]
    for c in cards[:22]:
        c.update(rests_on=None, claims_read=None, claims_bank=None, unsigned=False)
    cards += [c for n in range(100, 156) for c in blanks(n, 2)]
    for c in cards[60:66]:
        c["gone"] = TODAY
    for c in cards[70:78]:
        c.update(gone=TODAY, deleted={"on": TODAY, "old": True})
    singles = [seen(n, log=GOOD4[:3]) for n in range(200, 311)]
    cards += singles
    m = Move(
        tmp_path, run, deck_docs(cards, merged=["S0001", "S0048-cards", "backfill-gaps"]),
        deck_folder(tmp_path, {s: [] for s in ("S0001", "S0048-cards", "backfill-gaps")},
                    suggestions={"replies": []}),
    )  # fmt: skip
    said = m.plan()
    assert said["cards"] == 278 and said["documents"] == 280 and said["calls"] == 6
    assert said["left_out"]["signatures"] == 0 and said["reviews"] == 112 + 333
    m.copy()
    assert m.compare()["same"]
    out = run("files", *files_args(m))
    assert out["to_publish"] == 5 and out["rounds_waiting"] == 0


def test_a_deck_of_1500_cards_with_pictures(tmp_path, run):
    cards = [seen(n, due="2026-11-%02d" % (n % 28 + 1)) for n in range(1500)]
    docs = deck_docs(cards)
    for n in range(9):
        docs["figures/" + cid(n)], docs["figure-marks/" + cid(n)] = (
            picture(cid(n), 239000),
            mark(cid(n)),
        )
    m = Move(tmp_path, run, docs)
    lists = m.listed(m.source)
    assert os.path.isfile(os.path.join(lists, "cards.2.jsonl"))
    said = m.plan(old=lists)
    assert said["to_store"] == 1520 and said["calls"] == 33
    m.copy()
    assert m.compare()["cards"] == [1500, 1500]


# ---- what is refused -------------------------------------------------------------------------------


def recount(d, **counts):
    said = dict(json.loads((d / "counts.json").read_text()), **counts)
    (d / "counts.json").write_text(json.dumps(said))


def wreck(tmp_path, run, change, **more):
    m = Move(tmp_path, run, rich())
    lists = m.listed(m.source, **more)
    change(tmp_path / os.path.basename(lists))
    return run("inventory", "--old", lists, code=2)["error"]


def lines(f):
    return f.read_text(encoding="utf-8").split("\n")[:-1]


def test_a_list_that_may_not_be_whole_is_refused(tmp_path, run):
    def case(name, change, **more):
        (tmp_path / name).mkdir()
        return wreck(tmp_path / name, run, change, **more)

    def cut(d):
        f = d / "cards.1.jsonl"
        f.write_text(f.read_text(encoding="utf-8")[:-40], encoding="utf-8")

    def drop(d):
        f = d / "cards.1.jsonl"
        f.write_text("\n".join(lines(f)[:-1]) + "\n", encoding="utf-8")

    def twice(d):
        f = d / "cards.1.jsonl"
        rows = lines(f)
        f.write_text("\n".join(rows[:-1] + rows[:1]) + "\n", encoding="utf-8")

    def no_data(d):
        f = d / "figures.1.jsonl"
        rows = [json.loads(x) for x in lines(f)]
        del rows[0]["data"]
        rows[0]["tooLarge"] = True
        f.write_text("\n".join(map(json.dumps, rows)))

    def null_data(d):
        f = d / "deck.1.jsonl"
        rows = [json.loads(x) for x in lines(f)]
        rows[0]["data"] = None
        f.write_text("\n".join(map(json.dumps, rows)))

    def stray(d):
        (d / "cards (1).jsonl").write_text("")

    def keyed_twice(d):
        f = d / "deck.1.jsonl"
        f.write_text(f.read_text().replace('"data": {', '"data": {"a": 1, "a": 2, ', 1))

    def slashed(d):
        f = d / "deck.1.jsonl"
        f.write_text(f.read_text().replace('"id": "unknown"', '"id": "a/b"'))

    assert "not whole JSON" in case("a", cut)
    assert "21 documents were told and 20" in case("b", drop)
    assert "listed twice" in case("c", twice)
    assert "too large" in case("d", no_data)
    assert "too large" in case("e", null_data)
    assert "not named" in case("f", stray)
    assert "one is missing" in case("g", lambda d: (d / "cards.2.jsonl").unlink(), size=7)
    assert "were told" in case("h", lambda d: (d / "cards.3.jsonl").unlink(), size=7)
    assert "no list of `figures`" in case(
        "i", lambda d: [(d / "figures.1.jsonl").unlink(), recount(d, figures=2)]
    )
    assert "run `listed`" in case("j", lambda d: (d / "counts.json").unlink())
    assert "twice in one object" in case("k", keyed_twice)
    assert "no name" in case("l", slashed)
    assert "there twice" in case("m", lambda d: (d / "cards.1.txt").write_text(""))


def test_listed_asks_for_all_that_the_tools_answer_said(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([new(1)]))
    d = m.listed(m.source, counts=False)
    counts = [
        "--count",
        "cards=1",
        "--count",
        "deck=2",
        "--count",
        "figures=0",
        "--count",
        "figure-marks=0",
    ]
    base = ["listed", "--lists", d]
    assert "is needed for signatures" in run(*base, *counts, "--ended", code=2)["error"]
    counts += ["--count", "signatures=0"]
    assert "--ended" in run(*base, *counts, code=2)["error"]
    assert not os.path.exists(os.path.join(d, "counts.json"))
    wrong = [c.replace("cards=1", "cards=2") for c in counts]
    assert "2 documents were told" in run(*base, *wrong, "--ended", code=2)["error"]
    assert "once for each" in run(*base, *counts, "--count", "cards=1", "--ended", code=2)["error"]
    assert "once for each" in run(*base, "--count", "cme=1", "--ended", code=2)["error"]
    assert run(*base, *counts, "--ended")["documents"] == 3


def wrapped(rows, summary, note="After it."):
    return "%s\n<untrusted-document-ab12>\n%s\n</untrusted-document-ab12>\n%s\n" % (
        json.dumps(summary), "\n".join(json.dumps(r) for r in rows), note)  # fmt: skip


def rows_of(f):
    return [json.loads(x) for x in lines(f)]


def test_the_other_forms_an_answer_may_be_saved_in(tmp_path, run):
    m = Move(tmp_path, run, rich())
    whole = move.read_lists(m.listed(m.source))
    for form in ("wrapped", "blocks", "array", "one object", "beside", "got"):
        folder = tmp_path / form.replace(" ", "-")
        m.source.lists(folder)
        for f in sorted(folder.glob("*.1.jsonl")):
            c, rows = f.name.split(".")[0], rows_of(f)
            end = {"count": len(rows), "nextCursor": ""}
            if form == "wrapped":
                f.write_text(wrapped(rows, end))
            elif form == "blocks":
                f.write_text(json.dumps([{"type": "text", "text": wrapped(rows, end)}]))
            elif form == "array":
                f.write_text(json.dumps([end] + rows))
            elif form == "one object":
                f.write_text(json.dumps({"docs": rows, "nextCursor": ""}, indent=1))
            elif form == "beside":
                (folder / (c + ".1.summary.json")).write_text(json.dumps(end))
            elif c == "figures":
                one = rows[0]
                f.write_text(
                    "\n".join(
                        json.dumps({"id": r["id"], "tooLarge": True, "version": 1}) for r in rows
                    )
                )
                for r in rows:
                    head = {"exists": True, "version": 1, "updatedAt": r["updatedAt"]}
                    text = json.dumps(head) + "\n" + json.dumps(r["data"])
                    if r is one:
                        text = json.dumps(r)
                    (folder / ("figures.get.%s.jsonl" % r["id"])).write_text(text)
        if form != "got":
            (folder / "counts.json").unlink()
            empty = {"docs": [], "nextCursor": ""}
            (folder / "signatures.1.jsonl").write_text(json.dumps(empty))
        got = move.read_lists(str(folder))
        assert {p: d["data"] for p, d in got.items()} == {p: d["data"] for p, d in whole.items()}, (
            form
        )


@pytest.mark.parametrize(
    "change, said",
    [
        (lambda t: t.replace('"count": 2', '"count": 3'), "counts 3"),
        (lambda t: t.replace('"nextCursor": ""', '"nextCursor": "x"'), "names a next page"),
        (lambda t: t.replace("\n</untrusted-document-ab12>", ""), "not closed"),
        (lambda t: t + "\n" + t, "more than one"),
        (lambda t: t.replace('"count": 2', '"count": "2"'), "no number"),
        (lambda t: t.replace('"count": 2', '"truncated": true, "count": 2'), "truncated"),
        (lambda t: t.replace("<untrusted-document-ab12>", "<untrusted-document-ab12>\noops"), "not whole"),
        (lambda t: t.replace("<untrusted-document-ab12>", '<untrusted-document-ab12>\n{"a":1}'), "neither"),
        (lambda t: t.replace('"count": 2, ', ""), "without its count"),
    ],
)  # fmt: skip
def test_a_summary_that_disagrees_or_a_broken_wrapper_is_refused(tmp_path, run, change, said):
    m = Move(tmp_path, run, deck_docs([new(1)]))
    d = tmp_path / os.path.basename(m.listed(m.source))
    f = d / "deck.1.jsonl"
    counts = json.loads((d / "counts.json").read_text())
    del counts["deck"]
    (d / "counts.json").write_text(json.dumps(counts))
    good = wrapped(rows_of(f), {"count": 2, "nextCursor": ""})
    f.write_text(good)
    run("inventory", "--old", d)
    f.write_text(change(good))
    assert said in run("inventory", "--old", d, code=2)["error"]


def test_a_missing_page_named_by_its_cursor_is_refused(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([new(n) for n in range(6)]))
    d = tmp_path / os.path.basename(m.listed(m.source, size=2))
    (d / "counts.json").write_text(
        json.dumps(dict.fromkeys(("deck", "figures", "figure-marks", "signatures"), 0))
    )
    (d / "deck.1.jsonl").unlink()

    def beside(*cursors):
        for n, c in enumerate(cursors, 1):
            text = json.dumps({"count": 2, "nextCursor": c})
            (d / ("cards.%d.summary.json" % n)).write_text(text)

    beside("a", "b", None)
    assert len(move.read_lists(str(d))) == 6
    beside("a", "", None)
    assert "says that it is the last" in run("inventory", "--old", d, code=2)["error"]
    beside("a", "a", None)
    assert "same next page" in run("inventory", "--old", d, code=2)["error"]
    (d / "cards.1.summary.json").unlink()
    assert "not known" in run("inventory", "--old", d, code=2)["error"]


def test_a_summary_beside_a_list_must_be_one_and_agree_with_the_lists_own(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([new(1)]))
    d = tmp_path / os.path.basename(m.listed(m.source))
    f, beside = d / "deck.1.jsonl", d / "deck.1.summary.json"
    f.write_text(wrapped(rows_of(f), {"count": 2, "nextCursor": ""}))
    beside.write_text('{"count": 2, "nextCursor": ""}')
    run("inventory", "--old", d)
    beside.write_text('{"count": 3, "nextCursor": ""}')
    assert "disagree" in run("inventory", "--old", d, code=2)["error"]
    beside.write_text('{"note": "none"}')
    assert "no summary" in run("inventory", "--old", d, code=2)["error"]
    beside.rename(d / "deck.2.summary.json")
    assert "no list" in run("inventory", "--old", d, code=2)["error"]


def test_a_document_read_alone_must_be_the_one_listed(tmp_path, run):
    m = Move(
        tmp_path,
        run,
        deck_docs([new(1)], figures__x=picture("x"), **{"figure-marks__x": mark("x")}),
    )
    d = tmp_path / os.path.basename(m.listed(m.source))
    (d / "figures.1.jsonl").write_text(json.dumps({"id": "x", "tooLarge": True, "version": 4}))
    got = d / "figures.get.x.jsonl"

    def said(head, data, name=got):
        name.write_text(json.dumps(head) + "\n" + json.dumps(data))
        return run("inventory", "--old", d, code=2)["error"]

    assert "changed between" in said({"exists": True, "version": 5}, picture("x"))
    assert "in parts" in said({"exists": True, "version": 4, "nextCursor": "p2"}, picture("x"))
    assert "missing" in said({"exists": False}, picture("x"))
    assert "another document" in said({"exists": True, "version": 4}, picture("y"))
    (d / "figures.1.jsonl").write_text(
        json.dumps({"id": "x", "tooLarge": True, "version": 4, "updatedAt": "2026-11-21"})
    )
    assert "changed between" in said({"exists": True, "updatedAt": "2026-11-22"}, picture("x"))
    got.write_text(json.dumps({"exists": True, "version": 4}) + "\n" + json.dumps(picture("x")))
    run("inventory", "--old", d)
    assert "in no list" in said({"exists": True}, picture("z"), d / "figures.get.z.jsonl")


BAD = [
    ("card_id_not_its_own", {"id": "another"}),
    ("card_without_text", {"cloze": None}),
    ("card_state", {"state": "resting"}),
    ("card_reviews", {"log": [["2026-11-10", 5, 0, 10]]}),
    ("card_reviews", {"log": [["2026-11-10", 3]]}),
    ("card_reviews", {"log": "none"}),
    ("card_schedule", {"due": None}),
    ("card_schedule", {"due": "2026-02-30"}),
    ("card_schedule", {"s": 0}),
    ("card_tags", {"tags": "WID"}),
    ("card_blank", {"statement": "x"}),
    ("card_suspended", {"suspended": {"why": 1}}),
]


@pytest.mark.parametrize("what, fields", BAD)
def test_a_card_the_page_would_not_take_is_named_and_stops_the_plan(tmp_path, run, what, fields):
    docs = deck_docs([new(1), dict(seen(2), cloze="{{c1::x}} " + SECRET)])
    docs["cards/" + cid(2)].update(fields)
    m = Move(tmp_path, run, docs)
    out = run("inventory", "--old", m.listed(m.source))
    assert out["problems"] == {what: {"n": 1, "ids": [cid(2)]}}
    assert what in m.plan(code=2)["error"] and not m.out.exists()


def test_other_problems_are_named(tmp_path, run):
    docs = deck_docs([new(1)], figures__a=dict(picture("a"), image="data:image/png;base64,AAAA"))
    docs["figure-marks/b"], docs["figure-marks/a"] = mark("b"), mark("z")
    docs["deck/settings"]["retention"] = 0.2
    docs["deck/summary"].update(total=9, merged=None)
    docs["cards/a b"] = dict(new(5), id="a b")
    m = Move(tmp_path, run, docs)
    out = run("inventory", "--old", m.listed(m.source))["problems"]
    assert set(out) == {
        "picture_not_shown", "picture_missing", "mark_id_not_its_own", "setting_not_taken",
        "summary_total_differs", "summary_names_no_rounds", "card_id",
    }  # fmt: skip
    del docs["deck/summary"]
    m = Move(tmp_path / "x", run, docs, m.files)
    (tmp_path / "x").mkdir()
    assert "no_summary" in run("inventory", "--old", m.listed(m.source))["problems"]


def test_accepted_problems_are_copied_as_they_are(tmp_path, run):
    docs = deck_docs([new(1)])
    docs["deck/summary"]["total"] = 9
    m = Move(tmp_path, run, docs)
    assert "summary_total_differs" in m.plan(code=2)["error"]
    m.plan("--accept-problems")
    m.copy()
    assert m.compare()["same"] and m.target.docs["deck/summary"]["data"]["total"] == 9


def test_a_document_over_the_limit_and_a_folder_in_use_are_refused(tmp_path, run):
    docs = deck_docs([new(1)], deck__big={"t": "ð" * (128 * 1024)})
    m = Move(tmp_path, run, docs)
    assert "over what one document" in m.plan(code=2)["error"]
    m = Move(tmp_path / "x", run, deck_docs([new(1)]), m.files)
    (tmp_path / "x").mkdir()
    old, target = m.listed(m.source), m.listed(m.target)
    base = ["plan", "--old", old, "--old-files", m.files, "--target", target]
    assert (
        "repo" in run(*base, "--slug", SLUG, "--out", os.path.join(move.ROOT, "x"), code=2)["error"]
    )
    assert "not empty" in run(*base, "--slug", SLUG, "--out", old, code=2)["error"]
    link = "https://claude.ai/artifact/" + SLUG
    assert "not its link" in run(*base, "--slug", link, "--out", tmp_path / "o", code=2)["error"]


# ---- the target ------------------------------------------------------------------------------------


def test_an_interrupted_copy_goes_on_and_a_call_sent_twice_writes_once(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(n) for n in range(180)]))
    m.plan()
    keys = [c["arguments"]["idempotencyKey"] for c in m.calls()]
    assert len(set(keys)) == len(keys) == 4
    m.copy(2)
    m.copy(2)
    assert m.target.writes == 100
    assert m.compare(code=1)["differences"]["missing"]["n"] == 82
    said = m.plan()
    assert said["already_there"] == 100 and said["to_store"] == 82 and said["calls"] == 2
    m.copy()
    assert m.compare()["same"] and m.target.writes == 182
    assert m.plan()["calls"] == 0
    # the same plan again has the same keys, on another day too; another attempt has not
    m.target.docs = {}
    m.plan(today="2026-11-29")
    assert [c["arguments"]["idempotencyKey"] for c in m.calls()] == keys
    m.plan("--attempt", "2")
    assert not set(keys) & {c["arguments"]["idempotencyKey"] for c in m.calls()}


def test_anything_else_in_the_target_is_refused(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2)]))
    m.target = Database({"cards/" + cid(1): dict(seen(1), reps=9)})
    said = m.plan(code=2)["error"]
    assert "different: 1: cards/" + cid(1) in said and not m.out.exists()
    m.target = Database({"cards/" + cid(3): seen(3)})
    assert "not in the old deck: 1" in m.plan(code=2)["error"]
    for p in ("deck/signing", "signatures/s1"):
        m.target = Database({p: {"since": SINCE}})
        assert "only after the move" in m.plan(code=2)["error"]


def test_compare_finds_one_changed_review_and_every_other_difference(tmp_path, run):
    m = Move(tmp_path, run, rich())
    m.plan()
    m.copy()
    good = copy.deepcopy(m.target.docs)
    path = "cards/" + cid(4)

    def with_(change):
        m.target.docs = copy.deepcopy(good)
        change(m.target.docs)
        return m.compare(code=1)["differences"]

    diff = with_(lambda d: d[path]["data"]["log"][1].__setitem__(1, 2))
    assert diff == {"different": {"n": 1, "ids": [path]}}
    diff = with_(lambda d: d[path]["data"]["log"].pop())
    assert diff["reviews"]["ids"] == [cid(4)] and diff["different"]["n"] == 1
    diff = with_(lambda d: d["cards/" + cid(3)]["data"].update(due="2026-12-02"))
    assert diff["due"]["ids"] == [cid(3)] and TODAY in diff["queue_days"]["ids"]
    diff = with_(lambda d: d.pop("figures/" + cid(13)))
    assert diff == {"missing": {"n": 1, "ids": ["figures/" + cid(13)]}}
    diff = with_(lambda d: d.update({"cards/x": {"data": dict(new(9), id="x"), "version": 1}}))
    assert diff["extra"]["ids"] == ["cards/x"]
    diff = with_(lambda d: d.update({"signatures/s": {"data": {"id": "s"}, "version": 1}}))
    assert diff == {"signing": {"n": 1, "ids": ["signatures/s"]}}
    diff = with_(lambda d: d["cards/" + cid(2)]["data"]["odd"].update(count="3"))
    assert diff["different"]["ids"] == ["cards/" + cid(2)]
    # how the database orders keys or writes 4.0 is no difference
    m.target.docs = {
        p: {"data": json.loads(json.dumps(d["data"], sort_keys=True).replace("30.0", "30")), "version": 7}
        for p, d in good.items()
    }  # fmt: skip
    assert m.compare()["same"]


def test_a_plan_changed_after_it_was_made_compares_nothing(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1)]))
    m.plan()
    m.copy()
    f = m.out / "expected.json"
    f.write_text(f.read_text().replace('"reps":1', '"reps":2'))
    assert "changed after" in m.compare(code=2)["error"]


# ---- what the owner signed -------------------------------------------------------------------------

STATE = {"since": SINCE, "read": "2026-11-20T00:00:00Z", "merged": "2026-11-20T00:00:00Z"}


def entry(n, action, claim=1, at="2026-11-10T08:00:00.000Z", **more):
    c = rests(claim, "rnd-%016d" % claim)
    out = {
        "id": "sg-%d" % n, "point": c["point"], "claim": c["id"], "action": action, "note": None, "edit": None,
        "sign": action != "dispute", "at": at, "fact": "drug-1/setting/dose", "card_session": None, "card": None,
        "seen": {k: c[k] for k in ("statement", "locator", "url", "standing")}, "done": True,
    }  # fmt: skip
    return dict(out, **more)


def on(n, claim=1, **more):
    return dict(seen(n), rests_on=[rests(claim, "rnd-%016d" % claim)], **more)


def signed_deck(tmp_path, run, cards, sigs, state=STATE, signing=SINCE, rounds=None):
    docs = deck_docs(cards)
    docs.update({"signatures/" + s["id"]: s for s in sigs})
    if state:
        docs["deck/signing"] = state
    return Move(tmp_path, run, docs, deck_folder(tmp_path, rounds, signing))


def opened(tmp_path, db, files, **more):
    """The real page on a database: its cards afterwards, and what it shows."""
    out = page(tmp_path, db=copy.deepcopy(db), files=files, today=TODAY, owner=True, **more)
    ids = out["ids"]
    return (
        {k: v for k, v in out["db"].items() if k.startswith("cards/")},
        [ids["n-due"]["text"], ids["n-new"]["text"], ids["n-total"]["text"], ids["cloze"]["html"]],
        out["db"]["deck/summary"],
    )


@pytest.mark.parametrize(
    "kind",
    [
        "refused, brought back",
        "refused for another reason",
        "settled",
        "edit owed",
        "dispute owed",
        "refused owed",
        "rejected late",
        "not set up",
        "being set up",
    ],
)
def test_without_the_entries_the_real_page_shows_the_same_deck(tmp_path, run, kind):
    """The proof the move rests on (issue #791, "To settle before the rehearsal"): the old page opened
    on the old deck with its entries, the new one on what is stored, with none and nothing set up."""
    edit = {"statement": "A widget takes 5 mg daily."}
    cards = [on(1), on(2), seen(3), on(4, claim=2), new(6)]
    sigs, state, signing, changed = [], STATE, SINCE, {}
    owed = entry(1, "edit", edit=edit, card="Take {{c1::5 mg}}", done=False)
    if kind == "settled":  # the page itself makes the edit's change first
        first = signed_deck(tmp_path / "f", run, cards, [owed])
        got = page(tmp_path, db={p: d["data"] for p, d in first.source.docs.items()}, files=first.files,
                   today=TODAY, owner=True)["db"]  # fmt: skip
        cards = [v for k, v in got.items() if k.startswith("cards/")]
        sigs = [v for k, v in got.items() if k.startswith("signatures/")]
        assert sum(bool(c.get("signs")) for c in cards) == 2
        assert [c["suspended"] for c in cards if c["id"] == cid(2)] == ["claim_aside"]
    elif kind == "edit owed":
        sigs = [entry(1, "edit", edit=edit, card="Take {{c1::5 mg}} now", done=False)]
        changed = {cid(1): "entry", cid(2): "entry"}
    elif kind == "dispute owed":
        sigs = [entry(1, "dispute", note="Wrong.", done=False), entry(2, "sign", claim=2)]
        changed = {cid(1): "entry", cid(2): "entry"}
    elif kind == "refused owed":
        sigs = [entry(1, "sign")]
        state = dict(STATE, refused={"sg-1": {"why": "changed", "reason": "It changed."}})
        changed = {cid(1): "refused", cid(2): "refused"}
    elif kind == "refused, brought back":  # set aside once already, and found right by him since
        sigs = [entry(1, "sign", aside=True)]
        state = dict(STATE, refused={"sg-1": {"why": "changed", "reason": "It changed."}})
    elif kind == "refused for another reason":
        sigs = [entry(1, "sign")]
        state = dict(STATE, refused={"sg-1": {"why": "unknown", "reason": "No such claim."}})
    elif kind == "rejected late":  # brought by a round after his Wrong, never opened since
        sigs = [entry(1, "dispute", note="Wrong.")]
        cards[0].update(suspended="flagged", flag={"on": TODAY})
        changed = {cid(2): "rejected"}
    elif kind == "not set up":  # nothing of it counts, on either page
        sigs, signing = [entry(1, "dispute", note="Wrong.", done=False)], None
    else:
        sigs, state = [entry(1, "dispute", note="W.", done=False)], dict(STATE, setting_up=True)
    m = signed_deck(tmp_path, run, cards, sigs, state, signing)
    more = ["--signatures-merged"] if kind in ("not set up", "being set up") else []
    said = m.plan(*more)
    assert said["changed_cards"] == len(changed)
    manifest = json.loads((m.out / "manifest.json").read_text())
    assert {
        p[6:]: d["changed"] for p, d in manifest["documents"].items() if "changed" in d
    } == changed
    m.copy()
    assert m.compare()["same"]
    held = {p: d["data"] for p, d in m.target.docs.items() if not p.startswith("cme/")}
    assert not [p for p in held if p.startswith("signatures/") or p == "deck/signing"]
    out = run("files", *files_args(m))
    assert out["signing_taken_out"] is bool(signing)
    publish_to(tmp_path / "new-files", json.loads(read(out["arguments"])))
    before = {p: d["data"] for p, d in m.source.docs.items()}
    old_cards, old_shown, old_summary = opened(tmp_path, before, m.files)
    new_cards, new_shown, new_summary = opened(tmp_path, held, tmp_path / "new-files")
    assert new_cards == old_cards == {p: d for p, d in held.items() if p.startswith("cards/")}
    assert new_shown == old_shown
    old_summary.pop("claims_moved", None)
    assert new_summary == old_summary


def test_entries_not_yet_in_the_bank_stop_the_plan(tmp_path, run):
    late = entry(2, "sign", at="2026-11-27T08:00:00.000Z")
    refused = entry(3, "sign", at="2026-11-27T09:00:00.000Z")
    state = dict(STATE, refused={"sg-3": {"why": "gone", "reason": "x"}})
    m = signed_deck(tmp_path, run, [on(1)], [entry(1, "sign"), late, refused], state)
    assert "1 of 3 entries" in m.plan(code=2)["error"]
    said = m.plan("--signatures-merged")["left_out"]
    assert said["signatures"] == 3 and said["not_yet_in_the_bank"] == 1 and said["deck_signing"]
    # read by a preparation is not merged
    m = signed_deck(tmp_path / "x", run, [on(1)], [late], dict(STATE, read="2026-11-28T00:00:00Z"))
    assert "1 of 1" in m.plan(code=2)["error"]
    m = signed_deck(tmp_path / "y", run, [on(1)], [entry(1, "sign")], None)
    assert "1 of 1" in m.plan(code=2)["error"]


def test_the_owner_is_told_which_cards_no_longer_say_that_he_signed_them(tmp_path, run):
    sigs = [entry(1, "sign"), entry(2, "dispute", claim=2, note="Wrong.")]
    m = signed_deck(tmp_path, run, [on(1), on(2, claim=2, suspended="claim_aside")], sigs)
    left = m.plan()["left_out"]
    assert left["cards_signed_here"] == 1 and left["cards_aside_as_wrong"] == 1


def test_a_waiting_round_on_a_rejected_claim_must_reach_the_old_deck_first(tmp_path, run):
    card_ = dict(round_card(5, session="S0002"), rests_on=[rests(1, "rnd-%016d" % 1)])
    rounds = {"S0001": [], "S0002": [card_]}
    m = signed_deck(tmp_path, run, [seen(1)], [entry(1, "dispute", note="W.")], rounds=rounds)
    said = m.plan(code=2)["error"]
    assert "open the old deck once" in said and cid(5) in said
    # and one that says nothing against it does not
    m = signed_deck(tmp_path / "x", run, [seen(1)], [entry(1, "sign")], rounds=rounds)
    assert m.plan()["rounds_waiting"] == 1


# ---- the files -------------------------------------------------------------------------------------


def listing(tmp_path, folder, name, more=()):
    rows = [{"path": "index.html", "size": 1, "content_type": "text/html", "sha256": "0"}]
    for f in sorted((folder / "cards").glob("*.json")) if folder else ():
        body = f.read_bytes()
        rows.append(
            {
                "path": "cards/" + f.name,
                "size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
        )
    f = tmp_path / name
    f.write_text(wrapped(rows + list(more), {"count": len(rows)}))
    return str(f)


def files_args(m, target=None, out="files", old=None):
    return [
        "--old", old or m.listed(m.source), "--old-files", m.files, "--listing", listing(m.tmp, m.files, "old.txt"),
        "--target-listing", target or listing(m.tmp, None, "new.txt"), "--slug", SLUG, "--base-version", "v7",
        "--out", m.tmp / out,
    ]  # fmt: skip


def publish_to(folder, arguments):
    for f in arguments["files"]:
        (folder / f["as"]).parent.mkdir(parents=True, exist_ok=True)
        (folder / f["as"]).write_text(read(f["path"]))


def test_the_files_go_whole_and_no_round_is_read_twice_or_missed(tmp_path, run):
    rounds = {"S0001": [round_card(1)], "S0002": [round_card(2, session="S0002")]}
    files = deck_folder(
        tmp_path, rounds, SINCE, suggestions={"replies": []}, unlisted={"cards": []}
    )
    card_ = seen(1)
    m = Move(tmp_path, run, deck_docs([card_]), files)
    assert m.plan()["rounds_waiting"] == 1
    m.copy()
    out = run("files", *files_args(m))
    assert out["to_publish"] == 5 and out["rounds_read_already"] == 1 and out["rounds_waiting"] == 1
    args = json.loads(read(out["arguments"]))
    assert args["slug"] == SLUG and args["base_version"] == "v7"
    assert args["files"][-1]["as"] == "cards/index.json"
    assert all(os.path.isabs(f["path"]) for f in args["files"])
    publish_to(tmp_path / "new", args)
    index = json.loads((tmp_path / "new" / "cards" / "index.json").read_text())
    assert index == {"schema": 1, "sessions": ["S0001", "S0002"]}
    held = {p: d["data"] for p, d in m.target.docs.items() if not p.startswith("cme/")}
    got = page(tmp_path, db=held, files=tmp_path / "new", today=TODAY)["db"]
    assert got["cards/" + cid(1)] == card_ and got["cards/" + cid(2)]["state"] == "new"
    # sent already: nothing is sent again; another file of that name is not written over
    there = listing(tmp_path, tmp_path / "new", "there.txt")
    assert run("files", *files_args(m, there, "again"))["to_publish"] == 0
    (tmp_path / "new" / "cards" / "S0001.json").write_text("{}")
    there = listing(tmp_path, tmp_path / "new", "there.txt")
    assert (
        "different: cards/S0001.json"
        in run("files", *files_args(m, there, "more"), code=2)["error"]
    )


def test_files_that_need_two_calls_or_a_list_of_something_else_are_refused(tmp_path, run):
    files = deck_folder(tmp_path, {"S%04d" % n: [] for n in range(260)})
    m = Move(tmp_path, run, deck_docs([seen(1)]), files)
    assert "more than one publish_files" in run("files", *files_args(m), code=2)["error"]
    other = tmp_path / "other.txt"
    other.write_text('{"count": 0, "nextCursor": ""}')
    assert "no index.html" in run("files", *files_args(m, str(other)), code=2)["error"]
    assert not (tmp_path / "files").exists()


def test_a_second_reading_is_settled_on_the_day_of_the_first(tmp_path, run):
    sigs = [entry(1, "dispute", note="W.", done=False)]
    m = signed_deck(tmp_path, run, [on(1), seen(3)], sigs)
    m.plan()
    m.copy()
    one, other = m.out, "99999999" + SLUG[8:]
    said = m.plan("--previous", one, today="2026-12-09")
    assert said["to_store"] == 0 and said["already_there"] == 4
    args = [
        "plan",
        "--old",
        m.listed(m.source),
        "--old-files",
        m.files,
        "--target",
        m.listed(m.target),
    ]
    args += ["--slug", other, "--previous", one, "--out", tmp_path / "o"]
    assert "another target" in run(*args, code=2)["error"]


def test_a_file_missing_changed_or_not_listed_is_refused(tmp_path, run):
    files = deck_folder(tmp_path, {"S0001": [], "S0002": []})
    m = Move(tmp_path, run, deck_docs([seen(1)]), files)
    args = files_args(m)
    waiting, read = files / "cards" / "S0002.json", files / "cards" / "S0001.json"
    kept = read.read_text()
    read.write_text(kept + "\n")
    assert "not what the list names" in run("files", *args, code=2)["error"]
    read.unlink()
    assert "listed and not saved" in run("files", *args, code=2)["error"]
    read.write_text(kept)
    (files / "cards" / "extra.json").write_text("{}")
    assert "saved and not listed" in run("files", *args, code=2)["error"]
    (files / "cards" / "extra.json").unlink()
    waiting.unlink()
    assert "whose file is not here: S0002" in run("files", *args, code=2)["error"]
    assert "whose file is not here: S0002" in m.plan(code=2)["error"]
    waiting.write_text('{"cards": ')
    assert "not JSON" in m.plan(code=2)["error"]
    (files / "cards" / "index.json").unlink()
    assert not (tmp_path / "files").exists()
    waiting.write_text('{"cards": []}')
    assert "no cards/index.json" in m.plan(code=2)["error"]


# ---- the deck changed meanwhile --------------------------------------------------------------------


def review(db, n, rating=3):
    d = db.docs["cards/" + cid(n)]
    d["data"]["log"].append([TODAY, rating, 18, 40])
    d["data"].update(last=TODAY, due="2027-01-07", reps=2)
    d["version"] += 1


def test_a_review_made_after_the_reading_is_found_and_carried_over(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2), new(3)]))
    first = m.listed(m.source)
    m.plan(old=first)
    m.copy()
    one = m.out
    m.source.docs["cards/" + cid(3)]["version"] += 1  # written again, the same
    out = run("changed", "--old", first, "--again", m.listed(m.source))
    assert out["same"] and out["written_again_unchanged"] == 1
    review(m.source, 1)
    m.source.docs["cards/" + cid(9)] = {"data": new(9), "version": 1}
    m.source.docs["deck/summary"]["data"].update(total=3, new=1)
    del m.source.docs["cards/" + cid(3)]
    again = m.listed(m.source)
    out = run("changed", "--old", first, "--again", again, code=1)["differences"]
    assert {k: v["n"] for k, v in out.items()} == {"added": 1, "removed": 1, "changed": 2}
    said = m.plan("--previous", one, old=again)
    assert (said["to_store"], said["to_delete"], said["already_there"]) == (3, 1, 2)
    m.copy()
    assert m.compare()["same"] and m.compare(code=1, plan=one)["differences"]["reviews"]
    assert len(m.target.docs["cards/" + cid(1)]["data"]["log"]) == 2
    assert cid(3) not in str(sorted(m.target.docs))


def test_after_the_switch_only_what_the_old_deck_alone_changed_is_carried_over(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2), seen(3)]))
    m.plan()
    m.copy()
    one = m.out
    review(m.source, 1)  # an old page still open somewhere
    m.source.docs["deck/summary"]["data"]["new"] = 4
    review(m.target, 2, 4)  # and the learner at work on the new one
    m.target.docs["deck/summary"]["data"]["new"] = 5
    m.target.docs["deck/summary"]["version"] += 1
    m.target.docs["deck/days"] = {"data": {"schema": 1, "days": {TODAY: "r"}}, "version": 3}
    m.target.docs["deck/signing"] = {"data": {"since": READ}, "version": 1}
    said = m.plan("--previous", one, today="2026-12-01")
    assert said["to_store"] == 1 and said["kept_in_target"] == 3
    m.copy()
    held = {p: d["data"] for p, d in m.target.docs.items()}
    assert held["cards/" + cid(1)]["log"][-1][1] == 3 and held["cards/" + cid(2)]["log"][-1][1] == 4
    assert held["deck/summary"]["new"] == 5 and held["deck/days"]["days"] == {TODAY: "r"}
    assert m.compare(0, None, "--after-switch")["same"]
    # the same card reviewed on both: said, and settled by the one who asks
    review(m.source, 3)
    review(m.target, 3, 2)
    said = m.plan("--previous", one, code=2)["error"]
    assert "changed in both decks" in said and cid(3) in said and cid(1) not in said
    m.plan("--previous", one, "--keep-new")
    m.copy()
    assert m.target.docs["cards/" + cid(3)]["data"]["log"][-1][1] == 2 and m.compare()["same"]
    assert "--previous" in m.plan("--keep-new", code=2)["error"]


# Chains of carry-overs (review M1, 2026-12-23): the second one wrote old cards over the new page's.

AFTER = (0, None, "--after-switch")


def folio_works(m, *cards, day="2026-11-29"):
    """What the new page does on a day: reviews with its mark, its summary and the chain of days."""
    for n in cards:
        d = m.target.docs["cards/" + cid(n)]
        d["data"]["log"].append([day, 3, 5, 12, "mark-%s-%d" % (day, n)])
        d["data"].update(last=day, due="2026-12-11")
        d["version"] += 1
    days = m.target.docs.setdefault("deck/days", {"data": {"schema": 1, "days": {}}, "version": 0})
    days["data"]["days"][day] = "r"
    days["version"] += 1
    m.target.docs["deck/summary"]["data"]["updated"] = day
    m.target.docs["deck/summary"]["version"] += 1


def logs(db):
    return {p: len(d["data"]["log"]) for p, d in db.docs.items() if p.startswith("cards/")}


@pytest.mark.parametrize("compared", [True, False])
def test_three_carry_overs_after_the_switch_never_touch_what_folio_wrote(tmp_path, run, compared):
    m = Move(tmp_path, run, deck_docs([seen(n) for n in range(1, 9)]))
    m.plan()
    m.copy()
    assert m.compare()["same"]
    folio_works(m, 1, 2)
    for turn, late in enumerate((5, 6, 7), 1):
        review(m.source, late)
        m.source.docs["deck/summary"]["data"]["new"] = turn
        before = copy.deepcopy(m.target.docs)
        said = m.plan("--previous", m.out)
        assert (said["to_store"], said["to_delete"]) == (1, 0), turn
        m.copy()
        changed = {p for p, d in m.target.docs.items() if before.get(p) != d}
        assert changed == {"cards/" + cid(late)}
        if compared:
            out = m.compare(*AFTER)
            assert out["ok"] and out["same"]
        folio_works(
            m, 1, late, day="2026-11-3%d" % (turn - 1) if turn == 1 else "2026-12-0%d" % turn
        )
        out = m.compare(*AFTER)  # the learner's own work since, named as such and no loss
        assert out["ok"] and not out["same"] and out["learners_own"]["n"] == 4
    want = {cid(1): 5, cid(2): 2, cid(3): 1, cid(4): 1, cid(5): 3, cid(6): 3, cid(7): 3, cid(8): 1}
    assert logs(m.target) == {"cards/" + i: n for i, n in want.items()}
    assert len(m.target.docs["deck/days"]["data"]["days"]) == 4


def test_a_chain_before_the_switch_goes_on_after_it(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(n) for n in range(1, 6)]))
    m.plan()
    m.copy()
    m.compare()
    for late in (1, 2):  # both before the switch: the target is still all ours
        review(m.source, late)
        m.source.docs["deck/summary"]["data"]["new"] = late
        assert m.plan("--previous", m.out)["to_store"] == 2  # the card and the summary
        m.copy()
        assert m.compare()["same"]
    folio_works(m, 1, 3)
    review(m.source, 2, 4)  # again on the card carried over before
    said = m.plan("--previous", m.out)
    assert said["to_store"] == 1 and said["kept_in_target"] == 4
    m.copy()
    assert m.compare(*AFTER)["same"]
    assert [logs(m.target)["cards/" + cid(n)] for n in (1, 2, 3, 4)] == [3, 3, 2, 1]
    # a card reviewed on both sides stops it; what --keep-new left behind is not asked again
    review(m.source, 1)
    said = m.plan("--previous", m.out, code=2)["error"]
    assert "changed in both decks" in said and cid(1) in said


def test_what_keep_new_left_behind_stays_settled_through_the_chain(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(n) for n in range(1, 5)]))
    m.plan()
    m.copy()
    m.compare()
    folio_works(m, 1)
    review(m.source, 1)
    m.plan("--previous", m.out, "--keep-new")
    m.copy()
    for late in (2, 3):
        review(m.source, late)
        assert m.plan("--previous", m.out)["to_store"] == 1
        m.copy()
        assert m.compare(*AFTER)["same"]
    review(m.source, 1)  # a further one is asked about again
    assert cid(1) in m.plan("--previous", m.out, code=2)["error"]
    assert logs(m.target)["cards/" + cid(1)] == 2


def test_a_carry_over_that_was_never_sent_is_not_forgotten(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(n) for n in range(1, 6)]))
    m.plan()
    m.copy()
    m.compare()
    folio_works(m, 1)
    review(m.source, 2)
    m.source.docs["cards/" + cid(9)] = {"data": new(9), "version": 1}
    m.source.docs["deck/summary"]["data"]["total"] = 6
    m.plan("--previous", m.out)  # and its calls are not made
    out = m.compare(1, None, "--after-switch")
    assert out["differences"]["different"]["ids"] == ["cards/" + cid(2)]
    assert out["differences"]["missing"]["ids"] == ["cards/" + cid(9)]
    unsent = m.out
    review(m.source, 3)
    assert m.plan("--previous", unsent)["to_store"] == 3
    m.copy()
    assert m.compare(*AFTER)["same"]
    assert [logs(m.target)["cards/" + cid(n)] for n in (1, 2, 3, 9)] == [2, 2, 2, 0]


def test_work_begun_before_any_comparison_still_proves_the_first_copy(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), new(2)]))
    m.plan()
    m.copy()
    folio_works(m, 2)
    m.target.docs["deck/settings"]["data"]["new_per_day"] = 3
    review(m.source, 1)
    assert m.compare(*AFTER)["learners_own"]["n"] == 4
    (m.out / move.ARRIVED).unlink()
    assert m.plan("--previous", m.out)["to_store"] == 1


def test_a_lost_carry_over_on_a_card_reviewed_since_is_said(tmp_path, run):
    """Never sent, and the learner reviewed the card as it was: neither step may call that done."""
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2), seen(3)]))
    m.plan()
    m.copy()
    m.compare()
    review(m.source, 1)
    m.source.docs["cards/" + cid(2)]["data"]["retired"] = True  # a change without a review
    m.plan("--previous", m.out)
    folio_works(m, 1, 2)
    diff = m.compare(1, None, "--after-switch")["differences"]
    assert diff["different"]["ids"] == ["cards/" + cid(1)]
    assert diff["not_seen_to_arrive"]["ids"] == ["cards/" + cid(2)]
    said = m.plan("--previous", m.out, code=2)["error"]
    assert "never seen to arrive" in said and cid(1) in said and cid(2) in said


def test_an_old_version_over_the_learners_is_a_loss_and_never_the_same(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2), seen(3)]))
    m.plan()
    m.copy()
    m.compare()
    old = copy.deepcopy(m.target.docs)
    folio_works(m, 1, 2)
    review(m.source, 3)
    m.plan("--previous", m.out)
    m.copy()
    good = copy.deepcopy(m.target.docs)
    assert m.compare(*AFTER)["same"]

    def lost(change):
        m.target.docs = copy.deepcopy(good)
        change(m.target.docs)
        out = m.compare(1, None, "--after-switch")
        assert not out["ok"] and not out["same"]
        return {k: v["ids"] for k, v in out["differences"].items()}

    one = "cards/" + cid(1)
    assert lost(lambda d: d.update({one: old[one]}))["old_version_again"] == [one]
    assert lost(lambda d: d.pop("deck/days"))["missing"] == ["deck/days"]
    assert lost(lambda d: d.pop(one))["missing"] == [one]
    assert lost(lambda d: d[one]["data"]["log"].pop(0))["different"] == [one]
    gone = copy.deepcopy(good)
    del gone[one]
    m.target.docs = gone
    assert "gone from it now" in m.plan("--previous", m.out, code=2)["error"]


def test_what_a_round_a_signature_or_a_removed_picture_did_is_no_loss(tmp_path, run):
    docs = deck_docs([seen(n) for n in range(1, 5)])
    docs["figures/" + cid(4)], docs["figure-marks/" + cid(4)] = picture(cid(4)), mark(cid(4))
    m = Move(tmp_path, run, docs)
    m.plan()
    m.copy()
    m.compare()
    now = m.target.docs
    c = now["cards/" + cid(1)]["data"]
    c.update(update=True, session="S0009", released="2027-01-01", log=[], state="new", s=None)
    c = now["cards/" + cid(2)]["data"]
    c.update(signs=[{"sig": "sg-1", "was": {"log": c["log"]}}], log=[], state="new", s=None)
    now["figure-marks/" + cid(4)]["data"] = mark(cid(4), False)
    del now["figures/" + cid(4)]
    out = m.compare(*AFTER)
    assert out["ok"] and out["learners_own"]["n"] == 4
    assert "figures/" + cid(4) in m.compare(code=1)["differences"]["missing"]["ids"]
    # reviews gone without any of these is a loss
    kept = c.pop("signs")
    diff = m.compare(1, None, "--after-switch")["differences"]
    assert diff["different"]["ids"] == ["cards/" + cid(2)]
    c["signs"] = kept
    now["cards/" + cid(1)]["data"]["update"] = False
    diff = m.compare(1, None, "--after-switch")["differences"]
    assert diff["different"]["ids"] == ["cards/" + cid(1)]
    now["cards/" + cid(1)]["data"].update(update=True, released="2000-01-01")
    diff = m.compare(1, None, "--after-switch")["differences"]
    assert diff["different"]["ids"] == ["cards/" + cid(1)]
    review(m.source, 3)
    said = m.plan("--previous", m.out)
    assert said["to_store"] == 1  # the picture he removed does not come back
    m.copy()
    assert m.compare(*AFTER)["same"]


def test_a_plan_from_before_the_history_is_followed_only_while_it_is_safe(tmp_path, run):
    m = Move(tmp_path, run, deck_docs([seen(1), seen(2)]))
    m.plan()
    m.copy()
    f = m.out / "manifest.json"
    old = json.loads(f.read_text())
    del old["history"]
    f.write_text(json.dumps(old))
    review(m.source, 1)
    one = m.out
    assert m.plan("--previous", one)["to_store"] == 1
    f.write_text(json.dumps(dict(old, kept_in_target=["cards/" + cid(2)])))
    assert "give the first plan" in m.plan("--previous", one, code=2)["error"]


# ---- the closed page and the report ----------------------------------------------------------------

LINK = "https://claude.ai/artifact/%s?a=1&b=2#cards" % SLUG


def test_the_closed_page_links_to_the_cards_and_does_nothing_else(tmp_path, run):
    f = tmp_path / "closed.html"
    run("closed-page", "--url", LINK, "--out", f)
    text = f.read_text()
    assert (
        text.startswith("<!DOCTYPE html>")
        and "<script" not in text
        and "claude" not in text.replace(html.escape(LINK), "")
    )
    assert (
        re.findall(r'href="([^"]*)"', text) == [html.escape(LINK)]
        and "src=" not in text
        and "url(" not in text
    )
    said = re.search(r"<p>(.*?)</p>", text, re.S).group(1)
    assert len(re.findall(r"\.(?:\s|$)", said)) == 2 and "button" not in text
    for token in (
        "#2f5a50",
        "#1d211f",
        "#171b1a",
        "#9fbab0",
        "safe-area-inset",
        "viewport-fit=cover",
    ):
        assert token in text
    for bad in (
        "http://claude.ai/x#cards",
        "https://claude.ai/x",
        'https://claude.ai/"x#cards',
        "javascript:1#cards",
    ):
        run("closed-page", "--url", bad, "--out", tmp_path / "no.html", code=2)
    assert not (tmp_path / "no.html").exists()
    run("closed-page", "--url", LINK, code=2)  # fmt: skip


def test_the_way_back_is_said(capsys):
    assert maintain.main(["move-deck", "closed-page", "--restore"]) == 0
    said = capsys.readouterr().out
    assert "index.html from the backup" in said and "base_version" in said
    # the commands it and the procedure name are the engine's, with options that it takes
    guide = read(os.path.join(ROOT, "docs", "moving-the-deck.md"))
    for text in (said, guide):
        assert "settings --work J --deck-home own" in text and "cards_on_page.url" in text
        for line in re.findall(r"cme\.py (open|settings) ([^\n(]*)", text):
            words = re.sub(r'"[^"]*"', "x", line[1]).split()
            cme.build_parser().parse_args([line[0], *words])


def test_the_report_is_one_plain_page(tmp_path, run):
    sigs = [entry(1, "dispute", note="W.", done=False), entry(2, "sign", claim=2)]
    m = signed_deck(tmp_path, run, [on(1), on(2, claim=2), seen(3)], sigs)
    m.plan()
    f = tmp_path / "r.txt"
    run("report", "--plan", m.out, "--out", f)
    text = f.read_text()
    assert (
        "Not done yet" in text
        and "1 card is stored as the old deck" in text
        and "2 signatures" in text
    )
    m.copy()
    m.compare(0, None, "--save", tmp_path / "c.json")
    run("report", "--plan", m.out, "--compared", tmp_path / "c.json", "--out", f)
    text = f.read_text()
    assert "is the same" in text and "Cards 3 of 3; reviews 3 of 3." in text
    m.target.docs.pop("cards/" + cid(3))
    m.compare(1, None, "--save", tmp_path / "c.json")
    run("report", "--plan", m.out, "--compared", tmp_path / "c.json", "--out", f)
    text = f.read_text()
    assert "NOT the same" in text and "missing: 1" in text and SECRET not in text
    assert len(text.split("\n")) < 50 and all(len(x) < 130 for x in text.split("\n"))


def test_without_node_the_move_stops(tmp_path, run, monkeypatch):
    m = Move(tmp_path, run, deck_docs([seen(1)]))
    old = m.listed(m.source)
    monkeypatch.setattr(move.shutil, "which", lambda name: None)
    monkeypatch.setattr(maintain, "move_deck_module", lambda: move)
    assert "node is needed" in run("inventory", "--old", old, code=2)["error"]


def test_the_new_page_is_judged_by_its_own_scripts_once_they_are_there(tmp_path, monkeypatch):
    # today both are there: the old page's stand in deck.html, the new page's in its own files, the
    # same code but for the lines that test_folio_shell.py names
    old, new = move.deck_scripts(), move.deck_scripts(new=True)
    assert len(old) == len(new) == 5 and old != new
    assert all(n.split("\n")[-2:] == o.split("\n")[-2:] for o, n in zip(old, new))
    assert all(n.startswith("// SPDX-License-Identifier") for n in new)
    monkeypatch.setattr(move, "TEMPLATES", str(tmp_path))
    with pytest.raises(move.Refused):
        move.deck_scripts()
    js = tmp_path / "folio" / "js"
    js.mkdir(parents=True)
    for name in move.SCRIPTS:
        (js / (name + ".js")).write_text("// " + name)
    assert move.deck_scripts() == move.deck_scripts(new=True) == ["// " + n for n in move.SCRIPTS]
    blocks = ['<script id="%s">old</script>' % n for n in move.SCRIPTS]
    (tmp_path / "deck.html").write_text("".join(blocks))
    assert move.deck_scripts() == ["old"] * 5 and move.deck_scripts(new=True)[0] == "// fsrs"
