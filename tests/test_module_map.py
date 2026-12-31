"""The engine's module map (issues #134, #164): the comment in cme_engine/__init__.py names every
module of the package in import order, the sections each holds and the commands whose handlers each
section holds, so a reader finds a command without searching; every command of the parser has its
handler where the map says. Each module imports only from the modules above it (ADR 0024): the
imports point one way and form no cycle, and no module does anything when imported but define."""

import argparse
import ast
import os
import re
import subprocess
import sys

import pytest

from conftest import CME, ENGINE, PACKAGE
from examples import cme

SECTION_RE = re.compile(r"^# -{64} (.+)$")
HANDLER_RE = re.compile(r"^def cmd_(\w+)\(")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def the_map():
    """[(module, [(section title, [commands])])] as the map in __init__.py lists them."""
    lines = read(os.path.join(ENGINE, "__init__.py")).splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("# Module map:"))
    rows, seen = [], False
    for line in lines[start + 1 :]:
        if not line.startswith("#"):
            break
        if line.startswith("#     "):
            title, _, cmds = line[6:].partition(" -> ")
            rows[-1][1].append(
                (title.strip(), [c.strip() for c in cmds.split(",")] if cmds else [])
            )
        elif line.startswith("#   "):
            seen = True
            rows.append((line[4:].strip(), []))
        elif seen:
            break
    return rows


def sections(module):
    rows = []
    for line in read(os.path.join(ENGINE, module)).splitlines():
        m = SECTION_RE.match(line)
        if m:
            rows.append((m.group(1).strip(), []))
            continue
        m = HANDLER_RE.match(line)
        if m:
            assert rows, "%s: a handler before the first section: %s" % (module, line)
            rows[-1][1].append(m.group(1).replace("_", "-"))
    return rows


def modules():
    return sorted(n for n in os.listdir(ENGINE) if n.endswith(".py") and n != "__init__.py")


def test_the_map_names_every_module_once():
    names = [m for m, _ in the_map()]
    assert sorted(names) == modules() and len(set(names)) == len(names)
    # and the engine's one namespace (main.MODULES), from which the turn and these tests read
    assert sorted(m.__name__.rsplit(".", 1)[-1] + ".py" for m in cme._modules) == modules()


def test_the_module_map_names_every_section_and_handler_in_order():
    for module, rows in the_map():
        assert rows == sections(module), "update the module map in cme_engine/__init__.py"


def test_every_command_of_the_parser_has_its_handler_in_the_map():
    sub = next(a for a in cme.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    mapped = {c: m for m, rows in the_map() for _, cmds in rows for c in cmds}
    for name, parser in sub.choices.items():
        handler = parser.get_default("fn")
        assert handler.__name__.startswith("cmd_"), name
        command = handler.__name__[4:].replace("_", "-")
        assert handler.__module__.endswith("." + mapped[command][:-3]), name


def test_the_map_ends_with_main():
    assert the_map()[-1][0] == "main.py" and the_map()[-1][1][-1] == ("main", [])


def imports(module):
    """The package's modules that `module` imports (at any depth of its code)."""
    out = set()
    for node in ast.walk(ast.parse(read(os.path.join(ENGINE, module)))):
        if isinstance(node, ast.ImportFrom) and node.level:
            assert node.level == 1, module
            targets = [node.module] if node.module else [a.name for a in node.names]
            out.update(t + ".py" for t in targets)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = (
                [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            )
            assert not any(n.split(".")[0] == PACKAGE for n in names), module
    return out


def test_the_imports_point_one_way_and_form_no_cycle():
    graph = {m: imports(m) for m in modules()}
    done, path = set(), []

    def visit(m):
        assert m not in path, "an import cycle: %s" % " -> ".join(path[path.index(m) :] + [m])
        if m in done:
            return
        path.append(m)
        for n in sorted(graph[m]):
            visit(n)
        path.pop()
        done.add(m)

    for m in graph:
        visit(m)
    order = [m for m, _ in the_map()]
    for m, targets in graph.items():
        for n in targets:
            assert order.index(n) < order.index(m), "%s imports %s, below it in the map" % (m, n)


def test_importing_a_module_only_defines():
    """No import-time side effects: at the top level, imports, definitions and assignments only."""
    allowed = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign)
    for module in modules() + ["__init__.py"]:
        body = ast.parse(read(os.path.join(ENGINE, module))).body
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            body = body[1:]  # the docstring
        assert all(isinstance(node, allowed) for node in body), module


def test_cme_py_only_runs_the_package():
    """The command the assistant runs is unchanged; the engine is the package beside it."""
    tree = ast.parse(read(CME))
    imported = {
        node.module if isinstance(node, ast.ImportFrom) else a.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for a in node.names
    }
    assert imported == {"os", "sys", PACKAGE + ".main"}
    assert not any(isinstance(n, (ast.FunctionDef, ast.ClassDef)) for n in tree.body)


@pytest.mark.parametrize("flag", ["-I", "-P"])
def test_cme_py_finds_its_package_when_python_runs_isolated(tmp_path, flag):
    """`python3 -I` (and -P, PYTHONSAFEPATH) leaves the script's folder off sys.path; the single
    file ran that way, so the package beside it must still be found."""
    if flag == "-P" and sys.version_info < (3, 11):
        pytest.skip("-P is Python 3.11+")
    r = subprocess.run(
        [sys.executable, flag, CME, "--help"], cwd=str(tmp_path), capture_output=True, text=True
    )
    assert r.returncode == 0 and "usage: cme.py" in r.stdout, r.stderr


def test_a_module_defines_no_name_a_second_time():
    """A second `_OPENS = …` further down replaces the first for the functions above it too, and nothing says
    so: it once changed how a dose is held against its claim (#925). A name built up in steps reads itself."""
    for module in modules():
        seen = set()
        for node in ast.parse(read(os.path.join(ENGINE, module))).body:
            names = [n for n in ast.walk(node) if isinstance(n, ast.Name)]
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                defined, used = {node.name}, set()
            elif isinstance(node, ast.ImportFrom):
                defined, used = {a.asname or a.name for a in node.names}, set()
            else:
                defined = {n.id for n in names if isinstance(n.ctx, ast.Store)}
                used = {n.id for n in names if isinstance(n.ctx, ast.Load)}
            assert not (defined & seen) - used, (module, node.lineno, sorted(defined & seen))
            seen |= defined


# the names two modules defined when this guard was written (2026-12-21, #749): none since
SHARED_NAMES = {"_listed", "_release_warnings", "newer_line", "topic_domain"}


def test_no_new_name_is_defined_in_two_modules():
    """The engine's modules are also read as one flat namespace (`E` in turn.py, `cme` in the
    tests: main.engine_names, conftest.EngineView). There a name two modules define is one name:
    the later module's wins in `E`, and a test that patches it rebinds it in both modules, also
    after the test (#749: a new `step_lines` in draft.py beside network.py's)."""
    homes = {}
    for name in sorted(os.listdir(ENGINE)):
        if not name.endswith(".py"):
            continue
        for node in ast.parse(read(os.path.join(ENGINE, name))).body:
            if isinstance(node, ast.Assign):
                defined = [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                defined = [node.name]
            else:
                continue
            for d in defined:
                homes.setdefault(d, set()).add(name)
    shared = {d for d, where in homes.items() if len(where) > 1}
    assert shared - SHARED_NAMES == set(), sorted(shared - SHARED_NAMES)
    assert SHARED_NAMES - shared == set()  # one renamed since: take it off the list
