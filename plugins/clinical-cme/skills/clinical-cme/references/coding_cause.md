# The cause of a miss

<!--if apart-->Read by the examiner before marking: every element marked partial or missed, and every wrong
MCQ, gets its `cause` with its mark, and the feedback follows it (`feedback_live.md` §4).<!--end--> The
cause is the error record's `category` and a knowledge error's `knowledge_type` (`coding.md` §3).

**Category**, after Graber's diagnostic-error categories plus Reason's slips:

| `category` | Use when |
|---|---|
| `knowledge` | The learner did not know, or recalled wrongly, the fact or rule needed |
| `data_gathering` | The decisive information was available to ask for, but was not sought, ordered or elicited |
| `synthesis` | Data and knowledge were present, but the learner put them together wrongly: mis-weighted a finding, missed the pattern, closed too early, misjudged probability |
| `slip` | An execution lapse in someone who otherwise has it right: arithmetic, units, misread value, answered a different question |
| `unclassified` | The cause cannot be seen (typically an MCQ answered with a letter only) |

Decision rules:

- **Synthesis and slip need evidence the knowledge was there**: the right value, rule or step
  stated elsewhere in the answer or the round, or the topic mastered in recent rounds (the
  form's `given.record`), quoted in `note` (the element's or MCQ's; `draft` refuses without).
  Without that evidence, code `knowledge`: over-coding flatters the learner. Never a slip on an
  MCQ answered with a letter only, and hardly one when the record shows the same point missed
  before.
- **One primary category**; a secondary cause, if it matters, in `element`.
- **In doubt between `knowledge` and another cause, `knowledge`**: "you knew this", said
  wrongly, is worse than a briefing not needed.

**`knowledge_type`** (only for knowledge errors):

| Type | Meaning |
|---|---|
| `missing` | Never knew it |
| `outdated` | Knew the former standard; guidance has changed. Name the change in `element` |
| `misapplied` | Knows the rule, applied it to the wrong population or context (transfer) |
| `numeric` | Right concept, wrong threshold, dose, interval or cut-off |

In the form, `cause` is one code: the category, or `knowledge:<type>` (`knowledge:numeric`).
