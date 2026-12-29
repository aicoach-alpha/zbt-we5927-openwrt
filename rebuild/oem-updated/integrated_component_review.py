"""Exact new native component evidence; retains all earlier source reviews.

This validator is limited to the verified integrated source snapshot. It
does not alter the historical receipt validators or release acceptance.
"""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
DIR="docs/oem-source-acceptance/integrated-components-20261229-release54/"
BINDING=DIR+"binding.json"
PIN="4ea04c43a1a8750d265404f5444d5c0368e24f8d9925c64c82f1d15f226e3fd8"
GROUPS={"radio":("client_inventory","wifi_regulatory","wifi_observation","uplink_read"),
        "policy":("policy_read","policy_write","wifi_write"),
        "legacy":("openvpn_observation","legacy_read","legacy_write")}
def verified(root,stage):
    try:
        root=Path(root)
        def read(n):return json.loads(safe_file(root,n).read_text())
        if sha(safe_file(root,BINDING))!=PIN:return {}
        b=read(BINDING)
        if b["schema"]!="oem-integrated-components-source.v1" or b["reference_sha256"]!=REFERENCE or b["flash_allowed"] is not False or b["hardware_uat"]!="not_run" or b["browser_uat"]!="not_run":return {}
        if any(sha(safe_file(root,n))!=h for n,h in b["source_sha256"].items()):return {}
        if any(sha(safe_file(root,DIR+n))!=h for n,h in b["evidence_sha256"].items()):return {}
        from stage_modules import MODULES, STAGER, assemble
        if assemble(root / MODULES) != safe_file(root, STAGER).read_bytes():
            return {}
        if stage!=read(PROOF) or len(stage["files"])!=111 or not valid(stage,b["source_sha256"]["rebuild/oem-updated/stage_variant.py"],REFERENCE,BACKEND):return {}
        if any(stage["files"][n]!=sha(safe_file(root,p)) for n,p in BACKEND.items()):return {}
        c=read(DIR+"ci.json")
        if c["databaseId"]!=52431546876 or c["headSha"]!=b["commit"] or c["status"]!="completed" or c["conclusion"]!="success":return {}
        jobs={j["name"]:j for j in c["jobs"]}
        if set(jobs)!={f"component ({lane})" for lane in GROUPS} or len(jobs)!=len(c["jobs"]):return {}
        ops={};count=0
        if set(b["components"])!={name for names in GROUPS.values() for name in names}:return {}
        for lane,names in GROUPS.items():
            job=jobs[f"component ({lane})"]
            if job["status"]!="completed" or job["conclusion"]!="success" or not any(s["name"]=="Verify current exact component contracts" and s["conclusion"]=="success" for s in job["steps"]):return {}
            r=read(DIR+lane+"/report.json")
            if r["schema"]!="oem-integrated-component-source.v1" or r["source"]["commit"]!=b["commit"] or r["source"]["tree"]!=b["tree"] or r["stage"]!=stage or r["lane"]!=lane or r["flash_allowed"] is not False or r["hardware_uat"]!="not_run" or set(r["components"])!=set(names):return {}
            for name in names:
                v=r["components"][name];spec=b["components"][name]
                path=safe_file(root,DIR+lane+"/"+name+".txt")
                if spec["lane"]!=lane or v["passed"] is not True or v["exit_code"]!=0 or v["ids"]!=spec["ids"] or parse_log(path.read_text())!=v["ids"] or sha(path)!=v["log_sha256"] or v["log_sha256"]!=spec["log_sha256"]:return {}
                if set(spec["operations"])!=set(spec["prior_registry"]) or set(ops)&set(spec["operations"]):return {}
                if spec["prior_receipt"] not in b["source_sha256"]:return {}
                ops.update(spec["prior_registry"]);count+=len(v["ids"])
        if len(ops)!=36 or count!=40:return {}
        return ops
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return {}

# Each gate invocation evaluates only its actual known operation rows.
# No persistent cache: evidence changes must take effect immediately.
def review_valid(op,row,reference,root=None):
    if reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("limitations") or not row.get("release_limitations"):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:
        if sha(safe_file(root,BINDING))!=PIN:return False
        b=json.loads(safe_file(root,BINDING).read_text())
        if not any(op in x["operations"] for x in b["components"].values()):return False
        return verified(root,json.loads(safe_file(root,PROOF).read_text())).get(op)==row
    except (OSError,ValueError,KeyError,TypeError):return False
