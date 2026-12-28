// SPDX-License-Identifier: MIT
// Runs Folio (templates/folio) under node for the tests, as a learner uses it: the page's own scripts in
// index.html's order, a small real DOM (folio_dom.js), the artifact runtime in memory (folio_mock.js), a
// folder as the learner's store, and a clock that only the test moves. It has
// every switch of deck_harness.js, which runs the older deck page. From Python: tests/folio.py.
//
//   node folio_harness.js <templates/folio> core <snippet.js>
//     The scripts without a page alone (fsrs, deck-core, deck-comforts, deck-figures, deck-signing, deck-count, signing-list, chain):
//     the snippet is evaluated with them in scope and its value printed as JSON.
//   node folio_harness.js <templates/folio> page <spec.json>
//     The whole page; what it became is printed as JSON (OUTPUT below).
//
// SPEC, everything optional:
//   store: <folder>        the learner's store: data/page.json, data/sessions/…, cards/index.json, …
//   files: <folder>        a second folder looked in after it (the deck tests' round files)
//   today: "YYYY-MM-DD"    the device's date (default: the real one); time: "HH:MM" (default 12:00); tz: "Europe/London"
//   hash: "#cards"         the address the page is opened at
//   db, latency, dbLate, owner, ownerLate, downloads, hot, fail, hangs, listHangs, meanwhile, copy
//                          the runtime: see folio_mock.js. Left out, there is no database, user or downloads
//   storage: {key: text}   what this browser's storage holds; false: it refuses every use
//   online: false          the device says that it is offline (default true)
//   clipboard: false       this view has no clipboard; "refuse": it refuses
//   width: 390             the window's width (default 1280); dark: true; calm: true (less motion asked for)
//   jpeg: {<quality>: <data URL>, default: <data URL>}   what a canvas gives as a JPEG
//   down: "down"|"error"   the store's files cannot be had from the start (as the action {files: …})
//   damaged: <part of a path>   that file is no JSON from the start; slow: {<part of a path>: ms}: it comes late from the start
//   load: ms               time that passes once the page has loaded, before the first action (default 0; 200 with latency)
//   step: ms               time that passes after every action (default 0)
//   rest: ms               the scripts after js/boot.js come that much later, over a slow connection; during: [actions]
//                          done in that time, after it; without: "js/cards.js": that file could not be had
//   early: [actions]       done as soon as the scripts have run, before any answer has come
//   actions: [actions]     then, one after another; each has settled before the next
//   replace: {<file>: [[text, text], …]}   put into a script before it runs
//   strict: true           an action on something that is not there, not on the screen or disabled is an error
//                          (default: it does nothing and is listed in `missed`)
//   force: true            taps reach what is hidden too, as in the old harnesses (to show that a guard holds)
//
// ACTIONS. <el> is an id, or a selector (it holds one of # . [ > : or a space).
//   "<el>" or {click: "<el>"}         a tap: the focus, then the click with its default action
//   {click: "<el>", finger: true, x: 0}   by a finger or a mouse (detail 1), at the very moment of the clock: how a double
//                                     tap arrives. Without it a tap counts as one on its own
//   {click: [<el>, …]}                taps at once, none waiting for another
//   {click: <el>, data_id: v, data_act: w}   on the child of <el> with data-id (and data-act)
//   {child: [<el>, n]}                on the nth row (0-based) of a list: its link or button
//   {press: "Review cards", in: <el>, nth: 0}   on the visible link, button or label of that name
//   {type: <el>, value: v}            typed into a field (input event); {set: <el>, value: v}: then left (change too)
//   {tick: <el>} {untick: <el>} {toggle: <el>}   a box or switch
//   {key: "3", on: <el> | tag: "BODY", ctrl|meta|alt|shift: true}   a key there (default: where the focus is), with
//                                     what a browser does with it: Enter and Space on a button, arrows in radio groups
//   {open: [<el>, id]}                a <details> stands open; {focus: <el>}
//   {paste: <picture>|null}           a picture on the clipboard is pasted; {file: <el>, picture: <picture>}: chosen.
//                                     A picture is {w, h, type, size}
//   {go: "#cards"} {back: true} {forward: true}   the address, the browser's Back; {scroll: y}
//   {reload: true}                    the page is opened again: same database, storage and clock
//   {hot: true}                       a new version replaces the page, which hands its state over (claude.hot)
//   {wait: ms}                        time passes and what is due runs; as a part of any action: afterwards
//   {clock: ms}                       the clock alone moves on, nothing runs (a computer asleep)
//   {late: true} {late: ms}           the limits of 10 s, or those of that length, run out now
//   {visibility: "hidden"|"visible"} {online: bool} {width: n}
//   {put: path, data: doc} {remove: path}   another device or another writer; {publish: path, data: doc}: a newer file
//                                     of the store (data null: it is gone)
//   {db: "down"|"up"} {hang: "get"|"set"|"answer"|"late:<ms>"|null} {cached: docs|null} {unreadable: path} {readable: path}
//   {fail: {<path>: n}} {hangs: [path]} {lists: "answer"} {answer: bool}
//   {files: "down"|"error"|"up"} {damage: part of a path} {slow: part of a path, ms: n}
//   {copy: bool}                      reads come from the copy this device kept
//   {stop: true}                      the page is printed as it stands: no timer is run at the end
// At the end every timer shorter than 10 s is run, and those it starts (a summary written a moment later).
//
// OUTPUT: {ids: {<id>: {text, html, seen, hidden, visible, href, src, value, checked, disabled, tab, attrs}},
//   db: <documents at the end>|null, writes: [path, "delete path"], wrote: [{path, data}], reads: [path],
//   fetched: [path], fetched_on_load: [path], saved: [{filename, data}], copied: [text], opened: [url], drawn: [[w, h]],
//   focus: <id>|"" (nothing on the screen holds it), focus_text, hash, title, scroll, selected: <text>, storage,
//   seen: <all that is on the screen, as text>, text: <everything in the page, seen or not, but its scripts>, h1: [<text of each visible h1>],
//   missed: [action], errors: [text]}
const fs = require("fs"), path = require("path"), vm = require("vm");
const [folder, mode, arg] = process.argv.slice(2);
const CORE = ["fsrs", "deck-core", "deck-comforts", "deck-figures", "deck-signing", "deck-count", "signing-list", "chain"];
let spec = {};
// The day's cards come shuffled (DeckCore's `place`). A test that is not about the order gets them as they
// were written and fell due: every place is 0 here, unless CME_SHUFFLE is set (tests/test_card_order.py).
const unshuffled = (text) => process.env.CME_SHUFFLE ? text : text.split("return (h ^ h >>> 16) >>> 0;").join("return 0;");
const source = (rel) => {
  let text = fs.readFileSync(path.join(folder, ...rel.split("/")), "utf8");
  for (const [a, b] of (spec.replace || {})[rel] || []) text = text.split(a).join(b);
  return unshuffled(text);
};
const own = (name) => fs.readFileSync(path.join(__dirname, name), "utf8");

if (mode === "core") {
  if (process.env.FOLIO_REPLACE) spec.replace = JSON.parse(process.env.FOLIO_REPLACE);
  const ctx = vm.createContext({console, URL});
  ctx.window = ctx;
  for (const s of CORE) vm.runInContext(source(`js/${s}.js`), ctx, {filename: `js/${s}.js`});
  process.stdout.write(JSON.stringify(vm.runInContext(fs.readFileSync(arg, "utf8"), ctx, {filename: "snippet.js"})) ?? "null");
  process.exit(0);
}

spec = JSON.parse(fs.readFileSync(arg, "utf8"));
if (spec.tz) process.env.TZ = spec.tz;
const html = fs.readFileSync(path.join(folder, "index.html"), "utf8");
const errors = [], missed = [], fetched = [], copied = [], opened = [];
const told = (e) => errors.push(String((e && e.stack) || (e && e.message) || (e && e.code) || e));
process.on("unhandledRejection", told);

// ---- the clock: it moves only when the test says so --------------------------------------------------------
const started = (() => {
  if (!spec.today) return Date.now();
  const [y, m, d] = spec.today.split("-").map(Number), [h, min] = (spec.time || "12:00").split(":").map(Number);
  return new Date(y, m - 1, d, h, min).getTime();
})();
let now = started, timers = [], seq = 0;
const add = (fn, ms, args, every) => { ms = Math.max(0, +ms || 0); const id = ++seq; timers.push({id, at: now + ms, ms, fn, args, every}); return id; };
const drop = (id) => { timers = timers.filter((t) => t.id !== id); };
const breathe = async () => { for (let i = 0; i < 3; i++) await new Promise((r) => setImmediate(r)); };
const nextOf = (list) => list.reduce((a, b) => !a || b.at < a.at || (b.at === a.at && b.id < a.id) ? b : a, null);
async function fire(t) {
  if (t.every) Object.assign(t, {at: now + Math.max(1, t.ms)}); else drop(t.id);
  try { if (typeof t.fn === "function") t.fn(...t.args); } catch (e) { told(e); }
  await breathe();
}
// everything that is due by now has run
async function settle() {
  await breathe();
  for (let i = 0; i < 5000; i++) { const t = nextOf(timers.filter((x) => x.at <= now && x.ms < 1)) || nextOf(timers.filter((x) => x.at <= now)); if (!t) return; await fire(t); }
  throw new Error("the page never comes to rest");
}
async function pass(ms) {
  const until = now + ms;
  for (;;) { const t = nextOf(timers); if (!t || t.at > until) break; now = Math.max(now, t.at); await fire(t); }
  now = until;
  await settle();
}

// ---- the store's files ---------------------------------------------------------------------------------------
const published = new Map(), slow = Object.assign({}, spec.slow);
let filesDown = spec.down || false, damaged = spec.damaged || null;
async function serve(url) {
  const rel = decodeURIComponent(String(url).split(/[?#]/)[0]);
  fetched.push(rel);
  for (const part of Object.keys(slow)) if (rel.includes(part)) await new Promise((r) => add(r, slow[part], []));
  if (filesDown === "error") return {status: 503, body: ""};
  if (filesDown) return null;
  if (/^[a-z]+:/i.test(rel) || rel.includes("..")) { told(new Error("asked another host or path: " + url)); return null; }
  if (published.has(rel)) return published.get(rel) === null ? {status: 404, body: ""} : {status: 200, body: damaged && rel.includes(damaged) ? '{"id": ' : JSON.stringify(published.get(rel))};
  for (const root of [spec.store, spec.files]) {
    const f = root && path.join(root, ...rel.split("/"));
    if (f && fs.existsSync(f)) return {status: 200, body: damaged && rel.includes(damaged) ? '{"id": ' : fs.readFileSync(f, "utf8")};
  }
  return {status: 404, body: ""};
}

// ---- one opening of the page ------------------------------------------------------------------------------------
const kept = {docs: spec.db ? JSON.parse(JSON.stringify(spec.db)) : null, storage: spec.storage && typeof spec.storage === "object" ? Object.assign({}, spec.storage) : {}, session: {},
  online: spec.online !== false, width: spec.width || 1280, writes: [], wrote: [], reads: [], saved: [], drawn: []};
let win = null, doc = null, mock = null;
const media = [];
const matches = (q) => q.split(",").some((one) => [...one.matchAll(/\(([^:)]+)(?::\s*([^)]+))?\)/g)].every(([, k, v]) =>
  k === "min-width" ? kept.width >= parseFloat(v) : k === "max-width" ? kept.width <= parseFloat(v) : k === "prefers-color-scheme" ? (v === "dark") === !!spec.dark : k === "prefers-reduced-motion" ? (v === "reduce") === !!spec.calm : k === "hover" ? v === "hover" : false));
function box(store) {
  const refuse = () => { throw new Error("storage is not available"); };
  return spec.storage === false ? {getItem: refuse, setItem: refuse, removeItem: refuse, clear: refuse}
    : {getItem: (k) => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; }, clear: () => { for (const k of Object.keys(store)) delete store[k]; }, key: (i) => Object.keys(store)[i] ?? null, get length() { return Object.keys(store).length; }};
}
async function open(hash, hot) {
  timers = []; media.length = 0;
  const refused = (what) => () => { told(new Error("the host refuses " + what)); return null; };
  win = vm.createContext({
    console: Object.assign({}, console, {error: (...a) => errors.push("console: " + a.map((x) => (x && x.stack) || String(x)).join(" ")), log: () => {}, info: () => {}, warn: () => {}}),
    setTimeout: (fn, ms, ...a) => add(fn, ms, a), clearTimeout: drop, setInterval: (fn, ms, ...a) => add(fn, ms, a, true), clearInterval: drop,
    requestAnimationFrame: (fn) => add(() => fn(now - started), 0, []), cancelAnimationFrame: drop, requestIdleCallback: (fn) => add(() => fn({didTimeout: false, timeRemaining: () => 50}), 0, []), cancelIdleCallback: drop,
    queueMicrotask, structuredClone, URL, URLSearchParams, TextEncoder, TextDecoder, Blob, atob, btoa, AbortController, AbortSignal, performance: {now: () => now - started, mark() {}, measure() {}},
    crypto: {randomUUID: () => "00000000-0000-4000-8000-" + String(++seq).padStart(12, "0"), getRandomValues: (a) => a.map((x, i) => (a[i] = (++seq * 7919) % 256))},
    localStorage: box(kept.storage), sessionStorage: box(kept.session), innerWidth: kept.width, innerHeight: 844, devicePixelRatio: 2,
    alert: refused("alert"), confirm: refused("confirm"), prompt: refused("prompt"), open: refused("window.open"), print: refused("print"),
    matchMedia: (q) => { const m = {media: q, get matches() { return matches(q); }, _fns: [], addEventListener: (t, fn) => m._fns.push(fn), removeEventListener: (t, fn) => { m._fns = m._fns.filter((f) => f !== fn); }}; m._was = m.matches; m.addListener = (fn) => m._fns.push(fn); media.push(m); return m; },
    createImageBitmap: async (b) => { if (!b || !b.w) throw new Error("not a picture"); return {width: b.w, height: b.h, close() {}}; },
    _serve: serve, _now: () => now,
  });
  win.window = win.self = win.top = win.parent = win;
  vm.runInContext(`{
    const Real = Date, now = _now;
    globalThis.Date = class Date extends Real { constructor(...a) { if (a.length) super(...a); else super(now()); } static now() { return now(); } };
    const serve = _serve;
    globalThis.fetch = async (url) => {
      const r = await serve(url);
      if (!r) throw new TypeError("Failed to fetch");
      return {ok: r.status === 200, status: r.status, headers: {get: () => null}, text: async () => r.body, json: async () => JSON.parse(r.body)};
    };
    delete globalThis._now; delete globalThis._serve;
  }`, win);
  vm.runInContext(own("folio_mock.js"), win, {filename: "folio_mock.js"});
  vm.runInContext(own("folio_dom.js"), win, {filename: "folio_dom.js"});
  // the options go in as text, so that every object the page meets is one of its own world
  const options = Object.assign({}, mock ? mock.options : spec, {db: kept.docs, hot: hot ? {data: hot} : spec.hot});
  win._options = JSON.stringify(options);
  mock = win._mock = vm.runInContext("folioMock(JSON.parse(_options))", win);
  delete win._options;
  for (const k of ["writes", "wrote", "reads", "saved"]) mock[k] = kept[k];
  win.claude = mock.claude;
  win._drawn = null;
  win._hooks = {task: (fn) => add(fn, 0, []), error: told, open: (url) => opened.push(url), reload: () => add(() => { again = {reload: true}; }, 0, []), hash: hash || "", jpeg: spec.jpeg,
    hiddenBy: (e) => { const c = e.getAttribute("class"); return !!c && (kept.width <= 640 ? /(^|\s)wide(\s|$)/ : /(^|\s)narrow(\s|$)/).test(c); }};
  win._html = html;
  doc = vm.runInContext("installDom(globalThis, _html, _hooks)", win);
  win._drawn = kept.drawn = win._drawn || kept.drawn;
  delete win._html; delete win._mock; delete win._hooks;
  const clip = spec.clipboard === false ? undefined : {writeText: async (t) => { if (spec.clipboard === "refuse") throw new Error("NotAllowedError"); copied.push(String(t)); }};
  win.navigator = {get onLine() { return kept.online; }, clipboard: clip, userAgent: spec.userAgent || "folio-harness", language: "en-GB", languages: ["en-GB"], maxTouchPoints: spec.touch || 0};
  doc._ready = "loading";
  let booted = false;
  for (const s of doc.querySelectorAll("script")) {
    const src = s.getAttribute("src");
    if (src && src === spec.without && !kept.reloads) continue;
    if (booted && spec.rest !== undefined) { booted = false; await settle(); await pass(spec.rest); for (const a of spec.during || []) await turn(a); }
    if (src === "js/boot.js") booted = true;
    if (src && /^([a-z]+:|\/\/)/i.test(src)) throw new Error("the page loads a script from elsewhere: " + src);
    try { vm.runInContext(src ? source(src) : s.textContent, win, {filename: src || "index.html (inline)"}); } catch (e) { told(e); }
  }
  doc._ready = "interactive"; doc.dispatchEvent(new win.Event("DOMContentLoaded", {bubbles: true}));
  add(() => { doc._ready = "complete"; win.dispatchEvent(new win.Event("load")); }, 0, []);
}
let again = null;

// ---- a learner's hands --------------------------------------------------------------------------------------------------
const el = (x) => typeof x !== "string" ? x : doc.getElementById(x) || (/[#.[>:\s]/.test(x) ? doc.querySelector(x) : null);
const fire_ = (e, type, o) => e.dispatchEvent(new win.Event(type, Object.assign({bubbles: true}, o)));
function reach(e) {
  if (e && spec.force) return true;
  if (!e || !win._dom.visible(e) || (e.disabled && /^(button|input|select|textarea)$/.test(e.localName))) return false;
  const modal = doc.querySelectorAll("dialog[open]").filter((d) => d._modal).pop();
  return !modal || modal.contains(e);
}
function miss(a) {
  missed.push(a);
  if (spec.strict) throw new Error("not on the screen, or disabled: " + JSON.stringify(a) + "\n--- on the screen:\n" + win._dom.seenText(doc.body));
}
function tap(e, a) {
  if (!reach(e)) return miss(a);
  let f = e; while (f && f.nodeType === 1 && !win._dom.focusable(f)) f = f.parentNode;
  if (f && f.nodeType === 1) f.focus(); else if (doc.activeElement !== doc.body) doc.activeElement.blur();
  e.click({trusted: true, detail: a && a.finger ? 1 : 0, clientX: (a && a.x) || 0});
}
const nameOf = (e) => (e.getAttribute("aria-label") || (e.getAttribute("aria-labelledby") || "").split(/\s+/).map((i) => i && doc.getElementById(i)).filter(Boolean).map((x) => x.textContent).join(" ") || win._dom.seenText(e) || (e.localName === "input" ? e.value : "")).replace(/\s+/g, " ").trim();
function typeIn(a, e, value, left) {
  if (!reach(e)) return miss(a);
  e.focus();
  if (e.localName === "input" && (e.type === "checkbox" || e.type === "radio")) { if (e.checked !== !!value) e.click(); return; }
  e.value = value;
  fire_(e, "input"); if (left) fire_(e, "change");
}
function press(a) {
  const e = a.on ? el(a.on) : a.tag ? (a.tag.toUpperCase() === "BODY" ? doc.body : [doc.activeElement, ...doc.querySelectorAll(a.tag.toLowerCase())].find((x) => x.tagName === a.tag.toUpperCase() && win._dom.visible(x)) || doc.body.appendChild(doc.createElement(a.tag))) : doc.activeElement;
  if (!e) return miss(a);
  if (a.on) e.focus();
  const o = {key: a.key, bubbles: true, cancelable: true, ctrlKey: !!a.ctrl, metaKey: !!a.meta, altKey: !!a.alt, shiftKey: !!a.shift};
  const go = e.dispatchEvent(new win.KeyboardEvent("keydown", o));
  if (go && !o.ctrlKey && !o.metaKey && !o.altKey) {
    const is = (s) => e.matches && e.matches(s), arrow = {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1}[a.key];
    if (a.key === "Enter" && is("a[href],button,summary") || a.key === " " && is("button,summary,input[type=checkbox],input[type=radio]")) e.click({trusted: true});
    else if (a.key === "Enter" && is("input") && e.form) { const by = e.form.querySelector("button:not([type]),button[type=submit]"); if (by) by.click(); else e.form.requestSubmit(); }
    else if (arrow && is("input[type=radio]")) { const all = doc.querySelectorAll("input[type=radio]").filter((x) => x.name === e.name && !x.disabled), to = all[(all.indexOf(e) + arrow + all.length) % all.length]; to.focus(); to.click(); }
    else if (a.key === "Escape") { const d = doc.querySelectorAll("dialog[open]").filter((x) => x._modal).pop(); if (d && d.dispatchEvent(new win.Event("cancel", {cancelable: true}))) d.close(); }
  }
  e.dispatchEvent(new win.KeyboardEvent("keyup", o));
}
const picture = (p) => p && Object.assign({type: "image/png", size: 1000}, p);
// all of the page's text and markup, but for its own scripts and styles
function everything() { const c = doc.documentElement.cloneNode(true); for (const s of c.querySelectorAll("script,style")) s.textContent = ""; return c.textContent + "\n" + c.outerHTML; }
let stopped = false;
async function act(a) {
  if (typeof a === "string") return tap(el(a), a);
  if (a.press !== undefined) {
    const root = a.in ? el(a.in) : doc.body, all = root ? root.querySelectorAll('a[href],button,summary,label,[role="button"],[role="tab"],input[type="submit"],option').filter((e) => reach(e) && nameOf(e) === a.press) : [];
    return tap(all[a.nth || 0], a);
  }
  if (Array.isArray(a.click)) { for (const x of a.click) tap(el(x), a); return; }
  if (a.click !== undefined) {
    const root = el(a.click);
    if (a.data_id === undefined && a.data_act === undefined) return tap(root, a);
    const hit = root && root.querySelectorAll(a.data_id !== undefined ? "[data-id]" : "[data-act]").find((e) => (a.data_id === undefined || e.getAttribute("data-id") === String(a.data_id)) && (a.data_act === undefined || e.getAttribute("data-act") === a.data_act));
    return tap(hit, a);
  }
  if (a.child) { const row = el(a.child[0]) && el(a.child[0]).children[a.child[1]]; return tap(row && (row.matches("a[href],button") ? row : row.querySelector("a[href],button")), a); }
  if (a.type !== undefined) return typeIn(a, el(a.type), a.value, false);
  if (a.set !== undefined) return typeIn(a, el(a.set), a.value, true);
  if (a.tick !== undefined || a.untick !== undefined) { const e = el(a.tick ?? a.untick); if (!reach(e)) return miss(a); if (e.checked !== (a.tick !== undefined)) tap(e, a); return; }
  if (a.toggle !== undefined) return tap(el(a.toggle), a);
  if (a.key !== undefined) return press(a);
  if (a.focus !== undefined) { const e = el(a.focus); return reach(e) ? e.focus() : miss(a); }
  if (a.open) { const e = doc.getElementById(a.open[1]) || el(a.open[0]); if (!e) return miss(a); e.open = true; return; }
  if ("paste" in a) {
    const p = picture(a.paste), items = p ? [{kind: "file", type: p.type, getAsFile: () => p}] : [];
    doc.activeElement.dispatchEvent(new win.ClipboardEvent("paste", {bubbles: true, cancelable: true, clipboardData: {items, files: [], getData: () => a.text || ""}})); return;
  }
  if (a.file !== undefined) { const e = el(a.file); if (!e) return miss(a); e.files = [picture(a.picture)]; fire_(e, "input"); fire_(e, "change"); return; }
  if (a.go !== undefined) { win.location.hash = a.go; return; }
  if (a.back) return win.history.back();
  if (a.forward) return win.history.forward();
  if (a.scroll !== undefined) { win.scrollY = a.scroll; win.dispatchEvent(new win.Event("scroll")); return; }
  if (a.reload || a.hot) { again = a; return; }
  if ("clock" in a) { now += a.clock; return; }
  if (a.late) { const long = a.late === true ? 10000 : a.late, due = timers.filter((t) => t.ms === long); for (const t of due) if (timers.includes(t)) await fire(t); return; }
  if (a.visibility) { doc.visibilityState = a.visibility; fire_(doc, "visibilitychange"); return; }
  if ("online" in a) { const was = kept.online; kept.online = !!a.online; if (was !== kept.online) win.dispatchEvent(new win.Event(kept.online ? "online" : "offline")); return; }
  if (a.width) { kept.width = win.innerWidth = a.width; for (const m of media) if (m._was !== m.matches) { m._was = m.matches; for (const f of m._fns) f({matches: m.matches, media: m.media}); } win.dispatchEvent(new win.Event("resize")); return; }
  // the world outside
  if (a.put) { mock.docs[a.put] = vm.runInContext(`(${JSON.stringify(a.data)})`, win); for (const l of mock.listeners) l(); return; }
  if (a.remove) { delete mock.docs[a.remove]; return; }
  if (a.publish) { published.set(a.publish, a.data === undefined ? null : a.data); return; }
  if (a.db) { mock.sw.down = a.db === "down"; return; }
  if ("hang" in a) { mock.sw.hung = a.hang; return; }
  if ("cached" in a) { mock.sw.cached = a.cached; return; }
  if ("copy" in a) { mock.options.copy = !!a.copy; return; }
  if (a.unreadable) { mock.sw.unreadable.add(a.unreadable); return; }
  if (a.readable) { mock.sw.unreadable.delete(a.readable); return; }
  if (a.fail) { mock.options.fail = Object.assign({}, mock.options.fail, a.fail); return; }
  if (a.hangs) { mock.options.hangs = a.hangs; return; }
  if (a.lists) return mock.lists();
  if ("answer" in a) return mock.answer(a.answer);
  if (a.files) { filesDown = a.files === "up" ? false : a.files; return; }
  if ("damage" in a) { damaged = a.damage; return; }
  if (a.slow) { slow[a.slow] = a.ms; return; }
  if (a.stop) { stopped = true; return; }
  if ("wait" in a) return;
  throw new Error("no such action: " + JSON.stringify(a));
}
const KNOWS_WAIT = (a) => a && typeof a === "object" && a.wait;
async function turn(a) {
  await act(a); await settle();
  if (again) {                                              // the page is opened again
    const how = again; again = null; kept.reloads = true;
    let data = null;
    if (how.hot) data = JSON.parse(JSON.stringify(mock.handOver ? mock.handOver() : {}));
    kept.docs = mock.docs ? JSON.parse(JSON.stringify(mock.docs)) : null;
    const hash = how.hash !== undefined ? how.hash : win.location.hash, sw = {down: mock.sw.down, hung: mock.sw.hung, unreadable: [...mock.sw.unreadable]};
    await open(hash, data);
    mock.sw.down = sw.down; mock.sw.hung = sw.hung; for (const p of sw.unreadable) mock.sw.unreadable.add(p);
    await settle(); await pass(spec.load ?? (spec.latency ? 200 : 0));
  }
  const ms = (KNOWS_WAIT(a) || 0) + (spec.step || 0);
  if (ms) await pass(ms);
}

(async () => {
  await open(spec.hash);
  for (const a of spec.early || []) await act(a);
  await settle(); await pass(spec.load ?? (spec.latency ? 200 : 0));
  const onLoad = fetched.slice();
  for (const a of spec.actions || []) await turn(a);
  for (let i = 0; !stopped && i < 2000; i++) { const t = nextOf(timers.filter((x) => x.ms < 10000 && !x.every)); if (!t) break; now = Math.max(now, t.at); await fire(t); }
  await breathe();
  const ids = {};
  for (const e of doc.querySelectorAll("[id]")) ids[e.id] = {text: e.textContent, html: e.innerHTML, seen: win._dom.seenText(e), hidden: e.hasAttribute("hidden"), visible: win._dom.visible(e), href: e.getAttribute("href") || "", src: e.getAttribute("src") || "",
    value: "value" in e ? String(e.value) : "", checked: e.checked === true, disabled: !!e.disabled, tab: e.tabIndex, attrs: Object.fromEntries(e.attributes.map((x) => [x.name, x.value]))};
  const held = doc.activeElement;
  process.stdout.write(JSON.stringify({ids, db: mock.docs, writes: mock.writes, wrote: mock.wrote, reads: mock.reads, fetched, fetched_on_load: onLoad, saved: mock.saved, copied, opened, drawn: win._drawn,
    focus: held && held !== doc.body ? held.id : "", focus_text: held && held !== doc.body ? nameOf(held) : "", hash: win.location.hash, title: doc.title, scroll: win.scrollY, selected: win.getSelection().toString(),
    storage: spec.storage === false ? null : kept.storage, seen: win._dom.seenText(doc.body), text: everything(),
    h1: doc.querySelectorAll("h1").filter((e) => win._dom.visible(e)).map((e) => e.textContent), missed, errors}), () => process.exit(0));
})().catch((e) => { console.error((e && e.stack) || e); process.exit(1); });
