# The ledger: a round's usage record

A session entry's optional `usage` (§1.3), so that rounds can be compared over time and across
the settings; the rest of the entry is in `state_session.md` §1.2. Section numbers continue
those of the old single `state_schema.md` (now an index of these files).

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
                   "helpers": {"count": 1, "tokens": 410000, "model": "claude-opus-5-5"}}}
```

Two kinds of figure, kept apart and never added together.

- `host`: what the app reports of the conversation, given to `cme.py usage-note --work W
  --usage '<J>'` by whoever can see it (the counts are whole numbers; every part optional).
  Never estimated: what the app does not show is left out. `requests`, `input`, `cache_read`,
  `cache_write`, `output` are the main conversation's; `phases` the same counts per phase where
  the app splits them; `helpers` the helpers' number and summed tokens, where shown. A second
  filing merges over the first (a phase or a helper figure at a time).
- `engine`: proxies the engine notes itself, per phase, as `turn` goes (`times.json`'s `load`):
  `words_sent` and `messages_sent`, the messages the learner was sent (`turn --sent`);
  `reference_bytes`, the files `next.read` named (each file once a phase: an upper bound, a file already read may be
  read again from the conversation; `SKILL.md`, the app's own instructions and the round's own
  files are not counted); `helpers_started`, the helpers `next.helpers` asked for.
- The phases: `start` (the plan and the first message), `questions` (their marking and
  feedback), `case`, `close` (the save, the reflection, the close) and `preparation` (the next
  round, prepared after the close).
- `settings`: the usage preset, `claims_first` and `helpers` when first filed, which the
  progress review compares by (`stats` `usage`).

`close` files the engine's part as it stands then, so the close message and the preparation
are not in it. `usage-note` (run in the round's work folder after the preparation) files them,
with the app's figures if any; elsewhere it files the app's figures alone. A ledger without
`usage` is from an earlier version or a round played without `turn`: it loads and validates as ever,
and counts in no median.
