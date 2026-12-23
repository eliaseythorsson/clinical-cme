// SPDX-License-Identifier: MIT
// The blueprint: all areas and the search (#blueprint), one area (#area-<ID>), and the original of a past
// misconception (#origin-<id>). It says what is covered, the results of what was tested, and what the learner
// once had wrong; never whether a gap is open, what comes next, or when something was tested.
//
//   1 Cutting one item out of a session document   Folio.cutItem(transcript, "Q2" | "case")
//   2 What is read                                 data/blueprint.json with the page file's topics and misconceptions
//   3 Parts                                        a topic, a sub-topic, a note, a quiz request
//   4 #blueprint   5 #area-<ID>   6 #origin-<id>
(function(){
  "use strict";
  const F = window.Folio, S = F.state, esc = F.esc;

  // ---- 1 cutting one item out of a session document ------------------------------------------------------------
  // The log is one Markdown text under its own `### ` headings (references/session_log.md §2). Inside them the
  // items are marked by "Q2" or "Question 2" at the start of a line, in as many ways as there were versions of
  // the skill, and the learner's answers in whatever way they typed them. So a cut is made only where the marks
  // run 1, 2, … to the last question, each once; anything else is told as not certain and is never guessed.
  const OWN = [
    ["questions", /^questions( —|:)? \(?as presented/], ["a_questions", /^your answers — (the )?(short )?questions/],
    ["fb_questions", /^feedback — (the )?(short )?questions \(as sent/], ["case", /^(the )?case( —|:)? \(?as presented/],
    ["a_case", /^your answers — (the )?case/], ["stage2", /^stage 2( —|:)? \(?as presented/], ["a_final", /^your final answers/],
    ["feedback", /^feedback \(as sent/], ["other", /^(notes$|reflection \(verbatim|discussion \(verbatim|grade changes$|coded analysis|errata$)/],
  ];
  const headingName = (line) => line.slice(4).trim().toLowerCase().replace(/\s*[—–-]\s*|\s+/g, m => m.trim() ? " — " : " ");
  // [{key, head: line number, from, to}] of the text's own sections, in their order
  function sectionsOf(lines){
    const out = [];
    lines.forEach((line, i) => {
      if (!line.startsWith("### ")) return;
      const name = headingName(line), own = OWN.find(([, rx]) => rx.test(name));
      if (!own) return;
      if (out.length) out[out.length - 1].to = i;
      out.push({key: own[0], head: i, from: i + 1, to: lines.length});
    });
    return out;
  }
  const MARK = /^\s{0,3}(?:>\s*)?(#{1,6}\s+)?(?:[-*•]\s+)?(?:\|\s*)?(\*\*|__)?\s*(?:[A-Z]\d?\.\s+)?(?:Q|Question)\s?(\d{1,2})(?!\d)(.*)$/i;
  // "Q2 and Q4: …", "Q1–3", "Q2's": a sentence about questions, not the start of one
  const ABOUT = /^\s*(?:and\b|&|\+|\/\s*Q?\d|,?\s*(?:and\s+)?(?:Q|Question)\s?\d|[–-]\s?\d+\b(?![./]\d)|[—–-]\s*Q\s?\d|['’]s\b)/i;
  function marksIn(lines, from, to){
    const out = [];
    for (let i = from; i < to; i++) {
      const m = MARK.exec(lines[i]);
      if (m && !ABOUT.test(m[4])) out.push({n: +m[3], at: i, level: m[1] ? m[1].trim().length : 0, strong: !!(m[1] || m[2]), rest: m[4]});
    }
    return out;
  }
  const isRun = (marks) => marks.length > 0 && marks.every((m, i) => m.n === i + 1);
  const textOf = (lines, from, to) => lines.slice(from, to).join("\n").replace(/^(?:[ \t]*\n)+/, "").replace(/(?:\n?[ \t]*(?:-{3,}|\*{3,}|_{3,})?[ \t]*)+$/, "").replace(/\s+$/, "");
  const isRule = (line) => /^\s{0,3}(-{3,}|\*{3,}|_{3,})\s*$/.test(line), isHead = (line) => { const m = /^(#{1,6})\s/.exec(line); return m ? m[1].length : 0; };
  // the text of a block without a first line that only says which question it is
  function unmarked(text){
    const at = text.indexOf("\n"), first = at < 0 ? text : text.slice(0, at), m = MARK.exec(first);
    if (!m) return text;
    const rest = m[4].replace(/^\s*(?:[.:)]\s*)?(?:\*\*|__)?\s*(?:[.:)]\s*)?/, "");
    if (!/[\p{L}\p{N}]/u.test(rest.replace(/\(?\b(focused( question)?|MCQ|multiple.choice( question)?)\b\)?/ig, ""))) return at < 0 ? "" : text.slice(at + 1).trim();
    // "**Q1.** A woman …": the number goes. A line with more to say in the same bold ("**Q1 — 2.5 of 5**") stays whole
    return (m[2] && !/^\s*[.:)]?\s*(?:\*\*|__)/.test(m[4])) || m[1] || !/^\s*[.:)*_]/.test(m[4]) ? text : (rest + (at < 0 ? "" : text.slice(at))).trim();
  }
  // what follows the last item and is about the whole round
  const bare = (line) => line.replace(/^\s{0,3}(?:#{1,6}\s+)?(?:[-*•]\s+)?(?:\*\*|__)?\s*(?:[A-Z]\d?\.\s+)?/, "");
  const TAIL = /^(?:(?:the )?(?:whole )?(?:round|gap)(?: summary)?\s*(?:[:—–-]\s*)?(?:gap )?summary\b|the whole round\b|coding\b\s*(?:\*\*)?\s*[.:]|coding\s*(?:\*\*)?\s*$|further reading\b|reading\s*(?:\*\*)?\s*(?:\(|$)|listening\b\s*(?:\*\*)?\s*(?:[(:]|$)|under the hood\b|(?:\S+ )?reflection\b\s*(?:\*\*)?\s*(?:[(:]|$))/i;
  const isTail = (line) => (isHead(line) || /^\s{0,3}(\*\*|__)/.test(line)) && TAIL.test(bare(line));
  const SCORE = /^(?:the )?(?:running )?score(?: so far)?\b\s*(?:\*\*)?\s*:|^so far\b/i;
  const isCase = (line) => (isHead(line) || /^\s{0,3}(\*\*|__)/.test(line)) && /^(?:feedback\s*[:—–-]\s*)?(?:the )?case\b/i.test(bare(line));

  // The items of a section as it was sent: [{n, from, to}], the fullest run of marks from 1 to `last` (null: as far
  // as they go), or null. `ends`: more lines that end the last item.
  function itemsIn(lines, sec, last, ends){
    const all = marksIn(lines, sec.from, sec.to);
    for (const marks of [all, all.filter(m => m.strong)]) {
      const runs = [];
      marks.forEach((m, i) => { if (m.n === 1) { const run = [m]; for (let j = i + 1; j < marks.length && marks[j].n === run.length + 1; j++) run.push(marks[j]); runs.push(run); } });
      let best = null;
      for (const run of runs) {
        if (last && run.length !== last) continue;
        const after = marks.find(m => m.at > run[run.length - 1].at), blocks = run.map((m, i) => ({n: m.n, from: m.at, to: i + 1 < run.length ? run[i + 1].at : endOf(lines, m, after ? after.at : sec.to, run, ends)}));
        // headings that only lead over to the next item are not of this one
        blocks.forEach(b => { while (b.to > b.from + 1 && (!lines[b.to - 1].trim() || isHead(lines[b.to - 1]) || isRule(lines[b.to - 1]))) b.to--; });
        const sizes = blocks.map(b => textOf(lines, b.from, b.to).length), size = sizes.reduce((x, y) => x + y, 0), others = sizes.slice(0, -1);
        // a list of what each question was, with everything after it caught in its last line, is no feedback
        if (others.length && sizes[others.length] > 4 * Math.max(...others) && blocks.slice(0, -1).every(b => !/\n\s*\n/.test(textOf(lines, b.from, b.to)))) continue;
        if (!best || size > best.size) best = {blocks, size, marks: run};
      }
      if (best) return best;
    }
    return null;
  }
  function endOf(lines, m, to, run, ends){
    // items kept apart by a rule: the last one ends at the next rule too
    const ruled = run.length > 1 && run.slice(1).every((x, i) => { let k = x.at - 1; while (k > run[i].at && (!lines[k].trim() || isHead(lines[k]))) k--; return isRule(lines[k]) && !lines.slice(run[i].at, k).some(isRule); });
    for (let i = m.at + 1; i < to; i++) {
      if (ruled && isRule(lines[i])) return i;
      if (m.level && isHead(lines[i]) && isHead(lines[i]) <= m.level) return i;
      if (isTail(lines[i]) || SCORE.test(bare(lines[i])) || (ends && ends(lines[i]))) return i;
    }
    return to;
  }
  // The learner's own marks, typed or dictated: "Q2:", "MCQ1 b", "For question two, I …"; then, where no answer is
  // named so, "2)", "2.", "2b" and "2 I would …". The first answer often has none. → the text of answer n, or null
  const NUMBERS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
  const SAID = /^\s{0,3}(?:(?:so|and|ok|okay|now|then|for|in|on|to|the|this|as)[\s,]+){0,3}(?:mcq|question|q)\s?(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b(.*)$/i;
  const COUNTED = [/^\s{0,3}(?:\*\*)?(\d{1,2})(?:\s?[.):](?!\d)|(?=[a-f]\b))/i, /^\s{0,3}(?:\*\*)?(\d{1,2})(?:\s?[.):](?!\d)|(?=[a-f]\b)|\s+(?=\p{L})|\s*$)/iu];
  function answerOf(lines, sec, n, count){
    const whole = textOf(lines, sec.from, sec.to);
    if (count === 1) return unmarked(whole);
    const marks = (rx, num) => { const out = []; for (let i = sec.from; i < sec.to; i++) { const m = rx.exec(lines[i]), k = m ? num(m) : 0; if (k >= 1 && k <= count) out.push({n: k, at: i, lead: m[0]}); } return out; };
    const named = marksIn(lines, sec.from, sec.to), said = marks(SAID, m => ABOUT.test(m[2]) ? 0 : +m[1] || NUMBERS.indexOf(m[1].toLowerCase()) + 1).filter(m => !named.some(x => x.at === m.at));
    const both = named.concat(said).sort((x, y) => x.at - y.at);
    const plain = COUNTED.map(rx => marks(rx, m => +m[1]).filter(m => !both.some(x => x.at === m.at)));
    // Named answers may hold numbered lists of their own. Only where the first line names question 1 can a bare 2 below
    // be the next answer: a list would begin at 1.
    const mixed = both.length ? plain.map(l => both.concat(l).sort((x, y) => x.at - y.at)) : [];
    for (const all of both.length ? [named, both, ...mixed] : plain) {
      const set = all.map(m => m.n), before = all.length ? textOf(lines, sec.from, all[0].at) : "";
      if (!set.length || new Set(set).size !== set.length || (all !== named && !isUp(set))) continue;
      const missing = Array.from({length: count}, (_, i) => i + 1).filter(k => !set.includes(k));
      const first = missing.length === 1 && missing[0] === 1 && !!before && isUp(set);
      if (!first && (missing.length || before)) continue;
      if (first && n === 1) return before;
      const k = all.findIndex(m => m.n === n), text = textOf(lines, all[k].at, k + 1 < all.length ? all[k + 1].at : sec.to);
      return plain.some(l => l.includes(all[k])) ? text.slice(all[k].lead.length).replace(/^\*\*/, "").trim() : said.includes(all[k]) ? text : unmarked(text);
    }
    return null;
  }
  const isUp = (list) => list.every((x, i) => !i || x > list[i - 1]);
  const told = (t) => !!t && !/^none\.?$/i.test(t);

  // → {cut: true, kind: "focused" | "mcq" | "question" | "case", parts: [{is, text, together?}], from: heading of the feedback}
  // or {cut: false, why, before, after}: the whole text, parted where the item (or what is nearest to it) begins.
  function cutItem(transcript, item){
    const lines = String(transcript || "").replace(/\r\n?/g, "\n").split("\n"), secs = sectionsOf(lines);
    const q = /^Q(\d{1,2})$/i.exec(String(item || "")), n = q ? +q[1] : 0, isIt = String(item || "").toLowerCase() === "case";
    const get = (key) => { const all = secs.filter(s => s.key === key); return all.length === 1 ? all[0] : null; };
    let place = null;
    const whole = (why) => {
      const at = place !== null ? place : 0;
      return {cut: false, why, before: lines.slice(0, at).join("\n").trim(), after: lines.slice(at).join("\n").trim()};
    };
    if (!lines.join("").trim()) return whole("empty");
    if (!n && !isIt) return whole("no such item");
    const fb = get("feedback");
    if (n) {
      const asked = get("questions"), own = get("fb_questions"), back = own || fb;
      if (asked) place = asked.head; else if (back) place = back.head;
      if (!asked || !back) return whole("a section is missing");
      const qs = itemsIn(lines, asked, null);
      if (!qs || marksIn(lines, asked.from, asked.to).filter(m => m.strong || !qs.marks.some(x => x.strong)).length !== qs.marks.length) return whole("the questions are not marked one by one");
      if (n > qs.blocks.length) return whole("fewer questions than that");
      place = qs.blocks[n - 1].from;
      const fbs = itemsIn(lines, back, qs.blocks.length, own ? null : isCase);
      if (!fbs) return whole("the feedback is not marked question by question");
      // the fullest run is the feedback itself, not the list of what each question was
      const stop = own ? back.to : lines.findIndex((l, i) => i > fbs.marks[0].at && i < back.to && (isCase(l) || isTail(l)));
      const all = textOf(lines, back.from, stop < 0 ? back.to : stop).length;
      if (fbs.size < all / 2) return whole("the feedback is not marked question by question");
      const b = qs.blocks[n - 1], f = fbs.blocks[n - 1], says = textOf(lines, f.from, f.to), stem = unmarked(textOf(lines, b.from, b.to));
      if (!stem || !unmarked(says)) return whole("a part is empty");
      const ans = get("a_questions"), mine = ans ? answerOf(lines, ans, n, qs.blocks.length) : null, together = ans ? textOf(lines, ans.from, ans.to) : "";
      const parts = [{is: "question", text: stem}];
      if (mine) parts.push({is: "answer", text: mine}); else if (told(together)) parts.push({is: "answer", text: together, together: true});
      parts.push({is: "feedback", text: unmarked(says)});
      const kind = /focused/i.test(qs.marks[n - 1].rest) ? "focused" : /^\s*(?:[-*]\s+)?(?:\*\*)?\(?[A-E][.)]/m.test(stem) ? "mcq" : "question";
      return {cut: true, kind, parts};
    }
    const c = get("case");
    if (c) place = c.head; else if (fb) place = fb.head;
    if (!c || !fb) return whole("a section is missing");
    const stem = textOf(lines, c.from, c.to);
    if (!told(stem)) return whole("a part is empty");
    // Its feedback begins at "Case", where it has such a line, and ends where what is said of the whole round begins. A
    // first such line with one paragraph only says what the case was.
    const own = !!get("fb_questions") || !get("questions"), asks = own ? null : itemsIn(lines, fb, null, isCase);
    const starts = [], after = asks ? asks.marks[asks.marks.length - 1].at : fb.from - 1, oneOnly = (x, y) => !/\n\s*\n/.test(textOf(lines, x, y));
    for (let i = after + 1; i < fb.to; i++) { if (isTail(lines[i])) break; if (isCase(lines[i])) starts.push(i); }
    const lead = starts.length ? textOf(lines, fb.from, starts[0]).length : 0;
    if (starts.length > 1 && !isHead(lines[starts[0]]) && oneOnly(starts[0], starts[1])) starts.shift();
    let from = starts.length ? starts[0] : null;
    const tailAfter = (at) => { for (let i = at + 1; i < fb.to; i++) if (isTail(lines[i])) return i; return fb.to; };
    // where the whole message is the case's, more than a short lead before that line is feedback too, and stays
    if (own) { if (from === null || lead > textOf(lines, fb.from, tailAfter(fb.from - 1)).length / 4) from = fb.from; }
    else if (from === null) return whole("the feedback on the case has no heading");
    const says = textOf(lines, from, tailAfter(from));
    if (!told(says)) return whole("a part is empty");
    const parts = [{is: "case", text: stem}];
    const add = (key, is) => { const s = get(key), t = s ? textOf(lines, s.from, s.to) : ""; if (told(t)) parts.push({is, text: t}); };
    add("a_case", "answer"); add("stage2", "stage2"); add("a_final", "answer");
    parts.push({is: "feedback", text: says});
    return {cut: true, kind: "case", parts};
  }
  F.cutItem = cutItem;

  // ---- 2 what is read ---------------------------------------------------------------------------------------------
  const WRONG = "Something here you once had wrong", KEY = "A dot marks something you once had wrong.", SOURCE = "Where the note comes from";
  const list = (x) => Array.isArray(x) ? x.filter(e => e && typeof e === "object") : [], str = (x) => typeof x === "string" ? x : x === null || x === undefined ? "" : String(x);
  const tag = (id) => str(id).replace(/[^A-Za-z0-9-]/g, "_");
  // "Haematology & Oncology" → "Haematology and oncology"; ICU and ENT stay
  const sentence = (name) => str(name).replace(/\s*&\s*/g, " and ").replace(/(\p{L})'(?=\p{L})/gu, "$1’").replace(/(\s)([A-Z])(?=[a-z’']+(?:[\s,]|$))/g, (m, s, c) => s + c.toLowerCase());
  // for a search: no accents, one spelling for British and American ("haem", "hem")
  const fold = (s) => str(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/æ|œ|ae|oe/g, "e").replace(/[’']/g, "'");

  const open = new Set();                  // what stands open, by the id of its row
  let filter = "all", query = "", from = "", land = "";      // `land`: the row to bring into view
  F.on("page", () => { S.blueprint = null; });
  F.on("route", (r) => { if (r.name === "blueprint" || r.name === "area") from = r.name; });
  F.hot.keep("blueprint", () => ({open: [...open], filter, query}), (v) => {
    list([v]).forEach(() => { (Array.isArray(v.open) ? v.open : []).forEach(k => open.add(str(k))); filter = str(v.filter) || "all"; query = str(v.query); });
    const at = F.router.current;
    if (at && (at.name === "blueprint" || at.name === "area") && S.blueprint) F.router.again();
  });

  const read = async () => S.blueprint || (S.blueprint = check(await F.files.json("data/blueprint.json")));
  function check(doc){ if (!doc || !Array.isArray(doc.areas)) throw Object.assign(new Error("data/blueprint.json holds no areas"), {damaged: true}); return doc; }
  // The blueprint with the learner's results and notes put to it
  function joined(doc){
    const page = S.page || {}, tested = Object.create(null), subTested = Object.create(null), notes = Object.create(null);
    list(page.topics).forEach(t => { tested[t.id] = t; list(t.subtopics).forEach(s => { subTested[s.id] = s; }); });
    list(page.misconceptions).filter(m => m.id && m.topic && m.had && m.right && F.router.href("origin", m.id)).forEach(m => { (notes[m.topic] = notes[m.topic] || []).push(m); });
    const bp = {areas: [], topics: 0, subs: 0, points: 0, tested: 0, dots: 0};
    list(doc.areas).forEach(a => {
      const area = {id: str(a.id), full: str(a.name) || str(a.id), name: sentence(a.name) || str(a.id), topics: []};
      list(a.topics).forEach(t => {
        const mine = notes[t.id] || [], known = new Set(list(t.subtopics).map(s => s.id)), was = tested[t.id];
        const topic = {id: str(t.id), name: str(t.label) || str(t.id), area, was: was || null, score: was && typeof was.mastery === "number" ? was.mastery : null,
          any: mine.length > 0, notes: mine.filter(m => !m.subtopic || !known.has(m.subtopic)), subs: []};
        list(t.subtopics).forEach(s => topic.subs.push({id: str(s.id), name: str(s.label) || str(s.id), topic, points: (Array.isArray(s.points) ? s.points : []).map(str).filter(Boolean),
          was: subTested[s.id] || null, notes: mine.filter(m => m.subtopic === s.id)}));
        area.topics.push(topic);
        bp.topics++; bp.subs += topic.subs.length; bp.points += topic.subs.reduce((n, s) => n + s.points.length, 0); if (topic.was) bp.tested++; if (topic.any) bp.dots++;
      });
      bp.areas.push(area);
    });
    return bp;
  }
  // not there (a store from before this view), or nothing in it
  const absent = async () => { try { return joined(await read()); } catch (e) { if (e && e.absent) return null; throw e; } };
  const nothing = () => `<div class="top"><h1 class="h1">Blueprint</h1><p class="lead">${S.page ? "The list of what your rounds cover is not here yet. It comes with the next round you save."
    : "What your rounds cover is shown here once you have set up."}</p><a class="link" href="#">Back to sessions</a></div>`;
  const FAIL = {say: "Opening the blueprint", h: true, title: "The blueprint could not be read."};

  // ---- 3 parts ------------------------------------------------------------------------------------------------------
  const dot = (yes) => yes ? " " + F.ui.dot(WRONG) : "";
  const many = (n, one, more) => n.toLocaleString("en-GB") + " " + (n === 1 ? one : more || one + "s");
  // What the skill takes as a round asked for by name, for this one time (references/requests.md §3)
  // A blueprint may be somebody else's, and the request is sent as the learner's own words: it holds nothing but the id
  // and the name, the name as one short line without marks that could end it or hide something in it.
  const NAME_MAX = 120;
  const plainName = (name) => [...str(name).replace(/[\p{C}\p{Z}\s]+/gu, " ").replace(/(\p{L})['’](?=\p{L})/gu, "$1\u0000").replace(/["'`´«»‹›\u2018-\u201f\u2032-\u2037\u275b-\u2760\u300c-\u300f\u301d-\u301f\uff02\uff07\uff40]/g, "")
    .replace(/\u0000/g, "’").replace(/ {2,}/g, " ").trim()].slice(0, NAME_MAX).join("").trim();
  const request = (what, id, name) => /^[A-Za-z0-9_-]{1,40}$/.test(id) ? `Quiz me: a CME round ${what}: ${id}${plainName(name) ? ` “${plainName(name)}”` : ""}.` : "";
  const ask = {
    area: (a) => request("in one area, for this round only", a.id, a.full),
    topic: (t) => request("on one topic that I name", t.id, t.name),
    sub: (s) => request("on one sub-topic that I name", s.id, s.name),
  };
  // a decision; the guideline it is checked against, where the file names it at the end in brackets, on a line of its own
  const pointHTML = (p) => { const m = /^(.*\S)\s*\[([^\[\]]+)\]\s*$/s.exec(p); return m ? `${esc(m[1])}<small>${esc(m[2])}</small>` : esc(p); };
  const quiz = (text, label) => text ? F.ui.chat(text, {label}) : "";
  const noteHTML = (m, scope) => `<a class="note" id="${scope}-${tag(m.id)}" href="${esc(F.router.href("origin", m.id))}"><span><span class="note-was">${esc(m.had)}</span> ${esc(m.right)}</span><span class="link">Read the ${m.item === "case" ? "case" : "question"} and feedback</span></a>`;
  const notesHTML = (notes, scope) => notes.length ? `<div class="bp-notes">${notes.map(m => noteHTML(m, scope)).join("")}</div>` : "";
  const rowOf = (t, s) => "bp-" + tag(t.id) + (s ? "-" + tag(s.id) : "");      // a topic's or a sub-topic's row in its area
  // a row that opens what lies under it; the panel is filled when it is opened first
  const rowAttrs = (id) => `type="button" id="${id}" data-bp="${id}" aria-expanded="${open.has(id)}" aria-controls="${id}-in"`;
  const panels = Object.create(null);
  function panel(id, make){ panels[id] = make; return `<div class="bp-in" id="${id}-in"${open.has(id) ? "" : " hidden"}>${open.has(id) ? make() : ""}</div>`; }

  function subHTML(s, scope, o){
    const id = scope + "-" + tag(s.id), x = o || {}, t = s.topic, score = s.was && typeof s.was.mastery === "number" ? F.fmtScore(s.was.mastery) + "\u00a0of\u00a05" : s.was ? "Tested" : "";
    const right = score || (t.was && list(t.was.subtopics).length ? "Not yet tested" : many(s.points.length, "decision"));
    const inside = () => notesHTML(s.notes, id) + `<div class="bp-body">` + (s.points.length ? `<ul class="points">${s.points.map(p => `<li>${pointHTML(p)}</li>`).join("")}</ul>` : `<p class="soft small">No decisions are listed here yet.</p>`)
      + quiz(ask.sub(s), "Quiz me on this sub-topic") + (x.go || "") + "</div>";
    return `<li class="bp-sub${s.notes.length ? " noted" : ""}"><button class="area-row sub-row" ${rowAttrs(id)}><span class="bp-name"><span class="title">${esc(s.name)}${dot(s.notes.length)}</span>${x.sub ? ` <span class="sub">${x.sub}</span>` : ""}</span> <span class="right">${esc(right)}</span></button>${panel(id, inside)}</li>`;
  }
  function topicHTML(t, scope, o){
    const id = scope + "-" + tag(t.id), x = o || {}, done = t.was ? list(t.was.subtopics).filter(s => t.subs.some(k => k.id === s.id)).length : 0;
    const sub = x.sub || (t.was ? t.was.times > 0 ? "Tested " + (t.was.times === 1 ? "once" : many(+t.was.times, "time")) : done ? `${done} of ${many(t.subs.length, "sub-topic")} tested` : "Tested" : x.fresh ? many(t.subs.length, "sub-topic") : "Not yet tested");
    const inside = () => `<div class="subs">${t.notes.length ? `<div class="bp-of-topic">${notesHTML(t.notes, id)}</div>` : ""}`
      + (t.subs.length ? `<ul class="bp-list">${t.subs.map(s => subHTML(s, id)).join("")}</ul>` : `<p class="soft small">No sub-topics are listed here yet.</p>`) + quiz(ask.topic(t), "Quiz me on this topic") + (x.go || "") + "</div>";
    return `<li><button class="row topic" ${rowAttrs(id)}><span class="body"><span class="title">${esc(t.name)}${dot(t.any)}</span> <span class="sub">${esc(sub)}</span></span>`
      + (t.score === null ? "" : ` <span class="num">${esc(F.fmtScore(t.score))}<span class="sr"> of 5</span></span>`) + `</button>${panel(id, inside)}</li>`;
  }
  // one listener for each root: a row opens and closes, a filter is chosen
  function wire(root, redraw){
    if (root._bp) { root._bp = redraw; return; }
    root._bp = redraw;
    root.addEventListener("click", (e) => {
      const b = e.target.closest ? e.target.closest("[data-bp],[data-show]") : null;
      if (!b) return;
      const id = b.getAttribute("data-bp"), show = b.getAttribute("data-show");
      if (show) { filter = show; root.querySelectorAll("[data-show]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); root._bp(); return; }
      const on = !open.has(id), box = F.$(id + "-in");
      if (on) open.add(id); else open.delete(id);
      b.setAttribute("aria-expanded", String(on));
      if (on) box.innerHTML = panels[id]();
      box.hidden = !on;
    });
  }
  const FILTERS = [["all", "All"], ["tested", "Tested"], ["fresh", "Not tested"], ["past", "Past misconceptions"]];
  const passes = (t) => filter === "all" || (filter === "tested" ? !!t.was : filter === "fresh" ? !t.was : t.any);
  const NONE = {tested: "Nothing here has been tested yet.", fresh: "Every topic here has been tested.", past: "Nothing here is marked."};
  function filters(bp){
    if (!bp.tested && !bp.dots) { filter = "all"; return ""; }
    if (filter === "past" && !bp.dots || !FILTERS.some(([k]) => k === filter)) filter = "all";
    return `<div class="filters" role="group" aria-label="Show">${FILTERS.filter(([k]) => k !== "past" || bp.dots).map(([k, name]) => `<button type="button" data-show="${k}" aria-pressed="${filter === k}">${name}</button>`).join("")}</div>`;
  }

  // ---- 4 all areas, and the search -------------------------------------------------------------------------------------
  function field(){
    const who = S.page && S.page.who, s = who ? str(who.specialty).trim() : "";
    return !s || /hospital|internal|internist/i.test(s) ? "Hospital medicine" : s.length > 40 ? "Your blueprint" : F.capital(s);
  }
  const areaRow = (a, fresh) => {
    const n = a.topics.length, done = a.topics.filter(t => t.was).length, href = F.router.href("area", a.id);
    return `<li><${href ? "a" : "div"} class="area-row" id="bp-area-${tag(a.id)}"${href ? ` href="${href}"` : ""}><span class="title">${esc(a.name)}${dot(a.topics.some(t => t.any))}</span> <span class="right">${!n ? "No topics yet" : fresh ? many(n, "topic") : `${done} of ${n}<span class="bp-word"> tested</span>`}</span></${href ? "a" : "div"}></li>`;
  };
  function drawIndex(root, bp){
    if (!bp) { root.innerHTML = nothing(); return; }
    const n = bp.areas.length, fresh = !bp.tested && !bp.dots;
    root.innerHTML = `<div class="col bp"><div class="top"><h1 class="h1">${esc(field())}, in ${F.count(n, "area")}.</h1>
      <p class="lead">${fresh ? "Open an area for its topics, then the decisions each one tests. Your results appear beside them as rounds test them."
        : `${bp.tested.toLocaleString("en-GB")} of ${many(bp.topics, "topic")} tested.${bp.dots ? " " + KEY : ""}`}</p>
      <label class="sr" for="bp-search">Search areas, topics, sub-topics and decisions</label>
      <input class="search" id="bp-search" type="search" placeholder="Search areas, topics and decisions" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search">
      <div id="bp-filters">${filters(bp)}</div></div><div class="col" id="bp-list"></div></div>`;
    const box = F.$("bp-search"), out = F.$("bp-list");
    const draw = () => {
      const q = query.trim(), found = q.length > 1;
      F.$("bp-filters").hidden = found;
      if (found) { drawFound(out, bp, q, fresh); return; }
      const some = bp.areas.filter(a => filter === "all" || a.topics.some(passes)), half = Math.ceil(some.length / 2), col = (l) => l.length ? `<ul class="list">${l.map(a => areaRow(a, fresh)).join("")}</ul>` : "";
      out.innerHTML = (some.length ? `<div class="two">${col(some.slice(0, half))}${col(some.slice(half))}</div>` : `<p class="empty">${bp.areas.length ? NONE[filter] : "No areas are listed yet."}</p>`)
        + (bp.subs || bp.points ? `<p class="soft small">${many(bp.subs, "sub-topic")} and ${many(bp.points, "decision point")} in all.</p>` : "");
    };
    box.value = query;
    let speak;
    box.addEventListener("input", () => {
      query = box.value; draw();
      clearTimeout(speak);
      if (query.trim().length > 1) speak = setTimeout(() => { const p = F.$("bp-found"); if (p) F.say(p.textContent); }, 700);
    });
    box.addEventListener("keydown", (e) => { if (e.key === "Enter") box.blur(); });      // the phone's keyboard makes room
    out.onclick = (e) => {
      const at = e.target.closest ? e.target.closest("#bp-clear,[data-land]") : null;
      if (!at) return;
      if (at.id === "bp-clear") { query = box.value = ""; draw(); box.focus(); return; }
      land = at.getAttribute("data-land"); open.add(land); open.add(at.getAttribute("data-topic")); filter = "all";      // the area opens with this row open and in view
    };
    wire(root, draw);
    draw();
  }
  const MOST = 60;
  // Every word must be in the row's own text; or some of them there and the rest in what it stands under.
  function find(bp, q){
    const words = fold(q).split(/\s+/).filter(Boolean), rank = (own, path) => { const a = fold(own); if (words.every(w => a.includes(w))) return 2; const b = a + " " + fold(path); return words.some(w => a.includes(w)) && words.every(w => b.includes(w)) ? 1 : 0; };
    const is = (id) => fold(id) === fold(q).trim(), hits = {areas: [], topics: [], subs: []}, add = (to, r, x) => { if (r) to.push(Object.assign({r}, x)); };
    bp.areas.forEach(a => {
      add(hits.areas, is(a.id) ? 3 : rank(a.full + " " + a.name, ""), {a});
      a.topics.forEach(t => {
        add(hits.topics, is(t.id) ? 3 : rank(t.name, a.full), {t});
        t.subs.forEach(s => {
          const points = s.points.map(p => [rank(p, s.name + " " + t.name), p]).filter(([r]) => r), best = Math.max(0, ...points.map(([r]) => r));
          add(hits.subs, Math.max(is(s.id) ? 3 : rank(s.name, t.name), best), {s, points: points.filter(([r]) => r === best).map(([, p]) => p)});
        });
      });
    });
    Object.values(hits).forEach(l => l.sort((x, y) => y.r - x.r));        // stable: else the blueprint's order
    return hits;
  }
  function drawFound(out, bp, q, fresh){
    const h = find(bp, q), n = h.areas.length + h.topics.length + h.subs.length;
    const go = (t, s) => { const href = F.router.href("area", t.area.id); return href ? `<div class="actions"><a class="link quiet" href="${href}" data-topic="${rowOf(t)}" data-land="${rowOf(t, s)}">See it in ${esc(t.area.name)}</a></div>` : ""; };
    const part = (title, l, row, cls) => l.length ? `<section class="sec"><h2 class="h3">${title}</h2><ul class="${cls || "list"}">${l.slice(0, MOST).map(row).join("")}</ul>${l.length > MOST ? `<p class="soft small">These are the first ${MOST} of ${l.length.toLocaleString("en-GB")}. Another word makes the list shorter.</p>` : ""}</section>` : "";
    out.innerHTML = `<div class="line"><span id="bp-found">${n ? F.capital(F.count(n, "result")) : "Nothing"} for “${esc(q)}”.</span><button class="link" type="button" id="bp-clear">Show all areas</button></div>`
      + part("Areas", h.areas, x => areaRow(x.a, fresh))
      + part("Topics", h.topics, x => topicHTML(x.t, "find", {sub: x.t.area.name, go: go(x.t)}))
      + part("Sub-topics and decisions", h.subs, x => subHTML(x.s, "find", {sub: esc(x.s.topic.name) + x.points.slice(0, 3).map(p => `<span class="bp-hit">${esc(p.replace(/\s*\[[^\[\]]+\]\s*$/, ""))}</span>`).join(""), go: go(x.s.topic, x.s)}), "list bp-list");
  }
  F.view("blueprint", {title: "Blueprint", show: (arg, root) => F.ui.load(root, Object.assign({run: absent, draw: (bp) => drawIndex(root, bp)}, FAIL))});

  // ---- 5 one area ------------------------------------------------------------------------------------------------------------
  let areaName = "";
  const back = (href, text) => `<a class="link quiet" href="${href}" data-back>${text}</a>`;
  function drawArea(root, bp, id){
    if (!bp) { root.innerHTML = nothing(); return; }
    const a = bp.areas.find(x => x.id === id) || bp.areas.find(x => x.id.toLowerCase() === id.toLowerCase());
    areaName = a ? a.name : ""; F.router.title();
    if (!a) { root.innerHTML = `<div class="top">${back("#blueprint", "All areas")}<h1 class="h1">There is no such area.</h1><p class="lead">The blueprint has no area with this address. It may have been changed since.</p></div>`; return; }
    const done = a.topics.filter(t => t.was), scores = done.filter(t => t.score !== null).map(t => t.score), dots = a.topics.some(t => t.any), n = a.topics.length;
    const lead = !n ? "No topics are listed in this area yet." : !done.length ? `${F.capital(F.count(n, "topic"))}. ${bp.tested ? "None tested yet." : "Your results appear beside them as rounds test them."}`
      : `${F.capital(F.words(done.length))} of ${F.count(n, "topic")} tested${scores.length ? `, ${F.fmtScore(scores.reduce((x, y) => x + y, 0) / scores.length)}\u00a0of\u00a05 on average` : ""}.`;
    root.innerHTML = `<div class="col bp"><div class="top">${back("#blueprint", "All areas")}<h1 class="h1">${esc(a.name)}</h1><p class="lead">${lead}</p>${dots ? `<p class="lead bp-key">${KEY}</p>` : ""}
      ${n ? `<div class="bp-tools">${quiz(ask.area(a), "Quiz me on this area")}${done.length || dots ? filters(bp) : ""}</div>` : ""}</div><div id="bp-topics"></div></div>`;
    const draw = () => {
      const some = a.topics.filter(passes);
      F.$("bp-topics").innerHTML = some.length ? `<ul class="list">${some.map(t => topicHTML(t, "bp", {fresh: !bp.tested})).join("")}</ul>` : n ? `<p class="empty">${NONE[filter] || ""}</p>` : "";
    };
    if (!(done.length || dots)) filter = "all";
    wire(root, draw);
    draw();
    const row = land && F.$(land);
    land = "";
    if (row) row.scrollIntoView({block: "center"});
    return row;
  }
  F.view("area", {title: () => areaName || "Blueprint", async show(id, root){
    let row = null;
    areaName = "";
    await F.ui.load(root, Object.assign({run: absent, draw: (bp) => { row = drawArea(root, bp, id); }}, FAIL));
    if (row) row.focus({preventScroll: true});
  }});

  // ---- 6 the original of a past misconception ----------------------------------------------------------------------------------
  const HEADS = {question: "The question", case: "The case", stage2: "What came next", answer: "You answered", feedback: "The feedback"};
  const KINDS = {focused: "Focused question", mcq: "Multiple-choice question", question: "Question", case: "Case"};
  // The dot stands beside the paragraph that begins with the point's number ("②"), else the one that holds it and does
  // not only send there ("→ ②"). In no table: its margin is not on the screen.
  function mark(box, point){
    if (!box || !/^[\u2460-\u2473]$/.test(str(point))) return;
    const all = [...box.querySelectorAll("p,li,h2,h3,h4,h5,h6")].filter(e => !e.closest(".scroll,pre") && !e.querySelector("p,li"));
    const text = (e) => str(e.textContent).trim(), holds = new RegExp("(^|[^→\\s])\\s*" + point);
    const at = all.find(e => text(e).startsWith(point)) || all.find(e => holds.test(text(e)));
    if (!at) return;
    at.classList.add("dotted");
    at.insertAdjacentHTML("afterbegin", F.ui.dot(SOURCE));
  }
  function drawOrigin(root, m, names, doc){
    const box = F.$("bp-origin"), session = F.router.href("session", m.session), whole = session ? `<a class="link" href="${session}">Open the whole session</a>` : "";
    const foot = names.ask ? quiz(names.ask, names.sub ? "Quiz me on this sub-topic" : "Quiz me on this topic") : "";
    if (!doc || !str(doc.transcript).trim()) {
      const url = doc ? F.webLink(doc.url) : "";
      box.innerHTML = `<p class="lead">${url ? "The text of this round is kept elsewhere." : "The text of this round is not on this page."}</p><div class="actions">${url ? `<a class="link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open it</a>` : ""}${doc ? whole : ""}</div>${foot}`;
      return;
    }
    const got = cutItem(doc.transcript, m.item), what = m.item === "case" ? "the case" : "question " + str(m.item).slice(1);
    if (got.cut) {
      F.$("bp-what").textContent = (m.item === "case" ? "The case" : `${KINDS[got.kind]} ${str(m.item).slice(1)}`) + (doc.title ? ` of the round “${str(doc.title)}”.` : " of the round.");
      box.innerHTML = got.parts.map(p => `<section class="sec" data-is="${p.is}"><h2 class="h2">${HEADS[p.is]}</h2>${p.together ? `<p class="soft small">Your answers to all the questions, as you wrote them.</p>` : ""}<div class="read">${F.md(p.text, 2)}</div></section>`).join("")
        + `<div class="bp-foot">${whole ? `<div class="actions">${whole}</div>` : ""}${foot}</div>`;
      mark(box.querySelector('[data-is="feedback"]'), m.point);
      return;
    }
    // not certain: the whole round, brought into view where the item begins
    box.innerHTML = `<div>${got.before ? `<div class="read">${F.md(got.before)}</div>` : ""}<p class="bp-here" id="bp-here">This is the whole round: ${esc(what)} could not be told apart from the rest with certainty. ${got.before ? "It should begin here." : ""}</p><div class="read">${F.md(got.after)}</div></div><div class="bp-foot">${foot}</div>`;
    if (got.before) F.$("bp-here").scrollIntoView({block: "start"});
  }
  F.view("origin", {title: "The case and feedback", async show(id, root){
    const m = list(S.page && S.page.misconceptions).find(x => str(x.id) === id);
    if (!m) { root.innerHTML = `<div class="top">${back("#blueprint", "Back to the blueprint")}<h1 class="h1">There is nothing to read here.</h1><p class="lead">The note with this address is not on your page any more.</p></div>`; return; }
    let bp = null;
    try { bp = await F.inTime(absent()); } catch (e) { bp = null; }        // it gives the names only: the text can be read without it
    if (!root.isConnected || (F.router.current || {}).arg !== id) return;
    const topic = bp ? bp.areas.flatMap(a => a.topics).find(t => t.id === m.topic) : null, sub = topic ? topic.subs.find(s => s.id === m.subtopic) : null;
    const was = list(S.page.topics).find(t => t.id === m.topic), name = sub ? sub.name : topic ? topic.name : was && was.label ? str(was.label) : "The case and feedback";
    // back to where the note was read: the search, or its area with the note's row open
    let href = "#blueprint";
    if (!(from === "blueprint" && query.trim().length > 1) && topic && F.router.href("area", topic.area.id)) {
      href = F.router.href("area", topic.area.id);
      const t = rowOf(topic), row = rowOf(topic, sub);
      if (!open.has(t) || !open.has(row)) { open.add(t); open.add(row); land = row; if (!passes(topic)) filter = "all"; }
    }
    root.innerHTML = `<div class="col bp"><div class="top">${back(href, "Back to the blueprint")}<h1 class="h1">${esc(name)}</h1><p class="lead" id="bp-what"></p></div><div class="col" id="bp-origin"></div></div>`;
    const path = /^[A-Za-z0-9-]+$/.test(str(m.session)) ? "data/sessions/" + m.session + ".json" : "";
    await F.ui.load(F.$("bp-origin"), {say: "Opening the round", title: "The round could not be read.",
      run: async () => { if (!path) return null; try { return await F.files.json(path); } catch (e) { if (e && e.absent) return null; throw e; } },
      draw: (doc) => drawOrigin(root, m, {sub: !!sub, ask: sub ? ask.sub(sub) : topic ? ask.topic(topic) : ""}, doc)});
  }});
})();
