import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from exact_stage_receipt import PROOF
from maintenance_stage_transition import predecessor,DIR,ASSET
ROOT=Path(__file__).resolve().parents[2]
class InterlockStageTransition(unittest.TestCase):
    def test_exact_and_denials(self):
        proof=json.loads((ROOT/PROOF).read_text())
        self.assertEqual(predecessor(ROOT,proof),json.loads((ROOT/DIR/"baseline-stage.json").read_text()))
        for n in (ASSET,"files/www/cgi-bin/webapi","files/www/oem-tools/tools.js"):
            bad=copy.deepcopy(proof);bad["files"][n]="0"*64
            self.assertIsNone(predecessor(ROOT,bad))
        from maintenance_stage_transition import sha
        for path in (DIR+"retry-report.json",DIR+"stage-interlock.txt",DIR+"retry-ci.json"):
            def digest(p):
                return "0"*64 if str(p).endswith(path) else sha(p)
            with patch("maintenance_stage_transition.sha",side_effect=digest):
                self.assertIsNone(predecessor(ROOT,proof))
