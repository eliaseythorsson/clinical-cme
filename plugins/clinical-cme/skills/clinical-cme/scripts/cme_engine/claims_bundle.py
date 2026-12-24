# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The claims bank's bundle, all its claims and readings in one file (issue #801, ADR 0045)."""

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
CME_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cme.py")
# What a file may unpack to, so that one which is not ours cannot fill the memory. A bank of 150,000
# claims and their readings is about 85 MB (some 550 bytes a claim, 2026-12-23): three times that.
# A line is one claim, whose longest texts are bounded by the format; the longest is 0.9 KB.
CLAIMS_BUNDLE_MAX = 256 * 1024 * 1024
CLAIMS_BUNDLE_LINE_MAX = 64 * 1024
CLAIMS_BUNDLE_FETCH_MAX = 120  # seconds: 17 MB, the largest foreseen, at 150 KB a second


def claims_bundle_path(work):
    """Where the bank's bundle is saved in the work folder."""
    return os.path.join(os.path.abspath(work), CLAIMS_BANK_DIR, CLAIMS_BUNDLE_FILE)


def claims_bundle_line(work):
    """The shell line that fetches the bundle: into a file beside it, moved over it once whole,
    so that a fetch that fails leaves an earlier copy (or none) and is no error; then the line
    that builds its index, so that the first search finds it built."""
    save = claims_bundle_path(work)
    part = save + ".part"
    return (
        "{ curl -fsSL --max-time %d --create-dirs -o %s %s && mv %s %s "
        "&& python3 %s claims-search --work %s --index > /dev/null; } || rm -f %s"
        % (
            (CLAIMS_BUNDLE_FETCH_MAX,)
            + tuple(
                shlex.quote(x)
                for x in (part, CLAIMS_BUNDLE_URL, part, save, CME_PATH)
                + (os.path.abspath(work), part)
            )
        )
    )


def bundle_row(line):
    """The object of one line of a bundle; ValueError when it is not JSON, or is nested deeper
    than this Python reads."""
    try:
        return json.loads(line)
    except (ValueError, RecursionError):
        raise ValueError("a line of it cannot be read") from None


def bundle_header(path):
    """The header of a bundle; ValueError, with the reason, for a file that is not one."""
    try:
        with gzip.open(path, "rb") as fh:
            first = fh.readline(CLAIMS_BUNDLE_LINE_MAX)
    except (OSError, EOFError, zlib.error) as e:
        raise ValueError("it cannot be unpacked (%s)" % e) from None
    try:
        header = bundle_row(first)
    except ValueError:
        header = None
    if not isinstance(header, dict) or header.get("kind") != "claims_bundle":
        raise ValueError("it is not a claims bundle")
    if header.get("v") != CLAIMS_BUNDLE_VERSION:
        raise ValueError("it is in a newer form than this plugin reads: update the plugin")
    return header


def bundle_lines(path):
    """(header, the claims' lines, the readings' lines) of a bundle, as bytes; ValueError, with the
    reason, for a file that is not one or did not come whole."""
    header, digest, lines, size = bundle_header(path), hashlib.sha256(), [], 0
    try:
        with gzip.open(path, "rb") as fh:
            fh.readline(CLAIMS_BUNDLE_LINE_MAX)
            while True:
                line = fh.readline(CLAIMS_BUNDLE_LINE_MAX + 1)
                if not line:
                    break
                size += len(line)
                if len(line) > CLAIMS_BUNDLE_LINE_MAX:
                    raise ValueError("a line of it is over %d bytes" % CLAIMS_BUNDLE_LINE_MAX)
                if size > CLAIMS_BUNDLE_MAX:
                    raise ValueError("it unpacks to more than %d bytes" % CLAIMS_BUNDLE_MAX)
                digest.update(line)
                lines.append(line)
    except (OSError, EOFError, zlib.error) as e:
        raise ValueError("it cannot be unpacked (%s)" % e) from None
    if header.get("sha256") != digest.hexdigest():
        raise ValueError("it is not whole: its content is not the one its header names")
    n, m = header.get("claims"), header.get("readings")
    if not (isinstance(n, int) and isinstance(m, int) and n + m == len(lines)):
        raise ValueError("it does not hold as many claims and readings as its header says")
    return header, lines[:n], lines[n:]


def read_claims_bundle(path):
    """(header, claims, readings) of a bundle, all of them read; ValueError as `bundle_lines`."""
    header, claims, readings = bundle_lines(path)
    return header, [bundle_row(x) for x in claims], [bundle_row(x) for x in readings]
