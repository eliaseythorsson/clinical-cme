// SPDX-License-Identifier: MIT
// The chain as a picture, for the end of the day (js/cards.js) and, small, for the header of home. Its days
// come from js/chain.js. The shape says how the cards went: it climbs with every day of cards, dips over one or
// two days missed, and is open where it broke, with a loose end in the wind. The colour says whether a round was
// played that day as well: strong with one, light without.
// Home is whole without this file: the small chain comes into the header when it is here.
var ChainLine = (function(){
  "use strict";
  const F = window.Folio;
  const NEAR = 21;                                          // the days shown before one zooms out
  const days = (n) => `${n.toLocaleString("en-GB")} ${n === 1 ? "day" : "days"}`;
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  // the days on which a round was played, by the round's own date
  const rounds = () => new Set(F.state.sessions.map(s => s.date).filter(Boolean));

  // How low each end of each day's line hangs: a dip around the days missed, wider and deeper for two. The last
  // line climbs all the way back, whatever was missed before it. A chain that follows a break sags at its start.
  function dips(list, after, broken){
    const n = list.length, y = new Array(n + 1).fill(0);
    for (let a = 0; a < n; a++) {
      if (list[a].kind !== "m") continue;
      let b = a; while (b < n && list[b].kind === "m") b++;
      const one = b - a === 1, D = one ? 8 : 21, H = one ? 2 : 4;
      for (let i = 0; i <= n; i++) {
        const d = i === n && b === n - 1 ? H : i < a ? a - i : i > b ? i - b : 0;
        if (d < H) y[i] = Math.max(y[i], D * Math.pow(1 - d / H, 1.6));
      }
      a = b;
    }
    if (after) [10, 4.5, 1.2].forEach((d, i) => { if (i < n) y[i] = Math.max(y[i], d); });
    if (broken) y[n] = Math.max(y[n], 4);                   // the weight of the loose end
    return y;
  }
  // The picture of the last `n` days of `all` (Chain.path), n any number from 1 on, w wide:
  // {html, low, high}. o: {w, deep: size of the dips, climb: px a step, rope: longest link of the loose end, thick,
  // gap, played, hill: 0 to 1, base: where the ground is, right: lines end at the right edge, anew, still}
  function draw(all, n, o){
    const step = o.w / n, from = o.right ? all.length - n : Math.max(0, all.length - n), first = Math.max(0, Math.floor(from));
    const X = (i) => (i - from) * step, deep = o.deep * Math.min(1, step / 11.4), gap = o.gap * clamp((step - 4) / 5, 0, 1);
    const rope = clamp(step * 0.6, 2, o.rope), thick = o.thick * (0.78 + 0.22 * clamp((step - 2) / 8, 0, 1));
    let low = -Infinity, high = Infinity, out = "", under = "";
    const seen = (y) => { low = Math.max(low, y); high = Math.min(high, y); };
    const p = (x, y) => x.toFixed(1) + " " + y.toFixed(1);
    for (let a = 0; a < all.length; a++) {
      if (all[a].kind === "x") continue;
      let b = a; while (b < all.length && all[b].kind !== "x") b++;       // one chain: the days a to b
      const list = all.slice(a, b), broken = b < all.length, dip = dips(list, a > 0, broken), start = a ? all[a - 1].alt : 0;
      const Y = (i) => -(i === a ? start : all[i - 1].alt) * o.climb + dip[i - a] * deep;
      if (b >= first) {
        let line = "", kept = "";
        const put = (cls, colour, width, d, delay) => { out += `<path${cls ? ` class="${cls}"` : ""} pathLength="1" d="${d}" stroke="var(--${colour})" stroke-width="${width}"></path>`; };
        const flush = () => { if (line) put("", ...kept.split(" "), line); line = kept = ""; };
        for (let i = Math.max(a, first); i < b; i++) {
          const s = all[i], missed = s.kind === "m", round = o.played.has(s.day), x0 = X(i), x1 = X(i + 1), y0 = Y(i), y1 = Y(i + 1), f = gap / step;
          seen(y0); seen(y1);
          const look = (round ? "acc" : missed ? "rule" : "link") + " " + ((missed ? (round ? 0.6 : 0.4) : round ? 1 : 0.75) * thick).toFixed(2);
          const at = (t) => p(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t), moving = o.anew && i === all.length - 1 && !missed;
          if (moving || gap > 0) { flush(); put(moving ? "draw" + (o.snap ? " late" : "") : "", ...look.split(" "), `M${at(f)}L${at(1 - f)}`); }
          else if (look === kept) line += "L" + at(1);                     // from afar the links are one line
          else { flush(); kept = look; line = `M${at(0)}L${at(1)}`; }
        }
        flush();
        if (o.hill) under += `<path class="hill" style="opacity:${(0.11 * o.hill).toFixed(3)}" d="M${p(X(Math.max(a, first)), o.base)}${Array.from({length: b - Math.max(a, first) + 1}, (_, k) => k + Math.max(a, first)).map(i => "L" + p(X(i), Y(i))).join("")}L${p(X(b), o.base)}Z"></path>`;
      }
      if (broken && b >= first) {
        // Links in links, so that each moves with the one above. The delay follows the clock, so that a
        // picture drawn again while one zooms goes on where it was.
        const N = 5, x = X(b) - gap, y = Y(b), t = o.still ? 0 : (Date.now() / 1000) % 6.8, lean = [-30, 19, 8, 2, 1];
        let g = "", end = "";
        for (let k = 0; k < N; k++) {
          g += `<g transform="translate(${k ? `0 ${rope.toFixed(1)}` : p(x, y)}) rotate(${lean[k]})"><g class="sway" style="animation-delay:${(k * 0.32 - (o.still ? 0 : t + 6.8)).toFixed(2)}s"><path d="M0 ${(rope * 0.16).toFixed(1)}L0 ${(rope * 0.8).toFixed(1)}" stroke="var(--link)" stroke-width="${(thick * (0.85 - 0.08 * k)).toFixed(2)}"></path>`;
          end += "</g></g>";
        }
        const falls = o.snap && !all.slice(b).some((s, i, r) => s.kind !== "x" && r.slice(i).some(z => z.kind === "x"));
        out += falls ? `<g style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px" class="snap">${g}${end}</g>` : g + end;
        seen(y + rope * (N - 0.4));
      }
      a = b - 1;
    }
    return {html: under + out, low, high};
  }

  // what the picture shows and the number beside it does not say; `list`: the days in it
  function say(list, v, played){
    if (v.missedBefore >= 3) return "The chain broke after three or more missed days. A new one begins";
    const n = list.length, r = list.filter(s => s.kind !== "x" && played.has(s.day)).length, missed = list.filter(s => s.kind === "m").length;
    const breaks = list.filter((s, i) => s.kind === "x" && (!i || list[i - 1].kind !== "x")).length;
    return (n === 1 ? "The first day" : `The last ${F.count(F.daysBetween(list[0].day, list[n - 1].day) + 1, "day")}`)
      + (v.missedBefore === 1 && missed === 1 ? ", yesterday missed" : v.missedBefore === 2 && missed === 2 ? ", the two days before today missed" : missed ? `, ${F.words(missed)} missed` : n === 1 || breaks ? "" : ", none missed")
      + (breaks ? `, ${breaks === 1 ? "one break" : F.count(breaks, "break")}` : "") + (r ? `, a round on ${n === 1 ? "it" : r === n ? "each" : F.words(r)}` : "");
  }

  // ---- at the end of the day ----------------------------------------------------------------------------------
  // The chain with its number, and under it how far back one looks: from three weeks to the first day. `anew`:
  // today's line is drawn while one looks, and after a break the old end falls first.
  function end(box, doc, anew){
    const today = F.today(), v = Chain.view(doc, today), all = Chain.path(doc, today), key = JSON.stringify([all, v.count]);
    if (box._shown === key && !anew) return;                              // said and drawn once
    box._shown = key;
    const played = rounds(), w = window.innerWidth > 640 ? 480 : 342, most = all.length, near = Math.min(NEAR, most);
    let n = near;
    const steps = (k) => { const list = all.slice(-Math.ceil(k)).map(s => s.alt); return Math.max(...list) - Math.min(...list) + 1; };
    // From afar the climb is drawn steeper, so that a long chain is seen as the hill it is.
    const picture = (k, o) => {
      const far = clamp((k - NEAR) / 100, 0, 1), climb = Math.min(w / k * (0.16 + 0.3 * far), 130 / steps(k));
      return draw(all, k, Object.assign({w, base: 0, deep: 1, climb, rope: 9, thick: 2.6, gap: 1.7, played, hill: clamp((k - NEAR) / 12, 0, 1)}, o));
    };
    const sizes = [near, (near + most) / 2, most].map(k => picture(k, {})), high = Math.ceil(Math.max(30, ...sizes.map(s => s.low - s.high)) + 18);
    const svg = (moves) => {
      const o = moves && anew ? {anew: true, snap: v.broke === today} : {}, m = picture(n, o), up = high / 2 - (m.low + m.high) / 2;
      return `<g transform="translate(0 ${up.toFixed(1)})">${picture(n, Object.assign(o, {base: high - up})).html}</g>`;
    };
    const span = () => n >= most - 0.5 ? `Since you began, ${F.longDate(all[0].day)}` : `The last ${days(Math.round(n))}`;
    box.innerHTML = `<svg class="chain" role="img" aria-label="${F.esc(say(all.slice(-near), v, played))}" viewBox="0 0 ${w} ${high}">${svg(true)}</svg><p class="days">${days(v.count)}</p>`
      + (v.broke === today ? `<p class="small meta">The last chain held for ${days(v.held)}.</p>` : "")
      + (most > near ? `<div class="zoom"><input type="range" id="chain-zoom" min="0" max="100" step="1" value="0" aria-label="How far back the chain is shown" aria-valuetext="${span()}"><p class="small meta" id="chain-span">${span()}</p></div>` : "");
    if (most <= near) return;
    const pic = box.querySelector(".chain"), bar = F.$("chain-zoom");
    const show = (k) => {
      n = clamp(k, near, most);
      pic.innerHTML = svg(false);
      pic.setAttribute("aria-label", say(all.slice(-Math.round(n)), v, played));
      F.$("chain-span").textContent = span(); bar.setAttribute("aria-valuetext", span());
    };
    // each part of the way goes back by the same factor
    const zoom = (k) => { show(k); bar.value = String(Math.round(100 * Math.log(n / near) / Math.log(most / near))); };
    bar.addEventListener("input", () => show(near * Math.pow(most / near, +bar.value / 100)));
    // two fingers on the picture, or on a trackpad
    let from = null;
    const apart = (e) => Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
    pic.addEventListener("touchstart", (e) => { from = e.touches.length === 2 ? {d: apart(e), n} : null; }, {passive: true});
    pic.addEventListener("touchmove", (e) => { if (!from || e.touches.length !== 2) return; e.preventDefault(); zoom(from.n * from.d / Math.max(1, apart(e))); }, {passive: false});
    pic.addEventListener("wheel", (e) => { if (!e.ctrlKey) return; e.preventDefault(); zoom(n * Math.exp(e.deltaY * 0.01)); }, {passive: false});
  }

  // ---- in the header of home ---------------------------------------------------------------------------------
  const KEPT = "cme-days", STEP = 8, HIGH = 28, box = F.$("thread");
  let doc = F.local.get(KEPT), asked = 0, soon = null;
  const onHome = () => !!F.router.current && F.router.current.name === "home";
  const here = () => { const d = F.state.page && F.state.page.deck; return !!d && d.home === "page"; };
  // The cards view writes the days on which nothing was waiting when it is next opened. Until then the deck's own
  // forecast says it, so that a free day does not look missed here.
  function upToDate(d, sum){
    const now = F.today(), last = Object.keys(d.days || {}).filter(x => x < now).sort().pop();
    return last ? Chain.fill(d, F.addDays(last, 1), F.addDays(now, -1), (x) => F.home.waiting(sum, x) !== 0) : d;
  }
  function small(d){
    const today = F.today(), v = Chain.view(d, today), all = Chain.path(d, today), list = all.slice(-Chain.SHOWN), played = rounds(), w = Chain.SHOWN * STEP;
    if (!list.length) return null;
    const broken = list[list.length - 1].kind === "x";
    const m = draw(all, Chain.SHOWN, {w, deep: 0.36, climb: 0.36, rope: 3.6, thick: 2.6, gap: 2.2, played, right: true, still: true});
    return {words: broken ? `The chain has broken after ${days(v.count)}. A new one begins with your next day of cards.` : `${days(v.count)} of cards in this chain. ${say(list, Object.assign({}, v, {missedBefore: 0}), played)}.`,
      html: `<svg width="${w}" height="${HIGH}" viewBox="0 0 ${w} ${HIGH}" preserveAspectRatio="xMaxYMid slice" aria-hidden="true"><g transform="translate(0 ${(HIGH / 2 - (m.low + m.high) / 2).toFixed(1)})">${m.html}</g></svg>`
        + (broken ? "" : `<span aria-hidden="true">${v.count.toLocaleString("en-GB")}<span class="wide"> ${v.count === 1 ? "day" : "days"}</span></span>`)};
  }
  function paint(){
    const s = onHome() && here() && doc ? small(upToDate(doc, F.state.deckSummary || F.local.get("cme-count"))) : null;
    box.hidden = !s;
    if (!s || box._html === s.html) return;
    box._html = s.html; box.innerHTML = s.html;
    box.setAttribute("aria-label", s.words); box.setAttribute("title", s.words);
  }
  function take(d){ asked++; doc = d; F.local.set(KEPT, d); paint(); }
  function ask(){                                                         // the view and its file come together: one reading
    paint();
    clearTimeout(soon); soon = setTimeout(read, 0);
  }
  async function read(){
    if (!onHome() || !here()) return;
    const mine = ++asked;
    try {
      const d = await F.db.get("deck/days");
      if (mine !== asked) return;
      if (!d) { doc = null; F.local.del(KEPT); return paint(); }
      if (!F.state.deckSummary && !(d.days || {})[F.addDays(F.today(), -1)]) { const s = await F.db.get("deck/summary"); if (mine !== asked) return; if (s && !F.state.deckSummary) F.state.deckSummary = s; }
      take(d);
    } catch (e) { /* what this browser read last stands */ }
  }
  F.on("route", ask);
  F.on("page", ask);
  F.on("visible", ask);
  F.on("day", paint);
  F.on("days", take);
  return {end, small};
})();
