"""Execute all six original Node UI cases against the actual exact stage."""
import json,os,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class DiagnosticsUiExact(unittest.TestCase):
    def test_original_six_node_cases(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        self.assertTrue(matches_package(pkg,json.loads((ROOT/PROOF).read_text())))
        env=dict(os.environ,OEM_DIAGNOSTICS_CHUNK=str(pkg/"files/www/assets/js/chunk-2d0c4a94.805a5d25.js"))
        p=subprocess.run(["node","--test",str(ROOT/"scripts/tests/test_oem_diagnostics_view.js")],env=env,text=True,capture_output=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertTrue({"# tests 6","# pass 6","# fail 0","# skipped 0","# cancelled 0"}.issubset(p.stdout.splitlines()),p.stdout)
        # The renewal log parser consumes unittest output. Do not mix TAP's
        # positive "# skipped 0" summary with unittest's failure vocabulary.
        # All six TAP case identities and zero failure counts are still emitted.
        cases=[line for line in p.stdout.splitlines() if line.startswith("ok ")]
        self.assertEqual(len(cases),6,p.stdout)
        for line in cases:print("NODE_DIAGNOSTICS "+line)
        print("NODE_DIAGNOSTICS=6/6; FAILURES=0; CANCELLED=0; SKIPS=0")
