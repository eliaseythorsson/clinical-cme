# The hook probe: does a plugin's hook see what was sent? (issue #705, step 0)

#705 proposes that the plugin's hooks file what the learner wrote and what was sent, so that no
message of a round is typed a second time for the log (an estimated 8,000 to 10,000 output
tokens a round). That rests on facts no document settles for a chat in the Claude app.
`plugins/clinical-cme/hooks/hook_probe.py` records them. This file says how to run it and what
to read from it.

## What it keeps

For each `UserPromptSubmit`, `Stop`, and `PostToolUse` of a tool whose name contains "message",
one line holding only the event's name, the names of the keys it carried with **the byte count
of each text** (never the text), the tool's name, whether a helper made the call, whether the
hook's session id equals the shell's `CLAUDE_CODE_SESSION_ID` (true or false, never the id), and
the milliseconds the hook took. Never a word of a message, an id or a path.

It is **off** unless its marker exists, and then does nothing: it ships to every learner, and
in their chats it only checks for the marker. It never prints and always exits 0, so it can
neither reach the model nor block a prompt. It stops at 500 lines.

## Running it (the owner, about ten minutes)

Once in a chat in the app on a computer, and once in a chat started from the phone:

1. Start a new chat with the plugin enabled and ask: "Run `python3
   <plugin>/hooks/hook_probe.py --on`". (Claude finds the plugin's folder.)
2. Send two or three ordinary messages, then start a short CME round and answer its first
   question, so that a message is sent in the middle of a turn.
3. Ask: "Run `hook_probe.py --report` and show me the output", then "Run `hook_probe.py --off`".
4. Paste the report into #705 (it holds names and counts only), and say whether you felt any
   extra wait.

## What the report answers

| Question (#705, step 0) | Read from |
|---|---|
| Do the three events fire for a plugin's hooks in an app chat? | which `event` values appear at all |
| Which key holds the prompt's text? | `keys` of `UserPromptSubmit` with a `bytes` count |
| Does `Stop` carry the reply whole? | `last_assistant_message` bytes beside the reply's length |
| What is the mid-turn send tool called, and does `PostToolUse` fire for it? | `tool_name`, `tool_input_keys` |
| Is the hook's session id the shell's? | `session_id_is_env` (`null`: the hook's environment has none) |
| Does the hook add a wait? | `ms`, and your impression |

If the events do not fire, #705 stands as written (reorder the two writings). Either way the
probe is removed in the PR that settles #705.
