"""The original guest screen only reads status and links to native controls."""
import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/frontend/guest-view.js"
class GuestView(unittest.TestCase):
 def test_default_unknown_and_explicit_native_navigation(self):
  script="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
(async()=>{
 for(const x of [{code:'1',configured:'false',guest_enabled:'0'},{code:'1',configured:'true',guest_enabled:'1',guest_ap_runtime:'ap_running_unverified'},{code:'1',configured:'true',guest_enabled:'0',guest_ap_runtime:'not_observed'},{code:'1',configured:'true',guest_enabled:'1',guest_ap_runtime:'unexpected'},{code:'1',configured:'false',guest_enabled:'1'},null]){
  let requests=[];const v={...c.data(),$bus:{emit(){}},$req:{get:async p=>{requests.push(p);return x;}},proxy_req(){throw Error('unexpected mutation')}};
  c.created.call(v);await Promise.resolve();await Promise.resolve();
  assert.deepEqual(requests,['/webapi?op=get_wifi_guest']);
  const html=JSON.stringify(c.render.call(v,(...args)=>args));
  assert(html.includes('/oem-tools/#guest-status-read'));
  if(x&&x.configured==='false'&&x.guest_enabled==='0')assert(v.status.includes('nonaktif'));
  else if(x&&x.configured==='true')assert(v.status.includes('belum terverifikasi'));
  else assert(v.status.includes('belum diketahui'));
  if(x&&x.guest_ap_runtime==='ap_running_unverified')assert(v.runtime.includes('AP teramati aktif')&&v.runtime.includes('isolasi belum terverifikasi'));
  else if(x&&x.guest_ap_runtime==='not_observed')assert(v.runtime.includes('AP tidak teramati'));
  else assert(v.runtime.includes('tidak tersedia'));
 }
})().catch(e=>{console.error(e);process.exit(1);});
"""
  subprocess.run(["node","-e",script,str(P)],check=True,timeout=5)
