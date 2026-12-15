"""Exercise actual staged webpack components with isolated transport.
Native mutation/rollback is independently covered by PolicyWriteExact.
"""
import json,os,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
STAGE=os.getenv("VECI_TEST_OEM_STAGED")
PROOF=os.getenv("VECI_TEST_OEM_STAGE_PROOF")
SCRIPT=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const mode=process.argv[2],text=fs.readFileSync(process.argv[1],'utf8');
let def,confirm=false;
const sandbox={window:{confirm:()=>confirm}};
if(mode==='source')def=vm.runInNewContext(text,sandbox);
else{
 const start=text.indexOf('(function(kind){'),end=text.indexOf("})('"+mode+"')",start);
 assert(start>=0&&end>start);def=vm.runInNewContext(text.slice(start,end+("})('"+mode+"')").length),sandbox);
}
const foreign={name:'foreign',editable:'0',enabled:'1',proto:'tcp',src:'wan',dest:'lan',src_dport:'99',dest_port:'99',dest_ip:'192.168.1.3'};
const managed={name:'veci_port_tcp_8082',editable:'1',enabled:'1',proto:'tcp',src:'wan',dest:'lan',src_dport:'8082',dest_port:'80',dest_ip:'192.168.1.22'};
const clone=x=>JSON.parse(JSON.stringify(x));
async function run(kind,d){
 const dmz=kind==='dmz',read=dmz?'get_dmz':'get_redirect_dnat',write=dmz?'set_dmz':'set_redirect_dnat';
 let state=dmz?{code:'1',enabled:'0',ipaddr:'',sport:''}:{code:'1',revision:'a'.repeat(64),data:[foreign]};
 let calls=[],hold=false,release,fail=false,ignore=false;
 const inst=Object.assign(d.data(),{$req:{
 get:async(url)=>{assert.equal(url.split('op=')[1],read);if(hold)await new Promise(r=>release=r);return clone(state)},
 post:async(url,body)=>{assert.equal(url.split('op=')[1],write);calls.push(clone(body));if(fail)throw Error('offline');
 if(!ignore){
 if(dmz)state=body.enabled==='1'?{code:'1',enabled:'1',ipaddr:body.ipaddr,sport:body.sport}:{code:'1',enabled:'0',ipaddr:'',sport:''};
 else state={code:'1',revision:'b'.repeat(64),data:body.action==='ADD_FORWARD'?[foreign,managed]:[foreign]};
 }return {code:'1'};}
 }});
 for(const [k,v] of Object.entries(d.methods))inst[k]=v.bind(inst);
 confirm=false;await inst.refresh();assert(inst.snapshot);
 inst.address='192.168.1.22';inst.from='8082';inst.to='80';inst.enabled='1';
 await inst.save();assert.equal(calls.length,0);
 confirm=true;
 if(!dmz){await inst.remove(inst.snapshot.rows[0]);assert.equal(calls.length,0);}
 // A stale observed inventory must prevent POST entirely.
 const original=clone(state);if(dmz)state={code:'1',enabled:'0',ipaddr:'192.168.1.9',sport:''};else state.revision='c'.repeat(64);
 await inst.save();assert.equal(calls.length,0);assert.equal(inst.snapshot,null);
 state=original;await inst.refresh();inst.address='192.168.1.22';inst.enabled='1';
 await inst.save();assert.equal(calls.length,1);assert(inst.message.includes('read back'));
 if(dmz){
 assert.equal(calls[0].confirmation,'ENABLE_DMZ_192.168.1.22');assert.equal(calls[0].sport,'1-65535');
 inst.enabled='0';await inst.save();assert.equal(calls[1].confirmation,'DISABLE_DMZ');
 }else{
 assert.equal(calls[0].confirmation,'FORWARD_8082');assert.equal(calls[0].src,'wan');assert.equal(calls[0].dest,'lan');
 await inst.remove(inst.snapshot.rows[1]);assert.equal(calls[1].confirmation,'DELETE_veci_port_tcp_8082');
 }
 // A successful response without observed change must not be called saved.
 await inst.refresh();inst.address='192.168.1.22';inst.enabled='1';ignore=true;
 await inst.save();assert.equal(inst.snapshot,null);assert(inst.message.includes('not confirmed'));ignore=false;
 await inst.refresh();inst.address='192.168.1.22';inst.enabled='1';fail=true;
 await inst.save();assert.equal(inst.snapshot,null);fail=false;
 hold=true;const pending=inst.refresh();inst.leave();release();await pending;
 assert.equal(inst.snapshot,null);assert.equal(inst.message,'');assert.equal(inst.active,false);
}
(async()=>{
 if(mode==='source'){await run('dmz',def('dmz'));await run('forward',def('forward'));}
 else await run(mode,def);
 console.log('FORWARDING_WRITE_VIEW=PASS; STALE_INVENTORY_DENIED=PASS; READBACK_REQUIRED=PASS; NO_PACKET_ENFORCEMENT_CLAIM');
})().catch(e=>{console.error(e);process.exit(1)});
"""
class ForwardingWriteView(unittest.TestCase):
    def run_case(self,path,kind):
        p=subprocess.run(["node","--unhandled-rejections=strict","-e",SCRIPT,str(path),kind],capture_output=True,text=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr);print(p.stdout.strip())
    def test_source_controls(self):
        self.run_case(ROOT/"rebuild/oem-updated/frontend/forwarding-view.js","source")
    @unittest.skipUnless(STAGE and PROOF,"exact stage required")
    def test_exact_webpack_controls(self):
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        for name,kind in (("chunk-2d0e1dcc.1a57598e.js","dmz"),("chunk-34050672.a73844bb.js","forward")):
            self.run_case(pkg/"files/www/assets/js"/name,kind)
