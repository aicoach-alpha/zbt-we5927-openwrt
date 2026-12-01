"""Verify read-only guest observations with isolated native JSON fixtures."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/backend/read-only-adapter.sh"
PREFIX=os.environ.get("VECI_LIBUBOX_PREFIX","")
@unittest.skipUnless(Path(PREFIX,"bin/jshn").is_file(),"native libubox required")
class GuestObservationReads(unittest.TestCase):
 def test_observation_never_proves_isolation_or_configuration(self):
  with tempfile.TemporaryDirectory() as t:
   d=Path(t)
   p=d/"adapter"
   p.write_text(P.read_text().replace("/usr/share/libubox/jshn.sh",str(Path(PREFIX,"share/libubox/jshn.sh"))))
   for n,s in {
    "ubus":'#!/bin/sh\n[ "$4:$5" = "veci.v2.guest:status" ] || exit 99\nprintf "%s" "$PROFILE"\n',
    "uci":'#!/bin/sh\n[ "$*" = "-q get wireless.veci_guest.ssid" ] || exit 99\nprintf "Guest Lab\\n"\n',
    "jsonfilter":'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin)[sys.argv[2][2:]]
 if v is None:sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (KeyError,TypeError,ValueError):sys.exit(1)
'''
   }.items():
    q=d/n;q.write_text(s);q.chmod(0o700)
   env=dict(os.environ,PATH=str(d)+":"+str(Path(PREFIX,"bin"))+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(Path(PREFIX,"lib")))
   base=dict(ok=True,installed=True,configured=True,enabled_configured=False,mode="native",revision="a"*64)
   for update,expected in [
    (dict(guest_ap_runtime="ap_running_unverified"),"ap_running_unverified"),
    (dict(guest_ap_runtime="not_observed"),"not_observed"),
    (dict(guest_ap_runtime="garbage"),"unavailable"),
    ({}, "unavailable"),
    (dict(configured=False,guest_ap_runtime="ap_running_unverified"),"unavailable")]:
    r=subprocess.run(["bash",str(p),"get_wifi_guest"],env=env|dict(PROFILE=json.dumps(base|update)),capture_output=True,text=True,timeout=5,check=True)
    data=json.loads(r.stdout)
    self.assertEqual(data["guest_ap_runtime"],expected)
    self.assertEqual(data["guest_enabled"],"0")
    self.assertEqual(data["isolation_verified"],"unknown")
