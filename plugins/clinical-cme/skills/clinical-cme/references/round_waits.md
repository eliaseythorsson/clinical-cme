# The round's clock: the waits by name

What a session entry's `timing.waits` and `timing.waits_outside` say (§6.2 goes on from `round_clock.md`,
which defines `waiting`; #922). Nothing in a round depends on them: they are only measured.

```json
"timing": {"answering": 22.5, "waiting": 21.9, "reading": 12.5, "idle_cut": 1.0,
           "waits": {"opening": {"minutes": 0.3}, "questions_feedback": {"minutes": 1.4},
                     "stage2": {"minutes": 15.0, "cut": 1.0}, "feedback": {"minutes": 2.2},
                     "split_answer": {"minutes": 2.0}, "unnamed": {"minutes": 1.0}},
           "waits_outside": {"save": {"minutes": 0.4}, "close": {"minutes": 1.2}}}
```

**`waits`: what `waiting` is made of.** As filed, their minutes add up to `waiting` as filed.

| Wait | From | Until |
|---|---|---|
| `opening` | the start | the first message is out (a round written now: its writing too) |
| `questions_feedback` | the answers to the short questions | their feedback is out, or its first piece |
| `stage2` | the answers to Stage 1 (case first: to the short questions, which come between) | Stage 2 is out |
| `feedback` | the last answers | the final feedback is out, or its first piece |
| `split_answer` | the first message of an answer sent in several | its last. The learner's own time, not the app's |
| `unnamed` | | the rest: the short questions after Stage 1 (case first), and any wait whose start or end has no stamp |

- Each wait runs from the last message of the answer before it. A note, or a draft written, does not end one.
- A wait the round did not have, or that cannot be measured, is absent, never 0; what cannot be measured
  stays in `unnamed`. `0.0` is a wait of a few seconds.
- They are in tenths of a minute, as `waiting` is. Tenths lost in rounding go to the waits that lost most, so
  one may stand a tenth higher or lower than rounded alone.
- After the learner ends a round in their own turn, the time to the final feedback counts as theirs, as
  `round_clock.md` has it, and is no wait here.

**`waits_outside`: no part of `waiting`, of `minutes` or of `idle_cut`.** Never add them to these.

- `close`: from the reflection's arrival until the closing message is out. That is after `close` has
  filed the time, so `usage-note`, run after every round, files it; without that run, or the message's stamp, or
  with a reflection given in a later chat, it is absent. The session document, written at the close, does not have it.
- `save`: from the reflection's arrival until the round was saved, only where the reflection came first; it
  is then part of `close` too. Otherwise the learner was reading, and there is none. Only a message filed
  from the app's copy says when it came; one typed again is timed when it was filed, after the save.
- Of a reflection sent in several messages, the last before the step counts.

**`cut`**: the minutes left out of this wait, where a stretch between two stamps was over 15 (it counts as 15);
at least 0.1. No `cut`: nothing was left out.

**Not the older fields.** `opening`, `questions_feedback` and `feedback` beside them in `timing`
(`state_session.md`) are other measures: not cut, to the second or to two places, and `opening` from the
learner's own message. An entry from before #922 has no `waits`; it is as valid as ever.

**`stats` `timing`** shows them by round (`by_round`: `waiting`, `waits`, `waits_outside`) for the last timed
rounds, and for each wait `median_minutes` over the `rounds` that had it, with `rounds_cut`; `waits_note` says
what may be added up.
