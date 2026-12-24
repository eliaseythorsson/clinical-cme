# SPDX-License-Identifier: MIT
# ruff: noqa: E501  (scripts for the page stand in long strings)
"""Pictures of Folio at three widths, by day and by night, with a list of everything wrong in them.

    python3 tests/folio_browser/shots.py cards deck "session-S0043" --out /tmp/shots
    python3 tests/folio_browser/shots.py home --query "variant=setup&owner=0" --widths 390 --only night
    python3 tests/folio_browser/shots.py cards --do "click:Show answer" --do "click:Good" --wait 300

Routes are addresses without the # ("home" is the empty one, "parts" the page with every part of folio.css). For each picture it reports script errors,
console errors, requests to another host, anything wider than the window, text under 14 px, a word broken in two, controls less
than 44 px high (24 px for a link inside a text), inputs under 16 px, more or fewer than one h1, and text
with too little contrast. It ends with 1 when there is anything. Developers only: it needs Playwright for
Python and Chrome (CHROME=<path>, /usr/bin/google-chrome or Playwright's own).

From Python: `with browser() as shoot: found = shoot("cards", width=390, night=True, path="x.png")`."""

import argparse
import contextlib
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import serve  # noqa: E402  (beside this file)

LOOK = """() => {
  const out = [], W = document.documentElement.clientWidth, name = (e) => e.tagName.toLowerCase() + (e.id ? "#" + e.id : e.className && e.className.baseVal === undefined ? "." + String(e.className).trim().replace(/\\s+/g, ".") : "") + " “" + (e.innerText || e.value || "").trim().slice(0, 40) + "”";
  const seen = (e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) && !e.closest(".sr,.skip") && e.getClientRects().length;
  if (document.documentElement.scrollWidth > W) out.push("the page scrolls sideways: " + document.documentElement.scrollWidth + " px in " + W);
  const h1 = [...document.querySelectorAll("h1")].filter(seen);
  if (h1.length !== 1 && document.getElementById("menu").hidden && !document.querySelector(".wait")) out.push(h1.length + " h1 on the screen");
  const rgb = (c) => { const m = c.match(/[\\d.]+/g).map(Number); return m.length > 3 && m[3] === 0 ? null : c.startsWith("color(srgb") ? m.slice(0, 3).map(x => x * 255) : m.slice(0, 3); };
  const lum = (c) => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const back = (e) => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c) return c; } return [255, 255, 255]; };
  for (const e of document.querySelectorAll("body *")) {
    if (!seen(e) || e.closest("svg")) continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect(), own = [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim());
    if (r.right > W + 1 && !e.closest(".scroll") && r.width) out.push("reaches past the window (" + Math.round(r.right) + "): " + name(e));
    if (own && parseFloat(s.fontSize) < 14 && s.visibility !== "hidden") out.push("text of " + s.fontSize + ": " + name(e));
    if (own && s.visibility !== "hidden" && !e.disabled) {
      const a = lum(rgb(s.color) || [0, 0, 0]), b = lum(back(e)), c = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), big = parseFloat(s.fontSize) >= 24;
      if (c < (big ? 3 : 4.5)) out.push("contrast " + c.toFixed(1) + ": " + name(e));
    }
    if (e.matches("a[href],button,input,select,textarea,summary")) {
      const box = e.matches("input[type=checkbox],input[type=radio]") ? 24 : e.matches(".read a,.source a,.unsigned a,.figure a,.text-link,p a") ? 0 : 44;
      const lab = e.closest("label"); if (r.height < box - .5 && !(box === 24 && lab && lab.getBoundingClientRect().height >= 43)) out.push("a control " + Math.round(r.height) + " px high: " + name(e));
      if (e.matches("input:not([type=checkbox]):not([type=radio]),select,textarea") && parseFloat(s.fontSize) < 16) out.push("an input of " + s.fontSize + ": " + name(e));
      if (e.matches("input,select,textarea") && !(e.labels && e.labels.length) && !e.getAttribute("aria-label") && !e.getAttribute("aria-labelledby")) out.push("a field without a label: " + name(e));
    }
  }
  // a word that is broken over two lines though it would fit on one
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n; (n = walk.nextNode());) {
    const e = n.parentElement;
    if (!e || !seen(e) || e.closest("svg,script,pre,textarea,select")) continue;
    for (const m of n.data.matchAll(/[\\p{L}\\p{N}]{2,}/gu)) {
      range.setStart(n, m.index); range.setEnd(n, m.index + m[0].length);
      const lines = new Set([...range.getClientRects()].filter(r => r.width > 1).map(r => Math.round(r.top / 4)));
      if (lines.size > 1 && [...range.getClientRects()].reduce((w, r) => w + r.width, 0) < W - 60) out.push("a broken word: " + m[0] + " in " + name(e));
    }
  }
  const ids = [...document.querySelectorAll("[id]")].map(e => e.id), twice = ids.filter((x, i) => ids.indexOf(x) !== i);
  if (twice.length) out.push("ids used twice: " + [...new Set(twice)].join(", "));
  return [...new Set(out)];
}"""


def chrome():
    for path in (os.environ.get("CHROME"), "/usr/bin/google-chrome", "/usr/bin/chromium"):
        if path and os.path.exists(path):
            return path
    return None


@contextlib.contextmanager
def browser():
    """A browser and a server; gives shoot(route, width, night, query, do, wait, path) → [what is wrong]."""
    from playwright.sync_api import sync_playwright

    server, url = serve.start()
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=chrome(), args=["--disable-background-networking", "--disable-sync"]
        )

        def shoot(
            route="home",
            width=390,
            night=False,
            query="",
            do=(),
            wait=0,
            path=None,
            calm=True,
            then=None,
            full=True,
            text=100,
        ):
            page = b.new_page(
                viewport={"width": width, "height": 844 if width < 700 else 900},
                color_scheme="dark" if night else "light",
                reduced_motion="reduce" if calm else "no-preference",
                has_touch=width < 700,
            )
            wrong = []
            page.on("pageerror", lambda e: wrong.append("script error: %s" % e))
            page.on(
                "console",
                lambda m: (
                    wrong.append("console: " + m.text)
                    if m.type == "error" and "404" not in m.text and "503" not in m.text
                    else None
                ),
            )
            page.on(
                "request",
                lambda r: (
                    None
                    if r.url.startswith((url, "data:", "blob:"))
                    else wrong.append("asked another host: " + r.url)
                ),
            )
            page.on(
                "response",
                lambda r: wrong.append("not there: " + r.url) if r.status == 404 else None,
            )
            page.goto(
                url
                + (
                    "parts.html"
                    if route == "parts"
                    else "?" + query + ("" if route in ("", "home") else "#" + route)
                )
            )
            page.wait_for_load_state("networkidle")
            if text != 100:
                page.add_style_tag(content="html{font-size:%d%%}" % text)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(150)
            for step in do:
                verb, _, what = step.partition(":")
                if verb == "click":
                    page.get_by_role("button", name=what, exact=False).or_(
                        page.get_by_role("link", name=what, exact=False)
                    ).locator("visible=true").first.click()
                elif verb == "press":
                    page.keyboard.press(what)
                elif verb == "tap":
                    page.locator(what).first.click()
                elif verb == "eval":
                    page.evaluate(what)
                elif verb == "type":
                    sel, _, text = what.partition("=")
                    page.locator(sel).first.fill(text)
                else:
                    raise SystemExit(
                        "--do click:<name> | tap:<selector> | type:<selector>=<text> | press:<key> | eval:<script>"
                    )
                page.wait_for_timeout(120)
            page.wait_for_timeout(wait)
            if then:
                then(page)
            wrong += page.evaluate(LOOK)
            if path:
                page.screenshot(path=path, full_page=full)
            page.close()
            return wrong

        try:
            yield shoot
        finally:
            b.close()
            server.shutdown()


def main():
    a = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    a.add_argument("routes", nargs="*", default=["home"])
    a.add_argument("--widths", type=int, nargs="+", default=[320, 390, 1280])
    a.add_argument("--only", choices=["day", "night"])
    a.add_argument("--query", default="", help="see serve.py")
    a.add_argument(
        "--do",
        action="append",
        default=[],
        help="click:<name>, tap:<selector>, type:<selector>=<text>, press:<key>, eval:<script>",
    )
    a.add_argument("--wait", type=int, default=0, help="ms before the picture")
    a.add_argument("--motion", action="store_true", help="with animations")
    a.add_argument("--text", type=int, default=100, help="the learner's text size, in percent")
    a.add_argument("--window", action="store_true", help="the window alone, not the full page")
    a.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "folio-shots"))
    a.add_argument("--name", default="", help="put before the file names")
    o = a.parse_args()
    os.makedirs(o.out, exist_ok=True)
    bad = 0
    with browser() as shoot:
        for route in o.routes:
            for width in o.widths:
                for look in ("day", "night"):
                    if o.only and look != o.only:
                        continue
                    path = os.path.join(
                        o.out, "%s%s-%d-%s.png" % (o.name, route.lstrip("#") or "home", width, look)
                    )
                    wrong = shoot(
                        route.lstrip("#"),
                        width,
                        look == "night",
                        o.query,
                        o.do,
                        o.wait,
                        path,
                        not o.motion,
                        full=not o.window,
                        text=o.text,
                    )
                    print(path, "" if wrong else "ok")
                    for w in wrong:
                        print("   ", w)
                    bad += len(wrong)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
