"""Exercise actual staged LAN save methods with a mock transport."""
import os,subprocess,unittest
from pathlib import Path
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact staged package required')
class LanWriteStage(unittest.TestCase):
 def test_confirmation_single_flight_and_readback(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])/'files/www/assets/js/chunk-2d22c110.8a7728fb.js'
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('get_lan_config:function()'),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);
let consent=false,response,posts=[],resolve,success=0,errors=0;
const m=vm.runInNewContext('({'+s.slice(a,b)+'})',{window:{confirm:()=>consent}});
const v={...m,isValidIP:()=>true,$message:{success:()=>success++,error:()=>errors++},$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:{ipaddr:'192.0.2.1',netmask:'255.255.255.0'}};
 await v.get_lan_config();v.ipaddr='192.0.2.2';v.set_lan_config();assert.equal(posts.length,0);
 consent=true;v.set_lan_config();v.set_lan_config();assert.equal(posts.length,1);
 assert.equal(posts[0][0],'/cgi-bin/webapi?op=set_lan_config');assert.equal(posts[0][1].confirmation,'SAVE_NETWORK');assert.equal(posts[0][1].revision,response.revision);
 response={code:'1',revision:'b'.repeat(64),data:{ipaddr:'192.0.2.2',netmask:'255.255.255.0'}};
 resolve({code:'1'});await flush();assert.equal(v._lanRevision,response.revision);assert.equal(success,1);assert.equal(v._lanBusy,false);
 v.set_lan_config();resolve({code:'-4'});await flush();assert.equal(v._lanRevision,'');assert(errors>0);
 v.set_lan_config();assert.equal(posts.length,2);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(p)],check=True,timeout=5)
