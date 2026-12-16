import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from release_maintenance_review import *
ROOT=Path(__file__).resolve().parents[2]
class ReleaseMaintenanceReview(unittest.TestCase):
    def test_exact_source_and_no_release_grant(self):
        stage=json.loads((ROOT/PROOF).read_text())
        self.assertTrue(evidence_valid(ROOT,stage))
        reg=json.loads((ROOT/"rebuild/oem-updated/operation-acceptance.json").read_text())
        for op in OPS:
            self.assertTrue(review_valid(op,reg["operations"][op],REFERENCE,ROOT))
            bad=copy.deepcopy(reg["operations"][op]);bad["state"]="FUNCTIONAL_PASS"
            self.assertFalse(review_valid(op,bad,REFERENCE,ROOT))
        from prebuild_gate import check
        self.assertEqual(len(check({"reference_sha256":REFERENCE,"operations":list(reg["operations"])},reg)[1]),158)
        bad=copy.deepcopy(stage);bad["files"]["files/www/cgi-bin/oem-maintenance"]="0"*64
        self.assertFalse(evidence_valid(ROOT,bad))
        for path in (BINDING,DIR+"real-crypto/tests.txt",DIR+"ci.json","rebuild/oem-updated/backend/release-maintenance.sh"):
            def digest(p):return "0"*64 if str(p).endswith(path) else sha(p)
            with patch("release_maintenance_review.sha",side_effect=digest):
                self.assertFalse(evidence_valid(ROOT,stage))
