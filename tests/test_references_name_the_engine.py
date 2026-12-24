"""What SKILL.md and the references name exists: a command said to print or refuse something, an
option, a field. (Files: `test_skill_docs.py`.) The references are the program an assistant runs, and a renamed command
or field in the engine leaves them pointing at nothing (`status`, `record` and `reflect` were
gone for several versions while four references still said what they print)."""

import glob
import os
import re

import pytest

from conftest import ROOT, SKILL
from examples import cme

TEXTS = [os.path.join(SKILL, "SKILL.md")] + sorted(
    glob.glob(os.path.join(SKILL, "references", "*.md"))
)
COMMANDS = {
    call.strip("`").split()[0] for call, _ in tuple(cme.COMMANDS) + tuple(cme.MAINTENANCE_COMMANDS)
}
# names that belong to nobody's code here: the app's own artifact tools, the maintainer's commands,
# an example of a free code, and files the assistant writes for itself
ELSEWHERE = {
    "declare_capabilities",
    "read_declaration",
    "sunk_cost",
    "review_notes",
    "waiting_step",  # a key of the testing note's free answers
    "critical_errors",  # the review's key figures, kept as given
    "errors_per_session",
    "claims_questions",  # claims_<part>.jsonl, a name the code makes from the part
    "claims_case",
    "--max-time",  # curl's
    "save_to_library",  # the Spotify connector's tool (#817)
}


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def shipped():
    """The text of everything that could define a name: the engine, the scripts beside it, the
    pages and other templates, the hooks, and the maintainer's tools."""
    paths = glob.glob(os.path.join(SKILL, "scripts", "**", "*.py"), recursive=True)
    paths += glob.glob(os.path.join(SKILL, "templates", "*"))
    paths += glob.glob(os.path.join(ROOT, "plugins", "clinical-cme", "hooks", "*"))
    paths += glob.glob(os.path.join(ROOT, "*.py"))
    return "\n".join(read(p) for p in paths if os.path.isfile(p))


CODE = shipped()
FILES = {
    os.path.splitext(os.path.basename(p))[0]
    for p in glob.glob(os.path.join(SKILL, "references", "**", "*.md"), recursive=True)
}
ACTS = r"(?:also |then |alone )?(?:prints?|reports|warns|refuses|stops|assigns?)\b"


def acting(text):
    """The commands a text says do something: `x` prints …, `x`/`y` assign …, `cme.py x`."""
    text = re.sub(r"\s+", " ", text)
    found = set(re.findall(r"cme\.py(?: --today <[^>]*>)? ([a-z][a-z-]+)", text))
    for run in re.findall(r"((?:`[a-z-]+`(?:/|, | and )?)+) " + ACTS, text):
        found |= set(re.findall(r"`([a-z-]+)`", run))
    return found


def named(text):
    """The options and the names with an underscore a text gives in backticks or as a JSON key."""
    found = set()
    for quoted in re.findall(r"`([^`\n]+)`", text) + re.findall(r'"([a-z_]+)":', text):
        found |= set(re.findall(r"(?<![\w-])--[a-z][a-z-]+|\b[A-Za-z]+(?:_[A-Za-z]+)+\b", quoted))
    return found


@pytest.mark.parametrize("path", TEXTS, ids=os.path.basename)
def test_every_command_said_to_act_exists(path):
    assert acting(read(path)) - COMMANDS == set()


@pytest.mark.parametrize("path", TEXTS, ids=os.path.basename)
def test_every_option_and_field_named_is_in_the_code(path):
    names = named(read(path)) - ELSEWHERE - FILES
    assert sorted(n for n in names if n not in CODE) == []


def test_the_check_sees_what_it_is_for():
    assert acting("`status` reports\n`review_due`; `record`/`reflect` assign IDs") == {
        "status",
        "record",
        "reflect",
    }
    assert acting("run `python3 cme.py --today <date> gone --work W`") == {"gone"}
    assert named('`turn --no-such-flag`, `no_such_field`, {"other_name": 1}') == {
        "--no-such-flag",
        "no_such_field",
        "other_name",
    }
