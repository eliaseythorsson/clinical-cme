# Publishing: updating the page (once per skill version)

`publishing.md` §5: read only when a command's output has `page_upgraded` (`index.html` is in
the publish set), before the first publish that carries it.

Every command that writes the ledger compares the learner's `index.html` (in the store copy)
with this skill's template and, when it is older, adds the new `index.html` to the publish
set (`page_upgraded` in its output). Before the first publish that carries it:

1. Check what the page has declared it uses. It needs `db` and `user` (for the round-mix
   switches) and `downloads` (for Export): `{"db": {}, "user": {}, "downloads": {}}`. If one is
   missing, declare the full set first, keeping anything else declared; that makes a new
   version, so pin the publish to it. If the session cannot declare them, publish anyway: the
   page then shows the mix and says to change it in a chat.
2. Publish `index.html` with the other files in the same call, as usual.
3. Tell the learner in one line after the close: "Your Clinical CME page was updated: it
   shows your sessions, scores and progress as before, never what a coming round will test,
   and its time estimates are now realistic (about 5 minutes per MCQ, 10 per focused question,
   25 for a case)."

A folder: `publish` writes `index.html` with the rest. Carried files: no page; skip.
