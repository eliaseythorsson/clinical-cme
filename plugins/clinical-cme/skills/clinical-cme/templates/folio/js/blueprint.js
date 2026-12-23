// SPDX-License-Identifier: MIT
// The blueprint: all areas, one area (#area-<ID>) and the original of a past misconception (#origin-<id>).
(function(){
  "use strict";
  const F = window.Folio;
  F.view("blueprint", {title: "Blueprint", show(arg, root){ root.innerHTML = `<h1 class="h1">Blueprint</h1>`; }});
  F.view("area", {title: "Area", show(id, root){ root.innerHTML = `<div class="top"><a class="link quiet" href="#blueprint" data-back>All areas</a><h1 class="h1">Area</h1></div>`; }});
  F.view("origin", {title: "The case and feedback", show(id, root){ root.innerHTML = `<div class="top"><a class="link quiet" href="#blueprint" data-back>Back to the blueprint</a><h1 class="h1">The case and feedback</h1></div>`; }});
})();
