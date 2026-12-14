"""Execute the pinned survey callbacks in the exact staged assets, offline."""
import json,os,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class SurveyExactStage(unittest.TestCase):
    def test_both_stock_survey_callbacks(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        self.assertTrue(matches_package(pkg,json.loads((ROOT/PROOF).read_text())))
        p=subprocess.run(["node",str(ROOT/"scripts/tests/test_oem_survey_view.cjs"),str(pkg)],capture_output=True,text=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(p.stdout.splitlines(),["chunk-2d0a421e.a9021053.js PASS","chunk-74ad2fa9.83e873d7.js PASS"])
        print(p.stdout,end="")
