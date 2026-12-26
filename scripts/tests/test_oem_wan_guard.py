"""Exercise exact staged WAN methods with mock transport, never live network."""
import hashlib,json,os,subprocess,unittest
from pathlib import Path
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class WanGuard(unittest.TestCase):
 def test_wan_refresh_and_save_guards(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-4f3e33ae.e79f6535.js"
  root=Path(__file__).resolve().parents[2]
  pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
  proof=json.loads((root/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertEqual(sha(pkg/"development-manifest.json"),proof["manifest_sha256"])
  self.assertEqual(sha(root/"rebuild/oem-updated/stage_variant.py"),proof["source_stage_sha256"])
  self.assertEqual(sha(p),proof["files"]["files/www/assets/js/"+p.name])
  for rel,src in (("files/www/cgi-bin/webapi","webapi"),("files/usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh")):
   self.assertEqual((pkg/rel).read_bytes(),(root/"rebuild/oem-updated/backend"/src).read_bytes())
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('get_wan_config:function()'),b=s.indexOf('get_wan_status:function()',a),c=s.indexOf('handleSave:function()'),d=s.indexOf(',refreshPppoeStatus:function()',c);
assert(a>=0&&b>a&&c>=0&&d>c);
assert(!s.includes('setInterval((function(){t.get_wan_config()}),3e3'));
assert(s.includes('clearInterval(this.traffic_timer),this.invalidateWanRead()'));
let consent=false,resp,postReply,gets=0,posts=[],success=0,errors=0,pending;
const m=vm.runInNewContext('({'+s.slice(a,b)+s.slice(c,d)+'})',{window:{confirm:()=>consent}});
const v={...m,value_dhcp:[],value_pppoe:[],value_static:[],$message:{success:()=>success++,error:()=>errors++},
 $req:{get:async()=>{gets++;return typeof resp==='function'?resp():resp},post:(url,body)=>{posts.push([url,body]);return new Promise(r=>postReply=r)}}};
const make=(proto='dhcp',rev='a',patch={})=>({code:'1',revision:rev.repeat(64),data:{proto,dns_primary:'1.1.1.1',dns_secondary:'',ipaddr:'192.0.2.2',netmask:'255.255.255.0',gateway:'192.0.2.1',username:'',password:'',ac:'',service:'',...patch}});
(async()=>{
 const before=gets;const cancelled=v.get_wan_config();v.invalidateWanRead();assert.equal(await cancelled,false);assert.equal(gets,before);
 resp=make();resp.revision=[resp.revision];assert.equal(await v.get_wan_config(),false);assert.equal(v._wanRevision,'');
 resp=make();assert(await v.get_wan_config());assert.equal(v._wanRevision,'a'.repeat(64));
 resp={code:'-4'};assert.equal(await v.get_wan_config(),false);assert.equal(v._wanRevision,'');await v.handleSave();assert.equal(posts.length,0);
 resp=()=>new Promise(r=>pending=r);const x=v.get_wan_config(),y=v.get_wan_config();assert.equal(x,y);await Promise.resolve();v.invalidateWanRead();pending(make());assert.equal(await x,false);assert.equal(v._wanRevision,'');
 resp=make('pppoe');await v.get_wan_config();v.selected_protocol='static';await v.handleSave();assert.equal(posts.length,0);
 consent=true;let p=v.handleSave();assert.equal(posts.length,1);assert.equal(posts[0][1].confirmation,'REPLACE_PPPOE_NEXT_BOOT');await v.handleSave();assert.equal(posts.length,1);
 postReply({code:'1'});await p;assert.equal(v._wanRevision,'');assert.equal(success,0);
 resp=make('dhcp');await v.get_wan_config();v.selected_protocol='static';p=v.handleSave();resp=make('static','b',{ipaddr:'192.0.2.3'});postReply({code:'1',apply_state:'pending_manual_activation'});await p;assert.equal(success,0);assert.equal(v._wanRevision,'');
 resp=make('dhcp');await v.get_wan_config();v.selected_protocol='static';p=v.handleSave();resp=make('static','b',{netmask:'24'});postReply({code:'1',apply_state:'pending_manual_activation'});await p;assert.equal(success,1);assert.equal(v._wanRevision,'b'.repeat(64));
 p=v.handleSave();v.invalidateWanRead();postReply({code:'1',apply_state:'pending_manual_activation'});await p;assert.equal(success,1);assert.equal(v._wanRevision,'');
 resp=make('pppoe','a',{password:'fixture'});assert.equal(await v.get_wan_config(),false);assert.equal(v._wanRevision,'');
 assert(errors>=3);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(p)],check=True,timeout=8)
  print("WAN_REFRESH_AND_RECEIPT_GUARD=PASS; BROWSER_UAT=NOT_RUN")
