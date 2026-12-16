#!/usr/bin/env bash
# Host-only OpenWrt 25.12.6 crypto utilities, no signing keys or firmware build.
set -euo pipefail
test "$#" = 2
root=$1
prefix=$2
test -d "$prefix/include/libubox" && test -f "$prefix/lib/libubox.so"
test ! -e "$root"
mkdir -m 700 "$root"
root=$(cd "$root" && pwd -P)
prefix=$(cd "$prefix" && pwd -P)
build() {
  local name=$1 commit=$2
  shift 2
  mkdir "$root/$name-src"
  git -C "$root/$name-src" init -q
  git -C "$root/$name-src" fetch -q --depth 1 "https://github.com/openwrt/$name.git" "$commit"
  git -C "$root/$name-src" checkout -q --detach FETCH_HEAD
  test "$(git -C "$root/$name-src" rev-parse HEAD)" = "$commit"
  cmake -S "$root/$name-src" -B "$root/$name-build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_PREFIX_PATH="$prefix" -DCMAKE_INCLUDE_PATH="$prefix/include" -DCMAKE_LIBRARY_PATH="$prefix/lib" "$@"
  cmake --build "$root/$name-build" --parallel 2
  cmake --install "$root/$name-build"
  test -x "$prefix/bin/$name"
  printf '%s %s\n' "$name" "$commit" >> "$root/source-commits.txt"
}
build fwtool 04cd252e4e9394ffacd51f56f1f124abc534f715
build usign c4c72b1b07945ee192361dc751291a7c98d6adcd
build ucert 57270b247c91f003db6e3ba1a71d6d1fa5710fef -DUCERT_FULL=ON -DUCERT_HOST_BUILD=ON
sha256sum "$prefix/bin/fwtool" "$prefix/bin/usign" "$prefix/bin/ucert" > "$root/host-tools-sha256.txt"
echo HOST_CRYPTO_PINNED_READY
