# Evidence indexes are asked before the web; text is shared only under an open licence

After ADR 0027 the evidence check is the costly live part of a round: every round's checker
searches for each guideline and trial, retries dead routes and reads whole pages (18 web
lookups in a Full round, 11 to 14 in Economy, `docs/usage-measurement.md`). The default
blueprint has about 1,017 decision points citing 383 guidelines, the same for every learner.
The owner's aim (2026-12-08, #243): prepare beforehand what can be prepared, mostly on the
owner's account, without infringing copyright.

What the licences allow, as read on 2026-12-08 (not legal advice): the ESC publishes its
guidelines for personal and educational use and requires explicit permission for AI-related
use; NICE allows AI use only under licence through its API. Those are the two most cited
bodies in the blueprint (NICE 40 tags, ESC 26). Full text in the PMC Open Access subset and at
Europe PMC under CC0, CC BY or CC BY-SA may be redistributed with attribution, and Europe
PMC's API gives each article's licence. PubMed abstracts may be under publishers' copyright.

Decided:

- **One index format, one engine command.** An evidence index is passages with a locator
  (`[document, locator, text]` under a header of documents). `evidence-match` finds a claim's
  passages by keywords in whatever indexes are in the work folder, with the keyword matching of
  ADR 0027 (since #552 a keyword's last word counts in its other forms too: a plural, -ing,
  -ed). The checker asks it first (`evidence_check.md` §0) and takes to the web only what
  no passage settles. An older edition than the one a claim cites settles nothing.
- **Text is distributed only under a licence that permits it.** The open-text index
  (`evidence_index.py open`, the `evidence-index` workflow and branch) asks Europe PMC for each
  source's licence and keeps its text only under CC0, CC BY or CC BY-SA; any other source is
  listed with its identifiers and no text. A source's `expect` words must be in the title
  Europe PMC returns, so that a wrong identifier indexes nothing. No model is involved. A
  source that gives no answer is asked once more at the end and then keeps what the build
  before had of it (added 2026-12-22: the build of 2026-12-21 held the text of 8 guidelines,
  the one before of 20, and its check had passed).
- **A learner's own library is theirs.** Documents a learner downloaded themselves are indexed
  by the same script in a private place of theirs and copied into the work folder by the
  assistant. The index is never published, attached or committed to this repository; feedback,
  cards and logs paraphrase and cite. Whether a publisher's terms allow reading one's own copy
  with an assistant is the learner's to judge; the guide says so.
- **Not built yet** (tickets D to H of #243): the table that resolves guideline tags to
  identifiers; the claims bank (verified claims in our own words, built by scheduled sessions
  on the owner's account), which needs the owner's decision on how records written by a
  web-reading session are validated before rounds rely on them; authors drawing on banked
  claims; a setting for where a learner's library is; a real-app measurement.

## Consequences

- With an index in the folder, a claim it settles costs one engine call and a passage of at
  most 1,800 characters instead of a search and a page.
- The open index is empty until sources are resolved; until then only a learner with a library
  of their own sees a saving.
- The engine still never goes to the network, and still reads only the work folder.

## Amended by issue #247 (8.7.0)

- The learner's library is also written as a SQLite database with a full-text index
  (`library.db`), which `evidence-match` asks first; sqlite3 is in the standard library, and a
  Python whose sqlite3 has no FTS5 reads the JSON lines, with the same answer.
- A passage is given as about 700 characters round the claim's keywords (`--full` for the
  whole), keywords weigh by rarity, and a tagged document that answers is the only one given.
- The database holds the documents' text, as the index does: it stays the learner's.

## Amended by issue #266

- A library's index also holds its guidelines' recommendations as rows, read by the parsers of
  `evidence_rows.py` (one per guideline family; which parser reads a file goes by its tag, then
  by the family's file names, then a fallback order). In the JSON lines a row is
  `[document, locator, text, row]` after the passages, which a reader that knows no rows takes
  for one more passage; in the database, a `rows` table with its own full-text index. A row's id
  (the document's hash and the guideline's number for it, or a hash of its text) holds across
  rebuilds; `source` says whether a rule or a model read it, and `confirmed` whether a checker
  has read it against its page.
- `evidence-match` gives a claim that cites a tag the matching rows of that document first
  (`rows`), then the passages as before. Rows are guideline text: like the passages, they stay
  the learner's.

## Amended by issue #267

- A row a checker has read against its page is marked confirmed in a small text file,
  `confirmed.jsonl` (row id, document hash, guideline tag, date), kept beside the library's index
  and not in the database, so a rebuild keeps it. The verdict is reused per row, not per claim:
  the author words a claim afresh each round, so a cache keyed on its wording would not hit
  (design note on #248).
- `evidence-match` gives each row a `status`: `confirmed`, `unconfirmed`, or `stale` (the
  document's hash is no longer the one confirmed, or the claim cites a newer edition). A
  confirmed row settles its claim; any other is read against its page first, then confirmed with
  `evidence-confirm`.
- The file is the learner's like the index: the assistant brings it into the work folder with
  the index and puts it back after the check (a repository: its default branch, since the
  `index` branch is replaced at each rebuild; a folder: beside the index). A session that cannot
  write there goes on without it: the rows are read against their page again next time.

## Amended by issue #272

- The author writes from the topic cards (`cards.jsonl`, issue #271), which the assistant brings
  into the work folder with the index; `topic-cards` hands the author the cards of the plan's
  sub-topics in a file of the work folder (never in the plan, which reaches the store), each row
  with its status. The author cites the rows it wrote from by id on the verification list.
- A card is matched by words, so a row may share the point's words without governing it (half
  of them in #271's sample). Neither role takes a row on trust: the checker asks for the cited
  rows by id (`evidence-match --row`), judges whether each says what the claim says, and reads
  an unconfirmed row against the passage of its page (given with it) before it confirms it. The
  rule is written once, as rule 16 (`standards_evidence.md`).
- A pruning pass by a model (#310) changes only what the builder writes into `cards.jsonl`; the
  round's side stays as it is.

## Amended by issue #273

- The check ladder: a round brings in the library's small files only (`cards.jsonl`,
  `confirmed.jsonl`) at its start, and the database on the first claim they miss. Until then
  `evidence-match` reads the cards' rows in place of the library's (an index of source `cards`:
  rows, no passages), lists the claims no confirmed row answers under `misses`, and prints the
  command that brings the database in from where the ledger's `library` says. The engine still
  never goes to the network: the command is run by the checker or the assistant.
- Each claim of an evidence file records the step that settled it (`Settled by:` confirmed row,
  card, row, passage, web, or not settled), also when the assistant checks for itself;
  `finish-prepare` and the simulation report count them, so that what the ladder saves can be
  measured against `docs/usage-measurement.md`.

## Amended by issue #324 (2026-12-10)

- A library's row may carry four more fields, written only where set: `expanded` (its wording
  with the abbreviations written out), `abbr` (each abbreviation, its long form and the source
  it came from), `unexplained` (those no source explained) and `context` (the sub-heading of
  the ESC table it stands under). `text` and the row's id are untouched, so confirmations hold;
  the database gains the matching columns and an `abbreviations` table (`DB_VERSION` 3), and the
  full-text index still holds `text` alone. An index or database from before reads as before.
- What the rules leave is asked of a model, row by row, and its answers are kept in the library
  folder (`_rows/_abbrev.ai.jsonl`, `_rows/_context.ai.jsonl`), never here. `evidence-match`
  and the topic cards hand `context`, `expanded` and `unexplained` to author and checker, who
  read the row by them and still check `text` against its page.

## Amended by issue #366

- A row's `confirmed` from the build (#268, #344) was never a checker's reading: it means that
  the rule's and the model's readings agreed. It is now an **agreed reading**, apart from a
  **confirmed row** (ADR 0030).
- One module, `cme_engine/library_format.py`, owns the format this ADR describes: the row, its
  line and columns, the topic cards' rows, the file names and the versions (ADR 0029).

## Amended by issue #379

- "The same answer" now holds: a Python without FTS5 asks the JSON lines by the database's own
  words (`library_format.fts_words`: SQLite's unicode61 words and porter stems, a keyword a
  phrase whose last word is a prefix unless the keyword is short) and keeps the database's best
  `CANDIDATES` passages by the same bm25 rank. Before, it matched the `Rung` pattern on
  lower-cased text and found a near set. The open index, always read as JSON lines, is
  asked the same way, so its answers now agree with a database of the same text.
- The builder names the tokenizer once (`FTS_TOKENIZE`), but `fts_words` does not follow it:
  it is written for `porter unicode61`. A change to the tokenizer needs `fts_words` changed
  with it; `tests/test_evidence_readers.py` (`fts_words` against FTS5's own words) is what
  catches one that is not.

## Amended by issue #750

- A claim's line may name several guidelines. `evidence-match` searches each one an index lists,
  on its own, and says per tag which index holds it and how many rows and passages matched
  (`searched`). Before, only one name was looked for, and a guideline the library held in full was
  read from the web, cut off, without a sign of it.
- A tag without its year, or a NICE number alone, stands for the newest listed document of that
  name or number, never for one older than the year the line gives, and is shown (`as`). A line
  is cut at a comma, an "and" or a "/" only where two guidelines are surely named, and wording
  such as "focused update 2027" stays with the guideline before it: when a match is not certain
  the tag is not held, since an older edition taken for the cited one is worse than a miss.
- A guideline an index holds whose text has none of the claim's keywords together is listed under
  `ask_again`: silence there is a matter of words until it has been asked in its own.
- The tagged guideline's passages are all weighed, not only those among an index's best 400.
