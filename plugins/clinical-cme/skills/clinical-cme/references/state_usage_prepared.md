# The ledger: what preparing a round cost, in detail

`usage.prepared` of a session entry (`state_usage.md` §1.3; #913, #921): what **this** round cost to
prepare. `turn --prepare` notes it in `next/prep_cost.json`, the prepared round carries it sealed,
and it enters the ledger only once the round is played.

```json
"prepared": {"minutes": 41, "helpers": 4, "tokens": 790000,
             "by_helper": [{"role": "author", "reason": "first_writing", "minutes": 14.5, "tokens": 300000},
                           {"role": "checker", "reason": "first_check", "minutes": 9.0, "tokens": 190000},
                           {"role": "author", "reason": "revision", "minutes": 7.2, "tokens": 200000},
                           {"role": "checker", "reason": "recheck"}],
             "sent_back": {"overstated": 2, "abbreviation": 1}, "settled": 1, "accepted": 1,
             "demands": {"demands": 14, "actions": 11, "optional": 3, "wrong": 0, "sent_back": 0},
             "page_text": {"reads": 11, "held": 610000, "printed": 580000, "not_counted": 2}}
```

Every part is optional, and a figure nobody gave is left out: never estimated, never zero.

- `minutes`, `helpers`, `tokens`: the totals. From the plan to the packing; the helpers whose tokens
  were given, and their sum.
- `by_helper`: one entry a helper `next.helpers` asked for, in that order, with or without a figure.
  - `role`: `author`, `checker` or `tag_checker`.
  - `reason`: `first_writing`, `first_check`, `revision` (the author again on a round written: sent
    back, or its headers or kits not whole), `recheck` (a checker after the round went back) or
    `retry` (a helper started anew because one stopped or left its file not whole).
  - A helper listed again keeps its entry and its first id: it may still be at work. A retry is known
    by the first one's figure, given before the next is listed, or by the id given with the new one's
    (`ID.2`). Where no such figure came, a helper started anew has no entry of its own.
  - `minutes`: from the call that asked for it to the call that first handed in its tokens; the app's
    own time instead when it was given (`turn --helper-tokens ID=N,MS`, the milliseconds of the helper's
    result; `ID=,MS` without tokens). Helpers run at once, so these do not add up to the whole.
  - A round written in two steps has two entries for its author. The review sweep's tag checkers
    report after the round is packed: their figures stay blank.
- `sent_back`: how many findings of each kind sent the round back, each time it went (a call
  repeated on the same drafts counts once), `{}` when none did; no `sent_back`:
  not noted. The item check's kinds (`item_check.md`), `either`, `main_decision`, `explanation` (its mending
  broke it, rule 17), `claim_changed`,
  `claim_overstated`, `claim_clash`, `claim_unread`, `claim_not_verified`, `key_contradicted`,
  `key_header`, `kit`, `guideline_tag`, `card`, `figure`, and the lint's `unit`, `abbreviation`,
  `time_anchor`, `known_fact`, `judgement_card`.
- `settled`: findings settled without the author (claims first): the teaching sentences narrowed or
  taken out, at either check, and the cards beyond their claims held back. Absent where no such check
  ran.
- `accepted`: the lint's judgement calls that sent nothing back because the author's last check had
  shown them and the text was not changed since (`standards_lint.md`, #924). Absent when none.
- `demands` (claims first, #940): what the round asks for that the checker ruled on (`demands`: the actions of the
  rubrics, the keyed options, and a best answer where the rubric names no main decision); those of them
  that are no main decision, keyed option or best answer (`actions`); of these, made `optional`, called `wrong` (made
  optional too); and the main decisions that `sent_back` the round.
- `page_text`: pages the helpers `reads`, the characters of text those pages `held` and the
  characters the reader `printed` of them; `not_counted`, reads without both figures (a page written to
  a file, or read by another tool), which are in neither sum. A page looked at again from the reader's
  own copy is no further read: what it printed is added, so `printed` may pass `held`. From the helpers' lines of the network
  log (`commands/network.md`).

It holds counts and these fixed words alone: never an item, a topic, a sentence, a file or a website.
`stats` `usage` shows it by round (`last`) and as medians (`by_settings`): `prepared_by_reason`
(a round's helpers of one reason summed; a round where one of them has no figure is left out),
`prepared_sent_back` (`rounds` of those noted, `findings` a round, `kinds` in all, `settled`, `accepted` in all),
`prepared_demands` and `prepared_page_text`.
