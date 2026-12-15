"""Composed exact component transitions, never physical or release approval."""
import copy,json,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,REFERENCE
from scoped_stage_receipt import SCOPES,STRICT_STAGER_SCOPES,valid
from stage_transition_chain import transition,OBS_DISJOINT
from wifi_observation_review import previous_stager,ASSET
from wifi_regulatory_review import retained,ASSETS
ROOT=Path(__file__).resolve().parents[2]
def load(name):return json.loads((ROOT/name).read_text())
class StageChain(unittest.TestCase):
    def test_both_component_proofs_retained(self):
        proof=load(PROOF)
        self.assertIsNotNone(previous_stager(ROOT,proof))
        self.assertTrue(retained(ROOT,proof))
        for name in (ASSET,*ASSETS,"files/www/cgi-bin/webapi"):
            bad=copy.deepcopy(proof);bad["files"][name]="0"*64
            self.assertIsNone(previous_stager(ROOT,bad))
            self.assertFalse(retained(ROOT,bad))
    def test_independent_scopes_and_sensitive_exclusions(self):
        proof=load(PROOF)
        observed=set()
        for scope in SCOPES:
            legacy=load(scope.legacy)
            result=transition(ROOT,legacy,scope,REFERENCE,proof)
            if scope.name in STRICT_STAGER_SCOPES or scope.name in ("dashboard-current","monitor","lte-view","mandatory-read"):
                self.assertIsNone(result,scope.name)
            if result:
                self.assertIn(scope.name,OBS_DISJOINT)
                self.assertTrue(valid(ROOT,legacy,REFERENCE,scope),scope.name)
                observed.add(scope.name)
                bad=copy.deepcopy(legacy);bad["source_sha256"]["rebuild/oem-updated/stage_variant.py"]="0"*64
                self.assertIsNone(transition(ROOT,bad,scope,REFERENCE,proof))
        # Current exact receipts replace the need for historical replay.
        # Verify that every formerly independent scope remains either
        # exactly current or valid through its reviewed transition.
        covered=set(observed)
        for scope in SCOPES:
            if scope.name not in OBS_DISJOINT:continue
            legacy=load(scope.legacy)
            if legacy["source_sha256"].get("rebuild/oem-updated/stage_variant.py")==proof["source_stage_sha256"]:
                self.assertIsNone(transition(ROOT,legacy,scope,REFERENCE,proof),scope.name)
                self.assertTrue(valid(ROOT,legacy,REFERENCE,scope),scope.name)
                covered.add(scope.name)
        self.assertGreaterEqual(len(covered),14)
