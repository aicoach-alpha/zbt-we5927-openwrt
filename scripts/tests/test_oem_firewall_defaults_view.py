import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/firewall-defaults-view.js'
class FirewallDefaultsView(unittest.TestCase):
 def test_both_native_views_and_fail_closed(self):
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
  assert.equal(posts[0][0],'/webapi?op='+(kind==='defaults'?'set_fw_setting':'set_nat_acceleration'));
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
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
