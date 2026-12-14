"""Exact staged read-only CGI/adapter contract; real host jshn, synthetic providers."""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import PROOF,matches_package
ROOT=Path(__file__).resolve().parents[2]
PREFIX=os.getenv("VECI_LIBUBOX_PREFIX","")
@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED") and Path(PREFIX,"bin/jshn").is_file(),"exact stage and native libubox required")
class ClientInventoryExact(unittest.TestCase):
    def test_native_serialization_and_authenticated_read_boundary(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        self.assertTrue(matches_package(pkg,json.loads((ROOT/PROOF).read_text())))
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            arp=d/"arp"
            arp.write_text("IP address HW type Flags HW address Mask Device\n192.168.1.2 0x1 0x2 02:00:00:00:00:01 * br-lan\n192.168.1.9 0x1 0x0 00:00:00:00:00:00 * br-lan\n192.168.7.1 0x1 0x2 02:00:00:00:00:03 * usb0\n")
            jshn=str(Path(PREFIX,"share/libubox/jshn.sh"))
            adapter=d/"adapter"
            adapter.write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/proc/net/arp",str(arp)))
            # OpenWrt /bin/sh is BusyBox ash; Ubuntu /bin/sh is dash.
            # Do not exercise the staged adapter under a different shell.
            wrapper=d/"adapter-wrapper"
            wrapper.write_text('#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
            wrapper.chmod(0o700)
            gateway=d/"gateway"
            gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(wrapper)).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
            def cmd(n,body):
                p=d/n;p.write_text(body);p.chmod(0o700)
            cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]); assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:5]==["-t","3","call","veci.v2.wifi","info"]:
 print(os.environ["WIFI"])
elif a[:5]==["-t","3","call","veci.v2.firewall","status"]:
 print(os.environ["FW"])
else:sys.exit(97)
''')
            cmd("uci",'''#!/bin/sh
[ "$*" = "-q get wireless.default_radio0.ssid" ] && echo Lab
''')
            cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin);key=sys.argv[2].removeprefix("@.")
 if key.endswith("[*]"):
  for item in v[key[:-3]]:print(item)
 else:
  value=v[key];print(str(value).lower() if isinstance(value,bool) else value)
except (KeyError,TypeError,ValueError,IndexError):sys.exit(1)
''')
            env=dict(os.environ,PATH=str(d)+":"+str(Path(PREFIX,"bin"))+":"+os.environ["PATH"],
                     LD_LIBRARY_PATH=str(Path(PREFIX,"lib")),HTTPS="on",REQUEST_METHOD="GET",
                     HTTP_X_OEM_SESSION="a"*32,WIFI=json.dumps({"ok":True,"clients":["02:00:00:00:00:01","02:00:00:00:00:01","02:00:00:00:00:02"]}),
                     FW=json.dumps({"ok":True,"revision":"b"*64,"blocked_macs":["02:00:00:00:00:01"]}))
            def call(op,**kw):
                p=subprocess.run(["busybox","ash",str(gateway)],env=env|{"QUERY_STRING":"op="+op}|kw,capture_output=True,text=True,timeout=8)
                self.assertEqual(p.returncode,0,p.stderr)
                header,body=p.stdout.split("\n\n",1)
                self.assertIn("Cache-Control: no-store",header)
                return json.loads(body)
            direct=subprocess.run(["busybox","ash",str(adapter),"get_arp"],env=env,capture_output=True,text=True,timeout=8)
            self.assertEqual(direct.returncode,0,(direct.stdout,direct.stderr))
            rows=call("get_arp")
            self.assertEqual(rows["code"],"1",rows)
            self.assertEqual(rows,json.loads(direct.stdout))
            self.assertEqual(rows["list"],[{"ipaddr":"192.168.1.2","macaddr":"02:00:00:00:00:01","interface":"br-lan"}])
            clients=call("get_wifi_client")
            self.assertEqual(clients["code"],"1",clients)
            self.assertEqual(clients["policy_scope"],"owned_mac_blacklist_only")
            self.assertEqual(clients["revision"],"b"*64)
            self.assertEqual([x["operation"] for x in clients["list"]],["REJECT","ACCEPT"])
            self.assertEqual([x["ipaddr"] for x in clients["list"]],["192.168.1.2",""])
            self.assertTrue(all(x["runtime_verified"]=="false" and x["operation_scope"]=="lan_to_wan" for x in clients["list"]))
            for op in ("get_arp","get_wifi_client"):
                for patch in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                    data=call(op,**patch)
                    self.assertIn(data["code"],("-1","-4"))
                    self.assertNotIn("list",data)
            for bad in ({"ok":False},{"ok":True,"clients":["invalid"]},{"ok":True,"clients":{}}):
                self.assertEqual(call("get_wifi_client",WIFI=json.dumps(bad))["code"],"-4")
            arp.write_text("IP address HW type Flags HW address Mask Device\n")
            self.assertEqual(call("get_arp")["list"],[])
            self.assertEqual(call("get_wifi_client",WIFI=json.dumps({"ok":True,"clients":[]}))["list"],[])
            print("EXACT_CLIENT_READ_CGI=PASS; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES; BROWSER_UAT=NOT_RUN")
