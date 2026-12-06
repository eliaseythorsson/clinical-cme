# Spacing presets: Focused, Balanced, Wide, and Wide by default

The spacing design of #187 made every spacing number a setting (the spacing policy, #194) and
added three rules behind switches: fact misses keep their rung (#196), a struggling card pulls its
topic back (#197) and nearness in the blueprint holds back what was tested lately (#198); #228
added that a fact-only miss opens no gap. #199 then ran nine strategies (S0-S8) through the
scheduler simulation, one synthetic learner, one round a week, 52 and 104 weeks, ten seeds
(`sim/reports/spacing-strategies-2026-12/`). Decided with the owner on 2026-12-06 (#191, #200):
three presets the learner chooses from, each one of those strategies, and **Wide** (S6) the
default for new and existing learners.

- **The presets.** `config.spacing_preset`: **Focused** = S7 (ladder 7-14-30-60-120-180 days,
  nothing back sooner than 7 days, blocks of 6 at 40/20/40), **Balanced** = S4 (14-30-60-120-240-365,
  14 days, 40/20/40), **Wide** = S6 (21-45-90-180-365-545, 21 days, 30/20/50). Each also sets
  nearness (1.0 / 0.6 / 0.2, delay 21, window 28 days), the card pull-back (14 days) and
  `fact_misses_to_cards`: #228's rule, that a fact-only miss goes to the deck and opens no gap, is
  part of every preset. They are written once, in the engine (`SPACING_PRESETS`, `spacing.py`);
  the strategy files keep their own copy for the simulation, and a test holds the two equal (the
  engine never reads `sim/`).
- **Why Wide.** Under S6, 104 weeks: the same disease back within eight weeks 33% (S0, the rules
  until now: 73%), the same sub-topic 13% (S0: 41%), 39% of the blueprint's diseases touched in a
  year and 60% in two (S0: 20% and 36%), with "known at the end" 0.73 (S0: 0.75). Balanced (S4):
  38% / 16%, 33% / 54%, 0.73; Focused (S7): 53% / 23%, 28% / 48%, 0.74. Wide trades a little of
  what is held of the tested topics for a much wider reach, which is what a physician's
  continuing education is for; a learner who wants topics back sooner says so in one word.
- **What the numbers rest on**, and so the caveats kept with the choice: one synthetic, scripted
  learner (no real learner's ledger is in the report); a generous card model (every item releases
  cards and a sub-topic's facts are held at the deck's recall for good), which favours the wider
  strategies; differences in "known at the end" of 0.01-0.02 are within the seeds' noise (0.71 to
  0.77 under every strategy). The choice should be revisited when real learners' ledgers can be
  replayed (#191's learner (i)).
- **Layers, resolved at read time.** The policy is the engine's constants (the **base**), the
  preset over them, and over that the learner's own settings, field by field: `config.intervals_days`
  (its stored default, the old ladder 1-3-7-16-35-90, reads as the preset's) and each field of
  `config.spacing`. As with the usage presets (ADR
  0015) nothing of the preset is written into the config, so changing presets never has to know
  which values were the preset's. Unlike ADR 0015 no `set_by_learner` list is needed: the
  presence of a spacing field is itself the learner's choice, since setup and the engine write
  none.
- **Existing ledgers move at their next schedule, with no ledger-format bump.** The load step
  gives a ledger without the setting the default preset (an older engine keeps the new settings
  as they are, ADR 0021). Its ladder is the old default unless its learner changed it, and the old
  default stays the stored default of `config.intervals_days`: the engine reads that one value as
  "not set", so the preset's ladder applies, and any other as the learner's own. No upgrade step
  rewrites the ladder, so `LEDGER_FORMAT` stays 1 and a device still on an older plugin keeps
  saving (#205's choice: no bump where one can be avoided); that device schedules on its own old
  rules until it updates. The price is that the old ladder cannot be the learner's own in
  `config.intervals_days`; a learner who wants exactly it names it in
  `config.spacing.intervals_days`, read only while `config.intervals_days` holds the stored default.
  (Considered: a null default with an upgrade step nulling the old ladder; it needed a bump, since
  an older engine fills the null back with the old ladder, which a newer engine would then read
  as the learner's own.) No due date is moved: rescheduling every topic at once would bring a wave of returns (or
  silence) that no round earned; each topic takes the new spacing when it is next answered.
- **Told once, in plain words.** While the stored ledger has no `spacing_preset`, `start` prints
  `spacing_new`, one line ("Spacing is now Wide: topics come back in three weeks to a year and a
  half, … Say 'spacing focused' or 'spacing balanced' to change it.") that the close message
  carries once, as the speed settings' line is carried (`preparing.md` §5). The first save
  writes the preset, so it is not said again; a new learner, who chose at setup, never sees it.
- **Asked at setup, changed in a chat or on the page.** Onboarding asks one question with the
  three one-line descriptions, Wide recommended; "spacing focused" in a chat is `settings`; the
  page has a three-way control (`cme/prefs` `spacing`, applied once by its `updated` against
  `config.spacing_preset_set_at`, as the usage is). A change of preset changes the plan, so it
  sets a prepared round aside; its date stamp alone does not.

- **A theme tested through.** Wide's 21-day rest makes it likelier that every topic of a block's
  theme is tested and resting with none due; the case, which stays on the theme, then revisits
  the theme topic tested longest ago instead of asking the author for an untested topic the theme
  no longer has (`revisit_rested_theme`, `plan.py`).

Not decided here: the base itself is unchanged (the constants stay the rules before #187), so the
mechanics tests and the simulation's S0-S8 keep their meaning; a preset of the learner's own
making beyond the three is the `config.spacing` fields, as before.
