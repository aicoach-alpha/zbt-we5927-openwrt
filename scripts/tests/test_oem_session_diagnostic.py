"""Offline OEM gateway/session fixtures. All ubus effects are mocked."""
import json, os, subprocess, tempfile, unittest, sys, fcntl
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
sys.path.insert(0,str(BASE))
from stage_variant import REPLACEMENTS
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX","/missing"))
class LoginTransport(unittest.TestCase):
    def test_native_login_transport_accepts_only_valid_nonanonymous_session(self):
        replacement=next(new for old,new in REPLACEMENTS if 'op=login' in old)
        js=replacement+"""
const assert=require('assert');
let token='a'.repeat(32), status=0, ok=true, seen;
global.fetch=async (url,opts)=>{seen={url,opts};return {ok,json:async()=>({result:[status,{ubus_rpc_session:token}]})}};
(async()=>{
 global.location={protocol:'http:'};await assert.rejects(()=>i({username:'fixture',password:'fixture-secret'}));assert.equal(seen,undefined);
 global.location.protocol='https:';let r=await i({username:'fixture',password:'fixture-secret'});
 assert.equal(r.access_token,'a'.repeat(32));
 assert.equal(seen.url,'/ubus');assert.equal(seen.opts.method,'POST');
 assert.equal(seen.opts.cache,'no-store');assert.equal(seen.opts.redirect,'error');assert.equal(seen.opts.mode,'same-origin');assert.equal(seen.opts.credentials,'omit');
 assert.equal(JSON.parse(seen.opts.body).params[2],'login');
 assert(!seen.url.includes('fixture-secret'));
 for (const bad of ['0'.repeat(32),'bad','A'.repeat(32)]) {
  token=bad;await assert.rejects(()=>i({username:'fixture',password:'fixture-secret'}));
 }
 token='a'.repeat(32);status=1;await assert.rejects(()=>i({}));
 status=0;ok=false;await assert.rejects(()=>i({}));
})().catch(e=>{console.error(e);process.exit(1)});
"""
        subprocess.run(["node","-e",js],check=True,capture_output=True,timeout=8)
@unittest.skipUnless((PREFIX/"bin/jshn").is_file(),"native libubox required")
class GatewaySessionDiagnostic(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
        self.lock=self.d/"lock";self.log=self.d/"calls"
        code=(BASE/"backend/webapi").read_text().replace("/usr/share/libubox/jshn.sh",str(PREFIX/"share/libubox/jshn.sh")).replace("/var/lock/oem-internet-check.lock",str(self.lock))
        self.gateway=self.d/"gateway";self.gateway.write_text(code)
        self.command("ubus",'''#!/usr/bin/env python3
import os,sys,json
a=sys.argv[1:]
with open(os.environ["CALL_LOG"],"a") as f:f.write(json.dumps(a)+"\\n")
if a[:4]==["-t","3","call","session"] and a[4]=="access":
 x=json.loads(a[5]); print(json.dumps({"access":os.environ["READ"]=="true" if x["object"]=="oem.updated" else os.environ["NATIVE_ALLOW"]=="true"}))
elif a[:5]==["-t","3","call","session","destroy"]:
 sys.exit(int(os.environ["DESTROY_RC"]))
elif a==["-t","17","call","veci.v2","internetCheck","{}"]:
 print(os.environ["NATIVE_RESULT"])
else:sys.exit(99)
''')
        self.command("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin)[sys.argv[2][2:]]
 print(str(v).lower() if isinstance(v,bool) else v)
except (ValueError,KeyError,IndexError,TypeError):sys.exit(1)
''')
        self.good=dict(verified=True,source="usb0_https",https_code=200,dns_verified=True,public_https_verified=True,reason="verified_public_https_and_dns")
    def command(self,name,code):
        p=self.d/name;p.write_text(code);p.chmod(0o700)
    def call(self,op,method="GET",**kw):
        env=dict(os.environ,PATH=str(self.d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],HTTPS="on",REQUEST_METHOD=method,QUERY_STRING="op="+op,HTTP_X_OEM_SESSION="a"*32,CALL_LOG=str(self.log),READ="true",NATIVE_ALLOW="true",DESTROY_RC="0",NATIVE_RESULT=json.dumps(self.good))
        env.update(kw)
        self.log.unlink(missing_ok=True)
        p=subprocess.run(["busybox","ash",str(self.gateway)],env=env,text=True,capture_output=True,timeout=6)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn("Cache-Control: no-store",p.stdout)
        return json.loads(p.stdout.split("\n\n",1)[1])
    def calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
    def test_session_keepalive_and_logout_boundaries(self):
        self.assertEqual(self.call("long_link")["code"],"1")
        self.assertEqual(len(self.calls()),1)
        for kwargs in (dict(HTTP_X_OEM_SESSION="0"*32),dict(READ="false"),dict(HTTPS="off"),dict(QUERY_STRING="op=logout&password=fixture")):
            self.assertNotEqual(self.call("logout","POST",**kwargs)["code"],"1")
            self.assertFalse(any("destroy" in x for x in self.calls()))
        self.assertNotEqual(self.call("logout")["code"],"1")
        self.assertFalse(any("destroy" in x for x in self.calls()))
        self.assertEqual(self.call("logout","POST")["code"],"1")
        a=self.calls()[-1];self.assertEqual(a[:5],["-t","3","call","session","destroy"])
        self.assertEqual(json.loads(a[5]),{"ubus_rpc_session":"a"*32})
        self.assertNotEqual(self.call("logout","POST",DESTROY_RC="1")["code"],"1")
    def test_fixed_diagnostic_positive_negative_and_acl(self):
        r=self.call("test_wget");self.assertEqual(r["code"],"1");self.assertTrue(r["verified"]);self.assertFalse(r["arbitrary_url_supported"])
        for patch in (dict(dns_verified=False),dict(public_https_verified=False),dict(https_code=302),dict(source="other"),dict(reason="lte_interface_unavailable")):
            self.assertNotEqual(self.call("test_wget",NATIVE_RESULT=json.dumps(self.good|patch))["code"],"1")
        for key in ("dns_verified","public_https_verified"):
            d=dict(self.good);d.pop(key);self.assertNotEqual(self.call("test_wget",NATIVE_RESULT=json.dumps(d))["code"],"1")
        r=self.call("test_wget",NATIVE_RESULT=json.dumps(dict(verified=False,source="usb0_https",reason="lte_interface_unavailable")))
        self.assertEqual(r["code"],"1");self.assertFalse(r["verified"])
        for kw in (dict(NATIVE_ALLOW="false"),dict(QUERY_STRING="op=test_wget&host=example.test"),dict(READ="false")):
            self.assertNotEqual(self.call("test_wget",**kw)["code"],"1")
            self.assertFalse(any("internetCheck" in a for a in self.calls()))
        with self.lock.open("w") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            self.assertEqual(self.call("test_wget")["reason"],"internet diagnostic busy")
            self.assertFalse(any("internetCheck" in a for a in self.calls()))
