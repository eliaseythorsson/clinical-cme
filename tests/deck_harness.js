// Runs templates/deck.html's scripts under node for tests/test_deck.py (issue #104).
//
//   node deck_harness.js <deck.html> core <snippet.js>
//     The FSRS and DeckCore scripts alone; the snippet is evaluated with them in scope and its
//     value printed as JSON.
//   node deck_harness.js <deck.html> page <spec.json>
//     The whole page against a stub DOM, a database held in memory and the round files of a
//     folder. spec: {db: {<path>: <doc>} | null (no database), files: <folder> | null,
//     today: "YYYY-MM-DD", actions: ["show-answer", "rate-3", …] (element ids clicked in turn),
//     downloads: true (the runtime offers downloads) or an error code
//     its saves reject with, or "waits": a save stays open until the action {answer: true} (saved)
//     or {answer: false} (refused)), fail: {<path>: <n>} (the first n writes of it fail)}.
//     An action {stop: true} prints the page as it stands, no timer run. An action {key: <key>, tag: <TAG>} is a key pressed on an element of that kind; the target
//     answers closest() for a list of tag names. An action may also be
//     {set: <id>, value: <v>} (a field set, then "change"), or {click: <id>, data_id: <v>}
//     (a click on a child carrying data-id, as the retired list's Bring back; with data_act, a
//     child carrying data-act too, as the Figures view's buttons), {paste: <picture>} (a paste
//     event whose clipboard holds the picture; {paste: null}, nothing), or {file: <id>, picture}
//     (the file picker <id> given the picture, then "change"). A picture is {w, h, type, size};
//     spec.jpeg {<quality>: <data URL>, default: <data URL>} is what the stub canvas's
//     toDataURL("image/jpeg", quality) gives back (#207).
//     {wait: <ms>} lets time pass, {type: <id>, value: <v>} types into a field ("input"), {tick:
//     <id>} ticks a box, {visibility: "hidden"|"visible"} leaves the page and comes back to it, and {put: <path>, data: <doc>} is another writer's document (#757);
//     {cached: <docs>|null}: from then on a document is read from the copy this device kept (the
//     runtime's metadata.fromCache); {hang: "get"|"set"|"answer"|null}: a read or a write is never
//     answered ("answer": the write lands all the same); {late: true}: the limits of 10 s run out;
//     {late: <ms>}: those of that length do. {online: true}: the device says that it is online.
//     spec.hangs [<path>…]: writes of these are never answered; spec.ownerLate: isOwner() waits for the
//     action {lists: "answer"}, as spec.listHangs makes the lists do.
//     spec.meanwhile {<path>: {<path>: <doc>}}: another device's documents, there just before this page
//     first writes <path>. spec.copy: true: every read is from the copy kept on the device.
//     {unreadable: <path>} makes every read of that document fail from then on; {key: "3", ctrl|meta|alt: true}
//     is a key with a modifier. A click moves the focus to the button, as focus() does; `focus` is the
//     id of the element that holds it at the end ("" when it has been hidden since: the page's top).
//     owner: true|false is what the runtime's user.isOwner() says (left out: no such capability).
//     Prints {ids: {<id>: {text, html, hidden, href, value, disabled, src}}, db: {<path>: <doc>},
//     writes: [path…], fetched: [path…], saved: [{filename, data}…]} (data as
//     {base64} when the page saved bytes).
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const [pagePath, mode, arg] = process.argv.slice(2);
const html = fs.readFileSync(pagePath, "utf8");
// the page's logic scripts, in the order the page runs them (#107 added deck-comforts)
const CORE = ["fsrs", "deck-core", "deck-comforts", "deck-figures", "deck-signing"];
// The day's cards come shuffled (DeckCore's `place`). A test that is not about the order gets them as they
// were written and fell due: every place is 0 here, unless CME_SHUFFLE is set (tests/test_card_order.py).
const unshuffled = (text) => process.env.CME_SHUFFLE ? text : text.split("return (h ^ h >>> 16) >>> 0;").join("return 0;");
const script = (id) => {
  const m = html.match(new RegExp(`<script id="${id}">([\\s\\S]*?)</script>`));
  if (!m) throw new Error("no script " + id);
  return unshuffled(m[1]);
};
if (/<script[^>]*\bsrc=/i.test(html)) throw new Error("the deck loads a script from elsewhere");

if (mode === "core") {
  const ctx = vm.createContext({console, URL});
  vm.runInContext(CORE.map(script).join("\n") + "\nthis.FSRS = FSRS; this.DeckCore = DeckCore; this.DeckComforts = DeckComforts; this.DeckFigures = DeckFigures; this.DeckSigning = DeckSigning;", ctx);
  const out = vm.runInContext(fs.readFileSync(arg, "utf8"), ctx);
  process.stdout.write(JSON.stringify(out));
  process.exit(0);
}

const spec = JSON.parse(fs.readFileSync(arg, "utf8"));
const docs = spec.db ? JSON.parse(JSON.stringify(spec.db)) : null;
const unreadable = new Set();                     // the action {unreadable: <path>}
const reads = [];
let cached = null, hung = null;                   // the actions {cached: <docs>}, {hang: "get" | "set"}
const released = [];                             // spec.listHangs: lists wait for the action {lists: "answer"}
const never = () => new Promise(() => {});
const writes = [], fetched = [], saved = [];
const snap = (id, data) => ({id, exists: data != null, data: () => data == null ? undefined : JSON.parse(JSON.stringify(data))});
// a query as the runtime has it: where(field, ">", v), orderBy(field), limit(1–1000); at most
// 1000 documents come back whatever the limit
function query(p, f){
  return {
    where: (field, op, v) => { if (op !== ">") throw new Error("op " + op); return query(p, Object.assign({}, f, {after: [field, v]})); },
    orderBy: (field) => query(p, Object.assign({}, f, {order: field})),
    limit: (n) => { if (!(n >= 1 && n <= 1000)) throw new Error("limit " + n); return query(p, Object.assign({}, f, {limit: n})); },
    get: async () => {
      let ids = Object.keys(docs).filter(k => k.startsWith(p + "/") && k.split("/").length === p.split("/").length + 1);
      let list = ids.map(k => ({k, d: docs[k]}));
      if (f.after) list = list.filter(x => x.d[f.after[0]] > f.after[1]);
      const key = (x) => f.order ? x.d[f.order] : x.k;
      list.sort((a, b) => key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0);
      if (spec.listHangs) await new Promise(res => { released.push(res); });
      list = list.slice(0, Math.min(f.limit || 1000, 1000)).map(x => snap(x.k.split("/").pop(), x.d));
      return {metadata: {fromCache: !!spec.copy}, docs: list, size: list.length, empty: !list.length};
    },
  };
}
const db = docs && {
  collection: (p) => query(p, {}),
  doc: (p) => ({
    get: async () => { reads.push(p); if (hung === "get") return never(); if (spec.copy) return Object.assign(snap(p.split("/").pop(), docs[p]), {metadata: {fromCache: true}}); if (cached) return Object.assign(snap(p.split("/").pop(), cached[p]), {metadata: {fromCache: true}}); if (unreadable.has(p)) throw new Error("offline"); return snap(p.split("/").pop(), docs[p]); },
    set: async (data) => { if (spec.meanwhile && spec.meanwhile[p]) { Object.assign(docs, spec.meanwhile[p]); delete spec.meanwhile[p]; } if (hung === "set" || (spec.hangs || []).includes(p)) return never(); if (hung === "answer") { docs[p] = JSON.parse(JSON.stringify(data)); writes.push(p); return never(); } const at = p.split("/")[0] + "/*"; if (spec.fail && spec.fail[at] > 0) { spec.fail[at]--; throw new Error("offline"); } if (spec.fail && spec.fail[p] > 0) { spec.fail[p]--; throw new Error("offline"); } docs[p] = JSON.parse(JSON.stringify(data)); writes.push(p); },
    delete: async () => { if (spec.fail && spec.fail["delete " + p.split("/")[0]] > 0) { spec.fail["delete " + p.split("/")[0]]--; throw new Error("offline"); } delete docs[p]; writes.push("delete " + p); },
  }),
};

// stub DOM: elements by id, made on first use; markup-hidden elements start hidden
const hiddenAtStart = new Set([...html.matchAll(/<[a-z][^>]*\bid="([^"]+)"[^>]*>/g)].filter(m => /\shidden[\s>=]/.test(m[0])).map(m => m[1]));
const els = {};
function el(id){
  return els[id] || (els[id] = {id, textContent: "", innerHTML: "", className: "", hidden: hiddenAtStart.has(id), href: "",
    value: "", disabled: false, _attr: {}, src: "", files: null, click(){},
    focus(){ document.activeElement = this; }, contains(o){ return !!o && (o === this || within(this.id, o.id)); },
    setAttribute(k, v){ this._attr[k] = String(v); }, getAttribute(k){ return k in this._attr ? this._attr[k] : null; },
    _on: {}, addEventListener(ev, fn){ (this._on[ev] = this._on[ev] || []).push(fn); }});
}
const docListeners = {};
// is `inner` one of the buttons of the bar `outer` (a div that holds no other div)?
const within = (outer, inner) => { const m = html.match(new RegExp(`<div[^>]*\\bid="${outer}"[^>]*>([\\s\\S]*?)</div>`)); return !!m && m[1].includes(`id="${inner}"`); };
// #207: a canvas whose JPEG is the spec's (by quality), and pictures decoded to their size
const drawn = [];
const canvas = () => ({width: 0, height: 0, getContext: () => ({fillRect(){}, drawImage(p, x, y, w, h){ drawn.push([w, h]); }}),
  toDataURL: (type, q) => { const j = spec.jpeg || {}; return type === "image/jpeg" ? (j[String(q)] || j.default || "data:,") : "data:,"; }});
const createImageBitmap = async (b) => { if (!b || !b.w) throw new Error("not a picture"); return {width: b.w, height: b.h, close(){}}; };
const document = {getElementById: el, visibilityState: "visible", createElement: (t) => t === "canvas" ? canvas() : el("new-" + t),
  addEventListener: (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); }};

// timers: run only when the harness flushes them (the 10 s limit on loading never fires)
let timers = [], seq = 0;
const setTimeout_ = (fn, ms) => { const id = ++seq; timers.push({id, fn, ms: ms || 0}); return id; };
const clearTimeout_ = (id) => { timers = timers.filter(t => t.id !== id); };

// the learner's local date
const RealDate = Date;
const [y, mo, d] = spec.today.split("-").map(Number);
let waited = 0;                                   // ms the actions {wait: <ms>} let pass
class FakeDate extends RealDate { constructor(...a){ if (a.length) super(...a); else super(y, mo - 1, d, 12, 0, 0, waited); } }
FakeDate.UTC = RealDate.UTC; FakeDate.parse = RealDate.parse; FakeDate.now = () => new FakeDate().getTime();

async function fetch_(p){
  fetched.push(p);
  const file = spec.files ? path.join(spec.files, decodeURIComponent(p)) : null;
  if (!file || !fs.existsSync(file)) return {ok: false, status: 404, json: async () => { throw new Error("404"); }};
  const text = fs.readFileSync(file, "utf8");
  return {ok: true, status: 200, json: async () => JSON.parse(text)};
}
// downloads: true saves; a string is the error code every save rejects with (as the runtime's)
const waiting = [];
let stopped = false;
const downloads = {save: async (f) => {
  if (spec.downloads === "waits" && !(await new Promise(res => waiting.push(res)))) throw {code: "declined"};
  if (spec.downloads === "waits") { saved.push({filename: f.filename, data: f.data}); return {status: "saved"}; }
  if (typeof spec.downloads === "string") throw {code: spec.downloads, message: spec.downloads};
  // bytes (#208's ZIP) as {base64}
  const data = typeof f.data === "string" ? f.data : {base64: Buffer.from(f.data.buffer || f.data, f.data.byteOffset || 0, f.data.byteLength).toString("base64")};
  saved.push({filename: f.filename, data}); return {status: "saved"};
}};
const claude = {use: (name) => name === "db" && db ? Promise.resolve(db)
                 : name === "user" && spec.owner !== undefined ? Promise.resolve({isOwner: async () => { if (spec.ownerLate) await new Promise(res => { released.push(res); }); return spec.owner; }})
                 : name === "downloads" && spec.downloads ? Promise.resolve(downloads) : Promise.resolve(null)};
const ctx = vm.createContext({console, document, fetch: fetch_, setTimeout: setTimeout_, clearTimeout: clearTimeout_,
                              Date: FakeDate, JSON, Math, Promise, Map, Set, Number, String, Array, Object,
                              createImageBitmap, URL});
ctx.window = ctx; ctx.claude = claude;
if (spec.online !== undefined) ctx.navigator = {onLine: spec.online};

const settle = async () => { for (let i = 0; i < 50; i++) await new Promise(r => setImmediate(r)); };
(async () => {
  vm.runInContext(CORE.concat(["deck-ui"]).map(script).join("\n"), ctx);
  await settle();
  for (const a of spec.actions || []) {
    if (typeof a === "string") { el(a).focus(); for (const fn of el(a)._on.click || []) fn({target: el(a)}); }
    else if ("wait" in a) waited += a.wait;
    else if ("online" in a) ctx.navigator = {onLine: a.online};
    else if ("cached" in a) cached = a.cached;
    else if (a.lists) { spec.listHangs = false; for (const go of released.splice(0)) go(); }
    else if ("hang" in a) hung = a.hang;
    else if (a.late) { const now = (t) => t.ms === (a.late === true ? 10000 : a.late), due = timers.filter(now); timers = timers.filter(t => !now(t)); for (const t of due) t.fn(); }
    else if (a.unreadable) unreadable.add(a.unreadable);
    else if (a.put) docs[a.put] = a.data;             // #757: another writer (the nightly merge) meanwhile
    else if (a.type) { el(a.type).value = a.value; for (const fn of el(a.type)._on.input || []) fn({target: el(a.type)}); }
    else if (a.visibility) { document.visibilityState = a.visibility; for (const fn of docListeners.visibilitychange || []) fn(); }
    else if (a.tick) el(a.tick).checked = true;
    else if (a.stop) stopped = true;
    else if ("answer" in a) waiting.shift()(a.answer);
    else if (a.key) {
      const target = {tagName: a.tag, closest: (s) => s.split(",").includes(a.tag.toLowerCase()) ? target : null};
      for (const fn of docListeners.keydown || []) fn({key: a.key, ctrlKey: !!a.ctrl, metaKey: !!a.meta, altKey: !!a.alt, target, preventDefault(){}});
    }
    else if ("paste" in a) {
      const items = a.paste ? [{kind: "file", type: a.paste.type || "image/png", getAsFile: () => a.paste}] : [];
      for (const fn of docListeners.paste || []) fn({clipboardData: {items, files: []}, preventDefault(){}});
    }
    else if (a.file) { el(a.file).files = [a.picture]; for (const fn of el(a.file)._on.change || []) fn({target: el(a.file)}); }
    else if (a.set) { el(a.set).value = a.value; for (const fn of el(a.set)._on.change || []) fn({target: el(a.set)}); }
    else {
      const child = {getAttribute: (k) => k === "data-id" ? a.data_id : k === "data-act" && a.data_act !== undefined ? a.data_act : null};
      child.closest = () => child;
      for (const fn of el(a.click)._on.click || []) fn({target: a.data_id === undefined ? el(a.click) : child});
    }
    await settle();
  }
  // the summary written a moment after the last review
  while (!stopped && timers.some(t => t.ms < 10000)) {
    const due = timers.filter(t => t.ms < 10000); timers = timers.filter(t => t.ms >= 10000);
    for (const t of due) t.fn();
    await settle();
  }
  const ids = {};
  for (const [id, e] of Object.entries(els)) ids[id] = {text: e.textContent, html: e.innerHTML, hidden: e.hidden, href: e.href,
                                                      value: e.value, disabled: e.disabled, src: e.src};
  const held = document.activeElement, bar = held && ["bar-show", "bar-rate"].find(b => within(b, held.id));
  const focus = !held || held.hidden || (bar && el(bar).hidden) ? "" : held.id;
  process.stdout.write(JSON.stringify({ids, db: docs, writes, fetched, saved, drawn, focus, reads}));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
