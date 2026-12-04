import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/dhcp-reservation-methods.js'
class ReservationRefresh(unittest.TestCase):
 def test_stale_list_and_write_single_flight(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const methods=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8')+'})',{window:{confirm:()=>true}});
const row={mac:'02:11:22:33:44:55',ip:'192.168.1.20',name:'fixture'};
let reads=0,posts=[],response,resolve;
const v={...methods,add_value:row,isCompatibleIP:()=>true,corporation:'SL',$message:{error:()=>{}},$req:{get:async()=>{reads++;return response},post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:[row],arp_mac_list:[]};
 await v.get_static_dhcp();assert.equal(v._reservationRevision,response.revision);
 response={code:'-4'};await v.get_static_dhcp();assert.equal(v._reservationRevision,'');assert.equal(v.exists_list.length,0);
 v.removeBatch(row);v.put_static();assert.equal(posts.length,0);
 response={code:'1',revision:'b'.repeat(64),data:[row],arp_mac_list:[]};
 await v.get_static_dhcp();const p=v.removeBatch(row);v.removeBatch(row);v.put_static();await Promise.resolve();
 assert.equal(posts.length,1);assert.equal(posts[0][1].revision,response.revision);
 response={code:'1',revision:'c'.repeat(64),data:[],arp_mac_list:[]};resolve({code:'1'});await p;
 assert.equal(v.exists_list.length,0);assert.equal(v.check_list.length,0);assert.equal(v._reservationRevision,response.revision);
 const staleAdd=v.put_static();await Promise.resolve();
 const before=reads;await v.get_static_dhcp();assert.equal(reads,before);
 resolve({code:'1'});await staleAdd;assert.equal(v._reservationRevision,'');
 await v.get_static_dhcp();const goodAdd=v.put_static();await Promise.resolve();
 response={...response,data:[{...row,mac:row.mac.toUpperCase()}]};resolve({code:'1'});await goodAdd;
 assert.equal(v._reservationRevision,response.revision);
 const staleDelete=v.removeBatch(row);await Promise.resolve();resolve({code:'1'});await staleDelete;
 assert.equal(v._reservationRevision,'');
 await v.get_static_dhcp();
 const add=v.put_static();await Promise.resolve();assert.equal(posts.length,5);resolve({code:'-4'});await add;
 assert.equal(v._reservationRevision,'');assert.equal(v._reservationBusy,false);
 v.$req.get=async()=>{throw Error('offline')};await v.get_static_dhcp();assert.equal(v._reservationRevision,'');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
