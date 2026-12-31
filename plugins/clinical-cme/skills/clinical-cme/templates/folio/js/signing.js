// SPDX-License-Identifier: MIT
// Signing: the claims no physician has signed, one after another, for the learner's own bank (#841). The
// same entries as on a card (js/deck-signing.js, js/deck-count.js), in the same collection of the page's own database, under
// the same rules; js/cards.js changes the cards on a claim when it next reads them.
//
// The order gives the most for the learner's time, and only what is on the screen has been read:
//   1 doses, thresholds and other figures in use that nobody has signed (#842)   as the engine lists
//                                    them, in full, in cards/to_sign.json (`use`): its close counts the same
//   2 claims a card waits for        the same file (`claims`): no such card is in the database yet
//   3 claims signed that the bank did not take   as the bank has them now (`signing_own.refused`)
//   4 claims behind their cards      from the cards themselves (`rests_on`)
//   5 claims that decided an answer  named in cards/index.json (`signing_own.answers`), read from the bank
//   6 the others                     the bank's parts, data/bank/<two digits>.json, one at a time
// With the whole bank of a private repository listed beside the page (js/signing-list.js: data/signing/, made
// by the weekly job, #775) the order is the owner's: in use and unsigned; claims in doubt, with every reading;
// claims that cards wait for; what the bank did not take; edits suggested from his comments; then the rest.
// Any claim can be found there, a signed one too, by words, area, kind or standing. The engine's list alone says
// what is in use, and the bank's own word on a claim goes before a card's. An entry made here holds the digest of
// the words that were on the screen (`seen.digest`): it counts for those words and no others.
// signatures/<id> is not all this view writes: private/<claim id> {id, claim, point, passage, comments: [{at, text}],
// updated} is his alone, and suggestions/<id> (the comment review's) gets his answer.
// proposals/<id> {id, action, text, at} is his answer to a decision point proposed to him (#808; signing_list.py says
// who carries it on). The list names those that wait; a page without the list, or a list without them, shows none.
// 5 and 6 need a bank on the page (`signing_own.bank` "page"). For the owner of a signing page of his own kind, group 4 is all there
// is: claims in doubt, and the rest, stay on that page.
// Folio.signing is how both scripts write entries: js/cards.js has no way of its own.
(function(){
  "use strict";
  const F = window.Folio, D = DeckSigning, {esc} = F, $ = F.$;
  const STEP = 10, SETTLE_MS = 600, PARTS = 64, PASSAGE_MAX = 8000;
  const FIELDS = [["statement", "The claim", "area"], ["title", "Source title"], ["body", "Published by"], ["year", "Year"], ["locator", "Where in the source"], ["url", "Source address"], ["fulltext_url", "Full-text address (optional)"]];
  const GROUPS = {use: "Doses and thresholds in use, not signed", doubt: "In doubt", waits: "Cards wait for these", suggested: "Suggested from your comments", found: "Found", again: "Not taken by your bank", cards: "Behind your cards", answers: "Behind an answer", rest: "Everything else"};
  let index = null, own = null, state = null, sigs = [], cards = [], queue = [], listed = new Set(), parts = null, answers = null, shown = STEP, open = null, busy = false, gone = 0;
  // with the list: the list, what the engine names, his notes and the suggestions, what is still to be read, the
  // claims the page's other files hold, what is looked for, and what was typed and not saved
  let list = null, named = null, priv = new Map(), suggs = [], plan = [], held = new Map(), steps = null, find = {}, drafts = {}, looking = 0;
  // his answers by the proposal's id, the claims behind those he opened, and the one he is rewording
  let points = [], replies = new Map(), behindPoint = new Map(), wording = null;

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
    const now = DeckCount.countOf(stay), kept = list ? [...priv.values()].filter(p => String(p.passage || "").trim()).length : was && was.passages;
    if (kept) now.passages = kept;                         // so that a preparation knows whether to read them
    return was && was.count === now.count && was.sum === now.sum && (was.passages || 0) === (now.passages || 0) ? undefined : Object.assign(now, {at: new Date().toISOString()});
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
  // through this time the bank, as the list has it, holds what was signed here: its word stands from then on
  const inList = (s) => !!list && !!list.merged && Date.parse(s.at) <= Date.parse(list.merged);
  const last = (c) => { const s = D.latest(sigs, c.id); return s && !D.refusal(s, state) && !(c.list && (inList(s) || D.stateOf(s, state) === "merged")) ? s : null; };
  // a claim of the list with what the bank has taken from here since the list was made
  function asIs(c){
    const s = D.latest(sigs, c.id);
    if (!s || inList(s) || D.refusal(s, state) || D.stateOf(s, state) !== "merged") return c;
    const day = String(s.at).slice(0, 10);
    return s.action === "edit" ? Object.assign(D.edited(c, s.edit || {}), {signed: day}) : Object.assign({}, c, s.action === "sign" ? {standing: "signed", signed: day} : {standing: s.action === "dispute" ? "contested" : "withdrawn"});
  }
  // his own Wrong, once it has been read, is settled here by a new entry
  const settled = (c) => { const s = last(c); return s && !((own || list) && s.action === "dispute" && D.stateOf(s, state) !== "new") ? s : null; };
  const stands = (c) => { const s = last(c); return s && D.objects(s) ? "contested" : c.standing; };
  const waits = (c) => !!c.id && !["signed", "withdrawn", "lapsed"].includes(c.standing) && (own || list || !D.doubted(c)) && !settled(c);

  function behindCards(){
    const at = new Map();
    for (const card of cards) if (card && !card.gone && !card.retired) for (const c of D.claimsOf(card.rests_on) || []) {
      if (!c.id) continue;
      const was = at.get(c.id);
      if (was) { was.cards++; was.aside = was.aside && !!card.suspended; if (String(card.released || "") > was.on) Object.assign(was, {claim: c, on: String(card.released || "")}); } else at.set(c.id, {claim: c, cards: 1, card, aside: !!card.suspended, on: String(card.released || ""), group: "cards"});
    }
    return [...at.values()].filter(e => waits(e.claim)).sort((a, b) => D.doubted(b.claim) - D.doubted(a.claim) || gates(a.claim) - gates(b.claim) || b.cards - a.cards || (a.claim.id < b.claim.id ? -1 : 1));
  }
  const add = (list) => { for (const e of list) if (!listed.has(e.claim.id)) { listed.add(e.claim.id); queue.push(e); } };
  const partOf = (point) => (parseInt(DeckCount.sha256(String(point).split("#")[0]).slice(-2), 16) % PARTS).toString(16).padStart(2, "0");
  // what puts a claim in doubt goes with it: only what is on the screen is settled by a signature
  const doubtful = (c, differ, disputes) => Object.assign(c, {differ: (differ || []).filter(r => r && typeof r.date === "string"), disputes: (disputes || []).filter(d => typeof d === "string")});
  const lines = (text) => String(text || "").split("\n").map(t => { try { return t.trim() ? JSON.parse(t) : null; } catch (e) { return null; } }).filter(x => x && typeof x === "object");
  let disputes = null;                                     // of a bank on the page: {claim id: [day]}
  async function disputedHere(){
    if (disputes) return disputes;
    let doc = null;
    try { doc = await F.files.json(`data/bank/${partOf("candidates")}.json`); } catch (e) { if (!e || !e.absent) throw e; }
    const out = {};
    for (const x of lines(doc && doc.files && doc.files["candidates/disputed.jsonl"])) (out[x.claim] = out[x.claim] || []).push(x.date);
    return disputes = out;
  }
  async function readPart(p){
    let doc = null;
    try { doc = await F.files.json(`data/bank/${p}.json`); } catch (e) { if (!e || !e.absent) throw e; }
    const out = [], files = Object.entries((doc && doc.files) || {}), differ = {};
    for (const [rel, text] of files) if (rel.startsWith("readings/")) for (const x of lines(text)) if (x.verdict === "disagree") (differ[x.claim] = differ[x.claim] || []).push({date: x.date, says: x.says});
    for (const [rel, text] of files) if (rel.startsWith("claims/")) for (const raw of lines(text)) {
      const c = (D.claimsOf([raw]) || [])[0];                // a damaged line is not shown
      if (c && c.id && waits(c)) out.push({claim: doubtful(c, differ[c.id], D.doubted(c) ? (await disputedHere())[c.id] : []), cards: 0});
    }
    return out.sort((a, b) => D.doubted(b.claim) - D.doubted(a.claim) || gates(a.claim) - gates(b.claim));
  }
  const claimOf = (c) => (D.claimsOf([c]) || [])[0];
  // the engine's two lists: what is in use and unsigned, and what cards wait for that are not here yet
  async function engineLists(){
    if (!named.waits && !named.use) return {use: [], waiting: []};
    let doc = null;
    try { doc = await F.files.json("cards/to_sign.json"); } catch (e) { if (!e || !e.absent) throw e; }
    const rows = (k, group) => (doc && Array.isArray(doc[k]) ? doc[k] : []).map(c => ({claim: claimOf(c), cards: +c.cards || 0, answer: c.answer === true, group})).filter(e => e.claim && waits(e.claim));
    return {use: rows("use", "use"), waiting: rows("claims", "waits").map(e => Object.assign(e, {cards: e.cards || 1}))};
  }
  // signed on words that have changed since: shown as the bank has them, or they could never be signed
  const notTaken = () => sigs.filter(s => D.latest(sigs, s.claim) === s).map(s => D.refusal(s, state)).filter(r => r && r.claim)
    .map(r => { const c = claimOf(r.claim); return {claim: c && doubtful(c, r.claim.differ, r.claim.disputes), cards: 0, group: "again"}; }).filter(e => e.claim && waits(e.claim));
  // ---- the list of a bank in a repository -----------------------------------------------------------------------
  const openSugg = (id) => suggs.filter(x => x.claim === id && x.status === "open" && !sigs.some(s => s.suggestion === x._id));
  const idsOf = (rows) => (Array.isArray(rows) ? rows : []).map(a => a && a.id).filter(id => typeof id === "string");
  const from = (a, b) => Array.from({length: Math.max(0, b - a)}, (_, i) => a + i);
  // everything in the owner's order; read ten at a time
  function browse(){
    const {behind, waiting, use} = steps, again = sigs.filter(s => D.latest(sigs, s.claim) === s && D.refusal(s, state)).map(s => s.claim);
    plan = [{group: "use", ids: use.map(e => e.claim.id)}, {group: "doubt", places: from(0, list.doubt)}, {group: "waits", ids: waiting.map(e => e.claim.id)},
      {group: "again", ids: again}, {group: "suggested", ids: [...new Set(suggs.map(x => x.claim))].filter(id => openSugg(id).length)},
      {group: "cards", ids: behind.map(e => e.claim.id)}, {group: "answers", ids: idsOf(named.answers)}, {group: "rest", places: from(list.doubt, list.signed)}];
  }
  function claimIn(raw){
    const c = (D.claimsOf([raw]) || [])[0];
    return c && c.id ? asIs(Object.assign(c, {list: true, signed: raw.signed, agree: raw.agree || 0, differ: (raw.readings || raw.differ || []).filter(r => r.verdict !== "agree"), disputes: raw.disputes || [], readings: raw.readings || [], edited: raw.edited, comments: raw.comments || []})) : null;
  }
  const fits = (group, c) => group === "found" || (group === "suggested" ? c.standing !== "withdrawn" : waits(c) && !(group === "use" && (stands(c) === "contested" || !read2(c))));
  // the two readings that agreed were of the words the engine names: of other words in the bank they say nothing
  const read2 = (c) => { const e = steps.use.find(x => x.claim.id === c.id); return !!e && (!c.list || !e.claim.kind || DeckCount.exactOf(e.claim) === DeckCount.exactOf(c)); };
  async function fillList(n){
    while (queue.length - gone < n && plan.length) {
      const p = plan[0], at = p.at || 0, some = (p.places || p.ids).slice(at, at + STEP);
      if (!some.length) { plan.shift(); continue; }
      const known = p.places ? null : await list.places(some), got = new Map();
      for (const raw of await list.claims(p.places ? some : some.map(id => known[id]).filter(x => x !== undefined))) { const c = raw && claimIn(raw); if (c) got.set(c.id, c); }
      if (plan[0] !== p) return;                            // something else is looked for by now
      for (const id of p.places ? got.keys() : some) {
        const h = held.get(id), c = got.get(id) || (h && h.claim);
        if (!c || listed.has(id) || !fits(p.group, c)) continue;
        listed.add(id); queue.push({claim: c, group: p.group, cards: h ? h.cards : 0, answer: !!h && h.answer, card: h && h.card});
      }
      p.at = at + STEP;
    }
  }
  const wanted = () => !!(find.text || find.area || find.kind || find.stand);
  // what is looked for, or everything again
  async function look(){
    if (busy) return;
    const mine = ++looking;
    status(wanted() ? "Looking" : "");
    try {
      const some = find.text ? await list.search(find.text) : null;
      if (mine !== looking) return;
      queue = []; listed = new Set(); gone = 0; shown = STEP; open = null;
      if (wanted()) plan = [{group: "found", places: list.pick(some, find)}]; else browse();
      const n = wanted() ? plan[0].places.length : 0;
      await fillList(STEP);
      if (mine !== looking) return;
      GROUPS.found = n ? F.capital(F.count(n, "claim")) + " found" : "Found";
      paint(); status(wanted() && !n ? "No claim fits. Withdrawn claims, and those of a replaced guideline, are not listed." : "");
      if (n) F.say(GROUPS.found + ".");
    } catch (e) { if (mine === looking) lost(e); }
  }
  // a list made anew while the page stood open is read from its start
  function lost(e){
    if (e && e.renewed) { status("The list has just been made anew. Opening it again"); return setTimeout(() => F.router.again(), 1200); }
    status("The claims could not be read. Check the connection and try again.", true);
  }
  // reads on until `n` claims can be shown, or there are no more
  async function fill(n){
    if (list) return fillList(n);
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
  const more = () => queue.length - gone > shown || list && plan.length > 0 && !(plan.length === 1 && (plan[0].at || 0) >= (plan[0].places || plan[0].ids).length) || !list && !!own && own.bank === "page" && (answers === null || answers.length > 0 || parts === null || parts.length > 0);

  async function read(){
    index = own = state = list = disputes = null; sigs = []; cards = []; priv = new Map(); suggs = []; plan = []; held = new Map(); points = []; replies = new Map(); behindPoint = new Map();
    try { index = await F.files.json("cards/index.json"); } catch (e) { if (!e || !e.absent) throw e; }
    if (!index || typeof index.signing !== "string" || !index.signing) return "off";
    if (!await F.owner()) return "guest";
    own = index.signing_own && typeof index.signing_own === "object" ? index.signing_own : null;
    named = own || (index.signing_list && typeof index.signing_list === "object" ? index.signing_list : {});
    const s = await F.db.sure("deck/signing");
    if (!setUp(s)) return "off";
    state = known(s);
    if (!own || own.bank !== "page") list = await SigningList.open();
    if (list) {
      await F.names(list.areas);
      const [notes, drafted] = await Promise.all([F.db.list("private", {key: "claim", ms: 60000}), F.db.list("suggestions", {key: "claim", ids: true, ms: 60000})]);
      priv = new Map(notes.map(p => [p.claim, p])); suggs = drafted;
      points = list.points.filter(p => p && typeof p.text === "string" && /^pp-[0-9a-f]{8}$/.test(p.id) && Array.isArray(p.claims));
      if (points.length) {
        replies = new Map((await F.db.list("proposals", {ids: true, ms: 60000})).map(a => [a._id, a]));
        await F.names(points.map(p => p.subtopic));
      }
    }
    const [all, deck] = await Promise.all([F.db.list("signatures", {fresh: true, ms: 60000}), F.db.list("cards", {ms: 60000})]);
    if (all.copy) throw new Error("not confirmed");
    sigs = all.filter(s => !refused(s.id)); cards = deck;
    queue = []; listed = new Set(); parts = answers = null; gone = 0; shown = STEP; open = null;
    // the bank's present words before those on a card
    const behind = behindCards(), {use, waiting} = await engineLists(), now = new Map(notTaken().map(e => [e.claim.id, e.claim]));
    for (const e of behind.concat(waiting)) if (now.has(e.claim.id)) e.claim = now.get(e.claim.id);
    // The engine alone says what is in use. Not here: what was put in doubt since, or whose cards are all set aside.
    const safe = (e) => {
      const here = behind.find(b => b.claim.id === e.claim.id);
      if (here) e.card = here.card;
      return !now.has(e.claim.id) && !D.doubted(e.claim) && stands(e.claim) !== "contested" && !(here && (here.aside || D.doubted(here.claim)));
    };
    if (list) {
      steps = {behind, waiting, use: use.filter(safe)};
      for (const e of notTaken().concat(waiting, behind, steps.use)) held.set(e.claim.id, Object.assign({}, held.get(e.claim.id), e));
      if (wanted()) plan = [{group: "found", places: list.pick(find.text ? await list.search(find.text) : null, find)}]; else browse();
      await fill(STEP);
      F.signing.count();
      return "on";
    }
    // a card does not say why its claim is in doubt: the bank's part does
    if (own && own.bank === "page") for (const p of new Set(behind.filter(e => D.doubted(e.claim) && !now.has(e.claim.id)).map(e => partOf(e.claim.point)))) {
      const found = new Map((await readPart(p)).map(e => [e.claim.id, e.claim])), why = (c) => found.get(c.id);
      for (const e of behind) if (D.doubted(e.claim) && !now.has(e.claim.id) && why(e.claim)) doubtful(e.claim, why(e.claim).differ, why(e.claim).disputes);
    }
    add(use.filter(safe));
    add(waiting);
    add(notTaken());
    add(behind);
    await fill(STEP);
    F.signing.count();
    return "on";
  }

  // ---- what is shown ------------------------------------------------------------------------------------
  const says = {checked: "Checked against its source in one round.", corroborated: "Read alike by separate readers.", contested: "In doubt: it was read differently, or marked wrong. Check it with care: signing settles it."};
  const link = (u, name) => F.httpsLink(u) ? `<a href="${esc(F.httpsLink(u))}" target="_blank" rel="noopener noreferrer">${name}</a>` : "";
  // marks that hide or turn letters round are shown by their number: he signs what he sees
  const seen = (t) => esc(String(t ?? "").replace(/[\u00ad\u061c\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]/g, (x) => "[U+" + x.charCodeAt(0).toString(16).toUpperCase().padStart(4, "0") + "]"));
  // the kind of document a claim comes from, each with its tier (ADR 0046); a claim from before there were types has
  // its tier alone. What rests on tier 3 is expert opinion, signed or not (the engine's claim_expert)
  const TYPE = {guideline: ["Guideline", 1], "product text": ["Product text", 1], trial: ["Trial", 2], "systematic review": ["Systematic review", 2], review: ["Review article", 3], teaching: ["Teaching article", 3]};
  const TIER = {1: "Guideline or product text", 2: "Trial or systematic review", 3: "Review, textbook or society page"};
  function fromHTML(c){
    const t = Object.prototype.hasOwnProperty.call(TYPE, c.type) && TYPE[c.type][1] === c.tier ? TYPE[c.type][0] : TIER[c.tier];
    return t ? `<p class="from">${t}${c.tier === 3 ? " · <b>Expert opinion</b>" : ""}</p>` : "";
  }
  const times = (n) => n === 1 ? "once" : F.words(n) + " times";
  // what the bank knows of a claim of the list
  function bankSays(c){
    const out = [];
    if (c.standing === "signed") out.push(`Signed ${F.longDate(c.signed)}.`);
    else if (stands(c) === "contested") out.push(c.signed ? `In doubt: signed ${F.longDate(c.signed)}, and read differently since. Signing settles it.` : says.contested);
    else out.push(c.agree ? `Read against its source again ${times(c.agree)}, and alike.` : says.checked);
    if (c.edited) out.push(`Changed ${times(c.edited[0])}, last ${F.longDate(c.edited[1])}.`);
    return out.join(" ");
  }
  const item = (day, text) => `<li><b>${esc(F.longDate(day))}</b> ${text}</li>`;
  function historyHTML(c, i){
    const rows = c.readings && c.readings.length ? c.readings : (c.differ || []).map(r => Object.assign({verdict: "disagree"}, r));
    const read = rows.map(r => item(r.date, r.verdict === "agree" ? "Read alike." : "Read differently: " + seen(r.says))).concat((c.disputes || []).map(d => item(d, "Put in doubt in a round, by your dispute.")));
    const said = (c.comments || []).map(n => item(n.at, seen(n.note)));
    const mine = (((priv.get(c.id) || {}).comments) || []).map((n, k) => n && typeof n.text === "string" ? `<li><b>${esc(F.longDate(n.at))}</b> ${esc(n.text)} <button class="mini" type="button" id="sg-forget-${i}-${k}" data-i="${i}" data-act="forget" data-at="${esc(n.at)}">Remove</button></li>` : "").filter(Boolean);
    return (read.length ? `<h3 class="h3">Every reading</h3><ul class="readings">${read.join("")}</ul>` : "") + (said.length || mine.length ? `<h3 class="h3">Comments</h3><ul class="readings">${said.concat(mine).join("")}</ul>` : "");
  }
  const NAMES = {statement: "The claim", source: "Source", locator: "Where", url: "Address", fulltext_url: "Full text"};
  const say = (x) => x && typeof x === "object" ? [x.title, x.body, x.year].filter(Boolean).map(String).join(", ") : x ? String(x) : "none";
  const changeHTML = (was, now) => `<div class="change">${Object.keys(NAMES).filter(k => k in now).map(k => `<p><b>${NAMES[k]}</b><br><s>${seen(say(was[k]))}</s><br>${seen(say(now[k]))}</p>`).join("")}</div>`;
  // an edit that the comment review drafted: {old, new, why, from}. As checked as one typed here
  function suggested(c, x){
    const now = x.new && typeof x.new === "object" && !Array.isArray(x.new) ? x.new : {}, was = Object.assign({}, c, c.source), form = {}, src = now.source && typeof now.source === "object" ? now.source : null;
    for (const [k] of FIELDS) form[k] = String((src && ["title", "body", "year"].includes(k) ? src[k] : k in now ? now[k] : was[k]) ?? "");
    const {edit, probs} = D.readEdit(c, form);
    if (Object.keys(now).some(k => !(k in NAMES)) || x.point !== c.point) probs.push("It does not fit this claim");
    if (!Object.keys(edit).length) probs.push("The claim says this already");
    return {edit, probs, moved: Object.keys(x.old || {}).some(k => k in NAMES && F.textOf([x.old[k] ?? null]) !== F.textOf([c[k] ?? null]))};
  }
  function suggHTML(c, i){
    const shut = suggs.filter(x => x.claim === c.id && x.status === "rejected").sort((a, b) => a.decided < b.decided ? 1 : -1)[0];
    return openSugg(c.id).map(x => {
      const {edit, probs, moved} = suggested(c, x), note = (((priv.get(c.id) || {}).comments) || []).find(n => n && n.at === x.from);
      const b = (act, name) => `<button class="mini" type="button" id="sg-${act}-${i}-${esc(x._id)}" data-i="${i}" data-act="${act}" data-sugg="${esc(x._id)}">${name}</button>`;
      return `<div class="suggestion"><h3 class="h3">Suggested from your comment</h3>${note ? `<p class="note">You wrote: ${esc(note.text)}</p>` : ""}<p class="note">${esc(x.why)}</p>${changeHTML(c, edit)}`
        + (moved ? `<p class="status err">The claim has changed since this was drafted. Check it before you accept.</p>` : "") + (probs.length ? `<p class="status err">It cannot be signed as drafted: ${esc(probs.join(". "))}.</p>` : "")
        + `<div class="row">${probs.length ? "" : b("accept", "Accept and sign")}${b("decline", "Decline")}</div></div>`;
    }).join("") + (shut ? `<p class="note">A suggestion was declined ${esc(F.longDate(shut.decided))}. <button class="mini" type="button" id="sg-reopen-${i}-${esc(shut._id)}" data-i="${i}" data-act="reopen" data-sugg="${esc(shut._id)}">Show it again</button></p>` : "");
  }
  function rowHTML(e, i){
    const c = e.claim, s = D.latest(sigs, c.id), made = settled(c), undo = made && D.stateOf(s, state) === "new";
    const b = (act, name) => `<button class="mini" type="button" id="sg-${act}-${i}" data-i="${i}" data-act="${act}">${name}</button>`;
    const now = s && s.edit && last(c) ? D.edited(c, s.edit) : c;
    const src = [now.source.title, now.source.body, now.source.year, now.locator].filter(Boolean).map(seen).join(" · "), notes = priv.get(c.id);
    const kind = c.kind ? F.capital(c.kind.replace(/_/g, " ")) + ". " : "";
    const note = s && (made || D.refusal(s, state)) ? D.sayState(s, state, c) : kind + (e.group === "waits" ? `${e.cards === 1 ? "One card waits" : F.capital(F.words(e.cards)) + " cards wait"} for it. ` : e.cards ? `Behind ${e.cards === 1 ? "one card" : F.words(e.cards) + " cards"}. ` : "") + (e.answer ? "An answer rested on it. " : "") + (e.group === "use" ? "Two helpers read it separately and agreed." : c.list ? bankSays(c) : says[stands(c)] || "");
    const acts = made || c.standing === "withdrawn" ? "" : (c.standing === "signed" ? "" : b("sign", "Sign")) + b("edit", "Edit and sign") + b("dispute", "Wrong") + (own || list ? b("withdraw", "Reject") : "");
    return `<li class="claim" id="sg-row-${i}"><p class="said">${seen(now.statement)}</p>${fromHTML(c)}<p class="source">${src}${c.anchor ? ` · Find: “${seen(c.anchor)}”` : ""}</p>`
      + `<p class="links">${link(now.url, "Open the source")}${link(now.fulltext_url, "Full text")}</p><p class="note">${esc(note)}</p>${c.differ ? historyHTML(c, i) : ""}${c.list && !made ? suggHTML(c, i) : ""}`
      + `<div class="row">${undo ? b("undo", "Undo") : acts}${list ? b("notes", notes && String(notes.passage || "").trim() ? "Comment, source text" : "Comment") : ""}</div>`
      + `<div id="sg-panel-${i}">${open && open.i === i ? panelHTML(e) : ""}</div></li>`;
  }
  function panelHTML(e){
    const act = open.act, step2 = act === "edit" && open.step === 2;
    const head = act === "sign" ? "Sign this claim?" : act === "dispute" ? "Is this claim wrong?" : act === "withdraw" ? "Reject this claim?" : act === "notes" ? "Your comment" : step2 ? "Sign the claim as edited?" : "Edit the claim";
    const text = act === "sign" ? "Signing says that you have read it against its source and that it holds."
      : act === "dispute" ? "No card or answer rests on it until it is settled. Cards on it leave review and are rewritten."
      : act === "withdraw" ? "It is never used again. Cards on it leave review and are rewritten. To have it looked into and mended instead, use Wrong."
      : act === "notes" ? "Only you see this. When a comment asks for a change, the weekly review checks it against the source and suggests the edit here, for you to accept or decline."
      : step2 ? "Signing says that you have read it against its source and that it holds as below." : "Correct what is wrong. When its words change, the cards on it are set aside until they are rewritten or you bring them back.";
    let body = "";
    if (act === "dispute") body = `<div class="stack-form"><label>What the source says, or what is wrong<textarea class="area" id="sg-note" maxlength="${D.NOTE_MAX}">${esc(open.note || "")}</textarea></label></div>`;
    if (act === "notes") body = `<div class="stack-form"><label>Comment<textarea class="area" id="sg-note" maxlength="${D.NOTE_MAX}">${esc(open.note || "")}</textarea></label>`
      + `<label>Source text you have checked (your rounds use it as evidence and never quote it)<textarea class="area" id="sg-passage" maxlength="${PASSAGE_MAX}">${esc(open.passage || "")}</textarea></label></div>`;
    if (act === "edit" && !step2) {
      const v = open.form;
      body = `<div class="stack-form">${FIELDS.map(([k, name, kind]) => `<label>${name}${kind ? `<textarea class="area" id="sg-f-${k}" maxlength="500">${esc(v[k])}</textarea>` : `<input class="input" type="text" id="sg-f-${k}" value="${esc(v[k])}"${k === "year" ? ' inputmode="numeric"' : /url/.test(k) ? ' inputmode="url" autocapitalize="off"' : ""}>`}</label>`).join("")}</div>`;
    }
    if (step2) body = changeHTML(e.claim, open.edit);
    const go = {sign: "Yes, sign it", dispute: "Mark it wrong", withdraw: "Yes, reject it", notes: "Save", edit: step2 ? "Yes, sign it as edited" : "Check the edit"}[act];
    return `<div class="sign-panel" role="group" aria-labelledby="sg-h"><h3 class="h3" id="sg-h" tabindex="-1">${head}</h3><p>${text}</p>${body}`
      + `<div class="actions"><button class="link" type="button" id="sg-go">${go}</button><button class="link quiet" type="button" id="sg-cancel">${step2 && !open.sugg ? "Back" : "Cancel"}</button></div><p class="status err" id="sg-err" role="alert"></p></div>`;
  }
  function draw(how){
    const root = $("signing-root");
    if (how === "off" || how === "guest") {
      const old = !!(F.state.page && F.state.page.bank && F.state.page.bank.signing_old === true);
      root.innerHTML = `<div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">${how === "guest" ? "Only the owner of this page can sign here." : old ? "Signing is off: this page holds signatures from an earlier set-up, and nobody can tell that they are yours. Your rounds work the same. To begin afresh, ask in a chat." : F.state.page && F.state.page.signing_view === true ? "Signing is not on yet. It is set up by itself after a round, or at once if you ask for it in a chat. Your rounds work the same without it." : "Signing is not set up on this page. To begin, ask for it in a chat: your rounds work the same without it."}</p>${how === "off" ? F.ui.chat(old ? "Delete my old signatures and set up signing" : "Set up signing on my Clinical CME page", {label: "Set it up in a chat"}) : ""}</div>`;
      return;
    }
    const m = (F.state.page && F.state.page.maintainer) || {}, elsewhere = !own ? link(m.signing, "your signing page") : "";
    root.innerHTML = `<div class="col"><div class="top"><h1 class="h1">Sign your claims.</h1><p class="lead">A signature means that you have read the claim against its source and that it holds. Signing is yours to do, and your responsibility. Your rounds never wait for it. A signature can release a card that waits.</p><p class="lead">Check that no condition is missing: who it applies to, what must be given with it, and for how long.</p>${list ? findHTML() : ""}<p class="status" id="sg-status" role="status"></p></div>
      <div id="sg-points"></div><div id="sg-list"></div><div class="actions"><button class="link" type="button" id="sg-more">Show more</button></div>
      <div id="sg-done"></div><p class="lead" id="sg-end"></p>${list ? `<p class="lead">Your whole claims bank lies on this page, and whoever can open the page can read it. Before you share the page, say “take my claims bank off my page” in a chat. Its earlier versions keep the bank all the same.</p>` : ""}</div>`;
    $("sg-end").innerHTML = list ? listSays(elsewhere) : elsewhere ? `Claims in doubt, and those no card rests on, are on ${elsewhere}.` : own && own.bank !== "page" ? "These are the claims your cards rest on or wait for. Doses and thresholds that decided an answer are here too. The others lie in your repository: name one in a chat to go through it." : "";
    paint();
  }
  const listSays = (elsewhere) => `This is your claims bank as it was on ${esc(F.longDate(list.generated))}: ${list.doubt ? F.count(list.doubt, "claim") + " in doubt, " : ""}${F.words(list.due - list.doubt)} that a signature would settle, ${F.words(list.signed - list.due)} that need none and ${F.words(list.count - list.signed)} signed. The list is made anew by the weekly task. If a claim was changed after that, a signature on its old words does not count, and it is shown here again as it is now.`
    + (elsewhere ? ` What you sign on ${elsewhere} counts as before.` : "");
  function findHTML(){
    const pick = (id, label, all, rows, now) => `<label>${label}<select class="select" id="${id}"><option value="">${all}</option>${rows.map(([v, name]) => `<option value="${esc(v)}"${v === now ? " selected" : ""}>${esc(name)}</option>`).join("")}</select></label>`;
    const kinds = list.kinds.map(k => [k, F.capital(k.replace(/_/g, " "))]), areas = list.areas.map(a => [a, F.nameOf(a) || a]);
    return `<div class="stack-form find" role="search"><label>Find a claim, signed or not<input class="search" type="search" id="sg-text" value="${esc(find.text || "")}" placeholder="Words, a source or a number" autocomplete="off"></label><details class="more" id="sg-filter"${find.stand || find.area || find.kind ? " open" : ""}><summary>Filter</summary><div class="find-by">`
      + pick("sg-stand", "Standing", "Any", [["doubt", "In doubt"], ["due", "Waiting for a signature"], ["rest", "Needs no signature"], ["signed", "Signed"]], find.stand) + pick("sg-area", "Area", "All areas", areas, find.area) + pick("sg-kind", "Kind", "All kinds", kinds, find.kind) + `</div></details></div>`;
  }
  // what was signed here and is not in the bank yet
  function paintDone(){
    const box = $("sg-done");
    if (!box || !list) return;
    const rows = sigs.filter(s => !D.refusal(s, state) && !inList(s) && D.stateOf(s, state) !== "merged").sort((a, b) => a.at < b.at ? 1 : -1);
    const did = {sign: "Signed", edit: "Edited and signed", dispute: "Marked wrong", withdraw: "Rejected"};
    box.innerHTML = rows.length ? `<section class="sec"><h2 class="h2">Signed here, not in your bank yet</h2><ul class="list">` + rows.map(s => `<li class="claim"><p class="said">${seen((s.edit && s.edit.statement) || (s.seen && s.seen.statement))}</p><p class="note">${did[s.action] || ""} ${esc(F.longDate(s.at))}${s.note ? ": " + esc(s.note) : ""}</p>`
      + (D.stateOf(s, state) === "new" ? `<div class="row"><button class="mini" type="button" data-act="undone" id="sg-undone-${esc(s.id)}" data-sig="${esc(s.id)}">Undo</button></div>` : "") + `</li>`).join("") + `</ul></section>` : "";
  }
  // ---- decision points proposed to him (#808) ---------------------------------------------------------------
  const POINT_MAX = 160;                                   // as the bank's tool takes it
  const inChat = (p, what, label) => F.ui.chat(`Follow docs/tasks/point-proposals.md of clinical-cme: ${what}`, {label});
  // an answer as this view writes one, and not refused
  const holds = (a) => !!a && !a.refused && (a.action === "reject" || a.action === "approve" && typeof a.text === "string");
  function pointHTML(p, k){
    const a = replies.get(p.id), made = holds(a) ? a : null, other = Number.isInteger(p.uncited) ? p.uncited : 0, open = p.state === "open", editing = wording && wording.id === p.id;
    const b = (act, name, more) => `<button class="mini" type="button" id="sg-pp-${act}-${k}" data-pp="${k}" data-ppact="${act}"${more || ""}>${name}</button>`;
    const claims = behindPoint.get(p.id), n = p.claims.length, where = F.nameOf(p.subtopic);
    const rests = p.tag ? `Rests on: ${seen(p.tag)}.` : "The blueprint cites none of the guidelines behind it.";
    const said = !open ? "Approved. It is not in the blueprint yet: that takes a pull request, which a chat opens for you. Add your bank and clinical-cme to the chat."
      : made ? `${made.action === "reject" ? "Rejected" : "Approved"} by you, ${esc(F.longDate(made.at))}. ` + (made.read ? "It has been read, so it cannot be undone here." : made.action === "reject" ? "After the next weekly run it does not come back." : "The next weekly run puts it into your bank. The blueprint changes only after that, by a pull request.")
      : (a && a.refused ? `<span class="status err">Your bank did not take your answer: ${seen(a.refused)}.</span> ` : "") + (p.tag ? "" : "To approve it, say in a chat which source it should rest on. Add your bank and clinical-cme to the chat.");
    const acts = !open ? "" : made ? (made.read ? "" : b("undo", "Undo")) : editing ? "" : (p.tag ? b("approve", "Approve") + b("reword", "Reword") : "") + b("reject", "Reject");
    return `<li class="claim" id="sg-pp-${k}"><p class="said">${seen(made && made.action === "approve" ? made.text : p.text)}</p><p class="source">${where ? esc(where) + " · " : ""}${rests}${p.tag && other ? ` ${esc(F.capital(F.words(other)))} of the claims ${other === 1 ? "rests" : "rest"} on a guideline it does not cite.` : ""}</p>`
      + (said ? `<p class="note">${said}</p>` : "")
      + `<div class="row">${acts}${b("claims", claims ? "Hide the claims" : `Show the ${n === 1 ? "claim" : F.words(n) + " claims"} behind it`, ` aria-expanded="${!!claims}"`)}</div>`
      + (editing ? `<div class="sign-panel" role="group" aria-label="Reword the decision point"><div class="stack-form"><label>What is to be decided<textarea class="area" id="sg-pp-text" maxlength="500">${esc(wording.text)}</textarea></label></div><p class="note">This line becomes public. Ask the question without answering it: no figure, and no source by name.</p>`
        + `<div class="actions"><button class="link" type="button" id="sg-pp-save" data-pp="${k}" data-ppact="save">Approve in these words</button><button class="link quiet" type="button" id="sg-pp-cancel" data-pp="${k}" data-ppact="cancel">Cancel</button></div><p class="status err" id="sg-pp-err" role="alert"></p></div>` : "")
      + (claims ? `<ul class="readings" id="sg-pp-behind-${k}">${claims.map(c => `<li>${seen(c.statement)} <span class="behind">${[c.source.title, c.source.year, c.locator].filter(Boolean).map(seen).join(" · ")}</span></li>`).join("") || "<li>None of them is in the list any more.</li>"}</ul>` : "")
      + (!open ? inChat(p, `open the pull request for ${p.id}`, "Open the pull request in a chat") : !p.tag && !made ? inChat(p, `approve ${p.id}`, "Approve it in a chat") : "") + `</li>`;
  }
  function paintPoints(){
    const box = $("sg-points");
    if (!box) return;
    box.innerHTML = points.length && !wanted() ? `<section class="sec"><h2 class="h2">New decision points proposed</h2><p class="lead">Several claims in your bank are about something that no decision point asks. Only you see this, and the blueprint changes only with your yes.</p><ul class="list">${points.map(pointHTML).join("")}</ul></section>` : "";
  }
  const pointFocus = (id) => { if ($(id)) $(id).focus({preventScroll: true}); };
  // one answer, whole: never over one that has been read, unless the bank refused it
  async function reply(p, k, action, text){
    let late = false;
    busy = true;
    try {
      const now = await F.db.change("proposals/" + p.id, (was) => {
        late = holds(was) && !!was.read;
        return late ? undefined : {id: p.id, action, text, at: new Date().toISOString()};
      }, {sure: true});
      replies.set(p.id, now); wording = null; paintPoints();
      status(late ? "Your answer has been read, so it stands. To change it, open a chat." : action ? (action === "reject" ? "Rejected." : "Approved.") : "Undone.");
      pointFocus(late ? `sg-pp-claims-${k}` : action ? `sg-pp-undo-${k}` : `sg-pp-${p.tag ? "approve" : "reject"}-${k}`);
    } catch (e) {
      const said = "Not saved. Check the connection and try again.";
      if ($("sg-pp-err")) $("sg-pp-err").textContent = said; else status(said, true);
    } finally { busy = false; }
  }
  async function onPoint(k, act){
    const p = points[k];
    if (!p || busy) return;
    if (act === "approve") return reply(p, k, "approve", p.text);
    if (act === "reject") return reply(p, k, "reject", null);
    if (act === "undo") return reply(p, k, null, null);
    if (act === "reword") { wording = {id: p.id, text: p.text}; paintPoints(); if ($("sg-pp-text")) $("sg-pp-text").focus(); return; }
    if (act === "cancel") { wording = null; paintPoints(); return pointFocus(`sg-pp-reword-${k}`); }
    if (act === "save") {
      const text = $("sg-pp-text").value.replace(/\s+/g, " ").trim(), probs = D.textProblems("The line", text, POINT_MAX);
      if (/[[\]]/.test(text)) probs.push("Leave out the brackets: what it rests on is added after it");
      if (probs.length) { $("sg-pp-err").textContent = probs.join(". ") + "."; return; }
      return reply(p, k, "approve", text);
    }
    if (behindPoint.delete(p.id)) { paintPoints(); return pointFocus(`sg-pp-claims-${k}`); }
    busy = true;
    try {
      const at = await list.places(p.claims), rows = await list.claims(p.claims.map(id => at[id]).filter(x => x !== undefined));
      behindPoint.set(p.id, rows.map(claimIn).filter(Boolean)); paintPoints(); pointFocus(`sg-pp-claims-${k}`);
    } catch (e) { lost(e); }
    finally { busy = false; }
  }
  // Rows keep their numbers, also when one is done: nothing moves under the thumb.
  function paint(){
    const list = $("sg-list");
    if (!list) return;
    let group = null, html = "";
    queue.slice(0, shown + gone).forEach((e, i) => {
      if (e.group !== group) { html += `${group ? "</ul></section>" : ""}<section class="sec"><h2 class="h2">${GROUPS[e.group]}</h2>${e.group === "use" ? `<p class="lead">Two helpers read each one separately and agreed, so your rounds and cards use it. No physician has checked it. A figure of another kind that needs a signature stands here too.</p>` : e.group === "doubt" ? `<p class="lead">Nothing rests on these until you settle them, or a round has read them again. Every reading is shown.</p>` : ""}<ul class="list">`; group = e.group; }
      html += rowHTML(e, i);
    });
    list.innerHTML = html ? html + "</ul></section>" : `<p class="lead">Nothing waits for you here.</p>`;
    $("sg-more").hidden = !more();
    paintPoints();
    paintDone();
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
    if (!c || busy || (act !== "undo" && act !== "notes" && settled(c))) return;
    if (act === "undo") return undo(D.latest(sigs, c.id), i);
    if (act === "withdraw" && !(own || list)) return;
    const kept = drafts[c.id + ":" + act], same = kept && kept.digest === DeckCount.exactOf(c) ? kept : {};
    open = {i, act, step: 1, at: Date.now(), note: same.note || ""};
    if (act === "edit") open.form = same.form || Object.fromEntries(FIELDS.map(([k]) => [k, String(Object.assign({}, c, c.source)[k] ?? "")]));
    if (act === "notes") open.passage = same.passage ?? String((priv.get(c.id) || {}).passage || "");
    panel();
  }
  function cancel(){
    if (busy || !open) return;
    delete drafts[queue[open.i].claim.id + ":" + open.act];
    if (open.act === "edit" && open.step === 2 && !open.sugg) { open.step = 1; return panel(); }
    const id = open.sugg ? `sg-accept-${open.i}-${open.sugg}` : `sg-${open.act}-${open.i}`;
    if (open.entry) F.signing.count();                                   // one said not to be saved: out, should it be there
    open = null; paint(); if ($(id)) $(id).focus();
  }
  const fail = (text) => { const p = $("sg-err"); if (p) p.textContent = text; };
  async function go(){
    if (!open || busy || Date.now() - open.at < SETTLE_MS) return;          // the tap that opened it, twice
    const at = open, e = queue[at.i], c = e.claim, act = at.act;
    if (act === "notes") return saveNotes(at, c);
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
    if (act === "edit") more = at.sugg ? {edit: at.edit, suggestion: at.sugg} : {edit: at.edit};
    busy = true; $("sg-go").disabled = true;
    try {
      const off = await turn(async () => {
        const s = await F.db.sure("deck/signing");                       // read since? Still set up?
        if (!setUp(s)) return true;
        if (at.sugg && !await asDrawn(at.sugg)) return "changed";
        state = known(s);
        if (at.said !== JSON.stringify(more)) { at.said = JSON.stringify(more); at.entry = null; }
        // it says how the claim stood here: only an entry made on a claim shown as in doubt settles one
        const shown = Object.assign({}, c, {standing: stands(c)});
        await save(at, state, (now) => {
          const s = D.entry(D.objects({action: act}) && e.card || {}, shown, act, more, Date.now(), now, sigs, Math.random().toString(36).slice(2, 10));
          // for these words and no others; a card may not know the claim's kind, and then cannot say
          return Object.assign(s, {seen: Object.assign({}, s.seen, {doubt: DeckCount.doubtOf(c.differ || [], c.disputes || [])}, shown.kind ? {digest: DeckCount.exactOf(shown)} : {})});
        });
        await tryCount();
      });
      if (off === "changed") { open = null; paint(); return status("That suggestion has changed, so nothing was signed. Read it again.", true); }
      if (off) { open = null; paint(); return status("Signing is not set up any more, so nothing was signed.", true); }
      sigs.push(at.entry); open = null; gone++; e.counted = true; delete drafts[c.id + ":" + act];
      if (at.sugg) await decide(at.sugg, {status: "accepted", decided: at.entry.at, signature: at.entry.id}).catch(() => { /* the entry itself names it: it is not offered again */ });
      F.emit("signed");
      paint(); status({sign: "Signed.", edit: "Signed as edited.", dispute: "Marked wrong.", withdraw: "Rejected."}[act]);
      if ($(`sg-undo-${at.i}`)) $(`sg-undo-${at.i}`).focus({preventScroll: true});
    } catch (x) { fail("Not saved. Check the connection and try again."); }
    finally { busy = false; if ($("sg-go")) $("sg-go").disabled = false; }
  }
  // The cards an entry has changed already are put back first, each from what the database holds.
  async function undo(s, i){
    const e = queue[i], back = [];
    if (!s || busy) return;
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
      sigs = sigs.filter(x => x.id !== s.id);
      if (e && e.counted) { gone--; e.counted = false; }
      if (s.suggestion) await decide(s.suggestion, {status: "open", decided: null, signature: null}).catch(() => {});
      F.emit("signed", {back, undone: s.claim});
      paint(); status("Undone.");
      if ($(`sg-sign-${i}`)) $(`sg-sign-${i}`).focus({preventScroll: true});
    } catch (x) { status("Could not undo it. Check the connection and try again.", true); }
    finally { busy = false; }
  }
  // ---- his comments and passages, and the edits suggested from them -------------------------------------------
  const change = (c, make) => F.db.change("private/" + c.id, (now) => {
    const was = now || {passage: null, comments: []};
    return Object.assign({}, was, {id: c.id, claim: c.id, point: c.point, updated: new Date().toISOString()}, make(Object.assign({}, was, {comments: Array.isArray(was.comments) ? was.comments : []})));
  }, {sure: true}).then(d => { priv.set(c.id, d); F.signing.count(); });
  async function saveNotes(at, c){
    const text = $("sg-note").value.trim().slice(0, D.NOTE_MAX), passage = $("sg-passage").value.trim().slice(0, PASSAGE_MAX);
    if (!text && passage === String((priv.get(c.id) || {}).passage || "").trim()) return fail("Nothing is written yet.");
    busy = true; $("sg-go").disabled = true;
    try {
      const note = at.said === text && at.made || {at: new Date().toISOString(), text};     // tried again: the same comment, not another
      Object.assign(at, {said: text, made: note});
      await change(c, (was) => ({passage: passage || null, comments: text ? was.comments.filter(n => n && n.at !== note.at).concat([note]) : was.comments}));
      delete drafts[c.id + ":notes"]; open = null; paint(); status("Saved. Only you see it.");
      if ($(`sg-notes-${at.i}`)) $(`sg-notes-${at.i}`).focus({preventScroll: true});
    } catch (x) { fail("Not saved. Check the connection and try again."); }
    finally { busy = false; if ($("sg-go")) $("sg-go").disabled = false; }
  }
  const suggOf = (id) => suggs.find(x => x._id === id);
  // the suggestion as the database has it, when it still says what is on the screen
  async function asDrawn(id){
    const now = await F.db.sure("suggestions/" + id), was = suggOf(id), of = (x) => F.textOf([x.claim, x.point, x.old, x.new, x.why].map(v => v ?? null));
    if (now && now.status === "open" && of(now) === of(was)) return true;
    suggs = suggs.filter(x => x._id !== id).concat(now ? [Object.assign({}, now, {_id: id})] : []);
    return false;
  }
  async function decide(id, fields){
    const now = await F.db.change("suggestions/" + id, (d) => d ? Object.assign({}, d, fields) : undefined, {sure: true});
    suggs = suggs.map(x => x._id === id && now ? Object.assign({}, now, {_id: id}) : x);
  }
  async function answer(i, act, id){
    const e = queue[i], x = suggOf(id);
    if (!e || !x || busy) return;
    if (act === "accept") {
      const {edit, probs} = suggested(e.claim, x);
      if (probs.length) return;
      open = {i, act: "edit", step: 2, at: Date.now(), edit, sugg: id};
      return panel();
    }
    busy = true;
    try {
      if (act === "decline" && !await asDrawn(id)) { paint(); return status("That suggestion has changed. Read it again.", true); }
      await decide(id, act === "decline" ? {status: "rejected", decided: new Date().toISOString()} : {status: "open", decided: null});
      paint(); status(act === "decline" ? "Declined." : "Shown again.");
    } catch (y) { status("Not saved. Check the connection and try again.", true); }
    finally { busy = false; }
  }
  async function forget(i, at){
    if (busy || !queue[i]) return;
    busy = true;
    try { await change(queue[i].claim, (was) => ({comments: was.comments.filter(n => n && n.at !== at)})); paint(); status("Removed."); }
    catch (x) { status("Not removed. Check the connection and try again.", true); }
    finally { busy = false; }
  }
  async function showMore(){
    if (busy) return;
    busy = true; $("sg-more").disabled = true; status("Reading more claims");
    const first = shown + gone;
    try { await fill(shown + STEP); shown += STEP; paint(); status(""); if ($("sg-sign-" + first)) $("sg-sign-" + first).focus({preventScroll: true}); }
    catch (e) { if (list) lost(e); else status("More claims could not be read. Check the connection and try again.", true); }
    finally { busy = false; $("sg-more").disabled = false; }
  }
  $("signing-root").addEventListener("click", (ev) => {
    const b = ev.target.closest ? ev.target.closest("button") : null;
    if (!b) return;
    if (b.id === "sg-go") return go();
    if (b.id === "sg-cancel") return cancel();
    if (b.id === "sg-more") return showMore();
    if (b.hasAttribute("data-ppact")) return onPoint(+b.getAttribute("data-pp"), b.getAttribute("data-ppact"));
    const act = b.getAttribute("data-act"), i = +b.getAttribute("data-i");
    if (act === "undone") return undo(sigs.find(s => s.id === b.getAttribute("data-sig")), queue.findIndex(e => e.claim.id === (sigs.find(s => s.id === b.getAttribute("data-sig")) || {}).claim));
    if (act === "forget") return forget(i, b.getAttribute("data-at"));
    if (["accept", "decline", "reopen"].includes(act)) return answer(i, act, b.getAttribute("data-sugg"));
    if (b.hasAttribute("data-act")) begin(+b.getAttribute("data-i"), b.getAttribute("data-act"));
  });
  // what is typed is kept while the page stays, and when a new version of it (a new list) takes its place
  let typing = 0;
  $("signing-root").addEventListener("input", (ev) => {
    const t = ev.target;
    if (t.id === "sg-text") { clearTimeout(typing); typing = setTimeout(() => { find.text = t.value.trim(); look(); }, 400); return; }
    if (t.id === "sg-pp-text") { if (wording) wording.text = t.value; return; }
    if (!open || !t.closest || !t.closest(".sign-panel")) return;
    if (t.id === "sg-note") open.note = t.value; else if (t.id === "sg-passage") open.passage = t.value; else if (open.form) open.form[t.id.slice(5)] = t.value;
    const c = queue[open.i].claim;
    drafts[c.id + ":" + open.act] = {digest: DeckCount.exactOf(c), note: open.note, passage: open.passage, form: open.form};
  });
  $("signing-root").addEventListener("change", (ev) => {
    const k = {"sg-stand": "stand", "sg-area": "area", "sg-kind": "kind"}[ev.target.id];
    if (k) { find[k] = ev.target.value; look(); }
  });
  F.hot.keep("signing", () => ({find, drafts, wording}), (v) => { if (v && v.wording) wording = v.wording; if (v && v.find) find = v.find; if (v && v.drafts) drafts = v.drafts; });
  F.view("signing", {title: "Signing", show: (arg, root) => F.ui.load(root, {say: "Opening your claims", run: read, draw, h: true, title: "Your claims could not be read.", text: "Check the connection and try again. Nothing you have signed is lost."})});
})();
