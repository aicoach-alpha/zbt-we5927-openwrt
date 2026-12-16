"""Verified forward-only staged transition. No hardware or release grant."""
import json,hashlib
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
from stage_modules import STAGER,MODULES,assemble,partition
BASE="docs/oem-source-acceptance/policy-write-component-20261215/"
RECEIPT=BASE+"receipt.json"
RECEIPT_SHA="9b97b46554b15f4bff27d6804088574999f1232fe47eca648e8776ba5baeb5ec"
SCHEMA="oem-policy-write-source-review.v1"
OPS=frozenset(("set_acl_rule","set_acl_status","set_parents_ctrl_rule","set_parents_ctrl_status","set_mac_blacklist","set_wifi_client","set_dmz","set_redirect_dnat"))
ASSETS=frozenset(("development-manifest.json","files/www/assets/js/chunk-2d0e1dcc.1a57598e.js","files/www/assets/js/chunk-34050672.a73844bb.js"))
IDS=["test_oem_policy_write_exact.PolicyWriteExact.test_"+x for x in ("owned_acl_and_schedule_crud","mac_list_and_client_preserve_other_entries","dmz_and_dnat_owned_rules","gateway_and_provider_denials")]+["test_oem_forwarding_write_view.ForwardingWriteView.test_source_controls","test_oem_forwarding_write_view.ForwardingWriteView.test_exact_webpack_controls"]
MARKERS=("EXACT_ACL_PARENT_WRITES=4/4; NATIVE_UCI_ROLLBACK=PASS; PACKET_ENFORCEMENT_NOT_VERIFIED","EXACT_MAC_CLIENT_WRITES=2/2; OTHER_MACS_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS","EXACT_DMZ_DNAT_WRITES=2/2; FOREIGN_RULE_AND_WAN_POLICY_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS","EXACT_POLICY_WRITE_DENIALS=PASS; NO_LIVE_ROUTER=YES")
def read(root,p):return json.loads(safe_file(root,p).read_text())
def historical(root,proof=None):
    try:
        root=Path(root)
        current=read(root,PROOF)
        if proof is not None and proof!=current:return None
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return None
        r=read(root,RECEIPT);old=read(root,BASE+"baseline-exact-stage.json");new=read(root,BASE+"candidate-exact-stage.json")
        if current!=new:
            from maintenance_stage_transition import predecessor
            if predecessor(root,current)!=new:return None
        if r["schema"]!="oem-policy-write-component-evidence.v1" or set(r["operations"])!=OPS or set(r["changed_assets"])!=ASSETS:return None
        if r["flash_allowed"] is not False or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["packet_enforcement"]!="not_verified":return None
        if any(sha(safe_file(root,n))!=h for n,h in r["source_sha256"].items() if n!=PROOF):return None
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return None
        if r["source_sha256"][PROOF]!=sha(safe_file(root,BASE+"baseline-exact-stage.json")):return None
        if set(new["files"])!=set(old["files"]) or len(new["files"])!=109:return None
        if {n for n,h in old["files"].items() if new["files"][n]!=h}!=ASSETS:return None
        if {k:v for k,v in old.items() if k not in ("files","source_stage_sha256","manifest_sha256")}!={k:v for k,v in new.items() if k not in ("files","source_stage_sha256","manifest_sha256")}:return None
        if old["manifest_sha256"]!="c1d23c533a2b90dcf6cee619247a896748031112fb09a23cfe47bac28b8184c3" or new["manifest_sha256"]!="2a399b92993ebc5976078a94b4aa7cd88bf053adaac391267e16d7cc913a1f09":return None
        if not valid(new,sha(safe_file(root,str(STAGER))),REFERENCE,set(BACKEND)|ASSETS):return None
        if any(new["files"][n]!=sha(safe_file(root,p)) for n,p in BACKEND.items()):return None
        before=safe_file(root,BASE+"prior-stager.txt").read_bytes();after=safe_file(root,str(STAGER)).read_bytes()
        if hashlib.sha256(before).hexdigest()!=old["source_stage_sha256"] or assemble(root/MODULES)!=after:return None
        a,b=partition(before),partition(after)
        if set(a)!=set(b) or {n for n in a if a[n]!=b[n]}!={"retired-mesh"} or not b["retired-mesh"].startswith(a["retired-mesh"]):return None
        if a["retired-mesh"]!=safe_file(root,BASE+"prior-retired-mesh.txt").read_bytes():return None
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return None
        if not any(j["name"]=="policy-write" and j["conclusion"]=="success" and any(s["name"]=="Verify exact staged policy writes and rollback" and s["conclusion"]=="success" for s in j["steps"]) for j in ci["jobs"]):return None
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if rep["source"]!=r["source"] or rep["component"]!="policy-write" or rep["stage"]!=new or rep["passed"] is not True or rep["exit_code"]!=0 or rep["flash_allowed"] is not False or rep["ids"]!=IDS or parse_log(raw)!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"]:return None
        if not all(x in raw.splitlines() for x in MARKERS) or raw.count("FORWARDING_WRITE_VIEW=PASS; STALE_INVENTORY_DENIED=PASS; READBACK_REQUIRED=PASS; NO_PACKET_ENFORCEMENT_CLAIM")!=3:return None
        return old,{str(STAGER):before,PROOF:safe_file(root,BASE+"baseline-exact-stage.json").read_bytes(),str(MODULES/"retired-mesh.part"):a["retired-mesh"]}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return None
def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    return historical(Path(root or Path(__file__).resolve().parents[2])) is not None
