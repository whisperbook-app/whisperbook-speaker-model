#!/bin/sh
# Build ranker_bench for arm64 Android (API 26, the app's minSdk) with the NDK, against the app's own
# libonnxruntime.so (1.28.2), copied into work/bench/lib. Builds only; nothing touches a device.
#
#   bench/android/build.sh
#
# ORT_INCLUDE: the folder holding onnxruntime_c_api.h. The default is a local ONNX Runtime source
# checkout (1.32.0). The program asks for C API 28, which 1.28.2 provides.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
NDK=${ANDROID_NDK:-/opt/homebrew/share/android-commandlinetools/ndk/27.1.12297006}
ORT_INCLUDE=${ORT_INCLUDE:-$ROOT/../onnxruntime-android/include/onnxruntime/core/session}
APP_LIB=${APP_LIB:-$ROOT/../whisperbook-android/app/src/main/jniLibs/arm64-v8a/libonnxruntime.so}
EXPECTED_SHA=33847ad43bffe204699fd4a27f7f3603452a8cdaf2f9a44983a0bc31ffcf2da1

OUT=$ROOT/work/bench
mkdir -p "$OUT/lib"
sha=$(shasum -a 256 "$APP_LIB" | cut -d' ' -f1)
if [ "$sha" != "$EXPECTED_SHA" ]; then
  echo "libonnxruntime.so is not the 1.28.2 the app shipped on 2026-11-19 (sha256 $sha)" >&2
  exit 1
fi
cp "$APP_LIB" "$OUT/lib/libonnxruntime.so"
"$NDK/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android26-clang" -O2 -Wall -Wextra \
  -I"$ORT_INCLUDE" "$ROOT/bench/android/ranker_bench.c" -L"$OUT/lib" -lonnxruntime -o "$OUT/ranker_bench"
echo "built $OUT/ranker_bench"
