"""Exact staged CGI with native JSON and synthetic procd; no live service or writes."""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")
@unittest.skipUnless(STAGE and PROOF and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class OpenVPNObservationExact(unittest.TestCase):
 def test_authenticated_native_process_observation(self):
  pkg=Path(STAGE)
  self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)
   def cmd(n,s):
    p=d/n;p.write_text(s);p.chmod(0o700)
   jshn=str(PREFIX/"share/libubox/jshn.sh")
   adapter=d/"adapter"
   adapter.write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
   cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
   gateway=d/"gateway"
   gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
   cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:5]==["-t","3","call","service","list"]:
 assert json.loads(a[5])=={"name":"openvpn"}
 print(os.environ["SERVICE"])
else:sys.exit(97)
''')
   cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 assert sys.argv[1:]==["-e","@.access"]
 value=json.load(sys.stdin)["access"]
 assert isinstance(value,bool)
 print(str(value).lower())
except (ValueError,KeyError,AssertionError,TypeError):sys.exit(1)
''')
   cmd("uci",'#!/bin/sh\nexit 99\n')
   env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),
     HTTPS="on",REQUEST_METHOD="GET",HTTP_X_OEM_SESSION="a"*32,SERVICE="{}")
   def call(**kw):
    p=subprocess.run(["busybox","ash",str(gateway)],env=env|{"QUERY_STRING":"op=get_openvpn_status"}|kw,capture_output=True,text=True,timeout=8)
    self.assertEqual(p.returncode,0,p.stderr)
    header,body=p.stdout.split("\n\n",1)
    self.assertIn("Cache-Control: no-store",header)
    self.assertNotIn("FIXTURE_PRIVATE",body)
    return json.loads(body)
   for inv,flag in (({},"0"),({"openvpn":{"instances":{"lab":{"running":True,"command":["FIXTURE_PRIVATE"]}}}},"1"),({"openvpn":{"instances":{"lab":{"running":False}}}},"0")):
    v=call(SERVICE=json.dumps(inv));self.assertEqual(v.get("code"),"1",v);self.assertEqual((v["openvpn_status"],v["tunnel_verified"]),(flag,"false"))
   for inv in ({"openvpn":3},{"openvpn":{"instances":[]}},{"openvpn":{"instances":{"lab":{"running":"1"}}}},{"openvpn":{"instances":{"lab":{}}}}):
    self.assertEqual(call(SERVICE=json.dumps(inv))["code"],"-4")
   for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op=get_openvpn_status&op=get_openvpn_status"}):
    x=call(**kw);self.assertIn(x["code"],("-1","-4"));self.assertNotIn("openvpn_status",x)
   print("EXACT_OPENVPN_PROCESS=PASS; NATIVE_JSON=PASS; TUNNEL_VERIFIED=NO; NO_LIVE_ROUTER=YES")
 def test_actual_staged_openvpn_view(self):
  pkg=Path(STAGE)
  self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
  path=pkg/"files/www/assets/js/chunk-2d225296.9ea3b9f6.js"
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('var i=(function(kind)'),b=s.indexOf(',s=i.render,a=[]',a);
assert(a>=0&&b>a);const c=vm.runInNewContext(s.slice(a+6,b));
let calls=[];let processStatus={code:'1',openvpn_status:'1',tunnel_verified:'false'};
const v={...c.data(),...c.methods,$req:{get:async op=>{calls.push(op);return op.endsWith('get_openvpn_status')?processStatus:{code:'1',state:'disabled'};},post(){throw Error('write forbidden')}}};
(async()=>{
 const q=v.refresh();v.refresh();await q;assert.equal(calls.length,2);
 assert.equal(v.state,'disabled');assert.equal(v.process,'running');
 const output=JSON.stringify(c.render.call(v,(...a)=>a));assert(output.includes('tunnel tidak terverifikasi'));
 processStatus={code:'1',openvpn_status:'1',tunnel_verified:'true'};await v.refresh();assert.equal(v.process,'unknown');
 processStatus={code:'1',openvpn_status:'0',tunnel_verified:'false'};await v.refresh();assert.equal(v.process,'not running');
 v.$req.get=async()=>{throw Error('offline')};await v.refresh();assert.equal(v.process,'unknown');assert.equal(v.state,'unknown');
 console.log('EXACT_OPENVPN_VIEW=PASS; NO_TUNNEL_CLAIM=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  p=subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(path)],capture_output=True,text=True,timeout=12)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertIn("NO_TUNNEL_CLAIM=PASS",p.stdout);print(p.stdout.strip())
