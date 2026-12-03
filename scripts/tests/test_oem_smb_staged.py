"""Exact staged SMB inventory and disable-only UI, mock transport only."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class SmbStage(unittest.TestCase):
 def test_inventory_and_disable_only(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((ROOT/"docs/oem-source-acceptance/dhcp-route-20261201/full-stage.json").read_text())
  sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
  self.assertEqual(sha(p/"development-manifest.json"),proof["manifest_sha256"])
  self.assertEqual(sha(BASE/"stage_variant.py"),proof["source_stage_sha256"])
  self.assertIs(proof["flash_allowed"],False)
  for name,src in (("files/www/cgi-bin/webapi","backend/webapi"),("files/usr/libexec/oem-updated/read-only-adapter","backend/read-only-adapter.sh"),("files/usr/libexec/oem-updated/write-adapter","backend/write-adapter.sh"),("files/www/oem-tools/tools.js","frontend/tools.js")):
   self.assertEqual((p/name).read_bytes(),(BASE/src).read_bytes())
  for name in ("chunk-33a47ebe.c8f6e7f1.js","chunk-2d213e1f.23b815a9.js"):
   s=(p/"files/www/assets/js"/name).read_text()
   self.assertIn((BASE/"frontend/smb-view.js").read_text().strip(),s)
   self.assertNotIn("op=set_samba_info",s)
  html=(p/"files/www/oem-tools/index.html").read_text()
  for name in ("smb-refresh","smb-result","smb-startup-refresh","smb-startup-disable","smb-startup-result"):
   self.assertEqual(html.count('id="'+name+'"'),1)
  self.assertIn('id="smb-startup-disable" type="button" disabled',html)
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const block=(a,b)=>{const i=s.indexOf(a),j=s.indexOf(b,i);assert(i>=0&&j>i);return s.slice(i,j)};
const nodes={},el=id=>nodes[id]||=({disabled:false,textContent:''});
let consent=false,requests=[],status,inventory,resolve;
const ctx=vm.createContext({el,sid:'a'.repeat(32),window:{confirm:()=>consent},
 rpc:async(obj,method,args,token)=>{assert.equal(obj,'veci.v2.addon');assert.equal(method,'smbStatus');assert.equal(token,ctx.sid);return status;},
 oem:async(op,body,token)=>{assert.equal(token,ctx.sid);requests.push([op,body]);if(op==='get_samba_info')return inventory;assert.equal(op,'set_samba_status');return new Promise(r=>resolve=r);}
});
vm.runInContext(block("el('smb-refresh').onclick=", "el('tunnel-refresh').onclick=")+block('let smbStartup=null;', "el('reset-check').onclick="),ctx);
(async()=>{
 inventory={state:'absent',runtime:'unknown'};await el('smb-refresh').onclick();assert(el('smb-result').textContent.includes('shares unverified'));
 inventory={state:'installed',runtime:'process_present'};await el('smb-refresh').onclick();assert(el('smb-result').textContent.includes('shares unverified'));
 for(const st of ['absent','ambiguous','disabled']){status={ok:true,state:st};await el('smb-startup-refresh').onclick();assert(el('smb-startup-disable').disabled);}
 status={ok:true,state:'enabled',service:'samba4',revision:'b'.repeat(64)};await el('smb-startup-refresh').onclick();assert(!el('smb-startup-disable').disabled);
 await el('smb-startup-disable').onclick();assert.equal(requests.length,2);
 consent=true;const p=el('smb-startup-disable').onclick();assert(el('smb-startup-disable').disabled);await el('smb-startup-disable').onclick();assert.equal(requests.length,3);
 assert.equal(requests[2][1].enabled,'0');assert.equal(requests[2][1].confirmation,'DISABLE_SMB_NEXT_BOOT');assert.equal(requests[2][1].revision,status.revision);
 resolve({code:'1'});await p;assert(el('smb-startup-result').textContent.includes('Startup disabled'));
 status={...status,revision:'bad'};await el('smb-startup-refresh').onclick();assert(el('smb-startup-disable').disabled);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(p/"files/www/oem-tools/tools.js")],check=True,timeout=8)
  print("SMB_EXACT_STAGE=PASS; INVENTORY_AND_DISABLE_ONLY=PASS; BROWSER_UAT=NOT_RUN")
