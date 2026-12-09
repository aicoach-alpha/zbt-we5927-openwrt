import hashlib,json,os,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class LanProof(unittest.TestCase):
 def test_exact_staged_lan_write_and_native_evidence(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"]);b=ROOT/"rebuild/oem-updated"
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  r=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  self.assertIs(r["flash_allowed"],False)
  self.assertEqual(sha(p/"development-manifest.json"),r["manifest_sha256"])
  self.assertEqual(sha(b/"stage_variant.py"),r["source_stage_sha256"])
  f=p/"files/www/assets/js/chunk-2d22c110.8a7728fb.js"
  self.assertEqual(sha(f),r["files"]["files/www/assets/js/"+f.name])
  for n in ("read-only-adapter","write-adapter"):
   self.assertEqual((p/"files/usr/libexec/oem-updated"/n).read_bytes(),(b/"backend"/(n+".sh")).read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(b/"backend/webapi").read_bytes())
  n=json.loads((ROOT/"rebuild/veci-v2/contracts/owner-final-source-evidence.json").read_text())["modules"]["interface_wan_lan"]
  self.assertEqual(n["status"],"pass")
  for f,h in n["source_sha256"].items():self.assertEqual(sha(ROOT/f),h,f)
  self.assertEqual(sha(ROOT/n["receipt"]["log_file"]),n["receipt"]["log_sha256"])
  print("EXACT_LAN_WRITE_STAGE=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN")
