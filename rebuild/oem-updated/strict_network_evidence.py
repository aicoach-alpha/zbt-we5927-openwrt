"""Fresh native CI evidence for strict network scopes, never live or release approval."""
import json,re
from pathlib import Path
from development_checkpoints import canonical,sha
from exact_stage_receipt import PROOF,REFERENCE
from passive_stage_replay import parse_log

PP="docs/oem-source-acceptance/pppoe-20261210/"
WAN="docs/oem-source-acceptance/wan-write-20261210/"
PP_IDS=(
 "test_oem_discovery_writes.DiscoveryWrites.test_discovery_receipts",
 "test_oem_guest_pppoe_writes.GuestPppoeWrites.test_guest_and_pppoe_pending_receipt",
 "test_oem_network_reads.NetworkReads.test_guest_and_pppoe_read_state",
 "test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_existing_wan_lan_rpc_native_uci_and_preserves_lte_ipv6",
 "test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_native_ui_rpc_acl_and_installation")
WAN_IDS=("test_oem_interface_writes.InterfaceWrites.test_lan_preserves_pppoe_and_wan_replacement",*PP_IDS[-2:])
SPECS={
 "pppoe-action":(PP+"pppoe-native-ci.txt",PP_IDS),
 "pppoe-discovery":(PP+"pppoe-native-ci.txt",PP_IDS),
 "wan-write":(WAN+"ci-wan-excerpt.txt",WAN_IDS),
}
# Historical metadata remains immutable. Each old excerpt is replaced in the
# execution plan by a fresh native test batch with precisely the same IDs.
HISTORICAL={
 PP+"ci-run.json":"1da8e9f927f8c81845dd3ec014c73ae577f9aee230057f9e5a7b6be96fcf0757",
 PP+"pppoe-native-ci.json":"5e5233995141cc96b083671c3567130b6dfbc22f85ca269fdd6889fe30f3348c",
 PP+"pppoe-native-ci.txt":"a3b7c5a5417956e26f2cde0371337c62b728afe57a9dacccdba0f1ba5b9c5b6b",
 WAN+"run.json":"5f3f8e1b22081cdcecebf7f10ffcbfbe1826f03da0ef85659d6b3f4cfd6d1e21",
 WAN+"ci-wan-excerpt.txt":"94753c6f8664614e5ab21d2331b5f48a7c85693f7c0750f1487cc728ec8e60eb",
}
def historical_ids(scope,rel,digest):
    if scope not in SPECS or rel not in HISTORICAL:return None
    excerpt,ids=SPECS[scope]
    directory=excerpt.rsplit("/",1)[0]+"/"
    if not rel.startswith(directory) or HISTORICAL[rel]!=digest:
        raise ValueError("historical native CI evidence changed: "+rel)
    return list(ids) if rel==excerpt else []

def safe(root,rel):
    p=root/rel
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("invalid evidence path")
    return p

def evidence_path(scope):
    if scope not in SPECS:raise ValueError("unregistered strict network scope")
    return "docs/oem-source-acceptance/strict-network-ci/"+scope+".json"

def native_job_valid(run,scope,shard=None):
    # Retain the historical single-job path. The new workflow partitions all
    # registered scopes and strict network always belongs to shard 4.
    if shard is None:
        name="passive-renewal"
        step="Revalidate only pending registered passive scope batches"
    else:
        if type(shard) is not int or shard!=4 or scope not in SPECS:return False
        if run.get("workflowName")!="OEM maintenance sharded receipt renewal":return False
        expected = [f"maintenance ({i})" for i in range(6)]
        if run.get("databaseId") == 52312885829:
            if run.get("headSha") != "a00fc21c4f6ceca5844a0a8aedf8041f39bb0f3b":return False
            expected = ["maintenance (4)"]
        if sorted(j["name"] for j in run["jobs"]) != expected:return False
        if not all(j["status"]=="completed" and j["conclusion"]=="success" for j in run["jobs"]):return False
        name="maintenance (4)"
        step="Renew only exact registered scopes in this shard"
    jobs=[j for j in run["jobs"] if j["name"]==name and j["status"]=="completed" and j["conclusion"]=="success"]
    return len(jobs)==1 and any(s["name"]==step and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"])

def valid(root,receipt,scope):
    """The original gate still checks operation inventory, exact stage and UI.
    This verifies a new, exact native CI batch in place of the immutable old CI
    run binding. Missing or altered new evidence must never fall back.
    """
    try:
        root=Path(root);excerpt,expected=SPECS[scope];rel=evidence_path(scope)
        pointer=receipt["native_ci_review"]
        if set(pointer)!={"path","sha256"} or pointer["path"]!=rel:return False
        path=safe(root,rel)
        if sha(path)!=pointer["sha256"]:return False
        e=json.loads(path.read_text())
        if (e["schema"]!="oem-strict-network-ci.v1" or e["scope"]!=scope
            or e["flash_allowed"] is not False or e["hardware_uat"]!="not_run"
            or e["source_sha256"]!=receipt["source_sha256"]
            or any(sha(safe(root,p))!=h for p,h in e["source_sha256"].items())):return False
        # Pin the historic CI evidence too, rather than rewriting its metadata.
        if any(h!=HISTORICAL[p] or sha(safe(root,p))!=h for p,h in receipt["logs"].items() if p in HISTORICAL):return False
        proof=json.loads(safe(root,PROOF).read_text())
        source=e["source"];run=e["run"];meta=e["checkpoint"];identity=meta["identity"];raw=e["raw"]
        if (not re.fullmatch("[0-9a-f]{40}",source["commit"])
            or not re.fullmatch("[0-9a-f]{40}",source["tree"])
            or source["commit"]!=receipt["source_base_commit"]
            or run["headSha"]!=source["commit"] or run["status"]!="completed"
            or run["conclusion"]!="success" or not isinstance(run["databaseId"],int)
            or run["databaseId"]<=0):return False
        if not native_job_valid(run,scope,e.get("shard")):return False
        import hashlib
        if (identity["schema"]!="oem-passive-renewal-checkpoint.v1"
            or identity["source"]!=source or identity["stage"]!=proof
            or identity["mode"]!="native" or identity["flash_allowed"] is not False
            or identity["ids"]!=list(expected) or meta["ids"]!=list(expected)
            or meta["exit_code"]!=0 or e["key"]!=canonical(identity)
            or not re.fullmatch("[0-9a-f]{64}",identity["runner"])
            or meta["log_sha256"]!=hashlib.sha256(raw.encode()).hexdigest()
            or parse_log(raw)!=list(expected)):return False
        return e["attempt"]=={"exit_code":0,"ids":list(expected),"identity":identity}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
