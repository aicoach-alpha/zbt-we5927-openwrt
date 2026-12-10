"""Actual staged CGI routes; isolated native Ethernet discovery provider."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
import test_oem_module_status as fixtures

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class PppoeExactScope(unittest.TestCase):
 def test_stage_and_gateway(self):
  pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  self.assertTrue(matches_package(pkg,proof))
  for file,src in (("files/www/cgi-bin/webapi","webapi"),("files/usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh"),("files/usr/libexec/oem-updated/write-adapter","write-adapter.sh")):
   self.assertEqual((pkg/file).read_bytes(),(ROOT/"rebuild/oem-updated/backend"/src).read_bytes())
  f=fixtures.ModuleStatus();f.setUp();self.addCleanup(f.doCleanups)
  g=f.root/"gateway"
  g.write_text(g.read_text().replace("/usr/libexec/oem-updated/write-adapter",str(f.root/"gateway-adapter")))
  for op in ("pppoe_disconnect","pppoe_reconnect","pppoe_detection"):
   q={"QUERY_STRING":"op="+op}
   self.assertIn("method refused",f.run_script("gateway",**q).stdout)
   for patch in ({"HTTP_X_OEM_SESSION":""},{"PERMIT":"false"}):
    out=f.run_script("gateway",**q,REQUEST_METHOD="POST",**patch).stdout
    self.assertIn("access denied",out);self.assertNotIn("ADAPTER_CALLED",out)
   self.assertIn("JSON required",f.run_script("gateway",**q,REQUEST_METHOD="POST").stdout)
   p=subprocess.run(["sh",str(g)],env=dict(f.env,**q,REQUEST_METHOD="POST",CONTENT_TYPE="application/json",CONTENT_LENGTH="2"),input="{}",text=True,capture_output=True,timeout=5)
   self.assertIn("ADAPTER_CALLED:"+op,p.stdout)
  self.assertIn("ADAPTER_CALLED:get_pppoe_status",f.run_script("gateway",QUERY_STRING="op=get_pppoe_status").stdout)
  self.assertIn("method refused",f.run_script("gateway",QUERY_STRING="op=get_pppoe_status",REQUEST_METHOD="POST").stdout)
