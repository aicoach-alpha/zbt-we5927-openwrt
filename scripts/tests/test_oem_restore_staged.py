"""Exact shared restore UI/CGI staging, source only."""
import json,os,hashlib,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SHARED=ROOT/"rebuild/veci-v2/packages/veci-v2-ui/files/www"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class RestoreStage(unittest.TestCase):
 def test_exact_shared_restore_stage(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  self.assertEqual((p/"files/www/oem-tools/backup.js").read_bytes(),(SHARED/"veci2/backup.js").read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/veci2-restore").read_bytes(),(SHARED/"cgi-bin/veci2-restore").read_bytes())
  html=(p/"files/www/oem-tools/index.html").read_text()
  for name in ("backup-restore-file","backup-restore-check","backup-restore-apply","backup-restore-message"):
   self.assertEqual(html.count('id="'+name+'"'),1)
  self.assertIn('id="backup-restore-apply" type="button" disabled',html)
  self.assertIn('src="backup.js"',html)
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + hashlib.sha256((p/'development-manifest.json').read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print("EXACT_RESTORE_STAGE=PASS; APPLY=MOCK_ONLY; BROWSER_UAT=NOT_RUN")
