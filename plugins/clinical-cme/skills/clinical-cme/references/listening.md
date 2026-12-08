# Listening: up to three episodes a round

The final feedback's section E2 (`feedback_guide.md` §2), when `listening.on` is true in the
`start` output. Up to three podcast episodes for the round, one per item, 5 to 120 minutes each,
as specific as an episode exists to the gap the learner showed, straight after Further reading:

> **Listening**
> - **Atrial fibrillation** — <show>, "<episode title>" (52 min): when to start
>   anticoagulation after surgery, the step you were unsure of.
>   [Apple Podcasts](<apple>) · [Other apps](<link>)

Each line: the topic, the show, the title, the length (left out when the pick has none), one
line on why it fits what the learner did, and the pick's links exactly as `listen-match` printed
them: `apple` as "Apple Podcasts" when the pick has one, `link` as "Other apps" (it opens the
episode in whichever podcast app the listener has). A pick with `segment` true covers the topic
as one part of the episode: say so ("one segment of the episode"). A pick whose `rung` is
`broad` is on the wider field, not on the gap: say so ("broader than your gap: …").

No episode is searched for on the web, and no link is built or typed from memory: the episodes
come from the episode index, a list of every episode of the listed shows that is built weekly
outside the round, and the engine matches keywords against it. Three steps, once the marks are
in the grading form (`round.json`: every MCQ's `correct` and `confidence`, every rubric
element's `mark`; the `mastery` scores may still be blank), before the final feedback is
written:

1. **Fetch the index** into the work folder, in the shell:
   `curl -fsSL --max-time 60 -o <work>/episodes.jsonl.gz '<index>'`, with `<index>` the address
   `listen-match` prints (step 2). A shell that cannot reach it: go on without; the engine then
   reads the list shipped with the skill (the newest episodes of each show, by title) and says
   so.
2. **Ask which items get an episode**: `cme.py listen-match --work <work>` prints `items`, up
   to three, the learner's biggest problem first (the engine's rule: a confident error, then the
   lowest score, then the case before a question), each with the keywords of its kit line
   (`words`: its `topic` and `broad` rungs).
3. **Name each item's gap in keywords and match**: `cme.py listen-match --work <work>
   --specific 'Q2=inoculum effect; cefazolin; treatment duration' --specific 'case=…'`, one
   `--specific` per item: what the learner actually missed or was unsure of (for a correct, sure
   answer: the point the item tested), as the two to four words or short phrases an episode
   about it would use, separated by `;`. Abbreviations go in as keywords of their own (`SAB`);
   British and American spellings need no doubling. An item whose kit line has no `topic` or
   `broad` keywords (a kit of an older version, an item written live) gets them here too:
   `--topic 'Q2=Staphylococcus aureus bacteraemia; Staph aureus'`, `--broad 'Q2=bacteraemia;
   bloodstream infection'`. It prints `picks`, one episode per item: the best match by the
   ladder (the gap's words together with the topic's, then the topic's, then the broad field's;
   within a rung a title before a description, then the learner's trusted shows, then the
   newest), never a show the learner avoids, never the same episode twice.

`none` lists the items without an episode and the rungs that were tried: say so plainly in the
section ("No suitable episode found for <topic>") and give no link. `index.source` is
`snapshot` when the full index was not in the folder: add one line under the section, "From the
episode list of <built>; newer and older episodes were not searched."

The picks go into `round.json` as `listening`, one entry per pick given: `{"key": "Q2", "why":
"<the line on why it fits>"}`. `save` fills in the rest from what `listen-match` wrote
(`listening_picks.json`) and writes them into the session document; an empty list when no item
got one.

`listening.thin_coverage` in the `start` output (`{"field", "shows"}`, only in the first round
of a block whose field fewer than two of the listed shows cover): end the section with one line,
"Few of the podcasts I search cover <field>: tell me any you trust for it."

`listening.ask_sources` true → the learner has not been asked for their shows yet: end the
section with one line, once: "Tell me any podcasts you trust, or want me to avoid, and I'll
keep to them; say 'listening off' if you'd rather not have this section." What they answer
goes into the reflection form as `podcast_sources`; no answer needs nothing, and it is not
asked again. A trusted show comes first among equal matches; a show that is not on the list of
indexed shows is not searched (tell the learner so when they name one, and that it can be
added to the list).
