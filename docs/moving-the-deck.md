# Moving the deck into the main page

How the assistant moves a learner's flashcards from the old deck (the artifact **CME Flashcards**) into the
Clinical CME page's own database, once, with nothing lost (issue #791). `maintain.py move-deck` does all the
reading, working out and comparing on files; the assistant only saves what the tools list and sends the
calls the tool wrote. No card is ever shown, retyped or summarised. The tool's rules are in
`move_deck.py`'s docstring.

**The rule for every step:** a step that exits 2 refused and wrote nothing. Do not go round it by hand: read
what it says, put that right, run it again. Never write to the old deck's database, at any step.

`M` is `python3 maintain.py move-deck`; `W` is a new folder of the assistant's own (mode 700), outside
the repo and not under `/tmp` (`db_write_files` may refuse files there). `OLD` and `NEW` are the ids
of the old deck and of the main page.

## 0. Before the day

1. The old deck has been opened once, with a connection, since the last round was saved, by the learner,
   as the owner: it then holds every round and has finished what an entry on a claim still owed its cards.
2. An owner who signs: the weekly merge (`claims-weekly`) has run since his last entry, and no round
   prepared before that merge still waits to be saved. Signatures are not copied (`references/deck.md` §8).
3. Tell the learner: "Moving your cards takes about ten minutes. Please close the flashcards on every device
   and review nothing until I say so."
4. No round is saved, closed or prepared, and no scheduled task that writes to either artifact runs, until step 8.

## 1. Backup of both artifacts

For OLD and for NEW: `get_artifact` (note `version`; `read` must be `owner`, else stop), `list_files` (save the
answer as `W/old-files.txt` and `W/new-files.txt`), `read_file` with `paths` for every file (at most 32 a call),
each copied to its served path under `W/backup/old/` and `W/backup/new/`, `read_declaration` and
`db_rules_get` (saved), and every collection as in step 2. Ask the learner to save the deck's own
**Export** (CSV and Anki) too, before step 3.

## 2. How a database is listed

For each of `cards`, `figures`, `figure-marks`, `deck`, `signatures`: `db_list` with `limit: 1000` and
`as_file: true`; follow `nextCursor` until it is empty. Copy the saved files, without opening them, to one
folder as `cards.1.jsonl`, `cards.2.jsonl`, `figures.1.jsonl` … An empty collection gives no file. Then tell
the tool what only the answers said, the count over all pages and that the last cursor was empty:

    M listed --lists W/old --ended --count cards=278 --count figures=0 --count figure-marks=0 --count deck=2 --count signatures=0

A document listed as `tooLarge`: `db_get` with `as_file: true`, saved beside the list as
`figures.get.<id>.jsonl`. `db_usage` gives the number of all documents: it must be what `inventory` finds.
Each reading goes into a **new** folder.

## 3. Close the old deck

    M closed-page --url "<the main page's link>#cards" --out W/closed.html

`publish_files` to OLD: `W/closed.html` as `index.html`, `base_version` as noted, nothing else. Its other
files, its database and its declaration stay. From now on it cannot review. Wait one minute: a page
left open moves to the new version at its next quiet moment.

## 4. Read and plan

1. List OLD into `W/old`, and NEW into `W/target` (the same five collections; its `cme` collection is not
   read and never written).
2. `M inventory --old W/old --database-total <db_usage of OLD>`. Any `problems`: stop and look.
3. `M plan --old W/old --old-files W/backup/old --target W/target --slug NEW --out W/plan`

   It writes `calls/001.json` …, and proves with the deck's own scripts that the new page will show the same
   cards, due dates, cards set aside and queues for 60 days. When it stops because entries on claims are
   not in the bank, open the deck again (Going back), run the merge and begin at step 1;
   `--signatures-merged` is only for entries known to be in the bank or given up by the owner.

## 5. Copy

For each `W/plan/calls/NNN.json`, in order, one at a time: call the tool it names with its `arguments`
exactly as they stand, then wait 2 seconds.

**A call that fails or whose answer never came:** send the same call once more, unchanged: its
`idempotencyKey` makes a second sending harmless. Fails again: stop; list NEW into a new folder and run
`plan` again into a new `--out` with that `--target`. It passes over what is there, identical, and writes
calls for the rest. Were documents deleted from NEW in between, add `--attempt 2`: an old key would be
answered without writing.

The arguments are typed by the assistant from the file: a path or a file name can be mistyped, and the tool's
answer would not show it. Nothing is proved by the calls having gone through; only step 6 proves them.

## 6. Compare

List NEW into a new folder `W/after` and run

    M compare --plan W/plan --target W/after --save W/compared.json

Exit 1: a difference, named by document id. Do not switch. A document only missing: step 5 again.
Different or extra: find out who wrote it before anything else.

## 7. The last check of the old deck

Just before the switch list OLD once more into `W/again` and run `M changed --old W/old --again W/again`.
Exit 0: go on. Exit 1: something was written after the reading (a page still open somewhere). Carry it over:

    M plan --previous W/plan --old W/again --old-files W/backup/old --target W/after --slug NEW --out W/plan2

It writes only what changed in the old deck, with the versions the target has. Send its calls
(step 5), compare against `W/plan2` (step 6), and do step 7 once more, `--old W/again` this time.

**Any number of carry-overs, before or after the switch:** `--previous` is always the **last** plan that was
made, sent or not. Its manifest passes on which versions this tool wrote, and `compare` notes in the plan's folder what it
saw arrive; so compare after every copy. The tool writes over a document only while the new page still holds what
the tool put there: a card reviewed there, `deck/days` and every other document of the page's own are never written.

## 8. Switch

The card files and the ledger that says where the cards live go out in **one** `publish_files` call. `J` is
a new, empty work folder, `cme.py` the engine of the installed skill (`scripts/cme.py`).

1. Read NEW as any job does (`references/publishing.md` §1) into `J/store`, with every
   `data/sessions/<id>.json` it has: only then are the claims of cards sent earlier looked up for a
   signature from now on (`deck.cards_to_sign` says how many). Note its version, `V`.

       python3 cme.py open --work J --store J/store --version V
       python3 cme.py settings --work J --deck-home page --link "<the main page's link, without #cards>"

   It prints `deck` (`was: own`, `home: page`) and `files`: the ledger, the page file, whose `deck.home`
   is now `page`, and every file of the page when NEW still holds an older one (`page_upgraded`). The
   old deck's link is kept in the ledger, `cards_on_page.url`, for going back.
2. The card files, for the same version:

       M files --old W/old --old-files W/backup/old --listing W/old-files.txt --target-listing W/new-files.txt \
         --slug NEW --base-version V --out W/files

   (after step 7 carried something over: `--old W/again`).
3. One `publish_files` call: `slug` and `base_version` of `W/files/publish.json`, and as `files` its list
   followed by the `files` that `settings` printed. No path is in both. NEW needs
   `{"db": {}, "user": {}, "downloads": {}, "ui": {"claims": "all"}, "desktop": {}}`
   declared, keeping anything else declared, its rules too; when something is missing declare the full set before
   step 1, since that makes a new version. One refused as unavailable: leave that one out and go on.
   Refused because the version moved: begin at 1 again with a new `J` and a new `--out`.

Never publish the card files before step 6 has passed: a page opened on them with an empty database would add
old rounds as new cards. Never without the ledger: the next save would send its cards to the old deck.

Then:

1. Open the page's cards view once. The number of cards waiting is `compare`'s `queue` (a deck filtered by
   nothing, on the same day), and a card's answer side looks as before.
2. Tell the learner that the cards are there and that he can review.
3. An owner who signs: set signing up afresh on NEW (`references/deck.md` §8), only now.
4. `M report --plan W/plan --compared W/compared.json --out W/report.txt` (the last plan) and give it to him.
5. The next day: list OLD again and run `changed` against the last reading. A late review: `plan --previous
   <the last plan>` as in step 7 with a **fresh** list of NEW, its calls at once, then a new list of NEW and

       M compare --plan <that plan> --target <the new list> --after-switch --save W/compared2.json

   From the switch on `compare` needs `--after-switch`: what the learner has done on the new page is then
   `learners_own` (`ok` true, `same` false, exit 0), and anything that takes a review or a document away, or
   that did not arrive, is still a difference and exit 1. A rating undone since the plan was made is named too:
   ask the learner. A call refused because a version moved: he reviewed meanwhile; list NEW and plan again.
   A card reviewed on both sides stops the plan: `--keep-new` keeps the new page's version of
   every such card, and what was left behind is not asked about again; say so to the learner.

## Going back

`M closed-page --restore` prints it. Before the switch (step 8) going back is only step 3 undone: publish the
backup's `index.html` to OLD; what was copied into NEW does no harm there, and a later plan refuses
whatever of it differs by then. After the switch, also, before any round is saved:

    python3 cme.py open --work J --store J/store --version V        (a new J, NEW read afresh, as in step 8)
    python3 cme.py settings --work J --deck-home own

and publish the `files` it prints. The link is the one the ledger kept (`cards_on_page.url`); `--deck-url
<link>` only when it kept none. The page then says that the cards are on the older deck page and links to it.
The card files may stay: at `own` nothing reads them. Reviews made on NEW since then stay there: they are
not carried back.

The old deck is deleted by nobody but the owner.

## Rehearsal, before the real move

The whole of the above on a throwaway artifact, private, with the learner's real data: create it with the new page and
`{"db": {}, "user": {}, "downloads": {}, "ui": {"claims": "all"}, "desktop": {}}`, and use its id as NEW. OLD is read and never written: leave out steps 3, 7 and the
ledger. Check there what the tool only assumes:

- `db_list` with `as_file` saves one object a line with `id`, `data`, `version` and `updatedAt`, with nothing
  around them, whole for pictures too (or `tooLarge` without `data`), and what `db_get` with `as_file` saves then;
- the answer's count is of its own page (the tool wants the sum over all pages);
- `db_write_files` takes `calls/001.json`'s arguments as they stand, with files outside `/tmp`, and answers a
  second sending with the same key without writing;
- a document written comes back the same: `compare` says so;
- `list_files` gives the `sha256` of the bytes that `read_file` saves;
- the link on the closed page opens the cards from inside the Claude app;
- a `publish_files` of `index.html` alone leaves OLD's declaration and database as they were (try it on
  a second throwaway).

**Done once, on 2026-12-23**, on a throwaway artifact with the real data: what is said above of `db_list` and
`db_write_files` held, and every document came back identical. The deck had no pictures, so `tooLarge` and
`db_get` are still untried: a deck with pictures is rehearsed again.

**The first real move, 2026-12-23**, the owner's: 280 documents, 278 cards, 445 reviews, read back the same;
the old page closed at 18:46 and the new one was there at 18:54. The server put the page inside the base style
of the old single-file page (`publish_files` answers with a warning): `folio.css` undoes that style.

Then stop the copy half-way on purpose, go on as in step 5, and change one review by hand to see `compare` find
it. Delete the throwaway with the owner's word, and `W` once the owner has his report and a backup.
