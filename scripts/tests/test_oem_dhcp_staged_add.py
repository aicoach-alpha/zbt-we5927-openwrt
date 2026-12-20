"""Exercise exact staged DHCP add flow against a local mock."""
import os,subprocess,unittest,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'verified staged package required')
class StagedDhcpAdd(unittest.TestCase):
 def test_add_confirmation_single_flight_and_failed_refresh(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])
  proof=json.loads((ROOT/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  name='chunk-003dfc75.536cfc93.js';a=p/'files/www/assets/js'/name
  self.assertEqual(sha(a),proof['files']['files/www/assets/js/'+name])
  self.assertEqual(sha(p/'development-manifest.json'),proof['manifest_sha256'])
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('put_static:function()'),b=s.indexOf(',get_dhcp_config:function()',a);
assert(a>=0&&b>a);
let approve=false,response,posts=[],resolve;
const methods=vm.runInNewContext('({'+s.slice(a,b)+'})',{window:{confirm:()=>approve}});
const row={mac:'02:11:22:33:44:55',ip:'192.168.1.20',name:'fixture'};
const v={...methods,add_value:row,isCompatibleIP:()=>true,corporation:'SL',$message:{error:()=>{}},$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:[],arp_mac_list:[]};await v.get_static_dhcp();
 v.put_static();assert.equal(posts.length,0);
 approve=true;const add=v.put_static();v.put_static();await Promise.resolve();
 assert.equal(posts.length,1);assert.equal(posts[0][0],'/cgi-bin/webapi?op=set_static_dhcp');
 assert.equal(JSON.stringify(posts[0][1]),JSON.stringify(row));
 response={code:'1',revision:'b'.repeat(64),data:[row],arp_mac_list:[]};resolve({code:'1'});await add;
 assert.equal(v.exists_list[0].mac,row.mac);assert.equal(v._reservationRevision,response.revision);
 const second=v.put_static();await Promise.resolve();response={code:'-4'};resolve({code:'1'});await second;
 assert.equal(v._reservationRevision,'');assert.equal(v.exists_list.length,0);v.put_static();assert.equal(posts.length,2);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(a)],check=True,timeout=5)
  r=json.loads((ROOT/'rebuild/veci-v2/contracts/owner-final-source-evidence.json').read_text())['modules']['dhcp_dns_static_leases']
  self.assertEqual(r['status'],'pass')
  for f,h in r['source_sha256'].items():self.assertEqual(sha(ROOT/f),h,f)
  self.assertEqual(sha(ROOT/r['receipt']['log_file']),r['receipt']['log_sha256'])
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + sha(p/'development-manifest.json'))
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print('EXACT_DHCP_ADD_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN')
