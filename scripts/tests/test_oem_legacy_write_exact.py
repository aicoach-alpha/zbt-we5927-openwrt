"""Exact staged gateway + real native addon provider and isolated host UCI.
Only next-boot disable; no live interfaces, credentials edits or router writes.
"""
import hashlib,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
R=ROOT/"rebuild/veci-v2/packages/veci-v2-runtime"
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")
HOST=os.environ.get("VECI_HOST_UCI")
@unittest.skipUnless(STAGE and PROOF and HOST and (PREFIX/"bin/jshn").is_file(),"exact stage and native tools required")
class LegacyWriteExact(unittest.TestCase):
    def setUp(self):
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);d=Path(t.name);self.d=d
        self.cfg=d/"config";self.cfg.mkdir();self.delta=d/"delta";self.delta.mkdir()
        self.network=self.cfg/"network"
        self.network.write_text("""config interface 'vpn1'
 option proto 'pptp'
 option auto '1'
 option password 'PRIVATE_FIXTURE_ONLY'
config interface 'vpn2'
 option proto 'l2tp'
 option auto '1'
config interface 'vpn3'
 option proto 'n2n'
 option auto '1'
config interface 'wan'
 option proto 'pptp'
 option auto '1'
config interface 'lan'
 option proto 'static'
""")
        (d/"board").write_text("zbtlink,zbt-we5927\n")
        jshn=str(PREFIX/"share/libubox/jshn.sh")
        def cmd(n,s):
            p=d/n;p.write_text(s);p.chmod(0o700)
        (d/"provider").write_text((R/"veci2-addon").read_text().replace("/tmp/sysinfo/board_name",str(d/"board")).replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/veci2-addon-profiles",str(d/"profiles")))
        (d/"profiles").write_text((R/"veci2-addon-profiles").read_text().replace("/etc/config/network",str(self.network)).replace("/var/lock/veci2-ipv6.lock",str(d/"lock")))
        (d/"adapter").write_text((pkg/"files/usr/libexec/oem-updated/write-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
        cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(d/"adapter")+'" "$@"\n')
        self.gateway=d/"gateway"
        self.gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/write-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"never-read")))
        cmd("uci",'''#!/usr/bin/env python3
import os,sys,subprocess
a=sys.argv[1:]
assert not any(x in ("-c","-C","-P") for x in a)
base=[os.environ["HOST_UCI"],"-c",os.environ["CFG"],"-t",os.environ["DELTA"]]
p=subprocess.run(base+a,timeout=5)
if p.returncode==0 and "commit" in a and os.getenv("FAIL_COMMIT")=="1":sys.exit(1)
sys.exit(p.returncode)
''')
        cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin)[sys.argv[2][2:]]
 if v is None or isinstance(v,(dict,list)):sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (KeyError,ValueError,TypeError):sys.exit(1)
''')
        cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys,subprocess
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);pair=(q["object"],q["function"])
 assert pair in (("oem.updated","read"),("oem.updated","write"),("veci.v2.addon","disableLegacyTunnel"))
 denied=os.getenv("DENY") in (pair[1],"all")
 print(json.dumps({"access":not denied}))
elif a[:5]==["-t","20","call","veci.v2.addon","disableLegacyTunnel"]:
 with open(os.environ["CALLS"],"a") as f:f.write(a[5]+"\\n")
 p=subprocess.run(["busybox","ash",os.environ["PROVIDER"],"call","disableLegacyTunnel"],input=a[5],text=True,capture_output=True,timeout=10)
 sys.stdout.write(p.stdout);sys.stderr.write(p.stderr);sys.exit(p.returncode)
else:sys.exit(97)
''')
        self.env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),HOST_UCI=HOST,CFG=str(self.cfg),DELTA=str(self.delta),PROVIDER=str(d/"provider"),CALLS=str(d/"calls"),HTTPS="on",REQUEST_METHOD="POST",HTTP_X_OEM_SESSION="a"*32,CONTENT_TYPE="application/json")
    def revision(self):return hashlib.sha256(self.network.read_bytes()).hexdigest()
    def call(self,op,body=None,**kw):
        if body is None:body={}
        raw=json.dumps(body,separators=(",",":"))
        p=subprocess.run(["busybox","ash",str(self.gateway)],input=raw,env=self.env|{"QUERY_STRING":"op="+op,"CONTENT_LENGTH":str(len(raw.encode()))}|kw,capture_output=True,text=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        header,data=p.stdout.split("\n\n",1);self.assertIn("Cache-Control: no-store",header);self.assertNotIn("PRIVATE_FIXTURE_ONLY",data)
        return json.loads(data)
    def body(self,name):
        return dict(name=name,revision=self.revision(),enabled="0",confirmation="DISABLE_LEGACY_TUNNEL_NEXT_BOOT")
    def inventory(self):
        p=subprocess.run(["busybox","ash",str(self.d/"provider"),"call","legacyTunnelStatus"],input="{}",env=self.env,text=True,capture_output=True,timeout=10)
        self.assertEqual(p.returncode,0,p.stderr);self.assertNotIn("PRIVATE_FIXTURE_ONLY",p.stdout)
        return json.loads(p.stdout)
    def config(self):
        p=subprocess.run([HOST,"-c",str(self.cfg),"-t",str(self.delta),"-q","show","network"],env=self.env,text=True,capture_output=True,timeout=6,check=True)
        return dict(line.split("=",1) for line in p.stdout.splitlines())
    def test_three_next_boot_disables_and_preserve_other_configuration(self):
        expected=self.config()
        for name,proto in (("vpn1","pptp"),("vpn2","l2tp"),("vpn3","n2n")):
            b=self.body(name);v=self.call("set_"+proto,b)
            self.assertEqual((v["code"],v["apply_state"]),("1","pending_manual_activation"),v)
            expected["network."+name+".auto"]="'0'"
            self.assertEqual(self.config(),expected)
            inventory=self.inventory();self.assertIs(inventory["activation_supported"],False);self.assertIs(inventory["tunnel_verified"],False)
            self.assertEqual(next(x["auto"] for x in inventory["profiles"] if x["name"]==name),"0")
            self.assertNotIn("wan",[x["name"] for x in inventory["profiles"]])
            before=self.network.read_bytes()
            self.assertEqual(self.call("set_"+proto,self.body(name))["code"],"1")
            self.assertEqual(self.network.read_bytes(),before)
        print("EXACT_LEGACY_DISABLE=3/3; NATIVE_UCI=PASS; CREDENTIALS_AND_WAN_UNCHANGED=PASS; LIVE_TUNNEL_NOT_VERIFIED")
    def test_denials_stale_revision_and_rollback(self):
        before=self.network.read_bytes();b=self.body("vpn1")
        for body,kw in ((b,{"HTTPS":"off"}),(b,{"REQUEST_METHOD":"GET"}),(b,{"HTTP_X_OEM_SESSION":""}),(b,{"DENY":"read"}),(b,{"DENY":"write"}),(b,{"DENY":"disableLegacyTunnel"}),(b,{"QUERY_STRING":"op=set_pptp&op=set_pptp"}),(b,{"CONTENT_LENGTH":"2049"}),(b|{"enabled":"1"},{}),(b|{"confirmation":"ENABLE"},{}),(b|{"password":"new"},{}),(b|{"name":"wan"},{}),(b|{"name":"vpn2"},{}),(b|{"revision":"0"*64},{}),(b,{"FAIL_COMMIT":"1"})):
            v=self.call("set_pptp",body,**kw);self.assertIn(v["code"],("-1","-4"),v);self.assertEqual(self.network.read_bytes(),before)
        print("EXACT_LEGACY_WRITE_DENIALS=PASS; ROLLBACK_BYTES_IDENTICAL=PASS; NO_LIVE_ROUTER=YES")
