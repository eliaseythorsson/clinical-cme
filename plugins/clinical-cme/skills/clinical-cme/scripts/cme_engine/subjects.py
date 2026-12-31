# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""The subject list (issues #801, #802, ADR 0045): what claims are about, so that a search finds
one by its subject and not only by its words."""

import json
import os
import re

from .claims_format import CLAIM_SUBJECT_MAX, claim_subject_ok
from .library_format import fold_text, fts_split, fts_words
from .utilities import die

# ---------------------------------------------------------------- the subject list
#
# templates/subjects.json: {"v": 1, "subjects": {"<label>": {"also": [...], "broader": [...]}}}.
# A label is lower case and in British spelling (claim_subject_ok); `also` holds its synonyms,
# American spellings, abbreviations and a drug's other names, in any case of letters; `broader`
# the labels it falls under (hypokalaemia under potassium). Either may be left out. Once the list
# nears 256 KiB (a plugin file over that is held for the directory's review) it goes on in
# subjects_2.json, subjects_3.json …, each a whole document of this shape, read as one list: a
# label stands in one of them, and may name a broader label of another.
#
# subject_problems says what is wrong with a list; subject_shared names what is not wrong but worth
# a look, a synonym of two labels (an abbreviation with two meanings), which a search reads as
# both. The claims bank holds the labels alone, as subjects.txt, cut from these files by its
# check.py, and refuses a claim with any other.

SUBJECTS_VERSION = 1
SUBJECTS_FOLDER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates"
)
SUBJECTS_FILE_RE = re.compile(r"^subjects(?:_([2-9]))?\.json$")
SUBJECT_FIELDS = ("also", "broader")
# a synonym may also hold : and * (HLA-B*57:01)
SUBJECT_ALSO_RE = re.compile(r"^[^\W_](?:[ ]?[^\W_]|[ ]?[-'\u2019+/.,()&%:*])*\Z")
_SUBJECTS_READ = {}
# words that say nothing of what a search is about
_STOP_WORDS = (
    "a about after all am an and any are as at be before by can do does for from had has have he her"
    " his how i if in into is it its may more most no not of off on one or our out over per she"
    " should so than that the their them then there they this to under up us was we were what when"
    " which who why will with without you patient patients adult adults person people medical"
)
SEARCH_STOP = frozenset(_STOP_WORDS.split())


def subject_files(folder=SUBJECTS_FOLDER):
    """The subject list's files in `folder`, in order."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return [os.path.join(folder, n) for n in sorted(names) if SUBJECTS_FILE_RE.match(n)]


def read_subject_files(paths):
    """(the list {label: {"also", "broader"}}, problems) of the files `paths` read as one."""
    subjects, problems = {}, []
    for path in paths:
        name = os.path.basename(path)
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh, object_pairs_hook=_subject_pairs)
        except (OSError, ValueError) as e:
            problems.append("%s: not readable (%s)" % (name, e))
            continue
        found = doc.get("subjects") if isinstance(doc, dict) else None
        if not isinstance(found, dict) or doc.get("v") != SUBJECTS_VERSION or len(doc) != 2:
            problems.append(
                '%s: {"v": %d, "subjects": {…}} and nothing else' % (name, SUBJECTS_VERSION)
            )
            continue
        for label, entry in found.items():
            if label in subjects:
                problems.append("%s: %r is in an earlier file too" % (name, label))
            else:
                subjects[label] = entry
    return subjects, problems


def _subject_pairs(pairs):
    """A JSON object, refused when it holds a key twice: the second would silently replace the
    first."""
    out = dict(pairs)
    if len(out) != len(pairs):
        seen = set()
        twice = next(k for k, _ in pairs if k in seen or seen.add(k))
        raise ValueError("%r is there twice" % twice)
    return out


def subject_problems(subjects):
    """What is wrong with a subject list (as `read_subject_files` gives it), as a list of lines:
    a label or synonym out of form or there twice, an unknown broader label, a label that is
    also a synonym, two spellings of one label, a cycle of broader labels."""
    out, spelled, good = [], {}, {}
    for label, entry in subjects.items():
        if not claim_subject_ok(label):
            out.append(
                "%r: a label is lower case, letters, digits and - ' + / . , ( ) & %%, one space "
                "between words, at most %d characters" % (label, CLAIM_SUBJECT_MAX)
            )
        else:
            other = spelled.setdefault(" ".join(fold_text(label).split()), label)
            if other != label:
                out.append("%r and %r are one label in two spellings" % (other, label))
        if (
            not isinstance(entry, dict)
            or set(entry) - set(SUBJECT_FIELDS)
            or not all(isinstance(v, list) for v in entry.values())
        ):
            out.append("%r: `also` and `broader`, each a list" % label)
            continue
        good[label] = entry
    for label, entry in good.items():
        seen = set()
        for word in entry.get("also") or []:
            if not (
                isinstance(word, str)
                and len(word) <= CLAIM_SUBJECT_MAX
                and SUBJECT_ALSO_RE.match(word)
            ):
                out.append("%r: the synonym %r has characters a label may not" % (label, word))
                continue
            key = word.casefold()
            if key in seen:
                out.append("%r: the synonym %r is there twice" % (label, word))
            seen.add(key)
            if key in subjects:
                out.append(
                    "%r: the synonym %r is a label%s"
                    % (label, word, " (its own)" if key == label else " of its own")
                )
        named = entry.get("broader") or []
        for parent in named:
            if not (isinstance(parent, str) and parent in subjects):
                out.append("%r: the broader label %r is not on the list" % (label, parent))
        if len({str(x) for x in named}) != len(named):
            out.append("%r: a broader label is there twice" % label)
    return out + _subject_cycles(good)


def _subject_cycles(subjects):
    """A line for each cycle of broader labels, named by its members."""
    out, done = [], set()
    for start in subjects:
        path, at = [], {}
        stack = [(start, iter(_broader(subjects, start)))] if start not in done else []
        if stack:
            path, at = [start], {start: 0}
        while stack:
            label, rest = stack[-1]
            parent = next(rest, None)
            if parent is None:
                stack.pop()
                done.add(label)
                path.pop()
                del at[label]
            elif parent in at:
                out.append("a cycle: %s" % " > ".join(path[at[parent] :] + [parent]))
            elif parent not in done:
                stack.append((parent, iter(_broader(subjects, parent))))
                at[parent] = len(path)
                path.append(parent)
    return out


def _broader(subjects, label):
    entry = subjects.get(label)
    named = entry.get("broader") if isinstance(entry, dict) else None
    return [x for x in named or [] if isinstance(x, str) and x in subjects]


def subject_shared(subjects):
    """{synonym: [labels]} of the synonyms more than one label has."""
    held = {}
    for label, entry in subjects.items():
        for word in (entry.get("also") if isinstance(entry, dict) else None) or []:
            if isinstance(word, str):
                held.setdefault(word.casefold(), []).append(label)
    return {word: labels for word, labels in sorted(held.items()) if len(set(labels)) > 1}


def subject_words(text):
    """The words of a label, a synonym or a search as a search compares them: spelling and word
    endings alike (`fold_text`, `fts_words`)."""
    return tuple(fts_words(fold_text(text)))


def folded_words(text):
    """The words of a text as the index's text is folded, before they are stemmed."""
    return tuple(fts_split(fold_text(text)))


def sayable(words):
    """Whether a name's words may be looked for in a claim's text."""
    return bool(words) and not (len(words) == 1 and (len(words[0]) < 2 or words[0] in SEARCH_STOP))


def subject_list(path=None):
    """The subject list {label: {"also", "broader"}}: the shipped one, or the file `path` in its
    place. One with any problem stops the command: a test keeps the shipped list whole."""
    paths = [path] if path else subject_files()
    key = tuple(paths)
    if key not in _SUBJECTS_READ:
        subjects, problems = read_subject_files(paths)
        problems += subject_problems(subjects)
        if problems:
            die("the subject list is refused: %s" % problems[0])
        _SUBJECTS_READ[key] = subjects
    return _SUBJECTS_READ[key]


def subject_names(entry_label, subjects):
    """A label and its synonyms."""
    entry = subjects.get(entry_label) or {}
    return [entry_label] + list(entry.get("also") or [])


class SubjectIndex:
    """The subject list as a search asks it: which labels a run of words names, and the labels
    under and over each."""

    def __init__(self, subjects):
        self.subjects, self.named, self.under = subjects, {}, {}
        for label, entry in subjects.items():
            for name in subject_names(label, subjects):
                held = self.named.setdefault(subject_words(name), [])
                if label not in held:
                    held.append(label)
            for parent in entry.get("broader") or []:
                self.under.setdefault(parent, []).append(label)

    def below(self, labels):
        """Every label under `labels`, at any depth, but themselves."""
        out, todo = [], list(labels)
        while todo:
            for child in self.under.get(todo.pop(), []):
                if child not in out and child not in labels:
                    out.append(child)
                    todo.append(child)
        return out

    def above(self, labels):
        """The labels `labels` fall straight under."""
        found = [p for x in labels for p in self.subjects[x].get("broader") or []]
        return [p for p in dict.fromkeys(found) if p not in labels]
