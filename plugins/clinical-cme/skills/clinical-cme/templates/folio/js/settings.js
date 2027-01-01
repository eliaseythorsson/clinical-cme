// SPDX-License-Identifier: MIT
// Settings (#preferences: the host keeps #settings for itself).
//
// The page cannot rewrite the ledger. What is chosen here goes into one document of the page's database,
// cme/prefs, and the next round takes it over (references/page_state.md §7.1), only if nothing has set the
// same thing later. Five things are kept there, each saved by itself, on the document as the database has it
// then: the round (`round`, `base`), `usage`, `spacing`, `extras`, and the paragraphs `journey` and `aim`.
//
// What is changed and not saved yet is `draft`: it holds only what the learner has touched, outlives leaving
// the view, a new version of the page and (for two days, in this browser) a page that was closed. One bar at
// the foot of the screen saves it all, one thing after another; what fails stays in the draft.
(function(){
  "use strict";
  const F = window.Folio, {esc, capital, count, $} = F;
  const PATH = "cme/prefs", KEPT = "cme-settings-draft";
  let prefs = null, can = null;                    // can: null while asking, then whether this view can save
  let draft = {}, saving = false, trouble = "", said = "", boxes = {};

  const page = () => F.state.page || {}, S = () => page().settings || {}, R = () => page().round || {};
  const later = (a, b) => b == null || new Date(a) > new Date(b);
  const asInt = (v) => /^\s*\d+\s*$/.test(String(v)) ? +v : NaN;
  const say = (n, one, many) => n ? count(n, one, many) : "";

  // ---- the round: multiple-choice questions, focused questions, the case ---------------------------------
  // The limits and the minutes come with the page file: nothing about them is kept here. Two rounds may take
  // turns: `other` is the second, null when every round is the same.
  const oneMix = (m) => m ? {mcqs: +m.mcqs || 0, focused: +m.focused || 0, case: m.case === true || m.case === 1} : null;
  const fileMix = () => Object.assign(oneMix(R().mix || {case: true}), {other: oneMix(R().other)});
  const baseOf = () => R().set_at ?? null;
  const mixPending = () => !!(prefs && prefs.round && (prefs.base ?? null) === baseOf());
  const effectiveMix = () => mixPending() ? Object.assign(oneMix(Object.assign(fileMix(), prefs.round)), {other: oneMix(prefs.round.other)}) : fileMix();
  const limits = (k) => { const l = (R().limits || {})[k] || [0, 0]; return [+l[0] || 0, +l[1] || 0]; };
  const sameOne = (a, b) => a.mcqs === b.mcqs && a.focused === b.focused && a.case === b.case;
  const sameMix = (a, b) => sameOne(a, b) && (a.other && b.other ? sameOne(a.other, b.other) : !a.other === !b.other);
  const emptyMix = (m) => !m.mcqs && !m.focused && !m.case;
  const mixText = (m) => F.list([say(m.mcqs, "multiple-choice question"), say(m.focused, "focused question"), m.case ? "a case" : ""].filter(Boolean)) || "nothing";
  // the fields as they stand: {mcqs, focused, case, two, b: {mcqs, focused, case}}. What the other round
  // starts as when it is switched on: what the first leaves out.
  const fields = (m) => ({mcqs: m.mcqs, focused: m.focused, case: m.case, two: !!m.other, b: Object.assign({}, m.other || (m.case ? {mcqs: 0, focused: 2, case: false} : {mcqs: 0, focused: 0, case: true}))});
  const mixFields = () => draft.mix || fields(effectiveMix());
  function mixOf(f){
    const one = (x) => ({mcqs: asInt(x.mcqs), focused: asInt(x.focused), case: !!x.case}), m = one(f), o = f.two ? one(f.b) : null;
    return Object.assign(m, {other: o && !sameOne(o, m) ? o : null});
  }
  const KINDS = [["mcqs", "mcq", "Multiple-choice questions"], ["focused", "foc", "Focused questions"]];
  function mixWrong(f){
    for (const [x, o] of [["", f], ["-b", f.b]]) {
      if (x && !f.two) continue;
      for (const [k, id, name] of KINDS) { const [lo, hi] = limits(k), v = asInt(o[k]); if (!(v >= lo && v <= hi)) return {id: "n-" + id + x, text: `${name}: a whole number from ${lo} to ${hi}.`}; }
    }
    if (emptyMix(mixOf(Object.assign({}, f, {two: false}))) || f.two && emptyMix(mixOf(Object.assign({}, f.b, {two: false})))) return {id: "", text: `Choose at least one kind of question${f.two ? " for each round" : ""}.`};
    return null;
  }
  function estimate(m){
    if (sameOne(m, fileMix()) && R().minutes != null) return R().minutes;
    const per = R().minutes_per;
    return per ? Math.round(per.mcq * m.mcqs + per.focused * m.focused + (m.case ? per.case : 0)) : null;
  }
  function estimateText(f){
    if (mixWrong(f)) return "";
    const m = mixOf(f), o = m.other, est = estimate(m), est2 = o ? estimate(o) : null, n = +R().timed_rounds || 0, out = [];
    // the estimate is at the learner's own pace once their rounds are timed: it says what it rests on
    if (est != null) out.push(`About ${est}${o && est2 !== est ? " and " + est2 : ""} minutes with feedback${o ? ", in turn" : ""}${n ? ", based on your last " + (n === 1 ? "round" : n + " rounds") : ""}.`);
    if (S().session_length) out.push(`Your session length is ${S().session_length} minutes.`);
    if (f.two && !o) out.push("The two rounds are the same, so every round is this one.");
    if (o && !mixPending() && sameMix(m, effectiveMix())) out.push(`Next round: ${mixText(R().next === "other" ? o : m)}.`);
    if (R().time_hint) out.push(R().time_hint);
    return out.join(" ");
  }

  // ---- one of a few: usage and spacing ---------------------------------------------------------------------
  // Each goes by the time it was set: a choice made later in a chat wins over an older one made here.
  const CHOICES = {
    usage: {title: "Claude usage", first: "full", options: [
      ["full", "us-full", "Full", "Every claim the feedback rests on is checked, and the feedback goes deeper into the evidence. Best run in a conversation on Claude Opus 5.5 or above.", "Every claim checked, deeper feedback"],
      ["economy", "us-economy", "Economy", "Noticeably lower usage: only the claims the answers turn on are checked; smaller rounds (2 MCQs and a focused question, the case every other round). The same models as Full: best run in a conversation on Claude Opus 5.5 or above.", "Key claims checked, smaller rounds"]]},
    spacing: {title: "How soon topics come back", first: "wide", note: "Dates already set stay as they are.", options: [
      ["wide", "sp-wide", "Wide", "Topics come back in three weeks to a year and a half, and about half of each round covers new ground: the most of your field in the time you have.", "Three weeks to a year and a half"],
      ["balanced", "sp-balanced", "Balanced", "Topics come back in two weeks to a year, with about 40% of each round on new ground.", "Two weeks to a year"],
      ["focused", "sp-focused", "Focused", "Topics come back sooner (from a week to six months), for a few areas you want to hold tightly.", "A week to six months, for a few areas"]]},
  };
  const inFile = (k) => (S()[k] || {}).value || CHOICES[k].first;
  const choicePending = (k) => { const p = prefs && prefs[k]; return !!(p && p.value && p.value !== inFile(k) && later(p.updated, (S()[k] || {}).set_at)); };
  const choice = (k) => choicePending(k) ? prefs[k].value : inFile(k);

  // ---- extras: switches, and the cards per round ---------------------------------------------------------------
  // The document holds only what the learner changed.
  const CARDS = "cards_per_round", CARDS_MIN = 1, CARDS_MAX = 100;
  const EXTRAS = [
    ["flashcards", "sw-ex-flashcards", "Flashcards", "Cards for the facts each question touched. A few minutes more preparation, and about 10 to 15 minutes of review a day. Turned off, your cards and their reviews stay as they are.", "10 to 15 minutes of review a day"],
    ["listening", "sw-ex-listening", "Podcast picks", "At the end of a round, up to three episodes for each point you missed, with links that open Apple Podcasts or another podcast app.", "Episodes for what you missed"],
    ["under_the_hood", "sw-ex-hood", "Under the hood", "After each round prepared ahead, an explanation in your library of how something behind it works, such as how a laboratory measures an ion. Three to five minutes to read, when you choose.", "How something works, in your library"],
    ["basis_questions", "sw-ex-basis", "Basis questions", "About one round in five, a question asks what a decision rests on. It takes the place of a question, so a round is no longer.", "In about one round in five"]];
  const NAMES = EXTRAS.map(([k]) => k).concat(CARDS);
  const okCards = (v) => Number.isInteger(v) && v >= CARDS_MIN && v <= CARDS_MAX;
  const fileExtras = () => { const x = S().extras || {}; return Object.assign(Object.fromEntries(EXTRAS.map(([k]) => [k, x[k] !== false])), {[CARDS]: okCards(x[CARDS]) ? x[CARDS] : 16}); };
  const good = (k, v) => k === CARDS ? okCards(v) : typeof v === "boolean";
  const extrasPending = () => { const p = prefs && prefs.extras, f = fileExtras(); return !!(p && later(p.updated, (S().extras || {}).set_at) && NAMES.some(k => good(k, p[k]) && p[k] !== f[k])); };
  const effectiveExtras = () => { const f = fileExtras(); if (extrasPending()) NAMES.forEach(k => { if (good(k, prefs.extras[k])) f[k] = prefs.extras[k]; }); return f; };
  function extrasNow(){                              // as the switches stand; a number that cannot be used any more does not count
    const e = effectiveExtras(), d = draft.extras || {}, now = Object.assign({}, e, d);
    now[CARDS] = CARDS in d && now.flashcards ? asInt(d[CARDS]) : e[CARDS];
    return now;
  }

  // ---- where you are, where you're aiming ------------------------------------------------------------------------
  // The learner's own paragraphs. "Update" asks the same open question as setup; the next round takes the text
  // over and derives the labels again. [key in cme/prefs, id, name in the page file, title, question]
  const PARAS = [
    ["journey", "lvl", "level", "Where you are", "In a few sentences, describe where you are in your training or career and how you'd rate your own knowledge and clinical skills: for example your stage, your specialty, how independently you work, and what kinds of decisions you're comfortable making."],
    ["aim", "aim", "aim", "Where you’re aiming", "What do you want these rounds to help you achieve? For example an exam you're preparing for, the level you want to reach, where you want to be stronger, or anything else."]];
  const fileText = (f) => (S()[f] || {}).text || "";
  // saved here and not yet in the file (a file written on a later day has overtaken it)
  const paraPending = (k, f) => { const d = prefs && prefs[k]; return !!(d && d.text && d.text !== fileText(f) && String(d.updated || "").slice(0, 10) >= String(page().updated || "")); };
  const paraText = (k, f) => paraPending(k, f) ? prefs[k].text : fileText(f);

  // ---- what is changed, and saving it --------------------------------------------------------------------------------
  // Each: is it changed, what is wrong with it, and what goes into the document (a part, or a function of the
  // document as it is then).
  const stamp = () => new Date().toISOString();
  const THINGS = {
    mix: {changed: () => !!draft.mix && (!!mixWrong(draft.mix) || !sameMix(mixOf(draft.mix), effectiveMix())), wrong: () => mixWrong(draft.mix), part: () => ({round: mixOf(draft.mix), base: baseOf(), updated: stamp()})},
    extras: {
      changed: () => { const e = effectiveExtras(), now = extrasNow(); return !!draft.extras && NAMES.some(k => now[k] !== e[k]); },
      wrong: () => okCards(extrasNow()[CARDS]) ? null : {id: "extras-input", text: `Cards per round: a whole number from ${CARDS_MIN} to ${CARDS_MAX}.`},
      part(){
        const file = fileExtras(), shown = effectiveExtras(), now = extrasNow(), at = (S().extras || {}).set_at;
        return (doc) => {
          // the switches changed here, over those another device saved since and no round has taken yet
          const waits = doc.extras && later(doc.extras.updated, at) ? doc.extras : {}, extras = {updated: stamp()};
          for (const k of NAMES) { const v = now[k] !== shown[k] ? now[k] : waits[k]; if (v !== undefined && v !== file[k]) extras[k] = v; }
          return {extras};
        };
      },
    },
  };
  for (const k of ["usage", "spacing"]) THINGS[k] = {changed: () => k in draft && draft[k] !== choice(k), wrong: () => null, part: () => ({[k]: {value: draft[k], updated: stamp()}})};
  for (const [k, id, f] of PARAS) THINGS[k] = {changed: () => k in draft && draft[k].trim() !== paraText(k, f).trim(), wrong: () => draft[k].trim() ? null : {id: id + "-input", text: "Write a few sentences first."}, part: () => ({[k]: {text: draft[k].trim(), updated: stamp()}})};
  const ORDER = ["mix", "spacing", "usage", "extras", "journey", "aim"];
  const changed = () => can === false ? [] : ORDER.filter(k => THINGS[k].changed());

  function touch(){                                    // something was changed by hand
    trouble = said = "";
    for (const k of Object.keys(draft)) if (can && !THINGS[k].changed() && !(k in boxes && boxes[k])) delete draft[k];
    store(); paint();
  }
  function store(){ if (Object.keys(draft).length) F.local.set(KEPT, {at: Date.now(), draft}); else F.local.del(KEPT); }
  function take(d){
    if (!d || typeof d !== "object") return;
    const clean = {}, obj = (x) => x && typeof x === "object";
    if (obj(d.mix) && obj(d.mix.b)) clean.mix = d.mix;
    if (obj(d.extras)) clean.extras = d.extras;
    for (const k of ["usage", "spacing"]) if (CHOICES[k].options.some(([v]) => v === d[k])) clean[k] = d[k];
    for (const [k] of PARAS) if (typeof d[k] === "string") { clean[k] = d[k]; boxes[k] = true; }
    draft = clean;
  }
  { const k = F.local.get(KEPT); if (k && Date.now() - k.at < 2 * 864e5) take(k.draft); }
  F.hot.keep("settings", () => Object.keys(draft).length ? draft : undefined, (v) => { take(v); paint(); });

  async function save(){
    if (saving || !can) return;
    const held = $("save-bar").contains(document.activeElement);
    const todo = changed();
    if (!todo.length || todo.some(k => THINGS[k].wrong())) return paint();
    saving = true; trouble = said = ""; paint();
    try {
      for (const k of todo) {
        const was = JSON.stringify(draft[k]), part = THINGS[k].part();
        prefs = F.state.prefs = await F.db.change(PATH, (now) => Object.assign({}, now, typeof part === "function" ? part(now || {}) : part));
        if (JSON.stringify(draft[k]) === was) { delete draft[k]; if (k in boxes) boxes[k] = false; }        // changed again meanwhile: that is not saved yet
        store();
      }
      said = "Saved. It applies from your next round.";
      const mine = said;
      setTimeout(() => { if (said === mine) { said = ""; paint(); } }, 4000);
    } catch (e) {
      trouble = "Could not save. What you changed is still here: try again, or ask your assistant to change it.";
    } finally { saving = false; paint(); }
    // the button has gone: the focus goes to the heading of what was changed last, without a jump
    if (held && !changed().length && here()) toPlace(last || "mix", false);
  }
  let last = "";                                    // the part changed last

  // ---- drawing -----------------------------------------------------------------------------------------------------------
  // The markup is made once a visit; paint() puts the values in, so what is being typed is never replaced.
  const field = (id, label, hint, control) => `<div class="field"><label class="label" for="${id}">${esc(label)}${hint ? `<span class="hint">${hint}</span>` : ""}</label>${control}</div>`;
  const number = (id, lo, hi) => `<input class="number" id="${id}" type="number" inputmode="numeric" min="${lo}" max="${hi}" step="1" autocomplete="off" aria-describedby="save-status">`;
  const sw = (id) => `<input class="sw" id="${id}" type="checkbox" role="switch">`;
  const radio = (group, value, id, label, hint) => `<label class="radio" for="${id}"><input class="rd" type="radio" name="${group}" id="${id}" value="${value}"><span class="label">${esc(label)}${hint ? `<span class="hint">${esc(hint)}</span>` : ""}</span></label>`;
  const sec = (id, title, inner, lead) => `<section class="sec" id="${id}" aria-labelledby="${id}-h"><h2 class="h2" id="${id}-h">${esc(title)}</h2>${lead ? `<p class="lead" id="${id}-lead">${lead}</p>` : ""}${inner}</section>`;
  const state = (id) => `<p class="status" id="${id}-status"></p>`;
  // what a setting does, in full, behind one line
  const tells = (id, title, rows) => `<details class="more" id="${id}"><summary>${esc(title)}</summary><dl class="tells">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl></details>`;
  const link = (href, text) => `<a class="text-link" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`;

  function mixHTML(){
    const nums = (x) => { const [lo, hi] = limits("mcqs"), [l2, h2] = limits("focused"); return field("n-mcq" + x, KINDS[0][2], x ? "" : "Four or five options each", number("n-mcq" + x, lo, hi))
      + field("n-foc" + x, KINDS[1][2], x ? "" : "A short case, one decision", number("n-foc" + x, l2, h2)) + field("sw-case" + x, "Full case", x ? "" : "Work-up, tests and treatment", sw("sw-case" + x)); };
    return sec("mix", "Each round", `<div id="mix-a" role="group" aria-label="Each round">${nums("")}</div>
      <div>${field("sw-two", "Two kinds, taking turns", "For example questions, then a case", sw("sw-two"))}</div>
      <div id="mix-b" role="group" aria-labelledby="mix-b-h" hidden><h3 class="h3" id="mix-b-h">The other round</h3>${nums("-b")}</div>
      <p class="status" id="mix-est"></p>${state("mix")}
      ${tells("mix-more", "What each kind is", [["Multiple-choice questions", "A short stem and four or five options, answered first."], ["Focused questions", "A short case that ends in one question on a single decision, answered in your own words and graded on your reasoning."], ["Full case", "History and work-up, then the differential, the tests and the treatment in your own words."], ["Two kinds, taking turns", "For example two focused questions in one round and the full case in the next."]])}`);
  }
  const choiceHTML = (k) => sec(k, CHOICES[k].title, `<div role="radiogroup" aria-labelledby="${k}-h">${CHOICES[k].options.map(([v, id, name, , hint]) => radio(k, v, id, name, hint)).join("")}</div>${state(k)}${tells(k + "-more", "What each choice does", CHOICES[k].options.map(([, , name, all]) => [name, esc(all)]).concat(CHOICES[k].note ? [["Dates", CHOICES[k].note]] : []))}`);
  function extrasHTML(){
    if (!S().extras) return "";
    const deck = page().deck && page().deck.home === "page" ? `in the <a class="text-link" href="#deck">deck options</a>` : "on your deck";
    const rows = EXTRAS.map(([k, id, name, , hint]) => field(id, name, esc(hint), sw(id)) + (k === "flashcards" ? field("extras-input", "Cards per round", `At most, from ${CARDS_MIN} to ${CARDS_MAX}`, number("extras-input", CARDS_MIN, CARDS_MAX)) : ""));
    return sec("extras", "Extras", `<div>${rows.join("")}</div>${state("extras")}
      ${tells("extras-more", "What each extra does", EXTRAS.map(([, , name, all]) => [name, esc(all)]).concat([["Cards per round", `Spread over the questions, what you missed first. How many new cards reach you each day is set ${deck}.`]]))}`);
  }
  const aboutHTML = () => sec("about", "About you", PARAS.map(([k, id, , title, question]) => `<div class="para" id="${id}"><h3 class="h3">${title}</h3><p class="own" id="${id}-text"></p><p class="status" id="${id}-label"></p>
      <div class="stack-form" id="${id}-box" hidden><label for="${id}-input"><span class="soft" id="${id}-q">${esc(question)}</span><textarea class="area" id="${id}-input" rows="6" maxlength="4000" aria-describedby="save-status"></textarea></label></div>
      <button class="link" type="button" id="${id}-edit" aria-controls="${id}-box" aria-expanded="false">Update</button></div>`).join(""),
    "Your rounds are written for what you say here, in your own words.");
  const lookHTML = () => sec("look", "Day and night", `<div role="radiogroup" aria-labelledby="look-h">${radio("look", "device", "look-device", "As my device", "") + radio("look", "day", "look-day", "Day", "") + radio("look", "night", "look-night", "Night", "")}</div>`, "Changes at once, and is kept in this browser only.");

  // Websites the account refused more than once, not declined: one a line, each with its own Copy
  const siteName = (x) => typeof x === "string" && /^(\*\.)?[a-z0-9.-]{1,253}$/.test(x) ? x : "";
  function sitesHTML(){
    const list = (Array.isArray(page().websites) ? page().websites : []).map(siteName).filter(Boolean);
    return list.length ? sec("sites", "Websites to add", `<ul class="list">${list.map((x, i) => F.ui.row({cls: "site", titleHTML: `<code id="site-${i}">${esc(x)}</code>`, rightHTML: `<button class="link" type="button" id="site-copy-${i}" data-copy="${esc(x)}" aria-label="Copy ${esc(x)}">Copy</button>`})).join("")}</ul>`,
      "Your rounds could not read these. Add each in the Claude app under Settings, Capabilities, Allowed websites. One leaves this list once it is read, or once you tell your assistant you will not add it.") : "";
  }

  // The learner's own claims bank (page file `bank`, #842): where it lies, how much it holds, what they chose on signing.
  function bankHTML(){
    const b = page().bank;
    if (!b || typeof b !== "object") return "";
    const n = Number(b.claims) || 0, full = Number(b.full) || 0, w = Number(b.waiting) || 0, days = Number(b.reminder_days) || 0;
    const repo = typeof b.repo === "string" && b.repo ? b.repo : "", signs = b.signing === "page";
    const rows = [["Where it is", repo ? "Your private GitHub repository " + repo : "On this page"],
      ["Claims", repo ? "Counted in the repository, not here" : n ? n.toLocaleString("en") : "None yet: it starts empty"],
      ["How full", repo ? "" : full >= 100 ? "Large for a page. It still works, and can move to GitHub." : full < 1 ? "Less than 1%" : full + "%"],
      ["Waiting", w ? "New claims go in when your next round is prepared" : ""],
      ["Signing", signs ? b.signing_old === true ? "Off: signatures from an earlier set-up are in the way" : b.signing_on === false ? "Not on yet: it is set up after a round" : "On, in the Signing view" : b.signing ? "On your separate signing page" : "Off"],
      ["Reminders to sign", b.signing ? days ? (days === 1 ? "At most once a day" : `At most every ${days} days`) : "Never" : ""],
      ["Doses and thresholds", b.only_signed === true ? "On cards, only those you have signed" : b.signing ? "Read twice by helpers. No physician has checked one unless you signed it" : "Read twice by helpers, not checked by a physician"]].filter(([, v]) => v);
    const ask = (q, label) => F.ui.chat(q, {label});
    return sec("bank", "Your claims bank", `${kv("bank-kv", rows)}<div class="col">
      ${b.signing || b.can_sign === false ? "" : ask("Set up signing on my page", "Set up signing")}${signs ? ask("Turn signing off", "Turn signing off") : ""}${b.signing && days ? ask("Stop reminding me to sign claims", "Stop the reminders") : ""}${ask("Export my claims bank", "Save it as a file")}${full >= 100 ? ask("Move my claims bank to GitHub", "Move it to GitHub") : ""}</div>`,
      "The medical facts behind your rounds, each with its source. It is yours, it is private, and it grows with every round.");
  }

  // The learner's pages, repositories, tasks and phrases (page file `tools`); null for one who has none of them.
  const listOf = (v) => Array.isArray(v) ? v.filter(x => x && typeof x === "object") : [];
  function toolsHTML(){
    const t = page().tools;
    if (!t || typeof t !== "object") return "";
    const row = (x) => { const to = F.httpsLink(x.link), where = to ? link(to, x.where || to) : esc(x.where || ""); return F.ui.row({cls: "slim", title: x.name || "", subHTML: [esc(x.what || ""), where].filter(Boolean).join("<br>")}); };
    const group = (id, title, rows, note) => rows || note ? `<div class="within-sec"><h3 class="h3">${title}</h3>${note ? `<p class="lead">${note}</p>` : ""}<ul class="list" id="${id}">${rows}</ul></div>` : "";
    const tasks = listOf(t.tasks), value = listOf(t.settings);
    return sec("tools", "Your tools", `<details class="more"><summary>Pages, repositories, scheduled tasks and phrases</summary><div class="col">${group("tl-pages", "Your pages", listOf(t.pages).map(row).join(""))}${group("tl-repos", "Repositories", listOf(t.repos).map(row).join(""))}
      ${value.length ? `<div class="within-sec"><h3 class="h3">Settings that bear on them</h3><p class="lead">Change any of these in a chat with your assistant.</p>${kv("tl-settings", value.map(x => [x.name, x.value]))}</div>` : ""}
      ${group("tl-tasks", "Scheduled tasks", tasks.map(x => F.ui.row({cls: "slim", title: x.name || "", subHTML: [esc(x.when || ""), esc(x.what || ""), x.mac ? "Needs your computer on" : ""].filter(Boolean).join("<br>")})).join(""), "This page cannot see your scheduled tasks: these are the ones your assistant noted here. The tasks themselves are in the Claude app." + (tasks.length ? "" : " None noted yet. Ask your assistant to list your scheduled tasks here."))}
      ${group("tl-say", "Things you can say in a chat", listOf(t.say).map(x => F.ui.row({cls: "slim", title: `“${x.phrase || ""}”`, sub: x.what})).join(""))}</div></details>`);
  }
  const kv = (id, rows) => `<dl class="kv" id="${id}">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v || "–")}</dd></div>`).join("")}</dl>`;

  // everything that is changed in a chat
  function chatHTML(){
    const c = S(), w = page().who || {}, u = c.units || {}, w_ = (v) => String(v || "").replace(/_/g, " "), pairs = (o, by) => Object.entries(o || {}).filter(([k]) => F.nameOf(k)).map(([k, v]) => F.nameOf(k) + by + v).join(", ");
    if (!page().settings) return "";
    const rows = [["Name", w.name], ["Specialty", [w.specialty, w.subspecialty].filter(Boolean).join(", ")], ["Setting", [].concat(w.practice || []).join(", ")],
      ["Session length", c.session_length ? c.session_length + " minutes" : ""], ["Target", c.per_week ? c.per_week + (+c.per_week === 1 ? " session a week" : " sessions a week") : ""], ["Order of a round", capital(w_(c.order).replace(/\bmcqs\b/gi, "questions"))], ["Case format", capital(w_(c.case_style))],
      ["Feedback", capital(w_(c.feedback)) + (c.coding_line ? ", with a coding line" : "")], ["Progress review", c.review_every_days ? "Every " + c.review_every_days + " days" : ""], ["Units", (u.labs || "") + (u.gases ? ", gases in " + u.gases : "")], ["Guidelines", c.region],
      ["Reminders", c.reminders ? "On" : "Off"], ["More weight on", pairs(c.emphasis, " ×") || (Object.keys(c.emphasis || {}).length ? "Some areas" : "None")], ["Your own ratings", pairs(c.self_ratings, " ")], ["Last saved", page().updated ? F.longDate(page().updated) : ""]].filter(([k, v]) => v || k !== "Name");
    return sec("chat", "Set in a chat", kv("settings", rows), "Change these in a chat with your assistant, for example “make sessions 30 minutes” or “more perioperative medicine”.");
  }

  // As in references/phone_icon.md. The page knows its own link only when the page file names it.
  const ownLink = () => (F.httpsLink(page().link) || F.httpsLink((listOf((page().tools || {}).pages).find(x => x.name === "This page") || {}).link)).replace(/#.*$/, "");
  function phoneHTML(){
    const to = ownLink(), it = to ? "the page's link" : "this page's link";
    return sec("phone", "An icon on your phone", `
      ${to ? `<div class="actions"><button class="link" type="button" data-copy="${esc(to)}">Copy the page's link</button><button class="link quiet" type="button" data-copy="${esc(to)}#cards">Copy the link to your cards</button></div>` : ""}
      <div class="folds"><details class="more" id="phone-ios"><summary>iPhone or iPad</summary><div class="steps"><ol><li>Get the picture for the icon from your assistant, with the request below, and save it to Photos.</li><li>In the Shortcuts app, make a new shortcut with the action “Open URLs” and paste ${it}. Name it Clinical CME.</li><li>In the shortcut's options choose Details, then Add to Home Screen.</li><li>Tap the icon there, choose the picture, and tap Add.</li></ol>
      <p class="soft">Without Shortcuts: open the link in Safari, tap Share, then Add to Home Screen. Safari chooses the picture and asks you to sign in to Claude.</p></div></details>
      <details class="more" id="phone-android"><summary>Android</summary><div class="steps"><ol><li>Open ${it} in Chrome. If the Claude app opens instead, paste the link into Chrome's address bar.</li><li>Tap More, then “Install and create shortcut”, then Create shortcut. In older versions it is called Add to Home screen.</li><li>Tap Add.</li></ol></div></details>
      <details class="more" id="phone-app"><summary>In the Claude app</summary><div class="steps"><p>Open the menu, then Artifacts, then Clinical CME. Its menu may have Pin, which keeps it at hand.</p></div></details></div>
      ${F.ui.chat("Put Clinical CME on my phone's home screen", {label: "Ask for the picture and the link"})}
      <div id="desktop" hidden></div>`, "An icon on the home screen opens the page at once, at your sessions or at your cards.");
  }
  const dataHTML = () => `<section class="sec" id="data" aria-labelledby="data-h" hidden><h2 class="h2" id="data-h">Backup</h2><p class="lead">Your sessions, your reviews and your record, in one file.</p><div><button class="link" type="button" id="export">Export all data</button></div><p class="status" id="export-note" role="status"></p></section>`;

  function render(root){
    const has = !!page().settings;
    root.innerHTML = `<div class="col settings"><div class="top"><h1 class="h1">Settings</h1><p class="lead" id="set-lead"></p><nav class="places" id="places" aria-label="In Settings"></nav></div>
      ${page().round ? mixHTML() : ""}${has ? extrasHTML() + choiceHTML("spacing") + choiceHTML("usage") + aboutHTML() : ""}${lookHTML()}${phoneHTML()}${dataHTML()}${sitesHTML()}${bankHTML()}${toolsHTML()}${chatHTML()}
      <div class="save-bar" id="save-bar" hidden><p class="status" id="save-status" role="status"></p><div class="save-acts" id="save-acts"><button class="go" type="button" id="save">Save changes</button><button class="link quiet" type="button" id="save-undo">Undo</button></div></div></div>`;
    $("save").addEventListener("click", save);
    $("save-undo").addEventListener("click", async () => {
      if (PARAS.some(([k]) => changed().includes(k)) && !await F.ui.confirm({title: "Undo what you changed?", text: "What you wrote goes back to how it was.", yes: "Undo it", no: "Keep it"})) return;
      draft = {}; for (const k of Object.keys(boxes)) boxes[k] = false;
      touch(); const h = root.querySelector("h1"); h.setAttribute("tabindex", "-1"); h.focus({preventScroll: true}); F.say("Nothing was changed.");
    });
    places(); paint();
    offers();
    const c = S();
    F.names(Object.keys(c.emphasis || {}).concat(Object.keys(c.self_ratings || {}))).then(came => { const at = $("chat"); if (came && at) at.outerHTML = chatHTML(); });
  }
  // the way from the top to what stands further down, for those parts that are there
  const PLACES = [["extras", "Extras"], ["spacing", "Spacing"], ["about", "About you"], ["look", "Day and night"], ["phone", "Phone icon"], ["data", "Backup"], ["sites", "Websites to add"], ["bank", "Claims bank"], ["tools", "Tools"]];
  function places(){
    const at = $("places");
    if (at) at.innerHTML = PLACES.filter(([id]) => $(id) && !$(id).hidden).map(([id, name]) => `<button class="link quiet" type="button" data-place="${id}">${name}</button>`).join("");
  }
  function toPlace(id, look){
    const h = $(id + "-h");
    if (!h) return;
    h.setAttribute("tabindex", "-1"); h.focus({preventScroll: true});
    if (look) $(id).scrollIntoView({block: "start"});
  }
  const put = (id, v) => { const e = $(id); if (e && String(e.value) !== String(v)) e.value = v; };
  const tick = (id, v) => { const e = $(id); if (e) e.checked = !!v; };
  const text = (id, v) => { const e = $(id); if (e && e.textContent !== v) e.textContent = v; };
  function paint(){
    const root = $("preferences-root"), bar = $("save-bar");
    if (!bar) return;
    root.classList.toggle("asking", can === null);
    text("set-lead", can === false ? "This view of the page cannot save settings. To change one, ask your assistant, for example “use less of my usage” or “add a focused question to my rounds”." : "Changes apply from your next round.");
    root.querySelectorAll("#mix input,#usage input,#spacing input,#extras input").forEach(e => { e.disabled = !can; });
    const f = mixFields(), list = changed(), wrong = list.map(k => THINGS[k].wrong()).find(Boolean) || null, waits = "From your next round";
    const pend = (id, k, on) => text(id + "-status", can && on && !list.includes(k) ? waits : "");
    if ($("mix")) {
      [["", f], ["-b", f.b]].forEach(([x, o]) => { KINDS.forEach(([k, id]) => put("n-" + id + x, o[k])); tick("sw-case" + x, o.case); });
      tick("sw-two", f.two); $("mix-b").hidden = !f.two;
      text("mix-est", estimateText(f)); pend("mix", "mix", mixPending() && !sameMix(effectiveMix(), fileMix()));
    }
    for (const k of ["usage", "spacing"]) { CHOICES[k].options.forEach(([v, id]) => tick(id, v === (k in draft ? draft[k] : choice(k)))); pend(k, k, choicePending(k)); }
    if ($("extras")) {
      const now = extrasNow(), d = draft.extras || {};
      EXTRAS.forEach(([k, id]) => tick(id, now[k]));
      put("extras-input", CARDS in d ? d[CARDS] : now[CARDS]); $("extras-input").disabled = !can || !now.flashcards;
      pend("extras", "extras", extrasPending());
    }
    if ($("about")) PARAS.forEach(([k, id, f]) => {
      const x = S()[f] || {}, wait = paraPending(k, f), open = !!can && !!boxes[k], labels = wait ? [] : (f === "level" ? [x.label] : listText(x.tags)).filter(Boolean);
      text(id + "-text", wait ? prefs[k].text : x.text || "Not described yet.");
      text(id + "-label", wait ? "From your next round" : labels.length ? "Read as: " + labels.join(", ") : "");
      $(id + "-text").hidden = open; $(id + "-label").hidden = open || !(wait || labels.length); $(id + "-box").hidden = !open;
      const b = $(id + "-edit"); b.hidden = !can; b.setAttribute("aria-expanded", String(open)); text(id + "-edit", open ? "Cancel" : "Update"); b.setAttribute("aria-label", (open ? "Cancel: " : "Update: ") + PARAS.find(p => p[0] === k)[3]);
      put(id + "-input", k in draft ? draft[k] : paraText(k, f));
    });
    ["device", "day", "night"].forEach(v => tick("look-" + v, F.theme.get() === v));
    root.querySelectorAll("[aria-invalid]").forEach(e => { if (!wrong || e.id !== wrong.id) e.removeAttribute("aria-invalid"); });
    if (wrong && $(wrong.id)) $(wrong.id).setAttribute("aria-invalid", "true");
    bar.hidden = !(list.length && can) && !said;
    $("save-acts").hidden = !list.length;
    $("save").disabled = saving || !!wrong;
    text("save-status", saving ? "Saving…" : trouble && list.length ? trouble : wrong ? wrong.text : list.length ? "Not saved yet." : said);
    $("save-status").classList.toggle("err", !saving && !!list.length && !!(trouble || wrong));
  }
  const listText = (v) => Array.isArray(v) ? v.filter(x => typeof x === "string") : [];

  // one listener for every field
  const box = $("preferences-root");
  function edited(e){
    const t = e.target, id = t.id || "";
    if (t.name === "look") { F.theme.set(t.value); return paint(); }
    if (!can) return;
    const m = /^(n-mcq|n-foc|sw-case)(-b)?$/.exec(id), x = EXTRAS.find(y => y[1] === id), p = PARAS.find(y => y[1] + "-input" === id);
    if (m || id === "sw-two") {
      const f = JSON.parse(JSON.stringify(mixFields())), at = m && m[2] ? f.b : f;
      if (id === "sw-two") f.two = t.checked; else if (m[1] === "sw-case") at.case = t.checked; else at[m[1] === "n-mcq" ? "mcqs" : "focused"] = t.value;
      draft.mix = f;
    } else if (t.name === "usage" || t.name === "spacing") { if (t.checked) draft[t.name] = t.value; }
    else if (x) draft.extras = Object.assign({}, draft.extras, {[x[0]]: t.checked});
    else if (id === "extras-input") draft.extras = Object.assign({}, draft.extras, {[CARDS]: t.value});
    else if (p) draft[p[0]] = t.value;
    else return;
    const at = t.closest("section");
    if (at) last = at.id;
    touch();
  }
  box.addEventListener("input", edited);
  box.addEventListener("change", (e) => { if (e.target.type === "checkbox" || e.target.type === "radio") edited(e); });
  box.addEventListener("focusin", (e) => { if (e.target.type === "number") try { e.target.select(); } catch (x) { /* typed over by hand */ } });
  box.addEventListener("click", async (e) => {
    const b = e.target.closest ? e.target.closest("button") : null;
    if (b && b.hasAttribute("data-place")) return toPlace(b.getAttribute("data-place"), true);
    const p = b && PARAS.find(y => y[1] + "-edit" === b.id);
    if (!p || !can) return;
    const [k, id] = p;
    if (boxes[k] && THINGS[k].changed() && !await F.ui.confirm({title: "Leave it as it was?", text: "What you wrote here is not saved.", yes: "Leave it as it was", no: "Go on writing"})) return;
    boxes[k] = !boxes[k]; delete draft[k]; touch();
    if (boxes[k]) $(id + "-input").focus(); else b.focus();
  });

  // ---- what only some views can do: a backup, an app on this computer -------------------------------------------------------
  async function offers(){
    const page_ = F.state.page;
    F.downloads().then(d => { const s = $("data"); if (d && page_ && s) { s.hidden = false; places(); $("export").onclick = () => backup(d); } });
    try {
      const d = await F.capability("desktop"), at = $("desktop");
      if (!d || !d.install || !at) return;
      const how = await F.inTime(d.install.state());
      if (how === "available") {
        at.innerHTML = `<button class="link" type="button" id="desktop-install">Install as an app on this computer</button>`;
        $("desktop-install").addEventListener("click", async () => { try { await d.install.request(); } catch (e) { /* declined, or not offered here after all */ } offers(); });
      } else if (how === "installed") {
        at.innerHTML = d.install.open ? `<button class="link" type="button" id="desktop-open">Open the app on this computer</button>` : `<p class="soft">It is installed as an app on this computer.</p>`;
        if (d.install.open) $("desktop-open").addEventListener("click", () => { try { d.install.open(); } catch (e) { /* it opens by hand */ } });
      } else return;
      at.hidden = false;
    } catch (e) { /* no such runtime here */ }
  }
  // A full backup: the ledger (read here and nowhere else), every session and review. One that could not be
  // read stops it: a backup that lacks a session must not pass for a full one.
  let busy = false;
  async function backup(downloads){
    if (busy) return;
    const note = (t, err) => { const n = $("export-note"); if (n) { n.textContent = t; n.classList.toggle("err", !!err); } };
    if (!await F.ui.confirm({title: "Export all data?", text: "The file is a full backup. It also lists what your rounds will test again and when: leave it unopened if you want them to stay blind.", yes: "Download the backup", no: "Cancel"})) return;
    busy = true; note("Reading your sessions and reviews…");
    try {
      const ledger = await F.files.json("data/state.json");
      let damaged = 0;
      const sessions = [], reviews = [];
      await F.sessions.loadAll();
      for (const s of F.state.sessions) {
        const r = await F.sessions.load(s.id);
        if (r.failed) throw new Error("a session could not be read");
        if (r.broken) damaged++;
        sessions.push(Object.assign({}, s, r.doc));
      }
      for (const v of F.state.reviews) { const r = await F.reviews.load(v.date); if (r.broken) damaged++; reviews.push(Object.assign({}, v, r.doc)); }
      await downloads.save({filename: "clinical-cme-export-" + F.today() + ".json", data: JSON.stringify({state: ledger, sessions, reviews}, null, 1)});
      note(damaged ? `The backup is saved, but ${damaged} session or review file${damaged === 1 ? " is" : "s are"} damaged: only the summary is in it.` : "The backup is saved.");
    } catch (e) {
      if (e && e.code === "declined") note(""); else note("No backup was saved: something could not be read or saved. Check the connection and try again.", true);
    } finally { busy = false; }
  }

  // ---- opening ----------------------------------------------------------------------------------------------------------------
  async function readPrefs(){
    try { const r = await F.db.peek(PATH); if (!saving) prefs = F.state.prefs = r.data; } catch (e) { /* shown as the page file has it; a save reads the document first */ }
    can = true; paint();
  }
  async function connect(){
    if (await F.db.ready()) return readPrefs();
    if (can === null) { can = false; paint(); }
    if (await F.capability("db", 120000)) await readPrefs();                           // it answered late
  }
  const here = () => F.router.current && F.router.current.name === "preferences";
  F.on("visible", () => { if (here() && !saving) connect(); });
  F.view("preferences", {
    title: "Settings",
    show(arg, root){ F.notice.clear("settings"); if (can === false) can = null; render(root); connect(); },
    // a newer page file: what is typed is in the draft, and a field in use is left alone
    refresh(arg, root){ if (root.contains(document.activeElement) && /^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName)) paint(); else render(root); },
    hide(){ if (can && changed().length) F.notice("Your settings have changes that are not saved yet.", {key: "settings", action: {label: "Open settings", run: () => F.router.go("#preferences")}}); },
  });
})();
