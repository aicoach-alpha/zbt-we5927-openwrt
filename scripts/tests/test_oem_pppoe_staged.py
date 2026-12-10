"""Execute the real staged Ethernet PPPoE callbacks with offline mocks."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class PppoeView(unittest.TestCase):
 def test_action_confirmation_and_pending_receipts(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-4f3e33ae.e79f6535.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('pppoe_click1:Object'),b=s.indexOf(',get_wan_info:function',a);
assert(a>=0&&b>a);
let consent=true;
const m=vm.runInNewContext('({'+s.slice(a,b)+'})',{r:{b:f=>f},p:0,window:{confirm:()=>consent}});
let calls=[],success=0,errors=0;
let status={code:'1',revision:'a'.repeat(64)},receipt={code:'1',apply_state:'pending_verification'};
let discovery={code:'1',data:{exit_code:'124',pppoe_detection:'fixture only'}};
const t={$req:{get:async url=>{calls.push(['GET',url]);return status},post:async(url,body)=>{calls.push(['POST',url,body]);return url.endsWith('pppoe_detection')?discovery:receipt}},$message:{success:()=>success++,error:()=>errors++},detectionList:[]};
(async()=>{
 for(const [key,op,confirm] of [['pppoe_click1','pppoe_disconnect','DISCONNECT_ETHERNET_PPPOE'],['pppoe_click2','pppoe_reconnect','RECONNECT_ETHERNET_PPPOE']]){
  calls=[];await m[key].call(t);await new Promise(r=>setImmediate(r));
  assert.equal(calls.length,2);assert.equal(calls[0][1],'/cgi-bin/webapi?op=get_pppoe_status');
  assert.equal(calls[1][1],'/cgi-bin/webapi?op='+op);assert.equal(calls[1][2].confirmation,confirm);assert.equal(calls[1][2].revision,status.revision);
 }
 assert.equal(success,2);
 consent=false;calls=[];await m.pppoe_click2.call(t);assert.equal(calls.length,0);
 consent=true;status={code:'1',revision:'bad'};calls=[];await m.pppoe_click2.call(t);await new Promise(r=>setImmediate(r));assert.equal(calls.length,1);
 status={code:'1',revision:'b'.repeat(64)};receipt={code:'1',apply_state:'connected'};
 await m.pppoe_click1.call(t);await new Promise(r=>setImmediate(r));assert.equal(success,2);
 calls=[];await m.pppoe_click3.call(t);await new Promise(r=>setImmediate(r));assert.equal(calls.length,1);assert.equal(calls[0][2].confirmation,'DISCOVER_ETHERNET_PPPOE');
 assert.equal(t.detectionList[0],'Exit code: 124');
 discovery={code:'1',data:{exit_code:'999',pppoe_detection:'bad'}};
 await m.pppoe_click3.call(t);await new Promise(r=>setImmediate(r));assert.equal(t.detectionList.length,0);assert(errors>=3);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
