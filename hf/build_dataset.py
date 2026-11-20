"""Builds the published dataset from the ranker's training examples (work/examples/pdnc-*.jsonl, prep/build_examples.py).

    python3 hf/build_dataset.py OUT_DIR

Writes OUT_DIR/data/{train,validation,test}.jsonl, split by book exactly as run v3 was trained (runs/v3/config.json):
16 novels to train, The Age of Innocence to validate and set the threshold, and Pride and Prejudice, Hard Times and
Oliver Twist to test. Only PDNC's 20 novels used in training are included: the 8 PDNC novels whose authors may still
be under copyright in the EU were never downloaded (LICENCES.md), and the harness book is left out (its labels are
not PDNC's). Fields are normalised for Arrow: mentions and facts become lists of records, facts are floats.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FACTS = ["named_inside", "tag_adjacent", "same_line", "distance", "rules_choice",
         "turn_own", "turn_prev1", "turn_prev2", "turn_next1", "turn_next2", "addressed_before", "addressed_in_turn"]


def record(d):
    return {
        "book": d["book"].removeprefix("pdnc-"),
        "chapter": d["chapter"],
        "window": d["window"],
        "text": d["text"],
        "roster": d["roster"],
        "mentions": [{"name": i, "start": s, "end": e} for i, s, e in d["mentions"]],
        "spans": [
            {
                "span_id": s["span_id"],
                "start": s["start"],
                "end": s["end"],
                "paragraph": s["para"],
                "speaker": s["speaker"],
                "gold": s["gold"],
                "rules": s["rules"],
                "rules_label": s["rules_label"],
                "facts": [{"name": int(k), "values": [float(x) for x in v]} for k, v in sorted(s["facts"].items(), key=lambda kv: int(kv[0]))],
            }
            for s in d["spans"]
        ],
    }


def main():
    out = pathlib.Path(sys.argv[1])
    splits = json.loads((ROOT / "runs/v3/config.json").read_text())["splits"]
    (out / "data").mkdir(parents=True, exist_ok=True)
    stats = {}
    for split, books in (("train", splits["train"]), ("validation", splits["valid"]), ("test", splits["test"])):
        rows = 0
        spans = 0
        with (out / "data" / f"{split}.jsonl").open("w") as f:
            for book in books:
                if not book.startswith("pdnc-"):
                    continue
                for line in (ROOT / "work/examples" / f"{book}.jsonl").read_text().splitlines():
                    d = json.loads(line)
                    for s in d["spans"]:
                        assert len(s["facts"]) == 0 or all(len(v) == len(FACTS) for v in s["facts"].values())
                    f.write(json.dumps(record(d), ensure_ascii=False) + "\n")
                    rows += 1
                    spans += len(d["spans"])
        stats[split] = {"books": [b.removeprefix("pdnc-") for b in books if b.startswith("pdnc-")], "scenes": rows, "spans": spans}
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
