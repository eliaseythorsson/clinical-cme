# Units of tables and figures

The reader's or reviewer's brief holds, with these changes. The pages of these units are checked
transcriptions of tables, figures and flowcharts that were lost or scrambled at the first reading,
and here and there running text that was lost. The transcription is the source; the page itself is
`$RUN/pics/<DOC>/p<N>.jpg`: open it with Read whenever a row, branch or footnote is unclear. Where
the two differ, the picture decides.

**Reader**
1. First check every claim under `ALREADY WRITTEN` against the transcription: they were written from
   the flattened text, where one row's dose can stand beside another row's drug. Write
   `$B/chk/<UNIT>.jsonl`, a line for each:
   - `{"id": "whl-...", "v": "ok"}`;
   - `{"id": "...", "v": "elsewhere"}`: it rests on the page's running text, nothing here speaks to it;
   - `{"id": "...", "v": "fix", "to": {"statement": "..."}, "why": "..."}`: the table shows it wrong or
     lacking a condition that matters;
   - `{"id": "...", "v": "drop", "why": "..."}`: nothing true remains.
2. Then write what is missing, in `$B/out/<UNIT>.jsonl`. A table is worth its rows: one claim for each
   row a physician would look up (a drug with dose, route and adjustment; a score with its items and
   cut-offs; criteria with how many are needed; a test with its accuracy); rows that say the same go
   together. A flowchart is worth its decisions: who goes down which branch, at which value, to which
   treatment. Each claim names its patients and what the table is about: its reader has not seen the
   title. Not the layout, not a list of headings, not what the claims above already say.
3. No claim from a value marked approximate (read off a bar or an axis), `[unreadable]` or
   `[as printed]`, nor from a cell the transcriber inferred.

**Reviewer**: the same tests as ever, against the transcription, and for every dose and threshold also
against the picture. Check that row, column and footnote belong together.
