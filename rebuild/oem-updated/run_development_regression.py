"""Run narrowly mapped offline development tests; never grant acceptance.

Unmapped changes require explicit additional review. Shared backend changes
are not eligible for this UI-only quick path. The final release gate is
unchanged and must independently validate the complete candidate.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from regression_impact import ROOT, plan

FIREWALL_VIEWS=frozenset("files/www/assets/js/"+x for x in (
    "chunk-11ebab60.63b29ac3.js","chunk-d5178aea.a4005ff5.js","chunk-3f852184.f3bb6d12.js"))
GROUPS={
    "policy_ui_gateway":(
        "test_oem_policy_inventory_view.PolicyInventoryView.test_all_five_read_contracts_and_lifecycle",
        "test_oem_policy_inventory_gateway.PolicyGateway.test_read_only_policy_routes"),
    "acl_native":("test_oem_policy_read_scoped.ACLInventory.test_acl_read",),
    "parent_native":("test_oem_policy_read_scoped.ParentInventory.test_parent_read",),
    "mac_native":("test_oem_policy_read_scoped.MACInventory.test_mac_read",),
}

def select(changed):
    files=set(changed)-{"development-manifest.json"}
    if files and files<=FIREWALL_VIEWS:
        return GROUPS
    raise ValueError("unmapped changes; targeted coverage must be reviewed")

def run_group(name, tests, stage, output):
    env=dict(os.environ,VECI_TEST_OEM_STAGED=str(stage),PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"]=os.pathsep.join((str(ROOT/"scripts/tests"),str(ROOT/"rebuild/oem-updated"),env.get("PYTHONPATH","")))
    started=time.monotonic()
    try:
        r=subprocess.run([sys.executable,"-m","unittest","-v",*tests],cwd=ROOT,
                         env=env,capture_output=True,text=True,timeout=180)
        log=r.stderr+r.stdout
        rc=r.returncode
    except subprocess.TimeoutExpired as exc:
        def as_text(v):
            return v.decode(errors="replace") if isinstance(v,bytes) else (v or "")
        log=as_text(exc.stderr)+as_text(exc.stdout)+"\nDEVELOPMENT_GROUP_TIMEOUT\n"
        rc=-1
    p=output/(name+".txt");p.write_text(log)
    passed=re.findall(r"^test_\w+ \([^)]+\) \.\.\. ok$",log,re.M)
    result={"group":name,"tests":list(tests),"passed":len(passed),
            "ok":rc==0 and len(passed)==len(tests) and "\nOK\n" in log and "skipped" not in log,
            "duration_sec":round(time.monotonic()-started,3),
            "log_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    (output/(name+".json")).write_text(json.dumps(result,indent=2)+"\n")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_package",type=Path);p.add_argument("new_package",type=Path)
    p.add_argument("vendor",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    impact=plan(ROOT,a.old_package,a.new_package,a.vendor)
    groups=select(impact["changed_files"])
    if any(row["status"] in ("retest_source_or_evidence_changed","retest_staged_dependency_changed") for row in impact["receipts"]):
        raise ValueError("existing dependency changed; explicit additional development coverage required")
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/"impact.json").write_text(json.dumps(impact,indent=2)+"\n")
    # Deliberately bounded to two independent offline workers.
    def native_groups():
        return [run_group(n,t,a.new_package,a.output) for n,t in groups.items() if n!="policy_ui_gateway"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        ui=pool.submit(run_group,"policy_ui_gateway",groups["policy_ui_gateway"],a.new_package,a.output)
        native=pool.submit(native_groups)
        results=[ui.result(),*native.result()]
    report={"schema":"oem-targeted-development-run.v1","changed_files":impact["changed_files"],
        "groups":results,"all_selected_pass":all(x["ok"] for x in results),
        "full_regression_run":False,"acceptance_modified":False,"release_authorized":False,"flash_allowed":False}
    (a.output/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if report["all_selected_pass"] else 1
if __name__=="__main__":raise SystemExit(main())
