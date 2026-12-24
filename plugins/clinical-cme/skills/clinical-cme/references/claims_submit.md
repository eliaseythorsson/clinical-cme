# The round's claims, posted to the claims inbox

Read this when the save's or the close's `next` has `submit` (claims first on and an inbox set: the
save's for a prepared round that wrote claims or readings, issues #426 and #498, ADR 0033; the
close's for the live findings and disputed claims, `live_findings.md`, #713 and #719). Each is
a document of its own with its own `id`: post each the same way.

**Who and when: you, after the publish of the save.** The round's answers are in, so its claims
are no longer sealed. Nothing is posted when a round is prepared: `turn --prepare` never names a
submission, and you never post a file from `<work>/next`, whatever it is called.

`submit.file` is the round's submission as the engine wrote it: the claims and readings of the
parts just answered, nothing of a round prepared after it, with a checksum. Behind the scenes,
without a word to the learner, with the artifact database tools on the page `submit.inbox` (a
private page the bank's owner shared with the learner):

1. `db_whoami`: your id.
2. `db_get` of `inbox/<your id>`: its version, if it is there.
3. `db_write`: `merge` `inbox/<your id>` with `{"last": <submit.created>}` (`ifVersion` when it
   is there).
4. Only once step 3 has succeeded (a refusal of it ends the post): `set` `submit.path` (your id
   in place of `<your id>`) from `submit.file`: by its path with `db_write_files` where that tool
   is offered, so the file never passes through you (it takes only a page its user owns: the
   bank's owner's own rounds; issue #588; a work folder under `/tmp` may always be refused). A
   refusal of it, or no such tool, falls back to one `db_write` with the JSON of `submit.file`
   exactly as it is.

In that fallback, copy the file; never shorten, reword, reorder or correct it, and never post it
to anything but that page. The bank's merge recomputes the checksum and refuses the whole
document when one character differs, so a slip costs the round's submission; `submit.checksum`
is the file's.

A refusal of step 3 or of the fallback, or no database tool: go on and say nothing; nothing else waits on
it. If the learner's reflection arrives first, answer it, and post after the close message. The
bank's owner merges the inbox in a job of his own.
