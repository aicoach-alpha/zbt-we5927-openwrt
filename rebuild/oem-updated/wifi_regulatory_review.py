"""Exact Wi-Fi read source evidence and a narrowly registered passive transition.

No approval of shared frontend edits, Wi-Fi writes, strict security scopes,
physical RF, browser UAT or release. The existing validators still verify
every dependency other than the two explicitly proved staged assets.
"""
import hashlib,json
from pathlib import Path
from exact_stage_receipt import BACKEND,PROOF,REFERENCE,valid as stage_valid
from passive_stage_replay import parse_log
from stage_modules import STAGER,MODULES,assemble,partition
from client_inventory_review import safe_file,owners,digest_json

BASE="docs/oem-source-acceptance/wifi-regulatory-integration-20261214/"
CI=BASE+"native-ci-20261214/"
RECEIPT=CI+"receipt.json"
BASELINE=BASE+"baseline-exact-stage.json"
OLD_STAGE="6743589b885289c96b2ecf43eefc424af6d7773e765e9088e105826a9aaff493"
OLD_STAGER="a6c4b16dbafbcd25d9e94c9933127be6ef1050dbd4ea27647b28d3452b43caf6"
CI_RECEIPT="b7e02522a1e2ef27f6f006a86165413b537601ccbcf7fd36148a9d755570d063"
OP="search_ctcode_and_channals"
SCHEMA="oem-wifi-regulatory-source-review.v1"
ASSETS=frozenset("files/www/assets/js/"+n for n in ("chunk-67c1125f.01200281.js","chunk-6ddd92d1.596da49b.js"))
IDS=["test_oem_wifi_regulatory_integration.RegulatoryIntegration.test_shared_source_contract",
     "test_oem_wifi_regulatory_integration.RegulatoryIntegration.test_both_staged_wifi_views",
     "test_oem_regulatory_cgi_native.RegulatoryNative.test_exact_gateway_and_regulatory_inventory",
     "test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels"]
PASSIVE=frozenset(("tunnel-inventory","disk-read","mesh-read","route-read","imei","wan-read",
                   "smb-inventory","dashboard-current","pppoe-status","monitor"))
# Explicitly reviewed disjoint source scopes: only their existing evidence is
# retained; this is not a grant of write capability. Shared gateway, adapters,
# package manifest and all of their source/test/log pins must still match.
DISJOINT=PASSIVE|frozenset(("ttl","smb-disable","ntp","watchdog","dhcp-reservation",
    "route-write","mandatory-read","lte-view","optional-write","optional"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def data(root,p):return json.loads(safe_file(root,p).read_text())

def _verified(root,proof,stager_bytes):
    try:
        root=Path(root);old=data(root,BASELINE);r=data(root,RECEIPT)
        from legacy_read_review import historical
        ctx=historical(root);old_inputs=ctx[1] if ctx is not None else {}
        def pinned(n):return hashlib.sha256(old_inputs[n]).hexdigest() if n in old_inputs else sha(safe_file(root,n))
        if sha(safe_file(root,BASELINE))!=OLD_STAGE or sha(safe_file(root,RECEIPT))!=CI_RECEIPT:return False
        if (r["schema"]!="oem-component-source-evidence.v1" or r["component"]!="wifi-regulatory"
            or r["operations"]!=[OP] or r["component_native_ci_passed"] is not True
            or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False):return False
        if any((hashlib.sha256(stager_bytes).hexdigest() if p==str(STAGER) else sha(safe_file(root,p)))!=h for p,h in r["source_sha256"].items()):return False
        if any(sha(safe_file(root,CI+p))!=h for p,h in r["evidence_sha256"].items()):return False
        run=data(root,CI+"ci-run.json");report=data(root,CI+"report.json");impact=data(root,CI+"actual-impact.json")
        raw=safe_file(root,CI+"tests.txt").read_text()
        if (run["databaseId"]!=r["ci_run"] or run["headSha"]!=r["source_commit"]
            or run["status"]!="completed" or run["conclusion"]!="success"
            or report["source"]["commit"]!=r["source_commit"] or report["source"]["tree"]!=r["source_tree"]
            or report["stage"]!=proof or report["ids"]!=IDS or report["exit_code"]!=0
            or report["passed"] is not True or report["flash_allowed"] is not False
            or report["log_sha256"]!=sha(safe_file(root,CI+"tests.txt"))
            or parse_log(raw)!=IDS or "EXACT_REGULATORY_CGI=PASS; NATIVE_JSON=PASS; NO_ROUTER_WRITE=YES" not in raw):return False
        if (impact["changed_modules"]!=["wifi-regulatory"] or set(impact["actual_changed_assets"])!=ASSETS
            or impact["requires_shared_review"] or impact["actual_packages_verified"] is not True
            or impact["flash_allowed"] is not False):return False
        # Reconstruct the exact old stager by removing only the registered new
        # module. The native CI proves both current assets from actual staging.
        current=safe_file(root,str(STAGER)).read_bytes()
        if assemble(root/MODULES)!=current:return False
        parts=partition(stager_bytes);part=parts.pop("wifi-regulatory")
        if not part or hashlib.sha256(b"".join(parts.values())).hexdigest()!=OLD_STAGER:return False
        if not stage_valid(old,OLD_STAGER,REFERENCE,BACKEND) or not stage_valid(proof,hashlib.sha256(stager_bytes).hexdigest(),REFERENCE,ASSETS|set(BACKEND)):return False
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109:return False
        if {p for p,h in old["files"].items() if proof["files"][p]!=h}!=ASSETS:return False
        if {k:v for k,v in old.items() if k not in ("files","source_stage_sha256")}!={k:v for k,v in proof.items() if k not in ("files","source_stage_sha256")}:return False
        if any(proof["files"][p]!=pinned(s) for p,s in BACKEND.items()):return False
        # Verify the original provider's accepted native source closure.
        owners(root)
        owner=data(root,"rebuild/veci-v2/contracts/owner-final-source-evidence.json")["modules"]["wifi_survey_channel"]
        receipt=owner["receipt"]
        if owner["status"]!="pass" or receipt["exit_code"]!=0 or sha(safe_file(root,receipt["log_file"]))!=receipt["log_sha256"]:return False
        return bool(owner["source_sha256"]) and all(sha(safe_file(root,p))==h for p,h in owner["source_sha256"].items())
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return False

def verified(root,proof):
    try:return _verified(root,proof,safe_file(root,str(STAGER)).read_bytes())
    except (OSError,ValueError,TypeError):return False

def retained(root,proof):
    if verified(root,proof):return True
    try:
        from wifi_observation_review import previous_stager,BASE as OBS_BASE
        old_source=previous_stager(root,proof)
        return old_source is not None and _verified(root,data(root,OBS_BASE+"baseline-exact-stage.json"),old_source)
    except (OSError,ValueError,TypeError,KeyError):return False

def independent(root,legacy,scope,reference,proof):
    if scope.name not in DISJOINT or reference!=REFERENCE:return False
    pins=legacy.get("source_sha256",{})
    if pins.get(str(STAGER))!=OLD_STAGER or pins.get(PROOF,OLD_STAGE)!=OLD_STAGE:return False
    if "rebuild/oem-updated/frontend/wifi-regulatory-method.js" in pins:return False
    if set(legacy.get("operations",{}))!=set(scope.operations):return False
    return verified(root,proof)

def review_valid(op,row,reference,root=None):
    if (op!=OP or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE"
        or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT
        or row.get("evidence")!=CI+"tests.txt" or row.get("limitations") or not row.get("release_limitations")):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return retained(root,data(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return False
