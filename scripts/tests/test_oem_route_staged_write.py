"""Exercise staged managed route UI and exact adapter; no live network."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class RouteStagedWrite(unittest.TestCase):
 def test_staged_route_transaction(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertEqual(sha(p/"development-manifest.json"),proof["manifest_sha256"])
  self.assertEqual(sha(BASE/"stage_variant.py"),proof["source_stage_sha256"])
  self.assertIs(proof["flash_allowed"],False)
  name="chunk-f4abe284.0366174d.js";asset=p/"files/www/assets/js"/name
  self.assertEqual(sha(asset),proof["files"]["files/www/assets/js/"+name])
  for n in ("read-only-adapter","write-adapter"):
   self.assertEqual((p/"files/usr/libexec/oem-updated"/n).read_bytes(),(BASE/"backend"/(n+".sh")).read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('var o=({'),b=s.indexOf(',r=o.render,a=[]',a);
assert(a>=0&&b>a);
let consent=false,response,posts=[],resolve;
const c=vm.runInNewContext(s.slice(a+6,b),{window:{confirm:()=>consent}});
const row={name:'veci2_route_office',target:'192.0.2.0',editable:'true',table:'254'};
const v={...c.data(),...c.methods,$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_static_route');return response;},post:(url,body)=>{assert.equal(url,'/cgi-bin/webapi?op=set_static_route');posts.push(JSON.parse(JSON.stringify(body)));return new Promise(r=>resolve=r);}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:[row,{...row,name:'foreign',editable:'false'}],interface_list:['wan']};
 await v.refresh();v.name='office';v.target='192.0.2.0';v.gateway='192.0.2.1';
 await v.save();assert.equal(posts.length,0);
 consent=true;v.remove(v.rows[1]);assert.equal(posts.length,0);
 let p=v.save();await Promise.resolve();assert.equal(posts.length,1);
 assert.deepEqual(posts[0],{name:'office',target:'192.0.2.0',netmask:'255.255.255.0',interface:'wan',gateway:'192.0.2.1',confirmation:'SAVE_ROUTE',revision:'a'.repeat(64)});
 await v.save();await v.remove(row);assert.equal(posts.length,1);
 response={code:'1',revision:'b'.repeat(64),data:[row],interface_list:['wan']};
 resolve({code:'1'});await p;assert.equal(v.revision,'b'.repeat(64));
 p=v.remove(row);await Promise.resolve();assert.equal(posts.length,2);assert.equal(posts[1].revision,'b'.repeat(64));assert.equal(posts[1].confirmation,'DELETE_ROUTE');
 response={code:'-4'};resolve({code:'1'});await p;assert.equal(v.revision,'');assert.equal(v.rows.length,0);assert(v.message.includes('unavailable'));await v.save();assert.equal(posts.length,2);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(asset)],check=True,timeout=8)
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + sha(p/'development-manifest.json'))
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print("EXACT_ROUTE_WRITE_COMPONENT=PASS; BROWSER_UAT=NOT_RUN")
