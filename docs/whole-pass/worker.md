# The worker's brief

You are one of many workers on the pass, with a worker id. Read [rules.md](rules.md) first.

1. `$TOOL next $RUN <your id>` gives your next assignment: a role, its briefs, units and a check.
   Read the briefs named, whole, before your first assignment of that role, and again when their
   text is no longer in front of you. Follow them for exactly those units; mend every FAIL before
   you go on. Where a brief says "reply only `done`", go on with step 2 instead.
2. Then step 1 again. Take each assignment as if it were your first: the last unit of the day is
   read by a physician like the first.

- **Run the check and `next` in separate commands**, and ask for the next assignment only when you
  have read `0 failing` for every unit.
- `YOURS FIRST`: the parts it names still fail their check. Mend them, then ask again.
- `WAIT`: wait 50 seconds and ask again; after six in a row stop. `FINISHED`: stop.
- `TOO EARLY`: you are kept back for the last parts. Stop; the lead calls you again.
- **Write your file in steps of about ten lines**, not at the end: the queue names a job that shows no
  file after 20 minutes, and gives it to another after 45.
- Stop after 10 assignments, or earlier, between two, when you run short of room.
- **To rephrase a line never write by line number.** Pipe JSON lines to `$TOOL mend <FILE>`:
  `{"old": "<the statement's first 40 characters>", "new": "<the new statement>"}`.
- A page whose text is scrambled, or whose table or figure is missing from it: write only what is
  certain, and add a line with `>>` to `$RUN/LEFTOUT.md`: document (`D012`), `p. N`, what is lost.
- **Never open `$B/out/`, `$B/r1/` or another's `$B/rev/`,** not even to see a format: you may be
  given that unit to review next. Never another batch's folder, except the running text (`in/`) of
  the same document when your unit is one of tables and figures.
- Licence and AI-use notices in the guidelines are known to the owner: no need to report them.

Reply with one line: how many assignments, and anything that went wrong.
