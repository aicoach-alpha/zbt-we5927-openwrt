"""Exercise the actual staged vendor log view with offline fixtures."""
import os, subprocess, unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact stage required")
class SystemLogStage(unittest.TestCase):
    def test_empty_malformed_and_concurrent_logs(self):
        p=Path(os.environ["VECI_TEST_OEM_STAGED"])/"files/www/assets/js/chunk-2d0b2c80.76530190.js"
        js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const text=fs.readFileSync(process.argv[1],'utf8');
const a=text.indexOf('get_log:function()'),b=text.indexOf('},created:function()',a);
assert(a>=0&&b>a);
const c=vm.runInNewContext('({'+text.slice(a,b)+'})',{console:{log:()=>{}}});
let response,calls=0;
const t={list:[], $req:{get:async url=>{calls++;assert.equal(url,'/cgi-bin/webapi?op=get_log_list');return response;}}};
const run=async r=>{response=r;await c.get_log.call(t);await new Promise(resolve=>setImmediate(resolve));};
(async()=>{
 await run({code:'1',data:'Nov 30 08:00:00 system: "connected usb0"'});
 assert.deepEqual(JSON.parse(JSON.stringify(t.list)),[{date:'Nov 30 08:00:00',type:'sys',content:'connected usb0'}]);
 await run({code:'1',data:''});assert.equal(t.list.length,0);
 await run({code:'1',data:'malformed\nDec  9 16:00:01 system: "ready"\nno quote'});
 assert.equal(t.list.length,1);assert.equal(t.list[0].content,'ready');
 await run({code:'-4',data:'stale'});assert.equal(t.list.length,0);
 await run({code:'1',data:null});assert.equal(t.list.length,0);
 let resolve; t.$req.get=()=>{calls++;return new Promise(r=>{resolve=r})};
 const n=calls,p=c.get_log.call(t);await c.get_log.call(t);assert.equal(calls,n+1);
 t._oemLogClosed=true;resolve({code:'1',data:'Dec  9 16:00:01 system: "late"'});await p;assert.equal(t.list.length,0);
 assert(text.includes('this._oemLogClosed=true;clearInterval(this.timer)'));
})().catch(e=>{console.error(e);process.exit(1)});
"""
        subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(p)],check=True,timeout=10)
