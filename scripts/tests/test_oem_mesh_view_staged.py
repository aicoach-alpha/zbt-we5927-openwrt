"""Exercise the exact staged mesh module export, not a vendor demo graph."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class MeshView(unittest.TestCase):
 def test_native_mesh_export_and_fail_closed(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-35f2fde8.10293474.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),ctx={window:{}};
vm.runInNewContext(s,ctx);
const entry=ctx.window.webpackJsonp[0][1].bae9,exp={};
const n=()=>{throw Error('legacy graph dependency must not be loaded')};n.r=()=>{};
entry({},exp,n);
const m=exp.default;
assert(m&&m.name==='wifison'&&m.methods.refresh);
assert(!entry.toString().includes('n.debug&&'));assert(!entry.toString().includes('kcart.alipay.com'));
assert(!entry.toString().includes('setInterval'));assert(!entry.toString().includes('mesh_botton'));
let response,calls=0,resolve;
const t={...m.data(),$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_mesh_topology');calls++;return response}}};
const get=m.methods.refresh.bind(t);
const row={interface:'mesh0',type:'mesh_point',observed_station_count:'0',peer_connectivity_verified:'false'};
const good={code:'1',data:[row],interface_count:1,state:'mesh_interface_observed',configuration_supported:'0',topology_verified:'false'};
(async()=>{
 response=good;await get();assert.equal(t.rows[0].count,'0');assert(t.loaded);
 response={...good,data:[{...row,observed_station_count:''}]};await get();assert.equal(t.rows[0].count,'Unknown');
 response={...good,data:[],interface_count:0,state:'no_mesh_interface'};await get();assert.equal(t.rows.length,0);assert(t.loaded);
 for(const r of [null,{...good,code:'-4'},{...good,topology_verified:'true'},{...good,interface_count:2},{...good,data:[{...row,peer_connectivity_verified:'true'}]},{...good,data:[{...row,observed_station_count:'-1'}]},{...good,data:[row,row],interface_count:2}]){
  response=r;await get();assert.equal(t.rows.length,0);assert(!t.loaded);assert(t.error);
 }
 t.$req.get=()=>{calls++;return new Promise(r=>resolve=r)};
 const count=calls,pending=get();await Promise.resolve();await get();assert.equal(calls,count+1);
 m.beforeDestroy.call(t);resolve(good);await pending;assert.equal(t.rows.length,0);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
