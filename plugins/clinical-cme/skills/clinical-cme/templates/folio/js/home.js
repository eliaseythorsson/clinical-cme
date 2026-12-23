// SPDX-License-Identifier: MIT
// Home: what is waiting today, in one sentence, and the sessions below it (js/sessions.js draws the
// list). Before setup, and before the first round, it says how to go on.
(function(){
  "use strict";
  const F = window.Folio, {esc, capital, count} = F;
  const SETUP = "Set up clinical CME", FIRST = "Start my first clinical CME round", REVIEW = "Do my progress review";
  const KEPT = "Your rounds will be kept here, each with your answers and the feedback word for word.";
  const num = (v) => typeof v === "number" && isFinite(v) && v >= 0 ? Math.floor(v) : null;

  // How many cards wait on `day`, as the cards view will count them: the deck's summary says it for the day it
  // was written (`queue`) and the two weeks from then (`queue_ahead`: {from, n: [that day, the next, …]}). Null
  // when it does not. `due_cum` is no substitute: it counts cards of one group that come on different days;
  // only a nought of it is right.
  function waiting(sum, day){
    if (!sum || typeof sum !== "object") return null;
    if (sum.queue && sum.queue.day === day && num(sum.queue.n) !== null) return num(sum.queue.n);
    const isDay = (d) => /^\d{4}-\d{2}-\d{2}$/.test(String(d)), a = sum.queue_ahead;
    if (a && isDay(a.from) && Array.isArray(a.n) && num(a.n[F.daysBetween(a.from, day)]) !== null) return num(a.n[F.daysBetween(a.from, day)]);
    const from = sum.due_from || sum.updated, k = isDay(from) ? F.daysBetween(from, day) : -1;
    return k >= 0 && Array.isArray(sum.due_cum) && k < sum.due_cum.length && num(sum.due_cum[k]) === 0 && num(sum.new) === 0 ? 0 : null;
  }
  // {n, about} for the cards sentence, or null when nothing is known of a deck; n null: a deck, count unknown
  // (`some`: its summary was read, and gives no number for the day)
  function cards(page, sum, day){
    const d = page && page.deck;
    if (!d) return null;
    if (d.home === "page" && sum) { const n = waiting(sum, day); return {n, about: false, some: n === null}; }
    return {n: num(d.cards_due), about: d.as_of !== day};               // as the last save counted them
  }
  function cardsText(c){
    if (c && c.some) return "You have cards to review.";
    if (!c || c.n === null) return "";
    if (c.n === 0) return c.about ? "" : "No cards are due today.";     // none then says nothing of today
    return capital((c.about ? "about " : "") + count(c.n, "card")) + (c.n === 1 ? " is" : " are") + " due today.";
  }
  function roundsText(page){
    const n = num((page.totals || {}).sessions), had = (page.reviews || []).length > 0;
    if (n === null) return "";
    if (had) return capital(count(n, "round")) + " since your last review.";
    return n ? capital(count(n, "round")) + " so far." : "";
  }
  // a day within the coming ten months needs no year
  const soon = (d, day) => F.daysBetween(day, d) < 300 ? F.longDate(d).replace(/ \d{4}$/, "") : F.longDate(d);
  function metaText(page, day){
    const t = page.totals || {}, out = [];
    if (typeof t.mean_score === "number") out.push(`Mean score ${F.fmtScore(t.mean_score)} of\u00a05.`);
    if (page.next_review) out.push(page.next_review <= day ? "Your progress review can be done now." : `Next progress review ${soon(page.next_review, day).replace(/ /g, "\u00a0")}.`);
    return out.join(" ");
  }
  function blockText(page){
    const b = page.block;
    if (!b || !b.name || !num(b.length)) return "";
    const done = num(b.done) || 0, all = num(b.length);
    return b.name + ": " + (done >= all ? `this block of ${all} rounds is finished. The next one starts with your next round.`
      : done ? `${done} of ${all} rounds in this block.` : `a block of ${all} rounds, which starts with your next round.`);
  }
  // "Three focused questions and a case, about 55 minutes."
  function firstRound(page){
    const r = page.round || {}, m = (r.next === "other" && r.other) || r.mix;
    if (!m) return "";
    const kinds = [m.mcqs ? count(+m.mcqs, "multiple-choice question") : "", m.focused ? count(+m.focused, "focused question") : "", m.case ? "a case" : ""].filter(Boolean);
    return kinds.length ? capital(F.list(kinds)) + (num(r.minutes) ? `, about ${num(r.minutes)} minutes` : "") + "." : "";
  }

  function render(root){
    const page = F.state.page, day = F.today();
    if (!page) {
      root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Welcome. It starts with a short talk in Claude.</h1>
        <p class="lead">A few questions about your work and what you want to be better at. Then your first round: real cases, answered in your own words, with feedback written to you.</p>
        ${F.ui.chat(SETUP, {label: "Start in a chat", primary: true})}</div>
        <section class="sec"><h2 class="h2">Sessions</h2><p class="lead">${KEPT}</p></section></div>`;
      return;
    }
    if (!F.state.sessions.length) {
      const what = firstRound(page);
      root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">You are set up. Your first round is waiting.</h1>
        <p class="lead">${esc(what)} You can stop between the questions.</p>
        ${F.ui.chat(FIRST, {label: "Play it in a chat", primary: true, also: `<a class="link" href="#blueprint">Look at what it covers</a>`})}</div>
        <section class="sec"><h2 class="h2">Sessions</h2><p class="lead">${KEPT}</p></section></div>`;
      return;
    }
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1" id="home-line"></h1>
      <div class="actions" id="home-actions"></div>${blockText(page) ? `<p class="meta" id="home-block">${esc(blockText(page))}</p>` : ""}<div id="home-review"></div></div>
      <section class="sec" id="home-sessions"><h2 class="h2">Sessions</h2><div id="sessions-list"></div></section></div>`;
    paintTop();
    const list = F.sessions && F.sessions.renderList;
    if (list) list(F.$("sessions-list"));
    if (page.next_review && page.next_review <= day) F.$("home-review").innerHTML = F.ui.chat(REVIEW, {label: "Do the review in a chat"});
  }
  // The sentence and the button; only what changed is written again, since the count may come a moment later.
  function paintTop(){
    const h = F.$("home-line"), page = F.state.page;
    if (!h || !page) return;
    const day = F.today(), c = atFirst(page, cards(page, F.state.deckSummary || F.local.get(KEPT_COUNT), day));
    const line = [cardsText(c), roundsText(page)].filter(Boolean).join(" ") || "Your sessions.";
    if (h.textContent !== line) h.textContent = line;
    const button = !c ? "" : c.n === 0 && !c.about ? `<a class="link" href="#cards">Open your cards</a>` : `<a class="go" href="#cards">Review cards</a>`;
    const html = button + (metaText(page, day) ? ` <span class="meta">${esc(metaText(page, day))}</span>` : "");
    const box = F.$("home-actions");
    if (box._html !== html) { box._html = html; box.innerHTML = html; }
  }
  // The deck's own count, once the database answers; without it the last save's count stands. Until then no
  // number that may turn out wrong: what this browser read last, else that there are cards.
  const KEPT_COUNT = "cme-count";
  let asked = 0, answered = false;
  const keep = (s) => { F.state.deckSummary = s; F.local.set(KEPT_COUNT, {queue: s.queue, queue_ahead: s.queue_ahead}); };
  function atFirst(page, c){
    if (answered || !c || c.n === null || page.deck.home !== "page" || F.state.deckSummary || F.local.get(KEPT_COUNT)) return c;
    return {n: null, about: false, some: c.n > 0};
  }
  async function askSummary(){
    const d = F.state.page && F.state.page.deck;
    if (!d || d.home !== "page") return;
    const mine = ++asked;
    setTimeout(() => { if (!answered) { answered = true; if (onHome()) paintTop(); } }, 4000);   // no answer: the last save's count
    let s;
    try { s = await F.db.get("deck/summary"); } catch (e) { if (mine === asked) { answered = true; paintTop(); } return; }
    if (mine !== asked) return;
    answered = true;
    if (s) keep(s);
    paintTop();
  }
  const onHome = () => F.router.current && F.router.current.name === "home";

  F.view("home", {title: "", show(arg, root){ render(root); askSummary(); }, refresh(arg, root){ render(root); askSummary(); }});
  // the cards have written a newer one: an answer still on its way is older
  F.on("summary", (s) => { asked++; answered = true; if (s) keep(s); if (onHome()) paintTop(); });
  F.on("visible", () => { if (onHome()) askSummary(); });
  F.on("day", () => { if (onHome()) paintTop(); });
  F.home = {waiting, cards, cardsText, roundsText, metaText, blockText, firstRound};
})();
