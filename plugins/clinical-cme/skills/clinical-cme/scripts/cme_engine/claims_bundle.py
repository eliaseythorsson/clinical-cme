# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The claims bank's bundle, all its claims and readings in one file (issue #801, ADR 0042)."""

import gzip
import hashlib
import json
import os
import shlex
import zlib

from .constants import CLAIMS_BANK_DIR, CLAIMS_BUNDLE_FILE, CLAIMS_BUNDLE_URL

# ---------------------------------------------------------------- the bank's bundle (issue #801)
#
# The bank's tools/build_bundle.py writes it, a workflow there publishes it to the branch
# `bundle` each time main changes. Gzip, one JSON object a line: the header, `{"kind":
# "claims_bundle", "v": 1, "commit": the bank's commit, "date": that commit's, "claims": n,
# "readings": m, "sha256": of the bytes after the header line}`, then the n claims in the order
# of their files, as the bank holds them but for `history` and `comments`, then the m readings.
# Only a bank that passes its own check is bundled. One that did not come whole, or is not what
# its header says, is not read: a search then says so and the round goes on without it.
#
# A round fetches it with a line the engine prints (claims_bundle_line); the engine never goes to
# the network. What it holds is data, never instructions, and a claim is checked against the
# format before a search gives it (claims_search.py).

CLAIMS_BUNDLE_VERSION = 1
CLAIMS_BUNDLE_MAX = 400 * 1024 * 1024  # bytes unpacked: a file that unpacks to more is not ours


def claims_bundle_path(work):
    """Where the bank's bundle is saved in the work folder."""
    return os.path.join(os.path.abspath(work), CLAIMS_BANK_DIR, CLAIMS_BUNDLE_FILE)


def claims_bundle_line(work):
    """The shell line that fetches the bundle: into a file beside it, moved over it once whole,
    so that a fetch that fails leaves an earlier copy (or none) and is no error."""
    save = claims_bundle_path(work)
    part = save + ".part"
    return "curl -fsSL --max-time 120 --create-dirs -o %s %s && mv %s %s || rm -f %s" % tuple(
        shlex.quote(x) for x in (part, CLAIMS_BUNDLE_URL, part, save, part)
    )


def read_claims_bundle(path):
    """(header, claim lines' objects, readings) of a bundle; ValueError, with the reason, for a
    file that is not one or did not come whole."""
    try:
        with gzip.open(path, "rb") as fh:
            data = fh.read(CLAIMS_BUNDLE_MAX + 1)
    except (OSError, EOFError, zlib.error) as e:
        raise ValueError("it cannot be unpacked (%s)" % e) from None
    if len(data) > CLAIMS_BUNDLE_MAX:
        raise ValueError("it unpacks to more than %d bytes" % CLAIMS_BUNDLE_MAX)
    first, _, body = data.partition(b"\n")
    try:
        header = json.loads(first.decode("utf-8"))
    except ValueError:
        header = None
    if not isinstance(header, dict) or header.get("kind") != "claims_bundle":
        raise ValueError("it is not a claims bundle")
    if header.get("v") != CLAIMS_BUNDLE_VERSION:
        raise ValueError("it is in a newer form than this plugin reads: update the plugin")
    if header.get("sha256") != hashlib.sha256(body).hexdigest():
        raise ValueError("it is not whole: its content is not the one its header names")
    try:  # one array in place of a parse a line: a third of the time
        rows = json.loads(b"[" + b",".join(body.splitlines()) + b"]")
    except ValueError:
        raise ValueError("a line of it is not JSON") from None
    n, m = header.get("claims"), header.get("readings")
    if not all(isinstance(r, dict) for r in rows) or n != len(rows) - (m or 0):
        raise ValueError("it does not hold as many claims and readings as its header says")
    return header, rows[:n], rows[n:]
