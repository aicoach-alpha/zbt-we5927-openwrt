"""Real staged CGI and native jshn; isolated synthetic Wi-Fi provider only."""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
PROOF=ROOT/"docs/oem-source-acceptance/wifi-regulatory-integration-20261214/candidate-exact-stage.json"
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED") and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class RegulatoryNative(unittest.TestCase):
    def test_exact_gateway_and_regulatory_inventory(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        # The hosted component lane uses its checked-in exact proof. The
        # development planner supplies the freshly captured candidate proof.
        proof=Path(os.environ.get("VECI_TEST_OEM_STAGE_PROOF",str(PROOF)))
        self.assertTrue(matches_package(pkg,json.loads(proof.read_text())))
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            def cmd(n,s):
                p=d/n;p.write_text(s);p.chmod(0o700)
            jshn=str(PREFIX/"share/libubox/jshn.sh")
            adapter=d/"adapter"
            adapter.write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
            wrapper=d/"adapter-wrapper"
            cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
            gateway=d/"gateway"
            gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(wrapper)).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
            cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:5]==["-t","3","call","veci.v2.wifi","info"]:
 print(os.environ["WIFI"])
else:sys.exit(97)
''')
            cmd("uci",'''#!/bin/sh
case "$*" in
 "-q get wireless.radio0.country") printf '%s\\n' "$COUNTRY";;
 "-q get wireless.radio0.channel") printf '%s\\n' "$CHANNEL";;
 *) exit 97;;
esac
''')
            cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin);value=v[sys.argv[2].removeprefix("@.")]
 print(str(value).lower() if isinstance(value,bool) else value)
except (KeyError,TypeError,ValueError,IndexError):sys.exit(1)
''')
            env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],
                LD_LIBRARY_PATH=str(PREFIX/"lib"),HTTPS="on",REQUEST_METHOD="GET",
                HTTP_X_OEM_SESSION="a"*32,COUNTRY="ID",CHANNEL="auto",
                WIFI=json.dumps({"ok":True,"channels":[1,6,11]}))
            op="search_ctcode_and_channals"
            def call(**kw):
                p=subprocess.run(["busybox","ash",str(gateway)],env=env|{"QUERY_STRING":"op="+op}|kw,text=True,capture_output=True,timeout=8)
                self.assertEqual(p.returncode,0,p.stderr)
                header,body=p.stdout.split("\n\n",1)
                self.assertIn("Cache-Control: no-store",header)
                return json.loads(body)
            x=call()
            self.assertEqual(x["code"],"1",x)
            self.assertEqual((x["country"],x["country_list"],x["channel"],x["channel_list"]),("ID",["ID"],"auto",["1","6","11"]))
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                x=call(**kw);self.assertIn(x["code"],("-1","-4"),x);self.assertNotIn("channel_list",x)
            for channels in ([1,1],[36],[0],[1,"6"],[True],None,{"a":1}):
                self.assertEqual(call(WIFI=json.dumps({"ok":True,"channels":channels}))["code"],"-4")
            for kw in ({"COUNTRY":"invalid"},{"CHANNEL":"36"},{"WIFI":'{"ok":false}'}):
                self.assertEqual(call(**kw)["code"],"-4")
            self.assertEqual(call(WIFI='{"ok":true,"channels":[]}')["channel_list"],[])
            print("EXACT_REGULATORY_CGI=PASS; NATIVE_JSON=PASS; NO_ROUTER_WRITE=YES")
