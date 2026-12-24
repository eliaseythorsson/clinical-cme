# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elias Eythorsson.
"""The text of a unit: its own pages, and what is put before and after them so that they can be
read with the rest of the guideline in view: a condition, an exclusion or the full recommendation
often stands in another part (#825).

A section is a function of (document, the unit's page numbers) that gives lines, or none. `BEFORE`
and `AFTER` list them in the order they are printed: a new one is written here and named there.
`units.py` counts it apart: a unit's `words` are those of its own pages, `context_words` the rest.

`whole_document` gives what other pages say of what this unit is about: their graded
recommendations, and their sentences that withdraw, contraindicate, advise against or allow only
if. What to print is ranked by script: names of drugs, tests and the like that both hold
(`subjects.py`), and other words that few pages have. `ROOM` words are printed, and the rest is
counted, with the command that finds it.

What says that a drug of the unit is withdrawn or contraindicated never competes with
recommendations: it comes first, in `WARNED` words of its own, and one that still does not fit is
named, drug and page. A warning is left out as a repeat only where it says the very same condition,
and the line that stays gives its page. Nothing here is certain to be complete (a warning that names
no drug comes only by its other words), so the briefs send to `search` as well."""

import collections
import math
import re

from .alike import telling
from .base import BEFORE as TAIL
from .base import pc
from .doctext import ADVISES, CITED, GRAVE, SUMMARY, WARNS, sentences
from .subjects import WIDE, family, kind_of, names_in

# what the headings of a unit's text begin with; `pictures.py` finds its way by the first two
SUBTOPICS = "SUB-TOPICS WHOSE DECISION POINTS NAME THIS GUIDELINE"
HELD = "ALREADY IN THE BANK FROM THESE PAGES (do not write again)"
ELSEWHERE = "ALREADY CLAIMS FROM OTHER PAGES OF THIS DOCUMENT (do not write again)"
REST = (
    "FROM THE REST OF THE DOCUMENT (take what limits your facts into your claims; write no claim"
    " from these lines; a warning that names no drug may be missing: `search`)"
)
REPEATS = (
    "PAGES OF THIS UNIT THAT REPEAT OTHERS (the full text earns the claims, in this part or another:"
    " write from these pages only a fact it lacks; `search` shows what it says)"
)
PAGE = "---- PDF p. %d"
NOTICES = "---- NOTICES ON THESE PAGES (they go before the text above)"
ROOM = 1500  # words of other pages' recommendations and warnings that a unit gets at most
WARNED = 1000  # words, apart from these, of what withdraws or contraindicates a drug of the unit
CLAIMS_ROOM = 800  # words of claims from other pages at most
SHOWN = 70  # words of one of them; its page holds the rest
SHOWN_WARNING = 110  # words of such a warning
STOPS = ("withdrawn", "contraindicated")
ITEMS = 12  # items, at most, that are joined to a warning that ends in a colon
ITEM = 25  # words of one of them at most
RARE = 0.15  # a word on at most this share of the pages says what a text is about


class Document:
    """One document as its units' texts need it. `pages`: the text of each, from page 1; `rows`:
    {page: [recommendation as the index read it]}; `held`: the live claims of it, the bank's and the
    run's; `near`:
    [(sub-topic, label, [decision])] whose decision points name it; `notices`: the run's
    `notices.jsonl` rows of it; `room`: words of the rest of the document, where not `ROOM`."""

    def __init__(self, name, tag, pages, rows, held, near, notices=(), room=None):
        self.room = ROOM if room is None else room
        self.name, self.tag, self.pages, self.rows = name, tag, pages, rows
        self.held, self.near, self.notices = held, near, list(notices)
        self._about = self._says = self._repeated = None

    def about(self):
        """`About`, the words and names of each page."""
        self._about = self._about or About(self.pages)
        return self._about

    def says(self):
        """[(page, what it is, text, names, words)] of the recommendations and grave warnings."""
        if self._says is None:
            self._says = list(self._sayings())
        return self._says

    def _sayings(self):
        for page, text in enumerate(self.pages, 1):
            lines = [("recommendation", x) for x in self.rows.get(page, ())]
            graded = bool(lines)
            for x in with_items(sentences(text)):
                if len(CITED.findall(x)) > 1:  # a list of references names titles, not advice
                    continue
                strong = [k for k in GRAVE + ("only if",) if WARNS[k].search(x)]
                if strong:
                    lines.append((strong[0], x))
                elif not graded and ADVISES.search(x):
                    lines.append(("recommendation", x))
            for what, x in lines:
                names = names_in(x)
                if len(x.split()) > 4 or (what in STOPS and names):
                    yield page, what, x, names, set(words(x))

    def drugs(self, nums):
        """The drugs and classes that a unit's pages name, the classes of those drugs, and of a
        class it names the drugs that the document names: a warning on ramipril is one on what a
        page says of "ACE inhibitors"."""
        named = {n for p in nums for n in self.about().names[p - 1]}
        named = {n for n in named if kind_of(n) in ("drug", "class")}
        classes = {n for n in named if kind_of(n) == "class"} - WIDE
        everywhere = {n for page in self.about().names for n in page if kind_of(n) == "drug"}
        named |= {n for n in everywhere if classes & set(family(n)[1:])}
        return named | {f for n in named for f in family(n) if f not in WIDE}

    def repeated(self):
        """{page: [the pages it repeats]}: an abstract or key points, by its title, and a page of
        which most sentences share half their runs of eight words with other pages."""
        if self._repeated is None:
            self._repeated = repeated(self.pages)
        return self._repeated


def with_items(parts):
    """The sentences of a page, a grave one that ends in a colon with the list that follows it:
    "X is contraindicated in:" says nothing by itself."""
    for i, x in enumerate(parts):
        if x.endswith(":") and any(WARNS[k].search(x) for k in GRAVE):
            items = []
            for y in parts[i + 1 : i + 1 + ITEMS]:
                if len(y.split()) > ITEM or y.endswith(":"):
                    break
                items.append(y.rstrip(";,"))
                if y.endswith("."):
                    break
            x = " ".join([x, "; ".join(items)])
        yield x


def words(text):
    """The words of a text that can say what it is about, a plural as its singular."""
    found = re.findall(r"[^\W\d_]{4,}", text.lower())
    return [w[:-1] if len(w) > 5 and w.endswith("s") and w[-2] not in "su" else w for w in found]


def repeated(pages):
    where, runs = collections.defaultdict(set), {}
    for page, text in enumerate(pages, 1):
        runs[page] = []
        for x in sentences(text):
            w = re.findall(r"\w+", x.lower())
            grams = {hash(tuple(w[i : i + 8])) for i in range(len(w) - 7)}
            if grams:
                runs[page].append(grams)
                for g in grams:
                    where[g].add(page)
    titled = {p for p, t in enumerate(pages, 1) if SUMMARY.search(t[:600])}
    out = {p: [] for p in titled}
    for page, said in runs.items():
        others, twice = collections.Counter(), 0
        for grams in said:
            there = collections.Counter(p for g in grams for p in where[g] if p != page)
            there = [p for p, n in there.items() if 2 * n >= len(grams)]
            twice += bool(there)
            others.update(there)
        if len(said) >= 5 and twice >= 0.6 * len(said):
            out[page] = sorted(p for p, _ in others.most_common(4))
    # of two pages that repeat each other the later one is the full text, unless it is a summary
    return {
        p: o
        for p, o in out.items()
        if p in titled or any(q not in titled and (q > p or q not in out) for q in o)
    }


class About:
    """What the pages of a document are about: how rare each word and name is in it, and how near
    a text is to a group of pages."""

    def __init__(self, pages):
        self.words = [set(words(t)) for t in pages]
        self.names = [names_in(t) for t in pages]
        self.n = max(1, len(pages))
        self.on = collections.Counter(w for page in self.words for w in page)
        self.named = collections.Counter(
            f for page in self.names for f in {x for n in page for x in family(n)}
        )

    def of(self, nums):
        """{name or word: its weight} of a unit's pages: rare in the document, and on several of
        the unit's own pages, weighs most."""
        out, mine = {}, len(nums)
        names = collections.Counter(n for p in nums for n in self.names[p - 1])
        for name, k in names.items():
            for step, f in enumerate(family(name)):
                w = (1.5 + math.log(self.n / self.named[f])) * (0.5 + k / mine) / (1 + step)
                out["=" + f] = max(out.get("=" + f, 0), w)
        found = collections.Counter(w for p in nums for w in self.words[p - 1])
        for word, k in found.items():
            if self.on[word] <= max(2, RARE * self.n):
                out[word] = math.log(self.n / self.on[word]) * (0.5 + k / mine)
        return out


def nearness(weights, names, words):
    """How much of what a unit is about a text shares; 0 where it is a chance word."""
    # the drug by its own name, or by a class that either side names
    shared = [max(weights.get("=" + f, 0) for f in family(n)) for n in names]
    shared = [w for w in shared if w]
    rare = sorted((weights[w] for w in words if w in weights), reverse=True)[:6]
    if not shared and len(rare) < 2:
        return 0
    return sum(sorted(shared, reverse=True)[:4]) + 0.4 * sum(rare)


def short(text, most=SHOWN, what=None):
    """A text cut to `most` words: its beginning, or, of a warning, the words round the one that
    makes it one."""
    found = text.split()
    if len(found) <= most:
        return text
    m = WARNS[what].search(" ".join(found)) if what in WARNS else None
    at = len(" ".join(found)[: m.start()].split()) if m else 0
    start = at - most // 3 if at > most // 2 else 0
    start = max(0, min(start, len(found) - most))
    end = " ..." if start + most < len(found) else ""
    return ("... " if start else "") + " ".join(found[start : start + most]) + end


def says_it(new, chosen, what):
    """Whether a line of the same sort says a new one already. A warning only in the very same
    words: a wider one ("in renal failure", beside "in severe renal failure") is another."""
    if what in WARNS:
        return new == chosen
    lost = set(new) - set(chosen)
    return len(lost) <= 0.2 * len(set(new)) and not any(re.search(r"\d", w) for w in lost)


def choose(scored, room):
    """(lines, left, twice) of [(score, page, line, words, what it is)]: [(page, line)] that fit
    into `room` words, the best first; those of `scored` that did not fit; and {page: how many} that
    one of the same sort (a recommendation, a contraindication) says already. A claim, of no sort,
    is never such a repeat. Of a warning the line that stays gives the other pages."""
    out, left, twice = [], [], collections.Counter()
    for row in sorted(scored, key=lambda x: (-x[0], x[1], x[2])):
        _, page, line, has, what = row
        same = [o for o in out if what and o[3] == what and says_it(has, o[2], what)]
        if same and what in WARNS:
            if page != same[0][0]:
                same[0][4].add(page)
        elif same:
            twice[page] += 1
        elif len(line.split()) > room:
            left.append(row)
        else:
            room -= len(line.split())
            out.append((page, line, has, what, set()))
    also = [" (also p. %s)" % ", ".join(map(str, sorted(o[4]))) if o[4] else "" for o in out]
    return [(o[0], o[1] + x) for o, x in zip(out, also)], left, twice


def pages_named(pages, most=25):
    pages = sorted(pages)
    return ", ".join(map(str, pages[:most])) + (" and others" if len(pages) > most else "")


def left_over(left, twice=None):
    out = []
    if left:
        out.append(
            "- %d more, on p. %s: `search` finds them (the reader brief says how)"
            % (len(left), pages_named({row[1] for row in left}))
        )
    if twice:
        out.append(
            "- %d more that say nearly what a line above says, on p. %s"
            % (sum(twice.values()), pages_named(twice))
        )
    return out


def page_of(claim):
    """The page a claim cites, or None."""
    m = re.match(r"p\. (\d+)", claim.get("locator") or "")
    return int(m.group(1)) if m else None


def subtopics_of(doc, nums):
    out = ["\n" + SUBTOPICS]
    for s, label, points in doc.near:
        out.append("%s %s" % (s, label))
        out += ["  #%d %s" % (n, pc.decision_text(p)) for n, p in enumerate(points, 1)]
    return out


def held_claims(doc, nums):
    near = [c for c in doc.held if nums[0] - 1 <= (page_of(c) or -9) <= nums[-1] + 1]
    lines = ["- [%s] %s" % (c["point"], c["statement"]) for c in near]
    return ["\n" + HELD] + (lines or ["- none"])


def held_elsewhere(doc, nums):
    weights, scored = doc.about().of(nums), []
    for c in doc.held:
        page = page_of(c)
        if page is None or nums[0] - 1 <= page <= nums[-1] + 1:
            continue
        st = c["statement"]
        near = nearness(weights, names_in(st), set(words(st)))
        line = "- p. %d [%s] %s" % (page, c["point"], st)
        scored.append((near, page, line, (), None))
    chosen, left, _ = choose(scored, CLAIMS_ROOM)
    if not scored:
        return []
    return ["\n" + ELSEWHERE] + [line for _, line in chosen] + left_over(left)


def whole_document(doc, nums):
    """What other pages recommend and warn of on this unit's subjects, each with its page: first
    what withdraws or contraindicates its drugs, in room of their own."""
    weights, scored, own = doc.about().of(nums), [], set(nums)
    drugs, stops = doc.drugs(nums), {}
    for page, what, text, names, has in doc.says():
        near = 0 if page in own else nearness(weights, names, has)
        mine = names & drugs if what in STOPS and page not in own else ()
        if near or mine:
            near *= 0.5 if page in doc.repeated() else 1
            near *= 1.3 if what in GRAVE or page in doc.rows else 1
            near /= max(1, len(text.split()) / 40) ** 0.5
            mark = " (summary)" if page in doc.repeated() else ""
            cut = short(text, SHOWN_WARNING if mine else SHOWN, what)
            if mine and not names_in(cut) & mine:
                mark += " (%s)" % ", ".join(sorted(mine))
            line = "- p. %d%s [%s] %s" % (page, mark, what, cut)
            scored.append((near, page, line, telling(text), what))
            if mine:
                stops[scored[-1]] = mine
    if not scored:
        return []
    first, left, _ = choose(list(stops), WARNED)
    rest = [row for row in scored if row not in stops]
    chosen, left, twice = choose(rest + left, doc.room)
    unseen = collections.defaultdict(set)
    for row in left:
        for name in stops.get(row, ()):
            unseen[name].add(row[1])
    out = ["\n" + REST] + [line for _, line in first + chosen]
    if unseen:
        named = ("%s p. %s" % (n, pages_named(p, len(p))) for n, p in sorted(unseen.items()))
        out.append(
            "- NOT PRINTED, and each withdraws or contraindicates a drug of this unit: %s. Search"
            ' for each, as "<drug> contraindicated", before you write of it' % "; ".join(named)
        )
    return out + left_over([row for row in left if row not in stops], twice)


def repeats(doc, nums):
    mine = [p for p in nums if p in doc.repeated()]
    lines = []
    for p in mine:
        there = ", ".join(map(str, doc.repeated()[p]))
        said = "says what p. %s says" % there if there else "an abstract, summary or key points"
        lines.append("- p. %d: %s" % (p, said))
    return ["\n" + REPEATS] + lines if mine else []


def page_before(doc, nums):
    prev = [p for p in range(1, nums[0]) if doc.pages[p - 1].strip()]
    if not prev:
        return []
    return [
        "\n---- END OF THE PAGE BEFORE (context only; write nothing from it)",
        " ".join(doc.pages[prev[-1] - 1].split()[-TAIL:]),
    ]


def notices(doc, nums):
    """Corrections printed elsewhere in the document, and signs that may be lost."""
    mine = [n for n in doc.notices if n.get("page") is None or n["page"] in nums]
    lines = [
        "- %s%s" % ("p. %d: " % n["page"] if n.get("page") is not None else "", n["text"])
        for n in mine
    ]
    return ["\n" + NOTICES] + lines if mine else []


BEFORE = [subtopics_of, held_claims, held_elsewhere, whole_document, repeats, page_before]
AFTER = [notices]


def own_pages(doc, nums):
    out = []
    for p in nums:
        out += ["\n" + PAGE % p, doc.pages[p - 1]]
        if doc.rows.get(p):
            out.append("-- recommendations of p. %d as read by the index (the page decides)" % p)
            out += ["* " + r for r in doc.rows[p]]
    return out


def unit_text(doc, unit, of, nums):
    """(the text of a unit, the words of it that are not its own pages')."""
    lines, more = ["UNIT %s of %d | %s" % (unit, of, doc.tag)], 0
    for section in BEFORE + [own_pages] + AFTER:
        found = section(doc, nums)
        lines += found
        more += 0 if section is own_pages else pc.n_words("\n".join(found))
    return "\n".join(lines) + "\n", more
