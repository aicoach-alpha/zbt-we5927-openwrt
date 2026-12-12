"""Development-only module assembly and structural impact for OEM adapters.

The generated adapter remains the runtime source consumed by the existing
stager. Nothing here edits acceptance receipts or authorizes release.
"""
import argparse
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = Path("rebuild/oem-updated/backend/read-only-adapter.sh")
MODULES = Path("rebuild/oem-updated/backend/read-only-modules")
WRITE_ADAPTER = Path("rebuild/oem-updated/backend/write-adapter.sh")
WRITE_MODULES = Path("rebuild/oem-updated/backend/write-modules")
START = b'case "$1" in\n'
END = b'    *) error "operation not implemented" ;;\nesac\njson_dump\n'
WRITE_START = b'case "$op" in\n'
WRITE_END = b'    *) fail "operation not implemented";;\nesac\njson_init; json_add_string code 1; json_add_string reason "native operation accepted"\ncase "$op" in set_lan_config|set_wan_config|setWiFi2|set_static_route|set_wifi_guest|set_wifi_power) json_add_string apply_state pending_manual_activation;; esac\njson_dump\n'
LABEL = re.compile(rb"^    ([a-zA-Z0-9_]+(?:\|[a-zA-Z0-9_]+)*)\)\n", re.M)
NAME = re.compile(r"[a-zA-Z0-9_]+")
def digest(data):
    return hashlib.sha256(data).hexdigest()
def partition(data, variant="read"):
    start, end = (START, END) if variant=="read" else (WRITE_START, WRITE_END) if variant=="write" else (None,None)
    if start is None: raise ValueError("unknown variant")
    # Recognize the checked-in adapter's specific generated layout, not an
    # arbitrary shell grammar. Unsupported structure requires manual review.
    starts=list(re.finditer(rb"^"+re.escape(start),data,re.M))
    if len(starts)!=1 or not data.endswith(end):
        raise ValueError("unsupported dispatcher layout")
    prelude=data[:starts[0].start()]
    body=data[starts[0].end():-len(end)]
    matches = list(LABEL.finditer(body))
    if not matches or matches[0].start() != 0:
        raise ValueError("unrecognized first case")
    parts = {}
    operations = set()
    for i, match in enumerate(matches):
        labels = match.group(1).decode("ascii").split("|")
        if operations.intersection(labels) or len(labels) != len(set(labels)):
            raise ValueError("duplicate operation")
        operations.update(labels)
        block = body[match.start():matches[i+1].start() if i+1 < len(matches) else len(body)]
        if not block.endswith(b"        ;;\n"):
            raise ValueError("unsupported case termination")
        parts[labels[0]] = (labels, block)
    return prelude + start, parts, end

def export_modules(data, directory, variant="read"):
    prelude, parts, footer = partition(data, variant)
    directory.mkdir(parents=True, exist_ok=False)
    (directory/"shared-prefix.part").write_bytes(prelude)
    (directory/"shared-suffix.part").write_bytes(footer)
    rows = []
    for name, (labels, block) in parts.items():
        file = name + ".part"
        (directory/file).write_bytes(block)
        rows.append({"file":file, "operations":labels})
    (directory/"layout.json").write_text(json.dumps({"schema":"oem-adapter-module-layout.v1","variant":variant,"modules":rows},indent=2)+"\n")

def assemble(directory, variant="read"):
    # Every call reads the exact current bytes; only deterministic assembly and
    # syntax validation of identical inventories are memoized. No path/mtime
    # cache, and no mutable acceptance result is reused.
    if directory.is_symlink():
        raise ValueError("unexpected module inventory")
    files=sorted(directory.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("unexpected module inventory")
    snapshot=tuple((p.name,p.read_bytes()) for p in files)
    if {p.name for p in directory.iterdir()}!={name for name,_ in snapshot}:
        raise ValueError("module inventory changed during read")
    return _assemble_snapshot(variant,snapshot)

@lru_cache(maxsize=8)
def _assemble_snapshot(variant,snapshot):
    files=dict(snapshot)
    if not {"layout.json","shared-prefix.part","shared-suffix.part"}.issubset(files):
        raise ValueError("missing module inventory")
    layout = json.loads(files["layout.json"])
    if layout["schema"] != "oem-adapter-module-layout.v1" or layout["variant"]!=variant:
        raise ValueError("unsupported layout")
    expected = {"layout.json","shared-prefix.part","shared-suffix.part"}
    seen = set()
    data = files["shared-prefix.part"]
    for row in layout["modules"]:
        ops = row["operations"]
        if not ops or not all(isinstance(n,str) and NAME.fullmatch(n) for n in ops):
            raise ValueError("invalid operation label")
        file = ops[0]+".part"
        if row["file"] != file or file in expected or seen.intersection(ops) or len(ops)!=len(set(ops)):
            raise ValueError("invalid or duplicate module")
        expected.add(file); seen.update(ops)
        if file not in files: raise ValueError("missing module: "+file)
        block = files[file]
        if not block.startswith(("    "+"|".join(ops)+")\n").encode()) or not block.endswith(b"        ;;\n"):
            raise ValueError("module labels or terminator changed")
        data += block
    data += files["shared-suffix.part"]
    if set(files) != expected:
        raise ValueError("unexpected module inventory")
    prefix, parts, suffix = partition(data, variant)
    if [labels for labels, _ in parts.values()] != [r["operations"] for r in layout["modules"]]:
        raise ValueError("assembled dispatcher layout mismatch")
    subprocess.run(["sh","-n"],input=data,check=True,capture_output=True)
    return data

def impact(old, new, variant="read"):
    a, before, z = partition(old, variant)
    b, after, y = partition(new, variant)
    layout_changed = [(k,v[0]) for k,v in before.items()] != [(k,v[0]) for k,v in after.items()]
    shared_changed = a != b or z != y
    global_change = layout_changed or shared_changed
    changed = sorted(k for k in set(before)|set(after) if before.get(k)!=after.get(k))
    return {"schema":"oem-module-development-impact.v1",
            "variant":variant,"shared_changed":shared_changed,"layout_changed":layout_changed,
            "changed_modules":changed,
            "structurally_unchanged_modules":sorted(set(before)&set(after)-set(changed)) if not global_change else [],
            "all_modules_require_review":global_change,
            "old_adapter_sha256":digest(old),"new_adapter_sha256":digest(new),
            "module_sha256":{k:digest(v[1]) for k,v in after.items()},
            "development_only":True,"acceptance_modified":False,"flash_allowed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--variant",choices=("read","write"),default="read")
    s=p.add_subparsers(dest="command",required=True)
    s.add_parser("check")
    a=s.add_parser("assemble");a.add_argument("output",type=Path)
    a=s.add_parser("impact");a.add_argument("old",type=Path);a.add_argument("new",type=Path)
    args=p.parse_args()
    if args.command=="impact":
        print(json.dumps(impact(args.old.read_bytes(),args.new.read_bytes(),args.variant),indent=2));return
    adapter, modules = (ADAPTER,MODULES) if args.variant=="read" else (WRITE_ADAPTER,WRITE_MODULES)
    data=assemble(ROOT/modules,args.variant)
    if args.command=="check":
        if data!=(ROOT/adapter).read_bytes():raise SystemExit("module source and generated adapter differ")
        print("BYTE_IDENTICAL",len(partition(data,args.variant)[1]),digest(data))
    else:
        # Explicit output only, never modifies the runtime or evidence automatically.
        with args.output.open("xb") as f:f.write(data)
        print("ASSEMBLED",digest(data))

if __name__=="__main__":main()
