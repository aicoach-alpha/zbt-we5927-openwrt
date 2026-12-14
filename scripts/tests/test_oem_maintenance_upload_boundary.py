"""Repeat isolated upload denial/verify-only contract on exact staged bytes."""
import json,os,subprocess,sys,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class MaintenanceUploadBoundary(unittest.TestCase):
    def test_exact_staged_verify_boundary(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        self.assertTrue(matches_package(pkg,json.loads((ROOT/PROOF).read_text())))
        self.assertEqual((pkg/"files/www/cgi-bin/oem-verify").read_bytes(),(ROOT/"rebuild/oem-updated/backend/verify-only.sh").read_bytes())
        self.assertEqual((pkg/"files/usr/libexec/oem-updated/shared-verify").read_bytes(),(ROOT/"rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify").read_bytes())
        env=dict(os.environ)
        for n in ("VECI_TEST_SIGNED_IMAGE","VECI_TEST_PUBLIC_KEY"):env.pop(n,None)
        p=subprocess.run([sys.executable,"-m","unittest","-v","test_oem_signed_upload.OemUpload.test_positive_verify_only_and_denials"],env=env,capture_output=True,text=True,timeout=25)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn("FIXTURE_UPLOAD_BOUNDARY=PASS; REAL_CRYPTO=NOT_RUN",p.stdout+p.stderr)
        self.assertIn("Ran 1 test",p.stdout+p.stderr)
        self.assertIn("\nOK\n",p.stdout+p.stderr)
        print("EXACT_VERIFY_BOUNDARY=PASS; REAL_CRYPTO=NOT_RUN; INSTALL=NOT_RUN")
