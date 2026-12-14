"""Byte-exact development modules for the OEM stager.

This is not an acceptance or release authority. Shared stage changes still
require complete review. Component changes still require an actual restage.
"""
import argparse
import ast
import json
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
STAGER=Path("rebuild/oem-updated/stage_variant.py")
MODULES=Path("rebuild/oem-updated/stage-modules")
# Anchors are full lines at the existing patch boundaries. Multi-asset views
# and shared variables remain in their original order.
BOUNDARIES=(
 ("dashboard",b'        # Fix the vendor dashboard'),
 ("logs",b'        # Parse the redacted native log format'),
 ("client",b'        # Wire the original OEM connected-client action'),
 ("pppoe",b'        # Replace the vendor\'s state-changing GET calls'),
 ("diagnostics-survey",b'        # Keep the original OEM forms; save against'),
 ("wifi-regulatory",b'        # Both vendor Wi-Fi views embed the same legacy POST callback.'),
 ("diagnostics-survey-body",b"        diagnostics_name = 'chunk-2d0c4a94.805a5d25.js'"),
 ("wifi-power",b'        # Replace the obsolete vendor power modes'),
 ("watchdog",b'        # Replace vendor global restart form'),
 ("ntp",b'        # Keep unsupported timezone'),
 ("firewall-defaults",b'        # Only supported native defaults'),
 ("route",b'        # Native managed route editor'),
 ("retired-mesh",b'        # Retire legacy write actions'),
 ("ttl",b'        # Use native revision and receipt-aware forwarding'),
 ("disk",b'        # Preserve native disk inventory only'),
 ("smb",b'        # Retire both SMB edit components'),
 ("optional",b'        # Native optional services replace'),
 ("backup-firmware",b'        # Stock backup used a public path'),
 ("guest-voice",b'        # Guest remains optional'),
 ("lte",b'        # Keep the shared polling helper'),
 ("interface-pppoe-dhcp",b'        name = "chunk-2d0b2983.5d159001.js"'),
 ("traffic",b'        # Replace the legacy seven-day chart'),
 ("schedule",b'        # Use native revision and numeric weekday contract'),
 ("shared-package",b'        routed = route_oem_cgi(files / "www")'),
)
SHARED=frozenset(("shared-prefix","shared-package","diagnostics-survey","diagnostics-survey-body","retired-mesh","interface-pppoe-dhcp"))
# Reviewed output owner groups for isolated UI patches. The planner is a
# development recommendation only; changed actual output is verified separately.
ASSETS={
 "wifi-regulatory":("chunk-6ddd92d1.596da49b.js","chunk-67c1125f.01200281.js"),
 "dashboard":("home.5db31f8c.js",),
 "logs":("chunk-2d0b2c80.76530190.js",),
 "client":("chunk-2d0c8fa4.ea2af3a8.js",),
 "pppoe":("chunk-4f3e33ae.e79f6535.js",),
 "wifi-power":("chunk-2d0de517.2890033a.js",),
 "watchdog":("chunk-cf453918.561907ef.js",),
 "ntp":("chunk-2d21dbcb.d508d1ac.js",),
 "firewall-defaults":("chunk-f69e95a2.1b05a45e.js","chunk-2d2266bc.9711a822.js"),
 "route":("chunk-f4abe284.0366174d.js",),
 "ttl":("chunk-2d0d091d.e25d2087.js",),
 "disk":("chunk-054410f4.4ba087eb.js",),
 "optional":("chunk-2d20f743.9c6cf458.js","chunk-2d224d12.c4bda38e.js","chunk-2d225296.9ea3b9f6.js"),
 "backup-firmware":("chunk-153df413.d4aab695.js","chunk-25db5b9c.30ea3a80.js"),
 "guest-voice":("chunk-2d0c11c7.1bbced5d.js","chunk-2d0d6200.6fca3f4f.js"),
 "lte":("chunk-bcfb963a.0b89faf7.js","chunk-1ef12905.aa3de63a.js"),
 "traffic":("chunk-2d0dac93.ea499f5a.js",),
 "schedule":("chunk-2d228ff9.2e04f036.js",),
}
# SMB includes additional shared vendor form patches; keep it strict.
def partition(data):
    return dict(_partition_bytes(data))

@lru_cache(maxsize=8)
def _partition_bytes(data):
    ast.parse(data)
    lines=data.splitlines(keepends=True)
    starts=[0];names=["shared-prefix"]
    for name,anchor in BOUNDARIES:
        hits=[i for i,line in enumerate(lines) if line.startswith(anchor)]
        if name=="wifi-regulatory" and not hits:
            hits=[i for i,line in enumerate(lines) if line.startswith(dict(BOUNDARIES)["diagnostics-survey-body"])]
        if len(hits)!=1 or hits[0]<starts[-1] or (hits[0]==starts[-1] and name!="diagnostics-survey-body"):
            raise ValueError("unknown or reordered stager boundary: "+name)
        starts.append(hits[0]);names.append(name)
    return tuple((name,b"".join(lines[a:b])) for name,a,b in zip(names,starts,starts[1:]+[len(lines)]))

def export(data,directory):
    parts=partition(data)
    directory.mkdir(parents=True,exist_ok=False)
    for name,part in parts.items():(directory/(name+".part")).write_bytes(part)
    (directory/"layout.json").write_text(json.dumps({"schema":"oem-stage-module-layout.v1","parts":list(parts)},indent=2)+"\n")

def assemble(directory):
    names=["shared-prefix"]+[n for n,_ in BOUNDARIES]
    expected={"layout.json"}|{n+".part" for n in names}
    if directory.is_symlink() or {p.name for p in directory.iterdir()}!=expected or any(p.is_symlink() or not p.is_file() for p in directory.iterdir()):
        raise ValueError("unexpected staging module inventory")
    layout=json.loads((directory/"layout.json").read_text())
    if layout!={"schema":"oem-stage-module-layout.v1","parts":names}:
        raise ValueError("unexpected staging layout")
    parts={n:(directory/(n+".part")).read_bytes() for n in names}
    result=b"".join(parts.values())
    if partition(result)!=parts:raise ValueError("staging boundary mismatch")
    return _compiled_bytes(result)

@lru_cache(maxsize=8)
def _compiled_bytes(result):
    compile(result,str(STAGER),"exec")
    return result

def impact(before,after):
    a,b=partition(before),partition(after)
    changed=[n for n in a if a[n]!=b[n]]
    unknown=[n for n in changed if n in SHARED or n not in ASSETS]
    assets=sorted({"files/www/assets/js/"+x for n in changed for x in ASSETS.get(n,())})
    return {"changed_modules":changed,"expected_changed_assets":assets,
            "requires_shared_review":unknown,"actual_restage_required":bool(changed),
            "acceptance_modified":False,"flash_allowed":False}

def verify_output_impact(before_root,after_root,before_package,after_package,vendor):
    """Compare two real packages; report only, never grant acceptance."""
    from exact_stage_receipt import capture,matches_package
    before,after=(r/STAGER for r in (before_root,after_root))
    # A candidate must carry the matching source modules.
    if assemble(after_root/MODULES)!=after.read_bytes():
        raise ValueError("candidate stager differs from module source")
    report=impact(before.read_bytes(),after.read_bytes())
    if report["requires_shared_review"]:
        raise ValueError("shared stager change requires separate review")
    a=capture(before_package,vendor,before_root)
    b=capture(after_package,vendor,after_root)
    if not matches_package(before_package,a) or not matches_package(after_package,b):
        raise ValueError("actual staging package mismatch")
    if set(a["files"])!=set(b["files"]):
        raise ValueError("stage inventory changed")
    delta=sorted(p for p,h in a["files"].items() if b["files"][p]!=h)
    if set(delta)-set(report["expected_changed_assets"]):
        raise ValueError("actual staged output outside reviewed component boundary")
    return dict(report,actual_changed_assets=delta,actual_stage_files=len(a["files"]),
                actual_packages_verified=True,source_equivalence_only=not delta)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("export","verify","assemble","impact"))
    p.add_argument("source",type=Path)
    p.add_argument("target",type=Path)
    a=p.parse_args()
    if a.mode=="export":export(a.source.read_bytes(),a.target)
    elif a.mode=="verify":
        if assemble(a.target)!=a.source.read_bytes():raise SystemExit("staging source differs from modules")
        print("STAGER_MODULE_ASSEMBLY=EXACT")
    elif a.mode=="assemble":
        data=assemble(a.source)
        with a.target.open("xb") as f:f.write(data)
    else:print(json.dumps(impact(a.source.read_bytes(),a.target.read_bytes()),indent=2))
