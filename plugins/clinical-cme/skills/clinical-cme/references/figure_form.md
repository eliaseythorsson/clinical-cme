# The form of a figure: `reading`

A dose, a threshold or another figure goes on a card, or decides an answer, only when two helpers have
filled in the same form of it from its source: a claim's writer, then a checker who has not seen his.
The engine compares the two, and the text. **Fill it in
from the page**, never from the claim, the card or memory.

```
"reading": {"figures": [{"n": "5", "unit": "mg/kg", "often": "once daily"}, {"n": "400", "sign": "≤", "unit": "mg"}], "who": "adults on widgetol"}
```

- `figures`: each figure of the statement, **in its order**, those among the words for the patients too;
  none: `[]`.
  - `n`: digits, decimal point, minus sign, no thousands mark; a range or pair is one (`5 to 10`, `140/90`).
  - `sign`: `>` `≥` `<` `≤` as the page has it (5 or above: `≥`; within, up to, at most: `≤`), or none.
  - `unit`: whole, with every "per" (`mg/kg/h`, `mL/min/1.73 m2`, `×10^9/L`, `%`, `tablets`); a length of
    time is a figure (`7`, `days`).
  - `often`: only `once daily`, `twice daily`, `3 times daily`, `weekly`, `monthly`, `every 8 hours`,
    `every other day`, `nightly`, `once` and their like.
- `who`: the page's patients with every limit (age, kidney function, "not on dialysis"), **word for word
  as the statement has them where the page means the same**, else the page's. It names nobody: `anyone`.
- `names`, if any: a name with a digit (`covid-19`), or right before a figure (`widgetol 5 mg`).

**The statement** says no more than the form: the figure in one piece (`5 mg/kg once daily`,
`at least 40 mmol/mol`), the patients in one piece (`in adults with asthma`), no other number, no
decimal comma, no `about`, `if`, `unless` or `t.d.s.`
