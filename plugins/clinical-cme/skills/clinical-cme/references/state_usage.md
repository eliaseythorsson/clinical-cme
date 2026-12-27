# The ledger: a round's usage record

A session entry's optional `usage` (§1.3), so that rounds can be compared over time and across
the settings; the rest of the entry is in `state_session.md` §1.2.

## 1.3 A round's usage

```json
"usage": {"filed": "2026-12-17",
          "settings": {"usage": "full", "claims_first": false, "helpers": true},
          "engine": {"words_sent": {"start": 310, "questions": 520, "case": 880, "close": 150},
                     "messages_sent": {"start": 1, "questions": 1, "case": 2, "close": 1},
                     "reference_bytes": {"questions": 39305, "case": 14429, "close": 18670, "preparation": 97307},
                     "helpers_started": {"preparation": 3}},
          "host": {"requests": 74, "input": 168, "cache_read": 19700000, "cache_write": 239000, "output": 74000,
                   "model": "claude-opus-5-5",
                   "phases": {"preparation": {"requests": 20, "output": 21000}},
                   "helpers": {"count": 3, "tokens": 410000, "phases": {"preparation": {"count": 3, "tokens": 410000}}}}}
```

Two kinds of figure, never added together.

- `host`: what the app reports (`usage-note --usage '<J>'`; all optional, never estimated).
  `requests`, `input`, `cache_read`,
  `cache_write`, `output`: the main conversation's, from the app's `explain-usage` where the
  session has it (shown to no one), only if the conversation held this round alone (outside
  its job, with `--session`); `phases` the same per phase; `note`: one line, why
  they are blank. `helpers`: their number and tokens (in all, per phase), from `turn
  --helper-tokens ID=N` (a finished helper's `id` from `next.helpers`, the only key;
  a helper started anew: its id with `.2`; an id given again replaces its figure) under that call's phase. A second filing merges over the first.
- `engine`: proxies the engine notes itself, per phase, as `turn` goes (`times.json`'s `load`):
  `words_sent` and `messages_sent`, the messages given to `turn --sent`;
  `reference_bytes`, the files `next.read` named (each file once a phase, an upper bound;
  `SKILL.md`, the app's own instructions and the round's own
  files are not counted); `helpers_started`, the helpers `next.helpers` asked for.
- The phases: `start` (the plan and the first message), `questions` (their marking and
  feedback), `case`, `close` (the save, the reflection, the close) and `preparation` (the next
  round, prepared after the close).
- In `engine` too (#913): `copies` (`as_sent`, `typed`, `mended`: messages filed from the app's
  copies, and typed) and `bank` (`came` or `missing`: a claims bank in a repository, to search while
  grading).
- `prepared`: what **this** round cost to prepare, `minutes` and its `helpers`' number and `tokens`,
  noted by `turn --prepare` in `next/prep_cost.json` and carried in the prepared round, an overnight
  one too. The phase `preparation` is the next round's: never add the two. By helper, why it was sent
  back and its page text (#921): `state_usage_prepared.md`.
- `settings`: the usage preset, `claims_first` and `helpers` when first filed (`stats`
  `usage` compares by them).

`close` files what `turn` noted so far. `usage-note`, run every round in its work folder after
the preparation (never in the learner's wait) and after every helper's tokens went to `turn`,
files the rest, with the app's figures if any; elsewhere it files the app's figures alone. A ledger without
`usage` is from an earlier version or a round played without `turn`: it loads and validates as ever,
and counts in no median.
