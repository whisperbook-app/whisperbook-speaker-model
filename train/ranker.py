"""The English speaker ranker: Ettin encoder, one pass per scene, a score per (line, candidate) and "no one".

Input, one scene (prep/build_examples.py):
    "<name 0> | <name 1> | ... \\n\\n<scene text>"
The encoder reads it once; each dialogue span, roster name and in-text mention is mean-pooled from its
tokens. A pair head scores every (span, candidate) from:
- the span's vector, its turn's vector (all quoted spans of the paragraph), the candidate's roster-name
  vector and its in-text mention vector, and the span × name and turn × name products;
- twelve facts per pair (prep/build_examples.py): five local ones (the name is inside the span, next to
  it in the reporting clause, in the same paragraph, its log distance, the rules' choice) and seven of
  conversation structure (who tags this turn and the turns one and two before and after, who was
  addressed in the turn before, who is addressed in this turn);
- whether the candidate is mentioned at all in the scene.
A "no one" head scores each span alone. Training maximises the probability of the right names (any alias
in the roster), or of "no one" when the speaker is not in the roster.

    .venv/bin/python train/ranker.py train --run runs/v1
    .venv/bin/python train/ranker.py predict --run runs/v1 --books pdnc-PrideAndPrejudice,harness-en12
    .venv/bin/python train/ranker.py train --run runs/v4 --examples work/examples-v4
`--examples` (default work/examples) is stored in the run's config.json; predict reads that folder unless
given its own.
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "models/ettin-encoder-150m"
EXAMPLES = ROOT / "work/examples"
SPLITS = {
    "train": ["pdnc-AlicesAdventuresInWonderland", "pdnc-AnneOfGreenGables", "pdnc-DaisyMiller", "pdnc-Emma",
              "pdnc-MansfieldPark", "pdnc-NightAndDay", "pdnc-NorthangerAbbey", "pdnc-Persuasion",
              "pdnc-SenseAndSensibility", "pdnc-TheAwakening", "pdnc-TheGambler", "pdnc-TheInvisibleMan",
              "pdnc-TheManWhoWasThursday", "pdnc-ThePictureOfDorianGray", "pdnc-TheSignOfTheFour",
              "pdnc-TheSportOfTheGods"],
    "valid": ["pdnc-TheAgeOfInnocence"],
    "test": ["pdnc-PrideAndPrejudice", "pdnc-HardTimes", "pdnc-OliverTwist", "harness-en12"],
}
NFACTS = 12  # prep/build_examples.py: 5 local facts, then 7 turn facts
DEFAULT_FACTS = [0.0, 0.0, 0.0, 1.0, 0.0] + [0.0] * 7


def examples_dir(value=None) -> Path:
    """The examples folder: a path relative to the repository, an absolute one, or the default."""
    if not value:
        return EXAMPLES
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def load(book, examples=None):
    with (examples_dir(examples) / f"{book}.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


class Encoded:
    """One scene, tokenised, with the token index lists the model pools over."""

    def __init__(self, ex, tok, max_len):
        roster = ex["roster"]
        head, ranges, pos = [], [], 0
        for i, name in enumerate(roster):
            if i:
                head.append(" | ")
                pos += 3
            ranges.append((pos, pos + len(name)))
            head.append(name)
            pos += len(name)
        shift = pos + 2
        enc = tok("".join(head) + "\n\n" + ex["text"], return_offsets_mapping=True, truncation=True,
                  max_length=max_len)
        self.input_ids = torch.tensor([enc["input_ids"]])
        content = [(t, a, b) for t, (a, b) in enumerate(enc["offset_mapping"]) if b > a]
        ends = [b for _, _, b in content]

        def tokens(a, b):
            k = bisect.bisect_right(ends, a)
            out = []
            while k < len(content) and content[k][1] < b:
                out.append(content[k][0])
                k += 1
            return out

        self.roster_tokens = [tokens(a, b) for a, b in ranges]
        mention_tokens = [[] for _ in roster]
        for i, a, b in ex["mentions"]:
            mention_tokens[i] += tokens(a + shift, b + shift)
        self.mention_tokens = mention_tokens
        self.spans, self.span_tokens = [], []
        for s in ex["spans"]:
            t = tokens(s["start"] + shift, s["end"] + shift)
            if t:
                self.spans.append(s)
                self.span_tokens.append(t)
        by_para = {}
        for s, t in zip(self.spans, self.span_tokens):
            by_para.setdefault(s.get("para"), []).extend(t)
        self.para_tokens = [by_para[s.get("para")] for s in self.spans]  # all quoted tokens of the turn
        R, S = len(roster), len(self.spans)
        facts = torch.tensor(DEFAULT_FACTS).repeat(S, R, 1)
        for j, s in enumerate(self.spans):
            for k, v in s["facts"].items():
                if int(k) < R:
                    facts[j, int(k)] = torch.tensor(v, dtype=torch.float)
        self.facts = facts
        self.has_mention = torch.tensor([[1.0 if m else 0.0] for m in mention_tokens]).view(1, R, 1).expand(S, R, 1)
        self.ex = ex


def pool_matrix(groups, length, device):
    m = torch.zeros(len(groups), length, device=device)
    for i, g in enumerate(groups):
        if g:
            m[i, g] = 1.0 / len(g)
    return m


class Ranker(nn.Module):
    def __init__(self, base, hidden=256):
        super().__init__()
        self.enc = AutoModel.from_pretrained(base, reference_compile=False)
        d = self.enc.config.hidden_size
        self.pair = nn.Sequential(nn.Linear(6 * d + NFACTS + 1, hidden), nn.GELU(), nn.Dropout(0.1),
                                  nn.Linear(hidden, hidden), nn.GELU(), nn.Linear(hidden, 1))
        self.null = nn.Sequential(nn.Linear(2 * d, hidden), nn.GELU(), nn.Linear(hidden, 1))

    def forward(self, e: Encoded, device):
        ids = e.input_ids.to(device)
        h = self.enc(input_ids=ids, attention_mask=torch.ones_like(ids)).last_hidden_state[0]
        T = h.shape[0]
        span = pool_matrix(e.span_tokens, T, device) @ h
        para = pool_matrix(e.para_tokens, T, device) @ h
        name = pool_matrix(e.roster_tokens, T, device) @ h
        ment = pool_matrix(e.mention_tokens, T, device) @ h
        S, R = span.shape[0], name.shape[0]
        x = torch.cat([span[:, None].expand(S, R, -1), para[:, None].expand(S, R, -1), name[None].expand(S, R, -1),
                       ment[None].expand(S, R, -1), span[:, None] * name[None], para[:, None] * name[None],
                       e.facts.to(device), e.has_mention.to(device)], dim=-1)
        scores = self.pair(x).squeeze(-1)
        null = self.null(torch.cat([span, para], dim=-1))
        return torch.cat([scores, null], dim=1)  # S × (R + 1); the last column is "no one"


def loss_for(logits, e: Encoded):
    R = logits.shape[1] - 1
    losses = []
    for j, s in enumerate(e.spans):
        if s.get("gold") is None:
            continue
        target = s["gold"] if s["gold"] else [R]
        target = [t for t in target if t <= R] or [R]
        row = logits[j]
        losses.append(torch.logsumexp(row, 0) - torch.logsumexp(row[target], 0))
    return torch.stack(losses).mean() if losses else None


def train(a):
    torch.manual_seed(a.seed)
    random.seed(a.seed)
    np.random.seed(a.seed)
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(BASE)
    started = time.time()
    data = [Encoded(ex, tok, a.max_len) for b in SPLITS["train"] for ex in load(b, a.examples)]
    valid = [Encoded(ex, tok, a.max_len) for b in SPLITS["valid"] for ex in load(b, a.examples)]
    print(f"encoded {len(data)} train and {len(valid)} valid scenes in {time.time() - started:.0f} s", flush=True)
    model = Ranker(BASE).to(device)
    heads = [p for n, p in model.named_parameters() if not n.startswith("enc.")]
    opt = torch.optim.AdamW([{"params": model.enc.parameters(), "lr": a.lr},
                             {"params": heads, "lr": a.head_lr}], weight_decay=0.01)
    steps = a.epochs * math.ceil(len(data) / a.accum)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / a.warmup) * max(0.0, 1 - s / max(1, steps)))
    run = Path(a.run)
    run.mkdir(parents=True, exist_ok=True)
    step, best = 0, None
    with (run / "train.log").open("a", encoding="utf-8") as log:
        for epoch in range(a.epochs):
            random.shuffle(data)
            model.train()
            t0, total, n = time.time(), 0.0, 0
            for i, e in enumerate(data):
                if not e.spans:
                    continue
                with torch.autocast(device_type=device.type, dtype=torch.bfloat16, enabled=a.bf16):
                    logits = model(e, device)
                loss = loss_for(logits.float(), e)
                if loss is None:
                    continue
                (loss / a.accum).backward()
                total, n = total + loss.item(), n + 1
                if (i + 1) % a.accum == 0 or i + 1 == len(data):
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    opt.step()
                    sched.step()
                    opt.zero_grad()
                    if a.empty_cache and device.type == "mps":
                        torch.mps.empty_cache()  # memory only: the MPS cache grows past free RAM on a busy Mac
                    step += 1
                    if step % 25 == 0:
                        msg = (f"epoch {epoch} step {step}/{steps} loss {total / max(1, n):.4f} "
                               f"{(time.time() - t0) / (i + 1):.2f} s/scene")
                        print(msg, flush=True)
                        log.write(msg + "\n")
                        log.flush()
                        total, n = 0.0, 0
            vloss = evaluate_loss(model, valid, device, a.bf16)
            msg = f"epoch {epoch} done in {time.time() - t0:.0f} s, valid loss {vloss:.4f}"
            print(msg, flush=True)
            log.write(msg + "\n")
            log.flush()
            if best is None or vloss < best:
                best = vloss
                torch.save(model.state_dict(), run / "model.pt")
    (run / "config.json").write_text(json.dumps({**vars(a), "best_valid_loss": best, "splits": SPLITS}, indent=1))


@torch.no_grad()
def evaluate_loss(model, data, device, bf16):
    model.eval()
    total, n = 0.0, 0
    for e in data:
        if not e.spans:
            continue
        with torch.autocast(device_type=device.type, dtype=torch.bfloat16, enabled=bf16):
            logits = model(e, device)
        loss = loss_for(logits.float(), e)
        if loss is not None:
            total, n = total + loss.item(), n + 1
    model.train()
    return total / max(1, n)


@torch.no_grad()
def predict(a):
    if a.device == "cpu":
        torch.set_num_threads(a.threads)
    device = torch.device(a.device if a.device != "auto" else ("mps" if torch.backends.mps.is_available() else "cpu"))
    tok = AutoTokenizer.from_pretrained(BASE)
    model = Ranker(BASE).to(device)
    model.load_state_dict(torch.load(Path(a.run) / "model.pt", map_location=device, weights_only=True))
    model.eval()
    cfg = json.loads((Path(a.run) / "config.json").read_text())
    books = a.books.split(",") if a.books else SPLITS["valid"] + SPLITS["test"]
    examples = a.examples or cfg.get("examples")
    for book in books:
        out, started, lines = [], time.time(), 0
        for ex in load(book, examples):
            e = Encoded(ex, tok, cfg["max_len"])
            if not e.spans:
                continue
            with torch.autocast(device_type=device.type, dtype=torch.bfloat16, enabled=cfg["bf16"]):
                logits = model(e, device)
            probs = torch.softmax(logits.float(), dim=1).cpu()
            R = len(ex["roster"])
            desc = set(ex.get("desc", []))
            for j, s in enumerate(e.spans):
                p = probs[j]
                best = int(torch.argmax(p[:R])) if R else None
                out.append({"span_id": s["span_id"], "chapter": ex["chapter"], "book": book,
                            "name": ex["roster"][best] if best is not None else None,
                            "p_name": float(p[best]) if best is not None else 0.0, "p_null": float(p[R]),
                            "gold": s.get("gold"), "speaker": s.get("speaker"),
                            "rules_label": s.get("rules_label"),
                            "rules_name": ex["roster"][s["rules"]] if s.get("rules") is not None else None,
                            "gold_names": [ex["roster"][i] for i in (s.get("gold") or [])],
                            # description keys on the roster (prep/build_examples.py --descriptions)
                            "is_desc": best in desc, "rules_is_desc": s.get("rules") in desc,
                            "gold_is_desc": [i in desc for i in (s.get("gold") or [])]})
                lines += 1
        seconds = time.time() - started
        suffix = "" if a.device == "auto" else f"-{a.device}"
        path = Path(a.run) / f"pred-{book}{suffix}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in out))
        print(f"{book}: {lines} lines in {seconds:.1f} s ({seconds / max(1, lines):.3f} s per line)", flush=True)
        timing = Path(a.run) / "timing.json"
        t = json.loads(timing.read_text()) if timing.exists() else {}
        t[f"{book}{suffix}"] = {"lines": lines, "seconds": round(seconds, 2), "device": device.type,
                                "threads": torch.get_num_threads() if device.type == "cpu" else None}
        timing.write_text(json.dumps(t, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["train", "predict"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--head-lr", type=float, default=3e-4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--warmup", type=int, default=50)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--bf16", action="store_true")
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--books", default="")
    ap.add_argument("--examples", default="",
                    help="examples folder (default work/examples); predict defaults to the run's own")
    ap.add_argument("--empty-cache", action="store_true",
                    help="train: release MPS's cached memory after each optimizer step (numerics unchanged)")
    ap.add_argument("--device", choices=["auto", "cpu", "mps"], default="auto")
    ap.add_argument("--threads", type=int, default=4, help="CPU threads with --device cpu (cast-eval used 4)")
    a = ap.parse_args()
    train(a) if a.command == "train" else predict(a)


if __name__ == "__main__":
    main()
