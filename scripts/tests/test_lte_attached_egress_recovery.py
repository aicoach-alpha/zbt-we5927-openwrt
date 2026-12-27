"""Replay attached egress failure in an isolated shell; no real network or GPIO."""
import re, subprocess, tempfile, unittest
from pathlib import Path
SOURCE = Path(__file__).resolve().parents[2]/"source/we5927-lte/files/usr/sbin/we5927-lte"

def fn(name):
    return re.search(r"(?ms)^"+name+r"\(\) \{\n.*?^\}\n", SOURCE.read_text()).group()

class AttachedEgressRecovery(unittest.TestCase):
    def invoke(self, pre=0, post=0, phase="packet_attached", lock=1, owner=1, renew=1, selected=1, pending="false", enabled=1, changed=0, action=1):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            script=f"""
flock() {{ [ {lock} = 1 ]; }}
acquire_modem_action_lock() {{ [ {action} = 1 ]; }}
network_manager_safe() {{ [ {owner} = 1 ]; }}
ensure_network() {{ :; }}
enabled() {{ [ {enabled} = 1 ]; }}
lan_bridge_present() {{ :; }}
cfg() {{ case "$1" in sim) echo 1;; data_if) echo usb0;; esac; }}
selector_slot() {{ if [ -e '{root}/renewed' ] && [ {changed} = 1 ]; then echo 2; else echo {selected}; fi; }}
jsonfilter() {{ cat >/dev/null; case "$2" in @.up) echo true;; @.pending) echo {pending};; @.l3_device) echo usb0;; esac; }}
gateway_ok() {{ :; }}
modem_readiness_phase() {{ echo {phase}; }}
data_ok() {{ if [ -e '{root}/renewed' ]; then [ {post} = 1 ]; else [ {pre} = 1 ]; fi; }}
https_ok() {{ return 1; }}
log() {{ :; }}
sleep() {{ :; }}
ubus() {{ case "$*" in *" status "*) echo fixture; return 0;; esac; printf '%s\n' "$*" >> '{root}/calls'; touch '{root}/renewed'; [ {renew} = 1 ]; }}
""" + fn("recover_attached_egress").replace("/var/lock/veci2-lte-policy.lock",str(root/"lock")).replace("/var/run/veci2-reboot-requested",str(root/"reboot")) + "\nrecover_attached_egress; echo rc=$?\n"
            r=subprocess.run(["sh","-c",script],text=True,capture_output=True,check=True,timeout=5)
            calls=(root/"calls").read_text().splitlines() if (root/"calls").exists() else []
            return r.stdout.strip(),calls

    def test_same_sim_renew_verified_only_after_public_probe(self):
        self.assertEqual(self.invoke(post=1),("rc=0",["-S -t 8 call network.interface.lte renew {}"]))
        self.assertEqual(self.invoke(post=0),("rc=1",["-S -t 8 call network.interface.lte renew {}"]))
        self.assertEqual(self.invoke(renew=0),("rc=4",["-S -t 8 call network.interface.lte renew {}"]))

    def test_recovered_before_action_or_guard_refusal(self):
        self.assertEqual(self.invoke(pre=1),("rc=0",[]))
        for kwargs in ({"phase":"packet_detached"},{"phase":"at_busy_or_unavailable"},{"owner":0},{"lock":0},{"action":0},{"selected":2},{"pending":"true"},{"enabled":0}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.invoke(**kwargs),("rc=3",[]))

    def test_selector_changed_after_renew_is_uncertain_not_success(self):
        self.assertEqual(self.invoke(post=1,changed=1),("rc=4",["-S -t 8 call network.interface.lte renew {}"]))

    def test_persistent_three_observations_once_per_outage_and_cooldown(self):
        script="""
upstream_failures=0; upstream_attempted=0; last_attached_renew=-1
radio_phase=packet_attached; stage=upstream_degraded; calls=0; now=1000
cut() { echo "$now"; }
wan_diag_event() { :; }
recover_attached_egress() { calls=$((calls+1)); return 1; }
""" + fn("upstream_recovery_step") + """
upstream_recovery_step; echo "$calls"
upstream_recovery_step; echo "$calls"
upstream_recovery_step; echo "$calls"
upstream_recovery_step; echo "$calls"
upstream_failures=3; upstream_attempted=0; now=1200
upstream_recovery_step; echo "$calls"
now=1300; upstream_recovery_step; echo "$calls"
"""
        r=subprocess.run(["sh","-c",script],text=True,capture_output=True,check=True,timeout=5)
        self.assertEqual(r.stdout.splitlines(),["0","0","1","1","1","2"])

    def test_dispatch_does_not_escalate_attached_egress(self):
        source=SOURCE.read_text()
        helper=fn("recover_attached_egress")
        for forbidden in ("set_sim","power_cycle","soft_reconnect","lte_netifd_call","ifdown","ifup"):
            self.assertNotIn(forbidden,helper)
        self.assertIn('if [ "$classification" = icmp_and_https_failed ]; then\n             upstream_recovery_step || :',source)
