"""Scoped native ACL and TTL read contracts with libubox."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/backend/read-only-adapter.sh"
PREFIX=os.environ.get("VECI_LIBUBOX_PREFIX","")
@unittest.skipUnless(Path(PREFIX,"bin/jshn").is_file(),"native libubox required")
class ClientLogs(unittest.TestCase):
 def test_client_logs(self):
  with tempfile.TemporaryDirectory() as t:
   d=Path(t);p=d/"adapter";p.write_text(P.read_text().replace("/usr/share/libubox/jshn.sh",str(Path(PREFIX,"share/libubox/jshn.sh"))).replace("/proc/sys/net/ipv4/ip_default_ttl",str(d/"ttl")).replace("/proc/net/arp",str(d/"arp")))
   (d/"ttl").write_text("64\n")
   def cmd(n,s):
    q=d/n;q.write_text(s);q.chmod(0o700)
   cmd("ubus",'''#!/bin/sh
case "$4:$5" in
 veci.v2.firewall:status) printf '%s' "$FW";;
 veci.v2.wifi:info) printf '%s' "$WIFI";;
 veci.v2.system:logs) printf '%s' "$LOGS";;
 veci.v2.firewall:ttlStatus) printf '%s' "$TTL";;
 *) exit 1;;
esac
''')
   cmd("jsonfilter",r'''#!/usr/bin/env python3
import json,re,sys
try:
 v=json.load(sys.stdin)
 for a,b in re.findall(r'\.([a-zA-Z0-9_]+)|\[(\d+)\]',sys.argv[2]):v=v[a] if a else v[int(b)]
 if '[*]' in sys.argv[2]:print('\n'.join(v));sys.exit(0)
 if v is None:sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (KeyError,IndexError,ValueError,TypeError):sys.exit(1)
''')
   (d/"arp").write_text("IP address HW type Flags HW address Mask Device\n192.168.1.2 0x1 0x2 02:00:00:00:00:01 * br-lan\n")
   cmd("uci",'''#!/bin/sh
case "$3" in
 wireless.default_radio0.ssid) echo Lab;;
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
   wifi=dict(ok=True,clients=["02:00:00:00:00:01","02:00:00:00:00:01","02:00:00:00:00:02"])
   data=call("get_wifi_client",WIFI=json.dumps(wifi))
   self.assertEqual(data["code"],"1",data)
   self.assertEqual([x["operation"] for x in data["list"]],["REJECT","ACCEPT"])
   self.assertEqual(data["list"][0]["ipaddr"],"192.168.1.2")
   self.assertEqual(data["policy_scope"],"owned_mac_blacklist_only")
   self.assertEqual(call("get_wifi_client",WIFI=json.dumps(wifi|dict(clients=["bad"])))["code"],"-4")
   logs="Mon Nov 30 08:00:00 info we5927-lte connected usb0\nMon Nov 30 08:01:00 info other service ready\nMon Nov 30 08:02:00 info we5927-lte password=fixture-only\nMon Nov 30 08:03:00 info usb0 123456789012345\n"
   for op,key in (("get_4g_log","content"),("get_log_list","data")):
    data=call(op,LOGS=json.dumps(dict(ok=True,logs=logs)))
    self.assertIn("connected usb0",data[key])
    self.assertNotIn("fixture-only",data[key])
    self.assertNotIn("123456789012345",data[key])
    if op=="get_4g_log":self.assertNotIn("other service",data[key])
