// SPDX-License-Identifier: MIT
// #775, the count and the checksum over what is signed, without the page or the storage (signatures.py has the
// same: signature_sum, signatures_count). An assistant types the entries out of this database: each carries
// `sum` over what it says, and `deck/signatures` how many there are and one sum over theirs, so that a slip is seen.
var DeckCount = (function(){
  "use strict";
  const SUMMED = ["id", "point", "claim", "action", "note", "edit", "sign", "at", "seen", "fact"], COUNT = "deck/signatures";
  const canon = (v) => v === undefined || v === null ? "null" : Array.isArray(v) ? "[" + v.map(canon).join(",") + "]"
    : typeof v === "object" ? "{" + Object.keys(v).filter(k => v[k] !== undefined).sort().map(k => canon(k) + ":" + canon(v[k])).join(",") + "}"
    : JSON.stringify(v).replace(/[\x7f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  // what a signature is made on, letter for letter: the engine's claim_exact, and the bank's own (`seen.digest`, #775)
  const EXACT = ["kind", "statement", "source", "locator", "url", "fulltext_url"];
  const exactOf = (c) => sha256("[" + EXACT.map(k => spaced(c[k])).join(", ") + "]").slice(7, 39);
  const spaced = (v) => v && typeof v === "object" ? "{" + Object.keys(v).sort().map(k => canon(k) + ": " + spaced(v[k])).join(", ") + "}" : canon(v);
  // every reading that disagrees ({date, says}) and the days of the disputes, as they stood on the screen: the
  // engine's claim_doubt (`seen.doubt`)
  const doubtOf = (differ, days) => sha256(canon([differ.map(r => canon([r.date, r.says])).sort(), days.slice().sort()])).slice(7, 39);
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
  return {COUNT, exactOf, doubtOf, sha256, canon, sumOf, countOf};
})();
