// SPDX-License-Identifier: MIT
// Last: starts the page. The shell is on the screen already; the page's file is read, then the view
// named in the address is drawn. The database is asked for nothing here.
(function(){
  "use strict";
  const F = window.Folio, S = F.state;
  const byDateDesc = (a, b) => (b.date || "") === (a.date || "") ? (b.id > a.id ? 1 : -1) : (b.date || "") > (a.date || "") ? 1 : -1;
  let text = "", readAt = 0;

  // data/page.json holds everything shown first, already blinded by the engine. No such file: the learner
  // has not set up yet. Any other failure is an error to the learner, never "welcome".
  async function fetchPage(){
    let page = null, legacy = false;
    try { page = await F.files.json("data/page.json"); } catch (e) { if (!e || !e.absent) throw e; }
    if (!page || !Array.isArray(page.sessions)) {
      // A store last saved before the page had its own file: the list of sessions it had then, and
      // nothing else, until the next save writes data/page.json.
      let old = null;
      try { old = await F.files.json("data/index.json"); } catch (e) { if (!e || !e.absent) throw e; }
      if (old && Array.isArray(old.sessions)) { page = {sessions: old.sessions, reviews: old.reviews || []}; legacy = true; }
      else if (page) throw new Error("data/page.json holds no sessions");
    }
    return {page, legacy};
  }
  function take(got){
    const now = JSON.stringify(got.page), same = now === text;
    text = now; readAt = Date.now();
    if (same && F.pageRead) return false;
    S.page = got.page;
    S.sessions = got.page ? got.page.sessions.filter(s => s && typeof s === "object").map(s => Object.assign({}, s)).sort(byDateDesc) : [];
    S.reviews = got.page && Array.isArray(got.page.reviews) ? got.page.reviews.slice().sort((a, b) => (b.date || "") > (a.date || "") ? 1 : -1) : [];
    if (got.legacy) F.notice("This page has been updated. Your past sessions are listed below; your progress and settings appear here again after your next round.", {key: "legacy"});
    else F.notice.clear("legacy");
    corner();
    F.emit("page", S.page);
    return true;
  }
  F.pageFrom(async () => { take(await fetchPage()); });

  // Signing and Inbox, beside Settings: only for a learner whose page file names them
  function corner(){
    const m = (S.page && S.page.maintainer) || {}, links = [["signing", "Signing"], ["inbox", "Inbox"]].filter(([k]) => F.httpsLink(m[k]));
    const here = S.page && S.page.signing_view === true;                 // a signing page of one's own is a view of this one (#841)
    [["corner", "nav"], ["menu-corner", ""]].forEach(([id, cls]) => {
      const box = F.$(id);
      box.querySelectorAll("[data-owner]").forEach(a => a.remove());
      if (here) box.insertAdjacentHTML("afterbegin", `<a data-owner="signing" data-nav="signing"${cls ? ` class="${cls}"` : ""} href="#signing"${F.router.current && F.router.current.name === "signing" ? ' aria-current="page"' : ""}>Signing</a>`);
      box.insertAdjacentHTML("afterbegin", links.map(([k, name]) => `<a data-owner="${k}"${cls ? ` class="${cls}"` : ""} href="${F.esc(F.httpsLink(m[k]))}" target="_blank" rel="noopener noreferrer">${name}</a>`).join(""));
    });
  }

  // Back on the page after a while: a newer page file is taken over quietly. What is being read or typed
  // stays (only a view with `refresh` is drawn again).
  let again = null;
  async function readAgain(){
    if (again || !F.pageRead || Date.now() - readAt < 30000) return;
    const had = !!S.page;
    again = fetchPage().then(got => { if (take(got)) { if (had) F.router.refresh(); else F.router.again(); } }).catch(() => { /* what is shown stands */ }).finally(() => { again = null; });
    await again;
  }

  function connection(){
    const on = typeof navigator === "undefined" || navigator.onLine !== false, was = S.online;
    S.online = on;
    if (on) F.notice.clear("offline");
    else {
      const at = F.router.current;
      F.notice(at && at.name === "cards" ? "You are offline. Go on with the cards already open. Your ratings are saved when you are back, if the page stays open."
        : "You are offline. What is already open can still be read.", {key: "offline"});
    }
    if (on !== was) F.emit(on ? "online" : "offline");
  }
  window.addEventListener("online", connection);
  window.addEventListener("offline", connection);
  F.on("route", () => { if (!S.online) connection(); });

  // The CME day ends at 04:00, also on a page left open; a phone asleep hears of it when it wakes.
  let day = F.today();
  function newDay(){ const d = F.today(); if (d !== day) { day = d; F.emit("day", d); } }
  (function dayTimer(){ setTimeout(() => { newDay(); dayTimer(); }, F.dayLeft() + 500); })();

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") return F.emit("hidden");
    newDay(); connection(); F.emit("visible"); readAgain();
  });

  try { new MutationObserver(F.theme.bar).observe(document.documentElement, {attributes: true, attributeFilter: ["data-theme"]}); } catch (e) { /* the bar keeps its colour */ }
  F.theme.bar();
  F.hot.start();
  connection();
  F.router.start();
})();
