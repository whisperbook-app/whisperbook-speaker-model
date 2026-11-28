"""The CPU probe (compress/probe.py) next to the full models, through ONNX Runtime as Cast runs the CPU pack.

    .venv/bin/python bench/probe_time.py [--threads 4] [--runs 20] [--warmups 3]

Session options as Cast's `ranker.rs`: every graph optimisation, intra-op threads = Cast's THREADS (4), inter-op 1,
the CPU provider. All three take the same 1,024-token input (ids below the probe's 256, 700 real tokens):
- the probe, its weight inputs filled with random normals (seed 20261127, sigma 0.02), as Cast will;
- v3's static encoder for that bucket (runs/v3/htp/encoder-T1024-fp32.onnx: 22 layers, the GPU and NPU packs' graph);
- the CPU pack's graph (ranker-fp32.onnx: dynamic length, encoder and heads), for one span and two names.
Prints medians and the ratio full / probe. A Mac figure; the app's calibration comes from the phones.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
PROBE = ROOT / "work/probe"
ENCODER = ROOT / "runs/v3/htp/encoder-T1024-fp32.onnx"
PACK = ROOT / "work/hf/literary-speaker-attribution-ettin-150m/cpu/ranker-fp32.onnx"
T, N = 1024, 700


def session(path: Path, threads: int) -> ort.InferenceSession:
    o = ort.SessionOptions()
    o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    o.intra_op_num_threads, o.inter_op_num_threads = threads, 1
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


def timed(s: ort.InferenceSession, feed: dict, warmups: int, runs: int) -> list[float]:
    for _ in range(warmups):
        s.run(None, feed)
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        s.run(None, feed)
        out.append((time.perf_counter() - t) * 1e3)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--runs", type=int, default=20)
    p.add_argument("--warmups", type=int, default=3)
    a = p.parse_args()
    meta = json.loads((PROBE / "probe.json").read_text())
    rng = np.random.default_rng(meta["seed"])
    ids = rng.integers(0, meta["vocab"], (1, T), dtype=np.int32)
    bias = np.full((1, 1, 1, T), -40.0, np.float32)
    bias[..., :N] = 0.0
    probe_feed = {"input_ids": ids, "key_bias": bias}
    for name, shape in meta["weight_inputs"].items():
        probe_feed[name] = (rng.standard_normal(shape) * 0.02).astype(np.float32)
    pack_feed = {"input_ids": ids[:, :N].astype(np.int64)}
    one = np.zeros((1, N), np.float32)
    one[0, :10] = 0.1
    two = np.zeros((2, N), np.float32)
    two[:, 10:12] = 0.5
    pack_feed |= {"span_pool": one, "para_pool": one, "name_pool": two, "mention_pool": two,
                  "facts": np.zeros((1, 2, 12), np.float32), "has_mention": np.zeros((1, 2, 1), np.float32)}
    rows = []
    for label, path, feed in (("probe (1 layer, T=1024)", PROBE / meta["cpu_file"], probe_feed),
                              ("static encoder (22 layers, T=1024)", ENCODER, {"input_ids": ids, "key_bias": bias}),
                              (f"CPU pack (encoder and heads, n={N})", PACK, pack_feed)):
        t = time.perf_counter()
        s = session(path, a.threads)
        load = (time.perf_counter() - t) * 1e3
        ms = timed(s, feed, a.warmups, a.runs)
        rows.append((label, load, ms))
        print(f"{label:38s} load {load:7.0f} ms   median {statistics.median(ms):8.2f} ms   "
              f"min {min(ms):8.2f}   max {max(ms):8.2f}", flush=True)
    probe = statistics.median(rows[0][2])
    for label, _, ms in rows[1:]:
        print(f"{label:38s} / probe = {statistics.median(ms) / probe:.1f}")


if __name__ == "__main__":
    main()
