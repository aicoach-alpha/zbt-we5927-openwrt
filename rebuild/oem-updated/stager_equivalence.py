"""Prove semantic-identical stager source and identical actual staged output.

Source-only evidence reuse. Shared behavior changes, output drift, and
historically pinned security receipts are not waived by this mechanism.
"""
import ast
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from exact_stage_receipt import BACKEND, PROOF, REFERENCE, capture, matches_package, valid
from stage_modules import STAGER, MODULES, assemble, impact

EQUIVALENCE = "rebuild/oem-updated/stager-equivalence.json"
SCHEMA = "oem-stager-equivalence.v1"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(root,name):
    p=root/name
    if not p.is_file() or p.is_symlink():
        raise ValueError("missing or nonregular evidence: "+str(name))
    return p.read_bytes()

@lru_cache(maxsize=4)
def semantic(data):
    return ast.dump(ast.parse(data,type_comments=True),include_attributes=False)

def same_output(before,after):
    return ({k:v for k,v in before.items() if k!="source_stage_sha256"}
            =={k:v for k,v in after.items() if k!="source_stage_sha256"})

def capture_equivalence(old_root,new_root,old_package,new_package,vendor):
    old=read(old_root,STAGER);new=read(new_root,STAGER)
    if old==new or semantic(old)!=semantic(new):
        raise ValueError("stager semantics differ or source did not change")
    if assemble(new_root/MODULES)!=new:
        raise ValueError("current stager/module mismatch")
    changes=impact(old,new)
    if changes["requires_shared_review"] or not changes["changed_modules"]:
        raise ValueError("shared or unmapped stager edit")
    baseline=capture(old_package,vendor,old_root)
    current=capture(new_package,vendor,new_root)
    historic=read(old_root,PROOF)
    if baseline!=json.loads(historic):
        raise ValueError("baseline actual package does not match accepted stage")
    if not matches_package(old_package,baseline) or not matches_package(new_package,current):
        raise ValueError("actual package mismatch")
    if not same_output(baseline,current):
        raise ValueError("staged package output changed")
    return {"schema":SCHEMA,"reference_sha256":REFERENCE,
            "before_source":old.decode("utf-8"),"before_stage_text":historic.decode("utf-8"),
            "after_source_sha256":sha(new),"after_stage":current,
            "changed_modules":changes["changed_modules"],
            "hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}

def equivalent_hash(root,legacy,reference,proof):
    """Return the actual source hash only when historical and current evidence agree."""
    try:
        if reference!=REFERENCE:return None
        path=str(STAGER)
        expected=legacy["source_sha256"][path]
        new=read(root,STAGER);actual=sha(new)
        if actual==expected:return None
        e=json.loads(read(root,EQUIVALENCE))
        old=e["before_source"].encode("utf-8")
        historic=e["before_stage_text"].encode("utf-8")
        baseline=json.loads(historic)
        if (e["schema"]!=SCHEMA or e["reference_sha256"]!=reference
                or e["hardware_uat"]!="not_run" or e["browser_uat"]!="not_run"
                or e["flash_allowed"] is not False
                or sha(old)!=expected or e["after_source_sha256"]!=actual
                or e["after_stage"]!=proof
                or (PROOF in legacy["source_sha256"] and sha(historic)!=legacy["source_sha256"][PROOF])
                or not valid(baseline,expected,reference,BACKEND)
                or not valid(proof,actual,reference,BACKEND)
                or not same_output(baseline,proof)
                or semantic(old)!=semantic(new)
                or assemble(root/MODULES)!=new):
            return None
        changes=impact(old,new)
        if changes["requires_shared_review"] or not changes["changed_modules"] or changes["changed_modules"]!=e["changed_modules"]:
            return None
        for dest,src in BACKEND.items():
            if proof["files"][dest]!=sha(read(root,src)):return None
        return actual
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError,UnicodeError):
        return None

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("old_root","new_root","old_package","new_package","vendor"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(capture_equivalence(a.old_root,a.new_root,a.old_package,a.new_package,a.vendor),indent=2))
