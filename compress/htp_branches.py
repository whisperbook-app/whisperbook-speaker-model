"""Phase 2, the HTP branch design: v3's encoder as 22 attention and 22 MLP graphs per bucket, the residual stream on
the CPU in fp32.

    .venv/bin/python compress/htp_branches.py check   --run runs/v3        # branch pipeline vs. the static encoder
    .venv/bin/python compress/htp_branches.py export  --run runs/v3        # runs/v3/htp/branches/
    .venv/bin/python compress/htp_branches.py export  --run runs/v3 --g-split   # runs/v3/htp/branches-g/ (see below)
    .venv/bin/python compress/htp_branches.py calib   --run runs/v3 --bucket 1024   # inputs for qairt-quantizer
    .venv/bin/python compress/htp_branches.py scenes  --run runs/v3        # work/htp/phone/scenes/ for the phone
    .venv/bin/python compress/htp_branches.py collect --run runs/v3 --logits work/htp/phone/out/logits.bin \
        --out runs/v3-htp-phone                                            # the phone's logits -> pred files
    .venv/bin/python compress/htp_branches.py reference --run runs/v3 --scene <file> --dump <dir>   # per layer

**What runs where, per layer i** (the runner, bench/htp/wb_htp_ranker.c, does exactly this):
- CPU, fp32: `x = attn_norm_i(h)` (layer 0 has no norm), quantised to the graph's 16-bit input;
- HTP: `o = attn_i(x, bias)`: Wqkv, rotary, attention, Wo;
- CPU: `h = h + o`, then `m = mlp_norm_i(h)`;
- HTP: `mo = mlp_i(m)`: Wi, GeGLU, Wo. In layers 7, 11 and 15, Wo is split in two outputs: the 6 massive channels
  (up to ±37,000) and the other 762, so each has its own 16-bit range. With `--g-split`, the GeGLU product's own
  massive channels (1 in layers 7 and 11, 3 in layer 15; up to 6,018 where the others stay under about 27) are
  computed apart from the rest, through split Wi rows and Wo columns, so they too get their own 16-bit range;
- CPU: `h = h + mo`.
Before the layers, the CPU looks up the token embeddings and applies their norm; after them, `heads.onnx` (ONNX
Runtime, fp32) applies the final norm, the pooling and the pair and "no one" heads to the real tokens.

**Attention bias.** Global layers take `key_bias` [1, 1, 1, T]: 0 on real tokens, -40 on padding. Local layers take
`local_bias` [1, 1, T, T]: 0 where the key is a real token within ±64 of the query, else -40. (The static encoder adds
the two masks, so a padded key outside the window gets -80 there; e^-40 and e^-80 are both 0 at 16 bits.)

**Calibration** uses training and validation scenes only (htp_encoder.Calibration), never the test novels, and the
fp32 pipeline's own inputs to each graph.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "compress"))
import htp_encoder as he  # noqa: E402
import onnx_ranker as ox  # noqa: E402

rk = he.rk
SPLIT_LAYERS = (7, 11, 15)  # whose MLP output carries the massive channels
WINDOW = 64
OPSET = 18
OUT = "htp/branches"  # under the run folder
OUT_G = "htp/branches-g"  # the g split: its MLP graphs for layers 7, 11 and 15, links to OUT for the rest
PHONE = ROOT / "work/htp/phone"


def local_bias(key_bias: torch.Tensor) -> torch.Tensor:
    """[1, 1, 1, T] key bias -> [1, 1, T, T]: 0 for a real key within ±WINDOW of the query, else MASK."""
    T = key_bias.shape[-1]
    idx = torch.arange(T, device=key_bias.device)
    inside = ((idx[None] - idx[:, None]).abs() <= WINDOW)[None, None] & (key_bias == 0)
    return torch.where(inside, 0.0, he.MASK).float()


class AttnBranch(nn.Module):
    """Layer i's attention branch, from its normed input to Wo's output."""

    def __init__(self, static: he.StaticEncoder, i: int):
        super().__init__()
        layer = static.layers[i]
        self.T, self.H, self.D, self.scale = static.T, static.H, static.D, static.qk_scale
        self.Wqkv, self.Wo = layer.attn.Wqkv, layer.attn.Wo
        self.local = static.local[i]
        name = "l" if self.local else "g"
        self.register_buffer("cos", getattr(static, f"cos_{name}").clone())
        self.register_buffer("sin", getattr(static, f"sin_{name}").clone())

    def forward(self, x, bias):
        T, H, D = self.T, self.H, self.D
        qkv = self.Wqkv(x).view(1, T, 3, H, D)
        q, k, v = (qkv[:, :, j].transpose(1, 2) for j in range(3))
        q = (q * self.cos + he.rotate_half(q) * self.sin) * self.scale
        k = (k * self.cos + he.rotate_half(k) * self.sin) * self.scale
        attn = torch.softmax(q @ k.transpose(2, 3) + bias, dim=-1) @ v
        return self.Wo(attn.transpose(1, 2).reshape(1, T, H * D))


class MlpBranch(nn.Module):
    """Layer i's MLP branch, from its normed input to Wo's output; split on the massive channels if asked.

    `split`: Wo's output in two, the residual stream's 6 massive channels and the other 762 (two graph outputs).
    `g_channels` (the g split): the GeGLU product's own massive channels (htp_encoder.G_MASSIVE) computed apart from
    the others, so that each part is its own tensor with its own 16-bit range on the HTP. Wi's rows (input and gate)
    and Wo's columns are split the same way, so the arithmetic is v3's, regrouped: no gather, only smaller matmuls.
    """

    def __init__(self, layer, split: bool, g_channels: list[int] | None = None):
        super().__init__()
        self.act, self.split, self.g_split = layer.mlp.act, split, bool(g_channels)
        w = layer.mlp.Wo.weight.detach()
        massive = torch.zeros(w.shape[0], dtype=torch.bool)
        massive[he.MASSIVE_CHANNELS] = True
        if split:
            self.register_buffer("main_idx", torch.nonzero(~massive).flatten())
            self.register_buffer("massive_idx", torch.tensor(he.MASSIVE_CHANNELS))
        if self.g_split:
            assert layer.mlp.Wi.bias is None and layer.mlp.Wo.bias is None
            wi, inter = layer.mlp.Wi.weight.detach(), w.shape[1]
            gm = torch.zeros(inter, dtype=torch.bool)
            gm[g_channels] = True
            gparts = [torch.nonzero(~gm).flatten(), torch.tensor(g_channels)]  # g's main channels, then its massive
            rows = [torch.nonzero(~massive).flatten(), torch.tensor(he.MASSIVE_CHANNELS)] if split \
                else [torch.arange(w.shape[0])]
            self.Wi_parts = nn.ModuleList()
            for gi in gparts:  # each part's input rows, then its gate rows
                lin = nn.Linear(wi.shape[1], 2 * len(gi), bias=False)
                with torch.no_grad():
                    lin.weight.copy_(torch.cat([wi[gi], wi[inter + gi]]))
                self.Wi_parts.append(lin)
            self.Wo_parts = nn.ModuleList()  # [output part][g part]
            for r in rows:
                pair = nn.ModuleList()
                for gi in gparts:
                    lin = nn.Linear(len(gi), len(r), bias=False)
                    with torch.no_grad():
                        lin.weight.copy_(w[r][:, gi])
                    pair.append(lin)
                self.Wo_parts.append(pair)
        elif split:
            self.Wi = layer.mlp.Wi
            self.main = nn.Linear(w.shape[1], int((~massive).sum()), bias=False)
            self.massive = nn.Linear(w.shape[1], len(he.MASSIVE_CHANNELS), bias=False)
            with torch.no_grad():
                self.main.weight.copy_(w[~massive])
                self.massive.weight.copy_(w[he.MASSIVE_CHANNELS])
        else:
            self.Wi, self.Wo = layer.mlp.Wi, layer.mlp.Wo

    def forward(self, m):
        if self.g_split:
            g = []
            for lin in self.Wi_parts:
                inp, gate = lin(m).chunk(2, dim=-1)
                g.append(self.act(inp) * gate)
            outs = tuple(pair[0](g[0]) + pair[1](g[1]) for pair in self.Wo_parts)
            return outs if self.split else outs[0]
        inp, gate = self.Wi(m).chunk(2, dim=-1)
        g = self.act(inp) * gate
        return (self.main(g), self.massive(g)) if self.split else self.Wo(g)

    def merge(self, out):
        if not self.split:
            return out
        main, massive = out
        mo = torch.empty(*main.shape[:-1], main.shape[-1] + massive.shape[-1], device=main.device)
        mo[..., self.main_idx] = main
        mo[..., self.massive_idx] = massive
        return mo


class Branches(nn.Module):
    """The whole encoder as the runner computes it: CPU residual stream and norms, branch graphs in between."""

    def __init__(self, enc, T: int, g_split: bool = False):
        super().__init__()
        self.static = he.StaticEncoder(enc, T)
        self.enc, self.T = enc, T
        L = len(enc.layers)
        self.attn = nn.ModuleList(AttnBranch(self.static, i) for i in range(L))
        self.mlp = nn.ModuleList(MlpBranch(enc.layers[i], i in SPLIT_LAYERS, he.G_MASSIVE.get(i) if g_split else None)
                                 for i in range(L))

    def forward(self, input_ids, key_bias, hook=None, graphs=None):
        """`hook(kind, i, tensor)` sees each graph's inputs; `graphs` replaces branch calls (kind, i, inputs)."""
        enc = self.enc
        h = enc.embeddings.norm(enc.embeddings.tok_embeddings(input_ids))
        lb = local_bias(key_bias)
        for i, layer in enumerate(enc.layers):
            x = layer.attn_norm(h)
            bias = lb if self.attn[i].local else key_bias
            if hook:
                hook("attn", i, (x, bias))
            o = graphs("attn", i, (x, bias)) if graphs else self.attn[i](x, bias)
            h = h + o
            m = layer.mlp_norm(h)
            if hook:
                hook("mlp", i, (m,))
            out = graphs("mlp", i, (m,)) if graphs else self.mlp[i](m)
            h = h + self.mlp[i].merge(out)
        return h  # the residual stream; heads.onnx applies the final norm


class Heads(nn.Module):
    """The final norm, the pooling and the pair and "no one" heads, on the real tokens' residual stream [n, 768]."""

    def __init__(self, model: rk.Ranker):
        super().__init__()
        self.norm, self.pair, self.null = model.enc.final_norm, model.pair, model.null

    def forward(self, hidden, span_pool, para_pool, name_pool, mention_pool, facts, has_mention):
        h = self.norm(hidden)
        span, para = span_pool @ h, para_pool @ h
        name, ment = name_pool @ h, mention_pool @ h
        S, R = span.shape[0], name.shape[0]
        x = torch.cat([span[:, None].expand(S, R, -1), para[:, None].expand(S, R, -1), name[None].expand(S, R, -1),
                       ment[None].expand(S, R, -1), span[:, None] * name[None], para[:, None] * name[None],
                       facts, has_mention], dim=-1)
        scores = self.pair(x).squeeze(-1)
        null = self.null(torch.cat([span, para], dim=-1))
        return torch.cat([scores, null], dim=1)


def graph_name(kind: str, i: int, T: int) -> str:
    return f"{kind}{i:02d}_T{T}"


@torch.no_grad()
def check(a):
    """The branch pipeline against the static encoder (fp32), then through the heads against v3's own logits."""
    run = Path(a.run)
    model = he.load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    branches = {T: Branches(model.enc, T, a.g_split).eval() for T in he.BUCKETS}
    heads = Heads(model).eval()
    wrapped = ox.Exportable(model).eval()
    worst_h, worst_l, n = 0.0, 0.0, 0
    for _, ex, e in he.scenes(rk.SPLITS["valid"], tok, cfg["max_len"]):
        T, k, ids, bias = he.padded(e, tok.pad_token_id)
        ref = branches[T].static(ids, bias)[0, :k]
        h = branches[T](ids, bias)[0, :k]
        worst_h = max(worst_h, float((model.enc.final_norm(h) - ref).abs().max()))
        feed = ox.tensors(e)
        got = heads(h, *[feed[x] for x in ox.INPUTS[1:]])
        worst_l = max(worst_l, float((got - wrapped(**feed)).abs().max()))
        n += 1
        if n == a.limit:
            break
    print(f"{n} validation scenes: max |hidden difference| {worst_h:.2e} (vs. the static encoder), "
          f"max |logit difference| {worst_l:.2e} (vs. v3)")


@torch.no_grad()
def export(a):
    """Every branch graph as ONNX, the heads as ONNX, and the CPU side's weights and manifest."""
    run = Path(a.run)
    out = run / (OUT_G if a.g_split else OUT)
    model = he.load(run)
    enc = model.enc
    for T in he.BUCKETS:
        d = out / f"T{T}"
        d.mkdir(parents=True, exist_ok=True)
        br = Branches(enc, T, a.g_split).eval()
        x = torch.zeros(1, T, enc.config.hidden_size)
        if a.g_split:  # only the g-split MLP graphs are new; every other graph links to the baseline's ONNX
            for f in sorted((run / OUT / f"T{T}").glob("*.onnx")):
                link = d / f.name
                if link.is_symlink() or link.exists():
                    link.unlink()
                if not any(f.name == f"{graph_name('mlp', i, T)}.onnx" for i in he.G_MASSIVE):
                    link.symlink_to(Path("../..") / Path(OUT).name / f"T{T}" / f.name)
            for i in he.G_MASSIVE:
                torch.onnx.export(br.mlp[i], (x,), str(d / f"{graph_name('mlp', i, T)}.onnx"), input_names=["m"],
                                  output_names=["mo", "mo_massive"], opset_version=OPSET, dynamo=False,
                                  do_constant_folding=True)
            print(f"T{T}: {len(he.G_MASSIVE)} g-split MLP graphs in {d}, the others linked to {OUT}", flush=True)
            continue
        for i in range(len(enc.layers)):
            local = br.attn[i].local
            bias = torch.zeros(1, 1, T, T) if local else torch.zeros(1, 1, 1, T)
            torch.onnx.export(br.attn[i], (x, bias), str(d / f"{graph_name('attn', i, T)}.onnx"),
                              input_names=["x", "local_bias" if local else "key_bias"], output_names=["o"],
                              opset_version=OPSET, dynamo=False, do_constant_folding=True)
            outs = ["mo", "mo_massive"] if br.mlp[i].split else ["mo"]
            torch.onnx.export(br.mlp[i], (x,), str(d / f"{graph_name('mlp', i, T)}.onnx"), input_names=["m"],
                              output_names=outs, opset_version=OPSET, dynamo=False, do_constant_folding=True)
        print(f"T{T}: {2 * len(enc.layers)} graphs in {d}", flush=True)
    if a.g_split:  # the heads and the CPU side are the baseline's (the graphs' inputs and outputs do not change)
        return

    heads = Heads(model).eval()
    e = ox.sample_scene(run)
    feed = ox.tensors(e)
    hidden = Branches(enc, he.bucket_for(e.input_ids.shape[1]))
    T, k, ids, bias = he.padded(e, rk.AutoTokenizer.from_pretrained(rk.BASE).pad_token_id)
    h = hidden(ids, bias)[0, :k]
    args = (h, *[feed[x] for x in ox.INPUTS[1:]])
    names = ["hidden"] + ox.INPUTS[1:]
    dyn = {"hidden": {0: "T"}, "span_pool": {0: "S", 1: "T"}, "para_pool": {0: "S", 1: "T"},
           "name_pool": {0: "R", 1: "T"}, "mention_pool": {0: "R", 1: "T"}, "facts": {0: "S", 1: "R"},
           "has_mention": {0: "S", 1: "R"}, "logits": {0: "S", 1: "R1"}}
    path = out / "heads.onnx"
    torch.onnx.export(heads, args, str(path), input_names=names, output_names=["logits"], dynamic_axes=dyn,
                      opset_version=OPSET, dynamo=False, do_constant_folding=True)
    import onnxruntime as ort
    got = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run(
        None, {n_: t.numpy() for n_, t in zip(names, args)})[0]
    print(f"wrote {path}: max |logit difference| vs. torch {np.abs(got - heads(*args).numpy()).max():.2e}")

    cpu = out / "cpu"
    cpu.mkdir(exist_ok=True)
    f32 = lambda t: t.detach().float().contiguous().numpy().astype("<f4")  # noqa: E731
    f32(enc.embeddings.tok_embeddings.weight).tofile(cpu / "emb.f32")
    norms = [enc.embeddings.norm.weight]
    for layer in enc.layers:
        norms.append(layer.attn_norm.weight if isinstance(layer.attn_norm, nn.LayerNorm)
                     else torch.ones(enc.config.hidden_size))
        norms.append(layer.mlp_norm.weight)
    f32(torch.stack(norms)).tofile(cpu / "norms.f32")
    c = enc.config
    st = Branches(enc, he.BUCKETS[0]).static
    manifest = [
        "wbhtp 1",
        f"hidden {c.hidden_size}",
        f"vocab {c.vocab_size}",
        f"layers {c.num_hidden_layers}",
        f"pad_id {c.pad_token_id}",
        f"eps {c.norm_eps}",
        f"mask {he.MASK}",
        f"window {WINDOW}",
        "buckets " + " ".join(map(str, he.BUCKETS)),
        "local " + " ".join("1" if x else "0" for x in st.local),
        "attn_norm " + " ".join("1" if isinstance(layer.attn_norm, nn.LayerNorm) else "0" for layer in enc.layers),
        "split " + " ".join(map(str, SPLIT_LAYERS)),
        "massive " + " ".join(map(str, he.MASSIVE_CHANNELS)),
    ]
    (cpu / "manifest.txt").write_text("\n".join(manifest) + "\n")
    print(f"wrote {cpu}: emb.f32, norms.f32 [1 + 2 x {c.num_hidden_layers}, {c.hidden_size}], manifest.txt")


@torch.no_grad()
def calib(a):
    """Each graph's fp32 inputs on the bucket's calibration scenes (training and validation only), as raw files and one
    input list per graph for qairt-quantizer. Paths in the lists are as the QAIRT container sees work/htp (/work)."""
    run = Path(a.run)
    model = he.load(run)
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    only = set(a.graphs.split(",")) if a.graphs else set()  # e.g. mlp07,mlp11,mlp15
    for T in ([a.bucket] if a.bucket else he.BUCKETS):
        root = ROOT / "work/htp/branches/calib" / f"T{T}"
        root.mkdir(parents=True, exist_ok=True)
        br = Branches(model.enc, T).to(dev).eval()
        feeds = he.Calibration(T, tok, cfg["max_len"], a.calib).feeds
        lists: dict[str, list[str]] = {}
        t0 = time.time()
        for k, feed in enumerate(feeds):
            ids = torch.from_numpy(feed["input_ids"]).to(dev)
            kb = torch.from_numpy(feed["key_bias"]).to(dev)
            lb = local_bias(kb)
            if not only or any(g.startswith("attn") for g in only):
                kb.cpu().numpy().astype("<f4").tofile(root / f"{k:03d}-key_bias.raw")
                lb.cpu().numpy().astype("<f4").tofile(root / f"{k:03d}-local_bias.raw")

            def hook(kind, i, inputs):
                g = graph_name(kind, i, T)
                if only and g.split("_")[0] not in only:
                    return
                (root / g).mkdir(exist_ok=True)
                inputs[0].cpu().numpy().astype("<f4").tofile(root / g / f"{k:03d}.raw")
                first = "x" if kind == "attn" else "m"
                line = f"{first}:=/work/branches/calib/T{T}/{g}/{k:03d}.raw"
                if kind == "attn":
                    b = "local_bias" if br.attn[i].local else "key_bias"
                    line += f" {b}:=/work/branches/calib/T{T}/{k:03d}-{b}.raw"
                lists.setdefault(g, []).append(line)

            br(ids, kb, hook=hook)
        for g, lines in lists.items():
            (root / g / "input_list.txt").write_text("\n".join(lines) + "\n")
        print(f"T{T}: {len(feeds)} calibration scenes, {len(lists)} graphs, in {root} ({time.time() - t0:.0f} s)",
              flush=True)


def write_scene(path: Path, feed: dict, lines: int):
    """bench/export_scenes.py's WBRS format (the seven tensors of compress/onnx_ranker.py's graph)."""
    types = {"float32": 1, "int64": 7}
    with path.open("wb") as f:
        f.write(b"WBRS" + struct.pack("<III", 1, lines, len(ox.INPUTS)))
        for name in ox.INPUTS:
            arr = feed[name]
            f.write(struct.pack("<I", len(name)) + name.encode())
            f.write(struct.pack("<II", types[str(arr.dtype)], arr.ndim))
            f.write(struct.pack(f"<{arr.ndim}q", *arr.shape))
            f.write(arr.astype(arr.dtype.newbyteorder("<"), copy=False).tobytes())


def scenes(a):
    """Every scene with dialogue of the check's books, in book order, for the phone; index.json maps file -> scene."""
    run = Path(a.run)
    cfg = json.loads((run / "config.json").read_text())
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    d = PHONE / "scenes"
    d.mkdir(parents=True, exist_ok=True)
    index, n = [], 0
    books = a.books.split(",") if a.books else rk.SPLITS["valid"] + rk.SPLITS["test"]
    for book in books:
        for j, ex in enumerate(rk.load(book)):
            e = rk.Encoded(ex, tok, cfg["max_len"])
            if not e.spans:
                continue
            name = f"s{n:04d}.bin"
            write_scene(d / name, {k: v.numpy() for k, v in ox.tensors(e).items()}, len(e.spans))
            index.append({"file": name, "book": book, "example": j, "tokens": int(e.input_ids.shape[1]),
                          "bucket": he.bucket_for(e.input_ids.shape[1]), "lines": len(e.spans)})
            n += 1
            if a.limit and n == a.limit:
                break
    (PHONE / "index.json").write_text(json.dumps(index, indent=0) + "\n")
    mb = sum(p.stat().st_size for p in d.iterdir()) / 1e6
    print(f"wrote {n} scenes ({sum(x['lines'] for x in index)} lines, {mb:.0f} MB) to {d}")


def read_logits(path: Path) -> dict[str, np.ndarray]:
    """The runner's output: per scene, u32 name length, name, u32 rows, u32 cols, float32 [rows, cols]."""
    out, buf, at = {}, path.read_bytes(), 0
    while at < len(buf):
        (k,) = struct.unpack_from("<I", buf, at)
        name = buf[at + 4:at + 4 + k].decode()
        rows, cols = struct.unpack_from("<II", buf, at + 4 + k)
        at += 12 + k
        out[name] = np.frombuffer(buf, "<f4", rows * cols, at).reshape(rows, cols)
        at += 4 * rows * cols
    return out


def collect(a):
    """The phone's logits -> pred-<book>.jsonl, as compress/onnx_ranker.py predict writes them."""
    run, dest = Path(a.run), Path(a.out)
    dest.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((run / "config.json").read_text())
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    logits = read_logits(Path(a.logits))
    index = json.loads((PHONE / "index.json").read_text())
    missing = [s["file"] for s in index if s["file"] not in logits]
    if missing and not a.partial:
        raise SystemExit(f"{len(missing)} scenes have no logits, e.g. {missing[:3]} (--partial to skip them)")
    by_book: dict[str, list] = {}
    for s in index:
        if s["file"] in logits:
            by_book.setdefault(s["book"], []).append(s)
    (dest / "config.json").write_text(json.dumps({**cfg, "htp": "phone, branch graphs", "logits": a.logits},
                                                 indent=1))
    for book, items in by_book.items():
        examples = rk.load(book)
        rows = []
        for s in items:
            ex = examples[s["example"]]
            e = rk.Encoded(ex, tok, cfg["max_len"])
            probs = torch.softmax(torch.from_numpy(logits[s["file"]].copy()).float(), dim=1)
            R = len(ex["roster"])
            assert probs.shape == (len(e.spans), R + 1), (s, probs.shape)
            for j, sp in enumerate(e.spans):
                p = probs[j]
                best = int(torch.argmax(p[:R])) if R else None
                rows.append({"span_id": sp["span_id"], "chapter": ex["chapter"], "book": book,
                             "name": ex["roster"][best] if best is not None else None,
                             "p_name": float(p[best]) if best is not None else 0.0, "p_null": float(p[R]),
                             "gold": sp.get("gold"), "speaker": sp.get("speaker"),
                             "rules_label": sp.get("rules_label"),
                             "rules_name": ex["roster"][sp["rules"]] if sp.get("rules") is not None else None,
                             "gold_names": [ex["roster"][i] for i in (sp.get("gold") or [])]})
        (dest / f"pred-{book}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(f"{book}: {len(items)} scenes, {len(rows)} lines")
    if missing:
        print(f"partial: {len(missing)} scenes without logits were left out")


@torch.no_grad()
def reference(a):
    """fp32 per-layer residual stream for one phone scene file, to compare with the runner's --dump output."""
    run = Path(a.run)
    model = he.load(run)
    pad = rk.AutoTokenizer.from_pretrained(rk.BASE).pad_token_id
    index = {s["file"]: s for s in json.loads((PHONE / "index.json").read_text())}
    s = index[Path(a.scene).name]
    tok = rk.AutoTokenizer.from_pretrained(rk.BASE)
    cfg = json.loads((run / "config.json").read_text())
    e = rk.Encoded(rk.load(s["book"])[s["example"]], tok, cfg["max_len"])
    T, n, ids, bias = he.padded(e, pad)
    br = Branches(model.enc, T).eval()
    enc = model.enc
    h = enc.embeddings.norm(enc.embeddings.tok_embeddings(ids))
    lb = local_bias(bias)
    dump, rows = Path(a.dump), []
    for i, layer in enumerate(enc.layers):  # Branches.forward, keeping the stream after each layer
        h = h + br.attn[i](layer.attn_norm(h), lb if br.attn[i].local else bias)
        h = h + br.mlp[i].merge(br.mlp[i](layer.mlp_norm(h)))
        f = dump / f"h{i:02d}.f32"
        if f.exists():
            phone = torch.from_numpy(np.fromfile(f, "<f4").reshape(T, -1))[:n]
            diff = phone - h[0, :n]
            rest = torch.ones(h.shape[-1], dtype=torch.bool)
            rest[he.MASSIVE_CHANNELS] = False
            rows.append({"layer": i, "rel_l2": round(float(diff.norm() / h[0, :n].norm()), 5),
                         "rel_l2_without_massive": round(float(diff[:, rest].norm() / h[0, :n, rest].norm()), 5),
                         "max_abs": round(float(diff.abs().max()), 3)})
            print(rows[-1])
    (dump / "compare.json").write_text(json.dumps({"scene": s, "layers": rows}, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["check", "export", "calib", "scenes", "collect", "reference"])
    ap.add_argument("--run", default="runs/v3")
    ap.add_argument("--bucket", type=int, default=0)
    ap.add_argument("--calib", type=int, default=he.CALIB_SCENES)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--books", default="")
    ap.add_argument("--logits")
    ap.add_argument("--out")
    ap.add_argument("--scene")
    ap.add_argument("--dump")
    ap.add_argument("--partial", action="store_true", help="collect: leave out scenes without logits")
    ap.add_argument("--g-split", action="store_true", help="check, export: the GeGLU product split (G_MASSIVE)")
    ap.add_argument("--graphs", default="", help="calib: only these graphs, e.g. mlp07,mlp11,mlp15")
    a = ap.parse_args()
    if a.command == "check" and not a.limit:
        a.limit = 40
    {"check": check, "export": export, "calib": calib, "scenes": scenes, "collect": collect,
     "reference": reference}[a.command](a)


if __name__ == "__main__":
    main()
