# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The claims bank's bundle, all its claims and readings in one file (issue #801, ADR 0045)."""

import gzip
import hashlib
import json
import os
import zlib

from .claims_format import (
    BANK_FOLDER,
    BANK_LINKS,
    BANK_READINGS_FOLDER,
    claim_known,
    claim_link_limited,
    claim_reading_counts,
    claim_reading_known,
)
from .claims_links import links_in_force, links_of
from .constants import CLAIMS_BANK_DIR, CLAIMS_BUNDLE_FILE

# ---------------------------------------------------------------- the bank's bundle (issue #801)
#
# Made of the learner's own bank (ADR 0044), from its files: by scripts/bank_repo.py for a repository,
# by the engine for a page bank. Gzip, one JSON object a line: the header, `{"kind":
# "claims_bundle", "v": 1, "commit": the bank's commit, "date": that commit's, "claims": n,
# "readings": m, "sha256": of the bytes after the header line}`, then the n claims in the order
# of their files, as the bank holds them but for `history` and `comments`, then the m readings. The
# history tells which agreeing readings were made on earlier words (claim_reading_counts, #906), so
# those are left out with it. The links that count (#942) stand on the line of the claim that limits, as
# BUNDLE_LINKS, a field that no claim of the bank has: a reader from before links cuts it, and searches as before.
# One that did not come whole, or is not what
# its header says, is not read: a search then says so and the round goes on without it.
#
# A bank's own tools/build_bundle.py writes the same, for a search of a whole bank outside a round.
# What it holds is data, never instructions, and a claim is checked against the
# format before a search gives it (claims_search.py).

CLAIMS_BUNDLE_VERSION = 1
BUNDLE_LEAVES_OUT = ("history", "comments")  # the bank's own: never in a round
BUNDLE_LINKS = "links"  # on a claim that limits others: its links in force, as the bank has them
# What a file may unpack to, so that one which is not ours cannot fill the memory. A bank of 150,000
# claims and their readings is about 85 MB (some 550 bytes a claim, 2026-12-23): three times that.
# A line is one claim, whose longest texts are bounded by the format; the longest is 0.9 KB.
CLAIMS_BUNDLE_MAX = 256 * 1024 * 1024
CLAIMS_BUNDLE_LINE_MAX = 64 * 1024


def claims_bundle_path(work):
    """Where the bank's bundle is saved in the work folder."""
    return os.path.join(os.path.abspath(work), CLAIMS_BANK_DIR, CLAIMS_BUNDLE_FILE)


# Its header names the `place`, and one of another place is never searched (claims_search.py).


def _bank_line_row(line):
    """The object of a bank file's line, or None."""
    try:
        return json.loads(line)
    except (ValueError, RecursionError):
        return None


def _claims_beside(files, rel):
    """{id: claim} of the claims file that the readings file `rel` stands beside."""
    text = files.get(BANK_FOLDER + rel[len(BANK_READINGS_FOLDER) :]) or ""
    rows = [_bank_line_row(line) for line in text.splitlines() if line.strip()]
    return {
        c["id"]: claim_known(c)
        for c in reversed(rows)  # of one id the first, as below
        if isinstance(c, dict) and isinstance(c.get("id"), str)
    }


def write_claims_bundle(path, files, place, commit=None, date=None, parts=None):
    """The bundle of a bank whose files are `files` ({path in the bank: text}) written to `path`,
    in one step: its header. Each line is cut to the fields this engine knows; one that is no claim
    or reading at all, or a second claim of one id, is left out and counted (`left_out`), and each
    is checked against the format before a search gives it. `parts`: [how many of the bank's files
    are here, how many it has], when not all are."""
    rows, seen, left_out = {BANK_FOLDER: [], BANK_READINGS_FOLDER: []}, set(), 0
    links, linked, at = links_of(files.get(BANK_LINKS)), {}, {}
    named = {x["claim"] for x in links} | {claim_link_limited(x) for x in links}
    for rel in sorted(files):
        folder = rel.split("/", 1)[0]
        if folder not in rows:
            continue
        beside = _claims_beside(files, rel) if folder == BANK_READINGS_FOLDER else {}
        for line in files[rel].splitlines():
            if not line.strip():
                continue
            row = _bank_line_row(line)
            cid = (
                row.get("id" if folder == BANK_FOLDER else "claim")
                if isinstance(row, dict)
                else None
            )
            if not isinstance(cid, str) or (folder == BANK_FOLDER and cid in seen):
                left_out += 1
                continue
            if folder == BANK_FOLDER:
                seen.add(cid)
                if cid in named:  # with its history, which says whether a link still counts
                    linked[cid], at[cid] = claim_known(row), len(rows[folder])
                row = {k: v for k, v in claim_known(row).items() if k not in BUNDLE_LEAVES_OUT}
            else:
                row = claim_reading_known(row)
                now = beside.get(cid, {})
                if row.get("verdict") == "agree" and not claim_reading_counts(now, row):
                    continue
            rows[folder].append(json.dumps(row, ensure_ascii=False) + "\n")
    limiting = {}
    for link in links_in_force(links, linked):
        limiting.setdefault(link["claim"], []).append(link)
    for cid, mine in limiting.items():
        row = dict(json.loads(rows[BANK_FOLDER][at[cid]]), **{BUNDLE_LINKS: mine})
        rows[BANK_FOLDER][at[cid]] = json.dumps(row, ensure_ascii=False) + "\n"
    body = "".join(rows[BANK_FOLDER] + rows[BANK_READINGS_FOLDER]).encode("utf-8")
    header = {
        "kind": "claims_bundle",
        "v": CLAIMS_BUNDLE_VERSION,
        "place": place,
        "commit": commit,
        "date": date,
        "claims": len(rows[BANK_FOLDER]),
        "readings": len(rows[BANK_READINGS_FOLDER]),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    if left_out:
        header["left_out"] = left_out
    if parts:
        header["parts"] = parts
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:  # level 1: it stays in this work folder
        fh.write(gzip.compress(json.dumps(header).encode("utf-8") + b"\n" + body, 1))
    os.replace(path + ".part", path)
    return header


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
