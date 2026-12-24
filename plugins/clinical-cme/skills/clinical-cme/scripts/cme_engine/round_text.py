# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson. The skill's content (SKILL.md, references, templates)
# is CC BY-NC 4.0: LICENSE.md.
"""Round text: present, part A, extras, page upgrade."""

import json
import os
import re

from .constants import (
    ANKI_HEADER,
    FIGURE_CAPS,
    FIGURE_FOUND,
    FIGURE_SIGN_IN,
    LISTEN_EACH,
    LISTEN_FOCI,
    LISTEN_LINK_RE,
    LISTEN_ON,
    LISTEN_RUNGS,
    PAGE_VERSION,
    READING_LINK_RE,
    READING_MAX,
)
from .scheduling import adjusted_item_mastery
from .utilities import die, is_case, iso, read_text
from .work import PUBLISH_DIR, in_work, publish_bytes, store_file, store_kind

# ---------------------------------------------------------------- round text: present, part A, extras, page upgrade


def present_blocks(text):
    return {k: v.strip() for k, v in PRESENT_RE.findall(text or "") if v.strip()}


PRESENT_RE = re.compile(
    r"<!--\s*present:\s*([a-z0-9_]+)\s*-->\s*\n(.*?)\n?\s*<!--\s*/present\s*-->", re.S
)
BANK_RE = re.compile(r"<!--\s*(bank)\s*-->\s*\n(.*?)\n?\s*<!--\s*/bank\s*-->", re.S)
ANSWER_RE = re.compile(
    r"<!--\s*answers:\s*([a-z0-9_]+)\s*-->\s*\n(.*?)\n?\s*<!--\s*/answers\s*-->", re.S
)
PART_A_SECTIONS = {
    "questions": "### Questions — as presented",
    "a_questions": "### Your answers — questions (verbatim)",
    "case": "### Case — as presented",
    "a_case": "### Your answers — case (verbatim)",
    "stage2": "### Stage 2 — as presented",
    "a_final": "### Your final answers (verbatim)",
    "fb_questions": "### Feedback — questions (as sent)",
}


# The transcript's own headings (session_log.md §2 and §3), in lower case: Part A's as `save`
# writes them, then the closing's, which an older document may hold in its transcript. Only these
# end a feedback section (#560): the feedback's own `### ` headings ("Case", "Gap summary",
# "Reflection prompt") stay in it. A qualifier after one is fine (startswith). Part A's feedback
# heading is left out: a heading that starts with "Feedback" starts a feedback section first.
TRANSCRIPT_HEADINGS = tuple(
    h[4:].lower() for h in PART_A_SECTIONS.values() if not h[4:].lower().startswith("feedback")
) + (
    "notes",
    "reflection (verbatim)",
    "discussion (verbatim)",
    "grade changes",
    "coded analysis",
    "errata",
)
HEADING_SPACE_RE = re.compile(r"\s*[—–-]\s*|\s+")  # a dash of any kind, or a run of spaces


def heading_name(line):
    """A `### ` heading's name as TRANSCRIPT_HEADINGS spells it: lower case, a dash of any kind
    as " — ", runs of spaces as one; "### Case - as presented" is "case — as presented"."""
    return HEADING_SPACE_RE.sub(
        lambda m: " — " if m.group().strip() else " ", line[4:].strip().lower()
    )


def blocks(paths, rx):
    out = {}
    for p in paths or []:
        with open(p, encoding="utf-8") as fh:
            for name, body in rx.findall(fh.read()):
                out[name] = (out.get(name, "") + "\n\n" + body.strip()).strip()
    return out


def assemble_part_a(
    sealed, answers, feedback, item_order, warnings, feedback_questions=None, stage2=None
):
    """Part A in the order of the round. With mcqs_first the short questions are graded before
    the case is shown, so their feedback (if sent on its own) follows their answers. `stage2` is
    Stage 2 as it was sent (the work folder's stage2.md); it replaces a stage2 present block."""
    pres = blocks(sealed, PRESENT_RE)
    if stage2 and stage2.strip():
        pres["stage2"] = stage2.strip()
    ans = blocks(answers, ANSWER_RE)
    fb = fbq = None
    if feedback:
        with open(feedback, encoding="utf-8") as fh:
            fb = fh.read().strip()
    if feedback_questions:
        with open(feedback_questions, encoding="utf-8") as fh:
            fbq = fh.read().strip() or None
    mcq = [("questions", pres.get("questions")), ("a_questions", ans.get("questions"))]
    if fbq:
        if pres.get("questions"):
            mcq.append(("fb_questions", fbq))
        else:
            warnings.append(
                "part A: --feedback-questions given but no <!-- present: questions --> block; "
                "it was put before the final feedback"
            )
            fb = (fbq + "\n\n" + fb) if fb else fbq
    case = [("case", pres.get("case")), ("a_case", ans.get("case"))]
    stage2 = [("stage2", pres.get("stage2")), ("a_final", ans.get("final"))]
    order = (case + mcq + stage2) if item_order == "case_first" else (mcq + case + stage2)
    parts = []
    for key, body in order:
        if body is None:
            if key in ("stage2", "a_final") and not pres.get("stage2"):
                continue
            if key in ("questions", "a_questions") and not pres.get("questions"):
                continue
            if key in ("case", "a_case") and not pres.get("case"):
                continue
            warnings.append("part A: no '%s' block found; wrote 'None.'" % key)
            body = "None."
        parts.append("%s\n\n%s" % (PART_A_SECTIONS[key], body))
    for k, p in (("questions", "questions"), ("case", "case"), ("final", "stage2")):
        if ans.get(k) and not pres.get(p):
            warnings.append(
                "part A: answers '%s' found but no <!-- present: %s --> block in the sealed draft"
                % (k, p)
            )
    if ans.get("notes"):
        parts.append("### Notes\n\n%s" % ans["notes"])
    if fb:
        parts.append("### Feedback (as sent)\n\n%s" % fb)
    else:
        warnings.append("part A: no final feedback file (--feedback)")
    if not pres:
        warnings.append("part A: the sealed draft has no <!-- present: … --> blocks")
    return "\n\n".join(parts) + "\n"


def session_doc_a(rnd, sid, md, today):
    """Part A of a round's session document, dated as the round (else the job's date, `today`)."""
    doc = {
        "id": sid,
        "date": rnd.get("date") or iso(today),
        "title": rnd.get("title"),
        "summary": rnd.get("summary"),
        "tags": rnd.get("tags") or [],
        "topics": sorted({it.get("topic") for it in rnd.get("items") or [] if it.get("topic")}),
        "score": None,
        "format": round_format(rnd),
        "drill": (rnd.get("drill") or {}).get("code"),
        "transcript": md,
        "closing": None,
        "reflected": False,
    }
    if rnd.get("items"):
        kinds = [it.get("type") for it in rnd["items"]]
        doc["mix"] = {
            "mcqs": kinds.count("mcq"),
            "focused": kinds.count("focused"),
            "case": any(is_case(it) for it in rnd["items"]),
        }
        ms = [adjusted_item_mastery(it)[0] for it in rnd["items"]]
        doc["score"] = round(sum(ms) / len(ms), 2)
    return doc


def listening_picks(rnd, warnings, matched=None):
    """Take the examiner's `listening` list out of the round (it belongs to the session document,
    not to the ledger) and return it as the document keeps it: up to LISTEN_EACH episodes for each
    focus (a point of an item that mattered; at most LISTEN_FOCI an item), each {topic, link, show,
    title, minutes, why} and, when it has them, `focus` (the focus it was chosen for: `case.1`; its
    second and third episode `case.1b`, `case.1c`),
    `apple` (the episode's Apple Podcasts page), `fit` and `on` (how well it fitted and where
    the focus's entity was found: the title, the lead, the notes, or only the broad field),
    `segment` (true: the focus is one part of the episode), `doubt` (true: the examiner was not
    sure it fits) and `roundup` or `digest`. An entry names its focus (`key`: `case.1`, or the
    item alone when it has one episode) and says `why`; the rest comes from `matched`, the
    picks `listen-match` kept for the round ({focus: pick}), so that no link is retyped. An
    entry may also carry all of it itself. None when the round has no such list (listening is
    off). A pick that is not complete is left out, with a warning that names its place in the
    list and what is missing."""
    raw = rnd.pop("listening", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'listening' must be a list of picks; it was left out of the session document"
        )
        return None
    topics = [it.get("topic") for it in rnd.get("items") or [] if isinstance(it, dict)]
    matched = matched or {}
    picks, seen, per_item = [], set(), {}
    for n, p in enumerate(raw, 1):
        tag = "listening pick %d" % n
        if not isinstance(p, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        key = focus_id(p.get("key"))
        own = [f for f in matched if f == key or str(f).rsplit(".", 1)[0] == key]
        found = matched.get(key) or (matched[own[0]] if len(own) == 1 else {})
        p = dict(found, **{k: v for k, v in p.items() if v is not None})
        topic = p.get("topic")
        link = str(p.get("link") or "").strip()
        apple = str(p.get("apple") or "").strip() or None
        try:
            minutes = None if p.get("minutes") is None else int(round(float(p["minutes"])))
        except (TypeError, ValueError):
            minutes = 0
        wrong = [
            k for k in ("show", "title", "why") if not (isinstance(p.get(k), str) and p[k].strip())
        ]
        if topic not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        if per_item.get(topic, 0) >= LISTEN_FOCI * LISTEN_EACH:
            wrong.append("the list (at most %d episodes an item)" % (LISTEN_FOCI * LISTEN_EACH))
        elif link in seen:
            wrong.append("link (the same episode twice)")
        if not LISTEN_LINK_RE.match(link):
            wrong.append("link (the pick's link as listen-match printed it)")
        if apple and not apple.startswith("https://podcasts.apple.com/"):
            wrong.append("apple (the episode's Apple Podcasts page)")
        if minutes is not None and minutes < 1:
            wrong.append("minutes")
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
            continue
        seen.add(link)
        per_item[topic] = per_item.get(topic, 0) + 1
        pick = {
            "topic": topic,
            "link": link,
            "show": p["show"].strip(),
            "title": p["title"].strip(),
            "minutes": minutes,
            "why": p["why"].strip(),
        }
        if apple:
            pick["apple"] = apple
        if found.get("focus"):
            pick["focus"] = found["focus"]
        if isinstance(p.get("fit"), (int, float)) and not isinstance(p["fit"], bool):
            pick["fit"] = p["fit"]
        if p.get("on") in LISTEN_ON:
            pick["on"] = p["on"]
        if p.get("rung") in LISTEN_RUNGS:
            pick["rung"] = p["rung"]
        for flag in ("segment", "doubt", "roundup", "digest"):
            if p.get(flag) is True:
                pick[flag] = True
        picks.append(pick)
    return picks


def reading_pointers(rnd, warnings):
    """Take the examiner's `reading` list out of the round (like `listening`, it belongs to the
    session document, not to the ledger) and return it as the document keeps it: the pointers
    of the feedback's Further reading section, each {topic, title, link, section, minutes, why}.
    None when the round has no such list. A pointer that is not complete is left out, with a
    warning that names its place in the list and what is missing; so is one beyond READING_MAX."""
    raw = rnd.pop("reading", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'reading' must be a list of pointers; it was left out of the session document"
        )
        return None
    topics = [it.get("topic") for it in rnd.get("items") or [] if isinstance(it, dict)]
    out = []
    for n, p in enumerate(raw, 1):
        tag = "reading pointer %d" % n
        if not isinstance(p, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        link = str(p.get("link") or "").strip()
        try:
            minutes = int(round(float(p.get("minutes"))))
        except (TypeError, ValueError):
            minutes = None
        wrong = [
            k
            for k in ("title", "section", "why")
            if not (isinstance(p.get(k), str) and p[k].strip())
        ]
        if p.get("topic") not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        if not READING_LINK_RE.match(link):
            wrong.append("link (the document's own http(s) address)")
        if minutes is None or minutes < 1:
            wrong.append("minutes")
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
        elif len(out) >= READING_MAX:
            warnings.append(
                "%s: left out of the session document; a round has at most %d" % (tag, READING_MAX)
            )
        else:
            out.append(
                {
                    "topic": p["topic"],
                    "title": p["title"].strip(),
                    "link": link,
                    "section": p["section"].strip(),
                    "minutes": minutes,
                    "why": p["why"].strip(),
                }
            )
    return out


# A figure line the checker writes (evidence_figures.md): `<http(s) link> | <source>[ (sign-in)] |
# look: <what to look at>`, under a finding of a kit's Figures section or as a card's `figure:`
FIGURE_FIELDS = 3


def figure_line_flaws(fields):
    """What is wrong with one figure line the checker wrote, as words that name no content: []
    when it has its three fields, an http(s) link and a `look:` line."""
    flaws = []
    if len(fields) != FIGURE_FIELDS or not all(fields):
        flaws.append("fields")
    if not READING_LINK_RE.match(fields[0].strip("<>") if fields else ""):
        flaws.append("link")
    if len(fields) < 3 or not fields[2].lower().startswith("look:") or not fields[2][5:].strip():
        flaws.append("look")
    return flaws


def figure_links(rnd, warnings, caps=None):
    """Take the examiner's `figures` list out of the round (like `reading`, it belongs to the
    session document, not to the ledger; ADR 0016) and return it as the document keeps it: the
    figure links the feedback gave, each {topic, item, element, finding, link, source, look,
    found} and `sign_in` true when the source is marked "(sign-in)". None when the round has no
    such list. A figure that is not complete is left out with a warning naming its place in the
    list and what is missing; so is one beyond the usage mode's caps (`caps`, FIGURE_CAPS): with
    a cap on the round (Economy) a figure the examiner found for a gap the answer showed
    (`found` search) outranks a prepared one; without one (Full) the prepared figures are capped
    and those found after the answers come on top."""
    raw = rnd.pop("figures", None)
    if raw is None:
        return None
    if not isinstance(raw, list):
        warnings.append(
            "round 'figures' must be a list of figure links; it was left out of the session document"
        )
        return None
    caps = caps or FIGURE_CAPS["full"]
    if caps.get("on") is False:  # the learner turned figures off: none is recorded
        if raw:
            warnings.append(
                "round 'figures': figures are off in the settings; %d left out of the session "
                "document" % len(raw)
            )
        return None
    items = [it for it in rnd.get("items") or [] if isinstance(it, dict)]
    topics = [it.get("topic") for it in items]
    keys = {key_id(it["key"]): it.get("topic") for it in items if it.get("key")}
    good, links = [], set()
    for n, f in enumerate(raw, 1):
        tag = "figure %d" % n
        if not isinstance(f, dict):
            warnings.append("%s: not an object; left out" % tag)
            continue
        link = str(f.get("link") or "").strip()
        wrong = [
            k
            for k in ("finding", "source", "look")
            if not (isinstance(f.get(k), str) and f[k].strip())
        ]
        if f.get("topic") not in topics:
            wrong.append("topic (one of this round's: %s)" % ", ".join(str(t) for t in topics))
        item = (
            key_id(f.get("item")) if isinstance(f.get("item"), str) and f["item"].strip() else None
        )
        if item is not None and keys and item not in keys:
            wrong.append("item (one of this round's: %s)" % ", ".join(keys))
        if not READING_LINK_RE.match(link):
            wrong.append("link (the figure page's own http(s) address)")
        elif link in links:
            wrong.append("link (given twice)")
        if f.get("found") not in FIGURE_FOUND:
            wrong.append("found (%s)" % " or ".join(FIGURE_FOUND))
        if wrong:
            warnings.append(
                "%s: left out of the session document; correct %s" % (tag, ", ".join(wrong))
            )
            continue
        links.add(link)
        fig = {
            "topic": f["topic"],
            "item": item,
            "element": str(f.get("element") or "").strip() or None,
            "finding": f["finding"].strip(),
            "link": link,
            "source": f["source"].strip(),
            "look": f["look"].strip(),
            "found": f["found"],
        }
        if fig["source"].lower().endswith(FIGURE_SIGN_IN):
            fig["sign_in"] = True
        good.append((n, fig))
    keep = good
    if caps.get("round") is not None and len(good) > caps["round"]:
        ranked = sorted(
            good, key=lambda x: (x[1]["found"] != "search", x[0])
        )  # a gap the answer showed first
        keep = sorted(ranked[: caps["round"]], key=lambda x: x[0])
        for n, _ in sorted(ranked[caps["round"] :]):
            warnings.append(
                "figure %d: left out of the session document; with this usage a round has at most %d "
                "figure%s in all" % (n, caps["round"], "" if caps["round"] == 1 else "s")
            )
    elif caps.get("prepared") is not None:
        kit = [x for x in good if x[1]["found"] == "kit"]
        over = {n for n, _ in kit[caps["prepared"] :]}
        for n in sorted(over):
            warnings.append(
                "figure %d: left out of the session document; a round has at most %d prepared figures "
                "(those found after the answers come on top)" % (n, caps["prepared"])
            )
        keep = [x for x in good if x[0] not in over]
    return [fig for _, fig in keep]


def round_format(rnd):
    """The case format, or a label for rounds without a case (shown on the page)."""
    items = rnd.get("items") or []
    if any(is_case(it) for it in items):
        return rnd.get("case_format")
    kinds = sorted({it.get("type") for it in items if it.get("type") in ("mcq", "focused")})
    return {
        ("focused",): "focused questions",
        ("mcq",): "MCQs only",
        ("focused", "mcq"): "MCQs and focused questions",
    }.get(tuple(kinds))


# The page is several files (ADR 0042): templates/folio/, published at the same relative paths, all
# of a version together or none. index.html carries the version and is written after the files it
# loads. A file of an older version that the new one lacks may stay in the store: nothing loads it.
PAGE_FOLDER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "templates", "folio"
)
ANKI_SLOT = '"{{ANKI_HEADER}}"'  # in a script of the page or the deck page: filled in here
PAGE_VERSION_RE = re.compile(r'<meta\s+name="cme-page-version"\s+content="([0-9.]+)"')


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


def page_files(folder=None):
    """[(the path a file of the page is served at, the file)], index.html last. Dies when the
    skill's copy of the page is not whole: no part of it is published."""
    root = os.path.abspath(folder or PAGE_FOLDER)
    out = []
    for here, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for n in sorted(names):
            if not n.startswith("."):
                path = os.path.join(here, n)
                out.append((os.path.relpath(path, root).replace(os.sep, "/"), path))
    if "index.html" not in [rel for rel, _ in out]:
        die("the skill's page (templates/folio/index.html) is missing: install the skill again")
    return sorted(out, key=lambda f: (f[0] == "index.html", f[0]))


def page_contents():
    """[(served path, bytes)] of every file of the page as it is published, index.html last: the
    Anki header filled in where one script holds its place. Dies unless exactly one place is there."""
    out, slots = [], 0
    for rel, src in page_files():
        with open(src, "rb") as fh:
            data = fh.read()
        if rel.endswith(".js"):
            slots += data.count(ANKI_SLOT.encode())
            data = data.replace(ANKI_SLOT.encode(), json.dumps(ANKI_HEADER).encode())
        out.append((rel, data))
    if slots != 1:
        die("templates/folio: no single %s to fill" % ANKI_SLOT)
    return out


def publish_page_files(work):
    """Every file of the page into the publish set. Returns their paths."""
    files = page_contents()
    for rel, data in files:
        publish_bytes(work, rel, data)
    return [rel for rel, _ in files]


def page_not_whole(work, info):
    """How many of the page's other files are missing or not this version's in a folder store, whose
    index.html is current; 0 for a page store, of which only index.html is read."""
    folder = info.get("store")
    if store_kind(info) != "folder" or not folder:
        return 0
    n = 0
    for rel, data in page_contents():
        path = in_work(work, os.path.join(PUBLISH_DIR, *rel.split("/"))) or os.path.join(
            folder, *rel.split("/")
        )
        if rel == "index.html":
            continue
        try:
            with open(path, "rb") as fh:
                n += fh.read() != data
        except OSError:
            n += 1
    return n


def page_upgrade(work, info, warnings, again=False):
    """If the learner's live page (index.html, read with the ledger) is older than this skill's, or
    in a folder store not whole (page_not_whole), or `again` (`settings --republish-page`), put every
    file of the skill's page into the publish set, to be published with the ledger. Returns {"from",
    "to"} when it did. A page store read without index.html is warned of: nobody can tell what page
    the round's cards go to."""
    live_page = store_file(work, info, "index.html")
    if not live_page:
        if again:
            publish_page_files(work)
            return {"from": None, "to": PAGE_VERSION}
        if store_kind(info) == "page" and info.get("version"):
            warnings.append(
                "index.html was not in the store copy, so the page was not checked: read it with the "
                "ledger next time; if the page lacks something, `settings --republish-page` "
                "(store.md section 6)"
            )
        return None
    try:
        m = PAGE_VERSION_RE.search(read_text(live_page))
    except OSError:
        warnings.append("could not read %s; the page was not checked" % live_page)
        return None
    live = m.group(1) if m else "0"
    if version_tuple(live) > version_tuple(PAGE_VERSION):
        if again:
            die(
                "the page is newer (%s) than this skill's (%s): update the plugin"
                % (live, PAGE_VERSION)
            )
        return None
    if version_tuple(live) == version_tuple(PAGE_VERSION) and not again:
        broken = page_not_whole(work, info)
        if not broken:
            return None
        warnings.append(
            "%d file(s) of the page were missing or not of its version: the whole page is "
            "published again" % broken
        )
    publish_page_files(work)
    return {"from": live, "to": PAGE_VERSION}


def key_id(text):
    """A key's id as written, in its one spelling: Q1, Q2, … or case."""
    t = str(text or "").strip()
    return "case" if t.lower() == "case" else t.upper()


def focus_id(text):
    """A listening focus as written, in its one spelling: the item's key and the focus's number
    in it (`Q2.1`, `case.2`; `case.2b`: its second episode); an item's key alone stays the key."""
    key, dot, n = str(text or "").strip().partition(".")
    return key_id(key) + (dot + n.strip().lower() if dot else "")
