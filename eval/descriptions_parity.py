"""Does prep/descriptions.py give Cast 1.9.0's descriptions? A replay of `cast.mentions` through Cast's CLI.

    python3 eval/descriptions_parity.py --cast <frozen 1.9.0 binary> [--book pdnc-TheGambler ...]

The requests `prep/cast_books.py` recorded (work/cast/stores/<book>/transcript/) are sent again under
profile `en-speaker-ranker-v1`, mentions only: description mentions are emitted under the ranker
profiles only. For every chapter, `descriptions.find` runs on each source block with the
segmentation's dialogue spans, the result goes through `descriptions.filter_like_cast` (Cast's
`mentions_indexed` filter: no overlap with a name mention, inside one span), and compared with Cast's `description` mentions:
block, range and key (the mention's text, lowercased). Scratch stores of hard links live under
work/phase3/desc-<book>/. Prints counts only. Exit status 1 when any difference is found.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "prep"))
import descriptions  # noqa: E402
import phase3_parity as pp  # noqa: E402

SKIPPED_ROLES = {"heading", "note", "furniture"}  # Cast's cast_source_block


def books() -> list[str]:
    return sorted(p.stem for p in (ROOT / "work/examples").glob("*.jsonl") if p.stem != "summary")


def scratch(book: str) -> Path:
    src = ROOT / f"work/cast/stores/{book}/stores/cast/objects"
    store = ROOT / f"work/phase3/desc-{book}"
    objects = store / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        dst = objects / f.name
        if not dst.exists():
            os.link(f, dst)
    for f, ref in pp.ASSETS:
        dst = objects / ref["sha256"]
        if not dst.exists():
            os.link(f, dst)
    return store


def to_bytes(text: str):
    """Character offset -> byte offset, for Cast's ranges are UTF-8 byte offsets."""
    if text.isascii():
        return lambda c: c
    cum = [0]
    for ch in text:
        cum.append(cum[-1] + len(ch.encode()))
    return lambda c: cum[c]


def to_chars(text: str):
    if text.isascii():
        return lambda b: b
    at = {}
    pos = 0
    for i, ch in enumerate(text):
        at[pos] = i
        pos += len(ch.encode())
    at[pos] = len(text)
    return lambda b: at[b]


def compare_book(book: str, cast: Path, ort: str) -> Counter:
    store = scratch(book)
    objects = store / "objects"
    env = dict(os.environ, ORT_DYLIB_PATH=ort)
    transcript = sorted(glob.glob(str(ROOT / f"work/cast/stores/{book}/transcript/*cast.mentions.json")))
    n = Counter()
    reading = {}
    for k, f in enumerate(transcript):
        rec = json.loads(Path(f).read_text())
        req = rec["request"]
        req["execution_profile"] = pp.PROFILE
        req["input_artifacts"] = req["input_artifacts"] + pp.REFS
        result = pp.call(cast, store, env, req, f"m{k}")
        mset = json.loads((objects / pp.output(result, "whisperbook.mentions")["sha256"]).read_bytes())
        seg = json.loads((objects / req["payload"]["segmentation"]["sha256"]).read_bytes())
        rb_sha = req["payload"]["reading_book"]["sha256"]
        if rb_sha not in reading:
            reading[rb_sha] = json.loads((objects / rb_sha).read_bytes())
        rb = reading[rb_sha]
        blocks = {b["block_id"]: b for b in rb["blocks"]}
        chapter = next(c for c in rb["chapters"] if c["chapter_id"] == seg["chapter_id"])
        spans, dialogue = {}, {}
        for s in seg["spans"]:
            spans.setdefault(s["block_id"], []).append((s["range"]["start"], s["range"]["end"]))
            if s["kind"] == "dialogue":
                dialogue.setdefault(s["block_id"], []).append((s["range"]["start"], s["range"]["end"]))
        names, cast_desc = {}, set()
        for m in mset["mentions"]:
            r = (m["range"]["start"], m["range"]["end"])
            if m["kind"] == "name":
                names.setdefault(m["block_id"], []).append(r)
            elif m["kind"] == "description":
                cast_desc.add((m["block_id"], r[0], r[1], m["text"].lower()))
                if m["text"] != blocks[m["block_id"]]["text"].encode()[r[0]:r[1]].decode():
                    n["mention text is not its block's slice"] += 1
        ours = set()
        for bid in chapter["block_ids"]:
            b = blocks[bid]
            if b["role"] in SKIPPED_ROLES or bid not in spans:
                continue
            text = b["text"]
            tb, tc = to_bytes(text), to_chars(text)
            dlg = [(tc(s), tc(e)) for s, e in dialogue.get(bid, [])]
            found = descriptions.find(text, dlg)
            n["found by find"] += len(found)
            kept = descriptions.filter_like_cast(
                found,
                [(tc(a), tc(b2)) for a, b2 in names.get(bid, [])],
                [(tc(a), tc(b2)) for a, b2 in spans[bid]],
            )
            n["dropped by filter_like_cast"] += len(found) - len(kept)
            for s, e, key in kept:
                ours.add((bid, tb(s), tb(e), key))
                if descriptions.key("the " + text[s:e]) != key:
                    n["key(phrase) differs from find's key"] += 1
        n["chapters"] += 1
        n["description mentions (Cast)"] += len(cast_desc)
        n["description mentions (port)"] += len(ours)
        n["only in Cast"] += len(cast_desc - ours)
        n["only in port"] += len(ours - cast_desc)
        if cast_desc != ours:
            for d in sorted(cast_desc ^ ours)[:3]:  # terminal only, while debugging
                print(f"  {book} {'cast' if d in cast_desc else 'port'} {d}", file=sys.stderr)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cast", type=Path, required=True)
    ap.add_argument("--book", action="append", help="default: the 20 PDNC books and harness-en12")
    ap.add_argument("--ort", default=next(iter(glob.glob(str(ROOT / ".venv/lib/python3*/site-packages/onnxruntime/capi/libonnxruntime*.dylib"))), ""))
    a = ap.parse_args()
    total = Counter()
    for book in a.book or books():
        n = compare_book(book, a.cast.resolve(), a.ort)
        total.update(n)
        diff = n["only in Cast"] + n["only in port"] + n["mention text is not its block's slice"] + n["key(phrase) differs from find's key"]
        print(f"{book}: chapters {n['chapters']}, description mentions {n['description mentions (Cast)']} "
              f"(port {n['description mentions (port)']}), differences {diff}", flush=True)
    diff = (total["only in Cast"] + total["only in port"] + total["mention text is not its block's slice"]
            + total["key(phrase) differs from find's key"])
    print(f"TOTAL: books {len(a.book or books())}, chapters {total['chapters']}, description mentions "
          f"{total['description mentions (Cast)']}, differences {diff}")
    sys.exit(1 if diff else 0)


if __name__ == "__main__":
    main()
