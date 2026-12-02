"""The engine's module map (issue #134): the comment at the top of cme.py names every section in
order and the commands whose handlers each holds, so a reader finds a command without searching;
every command of the parser has its handler in the section the map names."""

import argparse
import re

from examples import cme

SECTION_RE = re.compile(r"^# -{64} (.+)$")
HANDLER_RE = re.compile(r"^def cmd_(\w+)\(")


def engine_lines():
    with open(cme.__file__, encoding="utf-8") as fh:
        return fh.read().splitlines()


def the_map():
    lines = engine_lines()
    start = next(i for i, line in enumerate(lines) if line.startswith("# Module map:"))
    rows, seen = [], False
    for line in lines[start + 1 :]:
        if not line.startswith("#"):
            break
        if line.startswith("#   "):
            seen = True
            title, _, cmds = line[4:].partition(" -> ")
            rows.append((title.strip(), [c.strip() for c in cmds.split(",")] if cmds else []))
        elif seen:
            break
    return rows


def the_file():
    rows = []
    for line in engine_lines():
        m = SECTION_RE.match(line)
        if m:
            rows.append((m.group(1).strip(), []))
            continue
        m = HANDLER_RE.match(line)
        if m:
            assert rows, "a handler before the first section: %s" % line
            rows[-1][1].append(m.group(1).replace("_", "-"))
    return rows


def test_the_module_map_names_every_section_and_handler_in_order():
    assert the_map() == the_file(), "update the module map at the top of cme.py"


def test_every_command_of_the_parser_has_its_handler_in_the_map():
    sub = next(a for a in cme.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    mapped = {c for _, cmds in the_map() for c in cmds}
    for name, parser in sub.choices.items():
        handler = parser.get_default("fn").__name__
        assert handler.startswith("cmd_") and handler[4:].replace("_", "-") in mapped, name


def test_the_map_ends_with_main():
    assert the_map()[-1] == ("main", [])
