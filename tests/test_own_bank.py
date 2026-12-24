# SPDX-License-Identifier: MIT
"""Issue #837 (spec #821, ADR 0044): a round works with the learner's own, private claims bank,
which one setting names: `config.claims_bank`, "page" (their own store) or "owner/name" (a private
GitHub repository). What a round adds is one document, kept in the store with the save and listed
in the ledger until it is in the bank.

The real commands run: cme.py, and scripts/bank_repo.py against a repository in a folder (git's own
`insteadOf` stands in for github.com, a stub for `gh`). Only what is printed and written is read.
Every claim is made up: widgets."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SKILL
from examples import cme
from test_claims_out import wid as author_claim
from test_claims_plan import bank_file, claim, learner, plan_subtopics
from test_claims_submit import PLAYED_DAY, new_session, save, write_round
from test_finish_prepare import DAY, Next
from test_live_findings import close, finding
from test_turn_prepare import turn

REPO = "ann/widget-bank"
SCRIPT = os.path.join(SKILL, "scripts", "bank_repo.py")
OWN = {"claims_first": True, "claims_bank": "page"}


# ---------------------------------------------------------------- the setting


def settings(w, value, ok=True, day=DAY):
    r = w.run(
        *("--today", day, "settings", "--work", w.path),
        *("--config", json.dumps({"claims_bank": value})),
        ok=ok,
    )
    return json.loads(r.stdout)


@pytest.mark.parametrize(
    "value",
    [
        "https://github.com/EliasEythorsson/clinical-cme.git",
        "eliaseythorsson/clinical-cme",
        "/home/ann/bank",
        "ann",
        "ann/..",
        "ann/b;touch x",
        "ann/$(id)",
        "ann/bank\n",
        "-ann/bank",
        True,
        7,
    ],
)
def test_what_is_no_place_for_a_private_bank_is_refused(tmp_path, value):
    w = learner(tmp_path)
    if value == "ann/bank\n":  # a line end round the name is cut, as round a library's
        assert "ask first" in settings(w, value, ok=False)["error"]
        return
    out = settings(w, value, ok=False)
    assert out["ok"] is False and "claims_bank" in out["error"]
    assert "ask first" not in out["error"]


def test_a_stored_value_that_is_no_place_is_read_as_the_page(tmp_path):
    """A hand edit of the ledger must not reach a command line."""
    for value in ("ann/b; touch x", "eliaseythorsson/clinical-cme", "ann/x.git", 7, "", None):
        st = {"config": dict(OWN, claims_bank=value)}
        assert cme.own_bank(st) == cme.Place("page", None)
    assert cme.own_bank({"config": dict(OWN)}).kind == "page"
    assert cme.own_bank({"config": dict(OWN, claims_first=False)}) is None


def test_the_page_is_named_at_once_and_a_prepared_round_is_kept(tmp_path):
    w = learner(tmp_path)
    out = settings(w, "page")
    assert out["prepared"]["kept"] is True
    assert out["claims_bank"] == {"place": "page", "waiting": 0, "claims": 0, "bytes": 0}
    assert settings(w, None)["claims_bank"]["place"] == "page"  # not chosen: the page


# ---------------------------------------------------------------- a repository on GitHub


class GitHub:
    """A repository in a folder that git finds under github.com, and a `gh` that answers for it."""

    def __init__(self, tmp_path, private="true"):
        self.root, self.bare = tmp_path, tmp_path / "hub" / (REPO + ".git")
        self.bare.mkdir(parents=True)
        self.git("init", "-q", "--bare", "-b", "main", cwd=self.bare)
        self.git("config", "uploadpack.allowFilter", "true", cwd=self.bare)
        bin_ = tmp_path / "bin"
        bin_.mkdir()
        self.answer(private)
        (bin_ / "gh").write_text(
            '#!/bin/sh\necho "$@" >> %s\n[ "$1" = api ] || exit 1\ncat %s\n[ -s %s ]\n'
            % (tmp_path / "gh.log", tmp_path / "answer", tmp_path / "answer")
        )
        (bin_ / "gh").chmod(0o755)
        config = tmp_path / "gitconfig"
        config.write_text(
            '[url "file://%s/hub/"]\n\tinsteadOf = https://github.com/\n' % tmp_path
            + "[user]\n\tname = t\n\temail = t@example.org\n"
        )
        self.env = dict(
            os.environ,
            PATH="%s%s%s" % (bin_, os.pathsep, os.environ["PATH"]),
            GIT_CONFIG_GLOBAL=str(config),
            GIT_CONFIG_NOSYSTEM="1",
            HTTPS_PROXY="http://127.0.0.1:9",  # no answer from anywhere else
            https_proxy="http://127.0.0.1:9",
        )
        self.env.pop("GH_TOKEN", None)

    def answer(self, private):
        body = '{"private": %s, "permissions": {"push": true}}' % private if private else ""
        (self.root / "answer").write_text(body)

    def git(self, *args, cwd=None):
        env = getattr(self, "env", None)
        return subprocess.run(
            ["git", *args], cwd=str(cwd or self.bare), env=env, check=True, capture_output=True
        ).stdout.decode()

    def push(self, files, name="seed"):
        """Another session's commit."""
        clone = self.root / name
        self.git("clone", "-q", "https://github.com/" + REPO, str(clone), cwd=self.root)
        for rel, text in files.items():
            (clone / rel).parent.mkdir(parents=True, exist_ok=True)
            (clone / rel).write_text(text)
        self.git("add", "-A", cwd=clone)
        self.git("commit", "-q", "-m", name, cwd=clone)
        self.git("push", "-q", "origin", "HEAD:main", cwd=clone)
        shutil.rmtree(str(clone))

    def show(self, rel):
        done = subprocess.run(
            ["git", "show", "main:" + rel], cwd=str(self.bare), env=self.env, capture_output=True
        )
        return done.stdout.decode() if done.returncode == 0 else None

    def rows(self, rel):
        return [json.loads(x) for x in (self.show(rel) or "").splitlines()]

    def commits(self):
        return int(self.git("rev-list", "--count", "main")) if self.git("branch") else 0

    def sh(self, line):
        done = subprocess.run(["sh", "-c", line], env=self.env, capture_output=True, text=True)
        return done.returncode, [json.loads(x) for x in done.stdout.splitlines()], done.stderr

    def script(self, verb, work):
        done = subprocess.run(
            [sys.executable, SCRIPT, verb, "--repo", REPO, "--work", str(work)],
            env=self.env,
            capture_output=True,
            text=True,
        )
        assert "Traceback" not in done.stderr, done.stderr
        return done.returncode, json.loads(done.stdout)


@pytest.fixture
def hub(tmp_path):
    return GitHub(tmp_path)


def on_github(w, hub, day=DAY):
    """The setting as a learner's session makes it: asked of GitHub first."""
    assert "ask first" in settings(w, REPO, ok=False, day=day)["error"]
    code, out = hub.script("check", w.path)
    assert code == 0 and out == {"repo": REPO, "private": True, "writable": True, "ok": True}
    return settings(w, REPO, day=day)


def wid(cid, **fields):
    """A claim as the bank holds it."""
    return author_claim(cid, **dict({"standing": "checked", "checked": "2026-10-01"}, **fields))


def bank_text(*claims):
    return "".join(json.dumps(c) + "\n" for c in claims)


@pytest.mark.parametrize("private, word", [("false", "public"), (None, "did not say")])
def test_a_repository_that_is_not_said_to_be_private_is_no_bank(tmp_path, hub, private, word):
    w = learner(tmp_path)
    hub.answer(private)
    code, out = hub.script("check", w.path)
    assert code == 1 and out["ok"] is False and word in out["error"]
    assert "ask first" in settings(w, REPO, ok=False)["error"]


def test_a_round_is_given_the_claims_of_the_learners_repository(tmp_path, hub):
    w = learner(tmp_path)
    sids = [s for s in plan_subtopics(w)[0] if s]
    mine = [claim("c%d" % n, sid, "checked") for n, sid in enumerate(dict.fromkeys(sids))]
    hub.push({cme.bank_path(c["point"]): bank_text(c) for c in mine})
    on_github(w, hub)
    out = json.loads(w.run("claims", "--work", w.path).stdout)
    assert out["read"] == [] and "fetch --repo " + REPO in out["run"]
    for sid in sids:
        assert sid not in json.dumps(out)  # the next round's topics stay out of the conversation
    code, said, _ = hub.sh(out["run"])
    assert code == 0 and said == [{"ok": True, "state": "ok", "files": len(mine)}]
    got = json.loads(w.run("claims", "--work", w.path, "--fetched").stdout)
    assert got["bank"] == "ok" and got["claims"] >= len(mine)
    assert got["reread"]["due"] + got["reread"]["drawn"] > 0  # several are read again, as before
    assert w.read_json("next", "claims_plan.json")["bank"] == REPO


@pytest.mark.parametrize("case", ["empty", "unreachable", "public"])
def test_a_bank_that_gives_nothing_does_not_stop_a_preparation_and_is_said_once(
    tmp_path, hub, case
):
    w = learner(tmp_path)
    on_github(w, hub)
    w.publish()
    w.forget_job()
    if case == "unreachable":
        shutil.rmtree(str(hub.bare))
        hub.answer(None)
    if case == "public":
        hub.push({"claims/CARD/CARD-01.jsonl": bank_text(claim("c1", "CARD-01", "checked"))})
        hub.answer("false")
    asked = turn(w, "--store", w.store())["next"]
    assert asked["then"] == "turn --prepare" and REPO in asked["fix"][0]
    code, said, _ = hub.sh(asked["fetch"]["run"])
    assert code == 0 and said[-1]["state"] == case and said[-1]["files"] == 0
    nxt = turn(w)["next"]
    assert nxt["helpers"][0]["role"] == "author"  # the round is written all the same
    assert nxt["result"]["bank_claims"]["bank"] == case
    assert cme.BANK_SAY[case].count(".") == 1  # one line


# ---------------------------------------------------------------- a round played, and what it adds


def store_ledger(nxt):
    return nxt.read_json("store", "data", "state.json")


def played(tmp_path, tag="ALPHA", hub=None, config=None):
    """A round prepared with `tag`'s claims, played and saved; what the save printed."""
    (tmp_path / "w").mkdir()
    nxt = Next(tmp_path / "w").setup(config=dict({"claims_first": True}, **(config or {})))
    if hub:
        on_github(nxt, hub)
    write_round(nxt, tag)
    _, out = nxt.finish()
    assert out["stashed"] is True
    new_session(nxt)
    return nxt, save(nxt)[1]


def of(tag, rows):
    return [r for r in rows if tag in r.get("statement", "")]


POINT_FILE = cme.bank_path(wid("x")["point"])
READ_FILE = cme.bank_readings_path(wid("x")["point"])


def bank_with_the_rounds_claims(standing="checked"):
    """The bank claims that write_round's round has read again."""
    return bank_text(*(wid("lib-1-%016x" % n, standing=standing) for n in (1, 2, 3)))


def test_what_a_round_adds_reaches_the_repository_after_the_save_and_only_once(tmp_path, hub):
    hub.push({POINT_FILE: bank_with_the_rounds_claims()})
    nxt, out = played(tmp_path, hub=hub)
    assert hub.commits() == 1  # nothing was written while the round was sealed, or by the save
    assert "submit" not in out and "inbox" not in json.dumps(out)
    assert "ALPHA" not in json.dumps(out)  # paths and counts only
    nxt.publish()
    code, said, _ = hub.sh(out["bank"]["run"])
    assert code == 0
    assert said == [
        dict(
            {"ok": True, "state": "ok", "merged": 1, "left": 0, "claims": 3, "readings": 3},
            **{"findings": 0, "disputed": 0, "passed_over": 0, "refused": 0},
        )
    ]
    rows = {c["id"]: c for c in hub.rows(POINT_FILE)}
    assert len(rows) == 6 and len(of("ALPHA", rows.values())) == 3
    standings = [rows["lib-1-%016x" % n]["standing"] for n in (1, 2, 3)]
    assert standings == ["corroborated", "contested", "corroborated"]
    assert len(hub.rows(READ_FILE)) == 3 and hub.commits() == 2
    assert "ALPHA" not in hub.git("log", "main", "--format=%B")
    # run again, and again from a folder that knows nothing of it: nothing is added twice
    assert hub.sh(out["bank"]["run"])[1][0]["merged"] == 0
    os.remove(nxt.p("claims_bank", "sent.json"))
    again = hub.sh(out["bank"]["run"])[1][0]
    assert again["ok"] is True and again["passed_over"] == 6 and hub.commits() == 2


def test_a_save_run_again_with_more_is_sent_again(tmp_path, hub):
    """Its document has the same id: what is in the bank is told by its checksum too."""
    nxt, out = played(tmp_path, hub=hub)
    nxt.publish()
    first = nxt.read_json("publish", "data", "state.json")["claims_out"][0]
    # the round is saved without its case first, then whole
    out = save(nxt, parts=("questions",))[1]
    short = nxt.read_json("publish", "data", "state.json")["claims_out"][0]
    assert short["id"] == first["id"] and short["sum"] != first["sum"]
    assert hub.sh(out["bank"]["run"])[1][0]["claims"] == 2
    out = save(nxt)[1]
    assert hub.sh(out["bank"]["run"])[1][0]["claims"] == 1
    assert len(of("ALPHA", hub.rows(POINT_FILE))) == 3
    assert "--hostname github.com" in (tmp_path / "gh.log").read_text()


def test_the_close_takes_the_merged_off_the_list_and_adds_the_live_findings(tmp_path, hub):
    nxt, out = played(tmp_path, hub=hub)
    assert [x["id"] for x in nxt.read_json("publish", "data", "state.json")["claims_out"]]
    nxt.publish()
    assert hub.sh(out["bank"]["run"])[0] == 0  # the repository was empty: its first commit
    closed = close(nxt, [finding(1)])[0]
    listed = nxt.read_json("publish", "data", "state.json")["claims_out"]
    assert len(listed) == 1  # the close's own; the save's is in the bank
    assert closed["for_bank"]["findings"] == 1
    nxt.publish()
    assert hub.sh(closed["bank"]["run"])[1][0]["findings"] == 1
    assert len(hub.rows("candidates/findings.jsonl")) == 1


def test_a_write_that_failed_is_made_again_at_the_next_session(tmp_path, hub):
    nxt, out = played(tmp_path, hub=hub)
    nxt.publish()
    hub.answer(None)  # GitHub gives no answer: that is not a yes
    code, said, _ = hub.sh(out["bank"]["run"])
    assert code == 1 and said[0]["left"] == 1 and said[0]["state"] == "unreachable"
    assert hub.commits() == 0
    nxt.publish()
    nxt.forget_job()
    os.remove(nxt.p("store", "data", "prepared.json"))
    hub.answer("true")
    asked = turn(nxt, "--store", nxt.store(), today="2026-11-04")["next"]
    code, said, _ = hub.sh(asked["fetch"]["run"])
    assert [s.get("merged") for s in said] == [1, None] and said[1]["state"] == "ok"
    assert len(of("ALPHA", hub.rows(POINT_FILE))) == 3
    # the ledger is written with the round prepared: the list is empty then
    assert len(store_ledger(nxt)["claims_out"]) == 1


def test_nothing_is_sent_to_a_repository_that_has_become_public(tmp_path, hub):
    nxt, out = played(tmp_path, hub=hub)
    nxt.publish()
    hub.answer("false")
    code, said, _ = hub.sh(out["bank"]["run"])
    assert code == 1 and said[0]["state"] == "public" and hub.commits() == 0


def test_two_sessions_that_write_at_once_lose_nothing(tmp_path, hub):
    """Another session pushes between this one's fetch and its push: a hook of the made-up GitHub
    lets the other's commit in just before the first push is looked at."""
    hub.push({POINT_FILE: bank_text(wid("first"))})
    nxt, out = played(tmp_path, hub=hub)
    nxt.publish()
    other = tmp_path / "other"
    hub.git("clone", "-q", "https://github.com/" + REPO, str(other), cwd=tmp_path)
    with open(str(other / POINT_FILE), "a") as fh:
        fh.write(bank_text(wid("second", statement="BRAVO widgets are blue.")))
    hub.git("commit", "-aqm", "other", cwd=other)
    real = shutil.which("git")
    lines = [
        "#!/bin/sh",
        f'case " $* " in *" push "*) if [ ! -e {tmp_path}/once ]; then touch {tmp_path}/once',
        f"{real} -C {tmp_path}/other push -q origin HEAD:main; fi;; esac",
        f'exec {real} "$@"',
    ]
    (tmp_path / "bin" / "git").write_text("\n".join(lines) + "\n")
    (tmp_path / "bin" / "git").chmod(0o755)
    code, said, err = hub.sh(out["bank"]["run"])
    assert code == 0 and said[0]["claims"] == 3, err
    ids = [c["id"] for c in hub.rows(POINT_FILE)]
    assert ids[:2] == ["first", "second"] and len(ids) == 5 and (tmp_path / "once").exists()


def test_a_damaged_bank_file_is_never_written_over(tmp_path, hub):
    text = bank_text(wid("first")) + '{"id": "half a li\n'
    hub.push({POINT_FILE: text})
    nxt, out = played(tmp_path, hub=hub)
    nxt.publish()
    code, said, _ = hub.sh(out["bank"]["run"])
    assert code == 1 and said[0]["left"] == 1
    # the learner is told of it once, at the third preparation that finds it so
    info, st, days = {}, nxt.read_json("publish", "data", "state.json"), cme.dt.date(2026, 11, 4)
    lines = []
    for _ in range(4):
        cme.bank_publish(nxt.path, info, st, days)
        lines.append(info.pop(cme.BANK_STUCK, None))
    assert lines == [None, None, 1, None]
    assert "damaged, or newer" in cme.bank_stuck_say({cme.BANK_STUCK: 1})
    assert hub.show(POINT_FILE) == text and hub.commits() == 1


def test_a_claim_the_owner_set_aside_does_not_come_back(tmp_path, hub):
    nxt, out = played(tmp_path, hub=hub)
    doc = nxt.read_json(cme.CLAIMS_SUBMISSION_FILE)
    gone = doc["claims"][0]["id"]
    aside = {"quarantine/claims/CARD/x.jsonl": bank_text({"id": gone})}
    hub.push(dict(aside, **{POINT_FILE: bank_with_the_rounds_claims()}))
    nxt.publish()
    code, said, _ = hub.sh(out["bank"]["run"])
    assert code == 0 and said[0]["refused"] == 1 and said[0]["claims"] == 2
    assert gone not in [c["id"] for c in hub.rows(POINT_FILE)]


# ---------------------------------------------------------------- the learner's page


class Page:
    """An artifact page that holds a store: read by path into local files, and written by a publish
    that is refused when the version it is pinned to is no longer the last."""

    def __init__(self, tmp_path, nxt):
        self.folder, self.version, self.nxt = tmp_path / "page", 1, nxt
        shutil.copytree(nxt.store(), str(self.folder))

    def read(self, path, save):
        assert (self.folder / path).is_file(), "the page lacks " + path  # a tool's error
        shutil.copyfile(str(self.folder / path), save)

    def open(self, *more, day=DAY):
        """A new session on the page: only what every job reads."""
        self.nxt.forget_job()
        shutil.rmtree(self.nxt.store())
        os.makedirs(self.nxt.store("data"))
        for name in ("state.json", "page.json", "prepared.json"):
            if (self.folder / "data" / name).is_file():
                self.read("data/" + name, self.nxt.store("data", name))
        return self.nxt.run_json(
            *("--today", day, *(more or ("open",)), "--work", self.nxt.path),
            *("--store", self.nxt.store(), "--version", str(self.version)),
        )

    def publish(self):
        doc = self.nxt.read_json("publish.json")
        assert doc["version"] == str(self.version), "refused: another device saved first"
        for f in doc["files"]:
            to = self.folder / f["as"]
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f["path"], str(to))
        self.version += 1
        info = self.nxt.read_json("work.json")
        self.nxt.write("work.json", dict(info, version=str(self.version)))

    def json(self, rel):
        return json.loads((self.folder / rel).read_text())

    def bank(self):
        """{path in the bank: rows} of every part the page holds."""
        out = {}
        for part in sorted((self.folder / "data" / "bank").glob("[0-9a-f][0-9a-f].json")):
            for rel, text in json.loads(part.read_text())["files"].items():
                assert part.stem == cme.bank_part(rel.rsplit("/", 1)[-1][: -len(".jsonl")])
                out[rel] = [json.loads(x) for x in text.splitlines()]
        return out


def bring(page, asked):
    for f in asked:
        if (page.folder / f["path"]).is_file():  # one the store lacks: the read without it
            page.read(f["path"], f["save"])
        elif "if_none" in f:  # and the page said that it has no such file
            subprocess.run(["sh", "-c", f["if_none"]], check=True)


def prepare_next(page, day, tag, n):
    """In the open job: the next round planned, the bank brought in, the round written, stashed."""
    nxt = page.nxt
    nxt.run("--today", day, "prepare", "--work", nxt.path, "--allow-unreflected")
    asked = nxt.run_json("claims", "--work", nxt.path)
    bring(page, asked["read"])
    got = nxt.run_json("claims", "--work", nxt.path, "--fetched")
    import examples

    current = nxt.pub("data", "state.json")
    st = nxt.read_json(current) if os.path.isfile(current) else nxt.read_ledger()
    for name, text in examples.sealed_files(st, nxt.read_json("next", "plan.json")).items():
        nxt.write(os.path.join("next", name), text)
    write_round(nxt, tag, n)
    info = nxt.read_json("work.json")
    info.pop("engine_files", None)  # write_round has written a plan's claims of its own
    nxt.write("work.json", info)
    _, out = nxt.finish()
    assert out["stashed"] is True
    return asked, got


def test_a_bank_on_the_page_grows_with_each_round(tmp_path):
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    page.open()
    asked, got = prepare_next(page, DAY, "ALPHA", 0)
    assert [f["path"] for f in asked["read"]] == ["data/bank/bank.json"]  # none yet
    assert got["bank"] == "empty" and got["claims"] == 0
    page.publish()
    assert page.bank() == {}  # never before the round is played
    page.open("start", day=PLAYED_DAY)
    out = save(nxt)[1]
    assert "bank" not in out and "submit" not in out  # nothing more for the session to do
    page.publish()
    listed = page.json("data/state.json")["claims_out"]
    assert len(listed) == 1 and page.json("data/claims/%s.out.json" % listed[0]["id"])["claims"]
    # the next session merges it, in the publish of the round it prepares
    page.open(day="2026-11-04")
    asked, got = prepare_next(page, "2026-11-04", "BRAVO", 1)
    assert [f["path"] for f in asked["read"]] == ["data/claims/%s.out.json" % listed[0]["id"]]
    assert got["bank"] == "ok"
    page.publish()
    st = page.json("data/state.json")
    assert st["claims_out"] == [] and len(page.bank()[POINT_FILE]) == 3
    assert sum(p["claims"] for p in st["claims_page"]["parts"].values()) == 3
    assert page.json("data/bank/bank.json")["parts"] == st["claims_page"]["parts"]
    assert page.json("data/claims/%s.out.json" % listed[0]["id"])["kind"] == "claims_filed"
    # its files' names, which a read shows, say nothing of a sub-topic
    for name in os.listdir(str(page.folder / "data" / "bank")):
        assert len(name.split(".")[0]) in (2, 4)


def test_turn_hands_over_the_pages_files_by_names_that_say_nothing(tmp_path):
    w = learner(tmp_path, claims_bank="page")
    page = Page(tmp_path, w)
    sids = [s for s in plan_subtopics(w)[0] if s]
    parts = {}
    for sid in dict.fromkeys(sids):
        files = {cme.bank_path(sid): bank_text(claim("c-" + sid, sid, "checked"))}
        parts.setdefault(cme.bank_part(sid), {}).update(files)
    (page.folder / "data" / "bank").mkdir()
    for part, files in parts.items():
        doc = json.dumps(cme.bank_part_doc(part, files))
        (page.folder / "data" / "bank" / (part + ".json")).write_text(doc)
    st = page.json("data/state.json")
    st["claims_page"] = {"parts": {p: cme.bank_part_size(f) for p, f in parts.items()}}
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.open()
    asked = turn(w)["next"]
    assert asked["then"] == "turn --prepare" and "run" not in asked["fetch"]
    assert asked["fetch"]["read"] and "data/bank/bank.json" not in json.dumps(asked)
    for sid in sids:
        assert sid not in json.dumps(asked)
    bring(page, asked["fetch"]["read"])
    got = turn(w)["next"]["result"]["bank_claims"]
    assert got["offered"] > 0 and "bank" not in got


def another_device(page, *claims):
    """Another device's publish: the part of POINT_FILE as it makes it."""
    part = cme.bank_part(cme.claim_subtopic(wid("x")["point"]))
    doc = cme.bank_part_doc(part, {POINT_FILE: bank_text(*claims)})
    (page.folder / "data" / "bank").mkdir(exist_ok=True)
    (page.folder / "data" / "bank" / (part + ".json")).write_text(json.dumps(doc))
    st = page.json("data/state.json")
    st["claims_page"] = {"parts": {part: {"claims": len(claims), "bytes": 9}}}
    st["gen"], st["content_gen"] = st["gen"] + 1, cme.content_gen(st)
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.version += 1


def a_round_waits(tmp_path):
    """A learner's page with a round played on it whose document is still to be merged."""
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    page.open()
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(nxt)
    page.publish()
    return page, nxt


def test_parts_brought_before_the_store_was_read_again_are_never_used(tmp_path):
    page, nxt = a_round_waits(tmp_path)
    another_device(page, wid("old"))
    page.open(day="2026-11-04")
    nxt.run("--today", "2026-11-04", "prepare", "--work", nxt.path, "--allow-unreflected")
    bring(page, nxt.run_json("claims", "--work", nxt.path)["read"])
    another_device(page, wid("old"), wid("theirs"))
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    for name in ("state.json", "page.json", "prepared.json"):
        page.read("data/" + name, str(fresh / name))
    nxt.run_json(
        *("open", "--work", nxt.path, "--store", str(fresh)),
        *("--version", str(page.version), "--reread"),
    )
    assert cme.BANK_ASKED not in nxt.read_json("work.json")  # turn asks for the parts again
    got = nxt.run_json("claims", "--work", nxt.path, "--fetched")
    assert got["bank"] == "unreachable"
    assert cme.BANK_JOB not in nxt.read_json("work.json")
    bring(page, nxt.run_json("claims", "--work", nxt.path)["read"])
    nxt.run_json("claims", "--work", nxt.path, "--fetched")
    merged = Path(cme.bank_folder(nxt.path, cme.BANK_MERGED_DIR))
    text = "".join(p.read_text() for p in merged.iterdir())
    assert "old" in text and "theirs" in text and "ALPHA" in text


def test_an_index_that_did_not_come_is_not_taken_for_a_new_bank(tmp_path):
    """The ledger was made again and does not say what the page holds; the read of the index fails."""
    page, nxt = a_round_waits(tmp_path)
    another_device(page, wid("old"))
    st = page.json("data/state.json")
    index = dict({"kind": cme.BANK_INDEX_KIND, "v": 1}, **st.pop("claims_page"))
    (page.folder / "data" / "bank" / "bank.json").write_text(json.dumps(index))
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    for day, comes in (("2026-11-04", False), ("2026-11-05", True), ("2026-11-06", True)):
        page.open(day=day)
        nxt.run("--today", day, "prepare", "--work", nxt.path, "--allow-unreflected")
        asked = nxt.run_json("claims", "--work", nxt.path)["read"]
        bring(page, [f for f in asked if comes or "if_none" not in f])
        got = nxt.run_json("claims", "--work", nxt.path, "--fetched")
        info, st = nxt.read_json("work.json"), nxt.read_ledger()
        done = cme.bank_publish(nxt.path, info, st, cme.dt.date(2026, 11, 4))
        assert done is comes, day
        if not comes:
            assert got["bank"] == "unreachable" and "claims_page" not in st
            assert not os.path.exists(nxt.pub("data", "bank"))
            continue
        assert st["claims_page"]["parts"], day
        cme.save_json(st, nxt.pub("data", "state.json"))
        cme.publish_set(nxt.path, info)
        page.publish()
    assert len(page.bank()[POINT_FILE]) == 4 and page.json("data/state.json")["claims_out"] == []


def test_a_field_this_plugin_does_not_know_is_read_past_and_never_written_away(tmp_path):
    """A bank written by a newer plugin: the round is offered the claim, and nothing is merged into
    a file whose field would be lost."""
    w = learner(tmp_path, claims_bank="page")
    sid = next(s for s in plan_subtopics(w)[0] if s)
    row = dict(claim("c1", sid, "checked"), colour="blue")
    files, part = {cme.bank_path(sid): bank_text(row)}, cme.bank_part(sid)
    os.makedirs(w.store("data", "bank"))
    cme.save_json(cme.bank_part_doc(part, files), w.store("data", "bank", part + ".json"))
    index = {"kind": cme.BANK_INDEX_KIND, "v": 1, "parts": {part: cme.bank_part_size(files)}}
    cme.save_json(index, w.store("data", "bank", "bank.json"))
    w.run("claims", "--work", w.path)
    got = json.loads(w.run("claims", "--work", w.path, "--fetched").stdout)
    assert got["claims"] >= 1 and "bank_refused" not in got
    new = wid("new", point=sid, round="0123456789abcdef")
    with pytest.raises(cme.BankFileRefused):
        cme.bank_merge(files, out_doc(claims=[new]))


def test_the_store_refused_by_another_device_loses_neither_ones_claims(tmp_path):
    """The publish of a preparation that merged a round is refused: the parts merged on the old
    page are dropped, the round's document stays listed, and the next preparation merges it."""
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    page.open()
    prepare_next(page, DAY, "ALPHA", 0)
    page.publish()
    page.open("start", day=PLAYED_DAY)
    save(nxt)
    page.publish()
    page.open(day="2026-11-04")
    prepare_next(page, "2026-11-04", "BRAVO", 1)
    # another device saves first: it put a claim into the same part
    part = cme.bank_part(cme.claim_subtopic(wid("x")["point"]))
    (page.folder / "data" / "bank").mkdir(exist_ok=True)
    doc = cme.bank_part_doc(part, {POINT_FILE: bank_text(wid("other"))})
    (page.folder / "data" / "bank" / (part + ".json")).write_text(json.dumps(doc))
    st = page.json("data/state.json")
    st["claims_page"] = {"parts": {part: {"claims": 1, "bytes": 9}}}
    st["gen"] += 1
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.version += 1
    with pytest.raises(AssertionError, match="refused"):
        page.publish()
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    for name in ("state.json", "page.json", "prepared.json"):
        page.read("data/" + name, str(fresh / name))
    nxt.run_json(
        *("open", "--work", nxt.path, "--store", str(fresh)),
        *("--version", str(page.version), "--reread"),
    )
    page.publish()
    assert [c["id"] for c in page.bank()[POINT_FILE]] == ["other"]  # not overwritten
    assert len(page.json("data/state.json")["claims_out"]) == 1  # and not forgotten
    page.open(day="2026-11-05")
    prepare_next(page, "2026-11-05", "ZULU", 2)
    page.publish()
    assert len(page.bank()[POINT_FILE]) == 4 and page.json("data/state.json")["claims_out"] == []


# ---------------------------------------------------------------- a round from before


def test_a_round_prepared_for_the_inbox_is_played_and_saved_to_the_learners_own_bank(tmp_path):
    """The owner's switch: the round was prepared with the shared bank and the inbox set; then the
    one setting changes. The prepared round stands, and what it adds goes to the new place alone."""
    nxt = Next(tmp_path).setup(config={"claims_first": True})
    write_round(nxt, "ALPHA")
    nxt.finish()
    nxt.publish()
    nxt.forget_job()
    st = store_ledger(nxt)
    st["config"].update(claims_inbox="bd302120-ead9-426f-a613-81c1eed0bf7d", claims_bank=None)
    nxt.write_ledger(st)  # as the engine before this one left it
    nxt.open(today=DAY)
    assert settings(nxt, "page")["prepared"]["kept"] is True
    nxt.publish()
    nxt.forget_job()
    assert nxt.start(PLAYED_DAY)["prepared"]["used"] is True
    out = save(nxt)[1]
    assert "submit" not in out
    st = nxt.read_json("publish", "data", "state.json")
    assert len(st["claims_out"]) == 1 and "claims_inbox" not in st["config"]


def test_a_save_run_again_lists_its_document_once(tmp_path):
    nxt, _ = played(tmp_path, config={"claims_bank": "page"})
    first = nxt.read_json("publish", "data", "state.json")["claims_out"]
    save(nxt)
    assert nxt.read_json("publish", "data", "state.json")["claims_out"] == first


def test_a_document_that_cannot_be_written_is_not_listed_and_the_round_is_saved(tmp_path):
    nxt = Next(tmp_path).setup(config={"claims_first": True, "claims_bank": "page"})
    write_round(nxt, "ALPHA")
    nxt.finish()
    new_session(nxt)
    os.mkdir(nxt.p(cme.CLAIMS_SUBMISSION_FILE))
    out = save(nxt)[1]
    assert any("claims bank" in w for w in out["warnings"])
    assert not nxt.read_json("publish", "data", "state.json").get("claims_out")


# ---------------------------------------------------------------- the merge


def out_doc(**lists):
    doc = {"id": "0123456789abcdef-20261103T081500Z", "created": "2026-11-03T08:15:00Z"}
    doc.update(round="0123456789abcdef", engine=cme.SKILL_VERSION)
    return cme.bank_leave({}, dict(doc, **lists))[1]


def test_a_line_that_did_not_change_keeps_its_bytes():
    old = json.dumps(wid("old"), sort_keys=True, indent=None) + "\n"  # not as claim_line writes it
    new = wid("new", round="0123456789abcdef")
    texts, counts = cme.bank_merge({POINT_FILE: old}, out_doc(claims=[new]))
    assert texts[POINT_FILE].startswith(old) and counts["claims"] == 1
    assert cme.bank_merge(texts, out_doc(claims=[new]))[0] == {}


def test_a_claim_a_dispute_put_in_doubt_is_contested_once_and_a_later_signature_settles_it():
    text = bank_text(wid("a"), wid("b", standing="signed", signed="2026-10-02"), wid("c"))
    entry = {"point": wid("x")["point"], "round": "0123456789abcdef", "date": "2026-11-03"}
    entry["outcome"] = "learner_right"
    doc = out_doc(disputed=[dict(entry, claim=x) for x in ("a", "b")])
    texts, counts = cme.bank_merge({POINT_FILE: text}, doc)
    rows = [json.loads(x) for x in texts[POINT_FILE].splitlines()]
    assert [r["standing"] for r in rows] == ["contested", "contested", "checked"]
    assert "signed" not in rows[1]  # the word given before the dispute goes with it
    assert counts["disputed"] == 2
    # signed again before the round's document came: that is the later word
    later = bank_text(wid("a"), wid("b", standing="signed", signed="2026-11-04"))
    rows = cme.bank_merge({POINT_FILE: later}, doc)[0][POINT_FILE].splitlines()
    assert [json.loads(r)["standing"] for r in rows] == ["contested", "signed"]
    # settled by the user since: merging the same document again does not undo it
    texts[POINT_FILE] = bank_text(wid("a", standing="signed", signed="2026-11-05"))
    assert cme.bank_merge(texts, doc)[0] == {}
    texts[POINT_FILE] = bank_text(wid("a", standing="corroborated"))
    assert cme.bank_merge(texts, doc)[0] == {}


@pytest.mark.parametrize("standing", ["signed", "corroborated", "checked"])
def test_a_dose_the_user_showed_to_be_wrong_is_not_keyed_carded_or_taught(standing):
    more = {"signed": "2026-11-03"} if standing == "signed" else {}  # the very day: not later
    dose = wid("a", standing=standing, kind="dose", statement="Widgets take 5 mg of oil.", **more)
    entry = {"claim": "a", "point": dose["point"], "round": "0123456789abcdef"}
    entry.update(date="2026-11-03", outcome="learner_right")
    text = cme.bank_merge({POINT_FILE: bank_text(dose)}, out_doc(disputed=[entry]))[0][POINT_FILE]
    rows, problems = cme.read_bank_file(text, point=cme.claim_subtopic(dose["point"]))
    uses = cme.claim_uses(cme.bank_from_files(rows, []), "a")
    assert problems == [] and not (uses["key"] or uses["card"] or uses["teach"])
    assert "dispute" in uses["why"][0]
    # a round that reads it again and agrees may teach it; the key and the card wait for a signature
    read = {"claim": "a", "point": dose["point"], "round": "f" * 16, "date": "2026-11-05"}
    bank = cme.bank_from_files(rows, [dict(read, verdict="agree")])
    uses = cme.claim_uses(bank, "a", "f" * 16)
    assert uses["teach"] and not (uses["key"] or uses["card"])


@pytest.mark.parametrize("kind", ["dose", "recommendation", "mechanism"])
def test_a_claim_demoted_from_signed_loses_its_signature_to_a_dispute_too(kind):
    claim = wid("a", standing="contested", signed="2026-10-02", kind=kind)
    entry = {"claim": "a", "point": claim["point"], "round": "0123456789abcdef"}
    entry.update(date="2026-11-03", outcome="learner_right")
    text = cme.bank_merge({POINT_FILE: bank_text(claim)}, out_doc(disputed=[entry]))[0][POINT_FILE]
    rows = [json.loads(x) for x in text.splitlines()]
    assert rows[0]["standing"] == "contested" and "signed" not in rows[0]
    uses = cme.claim_uses(cme.bank_from_files(rows, []), "a")
    assert not (uses["key"] or uses["card"] or uses["teach"])


def test_a_dispute_merged_before_the_claim_it_is_on_still_counts():
    entry = {"claim": "a", "point": wid("a")["point"], "round": "0123456789abcdef"}
    entry.update(date="2026-11-03", outcome="learner_right")
    files, _ = cme.bank_merge({}, out_doc(disputed=[entry]))
    files[cme.BANK_DISPUTED] = "{broken\n" + files[cme.BANK_DISPUTED]  # another line is damaged
    doc = out_doc(claims=[wid("a"), wid("b")])
    assert cme.BANK_DISPUTED in cme.bank_rels(doc)
    texts, counts = cme.bank_merge(files, doc)
    rows = [json.loads(x) for x in texts[POINT_FILE].splitlines()]
    assert [r["standing"] for r in rows] == ["contested", "checked"] and counts["claims"] == 2
    assert cme.bank_merge(dict(files, **texts), doc)[0] == {}
    # read again and settled since: the claim is held, so the old dispute is not looked up
    texts[POINT_FILE] = bank_text(wid("a", standing="corroborated"), wid("b"))
    assert cme.bank_merge(dict(files, **texts), doc)[0] == {}


def test_a_damaged_list_of_disputes_holds_up_only_a_document_with_disputes():
    files = {cme.BANK_DISPUTED: "{broken\n"}
    texts, counts = cme.bank_merge(files, out_doc(claims=[wid("x")]))
    assert counts["claims"] == 1 and POINT_FILE in texts
    entry = {"claim": "x", "point": wid("x")["point"], "round": "0123456789abcdef"}
    entry.update(date="2026-11-03", outcome="learner_right")
    with pytest.raises(cme.BankFileRefused):
        cme.bank_merge(files, out_doc(disputed=[entry]))


def test_a_point_that_is_no_point_never_becomes_a_path():
    doc = out_doc(claims=[wid("x", point="../../etc-1")], disputed=[{"point": "../x-1"}])
    assert cme.bank_rels(doc) == [cme.BANK_DISPUTED]
    texts, counts = cme.bank_merge({}, doc)
    assert texts == {} and counts["refused"] == 2


def test_a_document_changed_on_the_way_or_of_a_newer_engine_waits():
    doc = out_doc(claims=[wid("x")])
    for bad in (dict(doc, claims=[]), dict(doc, notes=[]), dict(doc, claims=None), [], None):
        with pytest.raises(cme.BankFileRefused):
            cme.bank_merge({}, bad)


def test_a_document_without_findings_is_merged_beside_a_candidates_part_nobody_asked_for(tmp_path):
    """Once a bank holds findings, a round without any must not wait for their file."""
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    (page.folder / "data" / "bank").mkdir()
    (page.folder / "data" / "claims").mkdir()
    part, files = cme.bank_part(cme.BANK_CANDIDATES), {cme.BANK_FINDINGS: ""}
    text = json.dumps(cme.bank_part_doc(part, files))
    (page.folder / "data" / "bank" / (part + ".json")).write_text(text)
    st = page.json("data/state.json")
    st["claims_page"] = {"parts": {part: cme.bank_part_size(files)}}
    rel, doc = cme.bank_leave(st, out_doc(claims=[wid("x")]))
    (page.folder / rel).write_text(json.dumps(doc))
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.open()
    info, ledger, sids = nxt.read_json("work.json"), nxt.read_ledger(), ["CARD-01"]
    assert part not in [cme.bank_part(s) for s in sids]
    asked = cme.bank_fetch(nxt.path, info, ledger, sids)["read"]
    assert [f["path"] for f in asked] == [rel]
    bring(page, asked)
    assert cme.bank_read(nxt.path, info, ledger, sids)["state"] == "ok"
    assert info["bank_merged"]["ids"] == [doc["id"]]


def test_a_page_brings_the_disputes_that_came_before_a_new_claim(tmp_path):
    """The row of a document with claims alone does not name the candidates; they are asked for."""
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    (page.folder / "data" / "bank").mkdir()
    (page.folder / "data" / "claims").mkdir()
    entry = {"claim": "x", "point": wid("x")["point"], "round": "0123456789abcdef"}
    entry.update(date="2026-11-03", outcome="learner_right")
    files, _ = cme.bank_merge({}, out_doc(disputed=[entry]))
    part = cme.bank_part(cme.BANK_CANDIDATES)
    text = json.dumps(cme.bank_part_doc(part, files))
    (page.folder / "data" / "bank" / (part + ".json")).write_text(text)
    st = page.json("data/state.json")
    size = cme.bank_part_size(files)
    assert size["disputed"] == 1
    st["claims_page"] = {"parts": {part: size}}
    rel, doc = cme.bank_leave(st, out_doc(claims=[wid("x")]))
    assert part not in st["claims_out"][0]["parts"]
    (page.folder / rel).write_text(json.dumps(doc))
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.open()
    info, ledger, sids = nxt.read_json("work.json"), nxt.read_ledger(), ["CARD-01"]
    asked = cme.bank_fetch(nxt.path, info, ledger, sids)["read"]
    assert sorted(f["path"] for f in asked) == sorted([rel, cme.bank_part_path(part)])
    # the disputes did not come: the document waits
    bring(page, [f for f in asked if f["path"] == rel])
    cme.bank_read(nxt.path, info, ledger, sids)
    assert not (info.get("bank_merged") or {}).get("ids")
    bring(page, asked)
    assert cme.bank_read(nxt.path, info, ledger, sids)["state"] == "ok"
    assert info["bank_merged"]["ids"] == [doc["id"]]
    merged = cme.bank_part(cme.claim_subtopic(entry["point"]))
    with open(os.path.join(nxt.path, "claims_bank", "merged", merged + ".json")) as fh:
        held = json.load(fh)["files"][cme.bank_path(cme.claim_subtopic(entry["point"]))]
    assert json.loads(held)["standing"] == "contested"


# ---------------------------------------------------------------- the whole bank: size, export, move (#838)


def full_page(tmp_path, n=3, **over):
    """A learner whose bank of `n` claims, one a sub-topic, lies on the page; the job is open."""
    nxt = Next(tmp_path / "w")
    os.makedirs(nxt.path)
    nxt.init(today=DAY, config=OWN)
    page = Page(tmp_path, nxt)
    (page.folder / "data" / "bank").mkdir()
    index = {}
    sids = ["CARD-01", "GI-02", "ENDO-03", "RENAL-04"][:n]
    for sid in sids:
        row = claim("c-" + sid, sid, "checked", statement="Widgets of %s are oiled." % sid)
        files, part = {cme.bank_path(sid): bank_text(row)}, cme.bank_part(sid)
        doc = json.dumps(cme.bank_part_doc(part, files))
        (page.folder / "data" / "bank" / (part + ".json")).write_text(doc)
        index[part] = dict(cme.bank_part_size(files), **over)
    st = page.json("data/state.json")
    st["claims_page"] = {"parts": index}
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.open()
    return page, nxt, sids


def bank(nxt, *args, ok=True):
    r = nxt.run("--today", DAY, "bank", "--work", nxt.path, *args, ok=ok)
    return json.loads(r.stdout)


def test_the_bank_is_exported_to_a_file(tmp_path):
    page, nxt, sids = full_page(tmp_path)
    out = str(tmp_path / "bank.zip")
    assert "--bring" in bank(nxt, "--export", out, ok=False)["error"]  # nothing half
    bring(page, bank(nxt, "--bring")["read"])
    said = bank(nxt, "--export", out)
    assert said["claims"] == 3 and said["readings"] == 0
    import zipfile

    with zipfile.ZipFile(out) as pack:
        assert sorted(pack.namelist()) == sorted(cme.bank_path(s) for s in sids)
        assert "Widgets of GI-02" in pack.read(cme.bank_path("GI-02")).decode()


def test_a_part_that_did_not_come_stops_an_export(tmp_path):
    page, nxt, _ = full_page(tmp_path)
    bring(page, bank(nxt, "--bring")["read"][1:])
    out = bank(nxt, "--export", str(tmp_path / "bank.zip"), ok=False)
    assert "1 of the bank's 3 files" in out["error"] and not (tmp_path / "bank.zip").exists()


def test_the_bank_moves_to_a_repository_only_once_the_two_are_the_same(tmp_path, hub):
    page, nxt, sids = full_page(tmp_path)
    bring(page, bank(nxt, "--bring")["read"])
    assert "ask first" in bank(nxt, "--copy-to", REPO, ok=False)["error"]
    hub.script("check", nxt.path)
    said = bank(nxt, "--copy-to", REPO)
    assert said["claims"] == 3 and hub.commits() == 0
    assert "Nothing was changed" in bank(nxt, "--switch", REPO, ok=False)["error"]
    code, out, _ = hub.sh(said["run"])
    assert code == 0 and out[0]["same"] is True and out[0]["page"] == out[0]["repository"]
    assert len(hub.rows(cme.bank_path("GI-02"))) == 1
    assert (
        hub.sh(said["run"])[1][0]["same"] is True and hub.commits() == 1
    )  # run again: nothing new
    done = bank(nxt, "--switch", REPO)
    assert done["claims_bank"]["place"] == REPO
    page.publish()
    st = page.json("data/state.json")
    assert st["config"]["claims_bank"] == REPO and st["claims_page"]["moved"]["to"] == REPO
    assert len(page.bank()) == 3  # the copy stays until the learner says it may go
    page.open()
    drop(nxt, hub)
    assert bank(nxt, "--drop-page")["emptied"] == 3
    page.publish()
    assert page.bank() == {} and page.json("data/state.json")["claims_page"] == {"parts": {}}
    assert len(hub.rows(cme.bank_path("GI-02"))) == 1


def drop(nxt, hub):
    """The first step of `--drop-page`: nothing emptied, and the repository brought again."""
    asked = bank(nxt, "--drop-page")
    assert asked["emptied"] == 0 and "whole" in asked["run"]
    return hub.sh(asked["run"])


def moved(tmp_path, hub):
    """A page bank of three claims, copied and switched to the repository; the next job is open."""
    page, nxt, sids = full_page(tmp_path)
    bring(page, bank(nxt, "--bring")["read"])
    hub.script("check", nxt.path)
    assert hub.sh(bank(nxt, "--copy-to", REPO)["run"])[0] == 0
    bank(nxt, "--switch", REPO)
    page.publish()
    page.open()
    return page, nxt, sids


def test_the_copy_on_the_page_goes_only_while_the_repository_holds_its_claims(tmp_path, hub):
    page, nxt, sids = moved(tmp_path, hub)
    away = hub.bare.rename(hub.bare.with_name("away"))
    assert drop(nxt, hub)[0] == 1  # no answer
    assert "--bring" in bank(nxt, "--drop-page", ok=False)["error"]
    away.rename(hub.bare)
    lost = hub.show(cme.bank_path(sids[0]))
    hub.push({cme.bank_path(sids[0]): ""})
    assert drop(nxt, hub)[0] == 0
    said = bank(nxt, "--drop-page", ok=False)["error"]
    assert "lacks 1 claim(s)" in said and nxt.read_ledger()["claims_page"]["parts"]
    hub.push({"quarantine/claims/x.jsonl": lost}, name="aside")  # set aside there: not lost
    assert drop(nxt, hub)[0] == 0
    assert bank(nxt, "--drop-page")["emptied"] == 3
    page.publish()
    assert page.bank() == {}


def test_a_copy_never_takes_away_claims_that_only_the_repository_holds(tmp_path, hub):
    """Moved, dropped from the page, then a new page bank copied to the same repository."""
    page, nxt, _ = moved(tmp_path, hub)
    drop(nxt, hub)
    bank(nxt, "--drop-page")
    page.publish()
    shutil.rmtree(str(tmp_path / "w"))
    (tmp_path / "again").mkdir()
    page, nxt, _ = full_page(tmp_path / "again", n=1)
    bring(page, bank(nxt, "--bring")["read"])
    hub.script("check", nxt.path)
    code, out, _ = hub.sh(bank(nxt, "--copy-to", REPO)["run"])
    assert code == 1 and "holds claims already" in out[0]["error"]
    assert hub.commits() == 1 and len(hub.rows(cme.bank_path("GI-02"))) == 1


def test_a_bank_that_grew_since_the_copy_is_copied_again(tmp_path, hub):
    page, nxt, _ = full_page(tmp_path, n=2)
    bring(page, bank(nxt, "--bring")["read"])
    hub.script("check", nxt.path)
    line = bank(nxt, "--copy-to", REPO)["run"]
    assert hub.sh(line)[0] == 0
    more = os.path.join(nxt.path, "claims_bank", "whole", *cme.bank_path("RENAL-04").split("/"))
    os.makedirs(os.path.dirname(more))
    with open(more, "w") as fh:
        fh.write(bank_text(wid("more", point="RENAL-04")))
    code, out, _ = hub.sh(line)
    assert code == 0 and out[0]["same"] is True and out[0]["repository"]["claims"] == 3


@pytest.mark.parametrize(
    "rel",
    [
        *("../../../ESC", "/etc/x", "claims/CARD/../../x.jsonl", "claims/GI/CARD-01.jsonl"),
        *("notes.txt", "claims/CARD/CARD-01#2.jsonl", "candidates/../x.jsonl", ""),
    ],
)
def test_a_name_that_is_no_bank_files_never_becomes_a_path(tmp_path, rel):
    page, nxt, sids = full_page(tmp_path)
    assert not cme.bank_rel_known(rel) and cme.bank_rel_known(cme.bank_path("CARD-01b"))
    at = page.folder / "data" / "bank" / (cme.bank_part(sids[0]) + ".json")
    doc = json.loads(at.read_text())
    doc["files"][rel] = "made up"
    at.write_text(json.dumps(doc))
    page.open()
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    bring(page, bank(nxt, "--bring")["read"])
    for argv in (["--export", str(tmp_path / "b.zip")], ["--copy-to", REPO]):
        nxt.write("claims_bank/place.json", {"repo": REPO, "private": True})
        assert "names that a bank's files do not have" in bank(nxt, *argv, ok=False)["error"]
    new = {str(p) for p in tmp_path.rglob("*")} - set(before)
    assert not [p for p in new if not p.startswith(str(nxt.path))]


def test_a_repository_file_that_is_not_text_is_named(tmp_path, hub):
    page, nxt, _ = moved(tmp_path, hub)
    clone = tmp_path / "seed"
    hub.git("clone", "-q", "https://github.com/" + REPO, str(clone), cwd=tmp_path)
    (clone / POINT_FILE).parent.mkdir(parents=True, exist_ok=True)
    (clone / POINT_FILE).write_bytes(b"\xff\xfe")
    hub.git("add", "-A", cwd=clone)
    hub.git("commit", "-q", "-m", "x", cwd=clone)
    hub.git("push", "-q", "origin", "HEAD:main", cwd=clone)
    code, out, _ = hub.sh(bank(nxt, "--bring")["run"])
    assert code == 1 and out[0]["state"] == "refused" and "not UTF-8" in out[0]["error"]
    assert "not UTF-8" in bank(nxt, "--export", str(tmp_path / "b.zip"), ok=False)["error"]


def test_a_repository_that_holds_other_claims_is_not_copied_over(tmp_path, hub):
    hub.push({POINT_FILE: bank_text(wid("first"))})
    page, nxt, _ = full_page(tmp_path)
    bring(page, bank(nxt, "--bring")["read"])
    hub.script("check", nxt.path)
    code, out, _ = hub.sh(bank(nxt, "--copy-to", REPO)["run"])
    assert code == 1 and out[0]["same"] is False and "holds claims already" in out[0]["error"]
    assert hub.commits() == 1 and len(hub.rows(POINT_FILE)) == 1
    assert bank(nxt, "--switch", REPO, ok=False)["ok"] is False


def test_the_switch_is_refused_when_another_device_added_to_the_page_since(tmp_path, hub):
    page, nxt, _ = full_page(tmp_path)
    bring(page, bank(nxt, "--bring")["read"])
    hub.script("check", nxt.path)
    assert hub.sh(bank(nxt, "--copy-to", REPO)["run"])[0] == 0
    st = nxt.read_ledger()
    part = sorted(st["claims_page"]["parts"])[0]
    st["claims_page"]["parts"][part]["bytes"] += 700
    nxt.write_ledger(st)
    assert "Nothing was changed" in bank(nxt, "--switch", REPO, ok=False)["error"]


def test_the_copy_on_the_page_is_not_dropped_before_a_move(tmp_path):
    _, nxt, _ = full_page(tmp_path)
    assert "no copy to drop" in bank(nxt, "--drop-page", ok=False)["error"]


def test_a_repository_bank_is_exported_too(tmp_path, hub):
    hub.push({POINT_FILE: bank_text(wid("first")), "README.md": "no part of the bank"})
    w = learner(tmp_path)
    on_github(w, hub)
    hub.sh(bank(w, "--bring")["run"])
    assert bank(w, "--export", str(tmp_path / "b.zip"))["claims"] == 1


def test_a_read_too_large_for_one_call_is_told_apart(tmp_path):
    _, nxt, _ = full_page(tmp_path, n=4, bytes=1500000)
    assert [f["call"] for f in bank(nxt, "--bring")["read"]] == [1, 1, 2, 2]


def test_a_large_page_bank_is_said_once(tmp_path):
    """The preparation that finds it says so; the next one does not."""
    page, nxt, _ = full_page(tmp_path, bytes=9000000)
    st = page.json("data/state.json")
    rel, doc = cme.bank_leave(st, dict(out_doc(claims=[wid("x")]), kind=None))
    (page.folder / "data" / "claims").mkdir()
    (page.folder / rel).write_text(json.dumps(doc))
    (page.folder / "data" / "state.json").write_text(json.dumps(st))
    page.open()
    nxt.run("--today", DAY, "prepare", "--work", nxt.path)
    bring(page, nxt.run_json("claims", "--work", nxt.path)["read"])
    nxt.run_json("claims", "--work", nxt.path, "--fetched")
    info = nxt.read_json("work.json")
    ledger = nxt.read_ledger()
    import datetime as dt

    today = dt.date(2026, 11, 2)
    assert cme.bank_publish(nxt.path, info, ledger, today) is True
    line = cme.bank_large_say(info, ledger)
    assert "about 4 claims" in line and "GitHub" in line
    assert ledger["claims_page"]["told"] == "2026-11-02"
    info.pop(cme.BANK_LARGE)
    cme.bank_publish(nxt.path, info, ledger, today)
    assert cme.bank_large_say(info, ledger) is None


# ---------------------------------------------------------------- the search over a bank of one's own (#844)


def find(w, words, *more):
    return json.loads(w.run("claims-search", "--work", w.path, "--find", words, *more).stdout)


def found(out):
    return [c["id"] for s in out.get("searches") or [] for c in s["claims"]]


def oiled(cid, sub, **fields):
    return claim(cid, sub, "checked", statement="Replace the potassium of widgets first.", **fields)


def test_a_repository_is_searched_whole_from_any_branch_and_named_by_nothing_said(tmp_path, hub):
    w = learner(tmp_path)
    note = [{"at": "2026-12-01", "note": "The owner's own words."}]
    files = {cme.bank_path(s): bank_text(oiled(c, s)) for c, s in (("k1", "GI-01a"),)}
    far = bank_text(oiled("k2", "RHEUM-01b", comments=note, subjects=["potassium"], colour="red"))
    files[cme.bank_path("RHEUM-01b")] = far + "not a claim\n" + bank_text(oiled("k1", "RHEUM-01b"))
    hub.push(dict(files, **{"claims/README.md": "words", "tools/x.jsonl": bank_text(wid("t1"))}))
    on_github(w, hub)
    out = json.loads(w.run("claims", "--work", w.path).stdout)
    code, said, _ = hub.sh(out["run"])
    assert code == 0 and [s["state"] for s in said] == ["ok"]
    out = find(w, "potassium repletion")
    assert sorted(found(out)) == ["k1", "k2"] and out["bank"]["claims"] == 2
    assert out["bank"]["version"].startswith(hub.git("rev-parse", "main")[:12])
    assert "note" not in out["bank"] and "own words" not in json.dumps(out)
    # a session that has not brought it, such as the one that grades, is given the line that does
    shutil.rmtree(w.p("claims_bank"))
    out = find(w, "potassium")
    assert out["bank"] is None and "clinical-cme-claims" not in json.dumps(out)
    assert not [s for s in ("GI-01", "RHEUM") if s in json.dumps(out)]
    code, said, _ = hub.sh(out["run"])
    assert (code, said) == (0, [])
    assert sorted(found(find(w, "potassium"))) == ["k1", "k2"]


def fetched_with_a_waiting_card(tmp_path, hub, files, between=None):
    """What a preparation says of a card that waits for claim `lib-9` of GI-01a, with `files` in the
    repository; `between`: what is done to the work folder once they have come."""
    w = learner(tmp_path)
    st = w.read_ledger()
    st["cards_waiting"] = [waiting("widgetol/clearance", card={}, claims=["lib-9@GI-01a"])]
    w.write_ledger(st)
    w.forget_job()
    w.open(today=DAY)
    w.run("--today", DAY, "prepare", "--work", w.path, "--allow-unreflected")
    hub.push(files)
    on_github(w, hub)
    asked = json.loads(w.run("claims", "--work", w.path).stdout)
    assert hub.sh(asked["run"])[0] == 0
    if between:
        between(w)
    r = w.run("claims", "--work", w.path, "--fetched", ok=False)
    if r.returncode:  # as `turn` does: the file refused goes, and the round goes on without it
        assert "refused" in r.stdout + r.stderr
        os.remove(cme.claims_bank_file(w.path, "GI-01a"))
        w.run("claims", "--work", w.path, "--fetched")
    return w.read_json("next", cme.CARDS_SIGNED_FILE).get("not_held")


def waiting(fact, card, claims):
    from test_cards_waiting import entry

    return dict(entry(fact, **card), claims=claims, all=claims)


NEAR, AWAY = cme.bank_path("GI-01a"), cme.bank_path("RHEUM-01b")


@pytest.mark.parametrize(
    "files, found",
    [
        ({NEAR: bank_text(claim("k1", "GI-01a", "checked"))}, True),
        ({AWAY: bank_text(claim("k1", "RHEUM-01b", "checked"))}, True),  # no file at all
        ({NEAR: bank_text(claim("lib-9", "GI-01a", "checked"))}, False),
        ({AWAY: bank_text(claim("lib-9", "RHEUM-01b", "checked"))}, False),  # filed anew elsewhere
    ],
)
def test_a_card_is_in_vain_only_when_the_whole_repository_lacks_its_claim(
    tmp_path, hub, files, found
):
    want = {"widgetol/clearance": "S0000"} if found else {}
    assert fetched_with_a_waiting_card(tmp_path, hub, files) == want


@pytest.mark.parametrize("how", ["one bad line", "removed", "no bundle", "an older script"])
def test_a_repository_not_read_whole_marks_no_card(tmp_path, hub, how):
    text = bank_text(claim("k1", "GI-01a", "checked"))
    if how == "one bad line":
        text += '{"id": "lib-9", "point": "GI-01a"}\n'

    def between(w):
        if how == "removed":
            os.remove(cme.claims_bank_file(w.path, "GI-01a"))
        elif how == "no bundle":
            os.remove(cme.claims_bundle_path(w.path))
        elif how == "an older script":
            reach = w.read_json("claims_bank", "reach.json")
            reach.pop("files", None)
            w.write(os.path.join("claims_bank", "reach.json"), reach)

    assert fetched_with_a_waiting_card(tmp_path, hub, {NEAR: text}, between) is None


def test_a_page_bank_with_a_damaged_file_marks_no_card(tmp_path):
    w = learner(tmp_path)
    st = w.read_ledger()
    st["cards_waiting"] = [waiting("widgetol/clearance", card={}, claims=["lib-9@GI-01a"])]
    w.write_ledger(st)
    w.forget_job()
    w.open(today=DAY)
    w.run("--today", DAY, "prepare", "--work", w.path, "--allow-unreflected")
    for rows, want in (
        ([claim("k1", "GI-01a", "checked"), '{"id": "lib-9"}'], None),
        ([claim("k1", "GI-01a", "checked")], {"widgetol/clearance": "S0000"}),
    ):
        bank_file(w, "GI-01a", rows)
        for _ in range(2):  # a second run finds the same damage
            w.run("claims", "--work", w.path)
            w.run("claims", "--work", w.path, "--fetched")
            w.run("claims", "--work", w.path, "--fetched")
            assert w.read_json("next", cme.CARDS_SIGNED_FILE).get("not_held") == want


@pytest.mark.parametrize("private", ["false", None])
def test_a_repository_made_public_or_out_of_reach_gives_no_search_and_stops_nothing(
    tmp_path, hub, private
):
    w = learner(tmp_path)
    hub.push({cme.bank_path("GI-01a"): bank_text(oiled("k1", "GI-01a"))})
    on_github(w, hub)
    hub.answer(private)
    if private is None:
        shutil.rmtree(str(hub.bare))
    out = json.loads(w.run("claims", "--work", w.path).stdout)
    assert hub.sh(out["run"])[0] == 0
    out = find(w, "potassium")
    assert out["bank"] is None and "go on without" in out["say"]


def test_a_bundle_of_another_bank_is_never_searched(tmp_path, hub):
    w = learner(tmp_path)
    hub.push({cme.bank_path("GI-01a"): bank_text(oiled("k1", "GI-01a"))})
    on_github(w, hub)
    path = cme.claims_bundle_path(w.path)
    text = {cme.bank_path("GI-01a"): bank_text(oiled("zz9", "GI-01a"))}
    for place in (None, "ann/an-older-bank", "page"):  # None: the public bank's
        cme.write_claims_bundle(path, text, place)
        out = find(w, "potassium")
        assert out["bank"] is None and "zz9" not in json.dumps(out), place
    cme.write_claims_bundle(path, text, REPO)
    assert found(find(w, "potassium")) == ["zz9"]
    settings(w, None)  # back to the page: the repository's claims stay out of it
    out = find(w, "potassium")
    assert out["bank"] is None and "run" not in out


def test_a_page_bank_is_searched_in_the_parts_that_are_here_and_says_so(tmp_path):
    w = learner(tmp_path, claims_bank="page")
    out = find(w, "potassium")
    assert out["bank"] is None and "run" not in out  # an empty bank
    store = Path(w.store("data", "bank"))
    store.mkdir(parents=True)
    index = {}
    for cid, sub in (("k1", "GI-01a"), ("k2", "RHEUM-01b")):
        part, files = cme.bank_part(sub), {cme.bank_path(sub): bank_text(oiled(cid, sub))}
        index[part] = {"claims": 1, "bytes": 9}
        (store / (part + ".json")).write_text(json.dumps(cme.bank_part_doc(part, files)))
    assert len(index) == 2
    doc = {"kind": "claims_bank_index", "v": 1, "parts": index}
    (store / "bank.json").write_text(json.dumps(doc))
    out = find(w, "potassium")
    assert sorted(found(out)) == ["k1", "k2"] and "note" not in out["bank"]
    os.remove(str(store / (cme.bank_part("RHEUM-01b") + ".json")))  # the page did not send it
    out = find(w, "potassium")
    assert found(out) == ["k1"] and "1 of 2" in out["bank"]["note"]
