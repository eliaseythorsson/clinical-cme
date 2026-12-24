# SPDX-License-Identifier: MIT
"""Issue #596: `scripts/check_sites.py` names every website of the list that this account's
shell may not reach. No test touches the network: the answers are made up (an `asker` of the
tests' own), and the real request (`ask`) is made only of servers on this machine.

`tests/fetch_gate_inversions.py` inverts each condition of the check; these tests are what
must then fail."""

import http.server
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(HERE, "..", "plugins", "clinical-cme")
SCRIPTS = os.path.join(PLUGIN, "skills", "clinical-cme", "scripts")
PROXY = {"https": "http://127.0.0.1:9"}


def load(path):
    """The check at `path`, compiled in memory: nothing is written beside it."""
    module = types.ModuleType("check_sites")
    module.__file__ = path
    with open(path, encoding="utf-8") as fh:
        exec(compile(fh.read(), path, "exec"), module.__dict__)  # noqa: S102 - the repo's own file
    return module


cs = load(os.path.join(SCRIPTS, "check_sites.py"))


def plugin_copy(tmp_path, websites=None):
    """A copy of the plugin's gate, list, reader and check; `websites` as the learner's list."""
    hooks = tmp_path / "plugin" / "hooks"
    scripts = tmp_path / "plugin" / "skills" / "clinical-cme" / "scripts"
    hooks.mkdir(parents=True)
    scripts.mkdir(parents=True)
    for name in ("fetch_gate.py", "fetch_hosts.txt"):
        shutil.copy(os.path.join(PLUGIN, "hooks", name), str(hooks / name))
    for name in ("fetch_source.py", "check_sites.py"):
        shutil.copy(os.path.join(SCRIPTS, name), str(scripts / name))
    if websites is not None:
        (hooks / "allowed_websites.txt").write_text(websites, encoding="utf-8")
    return load(str(scripts / "check_sites.py")), scripts


class Answers:
    """Made-up answers by host; every host asked is kept, in order."""

    def __init__(self, by_host=None, default=cs.ALLOWED):
        self.by_host, self.default, self.asked = by_host or {}, default, []
        self.lock = threading.Lock()

    def __call__(self, url, timeout):
        assert url.startswith("https://") and url.endswith("/")
        host = url[8:-1]
        with self.lock:
            self.asked.append(host)
        answer = self.by_host.get(host, self.default)
        if isinstance(answer, Exception):
            raise answer
        return answer


LIST = """# made-up comment
www.nice.org.uk
kdigo.org        # a society
www.who.int
*.biomedcentral.com   # check: bmcmedicine.biomedcentral.com
"""


def run(module, answers, env=PROXY, argv=()):
    out = io.StringIO()
    code = module.main(list(argv), out, env, answers)  # env: the proxies urllib would use
    return code, out.getvalue()


def test_all_allowed_is_one_summary_line_and_exit_0(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    answers = Answers()
    code, out = run(module, answers)
    assert (code, out) == (0, "websites: 4 of 4 allowed\n")
    assert sorted(answers.asked) == sorted(
        ["www.nice.org.uk", "kdigo.org", "www.who.int", "bmcmedicine.biomedcentral.com"]
    )


def test_each_missing_host_is_named_once_on_its_line_and_in_the_summary(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    answers = Answers({"www.who.int": cs.MISSING, "kdigo.org": cs.MISSING})
    code, out = run(module, answers)
    assert code == cs.EXIT_MISSING == 4
    assert out.splitlines() == [
        "missing: kdigo.org",
        "missing: www.who.int",
        "websites: 2 of 4 allowed; missing: kdigo.org, www.who.int",
    ]


def test_a_host_with_no_answer_is_reported_apart_and_is_not_missing(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    code, out = run(module, Answers({"kdigo.org": cs.NO_ANSWER}))
    assert code == 0
    assert out.splitlines() == [
        "no answer: kdigo.org",
        "websites: 3 of 4 allowed; no answer: kdigo.org",
    ]


def test_a_fault_in_the_asking_is_no_answer_never_a_traceback(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    code, out = run(module, Answers({"kdigo.org": RuntimeError("x")}))
    assert code == 0 and "no answer: kdigo.org" in out and "RuntimeError" not in out


def test_a_tree_is_checked_through_the_host_beside_it_and_named_as_entered(tmp_path):
    websites = "*.biomedcentral.com # check: bmcmedicine.biomedcentral.com\n"
    module, _ = plugin_copy(tmp_path, websites)
    answers = Answers({"bmcmedicine.biomedcentral.com": cs.MISSING})
    code, out = run(module, answers)
    assert answers.asked == ["bmcmedicine.biomedcentral.com"]
    assert code == 4 and out.splitlines()[0] == "missing: *.biomedcentral.com"


@pytest.mark.parametrize(
    "line",
    [
        "*.biomedcentral.com\n",  # no host to check
        "*.biomedcentral.com # check: evil-biomedcentral.com\n",  # outside the tree
        "*.biomedcentral.com # check: biomedcentral.com\n",  # the bare name: not under a `*.`
        "*.biomedcentral.com # check: bmc.example.org\n",
    ],
)
def test_a_tree_without_a_host_under_it_is_not_checked_and_nothing_is_asked(tmp_path, line):
    module, _ = plugin_copy(tmp_path, line)
    answers = Answers()
    code, out = run(module, answers)
    assert answers.asked == [] and code == 0
    assert out.splitlines() == [
        "not checked: *.biomedcentral.com",
        "websites: 0 of 1 allowed; not checked: *.biomedcentral.com",
    ]


def test_only_a_word_check_names_the_host_of_a_tree():
    gate = cs.load_reader().load_gate()
    for comment in ("nocheck: a.biomedcentral.com", "pre-check: a.biomedcentral.com"):
        assert cs.entries_of(["*.biomedcentral.com # " + comment], gate) == [
            ("*.biomedcentral.com", None)
        ]
    for comment in ("check: a.biomedcentral.com", "tree; check: a.biomedcentral.com"):
        assert cs.entries_of(["*.biomedcentral.com # " + comment], gate) == [
            ("*.biomedcentral.com", "a.biomedcentral.com")
        ]


def test_the_gates_dot_form_of_a_tree_is_read_as_a_tree():
    module = cs
    gate = cs.load_reader().load_gate()
    got = module.entries_of([".onlinelibrary.wiley.com # check: x.onlinelibrary.wiley.com"], gate)
    assert got == [("*.onlinelibrary.wiley.com", "x.onlinelibrary.wiley.com")]


def test_a_host_the_gate_does_not_read_is_never_asked(tmp_path):
    websites = "en.wikipedia.org\nwww.nice.org.uk\nnot a host\nnice.org.uk.\n"
    module, _ = plugin_copy(tmp_path, websites)
    answers = Answers()
    code, out = run(module, answers)
    assert answers.asked == ["www.nice.org.uk"] and code == 0
    assert out.splitlines() == [
        "not checked: en.wikipedia.org",
        "not checked: an entry that is no host name",
        "not checked: an entry that is no host name",
        "websites: 1 of 4 allowed; not checked: en.wikipedia.org, an entry that is no host name, "
        "an entry that is no host name",
    ]


def test_without_a_proxy_the_summary_says_no_restriction_was_found_not_that_all_is_set(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    code, out = run(module, Answers(), env={})
    assert code == 0
    assert out == (
        "websites: 4 of 4 allowed (no proxy in this shell: the check found no restriction, "
        "which does not show that the setup is done)\n"
    )
    code, out = run(module, Answers({"kdigo.org": cs.MISSING}), env={})
    assert code == 4 and out.splitlines()[-1] == "websites: 3 of 4 allowed; missing: kdigo.org"
    plain = run(module, Answers(), env={"http": "http://127.0.0.1:9"})[1]
    assert plain.startswith("websites: 4 of 4 allowed (no proxy in this shell")


@pytest.mark.parametrize(
    "variables, proxy",
    [
        ({"HTTPS_PROXY": "http://127.0.0.1:9"}, True),
        ({"https_proxy": "http://127.0.0.1:9"}, True),
        ({"ALL_PROXY": "http://127.0.0.1:9"}, False),  # urllib does not use it for https
        ({"all_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}, False),
        ({}, False),
    ],
)
def test_a_proxy_counts_only_where_urllib_sends_https_through_it(monkeypatch, variables, proxy):
    for name in list(os.environ):
        if name.lower().endswith("_proxy"):
            monkeypatch.delenv(name)
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    assert cs.has_proxy() is proxy


def test_json_is_one_record_for_the_engine(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    answers = Answers({"kdigo.org": cs.MISSING, "www.who.int": cs.NO_ANSWER})
    code, out = run(module, answers, argv=["--json"])
    record = json.loads(out)
    assert code == 4 and out.count("\n") == 1
    assert record == {
        "listed": 4,
        "allowed": 2,
        "missing": ["kdigo.org"],
        "no_answer": ["www.who.int"],
        "not_checked": [],
        "proxy": True,
        "list": record["list"],
    }
    assert record["list"].startswith("sha256:") and len(record["list"]) == 7 + 16


def test_the_lists_hash_follows_its_entries_and_not_its_comments(tmp_path):
    def digest(text):
        module, _ = plugin_copy(tmp_path / str(abs(hash(text))), text)
        return json.loads(run(module, Answers(), argv=["--json"])[1])["list"]

    first = digest(LIST)
    assert digest(LIST.replace("# a society", "# another comment")) == first
    assert digest("# a new line of comment\n\n" + LIST) == first
    assert digest(LIST.replace("kdigo.org", "kdigo.org.uk")) != first
    assert digest(LIST.replace("www.who.int\n", "")) != first
    assert digest(LIST.replace("check: bmcmedicine", "check: bmj")) != first


def test_the_learners_list_comes_first_and_the_gates_list_otherwise(tmp_path):
    module, _ = plugin_copy(tmp_path / "a", "www.nice.org.uk\n")
    answers = Answers()
    assert run(module, answers)[1] == "websites: 1 of 1 allowed\n"
    module, _ = plugin_copy(tmp_path / "b")
    answers = Answers()
    code, out = run(module, answers)
    gate = cs.load_reader().load_gate()
    shipped = os.path.join(PLUGIN, "hooks", "fetch_hosts.txt")
    entries = cs.entries_of(cs.read_list(shipped, gate.MAX_LIST), gate)
    assert out == "websites: %d of %d allowed\n" % (len(entries), len(entries))
    assert len(answers.asked) == len(entries) > 60


def test_every_entry_of_the_shipped_list_has_a_host_to_check():
    gate = cs.load_reader().load_gate()
    shipped = os.path.join(PLUGIN, "hooks", "fetch_hosts.txt")
    entries = cs.entries_of(cs.read_list(shipped, gate.MAX_LIST), gate)
    assert all(entry and host for entry, host in entries)
    trees = [(entry, host) for entry, host in entries if entry.startswith("*.")]
    assert [entry for entry, _host in trees] == ["*.biomedcentral.com", "*.onlinelibrary.wiley.com"]
    hosts = cs.load_reader().load_hosts(gate)
    assert all(gate.judge("https://%s/" % host, hosts)[0] for _entry, host in entries)


def test_a_list_that_is_no_plain_file_or_too_large_is_no_list(tmp_path):
    big = tmp_path / "big.txt"
    big.write_bytes(b"a.org\n" * 10)
    with pytest.raises(ValueError):
        cs.read_list(str(big), 20)
    assert cs.read_list(str(big), 60) == ["a.org"] * 10
    with pytest.raises(ValueError):
        cs.read_list(str(tmp_path), 60)
    with pytest.raises(FileNotFoundError):
        cs.list_path(str(tmp_path))


@pytest.mark.parametrize("broken", ["gate", "list", "websites"])
def test_without_the_gate_or_a_readable_list_nothing_is_asked(tmp_path, broken):
    module, scripts = plugin_copy(tmp_path, LIST)
    hooks = scripts.parent.parent.parent / "hooks"
    if broken == "gate":
        os.remove(str(hooks / "fetch_gate.py"))
    elif broken == "list":
        os.remove(str(hooks / "fetch_hosts.txt"))
    else:
        (hooks / "allowed_websites.txt").write_bytes(b"\xff\xfe bad\n")
    answers = Answers()
    code, out = run(module, answers)
    assert (code, out) == (6, "no gate: the check works only inside the clinical-cme plugin\n")
    assert answers.asked == []


def test_a_learners_list_that_is_a_dangling_link_is_no_list_not_the_gates(tmp_path):
    module, scripts = plugin_copy(tmp_path)
    hooks = scripts.parent.parent.parent / "hooks"
    os.symlink(str(tmp_path / "gone.txt"), str(hooks / "allowed_websites.txt"))
    answers = Answers()
    assert run(module, answers)[0] == 6 and answers.asked == []


def test_a_bad_argument_is_exit_2_and_asks_nothing(tmp_path):
    module, _ = plugin_copy(tmp_path, LIST)
    answers = Answers()
    assert module.main(["--nope"], io.StringIO(), PROXY, answers) == 2
    assert answers.asked == []


def test_hosts_are_asked_several_at_once_each_once(tmp_path):
    websites = "\n".join(
        ["www.nice.org.uk", "kdigo.org", "www.who.int", "uroweb.org", "gi.org", "esvs.org"]
    )
    module, _ = plugin_copy(tmp_path, websites)
    state = {"now": 0, "most": 0}
    lock = threading.Lock()
    asked = []

    def slow(url, timeout):
        with lock:
            state["now"] += 1
            state["most"] = max(state["most"], state["now"])
            asked.append(url)
        time.sleep(0.2)
        with lock:
            state["now"] -= 1
        return cs.ALLOWED

    started = time.monotonic()
    assert run(module, slow)[1] == "websites: 6 of 6 allowed\n"
    assert time.monotonic() - started < 1.0
    assert state["most"] > 1 and sorted(asked) == sorted(set(asked)) and len(asked) == 6


def test_the_whole_check_ends_at_its_deadline_and_the_rest_is_no_answer():
    gate = cs.load_reader().load_gate()
    hosts = cs.load_reader().load_hosts(gate)
    entries = [("www.nice.org.uk", "www.nice.org.uk"), ("kdigo.org", "kdigo.org")]
    waits = []

    def hang(url, timeout):
        waits.append(timeout)
        if "kdigo" in url:
            time.sleep(5)
        return cs.ALLOWED

    started = time.monotonic()
    got = cs.check(entries, gate, hosts, hang, deadline=0.5, wait=10)
    assert time.monotonic() - started < 1.5
    assert got == [("www.nice.org.uk", cs.ALLOWED), ("kdigo.org", cs.NO_ANSWER)]
    assert all(wait <= 1.0 for wait in waits)  # never longer than the check has left (1 s floor)


def test_no_host_is_asked_once_the_deadline_has_passed():
    gate = cs.load_reader().load_gate()
    hosts = cs.load_reader().load_hosts(gate)
    entries = [("h%d" % n, "www.nice.org.uk") for n in range(3 * cs.WORKERS)]
    asked = []

    def slow(url, timeout):
        asked.append(url)
        time.sleep(0.3)
        return cs.ALLOWED

    got = cs.check(entries, gate, hosts, slow, deadline=0.2, wait=10)
    time.sleep(0.5)  # a worker still running would by now have asked its next host
    assert len(asked) == cs.WORKERS  # one each, then the deadline: no next host is asked
    assert [outcome for _e, outcome in got] == [cs.NO_ANSWER] * 3 * cs.WORKERS


def test_a_stall_past_the_deadline_asks_no_further_host(monkeypatch):
    """A busy machine stops the check just after it read the clock: the hosts' answers and the
    deadline both come before it goes on. The clock is made up, so the stall comes each time."""
    module = load(os.path.join(SCRIPTS, "check_sites.py"))
    gate = module.load_reader().load_gate()
    hosts = module.load_reader().load_hosts(gate)
    entries = [("h%d" % n, "www.nice.org.uk") for n in range(3 * module.WORKERS)]
    asked, answer, before = [], threading.Event(), set(threading.enumerate())
    clock = {"now": 0.0}

    def held(url, timeout):
        asked.append(url)
        answer.wait(10)
        return module.ALLOWED

    def monotonic():
        read = clock["now"]
        if len(asked) == module.WORKERS and not answer.is_set():
            clock["now"] = 2.0
            answer.set()
            for worker in set(threading.enumerate()) - before:
                worker.join(10)
        return read

    monkeypatch.setattr(
        module, "time", types.SimpleNamespace(monotonic=monotonic, sleep=time.sleep)
    )
    got = module.check(entries, gate, hosts, held, deadline=1.0, wait=10)
    assert answer.is_set() and len(asked) == module.WORKERS
    assert len(got) == len(entries)


def test_the_defaults_are_bounded_as_the_issue_asks():
    assert cs.DEADLINE <= 30 and cs.WAIT <= cs.DEADLINE and 1 < cs.WORKERS <= 16


# ---- the real request, made only of servers on this machine


class Site(http.server.BaseHTTPRequestHandler):
    methods = []

    def do_HEAD(self):
        Site.methods.append(self.command)
        status = int(self.path.strip("/") or 200)
        self.send_response(status)
        if status in (301, 302):
            self.send_header("Location", "https://elsewhere.example/")
        self.end_headers()

    def do_GET(self):
        Site.methods.append(self.command)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"made-up page text")

    def log_message(self, *args):
        pass


class Proxy(http.server.BaseHTTPRequestHandler):
    """A proxy that refuses every tunnel, as the account's does for a host not allowed."""

    asked = []

    def do_CONNECT(self):
        Proxy.asked.append(self.path)
        self.send_response(403)
        self.end_headers()

    def log_message(self, *args):
        pass


def serve(handler):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ask(url, proxies=None):
    reader = cs.load_reader()
    return cs.ask(url, 5, reader.AGENT, reader._NoRedirect, proxies or {})


@pytest.mark.parametrize("status", [200, 204, 301, 302, 403, 404, 405, 500, 503])
def test_any_status_from_the_site_is_allowed_and_only_a_head_is_sent(status):
    server = serve(Site)
    Site.methods = []
    try:
        url = "http://127.0.0.1:%d/%d" % (server.server_port, status)
        assert ask(url) == cs.ALLOWED
        assert Site.methods == ["HEAD"]  # one request, no body, no redirect followed
    finally:
        server.shutdown()


def test_the_proxys_refusal_is_missing():
    proxy = serve(Proxy)
    Proxy.asked = []
    try:
        got = ask("https://www.nice.org.uk/", {"https": "http://127.0.0.1:%d" % proxy.server_port})
        assert got == cs.MISSING and Proxy.asked == ["www.nice.org.uk:443"]
    finally:
        proxy.shutdown()


def test_a_dead_line_is_no_answer_and_so_is_a_site_that_says_nothing():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    assert ask("http://127.0.0.1:%d/" % port) == cs.NO_ANSWER  # nobody listens there
    with socket.socket() as quiet:
        quiet.bind(("127.0.0.1", 0))
        quiet.listen(1)
        reader = cs.load_reader()
        got = cs.ask(
            "http://127.0.0.1:%d/" % quiet.getsockname()[1], 1, reader.AGENT, reader._NoRedirect, {}
        )
        assert got == cs.NO_ANSWER


@pytest.mark.parametrize(
    "message, refused",
    [
        ("Tunnel connection failed: 403 Forbidden", True),
        ("Tunnel connection failed: 407 Proxy Authentication Required", True),
        ("Tunnel connection failed: 502 Bad Gateway", False),
        ("403 Forbidden", False),
        ("[Errno 111] Connection refused", False),
    ],
)
def test_only_the_proxys_tunnel_refusal_counts_as_missing(message, refused):
    assert cs.proxy_refused(OSError(message)) is refused


def test_an_error_status_is_allowed_and_its_answer_is_closed(monkeypatch):
    closed = []

    class Body(io.BytesIO):
        def close(self):
            closed.append(True)
            super().close()

    kept = []  # held here, so that only the check's own close can close it

    class Opener:
        def open(self, request, timeout):
            kept.append(
                cs.urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, Body(b"x"))
            )
            raise kept[-1]

    monkeypatch.setattr(cs.urllib.request, "build_opener", lambda *handlers: Opener())
    reader = cs.load_reader()
    assert cs.ask("https://www.nice.org.uk/", 5, reader.AGENT, reader._NoRedirect) == cs.ALLOWED
    assert closed


class Drip:
    """A server on this machine that answers every connection one byte at a time, never
    whole, for `seconds`: each read on the line gets a byte well within its timeout."""

    def __init__(self, seconds=12.0, gap=0.1):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        self.port, self.seconds, self.gap, self.done = (
            self.sock.getsockname()[1],
            seconds,
            gap,
            False,
        )
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while not self.done:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.drip, args=(conn,), daemon=True).start()

    def drip(self, conn):
        end = time.monotonic() + self.seconds
        try:
            while time.monotonic() < end and not self.done:
                conn.sendall(b"H")
                time.sleep(self.gap)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.done = True
        self.sock.close()


def test_a_host_whose_answer_drips_is_given_its_wait_for_the_whole_request_not_for_each_read():
    gate = cs.load_reader().load_gate()
    hosts = cs.load_reader().load_hosts(gate)
    drip = Drip()
    reader = cs.load_reader()
    asked = []

    def dripping(url, timeout):
        asked.append(url)
        local = "http://127.0.0.1:%d/" % drip.port
        return cs.ask(local, timeout, reader.AGENT, reader._NoRedirect, {})

    entries = [("h%d" % n, "www.nice.org.uk") for n in range(2 * cs.WORKERS)]
    try:
        started = time.monotonic()
        got = cs.check(entries, gate, hosts, dripping, deadline=8, wait=1)
        took = time.monotonic() - started
    finally:
        drip.close()
    assert len(asked) == 2 * cs.WORKERS  # a dripping host does not hold its place past its wait
    assert [outcome for _e, outcome in got] == [cs.NO_ANSWER] * 2 * cs.WORKERS
    assert took < 4


def test_as_a_program_a_host_left_waiting_never_holds_the_exit(tmp_path):
    _module, scripts = plugin_copy(tmp_path, "www.nice.org.uk\nkdigo.org\n")
    path = scripts / "check_sites.py"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("DEADLINE = 30 ", "DEADLINE = 3 ").replace("WAIT = 10 ", "WAIT = 2 "),
        encoding="utf-8",
    )
    drip = Drip(seconds=20)
    try:
        address = "http://127.0.0.1:%d" % drip.port
        env = dict(os.environ, HTTPS_PROXY=address, https_proxy=address)
        env.pop("NO_PROXY", None)
        env.pop("no_proxy", None)
        started = time.monotonic()
        result = subprocess.run(
            [sys.executable, str(path)], capture_output=True, timeout=30, env=env
        )
        took = time.monotonic() - started
    finally:
        drip.close()
    assert result.returncode == 0 and result.stderr == b""
    assert result.stdout.decode().splitlines()[-1] == (
        "websites: 0 of 2 allowed; no answer: www.nice.org.uk, kdigo.org"
    )
    assert took < 5.5  # the program's own alarm would come at 6 seconds, without a line


def test_the_request_names_the_plugin_and_carries_nothing_else(monkeypatch):
    seen = []

    class Opener:
        def open(self, request, timeout):
            seen.append(request)
            raise OSError("x")

    monkeypatch.setattr(cs.urllib.request, "build_opener", lambda *handlers: Opener())
    reader = cs.load_reader()
    assert cs.ask("https://www.nice.org.uk/", 5, reader.AGENT, reader._NoRedirect) == cs.NO_ANSWER
    (request,) = seen
    assert request.get_method() == "HEAD" and request.data is None
    assert request.full_url == "https://www.nice.org.uk/"
    assert dict(request.header_items()) == {"User-agent": reader.AGENT}


def test_as_a_program_it_prints_hosts_and_outcomes_only_and_never_a_traceback(tmp_path):
    _module, scripts = plugin_copy(tmp_path, "www.nice.org.uk\n")
    proxy = serve(Proxy)
    try:
        address = "http://127.0.0.1:%d" % proxy.server_port
        env = dict(os.environ, HTTPS_PROXY=address, https_proxy=address)
        env.pop("NO_PROXY", None)
        env.pop("no_proxy", None)
        result = subprocess.run(
            [sys.executable, str(scripts / "check_sites.py")],
            capture_output=True,
            timeout=60,
            env=env,
        )
    finally:
        proxy.shutdown()
    assert result.returncode == 4 and result.stderr == b""
    assert result.stdout.decode().splitlines() == [
        "missing: www.nice.org.uk",
        "websites: 0 of 1 allowed; missing: www.nice.org.uk",
    ]
    assert sorted(os.listdir(str(scripts))) == ["check_sites.py", "fetch_source.py"]
    assert "__pycache__" not in os.listdir(str(scripts.parent.parent.parent / "hooks"))


def test_the_check_ends_itself_with_the_systems_alarm_as_a_last_resort():
    with open(os.path.join(SCRIPTS, "check_sites.py"), encoding="utf-8") as fh:
        text = fh.read()
    assert "        signal.alarm(2 * DEADLINE)\n    sys.exit(main(" in text
