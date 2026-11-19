#!/usr/bin/env bash
# Convert v3's branch graphs (compress/htp_branches.py export) into one HTP context binary per bucket:
# per graph, ONNX -> DLC (qairt-converter) -> W8A16 DLC (qairt-quantizer, the graph's own calibration inputs);
# then the bucket's 44 DLCs -> work/htp/branches/ctx/branches_T<T>.bin (qnn-context-binary-generator).
#
#   compress/qnn/convert_branches.sh <T> [jobs]      # T: 1024, 1536 or 2048; jobs: parallel containers (default 3)
#
# Variants (phase 2, fix 1: the quantiser's own options), all optional:
#   VARIANT=name   outputs go to dlc/<name>/, ctx/<name>/ and logs/<name>/ instead of the baseline's folders
#   QARGS="..."    extra qairt-quantizer options, e.g. "--param_quantizer_calibration mse"
#   ONLY="g1 g2"   quantise only these graphs, and build no context binary (for comparing encodings), or with
#                  ONLY_CTX=name one context binary of just those graphs
#   PARTS=N        N context binaries of consecutive layers instead of one (see below)
#   MODEL=name     the ONNX folder under <run>/htp (default branches); branches-g is the g split
#                  (compress/htp_branches.py export --g-split). Its fp32 DLCs are kept apart, in fp32/<name>/T<T>/.
# The fp32 DLCs are kept in fp32/T<T>/ and reused, and every quantised DLC's encodings are dumped as JSON
# (--dump_encoding_json) next to it.
#
# Needs work/htp/branches/calib/T<T>/ from `compress/htp_branches.py calib --bucket <T>` (training and validation
# scenes only). Same tools, image and recipe as compress/qnn/convert.sh: QAIRT 2.44's x86-64 tools in the local
# zimage-qairt:2.44 image with the SDK mounted read-only; weights 8-bit per channel, activations 16-bit, bias 32-bit;
# SM8735 (soc_model 85), HTP v73, optimisation level 3, maximum VTCM. Graph I/O is float32 in the ONNX and uint16
# after the quantizer: the runner quantises its inputs and dequantises its outputs with the encodings in the binary.
# QAIRT is restricted (LICENCES.md): nothing from the SDK is copied here, and every output stays in ignored work/.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
QNN_SDK_ROOT=${QNN_SDK_ROOT:-$HOME/qairt/2.44.0.260225}
IMAGE=${QAIRT_IMAGE:-zimage-qairt:2.44}
RUN=${RUN:-runs/v3}
T=${1:?usage: $0 <T> [jobs]}
JOBS=${2:-3}
WORK=$ROOT/work/htp
B=$WORK/branches
MODEL=${MODEL:-branches}
SRC=$ROOT/$RUN/htp/$MODEL/T$T
[ -d "$SRC" ] || { echo "missing $SRC: run compress/htp_branches.py export" >&2; exit 1; }
n_onnx=$(ls "$SRC"/*.onnx | wc -l); n_dlc=$(ls "$B/dlc${VARIANT:+/$VARIANT}/T$T"/*.dlc 2>/dev/null | wc -l || true)
[ "$n_dlc" -ge "$n_onnx" ] || [ -d "$B/calib/T$T" ] \
  || { echo "missing $B/calib/T$T: run compress/htp_branches.py calib --bucket $T" >&2; exit 1; }
V=${VARIANT:+/$VARIANT}
DLC=$B/dlc$V/T$T CTXD=$B/ctx$V LOGS=$B/logs$V/T$T CFG=$B/cfg$V
FP32=fp32/T$T; [ "$MODEL" = branches ] || FP32=fp32/$MODEL/T$T  # under /work/branches
QARGS=${QARGS:-}
mkdir -p "$B/$FP32" "$DLC" "$CTXD" "$CFG" "$LOGS"

qairt() {
  docker run --rm --platform linux/amd64 -v "$QNN_SDK_ROOT:/qairt:ro" -v "$ROOT/$RUN/htp:/model:ro" \
    -v "$WORK:/work" -w /work -e PYTHONPATH=/qairt/lib/python -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    -e PATH=/qairt/bin/x86_64-linux-clang:/usr/local/bin:/usr/bin:/bin "$IMAGE" "$@"
}

one() {  # one graph: convert (once; the fp32 DLC is kept), then quantise with the recipe and QARGS
  local g=$1 c=/work/branches
  local log=${LOGS#$WORK/} dlc=${DLC#$WORK/}
  [ -f "$DLC/$g.dlc" ] && { echo "$g: done before"; return 0; }
  qairt sh -c "cd /work && { [ -f $c/$FP32/$g.dlc ] || qairt-converter -i /model/$MODEL/T$T/$g.onnx --preserve_io_datatype \
      --onnx_skip_simplification -o $c/$FP32/$g.dlc > $log/${g}_convert.log 2>&1; } && \
    qairt-quantizer -i $c/$FP32/$g.dlc -l $c/calib/T$T/$g/input_list.txt \
      --weights_bitwidth 8 --act_bitwidth 16 --bias_bitwidth 32 --use_per_channel_quantization \
      --use_per_row_quantization --dump_encoding_json $QARGS -o $dlc/$g.dlc > $log/${g}_quantize.log 2>&1" \
    || { echo "$g: FAILED (see $LOGS/${g}_*.log)" >&2; return 1; }
  echo "$g: $(du -h "$DLC/$g.dlc" | cut -f1)"
}

if [ "${ONE:-}" ]; then one "$ONE"; exit; fi  # one graph, for xargs below
version=$(awk '/^version:/ {print $2}' "$QNN_SDK_ROOT/sdk.yaml")
echo "QAIRT $version, image $IMAGE, T$T, $JOBS jobs, model $MODEL${VARIANT:+, variant $VARIANT}${QARGS:+, quantizer options: $QARGS}"
graphs=()
if [ -n "${ONLY:-}" ]; then graphs=($ONLY); else for f in "$SRC"/*.onnx; do graphs+=("$(basename "${f%.onnx}")"); done; fi
t0=$(date +%s)
printf '%s\n' "${graphs[@]}" | ONE= xargs -P "$JOBS" -I{} env ONE={} "$0" "$T" \
  || { echo "some graphs failed" >&2; exit 1; }
echo "== T$T: ${#graphs[@]} graphs quantised in $(( $(date +%s) - t0 )) s"
[ -z "${ONLY:-}" ] || [ -n "${ONLY_CTX:-}" ] || exit 0

# The context binaries: one per bucket, or with PARTS=N, N binaries of consecutive layers (branches_T<T>_p<k>.bin).
# QNN must map a whole context into the HTP's process at once, and sizes it with every graph's own spill-fill buffer
# (even when the runner shares one): the 2,048 bucket's single context came to 4.04 GB and did not load (2026-11-19).
build() {  # build <name> <graph>...
  local name=$1; shift
  local names dlcs
  names=$(printf '"%s",' "$@")
  dlcs=$(printf "/work/${DLC#$WORK/}/%s.dlc," "$@")
  cat > "$CFG/${name}_htp.json" <<EOF
{"graphs": [{"graph_names": [${names%,}], "vtcm_mb": 0, "O": 3}], "devices": [{"soc_model": 85, "dsp_arch": "v73"}]}
EOF
  cat > "$CFG/$name.json" <<EOF
{"backend_extensions": {"shared_library_path": "/qairt/lib/x86_64-linux-clang/libQnnHtpNetRunExtensions.so",
                        "config_file_path": "/work/${CFG#$WORK/}/${name}_htp.json"}}
EOF
  rm -f "$CTXD/$name.bin"
  qairt qnn-context-binary-generator --backend /qairt/lib/x86_64-linux-clang/libQnnHtp.so \
    --model /qairt/lib/x86_64-linux-clang/libQnnModelDlc.so --dlc_path "${dlcs%,}" \
    --binary_file "$name" --output_dir "/work/${CTXD#$WORK/}" --config_file "/work/${CFG#$WORK/}/$name.json" \
    --log_level warn > "$LOGS/$name.context.log" 2>&1 \
    || { echo "context binary failed: $LOGS/$name.context.log" >&2; exit 1; }
  qairt qnn-context-binary-utility --context_binary "/work/${CTXD#$WORK/}/$name.bin" \
    --json_file "/work/${LOGS#$WORK/}/$name.info.json" > /dev/null 2>&1 || true
  ls -l "$CTXD/$name.bin"
}

PARTS=${PARTS:-1}
L=$(( ${#graphs[@]} / 2 ))
[ -n "${ONLY:-}" ] || rm -f "$CTXD/branches_T$T.bin" "$CTXD"/branches_T${T}_p*.bin
t0=$(date +%s)
if [ -n "${ONLY:-}" ]; then  # ONLY_CTX=name: one context binary of just these graphs (a probe)
  build "$ONLY_CTX" "${graphs[@]}"
elif [ "$PARTS" = 1 ]; then
  build "branches_T$T" "${graphs[@]}"
else
  for k in $(seq 0 $(( PARTS - 1 ))); do
    part=()
    for i in $(seq $(( k * L / PARTS )) $(( (k + 1) * L / PARTS - 1 ))); do
      part+=("$(printf 'attn%02d_T%s' "$i" "$T")" "$(printf 'mlp%02d_T%s' "$i" "$T")")
    done
    build "branches_T${T}_p$k" "${part[@]}"
  done
fi
echo "== T$T: $PARTS context binaries in $(( $(date +%s) - t0 )) s"
