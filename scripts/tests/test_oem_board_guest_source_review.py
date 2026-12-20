"""Staged component contract, exact adapter bytes, no hardware claims."""
import hashlib,json,os,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
import sys
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from stage_inventory_digest import package_digest

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged reference required")
class BoardGuestReview(unittest.TestCase):
 def test_board_and_guest_staged_contract(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  manifest=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(manifest["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(manifest["flash_allowed"],False)
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  self.assertEqual((p/"files/usr/libexec/oem-updated/read-only-adapter").read_bytes(),(BASE/"backend/read-only-adapter.sh").read_bytes())
  www=p/"files/www"
  app=(www/"assets/js/app.d4300432.js").read_text()
  self.assertIn('get("/cgi-bin/webapi?op=get_web_msg")',app)
  self.assertIn('t("set_system",a.data)',app)
  status=(www/"assets/js/chunk-34ba628c.50981a9d.js").read_text()
  self.assertIn('get("/cgi-bin/webapi?op=get_web_msg")',status)
  self.assertIn('n=e.data,o=n.board,i=n.sysversion',status)
  guest=(www/"assets/js/chunk-2d0c11c7.1bbced5d.js").read_text()
  self.assertIn((BASE/"frontend/guest-view.js").read_text().strip().replace('/webapi?','/cgi-bin/webapi?'),guest)
  self.assertNotIn("op=set_wifi_guest",guest)
  self.assertIn('id="guest-status-read"',(www/"oem-tools/index.html").read_text())
  print("BOARD_AND_GUEST_STAGED_CONTRACT=2/2; BROWSER_UAT=NOT_RUN")
  print("STAGED_MANIFEST_SHA256=" + hashlib.sha256((p/"development-manifest.json").read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
