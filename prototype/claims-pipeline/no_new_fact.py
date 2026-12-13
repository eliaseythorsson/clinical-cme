#!/usr/bin/env python3
"""PROTOTYPE, throwaway. The "no new fact" check: every number in an item's Key, Teaching and
Cards must be held by a claim the same sentence cites, and every factual sentence must cite one.

    python3 no_new_fact.py FOLDER [FOLDER ...]
"""

import json
import os
import re
import sys

NUM = re.compile(r"(?<![A-Za-z])\d+(?:[.,]\d+)?")
CITE = re.compile(r"\[(c\d+(?:\s*,\s*c\d+)*)\]")
SECTIONS = ("Key", "Teaching", "Cards")


def numbers(text):
    return {n.replace(",", ".").rstrip("0").rstrip(".") if "." in n.replace(",", ".") else n
            for n in NUM.findall(text)}


def sentences(md):
    section = None
    for line in md.splitlines():
        h = re.match(r"##\s+(\w+)", line)
        if h:
            section = h.group(1)
            continue
        if section in SECTIONS and line.strip() and not line.startswith("#"):
            # a sentence ends at its citation or at a full stop followed by a space
            for s in re.split(r"(?<=\])\s+|(?<=[.?!])\s+(?=[A-Z{])", line.strip()):
                if s.strip():
                    yield section, s.strip()


def check(folder):
    claims = {}
    with open(os.path.join(folder, "claims.jsonl")) as f:
        for line in f:
            if line.strip():
                c = json.loads(line)
                claims[c["id"]] = c
    md = open(os.path.join(folder, "item.md")).read()
    uncited, loose, total = [], [], 0
    carry = None
    rows = list(sentences(md))
    # a sentence without its own citation is covered by the next citation on the same line
    for i, (section, s) in enumerate(rows):
        plain = re.sub(r"\{\{c\d+::(.*?)\}\}", r"\1", s)  # cloze blanks read as text
        plain = CITE.sub("", plain)
        nums = numbers(re.sub(r"https?://\S+", "", plain))
        if not nums:
            continue
        total += 1
        ids = [x.strip() for m in CITE.findall(s) for x in m.split(",")]
        if not ids:
            uncited.append((section, s))
            continue
        held = set()
        for cid in ids:
            c = claims.get(cid)
            if c:
                held |= numbers(c["statement"] + " " + c.get("source", ""))
        missing = sorted(nums - held)
        if missing:
            loose.append((section, missing, s))
    return len(claims), total, uncited, loose


for folder in sys.argv[1:]:
    n, total, uncited, loose = check(folder)
    print("==", os.path.basename(folder.rstrip("/")))
    print("claims: %d; sentences with a number: %d; without a citation: %d; with a number no "
          "cited claim holds: %d" % (n, total, len(uncited), len(loose)))
    for section, s in uncited:
        print("  NO CITATION [%s] %s" % (section, s[:160]))
    for section, missing, s in loose:
        print("  NOT IN CLAIM %s [%s] %s" % (missing, section, s[:160]))
