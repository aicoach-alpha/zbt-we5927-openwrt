"""Exact reviewed footer-only transition of the historically HTTPS-tested app."""
import hashlib,json
from pathlib import Path

DIR="docs/oem-source-acceptance/password-integration-20261203/"
RECEIPT=DIR+"footer-transition.json"
APP="files/www/assets/js/app.d4300432.js"
ACL="files/usr/share/rpcd/acl.d/oem-updated.json"
OLD="a5e970b904e62105551029911d8e8ca0a944bdf3c4739977eb60751e3f4e041b"
NEW="4309d47b47dd522ad39a0855b11784aaad889f440d8f84354c7c737363f34e4a"
SCHEMA="oem-password-footer-transition.v1"
SOURCES=("rebuild/oem-updated/frontend/footer-clock.js",
         "rebuild/oem-updated/password_stage_transition.py",
         "scripts/tests/test_oem_password_stage_transition.py")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def integrated_acl_valid(root,stage,delta):
    """Check the actual successful current-stage test; historical ACL remains pinned."""
    from passive_stage_replay import parse_log
    from client_inventory_review import safe_file
    base=DIR+"integrated-20261228/"
    p=safe_file(root,base+"binding.json")
    if sha(p)!="2d5fc7925274364a1880df4fa3bae09f485369aa8389347f0364c325c71e6fdf":return False
    b=json.loads(p.read_text())
    if b["schema"]!="oem-password-integrated-stage.v1" or b["historical_https_reused"] is not True or b["fresh_https_run"] is not False or b["flash_allowed"] is not False:return False
    if any(sha(safe_file(root,n))!=h for n,h in b["source_sha256"].items()):return False
    if any(sha(safe_file(root,base+n))!=h for n,h in b["logs"].items()):return False
    r=json.loads(safe_file(root,base+"report.json").read_text());c=json.loads(safe_file(root,base+"ci.json").read_text())
    v=r["components"]["password"];log=safe_file(root,base+"password.txt").read_text()
    if c["databaseId"]!=52254607884 or c["headSha"]!=r["source"]["commit"] or c["status"]!="completed" or c["conclusion"]!="success":return False
    if not any(j["name"]=="component (password)" and j["conclusion"]=="success" and any(s["name"]=="Verify current exact component contracts" and s["conclusion"]=="success" for s in j["steps"]) for j in c["jobs"]):return False
    return (r["stage"]==stage and r["flash_allowed"] is False and r["hardware_uat"]=="not_run"
            and v["passed"] is True and v["exit_code"]==0 and v["log_sha256"]==b["logs"]["password.txt"]
            and parse_log(log)==v["ids"] and v["ids"]==['test_oem_password_lock.PasswordLock.test_native_dialog', 'test_oem_password_lock.PasswordLock.test_original_vendor_password_form_replaced', 'test_oem_password_integrated_stage.PasswordIntegratedStage.test_exact_app_and_additive_reset_acl']
            and "EXACT_PASSWORD_APP_AND_REVERSED_ACL=PASS; HISTORICAL_HTTPS=REUSED; FRESH_HTTPS=NOT_RUN" in log.splitlines()
            and delta["changed"][ACL]["after"]=="267e274654a3e6935bf626a5d5149997e1df2307e45bf3f4285ba77d75d23278")

def valid(root,current,stage,delta):
    try:
        pointer=current["footer_transition"]
        if set(pointer)!={"path","sha256"} or pointer["path"]!=RECEIPT:return False
        p=root/RECEIPT
        if p.is_symlink() or sha(p)!=pointer["sha256"]:return False
        e=json.loads(p.read_text())
        return (e["schema"]==SCHEMA and e["historical_app_sha256"]==OLD==delta["changed"][APP]["after"]
            and e["staged_app_sha256"]==NEW==stage["files"][APP]
            and e["reversed_app_sha256"]==OLD
            and e["acl_sha256"]==delta["changed"][ACL]["after"]
            and (stage["files"][ACL]==e["acl_sha256"] or integrated_acl_valid(root,stage,delta))
            and e["stage_sha256"]==current["source_sha256"]["docs/oem-source-acceptance/combined-20261209/exact-stage.json"]
            and e["replacements"]==["footer-timezone-payload","footer-clock"]
            and set(e["source_sha256"])==set(SOURCES)
            and all(not (root/n).is_symlink() and sha(root/n)==h for n,h in e["source_sha256"].items())
            and e["historical_https_reused"] is True and e["fresh_https_run"] is False
            and e["flash_allowed"] is False
            and e["log_sha256"]==current["source_sha256"][DIR+"current-dialog.txt"]
            and "EXACT_PASSWORD_FOOTER_TRANSITION=PASS; HISTORICAL_HTTPS=REUSED; FRESH_HTTPS=NOT_RUN" in (root/(DIR+"current-dialog.txt")).read_text())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
