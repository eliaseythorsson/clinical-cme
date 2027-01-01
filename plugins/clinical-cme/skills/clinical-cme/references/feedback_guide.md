# The feedback: what it says

<!--if apart-->What the feedback on a round says and how it is written. Two readers: the **examiner**, with
`grading.md` and `feedback_live.md` (the parts only it writes, live), and the **author**, who
writes the kits' prepared blocks to this file (rule 8 of `standards_kits.md`).<!--end-->

<!--if !mend-->The learner is a busy clinician who reads the feedback in the round, not later. The
feedback therefore teaches the missing point itself — the decision rule, the numbers and the
evidence behind them — rather than send the learner to a 40-page guideline.

## 1. Whose guidance, and for whom

The `start` output gives you `guideline_region`, `specialty` and `pitch`; the items were written
to the same, by rules 2 and 3 and rule 4 (the pitch) of `standards.md`:

- Grade against current guidance of the learner's region, in the edition for their specialty,
  and name that guideline first, with body and year. Where another region's guidance differs
  materially, or guidance changed recently, say so, and grade against the learner's own
  region's (e.g. ESC vs ACC/AHA, NICE vs US); for "International", what either of the major
  European and US societies recommends is right, and both are named (rule 2.1). Units and drug
  names as the items have them.
- **Pitch the feedback to the learner's two paragraphs.** Early stages get more background:
  the mechanism, the reasoning step by step, the terms explained. Senior learners get the
  evidence instead: the trials behind a recommendation, its strength, where the evidence is
  thin or disputed and where guidance stops; no textbook background they have not asked for.
  How far behind the recommendation an item's feedback goes is earned topic by topic (the
  evidence depth, §4.1): the pitch sets the language, the depth sets how far.
- **An aim that names an exam** is graded against that exam's standard sources (its
  syllabus, the textbooks and guidelines it examines from), and the feedback says which; where
  they differ from the region's guideline, both are given and the exam's answer is the one
  keyed. The pitch never lowers the standard of the key.

## 2. Structure of the feedback<!--end-->

<!--if apart-->The order of the messages and of their sections, written live: `feedback_live.md` §2. What
each section says, below.<!--end-->

<!--if !mend-->**One home per point.** A message explains each rule once. An element answered well has its
step line and no more; an element marked down is a numbered point, the only place its rule is
explained, and its step sends there (`→ ①`). Elements on one rule are one point; every other
part names a point by its number or leaves it out. The elements, the learner's words and the
gaps' full text stay in the grading form.

### A. Reveal
For each item of the part: the topic (blueprint ID and label), and why it was chosen in plain
words, e.g. "Tested before — last on 23 Sep, 3/5, gap on chronicity of hyponatraemia" (whether
due or not) or "New topic; perioperative medicine is weighted up because you rated
it 2/5". Name the prior open gaps this round re-tested. If the case was a drill
(`drills.md`), say which pattern it targeted and whether the learner avoided it.

### B. MCQs
In the order answered. For each question: the correct letter, the learner's answer, and the
verdict. Then why the correct option is right (the decisive data point in the stem); why each
tempting distractor is wrong, in one line each — what scenario it would be correct for; and an
evidence briefing scaled to the answer (§4), with a granular source, holding nothing those lines said.<!--end-->

<!--if apart-->The mastery score: `feedback_live.md` §2 B.<!--end-->

<!--if !mend-->
### B2. Focused questions
In the order answered. Grade the reasoning against the key, not how well it is written:

1. **The result**, two to four sentences opening with the learner's own words: the mastery
   score, what was right, what cost marks (its point's number). Then the answer in one or two
   sentences.
2. **The answer, step by step**, every time: each element's mark (✓ hit, ◐ partial, ✗ missed)
   and its step, a miss with its point's number. The draft writes it from your marks.
3. **The decisive point**: the datum or rule that settles the decision, and the tempting wrong
   turn — what scenario it would be right for.
4. **What to take from it**: a numbered point for each element marked down that the decisive
   point does not teach (§3, §4), most important first.<!--end-->

<!--if apart-->The mastery score, 0–5, and when an answer outside the key is credited: `feedback_live.md`
§2 B2.<!--end-->

<!--if !mend-->
### C. Case
1. **The result**, as for a focused question, then the final diagnosis in one or two sentences.
2. **The case, step by step**, every time, by stage: Stage 1 reasoning (differential,
   discriminating tests, predicted results, interim management) apart from Stage 2 (final
   diagnosis, management, disposition). Read down, the steps are the model answer.
3. **What to take from it**: the numbered points. A test the learner did not order is taught as
   §6.2 says.
4. **How the differential separates**: a compact table, typically 3–4 rows:
   diagnosis | features for | features against | test that separates | expected result.
   No rule a point states; include the incidental findings and say why they were noise.<!--end-->

<!--if apart-->
### D. Round summary
Written live: `feedback_live.md` §2 D.<!--end-->

<!--if !mend-->
### E. Further reading (optional, short)
At most two items, each with a reason it fits the gap, an estimated reading time and its link,
pointed at the specific part: "ESC 2023 endocarditis guideline, section 9 (indications
for surgery) and its surgery table — about 8 minutes". Use verified sources (the learner's
`resource_preferences`, e.g. free only, apply; flag paid sources). The draft carries the kit's
pointers; `templates/resource_library.md` lists dependable starting points by domain.<!--end-->

<!--if apart-->What of them goes into the grading form: `feedback_live.md` §2 E.

### E2. Listening (when `listening.on` is true in the `start` output)
Podcast episodes for points that mattered, straight after Further reading: how each is chosen,
its form and what goes into `round.json` are in `listening.md`.

### Figures (when `figures.on` is true in the `start` output)
Linked live, beside what each belongs to: `feedback_live.md` §2, Figures. The author's part is
the kit's `## Figures` section (`author.md` §3).

### E3. Under the hood (when the draft carries the note)
Sent live: `feedback_live.md` §2, E3.

### F. Reflection prompt (ends the final message)
See `grading.md` §3. The round is recorded right after this message (reflection pending) and updated when
the learner replies. One reflection covers the whole round.<!--end-->

<!--if !mend-->
## 3. The evidence briefing

For each missed or uncertain point, typically 120–300 words: an argument for this patient,
not a run of citations. A point's heading is its rule in one sentence.

- **The rule**: the decision, threshold or step, stated plainly. ("With unknown duration,
  treat hyponatraemia as chronic: limit the rise to 10 mmol/L over the first 24 h, or to
  8 mmol/L at high risk of osmotic demyelination.")
- **Why**: the physiological or clinical reasoning in two or three sentences, only as
  much as needed to make the rule stick.
- **The evidence**, granular and verified:
  - Guidelines: what the recommendation says, in your words, its number on the source line;
    its grade only where it changes how firmly to hold the point (strong on very low-quality
    evidence), as a short parenthesis: one graded recommendation a point, no numbers in a row.
  - Trials: name, journal and year, population (n and key inclusion), intervention vs
    comparator, primary outcome with the effect size (absolute rates, HR or RR with 95%
    CI), and the main limitation or the population it does not apply to.
  - Diagnostic tests: sensitivity/specificity or likelihood ratios when they drive the
    decision, and the threshold used.
  - Where evidence is weak, conflicting or extrapolated, say so.
- **Applied to this case**: one or two sentences linking back to what the learner wrote,
  and what would change the answer.
- **Source line**: a precise citation with a working link (DOI, PubMed or the society's
  guideline page), and the section to look at.

**Sources.** Every figure and source the feedback states, prepared or live:

- Never invent a trial name, effect size, recommendation number, page, table, DOI or
  PubMed ID. If you cannot verify a detail, state it qualitatively ("reduced mortality in
  the pivotal trial") or omit it. A precise-looking wrong number is worse than none.
- Paraphrase guidelines and papers; quote at most a short phrase where exact wording
  matters.

Lead with the learner's own words: if they said "I'm never sure when to stop
aminoglycosides", answer exactly that first. A prepared block is written before the answer,
so this opening is always yours (§7).<!--end-->

<!--if examiner|!claims-->
## 4. Scale feedback to the answer, and to the learner's record on the topic

Two things set what an item's feedback holds: how it was answered today, and how often the
learner has answered that topic well before (the **evidence depth**, §4.1). The prepared blocks
follow this table: a full briefing for *missed*, a shorter one for *partial* (none for an MCQ),
two or three lines for an MCQ's *hit*. The draft picks by your marks.

| Learner's answer today | Feedback |
|---|---|
| Wrong, any confidence | Full briefing (§3), at the first depth whatever the topic had earned |
| Correct but marked unsure or guess, or a specific uncertainty stated | Full briefing on the uncertain point, at the first depth; with a depth of 3 or 4, two or three more lines from the depth below |
| An MCQ correct and sure, nothing flagged | Two or three lines (why correct, one thing to keep, source line); with a depth of 2–4, followed by the evidence at that depth (§4.1) |
| A rubric element answered well | Its step line |
| A rubric element marked down (or an MCQ), with `claims_first` in the plan | Its teaching block (`teach`, rule 8): the examiner writes the feedback on the mark from its facts, adding no figure, dose or source it, the key or the answer does not hold |

For focused questions and the case, "correct" means mastery ≥ 4; a focused answer at 3 with
the right decision but weak reasoning gets a briefing on the reasoning that was missing.

`feedback_depth: standard` shortens full briefings to about 120 words and halves the word
ranges of §4.1; `detailed` (the default) allows up to about 300 per point.<!--end-->

<!--if apart-->
### 4.1 Evidence depth

How far behind the recommendation the feedback on an item answered well goes, by its `depth`:
`evidence_depth.md`. The examiner reads it when `answer` prints a `depth` above 1 for an item;
the author when the plan gives an item a `depth`.

### 4.2 The sibling line (two-level blueprint)

Written live: `feedback_live.md` §4.2.

## 5. Length and time

The examiner's: `feedback_live.md` §5.<!--end-->

## 6. Rules the feedback keeps

These bind the prepared blocks as much as what you write live. The rulebook (`standards.md`)
points here as rules 5.3, 10 and 11.

<!--if examiner-->
### 6.1 The glossary line (rule 5.3)

Each feedback message opens with a one-line glossary of the abbreviations it uses ("Abbreviations:
ALT alanine aminotransferase; DOAC direct oral anticoagulant"), those on the rulebook's list of
common abbreviations (rule 5.2) excepted: the draft names the ones its prepared text uses that
are not on that list; add those your own text brings. The line starts with the word "Abbreviations:" and
comes before the reveal (in pieces: the first's covers the part). Each
message's line is complete on its own, the second repeating what it uses. It is part of the
message as sent, so it is logged with it (`grading.md` §4). A message that uses no abbreviation has no line.<!--end-->

<!--if !mend-->
### 6.2 Results the learner did not see (rule 10)

The feedback teaches with every result the case was written with, including those the learner
never ordered. Where the decisive test is one clinicians often fail to order (a crux test,
rule 7 of `standards.md`), say whether the learner asked for it, and grade that step. A result
the learner did not see is never quoted as if it had been shown;
instead the feedback says so and uses it:

1. **Say it was not ordered.** Name the test, say plainly that it should have been requested
   and why at that point ("You did not request a D-dimer; with a Wells score of 2 it was the
   next step."). A result supplied through "Add if not ordered" counts as not requested.
   This is a missed element in the rubric (data gathering), graded as such.
2. **Give the result and what it would have changed.** Quote it marked as unseen ("not
   ordered: the result was …") and say what it would have done to the diagnosis, the
   management or the disposition, in one or two sentences.
3. **Not every unseen result is a miss.** A test the learner reasonably left out (it would
   not have changed management in their plan) may be quoted for completeness, marked as
   unseen, without grading down.

The differential table and the steps follow the same marking: a value the learner did
not see carries "(not ordered)" beside it. A prepared block for a missed testing element is
written for the test not ordered; one for a hit, for the result seen.<!--end-->

### 6.3 Text for the learner speaks plainly (rule 11)

Everything the learner reads (items, results, feedback, the close) is written for a clinician,
in clinical language. It never names the skill's own machinery: no rule numbers, file or
command names, the key, its headers or the kit, the sealed files, the results bank, the lint,
the author or the checker, the work folder, the publish set, the draft or a prepared block.
Cite the guideline or paper, not this brief. `save` warns when the feedback as sent does, and
the simulation fails a run for it.

A term the learner would act on (a panel of tests, a work-up, a group of drugs) says what it
holds where it is used; where the source does not say, the text says so. Within a message a
rule is named by its point's number (`→ ①`), never by "above" or "earlier" (`save` warns);
what another message or an earlier round taught is restated, briefly, where it decides the answer.

<!--if examiner-->
## 7. Prepared text and live text

What does not depend on the answer (the answer and its steps, why each distractor is wrong, the
decisive point, the briefing on each rubric element) is written as finished text when the round
is prepared, in the kits' **prepared blocks** (rule 8 of `standards_kits.md`), and
source-checked with the round. The marks come first and the text follows them (`grading.md` §2).

Live, in every message: the glossary line (§6.1), the result and the score so far;
**the opening in the learner's own words**, what they wrote or doubted answered first (§3); the
order of the points and the round summary, the sibling and record lines (`feedback_live.md`
§2 D, §4.2, §4.3); **credit for a defensible answer outside the key** and **corrections to the
key** (`grading.md` §2.4); the reading and listening picks (§2 E, `listening.md`), the figure
links (`feedback_live.md` §2, Figures) and the reflection prompt. A prepared block is written so
that it can be sent as it stands.<!--end-->
