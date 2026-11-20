"""Phase 3: does Cast's `en-speaker-ranker-v1` give v3's answers? A replay through Cast's own CLI.

    python3 eval/phase3_parity.py --book pdnc-TheAgeOfInnocence \
        --cast ../wb-worktrees/cast-en-speaker-ranker/target/debug/whisperbook-cast

The requests `prep/cast_books.py` recorded (work/cast/stores/<book>/transcript/) are sent again
under the ranker profile, with the two model assets granted: `cast.mentions` per chapter (titled
names kept), `cast.reconcile`, then `cast.attribute` per chapter on the new artifacts. The store is a scratch copy under work/phase3/ that links the recorded objects and
the model files; nothing is written to the recorded store or to any sibling repository.

Three comparisons, each against the Python pipeline v3 was trained and scored with:
- scenes (roster, text, mentions, spans, rules, facts) against work/examples/<book>.jsonl, from the
  debug build's dump (`WB_RANKER_DEBUG_DUMP`);
- the model's best name and probability per span against runs/v3/pred-<book>.jsonl;
- the answer, rules first, then the model at 0.977, as eval/phase1_check.py counts it.
And the decisions Cast returns: how many model answers became a candidate, and how.
Needs ONNX Runtime: ORT_DYLIB_PATH (default: the venv's onnxruntime library).

The NPU path (`--path htp`, profile en-speaker-ranker-v1-htp) runs on the phone only. With --emit, the Mac runs
the chain's mentions and reconcile under that profile and writes the attribute calls without running them;
bench/cast/run_ranker_htp_phone.sh replays the whole chain on the phone with a check build (CHECK=1
bench/cast/build_android.sh) and pulls its dump, events and outputs. Then `--path htp --phone <emit>/phone`
compares them against fix 1's phone predictions, runs/v3-htp-phone-w-percentile/pred-<book>.jsonl, at 0.974.

The GPU path (`--path gpu`, profile en-speaker-ranker-v1-gpu) runs on the phone only too, the same way
(bench/cast/run_ranker_gpu_phone.sh), and is compared against the GPU pack's own phone predictions,
runs/v3-gpu-cast-fp16/pred-<book>.jsonl (bench/gpu/run_probe_phone.sh, then gpu.py collect --residual), at 0.977.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAU = 0.977
GRAPH = ROOT / "runs/v3/onnx/ranker-fp32.onnx"
TOKENIZER = ROOT / "models/ettin-encoder-150m/tokenizer.json"
REFS = [
    {"schema_id": "whisperbook.model_asset", "schema_version": 1,
     "sha256": "2168a69e5267283c0bea760a79fad98686d74f07542eb4719d4348dbd6062b04",
     "media_type": "application/vnd.onnx", "byte_length": 603161133},
    {"schema_id": "whisperbook.model_asset", "schema_version": 1,
     "sha256": "9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1",
     "media_type": "application/json", "byte_length": 2132967},
]
PROFILE = {"profile_id": "en-speaker-ranker-v1", "adapter_id": "whisperbook-cast", "adapter_version": "1.0.0",
           "model_assets": REFS, "settings": {}}
ASSETS = [(GRAPH, REFS[0]), (TOKENIZER, REFS[1])]  # local file, its ref: linked into the scratch store
PREDS = ROOT / "runs/v3"


def asset(path, sha, media, size):
    return Path(path), {"schema_id": "whisperbook.model_asset", "schema_version": 1, "sha256": sha,
                        "media_type": media, "byte_length": size}


# The NPU path: Cast's src/ranker/npu.rs pins, in its order.
HTP_ASSETS = [
    asset(ROOT / "runs/v3/htp/branches/heads.onnx",
          "e2f5a8a104be6d653bba6e9c9cc629a8b9d6e5f39fccf8a629fe95ca85a0c3fd", "application/vnd.onnx", 6589713),
    (TOKENIZER, REFS[1]),
    asset(ROOT / "runs/v3/htp/branches/cpu/manifest.txt",
          "a727af52b1d3405d5c86bb9edbc6e25ec2e6c368f6908e6b3d71d13283e8c2e3", "text/plain", 257),
    asset(ROOT / "runs/v3/htp/branches/cpu/emb.f32",
          "2a3da5b03931c97120fe331c0d027f860a35a5a8538e3dc7b10d927931d96a20", "application/octet-stream", 154730496),
    asset(ROOT / "runs/v3/htp/branches/cpu/norms.f32",
          "41d04d22d3c57cc246caa50bacefcef85c5d6867757531b5b2a5e68dd1084704", "application/octet-stream", 138240),
] + [
    asset(ROOT / f"work/htp/branches/ctx/w-percentile/branches_T{t}.bin", sha, "application/octet-stream", size)
    for t, sha, size in (
        ("1024", "3bc9fbe80b7d90e6b2a93deb7104e0ae523042179617a7579c4cf5c0bf47d8f7", 127102976),
        ("1536", "984a3b3016ed5df62ce36f879f87553b0086ec736e4a064884230ef4a699bcdc", 147107840),
        ("2048_p0", "1bb56258f409f541e04cfe68cd8b266e2ec00ac081a3d180131255f6ca3fc5d4", 34373632),
        ("2048_p1", "796af37f695cc4bdf80cbe260c5a92b8c80808b7989bc2c86bc5920f5e697de9", 41271296),
        ("2048_p2", "f77f2fc2fca131b5b6fed1a17262e0df7ba00aa6e4eaa243d7c6e2a36773a7f9", 34476032),
        ("2048_p3", "baafbff528126e7593ed35ecdcedacef98dfecb95808d9b48b5b292d1351489e", 41197568),
    )
]


# The GPU path: Cast's src/ranker/gpu.rs pins, in its order.
GPU_ASSETS = [
    HTP_ASSETS[0],
    (TOKENIZER, REFS[1]),
    asset(ROOT / "work/gpu/pack/encoder.dlc",
          "831cfb87821c831357028453aa6cfc8930a03a951f1c8e507252fab34500879c", "application/octet-stream", 316589248),
]
PHONE_ONLY = ("en-speaker-ranker-v1-htp", "en-speaker-ranker-v1-gpu")


def use_gpu():
    """Switches the module to the GPU path: its profile, assets, threshold and the GPU pack's phone predictions."""
    global REFS, PROFILE, ASSETS, TAU, PREDS
    ASSETS = GPU_ASSETS
    REFS = [r for _, r in ASSETS]
    PROFILE = dict(PROFILE, profile_id="en-speaker-ranker-v1-gpu", model_assets=REFS)
    TAU = 0.977
    PREDS = ROOT / "runs/v3-gpu-cast-fp16"


def use_htp():
    """Switches the module to the NPU path: its profile, assets, threshold and fix 1's phone predictions."""
    global REFS, PROFILE, ASSETS, TAU, PREDS
    ASSETS = HTP_ASSETS
    REFS = [r for _, r in ASSETS]
    PROFILE = dict(PROFILE, profile_id="en-speaker-ranker-v1-htp", model_assets=REFS)
    TAU = 0.974
    PREDS = ROOT / "runs/v3-htp-phone-w-percentile"


def link_store(book: str) -> Path:
    src = ROOT / f"work/cast/stores/{book}/stores/cast/objects"
    store = ROOT / f"work/phase3/store-{book}"
    objects = store / "objects"
    objects.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        dst = objects / f.name
        if not dst.exists():
            os.link(f, dst)
    for f, ref in ASSETS:
        dst = objects / ref["sha256"]
        if not dst.exists():
            os.link(f, dst)
    return store


EMIT: list = []  # (name, invocation) in run order, when --emit is given


def call(cast: Path, store: Path, env: dict, req: dict, n: str) -> dict:
    inv = {"execution_id": f"parity-{n}", "attempt_id": "1", "request": req}
    EMIT.append((n, inv))
    out = subprocess.run([str(cast), "execute", "--store", str(store)], input=json.dumps(inv), text=True,
                         capture_output=True, env=env, check=False)
    events = [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
    last = events[-1] if events else {}
    if "result" not in last:
        raise SystemExit(f"{req['operation_id']} {n}: exit {out.returncode}; {last.get('error') or ''} "
                         f"stdout {out.stdout[-1500:]!r} stderr {out.stderr[-1500:]!r}")
    return last["result"]


def output(result: dict, schema: str) -> dict:
    return next(o for o in result["output_refs"] if o["schema_id"] == schema)


def run_book(book: str, cast: Path, store: Path, dump: Path, ort: str):
    """The profile's own chain: mentions per chapter (titles kept), reconcile, then attribute per
    chapter, each recorded request re-pointed at the new artifacts and granted the model assets."""
    dump.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, ORT_DYLIB_PATH=ort, WB_RANKER_DEBUG_DUMP=str(dump))
    transcript = sorted(glob.glob(str(ROOT / f"work/cast/stores/{book}/transcript/*.json")))
    load = lambda f: json.loads(Path(f).read_text())  # noqa: E731
    swap = {}  # old artifact sha -> new ref

    def repoint(v):
        if isinstance(v, dict):
            if v.get("sha256") in swap:
                return swap[v["sha256"]]
            return {k: repoint(x) for k, x in v.items()}
        if isinstance(v, list):
            return [repoint(x) for x in v]
        return v

    def prepared(req):
        req = repoint(req)
        req["execution_profile"] = PROFILE
        req["input_artifacts"] = req["input_artifacts"] + REFS
        return req

    for k, f in enumerate(f for f in transcript if f.endswith("cast.mentions.json")):
        rec = load(f)
        old = output(rec["events"][-1]["result"], "whisperbook.mentions")
        swap[old["sha256"]] = output(call(cast, store, env, prepared(rec["request"]), f"m{k}"), "whisperbook.mentions")
    rec = load(next(f for f in transcript if f.endswith("cast.reconcile.json")))
    old = output(rec["events"][-1]["result"], "whisperbook.cast_candidates")
    cands_ref = output(call(cast, store, env, prepared(rec["request"]), "r"), "whisperbook.cast_candidates")
    swap[old["sha256"]] = cands_ref
    candidates = json.loads((store / "objects" / cands_ref["sha256"]).read_bytes())
    labels = {c["candidate_id"]: c["labels"] for c in candidates["candidates"]}
    decisions, observations, seconds = {}, [], 0.0
    for k, f in enumerate(f for f in transcript if f.endswith("cast.attribute.json")):
        if PROFILE["profile_id"] in PHONE_ONLY:
            # The NPU and GPU paths run on the phone only: the call is written for the replay, not run here.
            EMIT.append((f"a{k}", {"execution_id": f"parity-a{k}", "attempt_id": "1",
                                   "request": prepared(load(f)["request"])}))
            continue
        t0 = time.time()
        result = call(cast, store, env, prepared(load(f)["request"]), f"a{k}")
        seconds += time.time() - t0
        observations += result.get("quality_observations", [])
        att = json.loads((store / "objects" / output(result, "whisperbook.attribution")["sha256"]).read_bytes())
        for d in att["decisions"]:
            decisions[d["span_id"]] = d
    return decisions, observations, seconds, labels


def phone_results(phone: Path):
    """Decisions, observations, seconds and candidate labels of a phone replay: its events (one file per
    invocation), the attribution and candidate objects they name (pulled into objects/), and the replay's log."""
    decisions, observations, seconds, labels = {}, [], 0.0, {}
    objects = phone / "objects"
    for f in sorted(phone.glob("*.events.ndjson")):
        last = json.loads(f.read_text().splitlines()[-1])
        if last.get("type") != "completed":
            raise SystemExit(f"{f.name}: {last.get('type')} {last.get('error')}")
        result = last["result"]
        for o in result["output_refs"]:
            body = json.loads((objects / o["sha256"]).read_bytes())
            if o["schema_id"] == "whisperbook.attribution":
                observations += result.get("quality_observations", [])
                for d in body["decisions"]:
                    decisions[d["span_id"]] = d
            elif o["schema_id"] == "whisperbook.cast_candidates":
                labels = {c["candidate_id"]: c["labels"] for c in body["candidates"]}
    for line in (phone / "log.txt").read_text().splitlines():
        parts = line.split("\t")
        if len(parts) > 1 and "-a" in parts[0] and parts[1].endswith(" ms"):
            seconds += float(parts[1][:-3]) / 1e3
    return decisions, observations, seconds, labels


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--book", default="pdnc-TheAgeOfInnocence")
    ap.add_argument("--cast", type=Path, required=True)
    ap.add_argument("--ort", default=next(iter(glob.glob(str(ROOT / ".venv/lib/python3*/site-packages/onnxruntime/capi/libonnxruntime*.dylib"))), ""))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-run", action="store_true", help="compare the last run's dump only")
    ap.add_argument("--emit", type=Path, help="also write the invocations, in order, and the input objects they need")
    ap.add_argument("--path", choices=("cpu", "htp", "gpu"), default="cpu")
    ap.add_argument("--phone", type=Path, help="compare a phone replay pulled by run_ranker_htp_phone.sh (dump/, "
                    "events, objects/) instead of running")
    a = ap.parse_args()
    if a.path == "htp":
        use_htp()
    elif a.path == "gpu":
        use_gpu()
    store = link_store(a.book)
    suffix = "" if a.path == "cpu" else f"-{a.path}"
    dump = ROOT / f"work/phase3/dump-{a.book}{suffix}"
    if a.phone:
        dump = a.phone / "dump"
        decisions, observations, seconds, labels = phone_results(a.phone)
    elif a.no_run:
        decisions, observations, seconds, labels = {}, [], 0.0, {}
    else:
        decisions, observations, seconds, labels = run_book(a.book, a.cast.resolve(), store, dump, a.ort)
    if a.emit and EMIT:
        # The chain's invocations in run order, and every object they are granted (inputs, the
        # model assets, and what earlier steps wrote: Cast checks such objects instead of rewriting).
        a.emit.mkdir(parents=True, exist_ok=True)
        for k, (n, inv) in enumerate(EMIT):
            (a.emit / f"{k:03d}-{n}.json").write_text(json.dumps(inv))
        need = {r["sha256"]: r["byte_length"] for _, inv in EMIT for r in inv["request"]["input_artifacts"]}
        (a.emit / "objects.json").write_text(json.dumps(sorted(need)) + "\n")

    # 1. Scenes against the training pipeline's examples, chapter by chapter, window by window.
    examples = [json.loads(l) for l in (ROOT / f"work/examples/{a.book}.jsonl").read_text().splitlines()]
    by_chapter = {}
    for ex in examples:
        by_chapter.setdefault(ex["chapter"], []).append(ex)
    scene = Counter()
    worst_fact = 0.0
    first_diff = []
    rust_answers = {}
    for f in sorted(dump.glob("*.json")):
        d = json.loads(f.read_text())
        rust_answers.update({k: tuple(v) for k, v in d["answers"].items()})
        want = by_chapter.get(d["chapter_id"], [])
        if len(want) != len(d["scenes"]):
            scene["chapters with a different number of scenes"] += 1
        for got, ex in zip(d["scenes"], want):
            scene["scenes"] += 1
            for key, g, w in (("roster", got["roster"], ex["roster"]), ("text", got["text"], ex["text"]),
                              ("mentions", [list(m) for m in got["mentions"]], [list(m) for m in ex["mentions"]])):
                if g != w:
                    scene[f"{key} differs"] += 1
                    if len(first_diff) < 5:
                        first_diff.append((d["chapter_id"], key, str(g)[:200], str(w)[:200]))
            gs = [{k: s[k] for k in ("span_id", "start", "end", "para", "rules")} for s in got["spans"]]
            ws = [{k: s.get(k) for k in ("span_id", "start", "end", "para", "rules")} for s in ex["spans"]]
            if gs != ws:
                scene["spans differ"] += 1
                if len(first_diff) < 5:
                    first_diff.append((d["chapter_id"], "spans", json.dumps(gs)[:400], json.dumps(ws)[:400]))
            # Facts: the same candidates, and values equal up to the last bits of log2 (two libms).
            for gsp, wsp in zip(got["spans"], ex["spans"]):
                g, w = gsp["facts"], wsp["facts"]
                if set(g) != set(w) or any(len(g[k]) != len(w[k]) for k in g):
                    scene["fact candidates differ"] += 1
                    continue
                for k in g:
                    worst_fact = max(worst_fact, max(abs(x - y) for x, y in zip(g[k], w[k])))

    # 2. and 3. Model answers and the rules-first answer against v3's predictions.
    preds = {r["span_id"]: r for r in map(json.loads, (PREDS / f"pred-{a.book}.jsonl").read_text().splitlines())}
    rules_name = {}
    for f in sorted(dump.glob("*.json")):
        d = json.loads(f.read_text())
        for s_ in d["scenes"]:
            for s in s_["spans"]:
                rules_name[s["span_id"]] = s_["roster"][s["rules"]] if s["rules"] is not None else None
    ans = Counter()
    dp = []
    for sid, r in preds.items():
        ans["v3 lines"] += 1
        got = rust_answers.get(sid)
        if r["rules_name"] is None and r["name"] is not None:
            if got is None:
                ans["model row missing"] += 1
            else:
                ans["same best name"] += got[0] == r["name"]
                dp.append(abs(got[1] - r["p_name"]))
        py = r["rules_name"] or (r["name"] if r["name"] is not None and r["p_name"] >= TAU else None)
        rn = rules_name.get(sid)
        rs = rn or (got[0] if got and got[1] >= TAU else None)
        ans[f"same answer (rules first, {TAU})"] += py == rs
    dp.sort()

    # 4. Cast's decisions.
    kinds = Counter(d["speaker_kind"] for d in decisions.values())
    cast_eval = None
    if a.book == "harness-en12" and decisions:
        # The cast-eval lines, judged as cast-eval judges Cast's output: the candidate's labels joined
        # by " / " (score.py), and as eval/phase1_check.py judged v3: the roster name.
        sys.path.insert(0, str(ROOT / "eval"))
        import phase1_check as pc
        score = pc.score_module()
        gold = json.loads((ROOT / "work/pdnc/pdnc-gold-en.json").read_text())["speakers"]["en"]
        chapter_of = {s: ch for ch, ids in gold.items() for s in ids}
        gold = {s: w for ch in gold.values() for s, w in ch.items()}
        cast_eval = {}
        for how in ("Cast decision (candidate labels)", "v3 roster name"):
            per = {"all": Counter(), "chapters 6 + 9": Counter()}
            for sid, g in gold.items():
                if how.startswith("Cast"):
                    d = decisions.get(sid, {})
                    name = " / ".join(labels.get(d.get("candidate_id"), [])) if d.get("speaker_kind") == "candidate" else None
                else:
                    r = preds.get(sid)
                    name = r and (r["rules_name"] or (r["name"] if r["name"] is not None and r["p_name"] >= TAU else None))
                v = score.verdict("en", g, name or None)
                per["all"][v] += 1
                if chapter_of[sid] != "chapter-1":
                    per["chapters 6 + 9"][v] += 1
            cast_eval[how] = {k: {x: c[x] for x in ("right", "wrong", "vague", "silent")} for k, c in per.items()}
    report = {
        "book": a.book, "path": a.path, "profile": PROFILE["profile_id"], "threshold": TAU,
        "predictions": str(PREDS.relative_to(ROOT)), "chapters": len(list(dump.glob("*.json"))), "seconds": round(seconds, 1),
        "scenes": dict(scene), "max |fact difference|": worst_fact, "first differences": first_diff,
        "answers": dict(ans), "max |p difference|": dp[-1] if dp else None,
        "median |p difference|": dp[len(dp) // 2] if dp else None,
        "decisions": dict(kinds), "cast-eval": cast_eval,
        "candidates": {"all": len(labels), "titled (Mr., Mrs., Ms., Dr.)": sum(1 for v in labels.values() if any(l.split()[0] in ("Mr.", "Mrs.", "Ms.", "Dr.") for l in v))},
        "observations": Counter(o["code"] for o in observations),
        "observation messages": [o["message"] for o in observations if o["code"] != "ranker_model_answers"][:5],
        "model answers by mapping": [o["message"] for o in observations if o["code"] == "ranker_model_answers"],
    }
    text = json.dumps(report, indent=1, default=dict)
    out = a.out or ROOT / f"work/phase3/parity-{a.book}{suffix}.json"
    out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    sys.exit(main())
