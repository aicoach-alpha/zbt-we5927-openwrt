"""Verify exact staged maintenance UI with isolated transport, never a router."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class MaintenanceStage(unittest.TestCase):
 def test_exact_staged_maintenance_contracts(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  for path,src in (("files/www/oem-tools/tools.js","frontend/tools.js"),("files/usr/libexec/oem-updated/write-adapter","backend/write-adapter.sh"),("files/www/cgi-bin/webapi","backend/webapi"),("files/www/cgi-bin/oem-verify","backend/verify-only.sh")):
   self.assertEqual((p/path).read_bytes(),(BASE/src).read_bytes())
  tools=p/"files/www/oem-tools/tools.js"
  schedule=(p/"files/www/assets/js/chunk-2d228ff9.2e04f036.js").read_text()
  self.assertIn((BASE/"frontend/schedule-view.js").read_text().strip().replace("/webapi?","/cgi-bin/webapi?"),schedule)
  html=(p/"files/www/oem-tools/index.html").read_text()
  for name in ("firmware-form","firmware-image","firmware-sha","firmware-submit","reboot-check","reboot-now"):
   self.assertEqual(html.count('id="'+name+'"'),1)
  self.assertNotIn("op=sysupgrade_execute",html)
  js="""
const fs=require('fs'),assert=require('assert'),{webcrypto}=require('crypto');
const source=fs.readFileSync(process.argv[1],'utf8');
const block=source.slice(source.indexOf("let firmwareRequest = null;"),source.indexOf('// OEM DHCP form'));
const nodes={},el=id=>nodes[id]||=( {disabled:false,textContent:'',value:'',files:[]} );
let sid='fixture-session',calls=0,receipt,onUpload;
const crypto=webcrypto;
const fetch=async(url,options)=>{calls++;assert.equal(url,'/cgi-bin/oem-verify');assert.equal(options.method,'POST');assert.equal(options.redirect,'error');assert.equal(options.body.type,'application/octet-stream');if(onUpload)return onUpload(options);return {ok:true,json:async()=>receipt};};
eval(block);
(async()=>{
 const file=new Blob(['test fixture']);const hash=Buffer.from(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())).toString('hex');
 el('firmware-image').files=[file];el('firmware-sha').value=hash;
 const submit=()=>el('firmware-form').onsubmit({preventDefault(){}});
 receipt={verified:true,install_allowed:false,sha256:hash};
 await submit();assert(el('firmware-result').textContent.includes('Installation remains disabled'));assert.equal(calls,1);
 el('firmware-sha').oninput();assert.equal(el('firmware-result').textContent,'');
 const original=el('firmware-image').files[0];
 let finish;
 el('firmware-image').files=[{size:original.size,arrayBuffer:()=>new Promise(resolve=>{finish=resolve;})}];
 const pending=submit();
 el('firmware-image').files=[original];el('firmware-image').onchange();
 finish(await original.arrayBuffer());await pending;
 assert.equal(calls,1);assert.equal(el('firmware-result').textContent,'');
 for(const bad of [{install_allowed:true},{verified:false},{ticket:'unexpected'},{sha256:'bad'},
  {verified:false,error:'Signature checks passed'},{error:'signature_failed'}]){
  receipt={verified:true,install_allowed:false,sha256:hash,...bad};
  await submit();assert(!el('firmware-result').textContent.includes('checks passed'));
 }
 el('firmware-sha').value='0'.repeat(64);await submit();assert.equal(calls,7);
 el('firmware-sha').value=hash;
 let arrived,resolveResponse,signal;
 const started=new Promise(resolve=>{arrived=resolve;});
 onUpload=options=>new Promise(resolve=>{signal=options.signal;resolveResponse=resolve;arrived();});
 const old=submit();await started;el('firmware-sha').oninput();
 assert.equal(signal.aborted,true);
 resolveResponse({ok:true,json:async()=>({verified:true,install_allowed:false,sha256:hash})});
 await old;assert.equal(el('firmware-result').textContent,'');
 sid='';await submit();assert.equal(calls,8);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(tools)],check=True,timeout=8)
  print("EXACT_MAINTENANCE_STAGE=PASS; VERIFY_ONLY_UI=PASS; BROWSER_UAT=NOT_RUN")
