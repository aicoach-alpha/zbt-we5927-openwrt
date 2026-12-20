"""Verify actual combined LAN/WAN and dashboard assets; source-only."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
import sys
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from stage_inventory_digest import package_digest

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class MonitorStaged(unittest.TestCase):
 def test_exact_interface_status_components(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  manifest=p/"development-manifest.json"
  m=json.loads(manifest.read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  for n,s in (("files/www/cgi-bin/webapi","backend/webapi"),("files/usr/libexec/oem-updated/read-only-adapter","backend/read-only-adapter.sh"),("files/usr/libexec/oem-updated/home-adapter","backend/home-adapter.sh")):
   self.assertEqual((p/n).read_bytes(),(BASE/s).read_bytes())
  assets=p/"files/www/assets/js"
  for iface,name in (("lan","chunk-2d22c110.8a7728fb.js"),("wan","chunk-4f3e33ae.e79f6535.js")):
   path=assets/name;s=path.read_text()
   helper=(BASE/"frontend/interface-status-methods.js").read_text().strip().replace("__IFACE__",iface).replace("/webapi?","/cgi-bin/webapi?")
   self.assertEqual(s.count(helper),1)
   self.assertEqual(s.count("this.invalidateInterfaceStatus()"),2)
   self.assertIn("observedStatusValue(",s)
   subprocess.run(["node","--check",str(path)],check=True,timeout=8)
   print("COMPONENT_SHA256 "+name+" "+hashlib.sha256(path.read_bytes()).hexdigest())
  home=assets/"home.5db31f8c.js"
  subprocess.run(["node","--check",str(home)],check=True,timeout=8)
  print("COMPONENT_SHA256 "+home.name+" "+hashlib.sha256(home.read_bytes()).hexdigest())
  print("STAGED_INTERFACE_MONITOR=2/2; BROWSER_UAT=NOT_RUN")
  print("STAGED_MANIFEST_SHA256="+hashlib.sha256(manifest.read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
