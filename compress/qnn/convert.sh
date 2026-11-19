#!/bin/sh
# Convert v3's static encoder (compress/htp_encoder.py export) into HTP context binaries for the phone:
# ONNX -> DLC (qairt-converter) -> W8A16 DLC (qairt-quantizer) -> context binary (qnn-context-binary-generator).
#
#   compress/qnn/convert.sh [T ...]          # default: 1024 1536 2048
#
# QAIRT ships Linux x86-64 tools only, so they run in Docker (linux/amd64) with the SDK mounted read-only.
# The image is the owner's local zimage-qairt:2.44 (Ubuntu 22.04, Python 3.10, the SDK's pinned packages),
# used as it is; nothing is built or downloaded. QAIRT is restricted (LICENCES.md): the SDK is never copied
# into this repository, and every output stays in the ignored work/htp/.
#
# Calibration: work/htp/calib/T<T>/input_list.txt from `compress/htp_encoder.py calib`, training and
# validation scenes only. Quantisation follows zimage-phone's shipped recipe: weights 8-bit per channel,
# activations 16-bit, bias 32-bit. The backend config targets SM8735 (soc_model 85), HTP v73, optimisation
# level 3, maximum VTCM.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
QNN_SDK_ROOT=${QNN_SDK_ROOT:-$HOME/qairt/2.44.0.260225}
IMAGE=${QAIRT_IMAGE:-zimage-qairt:2.44}
RUN=${RUN:-runs/v3}
WORK=$ROOT/work/htp
mkdir -p "$WORK/dlc" "$WORK/ctx" "$WORK/cfg" "$WORK/logs"

qairt() {
  docker run --rm --platform linux/amd64 -v "$QNN_SDK_ROOT:/qairt:ro" -v "$ROOT/$RUN/htp:/model:ro" \
    -v "$WORK:/work" -w /work -e PYTHONPATH=/qairt/lib/python -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    -e PATH=/qairt/bin/x86_64-linux-clang:/usr/local/bin:/usr/bin:/bin "$IMAGE" "$@"
}

version=$(awk '/^version:/ {print $2}' "$QNN_SDK_ROOT/sdk.yaml")
echo "QAIRT $version at $QNN_SDK_ROOT, image $IMAGE"
for T in ${@:-1024 1536 2048}; do
  name=encoder_T$T
  [ -f "$WORK/calib/T$T/input_list.txt" ] || { echo "missing calibration for T$T: run compress/htp_encoder.py calib" >&2; exit 1; }
  echo "== T$T: converting"
  qairt qairt-converter -i /model/encoder-T$T-fp32.onnx --preserve_io_datatype --onnx_skip_simplification \
    -o /work/dlc/${name}_fp32.dlc > "$WORK/logs/${name}_convert.log" 2>&1
  echo "== T$T: quantising (W8A16)"
  qairt qairt-quantizer -i /work/dlc/${name}_fp32.dlc -l /work/calib/T$T/input_list.txt \
    --weights_bitwidth 8 --act_bitwidth 16 --bias_bitwidth 32 --use_per_channel_quantization \
    --use_per_row_quantization -o /work/dlc/$name.dlc > "$WORK/logs/${name}_quantize.log" 2>&1
  qairt qairt-dlc-info -i /work/dlc/$name.dlc > "$WORK/logs/${name}_dlcinfo.log" 2>&1
  graph=$(sed -n 's/.*Graph Name *[:|] *\([A-Za-z0-9_]*\).*/\1/p' "$WORK/logs/${name}_dlcinfo.log" | head -1)
  graph=${graph:-$name}
  cat > "$WORK/cfg/${name}_htp.json" <<EOF
{"graphs": [{"graph_names": ["$graph"], "vtcm_mb": 0, "O": 3}], "devices": [{"soc_model": 85, "dsp_arch": "v73"}]}
EOF
  cat > "$WORK/cfg/$name.json" <<EOF
{"backend_extensions": {"shared_library_path": "/qairt/lib/x86_64-linux-clang/libQnnHtpNetRunExtensions.so",
                        "config_file_path": "/work/cfg/${name}_htp.json"}}
EOF
  echo "== T$T: context binary (graph $graph)"
  qairt qnn-context-binary-generator --backend /qairt/lib/x86_64-linux-clang/libQnnHtp.so \
    --model /qairt/lib/x86_64-linux-clang/libQnnModelDlc.so --dlc_path /work/dlc/$name.dlc \
    --binary_file $name --output_dir /work/ctx --config_file /work/cfg/$name.json --log_level warn \
    > "$WORK/logs/${name}_context.log" 2>&1
  ls -l "$WORK/ctx/$name.bin"
done
