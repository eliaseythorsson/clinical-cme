# SPDX-License-Identifier: MIT
# ruff: noqa: E501  (scripts for the page stand in long strings)
"""Folio in a real browser, against a mock of the artifact runtime and a made-up learner (sample.py).

    python3 tests/folio_browser/serve.py [port]        then open http://127.0.0.1:8130/?night=1#cards

Everything is chosen in the address, before the #:
  variant=rich|setup|first|nodeck|own|done|broke|legacy   whose page it is (sample.py)
  day=2026-12-22 time=12:00   the device's date and time; day=now: the real clock
  owner=1|0                   Signing and Inbox are named, and the viewer owns the page (default 1)
  night=1 | day=…&night=0     the host's dark or light theme (left out: as the device)
  latency=300                 ms for every answer of the database; dbLate=5000 | never; nodb=1: no database
  files=down|error|<ms>       the store's files fail, answer 503, or come late
  offline=1                   navigator.onLine is false; downloads=0: this view cannot save files
  copy=1                      every read is answered from the copy the device kept
  fail=cards/*:2,deck/summary:1   the first writes of these fail
  keep=1                      the database outlives a reload (sessionStorage), as the real one does
/parts.html shows every part of folio.css with the markup it expects.
In the console: __mock.sw.down = true (the database is gone), __mock.docs, __files.down = "down", __mock.saved.
The page gets the content security policy of the host, so what is refused there is refused here."""

import http.server
import json
import mimetypes
import os
import sys
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sample  # noqa: E402  (beside this file)

FOLDER = os.path.join(sample.SKILL, "templates", "folio")
MOCK = os.path.join(os.path.dirname(HERE), "folio_mock.js")
CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';"
    " img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'"
)
WIRE = """
(function(){
  const q = %(query)s, files = %(files)s, docs = %(docs)s;
  if (q.day !== "now") {
    const Real = Date, at = new Real((q.day || "2026-12-22") + "T" + (q.time || "12:00") + ":00").getTime(), t0 = Real.now(), now = () => at + Real.now() - t0;
    window.Date = class Date extends Real { constructor(...a){ if (a.length) super(...a); else super(now()); } static now(){ return now(); } };
  }
  if (q.night !== undefined) document.documentElement.setAttribute("data-theme", q.night === "1" ? "dark" : "light");
  if (q.offline === "1") Object.defineProperty(navigator, "onLine", {configurable: true, get: () => window.__files.offline});
  let stored = null;
  try { stored = q.keep === "1" ? JSON.parse(sessionStorage.getItem("__docs")) : null; } catch (e) { /* first opening */ }
  const fail = Object.fromEntries((q.fail || "").split(",").filter(Boolean).map(x => { const i = x.lastIndexOf(":"); return i < 0 ? [x, 1] : [x.slice(0, i), +x.slice(i + 1)]; }));
  const m = window.__mock = folioMock({db: q.nodb === "1" ? null : stored || docs, latency: +q.latency || 0, dbLate: q.dbLate === "never" ? "never" : +q.dbLate || 0,
    owner: q.owner !== "0", downloads: q.downloads !== "0", hot: true, copy: q.copy === "1", fail});
  if (q.keep === "1") m.listeners.push(() => { try { sessionStorage.setItem("__docs", JSON.stringify(m.docs)); } catch (e) { /* too large */ } });
  window.claude = m.claude;
  const real = window.fetch.bind(window), f = window.__files = {down: q.files === "down" || q.files === "error" ? q.files : false, late: +q.files || 0, offline: false, docs: files};
  window.fetch = async (url, o) => {
    const rel = decodeURIComponent(String(url).split("?")[0]);
    if (!/^(data|cards)\\//.test(rel)) return real(url, o);
    if (f.late) await new Promise(r => setTimeout(r, f.late));
    if (f.down === "down") throw new TypeError("Failed to fetch");
    if (f.down === "error") return new Response("", {status: 503});
    return rel in f.docs ? new Response(JSON.stringify(f.docs[rel]), {status: 200, headers: {"content-type": "application/json"}}) : new Response("", {status: 404});
  };
})();
"""


def script(query):
    """The mock, the sample and the switches, as the script put before the page's own."""
    q = {k: v[-1] for k, v in urllib.parse.parse_qs(query).items()}
    day = q.get("day", "2026-12-22")
    if day == "now":
        day = __import__("datetime").date.today().isoformat()
    files, docs = sample.sample(q.get("variant", "rich"), day, q.get("owner") != "0")
    with open(MOCK, encoding="utf-8") as fh:
        mock = fh.read()
    return mock + WIRE % {
        "query": json.dumps(q),
        "files": json.dumps(files),
        "docs": json.dumps(docs),
    }


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        rel = urllib.parse.unquote(url.path).lstrip("/") or "index.html"
        try:
            if rel == "__mock.js":
                return self.send(
                    script(url.query).encode("utf-8"), "text/javascript; charset=utf-8"
                )
            path = os.path.realpath(os.path.join(FOLDER, rel))
            if rel == "parts.html":  # every part of folio.css, with its markup
                with open(os.path.join(HERE, rel), "rb") as fh:
                    return self.send(fh.read(), "text/html; charset=utf-8")
            if not path.startswith(os.path.realpath(FOLDER) + os.sep) or not os.path.isfile(path):
                return self.send(b"", "text/plain", 404)
            with open(path, "rb") as fh:
                body = fh.read()
            if rel == "index.html":
                tag = '<head>\n<script src="__mock.js?%s"></script>' % url.query.replace('"', "%22")
                body = body.decode("utf-8").replace("<head>", tag, 1).encode("utf-8")
            kind = mimetypes.guess_type(path)[0] or (
                "font/woff2" if rel.endswith(".woff2") else "application/octet-stream"
            )
            self.send(body, kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        except AssertionError as e:
            self.send(str(e).encode("utf-8"), "text/plain", 400)

    def send(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.send_header("content-security-policy", CSP)
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start(port=0):
    """A server in the background: (server, "http://127.0.0.1:<port>/")."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d/" % server.server_address[1]


if __name__ == "__main__":
    server, url = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8130)
    print(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
