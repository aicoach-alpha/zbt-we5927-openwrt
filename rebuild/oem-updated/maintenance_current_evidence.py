"""Strict current staging renewal retaining the original real crypto proof."""
import json,hashlib
from pathlib import Path
from development_checkpoints import canonical,sha
from passive_stage_replay import parse_log
from exact_stage_receipt import PROOF
DIR="docs/oem-source-acceptance/maintenance-20261209/"
OLD_RECEIPT=DIR+"historical-source-review.json"
OLD_HASH="57c18db0d114dcce48a7d0165fd4b5ab7fc1c724c959e63e5b74e6cce49a5d39"
REAL_LOG=DIR+"real-upload.txt"
REAL_HASH="67bc11d9b2e1d0e215f4e0677c2780780ab546b8c966eb3939bd3928e2a57ebd"
CURRENT=DIR+"renewed-stage-evidence.json"
STAGED_LOG=DIR+"staged-current.txt"
MOCK_ID="test_oem_maintenance_upload_boundary.MaintenanceUploadBoundary.test_exact_staged_verify_boundary"
STAGE_ID="test_oem_maintenance_staged.MaintenanceStage.test_exact_staged_maintenance_contracts"
EXTRA="additional/maintenance-upload-boundary.txt"
# These five reviewed UI/staging/test changes cannot change the crypto provider.
TRANSITIONS={
 PROOF:("f319835d6891e6899bf60e2f8eaa0819502075768805a0a3df269a872a96526e","6743589b885289c96b2ecf43eefc424af6d7773e765e9088e105826a9aaff493"),
 "rebuild/oem-updated/frontend/firmware-view.js":("cfe06f8e40f454e3e3e6ddd75c658f3c3f1ad41ee7bd970d242e6e17877ebf5a","e548e2e8d8262c68d3ca3c16efa5d13a3c2e9bd55932b025473cb2734ad7f31f"),
 "rebuild/oem-updated/frontend/tools.js":("e6c7b4a8313f73715f37f572b0b21887ec1c08f1f08f76cd31f001ebc6ff8d0a","43d3a2e65cc809d251f3b9d256602005ac2765c8e1bd166647f2f2864977ee76"),
 "rebuild/oem-updated/stage_variant.py":("0ad374203ba04ef01487a5a274660b317f6bb193cc71300f579314093b1840e8","a6c4b16dbafbcd25d9e94c9933127be6ef1050dbd4ea27647b28d3452b43caf6"),
 "scripts/tests/test_oem_maintenance_staged.py":("45925235530f35feff1d6c5472275bf2ad76845204ee5997ea222e38c8f4ba59","138ef9a8c5c8d1152402be287d6720ed08ded5950a835986dfd8fb1e91c51e5c"),
}
# Second exact reviewed staging transition, after isolated Wi-Fi regulatory CI.
INTERLOCK_PAIR=('9f91e9c92bdcce100d230a04335812246c98b9c945524fa4908c310089e5cc24', 'aeeaa5693f00f0fbd71db9a4ca8d27e12fdf153cb69a77b1597ec15b875dd3f8')
INTERLOCK_TRANSITIONS={'scripts/tests/test_oem_manual_reboot.py': ('6e25c8674d7a44c75736cc85ae85db4a33a5a93a0c6194b08438ad0f138e0140', '1d50e92d811db28874bfccb1da3488534a14747b1ad687ec068a47552b7a1787'), 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-system-admin': ('f9999a5c41bdb75593687c53949d6089fbd34460b22887a5911e6b5f8204b4a0', 'b9285bcc99e083d34c7adf88f82d22396f03a81c8175017b0c4a10997efabe04'), 'scripts/tests/test_veci_update_policy.py': ('d989fb51592d63731d0b7c3eecd9a51e099385339da91894d2b05c0c5f401db6', '2c04d104758d08a4bbd1f2bad41c37f88d25ee4bedc5079c8774e6fcf8e1b911'), 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify': ('eb26a6b8fbcd46e4bf3bb9693c63abecc133cb0a4a705c085636bed100af6cef', '69eaf3b359c17c886c70a5adc0d5cb0c7be2100cde0122a826674f623cfb4447')}
CURRENT_STAGE_PAIRS=(
    INTERLOCK_PAIR,
    ("64d708f24069293ac4a31c0060dac61e0edf980204a36ad58231798c178e95cd","aeeaa5693f00f0fbd71db9a4ca8d27e12fdf153cb69a77b1597ec15b875dd3f8"),
    ("273a2e987fccf5f15177c6a3e646a6124ff690e8f6df93304796b847de0bf76d","cd339027a5faf15afbdb2931447ba54c65291e650490a0cbe375da0c12f92da0"),
    ("d8b82e9f2b0bc150af0cb90cf1a00f1c2d01ab41614727c377a69cb5ff7eff14","c2f73c6c34c9ed463817acb30a219816ea65c52d3a2a3c73f3730b8e6667536e"),
    ("19105d40bc23e8a9d58ff3f48a054891ab4f060cabce607953a4bfad2b5678f5","484930a7e206c446cea48517b279d2c7d8712fc38bb34412f094d67475c9d98e"),
    ("0088549e523524ea071b3dc099b1eb2802988dfb51edddbae012b3485fa702ae","484930a7e206c446cea48517b279d2c7d8712fc38bb34412f094d67475c9d98e"),
    (TRANSITIONS[PROOF][1],TRANSITIONS["rebuild/oem-updated/stage_variant.py"][1]),
    ("bb943e071d51577ff8f86d926ce29bba29f772ba3391ae5cacf7230bdb89aa0f","847bd27b47b2d9e36ff43b8b69719c4d73e9795072b1eac1677ac621b14100f7"),
)
def transition_matches(old,new,p,h):
    if (new["source_sha256"].get(PROOF),new["source_sha256"].get("rebuild/oem-updated/stage_variant.py"))==INTERLOCK_PAIR:
        if p in INTERLOCK_TRANSITIONS:return (old["source_sha256"][p],h)==INTERLOCK_TRANSITIONS[p]
        if p=="rebuild/oem-updated/frontend/tools.js" and h=="f93ce888221cfd76e1c01392f05ec670ff21a8d7bed67bdc3373e55e31dbc27c":return old["source_sha256"][p]==TRANSITIONS[p][0]
    if p=="rebuild/oem-updated/frontend/tools.js" and h=="f93ce888221cfd76e1c01392f05ec670ff21a8d7bed67bdc3373e55e31dbc27c" and (new["source_sha256"].get(PROOF),new["source_sha256"].get("rebuild/oem-updated/stage_variant.py"))==("64d708f24069293ac4a31c0060dac61e0edf980204a36ad58231798c178e95cd","aeeaa5693f00f0fbd71db9a4ca8d27e12fdf153cb69a77b1597ec15b875dd3f8"):
        return old["source_sha256"][p]==TRANSITIONS[p][0]
    if p=="rebuild/oem-updated/frontend/tools.js" and h=="f93ce888221cfd76e1c01392f05ec670ff21a8d7bed67bdc3373e55e31dbc27c":
        return old["source_sha256"][p]==TRANSITIONS[p][0] and (new["source_sha256"].get(PROOF),new["source_sha256"].get("rebuild/oem-updated/stage_variant.py"))==("273a2e987fccf5f15177c6a3e646a6124ff690e8f6df93304796b847de0bf76d","cd339027a5faf15afbdb2931447ba54c65291e650490a0cbe375da0c12f92da0")
    if p=="rebuild/oem-updated/frontend/tools.js" and h=="06ec7406e61e848fb91695b8b7a9b23398e31c420953a22cba191df3358cad57":
        return old["source_sha256"][p]==TRANSITIONS[p][0] and (new["source_sha256"].get(PROOF),new["source_sha256"].get("rebuild/oem-updated/stage_variant.py"))==("d8b82e9f2b0bc150af0cb90cf1a00f1c2d01ab41614727c377a69cb5ff7eff14","c2f73c6c34c9ed463817acb30a219816ea65c52d3a2a3c73f3730b8e6667536e")
    if p in (PROOF,"rebuild/oem-updated/stage_variant.py"):
        return old["source_sha256"][p]==TRANSITIONS[p][0]
    return (old["source_sha256"][p],h)==TRANSITIONS[p] if p in TRANSITIONS else old["source_sha256"][p]==h
def closure(root,old,new):
    return (set(old["source_sha256"])==set(new["source_sha256"])
        and (new["source_sha256"].get(PROOF),new["source_sha256"].get("rebuild/oem-updated/stage_variant.py")) in CURRENT_STAGE_PAIRS
        and all(transition_matches(old,new,p,h) for p,h in new["source_sha256"].items())
        and all(sha(root/p)==h for p,h in new["source_sha256"].items())
        and old["logs"][REAL_LOG]==new["logs"][REAL_LOG]==REAL_HASH
        and sha(root/REAL_LOG)==REAL_HASH)
INTEGRATED = "docs/oem-source-acceptance/maintenance-integrated-20261218/receipt.json"
INTEGRATED_SHA = "c7bb28640a3627e36d2f28b0730fca6cd36ab24ec014ab1a96f705c3656fb32a"

def integrated_valid(root, receipt, stage):
    from client_inventory_review import safe_file
    from release_maintenance_review import MARKERS, CRYPTO_IDS
    path = safe_file(root, INTEGRATED)
    if receipt["current_stage_renewal"] != {"path": INTEGRATED, "sha256": INTEGRATED_SHA} or sha(path) != INTEGRATED_SHA:
        return False
    proof = json.loads(path.read_bytes())
    if proof["stage"] != stage or proof["source"]["commit"] != receipt["source_base_commit"]:
        return False
    if sha(safe_file(root, OLD_RECEIPT)) != proof["historical_receipt_sha256"] or proof["historical_receipt_sha256"] != OLD_HASH:
        return False
    pins = proof["source_sha256"]
    if any(pins.get(n) != h for n, h in receipt["source_sha256"].items()):
        return False
    if any(sha(safe_file(root,n)) != h for n,h in pins.items()):
        return False
    for name, run_id in (("renew",50246844418),("crypto",50246860622)):
        run = proof["runs"][name]
        if run["databaseId"] != run_id or run["headSha"] != proof["source"]["commit"] or run["conclusion"] != "success" or run["status"] != "completed":
            return False
    for batch in proof["batches"].values():
        meta = batch["checkpoint"]
        identity = meta["identity"]
        raw = batch["raw"]
        if identity["source"] != proof["source"] or identity["stage"] != stage or canonical(identity) != batch["key"]:
            return False
        if identity["flash_allowed"] is not False or identity["mode"] != "native" or meta["exit_code"] != 0:
            return False
        if hashlib.sha256(raw.encode()).hexdigest() != meta["log_sha256"] or parse_log(raw) != meta["ids"] or meta["ids"] != identity["ids"]:
            return False
    crypto = proof["crypto"]
    if crypto["source_commit"] != proof["source"]["commit"] or crypto["source_tree"] != proof["source"]["tree"]:
        return False
    if crypto["real_crypto"] is not True or crypto["installer"] != "mock_only" or crypto["flash_allowed"] is not False:
        return False
    for n,h in crypto["logs"].items():
        if sha(safe_file(root,str(Path(INTEGRATED).parent/n))) != h:
            return False
    raw = (path.parent/"tests.txt").read_text()
    for marker in MARKERS:
        line = " ... "+marker+"\nok\n"
        if raw.count(line) != 1:
            return False
        raw = raw.replace(line," ... ok\n")
    return parse_log(raw) == CRYPTO_IDS

def valid(root,receipt,stage):
    try:
        root=Path(root);ptr=receipt["current_stage_renewal"]
        if ptr.get("path")==INTEGRATED:
            return integrated_valid(root,receipt,stage)
        if set(ptr)!={"path","sha256"} or ptr["path"]!=CURRENT:return False
        if (root/CURRENT).is_symlink() or sha(root/CURRENT)!=ptr["sha256"]:return False
        if (root/OLD_RECEIPT).is_symlink() or sha(root/OLD_RECEIPT)!=OLD_HASH:return False
        old=json.loads((root/OLD_RECEIPT).read_text());e=json.loads((root/CURRENT).read_text())
        if not closure(root,old,receipt):return False
        if (e["schema"]!="oem-maintenance-stage-renewal.v1" or e["historical_receipt_sha256"]!=OLD_HASH
            or e["historical_crypto_reused"] is not True or e["fresh_crypto_run"] is not False
            or e["flash_allowed"] is not False or e["hardware_uat"]!="not_run"
            or e["source_sha256"]!=receipt["source_sha256"]
            or e["stage"]!=stage or e["source"]["commit"]!=receipt["source_base_commit"]
            or e["run"]["headSha"]!=e["source"]["commit"] or e["run"]["status"]!="completed"
            or e["run"]["conclusion"]!="success"):return False
        interlock=(receipt["source_sha256"].get(PROOF),receipt["source_sha256"].get("rebuild/oem-updated/stage_variant.py"))==INTERLOCK_PAIR
        if interlock:
            if e.get("shard")!=1 or e["run"]["databaseId"]!=49704192471 or e["source"]["commit"]!="1000748d932bb5272a939a7251acda1a685e40ea":return False
            job,step="maintenance (1)","Renew only exact registered scopes in this shard"
        else:
            if "shard" in e:return False
            job,step="passive-renewal","Revalidate only pending registered passive scope batches"
        jobs=[j for j in e["run"]["jobs"] if j["name"]==job and j["status"]=="completed" and j["conclusion"]=="success"]
        if len(jobs)!=1 or not any(s["name"]==step and s["status"]=="completed" and s["conclusion"]=="success" for s in jobs[0]["steps"]):return False
        if set(e["batches"])!={STAGED_LOG,EXTRA}:return False
        for name,ids,marker in ((STAGED_LOG,[STAGE_ID],"EXACT_MAINTENANCE_STAGE=PASS; VERIFY_ONLY_UI=PASS; BROWSER_UAT=NOT_RUN"),(EXTRA,[MOCK_ID],"EXACT_VERIFY_BOUNDARY=PASS; REAL_CRYPTO=NOT_RUN; INSTALL=NOT_RUN")):
            b=e["batches"][name];meta=b["checkpoint"];identity=meta["identity"];raw=b["raw"]
            if (identity["source"]!=e["source"] or identity["stage"]!=stage or identity["mode"]!="native"
                or identity["flash_allowed"] is not False or identity["ids"]!=ids or meta["ids"]!=ids
                or meta["exit_code"]!=0 or b["key"]!=canonical(identity)
                or meta["log_sha256"]!=hashlib.sha256(raw.encode()).hexdigest()
                or b["attempt"]!={"exit_code":0,"ids":ids,"identity":identity}
                or parse_log(raw)!=ids or marker not in raw.splitlines()):return False
            if name==STAGED_LOG and meta["log_sha256"]!=receipt["logs"][STAGED_LOG]:return False
        return True
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False
