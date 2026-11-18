"""Write real scenes as input tensors for the phone benchmark (bench/android/ranker_bench.c).

    .venv/bin/python bench/export_scenes.py --run runs/v3 --model int8 --book pdnc-PrideAndPrejudice --count 40

Takes the first `--count` scenes with dialogue from a test book, in book order, and writes each as
work/bench/scenes/scene-NNNN.bin (the format is in ranker_bench.c). The token ids come from book
text, so the files stay in the ignored work/ folder.

It also runs the same model with ONNX Runtime on the Mac and writes work/bench/expected.json: each
scene's line count and the sum of its output logits. The phone should print the same sums, to within
8-bit rounding.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "compress"))
import onnx_ranker as ox  # noqa: E402

TYPES = {"float32": 1, "int64": 7}


def write_scene(path: Path, feed: dict, lines: int):
    with path.open("wb") as f:
        f.write(b"WBRS" + struct.pack("<III", 1, lines, len(ox.INPUTS)))
        for name in ox.INPUTS:
            arr = feed[name]
            f.write(struct.pack("<I", len(name)) + name.encode())
            f.write(struct.pack("<II", TYPES[str(arr.dtype)], arr.ndim))
            f.write(struct.pack(f"<{arr.ndim}q", *arr.shape))
            f.write(arr.astype(arr.dtype.newbyteorder("<"), copy=False).tobytes())


def main():
    import onnxruntime as ort
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", default="runs/v3")
    ap.add_argument("--model", default="int8")
    ap.add_argument("--book", default="pdnc-PrideAndPrejudice")
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--out", default=str(ROOT / "work/bench"))
    a = ap.parse_args()
    run, out = Path(a.run), Path(a.out)
    (out / "scenes").mkdir(parents=True, exist_ok=True)
    cfg = json.loads((run / "config.json").read_text())
    tok = ox.rk.AutoTokenizer.from_pretrained(ox.rk.BASE)
    model = run / "onnx" / f"ranker-{a.model}.onnx"
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    sess = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
    expected, n = {"model": str(model), "book": a.book, "scenes": {}}, 0
    for ex in ox.rk.load(a.book):
        e = ox.rk.Encoded(ex, tok, cfg["max_len"])
        if not e.spans:
            continue
        feed = {k: v.numpy() for k, v in ox.tensors(e).items()}
        name = f"scene-{n:04d}.bin"
        write_scene(out / "scenes" / name, feed, len(e.spans))
        logits = sess.run(None, feed)[0]
        expected["scenes"][name] = {"lines": len(e.spans), "tokens": int(feed["input_ids"].shape[1]),
                                    "logit_sum": round(float(logits.astype("float64").sum()), 4)}
        n += 1
        if n == a.count:
            break
    (out / "expected.json").write_text(json.dumps(expected, indent=1) + "\n")
    lines = sum(s["lines"] for s in expected["scenes"].values())
    print(f"wrote {n} scenes ({lines} lines) to {out / 'scenes'} and {out / 'expected.json'}")


if __name__ == "__main__":
    main()
