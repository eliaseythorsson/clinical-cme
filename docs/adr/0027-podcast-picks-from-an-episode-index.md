# Podcast picks come from an episode index, matched by keywords

In round S0045 (2026-12-07, version 8.4.0) the Listening section found no episode for any of
five topics, although listed shows had fitting episodes. The route of #193 and #211 had four
weak points: the checkers fetched feeds with `curl` from a shell whose network is limited to an
allowlist; only an episode's own Spotify page counted as verified, and those pages are rarely
returned by a search and not readable by a page fetch; a lead that could not be verified was
thrown away; and everything was searched for live, at round time, by the model. Decided with
the owner on 2026-12-07 (#238): the episodes are indexed outside the round, and the round only
matches keywords against the index.

- **The index.** `episode_index.py` (the maintainer's, `maintain.py episode-index`) reads the
  feed of every show on `templates/podcast_shows.json` and on `episode_shows_extra.json`, asks
  Apple's directory for the show's id and each episode's Apple Podcasts page, and writes one
  gzip-compressed JSON-lines file: show, date, minutes, title, the feed's identifier of the
  episode, its own page, its Apple page, its description. A GitHub workflow builds it weekly and
  publishes it as the only commit of the `episode-index` branch. Not on `main`: every commit
  on `main` is a plugin update. First build: 84 shows, 14,362 episodes, 5.4 MB, of which 9,961
  have an Apple page (Apple's lookup gives a show's newest 200).
- **The engine still never goes to the network.** The examiner downloads the file into the work
  folder (the shell reaches GitHub in a cloud session); `listen-match` reads it there. Without
  it, the engine reads `templates/episode_snapshot.jsonl`, the newest episodes of each show
  without their descriptions, kept under the plugin's 256 KiB limit for one file.
- **Which items.** Up to three episodes a round, one per item, by a fixed rule: a confident
  error, then the lowest score, then the case before a question. Before the scores are
  written the rule reads the marks.
- **The ladder.** Three rungs of keywords: the gap the learner showed (written by the examiner
  after marking), the topic (`names:` in the kit) and the broader field (`broad:` in the kit).
  The specific rung needs a word of the topic's too. Best first: specific in the title,
  specific in the description's first 500 characters, topic in the title, specific further
  down, topic in the description, then the broad rung; within one, for a specific match the
  topic in the title before the topic in the notes, then the learner's trusted shows,
  a title that is about the keyword rather than a list of segments, a known length, the newest.
  The owner's rule was "the first rung with an episode"; in the first run on real data an
  episode that only mentioned the gap far down its notes beat one titled on the topic, so a
  title on the topic now comes before that.
- **The links.** Two per pick, both from the index and copied by `save`, never typed: the
  episode's Apple Podcasts page when the index has it, and `https://pod.link/<Apple show
  id>/episode/<base64url of the feed identifier, unpadded>`, which opens the episode in
  whichever podcast app the listener has. Checked by hand on 2026-12-07 for identifiers that
  are a UUID, a web address and a host path. A show Apple does not list falls back to the
  episode's own page. Spotify links are no longer given: Spotify's episode ids can only be had
  through its developer API, which since 2026 needs the owner's Premium account.
- **Gone**: the checkers' episode search (`evidence_check.md` §6), the kits' candidate lines and
  their lint, `feed-match`, `feeds.json`, the feed parser in the engine (it moved to
  `episode_index.py`). A kit of an earlier version still runs: its candidate lines are passed
  over.

## Consequences

- A round's listening costs one download and two engine calls: about half a second, and no
  model search. The same index and the same keywords give the same picks.
- A show that is not on either list is not searched. Adding it is a line in a list and takes
  effect at the next weekly build.
- The any-app link depends on pod.link, a service run by one person. If it goes, the index
  still holds each episode's own page and Apple page.
- The snapshot ages between releases; the section says its date when it is used.

## Amended 2026-12-21 (issue #751): a shortlist, the examiner's choice, the learner's verdict

In round S0052 the index held the right episode for each of three items and the round gave a
news digest, an episode on another disease and an episode on one word of the gap. The index was
not at fault; the matching was, in two ways. It ranked by where a keyword stood, not by how much
of the item an episode covers: any one keyword was a match, a word of the gap in a title beat
the topic in a title, and the learner's list of shows won ties before a list of segments lost
them. And it gave one episode that nobody judged: the examiner saw a title, never a description,
and could take it or give nothing. Measured on thirty items of seven rounds against the index of
that day, a good episode was first for 16 and in the best five for 23; reordering the same
ladder gave 17 and 27. Decided with the owner on 2026-12-21:

- **A focus, not a ladder.** An episode is looked for per point that mattered, the case and
  the questions alike, up to four an item: its **core** (the one entity an episode has to be
  about, with its other names), its **points** (what the episode should cover: the decision, what
  was missed, the trial the teaching rests on) and its **broad** field. The examiner writes the
  foci after marking; the kit's `names:` (now one entity) and `broad:` fill a field left empty. A
  point with a subject of its own (a penicillin allergy label in a sepsis case) has that as its
  core: the old rule that a gap's words count only beside a topic word kept such episodes out.
- **Fit.** 0 to 1: where the episode holds a core word (title 1, opening lines 0.6, notes 0.3)
  times how much of the points it covers (0.55 with none, 1 with all; a rarer keyword counts for
  more; a keyword no episode holds counts for nothing and is reported). Only the broad field's
  words: a quarter of that. An episode on several subjects (a round-up, by its title) fits 0.6
  as well. Among equal fits a newer episode and a title that is mostly the entity come first.
- **Digests last.** A show that goes through a journal's issue or a week's papers (JAMA
  Editors' Summary, NEJM This Week and their like) is listed after every other, whatever its
  fit. The show lists say which (`kind`); for an index built before they did, a show most of
  whose titles are round-ups is one.
- **No length.** The 5 to 120 minute window is gone, and length is no part of the ranking: a
  short episode on a point the learner missed is the highest yield there is.
- **The learner's list of shows no longer ranks.** An avoided show is still never given. A
  trusted one comes first only among equal matches: the owner's own list was the shows he had
  asked to add to the index, a fifth of all episodes, and it won every tie.
- **The examiner chooses.** `listen-match --focus …` lists the best five episodes of each
  focus with the opening of their descriptions; `--pick` records the choice, one or none, and
  the links are still copied by the engine. This gives up "no model in the loop" of the first
  version: reading a shortlist costs about 600 tokens a focus (some 3,000 for a round with five
  foci). The same index and keywords still give the same shortlist.
- **Nothing rather than a weak episode, once weak is known.** The examiner may doubt a choice
  (`--doubt`). A doubted choice, and one whose fit is under the learner's bar (below), is given
  only in testing mode, marked as an unsure fit; otherwise it is withheld.
- **The verdict.** Every episode given is kept in the ledger (`listening.cases`: its focus, its
  fit, the show and title). In testing mode the close asks of each: good, weak or wrong, and a
  better one if the learner knows it; a verdict may also come later, in any mode
  (`testing-note`). The matching learns from the cases four ways: an episode given once is not
  listed again; a show's standing moves its episodes up or down (between about 0.65 and 1.15,
  slowly: three episodes' worth of prior); from eight verdicts on, the bar, the fit under which
  the episodes were not worth giving, is read off them; and at every testing note the newest
  judged cases are matched again against the index of the day, the counts kept in the note.
- **The index keeps what it had.** Each weekly build is merged with the one before: an episode
  a feed no longer lists, and the episodes of a show whose feed failed that week, stay. A busy
  or slow host is asked again. Six shows were added for blueprint domains that had none.
- **A benchmark.** `maintain.py listen-eval` matches thirty foci (`listen_cases.json`) against
  an index and counts the cases with a good episode first and in the shortlist (28 and 30 of
  30 on the index of 2026-12-21, by titles judged when it was written). The weekly job runs it
  on every build and fails under 24 and 28.

### Consequences

- The kit's `names:` has to be one entity; a kit of an earlier version, with a second entity
  among its names, still runs and lists that entity's episodes too, which the examiner passes
  over.
- A round's listening costs one download, two engine calls and the examiner's reading of the
  shortlists: about two seconds of matching for eight foci on the full index.
- What "good" means is the learner's own: with testing mode off nobody is asked, and the
  matching learns only from verdicts the learner volunteers.
- `rung` is no longer written; a session of an earlier version keeps it.

## Amended 2026-12-23: up to three episodes a point, and they may come again (#815)

Decided with the owner. One episode a focus threw away good second and third candidates, and an
episode given once was gone for good, listened to or not.

- **Up to three a focus**, each a clear fit by itself, best first; one or none stays normal. The first
  is named as its focus (`case.1`), the others `case.1b` and `case.1c`, so each has its own verdict.
- **What rests is what the learner marked as done**, not what was given: for six weeks from the mark, in
  the page's Library. Unmarked, an episode may be given again at any time. The same holds for further
  reading, which has no shortlist: `listen-match --done` names what not to point to.
- **An episode judged weak or wrong does not come back.**
- **The marks reach the round as a small document** (`cme/library-recent`: a day and an eight-digit code a
  mark), since the list of all marks grows for good and would be read into the conversation. The page's
  library, which turns a code back into its entry, now holds 400 entries, more than six weeks of rounds.
- Past 200 cases the ledger drops those without a verdict first: three times the episodes would
  otherwise push the verdicts out.

## Amended 2026-12-23: a round's episodes in the learner's Spotify (#817)

The learner wanted one tap that plays a round's episodes in a row. The page cannot (it may play no audio
from another site), a podcast feed of one's own needs a public address, and the Spotify connector refuses a
podcast playlist; but it saves single episodes, and Spotify plays that list on. So, with `config.spotify`
on, the examiner saves the picks there after the round's save, the first pick last. Off by default: it
writes into an account of the learner's. Played episodes are left to Spotify's own setting. The links
in the feedback stay: they work without an account.
