"""The plugin folder as the Claude directory's checks see it (issue #163). The developer portal's
Validate refuses a submission whose plugin folder holds an operating-system file, a name that is
invalid on Windows or macOS, two names that differ only by capitalization, or a symbolic link,
submodule or Git LFS pointer; and it holds for a reviewer any file that is not an image or font
and is over 256 KiB, or a binary that is not a complete PNG, JPEG, GIF or WebP image. The rules:
https://claude.com/docs/plugins/pre-submission-checklist.

The checks read what is committed (`git ls-files`), as the portal does, so a `__pycache__` left by
a local run does not count. Each check is a plain function, tested once on a bad example here, and
then run on the plugin folder."""

import json
import os
import re
import subprocess

import pytest

from conftest import ROOT

PLUGIN_REL = "plugins/clinical-cme"
PLUGIN = os.path.join(ROOT, *PLUGIN_REL.split("/"))

KIB = 1024
REVIEW_LIMIT = 256 * KIB  # above this a file that is not an image or font is held for review
HARD_LIMIT = 5 * 1024 * KIB  # above this validation stops
MAX_FILES = 512  # above this the plugin is held for review

# Files over REVIEW_LIMIT that are known and accepted for now, each with the issue that removes it.
# When the file shrinks below the limit, this test fails until its entry is taken out.
KNOWN_OVER_LIMIT = {
    "skills/clinical-cme/scripts/cme.py": "#164 splits the engine into a package",
}

SYSTEM_FILES = {".ds_store", "thumbs.db", "desktop.ini", "__macosx"}
WINDOWS_DEVICES = (
    {"con", "prn", "aux", "nul"}
    | {"com%d" % i for i in range(1, 10)}
    | {"lpt%d" % i for i in range(1, 10)}
)
BAD_CHARS = set('<>:"\\|?*') | {chr(c) for c in range(32)}
FONT_EXTENSIONS = {".woff", ".woff2", ".ttf", ".otf"}


# ---- the checks: each takes (path, mode) entries or (path, bytes) entries, returns problems ----


def system_files(paths):
    """macOS and Windows system files, anywhere on the path."""
    return [p for p in paths if any(part.lower() in SYSTEM_FILES for part in p.split("/"))]


def invalid_names(paths):
    """Path parts that Windows or macOS cannot hold: reserved characters, a trailing dot or space,
    a Windows device name (with or without an extension)."""
    bad = []
    for p in paths:
        for part in p.split("/"):
            stem = part.split(".")[0].lower()
            if set(part) & BAD_CHARS or part.endswith((".", " ")) or stem in WINDOWS_DEVICES:
                bad.append(p)
                break
    return bad


def case_clashes(paths):
    """Two names in one folder that differ only by capitalization (a file or a folder)."""
    seen, clashes = {}, []
    for p in paths:
        parts = p.split("/")
        for i in range(len(parts)):
            prefix = "/".join(parts[: i + 1])
            key = prefix.lower()
            if key in seen and seen[key] != prefix:
                clashes.append((seen[key], prefix))
            seen.setdefault(key, prefix)
    return sorted(set(clashes))


def not_regular_files(entries):
    """Symbolic links (git mode 120000) and submodules (160000): only regular files are accepted."""
    return [p for p, mode in entries if mode not in ("100644", "100755")]


def is_image(data):
    """A complete PNG, JPEG, GIF or WebP image, judged by its bytes, not its name."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data.rstrip(b"\x00").endswith(b"IEND\xaeB`\x82")
    if data.startswith(b"\xff\xd8"):
        return data.rstrip(b"\x00").endswith(b"\xff\xd9")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return data.endswith(b";")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return int.from_bytes(data[4:8], "little") + 8 == len(data)
    return False


def is_text(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in data


def uninspectable(files):
    """Files the portal cannot read through: neither text, a complete image, nor a font; and Git
    LFS pointers, which stand in for a file that is not there."""
    bad = []
    for p, data in files:
        if data.startswith(b"version https://git-lfs.github.com/spec/"):
            bad.append(p)
        elif not (
            is_text(data) or is_image(data) or os.path.splitext(p)[1].lower() in FONT_EXTENSIONS
        ):
            bad.append(p)
    return bad


def over_review_limit(files):
    """Files over 256 KiB that are not images or fonts: these are held for a reviewer."""
    return sorted(
        p
        for p, data in files
        if len(data) > REVIEW_LIMIT
        and not is_image(data)
        and os.path.splitext(p)[1].lower() not in FONT_EXTENSIONS
    )


# ---- the checks on bad examples ----


def test_each_check_finds_what_it_is_for():
    assert system_files(
        ["a/.DS_Store", "Thumbs.db", "x/desktop.ini", "__MACOSX/a.md", "ok.md"]
    ) == ["a/.DS_Store", "Thumbs.db", "x/desktop.ini", "__MACOSX/a.md"]
    assert invalid_names(
        [
            "a:b.md",
            "dot.",
            "space ",
            "con.md",
            "x/PRN",
            "lpt1.txt",
            "q?.md",
            "console.md",
            "ok/name.md",
        ]
    ) == ["a:b.md", "dot.", "space ", "con.md", "x/PRN", "lpt1.txt", "q?.md"]
    assert case_clashes(["a/README.md", "a/readme.md", "Skills/x", "skills/y", "b/c"]) == [
        ("Skills", "skills"),
        ("a/README.md", "a/readme.md"),
    ]
    assert not_regular_files(
        [("a", "100644"), ("b", "100755"), ("link", "120000"), ("sub", "160000")]
    ) == ["link", "sub"]
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 300 * KIB + b"IEND\xaeB`\x82"
    big_text = b"x" * (REVIEW_LIMIT + 1)
    assert over_review_limit([("i.png", png), ("big.md", big_text), ("small.md", b"x")]) == [
        "big.md"
    ]
    assert uninspectable(
        [
            ("cut.png", png[:-4]),
            ("f.ico", b"\x00\x00\x01\x00"),
            ("t.md", b"text"),
            ("i.png", png),
            ("lfs.json", b"version https://git-lfs.github.com/spec/v1\noid x"),
        ]
    ) == ["cut.png", "f.ico", "lfs.json"]


# ---- the plugin folder ----


def committed():
    """(path relative to the plugin folder, git mode) for every committed entry in it."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-s", "--", PLUGIN_REL],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout: the layout checks read the committed files")
    entries = []
    for line in out.stdout.decode("utf-8").splitlines():
        meta, path = line.split("\t", 1)
        entries.append((path[len(PLUGIN_REL) + 1 :], meta.split()[0]))
    assert entries, "git lists no files in " + PLUGIN_REL
    return entries


def contents(entries):
    files = []
    for p, mode in entries:
        full = os.path.join(PLUGIN, *p.split("/"))
        if mode in ("100644", "100755") and os.path.isfile(full):
            with open(full, "rb") as fh:
                files.append((p, fh.read()))
    return files


def test_plugin_folder_has_no_file_the_portal_refuses():
    entries = committed()
    paths = [p for p, _ in entries]
    assert system_files(paths) == [], "operating-system files in the plugin folder"
    assert invalid_names(paths) == [], "names invalid on Windows or macOS"
    assert case_clashes(paths) == [], "names that differ only by capitalization"
    assert not_regular_files(entries) == [], "symbolic links or submodules in the plugin folder"
    files = contents(entries)
    assert uninspectable(files) == [], "files that are neither text, a complete image nor a font"
    assert [p for p, data in files if len(data) >= HARD_LIMIT] == [], "files of 5 MiB or more"
    assert len(entries) <= MAX_FILES


def test_files_over_256_kib_are_only_the_known_exceptions():
    over = over_review_limit(contents(committed()))
    new = [p for p in over if p not in KNOWN_OVER_LIMIT]
    gone = [p for p in KNOWN_OVER_LIMIT if p not in over]
    assert new == [], (
        "%s: over 256 KiB, and the directory holds a plugin with such a file for a reviewer. Make "
        "the file smaller or split it. If it has to stay large for now, add it to KNOWN_OVER_LIMIT "
        "at the top of tests/test_plugin_layout.py, with the issue that will shrink it." % new
    )
    assert gone == [], (
        "%s: now 256 KiB or less, so the directory no longer holds the plugin for it. Delete its "
        "entry from KNOWN_OVER_LIMIT at the top of tests/test_plugin_layout.py." % gone
    )


def test_repository_has_no_gitattributes_the_portal_refuses():
    """`export-ignore`/`export-subst` anywhere, and content filters (Git LFS included), stop
    validation; the repository has no .gitattributes today, and any that comes must keep clear."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--", ":(glob)**/.gitattributes"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    for rel in out.stdout.decode("utf-8").split():
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            text = fh.read()
        assert not re.search(r"\b(export-ignore|export-subst|filter\b)", text), rel


def test_manifest_has_licence_and_no_version():
    """`license` makes the licence certain for the portal (the LICENSE.md file also counts); no
    `version`, on purpose (CLAUDE.md, #156): every commit on main is a new version."""
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    assert manifest["license"] == "MIT AND CC-BY-NC-4.0"
    assert "version" not in manifest
    assert os.path.isfile(os.path.join(PLUGIN, "LICENSE.md"))
    assert os.path.isfile(os.path.join(PLUGIN, ".claude-plugin", "icon.png"))
