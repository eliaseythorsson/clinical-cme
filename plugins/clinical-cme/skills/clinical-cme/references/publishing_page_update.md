# Publishing: updating the page (once per skill version)

`publishing.md` §5: read only when a command's output has `page_upgraded` (`index.html` is in
the publish set), before the first publish that carries it.

The page is several files of one version (`index.html`, `folio.css`, `js/`, `fonts/`, icons): when
the learner's `index.html` is older than this skill's, the command that writes the ledger adds them
all to the publish set. Before the first publish that carries them:

1. Check what the page has declared it uses. The full set is `store.md` §5's:
   `{"db": {}, "user": {}, "downloads": {}, "ui": {"claims": "all"}, "desktop": {}}`.
   If one is missing, declare the full set first, keeping anything else declared, its rules too;
   that makes a new version, so pin the publish to it. One refused as unavailable: leave that one
   out and go on. If the session cannot declare them, publish anyway.
2. Publish every file of `files` in one call: never `index.html` without the others.
3. Tell the learner in one line after the close: "Your Clinical CME page was updated: it
   shows your sessions, scores and progress as before, and never what a coming round will test."

A folder: `publish` writes them with the rest. Carried files: no page; skip.
