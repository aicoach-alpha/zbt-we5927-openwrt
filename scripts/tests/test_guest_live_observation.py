"""Isolated read-only AP observation: no live router, no network mutation."""
import os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/veci-v2/packages/veci-v2-runtime/veci2-guest-check"
class GuestLiveObservation(unittest.TestCase):
 def test_guest_live_observation_is_not_isolation(self):
  src=P.read_text().split("guest_runtime() (",1)[1].split("\nnative_status() {",1)[0]
  with tempfile.TemporaryDirectory() as t:
   d=Path(t)
   for name,body in {
    "ubus":'case "$*" in *network.wireless*) [ "$FAIL" != 1 ] || exit 1; echo snapshot;; *hostapd.*) echo hostapd;; *) exit 99;; esac',
    "jsonfilter":'case "$2" in *ifname*) [ "$PARSE_FAIL" != 1 ] || exit 1; printf "%s" "$IFNAME";; *@.status*) printf "%s" "$STATE";; *) exit 99;; esac',
    "iw":'[ "$*" = "dev wlan0-1 info" ] || exit 99; printf " type %s\\n" "$TYPE"'
   }.items():
    f=d/name;f.write_text("#!/bin/sh\n"+body+"\n");f.chmod(0o700)
   env=dict(os.environ,PATH=str(d)+":"+os.environ["PATH"],FAIL="0",PARSE_FAIL="0",IFNAME="wlan0-1",STATE="ENABLED",TYPE="AP")
   def call(arg="1",**kw):
    return subprocess.check_output(["sh","-c","guest_runtime() ("+src+"\nguest_runtime "+arg],env=env|kw,text=True,timeout=5)
   self.assertEqual(call(),"ap_running_unverified")
   self.assertEqual(call("0"),"unavailable")
   self.assertEqual(call(STATE="DISABLED"),"not_observed")
   self.assertEqual(call(IFNAME=""),"not_observed")
   self.assertEqual(call(FAIL="1"),"unavailable")
   self.assertEqual(call(TYPE="station"),"not_observed")
   self.assertEqual(call(IFNAME="-bad"),"unavailable")
   self.assertEqual(call(PARSE_FAIL="1"),"unavailable")
   self.assertEqual(call(IFNAME="a"*16),"unavailable")
   self.assertEqual(call(IFNAME="wlan0-1\nwlan0-2"),"unavailable")
   self.assertIn("json_add_null guest_isolation_verified",P.read_text())
