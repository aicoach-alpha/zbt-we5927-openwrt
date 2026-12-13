"""Exact vendor asset anchors and read-only UI behavior, never a flash."""
import hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
FRONT=ROOT/"rebuild/oem-updated/frontend"
class FirmwareTrafficReview(unittest.TestCase):
 def test_firmware_view_does_not_offer_install(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
(async()=>{
 for (const x of [{code:'-6',release_status:'unverified',install_allowed:false,catalog_verified:false},{code:'-6',release_status:'unverified',install_allowed:true,catalog_verified:false},{code:'-6',release_status:'unverified',install_allowed:false,catalog_verified:true},{code:'-6',release_status:'unverified',install_allowed:false,catalog_verified:false,url:'unexpected'},null]){
  for(const rejected of [false,true]) {
  const calls=[],v={...c.data(),$bus:{emit(){}},$req:{get:async p=>{calls.push(p);if(p.includes('get_sys_version'))return {code:'1',sysversion:'25.12.6'};if(rejected)throw x;return x;},post(){throw Error('mutation forbidden')}}};
  c.created.call(v);await Promise.resolve();await Promise.resolve();
  assert.deepEqual(calls,['/webapi?op=get_sys_version','/webapi?op=online_upgrade_check']);
  assert.equal(v.version,'25.12.6');
  assert.equal(v.catalog.includes('Belum ada katalog'),!!x&&x.install_allowed===false&&x.catalog_verified===false&&!x.url);
  const html=JSON.stringify(c.render.call(v,(...a)=>a));assert(html.includes('/oem-tools/#firmware-image')&&html.includes('terkunci'));assert(!html.includes('url_upgrade')&&!html.includes('online_upgrade_apply'));
  }
 }
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(FRONT/"firmware-view.js")],check=True,timeout=5)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_firmware_and_traffic_components(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  stage=(FRONT.parent/"stage_variant.py").read_text()
  rows=(
   ("chunk-25db5b9c.30ea3a80.js","var a=function(){",",d=u,r=","eb8bc95737540869cfaf51d83f6be6cc0ef1a0880bd45b8eb19e3dbdc5b663a3","firmware-view.js","var u=",",a=u.render,n=[]"),
   ("chunk-2d0dac93.ea499f5a.js","var n=function(){",",m=Object(c[","82bf7c13f0cdff7a476d635a1b519c363bd694f16324d0d5d6f4c34e178ce769","traffic-view.js","var p=",',n=p.render,e=[],c=a("2877")'),
  )
  with tempfile.TemporaryDirectory() as tmp:
   for name,first,last,digest,view,prefix,suffix in rows:
    for token in (name,digest,view):self.assertIn(token,stage)
    raw=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/"+name]).decode()
    start=raw.index(first);end=raw.index(last,start);old=raw[start:end]
    self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),digest);self.assertEqual(raw.count(old),1)
    patched=raw.replace(old,prefix+(FRONT/view).read_text().strip()+suffix)
    self.assertNotIn("op=url_upgrade",patched)
    self.assertNotIn("op=online_upgrade_apply",patched)
    self.assertNotIn("op=sysupgrade_execute",patched)
    p=Path(tmp)/name;p.write_text(patched);subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=8)
  print("EXACT_FIRMWARE_TRAFFIC_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN")
