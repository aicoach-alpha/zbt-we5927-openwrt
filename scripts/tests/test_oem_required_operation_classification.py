"""A reviewed disabled label cannot retire a mandatory OEM operation."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from prebuild_gate import check, check_candidate, DISABLED_SOURCE_OPS


class RequiredOperations(unittest.TestCase):
    def test_required_operations_cannot_borrow_a_radio_denial(self):
        registry = json.loads((ROOT / "rebuild/oem-updated/operation-acceptance.json").read_bytes())
        operations = registry["operations"]
        approved = {op for op, row in operations.items() if row["state"] == "SOURCE_DISABLED_REVIEWED"}
        self.assertEqual(approved, DISABLED_SOURCE_OPS)
        for op in ("change_password", "sysupgrade_upload_file"):
            operations[op] = copy.deepcopy(operations["getWiFi5"])
        operations["sysupgrade_upload_file"]["state"] = "REVIEWED_DISABLED_PASS"
        manifest = {"reference_sha256": registry["reference_sha256"], "operations": list(operations)}
        blocked = check_candidate(manifest, registry, ROOT)[1]
        self.assertIn("change_password", blocked)
        self.assertIn("sysupgrade_upload_file", blocked)
        operations["sysupgrade_upload_file"] = {"state": "REVIEWED_DISABLED_PASS", "evidence": ["receipt"]}
        self.assertIn("sysupgrade_upload_file", check(manifest, registry)[1])
