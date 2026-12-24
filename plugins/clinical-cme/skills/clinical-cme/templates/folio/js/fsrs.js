// SPDX-License-Identifier: MIT
// FSRS-5 with its default parameters: the scheduling arithmetic alone, no page and no storage,
// so that tests/test_deck.py runs it as it stands here (with node) and checks it against fixed
// intervals and a Python mirror.
var FSRS = (function(){
  "use strict";
  // FSRS-5 default weights (open-spaced-repetition, fsrs-rs 1.x / ts-fsrs 4.x)
  const W = [0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046, 1.54575, 0.1192,
             1.01925, 1.9395, 0.11, 0.29605, 2.2698, 0.2315, 2.9898, 0.51655, 0.6621];
  const DECAY = -0.5, FACTOR = 19 / 81;          // R(t, S) = (1 + FACTOR·t/S)^DECAY; R(S, S) = 0.9
  const S_MIN = 0.01, MAX_IVL = 36500;
  const clampD = (d) => Math.min(10, Math.max(1, d));
  const retrievability = (t, s) => Math.pow(1 + FACTOR * t / s, DECAY);
  const initStability = (g) => Math.max(S_MIN, W[g - 1]);
  const initDifficulty = (g) => clampD(W[4] - Math.exp(W[5] * (g - 1)) + 1);
  function nextDifficulty(d, g){
    const delta = -W[6] * (g - 3);
    const damped = d + delta * (10 - d) / 9;                     // linear damping (FSRS-5)
    return clampD(W[7] * initDifficulty(4) + (1 - W[7]) * damped); // mean reversion to D0(Easy)
  }
  function recallStability(d, s, r, g){
    const hard = g === 2 ? W[15] : 1, easy = g === 4 ? W[16] : 1;
    return Math.max(S_MIN, s * (1 + Math.exp(W[8]) * (11 - d) * Math.pow(s, -W[9]) * (Math.exp(W[10] * (1 - r)) - 1) * hard * easy));
  }
  function forgetStability(d, s, r){
    const f = W[11] * Math.pow(d, -W[12]) * (Math.pow(s + 1, W[13]) - 1) * Math.exp(W[14] * (1 - r));
    return Math.max(S_MIN, Math.min(f, s / Math.exp(W[17] * W[18])));   // never above the short-term ceiling
  }
  const shortTermStability = (s, g) => Math.max(S_MIN, s * Math.exp(W[17] * (g - 3 + W[18])));
  // days until R falls to the target retention; at 0.9 it is the stability itself
  function interval(s, retention){
    const ivl = s / FACTOR * (Math.pow(retention, 1 / DECAY) - 1);
    return Math.min(MAX_IVL, Math.max(1, Math.round(ivl)));
  }
  const dayNum = (iso) => Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5);
  const addDays = (iso, n) => { const d = new Date(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10) + n)); return d.toISOString().slice(0, 10); };
  // The card's memory after rating g (1 Again, 2 Hard, 3 Good, 4 Easy) on day `today`
  // (YYYY-MM-DD, the learner's local date). The card: {state, s, d, last, reps, lapses}.
  // Again sends the card back into today's queue (interval 0); the others give at least a day,
  // Hard ≤ Good ≤ Easy in days.
  function memory(card, g, today){
    const isNew = !card || card.state === "new" || !(card.s > 0);
    if (isNew) return {s: initStability(g), d: initDifficulty(g), t: 0};
    const t = card.last ? Math.max(0, dayNum(today) - dayNum(card.last)) : 0;
    const d = clampD(card.d || initDifficulty(3));
    let s;
    if (t === 0) s = shortTermStability(card.s, g);              // a second look the same day
    else {
      const r = retrievability(t, card.s);
      s = g === 1 ? forgetStability(d, card.s, r) : recallStability(d, card.s, r, g);
    }
    return {s, d: nextDifficulty(d, g), t};
  }
  function preview(card, today, retention){
    const out = {};
    let prev = 0;
    for (const g of [1, 2, 3, 4]) {
      const m = memory(card, g, today);
      let ivl = g === 1 ? 0 : interval(m.s, retention);
      if (g > 2 && ivl <= prev) ivl = prev + 1;                    // Good after Hard, Easy after Good
      if (g > 1) prev = ivl;
      out[g] = Object.assign(m, {ivl});
    }
    return out;
  }
  function schedule(card, g, today, retention){
    const m = preview(card, today, retention || 0.9)[g];
    const was = (card && card.state) || "new";
    const state = g === 1 ? (was === "review" || was === "relearning" ? "relearning" : "learning") : "review";
    return {state, s: +m.s.toFixed(4), d: +m.d.toFixed(4), last: today, due: addDays(today, m.ivl), ivl: m.ivl,
            reps: ((card && card.reps) || 0) + 1, lapses: ((card && card.lapses) || 0) + (g === 1 && was === "review" ? 1 : 0),
            elapsed: m.t};
  }
  return {W, DECAY, FACTOR, retrievability, initStability, initDifficulty, nextDifficulty, recallStability,
          forgetStability, shortTermStability, interval, memory, preview, schedule, addDays, dayNum};
})();
