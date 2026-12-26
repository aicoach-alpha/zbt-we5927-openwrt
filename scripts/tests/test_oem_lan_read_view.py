import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/lan-read-method.js'
class LanRead(unittest.TestCase):
 def test_refresh_invalidates_stale_revision_and_late_reply(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const m=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8')+'})');
let response,resolve,errors=0;
const v={...m,isValidIP:(ip,mask)=>ip==='192.0.2.1'&&mask==='255.255.255.0',$message:{error:()=>errors++},$req:{get:async()=>response}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:{ipaddr:'192.0.2.1',netmask:'255.255.255.0'}};
 await v.get_lan_config();assert.equal(v._lanRevision,response.revision);
 response={code:'-4'};await v.get_lan_config();assert.equal(v._lanRevision,'');assert.equal(errors,1);
 response={code:'1',revision:'x',data:{ipaddr:'192.0.2.1',netmask:'255.255.255.0'}};await v.get_lan_config();assert.equal(v._lanRevision,'');
 response.revision=['a'.repeat(64)];await v.get_lan_config();assert.equal(v._lanRevision,'');
 let sent=0;v.$req.get=()=>{sent++;return response};const cancelled=v.get_lan_config();v.invalidateLanRead();await cancelled;assert.equal(sent,0);
 v.$req.get=()=>new Promise(r=>resolve=r);const p=v.get_lan_config();assert.equal(v.get_lan_config(),p);assert.equal(v._lanRevision,'');await Promise.resolve();
 v.invalidateLanRead();resolve({code:'1',revision:'b'.repeat(64),data:{ipaddr:'192.0.2.1',netmask:'255.255.255.0'}});await p;assert.equal(v._lanRevision,'');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
