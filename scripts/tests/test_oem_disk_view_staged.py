"""Read-only disk inventory from actual staged component."""
import os,subprocess,unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class DiskView(unittest.TestCase):
 def test_exact_disk_read_validation(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-054410f4.4ba087eb.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('var c=({',s.indexOf('ceea:function')),b=s.indexOf(',s=c.render,d=[]',a);
assert(a>=0&&b>a,'native read-only component missing');
const m=vm.runInNewContext(s.slice(a+6,b));
let response,calls=0,resolve;
const t={...m.data(),$req:{get:async url=>{assert.equal(url,'/cgi-bin/webapi?op=get_disk');calls++;return response}}};
const get=m.methods.get_disk.bind(t);
const row={disk_mounted:'/overlay',disk_type:'jffs2',disk_size:'1000 KiB',disk_used:'300 KiB',disk_available:'700 KiB',disk_use_percent:'30%'};
const good={code:'1',data:[row,{...row,disk_mounted:'/tmp',disk_type:'tmpfs'}]};
(async()=>{
 response=good;await get();assert.equal(t.rows.length,2);assert.equal(t.error,'');
 for(const r of [null,{code:'-4',data:good.data},{code:'1',data:null},{code:'1',data:[row,row]},{code:'1',data:[row,{...row,disk_mounted:'/tmp',disk_use_percent:'101%'}]},{code:'1',data:[row,{...row,disk_mounted:'/tmp',disk_used:'1001 KiB'}]}]){
   response=r;await get();assert.equal(t.rows.length,0);assert(t.error);
 }
 t.$req.get=()=>{calls++;return new Promise(r=>resolve=r)};
 const n=calls,pending=get();await Promise.resolve();await get();assert.equal(calls,n+1);
 m.beforeDestroy.call(t);resolve(good);await pending;assert.equal(t.rows.length,0);
 assert(!s.includes('op=set_disk'));assert(!s.includes('op=unmount'));
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
