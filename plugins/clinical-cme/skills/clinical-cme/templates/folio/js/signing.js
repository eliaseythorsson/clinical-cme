// SPDX-License-Identifier: MIT
// Signing: the claims no physician has signed, one after another, for the learner's own bank (#841). The
// same entries as on a card (js/deck-signing.js, js/deck-count.js), in the same collection of the page's own database, under
// the same rules; js/cards.js changes the cards on a claim when it next reads them.
//
// The order gives the most for the learner's time, and only what is on the screen has been read:
//   1 claims behind their cards      from the cards themselves (`rests_on`)
//   2 claims that decided an answer  named in cards/index.json (`signing_own.answers`), read from the bank
//   3 the others                     the bank's parts, data/bank/<two digits>.json, one at a time
// 2 and 3 need a bank on the page (`signing_own.bank` "page"). For the owner of a signing page of his own
// kind, group 1 is all there is: claims in doubt, and the rest, stay on that page.
// Folio.signing.count() writes how many entries there are and a sum over them (#775): js/cards.js too.
(function(){
  "use strict";
  const F = window.Folio, D = DeckSigning, {esc} = F, $ = F.$;
  const STEP = 10, SETTLE_MS = 600, PARTS = 64;
  const FIELDS = [["statement", "The claim", "area"], ["title", "Source title"], ["body", "Published by"], ["year", "Year"], ["locator", "Where in the source"], ["url", "Source address"], ["fulltext_url", "Full-text address (optional)"]];
  const GROUPS = {cards: "Behind your cards", answers: "Behind an answer", rest: "Everything else"};
  let index = null, own = null, state = null, sigs = [], cards = [], queue = [], listed = new Set(), parts = null, answers = null, shown = STEP, open = null, busy = false, gone = 0;

  // one count at a time, over the entries as the database has them
  const count = () => F.db.change(DeckCount.COUNT, async (was) => {
    const all = await F.db.list("signatures", {fresh: true, ms: 60000});
    if (all.copy) return undefined;
    const now = DeckCount.countOf(all);
    return was && was.count === now.count && was.sum === now.sum ? undefined : Object.assign(now, {at: new Date().toISOString()});
  });
  F.signing = {count: () => count().catch(() => { /* counted at the next visit; until then the list only holds claims back */ })};

  const setUp = (s) => !!s && !s.setting_up && s.since === index.signing;
  // the bank's own word on what it took reaches the page in cards/index.json for a bank of one's own
  const known = (s) => own ? Object.assign({}, s, {own: true, merged: own.merged || null, refused: own.refused || {}}) : s;
  const gates = (c) => c.kind === "dose" || c.kind === "threshold" ? 0 : 1;
  const last = (c) => { const s = D.latest(sigs, c.id); return s && !D.refusal(s, state) ? s : null; };
  // his own Wrong, once it has been read, is settled here by a new entry
  const settled = (c) => { const s = last(c); return s && !(own && s.action === "dispute" && D.stateOf(s, state) !== "new") ? s : null; };
  const stands = (c) => { const s = last(c); return s && D.objects(s) ? "contested" : c.standing; };
  const waits = (c) => !!c.id && !["signed", "withdrawn", "lapsed"].includes(c.standing) && (own || !D.doubted(c)) && !settled(c);

  function behindCards(){
    const at = new Map();
    for (const card of cards) if (card && !card.gone && !card.retired) for (const c of D.claimsOf(card.rests_on) || []) {
      if (!c.id) continue;
      const was = at.get(c.id);
      if (was) { was.cards++; if (String(card.released || "") > was.on) Object.assign(was, {claim: c, on: String(card.released || "")}); } else at.set(c.id, {claim: c, cards: 1, card, on: String(card.released || ""), group: "cards"});
    }
    return [...at.values()].filter(e => waits(e.claim)).sort((a, b) => D.doubted(b.claim) - D.doubted(a.claim) || gates(a.claim) - gates(b.claim) || b.cards - a.cards || (a.claim.id < b.claim.id ? -1 : 1));
  }
  const add = (list) => { for (const e of list) if (!listed.has(e.claim.id)) { listed.add(e.claim.id); queue.push(e); } };
  const partOf = (point) => (parseInt(DeckCount.sha256(String(point).split("#")[0]).slice(-2), 16) % PARTS).toString(16).padStart(2, "0");
  async function readPart(p){
    let doc = null;
    try { doc = await F.files.json(`data/bank/${p}.json`); } catch (e) { if (!e || !e.absent) throw e; }
    const out = [];
    for (const [rel, text] of Object.entries((doc && doc.files) || {})) if (rel.startsWith("claims/")) for (const line of String(text).split("\n")) {
      let c = null;
      try { c = line.trim() ? D.claimsOf([JSON.parse(line)]) : null; } catch (e) { /* a damaged line is not shown */ }
      if (c && c[0].id && waits(c[0])) out.push({claim: c[0], cards: 0});
    }
    return out.sort((a, b) => D.doubted(b.claim) - D.doubted(a.claim) || gates(a.claim) - gates(b.claim));
  }
  // reads on until `n` claims can be shown, or there are no more
  async function fill(n){
    const page = !!own && own.bank === "page";
    while (page && queue.length - gone < n) {
      if (answers === null) answers = (Array.isArray(own.answers) ? own.answers : []).filter(a => a && typeof a.point === "string" && !listed.has(a.id));
      if (answers.length) {
        const p = partOf(answers[0].point), here = new Set(answers.filter(a => partOf(a.point) === p).map(a => a.id)), found = await readPart(p);
        add(found.filter(e => here.has(e.claim.id)).map(e => Object.assign(e, {group: "answers"})));
        answers = answers.filter(a => !here.has(a.id));
        continue;
      }
      if (parts === null) {
        let list = null;
        try { list = await F.files.json("data/bank/bank.json"); } catch (e) { if (!e || !e.absent) throw e; }
        parts = Object.keys((list && list.parts) || {}).filter(p => /^[0-9a-f]{2}$/.test(p)).sort();
      }
      if (!parts.length) return;
      const found = await readPart(parts[0]);              // a part that did not come is asked for again
      parts.shift();
      add(found.map(e => Object.assign(e, {group: "rest"})));
    }
  }
  const more = () => queue.length - gone > shown || !!own && own.bank === "page" && (answers === null || answers.length > 0 || parts === null || parts.length > 0);

  async function read(){
    index = own = state = null; sigs = []; cards = [];
    try { index = await F.files.json("cards/index.json"); } catch (e) { if (!e || !e.absent) throw e; }
    if (!index || typeof index.signing !== "string" || !index.signing) return "off";
    if (!await F.owner()) return "guest";
    own = index.signing_own && typeof index.signing_own === "object" ? index.signing_own : null;
    const s = await F.db.sure("deck/signing");
    if (!setUp(s)) return "off";
    state = known(s);
    const [all, deck] = await Promise.all([F.db.list("signatures", {fresh: true, ms: 60000}), F.db.list("cards", {ms: 60000})]);
    if (all.copy) throw new Error("not confirmed");
    sigs = all; cards = deck;
    queue = []; listed = new Set(); parts = answers = null; gone = 0; shown = STEP; open = null;
    add(behindCards());
    await fill(STEP);
    F.signing.count();
    return "on";
  }

  // ---- what is shown ------------------------------------------------------------------------------------
  const says = {checked: "Read once against its source.", corroborated: "Read alike by separate readers.", contested: "In doubt: it was read differently, or marked wrong. Check it with care: signing settles it."};
  const link = (u, name) => F.httpsLink(u) ? `<a href="${esc(F.httpsLink(u))}" target="_blank" rel="noopener noreferrer">${name}</a>` : "";
  function rowHTML(e, i){
    const c = e.claim, s = D.latest(sigs, c.id), made = settled(c), undo = made && D.stateOf(s, state) === "new";
    const b = (act, name) => `<button class="mini" type="button" id="sg-${act}-${i}" data-i="${i}" data-act="${act}">${name}</button>`;
    const now = s && s.edit && last(c) ? D.edited(c, s.edit) : c;
    const from = [now.source.title, now.source.body, now.source.year, now.locator].filter(Boolean).map(esc).join(" · ");
    const kind = c.kind ? F.capital(c.kind.replace(/_/g, " ")) + ". " : "";
    const note = s && (made || D.refusal(s, state)) ? D.sayState(s, state, c) : kind + (e.cards ? `Behind ${e.cards === 1 ? "one card" : F.words(e.cards) + " cards"}. ` : "") + (says[stands(c)] || "");
    return `<li class="claim" id="sg-row-${i}"><p class="said">${esc(now.statement)}</p><p class="source">${from}${c.anchor ? ` · Find: “${esc(c.anchor)}”` : ""}</p>`
      + `<p class="links">${link(now.url, "Open the source")}${link(now.fulltext_url, "Full text")}</p><p class="note">${esc(note)}</p>`
      + `<div class="row">${undo ? b("undo", "Undo") : made ? "" : b("sign", "Sign") + b("edit", "Edit and sign") + b("dispute", "Wrong") + (own ? b("withdraw", "Reject") : "")}</div>`
      + `<div id="sg-panel-${i}">${open && open.i === i ? panelHTML(e) : ""}</div></li>`;
  }
  function panelHTML(e){
    const act = open.act, step2 = act === "edit" && open.step === 2;
    const head = act === "sign" ? "Sign this claim?" : act === "dispute" ? "Is this claim wrong?" : act === "withdraw" ? "Reject this claim?" : step2 ? "Sign the claim as edited?" : "Edit the claim";
    const text = act === "sign" ? "Signing says that you have read it against its source and that it holds."
      : act === "dispute" ? "No card or answer rests on it until it is settled. Cards on it leave review and are rewritten."
      : act === "withdraw" ? "It is never used again. Cards on it leave review and are rewritten. To have it looked into and mended instead, use Wrong."
      : step2 ? "Signing says that you have read it against its source and that it holds as below." : "Correct what is wrong. When its words change, the cards on it are set aside until they are rewritten or you bring them back.";
    let body = "";
    if (act === "dispute") body = `<div class="stack-form"><label>What the source says, or what is wrong<textarea class="area" id="sg-note" maxlength="${D.NOTE_MAX}">${esc(open.note || "")}</textarea></label></div>`;
    if (act === "edit" && !step2) {
      const v = open.form;
      body = `<div class="stack-form">${FIELDS.map(([k, name, kind]) => `<label>${name}${kind ? `<textarea class="area" id="sg-f-${k}" maxlength="500">${esc(v[k])}</textarea>` : `<input class="input" type="text" id="sg-f-${k}" value="${esc(v[k])}"${k === "year" ? ' inputmode="numeric"' : /url/.test(k) ? ' inputmode="url" autocapitalize="off"' : ""}>`}</label>`).join("")}</div>`;
    }
    if (step2) {
      const c = e.claim, say = (x) => x && typeof x === "object" ? [x.title, x.body, x.year].filter(Boolean).join(", ") : x || "none";
      const names = {statement: "The claim", source: "Source", locator: "Where", url: "Address", fulltext_url: "Full text"};
      body = `<div class="change">${Object.keys(names).filter(k => k in open.edit).map(k => `<p><b>${names[k]}</b><br><s>${esc(say(c[k]))}</s><br>${esc(say(open.edit[k]))}</p>`).join("")}</div>`;
    }
    const go = {sign: "Yes, sign it", dispute: "Mark it wrong", withdraw: "Yes, reject it", edit: step2 ? "Yes, sign it as edited" : "Check the edit"}[act];
    return `<div class="sign-panel" role="group" aria-labelledby="sg-h"><h3 class="h3" id="sg-h" tabindex="-1">${head}</h3><p>${text}</p>${body}`
      + `<div class="actions"><button class="link" type="button" id="sg-go">${go}</button><button class="link quiet" type="button" id="sg-cancel">${step2 ? "Back" : "Cancel"}</button></div><p class="status err" id="sg-err" role="alert"></p></div>`;
  }
  function draw(how){
    const root = $("signing-root");
    if (how === "off" || how === "guest") {
      root.innerHTML = `<div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">${how === "guest" ? "Only the owner of this page can sign here." : "Signing is not set up on this page. To begin, ask for it in a chat: your rounds work the same without it."}</p>${how === "off" ? F.ui.chat("Set up signing on my Clinical CME page", {label: "Set it up in a chat"}) : ""}</div>`;
      return;
    }
    const m = (F.state.page && F.state.page.maintainer) || {}, elsewhere = !own ? link(m.signing, "your signing page") : "";
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">A signature means that you have read the claim against its source and that it holds. It is optional: your rounds and cards never wait for it unless you asked for that.</p><p class="status" id="sg-status" role="status"></p></div>
      <div id="sg-list"></div><div class="actions"><button class="link" type="button" id="sg-more">Show more</button></div>
      <p class="lead" id="sg-end"></p></div>`;
    $("sg-end").innerHTML = elsewhere ? `Claims in doubt, and those no card rests on, are on ${elsewhere}.` : own && own.bank !== "page" ? "These are the claims behind your cards. The others lie in your repository: name one in a chat to go through it." : "";
    paint();
  }
  // Rows keep their numbers, also when one is done: nothing moves under the thumb.
  function paint(){
    const list = $("sg-list");
    if (!list) return;
    let group = null, html = "";
    queue.slice(0, shown + gone).forEach((e, i) => {
      if (e.group !== group) { html += `${group ? "</ul></section>" : ""}<section class="sec"><h2 class="h2">${GROUPS[e.group]}</h2><ul class="list">`; group = e.group; }
      html += rowHTML(e, i);
    });
    list.innerHTML = html ? html + "</ul></section>" : `<p class="lead">Nothing waits for you here.</p>`;
    $("sg-more").hidden = !more();
  }
  const status = (text, err) => { const p = $("sg-status"); if (p) { p.textContent = text; p.classList.toggle("err", !!err); } if (text) F.say(text); };
  function panel(){
    paint();
    const h = $("sg-h");
    if (h) { h.focus({preventScroll: true}); if (h.closest(".sign-panel").scrollIntoView) h.closest(".sign-panel").scrollIntoView({block: "nearest"}); }
  }

  // ---- what is done ---------------------------------------------------------------------------------------
  function begin(i, act){
    const e = queue[i], c = e && e.claim;
    if (!c || busy || (act !== "undo" && settled(c))) return;
    if (act === "undo") return undo(i);
    if (act === "withdraw" && !own) return;
    open = {i, act, step: 1, at: Date.now()};
    if (act === "edit") open.form = Object.fromEntries(FIELDS.map(([k]) => [k, String(Object.assign({}, c, c.source)[k] ?? "")]));
    panel();
  }
  function cancel(){
    if (busy || !open) return;
    if (open.act === "edit" && open.step === 2) { open.step = 1; return panel(); }
    const id = `sg-${open.act}-${open.i}`;
    open = null; paint(); if ($(id)) $(id).focus();
  }
  const fail = (text) => { const p = $("sg-err"); if (p) p.textContent = text; };
  async function go(){
    if (!open || busy || Date.now() - open.at < SETTLE_MS) return;          // the tap that opened it, twice
    const at = open, e = queue[at.i], c = e.claim, act = at.act;
    let more = null;
    if (act === "dispute") {
      at.note = String($("sg-note").value || "").trim().slice(0, D.NOTE_MAX);
      if (!at.note) return fail("Write what is wrong: the claim is read again with your note.");
      more = {note: at.note};
    }
    if (act === "edit" && at.step === 1) {
      for (const [k] of FIELDS) at.form[k] = $("sg-f-" + k).value;
      const {edit, probs} = D.readEdit(c, at.form);
      if (!Object.keys(edit).length) probs.push("Nothing is changed");
      if (probs.length) return fail(probs.join(". ") + ".");
      Object.assign(at, {edit, step: 2, at: Date.now()});
      return panel();
    }
    if (act === "edit") more = {edit: at.edit};
    busy = true; $("sg-go").disabled = true;
    try {
      const s = await F.db.sure("deck/signing");                         // read since? Still set up?
      if (!setUp(s)) { open = null; paint(); return status("Signing is not set up any more, so nothing was signed.", true); }
      state = known(s);
      // tried again: the same entry, so that a first try whose answer was lost does not leave two. It says how
      // the claim stood here: only an entry made on a claim shown as in doubt settles one.
      if (!at.entry || at.said !== JSON.stringify(more)) {
        at.said = JSON.stringify(more);
        at.entry = D.entry(D.objects({action: act}) && e.card || {}, Object.assign({}, c, {standing: stands(c)}), act, more, Date.now(), state, sigs, Math.random().toString(36).slice(2, 10));
        at.entry.sum = DeckCount.sumOf(at.entry);
      }
      await F.db.set("signatures/" + at.entry.id, at.entry);
      sigs.push(at.entry); open = null; gone++;
      await F.signing.count();
      F.emit("signed");
      paint(); status({sign: "Signed.", edit: "Signed as edited.", dispute: "Marked wrong.", withdraw: "Rejected."}[act]);
      if ($(`sg-undo-${at.i}`)) $(`sg-undo-${at.i}`).focus({preventScroll: true});
    } catch (x) { fail("Not saved. Check the connection and try again."); }
    finally { busy = false; if ($("sg-go")) $("sg-go").disabled = false; }
  }
  // The cards an entry has changed already are put back first, each from what the database holds.
  async function undo(i){
    const e = queue[i], s = D.latest(sigs, e.claim.id);
    busy = true;
    try {
      const now = await F.db.sure("deck/signing");
      if (!setUp(now) || D.stateOf(s, state = known(now)) !== "new") { paint(); return status("It has been read, so it cannot be undone. A new entry on the claim replaces it.", true); }
      const all = await F.db.list("cards", {fresh: true, ms: 60000});
      for (const c of all) if (((c && c.signs) || []).some(x => x.sig === s.id)) await F.db.change("cards/" + c.id, (d) => d ? D.unapply([d], s.id)[0] : undefined, {sure: true});
      await F.db.del("signatures/" + s.id);
      sigs = sigs.filter(x => x.id !== s.id); gone--;
      await F.signing.count();
      F.emit("signed");
      paint(); status("Undone.");
      if ($(`sg-sign-${i}`)) $(`sg-sign-${i}`).focus({preventScroll: true});
    } catch (x) { status("Could not undo it. Check the connection and try again.", true); }
    finally { busy = false; }
  }
  async function showMore(){
    if (busy) return;
    busy = true; $("sg-more").disabled = true; status("Reading more claims");
    const first = shown + gone;
    try { await fill(shown + STEP); shown += STEP; paint(); status(""); if ($("sg-sign-" + first)) $("sg-sign-" + first).focus({preventScroll: true}); }
    catch (e) { status("More claims could not be read. Check the connection and try again.", true); }
    finally { busy = false; $("sg-more").disabled = false; }
  }
  $("signing-root").addEventListener("click", (ev) => {
    const b = ev.target.closest ? ev.target.closest("button") : null;
    if (!b) return;
    if (b.id === "sg-go") return go();
    if (b.id === "sg-cancel") return cancel();
    if (b.id === "sg-more") return showMore();
    if (b.hasAttribute("data-act")) begin(+b.getAttribute("data-i"), b.getAttribute("data-act"));
  });
  F.view("signing", {title: "Signing", show: (arg, root) => F.ui.load(root, {say: "Opening your claims", run: read, draw, h: true, title: "Your claims could not be read.", text: "Check the connection and try again. Nothing you have signed is lost."})});
})();
