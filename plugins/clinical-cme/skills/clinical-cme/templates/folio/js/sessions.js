// SPDX-License-Identifier: MIT
// The list of sessions on home (Folio.sessions.renderList) and one session (#session-<id>).
(function(){
  "use strict";
  const F = window.Folio;
  F.sessions = {renderList(root){ root.innerHTML = `<ul class="list">${F.state.sessions.map(s => F.ui.row({href: F.router.href("session", s.id), id: "s-row-" + s.id, date: F.shortDate(s.date), title: s.title, num: F.fmtScore(s.score)})).join("")}</ul>`; }};
  F.view("session", {title: "Session", show(id, root){ const s = F.state.sessions.find(x => x.id === id); root.innerHTML = `<div class="top"><a class="link quiet" href="#" data-back>All sessions</a><h1 class="h1">${F.esc(s ? s.title : "Session")}</h1></div>`; }});
})();
