"""Exercise actual release-only UI with simulated transport, never a router."""
import os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"rebuild/oem-updated/frontend/release-maintenance.js"

class ReleaseMaintenanceUI(unittest.TestCase):
 def test_ui_confirmation_session_and_receipts(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),{webcrypto}=require('crypto');
const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,{disabled:false,files:[],textContent:''});return elements.get(id);};
const token='a'.repeat(32),boot='12345678-1234-1234-1234-123456789abc';
let consent=false,requests=[],response,handler;
const context=vm.createContext({document:{getElementById:get},sid:token,Blob,crypto:webcrypto,AbortController,setTimeout,clearTimeout,
 window:{confirm:()=>consent},fetch:async(url,opts)=>{requests.push({url,opts});return handler?handler(url,opts):{ok:true,json:async()=>response};}});
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),context);
const btn=id=>get('release-'+id),click=id=>btn(id).onclick();
(async()=>{
 response={ok:true,boot_id:boot,reset_release_available:false,upgrade_release_available:false,release:null};
 await click('refresh');
 assert.equal(btn('reset').disabled,true);assert.equal(btn('ota').disabled,true);assert.equal(btn('apply').disabled,true);
 const file=new Blob(['approved test']);
 const sha=Buffer.from(await webcrypto.subtle.digest('SHA-256',await file.arrayBuffer())).toString('hex');
 const release={sha256:sha,size:file.size,tag:'test',asset:'test.bin'};
 response={ok:true,boot_id:boot,reset_release_available:true,upgrade_release_available:true,release};
 await click('refresh');assert.equal(btn('reset').disabled,false);
 const count=requests.length;await click('reset');assert.equal(requests.length,count);
 btn('image').files=[file];btn('image').onchange();
 response={verified:true,install_allowed:true,sha256:sha,ticket:'b'.repeat(64)};
 await click('manual');assert.equal(btn('apply').disabled,false);
 assert.equal(await requests.at(-1).opts.body.text(),token+sha+'approved test');
 await click('apply');assert.equal(btn('apply').disabled,false);
 consent=true;
 response={accepted:true,sha256:sha};await click('apply');
 assert.equal(await requests.at(-1).opts.body.text(),token+sha+'b'.repeat(64)+'approved test');
 assert.equal(btn('apply').disabled,true);assert.match(btn('result').textContent,/not verified/);
 response={ok:true,boot_id:boot,reset_release_available:true,upgrade_release_available:true,release};
 await click('refresh');
 response={verified:true,install_allowed:true,sha256:sha,ticket:'c'.repeat(64)};
 await click('ota');
 assert.equal(await requests.at(-1).opts.body.text(),token+sha+file.size+'\ntest\ntest.bin\n');
 let resolve;
 handler=()=>new Promise(r=>{resolve=r});
 const applying=click('apply');await Promise.resolve();
 context.sid='d'.repeat(32);context.OemReleaseMaintenance.reset();
 resolve({ok:true,json:async()=>({accepted:true,sha256:sha})});
 await applying;assert.equal(btn('result').textContent,'');assert.equal(btn('apply').disabled,true);
 handler=null;
 response={ok:true,boot_id:boot,reset_release_available:true,upgrade_release_available:false,release:null};
 await click('refresh');
 response={accepted:true,previous_boot_id:boot,reset_verified:false};await click('reset');
 assert.equal(JSON.parse(requests.at(-1).opts.body).confirmation,'ERASE_WE5927_CONFIGURATION');
 assert.equal(btn('reset').disabled,true);assert.match(btn('result').textContent,/not verified/);
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
  subprocess.run(["node","-e",js,str(SOURCE)],check=True,timeout=10)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
 def test_staged_execution_entrypoints_and_no_approval_files(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  self.assertEqual((p/"files/www/cgi-bin/oem-maintenance").read_bytes(),(ROOT/"rebuild/oem-updated/backend/release-maintenance.sh").read_bytes())
  self.assertEqual((p/"files/www/oem-tools/release-maintenance.js").read_bytes(),SOURCE.read_bytes())
  html=(p/"files/www/oem-tools/index.html").read_text()
  for n in ("release-refresh","release-image","release-manual","release-ota","release-apply","release-reset","release-result"):
   self.assertEqual(html.count('id="'+n+'"'),1)
  self.assertNotIn("oem-maintenance-upgrade-approved","\n".join(str(x.relative_to(p)) for x in p.rglob("*")))
  self.assertNotIn("oem-maintenance-reset-approved","\n".join(str(x.relative_to(p)) for x in p.rglob("*")))
