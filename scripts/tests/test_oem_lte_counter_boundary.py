"""Isolated adapter regression for malformed LTE counter samples."""
import unittest
import test_oem_module_status as fixtures
class CounterBoundary(unittest.TestCase):
 def test_independent_decimal_counters(self):
  fixture=fixtures.ModuleStatus('test_modem_status_uses_live_counter_and_link_state')
  fixture.setUp()
  try:
   fixture.command("cat", 'case "$1" in */address) echo 00:11:22:33:44:55;; */rx_bytes) printf "%s\\n" "${RX-12345678901}";; */tx_bytes) printf "%s\\n" "${TX-987}";; *) exit 1;; esac')
   for k in ('RX','TX'):
    for value in ('1:2','-1','1e3','1.2',''):
     with self.subTest(counter=k,value=value):
      r=fixture.run_script('adapter','get_module_status',**{k:value})
      self.assertNotEqual(r.returncode,0,r.stdout)
      self.assertNotIn('string:code=1',r.stdout)
   r=fixture.run_script('adapter','get_module_status',RX='0',TX='0')
   self.assertEqual(r.returncode,0,r.stderr)
   self.assertIn('string:rxall=0',r.stdout)
  finally:fixture.doCleanups()
