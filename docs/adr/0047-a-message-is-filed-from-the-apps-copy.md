# A message of a round is filed from the app's own copy, and typed again only when there is none

Status: accepted (2026-12-24; issue #705, decision 3 of #553). Replaces the rule of ADR 0020 that
`turn` gets every message on standard input: that is now the way back, not the only way.

Each message of a round was written twice: once to the learner, once into `turn` for the log. After
one round's last answer that was about 5,000 words. The second writing kept the learner waiting, and
the log held what was typed the second time, which need not be what was sent.

What was measured first (the hook probe of #705, 2026-12-23, one chat on a computer and one on a
phone; sizes only): a plugin's `UserPromptSubmit`, `PostToolUse` and `Stop` hooks fire in both; they
carry the whole prompt, the whole message sent mid-turn (`SendUserMessage`) and the turn's last
message; their session id is the shell's; the prompt has the app's time note before it; the
transcript's path is empty.

## Decision

- **A hook keeps each message while a round is open**, `hooks/round_copy.py`: one small file per
  message in a temporary folder of the learner's own, named by the chat's session id. The engine
  makes that folder at `turn --store` and removes it at the close. Without it the hook keeps nothing,
  and it keeps nothing six hours after the round's last step. It never prints and never blocks.
- **`--as-sent` files the copy**, with the time the message went, and nothing is typed. So
  `waiting` ends where the learner's wait ended.
- **The engine chooses, from what it finds in this round.** `next` offers `--as-sent` only after a
  text of this round given the usual way was found word for word in its copy; for what is sent and
  for what the learner writes, each on its own. The first message (`--printed`) and the first answer
  do this in every round, so each round proves the way before it is used, on the device it is on.
- **In doubt it is typed, as before.** `--as-sent` is refused, with nothing filed, when the turn holds
  no copy, when more than one is waiting (an earlier turn's too), when it is damaged or too long, and
  when it does not read as the message the step waits for or nothing is there to know it by (a
  draft without finished blocks). A dispute's reply is always typed. What was filed from a copy is
  shown (`next.copied`: how many words, how it starts and ends), and a learner's message kept
  and not filed is named, never left out silently. The refusal asks for the text on standard input, and the copies must prove
  themselves again.
- **The app's note is cut by its form, never by its length**: one closed `<system-reminder>` at the
  very start, short, with a clock time in it, and its line break. Any other tag in the prompt: typed.
- **A message that went out and was never filed is filed at the next `turn`**, at the time it went,
  when it reads as the text the phase waits for (a good part of any block of its draft, or of the
  results bank). A copy that cannot be filed is set aside and named, and the step goes on. Without a copy the step says that the text is not filed, instead of asking for it to
  be sent again.
- **Identifiable information**: the message is typed with its `[removed: …]`, as before, and the
  learner's copy is deleted at that step.

## Considered

- **Only turning the order round** (send, then type): still types everything twice, and a chat that
  ends in between loses the copy.
- **Reading the transcript**: its path came empty.
- **A setting, off until a live round was played.** Not taken: the proof in each round is stricter
  than one trial, and whatever fails leaves today's way in place.
- **Preferring the copy over a typed text that differs**: the typed text may be a redaction.
- **One file that grows**: an entry removed while the hook adds another could lose one.

## Limits

- Not yet seen in a round: long feedback, dictated answers, helpers at work, a scheduled task. A
  message sent to the chat by the app for a finished helper would make its turn's copy unclear, and
  the learner's message is then typed.
- Where a session cannot send in the middle of a turn, what is sent is typed before the reply, as
  before; the copy of the reply only mends.
- An abandoned round goes on keeping the chat's later messages for up to six hours. They are never
  filed, and stand until the next round in that chat, or one elsewhere on the machine two days later.
  The plugin's README says so.
- If the app gives the hook nothing for a message sent while the examiner works, no copy tells of
  it: `next.file` asks for typing when the learner sent two or more.
- The hook's commands end in `|| true`: a file missing during an update must not block a prompt.
- A container that is gone takes the work folder and the copies with it (`--resume`, ADR 0020).
- `times.json`'s `copies` counts the messages filed from a copy, typed and mended.
- A learner's message that comes with several notes of the app's is typed. What those notes are is not
  known, so the rule is not loosened. When `--as-sent` is refused for them, `copies.notes` keeps their
  form: how many tagged blocks, and of each its tag, length, place (before, inside or after the text)
  and whether it holds a clock time; never a word of it, and no name for a tag without its pair, which
  the learner may have typed. It stays in `times.json`, as an older engine takes no new field in a
  session's usage, and the close prints it as one line, `result.app_notes`.
