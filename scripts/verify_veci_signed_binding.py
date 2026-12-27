#!/usr/bin/env python3
"""Verify returned offline-signed firmware against an exact unsigned LAB artifact.

Only the pinned public trust anchor is used; never signs or authorizes flash.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from verify_veci_image import GateError, MTD_MAX, require, verify

MINIMUM_FREE_PARTITION_BYTES = 1048576
FULL_IMAGE_LIMIT = MTD_MAX - MINIMUM_FREE_PARTITION_BYTES

KEY_NAME = "1d8759d36251c36c"
KEY_SHA = "ac67651a0f3a55449aea44b76040329d95374e570c0690490d8ce94f2c61d220"


def snapshot(path, limit, digest):
    # Open a regular file once; no FIFO, symlink or unbounded reads.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, "invalid input size/type")
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit, "input exceeds bound")
    require(hashlib.sha256(data).hexdigest() == digest, "input SHA-256 mismatch")
    return data


def bind_signed(unsigned, unsigned_sha, signed, signed_sha, key, fwtool="fwtool", ucert="ucert"):
    original = snapshot(unsigned, FULL_IMAGE_LIMIT, unsigned_sha)
    returned = snapshot(signed, FULL_IMAGE_LIMIT, signed_sha)
    public = snapshot(key, 4096, KEY_SHA)
    require(len(returned) > len(original), "signed image must include a certificate trailer")
    with tempfile.TemporaryDirectory(prefix="veci-binding-") as tmp:
        root = Path(tmp)
        keys = root / "keys"
        keys.mkdir(mode=0o700)
        (keys / KEY_NAME).write_bytes(public)
        image = root / "returned.bin"
        image.write_bytes(returned)
        report = verify(image, signed_sha, keys, fwtool, ucert)
        require(report["signature_against_existing_keys"] == "PASS", "signature verification not passed")
        stripped = subprocess.run([fwtool, "-T", "-s", "/dev/null", str(image)],
                                  capture_output=True, timeout=20, check=False)
        require(stripped.returncode == 0 and stripped.stdout == original,
                "valid signature but signed payload is not the requested unsigned build")
    return {"schema": "veci-exact-signed-binding.v1", "unsigned_sha256": unsigned_sha,
            "signed_sha256": signed_sha, "signed_bytes": len(returned),
            "firmware_partition_bytes": MTD_MAX,
            "remaining_partition_bytes": MTD_MAX - len(returned),
            "minimum_free_partition_reserve_bytes": MINIMUM_FREE_PARTITION_BYTES,
            "trust_fingerprint": KEY_NAME, "signature": "PASS",
            "unsigned_payload_byte_identical": True,
            "hardware_uat": "not_run", "flash_allowed": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("unsigned", "unsigned-sha", "signed", "signed-sha", "public-key"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    try:
        print(json.dumps(bind_signed(a.unsigned, a.unsigned_sha, a.signed, a.signed_sha, a.public_key), indent=2))
    except (OSError, GateError, subprocess.TimeoutExpired) as exc:
        print("SIGNED_BINDING=FAIL: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
