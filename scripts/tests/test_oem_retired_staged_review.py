"""Exact staged-asset source review, not browser or runtime acceptance."""
import hashlib,json,os,unittest,sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]/"rebuild/oem-updated"
sys.path.insert(0,str(BASE))
from frontend.legacy_request_audit import audit,RETIRED
SIX=RETIRED-{"mesh_botton","set_disk","set_port"}
from stage_inventory_digest import package_digest

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"reviewed staged package required")
class StagedReview(unittest.TestCase):
 def test_exact_retired_assets(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  www=p/"files/www"
  assets=[f for f in www.rglob("*") if f.is_file() and f.suffix in (".js",".html")]
  self.assertGreater(len(assets),0)
  self.assertEqual(set(audit(www)),RETIRED)
  self.assertEqual(set(m["retired_literal_operation_audit"]["operations"]),RETIRED)
  self.assertEqual(m["retired_literal_operation_audit"]["literal_requests_found"],0)
  for op in SIX:
   self.assertFalse(any(op in f.read_text() for f in assets),op)
  for name in ("chunk-33a47ebe.c8f6e7f1.js","chunk-2d213e1f.23b815a9.js"):
   s=(www/"assets/js"/name).read_text()
   self.assertIn("/oem-tools/#smb-refresh",s)
   self.assertIn((BASE/"frontend/smb-view.js").read_text().strip(),s)
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  print("RETIRED_LITERAL_AUDIT=9/9; SIX_RAW_TOKENS_ABSENT=6/6; SMB_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN")
  print("STAGED_MANIFEST_SHA256="+hashlib.sha256((p/"development-manifest.json").read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
