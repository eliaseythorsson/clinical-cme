// SPDX-License-Identifier: MIT
// #207, Figures to add, without the page or the storage: which cards wait for the learner's
// screenshot of their suggested figure, the size a pasted picture is shrunk to, and the check a
// picture must pass to be kept. Only the learner's own screenshots are stored, in this deck's
// database (ADR 0025); nothing of them reaches a round, the summary or the engine.
var DeckFigures = (function(){
  "use strict";
  // a picture is shrunk to at most 1000 px on its longer side and kept as a JPEG, tried at these
  // qualities in turn; the data URL must stay under MAX_CHARS so its document stays well inside
  // the database's 256 KiB a document (one document per picture: `figures/<card id>`)
  const MAX_SIDE = 1000, QUALITIES = [0.8, 0.7, 0.6], MAX_CHARS = 240000;
  const MAX_INPUT = 25 * 1024 * 1024;              // a file larger than this is not read at all
  const PREFIX = "data:image/jpeg;base64,";
  const IMAGE_RE = /^data:image\/jpeg;base64,[A-Za-z0-9+/]+={0,2}$/;
  // a statement's blanks share one picture: it is kept under the statement's id (the card's own
  // id for a one-blank card), so every blank shows it
  const keyOf = (c) => String((c && (c.statement || c.id)) || "");
  // the size to draw at: the longer side at most `max`, never enlarged
  function fit(w, h, max){
    w = Math.max(1, Math.round(+w || 0)); h = Math.max(1, Math.round(+h || 0));
    const k = Math.min(1, (max || MAX_SIDE) / Math.max(w, h));
    return {w: Math.max(1, Math.round(w * k)), h: Math.max(1, Math.round(h * k))};
  }
  const bytes = (url) => { const b = url.length - PREFIX.length; return Math.max(0, Math.floor(b * 3 / 4) - (url.endsWith("==") ? 2 : url.endsWith("=") ? 1 : 0)); };
  // is this data URL a picture the deck keeps? {ok, bytes} or {ok: false, why: "not_jpeg" | "too_large"}
  function check(url){
    if (typeof url !== "string" || !IMAGE_RE.test(url)) return {ok: false, why: "not_jpeg"};
    if (url.length > MAX_CHARS) return {ok: false, why: "too_large", bytes: bytes(url)};
    return {ok: true, bytes: bytes(url)};
  }
  // the document a picture is stored as, or null when it is not one the deck keeps
  function imageDoc(key, url, w, h, today){
    const c = check(url);
    if (!c.ok || !key) return null;
    return {id: key, image: url, w: Math.round(+w) || null, h: Math.round(+h) || null, bytes: c.bytes, added: today || null};
  }
  // the picture of a stored document, only when it is still one the deck keeps (data synced from
  // another device is checked again before it is shown)
  const imageOf = (doc, key) => doc && typeof doc === "object" && (!key || doc.id === key) && check(doc.image).ok ? doc.image : null;
  // the small document that says what became of a card's figure (`figure-marks/<card id>`): a
  // picture added, or "doesn't fit" (reversible), read at every visit without the pictures
  function mark(key, state, today){
    return {id: key, image: state === "image", skip: state === "skip" ? (today || true) : null, on: today || null};
  }
  // The Figures view: every card (a statement once) with a suggested figure and neither a picture
  // nor "doesn't fit" (todo), the cards with a picture (added) and those marked "doesn't fit"
  // (skipped), each in the order the cards were released. `marks`: Map of card id → mark.
  function lists(cards, marks){
    const by = new Map();
    for (const c of cards) {
      if (!c || c.gone) continue;
      const k = keyOf(c);
      if (!k) continue;
      if (!by.has(k)) by.set(k, []);
      by.get(k).push(c);
    }
    const out = {todo: [], added: [], skipped: []};
    const groups = [...by.values()].map(g => g.sort((a, b) => (a.blank || 0) - (b.blank || 0))[0]);
    groups.sort(DeckComforts.byRelease);
    for (const c of groups) {
      const k = keyOf(c), m = marks && marks.get ? marks.get(k) : null, figure = DeckCore.figureOf(c.figure);
      // `seen`: a blank of it has been reviewed, so its answer may show in the list; a card not yet
      // reviewed keeps its blanks (and its figure, which names the finding) behind Show answer
      const seen = by.get(k).some(x => !DeckCore.isNew(x));
      const row = {id: k, cloze: c.cloze, figure, seen, tags: (c.tags || []).map(String)};
      if (m && m.image === true) out.added.push(row);
      else if (m && m.skip) out.skipped.push(Object.assign(row, {skip: m.skip}));
      else if (figure) out.todo.push(row);
    }
    return out;
  }

  // ---- #208: the pictures go with the Anki export ------------------------------------------
  // Anki's text import carries no media, and a browser cannot write an .apkg (a SQLite file)
  // without a library, so a deck with pictures exports a ZIP (stored, not compressed: a JPEG does
  // not shrink): the notes file, as HTML, whose cards show their picture with <img>, the pictures
  // in a folder `collection.media`, and a short READ ME saying where they go.
  const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  // the bytes of a JPEG data URL (one the deck keeps, `check`)
  function jpegBytes(url){
    const s = url.slice(PREFIX.length).replace(/=+$/, ""), out = new Uint8Array(Math.floor(s.length * 3 / 4));
    let bits = 0, n = 0, j = 0;
    for (let i = 0; i < s.length; i++) {
      bits = (bits << 6) | B64.indexOf(s[i]); n += 6;
      if (n >= 8) { n -= 8; out[j++] = (bits >> n) & 255; }
    }
    return out.subarray(0, j);
  }
  const utf8 = (t) => { const b = unescape(encodeURIComponent(String(t))), out = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) out[i] = b.charCodeAt(i); return out; };
  let CRC = null;
  function crc32(bytes){
    if (!CRC) { CRC = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; CRC[n] = c >>> 0; } }
    let c = 0xFFFFFFFF;
    for (let i = 0; i < bytes.length; i++) c = CRC[(c ^ bytes[i]) & 255] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  // a ZIP of [{name, data: string | Uint8Array}], every entry stored, names in UTF-8, dated `day`
  // (YYYY-MM-DD, midday); one Uint8Array
  function zip(files, day){
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || "") || [0, 1980, 1, 1];
    const date = ((Math.max(1980, +m[1]) - 1980) << 9) | (+m[2] << 5) | +m[3], time = 12 << 11;
    const parts = [], central = [];
    let at = 0;
    const head = (sig, fields) => {               // [value, bytes] little-endian after a signature
      const size = 4 + fields.reduce((n, f) => n + f[1], 0), b = new Uint8Array(size), v = new DataView(b.buffer);
      v.setUint32(0, sig, true);
      let o = 4;
      for (const [val, len] of fields) { if (len === 2) v.setUint16(o, val, true); else v.setUint32(o, val, true); o += len; }
      return b;
    };
    for (const f of files) {
      const name = utf8(f.name), data = typeof f.data === "string" ? utf8(f.data) : f.data, crc = crc32(data);
      const common = [[20, 2], [0x0800, 2], [0, 2], [time, 2], [date, 2], [crc, 4], [data.length, 4], [data.length, 4], [name.length, 2], [0, 2]];
      const local = head(0x04034b50, common);
      parts.push(local, name, data);
      central.push(head(0x02014b50, [[20, 2]].concat(common, [[0, 2], [0, 2], [0, 2], [0, 4], [at, 4]])), name);
      at += local.length + name.length + data.length;
    }
    const cdSize = central.reduce((n, b) => n + b.length, 0);
    const end = head(0x06054b50, [[0, 2], [0, 2], [files.length, 2], [files.length, 2], [cdSize, 4], [at, 4], [0, 2]]);
    const all = parts.concat(central, [end]), out = new Uint8Array(all.reduce((n, b) => n + b.length, 0));
    let o = 0;
    for (const b of all) { out.set(b, o); o += b.length; }
    return out;
  }
  // a picture's file name in Anki's collection.media (one folder for every deck there): the
  // skill's prefix and the card's id, letters, digits, - and _ only
  const mediaName = (key) => "clinical-cme-" + String(key).replace(/[^A-Za-z0-9_-]/g, "_") + ".jpg";
  const README = "Pictures for your Clinical CME cards in Anki.\n\n"
    + "1. Copy every file in the folder collection.media into the collection.media folder of your Anki profile "
    + "(Windows: %APPDATA%\\Anki2\\<profile>\\collection.media; Mac: ~/Library/Application Support/Anki2/<profile>/collection.media; "
    + "Linux: ~/.local/share/Anki2/<profile>/collection.media).\n"
    + "2. In Anki, File > Import the .txt file. Keep \"Allow HTML in fields\" ticked (the file asks for it): "
    + "the pictures and links are HTML. Syncing then takes the pictures to your phone.\n";
  // The Anki export with pictures: `pictures` is a Map of card id → JPEG data URL (as read from
  // `figures/<card id>`). Only the pictures of cards the export holds (not gone), each checked
  // again; null when none is left, and the plain text file goes instead.
  function ankiPackage(cards, pictures, day){
    const live = new Set(cards.filter(c => c && !c.gone).map(keyOf));
    const media = new Map(), files = [], used = new Set();
    for (const [key, url] of (pictures || new Map())) {
      if (!live.has(key) || !check(url).ok || media.has(key)) continue;
      // two ids made the same name by mediaName ("a.b", "a_b") get -2, -3…: one picture a file
      let name = mediaName(key);
      for (let n = 2; used.has(name); n++) name = mediaName(key).replace(/\.jpg$/, "-" + n + ".jpg");
      used.add(name); media.set(key, name);
      files.push({name: "collection.media/" + name, data: jpegBytes(url)});
    }
    if (!media.size) return null;
    const base = `clinical-cme-deck-${day}-anki`;
    files.unshift({name: base + ".txt", data: DeckComforts.anki(cards, media)}, {name: "READ ME.txt", data: README});
    return {filename: base + ".zip", data: zip(files, day), pictures: media.size};
  }
  return {MAX_SIDE, QUALITIES, MAX_CHARS, MAX_INPUT, keyOf, fit, check, imageDoc, imageOf, mark, lists,
          jpegBytes, crc32, zip, mediaName, ankiPackage};
})();
