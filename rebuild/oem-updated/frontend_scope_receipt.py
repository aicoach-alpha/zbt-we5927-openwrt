"""Exact, isolated frontend substitution proof; no release authorization.

Only explicitly registered, locally inserted view components are eligible.
Shared stager, routing inventory, authentication, package manifest, and
unregistered assets remain full-stage dependencies.
"""
import hashlib
import json
from pathlib import Path
from exact_stage_receipt import capture, matches_package, REFERENCE

PROOF_PATH = "rebuild/oem-updated/frontend-scoped-change.json"
SCHEMA = "oem-frontend-scoped-change.v1"
VIEWS = {
    "disk-view.js": ("chunk-054410f4.4ba087eb.js",),
    "mesh-view.js": ("chunk-35f2fde8.10293474.js",),
    "ntp-view.js": ("chunk-2d21dbcb.d508d1ac.js",),
    "ttl-view.js": ("chunk-2d0d091d.e25d2087.js",),
    "route-view.js": ("chunk-f4abe284.0366174d.js",),
    "power-view.js": ("chunk-2d0de517.2890033a.js",),
    "watchdog-view.js": ("chunk-cf453918.561907ef.js",),
    "firewall-defaults-view.js": ("chunk-f69e95a2.1b05a45e.js", "chunk-2d2266bc.9711a822.js"),
    "smb-view.js": ("chunk-33a47ebe.c8f6e7f1.js", "chunk-2d213e1f.23b815a9.js"),
    "optional-view.js": ("chunk-2d20f743.9c6cf458.js", "chunk-2d224d12.c4bda38e.js", "chunk-2d225296.9ea3b9f6.js"),
}
OWNERS = {"files/www/assets/js/"+asset:"rebuild/oem-updated/frontend/"+source
          for source,assets in VIEWS.items() for asset in assets}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def rendered(source):
    # Same literal route normalization used by stage_variant.route_oem_cgi.
    code=source.decode("utf-8").strip()
    for legacy in ('"/webapi/webapi?', '"/webapi/?', '"/webapi?',
                   "'/webapi/webapi?", "'/webapi/?", "'/webapi?"):
        code=code.replace(legacy,legacy[0]+"/cgi-bin/webapi?")
    if not code:
        raise ValueError("empty view source")
    return code.encode()

def exact_substitution(before, after, old_source, new_source):
    old,new=rendered(old_source),rendered(new_source)
    return old!=new and before.count(old)==1 and before.replace(old,new,1)==after

def capture_change(old_root, new_root, old_package, new_package, vendor):
    a=capture(old_package,vendor,old_root);b=capture(new_package,vendor,new_root)
    if not matches_package(old_package,a) or not matches_package(new_package,b):
        raise ValueError("actual package mismatch")
    if a["source_stage_sha256"]!=b["source_stage_sha256"] or a["manifest_sha256"]!=b["manifest_sha256"]:
        raise ValueError("shared staging/manifest changed")
    if set(a["files"])!=set(b["files"]):
        raise ValueError("stage inventory changed")
    changed={name for name,h in a["files"].items() if b["files"][name]!=h}
    if not changed or not changed.issubset(OWNERS):
        raise ValueError("unregistered or shared asset changed")
    result={}
    for asset in sorted(changed):
        source=OWNERS[asset]
        old=(old_root/source).read_bytes();new=(new_root/source).read_bytes()
        if not exact_substitution((old_package/asset).read_bytes(),(new_package/asset).read_bytes(),old,new):
            raise ValueError("not an exact isolated view substitution: "+asset)
        result[asset]={"source":source,"source_before":digest(old),"source_after":digest(new),
                       "asset_before":a["files"][asset],"asset_after":b["files"][asset]}
    # A multi-asset view must change as one unit. Never accept a partial update.
    for row in result.values():
        if {p for p,s in OWNERS.items() if s==row["source"]}-changed:
            raise ValueError("incomplete multi-asset view substitution")
    return {"schema":SCHEMA,"reference_sha256":REFERENCE,
            "stager_sha256":a["source_stage_sha256"],"manifest_sha256":a["manifest_sha256"],
            "changes":result,"hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}

def independent_assets(root, baseline, current, legacy):
    """Return exactly proven irrelevant changed assets, otherwise no reuse."""
    if set(baseline)!=set(current):
        return set()
    changed={p for p in baseline if baseline[p]!=current[p]}
    if not changed or not changed.issubset(OWNERS):
        return set()
    try:
        path=root/PROOF_PATH
        if path.is_symlink() or not path.is_file():
            return set()
        proof=json.loads(path.read_text())
        if (proof["schema"]!=SCHEMA or proof["reference_sha256"]!=REFERENCE
                or proof["hardware_uat"]!="not_run" or proof["browser_uat"]!="not_run"
                or proof["flash_allowed"] is not False
                or proof["stager_sha256"]!=legacy["source_sha256"]["rebuild/oem-updated/stage_variant.py"]
                or proof["manifest_sha256"]!=baseline.get("development-manifest.json")
                or proof["manifest_sha256"]!=current.get("development-manifest.json")
                or set(proof["changes"])!=changed):
            return set()
        for asset,row in proof["changes"].items():
            source=OWNERS.get(asset)
            if (not source or row["source"]!=source
                    or source in legacy["source_sha256"]
                    or row["asset_before"]!=baseline.get(asset)
                    or row["asset_after"]!=current.get(asset)
                    or not isinstance(row["source_before"],str)
                    or len(row["source_before"])!=64
                    or any(c not in "0123456789abcdef" for c in row["source_before"])
                    or row["source_before"]==row["source_after"]
                    or (root/source).is_symlink() or not (root/source).is_file()
                    or digest((root/source).read_bytes())!=row["source_after"]
                    or {p for p,s in OWNERS.items() if s==source}-changed):
                return set()
        return changed
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return set()

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("old_root","new_root","old_package","new_package","vendor"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(capture_change(a.old_root,a.new_root,a.old_package,a.new_package,a.vendor),indent=2))
