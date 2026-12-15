"""Verified source-only Wi-Fi dashboard observation; never authorizes writes."""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file,owners
from passive_stage_replay import parse_log
from stage_modules import STAGER,MODULES,assemble
BASE="docs/oem-source-acceptance/wifi-observation-integration-20261215/"
RECEIPT=BASE+"receipt.json"
SCHEMA="oem-wifi-observation-source-review.v1"
OP="getWiFi2"
RECEIPT_SHA="bbc17aff8413d084141bd8356d95d5e750e3c8c9b76d7984401b5b922a16b192"
BASELINE_SHA="bb943e071d51577ff8f86d926ce29bba29f772ba3391ae5cacf7230bdb89aa0f"
ASSET="files/www/assets/js/home.5db31f8c.js"
IDS=["test_oem_wifi_observation_exact.WifiObservationExact.test_authenticated_native_wifi_read",
     "test_oem_wifi_observation_exact.WifiObservationExact.test_dashboard_clears_failed_wifi_observations"]

def read(root,p):
    return json.loads(safe_file(root,p).read_text())

def _verified(root,proof):
    try:
        root=Path(root)
        from legacy_read_review import historical
        ctx=historical(root);old_inputs=ctx[1] if ctx is not None else {}
        import hashlib
        def pinned(n):return hashlib.sha256(old_inputs[n]).hexdigest() if n in old_inputs else sha(safe_file(root,n))
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return False
        if sha(safe_file(root,BASE+"baseline-exact-stage.json"))!=BASELINE_SHA:return False
        r=read(root,RECEIPT);old=read(root,BASE+"baseline-exact-stage.json")
        if (r["schema"]!="oem-wifi-observation-component-evidence.v1"
            or r["component_native_ci_passed"] is not True or r["flash_allowed"] is not False
            or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run"
            or r["changed_modules"]!=["dashboard"] or r["changed_stage_assets"]!=[ASSET]
            or r["unchanged_stage_assets"]!=108):return False
        pins=r["source_sha256"]
        if pins[PROOF]!=BASELINE_SHA:return False
        if any(pinned(n)!=h for n,h in pins.items() if n!=PROOF):return False
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return False
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if (ci["databaseId"]!=r["ci_run"] or ci["headSha"]!=r["tested_source"]
            or ci["status"]!="completed" or ci["conclusion"]!="success"):return False
        jobs=[j for j in ci["jobs"] if j["name"]=="wifi-observation" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged Wi-Fi component and native CGI" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return False
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if (rep["source"]["commit"]!=r["tested_source"] or rep["source"]["tree"]!=r["tested_tree"]
            or rep["component"]!="wifi-observation" or rep["stage"]!=proof
            or rep["exit_code"]!=0 or rep["passed"] is not True or rep["flash_allowed"] is not False
            or rep["ids"]!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"]
            or parse_log(raw)!=IDS
            or "EXACT_WIFI2_READ=PASS; NATIVE_JSON=PASS; KEY_NOT_READ=PASS; NO_LIVE_ROUTER=YES" not in raw.splitlines()
            or "EXACT_DASHBOARD_WIFI_FAILURE=PASS; STALE_OBSERVATIONS_CLEARED=PASS" not in raw.splitlines()):return False
        if read(root,BASE+"candidate-exact-stage.json")!=proof:return False
        if assemble(root/MODULES)!=safe_file(root,str(STAGER)).read_bytes():return False
        if not valid(proof,pinned(str(STAGER)),REFERENCE,set(BACKEND)|{ASSET}):return False
        if not valid(old,old["source_stage_sha256"],REFERENCE,set(BACKEND)|{ASSET}):return False
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109:return False
        if {p for p,h in old["files"].items() if proof["files"][p]!=h}!={ASSET}:return False
        if {k:v for k,v in old.items() if k not in ("files","source_stage_sha256")}!={k:v for k,v in proof.items() if k not in ("files","source_stage_sha256")}:return False
        for dest,source in (BACKEND|{"files/usr/libexec/oem-updated/home-adapter":"rebuild/oem-updated/backend/home-adapter.sh"}).items():
            if proof["files"][dest]!=pinned(source):return False
        owners(root)
        return True
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return False

def verified(root,proof):
    if _verified(root,proof):return True
    from openvpn_observation_review import prior_proof
    prior=prior_proof(root,proof)
    return prior is not None and _verified(root,prior)

def review_valid(op,row,reference,root=None):
    if (op!=OP or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE"
        or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT
        or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations")):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return verified(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return False


def previous_stager(root,proof):
    """Return the previous exact source only for this verified single-asset transition."""
    if not verified(root,proof):return None
    try:
        from legacy_read_review import historical
        ctx=historical(root)
        current=ctx[1][str(STAGER)] if ctx is not None else safe_file(root,str(STAGER)).read_bytes()
        clear=b';e.apclient={};e.wifi2={};e.wifi5={supported:false,wifi5_enabled:"0"}'
        start=b'        wifi_observation_old = '
        end=b'        # Remove the disabled location dialog handler'
        if current.count(clear)!=1 or current.count(start)!=1:return None
        a=current.index(start);b=current.index(end,a)
        previous=(current[:a]+current[b:]).replace(clear,b'',1)
        import hashlib
        if hashlib.sha256(previous).hexdigest()!=read(root,BASE+"baseline-exact-stage.json")["source_stage_sha256"]:return None
        return previous
    except (OSError,ValueError,KeyError,TypeError):return None
