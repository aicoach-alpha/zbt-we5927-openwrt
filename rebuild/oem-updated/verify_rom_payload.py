"""Compare the extracted OEM package with its staged inputs before publishing."""
import argparse
import hashlib
import json
from pathlib import Path


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
                with target.open("rb") as stream:
                    header = stream.read(20)
                if header[:6] != b"\x7fELF\x01\x01" or header[18:20] != b"\x08\x00":
                    raise ValueError("timeout provider is not a little-endian 32-bit MIPS ELF")
                return {"entry": entry, "provider": "/".join(resolved), "sha256": fingerprint(target)}
    raise ValueError("timeout executable missing from OEM ROM")


def inspect(staged, rom):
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
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged", type=Path)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.staged, args.rom), indent=2))
