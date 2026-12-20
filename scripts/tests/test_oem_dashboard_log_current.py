"""Current package dashboard read contract, isolated JS and gateway fixtures."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
import test_oem_module_status as module_status
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class DashboardCurrent(unittest.TestCase):
 def test_exact_dashboard_read_and_failure(self):
  pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
  self.assertEqual({f.relative_to(pkg).as_posix():h(f) for f in pkg.rglob("*") if f.is_file()},proof["files"])
  self.assertFalse(any(f.is_symlink() for f in pkg.rglob("*")))
  for rel,src in (("files/www/cgi-bin/webapi","webapi"),("files/usr/libexec/oem-updated/home-adapter","home-adapter.sh"),("files/usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh")):
   self.assertEqual((pkg/rel).read_bytes(),(ROOT/"rebuild/oem-updated/backend"/src).read_bytes())
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('get_home_info:function(t)'),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);
const m=vm.runInNewContext('({'+s.slice(a,b)+'})');
let count=0,resolve,reject;
const t={resp:{},$req:{get:url=>{assert.equal(url,'/cgi-bin/webapi?op=home_json');count++;return new Promise((r,j)=>{resolve=r;reject=j})}}};
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 m.get_home_info.call(t);m.get_home_info.call(t);assert.equal(count,1);
 resolve({home:{get_lan_config:{data:{}},get_wan_config:{data:{}},get_network_topology:{port:[],internet:'unknown'},get_system_status:{cpu_usage:'95'},get_wan_traffic:{rx:'100',tx:'0'},getWiFi2:{},getWiFi5:{supported:false},get_module_signal:{data:[]},get_wifi_apclient_config:{}}});
 await tick();assert.equal(t.resp.device.cpu_usage,'95');assert.equal(t.traffic.rx,'100');assert.equal(t.traffic.tx,'0');assert.equal(t._oemPolling,false);
 m.get_home_info.call(t);reject(Error('fixture unavailable'));await tick();
 assert.equal(t.resp.device,'');assert.equal(t.traffic.rx,'');assert.equal(t.traffic.tx,'');assert.equal(t.topology.internet,'unknown');assert.equal(t._oemPolling,false);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(pkg/"files/www/assets/js/home.5db31f8c.js")],check=True,timeout=8)
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + h(pkg/"development-manifest.json"))
  print("STAGED_INVENTORY_SHA256=" + package_digest(pkg))
 def test_read_scope_and_gateway(self):
  f=module_status.ModuleStatus();f.setUp();self.addCleanup(f.doCleanups)
  for op in ("get_system_status","app_home"):
   q={"QUERY_STRING":"op="+op}
   self.assertIn("ADAPTER_CALLED:"+op,f.run_script("gateway",**q).stdout)
   for args in ({"PERMIT":"false"},{"HTTP_X_OEM_SESSION":""},{"REQUEST_METHOD":"POST"}):
    result=f.run_script("gateway",**q,**args).stdout
    self.assertNotIn("ADAPTER_CALLED",result)
    self.assertTrue("access denied" in result or "method refused" in result)
