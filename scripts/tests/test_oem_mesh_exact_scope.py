"""Exact staged mesh read and existing gateway access scope."""
import json,os,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
import test_oem_module_status as module_status

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class MeshScope(unittest.TestCase):
 def test_stage_and_gateway(self):
  pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  self.assertTrue(matches_package(pkg,proof))
  for file,src in (("files/www/cgi-bin/webapi","webapi"),("files/usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh")):
   self.assertEqual((pkg/file).read_bytes(),(ROOT/"rebuild/oem-updated/backend"/src).read_bytes())
  f=module_status.ModuleStatus();f.setUp();self.addCleanup(f.doCleanups)
  q={"QUERY_STRING":"op=get_mesh_topology"}
  self.assertIn("ADAPTER_CALLED:get_mesh_topology",f.run_script("gateway",**q).stdout)
  for args in ({"PERMIT":"false"},{"HTTP_X_OEM_SESSION":""},{"REQUEST_METHOD":"POST"}):
   res=f.run_script("gateway",**q,**args).stdout
   self.assertNotIn("ADAPTER_CALLED",res)
   self.assertTrue("access denied" in res or "method refused" in res)
  for method in ("GET","POST"):
   res=f.run_script("gateway",QUERY_STRING="op=mesh_botton",REQUEST_METHOD=method).stdout
   self.assertIn("not supported",res)
   self.assertNotIn("ADAPTER_CALLED",res)
