"""Exercise exact staged vendor DHCP methods with a local mock transport."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"verified staged package required")
class StagedDhcpTransactions(unittest.TestCase):
 def test_reservation_read_and_guarded_delete(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-003dfc75.536cfc93.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('put_static:function()'),b=s.indexOf(',get_dhcp_config:function()',a);
assert(a>=0&&b>a);
const ctx={console:{log(){}},window:{confirm:()=>approve},Array};
let inventory; let approve=false,reads=0,posts=[],errors=[],result={code:'1'},revision='a'.repeat(64);
const methods=vm.runInNewContext('({'+s.slice(a,b)+'})',ctx);
const row={mac:'02:11:22:33:44:55',ip:'192.168.1.20',name:'fixture'};
inventory=[row];
const v={...methods,corporation:'SL',exists_list:[],check_list:[],$message:{error:x=>errors.push(x)},$req:{
 get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_static_dhcp');reads++;return {code:'1',revision,data:inventory,arp_mac_list:['02:11:22:33:44:55(192.168.1.20)']};},
 post:async(url,body)=>{posts.push([url,body]);if(result.code==="1")inventory=[];return result;}
}};
const flush=()=>new Promise(r=>setImmediate(r));
(async()=>{
 await v.get_static_dhcp();
 assert.equal(v._reservationRevision,revision);assert.equal(v.exists_list[0].mac,row.mac);
 v.removeBatch(row);assert.equal(posts.length,0);
 approve=true;v._reservationRevision='invalid';v.removeBatch(row);assert.equal(posts.length,0);
 await v.get_static_dhcp();const pending=v.removeBatch(row);v.removeBatch(row);await pending;
 assert.equal(posts.length,1);assert.equal(posts[0][0],'/cgi-bin/webapi?op=delete_static_dhcp');
 assert.equal(posts[0][1].revision,revision);assert.equal(posts[0][1].confirmation,'DELETE_RESERVATION');
 assert.equal(reads,3);assert.equal(v.exists_list.length,0);assert.equal(v._reservationRevision,revision);
 inventory=[row];await v.get_static_dhcp();assert.equal(reads,4);
 result={code:'-4'};await v.removeBatch(row);
 assert.equal(posts.length,2);assert.equal(v._reservationRevision,'');assert.equal(reads,4);
 assert(errors.some(x=>x.includes('not confirmed')));
 inventory=[row];await v.get_static_dhcp();v.$req.post=async(url,body)=>{posts.push([url,body]);return {code:'1'};};
 await v.removeBatch(row);assert.equal(posts.length,3);assert.equal(v._reservationRevision,'');assert.equal(v.exists_list.length,1);
 v.$req.get=async()=>{throw Error('offline')};await v.get_static_dhcp();assert.equal(v.exists_list.length,0);assert.equal(v.check_list.length,0);assert.equal(v._reservationRevision,'');v.removeBatch(row);assert.equal(posts.length,3);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(p)],check=True,timeout=5)
