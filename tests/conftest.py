"""Shared fixtures: run cme.py as the assistant does, in a scratch folder.

Every engine call goes through `run_script`: by default it runs the script's `main(argv)` in this
process (issue #73), isolated the way a separate `python script.py …` process is; with
CME_TEST_SUBPROCESS=1 in the environment every call is a real process, as the assistant runs it.
The few tests that need a real process whatever the switch says pass `process=True`.

The engine is a package beside cme.py (scripts/cme_engine/, ADR 0024). `load_engine` gives the
tests its names as one namespace, as they were when the engine was one file, and `engine_source`
its text."""

import builtins
import copy
import glob
import importlib.abc
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import traceback
import types
import warnings
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "plugins", "clinical-cme", "skills", "clinical-cme")
CME = os.path.join(SKILL, "scripts", "cme.py")
PACKAGE = "cme_engine"  # the engine's package, beside cme.py (ADR 0024)
ENGINE = os.path.join(SKILL, "scripts", PACKAGE)
MAINTAIN = os.path.join(
    ROOT, "maintain.py"
)  # the maintainer's tools, outside the plugin (issue #134)
SIM = os.path.join(ROOT, "sim", "simulate.py")
# The default blueprint as it was before the two-level one (issue #82), frozen: most tests plan on a
# fresh ledger and expect its topics. Tests of the shipped default read DEFAULT_BLUEPRINT.
BLUEPRINT = os.path.join(ROOT, "tests", "fixtures", "one_level", "blueprint.json")
DEFAULT_BLUEPRINT = os.path.join(SKILL, "templates", "blueprint.json")

SUBPROCESS = os.environ.get("CME_TEST_SUBPROCESS") == "1"

# The suite may run inside a Claude session: its id would have every round of the tests keep its
# messages' copies (#705). A test of the copies sets an id of its own.
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)


# ---- a part of the suite, for CI's machines


def _shard(text):
    """`--shard 2/3` as (2, 3)."""
    k, _, n = text.partition("/")
    if not (k.isdigit() and n.isdigit() and 1 <= int(k) <= int(n)):
        raise pytest.UsageError("--shard takes K/N with K from 1 to N, not %r" % text)
    return int(k), int(n)


def in_shard(nodeid, k, n):
    """A test's part is read off its id alone, so whatever else is collected, and in whatever
    order, the N parts together hold every test once."""
    return zlib.crc32(nodeid.encode("utf-8")) % n == k - 1


def pytest_addoption(parser):
    parser.addoption("--shard", metavar="K/N", help="run only part K of the suite cut in N")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--shard") is None:
        return
    k, n = _shard(config.getoption("--shard"))
    out = [item for item in items if not in_shard(item.nodeid, k, n)]
    items[:] = [item for item in items if in_shard(item.nodeid, k, n)]
    config.hook.pytest_deselected(items=out)


def load_script(name, path=None):
    """A script of the repository that is no package (evidence_rows.py, evidence_index.py, ...),
    loaded by its path as a new module named `name`: `path` under the root, by default
    `name`.py at the root (issue #374: the one loader the tests of those scripts share)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path or name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- running a script: in this process, or as its own process

_compiled = {}


def _code(script):
    """The script compiled once per version of its file: compiling cme.py is most of what a new
    process costs. Each call still executes it afresh into a new module."""
    st = os.stat(script)
    key = (script, st.st_mtime_ns, st.st_size)
    if key not in _compiled:
        with open(script, "rb") as fh:
            _compiled[key] = compile(fh.read(), script, "exec", dont_inherit=True)
    return _compiled[key]


class _CompiledOnce(importlib.machinery.SourceFileLoader):
    """A module of the engine from its code compiled once per version of the file (`_code`), with
    no bytecode written beside it."""

    def get_code(self, fullname):
        return _code(self.path)


class _EngineFinder(importlib.abc.MetaPathFinder):
    """Imports the engine package found in `folder` under the name `name`, into new modules each
    time, from code compiled once: what a new process imports, without the cost of compiling the
    whole engine again for every call."""

    def __init__(self, name, folder):
        self.name, self.folder = name, folder

    def find_spec(self, fullname, path=None, target=None):
        if fullname == self.name:
            file, search = os.path.join(self.folder, "__init__.py"), [self.folder]
        elif fullname.startswith(self.name + ".") and "." not in fullname[len(self.name) + 1 :]:
            file, search = os.path.join(self.folder, fullname.split(".")[-1] + ".py"), None
        else:
            return None
        if not os.path.isfile(file):
            return None
        return importlib.util.spec_from_file_location(
            fullname, file, loader=_CompiledOnce(fullname, file), submodule_search_locations=search
        )


def _package_modules(name):
    return {k: m for k, m in sys.modules.items() if k == name or k.startswith(name + ".")}


def _fresh_package(script):
    """While a script runs in this process: `import cme_engine` gives new modules of the package
    beside that script (an installed copy's own, for a copy). Returns what `_restore_package`
    needs to put sys.modules back as it was."""
    finder = _EngineFinder(PACKAGE, os.path.join(os.path.dirname(script), PACKAGE))
    saved = _package_modules(PACKAGE)
    for k in saved:
        del sys.modules[k]
    sys.meta_path.insert(0, finder)
    return finder, saved


def _restore_package(state):
    finder, saved = state
    sys.meta_path.remove(finder)
    for k in _package_modules(PACKAGE):
        del sys.modules[k]
    sys.modules.update(saved)


_loaded = [0]


class EngineView:
    """The engine's modules seen as the single file the tests were written against: every top-level
    name is an attribute (the object of the module that defines it), and setting one
    (monkeypatch.setattr) also rebinds it in every module that holds it, as each module imports by
    name what it uses. `__file__` is cme.py's, from which the tests find the skill's other files."""

    def __init__(self, modules, file):
        object.__setattr__(self, "_modules", modules)
        for module in modules:  # in import order: the defining module comes first
            for name, value in vars(module).items():
                if not name.startswith("__"):
                    self.__dict__.setdefault(name, value)
        object.__setattr__(self, "__file__", file)

    def __setattr__(self, name, value):
        held = [m for m in self._modules if name in vars(m)]
        for module in held or self._modules:
            setattr(module, name, value)
        object.__setattr__(self, name, value)

    def __delattr__(self, name):
        for module in self._modules:
            if name in vars(module):
                delattr(module, name)
        object.__delattr__(self, name)


def load_engine(skill=SKILL):
    """The engine of this copy of the skill, loaded afresh under a name of its own, as an
    EngineView; nothing is written into the skill."""
    _loaded[0] += 1
    name = "_engine_under_test_%d" % _loaded[0]
    finder = _EngineFinder(name, os.path.join(skill, "scripts", PACKAGE))
    sys.meta_path.insert(0, finder)
    try:
        main = importlib.import_module(name + ".main")
    finally:
        sys.meta_path.remove(finder)
    return EngineView(main.MODULES + (main,), os.path.join(skill, "scripts", "cme.py"))


def page_names():
    """The served paths of the page's files as the engine publishes them, index.html last."""
    return [rel for rel, _ in load_engine().page_files()]


def engine_modules(skill=SKILL):
    """The paths of the package's modules."""
    return sorted(glob.glob(os.path.join(skill, "scripts", PACKAGE, "*.py")))


def engine_source(skill=SKILL):
    """The engine's whole text: cme.py, then the package's modules."""
    paths = [os.path.join(skill, "scripts", "cme.py")] + engine_modules(skill)
    return "".join(_read(p) for p in paths)


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _newlines(text):
    """What text mode (universal newlines) makes of a pipe's content, as subprocess.run(text=True)
    reads the child's output. (The child reads its standard input untranslated.)"""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _exit_status(code, stderr):
    """What `sys.exit(code)` leaves as the process's exit status."""
    if code is None:
        return 0
    if isinstance(code, int):
        return code & 0xFF
    stderr.write("%s\n" % code)
    return 1


def _show_warning(message, category, filename, lineno, file=None, line=None):
    sys.stderr.write(warnings.formatwarning(message, category, filename, lineno, line))


def _in_process(script, args, cwd, input):
    """`python script args` without a new process: a fresh module from the script and fresh modules
    of the engine package beside it (no state kept from an earlier call), its own standard input
    (empty unless given), standard output and error captured, argv, working folder, environment,
    warning filters and sys.dont_write_bytecode as a new process has them and all put back
    afterwards, and the exit status `sys.exit(main())` would leave, a traceback on standard error
    and status 1 for an uncaught exception."""
    name = "_under_test_" + os.path.splitext(os.path.basename(script))[0]
    module = types.ModuleType(name)
    module.__file__ = script
    module.__builtins__ = builtins
    out, err = io.StringIO(), io.StringIO()
    saved = (
        sys.stdin,
        sys.stdout,
        sys.stderr,
        sys.argv,
        os.getcwd(),
        dict(os.environ),
        sys.modules.get(name),
        sys.dont_write_bytecode,
    )
    sys.modules[name] = module
    package = _fresh_package(script)
    try:
        sys.stdin = io.StringIO(input or "", newline="")
        sys.stdout, sys.stderr = out, err
        sys.argv = [script, *args]
        if cwd is not None:
            os.chdir(cwd)
        with warnings.catch_warnings():
            # the filters of a fresh interpreter (no -W, no PYTHONWARNINGS), printed to its stderr
            warnings.resetwarnings()
            for category in (
                DeprecationWarning,
                PendingDeprecationWarning,
                ImportWarning,
                ResourceWarning,
            ):
                warnings.simplefilter("ignore", category)
            warnings.filterwarnings("default", category=DeprecationWarning, module=name)
            warnings.showwarning = _show_warning
            try:
                exec(_code(script), module.__dict__)
                if hasattr(module, "run_engine"):  # sim/simulate.py: its engine calls too
                    module.run_engine = run_script
                code = module.main(list(args))
            except SystemExit as e:
                code = e.code
            except Exception:  # noqa: BLE001 - as the interpreter reports it
                traceback.print_exc()
                code = 1
            status = _exit_status(code, err)
    finally:
        _restore_package(package)
        sys.dont_write_bytecode = saved[7]
        sys.stdin, sys.stdout, sys.stderr, sys.argv = saved[:4]
        os.chdir(saved[4])
        if dict(os.environ) != saved[5]:
            os.environ.clear()
            os.environ.update(saved[5])
        if saved[6] is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = saved[6]
    return subprocess.CompletedProcess(
        [sys.executable, script, *args],
        status,
        _newlines(out.getvalue()),
        _newlines(err.getvalue()),
    )


def run_script(script, args, cwd=None, input=None, process=None, env=None):
    """Run a Python script with these arguments; returns a subprocess.CompletedProcess (returncode,
    stdout, stderr). In this process unless CME_TEST_SUBPROCESS=1 or `process=True` (or an `env`,
    which only a process can have)."""
    args = [str(a) for a in args]
    if process or env is not None or (process is None and SUBPROCESS):
        return subprocess.run(
            [sys.executable, script, *args],
            capture_output=True,
            text=True,
            cwd=cwd,
            input=input,
            env=env,
        )
    return _in_process(script, args, cwd, input)


ROUND = {
    "log_id": "S0001",
    "case_format": "unfolding",
    "title": "t",
    "summary": "s",
    "tags": ["x"],
    "items": [
        {
            "type": "case",
            "topic": "GEN-11",
            "mastery": 2,
            "confidence": "sure",
            "coding": {"art": {"DG": 1}, "idea": {"I": 2, "D": 1, "E": 1, "A": 0}, "errors": []},
        },
        {
            "type": "focused",
            "topic": "PULM-04",
            "mastery": 4,
            "confidence": "unsure",
            "aspect": "diagnosis",
            "stem_summary": "x",
            "coding": {"art": {"DDX": 2}, "errors": []},
        },
        {
            "type": "mcq",
            "topic": "HEME-01",
            "mastery": 5,
            "correct": True,
            "confidence": "guess",
            "stem_summary": "x",
            "coding": {"errors": []},
        },
        {
            "type": "mcq",
            "topic": "NEURO-04",
            "mastery": 1,
            "correct": False,
            "confidence": "sure",
            "stem_summary": "x",
            "coding": {"errors": []},
        },
    ],
    "gaps": [{"topic": "GEN-11", "gap": "g", "source": "graded"}],
    "case": {"patient": "60M", "diagnosis": "d"},
}
REFLECTION = {
    "topic_comfort": {"GEN-11": 4, "HEME-01": 5},
    "performance": 3,
    "solid": "a",
    "gaps": "b",
}
SEALED_CASE = """KEY: Diagnosis: SECRET-DIAGNOSIS
<!-- present: case -->
A 60-year-old man with ...
<!-- /present -->
<!-- bank -->
CT abdomen: RESULT-TEXT
<!-- /bank -->
"""
SEALED_QUESTIONS = """KEY Q1: B
<!-- present: questions -->
Q1. stem ... A B C
<!-- /present -->
"""
ANSWERS = """<!-- answers: questions -->
Q1 B sure
<!-- /answers -->
<!-- answers: case -->
order CT
<!-- /answers -->
<!-- answers: final -->
treat
<!-- /answers -->
"""


# `init` gives a new learner a claims bank on their page, and rounds written claims first (#842:
# tests/test_bank_start.py); most tests are of rounds without either
NO_BANK = {"claims_first": False, "claims_bank": None}
# The mix these tests set up with (three MCQs and the case, 20-minute sessions): the suite was
# written around it. What a new learner gets by default is tested in tests/test_learner_settings.py.
MIX = {"mcqs": 3, "focused": 0, "case": True, "session_minutes": 20}


def base_spacing():
    """The engine's base spacing (the constants under every preset, and the default until issue
    #200: the 1-3-7-16-35-90 ladder, three days' rest, 12-round blocks at 60/25/15) named in full
    as a learner's own settings, which every preset leaves alone. For tests of mechanics written
    against those numbers; the presets themselves are tested in test_spacing_presets.py."""
    cme = load_engine()
    policy = cme.spacing_defaults()
    spacing = {}
    for name in cme.SPACING_SETTINGS:
        v = getattr(policy, name)
        spacing[name] = (
            list(v) if name == "intervals_days" else dict(v) if isinstance(v, tuple) else v
        )
    return {"spacing": spacing}


def on_base(st):
    """Ledger `st` with the base spacing (base_spacing) as its learner's own; returns it."""
    st["config"].update(copy.deepcopy(base_spacing()))
    return st


class Work:
    """A scratch work folder, with the learner's folder store read into store/ as a session has
    it, plus a helper that runs cme.py and parses its JSON output. `process=True`: every call is a
    real process even without CME_TEST_SUBPROCESS."""

    process = None

    def __init__(self, path):
        self.path = str(path)

    def p(self, *parts):
        return os.path.join(self.path, *parts)

    def store(self, *parts):
        """A file of the store copy (the store as the session read it)."""
        return self.p("store", *parts)

    def pub(self, *parts):
        """A file of the publish set."""
        return self.p("publish", *parts)

    @property
    def ledger(self):
        return self.store("data", "state.json")

    def write(self, name, content):
        os.makedirs(os.path.dirname(self.p(name)), exist_ok=True)
        with open(self.p(name), "w", encoding="utf-8") as fh:
            fh.write(content if isinstance(content, str) else json.dumps(content))
        return self.p(name)

    def read_json(self, *parts):
        with open(self.p(*parts), encoding="utf-8") as fh:
            return json.load(fh)

    def read_ledger(self):
        return self.read_json("store", "data", "state.json")

    def write_ledger(self, st):
        return self.write(os.path.join("store", "data", "state.json"), st)

    def run(self, *args, ok=True, input=None):
        r = run_script(CME, args, cwd=self.path, input=input, process=self.process)
        if ok:
            assert r.returncode == 0, r.stderr + r.stdout
        return r

    def run_json(self, *args):
        return json.loads(self.run(*args).stdout)

    def publish(self):
        """The publish set written into the folder store (store/) by the engine's folder adapter
        (`publish`): every file at its store path, in write order, after the check that the folder's
        ledger is the one this job read or last wrote. Returns the store paths written."""
        return self.run_json("publish", "--work", self.path, "--to", self.store())["written"]

    def forget_job(self):
        """A new session: nothing of the job is left in the work folder but the store copy."""
        for name in os.listdir(self.path):
            if name != "store":
                full = self.p(name)
                shutil.rmtree(full) if os.path.isdir(full) else os.remove(full)

    def init(self, today="2026-11-01", config=None, profile=None, mix=MIX):
        """Set up a new learner, without a claims bank of their own unless `config` names one
        (NO_BANK), and publish the first ledger into the store copy; returns the
        ledger's path there. The round mix is MIX unless `config` says otherwise (`mix=None`:
        the engine's own default for a new learner)."""
        self.run(
            "--today",
            today,
            "init",
            "--work",
            self.path,
            "--blueprint",
            BLUEPRINT,
            "--config",
            json.dumps(dict(NO_BANK, **dict(mix or {}, **(config or {})))),
            "--profile",
            json.dumps(profile or {}),
        )
        self.publish()
        self.forget_job()
        return self.ledger

    def open(self, *extra, today=None):
        return self.run_json(
            *(("--today", today) if today else ()),
            "open",
            "--work",
            self.path,
            "--store",
            self.store(),
            *extra,
        )

    def start(self, today, *extra):
        return self.run_json(
            "--today", today, "start", "--work", self.path, "--store", self.store(), *extra
        )

    def save_round(self, today, rnd=None):
        if not os.path.exists(self.p("work.json")):
            self.open(today=today)
        self.write("round.json", rnd or ROUND)
        self.write("sealed_case.md", SEALED_CASE)
        self.write("sealed_questions.md", SEALED_QUESTIONS)
        self.write("answers.md", ANSWERS)
        self.write("feedback.md", "Feedback text")
        return self.run_json("--today", today, "save", "--work", self.path)

    def close_round(self, today, reflection=None):
        self.write("reflection.json", reflection or REFLECTION)
        self.write("B.md", "Reflection verbatim")
        return self.run_json("--today", today, "close", "--work", self.path)


@pytest.fixture
def work(tmp_path):
    return Work(tmp_path)
