#!/bin/sh
# The quick estimate's GPU probe (compress/probe.py): work/probe/probe-gpu-T1024.onnx, v3's static encoder cut to layer
# 0, converted with QAIRT 2.52's qairt-converter to a DLC with fp16 tensors (--float_bitwidth 16; the full pack's DLCs
# are fp32 and pick their precision at run time, bench/gpu/convert.sh). Inputs keep their types (int32 ids, fp32 bias).
#
#   bench/gpu/convert_probe.sh            # -> work/gpu/dlc/probe_T1024.dlc and probe_T1024.graph
#
# As convert.sh: QAIRT's tools are Linux x86-64 and run in the owner's local Docker image (zimage-qairt:2.44, built
# from zimage-phone/convert/qnn/Dockerfile) with the 2.52 SDK mounted read-only. QAIRT is restricted (LICENCES.md):
# the DLC stays in work/gpu/ until it is published as the GPU pack's DLC was (ff46b08).
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
IMAGE=${QAIRT_IMAGE:-zimage-qairt:2.44}
WORK=$ROOT/work/gpu
PROBE=$ROOT/work/probe
mkdir -p "$WORK/dlc" "$WORK/logs"
if ! docker image inspect "$IMAGE" > /dev/null 2>&1; then
  echo "Docker image $IMAGE is missing; build it from zimage-phone/convert/qnn/Dockerfile (downloads Ubuntu and pip packages)." >&2
  exit 1
fi
qairt() {
  docker run --rm --platform linux/amd64 -v "$SDK:/qairt:ro" -v "$PROBE:/model:ro" -v "$WORK:/work" -w /work \
    -e PYTHONPATH=/qairt/lib/python -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    -e PATH=/qairt/bin/x86_64-linux-clang:/usr/local/bin:/usr/bin:/bin "$IMAGE" "$@"
}
echo "QAIRT $(awk '/^version:/ {print $2}' "$SDK/sdk.yaml"), image $IMAGE"
name=probe_T1024
qairt qairt-converter -i /model/probe-gpu-T1024.onnx --preserve_io_datatype --onnx_skip_simplification \
  --float_bitwidth 16 -o /work/dlc/$name.dlc > "$WORK/logs/${name}_convert.log" 2>&1
qairt qairt-dlc-info -i /work/dlc/$name.dlc > "$WORK/logs/${name}_dlcinfo.log" 2>&1
graph=$(sed -n 's/.*Graph Name *[:|] *\([A-Za-z0-9_]*\).*/\1/p' "$WORK/logs/${name}_dlcinfo.log" | head -1)
echo "${graph:-$name}" > "$WORK/dlc/$name.graph"
bytes=$(wc -c < "$WORK/dlc/$name.dlc" | tr -d ' ')
echo "$bytes work/gpu/dlc/$name.dlc"
echo "graph: $(cat "$WORK/dlc/$name.graph")"
if [ "$bytes" -gt 12000000 ]; then
  echo "Over 12 MB: the approved design said about 10 MB; ask the owner before bundling it." >&2
  exit 2
fi
