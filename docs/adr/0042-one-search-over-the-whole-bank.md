# One search over the whole claims bank, by subject

A round read only the claims of its items' own sub-topics (ADR 0032, #401). A case of neutropenic
enterocolitis in which potassium is replaced found nothing of what the bank holds on potassium,
and the examiner was not told to look in the bank at all. The bank is also about to grow from
4,000 claims to perhaps 40,000, many of them filed under a sub-topic with no numbered point:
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
  round, or a plain line that there is none. No more than three come from one source while another
  has something. Withdrawn and lapsed claims never come; a contested one says it is to be read
  again.
- **Matching is the engine's own, in whole numbers.** Words are compared by stem and in either
  spelling, as the evidence library's are; a claim's labels, its statement, and its source's title
  and point's words in the blueprint count 4, 3 and 1; each part of a search is weighed by its
  rarity in the bank; ties fall to the standing, the tier, the year and the id. SQLite's full-text
  index was measured and works, but its rank is a floating-point number and it may be missing from
  a Python: this way the same bank and words give the same claims in the same order everywhere,
  and there is no second path to keep alike.
- **The bank publishes one bundle**, all claims and readings in one compressed file with a hash of
  its content, on a branch of its own, each time its `main` changes, as the episode index is
  (ADR 0027). The engine prints the line that fetches it and never goes to the network. A bundle
  that is missing, cut short or not what its header says is not read; the command says so and the
  round goes on as before. The version printed is the bank's commit and that hash.
- **A found claim a round cites is one of its own from then on.** The author searches with the
  plan's item (`--item`), and what is found is kept beside the plan (`claims_found.json`), sealed
  with the round. Once cited, a claim gets the same draw for reading again, the same checks, the
  same place in the evidence file and its reading goes to the bank. One that is found and not
  cited goes nowhere. The file carries a seal under the learner's own secret, since the author
  writes in the same folder and a claim's standing must be the engine's word.
- **While grading, nothing is drawn.** The examiner searches only for what an answer raised, and
  may use a claim as the bank says it may. The search and its time are noted in the work folder.

## Measured (2026-12-23, on a shared two-core machine)

On the public bank (4,063 claims, 0.4 MB compressed) reading and searching takes about 0.3 s; on a
bank ten times that size (40,630 claims, 4.6 MB) about 2 s, whatever the number of searches in the
call. The benchmark (`search_cases.json`, thirty-two side problems; `maintain.py search-eval`) and
its floor are in that file; the bank's `bundle` workflow runs it on every build. It judges a claim
by what its statement says, not by its id, so that it holds while the bank grows. It holds nothing
back: a red benchmark is for a person to read, and the newest claims are published all the same.

## Considered

- *The files of every sub-topic, fetched one by one*: some 300 downloads a round.
- *A model choosing among the bank's sub-topics*: reads far more than a search, and differs from
  one run to the next.
- *A label from any writer, tidied later*: five spellings of one subject find a fifth each.
- *Embeddings*: a dependency and a model, neither of which the engine may have.

## Consequences

- The plan's own claims still come a file a sub-topic (`claims`); the bundle is one more line of
  the same script. Whether it should replace them is open.
- A synonym that two subjects share (an abbreviation with two meanings) finds both. An
  abbreviation that is an everyday word counts only when typed in capitals.
- The bank holds a copy of the labels alone (`subjects.txt`), held equal to the list by its parity
  test, so a change of the list is two pull requests: here first, then there.
- Not here yet: the labels on existing claims (#802), a count of the searches that found nothing
  (#793, decision 10), and what a round used from a search while grading, in its record (#804).
