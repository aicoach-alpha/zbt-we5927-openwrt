"""Isolated LAN-only transaction boundary, independent of WAN replacement."""
import json,unittest
import test_oem_interface_writes as fixtures
class LanBoundary(unittest.TestCase):
 def test_lan_transaction_preserves_wan_and_rejects_unconfirmed(self):
  f=fixtures.InterfaceWrites('test_lan_preserves_pppoe_and_wan_replacement');f.setUp()
  try:
   body=dict(revision='a'*64,confirmation='SAVE_NETWORK',ipaddr='192.168.2.1',netmask='24')
   result=f.call('set_lan_config',body)
   self.assertEqual(result['code'],'1');self.assertEqual(result['apply_state'],'pending_manual_activation')
   calls=[json.loads(x) for x in (f.d/'calls').read_text().splitlines()]
   self.assertEqual(len(calls),1);self.assertEqual(calls[0]['wan_mode'],'pppoe');self.assertEqual(calls[0]['lan'],'192.168.2.1');self.assertEqual(calls[0]['lan_mask'],'24')
   for patch in ({'revision':'stale'},{'confirmation':'wrong'}):
    self.assertEqual(f.call('set_lan_config',body|patch)['code'],'-4')
   self.assertEqual(f.call('set_lan_config',body,DENY='1')['code'],'-4')
   self.assertEqual(len((f.d/'calls').read_text().splitlines()),1)
   self.assertEqual(f.call('set_lan_config',body,MISMATCH='1')['code'],'-4')
  finally:f.doCleanups()
