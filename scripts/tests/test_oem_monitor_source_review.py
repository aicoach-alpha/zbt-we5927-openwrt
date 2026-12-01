"""Source acceptance only: exact staged dashboard edits and GET-only boundary."""
import ast,hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
import test_oem_module_status as module_status
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
OPS=("get_port","get_network_topology","get_wan_traffic","get_lan_status","get_wan_status")
class MonitorSourceReview(unittest.TestCase):
 def test_gateway_scope_and_methods(self):
  f=module_status.ModuleStatus();f.setUp();self.addCleanup(f.doCleanups)
  for op in OPS:
   with self.subTest(op=op):
    args={"QUERY_STRING":"op="+op}
    self.assertIn("ADAPTER_CALLED:"+op,f.run_script("gateway",**args).stdout)
    for options in ({"PERMIT":"false"},{"HTTP_X_OEM_SESSION":""},{"REQUEST_METHOD":"POST"}):
     out=f.run_script("gateway",**args,**options).stdout
     self.assertNotIn("ADAPTER_CALLED",out)
     self.assertTrue("access denied" in out or "method refused" in out)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_dashboard_source(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  tree=ast.parse((BASE/"stage_variant.py").read_text())
  edits=next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="edits" for t in n.targets) and isinstance(n.value,ast.Tuple) and "Math.random" in ast.unparse(n.value))
  code=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/home.5db31f8c.js"]).decode()
  for a,b in edits:
   self.assertEqual(code.count(a),1);code=code.replace(a,b)
  start=code.index("dialogGps:function()");end=code.index("format_value:function",start)
  self.assertEqual(hashlib.sha256(code[start:end].encode()).hexdigest(),"4023ef753cc614deff1f7622d6cd309366a8eabd0df40c2e4292d0a5cf739bb4")
  button='1==t.$config.isGps?i("span",{on:{click:t.dialogGps}},[t._v("GPS")]):t._e()'
  self.assertEqual(code.count(button),1)
  code=(code[:start]+code[end:]).replace(button,"t._e()")
  self.assertIn('internet:"unknown"',code);self.assertIn("e._oemPolling=false",code)
  self.assertIn('t.traffic.tx===""||t.traffic.tx==null?null',code)
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/"home.js";p.write_text(code);subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=8)
  print("EXACT_DASHBOARD_PATCH=PASS; BROWSER_UAT=NOT_RUN")
