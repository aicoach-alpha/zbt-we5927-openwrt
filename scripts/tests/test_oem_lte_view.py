"""LTE UI uses the canonical single-action adapter, no actual modem."""
import ast,hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
VIEW=BASE/"frontend/lte-view.js"
class LteView(unittest.TestCase):
 def test_single_action_refresh_and_receipts(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let consent=false,pending,readError=false;
const code=fs.readFileSync(process.argv[1],'utf8').replace('/*__LTE_POLL_METHODS__*/',fs.readFileSync(process.argv[2],'utf8').trim()+',');
const c=vm.runInNewContext(code,{window:{confirm:()=>consent}});
const calls=[],fixture={
 get_4g:{code:'1',data:{apn:'lab.example',apn_scope:'shared',sim_set:'SIM1',switch_sim_enabled:'0'}},
 get_module_signal:{code:'1',data:[{module_sim:'SIM2',signal:'-85',imei:'',iccid:'',operator:'fixture',net_type:'LTE'}]},
 get_module_status:{code:'1',data:[{ifname:'usb0',host:'192.0.2.1',rxall:'0',txall:'123'}]},
 get_4g_log:{code:'1',content:'fixture log'}
};
const v={...c.data(),...c.methods,$req:{get:async url=>{calls.push([url]);return readError?{code:'-4'}:fixture[url.split('=')[1]];},post:(url,body)=>{calls.push([url,body]);return new Promise(r=>pending=r);}}};
(async()=>{
 v.startPolling=()=>{};let initial=v.refresh();c.activated.call(v);await initial;assert.equal(calls.length,4);assert(v.loaded);assert.equal(v.policy.slot,'SIM1');assert.equal(v.netSignal[0].module_sim,'SIM2');assert.equal(v.netStatus[0].rxall,'0');
 await v.change('apn','other.example');assert.equal(calls.length,4);
 consent=true;await v.change('apn','bad space');await v.change('sim','1');assert.equal(calls.length,4);
 let p=v.change('apn','other.example');assert.equal(calls.length,5);assert.deepEqual(JSON.parse(JSON.stringify(calls.at(-1))),['/webapi?op=set_4g',{action:'SET_APN',apn:'other.example'}]);
 await v.change('sim','2');await v.refresh();assert.equal(calls.length,5);
 pending({code:'-4'});await p;assert(!v.loaded);assert(v.message.includes('unconfirmed'));await v.change('apn','other.example');assert.equal(calls.length,5);
 await v.refresh();p=v.change('failover',true);assert.equal(calls.at(-1)[1].action,'ENABLE_FAILOVER');pending({code:'1'});await p;assert(v.message.includes('Internet access not proven'));
 await v.refresh();p=v.change('sim','2');assert.equal(calls.at(-1)[0],'/webapi?op=set_4g_sim');assert.equal(calls.at(-1)[1].confirmation,'SWITCH_SIM_2');v.invalidate();pending({code:'1'});await p;assert(!v.loaded);assert.equal(v.message,'');
 await v.refresh();p=v.change('sim','2');
 const count=calls.length;
 v.startPolling=()=>{};v.stopPolling=()=>{};
 c.deactivated.call(v);c.activated.call(v);c.activated.call(v);
 assert(v.busy);assert.equal(calls.length,count);
 pending({code:'1'});await p;
 assert(v.loaded);assert(!v.busy);assert.equal(calls.length,count+4);
 p=v.change('sim','2');c.deactivated.call(v);c.activated.call(v);c.deactivated.call(v);
 const hiddenCount=calls.length;pending({code:'1'});await p;
 assert(!v.loaded);assert.equal(calls.length,hiddenCount);
 readError=true;await v.refresh();assert(!v.loaded);assert.equal(v.policy,null);
 readError=false;fixture.get_module_signal.data[0].imei='fixture-secret';await v.refresh();assert(!v.loaded);
 fixture.get_module_signal.data[0].imei='';fixture.get_module_status.data[0].rxall='1:2';await v.refresh();assert(!v.loaded);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(VIEW),str(BASE/"frontend/lte-poll-methods.js")],check=True,timeout=8)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_lte_components(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  tree=ast.parse((BASE/"stage_variant.py").read_text())
  rows=next(ast.literal_eval(x.value) for x in ast.walk(tree) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="lte_components" for t in x.targets))
  self.assertEqual(len(rows),2)
  with tempfile.TemporaryDirectory() as tmp:
   for name,digest in rows:
    raw=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/"+name]).decode()
    a=raw.index("var i=function(){");b=raw.index(',r=o,l=(a("de9b"),a("2877"))',a);old=raw[a:b]
    self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),digest)
    self.assertEqual(raw.count(old),1)
    view=VIEW.read_text().strip().replace("/*__LTE_POLL_METHODS__*/",(BASE/"frontend/lte-poll-methods.js").read_text().strip()+",")
    patched=raw.replace(old,"var o="+view+",i=o.render,n=[]")
    self.assertNotIn("op=set_at",patched);self.assertNotIn("verify_password(this.formData",patched)
    p=Path(tmp)/name;p.write_text(patched);subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=5)
  print("EXACT_LTE_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN")

 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
 def test_staged_lte_poll_and_action_contract(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  for name,src in (("read-only-adapter","read-only-adapter.sh"),("write-adapter","write-adapter.sh")):
   self.assertEqual((p/"files/usr/libexec/oem-updated"/name).read_bytes(),(BASE/"backend"/src).read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  view=VIEW.read_text().strip().replace("/*__LTE_POLL_METHODS__*/",(BASE/"frontend/lte-poll-methods.js").read_text().strip()+",").replace("/webapi?","/cgi-bin/webapi?")
  for name in ("chunk-bcfb963a.0b89faf7.js","chunk-1ef12905.aa3de63a.js"):
   code=(p/"files/www/assets/js"/name).read_text()
   self.assertIn("var o="+view+",i=o.render,n=[]",code)
   self.assertNotIn("op=set_at",code)
   self.assertNotIn("/*__LTE_POLL_METHODS__*/",code)
  print("STAGED_LTE_COMPONENTS=2/2; SHARED_POLL_HELPER=PASS; BROWSER_UAT=NOT_RUN")
