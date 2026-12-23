// SPDX-License-Identifier: MIT
// Progress reviews (#reviews) and one of them (#review-<date>).
(function(){
  "use strict";
  const F = window.Folio, {esc} = F;
  let kept = {};
  F.on("page", () => { kept = {}; });
  // {doc} | {missing: true} | {broken: true}; throws when it could not be read
  async function load(date){
    if (kept[date]) return kept[date];
    let r;
    try { const d = await F.files.json("data/reviews/" + encodeURIComponent(date) + ".json"); r = d && typeof d === "object" ? {doc: d} : {broken: true}; }
    catch (e) { if (e && e.absent) r = {missing: true}; else if (e && e.damaged) r = {broken: true}; else throw e; }
    return kept[date] = r;
  }
  const title = (r) => (r && r.title) || "Progress review";

  function render(root){
    const page = F.state.page || {}, reviews = F.state.reviews, next = page.next_review, now = next && next <= F.today();
    const WHAT = "A review looks back over the rounds since the last one: what holds, what keeps slipping, and how you reason.";
    if (!reviews.length) {
      root.innerHTML = `<div class="top"><h1 class="h1">A progress review comes after about six weeks.</h1><p class="lead">It looks back over your rounds: what holds, what keeps slipping, and how you reason.</p>
        ${now ? `<p class="lead">Your first can be done now.</p>${F.ui.chat("Do my progress review", {label: "Do the review in a chat", primary: true})}` : next ? `<p class="lead">Your first is on ${esc(F.longDate(next))}.</p>` : ""}</div>`;
      return;
    }
    const day = next ? F.longDate(next).replace(/ \d{4}$/, (y) => F.daysBetween(F.today(), next) < 300 ? "" : y) : "";
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">${now ? "Your progress review can be done now." : next ? `Your next progress review is on ${esc(day)}.` : "Your progress reviews."}</h1><p class="lead">${WHAT}</p>
      ${now ? F.ui.chat("Do my progress review", {label: "Do the review in a chat", primary: true}) : ""}</div>
      <section class="sec"><h2 class="h2">Past reviews</h2><ul class="list" id="r-list">${reviews.map(r => F.ui.row({href: F.router.href("review", r.date) || null, id: "r-row-" + String(r.date).replace(/[^A-Za-z0-9-]/g, ""), date: F.shortDate(r.date), title: title(r), sub: r.headline})).join("")}</ul></section></div>`;
  }
  F.view("reviews", {title: "Reviews", show(arg, root){ render(root); }, refresh(arg, root){ render(root); }});

  F.view("review", {
    title: (date) => title(F.state.reviews.find(r => r.date === date)),
    show(date, root){
      const r = F.state.reviews.find(x => x.date === date);
      root.innerHTML = `<div class="col"><div class="top"><a class="link quiet" id="r-back" href="#reviews" data-back>All reviews</a><h1 class="h1">${esc(title(r))}</h1><p class="meta">${esc(F.longDate(date))}</p></div><div class="col" id="r-detail"></div></div>`;
      const box = root.querySelector("#r-detail");
      return F.ui.load(box, {say: "Opening the review", title: "This review could not be read.", run: () => load(date), draw: (got) => {
        const text = (got.doc && got.doc.report) || "", head = (r && r.headline) || (got.doc && got.doc.headline) || "";
        const why = got.broken ? "This review's file is damaged and cannot be shown. Tell your assistant: it may be put back from a backup." : !r && got.missing ? "There is no review of this date on your page." : !text ? "Only the summary of this review is stored." : "";
        box.innerHTML = (head ? `<p class="lead">${esc(head)}</p>` : "") + (why ? `<p class="lead"${got.broken ? ' role="alert"' : ""}>${why}</p>` : "") + (text ? `<div class="read">${F.md(text, 1)}</div>` : "");
      }});
    },
  });
  F.reviews = {load};
})();
