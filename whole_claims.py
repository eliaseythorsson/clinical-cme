#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The whole-guideline pass (owner, 2026-12-23): every guideline of the owner's library read cover
to cover, once, and every clinically useful fact written as a claim for his private claims bank,
each claim read against the text by a reviewer who did not write it, each dose, threshold or gated
figure by two who do not see each other. The procedure is in `docs/whole-guideline-pass.md`, the
agents' briefs in `docs/whole-pass/`. It replaces the point-by-point pass (`passage_claims.py`,
whose library, copy test and duplicate score it uses) as the way claims are written.

Nothing here ships with the plugin, and nothing it reads or writes is ever committed here: the
inputs hold guideline text and stay in a work folder outside every repository. What it prints holds
ids, tags, pages, figures and counts, never a guideline's wording, but for `check`, `verdicts` and
`mend`: they quote the caller's own words back, and the first two the words a line shares with the
guideline. `search` prints the guideline itself. Their output is never pasted outside the run
folder.

    python3 whole_claims.py COMMAND FOLDER ...        `--help` lists the commands

FOLDER is a batch, or for the commands of a whole run the run folder that holds the batches
(`whole_pass/layout.py`). The parts are in `whole_pass/`, one for each step, with the map in its
`__init__.py`; this file only gathers their commands. A run that copies the tool copies this file,
the folder `whole_pass/`, `passage_claims.py` and what that loads."""

import argparse
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
import whole_pass  # noqa: E402


def commands():
    """{command: (its arguments, its handler, a line of help)} of all the parts."""
    out = {}
    for name in whole_pass.MODULES:
        part = importlib.import_module("whole_pass." + name)
        for command, what in getattr(part, "COMMANDS", {}).items():
            if command in out:
                raise ValueError("two parts name the command %s" % command)
            out[command] = what
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    known = commands()
    for name, (arguments, _, line) in known.items():
        arguments(sub.add_parser(name, help=line, description=line))
    a = ap.parse_args(argv)
    return known[a.cmd][1](a)


if __name__ == "__main__":
    sys.exit(main())
