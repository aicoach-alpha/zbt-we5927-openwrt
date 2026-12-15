"""Exact authenticated staged policy observations with isolated native providers.
No firewall write, real packet enforcement, or hardware acceptance.
"""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")
OPS=("get_acl_rule","get_acl_status","get_parents_ctrl_rule","get_parents_ctrl_status","get_mac_blacklist","get_dmz","get_redirect_dnat")
@unittest.skipUnless(STAGE and PROOF and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class PolicyReadExact(unittest.TestCase):
    def setUp(self):
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);d=Path(t.name);self.d=d
        def cmd(n,s):
            p=d/n;p.write_text(s);p.chmod(0o700)
        jshn=str(PREFIX/"share/libubox/jshn.sh")
        adapter=d/"adapter"
        adapter.write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/proc/net/arp",str(d/"arp")))
        (d/"arp").write_text("IP address HW type Flags HW address Mask Device\n192.168.1.2 0x1 0x2 02:00:00:00:00:01 * br-lan\n192.168.2.3 0x1 0x2 02:00:00:00:00:02 * wan\n")
        cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
        self.gateway=d/"gateway"
        self.gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
        cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:4]==["-t","3","call","veci.v2.firewall"] and a[5:]==["{}"]:
 method=a[4]
 v=json.loads(os.environ[{"status":"FW","aclStatus":"ACL","parentStatus":"PARENT"}[method]])
 if method=="status" and os.getenv("DRIFT")=="1":
  p=Path(os.environ["COUNTER"])
  if p.exists():v["revision"]="b"*64
  else:p.touch()
 print(json.dumps(v))
else:sys.exit(97)
''')
        cmd("jsonfilter",r'''#!/usr/bin/env python3
import json,re,sys
try:
 v=json.load(sys.stdin)
 for a,b in re.findall(r'\.([a-zA-Z0-9_]+)|\[(\d+)\]',sys.argv[2]):v=v[a] if a else v[int(b)]
 if v is None or isinstance(v,(dict,list)):sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (KeyError,IndexError,ValueError,TypeError):sys.exit(1)
''')
        cmd("uci",'''#!/bin/sh
[ "$1" = "-q" ] || exit 97
case "$2:$3" in
 show:firewall) printf '%s\\n' "firewall.lan.name='lan'" "firewall.wan.name='wan'";;
 get:firewall.veci_owner_dmz) echo redirect;;
 get:firewall.veci_owner_dmz.src_dport) [ -z "$PORT_RANGE" ] || echo "$PORT_RANGE";;
 get:*.target) echo "${TARGET:-DNAT}";;
 get:*.src) echo wan;;
 get:*.dest) echo lan;;
 get:*.enabled) echo "${ENABLED:-1}";;
 *) exit 97;;
esac
''')
        self.rules=[dict(slot="1",mac="02:00:00:00:00:01",enabled="1"),dict(slot="4",mac="02:00:00:00:00:04",enabled="0")]
        self.parent=[dict(**self.rules[0],start_time="08:00:00",stop_time="09:00:00",weekdays="Monday Friday",timezone="UTC")]
        self.forward=[dict(index=0,name="veci_port_tcp_8080",editable=True,protocol="tcp",source_port="8080",destination="192.168.1.2",destination_port="80")]
        self.fw=dict(ok=True,revision="a"*64,dmz_destination="192.168.1.2",blocked_macs=["02:00:00:00:00:01"],forwards=self.forward)
        self.env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),HTTPS="on",REQUEST_METHOD="GET",HTTP_X_OEM_SESSION="a"*32,COUNTER=str(d/"counter"),FW=json.dumps(self.fw),ACL=json.dumps(dict(ok=True,revision="a"*64,rules=self.rules)),PARENT=json.dumps(dict(ok=True,revision="a"*64,rules=self.parent)))
    def call(self,op,**kw):
        (self.d/"counter").unlink(missing_ok=True)
        p=subprocess.run(["busybox","ash",str(self.gateway)],env=self.env|{"QUERY_STRING":"op="+op}|kw,capture_output=True,text=True,timeout=8)
        self.assertEqual(p.returncode,0,p.stderr)
        header,body=p.stdout.split("\n\n",1);self.assertIn("Cache-Control: no-store",header)
        return json.loads(body)
    def test_owned_acl_and_schedule(self):
        for op in OPS[:4]:
            parent="parents" in op;rows=self.parent if parent else self.rules;k="PARENT" if parent else "ACL"
            v=self.call(op);self.assertEqual(v["code"],"1",v)
            self.assertEqual(v["enabled_count"],1);self.assertEqual(v["rule_count"],len(rows));self.assertEqual(v["management_scope"],"per_rule");self.assertEqual(v["runtime_verified"],"false")
            self.assertEqual(v["revision"],"a"*64)
            if parent:self.assertEqual((v["timezone"],v["data"][0]["weekdays"]),("UTC","Monday Friday"))
            else:self.assertEqual(v["global_acl_switch_supported"],"0")
            for invalid in (rows+[rows[0]], [rows[0]|dict(enabled="9")], [rows[0]|(dict(timezone="local") if parent else dict(mac="bad"))]):
                self.assertEqual(self.call(op,**{k:json.dumps(dict(ok=True,revision="a"*64,rules=invalid))})["code"],"-4")
        print("EXACT_ACL_PARENT_READS=4/4; OWNED_SCOPE=PASS; RUNTIME_NOT_VERIFIED")
    def test_mac_dmz_and_forward_inventory(self):
        v=self.call("get_mac_blacklist");self.assertEqual(v["code"],"1",v);self.assertEqual(v["mac_blacklist"],self.fw["blocked_macs"]);self.assertEqual(v["scope"],"lan_to_wan");self.assertNotIn("192.168.2.3",json.dumps(v))
        for invalid in (self.fw["blocked_macs"]*2,["01:00:00:00:00:01"]):
            self.assertEqual(self.call("get_mac_blacklist",FW=json.dumps(self.fw|dict(blocked_macs=invalid)))["code"],"-4")
        v=self.call("get_dmz");self.assertEqual((v["code"],v["ipaddr"],v["sport"],v["enabled"]),("1","192.168.1.2","1-65535","1"))
        self.assertEqual(self.call("get_dmz",PORT_RANGE="80")["code"],"-4")
        self.assertEqual(self.call("get_dmz",FW=json.dumps(self.fw|dict(dmz_destination="")))["enabled"],"0")
        v=self.call("get_redirect_dnat");self.assertEqual(v["code"],"1",v);self.assertEqual((v["data"][0]["editable"],v["revision"]),("1","a"*64))
        for patch in (dict(forwards=self.forward*2),dict(forwards=[self.forward[0]|dict(editable="unknown")])):
            self.assertEqual(self.call("get_redirect_dnat",FW=json.dumps(self.fw|patch))["code"],"-4")
        self.assertEqual(self.call("get_redirect_dnat",DRIFT="1")["code"],"-4")
        print("EXACT_MAC_DMZ_DNAT_READS=3/3; REVISION_DRIFT_REJECTED=PASS")
    def test_seven_read_boundaries(self):
        for op in OPS:
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                v=self.call(op,**kw);self.assertIn(v["code"],("-1","-4"));self.assertNotIn("data",v)
        print("EXACT_POLICY_READ_AUTH=7/7; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES")
