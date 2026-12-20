import subprocess,unittest,os,tempfile,hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/ntp-view.js'
class NtpView(unittest.TestCase):
 def run_component(self, path, route):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let consent=false,response,posts=[],resolve;
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>consent}});
const v={...c.data(),...c.methods,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 const row={code:'1',enable_ntp_client:'0',enable_ntp_server:'0',timezone:'WIB-7',server_primary:'time.example.com',server_secondary:''};
 response=row;await v.refresh();assert.equal(v.snapshot.timezone,'WIB-7');
 await v.save();assert.equal(posts.length,0);
 consent=true;v.primary='invalid host';await v.save();assert.equal(posts.length,0);
 v.primary='time.example.com';const p=v.save();await v.save();await Promise.resolve();assert.equal(posts.length,1);
 assert.equal(posts[0][0],process.argv[2]+'?op=set_ntp');assert.equal(posts[0][1].timezone,'WIB-7');assert.equal(posts[0][1].enable_ntp_server,'0');assert.equal(posts[0][1].enable_ntp_client,'1');
 resolve({code:'-4'});await p;assert.equal(v.snapshot,null);
 await v.refresh();const canceled=v.save();v.invalidate();await canceled;assert.equal(posts.length,1);
 response=row;await v.refresh();v.primary='pool.example.com';let save=v.save();await Promise.resolve();resolve({code:'1'});await save;assert.equal(v.snapshot,null);assert(v.message.includes('not confirmed'));
 await v.refresh();v.primary='pool.example.com';save=v.save();await Promise.resolve();response={...row,server_primary:'pool.example.com',enable_ntp_client:'1'};resolve({code:'1'});await save;assert.equal(v.snapshot.client,'1');assert.equal(v.primary,'pool.example.com');assert(v.message.includes('read back'));
 let reads=0;const get=v.$req.get;v.$req.get=async()=>{reads++;return response};
 const abandoned=v.refresh();c.deactivated.call(v);await abandoned;
 assert.equal(reads,0);assert.equal(v.message,'');v.$req.get=get;
 response={code:'-4'};await v.refresh();assert.equal(v.snapshot,null);
 v.$req.get=()=>new Promise(r=>resolve=r);const q=v.refresh();await Promise.resolve();v.invalidate();resolve(row);await q;assert.equal(v.snapshot,null);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(path),route],check=True,timeout=8)

 def test_read_only_flags_and_guarded_server_update(self):
  self.run_component(P,'/webapi')

 @unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact stage required')
 def test_exact_staged_component(self):
  root=P.parents[3]
  pkg=Path(os.environ['VECI_TEST_OEM_STAGED'])
  proof=json.loads((root/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
  self.assertFalse(any(p.is_symlink() for p in pkg.rglob('*')))
  self.assertEqual({p.relative_to(pkg).as_posix():sha(p) for p in pkg.rglob('*') if p.is_file()},proof['files'])
  self.assertEqual(sha(root/'rebuild/oem-updated/stage_variant.py'),proof['source_stage_sha256'])
  for path,src in [('files/www/cgi-bin/webapi','webapi'),('files/usr/libexec/oem-updated/read-only-adapter','read-only-adapter.sh'),('files/usr/libexec/oem-updated/write-adapter','write-adapter.sh')]:
   self.assertEqual((pkg/path).read_bytes(),(root/'rebuild/oem-updated/backend'/src).read_bytes())
  component=P.read_text().strip().replace('/webapi?','/cgi-bin/webapi?')
  chunk=(pkg/'files/www/assets/js/chunk-2d21dbcb.d508d1ac.js').read_text()
  self.assertEqual(chunk.count('var o='+component+',i=o.render,s=[]'),1)
  import sys
  sys.path.insert(0, str(root / "rebuild/oem-updated"))
  from stage_inventory_digest import inventory_digest
  print("STAGED_MANIFEST_SHA256=" + sha(pkg/"development-manifest.json"))
  print("STAGED_INVENTORY_SHA256=" + inventory_digest(proof["files"]))
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'actual-component.js';f.write_text(component)
   self.run_component(f,'/cgi-bin/webapi')
