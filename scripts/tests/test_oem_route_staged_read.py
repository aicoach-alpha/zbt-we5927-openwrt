"""Read-only staged component and native evidence review; no network mutations."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'rebuild/oem-updated'
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'verified staged package required')
class RouteStagedRead(unittest.TestCase):
 def test_staged_read_matches_native_inventory_contract(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])
  proof=json.loads((ROOT/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertEqual(sha(p/'development-manifest.json'),proof['manifest_sha256'])
  self.assertEqual(sha(BASE/'stage_variant.py'),proof['source_stage_sha256'])
  name='chunk-f4abe284.0366174d.js';asset=p/'files/www/assets/js'/name
  self.assertEqual(sha(asset),proof['files']['files/www/assets/js/'+name])
  self.assertEqual((p/'files/usr/libexec/oem-updated/read-only-adapter').read_bytes(),(BASE/'backend/read-only-adapter.sh').read_bytes())
  self.assertEqual((p/'files/www/cgi-bin/webapi').read_bytes(),(BASE/'backend/webapi').read_bytes())
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('var o=({'),b=s.indexOf(',r=o.render,a=[]',a);
assert(a>=0&&b>a);
const c=vm.runInNewContext(s.slice(a+6,b));
let response,reads=0;
const v={...c.data(),...c.methods,$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_static_route');reads++;return response;}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:[{name:'veci2_route_test',target:'192.0.2.0',netmask:'255.255.255.0',interface:'wan',table:'254',editable:'true'}],interface_list:['wan']};
 await v.refresh();assert.equal(v.rows[0].target,'192.0.2.0');assert.equal(v.revision,response.revision);
 response={code:'1',revision:'b'.repeat(64),data:[],interface_list:['wan']};await v.refresh();assert.equal(v.rows.length,0);assert.equal(v.revision,response.revision);
 response={code:'-4'};await v.refresh();assert.equal(v.revision,'');assert.equal(v.rows.length,0);
 v.$req.get=async()=>{throw Error('offline')};await v.refresh();assert.equal(v.revision,'');assert.equal(v.interfaces.length,0);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(asset)],check=True,timeout=5)
  r=json.loads((ROOT/'rebuild/veci-v2/contracts/owner-final-source-evidence.json').read_text())['modules']['static_routes_policy']
  self.assertEqual(r['status'],'pass');self.assertEqual(r['receipt']['exit_code'],0)
  for f,h in r['source_sha256'].items():self.assertEqual(sha(ROOT/f),h,f)
  self.assertEqual(sha(ROOT/r['receipt']['log_file']),r['receipt']['log_sha256'])
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + sha(p/'development-manifest.json'))
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print('EXACT_ROUTE_READ_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN')
