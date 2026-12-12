"""Compare the two reviewed OEM packages. Output is frontend evidence only."""
import argparse
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

from exact_stage_receipt import BACKEND, PROOF, REFERENCE, inventory, valid

BASE = "67abe13c5d95d461b8a8b0fa4003eaf60ee41c7d"
CLOCK = "17c982d975aa9b1900ae955643b1a365cc3833ef"
APP = "files/www/assets/js/app.d4300432.js"
READ = "files/usr/libexec/oem-updated/read-only-adapter"
MANIFEST = "development-manifest.json"


def committed(revision, name):
    return subprocess.check_output(["git", "show", revision + ":" + name])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace_once(data, before, after):
    if data.count(before) != 1:
        raise ValueError("expected exactly one reviewed replacement site")
    return data.replace(before, after)


def package_modes(package):
    """Enumerate every entry, including empty directories, without following links."""
    def fail(error):
        raise error

    if not stat.S_ISDIR(package.lstat().st_mode):
        raise ValueError("package root must be a directory")
    modes = {".": package.lstat().st_mode}
    for directory, directories, files in os.walk(package, onerror=fail):
        for name in directories + files:
            path = Path(directory) / name
            mode = path.lstat().st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                raise ValueError("unexpected staged entry: " + str(path))
            modes[path.relative_to(package).as_posix()] = mode
    return modes


def checked_inventory(package, revision):
    proof = json.loads(committed(revision, PROOF))
    stager = committed(revision, "rebuild/oem-updated/stage_variant.py")
    actual = inventory(package)
    if not valid(proof, digest(stager), REFERENCE, BACKEND) or actual != proof["files"]:
        raise ValueError("package differs from exact stage at " + revision)
    for name, source in BACKEND.items():
        if actual[name] != digest(committed(revision, source)):
            raise ValueError("packaged backend differs from reviewed source " + source)
    return actual


def verify(base, clock, vendor):
    if digest(vendor.read_bytes()) != REFERENCE:
        raise ValueError("wrong stock reference")
    layout = package_modes(base)
    if layout != package_modes(clock):
        raise ValueError("package entry type, path or mode differs")
    old = checked_inventory(base, BASE)
    new = checked_inventory(clock, CLOCK)
    if old.keys() != new.keys():
        raise ValueError("package inventory differs")
    changes = sorted(name for name in old if new[name] != old[name])
    if set(changes) != {APP, READ, MANIFEST}:
        raise ValueError("unexpected staged changes")
    helper = committed(CLOCK, "rebuild/oem-updated/frontend/footer-clock.js").strip()
    app = replace_once((base/APP).read_bytes(),
                       'console.log("时区",parseInt(a.data.timezone)),e&&e(parseInt(a.data.timezone))'.encode(),
                       b"e&&e(a.data)")
    app = replace_once(app, b'function(t){e.timer=setInterval((function(){e.footer_value.splice(5,1,"20"+e.dateFormat(e.get_gmt(-t),"YYYY-MM-DD hh:mm:ss"))}),1e3)}',
                       b"(" + helper + b").bind(this)")
    line = b'        json_add_string uptime "$uptime"\n        json_add_string timezone "$timezone"\n'
    adapter = replace_once((base/READ).read_bytes(), line,
                           line + b'        json_add_string utc_offset "$(date +%z)"\n')
    manifest = replace_once((base/MANIFEST).read_bytes(), old[APP].encode(), new[APP].encode())
    for name, expected in ((APP, app), (READ, adapter), (MANIFEST, manifest)):
        if expected != (clock/name).read_bytes():
            raise ValueError("unexpected bytes outside reviewed edits: " + name)
    return {"baseline": BASE, "candidate": CLOCK, "vendor_sha256": REFERENCE,
            "checked_entries": len(layout), "checked_files": len(old), "changed": {p: [old[p], new[p]] for p in changes},
            "scope": "offline OEM footer package comparison", "flash_allowed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "clock", "vendor"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.baseline, args.clock, args.vendor), indent=2))
