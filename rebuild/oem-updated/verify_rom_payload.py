"""Compare the extracted OEM package with its staged inputs before publishing."""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mips_executable(data):
    if len(data) < 52 or data[:7] != b"\x7fELF\x01\x01\x01":
        return False
    kind, machine, version, entry, phoff = struct.unpack_from("<HHIII", data, 16)
    ehsize, phsize, count = struct.unpack_from("<HHH", data, 40)
    if (kind not in (2, 3) or machine != 8 or version != 1 or ehsize != 52
            or phsize != 32 or phoff < ehsize or phoff + count * phsize > len(data)):
        return False
    for index in range(count):
        typ, offset, vaddr, _, size, memsize, flags, _ = struct.unpack_from(
            "<8I", data, phoff + index * phsize)
        if (typ == 1 and flags & 1 and 0 < size <= memsize and offset + size <= len(data)
                and vaddr <= entry < vaddr + size):
            return True
    return False


def timeout_provider(rom):
    # Interpret symlinks relative to the image, including OpenWrt alternatives
    # with an absolute link target. Never follow them into the build host.
    from collections import deque
    import os
    for entry in ("usr/bin/timeout", "bin/timeout"):
        parts = deque(Path(entry).parts)
        resolved = []
        links = 0
        while parts:
            part = parts.popleft()
            if part == "..":
                if resolved:
                    resolved.pop()
                continue
            path = rom.joinpath(*resolved, part)
            if path.is_symlink():
                links += 1
                if links > 40:
                    raise ValueError("timeout symlink loop in ROM")
                target = Path(os.readlink(path))
                if target.is_absolute():
                    resolved.clear()
                    target = target.relative_to("/")
                parts.extendleft(reversed(target.parts))
            else:
                resolved.append(part)
                if parts and not path.is_dir():
                    break
        else:
            target = rom.joinpath(*resolved)
            if target.is_file() and target.stat().st_mode & 0o111:
                if not mips_executable(target.read_bytes()):
                    raise ValueError("timeout provider is not a little-endian 32-bit MIPS ELF")
                return {"entry": entry, "provider": "/".join(resolved), "sha256": fingerprint(target)}
    raise ValueError("timeout executable missing from OEM ROM")


TRUST_ANCHOR = "etc/opkg/keys/1d8759d36251c36c"
TRUST_ANCHOR_SHA256 = "ac67651a0f3a55449aea44b76040329d95374e570c0690490d8ce94f2c61d220"


def trust_anchor_digest(rom):
    root = rom.resolve()
    anchor = root / TRUST_ANCHOR
    if anchor.resolve() != anchor or not anchor.is_file():
        raise ValueError("missing or redirected ROM trust anchor")
    if anchor.stat().st_mode & 0o022:
        raise ValueError("group- or world-writable ROM trust anchor")
    digest = fingerprint(anchor)
    if digest != TRUST_ANCHOR_SHA256:
        raise ValueError("unexpected ROM trust anchor")
    return digest


def shared_checker_hashes(rom):
    root = rom.resolve()
    pins = json.loads(Path(__file__).with_name("shared-backend.json").read_text())["files"]
    hashes = {}
    for name in ("veci2-restore-check", "veci2-verify-image"):
        rel = "usr/libexec/" + name
        checker = root / rel
        if checker.resolve() != checker or not checker.is_file() or not checker.stat().st_mode & 0o111:
            raise ValueError(f"missing, redirected or non-executable ROM checker: {rel}")
        if checker.stat().st_mode & 0o022:
            raise ValueError(f"group- or world-writable ROM checker: {rel}")
        digest = fingerprint(checker)
        if digest != pins["rebuild/veci-v2/packages/veci-v2-runtime/" + name]:
            raise ValueError(f"ROM checker differs from pinned shared backend: {rel}")
        hashes[rel] = digest
    return hashes


def inspect(staged, rom):
    # The LAB workflow extracts the entire etc directory from the built image.
    for operation in ("upgrade", "reset"):
        marker = rom / "etc" / f"oem-maintenance-{operation}-approved"
        if marker.exists() or marker.is_symlink():
            raise ValueError(f"maintenance approval present in LAB ROM: {marker.name}")
    required = {
        "www/cgi-bin/webapi", "usr/libexec/oem-updated/read-only-adapter",
        "etc/uci-defaults/97-oem-updated-https", "www/index.html",
        "www/assets/js/app.d4300432.js", "usr/share/rpcd/acl.d/oem-updated.json",
    }
    for rel in required:
        if not (staged / rel).is_file():
            raise ValueError(f"mandatory staged input missing: {rel}")
    for rel in ("www/cgi-bin/webapi", "usr/libexec/oem-updated/read-only-adapter",
                "etc/uci-defaults/97-oem-updated-https"):
        if not (rom / rel).is_file() or not (rom / rel).stat().st_mode & 0o111:
            raise ValueError(f"mandatory ROM executable missing: {rel}")
    hashes = {}
    for source in sorted(staged.rglob("*")):
        if source.is_symlink():
            raise ValueError(f"unexpected staged symlink: {source}")
        if source.is_dir():
            continue
        rel = source.relative_to(staged)
        target = rom / rel
        if not source.is_file() or target.resolve() != rom.resolve() / rel or not target.is_file():
            raise ValueError(f"missing or redirected ROM file: {rel}")
        digest = fingerprint(source)
        if fingerprint(target) != digest:
            raise ValueError(f"ROM payload differs: {rel}")
        if source.stat().st_mode & 0o111 and not target.stat().st_mode & 0o111:
            raise ValueError(f"ROM executable permission missing: {rel}")
        hashes[rel.as_posix()] = digest
    hashes.update(shared_checker_hashes(rom))
    hashes[TRUST_ANCHOR] = trust_anchor_digest(rom)
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged", type=Path)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.staged, args.rom), indent=2))
