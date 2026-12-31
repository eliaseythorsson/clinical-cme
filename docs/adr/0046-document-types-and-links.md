# A library document has one record: its type, and what it answers

The evidence library was built for guidelines: a file was named after the tag a decision point
cites, and every claim from it was tier 1. Good reviews, teaching articles and trials are now
library documents too (spec #793), and nothing said which was which, nor which decision a document
without a cited tag answers. Decided with issues #797 and #798.

## Decision

- **One record a document, in the library's own `library.json`** (private). It holds the file's
  hash, the file, tag, type, title, authors, year, journal, DOI, PubMed id, https link, specialty, the
  sub-topics and points it answers, the date added and how the type was decided. The type is held
  there and nowhere else; the build copies type and links into the index. A record belongs to the
  file with its hash: a moved file keeps it, a replaced one is recognised anew.
- **Six types, each with its tier**: guideline and product text 1; trial and systematic review 2;
  review and teaching article 3 (`library_format.LIBRARY_TYPES`).
- **Two witnesses decide the type**: PubMed's publication type, and a reader of the first pages.
  Where they disagree, or neither says, the document gets the type of lower trust and is `unclear`.
  PubMed not answering is not silence: the document waits at the lowest trust and is asked about
  again. A mistake may make a claim too weak, never too strong. The owner is asked only about
  unclear documents, and his word stands above both.
- **What was already there is not typed again.** At the first update, a document the last built index
  holds under a tag the blueprint cites is a guideline or product text. After that a file's name
  is evidence of nothing: a review saved under a guideline's name is recognised like any other, and
  an article never gets a tag the blueprint cites.
- **Links stand beside the blueprint, never in it** (ADR 0011 stands). A decision point's sources are
  the tags its bracket cites, then the documents whose records link to it. One place says so,
  `library_format.PointSources`; the topic cards and the passage pass (select, gather, copytest, the
  record of empty points) ask it. An edition replaced on record is no linked source.
- **A pass over guidelines reads tier 1 only.** A linked article is a source of its point and is
  read by the pass for articles (#799, `docs/article-pass.md`), not by the one that writes tier 1
  claims. That pass reads a document whole for the sub-topics of its record; the bank keeps which
  documents have been read for which sub-topics (`passes/documents.jsonl`), so a link added later is
  read for and nothing else is read twice.
- **The owner's corrections lie in his private bank** (#800, `passes/corrections.jsonl`), since he makes
  them in any chat and `library.json` is on his Mac. The passes lay them over the index at once;
  the next update of the library puts them into the record. The record and the index's header keep when
  each thing was last said (`corrected`), and only a later word changes it. The document's claims change with it and
  keep their ids, history and signatures.
- **The Signing view says the type of each claim's document** (#800), and marks a tier 3 claim "Expert
  opinion", signed or not. A claim with no type, from before there were types, shows its tier in words.
- **Names and folders (#798).** A new article is named `<journal or series> <short title> <year>`, a
  new guideline by its tag, and every document lies in one folder by specialty, the blueprint's
  domains. A document that was there before its folder had records keeps its file name. The model's
  kept reading and the "checked" mark move with the file; the other answers are kept by the
  document's hash. A run is on record before its first move, so it can be finished or undone;
  nothing is overwritten or deleted, and a file the owner has moved since is left there. The
  owner's own files move for the first time only by a plan he was shown.
- **A folder with no records builds as before**: nothing here is needed by a learner who does not
  use it.

## Considered

- **Links written into the blueprint's brackets.** It would change the ledger's content, and a
  learner's own blueprint, and a wrong link would be hard to take back (ADR 0011).
- **A table of its own beside `library.json`.** Two lists of the same files drift apart; the owner
  already writes tags and "checked" marks in this one.
- **The type decided by words on the first page alone.** A review of a guideline holds a
  guideline's words. The words only take trust away: a document is no guideline without one.
