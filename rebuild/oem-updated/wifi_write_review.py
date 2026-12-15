"""Exact native write evidence retained across the reviewed forwarding UI change."""
import json,hashlib
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,BACKEND,sha
from client_inventory_review import safe_file,owners
from passive_stage_replay import parse_log
from policy_write_review import historical
BASE="docs/oem-source-acceptance/wifi-provider-renewal-20261215/"
RECEIPT=BASE+"write-source-binding.json"
RECEIPT_SHA="e4458f6baf92e13ee7155789dbd27342e02b5976369b3a6be45f45d57b76cb38"
SCHEMA="oem-wifi-write-source-review.v1"
OPS=frozenset(("setWiFi2","set_wifi_apclient","set_wifi_guest"))
IDS=["test_oem_wifi_write_exact.RadioWriteExact.test_primary_ap_saves_no_activation","test_oem_wifi_write_exact.RadioWriteExact.test_uplink_existing_profile_startup_only","test_oem_wifi_write_exact.GuestWriteExact.test_native_guest_startup_only","test_oem_wwan_native.WwanNative.test_native_wwan_and_sta_lifecycle","test_oem_wwan_native.WwanNative.test_reject_and_rollback","test_oem_wwan_native.WwanNative.test_oem_uplink_adapter_scope_and_acl"]
MARKERS=("EXACT_PRIMARY_AP_WRITE=PASS; NATIVE_UCI=PASS; NO_RF_ACTIVATION","EXACT_UPLINK_STARTUP_WRITE=PASS; CREDENTIALS_PRESERVED=PASS; CONNECTION_NOT_VERIFIED","EXACT_NATIVE_GUEST_STARTUP_WRITE=PASS; NATIVE_UCI=PASS; PACKET_ISOLATION_NOT_VERIFIED")
def read(root,p):return json.loads(safe_file(root,p).read_text())
def verified(root,proof):
    try:
        root=Path(root)
        if proof!=read(root,PROOF) or sha(safe_file(root,RECEIPT))!=RECEIPT_SHA:return False
        binding=read(root,RECEIPT)
        if binding["schema"]!="oem-wifi-write-source-binding.v1" or set(binding["operations"])!=OPS or binding["flash_allowed"] is not False or binding["hardware_uat"]!="not_run" or binding["browser_uat"]!="not_run":return False
        if binding["owner_receipt_sha256"]!=sha(safe_file(root,BASE+"receipt.json")):return False
        receipt=read(root,BASE+"receipt.json")
        if any(sha(safe_file(root,BASE+n))!=h for n,h in receipt["evidence_sha256"].items()):return False
        ctx=historical(root,proof)
        if ctx is None:return False
        def pin(n):return hashlib.sha256(ctx[1][n]).hexdigest() if n in ctx[1] else sha(safe_file(root,n))
        if any(pin(n)!=h for n,h in binding["source_sha256"].items()):return False
        if any(ctx[0]["files"][n]!=pin(p) for n,p in BACKEND.items()):return False
        owners(root)
        ci=read(root,BASE+"wifi-write-ci.json");rep=read(root,BASE+"component-report.json")
        if ci["databaseId"]!=receipt["component_ci"] or ci["headSha"]!=binding["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return False
        if not any(j["name"]=="wifi-write" and j["conclusion"]=="success" for j in ci["jobs"]):return False
        raw=safe_file(root,BASE+"component-tests.txt").read_text()
        return rep["source"]==binding["source"] and rep["component"]=="wifi-write" and rep["stage"]==ctx[0] and rep["passed"] is True and rep["exit_code"]==0 and rep["flash_allowed"] is False and rep["ids"]==IDS and parse_log(raw)==IDS and rep["log_sha256"]==receipt["evidence_sha256"]["component-tests.txt"] and all(x in raw.splitlines() for x in MARKERS)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT or row.get("evidence")!=BASE+"component-tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return verified(root,read(root,PROOF))
    except (OSError,ValueError,KeyError,TypeError):return False
