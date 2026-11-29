"""Python port of Cast 1.9.0's description finder (src/descriptions.rs at 942e59f).

Unnamed speakers ("the nurse", "the old woman") as Cast's `cast.mentions` emits them under the
English speaker-ranker profiles: a determiner, at most two modifier words, a role noun. `find` and
`key` reproduce Rust's `descriptions::find` and `descriptions::key`, with the capital rule of
f34ddc7. Offsets are in characters, as in Cast's scenes. Standard library only.
"""
from __future__ import annotations

import re

from _rust_word import RANGES as _WORD_RANGES

# The adjectives a key keeps before its noun; any other adjective is dropped.
AGE_SIZE = (
    "old",
    "young",
    "little",
    "elder",
    "younger",
    "tall",
    "fat",
    "thin",
    "stout",
)

# gender.rs FEMALE_NOUNS / MALE_NOUNS, as in Cast 1.9.0.
FEMALE_NOUNS = (
    "sister",
    "daughter",
    "mother",
    "wife",
    "aunt",
    "niece",
    "queen",
    "princess",
    "duchess",
    "countess",
    "lady",
    "woman",
    "girl",
    "widow",
    "grandmother",
    "stepmother",
    "mistress",
    "sœur",
    "soeur",
    "fille",
    "mère",
    "femme",
    "tante",
    "nièce",
    "reine",
    "princesse",
    "duchesse",
    "comtesse",
    "baronne",
    "marquise",
    "dame",
    "veuve",
    "grand-mère",
    "demoiselle",
)
MALE_NOUNS = (
    "brother",
    "son",
    "father",
    "husband",
    "uncle",
    "nephew",
    "king",
    "prince",
    "duke",
    "earl",
    "lord",
    "man",
    "boy",
    "gentleman",
    "widower",
    "grandfather",
    "stepfather",
    "frère",
    "frere",
    "fils",
    "père",
    "mari",
    "oncle",
    "neveu",
    "roi",
    "duc",
    "comte",
    "baron",
    "marquis",
    "homme",
    "garçon",
    "veuf",
    "grand-père",
)

# descriptions.rs OTHER_ROLES: roles beyond those that also say a gender. Anaphora ("the other",
# "a voice", "a person") is never a role noun.
OTHER_ROLES = (
    "nurse",
    "doctor",
    "stranger",
    "servant",
    "clerk",
    "cook",
    "child",
    "officer",
    "visitor",
    "attendant",
    "orderly",
    "guard",
    "jailer",
    "porter",
    "driver",
    "keeper",
    "physician",
    "surgeon",
    "professor",
    "inspector",
    "detective",
    "traveller",
    "traveler",
    "croupier",
    "undertaker",
    "mariner",
    "robber",
    "thief",
    "matron",
    "beadle",
    "waiter",
    "landlord",
    "landlady",
    "constable",
    "policeman",
    "coachman",
    "butler",
    "maid",
    "housemaid",
    "guy",
)

ROLE_NOUNS = (*FEMALE_NOUNS, *MALE_NOUNS, *OTHER_ROLES)

# Unicode White_Space, as Rust's `\s` and `split_whitespace` read it (Python's `\s` adds \x1c-\x1f).
_WS_CHARS = "\t\n\x0b\x0c\r \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000" + "".join(map(chr, range(0x2000, 0x200B)))
_S = f"[{re.escape(_WS_CHARS)}]"
# Rust's `\w` and `\b` are Unicode (combining marks are word characters); Python's differ, so the
# word class is the table generated from the regex crate, and `\b` is a lookaround on it. Each
# `\b` here sits next to a word character (the determiner's first letter, the noun's last).
_W = "".join(f"\\U{a:08x}-\\U{b:08x}" for a, b in _WORD_RANGES)
_NOT_AFTER_WORD = f"(?<![{_W}])"
_NOT_BEFORE_WORD = f"(?![{_W}])"
_DETERMINER = rf"{_NOT_AFTER_WORD}(?:the|a|an|this|that){_S}+"
_MODIFIERS = rf"(?:[a-z][{_W}\-]*,?{_S}+){{0,2}}"


def _nouns() -> str:
    """ROLE_NOUNS as one alternation, longest (in bytes, as Rust counts) first."""
    nouns = sorted(ROLE_NOUNS, key=lambda n: -len(n.encode()))
    return "|".join(re.escape(n) for n in nouns)


_PATTERN = re.compile(rf"{_DETERMINER}(?P<mods>{_MODIFIERS})(?P<noun>{_nouns()}){_NOT_BEFORE_WORD}", re.IGNORECASE)


def capitalised(phrase: str) -> bool:
    """Whether a word after the determiner starts with a capital ("the Invisible Man" is a name)."""
    return any(w[0].isupper() for w in re.split(_S + "+", phrase.strip(_WS_CHARS))[1:] if w)


def find(block_text: str, dialogue: list[tuple[int, int]]) -> list[tuple[int, int, str]]:
    """Each description in `block_text` outside the `dialogue` ranges: (start, end, key), the range
    starting at the kept adjective if any, else at the noun.

    This is Rust's `descriptions::find` alone. Cast's mention set is smaller: `cast.mentions` also drops
    a description that overlaps a name mention or lies outside every segmentation span of its block.
    A caller that wants Cast's set must pass the result through `filter_like_cast`."""
    narration = []
    frm = 0
    for qs, qe in sorted(dialogue, key=lambda r: r[0]):
        if qs > frm:
            narration.append((frm, qs))
        frm = max(frm, qe)
    if frm < len(block_text):
        narration.append((frm, len(block_text)))
    out = []
    for ps, pe in narration:
        if pe > len(block_text):  # Rust's `get` yields None past the end: the part is skipped
            continue
        text = block_text[ps:pe]
        for c in _PATTERN.finditer(text):
            if capitalised(c.group(0)):
                continue
            mods, noun = c.span("mods"), c.span("noun")
            last = c.group("mods").rstrip(_WS_CHARS)
            i = max((last.rfind(ch) for ch in _WS_CHARS), default=-1)
            adjective = i + 1 if i >= 0 else 0
            word = last[adjective:]
            start = mods[0] + adjective if word and word.lower() in AGE_SIZE else noun[0]
            out.append((ps + start, ps + noun[1], text[start:noun[1]].lower()))
    return out


def filter_like_cast(
    found: list[tuple[int, int, str]],
    name_ranges: list[tuple[int, int]],
    spans: list[tuple[int, int]],
) -> list[tuple[int, int, str]]:
    """Cast's filter on `find`'s result for one block (rules.rs `mentions_indexed`): a description
    never overlaps a name mention ("this Nurse" is the name "Nurse") and lies inside one
    segmentation span. All ranges are character offsets of the same block."""
    return [
        (s, e, k)
        for s, e, k in found
        if not any(ns < e and s < ne for ns, ne in name_ranges)
        and any(ss <= s and e <= se for ss, se in spans)
    ]


def key(phrase: str) -> str | None:
    """The key of the first description in `phrase`, as `find` gives it; None when it holds none."""
    found = find(phrase, [])
    return found[0][2] if found else None
