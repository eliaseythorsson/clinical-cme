# A library of your own

Your rounds check their answers against sources. Looking each source up on the web is the slow
and costly part of a round. If you keep your own copies of the guidelines and papers you rely
on, a round can read those first.

This is for **your own use**. The documents are ones you downloaded yourself, as any reader
may; they stay in a place only you can reach; and the assistant reads them, it does not pass
them on. Nothing of your library enters the clinical-cme repository, the plugin, or anyone
else's round. Whether a publisher's terms allow you to read your copy with an AI assistant is
yours to check: some (the ESC, NICE) have terms about AI use of their content.

## What you need

- A **private** GitHub repository (or a folder on your computer).
- The documents: PDF, HTML, plain text, Markdown or JATS XML. A scanned PDF has no text and is
  skipped (run text recognition on it first).

## Set up, with a private repository

1. Create a private repository, for example `my-cme-library`.
2. Copy the two files of `docs/library-template/` into it: `.github/workflows/index.yml` and
   `library.json`.
3. Add your documents, in folders as you like, and push.
4. Name each file after the guideline tag your blueprint cites, with a space or underscore
   where the tag has a slash: `ESC AF 2024.pdf`, `ESC EACTS VHD 2025.pdf`. A tagged document
   comes first when a claim cites that guideline. Nothing else is needed; `library.json` is
   only for a file you would rather name differently (it can give the tag, title, year and
   the page you got it from).
5. Each push builds the index and keeps it on the repository's `index` branch
   (`library.db.gz`, the database a round asks first; `library.jsonl.gz`, the same passages
   for a Python that cannot ask a database; and `summary.json`, saying what was read, what was
   not, and under `check` any file that reads as an erratum or a summary).
6. Tell the assistant once, in a round: "my library is in `<you>/my-cme-library`". The session
   must be able to read that repository.

## Set up, with a folder

Keeping the documents on your computer and only the index online also works: build as below,
then put `library.db.gz` (`gzip -9 library.db`) and `library.jsonl.gz` into a private
repository's `index` branch. The documents themselves then exist in one place only.

Run `python3 evidence_index.py library <folder> --out <folder>/library.jsonl.gz` (it needs
`pdftotext`, from poppler-utils, for PDFs) and connect the folder to the session. Keep
`evidence_rows.py` beside `evidence_index.py` (both from the repository's root): with it, the
index also holds each guideline's recommendations as rows (below); without it, passages only,
and the summary says so. Both read the library's format from a third file,
`library_format.py`, which the plugin's engine holds
(`plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/library_format.py`): run from a
copy of the repository they find it there; copied elsewhere (as the template's workflow does),
put it beside them. The engine reads a library built by an older builder as it was built, and
one built by a newer builder for what it knows, saying in one line to update the plugin.

## Keeping it current

Add or replace documents in the folder whenever you like; the index is rebuilt from the whole
folder (a few hundred guidelines take about a minute). `python3 evidence_index.py library
<folder> --out <folder>/_index/library.jsonl.gz --if-changed` does nothing when the folder is as
it was at the last build, so it can run at no cost when nothing changed. The owner's own rebuild is an on-demand chat on
his Mac, not a schedule: `docs/tasks/library-update.md`. The summary's `check` lists files that read as an erratum or a summary, or
are short for a guideline, to replace with the full document. A file you have looked at and
found to be the full document (some guidelines are short) is kept off the list by a mark in
`library.json`, its entry with the file's hash (`shasum -a 256 "<file>"`; the whole hash or its
first 16 characters):

```json
{"documents": [{"file": "ISTH DIC 2013.pdf", "checked": "<the file's sha256>"}]}
```

The summary then lists it under `checked`. The mark holds for that file only: replace the file
and it is looked at again (flagged, if it still reads short, with a note that the mark was for
another file).

### What the build screens (issues #684 to #686)

- **A character lost at extraction.** Where a PDF's font has no mapping for a symbol (often a
  comparison sign), the text holds a control character. The build writes each as one visible
  mark, U+FFFD (`�`), and never guesses which sign it was: a threshold beside the mark is read
  from the page, not from the passage. A passage with much such text (10 or more, and
  over 3% of it: often a figure beside good text) keeps its readable part, the rest one mark
  (`screen.unreadable_cut`); with next to nothing readable it is left out. A row keeps its wording and is counted. The summary's `screen`
  has the counts; `check` lists a document with 10 or more lost characters directly before a
  number, with unreadable passages left out, or with a row that holds one. Another copy of
  the document (the publisher's HTML) may read whole.
- **Signs put back, corrections and missing text** (issue #823): the next section.
- **A tag and no year.** A document with a guideline tag and no year (none in the file's name
  or in `library.json`) is listed under `check`: edition matching skips it until it has one.
- **Two documents sharing passages.** Two documents that share at least 5 and at least 30% of
  the long passages (over 300 characters) of the one with fewer are listed under `check`
  (`with` names the other) and under `shared_passages`: one document held twice in two
  printings, or two editions whose tags the edition check cannot pair. Which it is, is yours
  to say.
- **Repeats and short passages.** A passage that repeats another of its own document word for
  word is left out (`screen.repeats_dropped`); passages under 40 characters are kept and
  counted (`screen.short`).
- **`url` and `licence`.** A document's `url` is what its entry in `library.json` gives, else
  null; `licence` is always null in a library of one's own (it is the open index's field, and
  the summary's `licences` stays `{}`). The build looks no address up: for the library to carry
  one, give it in `library.json`.
- **A long list.** `check` lists at most 60 entries of a kind; `check_count` is all that was
  found and `check_not_listed` how many the list leaves out.
- **File names.** The summary names its files (`out`, `db`, `cards.out`) without their folders.
- **Before the files go anywhere:** `python3 evidence_index.py verify <folder with the built
  files>` reads each archive to its end, runs SQLite's integrity check and the full-text
  indexes' own, and compares the counts with `summary.json`; it exits 1 on a problem.

### A page's text made whole (issue #823)

`evidence_text.py`, beside `evidence_index.py`, does this to each PDF. Without it the build goes on
and the summary says so (`text_note`). The summary's `text` holds counts, file names and pages.

- **Signs.** Comparison and minus signs vanish, or read as another character, where a font names
  no character for them or the sign is drawn. `python3 sign_survey.py <folder>` (it needs
  `pip install pymupdf fonttools`; a few hundred guidelines take about two minutes) reads the glyphs and drawings of the
  PDFs it has not seen and writes one line for each place to `_rows/_signs.jsonl`: the file's hash,
  the page, the characters around the place, what the text reads and the sign. The next build puts
  a sure sign where those characters stand, or fewer of them with the whole figure beside the sign:
  never beside another figure. A sign that is not sure changes nothing: its place gets
  the mark U+FFFD, or the page a note ("Signs to read on the page itself"), and no claim's cut-off
  may stand on it (`passage_claims.py copytest` and `whole_claims.py check` refuse it). A
  recommendation row gets the sure signs too, and the mark before a figure, and keeps its id; a topic card's answer on such a row
  is asked for again by the card pass, since the wording it answered to has changed. `text.signs`
  counts `mended`, `right` (read well already), `marked`, `noted` and `left` (a sure line whose
  place is no longer told by its text: noted on its page), `overlapped` (another line changes the same
  characters: nothing done) and `clashed` (lines that disagree on one place: no sign put, the page
  notes them), `text.unsurveyed` the PDFs not looked at.
- **Corrections.** An erratum printed at the end of a PDF changes an earlier page. The build finds
  the notices, and each page they name (by page, table, figure or recommendation) gets a passage
  "p. 14 · Correction printed on p. 39". `text.unplaced` lists notices that name no page it could
  find: read each and add a line to `_rows/_corrections.jsonl`, `{"sha": <the file's hash, 16
  characters>, "from_page": 39, "page": 14, "what": "..."}`, or with `"page": null` where it changes
  nothing a reader uses. A document with a line there is told by its lines alone.
- **Missing text.** The build compares its passages with the PDF's own text and lists in
  `text.missing` the pages, with the number of words, where running text is in no passage. A few
  words are a caption or a line of a reference list; more is a fault of the build to report.

Both files hold guideline text or what a guideline says: they stay in the library folder. A changed
one rebuilds the index.

**Before a rebuilt index replaces another**, `python3 evidence_changes.py <old> <new> --bank <clone
of the bank> --out changed.json` tells the pages that differ and why (`correction`, `signs`,
`figures`, `lost`, `gained`) and lists the claims that stand on them, those with a figure by the
change first (`closer`). Read these claims again. `lost` names pages where words of the old text are
gone: each must be explained (a word that a hyphen joined before, a running head) before the new
index is used.

### Updating an existing library (8.13.0)

From version 8.13.0 the build reads the library's format from a third file,
`library_format.py`, beside `evidence_index.py` and `evidence_rows.py` (issue #369). A library
repository set up from an earlier template has a workflow that downloads only the two scripts,
and its next build stops with a message saying what to add. Add this to the `Tools` step of
`.github/workflows/index.yml`, after the curl for `evidence_rows.py`:

```
curl -fsSL -o /tmp/library_format.py \
  https://raw.githubusercontent.com/eliaseythorsson/clinical-cme/main/plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/library_format.py
```

A library built on your computer from a copy of this repository needs nothing: the scripts
find the file in the plugin's folder. Copied elsewhere, put the file beside them.

### What each document is (issue #797)

`python3 library_records.py update <folder>` (with `evidence_index.py`, `library_format.py` and
`passage_common.py` beside it) keeps a record of each document in `library.json`: what kind it is
(guideline, product text, trial, systematic review, review, teaching article), its title,
authors, year, journal and link, and the decision points it answers besides those that name it.
It asks PubMed by the document's DOI or title, and needs a reader of the first pages (the
assistant), whose texts it puts under `_records/`, which stays on your computer. Where the two
disagree or neither says, the document counts for less and is listed as unclear; `library_records.py
set` takes your word for it.

`python3 library_names.py plan <folder>` then shows how it would sort the folder: each document
into the folder of its specialty, new articles named `<journal> <short title> <year>`, files you
had before under the names they have. `library_names.py sort` does it (the first time with the
mark of the plan you saw, `--shown`), `library_names.py undo` puts it back. Nothing is overwritten or
deleted, and a file you move yourself afterwards stays where you put it.

Both are optional: a library with no records builds as it always did.

## What a round does with it

At the start, the assistant copies only the two small files, `cards.jsonl` and `confirmed.jsonl`, into the
round's work folder (the check ladder, issue #273); `library.db.gz` (or `library.jsonl.gz`) follows only when a
claim misses them, by the command `evidence-match` prints. The evidence
check then asks the engine (`cme.py evidence-match`) for the passages that hold a claim's
keywords, and settles the claim from a passage that gives the recommendation or figure, citing
your document, its year and the page or section. Only what your library does not settle is
looked up on the web. Feedback and cards paraphrase and cite; they do not copy passages.

## Recommendation rows

A guideline whose family has a parser in `evidence_rows.py` (`PARSERS`: NICE's numbered
recommendations first, more families as they are added) is also read as rows: one
recommendation each, with its number, page, section, strength and level as the guideline gives
them, and an id that stays the same at every rebuild of the same file. Which parser reads a file
goes by its guideline tag's first word (`NICE NG250 2025.pdf`: `nice`), then by the family's
file names (`FAMILY_FILES`), with the graded family (`FALLBACK`) tried for every PDF. A claim
that cites the guideline gets its matching rows before any passage. The summary counts the rows
by family (`rows_by_family`) and names a file whose parser failed (`rows_failed`); that file
keeps its passages. A model's reading of an ESC guideline's tables (`esc-ai-pass.md`), kept in
the folder as `_rows/<file's name>.ai.jsonl`, is merged with the rule's rows at each build: a
row both read alike is marked `rule+ai` (an agreed reading), one with the same class and level but
other figures `disputed`, one only the model read `ai` (unconfirmed), and the
summary lists where the two disagree (`rows_ai`, `rows_by_source`). A guideline no family reads
has its rows from a model's answer alone, kept the same way and read under its own brief
(`guideline-ai-pass.md`): `ai`, unconfirmed, with the strength and certainty in the publisher's
own words. Rows are your documents' text, like the passages: they stay where the index
is. A row two readings disagree on is `disputed`; a disagreement read on its page is written
to `_rows/_settled.jsonl` (`graded-ai-pass.md`, step 5), and the build applies it while the
row and its kinds are as they were: the row confirmed as it stands, with the other reading's or
the page's wording and grade (source `page`), or left out (`rows_settled` in the summary).

## Abbreviations written out, and a table's sub-headings

A row's abbreviations mean nothing sure without the guideline around it, so the build writes each
one out beside the row's wording (`expanded`; `text` and the row's id are not touched), from the
first of: the row itself ("widget drive gear (WDG)"), the legend under the row's table, the
guideline's own list of abbreviations, and any other legend or definition at first use in the
same document when all of them agree. What these leave (an abbreviation the document defines
nowhere, or defines in two ways) is asked of a model (`abbreviation-pass.md`): `python3
evidence_rows.py abbrev-todo <folder>/_index/library.db` lists those rows, and the answers are
kept as `_rows/_abbrev.ai.jsonl`. An abbreviation nobody could write out is named in the row's
`unexplained`. For an ESC guideline the row also gets `context`: the sub-heading of its table
(a patient group, a setting) that the row applies under, from the model's reading of the tables
or, for a guideline read before, from the context pass (`python3 evidence_rows.py context-todo
<folder>/_index/library.db "<file>.pdf"`, answers in `_rows/_context.ai.jsonl`). A new or changed
answer rebuilds with `--if-changed`. The summary counts them: `rows_abbrev` (rows that hold an
abbreviation, explained whole, left with one; uses by source; rows waiting for the model, `todo`;
the answers read, used, stale and faulty) and `rows_context` (rows with a context by who read
it, the pages where the rule read a sub-heading the context does not have, the guidelines not
yet read for it). Like the rows, they are your documents' text.

## Topic cards

With the database, the build also writes `cards.jsonl` beside the index: for each decision
point of your blueprint that cites a guideline with rows, the few rows of that guideline that
govern it, found ahead so that a round need not search. The point's words, without the frame
of the question ("whether", "when", "which"), are ranked against the guideline's rows: a word
counts for more the rarer it is among that guideline's rows (the guideline's own subject, in
half its rows or more, counts for nothing), a word only in the row's section heading counts for
half, and a row must hold two of the words. A card keeps the best row and those ranked close
to it, three at most (`--card-rows`), each as the index holds the row, with its rank and the
point's words it holds (cards version 2, issue #369; a round still reads cards built before).
The summary's `cards` counts the decision points and
says why a point got no card: its guideline is not in the library (`no_document`, with the
tags cited most under `missing_tags`), has no rows (`no_rows`), or no row holds the point's
words (`no_match`).

The blueprint is `blueprint.json` beside `evidence_index.py` (copy it from
`plugins/clinical-cme/skills/clinical-cme/templates/` for the default, or give your own with
`--blueprint`); without one, no cards are written and the summary says so. A changed blueprint
rebuilds with `--if-changed`. Cards are your documents' text: they stay where the index is
(publish `cards.jsonl` to the `index` branch with the rest).

The blueprint is never rewritten (ADR 0011), so when a guideline's file is replaced by a newer
edition under a new tag, the points that cite the old tag would find no document. The build
follows the successors on record (issue #548), as the passage pass does: the central checks'
tags superseded in every set's edition answer (`guideline_checks.json` beside `evidence_index.py`, else the
repository's) and, with `--bank` a clone of the claims bank, the owner's confirmed rows in its
`successors.json`, down the chain to the newest edition. Such a pair is matched in the newest
edition's document; its card keeps the blueprint's tag and names that edition `edition`, so a
round's author gets it whether the plan's point still cites the old tag or the central records
have overlaid the new one. The summary's `cards.followed` counts these cards. This needs
`passage_editions.py` beside `evidence_index.py`: without it nothing is followed and
`cards.editions_note` says so (with `--bank`, the build stops). It loads `passage_common.py`
from beside itself: without that file the build stops with a message naming it. So does a
`--bank` that is not a folder, and a `successors.json` the bank's lapse refuses. A newly
followed edition rebuilds with `--if-changed`.

In a round (issue #272) the assistant brings `cards.jsonl` in at the start, and the author
gets the cards of its items' sub-topics, each row with its status (`cme.py topic-cards`). The
author writes from a row only when its text answers the decision asked, and cites it by id; the
checker reads each cited row by its id, against its page until it is confirmed, and judges for
itself whether it says what the claim says (rule 16, `standards_evidence.md`). A card is a list of
candidates found by words, not a verdict: on a first sample of the owner's library half its rows
did not govern their point (#271), which is why neither role takes a row on trust.

The card pass (`card-pass.md`, issue #310) makes the cards shorter and right more often: each
point is matched to up to eight candidate rows (`--card-candidates`), and a model reads the point
with them and keeps only those that govern it, in its order, each with a one-line paraphrase, or
none (then the point gets no card). `python3 evidence_index.py card-todo
<folder>/_index/library.db` lists the pairs still to ask; the answers are kept as
`_rows/_cards.ai.jsonl` and merged at each build (a new answer rebuilds with `--if-changed`, and
`python3 evidence_index.py cards <folder>/_index/library.db` writes the cards again from the
built database alone). A pair whose point, tag or candidates changed is asked again, with the rows its
earlier answer kept still among its candidates (issue #339); until it is
answered it keeps the card its earlier answer made (marked `"awaiting": true`), or the
rank's rows when it has none. The summary's `cards.pass` counts the cards kept, the rows
pruned, the pairs emptied, those carried on an earlier answer and those waiting. A card the model chose is marked `"chosen_by":
"model"`; the round reads it the same way, and rule 16 still holds for each row.

## Confirmed rows

When a round's checker has read a row against its page and found it right, it marks the row
confirmed, and later rounds settle a claim citing that row without reading the page again. The
marks are one small text file, `confirmed.jsonl` (a line per row: its id, the hash of the file it
was read in, the guideline tag and the date), kept beside the index and never inside it, so a
rebuild keeps them:

- with a private repository, at the root of its default branch (`main`), not on `index`, which
  each rebuild replaces;
- with a folder, beside `library.db.gz` (in `_index/` when you build there).

The assistant brings it in at the start, with the topic cards, and writes it back after the check; a session that
may only read the repository leaves it as it was, and the rows are read again next time. A mark
goes stale by itself when you replace the document (its hash changes) or a claim cites a newer
edition of the guideline; the row is then read against its page again. To start afresh, delete
the file. It holds no guideline text, only ids, tags and dates.

## Papers worth adding

A round that settles a claim from a paper found on the web (a trial, a meta-analysis or a review)
notes it, and the close names, in one line, the papers worth adding to your library: a trial or
meta-analysis in a leading journal on a blueprint topic, one that contradicts a row of your
library, or one that settled claims in two rounds; at most five a month, each once. The list is
one small file, `suggested.jsonl`, kept where `confirmed.jsonl` is (a line per paper: its DOI or
PubMed id, kind, journal, year, the rounds and topics, the criterion met, the month it was
named), never inside the index. The leading journals are a short list in the engine
(`PAPER_JOURNALS` in `cme_engine/constants.py`): the four general ones and one per section of
the default blueprint.

Save a paper under **`<first author> <journal> <year> <acronym>.pdf`**, the parts it has, the
journal by its short name: `Smith NEJM 2024 WIDGET.pdf`, `Jones Eur Heart J 2023.pdf`. The close
gives the name to use. A paper is not a guideline, so it has no tag; its name only has to be
unique and say what it is.

## The tester export

Rows and cards without the guidelines' wording, each recommendation in a model's paraphrase,
for others who should not get your copies: `evidence_export.py`, described with the paraphrase
brief in `tester-export.md`.

## Limits

- An older edition than the one a claim cites settles nothing: keep the library current.
- Tables in a PDF come out as lines of text; a recommendation table usually stays readable,
  a wide dosing table may not.
- The index holds your documents' text. Treat the `index` branch as you treat the documents.
