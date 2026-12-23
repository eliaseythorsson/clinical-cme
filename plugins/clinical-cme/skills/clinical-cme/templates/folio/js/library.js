// SPDX-License-Identifier: MIT
// Library: the reading, episodes, figures and notes the feedback of past sessions pointed to.
//
// Whether an entry is done is kept in the page's own database, in one document of its own (cme/library-done:
// {done: ["<session>|<kind>|<link>", …], updated}), so every device sees the same marks; never in the store.
// This browser keeps a copy, shown at once and used when the database cannot be reached, and the marks it
// has not taken yet: they go with the next sync. Marks a browser kept before page 5.8.1 are added once.
(function(){
  "use strict";
  const F = window.Folio, {esc} = F;
  const DOC = "cme/library-done", DONE = "cme-library-done", SYNCED = "cme-library-done-synced", WAITS = "cme-library-done-waits";
  const object = (v) => v && typeof v === "object" && !Array.isArray(v) ? v : {};
  let done = object(F.local.get(DONE)), synced = F.local.get(SYNCED) === 1, waits = object(F.local.get(WAITS)), told = "";
  const key = (x) => [x.session, x.kind, x.link].join("|");
  const withMarks = (list, marks) => list.filter(k => !(k in marks)).concat(Object.keys(marks).filter(k => marks[k]));
  const keep = () => { F.local.set(DONE, done); F.local.set(WAITS, waits); };
  const listOf = (d) => d && Array.isArray(d.done) ? d.done.filter(k => typeof k === "string") : [];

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
  function entry(x, i){
    const listen = x.kind === "listening", fig = x.kind === "figures", hood = x.kind === "under_the_hood", href = hood ? "" : F.webLink(x.link), apple = listen ? F.webLink(x.apple) : "";
    const other = /^https:\/\/pod\.link\//.test(href) ? "Other apps" : /^https:\/\/open\.spotify\.com\//.test(href) ? "Spotify" : "Episode page";
    const what = hood ? ["Under the hood", "a minute to read"] : fig ? ["Figure", x.source, x.look ? "Look at: " + x.look : ""] : [listen ? "Listen" : "Read", listen ? x.show : x.section, x.minutes ? "about " + x.minutes + " minutes" : ""];
    const sub = what.concat(x.label || x.topic).filter(Boolean).map((t, n) => n ? F.capital(String(t)) : t).join(". ") + ".";
    const title = `<span class="title">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(x.title || href)}</a>` : esc(x.title || "")}</span>`;
    return `<li><div class="row stack entry" id="lib-row-${i}"><span class="body">${title} <span class="sub">${esc(sub)}</span>`
      + (listen && href ? ` <span class="sub lib-links">${apple ? link(apple, "Apple Podcasts") + " " : ""}${link(href, other)}</span>` : "")
      + (hood && x.text ? `<details class="more" id="lib-note-${i}"><summary>Read the note</summary><div class="read">${F.md(x.text)}</div></details>` : "")
      + `</span> <span class="right"><button class="link quiet" type="button" id="lib-done-${i}" data-i="${i}"></button></span></div></li>`;
  }
  function render(root){
    const all = items();
    if (!all || !all.length) {
      root.innerHTML = `<div class="top"><h1 class="h1">What your feedback points to is kept here.</h1><p class="lead">Guidelines, figures and podcast episodes, each one chosen for something you missed.</p>${!all && F.state.page && F.state.sessions.length ? `<p class="lead">Those from your rounds appear here after your next round.</p>` : ""}</div>`;
      return;
    }
    const titles = {}, groups = [];
    F.state.sessions.forEach(s => { titles[s.id] = s.title; });
    all.forEach((x, i) => { if (!groups.length || groups[groups.length - 1].id !== x.session) groups.push({id: x.session, date: x.date, html: ""}); groups[groups.length - 1].html += entry(x, i); });
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Reading, listening and figures.</h1><p class="lead">Everything your feedback has pointed to, newest session first. <span id="lib-count"></span></p><p class="status" id="lib-status" role="status"></p></div>
      ${groups.map(g => { const to = titles[g.id] ? F.router.href("session", g.id) : ""; return `<section class="sec"><div class="sec-head"><h2 class="h2">${esc(F.longDate(g.date))}</h2>${titles[g.id] ? `<span class="aside">${to ? `<a class="text-link" href="${to}">${esc(titles[g.id])}</a>` : esc(titles[g.id])}</span>` : ""}</div><ul class="list">${g.html}</ul></section>`; }).join("")}</div>`;
    paint();
  }
  // the marks alone: the button in use keeps the focus, an open note stays open
  function paint(){
    const count = F.$("lib-count"), all = items() || [];
    if (!count) return;
    let left = 0;
    all.forEach((x, i) => {
      const b = F.$("lib-done-" + i), is = !!done[key(x)], seen = x.kind === "figures";
      if (!is) left++;
      if (!b) return;
      const text = is ? (seen ? "Viewed, undo" : "Done, undo") : seen ? "Mark as viewed" : "Mark as done";
      if (b.textContent !== text) b.textContent = text;
      b.setAttribute("aria-label", text + ": " + (x.title || ""));
      F.$("lib-row-" + i).classList.toggle("is-done", is);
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
  F.view("library", {title: "Library", show(arg, root){ render(root); sync(); }, refresh(arg, root){ render(root); sync(); }});
  F.library = {sync};
})();
