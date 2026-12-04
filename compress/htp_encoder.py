"""Phase 2, the NPU route: v3's encoder at static lengths, in plain ops, for the Hexagon HTP.

    .venv/bin/python compress/htp_encoder.py check    --run runs/v3                 # vs. transformers, fp32
    .venv/bin/python compress/htp_encoder.py export   --run runs/v3                 # runs/v3/htp/encoder-T*.onnx
    .venv/bin/python compress/htp_encoder.py quantsim --run runs/v3                 # W8A16 QDQ stand-in (Mac)
    .venv/bin/python compress/htp_encoder.py predict  --run runs/v3 --model fp32 --out runs/v3-htp-fp32
    .venv/bin/python compress/htp_encoder.py predict  --run runs/v3 --model w8a16 --out runs/v3-htp-w8a16sim
    .venv/bin/python compress/htp_encoder.py calib    --run runs/v3                 # inputs for qairt-quantizer
    .venv/bin/python compress/htp_encoder.py predict  --run runs/v3 --model torch-w8a16-branches --weights w-mse \
        --out runs/v3-sim-w-mse          # a qairt-quantizer variant's own int8 weights, in the torch QuantSim

**What runs on the HTP:** the encoder only (token embedding, 22 layers, final norm), one graph per bucket of
T = 1,024, 1,536 or 2,048 tokens. Inputs: `input_ids` [1, T] int32, padded with [PAD], and `key_bias` [1, 1, 1, T]
float32: 0 for real tokens, -40 for padding. Output `hidden` [1, T, 768]. The pooling and the pair and "no one"
heads run on the CPU in fp32 (`heads` below, the same arithmetic as train/ranker.py).

**Plain ops:** the same arithmetic as transformers' ModernBERT with eager attention, written out so the converter
sees only Gather, LayerNorm, MatMul, Mul, Add, Slice, Concat, Neg, Softmax, Transpose, Reshape and Gelu:
- rotary cos and sin are constants for the bucket's positions (global and local layers have their own);
- q and k are each scaled by head_dim^-1/4 before q @ k^T, as zimage-phone does, to keep 16-bit ranges small;
- the local layers' ±64-token window is a constant additive bias of -40 outside it, plus `key_bias`.
A finite -40 rather than -inf removes padding from the softmax (e^-40 ≈ 4e-18) and keeps the attention scores'
16-bit range narrow.

**QuantSim:** ONNX Runtime's static QDQ quantisation, int8 per-channel weights and uint16 activations, min-max
ranges from training and validation scenes only (never the test novels). It is a Mac-side stand-in for
qairt-quantizer's W8A16; the HTP's own output is compared with it on the phone.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "train"))
import ranker as rk  # noqa: E402

BUCKETS = (1024, 1536, 2048)
MASK = -40.0
OPSET = 18
CALIB_SCENES = 48  # per bucket, from training and validation novels only
# Ettin 150M's massive activations: made by the MLPs of layers 7, 11 and 15 at frequent tokens (".", "the",
# "[SEP]", ","), up to ±37,000 in the residual stream, on these channels (found on calibration scenes only).
MASSIVE_CHANNELS = [256, 289, 239, 108, 45, 147]
# The GeGLU product's massive channels (Wo's input), found on 6 validation scenes: layer 7 up to 3,797, layer 11 up to
# 4,222, layer 15 up to 6,018 / 1,537 / 795; every other channel of those layers stays under about 27.
G_MASSIVE = {7: [1029], 11: [1079], 15: [401, 15, 305]}


def bucket_for(n: int) -> int:
    return next((b for b in BUCKETS if n <= b), BUCKETS[-1])


def rotate_half(x):
    half = x.shape[-1] // 2
    return torch.cat((-x[..., half:], x[..., :half]), dim=-1)


class FakeQuant:
    """Torch QuantSim for activations: min-max ranges per named tensor, then uint16 asymmetric rounding.

    mode "off": identity; "calib": record ranges; "sim": round the tensors whose group is in `groups`.
    Groups: "residual" (the residual stream: embeddings and each sum), "other" (everything else).
    """

    def __init__(self):
        self.mode, self.groups, self.ranges = "off", set(), {}
        self.split_tags, self.split_channels = set(), []  # tensors whose massive channels get their own range
        self.T, self.bucket_ranges = None, {}  # (T, tag) -> range, from a quantiser variant's dumped encodings
        self.split_map = {}  # tag -> its own massive channels (overrides split_tags / split_channels for that tag)

    def _record(self, tag, x):
        lo, hi = float(x.min()), float(x.max())
        old = self.ranges.get(tag)
        self.ranges[tag] = (min(lo, old[0]), max(hi, old[1])) if old else (lo, hi)

    def _round(self, tag, x):
        lo, hi = self.bucket_ranges.get((self.T, tag)) or self.ranges[tag]
        lo, hi = min(lo, 0.0), max(hi, 0.0)
        scale = max(hi - lo, 1e-12) / 65535
        zero = round(-lo / scale)
        return (torch.clamp(torch.round(x / scale) + zero, 0, 65535) - zero) * scale

    def __call__(self, tag, x):
        channels = self.split_map.get(tag) or (self.split_channels if tag in self.split_tags else None)
        split = bool(channels)
        if split:
            massive = torch.zeros(x.shape[-1], dtype=torch.bool, device=x.device)
            massive[channels] = True
        if self.mode == "calib":
            if split:
                self._record(tag, x[..., ~massive])
                self._record(tag + "#massive", x[..., massive])
            else:
                self._record(tag, x)
        elif self.mode == "sim" and self.group(tag) in self.groups and (tag in self.ranges
                                                                         or (self.T, tag) in self.bucket_ranges):
            if split:
                x = torch.where(massive, self._round(tag + "#massive", x), self._round(tag, x))
            else:
                x = self._round(tag, x)
        return x

    @staticmethod
    def group(tag):
        return "residual" if tag.startswith(("emb", "hres", "hout", "final")) else "other"  # CPU side in the branch design


class StaticEncoder(nn.Module):
    def __init__(self, enc, T: int, fq: FakeQuant | None = None):
        super().__init__()
        self.fq = fq or FakeQuant()
        cfg = enc.config
        self.T, self.H = T, cfg.num_attention_heads
        self.D = cfg.hidden_size // self.H
        self.emb, self.emb_norm = enc.embeddings.tok_embeddings, enc.embeddings.norm
        self.layers, self.final_norm = enc.layers, enc.final_norm
        self.local = [layer.attn.local_attention != (-1, -1) for layer in enc.layers]
        pos = torch.arange(T)[None]
        dummy = torch.zeros(1, dtype=torch.float32)
        g = next(layer for layer, loc in zip(enc.layers, self.local) if not loc).attn.rotary_emb
        loc = next((layer for layer, l_ in zip(enc.layers, self.local) if l_), enc.layers[0]).attn.rotary_emb
        for name, rot in (("g", g), ("l", loc)):
            cos, sin = rot(dummy, pos)
            self.register_buffer(f"cos_{name}", cos[:, None].float().clone())  # [1, 1, T, D]
            self.register_buffer(f"sin_{name}", sin[:, None].float().clone())
        idx = torch.arange(T)
        window = (idx[None] - idx[:, None]).abs() <= cfg.local_attention // 2
        self.register_buffer("window_bias", torch.where(window, 0.0, MASK)[None, None].float())  # [1, 1, T, T]
        self.qk_scale = self.D ** -0.25

    def forward(self, input_ids, key_bias):
        T, H, D = self.T, self.H, self.D
        f = self.fq
        h = f("emb", self.emb_norm(self.emb(input_ids)))
        local_bias = self.window_bias + key_bias
        for i, (layer, is_local) in enumerate(zip(self.layers, self.local)):
            x = f(f"x{i}", layer.attn_norm(h))
            qkv = f(f"qkv{i}", layer.attn.Wqkv(x)).view(1, T, 3, H, D)
            q = qkv[:, :, 0].transpose(1, 2)
            k = qkv[:, :, 1].transpose(1, 2)
            v = qkv[:, :, 2].transpose(1, 2)
            cos, sin = (self.cos_l, self.sin_l) if is_local else (self.cos_g, self.sin_g)
            q = f(f"q{i}", (q * cos + rotate_half(q) * sin) * self.qk_scale)
            k = f(f"k{i}", (k * cos + rotate_half(k) * sin) * self.qk_scale)
            scores = f(f"s{i}", q @ k.transpose(2, 3) + (local_bias if is_local else key_bias))
            attn = f(f"a{i}", f(f"p{i}", torch.softmax(scores, dim=-1)) @ v)
            h = f(f"hres{i}", h + f(f"o{i}", layer.attn.Wo(attn.transpose(1, 2).reshape(1, T, H * D))))
            inp, gate = f(f"wi{i}", layer.mlp.Wi(f(f"m{i}", layer.mlp_norm(h)))).chunk(2, dim=-1)
            act = f(f"g{i}", f(f"gelu{i}", layer.mlp.act(inp)) * gate)
            h = f(f"hout{i}", h + f(f"mo{i}", layer.mlp.Wo(act)))
        return f("final", self.final_norm(h))


def padded(e: rk.Encoded, pad_id: int):
    n = e.input_ids.shape[1]
    T = bucket_for(n)
    ids = torch.full((1, T), pad_id, dtype=torch.int32)
    ids[0, :n] = e.input_ids[0, :T].int()
    bias = torch.full((1, 1, 1, T), MASK)
    bias[..., :n] = 0.0
    return T, n, ids, bias


@torch.no_grad()
def heads(model: rk.Ranker, h: torch.Tensor, e: rk.Encoded) -> torch.Tensor:
    """train/ranker.py's pooling and heads on the encoder's hidden states [n, d] (real tokens only)."""
    cpu = torch.device("cpu")
    T = h.shape[0]
    span = rk.pool_matrix(e.span_tokens, T, cpu) @ h
    para = rk.pool_matrix(e.para_tokens, T, cpu) @ h
    name = rk.pool_matrix(e.roster_tokens, T, cpu) @ h
    ment = rk.pool_matrix(e.mention_tokens, T, cpu) @ h
    S, R = span.shape[0], name.shape[0]
    x = torch.cat([span[:, None].expand(S, R, -1), para[:, None].expand(S, R, -1), name[None].expand(S, R, -1),
                   ment[None].expand(S, R, -1), span[:, None] * name[None], para[:, None] * name[None],
                   e.facts, e.has_mention], dim=-1)
    scores = model.pair(x).squeeze(-1)
    null = model.null(torch.cat([span, para], dim=-1))
    return torch.cat([scores, null], dim=1)


def load(run: Path) -> rk.Ranker:
    model = rk.Ranker(rk.BASE)
    model.load_state_dict(torch.load(run / "model.pt", map_location="cpu", weights_only=True))
    return model.eval()


def scenes(books, tok, max_len):
    for b in books:
        for ex in rk.load(b):
            e = rk.Encoded(ex, tok, max_len)
            if e.spans:
                yield b, ex, e


@torch.no_grad()
def check(a):
    """The static encoder on padded input against transformers' encoder on the unpadded scene, fp32 CPU."""
    run = Path(a.run)
    model = load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    statics = {T: StaticEncoder(model.enc, T).eval() for T in BUCKETS}
    worst, worst_logit, n_checked = 0.0, 0.0, 0
    for book, ex, e in scenes(rk.SPLITS["valid"], tok, cfg["max_len"]):
        T, n, ids, bias = padded(e, tok.pad_token_id)
        ref = model.enc(input_ids=e.input_ids, attention_mask=torch.ones_like(e.input_ids)).last_hidden_state[0]
        got = statics[T](ids, bias)[0, :n]
        worst = max(worst, float((got - ref).abs().max()))
        worst_logit = max(worst_logit, float((heads(model, got, e) - heads(model, ref, e)).abs().max()))
        n_checked += 1
        if n_checked == a.limit:
            break
    print(f"{n_checked} validation scenes: max |hidden difference| {worst:.2e}, max |logit difference| {worst_logit:.2e}")


@torch.no_grad()
def export(a):
    run = Path(a.run)
    out = run / "htp"
    out.mkdir(exist_ok=True)
    model = load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    for T in BUCKETS:
        enc = StaticEncoder(model.enc, T).eval()
        ids = torch.full((1, T), tok.pad_token_id, dtype=torch.int32)
        bias = torch.zeros(1, 1, 1, T)
        path = out / f"encoder-T{T}-fp32.onnx"
        torch.onnx.export(enc, (ids, bias), str(path), input_names=["input_ids", "key_bias"], output_names=["hidden"],
                          opset_version=OPSET, dynamo=False, do_constant_folding=True)
        print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)", flush=True)


class Calibration:
    """Training and validation scenes, padded to one bucket; never the test novels."""

    def __init__(self, T, tok, max_len, count, seed=13):
        books = rk.SPLITS["train"] + rk.SPLITS["valid"]
        pool = [(b, i) for b in books for i, _ in enumerate(rk.load(b))]
        random.Random(seed + T).shuffle(pool)
        self.feeds, self.T, self.used = [], T, []  # used: the (book, scene index) pairs calibrated on
        cache = {}
        for b, i in pool:
            ex = cache.setdefault(b, rk.load(b))[i]
            e = rk.Encoded(ex, tok, max_len)
            if not e.spans or bucket_for(e.input_ids.shape[1]) != T:
                continue
            _, _, ids, bias = padded(e, tok.pad_token_id)
            self.feeds.append({"input_ids": ids.numpy(), "key_bias": bias.numpy()})
            self.used.append((b, i))
            if len(self.feeds) == count:
                break
        self.set_range(0, len(self.feeds))

    def __len__(self):
        return len(self.feeds)

    def set_range(self, start_index, end_index):  # CalibStridedMinMax: one scene per pass, ranges merged
        self.it = iter(self.feeds[start_index:end_index])

    def get_next(self):
        return next(self.it, None)


def quantsim(a):
    from onnxruntime.quantization import CalibrationMethod, QuantFormat, QuantType, quantize_static
    run = Path(a.run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    for T in BUCKETS:
        src, dst = run / "htp" / f"encoder-T{T}-fp32.onnx", run / "htp" / f"encoder-T{T}-w8a16.onnx"
        calib = Calibration(T, tok, cfg["max_len"], a.calib)
        t0 = time.time()
        quantize_static(str(src), str(dst), calib, quant_format=QuantFormat.QDQ, activation_type=QuantType.QUInt16,
                        weight_type=QuantType.QInt8, per_channel=True, calibrate_method=CalibrationMethod.MinMax,
                        op_types_to_quantize=["MatMul", "Gather", "Add", "Mul", "Softmax", "LayerNormalization",
                                              "Concat", "Neg", "Slice", "Transpose", "Reshape", "Erf", "Div"],
                        extra_options={"ActivationSymmetric": False, "WeightSymmetric": True,
                                       "CalibStridedMinMax": 1, "UseQDQContribOps": True})
        print(f"wrote {dst} from {len(calib.feeds)} calibration scenes in {time.time() - t0:.0f} s", flush=True)


@torch.no_grad()
def fake_quant_weights(enc, embedding=True):
    """Every Linear weight rounded to int8 per output channel, and (unless the embedding lookup runs on the CPU)
    the embedding per row, symmetric. Alone, with fp32 activations, it gives the weights' share of the error."""
    mods = [m for m in enc.modules() if isinstance(m, nn.Linear)]
    for mod in ([enc.embeddings.tok_embeddings] if embedding else []) + mods:
        w = mod.weight
        scale = w.abs().amax(dim=1, keepdim=True).clamp_min(1e-12) / 127
        w.copy_(torch.round(w / scale).clamp(-127, 127) * scale)


def quantize_with(w: torch.Tensor, encs: list) -> torch.Tensor:
    """Rows of w [out, in] rounded with qairt-quantizer's dumped per-channel encodings (one per output row), as the HTP
    stores them: real = scale * (q + offset), q signed for symmetric encodings and unsigned otherwise."""
    assert len(encs) == w.shape[0], (len(encs), tuple(w.shape))
    scale = torch.tensor([e["scale"] for e in encs], dtype=w.dtype, device=w.device)[:, None]
    offset = torch.tensor([e["offset"] for e in encs], dtype=w.dtype, device=w.device)[:, None]
    bits = encs[0]["bitwidth"]
    sym = torch.tensor([str(e["is_symmetric"]).lower() == "true" for e in encs], device=w.device)[:, None]
    lo = torch.where(sym, torch.full_like(scale, -2 ** (bits - 1)), torch.zeros_like(scale))
    hi = torch.where(sym, torch.full_like(scale, 2 ** (bits - 1) - 1), torch.full_like(scale, 2 ** bits - 1))
    q = torch.clamp(torch.round(w / scale) - torch.where(sym, torch.zeros_like(offset), offset), lo, hi)
    return (q + torch.where(sym, torch.zeros_like(offset), offset)) * scale


@torch.no_grad()
def apply_weight_encodings(enc, folder: Path):
    """Every branch graph's weights rounded as a qairt-quantizer variant rounded them, from its dumped encodings
    (compress/qnn/convert_branches.sh writes <graph>_encoding.json). Weight encodings depend on the weights only, so
    one bucket's dumps serve all buckets. Matched to the torch weights by output size."""
    T = int(folder.name[1:])
    for i, layer in enumerate(enc.layers):
        pa = json.loads((folder / f"attn{i:02d}_T{T}_encoding.json").read_text())["param_encodings"]
        pm = json.loads((folder / f"mlp{i:02d}_T{T}_encoding.json").read_text())["param_encodings"]
        by_len = lambda p: {len(v): v for v in p.values() if len(v) > 1}  # noqa: E731
        a, m = by_len(pa), by_len(pm)
        layer.attn.Wqkv.weight.copy_(quantize_with(layer.attn.Wqkv.weight, a[layer.attn.Wqkv.weight.shape[0]]))
        layer.attn.Wo.weight.copy_(quantize_with(layer.attn.Wo.weight, a[layer.attn.Wo.weight.shape[0]]))
        layer.mlp.Wi.weight.copy_(quantize_with(layer.mlp.Wi.weight, m[layer.mlp.Wi.weight.shape[0]]))
        w = layer.mlp.Wo.weight
        if len(MASSIVE_CHANNELS) in m:  # split Wo: the 762 ordinary rows in order, then the massive rows in list order
            massive = torch.zeros(w.shape[0], dtype=torch.bool, device=w.device)
            massive[MASSIVE_CHANNELS] = True
            q = w.clone()
            q[~massive] = quantize_with(w[~massive], m[int((~massive).sum())])
            q[MASSIVE_CHANNELS] = quantize_with(w[MASSIVE_CHANNELS], m[len(MASSIVE_CHANNELS)])
            w.copy_(q)
        else:
            w.copy_(quantize_with(w, m[w.shape[0]]))


# The quantiser's tensor names for the simulation's tags (compress/htp_branches.py's graphs, as exported).
ATTN_TENSORS = {"x": ["x"], "qkv": ["/Wqkv/MatMul_output_0_fc", "/Wqkv/MatMul_output_0"], "q": ["/Mul_2_output_0"],
                "k": ["/Mul_5_output_0"], "s": ["/Add_2_output_0"], "p": ["/Softmax_output_0"],
                "a": ["/MatMul_1_output_0"], "o": ["o"]}
MLP_TENSORS = {"m": ["m"], "wi": ["/Wi/MatMul_output_0_fc", "/Wi/MatMul_output_0"], "gelu": ["/act/Mul_1_output_0"],
               "g": ["/Mul_2_output_0"], "mo": ["mo"], "mo#massive": ["mo_massive"]}


def load_act_encodings(fq: FakeQuant, variant: str, layers: int):
    """A quantiser variant's activation ranges per bucket, for the tags above; buckets without dumps keep the
    simulation's own min-max ranges."""
    n = 0
    for T in BUCKETS:
        folder = ROOT / "work/htp/branches/dlc" / variant / f"T{T}"
        if not folder.exists():
            continue
        for i in range(layers):
            for kind, names in (("attn", ATTN_TENSORS), ("mlp", MLP_TENSORS)):
                enc = json.loads((folder / f"{kind}{i:02d}_T{T}_encoding.json").read_text())["activation_encodings"]
                for tag, candidates in names.items():
                    name = next((c for c in candidates if c in enc), None)
                    if name is None:
                        continue
                    e = enc[name][0]
                    full = f"{tag.split('#')[0]}{i}" + ("#massive" if "#" in tag else "")
                    fq.bucket_ranges[(T, full)] = (e["min"], e["max"])
                    n += 1
    for key in [k for k in fq.bucket_ranges if k[1] in fq.split_map]:  # a split tensor keeps its own two ranges
        del fq.bucket_ranges[key]
    print(f"activation ranges of {variant}: {n} tensors", flush=True)


def predict(a):
    import onnxruntime as ort
    run, dest = Path(a.run), Path(a.out)
    dest.mkdir(parents=True, exist_ok=True)
    model = load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    if a.model.startswith("torch"):  # torch QuantSim on the Mac's GPU: torch-w8, torch-a16[-residual|-other], ...
        dev = torch.device("mps")
        fq = FakeQuant()
        statics = {T: StaticEncoder(model.enc, T, fq).to(dev).eval() for T in BUCKETS}
        if "a16" in a.model:
            if "branches" in a.model:  # CPU residual; layers 7, 11, 15's MLP output split on its massive channels
                fq.split_tags, fq.split_channels = {"mo7", "mo11", "mo15"}, MASSIVE_CHANNELS
            fq.mode = "calib"
            with torch.no_grad():
                for T in BUCKETS:
                    for feed in Calibration(T, tok, cfg["max_len"], a.calib).feeds:
                        statics[T](torch.from_numpy(feed["input_ids"]).to(dev), torch.from_numpy(feed["key_bias"]).to(dev))
            fq.mode = "sim"
            if a.acts:
                load_act_encodings(fq, a.acts, len(model.enc.layers))
            fq.groups = {"residual"} if a.model.endswith("residual") else \
                {"other"} if a.model.endswith(("other", "branches")) else {"residual", "other"}
            print(f"activation ranges from {len(fq.ranges)} tensors; simulating groups {sorted(fq.groups)}", flush=True)
        if "w8" in a.model and a.weights:  # a qairt-quantizer variant's own int8 weights
            apply_weight_encodings(model.enc, ROOT / "work/htp/branches/dlc" / a.weights / "T1024")
        elif "w8" in a.model:  # with the CPU residual, the embedding lookup and its norm run on the CPU in fp32
            fake_quant_weights(model.enc, embedding="branches" not in a.model)

        class Torch:
            def __init__(self, enc):
                self.enc = enc

            @torch.no_grad()
            def run(self, _, feed):
                ids = torch.from_numpy(feed["input_ids"]).to(dev)
                self.enc.fq.T = self.enc.T
                return [self.enc(ids, torch.from_numpy(feed["key_bias"]).to(dev)).cpu().numpy()]

        sessions = {T: Torch(enc) for T, enc in statics.items()}
        model.pair.cpu(), model.null.cpu()
    else:
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = a.threads
        sessions = {T: ort.InferenceSession(str(run / "htp" / f"encoder-T{T}-{a.model}.onnx"), opts,
                                            providers=["CPUExecutionProvider"]) for T in BUCKETS}
    (dest / "config.json").write_text(json.dumps({**cfg, "htp_encoder": a.model, "buckets": BUCKETS}, indent=1))
    timing = {}
    books = a.books.split(",") if a.books else rk.SPLITS["valid"] + rk.SPLITS["test"]
    for book in books:
        rows, started, lines, enc_s = [], time.time(), 0, 0.0
        for _, ex, e in scenes([book], tok, cfg["max_len"]):
            T, n, ids, bias = padded(e, tok.pad_token_id)
            t0 = time.perf_counter()
            h = sessions[T].run(None, {"input_ids": ids.numpy(), "key_bias": bias.numpy()})[0]
            enc_s += time.perf_counter() - t0
            logits = heads(model, torch.from_numpy(h[0, :n]).float(), e)
            probs = torch.softmax(logits, dim=1)
            R = len(ex["roster"])
            for j, s in enumerate(e.spans):
                p = probs[j]
                best = int(torch.argmax(p[:R])) if R else None
                rows.append({"span_id": s["span_id"], "chapter": ex["chapter"], "book": book,
                             "name": ex["roster"][best] if best is not None else None,
                             "p_name": float(p[best]) if best is not None else 0.0, "p_null": float(p[R]),
                             "gold": s.get("gold"), "speaker": s.get("speaker"), "rules_label": s.get("rules_label"),
                             "rules_name": ex["roster"][s["rules"]] if s.get("rules") is not None else None,
                             "gold_names": [ex["roster"][i] for i in (s.get("gold") or [])]})
                lines += 1
        (dest / f"pred-{book}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        timing[book] = {"lines": lines, "seconds": round(time.time() - started, 2), "encoder_seconds": round(enc_s, 2),
                        "device": f"cpu (onnxruntime, {a.model} encoder)", "threads": a.threads}
        print(f"{book}: {lines} lines, encoder {enc_s:.1f} s", flush=True)
    (dest / "timing.json").write_text(json.dumps(timing, indent=1))


def calib(a):
    """Raw input files and an input list for qairt-quantizer, per bucket (training and validation scenes only)."""
    run = Path(a.run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    root = ROOT / "work/htp/calib"
    for T in BUCKETS:
        c = Calibration(T, tok, cfg["max_len"], a.calib)
        d = root / f"T{T}"
        d.mkdir(parents=True, exist_ok=True)
        lines = []
        for k, feed in enumerate(c.feeds):
            for name, arr in feed.items():
                arr.astype(arr.dtype.newbyteorder("<"), copy=False).tofile(d / f"{k:03d}-{name}.raw")
            lines.append(f"input_ids:=/work/calib/T{T}/{k:03d}-input_ids.raw "
                         f"key_bias:=/work/calib/T{T}/{k:03d}-key_bias.raw")
        (d / "input_list.txt").write_text("\n".join(lines) + "\n")
        print(f"T{T}: {len(c.feeds)} calibration scenes in {d}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["check", "export", "quantsim", "predict", "calib"])
    ap.add_argument("--run", default="runs/v3")
    ap.add_argument("--model", default="w8a16", choices=["fp32", "w8a16", "torch-w8", "torch-a16", "torch-w8a16",
                                                          "torch-a16-residual", "torch-a16-other",
                                                          "torch-w8a16-branches", "torch-a16-branches"])
    ap.add_argument("--out")
    ap.add_argument("--books", default="")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--calib", type=int, default=CALIB_SCENES)
    ap.add_argument("--acts", default="", help="predict, torch-*a16* modes: a quantiser variant's activation ranges "
                                                "per bucket (work/htp/branches/dlc/<variant>/T*/*_encoding.json)")
    ap.add_argument("--weights", default="", help="predict, torch-w8 modes: a quantiser variant's dumped weights "
                                                  "(work/htp/branches/dlc/<variant>/T1024/*_encoding.json)")
    a = ap.parse_args()
    {"check": check, "export": export, "quantsim": quantsim, "predict": predict, "calib": calib}[a.command](a)


if __name__ == "__main__":
    main()
