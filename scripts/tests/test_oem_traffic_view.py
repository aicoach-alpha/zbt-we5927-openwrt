import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/frontend/traffic-view.js"
class TrafficView(unittest.TestCase):
 def test_unknown_and_observed_values(self):
  script="""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const component=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
const amount=component.methods.amount;
assert.equal(amount.call({sample:null},'lte_rx_bytes'),'—');
assert.equal(amount.call({sample:{history_state:'observed_partial',lte_rx_bytes:'0'}},'lte_rx_bytes'),'0 byte');
assert.equal(amount.call({sample:{history_state:'observed_partial',lte_rx_bytes:''}},'lte_rx_bytes'),'—');
assert.equal(amount.call({sample:{history_state:'unavailable',lte_rx_bytes:'123'}},'lte_rx_bytes'),'—');
assert.equal(amount.call({sample:{history_state:'observed_partial',lte_rx_bytes:'abc'}},'lte_rx_bytes'),'—');
"""
  subprocess.run(["node","-e",script,str(P)],check=True,timeout=5)

 def test_refresh_state_and_coverage(self):
  script="""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
(async()=>{
 let calls=0;
 const view={...c.data(),$req:{get:async()=>{calls++;return {code:'1',window_seconds:'86400',persistent:'false',history_state:'observed_partial',lte_observed_seconds:'1800',lan_observed_seconds:'99999',lte_rx_bytes:'0'};}}};
 const p=c.methods.refresh.call(view);
 c.methods.refresh.call(view);
 await p;
 assert.equal(calls,1);assert.equal(view.busy,false);
 assert.equal(c.methods.amount.call(view,'lte_rx_bytes'),'0 byte');
 assert.equal(c.methods.coverage.call(view),'Interval teramati: LTE 30 menit, LAN —.');
 assert.equal(c.methods.gaps.call(view),'Jeda pengamatan: LTE —, LAN —.');
 Object.assign(view.sample,{lte_gaps:'0',lan_gaps:'2'});
 assert.equal(c.methods.gaps.call(view),'Jeda pengamatan: LTE 0, LAN 2.');
 view.sample.lte_gaps='-1';
 assert.equal(c.methods.gaps.call(view),'Jeda pengamatan: LTE —, LAN 2.');
 view.$req.get=async()=>{throw Error('offline');};
 await c.methods.refresh.call(view);
 assert.equal(c.methods.gaps.call(view),'Jeda pengamatan belum tersedia.');
 assert.equal(view.sample,null);assert.equal(view.busy,false);
 assert.equal(c.methods.amount.call(view,'lte_rx_bytes'),'—');
})().catch(e=>{console.error(e);process.exit(1);});
"""
  subprocess.run(["node","-e",script,str(P)],check=True,timeout=5)
