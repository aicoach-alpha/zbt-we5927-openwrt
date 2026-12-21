import copy
import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "rebuild/oem-updated"
sys.path.insert(0, str(BASE))
from prebuild_gate import check, check_candidate as actual_check_candidate, retired_review_valid
from oem_receipt_fixture import baseline_root

def check_candidate(manifest, acceptance):
    return actual_check_candidate(manifest, acceptance, root=baseline_root())

class PrebuildGate(unittest.TestCase):
    def setUp(self):
        self.base = baseline_root() / "rebuild/oem-updated"
        self.a = json.loads((self.base / "operation-acceptance.json").read_text())
        self.m = {"reference_sha256": self.a["reference_sha256"],
                  "operations": dict.fromkeys(self.a["operations"])}

    def test_source_complete_requires_review_even_when_metadata_is_removed(self):
        op = "set_ddns"
        row = self.a["operations"][op]
        self.assertEqual(row["state"], "SOURCE_COMPLETE")
        del row["candidate_review"]
        del row["release_limitations"]
        self.assertIn(op, check_candidate(self.m, self.a)[1])

    def test_ttl_source_proof_rejects_drift_and_preserves_release_gate(self):
        import hashlib
        import shutil
        import tempfile
        from prebuild_gate import TTL_FILES, TTL_OPS, TTL_TESTS, ttl_review_valid

        reference = self.a["reference_sha256"]
        release_blockers = check(self.m, self.a)[1]
        receipt = "rebuild/oem-updated/ttl-source-review.json"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in TTL_FILES | set(TTL_TESTS) | {receipt}:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.base.parents[1] / name, dest)
            for op in TTL_OPS:
                self.assertTrue(ttl_review_valid(op, self.a["operations"][op], reference, root))
                self.assertIn(op, release_blockers)
            row = self.a["operations"]["set_ttl"]
            self.assertFalse(ttl_review_valid("set_dmz", row, reference, root))
            log_name = next(iter(TTL_TESTS))
            log = root / log_name
            log.write_text(log.read_text().replace(" ... ok", " ... skipped", 1))
            data = json.loads((root / receipt).read_text())
            data["logs"][log_name] = hashlib.sha256(log.read_bytes()).hexdigest()
            (root / receipt).write_text(json.dumps(data))
            self.assertFalse(ttl_review_valid("set_ttl", row, reference, root))

    def test_actual_inventory_blocks_incomplete_operations(self):
        counts, blocked, gates = check(self.m, self.a)
        self.assertEqual(sum(counts.values()), 158)
        self.assertIn("get_module_status", blocked)
        self.assertIn("full_ui_integration", gates)

    def test_disk_read_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import DISK_READ_FILES,DISK_READ_LOGS,disk_read_review_valid
        op="get_disk"
        row=self.a["operations"][op]
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in DISK_READ_FILES|set(DISK_READ_LOGS)|{"rebuild/oem-updated/disk-read-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(disk_read_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(disk_read_review_valid(op,row,"wrong-reference",root))
            self.assertFalse(disk_read_review_valid("set_disk",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/disk-view.js"
            path.write_text(path.read_text()+"\\n// drift\\n")
            self.assertFalse(disk_read_review_valid(op,row,self.a["reference_sha256"],root))

    def test_passive_tunnel_inventory_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import TUNNEL_INVENTORY_FILES,TUNNEL_INVENTORY_TESTS,TUNNEL_INVENTORY_OPS,tunnel_inventory_review_valid
        for op in TUNNEL_INVENTORY_OPS:
            self.assertNotIn(op,check_candidate(self.m,self.a)[1])
            self.assertIn(op,check(self.m,self.a)[1])
        for op in ("get_n2n","set_n2n","set_l2tp","set_pptp"):
            self.assertIn(op,check_candidate(self.m,self.a)[1])
        row=self.a["operations"]["get_n2n_status"]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in TUNNEL_INVENTORY_FILES|set(TUNNEL_INVENTORY_TESTS)|{"rebuild/oem-updated/tunnel-inventory-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(tunnel_inventory_review_valid("get_n2n_status",row,self.a["reference_sha256"],root))
            self.assertFalse(tunnel_inventory_review_valid("set_n2n",row,self.a["reference_sha256"],root))
            self.assertFalse(tunnel_inventory_review_valid("get_n2n_status",row,"wrong-reference",root))
            log=root/"docs/oem-source-acceptance/tunnel-inventory-20261211/native.txt"
            log.write_text(log.read_text()+"\n# drift\n")
            self.assertFalse(tunnel_inventory_review_valid("get_n2n_status",row,self.a["reference_sha256"],root))

    def test_mesh_read_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import MESH_READ_FILES,MESH_READ_LOGS,mesh_read_review_valid
        op="get_mesh_topology"
        row=self.a["operations"][op]
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in MESH_READ_FILES|set(MESH_READ_LOGS)|{"rebuild/oem-updated/mesh-read-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(mesh_read_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(mesh_read_review_valid(op,row,"wrong-reference",root))
            self.assertFalse(mesh_read_review_valid("mesh_botton",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/mesh-view.js"
            path.write_text(path.read_text()+"\\n// drift\\n")
            self.assertFalse(mesh_read_review_valid(op,row,self.a["reference_sha256"],root))

    def test_pppoe_status_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import PPPOE_STATUS_FILES,PPPOE_STATUS_TESTS,pppoe_status_review_valid
        op="get_pppoe_status";row=self.a["operations"][op]
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in PPPOE_STATUS_FILES|set(PPPOE_STATUS_TESTS)|{"rebuild/oem-updated/pppoe-status-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(pppoe_status_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(pppoe_status_review_valid("pppoe_reconnect",row,self.a["reference_sha256"],root))
            self.assertFalse(pppoe_status_review_valid(op,row,"wrong-reference",root))
            log=root/"docs/oem-source-acceptance/pppoe-status-20261210/status-native.txt"
            log.write_text(log.read_text()+"\n# drift\n")
            self.assertFalse(pppoe_status_review_valid(op,row,self.a["reference_sha256"],root))

    def test_pppoe_discovery_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import PPPOE_DISCOVERY_FILES,PPPOE_DISCOVERY_LOGS,pppoe_discovery_review_valid
        op="pppoe_detection";row=self.a["operations"][op]
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        self.assertNotIn("get_pppoe_status",check_candidate(self.m,self.a)[1])
        self.assertIn("get_pppoe_status",check(self.m,self.a)[1])
        import copy
        without_status=copy.deepcopy(self.a)
        without_status["operations"]["get_pppoe_status"].pop("candidate_review")
        self.assertIn("get_pppoe_status",check_candidate(self.m,without_status)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in PPPOE_DISCOVERY_FILES|PPPOE_DISCOVERY_LOGS|{"rebuild/oem-updated/pppoe-discovery-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(pppoe_discovery_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(pppoe_discovery_review_valid("pppoe_reconnect",row,self.a["reference_sha256"],root))
            log=root/"docs/oem-source-acceptance/pppoe-20261210/discovery-native.txt"
            log.write_text(log.read_text()+"\n# drift\n")
            self.assertFalse(pppoe_discovery_review_valid(op,row,self.a["reference_sha256"],root))

    def test_pppoe_action_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import PPPOE_ACTION_FILES,PPPOE_ACTION_LOGS,PPPOE_ACTION_OPS,pppoe_action_review_valid
        for op in PPPOE_ACTION_OPS:
            self.assertNotIn(op,check_candidate(self.m,self.a)[1])
            self.assertIn(op,check(self.m,self.a)[1])
        self.assertNotIn("pppoe_detection",check_candidate(self.m,self.a)[1])
        self.assertIn("pppoe_detection",check(self.m,self.a)[1])
        import copy
        without_discovery=copy.deepcopy(self.a)
        without_discovery["operations"]["pppoe_detection"].pop("candidate_review")
        self.assertIn("pppoe_detection",check_candidate(self.m,without_discovery)[1])
        self.assertNotIn("get_pppoe_status",check_candidate(self.m,self.a)[1])
        self.assertIn("get_pppoe_status",check(self.m,self.a)[1])
        import copy
        without_status=copy.deepcopy(self.a)
        without_status["operations"]["get_pppoe_status"].pop("candidate_review")
        self.assertIn("get_pppoe_status",check_candidate(self.m,without_status)[1])
        row=self.a["operations"]["pppoe_reconnect"]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in PPPOE_ACTION_FILES|PPPOE_ACTION_LOGS|{"rebuild/oem-updated/pppoe-action-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(pppoe_action_review_valid("pppoe_reconnect",row,self.a["reference_sha256"],root))
            self.assertFalse(pppoe_action_review_valid("pppoe_detection",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/write-adapter.sh"
            path.write_text(path.read_text()+"\\n# drift\\n")
            self.assertFalse(pppoe_action_review_valid("pppoe_reconnect",row,self.a["reference_sha256"],root))

    def test_wan_write_exact_ci_and_stage_scope(self):
        import tempfile,shutil
        from prebuild_gate import WAN_WRITE_FILES,WAN_WRITE_LOGS,wan_write_review_valid
        op="set_wan_config"
        row=self.a["operations"][op]
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in WAN_WRITE_FILES|WAN_WRITE_LOGS|{"rebuild/oem-updated/wan-write-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(wan_write_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(wan_write_review_valid(op,row,"wrong-reference",root))
            self.assertFalse(wan_write_review_valid("get_wan_config",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/write-adapter.sh"
            path.write_text(path.read_text()+"\\n# drift\\n")
            self.assertFalse(wan_write_review_valid(op,row,self.a["reference_sha256"],root))

    def test_smb_disable_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import SMB_DISABLE_FILES,SMB_DISABLE_LOG,SMB_DISABLE_WRITE_LOG,smb_disable_review_valid
        op="set_samba_status"
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        row=self.a["operations"][op]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in SMB_DISABLE_FILES|{SMB_DISABLE_LOG,SMB_DISABLE_WRITE_LOG,"rebuild/oem-updated/smb-disable-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            self.assertTrue(smb_disable_review_valid(op,row,self.a["reference_sha256"],root))
            self.assertFalse(smb_disable_review_valid(op,row,"wrong-reference",root))
            self.assertFalse(smb_disable_review_valid("set_samba_info",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/write-adapter.sh"
            path.write_text(path.read_text()+"\\n# drift\\n")
            self.assertFalse(smb_disable_review_valid(op,row,self.a["reference_sha256"],root))

    def test_current_dashboard_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import DASHBOARD_CURRENT_OPS,DASHBOARD_CURRENT_FILES,DASHBOARD_CURRENT_LOGS,dashboard_current_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(DASHBOARD_CURRENT_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in DASHBOARD_CURRENT_FILES|set(DASHBOARD_CURRENT_LOGS)|{"rebuild/oem-updated/dashboard-current-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,dest)
            for op in ops:
                row=acceptance["operations"][op]
                self.assertTrue(dashboard_current_review_valid(op,row,acceptance["reference_sha256"],root))
                self.assertFalse(dashboard_current_review_valid(op,row,"wrong-reference",root))
            path=root/"rebuild/oem-updated/frontend/system-log-method.js"
            path.write_text(path.read_text()+"\\n// drift\\n")
            self.assertFalse(dashboard_current_review_valid("get_log_list",acceptance["operations"]["get_log_list"],acceptance["reference_sha256"],root))

    def test_firewall_defaults_exact_source_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import FIREWALL_DEFAULTS_OPS,FIREWALL_DEFAULTS_FILES,FIREWALL_DEFAULTS_LOGS,firewall_defaults_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(FIREWALL_DEFAULTS_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in FIREWALL_DEFAULTS_FILES|set(FIREWALL_DEFAULTS_LOGS)|{"rebuild/oem-updated/firewall-defaults-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,dest)
            for op in ops:
                row=acceptance["operations"][op]
                self.assertTrue(firewall_defaults_review_valid(op,row,acceptance["reference_sha256"],root))
                self.assertFalse(firewall_defaults_review_valid(op,row,"wrong-reference",root))
            path=root/"rebuild/veci-v2/packages/veci-v2-runtime/veci2-firewall"
            path.write_text(path.read_text()+"\\n# drift\\n")
            self.assertFalse(firewall_defaults_review_valid("set_fw_setting",acceptance["operations"]["set_fw_setting"],acceptance["reference_sha256"],root))

    def test_ntp_exact_source_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import NTP_OPS,NTP_FILES,NTP_LOGS,ntp_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(NTP_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in NTP_FILES|set(NTP_LOGS)|{"rebuild/oem-updated/ntp-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,dest)
            for op in ops:
                row=acceptance["operations"][op]
                self.assertTrue(ntp_review_valid(op,row,acceptance["reference_sha256"],root))
                self.assertFalse(ntp_review_valid(op,row,"wrong-reference",root))
            path=root/"rebuild/oem-updated/frontend/ntp-view.js"
            path.write_text(path.read_text()+"\\n// drift\\n")
            self.assertFalse(ntp_review_valid("set_ntp",acceptance["operations"]["set_ntp"],acceptance["reference_sha256"],root))

    def test_diagnostics_exact_source_scope_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import DIAGNOSTIC_OPS,DIAGNOSTIC_FILES,DIAGNOSTIC_LOGS,diagnostic_review_valid
        ops=set(DIAGNOSTIC_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in DIAGNOSTIC_FILES|set(DIAGNOSTIC_LOGS)|{"rebuild/oem-updated/diagnostics-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,dest)
            for op in ops:
                row=self.a["operations"][op]
                self.assertTrue(diagnostic_review_valid(op,row,self.a["reference_sha256"],root))
                self.assertFalse(diagnostic_review_valid(op,row,"wrong-reference",root))
            path=root/"rebuild/oem-updated/backend/diagnostics-adapter.sh"
            path.write_text(path.read_text()+"\\n# drift\\n")
            self.assertFalse(diagnostic_review_valid("test_ping",self.a["operations"]["test_ping"],self.a["reference_sha256"],root))

    def test_inventory_drift_rejected(self):
        self.m["operations"].pop("get_module_status")
        with self.assertRaises(ValueError):
            check(self.m, self.a)

    def test_missing_evidence_blocks_claimed_pass(self):
        a = copy.deepcopy(self.a)
        for row in a["operations"].values():
            row["state"] = "FUNCTIONAL_PASS"
            row.pop("evidence", None)
        for gate in a["additional_gates"]:
            a["additional_gates"][gate] = True
        self.assertEqual(len(check(self.m, a)[1]), 158)

    def test_known_limitations_block_promoted_fixture(self):
        a = copy.deepcopy(self.a)
        a["operations"]["get_ntp"]["state"] = "FUNCTIONAL_PASS"
        self.assertIn("get_ntp", check(self.m, a)[1])


    def test_retired_review_only_clears_source_gate_not_release(self):
        from prebuild_gate import REVIEWED_RETIRED_OPS
        root = BASE.parents[1]
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=REVIEWED_RETIRED_OPS
        self.assertEqual(len(ops),8)
        _,candidate,_=actual_check_candidate(self.m, acceptance, root)
        _,release,_=check(self.m, acceptance)
        self.assertFalse(ops.intersection(candidate))
        self.assertTrue(ops.issubset(release))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(retired_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(retired_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"], BASE.parents[1]))
            row["state"]="REVIEWED_DISABLED_PASS"
        self.assertTrue(ops.issubset(check(self.m, acceptance)[1]))
        self.assertTrue(ops.issubset(actual_check_candidate(self.m, acceptance, root)[1]))

    def test_changed_source_reopens_retired_review(self):
        import tempfile,shutil
        from prebuild_gate import REVIEW_SOURCE_FILES, REVIEW_LOGS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in REVIEW_SOURCE_FILES|set(REVIEW_LOGS)|{"rebuild/oem-updated/retired-actions-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=json.loads((BASE/"operation-acceptance.json").read_text())["operations"]["set_port"]
            self.assertTrue(retired_review_valid("set_port",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/webapi"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(retired_review_valid("set_port",row,self.a["reference_sha256"],root))

    def test_local_ui_scope_receipt_preserves_release_block(self):
        import tempfile, shutil
        from prebuild_gate import LOCAL_UI_OPS, LOCAL_UI_FILES, LOCAL_UI_LOGS, local_ui_review_valid
        acceptance = json.loads((BASE/"operation-acceptance.json").read_text())
        ops=set(LOCAL_UI_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(local_ui_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(local_ui_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in LOCAL_UI_FILES|set(LOCAL_UI_LOGS)|{"rebuild/oem-updated/local-ui-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["language_get"]
            self.assertTrue(local_ui_review_valid("language_get",row,acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/smb-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(local_ui_review_valid("language_get",row,acceptance["reference_sha256"],root))

    def test_firmware_traffic_receipt_is_source_only_and_drift_reopens(self):
        import tempfile, shutil
        from prebuild_gate import FIRMWARE_TRAFFIC_OPS,FIRMWARE_TRAFFIC_FILES,FIRMWARE_TRAFFIC_LOGS,firmware_traffic_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(FIRMWARE_TRAFFIC_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m, acceptance, BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(firmware_traffic_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(firmware_traffic_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in FIRMWARE_TRAFFIC_FILES|set(FIRMWARE_TRAFFIC_LOGS)|{"rebuild/oem-updated/firmware-traffic-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["get_days_traffic"]
            self.assertTrue(firmware_traffic_review_valid("get_days_traffic",row,acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/traffic-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(firmware_traffic_review_valid("get_days_traffic",row,acceptance["reference_sha256"],root))

    def test_monitor_source_review_and_drift(self):
        import tempfile, shutil
        from prebuild_gate import MONITOR_OPS,MONITOR_FILES,MONITOR_LOGS,monitor_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(MONITOR_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m, acceptance, BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(monitor_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(monitor_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in MONITOR_FILES|set(MONITOR_LOGS)|{"rebuild/oem-updated/monitor-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["get_port"]
            self.assertTrue(monitor_review_valid("get_port",row,acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/read-only-adapter.sh"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(monitor_review_valid("get_port",row,acceptance["reference_sha256"],root))

    def test_board_guest_scope_preserves_release_and_detects_drift(self):
        import tempfile, shutil
        from prebuild_gate import BOARD_GUEST_OPS, BOARD_GUEST_FILES, BOARD_GUEST_LOGS, board_guest_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(BOARD_GUEST_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m, acceptance, BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in BOARD_GUEST_FILES|set(BOARD_GUEST_LOGS)|{"rebuild/oem-updated/board-guest-source-review.json"}:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,dest)
            row=acceptance["operations"]["get_wifi_guest"]
            self.assertTrue(board_guest_review_valid("get_wifi_guest",row,acceptance["reference_sha256"],root))
            self.assertFalse(board_guest_review_valid("get_wifi_guest",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/guest-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(board_guest_review_valid("get_wifi_guest",row,acceptance["reference_sha256"],root))

    def test_mandatory_read_receipts_are_source_only_and_fail_on_drift(self):
        import tempfile, shutil
        from prebuild_gate import MANDATORY_READ_OPS, MANDATORY_READ_FILES, MANDATORY_READ_LOGS, mandatory_read_review_valid
        ops=set(MANDATORY_READ_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in MANDATORY_READ_FILES|set(MANDATORY_READ_LOGS)|{"rebuild/oem-updated/mandatory-read-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["get_dhcp_config"]
            self.assertTrue(mandatory_read_review_valid("get_dhcp_config",row,self.a["reference_sha256"],root))
            self.assertFalse(mandatory_read_review_valid("get_dhcp_config",row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/read-only-adapter.sh"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(mandatory_read_review_valid("get_dhcp_config",row,self.a["reference_sha256"],root))

    def test_optional_source_review_and_drift(self):
        import tempfile, shutil
        from prebuild_gate import OPTIONAL_OPS,OPTIONAL_FILES,OPTIONAL_LOGS,optional_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(OPTIONAL_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(optional_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(optional_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in OPTIONAL_FILES|set(OPTIONAL_LOGS)|{"rebuild/oem-updated/optional-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["get_ddns"]
            self.assertTrue(optional_review_valid("get_ddns",row,acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/optional-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(optional_review_valid("get_ddns",row,acceptance["reference_sha256"],root))

    def test_optional_write_review_preserves_release_and_drift_guard(self):
        import tempfile, shutil
        from prebuild_gate import OPTIONAL_WRITE_OPS,OPTIONAL_WRITE_FILES,OPTIONAL_WRITE_LOGS,optional_write_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(OPTIONAL_WRITE_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        for op in ops:
            row=acceptance["operations"][op]
            self.assertFalse(optional_write_review_valid(op,row,"wrong_reference", BASE.parents[1]))
            self.assertFalse(optional_write_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in OPTIONAL_WRITE_FILES|set(OPTIONAL_WRITE_LOGS)|{"rebuild/oem-updated/optional-write-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["set_ddns"]
            self.assertTrue(optional_write_review_valid("set_ddns",row,acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/tools.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(optional_write_review_valid("set_ddns",row,acceptance["reference_sha256"],root))

    def test_lte_view_source_receipt_keeps_physical_release_locked(self):
        import tempfile, shutil
        from prebuild_gate import LTE_VIEW_OPS,LTE_VIEW_FILES,LTE_VIEW_LOGS,lte_view_review_valid
        ops=set(LTE_VIEW_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in LTE_VIEW_FILES|set(LTE_VIEW_LOGS)|{"rebuild/oem-updated/lte-view-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["set_4g_sim"]
            self.assertTrue(lte_view_review_valid("set_4g_sim",row,self.a["reference_sha256"],root))
            self.assertFalse(lte_view_review_valid("set_4g_sim",row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/lte-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(lte_view_review_valid("set_4g_sim",row,self.a["reference_sha256"],root))

    def test_lte_and_optional_receipts_reject_rehashed_failed_logs(self):
        import tempfile, shutil, hashlib
        from prebuild_gate import LTE_VIEW_FILES,LTE_VIEW_LOGS,lte_view_review_valid,OPTIONAL_WRITE_FILES,OPTIONAL_WRITE_LOGS,optional_write_review_valid
        for op,files,logs,name,validate in (
            ("set_4g_sim",LTE_VIEW_FILES,LTE_VIEW_LOGS,"lte-view",lte_view_review_valid),
            ("set_ddns",OPTIONAL_WRITE_FILES,OPTIONAL_WRITE_LOGS,"optional-write",optional_write_review_valid),
        ):
            with self.subTest(op=op), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                receipt="rebuild/oem-updated/"+name+"-source-review.json"
                for f in files|set(logs)|{receipt}:
                    target=root/f;target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(self.base.parents[1]/f,target)
                row=self.a["operations"][op]
                self.assertTrue(validate(op,row,self.a["reference_sha256"],root))
                f=next(reversed(logs))
                original=(root/f).read_text()
                r=json.loads((root/receipt).read_text())
                for bad in ("Ran 0 tests in 0.1s\n\nOK\n",original.replace("\nOK\n","\nFAILED (failures=1)\n"),original.replace("\nOK\n","\nOK (skipped=1)\n")):
                    (root/f).write_text(bad)
                    r["logs"][f]=hashlib.sha256((root/f).read_bytes()).hexdigest()
                    (root/receipt).write_text(json.dumps(r))
                    self.assertFalse(validate(op,row,self.a["reference_sha256"],root))

    def test_dhcp_reservation_source_receipt_retains_runtime_gate(self):
        import tempfile, shutil
        from prebuild_gate import DHCP_RESERVATION_OPS,DHCP_RESERVATION_FILES,DHCP_RESERVATION_LOGS,dhcp_reservation_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(DHCP_RESERVATION_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in DHCP_RESERVATION_FILES|set(DHCP_RESERVATION_LOGS)|{"rebuild/oem-updated/dhcp-reservation-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["delete_static_dhcp"]
            self.assertTrue(dhcp_reservation_review_valid("delete_static_dhcp",row,acceptance["reference_sha256"],root))
            self.assertFalse(dhcp_reservation_review_valid("delete_static_dhcp",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"scripts/tests/test_oem_dhcp_staged_transactions.py"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(dhcp_reservation_review_valid("delete_static_dhcp",row,acceptance["reference_sha256"],root))

    def test_route_read_and_reservation_add_source_only(self):
        from prebuild_gate import route_read_review_valid,dhcp_reservation_review_valid
        current = json.loads((BASE / "operation-acceptance.json").read_text())
        for op, valid, acceptance, root in (
            ("get_static_route", route_read_review_valid, current, BASE.parents[1]),
            ("set_static_dhcp", dhcp_reservation_review_valid, current, BASE.parents[1]),
        ):
            self.assertNotIn(op, actual_check_candidate(self.m, acceptance, root)[1])
            self.assertIn(op, check(self.m, acceptance)[1])
            row = acceptance["operations"][op]
            self.assertTrue(valid(op, row, acceptance["reference_sha256"], root))
            self.assertFalse(valid(op, row | {"state":"FUNCTIONAL_PASS"}, acceptance["reference_sha256"], root))
        # Read-only evidence cannot authorize a write by itself.
        row=self.a["operations"]["set_static_route"]
        self.a["operations"]["set_static_route"]=row|{"candidate_review":"oem-route-read-source-review.v1"}
        self.assertIn("set_static_route",check_candidate(self.m,self.a)[1])
        self.a["operations"]["set_static_route"]=row

    def test_maintenance_source_review_preserves_release_lock(self):
        import tempfile, shutil
        from prebuild_gate import MAINTENANCE_OPS,MAINTENANCE_FILES,MAINTENANCE_LOGS,maintenance_review_valid
        ops=set(MAINTENANCE_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in MAINTENANCE_FILES|set(MAINTENANCE_LOGS)|{"rebuild/oem-updated/maintenance-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["sysupgrade_upload_file"]
            self.assertTrue(maintenance_review_valid("sysupgrade_upload_file",row,self.a["reference_sha256"],root))
            self.assertFalse(maintenance_review_valid("sysupgrade_upload_file",row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"],root))
            path=root/"docs/oem-source-acceptance/maintenance-20261209/real-upload.txt"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(maintenance_review_valid("sysupgrade_upload_file",row,self.a["reference_sha256"],root))

    def test_route_write_receipt_retains_release_and_drift_gate(self):
        import tempfile, shutil
        from prebuild_gate import ROUTE_WRITE_FILES,ROUTE_WRITE_LOGS,route_write_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        op="set_static_route"
        self.assertNotIn(op,actual_check_candidate(self.m,acceptance,BASE.parents[1])[1])
        self.assertIn(op,check(self.m,acceptance)[1])
        row=acceptance["operations"][op]
        self.assertFalse(route_write_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ROUTE_WRITE_FILES|set(ROUTE_WRITE_LOGS)|{"rebuild/oem-updated/route-write-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            self.assertTrue(route_write_review_valid(op,row,acceptance["reference_sha256"],root))
            path=root/"scripts/tests/test_oem_route_staged_write.py"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(route_write_review_valid(op,row,acceptance["reference_sha256"],root))

    def test_backup_export_receipt_does_not_accept_restore(self):
        import tempfile, shutil
        from prebuild_gate import BACKUP_EXPORT_FILES,BACKUP_EXPORT_LOGS,backup_export_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        self.assertNotIn("sysupgrade_backup",actual_check_candidate(self.m,acceptance,BASE.parents[1])[1])
        self.assertTrue({"sysupgrade_backup","sysupgrade_backup_execute","sysupgrade_backup_upload"}.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in BACKUP_EXPORT_FILES|set(BACKUP_EXPORT_LOGS)|{"rebuild/oem-updated/backup-export-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["sysupgrade_backup"]
            self.assertTrue(backup_export_review_valid("sysupgrade_backup",row,acceptance["reference_sha256"],root))
            self.assertFalse(backup_export_review_valid("sysupgrade_backup_execute",row,acceptance["reference_sha256"],root))
            self.assertFalse(backup_export_review_valid("sysupgrade_backup",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"docs/oem-source-acceptance/backup-export-20261221/staged.txt"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(backup_export_review_valid("sysupgrade_backup",row,acceptance["reference_sha256"],root))

    def test_power_scope_source_only_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import POWER_OPS,POWER_FILES,POWER_LOGS,power_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(POWER_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for f in POWER_FILES|set(POWER_LOGS)|{"rebuild/oem-updated/power-source-review.json"}:
                dest=root/f;dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/f,dest)
            row=acceptance["operations"]["set_wifi_power"]
            self.assertTrue(power_review_valid("set_wifi_power",row,acceptance["reference_sha256"],root))
            self.assertFalse(power_review_valid("set_wifi_power",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/power-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(power_review_valid("set_wifi_power",row,acceptance["reference_sha256"],root))

    def test_restore_review_source_only_and_drift(self):
        import tempfile,shutil
        from prebuild_gate import RESTORE_OPS,RESTORE_FILES,RESTORE_LOGS,restore_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        ops=set(RESTORE_OPS)
        self.assertFalse(ops.intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(ops.issubset(check(self.m,acceptance)[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in RESTORE_FILES|set(RESTORE_LOGS)|{"rebuild/oem-updated/restore-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["sysupgrade_backup_execute"]
            self.assertTrue(restore_review_valid("sysupgrade_backup_execute",row,acceptance["reference_sha256"],root))
            self.assertFalse(restore_review_valid("sysupgrade_backup_execute",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"docs/oem-source-acceptance/restore-20261202/stage-delta.json"
            path.write_text(path.read_text()+"\n")
            self.assertFalse(restore_review_valid("sysupgrade_backup_execute",row,acceptance["reference_sha256"],root))

    def test_watchdog_scope_stays_source_only(self):
        from prebuild_gate import WATCHDOG_OPS,watchdog_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        self.assertFalse(set(WATCHDOG_OPS).intersection(actual_check_candidate(self.m,acceptance,BASE.parents[1])[1]))
        self.assertTrue(set(WATCHDOG_OPS).issubset(check(self.m,acceptance)[1]))
        for op in WATCHDOG_OPS:
            row=acceptance["operations"][op]
            self.assertTrue(watchdog_review_valid(op,row,acceptance["reference_sha256"], BASE.parents[1]))
            self.assertFalse(watchdog_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"], BASE.parents[1]))

    def test_active_lease_read_source_only(self):
        from prebuild_gate import mandatory_read_review_valid
        op="get_dhcp_allocation"
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        row=self.a["operations"][op]
        self.assertTrue(mandatory_read_review_valid(op,row,self.a["reference_sha256"], self.base.parents[1]))
        self.assertFalse(mandatory_read_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"], self.base.parents[1]))

    def test_guarded_dhcp_pool_write_is_source_only(self):
        from prebuild_gate import mandatory_read_review_valid
        op="set_dhcp_config"
        self.assertNotIn(op,check_candidate(self.m,self.a)[1])
        self.assertIn(op,check(self.m,self.a)[1])
        row=self.a["operations"][op]
        self.assertTrue(mandatory_read_review_valid(op,row,self.a["reference_sha256"], self.base.parents[1]))
        self.assertFalse(mandatory_read_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"], self.base.parents[1]))
        self.assertNotIn("set_lan_config",check_candidate(self.m,self.a)[1])
        self.assertIn("set_lan_config",check(self.m,self.a)[1])
        self.assertNotIn("set_wan_config",check_candidate(self.m,self.a)[1])
        self.assertIn("set_wan_config",check(self.m,self.a)[1])
        import copy
        read_only=copy.deepcopy(self.a)
        read_only["operations"]["set_wan_config"].pop("candidate_review")
        self.assertIn("set_wan_config",check_candidate(self.m,read_only)[1])

    def test_memory_session_and_password_have_separate_source_evidence(self):
        import tempfile,shutil
        from prebuild_gate import SESSION_OPS,SESSION_FILES,SESSION_LOGS,session_review_valid
        ops=set(SESSION_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        self.assertNotIn("change_password",check_candidate(self.m,self.a)[1])
        self.assertIn("change_password",check(self.m,self.a)[1])
        from prebuild_gate import password_review_valid
        self.assertFalse(password_review_valid("change_password", self.a["operations"]["change_password"], "other", self.base.parents[1]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in SESSION_FILES|set(SESSION_LOGS)|{"rebuild/oem-updated/session-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["login"]
            self.assertTrue(session_review_valid("login",row,self.a["reference_sha256"],root))
            self.assertFalse(session_review_valid("login",row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"],root))
            path=root/"scripts/tests/test_oem_session_memory.py"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(session_review_valid("login",row,self.a["reference_sha256"],root))

    def test_survey_scope_retains_release_gate(self):
        import tempfile,shutil
        from prebuild_gate import SURVEY_FILES,SURVEY_LOGS,survey_review_valid
        acceptance = json.loads((BASE / "operation-acceptance.json").read_text())
        self.assertNotIn("site_survey",actual_check_candidate(self.m,acceptance,BASE.parents[1])[1])
        self.assertIn("site_survey",check(self.m,acceptance)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in SURVEY_FILES|set(SURVEY_LOGS)|{"rebuild/oem-updated/survey-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=acceptance["operations"]["site_survey"]
            self.assertTrue(survey_review_valid("site_survey",row,acceptance["reference_sha256"],root))
            self.assertFalse(survey_review_valid("site_survey",row|{"state":"FUNCTIONAL_PASS"},acceptance["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/survey-method.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(survey_review_valid("site_survey",row,acceptance["reference_sha256"],root))

    def test_wan_read_retains_write_and_release_gates(self):
        import tempfile,shutil
        from prebuild_gate import WAN_READ_FILES,WAN_READ_LOGS,wan_read_review_valid
        self.assertNotIn("get_wan_config",check_candidate(self.m,self.a)[1])
        self.assertNotIn("set_wan_config",check_candidate(self.m,self.a)[1])
        self.assertIn("set_wan_config",check(self.m,self.a)[1])
        import copy
        read_only=copy.deepcopy(self.a)
        read_only["operations"]["set_wan_config"].pop("candidate_review")
        self.assertIn("set_wan_config",check_candidate(self.m,read_only)[1])
        self.assertIn("get_wan_config",check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in WAN_READ_FILES|set(WAN_READ_LOGS)|{"rebuild/oem-updated/wan-read-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["get_wan_config"]
            self.assertTrue(wan_read_review_valid("get_wan_config",row,self.a["reference_sha256"],root))
            self.assertFalse(wan_read_review_valid("set_wan_config",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/wan-read-method.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(wan_read_review_valid("get_wan_config",row,self.a["reference_sha256"],root))

    def test_masked_identity_receipt_keeps_modem_controls_and_release_locked(self):
        import tempfile,shutil
        from prebuild_gate import IMEI_FILES,IMEI_LOGS,imei_review_valid
        self.assertNotIn("get_imei",check_candidate(self.m,self.a)[1])
        self.assertIn("get_imei",check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in IMEI_FILES|set(IMEI_LOGS)|{"rebuild/oem-updated/imei-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["get_imei"]
            self.assertTrue(imei_review_valid("get_imei",row,self.a["reference_sha256"],root))
            self.assertFalse(imei_review_valid("set_imei",row,self.a["reference_sha256"],root))
            self.assertFalse(imei_review_valid("get_imei",row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/imei-read-method.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(imei_review_valid("get_imei",row,self.a["reference_sha256"],root))

    def test_smb_inventory_cannot_authorize_write_and_release(self):
        import tempfile,shutil
        from prebuild_gate import SMB_INVENTORY_FILES,SMB_INVENTORY_LOGS,smb_inventory_review_valid
        self.assertNotIn("get_samba_info",check_candidate(self.m,self.a)[1])
        # Disable-next-boot has independent source evidence. Inventory
        # acceptance alone must not authorize it, nor allow live release.
        self.assertNotIn("set_samba_status",check_candidate(self.m,self.a)[1])
        self.assertIn("set_samba_status",check(self.m,self.a)[1])
        import copy
        inventory_only=copy.deepcopy(self.a)
        inventory_only["operations"]["set_samba_status"].pop("candidate_review")
        self.assertIn("set_samba_status",check_candidate(self.m,inventory_only)[1])
        self.assertIn("get_samba_info",check(self.m,self.a)[1])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in SMB_INVENTORY_FILES|set(SMB_INVENTORY_LOGS)|{"rebuild/oem-updated/smb-inventory-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.base.parents[1]/name,target)
            row=self.a["operations"]["get_samba_info"]
            self.assertTrue(smb_inventory_review_valid("get_samba_info",row,self.a["reference_sha256"],root))
            self.assertFalse(smb_inventory_review_valid("set_samba_status",row,self.a["reference_sha256"],root))
            path=root/"scripts/tests/test_oem_smb_staged.py"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(smb_inventory_review_valid("get_samba_info",row,self.a["reference_sha256"],root))
