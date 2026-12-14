# Task: library update (on demand, on the owner's Mac)

Not scheduled. The owner says "update the library" in a chat on his Mac, with the library folder
added to the chat. It rebuilds the index from the folder and pushes it to the private
`eliaseythorsson/cme-library`, branch `index`. It replaces the weekly "library rebuild" task. Steps
are mechanical (Haiku-sized). Budget: none beyond the build.

The hard rule: guideline wording and PDFs live only on the owner's Mac and in the private
`cme-library`; never in a public repository, an issue, a PR, a comment or a doc. The report below
holds file names, counts and tags only.

## Steps

1. **Preflight.** The library folder is added (`ls` it; it holds the documents). `gh api
   repos/eliaseythorsson/cme-library --jq .permissions.push` prints `true`. `pdftotext` exists.
   Else one line naming the missing thing (README's form) and stop.
2. **Fetch the scripts from `main`** of `eliaseythorsson/clinical-cme`, into a folder outside the
   library folder: `evidence_index.py`, `evidence_rows.py` (repo root) and `library_format.py`
   (`plugins/clinical-cme/skills/clinical-cme/scripts/cme_engine/`), all in one folder.
3. **Build:** `python3 evidence_index.py library <library folder> --out <library folder>/_index/library.jsonl.gz
   --if-changed` (`docs/personal-library.md`, "Keeping it current"). It does nothing when the folder
   is as it was. Nothing changed: report "library unchanged" and stop.
4. **Stage the four files** from the build: `library.db.gz`, `library.jsonl.gz`, `summary.json`,
   `cards.jsonl`. Nothing else.
5. **Push to `index`.** The branch holds one commit with those four files: clone `cme-library`,
   `git checkout --orphan index-new`, remove everything else from the tree, add the four files,
   commit, `git push --force origin index-new:index`. Do not touch `main`.
6. **Report** (counts and names, never wording): documents indexed; the summary's `check` (files
   that read as an erratum or a summary, or are short, to replace with the full document);
   `not_indexed`; newer editions of a tag family found in the library. Say that newer editions
   go into the weekly claims audit's successors file only after the owner confirms each one
   here. Do not write that file now.
