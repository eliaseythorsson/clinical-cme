// SPDX-License-Identifier: MIT
// Library: the reading, episodes and figures the feedback of past sessions pointed to, and what each round
// explained of how something works (Under the hood).
//
// Whether an entry is done is kept in the page's own database, in one document of its own (cme/library-done:
// {done: ["<session>|<kind>|<link>", …], updated}), so every device sees the same marks; never in the store.
// The marks of the last six weeks stand with their day in a second, small document (cme/library-recent), which a
// round reads: what is marked as done is not suggested again until they have passed (#815).
// This browser keeps a copy, shown at once and used when the database cannot be reached, and the marks it
// has not taken yet: they go with the next sync. Marks a browser kept before page 5.8.1 are added once.
(function(){
  "use strict";
  const F = window.Folio, {esc} = F;
  const RECENT = "cme/library-recent", REST_DAYS = 42;                   // listen.py: mark_code, DONE_REST_DAYS
  const DOC = "cme/library-done", DONE = "cme-library-done", SYNCED = "cme-library-done-synced", WAITS = "cme-library-done-waits";
  const object = (v) => v && typeof v === "object" && !Array.isArray(v) ? v : {};
  let done = object(F.local.get(DONE)), synced = F.local.get(SYNCED) === 1, waits = object(F.local.get(WAITS)), told = "";
  const key = (x) => [x.session, x.kind, x.link].join("|");
  const withMarks = (list, marks) => list.filter(k => !(k in marks)).concat(Object.keys(marks).filter(k => marks[k]));
  const keep = () => { F.local.set(DONE, done); F.local.set(WAITS, waits); };
  const listOf = (d) => d && Array.isArray(d.done) ? d.done.filter(k => typeof k === "string") : [];

  const code = (k) => { let h = 0x811c9dc5; for (let i = 0; i < k.length; i++) h = Math.imul(h ^ k.charCodeAt(i), 0x01000193); return (h >>> 0).toString(16).padStart(8, "0"); };
  // `sent`: the marks just made (true) or taken back. The first time, every mark there is counts from today.
  const recent = (list, sent) => F.db.change(RECENT, (d) => {
    const day = F.today(), at = {}, was = d ? object(d.done) : {}, out = {};
    for (const on of Object.keys(was).sort()) if (F.daysBetween(on, day) <= REST_DAYS) for (const c of String(was[on]).split(/\s+/).filter(Boolean)) at[c] = on;
    if (!d) for (const k of list) at[code(k)] = day;
    for (const k of Object.keys(sent)) { const c = code(k); if (!sent[k]) delete at[c]; else if (!at[c]) at[c] = day; }
    for (const c of Object.keys(at).sort()) out[at[c]] = out[at[c]] ? out[at[c]] + " " + c : c;
    if (d ? !Object.keys(sent).length : !list.length) return undefined;
    return {done: out, updated: new Date().toISOString()};
  });

  // The database's marks become the page's, with those waiting here made on its latest list: a mark made
  // meanwhile on another device stays. One at a time: of two taps in a row each starts from what the other wrote.
  let turn = Promise.resolve();
  function sync(){
    return turn = turn.then(async () => {
      let sent = {};
      try {
        if (!await F.db.ready()) { told = Object.keys(waits).length ? "This view cannot save to your page: your marks are kept in this browser." : ""; paint(); return; }
        const now = await F.db.change(DOC, (d) => {
          const list = listOf(d);
          sent = Object.assign({}, waits);
          const extra = synced ? [] : Object.keys(done).filter(k => !list.includes(k) && !(k in sent));
          if (!extra.length && !Object.keys(sent).length) return undefined;
          return {done: withMarks(list.concat(extra), sent), updated: new Date().toISOString()};
        });
        await recent(listOf(now), sent);                                  // before the marks stop waiting: a failure sends both again
        for (const k of Object.keys(sent)) if (waits[k] === sent[k]) delete waits[k];
        if (!synced) { synced = true; F.local.set(SYNCED, 1); }
        done = Object.fromEntries(withMarks(listOf(now), waits).map(k => [k, 1]));
        told = "";
      } catch (e) {                                                       // this browser's marks stand, and wait
        told = Object.keys(waits).length ? "Your marks are kept in this browser and saved when the connection is back." : "";
      }
      keep(); paint();
    });
  }
  // a tap shows at once; the database gets it as soon as it can be reached
  function toggle(k){
    const want = !done[k];
    if (want) done[k] = 1; else delete done[k];
    waits[k] = want;
    keep(); paint();
    return sync();
  }

  const items = () => { const l = F.state.page && F.state.page.library; return Array.isArray(l) ? l.filter(x => x && typeof x === "object") : null; };
  const link = (href, html) => `<a class="text-link" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${html}</a>`;
  // An explanation is as long as a page: its text and sources stay in the session document, read when it is
  // opened. The note of an older round has its text in the page file.
  const HOOD = "under_the_hood";                                          // the kind of entry, and the session document's field
  const hoodText = (x) => x.kind === HOOD && typeof x.text === "string" ? x.text : "";
  const minutes = (n) => n > 1 ? "about " + n + " minutes" : "about a minute";
  function sources(list){
    const from = (Array.isArray(list) ? list : []).filter(s => s && typeof s === "object" && s.title);
    return from.length ? `<h3 class="h4">${from.length > 1 ? "Sources" : "Source"}</h3><ul>${from.map(s => {
      const to = F.webLink(s.link), more = [s.by, s.year, s.expert === true ? "Expert opinion" : ""].filter(Boolean).join(". ");
      return `<li>${to ? link(to, esc(s.title)) : esc(s.title)}${more ? ". " + esc(more) : ""}.</li>`; }).join("")}</ul>` : "";
  }
  function explain(fold, x, i){
    const box = fold.querySelector(".read");
    return F.ui.load(box, {say: "Opening the explanation", title: "This explanation could not be read.", text: "Check the connection and try again.",
      run: async (anew) => {
        const r = await F.sessions.load(x.session, anew), h = r.doc && r.doc[HOOD];
        if (!h || typeof h.text !== "string" || !h.text) throw new Error("not read");
        return h;
      },
      draw: (h) => {
        // where the row's own button is far up at the right; on a narrow screen that one stands under the text
        box.innerHTML = F.md(h.text, 2) + sources(h.sources) + `<p class="wide"><button class="link quiet" type="button" id="lib-read-${i}" data-i="${i}"></button></p>`;
        paint();
      }});
  }
  function entry(x, i){
    const listen = x.kind === "listening", fig = x.kind === "figures", hood = x.kind === HOOD, href = hood ? "" : F.webLink(x.link), apple = listen ? F.webLink(x.apple) : "";
    const other = /^https:\/\/pod\.link\//.test(href) ? "Other apps" : /^https:\/\/open\.spotify\.com\//.test(href) ? "Spotify" : "Episode page";
    const what = hood ? ["Under the hood", minutes(x.minutes) + " to read"] : fig ? ["Figure", x.source, x.look ? "Look at: " + x.look : ""] : [listen ? "Listen" : "Read", listen ? x.show : x.section, x.minutes ? "about " + x.minutes + " minutes" : ""];
    const sub = what.concat(x.label || F.nameOf(x.topic)).filter(Boolean).map((t, n) => n ? F.capital(String(t)) : t).join(". ") + ".";
    const title = `<span class="title">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(x.title || href)}</a>` : esc(x.title || "")}</span>`;
    return `<li><div class="row stack entry" id="lib-row-${i}"><span class="body">${title} <span class="sub">${esc(sub)}</span>`
      + (listen && href ? ` <span class="sub lib-links">${apple ? link(apple, "Apple Podcasts") + " " : ""}${link(href, other)}</span>` : "")
      + (hood ? `<details class="more" id="lib-note-${i}"${hoodText(x) ? "" : ` data-explain="${i}"`}><summary>Read the ${hoodText(x) ? "note" : "explanation"}</summary><div class="read">${hoodText(x) ? F.md(x.text, 2) : ""}</div></details>` : "")
      + `</span> <span class="right"><button class="link quiet" type="button" id="lib-done-${i}" data-i="${i}"></button></span></div></li>`;
  }
  // The search and "Not done": what they hide is worked out when one of them changes, so an entry marked as done
  // stays under the thumb.
  let query = "", left_ = false;
  F.hot.keep("library", () => query || left_ ? {query, left: left_} : undefined, (v) => { query = String((v && v.query) || ""); left_ = !!(v && v.left); });
  const KIND = {listening: "listen podcast episode", figures: "figure", reading: "read guideline"};
  function sift(){
    const all = items() || [], words = query.trim().toLowerCase().split(/\s+/).filter(Boolean), titles = {}, status = F.$("lib-found");
    if (!status) return;
    F.state.sessions.forEach(s => { titles[s.id] = F.titleOf(s); });
    let n = 0;
    all.forEach((x, i) => {
      const hay = [x.title, x.show, x.section, x.source, x.look, x.label || F.nameOf(x.topic), x.text, titles[x.session], F.longDate(x.date), x.minutes ? x.minutes + " minutes" : "",
        KIND[x.kind] || "under the hood explanation note"].join(" ").toLowerCase();
      const show = words.every(w => hay.includes(w)) && !(left_ && done[key(x)]);
      if (show) n++;
      F.$("lib-row-" + i).parentNode.hidden = !show;
    });
    document.querySelectorAll("#library-root section.sec").forEach(s => { s.hidden = ![...s.querySelectorAll(".entry")].some(e => !e.parentNode.hidden); });
    F.$("lib-all").setAttribute("aria-pressed", String(!left_)); F.$("lib-left").setAttribute("aria-pressed", String(left_));
    status.textContent = !words.length && !left_ ? "" : n ? F.capital(F.count(n, "entry", "entries")) : words.length ? "Nothing here matches that search." : "Everything here is done.";
  }
  function render(root){
    const all = items();
    if (!all || !all.length) {
      root.innerHTML = `<div class="top"><h1 class="h1">What your rounds give you to read is kept here.</h1><p class="lead">Guidelines, figures and podcast episodes, each one chosen for something you missed, and explanations of how something behind a round works.</p>${!all && F.state.page && F.state.sessions.length ? `<p class="lead">Those from your rounds appear here after your next round.</p>` : ""}</div>`;
      return;
    }
    const titles = {}, groups = [];
    F.state.sessions.forEach(s => { titles[s.id] = F.titleOf(s); });
    all.forEach((x, i) => { if (!groups.length || groups[groups.length - 1].id !== x.session) groups.push({id: x.session, date: x.date, html: ""}); groups[groups.length - 1].html += entry(x, i); });
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Reading, listening and figures.</h1><p class="lead">Everything your rounds have given you, newest session first. <span id="lib-count"></span></p><p class="status" id="lib-status" role="status"></p>
        <div class="finder"><input class="search" type="search" id="lib-q" aria-label="Search your library" placeholder="Search titles, shows or topics" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search">
        <div class="filters" role="group" aria-label="Show"><button type="button" id="lib-all">All</button><button type="button" id="lib-left">Not done</button></div><p class="status" id="lib-found" role="status"></p></div></div>
      ${groups.map(g => { const to = titles[g.id] ? F.router.href("session", g.id) : ""; return `<section class="sec"><div class="sec-head"><h2 class="h2">${esc(F.longDate(g.date))}</h2>${titles[g.id] ? `<span class="aside">${to ? `<a class="text-link" href="${to}">${esc(titles[g.id])}</a>` : esc(titles[g.id])}</span>` : ""}</div><ul class="list">${g.html}</ul></section>`; }).join("")}</div>`;
    F.$("lib-q").value = query;
    F.$("lib-q").addEventListener("input", () => { query = F.$("lib-q").value; sift(); });
    [["lib-all", false], ["lib-left", true]].forEach(([id, v]) => F.$(id).addEventListener("click", () => { left_ = v; sift(); }));
    root.querySelectorAll("details[data-explain]").forEach(d => { const i = +d.getAttribute("data-explain"); d.addEventListener("toggle", () => explain(d, all[i], i), {once: true}); });
    paint(); sift();
  }
  // the marks alone: the button in use keeps the focus, an open note stays open
  function paint(){
    const count = F.$("lib-count"), all = items() || [];
    if (!count) return;
    let left = 0;
    all.forEach((x, i) => {
      const is = !!done[key(x)], as = x.kind === "figures" ? "viewed" : x.kind === HOOD ? "read" : "done";
      if (!is) left++;
      const text = is ? F.capital(as) + ", undo" : "Mark as " + as;
      for (const b of [F.$("lib-done-" + i), F.$("lib-read-" + i)]) {        // the second, under an explanation that is open
        if (!b) continue;
        if (b.textContent !== text) b.textContent = text;
        b.setAttribute("aria-label", text + ": " + (x.title || ""));
      }
      const row = F.$("lib-row-" + i);
      if (row) row.classList.toggle("is-done", is);
    });
    const line = left ? `${left} of ${all.length} not done yet.` : all.length === 1 ? "It is done." : `All ${all.length} are done.`;
    if (count.textContent !== line) count.textContent = line;
    const s = F.$("lib-status");
    if (s.textContent !== told) s.textContent = told;
  }
  const here = () => F.router.current && F.router.current.name === "library";
  F.$("library-root").addEventListener("click", (e) => { const b = e.target.closest ? e.target.closest("[data-i]") : null, x = b && (items() || [])[+b.getAttribute("data-i")]; if (x) toggle(key(x)); });
  // back on the page, or online again: the marks made on other devices since, and those waiting here
  F.on("visible", () => { if (here() || Object.keys(waits).length) sync(); });
  F.on("online", () => { if (here() || Object.keys(waits).length) sync(); });
  F.view("library", {title: "Library", show(arg, root){ render(root); sync().then(() => { if (left_ && here()) sift(); }); }, refresh(arg, root){ render(root); sync(); }});
  F.library = {sync};
})();
