# SPDX-License-Identifier: MIT
"""A checker's verdict lines for tests: a confirmed dose, threshold or figure with the reading its
brief asks for (issue #840), made from the claim itself."""

from examples import cme

SIGNS = {"<=": "\u2264", ">=": "\u2265"}
WHO = "the people the claim names"


def reading_of(claim):
    """The reading of a checker who read on the page what `claim` says."""
    text = cme._in_digits(claim["statement"])
    figures = [
        {
            "n": text[slice(*x["span"])],
            "sign": SIGNS.get(x["sign"], x["sign"]),
            "unit": " per ".join(x["unit"]),
        }
        for x in cme.reading_numbers(text)
    ]
    return {"figures": figures, "who": WHO}


def verdict_line(claim, verdict="confirmed", **more):
    out = dict({"id": claim["id"], "verdict": verdict}, **more)
    if verdict == "confirmed" and cme.claim_needs_signature(claim):
        out.setdefault("reading", reading_of(claim))
    return out
