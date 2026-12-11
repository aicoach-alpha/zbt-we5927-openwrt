"""Offline module development lane. Does not issue acceptance or release approval."""
import argparse, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import adapter_modules as modules

# Only identical test sets on the same candidate and adapter may share a run.
CLIENT_POLICY = ("test_oem_client_policy_writes.ClientPolicyWrites.test_client_policy_mutations_and_receipts",)
FIREWALL_WRITES = ("test_oem_firewall_writes.FirewallWrites.test_firewall_writes_and_response_checks",)
WIFI_WRITES = ("test_oem_wifi_writes.WifiWrites.test_wifi_mutation_response_and_acl",)
TESTS = {
    ("read", "search_ctcode_and_channals"):(
        "test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels",),
    ("read", "get_openvpn_status"):(
        "test_oem_optional_reads.OptionalReads.test_openvpn",),
    ("read", "get_redirect_dnat"):(
        "test_oem_forward_inventory_scoped.ForwardInventory.test_forward_inventory",),
    ("read", "getWiFi2"): ("test_oem_network_reads.NetworkReads.test_wifi_config_reports_native_uplink_without_key",),
    ("read", "get_wifi_client"): ("test_oem_client_logs.ClientLogs.test_client_logs",),
    ("read", "get_arp"): ("test_oem_network_reads.NetworkReads.test_arp_lan_only",),
    ("read", "get_mptcp_info"): ("test_oem_network_reads.NetworkReads.test_mptcp_read_never_claims_aggregation",),
    ("read", "get_acl_rule"): ("test_oem_firewall_reads.FirewallReads.test_acl_and_ttl",),
    ("read", "get_ttl"): ("test_oem_firewall_reads.FirewallReads.test_acl_and_ttl",),
    ("read", "get_mac_blacklist"): ("test_oem_firewall_inventory.FirewallInventory.test_snapshot",),
    ("read", "get_dmz"): ("test_oem_native_reuse.NativeReuse.test_dmz_native_translation",),
    ("write", "set_wifi_client"): CLIENT_POLICY,
    ("write", "set_mac_blacklist"): CLIENT_POLICY,
    ("write", "set_acl_rule"): CLIENT_POLICY,
    ("write", "set_parents_ctrl_rule"): CLIENT_POLICY,
    ("write", "setWiFi2"): WIFI_WRITES,
    ("write", "set_wifi_power"): WIFI_WRITES,
    ("write", "set_wifi_guest"): ("test_oem_guest_pppoe_writes.GuestPppoeWrites.test_guest_and_pppoe_pending_receipt",),
    ("write", "set_dmz"): FIREWALL_WRITES,
    ("write", "set_redirect_dnat"): FIREWALL_WRITES,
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
    return row

def run_selected(candidate, output, groups, workers):
    batches = {}
    for name, ids in sorted(groups.items()):
        key = (name.split(".", 1)[0], tuple(ids))
        batches.setdefault(key, []).append(name)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [(names, pool.submit(run_group, candidate, output, names[0], ids))
                for (_, ids), names in batches.items()]
        rows = []
        for names, job in jobs:
            row = job.result()
            for name in names:
                if name != names[0]:
                    (output / (name + ".txt")).write_bytes((output / (names[0] + ".txt")).read_bytes())
                record = dict(row, group=name, log_group=names[0])
                (output / (name + ".json")).write_text(json.dumps(record, indent=2) + "\n")
                rows.append(record)
    return rows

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
    rows = run_selected(candidate, output, info["groups"], a.workers)
    result={"schema":"oem-adapter-development-result.v1","groups":rows,
            "all_selected_pass":bool(rows) and all(r["ok"] for r in rows),
            "full_regression_run":False,"acceptance_modified":False,"flash_allowed":False}
    (output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 0 if result["all_selected_pass"] else 1

if __name__=="__main__":raise SystemExit(main())
