"""Check actual staged local language behavior without network or router access."""
import ast,json,os,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class StagedLocalLanguage(unittest.TestCase):
    def test_exact_stage_local_preferences_and_no_legacy_requests(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
        self.assertTrue(matches_package(pkg,proof))
        app=(pkg/"files/www/assets/js/app.d4300432.js").read_text()
        tree=ast.parse((ROOT/"rebuild/oem-updated/stage_variant.py").read_text())
        for name in ("language_new","lang_local"):
            expected=next(ast.literal_eval(x.value) for x in ast.walk(tree)
                          if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in x.targets))
            self.assertIn(expected,app)
        for op in ("language_get","language_set"):
            self.assertNotIn("op="+op,app)
        self.assertNotIn('localStorage.setItem("en","en")',app)
        self.assertIn('localStorage.setItem("lang","en")',app)
