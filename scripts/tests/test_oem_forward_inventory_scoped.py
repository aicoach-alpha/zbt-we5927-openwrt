"""Scoped native ACL and TTL read contracts with libubox."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/backend/read-only-adapter.sh"
PREFIX=os.environ.get("VECI_LIBUBOX_PREFIX","")
@unittest.skipUnless(Path(PREFIX,"bin/jshn").is_file(),"native libubox required")
class ForwardInventory(unittest.TestCase):
 def test_forward_inventory(self):
  with tempfile.TemporaryDirectory() as t:
   d=Path(t);p=d/"adapter";p.write_text(P.read_text().replace("/usr/share/libubox/jshn.sh",str(Path(PREFIX,"share/libubox/jshn.sh"))).replace("/proc/sys/net/ipv4/ip_default_ttl",str(d/"ttl")).replace("/proc/net/arp",str(d/"arp")))
   (d/"ttl").write_text("64\n")
   def cmd(n,s):
    q=d/n;q.write_text(s);q.chmod(0o700)
   cmd("ubus",'''#!/bin/sh
case "$4:$5" in
 veci.v2.firewall:status) printf '%s' "$FW";;
 veci.v2.firewall:ttlStatus) printf '%s' "$TTL";;
 *) exit 1;;
esac
''')
   cmd("jsonfilter",r'''#!/usr/bin/env python3
import json,re,sys
try:
 v=json.load(sys.stdin)
 for a,b in re.findall(r'\.([a-zA-Z0-9_]+)|\[(\d+)\]',sys.argv[2]):v=v[a] if a else v[int(b)]
 if v is None:sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (KeyError,IndexError,ValueError,TypeError):sys.exit(1)
''')
   (d/"arp").write_text("IP address HW type Flags HW address Mask Device\n192.168.1.2 0x1 0x2 02:00:00:00:00:01 * br-lan\n")
   cmd("uci",'''#!/bin/sh
case "$3" in
 firewall.*.target) echo DNAT;;
 firewall.*.src) echo wan;;
 firewall.*.dest) echo lan;;
 firewall.*.enabled) echo 1;;
 *) exit 1;;
esac
''')
   fw=dict(ok=True,revision="a"*64,wan_input="REJECT",drop_invalid="1",synflood_protect="1",blocked_macs=["02:00:00:00:00:01"],forwards=[dict(index=0,name="veci_port_tcp_8080",editable=True,protocol="tcp",source_port="8080",destination="192.168.1.2",destination_port="80")])
   env=dict(os.environ,PATH=str(d)+":"+str(Path(PREFIX,"bin"))+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(Path(PREFIX,"lib")),FW=json.dumps(fw))
   def call(op,**kw):
    r=subprocess.run(["bash",str(p),op],env=env|kw,text=True,capture_output=True,timeout=6)
    self.assertTrue(r.stdout,r.stderr);return json.loads(r.stdout)
   data=call("get_redirect_dnat")
   self.assertEqual(data["data"][0]["editable"],"1")
   self.assertEqual(data["revision"],fw["revision"])
   self.assertEqual(call("get_redirect_dnat",FW=json.dumps(fw|dict(forwards=fw["forwards"]*2)))["code"],"-4")
   for invalid in (None, {}, [], "bad", 7):
    broken=fw|dict(forwards=[fw["forwards"][0],invalid,dict(fw["forwards"][0],index=1)])
    self.assertEqual(call("get_redirect_dnat",FW=json.dumps(broken))["code"],"-4")
   self.assertEqual(call("get_redirect_dnat",FW=json.dumps(fw|dict(revision="bad")))["code"],"-4")
   empty=call("get_redirect_dnat",FW=json.dumps(fw|dict(forwards=[])))
   self.assertEqual(empty["code"],"1")
   self.assertEqual(empty["data"],[])

