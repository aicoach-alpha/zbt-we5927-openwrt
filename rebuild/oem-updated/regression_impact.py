"""Development-only impact report. Never author receipts or approve release.

Compare verified old/new staged inventories, and classify existing receipts
using the exact component declarations already present in the validators.
An unchanged declared scope is only a candidate for evidence reuse after
dependency review, not permission to bypass the current acceptance gate.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
from exact_stage_receipt import PROOF, REFERENCE, capture, matches_package

ROOT=Path(__file__).resolve().parents[2]
STAGE="rebuild/oem-updated/stage_variant.py"
GATE="rebuild/oem-updated/prebuild_gate.py"
GLOBAL={"development-manifest.json",STAGE,PROOF}
COMMON={
    "files/www/assets/js/app.d4300432.js",
    "files/www/cgi-bin/webapi",
    "files/usr/libexec/oem-updated/read-only-adapter",
    "files/usr/libexec/oem-updated/write-adapter",
    "files/usr/share/rpcd/acl.d/oem-updated.json",
}
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def literal_bindings(nodes):
    values={}
    for n in nodes:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
            try:values[n.targets[0].id]=ast.literal_eval(n.value)
            except (ValueError,TypeError):pass
    return values

def scopes(gate):
    tree=ast.parse(gate.read_text()); globals_=literal_bindings(tree.body); result={}
    for f in tree.body:
        if not isinstance(f,ast.FunctionDef) or not f.name.endswith("_review_valid"):continue
        calls=[n for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="current_stage_valid"]
        if not calls:continue
        names={n.value for n in ast.walk(f) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith("rebuild/oem-updated/") and n.value.endswith("-source-review.json")}
        if len(names)!=1:continue
        bindings=globals_|literal_bindings(list(ast.walk(f)))
        components=set()
        for call in calls:
            node=call.args[3]
            val=bindings.get(node.id) if isinstance(node,ast.Name) else ast.literal_eval(node)
            if not isinstance(val,(tuple,list,set)) or not val or not all(isinstance(v,str) and v.startswith("files/") for v in val):
                raise ValueError("unresolved component scope: "+f.name)
            components.update(val)
        result[names.pop()]=components
    return result

def classify(components, changed, dependencies, drift, name):
    if drift:return "retest_source_or_evidence_changed"
    if components is None:return "manual_scope_review"
    if changed & (components|COMMON):return "retest_staged_dependency_changed"
    # The maintenance validator additionally binds the whole manifest and
    # stage producer to historical crypto evidence. Never auto-classify it.
    if name=="maintenance-source-review.json":return "manual_manifest_review"
    if not dependencies:return "manual_scope_review"
    return "declared_scope_unchanged"

def plan(root, old_package, new_package, vendor):
    old=json.loads((root/PROOF).read_text())
    if old["reference_sha256"]!=REFERENCE or old["flash_allowed"] is not False or old["full_restage"] is not True or not matches_package(old_package,old):
        raise ValueError("old exact stage does not match")
    new=capture(new_package,vendor,root)
    if set(old["files"])!=set(new["files"]):raise ValueError("package inventory changed; full review required")
    changed={f for f,h in old["files"].items() if h!=new["files"][f]}
    known=scopes(root/GATE); rows=[]
    for p in sorted((root/"rebuild/oem-updated").glob("*source-review.json")):
        r=json.loads(p.read_text());relative=p.relative_to(root).as_posix()
        if r["reference_sha256"]!=REFERENCE or r["flash_allowed"] is not False:raise ValueError("invalid receipt "+relative)
        deps=set(r["source_sha256"])-GLOBAL
        drift=[]
        for f,h in (r["source_sha256"]|r["logs"]).items():
            if f in GLOBAL:continue
            q=root/f
            if not q.is_file() or q.is_symlink() or sha(q)!=h:drift.append(f)
        components=known.get(relative)
        if components is not None and not components <= set(old["files"]):raise ValueError("missing component "+relative)
        status=classify(components,changed,deps,drift,p.name)
        rows.append({"receipt":relative,"operations":sorted(r["operations"]),"status":status,"changed_components":sorted(changed & (components or set())),"changed_dependencies":sorted(drift)})
    return {"schema":"oem-development-impact.v1","changed_files":sorted(changed),"stage_file_count":len(new["files"]),"receipts":rows,"global_checks_required":True,"password_receipt_requires_separate_review":True,"gate_modified":False,"release_authorized":False,"flash_allowed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_package",type=Path);p.add_argument("new_package",type=Path);p.add_argument("vendor",type=Path)
    a=p.parse_args();print(json.dumps(plan(ROOT,a.old_package,a.new_package,a.vendor),indent=2))
if __name__=="__main__":main()
