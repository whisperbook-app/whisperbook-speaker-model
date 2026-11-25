"""Cross-vendor GPU spike, MNN: v3's encoder as .mnn for MNN's OpenCL and Vulkan backends.

    N=<pymnn venv>/bin/python           # zimage-phone/convert/mnn/.venv: MNN 3.6.1 (pip `mnn`)
    $N bench/xgpu/mnn.py convert                        # work/xgpu/mnn/encoder_T<T>_{fp32,fp16w}[_lnsafe].mnn
    $N bench/xgpu/mnn.py ops                            # each file's op types, against MNN 3.6.1's OpenCL/Vulkan creators
    $N bench/xgpu/mnn.py run --precision fp16w --mode high       # 757 check scenes -> work/xgpu/out/mnn-fp16w-plain-cpu-high/
    .venv/bin/python bench/gpu/gpu.py collect --residual --src $PWD/work/xgpu/out/mnn-fp16w-plain-cpu-high \
        --mode mnn-fp16w-cpu-high --out runs/v3-xgpu-mnn-fp16w-cpu-high

**The graph** is the ONNX file Cast's GPU pack converts (`bench/gpu/gpu.py residual`: work/gpu/onnx/encoder_T<T>.onnx,
v3's static encoder without its final norm; output `hidden` [1, T, 768], the residual stream), converted with
`MNNConvert -f ONNX --useGeluApproximation 0` (exact erf GELU, as v3; MNN's default is the tanh form). Variant `lnsafe` converts the same graph with each LayerNormalization replaced by the fp16-safe
form of `bench/xgpu/litert.py` (divide each token by its own max |x| first), built here with onnx.

**Precisions:** `fp32` and `fp16w` (`--fp16`: weights stored as fp16). The compute precision is chosen at run time:
MNN's `high` is fp32; `normal` and `low` let a backend compute in fp16 (OpenCL `normal` is already fp16; MNN docs).

The converter runs through `_tools.mnnconvert` in a child process, never the `mnnconvert` console script, whose
wrapper uploads usage data (zimage-phone/convert/mnn/convert_mnn.py).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
WORK = ROOT / "work/xgpu"
IN = ROOT / "work/gpu/in"
BUCKETS = (1024, 1536, 2048)
MNN_SRC = Path.home() / "Documents/code/ai/zimage-phone/artifacts/src/MNN"  # 3.6.1 (d407447), as built for Android
CONVERTER = "import sys, _tools; _tools.mnnconvert(['mnnconvert', *sys.argv[1:]])"


def mnn_file(precision: str, T: int, variant: str = "plain") -> Path:
    return WORK / "mnn" / f"encoder_T{T}_{precision}{'' if variant == 'plain' else '_' + variant}.mnn"


def lnsafe_onnx(T: int) -> Path:
    """The Cast-pack ONNX with every LayerNormalization written as the fp16-safe form (same arithmetic in reals)."""
    import onnx
    from onnx import helper, numpy_helper

    out = WORK / "mnn" / f"encoder_T{T}_lnsafe.onnx"
    if out.is_file():
        return out
    m = onnx.load(ROOT / f"work/gpu/onnx/encoder_T{T}.onnx")
    g = m.graph
    consts = {"ln_one": np.array(1.0, np.float32), "ln_eps": np.array(1e-5, np.float32),
              "ln_axes": np.array([-1], np.int64)}
    g.initializer.extend(numpy_helper.from_array(v, k) for k, v in consts.items())
    nodes = []
    for n in g.node:
        if n.op_type != "LayerNormalization":
            nodes.append(n)
            continue
        x, w = n.input[0], n.input[1]
        y = n.output[0]
        p = f"{n.name or y}_safe"
        nodes += [
            helper.make_node("Abs", [x], [p + "_abs"]),
            helper.make_node("ReduceMax", [p + "_abs", "ln_axes"], [p + "_max"], keepdims=1),
            helper.make_node("Max", [p + "_max", "ln_one"], [p + "_s"]),
            helper.make_node("Div", ["ln_one", p + "_s"], [p + "_inv"]),
            helper.make_node("Mul", [x, p + "_inv"], [p + "_y"]),
            helper.make_node("ReduceMean", [p + "_y", "ln_axes"], [p + "_mu"], keepdims=1),
            helper.make_node("Sub", [p + "_y", p + "_mu"], [p + "_c"]),
            helper.make_node("Mul", [p + "_c", p + "_c"], [p + "_c2"]),
            helper.make_node("ReduceMean", [p + "_c2", "ln_axes"], [p + "_var"], keepdims=1),
            helper.make_node("Mul", [p + "_inv", p + "_inv"], [p + "_inv2"]),
            helper.make_node("Mul", [p + "_inv2", "ln_eps"], [p + "_epss"]),
            helper.make_node("Add", [p + "_var", p + "_epss"], [p + "_ve"]),
            helper.make_node("Sqrt", [p + "_ve"], [p + "_sd"]),
            helper.make_node("Div", [p + "_c", p + "_sd"], [p + "_n"]),
        ]
        if len(n.input) > 2 and n.input[2]:  # torch exports norm_bias=False LayerNorms with a zero bias
            nodes += [helper.make_node("Mul", [p + "_n", w], [p + "_nw"]), helper.make_node("Add", [p + "_nw", n.input[2]], [y])]
        else:
            nodes.append(helper.make_node("Mul", [p + "_n", w], [y]))
    del g.node[:]
    g.node.extend(nodes)
    onnx.checker.check_model(m)
    onnx.save(m, out)
    return out


def convert(a):
    (WORK / "mnn").mkdir(parents=True, exist_ok=True)
    log_path = WORK / "mnn" / "convert.json"
    log = json.loads(log_path.read_text()) if log_path.is_file() else {}
    for T in a.buckets:
        src = lnsafe_onnx(T) if a.variant == "lnsafe" else ROOT / f"work/gpu/onnx/encoder_T{T}.onnx"
        for precision in a.precisions:
            out = mnn_file(precision, T, a.variant)
            # --useGeluApproximation 0: MNNConvert's default replaces erf GELU by the tanh approximation (config.hpp),
            # which alone moved hidden states by up to 10% per token at fp32 (measured on the Mac)
            args = ["-f", "ONNX", "--modelFile", str(src), "--MNNModel", str(out), "--bizCode", "whisperbook",
                    "--useGeluApproximation", "0"]
            args += ["--fp16"] if precision == "fp16w" else []
            t0 = time.time()
            proc = subprocess.run([sys.executable, "-c", CONVERTER, *args], capture_output=True, text=True)
            text = proc.stdout + proc.stderr
            ok = "Converted Success!" in text and out.is_file()
            (WORK / "logs").mkdir(parents=True, exist_ok=True)
            (WORK / "logs" / f"mnnconvert_{out.stem}.log").write_text(text)
            size = out.stat().st_size + (out.with_name(out.name + ".weight").stat().st_size
                                         if out.with_name(out.name + ".weight").is_file() else 0) if ok else 0
            log[out.stem] = {"ok": ok, "bytes": size, "convert_s": round(time.time() - t0, 1),
                             "unsupported": sorted(set(re.findall(r"(?i)not support[^\n]*", text)))}
            print(f"{out.name}: {'ok' if ok else 'FAILED'}, {size / 1e6:.1f} MB, {time.time() - t0:.0f} s"
                  + (f"; {log[out.stem]['unsupported']}" if log[out.stem]["unsupported"] else ""), flush=True)
            log_path.write_text(json.dumps(log, indent=1) + "\n")


def creators(backend: str) -> dict[str, set[str]]:
    """What MNN 3.6.1's backend registers (its source as built for Android with MNN_OPENCL and MNN_VULKAN on): op types,
    plus "Binary:<op>" and "Unary:<op>" for the operations its BinaryOp and UnaryOp executions handle."""
    if backend == "opencl":
        # buffer mode (MNN_GPU_MEMORY_BUFFER, as zimage-phone's runner uses) and image mode register separately
        roots = {m: MNN_SRC / f"source/backend/opencl/execution/{m}" for m in ("buffer", "image")}
        pat = re.compile(r"REGISTER_OPENCL_OP_CREATOR(?:_TRANSFORMER)?\(\s*\w+\s*,\s*OpType_(\w+)")
    else:
        roots = {m: MNN_SRC / f"source/backend/vulkan/{m}" for m in ("buffer", "image")}
        pat = re.compile(r"addCreator\(\s*OpType_(\w+)")
    found: dict[str, set[str]] = {}
    for mode, r in roots.items():
        s = found.setdefault(mode, set())
        for f in r.rglob("*.cpp"):
            text = f.read_text(errors="ignore")
            s.update(pat.findall(text))
            if "Unary" in f.name:
                s.update("Unary:" + x for x in re.findall(r"UnaryOpOperation_(\w+)", text))
            if "Binary" in f.name or "Eltwise" in f.name:
                s.update("Binary:" + x for x in re.findall(r"BinaryOpOperation_(\w+)", text))
    return found


BINARY = {"ADD", "SUB", "MUL", "REALDIV", "MOD", "MAXIMUM", "MINIMUM", "SquaredDifference", "POW", "DIV"}
UNARY = {"NEG", "ABS", "SQUARE", "SQRT", "RSQRT", "EXP", "GELU", "GELU_STANDARD", "ERF", "TANH", "SIGMOID"}
HOST = {"Shape", "Rank", "Size"}  # shape-only: computed on the host when the input sizes are set


def geometry_types() -> set[str]:
    """Op types MNN's geometry pass rewrites (into Raster, MatMul, BinaryOp...) before a backend sees them."""
    return {t for f in (MNN_SRC / "source/geometry").glob("*.cpp")
            for t in re.findall(r"OpType_(\w+)", f.read_text(errors="ignore"))}


def placement(kind: str, registered: set[str], geometry: set[str]) -> str:
    key = f"Binary:{kind}" if kind in BINARY else f"Unary:{kind}" if kind in UNARY else kind
    if kind in HOST:
        return "host (shape)"
    if key in registered:
        return "backend"
    if kind not in BINARY | UNARY and kind in geometry:
        return "geometry (rewritten into Raster and other ops)"
    return "NOT REGISTERED (CPU fallback)"


def ops(a):
    """Every op of each .mnn (MNN's own type names; BinaryOp and UnaryOp report their operation, ADD, NEG...),
    placed against what MNN 3.6.1's OpenCL and Vulkan backends register. This is read from the source: the phone run
    (bench/xgpu/run_phone_mnn.sh) is what shows the real placement."""
    import MNN.expr as F

    backends = {f"opencl-{m}": s for m, s in creators("opencl").items()}
    backends |= {f"vulkan-{m}": s for m, s in creators("vulkan").items()}
    geometry = geometry_types()
    report = {}
    for T in a.buckets:
        for precision in a.precisions:
            p = mnn_file(precision, T, a.variant)
            if not p.is_file():
                continue
            kinds = Counter(x.op_type for x in F.load_as_dict(str(p)).values()
                            if x.op_type not in ("Input", "Const", "TrainableParam", None))
            entry = {"ops": dict(kinds.most_common()), "placement": {}}
            print(p.stem, sum(kinds.values()), "ops")
            for b, reg in backends.items():
                place = {k: placement(k, reg, geometry) for k in sorted(kinds)}
                entry["placement"][b] = place
                missing = {k: kinds[k] for k, v in place.items() if v.startswith("NOT")}
                print(f"  {b:14s} not registered: {missing or 'none'}")
            report[p.stem] = entry
    (WORK / "mnn" / f"ops_{a.variant}.json").write_text(json.dumps(report, indent=1) + "\n")


def run(a):
    import MNN.expr as F
    import MNN.nn as nn

    backend = {"cpu": F.Backend.CPU, "metal": getattr(F.Backend, "METAL", None),
               "opencl": getattr(F.Backend, "OPENCL", None)}[a.backend]
    mode = {"high": F.PrecisionMode.High, "normal": F.PrecisionMode.Normal, "low": F.PrecisionMode.Low}[a.mode]
    tag = a.tag or f"mnn-{a.precision}-{a.variant}-{a.backend}-{a.mode}"
    out = WORK / "out" / tag
    order = json.loads((IN / "order.json").read_text())
    report = {"precision": a.precision, "variant": a.variant, "backend": a.backend, "mode": a.mode, "buckets": {}}
    for T in a.buckets:
        t0 = time.time()
        module = nn.load_module_from_file(str(mnn_file(a.precision, T, a.variant)), ["input_ids", "key_bias"],
                                          ["hidden"], backend=backend, precision_mode=mode, thread_num=a.threads)
        load_s = time.time() - t0
        files = order[str(T)][: a.limit or None]
        times = []
        for k, f in enumerate(files):
            d = IN / f.removesuffix(".bin")
            ids = F.const(np.fromfile(d / "input_ids.raw", "<i4").reshape(1, T), [1, T], F.NCHW, F.int)
            bias = F.const(np.fromfile(d / "key_bias.raw", "<f4").reshape(1, 1, 1, T), [1, 1, 1, T], F.NCHW)
            t1 = time.perf_counter()
            (h,) = module.onForward([ids, bias])
            h = np.array(F.convert(h, F.NCHW).read(), dtype=np.float32, copy=True)
            times.append(time.perf_counter() - t1)
            r = out / f"T{T}" / f"Result_{k}"
            r.mkdir(parents=True, exist_ok=True)
            h.tofile(r / "hidden.raw")
            if not np.isfinite(h).all():
                print(f"T{T} scene {k}: non-finite output", flush=True)
        report["buckets"][str(T)] = {"scenes": len(files), "load_s": round(load_s, 2), "first_s": round(times[0], 3),
                                     "median_s": round(float(np.median(times[1:] or times)), 4)}
        print(f"T{T}: {report['buckets'][str(T)]}", flush=True)
        del module
    (out / "run.json").write_text(json.dumps(report, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["convert", "ops", "run"])
    ap.add_argument("--buckets", type=int, nargs="+", default=list(BUCKETS))
    ap.add_argument("--precisions", nargs="+", default=["fp32", "fp16w"])
    ap.add_argument("--precision", default="fp16w")
    ap.add_argument("--variant", choices=["plain", "lnsafe"], default="plain")
    ap.add_argument("--backend", choices=["cpu", "metal", "opencl"], default="cpu")
    ap.add_argument("--mode", choices=["high", "normal", "low"], default="high")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag")
    a = ap.parse_args()
    {"convert": convert, "ops": ops, "run": run}[a.command](a)


if __name__ == "__main__":
    main()
