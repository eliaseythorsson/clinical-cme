#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The learner's own claims bank in a private GitHub repository (ADR 0044): the one program that
reaches it. The engine writes the lines that run it; it prints counts, never a claim.

    python3 bank_repo.py check --repo OWNER/NAME --work W     may it be the bank? (before the setting)
    python3 bank_repo.py fetch --repo OWNER/NAME --work W     the files W/claims_bank/wanted.json names
    python3 bank_repo.py bundle --repo OWNER/NAME --work W    all its claims and readings in one file
    python3 bank_repo.py add   --repo OWNER/NAME --work W     merge the documents in W/claims_bank/out/
    python3 bank_repo.py whole --repo OWNER/NAME --work W     the whole bank, into W/claims_bank/whole/
    python3 bank_repo.py copy  --repo OWNER/NAME --work W     W/claims_bank/whole/ into it, and compared

- `check` writes W/claims_bank/place.json, {"repo", "private", "writable"}; `settings` takes a
  repository as the bank only with it. Exit 1 when it is not private or cannot be reached.
- `fetch` lays the files out in W/claims_bank/ and writes reach.json there: {"repo", "state",
  "files": those of the asked for that the bank has}, with the files of the claims that the bank's links
  point to from the sub-topics asked for (#942); state
  ok, empty (the repository holds no claim at all), unreachable or public. A file the bank lacks is
  no error. It always exits 0: a round goes on without a bank.
- `bundle` writes W/claims_bank/bundle.jsonl.gz, which `claims-search` searches (ADR 0045). Exit 1,
  and no file, when there is none to be had.
- `add` merges as cme_engine/bank_merge.py does, one commit for all documents, and notes each one
  merged in sent.json. Only the files a document needs are brought. When another session pushed
  first the push is refused, and it fetches and merges again on what is there now: nothing of
  either is lost. A document that was merged before adds nothing. One with links waits while the
  repository has a check of its own (`check.py`) that does not know them. Exit 1 when some are left.
- `whole` is for an export, and the look before the page's copy is dropped: the claims, readings and
  candidates, and whole.json, {"repo", "state", "aside": how many ids the owner has set aside}.
- `copy` is the move of a bank from the page (`bank --copy-to`): it refuses a repository that holds
  claims it did not copy there itself or that the bank to be copied lacks, pushes, fetches the
  repository anew and compares every file; copied.json says what it found. Exit 1 unless the two are the same.

Nothing is written to a repository unless GitHub answers that it is private, asked before
anything is sent; no answer is not a yes. Nothing is read from one that is public either. git never asks for a
password. Standard library, Python 3.8+."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from cme_engine.bank_merge import (  # noqa: E402 -- the package lies beside this file
    BANK_OUT_KIND,
    BANK_OUT_LINKS,
    BANK_REFUSED_SIGNATURES,
    BankFileRefused,
    bank_merge,
    bank_out_problem,
    bank_rel_known,
    bank_rels,
)
from cme_engine.bank_move import (  # noqa: E402
    BANK_COPIED,
    bank_counts,
    bank_digest,
    bank_ids,
    bank_lay_whole,
    bank_whole_files,
)
from cme_engine.bank_own import (  # noqa: E402
    BANK_EMPTY,
    BANK_OK,
    BANK_OUT_DIR,
    BANK_PUBLIC,
    BANK_REACH,
    BANK_SENT,
    BANK_UNREACHABLE,
    BANK_UNREADABLE,
    BANK_WHOLE,
    bank_folder,
    bank_local,
)
from cme_engine.bank_place import BANK_PAGE, BANK_PLACE_FILE, bank_place_problem  # noqa: E402
from cme_engine.claims_bundle import claims_bundle_path, write_claims_bundle  # noqa: E402
from cme_engine.claims_format import (  # noqa: E402
    BANK_FOLDER,
    BANK_LINKS,
    BANK_READINGS_FOLDER,
    bank_path,
    bank_readings_path,
)
from cme_engine.claims_links import links_elsewhere, links_of  # noqa: E402
from cme_engine.utilities import save_json  # noqa: E402

TRIES = 6  # pushes, each on a fresh fetch
STALL = ["-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=30"]
GH_LOGIN = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
WHO = ["-c", "user.name=clinical-cme", "-c", "user.email=clinical-cme@users.noreply.github.com"]
PLAIN = [
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.autocrlf=false",
]
ASIDE_DIR = "quarantine/claims"  # lines the bank's owner set aside: their ids never come back
ASIDE_ID_RE = re.compile(r'"id"\s*:\s*"([^"\\]+)"')
OWN_CHECK = "check.py"  # a bank's own check, a copy of the engine's rules, where it has one
KNOWS_LINKS = "def claim_link_problems("  # stands in that copy from links on (claims_format.py)


class Unreachable(Exception):
    pass


def environment():
    """git never waits for a password. An askpass that the session was given stays: it may be how
    a cloud session signs in; with none, git's own search for a graphical one is stopped."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C")
    if not (env.get("GIT_ASKPASS") or env.get("SSH_ASKPASS")):
        done = subprocess.run(
            ["git", "config", "core.askPass"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        if not done.stdout.strip():
            env["GIT_ASKPASS"] = "true"
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")  # where git is set to go by ssh
    return env


def run(argv, cwd=None, timeout=300, text=None):
    """(exit code, output) of a command; never its error text, which may name an address."""
    try:
        done = subprocess.run(
            argv,
            cwd=cwd,
            env=environment(),
            input=text,
            stdin=None if text is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""
    return done.returncode, done.stdout


def remote(args, cwd):
    """A git command that reaches the repository: as git stands, then with gh's sign-in."""
    code, out = run(["git"] + STALL + args, cwd)
    if code and shutil.which("gh"):
        code, out = run(["git"] + STALL + GH_LOGIN + args, cwd)
    return code, out


def asked_github(repo):
    """What GitHub says of the repository, {"private": …, "permissions": …}, or None: no answer."""
    code, out = run(["gh", "api", "--hostname", "github.com", "repos/%s" % repo], timeout=60)
    if code:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        ask = urllib.request.Request(
            "https://api.github.com/repos/%s" % repo,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "clinical-cme"},
        )
        if token:
            ask.add_unredirected_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(ask, timeout=30) as answer:
                out = answer.read(1000000).decode("utf-8", "replace")
        except (OSError, ValueError, urllib.error.URLError):
            return None
    try:
        doc = json.loads(out)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("private"), bool) else None


def is_private(repo):
    """True, False, or None when GitHub gave no answer."""
    said = asked_github(repo)
    return said["private"] if said else None


class Clone:
    """The few files of the repository that a merge or a round needs, in a folder of its own that
    is removed afterwards."""

    def __init__(self, repo, folder):
        self.folder = folder
        self.empty = False
        run(["git", "init", "-q", folder])
        run(["git", "config", "core.symlinks", "false"], folder)  # a link is read as text
        run(["git", "remote", "add", "origin", "https://github.com/%s" % repo], folder)
        code, out = remote(["ls-remote", "--symref", "origin", "HEAD"], folder)
        if code:
            raise Unreachable()
        found = re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", out, re.M)
        self.branch = found.group(1) if found else "main"
        self.empty = not re.search(r"^[0-9a-f]{40,64}\s+HEAD$", out, re.M)
        self.head = None

    def update(self, wanted):
        """The files and folders `wanted` as the repository has them now."""
        if self.empty:  # a repository with no commit yet: is it still so?
            code, out = remote(["ls-remote", "origin", "refs/heads/" + self.branch], self.folder)
            if code:
                raise Unreachable()
            self.empty = not out.strip()
        if self.empty:
            run(["git", "checkout", "-q", "--orphan", self.branch], self.folder)
            return
        paths = "".join("/%s\n" % x for x in wanted)
        code, _ = run(
            ["git", "sparse-checkout", "set", "--no-cone", "--stdin"], self.folder, text=paths
        )
        ref = "+refs/heads/%s:refs/remotes/origin/bank" % self.branch
        fetch = ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", ref]
        if code or remote(fetch, self.folder)[0]:
            raise Unreachable()
        # the checkout brings the wanted files' contents: it reaches the repository too
        if remote(PLAIN + ["checkout", "-q", "-f", "--detach", "origin/bank"], self.folder)[0]:
            raise Unreachable()
        self.head = run(["git", "rev-parse", "HEAD"], self.folder)[1].strip()

    def read(self, rel):
        path = os.path.join(self.folder, *rel.split("/"))
        try:
            with open(path, encoding="utf-8", newline="") as fh:
                return fh.read()
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            raise BankFileRefused("%s: not UTF-8 text" % rel) from None

    def write(self, rel, text):
        path = os.path.join(self.folder, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def has_claims(self):
        out = run(["git", "ls-tree", "--name-only", "HEAD", BANK_FOLDER + "/"], self.folder)[1]
        return bool(out.strip())

    def all_files(self, folders):
        """{path in the bank: text} of every claims file in `folders`; a link is no file."""
        out = {}
        for top in folders:
            for folder, _, names in os.walk(os.path.join(self.folder, top)):
                for name in names:
                    path = os.path.join(folder, name)
                    if name.endswith(".jsonl") and not os.path.islink(path):
                        rel = os.path.relpath(path, self.folder).replace(os.sep, "/")
                        out[rel] = self.read(rel)
        return out

    def set_aside(self):
        ids = set()
        for folder, _, names in os.walk(os.path.join(self.folder, *ASIDE_DIR.split("/"))):
            for name in names:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as fh:
                    ids.update(ASIDE_ID_RE.findall(fh.read()))
        return ids

    def push(self, rels, message):
        """Commit the files `rels` and push them; whether the repository took it."""
        steps = (
            ["add", "--"] + rels,
            WHO + PLAIN + ["commit", "-q", "-m", message],
        )
        for step in steps:
            if run(["git"] + (PLAIN if step[0] == "add" else []) + step, self.folder)[0]:
                return False
        return not remote(["push", "-q", "origin", "HEAD:refs/heads/" + self.branch], self.folder)[
            0
        ]


def scratch(work):
    os.makedirs(bank_folder(work), exist_ok=True)
    return tempfile.mkdtemp(prefix=".repo-", dir=bank_folder(work))


def cmd_check(args):
    said = asked_github(args.repo) or {}
    private = said.get("private")
    rights = said.get("permissions")
    writable = bool(rights.get("push")) if isinstance(rights, dict) else None
    os.makedirs(bank_folder(args.work), exist_ok=True)
    doc = {"repo": args.repo, "private": private, "writable": writable}
    save_json(doc, bank_folder(args.work, BANK_PLACE_FILE))
    why = None
    if private is None:
        why = "GitHub did not say that %s is private: no such repository, or this session has no access to it"
    elif not private:
        why = "%s is public: a claims bank is private. Make it private on GitHub, or name another"
    elif writable is False:
        why = "this session may read %s but not write to it"
    print(json.dumps(dict(doc, ok=why is None, **({"error": why % args.repo} if why else {}))))
    return 1 if why else 0


def files_beside(clone, wanted):
    """The files of the claims that the bank's links point to from the sub-topics of `wanted`."""
    try:
        links = links_of(clone.read(BANK_LINKS)) if BANK_LINKS in wanted else []
    except BankFileRefused:
        links = []
    sids = [x.rsplit("/", 1)[-1][: -len(".jsonl")] for x in wanted if x.startswith(BANK_FOLDER)]
    return [
        rel
        for sid in links_elsewhere(links, sids)
        for rel in (bank_path(sid), bank_readings_path(sid))
    ]


def cmd_fetch(args):
    work, state, files = args.work, BANK_UNREACHABLE, []
    with open(bank_folder(work, "wanted.json"), encoding="utf-8") as fh:
        wanted = json.load(fh)["files"]
    folder = scratch(work)
    try:
        if is_private(args.repo) is False:
            state = BANK_PUBLIC
        else:
            clone = Clone(args.repo, os.path.join(folder, "bank"))
            clone.update(wanted)
            beside = [] if clone.empty else files_beside(clone, wanted)
            if beside:
                clone.update(wanted + beside)
            for rel in [] if clone.empty else wanted + beside:
                source = os.path.join(clone.folder, *rel.split("/"))
                if os.path.lexists(source):
                    files.append(rel)  # also one that is no plain file, and so is not brought
                if os.path.isfile(source) and not os.path.islink(source):
                    os.makedirs(os.path.dirname(bank_local(work, rel)), exist_ok=True)
                    shutil.copyfile(source, bank_local(work, rel))
            state = BANK_OK if not clone.empty and clone.has_claims() else BANK_EMPTY
    except (Unreachable, OSError):
        pass
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    save_json({"repo": args.repo, "state": state, "files": files}, bank_folder(work, BANK_REACH))
    print(json.dumps({"ok": True, "state": state, "files": len(files)}))
    return 0


def cmd_bundle(args):
    state, header, folder = BANK_UNREACHABLE, {}, scratch(args.work)
    try:
        if is_private(args.repo) is False:
            state = BANK_PUBLIC
        else:
            clone = Clone(args.repo, os.path.join(folder, "bank"))
            tops = [BANK_FOLDER, BANK_READINGS_FOLDER, BANK_LINKS.split("/")[0]]
            clone.update([top + "/" for top in tops])
            files = {} if clone.empty else clone.all_files(tops)
            state = BANK_OK if files else BANK_EMPTY
            if files:
                day = run(["git", "log", "-1", "--format=%cs"], clone.folder)[1].strip()
                path = claims_bundle_path(args.work)
                header = write_claims_bundle(path, files, args.repo, clone.head, day or None)
    except (Unreachable, BankFileRefused, OSError):
        state = BANK_UNREACHABLE
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    counts = {k: header[k] for k in ("claims", "readings", "left_out") if k in header}
    print(json.dumps(dict({"ok": bool(header), "state": state}, **counts)))
    return 0 if header else 1


def documents(work, done):
    """The documents waiting in W/claims_bank/out/, whatever their files are called; those that are
    not as they were written are counted."""
    folder, docs, damaged = bank_folder(work, BANK_OUT_DIR), [], 0
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            damaged += 1
            continue
        if not isinstance(doc, dict) or doc.get("kind") != BANK_OUT_KIND:
            continue
        if bank_out_problem(doc):
            damaged += 1
        elif done.get(doc["id"]) != doc["checksum"]:
            docs.append(doc)
    return docs, damaged


def merge_all(clone, docs):
    """({path: text}, {id: counts}, [id refused]) of merging every document into the files as they are now."""
    texts, before, counts, refused, aside = {}, {}, {}, [], clone.set_aside()
    for doc in docs:
        try:
            for rel in bank_rels(doc):
                if rel not in texts:
                    texts[rel] = before[rel] = clone.read(rel) or ""
            changed, counts[doc["id"]] = bank_merge(texts, doc, aside)
        except BankFileRefused:
            counts.pop(doc["id"], None)
            refused.append(doc["id"])
            continue
        texts.update(changed)
    return {rel: text for rel, text in texts.items() if text != before[rel]}, counts, refused


BANK_TREES = ["claims/", "readings/", "candidates/", "links/"]
COPY_LINE = "Claims bank copied from the page"


def tree(folder):
    out = {}
    for top in BANK_TREES:
        for at, _, names in os.walk(os.path.join(folder, top.rstrip("/"))):
            for name in names:
                path = os.path.join(at, name)
                rel = os.path.relpath(path, folder).replace(os.sep, "/")
                try:
                    with open(path, encoding="utf-8", newline="") as fh:
                        out[rel] = fh.read()
                except UnicodeDecodeError:
                    raise BankFileRefused("%s is not UTF-8 text" % rel) from None
    return out


def cmd_whole(args):
    state, files, folder = BANK_UNREACHABLE, {}, scratch(args.work)
    aside, why = 0, None
    try:
        if is_private(args.repo) is False:
            state = BANK_PUBLIC
        else:
            clone = Clone(args.repo, os.path.join(folder, "bank"))
            clone.update(BANK_TREES + [ASIDE_DIR + "/"])
            files = {} if clone.empty else tree(clone.folder)
            state = BANK_OK if files else BANK_EMPTY
            aside = len(clone.set_aside())
            bank_lay_whole(args.work, files)
    except BankFileRefused as e:
        state, files, why = BANK_UNREADABLE, {}, str(e)
    except (Unreachable, OSError):
        state = BANK_UNREACHABLE
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    note = dict(
        {"repo": args.repo, "state": state, "aside": aside}, **({"why": why} if why else {})
    )
    save_json(note, bank_folder(args.work, BANK_WHOLE))
    done = state in (BANK_OK, BANK_EMPTY)
    out = dict({"ok": done, "state": state}, **bank_counts(files))
    print(json.dumps(dict(out, **({"error": why} if why else {}))))
    return 0 if done else 1


def cmd_copy(args):
    work, note = args.work, bank_folder(args.work, BANK_COPIED)
    files, there, why = bank_whole_files(work), {}, None
    folder = scratch(work)
    try:
        if not all(map(bank_rel_known, files)):
            why = "a file to be copied has a name that a bank's files do not have: nothing was sent"
        elif is_private(args.repo) is not True:
            why = "GitHub does not say that the repository is private: nothing was sent"
        else:
            clone = Clone(args.repo, os.path.join(folder, "bank"))
            clone.update(BANK_TREES)
            held = {} if clone.empty else tree(clone.folder)
            last = run(["git", "log", "-1", "--format=%s"], clone.folder)[1].strip()
            if held != files and ((held and last != COPY_LINE) or bank_ids(held) - bank_ids(files)):
                # an earlier copy is written over only by a bank that holds all of it
                why = "the repository holds claims already: name an empty one"
            elif held != files:
                for rel in set(held) - set(files):
                    os.remove(os.path.join(clone.folder, *rel.split("/")))
                for rel, text in files.items():
                    clone.write(rel, text)
                if not clone.push(sorted(set(files) | set(held)), COPY_LINE):
                    why = "the repository did not take the copy: may this session write to it?"
            if not why:  # as somebody else would find it
                fresh = Clone(args.repo, os.path.join(folder, "again"))
                fresh.update(BANK_TREES)
                there = {} if fresh.empty else tree(fresh.folder)
    except BankFileRefused as e:
        why = "%s, in the repository: nothing was sent" % e
    except (Unreachable, OSError):
        why = "the repository could not be reached"
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    same = not why and there == files
    mine, theirs = bank_counts(files), bank_counts(there)
    doc = {"repo": args.repo, "same": same, "digest": bank_digest(there)}
    save_json(doc, note)
    out = {"ok": same, "same": same, "page": mine, "repository": theirs}
    if not same:
        out["error"] = why or "the two differ: run it again"
    print(json.dumps(out))
    return 0 if same else 1


def knows_links(clone):
    """Whether the bank may hold links: its own check knows them, or it has none. A bank's tools are to know
    what comes into it before it comes (#942)."""
    try:
        check = clone.read(OWN_CHECK)
    except BankFileRefused:
        return False
    return check is None or KNOWS_LINKS in check


def said(counts):
    total = {}
    for c in counts.values():
        for k, n in c.items():
            if k == BANK_REFUSED_SIGNATURES:  # which they are goes into sent.json
                continue
            total[k] = total.get(k, 0) + n
    return total


def cmd_add(args):
    work, sent = args.work, bank_folder(args.work, BANK_SENT)
    try:
        with open(sent, encoding="utf-8") as fh:
            before = json.load(fh)
    except (OSError, ValueError):
        before = {}
    done = dict(before["done"]) if before.get("repo") == args.repo else {}
    docs, damaged = documents(work, done)
    merged, refused, state = {}, [], BANK_OK
    folder = scratch(work)
    try:
        private = is_private(args.repo) if docs else True
        if private is not True:
            state = BANK_PUBLIC if private is False else BANK_UNREACHABLE
        elif docs:
            clone = Clone(args.repo, os.path.join(folder, "bank"))
            wanted = sorted({rel for doc in docs for rel in bank_rels(doc)}) + [ASIDE_DIR + "/"]
            linked = any(doc.get(BANK_OUT_LINKS) for doc in docs)
            wanted += [OWN_CHECK] if linked else []
            head = False
            for n in range(TRIES):
                clone.update(wanted)
                if clone.head == head:  # nobody pushed: it was refused for another reason
                    raise Unreachable()
                head = clone.head
                may = [doc for doc in docs if not doc.get(BANK_OUT_LINKS) or knows_links(clone)]
                changed, counts, refused = merge_all(clone, may)
                for rel, text in changed.items():
                    clone.write(rel, text)
                total = said(counts)
                line = "Round: " + ", ".join(
                    "%d %s" % (total[k], k)
                    for k in ("claims", "readings", "findings", "disputed", "signatures", "links")
                    if total.get(k)
                )
                if not changed or clone.push(sorted(changed), line):
                    merged = counts
                    break
                time.sleep(n)
            else:
                raise Unreachable()
    except (Unreachable, OSError):
        state = BANK_UNREACHABLE
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    done.update({doc["id"]: doc["checksum"] for doc in docs if doc["id"] in merged})
    not_signed = dict(before.get("not_signed") or {}) if before.get("repo") == args.repo else {}
    for counts in merged.values() if isinstance(merged, dict) else ():
        not_signed.update(counts.get(BANK_REFUSED_SIGNATURES) or {})
    out = {"repo": args.repo, "done": done, "refused": refused, "state": state}
    save_json(dict(out, **({"not_signed": not_signed} if not_signed else {})), sent)
    left = len(docs) - len(merged) + damaged
    print(
        json.dumps(
            dict(
                {"ok": not left, "state": state, "merged": len(merged), "left": left},
                **said(merged),
            )
        )
    )
    return 1 if left else 0


VERBS = {
    "check": cmd_check,
    "fetch": cmd_fetch,
    "bundle": cmd_bundle,
    "add": cmd_add,
    "whole": cmd_whole,
    "copy": cmd_copy,
}


def main(argv=None):
    parser = argparse.ArgumentParser(description="A claims bank in a private GitHub repository.")
    parser.add_argument("verb", choices=tuple(VERBS))
    parser.add_argument("--repo", required=True, help="OWNER/NAME")
    parser.add_argument("--work", required=True, help="the job's work folder")
    args = parser.parse_args(argv)
    problem = bank_place_problem(args.repo)
    if problem or args.repo == BANK_PAGE:
        parser.error("--repo: a private GitHub repository of your own, OWNER/NAME")
    return VERBS[args.verb](args)


if __name__ == "__main__":
    sys.exit(main())
