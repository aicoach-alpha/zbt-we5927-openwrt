import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/power-view.js'
class PowerView(unittest.TestCase):
 def test_configured_power_cap_confirmation_and_stale_response(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let approve=false,response,posts=[],resolve;
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>approve}});
const v={...c.data(),...c.methods,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',configured:'15',safe_max_dbm:'20',live_power_verified:'false'};
 await v.refresh();assert.equal(v.expected,'15');assert.equal(v.cap,20);
 v.value='21';v.save();assert.equal(posts.length,0);
 v.value='18';v.save();assert.equal(posts.length,0);
 approve=true;const p=v.save();v.save();await Promise.resolve();assert.equal(posts.length,1);
 assert.equal(posts[0][1].expected,'15');assert.equal(posts[0][1].dbm,'18');
 resolve({code:'1',apply_state:'pending_manual_activation'});await p;assert.equal(v.expected,null);
 response={...response,safe_max_dbm:''};await v.refresh();v.value='10';v.save();assert.equal(posts.length,1);
 v.value='auto';const q=v.save();await Promise.resolve();resolve({code:'1'});await q;assert(v.message.includes('not confirmed'));
 v.$req.get=()=>new Promise(r=>resolve=r);const r=v.refresh();await Promise.resolve();v.invalidate();resolve(response);await r;assert.equal(v.expected,null);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
