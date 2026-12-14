"""Independent staging development lane. Never changes acceptance or release status."""
import argparse
import ast
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import adapter_development as adapter
import adapter_modules as modules
import development_checkpoints as checkpoints
import development_capacity as capacity
import stage_modules as stage
from exact_stage_receipt import BACKEND, PROOF, capture, matches_package, inventory

# A registered helper may be introduced at module level solely for a single
# stage section. This is a scheduling classification, not proof of isolation
# for any authoritative acceptance receipt.
HELPERS={"render_inventory":"client"}
STAGED_TESTS={
 "wifi-regulatory":("test_oem_wifi_regulatory_integration.RegulatoryIntegration.test_shared_source_contract",
                    "test_oem_wifi_regulatory_integration.RegulatoryIntegration.test_both_staged_wifi_views",
                    "test_oem_regulatory_cgi_native.RegulatoryNative.test_exact_gateway_and_regulatory_inventory",
                    "test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels"),
 "client":("test_oem_client_inventory_staged.ClientInventory.test_inventory_validation_and_lifecycle",),
 "disk":("test_oem_disk_view_staged.DiskView.test_exact_disk_read_validation",),
 "pppoe":("test_oem_pppoe_staged.PppoeView.test_action_confirmation_and_pending_receipts",
          "test_oem_pppoe_status_staged.PppoeStatusView.test_status_truth_and_lifecycle"),
}
# Staging lanes can also require native libubox and the native fixture lock.
NATIVE_STAGED_TESTS=frozenset(STAGED_TESTS["wifi-regulatory"][-2:])
# Additional native regression for the real PR35 forward-inventory change.
FRONTEND_OWNERS={"client-inventory-methods.js":"client","wifi-regulatory-method.js":"wifi-regulatory"}
EXTRA_READ={"get_redirect_dnat":("test_oem_forward_inventory_scoped.ForwardInventory.test_forward_inventory",)}

def local_helper_impact(before,after):
    initial=stage.impact(before,after)
    if "shared-prefix" not in initial["requires_shared_review"]:
        return initial
    a,b=stage.partition(before),stage.partition(after)
    before_ast=ast.parse(before);after_ast=ast.parse(after)
    original_names={n.name for n in before_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    stripped=after
    accepted=[]
    for node in after_ast.body:
        if not isinstance(node,ast.FunctionDef) or node.name not in HELPERS or node.name in original_names:
            continue
        owner=HELPERS[node.name]
        # Restrict helper definitions to plain one-argument functions without
        # decorators, defaults, annotations, or global/nonlocal writes.
        args=node.args
        if (node.decorator_list or node.returns or args.posonlyargs or len(args.args)!=1 or
                args.args[0].annotation or args.defaults or args.kwonlyargs or args.vararg or args.kwarg or
                any(isinstance(x,(ast.Global,ast.Nonlocal)) for x in ast.walk(node))):
            continue
        lines=after.splitlines(keepends=True)
        start=sum(map(len,lines[:node.lineno-1]));end=sum(map(len,lines[:node.end_lineno]))
        body=after[start:end]
        if a["shared-prefix"].find(body)>=0 or b["shared-prefix"].count(body)!=1:
            continue
        # Exactly one reference outside definition, and that reference must
        # belong to the registered stage section. No generic dynamic dispatch.
        refs=[x for x in ast.walk(after_ast) if isinstance(x,ast.Name) and x.id==node.name]
        if len(refs)!=1 or not isinstance(refs[0].ctx,ast.Load):
            continue
        ref=refs[0]
        calls=[x for x in ast.walk(after_ast) if isinstance(x,ast.Call) and x.func is ref]
        if len(calls)!=1 or len(calls[0].args)!=1 or calls[0].keywords:
            continue
        owner_start=sum(len(v) for k,v in b.items() if list(b).index(k)<list(b).index(owner))
        ref_start=sum(map(len,lines[:ref.lineno-1]))+ref.col_offset
        if not owner_start<=ref_start<owner_start+len(b[owner]):
            continue
        # The blank line immediately after a newly inserted helper belongs
        # to the inserted definition. All other shared bytes must match.
        if after[end:end+1]==b"\n":end+=1
        stripped=stripped.replace(after[start:end],b"",1)
        accepted.append(node.name)
    if not accepted:
        return initial
    adjusted=stage.impact(before,stripped)
    if adjusted["requires_shared_review"] or "shared-prefix" in adjusted["changed_modules"]:
        return initial
    if any(HELPERS[n] not in adjusted["changed_modules"] for n in accepted):
        return initial
    return dict(adjusted,local_helpers=accepted,development_classification_only=True)

def classify_regulatory_view_edit(base,candidate,old_package,new_package,staging):
    """Source-only edits are local only when both exact substitutions match.
    Preserve all other shared review decisions. This schedules tests, not PASS.
    """
    from frontend_scope_receipt import exact_substitution
    name="wifi-regulatory"
    rel="rebuild/oem-updated/frontend/wifi-regulatory-method.js"
    if name in staging["changed_modules"] or staging["requires_shared_review"]:
        return staging
    a,b=base/rel,candidate/rel
    if not a.is_file() or not b.is_file() or a.is_symlink() or b.is_symlink():
        return staging
    before,after=a.read_bytes(),b.read_bytes()
    if before==after:return staging
    assets=["files/www/assets/js/"+n for n in stage.ASSETS[name]]
    if not all(exact_substitution((old_package/p).read_bytes(),(new_package/p).read_bytes(),before,after) for p in assets):
        return staging
    return dict(staging,changed_modules=staging["changed_modules"]+[name],
                expected_changed_assets=sorted(set(staging["expected_changed_assets"])|set(assets)),
                actual_restage_required=True,source_only_component_edit=True)

def make_plan(base,candidate,old_package,new_package,vendor):
    # Both packages must match actual source and vendor identity. No stage
    # proof is manufactured from a predicted delta.
    old=capture(old_package,vendor,base)
    new=capture(new_package,vendor,candidate)
    if old!=json.loads((base/PROOF).read_text()):
        raise ValueError("baseline differs from accepted exact stage")
    if not matches_package(old_package,old) or not matches_package(new_package,new):
        raise ValueError("actual package mismatch")
    if set(old["files"])!=set(new["files"]):
        raise ValueError("stage inventory changed")
    if old["manifest_sha256"]!=new["manifest_sha256"]:
        raise ValueError("shared manifest changed")
    staging=local_helper_impact((base/stage.STAGER).read_bytes(),(candidate/stage.STAGER).read_bytes())
    staging=classify_regulatory_view_edit(base,candidate,old_package,new_package,staging)
    # Historical branches may predate stage modules; the exact raw source
    # is still captured. New module-aware candidates must assemble exactly.
    if (candidate/stage.MODULES).exists() and stage.assemble(candidate/stage.MODULES)!=(candidate/stage.STAGER).read_bytes():
        raise ValueError("candidate stager assembly mismatch")
    review=list(staging["requires_shared_review"])
    groups={};reports={}
    allowed=set(staging["expected_changed_assets"])
    for v in ("read","write"):
        result=modules.impact(adapter.verified(base,v),adapter.verified(candidate,v),v)
        reports[v]=result
        selected,unknown=adapter.selection(v,result)
        groups.update(selected);review.extend(unknown)
        if result["changed_modules"] or result["all_modules_require_review"]:
            allowed.add("files/usr/libexec/oem-updated/"+("read-only-adapter" if v=="read" else "write-adapter"))
        if v=="read":
            for n in result["changed_modules"]:
                extra=EXTRA_READ.get(n,())
                if extra and all((candidate/"scripts/tests"/(t.split(".")[0]+".py")).is_file() for t in extra):
                    groups["read."+n]=tuple(groups.get("read."+n,()))+extra
    # Native runtime and nonregistered backend/frontend source changes
    # require their own workstream, even if a package happens to be unchanged.
    for prefix in ("rebuild/veci-v2","source"):
        if (base/prefix).is_dir() and (candidate/prefix).is_dir():
            if inventory(base/prefix)!=inventory(candidate/prefix):
                review.append("separate native source review: "+prefix)
        elif (base/prefix).exists()!=(candidate/prefix).exists():
            review.append("native source inventory changed: "+prefix)
    for prefix in ("rebuild/oem-updated/backend","rebuild/oem-updated/frontend"):
        a,b=inventory(base/prefix),inventory(candidate/prefix)
        for rel in sorted(set(a)|set(b)):
            if a.get(rel)==b.get(rel):continue
            if prefix.endswith("/backend") and (rel in ("read-only-adapter.sh","write-adapter.sh")
                    or rel.startswith(("read-only-modules/","write-modules/"))):
                continue
            if prefix.endswith("/frontend") and FRONTEND_OWNERS.get(rel) in staging["changed_modules"]:
                continue
            review.append("unmapped source dependency: "+prefix+"/"+rel)
    delta={p for p,h in old["files"].items() if new["files"][p]!=h}
    unexpected=sorted(delta-allowed)
    if unexpected:review.append("unmapped actual staged output: "+", ".join(unexpected))
    if "client" in staging["changed_modules"]:
        asset="files/www/assets/js/chunk-2d0c8fa4.ea2af3a8.js"
        def policy(root):
            text=(root/asset).read_text()
            if text.count("operate:function(t)")!=1:
                raise ValueError("unexpected client policy anchor")
            a=text.index("operate:function(t)");b=text.index("},created:function",a)
            return text[a:b]
        if policy(old_package)!=policy(new_package):
            review.append("client policy handler changed: separate write review")
            unexpected.append(asset)
    # Keep runnable, verified independent adapter groups even when a
    # separate staging component needs review. Shared or unexpected stage
    # output must not schedule a staged test as an isolated success.
    if not staging["requires_shared_review"] and not unexpected:
        for name in staging["changed_modules"]:
            ids=STAGED_TESTS.get(name)
            if ids:groups["stage."+name]=ids
            else:review.append("unregistered staged test group: "+name)
    return {"schema":"oem-combined-development.v1","staging":staging,"adapters":reports,
            "actual_changed_assets":sorted(delta),"actual_stage_files":len(new["files"]),
            "groups":groups,"requires_review":review,"candidate_stage":new,"acceptance_modified":False,
            "release_gate_unchanged":True,"flash_allowed":False}

def input_identity(base,candidate,old_package,new_package,vendor,plan):
    # Bind every available candidate source byte, not just modified test
    # files, plus both actual package inventories and runner/tool identity.
    # A source archive avoids mutable worktree metadata and bytecode caches.
    candidate_files=inventory(candidate)
    if any(n.startswith(".git/") or "__pycache__" in Path(n).parts for n in candidate_files):
        raise ValueError("use an isolated source archive without bytecode caches")
    runner=Path(__file__).resolve().parent
    return {"schema":"oem-combined-development-checkpoint.v1",
            "candidate":str(candidate),"candidate_sha256":checkpoints.canonical(candidate_files),
            "baseline_stage":capture(old_package,vendor,base),
            "candidate_stage":capture(new_package,vendor,candidate),
            "package_paths":[str(old_package),str(new_package)],
            "runner":{n:adapter.digest(runner/n) for n in (
                "staged_development.py","adapter_development.py","adapter_modules.py",
                "stage_modules.py","exact_stage_receipt.py","development_checkpoints.py","development_capacity.py")},
            "environment":checkpoints.environment(),"plan_sha256":checkpoints.canonical(plan),
            "development_only":True}

def passed_log(log,test):
    actual=re.findall(r"^(test_\w+) \(([^)]+)\) \.\.\. ok$",log,re.M)
    names=[c if c.endswith("."+m) else c+"."+m for m,c in actual]
    return names==[test] and "\nOK\n" in log and "skipped" not in log and "FAILED" not in log and "DEVELOPMENT_GROUP_TIMEOUT" not in log

def recover(previous,identity,ids):
    if json.loads((previous/"checkpoint.json").read_text())!=identity:
        raise ValueError("combined development input changed; new run required")
    key=checkpoints.canonical(identity);reused={}
    for test in ids:
        try:
            rp=previous/(test+".json");lp=previous/(test+".txt")
            if rp.is_symlink() or lp.is_symlink():continue
            row=json.loads(rp.read_text());log=lp.read_text()
            if (row["test"]==test and row["ok"] is True and row["exit_code"]==0
                    and row["checkpoint_identity_sha256"]==key
                    and adapter.digest(lp)==row["log_sha256"] and passed_log(log,test)):
                reused[test]=row
        except (OSError,ValueError,KeyError,TypeError):continue
    return reused

def execute(candidate,package,output,plan,workers=1,identity=None,previous=None,verify=None):
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(package))
    env["PYTHONPATH"]=os.pathsep.join((str(candidate/"scripts/tests"),str(candidate/"rebuild/oem-updated"),env.get("PYTHONPATH","")))
    native_ids={t for n,group in plan["groups"].items() if n.startswith(("read.","write.")) for t in group}
    native_ids.update(t for group in plan["groups"].values() for t in group if t in NATIVE_STAGED_TESTS)
    # A development proof is not an acceptance receipt. Pass the actual
    # captured candidate package inventory to the isolated test lane.
    if "candidate_stage" in plan:
        proof=plan["candidate_stage"]
        if not matches_package(package,proof):raise ValueError("candidate package drift before execution")
        proof_path=output/"candidate-stage.json"
        proof_path.write_text(json.dumps(proof,indent=2)+"\n")
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(proof_path.resolve())
    ids=sorted({t for group in plan["groups"].values() for t in group},
               key=lambda t:(t in native_ids,t))
    scheduling=capacity.capacity(workers)
    reused=recover(previous,identity,ids) if previous else {}
    key=checkpoints.canonical(identity) if identity else None
    def run(test):
        if test in reused:
            row=reused[test]
            (output/(test+".txt")).write_bytes((previous/(test+".txt")).read_bytes())
            (output/(test+".json")).write_text(json.dumps(row,indent=2)+"\n")
            return row
        path=candidate/"scripts/tests"/(test.split(".")[0]+".py")
        if not path.is_file():return {"test":test,"ok":False,"reason":"missing test"}
        started=time.monotonic()
        rc,log=adapter.bounded_test([sys.executable,"-m","unittest","-v",test],candidate,env,native=test in native_ids)
        (output/(test+".txt")).write_text(log)
        row={"test":test,"ok":rc==0 and passed_log(log,test),
                "exit_code":rc,"execution_status":"resource_deferred" if rc==-3 else "resource_busy" if rc==-2 else "executed",
                "seconds":round(time.monotonic()-started,3),
                "log_sha256":adapter.digest(output/(test+".txt"))}
        if key:
            if verify() != identity:raise ValueError("combined inputs drifted during test")
            row["checkpoint_identity_sha256"]=key
        (output/(test+".json")).write_text(json.dumps(row,indent=2)+"\n")
        return row
    with ThreadPoolExecutor(max_workers=scheduling["effective_workers"]) as pool:
        rows=list(pool.map(run,ids))
    if "candidate_stage" in plan and not matches_package(package,plan["candidate_stage"]):
        raise ValueError("candidate package drift during execution")
    by_test={r["test"]:r for r in rows}
    groups={n:all(by_test[t]["ok"] for t in tests) for n,tests in plan["groups"].items()}
    return {"groups":groups,"tests":rows,"requires_review":plan["requires_review"],"scheduling":scheduling,
            "reused_tests":sorted(reused),"executed_tests":sorted(set(ids)-set(reused)),
            "all_selected_pass":bool(groups) and all(groups.values()),
            "release_gate_unchanged":True,"acceptance_modified":False,"flash_allowed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("base","candidate","old_package","new_package","vendor","output"):
        p.add_argument(name,type=Path)
    p.add_argument("--run",action="store_true")
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    p.add_argument("--checkpoint",action="store_true")
    p.add_argument("--resume",type=Path)
    a=p.parse_args()
    base,candidate,old,new,vendor,out=(getattr(a,n).resolve() for n in ("base","candidate","old_package","new_package","vendor","output"))
    plan=make_plan(base,candidate,old,new,vendor)
    out.mkdir(parents=True,exist_ok=False)
    (out/"plan.json").write_text(json.dumps(plan,indent=2)+"\n")
    if not a.run:
        print(json.dumps(plan,indent=2));return 2 if plan["requires_review"] else 0
    identity=None
    def verify():return input_identity(base,candidate,old,new,vendor,plan)
    if a.checkpoint or a.resume:
        identity=verify()
        (out/"checkpoint.json").write_text(json.dumps(identity,indent=2)+"\n")
    result=execute(candidate,new,out,plan,a.workers,identity,a.resume,verify)
    if identity is not None and verify()!=identity:
        raise ValueError("combined inputs drifted")
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    if not result["all_selected_pass"]:return 1
    return 2 if result["requires_review"] else 0

if __name__=="__main__":raise SystemExit(main())
