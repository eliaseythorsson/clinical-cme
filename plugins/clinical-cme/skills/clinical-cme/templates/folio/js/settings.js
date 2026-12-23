// SPDX-License-Identifier: MIT
// Settings (#preferences: the host keeps #settings for itself).
(function(){
  "use strict";
  const F = window.Folio;
  F.view("preferences", {title: "Settings", show(arg, root){ root.innerHTML = `<h1 class="h1">Settings</h1>`; }});
})();
