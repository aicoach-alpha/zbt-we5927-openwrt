"""Exact three-asset source-only OpenVPN observation transition."""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
BASE="docs/oem-source-acceptance/openvpn-observation-integration-20261215/"
RECEIPT=BASE+"receipt.json"
RECEIPT_SHA="9d481c2e2451b6a9c3e614103235666b4d6edd56af60bf47b0fe243abcab290e"
BASELINE_SHA="0088549e523524ea071b3dc099b1eb2802988dfb51edddbae012b3485fa702ae"
SCHEMA="oem-openvpn-observation-source-review.v1"
OP="get_openvpn_status"
ASSETS=frozenset("files/www/assets/js/"+x for x in ("chunk-2d20f743.9c6cf458.js","chunk-2d224d12.c4bda38e.js","chunk-2d225296.9ea3b9f6.js"))
IDS=["test_oem_openvpn_observation_exact.OpenVPNObservationExact.test_authenticated_native_process_observation","test_oem_openvpn_observation_exact.OpenVPNObservationExact.test_actual_staged_openvpn_view","test_oem_optional_view.OptionalView.test_native_contract_and_no_legacy_write","test_oem_optional_view.OptionalView.test_staged_optional_views_and_native_targets"]
def read(root,n):return json.loads(safe_file(root,n).read_text())
def prior_proof(root,proof):
    try:
        root=Path(root)
        from legacy_read_review import historical
        ctx=historical(root)
        if ctx is not None and proof==read(root,PROOF):proof=ctx[0]
        old_inputs=ctx[1] if ctx is not None else {}
        import hashlib
        def pinned(n):return hashlib.sha256(old_inputs[n]).hexdigest() if n in old_inputs else sha(safe_file(root,n))
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return None
        r=read(root,RECEIPT);old=read(root,BASE+"baseline-exact-stage.json")
        if sha(safe_file(root,BASE+"baseline-exact-stage.json"))!=BASELINE_SHA:return None
        if (r["schema"]!="oem-openvpn-observation-evidence.v1" or r["operation"]!=OP or r["native_test_count"]!=4
            or r["source_component_verified"] is not True or r["flash_allowed"] is not False
            or r["tunnel_verified"] is not False or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run"
            or set(r["changed_assets"])!=ASSETS or r["unchanged_assets"]!=106):return None
        if r["source_sha256"][PROOF]!=BASELINE_SHA:return None
        if any(pinned(n)!=h for n,h in r["source_sha256"].items() if n!=PROOF):return None
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return None
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if (ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success"):return None
        jobs=[j for j in ci["jobs"] if j["name"]=="openvpn-observation" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged OpenVPN component and native CGI" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return None
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if (rep["source"]!=r["source"] or rep["component"]!="openvpn-observation" or rep["stage"]!=proof
            or rep["passed"] is not True or rep["exit_code"]!=0 or rep["flash_allowed"] is not False
            or rep["ids"]!=IDS or parse_log(raw)!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"]
            or "EXACT_OPENVPN_PROCESS=PASS; NATIVE_JSON=PASS; TUNNEL_VERIFIED=NO; NO_LIVE_ROUTER=YES" not in raw.splitlines()
            or "EXACT_OPENVPN_VIEW=PASS; NO_TUNNEL_CLAIM=PASS" not in raw.splitlines()):return None
        if proof!=read(root,BASE+"candidate-exact-stage.json"):return None
        if {k:v for k,v in old.items() if k!="files"}!={k:v for k,v in proof.items() if k!="files"}:return None
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109:return None
        if {n for n,h in old["files"].items() if proof["files"][n]!=h}!=ASSETS:return None
        if not valid(proof,r["source_sha256"]["rebuild/oem-updated/stage_variant.py"],REFERENCE,set(BACKEND)|ASSETS):return None
        if any(proof["files"][n]!=pinned(p) for n,p in BACKEND.items()):return None
        return old
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return None
def review_valid(op,row,reference,root=None):
    if (op!=OP or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA
        or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations")):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return prior_proof(root,read(root,PROOF)) is not None
    except (OSError,ValueError,KeyError,TypeError):return False
