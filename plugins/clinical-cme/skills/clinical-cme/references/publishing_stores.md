# Publishing: a folder, or files the learner carries

`publishing.md` §2 and §3: read only when the store is not the page (`open` prints
`store_kind` `folder`, or the learner attached their files). §1 is a section of
`publishing.md`.

## 2. A folder

`--store <the folder>`, never `--version`: the version is what makes a store a page (`open`
prints `store_kind`). **Publish**: `python3 cme.py publish --work <work>`. The
engine writes the publish set into the folder in order and checks that no other device wrote
the ledger meanwhile; if one did, it applies the job again on the folder and writes then
(`rebased.say`: as for the page). An error → `store.md` §6. A new learner's first files: `publish --work
<work> --to <folder>`.

## 3. Files carried by the learner, and carry-over

- **Read**: the attached `state.json` (and `page.json` if attached; `cme.py` rebuilds what is
  missing from the ledger). Copy them into `<work>/store/` and open the work folder on it. No
  round is prepared ahead in a carried store: leave `data/prepared.json` out of what you hand
  back.
- **Write**: hand back `state.json`, `page.json` and the new session file from `files` as
  downloads, with one line: "Keep these three files together, replacing the old ones; attach
  `state.json` and `page.json` next time."
- **Carry-over into the page or a folder**: when attached files have a higher `gen` than the
  store, check with the learner, then save them into the store as a normal write (§1–2), plus any
  session files they attach.
