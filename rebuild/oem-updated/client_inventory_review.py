"""Source-only read inventory review. No write or release acceptance."""
import json
from pathlib import Path
from exact_stage_receipt import PROOF, REFERENCE, sha, valid
from passive_stage_replay import parse_log

SCHEMA="oem-client-inventory-exact-source-review.v1"
OPS=frozenset(("get_arp","get_wifi_client"))
RECEIPT="rebuild/oem-updated/client-inventory-source-review.json"
LOG="docs/oem-source-acceptance/client-inventory-20261214/native-and-stage.txt"
REPORT="docs/oem-source-acceptance/client-inventory-20261214/ci-evidence.json"
OWNER="rebuild/veci-v2/contracts/owner-final-source-evidence.json"
OWNERS=("wifi_ap_2g","wifi_clients_access_control","firewall_zones_nat")
IDS=[
    "test_oem_client_inventory_exact.ClientInventoryExact.test_native_serialization_and_authenticated_read_boundary",
    "test_oem_client_inventory_staged.ClientInventory.test_inventory_validation_and_lifecycle",
    "test_oem_client_logs.ClientLogs.test_client_logs",
    "test_oem_network_reads.NetworkReads.test_arp_lan_only",
]
MARKER="EXACT_CLIENT_READ_CGI=PASS; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES; BROWSER_UAT=NOT_RUN"
BASE="rebuild/oem-updated/"
FILES=frozenset([BASE+x for x in ("backend/webapi","backend/read-only-adapter.sh",
    "backend/write-adapter.sh","frontend/client-inventory-methods.js","stage_variant.py",
    "exact_stage_receipt.py","client_inventory_review.py")]+[PROOF,
    "scripts/ci/provision-native-uci-tests.sh",".github/workflows/oem-updated-source.yml",
    *["scripts/tests/"+x.split(".")[0]+".py" for x in IDS]])
COMPONENTS=("files/www/assets/js/chunk-2d0c8fa4.ea2af3a8.js","files/www/cgi-bin/webapi",
            "files/usr/libexec/oem-updated/read-only-adapter","files/usr/libexec/oem-updated/write-adapter")

def digest_json(value):
    import hashlib
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def safe_file(root,rel):
    p=root/rel
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("invalid evidence path")
    return p

def owners(root):
    registry=json.loads(safe_file(root,OWNER).read_text())["modules"]
    result={}
    for name in OWNERS:
        item=registry[name]; receipt=item["receipt"]
        if item["status"]!="pass" or receipt["exit_code"]!=0:
            raise ValueError("native source owner not accepted")
        if sha(safe_file(root,receipt["log_file"]))!=receipt["log_sha256"]:
            raise ValueError("native owner log changed")
        if not item["source_sha256"] or any(sha(safe_file(root,p))!=h for p,h in item["source_sha256"].items()):
            raise ValueError("native owner source changed")
        result[name]=digest_json(item)
    return result

def review_valid(op,row,reference,root=None):
    if (op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE"
        or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=RECEIPT
        or row.get("evidence")!=LOG or not row.get("release_limitations") or row.get("limitations")):
        return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:
        r=json.loads(safe_file(root,RECEIPT).read_text())
        if (r["schema"]!=SCHEMA or r["reference_sha256"]!=REFERENCE
            or r["operations"]!={x:"SOURCE_COMPLETE" for x in OPS}
            or r["scope"]!="authenticated_read_observation_only"
            or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
            or set(r["source_sha256"])!=FILES or set(r["logs"])!={LOG,REPORT}):
            return False
        if any(sha(safe_file(root,p))!=h for p,h in (r["source_sha256"]|r["logs"]).items()):
            return False
        if owners(root)!=r["native_owner_receipts"]:return False
        proof=json.loads(safe_file(root,PROOF).read_text())
        if not valid(proof,r["source_sha256"][BASE+"stage_variant.py"],REFERENCE,COMPONENTS):return False
        report=json.loads(safe_file(root,REPORT).read_text())
        return (report["stage"]==proof and report["source"]["commit"]==r["source_base_commit"]
                and report["source"]["tree"]==r["tested_tree"] and report["exit_code"]==0
                and report["passed"] is True and report["flash_allowed"] is False
                and report["ids"]==IDS and report["log_sha256"]==r["logs"][LOG]
                and parse_log(safe_file(root,LOG).read_text())==IDS
                and MARKER in safe_file(root,LOG).read_text().splitlines())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
