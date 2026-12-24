// SPDX-License-Identifier: MIT
// The day's cards (#cards) and the deck's options and lists (#deck).
//
//   1 What the two views are made of      the markup; every id here starts with "c-"
//   2 Reading and writing a card          read again before each write, one after another
//   3 Ratings                             the queue of ratings, the second copy, undo
//   4 The card on the screen              show, answer, rate, wrong, delete, suggest
//   5 The end of the day and the chain
//   6 Signing on a card                   for an owner with a signing page
//   7 Opening the deck                    the database, then the round files beside the page
//   8 Deck options                        practise, lists, pace, figures, exports
//   9 The views and what the page tells them
//
// What it reads and writes: cards/<id> (content, schedule, review log), deck/summary (counts Claude reads at
// the close), deck/settings, deck/days (the chain), figures/<id>, figure-marks/<id> and an owner's
// signatures/<id>; deck/signing is read only. The round files are cards/index.json, cards/<session>.json,
// cards/suspended.json, cards/signed.json and cards/suggestions.json, beside the page.
(function(){
  "use strict";
  const F = window.Folio, {esc, count, capital, addDays, daysBetween} = F, S = F.state;
  const $ = (id) => F.$("c-" + id);

  // 1 ---- What the two views are made of ---------------------------------------------------------------
  const CARDS = `
    <div class="card" id="c-card">
      <div class="card-top" id="c-top"><h1 class="card-left"><span class="sr">Cards: </span><span id="c-left"></span></h1><a class="link" href="#deck">Deck options</a></div>
      <p class="line" id="c-only" hidden><span id="c-only-say"></span><button class="link" id="c-only-all" type="button">Show all cards</button></p>
      <p class="line" id="c-cram-bar" hidden><span>Practising <span id="c-cram-tag"></span><span id="c-cram-left" hidden></span>. Your schedule does not change.</span><button class="link" id="c-cram-stop" type="button">Stop</button></p>
      <div class="face" id="c-face" aria-live="polite" hidden>
        <div class="unsigned" id="c-unsigned" role="note" hidden></div>
        <p class="cloze" id="c-cloze"></p>
        <div class="back" id="c-back" hidden>
          <p id="c-context"></p>
          <p class="figure" id="c-figure" hidden></p>
          <img class="shot" id="c-figure-img" alt="Your screenshot of the figure" hidden>
          <p class="source" id="c-source"></p>
          <p class="source" id="c-tags" hidden></p>
          <p class="source" id="c-suggested" hidden></p>
          <div class="line" id="c-retire-box" hidden><span>You know this one well. A retired card leaves review and can be brought back.</span><button class="link" id="c-retire" type="button">Retire</button></div>
          <div class="actions small" id="c-links">
            <button class="link quiet" id="c-suggest" type="button">Suggest a change</button>
            <button class="link quiet" id="c-flag" type="button">Report as wrong</button>
            <button class="link quiet" id="c-delete" type="button">Delete</button>
          </div>
          <div class="stack-form" id="c-suggest-box" hidden>
            <label>What should this card also say? The author of your next round checks it against the sources, and rewrites the card if it holds.<textarea class="area" id="c-suggest-text" maxlength="300" placeholder="Say it is for adults over 50 kg"></textarea></label>
            <div class="actions"><button class="link" id="c-suggest-save" type="button">Send suggestion</button><button class="link quiet" id="c-suggest-cancel" type="button">Cancel</button><button class="link quiet" id="c-suggest-clear" type="button" hidden>Withdraw it</button></div>
          </div>
          <section class="claims" id="c-claims" aria-labelledby="c-claims-h" hidden>
            <h2 class="h3" id="c-claims-h">The claim this card rests on</h2>
            <div id="c-claims-list"></div>
            <div class="sign-panel" id="c-sign-panel" role="group" aria-labelledby="c-sign-h" hidden>
              <h3 class="h3" id="c-sign-h" tabindex="-1"></h3>
              <p id="c-sign-say"></p>
              <div class="stack-form" id="c-sign-edit" hidden>
                <label>The claim<textarea class="area" id="c-sg-statement" maxlength="500"></textarea></label>
                <label>This card (the part in {{c1::…}} is what it hides)<textarea class="area" id="c-sg-card" maxlength="1000"></textarea></label>
                <p class="status" id="c-sg-carried" role="status"></p>
                <label class="tick" id="c-sg-fits-row"><input type="checkbox" id="c-sg-fits">The card is right as it is</label>
                <details class="more" id="c-sg-more"><summary>Source, place and address</summary><div class="stack-form">
                  <label>Source title<input class="input" type="text" id="c-sg-title"></label>
                  <label>Published by<input class="input" type="text" id="c-sg-body"></label>
                  <label>Year<input class="input" type="text" inputmode="numeric" id="c-sg-year"></label>
                  <label>Where in the source<input class="input" type="text" id="c-sg-locator"></label>
                  <label>Source address<input class="input" type="text" inputmode="url" autocapitalize="off" id="c-sg-url"></label>
                  <label>Full-text address (optional)<input class="input" type="text" inputmode="url" autocapitalize="off" id="c-sg-fulltext_url"></label>
                </div></details>
              </div>
              <div class="stack-form" id="c-sign-note" hidden><label>What the source says, or what is wrong (the author of the new card reads the first 300 characters)<textarea class="area" id="c-sg-note" maxlength="1000"></textarea></label></div>
              <div class="change" id="c-sign-change" hidden></div>
              <div class="actions"><button class="link" id="c-sign-go" type="button"></button><button class="link quiet" id="c-sign-cancel" type="button">Cancel</button></div>
              <p class="status err" id="c-sign-err" role="alert"></p>
            </div>
          </section>
        </div>
      </div>
      <div class="finished" id="c-empty" hidden>
        <div class="finished-say"><h1 class="h1" id="c-empty-h" tabindex="-1"></h1><p class="lead" id="c-empty-p"></p></div>
        <div class="chain-box" id="c-chain" hidden></div>
        <div class="actions" id="c-empty-go"></div>
      </div>
      <div class="card-foot" id="c-foot">
        <p class="status" id="c-status" role="status"></p>
        <p class="line" id="c-unsaved" role="status" hidden><span id="c-unsaved-say"></span><button class="link" id="c-unsaved-try" type="button">Try now</button></p>
        <div id="c-undo-bar" hidden><button class="link" id="c-undo-delete" type="button">Undo delete</button></div>
        <div id="c-sign-undo-bar" hidden><button class="link" id="c-sign-undo" type="button">Undo what you marked</button></div>
        <p class="line" id="c-rated" role="status" hidden><span id="c-rated-say"></span><button class="link" id="c-rate-undo" type="button">Undo</button></p>
        <div id="c-bar-show" hidden><button class="go" id="c-show-answer" type="button">Show answer</button></div>
        <div class="rates" id="c-bar-rate" role="group" aria-label="How well did you know it?" tabindex="-1" hidden>
          <button class="rate" id="c-rate-1" type="button">Again<small id="c-ivl-1"></small></button><button class="rate" id="c-rate-2" type="button">Hard<small id="c-ivl-2"></small></button><button class="rate" id="c-rate-3" type="button">Good<small id="c-ivl-3"></small></button><button class="rate" id="c-rate-4" type="button">Easy<small id="c-ivl-4"></small></button>
        </div>
      </div>
    </div>`;
  // a row of "Your deck" that opens its list under itself
  const opens = (id, title, sub, n) => `<button class="row" type="button" id="c-${id}-open" aria-expanded="false" aria-controls="c-${id}"><span class="body"><span class="title">${title}</span> <span class="sub">${sub}</span></span> <span class="right" id="c-n-${n}">0</span></button>`;
  const DECK = `
    <div class="col">
      <div class="top"><a class="link quiet" href="#cards" data-back>Back to cards</a><h1 class="h1">Deck options</h1><p class="lead" id="c-counts"><span id="c-n-total">0</span> <span id="c-n-word">cards</span>, <span id="c-n-due">0</span> due and <span id="c-n-new">0</span> new today.</p></div>
      <section class="sec" id="c-tools"><h2 class="h2">Practise one topic</h2>
        <p class="lead">Go through every card on a topic: your schedule does not change. Or review only that topic’s cards of today, on your schedule.</p>
        <div class="practise"><select class="select" id="c-tag-filter" aria-label="Topic"></select><div class="actions"><button class="link" id="c-cram" type="button">Practise</button><button class="link" id="c-filter" type="button">Only this topic today</button></div></div></section>
      <section class="sec"><h2 class="h2">Your deck</h2><ul class="list">
        <li id="c-figs-row" hidden>${opens("figs", "Figures to add", "Signs, ECGs and scans that need your screenshot", "figs")}
          <div class="panel" id="c-figs" hidden>
            <p class="small meta">A card whose fact is seen comes with a link to a checked figure. Open it, and if it shows what the card says, take a screenshot and add it: it shows with the answer only. A card you have not reviewed yet keeps its answer behind Show answer. On a computer you can paste the screenshot (Ctrl+V or Cmd+V). Your screenshots stay in this deck, private to you.</p>
            <ul class="list" id="c-figs-todo"></ul>
            <div id="c-figs-added-box"><h3 class="h3">Added (<span id="c-n-figs-added">0</span>)</h3><ul class="list" id="c-figs-added"></ul></div>
            <div id="c-figs-skipped-box"><h3 class="h3">Does not fit (<span id="c-n-figs-skipped">0</span>)</h3><ul class="list" id="c-figs-skipped"></ul></div>
            <input type="file" id="c-fig-file" accept="image/*" aria-label="A picture of the figure" hidden>
          </div></li>
        <li id="c-sign-more" hidden><a class="row" href="#signing"><span class="body"><span class="title">Sign claims</span> <span class="sub">Those behind your cards first</span></span></a></li>
        <li id="c-signed-box" hidden>${opens("signed", "Signed on your cards", "Not yet in the claims bank", "signed")}
          <div class="panel" id="c-signed" hidden><p class="small meta">Undo is offered until your next round is prepared or the weekly merge into the claims bank runs. After that a claim marked wrong is changed on your signing page. When you also act on a claim there, the later entry stands, but a signature here never settles a claim in doubt.</p><ul class="list" id="c-signed-list"></ul></div></li>
        <li id="c-aside-box" hidden>${opens("aside", "Set aside with a claim", "They rest on a claim you changed or rejected", "aside")}
          <div class="panel" id="c-aside" hidden><p class="small meta">Bring one back if it is right as it stands. The others come back rewritten.</p><ul class="list" id="c-aside-list"></ul></div></li>
        <li>${opens("retired", "Retired cards", "Kept, and can be brought back", "retired")}
          <div class="panel" id="c-retired" hidden><ul class="list" id="c-retired-list"></ul></div></li>
        <li id="c-old-box" hidden>${opens("old", "Old cards with several blanks", "From before each card held one fact", "old")}
          <div class="panel" id="c-old" hidden><p class="small meta">Deleting them saves a copy (CSV) first where this view can save files. Their facts come back only if a later round covers them. Your other cards stay as they are.</p>
            <button class="link" id="c-old-delete" type="button">Delete them all</button><p class="status" id="c-old-status" role="status"></p></div></li>
        <li id="c-deleted-box" hidden>${opens("deleted", "Deleted cards", "Out of your deck, and can be brought back", "deleted")}
          <div class="panel" id="c-deleted" hidden><div id="c-old-restore-row" hidden><button class="link" id="c-old-restore" type="button">Bring back all the old cards</button></div><ul class="list" id="c-deleted-list"></ul></div></li>
      </ul></section>
      <section class="sec" id="c-deck-pace"><h2 class="h2">Pace</h2><div>
        <div class="field"><label class="label" for="c-set-new">New cards a day</label><input class="number" id="c-set-new" type="number" min="0" max="200" step="1" inputmode="numeric"></div>
        <div class="field"><label class="label" for="c-set-retention">Target recall, %<span class="hint">Higher brings cards back sooner</span></label><input class="number" id="c-set-retention" type="number" min="70" max="99" step="1" inputmode="numeric"></div></div>
        <div><button class="link" id="c-settings-save" type="button">Save the pace</button></div></section>
      <section class="sec" id="c-export-box" hidden><h2 class="h2">Export</h2><p class="lead">Every card with its reviews as a table (CSV), or the cards for Anki (File, then Import).</p><div class="actions"><button class="link" id="c-export-csv" type="button">Export as CSV</button><button class="link" id="c-export-anki" type="button">Export for Anki</button></div></section>
      <p class="status deck-status" id="c-deck-status" role="status"></p>
    </div>`;
  const INTRO = `<div class="top"><h1 class="h1">Your cards come from your rounds.</h1><p class="lead">After each round, the facts worth knowing by heart arrive here. Reviewing them takes a few minutes a day.</p></div>`;

  let today = F.today();
  let cards = [], set = DeckCore.settings(null), merged = [], q = [], cur = null, busy = false, lastSummary = null, summaryTimer = null;
  let filterTag = "", cramList = null, cramTag = "", downloads = null;     // #107
  let marks = new Map(), figTarget = null, figBusy = false;                // #207
  const figOpen = new Set();                                               // rows shown with their answer
  const shots = new Map();                                                 // pictures read this visit
  let signingOwn = null, signing = "", owner = false, sigs = [], signState = null, signOn = null, undoSig = null, kept = "";     // #757; `kept`: a note typed on a card changed meanwhile
  let ready = false, built = false;

  const at = () => (F.router.current || {}).name;                          // the view that is open
  // what happened, in words: under the card, and at the foot of Deck options
  let said = "", failed = false;
  function status(words, err){
    said = words || ""; failed = !!err;
    if (built) for (const id of ["status", "deck-status"]) { $(id).textContent = said; $(id).classList.toggle("err", failed); }
  }
  const holds = (id) => $(id).contains(document.activeElement);
  // topics by name: a card carries the id
  // from the page's file, and for one with no result yet from the blueprint, which is read when it is needed
  const known = new Map();
  let namesAsked = false;
  function name(tag){
    const t = ((S.page && S.page.topics) || []).find(x => x && x.id === tag);
    return (t && t.label) || known.get(String(tag)) || (/^[A-Z][A-Z0-9]*-\d+[a-z]?$/.test(tag) ? "" : String(tag));
  }
  const label = (tag) => name(tag) || String(tag);
  async function learnNames(){
    if (namesAsked || !cards.some(c => (c.tags || []).some(t => !name(t)))) return;
    namesAsked = true;
    try {
      const doc = S.blueprint || await F.files.json("data/blueprint.json");
      for (const a of doc.areas) for (const t of a.topics || []) for (const x of [t].concat(t.subtopics || [])) if (x && x.id && x.label) known.set(String(x.id), String(x.label));
    } catch (e) { return; }                                         // the list goes by the ids, the card names none
    renderComforts(); topicLine(); inWords();
  }
  // The text with its blank as a line, which a screen reader calls "blank" (deck-core.js writes […], or a hint)
  const clozeHTML = (text, shown, blank) => DeckCore.clozeHTML(text, shown, blank).replace(/<span class="blank">\[([\s\S]*?)\]<\/span>/g, (all, hint) =>
    hint === "…" ? `<span class="blank" role="img" aria-label="blank">\u00a0</span>` : `<span class="blank"><span class="sr">blank: </span>${hint}</span>`);
  const inDays = (n) => n <= 0 ? "today" : n === 1 ? "1 day" : n < 60 ? n + " days" : n < 350 ? Math.round(n / 30.4) + " months" : (n / 365).toFixed(1).replace(/\.0$/, "") + (Math.round(n / 36.5) === 10 ? " year" : " years");

  // 2 ---- Reading and writing a card ---------------------------------------------------------------------
  // Another window or device may have reviewed, rewritten or set aside a card since it was read here, and a
  // write from here would put its old text and schedule back. The database has no transactions, so each card
  // is read again just before it is written, and one write follows another.
  // "Not there" is believed only when the database itself says so (Folio.db.sure), never on the word of a copy.
  const read = new Map();                          // card id → the card as last read from the database or written there
  let partial = false;                             // the cards were listed from a copy: nothing is added or worked out from them
  const text = F.textOf, same = F.same;
  let turn = Promise.resolve();
  const inTurn = (fn) => { const p = turn.then(fn); turn = p.catch(() => {}); return p; };

  // A write that nobody answered in time was given up, but may still land. When it does and is not what this
  // page holds by then, the card as last confirmed is written again (what waits for it goes on top).
  async function putDoc(card){
    try { await F.db.set("cards/" + card.id, card, {own: true}); }
    catch (e) {
      if (e && e.late) e.call().then(() => {
        const id = card.id, k = (card.log || []).map(r => r[4]).pop(), mine = read.get(id);
        if (same(cards.find(c => c.id === id), card)) read.set(id, card);
        else if (mine && !same(mine, card) && !ratings.some(x => x.op === "rate" && x.k === k)) { ratings.push({op: "mend", id, doc: card}); work(); }
      }, () => {});
      throw e;
    }
  }
  async function putCard(card){ await putDoc(card); read.set(card.id, card); }
  // "write": it is as it was read here, or is confirmed not to be there. "moved": changed elsewhere, and taken
  // over as it is there; what was to be written is not. "saved": it is there already (a write whose answer was
  // lost). A card changed here alone, its write refused, is written as usual: `read` holds it as the database had it.
  async function look(next){
    const now = cleaned(await F.db.sure("cards/" + next.id));
    if (!now || same(now, read.get(next.id))) return "write";
    read.set(now.id, now);
    if (same(now, next)) return "saved";
    rebuild(now.id);
    return "moved";
  }
  // a card into the deck as the page holds it
  function take(card){
    const i = cards.findIndex(c => c.id === card.id);
    if (i >= 0) cards[i] = card; else cards.push(card);
    if (cramList) cramList = cramList.map(c => c.id === card.id ? card : c).filter(DeckCore.active);
  }
  // Writes the changed cards one by one, each read again first; what was written stays written when one
  // fails. Returns whether any had been changed elsewhere, and was not written; `whole`: then none is (a
  // statement's blanks go together). `each(n)` after each, `wrote` collects them.
  const putAll = (changed, o) => o && o.open ? writeAll(changed, o) : inTurn(() => writeAll(changed, o));       // `open`: the caller has the turn
  async function writeAll(changed, o){
    const {whole, each, wrote} = o || {};
    let n = 0, moved = false;
    try {
      const found = [];
      if (whole) for (const next of changed) found.push(await look(next));
      if (found.includes("moved")) return true;
      for (let i = 0; i < changed.length; i++) {
        const next = changed[i], is = whole ? found[i] : await look(next);
        if (is === "moved") { moved = true; continue; }
        if (is === "write") await putCard(next);
        take(next);
        if (last && last.e.id === next.id) offerRateUndo(null);       // the card is no longer as the rating left it
        n++;
        if (wrote) wrote.push(next);
        if (each) each(n);
      }
    } finally { if (n) scheduleSummary(); }
    return moved;
  }
  // The same for changes worked out from the cards (`make`): worked out again on a card changed elsewhere,
  // as it is now. Returns the cards written.
  async function putFrom(make, each, open){
    const wrote = [];
    for (let k = 0; k < 5; k++) if (!await putAll(make(), {each, wrote, open})) return wrote;
    throw new Error("changed again and again");
  }
  // Is the card on the screen no longer the one the page holds (another's version was taken over, or a claim
  // signed elsewhere changed it, since it was shown)? Then it is shown anew and nothing is done with it: a
  // write worked out from what was on the screen would put that back.
  const outOfDate = () => !!cur && cards.find(c => c.id === cur.id) !== cur;
  const movedOn = () => status("This card was changed meanwhile, in another window or on another device: it is shown as it is now, and nothing else was changed here.");
  function shownAnew(){
    if (!outOfDate()) return false;
    movedOn(); showCard();
    return true;
  }

  // 3 ---- Ratings ----------------------------------------------------------------------------------------
  // A rating is put on the card in memory at once, and the next card is shown. It waits in `ratings` until the
  // database has it: tried at once, then after 5, 15 and 45 seconds and every minute, when the connection or
  // the learner is back, and on "Try now". This browser's storage has a second copy, for a page closed
  // meanwhile. An entry:
  //   {k, op: "rate", deck, id, g, day, keep, base, face, log, at, tried, own}
  //     k     its mark, unlike any other. It is the fifth part of the review in the card's log, so that a
  //           rating is known again however often it is tried and whether or not an answer came
  //     deck  the database it belongs to (deck-ids/), since a browser may keep one storage for two pages
  //     base, face, log   the card it was given on, its text and its schedule with the reviews, as numbers
  //     own   the card as it was here, when it had a change that the database does not have yet
  //   {k: "u-…", op: "undo", deck, of, id, was, face, log, at}   takes the rating `of` back; `was`: the schedule before it
  //   {op: "mend", id, doc}   a write given up on has landed over a newer one (in memory only)
  // A rating just given goes on the very card that was read, as every write does; if that changed, it is
  // shown anew. One that had to wait is thrown away only on proof: its mark is in the stored log, or the
  // stored card has another review or another text by now. What else changed there is kept, with the rating on
  // top. A card that cannot be read, or is said not to be there, is no proof: the rating waits.
  // What is done stays in the storage: a rating for three days, as a receipt, and one taken back for thirty, as
  // a gravestone. Should a late write, another device's or another window's, undo either, the next opening
  // finds it and puts it right, or says that it cannot.
  const RATED = ["", "Again", "Hard", "Good", "Easy"], KEY = "cme-rating-", WAITS = [5000, 15000, 45000, 60000], KEEP = {rate: 3 * 864e5, undo: 30 * 864e5};
  const ratings = [];
  let lastAt = 0, last = null, working = null, more = false, retry = null, step = 0;
  const hash = (t) => { let a = 0xdeadbeef, b = 0x41c6ce57; for (let i = 0; i < t.length; i++) { const c = t.charCodeAt(i); a = Math.imul(a ^ c, 2654435761); b = Math.imul(b ^ c, 1597334677); }
    a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909); b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909); return (4294967296 * (2097151 & b) + (a >>> 0)).toString(36); };
  const SCHEDULE = ["state", "s", "d", "last", "due", "reps", "lapses", "reply"];
  const faceOf = (c) => hash(text([DeckSigning.bare(c), c.blank]));
  const logOf = (c) => hash(text([c.state, c.s, c.d, c.last, c.due, c.reps, c.lapses, c.log]));
  // a suggestion, its answer and a physician's signature change nothing of what was rated
  const baseOf = (c) => hash(text(Object.assign({}, c, {cloze: DeckSigning.bare(c), unsigned: null, suggestion: null, reply: null, signed: null})));
  const fits = (c, e) => baseOf(c) === e.base || !e.own && faceOf(c) === e.face && logOf(c) === e.log;
  const has = (c, k) => !!c && Array.isArray(c.log) && c.log.some(r => Array.isArray(r) && r[4] === k);
  const newMark = () => { const r = new Uint32Array(2); try { crypto.getRandomValues(r); } catch (e) { r[0] = Math.random() * 2 ** 32; r[1] = Math.random() * 2 ** 32; } return Date.now().toString(36) + "-" + r[0].toString(36) + r[1].toString(36); };
  const stamp = () => (lastAt = Math.max(lastAt + 1, Date.now()));
  function rated(card, e){
    const next = DeckCore.review(e.own || card, e.g, e.day, {retention: e.keep});
    next.log[next.log.length - 1].push(e.k);
    return next;
  }
  const FIELDS_KEPT = ["k", "op", "deck", "id", "g", "day", "keep", "base", "face", "log", "at", "tried", "own", "of", "was", "quiet", "landed"];
  const plain = (e) => Object.fromEntries(FIELDS_KEPT.filter(f => e[f] !== undefined).map(f => [f, e[f]]));
  const keepCopy = (e) => { if (e.k) e.unkept = !F.local.set(KEY + e.k, plain(e)); };
  const dropCopy = (e) => { if (e.k) F.local.del(KEY + e.k); };
  const isDay = (d) => /^\d{4}-\d{2}-\d{2}$/.test(String(d)) && !isNaN(Date.parse(d)) && new Date(Date.parse(d)).toISOString().slice(0, 10) === d;
  const isNum = (v) => typeof v === "string" && /^[a-z0-9]{1,14}$/.test(v);
  const sound = (e) => !!e && typeof e === "object" && typeof e.k === "string" && /^(?!\.\.?$)[A-Za-z0-9_.~:@+-]{1,120}$/.test(String(e.id)) && Number.isFinite(e.at) && isNum(e.face) && isNum(e.log)
    && (e.op === "rate" ? [1, 2, 3, 4].includes(e.g) && isDay(e.day) && e.keep > 0 && e.keep < 1 && isNum(e.base) : e.op === "undo" && typeof e.of === "string" && !!e.was && typeof e.was === "object");
  // The second copies of this browser that belong to this deck. Another window's are among them: trying one
  // twice changes nothing. What nobody can read goes.
  function copies(){
    const out = [], junk = [];
    try {
      const s = window.localStorage;
      for (let i = 0; i < s.length; i++) { const k = s.key(i); if (k && k.startsWith(KEY)) { const e = F.local.get(k); if (sound(e) && KEY + e.k === k) { if (ours(e)) out.push(e); } else junk.push(k); } }
    } catch (e) { /* no storage here */ }
    junk.forEach(F.local.del);
    return out;
  }
  // Receipts and gravestones past their time go, wherever the page is opened.
  function sweep(){ for (const e of copies()) if (e.landed && Date.now() - e.at > KEEP[e.op]) dropCopy(e); }

  // Which database is this? Its names stand in deck-ids/<name>, random ones: a device that finds none gives it
  // one. Two devices at once give it two, and both are right, so no name is ever written over.
  const MADE = "cme-deck-made";
  let names = null, made = F.local.get(MADE);                     // `made`: given here, and not known to be stored yet
  const ours = (e) => !e.deck || !names || names.has(e.deck) || e.deck === made;
  const deckName = () => made || (names ? [...names].sort()[0] : undefined);
  async function whichDeck(){
    if (names && !made) return;
    const all = await F.db.list("deck-ids");
    if (all.copy) throw new Error("not confirmed");
    names = new Set(all.map(d => String(d.id)));
    const stored = () => { names.add(made); made = null; F.local.del(MADE); };
    if (made && names.has(made)) stored();
    if (!made && !names.size) { made = F.local.get(MADE) || newMark(); F.local.set(MADE, made); }        // another window may have begun
    if (made) F.db.set("deck-ids/" + made, {id: made}).then(stored, () => { /* asked again with the next rating */ });
    for (const e of ratings) if (e.k && !e.deck) { e.deck = deckName(); keepCopy(e); }
  }

  // What was taken back here: its gravestone, in this page's memory and in the storage.
  const takenBack = new Map();
  const grave = (k) => { if (!k) return null; if (takenBack.has(k)) return takenBack.get(k); const u = F.local.get(KEY + "u-" + k); return sound(u) && u.of === k && ours(u) ? u : null; };
  // The card without its last review, when that is the one `u` takes back; else null.
  function reversed(c, u){
    const l = c && Array.isArray(c.log) ? c.log : [];
    if (!l.length || l[l.length - 1][4] !== u.of) return null;
    const out = Object.assign({}, c, {log: l.slice(0, -1)});
    for (const f of SCHEDULE) { delete out[f]; if (f in u.was) out[f] = u.was[f]; }
    return logOf(out) === u.log ? out : null;
  }
  // The card without a rating that was taken back here, should one have come back.
  function cleaned(c){
    for (let i = 0; c && i < 5; i++) { const l = c.log || [], u = l.length ? grave(l[l.length - 1][4]) : null, was = u && reversed(c, u); if (!was) break; c = was; }
    return c;
  }
  // Takes over what an earlier visit, or the version of the page before this one, left waiting.
  function adopt(list){
    const have = new Set(ratings.map(e => e.k));
    for (const e of list) {
      if (!sound(e) || e.landed || have.has(e.k) || !ours(e)) continue;
      if (e.op === "rate" && grave(e.k)) { dropCopy(e); continue; }          // taken back in another window
      have.add(e.k); lastAt = Math.max(lastAt, e.at); ratings.push(e);
      if (e.op === "undo") takenBack.set(e.of, e);
    }
    ratings.sort((a, b) => (a.at || 0) - (b.at || 0));
  }
  // The receipts against the cards just listed (never against a copy, which may be older).
  function checkReceipts(){
    sweep();
    for (const e of copies()) {
      const c = read.get(e.id), undo = e.op === "undo";
      if (!e.landed || !c) continue;
      if (!undo && (grave(e.k) || e.face !== faceOf(c))) dropCopy(e);        // taken back, or the card was rewritten since
      else if (undo ? has(c, e.of) : !has(c, e.k)) { delete e.landed; adopt([e]); }
    }
  }
  // A page that has only just been replaced may still have a write on its way, of a rating taken back in it:
  // half a minute later the newest gravestones are looked at once more.
  function lookAgain(){
    const young = copies().filter(e => e.op === "undo" && e.landed && Date.now() - e.at < 120000);
    if (young.length) setTimeout(() => { adopt(young.map(e => Object.assign({}, e, {landed: undefined, quiet: true}))); work(); }, 30000);
  }
  // The card in memory: as the database has it, with what still waits for it on top. The object stays the
  // same when nothing changed: `outOfDate` goes by that.
  function rebuild(id){ const c = expected(id); if (c && !same(cards.find(x => x.id === id), c)) take(c); }
  function expected(id){
    let c = cleaned(read.get(id));
    if (!c) return null;
    for (const e of ratings) if (e.id === id && e.op === "rate" && !has(c, e.k) && fits(c, e)) c = rated(c, e);
    return c;
  }
  const drop = (e) => { const i = ratings.indexOf(e); if (i >= 0) ratings.splice(i, 1); return i >= 0; };
  function landed(e, card){
    read.set(e.id, card);
    if (!drop(e)) return;                                         // taken back while it was being saved
    const u = grave(e.k);
    if (u) { dropCopy(e); adopt([Object.assign({}, u, {landed: undefined})]); more = true; }        // in another window
    else keepCopy({k: e.k, op: "rate", deck: e.deck, id: e.id, g: e.g, day: e.day, keep: e.keep, base: e.base, face: e.face, log: e.log, at: e.at, landed: true});
    if (ready) { rebuild(e.id); scheduleSummary(); keepDays(); }
  }
  // There is proof that the rating cannot be used: it goes, and the learner is told what happened.
  const lost = {reviewed: 0, rewritten: 0};
  function refused(e, now){
    const why = faceOf(now) !== e.face ? "rewritten" : "reviewed", live = last && last.e === e;
    drop(e); dropCopy(e);
    read.set(e.id, now);
    if (ready) rebuild(e.id);
    if (live) offerRateUndo(null);
    if (live && ready && at() === "cards") {
      movedOn();
      if ($("back").hidden && !cramList) showCard();
      return;
    }
    lost[why]++;
    const n = lost.reviewed + lost.rewritten, one = n === 1;
    F.notice(`${capital(count(n, "rating"))} ${one ? "was" : "were"} not used: the ${one ? "card had" : "cards had"} been ${!lost.rewritten ? "reviewed on another device" : !lost.reviewed ? "rewritten" : "reviewed or rewritten"} meanwhile.`,
      {key: "ratings-lost", action: {label: "Close", run: () => { lost.reviewed = lost.rewritten = 0; F.notice.clear("ratings-lost"); }}});
  }
  // One entry, once. Throws when the database could not be asked, did not confirm or did not take it.
  async function settle(e){
    if (e.op !== "mend") {
      await whichDeck();
      if (!ours(e)) { drop(e); return; }                          // another page's: left where it is
      if (e.op === "rate" && grave(e.k)) { drop(e); dropCopy(e); if (ready) rebuild(e.id); return; }
    }
    let now = await F.db.sure("cards/" + e.id);
    if (!ratings.includes(e)) return;                             // taken back meanwhile
    if (e.op === "mend") {
      const mine = read.get(e.id);
      if (mine && same(now, e.doc) && !same(now, mine)) await putDoc(mine);
      drop(e);
      return;
    }
    if (e.op === "undo") {
      if (has(now, e.of)) {
        const was = reversed(now, e);
        if (!was) {                                               // reviewed again on top of it
          drop(e); dropCopy(e); takenBack.delete(e.of); read.set(now.id, now);
          if (ready) { rebuild(e.id); if (cur && cur.id === e.id && outOfDate()) showCard(); }
          return status("This card was changed meanwhile, in another window or on another device, so the rating stands.", true);
        }
        await putDoc(was);
        now = was;
      }
      if (now) read.set(e.id, now);
      drop(e);
      const was = Object.assign({}, e.was); delete was.reply;     // a gravestone holds no words
      const stone = Object.assign({}, e, {was, landed: true});
      takenBack.set(e.of, stone); keepCopy(stone);
      if (!ready) return;
      rebuild(e.id);
      if (now && (faceOf(now) !== e.face || logOf(now) !== e.log)) { if (cur && cur.id === e.id && outOfDate()) showCard(); movedOn(); return; }     // the rating is not there, nor is the card from before it
      scheduleSummary(); keepDays({gone: e.day});
      return;
    }
    if (has(now, e.k)) return landed(e, now);
    if (!now) throw new Error("not there");                       // no proof of anything: it waits
    const on = cleaned(now), live = last && last.e === e && !e.failed && ready && at() === "cards";
    if (live || e.own ? baseOf(on) !== e.base : !fits(on, e)) return refused(e, now);
    const next = rated(on, e);
    e.tried = true; e.on = on;
    keepCopy(e);
    await putDoc(next);
    landed(e, next);
  }
  const waitingOnes = () => ratings.filter(e => e.k && e.failed && !e.quiet);
  // Tries everything that waits, in order; a card's later ratings wait for its earlier ones.
  function work(){
    if (working) { more = true; return working; }
    working = (async () => {
      do {
        more = false;
        const stuck = new Set();
        for (const e of ratings.slice()) {
          if (listing) return;                                    // the cards are being read: again after that
          if (stuck.has(e.id) || !ratings.includes(e)) continue;
          try { await inTurn(() => ratings.includes(e) ? settle(e) : null); }
          catch (err) {
            e.failed = true; e.code = err && err.code; stuck.add(e.id); paintUnsaved();
            if (err && err.late) {                                // nobody answers: the others are tried first next time
              const mine = ratings.filter(x => x.id === e.id);
              mine.forEach(drop); ratings.push(...mine);
              break;
            }
          }
        }
      } while (more);
    })().catch(e => console.error(e)).then(() => {
      working = null;
      if (!ratings.length) { clearTimeout(retry); retry = null; step = 0; }
      else if (!retry) retry = setTimeout(() => { retry = null; step++; work(); }, WAITS[Math.min(step, WAITS.length - 1)]);
      paintUnsaved();
    });
    return working;
  }
  function paintUnsaved(){
    const list = waitingOnes(), n = list.filter(e => e.op === "rate").length, u = list.length - n;
    const what = [n ? count(n, "rating") : "", u ? (u === 1 ? "one rating taken back" : count(u, "rating") + " taken back") : ""].filter(Boolean);
    const one = list.length === 1, codes = list.map(e => e.code), safe = list.every(e => !e.unkept);
    // two things that do not pass by themselves (the runtime's own names for them)
    const then = codes.includes("quota_exceeded") ? "The storage of this page is full. Remove some pictures under Deck options, then try again."
      : codes.some(c => c === "revoked" || c === "not_granted") ? `This page is no longer connected to your cards. ${safe ? `Close it and open it again: ${one ? "it is" : "they are"} kept in this browser until then.` : "Try again before you close it."}`
      : "Keep the page open and it tries again by itself.";
    const say = what.length ? `${capital(F.list(what))} ${one ? "is" : "are"} not saved yet. ${then}` : "";
    const here = built && at() === "cards";
    if (built) { $("unsaved").hidden = !say; if ($("unsaved-say").textContent !== say) $("unsaved-say").textContent = say; }
    if (say && !here) F.notice(say, {key: "ratings", action: {label: "Try now", run: tryNow}}); else F.notice.clear("ratings");
  }
  async function tryNow(){
    const b = $("unsaved-try");
    if (b) b.textContent = "Trying…";
    await work();
    if (b) b.textContent = "Try now";
  }

  function rate(g){
    if (!cur || $("back").hidden) return;
    if (busy) return status("One moment: something is still being saved or read.");
    if (signOn) return status("Finish or cancel what you began on the claim first.", true);     // #757
    if (typing()) return status("Send or cancel the suggestion you are writing first.", true);
    if (!cramList && shownAnew()) return;
    offerUndo(null); offerSignUndo(null); offerRateUndo(null);
                             // #758: Bring back under Deck options from here on
    if (cramList) {                         // practising writes nothing
      cramList = DeckComforts.cramNext(cramList, g);
      return nextCard();
    }
    today = F.today();                      // a review after 04:00 counts on the new day
    // A card reviewed at 01:00 before the day ended at 04:00, or in a time zone further east, has a review
    // dated tomorrow: this one is dated the same, so that a card's log never goes back in time.
    const day = cur.last && daysBetween(today, cur.last) === 1 ? cur.last : today;
    const e = {k: newMark(), op: "rate", deck: deckName(), id: cur.id, g, day, keep: set.retention, base: baseOf(cur), face: faceOf(cur), log: logOf(cur), at: stamp(), tried: false};
    // changed here, but that was not saved (an edit made while signing): it is saved with the rating
    const known = expected(cur.id);
    if (known && !same(known, cur)) Object.assign(e, {own: cur, base: baseOf(known), log: logOf(known)});
    const card = cur, next = rated(card, e);
    ratings.push(e); keepCopy(e);
    take(next);
    last = {e, card, next, on: today};
    ratedOn[today] = (ratedOn[today] || 0) + 1;
    status("");
    nextCard();
    const ivl = next.log[next.log.length - 1][3];
    offerRateUndo(last, `Last card rated ${RATED[g]}. ${ivl <= 0 ? "Back later today." : ivl === 1 ? "Back tomorrow." : `Back in ${inDays(ivl)}.`}`);
    work();
  }
  const typing = () => !$("suggest-box").hidden && $("suggest-text").value.trim() !== ((cur && cur.suggestion && cur.suggestion.text) || "");
  function offerRateUndo(l, say){
    last = l;
    if (!built) return;
    $("rated").hidden = !l; $("rated-say").textContent = l ? say || "Last card rated." : "";
  }
  // Undo: the card is as it was, on the screen with its answer. What the database has is put right by the
  // queue, since the rating may be there, be on its way, or never have left.
  function undoRate(){
    const l = last;
    if (!l) return;
    if (busy) return status("One moment: something is still being saved or read.");
    if (signOn) return status("Finish or cancel what you began on the claim first.", true);
    if (typing()) return status("Send or cancel the suggestion you are writing first.", true);
    offerRateUndo(null);
    const e = l.e, before = e.on || l.card;
    const u = {k: "u-" + e.k, op: "undo", deck: e.deck, of: e.k, id: e.id, at: stamp(), day: e.day, was: Object.fromEntries(SCHEDULE.filter(f => f in before).map(f => [f, before[f]])), face: faceOf(before), log: logOf(before), quiet: ratings.includes(e) && !e.tried};
    takenBack.set(e.k, u);
    keepCopy(u); drop(e); dropCopy(e);
    ratings.push(u);
    take(before);
    ratedOn[l.on] = Math.max(0, (ratedOn[l.on] || 0) - 1);
    status("");
    showCard(before);
    reveal();
    $("bar-rate").focus({preventScroll: true});
    work();
  }

  // 4 ---- The card on the screen ---------------------------------------------------------------------------
  function counts(){
    const due = q.filter(c => !DeckCore.isNew(c)).length, n = cards.filter(c => !c.gone).length;
    $("left").textContent = `${cramList ? cramList.length : q.length} left`;
    $("n-due").textContent = String(due);
    $("n-new").textContent = String(q.length - due);
    $("n-total").textContent = n.toLocaleString("en-GB"); $("n-word").textContent = n === 1 ? "card" : "cards";
  }
  // no card on the screen, so none to rate by a key
  function empty(h, p, go){
    cur = null;
    for (const id of ["top", "face", "bar-show", "bar-rate"]) $(id).hidden = true;
    $("empty").hidden = false; $("empty-h").textContent = h; $("empty-p").textContent = p || "";
    $("chain").hidden = true;
    if ($("empty-go")._html !== go) $("empty-go").innerHTML = $("empty-go")._html = go || "";
  }
  const GO = `<a class="link" href="#">Back to sessions</a><a class="link" href="#deck">Practise one topic</a>`;
  function inWords(){ $("only-say").textContent = filterTag ? `Only ${label(filterTag)}.` : ""; $("cram-tag").textContent = cramList ? label(cramTag) : ""; }
  // The next card of the day, or `card`; none left: the end of the day.
  function showCard(card){
    q = DeckCore.queue(cards, today, set, {tag: filterTag});
    renderComforts();
    $("cram-bar").hidden = !cramList; $("only").hidden = !!cramList || !filterTag;
    inWords();
    if (cramList) $("cram-left").textContent = String(cramList.length);
    cur = card || (cramList || q)[0] || null;
    counts();
    if (cramList && !cur) return empty(`You have been through every card on ${label(cramTag)}.`, "Your schedule is as it was: due cards come at their time.", `<button class="link" type="button" data-stop>Back to your cards</button>`);
    if (!cards.length) return empty("Your cards come from your rounds.", "After each round, the facts worth knowing by heart arrive here. Reviewing them takes a few minutes a day.");
    if (!cur) return endOfDay();
    waitedToday = today;
    $("empty").hidden = true; $("top").hidden = false; $("face").hidden = false; $("back").hidden = true; $("figure-img").hidden = true;
    showUnsigned();
    $("cloze").innerHTML = clozeHTML(cur.cloze, false, cur.blank);
    $("bar-show").hidden = false; $("bar-rate").hidden = true; $("retire-box").hidden = true;
    unarm();
    closeSuggest();
    showClaims();
  }
  const signedSince = (c) => canSign() && !!(c.rests_on || []).length && DeckSigning.allSigned(c, sigs, signState);
  // #756: above the card on both sides, while practising too
  function showUnsigned(){
    $("unsigned").innerHTML = DeckCore.unsignedHTML(cur);
    if ($("unsigned").innerHTML && signedSince(cur)) $("unsigned").innerHTML += "<span>You have signed it since: the mark goes once your next round is prepared.</span>";       // #757
    $("unsigned").hidden = !$("unsigned").innerHTML;
  }
  // Who vouches for the fact: the last sentence of the source line. A signature made on the card counts at once.
  function signedLine(c){
    const v = c.signed, on = signedSince(c) ? c.rests_on.map(r => DeckSigning.latest(sigs, r.id).at).sort().pop()
      : DeckCore.isUnsigned(c) ? null : v && typeof v === "object" ? v.on : v;
    if (isDay(typeof on === "string" ? on.slice(0, 10) : "") && (on.length === 10 || signedSince(c))) return `Signed by a physician, ${F.longDate(on).replace(/^\d+ [A-Z][a-z]+$/, (d) => d + " " + today.slice(0, 4))}.`;
    return v === false || DeckCore.isUnsigned(c) ? "No physician has signed this fact." : "No signature is recorded for this fact.";
  }
  function sourceHTML(c){
    const src = String(c.source || "").trim().replace(/\.$/, ""), date = String(c.date || "");
    const said = src ? DeckCore.sourceHTML(src) + (date && !src.includes(date) ? ` (${esc(date)})` : "") + ". " : "";
    return said + esc(signedLine(c));
  }
  // A second tap at the same place, in the moment after the face has changed, was meant for what was there
  // before: it does not press the button that took its place. A finger that has moved on to another button,
  // however quickly, means it; so does a key.
  const JUST = 400, NEAR = 28, tick = () => typeof performance === "undefined" ? Date.now() : performance.now();
  let turnedAt = -JUST, tapped = null;
  function tooSoon(e){
    if (!e || !e.detail) { tapped = null; return false; }
    const near = tapped && Math.hypot(e.clientX - tapped.x, e.clientY - tapped.y) < NEAR;
    if (near && tick() - turnedAt < JUST) return true;
    tapped = {x: e.clientX, y: e.clientY};
    return false;
  }
  function topicLine(){
    const names = cur ? (cur.tags || []).map(name).filter(Boolean) : [];
    $("tags").textContent = names.length ? "Topic: " + F.list(names) + "." : ""; $("tags").hidden = !names.length;
  }
  function reveal(){
    if (!cur || !$("back").hidden) return;
    turnedAt = tick();
    $("cloze").innerHTML = clozeHTML(cur.cloze, true, cur.blank);
    $("context").textContent = cur.context || ""; $("context").hidden = !cur.context;
    $("figure").innerHTML = DeckCore.figureHTML(cur.figure);   // #206: the back only, never the front
    $("figure").hidden = !$("figure").innerHTML;
    $("source").innerHTML = sourceHTML(cur);
    topicLine();
    $("back").hidden = false;
    showShot(cur);              // #207: the learner's screenshot, back only; after the back is open (#192)
    const pv = FSRS.preview(cur, today, set.retention);
    for (const g of [1, 2, 3, 4]) $("ivl-" + g).textContent = cramList ? "" : inDays(pv[g].ivl);
    $("retire-box").hidden = !!cramList || !DeckComforts.canRetire(cur);
    showSuggested();
    showClaims();
    const held = holds("bar-show");
    $("bar-show").hidden = true; $("bar-rate").hidden = false;
    // on the group, not on a button: a second press of the same key must not rate the card
    if (held) $("bar-rate").focus({preventScroll: true});
  }
  // The button pressed is hidden with its row: the focus goes on to what comes next (Show answer), not back
  // to the top of the page. A long card is read from its top.
  function nextCard(){
    turnedAt = tick();
    const held = holds("bar-rate");
    showCard();
    if (at() === "cards" && window.scrollY > 0) window.scrollTo(0, 0);
    if (held) $($("bar-show").hidden ? "empty-h" : "show-answer").focus({preventScroll: true});
  }

  // #106: "Report as wrong". The first tap asks, the second sets the card aside (suspended, "flagged"): out
  // of review until the next round's preparation rewrites it and the source check verifies it again; the
  // rewrite comes back as a new card.
  let armed = false;
  function unarm(){ armed = false; $("flag").textContent = "Report as wrong"; $("flag").className = "link quiet"; }
  async function flagCard(){
    if (!cur || busy || $("back").hidden) return;
    if (shownAnew()) return;
    if (!armed) { armed = true; $("flag").textContent = "Set this card aside to be rewritten? Tap again"; $("flag").className = "link armed"; return; }
    busy = true;
    today = F.today();
    const all = DeckCore.flagAll(cards, cur, today);     // #201: a statement's siblings with it
    try {
      if (await putAll(all, {whole: true})) movedOn();     // flagged while practising (#107): out of it too (take)
      else status("Set aside. It is rewritten and checked again when your next round is prepared, then comes back as a new card.");
    } catch (e) {
      status("Could not set the card aside. Check the connection and try again.", true);
    } finally { busy = false; }
    // one blank of a statement may be set aside already, and is not rated from here
    if (!failed || outOfDate()) showCard();
  }
  // #758: Delete, on the answer side of any card, in one tap: Undo stands under the card until the next
  // review, and Bring back under Deck options for good.
  let undoCard = null, oldArmed = false, copyFailed = false, copyWait = null;
  function offerUndo(card){ undoCard = card; $("undo-bar").hidden = !card; }
  // Cards were deleted: the card shown stays as it is, answer open or not, unless it is one of them.
  function afterDelete(){
    const gone = new Set(cards.filter(c => c.gone).map(c => c.id));
    if (cramList) cramList = cramList.filter(c => !gone.has(c.id));
    if (!cur || gone.has(cur.id) || outOfDate()) return showCard();
    if (cramList) { $("cram-left").textContent = String(cramList.length); counts(); return renderRemoved(); }
    q = DeckCore.queue(cards, today, set, {tag: filterTag});
    counts();
    renderComforts();
  }
  async function deleteCard(){
    if (!cur || busy || $("back").hidden || shownAnew()) return;
    busy = true;
    today = F.today();
    const gone = cur, all = DeckCore.remove(cards, cur, today);
    try {
      if (await putAll(all, {whole: true})) { movedOn(); busy = false; return showCard(); }
      status(all.length > 1 ? `Deleted, with all ${all.length} blanks of this card.` : "Deleted.");
      offerUndo(gone);
    } catch (e) {
      // some blanks of a statement may be deleted, the one shown among them: never rated from here
      const ids = new Set(all.map(c => c.id)), n = cards.filter(c => ids.has(c.id) && c.gone).length;
      if (n) offerUndo(gone);
      status(n ? `Only ${n} of the ${all.length} blanks of this card were deleted. Check the connection, then tap Delete on it again, or Undo delete.`
               : "Could not delete the card. Check the connection and try again.", true);
    } finally { busy = false; }
    afterDelete();
  }
  async function restoreCard(id){
    const card = cards.find(c => c.id === id);
    if (!card || busy) return;
    const all = DeckCore.restore(cards, card);
    if (!all.length) return;
    busy = true;
    try {
      if (await putAll(all, {whole: true})) { offerUndo(null); movedOn(); busy = false; return showCard(); }
      if (cramList) cramList = all.filter(c => c.id === card.id && DeckCore.active(c) && (c.tags || []).map(String).includes(cramTag)).concat(cramList);
      if (undoCard && all.some(c => c.id === undoCard.id)) offerUndo(null);
      status("Back in the deck, as it was.");
    } catch (e) { status("Could not bring this card back. Check the connection and try again.", true); }
    finally { busy = false; }
    showCard();
  }
  // Suggest: a box under the answer for what the learner thinks belongs on this card. The card stays in
  // review; the suggestion is kept on it until the next round's rewrite settles it.
  function showSuggested(){
    const s = cur && cur.suggestion, r = cur && cur.reply;
    $("suggested").hidden = !s && !r;
    $("suggested").textContent = s ? `Your suggestion (${s.on ? F.fmtDate(s.on) : "sent"}): ${s.text}. It goes to the author with your next round.`
      : r ? `Not added: your suggestion “${r.text}”. ${r.reason}` : "";
    $("suggest").textContent = s ? "Edit your suggestion" : "Suggest a change";
  }
  function closeSuggest(){ $("suggest-box").hidden = true; }
  // Cancel is no yes to a deletion that waits for the box alone: the old cards stay
  function cancelSuggest(){
    closeSuggest();
    if (!copyWait || !copyWait.ready) return;
    copyWait = null;
    unarmOld();
    sayOld("The old cards are still here. Tap Delete them all to delete them.");
  }
  function openSuggest(){
    if (!cur || busy || $("back").hidden) return;
    if (!$("suggest-box").hidden) return cancelSuggest();
    $("suggest-text").value = cur.suggestion ? cur.suggestion.text : "";
    $("suggest-clear").hidden = !cur.suggestion;
    $("suggest-box").hidden = false;
    $("suggest-text").focus({preventScroll: true});
    $("suggest-box").scrollIntoView({block: "nearest"});
  }
  async function saveSuggestion(words){
    if (!cur || busy) return;
    if (outOfDate()) { movedOn(); return refreshCards(cur.id, true); }      // the text typed stays in its box
    busy = true;
    today = F.today();
    const next = DeckCore.suggest(cur, words, today);
    try {
      // the text typed stays in its box, over the card as it is now
      if (await putAll([next], {whole: true})) { movedOn(); busy = false; return refreshCards(cur.id, true); }
      cur = next;
      status(next.suggestion ? "Thanks. Your suggestion goes to the author with your next round: if a source supports it, the card comes back rewritten."
                             : "Suggestion withdrawn.");
      closeSuggest(); showSuggested();
    } catch (e) {
      status("Could not save your suggestion. Check the connection and try again.", true);
    } finally { busy = false; }
  }
  async function retireCurrent(){
    if (!cur || busy || cramList || shownAnew()) return;
    const next = DeckComforts.retire(cur, F.today());
    if (!next) return;
    busy = true;
    try {
      if (await putAll([next], {whole: true})) movedOn(); else status("Retired. Bring it back any time under Deck options.");
    } catch (e) { status("Could not retire this card. Check the connection and try again.", true); }
    finally { busy = false; }
    showCard();
  }
  // The learner's screenshot of the figure, on the answer side only, for every blank of a statement (#207).
  function showShot(card){
    const img = $("figure-img"), key = DeckFigures.keyOf(card), m = marks.get(key);
    img.hidden = true;
    if (!m || m.image !== true) return;
    const put = (url) => { if (url && cur && DeckFigures.keyOf(cur) === key && !$("back").hidden) { img.src = url; img.hidden = false; } };
    if (shots.has(key)) return put(shots.get(key));
    F.db.peek("figures/" + key).then(({data}) => {
      const url = DeckFigures.imageOf(data, key);
      if (url) { shots.set(key, url); put(url); }
    }).catch(() => { /* shown on the next visit */ });
  }

  // 5 ---- The end of the day and the chain -------------------------------------------------------------------
  // The review logs of the cards are what the chain rests on; deck/days adds the days on which nothing was
  // waiting. So a day that could not be written is there again at the next writing.
  let days = null, daysSaved = false, waitedToday = "", drawnOn = "";
  const ratedOn = {};                              // CME day → the ratings given here on it, less those taken back
  const reviewedOn = (day) => cards.some(c => Array.isArray(c.log) && c.log.some(r => Array.isArray(r) && r[0] === day));
  function daysFrom(doc, o){
    const now = F.today(), logs = Chain.seed(cards), known = Object.keys((doc || logs).days || {}).filter(d => d < now).sort();
    let out = Chain.mark(doc || logs, "", "");                                       // a sound copy
    if (o && o.gone && out.days[o.gone] && !reviewedOn(o.gone)) delete out.days[o.gone];     // its only review was taken back
    for (const d of Object.keys(logs.days)) out.days[d] = "r";
    if (known.length) out = Chain.fill(out, known[doc ? known.length - 1 : 0], addDays(now, -1), Chain.waited(cards.filter(DeckCore.active), set.new_per_day > 0));
    if (ratedOn[now] > 0) out.days[now] = "r"; else if (o && o.done && !out.days[now]) out.days[now] = o.done;
    return out.days[now] ? Chain.mark(out, now, out.days[now]) : out;
  }
  // Writes deck/days when it says less than is known; what the cards say stands in the meantime.
  function keepDays(o){
    if (!cards.length || partial) return Promise.resolve();
    if (!o && daysSaved && days && days.days[F.today()]) return Promise.resolve();
    daysSaved = false;
    return F.db.change("deck/days", (now) => { const next = daysFrom(now, o); days = next; return same(now, next) ? undefined : next; }, {sure: true})
      .then(() => { daysSaved = true; }, () => { /* at the next review or visit */ }).then(() => { if (built && !$("chain").hidden) paintChain(false); });
  }
  const U = 342 / Chain.SHOWN;
  // How low each end of each line hangs: a dip around the days missed, wider and deeper for two or more.
  // Today's line climbs all the way back, whatever was missed yesterday.
  function heights(list){
    const n = list.length, y = new Array(n + 1).fill(0);
    for (let a = 0; a < n; a++) {
      if (list[a].kind !== "m") continue;
      let b = a; while (b < n && list[b].kind === "m") b++;
      const one = b - a === 1, D = one ? 8 : 21, H = one ? 2 : 4;
      for (let i = 0; i <= n; i++) {
        const d = i === n && b === n - 1 ? H : i < a ? a - i : i > b ? i - b : 0;
        if (d < H) y[i] = Math.max(y[i], D * Math.pow(1 - d / H, 1.6));
      }
      a = b;
    }
    return y;
  }
  function lineOf(i, y, cls, colour, width, delay){
    const f = 1.7 / U, p = (t) => ((i + t) * U).toFixed(1) + " " + (12 + y[i] + (y[i + 1] - y[i]) * t).toFixed(1);
    return `<path${cls ? ` class="${cls}"` : ""} pathLength="1" d="M${p(f)}L${p(1 - f)}" stroke="var(--${colour})" stroke-width="${width}"${delay ? ` style="animation-delay:${delay}s"` : ""}></path>`;
  }
  function chainHTML(v, anew){
    const list = v.segments, n = list.length, y = heights(list), line = (s, i, ys, cls, delay) => lineOf(i, ys, cls, s.kind === "m" ? "rule" : "mut", s.kind === "m" ? 1 : 2, delay);
    let out = "";
    if (anew && v.fallen.length) { const o = v.fallen, ys = heights(o); out = o.map((s, i) => line(s, i, ys, "fall", (0.5 + (o.length - 1 - i) * 0.028).toFixed(2))).join(""); }
    list.forEach((s, i) => { out += i === n - 1 && s.kind !== "m" ? lineOf(i, y, anew ? "draw" + (v.fallen.length ? " late" : "") : "", "acc", 2.4) : line(s, i, y); });
    return `<svg class="chain" role="img" aria-label="${esc(chainSay(v))}" viewBox="0 0 342 48">${out}</svg>`;
  }
  // what the picture shows and the words under it do not say
  function chainSay(v){
    if (v.missedBefore >= 3) return "The chain broke after three or more missed days. A new one begins";
    const n = v.segments.length, missed = v.segments.filter(s => s.kind === "m").length;
    return (n === 1 ? "The first day" : `The last ${count(n, "day")}`) + (v.missedBefore === 1 && missed === 1 ? ", yesterday missed" : v.missedBefore === 2 && missed === 2 ? ", the two days before today missed" : missed ? `, ${F.words(missed)} missed` : n === 1 ? "" : ", none missed");
  }
  function paintChain(anew){
    const v = days ? Chain.view(days, F.today()) : null, box = $("chain");
    box.hidden = !v || !v.count;
    if (box.hidden) return;
    const key = JSON.stringify(v);
    if (box._shown === key && !anew) return;                       // said and drawn once
    box._shown = key;
    box.innerHTML = chainHTML(v, anew) + `<p class="days">${v.count.toLocaleString("en-GB")} ${v.count === 1 ? "day" : "days"}</p>`
      + (v.broke === F.today() ? `<p class="small meta">The last chain held for ${v.held.toLocaleString("en-GB")} ${v.held === 1 ? "day" : "days"}.</p>` : "");
  }
  function endOfDay(){
    const n = DeckCore.queue(cards, addDays(today, 1), set, {tag: filterTag}).length;
    const tomorrow = n ? `${capital(count(n, "card"))} ${n === 1 ? "is" : "are"} due tomorrow.` : "Nothing is due tomorrow.";
    if (filterTag) return empty(`That’s all on ${label(filterTag)} today.`, tomorrow, GO);
    const anew = waitedToday === today && drawnOn !== today && F.local.get("cme-chain-drawn") !== today;
    empty("That’s all for today.", tomorrow, GO);
    if (anew) { drawnOn = today; F.local.set("cme-chain-drawn", today); }
    const done = () => { if (!cur && !filterTag && !cramList && !$("empty").hidden && cards.length) paintChain(anew); };
    if (days) { days = daysFrom(days, {done: "c"}); done(); } else keepDays({done: "c"}).then(done);
    if (days) keepDays({done: "c"});
  }

  // The summary for the close and for home: written when it changed, a moment after the last review, and
  // when the page is left; one write at a time.
  const AHEAD = 14;
  async function writeSummary(){
    clearTimeout(summaryTimer); summaryTimer = null;
    if (partial || !cards.length && had()) return;                // what is counted from half a deck is worse than the last count
    const now = F.today(), sm = DeckCore.summary(cards, now, set, merged);
    // a page as it lies in the skill (no Anki header filled in) is not the save's page: it reports no
    // version, so the next save replaces it even if its own publish failed (#137)
    if (!DeckComforts.ankiReady) sm.version = null;
    // What waits on each of the coming days as the cards are now, for home, which must say the same number as
    // this view does: due_cum counts every card, and a day shows one of a group (#664).
    const ahead = Array.from({length: AHEAD}, (_, k) => DeckCore.queue(cards, addDays(now, k), set).length);
    sm.queue = {day: now, n: ahead[0]};
    sm.queue_ahead = {from: now, n: ahead};
    S.deckSummary = sm;
    // What the summary says of claims the owner marked wrong or edited keeps a card on them from being released:
    // it is added to and never dropped, but for an entry he has undone here. An entry that cannot be read here
    // (signing is not set up, or it was made in an older deck) stands. So do the rounds another device merged.
    const mine = canSign() ? DeckSigning.moved(sigs, signState) : [], known = new Set(canSign() ? sigs.map(s => s.claim) : []);
    const over = (was) => {
      const told = (was && Array.isArray(was.claims_moved) ? was.claims_moved : []).filter(x => x && x.id && !known.has(x.id) && !undone.has(x.id));
      const rounds = was && Array.isArray(was.merged) ? was.merged.map(String).filter(s => !sm.merged.includes(s)) : [];
      return Object.assign({}, sm, {merged: rounds.concat(sm.merged).slice(-60)}, canSign() || was && was.claims_moved ? {claims_moved: mine.concat(told)} : {});
    };
    if (lastSummary && same(lastSummary, over(lastSummary))) return;
    try { lastSummary = await F.db.change("deck/summary", (was) => { const next = over(was); return same(was, next) ? undefined : next; }, {sure: true}); } catch (e) { return; /* next review or visit */ }
    F.emit("summary", lastSummary);                               // home may have read the number from before
  }
  function scheduleSummary(){ clearTimeout(summaryTimer); summaryTimer = setTimeout(writeSummary, 2500); }

  // 6 ---- Signing on a card (#757) ---------------------------------------------------------------------------
  // The claims of a card signed, edited or rejected where it stands.
  // Shown only when the engine says this learner has a signing page (`signing`) and the runtime says
  // that whoever looks owns this artifact. A signature takes two taps, the second not taken in the
  // first moment (a double tap signs nothing); it can be undone until it is read: `deck/signing`
  // {read, merged, refused}, which the preparation and the weekly merge write, and this page never.
  const SETTLE_MS = 600;
  // A card set aside with a claim comes back only on the owner's word, and never when he had marked the claim
  // wrong. An entry made in an older deck did not come along with the cards: only its trace on the card is left
  // (`signs`), and one that set the card aside and did not edit its claim counts as a Wrong.
  const leftBehind = (c) => (c.signs || []).some(x => x && x.was && "suspended" in x.was && !("rests_on" in x.was) && !sigs.some(s => s.id === x.sig));
  const mayReturn = (c) => DeckSigning.mayReturn(c, sigs, signState) && !leftBehind(c);
  const canSign = () => !!signing && owner;
  const setUp = (state) => !!state && !state.setting_up && state.since === signing;
  // for a bank of one's own, cards/index.json says what the bank took (#841)
  const told = (state) => signingOwn ? Object.assign({}, state, {own: true, merged: signingOwn.merged || null, refused: signingOwn.refused || {}}) : state;
  // Signing was taken back while the page is open: nothing here counts any more, and there are no buttons.
  function noSigning(){
    signing = ""; sigs = []; signState = null;
    if (!built) return;
    if (signOn) closeSign();
    offerSignUndo(null); renderSigned();
  }
  // An entry that was undone here, or was said not to be saved, may land late all the same. This browser
  // remembers it, and it is taken out again instead of being carried out.
  const REFUSED = "cme-no-signature-";
  async function takeOut(id){ await F.db.del("signatures/" + id); F.local.del(REFUSED + id); F.signing.count(); }
  const dataId = (e) => { const b = e && e.target && e.target.closest ? e.target.closest("[data-id]") : null; return b ? b.getAttribute("data-id") : null; };
  // Only once the runtime says he owns the deck: until then nothing in `signatures` is read, let
  // alone finished. And only while `deck/signing` says the same `since` as the engine's file: the time
  // from which the database lets nobody but him write there.
  async function loadSigning(){
    try {
      const state = await F.db.sure("deck/signing");
      if (!setUp(state)) return noSigning();
      F.signing.count();                                     // one that was not counted when it was made
      signState = told(state);
      const all = await F.db.list("signatures", {fresh: true, ms: 60000});
      if (all.copy) throw new Error("not confirmed");
      sigs = all.filter(s => F.local.get(REFUSED + s.id) !== true);
      for (const s of all) if (!sigs.includes(s)) await takeOut(s.id);
      // an entry whose cards could not all be changed when it was made (or made on another device)
      for (const s of sigs.slice().sort((a, b) => a.at < b.at ? -1 : 1)) if (!s.done) await applySign(s);
      // one the bank did not take because the claim had changed or was in doubt: its cards wait
      for (const s of sigs) {
        const no = DeckSigning.refusal(s, signState);
        if (!no || !["changed", "doubt"].includes(no.why) || s.aside) continue;
        const n = await putFrom(() => DeckSigning.setAside(cards, s));
        await putSign(Object.assign({}, s, {aside: true}));
        if (n.length) status(`${n.length} card${n.length === 1 ? " is" : "s are"} set aside: the bank did not take what you signed on ${n.length === 1 ? "it" : "them"}. See Deck options.`);
      }
      const old = await putFrom(() => DeckSigning.enforce(cards, sigs, signState));
      if (old.length) status(`${old.length} card${old.length === 1 ? "" : "s"} written before you changed or rejected ${old.length === 1 ? "its" : "their"} claim ${old.length === 1 ? "is" : "are"} set aside. See Deck options.`);
    } catch (e) {
      if (!sigs.length) signing = "";                      // no controls on what could not be read
      else { inMemory(DeckSigning.enforce(cards, sigs, signState)); status("Some of your entries on claims could not be saved to the cards. Open the deck again with a connection.", true); }
    }
  }
  const inMemory = (changed) => changed.forEach(take);
  async function findOwner(){
    if (!signing) return;
    owner = await F.owner();
    if (!owner) return;
    await loadSigning();
    scheduleSummary();
    if (cur && !$("face").hidden) refreshCards(cur.id, !$("back").hidden);
    else if (!cramList && ready) showCard();
  }
  async function putSign(s){
    s = Object.assign({}, s, {sum: DeckCount.sumOf(s)});
    await F.db.set("signatures/" + s.id, s);
    const i = sigs.findIndex(x => x.id === s.id);
    if (i >= 0) sigs[i] = s; else sigs.push(s);
    F.signing.count();
  }
  async function applySign(s){
    const changed = await putFrom(() => DeckSigning.apply(cards, s, F.today()));
    await putSign(Object.assign({}, s, {done: true}));
    return changed;
  }
  function showClaims(){
    if (signOn) closeSign();
    const on = canSign() && !!cur && !$("back").hidden && !!(cur.rests_on || []).length;
    $("claims").hidden = !on;
    if (!on) return;
    const n = cur.rests_on.length;
    $("claims-h").textContent = n === 1 ? "The claim this card rests on" : `The ${n} claims this card rests on`;
    $("claims-list").innerHTML = DeckSigning.claimsHTML(cur, sigs, signState);
  }
  function closeSign(){ signOn = null; $("sign-panel").hidden = true; $("sign-err").textContent = ""; }
  function cancelSign(){
    if (busy || !signOn) return;
    if (signOn.act === "edit" && signOn.step === 2) return stepSign(1);
    closeSign();
  }
  const FIELDS = ["statement", "title", "body", "year", "locator", "url", "fulltext_url"];
  function claimAction(e){
    const b = e && e.target && e.target.closest ? e.target.closest("[data-act]") : null;
    const claim = b && cur ? (cur.rests_on || [])[+b.getAttribute("data-id")] : null, act = b ? b.getAttribute("data-act") : null;
    if (!claim || !claim.id || !canSign() || busy || $("back").hidden) return;
    if (["sign", "edit"].includes(act) && DeckSigning.doubted(claim)) return;
    if (act === "undo") { const s = DeckSigning.latest(sigs, claim.id); return undoSign(s && s.id); }
    if (!["sign", "edit", "dispute"].includes(act) && !(act === "withdraw" && signingOwn)) return;
    signOn = {act, claim, card: cur.id, typed: false};
    if (act === "edit") {
      const v = Object.assign({}, claim, claim.source, {year: claim.source.year ?? "", fulltext_url: claim.fulltext_url || ""});
      for (const k of FIELDS) $("sg-" + k).value = String(v[k] ?? "");
      $("sg-card").value = DeckSigning.bare(cur);
      $("sg-carried").textContent = ""; $("sg-fits").checked = false; $("sg-more").open = false;
    }
    if (act === "dispute") { $("sg-note").value = kept; kept = ""; }
    stepSign(act === "edit" ? 1 : 2);
  }
  function stepSign(step){
    const act = signOn.act, form = act === "edit" && step === 1;
    signOn.step = step; signOn.shown = Date.now();
    $("sign-h").textContent = act === "sign" ? "Sign this claim?" : act === "dispute" ? "Is this claim wrong?" : act === "withdraw" ? "Reject this claim?" : form ? "Edit the claim and this card" : "Sign the claim as edited?";
    $("sign-say").textContent = act === "sign" ? `“${signOn.claim.statement}” Signing says that you read it against its source and it holds.`
      : act === "withdraw" ? "It is never used again. Every card on it leaves review and is rewritten."
      : act === "dispute" ? "It is disputed: no card or key rests on it until it is settled. Every card on it leaves review and is rewritten."
      : form ? "Correct what is wrong. Both change at once." : "Signing says that you read it against its source and it holds as below. Other cards on this claim are set aside when its words change.";
    $("sign-edit").hidden = !form; $("sign-note").hidden = act !== "dispute"; $("sign-change").hidden = act !== "edit" || form;
    $("sign-go").textContent = act === "sign" ? "Yes, sign it" : act === "dispute" ? "Mark it wrong" : act === "withdraw" ? "Yes, reject it" : form ? "Check the edit" : "Yes, sign it as edited";
    $("sign-cancel").textContent = act === "edit" && !form ? "Back" : "Cancel";
    $("sign-err").textContent = "";
    $("sign-panel").hidden = false;
    $("sign-h").focus({preventScroll: true});
    if ($("sign-panel").scrollIntoView) $("sign-panel").scrollIntoView({block: "nearest"});
  }
  // while the owner has not touched the card's text himself, it follows the claim's
  function carryOver(){
    if (!signOn || signOn.typed) return;
    const was = DeckSigning.bare(cur), next = DeckSigning.carry(signOn.claim.statement, $("sg-statement").value, was);
    $("sg-card").value = next || was;
    $("sg-carried").textContent = next ? "The card is changed in the same way: check it." : "";
  }
  // what the form holds, or what is wrong with it
  function readForm(){
    const f = {};
    for (const k of FIELDS) f[k] = $("sg-" + k).value;
    const {edit, probs} = DeckSigning.readEdit(signOn.claim, f);
    const text = String($("sg-card").value || "").trim(), same = text === DeckSigning.bare(cur).trim();
    if (!same) probs.push(...DeckSigning.cardProblems(cur, text));
    if (!Object.keys(edit).length) probs.push(same ? "Nothing is changed" : "Only the card is changed, not the claim: use Suggest or This card is wrong for the card alone");
    else if (edit.statement && same && !$("sg-fits").checked) probs.push("The claim is changed and the card is not: correct the card, or tick that it is right as it is");
    return {edit, probs, card: same ? null : text};
  }
  function showChange(r){
    const esc = DeckCore.esc, c = signOn.claim, say = (v) => v && typeof v === "object" ? [v.title, v.body, v.year].filter(Boolean).join(", ") : v || "none";
    const names = {statement: "The claim", source: "Source", locator: "Where", url: "Address", fulltext_url: "Full text"};
    const row = (name, a, b) => `<p><b>${name}</b><br><s>${esc(a)}</s><br>${esc(b)}</p>`;
    $("sign-change").innerHTML = Object.keys(names).filter(k => k in r.edit).map(k => row(names[k], say(c[k]), say(r.edit[k]))).join("")
      + (r.card === null ? "<p><b>This card</b><br>Stays as it is.</p>" : row("This card", DeckSigning.bare(cur), r.card));
  }
  async function goSign(){
    if (!signOn || busy || !cur || cur.id !== signOn.card || !canSign()) return;
    if (Date.now() - signOn.shown < SETTLE_MS) return;       // the tap that opened it, twice
    const act = signOn.act, claim = signOn.claim, fail = (t) => { $("sign-err").textContent = t; };
    let more = null;
    if (act === "dispute") {
      const note = String($("sg-note").value || "").trim().slice(0, DeckSigning.NOTE_MAX);
      if (!note) return fail("Write what is wrong: a dispute needs a note.");
      more = {note};
    }
    if (act === "edit") {
      const r = readForm();
      if (r.probs.length) { if (signOn.step === 2) stepSign(1); return fail(r.probs.join(". ") + "."); }
      if (signOn.step === 1) { showChange(r); return stepSign(2); }
      more = {edit: r.edit, card: r.card};
    }
    busy = true; $("sign-go").disabled = true;
    const was = cur;
    let saved = null, changed = null;
    try {
      if (await inTurn(() => look(cur)) === "moved") {                    // he read, and corrected, a text that is gone
        kept = more && more.note || "";
        closeSign(); movedOn();
        busy = false; $("sign-go").disabled = false;
        return refreshCards(was.id, true);
      }
      const state = await F.db.sure("deck/signing");        // read since this page was opened? Still set up?
      if (!setUp(state)) {
        noSigning(); status("Signing on cards is not set up any more, so nothing was signed.", true);
        busy = false; $("sign-go").disabled = false;
        return refreshCards(was.id, true);
      }
      signState = told(state);
      // tried again: the same entry, so that a first try whose answer was lost does not leave two
      const what = JSON.stringify([act, claim.id, cur.id, more]);
      if (!attempt || attempt.what !== what) attempt = {what, entry: DeckSigning.entry(cur, claim, act, more, Date.now(), signState, sigs, Math.random().toString(36).slice(2, 10))};
      saved = attempt.entry;
      try { await putSign(saved); }
      catch (e) {
        const id = saved.id; F.local.set(REFUSED + id, true);        // it lands after "Not saved": out again, unless a later try was taken
        if (e && e.late) e.call().then(() => { if (!sigs.some(s => s.id === id)) takeOut(id).catch(() => {}); }, () => {});
        throw e;
      }
      F.local.del(REFUSED + saved.id); attempt = null;
      changed = await applySign(saved);
    } catch (e) {
      if (!saved || !sigs.some(s => s.id === saved.id)) fail("Not saved. Check the connection and try again.");
      else { changed = DeckSigning.apply(cards, saved, F.today()); inMemory(changed); }     // out of review at once, saved at the next visit
    } finally { busy = false; $("sign-go").disabled = false; }
    if (!changed) return;
    const whole = sigs.some(s => s.id === saved.id && s.done);
    closeSign();
    scheduleSummary();
    const others = new Set(changed.filter(c => c.fact !== was.fact && c.suspended === DeckSigning.ASIDE).map(c => c.fact)).size;
    const also = others ? ` ${others} other card${others === 1 ? "" : "s"} on this claim ${others === 1 ? "is" : "are"} set aside; see Deck options.` : "";
    if (!whole) status("It is saved, but not every card on the claim could be changed. Open the deck again with a connection to finish.", true);
    else status((act === "sign" ? "Signed." : act === "withdraw" ? "Rejected. The card leaves review until it is rewritten." : act === "dispute" ? "Marked wrong. The card leaves review until it is rewritten." : "Signed as edited.") + also);
    offerSignUndo(DeckSigning.objects(saved) ? saved.id : null);
    refreshCards(was.id, !DeckSigning.objects(saved));
  }
  let attempt = null;                              // an entry that was not saved: {what, entry}
  const undone = new Set();                        // claims whose entry was undone on this visit
  function offerSignUndo(id){ undoSig = id; $("sign-undo-bar").hidden = !id; }
  async function undoSign(id){
    const s = sigs.find(x => x.id === id);
    if (!s || busy || !canSign()) return;
    if (signOn) closeSign();
    busy = true;
    let done = false;
    try {
      const state = await F.db.sure("deck/signing");        // read while this page was open?
      if (!setUp(state)) { noSigning(); status("Signing on cards is not set up any more, so nothing was changed.", true); }
      else if (DeckSigning.stateOf(s, signState = told(state)) !== "new") status("It has been read, so it cannot be undone. Make a new entry on the claim: the later one stands.", true);
      else {
        // the cards first: a signature left on cards put back is applied again, one gone never is
        await putSign(Object.assign({}, s, {done: false}));
        await putFrom(() => DeckSigning.unapply(cards, id));
        F.local.set(REFUSED + id, true);
        await F.db.del("signatures/" + id);
        F.signing.count();
        sigs = sigs.filter(x => x.id !== id);
        undone.add(s.claim);
        done = true;
        status("Undone: the claim and its cards are as they were.");
      }
    } catch (e) { status("Could not undo it. Check the connection and try again.", true); }
    finally { busy = false; }
    if (undoSig === id) offerSignUndo(null);
    scheduleSummary();
    refreshCards(cur && cur.id, !!cur && (!$("back").hidden || !done));
  }
  // a card set aside with its claim that he finds right as it stands
  async function returnCard(id){
    const card = cards.find(c => c.id === id);
    if (busy || !canSign() || !mayReturn(card)) return;
    busy = true;
    try { if (!setUp(await F.db.sure("deck/signing"))) { noSigning(); status("Signing on cards is not set up any more, so nothing was changed.", true); } else if (await putAll([DeckSigning.brought(card, sigs, signState)], {whole: true})) movedOn(); else status("Back in review, on its schedule."); }
    catch (e) { status("Could not bring this card back. Check the connection and try again.", true); }
    finally { busy = false; }
    if (!cramList) showCard(); else renderSigned();
  }
  function renderSigned(){
    const on = canSign();
    const at = (s) => DeckSigning.stateOf(s, signState), last = (s) => DeckSigning.latest(sigs, s.claim) === s;
    const open = on ? sigs.filter(s => at(s) !== "merged" && (at(s) !== "refused" || last(s))).sort((a, b) => a.at < b.at ? 1 : -1) : [];
    const aside = on ? DeckCore.perCard(cards.filter(c => c.suspended === DeckSigning.ASIDE && !c.gone)) : [];
    $("signed-box").hidden = !open.length;
    $("sign-more").hidden = !canSign();
    $("n-signed").textContent = String(open.length);
    $("signed-list").innerHTML = open.map(s => item(`<p>${esc((s.edit && s.edit.statement) || (s.seen && s.seen.statement) || s.claim)}</p><p class="small meta">${esc(DeckSigning.sayState(s, signState, {}))}${s.note ? " " + esc(s.note) : ""}</p>`,
      last(s) && at(s) === "new" ? act(s.id, "Undo") : "")).join("");
    $("aside-box").hidden = !aside.length;
    $("n-aside").textContent = String(aside.length);
    $("aside-list").innerHTML = aside.map(c => item(clozeText(c), mayReturn(c) ? act(c.id, "Bring back") : "")).join("");
  }
  // the page after its cards changed under it: the card stays, its answer open, when it may
  function refreshCards(id, stay){
    const by = new Map(cards.map(c => [c.id, c]));
    if (cramList) cramList = cramList.map(c => by.get(c.id) || c).filter(DeckCore.active);
    const now = by.get(id);
    if (!stay || !now || !DeckCore.active(now)) return showCard();
    cur = now;
    if (!cramList) q = DeckCore.queue(cards, today, set, {tag: filterTag});
    counts();
    renderComforts();
    showUnsigned();
    $("back").hidden = true;
    reveal();
  }

  // 7 ---- Opening the deck -------------------------------------------------------------------------------------
  const file = (path) => { const p = F.files.json(path); p.catch(() => {}); return p; };
  // New cards from the round files published beside the page: each card written once, keyed on its id (a save
  // run again, or a file read twice, adds nothing). No index (a page just made, or no connection): nothing is
  // added and nothing goes.
  async function mergeRounds(asked){
    let index = null;
    try { index = await asked; } catch (e) { return 0; }
    signingOwn = index && index.signing_own && typeof index.signing_own === "object" ? index.signing_own : null;
    signing = index && typeof index.signing === "string" ? index.signing : "";     // #757: a signing page, and since when
    const sessions = index && Array.isArray(index.sessions) ? index.sessions.filter(s => /^[A-Za-z0-9_-]{1,40}$/.test(String(s))) : [];
    const have = new Map(cards.map(c => [c.id, c]));
    // only a round the summary lists as merged is skipped: a visit that stopped part-way through a round's
    // file finishes it next time (the cards it added are skipped by id)
    const done = new Set(merged);
    let added = 0;
    for (const sid of sessions) {
      if (done.has(sid)) continue;
      let doc = null;
      try { doc = await F.files.json("cards/" + encodeURIComponent(sid) + ".json"); } catch (e) { continue; }
      const list = doc && Array.isArray(doc.cards) ? doc.cards : [];
      const one = async (n) => {
        // a statement comes as one card and is stored as its siblings (#201); an update (#105) keeps its id
        // and is new again; a card another device added or reviewed meanwhile is taken as it is (putFrom)
        const wrote = await putFrom(() => {
          for (const c of cards) if (have.get(c.id) !== c) have.set(c.id, c);
          return DeckCore.mergeAll(have, list[n], today, n).map(c => list[n].signed === undefined || c.gone ? c : Object.assign({}, c, {signed: list[n].signed}));
        }, null, true);
        added += wrote.filter(c => !c.gone).length;
      };
      // each card is asked for just before it is written as new: another device may have added it a moment ago,
      // and reviewed it. Six at a time, for the ones that touch no other card.
      const alone = (c) => c && !c.replaces && !c.update && !c.again && DeckCore.blankNumbers(c.cloze).length < 2;
      for (let n = 0; n < list.length;) {
        let end = n + 1;
        if (alone(list[n])) while (end < list.length && end < n + 6 && alone(list[end])) end++;
        await Promise.all(Array.from({length: end - n}, (_, i) => one(n + i)));
        n = end;
      }
      merged.push(sid); done.add(sid);
    }
    return added;
  }
  // What the engine says of cards the deck has: set aside because their source changed or their claim is in
  // doubt, or back again (#108: cards/suspended.json); a physician's signature since (#756: cards/signed.json);
  // the author's answers to suggestions (cards/suggestions.json). No file: nothing.
  async function applyFile(asked, make){
    let doc = null;
    try { doc = await asked; } catch (e) { return []; }
    return doc ? putFrom(() => make(doc)) : [];
  }

  // What this browser remembers of the deck: how many cards it had, and its pace. An empty answer, or one with
  // far fewer cards than the deck is known to have had, is no deck to work from.
  const memory = () => { const m = F.local.get("cme-deck"); return m && typeof m === "object" && ours(m) ? m : {}; };
  const had = () => Math.max(+(lastSummary || {}).total || 0, +memory().n || 0);
  function nowSigned(list, but){
    const by = new Map((Array.isArray(list) ? list : []).filter(x => x && x.id && x.session && isDay(x.signed)).map(x => [String(x.id), x]));
    return cards.map(c => {
      const x = by.get(c.id) || (c.statement ? by.get(c.statement) : undefined);
      if (!x || x.session !== c.session || but.has(c.id) || DeckCore.isUnsigned(c) || c.gone && !c.deleted || c.signed && c.signed.on >= x.signed) return null;
      return Object.assign({}, c, {signed: {on: x.signed}});
    }).filter(Boolean);
  }
  let loads = 0, listing = 0, loading = null, openedAt = 0, pageNewer = false;
  // The deck as the database has it, then what the files add. `fresh`: again on a page that has it already.
  async function load(o){
    const mine = ++loads, still = () => { if (mine !== loads) throw new Error("asked again"); };
    const asked = tick();
    if (!await F.db.ready()) { if (o && tick() - asked > 5000) Object.assign(o, {title: "Your cards are taking a long time.", text: "Check the connection and try again. If you opened this page outside the Claude app, open it there."});
      else if (o) Object.assign(o, {title: "Your cards could not be reached.", text: "Open this page in the Claude app, signed in, to review your cards. Your reviews are kept with the page."}); throw new Error("no database"); }
    if (o) Object.assign(o, {title: "Your cards could not be loaded.", text: "Check the connection and try again. Nothing you have saved is lost."});
    const files = {index: file("cards/index.json"), suspended: file("cards/suspended.json"), signed: file("cards/signed.json"), replies: file("cards/suggestions.json")};
    // nothing is written while the deck is read: a list from before a review would bring the card back
    listing = mine;
    try {
      await turn;
      const ms = o ? 60000 : 10000;                                // back on a page that has its cards: they are not waited for long
      const [all, settings, sum, seen] = await Promise.all([F.db.list("cards", {ms}), F.db.peek("deck/settings"), F.db.peek("deck/summary"), F.db.list("figure-marks", {ms}), whichDeck().catch(() => { /* asked again with the first rating */ })]);
      still();
      const was = Math.max(+(sum.data || {}).total || 0, +memory().n || 0);
      if (was ? all.length < was / 2 : all.copy && !all.length) {
        if (o) Object.assign(o, {title: "Your cards could not all be read.", text: "Nothing is lost, and nothing was changed. Check the connection and try again."});
        throw new Error("half a deck");
      }
      partial = all.copy && !(was && !sum.copy && all.length >= was);
      F.local.set("cme-deck", {deck: deckName(), n: partial ? was : all.length, pace: settings.data || (settings.copy ? memory().pace : undefined)});
      cards = all.slice();
      read.clear(); for (const c of cards) read.set(c.id, c);
      set = DeckCore.settings(settings.data || (settings.copy ? memory().pace : null)); lastSummary = sum.data;
      marks = new Map(seen.filter(m => typeof m.id === "string").map(m => [m.id, m]));
      merged = lastSummary && Array.isArray(lastSummary.merged) ? lastSummary.merged.map(String) : [];
      today = F.today(); openedAt = Date.now(); pageNewer = false;
      adopt(copies());
      if (!partial) checkReceipts();
      for (const id of new Set(ratings.map(e => e.id))) rebuild(id);
    } finally { if (listing === mine) listing = 0; }
    const told = [], tell = (n, one, many) => { if (n) told.push(`${n} ${n === 1 ? one : many}`); };
    if (partial) {                                                 // what is worked out from a copy may be wrong: nothing is
      status("These are the cards this device had last. Ratings and new cards are saved once your cards can be reached.");
      clearTimeout(anew); anew = setTimeout(comeBack, 20000);
      F.downloads().then(d => { downloads = d; if (built) $("export-box").hidden = !d; });
      ready = true;
      return;
    }
    let answered = [];
    try { answered = await applyFile(files.replies, (d) => DeckCore.applyReplies(cards, d.replies)); } catch (e) { /* applied on the next visit */ }
    still();
    let short = false;
    listing = mine;                                                // no rating is saved between a card's reading and its writing here
    try { await turn; tell(await mergeRounds(files.index), "new card from your last round.", "new cards from your last rounds."); } catch (e) { short = true; } finally { if (listing === mine) listing = 0; }
    still();
    try {
      const changed = await applyFile(files.suspended, (d) => DeckCore.applySuspensions(cards, d.cards, d.rewritten)), of = (why) => changed.filter(c => c.suspended === why && !c.deleted).length;
      tell(of("claim_doubt"), "unsigned card is set aside: the dose or threshold it rests on is now in doubt. Do not rely on it; it comes back once it is settled.", "unsigned cards are set aside: the dose or threshold they rest on is now in doubt. Do not rely on them; they come back once it is settled.");
      tell(of("source_changed"), "card is set aside: the guideline it rests on has changed. It comes back rewritten after your next round.", "cards are set aside: the guideline they rest on has changed. They come back rewritten after your next round.");
    } catch (e) { /* applied on the next visit */ }
    still();
    try {
      // {id, session, signed: day}: the mark goes from a card that carried it, and any card of that round says so
      let had = 0;
      const changed = await applyFile(files.signed, (d) => {
        const off = DeckCore.applySigned(cards, d.cards), done = new Set(off.map(c => c.id));
        had = Math.max(had, off.length);
        return off.map(c => Object.assign({}, c, {signed: isDay(c.signed) ? {on: c.signed} : null})).concat(nowSigned(d.cards, done));
      });
      const n = Math.min(had, changed.length);
      tell(changed.length - n, "card now has a physician’s signature.", "cards now have a physician’s signature.");
      tell(n, "card is no longer marked unsigned: a physician has signed its dose or threshold.", "cards are no longer marked unsigned: a physician has signed their dose or threshold.");
    } catch (e) { /* applied on the next visit; the mark stays until then */ }
    still();
    if (answered.length) told.push(`The author answered ${answered.length} of your suggestions: you will see the answer on the card.`);
    if (short) told.push("Some new cards could not be added; they will be added on your next visit.");
    status(told.join(" "), short);
    F.downloads().then(d => { downloads = d; if (built) $("export-box").hidden = !d; });
    // #757: a card he has rejected is not shown first; a runtime that never says who looks is not waited for
    await Promise.race([findOwner(), F.wait(4000)]);
    still();
    ready = true;
    if (built) paintPace();
  }
  function paintPace(){ $("set-new").value = String(set.new_per_day); $("set-retention").value = String(Math.round(set.retention * 100)); }
  // The first opening, for whichever of the two views asks; `anew`: again from the start.
  function open(root){
    const o = {};
    return F.ui.load(root, Object.assign(o, {say: "Opening your cards", h: true, run: (anew) => {
      if (anew || !loading) { const p = loading = load(o).finally(() => { if (loading === p) loading = null; }); }
      return loading;
    }, draw: () => { build(); if (!drawn) { drawn = true; paintPace(); putBack() || showCard(); work(); keepDays(); writeSummary(); lookAgain(); learnNames(); } }}));
  }
  let drawn = false;
  // Back after a while: the cards are read again, since a review made meanwhile on another device would be
  // written over by one made here on the card as it was, and a new round's cards may be there. Not while
  // something is being written, typed, signed or practised, nor without a connection.
  const AWAY_MS = 5 * 60000;
  let anew = null;
  const inUse = () => busy || signOn || cramList || copyWait || !$("suggest-box").hidden || !$("figs").hidden;
  async function comeBack(){
    if (!ready || inUse()) return false;
    busy = true;                                            // no rating on a card about to be read again
    const was = cur, shown = cur && !$("back").hidden;
    try {
      await F.db.sure("deck/summary");
      offerUndo(null); offerSignUndo(null); offerRateUndo(null);
      await load();
    } catch (e) { if (partial) { clearTimeout(anew); anew = setTimeout(comeBack, 20000); } return false; } finally { busy = false; }
    const now = was && cards.find(c => c.id === was.id);
    // the card being looked at stays, answer and all, when nobody has touched it
    if (shown && now && same(now, was) && DeckCore.queue(cards, today, set, {tag: filterTag}).some(c => c.id === now.id)) refreshCards(now.id, true); else showCard();
    work(); keepDays();
    await writeSummary();
    return true;
  }

  // 8 ---- Deck options -------------------------------------------------------------------------------------------
  const act = (id, name, what) => `<button class="link" type="button" data-id="${esc(id)}"${what ? ` data-act="${what}"` : ""}>${name}</button>`;
  const item = (html, buttons) => `<li class="kept"><div>${html}</div>${buttons ? `<div class="actions small">${buttons}</div>` : ""}</li>`;
  const clozeText = (c) => `<p class="cloze small">${clozeHTML(c.cloze, true)}</p>`;
  const none = (say) => `<li><p class="small meta">${say}</p></li>`;
  // the topics (the chosen one kept while it has cards), the lists and their numbers
  function renderComforts(){
    const tags = DeckComforts.tagList(cards), chosen = String($("tag-filter").value || filterTag);
    if (filterTag && !tags.some(([t]) => t === filterTag)) { filterTag = ""; q = DeckCore.queue(cards, today, set); }
    const html = tags.map(([t, n]) => [label(t), t, n]).sort((a, b) => a[0].localeCompare(b[0])).map(([name, t, n]) => `<option value="${esc(t)}">${esc(name)} (${n})</option>`).join("");
    if ($("tag-filter")._html !== html) $("tag-filter").innerHTML = $("tag-filter")._html = html;
    if (tags.length) $("tag-filter").value = tags.some(([t]) => t === chosen) ? chosen : $("tag-filter").value;
    $("tools").hidden = !tags.length;
    $("export-box").hidden = !downloads;
    $("export-anki").hidden = !DeckComforts.ankiReady;
    renderFigures();
    renderRemoved();
    renderSigned();
  }
  // the retired cards; #758: the old cards still here, and the deleted ones, latest first
  function renderRemoved(){
    const retired = cards.filter(c => c.retired && !c.deleted).sort(DeckComforts.byRelease);
    $("n-retired").textContent = String(retired.length);
    $("retired-list").innerHTML = retired.map(c => item(clozeText(c), act(c.id, "Bring back"))).join("")
      || none("None. Retire is offered for a card you got right 4 times in a row, once its interval is 3 weeks or more.");
    const old = DeckCore.perCard(DeckCore.oldCards(cards)).length;
    $("old-box").hidden = !old;
    $("n-old").textContent = String(old);
    unarmOld();
    const deleted = DeckCore.perCard(cards.filter(c => c.deleted)).sort((a, b) =>
      String(b.deleted.on || "").localeCompare(String(a.deleted.on || "")) || DeckComforts.byRelease(a, b));
    $("deleted-box").hidden = !deleted.length;
    $("n-deleted").textContent = String(deleted.length);
    $("old-restore-row").hidden = !deleted.some(c => c.deleted.old);
    $("deleted-list").innerHTML = deleted.map(c => item(clozeText(c), act(c.id, "Bring back"))).join("");
  }
  function toggle(id){
    const open = $(id).hidden;
    $(id).hidden = !open;
    $(id + "-open").setAttribute("aria-expanded", String(open));
    if (id === "figs") { if (!open) figTarget = null; renderFigures(); }
  }
  // one topic's cards of today, on their schedule; "" all of them again
  function chooseTag(tag){
    if (cramList) return;
    filterTag = String(tag || "");
    showCard();
    F.router.go("#cards");
  }
  function startCram(){
    const tag = String($("tag-filter").value || ""), list = DeckComforts.cram(cards, tag);
    if (!list.length || busy) return;
    cramList = list; cramTag = tag;
    status("");
    showCard();
    F.router.go("#cards");
  }
  function stopCram(){
    cramList = null; cramTag = "";
    showCard();
    $($("bar-show").hidden ? "empty-h" : "show-answer").focus({preventScroll: true});
  }
  async function bringBack(id){
    const next = DeckComforts.bringBack(cards.find(c => c.id === id));
    if (!next || busy) return;
    busy = true;
    try {
      if (await putAll([next], {whole: true})) movedOn(); else status("Back in review, on its schedule.");
    } catch (err) { status("Could not bring this card back. Check the connection and try again.", true); }
    finally { busy = false; }
    if (!cramList) showCard(); else renderRemoved();
  }
  async function saveSettings(){
    const doc = DeckComforts.settingsDoc($("set-new").value, $("set-retention").value, F.today());
    if (!doc) return status("New cards a day: 0 to 200. Target recall: 70 to 99%.", true);
    try { await F.db.set("deck/settings", doc); }
    catch (e) { return status("Could not save the pace. Check the connection and try again.", true); }
    set = DeckCore.settings(doc);
    status("Pace saved.");
    if (!cramList) showCard();
    await writeSummary();
  }
  // The old cards with several blanks, all at once: asked twice, a copy saved first where this view can save
  // files. A copy that could not be saved stops it; tapping again goes on without. While the save waits for
  // the learner's answer (some views never give one) the deck stays in use, and a tap goes on without the
  // copy. What it says stands under its button, or under the card once Deck options is left.
  function sayOld(words, err){
    if (at() !== "deck" || $("old").hidden || $("old-box").hidden) return status(words, err);
    $("old-status").textContent = words; $("old-status").className = "status" + (err ? " err" : "");
    $("old-status").scrollIntoView({block: "nearest"});
  }
  function armOld(words){ oldArmed = true; $("old-delete").textContent = words; $("old-delete").className = "link armed"; }
  function unarmOld(){
    if (copyWait) return;                                   // still waiting for the copy
    oldArmed = false; copyFailed = false; $("old-delete").textContent = "Delete them all"; $("old-delete").className = "link";
    $("old-status").textContent = "";
  }
  function goOnWithout(why){
    copyWait = null; copyFailed = true;
    armOld("Delete without a copy? Tap again");
    sayOld(why + " so nothing was deleted. You can delete them without it: they stay under Deleted cards, with Bring back.", true);
  }
  async function deleteOld(){
    const n = DeckCore.perCard(DeckCore.oldCards(cards)).length;
    if (!n || busy || cramList) return;
    const writing = () => !$("suggest-box").hidden;
    const wait_ = () => sayOld("The old cards are deleted once you send the suggestion you are writing. Cancel leaves them here.");
    if (copyWait) return copyWait.ready ? wait_() : goOnWithout("No copy was saved,");
    if (!oldArmed) return armOld(`Delete ${n} card${n === 1 ? "" : "s"}? Tap again`);
    const wait = copyWait = {ready: false};
    if (downloads && !copyFailed) {
      const day = F.today();
      const copy = DeckComforts.csv(DeckCore.oldCards(cards).sort(DeckComforts.byRelease));
      armOld("Saving a copy… Tap to go on without it");
      sayOld("Waiting for the copy to be saved. The old cards are deleted once it is; you can go on reviewing.");
      let ok = true;
      try { await downloads.save({filename: `clinical-cme-old-cards-${day}.csv`, data: "\ufeff" + copy}); }
      catch (e) { ok = false; }
      if (copyWait !== wait) return;                        // the learner went on without it
      if (!ok) return goOnWithout("The copy could not be saved,");
    }
    wait.ready = true;                                      // nothing starts it over from here
    if (writing()) { armOld("Waiting for your suggestion"); wait_(); }
    // a review being saved, or a suggestion half typed on a card that may be one of these
    while (busy || writing()) await F.wait(100);
    if (copyWait !== wait) return;                          // Cancel (cancelSuggest)
    copyWait = null;
    busy = true;
    today = F.today();
    let done = 0, said, failed = false;
    try {
      const n = DeckCore.removeOld(cards, today).length;                                  // as they are now
      const m = DeckCore.perCard(await putFrom(() => DeckCore.removeOld(cards, today), () => { if (++done % 10 === 0) $("old-delete").textContent = `Deleting… ${done} of ${n}`; })).length;
      if (m) offerUndo(null);
      said = !m ? "No old cards were left to delete." : `Deleted ${m} old card${m === 1 ? "" : "s"}. Bring them back any time under Deleted cards.`;
    } catch (e) {
      failed = true;
      said = done ? "Stopped part-way: some of the old cards are still here. Check the connection and tap Delete them all again."
                  : "Could not delete the old cards. Check the connection and try again.";
    } finally { busy = false; }
    unarmOld();
    afterDelete();
    sayOld(said, failed);
  }
  async function restoreOld(){
    const all = DeckCore.restoreOld(cards);
    if (!all.length || busy || cramList) return;
    busy = true;
    try {
      await putFrom(() => DeckCore.restoreOld(cards), (k) => { if (k % 10 === 0) $("old-restore").textContent = `Bringing back… ${k} of ${all.length}`; });
      status("The old cards are back, as they were.");
    } catch (e) { status("Stopped part-way: some of the old cards are not back yet. Check the connection and try again.", true); }
    finally { busy = false; $("old-restore").textContent = "Bring back all the old cards"; }
    showCard();
  }
  async function exportFile(kind){
    if (!downloads || (kind === "anki" && !DeckComforts.ankiReady)) return;
    const all = cards.slice().sort(DeckComforts.byRelease);
    let file = kind === "csv"
      ? {filename: `clinical-cme-deck-${today}.csv`, data: "\ufeff" + DeckComforts.csv(all)}
      : {filename: `clinical-cme-deck-${today}-anki.txt`, data: DeckComforts.anki(all)};
    if (kind === "anki") {
      // #208: the learner's pictures go with it, as a ZIP, when any card in it has one
      const pictures = new Map();
      try {
        for (const key of new Set(all.filter(c => !c.gone).map(DeckFigures.keyOf))) {
          const m = marks.get(key);
          if (!m || m.image !== true) continue;
          const url = DeckFigures.imageOf((await F.db.peek("figures/" + key)).data, key);
          if (url) pictures.set(key, url);
        }
      } catch (e) { return status("Could not read your pictures for the export. Check the connection and try again.", true); }
      file = DeckFigures.ankiPackage(all, pictures, today) || file;
    }
    try { await downloads.save({filename: file.filename, data: file.data}); status(file.pictures ? "Unzip it and follow READ ME.txt: the pictures go into Anki's collection.media folder." : ""); }
    catch (e) {
      const code = e && e.code;
      if (code === "declined") return status("");
      if (file.pictures && (code === "rejected_extension" || code === "extension_not_enabled"))
        return status("This app cannot save a .zip, which the cards with your pictures need: open the deck in a browser on a computer to export them.", true);
      if (code === "rate_limited") return status("A save is already waiting for your answer; try again in a moment.", true);
      if (code === "host_unavailable") return status("This app cannot save files: open the deck in a browser or on a computer to export.", true);
      if (["unavailable", "not_granted", "capability_disabled", "capability_removed"].includes(code)) {
        downloads = null; $("export-box").hidden = true;
        return status("Export is not available here.", true);
      }
      status("The export was not saved.", true);
    }
  }
  // #207, Figures to add: the cards with a suggested figure and no picture yet. The learner opens the link, and
  // either adds a screenshot (pasted, or chosen with the file picker), shrunk here and kept in this page's
  // database only, or marks "does not fit" (reversible).
  // A card not yet reviewed shows its statement with the blank hidden, and its answer and figure (whose "look
  // at" line names the finding) only after Show answer: the list must not spoil a new card's first recall. A
  // reviewed card, or one the learner opened, shows both.
  function figItem(row, kind){
    const target = figTarget === row.id, shown = row.seen || target || figOpen.has(row.id), added = kind === "added";
    const btn = (what, name) => act(row.id, name, what);
    return item(`<p class="cloze small">${clozeHTML(row.cloze, shown)}</p>` + (shown && row.figure ? `<p class="figure">${DeckCore.figureHTML(row.figure)}</p>` : ""),
      (shown ? "" : btn("reveal", "Show answer")) + (kind === "skipped" ? btn("unskip", "Put back")
        : btn("choose", added ? "Replace: choose image" : "Choose image") + btn("paste", added ? "Replace: paste" : "Paste screenshot") + (added ? btn("remove", "Remove picture") : btn("skip", "Does not fit")))
      + (target ? `<span class="meta">Paste the screenshot now (Ctrl+V or Cmd+V), or choose the image.</span>` : ""));
  }
  function renderFigures(){
    const l = DeckFigures.lists(cards, marks);
    $("n-figs").textContent = String(l.todo.length);
    $("figs-row").hidden = !(l.todo.length || l.added.length || l.skipped.length);
    if ($("figs-row").hidden) $("figs").hidden = true;
    $("n-figs-added").textContent = String(l.added.length); $("figs-added-box").hidden = !l.added.length;
    $("n-figs-skipped").textContent = String(l.skipped.length); $("figs-skipped-box").hidden = !l.skipped.length;
    if ($("figs").hidden) return;
    $("figs-todo").innerHTML = l.todo.map(r => figItem(r, "todo")).join("") || none("None waiting. A card whose fact is seen comes here with its figure link.");
    $("figs-added").innerHTML = l.added.map(r => figItem(r, "added")).join("");
    $("figs-skipped").innerHTML = l.skipped.map(r => figItem(r, "skipped")).join("");
  }
  const figError = (e) => {
    const why = e && (e.why || e.code);
    if (why === "too_large") return "This picture is still too large after shrinking: crop the screenshot to the figure and try again.";
    if (why === "file_too_large") return "That file is too large to read (over 25 MB): take a screenshot of the figure instead.";
    if (why === "no_canvas") return "This browser could not shrink the picture: try again on another device or browser.";
    if (why === "not_image" || why === "not_jpeg") return "That is not a picture this deck can keep: paste or choose a screenshot (PNG or JPEG).";
    if (why === "quota_exceeded") return "Your deck's storage is full: remove some pictures, then try again.";
    return "Could not keep the picture. Check the connection and try again.";
  };
  // a picture as the deck keeps it: drawn at most 1000 px on its longer side, on white (a
  // transparent screenshot), as a JPEG at the first quality that fits under the cap
  async function decode(blob){
    if (typeof createImageBitmap === "function") { try { return await createImageBitmap(blob); } catch (e) { /* below */ } }
    if (typeof Image !== "function" || typeof URL === "undefined" || !URL.createObjectURL) throw {why: "not_image"};
    const src = URL.createObjectURL(blob);
    try {
      return await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => rej({why: "not_image"}); im.src = src; });
    } finally { URL.revokeObjectURL(src); }
  }
  async function shrink(blob){
    if (!blob || !/^image\//.test(String(blob.type || ""))) throw {why: "not_image"};
    if (blob.size > DeckFigures.MAX_INPUT) throw {why: "file_too_large"};
    const pic = await decode(blob);
    const size = DeckFigures.fit(pic.naturalWidth || pic.width, pic.naturalHeight || pic.height);
    let cv;
    try {                                            // a canvas refused (memory, a locked-down browser)
      cv = document.createElement("canvas");
      cv.width = size.w; cv.height = size.h;
      const g = cv.getContext("2d");
      g.fillStyle = "#ffffff"; g.fillRect(0, 0, size.w, size.h);
      g.drawImage(pic, 0, 0, size.w, size.h);
    } catch (e) { throw {why: "no_canvas"}; }
    finally { if (pic.close) pic.close(); }
    let last = {why: "not_jpeg"};
    for (const q of DeckFigures.QUALITIES) {
      let url;
      try { url = cv.toDataURL("image/jpeg", q); } catch (e) { throw {why: "no_canvas"}; }
      const c = DeckFigures.check(url);
      if (c.ok) return {url, w: size.w, h: size.h};
      last = c;
      if (c.why !== "too_large") throw {why: "no_canvas"};   // this browser makes no JPEG
    }
    throw last;
  }
  async function addPicture(blob){
    const key = figTarget;
    if (!key || figBusy) return;
    figBusy = true;
    status("Shrinking the picture…");
    try {
      const pic = await shrink(blob);
      today = F.today();
      const doc = DeckFigures.imageDoc(key, pic.url, pic.w, pic.h, today);
      if (!doc) throw {why: "not_jpeg"};
      await F.db.set("figures/" + key, doc);
      const m = DeckFigures.mark(key, "image", today);
      await F.db.set("figure-marks/" + key, m);
      marks.set(key, m); shots.set(key, pic.url);
      figTarget = null;
      status(`Added (${Math.round(doc.bytes / 1024)} KB): it shows on the card's answer side.`);
    } catch (e) {
      status(figError(e), true);
    } finally { figBusy = false; }
    renderFigures();
  }
  async function setMark(key, state, okText){
    if (figBusy) return;
    figBusy = true;
    try {
      const m = DeckFigures.mark(key, state, F.today());
      await F.db.set("figure-marks/" + key, m);
      marks.set(key, m);
      if (state !== "image" && shots.has(key)) shots.delete(key);
      status(okText);
    } catch (e) { status(figError(e), true); }
    finally { figBusy = false; }
  }
  async function figAction(e){
    const b = e && e.target && e.target.closest ? e.target.closest("[data-id]") : null;
    const key = b ? b.getAttribute("data-id") : null, act = b ? b.getAttribute("data-act") : null;
    if (!key || !act) return;
    if (act === "reveal") { figOpen.add(key); return renderFigures(); }
    if (act === "paste" || act === "choose") {
      figTarget = key;
      renderFigures();
      if (act === "choose") { $("fig-file").value = ""; $("fig-file").click(); return; }
      // where the browser lets the page read the clipboard on a tap (some phones), take it at once
      try {
        if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.read) {
          for (const item of await navigator.clipboard.read()) {
            const type = (item.types || []).find(t => /^image\//.test(t));
            if (type) return addPicture(await item.getType(type));
          }
        }
      } catch (err) { /* the paste event below, or the file picker */ }
      return status("Now paste the screenshot (Ctrl+V or Cmd+V). On a phone, use Choose image.");
    }
    if (act === "skip") await setMark(key, "skip", "Marked as not fitting this card. Put it back any time below.");
    else if (act === "unskip") await setMark(key, "none", "Back in Figures to add.");
    else if (act === "remove") {
      await setMark(key, "none", "Picture removed.");
      if (!failed) { try { await F.db.del("figures/" + key); } catch (err) { /* the mark says none */ } }
    }
    renderFigures();
  }
  function pasted(e){
    if ($("figs").hidden || !figTarget) return;
    const items = (e && e.clipboardData && e.clipboardData.items) ? [...e.clipboardData.items] : [];
    const item = items.find(i => i.kind === "file" && /^image\//.test(String(i.type || "")));
    const files = (e && e.clipboardData && e.clipboardData.files) ? [...e.clipboardData.files] : [];
    const blob = item ? item.getAsFile() : files.find(f => /^image\//.test(String(f.type || "")));
    if (e && e.preventDefault) e.preventDefault();
    if (!blob) return status("No picture on the clipboard: take or copy the screenshot first.", true);
    addPicture(blob);
  }
  function chosen(){
    const f = $("fig-file").files && $("fig-file").files[0];
    if (f) addPicture(f);
  }

  // 9 ---- The views and what the page tells them --------------------------------------------------------------------
  function build(){
    if (built) return;
    built = true;
    F.$("cards-root").innerHTML = CARDS; F.$("deck-root").innerHTML = DECK;
    status(said, failed);
    const on = (id, fn, what) => $(id).addEventListener(what || "click", fn);
    on("show-answer", (e) => { if (!tooSoon(e)) reveal(); });
    for (const g of [1, 2, 3, 4]) on("rate-" + g, (e) => { if (!tooSoon(e)) rate(g); });
    // a key held down presses once: neither the next answer nor another rating
    on("foot", (e) => { if (e.repeat && (e.key === "Enter" || e.key === " ")) e.preventDefault(); }, "keydown");
    on("rate-undo", undoRate); on("unsaved-try", tryNow);
    on("flag", flagCard); on("retire", retireCurrent);
    on("delete", deleteCard); on("undo-delete", () => restoreCard(undoCard && undoCard.id));      // #758
    on("suggest", openSuggest); on("suggest-cancel", cancelSuggest);
    on("suggest-save", () => saveSuggestion($("suggest-text").value)); on("suggest-clear", () => saveSuggestion(""));
    on("only-all", () => chooseTag("")); on("cram-stop", stopCram);
    on("empty-go", (e) => { if (e.target.closest("[data-stop]")) stopCram(); });
    // #757
    on("claims-list", claimAction); on("sign-go", goSign); on("sign-cancel", cancelSign);
    on("sg-statement", carryOver, "input");
    on("sg-card", () => { if (signOn) signOn.typed = true; $("sg-carried").textContent = ""; }, "input");
    on("sign-undo", () => undoSign(undoSig));
    // Deck options
    for (const id of ["figs", "signed", "aside", "retired", "old", "deleted"]) on(id + "-open", () => toggle(id));
    on("cram", startCram); on("filter", () => chooseTag($("tag-filter").value));
    on("figs", figAction); on("fig-file", chosen, "change");
    on("signed-list", (e) => undoSign(dataId(e))); on("aside-list", (e) => returnCard(dataId(e)));
    on("retired-list", (e) => bringBack(dataId(e))); on("deleted-list", (e) => restoreCard(dataId(e)));
    on("old-delete", deleteOld); on("old-restore", restoreOld);
    on("settings-save", saveSettings); on("export-csv", () => exportFile("csv")); on("export-anki", () => exportFile("anki"));
  }
  document.addEventListener("paste", (e) => { if (built && at() === "deck") pasted(e); });
  document.addEventListener("keydown", (e) => {
    if (!ready || at() !== "cards" || e.ctrlKey || e.metaKey || e.altKey || F.$("v-cards").hidden || F.$("dialog").open) return;     // with a modifier the key is the browser's or the app's
    const t = e.target && e.target.closest ? e.target : document.body, enter = e.key === " " || e.key === "Enter";
    if (t.closest("input,textarea,select") || enter && t.closest("button,a,summary")) return;       // on a focused button the key is that button's own
    if (!e.repeat) tapped = null;
    if (enter) { if (e.repeat) e.preventDefault(); else if (cur && $("back").hidden) { e.preventDefault(); reveal(); } }
    else if (["1", "2", "3", "4"].includes(e.key) && !e.repeat) rate(+e.key);
  });

  const home = () => (S.page && S.page.deck) ? S.page.deck.home === "page" ? "page" : "own" : null;
  function show(arg, root){
    if (home() === null) {
      const x = ((S.page || {}).settings || {}).extras;
      root.innerHTML = x && x.flashcards === false ? `<div class="top"><h1 class="h1">Flashcards are off.</h1><p class="lead">Turn them on in Settings, and the facts worth knowing by heart arrive here after each round.</p><a class="link" href="#preferences">Settings</a></div>` : INTRO;
      return;
    }
    if (home() === "own") {
      const url = F.httpsLink(S.page.deck.url);
      root.innerHTML = `<div class="top"><h1 class="h1">Your cards are on your older deck page.</h1><p class="lead">They stay there, with every review, until they are moved here. Review them there in the meantime.</p>${url ? `<div class="actions"><a class="go" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open the deck</a></div>` : ""}</div>`;
      return;
    }
    if (!ready || !built || !drawn) return open(root);
    if (at() === "cards" && today !== F.today()) newDay();
    paintUnsaved();
    if (pageNewer || Date.now() - openedAt > AWAY_MS && Date.now() - usedAt > AWAY_MS) return comeBack();
  }
  let usedAt = 0;
  const hide = () => { usedAt = Date.now(); if (built) { offerRateUndo(null); if (!copyWait) status(""); } if (summaryTimer) writeSummary(); };
  const refresh = (arg, root) => { if (home() === "page" && drawn) comeBack(); else show(arg, root); };
  F.view("cards", {title: "Cards", show, hide, refresh});
  F.view("deck", {title: "Deck options", show, hide, refresh});

  F.on("signed", () => { if (ready && signing) findOwner(); });      // js/signing.js: the cards on that claim
  F.on("route", paintUnsaved);
  F.on("online", () => { if (ratings.length) work(); if (partial) comeBack(); });
  let hiddenAt = 0;
  F.on("hidden", () => { hiddenAt = Date.now(); if (summaryTimer) writeSummary(); });
  F.on("visible", async () => {
    const away = hiddenAt ? Date.now() - hiddenAt : 0;
    hiddenAt = 0;
    if (ratings.length) work();
    if ((partial || away >= AWAY_MS) && await comeBack()) return;
    if (ready && F.today() !== today) newDay();
  });
  // Another day (it begins at 04:00): what is due changes. A card whose answer is open, or on which something
  // is typed, stays until it is rated.
  function newDay(){
    today = F.today();
    if (!built || !ready) return;
    if (!cur || $("back").hidden && !cramList) showCard();
    scheduleSummary(); keepDays();
  }
  F.on("day", newDay);
  // Ratings left by an earlier visit are saved also when the cards are not opened; no list is read for that.
  F.on("page", () => {
    if (home() !== "page") return;
    pageNewer = true;
    sweep();
    if (!drawn) { adopt(copies()); if (ratings.length) work(); }
  });
  // What waits, and the card on the screen, go over to a new version of the page.
  let carried = null;
  function putBack(){
    const c = carried;
    carried = null;
    if (!c) return false;
    if (typeof c.tag === "string") filterTag = c.tag;
    if (c.cram && Array.isArray(c.cram.ids)) { cramTag = String(c.cram.tag); cramList = c.cram.ids.map(id => cards.find(x => x.id === id)).filter(DeckCore.active); }
    const card = cards.find(x => x.id === c.id && DeckCore.active(x));
    if (!card || !same(card, c.card)) return false;
    showCard(card);
    if (c.open) reveal();
    if (c.open && typeof c.words === "string") { openSuggest(); $("suggest-text").value = c.words; }
    return true;
  }
  F.hot.keep("cards", () => ready || ratings.length ? {ratings: ratings.filter(e => e.k).map(plain), back: [...takenBack.values()].map(plain), tag: filterTag, cram: cramList ? {tag: cramTag, ids: cramList.map(c => c.id)} : null,
    id: cur ? cur.id : null, card: cur, open: built && !$("back").hidden, words: built && !$("suggest-box").hidden ? $("suggest-text").value : null} : undefined,
  (c) => {
    if (!c || typeof c !== "object") return;
    carried = c;
    if (Array.isArray(c.back)) for (const u of c.back) if (sound(u) && ours(u)) takenBack.set(u.of, u);
    if (Array.isArray(c.ratings)) adopt(c.ratings);
    if (drawn) { for (const id of new Set(ratings.map(e => e.id))) rebuild(id); putBack() || showCard(); }
    if (ratings.length && F.pageRead && home() === "page") work();
  });
})();
