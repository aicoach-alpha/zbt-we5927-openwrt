"""Source-only disable-next-boot evidence; never a live tunnel or release grant."""
import hashlib,json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
from stage_modules import STAGER
BASE="docs/oem-source-acceptance/legacy-write-integration-20261215/"
RECEIPT=BASE+"receipt.json"
RECEIPT_SHA="373710608f1b5b506d4cebae89164ff7509cc2320bc7c506a464bb820a237db4"
SCHEMA="oem-legacy-write-source-review.v1"
OPS=frozenset(("set_pptp","set_l2tp","set_n2n"))
IDS=["test_oem_legacy_write_exact.LegacyWriteExact.test_three_next_boot_disables_and_preserve_other_configuration","test_oem_legacy_write_exact.LegacyWriteExact.test_denials_stale_revision_and_rollback","test_oem_legacy_write_view.LegacyWriteView.test_existing_controls_use_only_disable_contract"]
MARKERS=("EXACT_LEGACY_DISABLE=3/3; NATIVE_UCI=PASS; CREDENTIALS_AND_WAN_UNCHANGED=PASS; LIVE_TUNNEL_NOT_VERIFIED","EXACT_LEGACY_WRITE_DENIALS=PASS; ROLLBACK_BYTES_IDENTICAL=PASS; NO_LIVE_ROUTER=YES","LEGACY_DISABLE_UI=PASS; CONFIRMATION_REQUIRED=PASS; NO_ENABLE_OR_CREDENTIAL_EDIT=PASS; STALE_SESSION_REJECTED=PASS")
def read(root,p):return json.loads(safe_file(root,p).read_text())
def verified(root,proof):
    try:
        root=Path(root)
        if proof!=read(root,PROOF) or sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return False
        r=read(root,RECEIPT);tested=read(root,BASE+"tested-exact-stage.json")
        if r["schema"]!="oem-legacy-write-evidence.v1" or set(r["operations"])!=OPS or r["scope"]!="disable existing profile next boot only" or r["activation_supported"] is not False or r["flash_allowed"] is not False or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run":return False
        # Only use an exact current stage or the verified reversible additive
        # policy panel transition, which preserves every legacy write byte.
        inputs={}
        if tested!=proof:
            from policy_read_review import historical
            ctx=historical(root)
            if ctx is None or ctx[0]!=tested:return False
            inputs=ctx[1]
        def pin(n):return hashlib.sha256(inputs[n]).hexdigest() if n in inputs else sha(safe_file(root,n))
        if any(pin(n)!=h for n,h in r["source_sha256"].items()):return False
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return False
        if r["source_sha256"][PROOF]!=sha(safe_file(root,BASE+"tested-exact-stage.json")):return False
        if not valid(tested,pin(str(STAGER)),REFERENCE,BACKEND) or len(tested["files"])!=109:return False
        if any(tested["files"][n]!=pin(p) for n,p in BACKEND.items()):return False
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return False
        jobs=[j for j in ci["jobs"] if j["name"]=="legacy-write" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged legacy disable and rollback" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return False
        raw=safe_file(root,BASE+"tests.txt").read_text()
        return (rep["source"]==r["source"] and rep["component"]=="legacy-write" and rep["stage"]==tested
                and rep["passed"] is True and rep["exit_code"]==0 and rep["flash_allowed"] is False
                and rep["ids"]==IDS and parse_log(raw)==IDS and rep["log_sha256"]==r["evidence_sha256"]["tests.txt"]
                and all(x in raw.splitlines() for x in MARKERS))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return verified(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return False
