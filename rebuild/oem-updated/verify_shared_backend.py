"""Verify the OEM snapshot against both its digest and its canonical Git blob."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def verify(root, manifest):
    files = manifest["files"]
    overrides = manifest["file_upstream_commits"]
    if manifest["schema"] != 1 or not files or overrides.keys() - files.keys():
        raise ValueError("invalid shared backend inventory")
    for name, digest in files.items():
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError("invalid shared backend file: " + name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("shared backend digest mismatch: " + name)
        commit = overrides.get(name, manifest["upstream_commit"])
        if not re.fullmatch("[0-9a-f]{40}", commit):
            raise ValueError("invalid source commit: " + name)
        blob = subprocess.run(["git", "cat-file", "blob", commit + ":" + name],
                              cwd=root, capture_output=True)
        if blob.returncode or blob.stdout != data:
            raise ValueError("canonical Git blob missing or different: " + name)


if __name__ == "__main__":
    manifest = json.loads((ROOT / "rebuild/oem-updated/shared-backend.json").read_text())
    try:
        verify(ROOT, manifest)
    except ValueError as error:
        raise SystemExit("SHARED_BACKEND_DIVERGENCE: " + str(error))
    print("SHARED_BACKEND_SOURCE_PARITY=PASS files=%d" % len(manifest["files"]))
