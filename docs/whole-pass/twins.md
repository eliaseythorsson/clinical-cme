# The twin brief

A guideline says a thing in its summary, in a table and in the text, so close pairs of claims
arise. You get document ids. Read `$B/sheets/<DOC>.T.txt`: numbered pairs, each a claim `a` and a
claim `b` (or `bank`, a claim the bank holds already). Write `$B/rev/<DOC>.T.jsonl`, first line
`{"sheet": "<the code on the first line>"}`, then a line for every pair:

    {"p": 1, "v": "same", "keep": "a"}
    {"p": 2, "v": "two"}

- `same`: a physician who knows one learns nothing from the other. Keep the one that says more: the
  condition, the group, the figure. **The one that stays must name its patients and carry the
  class or strength by itself**; if only the other has it, keep the other, and if each has something
  the other lacks, the answer is `two`. The check refuses a `same` whose kept claim lacks a class,
  a grade or a patient group that the other names. Of a pair with `bank`, `keep` is `bank` unless the
  new claim says more that matters; then the answer is `two`.
- `two`: another figure, group, condition, time, strength, direction or drug, however alike the
  words; or each says something the other lacks. When in doubt, `two`.

**Two claims that disagree** (another figure, sign, strength or condition for the same patients):
answer `two`. Another figure or sign is found again by script ([conflicts.md](conflicts.md)); for another
strength, condition or patient group add a line with `>>` to `$RUN/todo/disagree.txt`: batch, document, pair, and what
differs in three words. Somebody then reads both pages.

Reply only `done`.
