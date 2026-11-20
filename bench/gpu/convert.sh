#!/bin/sh
# The GPU route's model: v3's static fp32 encoder (compress/htp_encoder.py export: embedding, 22 layers, final norm,
# one graph per bucket of 1,024, 1,536 and 2,048 tokens) converted to fp32 DLCs with QAIRT 2.52's qairt-converter, for
# QNN's GPU backend. Its precision (fp32, fp16 or hybrid) is chosen at run time (bench/gpu/run_phone.sh).
#
#   bench/gpu/convert.sh [T ...]          # default: 1024 1536 2048 -> work/gpu/dlc/encoder_T<T>_fp32.dlc
#
# QAIRT's tools are Linux x86-64: they run in the owner's local Docker image zimage-qairt:2.44 with the 2.52 SDK
# mounted read-only (nothing is built or downloaded). QAIRT is restricted (LICENCES.md): outputs stay in work/gpu/.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
IMAGE=${QAIRT_IMAGE:-zimage-qairt:2.44}
WORK=$ROOT/work/gpu
mkdir -p "$WORK/dlc" "$WORK/logs"
qairt() {
  docker run --rm --platform linux/amd64 -v "$SDK:/qairt:ro" -v "$ROOT/runs/v3/htp:/model:ro" -v "$WORK:/work" -w /work \
    -e PYTHONPATH=/qairt/lib/python -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    -e PATH=/qairt/bin/x86_64-linux-clang:/usr/local/bin:/usr/bin:/bin "$IMAGE" "$@"
}
echo "QAIRT $(awk '/^version:/ {print $2}' "$SDK/sdk.yaml"), image $IMAGE"
for T in ${@:-1024 1536 2048}; do
  name=encoder_T${T}_fp32
  qairt qairt-converter -i /model/encoder-T$T-fp32.onnx --preserve_io_datatype --onnx_skip_simplification \
    -o /work/dlc/$name.dlc > "$WORK/logs/${name}_convert.log" 2>&1
  qairt qairt-dlc-info -i /work/dlc/$name.dlc > "$WORK/logs/${name}_dlcinfo.log" 2>&1
  graph=$(sed -n 's/.*Graph Name *[:|] *\([A-Za-z0-9_]*\).*/\1/p' "$WORK/logs/${name}_dlcinfo.log" | head -1)
  echo "${graph:-$name}" > "$WORK/dlc/$name.graph"
  ls -l "$WORK/dlc/$name.dlc" | awk '{print $5, $NF}'
  echo "graph: $(cat "$WORK/dlc/$name.graph")"
done
