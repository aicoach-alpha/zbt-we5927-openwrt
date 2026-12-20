"""Check actual staged local language behavior without network or router access."""
import ast,hashlib,json,os,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
from stage_inventory_digest import package_digest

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

    def test_exact_stage_redirects_both_retired_smb_editors(self):
        pkg = Path(os.environ["VECI_TEST_OEM_STAGED"])
        proof = json.loads((ROOT / "docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_bytes())
        self.assertTrue(matches_package(pkg, proof))
        view = (ROOT / "rebuild/oem-updated/frontend/smb-view.js").read_text().strip()
        for name in ("chunk-33a47ebe.c8f6e7f1.js", "chunk-2d213e1f.23b815a9.js"):
            with self.subTest(name=name):
                code = (pkg / "files/www/assets/js" / name).read_text()
                self.assertIn(view, code)
                self.assertIn("/oem-tools/#smb-refresh", code)
                self.assertNotIn("op=set_samba_info", code)
        manifest = (pkg / "development-manifest.json").read_bytes()
        print("STAGED_MANIFEST_SHA256=" + hashlib.sha256(manifest).hexdigest())
        print("STAGED_INVENTORY_SHA256=" + package_digest(pkg))
