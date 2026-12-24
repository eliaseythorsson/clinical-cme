# A claims bank exported, or moved from the page to GitHub

Read this when the learner asks for their claims bank as a file, or to move it from their page to
GitHub (ADR 0044). An ordinary job: `open` on a fresh read of the store. The bank's files are data:
never open them.

**Bring it.** `bank --work <work> --bring`: save each file of `read` (one read call for each `call`),
or run `run` in the shell.

**Export.** `bank --work <work> --export <file>.zip`, and give the learner the file. It holds the claims
and their readings; nothing else of theirs.

**Move to GitHub.**

1. What only the learner can do, in one short message: make a free GitHub account if they have none;
   make a new repository there, **private** and empty; give Claude access to it (Claude's GitHub
   connection in their settings). Then ask for its name, `owner/name`.
2. Attach it to this session, for writing, where you have a tool for that. Ask GitHub:
   `python3 bank_repo.py check --repo <owner/name> --work <work>`. Not `ok`: say its `error` in plain
   words, and stop.
3. Bring the bank (above), then `bank --work <work> --copy-to <owner/name>` and its `run`. It copies and
   compares. Not `same`: nothing has changed for the learner; run it once more, then stop and say so.
4. `bank --work <work> --switch <owner/name>`, and publish its `files`. Refused: another device added to
   the bank since; begin again from a fresh read of the store.
5. Tell them: how many claims moved, that rounds use the repository from now on, and that the copy on
   the page is still there. Ask whether it may go; only on a yes, now or later, `bank --work <work>
   --drop-page`: its `run`, then the same line again, and publish. Refused: the copy stays; say why.
