"""Exercise shared LAN/WAN observation only, using local mock transport."""
import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/interface-status-methods.js'
class InterfaceStatusView(unittest.TestCase):
 def test_lan_and_wan_unknown_zero_and_late_replies(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
(async()=>{
 for(const iface of ['lan','wan']){
  const m=vm.runInNewContext('({'+fs.readFileSync(process.argv[1],'utf8').replaceAll('__IFACE__',iface)+'})');
  const field=iface+'_status',read='get_'+iface+'_status';
  let response,resolve,reads=0;
  const v={...m,formatByte:x=>'B'+x,formatDuration:x=>'T'+x,$req:{get:async (url,opts)=>{assert.equal(opts.timeout,8000);assert.equal(url,'/webapi?op=get_'+iface+'_status');reads++;return response;}}};
  const row={link_state:'true',proto:'dhcp',ipaddr:'192.0.2.10',macaddr:'02:00:00:00:00:01',rx:'0',tx:'0',rxall:'123',txall:'456',uptime:'1'};
  response={code:'1',data:row};await v[read]();assert.equal(v[field].ipaddr,row.ipaddr);assert.equal(v.observedStatusValue(v[field].rx),'B0');
  response={code:'1',data:{...row,rx:''}};await v[read]();assert.equal(v.observedStatusValue(v[field].rx),'--');
  response={code:'1',data:{...row,link_state:'unknown'}};await v[read]();assert.equal(v[field].ipaddr,'');assert.equal(v.observedStatusValue(v[field].rx),'--');
  response={code:'1',data:{...row,link_state:'false'}};await v[read]();assert.equal(v[field].ipaddr,'');assert.equal(v[field].rx,'');
  response={code:'1',data:{...row,tx:'1:2'}};await v[read]();assert.equal(v[field].tx,undefined);
  response={code:'-4'};await v[read]();assert.equal(v[field].ipaddr,undefined);
  const before=reads, abandoned=v[read]();
  v.invalidateInterfaceStatus();
  const current=v[read]();await Promise.all([abandoned,current]);
  assert.equal(reads,before+1,'only the current view may dispatch its pending read');
  const transport=v.$req.get;
  v.$req.get=async()=>{throw Error('timeout');};await v[read]();
  assert.equal(v[field].ipaddr,undefined);assert.equal(v._interfaceRead,null);
  v.$req.get=transport;response={code:'1',data:row};await v[read]();assert.equal(v[field].ipaddr,row.ipaddr);
  v.$req.get=()=>new Promise(r=>resolve=r);const p=v[read]();assert.equal(v[read](),p);await Promise.resolve();v.invalidateInterfaceStatus();resolve({code:'1',data:row});await p;assert.equal(v[field].ipaddr,undefined);
 }
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
