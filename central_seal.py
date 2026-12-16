#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The hand-over of the central checks' results from Part A to Part B (#505, #609, #613): the hash
of a results file (results_digest), `--seal` writing them, and `--results` reading them back
before anything is filed. Used by `maintain.py central-checks`."""

import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # the tools are no package; a test loads maintain.py by path
    sys.path.append(HERE)

from central_records import CENTRAL_FILE_RE  # noqa: E402
from maintain_engine import cme  # noqa: E402

# Part A's results reach Part B through a hand-over (#505): Part A seals them (`--seal DIR`: one
# hash a results file, in DIR/results.digest), and Part B's `--results` files a file only when its
# hash is the one sealed, so a line changed, added or dropped on the way is refused, not filed. The
# hash is over a canonical form anyone can recompute (results_digest); a run sealed nothing before
# #505, so its files are filed only with --unverified, which the output says.
DIGEST_FILE = "results.digest"
DIGEST_LINE_RE = re.compile(r"^([0-9a-f]{64})  (\S+)$")


def results_digest(name, data):
    """The SHA-256 (hex) of a results file in its canonical form: its file name (the base name),
    then each line the parser reads (a `Tag:` line, cme.TAG_LINE_RE), the bytes read as UTF-8 (a
    BOM at the start dropped; other bytes refused), CRLF and CR read as LF, each line without the
    white space around it, sorted by code point (the order of the lines files nothing: a file
    that names a tag twice is refused, refuse_twice), every
    line ending in LF, encoded as UTF-8. A remark or blank line of the checker's is not read and
    does not count; one character of a read line does."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        cme.die("%s is not UTF-8 text" % name)
    text = text[1:] if text.startswith("\ufeff") else text
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = sorted(m.group(0).strip() for m in cme.TAG_LINE_RE.finditer(text))
    canonical = "".join(x + "\n" for x in [os.path.basename(name)] + lines)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def tags_named_twice(text):
    """The tags a results text gives more than one result (sorted): the parser keeps a tag's last
    line and the hash sorts the lines, so with two the order would file one or the other and still
    match the seal (#609). Lines are told apart as results_digest does; a line the parser cannot
    read files nothing and does not count."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    seen = {}
    for m in cme.TAG_LINE_RE.finditer(text):
        for t in cme.parse_tag_results(m.group(0))[0]:
            seen[t] = seen.get(t, 0) + 1
    return sorted(t for t, n in seen.items() if n > 1)


def refuse_twice(name, text):
    """Dies when a results file names a tag twice (tags_named_twice): nothing sealed or filed."""
    twice = tags_named_twice(text)
    if twice:
        cme.die(
            "%s names a tag twice (%s): which line is filed would turn on their order, which the "
            "seal does not hold; the checker leaves one line a tag (nothing sealed or filed)"
            % (name, ", ".join(twice))
        )


def seal_central(args):
    """--seal DIR: the hash of each results file in DIR, written to DIR/results.digest as
    `<sha256>  <file name>` lines, sorted by name (#505)."""
    if not os.path.isdir(args.seal):
        cme.die("--seal names a folder of results files: %s" % args.seal)
    files = {}
    for name in sorted(os.listdir(args.seal)):
        m = CENTRAL_FILE_RE.match(name)
        if m and m.group(2) == "results":
            with open(os.path.join(args.seal, name), "rb") as fh:
                data = fh.read()
            lines = len(cme.TAG_LINE_RE.findall(data.decode("utf-8", "replace")))
            files[name] = {"sha256": results_digest(name, data), "lines": lines}
            refuse_twice(name, data.decode("utf-8"))
    path = os.path.join(args.seal, DIGEST_FILE)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join("%s  %s\n" % (v["sha256"], n) for n, v in files.items()))
    print(json.dumps({"ok": True, "digest": os.path.abspath(path), "files": files}))


def read_digest(path):
    """{file name: sha256} of a results.digest (a line of another form is refused)."""
    out = {}
    for line in cme.read_text(path).splitlines():
        if line.strip():
            m = DIGEST_LINE_RE.match(line.strip())
            if not m:
                cme.die("%s: not a line of a results digest: %r" % (path, line[:80]))
            out[m.group(2)] = m.group(1)
    return out


def verify_results(args):
    """{file name: sha256} of the results files named, each matching the hash Part A sealed; False
    with --unverified. Dies, before anything is filed, at the first file that does not match."""
    if args.unverified:
        return False
    out = {}
    for f in args.results:
        if not os.path.isfile(f):
            continue
        manifest = args.digest or os.path.join(os.path.dirname(f), DIGEST_FILE)
        name = os.path.basename(f)
        if not os.path.isfile(manifest):
            cme.die(
                "no %s for %s: Part A seals its results (central-checks --seal), and Part B keeps "
                "that file beside the results files (or names it with --digest). Results made before "
                "#505 have none: file them with --unverified only after comparing each line with "
                "the doc" % (DIGEST_FILE, name)
            )
        sealed = read_digest(manifest).get(name)
        if sealed is None:
            cme.die("%s is not sealed in %s: it was not among Part A's results" % (name, manifest))
        with open(f, "rb") as fh:
            got = results_digest(name, fh.read())
        if got != sealed:
            cme.die(
                "%s does not match the hash Part A sealed (%s): a line was changed, added or "
                "dropped after the check; recreate the file from Part A's own, never by editing it "
                "(nothing filed)" % (name, manifest)
            )
        out[name] = got
    return out
