// SPDX-License-Identifier: MIT
// The list of sessions on home (Folio.sessions.renderList) and one session (#session-<id>).
//
//   Folio.sessions.renderList(root)   the search and the list, into root
//                 .load(id)           the session's document: {doc} | {missing: true} | {broken: true} | {failed: true}
//                 .loadAll()          all of them, a few at a time; resolves to true when none failed
//                 .parts(doc)         the record in its parts: [{kind, title, note, text}], in the round's order, nothing left out
//                 .remember(doc)      the lines to remember, as the round's summary has them, or []
//                 .scores(doc)        [{label, kind, score}] per item, or [] when the record does not say
(function(){
  "use strict";
  const F = window.Folio, {esc, capital, count} = F;
  const str = (v) => typeof v === "string" ? v : "";

  // ---- the documents -------------------------------------------------------------------------------
  // Kept for this visit, until a newer page file comes: then a session may have gained its reflection.
  // One that could not be read is asked for again the next time; one that is damaged or not there is not.
  let kept = {}, asked = {}, times = 0;
  F.on("page", () => { kept = {}; asked = {}; times++; });
  function load(id, anew){
    if (kept[id]) return Promise.resolve(kept[id]);
    if (asked[id] && !anew) return asked[id];
    const mine = times;
    const p = F.files.json("data/sessions/" + encodeURIComponent(id) + ".json")
      .then(d => d && typeof d === "object" && !Array.isArray(d) ? {doc: d} : {broken: true}, e => e && e.absent ? {missing: true} : e && e.damaged ? {broken: true} : {failed: true})
      .then(r => { if (mine === times) { if (asked[id] === p) delete asked[id]; if (!r.failed) kept[id] = r; } return r; });
    return asked[id] = p;
  }
  const allRead = () => F.state.sessions.every(s => kept[s.id]);
  let all = null;
  function loadAll(){
    return all = all || (async () => {
      const todo = F.state.sessions.filter(s => !kept[s.id]);
      for (let i = 0; i < todo.length; i += 6) {
        const got = await Promise.all(todo.slice(i, i + 6).map(s => load(s.id)));
        if (got.every(r => r.failed)) break;                              // no connection: the rest would wait for nothing
      }
      return allRead();
    })().finally(() => { all = null; });
  }

  // ---- a record in its parts -------------------------------------------------------------------------
  // The log's own headings (references/session_log.md §2 and §3), by their fixed words. The feedback has headings
  // of its own at the same level: those are no parts. [test, kind, title]
  const PLAYED = [
    [/^questions\b.*as presented/i, "questions", "The questions"],
    [/^your answers\b.*\bquestions?\b.*verbatim/i, "answers", "Your answers to the questions"],
    [/^feedback\b.*\bquestions?\b.*as sent/i, "feedback", "Feedback on the questions"],
    [/^case\b.*as presented/i, "case", "The case"],
    [/^your answers\b.*verbatim/i, "answers", "Your answers on the case"],
    [/^stage \d+\b.*as presented/i, "case", (h) => "The case, stage " + /\d+/.exec(h)[0]],
    [/^your final answers\b.*verbatim/i, "answers", "Your final answers"],
    [/^feedback\b.*as sent/i, "feedback", "Feedback"],
  ];
  const AFTER = [
    [/^reflection\b/i, "after", "Your reflection"],
    [/^discussion\b/i, "after", "Discussion"],
    [/^grade changes\b/i, "after", "Grade changes"],
    [/^set by the learner\b/i, "after", "Set by you"],
    [/^coded analysis\b/i, "after", "Coded analysis"],
    [/^errata\b/i, "after", "Corrections"],
  ];
  // what a heading says beyond the log's own words, as "sent in two pieces"
  const beyond = (h) => { const m = /\(([^()]*)\)\s*$/.exec(h.replace(/\((?:verbatim|as sent)\)/gi, "")); return m ? m[1].trim() : ""; };
  function cut(text, known, title){
    const out = [];
    let now = {kind: "record", title, note: "", lines: []}, fence = false;
    const push = () => { const t = now.lines.join("\n"); if (now.known || t.trim()) out.push({kind: now.kind, title: now.title, note: now.note, text: t.trim()}); };
    for (const line of text.split(/\r?\n/)) {
      if (/^ {0,3}(```|~~~)/.test(line)) fence = !fence;
      const m = fence ? null : /^###[ \t]+(.+?)[ \t#]*$/.exec(line), k = m && known.find(([re]) => re.test(m[1]));
      if (!k) { now.lines.push(line); continue; }
      push();
      now = {known: true, kind: k[1], title: typeof k[2] === "function" ? k[2](m[1]) : k[2], note: beyond(m[1]), lines: []};
    }
    push();
    return out;
  }
  function parts(doc){
    const d = doc || {}, out = cut(str(d.transcript), PLAYED, "The record");
    if (out.length > 1 && out[0].title === "The record") out[0].title = "Before the questions";
    if (out.some(p => p.title === "Feedback on the questions")) out.forEach(p => { if (p.title === "Feedback") p.title = "Feedback on the case and the round"; });
    const after = cut(str(d.closing), AFTER, "After the feedback");
    if (str(d.addendum).trim()) after.push({kind: "after", title: "Added later", note: "", text: d.addendum.trim()});
    return out.concat(after);
  }

  // "**Remember**" in the round's summary, with three to five lines under it or behind it
  function remember(doc){
    const lines = str(doc && doc.transcript).split(/\r?\n/);
    for (let i = lines.length - 1; i >= 0; i--) {
      const m = /^\s*(?:#{1,6}\s+)?(?:[-*•]\s+)?(?:\*\*|__)?(?:To )?remember\s*:?(?:\*\*|__)?\s*:?\s*(.*)$/i.exec(lines[i]);
      if (!m || !/[*_#:]/.test(lines[i])) continue;
      const got = [];
      if (m[1]) (m[1].match(/[^;.]+(?:[.](?=\S)[^;.]*)*[.;]?/g) || []).forEach(x => { const t = x.replace(/;\s*$/, "").trim(); if (/[A-Za-zÀ-ž]/.test(t)) got.push(t); });
      else for (let j = i + 1; j < lines.length; j++) {
        const l = lines[j], b = /^\s*(?:[-*•]|\d+[.)])\s+(.+)$/.exec(l);
        if (b) got.push(b[1].trim());
        else if (got.length && /^\s+\S/.test(l)) got[got.length - 1] += " " + l.trim();
        else if (l.trim()) break;
      }
      if (got.length && got.length <= 8) return got;
    }
    return [];
  }

  // Scores of the items, where the round's summary has them as a line ("**Scores:** sodium 3.5 · …") or as a
  // table with a topic and a score or mastery column. Nothing is worked out, and nothing doubtful is shown.
  const plain = (s) => s.replace(/\*\*|__|`/g, "").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").trim();
  const value = (s) => { const m = /^([0-5](?:[.,]\d+)?)(?:\s*(?:\/|of)\s*5)?$/.exec(plain(s)); return m && +m[1].replace(",", ".") <= 5 ? +m[1].replace(",", ".") : null; };
  function item(label, score){
    let l = plain(label).replace(/[\s:–—-]+$/, ""), kind = "";
    const c = /\s*\((?:the )?case\)$/i.exec(l) || /^case\s*[:,–—-]\s*/i.exec(l), q = /^Q(\d+)\s*[:.,–—-]?\s*/.exec(l);
    if (c) { kind = "Case"; l = c.index ? l.slice(0, c.index) : l.slice(c[0].length); }
    else if (q) { kind = "Question " + q[1]; l = l.slice(q[0].length); }
    else if (/^case$/i.test(l)) return {label: "The case", kind: "", score};
    return l ? {label: capital(l), kind, score} : kind ? {label: kind, kind: "", score} : null;
  }
  function scores(doc){
    const lines = str(doc && doc.transcript).split(/\r?\n/);
    for (let i = lines.length - 1; i >= 0; i--) {
      const m = /^\s*(?:[-*]\s+)?(?:\*\*|__)Scores?\s*:?(?:\*\*|__)\s*:?\s*(.+)$/i.exec(lines[i]);
      if (!m) continue;
      const got = [];
      for (const bit of m[1].split(/\s+[·|]\s+|;\s+/)) {
        const x = /^(.*?\S)[\s:–—]+((?:\*\*)?[0-5](?:[.,]\d+)?(?:\*\*)?(?:\s*(?:\/|of)\s*5)?)(?:\s*\.?$|\.\s)/.exec(bit.trim()), v = x && value(x[2]);
        if (!x || v === null) return [];
        if (/^(?:the )?(?:round|overall|total|mean)\b/i.test(plain(x[1]))) continue;
        const it = item(x[1], v);
        if (it) got.push(it);
      }
      return got.length > 1 ? got : [];
    }
    for (let i = lines.length - 2; i >= 0; i--) {
      if (!/^\s*\|?[\s:|-]*-{2,}[\s:|-]*$/.test(lines[i + 1]) || !lines[i].includes("|")) continue;
      const row = (l) => l.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(plain), head = row(lines[i]);
      const at = head.findIndex(h => /^(?:mastery|score)\b/i.test(h));
      if (at < 1 || !/^(?:topic|item)\b/i.test(head[0])) continue;
      const got = [];
      for (let j = i + 2; j < lines.length && lines[j].includes("|"); j++) {
        const r = row(lines[j]), v = value(r[at] || "");
        if (v === null) return [];
        const it = item(r[0], v);
        if (it) got.push(it);
      }
      return got.length > 1 ? got : [];
    }
    return [];
  }

  // ---- the list and its search ------------------------------------------------------------------------------
  // "Three focused questions and a case", when the page file says what a round held
  function mixText(m){
    if (!m || typeof m !== "object") return "";
    const n = (v) => Number.isInteger(+v) && +v > 0 ? +v : 0;
    const kinds = [n(m.mcqs) ? count(n(m.mcqs), "multiple-choice question") : "", n(m.focused) ? count(n(m.focused), "focused question") : "", m.case ? "a case" : ""].filter(Boolean);
    return kinds.length ? capital(F.list(kinds)) : "";
  }
  function subText(s){
    const flags = [s.reflected === false ? "Reflection not yet written" : "", s.drill ? "Drill" : ""].filter(Boolean), what = mixText(s.mix) || (flags.length ? "" : str(s.summary));
    return flags.concat(what).filter(Boolean).join(". ");
  }
  const row = (s) => F.ui.row({href: F.router.href("session", s.id) || null, id: "s-row-" + String(s.id || "").replace(/[^A-Za-z0-9_-]/g, ""), date: F.shortDate(s.date),
    title: F.titleOf(s) || "Session " + s.id, subHTML: `<span class="two-lines">${esc(subText(s))}</span>`, num: F.fmtScore(s.score)});

  let query = "";
  F.hot.keep("search", () => query || undefined, (v) => { query = str(v); const q = F.$("q"); if (q) { q.value = query; paint(); } });
  const wordsOf = (q) => q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  // what is searched: what the list has of a session and, once it is read, its whole text
  function hay(s){
    const k = kept[s.id], d = (k && k.doc) || {}, labels = {};
    if (k && k.hay) return k.hay;
    ((F.state.page && F.state.page.topics) || []).forEach(t => { labels[t.id] = t.label; });
    const topics = [].concat(s.topics || []);
    const topics_ = topics.map(t => labels[t] || F.nameOf(t));
    const text = [s.id, s.title, s.summary, s.date, F.fmtDate(s.date), F.longDate(s.date), [].concat(s.tags || []).join(" "), topics.join(" "), topics_.join(" "), d.transcript, d.closing, d.addendum].join(" ").toLowerCase();
    if (k) k.hay = text;
    return text;
  }
  function renderList(root){
    root.innerHTML = `<div class="finder"><input class="search" type="search" id="q" aria-label="Search your sessions" placeholder="Search titles, topics or text" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search">
      <p class="status" id="s-status" role="status"></p><ul class="list" id="s-list"></ul></div>`;
    F.$("q").value = query;
    F.$("q").addEventListener("input", () => { query = F.$("q").value; paint(); });
    paint();
  }
  function paint(){
    const list = F.$("s-list"), say = F.$("s-status"), sessions = F.state.sessions, words = wordsOf(query);
    if (!list) return;
    const hits = sessions.filter(s => { const h = words.length ? hay(s) : ""; return words.every(w => h.includes(w)); });
    list.innerHTML = hits.map(row).join("");
    let text = "";
    if (words.length) {
      const done = allRead();
      if (!done && !paint.failed && !all) loadAll().then(() => { paint.failed = !allRead(); paint(); paint.failed = false; });
      const n = capital(count(hits.length, "session"));
      text = done ? (hits.length ? n : "No session matches that search.")
        : all ? (hits.length ? n + " so far. Searching the text of the others." : "Searching the text of your sessions.")
          : hits.length ? n + ". Some sessions could not be read, so there may be more. Check the connection and search again."
            : "No session matches that search so far: some could not be read. Check the connection and search again.";
    }
    if (say.textContent !== text) say.textContent = text;
  }

  // ---- one session --------------------------------------------------------------------------------------------
  const opened = {};                                   // id → the parts that stand open, for the way back
  const cleanId = (id) => String(id).replace(/[^A-Za-z0-9-]/g, "");
  function meta(s){
    const t = [F.longDate(s.date)];
    if (typeof s.minutes === "number" && s.minutes > 0) t.push(s.minutes + (s.minutes === 1 ? " minute" : " minutes"));
    if (typeof s.score === "number") t.push(F.fmtScore(s.score) + " of\u00a05");
    return t.join(", ");
  }
  // the searched words, marked in HTML made here: in the text alone, never in a tag or an entity
  function marked(html, words){
    words = words.filter(w => w.length > 1);                                 // a letter alone would mark every line
    if (!words.length) return {html, n: 0};
    const re = new RegExp(words.map(w => esc(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).sort((a, b) => b.length - a.length).join("|"), "gi");
    let n = 0;
    const out = html.split(/(<[^>]*>|&(?:#\d+|#x[0-9a-f]+|[a-z]+);)/i).map((x, i) => i % 2 ? x : x.replace(re, (m) => { n++; return "<mark>" + m + "</mark>"; })).join("");
    return {html: out, n};
  }
  // The places in a long text one may want to go to: its highest headings, or the lines that name an item.
  const ITEM = /^(?:Q\d|Questions? \d|MCQ \d|Case\b|Stage \d|(?:The )?round summary|Remember\b|Further reading|Listening|Under the hood|Reflection)/i;
  function places(html, id){
    const bare = (h) => h.replace(/<[^>]*>/g, "").trim(), heads = [...html.matchAll(/<h[2-6] class="h(\d)">([\s\S]*?)<\/h[2-6]>/g)];
    const of = (n) => heads.filter(m => +m[1] <= n);
    const top = [1, 2, 3, 4].find(n => of(n).length > 1);
    let use = top ? of(top).map(m => ({at: m.index, tag: 3, text: bare(m[2])})) : [];
    if (use.length < 2) use = [...html.matchAll(/<p><strong>([\s\S]*?)<\/strong>/g)].map(m => ({at: m.index, tag: 2, text: bare(m[1])})).filter(x => ITEM.test(x.text));
    use = use.filter(x => x.text);
    if (use.length < 2) return {html, list: []};
    let out = "", from = 0;
    use.forEach((x, i) => { x.id = `${id}-p${i}`; out += html.slice(from, x.at) + html.slice(x.at, x.at + x.tag) .replace(/^<(\w+)$/, `<$1 id="${x.id}" tabindex="-1"`); from = x.at + x.tag; });
    return {html: out + html.slice(from), list: use.map(x => ({id: x.id, text: x.text.replace(/[\s.:]+$/, "")}))};
  }
  function partHTML(p, i, id, words, open){
    const base = `part-${i}`, m = marked(F.md(p.text || "*Nothing was written here.*", 3), words), long = p.text.length > 3500, pl = long ? places(m.html, base) : {html: m.html, list: []};
    const jumps = (m.n && long ? [`<li><button class="link quiet" type="button" data-to="mark">First place with the words you searched for</button></li>`] : [])
      .concat(pl.list.map(x => `<li><button class="link quiet" type="button" data-to="${x.id}">${x.text}</button></li>`));
    const note = [p.note, m.n ? "Has the words you searched for" : ""].filter(Boolean).map(capital).join(". ");
    return `<details class="part" id="${base}" data-part="${i}"${open ? " open" : ""}><summary><h3 class="h3">${esc(p.title)}</h3>${note ? `<span class="sub">${esc(note)}</span>` : ""}</summary>`
      + `${jumps.length ? `<ul class="jumps" aria-label="In this part">${jumps.join("")}</ul>` : ""}<div class="read">${pl.html}</div></details>`;
  }
  function about(s, d){
    const topics = [].concat(s.topics || []), known = (x) => typeof x === "string" && x, code = /^[A-Z]{2,}-\d+[a-z]?$/;
    const tags = [].concat(s.tags || []).filter(known).filter(t => !topics.includes(t) && !code.test(t)), rows = [["Session", s.id], ["Kind of case", s.format && capital(String(s.format))], ["Drill", s.drill],
      ["Topics", [...new Set(topics.filter(known).map(t => F.nameOf(t) || (code.test(t) ? "" : t)).filter(Boolean))].join(", ")], ["Tags", tags.map(t => t.replace(/-/g, " ")).join(", ")]].filter(([, v]) => v);
    return `<section class="sec" id="s-about"><h2 class="h2">About this session</h2>${remember(d).length && s.summary ? `<p class="lead">${esc(s.summary)}</p>` : ""}<dl class="kv">${rows.map(([k, v]) => `<div${String(v).length > 24 ? ' class="all"' : ""}><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></section>`;
  }
  const wordsSaid = () => `“${query.trim().replace(/\s+/g, " ")}”`;
  // The part that has most of the words searched for, opened, and its first mark in sight and in focus.
  function toFound(root, id){
    let best = null, most = 0;
    for (const d of root.querySelectorAll("details.part")) {
      const n = new Set([...d.querySelectorAll("mark")].map(m => m.textContent.toLowerCase())).size;
      if (n > most) { most = n; best = d; }
    }
    if (best) best.open = true;
    const m = (best || root).querySelector("mark"), at = m && (m.closest("p,li,td,th,h3,h4,h5,h6") || m);
    if (!at) return false;
    if (!at.hasAttribute("tabindex")) at.setAttribute("tabindex", "-1");
    at.focus({preventScroll: true}); m.scrollIntoView({block: "center"});
    return true;
  }
  function draw(root, id, s, r){
    const d = r.doc || {}, all = Object.assign({}, d, s), list = parts(d), keep = remember(d), points = scores(d), words = wordsOf(query), open = opened[id] || [];
    const url = F.safeHref(d.url || s.url);
    let body;
    if (r.broken) body = `<p class="lead" role="alert">This session's file is damaged and cannot be shown. Tell your assistant: it may be put back from a backup.</p>`;
    else if (!list.length) body = `<p class="lead">${url ? `This session's transcript is kept in a separate document: <a class="text-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">open the document</a>.` : "Only the summary of this session is stored."}</p>`;
    else if (list.length === 1 && list[0].kind === "record") body = `<section class="sec"><h2 class="h2">The full record</h2><div class="read">${marked(F.md(list[0].text, 2), words).html}</div></section>`;
    else body = `<section class="sec" id="s-record"><div class="sec-head"><h2 class="h2">The full record</h2><button class="link quiet small" type="button" id="s-all">Open all parts</button></div>
      <div class="parts">${list.map((p, i) => partHTML(p, i, id, words, open.includes(i))).join("")}</div></section>`;
    const found = /<mark>/.test(body);
    root.innerHTML = (found ? `<div class="actions"><button class="link" type="button" id="s-found">Go to ${esc(wordsSaid())} in this session</button></div>` : "") + (!keep.length && all.summary ? `<p class="lead" id="s-summary">${esc(all.summary)}</p>` : "")
      + (keep.length ? `<section class="sec" id="s-remember"><h2 class="h2">To remember</h2><ul class="keep">${keep.map(k => `<li>${F.md(k)}</li>`).join("")}</ul></section>` : "")
      + (points.length ? `<section class="sec" id="s-scores"><h2 class="h2">Scores</h2><ul class="list">${points.map(p => F.ui.row({title: p.label, sub: p.kind, num: F.fmtScore(p.score)})).join("")}</ul></section>` : "")
      + body + about(all, d);
    wire(root, id);
    // the blueprint is asked for only when a topic of this round has no name yet
    F.names([].concat(all.topics || [])).then(came => { const at = root.querySelector("#s-about"); if (came && at) at.outerHTML = about(all, d); });
    if (!found) return;
    root.querySelector("#s-found").addEventListener("click", () => toFound(root, id));
    const now = F.router.current;                                            // opened from the search, not on the way back
    if (now && now.name === "session" && now.arg === id && now.from === "home" && !now.back) toFound(root, id);
  }
  function wire(root, id){
    const all = [...root.querySelectorAll("details.part")], button = root.querySelector("#s-all");
    const paintAll = () => { if (button) button.textContent = all.every(d => d.open) ? "Close all parts" : "Open all parts"; };
    all.forEach(d => {
      d.addEventListener("toggle", () => { opened[id] = all.filter(x => x.open).map(x => +x.getAttribute("data-part")); paintAll(); });
      // closed from deep inside: its heading comes back into view, not whatever stood below
      d.querySelector("summary").addEventListener("click", () => { if (d.open) setTimeout(() => { if (d.getBoundingClientRect().top < 0) d.scrollIntoView({block: "start"}); }, 0); });
    });
    if (button) button.addEventListener("click", () => { const open = !all.every(d => d.open); all.forEach(d => { d.open = open; }); });
    paintAll();
    root.addEventListener("click", (e) => {
      const b = e.target.closest ? e.target.closest("[data-to]") : null;
      if (!b) return;
      const to = b.getAttribute("data-to") === "mark" ? b.closest("details").querySelector("mark") : F.$(b.getAttribute("data-to"));
      if (!to) return;
      if (!to.hasAttribute("tabindex")) to.setAttribute("tabindex", "-1");
      to.focus({preventScroll: true}); to.scrollIntoView({block: "start"});
    });
  }

  F.view("session", {
    title: (id) => { const s = F.state.sessions.find(x => cleanId(x.id) === id); return F.titleOf(s, s && kept[s.id] && kept[s.id].doc) || "Session"; },
    show(id, root){
      const listed = F.state.sessions.find(x => cleanId(x.id) === id), s = listed || {id};
      root.innerHTML = `<div class="col"><div class="top"><a class="link quiet" id="back" href="#" data-back>All sessions</a><h1 class="h1">${esc(F.titleOf(s, kept[s.id] && kept[s.id].doc) || "Session " + s.id)}</h1>${s.date ? `<p class="meta" id="s-meta">${esc(meta(s))}</p>` : ""}</div>
        <div class="col" id="s-detail"></div></div>`;
      const box = root.querySelector("#s-detail");                          // this opening's own: a slower one before it draws into its own
      return F.ui.load(box, {say: "Opening the session", title: "This session could not be read.", text: "Check the connection and try again.",
        run: async (anew) => { const r = await load(s.id, anew); if (r.failed) throw new Error("not read"); return r; },
        draw: (r) => {
          if (!listed && r.missing) { box.innerHTML = `<p class="lead">There is no session with this number on your page.</p>`; return; }
          const h = root.querySelector("h1"), full = F.titleOf(s.title ? s : r.doc, r.doc);
          if (box.isConnected && full && h.textContent !== full) { h.textContent = full; F.router.title(); }
          draw(box, id, s, r);
        }});
    },
  });

  F.sessions = {renderList, load, loadAll, allRead, parts, remember, scores};
})();
