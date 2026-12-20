import subprocess,unittest,os,tempfile,hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/firewall-defaults-view.js'
class FirewallDefaultsView(unittest.TestCase):
 def run_component(self,path,route):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let consent=false;
const factory=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>consent}});
(async()=>{
 for(const kind of ['defaults','offload']){
  const c=factory(kind);let response,posts=[],resolve;
  const v={...c.data(),...c.methods,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
  response={code:'1',revision:'a'.repeat(64),data:kind==='defaults'?{drop_invalid:'1',syn_flood:'1',wan_input:'REJECT'}:{status:'0',hardware_configured:'0'}};
  await v.refresh();assert.equal(v.revision,response.revision);consent=false;await v.save();assert.equal(posts.length,0);
  consent=true;const stale=v.save();v.invalidate();await stale;assert.equal(posts.length,0);await v.refresh();
  const p=v.save();await v.save();await Promise.resolve();assert.equal(posts.length,1);
  assert.equal(posts[0][0],process.argv[2]+'?op='+(kind==='defaults'?'set_fw_setting':'set_nat_acceleration'));
  assert.equal(posts[0][1].confirmation,kind==='defaults'?'SAVE_FIREWALL_DEFAULTS':'SAVE_SOFTWARE_OFFLOAD');
  assert(!('wan_input' in posts[0][1]));assert(!('hardware_configured' in posts[0][1]));
  resolve({code:'-4'});await p;assert.equal(v.revision,'');await v.save();assert.equal(posts.length,1);
  const original={code:'1',revision:'a'.repeat(64),data:kind==='defaults'?{drop_invalid:'1',syn_flood:'1',wan_input:'REJECT'}:{status:'0',hardware_configured:'0'}};
  response=original;await v.refresh();if(kind==='defaults')v.drop='0';else v.offload='1';
  let save=v.save();await Promise.resolve();resolve({code:'1'});await save;assert.equal(v.revision,'');assert(v.message.includes('not confirmed'));
  await v.refresh();if(kind==='defaults')v.drop='0';else v.offload='1';
  save=v.save();await Promise.resolve();response={...original,revision:'b'.repeat(64),data:{...original.data,...(kind==='defaults'?{drop_invalid:'0'}:{status:'1'})}};resolve({code:'1'});await save;assert.equal(v.revision,'b'.repeat(64));assert(v.message.includes('read back'));
  response={code:'-4'};await v.refresh();assert.equal(v.revision,'');
  v.$req.get=()=>new Promise(r=>resolve=r);const pending=v.refresh();await Promise.resolve();v.invalidate();resolve({code:'1',revision:'b'.repeat(64),data:{drop_invalid:'1',syn_flood:'1',wan_input:'REJECT',status:'0',hardware_configured:'0'}});await pending;assert.equal(v.revision,'');
 }
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(path),route],check=True,timeout=5)

 def test_both_native_views_and_fail_closed(self):
  self.run_component(P,'/webapi')

 @unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact stage required')
 def test_exact_staged_firewall_components(self):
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
  for name,kind,prefix,suffix in [('chunk-f69e95a2.1b05a45e.js','defaults','var l=',',i=l.render,s=[]'),('chunk-2d2266bc.9711a822.js','offload','var c=',',n=c.render,i=[]')]:
   chunk=(pkg/'files/www/assets/js'/name).read_text()
   self.assertEqual(chunk.count(prefix+component+'('+json.dumps(kind)+')'+suffix),1)
  import sys
  sys.path.insert(0, str(root / "rebuild/oem-updated"))
  from stage_inventory_digest import inventory_digest
  print("STAGED_MANIFEST_SHA256=" + sha(pkg/"development-manifest.json"))
  print("STAGED_INVENTORY_SHA256=" + inventory_digest(proof["files"]))
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'actual-component.js';f.write_text(component)
   self.run_component(f,'/cgi-bin/webapi')
