// SPDX-License-Identifier: MIT
// The day's cards (#cards) and the deck's options (#deck).
(function(){
  "use strict";
  const F = window.Folio;
  F.view("cards", {title: "Cards", show(arg, root){ root.innerHTML = `<h1 class="h1">Cards</h1>`; }});
  F.view("deck", {title: "Deck options", show(arg, root){ root.innerHTML = `<div class="top"><a class="link quiet" href="#cards" data-back>Back to cards</a><h1 class="h1">Deck options</h1></div>`; }});
})();
