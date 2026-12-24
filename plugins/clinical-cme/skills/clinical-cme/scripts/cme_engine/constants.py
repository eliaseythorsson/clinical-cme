# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The defaults a new ledger starts with and the engine's constants."""

import re

from .library_format import CARDS_FILE, CONFIRMED_FILE, DB_FILE, FOLD_VERSION, LINES_FILE

# ---------------------------------------------------------------- the defaults and the constants

SCHEMA = 4
SKILL_VERSION = "8.16.0"
PAGE_VERSION = "6.2.0"  # folio/index.html: <meta name="cme-page-version" content="6.2.0">

DEFAULT_CONFIG = {
    # One mix for every round: one focused question and the case, about 35 minutes (what a new
    # learner starts with is NEW_LEARNER_ROUNDS)
    # (MINUTES_PER). MCQs are the learner's choice (onboarding.md §2).
    "session_minutes": 35,
    "mcqs": 0,
    "focused": 1,  # focused questions per round (mini-case, one free-text question)
    "case": True,
    "round_set_at": None,  # when the round mix (mcqs/focused/case) was last set; see apply_prefs
    "case_format": "unfolding",  # unfolding | discriminate | alternate
    "feedback_depth": "detailed",  # standard | detailed
    "evidence_ladder": True,  # feedback goes further behind the recommendation the more often a
    # topic is answered well (EVIDENCE_DEPTHS)
    "claims_inbox": None,  # the claims inbox page's slug (issue #426, ADR 0033): with claims_first,
    # each round's claims and readings are posted there once it is saved (issue #498,
    # prepared.round_submission); null:
    # none, nothing is posted
    "claims_bank": None,  # the learner's own, private claims bank (ADR 0044): "page" or
    # "owner/name"; null: none named, the shared bank and its inbox; read through bank_place.own_bank
    "claims_first": False,  # items are written from checked claims first (spec #394); not shown
    # to the learner yet; read through usage.claims_first
    "claims_reread": True,  # with claims_first, each preparation reads CLAIMS_EXTRA_REREADS due
    # bank claims again beyond those drawn (issue #422, ADR 0033); read through usage.claims_reread
    "signing_reminder_days": None,  # days between the close's lines on what waits for a signature
    # (#841; null: SIGNING_REMINDER_DAYS, 0: never), through claims_signing.signing_reminder_due
    "claims_signing": None,  # the owner's signing page (its slug), whose signatures not yet
    # merged into the claims bank his own rounds read at once (issue #427); null: none
    "signed_only": False,  # the learner requires a physician's signature on a dose, threshold or
    # figure before it is a card or decides an answer (issue #840, ADR 0033); off: two separate
    # readings of the source that agree are enough; read through usage.signed_only
    "unsigned_cards": False,  # the owner's own deck (issue #756, ADR 0033): a card on a figure no
    # physician has signed opens with UNSIGNED in its text, not only on its source line. Off unless
    # he turned it on, and without a signing page or with `signed_only` it does nothing; read
    # through claims_signing.unsigned_cards
    "target_sessions_per_week": 3,
    "review_interval_days": 42,
    # the ladder; this one (INTERVALS_DAYS, the default before the presets) reads as the spacing
    # preset's, any other as the learner's own (issue #200, ADR 0026)
    "intervals_days": [1, 3, 7, 16, 35, 90],
    "spacing_preset": "wide",  # focused | balanced | wide (SPACING_PRESETS, issue #200, ADR 0026)
    "spacing_preset_set_at": None,  # when the preset was last set (setup, a chat, the page)
    "new_topics_per_round": 1,
    "lab_units": "SI",
    "blood_gas_units": "mmHg",
    "guideline_region": "International",  # free text; asked at setup: whose guidelines items are written and graded
    # against. International: the major European and US societies, differences
    # flagged (standards.md rule 2); a skipped answer reads as it (issue #56)
    "guideline_sweeps": "custom",  # which guideline tags this install sweeps for newer editions (issue #91):
    # custom: only those the shipped central records do not cover; all; off
    "item_order": "mcqs_first",  # mcqs_first: questions -> their feedback -> case -> its feedback
    "helpers": True,  # helper agents where the app has them: an author drafts the items, a
    # checker verifies the evidence; the conversation grades
    "prepare_ahead": True,  # draft the whole next round after each close
    "prepare_task": False,  # a scheduled task also prepares the round when none is ready
    "testing": False,  # testing mode: feedback check + store check at the end of each round
    "show_coding": True,
    "reminders": False,
    "listening": True,  # up to two podcast episodes per topic at the end of a round (#50, #209)
    "spotify": False,  # a round's episodes also go into the learner's Spotify library, through
    # Claude's Spotify connector (#817, references/spotify.md): only where they asked for it
    "figures": True,  # links to real figures of the visual findings the feedback teaches
    # (issue #95, ADR 0016): links only, never an image in an item
    # the extras (issue #113, EXTRAS): each on unless the learner (or their usage preset) turns it off
    "flashcards": True,  # the author writes cards for the facts each item touches (rule 13)
    "cards_per_round": 40,  # the most cards a round's items may get in all (rule 13, issue #203;
    # 40 since one fact, one blank, #664: a card is one blank, where a statement held up to six):
    # the author spreads them over the items, gap items first (card_caps); Economy's preset is lower
    "under_the_hood": True,  # one Under the hood note per round (rule 8)
    "basis_questions": True,  # about one round in five, a basis question (rule 14)
    "extras_set_at": None,  # when an extra was last set (setup, a chat, the page): see apply_prefs
    "usage": "full",  # how much of the learner's Claude usage rounds take (issue #93, ADR 0015):
    # full | economy (USAGE_PRESETS); read through effective_config
    "usage_set_at": None,  # when `usage` was last set (setup, a chat, the page): see apply_prefs
    "set_by_learner": [],  # the settings a usage preset decides that the learner set themselves:
    # those keep their own value whatever the preset (PRESET_KEYS)
    "resource_preferences": {"free_only": False, "formats": ["guidelines", "review articles"]},
    # the websites (issue #597): the last site check's record, host names and counts only
    # (`websites --result`, websites.py); None: never checked
    "websites": None,
    "websites_reminder": True,  # false: the learner declined the setup of the websites for good
}
# Two kinds of round that take turns (issue #759): `mcqs`, `focused` and `case` are the first and
# the optional `config.other_round`, an object of the same three, is the second; without it (every
# ledger from before) all rounds are the first. What setup gives a new learner who names no mix:
# two focused questions, then the case alone. DEFAULT_CONFIG keeps the single mix: it is also what
# an existing ledger that lacks a setting reads.
NEW_LEARNER_ROUNDS = {
    "mcqs": 0,
    "focused": 2,
    "case": False,
    "other_round": {"mcqs": 0, "focused": 0, "case": True},
}
DEFAULT_PROFILE = {
    "display_name": None,
    "specialty": "Internal/hospital medicine",
    "subspecialty": None,
    # Where you are / where you're aiming: the learner's own paragraphs, which the author pitches
    # to (standards.md rule 4), and when each was last written (setup, a chat, or the page).
    "journey": "",
    "journey_set_at": None,
    "aim": "",
    "aim_set_at": None,
    # Display only, derived by the assistant from the paragraphs; None: not derived yet.
    "journey_label": None,
    "aim_tags": None,
    "practice_setting": [],
    "goals": [],
    "strengths": [],
    "weaknesses": [],
    "domain_self_ratings": {},
    "domain_emphasis": {},
    "notes": "",
    "onboarded_at": None,
    "podcast_sources": None,  # {"trusted": [shows], "avoid": [shows]}; None until the learner was asked
    "utc_offset": None,  # hours from UTC (-8, 5.5): the fallback for the learner's date when the
    # assistant does not pass it (issue #84); None: UTC
    # where the learner keeps the index of a library of their own (issue #245): a repository of
    # theirs ("owner/name", its `index` branch) or a folder on their computer (an absolute
    # path); None: none. The examiner fetches it into the work folder (evidence_library.md)
    "library": None,
    # what the learner's page lists under "Your tools" that the page cannot see for itself
    # (issue #439): {"tasks": [{"name", "when", "what", "needs_mac"}]}, the learner's scheduled
    # tasks; None: none. Set with `settings --profile '{"tools": …}'` (utilities.tools_profile)
    "tools": None,
}
# The two open questions, word for word the same at setup (onboarding.md §2) and on the page.
JOURNEY_QUESTION = (
    "In a few sentences, describe where you are in your training or career and how you'd "
    "rate your own knowledge and clinical skills: for example your stage, your specialty, "
    "how independently you work, and what kinds of decisions you're comfortable making."
)
AIM_QUESTION = (
    "What do you want these rounds to help you achieve? For example an exam you're preparing "
    "for, the level you want to reach, where you want to be stronger, or anything else."
)
STAGE_LABELS = ("medical student", "intern", "resident", "fellow", "attending", "senior attending")
AIM_TAGS = (
    "exam",
    "independent practice",
    "specialist-level decisions outside own specialty",
    "keep up to date",
    "teach",
)
PARAGRAPHS = (
    ("journey", "journey_label", "where you are"),
    ("aim", "aim_tags", "where you're aiming"),
)
PARAGRAPH_MAX = 4000  # characters kept of a paragraph
# Settings that cannot change what a round contains (its plan, its items, its keys, its feedback
# notes): changing only these keeps the round prepared ahead. Every other setting, including one
# this list has never heard of, sets it aside. `round_set_at` is here because it only dates the
# mix: the mix itself (mcqs, focused, case) is not. See prepared_round.md §8. `flashcards` is here
# because a round's cards only add to it: a round prepared with them keeps them sealed when the
# learner turns them off (`save` releases none), and one prepared without them has none (issue #113).
# `cards_per_round` likewise: `save` releases no more than the budget in effect (issue #203).
CONTENT_NEUTRAL_CONFIG = (
    "claims_reread",
    "testing",
    "spotify",
    "reminders",
    "prepare_task",
    "prepare_ahead",
    "helpers",
    "show_coding",
    "target_sessions_per_week",
    "review_interval_days",
    "round_set_at",
    "guideline_sweeps",
    "usage_set_at",
    "set_by_learner",
    "flashcards",
    "cards_per_round",
    "extras_set_at",
    "spacing_preset_set_at",
    "claims_bank",
    "claims_inbox",
    "claims_signing",
    "signing_reminder_days",
    "unsigned_cards",
    "websites",
    "websites_reminder",
)
# The labels are display only (never used to write an item), and the `_set_at` stamps only date
# the paragraphs: the paragraphs themselves are not here.
CONTENT_NEUTRAL_PROFILE = (
    "display_name",
    "onboarded_at",
    "journey_label",
    "aim_tags",
    "journey_set_at",
    "aim_set_at",
    "utc_offset",
    "library",
    "tools",
)
# Listening (issues #50, #209, #238, #751; references/listening.md): an episode for each point of
# an item that mattered, up to LISTEN_FOCI points an item, of any length. The episodes come from
# the episode index: the file the examiner downloads from LISTEN_URL into the work folder as
# LISTEN_INDEX_FILE, or the snapshot shipped in templates/ (LISTEN_SNAPSHOT). `listen-match`
# lists LISTEN_SHORTLIST episodes for each point (a focus), the examiner chooses among them, and
# the shortlists and the choices are kept in LISTEN_PICKS_FILE, which `save` reads. A keyword
# found in the first LISTEN_LEAD characters of a description counts for more than one further
# down; the words of a keyword of several words may also stand within LISTEN_NEAR characters of
# each other; a keyword found in more than LISTEN_WIDE episodes is reported as too wide to tell
# episodes apart. LISTEN_ABOUT: the characters of an episode's description the examiner is shown in a
# shortlist; LISTEN_NOTES: those of an episode chosen, from which its line is written.
# What the learner said of an episode (LISTEN_VERDICTS) is kept with the pick in the ledger's
# `listening.cases`, the newest LISTEN_CASES_MAX: from LISTEN_BAR_MIN verdicts on, the fit below
# which episodes were not worth giving is read off them, and the newest LISTEN_REPLAY_MAX are
# matched again at each testing note. LISTEN_LINK_RE: a pick's links (the any-app link, the
# episode's own page, Apple Podcasts; a Spotify episode page in a session of an older version).
LISTEN_FOCI = 4
LISTEN_EACH = 3  # episodes a focus may get, each a clear fit by itself (#815)
# An episode or a reading pointer the learner marked as done on the page comes back only once more
# than this many days have passed since the mark (#815); library.js dates the marks by the same number
DONE_REST_DAYS = 42
LISTEN_SHORTLIST = 5
LISTEN_LEAD = 500
LISTEN_NEAR = 80
LISTEN_WIDE = 300
LISTEN_ABOUT = 220
LISTEN_NOTES = 700
LISTEN_VERDICTS = ("good", "weak", "wrong")
LISTEN_ON = ("title", "lead", "notes", "broad")  # where an episode holds its focus's entity
LISTEN_CASES_MAX = 200
LISTEN_BAR_MIN = 8
LISTEN_REPLAY_MAX = 20
LISTEN_RUNGS = ("specific", "topic", "broad")  # a pick of an older version says how it was found
LISTEN_INDEX_FILE = "episodes.jsonl.gz"
LISTEN_PICKS_FILE = "listening_picks.json"
LISTEN_SNAPSHOT = "episode_snapshot.jsonl"
LISTEN_URL = (
    "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme/episode-index/episodes.jsonl.gz"
)
# Evidence beforehand (issue #243; references/evidence_library.md): the evidence indexes the
# examiner may put into the work folder, by source: the learner's own library (never shared) and
# the open-text index (EVIDENCE_URL). `evidence-match` gives up to EVIDENCE_TOP passages a claim,
# each cut to EVIDENCE_PASSAGE characters.
EVIDENCE_FILES = {"personal": LINES_FILE, "open": "evidence_open.jsonl.gz"}
EVIDENCE_TOP = 3
EVIDENCE_PASSAGE = 1800
# the learner's library as a SQLite database with a full-text index (issue #247), in the work
# folder as it is or gzip-compressed; EVIDENCE_DB_FOLD is the folding rule its builder used
# (library_format.py's FOLD_VERSION). A passage is given as the EVIDENCE_WINDOW characters
# round the claim's keywords unless the whole of it is asked for (`--full`)
EVIDENCE_DB = DB_FILE
EVIDENCE_DB_FOLD = FOLD_VERSION
EVIDENCE_WINDOW = 700
# the rows a checker has read against their page (issue #267): one JSON line each, {"row", "sha",
# "tag", "date"}, in a small file kept beside the library's index (never in it: a rebuild keeps
# it), brought into the work folder with the index and put back after the check
EVIDENCE_CONFIRMED = CONFIRMED_FILE
# the library's topic cards (issue #271), brought in with the index (as it is or gzip-compressed),
# and the cards of a plan's sub-topics that `topic-cards` writes for the author (issue #272)
EVIDENCE_CARDS = CARDS_FILE
TOPIC_CARDS_FILE = "topic_cards.json"
# the ladder (issue #273): the steps by which an evidence file's claim was settled, in the order
# they are tried (its `**Settled by:**` line, evidence_check.md §4); `not settled` for a claim not
# verified. The first step is taken by a confirmed row or an agreed reading, counted apart (issue
# #370, ADR 0030). `finish-prepare` counts them per file
LADDER_STEPS = (
    "confirmed row",
    "agreed reading",
    "card",
    "row",
    "passage",
    "web",
    "not settled",
)
# Papers worth adding (issue #277; references/evidence_library.md): a claim settled on the web from
# a paper names it on a `**Paper:**` line (evidence_check.md §4); the close keeps them in a running
# list kept beside the library's index (EVIDENCE_PAPERS, one JSON line a paper) and names at most
# PAPERS_PER_MONTH a calendar month, each with the criterion it met (#245): 1, a trial or
# meta-analysis (PAPER_KINDS_LEADING) in a leading journal, on a blueprint topic; 2, it contradicts
# a row of the library; 3, a later guideline cites it (#278: the field only); 4, it settled claims
# in PAPER_ROUNDS_MIN rounds. Named in the order PAPER_CRITERIA_ORDER, the first met.
EVIDENCE_PAPERS = "suggested.jsonl"
PAPERS_PER_MONTH = 5
PAPER_ROUNDS_MIN = 2
PAPER_KINDS = ("RCT", "meta-analysis", "systematic review", "review")
PAPER_KINDS_LEADING = ("RCT", "meta-analysis")
PAPER_CRITERIA = {
    1: "a trial or meta-analysis in a leading journal",
    2: "it contradicts a row of your library",
    3: "a later guideline cites it",
    4: "it settled claims in %d rounds",
}
PAPER_CRITERIA_ORDER = (2, 1, 4, 3)
# The leading journals of criterion 1 (a rule for the owner to adjust): the four general ones for
# every section ("*"), and one per section of the default blueprint, each as its full name, then
# its NLM abbreviation; the first is the short name a file is saved under. A section not listed
# has the four only. Matched without case, punctuation or a leading "The".
PAPER_JOURNALS = {
    "*": (
        ("NEJM", "New England Journal of Medicine", "N Engl J Med"),
        ("Lancet", "The Lancet"),
        ("JAMA", "Journal of the American Medical Association"),
        ("BMJ", "British Medical Journal", "Br Med J"),
    ),
    "CARD": (("Eur Heart J", "European Heart Journal"),),
    "HEME": (("Blood",),),
    "ID": (("Lancet Infect Dis", "Lancet Infectious Diseases"),),
    "PULM": (
        ("Am J Respir Crit Care Med", "American Journal of Respiratory and Critical Care Medicine"),
    ),
    "GI": (("Gastroenterology",),),
    "ENDO": (("Lancet Diabetes Endocrinol", "Lancet Diabetes and Endocrinology"),),
    "RHEUM": (("Ann Rheum Dis", "Annals of the Rheumatic Diseases"),),
    "RENAL": (("J Am Soc Nephrol", "Journal of the American Society of Nephrology"),),
    "NEURO": (("Lancet Neurol", "Lancet Neurology"),),
    "GEN": (("Ann Intern Med", "Annals of Internal Medicine"),),
    "TOX": (("Clin Toxicol", "Clinical Toxicology"),),
    "PSYCH": (("Lancet Psychiatry",),),
    "GERI": (("J Am Geriatr Soc", "Journal of the American Geriatrics Society"),),
    "DERM": (("JAMA Dermatol", "JAMA Dermatology"),),
    "WH": (("Obstet Gynecol", "Obstetrics and Gynecology"),),
    "PERIOP": (("Anesthesiology",),),
}
EVIDENCE_URL = (
    "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme/evidence-index/"
    "evidence_open.jsonl.gz"
)
# The claims bank (issue #401, ADR 0032): its files, one a sub-topic, are fetched by the assistant
# from CLAIMS_BANK_URL (the public repository's main branch, then the file's path in it, as
# claims_format.bank_path has it) into the work folder's CLAIMS_BANK_DIR, by the shell lines that
# `claims` writes into CLAIMS_FETCH_FILE beside the plan; the engine never goes to the network
CLAIMS_BANK_URL = "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme-claims/main/"
# the bank's repository and the skill's source, as the page's "Your tools" links them (#439)
CLAIMS_BANK_REPO = "https://github.com/eliaseythorsson/clinical-cme-claims"
SKILL_REPO = "https://github.com/eliaseythorsson/clinical-cme"
# `profile.tools.tasks` (issue #439): at most this many, each field's text at most this long
TOOLS_TASKS_MAX = 20
TOOLS_TEXT_MAX = {"name": 80, "when": 80, "what": 300}
SIGNING_REMINDER_DAYS = 7
CLAIMS_BANK_DIR = "claims_bank"
# The whole bank in one file (issue #801, ADR 0045): published to the bank's `bundle` branch each
# time its main changes, fetched into CLAIMS_BANK_DIR by a line the engine prints, searched by
# `claims-search`
CLAIMS_BUNDLE_URL = (
    "https://raw.githubusercontent.com/eliaseythorsson/clinical-cme-claims/bundle/claims.jsonl.gz"
)
CLAIMS_BUNDLE_FILE = "bundle.jsonl.gz"
CLAIMS_INDEX_FILE = "bundle.db"  # beside it: its index (claims_index.py)
CLAIMS_FETCH_FILE = "claims_fetch.sh"
# Reading the bank again (issue #422, ADR 0033): with `claims_reread` on, each preparation reads
# this many due bank claims of the plan's sub-topics again beyond those drawn, a signed one only
# when its own draw falls under CLAIMS_SIGNED_SAMPLE
CLAIMS_EXTRA_REREADS = 3
CLAIMS_SIGNED_SAMPLE = 0.1
# What of a sub-topic's claims a plan item is offered (claims_offer.py): this many at most, their
# statements this many characters together, of them this many contested and this many doses,
# thresholds or figures that may carry a key; `more` says what this many of the contested, signed
# or disputed ones left out are about
CLAIMS_OFFER_MAX = 20
CLAIMS_OFFER_CHARS = 4500
CLAIMS_OFFER_CONTESTED = 2
CLAIMS_OFFER_FIRM = 6
CLAIMS_OFFER_NAMED = 10
# The claims inbox (issue #426): an artifact's slug or its claude.ai link
CLAIMS_INBOX_RE = re.compile(
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|https://claude\.ai/[^\s<>\"']+)$"
)
# In the work folder, never in next/ (issue #498): the claims and readings a prepared round
# carries for itself, brought with the round by `start` and opened by nobody before the save; and
# the round's submission to the inbox, which `save` writes from them once the answers are in.
ROUND_CLAIMS_FILE = "round_claims.json"
CLAIMS_SUBMISSION_FILE = "claims_submission.json"
# What the examiner read on a page while grading (issue #713), written after the save, and the
# close's own submission to the inbox (its live findings, their readings of bank claims and the
# claims a dispute put in doubt, #719), which `close` writes from it and the reflection.
LIVE_FINDINGS_FILE = "live_findings.json"
CLAIMS_CLOSE_FILE = "claims_close.json"
# The searches of the whole bank while grading, and which claims were used and why (issues #801,
# #804): of this round alone, dropped when the next begins; `save` and `close` read them
CLAIMS_SEARCHES_FILE = "claims_searches.jsonl"
EXPERT_MARK = "Expert opinion"  # what rests on a tier 3 claim is shown under it (#794)
LISTEN_LINK_RE = re.compile(r"^https?://[^\s<>\"']+$")
# A feed's URL: http(s), and none of the characters that end or open a quoted shell word (' " ` $
# \), so the checker can put it in single quotes for curl (evidence_check.md §6).
FEED_URL_RE = r"^https?://[A-Za-z0-9\-._~:/?#\[\]@!&()*+,;=%]+$"
# Further reading (issue #51; references/feedback_guide.md §2 E): at most two pointers a round,
# each an http(s) link to the document with the section to read.
READING_MAX = 2
READING_LINK_RE = re.compile(r"^https?://[^\s/]+\.[^\s]+$")
# Figures (issue #95, ADR 0016; references/standards_kits_figures.md, rule 8's Figures section): a link to a
# real figure of a visual finding that is a rubric element or the decisive datum of a short
# question, never an image shown in an item. Caps per usage mode: `prepared`, the findings the
# author may name for a round; `round`, the figures a round's feedback may give in all (None: the
# prepared ones plus any the examiner finds for a gap the answer showed, ADR 0016).
FIGURE_CAPS = {"full": {"prepared": 3, "round": None}, "economy": {"prepared": 1, "round": 1}}
FIGURE_FOUND = ("kit", "search")  # prepared with the round; found by the examiner after the answers
FIGURE_SIGN_IN = "(sign-in)"  # marks a source that is only a fallback: the page needs a sign-in
SELF_RATING_FACTOR = {1: 1.6, 2: 1.3, 3: 1.0, 4: 0.8, 5: 0.6}
# The spacing numbers below are the base of the spacing policy (spacing.py, issue #194): the engine
# reads them through spacing_policy, where the learner's preset (SPACING_PRESETS, issue #200) and
# their own config.spacing are laid over them.
# The ladder under every preset, and the stored default of config.intervals_days (the default ladder
# until issue #200): a ledger holding it has no ladder of its own, so the preset's applies. Kept as
# the stored default so that no upgrade step, and no ledger-format bump, is needed (ADR 0026).
INTERVALS_DAYS = (1, 3, 7, 16, 35, 90)
MIN_RETURN_DAYS = 3  # no tested topic and no open gap comes back sooner than this (ADR 0003)
OVERCONFIDENT_RETURN_DAYS = 3  # an overconfident answer returns at most this soon
SELF_GAP_RETURN_DAYS = 7  # a gap the learner reported caps the interval at this
# Drill-down limit (ADR 0003): no topic is in more than this many rounds in a row, and a topic
# missed again once its drill-down is used up waits at least the pause before it comes back. A
# theme topic seen in this many rounds of the block waits the pause after each further round on
# it (issue #79).
DRILLDOWN_MAX_ROUNDS = 2
DRILLDOWN_PAUSE_DAYS = 7
DRILLDOWN_BLOCK_ROUNDS = 2
# Themed blocks (ADR 0003): a run of rounds on one domain. Shares are of a round's short questions,
# in percent; the case is always on the theme.
BLOCK_LENGTH = 12
BLOCK_SHARES = (("theme", 60), ("repeat", 25), ("wildcard", 15))
# A large backlog (issue #79): while this many topics are overdue, repeats take 40%, the extra
# from the theme's share; the wildcard keeps its 15%. Same order of shares as BLOCK_SHARES.
BACKLOG_OVERDUE = 6
BACKLOG_SHARES = (("theme", 45), ("repeat", 40), ("wildcard", 15))
# Any area can be a theme (issue #80): one with fewer than SHORT_BLOCK_TOPICS blueprint topics gets
# a short block of SHORT_BLOCK_ROUNDS rounds per topic (three topics, six rounds).
SHORT_BLOCK_TOPICS = 4
SHORT_BLOCK_ROUNDS = 2
# Fact misses go to cards (issue #196): a topic whose only misses are facts (knowledge: missing,
# numeric, outdated) keeps its rung instead of resetting. Off in the base; every preset turns it on.
FACT_MISSES_TO_CARDS = False
# Struggling cards pull their topic back (issue #197): days a struggling card brings its topic's
# due date forward at a close. 0 (off) in the base; every preset sets 14.
CARD_PULLBACK_DAYS = 0
# The measured weakness of an area in the theme proposal (issue #80): (mean current mastery of its
# tested topics, factor), linear between the points and clamped outside them. Nothing tested: 1.0.
THEME_MASTERY_FACTOR = ((2.5, 1.5), (3.5, 1.0), (4.5, 0.7))
THEME_REST_BLOCKS = (
    4  # a domain's pull as the next theme recovers over this many blocks after its own
)
# Evidence depth (evidence_depth.md): how far behind the recommendation the feedback on an
# item goes when it is answered well. Earned per topic, and per aspect for a focused question:
# (name, answered well this many times in a row before this round). An item that is missed, or
# written on an open gap, is taught at the first depth whatever the topic had reached.
EVIDENCE_DEPTHS = (("guidance", 0), ("studies", 1), ("design", 2), ("frontier", 4))
CONFIDENCE_LEVELS = ("sure", "unsure", "guess")
CONF_PROB = {"sure": 0.9, "unsure": 0.6, "guess": 0.3}
MIN_SESSIONS_FOR_REVIEW = 3
# Hidden retests (issue #755, ADR 0041): the share of focused questions and of cases that ask an
# earlier decision point again, the least and the most the chance of one item may be while it
# makes up for the rounds before, how old that point is at least, and how many make a mean worth
# showing.
HIDDEN_RETEST_SHARE = 1 / 8
HIDDEN_RETEST_CHANCE = (0.5, 4)  # as multiples of the share: 1 in 16, 1 in 2
HIDDEN_RETEST_DAYS = 21
HIDDEN_RETEST_MIN = 20
REVIEW_GRACE_DAYS = 21
ART_MAX = {"DG": 2, "PR": 2, "DDX": 2, "TEST": 2, "META": 1, "MGMT": 2}
ART_LABELS = {
    "DG": "hypothesis-directed data gathering",
    "PR": "problem representation",
    "DDX": "prioritised differential",
    "TEST": "high-value testing",
    "META": "metacognition",
    "MGMT": "management and disposition (extension)",
}
IDEA_MAX = {"I": 4, "D": 2, "E": 2, "A": 2}
ERROR_CATEGORIES = ("knowledge", "data_gathering", "synthesis", "slip", "unclassified")
KNOWLEDGE_TYPES = ("missing", "outdated", "misapplied", "numeric")
# The knowledge types that make a miss a fact miss (issue #196); `misapplied` is a transfer failure,
# a reasoning miss like every other category.
FACT_KNOWLEDGE_TYPES = ("missing", "numeric", "outdated")
# The cause of a miss, given at the marks (issue #716, coding_cause.md): one code, the category or
# `knowledge:<type>`; the error record's `category` and `knowledge_type` in one word
CAUSES = tuple("knowledge:" + t for t in KNOWLEDGE_TYPES) + ERROR_CATEGORIES[1:]
SEVERITIES = ("minor", "important", "critical")
BIASES = (
    "anchoring",
    "premature_closure",
    "confirmation",
    "availability",
    "base_rate_neglect",
    "representativeness",
    "search_satisficing",
    "framing",
    "overconfidence",
    "omission",
    "commission",
    "unpacking_failure",
)
DRILL_RESULTS = ("avoided", "partial", "fell_for")
DISPUTE_OUTCOMES = ("learner_right", "both_defensible", "upheld")
# A score the learner set themselves ("record it as 4") is not a dispute: the examiner did not
# change its grading. `learner_override` is what rounds recorded by hand before 5.0 used.
LEARNER_SET = "learner_set"
LEARNER_SET_OUTCOMES = (LEARNER_SET, "learner_override")
# The learner's stop (issue #75): "I know this, stop bringing it back". It sets the learner's
# score (this one when they name none), closes the topic's gaps and schedules the topic at the
# longest interval. A position note kept with it lapses when no progress review has confirmed
# it for this many days.
STOP_SCORE = 5
POSITION_LAPSE_DAYS = 182
ITEM_TYPES = ("case", "essay", "mcq", "focused")  # "essay" = the name older ledgers use for a case
FOCUSED_ASPECTS = (
    "diagnosis",
    "interpretation",
    "testing",
    "management",
    "disposition",
    "prevention",
    "prognosis",
)
# Drills that can be built into a mini-case (used only when the round has no full case).
FOCUSED_DRILLS_EXCLUDED = ("bias:anchoring", "bias:search_satisficing", "art:PR", "art:DDX")
ROUND_LIMITS = {"mcqs": (0, 10), "focused": (0, 6)}
CARDS_PER_ROUND_LIMITS = (1, 100)  # config.cards_per_round: flashcards off is the way to have none
# Rough minutes per item, answering plus reading its feedback: the plan's estimate and the one
# the page shows (round_minutes). A one-step case ("discriminate") is shorter than an unfolding one.
MINUTES_PER = {"mcq": 5, "focused": 10, "unfolding": 25, "discriminate": 15}
# Measured time (issue #47). A round is timed from the stamps the engine sets as the round goes
# (round_timing); a stretch without any step longer than IDLE_GAP_MINUTES counts for that long
# and the rest is cut. The estimates move from MINUTES_PER to the learner's own pace over
# PACE_FULL_ROUNDS timed rounds; the hint appears from HINT_MIN_ROUNDS.
IDLE_GAP_MINUTES = 15
PACE_FULL_ROUNDS = 10
HINT_MIN_ROUNDS = 5
TIMED_MIN_MINUTES = 3  # below this the stamps were not set as the round went: not a timed round
PACE_LIMITS = (0.25, 4.0)  # a round's minutes against the defaults for its mix, kept within reason
READING_WPM = 200  # reading the short questions' feedback, when the case came in the same message
LEGACY_MINUTES_CAP = (
    180  # what older versions capped a whole session at: such a value is no measurement
)
GENERIC_WORDS = {
    "acute",
    "chronic",
    "disease",
    "disorder",
    "disorders",
    "management",
    "issues",
    "inpatient",
    "outpatient",
    "basics",
    "common",
    "general",
    "emergencies",
    "emergency",
    "workup",
    "assessment",
    "syndrome",
    "therapy",
    "treatment",
    "approach",
    "patient",
    "care",
    "complications",
    "severe",
    "infection",
    "infections",
    "including",
    "related",
    "selection",
    "control",
    "medical",
    "hospital",
}

# Caps that keep the state small (it is read and written whole every session).
PREPARED_MAX_AGE_DAYS = 30
# The header of every Anki file: the close's and the deck page's export (filled into the page's
# script as it is published, round_text.publish_page_files, or the deck page; #137), so the two cannot drift apart.
ANKI_HEADER = "#separator:tab\n#html:false\n#notetype:Cloze\n#deck:Clinical CME\n#tags column:3\n#guid column:4\n"

CAP_SESSIONS = 50  # current-period sessions kept in full
CAP_PREVIOUS = 60  # older sessions kept in compact form
CAP_HISTORY = 8  # per-topic history rows
CAP_RESOLVED = 40
CAP_REVIEWS = 6
CAP_BLOCKS = 24  # finished blocks kept (theme, dates, rounds)
CAP_ERRATA = 40
CLIP_GAP = 400
CLIP_ELEMENT = 220
CLIP_EVIDENCE = 140


# The extras (issue #113): what a round adds to its items, each one switch, shown once at setup as a
# checklist with its cost (onboarding.md) and on the page; decided by the usage preset unless the
# learner set it (PRESET_KEYS). `listening` is the podcast picks. Each with what the learner reads.
EXTRAS = {
    "flashcards": "Flashcards",
    "listening": "Podcast picks",
    "under_the_hood": "Under the hood",
    "basis_questions": "Basis questions",
}
