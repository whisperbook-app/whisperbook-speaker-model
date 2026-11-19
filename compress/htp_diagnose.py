"""Phase 2: which 16-bit activations cost the agreement with v3 in the HTP branch design, on non-test novels only.

    .venv/bin/python compress/htp_diagnose.py --run runs/v3                 # every set-up below, one process
    .venv/bin/python compress/htp_diagnose.py --run runs/v3 --only base,split

**Scenes (owner's decision, 2026-11-19: no design choice on the test novels).** Every scene with dialogue of The Age
of Innocence (validation) and every ninth of the 16 training novels, leaving out the 144 scenes the quantiser is
calibrated on. Agreement with v3 needs no labels. Pride and Prejudice, Dickens and the harness book are kept for the
final verdict on the phone.

**The simulation:** compress/htp_encoder.py's StaticEncoder with FakeQuant, the residual stream in fp32, and QAIRT's
own activation ranges for the 1,024 and 1,536 buckets (variant w-minmax; the 2,048 bucket keeps the simulation's own
min-max ranges). Each set-up is compared with v3 in fp32 on the same scenes: the answer at 0.977 with rules first,
as compress/onnx_ranker.py agree counts it, and the mean KL divergence of the candidate distribution.

**Set-ups:**
- base: activations in fp32 (a check: 100%), all activations at 16 bits, all but the GeGLU product `g`;
- kinds: one kind of activation left in fp32 ("all but"), and one kind alone at 16 bits ("only");
- layers: `g` alone at 16 bits, one layer at a time;
- split: all at 16 bits, with `g`'s massive channels in layers 7, 11 and 15 given their own 16-bit range, as the MLP
  outputs already are;
- with 8-bit weights: activations in fp32 (the weights' share alone), all at 16 bits, and the split, with min-max and
  with percentile weights (fix 1's two candidates).

Kinds (per layer): x attention input, qkv, q and k after rotary and scaling, s scores plus bias, p softmax, a attention
output, o Wo output; m MLP input, wi Wi output, gelu, g GeGLU product, mo MLP output (with its massive part).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "compress"))
import htp_encoder as he  # noqa: E402

rk = he.rk
KINDS = ["x", "qkv", "q", "k", "s", "p", "a", "o", "m", "wi", "gelu", "g", "mo"]
TAU = 0.977
EVERY = 9  # every ninth training scene
# The GeGLU product's massive channels (Wo's input), found on 6 validation scenes: layer 7 up to 3,797, layer 11 up to
# 4,222, layer 15 up to 6,018 / 1,537 / 795; every other channel of those layers stays under about 27.
G_MASSIVE = {7: [1029], 11: [1079], 15: [401, 15, 305]}


def split_tag(tag: str):
    m = re.fullmatch(r"([a-z]+)(\d+)(#massive)?", tag)
    return (m.group(1), int(m.group(2))) if m else (tag, -1)


class FQ(he.FakeQuant):
    """FakeQuant that rounds only the tags `keep(kind, layer)` allows."""

    def __init__(self):
        super().__init__()
        self.keep = lambda kind, layer: True

    def __call__(self, tag, x):
        if self.mode == "sim" and not self.keep(*split_tag(tag)):
            return x
        return super().__call__(tag, x)


def calibrate(fq, statics, feeds, dev, layers, split):
    """Activation ranges, with or without g's split: the simulation's own min-max over the calibration scenes, then
    QAIRT's per-bucket ranges where they exist (not for split tensors, which keep their two own ranges)."""
    fq.split_map = {f"g{i}": ch for i, ch in G_MASSIVE.items()} if split else {}
    fq.ranges, fq.bucket_ranges, fq.mode = {}, {}, "calib"
    with torch.no_grad():
        for T, fs in feeds.items():
            fq.T = T
            for feed in fs:
                statics[T](torch.from_numpy(feed["input_ids"]).to(dev), torch.from_numpy(feed["key_bias"]).to(dev))
    he.load_act_encodings(fq, "w-minmax", layers)
    return dict(fq.ranges), dict(fq.bucket_ranges), dict(fq.split_map)


def select_scenes(tok, max_len, exclude, dev):
    books = rk.SPLITS["valid"] + rk.SPLITS["train"]
    out, lines = [], {}
    for book in books:
        for i, ex in enumerate(rk.load(book)):
            if (book, i) in exclude:
                continue
            if book not in rk.SPLITS["valid"] and i % EVERY:
                continue
            e = rk.Encoded(ex, tok, max_len)
            if not e.spans:
                continue
            T, n, ids, bias = he.padded(e, tok.pad_token_id)
            R = len(ex["roster"])
            rules = [ex["roster"][s["rules"]] if s.get("rules") is not None else None for s in e.spans]
            out.append((e, T, n, ids.to(dev), bias.to(dev), R, ex["roster"], rules))
            lines[book] = lines.get(book, 0) + len(e.spans)
    return out, lines


@torch.no_grad()
def run_all(model, fq, statics, scenes):
    out = []
    for e, T, n, ids, bias, R, roster, rules in scenes:
        fq.T = T
        out.append(he.heads(model, statics[T](ids, bias)[0, :n].float().cpu(), e))
    return out


def compare(ref, got, scenes):
    same = lines = 0
    kl = 0.0
    for r, g, (e, T, n, ids, bias, R, roster, rules) in zip(ref, got, scenes):
        pr, pg = torch.softmax(r.float(), 1), torch.softmax(g.float(), 1)
        kl += float((pr * (torch.log(pr + 1e-12) - torch.log(pg + 1e-12))).sum())

        def answer(p, j):
            if rules[j]:
                return rules[j]
            if not R:
                return None
            b = int(torch.argmax(p[j, :R]))
            return roster[b] if float(p[j, b]) >= TAU else None

        for j in range(pr.shape[0]):
            same += answer(pr, j) == answer(pg, j)
            lines += 1
    return {"same_answer": round(same / lines, 5), "differ": lines - same, "lines": lines, "kl_mean": round(kl / lines, 6)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", default="runs/v3")
    ap.add_argument("--only", default="base,split,weights,kinds,layers")
    ap.add_argument("--calib", type=int, default=he.CALIB_SCENES)
    ap.add_argument("--out", default=str(ROOT / "eval/results/diagnose-activations-nontest.json"))
    a = ap.parse_args()
    parts = set(a.only.split(","))
    t0 = time.time()
    run = Path(a.run)
    model = he.load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    dev = torch.device("mps")
    L = len(model.enc.layers)
    fq = FQ()
    fq.groups = {"other"}  # the branch design: the residual stream (emb, hres, hout, final) stays in fp32 on the CPU
    fq.split_tags, fq.split_channels = {"mo7", "mo11", "mo15"}, he.MASSIVE_CHANNELS
    statics = {T: he.StaticEncoder(model.enc, T, fq).to(dev).eval() for T in he.BUCKETS}
    model.pair.cpu(), model.null.cpu()
    cals = {T: he.Calibration(T, tok, cfg["max_len"], a.calib) for T in he.BUCKETS}
    feeds = {T: c.feeds for T, c in cals.items()}
    exclude = {u for c in cals.values() for u in c.used}
    scenes, lines = select_scenes(tok, cfg["max_len"], exclude, dev)
    states = {False: calibrate(fq, statics, feeds, dev, L, split=False)}
    if parts & {"split", "weights"}:
        states[True] = calibrate(fq, statics, feeds, dev, L, split=True)
    fq.mode = "off"
    ref = run_all(model, fq, statics, scenes)
    fp32 = {k: v.detach().clone() for k, v in model.enc.state_dict().items()}
    print(f"{len(scenes)} scenes, {sum(lines.values())} lines; calibration scenes left out: {len(exclude)}; "
          f"set-up {time.time() - t0:.0f} s", flush=True)
    report = {"scenes": len(scenes), "lines": lines, "calibration scenes left out": len(exclude), "threshold": TAU,
              "g massive channels": G_MASSIVE, "results": {}}

    def measure(name, keep, split=False, weights=""):
        t1 = time.time()
        model.enc.load_state_dict(fp32)
        if weights:
            he.apply_weight_encodings(model.enc, ROOT / "work/htp/branches/dlc" / weights / "T1024")
        fq.ranges, fq.bucket_ranges, fq.split_map = (dict(x) for x in states[split])
        fq.mode, fq.keep = "sim", keep
        res = compare(ref, run_all(model, fq, statics, scenes), scenes)
        res.update(weights=weights or "exact", split_g=split)
        report["results"][name] = res
        print(f"{name:52s} same answers {res['same_answer'] * 100:7.3f}% ({res['differ']} differ)  "
              f"KL {res['kl_mean']:.6f}  ({time.time() - t1:.0f} s)", flush=True)
        Path(a.out).write_text(json.dumps(report, indent=1) + "\n")

    every, none = (lambda k, l: True), (lambda k, l: False)
    if "base" in parts:
        measure("activations fp32 (check)", none)
        measure("all activations at 16 bits", every)
        if report["results"]["all activations at 16 bits"]["kl_mean"] == 0:  # 2026-11-19: fq.groups unset rounded nothing
            sys.exit("all activations at 16 bits match fp32 exactly: the simulation rounds nothing")
        measure("all but g", lambda k, l: k != "g")
    if "split" in parts:
        measure("all at 16 bits, g split at 7, 11, 15", every, split=True)
    if "weights" in parts:
        for w in ("w-minmax", "w-percentile"):
            measure(f"{w} weights, activations fp32", none, weights=w)
            measure(f"{w} weights, all at 16 bits", every, weights=w)
            measure(f"{w} weights, all at 16 bits, g split", every, split=True, weights=w)
    if "kinds" in parts:
        for kind in KINDS:
            measure(f"only {kind}", lambda k, l, kind=kind: k == kind)
        for kind in KINDS:
            measure(f"all but {kind}", lambda k, l, kind=kind: k != kind)
    if "layers" in parts:
        for layer in range(L):
            measure(f"only g{layer}", lambda k, l, layer=layer: k == "g" and l == layer)
    print(f"wrote {a.out} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
