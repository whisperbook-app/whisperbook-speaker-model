"""Phase 2: the ranker as one ONNX file, at 8 bits, checked against the PyTorch model it came from.

    .venv/bin/python compress/onnx_ranker.py export   --run runs/v3            # runs/v3/onnx/ranker-fp32.onnx
    .venv/bin/python compress/onnx_ranker.py quantize --run runs/v3            # runs/v3/onnx/ranker-int8.onnx
    .venv/bin/python compress/onnx_ranker.py predict  --run runs/v3 --model int8 --out runs/v3-onnx-int8
    .venv/bin/python compress/onnx_ranker.py agree    --run runs/v3 --other runs/v3-onnx-int8
    python3 eval/phase1_check.py --run runs/v3-onnx-int8

**The graph.** One scene in, one score per (span, candidate) and "no one" out, exactly as
`train/ranker.py`'s `Ranker.forward`. Every input is a plain tensor, so Cast can build them in Rust:
- `input_ids` [1, T] int64: the roster names joined by " | ", a blank line, then the scene, tokenised
  by Ettin's tokenizer;
- `span_pool`, `para_pool` [S, T] and `name_pool`, `mention_pool` [R, T] float32: averaging weights, one
  row per span, turn, roster name and in-text mentions (1/n on the row's n tokens, else 0);
- `facts` [S, R, 12] and `has_mention` [S, R, 1] float32 (prep/build_examples.py).
Output `logits` [S, R + 1]; the last column is "no one". T, S and R are dynamic.

**8 bits.** ONNX Runtime's dynamic quantisation: int8 weights for every MatMul and the token embedding
(Gather), with activations quantised per call. It is a choice of `onnxruntime.quantization`, not a new
model, so the threshold is set again on the validation novel by `eval/phase1_check.py`.

**Runtime.** Exported at opset 18, which the app's ONNX Runtime 1.28.2 reads. `predict` uses ONNX Runtime
on the Mac's CPU with 4 threads, the setting cast-eval used. Files go to the ignored run folder.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "train"))
import ranker as rk  # noqa: E402

INPUTS = ["input_ids", "span_pool", "para_pool", "name_pool", "mention_pool", "facts", "has_mention"]
OPSET = 18


class Exportable(torch.nn.Module):
    """Ranker.forward with the pooling matrices and facts as inputs instead of Python lists."""

    def __init__(self, model: rk.Ranker):
        super().__init__()
        self.m = model

    def forward(self, input_ids, span_pool, para_pool, name_pool, mention_pool, facts, has_mention):
        h = self.m.enc(input_ids=input_ids, attention_mask=torch.ones_like(input_ids)).last_hidden_state[0]
        span, para = span_pool @ h, para_pool @ h
        name, ment = name_pool @ h, mention_pool @ h
        S, R = span.shape[0], name.shape[0]
        x = torch.cat([span[:, None].expand(S, R, -1), para[:, None].expand(S, R, -1), name[None].expand(S, R, -1),
                       ment[None].expand(S, R, -1), span[:, None] * name[None], para[:, None] * name[None],
                       facts, has_mention], dim=-1)
        scores = self.m.pair(x).squeeze(-1)
        null = self.m.null(torch.cat([span, para], dim=-1))
        return torch.cat([scores, null], dim=1)


def tensors(e: rk.Encoded):
    T = e.input_ids.shape[1]
    cpu = torch.device("cpu")
    return {"input_ids": e.input_ids.long(),
            "span_pool": rk.pool_matrix(e.span_tokens, T, cpu), "para_pool": rk.pool_matrix(e.para_tokens, T, cpu),
            "name_pool": rk.pool_matrix(e.roster_tokens, T, cpu),
            "mention_pool": rk.pool_matrix(e.mention_tokens, T, cpu),
            "facts": e.facts.float().contiguous(), "has_mention": e.has_mention.float().contiguous()}


def load_ranker(run: Path) -> rk.Ranker:
    model = rk.Ranker(rk.BASE)
    model.load_state_dict(torch.load(run / "model.pt", map_location="cpu", weights_only=True))
    model.enc.config._attn_implementation = "eager"  # plain matmul attention exports cleanly
    return model.eval()


def sample_scene(run: Path):
    cfg = json.loads((run / "config.json").read_text())
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    for ex in rk.load("pdnc-TheAgeOfInnocence", cfg.get("examples")):
        e = rk.Encoded(ex, tok, cfg["max_len"])
        if len(e.spans) >= 3 and len(ex["roster"]) >= 3:
            return e


@torch.no_grad()
def export(a):
    run = Path(a.run)
    out = run / "onnx"
    out.mkdir(exist_ok=True)
    wrapped = Exportable(load_ranker(run))
    feed = tensors(sample_scene(run))
    reference = wrapped(**feed)
    dyn = {"input_ids": {1: "T"}, "span_pool": {0: "S", 1: "T"}, "para_pool": {0: "S", 1: "T"},
           "name_pool": {0: "R", 1: "T"}, "mention_pool": {0: "R", 1: "T"}, "facts": {0: "S", 1: "R"},
           "has_mention": {0: "S", 1: "R"}, "logits": {0: "S", 1: "R1"}}
    path = out / "ranker-fp32.onnx"
    torch.onnx.export(wrapped, tuple(feed[k] for k in INPUTS), str(path), input_names=INPUTS,
                      output_names=["logits"], dynamic_axes=dyn, opset_version=OPSET, dynamo=False,
                      do_constant_folding=True)
    import onnxruntime as ort
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    got = sess.run(None, {k: v.numpy() for k, v in feed.items()})[0]
    diff = float(np.abs(got - reference.numpy()).max())
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB); max |logit difference| on a sample scene: {diff:.2e}")


def quantize(a):
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from onnxruntime.quantization.shape_inference import quant_pre_process
    out = Path(a.run) / "onnx"
    pre = out / "ranker-fp32-pre.onnx"
    quant_pre_process(str(out / "ranker-fp32.onnx"), str(pre), skip_symbolic_shape=True)
    path = out / "ranker-int8.onnx"
    quantize_dynamic(str(pre), str(path), weight_type=QuantType.QInt8, op_types_to_quantize=["MatMul", "Gather"])
    pre.unlink()
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


def predict(a):
    import onnxruntime as ort
    run, dest = Path(a.run), Path(a.out)
    dest.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((run / "config.json").read_text())
    model_path = run / "onnx" / f"ranker-{a.model}.onnx"
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = a.threads
    opts.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    (dest / "config.json").write_text(json.dumps({**cfg, "onnx": str(model_path.resolve().relative_to(ROOT)),
                                                  "onnx_threads": a.threads}, indent=1))
    timing = {}
    books = a.books.split(",") if a.books else rk.SPLITS["valid"] + rk.SPLITS["test"]
    for book in books:
        rows, model_s, lines, started = [], 0.0, 0, time.time()
        for ex in rk.load(book, cfg.get("examples")):  # the run's own examples (train/ranker.py --examples)
            e = rk.Encoded(ex, tok, cfg["max_len"])
            if not e.spans:
                continue
            feed = {k: v.numpy() for k, v in tensors(e).items()}
            t0 = time.perf_counter()
            logits = sess.run(None, feed)[0]
            model_s += time.perf_counter() - t0
            probs = torch.softmax(torch.from_numpy(logits).float(), dim=1)
            R = len(ex["roster"])
            desc = set(ex.get("desc", []))
            for j, s in enumerate(e.spans):
                p = probs[j]
                best = int(torch.argmax(p[:R])) if R else None
                rows.append({"span_id": s["span_id"], "chapter": ex["chapter"], "book": book,
                             "name": ex["roster"][best] if best is not None else None,
                             "p_name": float(p[best]) if best is not None else 0.0, "p_null": float(p[R]),
                             "gold": s.get("gold"), "speaker": s.get("speaker"), "rules_label": s.get("rules_label"),
                             "rules_name": ex["roster"][s["rules"]] if s.get("rules") is not None else None,
                             "gold_names": [ex["roster"][i] for i in (s.get("gold") or [])],
                             "is_desc": best in desc, "rules_is_desc": s.get("rules") in desc,
                             "gold_is_desc": [i in desc for i in (s.get("gold") or [])]})
                lines += 1
        (dest / f"pred-{book}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        timing[book] = {"lines": lines, "seconds": round(time.time() - started, 2), "model_seconds": round(model_s, 2),
                        "device": "cpu (onnxruntime)", "threads": a.threads}
        print(f"{book}: {lines} lines, model {model_s:.1f} s ({model_s / max(1, lines) * 1000:.1f} ms per line)",
              flush=True)
    (dest / "timing.json").write_text(json.dumps(timing, indent=1))


def agree(a):
    """How often two runs give the same answer, rules first, at the first run's threshold."""
    base, other = Path(a.run), Path(a.other)
    tau = a.threshold
    report, pool = {}, [0, 0]
    for book in a.books.split(",") if a.books else rk.SPLITS["valid"] + rk.SPLITS["test"]:
        one = {r["span_id"]: r for r in map(json.loads, (base / f"pred-{book}.jsonl").read_text().splitlines())}
        two = {r["span_id"]: r for r in map(json.loads, (other / f"pred-{book}.jsonl").read_text().splitlines())}

        def answer(r):
            if r["rules_name"]:
                return r["rules_name"]
            return r["name"] if r["name"] is not None and r["p_name"] >= tau else None

        ids = [s for s in one if s in two]
        same = sum(answer(one[s]) == answer(two[s]) for s in ids)
        top = sum(one[s]["name"] == two[s]["name"] for s in ids)
        dp = max((abs(one[s]["p_name"] - two[s]["p_name"]) for s in ids), default=0.0)
        report[book] = {"lines": len(ids), "same_answer_at_threshold": round(same / len(ids), 4),
                        "same_top_name": round(top / len(ids), 4), "max_p_name_difference": round(dp, 4)}
        print(book, report[book])
        if book in rk.SPLITS["test"] and book.startswith("pdnc-"):  # the test novels; the harness book is not one
            pool[0] += same
            pool[1] += len(ids)
    # Item 5 of the phase-2 margin, as the owner decided to read it (2026-11-19): pooled over the test novels' lines.
    report["test novels pooled (item 5)"] = {"lines": pool[1],
                                             "same_answer_at_threshold": round(pool[0] / pool[1], 4) if pool[1] else None}
    print("test novels pooled (item 5)", report["test novels pooled (item 5)"])
    if a.write:
        Path(a.write).write_text(json.dumps({"threshold": tau, "base": str(base), "other": str(other), **report},
                                            indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["export", "quantize", "predict", "agree"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--model", default="int8", choices=["fp32", "int8"])
    ap.add_argument("--out")
    ap.add_argument("--books", default="")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--other")
    ap.add_argument("--threshold", type=float, default=0.977, help="v3's threshold (eval/results/phase1-v3.json)")
    ap.add_argument("--write")
    a = ap.parse_args()
    {"export": export, "quantize": quantize, "predict": predict, "agree": agree}[a.command](a)


if __name__ == "__main__":
    main()
