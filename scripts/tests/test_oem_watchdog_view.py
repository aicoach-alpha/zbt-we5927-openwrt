import os,subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/watchdog-view.js'
class WatchdogView(unittest.TestCase):
 def test_monitor_transaction_and_stale_read(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let consent=false,response,posts=[],resolve;
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>consent}});
const v={...c.data(),...c.methods,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',data:{action:'lte_recovery',detect_host1:'192.0.2.1',detect_host2:'',detect_itv:'60',fail_threshold:'3'}};
 await v.refresh();assert.equal(v.interval,'60');
 v.interval='30';await v.save();assert.equal(posts.length,0);
 consent=true;v.interval='121';await v.save();assert.equal(posts.length,0);
 v.interval='5';const p=v.save();await v.save();await Promise.resolve();assert.equal(posts.length,1);
 assert.equal(posts[0][0],fs.readFileSync(process.argv[1],'utf8').includes('/cgi-bin/webapi?')?'/cgi-bin/webapi?op=set_netwatchdog':'/webapi?op=set_netwatchdog');
 assert.deepEqual(JSON.parse(JSON.stringify(posts[0][1])),{detect_itv:'5',expected:'60',detect_host1:'192.0.2.1',detect_host2:'',action:'lte_recovery'});
 resolve({code:'1'});await p;assert.equal(v.snapshot,null);
 response={code:'-4'};await v.refresh();assert.equal(v.snapshot,null);await v.save();assert.equal(posts.length,1);
 v.$req.get=()=>new Promise(r=>resolve=r);const q=v.refresh();await Promise.resolve();v.invalidate();resolve({code:'1',data:{action:'lte_recovery',detect_host1:'192.0.2.1',detect_host2:'',detect_itv:'60',fail_threshold:'3'}});await q;assert.equal(v.snapshot,null);
 let reads=0;
 v.$req.get=async()=>{reads++;return response};
 const queuedRead=v.refresh();c.deactivated.call(v);await queuedRead;assert.equal(reads,0);
 response={code:'1',data:{action:'lte_recovery',detect_host1:'192.0.2.1',detect_host2:'',detect_itv:'60',fail_threshold:'3'}};
 await v.refresh();v.interval='30';const queuedSave=v.save();c.beforeDestroy.call(v);await queuedSave;
 assert.equal(posts.length,1);assert.equal(v.busy,false);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
