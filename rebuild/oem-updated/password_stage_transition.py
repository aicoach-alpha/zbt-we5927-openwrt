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
            and e["acl_sha256"]==stage["files"][ACL]==delta["changed"][ACL]["after"]
            and e["stage_sha256"]==current["source_sha256"]["docs/oem-source-acceptance/combined-20261209/exact-stage.json"]
            and e["replacements"]==["footer-timezone-payload","footer-clock"]
            and set(e["source_sha256"])==set(SOURCES)
            and all(not (root/n).is_symlink() and sha(root/n)==h for n,h in e["source_sha256"].items())
            and e["historical_https_reused"] is True and e["fresh_https_run"] is False
            and e["flash_allowed"] is False
            and e["log_sha256"]==current["source_sha256"][DIR+"current-dialog.txt"]
            and "EXACT_PASSWORD_FOOTER_TRANSITION=PASS; HISTORICAL_HTTPS=REUSED; FRESH_HTTPS=NOT_RUN" in (root/(DIR+"current-dialog.txt")).read_text())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
