# One search over the whole claims bank, by subject

A round read only the claims of its items' own sub-topics (ADR 0032, #401). A case of neutropenic
enterocolitis in which potassium is replaced found nothing of what the bank holds on potassium,
and the examiner was not told to look in the bank at all. The bank is also about to grow from
4,000 claims to 130,000 or more, many of them filed under a sub-topic with no numbered point:
nobody reads a list that long, so a claim no search finds is as good as missing (spec #793,
decisions 6 to 9; #801, #802).

"Potassium repletion", searched as typed, found nothing in the bank of 2026-12-23; with synonyms
for both words it found ten claims. The words are the problem, not the index.

## Decision

- **A subject list ships with the engine** (`templates/subjects.json`): a label, its synonyms,
  both spellings, drug names, and the broader labels it falls under. A claim may carry one to six
  labels (`subjects`), and only labels of the list. A label is added to the list first and used
  second; nobody invents one on a claim. A claim without labels stays valid and is found by its
  words.
- **One command for every role, `claims-search`.** A few words in; at most eight claims out, from
  any branch, each with its statement, source, kind, standing, point and what it may do in this
  round, or a plain line that there is none. Withdrawn and lapsed claims never come; a contested one says it is to be read
  again.
- **The database finds, the engine ranks.** A fetched bundle is indexed once, in the work folder,
  with SQLite's full-text search over folded text, as the evidence library's is; it says which
  claims hold a phrase, never in what order. The order is the engine's, in whole numbers, so the
  same bank and words give the same claims in the same order on every Python. A claim's labels
  count 4, its statement 3, both together 1 more, being filed under the subject (its source's title,
  its point's words) 1 more; two subjects of a search that a claim's labels both name count as standing
  near each other (#802, below); a subject named by two others ("potassium replacement") is also found where they stand
  apart ("supplement the potassium"); each part of a search is weighed by its rarity in the bank.
  A Python whose SQLite has no full-text search says so, and the round goes on without; so does one
  whose index is damaged, after building it once more.
- **When hundreds of claims say as much**: a claim labelled with the subject comes before one that
  mentions it, then what stands near what, then the sub-topic asked for, then the standing, the
  tier, the newer source and the id. A document's second claim counts for three quarters of its
  first's worth, the third for three fifths, so each document that says as much gets a claim
  before any gets two, while the one guideline on a subject may still give several. Of claims whose
  statements are the same word for word, an answer gives two and counts the rest.
- **The bank publishes one bundle**, all claims and readings in one compressed file with a hash of
  its content, on a branch of its own, each time its `main` changes, as the episode index is
  (ADR 0027). The engine prints the line that fetches it and never goes to the network. A bundle
  that is missing, cut short or not what its header says is not read; the command says so and the
  round goes on as before. The version printed is the bank's commit and that hash.
- **A found claim a round cites is one of its own from then on.** The author searches with the
  plan's item (`--item`), and what is found is kept beside the plan (`claims_found.json`), sealed
  with the round. Once cited, a claim gets the same draw for reading again, the same checks, the
  same place in the evidence file and its reading goes to the bank. One that is found and not
  cited goes nowhere. A claim the plan set aside is never found, and each search judges anew all
  that the file holds: one the bank has since withdrawn leaves it, and the author is told. The
  file carries a seal under the learner's own secret, since the author writes in the same folder
  and a claim's standing must be the engine's word.
- **The author's searches are the list of side problems** (2026-12-24, #803): the author names no
  list elsewhere that a later step would have to trust. They travel inside the prepared round, by
  part, and `save` writes them into the session document (`claims_used`) with how many cited claims
  come from another sub-topic than the part's items, for the parts played only.
- **While grading, nothing is drawn.** The examiner searches only for what an answer raised, and
  may use a claim as the bank says it may. The search and its time are noted in the work folder.
  Each claim comes with its source line, in which the engine writes the expert-opinion mark; the
  examiner notes the ones used and why, and `save` keeps searches, time and use in the session
  document (#804). The bank is fetched when the first message is filed, the learner's own too.

## What limits an action (2026-12-31, #937; #936)

A search for a test finds what is said for it, and among hundreds of claims the three that spoke against
asking for it in that patient were not in the eight given. So the same command asks the other way:
`claims-search --demand '<sub-topic>: <action>'` gives at most five claims that **limit** the action, or
says that it found none, which is never worded as "nothing speaks against it". The engine's own callers
(the grading form, the checker's list) use `limiting_claims`, on the same index.

- **What limits is a table of words** (`claims_cues.py`): not needed, no evidence, not to be waited for,
  optional, only if, another is preferred. The index keeps one number a claim from it, in the same build.
- **The words must be said of the thing asked for** (`claims_limits.py`): in its clause, on its side, and not
  of what it only comes with. A demand to stop something is limited by what speaks for going on.
- **Names are read strictly**: an abbreviation only in its capitals, and no word that merely shares a stem.
- **Each thing the demand names is looked for on its own.** The item's own condition never is. A general
  word (ultrasound, imaging) needs what the demand says beside it, or limits as such in the case's patients.
  Two actions in one line are no circumstance of each other: a claim that holds both is no nearer the case.
- **The subject list tells what a thing is.** "No drug has been shown to help" limits what a patient is treated
  with, not a test, a referral or a kind of care (`_NO_TREATMENT`), and a condition filed under a substance is
  not the substance. A new test in the list that stands under a disease only is named in `_NO_TREATMENT` too;
  forgotten, it gets a claim beside the point, and none is lost.
- **A claim's `subjects` tell its patients only**: labelled with the case's condition it is on that condition,
  whatever its words. What it limits is read from its words, since a label has no place in the sentence. Where
  the topic names no condition (palliative care, transfusion), what is filed there is on its patients.
- **In order**: how strongly the words limit, how near the claim is to the case, whether it names the very
  thing, what else of the demand it holds; whole numbers, then the claim's rank as in the other searches.
  A claim on other patients only is counted (`other_patients`) and not given.
- **A demand is recorded apart from a search** (`demands`): one that nothing limits is no subject the bank lacks.

Measured on the owner's bank of 72,888 claims, counts only, each sample read by one model, which is a
lenient judge of its own work:

- *Words.* Of 120 random recommendations in which the table found nothing, 7 clearly limited something and
  6 weakly; an earlier sample gave 8 and 9. The prototype's words missed 21 and 10 of 130. What each sample
  showed was then added to the table, so the present figure is probably a little better, and is not known.
- *Whole search.* From 160 random claims of any kind, 68 that limit an action were given a demand each, half of
  them asked from a sibling sub-topic. Before anything was changed on their account, 13 had the very claim
  in the first five and 38 more had another that limits the action as well: 51 of 68. **About one demand in
  four got none that fits.** After mending what they showed, 17 have the very claim (the prototype: 10).
- *Well-supported actions* get claims too, many of them narrow or beside the point. Nothing here decides alone.
- *Benchmark*: 31 limiting cases, 30 with a claim in the bank: 23 have a good one first, 28 among the five; the
  same on the bank with labels on 5,313 claims.
- *Time*: eight demands in one call at 50,000 made-up claims 1.0 s of processor time, the index 3.6 s.

**A new sample** after a change of the table: draw at random from the claims in which `cue_mark` finds nothing,
with a seed not used before, read them, and count those that limit; for the search, draw from all claims and
write the demands before running them. Never judge it on a sample it was changed for.

Known gaps: a fact said in words that share nothing with the demand; a sentence that limits by a figure or a
consequence alone; a name the subject list lacks; and `culture`/`cultures`, which `fold_text` gives two stems
(the search for limiting claims works round it, the search by words does not).

**Links** (2026-12-31, #942; ADR 0044's amendment): what a dispute has shown to limit a claim or an action comes
before what these words find, in this search and in the one by words, within the same number of claims.

## The order in which it goes live

Until this version an engine refused a whole bank file when one line held a field it did not know.
A plugin installed before it would so lose every claim of a sub-topic at the first claim there with
`subjects`. Therefore, in this order:

1. this engine is merged, and
2. the installs are updated (a plugin updates when its user updates it: ask each tester, and look
   at the `engine` their submissions name), and only then
3. `subjects` appears on a claim in the bank's `main`, whoever puts it there: a labelling pull
   request, or an author's brief that asks for labels. No brief asks for them yet; that waits too.

The bank's own part (`subjects.txt`, its check, the bundle) puts the field on no claim and may be
merged once the engine is.

In a private bank (ADR 0044) the order is the same, for the installs that read that bank: the owner's
plugin on every device and in every scheduled task first, then a first labelled claim. An install that
is older reads the files that hold no label as before, and refuses each file that holds one.

From this version on, what is read from the bank is cut to the fields the engine knows, so the next
new field needs no such order. A field that restricts what a claim may do still does: an older
engine does not see it, so the claim's standing must say it too. A new value of a known field (a
new kind) is a fault of its line as before, and refuses the file.

## A bank of the learner's own (2026-12-24, #844; ADR 0044)

- **No bundle is published.** A private repository runs no workflow for it, and a round cannot fetch
  from a public address. `scripts/bank_repo.py bundle` brings the repository's claims and readings
  and writes the same file in the work folder; the script line that fetches the plan's claims does
  it last, and a session that has none (the one that grades) is given the line by `claims-search`.
  It names no sub-topic, and its failure stops nothing.
- **The file says whose it is** (`place`). One of another bank is never searched: not the public
  bank's for a learner with their own, nor the other way.
- **A bank on the page** is searched in the parts that the session holds, which the answer says, with
  how many there are: to bring all of them through tool calls would cost more than a search gives. A
  bank that is to be searched whole belongs in a repository, or in a folder store.
- **The benchmark is run by hand**, since the public bank's `bundle` workflow is retired with it (#846): in
  a clone of the private bank `python3 tools/build_bundle.py --out <file>`, then here `python3 maintain.py
  search-eval --bundle <file>`. When the search, the subject list or many claims have changed.

## Measured (2026-12-23, on a two-core machine that other jobs kept busy)

| | the public bank, 4,063 claims | made up to 150,000 claims |
|---|---|---|
| the bundle | 0.4 MB | 10 to 17 MB |
| building it (the bank's workflow) | 0.8 s | 31 s, 0.9 GB of memory |
| its index, once a round | 0.3 s | 11 to 14 s, 0.23 GB; 121 MB on disk |
| one search | 0.03 s | 0.05 to 0.9 s, under 0.1 GB |

So the bundle stays one file; the fetch and the index are done behind the scenes, before the
author starts and while the learner answers. A first form that read the whole bank into memory at
every call took 22 s and 1.2 GB at 150,000 claims. The larger bank was the public one repeated
with each statement's words shuffled: right for size and speed, no test of what is found in it.

The benchmark of the search by words (`search_cases.json`, thirty-two side problems; `maintain.py search-eval`): with the
shipped list of 2,289 labels, and none on any claim yet, 28 cases have a claim worth finding first
and all 32 one among the eight. The floor is one below each; the bank's `bundle` workflow runs it
on every build. It judges a claim by what its statement says, not by its id, so that it holds
while the bank grows. It holds nothing back: a red benchmark is for a person to read, and the
newest claims are published all the same.

At 50,000 and 150,000 made-up claims (2026-12-24, processor time; `python3 tests/test_scale.py N`,
in either repository). The limits are held by a test at 50,000 in each:

| | 50,000 | 150,000 | limit at 50,000 |
|---|---|---|---|
| preparing: seven items on the largest sub-topics (`claims --fetched`) | 3.5 s | 11.5 s | 20 s |
| the index, once a round | 3.6 s | 9.8 s | 20 s |
| eight searches in one call | 0.6 s | 1.5 s | 5 s |
| `check.py` | 5.2 s | 13.5 s | 30 s |
| the signing list (`build_queue.py`) | 10.3 s | 26.4 s | 30 s |
| the bundle | 6.6 s | 19.2 s | 40 s |
| weekly: sample / file 50 readings / lapse 20 editions / demote | 6 / 18 / 13 / 10 s | 16 / 41 / 27 / 27 s | 30 / 60 / 60 / 60 s |

The bank's tools took 834 MB at 150,000. Whether the search finds the right claims among real ones is
another question: the benchmark is to be run again once they are in.

## What labels are worth (2027-01-01, #802)

All 72,888 claims of the owner's bank in use, the same bank with and without their labels. The benchmark:
31 first and 31 listed without, 31 and 32 with them and the order as it was, 32 and 32 with the order as it
is now. How many of the 256 claims given match its patterns stays at 230, 228 and 229, since a pattern reads
words: of the claims it turned down, several that a label had brought were worth finding.

So 64 searches were written before any was run, and each claim given was read without its labels and without
knowing which way of searching gave it: 24 to choose the order on, 40 kept until it was fixed. Counts only;
one model wrote, read and judged, so they say which way is better and not how good the search is.

| worth finding among the eight | no labels | labels, the order as it was | labels, the order now |
|---|---|---|---|
| 24 searches to choose on (192 places) | 99 | 110 | 117 |
| **40 searches kept apart** (320 places) | 185, first 32 | 194, first 32 | 195, first 33 |

- **Labels help, by a little**: of the 40, 13 searches got more that is worth finding and 4 got less.
- **The new order adds next to nothing to that** on searches it was not chosen on (6 better, 5 worse). It
  stays because a claim labelled with both subjects of a search is no longer put behind one that has the two
  words near each other, which was what took a benchmark case from first place.
- **A bank without labels** is searched as before: the same counts on the 40.
- *Tried and left out*: a narrower label at 4 as well (fewer good ones first: what is asked for by its broad
  name was pushed down by its kinds); a mention without the label counted down (no gain); each abbreviation
  read only in its capitals (no gain). A name whose stem is an everyday word (ORS, `or`) is no
  longer looked for in the text.

## Considered

- *The files of every sub-topic, fetched one by one*: some 300 downloads a round.
- *A model choosing among the bank's sub-topics*: reads far more than a search, and differs from
  one run to the next.
- *A label from any writer, tidied later*: five spellings of one subject find a fifth each.
- *A bundle for each domain, with an index of subjects*: needed only when one file is too large to
  fetch in a round; at 150,000 claims it is not.
- *The database's own ranking*: a floating-point number, which need not be the same everywhere.
- *Embeddings*: a dependency and a model, neither of which the engine may have.

## Consequences

- The plan's own claims still come a file a sub-topic (`claims`); the bundle is one more line of
  the same script. Whether it should replace them is open.
- To watch as the bank grows: only statements alike word for word count as copies. One
  recommendation put in slightly other words by six guidelines can still fill an answer. To take
  them for one by likeness would also hide a claim that differs in a drug, a dose or a "not".
- A synonym that two subjects share (an abbreviation with two meanings) finds both. An
  abbreviation that is an everyday word counts only when typed in capitals.
- The bank holds a copy of the labels alone (`subjects.txt`), held equal to the list by its parity
  test, so a change of the list is two pull requests: here first, then there.
- Not here yet: the labels on existing claims (#802).
- **What was looked for in vain is counted** (#805; #793, decision 10). A round's searches that found
  nothing are kept in its session document, sealed until the save; the save then counts their
  subjects in the ledger, one a round. Only labels of the subject list are kept, since an
  examiner's own words come from an answer: a search that names no subject of the list is not
  counted. `claims-wanted` lists the five most frequent that the bank, asked again, still has
  nothing on, and dismisses one for good. The counts stay in the learner's store: no submission to
  a bank holds them, so another learner's reach nobody. The library update, a chat with the owner,
  names the five. The claims weekly does not: it reads no learner's ledger.
