#!/bin/bash
# Check the OpenWrt coreutils alternative and load the actual MIPS executable.
set -euo pipefail
rom=$(realpath -e -- "$1")
link="$rom/usr/bin/timeout"
binary="$rom/usr/libexec/timeout-coreutils"
case "$(readlink -- "$link")" in
    /usr/libexec/timeout-coreutils|../libexec/timeout-coreutils) ;;
    *) echo "ROM_TIMEOUT_ALTERNATIVE_MISSING_OR_INVALID" >&2; exit 1 ;;
esac
test "$(realpath -e -- "$binary")" = "$binary"
test -f "$binary" && test -x "$binary"
version=$(qemu-mipsel -L "$rom" "$binary" --version)
[[ "$version" = "timeout (GNU coreutils) "* ]]
echo "ROM_TIMEOUT_MIPS_EXECUTABLE=PASS"
