// SPDX-License-Identifier: MIT
// Signing: the claims no physician has signed, one after another, for the learner's own bank (#841). The
// same entries as on a card (js/deck-signing.js, js/deck-count.js), in the same collection of the page's own database, under
// the same rules; js/cards.js changes the cards on a claim when it next reads them.
//
// The order gives the most for the learner's time, and only what is on the screen has been read:
//   1 doses, thresholds and other figures in use that nobody has signed (#842)   the engine names them
//                                    (`signing_own.use`); from the cards, or read from the bank
//   2 claims a card waits for        cards/to_sign.json: no such card is in the database yet
//   3 claims signed that the bank did not take   as the bank has them now (`signing_own.refused`)
//   4 claims behind their cards      from the cards themselves (`rests_on`)
//   5 claims that decided an answer  named in cards/index.json (`signing_own.answers`), read from the bank
//   6 the others                     the bank's parts, data/bank/<two digits>.json, one at a time
// What is read from the bank needs a bank on the page (`signing_own.bank` "page"): of one in a repository
// only what a card holds is shown. For the owner of a signing page of his own kind, group 4 is all there
// is: claims in doubt, and the rest, stay on that page.
// Folio.signing is how both scripts write entries: js/cards.js has no way of its own.
(function(){
  "use strict";
  const F = window.Folio, D = DeckSigning, {esc} = F, $ = F.$;
  const STEP = 10, SETTLE_MS = 600, PARTS = 64;
  const FIELDS = [["statement", "The claim", "area"], ["title", "Source title"], ["body", "Published by"], ["year", "Year"], ["locator", "Where in the source"], ["url", "Source address"], ["fulltext_url", "Full-text address (optional)"]];
  const GROUPS = {use: "Doses and thresholds in use, not signed", waits: "Cards wait for these", again: "Not taken by your bank", cards: "Behind your cards", answers: "Behind an answer", rest: "Everything else"};
  let index = null, own = null, state = null, sigs = [], cards = [], queue = [], listed = new Set(), parts = null, answers = null, uses = [], later = [], shown = STEP, open = null, busy = false, gone = 0;

  // ---- the entries, for this view and for js/cards.js -------------------------------------------------------
  // One turn at a time for whatever writes an entry, or changes cards by one: an Undo never overtakes the
  // carrying out of what it undoes. Nothing inside a turn may wait for another turn (count() is one).
  let line = Promise.resolve(), asked = false;
  const turn = (fn) => { const p = line.then(fn); line = p.catch(() => {}); return p; };
  // An entry that was undone here, or was said not to be saved, may land late all the same. This browser
  // remembers it, and it is taken out again instead of being shown, carried out or counted.
  const REFUSED = "cme-no-signature-", no = new Set();
  const refused = (id) => no.has(id) || F.local.get(REFUSED + id) === true;
  const refuse = (id) => { no.add(id); F.local.set(REFUSED + id, true); };
  const accept = (id) => { no.delete(id); F.local.del(REFUSED + id); };
  const takeOut = async (id) => { await F.db.del("signatures/" + id); F.local.del(REFUSED + id); };
  const counted = () => F.db.change(DeckCount.COUNT, async (was) => {
    const all = await F.db.list("signatures", {fresh: true, ms: 60000}), stay = [];
    if (all.copy) return undefined;
    for (const s of all) if (refused(s.id)) await takeOut(s.id); else stay.push(s);
    const now = DeckCount.countOf(stay);
    return was && was.count === now.count && was.sum === now.sum ? undefined : Object.assign(now, {at: new Date().toISOString()});
  });
  const tryCount = () => counted().catch(() => { /* counted at the next visit; until then the list only holds claims back */ });
  const count = () => { if (asked) return line; asked = true; return turn(() => { asked = false; return tryCount(); }); };
  const summed = (s) => Object.assign({}, s, {sum: DeckCount.sumOf(s)});
  async function put(s){
    try { await F.db.set("signatures/" + s.id, s); }
    catch (e) {
      refuse(s.id);                                        // unless a later try is taken, it goes when it lands
      if (e && e.late) e.call().then(() => turn(() => refused(s.id) ? tryCount() : null), () => {});
      throw e;
    }
    accept(s.id);
  }
  // A new entry, in the caller's turn. `at.entry` is kept for another try: the same entry, so that a first try
  // whose answer was lost does not leave two, but a new one (`make(state)`) once a preparation has read the
  // page since: it takes what is dated later than its last reading. The same when it read during the write.
  async function save(at, state, make){
    if (at.entry && DeckSigning.stateOf(at.entry, state) !== "new") { refuse(at.entry.id); at.entry = null; }
    if (!at.entry) at.entry = summed(make(state));
    for (let i = 0; ; i++) {
      const s = at.entry;
      await put(s);
      const now = i < 2 ? await F.db.sure("deck/signing").catch(() => null) : null;
      if (!now || DeckSigning.stateOf(s, now) === "new") return s;
      refuse(s.id); at.entry = summed(make(now));
    }
  }
  // Fields of an entry that is still there; null when it is not (undone meanwhile, in another window too).
  const mark = (s, fields) => F.db.change("signatures/" + s.id, (now) => now ? summed(Object.assign({}, now, fields)) : undefined, {sure: true});
  // The cards first: an entry left on cards put back is carried out again, one gone never is.
  async function takeBack(s, cardsBack){
    await mark(s, {done: false});
    await cardsBack();
    refuse(s.id);
    await F.db.del("signatures/" + s.id);
  }
  F.signing = {turn, count, save, mark, takeBack, refused};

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
  // A dose or threshold behind a card is in use, whatever the engine named; the others it names. One in doubt is not.
  const used = () => new Set((own && Array.isArray(own.use) ? own.use : []).map(a => a && a.id));
  const inUse = (c, named) => !!own && !D.doubted(c) && stands(c) !== "contested" && (named.has(c.id) || gates(c) === 0);
  const claimOf = (c) => (D.claimsOf([c]) || [])[0];
  // what cards wait for that are not here yet: they come once their claims are signed
  async function waitedFor(){
    if (!own || !own.waits) return [];
    let doc = null;
    try { doc = await F.files.json("cards/to_sign.json"); } catch (e) { if (!e || !e.absent) throw e; }
    return (doc && Array.isArray(doc.claims) ? doc.claims : []).map(c => ({claim: claimOf(c), cards: c.cards || 1, group: "waits"})).filter(e => e.claim && waits(e.claim));
  }
  // signed on words that have changed since: shown as the bank has them, or they could never be signed
  const notTaken = () => sigs.filter(s => D.latest(sigs, s.claim) === s).map(s => D.refusal(s, state)).filter(r => r && r.claim)
    .map(r => ({claim: claimOf(r.claim), cards: 0, group: "again"})).filter(e => e.claim && waits(e.claim));
  // reads on until `n` claims can be shown, or there are no more
  async function fill(n){
    const page = !!own && own.bank === "page";
    while (queue.length - gone < n) {
      if (page && uses.length) {                           // in use, and on no card here
        const p = partOf(uses[0].point), here = new Set(uses.filter(a => partOf(a.point) === p).map(a => a.id)), found = await readPart(p);
        add(found.filter(e => here.has(e.claim.id) && inUse(e.claim, here)).map(e => Object.assign(e, {group: "use"})));
        uses = uses.filter(a => !here.has(a.id));
        continue;
      }
      if (later.length) { add(later); later = []; continue; }
      if (!page) return;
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
  const more = () => queue.length - gone > shown || later.length > 0 || !!own && own.bank === "page" && uses.length > 0 || !!own && own.bank === "page" && (answers === null || answers.length > 0 || parts === null || parts.length > 0);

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
    sigs = all.filter(s => !refused(s.id)); cards = deck;
    queue = []; listed = new Set(); parts = answers = null; uses = later = []; gone = 0; shown = STEP; open = null;
    // the bank's present words before those on a card
    const behind = behindCards(), waiting = await waitedFor(), named = used(), now = new Map(notTaken().map(e => [e.claim.id, e.claim]));
    for (const e of behind.concat(waiting)) if (now.has(e.claim.id)) e.claim = now.get(e.claim.id);
    add(behind.filter(e => inUse(e.claim, named)).map(e => Object.assign(e, {group: "use"})));
    uses = own && Array.isArray(own.use) ? own.use.filter(a => a && typeof a.point === "string" && !listed.has(a.id) && !settled(a)) : [];
    later = waiting.concat(notTaken(), behind.filter(e => e.group !== "use"));
    await fill(STEP);
    F.signing.count();
    return "on";
  }

  // ---- what is shown ------------------------------------------------------------------------------------
  const says = {checked: "Checked against its source in one round.", corroborated: "Read alike by separate readers.", contested: "In doubt: it was read differently, or marked wrong. Check it with care: signing settles it."};
  const link = (u, name) => F.httpsLink(u) ? `<a href="${esc(F.httpsLink(u))}" target="_blank" rel="noopener noreferrer">${name}</a>` : "";
  function rowHTML(e, i){
    const c = e.claim, s = D.latest(sigs, c.id), made = settled(c), undo = made && D.stateOf(s, state) === "new";
    const b = (act, name) => `<button class="mini" type="button" id="sg-${act}-${i}" data-i="${i}" data-act="${act}">${name}</button>`;
    const now = s && s.edit && last(c) ? D.edited(c, s.edit) : c;
    const from = [now.source.title, now.source.body, now.source.year, now.locator].filter(Boolean).map(esc).join(" · ");
    const kind = c.kind ? F.capital(c.kind.replace(/_/g, " ")) + ". " : "";
    const note = s && (made || D.refusal(s, state)) ? D.sayState(s, state, c) : kind + (e.group === "waits" ? `${e.cards === 1 ? "One card waits" : F.capital(F.words(e.cards)) + " cards wait"} for it. ` : e.cards ? `Behind ${e.cards === 1 ? "one card" : F.words(e.cards) + " cards"}. ` : "") + (e.group === "use" && !e.cards ? "An answer rested on it. " : "") + (e.group === "use" && stands(c) === "checked" ? "Two helpers read it separately, in one round, and agreed." : says[stands(c)] || "");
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
      root.innerHTML = `<div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">${how === "guest" ? "Only the owner of this page can sign here." : F.state.page && F.state.page.signing_view === true ? "Signing is not on yet. It is set up by itself after a round, or at once if you ask for it in a chat. Your rounds work the same without it." : "Signing is not set up on this page. To begin, ask for it in a chat: your rounds work the same without it."}</p>${how === "off" ? F.ui.chat("Set up signing on my Clinical CME page", {label: "Set it up in a chat"}) : ""}</div>`;
      return;
    }
    const m = (F.state.page && F.state.page.maintainer) || {}, elsewhere = !own ? link(m.signing, "your signing page") : "";
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">A signature means that you have read the claim against its source and that it holds. Signing is yours to do, and your responsibility. Your rounds never wait for it. A signature can release a card that waits.</p><p class="status" id="sg-status" role="status"></p></div>
      <div id="sg-list"></div><div class="actions"><button class="link" type="button" id="sg-more">Show more</button></div>
      <p class="lead" id="sg-end"></p></div>`;
    $("sg-end").innerHTML = elsewhere ? `Claims in doubt, and those no card rests on, are on ${elsewhere}.` : own && own.bank !== "page" ? "These are the claims your cards rest on or wait for. The others lie in your repository, also a dose that decided an answer and is on no card: name one in a chat to go through it." : "";
    paint();
  }
  // Rows keep their numbers, also when one is done: nothing moves under the thumb.
  function paint(){
    const list = $("sg-list");
    if (!list) return;
    let group = null, html = "";
    queue.slice(0, shown + gone).forEach((e, i) => {
      if (e.group !== group) { html += `${group ? "</ul></section>" : ""}<section class="sec"><h2 class="h2">${GROUPS[e.group]}</h2>${e.group === "use" ? `<p class="lead">Two helpers read each one separately and agreed, so your rounds and cards use it. No physician has checked it. A figure of another kind that needs a signature stands here too.</p>` : ""}<ul class="list">`; group = e.group; }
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
    if (open.entry) F.signing.count();                                   // one said not to be saved: out, should it be there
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
      const off = await turn(async () => {
        const s = await F.db.sure("deck/signing");                       // read since? Still set up?
        if (!setUp(s)) return true;
        state = known(s);
        if (at.said !== JSON.stringify(more)) { at.said = JSON.stringify(more); at.entry = null; }
        // it says how the claim stood here: only an entry made on a claim shown as in doubt settles one
        const shown = Object.assign({}, c, {standing: stands(c)});
        await save(at, state, (now) => D.entry(D.objects({action: act}) && e.card || {}, shown, act, more, Date.now(), now, sigs, Math.random().toString(36).slice(2, 10)));
        await tryCount();
      });
      if (off) { open = null; paint(); return status("Signing is not set up any more, so nothing was signed.", true); }
      sigs.push(at.entry); open = null; gone++;
      F.emit("signed");
      paint(); status({sign: "Signed.", edit: "Signed as edited.", dispute: "Marked wrong.", withdraw: "Rejected."}[act]);
      if ($(`sg-undo-${at.i}`)) $(`sg-undo-${at.i}`).focus({preventScroll: true});
    } catch (x) { fail("Not saved. Check the connection and try again."); }
    finally { busy = false; if ($("sg-go")) $("sg-go").disabled = false; }
  }
  // The cards an entry has changed already are put back first, each from what the database holds.
  async function undo(i){
    const e = queue[i], s = D.latest(sigs, e.claim.id), back = [];
    busy = true; status("Undoing it");                                    // its cards may still be on their way
    try {
      const late = await turn(async () => {
        const now = await F.db.sure("deck/signing");
        if (!setUp(now) || D.stateOf(s, state = known(now)) !== "new") return true;
        await takeBack(s, async () => {
          const all = await F.db.list("cards", {fresh: true, ms: 60000});
          if (all.copy) throw new Error("not confirmed");
          for (const c of all) if (((c && c.signs) || []).some(x => x.sig === s.id)) {
            await F.cardTurn(() => F.db.change("cards/" + c.id, (d) => d ? D.unapply([d], s.id)[0] : undefined, {sure: true}));
            back.push(c.id);
          }
        });
        await tryCount();
      });
      if (late) { paint(); return status("It has been read, so it cannot be undone. A new entry on the claim replaces it.", true); }
      sigs = sigs.filter(x => x.id !== s.id); gone--;
      F.emit("signed", {back, undone: e.claim.id});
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
