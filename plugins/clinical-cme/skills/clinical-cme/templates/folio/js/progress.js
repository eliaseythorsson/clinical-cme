// SPDX-License-Identifier: MIT
// Progress: the topics tested, the rounds' scores, recall by topic, the learner's positions.
// Everything here is past: no word of what a coming round will test, and no order that hints at it.
(function(){
  "use strict";
  const F = window.Folio, {esc, capital, count} = F;
  const isNum = (v) => typeof v === "number" && isFinite(v);
  const arr = (v) => Array.isArray(v) ? v.filter(x => x && typeof x === "object") : [];
  const FIRST = 12;                                   // topics shown before "Show all"
  let all = false, open = {};

  const HOW = {aligned: "well calibrated", overconfident: "overconfident", underconfident: "underconfident", confident_error: "sure, and wrong"};
  const calibration = (c) => !c || c === "not_rated" ? "" : HOW[c] || String(c).replace(/_/g, " ");
  const result = (v) => isNum(v) ? F.fmtScore(v) : "–";

  function topic(t, i){
    const last = t.last ? "Last tested " + F.longDate(t.last) : "", cal = calibration(t.calibration), subs = arr(t.subtopics);
    const sub = [last, cal].filter(Boolean).join(", "), title = t.label || F.nameOf(t.id) || "A topic";
    if (!subs.length) return F.ui.row({title, sub, num: result(t.mastery)});
    const key = String(t.id || i);
    return `<li><details class="fold" data-key="${esc(key)}"${open[key] ? " open" : ""}><summary class="row"><span class="body"><span class="title">${esc(title)}</span> <span class="sub">${esc(sub)}</span> <span class="sub under">${capital(count(subs.length, "sub-topic"))}</span></span> <span class="num">${esc(result(t.mastery))}</span></summary>
      <ul class="within">${subs.map(u => F.ui.row({cls: "slim", title: u.label || F.nameOf(u.id) || "A sub-topic", sub: u.last ? "Last tested " + F.longDate(u.last) : "", num: result(u.mastery)})).join("")}</ul></details></li>`;
  }

  // the last twelve rounds as one line, 0 to 5, with the same in words
  function line(scores){
    const W = 342, H = 64, x = (i) => 3 + i * (W - 6) / (scores.length - 1), y = (v) => H - 4 - Math.max(0, Math.min(5, v)) / 5 * (H - 8);
    const pts = scores.map((v, i) => x(i).toFixed(1) + " " + y(v).toFixed(1)), n = scores.length - 1;
    const said = `Your last ${F.words(scores.length)} rounds, the oldest first: ${scores.map(v => F.fmtScore(v)).join(", ")}`;
    return `<svg class="trend" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(said)}"><path d="M3 ${y(5)}H${W - 3}M3 ${y(0)}H${W - 3}" stroke="var(--line)"></path><path d="M${pts.join("L")}" stroke="var(--acc)" stroke-width="2"></path><circle cx="${x(n).toFixed(1)}" cy="${y(scores[n]).toFixed(1)}" r="3.5" fill="var(--acc)"></circle></svg>`;
  }
  function rounds(page){
    const t = page.totals || {}, scores = F.state.sessions.map(s => s.score).filter(isNum).slice(0, 12).reverse(), per = (page.settings || {}).per_week, out = [];
    if (scores.length > 1) out.push(`Your last ${F.words(scores.length)} rounds, from 0 to 5.`);
    if (isNum(t.sessions)) out.push(capital(count(t.sessions, "round")) + (t.since ? " since " + F.longDate(t.since) : " in this period") + (isNum(t.mean_score) ? `, ${F.fmtScore(t.mean_score)} of\u00a05 on average.` : "."));
    if (per) out.push(`Your target is ${F.words(+per)} a week.`);
    return out.length ? `<section class="sec" id="p-rounds"><h2 class="h2">Rounds</h2>${scores.length > 1 ? line(scores) : ""}<p class="lead">${esc(out.join(" "))}</p></section>` : "";
  }
  function flashcards(page){
    const d = page.deck, rows = d ? arr(d.recall) : [];
    if (!d || !(isNum(d.struggling) || rows.length)) return "";
    // on the page itself the count for today is the home view's and the cards'; for an older deck page it stands here
    const n = isNum(d.struggling) ? d.struggling : 0, says = [];
    if (d.home !== "page" && isNum(d.cards_due)) says.push(`About ${d.cards_due} card${d.cards_due === 1 ? "" : "s"} due.`);
    if (n) says.push(`${capital(F.words(n))} card${n === 1 ? " is" : "s are"} struggling (failed several times): their facts come back inside a round, unannounced.`);
    says.push(rows.length ? `Recall is the share of your scheduled reviews${isNum(d.recall_days) ? ` over the last ${d.recall_days} days` : ""} you got right. It does not set when your topics come back.` : "No scheduled reviews yet.");
    return `<section class="sec" id="p-cards"><div class="sec-head"><h2 class="h2">Flashcards</h2><span class="aside">${d.as_of ? "Recall, as of " + esc(F.longDate(d.as_of)) : "Recall"}</span></div><p class="lead" id="cards-note">${esc(says.join(" "))}</p>
      ${rows.length ? `<ul class="list" id="cards-recall">${rows.map(r => F.ui.row({title: r.label || F.nameOf(r.topic) || "Another topic", sub: isNum(r.reviews) ? `${r.reviews} review${r.reviews === 1 ? "" : "s"}` : "", num: isNum(r.recalled) ? r.recalled + "%" : "–"})).join("")}</ul>` : ""}</section>`;
  }
  function positions(page){
    const rows = arr(page.positions);
    if (!rows.length) return "";
    return `<section class="sec" id="p-positions"><h2 class="h2">Your positions</h2><p class="lead">What you hold on a decision where you disagreed with the grading. Rounds on that topic respect it: no question turns on it and you are not marked down for it. Each is listed at your progress review to keep or drop, and lapses after about six months unless you keep it. To take one back, say so in a session.</p>
      <ul class="list" id="positions">${rows.map(p => F.ui.row({title: p.point || p.label || F.nameOf(p.topic) || "One decision", subHTML: `${p.point && (p.label || F.nameOf(p.topic)) ? esc(p.label || F.nameOf(p.topic)) + ". " : ""}<q>${esc(p.text || "")}</q>${p.set ? " Since " + esc(F.longDate(p.set)) + "." : ""}`})).join("")}</ul></section>`;
  }

  function render(root){
    const page = F.state.page || {}, topics = arr(page.topics), t = page.totals || {}, n = isNum(t.topics) ? t.topics : topics.length;
    if (!topics.length) {
      const rest = flashcards(page) + positions(page);
      root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Your results will gather here.</h1><p class="lead">A topic appears once a round has tested it, with your score and how sure you were.</p></div>${rest}</div>`;
      return;
    }
    // the whole blueprint is counted only when it has been read already: this view does not ask for it
    const areas = arr((F.state.blueprint || {}).areas), of = areas.reduce((k, a) => k + arr(a.topics).length, 0);
    const some = all ? topics : topics.slice(0, topics.length > FIRST + 3 ? FIRST : topics.length);
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">${of >= n && of ? `${n} of ${of} topics tested so far.` : `${esc(capital(count(n, "topic")))} tested so far.`}</h1>
      <p class="lead">${isNum(t.mean_mastery) ? `Your latest results average ${F.fmtScore(t.mean_mastery)} of\u00a05. ` : ""}What comes next stays hidden, so each round tests what you know and not what you just looked up. Points you missed are in the feedback of past sessions and come back unannounced.</p></div>
      <section class="sec" id="p-topics"><div class="sec-head"><h2 class="h2">Topics</h2><span class="aside">Most recent first</span></div><ul class="list" id="topics">${some.map(topic).join("")}</ul>
      ${some.length < topics.length ? `<div class="actions"><button class="link" type="button" id="p-all">Show all ${topics.length} topics</button></div>` : ""}</section>
      ${rounds(page)}${flashcards(page)}${positions(page)}</div>`;
    root.querySelectorAll("details.fold").forEach(d => d.addEventListener("toggle", () => { open[d.getAttribute("data-key")] = d.open; }));
    const more = F.$("p-all");
    if (more) more.addEventListener("click", () => {
      all = true; render(root);
      const next = F.$("topics").children[some.length];
      if (next) { next.setAttribute("tabindex", "-1"); next.focus({preventScroll: true}); }
      F.say(`All ${topics.length} topics are shown.`);
    });
  }
  // only when something here has no name yet
  async function named(root){
    const p = F.state.page || {}, ids = arr(p.topics).flatMap(t => [t].concat(arr(t.subtopics))).filter(t => !t.label).map(t => t.id)
      .concat(arr((p.deck || {}).recall).filter(r => !r.label).map(r => r.topic), arr(p.positions).filter(x => !x.label && x.topic).map(x => x.topic));
    if (await F.names(ids) && F.router.current && F.router.current.name === "progress") render(root);
  }
  F.view("progress", {title: "Progress", show(arg, root){ render(root); named(root); }, refresh(arg, root){ render(root); }});
})();
