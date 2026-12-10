"""Actual staged PPPoE status UI; no physical network activity."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class PppoeStatusView(unittest.TestCase):
 def test_status_truth_and_lifecycle(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-4f3e33ae.e79f6535.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('refreshPppoeStatus:function'),b=s.indexOf(',pppoe_click0:',a);
assert(a>=0&&b>a,'visible native status missing');
assert(!s.includes('create_pppoe_interval:function'));
assert(s.includes('click:t.refreshPppoeStatus'));assert(s.includes('Internet not verified'));
assert(s.includes('this.invalidateInterfaceStatus(),this.invalidatePppoeStatus()}'));
assert(s.includes('pppoe_status:"Not checked",pppoe_observed_ip:"",pppoe_busy:false'));
const m=vm.runInNewContext('({'+s.slice(a,b)+'})');
let response,calls=0,resolve;
const t={$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_pppoe_status');calls++;return response}}};
const get=m.refreshPppoeStatus.bind(t),invalidate=m.invalidatePppoeStatus.bind(t);
const good={code:'1',revision:'a'.repeat(64),internet_verified:'false',state:'connected',pppoe_status:'1',ipv4:'192.0.2.10'};
(async()=>{
 for(const [state,label] of [['connected','Session connected'],['connecting','Connecting'],['disconnected','Disconnected'],['not_configured','Not configured'],['pending_activation','Pending manual activation'],['link_up_no_ipv4','Link up; no IPv4']]){
  response={...good,state,ipv4:state==='connected'?good.ipv4:'',pppoe_status:state==='connected'?'1':'0'};
  await get();assert.equal(t.pppoe_status,label);assert.equal(t.pppoe_observed_ip,response.ipv4);assert(!t.pppoe_busy);
 }
 for(const r of [null,{...good,code:'-4'},{...good,state:'constructor'},{...good,internet_verified:'true'},{...good,revision:'bad'},{...good,ipv4:'0.0.0.0'},{...good,ipv4:'999.0.0.1'},{...good,state:'connecting',pppoe_status:'0'}]){
  response=r;await get();assert.equal(t.pppoe_status,'Status unavailable');assert.equal(t.pppoe_observed_ip,'');
 }
 t.$req.get=()=>{calls++;return new Promise(r=>resolve=r)};
 const n=calls,p=get();await Promise.resolve();assert.equal(get(),p);assert.equal(calls,n+1);
 invalidate();resolve(good);await p;assert.equal(t.pppoe_status,'Not checked');assert.equal(t.pppoe_observed_ip,'');assert(!t.pppoe_busy);
 t.$req.get=()=>Promise.reject(Error('offline'));await get();assert.equal(t.pppoe_status,'Status unavailable');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
