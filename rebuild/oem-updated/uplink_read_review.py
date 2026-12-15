"""Exact source-only STA inventory and dashboard observation, never RF acceptance."""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
BASE="docs/oem-source-acceptance/uplink-read-integration-20261215/"
RECEIPT=BASE+"receipt.json"
SCHEMA="oem-uplink-read-source-review.v1"
OPS=frozenset(("get_wifi_apclient_config","get_wifi_apclient_status"))
IDS=["test_oem_uplink_read_exact.UplinkReadExact.test_native_gateway_and_dashboard_inventory"]
ASSET="files/www/assets/js/home.5db31f8c.js"
HOME="files/usr/libexec/oem-updated/home-adapter"
RECEIPT_SHA="b04ee8a0b5bdc487960930a3b40ecf7a5f02ef396b8217d16fdf69fec760f559"
def read(root,p):return json.loads(safe_file(root,p).read_text())
def _verified(root,proof,proof_path=PROOF):
    try:
        root=Path(root)
        from legacy_read_review import historical
        ctx=historical(root);old_inputs=ctx[1] if ctx is not None else {}
        import hashlib
        def pinned(n):return hashlib.sha256(old_inputs[n]).hexdigest() if n in old_inputs else sha(safe_file(root,n))
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return False
        r=read(root,RECEIPT)
        if (r["schema"]!="oem-uplink-read-evidence.v1" or set(r["operations"])!=OPS
            or r["flash_allowed"] is not False or r["hardware_uat"]!="not_run"
            or r["browser_uat"]!="not_run" or r["legacy_form_parity"]!="not_verified"):return False
        if any((sha(safe_file(root,proof_path)) if n==PROOF else pinned(n))!=h for n,h in r["source_sha256"].items()):return False
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return False
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if (ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success"):return False
        jobs=[j for j in ci["jobs"] if j["name"]=="uplink-read" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged uplink read and dashboard" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return False
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if (rep["source"]!=r["source"] or rep["component"]!="uplink-read" or rep["stage"]!=proof
            or rep["exit_code"]!=0 or rep["passed"] is not True or rep["flash_allowed"] is not False
            or rep["ids"]!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"] or parse_log(raw)!=IDS
            or "EXACT_UPLINK_DASHBOARD_MAPPING=PASS; STALE_OBSERVATION_CLEARED=PASS" not in raw.splitlines()
            or "EXACT_UPLINK_READ=PASS; NATIVE_JSON=PASS; CREDENTIAL_REDACTED=PASS; NO_LIVE_ROUTER=YES" not in raw.splitlines()):return False
        if proof!=read(root,proof_path) or len(proof["files"])!=109 or not valid(proof,r["source_sha256"]["rebuild/oem-updated/stage_variant.py"],REFERENCE,set(BACKEND)|{ASSET,HOME}):return False
        return all(proof["files"][n]==pinned(p) for n,p in (BACKEND|{HOME:"rebuild/oem-updated/backend/home-adapter.sh"}).items())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
def verified(root,proof):
    if _verified(root,proof):return True
    from openvpn_observation_review import prior_proof,BASE as VPN_BASE
    prior=prior_proof(root,proof)
    return prior is not None and _verified(root,prior,VPN_BASE+"baseline-exact-stage.json")

def review_valid(op,row,reference,root=None):
    if (op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA
        or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations")):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return verified(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return False
