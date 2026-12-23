// SPDX-License-Identifier: MIT
// Progress reviews (#reviews) and one of them (#review-<date>).
(function(){
  "use strict";
  const F = window.Folio;
  F.view("reviews", {title: "Reviews", show(arg, root){ root.innerHTML = `<h1 class="h1">Reviews</h1>`; }});
  F.view("review", {title: "Progress review", show(date, root){ root.innerHTML = `<div class="top"><a class="link quiet" href="#reviews" data-back>All reviews</a><h1 class="h1">Progress review</h1></div>`; }});
})();
