"""Capture and verify an exact OEM source-only staged package; never release approval."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = "80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9"
PROOF = "docs/oem-source-acceptance/combined-20261209/exact-stage.json"
BACKEND = {
    "files/www/cgi-bin/webapi": "rebuild/oem-updated/backend/webapi",
    "files/usr/libexec/oem-updated/read-only-adapter": "rebuild/oem-updated/backend/read-only-adapter.sh",
    "files/usr/libexec/oem-updated/write-adapter": "rebuild/oem-updated/backend/write-adapter.sh",
    "files/www/oem-tools/tools.js": "rebuild/oem-updated/frontend/tools.js",
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(package):
    files = {}
    for p in sorted(package.rglob("*")):
        if p.is_symlink():
            raise ValueError("unexpected stage symlink")
        if p.is_file():
            files[p.relative_to(package).as_posix()] = sha(p)
    return files

def capture(package, vendor, root=ROOT):
    if sha(vendor) != REFERENCE:
        raise ValueError("wrong stock reference")
    manifest = json.loads((package/"development-manifest.json").read_text())
    if manifest["reference_sha256"] != REFERENCE or manifest["flash_allowed"] is not False:
        raise ValueError("invalid stage policy")
    files = inventory(package)
    # The vendor asset inventory intentionally describes the unmodified input.
    # Bind its pinned digest separately from the actual transformed output.
    original = hashlib.sha256("".join("/"+a["path"]+" "+a["sha256"]+"\n"
                                      for a in manifest["assets"]).encode()).hexdigest()
    if original != "d0d7c7c3b81557398f56ad5802f9113d2b0512722c10de4a76e0bdc97bef7c58":
        raise ValueError("original asset inventory mismatch")
    for a in manifest["assets"]:
        path = "files/" + a["path"]
        if path not in files:
            raise ValueError("missing staged asset: "+path)
        if files[path] != a["sha256"] and Path(path).suffix not in (".js",".html",".json"):
            raise ValueError("unexpected non-text asset mutation: "+path)
    transport = manifest["transport_patch"]
    if files["files/"+transport["path"]] != transport["after"]:
        raise ValueError("transport asset mismatch")
    for rel, source in BACKEND.items():
        if files.get(rel) != sha(root/source):
            raise ValueError("staged source mismatch: "+rel)
    return {
        "schema":"oem-exact-combined-stage.v1", "reference_sha256":REFERENCE,
        "manifest_sha256":files["development-manifest.json"],
        "source_stage_sha256":sha(root/"rebuild/oem-updated/stage_variant.py"),
        "files":files,"backend_exact":True,"full_restage":True,
        "hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False,
    }

def valid(proof, source_hash, reference, components):
    try:
        return (proof["schema"]=="oem-exact-combined-stage.v1"
            and proof["reference_sha256"]==reference==REFERENCE
            and proof["source_stage_sha256"]==source_hash
            and proof["backend_exact"] is True and proof["full_restage"] is True
            and proof["hardware_uat"]=="not_run" and proof["browser_uat"]=="not_run"
            and proof["flash_allowed"] is False
            and proof["manifest_sha256"]==proof["files"]["development-manifest.json"]
            and all(p in proof["files"] for p in components)
            and all(isinstance(d,str) and len(d)==64 and all(c in "0123456789abcdef" for c in d) for d in proof["files"].values()))
    except (KeyError,TypeError,ValueError):
        return False

def matches_package(package, proof):
    try:
        return inventory(package)==proof["files"]
    except (OSError,ValueError,KeyError):
        return False

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("package",type=Path)
    parser.add_argument("vendor",type=Path)
    args=parser.parse_args()
    print(json.dumps(capture(args.package,args.vendor),indent=2))
