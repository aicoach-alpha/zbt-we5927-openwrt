"""Exact masked identity view fixture; no physical modem access."""
import os,subprocess,unittest
from pathlib import Path
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class ImeiGuard(unittest.TestCase):
 def test_masked_identity_and_late_response(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-2d0b2983.5d159001.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('getImeiState:function('),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);assert(!s.includes('op=set_imei'));assert(!s.includes('setImei:function'));
assert(s.includes('deactivated:function(){this.stopIdentityPolling()}'));
let calls=0,reply,intervals=0;
const m=vm.runInNewContext('({'+s.slice(a,b)+'})',{setInterval:()=>++intervals,clearInterval:()=>{}});
const v={...m,timer:null,imei:'', $req:{get:url=>{assert.equal(url,'/cgi-bin/webapi?op=get_imei');calls++;return new Promise(r=>reply=r)}}};
(async()=>{
 v.startIdentityPolling();v.startIdentityPolling();await Promise.resolve();assert.equal(calls,1);assert.equal(intervals,1);
 const a=v.getImeiState(),b=v.getImeiState();assert.equal(a,b);reply({code:'1',imei:'***********2345'});assert(await a);assert.equal(v.imei,'***********2345');
 for(const bad of [{code:'1',imei:'123456789012345'},{code:'-4',imei:'***********2345'},null,{code:'1',imei:'invalid'}]){
  const p=v.getImeiState();await Promise.resolve();reply(bad);assert.equal(await p,false);assert.equal(v.imei,'NOT GET');
 }
 const p=v.getImeiState();await Promise.resolve();const late=reply;v.stopIdentityPolling();v.startIdentityPolling();await Promise.resolve();const next=reply;
 late({code:'1',imei:'***********1111'});assert.equal(await p,false);assert.equal(v.imei,'NOT GET');
 const pending=v.getImeiState();next({code:'1',imei:'***********2222'});assert(await pending);assert.equal(v.imei,'***********2222');
 v.stopIdentityPolling();const before=calls;assert.equal(await v.getImeiState(),false);assert.equal(calls,before);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(p)],check=True,timeout=8)
  print("MASKED_IDENTITY_UI=PASS; LATE_RESPONSE_REJECTED; BROWSER_UAT=NOT_RUN")
