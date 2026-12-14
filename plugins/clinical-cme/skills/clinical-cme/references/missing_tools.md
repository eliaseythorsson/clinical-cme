# When a tool is missing: the messages to send

Read when a tool in `SKILL.md`'s "Tools and files" table is missing. Send the message for the
case word for word, as your whole first reply (the code-execution case) or as one line where the
case arises; never a technical explanation. The setting names are Anthropic's (Help Center,
December 2026): the newer settings layout renames the first, and the newer Claude experience has
no web search switch (it searches when it helps).

- **No code execution** (no shell or code tool at all; also in `SKILL.md`, which is all you can
  read then): "To run CME rounds, turn on **Code execution and file creation** in Settings →
  Capabilities (called **Create and edit files** in the newer settings layout). Then start a new
  chat and say 'quiz me'."
- **A shell, but no Python 3.8 or newer** (for example Claude Code on a computer without it):
  "Clinical CME needs Python 3.8 or newer, which this computer does not have. Install the
  current version from python.org (or ask your IT department to), then start a new session and
  say 'quiz me'."
- **No artifact tools** (the page cannot be read or published file to file, `store.md` §2):
  "This chat can't reach your Clinical CME page, which keeps your record and opens on any device;
  run your rounds at claude.ai or in the Claude desktop app to use it. If you'd rather stay here,
  I'll keep your record in a folder or in files you keep and attach next time." Then a folder or
  carried files (`publishing_stores.md`); for a learner whose data is in the page, `store.md` §3
  (Mismatch).
- **No web search**, once, in the round's first feedback: "Web search isn't available in this
  chat, so today's feedback is from my own knowledge and its sources were not checked. To have
  them checked, turn on web search (in the classic chat: click **+** at the lower left and choose
  **Web search**; on a Team or Enterprise plan, an Owner must allow it first)."
