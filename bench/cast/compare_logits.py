"""Compares two logits files in phase 2's runner format (per scene: u32 name length, name, u32 rows, u32 cols,
float32 [rows, cols]), scene by scene, by name. A name may appear more than once in the second file (a scene run
again after a bucket swap); each occurrence is compared.

    python bench/cast/compare_logits.py REFERENCE NEW [--json OUT]
"""

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np


def read(path):
    out = []
    b = Path(path).read_bytes()
    i = 0
    while i < len(b):
        (n,) = struct.unpack_from("<I", b, i)
        name = b[i + 4 : i + 4 + n].decode()
        rows, cols = struct.unpack_from("<II", b, i + 4 + n)
        i += 12 + n
        x = np.frombuffer(b, "<f4", rows * cols, i).reshape(rows, cols)
        i += 4 * rows * cols
        out.append((name, x))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reference")
    ap.add_argument("new")
    ap.add_argument("--json")
    a = ap.parse_args()
    ref = dict(read(a.reference))
    new = read(a.new)
    seen, identical, differ, shape, missing, worst, repeats = set(), 0, [], 0, [], 0.0, 0
    for name, x in new:
        if name in seen:
            repeats += 1
        seen.add(name)
        r = ref.get(name)
        if r is None:
            missing.append(name)
        elif r.shape != x.shape:
            shape += 1
        elif r.tobytes() == x.tobytes():
            identical += 1
        else:
            d = float(np.abs(r.astype(np.float64) - x).max())
            differ.append((name, d))
            worst = max(worst, d)
    summary = {
        "reference": a.reference,
        "new": a.new,
        "scenes in reference": len(ref),
        "records in new": len(new),
        "repeated records (after a swap back)": repeats,
        "reference scenes not run": len(set(ref) - seen),
        "bit-identical": identical,
        "different": len(differ),
        "max |logit difference|": worst,
        "shape mismatches": shape,
        "not in reference": len(missing),
        "first differences": sorted(differ, key=lambda t: -t[1])[:10],
    }
    print(json.dumps(summary, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(summary, indent=1) + "\n")
    return 0 if identical == len(new) and not set(ref) - seen else 1


if __name__ == "__main__":
    sys.exit(main())
