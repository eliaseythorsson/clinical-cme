"""What the learner and a visitor read about the product says what the constants say (#760): the
block length, the default preset's ladder, rest and shares, the helpers' model, the evidence
Economy checks."""

import os
import re

from conftest import ROOT, SKILL
from examples import cme

PLUGIN = os.path.join(ROOT, "plugins", "clinical-cme")
WIDE = cme.spacing_policy()  # a ledger that sets nothing


def flat(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return re.sub(r"\s*\n(?:>\s*)?\s*", " ", fh.read())


HOW = flat(ROOT, "docs", "how-it-works.md")
ONBOARDING = flat(SKILL, "references", "onboarding.md")
SETTINGS = flat(SKILL, "templates", "folio", "js", "settings.js")


def hint(option):
    """What the page's Settings say under one choice of usage."""
    return re.search(r'"us-%s", "\w+", "([^"]*)"' % option, SETTINGS).group(1)


def test_the_block_length_is_the_default_preset_s():
    n = WIDE.block_length
    assert "blocks of %d on one domain" % n in HOW
    assert "blocks of %d on one area" % n in ONBOARDING
    theme = flat(SKILL, "references", "spacing_theme.md")
    assert "new block of %d (" % n in theme
    for text in (HOW, theme):
        examples = re.findall(r"[Rr]ound \d+ of (\d+)", text)
        assert examples and set(examples) == {str(n)}


def test_how_it_works_gives_the_default_ladder_rest_and_shares():
    assert cme.SPACING_PRESET_NAMES[cme.SPACING_PRESET_DEFAULT] + ", the default" in HOW
    assert "(%s days)" % ", ".join(str(d) for d in WIDE.intervals_days) in HOW
    assert "No topic returns within %d days" % WIDE.min_return_days in HOW
    share = dict(WIDE.block_shares)
    assert (
        "about %d%% of short questions from the theme, %d%% due repeats, %d%% wildcards"
        % (share["theme"], share["repeat"], share["wildcard"])
        in HOW
    )


def test_the_faq_gives_each_preset_s_rest_in_weeks():
    words = {7: "one", 14: "two", 21: "three"}
    rest = {
        name: words[cme.spacing_policy({"config": {"spacing_preset": name}}).min_return_days]
        for name in cme.SPACING_PRESETS
    }
    assert (
        "never sooner than %(wide)s weeks (%(balanced)s with Balanced spacing, "
        "%(focused)s with Focused)" % rest in ONBOARDING
    )


def test_the_text_names_the_model_the_helpers_run_on():
    work = cme.USAGE_WORK
    assert {w[role] for w in work.values() for role in ("author", "checker")} == {"opus"}
    assert "helper agent, on Opus, with either preset" in HOW
    readme = flat(PLUGIN, "README.md")
    row = re.search(r"\| Model to start the chat in \|([^|]*)\|([^|]*)\|", readme)
    for option, cell in zip(("full", "economy"), row.groups()):
        floor = work[option]["min_model"]
        assert floor + " or above" in hint(option) and floor + " or above" in cell
        assert "Sonnet" not in hint(option)


def test_economy_s_hint_says_what_its_preset_does():
    preset = cme.USAGE_PRESETS["economy"]
    assert cme.USAGE_WORK["economy"]["evidence"] == "keys"
    assert "only the claims the answers turn on are checked" in hint("economy")
    assert (preset["mcqs"], preset["focused"], cme.CASE_EVERY["economy"]) == (2, 1, 2)
    assert "2 MCQs and a focused question, the case every other round" in hint("economy")
    # neither preset takes the podcast picks away (8.5.1)
    assert all("listening" not in p for p in cme.USAGE_PRESETS.values())
    assert "| Podcast picks | Yes | Yes |" in flat(PLUGIN, "README.md")
