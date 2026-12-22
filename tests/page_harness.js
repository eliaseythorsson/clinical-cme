// Renders templates/page.html's script against a stub DOM and a folder that stands for the
// learner's store, and prints what happened as JSON:
//   {text: <all rendered text and HTML>, ids: {<element id>: <its text/HTML>}, styles, hidden,
//    fetched: [<every path the page asked for>], saved: [<downloads the page made>]}
//    db: [<every document the page wrote to its database, as {path, data}>], db_docs: {<path>: <its document at the end>},
//    storage: <the browser storage (localStorage) as the page left it, or null without one>}
// Usage: node page_harness.js <page.html> <store folder> [--downloads] [--db [file]] [--storage file | --no-storage] [--set id=text,…] [--toggle id,id,…] [--click id,id,…]
// --downloads: the page is given the downloads capability (its Export button);
// --db: the page is given its database (where it keeps cme/prefs); with a JSON file, that is
//   the cme/prefs document it finds there;
// --db-done <file>: with --db, the cme/library-done document (the library's done marks) found there;
// --storage: the JSON file holds what the browser storage has when the page loads ({key: text});
//   --no-storage: the browser refuses storage (every use throws);
// --click: after the page has loaded, click these elements in turn (an element the page made
//   and gave an id counts);
// --toggle: after the page has loaded and before the clicks, flip these checkboxes (a switch) in
//   turn, firing their change handlers, as a learner's tap does;
// --set: before a click on an element <name>-save, the input <name>-input is given this text
//   (--set lvl=…), as if the learner had typed it. The text is URI-encoded.
// --play <file>: after the clicks, the steps of this JSON list in turn: {"click": [id, …]} (at once,
//   none waiting for another), {"set": id, "value": text} (with its input event), {"put": path, "data":
//   doc} (another device's document), {"db": "down"|"up"}, {"files": "down"|"error"|"up"} (no
//   connection; the server answers 503),
//   {"hang": "set"|null} (a write never answered), {"cached": docs|null} (documents read from the
//   copy this device kept), {"key": "ArrowDown", "on": id},
//   {"damage": <part of a path>} (that file is no JSON), {"child": [list, n]} (its nth row clicked),
//   {"open": [list, id]} (that note stands open),
//   {"slow": <part of a path>, "ms": n} (that file comes late), {"wait": ms}. With it the database
//   takes 20 ms to answer, and `focus` is the id of the element that holds the focus at the end.
const realTimeout = setTimeout;
// the page's limits of 10 s run out after 0.4 s here when the steps make a call hang
if (process.argv.includes("--play") && fsHas("hang")) globalThis.setTimeout = (fn, ms, ...a) => realTimeout(fn, ms >= 10000 ? 400 : ms, ...a);
function fsHas(word){ return require("fs").readFileSync(process.argv[process.argv.indexOf("--play") + 1], "utf8").includes(`"${word}"`); }
const fs = require("fs");
const path = require("path");
const [pagePath, storeDir, ...opts] = process.argv.slice(2);
const html = fs.readFileSync(pagePath, "utf8");
const scripts = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const withDownloads = opts.includes("--downloads");
const optValue = (name) => opts.includes(name) ? (opts[opts.indexOf(name) + 1] || "") : "";
const clicks = optValue("--click").split(",").filter(Boolean);
const toggles = optValue("--toggle").split(",").filter(Boolean);
const typed = Object.fromEntries(optValue("--set").split(",").filter(Boolean).map(x => [x.split("=")[0], decodeURIComponent(x.split("=").slice(1).join("="))]));
const withDb = opts.includes("--db");
const dbFile = withDb && optValue("--db") && !optValue("--db").startsWith("--") ? optValue("--db") : null;
// one document per path: cme/prefs from --db <file>, cme/library-done from --db-done <file>
const dbDocs = {};
if (dbFile) dbDocs["cme/prefs"] = JSON.parse(fs.readFileSync(dbFile, "utf8"));
if (optValue("--db-done")) dbDocs["cme/library-done"] = JSON.parse(fs.readFileSync(optValue("--db-done"), "utf8"));
const dbWrites = [];
const play = optValue("--play") ? JSON.parse(fs.readFileSync(optValue("--play"), "utf8")) : null;
let damaged = null, noteOpen = null, hung = null, cached = null, dbDown = false, filesDown = false, slow = null;
const answer = async () => { if (play) await new Promise(r => setTimeout(r, 20)); if (dbDown) throw new Error("offline"); };
const db = {doc: (p) => ({
  // the document as it is when asked for, whatever is written before the answer comes
  get: async () => {
    if (cached) { const c = cached[p]; return {exists: c != null, data: () => c, metadata: {fromCache: true}}; }
    const d = dbDocs[p]; await answer(); return {exists: d != null, data: () => d}; },
  set: async (data) => { if (hung === "set") return new Promise(() => {}); await answer(); dbDocs[p] = JSON.parse(JSON.stringify(data)); dbWrites.push({path: p, data: dbDocs[p]}); },
})};

// elements the markup hides from the start (<… id="x" … hidden>)
const hiddenAtStart = new Set([...html.matchAll(/<[a-z][^>]*\bid="([^"]+)"[^>]*>/g)].filter(m => /\shidden[\s>=]/.test(m[0])).map(m => m[1]));
const all = [];
function el(id) {
  const store = {id: id || "", textContent: "", innerHTML: "", children: [], hidden: hiddenAtStart.has(id), dataset: {}, style: {}, value: "", _on: {}};
  all.push(store);
  const noop = () => undefined;
  return new Proxy(store, {
    get(t, k) {
      if (k in t) return t[k];
      if (k === "appendChild" || k === "insertBefore") return (c) => { t.children.push(c); return c; };
      if (k === "addEventListener") return (ev, fn) => { (t._on[ev] = t._on[ev] || []).push(fn); };
      if (k === "focus") return () => { document.activeElement = byId[t.id]; };
      if (k === "querySelector" || k === "closest") return () => el();
      if (k === "querySelectorAll") return (q) => q === "details[open]" && noteOpen && noteOpen[0] === t.id ? [{id: noteOpen[1]}] : [];
      if (k === "classList") return {add: noop, remove: noop, toggle: () => false, contains: () => false};
      if (k === "getAttribute") return () => null;
      if (typeof k === "symbol") return undefined;
      return noop;
    },
    set(t, k, v, proxy) { t[k] = v; if (k === "id" && v) byId[v] = proxy; return true; },
  });
}
const byId = {};
const document = {
  getElementById: (id) => byId[id] || (byId[id] = el(id)),
  createElement: () => el(),
  querySelector: () => el(),
  querySelectorAll: () => [],
  addEventListener: () => undefined,
};
const fetched = [], saved = [];
const fetch = async (url) => {
  const rel = decodeURIComponent(String(url).split("?")[0]);
  fetched.push(rel);
  if (slow && rel.includes(slow.slow)) await new Promise(r => setTimeout(r, slow.ms));
  if (filesDown === "error") return {ok: false, status: 503, json: async () => { throw new Error("503"); }};
  if (filesDown) throw new TypeError("Failed to fetch");
  const file = path.join(storeDir, ...rel.split("/"));
  if (!rel.startsWith("data/") || rel.includes("..") || !fs.existsSync(file))
    return {ok: false, status: 404, json: async () => { throw new Error("404"); }, text: async () => ""};
  const body = damaged && rel.includes(damaged) ? '{"id": ' : fs.readFileSync(file, "utf8");
  return {ok: true, status: 200, json: async () => JSON.parse(body), text: async () => body};
};
const claude = (withDownloads || withDb) ? {use: async (what) =>
  what === "downloads" && withDownloads ? {save: async (x) => { saved.push(x); }} : what === "db" && withDb ? db : null} : undefined;
const stored = opts.includes("--storage") ? JSON.parse(fs.readFileSync(optValue("--storage"), "utf8")) : {};
const refuse = () => { throw new Error("storage is not available"); };
const localStorage = opts.includes("--no-storage") ? {getItem: refuse, setItem: refuse, removeItem: refuse}
  : {getItem: (k) => k in stored ? stored[k] : null, setItem: (k, v) => { stored[k] = String(v); }, removeItem: (k) => { delete stored[k]; }};
const window = {document, fetch, claude, localStorage, addEventListener: () => undefined, matchMedia: () => ({matches: false, addEventListener: () => undefined}),
  // a library the page carries (marked) sets itself on the global object, which a browser's window is
  get marked() { return globalThis.marked; }};
const location = {hash: ""};
const requestAnimationFrame = (f) => f();
const nav = {};
const run = new Function("window", "document", "fetch", "location", "requestAnimationFrame", "history", "navigator", "claude",
  scripts.join("\n;\n"));
run(window, document, fetch, location, requestAnimationFrame, {replaceState: () => undefined}, nav, claude);

// --first <text>: typed into the search before the page's file has come
if (optValue("--first")) { byId.q.value = optValue("--first"); for (const fn of byId.q._on.input || []) fn({}); }
// the rows of a list now: this stub keeps those it had before
const play_rows = (id) => JSON.parse(fs.readFileSync(path.join(storeDir, "data", "page.json"), "utf8"))[id === "r-list" ? "reviews" : "sessions"].length;
const wait = (ms) => new Promise((res) => realTimeout(res, ms));
(async () => {
  await wait(200);
  const loaded = fetched.slice();
  for (const id of toggles) {
    const e = byId[id];
    if (!e || e.disabled) continue;           // a disabled switch cannot be tapped
    e.checked = !e.checked;
    for (const fn of (e._on || {}).change || []) await fn({});
  }
  for (const id of clicks) {
    const name = id.replace(/-save$/, "");
    if (id.endsWith("-save") && name in typed) document.getElementById(name + "-input").value = typed[name];
    for (const fn of ((byId[id] || {})._on || {}).click || []) await fn({});
    await wait(50);
  }
  for (const a of play || []) {
    if ("online" in a) nav.onLine = a.online;
    else if ("hang" in a) hung = a.hang;
    else if (a.damage) damaged = a.damage;
    else if (a.open) noteOpen = a.open;
    else if (a.child) for (const fn of byId[a.child[0]].children.slice(-play_rows(a.child[0]))[a.child[1]]._on.click || []) fn({});
    else if ("cached" in a) cached = a.cached;
    else if (a.key) for (const fn of ((byId[a.on] || {})._on || {}).keydown || []) fn({key: a.key, preventDefault(){}});
    else if (a.click) for (const id of a.click) for (const fn of ((byId[id] || {})._on || {}).click || []) fn({});
    else if (a.set) { document.getElementById(a.set).value = a.value; for (const fn of byId[a.set]._on.input || []) fn({}); }
    else if (a.put) dbDocs[a.put] = a.data;
    else if (a.db) dbDown = a.db === "down";
    else if (a.files) filesDown = a.files === "up" ? false : a.files;
    else if (a.slow) slow = a;
    await wait(a.wait || 10);
  }
  if (play) await wait(300);
  const ids = {}, styles = {}, hidden = {};
  for (const [id, e] of Object.entries(byId)) {
    ids[id] = String(e.textContent || "") + String(e.innerHTML || "");
    hidden[id] = !!e.hidden;
    if (Object.keys(e.style).length) styles[id] = e.style;
  }
  const tab = Object.fromEntries(Object.entries(byId).filter(([, e]) => typeof e.tabIndex === "number").map(([id, e]) => [id, e.tabIndex]));
  const text = all.map(e => String(e.textContent || "") + "\n" + String(e.innerHTML || "")).join("\n");
  process.stdout.write(JSON.stringify({text, tab, ids, styles, hidden, fetched, fetched_on_load: loaded, saved, focus: (document.activeElement || {}).id || "", db: dbWrites, db_docs: dbDocs,
    storage: opts.includes("--no-storage") ? null : stored}));
  process.exit(0);
})();
