// SPDX-License-Identifier: MIT
// What the deck does with its cards, without the page or the storage: building a card from a
// round's file, merging, the day's queue, the summary Claude reads at the close.
var DeckCore = (function(){
  "use strict";
  // the page's version, as its <meta name="cme-deck-version">; the summary carries it, so the close
  // republishes this page only when the skill's is newer (cme.py DECK_VERSION, #137)
  const VERSION = "1.7.4";
  // the engine's fallbacks are these (cme.py DECK_NEW_PER_DAY; tests/test_deck.py compares them)
  const DEFAULTS = {new_per_day: 15, retention: 0.9};
  const SUMMARY_DAYS = 30, MERGED_KEEP = 60;
  // the card fields a round's file may give (CARD_SHAPE in cme.py, with the deck's id)
  const CONTENT = ["id", "fact", "item", "type", "topic", "subtopic", "tags", "context", "cloze", "source", "date",
                   "guideline", "status", "from_gap", "gap", "session", "released", "update", "backfill", "figure",
                   "replaces", "unsigned", "rests_on", "claims_read", "claims_bank"];
  // #756: how the text of a card opens while no physician has signed the dose or threshold it asks
  // (cme.py UNSIGNED_MARK writes it, with `unsigned: true` beside it). Reviews never take it off:
  // only applySigned does, from the engine's list.
  const UNSIGNED_MARK = "[UNSIGNED: no physician has signed this figure] ";
  const isUnsigned = (c) => !!c && (c.unsigned === true || String(c.cloze || "").startsWith(UNSIGNED_MARK));
  const ID_RE = /^(?!\.\.?$)[A-Za-z0-9_.~:@+-]{1,120}$/;    // a db path segment, never "." or ".."
  function settings(doc){
    const s = Object.assign({}, DEFAULTS);
    if (doc && Number.isFinite(+doc.new_per_day) && +doc.new_per_day >= 0) s.new_per_day = Math.min(200, Math.round(+doc.new_per_day));
    if (doc && Number.isFinite(+doc.retention) && +doc.retention >= 0.7 && +doc.retention <= 0.99) s.retention = +doc.retention;
    return s;
  }
  // A card from a round's file, as the deck stores it: its content, a new schedule, no reviews.
  function fromRound(c, today, n){
    if (!c || typeof c !== "object" || !ID_RE.test(String(c.id || "")) || typeof c.cloze !== "string") return null;
    const card = {};
    for (const k of CONTENT) card[k] = c[k] === undefined ? null : c[k];
    card.tags = Array.isArray(c.tags) ? c.tags.map(String) : [];
    card.from_gap = !!c.from_gap;
    card.unsigned = isUnsigned(c);
    if (card.unsigned && !card.cloze.startsWith(UNSIGNED_MARK)) card.cloze = UNSIGNED_MARK + card.cloze;
    card.backfill = !!c.backfill;                  // #110: a card from past rounds, queued behind the rounds' new cards
    card.figure = figureOf(c.figure);              // #206: a visual card's verified figure, shown on the back only
    card.rests_on = DeckSigning.claimsOf(c.rests_on);   // #757: the claims it rests on, in the deck of an owner who signs
    card.replaces = typeof c.replaces === "string" && c.replaces ? c.replaces : null;   // #664: the statement it was split from
    card.n = Number.isInteger(n) ? n : 0;          // its place in the round's file (gap cards first)
    if (typeof c.statement === "string" && Number.isInteger(c.blank)) {   // #201: one blank of a statement
      card.statement = c.statement; card.blank = c.blank;
    }
    Object.assign(card, {state: "new", due: null, s: null, d: null, last: null, reps: 0, lapses: 0, added: today,
                         log: [],
                         flag: null,        // #106: "this card is wrong", set on this page
                         suggestion: null,  // the learner's suggestion for this card: {text, on}; a rewrite settles it
                         reply: null,       // the author's answer to a suggestion not taken up: {text, reason, on}, shown once
                         retired: false,    // #107: taken out of review by the learner, with Bring back
                         suspended: false});// set aside until rewritten: "flagged" (#106), "source_changed" (#108), "claim_doubt" (#756), "claim_aside" (#757)
    return card;
  }
  // #106: "This card is wrong": the card is set aside until the next preparation rewrites it;
  // the rewrite comes back as an update (#105's merge), which settles the flag and the suspension
  function flag(card, today){
    return Object.assign({}, card, {flag: {on: today}, suspended: "flagged"});
  }
  // #201: a statement card (rule 13: one key, two to six blanks c1..cN) is kept as one sibling
  // per blank, id `<card id>.c<n>`, each with its own schedule; `statement` is the card's id (its
  // Anki GUID), `blank` the number of the blank it reviews. A card with one blank stays one card,
  // under its own id, as every card before statements.
  function blankNumbers(text){
    const out = [], re = /\{\{c(\d+)::/g;
    let m;
    while ((m = re.exec(String(text || "")))) if (!out.includes(+m[1])) out.push(+m[1]);
    return out.sort((a, b) => a - b);
  }
  function siblings(c){
    if (!c || typeof c !== "object" || typeof c.cloze !== "string") return [c];
    const nums = blankNumbers(c.cloze);
    if (nums.length < 2) return [c];
    return nums.map(k => Object.assign({}, c, {id: String(c.id) + ".c" + k, statement: String(c.id), blank: k}));
  }
  // #664: a card's group, the fact key's `<subject>/<context>` (a statement's key is its own
  // group): the queue shows one card of a group a day, so one fact does not give another away
  function groupOf(c){
    const f = String((c && c.fact) || ""), parts = f.split("/");
    if (parts.length === 3 && parts.every(Boolean)) return parts[0] + "/" + parts[1];
    if (parts.length === 2 && parts.every(Boolean)) return f;
    return null;
  }
  // the cards of one statement (or the card alone) in the deck
  const sameStatement = (cards, card) => card && card.statement ? cards.filter(c => c.statement === card.statement) : [card];
  // flagging one sibling sets the whole statement aside: its rewrite replaces every blank
  function flagAll(cards, card, today){
    return sameStatement(cards, card).filter(c => c && !c.gone).map(c => c.id === card.id || !c.suspended ? flag(c, today) : c);
  }
  // #758: Delete. The card (a statement: every blank it has left) leaves the deck for good, `gone`
  // like a card laid to rest, with `deleted` beside it: {on, old} (`old`: with all the old cards
  // at once). Nothing else of it changes, so restore() brings it back as it was, schedule,
  // reviews, Retire and flag included. Returns the cards that changed.
  const isStatement = (c) => !!c && (!!c.statement || blankNumbers(c.cloze).length > 1);
  const laidOut = (c, today, old) => Object.assign({}, c, {gone: today, deleted: {on: today, old: !!old}});
  const laidBack = (c) => { const out = Object.assign({}, c); delete out.gone; delete out.deleted; return out; };
  const remove = (cards, card, today) => sameStatement(cards, card).filter(c => c && !c.gone).map(c => laidOut(c, today, false));
  const restore = (cards, card) => sameStatement(cards, card).filter(c => c && c.deleted).map(laidBack);
  // the cards from before one fact, one blank (#664) still in the deck, retired and set-aside too
  const oldCards = (cards) => cards.filter(c => c && !c.gone && isStatement(c));
  const removeOld = (cards, today) => oldCards(cards).map(c => laidOut(c, today, true));
  const restoreOld = (cards) => cards.filter(c => c && c.deleted && c.deleted.old).map(laidBack);
  // one entry per card, a statement's blanks together: what a count and a list show
  function perCard(cards){
    const seen = new Set();
    return cards.filter(c => { const k = String(c.statement || c.id); return !seen.has(k) && seen.add(k); });
  }
  // What a round's file may not do to a deleted card: rewrite it, split it (`replaces`) or add it
  // again. Only a card the learner asked for in a round (`requested`, an update of its fact)
  // takes its place; one marked `again` was asked for because its card was deleted, so a card
  // brought back since (in the deck: not `gone`) keeps its place, its text and its reviews.
  const askedAgain = (c) => !!c && c.requested === true && c.update === true;
  function staysDeleted(have, incoming){
    if (!incoming || askedAgain(incoming)) return false;
    const root = String(incoming.id);
    for (const c of have.values())
      if (c && c.deleted && (c.id === root || c.statement === root || (incoming.replaces && c.fact === incoming.replaces))) return true;
    return false;
  }
  // What to write for one card of a round's file: merge() for the card, or for each sibling of a
  // statement. An update of a statement also lays to rest (`gone`, out of review for good) a
  // card of its old text that the new one no longer has (fewer blanks, or one blank where there
  // were several, and the other way round).
  function mergeAll(have, incoming, today, n){
    if (staysDeleted(have, incoming)) return [];            // #758
    if (incoming && incoming.again === true)
      for (const c of have.values()) if (c && !c.gone && (c.id === incoming.id || c.statement === incoming.id)) return [];
    const sibs = siblings(incoming), out = [];
    for (const s of sibs) {
      const card = merge(have.get(s && s.id), s, today, n);
      if (card) out.push(card);
    }
    // A card of this file that is here already, the blanks it takes the place of not yet at rest (the
    // visit that added it stopped there, or a blank was reviewed elsewhere just then): they go now,
    // whatever is newer than this round apart. A file is read once: nothing else would take them out.
    const here = sibs.some(s => { const h = s && have.get(s.id); return !!h && !h.gone && !!h.session && h.session === s.session; });
    const goes = (c) => !!c && !c.gone && (out.length > 0 || here && !newer(c, incoming));
    // #664: a card split from a statement lays the statement's blanks to rest (its fact key is the
    // statement's key); a file read again finds them gone already
    if (incoming && typeof incoming.replaces === "string" && incoming.replaces)
      for (const c of [...have.values()].filter(goes))
        if (c.fact === incoming.replaces)
          out.push(Object.assign({}, c, {gone: today, retired: false, suspended: false, flag: null, suggestion: null}));
    if (incoming && incoming.update === true) {
      const ids = new Set(sibs.map(s => s && s.id)), root = String(incoming.id);
      for (const c of [...have.values()].filter(goes))
        if ((c.id === root || c.statement === root) && !ids.has(c.id))
          out.push(Object.assign({}, c, {gone: today, retired: false, suspended: false, flag: null, suggestion: null}));
    }
    return out;
  }
  // Suggest: what the learner thinks belongs on this card, one line of at most SUGGEST_MAX
  // characters. The card stays in review; the next preparation's author weighs it (and the
  // checker verifies any rewrite), and the rewrite, merged as an update, settles it. Empty text
  // withdraws it. Returns the card as it is to be stored.
  const SUGGEST_MAX = 300;
  function suggest(card, text, today){
    const t = String(text ?? "").replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]/g, " ")
                                .replace(/\s+/g, " ").trim().slice(0, SUGGEST_MAX);
    return Object.assign({}, card, {suggestion: t ? {text: t, on: today} : null});
  }
  // The engine's answers to suggestions the author did not take up (cards/suggestions.json:
  // [{id, text, on, reason}]): a card still holding that suggestion (same text) lets it go and
  // keeps the answer, shown with its answer next time. Returns the cards that changed.
  function applyReplies(cards, list){
    const by = new Map();
    for (const r of Array.isArray(list) ? list : []) if (r && r.id && r.text && r.reason) by.set(String(r.id), r);
    const out = [];
    for (const c of cards) {
      const r = by.get(c.id) || (c.statement ? by.get(c.statement) : undefined);   // #201: a sibling, by its statement
      if (!r || !c.suggestion || c.suggestion.text !== String(r.text)) continue;
      out.push(Object.assign({}, c, {suggestion: null,
        reply: {text: String(r.text).slice(0, SUGGEST_MAX), reason: String(r.reason).slice(0, SUGGEST_MAX), on: r.on || null}}));
    }
    return out;
  }
  // What to write for one card of a round's file, given the deck's card of that id (or none):
  // a new card, or null (already in the deck: a close run again, or the same fact from an
  // earlier round), or (#105) the card rewritten: an update (`update: true`) from a later round
  // than the one the deck holds replaces its content and restarts it as new, under the same
  // fact key and id. A flag or a suspension is settled by the rewrite, and a retired card comes
  // back to review: retiring said "I know this" of the old text, and what changed is what the
  // learner must now learn (Retire is offered again once the new text is known). The same
  // update read twice changes nothing (its round is the card's).
  function merge(existing, incoming, today, n){
    if (!existing) return fromRound(incoming, today, n);
    if (!incoming || incoming.update !== true || incoming.id !== existing.id || !newer(incoming, existing)) return null;
    const card = fromRound(incoming, today, n);
    if (!card) return null;
    card.added = existing.added || today;
    card.updated = today;
    card.reply = existing.reply || null;     // an answer not yet shown survives the rewrite
    return card;
  }
  // is round file card `a` from a later round than the deck's card `b`? (released date, then round id)
  function newer(a, b){
    const ra = String(a.released || ""), rb = String(b.released || "");
    if (ra !== rb) return ra > rb;
    return String(a.session || "") > String(b.session || "");
  }
  // #108: the suspensions the engine sent (cards/suspended.json: [{id, session, reason}], reason
  // "source_changed", or "claim_doubt" for an UNSIGNED card whose claim was found wrong or changed,
  // #756: a flag is this page's own). A card listed for the version it holds (its
  // round) is set aside; a card set aside for either and no longer listed comes back. A
  // card already set aside (a flag, #106) is left as it is. A deleted card (#758) is set aside too,
  // for the day it is brought back, and stays so until then. Returns the cards that changed.
  // A card on `rewritten` ([{id, session}]) is off the list because that round rewrote it: until the
  // rewrite is here (its file missing, or not read yet) the outdated text stays aside.
  const ENGINE_REASONS = ["source_changed", "claim_doubt"];
  function applySuspensions(cards, list, rewritten){
    const want = new Map(), sent = new Map();
    for (const x of Array.isArray(rewritten) ? rewritten : []) if (x && x.id) sent.set(String(x.id), String(x.session));
    for (const x of Array.isArray(list) ? list : []) if (x && x.id && ENGINE_REASONS.includes(x.reason)) want.set(String(x.id), x);
    const out = [];
    for (const c of cards) {
      const w = want.get(c.id) || (c.statement ? want.get(c.statement) : undefined);   // #201: every sibling
      if (w && (w.session == null || w.session === c.session)) {
        if (!c.suspended) out.push(Object.assign({}, c, {suspended: String(w.reason)}));
      } else if (ENGINE_REASONS.includes(c.suspended) && !c.deleted) {
        const r = sent.get(c.id) || (c.statement ? sent.get(c.statement) : undefined);
        if (r && r !== String(c.session)) continue;
        out.push(Object.assign({}, c, {suspended: false}));
      }
    }
    return out;
  }
  // #756: the cards whose claims a physician has signed since (cards/signed.json: [{id, session,
  // signed}]): the version the deck holds (its round) loses the mark and keeps everything else, its
  // schedule and reviews included. Returns the cards that changed.
  function applySigned(cards, list){
    const by = new Map();
    for (const x of Array.isArray(list) ? list : []) if (x && x.id && x.session) by.set(String(x.id), x);
    const out = [];
    for (const c of cards) {
      const x = isUnsigned(c) ? by.get(c.id) || (c.statement ? by.get(c.statement) : undefined) : undefined;
      if (!x || x.session !== c.session) continue;
      const text = String(c.cloze || "");
      out.push(Object.assign({}, c, {unsigned: false, signed: x.signed || null,
        cloze: text.startsWith(UNSIGNED_MARK) ? text.slice(UNSIGNED_MARK.length) : text}));
    }
    return out;
  }
  // an address with a user name or a backslash before its path can look like another place: "" then, and it stays text
  const honest = (url) => /^https?:[\/\\]*[^\/?#]*[@\\]/i.test(url) ? "" : url;
  // the notice of an UNSIGNED card, shown above its text on both sides, with the source's address
  // (never the source's own words, which could give the answer away before it is shown)
  function unsignedHTML(c){
    if (!isUnsigned(c)) return "";
    const link = honest(trimLink((String(c.source || "").match(/https:\/\/[^\s<>"']+/i) || [""])[0]));
    return `<b>UNSIGNED</b><span>No physician has signed the dose or threshold on this card. It was checked against its source only: read the source before you rely on it.</span>`
      + (link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">Open the source</a>` : "");
  }
  const active = (c) => c && !c.gone && !c.retired && !c.suspended && !c.flag;
  const isNew = (c) => !c.state || c.state === "new";
  const firstReview = (c) => Array.isArray(c.log) && c.log.length ? c.log[0][0] : null;
  const newDoneOn = (cards, day) => cards.filter(c => firstReview(c) === day).length;
  // A card's place in the day's shuffle: a number from its id and the day alone (FNV-1a, then mixed), so
  // the order stays put all day, on every device, and is another one tomorrow.
  function place(id, day){
    let h = 2166136261;
    for (const ch of day + "/" + id) h = Math.imul(h ^ ch.codePointAt(0), 16777619);
    h = Math.imul(h ^ h >>> 16, 0x85ebca6b); h = Math.imul(h ^ h >>> 13, 0xc2b2ae35);
    return (h ^ h >>> 16) >>> 0;
  }
  // The day's queue: the due reviews and the new cards up to the day's allowance, in one random order
  // (`place`), so that cards of one topic, written or due together, do not stand side by side.
  // Which new cards the allowance takes: cards from a gap first, then the rounds' cards, then the cards
  // from past rounds (#110's backfill, whenever it was run), each by the day they were released and at
  // random within it. `opts.tag` keeps one tag (#107's filter and cram use it).
  // A card failed today (Again) comes after all of them, the new ones too, so it is the next card only
  // when no other is left. Of several, the one failed longest ago first: by `opts.failed`, the ids in the
  // order they were failed in this sitting; a card not in it was failed before, fewest looks today first.
  function queue(cards, today, set, opts){
    const o = opts || {};
    const pool = cards.filter(c => active(c) && (!o.tag || (c.tags || []).includes(o.tag)));
    const at = new Map(pool.map(c => [c, place(String(c.id), today)]));
    const mixed = (a, b) => at.get(a) - at.get(b);
    // oldest due first, and the new ones as they were written: which card of a group is today's
    const byDue = (a, b) => (a.due < b.due ? -1 : a.due > b.due ? 1 : 0) || (a.id < b.id ? -1 : 1);
    const due = pool.filter(c => !isNew(c) && c.due && c.due <= today).sort(byDue);
    const turn = (c) => (o.failed || []).lastIndexOf(c.id);
    const looks = (c) => (Array.isArray(c.log) ? c.log : []).filter(r => r[0] === today).length;
    const again = due.filter(c => c.last === today).sort((a, b) => turn(a) - turn(b) || looks(a) - looks(b) || byDue(a, b));
    const left = Math.max(0, set.new_per_day - newDoneOn(cards, today));
    const waited = (a, b) =>
      (b.from_gap ? 1 : 0) - (a.from_gap ? 1 : 0) || (a.backfill ? 1 : 0) - (b.backfill ? 1 : 0)
      || String(a.released || "").localeCompare(String(b.released || ""));
    const fresh = pool.filter(isNew).sort((a, b) =>
      waited(a, b) || String(a.session || "").localeCompare(String(b.session || "")) || (a.n || 0) - (b.n || 0));
    // #201, #664: the cards of a group (a statement's blanks, and the single cards of one subject
    // in one setting) are buried as Anki buries siblings: once one is reviewed today, the others
    // wait for another day, and the queue holds one card of a group a day
    const seen = new Map();
    for (const c of cards) if (c && !c.gone && groupOf(c) && c.last === today) {
      const g = groupOf(c);
      if (!seen.has(g)) seen.set(g, new Set());
      seen.get(g).add(c.id);
    }
    const taken = new Set();
    const free = (c) => {
      const g = groupOf(c);
      if (!g) return true;
      const done = seen.get(g);
      if ((done && [...done].some(id => id !== c.id)) || taken.has(g)) return false;
      taken.add(g);
      return true;
    };
    const first = due.filter(c => c.last !== today).filter(free), later = again.filter(free);
    const taking = fresh.filter(free).sort((a, b) => waited(a, b) || mixed(a, b)).slice(0, left);
    return first.concat(taking).sort(mixed).concat(later);
  }
  // The card after rating g today, with the review in its log: [date, rating, elapsed days, interval]
  function review(card, g, today, set){
    const next = FSRS.schedule(card, g, today, set.retention);
    const out = Object.assign({}, card, {state: next.state, s: next.s, d: next.d, last: next.last, due: next.due,
                                         reps: next.reps, lapses: next.lapses});
    if (out.reply) out.reply = null;             // the answer to a suggestion was shown with this review
    out.log = (Array.isArray(card.log) ? card.log.slice() : []).concat([[today, g, next.elapsed, next.ivl]]);
    return out;
  }
  // #106: what the close reads back besides the counts, by fact key and blueprint tag only (no
  // card text): the cards failed in review (FSRS lapses; the engine decides which are struggling),
  // the cards set aside until rewritten, and recall by topic over the last RECALL_DAYS days
  // (scheduled reviews only: a second look the same day is not a test of memory).
  // #758: the deleted cards, by fact key alone, so that no round writes them again: `deleted` the
  // keys; the old statements' two-part keys are left out, and `no_statements` says so, once none
  // is left in the deck (Claude passes the summary on at every close, so it is kept short).
  const LIST_MAX = 200, RECALL_DAYS = 90, DELETED_MAX = 1000;
  function deletions(cards){
    const twoPart = (f) => String(f).split("/").length === 2;
    const live = new Set(cards.filter(c => c && !c.gone && c.fact).map(c => c.fact));
    const facts = [...new Set(cards.filter(c => c && c.deleted && c.fact).map(c => c.fact))].filter(f => !live.has(f)).sort();
    const none = facts.some(twoPart) && ![...live].some(twoPart);
    return {deleted: (none ? facts.filter(f => !twoPart(f)) : facts).slice(0, DELETED_MAX), no_statements: none};
  }
  function feedback(cards, today){
    const keep = (c) => ({fact: c.fact || null, topic: c.topic || null, subtopic: c.subtopic || null});
    // one entry per key: a statement's siblings share it (#201), the most lapses kept
    const once = (list) => { const s = new Set(); return list.filter(c => !s.has(c.fact) && s.add(c.fact)); };
    const lapsed = once(cards.filter(c => active(c) && c.lapses > 0 && c.fact)
                        .sort((a, b) => b.lapses - a.lapses || (a.id < b.id ? -1 : 1))).slice(0, LIST_MAX)
                        .map(c => Object.assign(keep(c), {lapses: c.lapses}, c.statement ? {
                          // a statement's blanks that lapsed, each with its own lapses
                          blanks: cards.filter(s => active(s) && s.statement === c.statement && s.lapses > 0)
                                       .sort((a, b) => a.blank - b.blank).map(s => ({blank: s.blank, lapses: s.lapses}))} : {}));
    const suspended = once(cards.filter(c => c && !c.gone && !c.retired && c.suspended && c.fact)
                           .sort((a, b) => (a.id < b.id ? -1 : 1))).slice(0, LIST_MAX)
                           .map(c => Object.assign(keep(c), {reason: String(c.suspended === true ? "flagged" : c.suspended),
                                                             tags: Array.isArray(c.tags) ? c.tags.map(String) : []}));
    // the learner's suggestions (their own words, never the card's text), for the next author
    const suggested = once(cards.filter(c => c && !c.gone && !c.retired && c.fact && c.suggestion && c.suggestion.text)
                           .sort((a, b) => (a.id < b.id ? -1 : 1))).slice(0, LIST_MAX)
                           .map(c => Object.assign(keep(c), {text: String(c.suggestion.text).slice(0, SUGGEST_MAX),
                                                             on: c.suggestion.on || null,
                                                             tags: Array.isArray(c.tags) ? c.tags.map(String) : []}));
    const from = FSRS.addDays(today, -RECALL_DAYS), recall = Object.create(null);      // a topic may have any name
    for (const c of cards) {
      if (!c || !c.topic || !Array.isArray(c.log)) continue;
      for (const r of c.log) {
        if (!Array.isArray(r) || !(r[2] > 0) || String(r[0]) < from) continue;
        const t = recall[c.topic] || (recall[c.topic] = [0, 0]);
        t[0] += 1; if (r[1] > 1) t[1] += 1;
      }
    }
    // #756: the cards still marked UNSIGNED (a deleted one too: it may come back), so that the close
    // knows which marks are off
    const unsigned = [...new Set(cards.filter(c => isUnsigned(c) && c.fact && (!c.gone || c.deleted)).map(c => c.fact))].sort().slice(0, DELETED_MAX);
    return {unsigned, lapsed, suspended, suggested, recall_by_topic: recall, recall_days: RECALL_DAYS};
  }
  // The small document Claude reads at the close (deck/summary): counts only, no card text.
  function summary(cards, today, set, merged){
    const act = cards.filter(active);
    const cum = [];
    for (let k = 0; k < SUMMARY_DAYS; k++) {
      const day = FSRS.addDays(today, k);
      cum.push(act.filter(c => !isNew(c) && c.due && c.due <= day).length);
    }
    const fresh = act.filter(isNew).length;
    return {format: 1, version: VERSION, updated: today, total: cards.filter(c => !c.gone).length, new: fresh,
            new_left: Math.max(0, set.new_per_day - newDoneOn(cards, today)), new_per_day: set.new_per_day,
            retention: set.retention, due_from: today, due_cum: cum,
            merged: (merged || []).slice(-MERGED_KEEP), ...feedback(cards, today), ...deletions(cards)};
  }
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  // the cloze as HTML: every part escaped; the blank as […] (or its hint) until revealed. With
  // `blank` (a statement's sibling, #201) only that blank is hidden: the others read as text,
  // so the whole statement is shown at every review
  function clozeHTML(text, reveal, blank){
    const re = /\{\{c(\d+)::([\s\S]*?)(?:::([\s\S]*?))?\}\}/g;
    let out = "", at = 0, m;
    if (String(text || "").startsWith(UNSIGNED_MARK)) {      // #756: wherever the text is shown
      out = `<span class="unsigned-mark">UNSIGNED</span> `;
      text = text.slice(UNSIGNED_MARK.length);
    }
    while ((m = re.exec(String(text || "")))) {
      out += esc(text.slice(at, m.index));
      const hidden = !Number.isInteger(blank) || +m[1] === blank;
      out += !hidden ? esc(m[2]) : reveal ? `<span class="answer">${esc(m[2])}</span>` : `<span class="blank">[${esc(m[3] || "…")}]</span>`;
      at = m.index + m[0].length;
    }
    return out + esc(String(text || "").slice(at));
  }
  // #206: a visual card's figure, as the round's file gives it ({link, source, look}, `sign_in`
  // for a page behind a sign-in), or null when it is not one
  function figureOf(f){
    if (!f || typeof f !== "object") return null;
    const str = (v) => typeof v === "string" ? v.replace(/\s+/g, " ").trim() : "";
    const fig = {link: str(f.link), source: str(f.source), look: str(f.look)};
    if (!/^https?:\/\/\S+$/i.test(fig.link) || !fig.source || !fig.look) return null;
    if (f.sign_in === true) fig.sign_in = true;
    return fig;
  }
  // the figure on a card's back: a link (https only, the runtime's rule; any other address
  // stays text) to the page, named by its source, with what to look at
  function figureHTML(f){
    const fig = figureOf(f);
    if (!fig) return "";
    const name = esc(fig.source);
    const link = /^https:\/\//i.test(fig.link) && honest(fig.link)
      ? `<a href="${esc(fig.link)}" target="_blank" rel="noopener noreferrer">${name}</a>`
      : `${name} (${esc(fig.link)})`;
    return `Figure: ${link}. Look at ${esc(fig.look)}`;
  }
  // a source line: text escaped, https addresses alone as links (the runtime's rule for links
  // found in stored data); any other address stays text
  function sourceHTML(text){
    return String(text || "").split(/(https:\/\/[^\s<>"']+)/i).map((part, i) => {
      if (i % 2 === 0) return esc(part);
      const url = trimLink(part);
      if (!honest(url)) return esc(part);
      return `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a>${esc(part.slice(url.length))}`;
    }).join("");
  }
  // an address found in a line of text, without the punctuation of the sentence after it; a closing
  // bracket stays when the address opened it (a DOI such as S0140-6736(97)11096-0 or …(97))
  function trimLink(url){
    for (;;) {
      const last = url.slice(-1), n = (ch) => url.split(ch).length - 1;
      if (!/[.,;:)\]]/.test(last) || last === ")" && n("(") >= n(")") || last === "]" && n("[") >= n("]")) return url;
      url = url.slice(0, -1);
    }
  }
  const ivlText = (d) => d <= 0 ? "today" : d < 30 ? d + "d" : d < 365 ? Math.round(d / 30) + "mo" : (d / 365).toFixed(1) + "y";
  return {VERSION, DEFAULTS, CONTENT, SUGGEST_MAX, settings, fromRound, merge, mergeAll, siblings, groupOf, blankNumbers, flag, flagAll, isStatement, remove, restore, oldCards, removeOld, restoreOld, perCard, deletions, suggest, applyReplies, feedback, applySuspensions, queue, review, summary, active, isNew, newDoneOn,
          UNSIGNED_MARK, isUnsigned, applySigned, unsignedHTML, esc, honest, clozeHTML, sourceHTML, figureOf, figureHTML, ivlText};
})();
