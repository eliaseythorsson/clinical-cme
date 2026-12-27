"""The main skill file stays short, keeps the blinding rules itself, and points only at
reference files that exist (issue #14)."""

import glob
import os
import re

from conftest import ROOT, SKILL, engine_modules

SKILL_MD = os.path.join(SKILL, "SKILL.md")
REFERENCES = os.path.join(SKILL, "references")
INDEX = os.path.join(REFERENCES, "index.md")  # every reference and when it is read (ADR 0050)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return re.sub(r"\s+", " ", text)


def test_skill_file_is_about_250_lines():
    assert len(read(SKILL_MD).splitlines()) <= 260


def test_blinding_rules_are_in_the_skill_file_itself():
    text = flat(read(SKILL_MD))
    # the examiner never marks its own items
    assert "You never mark your own items" in text
    # before Stage 2 the examiner reads only the results bank
    assert "Before Stage 2 you read only the case's results bank" in text
    assert "present --block bank" in text
    # a sealed file is opened only when its part is answered; `present` never shows a key
    assert "only when that part's answers are in" in text
    assert "which never contains a key" in text
    assert (
        "Do not open `sealed_case.md`, `kit_case.md` or `evidence_case.md` until the final answers"
        in text
    )


def test_moved_sections_have_a_reference_file_and_a_pointer():
    text = read(INDEX)
    for name, headings in {
        "preparing.md": ["After the close", "Prepare only", "Always-ready rounds"],
        "prepare_only.md": ["Prepare only", "Always-ready rounds"],
        "requests.md": ["Requests", "Testing mode", "Round variants"],
    }.items():
        assert "references/%s" % name in text
        body = read(os.path.join(REFERENCES, name))
        for heading in headings:
            assert re.search(r"^## \d+\. %s" % re.escape(heading), body, re.M), (name, heading)
    assert "## 5. FAQ" in read(os.path.join(REFERENCES, "onboarding.md"))
    assert "onboarding.md" in text and "FAQ" in text


def test_every_reference_file_named_exists():
    names = {os.path.basename(p) for p in glob.glob(os.path.join(REFERENCES, "*.md"))}
    for path in [SKILL_MD, os.path.join(SKILL, "README.md")] + glob.glob(
        os.path.join(REFERENCES, "*.md")
    ):
        for name in re.findall(r"references/([a-z_]+\.md)", read(path)):
            assert name in names, "%s names %s" % (os.path.basename(path), name)
    # every reference file is in the index, which the skill file names, so it is found when needed
    table = read(INDEX)
    assert "`references/index.md`" in read(SKILL_MD)
    for name in names - {"index.md"}:
        assert "`references/%s`" % name in table, name
    # the skill file's own short table names files that exist, and stays short
    short = read(SKILL_MD).split("| When | Read (in `references/`) |")[1].split("\n\n")[0]
    assert set(re.findall(r"`([a-z_]+\.md)`", short)) <= names and len(short) < 2500


def test_section_pointers_into_the_new_references_exist():
    """`preparing.md` §N and `requests.md` §N, wherever they are written, name a real section."""
    sections = {
        name: set(re.findall(r"^## (\d+)\.", read(os.path.join(REFERENCES, name)), re.M))
        for name in ("preparing.md", "requests.md", "prepare_only.md")
    }
    for path in [SKILL_MD] + glob.glob(os.path.join(REFERENCES, "*.md")):
        for name, first, last in re.findall(
            r"`(preparing\.md|requests\.md|prepare_only\.md)`\s+§(\d+)(?:–(\d+))?", flat(read(path))
        ):
            for n in range(int(first), int(last or first) + 1):
                assert str(n) in sections[name], "%s points at %s §%d" % (
                    os.path.basename(path),
                    name,
                    n,
                )


def test_section_pointers_into_the_split_references_exist():
    """Issue #92: the references were split so that each turn reads only what it uses; every
    `file.md` §N (or section N) written in the skill, the engine or the simulation's prompts names
    a section that exists in that file, so a pointer never sends a reader to the wrong place."""
    names = (
        "feedback_guide.md",
        "feedback_live.md",
        "grading.md",
        "coding.md",
        "disputes.md",
        "publishing.md",
        "publishing_stores.md",
        "store.md",
        "evidence_check.md",
        "analysis_framework.md",
        "session_log.md",
        "state_layout.md",
        "state_settings.md",
        "state_session.md",
        "state_usage.md",
        "state_usage_prepared.md",
        "round_forms.md",
        "reflection_form.md",
        "spacing.md",
        "spacing_theme.md",
        "spacing_policy.md",
        "commands.md",
        "work_folder.md",
        "round_clock.md",
        "round_waits.md",
        "page_state.md",
        "prepared_round.md",
        "ledger_mapping.md",
        "guideline_records.md",
    )
    sections = {
        name: set(
            re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", read(os.path.join(REFERENCES, name)), re.M)
        )
        for name in names
    }
    paths = (
        [SKILL_MD, os.path.join(SKILL, "scripts", "cme.py")]
        + engine_modules()
        + glob.glob(os.path.join(REFERENCES, "*.md"))
    )
    paths += glob.glob(os.path.join(ROOT, "sim", "prompts", "*.md"))
    pattern = r"(%s)`?\s+(?:§|section )(\d+(?:\.\d+)?)(?:–(\d+(?:\.\d+)?))?" % "|".join(
        re.escape(n) for n in names
    )
    found = 0
    for path in paths:
        for name, first, last in re.findall(pattern, flat(read(path))):
            for n in filter(None, (first, last)):
                assert n in sections[name] or any(s.startswith(n + ".") for s in sections[name]), (
                    "%s points at %s §%s" % (os.path.basename(path), name, n)
                )
                found += 1
    assert found > 80


def test_listening_is_described_where_each_reader_looks_for_it():
    """Issues #50, #238: the kit section in the rulebook, the matching in the examiner's
    reference, the selection rule in the feedback guide and the settings."""
    refs = os.path.join(os.path.dirname(SKILL_MD), "references")

    def doc(name):
        return read(os.path.join(refs, name))

    # rule 8's Listening section, in its own file for the checkers (#92); rule 8 points there
    rule8 = doc("standards_kits.md")  # rule 8, in its own file (#92)
    assert "**Listening** (`## Listening`" in rule8 and "`standards_listening.md`" in rule8
    listening_rule = doc("standards_listening.md")
    assert "`names:`" in listening_rule and "`broad:`" in listening_rule
    assert "No episode is named in a kit" in " ".join(listening_rule.split())
    checker = doc("evidence_check.md")
    assert "## 6. Listening: nothing to check" in checker and "`standards_listening.md`" in checker
    guide = doc("feedback_guide.md")
    assert (
        "### E2. Listening" in guide and "`listening.md`" in guide
    )  # the pick, in its own file (#92)
    listening = doc("listening.md")
    # the episodes come from the index, by the engine's matcher (#238): no search, no link built
    assert "listen-match" in listening and "No suitable episode found" in listening
    assert "episodes.jsonl.gz" in listening and "[Other apps](<link>)" in listening
    assert "`listening.ask_sources` true" in listening
    assert "## Listening" in doc("author.md") and "podcast_sources" in doc("onboarding.md")
    assert '"listening": false' in doc("requests.md") and "podcast_sources" in doc("requests.md")
    assert "`listening`" in doc("session_log.md")
    # reading pointers as data, for the page's Reading & listening view (issue #51)
    # (the form's part of Further reading is the examiner's alone: feedback_live.md, #484)
    assert "`round.json` as `reading`" in doc("feedback_live.md")
    assert "`round.json` as `reading`" not in guide and "`reading`" in doc("session_log.md")
    assert "`round.json` as `listening`" in listening
    assert "- `reading`:" in doc("round_forms.md") and "- `library`:" in doc("page_state.md")
    skill = read(SKILL_MD)
    assert "`listening.on`" in skill and "`podcast_sources`" in skill
    assert "`reading`, `listening` and `figures` only" in skill


def test_evidence_depth_is_described_where_each_reader_looks_for_it():
    """The examiner's rule in the feedback guide, the kit's notes in the rulebook, the author's
    and the checker's briefs, the setting, the figures in the schema; the names are the engine's."""
    from conftest import load_engine

    cme = load_engine()

    def doc(name):
        return read(os.path.join(REFERENCES, name))

    guide = doc("feedback_guide.md")
    assert (
        "### 4.1 Evidence depth" in guide and "`evidence_depth.md`" in guide
    )  # its own file (#92)
    depth = doc("evidence_depth.md")
    assert "# Evidence depth" in depth and "Missed today → the first depth, in full" in depth
    schema = doc("spacing.md")
    assert "### 4.2 Evidence depth" in schema
    for n, (name, need) in enumerate(cme.EVIDENCE_DEPTHS, 1):
        assert "| %d `%s` | %d" % (n, name, need) in depth, (
            name
        )  # the table's levels and thresholds
        assert "%d `%s` (%d" % (n, name, need) in schema, name
    rule8 = doc("standards_kits.md")  # rule 8, in its own file (#92)
    assert "**Deeper**" in rule8 and "`deeper`" in rule8 and "`evidence_depth.md`" in rule8
    # the block itself is described beside the depths (#482): read only when an item has a depth
    assert "**Deeper**" in depth and "put on the verification list" in depth
    assert "evidence_depth.md`" in doc("standards.md").split("## Rule 4.")[1].split("## Rule 5.")[0]
    assert "`depth`" in doc("author.md") and "`deeper` block" in doc("evidence_check.md")
    assert '"evidence_ladder": false' in doc("requests.md") and "`evidence_ladder` false" in doc(
        "onboarding.md"
    )
    assert "**Evidence depth**" in read(os.path.join(ROOT, "CONTEXT.md"))
    assert "`depth`" in doc("spacing.md") and "`given`" in depth


def test_the_examiner_reads_one_brief_before_grading():
    """Issue #77: what the examiner needs to grade and write feedback is in its brief, read before
    grading and nothing else; the rulebook keeps the item rules and points there for 5.3, 10 and
    11; the coding moved too. Issue #92: the brief is split so that each turn reads only what it
    uses: grading.md (the examiner's procedure) and feedback_guide.md (what the feedback says, the
    author's too) before grading; coding, disputes, evidence depth and listening when needed."""
    skill = read(INDEX)
    assert "Only what `next.read` names" in read(SKILL_MD)
    row = next(
        line
        for line in skill.splitlines()
        if line.startswith("| `references/grading.md`, `references/feedback_guide.md`")
    )
    # #141: in a round the engine names them (`next.read`, tested in test_turn.py), nothing else before grading
    assert (
        "nothing else before grading" in row
        and "`next.read`" in row
        and "never before the first message" in row
    )
    for name in ("standards.md", "analysis_framework.md", "disputes.md"):
        row = next(line for line in skill.splitlines() if "`references/%s`" % name in line)
        assert "before grading" not in row.lower(), name
    grading = read(os.path.join(REFERENCES, "grading.md"))
    for heading in (
        "## 1. Before writing feedback: verify",
        "## 2. Prepared text and live text",
        "### 2.1 Marks before text",
        "### 2.2 The draft",
        "### 2.4 The grader is not the author",
        "## 3. Reflection prompt",
        "## 4. The log needs the feedback verbatim",
    ):
        assert heading in grading, heading
    guide = read(os.path.join(REFERENCES, "feedback_guide.md"))
    for heading in (
        "## 1. Whose guidance, and for whom",
        "## 2. Structure of the feedback",
        "## 7. Prepared text and live text",
        "### 6.1 The glossary line (rule 5.3)",
        "### 6.2 Results the learner did not see (rule 10)",
        "### 6.3 Text for the learner speaks plainly (rule 11)",
    ):
        assert heading in guide, heading
    # what only the examiner writes live: its own file, so the author does not read it (reading load)
    live = read(os.path.join(REFERENCES, "feedback_live.md"))
    for heading in (
        "## 2. Structure of the feedback",
        "### B2. Focused questions: the score",
        "| 5 | Right decision, decisive reason given",
        "### D. Round summary",
        "### Figures",
        "### 4.2 The sibling line",
        "**Tailoring goes into the live parts**",
    ):
        assert heading in live, heading
    assert "feedback_live.md" not in read(os.path.join(REFERENCES, "author.md"))
    assert (
        "| 5 | Right decision" not in guide
    )  # scoring is the examiner's: the author does not read it
    # #484: what the examiner needs only some of the time is in its own file, named by `next.read`
    verify = read(os.path.join(REFERENCES, "grading_verify.md"))
    assert "Keep searches efficient" in verify and "Keep searches efficient" not in grading
    assert "`grading_verify.md`" in grading and "without running the verification list" in grading
    publishing = read(os.path.join(REFERENCES, "publishing.md"))
    assert "`publishing_stores.md`" in publishing and "`publishing_page_update.md`" in publishing
    assert (
        "hand back `state.json`" not in publishing
        and "Check what the page has declared" not in publishing
    )
    assert "hand back `state.json`" in read(os.path.join(REFERENCES, "publishing_stores.md"))
    assert "Check what the page has declared" in read(
        os.path.join(REFERENCES, "publishing_page_update.md")
    )
    coding = read(os.path.join(REFERENCES, "coding.md"))
    for heading in ("# Coding a round", "## 3. Errors", "## 5. Focused questions"):
        assert heading in coding, heading
    disputes = read(os.path.join(REFERENCES, "disputes.md"))
    assert "## 1. A score the learner sets" in disputes and "## 2. The learner's stop" in disputes
    # the rules on sources and the list of live parts: in feedback_guide.md, which the author reads too
    for text in (
        "Never invent a trial name",
        "quote at most a short phrase",
        "**the opening in the learner's own words**",
    ):
        assert text in guide and text not in grading, text
    # each part has one home: nothing moved out is left behind in the brief
    for text in (
        "| `DG` |",
        "### 7.1",
        "learner_stops",
        "| 2 `studies` |",
        "Podcast Index",
        "Brier score",
    ):
        assert text not in guide and text not in grading, text
    standards = read(os.path.join(REFERENCES, "standards.md"))
    for n, section in ((10, "§6.2"), (11, "§6.3")):
        body = standards.split("## Rule %d." % n)[1].split("## Rule %d." % (n + 1))[0]
        assert "`feedback_guide.md` %s" % section in body and len(body.split()) < 80, n
    # the coding is written once, in coding.md; calibration as `stats` reports it, in the review's framework
    analysis = read(os.path.join(REFERENCES, "analysis_framework.md"))
    assert "`coding.md`" in analysis and "| `DG` |" not in analysis and "| `DG` |" in coding
    assert "Brier score" in analysis and "Brier score" not in coding
    assert os.path.isfile(
        os.path.join(ROOT, "docs", "adr", "0009-prepared-feedback-adapted-live.md")
    )


def test_prepared_feedback_is_described_where_each_reader_looks_for_it():
    """Issue #78: the blocks in the rulebook, the draft in the brief, the record in the log, the
    checker's Blocks line, the simulation's examiner prompt."""

    def doc(name):
        return read(os.path.join(REFERENCES, name))

    rule8 = doc("standards_kits.md")  # rule 8, in its own file (#92)
    assert "<!-- block: Q4.2 missed -->" in rule8 and "`n missed` and `n partial`" in rule8
    assert "`n hit`" not in rule8 and "pearls" not in rule8  # one home per point (#749)
    assert "cme.py draft" in flat(doc("grading.md")) and "`prepared_feedback`" in doc(
        "session_log.md"
    )
    assert "**Blocks:**" in doc("evidence_check.md") and "prepared blocks" in doc("author.md")
    assert "`next.draft`" in flat(read(SKILL_MD))  # `turn` runs `draft` (#141)
    examiner = read(os.path.join(ROOT, "sim", "prompts", "examiner.md"))
    assert "cme.py draft" in examiner and "`quote`" in examiner
    context = read(os.path.join(ROOT, "CONTEXT.md"))
    for term in ("**Prepared block**", "**Marks before text**", "**Draft**", "**Live part**"):
        assert term in context, term


def test_a_missing_tool_gets_a_fixed_message_that_names_the_fix():
    """Issue #158: each missing capability has one fixed learner-facing message, of two sentences
    or fewer, naming the exact setting or step; they are written once, in `missing_tools.md` (a
    small file read whole, #92), and SKILL.md points there. The code-execution one is also quoted
    in SKILL.md, the only file the assistant can read when it has no code tool, and the two copies
    match."""
    section = read(os.path.join(REFERENCES, "missing_tools.md"))
    messages = {}
    for item in re.split(r"\n- ", section)[1:]:
        case = re.match(r"\*\*(.+?)\*\*", item).group(1)
        messages[case] = flat(re.search(r'"(.+?)"(?=\s|$)', item, re.S).group(1))
    assert set(messages) == {
        "No code execution",
        "A shell, but no Python 3.8 or newer",
        "No artifact tools",
        "No web search",
    }
    for case, message in messages.items():
        sentences = [s for s in re.split(r"(?<=[.?!])\s+(?=[A-Z])", message) if s]
        assert len(sentences) <= 2, (case, sentences)
    assert (
        "**Code execution and file creation** in Settings → Capabilities"
        in messages["No code execution"]
    )
    assert "**Create and edit files**" in messages["No code execution"]
    assert "Python 3.8 or newer" in messages["A shell, but no Python 3.8 or newer"]
    assert "python.org" in messages["A shell, but no Python 3.8 or newer"]
    assert "claude.ai or in the Claude desktop app" in messages["No artifact tools"]
    assert "folder or in files you keep" in messages["No artifact tools"]
    # the "+" menu is the classic chat's; the newer experience has no switch, so the message says which
    assert "in the classic chat: click **+**" in messages["No web search"]
    assert "**Web search**" in messages["No web search"] and "Owner" in messages["No web search"]

    skill = flat(read(SKILL_MD))
    assert messages["No code execution"] in skill
    assert "The skill cannot run here; say so in one line" not in skill
    tools = skill.split("## Tools and files", 1)[1].split("If tools load on demand", 1)[0]
    assert tools.count("`missing_tools.md`") >= 3  # Python, artifact tools, web search
    assert "`missing_tools.md`" in read(os.path.join(REFERENCES, "store.md"))
    assert "`missing_tools.md`" in read(os.path.join(REFERENCES, "onboarding.md"))
    # no pointer into a section of the large onboarding file for this (#92: split, not pointed into)
    assert "## 6." not in read(os.path.join(REFERENCES, "onboarding.md"))


def test_nobody_is_invited_to_contribute_and_claims_first_comes_with_a_bank_of_ones_own():
    """#839 (ADR 0044), in place of #428's paragraph on what claims first shares: setup asks nothing
    of a shared bank, and claims first turned on in a chat names a private one. That the re-reads
    are on and can be turned off is still said."""
    onboarding = read(os.path.join(REFERENCES, "onboarding.md"))
    for gone in ("claims_inbox", "invited", "public claims bank", "bank's owner"):
        assert gone not in onboarding, gone
    requests = read(os.path.join(REFERENCES, "requests.md"))
    row = next(x for x in requests.splitlines() if x.startswith("| **Claims first**"))
    assert '{"claims_first": true, "claims_bank": "page"}' in row and "private" in row
    assert '{"claims_reread": false}' in row and "about a minute" in row
    assert '"claims_inbox": "' not in requests  # nothing sets one any more
    # a ledger that has a bank is not moved to another one by turning claims first on
    kept = row.split("Anyone else", 1)[0]
    assert "`claims_bank`" in kept and """'{"claims_first": true}'""" in kept


def test_the_reflection_does_not_ask_for_reading_minutes():
    # #710 (owner, 2026-12-21, option A): reading is reported, if at all, by a done mark on the page
    grading = read(os.path.join(REFERENCES, "grading.md"))
    section = grading.split("## 3. Reflection prompt", 1)[1].split("\n## 4.", 1)[0]
    prompt = "\n".join(line for line in section.splitlines() if line.startswith(">"))
    assert "Quick reflection" in prompt
    assert "reading" not in prompt.lower() and "4." not in prompt
    assert "reading minutes" not in flat(read(SKILL_MD))
