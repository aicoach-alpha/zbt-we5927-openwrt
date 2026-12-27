#!/usr/bin/env python3
"""Bind patched build sources and actual installed MT7603 module to LAB image evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PIN = "39c960c3ada558b4c2e7915772483d3731573d09"
KERNEL = "6.12.112"
PATCHES = (
    "950-mt7603-defer-watchdog-on-channel-failure.patch",
    "951-mt7603-free-beacon-skb-on-error.patch",
    "952-mt7603-preserve-active-beacon-interval.patch",
)


def digest(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise ValueError("missing or invalid file: " + str(path))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(checkout, build, compiled_rom, rom):
    makefile = build / "package/kernel/mt76/Makefile"
    if "PKG_SOURCE_VERSION:=" + PIN not in makefile.read_text().splitlines():
        raise ValueError("mt76 pin mismatch")
    candidates = [
        p.parent.parent
        for p in (build / "build_dir/target-mipsel_24kc_musl").glob(
            "linux-ramips_mt76x8/mt76-*/mt7603/main.c"
        )
        if p.is_file() and not p.is_symlink()
    ]
    if len(candidates) != 1:
        raise ValueError("expected one compiled mt76 source directory")
    src = candidates[0]
    patches = {}
    for name in PATCHES:
        original = checkout / "source/mt76-patches" / name
        staged = build / "package/kernel/mt76/patches" / name
        patches[name] = digest(original)
        if digest(staged) != patches[name]:
            raise ValueError("staged patch mismatch: " + name)
        # Reverse applicability confirms the actual build source contains
        # these hunks; forward applicability alone would not prove that.
        subprocess.run(["patch", "--dry-run", "--reverse", "--batch", "--forward", "--fuzz=0", "-p1", "-i", str(original.resolve())],
                       cwd=src, check=True, capture_output=True)
    relative = Path("lib/modules") / KERNEL / "mt7603e.ko"
    module_sha = digest(rom / relative)
    if digest(compiled_rom / relative) != module_sha:
        raise ValueError("embedded module differs from installed compiled ROM")
    return {
        "schema": "veci-mt7603-rom-provenance.v1",
        "mt76_source_pin": PIN,
        "kernel": KERNEL,
        "patch_sha256": patches,
        "patched_source_sha256": {
            rel: digest(src / rel) for rel in ("mt7603/main.c", "mt7603/beacon.c")
        },
        "rom_module": str(relative),
        "rom_module_sha256": module_sha,
        "build_root_matches_embedded_module": True,
        "hardware_uat": "not_run",
        "flash_allowed": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("checkout", "build", "compiled_rom", "rom", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = verify(args.checkout, args.build, args.compiled_rom, args.rom)
    with args.output.open("x") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    print("MT7603_PATCHED_SOURCE_AND_EMBEDDED_MODULE=PASS")
