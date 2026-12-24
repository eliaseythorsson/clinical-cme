// SPDX-License-Identifier: MIT
// #107, the learner's comforts, without the page or the storage: when a card may be retired
// and how it comes back, the tags to filter on, a tag's cram (which never schedules), the
// exports (CSV with the review history; Anki, as the engine's file) and the settings form.
var DeckComforts = (function(){
  "use strict";
  const RETIRE_STREAK = 4, RETIRE_MIN_IVL = 21;     // 4 Good/Easy in a row, and an interval of 21 days or more
  const log = (c) => Array.isArray(c && c.log) ? c.log : [];
  // Retire is offered for a reviewed card whose last 4 reviews were Good or Easy and whose
  // current interval (the last review's) is at least 21 days.
  function canRetire(card){
    if (!card || card.retired || DeckCore.isNew(card)) return false;
    const l = log(card);
    if (l.length < RETIRE_STREAK) return false;
    if (!l.slice(-RETIRE_STREAK).every(r => Array.isArray(r) && (r[1] === 3 || r[1] === 4))) return false;
    const last = l[l.length - 1];
    return Number(last[3]) >= RETIRE_MIN_IVL;
  }
  // Retiring touches nothing of the schedule (state, stability, difficulty, due, log), so Bring
  // back restores it as it was; a card due while retired is due at once.
  function retire(card, today){
    if (!canRetire(card)) return null;
    return Object.assign({}, card, {retired: true, retired_on: today});
  }
  function bringBack(card){
    if (!card || !card.retired) return null;
    return Object.assign({}, card, {retired: false, retired_on: null});
  }
  // the tags of the cards in review, with how many cards each: [[tag, n], …] in name order
  function tagList(cards){
    const n = new Map();
    for (const c of cards) if (DeckCore.active(c)) for (const t of new Set((c.tags || []).map(String))) n.set(t, (n.get(t) || 0) + 1);
    return [...n.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }
  // A tag's cram (before a shift): every card in review with that tag, new ones included, the
  // reviewed ones first (soonest due first). It is a list to go through, never a schedule:
  // nothing is written for a rating in a cram.
  function cram(cards, tag){
    const pool = cards.filter(c => DeckCore.active(c) && tag && (c.tags || []).map(String).includes(tag));
    const seen = pool.filter(c => !DeckCore.isNew(c)).sort((a, b) => String(a.due || "").localeCompare(String(b.due || "")) || (a.id < b.id ? -1 : 1));
    const fresh = pool.filter(DeckCore.isNew).sort(byRelease);
    return seen.concat(fresh);
  }
  // the cram after a rating: Again sends the card to the end, any other rating takes it out
  function cramNext(list, g){
    if (!list.length) return [];
    return g === 1 ? list.slice(1).concat([list[0]]) : list.slice(1);
  }
  function byRelease(a, b){
    return String(a.released || "").localeCompare(String(b.released || "")) || String(a.session || "").localeCompare(String(b.session || ""))
      || (a.n || 0) - (b.n || 0) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }

  // ---- exports -----------------------------------------------------------------------------
  // CSV (RFC 4180): one row per card, every card (retired, set-aside and deleted ones too), with its
  // review history in `reviews`: date:rating:elapsed days:interval days, ";" between reviews
  // (rating 1 Again, 2 Hard, 3 Good, 4 Easy). #202: a statement (#201) is one row, as it is one
  // Anki note: under its id, its content once, its blanks' schedules summed up (`reps`, `lapses`;
  // `due` the soonest; `state` the blanks' own when they share it, else "mixed") and each blank's
  // own in `blanks` (JSON: blank, state, due, stability, difficulty, reps, lapses, retired,
  // retired_on, gone); its reviews, of every blank by date, carry the blank as a fifth part (:c2).
  const CSV_COLUMNS = ["id", "fact", "cloze", "context", "source", "date", "tags", "topic", "subtopic", "item", "type",
                       "from_gap", "session", "released", "added", "state", "due", "stability", "difficulty", "reps",
                       "lapses", "retired", "retired_on", "deleted", "suspended", "flag", "unsigned", "suggestion", "figure", "blanks", "reviews"];
  // A cell a spreadsheet would run as a formula (starting with = + - @, a tab or a CR, after any
  // spaces) gets a leading apostrophe, so it opens as text (CSV injection).
  function csvField(v){
    let s = v === null || v === undefined || v === false ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
    if (/^\s*[=+\-@]|^[\t\r]/.test(s)) s = "'" + s;
    return /[",\r\n]|^\s|\s$/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  // the cards of the deck as export rows: a statement's siblings (and an earlier one-blank card of
  // its id, #201's update) together under the statement's id, every other card alone
  function exportGroups(cards){
    const by = new Map();
    for (const c of cards) {
      if (!c) continue;
      const id = String(c.statement || c.id || "");
      if (!by.has(id)) by.set(id, []);
      by.get(id).push(c);
    }
    return [...by.values()].map(g => g.sort((a, b) => (a.blank || 0) - (b.blank || 0)));
  }
  const reviewText = (r, blank) => r.slice(0, 4).join(":") + (blank ? ":c" + blank : "");
  function csvRow(group){
    const live = group.filter(c => !c.gone), use = live.length ? live : group, c = use[0];
    const one = use.length === 1 ? c : null;
    const first = (k) => (use.find(x => x[k]) || {})[k];
    const states = [...new Set(use.map(x => x.state || "new"))];
    const dues = use.filter(x => x.due && !x.retired && !x.suspended).map(x => x.due).sort();
    const reviews = [];
    for (const x of group) for (const r of log(x)) if (Array.isArray(r)) reviews.push([String(r[0]), reviewText(r, x.blank)]);
    reviews.sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);
    const blanks = group.filter(x => Number.isInteger(x.blank)).map(x => ({
      blank: x.blank, state: x.state || "new", due: x.due || null, stability: x.s ?? null, difficulty: x.d ?? null,
      reps: x.reps || 0, lapses: x.lapses || 0, retired: !!x.retired, retired_on: x.retired_on || null,
      gone: x.gone || null}));
    const sum = (k) => use.reduce((n, x) => n + (x[k] || 0), 0);
    const retiredOn = use.map(x => x.retired_on).filter(Boolean).sort();
    return {id: c.statement || c.id, fact: c.fact, cloze: c.cloze, context: c.context, source: c.source, date: c.date,
            tags: (c.tags || []).join(" "), topic: c.topic, subtopic: c.subtopic, item: c.item, type: c.type,
            from_gap: c.from_gap ? "yes" : "", session: c.session, released: c.released, added: c.added,
            state: states.length === 1 ? states[0] : "mixed",
            due: one ? c.due : (dues[0] || use.map(x => x.due).filter(Boolean).sort()[0]),
            stability: one ? c.s : null, difficulty: one ? c.d : null, reps: sum("reps"), lapses: sum("lapses"),
            retired: use.every(x => x.retired) ? "yes" : "", retired_on: retiredOn[retiredOn.length - 1],
            deleted: (first("deleted") || {}).on || "",      // #758: the day the learner deleted it
            suspended: first("suspended"), flag: first("flag"),
            unsigned: use.some(DeckCore.isUnsigned) ? "yes" : "",     // #756: the text says it too
            suggestion: ((use.find(x => x.suggestion && x.suggestion.text) || {}).suggestion || {}).text || "",
            figure: (DeckCore.figureOf((use.find(x => DeckCore.figureOf(x.figure)) || {}).figure) || {}).link || "",   // #208: the suggested figure's link
            blanks: group.length > 1 && blanks.length ? blanks : "",
            reviews: reviews.map(r => r[1]).join(";")};
  }
  function csv(cards){
    const rows = [CSV_COLUMNS.join(",")];
    const groups = exportGroups(cards).map(g => [g, csvRow(g)]);
    groups.sort((a, b) => byRelease(a[0].find(c => !c.gone) || a[0][0], b[0].find(c => !c.gone) || b[0][0]));
    for (const [, v] of groups) rows.push(CSV_COLUMNS.map(k => csvField(v[k])).join(","));
    return rows.join("\r\n") + "\r\n";
  }
  // Anki: the engine's file (cme.py anki_text), the same header lines and columns: Text, Back
  // Extra, tags, GUID (the card's id, from its fact key, so that an import updates a note);
  // a retired card carries the tag clinical-cme::retired. Anki's text import takes no review
  // history: the CSV carries it. The header is the engine's (cme.py ANKI_HEADER), filled in
  // when the close writes this page (#137); the template as it stands offers no Anki export.
  // #208: a card with a suggested figure (#206) carries it on Back Extra, after the source (the
  // engine's file has none). `media` (Map of card id → picture file name, from
  // DeckFigures.ankiPackage) makes the file HTML (`#html:true`): every field's text escaped, and a
  // card with a picture shows it on Back Extra (<img>), from Anki's collection.media folder.
  const ANKI_HEAD = "{{ANKI_HEADER}}";
  const ankiReady = ANKI_HEAD[0] === "#";             // filled: the header's first line
  const flat = (t) => String(t || "").replace(/\s+/g, " ").trim();
  // as Python's csv writer (tab, minimal quoting): a field with a quote is quoted, quotes doubled;
  // the Text field also when it starts with '#' (Anki would read a comment) or is empty
  const ankiField = (s, first) => (/["\t\n\r]/.test(s) || (first && (s === "" || s[0] === "#"))) ? '"' + s.replace(/"/g, '""') + '"' : s;
  function anki(cards, media){
    const html = !!(media && media.size);
    const text = html ? (t) => DeckCore.esc(flat(t)) : flat;
    let out = html ? ANKI_HEAD.replace(/^#html:[a-z]+$/m, "#html:true") : ANKI_HEAD;   // the engine says false
    for (const group of exportGroups(cards)) {     // #201/#202: a statement is one note, its blanks c1..cN
      const live = group.filter(c => !c.gone);
      if (!live.length) continue;
      const c = live[0], id = String(c.statement || c.id || "");
      let back = `${text(c.context)} — Source: ${text(c.source)} (${text(c.date)})`;
      if (c.signed === false) back += " — No physician has signed this fact.";      // #840: as the source line says
      else if (c.signed && c.signed.on) back += ` — Signed by a physician, ${text(c.signed.on)}.`;
      const fig = DeckCore.figureOf((live.find(x => DeckCore.figureOf(x.figure)) || {}).figure);
      if (fig) back += html ? "<br>" + DeckCore.figureHTML(fig) : ` — Figure: ${fig.source} ${fig.link} Look at ${fig.look}`;
      if (html && media.has(id)) back += `<br><img src="${DeckCore.esc(media.get(id))}">`;
      const tags = ["clinical-cme"].concat((c.tags || []).map(String).filter(t => t.trim()).map(t => t.replace(/\s+/g, "_")));
      if (c.from_gap) tags.push("clinical-cme::gap");
      if (DeckCore.isUnsigned(c)) tags.push("clinical-cme::unsigned");     // #756: its Text opens with the mark
      if (live.every(x => x.retired)) tags.push("clinical-cme::retired");   // a statement: every blank retired
      out += [ankiField(text(c.cloze), true), ankiField(back), ankiField(tags.join(" ")), ankiField(id)].join("\t") + "\n";
    }
    return out;
  }

  // ---- settings ------------------------------------------------------------------------------
  // The settings form's values (new cards a day; target retention in per cent) as the document
  // `deck/settings`, or null when out of range (0–200 a day; 70–99%).
  function settingsDoc(newPerDay, retentionPct, today){
    const n = Number(newPerDay), r = Number(retentionPct);
    if (!(String(newPerDay).trim() !== "" && Number.isInteger(n) && n >= 0 && n <= 200)) return null;
    if (!(String(retentionPct).trim() !== "" && Number.isFinite(r) && r >= 70 && r <= 99)) return null;
    return {new_per_day: n, retention: Math.round(r * 10) / 1000, updated: today || null};
  }
  return {RETIRE_STREAK, RETIRE_MIN_IVL, CSV_COLUMNS, canRetire, retire, bringBack, tagList, cram, cramNext,
          csv, csvField, anki, ankiReady, settingsDoc, byRelease};
})();
