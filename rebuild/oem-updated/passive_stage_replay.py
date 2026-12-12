"""Revalidate explicitly registered passive source scopes on a real local UI change.

Never grants functional, security, write, signing, browser, hardware or flash
acceptance. Original receipts and logs are immutable. The candidate CLI still
verifies every actual package file.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from exact_stage_receipt import BACKEND, PROOF, REFERENCE, capture, matches_package, valid
from stage_modules import STAGER, MODULES, assemble, impact

REPLAY="rebuild/oem-updated/passive-stage-replay.json"
LOG_DIR="docs/oem-source-acceptance/passive-stage-replay"
SCHEMA="oem-passive-stage-replay.v1"
CLIENT="files/www/assets/js/chunk-2d0c8fa4.ea2af3a8.js"
CLIENT_SOURCE="rebuild/oem-updated/frontend/client-inventory-methods.js"
READ_ADAPTER="files/usr/libexec/oem-updated/read-only-adapter"
# Only existing passive source receipts with a reviewed dependency closure.
# Client write policy, firewall, signing and other strict scopes are excluded.
ELIGIBLE={
 "disk-read":("get_disk",),
 "mesh-read":("get_mesh_topology",),
 "tunnel-inventory":("get_n2n_status","get_ss_dns","get_ss_redir","get_ss_tunnel_info"),
 "smb-inventory":("get_samba_info",),
 "wan-read":("get_wan_config",),
 "pppoe-status":("get_pppoe_status",),
}

def read(root,name):
    p=root/name
    if not p.is_file() or p.is_symlink():
        raise ValueError("missing or nonregular replay input: "+str(name))
    return p.read_bytes()

def sha(data):return hashlib.sha256(data).hexdigest()

def load(root,name):return json.loads(read(root,name))

def parse_log(log):
    lines=log.splitlines()
    actual=[]
    for line in lines:
        if not line.startswith("test_"):continue
        m=re.fullmatch(r"(test_\w+) \(([^)]+)\) \.\.\. ok",line)
        if not m:raise ValueError("nonpassing test in replay log")
        method,name=m.groups()
        actual.append(name if name.endswith("."+method) else name+"."+method)
    if (not actual or len(set(actual))!=len(actual)
            or len(re.findall(r"^Ran "+str(len(actual))+r" tests? in [0-9.]+s$",log,re.M))!=1
            or log.count("\nOK\n")!=1 or "skipped" in log
            or "\nFAILED" in log or "DEVELOPMENT_GROUP_TIMEOUT" in log):
        raise ValueError("incomplete replay log")
    return actual

def required_tests(root,legacy):
    out=[]
    for name,digest in sorted(legacy["logs"].items()):
        raw=read(root,name)
        if sha(raw)!=digest:raise ValueError("historical log drift: "+name)
        for test in parse_log(raw.decode()):
            source="scripts/tests/"+test.split(".")[0]+".py"
            if source not in legacy["source_sha256"] or sha(read(root,source))!=legacy["source_sha256"][source]:
                raise ValueError("replay test source drift: "+source)
            if test not in out:out.append(test)
    if not out:raise ValueError("no replay tests")
    return sorted(out)

def stage_delta(root,historic_source,historic_text,current,reference):
    before=json.loads(historic_text)
    source=read(root,STAGER)
    if reference!=REFERENCE or not valid(before,sha(historic_source),reference,BACKEND) or not valid(current,sha(source),reference,BACKEND):
        raise ValueError("invalid exact stage proof")
    if assemble(root/MODULES)!=source:
        raise ValueError("candidate stager module assembly mismatch")
    change=impact(historic_source,source)
    if change["changed_modules"]!=["client"] or change["requires_shared_review"]:
        raise ValueError("not an isolated client stage module change")
    if set(before["files"])!=set(current["files"]) or before["manifest_sha256"]!=current["manifest_sha256"]:
        raise ValueError("stage inventory or manifest changed")
    delta={p for p,h in before["files"].items() if current["files"][p]!=h}
    if CLIENT not in delta or delta-{CLIENT,READ_ADAPTER}:
        raise ValueError("nonlocal staged output changed")
    for dest,src in BACKEND.items():
        if current["files"][dest]!=sha(read(root,src)):
            raise ValueError("current backend source differs from staged output")
    return sorted(delta)

def scope_valid(root,legacy,scope,reference,current):
    """Recheck the actual candidate and fresh named tests; no release authority."""
    try:
        if current!=load(root,PROOF):
            return False
        if scope.name not in ELIGIBLE or set(scope.operations)!=set(ELIGIBLE[scope.name]):
            return False
        if legacy["operations"]!={op:"SOURCE_COMPLETE" for op in scope.operations}:
            return False
        r=load(root,REPLAY)
        row=r["scopes"][scope.name]
        old=r["before_source"].encode()
        historical=r["before_stage_text"].encode()
        if (r["schema"]!=SCHEMA or r["reference_sha256"]!=reference
                or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or sha(old)!=legacy["source_sha256"][str(STAGER)]
                or sha(historical)!=legacy["source_sha256"][PROOF]
                or r["after_stage_sha256"]!=sha(read(root,PROOF))
                or r["client_source_sha256"]!=sha(read(root,CLIENT_SOURCE))
                or r["changed_assets"]!=stage_delta(root,old,historical,current,reference)
                or row["legacy_sha256"]!=sha(read(root,scope.legacy))
                or row["scoped_sha256"]!=sha(read(root,scope.receipt))
                or row["exit_code"]!=0
                or row["operations"]!=sorted(scope.operations)):
            return False
        reuse=row.get("reuse")
        if reuse is not None:
            if (set(reuse)!={"prior_receipt_sha256","prior_stage_sha256","original_test_stage_sha256","executed_on_current_candidate"}
                    or reuse["executed_on_current_candidate"] is not False
                    or any(not isinstance(reuse[k],str) or not re.fullmatch(r"[0-9a-f]{64}",reuse[k])
                           for k in ("prior_receipt_sha256","prior_stage_sha256","original_test_stage_sha256"))):
                return False
        expected=required_tests(root,legacy)
        log=read(root,LOG_DIR+"/"+scope.name+".txt")
        return (row["test_ids"]==expected and row["log_sha256"]==sha(log)
                and sorted(parse_log(log.decode()))==expected)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError,UnicodeError):
        return False

def run(base,root,old_package,new_package,vendor,output,scope_names):
    """Run historical named tests against actual exact candidate package.

    Writes evidence only to a new directory; never updates historical receipts,
    acceptance rows or release gates.
    """
    from scoped_stage_receipt import SCOPES, valid as scoped_valid
    from adapter_development import bounded_test
    from exact_stage_receipt import inventory
    if not scope_names or set(scope_names)-set(ELIGIBLE):
        raise ValueError("unregistered passive scope")
    old=capture(old_package,vendor,base);new=capture(new_package,vendor,root)
    if old!=load(base,PROOF) or new!=load(root,PROOF):
        raise ValueError("actual stage differs from checked-in proof")
    if not matches_package(old_package,old) or not matches_package(new_package,new):
        raise ValueError("actual stage package differs")
    historic_source=read(base,STAGER);historic_text=read(base,PROOF)
    delta=stage_delta(root,historic_source,historic_text,new,REFERENCE)
    r={"schema":SCHEMA,"reference_sha256":REFERENCE,
       "before_source":historic_source.decode(),"before_stage_text":historic_text.decode(),
       "after_stage_sha256":sha(read(root,PROOF)),"client_source_sha256":sha(read(root,CLIENT_SOURCE)),
       "changed_assets":delta,"scopes":{},"hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}
    output.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(new_package))
    env["PYTHONPATH"]=os.pathsep.join((str(root/"scripts/tests"),str(root/"rebuild/oem-updated")))
    def identity():
        # Exact source inputs throughout the replay, including shared native
        # fixtures, not just the test file or mtime. Evidence is external.
        return {p:inventory(root/p) for p in ("rebuild","source","scripts","docs",".github")}
    inputs=identity()
    for scope in SCOPES:
        if scope.name not in scope_names:continue
        legacy=load(root,scope.legacy)
        if legacy!=load(base,scope.legacy) or read(root,scope.receipt)!=read(base,scope.receipt):
            raise ValueError("original receipt drift: "+scope.name)
        if not scoped_valid(base,legacy,REFERENCE,scope):
            raise ValueError("historical scope not valid: "+scope.name)
        tests=required_tests(root,legacy)
        rc,log=bounded_test([sys.executable,"-m","unittest","-v",*tests],root,env,native=True)
        path=output/(scope.name+".txt");path.write_text(log)
        try:passed=rc==0 and sorted(parse_log(log))==tests
        except ValueError:passed=False
        if identity()!=inputs or not matches_package(new_package,new) or not matches_package(old_package,old):
            raise ValueError("source/package drift during replay")
        if passed:
            r["scopes"][scope.name]={"operations":sorted(scope.operations),"exit_code":rc,
                "test_ids":tests,"log_sha256":sha(path.read_bytes()),
                "legacy_sha256":sha(read(root,scope.legacy)),
                "scoped_sha256":sha(read(root,scope.receipt))}
        print(scope.name,"PASS" if passed else "FAIL","tests",len(tests),"exit",rc,flush=True)
        (output/"passive-stage-replay.json").write_text(json.dumps(r,indent=2)+"\n")
    return r

def dependency_identity(root,scope,legacy,stage):
    """Exact dependency closure; the independently changed client asset is
    not an input of these explicitly registered passive scopes."""
    from scoped_stage_receipt import ADAPTERS, adapter_scope
    excluded={str(STAGER),PROOF}
    excluded_stage={CLIENT}
    adapters={}
    for variant,groups in scope.groups:
        excluded.add(str(ADAPTERS[variant][0]))
        excluded_stage.add(ADAPTERS[variant][2])
        value=adapter_scope(root,variant,groups)
        value.pop("all_module_hashes")
        adapters[variant]=value
    return {"legacy":sha(read(root,scope.legacy)),"scoped":sha(read(root,scope.receipt)),
            "deps":{p:sha(read(root,p)) for p in sorted(set(legacy["source_sha256"])|set(legacy["logs"])) if p not in excluded},
            "adapters":adapters,
            "stage":{p:h for p,h in stage["files"].items() if p not in excluded_stage},
            "tests":required_tests(root,legacy)}

def rebind(base,prior_root,root,old_package,prior_package,new_package,vendor,output,scope_names):
    """Reuse only real, previously validated logs for byte-identical scope
    dependencies on a different independently staged candidate.
    No test is claimed to have run on the new candidate.
    """
    from scoped_stage_receipt import SCOPES, valid as scoped_valid
    if not scope_names or set(scope_names)-set(ELIGIBLE):
        raise ValueError("unregistered passive scope")
    old,prior_stage,new=(capture(pkg,vendor,r) for pkg,r in (
        (old_package,base),(prior_package,prior_root),(new_package,root)))
    for r,pkg,proof in ((base,old_package,old),(prior_root,prior_package,prior_stage),(root,new_package,new)):
        if proof!=load(r,PROOF) or not matches_package(pkg,proof):
            raise ValueError("actual stage differs from proof")
    prior=load(prior_root,REPLAY)
    historic_source=read(base,STAGER);historic_text=read(base,PROOF)
    delta=stage_delta(root,historic_source,historic_text,new,REFERENCE)
    if not stage_delta(prior_root,historic_source,historic_text,prior_stage,REFERENCE):
        raise ValueError("prior stage delta unavailable")
    proof_sha=sha(read(root,PROOF))
    r={"schema":SCHEMA,"reference_sha256":REFERENCE,
       "before_source":historic_source.decode(),"before_stage_text":historic_text.decode(),
       "after_stage_sha256":proof_sha,"client_source_sha256":sha(read(root,CLIENT_SOURCE)),
       "changed_assets":delta,"scopes":{},"hardware_uat":"not_run","browser_uat":"not_run","flash_allowed":False}
    output.mkdir(parents=True,exist_ok=False)
    for scope in SCOPES:
        if scope.name not in scope_names:continue
        legacy=load(root,scope.legacy)
        if (legacy!=load(base,scope.legacy) or legacy!=load(prior_root,scope.legacy)
                or read(root,scope.receipt)!=read(base,scope.receipt)
                or not scoped_valid(base,legacy,REFERENCE,scope)
                or not scoped_valid(prior_root,legacy,REFERENCE,scope)
                or not scope_valid(prior_root,legacy,scope,REFERENCE,prior_stage)
                or dependency_identity(prior_root,scope,legacy,prior_stage)!=dependency_identity(root,scope,legacy,new)):
            print(scope.name,"REPLAY_REQUIRED",flush=True)
            continue
        row=dict(prior["scopes"][scope.name])
        row["reuse"]={"prior_receipt_sha256":sha(read(prior_root,REPLAY)),
                      "prior_stage_sha256":sha(read(prior_root,PROOF)),
                      "original_test_stage_sha256":row.get("reuse",{}).get("original_test_stage_sha256",prior["after_stage_sha256"]),
                      "executed_on_current_candidate":False}
        (output/(scope.name+".txt")).write_bytes(read(prior_root,LOG_DIR+"/"+scope.name+".txt"))
        r["scopes"][scope.name]=row
        print(scope.name,"REUSED","tests",len(row["test_ids"]),"executed",0,flush=True)
    (output/"passive-stage-replay.json").write_text(json.dumps(r,indent=2)+"\n")
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("base","root","old_package","new_package","vendor","output"):
        p.add_argument(name,type=Path)
    p.add_argument("--scopes",nargs="+",choices=sorted(ELIGIBLE),required=True)
    p.add_argument("--reuse-from",type=Path)
    p.add_argument("--reuse-package",type=Path)
    a=p.parse_args()
    if bool(a.reuse_from)!=bool(a.reuse_package):
        p.error("--reuse-from and --reuse-package must be supplied together")
    if a.reuse_from:
        result=rebind(a.base.resolve(),a.reuse_from.resolve(),a.root.resolve(),
                      a.old_package.resolve(),a.reuse_package.resolve(),a.new_package.resolve(),
                      a.vendor.resolve(),a.output.resolve(),a.scopes)
    else:
        result=run(*(getattr(a,n).resolve() for n in ("base","root","old_package","new_package","vendor","output")),a.scopes)
    raise SystemExit(0 if set(result["scopes"])==set(a.scopes) else 1)
