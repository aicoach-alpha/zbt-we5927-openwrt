import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/frontend/schedule-view.js"
class ScheduleView(unittest.TestCase):
 def test_read_validation_and_disabled_state(self):
  script="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
const good={code:'1',enabled:'0',hour:'3',minute:'0',weekdays:'0,1,2,3,4,5,6',revision:''};
let response=good,n=0;
const view={...c.data(),$req:{get:async()=>{n++;return response;}}};
(async()=>{
 const p=c.methods.refresh.call(view);c.methods.refresh.call(view);await p;
 assert.equal(n,1);assert.equal(view.loaded,true);assert.equal(view.enabled,false);
 for(const bad of [{weekdays:'1,1'},{enabled:'1',revision:''},{hour:'24'},{minute:'60'},{revision:'bad'}]){
  response={...good,...bad};await c.methods.refresh.call(view);assert.equal(view.loaded,false);assert.equal(view.busy,false);assert.equal(view.revision,'');
 }
 response={...good,revision:'a'.repeat(64)};await c.methods.refresh.call(view);assert.equal(view.loaded,true);
})().catch(e=>{console.error(e);process.exit(1);});
"""
  subprocess.run(["node","-e",script,str(P)],check=True,timeout=5)
