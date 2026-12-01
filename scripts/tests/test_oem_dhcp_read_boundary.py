"""Malformed pool offsets must fail before shell arithmetic."""
import json,unittest
import test_oem_network_reads as fixtures
class DhcpReadBoundary(unittest.TestCase):
 def test_decimal_offsets(self):
  f=fixtures.NetworkReads('test_initial_version_lan_dhcp_reads');f.setUp()
  try:
   f.cmd('ubus','#!/bin/sh\nprintf "%s" "$NATIVE"\n')
   f.cmd('uci','''#!/bin/sh
case "$3" in
 dhcp.lan.start) printf '%s\\n' "$START";;
 dhcp.lan.limit) printf '%s\\n' "$LIMIT";;
 dhcp.lan.leasetime) echo 12h;;
 dhcp.lan.ignore) echo 0;;
 network.lan.ipaddr) echo 192.168.1.1/24;;
 *) exit 1;;
esac
''')
   def call(start,limit):return f.invoke('get_dhcp_config',NATIVE=json.dumps(dict(ok=True,revision='a'*64)),START=start,LIMIT=limit)
   for start,limit in [('1:2','10'),('100','1:2'),('08','10'),('100','0'),('100000','10'),('99999','1'),('','10')]:
    with self.subTest(start=start,limit=limit):
     r=call(start,limit);self.assertNotEqual(r.returncode,0,r.stdout);self.assertNotIn('code=1',r.stdout)
   r=call('100','150');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('dhcp_end=250',r.stdout)
  finally:f.doCleanups()
