#!/bin/sh
# Build wb_htp_ranker for arm64 Android (API 26, the app's minSdk) with the NDK. Builds only; nothing touches a device.
#
#   bench/htp/build.sh
#
# Compiles against QAIRT 2.44's headers (QNN_SDK_ROOT; nothing from the SDK is linked or copied: its libraries are
# dlopened on the phone) and ONNX Runtime's C API header, and links the app's own libonnxruntime.so (1.28.2), which
# bench/android/build.sh checks and copies to work/bench/lib. The binary goes to the ignored work/htp/phone/.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
NDK=${ANDROID_NDK:-/opt/homebrew/share/android-commandlinetools/ndk/27.1.12297006}
QNN_SDK_ROOT=${QNN_SDK_ROOT:-$HOME/qairt/2.44.0.260225}
ORT_INCLUDE=${ORT_INCLUDE:-$ROOT/../onnxruntime-android/include/onnxruntime/core/session}
LIB=$ROOT/work/bench/lib/libonnxruntime.so
[ -f "$LIB" ] || { echo "missing $LIB: run bench/android/build.sh first (it checks the app library's SHA-256)" >&2; exit 1; }
OUT=$ROOT/work/htp/phone
mkdir -p "$OUT"
"$NDK/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android26-clang" -std=c11 -O3 -Wall -Wextra \
  -Wno-missing-field-initializers -fopenmp -static-openmp -I"$QNN_SDK_ROOT/include/QNN" -I"$ORT_INCLUDE" \
  "$ROOT/bench/htp/wb_htp_ranker.c" -L"$ROOT/work/bench/lib" -lonnxruntime -ldl -lm -o "$OUT/wb_htp_ranker"
echo "built $OUT/wb_htp_ranker (QAIRT $(awk '/^version:/ {print $2}' "$QNN_SDK_ROOT/sdk.yaml") headers)"
