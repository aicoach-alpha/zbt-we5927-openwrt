import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/dhcp-lease-method.js'
class LeaseView(unittest.TestCase):
 def test_stale_and_failed_poll(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const m=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8')+'})');
const row={dhcp_mac:'02:00:00:00:00:01',dhcp_ip:'192.0.2.2',dhcp_host:'fixture',dhcp_remain_lease:'200'};
let response,resolve,reads=0;
const v={...m,dhcp_allocation:[],$req:{get:async()=>{reads++;return response}}};
(async()=>{
 response={code:'1',data:[row]};await v.get_dhcp_allocation();assert.equal(v.dhcp_allocation[0].dhcp_ip,row.dhcp_ip);assert.equal(v.leaseState,'observed');
 response={code:'1',data:[]};await v.get_dhcp_allocation();assert.equal(v.leaseState,'empty');
 response={code:'-4'};await v.get_dhcp_allocation();assert.equal(v.dhcp_allocation.length,0);assert.equal(v.leaseState,'unavailable');
 response={code:'1',data:[{...row,dhcp_remain_lease:'bad'}]};await v.get_dhcp_allocation();assert.equal(v.dhcp_allocation.length,0);
 v.$req.get=()=>new Promise(r=>resolve=r);const p=v.get_dhcp_allocation();assert.equal(v.leaseState,'loading');assert.equal(v.get_dhcp_allocation(),p);await Promise.resolve();v.invalidateLeaseRead();resolve({code:'1',data:[row]});await p;assert.equal(v.dhcp_allocation.length,0);assert.equal(v.leaseState,'unavailable');
 v.$req.get=async()=>{throw Error('offline')};await v.get_dhcp_allocation();assert.equal(v.dhcp_allocation.length,0);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
