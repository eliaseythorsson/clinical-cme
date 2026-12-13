# PROTOTYPE (throwaway): claims-first authoring, 2026-12-13

**Question.** Does one author writing from fetched sources, with an independent check and a blind solve, give fewer contradicted facts than today's pipeline, at under 250k tokens?

**Verdict.** Fewer contradicted facts: yes, on this small run. Under 250k tokens: no. Three focused questions cost about 583k helper tokens, about 194k each, which is no cheaper per item than run C. The saving would have to come from reuse (the second round on a decision point skips the research and the claim check), which this run did not measure.

## What was run

Three decision points, each by a separate author agent that read only `AUTHOR_BRIEF.md`; then a checker per item that read only `CHECKER_BRIEF.md`, the claims and the item; then one solver that saw only the three stems. No engine code was touched.

| | RHEUM-01b colchicine with an inhibitor | RENAL-02c hypernatraemia rate | DERM-03b pyoderma before debridement |
|---|---|---|---|
| Why chosen | dose-heavy, product texts | "no guideline; expert review" | visual finding |
| Claims / sources | 15 / 6 | 14 / 8 | 17 |
| Tiers | 13 tier 1, 2 tier 2 | no tier 1 exists | key decision rests on tier 3 |
| Author: searches + fetches | 5 + 12 | 6 + 17 | 5 + 16 |
| Author: tokens, minutes | 88.8k, 4.4 | 92.4k, 4.2 | 91.9k, 4.2 |
| Checker: claims confirmed / changed / overstated / not reached | 13 / 0 / 2 / 0 | 13 / 0 / 1 / 0 | 16 / 0 / 1 / 0 |
| Checker: item sentences saying more than their claims | 7 | 9 | 8 |
| Checker: tokens, minutes, fetches | 82.8k, 2.8, 13 | 84.0k, 2.1, 13 | 79.3k, 1.5, 10 |
| Blind solver agrees with the key | yes | yes | yes |

Solver: 63.8k tokens and 1.1 minutes for all three. Elapsed with the agents in parallel: about 8 minutes. Token figures are the harness's per-agent totals; an agent that only read three short files and wrote three answers reported 64k, so a large share of every figure is the agent's fixed overhead.

## Findings

1. **Claims held.** 46 claims, 42 confirmed, 0 changed, 4 overstated (a qualifier dropped or added), 0 not reached. For comparison, run B dropped 10 of 26 cards with 7 contradicted, and run C dropped 3 of 15. The measures differ (claims against their own page here, cards against any source there) and the numbers are small.
2. **The prose drifts from the claims.** 24 sentences across the three items said more than the claims they cited: "main", "strongest", "equal", "pivotal", "once daily", a mechanism joined to a cut-off, a judgement stated as a fact. One may be wrong on the item's own sources: "azithromycin did not raise colchicine exposure", where the checker read a 57% rise in the label (two sources seem to disagree here; not resolved, and I did not read the label myself). Writing from claims is not enough; the item must be checked against its claims. That check needs no web and found every one of these.
3. **The number check is weak.** `no_new_fact.py` flagged 23 sentences; none was a real fault (source lines, card numbering, the vignette's own values) and it missed all 24 above, because the drift was in words. Keep it only as a cheap first pass, with the stem's numbers allowed.
4. **"A key rests on tier 1 or 2 only" does not survive real topics.** Hypernatraemia has no tier 1 source and its acute rate rests on two reviews. "Do not debride" has no guideline or trial behind it. Two of three keys broke the rule. Changed in the state model: a tier 3 claim may carry a key with a second independent source and a clinician's signature, taught as expert opinion.
5. **The blind solve did not find a wrong key, and its item review was the useful part.** It named a third defensible answer for hypernatraemia (faster correction, which the item's own evidence half-supports), keys too narrow on dose and duration, and give-aways in all three stems ("what do you tell him about his request"; a cue list in sequence for pyoderma). These are item-writing faults no source check sees.
6. **Conflicting evidence came through.** The hypernatraemia author found two cohorts pointing opposite ways and said the question is open. Writing from memory tends to give one confident rule.
7. **The check is less independent than it looks.** In this environment the fetch tool returns a small model's reading of a page, not its text, and the shell cannot reach PubMed, PMC, Europe PMC or DermNet. Author and checker read through the same reader, and no anchor could be matched mechanically. A shared bank needs the raw page text for that, or a human sample.
8. **The figure.** The DermNet page loaded and its caption states a violaceous border; it does not state "undermined", which the item's figure line claimed. Text only: nobody saw the photograph.

## What this changes

- Keep: claims first; the item-against-claims check; the solver's item review; conflicting evidence stated.
- Change: the tier rule (finding 4). Add to the author's brief: no adjective of rank or comparison without a claim that holds it.
- Not shown: any saving. Next measurement: a second item on RHEUM-01b written from the existing 15 claims, with no search, by an author and one checker.
- Not tested: a case, MCQ distractors, a real learner, the feedback's quality as teaching. Elias should read the three items.

## Files

`AUTHOR_BRIEF.md`, `CHECKER_BRIEF.md`, `no_new_fact.py`; per decision point `claims.jsonl`, `item.md`, `log.md`, `check.md`; `solve/` (stems and the solver's answers); `claims-bank-prototype.html` (the state model, opens by double-click).
