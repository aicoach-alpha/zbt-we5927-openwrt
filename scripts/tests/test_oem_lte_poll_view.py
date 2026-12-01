import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/lte-poll-methods.js'
class LTEPoll(unittest.TestCase):
 def test_invalid_failed_duplicate_and_late_responses(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const methods=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8')+'})');
let response,reads=0,resolve;
const v={...methods,id:'4gwan',netSignal:[],netStatus:[],transferSignal:x=>x,formatByte:x=>x,formatDuration:x=>x,$req:{get:async()=>{reads++;return response;}}};
(async()=>{
 response={code:'1',data:[{module_sim:'SIM1',signal:'-85'}]};await v.get_signal();assert.equal(v.netSignal[0].signal,'-85');
 response={code:'1',data:[{module_sim:'SIM1',signal:''}]};await v.get_signal();assert.equal(v.netSignal[0].signal,'--');
 response={code:'-4',data:[{module_sim:'SIM1',signal:'-85'}]};await v.get_signal();assert.equal(v.netSignal.length,0);
 response={code:'1',data:[{ifname:'usb0',host:'0.0.0.0',txall:'0',rxall:'0',uptime:'0'}]};await v.get_status();assert.equal(v.netStatus[0].txall,'0');
 response.data[0].rxall='1:2';await v.get_status();assert.equal(v.netStatus.length,0);
 v.$req.get=async()=>{throw Error('offline')};await v.get_signal();assert.equal(v.netSignal.length,0);
 v.$req.get=()=>new Promise(r=>resolve=r);const p=v.get_signal();assert.equal(v.get_signal(),undefined);await Promise.resolve();
 v.invalidateLtePoll();resolve({code:'1',data:[{module_sim:'SIM1',signal:'-85'}]});await p;assert.equal(v.netSignal.length,0);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
