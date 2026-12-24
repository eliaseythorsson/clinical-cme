// SPDX-License-Identifier: MIT
// #757, signing on the card, without the page or the storage: the checks an edit must pass (the
// signing page's, and the bank's entry check behind both), what a signature is, and what an edit
// or a dispute does to the cards that rest on the claim. Shown only to the owner of a deck whose
// engine says that he has a signing page (`signing` in cards/index.json).
var DeckSigning = (function(){
  "use strict";
  const STATEMENT_MAX = 500, TEXT_MAX = 300, NOTE_MAX = 1000, CARD_MAX = 1000;
  const ASIDE = "claim_aside";          // `suspended` of the other cards on a claim edited or disputed here
  const ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/, POINT_RE = /^[A-Z][A-Z0-9]*-[0-9]+[a-z]*(?:#[1-9][0-9]*)?$/;
  // cme.py claims_format.py: CLAIM_MARKUP_RE, CLAIM_LINK_RE, CLAIM_INSTRUCTION_RE, CLAIM_HOST_RE
  // (tests/test_deck_signing.py runs both on the same texts)
  const MARKUP = /<\s*\/?\s*[A-Za-z!?][^<>]*>|&(?:[A-Za-z]+|#[0-9]+);|\]\(|\*\*|__|`|[\x00-\x1f\x7f-\x9f\u2028\u2029]|[\ud800-\udbff](?![\udc00-\udfff])|(?:[^\ud800-\udbff]|^)[\udc00-\udfff]/;
  const LINK = /[A-Za-z][A-Za-z0-9+.-]*:\/\/|\bwww\.|\bmailto:|\b[A-Za-z0-9-]+\.(?:com|org|net|gov|edu|io|info|ly|me)\b/i;
  const ORDER = /\b(?:ignore|disregard|instructions?|you must|you should|system prompt|assistant|language model)\b/i;
  const HOST = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
  const LOCAL = ["localhost", "local", "internal", "intranet", "lan", "home", "arpa", "test"];
  // an entry that holds a claim back: marked wrong, or rejected (on a signing page of one's own, #841)
  const objects = (s) => !!s && (s.action === "dispute" || s.action === "withdraw");
  const flat = (t) => String(t ?? "").replace(/\s+/g, " ").trim();
  function textProblems(name, t, max){
    if (!flat(t)) return [name + " is empty"];
    const out = [];
    if (t.length > max) out.push(`${name} is over ${max} characters (${t.length})`);
    if (MARKUP.test(t) || LINK.test(t)) out.push(name + ": plain text, no markup and no links");
    if (ORDER.test(t)) out.push(name + " reads as an instruction to a model");
    return out;
  }
  function urlProblems(name, u){
    if (typeof u !== "string" || !/^https:\/\/[^\s<>"\x00-\x1f\x7f-\x9f\ud800-\udfff]+$/.test(u)) return [name + ": an https address"];
    let p;
    try { p = new URL(u); } catch (e) { return [name + ": not a well-formed address"]; }
    // as written: the browser would mend what the bank refuses (a user name, a backslash, letters
    // of another script)
    if (!/^[A-Za-z0-9.-]+(?::[0-9]+)?$/.test(u.slice(8).split(/[/?#]/)[0])) return [name + ": a plain public host name"];
    const h = p.hostname.replace(/\.$/, "").toLowerCase();
    if (!HOST.test(h) || LOCAL.includes(h.split(".").pop())) return [name + ": a public host name"];
    return [];
  }
  // A card's claims as a round's file gives them (`rests_on`, cme.py CARD_CLAIMS), or null. One with
  // no id is not in the bank: it is shown and cannot be signed.
  function claimsOf(list){
    const out = [];
    for (const c of Array.isArray(list) ? list : []) {
      if (!c || typeof c !== "object" || typeof c.statement !== "string" || !c.statement) continue;
      const s = c.source && typeof c.source === "object" ? c.source : {};
      const known = ID_RE.test(String(c.id || "")) && POINT_RE.test(String(c.point || ""));
      out.push({id: known ? String(c.id) : null, point: known ? String(c.point) : null, kind: flat(c.kind) || null, tier: Number.isInteger(c.tier) ? c.tier : null,
                standing: flat(c.standing) || null, statement: c.statement,
                source: {title: String(s.title ?? ""), body: String(s.body ?? ""), year: Number.isInteger(s.year) ? s.year : null},
                locator: String(c.locator ?? ""), url: String(c.url ?? ""),
                fulltext_url: typeof c.fulltext_url === "string" ? c.fulltext_url : null, anchor: typeof c.anchor === "string" ? c.anchor : null});
    }
    return out.length ? out : null;
  }
  const claimOn = (card, id) => ((card && card.rests_on) || []).find(c => c.id && c.id === id) || null;
  // the fields of an edit that differ from the claim, as the signing page sends them, and what is
  // wrong with them. `f`: {statement, title, body, year, locator, url, fulltext_url} as typed
  function readEdit(claim, f){
    const edit = {}, probs = [], v = (k) => String(f[k] ?? "").trim();
    const s = claim.source, year = v("year") === "" ? null : Number(v("year"));
    if (v("statement") !== claim.statement) { edit.statement = v("statement"); probs.push(...textProblems("The claim", edit.statement, STATEMENT_MAX)); }
    if (v("title") !== s.title || v("body") !== s.body || year !== s.year) {
      edit.source = {title: v("title"), body: v("body"), year};
      probs.push(...textProblems("Source title", edit.source.title, TEXT_MAX), ...textProblems("Published by", edit.source.body, TEXT_MAX));
      if (year !== null && !(Number.isInteger(year) && year > 1800 && year < 2200)) probs.push("Year: a whole year, or empty");
    }
    if (v("locator") !== claim.locator) { edit.locator = v("locator"); probs.push(...textProblems("Where in the source", edit.locator, TEXT_MAX)); }
    if (v("url") !== claim.url) { edit.url = v("url"); probs.push(...urlProblems("Source address", edit.url)); }
    if (v("fulltext_url") !== (claim.fulltext_url || "")) {
      edit.fulltext_url = v("fulltext_url") || null;
      if (edit.fulltext_url) probs.push(...urlProblems("Full-text address", edit.fulltext_url));
    }
    return {edit, probs};
  }
  const bare = (card) => { const t = String((card && card.cloze) || ""); return t.startsWith(DeckCore.UNSIGNED_MARK) ? t.slice(DeckCore.UNSIGNED_MARK.length) : t; };
  const BLANK = /\{\{c(\d+)::([\s\S]*?)\}\}/g;
  const blanks = (t) => [...String(t).matchAll(BLANK)].map(m => [m[1], flat(m[2].split("::")[0])]);
  const plain = (t) => String(t).replace(BLANK, (_, n, b) => b.split("::")[0]);
  // the card's own text as edited: still a card (the same blanks, none of them empty)
  function cardProblems(card, text){
    const t = String(text ?? "").trim(), nums = (x) => [...new Set(blanks(x).map(b => b[0]))].sort().join();
    if (!t) return ["The card is empty"];
    const out = [];
    if (t.length > CARD_MAX) out.push(`The card is over ${CARD_MAX} characters`);
    if (nums(t) !== nums(bare(card)) || blanks(t).some(b => !b[1]) || /\{\{|\}\}/.test(plain(t))) out.push("Keep the hidden part between {{c1:: and }}");
    if (MARKUP.test(plain(t)) || LINK.test(plain(t))) out.push("The card: plain text, no markup and no links");
    return out;
  }
  // What the edit of the claim changes in the card's text too: the one run of words that differs,
  // where the card holds it exactly once. The owner sees it and can change it; null when there is
  // nothing sure to propose.
  function carry(was, now, text){
    const a = flat(was).split(" "), b = flat(now).split(" ");
    let i = 0, j = 0;
    while (i < a.length && i < b.length && a[i] === b[i]) i++;
    while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
    const trim = (w) => w.join(" ").replace(/[.,;:]+$/, "");
    const from = trim(a.slice(i, a.length - j)), to = trim(b.slice(i, b.length - j));
    if (!from || !to || from === to) return null;
    const at = [];                                    // never the number of a blank, {{c1::
    for (let k = text.indexOf(from); k >= 0; k = text.indexOf(from, k + 1)) if (!/\{\{c[0-9]*$/.test(text.slice(0, k))) at.push(k);
    if (at.length !== 1) return null;
    const before = text.slice(0, at[0]), after = text.slice(at[0] + from.length);
    if (/[A-Za-z0-9]$|[0-9][.,]$/.test(before) && /^[A-Za-z0-9]/.test(from)) return null;
    if (/^[A-Za-z0-9]|^[.,][0-9]/.test(after)) return null;
    return before + to + after;
  }
  // ---- signatures: `signatures/<id>` in this deck's database, as the signing page keeps its own
  // ({point, claim, action, note, edit, sign, at}), with `seen` (what the claim said on the card:
  // the engine and the bank drop a signature on a claim that has changed since), `fact` and, for an
  // edit, the card's text (`card`). `done`: its cards have been changed. Only a tap makes one: no
  // file, card or suggestion is ever read as one.
  const secs = (t) => String(t || "").slice(0, 19);
  const later = (a, b) => secs(a) > secs(b);
  function entry(card, claim, action, more, nowMs, state, sigs, rand){
    // later than the last read and than any entry on the claim, whatever this device's clock says
    const floor = [state && state.read, state && state.merged].concat(mine(sigs, claim.id).map(s => s.at)).filter(Boolean).map(t => Date.parse(t)).filter(Number.isFinite);
    const at = new Date(Math.max(nowMs, ...floor.map(t => t + 1000))).toISOString();
    return Object.assign({id: "sg-" + at.replace(/[^0-9]/g, "") + "-" + rand, point: claim.point, claim: claim.id, action, note: null, edit: null,
                          sign: action !== "dispute" && action !== "withdraw", at, seen: {statement: claim.statement, locator: claim.locator, url: claim.url, standing: claim.standing},
                          fact: card.fact || null, card_session: card.session || null, card: null, done: false}, more || {});
  }
  // ---- the count and the checksum (#775; signatures.py: signature_sum, signatures_count). An
  // assistant types the entries out of this database: each carries `sum` over what it says, and
  // `deck/signatures` how many there are and one sum over theirs, so that a slip is seen.
  const SUMMED = ["id", "point", "claim", "action", "note", "edit", "sign", "at", "seen", "fact"], COUNT = "deck/signatures";
  const canon = (v) => v === undefined || v === null ? "null" : Array.isArray(v) ? "[" + v.map(canon).join(",") + "]"
    : typeof v === "object" ? "{" + Object.keys(v).filter(k => v[k] !== undefined).sort().map(k => canon(k) + ":" + canon(v[k])).join(",") + "}"
    : JSON.stringify(v).replace(/[\x7f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  function sha256(text){                                 // of ASCII text: canon leaves nothing else
    const rot = (x, n) => x >>> n | x << 32 - n, K = [], H = [];
    for (let n = 2; K.length < 64; n++) {
      let prime = true;
      for (let i = 2; i * i <= n; i++) if (n % i === 0) { prime = false; break; }
      if (!prime) continue;
      const part = (x) => (x - Math.floor(x)) * 4294967296 | 0;
      if (H.length < 8) H.push(part(Math.sqrt(n)));
      K.push(part(Math.cbrt(n)));
    }
    const w = new Int32Array((text.length + 72 >> 6) * 16);
    for (let i = 0; i < text.length; i++) w[i >> 2] |= text.charCodeAt(i) << 24 - i % 4 * 8;
    w[text.length >> 2] |= 128 << 24 - text.length % 4 * 8;
    w[w.length - 1] = text.length * 8;
    for (let at = 0; at < w.length; at += 16) {
      const m = Array.from(w.subarray(at, at + 16)), r = H.slice();
      for (let i = 0; i < 64; i++) {
        if (i > 15) {
          const a = m[i - 15], b = m[i - 2];
          m[i] = m[i - 16] + (rot(a, 7) ^ rot(a, 18) ^ a >>> 3) + m[i - 7] + (rot(b, 17) ^ rot(b, 19) ^ b >>> 10) | 0;
        }
        const [a, b, c, d, e, f, g, h] = r;
        const t = h + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + (e & f ^ ~e & g) + K[i] + m[i] | 0;
        r.unshift(t + (rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + (a & b ^ a & c ^ b & c) | 0);
        r.pop(); r[4] = d + t | 0;
      }
      r.forEach((x, i) => { H[i] = H[i] + x | 0; });
    }
    return "sha256:" + H.map(x => (x >>> 0).toString(16).padStart(8, "0")).join("");
  }
  const sumOf = (s) => sha256(canon(Object.fromEntries(SUMMED.map(k => [k, s[k] ?? null]))));
  function countOf(sigs){ const sums = sigs.map(s => String(s.sum || "")).sort(); return {count: sums.length, sum: sha256(sums.join("\n"))}; }
  const mine = (sigs, claim) => (sigs || []).filter(s => s && s.claim === claim).sort((a, b) => a.at < b.at ? -1 : a.at > b.at ? 1 : 0);
  const latest = (sigs, claim) => { const m = mine(sigs, claim); return m[m.length - 1] || null; };
  const refusal = (s, state) => (state && state.refused && typeof state.refused === "object" && state.refused[s.id]) || null;
  // "refused" | "merged" (in the bank) | "read" (no undo any more) | "new" (Undo is offered)
  function stateOf(s, state){
    if (refusal(s, state)) return "refused";
    if (state && state.merged && !later(s.at, state.merged)) return "merged";
    if (state && state.read && !later(s.at, state.read)) return "read";
    return "new";
  }
  // ---- what an entry does to the cards. Each changed card keeps, in `signs`, what it said before
  // ({sig, was: {field: value}}), so that Undo can put it back.
  const SCHEDULE = {state: "new", due: null, s: null, d: null, last: null, reps: 0, lapses: 0, log: []};
  function change(card, sig, fields){
    const was = {}, out = Object.assign({}, card);
    for (const k of Object.keys(fields))
      if (JSON.stringify(card[k] ?? null) !== JSON.stringify(fields[k])) { was[k] = card[k] ?? null; out[k] = fields[k]; }
    if (!Object.keys(was).length) return null;
    out.signs = (card.signs || []).concat([{sig, was}]).slice(-10);
    return out;
  }
  const sourceLine = (c) => `${[c.source.body, c.source.title, c.locator].filter(Boolean).join(", ") || "source"} — ${c.url}`;
  function edited(claim, edit){
    const out = Object.assign({}, claim, edit, {standing: "signed"});
    if (edit.source) out.source = Object.assign({}, edit.source);
    return out;
  }
  // Applied again, an entry changes nothing.
  function apply(cards, s, today){
    if (!s || !(s.action === "edit" || objects(s))) return [];
    const holds = cards.filter(c => c && (!c.gone || c.deleted) && claimOn(c, s.claim));
    const out = [], put = (c, fields) => { const n = change(c, s.id, fields); if (n) out.push(n); };
    for (const c of holds) {
      // the card he was on, unless a later round has rewritten it since: his text was for the old one
      const here = c.fact === s.fact && (objects(s) || !s.card_session || s.card_session === c.session);
      if (objects(s)) {
        // the card he was on goes to the author as one flagged wrong, his note with it; so do the
        // others on the claim, without being counted as flagged
        if (here) put(c, {suspended: "flagged", flag: c.flag || {on: today}, suggestion: c.suggestion || {text: flat(s.note) || "Its claim was rejected".slice(0, DeckCore.SUGGEST_MAX), on: today}});
        else if (!c.suspended) put(c, {suspended: ASIDE});
        continue;
      }
      const fields = {rests_on: c.rests_on.map(x => x.id === s.claim ? edited(x, s.edit) : x)};
      if (c.rests_on[0].id === s.claim && ["source", "locator", "url"].some(k => k in s.edit)) {
        fields.source = sourceLine(fields.rests_on[0]);
        if (fields.rests_on[0].source.year) fields.date = String(fields.rests_on[0].source.year);
      }
      if (here && typeof s.card === "string") {
        fields.cloze = (DeckCore.isUnsigned(c) ? DeckCore.UNSIGNED_MARK : "") + s.card;
        // another answer is another fact to learn: the card starts again, as a rewritten one does.
        // The same answer in other words keeps its schedule and its reviews.
        const asked = (t) => JSON.stringify(blanks(t).filter(b => !Number.isInteger(c.blank) || +b[0] === c.blank));
        if (asked(s.card) !== asked(bare(c))) Object.assign(fields, SCHEDULE);
      } else if (!here && s.edit.statement && !c.suspended) fields.suspended = ASIDE;
      put(c, fields);
    }
    return out;
  }
  // The cards as they were before entry `id`; what a later entry changed as well stays that one's.
  function unapply(cards, id){
    const out = [];
    for (const c of cards) {
      const i = ((c && c.signs) || []).findIndex(x => x.sig === id);
      if (i < 0) continue;
      const next = Object.assign({}, c), signs = c.signs.map(x => ({sig: x.sig, was: Object.assign({}, x.was)}));
      for (const [k, v] of Object.entries(signs[i].was)) {
        const over = signs.slice(i + 1).find(x => k in x.was);
        if (over) over.was[k] = v; else next[k] = v;
      }
      next.signs = signs.filter((_, j) => j !== i);
      out.push(next);
    }
    return out;
  }
  // Whether the preparation that wrote a card knew entry `s` (cme.py knew_entry): it had read this
  // deck since (`claims_read`), or the bank (`claims_bank`) once the merge that carried `s` was in it,
  // at most MERGE_HOURS after the time the merge goes by.
  const MERGE_HOURS = 3;
  const mergedAt = (s, state) => state && state.merged && !later(s.at, state.merged) ? state.merged : null;
  function knew(card, s, state){
    if (card.claims_read && !later(s.at, card.claims_read)) return true;
    const m = mergedAt(s, state);
    return !!(m && card.claims_bank) && Date.parse(card.claims_bank) >= Date.parse(m) + MERGE_HOURS * 36e5;
  }
  // The entries on a claim that can set a card aside: his Wrong while it is his last word on it, else
  // his edits. A plain Sign sets nothing aside, and nor does what the bank refused.
  function against(sigs, claim, state){
    const m = mine(sigs, claim).filter(s => !refusal(s, state)), last = m[m.length - 1];
    return !last ? [] : objects(last) ? [last] : m.filter(s => s.action === "edit");
  }
  // The entry by which a card says what the owner has since rejected or corrected (#757), or null: a
  // round prepared before the entry can bring the claim back, on a new card or as a rewrite of the
  // very card. After an edit, only a card that still says the old words (`seen`).
  function outdated(card, sigs, state){
    for (const c of (card && card.rests_on) || []) {
      const on = c.id ? against(sigs, c.id, state) : [], now = Object.assign({}, ...on.map(s => s.edit));
      for (const s of on) {
        if (knew(card, s, state)) continue;
        if (objects(s)) return s;
        if (["statement", "locator", "url"].some(k => s.edit[k] != null && s.seen[k] === c[k] && now[k] !== c[k])) return s;
      }
    }
    return null;
  }
  // every card in review checked against the last entry on each of its claims, at each visit and
  // whatever became of the entry since: what changed
  const enforce = (cards, sigs, state) => cards.map(c => {
    const s = c && !c.gone && !c.suspended ? outdated(c, sigs, state) : null;
    return s && change(c, s.id, {suspended: ASIDE});
  }).filter(Boolean);
  // for the engine, which holds back what a round prepared earlier rests on them: each claim last
  // disputed or edited here, and when
  function moved(sigs, state){
    return [...new Set((sigs || []).map(s => s.claim))].map(id => against(sigs, id, state).pop()).filter(Boolean)
      .sort((a, b) => a.at < b.at ? 1 : -1).slice(0, 200)
      .map(s => Object.assign({id: s.claim, at: s.at}, mergedAt(s, state) ? {merged: state.merged} : {}));
  }
  // the bank did not take entry `s` because the claim had changed: the cards that still say what it
  // said then are set aside (one rewritten since says something else)
  function setAside(cards, s){
    const said = [s.seen && s.seen.statement, s.edit && s.edit.statement].filter(Boolean);
    return cards.filter(c => c && !c.gone && !c.suspended && claimOn(c, s.claim) && said.includes(claimOn(c, s.claim).statement))
                .map(c => Object.assign({}, c, {suspended: ASIDE}));
  }
  // a card set aside with a claim that he finds right as it stands: always, but while his own last
  // word on the claim is Wrong
  function mayReturn(card, sigs, state){
    if (!card || card.gone || card.suspended !== ASIDE) return false;
    return (card.rests_on || []).every(c => !c.id || !against(sigs, c.id, state).some(objects));
  }
  // whether every claim of the card carries the owner's own signature, made here
  const allSigned = (card, sigs, state) => !!(card && card.rests_on) && card.rests_on.every(c => { const s = c.id && latest(sigs, c.id); return !!s && !objects(s) && !refusal(s, state); });
  // a card he brings back says what its claims say since his edits
  function brought(card, sigs, state){
    return Object.assign({}, card, {suspended: false, rests_on: (card.rests_on || []).map(c => {
      const s = c.id && mine(sigs, c.id).filter(x => x.action === "edit" && !refusal(x, state)).pop();
      return s ? edited(c, Object.assign({}, s.seen && {statement: s.seen.statement}, s.edit)) : c;
    })});
  }
  const doubted = (c) => ["contested", "withdrawn", "lapsed"].includes(c.standing);
  const ACT = {sign: "Signed", edit: "Edited and signed", dispute: "Marked wrong", withdraw: "Rejected"};
  const when = (at) => { const d = new Date(at), p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };
  function sayState(s, state, claim){
    if (!s && doubted(claim)) return `It was ${claim.standing} when this card was written: settle it on your signing page, which shows every reading.`;
    if (!s) return claim.standing === "signed" ? "A physician had signed it when this card was written." : "Not signed when this card was written.";
    const by = `${ACT[s.action] || s.action} by you, ${when(s.at)}`, at = stateOf(s, state), no = refusal(s, state);
    if (at === "refused") return `${by}. The bank did not take it: ${flat(no.reason) || "no reason given"}`;
    if (objects(s) && at !== "new") return `${by}. ${at === "merged" ? "It is in the claims bank" : "It has been read"}: change it on your signing page.`;
    if (at === "merged") return `${by}. It is in the claims bank.`;
    if (at === "read") return `${by}. It has been read, so it cannot be undone; a new entry replaces it.`;
    return `${by}. It goes to the claims bank at the next weekly merge.`;
  }
  const link = (u, name) => /^https:\/\/[^\s<>"]+$/i.test(String(u || "")) && DeckCore.honest(String(u)) ? `<a href="${DeckCore.esc(u)}" target="_blank" rel="noopener noreferrer">${name}</a>` : "";
  function claimsHTML(card, sigs, state){
    const esc = DeckCore.esc, list = (card && card.rests_on) || [];
    return list.map((c, i) => {
      const s = c.id ? latest(sigs, c.id) : null, undo = s && stateOf(s, state) === "new";
      const btn = (act, label) => `<button class="mini" type="button" data-id="${i}" data-act="${act}">${label}</button>`;
      const acts = !c.id ? "" : undo ? btn("undo", "Undo") : objects(s) && !refusal(s, state) ? "" : (doubted(c) ? "" : btn("sign", "Sign") + btn("edit", "Edit and sign")) + btn("dispute", "Wrong");
      const from = [c.source.title, c.source.body, c.source.year, c.locator].filter(Boolean).map(esc).join(" · ");
      return `<div class="claim"><p class="said">${esc(c.statement)}</p><p class="source">${from}${c.anchor ? ` · Find: “${esc(c.anchor)}”` : ""}</p>`
        + `<p class="links">${link(c.url, "Open the source")}${link(c.fulltext_url, "Full text")}</p>`
        + `<p class="note">${c.id ? esc(sayState(s, state, c)) : "This claim is not in the claims bank, so it cannot be signed."}</p><div class="row">${acts}</div></div>`;
    }).join("");
  }
  return {ASIDE, COUNT, objects, sha256, canon, sumOf, countOf, edited, textProblems, urlProblems, claimsOf, claimOn, readEdit, cardProblems, bare, carry, entry, mine, latest, refusal, stateOf, apply, unapply, knew, outdated, enforce, moved, brought, doubted, setAside, mayReturn, allSigned, sayState, claimsHTML, ACT, when, NOTE_MAX};
})();
