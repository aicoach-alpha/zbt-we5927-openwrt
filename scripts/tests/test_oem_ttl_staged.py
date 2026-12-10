"""Exact staged TTL component, mocked network and no firewall changes."""
import os,subprocess,unittest
from pathlib import Path
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class TtlView(unittest.TestCase):
 def test_revision_and_receipt_guards(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-2d0d091d.e25d2087.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('var a=({'),b=s.indexOf(',l=a.render,i=[]',a);
assert(a>=0&&b>a,'native policy component missing');
let consent=false,reply,receipt,posts=[],resolve;
const m=vm.runInNewContext(s.slice(a+6,b),{window:{confirm:()=>consent}});
const t={...m.data(),$req:{get:async()=>reply,post:async(url,body)=>{posts.push([url,body]);return receipt}}};
const read=m.methods.refresh.bind(t),save=m.methods.save.bind(t);
const good={code:'1',revision:'a'.repeat(64),ttl_enabled:'0',ttl_cnt:'',scope:'lan_to_wan_ipv4_forward',packet_verified:'false',runtime:'rule_absent',local_ipv4_default_ttl:'64'};
(async()=>{
 reply=good;await read();assert.equal(t.revision,good.revision);assert(!t.enabled);
 t.enabled=true;t.value='64';await save();assert.equal(posts.length,0);
 consent=true;t.value='256';await save();assert.equal(posts.length,0);
 t.value='64';reply={...good,ttl_enabled:'1',ttl_cnt:'64',runtime:'rule_present'};receipt={code:'1',runtime:'rule_present',packet_verified:'false'};await save();
 assert.equal(posts.length,1);assert.equal(posts[0][1].revision,good.revision);assert.equal(posts[0][1].confirmation,'ENABLE_FORWARD_TTL');assert.equal(t.revision,'');
 assert.equal(t.runtime,'rule_present');assert(t.error.includes('confirmed by readback'));
 await save();assert.equal(posts.length,1);
 await read();t.value='65';await save();assert.equal(t.runtime,'');assert(t.error.includes('not confirmed'));
 await read();const canceled=save();m.beforeDestroy.call(t);await canceled;assert.equal(posts.length,2);
 t.closed=false;
 reply={...good,ttl_enabled:'1',ttl_cnt:'64',runtime:'rule_present'};await read();t.enabled=false;receipt={code:'1',runtime:'unknown',packet_verified:'false'};await save();assert.equal(t.runtime,'');assert(t.error.includes('not confirmed'));assert.equal(t.revision,'');
 for(const bad of [null,{...good,revision:'bad'},{...good,packet_verified:'true'},{...good,ttl_enabled:'1',ttl_cnt:'0'},{...good,runtime:'invented'}]){
  reply=bad;await read();assert.equal(t.revision,'');assert(t.error);
 }
 t.$req.get=()=>new Promise(r=>resolve=r);const pending=read();await Promise.resolve();m.beforeDestroy.call(t);resolve(good);await pending;assert.equal(t.revision,'');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
