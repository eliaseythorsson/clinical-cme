"""The command table (references/commands.md) and the work-folder file table
(references/work_folder.md) are printed
from the engine's rows by the repo's maintain.py and compared here, as the key-header table of
rule 9 is (issue #76): the command list is written once, in cme.py, and cannot drift from the
parser. The maintainer's commands are maintain.py's, not the shipped engine's (issue #134)."""

import os

from conftest import MAINTAIN, SKILL, run_script
from examples import cme, maintain

COMMANDS_MD = os.path.join(SKILL, "references", "commands.md")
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
    ), "run `python3 maintain.py command-table` and paste its output into commands.md §6"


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
    "episode-index",
    "episode-snapshot",
    "monthly-papers",  # issue #278
    "reading-load",  # docs/reading-load.md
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
