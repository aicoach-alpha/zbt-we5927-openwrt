import copy
import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "rebuild/oem-updated"
sys.path.insert(0, str(BASE))
from prebuild_gate import check, check_candidate, retired_review_valid

class PrebuildGate(unittest.TestCase):
    def setUp(self):
        self.a = json.loads((BASE / "operation-acceptance.json").read_text())
        self.m = {"reference_sha256": self.a["reference_sha256"],
                  "operations": dict.fromkeys(self.a["operations"])}

    def test_actual_inventory_blocks_incomplete_operations(self):
        counts, blocked, gates = check(self.m, self.a)
        self.assertEqual(sum(counts.values()), 158)
        self.assertIn("get_module_status", blocked)
        self.assertIn("full_ui_integration", gates)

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
        ops=REVIEWED_RETIRED_OPS
        self.assertEqual(len(ops),8)
        _,candidate,_=check_candidate(self.m,self.a)
        _,release,_=check(self.m,self.a)
        self.assertFalse(ops.intersection(candidate))
        self.assertTrue(ops.issubset(release))
        for op in ops:
            row=self.a["operations"][op]
            self.assertFalse(retired_review_valid(op,row,"wrong_reference"))
            self.assertFalse(retired_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"]))
            row["state"]="REVIEWED_DISABLED_PASS"
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check_candidate(self.m,self.a)[1]))

    def test_changed_source_reopens_retired_review(self):
        import tempfile,shutil
        from prebuild_gate import REVIEW_SOURCE_FILES, REVIEW_LOGS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in REVIEW_SOURCE_FILES|set(REVIEW_LOGS)|{"rebuild/oem-updated/retired-actions-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=self.a["operations"]["set_port"]
            self.assertTrue(retired_review_valid("set_port",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/backend/webapi"
            path.write_text(path.read_text()+"\n# drift\n")
            self.assertFalse(retired_review_valid("set_port",row,self.a["reference_sha256"],root))

    def test_local_ui_scope_receipt_preserves_release_block(self):
        import tempfile, shutil
        from prebuild_gate import LOCAL_UI_OPS, LOCAL_UI_FILES, LOCAL_UI_LOGS, local_ui_review_valid
        ops=set(LOCAL_UI_OPS)
        self.assertFalse(ops.intersection(check_candidate(self.m,self.a)[1]))
        self.assertTrue(ops.issubset(check(self.m,self.a)[1]))
        for op in ops:
            row=self.a["operations"][op]
            self.assertFalse(local_ui_review_valid(op,row,"wrong_reference"))
            self.assertFalse(local_ui_review_valid(op,row|{"state":"FUNCTIONAL_PASS"},self.a["reference_sha256"]))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in LOCAL_UI_FILES|set(LOCAL_UI_LOGS)|{"rebuild/oem-updated/local-ui-source-review.json"}:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(BASE.parents[1]/name,target)
            row=self.a["operations"]["language_get"]
            self.assertTrue(local_ui_review_valid("language_get",row,self.a["reference_sha256"],root))
            path=root/"rebuild/oem-updated/frontend/smb-view.js"
            path.write_text(path.read_text()+"\n// drift\n")
            self.assertFalse(local_ui_review_valid("language_get",row,self.a["reference_sha256"],root))
