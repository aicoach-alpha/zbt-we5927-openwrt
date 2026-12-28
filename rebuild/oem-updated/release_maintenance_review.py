"""Verified release-gated source execution only. No hardware or release grant."""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE,sha,valid as exact_valid
from client_inventory_review import safe_file
from passive_stage_replay import parse_log

DIR="docs/oem-source-acceptance/release-maintenance-20261216/integrated-20261228/"
BINDING=DIR+"source-binding.json"
PIN="6ba86873488ed4d387b191e33ba3f94758d59eda6bd57cf60bba7b54a08b0f73"
SCHEMA="oem-release-maintenance-source-review.v1"
OPS=frozenset(("online_upgrade_apply","reset","sysupgrade_execute"))
MARKERS=("REAL_RELEASE_MANUAL_OTA_CRYPTO=PASS; TAMPER_REJECTED=PASS; INSTALLER=MOCK_ONLY; FLASH=NOT_RUN",
         "REAL_SIGNED_UPLOAD_CRYPTO=PASS; COMMIT=f62bed7b8cfa51cfb95ad37f9bfb7db7b02779cd; SYSUPGRADE_T=MOCK_ONLY; INSTALL_TICKET=ABSENT")
CRYPTO_IDS=["test_oem_release_maintenance_crypto.ReleaseMaintenanceCrypto.test_signed_manual_and_ota_with_mock_installer","test_oem_signed_upload.OemUpload.test_positive_verify_only_and_denials"]
def completed_step(run, job_name, step_name):
    jobs = [job for job in run["jobs"] if job["name"] == job_name]
    if len(jobs) != 1 or jobs[0]["status"] != "completed" or jobs[0]["conclusion"] != "success":
        return False
    steps = [step for step in jobs[0]["steps"] if step["name"] == step_name]
    return len(steps) == 1 and steps[0]["status"] == "completed" and steps[0]["conclusion"] == "success"


def evidence_valid(root,stage):
    try:
        root=Path(root)
        def read(n):return json.loads(safe_file(root,n).read_text())
        if sha(safe_file(root,BINDING))!=PIN:return False
        b=read(BINDING)
        if b["schema"]!="oem-integrated-maintenance-source.v1" or set(b["operations"])!=OPS or b["flash_allowed"] is not False or b["hardware_uat"]!="not_run" or b["browser_uat"]!="not_run":return False
        if any(sha(safe_file(root,n))!=h for n,h in (b["source_sha256"]|b["evidence_sha256"]).items()):return False
        if stage!=read(PROOF) or stage!=read(DIR+"exact-stage-proposal.json") or len(stage["files"])!=111:return False
        components={"files/www/cgi-bin/oem-maintenance":"rebuild/oem-updated/backend/release-maintenance.sh","files/www/oem-tools/release-maintenance.js":"rebuild/oem-updated/frontend/release-maintenance.js","files/www/oem-tools/tools.js":"rebuild/oem-updated/frontend/tools.js","files/usr/libexec/oem-updated/shared-verify":"rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify","files/www/cgi-bin/oem-verify":"rebuild/oem-updated/backend/verify-only.sh"}
        if not exact_valid(stage,b["source_sha256"]["rebuild/oem-updated/stage_variant.py"],REFERENCE,components):return False
        if any(stage["files"][n]!=b["source_sha256"][s] for n,s in components.items()):return False
        if any(n.endswith(("oem-maintenance-upgrade-approved","oem-maintenance-reset-approved")) for n in stage["files"]):return False
        report=read(DIR+"report.json");ci=read(DIR+"ci.json")
        if report["stage"]!=stage or report["exit_code"]!=0 or report["passed"] is not True or report["flash_allowed"] is not False or report["release_approval_files_present"] is not False:return False
        if ci["databaseId"]!=52323986269 or ci["headSha"]!=report["source"]["commit"] or ci["status"]!="completed" or ci["conclusion"]!="success":return False
        if not completed_step(ci, "release-maintenance", "Verify staged release maintenance and mocked execution"):return False
        if sha(safe_file(root,DIR+"tests.txt"))!=report["log_sha256"] or report["hardware_uat"]!="not_run":return False
        if len(report["ids"])!=10 or parse_log(safe_file(root,DIR+"tests.txt").read_text())!=report["ids"]:return False
        c=read(DIR+"real-crypto/ci.json");p=read(DIR+"real-crypto/report.json")
        if c["databaseId"]!=52323994362 or c["headSha"]!=report["source"]["commit"] or c["headSha"]!=p["source_commit"] or c["conclusion"]!="success" or c["status"]!="completed":return False
        if not completed_step(c, "real-crypto", "Verify real signature through both release paths and verify-only"):return False
        if p["source_tree"]!=report["source"]["tree"]:return False
        if p["fixture_sha256"]!="c50f0be70418c9519f4800be6bddd59e70e84c86e60b401b45f48a8d2dda926b" or p["real_crypto"] is not True or p["installer"]!="mock_only" or p["hardware_uat"]!="not_run" or p["flash_allowed"] is not False:return False
        if any(sha(safe_file(root,DIR+"real-crypto/"+n))!=h for n,h in p["logs"].items()):return False
        raw=safe_file(root,DIR+"real-crypto/tests.txt").read_text()
        for marker in MARKERS:
            if raw.count(" ... "+marker+"\nok\n")!=1:return False
            raw=raw.replace(" ... "+marker+"\nok\n"," ... ok\n")
        return parse_log(raw)==CRYPTO_IDS
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False

def review_valid(op,row,reference,root=None):
    if op not in OPS or reference!=REFERENCE or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SCHEMA or row.get("source_review")!=BINDING or row.get("evidence")!=DIR+"tests.txt" or row.get("limitations") or not row.get("release_limitations"):return False
    root=Path(root or Path(__file__).resolve().parents[2])
    try:return evidence_valid(root,json.loads(safe_file(root,PROOF).read_text()))
    except (OSError,ValueError,TypeError):return False
