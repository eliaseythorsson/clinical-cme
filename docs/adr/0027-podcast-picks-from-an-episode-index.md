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
