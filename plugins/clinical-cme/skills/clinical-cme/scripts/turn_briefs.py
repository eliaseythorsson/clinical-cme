# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""One brief per reader, cut to the round (ADR 0050).

A helper used to open up to twenty-one reference files whole, each with rules for settings the
round does not have and pointers to the files beside it. `compose` puts the files a reader needs
into one, in reading order, without the parts the round's plan rules out. The rules stay written
once, in `references/`: nothing here holds a rule's text.

**The marks.** A part of a reference that only some readers need stands between `<!--if WORDS-->`
and `<!--end-->`. WORDS are conditions, all of which must hold (`a b`); `a|b` is either, `!a` is
not. Marks do not nest. A condition nobody set counts as met both ways, so a doubt keeps the text.
`apart` marks what is true only of a file read by itself (which files to read, where a rule is
kept); a composed brief never has it. A reference read whole, by a session without helpers or by
anyone who opens it, holds everything: the marks are comments.

turn.py loads this file from beside it and sets `T`, as it does turn_sent.py. The brief is written
into the reader's own work folder and says which references it holds; `next` names it by path only.
A brief that cannot be written is no stop: the reader is sent to the references, as before.

Standard library, Python 3.8+.
"""

import json
import os
import re

T = None  # turn.py's names: set by turn.py when it loads this file

MARK = re.compile(r"<!--if ([^>]*?)-->(.*?)<!--end-->", re.S)
# where a rule comes from, for whoever maintains it: "(issue #390)", "(#664, ADR 0039)"
SOURCE = r"(?:issue )?#\d+|ADR \d{4}"
PROVENANCE = re.compile(r"\s*\((?:%s)(?:[,;]\s+(?:%s))*\)" % (SOURCE, SOURCE))
# a reference's own folder, for a command it gives: the brief stands in the round's folder instead
OWN_FOLDER = re.compile(r"<this\s+file's\s+folder>")
# One read of a file gives a helper at most about 25,000 tokens: a longer brief goes on in a second
# file, cut between two references.
READ_LIMIT = 80000


def holds(words, on):
    """Do the conditions of a mark hold? `on`: {condition: bool}; one not in it counts as met."""

    def one(word):
        name = word.lstrip("!")
        return name not in on or bool(on[name]) != word.startswith("!")

    return all(any(one(w) for w in group.split("|")) for group in words.split())


def cut(text, on):
    """`text` without the marked parts whose conditions do not hold, the marks, and the issue and
    decision numbers in brackets."""
    text = MARK.sub(lambda m: m.group(2) if holds(m.group(1), on) else "", text)
    text = PROVENANCE.sub("", text)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip() + "\n"


def reference(name):
    with open(os.path.join(T.SKILL, "references", name), encoding="utf-8") as fh:
        return fh.read()


HEAD = """# Your brief for this round

The references named here, in this order, with the parts this round does not need left out: %s.
Follow them as they stand. Where the text names one of them, it means the part below: do not open
that file. Any other file is opened only where the text sends you to it (in `%s`).
"""


def parts_of(names, on):
    """The brief's text in as many parts as reads need (`READ_LIMIT`), cut between references."""
    parts, size = [[]], 0
    for name in names:
        text = "<!-- %s -->\n\n%s" % (name, cut(reference(name), on))
        text = OWN_FOLDER.sub(lambda m: os.path.join(T.SKILL, "references"), text)
        if parts[-1] and size + len(text) > READ_LIMIT:
            parts.append([])
            size = 0
        parts[-1].append(text)
        size += len(text)
    return ["\n".join(p) for p in parts]


def compose(folder, stem, names, on, later=None, first=None):
    """Write the brief `<stem>.md` into `folder` and return its path, or None when it cannot be
    written. The same round gives the same text, so a call run again changes nothing. `later`: (the
    path of a second brief, its references), named here so that they are not looked for elsewhere.
    `first`: a text of the round's own, which stands before the references."""
    on = dict(on, apart=False)
    path = os.path.join(folder, stem + ".md")
    try:
        texts = parts_of(names, on)
        rest = [os.path.join(folder, "%s_%d.md" % (stem, n)) for n in range(2, len(texts) + 1)]
        head = HEAD % (
            ", ".join("`%s`" % n for n in names),
            os.path.join(T.SKILL, "references"),
        )
        if later:
            head += "%s are in `%s`, opened only when the text below sends you on.\n" % (
                ", ".join("`%s`" % n for n in later[1]),
                later[0],
            )
        if rest:
            head += "It goes on in %s: read that too before you start.\n" % ", ".join(rest)
        head += "\n" + first.strip() + "\n" if first else ""
        for to, text in zip([path] + rest, [head + "\n" + texts[0]] + texts[1:]):
            with open(to, "w", encoding="utf-8") as fh:
                fh.write(text)
    except (OSError, UnicodeDecodeError):
        return None
    return path


# ---------------------------------------------------------------- the author


def author_on(folder, plan, mode, claims):
    """The conditions of an author's brief, from the round's plan (author.md §1)."""
    items = [it for it in plan.get("items") or [] if isinstance(it, dict)]
    counts = plan.get("counts") or {}
    figures = plan.get("figures") or {}
    has = lambda key: any(it.get(key) for it in items)  # noqa: E731 (a short local helper)
    fast = mode == "fast"
    return {
        "author": True,
        "examiner": False,
        "checker": False,
        "claims": claims,
        "write": mode in ("write", "fast"),
        "fix": mode in ("revise", "headers"),
        "mend": False,  # mend_on
        "fast": fast,
        "kit": not fast,
        "mcq": bool(counts.get("mcqs")),
        "focused": bool(counts.get("focused")),
        "case": bool(counts.get("case")),
        "unfolding": plan.get("case_format") != "discriminate",
        "case_first": plan.get("item_order") == "case_first",
        "listening": plan.get("listening") is not False and not fast,
        "figures": figures.get("on") is not False and not fast,
        "one_figure": figures.get("round") is not None,
        "basis": bool(plan.get("basis_question")),
        "hood": bool(plan.get("under_the_hood")) and claims and not fast,  # lint.concept_expected
        "cards": plan.get("cards_per_round") != 0 and not fast,
        "rewrite": bool(plan.get("cards_rewrite")) and not fast,
        "library": os.path.isfile(os.path.join(folder, "cards.jsonl")),
        "keys_only": (plan.get("usage") or {}).get("evidence") == "keys",
        "new": any(it.get("reason_code") == "new_in_domain" or not it.get("topic") for it in items),
        "subtopic": has("subtopic"),
        "retest": has("retest_gap"),
        "point": has("decision_point"),
        "positions": has("positions"),
        "depth": has("depth"),
        "drill": has("drill"),
    }


def author_files(on, mode):
    """The references an author's brief is made of, in reading order: what holds for every round
    first, the forms and the item design next. A pass back gets no design file: it opens one only
    where it rewrites an item (author_revise.md)."""
    design = mode in ("write", "fast")
    chosen = (
        ("author_claims.md", on["claims"]),
        ("author.md", True),
        ("author_revise.md", on["fix"]),
        ("standards.md", True),
        ("standards_rubric_claims.md", on["claims"]),
        ("standards_region.md", mode != "headers"),
        ("standards_kits.md", True),
        ("standards_kits_claims.md", on["claims"] and on["kit"]),
        ("standards_concept.md", on["hood"]),
        ("standards_kits_figures.md", on["figures"]),
        ("evidence_depth.md", on["depth"] and on["kit"]),
        ("standards_listening.md", on["listening"]),
        ("standards_cards.md", on["cards"] or on["rewrite"] or on["mcq"]),
        ("standards_cards_writing.md", on["cards"]),
        ("standards_cards_rewrite.md", on["rewrite"]),
        ("standards_positions.md", on["positions"] and mode != "headers"),
        ("standards_basis.md", on["basis"]),
        ("standards_evidence.md", on["library"] and mode != "headers"),
        ("author_library.md", on["library"] and mode != "headers"),
        ("figure_form.md", on["claims"]),
        ("feedback_guide.md", on["kit"] and mode != "headers"),
        ("case_design.md", design),
        ("question_design.md", design and (on["mcq"] or on["focused"])),
        ("case_formats.md", design and on["case"] and not on["fast"]),
        ("drills.md", design and on["drill"]),
    )
    return [name for name, wanted in chosen if wanted]


def author_mode(plan, parts):
    """What the author is started for: `write` (all, or a part with its kit: one brief for both parts,
    so an author that goes on with the case reads nothing again), `fast` (the short questions alone,
    while the learner waits), `revise` or `headers` (a pass back)."""
    if parts in ("revise", "headers"):
        return parts
    return "fast" if parts == "questions" and plan.get("item_order") != "case_first" else "write"


def came_back(folder):
    """What the engine wrote of a round it sent back (#926, cme_engine/send_back.py): ({kind of fault: how
    often}, is a card at fault, the same in words for the author), or None: none, or not to be read."""
    try:
        with open(os.path.join(folder, "send_back.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
        with open(os.path.join(folder, "send_back.md"), encoding="utf-8") as fh:
            text = fh.read()
        kinds = {k: int(n) for k, n in doc["kinds"].items()}
        kinds["hood"] = int("concept" in doc["items"])  # the explanation is among them (rule 17)
        return (kinds, bool(doc["cards"]), text) if text.strip() else None
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, AttributeError):
        return None


# the conditions of an author's brief that are for writing an item anew
WRITING = (
    "write",
    "kit",
    "mcq",
    "focused",
    "case",
    "listening",
    "figures",
    "one_figure",
    "basis",
    "hood",
)
WRITING += (
    "subtopic",
    "retest",
    "point",
    "positions",
    "depth",
    "drill",
    "new",
    "keys_only",
    "rewrite",
)


def mend_on(on, kinds, cards):
    """The conditions of the brief for mending what came back, from an author's (`author_on`): what is for
    writing an item anew is off, and each kind of fault is a condition of its own, so that a rule comes with
    the faults it bears on. A kind nobody counted is met, as ever."""
    on = dict(on, mend=True, **dict.fromkeys(WRITING, False))
    on.update((k, n > 0) for k, n in kinds.items() if k not in WRITING or k == "hood")
    return dict(on, cards=cards or any(on.get(k, True) for k in ("known_fact", "judgement_card")))


SOURCED = (
    "claim_changed",
    "claim_overstated",
    "missing_fact",
    "guideline_tag",
)  # another source may be needed


def mend_files(on):
    """The references of that brief: how to mend, how a claim is read and written, the rules every text keeps and
    those the faults call for. What it leaves out it names (author_revise.md)."""
    chosen = (
        ("author_revise.md", True),
        ("author.md", True),
        ("author_claims.md", True),
        ("figure_form.md", True),
        ("standards.md", True),
        ("standards_rubric_claims.md", True),
        ("standards_region.md", any(on.get(k, True) for k in SOURCED)),
        ("standards_kits_claims.md", True),
        ("standards_concept.md", on.get("hood", False)),
        ("standards_cards.md", on["cards"]),
        ("standards_cards_writing.md", on.get("known_fact", True)),
        ("feedback_guide.md", on.get("undefined_term", True)),
        ("question_design.md", any(on.get(k, True) for k in ("weak_options", "unreal_datum"))),
    )
    return [name for name, wanted in chosen if wanted]


def author_brief_file(folder, parts, brief):
    """The author's composed brief, or None (no plan to cut it by, or no place to write it). One sent back
    with his faults known item by item gets the short one; without them the whole of a pass back."""
    plan = T.plan_in(folder)
    if not plan:
        return None
    mode = author_mode(plan, parts)
    on = author_on(folder, plan, mode, brief == "author_claims.md")
    back = came_back(folder) if mode == "revise" and on["claims"] else None
    if back:
        kinds, cards, text = back
        on = mend_on(on, kinds, cards)
        return compose(folder, "brief_author_mend", mend_files(on), on, first=text)
    return compose(folder, "brief_author_" + mode, author_files(on, mode), on)


# ---------------------------------------------------------------- the checkers


def round_check_files(folder, steps, tags, hood=False, again=False):
    """The round checker's composed briefs: the blind solve's in one file, everything after it in
    another, which is opened only once every solver file is written (round_check.md, ADR 0034).
    `steps`: the kinds of steps asked for (`solve`, `claims`, `item`); `hood`: the Under the hood explanation
    is among the parts; `again`: after a revision. Cards of earlier rounds bring their own reference, named
    in the helper's brief (turn.py's `with_card_readings`)."""
    on = {
        "author": False,
        "examiner": False,
        "checker": True,
        "claims": True,
        "mend": False,
        "again": again,
        "solve": "solve" in steps,
        "hood": hood,
        "tags": bool(tags),
        "depth": True,
    }
    after = (
        ("claims_check.md", "claims" in steps),
        ("figure_form.md", "claims" in steps),
        ("item_check.md", "item" in steps),
        ("standards_kits.md", "item" in steps),
        ("standards_kits_claims.md", "item" in steps),
        ("standards_lint_claims.md", "item" in steps),
        ("checker_rules.md", bool(tags)),
        ("tag_check.md", bool(tags)),
        ("standards_region.md", bool(tags)),
    )
    second = [name for name, wanted in after if wanted]
    first = ["round_check.md"]
    if "solve" not in steps:  # nothing is solved blind: one file
        return compose(folder, "brief_checker", first + second, on), None
    two = compose(folder, "brief_checker_after", second, on) if second else None
    if second and not two:
        return None, None
    first += ["solver.md", "standards_region.md"]
    return compose(folder, "brief_checker", first, on, later=(two, second) if two else None), two


def evidence_check_file(folder, sealed, kit, scope):
    """An evidence checker's composed brief, cut by the kit beside its list. A kit not there yet (its
    author is still to write it), or a list without one, cuts nothing that a kit decides."""
    on = {
        "author": False,
        "examiner": False,
        "checker": True,
        "mend": False,
        "claims": False,
        "scope_full": scope == "full",
    }
    text = None
    if kit:
        try:
            with open(os.path.join(folder, kit), encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            text = None
    if text is not None:
        on["cards"] = "<!-- card:" in text or "<!-- suggestion:" in text
        on["figures"] = "| must show:" in text or "\nvisual:" in text
        on["depth"] = bool(re.search(r"<!-- block: \S+ deeper", text))
    names = ["evidence_check.md", "checker_rules.md", "standards_region.md", "standards_kits.md"]
    names.append("standards_cards.md")  # rule 13 with cards, rule 15 for the MCQs in any case
    if on.get("figures"):
        names += ["evidence_figures.md", "standards_kits_figures.md"]
    if scope != "full":
        names.append("evidence_scope.md")
    stem = "brief_" + os.path.splitext(sealed)[0].replace("sealed_", "checker_")
    return compose(folder, stem, names, on)


# ---------------------------------------------------------------- the examiner


EXAMINER_BRIEF = "brief_examiner"


def examiner_file(work, flags, shape, folder_store):
    """What the examiner reads while the learner answers, in one file: the brief before grading and,
    since every round codes its items and most give episodes, those two references as well, so that
    nothing is left to read once the answers are in. Cut by the learner's settings and the round's
    shape alone, never by an item."""
    on = {
        "author": False,
        "examiner": True,
        "checker": False,
        "mend": False,
        "claims": flags["claims_first"],
        "figures": flags["figures"],
        "listening": flags["listening"],
        "case": shape["case"],
        "focused": shape["shorts"],
        "case_first": shape["case_first"],
    }
    names = ["grading.md", "feedback_guide.md", "feedback_live.md", "coding_cause.md"]
    names += ["publishing.md"] + (["publishing_stores.md"] if folder_store else []) + ["coding.md"]
    if flags["listening"]:
        names += ["listening.md"] + (["spotify.md"] if flags["spotify"] else [])
    return compose(work, EXAMINER_BRIEF, names, on)
