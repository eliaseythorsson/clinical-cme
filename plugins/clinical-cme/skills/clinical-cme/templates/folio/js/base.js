// SPDX-License-Identifier: MIT
// Folio's ground: everything the views share, as window.Folio. No view is drawn here.
//
//   Folio.$ .esc .safeHref .webLink .httpsLink .md            text and links, safely
//   Folio.today .addDays .daysBetween .fmtDate .shortDate .longDate   days as "YYYY-MM-DD"
//   Folio.fmtScore .words .count .list                       numbers and lists in words
//   Folio.inTime .wait                                       time limits
//   Folio.files.json(path)                                   the page's own files
//   Folio.nameOf(id) .names()                               what a topic, sub-topic or area is called; never its code
//   Folio.titleOf(session, document)                       its title as shown
//   Folio.textOf .same                                     documents compared
//   Folio.db .capability .owner .downloads                   the runtime behind claude.use
//   Folio.local .theme .hot                                  this browser, the look, a new version of the page
//   Folio.on .emit                                           events: page, route, online, offline, day, visible, hidden,
//                                                          summary (deck/summary was written: its data), days (deck/days: its data)
//   Folio.ui.load .fail .confirm .row .chat                  parts of a view (class names: folio.css)
//   Folio.notice .say .chat                                  the notice line, a word to a screen reader, a chat link
//   Folio.view .router                                       views and addresses
//   Folio.state                                              what has been read so far
window.Folio = (function(){
  "use strict";
  const $ = (id) => document.getElementById(id);

  // ---- text and links -------------------------------------------------------------------------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  // Session text is written from answers and web sources: it is shown as Markdown, never as live
  // HTML. Raw HTML is shown as text, links go only to http(s) or mailto, and images show their
  // alt text (no picture is fetched from elsewhere).
  // "https://www.known.org@elsewhere.example": what stands before the @ is a user name and not the place, and a
  // backslash is read differently by different programs. Such an address is no link.
  const honest = (t) => /^https?:[\/\\]*[^\/?#]*[@\\]/i.test(t) ? "" : t;
  const safeHref = (u) => { const t = String(u || "").trim(); return /^(https?:|mailto:)/i.test(t) ? honest(t) : ""; };
  const webLink = (u) => /^https?:\/\//i.test(String(u || "")) ? honest(String(u)) : "";
  const httpsLink = (u) => /^https:\/\//i.test(String(u || "").trim()) ? honest(String(u).trim()) : "";
  let mdOpts = null, ranks = null;
  function mdReady(){                    // js/marked.js comes after this file
    if (mdOpts || !window.marked) return;
    try {
      const r = new window.marked.Renderer();
      r.html = (h) => esc(h);
      r.link = (href, title, text) => { const u = safeHref(href); return u ? `<a href="${esc(u)}"${title ? ` title="${esc(title)}"` : ""} target="_blank" rel="noopener noreferrer">${text}</a>` : text; };
      // a view has its one h1: a text's headings start a level lower and look as they did
      r.heading = (text, level) => { const n = Math.min(6, ranks ? ranks.of(level) : level + 1); return `<h${n} class="h${level}">${text}</h${n}>\n`; };
      r.image = (href, title, text) => esc(text || "");
      // a wide table scrolls inside itself, also by keyboard
      r.table = (head, body) => {
        const rows = (h) => h.split("</tr>").filter(x => x.includes("<tr")).map(x => x.split(/(?=<t[hd][ >])/).slice(1)), all = rows(body || ""), n = (rows(head)[0] || []).length;
        // a column of numbers stands to the right
        const nums = [...Array(n).keys()].filter(i => all.length && all.every(r_ => /^[\d\s.,/%–-]*$/.test((r_[i] || "").replace(/<[^>]*>/g, ""))) && all.some(r_ => /\d/.test((r_[i] || "").replace(/<[^>]*>/g, ""))));
        const put = (h) => { let i = -1; return nums.length ? h.replace(/<tr>|<(t[hd])(?=[ >])/g, (m, t) => { if (!t) { i = -1; return m; } i++; return nums.includes(i) ? m + ' class="num"' : m; }) : h; };
        return `<div class="scroll" role="region" aria-label="Table" tabindex="0"><table${n < 6 ? ' class="few"' : ""}>\n<thead>\n${put(head)}</thead>\n${body ? `<tbody>${put(body)}</tbody>` : ""}</table></div>\n`;
      };
      mdOpts = {mangle: false, headerIds: false, renderer: r};
    } catch (e) { mdOpts = null; }
  }
  // `under`: the level of the heading this text stands under. Its own headings then follow it with no level left out.
  // A circled number comes from another font, which draws it too large: folio.css, .circled.
  const md = (s, under) => {
    mdReady();
    const raw = '<pre class="raw">' + esc(s) + "</pre>";
    if (!mdOpts) return raw;
    try {
      const open = [];
      ranks = under ? {of: (l) => { while (open.length && open[open.length - 1] >= l) open.pop(); return under + open.push(l); }} : null;
      return window.marked.parse(String(s || ""), mdOpts).replace(/(<[^>]*>)|[\u2460-\u2473]/g, (m, tag) => tag || `<span class="circled">${m}</span>`);
    } catch (e) { return raw; } finally { ranks = null; }
  };

  // ---- days ---------------------------------------------------------------------------------------
  // A day is the text "YYYY-MM-DD". The CME day ends at 04:00 on the device's clock: before that, it is
  // still the evening before. By the clock's own hours, so a night when the clocks change is right too.
  const DAY_ENDS = 4;
  const pad = (n) => String(n).padStart(2, "0");
  const dayOf = (d) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  function today(at){
    const d = at ? new Date(at) : new Date();
    return dayOf(new Date(d.getFullYear(), d.getMonth(), d.getDate() - (d.getHours() < DAY_ENDS ? 1 : 0), 12));
  }
  // how long until the CME day ends, in ms
  function dayLeft(){
    const d = new Date(), end = new Date(d.getFullYear(), d.getMonth(), d.getDate() + (d.getHours() < DAY_ENDS ? 0 : 1), DAY_ENDS);
    return Math.max(1000, end - d);
  }
  const utc = (day) => { const [y, m, d] = String(day).split("-").map(Number); return Date.UTC(y, m - 1, d); };
  const addDays = (day, n) => new Date(utc(day) + n * 864e5).toISOString().slice(0, 10);
  const daysBetween = (from, to) => Math.round((utc(to) - utc(from)) / 864e5);

  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  // a day or a time as [year, month 0–11, day], or null
  function parts(v){
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v ?? "").trim());
    if (m) return +m[2] >= 1 && +m[2] <= 12 && +m[3] >= 1 && +m[3] <= 31 ? [+m[1], +m[2] - 1, +m[3]] : null;
    const d = v ? new Date(v) : null;
    return d && !isNaN(d) ? [d.getFullYear(), d.getMonth(), d.getDate()] : null;
  }
  const thisYear = () => +today().slice(0, 4);
  function date(v, long, year){
    if (!v) return "–";
    const p = parts(v);
    if (!p) return String(v);
    return p[2] + " " + (long ? MONTHS[p[1]] : MONTHS[p[1]].slice(0, 3)) + (year === true || year === undefined && p[0] !== thisYear() ? " " + p[0] : "");
  }
  const fmtDate = (v) => date(v, false, true);        // 21 Dec 2026
  const shortDate = (v) => date(v, false);            // 21 Dec; another year: 21 Dec 2025
  const longDate = (v) => date(v, true);              // 21 December; another year: 21 December 2025

  // ---- numbers and lists in words --------------------------------------------------------------------
  const fmtScore = (v, dp) => typeof v === "number" && isFinite(v) ? v.toFixed(dp ?? 1) : "–";
  const ONES = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
    "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"], TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];
  // 24 → "twenty-four"; from a hundred on, digits
  function words(n){
    if (!Number.isInteger(n) || n < 0) return String(n);
    if (n < 20) return ONES[n];
    if (n < 100) return TENS[Math.floor(n / 10)] + (n % 10 ? "-" + ONES[n % 10] : "");
    return n.toLocaleString("en-GB");
  }
  const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  // count(1, "card") → "one card"; count(0, "card") → "no cards"; count(2, "query", "queries")
  const count = (n, one, many) => words(n) + " " + (n === 1 ? one : many || one + "s");
  // ["a", "b", "c"] → "a, b and c"
  const list = (items) => items.length < 2 ? items.join("") : items.slice(0, -1).join(", ") + " and " + items[items.length - 1];

  // ---- time ----------------------------------------------------------------------------------------------
  const wait = (ms) => new Promise(res => setTimeout(res, ms));
  const LIMIT = 10000;                       // no call is waited for longer: one never answered would hold the page
  // The error says so (`late`) and holds the call itself (`call`): what was given up may still arrive.
  async function inTime(call, ms){
    let timer;
    const late = new Promise((res, rej) => { timer = setTimeout(() => rej(Object.assign(new Error("no answer"), {late: true, call: () => call})), ms || LIMIT); });
    try { return await Promise.race([call, late]); } finally { clearTimeout(timer); }
  }

  // ---- events ---------------------------------------------------------------------------------------------
  const heard = Object.create(null);
  // a script that comes after the page's file has been read, or after the first view was opened, hears of it
  // all the same
  function on(name, fn){
    (heard[name] = heard[name] || []).push(fn);
    const later = (what) => setTimeout(() => { if (!heard[name].includes(fn)) return; try { fn(what()); } catch (e) { console.error(e); } }, 0);
    if (name === "page" && pageRead) later(() => state.page);
    if (name === "route" && router.current) later(() => router.current);
    return () => { heard[name] = heard[name].filter(f => f !== fn); };
  }
  function emit(name, data){ for (const fn of (heard[name] || []).slice()) { try { fn(data); } catch (e) { console.error(e); } } }

  const state = {page: null, sessions: [], reviews: [], library: null, prefs: null, deckSummary: null, blueprint: null, owner: false,
    online: typeof navigator === "undefined" || navigator.onLine !== false};

  // The title of a session as it is shown: a capital first. The engine once cut a title at 90 signs, also inside a
  // word: such a one ends at a whole word here, and is shown in full where the session's document (`doc`) has it.
  function titleOf(s, doc){
    let t = String((s && s.title) || "").trim();
    if (/…$/.test(t)) {
      const stem = t.slice(0, -1).trim().toLowerCase(), d = doc || {};
      const full = [d.title, String(d.summary || "").split(/(?<=[.!?])\s/)[0]].map(x => String(x || "").trim()).find(x => x.length > stem.length && !/…$/.test(x) && x.toLowerCase().startsWith(stem));
      if (full) t = full;
      else if (t.length === 90 && /\s/.test(t)) t = t.replace(/[\s,;:(–—-]+\S*…$/, "…");
    }
    return /^\S*[A-Z]/.test(t) ? t : capital(t);                               // "pH 7.1" stays
  }

  // ---- names --------------------------------------------------------------------------------------------
  // A code (RENAL-02, RENAL-02b, RENAL) is never shown: its name is, from the page's file or, once names()
  // has read it, data/blueprint.json. "" when it is not known; then a view leaves the thing out.
  const sentence = (s) => String(s || "").replace(/\s*&\s*/g, " and ").replace(/(\s)([A-Z])(?=[a-z’']+(?:[\s,]|$))/g, (m, s_, c) => s_ + c.toLowerCase());
  function nameOf(id){
    const list = (v) => Array.isArray(v) ? v : [], find = (v) => list(v).find(x => x && x.id === id);
    for (const t of list(state.page && state.page.topics)) { if (!t) continue; if (t.id === id && t.label) return String(t.label); const u = find(t.subtopics); if (u && u.label) return String(u.label); }
    for (const a of list(state.blueprint && state.blueprint.areas)) {
      if (a.id === id) return sentence(a.name);
      for (const t of list(a.topics)) { if (t.id === id) return String(t.label || ""); const u = find(t.subtopics); if (u) return String(u.label || ""); }
    }
    return "";
  }
  // Reads the blueprint if one of these codes has no name yet; true when it came. Never throws.
  async function names(ids){
    if (state.blueprint || !ids.some(id => !nameOf(id))) return false;
    try { const d = await files.json("data/blueprint.json"); if (!d || !Array.isArray(d.areas)) return false; state.blueprint = d; return true; } catch (e) { return false; }
  }

  // ---- the page's own files -------------------------------------------------------------------------------
  // Throws: `.absent` for a file that is not there, `.damaged` for one that is there and is no JSON.
  const files = {
    async json(path){
      let r, begun = path === "data/page.json" ? window.folioPage : null;       // asked for in index.html already
      if (begun) window.folioPage = null;
      const ask = () => { const was = begun; begun = null; return inTime(was || fetch(path, {cache: "no-store"}), 30000); };
      try { r = await ask(); }
      catch (e) { await wait(800); r = await ask(); }                       // one more try after a failed connection
      if (!r.ok) throw Object.assign(new Error(path + " " + r.status), {absent: r.status === 404, status: r.status});
      try { return await inTime(r.json(), 30000); }
      catch (e) { throw e && e.name === "SyntaxError" ? Object.assign(e, {damaged: true}) : e; }
    },
  };

  // ---- the runtime (claude.use) ---------------------------------------------------------------------------
  // null when this view has none, or when nobody answers within the limit; one that answers later is
  // there at the next asking.
  const asked = Object.create(null);
  function capability(name, ms){
    if (!asked[name]) {
      asked[name] = Promise.resolve().then(() => window.claude && window.claude.use ? window.claude.use(name) : null)
        .catch(() => null).then(v => { if (!v) delete asked[name]; return v || null; });
    }
    return inTime(asked[name], ms).catch(() => null);
  }
  const downloads = () => capability("downloads");
  // whether whoever looks at the page owns it, by the runtime's word; not told: no
  async function owner(){
    try { const u = await capability("user"); state.owner = !!u && (await inTime(u.isOwner())) === true; } catch (e) { state.owner = false; }
    return state.owner;
  }

  // The page's database. get, change and set never work from a copy this device kept: that may be older
  // than what another device saved. Unless the device is online and the same read a moment later is
  // answered from the copy again: then this view answers so, and refusing would keep every change from
  // being saved (`copyOnly`, until a read is answered by the database).
  const isCopy = (snap) => !!(snap && snap.metadata && snap.metadata.fromCache);
  // confirmed by the database: no copy of this device, and no write of this page's own still on its way
  const isSure = (snap) => !isCopy(snap) && !(snap && snap.metadata && snap.metadata.hasPendingWrites);
  // the same document? The order of its fields and empty ones do not count
  const textOf = (v) => JSON.stringify(v, (k, x) => x && typeof x === "object" && !Array.isArray(x)
    ? Object.fromEntries(Object.keys(x).filter(n => x[n] !== null && x[n] !== undefined).sort().map(n => [n, x[n]])) : x);
  const same = (a, b) => !!a && !!b && textOf(a) === textOf(b);
  // One write, data null: the document goes. One that nobody answered in time may still land, over what was
  // saved after it: when it does, the newest is written again. {own: true}: whoever writes sees to that.
  const newest = Object.create(null);
  let writes = 0;
  async function write(path, data, o){
    const n = ++writes, ref = (await db.open()).doc(path);
    try {
      await inTime(data === null ? ref.delete() : ref.set(data));
      if (!newest[path] || newest[path].n < n) newest[path] = {n, data};
    } catch (e) {
      if (e && e.late && !(o && o.own)) e.call().then(() => again(path, n, data), () => {});
      throw e;
    }
  }
  async function again(path, n, stray){
    for (let i = 0; i < 5; i++) {
      const mine = newest[path];
      if (!mine || mine.n < n) return;
      try {
        await inTurn(path, async () => {
          const now = await db.sure(path);
          if (newest[path] === mine && (stray === null ? now === null && mine.data !== null : same(now, stray) && !same(mine.data, stray))) await write(path, mine.data);
        });
        return;
      } catch (e) { await wait(15000); }
    }
  }
  const db = {
    copyOnly: false,
    ready: (ms) => capability("db", ms),
    async open(){ const d = await db.ready(); if (!d) throw Object.assign(new Error("no database"), {nodb: true}); return d; },
    // what `ask` answers, from the database itself
    async fresh(ask, ms){
      let snap = await inTime(ask(), ms);
      if (isCopy(snap) && navigator.onLine !== true) throw Object.assign(new Error("offline"), {offline: true});
      if (isCopy(snap) && !db.copyOnly) { await wait(1500); snap = await inTime(ask(), ms); }
      db.copyOnly = isCopy(snap);
      return snap;
    },
    // the document as the database itself has it, or an error (`unconfirmed`) while that is not known
    async sure(path){
      const d = await db.open(), ask = () => inTime(d.doc(path).get());
      let s = await ask();
      if (!isSure(s) && navigator.onLine !== false) { await wait(1500); s = await ask(); }
      if (!isSure(s)) throw Object.assign(new Error("not confirmed"), {unconfirmed: true});
      return s && s.exists ? s.data() : null;
    },
    async get(path){ const d = await db.open(), s = await db.fresh(() => d.doc(path).get()); return s && s.exists ? s.data() : null; },
    // for showing only, never for writing from: {data, copy}
    async peek(path){ const d = await db.open(), s = await inTime(d.doc(path).get()); return {data: s && s.exists ? s.data() : null, copy: isCopy(s)}; },
    // All documents of a collection, in the order of their `id` field, in pages (a query gives at most
    // 1000). The array's `copy` says that some of it came from the copy this device kept. {key: another field
    // that every document has}; {ids: true}: each with the name it is stored under, as `_id`.
    async list(name, opts){
      const o = opts || {}, out = [], PAGE = 500, key = o.key || "id", d = await db.open();
      let after = null, op = key === "id" ? ">" : ">=";   // another field may stand in more than one document
      const had = new Set();
      out.copy = false;
      for (;;) {
        let q = d.collection(name).orderBy(key);
        if (after !== null) q = q.where(key, op, after);
        const ask = () => q.limit(PAGE).get();
        const snap = o.fresh ? await db.fresh(ask, o.ms) : await inTime(ask(), o.ms);
        if (!isSure(snap)) out.copy = true;
        const docs = snap && snap.docs ? snap.docs : [];
        for (const x of docs) { const v = x.data(); if (had.has(x.id)) continue; had.add(x.id); if (v && typeof v === "object") out.push(o.ids ? Object.assign({}, v, {_id: x.id}) : v); }
        if (docs.length < PAGE) return out;
        const last = docs[docs.length - 1].data();
        if (!last || typeof last[key] !== "string" || last[key] === after && op === ">") return out;
        op = key === "id" || last[key] === after ? ">" : ">=";    // a whole page of one value: on past it
        after = last[key];
      }
    },
    set: (path, data, o) => inTurn(path, () => write(path, data, o)),
    del: (path) => inTurn(path, () => write(path, null)),
    // Read, change, write, in one turn: `make(now)` gets the document as the database has it (null: none)
    // and gives the whole new one; undefined writes nothing. Resolves to what is stored then.
    // {sure: true}: only from a confirmed reading.
    change: (path, make, o) => inTurn(path, async () => {
      const now = o && o.sure ? await db.sure(path) : await db.get(path);
      const next = await make(now);
      if (next === undefined) return now;
      await write(path, next);
      return next;
    }),
  };
  // one write at a time per document, in the order asked
  const turns = Object.create(null);
  function inTurn(path, run){
    const mine = (turns[path] || Promise.resolve()).then(run), quiet = mine.catch(() => {});
    turns[path] = quiet;
    quiet.then(() => { if (turns[path] === quiet) delete turns[path]; });
    return mine;
  }

  // ---- this browser ------------------------------------------------------------------------------------------
  // Its storage, for conveniences and second copies only: it may be missing, refuse or be emptied.
  const local = {
    get(key){ try { const t = window.localStorage.getItem(key); return t === null ? null : JSON.parse(t); } catch (e) { return null; } },
    set(key, value){ try { window.localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; } },
    del(key){ try { window.localStorage.removeItem(key); } catch (e) { /* nothing kept here */ } },
  };
  // "device" (follow the host or the device), "day" or "night"
  const theme = {
    get(){ const v = local.get("cme-look"); return v === "day" || v === "night" ? v : "device"; },
    set(v){
      if (v === "day" || v === "night") local.set("cme-look", v); else { local.del("cme-look"); v = ""; }
      if (v) document.documentElement.setAttribute("data-look", v); else document.documentElement.removeAttribute("data-look");
      theme.bar();
    },
    // is it night on the page now?
    night(){
      const e = document.documentElement, look = e.getAttribute("data-look"), host = e.getAttribute("data-theme");
      return look ? look === "night" : host ? host === "dark" : !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    },
    // the browser's own bar follows
    bar(){
      const e = document.documentElement, fixed = e.getAttribute("data-look") || e.getAttribute("data-theme");
      document.querySelectorAll('meta[name="theme-color"]').forEach(m => {
        const dark = fixed ? theme.night() : /dark/.test(m.getAttribute("media") || "");
        m.setAttribute("content", dark ? "#171b1a" : "#ffffff");
      });
    },
  };

  // What is typed or waiting lives on when a new version of the page replaces this one: a view gives a
  // name, how to take its state (plain JSON; undefined: nothing) and how to put it back.
  const kept = Object.create(null);
  let carried = {};
  const hot = {
    keep(key, get, put){
      kept[key] = {get, put};
      if (key in carried) { const v = carried[key]; delete carried[key]; giveBack(key, v); }
    },
    snapshot(){
      const out = Object.assign({}, carried);           // what no view has asked for yet goes on to the next version
      for (const k of Object.keys(kept)) { try { const v = kept[k].get(); if (v !== undefined) out[k] = v; } catch (e) { console.error(e); } }
      return out;
    },
    start(){
      const h = window.claude && window.claude.hot;
      if (!h) return;
      try { if (h.snapshot) h.snapshot(hot.snapshot); } catch (e) { /* no such runtime */ }
      const take = (data) => { for (const k of Object.keys(data && typeof data === "object" ? data : {})) { if (kept[k]) giveBack(k, data[k]); else carried[k] = data[k]; } };
      try { if (h.ready) h.ready(take); else take(h.data); } catch (e) { /* no such runtime */ }
    },
  };
  function giveBack(key, v){ try { kept[key].put(v); } catch (e) { console.error(e); } }

  // ---- messages --------------------------------------------------------------------------------------------------
  // a word to a screen reader, seen by nobody else
  function say(text){ const p = $("say"); if (p) { p.textContent = ""; setTimeout(() => { p.textContent = text; }, 50); } }

  // One quiet line under the header: the newest error, else the newest information.
  const notices = [];
  function paintNotice(){
    const pick = (kind) => notices.filter(n => n.kind === kind).pop() || null;
    const err = pick("error"), info = err ? null : pick("info");
    [["notice", info], ["notice-error", err]].forEach(([id, n]) => {
      const box = $(id);
      if (!box || box._shown === n) return;                          // said once
      box._shown = n;
      box.innerHTML = n ? `<span>${esc(n.text)}</span>${n.action ? `<button class="link" type="button" id="${id}-act">${esc(n.action.label)}</button>` : ""}` : "";
      if (n && n.action) $(id + "-act").addEventListener("click", () => n.action.run());
    });
  }
  function notice(text, opts){
    const o = opts || {}, n = {text: String(text), kind: o.kind === "error" ? "error" : "info", action: o.action || null, key: o.key || "page"};
    const at = notices.findIndex(x => x.key === n.key);
    if (at >= 0 && notices[at].text === n.text && notices[at].kind === n.kind && !n.action && !notices[at].action) return;
    if (at >= 0) notices.splice(at, 1);
    notices.push(n);
    paintNotice();
  }
  notice.clear = (key) => {
    const at = notices.findIndex(x => x.key === (key || "page"));
    if (at >= 0) { notices.splice(at, 1); paintNotice(); }
  };

  // ---- a request for a chat ------------------------------------------------------------------------------------------
  async function copyText(text){
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { return false; }
  }
  // The Claude app on an iPhone or iPad hands a link to a chat to Safari and does nothing with claude:// (tried
  // 2026-12-23), so there the request is copied, to be pasted into a new chat in the app.
  const apple = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const chat = (request) => ({href: "https://claude.ai/new?q=" + encodeURIComponent(request), copy: () => copyText(request)});
  // Any button with data-copy copies that text and says so on itself for two seconds (with
  // data-next: what to do next, for six); where the clipboard
  // refuses, the text is shown under it, selected.
  async function copyButton(b){
    const text = b.getAttribute("data-copy"), label = b._label || (b._label = b.textContent);
    if (await copyText(text)) {
      const next = b.getAttribute("data-next");
      b.textContent = next || "Copied"; say(b.textContent);
      clearTimeout(b._back); b._back = setTimeout(() => { b.textContent = label; }, next ? 6000 : 2000);
      return;
    }
    const after = b.closest(".actions") || b, box = after.nextElementSibling && after.nextElementSibling.classList.contains("request")
      ? after.nextElementSibling : after.insertAdjacentElement("afterend", document.createElement("p"));
    box.className = "request"; box.textContent = text;
    try { const r = document.createRange(), sel = window.getSelection(); r.selectNodeContents(box); sel.removeAllRanges(); sel.addRange(r); } catch (e) { /* it can be selected by hand */ }
    say("Copying was refused. The request is shown, ready to copy by hand.");
  }

  // ---- parts of a view --------------------------------------------------------------------------------------------------
  const attrs = (o) => Object.keys(o || {}).filter(k => o[k] !== null && o[k] !== undefined && o[k] !== false).map(k => ` ${k}="${esc(o[k] === true ? "" : o[k])}"`).join("");
  const ui = {
    // One row of a list, as an <li>. {href | button: true, id, attrs: {…}, date, title, sub, num, right, cls,
    // dot: the words of its dot}; texts are escaped here (titleHTML, subHTML, rightHTML are not).
    row(o){
      const tag = o.href ? "a" : o.button ? "button" : "div";
      const cls = "row" + (o.date !== undefined ? " dated" : "") + (o.cls ? " " + o.cls : "");
      const more = Object.assign({id: o.id, href: o.href, type: o.button && !o.href ? "button" : null}, o.attrs);
      const sub = o.subHTML || (o.sub ? esc(o.sub) : ""), right = o.rightHTML || (o.right !== undefined && o.right !== null ? esc(o.right) : "");
      return `<li><${tag} class="${cls}"${attrs(more)}>` + (o.date !== undefined ? `<span class="date">${esc(o.date)}</span> ` : "")
        + `<span class="body"><span class="title">${o.titleHTML || esc(o.title)}${o.dot ? " " + ui.dot(o.dot) : ""}</span>${sub ? ` <span class="sub">${sub}</span>` : ""}</span>`
        + (o.num !== undefined && o.num !== null ? ` <span class="num">${esc(o.num)}</span>` : right ? ` <span class="right">${right}</span>` : "") + `</${tag}></li>`;
    },
    dot: (text) => `<span class="dot" role="img" aria-label="${esc(text)}"><span class="tip" aria-hidden="true">${esc(text)}</span></span>`,
    // The link that opens a chat with the request written, and the button that copies it, side by side.
    // {label, primary: true for the filled button, also: more HTML at the end}. On an iPhone or iPad the first copies.
    chat(request, o){
      const x = o || {};
      if (apple()) return `<div class="actions"><button class="${x.primary ? "go" : "link"}" type="button" data-copy="${esc(request)}" data-next="Copied. Paste it into a new chat.">${esc(x.label || "Open in a chat")}</button>`
        + `<a class="link${x.primary ? "" : " quiet"}" href="${esc(chat(request).href)}" target="_blank" rel="noopener noreferrer">Open in the browser</a>${x.also || ""}</div>`;
      return `<div class="actions"><a class="${x.primary ? "go" : "link"}" href="${esc(chat(request).href)}" target="_blank" rel="noopener noreferrer">${esc(x.label || "Open in a chat")}</a>`
        + `<button class="link${x.primary ? "" : " quiet"}" type="button" data-copy="${esc(request)}">Copy the request</button>${x.also || ""}</div>`;
    },
    waiting: (text) => `<div class="wait" role="status"><p>${esc(text)}</p><svg aria-hidden="true" viewBox="0 0 342 4" fill="none" stroke-linecap="round"><path class="slow" pathLength="1" d="M2 2H120" stroke="var(--acc)" stroke-width="2"></path></svg></div>`,
    // what could not be done, with the way to try again; `h` makes it the view's heading
    fail(root, o){
      root.innerHTML = `<div class="fail" role="alert"><${o.h ? 'h1 class="h1"' : 'p class="h3"'}>${esc(o.title)}</${o.h ? "h1" : "p"}>${o.text ? `<p class="lead">${esc(o.text)}</p>` : ""}`
        + `<button class="link" type="button">Try again</button></div>`;
      root.querySelector("button").addEventListener("click", o.retry);
    },
    // Fill `root` with something that must be fetched. {say: "Opening your cards", run: (again) => promise,
    // draw: (data) => …, title, text (when it fails), h}. After 0.4 s the calm waiting line; after 10 s it
    // says so and offers to try again, and what comes late is still shown. Resolves once something is drawn
    // or failed. A newer load of the same root puts this one aside.
    async load(root, o, anew){
      const turn = root._turn = (root._turn || 0) + 1, mine = () => root._turn === turn;
      const again = () => ui.load(root, o, true);
      const soon = setTimeout(() => { if (mine()) root.innerHTML = ui.waiting(o.say || "One moment"); }, 400);
      const long = setTimeout(() => { if (mine()) ui.fail(root, {title: "This is taking longer than it should.", text: "It goes on trying. Check the connection if nothing happens.", h: o.h, retry: again}); }, LIMIT);
      const stop = () => { clearTimeout(soon); clearTimeout(long); };
      let data;
      try { data = await o.run(anew === true); }
      catch (e) {
        stop();
        if (mine()) ui.fail(root, {title: o.title || "This could not be read.", text: o.text || "Check the connection and try again.", h: o.h, retry: again});
        return false;
      }
      stop();
      if (!mine()) return false;
      await o.draw(data);
      return true;
    },
    // A question inside the page (the host refuses confirm()). {title, text, yes: "Delete", no: "Cancel"} → true or false
    confirm(o){
      const d = $("dialog");
      if (d._answer) d._answer(false);
      return new Promise(res => {
        const from = document.activeElement;
        $("dialog-title").textContent = o.title || "";
        $("dialog-text").textContent = o.text || "";
        $("dialog-text").hidden = !o.text;
        $("dialog-actions").innerHTML = `<button class="go" type="button" id="dialog-yes">${esc(o.yes || "Yes")}</button><button class="link" type="button" id="dialog-no">${esc(o.no || "Cancel")}</button>`;
        const answer = d._answer = (v) => {
          if (d._answer !== answer) return;
          d._answer = null;
          if (d.close) d.close(); else d.removeAttribute("open");
          if (from && from.isConnected && from.focus) from.focus({preventScroll: true});
          res(v);
        };
        $("dialog-yes").addEventListener("click", () => answer(true));
        $("dialog-no").addEventListener("click", () => answer(false));
        d.oncancel = (e) => { e.preventDefault(); answer(false); };
        if (d.showModal) d.showModal(); else d.setAttribute("open", "");
        $("dialog-no").focus();
      });
    },
  };

  // ---- views and addresses ------------------------------------------------------------------------------------------------
  // Folio.view(name, {title, show(arg, root), hide?(), refresh?(arg, root), needsPage?}). `title` is a text or a
  // function of arg. `show` fills #<name>-root and may give a promise. It is called once data/page.json has
  // been read (Folio.state.page, null before setup) unless needsPage is false. `refresh` is called when a
  // newer data/page.json has been read while the view is open: a view without one is left as it is.
  // Addresses: "" (home), a view's name, or <name>-<arg> for the four that show one thing.
  const HOME = "home", PARENT = {deck: "cards", session: HOME, review: "reviews", area: "blueprint", origin: "blueprint"};
  const ONE = ["session", "review", "area", "origin"];
  const NAMES = [HOME, "cards", "deck", "progress", "blueprint", "library", "reviews", "signing", "preferences"].concat(ONE);
  const allHere = new Promise(res => document.readyState === "complete" ? res() : document.addEventListener("DOMContentLoaded", res, {once: true}));      // every script has run, or could not be had
  const views = Object.create(null);
  function view(name, def){ views[name] = def; }
  function parse(hash){
    const h = String(hash || "").replace(/^#/, "");
    const m = /^([a-z]+)-([A-Za-z0-9-]+)$/.exec(h);
    if (m && ONE.includes(m[1])) return {name: m[1], arg: m[2], hash: h};
    if (/^[a-z]+$/.test(h) && !ONE.includes(h) && h !== HOME && NAMES.includes(h)) return {name: h, arg: null, hash: h};
    return {name: HOME, arg: null, hash: ""};
  }
  const places = Object.create(null);                    // hash → where it stood when it was left: {y, id of the element in use}
  let now = null, coming = null, seq = 0, loaded = false;
  const menuOpen = () => !$("menu").hidden;
  function menu(open, focus){
    const b = $("menu-button");
    $("menu").hidden = !open;
    $("v-" + (now ? now.name : HOME)).hidden = open;                       // the menu takes the view's place
    b.setAttribute("aria-expanded", String(open)); b.textContent = open ? "Close" : "Menu";
    if (open) window.scrollTo(0, 0);
    else if (focus) b.focus();
  }
  const leave = () => { if (now && !menuOpen()) places[now.hash] = {y: window.scrollY || 0, id: (document.activeElement && document.activeElement.id) || ""}; };
  async function route(first){
    const next = parse(location.hash), how = coming || {back: true};       // not by a link of the page: Back or Forward
    coming = null;
    if (now && next.name === now.name && next.arg === now.arg) { if (menuOpen()) menu(false); return; }
    if (now && !how.left) leave();
    const mine = ++seq, was = now, place = !first && how.back ? places[next.hash] : null;
    next.back = !!place; next.from = was ? was.name : null;                 // for a view that opens at a place of its own
    if (menuOpen()) menu(false);
    if (was && views[was.name] && views[was.name].hide) { try { views[was.name].hide(); } catch (e) { console.error(e); } }
    now = next;
    const root = $(next.name + "-root");
    document.querySelectorAll("#main > .view").forEach(s => { s.hidden = s.id !== "v-" + next.name; });
    const top = PARENT[next.name] || next.name;
    document.querySelectorAll("[data-nav]").forEach(a => { if (a.getAttribute("data-nav") === top) a.setAttribute("aria-current", top === next.name ? "page" : "true"); else a.removeAttribute("aria-current"); });
    titled(); emit("route", next);
    if (!first) window.scrollTo(0, 0);
    let moved = false;
    const settle = () => {                   // where the learner was, or the heading of where they are now
      if (first || mine !== seq) return;
      if (place && !moved) window.scrollTo(0, place.y);
      const held = document.activeElement;
      if (held && root.contains(held)) return;
      const to = place && place.id && $(place.id) && root.contains($(place.id)) ? $(place.id) : root.querySelector("h1");
      if (!to) return;
      if (to.tagName === "H1" && !to.hasAttribute("tabindex")) to.setAttribute("tabindex", "-1");
      to.focus({preventScroll: true});
    };
    const touched = () => { moved = true; };
    window.addEventListener("wheel", touched, {passive: true, once: true}); window.addEventListener("touchmove", touched, {passive: true, once: true});
    try {
      if (next.name !== HOME && !loaded) {
        const soon = setTimeout(() => { if (mine === seq) root.innerHTML = ui.waiting("Opening your page"); }, 400);
        const long = setTimeout(() => { if (mine === seq) ui.fail(root, {title: "This is taking longer than it should.", text: "It goes on trying. Check the connection if nothing happens.", h: true, retry: () => location.reload()}); }, LIMIT);
        try { await allHere; loaded = true; } finally { clearTimeout(soon); clearTimeout(long); }
        if (mine !== seq) return;
      }
      if (!views[next.name]) throw new Error("js/ of the view " + next.name + " is not there");
      await draw(views[next.name], next, root, settle, () => mine === seq);
    } catch (e) {
      console.error(e);
      if (mine === seq) ui.fail(root, {title: "This view did not open.", text: "Nothing you have saved is lost.", h: true, retry: () => views[next.name] ? reopen() : location.reload()});
    }
    settle();
  }
  function titled(){
    let t = "";
    try { const x = views[now.name].title; t = typeof x === "function" ? x(now.arg) : x || ""; } catch (e) { t = ""; }
    document.title = t && now.name !== HOME ? t + " | Clinical CME" : "Clinical CME";
  }
  async function draw(v, r, root, settle, mine){
    const show = () => { const p = v.show(r.arg, root); titled(); settle(); return p; };
    if (v.needsPage === false || pageRead) return show();
    let failed = null;
    await ui.load(root, {say: "Opening your page", run: pageOnce, h: true, title: "Your page could not be read.", text: "Check the connection and try again. Nothing you have saved is lost.",
      draw: async () => { if (mine()) { root.innerHTML = ""; try { await show(); } catch (e) { failed = e; } } }});
    if (failed) throw failed;
  }
  function reopen(){ const at = now; now = null; if (at) { coming = {back: true, left: true}; route(false); } }
  const router = {
    get current(){ return now; },
    // the address of a view: "#cards", "#session-S0004"; "" when the argument cannot be in an address
    href: (name, arg) => arg === undefined || arg === null ? "#" + (name === HOME ? "" : name) : /^[A-Za-z0-9-]+$/.test(String(arg)) ? "#" + name + "-" + arg : "",
    // go to an address. {back: true}: to where the learner stood there (as a link with data-back)
    go(hash, o){
      const h = String(hash || "").replace(/^#/, "");
      if (now && parse(h).hash === now.hash) { if (menuOpen()) menu(false); window.scrollTo(0, 0); return; }
      leave();
      coming = {back: !!(o && o.back), left: true};
      location.hash = h;
    },
    // the open view again, from its start
    again: reopen,
    // a newer data/page.json has come
    refresh(){
      const v = now && views[now.name];
      if (!v || !v.refresh) return;
      try { v.refresh(now.arg, $(now.name + "-root")); } catch (e) { console.error(e); }
    },
    parse, title: titled,
    start(){
      try { window.history.scrollRestoration = "manual"; } catch (e) { /* the browser's own way */ }
      document.addEventListener("click", (e) => {
        const at = e.target && e.target.closest ? e.target : null;
        if (!at || e.defaultPrevented) return;
        const copy = at.closest("[data-copy]");
        if (copy) { copyButton(copy); return; }
        const a = at.closest('a[href^="#"]');
        if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        if (a.id === "skip") { const h = (menuOpen() ? $("menu") : $(now.name + "-root")).querySelector("h1"); const to = h || $("main"); to.setAttribute("tabindex", "-1"); to.focus(); return; }
        router.go(a.getAttribute("href"), {back: a.hasAttribute("data-back")});
      });
      $("menu-button").addEventListener("click", () => menu(!menuOpen(), true));
      document.addEventListener("keydown", (e) => { if (e.key === "Escape" && menuOpen()) menu(false, true); });
      try { window.matchMedia("(min-width: 640.02px)").addEventListener("change", (e) => { if (e.matches && menuOpen()) menu(false); }); } catch (e) { /* closed by hand */ }
      window.addEventListener("hashchange", () => route(false));
      hot.keep("place", () => ({hash: now ? now.hash : "", y: window.scrollY || 0}), (p) => { if (p && now && p.hash === now.hash) window.scrollTo(0, +p.y || 0); });
      return route(true);
    },
  };

  // ---- the page's file ------------------------------------------------------------------------------------------------------
  // boot.js says how it is read; the views wait for it here.
  let pageRead = false, reader = null, reading = null;
  // Asked for once at a time; `anew`: again from the start, whatever is still waited for.
  function pageOnce(anew){
    if (anew === true) reading = null;
    if (reading) return reading;
    const mine = reading = Promise.resolve().then(reader).then(() => { pageRead = true; }).finally(() => { if (reading === mine) reading = null; });
    return mine;
  }
  const pageFrom = (fn) => { reader = fn; };

  return {$, esc, safeHref, webLink, httpsLink, md, today, dayLeft, addDays, daysBetween, fmtDate, shortDate, longDate, fmtScore, words, count, capital, list,
    wait, inTime, titleOf, nameOf, names, textOf, same, on, emit, state, files, capability, downloads, owner, db, local, theme, hot, say, notice, chat, copyText, ui, view, router,
    loadPage: pageOnce, pageFrom, get pageRead(){ return pageRead; }};
})();
