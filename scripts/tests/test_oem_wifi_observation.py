import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/frontend/wifi-observation.js"
class Observation(unittest.TestCase):
 def test_independent_counts_unknown_and_stale_response(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const button={disabled:false},out={textContent:''};
let data,resolve;
const ctx={sid:'fixture',el:id=>id==='wifi-observation-refresh'?button:out,rpc:async(o,m,a,t)=>{assert.equal(o,'veci.v2.wifi');assert.equal(m,'info');assert.equal(t,'fixture');return data;}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),ctx);
(async()=>{
 for(const [obs,label] of [[{state:'zero_observed',iw_count:0,hostapd_count:0},'0 client'],[{state:'observed',iw_count:3,hostapd_count:3},'3 client'],[{state:'mismatch',iw_count:0,hostapd_count:2},'berbeda'],[{state:'zero_observed',iw_count:0},'tidak tersedia'],[{state:'observed',iw_count:1,hostapd_count:2},'tidak tersedia']]){
 data={ok:true,client_observation:obs,ap_snapshot:{attribution:'interface_totals_not_proof_of_associated_client',rx_bytes:'0',tx_bytes:'123'}};
 await button.onclick();assert(out.textContent.includes(label),out.textContent);assert(out.textContent.includes('RX: 0 B'));assert(out.textContent.includes('TX: 123 B'));
 }
 ctx.rpc=()=>new Promise(r=>resolve=r);
 const old=button.onclick();ctx.OemWifiObservation.reset();resolve(data);await old;
 assert.equal(out.textContent,'');assert.equal(button.disabled,false);
})().catch(e=>{console.error(e);process.exit(1);});
"""
  subprocess.run(["node","-e",js,str(P)],check=True,timeout=5)
