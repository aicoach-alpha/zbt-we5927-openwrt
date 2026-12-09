"""Exercise actual staged legacy status callback without vendor random masking."""
import os, subprocess, unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class DashboardTruth(unittest.TestCase):
    def test_high_cpu_not_randomly_suppressed(self):
        p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/home.5db31f8c.js"
        js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const text=fs.readFileSync(process.argv[1],'utf8');
const a=text.indexOf('get_system_status:function()'),b=text.indexOf(',get_topology:function',a);
assert(a>=0&&b>a);
const method=text.slice(a,b);
const c=vm.runInNewContext('({'+method+'})',{Math:{random:()=>0,floor:Math.floor},console:{log:()=>{}}});
(async()=>{
 for(const cpu of ['95','100','81','0','']){
  const actual={code:'1',cpu_usage:cpu};
  const v={resp:{device:null},$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_system_status');return actual;}}};
  c.get_system_status.call(v);await new Promise(resolve=>setImmediate(resolve));
  assert.strictEqual(actual.cpu_usage,cpu);
  assert.strictEqual(v.resp.device.cpu_usage,cpu);
 }
})().catch(e=>{console.error(e);process.exit(1)});
"""
        subprocess.run(["node","-e",js,str(p)],check=True,timeout=8)

if __name__=="__main__":
    unittest.main()
