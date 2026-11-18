#!/usr/bin/env bash
# Install BookNLP 1.0.8 and its "big" English models into ignored folders of this repository.
#
#   work/booknlp/.venv   uv virtual environment (Python 3.13)
#   models/booknlp/      BookNLP's three model files, plus config and vocabulary of the two Google BERTs
#
# Downloads (approved by the owner before the first run; sizes in docs/phase-0.md):
#   - PyPI: the wheels in eval/requirements-booknlp.txt that the uv cache lacks, booknlp 1.0.8 (--no-deps)
#   - GitHub release: en_core_web_sm 3.8.0
#   - people.ischool.berkeley.edu/~dbamman/booknlp_models/: 3 model files, 1,196 MB
#   - huggingface.co: config.json and vocab.txt of google/bert_uncased_L-{6,12}_H-768_A-12
# Re-running skips files already present.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/work/booknlp/.venv"
MODELS="$ROOT/models/booknlp"

if [ ! -x "$VENV/bin/python" ]; then
  uv venv --python 3.13 "$VENV"
fi
VIRTUAL_ENV="$VENV" uv pip install -r "$ROOT/eval/requirements-booknlp.txt"
VIRTUAL_ENV="$VENV" uv pip install --no-deps "booknlp==1.0.8"
VIRTUAL_ENV="$VENV" uv pip install --no-deps \
  "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

mkdir -p "$MODELS"
for f in \
  entities_google_bert_uncased_L-6_H-768_A-12-v1.0.model \
  coref_google_bert_uncased_L-12_H-768_A-12-v1.0.model \
  speaker_google_bert_uncased_L-12_H-768_A-12-v1.0.1.model; do
  if [ ! -s "$MODELS/$f" ]; then
    curl -fL --retry 3 -o "$MODELS/$f.part" "https://people.ischool.berkeley.edu/~dbamman/booknlp_models/$f"
    mv "$MODELS/$f.part" "$MODELS/$f"
  fi
done

for m in google/bert_uncased_L-6_H-768_A-12 google/bert_uncased_L-12_H-768_A-12; do
  mkdir -p "$MODELS/hf/$m"
  for f in config.json vocab.txt; do
    [ -s "$MODELS/hf/$m/$f" ] || curl -fL --retry 3 -o "$MODELS/hf/$m/$f" "https://huggingface.co/$m/resolve/main/$f"
  done
done

(cd "$MODELS" && shasum -a 256 ./*.model hf/google/*/* > SHA256SUMS)
cat "$MODELS/SHA256SUMS"
