# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The learner's own claims bank as a whole: exported, or moved from the page to GitHub (ADR 0044); and the
links in it, listed and taken back (#942)."""

import hashlib
import json
import os
import zipfile

from .bank_merge import BANK_OUT_LINKS, bank_rel_known
from .bank_own import (
    BANK_EMPTY,
    BANK_INDEX,
    BANK_INDEX_KIND,
    BANK_LINKS_DOC,
    BANK_LINKS_PART,
    BANK_OK,
    BANK_UNREADABLE,
    BANK_WHOLE,
    BANK_WHOLE_DIR,
    bank_ask_whole,
    bank_bring_parts,
    bank_folder,
    bank_json,
    bank_page_parts,
    bank_part_doc,
    bank_part_path,
    bank_place_asked,
    bank_rel_part,
    bank_script,
    bank_send,
    bank_waiting,
    links_leave,
)
from .bank_place import (
    BANK_GITHUB,
    BANK_PAGE,
    BANK_PAGE_KEY,
    Place,
    bank_place_value,
    bank_status,
    own_bank,
)
from .claims_format import (
    BANK_FOLDER,
    BANK_LINKS,
    BANK_READINGS_FOLDER,
    CLAIM_LINK_FIELDS,
    CLAIM_LINK_OPTIONAL,
    claim_link_limited,
)
from .claims_links import links_newest, links_of
from .constants import SKILL_VERSION
from .store import NEUTRAL, commit
from .utilities import WORK_FILE, die, iso, now_ts, save_json, today_from
from .work import current_ledger, job

# ---------------------------------------------------------------- the claims bank as a whole (ADR 0044)
#
# `bank --bring` says what to bring; what came lies in W/claims_bank/whole/ under the bank's own paths,
# whatever the place. `--export` packs it. `--copy-to` hands over the line that copies it into a
# private repository and compares the two (bank_repo.py copy, which notes in BANK_COPIED what it
# compared); `--switch` changes the setting only when that note is of this very bank: the files'
# digest, and the page's index as the ledger has it. The copy on the page stays, marked with where it
# went, until `--drop-page`: that empties the only other copy, so it first has the repository brought
# anew, and goes on only when each part of the page's bank has as many claims there.
# Rounds played meanwhile are safe: what they add is listed in the
# ledger, not in the page's files, and goes to the repository after the switch. The bank's links (#942)
# are one of its files: they go along, and the page's copy stays while the repository has fewer.

BANK_COPYING = "copying.json"  # there: the page's index as the ledger had it when it was copied
BANK_COPIED = "copied.json"  # in W/claims_bank/: {"repo", "same", "digest", "claims", "readings"}
BANK_DROPPING = "bank_dropping"  # work.json: this job had the repository brought for `--drop-page`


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


def bank_ids(files):
    """What a bank's files hold, one entry a line: a claim or a finding by its id, a reading or a
    disputed claim by its claim and round, a line that is none of these by its text."""
    out = set()
    for rel, text in files.items():
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                row = None
            row = row if isinstance(row, dict) else {}
            key = [row.get("id")] if row.get("id") else [row.get("claim"), row.get("round")]
            if line.strip():
                out.add((rel, json.dumps(key) if all(key) else line))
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
        reach = bank_json(bank_folder(work, BANK_WHOLE)) or {}
        if reach.get("repo") == place.repo and reach.get("state") == BANK_UNREADABLE:
            die("the bank in %s cannot be read whole: %s" % (place.repo, reach.get("why")))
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
    out = {rel: text for files in held.values() for rel, text in files.items() if text}
    odd = sum(1 for rel in out if not bank_rel_known(rel))
    if odd:  # a name becomes a path: never one the bank's own files do not have
        die(
            "%d file(s) of the bank on the page have names that a bank's files do not have: written by "
            "a newer plugin (update this one), or damaged. Nothing was written" % odd
        )
    return out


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
    """The page's copy of a bank that has been moved: its files emptied (a publish takes no file away),
    once the repository, brought anew by this job, is seen to hold what the copy does."""
    place = _place(st)
    known = st.get(BANK_PAGE_KEY) or {}
    if place.kind != BANK_GITHUB or (known.get("moved") or {}).get("to") != place.repo:
        die("no copy to drop: the page's bank has not been moved to the repository in use")
    if not info.get(BANK_DROPPING) or not bank_json(bank_folder(work, BANK_WHOLE)):
        ask = bank_ask_whole(work, info, st, place)
        info[BANK_DROPPING] = True
        save_json(info, os.path.join(work, WORK_FILE))
        then = "bank --work %s --drop-page" % work
        note = (
            "nothing has been emptied yet: run `run` in the shell, which looks whether the repository "
            "still holds the bank, then `%s` again" % then
        )
        return print(json.dumps(dict({"ok": True, "emptied": 0}, **ask, then=then, note=note)))
    info.pop(BANK_DROPPING)
    save_json(info, os.path.join(work, WORK_FILE))  # refused: the next try looks again
    there, links = {}, 0
    for rel, text in _bank_whole(work, info, st, place).items():
        if rel == BANK_LINKS:
            links = sum(1 for x in text.splitlines() if x.strip())
        if rel.startswith(BANK_FOLDER + "/"):
            part = bank_rel_part(rel)
            there[part] = there.get(part, 0) + bank_counts({rel: text})["claims"]
    short = sum(
        max(0, ((x or {}).get("claims") or 0) - there.get(p, 0))
        for p, x in (known.get("parts") or {}).items()
    )
    aside = (bank_json(bank_folder(work, BANK_WHOLE)) or {}).get("aside") or 0
    if short > aside:  # what the repository's owner set aside there is not missing
        die(
            "%s lacks %d claim(s) that the page's copy holds: the copy stays. Nothing was changed"
            % (place.repo, short - aside)
        )
    if ((known.get("parts") or {}).get(BANK_LINKS_PART) or {}).get("links", 0) > links:
        die(
            "%s lacks links between claims that the page's copy holds: the copy stays. Nothing was "
            "changed" % place.repo
        )
    parts = sorted(known.get("parts") or {})
    files = [(bank_part_path(p), bank_part_doc(p, {})) for p in parts]
    files.append((BANK_INDEX, {"kind": BANK_INDEX_KIND, "v": 1, "parts": {}}))
    st[BANK_PAGE_KEY] = {"parts": {}}
    commit(work, info, {"ok": True, "emptied": len(parts)}, st, today, NEUTRAL, files=files)


# ---- the links in it (#942)
#
# `bank --links` lists what disputes have taught the bank, and `--unlink` takes one back, wherever the bank
# lies: the link is marked `undone` by a document like a round's, merged as those are. It stays in the bank so
# marked, and the same link, made again by a later round or still on its way, does not count.


BANK_UNLINK_DOC = "un"  # before a link's id: the document that takes it back
BANK_NEXT_ROUND = "the next round's preparation files it"


def _links_text(work, info, st, place):
    """The text of the bank's links, or None when this session has not brought it."""
    if place.kind == BANK_GITHUB:
        reach = bank_json(bank_folder(work, BANK_WHOLE)) or {}
        if reach.get("repo") != place.repo or reach.get("state") not in (BANK_OK, BANK_EMPTY):
            return None
        return bank_whole_files(work).get(BANK_LINKS, "")
    parts, _ = bank_page_parts(work, info, st)
    if parts is None or BANK_LINKS_PART not in parts:
        return None if parts is None else ""
    held = bank_bring_parts(work, info, [BANK_LINKS_PART])
    return held[BANK_LINKS_PART].get(BANK_LINKS, "") if held else None


def _statements(work, ids):
    """{id: what the claim says} of those of `ids` in what was brought of the whole bank."""
    out = {}
    for rel, text in bank_whole_files(work).items():
        for line in text.splitlines() if rel.startswith(BANK_FOLDER + "/") else ():
            if any('"%s"' % x in line for x in ids):
                row = json.loads(line)
                out.update({row["id"]: row.get("statement")} if row.get("id") in ids else {})
    return out


def _links(work, info, st, today, unlink):
    place = _place(st)
    text = _links_text(work, info, st, place)
    then = "bank --work %s %s" % (work, "--unlink " + unlink if unlink else "--links")
    if text is None:
        ask = bank_ask_whole(work, info, st, place)
        save_json(info, os.path.join(work, WORK_FILE))
        if place.kind == BANK_PAGE:  # of a page's bank one file is enough
            only = bank_part_path(BANK_LINKS_PART)
            ask["read"] = [f for f in ask["read"] if f["path"] in (only, BANK_INDEX)]
        note = "bring what `read` or `run` names, then `%s` again" % then
        return print(json.dumps(dict({"ok": True, "links": None}, **ask, then=then, note=note)))
    links = links_newest(links_of(text))
    if not unlink:
        ids = {x["claim"] for x in links} | {claim_link_limited(x) for x in links} - {None}
        says = _statements(work, ids) if links else {}
        keys = [k for k in CLAIM_LINK_FIELDS + CLAIM_LINK_OPTIONAL if k != "words"]
        rows = [{k: x[k] for k in keys if k in x} for x in links]
        for row, x in zip(rows, links):
            pair = {"claim": says.get(x["claim"]), "limits": says.get(claim_link_limited(x))}
            row.update({"says": {k: v for k, v in pair.items() if v}} if any(pair.values()) else {})
        out = {"ok": True, "links": rows}
        listed = bank_waiting(work, st)
        for row in rows:
            if BANK_UNLINK_DOC + row["id"] in listed:
                row["undone"] = "on its way: %s" % BANK_NEXT_ROUND
        waiting = sum(x.startswith(BANK_LINKS_DOC) for x in listed)
        if waiting:
            out["waiting"] = "of %d more round(s): %s" % (waiting, BANK_NEXT_ROUND)
        return print(json.dumps(out, ensure_ascii=False))
    link = next((x for x in links if x["id"] == unlink), None)
    if link is None or link.get("undone"):
        die(
            "--unlink: %s; `bank --links` lists them"
            % ("it has been taken back already" if link else "the bank has no link %s" % unlink)
        )
    doc = {"id": BANK_UNLINK_DOC + unlink, "created": now_ts(), "engine": SKILL_VERSION}
    left = links_leave(st, dict(doc, **{BANK_OUT_LINKS: [dict(link, undone=iso(today))]}))

    def then_send(ref, _):
        bank = bank_send(work, info, st)
        return dict(ref, **({"bank": bank} if bank else {}))

    said = {"ok": True, "unlinked": unlink}
    commit(work, info, said, st, today, NEUTRAL, files=[left], then=then_send)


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
    if args.links or args.unlink:
        return _links(work, info, st, today, args.unlink)
    place = _place(st)
    out = {"ok": True, "claims_bank": bank_status(st)}
    if args.bring:
        out.update(bank_ask_whole(work, info, st, place))
        save_json(info, os.path.join(work, WORK_FILE))
    print(json.dumps(out, ensure_ascii=False))
