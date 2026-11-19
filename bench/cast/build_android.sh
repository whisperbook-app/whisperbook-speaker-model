#!/bin/sh
# Build Cast (the en-speaker-ranker-v1 worktree) for the phone: the C ABI library the app loads and
# the warm replay example, for aarch64-linux-android, API 26, 16 KB pages, as whisperbook-android's
# scripts/build-native.sh does. Offline, with Cast's own crate cache. The Rust toolchain is the
# app's private one, called directly (its rustup proxies are not used, so nothing is written there).
#
#   bench/cast/build_android.sh        # -> work/bench/cast/{libwhisperbook_cast.so,ranker_replay}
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
mkdir -p "$OUT"
echo "rustc: $("$RUSTC" --version); Cast: $(git -C "$CAST" log --oneline -1)"
CARGO_TARGET_DIR="$TARGET" "$TOOLCHAIN/bin/cargo" build --offline --locked --release --target aarch64-linux-android \
  --manifest-path "$CAST/Cargo.toml" --lib --example ranker_replay
cp "$TARGET/aarch64-linux-android/release/libwhisperbook_cast.so" "$TARGET/aarch64-linux-android/release/examples/ranker_replay" "$OUT/"
ls -l "$OUT/libwhisperbook_cast.so" "$OUT/ranker_replay"
