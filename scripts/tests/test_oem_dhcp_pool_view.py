import subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
class PoolView(unittest.TestCase):
 def test_pool_validation_and_stale_revision(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const m=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8')+','+fs.readFileSync(process.argv[2],'utf8')+'})',{window:{confirm:()=>consent}});
let consent=false,posts=[],response,resolve,errors=0;
const d={dhcp_enabled:'1',dhcp_start:'100',dhcp_end:'200',dhcp_head:'192.168.1',dhcp_lease:'1h',dhcp_option:''};
const v={...m,$message:{error:()=>errors++},duration_err_alert:()=>errors++,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:d};await v.get_dhcp_config();assert.equal(v._dhcpRevision,response.revision);
 response={...response,data:{...d,dhcp_lease:'bad'}};await v.get_dhcp_config();assert.equal(v._dhcpRevision,'');
 response={...response,data:d};await v.get_dhcp_config();v.set_dhcp_config();assert.equal(posts.length,0);
 consent=true;v.dhcp_state[3]='1.5';v.set_dhcp_config();assert.equal(posts.length,0);
 v.dhcp_state[3]='169';v.set_dhcp_config();assert.equal(posts.length,0);
 v.dhcp_state[3]='168';const p=v.set_dhcp_config();v.set_dhcp_config();await Promise.resolve();assert.equal(posts.length,1);assert.equal(posts[0][1].dhcp_lease,'604800');assert.equal(posts[0][1].confirmation,'SAVE_DHCP_POOL');
 response={code:'1',revision:'b'.repeat(64),data:{...d,dhcp_lease:'7d'}};resolve({code:'1'});await p;assert.equal(v._dhcpRevision,response.revision);
 const queued=v.set_dhcp_config();v.invalidateDhcpConfig();await queued;assert.equal(posts.length,1);
 let reads=0;v.$req.get=async()=>{reads++;return response;};
 const abandoned=v.get_dhcp_config();v.invalidateDhcpConfig();await abandoned;assert.equal(reads,0);
 v.$req.get=()=>new Promise(r=>resolve=r);const q=v.get_dhcp_config();assert.equal(v._dhcpRevision,'');await Promise.resolve();v.invalidateDhcpConfig();resolve(response);await q;assert.equal(v._dhcpRevision,'');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(ROOT/'rebuild/oem-updated/frontend/dhcp-pool-methods.js'),str(ROOT/'rebuild/oem-updated/frontend/dhcp-pool-save.js')],check=True,timeout=5)
