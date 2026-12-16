#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The engine as maintain.py and the modules beside it use it (#134, #613): one load of the
plugin's package, by path, shared by them all, so that a refusal (cme.CmeError) raised in any of
them is the one maintain.py's main() reports."""

import importlib
import importlib.util
import os
import sys
import types

ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(
    ROOT, "plugins", "clinical-cme", "skills", "clinical-cme", "scripts", "cme_engine"
)  # the engine's package (ADR 0024)


def load_engine(folder=ENGINE):
    """The engine's names as one namespace (its main.namespace()), from a fresh load of the package
    on every call, under a name of its own; no bytecode is written beside it."""
    name = "cme_engine_for_maintain"
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(folder, "__init__.py"), submodule_search_locations=[folder]
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules[name] = package
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(package)
        main = importlib.import_module(name + ".main")
    finally:
        sys.dont_write_bytecode = keep
        for k in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
            del sys.modules[k]  # the namespace holds the modules; the next load starts afresh
    return types.SimpleNamespace(**main.namespace())


cme = load_engine()
