"""Phase 2, item 5 of the margin revisited (owner, 2026-11-19): what the disagreements with v3 are, and how large.

    python3 eval/item5_revisit.py                # writes eval/results/item5-revisit.json

Item 5 (docs/phase-2.md): "the same named answer, or both 'unknown', on at least 99% of the test-novel lines, at the
PyTorch model's threshold". For each build with predictions in runs/<name>/, against runs/v3 at 0.977:
- the kinds of disagreement: different names (both name someone) and crossings (one names, the other says unknown);
- agreement per book and pooled over the three test novels (Pride and Prejudice, Hard Times, Oliver Twist), with and
  without the harness book (which is not a novel);
- v3 against itself when only its threshold moves, over the range the protocol's rule gave the HTP builds;
- the standard error of a 1% disagreement rate at each line count.
Reads predictions only; no model runs.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAU = 0.977
NOVELS = ["pdnc-PrideAndPrejudice", "pdnc-HardTimes", "pdnc-OliverTwist"]
TEST = NOVELS + ["harness-en12"]
BUILDS = {
    "v3-onnx-int8": "CPU, dynamic int8 (failed the margin)",
    "v3-htp-w8a16sim": "HTP simulation, 16-bit residual stream",
    "v3-htp-phone": "phone, min-max weights (55ea70a)",
    "v3-htp-phone-w-percentile": "phone, percentile weights (fix 1, e0e37a2)",
    "v3-htp-phone-g-split": "phone, g split (b7fb6b1)",
    "v3-sim-ceiling-w16": "simulation, exact weights and 16-bit activations (fix 2's ceiling)",
}


def load(run, book):
    return {r["span_id"]: r for r in map(json.loads, (ROOT / "runs" / run / f"pred-{book}.jsonl").read_text().splitlines())}


def answer(r, tau):
    if r["rules_name"]:
        return r["rules_name"]
    return r["name"] if r["name"] is not None and r["p_name"] >= tau else None


def compare(base, other, tau_base=TAU, tau_other=TAU):
    n = names = cross = 0
    for s, r in base.items():
        if s not in other:
            continue
        a, b = answer(r, tau_base), answer(other[s], tau_other)
        n += 1
        if a != b:
            if a is not None and b is not None:
                names += 1
            else:
                cross += 1
    return n, names, cross


def main():
    v3 = {b: load("v3", b) for b in TEST}
    out = {"threshold": TAU, "builds": {}, "v3 against itself": {}, "standard error of a 1% rate (points)": {}}
    for run, what in BUILDS.items():
        o = {b: load(run, b) for b in TEST}
        per = {b: dict(zip(("lines", "different names", "crossings"), compare(v3[b], o[b]))) for b in TEST}
        for b in TEST:
            per[b]["same answers"] = round(1 - (per[b]["different names"] + per[b]["crossings"]) / per[b]["lines"], 5)

        def pooled(books):
            n = sum(per[b]["lines"] for b in books)
            d = sum(per[b]["different names"] + per[b]["crossings"] for b in books)
            return {"lines": n, "same answers": round(1 - d / n, 5)}

        out["builds"][run] = {"what": what, "per book": per, "three test novels pooled": pooled(NOVELS),
                              "with the harness book": pooled(TEST)}
    for t in (0.972, 0.974, 0.975, 0.976, 0.978, 0.979, 0.981, 0.982):
        per = {b: compare(v3[b], v3[b], TAU, t) for b in TEST}
        n = sum(per[b][0] for b in NOVELS)
        out["v3 against itself"][f"{t:.3f}"] = {
            "changed answers, per book": {b: round((per[b][1] + per[b][2]) / per[b][0], 5) for b in TEST},
            "changed answers, three test novels pooled": round(sum(per[b][1] + per[b][2] for b in NOVELS) / n, 5)}
    for n in sorted({len(v3[b]) for b in TEST} | {sum(len(v3[b]) for b in NOVELS)}):
        out["standard error of a 1% rate (points)"][str(n)] = round(100 * math.sqrt(0.01 * 0.99 / n), 3)
    path = ROOT / "eval/results/item5-revisit.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    for run, r in out["builds"].items():
        print(f"{run:28s} three novels {100 * r['three test novels pooled']['same answers']:.2f}%  different names "
              f"{sum(p['different names'] for p in r['per book'].values())}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
