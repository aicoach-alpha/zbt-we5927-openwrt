"""Execute the real schedule view against a mock transport, never cron."""
import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/schedule-view.js'
class ScheduleTransaction(unittest.TestCase):
 def test_confirmation_single_flight_and_refresh_after_save(self):
  script="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let confirm=false;
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>confirm}});
let reads=0,writes=[],finish;
const v={...c.data(),$req:{get:async()=>{reads++;return {code:'1',enabled:'0',hour:'3',minute:'0',weekdays:'0,1,2,3,4,5,6',revision:'a'.repeat(64)}},post:(url,body)=>{writes.push({url,body});return new Promise(r=>finish=r)}}};
(async()=>{
 await c.methods.refresh.call(v);assert(v.loaded);assert(!v.enabled);
 c.methods.save.call(v);assert.equal(writes.length,0);
 confirm=true;v.days=[2,2];c.methods.save.call(v);assert.equal(writes.length,0);
 v.days=[5,1];const p=c.methods.save.call(v);c.methods.save.call(v);
 assert.equal(writes.length,1);assert.equal(writes[0].url,'/webapi?op=setAutoreboot');
 assert.equal(writes[0].body.confirmation,'DISABLE_SCHEDULED_REBOOT');
 assert.equal(writes[0].body.weekdays,'1,5');assert.equal(writes[0].body.revision,'a'.repeat(64));
 finish({code:'-4'});await p;assert(!v.loaded);assert(!v.busy);assert(v.status.includes('unconfirmed'));
 c.methods.save.call(v);assert.equal(writes.length,1);
 await c.methods.refresh.call(v);const p2=c.methods.save.call(v);finish({code:'1'});await p2;
 assert(!v.loaded);assert(v.status.includes('Refresh'));assert.equal(reads,2);assert.equal(writes.length,2);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',script,str(P)],check=True,timeout=5)
