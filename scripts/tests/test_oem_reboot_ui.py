"""Exercise actual supplementary reboot UI logic with isolated JS DOM/RPC fixtures."""
import subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
class RebootUI(unittest.TestCase):
 def test_receipt_and_session_boundary(self):
  src=(ROOT/"rebuild/oem-updated/frontend/tools.js").read_text()
  block=src[src.index("let currentBoot=null;"):src.index("let legacyVpnRevision=")]
  js="""
const assert=require('assert');
const nodes={};const el=id=>nodes[id]||=( {disabled:false,textContent:''} );
let sid='session',confirm=true, sent=[], result, receipt;
const boot='12345678-1234-1234-1234-123456789abc';
const window={confirm:()=>confirm};
const rpc=async()=>result;
const oem=async(op,body,token)=>{sent.push({op,body,token});return receipt};
"""+block+"""
(async()=>{
 result={ok:true,eligible:true,boot_id:boot,reboot_verified:false};
 receipt={requested:true,reboot_verified:false,previous_boot_id:boot};
 await el('reboot-check').onclick();assert.equal(el('reboot-now').disabled,false);
 confirm=false;await el('reboot-now').onclick();assert.equal(sent.length,0);
 confirm=true;await el('reboot-now').onclick();assert.equal(sent.length,1);
 assert.deepStrictEqual(sent[0],{op:'reboot',body:{boot_id:boot,confirmation:'REBOOT_WE5927_NOW'},token:'session'});
 assert(el('reboot-result').textContent.includes('not yet verified'));
 assert(el('reboot-now').disabled);await el('reboot-now').onclick();assert.equal(sent.length,1);
 for(const bad of [{eligible:'true'},{reboot_verified:true},{boot_id:'bad'},{ok:false}]){
  result={ok:true,eligible:true,boot_id:boot,reboot_verified:false,...bad};
  await el('reboot-check').onclick();assert(el('reboot-now').disabled);
 }
 result={ok:true,eligible:true,boot_id:boot,reboot_verified:false};
 await el('reboot-check').onclick();receipt={requested:true,reboot_verified:false,previous_boot_id:'wrong'};
 await el('reboot-now').onclick();assert(el('reboot-result').textContent.includes('outcome unknown'));
 await el('reboot-check').onclick();sid='';await el('reboot-now').onclick();assert.equal(sent.length,2);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js],check=True,capture_output=True,timeout=8)
