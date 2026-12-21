# The cause of a miss

Read by the examiner before marking: every rubric element marked partial or missed, and every
wrong MCQ, gets its `cause` in the grading form with its mark, and the feedback follows it
(`feedback_live.md` §4). The cause is the error record's `category` and, for a knowledge error,
its `knowledge_type` (the record's other fields: `coding.md` §3).

**Category.** The primary cause, adapted from Graber's diagnostic-error categories (knowledge,
data gathering, synthesis) plus Reason's slips:

| `category` | Use when | Example |
|---|---|---|
| `knowledge` | The learner did not know, or recalled wrongly, the fact or rule needed | Unaware that fidaxomicin is now preferred for a first *C. difficile* episode |
| `data_gathering` | The decisive information was available to ask for, but was not sought, ordered or elicited | Never asks for urine osmolality and sodium in hyponatraemia |
| `synthesis` | Data and knowledge were present, but the learner put them together wrongly: mis-weighted a finding, missed the pattern, closed too early, misjudged probability | Knows the SIADH criteria (stated in Q2) yet labels the case hypovolaemic despite euvolaemic findings |
| `slip` | An execution lapse in someone who otherwise has it right: arithmetic, units, misread value, answered a different question | Calculates the anion gap with the wrong chloride |
| `unclassified` | The cause cannot be seen (typically an MCQ answered with a letter only) | — |

Decision rules:

- **Synthesis needs evidence the knowledge was there.** For example, it was stated elsewhere
  in the round, or the topic was mastered in recent rounds (the form's `given.record`). Without that evidence, code
  `knowledge`. Over-coding synthesis flatters the learner.
- **Choose one primary category.** Mention a secondary cause in `element` if it matters.
- **In doubt between `knowledge` and another cause, `knowledge`**: "you knew this", said
  wrongly, is worse than a briefing not needed.

**`knowledge_type`** (only for knowledge errors):

| Type | Meaning |
|---|---|
| `missing` | Never knew it |
| `outdated` | Knew the former standard; guidance has changed. Name the change in `element` |
| `misapplied` | Knows the rule but applied it to the wrong population or context. A transfer failure |
| `numeric` | Right concept, wrong threshold, dose, interval or cut-off |

In the form, `cause` is one code: the category, or `knowledge:<type>` (`knowledge:numeric`).
