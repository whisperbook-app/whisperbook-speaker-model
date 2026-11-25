"""Cross-vendor GPU spike, LiteRT: v3's encoder as .tflite for LiteRT's GPU accelerator (ML Drift: OpenCL, OpenGL, Metal).

    L=<litert-torch venv>/bin/python    # zimage-phone/convert/litert/.venv: litert-torch 0.10.0, ai-edge-litert 2.3.0
    .venv/bin/python bench/xgpu/litert.py dump          # this repo's venv: the reference's tensors + fp32 ONNX outputs
    $L bench/xgpu/litert.py export                      # work/xgpu/litert/encoder_T<T>_{fp32,fp16w}.tflite
    $L bench/xgpu/litert.py pack --precision fp32 --variant lnsafe   # one file, three signatures, shared weights
    $L bench/xgpu/litert.py analyze                     # op list + LiteRT's GPU compatibility analyzer, per file
    $L bench/xgpu/litert.py run --precision fp16w --accel cpu      # 757 check scenes -> work/xgpu/out/litert-fp16w-cpu/
    $L bench/xgpu/litert.py run --precision fp16w --accel gpu      # the Mac's GPU (Metal), fp16 compute
    .venv/bin/python bench/gpu/gpu.py collect --residual --src $PWD/work/xgpu/out/litert-fp16w-cpu \
        --mode litert-fp16w-cpu --out runs/v3-xgpu-litert-fp16w-cpu

**The graph** is the one Cast's GPU pack converts (`bench/gpu/gpu.py residual`): v3's static encoder per bucket
(`compress/htp_encoder.py` StaticEncoder: embedding, 22 layers) without its final norm, so it outputs the residual
stream `hidden` [1, T, 768] that the heads take (the final norm runs in fp32 on the CPU). It is built from PyTorch
with LiteRT Torch, not from the ONNX file: `dump` saves the reference module's tensors, and `export` rebuilds its
arithmetic in plain torch (the LiteRT venv's transformers 5 has a different ModernBERT) and checks it against the
fp32 ONNX graph on each bucket's first scene. Inputs: inputs `args_0` = input_ids [1, T] int32, `args_1` = key_bias
[1, 1, 1, T] float32 (0 for real tokens, -40 for padding); output `output_0`.

**Precisions:** `fp32` (fp32 weights) and `fp16w` (fp16 weights, LiteRT Torch's `full_fp16_recipe`: weights stored
in fp16 with a Dequantize op in front of each, activations fp32 in the file). The GPU accelerator computes in fp16
unless `--enforce-f32`; the CPU (XNNPACK) computes in fp32.

`run` reads phase 2's check scenes as `bench/gpu/gpu.py inputs` wrote them (work/gpu/in/, 757 scenes), writes each
scene's float32 hidden [T, 768] as work/xgpu/out/<tag>/T<T>/Result_<k>/hidden.raw (the layout `gpu.py collect`
reads), and work/xgpu/out/<tag>/run.json with the timing and whether LiteRT reports the model fully accelerated.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
WORK = ROOT / "work/xgpu"
IN = ROOT / "work/gpu/in"
BUCKETS = (1024, 1536, 2048)


def tflite(precision: str, T: int, variant: str = "plain") -> Path:
    return WORK / "litert" / f"encoder_T{T}_{precision}{'' if variant == 'plain' else '_' + variant}.tflite"


def dump(a):
    """Main venv (transformers 4): the reference StaticEncoder's tensors, and the fp32 ONNX reference on each bucket's
    first scene. The LiteRT venv has transformers 5, whose ModernBERT modules differ, so `export` rebuilds the same
    arithmetic in plain torch from these tensors and never imports transformers."""
    import onnxruntime as ort
    import torch

    sys.path.insert(0, str(ROOT / "train"))
    sys.path.insert(0, str(ROOT / "compress"))
    import htp_encoder as he

    model = he.load(ROOT / "runs/v3")
    enc = he.StaticEncoder(model.enc, max(BUCKETS))
    t = {k: v.detach().float().numpy() for k, v in enc.state_dict().items() if not k.startswith("final_norm")}
    t["local"] = np.array(enc.local)
    (WORK / "litert").mkdir(parents=True, exist_ok=True)
    np.savez(WORK / "litert" / "static_encoder.npz", **t)
    order = json.loads((IN / "order.json").read_text())
    for T in BUCKETS:
        ids, bias = first_scene(order, T)
        s = ort.InferenceSession(str(ROOT / f"work/gpu/onnx/encoder_T{T}.onnx"), providers=["CPUExecutionProvider"])
        ref = s.run(["hidden"], {"input_ids": ids, "key_bias": bias})[0]
        np.save(WORK / "litert" / f"onnx_T{T}_first.npy", ref)
        print(f"T{T}: fp32 ONNX reference on {order[str(T)][0]}, max |hidden| {np.abs(ref).max():.0f}")
    print(f"{len(t)} tensors -> {WORK / 'litert' / 'static_encoder.npz'}")


def first_scene(order, T):
    d = IN / order[str(T)][0].removesuffix(".bin")
    return (np.fromfile(d / "input_ids.raw", "<i4").reshape(1, T),
            np.fromfile(d / "key_bias.raw", "<f4").reshape(1, 1, 1, T))


def plain_encoder(T: int, variant: str = "plain", taps: bool = False):
    """compress/htp_encoder.py StaticEncoder's forward (FakeQuant off) without the final norm, from dumped tensors.
    Every tensor is rank 4 or less (LiteRT's GPU accelerator refuses rank-5 SLICE).

    variant "lnsafe": every LayerNorm first divides each token by its own max |x| (at least 1). LayerNorm is
    invariant to that scale except for eps, which becomes eps / s^2, so the arithmetic is the same in real numbers.
    It keeps the variance's squares in fp16 range: the converter decomposes LayerNorm into MEAN, SQUARED_DIFFERENCE
    and RSQRT, and Ettin's residual stream reaches about 37,000, whose square overflows fp16 (max 65,504)."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    t = np.load(WORK / "litert" / "static_encoder.npz")
    H, D, L = 12, 64, len(t["local"])

    def p(name):
        return nn.Parameter(torch.from_numpy(t[name].copy()), requires_grad=False)

    def rotate_half(x):
        return torch.cat((-x[..., D // 2:], x[..., :D // 2]), dim=-1)

    class Plain(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb, self.emb_norm = p("emb.weight"), p("emb_norm.weight")
            self.local = [bool(x) for x in t["local"]]
            self.attn_norm = nn.ParameterList([p(f"layers.{i}.attn_norm.weight") if f"layers.{i}.attn_norm.weight" in t
                                               else nn.Parameter(torch.ones(768), requires_grad=False) for i in range(L)])
            self.has_attn_norm = [f"layers.{i}.attn_norm.weight" in t for i in range(L)]
            self.wqkv = nn.ParameterList([p(f"layers.{i}.attn.Wqkv.weight") for i in range(L)])
            self.wo = nn.ParameterList([p(f"layers.{i}.attn.Wo.weight") for i in range(L)])
            self.mlp_norm = nn.ParameterList([p(f"layers.{i}.mlp_norm.weight") for i in range(L)])
            self.wi = nn.ParameterList([p(f"layers.{i}.mlp.Wi.weight") for i in range(L)])
            self.mo = nn.ParameterList([p(f"layers.{i}.mlp.Wo.weight") for i in range(L)])
            for n in ("cos_g", "sin_g", "cos_l", "sin_l"):
                self.register_buffer(n, torch.from_numpy(t[n][:, :, :T].copy()))
            self.register_buffer("window_bias", torch.from_numpy(t["window_bias"][:, :, :T, :T].copy()))

        def forward(self, input_ids, key_bias):
            if variant == "lnsafe":
                def ln(x, w):
                    inv = 1.0 / torch.clamp(x.abs().amax(dim=-1, keepdim=True), min=1.0)
                    y = x * inv
                    mu = y.mean(dim=-1, keepdim=True)
                    c = y - mu
                    return c * torch.rsqrt((c * c).mean(dim=-1, keepdim=True) + 1e-5 * inv * inv) * w
            else:
                ln = lambda x, w: F.layer_norm(x, (768,), w, None, 1e-5)  # noqa: E731
            h = ln(F.embedding(input_ids, self.emb), self.emb_norm)
            local_bias = self.window_bias + key_bias
            s = D ** -0.25
            tapped = []
            for i in range(L):
                x = ln(h, self.attn_norm[i]) if self.has_attn_norm[i] else h
                # q, k and v split on the last axis in 3-D: ML Drift refuses SLICE on rank > 4 (measured, Metal)
                qkv = F.linear(x, self.wqkv[i])
                q, k, v = (qkv[..., j * H * D:(j + 1) * H * D].reshape(1, T, H, D).transpose(1, 2) for j in range(3))
                cos, sin = (self.cos_l, self.sin_l) if self.local[i] else (self.cos_g, self.sin_g)
                q = (q * cos + rotate_half(q) * sin) * s
                k = (k * cos + rotate_half(k) * sin) * s
                scores = q @ k.transpose(2, 3) + (local_bias if self.local[i] else key_bias)
                attn = torch.softmax(scores, dim=-1) @ v
                h = h + F.linear(attn.transpose(1, 2).reshape(1, T, H * D), self.wo[i])
                tapped += [x, scores, attn, h] if taps else []
                inp, gate = F.linear(ln(h, self.mlp_norm[i]), self.wi[i]).chunk(2, dim=-1)
                act = F.gelu(inp) * gate
                h = h + F.linear(act, self.mo[i])
                tapped += [inp, act, h] if taps else []
            return tuple(tapped) if taps else h

    return Plain().eval()


def export(a):
    import torch
    import litert_torch
    from litert_torch.generative.quantize import quant_recipes

    order = json.loads((IN / "order.json").read_text())
    log_path = WORK / "litert" / "export.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {}
    for T in a.buckets:
        enc = plain_encoder(T, a.variant)
        ids_np, bias_np = first_scene(order, T)
        ids, bias = torch.from_numpy(ids_np), torch.from_numpy(bias_np)
        onnx_ref = np.load(WORK / "litert" / f"onnx_T{T}_first.npy")
        with torch.no_grad():
            ref = enc(ids, bias).numpy()
        d_torch = float(np.abs(ref - onnx_ref).max())
        print(f"T{T} {a.variant}: plain torch vs fp32 ONNX, max |diff| {d_torch:.3g} (max |hidden| {np.abs(onnx_ref).max():.0f})",
              flush=True)
        for precision in a.precisions:
            t0 = time.time()
            qc = quant_recipes.full_fp16_recipe() if precision == "fp16w" else None
            edge = litert_torch.convert(enc, (ids, bias), quant_config=qc)
            edge.export(str(tflite(precision, T, a.variant)))
            secs = time.time() - t0
            try:  # litert-torch's in-process call cannot run the fp16-weight file; `run` checks every file
                got = edge(ids, bias)
                got = got.numpy() if hasattr(got, "numpy") else np.asarray(got)
                diff = float(np.abs(got - onnx_ref).max())
            except TypeError:
                diff = float("nan")
            size = tflite(precision, T, a.variant).stat().st_size
            log[f"T{T}_{precision}_{a.variant}"] = {"bytes": size, "convert_s": round(secs, 1),
                                         "plain_torch_vs_onnx_max_abs": d_torch,
                                         "tflite_cpu_vs_onnx_max_abs_first_scene": diff,
                                         "max_abs_hidden": float(np.abs(onnx_ref).max())}
            print(f"T{T} {precision}: {size / 1e6:.1f} MB in {secs:.0f} s; .tflite (CPU) vs fp32 ONNX max |diff| "
                  f"{diff:.3g}", flush=True)
            log_path.write_text(json.dumps(log, indent=1) + "\n")


def pack(a):
    """One .tflite holding the three buckets as signatures T1024, T1536 and T2048, which share the weights (630 MB at
    fp32, against 1.8 GB for three files; measured with lnsafe). What a Cast pack would ship."""
    import torch
    import litert_torch

    order = json.loads((IN / "order.json").read_text())
    conv = None
    for T in BUCKETS:
        ids, bias = first_scene(order, T)
        args = (torch.from_numpy(ids), torch.from_numpy(bias))
        enc = plain_encoder(T, a.variant)
        conv = litert_torch.signature(f"T{T}", enc, args) if conv is None else conv.signature(f"T{T}", enc, args)
    out = WORK / "litert" / f"encoder_all_{a.precision}{'' if a.variant == 'plain' else '_' + a.variant}.tflite"
    from litert_torch.generative.quantize import quant_recipes
    conv.convert(quant_config=quant_recipes.full_fp16_recipe() if a.precision == "fp16w" else None).export(str(out))
    print(f"{out}: {out.stat().st_size / 1e6:.1f} MB")


def analyze(a):
    """Every op of each file, and LiteRT's model analyzer with its GPU compatibility check (the GPU delegate's rules)."""
    from collections import Counter

    from ai_edge_litert import _pywrap_analyzer_wrapper as aw
    from ai_edge_litert import schema_py_generated as schema

    names = {v: k for k, v in vars(schema.BuiltinOperator).items() if not k.startswith("_")}
    for T in a.buckets:
        for precision in a.precisions:
            p = tflite(precision, T, a.variant)
            buf = p.read_bytes()
            m = schema.Model.GetRootAsModel(buf, 0)
            ops = Counter()
            for gi in range(m.SubgraphsLength()):
                g = m.Subgraphs(gi)
                for oi in range(g.OperatorsLength()):
                    code = m.OperatorCodes(g.Operators(oi).OpcodeIndex())
                    b = max(code.BuiltinCode(), code.DeprecatedBuiltinCode())
                    ops[names.get(b, f"custom:{code.CustomCode()}") if b != 32 else f"custom:{code.CustomCode()}"] += 1
            report = aw.ModelAnalyzer(str(p), True, True)
            out = WORK / "litert" / f"analyze_T{T}_{precision}_{a.variant}.txt"
            out.write_text("ops: " + json.dumps(dict(ops.most_common())) + "\n\n" + report)
            bad = [ln for ln in report.splitlines() if "GPU COMPATIBILITY WARNING" in ln or "Not supported" in ln
                   or "isn't supported" in ln.lower() or "error" in ln.lower()]
            print(f"T{T} {precision}: {sum(ops.values())} ops {dict(ops.most_common())}")
            print(f"  GPU analyzer: {len(bad)} warning lines" + ("".join(f"\n    {b.strip()}" for b in bad[:12])))


def run(a):
    from ai_edge_litert.compiled_model import CompiledModel
    from ai_edge_litert.cpu_options import CpuOptions
    from ai_edge_litert.gpu_options import GpuOptions
    from ai_edge_litert.hardware_accelerator import HardwareAccelerator
    from ai_edge_litert.options import Options

    tag = a.tag or f"litert-{a.precision}-{a.variant}-{a.accel}" + ("-f32" if a.enforce_f32 else "")
    out = WORK / "out" / tag
    order = json.loads((IN / "order.json").read_text())
    report = {"precision": a.precision, "variant": a.variant, "accel": a.accel, "enforce_f32": a.enforce_f32, "threads": a.threads,
              "buckets": {}}
    for T in a.buckets:
        if a.accel == "gpu":
            opts = Options(hardware_accelerators=HardwareAccelerator.GPU,
                           gpu_options=GpuOptions(enforce_f32=a.enforce_f32))
        else:
            opts = Options(hardware_accelerators=HardwareAccelerator.CPU, cpu_options=CpuOptions(num_threads=a.threads))
        t0 = time.time()
        cm = CompiledModel.from_file(str(tflite(a.precision, T, a.variant)), options=opts)
        load_s = time.time() - t0
        full = cm.is_fully_accelerated()
        ins, outs = cm.create_input_buffers(0), cm.create_output_buffers(0)
        names = cm.get_signature_by_index(0)["inputs"]
        files = order[str(T)][: a.limit or None]
        times = []
        for k, f in enumerate(files):
            d = IN / f.removesuffix(".bin")
            ids = np.fromfile(d / "input_ids.raw", "<i4")
            bias = np.fromfile(d / "key_bias.raw", "<f4")
            feed = {"args_0": ids, "args_1": bias}
            for buf, name in zip(ins, names):
                buf.write(feed[name])
            t1 = time.perf_counter()
            cm.run_by_index(0, ins, outs)
            h = outs[0].read(T * 768, np.float32)
            times.append(time.perf_counter() - t1)
            r = out / f"T{T}" / f"Result_{k}"
            r.mkdir(parents=True, exist_ok=True)
            np.asarray(h, np.float32).tofile(r / "hidden.raw")
            if not np.isfinite(h).all():
                print(f"T{T} scene {k}: non-finite output", flush=True)
        report["buckets"][str(T)] = {"scenes": len(files), "load_s": round(load_s, 2), "fully_accelerated": full,
                                     "first_s": round(times[0], 3), "median_s": round(float(np.median(times[1:] or times)), 4)}
        print(f"T{T}: {report['buckets'][str(T)]}", flush=True)
        del cm
    (out / "run.json").write_text(json.dumps(report, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["dump", "export", "pack", "analyze", "run"])
    ap.add_argument("--buckets", type=int, nargs="+", default=list(BUCKETS))
    ap.add_argument("--precisions", nargs="+", default=["fp32", "fp16w"])
    ap.add_argument("--precision", default="fp16w")
    ap.add_argument("--variant", choices=["plain", "lnsafe"], default="plain")
    ap.add_argument("--accel", choices=["cpu", "gpu"], default="cpu")
    ap.add_argument("--enforce-f32", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag")
    a = ap.parse_args()
    {"dump": dump, "export": export, "pack": pack, "analyze": analyze, "run": run}[a.command](a)


if __name__ == "__main__":
    main()
