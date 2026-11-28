#!/bin/sh
# The quick estimate's GPU probe (compress/probe.py): work/probe/probe-gpu-T1024.onnx, v3's static encoder cut to layer
# 0 without its final norm, converted as the GPU pack's graphs are (bench/gpu/pack.sh): QAIRT 2.52's qairt-converter,
# --float_bitwidth 16, and no --preserve_io_datatype (it adds a float32-to-float16 Convert on key_bias that the GPU
# backend refuses; Cast's bridge converts on the CPU). The output is named encoder_T1024.dlc because the converter names
# the graph after the file, and Cast's bridge accepts only graphs named encoder_T<T>.
#
#   bench/gpu/convert_probe.sh            # -> work/gpu/probe/encoder_T1024.dlc (bundled in the app as probe_T1024.dlc)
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
mkdir -p "$WORK/probe" "$WORK/logs"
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
name=encoder_T1024
qairt qairt-converter -i /model/probe-gpu-T1024.onnx --onnx_skip_simplification --float_bitwidth 16 \
  -o /work/probe/$name.dlc > "$WORK/logs/probe_convert.log" 2>&1
qairt qairt-dlc-info -i /work/probe/$name.dlc > "$WORK/logs/probe_dlcinfo.log" 2>&1
graph=$(sed -n 's/.*Graph Name *[:|] *\([A-Za-z0-9_]*\).*/\1/p' "$WORK/logs/probe_dlcinfo.log" | head -1)
bytes=$(wc -c < "$WORK/probe/$name.dlc" | tr -d ' ')
printf '%s %s work/gpu/probe/%s.dlc\n' "$(shasum -a 256 "$WORK/probe/$name.dlc" | cut -d' ' -f1)" "$bytes" "$name"
echo "graph: $graph"
if [ "$graph" != "$name" ]; then
  echo "The graph is named $graph; Cast's bridge needs $name." >&2
  exit 3
fi
if [ "$bytes" -gt 12000000 ]; then
  echo "Over 12 MB: the approved design said about 10 MB; ask the owner before bundling it." >&2
  exit 2
fi
