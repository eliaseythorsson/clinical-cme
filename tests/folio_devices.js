// SPDX-License-Identifier: MIT
// Two devices with Folio's cards open on one database, whose calls fail, hang, answer late, land without an
// answer or land long after they were given up. From tests/test_folio_cards_devices.py:
//
//   node folio_devices.js <templates/folio> <spec.json>
//
// spec: {db, page, today: "YYYY-MM-DD", seed, steps, faults: 0–1, replace: {<file>: [[text, text], …]},
//   tabs: true (A and B are two windows of one browser), script: [step, …]}. Without `script`, `steps` random ones are drawn from `seed`. A step is [device, verb,
//   argument]: rate g | undo | wait ms | offline | online | close (and open again) | faults: what the next
//   calls do ("fail", "lost": it lands and says that it failed, "hang", "late:<ms>": it lands then, unanswered).
// At the end the faults stop, what is under way lands, both pages come to rest and are opened once more
// (reopen: false: they are not).
// Prints {db, given: [{k, id, g, day, device, undone, lost, stands}], errors, notes}.
const fs = require("fs"), path = require("path"), vm = require("vm");
const [folder, arg] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(arg, "utf8"));
const own = (name) => fs.readFileSync(path.join(__dirname, name), "utf8");
const source = (rel) => { let t = fs.readFileSync(path.join(folder, ...rel.split("/")), "utf8"); for (const [a, b] of (spec.replace || {})[rel] || []) { if (!t.includes(a)) throw new Error("not in " + rel + ": " + a); t = t.split(a).join(b); } return t; };
const html = fs.readFileSync(path.join(folder, "index.html"), "utf8");
let state = spec.seed >>> 0 || 1;
const rnd = () => { state = (state + 0x6d2b79f5) >>> 0; let t = state; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const pick = (list) => list[Math.floor(rnd() * list.length)];

// one clock for both devices
let now = new Date(...spec.today.split("-").map((x, i) => i === 1 ? +x - 1 : +x), 12).getTime(), timers = [], seq = 0;
const add = (fn, ms, args, owner) => { const id = ++seq; timers.push({id, at: now + Math.max(0, +ms || 0), fn, args: args || [], owner}); return id; };
const breathe = async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setImmediate(r)); };
async function pass(ms) {
  const until = now + ms;
  await breathe();
  for (;;) {
    const t = timers.reduce((a, b) => !a || b.at < a.at || (b.at === a.at && b.id < a.id) ? b : a, null);
    if (!t || t.at > until) break;
    now = Math.max(now, t.at); timers = timers.filter((x) => x !== t);
    try { t.fn(...t.args); } catch (e) { errors.push(String(e && e.stack || e)); }
    await breathe();
  }
  now = until;
}

const errors = [], given = [], notes = [];
process.on("unhandledRejection", (e) => errors.push(String((e && e.stack) || (e && e.message) || (e && e.code) || e)));
const bare = vm.createContext({setTimeout: (f, ms) => add(f, ms)});
vm.runInContext(own("folio_mock.js"), bare);
bare._db = JSON.stringify(spec.db);
const mock = vm.runInContext("folioMock({db: JSON.parse(_db)})", bare);
let faults = spec.faults || 0, script = [];
const no = () => Object.assign(new Error("unavailable"), {code: "unavailable"});
// what becomes of a call: {before: ms, does: "ok" | "fail" | "lost" | "hang" | "late", after: ms}
function fate(device, write) {
  if (device.offline) return {before: 5, does: "fail"};
  if (write && script.length) { const [does, ms] = script.shift().split(":"); return {before: 5, does, after: +ms || 0, told: true}; }
  if (rnd() >= faults * (write ? 1 : 0.4)) return {before: Math.floor(rnd() * 400), does: "ok"};
  return {before: Math.floor(rnd() * 3000), does: pick(write ? ["fail", "lost", "hang", "late", "late"] : ["fail", "hang"]), after: 11000 + Math.floor(rnd() * 90000)};
}
const later = (ms, fn) => new Promise((res, rej) => add(() => { try { res(fn()); } catch (e) { rej(e); } }, ms));
const never = () => new Promise(() => {});
async function call(device, write, run) {
  const f = fate(device, write);
  if (f.does === "ok") { await later(f.before, () => {}); return run(); }
  if (f.does === "fail") return later(f.before, () => { throw no(); });
  if (f.does === "hang") return never();
  if (f.does === "lost") { await later(f.before, run); throw no(); }
  // it lands whatever became of the page; whether the page then hears of it, too, is a matter of luck
  return new Promise((res, rej) => add(() => run().then(f.told || rnd() < 0.7 ? res : () => {}, rej), f.after));
}
function database(device) {
  const real = mock.claude.use("db");
  const ref = (r) => ({id: r.id, path: r.path, get: () => call(device, false, () => r.get()), set: (d) => { const text = JSON.stringify(d); return call(device, true, () => r.set(JSON.parse(text))); }, delete: () => call(device, true, () => r.delete())});
  const query = (q) => ({where: (...a) => query(q.where(...a)), orderBy: (...a) => query(q.orderBy(...a)), limit: (n) => query(q.limit(n)), get: () => call(device, false, () => q.get()), doc: (id) => ref(q.doc(id))});
  return real.then((db) => ({doc: (p) => ref(db.doc(p)), collection: (p) => query(db.collection(p))}));
}

async function open(device) {
  timers = timers.filter((t) => t.owner !== device || !device);
  const box = (store) => ({getItem: (k) => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; }, key: (i) => Object.keys(store)[i] ?? null, get length() { return Object.keys(store).length; }});
  const win = vm.createContext({
    console: Object.assign({}, console, {error: (...a) => errors.push(device.name + ": " + a.map((x) => (x && x.stack) || String(x)).join(" ")), log() {}, warn() {}, info() {}}),
    setTimeout: (fn, ms, ...a) => add(fn, ms, a, device), clearTimeout: (id) => { timers = timers.filter((t) => t.id !== id); },
    queueMicrotask, structuredClone, URL, crypto: {getRandomValues: (a) => { for (let i = 0; i < a.length; i++) a[i] = Math.floor(rnd() * 2 ** 32); return a; }},
    localStorage: box(device.storage), sessionStorage: box({}), innerWidth: 390, innerHeight: 844,
    matchMedia: (q) => ({media: q, matches: false, addEventListener() {}, removeEventListener() {}}),
    _now: () => now, _lost: (k) => mark(k, "lost"), _stands: (k) => mark(k, "stands"), _page: JSON.stringify(spec.page),
  });
  win.window = win.self = win.top = win.parent = win;
  vm.runInContext(`{ const Real = Date, now = _now; globalThis.Date = class Date extends Real { constructor(...a) { if (a.length) super(...a); else super(now()); } static now() { return now(); } };
    const doc = _page; globalThis.fetch = async (u) => u === "data/page.json" ? {ok: true, status: 200, json: async () => JSON.parse(doc)} : {ok: false, status: 404, json: async () => null}; }`, win);
  vm.runInContext(own("folio_dom.js"), win);
  win._hooks = {task: (fn) => add(fn, 0, [], device), error: (e) => errors.push(String(e && e.stack || e)), open() {}, reload() {}, hash: "#cards", hiddenBy: () => false};
  win._html = html;
  const doc = vm.runInContext("installDom(globalThis, _html, _hooks)", win);
  win.navigator = {get onLine() { return !device.offline; }, language: "en-GB"};
  const db = database(device);
  win.claude = {use: async (name) => name === "db" ? db : null};
  doc._ready = "loading";
  for (const s of doc.querySelectorAll("script")) { const src = s.getAttribute("src"); vm.runInContext(src ? source(src) : s.textContent, win, {filename: src || "inline"}); }
  doc._ready = "interactive"; doc.dispatchEvent(new win.Event("DOMContentLoaded", {bubbles: true})); doc._ready = "complete";
  Object.assign(device, {win, doc});
  await breathe();
}
function mark(k, what) { const e = given.find((x) => x.k === k); if (e) e[what] = true; else notes.push([k, what]); }
const el = (d, id) => d.doc.getElementById(id);
const can = (d, id) => { const e = el(d, id); return !!e && d.win._dom.visible(e) && !e.disabled; };
const shared = {}, devices = ["A", "B"].map((name) => ({name, storage: spec.tabs ? shared : {}, offline: false}));
const waits = (d) => Object.keys(d.storage).filter((k) => k.startsWith("cme-rating-") && !k.startsWith("cme-rating-u-"));

async function act(d, verb, x) {
  if (verb === "wait") return pass(x);
  if (verb === "faults") { script.push(...[].concat(x)); return; }
  if (verb === "offline" || verb === "online") { if (d.offline === (verb === "offline")) return; d.offline = verb === "offline"; d.win.dispatchEvent(new d.win.Event(verb)); return breathe(); }
  if (verb === "close") return open(d);
  if (verb === "undo") {
    if (!can(d, "c-rate-undo")) return;
    const last = given.filter((e) => e.device === d.name).pop();
    el(d, "c-rate-undo").click(); await breathe();
    if (!can(d, "c-rate-undo")) last.undone = true;
    return;
  }
  if (verb === "rate") {
    const again = d.doc.querySelector("#cards-root .fail button");
    if (again) { again.click(); await pass(6000); }          // the deck could not be read: "Try again"
    if (can(d, "c-show-answer")) { el(d, "c-show-answer").click(); await breathe(); }
    if (!can(d, "c-rate-" + x)) return;
    const had = new Set(waits(d));
    el(d, "c-rate-" + x).click();
    for (const k of waits(d)) if (!had.has(k)) { const e = JSON.parse(d.storage[k]); given.push({k: e.k, id: e.id, g: e.g, day: e.day, device: d.name}); }
    return breathe();
  }
  throw new Error("no such step: " + verb);
}

(async () => {
  for (const d of devices) await open(d);
  await pass(faults ? 15000 : 2000);
  for (const [name, verb, x] of spec.script || []) await act(devices.find((d) => d.name === name), verb, x);
  for (let i = 0; i < (spec.steps || 0); i++) {
    const d = pick(devices), r = rnd();
    if (r < 0.55) await act(d, "rate", 1 + Math.floor(rnd() * 4));
    else if (r < 0.65) await act(d, "undo");
    else if (r < 0.90) await act(d, "wait", Math.floor(rnd() * rnd() * 40000));
    else if (r < 0.94) await act(d, d.offline ? "online" : "offline");
    else await act(d, "close");
  }
  faults = 0; script = [];
  for (const d of devices) await act(d, "online");
  await pass(200000);                                  // what is under way lands, what waits is tried again
  if (spec.reopen !== false) for (let i = 0; i < 2; i++) for (const d of devices) { await open(d); await pass(20000); }
  const left = devices.flatMap((d) => waits(d).map((k) => JSON.parse(d.storage[k])).filter((e) => !e.landed).map((e) => e.k));
  process.stdout.write(JSON.stringify({db: mock.docs, given, errors, notes, left, st: Object.fromEntries(devices.flatMap((d) => Object.entries(d.storage).map(([k, v]) => [d.name + k, JSON.parse(v)]))), seen: devices.map((d) => d.win._dom.seenText(d.doc.body))}), () => process.exit(0));
})().catch((e) => { console.error((e && e.stack) || e); process.exit(1); });
