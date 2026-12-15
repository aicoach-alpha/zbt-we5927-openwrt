"""Exact staged read CGI: legacy VPN profiles, observed links, kernel capability.
Real BusyBox/libubox, isolated provider data; no physical router or write.
"""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")
OPS=tuple("get_"+p+"_"+s for p in ("pptp","l2tp") for s in ("msg","status","sl_status"))+("get_n2n","get_mptcp_info")
@unittest.skipUnless(STAGE and PROOF and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class LegacyReadExact(unittest.TestCase):
    def setUp(self):
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);d=Path(t.name);self.d=d
        def cmd(n,s):
            p=d/n;p.write_text(s);p.chmod(0o700)
        jshn=str(PREFIX/"share/libubox/jshn.sh")
        adapter=d/"adapter"
        adapter.write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/proc/sys/net/mptcp/enabled",str(d/"mptcp")))
        cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
        self.gateway=d/"gateway"
        self.gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
        cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:3]==["-t","3","call"] and a[3] in ("network.interface.pptp","network.interface.l2tp","network.interface.vpn0") and a[4:]==["status","{}"]:
 print(os.environ["LIVE"])
else:sys.exit(97)
''')
        cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin);q=sys.argv[2]
 if q=='@["ipv4-address"][0].address':value=v["ipv4-address"][0]["address"]
 else:value=v[q.removeprefix("@.")]
 if isinstance(value,(dict,list)):sys.exit(1)
 print(str(value).lower() if isinstance(value,bool) else value)
except (KeyError,TypeError,ValueError,IndexError):sys.exit(1)
''')
        cmd("uci",'''#!/bin/sh
case "$2:$3" in
 show:network)
   [ "${EMPTY:-0}" = 1 ] || printf '%s\\n' "network.vpn0.proto='n2n'" "network.vpn0.key='PRIVATE_FIXTURE_ONLY'"
   exit 0;;
 get:network.vpn0) echo interface;;
 get:network.pptp.proto) echo pptp;;
 get:network.l2tp.proto) echo l2tp;;
 get:*.auto) echo "${AUTO:-0}";;
 get:*.defaultroute) echo "${ROUTE:-1}";;
 get:*.server) echo vpn.example;;
 get:*.port) echo 1234;;
 get:*.key|get:*.username|get:*.password)
  echo forbidden > "$SECRET_PROBE"; echo PRIVATE_FIXTURE_ONLY;;
 *) exit 1;;
esac
''')
        cmd("cat",'''#!/bin/sh
case "$1" in
 /sys/class/net/pptp-pptp/statistics/rx_bytes|/sys/class/net/l2tp-l2tp/statistics/rx_bytes) echo "${RX:-17400}";;
 /sys/class/net/pptp-pptp/statistics/tx_bytes|/sys/class/net/l2tp-l2tp/statistics/tx_bytes) echo 400;;
 /sys/class/net/*) exit 97;;
 *) exec /bin/cat "$@";;
esac
''')
        self.env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),
            HTTPS="on",REQUEST_METHOD="GET",HTTP_X_OEM_SESSION="a"*32,SECRET_PROBE=str(d/"secret-probe"),LIVE="{}")
    def call(self,op,**kw):
        p=subprocess.run(["busybox","ash",str(self.gateway)],env=self.env|{"QUERY_STRING":"op="+op}|kw,capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,0,p.stderr)
        header,body=p.stdout.split("\n\n",1)
        self.assertIn("Cache-Control: no-store",header);self.assertNotIn("PRIVATE_FIXTURE_ONLY",body)
        self.assertFalse((self.d/"secret-probe").exists())
        return json.loads(body)
    def test_pptp_l2tp_profile_and_status(self):
        for proto in ("pptp","l2tp"):
            config=self.call("get_"+proto+"_msg")
            self.assertEqual(config["code"],"1",config)
            self.assertEqual((config["proto"],config["enabled"],config["defaultroute"],config["server"],config["username"],config["password"]),(proto,"0","1","vpn.example","",""))
            for bad in ({"AUTO":"x"},{"ROUTE":"2"}):self.assertEqual(self.call("get_"+proto+"_msg",**bad)["code"],"-4")
            state=dict(up=True,proto=proto,l3_device=proto+"-"+proto,uptime=123,**{"ipv4-address":[{"address":"192.0.2.7"}]})
            for suffix in ("status","sl_status"):
                op="get_"+proto+"_"+suffix
                v=self.call(op,LIVE=json.dumps(state));self.assertEqual(v["code"],"1",v);self.assertEqual(v[proto+"_status"],"1")
                if suffix=="status":
                    self.assertEqual([v[proto+"_"+k] for k in ("ip","uptime","rx","tx")],["192.0.2.7","123","17400","400"])
                    self.assertEqual(self.call(op,LIVE=json.dumps(state|{"l3_device":"br-lan"}))["code"],"-4")
                    self.assertEqual(self.call(op,LIVE=json.dumps(state),RX="bad")["code"],"-4")
                v=self.call(op,LIVE=json.dumps(state|{"up":False}));self.assertEqual(v[proto+"_status"],"0")
                if suffix=="status":self.assertTrue(all(v[proto+"_"+k]=="" for k in ("ip","uptime","rx","tx")))
                self.assertEqual(self.call(op,LIVE=json.dumps(state|{"proto":"dhcp"}))["code"],"-4")
        print("EXACT_LEGACY_TUNNEL_READS=6/6; NO_CREDENTIAL_READ=PASS; STALE_COUNTERS_CLEARED=PASS")
    def test_n2n_inventory_and_mptcp_capability(self):
        v=self.call("get_n2n");self.assertEqual(v["code"],"1",v);self.assertEqual((v["profile_count"],v["configuration_supported"]),(1,"0"))
        row=v["data"][0];self.assertEqual((row["n2n_name"],row["key"],row["subnet_name"],row["auto"]),("vpn0","","","0"))
        self.assertNotIn("runtime",row);self.assertEqual(self.call("get_n2n",EMPTY="1")["data"],[])
        self.assertEqual(self.call("get_n2n",AUTO="invalid")["code"],"-4")
        path=self.d/"mptcp"
        for value,state in ((None,"unavailable"),("0","disabled"),("1","enabled")):
            if value is not None:path.write_text(value)
            v=self.call("get_mptcp_info");self.assertEqual(v["code"],"1",v)
            self.assertEqual((v["state"],v["kernel_enabled"],v["aggregation_verified"],v["configuration_supported"]),(state,value or "","false","0"))
        path.write_text("invalid");self.assertEqual(self.call("get_mptcp_info")["code"],"-4")
        print("EXACT_N2N_MPTCP_READS=2/2; NO_TUNNEL_OR_AGGREGATION_CLAIM=PASS")
    def test_all_eight_authentication_boundaries(self):
        for op in OPS:
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                v=self.call(op,**kw);self.assertIn(v["code"],("-1","-4"));self.assertNotIn("data",v)
        print("EXACT_LEGACY_READ_AUTH=8/8; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES")
