#!/bin/sh
# Stages the two Hugging Face repos under work/hf/ (not committed), each file checked against its pin:
#   work/hf/literary-speaker-attribution-ettin-150m/  the model card (hf/model/README.md), cpu/ and npu-htp-v73/
#   work/hf/literary-speaker-attribution-pdnc/       the dataset card (hf/dataset/README.md) and data/ (hf/build_dataset.py)
# The six QNN context binaries are left out unless --with-context-binaries: QAIRT's licence does not say whether outputs
# of its tools may be redistributed. Nothing is uploaded here.
#
#   sh hf/stage.sh [--with-context-binaries]
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$ROOT/work/hf/literary-speaker-attribution-ettin-150m
DATA=$ROOT/work/hf/literary-speaker-attribution-pdnc
rm -rf "$OUT" "$DATA" "$ROOT/work/hf/en-speaker-ranker"
mkdir -p "$OUT/cpu" "$OUT/npu-htp-v73" "$DATA"
cp "$ROOT/hf/model/README.md" "$OUT/README.md"
put() { # src dest sha
  [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$3" ] || { echo "$1: not the pinned bytes" >&2; exit 1; }
  ln "$1" "$OUT/$2"
}
put "$ROOT/runs/v3/onnx/ranker-fp32.onnx" cpu/ranker-fp32.onnx 2168a69e5267283c0bea760a79fad98686d74f07542eb4719d4348dbd6062b04
put "$ROOT/models/ettin-encoder-150m/tokenizer.json" cpu/tokenizer.json 9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1
B=$ROOT/runs/v3/htp/branches
put "$B/heads.onnx" npu-htp-v73/heads.onnx e2f5a8a104be6d653bba6e9c9cc629a8b9d6e5f39fccf8a629fe95ca85a0c3fd
put "$ROOT/models/ettin-encoder-150m/tokenizer.json" npu-htp-v73/tokenizer.json 9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1
put "$B/cpu/manifest.txt" npu-htp-v73/manifest.txt a727af52b1d3405d5c86bb9edbc6e25ec2e6c368f6908e6b3d71d13283e8c2e3
put "$B/cpu/emb.f32" npu-htp-v73/emb.f32 2a3da5b03931c97120fe331c0d027f860a35a5a8538e3dc7b10d927931d96a20
put "$B/cpu/norms.f32" npu-htp-v73/norms.f32 41d04d22d3c57cc246caa50bacefcef85c5d6867757531b5b2a5e68dd1084704
if [ "${1:-}" = --with-context-binaries ]; then
  C=$ROOT/work/htp/branches/ctx/w-percentile
  put "$C/branches_T1024.bin" npu-htp-v73/branches_T1024.bin 3bc9fbe80b7d90e6b2a93deb7104e0ae523042179617a7579c4cf5c0bf47d8f7
  put "$C/branches_T1536.bin" npu-htp-v73/branches_T1536.bin 984a3b3016ed5df62ce36f879f87553b0086ec736e4a064884230ef4a699bcdc
  put "$C/branches_T2048_p0.bin" npu-htp-v73/branches_T2048_p0.bin 1bb56258f409f541e04cfe68cd8b266e2ec00ac081a3d180131255f6ca3fc5d4
  put "$C/branches_T2048_p1.bin" npu-htp-v73/branches_T2048_p1.bin 796af37f695cc4bdf80cbe260c5a92b8c80808b7989bc2c86bc5920f5e697de9
  put "$C/branches_T2048_p2.bin" npu-htp-v73/branches_T2048_p2.bin f77f2fc2fca131b5b6fed1a17262e0df7ba00aa6e4eaa243d7c6e2a36773a7f9
  put "$C/branches_T2048_p3.bin" npu-htp-v73/branches_T2048_p3.bin baafbff528126e7593ed35ecdcedacef98dfecb95808d9b48b5b292d1351489e
fi
cp "$ROOT/hf/dataset/README.md" "$DATA/README.md"
python3 "$ROOT/hf/build_dataset.py" "$DATA" > /dev/null
for d in "$OUT" "$DATA"; do echo "== $(basename "$d")"; find "$d" -type f | sort | sed "s|$d/||"; du -sh "$d" | cut -f1; done
