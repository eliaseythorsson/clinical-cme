// SPDX-License-Identifier: MIT
// The chain of days reviewed: pure functions, no page and no storage.
//
// A document (deck/days) is {schema: 1, days: {"2026-12-22": "r" | "c"}, broke: {on, held} | null}: "r" a day
// with a review, "c" a day on which nothing was waiting; a day in between that is not there was missed.
// One or two missed days in a row leave a dip. After three or more the chain has broken, and the next day
// with a review begins a new one (`broke`: that day, and how many days the old one held).
var Chain = (function(){
  "use strict";
  const SHOWN = 30, BREAK = 3;
  const DAY = /^\d{4}-\d{2}-\d{2}$/;
  const num = (day) => { const [y, m, d] = day.split("-").map(Number); return Date.UTC(y, m - 1, d); };
  const next = (day, n) => new Date(num(day) + (n === undefined ? 1 : n) * 864e5).toISOString().slice(0, 10);
  // a sound copy, whatever was stored
  function copy(doc){
    const days = {}, was = doc && doc.days && typeof doc.days === "object" ? doc.days : {}, b = doc && doc.broke;
    for (const d of Object.keys(was).sort()) if (DAY.test(d) && (was[d] === "r" || was[d] === "c")) days[d] = was[d];
    return {schema: 1, days, broke: b && DAY.test(b.on) && Number.isInteger(b.held) ? {on: b.on, held: b.held} : null};
  }
  // The day with what happened on it; a review is never put back to "nothing was waiting".
  function mark(doc, day, what){
    const out = copy(doc);
    if (!DAY.test(String(day)) || (what !== "r" && what !== "c")) return out;
    if (out.days[day] !== "r") out.days[day] = what;
    const v = view(out, day);
    if (v.broke) out.broke = {on: v.broke, held: v.held};
    return out;
  }
  // the first chain of a deck: every day in its cards' review logs
  function seed(cards){
    const days = {};
    for (const c of cards || []) for (const r of (c && Array.isArray(c.log) ? c.log : [])) if (Array.isArray(r) && DAY.test(String(r[0]))) days[r[0]] = "r";
    return copy({days});
  }
  // The days from..to on which nobody opened the deck: kept where nothing was waiting (wasDue(day) is false).
  function fill(doc, from, to, wasDue){
    const out = copy(doc);
    if (!DAY.test(String(from)) || !DAY.test(String(to))) return out;
    for (let d = from; d <= to; d = next(d)) if (!out.days[d] && !wasDue(d)) out.days[d] = "c";
    return out;
  }
  // Was a card waiting on that day? From the cards in review: one reviewed waits from its due date until the
  // review after it, a new one from the day it came until its first. (`fresh` false: no new cards are taken.)
  function waited(cards, fresh){
    const spans = [];
    for (const c of cards || []) {
      const log = (Array.isArray(c.log) ? c.log : []).filter(r => Array.isArray(r) && DAY.test(String(r[0])));
      const came = c.backfill ? c.added : c.updated ? c.released || c.updated : [c.added, c.released].filter(d => DAY.test(String(d))).sort()[0];
      if (fresh !== false && DAY.test(String(came))) spans.push([came, log.length ? log[0][0] : "9999"]);
      log.forEach((r, i) => {
        const due = i === log.length - 1 ? c.due : next(r[0], Math.max(0, +r[3] || 0));
        if (DAY.test(String(due))) spans.push([due, i === log.length - 1 ? "9999" : log[i + 1][0]]);
      });
    }
    return (day) => spans.some(([a, b]) => a <= day && day < b);
  }
  // What there is to draw: the newest thirty days of the present chain, and the number of days reviewed in
  // it. `missedBefore`: days missed in a row just before today, 3 for three or more. After a break: `broke`
  // (the first day of the present chain) and `held` (the days of the one before).
  function view(doc, today){
    const days = copy(doc).days, all = Object.keys(days).filter(d => d <= today);
    let segments = [], count = 0, run = 0, broke = null, held = 0, missedBefore = 0;
    const last = days[today] ? today : next(today, -1);
    for (let d = all.find(x => days[x] === "r"); d && d <= last; d = next(d)) {
      const kind = days[d] || "m";
      if (d === today) missedBefore = Math.min(run, BREAK);
      if (kind === "m") { run++; if (run <= BREAK) segments.push({day: d, kind}); continue; }
      if (run >= BREAK) {
        if (kind === "c") continue;                       // a new chain begins with a review
        broke = d; held = count; segments = []; count = 0;
      }
      run = 0;
      if (kind === "r") count++;
      segments.push({day: d, kind});
    }
    return {segments: segments.slice(-SHOWN), count, missedBefore, broke, held};
  }
  // Every day since the first review, for the picture: {day, kind, alt}. `kind` as above, or "x" for a day of a
  // break; `alt`: how high the chain stands at the end of the day. A day with a review climbs one step, a dip
  // comes back to where it was, and each day of a break costs a step: a new chain begins a little lower than
  // the last one ended. A break of more than GAP days is drawn as one of GAP.
  const GAP = 14;
  function path(doc, today){
    const days = copy(doc).days, first = Object.keys(days).sort().find(d => days[d] === "r" && d <= today), out = [];
    if (!first) return out;
    const last = days[today] ? today : next(today, -1), all = [];
    for (let d = first; d <= last; d = next(d)) all.push({day: d, kind: days[d] || "m"});
    for (let a = 0; a < all.length; a++) {
      let b = a; while (b < all.length && all[b].kind === "m") b++;
      if (b - a < BREAK) { a = Math.max(a, b - 1); continue; }
      while (b < all.length && all[b].kind !== "r") b++;                  // a new chain begins with a review
      for (let i = a; i < b; i++) all[i].kind = i - a < GAP ? "x" : "";
      a = b - 1;
    }
    let alt = 0;
    for (const s of all) {
      if (!s.kind) continue;
      alt = Math.max(0, alt + (s.kind === "r" ? 1 : s.kind === "x" ? -1 : 0));
      out.push({day: s.day, kind: s.kind, alt});
    }
    return out;
  }
  return {SHOWN, mark, seed, fill, waited, view, path};
})();
