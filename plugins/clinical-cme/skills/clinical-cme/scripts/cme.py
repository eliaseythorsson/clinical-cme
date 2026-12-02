#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""clinical-cme's state engine, as the assistant runs it: `python3 <skill>/scripts/cme.py <command>`.

The engine is the package beside this file, cme_engine/ (its __init__.py says what it does and
maps its modules; ADR 0024); this file only calls its main. Like the single file it replaced, it
writes nothing into the skill: no bytecode caches.
"""

import os
import sys

sys.dont_write_bytecode = True  # before the import: no __pycache__ beside the engine
if sys.flags.isolated or getattr(sys.flags, "safe_path", False):
    # run with -I, -P or PYTHONSAFEPATH, Python leaves this file's folder off sys.path, where the
    # package is; the single file needed nothing from there
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cme_engine.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
