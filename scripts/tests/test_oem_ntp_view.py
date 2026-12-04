import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/ntp-view.js'
class NtpView(unittest.TestCase):
 def test_read_only_flags_and_guarded_server_update(self):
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
 assert.equal(posts[0][0],'/webapi?op=set_ntp');assert.equal(posts[0][1].timezone,'WIB-7');assert.equal(posts[0][1].enable_ntp_server,'0');assert.equal(posts[0][1].enable_ntp_client,'1');
 resolve({code:'-4'});await p;assert.equal(v.snapshot,null);
 await v.refresh();const canceled=v.save();v.invalidate();await canceled;assert.equal(posts.length,1);
 response=row;await v.refresh();v.primary='pool.example.com';let save=v.save();await Promise.resolve();resolve({code:'1'});await save;assert.equal(v.snapshot,null);assert(v.message.includes('not confirmed'));
 await v.refresh();v.primary='pool.example.com';save=v.save();await Promise.resolve();response={...row,server_primary:'pool.example.com',enable_ntp_client:'1'};resolve({code:'1'});await save;assert.equal(v.snapshot.client,'1');assert.equal(v.primary,'pool.example.com');assert(v.message.includes('read back'));
 response={code:'-4'};await v.refresh();assert.equal(v.snapshot,null);
 v.$req.get=()=>new Promise(r=>resolve=r);const q=v.refresh();await Promise.resolve();v.invalidate();resolve(row);await q;assert.equal(v.snapshot,null);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=8)
