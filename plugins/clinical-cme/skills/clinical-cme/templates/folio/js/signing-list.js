// SPDX-License-Identifier: MIT
// The whole of a claims bank that lies in a private repository, as the list the weekly job put beside this page
// (signing_list.py at the repository's root says how it is made; #775, #841). Nothing is drawn here.
//
//   await SigningList.open()      the list, or null where the page has none
//   list.claims([place, …])       the claims at these places, in this order
//   list.places([id, …])          {id: place}; one the list does not hold is left out
//   list.search(text)             the places of the claims that hold every word of it (or its beginning), or that id
//   list.pick(places | null, {area, kind, stand})   those of them, or of all, in an area, of a kind, of a standing
//   list.count .doubt .due .signed .areas .kinds .generated .merged .points (decision points proposed, #808)
//
// Read: list.json, which names the folder of the list's files, then a file for some hundreds of claims, one or two for a word, and one for an id. Each file says
// of which list it is: a list made anew while the page is open gives an error with `renewed`, never a mixture.
var SigningList = (function(){
  "use strict";
  const AT = "data/signing/", VERSION = 1, ID_FILES = 40, CODES = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  const pad = (n, w) => String(n).padStart(w, "0");
  // as signing_list.py cuts a claim (`words`)
  const words = (t) => String(t ?? "").normalize("NFKD").toLowerCase().replace(/[\u0300-\u036f]/g, "").match(/[0-9]+(?:[.,][0-9]+)*|\p{L}+/gu) || [];
  async function open(){
    let doc = null;
    try { doc = await Folio.files.json(AT + "list.json"); } catch (e) { if (e && e.absent) return null; throw e; }
    if (!doc || doc.kind !== "signing_list" || doc.v !== VERSION || !Number.isInteger(doc.part) || !/^[0-9a-f]{16}$/.test(doc.list)) return null;
    const held = new Map();
    // each file once; one that did not come is asked for again
    function file(name){
      if (!held.has(name)) held.set(name, Folio.files.json(`${AT}${doc.list}/${name}`).then((d) => {
        if (!d || d.list !== doc.list) throw Object.assign(new Error("another list"), {renewed: true});
        return d;
      }).catch((e) => { held.delete(name); throw e && e.absent ? Object.assign(e, {renewed: true}) : e; }));
      return held.get(name);
    }
    async function claims(places){
      const parts = new Map();
      await Promise.all([...new Set(places.map(p => Math.floor(p / doc.part)))].map(async n => { parts.set(n, (await file(`c${pad(n, 3)}.json`)).claims); }));
      return places.map(p => parts.get(Math.floor(p / doc.part))[p % doc.part]);
    }
    async function places(ids){
      const out = {};
      await Promise.all(ids.map(async id => {
        const at = (await file(`i${pad(parseInt(DeckCount.sha256(String(id)).slice(-4), 16) % ID_FILES, 2)}.json`)).ids;
        if (Object.prototype.hasOwnProperty.call(at, id)) out[id] = at[id];
      }));
      return out;
    }
    async function having(word){
      const n = doc.words[word.slice(0, 2)], out = new Set();
      if (n === undefined) return out;
      const all = (await file(`w${pad(n, 2)}.json`)).words;
      for (const w of word.length < 2 ? [word] : Object.keys(all)) if (all[w] && (word.length < 2 || w.startsWith(word))) { let at = 0; for (const step of all[w]) out.add(at += step); }
      return out;
    }
    async function search(text){
      const id = String(text ?? "").trim();
      if (/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(id)) { const at = (await places([id]))[id]; if (at !== undefined) return [at]; }
      const found = await Promise.all([...new Set(words(text))].map(having));
      if (!found.length) return [];
      found.sort((a, b) => a.size - b.size);
      return [...found[0]].filter(p => found.every(f => f.has(p))).sort((a, b) => a - b);
    }
    const RANGE = {doubt: [0, doc.doubt], due: [doc.doubt, doc.due], rest: [doc.due, doc.signed], signed: [doc.signed, doc.count]};
    function pick(some, o){
      const [from, to] = RANGE[o.stand] || [0, doc.count], area = CODES[doc.areas.indexOf(o.area)], kind = CODES[doc.kinds.indexOf(o.kind)], out = [];
      const fits = (p) => p >= from && p < to && (!o.area || doc.area[p] === area) && (!o.kind || doc.kindof[p] === kind);
      if (some) return some.filter(fits);
      for (let p = from; p < to; p++) if (fits(p)) out.push(p);
      return out;
    }
    return {claims, places, search, pick, count: doc.count, doubt: doc.doubt, due: doc.due, signed: doc.signed,
      areas: doc.areas, kinds: doc.kinds, generated: doc.generated, merged: doc.merged || null, points: Array.isArray(doc.points) ? doc.points : []};
  }
  return {open, words};
})();
