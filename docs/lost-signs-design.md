# Signs lost from a PDF's text: what is known, and a design

Comparison and minus signs vanish or read as another character when a PDF's font names no
Unicode for them, or when the sign is drawn and not set as text. `evidence_index.py` marks a
lost character (U+FFFD) and `evidence_rows.py` puts right the fonts and files it names
(`FONT_SIGNS`, `DOCUMENTS`). On 2026-12-23 scripts outside this repository repaired a copy of the
built library further. This note says why they are not here, and what a clean version would be.

## What was found

- **Unmapped glyphs.** 17,249 places in 5,418 passages were given a character by the glyph's
  font and its number or outline. Most are bullets, accents and ligatures, not comparisons.
- **Silent losses**, where the text shows nothing: 905 found, 282 sure (143 a sign
  and its bar set apart, so "at least" read as "over"; 88 drawn; 51 a glyph). 270 of the sure
  ones stand before a number. For 456 the sign is on the page and its place in the text was not found.

## Why the code is not here

- It needs PyMuPDF and fontTools; the builder is standard library and poppler's tools.
- Its tables were made by eye from this library's files. One font name sets different glyphs in
  different files, so many entries hold for one file only.
- It edits a built database by place. A build has no such places, and a row's id and its kept
  answers go by its wording: a sign changed in a row would orphan them.

## The design

1. A maintainer's script, `sign_survey.py`, outside the build and with those two libraries,
   writes `_rows/_signs.jsonl` in the library folder: the file's hash, the page, up to 12 characters
   on either side without white space, what the text reads, the sign, how it was found, and
   whether it is sure. It holds guideline text, so it stays with the library.
2. The build applies the sure lines to a page's text in `passage_pages` (passages only), where
   the characters around stand once on the page, as `font_signs` does. A changed file (its hash) or
   a place not found is counted and left. The file joins `library_fingerprint`.
3. An unsure line changes no text. The summary lists its document and page under `check`.
4. Rows are changed only with a step that carries their kept answers to the new id.

Before it is trusted: a sample of the sure places read against the page by a second reader, and
no change in any place that already read right.
