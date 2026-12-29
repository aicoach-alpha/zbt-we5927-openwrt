"""Fail closed before expensive compilation; inventory comes from verified OEM staging."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path
from exact_stage_receipt import PROOF as CURRENT_STAGE, valid as exact_stage_valid, matches_package, REFERENCE as PINNED_OEM_REFERENCE
from client_inventory_review import OPS as CLIENT_READ_OPS, review_valid as client_inventory_review_valid
from wifi_regulatory_review import OP as REGULATORY_OP, review_valid as regulatory_review_valid
from wifi_observation_review import OP as WIFI_OBSERVATION_OP, review_valid as wifi_observation_review_valid
from uplink_read_review import OPS as UPLINK_READ_OPS, review_valid as uplink_read_review_valid
from openvpn_observation_review import OP as OPENVPN_OBSERVATION_OP, review_valid as openvpn_observation_review_valid
from legacy_read_review import OPS as LEGACY_READ_OPS, review_valid as legacy_read_review_valid
from policy_read_review import OPS as POLICY_READ_OPS, review_valid as policy_read_review_valid
from legacy_write_review import OPS as LEGACY_WRITE_OPS, review_valid as legacy_write_review_valid
from policy_write_review import OPS as POLICY_WRITE_OPS, review_valid as policy_write_review_valid
from wifi_write_review import OPS as WIFI_WRITE_OPS, review_valid as wifi_write_review_valid
from release_maintenance_review import OPS as RELEASE_MAINTENANCE_OPS, review_valid as release_maintenance_review_valid
from image_identity import parse_metadata
from integrated_component_review import verified as integrated_component_reviews

REQUIRED_GATES = {"lte_policy_parity", "full_ui_integration", "security_regression",
                  "native_service_integration", "release_signing_preflight"}

def check(manifest, acceptance):
    if manifest.get("reference_sha256") != acceptance.get("reference_sha256"):
        raise ValueError("OEM reference mismatch")
    actual = set(manifest["operations"])
    entries = acceptance["operations"]
    if len(actual) != 158 or set(entries) != actual:
        raise ValueError("operation inventory mismatch")
    counts = collections.Counter(row["state"] for row in entries.values())
    blocked = []
    for op, row in entries.items():
        state = row["state"]
        # Denying an unsafe/nonexistent hardware feature must be reviewed and
        # its UI disabled and negative behavior tested, not silently counted.
        if state == "REVIEWED_DISABLED_PASS" and op not in DISABLED_SOURCE_OPS:
            blocked.append(op)
            continue
        if state not in {"FUNCTIONAL_PASS", "REVIEWED_DISABLED_PASS"} or not row.get("evidence") or row.get("limitations") or row.get("release_limitations") or row.get("candidate_review"):
            blocked.append(op)
    gates = acceptance["additional_gates"]
    if set(gates) != REQUIRED_GATES:
        raise ValueError("additional acceptance gate inventory mismatch")
    missing = sorted(k for k, v in gates.items() if v is not True)
    return counts, blocked, missing

# A lab build is needed before full integrated testing is possible.
# Candidate source review is separate from functional/release acceptance.
CANDIDATE_GATES = {
    "required_features_implemented", "unsupported_ui_handled",
    "dependencies_and_target_reviewed", "security_and_rollback_reviewed",
}

REVIEWED_RETIRED_OPS = {"mesh_botton", "set_disk", "set_port",
    "config_ss_redir", "config_ss_tunnel_dns", "config_ss_tunnel_server",
    "enable_mptcp_set", "url_upgrade"}
# Board limitations, retired vendor entry points, and their reviewed native replacements.
DISABLED_SOURCE_OPS = REVIEWED_RETIRED_OPS | {
    "activate_ngrokc", "get_cloud_login", "set_cloud_login", "get_ac_info",
    "set_ac_info", "get_ac_switch", "set_ac_switch", "bootflag", "setbootflag",
    "getWiFi5", "setWiFi5", "setWiFi5_nocommit", "get_wifi_guest5", "set_wifi_guest5",
    "change_password_nocommit", "setWiFi2_nocommit", "set_wan_config_nocommit",
    "guide_commit", "send_at", "set_imei", "get_gps", "get_voice", "set_voice",
    "set_samba_info",
}
RETIRED_REVIEW_SCHEMA = "oem-retired-actions-source-review.v1"
REVIEW_SOURCE_FILES = {
    CURRENT_STAGE,
    "rebuild/oem-updated/backend/webapi", "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/frontend/menu_policy.py",
    "scripts/tests/test_oem_retired_actions.py", "scripts/tests/test_oem_module_status.py",
    "scripts/tests/test_oem_menu_policy.py",
    "rebuild/oem-updated/frontend/legacy_request_audit.py",
    "rebuild/oem-updated/frontend/smb-view.js",
    "scripts/tests/test_oem_retired_staged_review.py",
}
REVIEW_LOGS = {
    "docs/oem-source-acceptance/retired-actions-20261228/retired-actions.txt": 2,
    "docs/oem-source-acceptance/local-ui-20261228/module-status.txt": 16,
    "docs/oem-source-acceptance/retired-actions-20261228/menu-policy.txt": 1,
    "docs/oem-source-acceptance/retired-actions-20261228/staged-review.txt": 1,
}
REVIEW_SOURCE_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py"})

def retired_review_valid(op, row, reference, root=None):
    """Only source-level denial, never a substitute for browser or release UAT."""
    if (op not in REVIEWED_RETIRED_OPS or row.get("state") != "SOURCE_DISABLED_REVIEWED"
            or row.get("candidate_review") != RETIRED_REVIEW_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/retired-actions-source-review.json").read_text())
        if (r["schema"] != RETIRED_REVIEW_SCHEMA or r["reference_sha256"] != reference
                or set(r["operations"]) != REVIEWED_RETIRED_OPS
                or r["scope"] != "source_disabled_only"
                or r["hardware_uat"] != "not_run" or r["browser_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != REVIEW_SOURCE_FILES
                or set(r["logs"]) != set(REVIEW_LOGS)):
            return False
        for name, digest in (r["source_sha256"] | r["logs"]).items():
            path = root/name
            if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                return False
        if not staged_logs_match(root, REVIEW_LOGS, "docs/oem-source-acceptance/retired-actions-20261228/staged-review.txt", r):
            return False
        return (
            "EXACT_VENDOR_RETIRED_ACTION_ANCHORS=3/3; PATCHED_JS_SYNTAX=3/3; BROWSER_UAT=NOT_RUN" in (root/next(iter(REVIEW_LOGS))).read_text()
            and "RETIRED_LITERAL_AUDIT=9/9; SIX_RAW_TOKENS_ABSENT=6/6; SMB_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN" in
            (root/"docs/oem-source-acceptance/retired-actions-20261228/staged-review.txt").read_text()
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False

LOCAL_UI_OPS = {"language_get":"SOURCE_COMPLETE", "language_set":"SOURCE_COMPLETE",
                "set_samba_info":"SOURCE_DISABLED_REVIEWED"}
LOCAL_UI_SCHEMA = "oem-local-ui-source-review.v1"
LOCAL_UI_FILES = {CURRENT_STAGE, 'scripts/tests/test_oem_staged_local_language.py', 'rebuild/oem-updated/exact_stage_receipt.py', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/smb-view.js', 'scripts/tests/test_oem_smb_view.py', 'rebuild/oem-updated/stage_variant.py', 'scripts/tests/test_oem_module_status.py', 'scripts/tests/test_oem_language_view.py', 'scripts/tests/test_oem_local_ui_source_review.py'}
LOCAL_UI_LOGS = {'docs/oem-source-acceptance/local-ui-20261228/local_ui_source_review.txt': 1, 'docs/oem-source-acceptance/local-ui-20261228/language_view.txt': 1, 'docs/oem-source-acceptance/local-ui-20261228/smb_view.txt': 1, 'docs/oem-source-acceptance/local-ui-20261228/module-status.txt': 16, 'docs/oem-source-acceptance/local-ui-20261228/staged_local_language.txt': 2}
LOCAL_UI_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py"})

def local_ui_review_valid(op, row, reference, root=None):
    if (op not in LOCAL_UI_OPS or row.get("state") != LOCAL_UI_OPS[op]
            or row.get("candidate_review") != LOCAL_UI_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/local-ui-source-review.json").read_text())
        if (r["schema"] != LOCAL_UI_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != LOCAL_UI_OPS
                or r["scope"] != "local_preference_and_disabled_editor_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != LOCAL_UI_FILES
                or set(r["logs"]) != set(LOCAL_UI_LOGS)):
            return False
        for name, digest in (r["source_sha256"] | r["logs"]).items():
            path = root/name
            if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                return False
        if not staged_logs_match(root, LOCAL_UI_LOGS, "docs/oem-source-acceptance/local-ui-20261228/staged_local_language.txt", r):
            return False
        return "EXACT_LOCAL_UI_SOURCE=PASS; LANGUAGE=2; SMB_EDITORS=2; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/local-ui-20261228/local_ui_source_review.txt").read_text()
    except (OSError, ValueError, KeyError, TypeError):
        return False

def staged_logs_match(root, counts, stage_log, receipt):
    from passive_stage_replay import parse_log
    proof = json.loads((root / CURRENT_STAGE).read_bytes())
    if (receipt["source_sha256"][CURRENT_STAGE] != hashlib.sha256((root / CURRENT_STAGE).read_bytes()).hexdigest()
            or proof["source_stage_sha256"] != receipt["source_sha256"]["rebuild/oem-updated/stage_variant.py"]):
        return False
    manifest_line = "STAGED_MANIFEST_SHA256=" + proof["manifest_sha256"]
    from stage_inventory_digest import inventory_digest
    inventory_line = "STAGED_INVENTORY_SHA256=" + inventory_digest(proof["files"])
    lines = (root / stage_log).read_text().splitlines()
    manifests = [line for line in lines if line.startswith("STAGED_MANIFEST_SHA256=")]
    inventories = [line for line in lines if line.startswith("STAGED_INVENTORY_SHA256=")]
    return (manifests == [manifest_line] and inventories == [inventory_line]
            and all(len(parse_log((root / name).read_text())) == count for name, count in counts.items()))

FIRMWARE_TRAFFIC_OPS = {'get_sys_version': 'SOURCE_COMPLETE', 'online_upgrade_check': 'SOURCE_COMPLETE', 'get_days_traffic': 'SOURCE_COMPLETE', 'refresh_days_traffic': 'SOURCE_COMPLETE'}
FIRMWARE_TRAFFIC_SCHEMA = "oem-firmware-traffic-source-review.v1"
FIRMWARE_TRAFFIC_FILES = set(['rebuild/oem-updated/stage_variant.py', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/verify-only.sh', 'rebuild/oem-updated/frontend/firmware-view.js', 'rebuild/oem-updated/frontend/traffic-view.js', 'scripts/tests/test_oem_firmware_traffic_source_review.py', 'scripts/tests/test_owner_24x7_observability_native.py', 'scripts/tests/test_oem_traffic_view.py', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_verify_boundary.py', 'scripts/tests/test_oem_module_status.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-observe', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-observe-rpc', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-observe-acl.json'])
FIRMWARE_TRAFFIC_LOGS = {'docs/oem-source-acceptance/firmware-traffic-20261228/components.txt': 2, 'docs/oem-source-acceptance/firmware-traffic-20261228/native.txt': 1, 'docs/oem-source-acceptance/firmware-traffic-20261228/traffic.txt': 2, 'docs/oem-source-acceptance/firmware-traffic-20261228/version.txt': 1, 'docs/oem-source-acceptance/firmware-traffic-20261228/adapter.txt': 1, 'docs/oem-source-acceptance/firmware-traffic-20261228/verify.txt': 2, 'docs/oem-source-acceptance/firmware-traffic-20261228/denial.txt': 1}
FIRMWARE_TRAFFIC_FILES.add(CURRENT_STAGE)
FIRMWARE_TRAFFIC_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py"})
FIRMWARE_TRAFFIC_FILES.add("scripts/tests/test_oem_catalog_traffic_staged.py")
FIRMWARE_TRAFFIC_LOGS["docs/oem-source-acceptance/firmware-traffic-20261228/staged.txt"] = 1

def firmware_traffic_review_valid(op, row, reference, root=None):
    if (op not in FIRMWARE_TRAFFIC_OPS or row.get("state") != FIRMWARE_TRAFFIC_OPS[op]
            or row.get("candidate_review") != FIRMWARE_TRAFFIC_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/firmware-traffic-source-review.json").read_text())
        if (r["schema"] != FIRMWARE_TRAFFIC_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != FIRMWARE_TRAFFIC_OPS
                or r["scope"] != "firmware_catalog_denial_and_observed_traffic_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != FIRMWARE_TRAFFIC_FILES
                or set(r["logs"]) != set(FIRMWARE_TRAFFIC_LOGS)):
            return False
        from scoped_stage_receipt import FIRMWARE_TRAFFIC, dependencies_valid
        if not dependencies_valid(root,r,reference,FIRMWARE_TRAFFIC):
            return False
        if not staged_logs_match(root, FIRMWARE_TRAFFIC_LOGS, "docs/oem-source-acceptance/firmware-traffic-20261228/staged.txt", r):
            return False
        return "EXACT_FIRMWARE_TRAFFIC_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/firmware-traffic-20261228/components.txt").read_text()
    except (OSError, ValueError, KeyError, TypeError):
        return False

MONITOR_OPS = {'get_port': 'SOURCE_COMPLETE', 'get_network_topology': 'SOURCE_COMPLETE', 'get_wan_traffic': 'SOURCE_COMPLETE', 'get_lan_status': 'SOURCE_COMPLETE', 'get_wan_status': 'SOURCE_COMPLETE'}
MONITOR_SCHEMA = "oem-monitor-source-review.v1"
MONITOR_FILES = set(['rebuild/oem-updated/stage_variant.py', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/home-adapter.sh', 'scripts/tests/test_oem_topology_reads.py', 'scripts/tests/test_oem_monitor_reads.py', 'scripts/tests/test_oem_monitor_source_review.py', 'scripts/tests/test_oem_home_parallel.py', 'scripts/tests/test_oem_module_status.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json'])
MONITOR_LOGS = {'docs/oem-source-acceptance/monitor-20261228/topology.txt': 1, 'docs/oem-source-acceptance/monitor-20261228/monitor.txt': 1, 'docs/oem-source-acceptance/monitor-20261228/source.txt': 2, 'docs/oem-source-acceptance/monitor-20261228/home.txt': 1}
MONITOR_FILES.update({'scripts/tests/test_oem_interface_status_view.py', 'rebuild/oem-updated/frontend/interface-status-methods.js', 'scripts/tests/test_oem_monitor_staged.py'})
MONITOR_LOGS.update({'docs/oem-source-acceptance/monitor-20261228/interface-status.txt': 1, 'docs/oem-source-acceptance/monitor-20261228/staged-status.txt': 1})
MONITOR_FILES.add(CURRENT_STAGE)
MONITOR_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py"})

def monitor_components_match(text, files):
    names = ("chunk-2d22c110.8a7728fb.js", "chunk-4f3e33ae.e79f6535.js", "home.5db31f8c.js")
    expected = sorted(f"COMPONENT_SHA256 {name} {files['files/www/assets/js/' + name]}" for name in names)
    observed = sorted(line for line in text.splitlines() if line.startswith("COMPONENT_SHA256 "))
    return observed == expected


def monitor_review_valid(op, row, reference, root=None):
    if (op not in MONITOR_OPS or row.get("state") != MONITOR_OPS[op]
            or row.get("candidate_review") != MONITOR_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/monitor-source-review.json").read_text())
        if (r["schema"] != MONITOR_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != MONITOR_OPS or r["scope"] != "read_only_monitoring_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != MONITOR_FILES or set(r["logs"]) != set(MONITOR_LOGS)):
            return False
        from scoped_stage_receipt import MONITOR, dependencies_valid
        if not dependencies_valid(root,r,reference,MONITOR):
            return False
        if not staged_logs_match(root, MONITOR_LOGS, "docs/oem-source-acceptance/monitor-20261228/staged-status.txt", r):
            return False
        stage_log = (root / "docs/oem-source-acceptance/monitor-20261228/staged-status.txt").read_text()
        files = json.loads((root / CURRENT_STAGE).read_bytes())["files"]
        if not monitor_components_match(stage_log, files):
            return False
        return ("EXACT_DASHBOARD_PATCH=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/monitor-20261228/source.txt").read_text()
                and "STAGED_INTERFACE_MONITOR=2/2; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/monitor-20261228/staged-status.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

BOARD_GUEST_OPS = {'get_web_msg': 'SOURCE_COMPLETE', 'get_wifi_guest': 'SOURCE_COMPLETE'}
BOARD_GUEST_SCHEMA = 'oem-board-guest-source-review.v1'
BOARD_GUEST_FILES = set(['rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/guest-view.js', 'rebuild/oem-updated/frontend/tools.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-guest-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-guest-check', 'scripts/tests/test_guest_live_observation.py', 'scripts/tests/test_oem_board_guest_source_review.py', 'scripts/tests/test_oem_board_radio_reads.py', 'scripts/tests/test_oem_guest_observation_reads.py', 'scripts/tests/test_oem_guest_view.py'])
BOARD_GUEST_LOGS = {'docs/oem-source-acceptance/board-guest-20261228/board.txt': 1, 'docs/oem-source-acceptance/board-guest-20261228/guest-observe.txt': 1, 'docs/oem-source-acceptance/board-guest-20261228/guest-view.txt': 1, 'docs/oem-source-acceptance/board-guest-20261228/guest-native.txt': 1, 'docs/oem-source-acceptance/board-guest-20261228/staged.txt': 1}

BOARD_GUEST_FILES.add(CURRENT_STAGE)
BOARD_GUEST_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py"})

def board_guest_review_valid(op, row, reference, root=None):
    if (op not in BOARD_GUEST_OPS or row.get("state") != BOARD_GUEST_OPS[op]
            or row.get("candidate_review") != BOARD_GUEST_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/board-guest-source-review.json").read_text())
        if (r["schema"] != BOARD_GUEST_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != BOARD_GUEST_OPS
                or r["scope"] != "board_identity_and_guest_observation_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != BOARD_GUEST_FILES
                or set(r["logs"]) != set(BOARD_GUEST_LOGS)):
            return False
        from scoped_stage_receipt import BOARD_GUEST, dependencies_valid
        if not dependencies_valid(root,r,reference,BOARD_GUEST):
            return False
        if not staged_logs_match(root, BOARD_GUEST_LOGS, "docs/oem-source-acceptance/board-guest-20261228/staged.txt", r):
            return False
        return "BOARD_AND_GUEST_STAGED_CONTRACT=2/2; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/board-guest-20261228/staged.txt").read_text()
    except (OSError, ValueError, KeyError, TypeError):
        return False

MANDATORY_READ_OPS = {'get_lan_config': 'SOURCE_COMPLETE', 'get_dhcp_config': 'SOURCE_COMPLETE', 'getAutoreboot': 'SOURCE_COMPLETE', 'get_dhcp_allocation': 'SOURCE_COMPLETE', 'set_dhcp_config': 'SOURCE_COMPLETE', 'set_lan_config': 'SOURCE_COMPLETE'}
MANDATORY_READ_SCHEMA = 'oem-mandatory-read-source-review.v1'
MANDATORY_READ_FILES = set(['rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/schedule-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron.awk', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-dns', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-lan-bounds', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-static-leases', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/cron.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/dns-settings.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/interfaces.js', 'scripts/tests/test_oem_dhcp_read_boundary.py', 'scripts/tests/test_oem_mandatory_read_source_review.py', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_schedule_read_contract.py', 'scripts/tests/test_oem_schedule_transaction_view.py', 'scripts/tests/test_oem_schedule_view.py', 'scripts/tests/test_owner_cron_acceptance.py', 'scripts/tests/test_owner_dhcp_dns_acceptance.py', 'scripts/tests/test_owner_interfaces_acceptance.py', 'scripts/uat/test-cron-host.py', 'scripts/uat/test-interfaces-host.py', 'scripts/uat/test-owner-dhcp-dns.py'])
MANDATORY_READ_LOGS = {'docs/oem-source-acceptance/mandatory-reads-20261201/lan.txt': 2, 'docs/oem-source-acceptance/mandatory-reads-20261201/schedule.txt': 3, 'docs/oem-source-acceptance/mandatory-reads-20261201/staged.txt': 1, 'docs/source-acceptance/interface_wan_lan.txt': 2, 'docs/source-acceptance/dhcp_dns_static_leases.txt': 2, 'docs/source-acceptance/system_cron_scheduler.txt': 3}

MANDATORY_READ_FILES.update({"rebuild/oem-updated/frontend/lan-read-method.js","rebuild/oem-updated/frontend/dhcp-lease-method.js","scripts/tests/test_oem_lan_read_view.py","scripts/tests/test_oem_dhcp_lease_view.py","scripts/tests/test_oem_lease_status_staged.py","docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json","docs/oem-source-acceptance/network36-20261202/stage-delta.json"})
MANDATORY_READ_LOGS.update({"docs/oem-source-acceptance/network36-20261202/frontend.txt":2,"docs/oem-source-acceptance/network36-20261202/lease-read.txt":1,"docs/oem-source-acceptance/network36-20261202/staged.txt":1})
MANDATORY_READ_FILES.update({"rebuild/oem-updated/frontend/dhcp-pool-methods.js","rebuild/oem-updated/frontend/dhcp-pool-save.js","rebuild/oem-updated/backend/write-adapter.sh","scripts/tests/test_oem_dhcp_pool_view.py","scripts/tests/test_oem_dhcp_writes.py","docs/oem-source-acceptance/lan-pool-20261202/stage-delta.json"})
MANDATORY_READ_LOGS.update({"docs/oem-source-acceptance/lan-pool-20261202/pool-ui.txt":1,"docs/oem-source-acceptance/dhcp-reservations-20261201/dhcp.txt":1})
MANDATORY_READ_FILES.update({"scripts/tests/test_oem_lan_write_stage_proof.py","scripts/tests/test_oem_lan_staged_write.py","scripts/tests/test_oem_lan_write_boundary.py","scripts/tests/test_oem_interface_writes.py"})
MANDATORY_READ_LOGS.update({"docs/oem-source-acceptance/lan-write-20261202/adapter.txt":1,"docs/oem-source-acceptance/lan-write-20261202/ui.txt":1,"docs/oem-source-acceptance/lan-write-20261202/staged.txt":1})
MANDATORY_READ_FILES.update({"docs/oem-source-acceptance/combined-20261209/exact-stage.json","rebuild/oem-updated/exact_stage_receipt.py"})
MANDATORY_CURRENT_LOG = "docs/oem-source-acceptance/lan-dhcp-schedule-20261228/current.txt"
def mandatory_read_review_valid(op, row, reference, root=None):
    if (op not in MANDATORY_READ_OPS or row.get("state") != MANDATORY_READ_OPS[op]
            or row.get("candidate_review") != MANDATORY_READ_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/mandatory-read-source-review.json").read_text())
        if (r["schema"] != MANDATORY_READ_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != MANDATORY_READ_OPS
                or r["scope"] != "lan_dhcp_schedule_reads_and_guarded_pool_lan_write_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != MANDATORY_READ_FILES
                or set(r["logs"]) != set(MANDATORY_READ_LOGS) | {MANDATORY_CURRENT_LOG}):
            return False
        from scoped_stage_receipt import MANDATORY, dependencies_valid
        if not dependencies_valid(root,r,reference,MANDATORY):
            return False
        from passive_stage_replay import parse_log
        expected_ids = set()
        for name, count in MANDATORY_READ_LOGS.items():
            ids = parse_log((root / name).read_text())
            if len(ids) != count:
                return False
            expected_ids.update(ids)
        current_ids = parse_log((root / MANDATORY_CURRENT_LOG).read_text())
        if set(current_ids) != expected_ids:
            return False
        return (current_stage_valid(root,r,reference,('files/www/assets/js/chunk-2d22c110.8a7728fb.js', 'files/www/assets/js/chunk-003dfc75.536cfc93.js', 'files/www/assets/js/chunk-2d228ff9.2e04f036.js', 'files/www/cgi-bin/webapi', 'files/usr/libexec/oem-updated/read-only-adapter', 'files/usr/libexec/oem-updated/write-adapter'))
                and "EXACT_MANDATORY_READ_COMPONENTS=3/3; NATIVE_RECEIPTS_REUSED=3/3; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/mandatory-reads-20261201/staged.txt").read_text()
                and "EXACT_LEASE_STATUS_AND_LAN_GUARD=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/network36-20261202/staged.txt").read_text()
                and "EXACT_LAN_WRITE_STAGE=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/lan-write-20261202/staged.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

OPTIONAL_OPS = {'get_ddns': 'SOURCE_COMPLETE', 'get_ddns_stat': 'SOURCE_COMPLETE', 'get_ddns_log': 'SOURCE_COMPLETE', 'get_qos': 'SOURCE_COMPLETE', 'get_qos_status': 'SOURCE_COMPLETE', 'get_openvpn_msg': 'SOURCE_COMPLETE'}
OPTIONAL_SCHEMA = "oem-optional-source-review.v1"
OPTIONAL_FILES = set(['rebuild/oem-updated/stage_variant.py', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/optional-view.js', 'rebuild/oem-updated/frontend/tools.js', 'rebuild/oem-updated/frontend/service_navigation.py', 'scripts/tests/test_oem_optional_view.py', 'scripts/tests/test_oem_optional_reads.py', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_module_status.py', 'scripts/tests/test_oem_optional_native.py', 'scripts/tests/test_oem_optional_writes.py', 'scripts/tests/test_owner_addon_profiles_source.py', 'scripts/tests/test_oem_service_navigation.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-profiles', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-system-admin'])
OPTIONAL_LOGS = {'docs/oem-source-acceptance/optional-20261228/optional.txt': 3, 'docs/oem-source-acceptance/optional-20261228/ddns.txt': 1, 'docs/oem-source-acceptance/optional-20261228/sqm.txt': 1, 'docs/oem-source-acceptance/optional-20261228/openvpn.txt': 1, 'docs/oem-source-acceptance/optional-20261228/ddns-log.txt': 2, 'docs/oem-source-acceptance/optional-20261228/native-addon.txt': 2, 'docs/oem-source-acceptance/optional-20261228/writes.txt': 1, 'docs/oem-source-acceptance/optional-20261228/addon.txt': 2, 'docs/oem-source-acceptance/optional-20261228/navigation.txt': 1}
OPTIONAL_FILES.update({CURRENT_STAGE, "rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py", "scripts/tests/test_oem_optional_controls_staged.py"})
OPTIONAL_LOGS["docs/oem-source-acceptance/optional-20261228/staged.txt"] = 1

def optional_review_valid(op, row, reference, root=None):
    if (op not in OPTIONAL_OPS or row.get("state") != OPTIONAL_OPS[op]
            or row.get("candidate_review") != OPTIONAL_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/optional-source-review.json").read_text())
        if (r["schema"] != OPTIONAL_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != OPTIONAL_OPS or r["scope"] != "native_optional_profile_read_only_ui_source"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != OPTIONAL_FILES or set(r["logs"]) != set(OPTIONAL_LOGS)):
            return False
        from scoped_stage_receipt import OPTIONAL_READ, dependencies_valid
        if not dependencies_valid(root,r,reference,OPTIONAL_READ):
            return False
        if not staged_logs_match(root, OPTIONAL_LOGS, "docs/oem-source-acceptance/optional-20261228/staged.txt", r):
            return False
        log=(root/"docs/oem-source-acceptance/optional-20261228/optional.txt").read_text()
        return "EXACT_OPTIONAL_COMPONENTS=3/3; BROWSER_UAT=NOT_RUN" in log and "STAGED_OPTIONAL_VIEWS=3/3; NATIVE_TARGETS=2/2; BROWSER_UAT=NOT_RUN" in log
    except (OSError, ValueError, KeyError, TypeError):
        return False

OPTIONAL_WRITE_OPS = {'set_ddns': 'SOURCE_COMPLETE', 'set_qos': 'SOURCE_COMPLETE', 'set_qos_status': 'SOURCE_COMPLETE', 'set_openvpn': 'SOURCE_COMPLETE', 'ddns_detection': 'SOURCE_COMPLETE'}
OPTIONAL_WRITE_SCHEMA = 'oem-optional-write-source-review.v1'
OPTIONAL_WRITE_FILES = set(['rebuild/oem-updated/stage_variant.py', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/tools.js', 'rebuild/oem-updated/frontend/optional-view.js', 'rebuild/oem-updated/frontend/legacy_request_audit.py', 'scripts/tests/test_oem_optional_transaction_view.py', 'scripts/tests/test_oem_optional_native.py', 'scripts/tests/test_oem_optional_writes.py', 'scripts/tests/test_oem_discovery_writes.py', 'docs/oem-source-acceptance/optional-writes-20261201/incremental-stage.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-profiles', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-acl.json'])
OPTIONAL_WRITE_LOGS = {'docs/oem-source-acceptance/optional-write-20261228/transaction.txt': 2, 'docs/oem-source-acceptance/optional-write-20261228/native.txt': 2, 'docs/oem-source-acceptance/optional-write-20261228/discovery.txt': 1, 'docs/oem-source-acceptance/optional-write-20261228/writes-reused.txt': 1}
OPTIONAL_WRITE_FILES.update({CURRENT_STAGE, "rebuild/oem-updated/stage_inventory_digest.py", "rebuild/oem-updated/exact_stage_receipt.py", "scripts/tests/test_oem_optional_controls_staged.py"})
OPTIONAL_WRITE_LOGS["docs/oem-source-acceptance/optional-write-20261228/staged.txt"] = 1

def optional_write_review_valid(op, row, reference, root=None):
    if (op not in OPTIONAL_WRITE_OPS or row.get("state") != OPTIONAL_WRITE_OPS[op]
            or row.get("candidate_review") != OPTIONAL_WRITE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/optional-write-source-review.json").read_text())
        if (r["schema"] != OPTIONAL_WRITE_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != OPTIONAL_WRITE_OPS or r["scope"] != "optional_config_transaction_and_lookup_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != OPTIONAL_WRITE_FILES or set(r["logs"]) != set(OPTIONAL_WRITE_LOGS)):
            return False
        from scoped_stage_receipt import OPTIONAL_WRITE, dependencies_valid
        if not dependencies_valid(root,r,reference,OPTIONAL_WRITE):
            return False
        if not staged_logs_match(root, OPTIONAL_WRITE_LOGS, "docs/oem-source-acceptance/optional-write-20261228/staged.txt", r):
            return False
        stage=json.loads((root/"docs/oem-source-acceptance/optional-writes-20261201/incremental-stage.json").read_text())
        return (stage.get("all_other_files_identical") is True and stage.get("full_restage") is False
                and stage.get("flash_allowed") is False
                and stage.get("after")=="3f34cb736f899953bb626ae958476599fb431b927b9b6e109188d7b8c8c8d86a"
                and current_stage_valid(root,r,reference,("files/www/oem-tools/index.html","files/www/oem-tools/tools.js"))
                and json.loads((root/CURRENT_STAGE).read_text())["files"]["files/www/oem-tools/tools.js"]==r["source_sha256"]["rebuild/oem-updated/frontend/tools.js"]
                and "STAGED_OPTIONAL_TRANSACTIONS=5/5; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/optional-write-20261228/transaction.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

LTE_VIEW_OPS = {'get_4g': 'SOURCE_COMPLETE', 'get_module_status': 'SOURCE_COMPLETE', 'get_module_signal': 'SOURCE_COMPLETE', 'get_4g_log': 'SOURCE_COMPLETE', 'set_4g': 'SOURCE_COMPLETE', 'set_4g_sim': 'SOURCE_COMPLETE'}
LTE_VIEW_SCHEMA = 'oem-lte-view-source-review.v1'
LTE_VIEW_FILES = set(['docs/oem-source-acceptance/lte-view-20261201/incremental-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/legacy_request_audit.py', 'rebuild/oem-updated/frontend/lte-poll-methods.js', 'rebuild/oem-updated/frontend/lte-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-lte-policy', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-sim-lock', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-sim-manual', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/owner-controls.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/sim-lock.js', 'scripts/tests/test_lte_coldboot_phase.py', 'scripts/tests/test_lte_recovery_guard.py', 'scripts/tests/test_lte_rndis_identity.py', 'scripts/tests/test_lte_sim_switch_failure.py', 'scripts/tests/test_oem_client_logs.py', 'scripts/tests/test_oem_lte_counter_boundary.py', 'scripts/tests/test_oem_lte_poll_view.py', 'scripts/tests/test_oem_lte_view.py', 'scripts/tests/test_oem_lte_writes.py', 'scripts/tests/test_oem_module_status.py', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_owner_apn_acceptance.py', 'scripts/tests/test_owner_manual_sim_native_acceptance.py', 'scripts/tests/test_owner_manual_sim_source.py', 'scripts/tests/test_sim_unlock.py', 'source/we5927-lte/Makefile', 'source/we5927-lte/files/etc/config/we5927_lte', 'source/we5927-lte/files/usr/sbin/we5927-lte', 'source/we5927-lte/src/we5927-at.c'])
LTE_VIEW_LOGS = {'docs/oem-source-acceptance/lte-view-20261228/lte-ui.txt': 3, 'docs/oem-source-acceptance/lte-view-20261228/poll.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/modem.txt': 16, 'docs/oem-source-acceptance/lte-view-20261228/signal.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/lte-read.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/counter.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/logs.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/writes.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/native-policy.txt': 1, 'docs/oem-source-acceptance/lte-view-20261228/lte_apn_pin_puk.txt': 4, 'docs/oem-source-acceptance/lte-view-20261228/lte_dual_sim_manual.txt': 7, 'docs/oem-source-acceptance/lte-view-20261228/lte_rndis_data.txt': 8}
FULL_DHCP_ROUTE_STAGE = 'docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json'
LTE_VIEW_FILES.add(FULL_DHCP_ROUTE_STAGE)
# Historical incremental proofs remain pinned in their receipts. A combined
# restage is independently bound to every actual package byte, not represented
# as a fictional one-file delta against an old package.
CURRENT_STAGE_FILES = {CURRENT_STAGE, "rebuild/oem-updated/exact_stage_receipt.py"}

def current_stage_valid(root, receipt, reference, components):
    proof = json.loads((root/CURRENT_STAGE).read_text())
    expected=receipt["source_sha256"]["rebuild/oem-updated/stage_variant.py"]
    if exact_stage_valid(proof,expected,reference,components):
        return True
    # Only an already migrated, non-sensitive scope may reuse the exact
    # semantic/output equivalence proof. Historical signed proofs stay pinned.
    from scoped_stage_receipt import SCOPES, STRICT_STAGER_SCOPES
    from stager_equivalence import equivalent_hash
    matches=[s for s in SCOPES if s.name not in STRICT_STAGER_SCOPES
             and (root/s.receipt).is_file() and (root/s.legacy).is_file()
             and json.loads((root/s.legacy).read_text())==receipt]
    if len(matches)!=1:
        return False
    from stage_transition_chain import transition
    from scoped_stage_receipt import valid as scoped_transition_valid
    transitioned=transition(root,receipt,matches[0],reference,proof)
    if (transitioned and not transitioned[1].intersection(components)
        and scoped_transition_valid(root,receipt,reference,matches[0])):
        return exact_stage_valid(proof,hashlib.sha256((root/"rebuild/oem-updated/stage_variant.py").read_bytes()).hexdigest(),reference,components)
    actual=equivalent_hash(root,receipt,reference,proof)
    if actual and exact_stage_valid(proof,actual,reference,components):
        return True
    from passive_stage_replay import ELIGIBLE, scope_valid
    from scoped_stage_receipt import valid as scoped_valid
    scope=matches[0]
    # Never infer acceptance from an impact plan or a package delta alone.
    # The fresh replay, legacy dependencies and scoped adapter must all agree.
    return bool(scope.name in ELIGIBLE
                and scope_valid(root,receipt,scope,reference,proof)
                and scoped_valid(root,receipt,reference,scope)
                and exact_stage_valid(proof,hashlib.sha256((root/"rebuild/oem-updated/stage_variant.py").read_bytes()).hexdigest(),reference,components))

OPTIONAL_WRITE_FILES.update(CURRENT_STAGE_FILES)
LTE_VIEW_FILES.update(CURRENT_STAGE_FILES)
def lte_view_review_valid(op, row, reference, root=None):
    if (op not in LTE_VIEW_OPS or row.get("state") != LTE_VIEW_OPS[op]
            or row.get("candidate_review") != LTE_VIEW_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/lte-view-source-review.json").read_text())
        if (r["schema"] != LTE_VIEW_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != LTE_VIEW_OPS or r["scope"] != "lte_single_action_and_poll_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != LTE_VIEW_FILES or set(r["logs"]) != set(LTE_VIEW_LOGS)):
            return False
        from scoped_stage_receipt import LTE, dependencies_valid
        if not dependencies_valid(root,r,reference,LTE):
            return False
        from passive_stage_replay import parse_log
        for name, count in LTE_VIEW_LOGS.items():
            if len(parse_log((root / name).read_text())) != count:
                return False
        log=(root/"docs/oem-source-acceptance/lte-view-20261228/lte-ui.txt").read_text()
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-bcfb963a.0b89faf7.js",
                    "files/www/assets/js/chunk-1ef12905.aa3de63a.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/read-only-adapter",
                    "files/usr/libexec/oem-updated/write-adapter"))
                and "EXACT_LTE_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN" in log
                and "STAGED_LTE_COMPONENTS=2/2; SHARED_POLL_HELPER=PASS; BROWSER_UAT=NOT_RUN" in log)
    except (OSError, ValueError, KeyError, TypeError):
        return False

DHCP_RESERVATION_OPS = {'get_static_dhcp': 'SOURCE_COMPLETE', 'delete_static_dhcp': 'SOURCE_COMPLETE', 'set_static_dhcp': 'SOURCE_COMPLETE'}
DHCP_RESERVATION_SCHEMA = 'oem-dhcp-reservation-source-review.v1'
DHCP_RESERVATION_FILES = set(['docs/oem-source-acceptance/dhcp-reservations-20261201/staged-proof.json', 'docs/oem-source-acceptance/lte-view-20261201/incremental-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-dns', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-lan-bounds', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-static-leases', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/dns-settings.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'scripts/tests/test_oem_dhcp_staged_transactions.py', 'scripts/tests/test_oem_dhcp_writes.py', 'scripts/tests/test_oem_native_reuse.py', 'scripts/tests/test_owner_dhcp_dns_acceptance.py', 'scripts/uat/test-owner-dhcp-dns.py'])
DHCP_RESERVATION_LOGS = {'docs/oem-source-acceptance/dhcp-reservation-20261228/dhcp-read.txt': 1, 'docs/oem-source-acceptance/dhcp-reservation-20261228/dhcp.txt': 1, 'docs/oem-source-acceptance/dhcp-reservation-20261228/dhcp-ui.txt': 1, 'docs/oem-source-acceptance/dhcp-reservation-20261228/dhcp_dns_static_leases.txt': 2}
DHCP_RESERVATION_FILES.update({FULL_DHCP_ROUTE_STAGE, "rebuild/oem-updated/frontend/dhcp-reservation-methods.js", "scripts/tests/test_oem_dhcp_reservation_refresh.py"})
DHCP_RESERVATION_LOGS["docs/oem-source-acceptance/dhcp-reservation-20261228/frontend.txt"]=2
DHCP_RESERVATION_FILES.add("scripts/tests/test_oem_dhcp_staged_add.py")
DHCP_RESERVATION_LOGS["docs/oem-source-acceptance/dhcp-reservation-20261228/add-ui.txt"]=1
DHCP_RESERVATION_FILES.update(CURRENT_STAGE_FILES)
DHCP_RESERVATION_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def dhcp_reservation_review_valid(op, row, reference, root=None):
    if (op not in DHCP_RESERVATION_OPS or row.get("state") != DHCP_RESERVATION_OPS[op]
            or row.get("candidate_review") != DHCP_RESERVATION_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/dhcp-reservation-source-review.json").read_text())
        if (r["schema"] != DHCP_RESERVATION_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != DHCP_RESERVATION_OPS
                or r["scope"] != "dhcp_reservation_read_add_and_guarded_delete_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != DHCP_RESERVATION_FILES
                or set(r["logs"]) != set(DHCP_RESERVATION_LOGS)):
            return False
        from scoped_stage_receipt import DHCP_RESERVATION, dependencies_valid
        if not dependencies_valid(root,r,reference,DHCP_RESERVATION):
            return False
        if not staged_logs_match(root, DHCP_RESERVATION_LOGS, "docs/oem-source-acceptance/dhcp-reservation-20261228/add-ui.txt", r):
            return False
        return (current_stage_valid(root,r,reference,('files/www/assets/js/chunk-003dfc75.536cfc93.js', 'files/www/cgi-bin/webapi', 'files/usr/libexec/oem-updated/read-only-adapter', 'files/usr/libexec/oem-updated/write-adapter'))
                and 'EXACT_DHCP_ADD_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN' in (root/'docs/oem-source-acceptance/dhcp-reservation-20261228/add-ui.txt').read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False


ROUTE_READ_OPS = {'get_static_route': 'SOURCE_COMPLETE'}
ROUTE_READ_SCHEMA = 'oem-route-read-source-review.v1'
ROUTE_READ_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/route-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-routes', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-routes-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/routes.js', 'scripts/tests/test_oem_policy_reads.py', 'scripts/tests/test_oem_route_staged_read.py', 'scripts/tests/test_owner_routes_acceptance.py', 'scripts/uat/test-routes-host.py'])
ROUTE_READ_LOGS = {'docs/oem-source-acceptance/route-read-20261228/staged.txt': 1, 'docs/oem-source-acceptance/route-read-20261228/adapter.txt': 1, 'docs/oem-source-acceptance/route-read-20261228/static_routes_policy.txt': 2}
ROUTE_READ_FILES.update(CURRENT_STAGE_FILES)
ROUTE_READ_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def route_read_review_valid(op, row, reference, root=None):
    if (op not in ROUTE_READ_OPS or row.get("state") != ROUTE_READ_OPS[op]
            or row.get("candidate_review") != ROUTE_READ_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/route-read-source-review.json").read_text())
        if (r["schema"] != ROUTE_READ_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != ROUTE_READ_OPS
                or r["scope"] != "configured_ipv4_route_inventory_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != ROUTE_READ_FILES
                or set(r["logs"]) != set(ROUTE_READ_LOGS)):
            return False
        from scoped_stage_receipt import ROUTE_READ, dependencies_valid
        if not dependencies_valid(root,r,reference,ROUTE_READ):
            return False
        if not staged_logs_match(root, ROUTE_READ_LOGS, "docs/oem-source-acceptance/route-read-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,('files/www/assets/js/chunk-f4abe284.0366174d.js', 'files/www/cgi-bin/webapi', 'files/usr/libexec/oem-updated/read-only-adapter'))
                and 'EXACT_ROUTE_READ_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN' in (root/'docs/oem-source-acceptance/route-read-20261228/staged.txt').read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

MAINTENANCE_OPS = {'sysupgrade_upload_file': 'SOURCE_COMPLETE', 'setAutoreboot': 'SOURCE_COMPLETE', 'reboot': 'SOURCE_COMPLETE'}
MAINTENANCE_SCHEMA = 'oem-maintenance-source-review.v1'
MAINTENANCE_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-source-acceptance/maintenance-20261201/stage-and-candidate.json', 'rebuild/oem-updated/backend/verify-only.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/firmware-view.js', 'rebuild/oem-updated/frontend/schedule-view.js', 'rebuild/oem-updated/frontend/tools.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-cron.awk', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-system-admin', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-update-policy', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-verify-image', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/app.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/cron.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'scripts/tests/test_oem_maintenance_staged.py', 'scripts/tests/test_oem_manual_reboot.py', 'scripts/tests/test_oem_reboot_ui.py', 'scripts/tests/test_oem_schedule_transaction_view.py', 'scripts/tests/test_oem_signed_upload.py', 'scripts/tests/test_oem_system_writes.py', 'scripts/tests/test_owner_cron_acceptance.py', 'scripts/tests/test_veci_single_firmware_update_ui.py', 'scripts/tests/test_veci_update_policy.py', 'scripts/tests/test_verify_veci_image.py', 'scripts/uat/test-cron-host.py'])
MAINTENANCE_LOGS = {'docs/source-acceptance/system_cron_scheduler.txt': 3, 'docs/source-acceptance/system_manual_sysupgrade.txt': 7, 'docs/oem-source-acceptance/maintenance-20261209/real-upload.txt': 1, 'docs/oem-source-acceptance/maintenance-20261209/schedule.txt': 1, 'docs/oem-source-acceptance/maintenance-20261209/system.txt': 2, 'docs/oem-source-acceptance/maintenance-20261209/reboot-ui.txt': 1, 'docs/oem-source-acceptance/maintenance-20261209/reboot-native.txt': 3, 'docs/oem-source-acceptance/maintenance-20261209/staged-current.txt': 1}
MAINTENANCE_FILES.update(CURRENT_STAGE_FILES | {
    "docs/oem-source-acceptance/maintenance-20261209/current-stage-and-fixture.json",
    "docs/oem-source-acceptance/maintenance-20261209/historical-fixture-report.json",
    "rebuild/veci-v2/trust/1d8759d36251c36c",
})
def maintenance_review_valid(op, row, reference, root=None):
    if (op not in MAINTENANCE_OPS or row.get("state") != MAINTENANCE_OPS[op]
            or row.get("candidate_review") != MAINTENANCE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/maintenance-source-review.json").read_text())
        if (r["schema"] != MAINTENANCE_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != MAINTENANCE_OPS
                or r["scope"] != "verify_only_and_confirmed_maintenance_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != MAINTENANCE_FILES
                or set(r["logs"]) != set(MAINTENANCE_LOGS)):
            return False
        from scoped_stage_receipt import MAINTENANCE, dependencies_valid
        if not dependencies_valid(root,r,reference,MAINTENANCE):
            return False
        for name,count in MAINTENANCE_LOGS.items():
            log=(root/name).read_text()
            if "Ran "+str(count)+" test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        proof=json.loads((root/"docs/oem-source-acceptance/maintenance-20261209/current-stage-and-fixture.json").read_text())
        report_path=root/"docs/oem-source-acceptance/maintenance-20261209/historical-fixture-report.json"
        report=json.loads(report_path.read_text())
        stage=json.loads((root/CURRENT_STAGE).read_text())
        digest="c50f0be70418c9519f4800be6bddd59e70e84c86e60b401b45f48a8d2dda926b"
        commit="f62bed7b8cfa51cfb95ad37f9bfb7db7b02779cd"
        if "current_stage_renewal" in r:
            from maintenance_current_evidence import valid as maintenance_current_valid
            if not maintenance_current_valid(root,r,stage):return False
            stage_binding=True
        else:
            stage_binding=(proof["source_stage_sha256"]==r["source_sha256"]["rebuild/oem-updated/stage_variant.py"] and proof["manifest_sha256"]==stage["manifest_sha256"])
        return (proof["schema"]=="oem-maintenance-current-stage.v1"
                and proof["fixture_role"]=="withdrawn_historical_test_only"
                and proof["fixture_report_sha256"]==hashlib.sha256(report_path.read_bytes()).hexdigest()
                and proof["signature_verified"] is True
                and proof["flash_allowed"] is False and proof["full_restage"] is True
                and proof["sysupgrade_T"]=="mock_only" and proof["physical_recovery"]=="not_tested"
                and proof["signed_sha256"]==report["signed_sha256"]==digest
                and proof["signed_source_commit"]==report["source_commit"]==commit
                and report["flash_authorized"] is False
                and report["image_signature_verified"] is True
                and report["signing_pubkey_fingerprint"]=="1d8759d36251c36c"
                and stage_binding
                and current_stage_valid(root,r,reference,(
                    "files/www/cgi-bin/oem-verify","files/www/cgi-bin/webapi",
                    "files/www/oem-tools/tools.js","files/www/oem-tools/index.html",
                    "files/usr/libexec/oem-updated/write-adapter",
                    "files/www/assets/js/chunk-2d228ff9.2e04f036.js"))
                and ("REAL_SIGNED_UPLOAD_CRYPTO=PASS; COMMIT="+commit+"; SYSUPGRADE_T=MOCK_ONLY; INSTALL_TICKET=ABSENT") in (root/"docs/oem-source-acceptance/maintenance-20261209/real-upload.txt").read_text()
                and "EXACT_MAINTENANCE_STAGE=PASS; VERIFY_ONLY_UI=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/maintenance-20261209/staged-current.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

ROUTE_WRITE_OPS = {'set_static_route': 'SOURCE_COMPLETE'}
ROUTE_WRITE_SCHEMA = 'oem-route-write-source-review.v1'
ROUTE_WRITE_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/route-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-routes', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-routes-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/routes.js', 'scripts/tests/test_oem_policy_reads.py', 'scripts/tests/test_oem_route_staged_read.py', 'scripts/tests/test_oem_route_staged_write.py', 'scripts/tests/test_oem_route_ttl_writes.py', 'scripts/tests/test_oem_route_view.py', 'scripts/tests/test_owner_routes_acceptance.py', 'scripts/uat/test-routes-host.py'])
ROUTE_WRITE_LOGS = {'docs/oem-source-acceptance/route-write-20261228/static_routes_policy.txt': 2, 'docs/oem-source-acceptance/route-write-20261228/staged.txt': 1, 'docs/oem-source-acceptance/route-write-20261228/route-adapter.txt': 2, 'docs/oem-source-acceptance/route-write-20261228/route-ui.txt': 1}
ROUTE_WRITE_FILES.update(CURRENT_STAGE_FILES)
ROUTE_WRITE_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def route_write_review_valid(op, row, reference, root=None):
    if (op not in ROUTE_WRITE_OPS or row.get("state") != ROUTE_WRITE_OPS[op]
            or row.get("candidate_review") != ROUTE_WRITE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/route-write-source-review.json").read_text())
        if (r["schema"] != ROUTE_WRITE_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != ROUTE_WRITE_OPS
                or r["scope"] != "managed_ipv4_route_transaction_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != ROUTE_WRITE_FILES
                or set(r["logs"]) != set(ROUTE_WRITE_LOGS)):
            return False
        from scoped_stage_receipt import ROUTE_WRITE, dependencies_valid
        if not dependencies_valid(root,r,reference,ROUTE_WRITE):
            return False
        if not staged_logs_match(root, ROUTE_WRITE_LOGS, "docs/oem-source-acceptance/route-write-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,('files/www/assets/js/chunk-f4abe284.0366174d.js', 'files/www/cgi-bin/webapi', 'files/usr/libexec/oem-updated/read-only-adapter', 'files/usr/libexec/oem-updated/write-adapter'))
                and 'EXACT_ROUTE_WRITE_COMPONENT=PASS; BROWSER_UAT=NOT_RUN' in (root/'docs/oem-source-acceptance/route-write-20261228/staged.txt').read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

BACKUP_EXPORT_OPS = {'sysupgrade_backup': 'SOURCE_COMPLETE'}
BACKUP_EXPORT_SCHEMA = 'oem-backup-export-source-review.v1'
BACKUP_EXPORT_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'rebuild/oem-updated/frontend/backup-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-restore-check', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-backup', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-restore', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/backup.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'scripts/tests/test_oem_backup_staged_export.py', 'scripts/tests/test_owner_backup_restore_native.py', 'scripts/tests/test_veci_backup_export.py'])
BACKUP_EXPORT_LOGS = {'docs/oem-source-acceptance/backup-export-20261228/system_backup_restore.txt': 5, 'docs/oem-source-acceptance/backup-export-20261228/export.txt': 1, 'docs/oem-source-acceptance/backup-export-20261228/staged.txt': 1}
BACKUP_EXPORT_FILES.add('docs/oem-source-acceptance/restore-20261202/stage-delta.json')
BACKUP_EXPORT_LOGS['docs/oem-source-acceptance/backup-export-20261228/system_backup_restore.txt'] = 6
BACKUP_EXPORT_FILES.update(CURRENT_STAGE_FILES)
BACKUP_EXPORT_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def backup_export_review_valid(op, row, reference, root=None):
    if (op not in BACKUP_EXPORT_OPS or row.get("state") != BACKUP_EXPORT_OPS[op]
            or row.get("candidate_review") != BACKUP_EXPORT_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/backup-export-source-review.json").read_text())
        if (r["schema"] != BACKUP_EXPORT_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != BACKUP_EXPORT_OPS
                or r["scope"] != "authenticated_private_backup_export_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != BACKUP_EXPORT_FILES
                or set(r["logs"]) != set(BACKUP_EXPORT_LOGS)):
            return False
        from scoped_stage_receipt import BACKUP_EXPORT, dependencies_valid
        if not dependencies_valid(root,r,reference,BACKUP_EXPORT):
            return False
        if not staged_logs_match(root, BACKUP_EXPORT_LOGS, "docs/oem-source-acceptance/backup-export-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,('files/www/oem-tools/backup.js', 'files/www/oem-tools/index.html', 'files/www/cgi-bin/veci2-backup', 'files/usr/libexec/oem-updated/shared-backup', 'files/www/assets/js/chunk-153df413.d4aab695.js'))
                and 'EXACT_BACKUP_EXPORT_STAGE=PASS; PRIVATE_DOWNLOAD_FIXTURE=PASS; RESTORE_NOT_ACCEPTED; BROWSER_UAT=NOT_RUN' in (root/'docs/oem-source-acceptance/backup-export-20261228/staged.txt').read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False


POWER_OPS = {'get_wifi_power': 'SOURCE_COMPLETE', 'set_wifi_power': 'SOURCE_COMPLETE'}
POWER_SCHEMA = 'oem-power-source-review.v1'
POWER_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/power-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-wifi', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-wifi-controls', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/app.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/wifi-controls.js', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_power_staged.py', 'scripts/tests/test_oem_power_view.py', 'scripts/tests/test_oem_wifi_writes.py', 'scripts/tests/test_owner_wifi_acceptance.py', 'scripts/uat/test-wifi-controls-host.py', 'scripts/uat/test-wifi-name-host.py'])
POWER_LOGS = {'docs/oem-source-acceptance/power-20261228/staged.txt': 2, 'docs/oem-source-acceptance/power-20261228/read.txt': 1, 'docs/oem-source-acceptance/power-20261228/wifi_ap_2g.txt': 4}
POWER_FILES.update(CURRENT_STAGE_FILES)
POWER_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "scripts/tests/test_oem_power_staged.py"})
def power_review_valid(op, row, reference, root=None):
    if (op not in POWER_OPS or row.get("state") != POWER_OPS[op]
            or row.get("candidate_review") != POWER_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/power-source-review.json").read_text())
        if (r["schema"] != POWER_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != POWER_OPS
                or r["scope"] != "configured_wifi_power_next_boot_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != POWER_FILES
                or set(r["logs"]) != set(POWER_LOGS)):
            return False
        from scoped_stage_receipt import POWER, dependencies_valid
        if not dependencies_valid(root,r,reference,POWER):
            return False
        if not staged_logs_match(root, POWER_LOGS, "docs/oem-source-acceptance/power-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-2d0de517.2890033a.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/read-only-adapter",
                    "files/usr/libexec/oem-updated/write-adapter"))
                and "EXACT_POWER_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/power-20261228/staged.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

RESTORE_OPS = {'sysupgrade_backup_upload': 'SOURCE_COMPLETE', 'sysupgrade_backup_execute': 'SOURCE_COMPLETE'}
RESTORE_SCHEMA = 'oem-restore-source-review.v1'
RESTORE_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-source-acceptance/restore-20261202/stage-delta.json', 'rebuild/oem-updated/frontend/backup-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-restore-check', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-backup', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-restore', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/backup.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'scripts/tests/test_oem_backup_staged_export.py', 'scripts/tests/test_oem_restore_staged.py', 'scripts/tests/test_owner_backup_restore_native.py', 'scripts/tests/test_veci_backup_export.py'])
RESTORE_LOGS = {'docs/oem-source-acceptance/backup-export-20261228/system_backup_restore.txt': 6, 'docs/oem-source-acceptance/restore-20261228/staged.txt': 1}
RESTORE_FILES.update(CURRENT_STAGE_FILES)
RESTORE_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def restore_review_valid(op, row, reference, root=None):
    if (op not in RESTORE_OPS or row.get("state") != RESTORE_OPS[op]
            or row.get("candidate_review") != RESTORE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/restore-source-review.json").read_text())
        if (r["schema"] != RESTORE_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != RESTORE_OPS
                or r["scope"] != "two_phase_restore_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != RESTORE_FILES
                or set(r["logs"]) != set(RESTORE_LOGS)):
            return False
        from scoped_stage_receipt import RESTORE, dependencies_valid
        if not dependencies_valid(root,r,reference,RESTORE):
            return False
        if not staged_logs_match(root, RESTORE_LOGS, "docs/oem-source-acceptance/restore-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,('files/www/oem-tools/backup.js', 'files/www/oem-tools/index.html', 'files/www/cgi-bin/veci2-restore'))
                and 'EXACT_RESTORE_STAGE=PASS; APPLY=MOCK_ONLY; BROWSER_UAT=NOT_RUN' in (root/'docs/oem-source-acceptance/restore-20261228/staged.txt').read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False



WATCHDOG_OPS = {'get_netwatchdog': 'SOURCE_COMPLETE', 'set_netwatchdog': 'SOURCE_COMPLETE'}
WATCHDOG_SCHEMA = 'oem-watchdog-source-review.v1'
WATCHDOG_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-source-acceptance/lte-view-20261201/incremental-stage.json', 'docs/oem-source-acceptance/network35-20261202/stage-delta.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/backend/write-adapter.sh', 'rebuild/oem-updated/frontend/dhcp-lease-method.js', 'rebuild/oem-updated/frontend/legacy_request_audit.py', 'rebuild/oem-updated/frontend/lte-poll-methods.js', 'rebuild/oem-updated/frontend/lte-view.js', 'rebuild/oem-updated/frontend/watchdog-view.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-lte-policy', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-sim-lock', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-sim-manual', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/owner-controls.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/sim-lock.js', 'scripts/tests/test_lte_coldboot_phase.py', 'scripts/tests/test_lte_recovery_guard.py', 'scripts/tests/test_lte_rndis_identity.py', 'scripts/tests/test_lte_sim_switch_failure.py', 'scripts/tests/test_oem_client_logs.py', 'scripts/tests/test_oem_dhcp_lease_view.py', 'scripts/tests/test_oem_lte_counter_boundary.py', 'scripts/tests/test_oem_lte_poll_view.py', 'scripts/tests/test_oem_lte_view.py', 'scripts/tests/test_oem_lte_writes.py', 'scripts/tests/test_oem_module_status.py', 'scripts/tests/test_oem_network35_staged.py', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_watchdog_view.py', 'scripts/tests/test_owner_apn_acceptance.py', 'scripts/tests/test_owner_manual_sim_native_acceptance.py', 'scripts/tests/test_owner_manual_sim_source.py', 'scripts/tests/test_sim_unlock.py', 'source/we5927-lte/Makefile', 'source/we5927-lte/files/etc/config/we5927_lte', 'source/we5927-lte/files/usr/sbin/we5927-lte', 'source/we5927-lte/src/we5927-at.c'])
WATCHDOG_LOGS = {'docs/oem-source-acceptance/watchdog-20261228/staged.txt': 1, 'docs/oem-source-acceptance/watchdog-20261228/read.txt': 2, 'docs/oem-source-acceptance/watchdog-20261228/writes.txt': 1, 'docs/oem-source-acceptance/watchdog-20261228/native-policy.txt': 1}
WATCHDOG_FILES.update(CURRENT_STAGE_FILES)
WATCHDOG_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
def watchdog_review_valid(op, row, reference, root=None):
    if (op not in WATCHDOG_OPS or row.get("state") != WATCHDOG_OPS[op]
            or row.get("candidate_review") != WATCHDOG_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/watchdog-source-review.json").read_text())
        if (r["schema"] != WATCHDOG_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != WATCHDOG_OPS
                or r["scope"] != "native_lte_monitor_interval_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != WATCHDOG_FILES
                or set(r["logs"]) != set(WATCHDOG_LOGS)):
            return False
        from scoped_stage_receipt import WATCHDOG, dependencies_valid
        if not dependencies_valid(root,r,reference,WATCHDOG):
            return False
        if not staged_logs_match(root, WATCHDOG_LOGS, "docs/oem-source-acceptance/watchdog-20261228/staged.txt", r):
            return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-cf453918.561907ef.js",
                    "files/www/assets/js/chunk-003dfc75.536cfc93.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/read-only-adapter",
                    "files/usr/libexec/oem-updated/write-adapter"))
                and "EXACT_WATCHDOG_LEASE_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/watchdog-20261228/staged.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

SESSION_OPS = {'login': 'SOURCE_COMPLETE', 'logout': 'SOURCE_COMPLETE', 'long_link': 'SOURCE_COMPLETE'}
SESSION_SCHEMA = 'oem-memory-session-source-review.v1'
SESSION_FILES = set(['rebuild/oem-updated/stage_variant.py', 'rebuild/oem-updated/backend/webapi', 'scripts/tests/test_oem_session_memory.py', 'scripts/tests/test_oem_session_diagnostic.py', 'scripts/tests/test_oem_password_lock.py', 'scripts/tests/test_oem_cgi_routes.py', 'docs/oem-session-candidate-20261202/full-stage-proof.json', 'docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json'])
SESSION_FILES.update(('rebuild/oem-updated/frontend/password-dialog-methods.js', 'docs/oem-source-acceptance/password-integration-20261203/stage-delta.json'))
SESSION_LOGS = {'docs/oem-source-acceptance/session-20261228/session-final.txt': 4, 'docs/oem-source-acceptance/session-20261228/session_diagnostic.txt': 3, 'docs/oem-source-acceptance/session-20261228/password_lock.txt': 2, 'docs/oem-source-acceptance/session-20261228/cgi_routes.txt': 2}
SESSION_FILES.update(CURRENT_STAGE_FILES)
def session_review_valid(op, row, reference, root=None):
    if (op not in SESSION_OPS or row.get("state") != SESSION_OPS[op]
            or row.get("candidate_review") != SESSION_SCHEMA or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/session-source-review.json").read_text())
        if (r["schema"] != SESSION_SCHEMA or r["reference_sha256"] != reference
                or r["operations"] != SESSION_OPS or r["scope"] != "memory_only_native_session_source_only"
                or r["browser_uat"] != "not_run" or r["hardware_uat"] != "not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"]) != SESSION_FILES or set(r["logs"]) != set(SESSION_LOGS)):
            return False
        from scoped_stage_receipt import SESSION, dependencies_valid
        if not dependencies_valid(root,r,reference,SESSION):
            return False
        for name,count in SESSION_LOGS.items():
            log=(root/name).read_text()
            if "Ran "+str(count)+" test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/app.d4300432.js",
                    "files/www/cgi-bin/webapi"))
                and "EXACT_STAGED_SESSION=PASS; GATEWAY_EXACT=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/session-20261228/session-final.txt").read_text())
    except (OSError, ValueError, KeyError, TypeError):
        return False

SURVEY_SCHEMA = 'oem-survey-source-review.v1'
SURVEY_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-source-acceptance/survey-review-20261203/exact-stage.json', 'docs/oem-source-acceptance/survey-view-20261202/stage-delta.json', 'rebuild/oem-updated/backend/diagnostics-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/survey-method.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-wifi', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-wifi-controls', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/app.js', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/wifi-controls.js', 'scripts/tests/test_oem_diagnostics_adapter.py', 'scripts/tests/test_oem_survey_view.cjs', 'scripts/tests/test_owner_wifi_acceptance.py', 'scripts/uat/test-wifi-controls-host.py', 'scripts/uat/test-wifi-name-host.py'])
SURVEY_LOGS = {"docs/oem-source-acceptance/survey-20261228/adapter.txt": 1, "docs/oem-source-acceptance/survey-20261228/ui.txt": 1, "docs/oem-source-acceptance/survey-20261228/wifi_ap_2g.txt": 4}
SURVEY_FILES.update(CURRENT_STAGE_FILES)
SURVEY_FILES.update({"rebuild/oem-updated/stage_inventory_digest.py", "scripts/tests/test_oem_survey_exact_stage.py"})
def survey_review_valid(op, row, reference, root=None):
    if op != "site_survey" or row.get("state") != "SOURCE_COMPLETE" or row.get("candidate_review") != SURVEY_SCHEMA or not row.get("release_limitations") or not row.get("source_review"):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/survey-source-review.json").read_text())
        if (r["schema"]!=SURVEY_SCHEMA or r["reference_sha256"]!=reference or r["operations"]!={"site_survey":"SOURCE_COMPLETE"}
            or r["scope"]!="bounded_2g_survey_source_only" or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False
            or set(r["source_sha256"])!=SURVEY_FILES or set(r["logs"])!=set(SURVEY_LOGS)):
            return False
        from scoped_stage_receipt import SURVEY, dependencies_valid
        if not dependencies_valid(root,r,reference,SURVEY):
            return False
        if not staged_logs_match(root, SURVEY_LOGS, "docs/oem-source-acceptance/survey-20261228/ui.txt", r):
            return False
        lines = (root/"docs/oem-source-acceptance/survey-20261228/ui.txt").read_text().splitlines()
        return (all(lines.count(asset + " PASS") == 1 for asset in (
                    "chunk-2d0a421e.a9021053.js", "chunk-74ad2fa9.83e873d7.js"))
                and current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-2d0a421e.a9021053.js",
                    "files/www/assets/js/chunk-74ad2fa9.83e873d7.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/diagnostics-adapter")))
    except (OSError,ValueError,TypeError,KeyError):
        return False

WAN_READ_SCHEMA = 'oem-wan-read-source-review.v1'
WAN_READ_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-wan-candidate-20261202/integrated-stage-proof.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/wan-read-method.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/Makefile', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces-acl.json', 'rebuild/veci-v2/packages/veci-v2-ui/Makefile', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html', 'rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/interfaces.js', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_wan_guard.py', 'scripts/tests/test_owner_interfaces_acceptance.py', 'scripts/uat/test-interfaces-host.py'])
WAN_READ_LOGS = {'docs/oem-source-acceptance/wan-read-20261228/interface_wan_lan.txt': 2, 'docs/oem-source-acceptance/wan-read-20261228/wan_guard.txt': 1, 'docs/oem-source-acceptance/wan-read-20261228/wan-read.txt': 3, 'docs/oem-source-acceptance/wan-read-20261228/pppoe.txt': 1}
WAN_READ_FILES.update(CURRENT_STAGE_FILES)
def wan_read_review_valid(op, row, reference, root=None):
    if op!="get_wan_config" or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=WAN_READ_SCHEMA or not row.get("release_limitations") or not row.get("source_review"):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/wan-read-source-review.json").read_text())
        if (r["schema"]!=WAN_READ_SCHEMA or r["reference_sha256"]!=reference or r["operations"]!={"get_wan_config":"SOURCE_COMPLETE"}
            or r["scope"]!="guarded_wan_read_source_only" or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False
            or set(r["source_sha256"])!=WAN_READ_FILES or set(r["logs"])!=set(WAN_READ_LOGS)):
            return False
        from scoped_stage_receipt import WAN_READ, dependencies_valid
        if not dependencies_valid(root,r,reference,WAN_READ):
            return False
        from passive_stage_replay import parse_log
        for name, count in WAN_READ_LOGS.items():
            if len(parse_log((root / name).read_text())) != count:
                return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-4f3e33ae.e79f6535.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/read-only-adapter"))
                and "WAN_REFRESH_AND_RECEIPT_GUARD=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/wan-read-20261228/wan_guard.txt").read_text())
    except (OSError,ValueError,KeyError,TypeError):
        return False

IMEI_SCHEMA = 'oem-masked-identity-source-review.v1'
IMEI_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'docs/oem-source-acceptance/imei-20261203/stage-proof.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/imei-read-method.js', 'rebuild/oem-updated/stage_variant.py', 'scripts/tests/test_lte_coldboot_phase.py', 'scripts/tests/test_lte_recovery_guard.py', 'scripts/tests/test_lte_rndis_identity.py', 'scripts/tests/test_oem_imei_guard.py', 'scripts/tests/test_oem_module_status.py', 'scripts/tests/test_oem_network_reads.py', 'source/we5927-lte/Makefile', 'source/we5927-lte/files/etc/config/we5927_lte', 'source/we5927-lte/files/usr/sbin/we5927-lte'])
IMEI_LOGS = {'docs/oem-source-acceptance/imei-20261228/lte_rndis_data.txt': 8, 'docs/oem-source-acceptance/imei-20261228/ui.txt': 1, 'docs/oem-source-acceptance/imei-20261228/masked.txt': 1, 'docs/oem-source-acceptance/imei-20261228/privileged.txt': 1}
IMEI_FILES.update(CURRENT_STAGE_FILES)
def imei_review_valid(op, row, reference, root=None):
    if op!="get_imei" or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=IMEI_SCHEMA or not row.get("release_limitations") or not row.get("source_review"):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/imei-source-review.json").read_text())
        if (r["schema"]!=IMEI_SCHEMA or r["reference_sha256"]!=reference or r["operations"]!={"get_imei":"SOURCE_COMPLETE"}
            or r["scope"]!="masked_cached_identity_read_only_source" or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False
            or set(r["source_sha256"])!=IMEI_FILES or set(r["logs"])!=set(IMEI_LOGS)):
            return False
        from scoped_stage_receipt import IMEI, dependencies_valid
        if not dependencies_valid(root,r,reference,IMEI):
            return False
        from passive_stage_replay import parse_log
        for name, count in IMEI_LOGS.items():
            if len(parse_log((root / name).read_text())) != count:
                return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-2d0b2983.5d159001.js",
                    "files/www/cgi-bin/webapi",
                    "files/usr/libexec/oem-updated/read-only-adapter"))
                and "MASKED_IDENTITY_UI=PASS; LATE_RESPONSE_REJECTED; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/imei-20261228/ui.txt").read_text())
    except (OSError,ValueError,KeyError,TypeError):
        return False

SMB_INVENTORY_SCHEMA = 'oem-smb-inventory-source-review.v1'
SMB_INVENTORY_FILES = set(['docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json', 'rebuild/oem-updated/backend/read-only-adapter.sh', 'rebuild/oem-updated/backend/webapi', 'rebuild/oem-updated/frontend/smb-view.js', 'rebuild/oem-updated/frontend/tools.js', 'rebuild/oem-updated/stage_variant.py', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon', 'rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-profiles', 'scripts/tests/test_oem_network_reads.py', 'scripts/tests/test_oem_smb_staged.py', 'scripts/tests/test_oem_smb_startup.py', 'scripts/tests/test_oem_smb_view.py'])
SMB_INVENTORY_LOGS = {'docs/oem-source-acceptance/smb-inventory-20261228/inventory.txt': 1, 'docs/oem-source-acceptance/smb-inventory-20261228/startup.txt': 3, 'docs/oem-source-acceptance/smb-inventory-20261228/view.txt': 1, 'docs/oem-source-acceptance/smb-inventory-20261228/staged.txt': 1}
SMB_INVENTORY_FILES.update(CURRENT_STAGE_FILES)
def smb_inventory_review_valid(op, row, reference, root=None):
    if op!="get_samba_info" or row.get("state")!="SOURCE_COMPLETE" or row.get("candidate_review")!=SMB_INVENTORY_SCHEMA or not row.get("release_limitations") or not row.get("source_review"):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/smb-inventory-source-review.json").read_text())
        if (r["schema"]!=SMB_INVENTORY_SCHEMA or r["reference_sha256"]!=reference or r["operations"]!={"get_samba_info":"SOURCE_COMPLETE"}
            or r["scope"]!="read_only_smb_inventory_source" or r["hardware_uat"]!="not_run" or r["browser_uat"]!="not_run" or r["flash_allowed"] is not False
            or set(r["source_sha256"])!=SMB_INVENTORY_FILES or set(r["logs"])!=set(SMB_INVENTORY_LOGS)):
            return False
        from scoped_stage_receipt import SMB_INVENTORY, dependencies_valid
        if not dependencies_valid(root,r,reference,SMB_INVENTORY):
            return False
        for name,count in SMB_INVENTORY_LOGS.items():
            log=(root/name).read_text()
            if "Ran "+str(count)+" test" not in log or "\nOK\n" not in log or "skipped" in log:return False
        return (current_stage_valid(root,r,reference,(
                    "files/www/assets/js/chunk-33a47ebe.c8f6e7f1.js",
                    "files/www/assets/js/chunk-2d213e1f.23b815a9.js",
                    "files/www/oem-tools/tools.js",
                    "files/www/oem-tools/index.html",
                    "files/www/cgi-bin/webapi"))
                and "SMB_EXACT_STAGE=PASS; INVENTORY_AND_DISABLE_ONLY=PASS; BROWSER_UAT=NOT_RUN" in (root/"docs/oem-source-acceptance/smb-inventory-20261228/staged.txt").read_text())
    except (OSError,ValueError,KeyError,TypeError):
        return False

PASSWORD_PROOF = "docs/oem-source-acceptance/password-integration-20261203"
PASSWORD_INPUTS = (
    ".github/workflows/oem-updated-lab-image.yml",
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/frontend/password-dialog-methods.js",
    "rebuild/oem-updated/backend/rpcd-revoke-root-sessions.patch",
    "rebuild/veci-v2/packages/veci-v2-runtime/rpcsys-password-only.patch",
    "scripts/tests/test_oem_password_lock.py",
    f"{PASSWORD_PROOF}/stage-delta.json",
    f"{PASSWORD_PROOF}/dialog.txt",
    f"{PASSWORD_PROOF}/https-receipt.json",
)


def password_review_valid(op, row, reference, root=None):
    if op != "change_password" or row.get("candidate_review") != "oem-password-https.v1":
        return False
    if row.get("state") != "SOURCE_COMPLETE" or not row.get("release_limitations"):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        hashes = json.loads((root / PASSWORD_PROOF / "inputs.json").read_text())
        if set(hashes) != set(PASSWORD_INPUTS):
            return False
        current = json.loads((root / PASSWORD_PROOF / "current-inputs.json").read_text())
        expected = set(PASSWORD_INPUTS) | CURRENT_STAGE_FILES | {
            f"{PASSWORD_PROOF}/inputs.json", f"{PASSWORD_PROOF}/current-dialog.txt"}
        if (current["schema"] != "oem-password-current-stage.v1"
                or current["historical_https_reused"] is not True
                or current["hardware_uat"] != "not_run" or current["flash_allowed"] is not False
                or set(current["source_sha256"]) != expected):
            return False
        for name in expected:
            path = root / name
            if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != current["source_sha256"][name]:
                return False
        workflow = ".github/workflows/oem-updated-lab-image.yml"
        stage_source = "rebuild/oem-updated/stage_variant.py"
        for name in set(PASSWORD_INPUTS) - {workflow, stage_source}:
            if current["source_sha256"][name] != hashes[name]:
                return False
        # Keep the historical native HTTPS proof bound to the exact provider,
        # frontend and original workflow, rather than fabricating a new TLS run.
        code = (root/workflow).read_bytes()
        # Only the audited extraction arguments changed. Reconstruct the exact
        # historical workflow before checking its existing HTTPS evidence.
        current_extract = b'                          "etc",\n                          "usr/share/rpcd/acl.d"],check=True)\n'
        prior_extract = b'                          "etc/uci-defaults","etc/oem-updated-release.json",\n                          "usr/share/rpcd/acl.d","etc/opkg/keys/1d8759d36251c36c"],check=True)\n'
        if code.count(current_extract) != 1:
            return False
        code = code.replace(current_extract, prior_extract)
        radio_additions = (
            b'          python3 rebuild/veci-v2/ci/check-mt7603-rom.py "$GITHUB_WORKSPACE" "$root" "$root/build_dir/target-mipsel_24kc_musl/root-ramips" "$rom" "$RUNNER_TEMP/MT7603_ROM_PROVENANCE.json"\n',
            b'          install -m 0644 "$RUNNER_TEMP/MT7603_ROM_PROVENANCE.json" "$out/MT7603_ROM_PROVENANCE.json"\n',
            b'                        mt7603_rom_provenance_sha256=hashlib.sha256((out/"MT7603_ROM_PROVENANCE.json").read_bytes()).hexdigest(),\n',
        )
        for line in radio_additions:
            if code.count(line) != 1:
                return False
            code = code.replace(line, b"")
        if hashlib.sha256(code).hexdigest() != hashes[workflow]:
            return False
        delta = json.loads((root / PASSWORD_PROOF / "stage-delta.json").read_text())
        components = ("files/usr/share/rpcd/acl.d/oem-updated.json", "files/www/assets/js/app.d4300432.js")
        stage = json.loads((root/CURRENT_STAGE).read_text())
        log = (root/PASSWORD_PROOF/"current-dialog.txt").read_text()
        if "footer_transition" in current:
            from password_stage_transition import valid as password_transition_valid
            if not password_transition_valid(root,current,stage,delta):return False
            expected_count=3
        else:
            if any(stage["files"][f]!=delta["changed"][f]["after"] for f in components):return False
            expected_count=2
        if (not current_stage_valid(root, current, reference, components)
                or f"Ran {expected_count} tests" not in log or "\nOK\n" not in log or "skipped" in log):
            return False
        return (delta["reference"] == reference and delta["full_restage"] is True
                and delta["flash_allowed"] is False
                and hashes[f"{PASSWORD_PROOF}/https-receipt.json"] ==
                "f9056c08b21722cb97b93ec3262d5825e28fa9aac5baab9406176a344bc8b760")
    except (OSError, ValueError, KeyError, TypeError):
        return False


DIAGNOSTIC_OPS = dict.fromkeys(("test_ping","test_nslookup","test_traceroute","test_wget"), "SOURCE_COMPLETE")
DIAGNOSTIC_SCHEMA = "oem-diagnostic-source-review.v1"
DIAGNOSTIC_COMPONENTS = ("files/www/cgi-bin/webapi",
    "files/usr/libexec/oem-updated/diagnostics-adapter",
    "files/www/assets/js/chunk-2d0c4a94.805a5d25.js")
DIAGNOSTIC_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/check_build_config.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/diagnostics-adapter.sh",
    "rebuild/oem-updated/frontend/diagnostics-method.js",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json",
    "rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/app.js",
    "scripts/tests/test_oem_diagnostics_adapter.py",
    "scripts/tests/test_oem_diagnostics_staged.py",
    "scripts/tests/test_oem_session_diagnostic.py",
    "scripts/tests/test_oem_diagnostics_view.js",
    "scripts/tests/test_owner_lte_quota_egress_diagnostics_20261125.py",
}
DIAGNOSTIC_LOGS = {
    "docs/oem-source-acceptance/diagnostics-20261228/adapter.txt":1,
    "docs/oem-source-acceptance/diagnostics-20261228/gateway.txt":3,
    "docs/oem-source-acceptance/diagnostics-20261228/staged.txt":1,
    "docs/oem-source-acceptance/diagnostics-20261228/native-internet.txt":7,
    "docs/oem-source-acceptance/diagnostics-20261228/ui.txt":6,
}
def diagnostic_review_valid(op, row, reference, root=None):
    if (op not in DIAGNOSTIC_OPS or row.get("state") != DIAGNOSTIC_OPS[op]
            or row.get("candidate_review") != DIAGNOSTIC_SCHEMA
            or not row.get("source_review") or not row.get("release_limitations")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/diagnostics-source-review.json").read_text())
        if (r["schema"]!=DIAGNOSTIC_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=DIAGNOSTIC_OPS or r["scope"]!="bounded_diagnostic_source_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=DIAGNOSTIC_FILES or set(r["logs"])!=set(DIAGNOSTIC_LOGS)):
            return False
        from scoped_stage_receipt import DIAGNOSTICS, dependencies_valid
        if not dependencies_valid(root,r,reference,DIAGNOSTICS):
            return False
        for name,count in DIAGNOSTIC_LOGS.items():
            log=(root/name).read_text()
            if name.endswith("/ui.txt"):
                lines=log.splitlines()
                results = [line for line in lines if line.startswith(("ok ", "not ok "))]
                summaries = (f"1..{count}", f"# tests {count}", f"# pass {count}",
                             "# fail 0", "# skipped 0", "# cancelled 0", "# todo 0")
                if (len(results) != count
                        or any(not line.startswith(f"ok {i} - ") for i, line in enumerate(results, 1))
                        or any(lines.count(summary) != 1 for summary in summaries)):
                    return False
            elif f"Ran {count} test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return current_stage_valid(root,r,reference,DIAGNOSTIC_COMPONENTS)
    except (OSError,ValueError,KeyError,TypeError):
        return False


NTP_OPS = dict.fromkeys(("get_ntp","set_ntp"), "SOURCE_COMPLETE")
NTP_SCHEMA = "oem-ntp-exact-source-review.v1"
NTP_COMPONENTS = ("files/www/assets/js/chunk-2d21dbcb.d508d1ac.js",
    "files/www/cgi-bin/webapi",
    "files/usr/libexec/oem-updated/read-only-adapter",
    "files/usr/libexec/oem-updated/write-adapter")
NTP_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/oem-updated/frontend/ntp-view.js",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-system-admin",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json",
    "scripts/tests/test_oem_ntp_view.py",
    "scripts/tests/test_oem_native_reuse.py",
    "scripts/tests/test_oem_system_writes.py",
    "scripts/tests/test_owner_ntp_acceptance.py",
}
NTP_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
NTP_LOGS = {
    "docs/oem-source-acceptance/ntp-20261228/ui.txt":2,
    "docs/oem-source-acceptance/ntp-20261228/read.txt":4,
    "docs/oem-source-acceptance/ntp-20261228/write.txt":1,
    "docs/oem-source-acceptance/ntp-20261228/native.txt":2,
}
def ntp_review_valid(op,row,reference,root=None):
    if (op not in NTP_OPS or row.get("state")!=NTP_OPS[op]
            or row.get("candidate_review")!=NTP_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/ntp-source-review.json").read_text())
        if (r["schema"]!=NTP_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=NTP_OPS or r["scope"]!="guarded_ntp_client_source_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=NTP_FILES or set(r["logs"])!=set(NTP_LOGS)):
            return False
        from scoped_stage_receipt import NTP, dependencies_valid
        if not dependencies_valid(root,r,reference,NTP):
            return False
        if not staged_logs_match(root, NTP_LOGS, "docs/oem-source-acceptance/ntp-20261228/ui.txt", r):
            return False
        return current_stage_valid(root,r,reference,NTP_COMPONENTS)
    except (OSError,ValueError,KeyError,TypeError):
        return False


FIREWALL_DEFAULTS_OPS = dict.fromkeys(("get_fw_setting","set_fw_setting","get_nat_acceleration","set_nat_acceleration"), "SOURCE_COMPLETE")
FIREWALL_DEFAULTS_SCHEMA = "oem-firewall-defaults-exact-source-review.v1"
FIREWALL_DEFAULTS_COMPONENTS = ("files/www/assets/js/chunk-f69e95a2.1b05a45e.js",
    "files/www/assets/js/chunk-2d2266bc.9711a822.js", "files/www/cgi-bin/webapi",
    "files/usr/libexec/oem-updated/read-only-adapter", "files/usr/libexec/oem-updated/write-adapter")
FIREWALL_DEFAULTS_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/oem-updated/frontend/firewall-defaults-view.js",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-firewall",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json",
    "rebuild/veci-v2/packages/veci-v2-runtime/Makefile",
    "scripts/tests/test_oem_firewall_defaults_view.py",
    "scripts/tests/test_oem_firewall_inventory.py",
    "scripts/tests/test_oem_policy_reads.py",
    "scripts/tests/test_oem_firewall_writes.py",
    "scripts/tests/test_owner_firewall_native_acceptance.py",
    "scripts/tests/test_owner_firewall_source.py",
}
FIREWALL_DEFAULTS_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
FIREWALL_DEFAULTS_LOGS = {
    "docs/oem-source-acceptance/firewall-defaults-20261228/ui.txt":2,
    "docs/oem-source-acceptance/firewall-defaults-20261228/read.txt":2,
    "docs/oem-source-acceptance/firewall-defaults-20261228/write.txt":1,
    "docs/oem-source-acceptance/firewall-defaults-20261228/native.txt":14,
}
def firewall_defaults_review_valid(op,row,reference,root=None):
    if (op not in FIREWALL_DEFAULTS_OPS or row.get("state")!=FIREWALL_DEFAULTS_OPS[op]
            or row.get("candidate_review")!=FIREWALL_DEFAULTS_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/firewall-defaults-source-review.json").read_text())
        if (r["schema"]!=FIREWALL_DEFAULTS_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=FIREWALL_DEFAULTS_OPS or r["scope"]!="guarded_firewall_defaults_software_offload_source_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=FIREWALL_DEFAULTS_FILES or set(r["logs"])!=set(FIREWALL_DEFAULTS_LOGS)):
            return False
        from scoped_stage_receipt import FIREWALL_DEFAULTS, dependencies_valid
        if not dependencies_valid(root,r,reference,FIREWALL_DEFAULTS):
            return False
        if not staged_logs_match(root, FIREWALL_DEFAULTS_LOGS, "docs/oem-source-acceptance/firewall-defaults-20261228/ui.txt", r):
            return False
        return current_stage_valid(root,r,reference,FIREWALL_DEFAULTS_COMPONENTS)
    except (OSError,ValueError,KeyError,TypeError):
        return False


DASHBOARD_CURRENT_OPS = dict.fromkeys(("get_system_status","app_home","home_json","get_log_list"),"SOURCE_COMPLETE")
DASHBOARD_CURRENT_SCHEMA = "oem-dashboard-log-exact-source-review.v1"
DASHBOARD_CURRENT_COMPONENTS = (
    "files/www/assets/js/home.5db31f8c.js",
    "files/www/assets/js/chunk-2d0b2c80.76530190.js",
    "files/www/cgi-bin/webapi", "files/usr/libexec/oem-updated/home-adapter",
    "files/usr/libexec/oem-updated/read-only-adapter")
DASHBOARD_CURRENT_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/home-adapter.sh",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/frontend/system-log-method.js",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-system-admin",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json",
    "scripts/tests/test_oem_dashboard_log_current.py",
    "scripts/tests/test_oem_dashboard_truth.py",
    "scripts/tests/test_oem_system_log_staged.py",
    "scripts/tests/test_oem_monitor_reads.py",
    "scripts/tests/test_oem_home_parallel.py",
    "scripts/tests/test_oem_network_reads.py",
    "scripts/tests/test_oem_client_logs.py",
    "scripts/tests/test_oem_module_status.py",
}
DASHBOARD_CURRENT_FILES.add("rebuild/oem-updated/stage_inventory_digest.py")
DASHBOARD_CURRENT_LOGS = {
    "docs/oem-source-acceptance/dashboard-current-20261228/ui.txt":4,
    "docs/oem-source-acceptance/dashboard-current-20261228/native.txt":5,
}
def dashboard_current_review_valid(op,row,reference,root=None):
    if (op not in DASHBOARD_CURRENT_OPS or row.get("state")!=DASHBOARD_CURRENT_OPS[op]
            or row.get("candidate_review")!=DASHBOARD_CURRENT_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/dashboard-current-source-review.json").read_text())
        if (r["schema"]!=DASHBOARD_CURRENT_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=DASHBOARD_CURRENT_OPS or r["scope"]!="read_only_dashboard_log_source_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=DASHBOARD_CURRENT_FILES or set(r["logs"])!=set(DASHBOARD_CURRENT_LOGS)):
            return False
        from scoped_stage_receipt import DASHBOARD, dependencies_valid
        if not dependencies_valid(root,r,reference,DASHBOARD):
            return False
        if not staged_logs_match(root, DASHBOARD_CURRENT_LOGS, "docs/oem-source-acceptance/dashboard-current-20261228/ui.txt", r):
            return False
        return current_stage_valid(root,r,reference,DASHBOARD_CURRENT_COMPONENTS)
    except (OSError,ValueError,KeyError,TypeError):
        return False


SMB_DISABLE_OPS = {"set_samba_status":"SOURCE_COMPLETE"}
SMB_DISABLE_SCHEMA = "oem-smb-disable-only-exact-source-review.v1"
SMB_DISABLE_COMPONENTS = (
    "files/www/assets/js/chunk-33a47ebe.c8f6e7f1.js",
    "files/www/assets/js/chunk-2d213e1f.23b815a9.js",
    "files/www/oem-tools/tools.js","files/www/oem-tools/index.html",
    "files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/read-only-adapter",
    "files/usr/libexec/oem-updated/write-adapter")
SMB_DISABLE_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/oem-updated/frontend/tools.js",
    "rebuild/oem-updated/frontend/smb-view.js",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-addon-profiles",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json",
    "scripts/tests/test_oem_smb_staged.py",
    "scripts/tests/test_oem_smb_view.py",
    "scripts/tests/test_oem_smb_startup.py",
    "scripts/tests/test_oem_smb_writes.py",
    "scripts/tests/test_oem_smb_concurrency.py",
}
SMB_DISABLE_LOG = "docs/oem-source-acceptance/smb-disable-20261228/smb.txt"
SMB_DISABLE_WRITE_LOG = "docs/oem-source-acceptance/smb-disable-20261228/smb-write.txt"
def smb_disable_review_valid(op,row,reference,root=None):
    if (op not in SMB_DISABLE_OPS or row.get("state")!=SMB_DISABLE_OPS[op]
            or row.get("candidate_review")!=SMB_DISABLE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/smb-disable-source-review.json").read_text())
        if (r["schema"]!=SMB_DISABLE_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=SMB_DISABLE_OPS or r["scope"]!="disable_next_boot_only_no_share_activation"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=SMB_DISABLE_FILES or set(r["logs"])!={SMB_DISABLE_LOG,SMB_DISABLE_WRITE_LOG}):
            return False
        from scoped_stage_receipt import SMB_DISABLE, dependencies_valid
        if not dependencies_valid(root,r,reference,SMB_DISABLE):
            return False
        log=(root/SMB_DISABLE_LOG).read_text()
        write=(root/SMB_DISABLE_WRITE_LOG).read_text()
        expected=(
            "test_inventory_and_disable_only (test_oem_smb_staged.SmbStage.test_inventory_and_disable_only) ... ok",
            "test_view_is_inventory_navigation_only (test_oem_smb_view.SMBView.test_view_is_inventory_navigation_only) ... ok",
            "test_disable_only_and_revision (test_oem_smb_startup.SmbStartup.test_disable_only_and_revision) ... ok",
            "test_failed_disable (test_oem_smb_startup.SmbStartup.test_failed_disable) ... ok",
            "test_status_absent_and_ambiguous (test_oem_smb_startup.SmbStartup.test_status_absent_and_ambiguous) ... ok",
            "test_native_lock_prevents_mutation_then_releases (test_oem_smb_concurrency.SmbConcurrency.test_native_lock_prevents_mutation_then_releases) ... ok",
            "test_overlapping_requests_and_session_replacement (test_oem_smb_concurrency.SmbConcurrency.test_overlapping_requests_and_session_replacement) ... ok")
        if (set(x for x in log.splitlines() if x.startswith("test_"))!=set(expected)
                or [x for x in write.splitlines() if x.startswith("test_")]!=["test_disable_receipt (test_oem_smb_writes.SmbWrite.test_disable_receipt) ... ok"]
                or "Ran 1 test" not in write or "\nOK\n" not in write or "skipped" in write):
            return False
        if ("Ran 7 tests" not in log or "\nOK\n" not in log or "skipped" in log
                or "SMB_EXACT_STAGE=PASS; INVENTORY_AND_DISABLE_ONLY=PASS; BROWSER_UAT=NOT_RUN" not in log):
            return False
        return current_stage_valid(root,r,reference,SMB_DISABLE_COMPONENTS)
    except (OSError,ValueError,KeyError,TypeError):
        return False


WAN_WRITE_OPS = {"set_wan_config":"SOURCE_COMPLETE"}
WAN_WRITE_SCHEMA = "oem-wan-manual-activation-exact-source-review.v1"
WAN_WRITE_CI_COMMIT = "ce776e38b832fce9a2ce428850aa50a81641550f"
WAN_WRITE_FILES = WAN_READ_FILES | {
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/oem-updated/frontend/interface-status-methods.js",
    "scripts/tests/test_oem_interface_writes.py",
    "scripts/tests/test_oem_lan_write_stage_proof.py",
    "rebuild/veci-v2/contracts/owner-final-source-evidence.json",
    "docs/source-acceptance/interface_wan_lan.txt",
    ".github/workflows/veci-v2-rebuild-source.yml",
}
WAN_WRITE_DIR = "docs/oem-source-acceptance/wan-write-20261210/"
WAN_WRITE_LOGS = {WAN_WRITE_DIR+n for n in ("run.json","ci-wan-excerpt.txt","staged.txt")}
WAN_WRITE_TESTS = (
    "test_lan_preserves_pppoe_and_wan_replacement (test_oem_interface_writes.InterfaceWrites.test_lan_preserves_pppoe_and_wan_replacement) ... ok",
    "test_existing_wan_lan_rpc_native_uci_and_preserves_lte_ipv6 (test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_existing_wan_lan_rpc_native_uci_and_preserves_lte_ipv6) ... ok",
    "test_native_ui_rpc_acl_and_installation (test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_native_ui_rpc_acl_and_installation) ... ok",
)
def wan_write_stage_log_valid(log):
    from passive_stage_replay import parse_log
    expected = [
        "test_oem_wan_guard.WanGuard.test_wan_refresh_and_save_guards",
        "test_oem_lan_write_stage_proof.LanProof.test_exact_staged_lan_write_and_native_evidence",
    ]
    markers = (
        "WAN_REFRESH_AND_RECEIPT_GUARD=PASS; BROWSER_UAT=NOT_RUN",
        "EXACT_LAN_WRITE_STAGE=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN",
    )
    try:
        return parse_log(log) == expected and all(log.splitlines().count(m) == 1 for m in markers)
    except ValueError:
        return False


def wan_write_review_valid(op,row,reference,root=None):
    if (op not in WAN_WRITE_OPS or row.get("state")!=WAN_WRITE_OPS[op]
            or row.get("candidate_review")!=WAN_WRITE_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/wan-write-source-review.json").read_text())
        if (r["schema"]!=WAN_WRITE_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=WAN_WRITE_OPS or r["scope"]!="manual_activation_only"
                or r["ci_commit"]!=WAN_WRITE_CI_COMMIT or r["browser_uat"]!="not_run"
                or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=WAN_WRITE_FILES or set(r["logs"])!=WAN_WRITE_LOGS):
            return False
        from scoped_stage_receipt import WAN_WRITE, dependencies_valid
        if not dependencies_valid(root,r,reference,WAN_WRITE):
            return False
        if "native_ci_review" in r:
            from strict_network_evidence import valid as strict_network_valid
            if not strict_network_valid(root,r,"wan-write"):return False
        run=json.loads((root/(WAN_WRITE_DIR+"run.json")).read_text())
        if (run["databaseId"]!=48467587574 or run["headSha"]!=WAN_WRITE_CI_COMMIT
                or run["status"]!="completed" or run["conclusion"]!="success"):
            return False
        jobs=[j for j in run["jobs"] if j["name"]=="v2-contract" and j["conclusion"]=="success" and j["status"]=="completed"]
        if len(jobs)!=1 or not any(t["name"]=="Validate source and regressions" and t["conclusion"]=="success" for t in jobs[0]["steps"]):
            return False
        rows=(root/(WAN_WRITE_DIR+"ci-wan-excerpt.txt")).read_text().splitlines()
        if len(rows)!=len(WAN_WRITE_TESTS) or any(sum(x.startswith("v2-contract\\tValidate source and regressions\\t".replace("\\t","\t")) and x.endswith(t) for x in rows)!=1 for t in WAN_WRITE_TESTS):
            return False
        log=(root/(WAN_WRITE_DIR+"staged.txt")).read_text()
        if not wan_write_stage_log_valid(log):
            return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-4f3e33ae.e79f6535.js",
            "files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/read-only-adapter",
            "files/usr/libexec/oem-updated/write-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


DISK_READ_OPS = {"get_disk":"SOURCE_COMPLETE"}
DISK_READ_SCHEMA = "oem-disk-read-only-exact-source-review.v1"
DISK_READ_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/frontend/disk-view.js",
    "scripts/tests/test_oem_disk_view_staged.py",
    "scripts/tests/test_oem_disk_exact_scope.py",
    "scripts/tests/test_oem_monitor_reads.py",
    "scripts/tests/test_oem_module_status.py",
}
DISK_READ_LOGS = {
    "docs/oem-source-acceptance/disk-read-20261228/ui.txt":2,
    "docs/oem-source-acceptance/disk-read-20261228/native.txt":1,
}
def disk_read_review_valid(op,row,reference,root=None):
    if (op not in DISK_READ_OPS or row.get("state")!=DISK_READ_OPS[op]
            or row.get("candidate_review")!=DISK_READ_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/disk-read-source-review.json").read_text())
        if (r["schema"]!=DISK_READ_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=DISK_READ_OPS or r["scope"]!="overlay_tmp_read_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=DISK_READ_FILES or set(r["logs"])!=set(DISK_READ_LOGS)):
            return False
        from scoped_stage_receipt import DISK, dependencies_valid
        if not dependencies_valid(root,r,reference,DISK):
            return False
        for name,count in DISK_READ_LOGS.items():
            log=(root/name).read_text()
            if f"Ran {count} test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-054410f4.4ba087eb.js",
            "files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/read-only-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


MESH_READ_OPS = {"get_mesh_topology":"SOURCE_COMPLETE"}
MESH_READ_SCHEMA = "oem-mesh-read-only-exact-source-review.v1"
MESH_READ_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/frontend/mesh-view.js",
    "scripts/tests/test_oem_mesh_view_staged.py",
    "scripts/tests/test_oem_mesh_exact_scope.py",
    "scripts/tests/test_oem_network_reads.py",
    "scripts/tests/test_oem_module_status.py",
}
MESH_READ_LOGS = {
    "docs/oem-source-acceptance/mesh-read-20261228/ui.txt":2,
    "docs/oem-source-acceptance/mesh-read-20261228/native.txt":1,
}
def mesh_read_review_valid(op,row,reference,root=None):
    if (op not in MESH_READ_OPS or row.get("state")!=MESH_READ_OPS[op]
            or row.get("candidate_review")!=MESH_READ_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/mesh-read-source-review.json").read_text())
        if (r["schema"]!=MESH_READ_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=MESH_READ_OPS or r["scope"]!="passive_mesh_inventory_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run"
                or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=MESH_READ_FILES or set(r["logs"])!=set(MESH_READ_LOGS)):
            return False
        from scoped_stage_receipt import MESH, dependencies_valid
        if not dependencies_valid(root,r,reference,MESH):
            return False
        for name,count in MESH_READ_LOGS.items():
            log=(root/name).read_text()
            if f"Ran {count} test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-35f2fde8.10293474.js",
            "files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/read-only-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


PPPOE_ACTION_OPS = {op:"SOURCE_COMPLETE" for op in ("pppoe_disconnect","pppoe_reconnect")}
PPPOE_ACTION_SCHEMA = "oem-pppoe-ethernet-pending-action-source-review.v1"
PPPOE_ACTION_DIR = "docs/oem-source-acceptance/pppoe-20261210/"
PPPOE_ACTION_CI_FILES = {
    ".github/workflows/oem-scoped-receipts.yml",
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/backend/webapi",
    "scripts/tests/test_oem_guest_pppoe_writes.py",
    "scripts/tests/test_oem_discovery_writes.py",
    "scripts/tests/test_oem_network_reads.py",
    "scripts/tests/test_owner_interfaces_acceptance.py",
    "scripts/uat/test-interfaces-host.py",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces-acl.json",
    "rebuild/veci-v2/packages/veci-v2-runtime/Makefile",
    "rebuild/veci-v2/packages/veci-v2-ui/Makefile",
    "rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/interfaces.js",
    "rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/index.html",
    ".github/workflows/veci-v2-rebuild-source.yml",
    "scripts/ci/provision-native-uci-tests.sh",
}
PPPOE_ACTION_FILES = CURRENT_STAGE_FILES | PPPOE_ACTION_CI_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "scripts/tests/test_oem_pppoe_staged.py",
    "scripts/tests/test_oem_pppoe_exact_scope.py",
    "scripts/tests/test_oem_module_status.py",
}
PPPOE_ACTION_LOGS = {PPPOE_ACTION_DIR+n for n in ("pppoe-ui.txt","pppoe-gateway.txt","pppoe-native-ci.txt","pppoe-native-ci.json","ci-run.json")}
PPPOE_ACTION_TESTS = (
    "test_discovery_receipts (test_oem_discovery_writes.DiscoveryWrites.test_discovery_receipts) ... ok",
    "test_guest_and_pppoe_pending_receipt (test_oem_guest_pppoe_writes.GuestPppoeWrites.test_guest_and_pppoe_pending_receipt) ... ok",
    "test_guest_and_pppoe_read_state (test_oem_network_reads.NetworkReads.test_guest_and_pppoe_read_state) ... ok",
    "test_existing_wan_lan_rpc_native_uci_and_preserves_lte_ipv6 (test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_existing_wan_lan_rpc_native_uci_and_preserves_lte_ipv6) ... ok",
    "test_native_ui_rpc_acl_and_installation (test_owner_interfaces_acceptance.ExistingNativeInterfacesAcceptance.test_native_ui_rpc_acl_and_installation) ... ok",
)
def pppoe_native_ci_valid(root, receipt):
    if "native_ci_review" in receipt:
        from strict_network_evidence import valid as strict_network_valid
        scope="pppoe-action" if receipt["operations"]==PPPOE_ACTION_OPS else "pppoe-discovery" if receipt["operations"]=={"pppoe_detection":"SOURCE_COMPLETE"} else None
        return scope is not None and strict_network_valid(root,receipt,scope)
    evidence = root / PPPOE_ACTION_DIR
    ci = json.loads((evidence / "pppoe-native-ci.json").read_text())
    run = json.loads((evidence / "ci-run.json").read_text())
    if (ci["source_commit"] != "ead7aaf26e4a2f0f802966a7f4cfc7d40ec40a4d"
            or ci["run_id"] != 48650132044 or ci["flash_allowed"] is not False
            or ci["hardware_uat"] != "not_run" or set(ci["files"]) != PPPOE_ACTION_CI_FILES
            or tuple(ci["test_ids"]) != PPPOE_ACTION_TESTS
            or any(receipt["source_sha256"][path] != digest for path, digest in ci["files"].items())
            or run["databaseId"] != ci["run_id"] or run["headSha"] != ci["source_commit"]
            or run["status"] != "completed" or run["conclusion"] != "success"):
        return False
    jobs = [job for job in run["jobs"] if job["databaseId"] == 149523148977
            and job["name"].startswith("native-receipts (network,")
            and job["status"] == "completed" and job["conclusion"] == "success"]
    if len(jobs) != 1:
        return False
    step = "Verify PPPoE adapter and native interface scope"
    if not any(item["name"] == step and item["conclusion"] == "success" for item in jobs[0]["steps"]):
        return False
    rows = (evidence / "pppoe-native-ci.txt").read_text().splitlines()
    prefix = jobs[0]["name"] + "\t" + step + "\t"
    return (len(rows) == len(PPPOE_ACTION_TESTS)
            and all(sum(line.startswith(prefix) and line.endswith(test) for line in rows) == 1
                    for test in PPPOE_ACTION_TESTS))


def pppoe_action_review_valid(op,row,reference,root=None):
    if (op not in PPPOE_ACTION_OPS or row.get("state")!=PPPOE_ACTION_OPS[op]
            or row.get("candidate_review")!=PPPOE_ACTION_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/pppoe-action-source-review.json").read_text())
        if (r["schema"]!=PPPOE_ACTION_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=PPPOE_ACTION_OPS or r["scope"]!="ethernet_actions_pending_verification_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=PPPOE_ACTION_FILES or set(r["logs"])!=PPPOE_ACTION_LOGS):
            return False
        from scoped_stage_receipt import PPPOE_ACTION, dependencies_valid
        if not dependencies_valid(root,r,reference,PPPOE_ACTION):
            return False
        if not pppoe_native_ci_valid(root, r):
            return False
        for filename,expected in (("pppoe-ui.txt","test_action_confirmation_and_pending_receipts (test_oem_pppoe_staged.PppoeView.test_action_confirmation_and_pending_receipts) ... ok"),("pppoe-gateway.txt","test_stage_and_gateway (test_oem_pppoe_exact_scope.PppoeExactScope.test_stage_and_gateway) ... ok")):
            log=(root/(PPPOE_ACTION_DIR+filename)).read_text()
            if [x for x in log.splitlines() if x.startswith("test_")]!=[expected] or "Ran 1 test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-4f3e33ae.e79f6535.js","files/www/cgi-bin/webapi",
            "files/usr/libexec/oem-updated/read-only-adapter","files/usr/libexec/oem-updated/write-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


PPPOE_DISCOVERY_OPS={"pppoe_detection":"SOURCE_COMPLETE"}
PPPOE_DISCOVERY_SCHEMA="oem-pppoe-ethernet-discovery-no-session-review.v1"
PPPOE_DISCOVERY_FILES=PPPOE_ACTION_FILES|{"scripts/tests/test_oem_pppoe_native_discovery.py"}
PPPOE_DISCOVERY_LOGS=PPPOE_ACTION_LOGS|{PPPOE_ACTION_DIR+"discovery-native.txt"}
def pppoe_discovery_review_valid(op,row,reference,root=None):
    if (op not in PPPOE_DISCOVERY_OPS or row.get("state")!=PPPOE_DISCOVERY_OPS[op]
            or row.get("candidate_review")!=PPPOE_DISCOVERY_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/pppoe-discovery-source-review.json").read_text())
        if (r["schema"]!=PPPOE_DISCOVERY_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=PPPOE_DISCOVERY_OPS or r["scope"]!="ethernet_discovery_no_session_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=PPPOE_DISCOVERY_FILES or set(r["logs"])!=PPPOE_DISCOVERY_LOGS):
            return False
        from scoped_stage_receipt import PPPOE_DISCOVERY, dependencies_valid
        if not dependencies_valid(root,r,reference,PPPOE_DISCOVERY):
            return False
        if not pppoe_native_ci_valid(root, r):
            return False
        for filename,expected in (("pppoe-ui.txt","test_action_confirmation_and_pending_receipts (test_oem_pppoe_staged.PppoeView.test_action_confirmation_and_pending_receipts) ... ok"),("pppoe-gateway.txt","test_stage_and_gateway (test_oem_pppoe_exact_scope.PppoeExactScope.test_stage_and_gateway) ... ok")):
            log=(root/(PPPOE_ACTION_DIR+filename)).read_text()
            if [x for x in log.splitlines() if x.startswith("test_")]!=[expected] or "Ran 1 test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        log=(root/(PPPOE_ACTION_DIR+"discovery-native.txt")).read_text()
        if ([x for x in log.splitlines() if x.startswith("test_")]!=["test_native_discovery_never_creates_session (test_oem_pppoe_native_discovery.NativeDiscovery.test_native_discovery_never_creates_session) ... ok"]
                or "Ran 1 test" not in log or "\nOK\n" not in log or "skipped" in log):
            return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-4f3e33ae.e79f6535.js","files/www/cgi-bin/webapi",
            "files/usr/libexec/oem-updated/read-only-adapter","files/usr/libexec/oem-updated/write-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


PPPOE_STATUS_OPS={"get_pppoe_status":"SOURCE_COMPLETE"}
PPPOE_STATUS_SCHEMA="oem-pppoe-native-status-read-only-review.v1"
PPPOE_STATUS_FILES=CURRENT_STAGE_FILES|{
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/frontend/pppoe-status-methods.js",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/backend/write-adapter.sh",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces",
    "rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces-acl.json",
    "scripts/tests/test_oem_pppoe_status_staged.py",
    "scripts/tests/test_oem_pppoe_exact_scope.py",
    "scripts/tests/test_oem_module_status.py",
    "scripts/tests/test_native_pppoe_provider.py",
    "scripts/tests/test_oem_network_reads.py",
}
PPPOE_STATUS_DIR="docs/oem-source-acceptance/pppoe-status-20261227/"
PPPOE_STATUS_TESTS={
    PPPOE_STATUS_DIR+"status-ui-gateway.txt":(
        "test_status_truth_and_lifecycle (test_oem_pppoe_status_staged.PppoeStatusView.test_status_truth_and_lifecycle) ... ok",
        "test_stage_and_gateway (test_oem_pppoe_exact_scope.PppoeExactScope.test_stage_and_gateway) ... ok",
    ),
    PPPOE_STATUS_DIR+"status-native.txt":(
        "test_discovery_and_status_never_create_session (test_native_pppoe_provider.NativePppoeProvider.test_discovery_and_status_never_create_session) ... ok",
    ),
    PPPOE_STATUS_DIR+"status-adapter.txt":(
        "test_guest_and_pppoe_read_state (test_oem_network_reads.NetworkReads.test_guest_and_pppoe_read_state) ... ok",
    ),
}
def pppoe_status_review_valid(op,row,reference,root=None):
    if (op not in PPPOE_STATUS_OPS or row.get("state")!=PPPOE_STATUS_OPS[op]
            or row.get("candidate_review")!=PPPOE_STATUS_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/pppoe-status-source-review.json").read_text())
        if (r["schema"]!=PPPOE_STATUS_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=PPPOE_STATUS_OPS or r["scope"]!="native_status_read_only_internet_unverified"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=PPPOE_STATUS_FILES or set(r["logs"])!=set(PPPOE_STATUS_TESTS)):
            return False
        from scoped_stage_receipt import PPPOE_STATUS, dependencies_valid
        if not dependencies_valid(root,r,reference,PPPOE_STATUS):
            return False
        for name,expected in PPPOE_STATUS_TESTS.items():
            log=(root/name).read_text()
            if tuple(x for x in log.splitlines() if x.startswith("test_"))!=expected or f"Ran {len(expected)} test" not in log or "\nOK\n" not in log or "skipped" in log:
                return False
        return current_stage_valid(root,r,reference,(
            "files/www/assets/js/chunk-4f3e33ae.e79f6535.js","files/www/cgi-bin/webapi",
            "files/usr/libexec/oem-updated/read-only-adapter","files/usr/libexec/oem-updated/write-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


TUNNEL_INVENTORY_OPS = {op:"SOURCE_COMPLETE" for op in (
    "get_n2n_status","get_ss_dns","get_ss_redir","get_ss_tunnel_info")}
TUNNEL_INVENTORY_SCHEMA = "oem-optional-passive-profile-count-review.v1"
TUNNEL_INVENTORY_FILES = CURRENT_STAGE_FILES | {
    "rebuild/oem-updated/stage_variant.py",
    "rebuild/oem-updated/backend/webapi",
    "rebuild/oem-updated/backend/read-only-adapter.sh",
    "rebuild/oem-updated/frontend/tools.js",
    "rebuild/oem-updated/frontend/service_navigation.py",
    "scripts/tests/test_oem_tunnel_inventory_scope.py",
    "scripts/tests/test_oem_network_reads.py",
    "scripts/tests/test_oem_module_status.py",
}
TUNNEL_INVENTORY_TESTS = {
    "docs/oem-source-acceptance/tunnel-inventory-20261228/ui-gateway.txt": (
        "test_inventory_ui_executes_get_only_and_clears_on_session_change (test_oem_tunnel_inventory_scope.TunnelStage.test_inventory_ui_executes_get_only_and_clears_on_session_change) ... ok",
        "test_read_only_routes_and_visible_inventory (test_oem_tunnel_inventory_scope.TunnelStage.test_read_only_routes_and_visible_inventory) ... ok",
    ),
    "docs/oem-source-acceptance/tunnel-inventory-20261228/native.txt": (
        "test_public_profile_inventory_serialization (test_oem_tunnel_inventory_scope.NativeInventory.test_public_profile_inventory_serialization) ... ok",
    ),
}
def tunnel_inventory_review_valid(op,row,reference,root=None):
    if (op not in TUNNEL_INVENTORY_OPS or row.get("state")!=TUNNEL_INVENTORY_OPS[op]
            or row.get("candidate_review")!=TUNNEL_INVENTORY_SCHEMA
            or not row.get("release_limitations") or not row.get("source_review")):
        return False
    root=root or Path(__file__).resolve().parents[2]
    try:
        r=json.loads((root/"rebuild/oem-updated/tunnel-inventory-source-review.json").read_text())
        if (r["schema"]!=TUNNEL_INVENTORY_SCHEMA or r["reference_sha256"]!=reference
                or r["operations"]!=TUNNEL_INVENTORY_OPS or r["scope"]!="passive_profile_count_only"
                or r["browser_uat"]!="not_run" or r["hardware_uat"]!="not_run" or r["flash_allowed"] is not False
                or set(r["source_sha256"])!=TUNNEL_INVENTORY_FILES or set(r["logs"])!=set(TUNNEL_INVENTORY_TESTS)):
            return False
        from scoped_stage_receipt import TUNNEL, dependencies_valid
        if not dependencies_valid(root,r,reference,TUNNEL):
            return False
        for name,expected in TUNNEL_INVENTORY_TESTS.items():
            log=(root/name).read_text()
            if (tuple(x for x in log.splitlines() if x.startswith("test_"))!=expected
                    or f"Ran {len(expected)} test" not in log or "\nOK\n" not in log or "skipped" in log):
                return False
        return current_stage_valid(root,r,reference,(
            "files/www/oem-tools/index.html","files/www/oem-tools/tools.js",
            "files/www/cgi-bin/webapi","files/usr/libexec/oem-updated/read-only-adapter"))
    except (OSError,ValueError,KeyError,TypeError):
        return False


TTL_OPS = {'get_ttl': 'SOURCE_COMPLETE', 'set_ttl': 'SOURCE_COMPLETE'}
TTL_SCHEMA = 'oem-ipv4-forward-ttl-source.v1'
TTL_FILES = {
    'docs/oem-source-acceptance/combined-20261209/exact-stage.json',
    'rebuild/oem-updated/backend/read-only-adapter.sh',
    'rebuild/oem-updated/backend/webapi',
    'rebuild/oem-updated/backend/write-adapter.sh',
    'rebuild/oem-updated/exact_stage_receipt.py',
    'rebuild/oem-updated/frontend/ttl-view.js',
    'rebuild/oem-updated/stage_variant.py',
    'rebuild/veci-v2/packages/veci-v2-runtime/Makefile',
    'rebuild/veci-v2/packages/veci-v2-runtime/veci2-firewall',
    'rebuild/veci-v2/packages/veci-v2-runtime/veci2-lan-bounds',
    'rebuild/veci-v2/packages/veci-v2-runtime/veci2-status-acl.json',
    'scripts/tests/test_oem_firewall_reads.py',
    'scripts/tests/test_oem_module_status.py',
    'scripts/tests/test_oem_route_ttl_writes.py',
    'scripts/tests/test_oem_ttl_gateway.py',
    'scripts/tests/test_oem_ttl_staged.py',
    'scripts/tests/test_owner_firewall_native_acceptance.py',
}
TTL_TESTS = {
    'docs/oem-source-acceptance/ttl-20261228/adapter-native-stage.txt': (
        'test_acl_and_ttl (test_oem_firewall_reads.FirewallReads.test_acl_and_ttl) ... ok',
        'test_conflicting_policy_and_foreign_routes_never_mutate (test_oem_route_ttl_writes.RoutingWrites.test_conflicting_policy_and_foreign_routes_never_mutate) ... ok',
        'test_route_and_ttl_receipts (test_oem_route_ttl_writes.RoutingWrites.test_route_and_ttl_receipts) ... ok',
        'test_ttl_state_and_rollback (test_owner_firewall_native_acceptance.NativeFirewallAcceptance.test_ttl_state_and_rollback) ... ok',
        'test_authenticated_read_and_confirmed_write_route (test_oem_ttl_gateway.TtlGateway.test_authenticated_read_and_confirmed_write_route) ... ok',
        'test_revision_and_receipt_guards (test_oem_ttl_staged.TtlView.test_revision_and_receipt_guards) ... ok',
    ),
    'docs/oem-source-acceptance/ttl-20261228/native-acl.txt': (
        'test_acl_scope_and_no_wan_policy_relaxation (test_owner_firewall_native_acceptance.NativeFirewallAcceptance.test_acl_scope_and_no_wan_policy_relaxation) ... ok',
    ),
}

def ttl_review_valid(op, row, reference, root=None):
    if (op not in TTL_OPS or row.get("state") != TTL_OPS[op]
            or row.get("candidate_review") != TTL_SCHEMA or not row.get("source_review")
            or not row.get("release_limitations")):
        return False
    root = root or Path(__file__).resolve().parents[2]
    try:
        r = json.loads((root/"rebuild/oem-updated/ttl-source-review.json").read_text())
        if (r["reference_sha256"] != reference or r["schema"] != TTL_SCHEMA
                or r["operations"] != TTL_OPS or r["flash_allowed"] is not False
                or r["scope"] != "ipv4_forward_configuration_and_rule_observation"
                or r["hardware_uat"] != "not_run" or r["browser_uat"] != "not_run"
                or set(r["source_sha256"]) != TTL_FILES or set(r["logs"]) != set(TTL_TESTS)):
            return False
        from scoped_stage_receipt import TTL, dependencies_valid
        if not dependencies_valid(root,r,reference,TTL):
            return False
        for name, expected in TTL_TESTS.items():
            lines = (root/name).read_text().splitlines()
            if (tuple(line for line in lines if line.startswith("test_")) != expected
                    or not lines or lines[-1] != "OK"
                    or not any(re.fullmatch(rf"Ran {len(expected)} tests? in [0-9.]+s", line) for line in lines)):
                return False
        return current_stage_valid(root, r, reference, (
            "files/www/assets/js/chunk-2d0d091d.e25d2087.js", "files/www/cgi-bin/webapi",
            "files/usr/libexec/oem-updated/read-only-adapter", "files/usr/libexec/oem-updated/write-adapter"))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def check_candidate(manifest, acceptance, root=None):
    counts, _, _ = check(manifest, acceptance)
    entries = acceptance["operations"]
    blocked = []
    candidate_root = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    integrated = {}
    if manifest["reference_sha256"] == PINNED_OEM_REFERENCE:
        try:
            integrated = integrated_component_reviews(candidate_root,json.loads((candidate_root/CURRENT_STAGE).read_text()))
        except (OSError,ValueError,TypeError):
            integrated = {}
    for op, row in entries.items():
        if row["state"] in {"SOURCE_DISABLED_REVIEWED", "REVIEWED_DISABLED_PASS"} and op not in DISABLED_SOURCE_OPS:
            blocked.append(op)
            continue
        if (row["state"] not in {"SOURCE_COMPLETE", "SOURCE_DISABLED_REVIEWED",
                                 "FUNCTIONAL_PASS", "REVIEWED_DISABLED_PASS"}
                or not row.get("evidence") or row.get("limitations")
                or ((row["state"] == "SOURCE_COMPLETE"
                     or (row["state"] == "SOURCE_DISABLED_REVIEWED"
                         and (op in REVIEWED_RETIRED_OPS or op == "set_samba_info"))
                     or row.get("candidate_review")
                     or row.get("release_limitations"))
                    and not (retired_review_valid(op, row, manifest["reference_sha256"], root)
                             or local_ui_review_valid(op, row, manifest["reference_sha256"], root)
                             or firmware_traffic_review_valid(op, row, manifest["reference_sha256"], root)
                             or monitor_review_valid(op, row, manifest["reference_sha256"], root)
                             or client_inventory_review_valid(op, row, manifest["reference_sha256"], root)
                             or regulatory_review_valid(op, row, manifest["reference_sha256"], root)
                             or wifi_observation_review_valid(op, row, manifest["reference_sha256"], root)
                             or uplink_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or openvpn_observation_review_valid(op, row, manifest["reference_sha256"], root)
                             or legacy_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or policy_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or legacy_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or policy_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or wifi_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or board_guest_review_valid(op, row, manifest["reference_sha256"], root)
                             or mandatory_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or optional_review_valid(op, row, manifest["reference_sha256"], root)
                             or optional_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or lte_view_review_valid(op, row, manifest["reference_sha256"], root)
                             or dhcp_reservation_review_valid(op, row, manifest["reference_sha256"], root)
                             or route_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or maintenance_review_valid(op, row, manifest["reference_sha256"], root)
                             or release_maintenance_review_valid(op, row, manifest["reference_sha256"], root)
                             or (manifest["reference_sha256"]==PINNED_OEM_REFERENCE and integrated.get(op)==row)
                             or route_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or backup_export_review_valid(op, row, manifest["reference_sha256"], root)
                             or power_review_valid(op, row, manifest["reference_sha256"], root)
                             or restore_review_valid(op, row, manifest["reference_sha256"], root)
                             or watchdog_review_valid(op, row, manifest["reference_sha256"], root)
                             or session_review_valid(op, row, manifest["reference_sha256"], root)
                             or survey_review_valid(op, row, manifest["reference_sha256"], root)
                             or wan_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or imei_review_valid(op, row, manifest["reference_sha256"], root)
                             or password_review_valid(op, row, manifest["reference_sha256"], root)
                             or diagnostic_review_valid(op, row, manifest["reference_sha256"], root)
                             or ntp_review_valid(op, row, manifest["reference_sha256"], root)
                             or firewall_defaults_review_valid(op, row, manifest["reference_sha256"], root)
                             or dashboard_current_review_valid(op, row, manifest["reference_sha256"], root)
                             or smb_disable_review_valid(op, row, manifest["reference_sha256"], root)
                             or wan_write_review_valid(op, row, manifest["reference_sha256"], root)
                             or disk_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or mesh_read_review_valid(op, row, manifest["reference_sha256"], root)
                             or pppoe_action_review_valid(op, row, manifest["reference_sha256"], root)
                             or pppoe_discovery_review_valid(op, row, manifest["reference_sha256"], root)
                             or pppoe_status_review_valid(op, row, manifest["reference_sha256"], root)
                             or ttl_review_valid(op, row, manifest["reference_sha256"], root)
                             or tunnel_inventory_review_valid(op, row, manifest["reference_sha256"], root)
                             or smb_inventory_review_valid(op, row, manifest["reference_sha256"], root)))):
            blocked.append(op)
    gates = acceptance.get("candidate_gates", {})
    if set(gates) != CANDIDATE_GATES:
        raise ValueError("candidate gate inventory mismatch")
    missing = sorted(k for k, v in gates.items() if v is not True)
    return counts, blocked, missing

CLOUD_OPERATIONS = {"activate_ngrokc", "get_cloud_login", "set_cloud_login",
                    "get_ac_info", "set_ac_info", "get_ac_switch", "set_ac_switch"}
# Hashes of the route components exercised by the staged direct-navigation test.
CLOUD_ROUTES = {
    "chunk-2d213e6a.55213edf.js": "2c8a0bd320d0dd641891631c2bf17befd854a15a2d5ee923b8cb5109bbe91e8d",
    "chunk-2d0ac0aa.35b5718e.js": "a6a42556fc24ebd7e54d61619220f61707b891321b8466147272cca02f5d5423",
}

def cloud_ui_disabled(package):
    from client_inventory_review import safe_file
    try:
        for file, expected in CLOUD_ROUTES.items():
            if hashlib.sha256(safe_file(package, f"files/www/assets/js/{file}").read_bytes()).hexdigest() != expected:
                return False
        for file in ("menu_conf.json", "menu_conf1.json"):
            services = json.loads(safe_file(package, f"files/www/{file}").read_bytes())["srv"]
            for key in ("srv_cloud_login", "srv_cloud_control", "cloudReport"):
                if type(services[key]) is not int or services[key] != 0:
                    return False
    except (OSError, ValueError, TypeError, KeyError):
        return False
    return True

def unsupported_ui_reviewed(package):
    from client_inventory_review import safe_file
    from frontend.menu_policy import DISABLED
    from frontend.legacy_request_audit import PARAM

    try:
        for name in ("menu_conf.json", "menu_conf1.json"):
            menu = json.loads(safe_file(package, "files/www/" + name).read_bytes())
            for group, keys in DISABLED.items():
                for key in keys:
                    value = menu[group][key]
                    if type(value) is not int or value != 0:
                        return False
        for asset in (package / "files/www").rglob("*"):
            if asset.suffix in (".js", ".html"):
                content = safe_file(package, asset.relative_to(package)).read_text()
                if DISABLED_SOURCE_OPS.intersection(PARAM.findall(content)):
                    return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return cloud_ui_disabled(package)


def staged_service_controls_present(package, root):
    """Verify the native controls reached from the OEM landing page."""
    from client_inventory_review import safe_file
    from frontend.service_navigation import GROUPS, IDs

    shared = root / "rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2"
    tools = "files/www/oem-tools/"
    try:
        landing = safe_file(package, "files/www/index.html").read_text()
        page = safe_file(package, tools + "index.html").read_text()
        if '<a href="/oem-tools/"' not in landing:
            return False
        ids = IDs()
        ids.feed(page)
        for _, links in GROUPS:
            for _, target in links:
                if ids.ids[target] != 1 or f'href="#{target}"' not in page:
                    return False
        for name in ("sms-codec.js", "sms-center.js", "backup.js", "dns-settings.js",
                     "guest-check.js", "uplink.js"):
            if (f'<script src="{name}"></script>' not in page
                    or safe_file(package, tools + name).read_bytes() != (shared / name).read_bytes()):
                return False
    except (OSError, ValueError):
        return False
    return True

def main():
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("acceptance", type=Path)
    p.add_argument("--candidate", action="store_true", help="source-complete lab build only; never release approval")
    a = p.parse_args()
    verifier = check_candidate if a.candidate else check
    manifest_bytes = a.manifest.read_bytes()
    manifest = parse_metadata(manifest_bytes)
    counts, blocked, missing = verifier(manifest, parse_metadata(a.acceptance.read_bytes()))
    if a.candidate:
        if not cloud_ui_disabled(a.manifest.parent):
            blocked = sorted(set(blocked) | CLOUD_OPERATIONS)
        current_ops=set(OPTIONAL_WRITE_OPS)|set(LTE_VIEW_OPS)|set(WATCHDOG_OPS)|set(SESSION_OPS)|{"get_imei","get_samba_info"}|set(DIAGNOSTIC_OPS)|set(NTP_OPS)|set(MAINTENANCE_OPS)|set(FIREWALL_DEFAULTS_OPS)|set(DASHBOARD_CURRENT_OPS)|set(SMB_DISABLE_OPS)|set(WAN_WRITE_OPS)|set(DISK_READ_OPS)|set(MESH_READ_OPS)|set(PPPOE_ACTION_OPS)|set(PPPOE_DISCOVERY_OPS)|set(PPPOE_STATUS_OPS)|set(TUNNEL_INVENTORY_OPS)|set(TTL_OPS)
        from scoped_stage_receipt import SCOPES
        current_ops.update(op for scope in SCOPES for op in scope.operations)
        current_ops.update(FIRMWARE_TRAFFIC_OPS)
        current_ops.update(OPTIONAL_OPS)
        current_ops.update(BOARD_GUEST_OPS)
        current_ops.update(MONITOR_OPS)
        current_ops.update(LOCAL_UI_OPS)
        current_ops.update(REVIEWED_RETIRED_OPS)
        current_ops.update(CLIENT_READ_OPS)
        current_ops.update((REGULATORY_OP,WIFI_OBSERVATION_OP))
        current_ops.update(UPLINK_READ_OPS)
        current_ops.add(OPENVPN_OBSERVATION_OP)
        current_ops.update(LEGACY_READ_OPS)
        current_ops.update(POLICY_READ_OPS)
        current_ops.update(LEGACY_WRITE_OPS)
        current_ops.update(POLICY_WRITE_OPS)
        current_ops.update(WIFI_WRITE_OPS)
        current_ops.update(RELEASE_MAINTENANCE_OPS)
        current_ops.add("change_password")
        if current_ops-set(blocked):
            try:
                proof=json.loads((Path(__file__).resolve().parents[2]/CURRENT_STAGE).read_text())
                package_ok = (hashlib.sha256(manifest_bytes).hexdigest() == proof["manifest_sha256"]
                              and matches_package(a.manifest.parent, proof))
            except (OSError,ValueError,KeyError,TypeError):
                package_ok=False
            if not package_ok:
                blocked=sorted(set(blocked)|set(manifest["operations"]))
        unsupported_blocked = DISABLED_SOURCE_OPS.intersection(blocked)
        if ((unsupported_blocked or not unsupported_ui_reviewed(a.manifest.parent))
                and "unsupported_ui_handled" not in missing):
            missing = sorted([*missing, "unsupported_ui_handled"])
        controls_ok = staged_service_controls_present(a.manifest.parent, Path(__file__).resolve().parents[2])
        if (blocked or not controls_ok) and "required_features_implemented" not in missing:
            missing = sorted([*missing, "required_features_implemented"])
    print(json.dumps({"operation_states":counts,"blocked_operations":blocked,
                      "blocked_gates":missing},indent=2))
    if blocked or missing:
        raise SystemExit("PREBUILD_BLOCKED: complete and verify functionality before compiling")
    print("CANDIDATE_SOURCE_GATE=PASS; FLASH_ALLOWED=NO" if a.candidate else "PREBUILD_ACCEPTANCE=PASS")

if __name__ == "__main__":
    main()
