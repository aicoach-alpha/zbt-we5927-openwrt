"""Exact supplemental legacy read-only UI transition, never a release grant."""
import json,hashlib
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
from stage_modules import STAGER,MODULES,assemble
BASE="docs/oem-source-acceptance/legacy-read-integration-20261215/"
RECEIPT=BASE+"receipt.json"
RECEIPT_SHA="5a79b89b7330175f7f04878d6866a9d4b7d963f55f702bc6c00ea3ade0db74ed"
SCHEMA="oem-legacy-read-source-review.v1"
TOOLS="rebuild/oem-updated/frontend/tools.js"
ASSETS=frozenset(("files/www/oem-tools/tools.js","files/www/oem-tools/index.html"))
OPS=frozenset("get_"+p+"_"+s for p in ("pptp","l2tp") for s in ("msg","status","sl_status"))|{"get_n2n","get_mptcp_info"}
IDS=["test_oem_legacy_read_exact.LegacyReadExact.test_"+n for n in ("pptp_l2tp_profile_and_status","n2n_inventory_and_mptcp_capability","all_eight_authentication_boundaries")]+["test_oem_legacy_read_view.LegacyReadView.test_source_view","test_oem_legacy_read_view.LegacyReadView.test_exact_staged_view"]
def read(root,n):return json.loads(safe_file(root,n).read_text())
def prior(root,proof):
    try:
        root=Path(root)
        from policy_read_review import historical as policy_predecessor
        ctx=policy_predecessor(root)
        if ctx is not None and proof==read(root,PROOF):proof=ctx[0]
        old_inputs=ctx[1] if ctx is not None else {}
        def pinned(n):return hashlib.sha256(old_inputs[n]).hexdigest() if n in old_inputs else sha(safe_file(root,n))
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return None
        r=read(root,RECEIPT);old=read(root,BASE+"baseline-exact-stage.json")
        if r["schema"]!="oem-legacy-read-evidence.v1" or set(r["operations"])!=OPS or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False:return None
        if r["source_sha256"][PROOF]!=sha(safe_file(root,BASE+"baseline-exact-stage.json")):return None
        if any(pinned(n)!=h for n,h in r["source_sha256"].items() if n!=PROOF):return None
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return None
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return None
        jobs=[j for j in ci["jobs"] if j["name"]=="legacy-read" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged legacy read boundaries" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return None
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if (rep["source"]!=r["source"] or rep["component"]!="legacy-read" or rep["stage"]!=proof or rep["passed"] is not True or rep["exit_code"]!=0 or rep["flash_allowed"] is not False or rep["ids"]!=IDS or parse_log(raw)!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"]):return None
        markers=("EXACT_LEGACY_TUNNEL_READS=6/6; NO_CREDENTIAL_READ=PASS; STALE_COUNTERS_CLEARED=PASS","EXACT_N2N_MPTCP_READS=2/2; NO_TUNNEL_OR_AGGREGATION_CLAIM=PASS","EXACT_LEGACY_READ_AUTH=8/8; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES")
        if not all(x in raw.splitlines() for x in markers) or raw.count("LEGACY_OBSERVATION_VIEW=PASS; STALE_SESSION_REJECTED=PASS; GET_ONLY=PASS")!=2:return None
        if proof!=read(root,BASE+"candidate-exact-stage.json") or proof!=(ctx[0] if ctx is not None else read(root,PROOF)):return None
        if {k:v for k,v in old.items() if k not in ("files","source_stage_sha256")}!={k:v for k,v in proof.items() if k not in ("files","source_stage_sha256")}:return None
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109 or {n for n,h in old["files"].items() if proof["files"][n]!=h}!=ASSETS:return None
        if assemble(root/MODULES)!=safe_file(root,str(STAGER)).read_bytes():return None
        if not valid(proof,pinned(str(STAGER)),REFERENCE,set(BACKEND)|ASSETS):return None
        if any(proof["files"][n]!=pinned(p) for n,p in BACKEND.items()):return None
        stager=safe_file(root,BASE+"prior-stager.txt").read_bytes();tools=safe_file(root,BASE+"prior-tools.txt").read_bytes()
        if hashlib.sha256(stager).hexdigest()!=old["source_stage_sha256"] or hashlib.sha256(tools).hexdigest()!=old["files"]["files/www/oem-tools/tools.js"]:return None
        return old,{str(STAGER):stager,TOOLS:tools,PROOF:safe_file(root,BASE+"baseline-exact-stage.json").read_bytes()}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return None
def historical(root):
    """Only verified immediate predecessor bytes, not an arbitrary hash override."""
    try:return prior(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return None
def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    return historical(Path(root or Path(__file__).resolve().parents[2])) is not None
