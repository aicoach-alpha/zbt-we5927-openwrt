"""Offline same-slot recovery regression. No actual modem, GPIO or router."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "source/we5927-lte/files/usr/sbin/we5927-lte"


def fn(name):
    m = re.search(rf"(?ms)^{name}\(\) \{{\n.*?^\}}\n", SOURCE.read_text())
    assert m, name
    return m.group()


class SameSimRecovery(unittest.TestCase):
    def run_mock(self, script, **env):
        with tempfile.TemporaryDirectory() as tmp:
            script = script.replace("/tmp/we5927-same-sim-attempted", tmp + "/attempted")
            script = script.replace("/var/lock/we5927-at.lock", tmp + "/at.lock")
            script = script.replace("/var/lock/we5927-modem-action.lock", tmp + "/action.lock")
            script = script.replace("/var/lock/veci2-lte-policy.lock", tmp + "/policy.lock")
            script = script.replace("/usr/sbin/we5927-at ", "mock_at ")
            result = subprocess.run(["sh", "-c", script], text=True,
                                    env={**os.environ, **env}, capture_output=True, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip().splitlines()

    def test_power_sequence_preserves_slot_and_is_once_per_boot(self):
        stubs = """
gpio_set() { echo "gpio:$1:$2"; [ "$1" != "$FAIL_PIN" ]; }
sleep() { :; }
"""
        for slot, level in (("1", "1"), ("2", "0")):
            script = stubs + fn("same_sim_power_sequence") + """
same_sim_power_sequence "$SLOT"; echo "first:$?"
same_sim_power_sequence "$SLOT"; echo "second:$?"
"""
            self.assertEqual(self.run_mock(script, SLOT=slot, FAIL_PIN=""),
                             ["gpio:1:0", f"gpio:46:{level}", "gpio:1:1", "first:0", "second:3"])

    def test_selector_failure_restores_modem_power_and_does_not_retry(self):
        script = """
gpio_set() { echo "gpio:$1:$2"; [ "$1" != 46 ]; }
sleep() { :; }
""" + fn("same_sim_power_sequence") + """
same_sim_power_sequence 1; echo "first:$?"
same_sim_power_sequence 1; echo "second:$?"
"""
        self.assertEqual(self.run_mock(script),
                         ["gpio:1:0", "gpio:46:1", "gpio:1:1", "first:4", "second:3"])

    def test_requires_three_consecutive_confirmed_missing_samples(self):
        script = """
cfg() { echo "$OPT"; }
radio_phase=sim_missing
same_sim_failures=0
recover_missing_same_sim() { echo "ACTION"; return 4; }
wan_diag_event() { :; }
""" + fn("same_sim_recovery_step") + """
same_sim_recovery_step; echo "$?"
same_sim_recovery_step; echo "$?"
radio_phase=at_busy_or_unavailable
same_sim_recovery_step; echo "$?"
radio_phase=sim_missing
same_sim_recovery_step; echo "$?"
same_sim_recovery_step; echo "$?"
same_sim_recovery_step; echo "$?"
"""
        self.assertEqual(self.run_mock(script, OPT="1"), ["3", "3", "3", "3", "3", "ACTION", "4"])
        self.assertEqual(self.run_mock(script, OPT="0"), ["3"] * 6)

    def recovery(self, reply, busy="", online="0", guard="0", after="1"):
        stubs = """
cfg() { echo 1; }
same_sim_guard() { return "$GUARD"; }
acquire_modem_action_lock() { [ "$BUSY" != cli ]; }
data_ok() { [ "$ONLINE" = 1 ] || [ -f "$proof" ]; }
https_ok() { return 1; }
at_port() { echo /dev/null; }
mock_at() { printf '%s\\r\\n' "$REPLY"; return 1; }
same_sim_power_sequence() { echo "POWER:$1"; return 0; }
selector_slot() { echo 1; }
enabled() { :; }
network_manager_safe() { :; }
wait_at() { :; }
sim_ready_at_port() { :; }
apply_apn_at_ready() { echo APN; }
lte_netifd_call() { echo "NETIFD:$1"; [ "$AFTER" = 0 ] || touch "$proof"; }
sleep() { :; }
flock() { case "$BUSY:$*" in policy:*9|sms:*8) return 1;; *) return 0;; esac; }
proof=/tmp/we5927-same-sim-attempted
"""
        return self.run_mock(stubs + fn("recover_missing_same_sim") +
                             '\nrecover_missing_same_sim; echo "rc:$?"\n',
                             REPLY=reply, BUSY=busy, ONLINE=online, GUARD=guard, AFTER=after)

    def test_only_concrete_sim_missing_can_power_cycle(self):
        for reply in ("", "ERROR", "+CPIN: READY", "+CPIN: SIM PIN", "+CME ERROR: 100"):
            with self.subTest(reply=reply):
                self.assertEqual(self.recovery(reply), ["rc:3"])
        for reply in ("+CME ERROR: 10", "+CME ERROR: SIM not inserted"):
            self.assertEqual(self.recovery(reply), ["POWER:1", "APN", "NETIFD:up", "rc:0"])

    def test_sms_policy_and_healthy_internet_prevent_power_cycle(self):
        for busy in ("sms", "policy", "cli"):
            self.assertEqual(self.recovery("+CME ERROR: 10", busy=busy), ["rc:3"])
        self.assertEqual(self.recovery("+CME ERROR: 10", online="1"), ["rc:0"])
        self.assertEqual(self.recovery("+CME ERROR: 10", guard="1"), ["rc:3"])

    def test_no_false_success_without_public_readback(self):
        self.assertEqual(self.recovery("+CME ERROR: 10", after="0"),
                         ["POWER:1", "APN", "NETIFD:up", "rc:4"])

    def test_real_action_lock_refuses_second_holder(self):
        script = fn("acquire_modem_action_lock") + """
acquire_modem_action_lock || exit 1
( exec 7>&-; acquire_modem_action_lock; echo "second:$?" )
"""
        self.assertEqual(self.run_mock(script), ["second:1"])

    def test_action_lock_release_allows_next_holder(self):
        script = fn("acquire_modem_action_lock") + fn("release_modem_action_lock") + """
acquire_modem_action_lock || exit 1
release_modem_action_lock
( acquire_modem_action_lock; echo "next:$?" )
"""
        self.assertEqual(self.run_mock(script), ["next:0"])

    def test_sim_transaction_reuses_lock_and_excludes_other_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = tmp + "/at.lock"
            script = fn("acquire_sim_at_lock").replace("/var/lock/we5927-at.lock", lock)
            script += "\nSIM_AT_TRANSACTION=0\nacquire_sim_at_lock || exit 1\nacquire_sim_at_lock || exit 1\necho ready\nread hold\n"
            holder = subprocess.Popen(["sh", "-c", script], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertEqual(holder.stdout.readline().strip(), "ready")
                contender = subprocess.run(["flock", "-n", lock, "true"], timeout=3)
                self.assertNotEqual(contender.returncode, 0)
            finally:
                holder.communicate("release\n", timeout=3)
            self.assertEqual(holder.returncode, 0)
            self.assertEqual(subprocess.run(["flock", "-n", lock, "true"], timeout=3).returncode,0)

    def test_all_mutating_cli_dispatches_hold_action_lock(self):
        source = SOURCE.read_text()
        for command in ("reconnect", "power-cycle", "sim", "usb-repair", "restart"):
            self.assertIn("\n\t" + command + ")\n\t\tacquire_modem_action_lock || exit 3", source)
        self.assertIn("acquire_modem_action_lock || return 3", fn("recover_missing_same_sim"))

    def test_source_has_hardware_and_policy_guards(self):
        guard = fn("same_sim_guard")
        for check in ("same_sim_recovery", "zbtlink,zbt-we5927", "network_manager_safe",
                      "selector_slot", "modem_gpio", "sim_gpio", "uci -q changes",
                      "veci2-reboot-requested"):
            self.assertIn(check, guard)
        self.assertNotIn("set_sim", fn("recover_missing_same_sim"))
        self.assertIn("flock -n -x 8", fn("recover_missing_same_sim"))
        self.assertIn("flock -n 9", fn("recover_missing_same_sim"))


if __name__ == "__main__":
    unittest.main()
