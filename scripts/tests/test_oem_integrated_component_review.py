import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from integrated_component_review import *
ROOT=Path(__file__).resolve().parents[2]
class IntegratedComponents(unittest.TestCase):
    def test_exact_source_and_denials(self):
        stage=json.loads((ROOT/PROOF).read_text());ops=verified(ROOT,stage)
        self.assertEqual(len(ops),36)
        reg=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())
        self.assertTrue(all(reg["operations"][op]==row for op,row in ops.items()))
        with patch("stage_modules.assemble", return_value=b"stale module assembly"):
            self.assertEqual(verified(ROOT, stage), {})
        self.assertNotIn("reset",ops)
        self.assertNotIn("reboot",ops)
        bad=copy.deepcopy(stage);bad["files"]["files/www/cgi-bin/webapi"]="0"*64
        self.assertEqual(verified(ROOT,bad),{})
        for p in (BINDING,DIR+"ci.json",DIR+"legacy/legacy_read.txt","rebuild/oem-updated/stage_variant.py"):
            def digest(f):return "0"*64 if str(f).endswith(p) else sha(f)
            with patch("integrated_component_review.sha",side_effect=digest):
                self.assertEqual(verified(ROOT,stage),{})
        self.assertEqual(verified(ROOT,stage|{"flash_allowed":True}),{})

    def test_matching_but_unpinned_reference_cannot_reuse_integrated_evidence(self):
        from prebuild_gate import check_candidate
        reg=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())
        # Both declarations agree with each other, but not the tested vendor.
        reg["reference_sha256"]="0"*64
        manifest={"reference_sha256":"0"*64,"operations":list(reg["operations"])}
        with patch("prebuild_gate.integrated_component_reviews") as evidence:
            _,blocked,_=check_candidate(manifest,reg,ROOT)
            evidence.assert_not_called()
        ops=verified(ROOT,json.loads((ROOT/PROOF).read_text()))
        self.assertTrue(set(ops)<=set(blocked))
