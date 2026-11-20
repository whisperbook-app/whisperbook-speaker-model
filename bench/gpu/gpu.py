"""The GPU route on the phone: v3's static encoder on QNN's GPU backend, the heads on the Mac, scored like phase 2.

    .venv/bin/python bench/gpu/gpu.py inputs                    # work/gpu/in/: each scene's padded encoder inputs
    sh bench/gpu/run_phone.sh <serial> fp16                     # the encoder on the phone's GPU -> work/gpu/out/fp16/
    .venv/bin/python bench/gpu/gpu.py collect --mode fp16       # its hidden states + v3's heads -> runs/v3-gpu-fp16/

The scenes are phase 2's check scenes (work/htp/phone/index.json: The Age of Innocence, the three test novels and the
harness book), rebuilt from the examples exactly as compress/htp_encoder.py predict builds them: the same tokens, the
same padding to the bucket (pad id, key_bias -40 on padding), so the GPU's input equals the fp32 reference's
(runs/v3-htp-fp32). `collect` takes the GPU's `hidden` [T, 768] for each scene, keeps the real tokens and applies the
pooling and heads in fp32 (htp_encoder.heads, the reference's own code), then writes pred files in the format every
phase-2 check reads (compress/onnx_ranker.py agree, eval/phase1_check.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "train"))
sys.path.insert(0, str(ROOT / "compress"))
import htp_encoder as he  # noqa: E402
import ranker as rk  # noqa: E402

WORK = ROOT / "work/gpu"
PHONE_IN = "/data/local/tmp/wb-gpu/in"
INDEX = ROOT / "work/htp/phone/index.json"


def encoded(run: Path):
    cfg = json.loads((run / "config.json").read_text())
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    index = json.loads(INDEX.read_text())
    books: dict[str, list] = {}
    for s in index:
        books.setdefault(s["book"], [])
    examples = {b: rk.load(b) for b in books}
    for s in index:
        ex = examples[s["book"]][s["example"]]
        yield s, ex, rk.Encoded(ex, tok, cfg["max_len"]), tok.pad_token_id


def inputs(a):
    order: dict[int, list[str]] = {}
    lists: dict[int, list[str]] = {}
    for s, _, e, pad in encoded(Path(a.run)):
        T, n, ids, bias = he.padded(e, pad)
        assert T == s["bucket"] and n == s["tokens"], (s, T, n)
        d = WORK / "in" / s["file"].removesuffix(".bin")
        d.mkdir(parents=True, exist_ok=True)
        ids.numpy().astype("<i4").tofile(d / "input_ids.raw")
        bias.numpy().astype("<f4").tofile(d / "key_bias.raw")
        p = f"{PHONE_IN}/{d.name}"
        lists.setdefault(T, []).append(f"input_ids:={p}/input_ids.raw key_bias:={p}/key_bias.raw")
        order.setdefault(T, []).append(s["file"])
    for T, lines in lists.items():
        (WORK / "in" / f"list_T{T}.txt").write_text("\n".join(lines) + "\n")
    (WORK / "in" / "order.json").write_text(json.dumps({str(k): v for k, v in order.items()}, indent=0) + "\n")
    print({T: len(v) for T, v in order.items()}, "scenes;", sum(len(v) for v in order.values()), "in all")


@torch.no_grad()
def collect(a):
    run, out = Path(a.run), WORK / "out" / (a.src or a.mode)
    dest = Path(a.out or ROOT / f"runs/v3-gpu-{a.mode}")
    dest.mkdir(parents=True, exist_ok=True)
    order = {int(k): v for k, v in json.loads((WORK / "in" / "order.json").read_text()).items()}
    where = {f: (T, k) for T, files in order.items() for k, f in enumerate(files)}
    model = he.load(run)
    rows_by_book: dict[str, list] = {}
    missing = 0
    for s, ex, e, _ in encoded(run):
        T, k = where[s["file"]]
        raw = out / f"T{T}" / f"Result_{k}" / "hidden.raw"
        if not raw.is_file():
            missing += 1
            continue
        h = np.fromfile(raw, "<f4").reshape(-1, model.enc.config.hidden_size)  # T rows, or the real tokens' (gpu_probe)
        n = s["tokens"]
        x = torch.from_numpy(h[:n].copy()).float()
        if a.residual:  # Cast's GPU pack: the graphs stop before the final norm, which heads.onnx applies in fp32
            x = model.enc.final_norm(x)
        logits = he.heads(model, x, e)
        probs = torch.softmax(logits, dim=1)
        R = len(ex["roster"])
        rows = rows_by_book.setdefault(s["book"], [])
        for j, sp in enumerate(e.spans):
            p = probs[j]
            best = int(torch.argmax(p[:R])) if R else None
            rows.append({"span_id": sp["span_id"], "chapter": ex["chapter"], "book": s["book"],
                         "name": ex["roster"][best] if best is not None else None,
                         "p_name": float(p[best]) if best is not None else 0.0, "p_null": float(p[R]),
                         "gold": sp.get("gold"), "speaker": sp.get("speaker"), "rules_label": sp.get("rules_label"),
                         "rules_name": ex["roster"][sp["rules"]] if sp.get("rules") is not None else None,
                         "gold_names": [ex["roster"][i] for i in (sp.get("gold") or [])]})
    if missing and not a.partial:
        raise SystemExit(f"{missing} scenes have no GPU output (--partial to skip them)")
    cfg = json.loads((run / "config.json").read_text())
    (dest / "config.json").write_text(json.dumps({**cfg, "encoder": f"QNN GPU backend, {a.mode}, phone"
                                                  + (", residual stream + fp32 final norm" if a.residual else ""),
                                                  "hidden_from": str(out.relative_to(ROOT))}, indent=1))
    for book, rows in rows_by_book.items():
        (dest / f"pred-{book}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(f"{book}: {len(rows)} lines")
    if missing:
        print(f"partial: {missing} scenes without output")


def residual(a):
    """Cast's GPU pack: each bucket's fp32 encoder without its final norm, so the graph outputs the residual stream
    `hidden` that the NPU path's heads.onnx takes (the heads apply the final norm, in fp32 on the CPU)."""
    import onnx

    src, dest = Path(a.run) / "htp", WORK / "onnx"
    dest.mkdir(parents=True, exist_ok=True)
    for T in he.BUCKETS:
        m = onnx.load(src / f"encoder-T{T}-fp32.onnx")
        g = m.graph
        norm = [n for n in g.node if n.output == ["hidden"]]
        assert len(norm) == 1 and norm[0].op_type == "LayerNormalization", norm
        stream = norm[0].input[0]
        consts = [n for n in g.node if n.op_type == "Constant" and n.output[0] in norm[0].input[1:]]
        users = [n for n in g.node if stream in n.input and n is not norm[0]]
        assert not users, f"{stream} feeds more than the final norm"
        for n in [norm[0], *consts]:
            g.node.remove(n)
        for n in g.node:
            n.output[:] = ["hidden" if o == stream else o for o in n.output]
        for init in [i for i in g.initializer if i.name in norm[0].input[1:]]:
            g.initializer.remove(init)
        onnx.checker.check_model(m)
        onnx.save(m, dest / f"encoder_T{T}.onnx")
        print(f"T{T}: final norm removed; output hidden = {stream}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["inputs", "collect", "residual"])
    ap.add_argument("--run", default=str(ROOT / "runs/v3"))
    ap.add_argument("--mode", default="fp16")
    ap.add_argument("--out")
    ap.add_argument("--partial", action="store_true")
    ap.add_argument("--residual", action="store_true", help="outputs are the residual stream (Cast's GPU pack, gpu_probe)")
    ap.add_argument("--src", help="collect: the outputs' folder under work/gpu/out (default: the mode's)")
    a = ap.parse_args()
    {"inputs": inputs, "collect": collect, "residual": residual}[a.command](a)


if __name__ == "__main__":
    main()
