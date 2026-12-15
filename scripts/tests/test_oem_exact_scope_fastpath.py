"""Do not perform historical proof replay for exact current source pins."""
import copy,json,time,unittest
from pathlib import Path
from unittest.mock import patch
from exact_stage_receipt import PROOF,REFERENCE
from scoped_stage_receipt import SCOPES,valid,STAGER
from stage_transition_chain import transition
ROOT=Path(__file__).resolve().parents[2]
class ExactScopeFastPath(unittest.TestCase):
    def test_exact_scope_skips_historic_lookup_but_preserves_dependency_checks(self):
        proof=json.loads((ROOT/PROOF).read_text())
        scopes=[s for s in SCOPES if s.name in ("tunnel-inventory","disk-read","mesh-read","ntp","route-write")]
        self.assertEqual(len(scopes),5)
        for scope in scopes:
            legacy=json.loads((ROOT/scope.legacy).read_text())
            self.assertEqual(legacy["source_sha256"][str(STAGER)],proof["source_stage_sha256"])
            with patch("openvpn_observation_review.prior_proof",side_effect=AssertionError("unneeded historical lookup")):
                self.assertIsNone(transition(ROOT,legacy,scope,REFERENCE,proof))
                self.assertTrue(valid(ROOT,legacy,REFERENCE,scope),scope.name)
            bad=copy.deepcopy(legacy)
            bad["source_sha256"][str(STAGER)]="0"*64
            self.assertFalse(valid(ROOT,bad,REFERENCE,scope),scope.name)
        print("EXACT_SCOPE_FASTPATH=PASS; HISTORICAL_DRIFT_REJECTED=PASS; NO_RECEIPT_OR_GATE_RELAXATION")
