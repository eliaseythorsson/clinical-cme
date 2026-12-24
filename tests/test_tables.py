"""The command table (references/commands.md) and the work-folder file table
(references/work_folder.md) are printed
from the engine's rows by the repo's maintain.py and compared here, as the key-header table of
rule 9 is (issue #76): the command list is written once, in cme.py, and cannot drift from the
parser. The maintainer's commands are maintain.py's, not the shipped engine's (issue #134)."""

import os
import re

from conftest import MAINTAIN, SKILL, run_script
from examples import cme, maintain

COMMANDS_MD = os.path.join(SKILL, "references", "commands.md")
COMMANDS_DIR = os.path.join(SKILL, "references", "commands")
WORK_FOLDER_MD = os.path.join(SKILL, "references", "work_folder.md")


def between(path, opening, closing):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    assert text.count(opening) == 1 and text.count(closing) == 1
    return text.split(opening)[1].split(closing)[0].strip()


def test_the_command_table_in_commands_md_is_the_one_cme_py_generates():
    assert (
        between(COMMANDS_MD, maintain.COMMAND_TABLE_OPEN, maintain.COMMAND_TABLE_CLOSE)
        == maintain.command_table()
    ), "run `python3 maintain.py command-table --write`"


def test_each_command_has_its_own_file_and_it_is_the_one_generated():
    """Issue #477, ADR 0036: a lookup of one command reads `commands/<name>.md`, not the table;
    the files are generated, none is missing, stale or edited by hand, and none grows large."""
    files = maintain.command_files()
    assert sorted(os.listdir(COMMANDS_DIR)) == sorted(n + ".md" for n in files), (
        "run `python3 maintain.py command-table --write`"
    )
    for name, body in files.items():
        with open(os.path.join(COMMANDS_DIR, name + ".md"), encoding="utf-8") as fh:
            assert fh.read() == body, "%s: run `python3 maintain.py command-table --write`" % name
        assert len(body) <= maintain.COMMAND_FILE_CEILING, name
        assert "\\|" not in body


def test_every_command_file_named_in_the_skill_exists():
    files = maintain.command_files()
    refs = os.path.join(SKILL, "references")
    paths = [os.path.join(SKILL, "SKILL.md")] + [
        os.path.join(refs, n) for n in os.listdir(refs) if n.endswith(".md")
    ]
    found = 0
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            for name in re.findall(r"commands/([a-z-]+)\.md", fh.read()):
                assert name in files, "%s names commands/%s.md" % (os.path.basename(path), name)
                found += 1
    assert found


def test_write_brings_a_stale_copy_into_step(tmp_path):
    """`command-table --write` on a copy: a stale index, an edited file and a file that is no
    command's all end as the tree stands."""
    refs = tmp_path / "references"
    (refs / "commands").mkdir(parents=True)
    with open(COMMANDS_MD, encoding="utf-8") as fh:
        index = fh.read()
    stale = index.replace(maintain.command_table(), "old")
    assert stale != index
    (refs / "commands.md").write_text(stale, encoding="utf-8")
    (refs / "commands" / "gone.md").write_text("x", encoding="utf-8")
    (refs / "commands" / "save.md").write_text("edited", encoding="utf-8")
    files = maintain.command_files()
    assert maintain.write_command_files(refs) == len(files)
    assert (refs / "commands.md").read_text(encoding="utf-8") == index
    assert sorted(p.name for p in (refs / "commands").iterdir()) == sorted(n + ".md" for n in files)
    assert (refs / "commands" / "save.md").read_text(encoding="utf-8") == files["save"]


def test_the_file_table_in_work_folder_md_is_the_one_cme_py_generates():
    assert (
        between(WORK_FOLDER_MD, maintain.FILE_TABLE_OPEN, maintain.FILE_TABLE_CLOSE)
        == maintain.file_table()
    ), "run `python3 maintain.py file-table` and paste its output into work_folder.md §6.1"


def test_the_commands_print_the_tables_between_their_markers():
    for name, opening, table, closing in (
        (
            "command-table",
            maintain.COMMAND_TABLE_OPEN,
            maintain.command_table(),
            maintain.COMMAND_TABLE_CLOSE,
        ),
        ("file-table", maintain.FILE_TABLE_OPEN, maintain.file_table(), maintain.FILE_TABLE_CLOSE),
    ):
        r = run_script(MAINTAIN, [name])
        assert r.returncode == 0 and r.stdout.strip() == "%s\n%s\n%s" % (opening, table, closing)


def test_every_command_of_the_parser_is_in_the_table_and_no_other():
    import argparse

    sub = next(a for a in cme.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    parsers = set(sub.choices) - {"reindex"}  # the old name of rebuild-page, named in its row
    assert set(maintain.command_names()) == parsers


def test_help_of_every_command_names_its_own_file(work):
    """Issue #477: `cme.py <command> --help` says where the command is described, and the file
    exists; a reader who does not know a command is sent to one small file."""
    import argparse

    sub = next(a for a in cme.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    for name, parser in sub.choices.items():
        found = re.findall(r"references/commands/([a-z-]+)\.md", parser.description)
        assert found == ["rebuild-page" if name == "reindex" else name], name
        assert os.path.isfile(os.path.join(COMMANDS_DIR, found[0] + ".md")), name
    r = work.run("snooze", "--help")
    assert r.returncode == 0 and "references/commands/snooze.md" in " ".join(r.stdout.split())


def test_every_fixed_file_name_of_the_work_folder_is_in_the_file_table():
    table = maintain.file_table()
    for name in (
        cme.WORK_FILE,
        cme.PLAN_FILE,
        cme.ANSWERS_FILE,
        cme.FEEDBACK_QUESTIONS_FILE,
        cme.STAGE2_FILE,
        cme.FEEDBACK_FILE,
        cme.ROUND_FILE,
        cme.RECORD_FILE,
        cme.PART_A_FILE,
        cme.REFLECTION_FILE,
        cme.PART_B_FILE,
        cme.NEXT_DIR,
        cme.PUBLISH_DIR,
        cme.PUBLISH_FILE,
        cme.VERIFY_FILE,
        cme.TIMES_FILE,
        cme.CLOSE_FROM_FILE,
        cme.EARLIER_DIR,
    ) + cme.SEALED_FILES:
        assert "`%s" % name in table, name


MOVED = (
    "key-table",
    "command-table",
    "file-table",
    "blueprint-md",
    "central-checks",
    "apply-mapping",  # issue #135
)
NEVER_IN_ENGINE = (
    "add-point",  # issue #808
    "episode-index",
    "episode-snapshot",
    "fetch-survey",  # issue #593
    "listen-eval",  # issue #751
    "monthly-papers",  # issue #278
    "move-deck",  # issue #791
    "reading-load",  # docs/reading-load.md
    "search-eval",  # issue #801
    "stable-copy",  # issue #168
    "subjects-check",  # issue #801
)  # the maintainer's from the start (issue #238)


def subcommands(parser):
    import argparse

    return set(
        next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices
    )


def test_the_maintainers_commands_are_the_maintenance_scripts_not_the_engines():
    assert not (set(MOVED) | set(NEVER_IN_ENGINE)) & subcommands(cme.build_parser())
    assert subcommands(maintain.build_parser()) == set(MOVED) | set(NEVER_IN_ENGINE)
    for name in MOVED:
        r = run_script(cme.__file__, [name])
        assert r.returncode == 2 and "invalid choice" in r.stderr, name


def test_the_maintenance_script_lives_outside_the_plugin():
    plugin = os.path.join(os.path.dirname(os.path.dirname(SKILL)), "")
    assert not os.path.abspath(MAINTAIN).startswith(os.path.abspath(plugin))
    for _, _, files in os.walk(os.path.dirname(os.path.dirname(SKILL))):
        assert "maintain.py" not in files


def test_the_deck_row_names_every_command_and_file_that_writes_it():
    """The row named only `close` and `finish-backfill`; the save and the preparation write the
    deck's files too (`--deck`), and three of its files are written only at times."""
    row = next(r for r in cme.WORK_FILES if r[0] == "`deck/`")
    for command in ("`save --deck`", "`close`", "`finish-prepare --deck`", "`finish-backfill`"):
        assert command in row[1]
    for name in (cme.DECK_SUSPENDED_FILE, cme.DECK_REPLIES_FILE, cme.DECK_SIGNED_FILE):
        assert "`%s`" % name in row[1]
