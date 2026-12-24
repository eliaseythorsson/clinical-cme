# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The learner's own claims bank as a whole: exported, or moved from the page to GitHub (ADR 0044)."""

import hashlib
import json
import os
import zipfile

from .bank_own import (
    BANK_EMPTY,
    BANK_INDEX,
    BANK_INDEX_KIND,
    BANK_OK,
    BANK_PAGE_KEY,
    BANK_WHOLE_DIR,
    bank_ask_whole,
    bank_bring_parts,
    bank_folder,
    bank_json,
    bank_page_parts,
    bank_part_doc,
    bank_part_path,
    bank_place_asked,
    bank_script,
    bank_status,
)
from .bank_place import BANK_GITHUB, BANK_PAGE, Place, bank_place_value, own_bank
from .claims_format import BANK_FOLDER, BANK_READINGS_FOLDER
from .store import NEUTRAL, commit
from .utilities import WORK_FILE, die, iso, save_json, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- the claims bank as a whole (ADR 0044)
#
# `bank --bring` says what to bring; what came lies in W/claims_bank/whole/ under the bank's own paths,
# whatever the place. `--export` packs it. `--copy-to` hands over the line that copies it into a
# private repository and compares the two (bank_repo.py copy, which notes in BANK_COPIED what it
# compared); `--switch` changes the setting only when that note is of this very bank: the files'
# digest, and the page's index as the ledger has it. The copy on the page stays, marked with where it
# went, until `--drop-page`. Rounds played meanwhile are safe: what they add is listed in the
# ledger, not in the page's files, and goes to the repository after the switch.

BANK_COPYING = "copying.json"  # there: the page's index as the ledger had it when it was copied
BANK_COPIED = "copied.json"  # in W/claims_bank/: {"repo", "same", "digest", "claims", "readings"}


def bank_digest(files):
    """One checksum of a bank's files, {path in the bank: text}."""
    text = json.dumps(sorted(files.items()), ensure_ascii=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("ascii")).hexdigest()


def bank_counts(files):
    out = {"claims": 0, "readings": 0}
    for rel, text in files.items():
        for kind, folder in (("claims", BANK_FOLDER), ("readings", BANK_READINGS_FOLDER)):
            if rel.startswith(folder + "/"):
                out[kind] += sum(1 for x in text.splitlines() if x.strip())
    return out


def bank_whole_files(work):
    """{path in the bank: text} of W/claims_bank/whole/."""
    top, out = bank_folder(work, BANK_WHOLE_DIR), {}
    for folder, _, names in os.walk(top):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8", newline="") as fh:
                out[os.path.relpath(path, top).replace(os.sep, "/")] = fh.read()
    return out


def bank_lay_whole(work, files):
    for rel, text in files.items():
        path = bank_folder(work, BANK_WHOLE_DIR, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)


def _bank_whole(work, info, st, place):
    """The whole bank as this session has it. Stops when a part of it did not come."""
    if place.kind == BANK_GITHUB:
        reach = bank_json(bank_folder(work, "whole.json")) or {}
        if reach.get("repo") != place.repo or reach.get("state") not in (BANK_OK, BANK_EMPTY):
            die("the bank has not been brought: `bank --work %s --bring` first" % work)
        return bank_whole_files(work)
    parts, said = bank_page_parts(work, info, st)
    if parts is None or not said:
        die(
            "the ledger does not say what the bank on the page holds: a preparation reads that first "
            "(`turn --prepare`)"
        )
    held = bank_bring_parts(work, info, parts)
    missing = [p for p in parts if p not in held]
    if missing:
        die(
            "%s of the bank's %d files on the page did not come: `bank --work %s --bring`, and bring "
            "every file it names" % (len(missing), len(parts), work)
        )
    return {rel: text for files in held.values() for rel, text in files.items() if text}


def _place(st, page=False):
    place = own_bank(st)
    if place is None:
        die("the learner has named no claims bank of their own (claims_bank.md)")
    if page and place.kind != BANK_PAGE:
        die("the claims bank is not on the page: it lies in %s" % place.repo)
    return place


def _export(work, info, st, path):
    place = _place(st)
    files = _bank_whole(work, info, st, place)
    path = os.path.abspath(os.path.expanduser(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as pack:
        for rel in sorted(files):
            pack.writestr(rel, files[rel].encode("utf-8"))
    out = dict({"ok": True, "file": path, "bytes": os.path.getsize(path)}, **bank_counts(files))
    waiting = bank_status(st)["waiting"]
    if waiting:
        out["note"] = "%d round(s) have written claims that are not in the bank yet" % waiting
    print(json.dumps(out))


def _copy_to(work, info, st, repo):
    place = _place(st, page=True)
    repo = bank_place_value(repo)
    if repo in (None, BANK_PAGE):
        die("--copy-to: the private GitHub repository, OWNER/NAME")
    bank_place_asked(work, None, repo)
    files = _bank_whole(work, info, st, place)
    for rel in bank_whole_files(work):  # an earlier export's or move's
        if rel not in files:
            os.remove(bank_folder(work, BANK_WHOLE_DIR, *rel.split("/")))
    bank_lay_whole(work, files)
    if os.path.isfile(bank_folder(work, BANK_COPIED)):
        os.remove(bank_folder(work, BANK_COPIED))
    save_json(st.get(BANK_PAGE_KEY), bank_folder(work, BANK_COPYING))
    then = "bank --work %s --switch %s" % (work, repo)
    out = dict({"ok": True, "to": repo}, **bank_counts(files))
    out["run"] = bank_script("copy", Place(BANK_GITHUB, repo), "--work", os.path.abspath(work))
    out["then"] = then
    out["note"] = (
        "run `run` in the shell: it copies the bank and compares the two. Only when it prints "
        "`same` true: `%s`" % then
    )
    print(json.dumps(out))


def _switch(work, info, st, repo, today):
    place = _place(st, page=True)
    repo = bank_place_value(repo)
    files = _bank_whole(work, info, st, place)
    said = bank_json(bank_folder(work, BANK_COPIED)) or {}
    if not (
        # another device may have added a round to the page's files since they were read
        (st.get(BANK_PAGE_KEY) or {}) == bank_json(bank_folder(work, BANK_COPYING))
        and said.get("repo") == repo
        and said.get("same") is True
        and said.get("digest") == bank_digest(files)
    ):
        die(
            "the copy in %s has not been compared with the bank as it is now: `bank --work %s "
            "--copy-to %s`, and its `run`. Nothing was changed" % (repo, work, repo)
        )
    st["config"]["claims_bank"] = repo
    st[BANK_PAGE_KEY] = dict(st.get(BANK_PAGE_KEY) or {}, moved={"to": repo, "date": iso(today)})

    def out():
        return dict(
            {"ok": True, "claims_bank": bank_status(st), "page_copy": "kept"}, **bank_counts(files)
        )

    commit(work, info, out, st, today, NEUTRAL)


def _drop_page(work, info, st, today):
    """The page's copy of a bank that has been moved: its files emptied (a publish takes no file away)."""
    place = _place(st)
    known = st.get(BANK_PAGE_KEY) or {}
    if place.kind != BANK_GITHUB or (known.get("moved") or {}).get("to") != place.repo:
        die("no copy to drop: the page's bank has not been moved to the repository in use")
    parts = sorted(known.get("parts") or {})
    files = [(bank_part_path(p), bank_part_doc(p, {})) for p in parts]
    files.append((BANK_INDEX, {"kind": BANK_INDEX_KIND, "v": 1, "parts": {}}))
    st[BANK_PAGE_KEY] = {"parts": {}}
    commit(work, info, {"ok": True, "emptied": len(parts)}, st, today, NEUTRAL, files=files)


def cmd_bank(args):
    """The learner's own claims bank as a whole (the comment above); with no option, its state."""
    work, info = job(args)
    st, _ = current_ledger(work, info)
    today = today_from(args)
    if args.export:
        return _export(work, info, st, args.export)
    if args.copy_to:
        return _copy_to(work, info, st, args.copy_to)
    if args.switch:
        return _switch(work, info, st, args.switch, today)
    if args.drop_page:
        return _drop_page(work, info, st, today)
    place = _place(st)
    out = {"ok": True, "claims_bank": bank_status(st)}
    if args.bring:
        out.update(bank_ask_whole(work, info, st, place))
        save_json(info, os.path.join(work, WORK_FILE))
    print(json.dumps(out, ensure_ascii=False))
