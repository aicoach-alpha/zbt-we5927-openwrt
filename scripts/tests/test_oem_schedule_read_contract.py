"""Actual read adapter against isolated schedule snapshots; never live cron."""
import json,unittest
import test_oem_network_reads as fixtures
class ScheduleRead(unittest.TestCase):
 def test_schedule_read_and_provider_failure(self):
  f=fixtures.NetworkReads('test_initial_version_lan_dhcp_reads');f.setUp()
  try:
   f.cmd('ubus','#!/bin/sh\n[ "$4:$5" = "veci.v2.cron:rebootStatus" ] || exit 99\nprintf "%s" "$NATIVE"\n')
   x=dict(ok=True,enabled='0',hour='3',minute='0',weekdays='0,1,2,3,4,5,6',revision='',scope='managed_schedule_only')
   r=f.invoke('getAutoreboot',NATIVE=json.dumps(x))
   self.assertEqual(r.returncode,0,r.stderr)
   for k,v in x.items():
    if k!='ok':self.assertIn(k+'='+v+'\n',r.stdout)
   r=f.invoke('getAutoreboot',NATIVE=json.dumps(dict(ok=False)))
   self.assertNotEqual(r.returncode,0)
   self.assertNotIn('code=1',r.stdout)
  finally:f.doCleanups()
