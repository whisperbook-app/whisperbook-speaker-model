"""Run Whisperbook's frozen Document and Cast processors on a book, as the Android app does.

This is cast-eval's measure.py (rules profile) generalised to any text file. The steps:
- Document captures, extracts and prepares the book.
- Cast segments each chapter and finds its mentions, reconciles the candidates once, then
  attributes every chapter under the `default` (rules) profile.

The output is one JSON file per book, holding:
- every block (id, role, text);
- every chapter's spans, with their kind, block and byte range;
- Cast's mentions, with block, byte range, text, kind and candidate;
- the reconciled candidates;
- the rules' decision for each dialogue span.

It runs natively (the frozen binaries are macOS arm64), with the interpreter that has wbhost's
dependencies:

    PYTHONDONTWRITEBYTECODE=1 ../whisperbook-contracts/.venv/bin/python prep/cast_books.py \
        --text data/pdnc/data/Emma/novel_text.txt --name pdnc-Emma

It only reads the sibling repositories; their files are imported, never written.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
AI = ROOT.parent
RUNE_WHISPERBOOK_DIR = Path(os.environ.get("RUNE_WHISPERBOOK_DIR") or AI / "rune-whisperbook")
sys.path.insert(0, str(RUNE_WHISPERBOOK_DIR / "integration/handoff-e2e"))
os.environ.setdefault("WB_BIN_DIR", str(AI / "wb-worktrees/.frozen-bins/r17"))

from wbhost import Findings, Host  # noqa: E402


def profile_entry(binary, operation, profile_id):
    proc = subprocess.run([str(binary), "describe"], capture_output=True, text=True, check=True)
    desc = json.loads(proc.stdout)
    op = next(o for o in desc["operations"] if o["operation_id"] == operation)
    entry = next(p for p in op["profiles"] if p["profile_id"] == profile_id)
    return {k: v for k, v in entry.items() if k not in ("languages", "features")}


def output(result, schema_id):
    if not result["ok"]:
        raise RuntimeError(f"{schema_id}: {result.get('error')}")
    return next(o for o in result["outputs"] if o["schema_id"] == schema_id)


def run(text_path: Path, name: str, work: Path, language: str = "en") -> dict:
    host = Host(work, Findings())
    doc, cast = host.procs["document"], host.procs["cast"]
    doc_profile = profile_entry(doc.bin, "document.prepare", "default")
    rules = profile_entry(cast.bin, "cast.attribute", "default")
    started = time.monotonic()

    text = text_path.read_text(encoding="utf-8")
    cap = doc.execute("document.capture", {"content_utf8": text, "media_type": "text/plain",
                      "source_name": text_path.name, "language": language}, [], [], doc_profile, exact_grants=[])
    snap = output(cap, "whisperbook.source_snapshot")
    raw = output(doc.execute("document.extract", {"source_snapshot": snap}, [], [], doc_profile,
                             exact_grants=host.store.closure([snap])), "whisperbook.raw_book")
    reading = output(doc.execute("document.prepare", {"raw_book": raw, "language": language}, [], [], doc_profile,
                                 exact_grants=host.store.closure([raw])), "whisperbook.reading_book")
    book = host.store.json(reading)

    segs, mention_refs = [], []
    for ch in book["chapters"]:
        seg = output(cast.execute("cast.segment", {"reading_book": reading, "chapter_id": ch["chapter_id"]},
                                  [reading], [], rules), "whisperbook.segmentation")
        men = output(cast.execute("cast.mentions", {"reading_book": reading, "segmentation": seg},
                                  [reading, seg], [], rules), "whisperbook.mentions")
        segs.append(seg)
        mention_refs.append(men)
    cands_ref = output(cast.execute("cast.reconcile", {"mention_sets": mention_refs}, mention_refs, [], rules),
                       "whisperbook.cast_candidates")
    cands = host.store.json(cands_ref)
    candidate_of = {}
    for c in cands["candidates"]:
        for ev in c["evidence"]:
            candidate_of[(ev["mentions"]["sha256"], ev["mention_id"])] = c["candidate_id"]

    chapters = []
    for ch, seg, men in zip(book["chapters"], segs, mention_refs):
        spans = host.store.json(seg)["spans"]
        mentions = [dict(m, candidate_id=candidate_of.get((men["sha256"], m["mention_id"])))
                    for m in host.store.json(men)["mentions"]]
        grants = list(host.store.closure([reading, seg, cands_ref]))
        r = cast.execute("cast.attribute", {"reading_book": reading, "segmentation": seg, "cast_candidates": cands_ref},
                         [], [], rules, exact_grants=grants)
        decisions = {}
        if r["ok"]:
            att = host.store.json(output(r, "whisperbook.attribution"))
            decisions = {d["span_id"]: {"speaker_kind": d.get("speaker_kind"), "candidate_id": d.get("candidate_id")}
                         for d in att["decisions"]}
        chapters.append({"chapter_id": ch["chapter_id"], "title": ch.get("title"), "block_ids": ch["block_ids"],
                         "spans": spans, "mentions": mentions, "rules": decisions,
                         "attribute_ok": r["ok"], "attribute_error": r.get("error")})

    return {
        "name": name, "source": str(text_path.relative_to(ROOT)) if text_path.is_relative_to(ROOT) else str(text_path),
        "cast_binary": str(cast.bin), "profile": rules, "seconds": round(time.monotonic() - started, 2),
        "blocks": [{"block_id": b["block_id"], "role": b["role"], "text": b["text"]} for b in book["blocks"]],
        "chapters": chapters,
        "candidates": {c["candidate_id"]: c["labels"] for c in cands["candidates"]},
        "findings": [str(f) for f in getattr(host.findings, "items", [])][:50],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--text", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "work/cast")
    a = ap.parse_args()
    out = a.out_dir / f"{a.name}.json"
    result = run(a.text.resolve(), a.name, a.out_dir / "stores" / a.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False))
    n_dia = sum(1 for c in result["chapters"] for s in c["spans"] if s["kind"] == "dialogue")
    named = sum(1 for c in result["chapters"] for d in c["rules"].values() if d["speaker_kind"] == "candidate")
    print(f"{a.name}: {len(result['chapters'])} chapters, {n_dia} dialogue spans, rules named {named}, "
          f"{len(result['candidates'])} candidates, {result['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
