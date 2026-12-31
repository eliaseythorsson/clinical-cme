# Corrections, retractions and old reviews

Issue #807 (spec #793, decision 14). A retracted article stops teaching at once, a corrected one is
read again, and a review older than five years is held against what has come since. It runs as a
step of the monthly watch (`tasks/monthly-watch.md`). `article_watch.py` asks PubMed's program
interface; **none of the watch's web searches are used**.

**The hard rules.** Titles, ids and counts only, never a document's wording. Claims are changed in
the owner's private bank alone: the tool refuses a clone GitHub does not say is private.

`X` holds `library.db`, unpacked from branch `index` of the private library; `K` is a fresh clone of
the private bank; `T` the folder with the tools: `article_watch.py`, `library_articles.py`,
`library_records.py`, the five `passage_*.py`, `evidence_index.py`, `library_format.py` and
`claims_format.py`.

1. **Ask.** `python3 $T/article_watch.py check --index $X --bank $K --out $W/watch.json`. It asks
   about every library document with an identifier, and every paper a claim was read from.
   Without access to the bank leave out `--bank` (without the index, `--index`): `not_read` names
   it, and it goes into the report. `no_answer` is papers PubMed did not answer for. Run it once
   more; what is still unanswered is reported as such, never as "nothing found".
2. **Act**, where the bank was read: `python3 $T/article_watch.py file $W/watch.json --bank $K --date
   $TODAY`. Every claim of a retracted paper lapses, whatever its kind: no answer, card or
   teaching rests on it from the next round on. The claims of a corrected paper, and those that rest
   on a retracted one, are due to be read again and stay in use meanwhile.
3. **Old reviews.** `python3 $T/article_watch.py looks --index $X --bank $K --out $W/looks.json`. For each
   entry judge from the titles in `found` whether a newer guideline or review answers the same points,
   and write `answer`: `"none"`, or `"newer"` with `chosen`, the PubMed ids. Then `file-looks
   $W/looks.json --bank $K --date $TODAY`. The document is not asked about again for a year, and its
   claims stay in use.
4. **Land it:** in `$K`, a commit on a branch `watch/<RUN>` (the UTC time without colons), then `python3
   tools/bank_push.py --main` when the task's prompt says that it may put checked changes on the bank's
   `main` itself. Otherwise `python3 tools/bank_push.py`, which pushes the branch only, and one pull
   request for it, whose body begins with the sentence that `tasks/README.md`, "Landing a run's work",
   gives for landing it and "Do not press Merge". The report then says first: "retracted claims stay in
   use until <the pull request> is landed". Nothing to commit: nothing to land.
5. **Report**, one line each, nothing where there is nothing: retracted (the file or id, claims
   lapsed; the owner takes the file out of the library), corrected or under concern (claims to
   read again), newer than an old review (title and year of the newer one, for him to add), papers
   without an answer, `no_identifier`, `not_read`.

**Read again.** `python3 $T/article_watch.py due $K` lists the claims still due. Claims weekly gives them
to its audit reader before the sample: the claim's page, and the notice itself (`notice`, by
`fetch_source.py pmid:<notice>`), since the library may hold the article as it was before the
correction. A claim the correction changes gets a reading that disagrees; when it is then corrected, its
`locator` names the notice (`<place>, with the publisher's correction, pmid:<notice>`), so that the next
reader reads both. An agreeing or disagreeing
reading of a later day takes it off the list; one of the same day may have been made before.
