"""The app's quick estimate: v3's static encoder cut to its first layer, as a probe the phone can time with no pack.

    .venv/bin/python compress/probe.py export --run runs/v3 --out work/probe
    bench/gpu/convert_probe.sh                       # work/probe/probe-gpu-T1024.onnx -> work/gpu/probe/encoder_T1024.dlc

**What it is:** `htp_encoder.StaticEncoder` (token embedding, layers, final norm, plain ops) for one bucket of 1,024
tokens, keeping layer 0 only (a global-attention layer: Ettin attends globally from layer 0, every third layer) and
the first 256 rows of the embedding table (ids are drawn below 256). Its inputs and output are the GPU bridge's:
`input_ids` [1, 1024] int32, `key_bias` [1, 1, 1, 1024], `hidden` [1, 1024, 768]. So Cast times it with the code the
packs use (benchmark part 2, rune `docs/plan/2026-11-27-quick-estimate-design.md`).

**Two files:**
- `probe-cpu.onnx`, like the CPU pack, ends with the final norm. Every float initializer of `SMALL` values or more becomes a graph input, so the file holds no
  weights; Cast fills those inputs with random numbers (seed `SEED`). The CPU's speed does not depend on the values.
- `probe-gpu-T1024.onnx`: v3's real layer-0 weights, for qairt-converter (fp16 DLC; the QNN GPU backend takes a DLC
  with its weights inside). Like the GPU pack (`bench/gpu/gpu.py residual`) it has no final norm: `hidden` is the
  residual stream, and its graph is named `encoder_T1024`, the only name Cast's bridge accepts.

What it predicts is fixed by the app's calibration table (full benchmark time / probe time per path), not here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import onnx
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "compress"))
import htp_encoder as he  # noqa: E402

VERSION = 1
LAYERS = 1
BUCKET = 1024
HIDDEN = 768
VOCAB = 256  # rows of the embedding table kept; a lookup costs the same, and each row is 1.5 kB of the fp16 DLC
SEED = 20261127
SMALL = 4096  # float initializers below this many values (norm weights) stay in the CPU probe's file


def module(model, final_norm: bool = True) -> he.StaticEncoder:
    enc = he.StaticEncoder(model.enc, BUCKET).eval()
    if not final_norm:
        enc.final_norm = nn.Identity()
    assert not enc.local[0], "layer 0 is expected to be a global-attention layer"
    enc.layers, enc.local = enc.layers[:LAYERS], enc.local[:LAYERS]
    full = enc.emb
    enc.emb = nn.Embedding(VOCAB, full.embedding_dim)
    enc.emb.weight.data.copy_(full.weight.data[:VOCAB])
    return enc


@torch.no_grad()
def export_onnx(model, out: Path, final_norm: bool) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    ids = torch.zeros((1, BUCKET), dtype=torch.int32)
    bias = torch.zeros(1, 1, 1, BUCKET)
    torch.onnx.export(module(model, final_norm), (ids, bias), str(out), input_names=["input_ids", "key_bias"],
                      output_names=["hidden"], opset_version=he.OPSET, dynamo=False, do_constant_folding=True)
    return out


def export_gpu_probe_onnx(model, out: Path) -> Path:
    """The probe with v3's real weights, fp32, without the final norm, for qairt-converter."""
    return export_onnx(model, out, final_norm=False)


def export_cpu_probe(model, out: Path) -> dict[str, np.ndarray]:
    """The probe with its weights moved to graph inputs; returns those weights (the real ones) by input name."""
    out.parent.mkdir(parents=True, exist_ok=True)
    full = export_onnx(model, out.with_name(out.stem + "-with-weights.onnx"), final_norm=True)
    m = onnx.load(str(full))
    full.unlink()
    weights, keep = {}, []
    for init in m.graph.initializer:
        if init.data_type == onnx.TensorProto.FLOAT and int(np.prod(init.dims)) >= SMALL:
            weights[init.name] = onnx.numpy_helper.to_array(init)
            m.graph.input.append(onnx.helper.make_tensor_value_info(init.name, onnx.TensorProto.FLOAT, list(init.dims)))
        else:
            keep.append(init)
    del m.graph.initializer[:]
    m.graph.initializer.extend(keep)
    onnx.checker.check_model(m)
    onnx.save(m, str(out))
    return weights


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cmd_export(a):
    out = Path(a.out)
    model = he.load(Path(a.run))
    cpu, gpu = out / "probe-cpu.onnx", out / f"probe-gpu-T{BUCKET}.onnx"
    weights = export_cpu_probe(model, cpu)
    export_gpu_probe_onnx(model, gpu)
    meta = {
        "version": VERSION, "layers": LAYERS, "bucket": BUCKET, "hidden": HIDDEN, "vocab": VOCAB, "seed": SEED,
        "cpu_file": cpu.name, "cpu_sha256": sha256(cpu), "cpu_bytes": cpu.stat().st_size,
        "weight_inputs": {name: list(w.shape) for name, w in weights.items()},
        "weight_values": int(sum(w.size for w in weights.values())),
    }
    (out / "probe.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {cpu} ({cpu.stat().st_size / 1e3:.1f} kB, {len(weights)} weight inputs, "
          f"{meta['weight_values'] / 1e6:.2f} M values)")
    print(f"wrote {gpu} ({gpu.stat().st_size / 1e6:.1f} MB)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--run", default=str(ROOT / "runs/v3"))
    e.add_argument("--out", default=str(ROOT / "work/probe"))
    e.set_defaults(func=cmd_export)
    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
