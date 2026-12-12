"""Run exact staged inventory callbacks with mocked HTTP; no live router."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class ClientInventory(unittest.TestCase):
 def test_inventory_validation_and_lifecycle(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-2d0c8fa4.ea2af3a8.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert'),s=fs.readFileSync(process.argv[1],'utf8');
assert(s.includes('readInventory:function'),'native inventory guard missing');
assert(s.includes('this.stopInventory()'));assert(s.includes('t._v(t.arp_status)'));
let timers=0,cleared=0,confirmed=true;
const a=s.indexOf('methods:{get_wifi_client:'),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);
const m=vm.runInNewContext('({'+s.slice(a+9,b)+'})',{window:{confirm:()=>confirmed},setInterval:()=>++timers,clearInterval:()=>cleared++});
const rev='a'.repeat(64),arp={code:'1',list:[{ipaddr:'192.168.1.2',macaddr:'02:00:00:00:00:01',interface:'br-lan'}]};
const wifi={code:'1',device_table:'1',policy_scope:'owned_mac_blacklist_only',revision:rev,list:[{...arp.list[0],wifi_type_ssid:'2.4G/Lab',operation:'ACCEPT',operation_scope:'lan_to_wan',runtime_verified:'false',revision:rev}]};
let responses={get_arp:arp,get_wifi_client:wifi},calls=0,resolve;
const t={...m,$req:{get:async (url,options)=>{assert.equal(options.timeout,8000);assert(/^[/]cgi-bin[/]webapi[?]op=get_(wifi_client|arp)$/.test(url));calls++;return responses[url.split('op=')[1]]}}};
(async()=>{
 t.startInventory();t.startInventory();await Promise.all([t.get_wifi_client(),t.get_arp()]);
 assert.equal(timers,1);assert.equal(calls,2);assert.equal(t.arp_list.length,1);assert.equal(t.client_list[0].interface,'2.4G/Lab');
 for(const bad of [null,{...arp,code:'-4'},{...arp,list:[{...arp.list[0],interface:'usb0'}]},{...arp,list:[{...arp.list[0],ipaddr:'999.1.1.2'}]}, {...arp,list:[arp.list[0],arp.list[0]]}]){
  responses.get_arp=bad;await t.get_arp();assert.equal(t.arp_list.length,0);assert(t.arp_status.includes('unavailable'));
 }
 for(const bad of [null,{...wifi,revision:[rev],list:[]},{...wifi,list:[{...wifi.list[0],wifi_type_ssid:"2.4G/"}]},{...wifi,device_table:'0'},{...wifi,list:[{...wifi.list[0],revision:'bad'}]},{...wifi,list:[{...wifi.list[0],runtime_verified:'true'}]}]){
  responses.get_wifi_client=bad;await t.get_wifi_client();assert.equal(t.client_list.length,0);assert.equal(t.client_show,'0');
 }
 responses={get_arp:{...arp,list:[]},get_wifi_client:{...wifi,list:[]}};
 await t.get_arp();await t.get_wifi_client();assert(t.arp_status.includes('No LAN'));assert(t.client_status.includes('No Wi-Fi'));
 const read=t.$req.get;
 t.$req.get=async()=>{throw Error('timeout')};
 await Promise.all([t.get_arp(),t.get_wifi_client()]);
 assert(t.arp_status.includes('unavailable'));assert(t.client_status.includes('unavailable'));
 t.$req.get=read;responses={get_arp:arp,get_wifi_client:wifi};
 await Promise.all([t.get_arp(),t.get_wifi_client()]);
 assert.equal(t.arp_list.length,1);assert.equal(t.client_list.length,1);
 // A poll started before the write must not repopulate the table. Re-entry
 // during a write cannot submit twice or show a late error in the new view.
 const row=t.client_list[0],errors=[],posts=[];
 t.$message={error:m=>errors.push(m)};
 let rejectPost,finishPoll;
 t.$req.post=(url,body,options)=>{
  posts.push({url,body,options});return new Promise((_,reject)=>{rejectPost=reject});
 };
 confirmed=false;await t.operate(row);assert.equal(posts.length,0);confirmed=true;
 await t.operate({...row});assert.equal(posts.length,0);
 t.$req.get=()=>new Promise(done=>{finishPoll=done});
 const stale=t.get_wifi_client();await Promise.resolve();
 const write=t.operate(row);await t.operate(row);
 assert.equal(posts.length,1);assert.equal(posts[0].url,'/cgi-bin/webapi?op=set_wifi_client');
 assert.equal(posts[0].options.timeout,8000);assert.equal(posts[0].body.revision,rev);
 assert.equal(posts[0].body.confirmation,'BLOCK_CLIENT');assert.equal(posts[0].body.operation,'REJECT');
 finishPoll(wifi);await stale;assert.equal(t.client_list.length,0);
 t.stopInventory();t.$req.get=read;t.startInventory();await t.get_arp();
 await t.get_wifi_client();assert.equal(t.client_list.length,0);
 rejectPost(Error('timeout'));await write;assert.equal(errors.length,0);assert.equal(t.client_list.length,1);
 t.$req.post=async()=>({code:'-4'});await t.operate(t.client_list[0]);
 assert.equal(errors.length,1);assert.equal(t.client_list.length,1);
 responses.get_arp={...arp,list:[]};
 t.$req.get=()=>new Promise(r=>resolve=r);const p=t.get_arp();await Promise.resolve();assert.equal(t.get_arp(),p);
 t.stopInventory();resolve(arp);await p;assert.equal(t.arp_list.length,0);assert(t.arp_status.includes('not checked'));assert.equal(cleared,2);
 t.$req.get=async url=>responses[url.split('op=')[1]];
 t.startInventory();await Promise.all([t.get_wifi_client(),t.get_arp()]);
 assert.equal(timers,3);assert(t.arp_status.includes('No LAN'));t.stopInventory();
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
