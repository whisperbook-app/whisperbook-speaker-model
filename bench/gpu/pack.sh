#!/bin/sh
# Cast's GPU pack (en-speaker-ranker-v1-gpu): v3's encoder without its final norm (bench/gpu/gpu.py residual), one
# graph per bucket, converted with QAIRT 2.52's qairt-converter with fp16 weights, then merged into one DLC whose three
# graphs (encoder_T1024, encoder_T1536, encoder_T2048) share the weights. The graphs output `hidden`, the residual
# stream that the NPU pack's heads.onnx takes; the GPU runs them in fp16 (Cast sets the precision when composing).
# Inputs and outputs keep the converter's types (input_ids int32, key_bias and hidden fp16): with
# --preserve_io_datatype the converter puts a float32-to-float16 Convert on key_bias, which the GPU backend refuses
# (GPU_ERROR_OP_PACKAGE_FAILED on the phone); Cast's bridge converts fp16 on the CPU instead.
#
#   .venv/bin/python bench/gpu/gpu.py residual     # work/gpu/onnx/encoder_T<T>.onnx
#   sh bench/gpu/pack.sh                           # work/gpu/pack/encoder_T<T>.dlc and work/gpu/pack/encoder.dlc
#
# QAIRT's tools run in the owner's local image zimage-qairt:2.44 with the 2.52 SDK mounted read-only (as convert.sh).
# The DLCs are QAIRT outputs: they stay in work/gpu/ (LICENCES.md), never in git.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
IMAGE=${QAIRT_IMAGE:-zimage-qairt:2.44}
WORK=$ROOT/work/gpu
mkdir -p "$WORK/pack" "$WORK/logs"
qairt() {
  docker run --rm --platform linux/amd64 -v "$SDK:/qairt:ro" -v "$WORK:/work" -w /work \
    -e PYTHONPATH=/qairt/lib/python -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    -e PATH=/qairt/bin/x86_64-linux-clang:/usr/local/bin:/usr/bin:/bin "$IMAGE" "$@"
}
echo "QAIRT $(awk '/^version:/ {print $2}' "$SDK/sdk.yaml"), image $IMAGE"
list=""
for T in 1024 1536 2048; do
  name=encoder_T$T
  [ -f "$WORK/onnx/$name.onnx" ] || { echo "missing work/gpu/onnx/$name.onnx: run gpu.py residual" >&2; exit 1; }
  qairt qairt-converter -i /work/onnx/$name.onnx --onnx_skip_simplification --float_bitwidth 16 \
    -o /work/pack/$name.dlc > "$WORK/logs/pack_${name}_convert.log" 2>&1
  list="$list${list:+,}/work/pack/$name.dlc"
done
rm -f "$WORK/pack/encoder.dlc"
qairt qairt-dlc-manager -i "$list" merge -o /work/pack/encoder.dlc > "$WORK/logs/pack_merge.log" 2>&1
qairt qairt-dlc-info -i /work/pack/encoder.dlc > "$WORK/logs/pack_dlcinfo.log" 2>&1
grep -E "Graph Name" "$WORK/logs/pack_dlcinfo.log"
for f in "$WORK"/pack/encoder*.dlc; do
  printf '%s %s %s\n' "$(shasum -a 256 "$f" | cut -d' ' -f1)" "$(wc -c < "$f" | tr -d ' ')" "$(basename "$f")"
done | tee "$WORK/pack/SHA256SUMS"
