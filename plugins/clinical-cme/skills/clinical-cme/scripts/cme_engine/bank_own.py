# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""A round's reading of the learner's own claims bank, and what it leaves for it (ADR 0044)."""

import hashlib
import json
import os
import re
import shlex
import shutil

from .bank_merge import (
    BANK_CANDIDATES,
    BANK_DISPUTED,
    BANK_OUT_KIND,
    BANK_OUT_LINKS,
    BANK_REFUSED_SIGNATURES,
    BankFileRefused,
    bank_merge,
    bank_out_checksum,
    bank_out_problem,
    bank_out_subtopics,
    bank_rels,
)
from .bank_place import (
    BANK_GITHUB,
    BANK_LARGE_BYTES,
    BANK_OUT,
    BANK_PAGE,
    BANK_PAGE_KEY,
    BANK_PLACE_FILE,
    bank_listed,
    bank_part,
    bank_status,
    own_bank,
)
from .claims_bundle import bundle_lines, bundle_row, claims_bundle_path
from .claims_format import (
    BANK_FOLDER,
    BANK_LINKS,
    bank_path,
    bank_readings_path,
    bank_text_known,
    claim_subtopic,
    read_bank_file,
)
from .claims_links import link_met, links_beside, links_elsewhere, links_of
from .claims_signing import (
    IN_USE_HELD,
    SIGNING_JOB,
    in_use_unsound,
    signatures_to_carry,
    signing_note_refused,
)
from .constants import CLAIMS_BANK_DIR, CLAIMS_INDEX_FILE
from .signatures import (
    SIGNING_DOC,
    SIGNING_KEY,
    signing_doubted,
    signing_here,
    signing_settled,
    signing_texts,
)
from .utilities import CmeError, die, load_json, save_json
from .work import publish_json, store_file, store_kind

# ---------------------------------------------------------------- a round and the learner's own bank (ADR 0044)
#
# Reading, before a round is written: bank_fetch says what to bring (the parts of a page bank, by the
# tool that reads the page's files; the files of a repository, by scripts/bank_repo.py), and
# bank_read lays it out in W/claims_bank/ as the claims' files have always lain there, so that all
# that reads claims there needs to know nothing of the place.
#
# Adding, once a round has been played: `save` and `close` put the round's document (bank_merge.py)
# into the learner's store in the same publish as the ledger, which lists it (BANK_OUT, bank_leave).
# It is never lost, then: what is listed is still to be merged. For a repository the session runs
# scripts/bank_repo.py after the publish, and what that merged is taken off the list at the next
# write of the ledger (bank_settle). A page bank is merged by the next preparation, which has the
# parts at hand: bank_read merges, `finish-prepare` publishes the parts, the index and the shorter
# list together (bank_publish), pinned to the version of the page. When another device saved first,
# the publish is refused, the job begins again from a fresh read, and the parts brought from the old
# page or merged on them count for nothing (work.json, written anew, no longer says that they were
# asked for: BANK_ASKED): the documents are still listed, and the parts are asked for again.
#
# BANK_PAGE_KEY, in the ledger: what a page bank holds, {"parts": {part: {"claims", "bytes"}}}: which
# parts to ask for (reading a file the page lacks is an error) and how full it is. Beside it in the
# store is the same as a file (BANK_INDEX), asked for while the ledger does not say: a ledger made
# again must not take a bank that is there for an empty one. Not brought is not the same as not
# there: a new bank is begun only when the session has written BANK_NONE_KIND in its place, which
# it does when the store itself says that it has no such file.

BANK_PART_KIND = "claims_bank_part"
BANK_INDEX_KIND = "claims_bank_index"
BANK_FILED_KIND = "claims_filed"  # what is left of a document once it has been merged
BANK_NONE_KIND = "claims_bank_none"
BANK_INDEX = "data/bank/bank.json"  # no name another document of a flat store may have
BANK_OUT_DIR = "out"  # in W/claims_bank/: the documents a session is to merge into a repository
BANK_READ_DIR = "read"  # there: the files brought from the page, under any names
BANK_MERGED_DIR = "merged"  # there: the parts as merged, until `finish-prepare` publishes them
BANK_REACH = "reach.json"  # there: what bank_repo.py found, {"state", "repo"}
# there: what bank_repo.py merged, {"repo", "done": {id: checksum}, "refused": [id], "state"}
BANK_SENT = "sent.json"
BANK_LARGE = "bank_large"  # work.json: this job found the page bank large, for the first time
BANK_ASKED = "bank_asked"  # work.json: this job, on this read of the store, asked for the bank
BANK_STUCK = "bank_stuck"  # work.json: documents a damaged bank file has refused BANK_TRIES times
BANK_TRIES = 3
BANK_JOB = "bank_merged"  # work.json: {"ids", "parts"} merged by this job, not yet published
BANK_NOT_SIGNED = (
    "bank_not_signed"  # work.json: {entry id: why} of signatures the bank did not take
)
BANK_SCRIPT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bank_repo.py"
)
BANK_WHOLE_DIR = "whole"  # there: every file of the bank, for a move or an export (bank_move.py)
# there: what bank_repo.py brought of the whole bank, {"repo", "state", "aside": ids set aside}
BANK_WHOLE = "whole.json"
BANK_CALL_BYTES = 4194304  # the files one read call of the page's tool gives in all (ADR 0044)
BANK_CALL_FILES = 32
BANK_LINKS_DOC = "link-"  # how the id of a round's document of links begins (claims_disputes.py)
BANK_LINKS_PART = "links"  # the page's part that holds the bank's links (#942), and nothing else
BANK_OK, BANK_EMPTY = "ok", "empty"
BANK_UNREACHABLE, BANK_PUBLIC = "unreachable", "public"
BANK_UNREADABLE = "refused"  # of the whole bank: a file of it cannot be read
BANK_SAY = {  # the one line the learner gets of a bank that gave this round nothing
    BANK_EMPTY: "Your claims bank is still empty, so the round was written from the sources; what it "
    "checks goes into the bank once you have played it.",
    BANK_UNREACHABLE: "Your claims bank could not be reached, so the round was written from the "
    "sources without it.",
    BANK_PUBLIC: "The repository named as your claims bank is public, so nothing was read from it "
    "and nothing is sent to it: make it private on GitHub, or name another.",
}


def bank_part_path(part):
    return "data/bank/%s.json" % part


def bank_out_path(oid):
    return "data/claims/%s.out.json" % oid


def bank_folder(work, *names):
    return os.path.join(os.path.abspath(work), CLAIMS_BANK_DIR, *names)


def bank_local(work, rel):
    """Where the bank's file `rel` lies in the work folder: W/claims_bank/<DOMAIN>/… for claims."""
    parts = rel.split("/")
    return bank_folder(work, *(parts[1:] if parts[0] == BANK_FOLDER else parts))


def bank_json(path):
    try:
        doc = load_json(path) if path and os.path.isfile(path) else None
    except (CmeError, OSError):
        return None
    return doc if isinstance(doc, dict) else None


# ---- what a round leaves


def bank_leave(st, doc):
    """The round's document finished and listed in the ledger (in place): (its store path, it).
    Written again by a save or a close run again, it is listed once."""
    doc = dict(doc, kind=BANK_OUT_KIND)
    for k in ("claims", "readings", "findings", "disputed"):
        doc.setdefault(k, [])
    doc["checksum"] = bank_out_checksum(doc)
    parts = {bank_part(sid) for sid in bank_out_subtopics(doc)}
    if doc["findings"] or doc["disputed"]:
        parts.add(bank_part(BANK_CANDIDATES))
    if doc.get(BANK_OUT_LINKS):
        # with the claims they name: the preparation that merges them may be on one already
        parts |= {BANK_LINKS_PART, *(bank_part(sid) for sid in _links_lie(doc[BANK_OUT_LINKS]))}
    rows = [x for x in bank_listed(st) if x["id"] != doc["id"]]
    row = {"id": doc["id"], "sum": doc["checksum"], "parts": sorted(parts)}
    st[BANK_OUT] = rows + [row]
    signing_settled(st, signing_doubted(doc))  # no longer in use from this very write
    return bank_out_path(doc["id"]), doc


def _links_lie(links):
    return {sid for x in links for sid in link_met(x) | {claim_subtopic(x["point"])}}


def links_leave(st, doc):
    """The links of a round, `doc` {"id", "created", "engine", "links"}, as one more document for the
    learner's bank (in place): (its store path, it), None with nothing to leave. **A document of its own**: an
    engine from before links leaves it waiting, and what else the round left would wait with it. A close run
    again that has none empties the one its first run left; what is in the bank by then it names as `undone`
    (claims_disputes.py)."""
    if not doc["links"] and doc["id"] not in [x["id"] for x in bank_listed(st)]:
        return None
    return bank_leave(st, dict(doc, round=None))


def bank_sent(work, repo):
    """{id: checksum} of the documents that bank_repo.py merged into `repo` in this work folder. A
    save run again may write other lines under the same id: that is another document."""
    doc = bank_json(bank_folder(work, BANK_SENT)) or {}
    done = doc.get("done") if doc.get("repo") == repo else None
    return done if isinstance(done, dict) else {}


def _is_done(row, done):
    return row["id"] in done and done[row["id"]] == row.get("sum")


def _doc_of(row, *found):
    """The first of `found` that is the document a row of the ledger's list names, as listed."""
    want = (row["id"], row.get("sum"))
    for doc in found:
        if (doc or {}).get("kind") == BANK_OUT_KIND and (
            doc.get("id"),
            doc.get("checksum"),
        ) == want:
            return doc
    return None


def _filed(work, oid, today):
    """A merged document's place in the store: the bank holds what it said."""
    doc = {"kind": BANK_FILED_KIND, "id": oid, "date": today.isoformat()}
    publish_json(work, bank_out_path(oid), doc)


def bank_settle(work, st, today):
    """Take off the ledger's list (in place) what has been merged into the repository, and empty
    those documents in the store; whether there was any."""
    place, rows = own_bank(st), bank_listed(st)
    if not place or place.kind != BANK_GITHUB:
        return False
    done = bank_sent(work, place.repo)
    left = [x for x in rows if not _is_done(x, done)]
    if len(left) == len(rows):
        return False
    for x in rows:
        if _is_done(x, done):
            _filed(work, x["id"], today)
    signing_note_refused(st, (bank_json(bank_folder(work, BANK_SENT)) or {}).get("not_signed"))
    st[BANK_OUT] = left
    return True


def bank_waiting(work, st):
    """The ids of what is listed for the bank and not in it yet, as far as this session knows."""
    place = own_bank(st)
    done = bank_sent(work, place.repo) if place and place.kind == BANK_GITHUB else {}
    return [x["id"] for x in bank_listed(st) if not _is_done(x, done)]


def bank_script(verb, place, *args):
    return " ".join(
        ["python3", shlex.quote(BANK_SCRIPT), verb, "--repo", shlex.quote(place.repo)]
        + [shlex.quote(a) for a in args]
    )


def _owed(work, info, st):
    """What is listed and not merged: those this session holds put into W/claims_bank/out/, the
    others as what to read from the store ({"path", "save"})."""
    read = []
    folder = bank_folder(work, BANK_OUT_DIR)
    done = bank_sent(work, own_bank(st).repo)
    for row in bank_listed(st):
        if _is_done(row, done):
            continue
        rel = bank_out_path(row["id"])
        save = os.path.join(folder, row["id"] + ".json")
        doc = _doc_of(row, bank_json(store_file(work, info, rel)), bank_json(save))
        os.makedirs(folder, exist_ok=True)
        if doc is not None:
            save_json(doc, save)
        else:
            read.append({"path": rel, "save": save})
    return read


BANK_ACCESS = (
    "a private repository answers only a session it is attached to: where you have a tool for adding "
    "a repository (it may have to be loaded first), add %s, for writing, before you run it"
)


def bank_send(work, info, st):
    """After a publish of a save or a close: how the session merges what the ledger lists into the
    learner's repository, or None (a page bank: the next preparation merges it; nothing listed)."""
    place = own_bank(st)
    if not place or place.kind != BANK_GITHUB:
        return None
    read = _owed(work, info, st)
    if not bank_unsent(work, st):
        return None
    out = {
        "run": bank_script("add", place, "--work", os.path.abspath(work)),
        "how": "behind the scenes, once the files are published: run `run` in the shell; it merges "
        "the round's claims and readings into the learner's own claims bank, and prints counts. "
        "Say nothing of it. A failure needs nothing: they are kept in the store and sent at the "
        "next session. " + (BANK_ACCESS % place.repo).capitalize(),
    }
    if read:
        out["read"] = read
        out["how"] = (
            "first bring each file of `read` from the store into its `save`, unopened (one the store "
            "lacks: go on without it); then, " + out["how"]
        )
    return out


def bank_unsent(work, st):
    done = bank_sent(work, own_bank(st).repo)
    return [x["id"] for x in bank_listed(st) if not _is_done(x, done)]


def signatures_noted(work, info, st):
    """`claims --fetched`: what the learner signed on their own page since it was last carried is
    kept in `info` (the caller saves it) until the round is stashed; how many."""
    info.pop(SIGNING_JOB, None)
    new = signatures_to_carry(work, st)
    if not new:
        return 0
    info[SIGNING_JOB] = new
    return len(new["signatures"])


def signatures_leave(work, info, st, engine):
    """`finish-prepare` (#841): those signatures as one more document for the learner's bank, into
    the publish set and the ledger's list (in place), merged like a round's at the next chance.
    Whether the ledger changed."""
    new = info.get(SIGNING_JOB)
    if not own_bank(st) or not isinstance(new, dict) or not new.get("signatures"):
        return False
    state = dict(st.get(SIGNING_KEY) or {})
    oid = SIGNING_DOC + re.sub(r"[^0-9TZ]", "", new["read"])
    doc = {"id": oid, "created": new["read"], "round": None, "engine": engine}
    # run again in the same job: the row still says from when, else they would read as merged
    was = next((x for x in bank_listed(st) if x["id"] == oid), {"from": state.get("carried")})
    rel, doc = bank_leave(st, dict(doc, signatures=new["signatures"]))
    st[BANK_OUT][-1]["from"] = was.get("from")
    st[SIGNING_KEY] = dict(state, carried=new["read"])
    signing_settled(st, [s.get("claim") for s in new["signatures"]])
    publish_json(work, rel, doc)
    return True


def disputes_leave(work, info, st, engine, rows):
    """`finish-prepare` (#905): the disputes `rows` that no close filed (claims.disputes_unfiled) as one
    more document for the learner's bank. None while a document waits: it may be one of these. Whether
    the ledger changed."""
    if not own_bank(st) or not rows or bank_unmerged(work, info, st):
        return False
    oid = hashlib.sha256(json.dumps(rows, sort_keys=True).encode("ascii")).hexdigest()[:16]
    doc = {
        "id": "dispute-" + oid,
        "created": rows[0]["date"] + "T00:00:00Z",
        "round": None,
        "engine": engine,
    }
    publish_json(work, *bank_leave(st, dict(doc, disputed=rows)))
    return True


def bank_ask_whole(work, info, st, place):
    """What brings the whole bank, for bank_move.py: {"read", "run", "how"}."""
    _clear(work)
    shutil.rmtree(bank_folder(work, BANK_WHOLE_DIR), ignore_errors=True)
    if os.path.isfile(bank_folder(work, BANK_WHOLE)):  # it spoke of the files just removed
        os.remove(bank_folder(work, BANK_WHOLE))
    os.makedirs(bank_folder(work, BANK_READ_DIR), exist_ok=True)
    info[BANK_ASKED] = True  # the caller saves it
    if place.kind == BANK_GITHUB:
        run = bank_script("whole", place, "--work", os.path.abspath(work))
        return {"read": [], "run": run, "how": BANK_ACCESS % place.repo}
    parts, said = bank_page_parts(work, info, st)
    rels = [bank_part_path(p) for p in sorted(parts or {})]
    rels += [] if said else [BANK_INDEX]
    read = [
        {"path": rel, "save": bank_folder(work, BANK_READ_DIR, rel.replace("/", "-"))}
        for rel in rels
        if store_file(work, info, rel) is None
    ]
    how = "bring each file of `read` from the store into its `save`, one read call for each `call`"
    return {
        "read": bank_calls(_or_none(read), parts or {}),
        "run": None,
        "how": how if read else None,
    }


# ---- what a round reads


def bank_page_parts(work, info, st):
    """({part: {"claims", "bytes"}} of the page bank, whether the ledger says so). The parts are the
    ledger's, else the index file's, else none when the store has no index; None when nobody knows."""
    known = st.get(BANK_PAGE_KEY)
    if isinstance(known, dict) and isinstance(known.get("parts"), dict):
        return known["parts"], True
    found = [bank_json(store_file(work, info, BANK_INDEX))] + _brought(work, info)
    known = next((d for d in found if d and d.get("kind") == BANK_INDEX_KIND), None)
    if known and isinstance(known.get("parts"), dict):
        return known["parts"], False
    new = store_kind(info) != "page" or any(d.get("kind") == BANK_NONE_KIND for d in found if d)
    return ({} if new and not known else None), False


def _brought(work, info):
    """What this job brought from the store since it last read it; an earlier read's is not read."""
    if not info.get(BANK_ASKED):
        return []
    folder = bank_folder(work, BANK_READ_DIR)
    names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    return [d for d in (bank_json(os.path.join(folder, n)) for n in names) if d]


def _clear(work):
    """Nothing an earlier fetch brought is read as this one's."""
    for name in (BANK_READ_DIR, BANK_MERGED_DIR):
        folder = bank_folder(work, name)
        for n in os.listdir(folder) if os.path.isdir(folder) else ():
            os.remove(os.path.join(folder, n))
    for path in (bank_folder(work, BANK_REACH), claims_bundle_path(work)):
        if os.path.isfile(path):
            os.remove(path)
    if os.path.isfile(bank_folder(work, CLAIMS_INDEX_FILE)):
        os.remove(bank_folder(work, CLAIMS_INDEX_FILE))


def _forget_files(work, sids):
    for rel in [r for sid in sids for r in (bank_path(sid), bank_readings_path(sid))] + [
        BANK_DISPUTED,
        BANK_LINKS,
    ]:
        if os.path.isfile(bank_local(work, rel)):
            os.remove(bank_local(work, rel))


def _disputes_none(parts):
    """Whether the page's index says that the candidates hold no dispute: then nobody has to bring
    them for a document with new claims. An index that does not say is not taken for none."""
    held = parts.get(bank_part(BANK_CANDIDATES))
    return isinstance(held, dict) and held.get("disputed") == 0


def _parts_owed(st, parts):
    """The parts that the listed documents are merged into, and the candidates with them: a new
    claim is held against the disputes merged before it, whatever its row names."""
    listed = bank_listed(st)
    out = {p for x in listed for p in x.get("parts") or []}
    needed = listed or signing_here(st)  # a signature too: it settles no dispute made since
    return out | {bank_part(BANK_CANDIDATES)} if needed and not _disputes_none(parts) else out


def _parts_beside(parts, wanted):
    """The parts that hold a claim of a link that is met in one of `wanted` (links_beside)."""
    held = parts.get(BANK_LINKS_PART)
    beside = held.get("beside") if isinstance(held, dict) else None
    beside = beside if isinstance(beside, dict) else {}
    return {p for w in wanted for p in beside.get(w) or [] if isinstance(p, str)}


BANK_NOT_BROUGHT = (
    "the claims bank did not come: out of reach, empty or not private. If its repository is not "
    "added to this session, add it and run this once more; else go on without it"
)


def bank_bundle_line(work, st, note=True):
    """The shell line that makes the whole of the learner's repository one file to search, and its
    index. It never fails, as a round goes on without the search, and prints nothing unless the bank
    did not come: BANK_NOT_BROUGHT then, as nobody knew of it before the save. Without `note` not
    even that: a preparation says once itself what the bank gave."""
    at = os.path.abspath(work)
    search = ["python3", os.path.join(os.path.dirname(BANK_SCRIPT), "cme.py"), "claims-search"]
    index = " ".join(shlex.quote(x) for x in search + ["--work", at, "--index"])
    said = json.dumps({"ok": False, "say": BANK_NOT_BROUGHT})
    return "{ %s && %s; } > /dev/null || %s" % (
        bank_script("bundle", own_bank(st), "--work", at),
        index,
        "echo " + shlex.quote(said) if note else "true",
    )


def bank_at_hand(work, info, st):
    """({path in the bank: text} of the page bank's parts that this session holds, how many those
    are, how many the bank has): brought for the plan, merged just now, or in a folder store."""
    parts, _ = bank_page_parts(work, info, st)
    held = bank_bring_parts(work, info, sorted(parts or {}))
    folder = bank_folder(work, BANK_MERGED_DIR)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        doc = bank_json(os.path.join(folder, name)) or {}
        if isinstance(doc.get("files"), dict):
            held[doc.get("part")] = doc["files"]
    files = {rel: text for part in held.values() for rel, text in part.items()}
    return files, len(held), len(set(parts or {}) | set(held))


def bank_fetch(work, info, st, sids):
    """What a session brings before a round on the sub-topics `sids` is written: {"read": files of
    the learner's store to save, "run": a shell line or None, "how"}. Neither names a sub-topic.
    `read` and `run` may both be empty: then there is nothing to do."""
    place = own_bank(st)
    _clear(work)
    info[BANK_ASKED] = True  # the caller saves it
    _forget_files(work, sids)
    os.makedirs(bank_folder(work, BANK_READ_DIR), exist_ok=True)
    if place.kind == BANK_GITHUB:
        read = _owed(work, info, st)
        wanted = bank_folder(work, "wanted.json")
        rels = [r for sid in sids for r in (bank_path(sid), bank_readings_path(sid))]
        rels += [
            BANK_LINKS
        ]  # and, once it has come, the files of the claims it names (bank_repo.py)
        rels += [BANK_DISPUTED] if signing_here(st) else []
        save_json({"files": rels}, wanted)
        at = os.path.abspath(work)
        run = bank_script("fetch", place, "--work", at)
        if bank_listed(st):
            run = bank_script("add", place, "--work", at) + "; " + run
        run += "; " + bank_bundle_line(
            work, st, note=False
        )  # the whole bank, for `claims-search` (issue #844)
        how = BANK_ACCESS % place.repo
        return {"read": read, "run": run, "how": how}
    if store_kind(info) != "page":  # the store is a folder: the engine reads it where it lies
        return {"read": [], "run": None, "how": None}
    parts, said = bank_page_parts(work, info, st)
    wanted = {bank_part(sid) for sid in sids} | {BANK_LINKS_PART}
    wanted |= _parts_beside(parts or {}, wanted) | _parts_owed(st, parts or {})
    rels = [bank_out_path(x["id"]) for x in bank_listed(st)]
    rels += [] if said else [BANK_INDEX]  # none there: a new bank; there: its parts next time
    rels += [bank_part_path(p) for p in sorted(wanted) if p in (parts or {})]
    read = [
        {"path": rel, "save": bank_folder(work, BANK_READ_DIR, rel.replace("/", "-"))}
        for rel in rels
        if store_file(work, info, rel) is None
    ]
    return {"read": bank_calls(_or_none(read), parts or {}), "run": None, "how": None}


def _or_none(read):
    """`read`, its index with the line to run where the store itself says that it has none."""
    for f in read:
        if f["path"] == BANK_INDEX:
            f["if_none"] = "echo '%s' > %s" % (
                json.dumps({"kind": BANK_NONE_KIND}),
                shlex.quote(f["save"]),
            )
    return read


def bank_calls(read, parts):
    """`read` told apart by the calls it takes (`call`, from 1), when one call cannot give all of
    it: `parts` says how large the parts are."""
    sizes = {bank_part_path(p): (x or {}).get("bytes") or 0 for p, x in parts.items()}
    call, held, files = 1, 0, 0
    for f in read:
        size = sizes.get(f["path"], 0) * 11 // 10 + 1000  # the index counts the claims' text alone
        if files and (held + size > BANK_CALL_BYTES or files >= BANK_CALL_FILES):
            call, held, files = call + 1, 0, 0
        held, files = held + size, files + 1
        f["call"] = call
    if call == 1:
        for f in read:
            del f["call"]
    return read


def bank_bring_parts(work, info, wanted):
    """{part: its files} of the page bank's parts `wanted`, those this session has."""
    out = {}
    found = _brought(work, info)
    for part in wanted:
        doc = bank_json(store_file(work, info, bank_part_path(part))) or next(
            (d for d in found if d.get("kind") == BANK_PART_KIND and d.get("part") == part), None
        )
        files = doc.get("files") if doc and doc.get("kind") == BANK_PART_KIND else None
        if isinstance(files, dict) and all(isinstance(v, str) for v in files.values()):
            out[part] = files
    return out


def bank_rel_part(rel):
    name = rel.rsplit("/", 1)[-1]
    if rel == BANK_LINKS:
        return BANK_LINKS_PART
    if rel.startswith(BANK_CANDIDATES + "/"):
        return bank_part(BANK_CANDIDATES)
    return bank_part(name[: -len(".jsonl")])


def bank_part_doc(part, files):
    return {"kind": BANK_PART_KIND, "v": 1, "part": part, "files": files}


def bank_part_size(files):
    """What the index says of a part: its claims and its size, of the candidates how many disputes they
    hold, and of the links how many they are and the parts that stand `beside` which (links_beside)."""
    claims = sum(
        sum(1 for x in text.splitlines() if x.strip())
        for rel, text in files.items()
        if rel.startswith(BANK_FOLDER + "/")
    )
    size = {"claims": claims, "bytes": len(json.dumps(files, ensure_ascii=False).encode("utf-8"))}
    if any(rel.startswith(BANK_CANDIDATES + "/") for rel in files):
        size["disputed"] = sum(1 for x in files.get(BANK_DISPUTED, "").splitlines() if x.strip())
    if BANK_LINKS in files:
        size["links"] = sum(1 for x in files[BANK_LINKS].splitlines() if x.strip())
        size["beside"] = links_beside(files[BANK_LINKS])
    return size


def _merge_page(work, info, st, parts, held):
    """Merge what the ledger lists into the parts at hand (`held`, in place). A document whose parts
    did not all come, that is itself not here or that a part refuses, stays listed."""
    ids, changed, refused = [], set(), []
    brought = _brought(work, info)
    for row in bank_listed(st):
        doc = _doc_of(row, bank_json(store_file(work, info, bank_out_path(row["id"]))), *brought)
        if doc is None or bank_out_problem(doc):
            continue
        rels = bank_rels(doc)
        needed = {bank_rel_part(rel) for rel in rels}
        if not doc["findings"] and not doc["disputed"] and _disputes_none(parts):
            needed.discard(bank_part(BANK_CANDIDATES))
        if any(p in parts and p not in held for p in needed):
            continue
        files = {rel: (held.get(bank_rel_part(rel)) or {}).get(rel, "") for rel in rels}
        try:
            new, counts = bank_merge(files, doc)
        except BankFileRefused:
            refused.append(row["id"])
            continue
        for rel, text in new.items():
            held.setdefault(bank_rel_part(rel), {})[rel] = text
            changed.add(bank_rel_part(rel))
        ids.append(row["id"])
        info.setdefault(BANK_NOT_SIGNED, {}).update(counts.get(BANK_REFUSED_SIGNATURES) or {})
    return ids, sorted(changed), refused


def bank_links(work):
    """The bank's links as they lie in the work folder."""
    path = bank_local(work, BANK_LINKS)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as fh:
        return links_of(fh.read())


def _lay(work, rel, text):
    os.makedirs(os.path.dirname(bank_local(work, rel)), exist_ok=True)
    with open(bank_local(work, rel), "w", encoding="utf-8") as fh:
        fh.write(text)


def bank_read(work, info, st, sids):
    """Lay the learner's own bank out in the work folder for the sub-topics `sids`, and for those that its
    links point to from there (links_elsewhere), once what
    bank_fetch asked for has been done: {"state": BANK_OK, BANK_EMPTY, BANK_UNREACHABLE or
    BANK_PUBLIC, "missing": how many of the files asked for did not come}. A page bank is brought
    up to date first with what the ledger lists (noted in `info` for bank_publish: the caller
    saves it)."""
    place = own_bank(st)
    if place.kind == BANK_GITHUB:
        reach = bank_json(bank_folder(work, BANK_REACH)) or {}
        state = reach.get("state") if reach.get("repo") == place.repo else None
        return {"state": state or BANK_UNREACHABLE, "missing": 0}
    _forget_files(work, sids)
    info.pop(BANK_JOB, None)
    info.pop(BANK_NOT_SIGNED, None)
    parts, said = bank_page_parts(work, info, st)
    if parts is None:  # nothing is merged, and nothing said of it, until it is known
        return {"state": BANK_UNREACHABLE, "missing": 1}
    wanted = {bank_part(sid) for sid in sids} | {BANK_LINKS_PART}
    wanted |= _parts_beside(parts, wanted) | _parts_owed(st, parts)
    held = bank_bring_parts(work, info, [p for p in sorted(wanted) if p in parts])
    ids, changed, stuck = _merge_page(work, info, st, parts, held)
    for part in changed:
        os.makedirs(bank_folder(work, BANK_MERGED_DIR), exist_ok=True)
        save_json(
            bank_part_doc(part, held[part]), bank_folder(work, BANK_MERGED_DIR, part + ".json")
        )
    if ids or stuck or not said:
        info[BANK_JOB] = {"ids": ids, "parts": changed, "refused": stuck}
    texts = signing_texts(st)  # every part at hand, also those only merged (#842)
    lines = [
        c
        for files in (held.values() if texts else ())
        for rel, text in files.items()
        if rel.startswith("claims/")
        for c in read_bank_file(bank_text_known(text))[0]
        if c["id"] in texts
    ]
    info[IN_USE_HELD] = in_use_unsound(texts, lines)
    missing = refused = 0
    for sid in sids:
        part = bank_part(sid)
        missing += part in parts and part not in held
        for rel in (bank_path(sid), bank_readings_path(sid)):
            text = (held.get(part) or {}).get(rel)
            if (
                text
                and rel == bank_path(sid)
                and read_bank_file(bank_text_known(text), point=sid)[1]
            ):
                refused += 1  # a damaged file: the round goes on without that sub-topic's claims
                break
            if text:
                _lay(work, rel, text)
    links = (held.get(BANK_LINKS_PART) or {}).get(BANK_LINKS)
    if links:
        _lay(work, BANK_LINKS, links)
        for sid in links_elsewhere(links_of(links), sids):
            for rel in (bank_path(sid), bank_readings_path(sid)):
                text = (held.get(bank_part(sid)) or {}).get(rel)
                if text:
                    _lay(work, rel, text)
    disputes = (held.get(bank_part(BANK_CANDIDATES)) or {}).get(BANK_DISPUTED)
    if disputes and signing_here(st):
        _lay(work, BANK_DISPUTED, disputes)
    if missing:
        return {"state": BANK_UNREACHABLE, "missing": missing}
    full = {**parts, **{p: bank_part_size(held[p]) for p in changed}}
    empty = not any(isinstance(x, dict) and x.get("claims") for x in full.values())
    return {"state": BANK_EMPTY if empty else BANK_OK, "missing": 0, "refused": refused}


def bank_unmerged(work, info, st):
    """The ids the ledger lists that the bank as bank_read laid it out does not hold yet."""
    if own_bank(st).kind == BANK_GITHUB:
        return bank_unsent(work, st)
    merged = (info.get(BANK_JOB) or {}).get("ids") or []
    return [x["id"] for x in bank_listed(st) if x["id"] not in merged]


def bank_ids_elsewhere(work, info, st, own, ids):
    """Which of the claim ids `ids`, none of them in the files `bank_read` laid out (`own`: what it
    said), the bank holds all the same; None when the bank was not read whole, so that nobody can say.
    A repository's are looked for in its bundle, which holds every id: a claim may have been filed
    anew under another sub-topic. A file that came and is gone since (one of its lines refused, and
    `turn` went on without it) is not one the bank lacks. On a page bank only the files asked for are
    looked in: nothing files a claim anew there."""
    if own["state"] not in (BANK_OK, BANK_EMPTY) or own.get("refused"):
        return None
    if bank_unmerged(work, info, st):  # what lacks may be on its way
        return None
    place = own_bank(st)
    if place.kind != BANK_GITHUB:
        return set()
    came = (bank_json(bank_folder(work, BANK_REACH)) or {}).get("files")
    if not isinstance(came, list) or any(not os.path.isfile(bank_local(work, r)) for r in came):
        return None
    if not ids or own["state"] == BANK_EMPTY:  # an empty bank has no bundle
        return set()
    try:
        header, lines, _ = bundle_lines(claims_bundle_path(work))
        if header.get("place") != place.repo or header.get("left_out"):
            return None
        return ids & {bundle_row(x).get("id") for x in lines}
    except (OSError, ValueError, AttributeError):
        return None


def bank_publish(work, info, st, today):
    """`finish-prepare`: the page bank's parts that bank_read brought up to date go into the publish
    set with the index; their documents are emptied and leave the ledger's list (in place). For a
    repository, bank_settle. Whether the ledger changed."""
    place = own_bank(st)
    if not place:
        return False
    if place.kind != BANK_PAGE:
        sent = bank_json(bank_folder(work, BANK_SENT)) or {}
        settled = bank_settle(work, st, today)
        return _count_refused(info, st, sent.get("refused") or []) or settled
    job = info.get(BANK_JOB)
    if not isinstance(job, dict):
        return False
    parts, said = bank_page_parts(work, info, st)
    if parts is None:
        return False
    counted = _count_refused(info, st, job["refused"])
    if said and not job["ids"]:
        return counted
    parts = dict(parts)
    for part in job["parts"]:
        doc = bank_json(bank_folder(work, BANK_MERGED_DIR, part + ".json"))
        if doc is None:
            return False  # nothing is taken off the list unless all of it goes
        parts[part] = bank_part_size(doc["files"])
        publish_json(work, bank_part_path(part), doc)
    index = {"parts": {p: parts[p] for p in sorted(parts)}}
    told = (st.get(BANK_PAGE_KEY) or {}).get("told")  # the day it was said that it is large
    if not told and sum(p.get("bytes") or 0 for p in parts.values()) >= BANK_LARGE_BYTES:
        told = info[BANK_LARGE] = today.isoformat()
    if told:
        index["told"] = told
    publish_json(work, BANK_INDEX, dict({"kind": BANK_INDEX_KIND, "v": 1}, **index))
    for oid in job["ids"]:
        _filed(work, oid, today)
    st[BANK_PAGE_KEY] = index
    signing_note_refused(st, info.get(BANK_NOT_SIGNED))
    st[BANK_OUT] = [x for x in bank_listed(st) if x["id"] not in job["ids"]]
    return True


def _count_refused(info, st, ids):
    """Count, on the ledger's list, a document that a damaged bank file refused; whether the ledger
    changed. At BANK_TRIES the learner is told, once."""
    changed = 0
    for row in bank_listed(st):
        if row["id"] in ids and (row.get("tries") or 0) < BANK_TRIES:
            row["tries"] = (row.get("tries") or 0) + 1
            changed += 1
            if row["tries"] == BANK_TRIES:
                info[BANK_STUCK] = info.get(BANK_STUCK, 0) + 1
    return bool(changed)


def bank_large_say(info, st):
    """The one line that tells the learner their page bank has grown large, from the job that found
    it so; None in every other."""
    if not info.get(BANK_LARGE):
        return None
    return (
        "Your claims bank on this page now holds about %d claims, which is a lot for a page. It goes "
        "on working; when you like, say \u201cmove my claims bank to GitHub\u201d and I will take "
        "you through it." % bank_status(st)["claims"]
    )


def bank_stuck_say(info):
    if not info.get(BANK_STUCK):
        return None
    whose = "a round" if info[BANK_STUCK] == 1 else "%d rounds" % info[BANK_STUCK]
    return (
        "A file of your claims bank cannot be added to: a line of it is damaged, or newer than this "
        "plugin. The claims of %s wait beside it; they are kept, and nothing else is held up. Say "
        "\u201clook at my claims bank\u201d to have it looked into." % whose
    )


def bank_place_asked(work, before, value):
    """Before `config.claims_bank` becomes the repository `value`: GitHub has said, in this work
    folder, that it is private. Dies with the line that asks it when nothing did."""
    if value in (None, BANK_PAGE, before):
        return
    said = bank_json(bank_folder(work, BANK_PLACE_FILE)) or {}
    if said.get("repo") == value and said.get("private") is True:
        return
    die(
        "config.claims_bank: ask first whether %s is private, with `python3 %s check --repo %s --work "
        "%s`; it is the learner's bank only once that answers ok (%s)"
        % (
            value,
            shlex.quote(BANK_SCRIPT),
            shlex.quote(value),
            shlex.quote(os.path.abspath(work)),
            BANK_ACCESS % value,
        )
    )
