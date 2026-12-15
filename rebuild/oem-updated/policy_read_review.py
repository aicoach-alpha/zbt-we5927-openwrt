"""Exact supplemental policy read-only UI transition, never a release grant."""
import json,hashlib
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha,valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log
from stage_modules import STAGER,MODULES,assemble,partition
BASE="docs/oem-source-acceptance/policy-read-integration-20261215/"
RECEIPT=BASE+"receipt.json"
RECEIPT_SHA="d1371ca7c1f2e34629e941bbf1fae1641aa5911b9eda12a9e5e5441120658c9a"
SCHEMA="oem-policy-read-source-review.v1"
TOOLS="rebuild/oem-updated/frontend/tools.js"
ASSETS=frozenset(("files/www/oem-tools/tools.js","files/www/oem-tools/index.html"))
OPS=frozenset(("get_acl_rule","get_acl_status","get_parents_ctrl_rule","get_parents_ctrl_status","get_mac_blacklist","get_dmz","get_redirect_dnat"))
IDS=["test_oem_policy_read_exact.PolicyReadExact.test_"+n for n in ("owned_acl_and_schedule","mac_dmz_and_forward_inventory","seven_read_boundaries")]+["test_oem_policy_read_view.PolicySourceView.test_source_lifecycle","test_oem_policy_read_view.PolicyStagedView.test_exact_native_responses_in_staged_view"]
def read(root,n):return json.loads(safe_file(root,n).read_text())
def prior(root,proof):
    try:
        root=Path(root)
        from policy_write_review import historical as write_predecessor
        ctx=write_predecessor(root)
        if ctx is not None and proof==read(root,PROOF):proof=ctx[0]
        inputs=ctx[1] if ctx is not None else {}
        def source(n):return inputs[n] if n in inputs else safe_file(root,n).read_bytes()
        def pin(n):return hashlib.sha256(source(n)).hexdigest()
        if sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return None
        r=read(root,RECEIPT);old=read(root,BASE+"baseline-exact-stage.json")
        if r["schema"]!="oem-policy-read-evidence.v1" or set(r["operations"])!=OPS or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False:return None
        if r["source_sha256"][PROOF]!=sha(safe_file(root,BASE+"baseline-exact-stage.json")):return None
        if any(pin(n)!=h for n,h in r["source_sha256"].items() if n!=PROOF):return None
        if any(sha(safe_file(root,BASE+n))!=h for n,h in r["evidence_sha256"].items()):return None
        ci=read(root,BASE+"ci-run.json");rep=read(root,BASE+"report.json")
        if ci["databaseId"]!=r["run"] or ci["headSha"]!=r["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return None
        jobs=[j for j in ci["jobs"] if j["name"]=="policy-read" and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]=="Verify exact staged policy read boundaries" and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return None
        raw=safe_file(root,BASE+"tests.txt").read_text()
        if (rep["source"]!=r["source"] or rep["component"]!="policy-read" or rep["stage"]!=proof or rep["passed"] is not True or rep["exit_code"]!=0 or rep["flash_allowed"] is not False or rep["ids"]!=IDS or parse_log(raw)!=IDS or rep["log_sha256"]!=r["evidence_sha256"]["tests.txt"]):return None
        markers=("EXACT_ACL_PARENT_READS=4/4; OWNED_SCOPE=PASS; RUNTIME_NOT_VERIFIED","EXACT_MAC_DMZ_DNAT_READS=3/3; REVISION_DRIFT_REJECTED=PASS","EXACT_POLICY_READ_AUTH=7/7; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES")
        if not all(x in raw.splitlines() for x in markers) or raw.count("POLICY_READ_VIEW=PASS; GET_ONLY=PASS; STALE_SESSION_REJECTED=PASS; NO_PACKET_ENFORCEMENT_CLAIM")!=2:return None
        if r["packet_enforcement"]!="not_verified":return None
        if proof!=read(root,BASE+"candidate-exact-stage.json") or proof!=(ctx[0] if ctx is not None else read(root,PROOF)):return None
        if {k:v for k,v in old.items() if k not in ("files","source_stage_sha256")}!={k:v for k,v in proof.items() if k not in ("files","source_stage_sha256")}:return None
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109 or {n for n,h in old["files"].items() if proof["files"][n]!=h}!=ASSETS:return None
        if assemble(root/MODULES)!=safe_file(root,str(STAGER)).read_bytes():return None
        if not valid(proof,pin(str(STAGER)),REFERENCE,set(BACKEND)|ASSETS):return None
        if any(proof["files"][n]!=pin(p) for n,p in BACKEND.items()):return None
        stager=safe_file(root,BASE+"prior-stager.txt").read_bytes();tools=safe_file(root,BASE+"prior-tools.txt").read_bytes()
        if hashlib.sha256(stager).hexdigest()!=old["source_stage_sha256"] or hashlib.sha256(tools).hexdigest()!=old["files"]["files/www/oem-tools/tools.js"]:return None
        # The only authorized predecessor is the exact previous source.
        # Reverse the reviewed additive panel and reset hook, never arbitrary
        # changed bytes; all other frontend/adapter behavior remains pinned.
        cur=safe_file(root,TOOLS).read_bytes()
        start=b"let policyReadEpoch=0;";end=b"let legacyReadEpoch=0;"
        hook=b"\n  resetPolicyRead();"
        if cur.count(start)!=1 or cur.count(end)!=1 or cur.count(hook)!=1:return None
        i=cur.index(start);j=cur.index(end,i)
        if (cur[:i]+cur[j:]).replace(hook,b"",1)!=tools:return None
        cur=source(str(STAGER))
        start=b"            '<article><h2>Managed policy observations</h2>"
        end=b"            '<article><h2>Legacy VPN and MPTCP observations</h2>"
        if cur.count(start)!=1 or cur.count(end)!=1:return None
        i=cur.index(start);j=cur.index(end,i)
        if cur[:i]+cur[j:]!=stager:return None
        return old,{str(STAGER):stager,TOOLS:tools,PROOF:safe_file(root,BASE+"baseline-exact-stage.json").read_bytes(),str(MODULES/"shared-package.part"):partition(stager)["shared-package"]}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,SyntaxError):return None
def historical(root):
    """Only verified immediate predecessor bytes, not an arbitrary hash override."""
    try:return prior(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return None
def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    return historical(Path(root or Path(__file__).resolve().parents[2])) is not None
