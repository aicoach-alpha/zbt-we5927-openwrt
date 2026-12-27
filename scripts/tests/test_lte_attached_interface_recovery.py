"""Isolated shell tests of the opt-in second recovery tier."""
import subprocess, tempfile, unittest
from pathlib import Path
from test_lte_attached_egress_recovery import fn

class InterfaceRecovery(unittest.TestCase):
    def invoke(self,opt=1,pending="false",selected=1,owner=1,pre=0,post=0,down=0,up=0,action=1):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stubs=f"""
flock() {{ :; }}
acquire_modem_action_lock() {{ [ {action} = 1 ]; }}
cfg() {{ case "$1" in attached_interface_recovery) echo {opt};; sim) echo 1;; data_if) echo usb0;; esac; }}
enabled() {{ :; }}
network_manager_safe() {{ [ {owner} = 1 ]; }}
ensure_network() {{ :; }}
lan_bridge_present() {{ :; }}
gateway_ok() {{ :; }}
selector_slot() {{ echo {selected}; }}
ubus() {{ echo fixture; }}
jsonfilter() {{ cat >/dev/null; case "$2" in @.up) echo true;; @.pending) echo {pending};; @.l3_device) echo usb0;; esac; }}
modem_readiness_phase() {{ echo packet_attached; }}
data_ok() {{ if [ -e '{root}/up' ]; then [ {post} = 1 ]; else [ {pre} = 1 ]; fi; }}
https_ok() {{ return 1; }}
log() {{ :; }}
sleep() {{ :; }}
lte_netifd_call() {{ echo "$1" >> '{root}/calls'; case "$1" in down) return {down};; up) touch '{root}/up'; return {up};; *) return 99;; esac; }}
"""
            body=fn("recover_attached_interface").replace("/var/lock/veci2-lte-policy.lock",str(root/"lock")).replace("/var/run/veci2-reboot-requested",str(root/"reboot"))
            r=subprocess.run(["sh","-c",stubs+body+"\nrecover_attached_interface; echo rc=$?\n"],capture_output=True,text=True,check=True,timeout=5)
            calls=(root/"calls").read_text().splitlines() if (root/"calls").exists() else []
            return r.stdout.strip(),calls

    def test_safe_refusals_and_spontaneous_recovery(self):
        for kw in ({"opt":0},{"pending":"true"},{"selected":2},{"owner":0},{"action":0}):
            with self.subTest(kw=kw):
                self.assertEqual(self.invoke(**kw),("rc=3",[]))
        self.assertEqual(self.invoke(pre=1),("rc=0",[]))

    def test_scoped_restart_requires_public_readback(self):
        self.assertEqual(self.invoke(post=1),("rc=0",["down","up"]))
        self.assertEqual(self.invoke(),("rc=1",["down","up"]))
        self.assertEqual(self.invoke(down=1),("rc=4",["down"]))
        self.assertEqual(self.invoke(up=1),("rc=4",["down","up"]))

    def test_only_acknowledged_failed_renew_enables_second_tier(self):
        for first in (1,3,4):
            with self.subTest(first=first):
                stub=f"""
upstream_failures=0; upstream_attempted=0; last_attached_renew=-1
radio_phase=packet_attached; stage=upstream_degraded; now=1000
cut() {{ echo "$now"; }}
cfg() {{ echo 1; }}
wan_diag_event() {{ :; }}
recover_attached_egress() {{ echo renew; return {first}; }}
recover_attached_interface() {{ echo restart; return 1; }}
"""
                script=stub+fn("upstream_recovery_step")+"""
for i in 1 2 3; do upstream_recovery_step; done
now=1200
for i in 1 2 3; do upstream_recovery_step; done
now=1300
upstream_recovery_step
now=2000
for i in 1 2 3 4; do upstream_recovery_step; done
echo done
"""
                r=subprocess.run(["sh","-c",script],capture_output=True,text=True,check=True,timeout=5)
                self.assertEqual(r.stdout.splitlines(),["renew","restart","done"] if first==1 else (["renew","renew","renew","done"] if first==3 else ["renew","done"]))
