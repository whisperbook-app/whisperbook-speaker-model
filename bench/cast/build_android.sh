#!/bin/sh
# Build Cast (the en-speaker-ranker-v1 worktree) for the phone: the C ABI library the app loads and
# the warm replay example, for aarch64-linux-android, API 26, 16 KB pages, as whisperbook-android's
# scripts/build-native.sh does. Offline, with Cast's own crate cache. The Rust toolchain is the
# app's private one, called directly (its rustup proxies are not used, so nothing is written there).
#
#   bench/cast/build_android.sh        # -> work/bench/cast/{libwhisperbook_cast.so,ranker_replay}
#   HTP=1 bench/cast/build_android.sh  # also the NPU bridge (feature htp) and htp_replay, against the QNN headers
#                                      # of HTP_SDK (default ~/qairt/2.52.0.261104; nothing from it is linked). Its own
#                                      # variable: a shell's QNN_SDK_ROOT may name another SDK (~/.zshrc: 2.44's).
#   GPU=1 bench/cast/build_android.sh  # also the GPU bridge (feature gpu) and gpu_probe, against the same headers;
#                                      # HTP=1 GPU=1 builds both paths into one library, as the app ships it
#   CHECK=1 ...                        # a release build with debug assertions, so the ranker writes its per-chapter
#                                      # dump (WB_RANKER_DEBUG_DUMP) for eval/phase3_parity.py; into work/bench/cast/check/
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
AI=$(cd "$ROOT/.." && pwd)
CAST=${CAST:-$AI/wb-worktrees/cast-en-speaker-ranker}
SDK=${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}
TOOLCHAIN=$(ls -d "$AI"/whisperbook-android/.toolchain/rustup/toolchains/stable-* | head -1)
NDK="$SDK/ndk/27.1.12297006/toolchains/llvm/prebuilt/darwin-x86_64/bin"
export RUSTC="$TOOLCHAIN/bin/rustc"
export CARGO_HOME="$AI/wb-worktrees/.cargo-homes/cast"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$NDK/aarch64-linux-android26-clang"
export CC_aarch64_linux_android="$NDK/aarch64-linux-android26-clang"
export CXX_aarch64_linux_android="$NDK/aarch64-linux-android26-clang++"
export AR_aarch64_linux_android="$NDK/llvm-ar"
export ANDROID_NDK_HOME="$SDK/ndk/27.1.12297006"
export ANDROID_NDK_ROOT="$ANDROID_NDK_HOME"
export ANDROID_API_LEVEL=26
export LIBCLANG_PATH=${LIBCLANG_PATH:-/Library/Developer/CommandLineTools/usr/lib}
OUT=$ROOT/work/bench/cast
TARGET=$ROOT/work/bench/cast/target
if [ "${CHECK:-0}" = 1 ]; then
  export CARGO_PROFILE_RELEASE_DEBUG_ASSERTIONS=true
  OUT=$ROOT/work/bench/cast/check
  TARGET=$ROOT/work/bench/cast/target-check
fi
FEATURES=""
EXAMPLES="--example ranker_replay"
BINS=ranker_replay
LIST=""
if [ "${HTP:-0}" = 1 ]; then
  LIST="htp"
  EXAMPLES="$EXAMPLES --example htp_replay"
  BINS="$BINS htp_replay"
fi
if [ "${GPU:-0}" = 1 ]; then
  LIST="$LIST${LIST:+,}gpu"
  EXAMPLES="$EXAMPLES --example gpu_probe"
  BINS="$BINS gpu_probe"
fi
if [ -n "$LIST" ]; then
  export QNN_SDK_ROOT=${HTP_SDK:-$HOME/qairt/2.52.0.261104}
  [ -f "$QNN_SDK_ROOT/include/QNN/QnnInterface.h" ] || { echo "no QNN headers under $QNN_SDK_ROOT (HTP_SDK)" >&2; exit 1; }
  FEATURES="--features $LIST"
  echo "$LIST: QNN headers of $QNN_SDK_ROOT ($(awk '/^version:/ {print $2}' "$QNN_SDK_ROOT/sdk.yaml"))"
fi
mkdir -p "$OUT"
echo "rustc: $("$RUSTC" --version); Cast: $(git -C "$CAST" log --oneline -1)"
CARGO_TARGET_DIR="$TARGET" "$TOOLCHAIN/bin/cargo" build --offline --locked --release --target aarch64-linux-android \
  --manifest-path "$CAST/Cargo.toml" --lib $FEATURES $EXAMPLES
cp "$TARGET/aarch64-linux-android/release/libwhisperbook_cast.so" "$OUT/"
for b in $BINS; do cp "$TARGET/aarch64-linux-android/release/examples/$b" "$OUT/"; done
ls -l "$OUT/libwhisperbook_cast.so" $(for b in $BINS; do echo "$OUT/$b"; done)
