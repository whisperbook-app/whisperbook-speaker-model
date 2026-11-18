"""Mark each PDNC novel's chapter markers so Whisperbook's Document finds the chapters.

Document starts a chapter at a paragraph beginning with "# ", "Chapter " or "Chapitre "; Gutenberg's
"CHAPTER II." or a lone "IV" match none of them. As in rune-whisperbook's handoff-e2e/books_text.py,
every marker paragraph gets "# " in front; nothing else changes. A marker is a paragraph of under 120
characters starting with CHAPTER, Chapter, BOOK, Book, PART, Part or STAVE, or a lone roman numeral.

Writes work/texts/pdnc-<Novel>.txt and pdnc-<Novel>.json, which holds `inserted_at`: the original
offsets where "# " (2 bytes) was inserted, so PDNC's quotation offsets can be moved to the new text.
Standard library only; runs in Docker (see prep/README.md).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(r"(?:CHAPTER|Chapter|BOOK|Book|PART|Part|STAVE)\b.{0,110}|[IVXLC]+\.?", re.S)


def paragraphs(text: str):
    """(start offset of the first non-space character, stripped paragraph), split on blank lines."""
    pos = 0
    for sep in [*re.finditer(r"\n\s*\n", text), None]:
        end = sep.start() if sep else len(text)
        para = text[pos:end]
        if para.strip():
            yield pos + len(para) - len(para.lstrip()), para.strip()
        if sep:
            pos = sep.end()


def chapterize(text: str) -> tuple[str, list[int]]:
    out, inserted, pos = [], [], 0
    for start, para in paragraphs(text):
        if MARKER.fullmatch(para) and not para.startswith("# "):
            out.append(text[pos:start])
            out.append("# ")
            inserted.append(start)
            pos = start
    out.append(text[pos:])
    return "".join(out), inserted


def shift(offset: int, inserted: list[int]) -> int:
    """An original offset's position in the chapterized text."""
    return offset + 2 * sum(1 for at in inserted if at <= offset)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pdnc", type=Path, default=ROOT / "data/pdnc/data")
    ap.add_argument("--out", type=Path, default=ROOT / "work/texts")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for d in sorted(p for p in a.pdnc.iterdir() if p.is_dir()):
        text = (d / "novel_text.txt").read_text(encoding="utf-8")
        new, inserted = chapterize(text)
        assert len(new) == len(text) + 2 * len(inserted)
        (a.out / f"pdnc-{d.name}.txt").write_text(new, encoding="utf-8")
        (a.out / f"pdnc-{d.name}.json").write_text(json.dumps({"source": f"data/pdnc/data/{d.name}/novel_text.txt",
                                                               "inserted_at": inserted}))
        print(f"{d.name}: {len(inserted)} chapter markers")


if __name__ == "__main__":
    main()
