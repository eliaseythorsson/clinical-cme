// SPDX-License-Identifier: MIT
// A stand-in for the artifact runtime (window.claude): the database in memory, user, downloads and hot,
// with switches for everything that goes wrong. One file for both places Folio is tried in: under node
// (tests/folio_harness.js) and in a real browser (tests/folio_browser/serve.py).
//
// folioMock(options) → {claude, docs, writes, wrote, reads, saved, sw, …}. Options, all optional:
//   db: {<path>: <document>} | null     what the database holds; null or left out: this view has none
//   latency: ms                         every answer of the database takes this long (default 0)
//   dbLate: ms | "never"                claude.use("db") itself answers late, or never
//   owner: true | false                 user.isOwner(); left out: no such capability. ownerLate: true waits for lists("answer")
//   downloads: true | "waits" | <code>  saves are taken; wait for answer(true | false); are refused with this code
//   desktop: "available" | "installed" the desktop app's install.state(); a request makes it "installed"
//   hot: {data} | true                  a runtime that hands the page's state over to its next version
//   fail: {<path>: n, "cards/*": n, "delete cards": n}   the first n writes (deletes) of these fail
//   hangs: [<path>]                     writes of these are never answered
//   listHangs: true                     lists wait for lists("answer")
//   meanwhile: {<path>: {<path>: <doc>}} another device's documents, there just before the page first writes <path>
//   copy: true                          every read is answered from the copy this device kept
//   pending: true                       every read still holds a write of this page's own that nobody has confirmed
//   failCode: <code>                    what `fail` fails with (default "unavailable"; "quota_exceeded", "revoked")
// Switches while it runs (`sw`): down (every call fails), hung: "get" | "set" | "answer" (a read or a write is
// never answered; "answer": the write lands all the same; "late:<ms>": it lands, and answers, that much later),
// cached: {<path>: <doc>} | null (documents and lists come from this older copy), unreadable: Set of paths whose reads fail.
// As in the real one: snapshots and their data are frozen, a query gives at most 1000 documents, a path has
// the right number of parts, a document is an object of at most 256 KiB, and what is stored is a copy.
function folioMock(o) {
  "use strict";
  o = o || {};
  const copyOf = (v) => v === undefined ? undefined : JSON.parse(JSON.stringify(v));
  const frozen = (v) => { if (v && typeof v === "object") { Object.values(v).forEach(frozen); Object.freeze(v); } return v; };
  const never = () => new Promise(() => {});
  const no = (code, message) => Object.assign(new Error(message || code), {code});
  const later = (ms) => ms ? new Promise((r) => setTimeout(r, ms)) : Promise.resolve();
  const docs = o.db ? copyOf(o.db) : null;
  const m = {docs, writes: [], wrote: [], reads: [], saved: [], listeners: [], sw: {down: false, hung: null, cached: null, unreadable: new Set()}};
  const released = [], waiting = [];
  const snap = (p, data, copy) => { const d = frozen(copyOf(data)); return Object.freeze({id: p.split("/").pop(), exists: d !== undefined && d !== null, data: () => d === null ? undefined : d, metadata: Object.freeze({fromCache: !!copy, hasPendingWrites: !!o.pending})}); };
  const answer = async () => { await later(o.latency || 0); if (m.sw.down) throw no("unavailable", "offline"); };
  const checkPath = (p, even) => { const n = String(p).split("/"); if ((n.length % 2 === 0) !== even || n.some((x) => !/^(?!\.\.?$)[A-Za-z0-9_\-.~:@+]{1,200}$/.test(x))) throw new TypeError("bad " + (even ? "document" : "collection") + " path: " + p); };
  const tell = () => { for (const l of m.listeners.slice()) l(); };
  const failing = (key) => { if (o.fail && o.fail[key] > 0) { o.fail[key]--; throw no(o.failCode || "unavailable", "offline"); } };

  function ref(p) {
    checkPath(p, true);
    const at = p.split("/")[0];
    return Object.freeze({id: p.split("/").pop(), path: p,
      async get() {
        m.reads.push(p);
        if (m.sw.hung === "get") return never();
        if (o.copy) { await answer(); return snap(p, docs[p], true); }
        if (m.sw.cached) return snap(p, m.sw.cached[p], true);
        // the document as it is when asked for, whatever is written before the answer comes
        const d = copyOf(docs[p]);
        await answer();
        if (m.sw.unreadable.has(p)) throw no("unavailable", "offline");
        return snap(p, d, false);
      },
      async set(data) {
        if (o.meanwhile && o.meanwhile[p]) { Object.assign(docs, copyOf(o.meanwhile[p])); delete o.meanwhile[p]; }
        if (m.sw.hung === "set" || (o.hangs || []).includes(p)) return never();
        if (!data || typeof data !== "object" || Array.isArray(data)) throw no("invalid_argument", "a document is an object");
        const text = JSON.stringify(data), put = () => { docs[p] = JSON.parse(text); m.writes.push(p); m.wrote.push({path: p, data: JSON.parse(text)}); tell(); };
        if (text.length > 256 * 1024) throw no("invalid_argument", "a document over 256 KiB");
        if (m.sw.hung === "answer") { put(); return never(); }
        if (/^late:/.test(m.sw.hung)) { await later(+m.sw.hung.slice(5)); return put(); }
        await answer(); failing(at + "/*"); failing(p); put();
      },
      async update(data) { if (!docs[p]) throw no("invalid_argument", "no such document"); return this.set(Object.assign({}, docs[p], data)); },
      async delete() { await answer(); failing("delete " + at); delete docs[p]; m.writes.push("delete " + p); tell(); },
      collection: (c) => query(p + "/" + c, {}),
      onSnapshot(next) { let on = true; const go = () => { if (on) next(snap(p, docs[p], false)); }; m.listeners.push(go); answer().then(go, () => {}); return () => { on = false; }; },
    });
  }
  const OPS = {"==": (a, b) => a === b, "!=": (a, b) => a !== b, "<": (a, b) => a < b, "<=": (a, b) => a <= b, ">": (a, b) => a > b, ">=": (a, b) => a >= b, in: (a, b) => b.includes(a), "array-contains": (a, b) => Array.isArray(a) && a.includes(b)};
  function query(p, f) {
    checkPath(p, false);
    const more = (x) => query(p, Object.assign({}, f, x));
    const match = () => {
      const docs_ = m.sw.cached || docs;
      let list = Object.keys(docs_).filter((k) => k.startsWith(p + "/") && k.split("/").length === p.split("/").length + 1).map((k) => ({k, d: docs_[k]}));
      for (const [field, op, v] of f.where || []) list = list.filter((x) => OPS[op](x.d[field], v));
      const key = (x) => f.order ? x.d[f.order] : x.k, dir = f.desc ? -1 : 1;
      list.sort((a, b) => key(a) === undefined ? 1 : key(b) === undefined ? -1 : key(a) < key(b) ? -dir : key(a) > key(b) ? dir : 0);
      return list.slice(0, Math.min(f.limit || 1000, 1000));
    };
    return Object.freeze({path: p,
      doc: (id) => ref(p + "/" + (id || "new" + Object.keys(docs).length)),
      where(field, op, v) { if (!OPS[op]) throw new TypeError("op " + op); return more({where: (f.where || []).concat([[field, op, v]])}); },
      orderBy: (field, dir) => more({order: field, desc: dir === "desc"}),
      limit(n) { if (!(n >= 1 && n <= 1000)) throw no("invalid_argument", "limit " + n); return more({limit: n}); },
      async get() {
        m.reads.push(p);
        if (m.sw.hung === "get") return never();
        const list = match().map((x) => snap(x.k, x.d, o.copy || m.sw.cached));
        if (o.listHangs) await new Promise((r) => { released.push(r); });
        await answer();
        if (m.sw.unreadable.has(p)) throw no("unavailable", "offline");
        return Object.freeze({docs: list, size: list.length, empty: !list.length, metadata: Object.freeze({fromCache: !!(o.copy || m.sw.cached), hasPendingWrites: !!o.pending}), docChanges: () => []});
      },
    });
  }
  const db = docs && Object.freeze({collection: (p) => query(p, {}), doc: ref});
  const user = Object.freeze({
    async isOwner() { if (o.ownerLate) await new Promise((r) => { released.push(r); }); return o.owner; },
    async canEdit() { return !!o.owner; }, async can() { return true; }, async id() { return "viewer"; },
  });
  const downloads = Object.freeze({async save(f) {
    if (o.downloads === "waits" && !(await new Promise((r) => { waiting.push(r); }))) throw no("declined");
    if (typeof o.downloads === "string" && o.downloads !== "waits") throw no(o.downloads);
    let data = f.data;
    if (typeof data !== "string") {                                            // bytes, as {base64}
      const b = new Uint8Array(data.buffer || data, data.byteOffset || 0, data.byteLength);
      let s = ""; for (const x of b) s += String.fromCharCode(x);
      data = {base64: btoa(s)};
    }
    m.saved.push({filename: f.filename, data});
    return {status: "saved"};
  }});
  m.claude = {async use(name) {
    if (name === "db" && db) { if (o.dbLate === "never") return never(); await later(o.dbLate || 0); return db; }
    if (name === "user" && o.owner !== undefined && o.owner !== null) return user;
    if (name === "downloads" && o.downloads) return downloads;
    if (name === "desktop" && o.desktop) return Object.freeze({install: Object.freeze({state: async () => o.desktop, request: async () => { o.desktop = "installed"; }})});
    return null;
  }};
  if (o.hot) {
    m.claude.hot = {data: o.hot.data, snapshot(fn) { m.handOver = fn; }, ready(fn) { Promise.resolve().then(() => fn(copyOf(o.hot.data) || {})); }};
  }
  m.lists = () => { o.listHangs = o.ownerLate = false; for (const go of released.splice(0)) go(); };
  m.answer = (yes) => waiting.shift()(yes);
  m.options = o;
  return m;
}
