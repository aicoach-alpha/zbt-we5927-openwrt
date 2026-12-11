"""Policy inventory view; mocked transport and no firewall or router actions."""
import os
import subprocess
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

class PolicyInventoryView(unittest.TestCase):
    def test_all_five_read_contracts_and_lifecycle(self):
        js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const factories=process.argv.slice(1).map(p=>vm.runInNewContext(fs.readFileSync(p,'utf8')));
const rev='a'.repeat(64),base={code:'1',revision:rev,management_scope:'per_rule',runtime_verified:'false',rule_count:1,enabled_count:1};
const row={slot:'1',src_mac:'02:00:00:00:00:01',enabled:'1'};
const fixtures={
 mac:{ops:['get_mac_blacklist'],anchor:'mac-refresh',value:{code:'1',revision:rev,scope:'lan_to_wan',mac_blacklist:[row.src_mac]},bad:[{scope:'lan_to_lan'},{mac_blacklist:[row.src_mac,row.src_mac]},{mac_blacklist:['01:00:00:00:00:01']}]},
 acl:{ops:['get_acl_rule','get_acl_status'],anchor:'acl-refresh',value:{...base,global_acl_switch_supported:'0',acl_enabled:'1',data:[{...row,src:'lan',dest:'wan',target:'REJECT',data_flow:'forward',editable:'1'}]},bad:[{global_acl_switch_supported:'1'},{enabled_count:0},{data:[{...row,src:'wan'}]}]},
 parent:{ops:['get_parents_ctrl_rule','get_parents_ctrl_status'],anchor:'parent-refresh',value:{...base,timezone:'UTC',parents_ctrl_enabled:'1',data:[{...row,start_time:'08:00:00',stop_time:'09:00:00',weekdays:'Monday Friday'}]},bad:[{timezone:'local'},{enabled_count:0},{data:[{...row,start_time:'09:00:00',stop_time:'08:00:00',weekdays:'Monday'}]}]}
};
(async()=>{
 for(const [kind,f] of Object.entries(fixtures)){
  const c=factories.length===1?factories[0](kind):factories[Object.keys(fixtures).indexOf(kind)];let calls=[],reply=f.value;
  const t={...c.data(),...c.methods,$req:{get:async url=>{calls.push(url.split('op=')[1]);return reply},post(){throw Error('unexpected write')}}};
  await t.openInventory();assert.deepEqual(calls,f.ops);assert.equal(t.rows.length,1);assert(t.message.includes('not verified'));
  const tree=JSON.stringify(c.render.call(t,(...args)=>args));assert(tree.includes('/oem-tools/#'+f.anchor));
  for(const bad of [{code:'-4'},{revision:'bad'},...f.bad]){
   reply={...f.value,...bad};await t.refreshInventory();assert.equal(t.rows.length,0);assert(t.message.includes('unavailable'));
  }
  if(kind!=='mac'){
   t.$req.get=async url=>({...f.value,revision:url.endsWith(f.ops[0])?rev:'b'.repeat(64)});
   await t.refreshInventory();assert.equal(t.rows.length,0);assert(t.message.includes('unavailable'));
  }
  let resolves=[];t.$req.get=()=>new Promise(r=>resolves.push(r));
  const pending=t.refreshInventory();await Promise.resolve();assert.equal(t.refreshInventory(),pending);
  t.closeInventory();resolves.forEach(r=>r(f.value));await pending;
  assert.equal(t.rows.length,0);assert.equal(t.message,'Not checked');assert(!t.busy);
 }
})().catch(e=>{console.error(e);process.exit(1)});
"""
        paths=[ROOT/"rebuild/oem-updated/frontend/policy-inventory-view.js"]
        subprocess.run(["node","--unhandled-rejections=strict","-e",js,*map(str,paths)],check=True,timeout=10)
        if os.getenv("VECI_TEST_OEM_STAGED"):
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                paths=[]
                factory=(ROOT/"rebuild/oem-updated/frontend/policy-inventory-view.js").read_text().strip().replace("/webapi?","/cgi-bin/webapi?")
                for kind,name,anchor in (
                    ("mac","chunk-11ebab60.63b29ac3.js","mac-refresh"),
                    ("acl","chunk-d5178aea.a4005ff5.js","acl-refresh"),
                    ("parent","chunk-3f852184.f3bb6d12.js","parent-refresh"),
                ):
                    src=(Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js"/name).read_text()
                    component=factory+'("'+kind+'")'
                    self.assertEqual(src.count(component),1)
                    target=Path(tmp)/(kind+".js")
                    target.write_text(component)
                    paths.append(target)
                subprocess.run(["node","--unhandled-rejections=strict","-e",js,*map(str,paths)],check=True,timeout=10)
