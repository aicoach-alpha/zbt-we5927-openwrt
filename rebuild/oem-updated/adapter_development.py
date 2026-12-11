"""Offline module development lane. Does not issue acceptance or release approval."""
import argparse, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import adapter_modules as modules

# Initial explicit coverage; unknown changed modules require review.
TESTS = {
    ("read", "search_ctcode_and_channals"):(
        "test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels",),
    ("read", "get_openvpn_status"):(
        "test_oem_optional_reads.OptionalReads.test_openvpn",),
    ("read", "get_redirect_dnat"):(
        "test_oem_forward_inventory_scoped.ForwardInventory.test_forward_inventory",),
}

def verified(root, variant):
    adapter, layout = ((modules.ADAPTER,modules.MODULES) if variant=="read"
                       else (modules.WRITE_ADAPTER,modules.WRITE_MODULES))
    actual=(root/adapter).read_bytes()
    if modules.assemble(root/layout,variant)!=actual:
        raise ValueError("generated adapter differs from module source: "+variant)
    return actual

def selection(variant, report):
    if report["all_modules_require_review"]:
        return {},["shared helper or dispatch layout changed: "+variant]
    selected={};unknown=[]
    for name in report["changed_modules"]:
        ids=TESTS.get((variant,name))
        if ids: selected[variant+"."+name]=ids
        else:unknown.append("unregistered module: "+variant+"."+name)
    return selected,unknown

def plan(base, candidate):
    groups={}; review=[]; reports={}
    for v in ("read","write"):
        result=modules.impact(verified(base,v),verified(candidate,v),v)
        reports[v]=result
        selected,unknown=selection(v,result)
        groups.update(selected);review.extend(unknown)
    return {"schema":"oem-adapter-development-plan.v1","adapters":reports,
            "groups":groups,"requires_review":review,
            "other_repository_changes_require_separate_review":True,
            "release_gate_unchanged":True,"flash_allowed":False}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run_group(candidate, output, name, ids):
    for test in ids:
        file=candidate/"scripts/tests"/(test.split(".")[0]+".py")
        if not file.is_file():raise ValueError("missing declared test: "+test)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"]=os.pathsep.join((str(candidate/"scripts/tests"),str(candidate/"rebuild/oem-updated"),env.get("PYTHONPATH","")))
    started=time.monotonic()
    try:
        run=subprocess.run([sys.executable,"-m","unittest","-v",*ids],
            cwd=candidate,env=env,capture_output=True,text=True,timeout=180)
        log=run.stderr+run.stdout;rc=run.returncode
    except subprocess.TimeoutExpired as e:
        def as_text(x):return x.decode(errors="replace") if isinstance(x,bytes) else (x or "")
        log=as_text(e.stderr)+as_text(e.stdout)+"\nDEVELOPMENT_GROUP_TIMEOUT\n";rc=-1
    path=output/(name+".txt");path.write_text(log)
    actual=re.findall(r"^(test_\w+) \(([^)]+)\) \.\.\. ok$",log,re.M)
    actual_ids=[cls if cls.endswith("."+method) else cls+"."+method for method,cls in actual]
    row={"group":name,"test_ids":list(ids),"passed":len(actual),
         "ok":rc==0 and actual_ids==list(ids) and "\nOK\n" in log and "skipped" not in log,
         "seconds":round(time.monotonic()-started,3),"log_sha256":digest(path),
         "test_source_sha256":{t:digest(candidate/"scripts/tests"/(t.split(".")[0]+".py")) for t in ids},
         "adapter_sha256":digest(candidate/(modules.ADAPTER if name.startswith("read.") else modules.WRITE_ADAPTER))}
    (output/(name+".json")).write_text(json.dumps(row,indent=2)+"\n")
    return row

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--run",action="store_true",help="execute mapped offline test groups")
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    a=p.parse_args()
    base=a.baseline.resolve();candidate=a.candidate.resolve();output=a.output.resolve()
    info=plan(base,candidate)
    output.mkdir(parents=True,exist_ok=False)
    (output/"plan.json").write_text(json.dumps(info,indent=2)+"\n")
    if not a.run:
        print(json.dumps({"groups":info["groups"],"requires_review":info["requires_review"],"flash_allowed":False},indent=2));return 0
    if info["requires_review"]:
        print(json.dumps(info["requires_review"]));return 2
    if not info["groups"]:
        print("No adapter changes; no adapter tests selected.");return 0
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures=[pool.submit(run_group,candidate,output,name,ids) for name,ids in sorted(info["groups"].items())]
        rows=[f.result() for f in futures]
    result={"schema":"oem-adapter-development-result.v1","groups":rows,
            "all_selected_pass":bool(rows) and all(r["ok"] for r in rows),
            "full_regression_run":False,"acceptance_modified":False,"flash_allowed":False}
    (output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 0 if result["all_selected_pass"] else 1

if __name__=="__main__":raise SystemExit(main())
