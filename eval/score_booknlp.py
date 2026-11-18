"""Score BookNLP's quote attributions on Cast's labelled English dialogue spans, as cast-eval/score.py does.

Standard library only; run with any Python 3.10+ after eval/run_booknlp.py:

    python3 eval/score_booknlp.py

1. Each Cast dialogue span is placed in the book file by byte position: a Cast block id carries the
   block's byte offset in the book (`reading-raw-<offset>-<hash>`), its text is the book's text with
   line breaks as spaces, and a span's range is in bytes within its block.
2. Each BookNLP quotation is placed by its first and last tokens (BookNLP gives character offsets,
   converted here to bytes).
3. A span takes the speaker of the BookNLP quotation that overlaps it most. A span that no quotation
   overlaps is silent, as is a quotation BookNLP gives no speaker.
4. A speaker is named by BookNLP's character: its most frequent proper-name mention. `EXTRA_NAMES` maps
   name forms that score.py's tables lack to the same people. A character with no proper-name mention
   ("his wife") names no one person: it counts as vague, and is reported apart.
5. Verdicts come from score.py's own `verdict()` (imported read-only), so right / wrong / vague / silent
   mean exactly what they mean there.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT.parent
CAST_EVAL = AI / "rune-whisperbook/integration/cast-eval"
BOOK = AI / "rune-whisperbook/integration/handoff-e2e/books/book_en_12.txt"
OUT = ROOT / "work/booknlp/out"

# BookNLP name forms that score.py's PEOPLE and TITLED tables do not list, mapped to the same people.
# Filled after looking at BookNLP's character list for this book; each entry is the person the name
# denotes in the novel, whoever the line was really spoken by.
EXTRA_NAMES: dict[str, str] = {}
UNNAMED = "(unnamed character)"


def load_score_module():
    sys.dont_write_bytecode = True  # never write __pycache__ into the read-only sibling repository
    spec = importlib.util.spec_from_file_location("cast_eval_score", CAST_EVAL / "score.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def align_block(raw: bytes, offset: int, text: bytes) -> list[int]:
    """Byte position in `raw` of each byte of a Cast block's text, plus its end."""
    if raw[offset:offset + len(text)].replace(b"\n", b" ") == text:
        return list(range(offset, offset + len(text) + 1))
    pos, j = [], offset  # whitespace differs (indented letters): walk both, letting runs of whitespace match
    for b in text:
        if b == 0x20:
            while raw[j] in b" \n\t\r" and raw[j + 1] in b" \n\t\r":
                j += 1
            if raw[j] in b" \n\t\r":
                pos.append(j)
                j += 1
                continue
        while raw[j] != b and raw[j] in b" \n\t\r":
            j += 1
        if raw[j] != b:
            raise ValueError(f"block at byte {offset} does not align with the book")
        pos.append(j)
        j += 1
    pos.append(j)
    return pos


def cast_spans(rules: dict, raw: bytes) -> dict[str, tuple[int, int, str]]:
    """span_id -> (start byte, end byte, chapter_id) in the book file, for every dialogue span."""
    blocks = {b["block_id"]: b for b in rules["blocks"]}
    aligned: dict[str, list[int]] = {}
    spans = {}
    for chapter in rules["chapters"]:
        for r in chapter["dialogue"]:
            block = blocks[r["block_id"]]
            if r["block_id"] not in aligned:
                offset = int(re.match(r"reading-raw-(\d+)-", r["block_id"]).group(1))
                aligned[r["block_id"]] = align_block(raw, offset, block["text"].encode())
            pos = aligned[r["block_id"]]
            start, end = pos[r["range"]["start"]], pos[r["range"]["end"] - 1] + 1
            got = " ".join(raw[start:end].decode().split())
            if got != " ".join(r["text"].split()):
                raise ValueError(f"{r['span_id']}: book text {got!r} differs from Cast's {r['text']!r}")
            spans[r["span_id"]] = (start, end, chapter["chapter_id"])
    return spans


def read_tsv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def booknlp_quotes(out: Path, book_id: str, text: str) -> tuple[list[tuple[int, int, int, str]], dict[int, str], dict]:
    """[(start byte, end byte, char_id, mention phrase)], char_id -> name, and diagnostics."""
    byte_at = [0]
    for ch in text:
        byte_at.append(byte_at[-1] + len(ch.encode()))
    tokens = read_tsv(out / f"{book_id}.tokens")
    bad = sum(text[int(t["byte_onset"]):int(t["byte_offset"])] != t["word"] for t in tokens)
    tok = {int(t["token_ID_within_document"]): (int(t["byte_onset"]), int(t["byte_offset"])) for t in tokens}

    proper: dict[int, Counter] = defaultdict(Counter)
    for e in read_tsv(out / f"{book_id}.entities"):
        if e["prop"] == "PROP" and e["cat"] == "PER":
            proper[int(e["COREF"])][" ".join(e["text"].split())] += 1
    names = {cid: c.most_common(1)[0][0] for cid, c in proper.items()}

    quotes = []
    for q in read_tsv(out / f"{book_id}.quotes"):
        s, e = tok[int(q["quote_start"])][0], tok[int(q["quote_end"])][1]
        cid = int(q["char_id"]) if q["char_id"] not in ("", "None") else -1
        quotes.append((byte_at[s], byte_at[e], cid, q["mention_phrase"]))
    return quotes, names, {"tokens": len(tokens), "tokens_misplaced": bad, "quotes": len(quotes)}


def booknlp_labels(span_ids, spans, quotes, names):
    """span_id -> label (None when silent), per-span detail rows, and matching counters."""
    labels, detail, extra = {}, [], Counter()
    for sid in span_ids:
        s, e, chapter = spans[sid]
        best = max(quotes, key=lambda q: min(e, q[1]) - max(s, q[0]))
        overlap = min(e, best[1]) - max(s, best[0])
        n_over = sum(min(e, q[1]) - max(s, q[0]) > 0 for q in quotes)
        name = None
        if overlap <= 0:
            label, how = None, "no BookNLP quotation"
        elif best[2] < 0:
            label, how = None, "quotation without speaker"
        else:
            name = names.get(best[2])
            label = EXTRA_NAMES.get(name, name) if name else UNNAMED
            how = f"char {best[2]} via '{best[3]}'"
        if n_over > 1:
            extra["spans_over_two_quotations"] += 1
        labels[sid] = label
        detail.append((sid, chapter, name or "", label or "", how))
    return labels, detail, extra


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT, help="BookNLP output folder")
    ap.add_argument("--id", default="book_en_12")
    ap.add_argument("--result", type=Path, default=ROOT / "eval/results/booknlp-en.json")
    ap.add_argument("--detail", type=Path, default=ROOT / "work/booknlp/score-detail.tsv")
    args = ap.parse_args()

    score = load_score_module()
    raw = BOOK.read_bytes()
    text = raw.decode("utf-8")
    rules = json.loads((CAST_EVAL / "out/en-rules.json").read_text())
    gold_by_chapter = json.loads((CAST_EVAL / "gold.json").read_text())["speakers"]["en"]
    gold = {sid: who for ch in gold_by_chapter.values() for sid, who in ch.items()}
    spans = cast_spans(rules, raw)
    quotes, names, diag = booknlp_quotes(args.out, args.id, text)

    labels, rows, extra = booknlp_labels(list(gold), spans, quotes, names)
    detail = [(sid, ch, gold[sid], name, label, how) for sid, ch, name, label, how in rows]

    rules_labels = score.from_measure("out/en-rules.json", "en")[0]
    rules_named = {s for s in gold if rules_labels.get(s)}
    timing_path = args.out / "timing.json"
    timing = json.loads(timing_path.read_text()) if timing_path.exists() else {}
    book_lines = sum(c["dialogue_spans"] for c in rules["chapters"])
    secs = timing["process_seconds"] / book_lines if timing else None

    def verdict(who, label):
        return "vague" if label == UNNAMED else score.verdict("en", who, label)

    def tally(lab, subset):
        counts = Counter({"right": 0, "wrong": 0, "vague": 0, "silent": 0})
        opened = Counter()
        unnamed = 0
        for s in subset:
            v = verdict(gold[s], lab.get(s))
            counts[v] += 1
            unnamed += lab.get(s) == UNNAMED
            if s not in rules_named:
                opened[v] += 1
        return {"spans": len(subset), **counts, "rules_left_open": sum(s not in rules_named for s in subset),
                "open_right": opened["right"], "open_wrong": opened["wrong"], "vague_unnamed_character": unnamed}

    merged = {s: rules_labels.get(s) or labels.get(s) for s in gold}
    report = {}
    for setup, lab in (("BookNLP 1.0.8 big", labels), ("rules first, then BookNLP 1.0.8 big", merged)):
        report[setup] = {**tally(lab, list(gold)), "seconds_per_line": round(secs, 3) if secs else None,
                         "refused_lines": 0,
                         "per_chapter": {ch: tally(lab, list(ids)) for ch, ids in gold_by_chapter.items()}}
    unmapped = sorted({lab for lab in labels.values() if lab and lab != UNNAMED
                       and lab not in score.VAGUE and not (score.PEOPLE["en"].get(lab) or score.TITLED.get(lab))})
    report["notes"] = {
        "seconds_per_line": f"BookNLP processing time for the whole 12-chapter book divided by its {book_lines} "
                           "Cast dialogue spans; model loading excluded" if timing else "no timing.json",
        "timing": timing,
        "booknlp_output": diag,
        "matching": dict(extra),
        "labels_not_in_score_py_tables": unmapped,
        "extra_names": EXTRA_NAMES,
    }
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    args.detail.parent.mkdir(parents=True, exist_ok=True)
    with args.detail.open("w", encoding="utf-8") as f:
        f.write("span_id\tchapter\tgold\tbooknlp_name\tlabel\thow\tverdict\n")
        for sid, ch, who, name, label, how in detail:
            f.write(f"{sid}\t{ch}\t{who}\t{name}\t{label}\t{how}\t{verdict(who, label or None)}\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
