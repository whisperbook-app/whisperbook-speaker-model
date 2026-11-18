"""Run off-the-shelf BookNLP 1.0.8 ("big" English models) on one book, offline, and time it.

Run with the interpreter from eval/setup_booknlp.sh:

    work/booknlp/.venv/bin/python eval/run_booknlp.py

Three shims keep BookNLP's own models and code unchanged while running on current libraries:

1. `pkg_resources` is gone from current setuptools. BookNLP uses only `resource_filename`, so a
   stand-in module answers it from the installed package's files.
2. Current transformers no longer saves `embeddings.position_ids` in a BERT state dict, so BookNLP's
   saved state dicts carry one key the model does not expect. It is a fixed 0..n-1 range; it is dropped.
3. BookNLP builds each BERT with `from_pretrained` (downloading Google's weights), then overwrites every
   weight with its own file via a strict `load_state_dict`. Here the BERT is built from its config
   alone. A strict load fails on any missing key, so this cannot leave a weight unset.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT.parent
DEFAULT_BOOK = AI / "rune-whisperbook/integration/handoff-e2e/books/book_en_12.txt"
MODELS = ROOT / "models/booknlp"


def install_shims(models: Path) -> None:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    import importlib.util

    def resource_filename(package: str, resource: str) -> str:
        spec = importlib.util.find_spec(package)
        base = Path(spec.origin).parent if spec and spec.origin else Path(spec.submodule_search_locations[0])
        return str(base / resource)

    sys.modules["pkg_resources"] = types.SimpleNamespace(resource_filename=resource_filename)

    import torch
    import transformers

    real_load = torch.load

    def load(f, *args, **kwargs):
        state = real_load(f, *args, **kwargs)
        if isinstance(state, dict):
            for k in [k for k in state if k.endswith("embeddings.position_ids")]:
                del state[k]
        return state

    torch.load = load

    def local(name: str) -> str:
        path = models / "hf" / name
        if not (path / "config.json").exists():
            raise FileNotFoundError(f"{path}/config.json missing: run eval/setup_booknlp.sh")
        return str(path)

    def bert_from_config(cls, name, *args, **kwargs):
        return cls(transformers.BertConfig.from_pretrained(local(name)))

    transformers.BertModel.from_pretrained = classmethod(bert_from_config)
    real_tok = transformers.BertTokenizer.from_pretrained.__func__

    def tokenizer_local(cls, name, *args, **kwargs):
        return real_tok(cls, local(name), *args, **kwargs)

    transformers.BertTokenizer.from_pretrained = classmethod(tokenizer_local)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--book", type=Path, default=DEFAULT_BOOK)
    ap.add_argument("--out", type=Path, default=ROOT / "work/booknlp/out")
    ap.add_argument("--id", default="book_en_12")
    ap.add_argument("--threads", type=int, default=4, help="torch CPU threads (the cast-eval runs used 4)")
    ap.add_argument("--pipeline", default="entity,quote,coref", help="quote attribution needs entity and coref")
    args = ap.parse_args()

    install_shims(MODELS)
    import torch

    torch.set_num_threads(args.threads)
    from booknlp.booknlp import BookNLP

    t0 = time.perf_counter()
    nlp = BookNLP("en", {"pipeline": args.pipeline, "model": "big", "model_path": str(MODELS)})
    t1 = time.perf_counter()
    nlp.process(str(args.book), str(args.out), args.id)
    t2 = time.perf_counter()

    timing = {
        "book": str(args.book.relative_to(AI)) if args.book.is_relative_to(AI) else str(args.book),
        "pipeline": args.pipeline,
        "model": "big",
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "torch_threads": torch.get_num_threads(),
        "load_seconds": round(t1 - t0, 2),
        "process_seconds": round(t2 - t1, 2),
        "torch": torch.__version__,
        "python": sys.version.split()[0],
    }
    (args.out / "timing.json").write_text(json.dumps(timing, indent=1) + "\n")
    print(json.dumps(timing, indent=1))


if __name__ == "__main__":
    main()
