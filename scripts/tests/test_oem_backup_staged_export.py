"""Source-only private backup export, using the exact staged JS and CGI."""
import json,os,subprocess,unittest,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
NATIVE=ROOT/"rebuild/veci-v2/packages/veci-v2-ui/files/www"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class BackupStagedExport(unittest.TestCase):
 def test_exact_private_export_and_digest_session_guard(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  self.assertEqual((p/"files/usr/libexec/oem-updated/shared-backup").read_bytes(),(NATIVE/"cgi-bin/veci2-backup").read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/veci2-backup").read_text(),"#!/bin/sh\nexec /usr/libexec/oem-updated/shared-backup\n")
  script=p/"files/www/oem-tools/backup.js"
  self.assertEqual(script.read_bytes(),(NATIVE/"veci2/backup.js").read_bytes())
  stock=(p/"files/www/assets/js/chunk-153df413.d4aab695.js").read_text()
  self.assertIn((BASE/"frontend/backup-view.js").read_text().strip(),stock)
  self.assertNotIn("op=sysupgrade_backup",stock)
  html=(p/"files/www/oem-tools/index.html").read_text()
  self.assertEqual(html.count('id="backup-export"'),1)
  self.assertIn('src="backup.js"',html)
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert'),{webcrypto}=require('crypto');
const nodes={},el=id=>nodes[id]||=( {disabled:false,textContent:'',files:[]} );
const bytes=new TextEncoder().encode('test archive only');
let calls=0,downloads=0,expected,replySession,valid=true;
const ctx=vm.createContext({el,sid:'a'.repeat(32),crypto:webcrypto,Blob,Uint8Array,TextEncoder,
 URL:{createObjectURL:()=> 'blob:fixture',revokeObjectURL(){}},setTimeout:()=>0,
 document:{createElement:()=>({click(){downloads++;assert.equal(this.download,'VeCI-WE5927-config.tar.gz')}})},
 fetch:async(url,opts)=>{calls++;assert.equal(url,'/cgi-bin/veci2-backup');assert.equal(opts.method,'POST');assert.equal(opts.body,ctx.sid);assert.equal(opts.cache,'no-store');assert.equal(opts.credentials,'omit');return {ok:valid,status:403,headers:{get:()=>expected},arrayBuffer:async()=>{if(replySession!==undefined)ctx.sid=replySession;return bytes.buffer;}}}
});
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),ctx);
(async()=>{
 const digest=Buffer.from(await webcrypto.subtle.digest('SHA-256',bytes)).toString('hex');
 expected=digest;await el('backup-export').onclick();assert.equal(downloads,1);assert(el('backup-message').textContent.includes(digest));
 expected='0'.repeat(64);await el('backup-export').onclick();assert.equal(downloads,1);assert(el('backup-message').textContent.includes('Checksum'));
 expected=digest;replySession='b'.repeat(32);await el('backup-export').onclick();assert.equal(downloads,1);
 replySession=undefined;valid=false;await el('backup-export').onclick();assert.equal(downloads,1);assert(el('backup-message').textContent.includes('403'));
 ctx.sid='';await el('backup-export').onclick();assert.equal(calls,4);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(script)],check=True,timeout=8)
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + hashlib.sha256((p/'development-manifest.json').read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print("EXACT_BACKUP_EXPORT_STAGE=PASS; PRIVATE_DOWNLOAD_FIXTURE=PASS; RESTORE_NOT_ACCEPTED; BROWSER_UAT=NOT_RUN")
